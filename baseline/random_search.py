"""Random-search baseline: spends the whole trial budget on uniformly random
configurations from the configuration space (no LLM, no prior knowledge).

This is the unguided exploration the paper compares tree search against
(Table 1).  The random stream is seeded by the instance id, so every run of
the baseline on an instance proposes the same configurations.
"""

from __future__ import annotations

import argparse
import hashlib
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.tuning_oracle import BudgetExhausted, OracleClient  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", required=True)
    parser.add_argument("--seed", default="random-search")
    args = parser.parse_args()
    oracle = OracleClient(args.task)
    space = oracle.task["config_space"]
    seed = int(hashlib.sha256(f"{args.seed}|{oracle.task['instance_id']}".encode()).hexdigest()[:12], 16)
    rng = random.Random(seed)
    try:
        while oracle.trials_left > 0:
            oracle.benchmark({k: rng.choice(v) for k, v in space.items()})
    except BudgetExhausted:
        pass
    oracle.close()


if __name__ == "__main__":
    main()
