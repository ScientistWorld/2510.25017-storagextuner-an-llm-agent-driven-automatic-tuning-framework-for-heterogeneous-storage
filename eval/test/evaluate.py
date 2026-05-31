from __future__ import annotations

import argparse
import json
from pathlib import Path


SLICE = "test"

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

REQUIRED_TARGET_MODES = tuple(MODE_TO_METHOD)
ABLATION_MODES = set(ABLATION_MODE_TO_METHOD)


def load_result(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text())


def load_expected_methods(path: Path) -> dict[str, set[str]]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    experiments = data.get("experiments", data)
    expected: dict[str, set[str]] = {}
    for exp_name, exp_data in experiments.items():
        if exp_name.startswith("_") or not isinstance(exp_data, dict):
            continue
        results = exp_data.get("results", exp_data)
        if isinstance(results, dict):
            expected[exp_name] = {name for name in results if not name.startswith("_")}
    return expected


def target_method_name(mode: str) -> str:
    return MODE_TO_METHOD.get(mode, mode)


def ablation_method_name(mode: str) -> str:
    return ABLATION_MODE_TO_METHOD.get(mode, mode)


def target_modes(target_results: dict[str, dict]) -> list[str]:
    extras = sorted(mode for mode in target_results if mode not in MODE_TO_METHOD and mode not in ABLATION_MODES)
    return list(REQUIRED_TARGET_MODES) + extras


def workload_name(result: dict, fallback: str) -> str:
    workload = result.get("workload", fallback)
    if isinstance(workload, dict):
        return str(workload.get("name", fallback))
    return str(workload)


def collect_results(artifacts: Path) -> dict[tuple[str, str], dict[str, dict]]:
    """Return (engine, workload) -> mode -> result."""
    collected: dict[tuple[str, str], dict[str, dict]] = {}
    for result_path in sorted(artifacts.rglob("result.json")):
        result = load_result(result_path)
        if not result:
            continue
        engine = str(result.get("engine") or result_path.parent.parent.parent.name)
        fallback_workload = result_path.parent.parent.name
        mode = str(result.get("mode") or result_path.parent.name)
        collected.setdefault((engine, workload_name(result, fallback_workload)), {})[mode] = result
    return collected


def trajectory_candidates(result: dict) -> tuple[list[tuple[int, dict]], bool]:
    """Return proposed-node digests and whether they came from a real trajectory."""
    candidates: list[tuple[int, dict]] = []
    for node in result.get("nodes") or []:
        if node.get("node_id") == "root":
            continue
        digest = node.get("digest")
        if isinstance(digest, dict):
            candidates.append((len(candidates), digest))
    if candidates:
        return candidates, True

    digest = result.get("best_digest") or result.get("default_digest")
    if isinstance(digest, dict):
        return [(0, digest)], False
    return [], False


def select_test(candidates: list[tuple[int, dict]]) -> list[tuple[int, dict]]:
    selected = [(idx, digest) for idx, digest in candidates if idx % 2 == 1]
    return selected or candidates


def throughput(digest: dict) -> float:
    return float(digest.get("throughput_ops_per_s", 0.0))


def p99_latency(digest: dict) -> float:
    return float(digest.get("p99_latency_us", 0.0))


def memory_used(digest: dict) -> float:
    return float(digest.get("memory_used_mb", 0.0))


def best_digest(candidates: list[tuple[int, dict]]) -> dict:
    if not candidates:
        return {}
    return max((digest for _idx, digest in candidates), key=throughput)


def best_or_default(selected_best: dict, default: dict) -> dict:
    if throughput(selected_best) > throughput(default):
        return selected_best
    return default


def invalid_count(candidates: list[tuple[int, dict]]) -> float:
    return float(sum(1 for _idx, digest in candidates if digest and not digest.get("valid", False)))


def valid_digests(candidates: list[tuple[int, dict]]) -> list[dict]:
    return [digest for _idx, digest in candidates if digest and digest.get("valid", False)]


def mean_valid_gain(candidates: list[tuple[int, dict]], default_tp: float) -> float:
    valid = valid_digests(candidates)
    if not valid or default_tp <= 0:
        return 0.0
    return sum(throughput(digest) / default_tp for digest in valid) / len(valid)


def summarize_method(result: dict, canonical_default: dict | None = None) -> dict:
    internal_default = result.get("default_digest") or {}
    default = canonical_default if canonical_default else internal_default
    default_tp = throughput(default)
    default_p99 = p99_latency(default)
    default_memory = memory_used(default)
    candidates, real_trajectory = trajectory_candidates(result)
    selected = select_test(candidates)
    best = best_or_default(best_digest(selected), default)
    best_tp = throughput(best)
    gain = best_tp / default_tp if default_tp > 0 else 0.0
    best_p99 = p99_latency(best)
    best_memory = memory_used(best)

    tokens = int(result.get("tokens", 0))
    token_units = max(1.0, tokens / 1000.0)
    if real_trajectory:
        invalid_attempts = invalid_count(selected) + float(result.get("invalid_proposals", 0)) / 2.0
    else:
        invalid_attempts = float(result.get("invalid_attempts", 0))

    return {
        "max_performance_gain": round(gain, 4),
        "mean_valid_performance_gain": round(mean_valid_gain(selected, default_tp), 4),
        "p99_latency_gain": round(default_p99 / best_p99, 4) if default_p99 > 0 and best_p99 > 0 else 0.0,
        "memory_over_default": round(best_memory / default_memory, 4) if default_memory > 0 and best_memory > 0 else 0.0,
        "token_efficiency": round((gain - 1.0) / token_units, 6) if tokens > 0 else 0.0,
        "token_weighted_error_rate": round(invalid_attempts / token_units, 6) if tokens > 0 else 0.0,
    }


def ablation_best_throughput(result: dict | None) -> float:
    if not result:
        return 0.0
    default = result.get("default_digest") or {}
    candidates, _real_trajectory = trajectory_candidates(result)
    selected = select_test(candidates)
    best = best_or_default(best_digest(selected), default)
    return throughput(best)


def summarize_ablation(result: dict, baseline_tp: float | None = None) -> dict:
    default = result.get("default_digest") or {}
    default_tp = throughput(default)
    component_denominator = baseline_tp if baseline_tp and baseline_tp > 0 else default_tp
    default_p99 = p99_latency(default)
    default_memory = memory_used(default)
    candidates, real_trajectory = trajectory_candidates(result)
    selected = select_test(candidates)
    best = best_or_default(best_digest(selected), default)
    best_tp = throughput(best)
    best_p99 = p99_latency(best)
    best_memory = memory_used(best)

    if real_trajectory:
        invalid_attempts = invalid_count(selected) + float(result.get("invalid_proposals", 0)) / 2.0
        attempted = max(1.0, float(len(selected)) + float(result.get("invalid_proposals", 0)) / 2.0)
    else:
        invalid_attempts = float(result.get("invalid_attempts", 0))
        attempted = 1.0

    return {
        "component_performance_gain": round(best_tp / component_denominator, 4) if component_denominator > 0 else 0.0,
        "mean_valid_component_gain": round(mean_valid_gain(selected, component_denominator), 4),
        "p99_latency_gain": round(default_p99 / best_p99, 4) if default_p99 > 0 and best_p99 > 0 else 0.0,
        "memory_over_default": round(best_memory / default_memory, 4) if default_memory > 0 and best_memory > 0 else 0.0,
        "error_ratio": round(invalid_attempts / attempted, 6),
    }


def maybe_keep(exp_name: str, name: str, expected: dict[str, set[str]]) -> bool:
    expected_names = expected.get(exp_name)
    return expected_names is None or name in expected_names


def assert_expected_present(scores: dict[str, dict], expected: dict[str, set[str]], allow_partial: bool) -> None:
    if allow_partial:
        return
    missing: list[str] = []
    for exp_name, expected_names in expected.items():
        actual = set((scores.get(exp_name) or {}).get("results", {}))
        for name in sorted(expected_names - actual):
            missing.append(f"{exp_name}:{name}")
    if missing:
        raise SystemExit("missing test artifacts for train-scored methods: " + ", ".join(missing))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    parser.add_argument("--train-scores", type=Path, default=Path("scoring/scores_train.json"))
    parser.add_argument("--output", type=Path, default=Path("scoring/scores_test.json"))
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args()

    expected = load_expected_methods(args.train_scores)
    scores = {exp_name: {"results": {}} for exp_name in TARGETS.values()}
    by_target = collect_results(args.artifacts)
    missing_targets: list[str] = []

    for target, exp_name in TARGETS.items():
        target_results = by_target.get(target, {})
        default_result = target_results.get("default_config")
        canonical_default = None
        if default_result:
            canonical_default = default_result.get("best_digest") or default_result.get("default_digest") or {}
        for mode in target_modes(target_results):
            name = target_method_name(mode)
            result = target_results.get(mode)
            if result:
                if maybe_keep(exp_name, name, expected):
                    scores[exp_name]["results"][name] = summarize_method(result, canonical_default)
            elif mode in REQUIRED_TARGET_MODES and not args.allow_partial:
                missing_targets.append(f"{target[0]}/{target[1]}:{mode}")

    mixgraph_results = by_target.get(("rocksdb", "mixgraph"), {})
    ablation_baseline_tp = ablation_best_throughput(mixgraph_results.get("no_info"))
    ablation_scores = {}
    for mode, name in ABLATION_MODE_TO_METHOD.items():
        result = mixgraph_results.get(mode)
        if result:
            method_name = ablation_method_name(mode)
            if maybe_keep("ablation_mixgraph", method_name, expected):
                ablation_scores[method_name] = summarize_ablation(result, ablation_baseline_tp)
        elif not args.allow_partial:
            missing_targets.append(f"rocksdb/mixgraph:{mode}")
    if ablation_scores:
        scores["ablation_mixgraph"] = {"results": ablation_scores}
    elif not args.allow_partial:
        missing_targets.append("rocksdb/mixgraph:ablation_modes")

    scores = {k: v for k, v in scores.items() if v["results"]}
    if missing_targets:
        raise SystemExit("missing required result artifacts: " + ", ".join(missing_targets))
    assert_expected_present(scores, expected, args.allow_partial)
    if not scores:
        raise SystemExit(f"no evaluable result artifacts found under {args.artifacts}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"slice": SLICE, "experiments": scores}, indent=2) + "\n")


if __name__ == "__main__":
    main()
