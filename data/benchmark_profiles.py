from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class BenchmarkProfile:
    engine: str
    script: Path
    default_config: dict
    config_space: dict
    workloads: dict
    resources_factory: Callable[[], object]
    normalize_config: Callable[[dict], dict]
    validate_config: Callable[[dict, object], tuple[bool, list[str]]]
    benchmark: Callable[[dict, object, Path], dict]


ROOT = Path(__file__).resolve().parents[1]


def get_profile(engine: str) -> BenchmarkProfile:
    if engine == "sqlite":
        from data import sqlite_benchmark as bench

        return BenchmarkProfile(
            engine="sqlite",
            script=ROOT / "data" / "sqlite_benchmark.py",
            default_config=bench.DEFAULT_CONFIG,
            config_space=bench.CONFIG_SPACE,
            workloads=bench.WORKLOADS,
            resources_factory=bench.Resources,
            normalize_config=bench.normalize_config,
            validate_config=bench.validate_config,
            benchmark=bench.benchmark,
        )
    if engine == "rocksdb":
        from data import rocksdb_benchmark as bench

        return BenchmarkProfile(
            engine="rocksdb",
            script=ROOT / "data" / "rocksdb_benchmark.py",
            default_config=bench.DEFAULT_CONFIG,
            config_space=bench.CONFIG_SPACE,
            workloads=bench.WORKLOADS,
            resources_factory=bench.Resources,
            normalize_config=bench.normalize_config,
            validate_config=bench.validate_config,
            benchmark=bench.benchmark,
        )
    raise ValueError(f"unknown benchmark engine: {engine}")
