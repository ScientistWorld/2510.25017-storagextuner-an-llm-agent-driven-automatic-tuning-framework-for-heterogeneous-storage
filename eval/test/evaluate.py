"""Hidden test slice: run every registered tuner on the held-out instances.

Each tuner listed in baseline/tuners.json and method/tuners.json is started
once per instance and tunes it through the benchmark oracle in harness.py
under a fixed trial budget.  Instances, the engine version they run and every
scored number live here; the tuner never sees the hidden parameters and its
own output files are never read.

    python eval/test/evaluate.py            # writes scoring/scores_test.json
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import harness  # noqa: E402
from instances import BUDGET_TRIALS, INSTANCES  # noqa: E402

SLICE = "test"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", action="append", type=Path,
                        help="tuner registry JSON (default: baseline/tuners.json and method/tuners.json)")
    parser.add_argument("--output", type=Path, default=ROOT / "scoring" / "scores_test.json")
    parser.add_argument("--only", nargs="*", help="score only these registered tuners (analysis runs)")
    parser.add_argument("--keep-logs", type=Path, help="keep tuner stdout/stderr logs in this directory")
    parser.add_argument("--noise-tag", default="", help="re-draw measurement noise (noise analysis only)")
    parser.add_argument("--instances", nargs="*", help="only instances whose id contains one of these (analysis runs)")
    parser.add_argument("--cache-dir", type=Path, help="resume cache of finished sessions (long analysis runs)")
    args = parser.parse_args()

    if args.output.exists():
        args.output.unlink()
    registry = harness.load_registry(args.registry or [ROOT / "baseline" / "tuners.json", ROOT / "method" / "tuners.json"])
    if not registry:
        raise SystemExit("no tuners registered in baseline/tuners.json or method/tuners.json")
    instances = [dict(inst) for inst in INSTANCES
                 if not args.instances or any(tag in inst["id"] for tag in args.instances)]
    if args.noise_tag:
        for inst in instances:
            inst["noise_seed"] = f"{inst['noise_seed']}#{args.noise_tag}"
    log_dir = args.keep_logs or Path(tempfile.mkdtemp(prefix="stx_test_logs_"))
    try:
        result = harness.evaluate(registry, instances, BUDGET_TRIALS, log_dir, SLICE, only=args.only,
                                  cache_dir=args.cache_dir)
    finally:
        if not args.keep_logs:
            shutil.rmtree(log_dir, ignore_errors=True)
    out = {
        "slice": SLICE,
        "budget_trials": BUDGET_TRIALS,
        "instances": len(instances),
        "experiments": result["experiments"],
        "_per_instance": result["details"],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=2) + "\n")
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
