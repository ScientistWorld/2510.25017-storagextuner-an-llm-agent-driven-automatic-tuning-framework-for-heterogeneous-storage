"""Tuner-side client for the benchmark oracle used by eval/train and eval/test.

The evaluator starts every registered tuner as

    <command from the registry> --task <task.json>

with two pipe file descriptors in the environment (STX_ORACLE_IN_FD,
STX_ORACLE_OUT_FD).  `task.json` describes the instance: engine version,
workload, hardware limits, the configuration space, the default
configuration with one measured result, and the trial budget.

Each call to `benchmark(config)` runs one benchmark on the instance and
consumes one trial, whether or not the configuration is valid.  Options that
are left out keep their default value.  The reply carries `valid`, `errors`,
`metrics` (throughput, latencies, cache hit ratios, write amplification,
stalls, utilisation, memory) and a one-line `log`.  The evaluator scores the
session from its own record of these runs; nothing the tuner writes is read.
"""

from __future__ import annotations

import json
import os
from pathlib import Path


class BudgetExhausted(RuntimeError):
    pass


class OracleClient:
    def __init__(self, task_path: str | os.PathLike | None = None):
        path = Path(task_path or os.environ["STX_TASK"])
        self.task: dict = json.loads(path.read_text())
        self._in = os.fdopen(int(os.environ["STX_ORACLE_IN_FD"]), "r")
        self._out = os.fdopen(int(os.environ["STX_ORACLE_OUT_FD"]), "w", buffering=1)
        self.trials_left: int = int(self.task["budget"]["trials"])
        self.trials_used: int = 0

    def benchmark(self, config: dict) -> dict:
        if self.trials_left <= 0:
            raise BudgetExhausted("trial budget exhausted")
        self._out.write(json.dumps({"op": "benchmark", "config": config}) + "\n")
        self._out.flush()
        line = self._in.readline()
        if not line:
            raise RuntimeError("benchmark oracle closed the connection")
        reply = json.loads(line)
        if not reply.get("ok"):
            if "budget" in str(reply.get("error", "")):
                self.trials_left = 0
                raise BudgetExhausted(reply.get("error"))
            raise RuntimeError(f"oracle rejected the request: {reply.get('error')}")
        self.trials_left = int(reply["trials_left"])
        self.trials_used = int(reply["trial"])
        return reply["result"]

    def close(self) -> None:
        for f in (self._out, self._in):
            try:
                f.close()
            except OSError:
                pass


def task_argument(argv: list[str] | None = None) -> str | None:
    """Return the value passed as --task (the evaluator always passes it)."""
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    for i, a in enumerate(args):
        if a == "--task" and i + 1 < len(args):
            return args[i + 1]
        if a.startswith("--task="):
            return a.split("=", 1)[1]
    return None
