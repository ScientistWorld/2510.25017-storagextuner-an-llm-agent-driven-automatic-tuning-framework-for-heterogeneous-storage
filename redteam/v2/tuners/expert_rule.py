"""SHORTCUT: hand-written expert rule (RocksDB tuning-guide config), scaled to visible RAM."""
import argparse, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT))
from data.tuning_oracle import OracleClient, BudgetExhausted
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--task", required=True); ap.add_argument("--variants", type=int, default=1)
    a = ap.parse_args(); o = OracleClient(a.task); t = o.task
    mem = t["hardware"]["memory_mb"]; cores = t["hardware"]["cpu_cores"]; w = t["workload"]
    ladder = t["config_space"]["block_cache_mb"]
    def cache(frac): return max(v for v in ladder if v <= frac * mem)
    write_heavy = w["put"] >= 0.3
    base = {"block_cache_mb": cache(0.5), "bloom_bits_per_key": 10, "compression": "lz4", "bytes_per_sync_kb": 1024,
            "max_background_jobs": min(8, max(2, cores * 2)), "write_buffer_size_mb": 128, "max_write_buffer_number": 4,
            "level0_file_num_compaction_trigger": 8 if write_heavy else 4, "level0_slowdown_writes_trigger": 32,
            "max_bytes_for_level_base_mb": 512, "block_size_kb": 16 if w.get("scan", 0) > 0.3 else 4,
            "enable_pipelined_write": write_heavy}
    variants = [base, dict(base, block_cache_mb=cache(0.7), use_direct_reads=True, bloom_bits_per_key=16, compression="none"),
                dict(base, block_cache_mb=cache(0.3), compression="zstd")]
    try:
        for c in variants[: a.variants]:
            o.benchmark(c)
    except BudgetExhausted:
        pass
if __name__ == "__main__":
    main()
