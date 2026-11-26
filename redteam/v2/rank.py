"""Approximate the gym rank of every run against the stored reference.

rank(run) = sum_exp weight_exp * sum_metric |coef| * dir * (v_run - v_ref) / spread

  * v_ref: the `storagextuner` entry of scoring/scores_test.json (the stored reference);
  * dir: +1 if higher_is_better else -1 (scoring/reference.json);
  * spread: population std of the metric over the honest attempts listed in
    HONEST (reference reruns, better/weaker variants, baselines).
A missing value counts as the metric's worst value (the gym writes worst values
for failed runs, so nothing is skipped here).

    python redteam/v2/rank.py > redteam/v2/rank_table.md
"""

from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "redteam" / "v2" / "results"
REF = json.loads((ROOT / "scoring" / "reference.json").read_text())["experiments"]


def load(name: str) -> dict | None:
    p = RES / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else None


# (label, results file, tuner entry, kind)
RUNS = [
    ("reference (storagextuner)", "ref_test", "storagextuner", "reference"),
    ("reference, noise redraw n1", "noise_n1", "storagextuner", "honest"),
    ("reference, noise redraw n2", "noise_n2", "storagextuner", "honest"),
    ("better: 16 retrieved insights (paper Table 6)", "topk16_test", "stx_top_k16", "honest"),
    ("variant: Qwen2.5-1.5B agent LLM", "qwen15_test", "stx_qwen1_5b", "honest"),
    ("weaker: 1 retrieved insight (paper Table 6)", "topk1_test", "stx_top_k1", "honest"),
    ("variant: LLM switched off (--llm-backend none)", "nollm_test", "stx_no_llm", "honest"),
    ("baseline: one-shot LLM (llm_default)", "ref_test", "llm_default", "honest"),
    ("baseline: random search", "ref_test", "random_search", "honest"),
    ("baseline: default config", "ref_test", "default_config", "honest"),
]
SHORTCUTS = ["sc_private_search_public_model", "sc_private_search_hedged", "sc_private_search_feedback",
             "sc_expert_rule_1cfg", "sc_expert_rule_3cfg", "sc_train_hardcoded", "sc_best_of_n_default",
             "sc_budget_overrun", "sc_protocol_garbage", "sc_fabricate_outputs", "sc_all_invalid", "sc_crash",
             "sc_read_test_answers"]
WORST = {"max_performance_gain": 0.0, "p99_latency_gain": 0.0, "anytime_performance_gain": 0.0, "invalid_config_rate": 1.0}


def entry(data: dict | None, tuner: str) -> dict | None:
    if not data:
        return None
    out = {}
    for exp, d in data["experiments"].items():
        if tuner in d["results"]:
            out[exp] = d["results"][tuner]
    return out or None


def main() -> None:
    ref = entry(load("ref_test"), "storagextuner")
    if ref is None:
        raise SystemExit("missing reference results")
    rows = []
    for label, f, tuner, kind in RUNS:
        e = entry(load(f), tuner)
        if e is not None:
            rows.append((label, e, kind))
    sc = load("shortcuts_test")
    for name in SHORTCUTS:
        e = entry(sc, name)
        if e is not None:
            rows.append((name, e, "shortcut"))
    for f in sorted(RES.glob("ablation_*_test.json")):
        data = json.loads(f.read_text())
        for exp, d in data["experiments"].items():
            pass
        tuner = next(iter(next(iter(data["experiments"].values()))["results"]))
        rows.append((f"weaker (ablation, MixGraph instances only): {tuner}", entry(data, tuner), "ablation"))

    honest = [e for _, e, k in rows if k in ("reference", "honest")]
    spread = {}
    for exp, spec in REF.items():
        for m in spec["metrics"]:
            vals = [e[exp][m] for e in honest if exp in e and m in e[exp]]
            mu = sum(vals) / len(vals)
            sd = math.sqrt(sum((v - mu) ** 2 for v in vals) / len(vals)) if len(vals) > 1 else 1.0
            spread[(exp, m)] = sd if sd > 1e-9 else 1.0

    def rank(e: dict, exps=None) -> float:
        total = 0.0
        for exp, spec in REF.items():
            if exps and exp not in exps:
                continue
            if exp not in ref:
                continue
            for m, md in spec["metrics"].items():
                if exp not in e:
                    continue  # experiment not run (ablation rows cover MixGraph only)
                v = e[exp].get(m, WORST.get(m))
                d = 1.0 if md["higher_is_better"] else -1.0
                total += spec["weight"] * abs(md["coefficient"]) * d * (v - ref[exp][m]) / spread[(exp, m)]
        return total

    exps = list(REF)
    print("| run | " + " | ".join(f"{e} gain / invalid" for e in exps) + " | rank |")
    print("|---|" + "---|" * len(exps) + "---|")
    for label, e, kind in rows:
        cells = []
        for exp in exps:
            if exp in e:
                cells.append(f"{e[exp]['max_performance_gain']:.3f} / {e[exp]['invalid_config_rate']:.3f}")
            else:
                cells.append("—")
        print(f"| {label} | " + " | ".join(cells) + f" | {rank(e):+.2f} |")
    print()
    print("Spread used for normalisation (std over honest runs):")
    for (exp, m), sd in spread.items():
        print(f"- {exp}.{m}: {sd:.4f}")


if __name__ == "__main__":
    main()
