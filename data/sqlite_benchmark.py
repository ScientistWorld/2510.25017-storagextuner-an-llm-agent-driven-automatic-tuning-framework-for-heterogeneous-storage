"""Portable storage-engine benchmark for configuration tuning.

The paper's full experiments use RocksDB, CacheLib, and MySQL InnoDB. This
reproduction scales the resource target to SQLite, a real embedded storage
engine available in Python's standard library, while preserving the paper's
configuration-tuning protocol: apply a candidate configuration, run a workload,
collect logs/metrics, and evaluate throughput, p99 latency, and invalid configs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import sqlite3
import statistics
import time
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Workload:
    name: str
    read_ratio: float
    write_ratio: float
    scan_ratio: float
    operations: int = 16_000
    key_space: int = 9_000
    value_bytes: int = 48


@dataclass(frozen=True)
class Resources:
    cpu_cores: int = 2
    memory_mb: int = 1024


DEFAULT_CONFIG = {
    "cache_size_pages": 2000,
    "page_size": 4096,
    "journal_mode": "DELETE",
    "synchronous": "FULL",
    "wal_autocheckpoint": 1000,
    "mmap_size_mb": 0,
    "temp_store": "DEFAULT",
}


CONFIG_SPACE = {
    "cache_size_pages": [1000, 2000, 4000, 8000, 12000, 16000, 24000],
    "page_size": [1024, 2048, 4096, 8192, 16384],
    "journal_mode": ["DELETE", "WAL", "TRUNCATE", "MEMORY"],
    "synchronous": ["FULL", "NORMAL", "OFF"],
    "wal_autocheckpoint": [100, 500, 1000, 4000, 8000],
    "mmap_size_mb": [0, 64, 128, 256, 512],
    "temp_store": ["DEFAULT", "FILE", "MEMORY"],
}


WORKLOADS = {
    "fillrandom": Workload("fillrandom", read_ratio=0.0, write_ratio=1.0, scan_ratio=0.0),
    "readrandom": Workload("readrandom", read_ratio=0.94, write_ratio=0.01, scan_ratio=0.05),
    "mixgraph": Workload("mixgraph", read_ratio=0.72, write_ratio=0.23, scan_ratio=0.05),
}


def normalize_config(config: dict) -> dict:
    normalized = dict(DEFAULT_CONFIG)
    normalized.update(config)
    for key in ["cache_size_pages", "page_size", "wal_autocheckpoint", "mmap_size_mb"]:
        normalized[key] = int(normalized[key])
    return normalized


def validate_config(config: dict, resources: Resources) -> tuple[bool, list[str]]:
    c = normalize_config(config)
    errors: list[str] = []
    for key, values in CONFIG_SPACE.items():
        if c[key] not in values:
            errors.append(f"{key}={c[key]!r} is outside allowed values")
    cache_mb = c["cache_size_pages"] * c["page_size"] / (1024 * 1024)
    memory_mb = cache_mb + c["mmap_size_mb"] + 96
    if memory_mb > resources.memory_mb:
        errors.append(f"memory budget exceeded: {memory_mb:.1f}MB > {resources.memory_mb}MB")
    if c["journal_mode"] == "MEMORY" and c["synchronous"] == "OFF":
        errors.append("unsafe durability combination is blacklisted")
    if c["page_size"] == 16384 and c["cache_size_pages"] >= 24000:
        errors.append("oversized page/cache combination is blacklisted")
    return not errors, errors


def apply_pragmas(conn: sqlite3.Connection, config: dict) -> None:
    c = normalize_config(config)
    conn.execute(f"PRAGMA page_size={c['page_size']}")
    conn.execute(f"PRAGMA journal_mode={c['journal_mode']}")
    conn.execute(f"PRAGMA synchronous={c['synchronous']}")
    conn.execute(f"PRAGMA cache_size=-{max(64, int(c['cache_size_pages'] * c['page_size'] / 1024))}")
    conn.execute(f"PRAGMA wal_autocheckpoint={c['wal_autocheckpoint']}")
    conn.execute(f"PRAGMA mmap_size={c['mmap_size_mb'] * 1024 * 1024}")
    conn.execute(f"PRAGMA temp_store={c['temp_store']}")


def make_value(seed: int, size: int) -> bytes:
    rng = random.Random(seed)
    return bytes(rng.randrange(32, 127) for _ in range(size))


def stable_workload_seed(name: str) -> int:
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()
    return 20251025 + int(digest[:8], 16) % 1000


def prepare_db(db_path: Path, config: dict, workload: Workload) -> sqlite3.Connection:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    apply_pragmas(conn, config)
    conn.execute("CREATE TABLE kv (k INTEGER PRIMARY KEY, v BLOB NOT NULL)")
    base_rows = 0 if workload.name == "fillrandom" else workload.key_space
    batch = [(i, make_value(i, workload.value_bytes)) for i in range(base_rows)]
    if batch:
        conn.executemany("INSERT INTO kv(k, v) VALUES (?, ?)", batch)
    conn.commit()
    return conn


def benchmark(config: dict, workload: Workload, output_dir: Path) -> dict:
    resources = Resources()
    c = normalize_config(config)
    ok, errors = validate_config(c, resources)
    if not ok:
        return {
            "valid": False,
            "errors": errors,
            "throughput_ops_per_s": 0.0,
            "p99_latency_us": 1_000_000.0,
            "cpu_util": 0.0,
            "io_util": 0.0,
            "memory_used_mb": round(c["cache_size_pages"] * c["page_size"] / (1024 * 1024) + c["mmap_size_mb"], 3),
        }

    work_dir = output_dir / "sqlite_work"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)
    conn = prepare_db(work_dir / "bench.db", c, workload)
    rng = random.Random(stable_workload_seed(workload.name))
    latencies: list[float] = []
    inserted = workload.key_space
    start = time.perf_counter()
    for i in range(workload.operations):
        x = rng.random()
        op_start = time.perf_counter_ns()
        if x < workload.write_ratio or workload.name == "fillrandom":
            inserted += 1
            conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES (?, ?)", (inserted, make_value(inserted, workload.value_bytes)))
            if i % 100 == 0:
                conn.commit()
        elif x < workload.write_ratio + workload.scan_ratio:
            key = rng.randint(1, max(1, inserted))
            list(conn.execute("SELECT k, v FROM kv WHERE k >= ? ORDER BY k LIMIT 25", (key,)))
        else:
            key = rng.randint(1, max(1, inserted))
            conn.execute("SELECT v FROM kv WHERE k=?", (key,)).fetchone()
        latencies.append((time.perf_counter_ns() - op_start) / 1000.0)
    conn.commit()
    elapsed = time.perf_counter() - start
    conn.close()
    throughput = workload.operations / max(elapsed, 1e-9)
    p99 = statistics.quantiles(latencies, n=100)[98] if len(latencies) >= 100 else max(latencies)
    db_size = (work_dir / "bench.db").stat().st_size if (work_dir / "bench.db").exists() else 0
    return {
        "valid": True,
        "errors": [],
        "throughput_ops_per_s": round(throughput, 3),
        "p99_latency_us": round(p99, 3),
        "cpu_util": 0.0,
        "io_util": round(min(0.99, db_size / max(1, workload.operations * workload.value_bytes * 2)), 4),
        "memory_used_mb": round(c["cache_size_pages"] * c["page_size"] / (1024 * 1024) + c["mmap_size_mb"], 3),
    }


def run_benchmark(config_path: str, workload_name: str, output_path: str) -> None:
    output = Path(output_path)
    config = json.loads(Path(config_path).read_text())
    workload = WORKLOADS[workload_name]
    metrics = benchmark(config, workload, output.parent)
    result = {
        "workload": asdict(workload),
        "resources": asdict(Resources()),
        "config": normalize_config(config),
        "metrics": metrics,
        "log": (
            f"sqlite workload={workload.name} throughput={metrics['throughput_ops_per_s']} "
            f"ops/s p99={metrics['p99_latency_us']}us valid={metrics['valid']}"
        ),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--workload", choices=sorted(WORKLOADS), default="mixgraph")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    run_benchmark(args.config, args.workload, args.output)


if __name__ == "__main__":
    main()
