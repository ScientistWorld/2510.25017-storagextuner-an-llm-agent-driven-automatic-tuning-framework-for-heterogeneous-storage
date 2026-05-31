from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from data.benchmark_profiles import get_profile


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", default="rocksdb", choices=["sqlite", "rocksdb"])
    parser.add_argument("--workload", default="mixgraph")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    profile = get_profile(args.engine)
    if args.workload not in profile.workloads:
        raise SystemExit(f"unknown workload {args.workload!r} for engine {args.engine!r}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    default_config = profile.normalize_config(profile.default_config)
    digest = profile.benchmark(default_config, profile.workloads[args.workload], args.output_dir)
    result = {
        "mode": "default_config",
        "engine": args.engine,
        "workload": args.workload,
        "best_config": default_config,
        "best_digest": digest,
        "default_digest": digest,
        "tokens": 0,
        "invalid_attempts": 0,
        "max_performance_gain": 1.0,
        "token_efficiency": 0.0,
        "token_weighted_error_rate": 0.0,
    }
    (args.output_dir / "result.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
