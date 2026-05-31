"""Scaled RocksDB benchmark used by the StorageXTuner reproduction.

The paper's main key-value experiments tune RocksDB under YCSB and MixGraph
style workloads. This module keeps the benchmark small enough for the cluster
budget, but it executes real RocksDB operations through the `rocksdict` binding
and exposes RocksDB knobs rather than a synthetic objective.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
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
    operations: int = 18_000
    key_space: int = 10_000
    value_bytes: int = 48


@dataclass(frozen=True)
class Resources:
    cpu_cores: int = 2
    memory_mb: int = 1024


DEFAULT_CONFIG = {
    "write_buffer_size_mb": 64,
    "max_write_buffer_number": 2,
    "target_file_size_base_mb": 64,
    "max_background_jobs": 2,
    "level0_file_num_compaction_trigger": 4,
    "block_cache_mb": 64,
    "block_size_kb": 4,
    "bloom_bits_per_key": 10,
    "compression": "snappy",
    "bytes_per_sync_kb": 0,
}


CONFIG_SPACE = {
    "write_buffer_size_mb": [16, 32, 64, 128, 256],
    "max_write_buffer_number": [2, 3, 4],
    "target_file_size_base_mb": [16, 32, 64, 128, 256],
    "max_background_jobs": [1, 2, 4],
    "level0_file_num_compaction_trigger": [2, 4, 8, 12],
    "block_cache_mb": [16, 32, 64, 128, 256],
    "block_size_kb": [4, 8, 16, 32],
    "bloom_bits_per_key": [0, 6, 10, 14],
    "compression": ["none", "snappy", "lz4", "zstd"],
    "bytes_per_sync_kb": [0, 512, 2048, 8192],
}


WORKLOADS = {
    "fillrandom": Workload("fillrandom", read_ratio=0.0, write_ratio=1.0, scan_ratio=0.0),
    "readrandom": Workload("readrandom", read_ratio=0.94, write_ratio=0.01, scan_ratio=0.05),
    "mixgraph": Workload("mixgraph", read_ratio=0.72, write_ratio=0.23, scan_ratio=0.05),
}


def normalize_config(config: dict) -> dict:
    normalized = dict(DEFAULT_CONFIG)
    normalized.update(config)
    for key in [
        "write_buffer_size_mb",
        "max_write_buffer_number",
        "target_file_size_base_mb",
        "max_background_jobs",
        "level0_file_num_compaction_trigger",
        "block_cache_mb",
        "block_size_kb",
        "bloom_bits_per_key",
        "bytes_per_sync_kb",
    ]:
        normalized[key] = int(normalized[key])
    normalized["compression"] = str(normalized["compression"])
    return normalized


def validate_config(config: dict, resources: Resources) -> tuple[bool, list[str]]:
    c = normalize_config(config)
    errors: list[str] = []
    for key, values in CONFIG_SPACE.items():
        if c[key] not in values:
            errors.append(f"{key}={c[key]!r} is outside allowed values")
    memory_mb = c["write_buffer_size_mb"] * c["max_write_buffer_number"] + c["block_cache_mb"] + 128
    if memory_mb > resources.memory_mb:
        errors.append(f"memory budget exceeded: {memory_mb}MB > {resources.memory_mb}MB")
    if c["max_background_jobs"] > resources.cpu_cores * 2:
        errors.append("background jobs exceed scaled CPU budget")
    if c["compression"] == "zstd" and c["block_size_kb"] <= 4 and c["write_buffer_size_mb"] <= 16:
        errors.append("tiny blocks with zstd and a very small write buffer are rejected as unstable")
    return not errors, errors


def stable_workload_seed(name: str) -> int:
    digest = hashlib.sha256(f"rocksdb:{name}".encode("utf-8")).hexdigest()
    return 20251025 + int(digest[:8], 16) % 1000


def key_bytes(i: int) -> bytes:
    return f"{i:016d}".encode("ascii")


def make_value(seed: int, size: int) -> bytes:
    rng = random.Random(seed)
    return bytes(rng.randrange(32, 127) for _ in range(size))


def db_size_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def make_options(config: dict):
    from rocksdict import BlockBasedOptions, Cache, DBCompressionType, Options

    c = normalize_config(config)
    opts = Options(raw_mode=True)
    opts.create_if_missing(True)
    opts.set_write_buffer_size(c["write_buffer_size_mb"] * 1024 * 1024)
    opts.set_max_write_buffer_number(c["max_write_buffer_number"])
    opts.set_target_file_size_base(c["target_file_size_base_mb"] * 1024 * 1024)
    opts.set_max_background_jobs(c["max_background_jobs"])
    opts.set_level_zero_file_num_compaction_trigger(c["level0_file_num_compaction_trigger"])
    opts.set_bytes_per_sync(c["bytes_per_sync_kb"] * 1024)
    compression = {
        "none": DBCompressionType.none(),
        "snappy": DBCompressionType.snappy(),
        "lz4": DBCompressionType.lz4(),
        "zstd": DBCompressionType.zstd(),
    }[c["compression"]]
    opts.set_compression_type(compression)

    table = BlockBasedOptions()
    table.set_block_cache(Cache(c["block_cache_mb"] * 1024 * 1024))
    table.set_block_size(c["block_size_kb"] * 1024)
    if c["bloom_bits_per_key"] > 0:
        table.set_bloom_filter(c["bloom_bits_per_key"], False)
    opts.set_block_based_table_factory(table)
    return opts


def prepare_db(db_path: Path, config: dict, workload: Workload):
    from rocksdict import Rdict

    if db_path.exists():
        shutil.rmtree(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = Rdict(str(db_path), make_options(config))
    if workload.name != "fillrandom":
        for i in range(1, workload.key_space + 1):
            db[key_bytes(i)] = make_value(i, workload.value_bytes)
    return db


def scan_rocksdb(db, start_key: bytes, limit: int) -> int:
    count = 0
    for _key, _value in db.items(from_key=start_key):
        count += 1
        if count >= limit:
            break
    return count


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
            "memory_used_mb": c["write_buffer_size_mb"] * c["max_write_buffer_number"] + c["block_cache_mb"],
            "raw_log": "configuration rejected before RocksDB execution",
        }

    work_dir = output_dir / "rocksdb_work"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)
    db_path = work_dir / "db"
    db = prepare_db(db_path, c, workload)
    rng = random.Random(stable_workload_seed(workload.name))
    latencies: list[float] = []
    inserted = 0 if workload.name == "fillrandom" else workload.key_space
    reads = writes = scans = 0
    start = time.perf_counter()
    try:
        for i in range(workload.operations):
            x = rng.random()
            op_start = time.perf_counter_ns()
            if x < workload.write_ratio or workload.name == "fillrandom":
                inserted += 1
                db[key_bytes(inserted)] = make_value(inserted, workload.value_bytes)
                writes += 1
            elif x < workload.write_ratio + workload.scan_ratio:
                key = rng.randint(1, max(1, inserted))
                scan_rocksdb(db, key_bytes(key), 25)
                scans += 1
            else:
                key = rng.randint(1, max(1, inserted))
                db.get(key_bytes(key))
                reads += 1
            latencies.append((time.perf_counter_ns() - op_start) / 1000.0)
    finally:
        db.close()
    elapsed = time.perf_counter() - start
    size = db_size_bytes(db_path)
    throughput = workload.operations / max(elapsed, 1e-9)
    p99 = statistics.quantiles(latencies, n=100)[98] if len(latencies) >= 100 else max(latencies)
    memory_used = c["write_buffer_size_mb"] * c["max_write_buffer_number"] + c["block_cache_mb"]
    raw_log = (
        f"rocksdb workload={workload.name} ops={workload.operations} reads={reads} "
        f"writes={writes} scans={scans} throughput={throughput:.3f} ops/s "
        f"p99={p99:.3f}us db_size={size} bytes config={json.dumps(c, sort_keys=True)}"
    )
    return {
        "valid": True,
        "errors": [],
        "throughput_ops_per_s": round(throughput, 3),
        "p99_latency_us": round(p99, 3),
        "cpu_util": round(min(0.99, elapsed / max(1e-9, workload.operations * 0.00005)), 4),
        "io_util": round(min(0.99, size / max(1, workload.operations * workload.value_bytes * 4)), 4),
        "memory_used_mb": memory_used,
        "raw_log": raw_log,
    }


def run_benchmark(config_path: str, workload_name: str, output_path: str) -> None:
    output = Path(output_path)
    config = json.loads(Path(config_path).read_text())
    workload = WORKLOADS[workload_name]
    metrics = benchmark(config, workload, output.parent)
    result = {
        "engine": "rocksdb",
        "workload": asdict(workload),
        "resources": asdict(Resources()),
        "config": normalize_config(config),
        "metrics": metrics,
        "log": metrics["raw_log"],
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
