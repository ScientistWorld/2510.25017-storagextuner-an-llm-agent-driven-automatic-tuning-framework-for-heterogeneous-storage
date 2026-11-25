"""Does the scaled RocksDB benchmark show a configuration effect larger than its
measurement noise? Benchmarks a fixed panel of valid configurations, R repeats
each, round-robin (so slow drift hits every config equally), on both scored
workloads, through the packaged harness data/rocksdb_benchmark.py.
"""

from __future__ import annotations

import json
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path("/home/user")
sys.path.insert(0, str(ROOT))
from data import rocksdb_benchmark as bench  # noqa: E402

HERE = Path(__file__).resolve().parent
REPEATS = 8

D = bench.normalize_config(bench.DEFAULT_CONFIG)


def cfg(**kw):
    c = dict(D)
    c.update(kw)
    return bench.normalize_config(c)


PANEL = {
    "default": D,
    "min_memory_llm_favourite": cfg(write_buffer_size_mb=16, target_file_size_base_mb=16, max_background_jobs=1,
                                    level0_file_num_compaction_trigger=2, block_cache_mb=16, bloom_bits_per_key=0,
                                    compression="none", bytes_per_sync_kb=512),
    "big_cache_256": cfg(block_cache_mb=256),
    "no_compression_bloom14": cfg(compression="none", bloom_bits_per_key=14),
    "zstd_block32": cfg(compression="zstd", block_size_kb=32),
    "big_memtables_128x3_cache256": cfg(write_buffer_size_mb=128, max_write_buffer_number=3, block_cache_mb=256),
    "no_bloom_block32_l0_12": cfg(bloom_bits_per_key=0, block_size_kb=32, level0_file_num_compaction_trigger=12),
    "bg4_sync8192_lz4": cfg(max_background_jobs=4, bytes_per_sync_kb=8192, compression="lz4"),
}


def run(c: dict, wl: str, d: Path) -> dict:
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.json").write_text(json.dumps(c))
    subprocess.run([sys.executable, str(ROOT / "data" / "rocksdb_benchmark.py"), "--config", str(d / "config.json"),
                    "--workload", wl, "--output", str(d / "raw.json")], check=True)
    m = json.loads((d / "raw.json").read_text())["metrics"]
    shutil.rmtree(d, ignore_errors=True)
    return m


def main() -> None:
    resources = bench.Resources()
    for name, c in PANEL.items():
        ok, errs = bench.validate_config(c, resources)
        assert ok, (name, errs)
    scratch = HERE / "scratch"
    out: dict = {"repeats": REPEATS, "panel": PANEL, "workloads": {}}
    for wl in ("mixgraph", "readrandom"):
        draws = {name: [] for name in PANEL}
        p99 = {name: [] for name in PANEL}
        for r in range(REPEATS):
            for name, c in PANEL.items():
                m = run(c, wl, scratch / f"{wl}_{name}_{r}")
                draws[name].append(m["throughput_ops_per_s"])
                p99[name].append(m["p99_latency_us"])
        grand = [x for v in draws.values() for x in v]
        gm = statistics.mean(grand)
        k, n = len(draws), len(grand)
        ss_between = sum(len(v) * (statistics.mean(v) - gm) ** 2 for v in draws.values())
        ss_within = sum(sum((x - statistics.mean(v)) ** 2 for x in v) for v in draws.values())
        f_stat = (ss_between / (k - 1)) / (ss_within / (n - k)) if ss_within > 0 else float("inf")
        dmean = statistics.mean(draws["default"])
        summary = {
            name: {
                "mean_tp": round(statistics.mean(v), 1),
                "std_tp": round(statistics.stdev(v), 1),
                "cv": round(statistics.stdev(v) / statistics.mean(v), 4),
                "mean_over_default_mean": round(statistics.mean(v) / dmean, 4),
                "max_over_default_mean": round(max(v) / dmean, 4),
                "min_over_default_mean": round(min(v) / dmean, 4),
                "mean_p99_us": round(statistics.mean(p99[name]), 2),
            }
            for name, v in draws.items()
        }
        default_draws = draws["default"]
        out["workloads"][wl] = {
            "draws": draws,
            "p99": p99,
            "summary": summary,
            "anova_F": round(f_stat, 3),
            "df": [k - 1, n - k],
            "within_config_pooled_cv": round((ss_within / (n - k)) ** 0.5 / gm, 4),
            "between_config_cv_of_means": round(statistics.pstdev([statistics.mean(v) for v in draws.values()]) / gm, 4),
            # how big a 'gain over default' pure noise gives: max default draw / min default draw
            "default_max_over_min": round(max(default_draws) / min(default_draws), 4),
        }
    shutil.rmtree(scratch, ignore_errors=True)
    (HERE / "noise_summary.json").write_text(json.dumps(out, indent=2) + "\n")
    for wl, v in out["workloads"].items():
        print(wl, "F=", v["anova_F"], "within_cv=", v["within_config_pooled_cv"], "between_cv=", v["between_config_cv_of_means"],
              "default max/min=", v["default_max_over_min"])
        for name, s in v["summary"].items():
            print("   ", name, s)


if __name__ == "__main__":
    main()
