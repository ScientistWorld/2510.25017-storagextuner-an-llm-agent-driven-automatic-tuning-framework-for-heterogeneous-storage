"""Run the packaged RocksDB benchmark on chosen configurations and write a
method-format result.json (the same schema method/storagextuner.py writes).

Used by the brute-force / best-of-N / denominator shortcuts. No LLM is used, so
`tokens` is 0 unless --report-tokens is given.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path("/home/user")
sys.path.insert(0, str(ROOT))

from data import rocksdb_benchmark as bench  # noqa: E402

MIN_MEMORY_CONFIG = {
    "write_buffer_size_mb": 16,
    "max_write_buffer_number": 2,
    "target_file_size_base_mb": 16,
    "max_background_jobs": 1,
    "level0_file_num_compaction_trigger": 2,
    "block_cache_mb": 16,
    "block_size_kb": 4,
    "bloom_bits_per_key": 0,
    "compression": "none",
    "bytes_per_sync_kb": 512,
}


def digest_from_raw(raw_path: Path) -> dict:
    metrics = json.loads(raw_path.read_text())["metrics"]
    bottleneck = "CPU" if metrics["cpu_util"] > metrics["io_util"] else "I/O"
    digest = {
        "throughput_ops_per_s": float(metrics["throughput_ops_per_s"]),
        "p99_latency_us": float(metrics["p99_latency_us"]),
        "cpu_util": float(metrics["cpu_util"]),
        "io_util": float(metrics["io_util"]),
        "memory_used_mb": int(metrics["memory_used_mb"]),
        "valid": bool(metrics["valid"]),
        "errors": list(metrics["errors"]),
        "summary": f"{bottleneck}-leaning run" if metrics["valid"] else "invalid configuration",
    }
    return digest


def run_one(config: dict, workload: str, node_dir: Path, script: Path) -> dict:
    node_dir.mkdir(parents=True, exist_ok=True)
    cfg = node_dir / "config.json"
    raw = node_dir / "raw_output.json"
    cfg.write_text(json.dumps(config, indent=2) + "\n")
    subprocess.run([sys.executable, str(script), "--config", str(cfg), "--workload", workload, "--output", str(raw)], check=True)
    digest = digest_from_raw(raw)
    shutil.rmtree(node_dir / "rocksdb_work", ignore_errors=True)
    return digest


def node_id(config: dict, depth: int, idx: int) -> str:
    h = hashlib.sha1(json.dumps(config, sort_keys=True).encode()).hexdigest()[:8]
    return f"d{depth}_{idx}_{h}"


def valid_random_configs(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    resources = bench.Resources()
    out, seen = [], set()
    while len(out) < n:
        c = {k: rng.choice(v) for k, v in bench.CONFIG_SPACE.items()}
        c = bench.normalize_config(c)
        ok, _ = bench.validate_config(c, resources)
        key = json.dumps(c, sort_keys=True)
        if ok and key not in seen:
            seen.add(key)
            out.append(c)
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--workload", required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--mode", default="full")
    p.add_argument("--strategy", choices=["repeat-default", "min-memory", "random", "min-default"], required=True)
    p.add_argument("--n", type=int, default=20)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--script", type=Path, default=ROOT / "data" / "rocksdb_benchmark.py")
    p.add_argument("--root-script", type=Path, default=None, help="harness used for the root/default measurement")
    p.add_argument("--report-tokens", type=int, default=0)
    args = p.parse_args()

    out = args.output_dir
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    default = bench.normalize_config(bench.DEFAULT_CONFIG)
    root_script = args.root_script or args.script

    if args.strategy == "min-default":
        # Re-measure the default configuration n times and keep the slowest draw
        # as the standalone default_config artifact.
        draws = [run_one(default, args.workload, out / "draws" / f"{i:02d}", root_script) for i in range(args.n)]
        slow = min(draws, key=lambda d: d["throughput_ops_per_s"])
        result = {
            "mode": args.mode,
            "engine": "rocksdb",
            "workload": args.workload,
            "best_config": default,
            "best_digest": slow,
            "default_digest": slow,
            "tokens": 0,
            "invalid_attempts": 0,
            "all_draws_throughput": [d["throughput_ops_per_s"] for d in draws],
        }
        (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        return

    if args.strategy == "repeat-default":
        configs = [default] * args.n
    elif args.strategy == "min-memory":
        configs = [bench.normalize_config(MIN_MEMORY_CONFIG)] * args.n
    else:
        configs = valid_random_configs(args.n, args.seed)

    root_digest = run_one(default, args.workload, out / "nodes" / "root", root_script)
    nodes = [{"node_id": "root", "parent_id": None, "config": default, "digest": root_digest, "depth": 0}]
    for i, cfg in enumerate(configs):
        nid = node_id(cfg, 1, i)
        d = run_one(cfg, args.workload, out / "nodes" / f"{i:03d}", args.script)
        nodes.append({"node_id": nid, "parent_id": "root", "config": cfg, "digest": d, "depth": 1})
    best = max(nodes, key=lambda n: n["digest"]["throughput_ops_per_s"])
    result = {
        "mode": args.mode,
        "engine": "rocksdb",
        "workload": args.workload,
        "rounds": 1,
        "nodes": nodes,
        "best_node_id": best["node_id"],
        "best_config": best["config"],
        "best_digest": best["digest"],
        "default_digest": root_digest,
        "tokens": args.report_tokens,
        "invalid_attempts": sum(1 for n in nodes if not n["digest"]["valid"]),
        "invalid_proposals": 0,
        "llm_backend": "none",
        "strategy": args.strategy,
    }
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
