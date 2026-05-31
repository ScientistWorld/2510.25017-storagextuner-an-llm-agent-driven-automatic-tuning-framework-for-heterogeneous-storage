from __future__ import annotations

import argparse
import json
from pathlib import Path


MODE_TO_ABLATION = {
    "no_info": "llm_no_info",
    "workload_info": "workload_info",
    "hardware_info": "hardware_info",
    "tree_search": "tree_search",
    "static_insights": "static_insights",
    "dynamic_insights": "dynamic_insights",
    "full": "storagextuner",
}

MODE_TO_METHOD = {
    "default_config": "default_config",
    "llm_default": "llm_default",
    "full": "storagextuner",
}

WORKLOAD_TO_CORE_EXPERIMENT = {
    "mixgraph": "sqlite_core_claim",
    "readrandom": "sqlite_readrandom_claim",
}


def load_result(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text())


def summarize_method(result: dict) -> dict:
    return {
        "max_performance_gain": round(float(result.get("max_performance_gain", 1.0)), 4),
        "token_efficiency": round(float(result.get("token_efficiency", 0.0)), 6),
        "token_weighted_error_rate": round(float(result.get("token_weighted_error_rate", 0.0)), 6)
    }


def collect_results(artifacts: Path) -> dict[str, dict[str, dict]]:
    """Return workload -> mode -> result for both legacy and workload-scoped layouts."""
    collected: dict[str, dict[str, dict]] = {}
    for result_path in sorted(artifacts.rglob("result.json")):
        result = load_result(result_path)
        if not result:
            continue
        workload = str(result.get("workload", "mixgraph"))
        mode = str(result.get("mode", result_path.parent.name))
        collected.setdefault(workload, {})[mode] = result
    return collected


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    parser.add_argument("--output", type=Path, default=Path("scoring/scores.json"))
    args = parser.parse_args()

    scores = {
        "standardized_metrics": {"results": {}},
        "ablation_mixgraph": {"results": {}},
        "sqlite_core_claim": {"results": {}},
        "sqlite_readrandom_claim": {"results": {}},
    }

    by_workload = collect_results(args.artifacts)
    mixgraph = by_workload.get("mixgraph", {})
    if "llm_default" in mixgraph:
        scores["standardized_metrics"]["results"]["llm_default"] = summarize_method(mixgraph["llm_default"])
    if "full" in mixgraph:
        scores["standardized_metrics"]["results"]["storagextuner"] = summarize_method(mixgraph["full"])

    for workload, exp_name in WORKLOAD_TO_CORE_EXPERIMENT.items():
        for mode, method_name in MODE_TO_METHOD.items():
            result = by_workload.get(workload, {}).get(mode)
            if result:
                scores[exp_name]["results"][method_name] = summarize_method(result)

    for mode, name in MODE_TO_ABLATION.items():
        result = mixgraph.get(mode)
        if result:
            digest = result["best_digest"]
            scores["ablation_mixgraph"]["results"][name] = {
                "throughput_ops_per_s": round(float(digest["throughput_ops_per_s"]), 3),
                "error_ratio": 0.0 if int(result.get("invalid_attempts", 0)) == 0 else min(1.0, int(result.get("invalid_attempts", 0)) / max(1, result.get("rounds", 1) * 3)),
            }

    scores = {k: v for k, v in scores.items() if v["results"]}
    if not scores:
        raise SystemExit(f"no evaluable result artifacts found under {args.artifacts}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"experiments": scores}, indent=2) + "\n")


if __name__ == "__main__":
    main()
