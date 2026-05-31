from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from data.sqlite_benchmark import DEFAULT_CONFIG, Resources, WORKLOADS, benchmark


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workload", default="mixgraph", choices=sorted(WORKLOADS))
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    digest = benchmark(DEFAULT_CONFIG, WORKLOADS[args.workload], args.output_dir)
    result = {
        "mode": "default_config",
        "workload": args.workload,
        "best_config": DEFAULT_CONFIG,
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
