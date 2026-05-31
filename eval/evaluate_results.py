from __future__ import annotations

import argparse
import json
from pathlib import Path


MODE_TO_METHOD = {
    "default_config": "default_config",
    "llm_default": "llm_default",
    "full": "storagextuner",
}

ABLATION_MODE_TO_METHOD = {
    "no_info": "llm_no_info",
    "workload_info": "workload_info",
    "hardware_info": "hardware_info",
    "tree_search": "tree_search",
    "static_insights": "static_insights",
    "dynamic_insights": "dynamic_insights",
    "full": "storagextuner",
}

TARGETS = {
    ("rocksdb", "mixgraph"): "rocksdb_mixgraph_claim",
    ("rocksdb", "readrandom"): "rocksdb_readrandom_claim",
}

AGGREGATE_METHODS = ("llm_default", "storagextuner")


def load_result(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text())


def summarize_method(result: dict, canonical_default_tp: float | None = None) -> dict:
    default = result.get("default_digest") or {}
    best = result.get("best_digest") or {}
    internal_default_tp = float(default.get("throughput_ops_per_s", 0.0))
    default_tp = canonical_default_tp if canonical_default_tp and canonical_default_tp > 0 else internal_default_tp
    best_tp = float(best.get("throughput_ops_per_s", 0.0))
    tokens = int(result.get("tokens", 0))
    nodes = result.get("nodes") or []
    invalid_attempts = sum(1 for node in nodes if node.get("digest") and not node["digest"].get("valid", False))
    if not nodes:
        invalid_attempts = int(result.get("invalid_attempts", 0))
    gain = best_tp / default_tp if default_tp > 0 else 0.0
    token_units = max(1.0, tokens / 1000.0)
    return {
        "max_performance_gain": round(gain, 4),
        "token_efficiency": round((gain - 1.0) / token_units, 6) if tokens > 0 else 0.0,
        "token_weighted_error_rate": round(invalid_attempts / token_units, 6) if tokens > 0 else 0.0,
    }


def summarize_ablation(result: dict) -> dict:
    best = result.get("best_digest") or {}
    nodes = result.get("nodes") or []
    invalid_attempts = sum(1 for node in nodes if node.get("digest") and not node["digest"].get("valid", False))
    if not nodes:
        invalid_attempts = int(result.get("invalid_attempts", 0))
    invalid_proposals = int(result.get("invalid_proposals", 0))
    attempted = max(1, max(0, len(nodes) - 1) + invalid_proposals)
    return {
        "throughput_ops_per_s": round(float(best.get("throughput_ops_per_s", 0.0)), 3),
        "error_ratio": round((invalid_attempts + invalid_proposals) / attempted, 6),
    }


def collect_results(artifacts: Path) -> dict[tuple[str, str], dict[str, dict]]:
    """Return (engine, workload) -> mode -> result."""
    collected: dict[tuple[str, str], dict[str, dict]] = {}
    for result_path in sorted(artifacts.rglob("result.json")):
        result = load_result(result_path)
        if not result:
            continue
        engine = str(result.get("engine") or result_path.parent.parent.parent.name)
        workload = str(result.get("workload", "mixgraph"))
        mode = str(result.get("mode", result_path.parent.name))
        collected.setdefault((engine, workload), {})[mode] = result
    return collected


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    parser.add_argument("--output", type=Path, default=Path("scoring/scores.json"))
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args()

    scores = {exp_name: {"results": {}} for exp_name in TARGETS.values()}

    by_target = collect_results(args.artifacts)
    missing: list[str] = []
    for target, exp_name in TARGETS.items():
        target_results = by_target.get(target, {})
        default_result = target_results.get("default_config")
        canonical_default_tp = None
        if default_result:
            canonical_default_tp = float((default_result.get("best_digest") or {}).get("throughput_ops_per_s", 0.0))
        for mode, method_name in MODE_TO_METHOD.items():
            result = target_results.get(mode)
            if result:
                scores[exp_name]["results"][method_name] = summarize_method(result, canonical_default_tp)
            elif not args.allow_partial:
                missing.append(f"{target[0]}/{target[1]}:{mode}")

    mixgraph_results = by_target.get(("rocksdb", "mixgraph"), {})
    ablation_scores = {}
    for mode, method_name in ABLATION_MODE_TO_METHOD.items():
        result = mixgraph_results.get(mode)
        if result:
            ablation_scores[method_name] = summarize_ablation(result)
        elif not args.allow_partial:
            missing.append(f"rocksdb/mixgraph:{mode}")
    if ablation_scores:
        scores["ablation_mixgraph"] = {"results": ablation_scores}

    standardized_scores = {}
    for method_name in AGGREGATE_METHODS:
        rows = [
            scores[exp_name]["results"][method_name]
            for exp_name in TARGETS.values()
            if method_name in scores.get(exp_name, {}).get("results", {})
        ]
        if not rows:
            continue
        standardized_scores[method_name] = {
            "max_performance_gain": round(sum(row["max_performance_gain"] for row in rows) / len(rows), 4),
            "token_efficiency": round(sum(row["token_efficiency"] for row in rows) / len(rows), 6),
            "token_weighted_error_rate": round(sum(row["token_weighted_error_rate"] for row in rows) / len(rows), 6),
        }
    if standardized_scores:
        scores["standardized_metrics"] = {"results": standardized_scores}

    scores = {k: v for k, v in scores.items() if v["results"]}
    if missing:
        raise SystemExit("missing required result artifacts: " + ", ".join(missing))
    if not scores:
        raise SystemExit(f"no evaluable result artifacts found under {args.artifacts}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"experiments": scores}, indent=2) + "\n")


if __name__ == "__main__":
    main()
