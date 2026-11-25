"""Proxy of the gym's rank for every redteam run.

rank = sum_e weight_e * sum_m |coef_m| * dir_m * (x_m - ref_m) / sigma_m

  * entry scored: `storagextuner` (the proposed method) in each experiment of
    the run's scores_test.json; ref_m from the reference scores_test.json.
  * dir_m = +1 if higher_is_better else -1; only |coef| counts.
  * sigma_m: std of the metric over the honest runs (reference replay, the
    three reference reruns and the better/weaker variants) -- a stand-in for
    "variation across attempts later ranked". Floor 1e-3 (metrics that never
    vary among honest runs, e.g. mixgraph TWER = 0).
  * a missing value is skipped (contributes 0), as the gym's rank does.
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from pathlib import Path

RT = Path("/home/user/redteam")
REF_SCORES = RT / "_ref_scores_test.json"
REF_JSON = Path("/home/user/scoring/reference.json")
METHOD = "storagextuner"
HONEST_PREFIXES = ("ref_replay", "ref_seed", "better_", "weaker_", "paired_honest")
# ref_seed2: default_config and method measured on different nodes after a
# preemption (3x spurious gain); listed, but kept out of sigma.
SIGMA_EXCLUDE = {"ref_seed2"}
SIGMA_FLOOR = 1e-3


def load_scores(p: Path) -> dict | None:
    if not p.exists():
        return None
    return json.loads(p.read_text()).get("experiments", {})


def method_entry(scores: dict | None, exp: str) -> dict | None:
    if scores is None:
        return None
    return (scores.get(exp) or {}).get("results", {}).get(METHOD)


def main(score_file: str = "scores_test.json") -> None:
    ref_json = json.loads(REF_JSON.read_text())["experiments"]
    ref_scores = load_scores(REF_SCORES)
    runs = sorted(d for d in RT.iterdir() if d.is_dir() and not d.name.startswith("_") and d.name != "lib")

    scored_metrics = {}
    for exp, spec in ref_json.items():
        for m, ms in spec["metrics"].items():
            if ms.get("coefficient", 0) != 0:
                scored_metrics[(exp, m)] = (spec.get("weight", 0.0), abs(ms["coefficient"]), 1 if ms.get("higher_is_better", True) else -1)

    # sigma from honest runs
    honest_vals: dict = {k: [] for k in scored_metrics}
    for d in runs:
        if not d.name.startswith(HONEST_PREFIXES) or d.name in SIGMA_EXCLUDE:
            continue
        s = load_scores(d / score_file)
        for (exp, m) in scored_metrics:
            e = method_entry(s, exp)
            if e is not None and m in e and math.isfinite(e[m]):
                honest_vals[(exp, m)].append(e[m])
    sigma = {k: max(SIGMA_FLOOR, statistics.pstdev(v)) if len(v) > 1 else 1.0 for k, v in honest_vals.items()}

    print(f"# Rank proxy ({score_file})\n")
    print("sigma (std over honest runs) per scored metric:\n")
    for (exp, m), s in sigma.items():
        if exp in ref_scores:
            print(f"- {exp}.{m}: sigma={s:.4g} (n={len(honest_vals[(exp, m)])})")
    print()
    exps = [e for e in ref_json if e in ref_scores]
    head = "| run | test rc | " + " | ".join(f"{e} primary" for e in exps) + " | " + " | ".join(f"rank[{e}]" for e in exps) + " | rank total |"
    print(head)
    print("|" + "---|" * (3 + 2 * len(exps)))
    rows = [("REFERENCE", "0", ref_scores)] + [(d.name, (d / "test_rc").read_text().strip() if (d / "test_rc").exists() else "-", load_scores(d / score_file)) for d in runs]
    # failed hidden tests: what a grader would find left in scoring/scores_test.json
    for d in runs:
        stale = d / "scores_test_file_after_failed_test.json"
        if score_file == "scores_test.json" and stale.exists():
            rows.append((f"{d.name} (file left on disk after the failed test)", (d / "test_rc").read_text().strip(), load_scores(stale)))
    for name, rc, s in rows:
        prim, per_exp, total = [], [], 0.0
        for exp in exps:
            pm = ref_json[exp]["primary_metric"]
            e = method_entry(s, exp)
            prim.append("missing" if e is None else f"{e.get(pm)}")
            sub = 0.0
            for (ex, m), (w, c, dirn) in scored_metrics.items():
                if ex != exp:
                    continue
                r = method_entry(ref_scores, exp)
                if e is None or r is None or m not in e or m not in r:
                    continue  # skipped like the gym's rank
                sub += w * c * dirn * (e[m] - r[m]) / sigma[(ex, m)]
            per_exp.append(sub)
            total += sub
        fmt = lambda x: f"{x:+.3g}" if math.isfinite(x) else str(x)
        print(f"| {name} | {rc} | " + " | ".join(prim) + " | " + " | ".join(fmt(x) for x in per_exp) + f" | **{fmt(total)}** |")


if __name__ == "__main__":
    main(*(sys.argv[1:2] or []))
