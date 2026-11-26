"""Deterministic performance model of a RocksDB-style LSM key-value engine.

Given a configuration (RocksDB option names) and a benchmark instance
(workload, hardware, engine version), returns the steady-state metrics a
db_bench run would report.  No wall clock is involved: every number is a
closed-form function of the configuration and the instance, so results do not
depend on machine load.

Mechanisms modelled (all standard RocksDB behaviour):
  * memory accounting (block cache, memtables, pinned index/filter blocks,
    per-file and per-thread overheads) with swap slow-down and OOM kill;
  * leveled LSM shape and write amplification (flush, L0->L1, deeper levels,
    dynamic level sizing);
  * point-lookup path: memtables, L0 files, one file per level, bloom filter
    false-positive rates, optimize_filters_for_hits;
  * block cache (uncompressed) and OS page cache (compressed) hit rates under
    a skewed key popularity, block-size effects, index/filter blocks charged
    to the cache, direct reads;
  * compression ratio and (de)compression CPU per codec;
  * compaction capacity (background job split, CPU, device bandwidth),
    L0 / memtable write stalls and their latency spikes;
  * write-path serialisation and pipelined writes; bytes_per_sync smoothing;
  * a closed-loop throughput bound over CPU, device, compaction, write path
    and client concurrency, and a p99 latency from the per-operation latency
    mixture.
"""

from __future__ import annotations

import hashlib
import math

MB = 1024 * 1024

KNOB_SPACE = {
    "write_buffer_size_mb": [8, 16, 32, 64, 128, 256, 512],
    "max_write_buffer_number": [2, 3, 4, 6, 8],
    "min_write_buffer_number_to_merge": [1, 2, 3],
    "level0_file_num_compaction_trigger": [2, 4, 8, 12, 16],
    "level0_slowdown_writes_trigger": [8, 20, 32, 48],
    "target_file_size_base_mb": [8, 16, 32, 64, 128, 256],
    "max_bytes_for_level_base_mb": [64, 128, 256, 512, 1024],
    "max_bytes_for_level_multiplier": [4, 6, 8, 10, 12],
    "max_background_jobs": [1, 2, 3, 4, 6, 8],
    "block_cache_mb": [8, 32, 64, 128, 256, 512, 1024, 2048, 3072, 4096],
    "block_size_kb": [4, 8, 16, 32, 64],
    "bloom_bits_per_key": [0, 4, 6, 8, 10, 12, 16, 20],
    "cache_index_and_filter_blocks": [False, True],
    "compression": ["none", "snappy", "lz4", "zstd"],
    "bytes_per_sync_kb": [0, 256, 1024, 4096],
    "use_direct_reads": [False, True],
    "enable_pipelined_write": [False, True],
    "optimize_filters_for_hits": [False, True],
}


def default_config(version: dict) -> dict:
    cfg = {
        "write_buffer_size_mb": 64,
        "max_write_buffer_number": 2,
        "min_write_buffer_number_to_merge": 1,
        "level0_file_num_compaction_trigger": 4,
        "level0_slowdown_writes_trigger": 20,
        "target_file_size_base_mb": 64,
        "max_bytes_for_level_base_mb": 256,
        "max_bytes_for_level_multiplier": 10,
        "max_background_jobs": 2,
        "block_cache_mb": 8,
        "block_size_kb": 4,
        "bloom_bits_per_key": 0,
        "cache_index_and_filter_blocks": False,
        "compression": "snappy",
        "bytes_per_sync_kb": 0,
        "use_direct_reads": False,
        "enable_pipelined_write": False,
        "optimize_filters_for_hits": False,
    }
    cfg.update(version.get("defaults", {}))
    return cfg


# ----------------------------------------------------------------------------
# validation
# ----------------------------------------------------------------------------


def check_config(config, version: dict) -> tuple[dict | None, list[str]]:
    """Return (normalized config, errors).  Missing knobs take the default."""
    if not isinstance(config, dict):
        return None, ["configuration must be a JSON object of option -> value"]
    errors: list[str] = []
    cfg = default_config(version)
    for key, value in config.items():
        if key not in KNOB_SPACE:
            errors.append(f"unrecognized option {key!r}")
            continue
        allowed = KNOB_SPACE[key]
        if isinstance(allowed[0], bool):
            if not isinstance(value, bool):
                errors.append(f"{key} must be a boolean, got {value!r}")
                continue
        elif isinstance(allowed[0], str):
            if not isinstance(value, str):
                errors.append(f"{key} must be one of {allowed}, got {value!r}")
                continue
        else:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
                errors.append(f"{key} must be an integer, got {value!r}")
                continue
            value = int(value)
        if value not in allowed:
            errors.append(f"{key}={value!r} is not a supported value {allowed}")
            continue
        cfg[key] = value
    if errors:
        return None, errors
    if cfg["level0_slowdown_writes_trigger"] < cfg["level0_file_num_compaction_trigger"]:
        errors.append("Invalid argument: level0_slowdown_writes_trigger must be >= level0_file_num_compaction_trigger")
    if cfg["min_write_buffer_number_to_merge"] >= cfg["max_write_buffer_number"]:
        errors.append("Invalid argument: min_write_buffer_number_to_merge must be < max_write_buffer_number")
    if errors:
        return None, errors
    return cfg, []


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------


def zipf_mass(x: float, n: float, theta: float) -> float:
    """Fraction of accesses that go to the hottest x of n keys (continuous Zipf)."""
    if x <= 0:
        return 0.0
    if x >= n:
        return 1.0
    a = 1.0 - theta
    if abs(a) < 1e-3:
        return math.log1p(x) / math.log1p(n)
    return ((1.0 + x) ** a - 1.0) / ((1.0 + n) ** a - 1.0)


def coverage(slots: float, keys_per_slot: float, n: float, theta: float) -> float:
    """Hit ratio of a cache holding `slots` blocks of `keys_per_slot` keys each.

    The hottest keys pull their (otherwise random) blocks into the cache; the
    other keys in a cached block ride along with average popularity.
    """
    if slots <= 0:
        return 0.0
    if slots * keys_per_slot >= n:
        return 1.0
    x = min(slots, n)
    m = zipf_mass(x, n, theta)
    extra = (1.0 - m) * min(1.0, x * max(0.0, keys_per_slot - 1.0) / max(1.0, n - x))
    return min(1.0, m + extra)


def poisson_pmf(lam: float, kmax: int) -> list[float]:
    probs = []
    p = math.exp(-lam)
    for k in range(kmax + 1):
        probs.append(p)
        p = p * lam / (k + 1)
    tail = max(0.0, 1.0 - sum(probs))
    probs[-1] += tail
    return probs


def lognormal_mixture_quantile(mixture, q, sigma):
    """q-quantile of a mixture of lognormals centred (median) on each latency."""
    total = sum(wt for _, wt in mixture)
    comps = [(math.log(max(1e-3, lat)), wt / total) for lat, wt in mixture if wt > 0]

    def cdf(log_t):
        return sum(wt * 0.5 * math.erfc(-(log_t - mu) / (sigma * math.sqrt(2.0))) for mu, wt in comps)

    lo = min(mu for mu, _ in comps) - 6 * sigma
    hi = max(mu for mu, _ in comps) + 6 * sigma
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if cdf(mid) < q:
            lo = mid
        else:
            hi = mid
    return math.exp(0.5 * (lo + hi))


def softmin(values: list[float], k: float = 4.0) -> float:
    return sum(v ** (-k) for v in values) ** (-1.0 / k)


# ----------------------------------------------------------------------------
# the model
# ----------------------------------------------------------------------------


def memory_mb(cfg: dict, inst: dict, version: dict, derived: dict | None = None) -> float:
    d = derived or lsm_shape(cfg, inst, version)
    w = inst["workload"]
    mem = cfg["block_cache_mb"] * version["cache_mem_overhead"]
    mem += cfg["write_buffer_size_mb"] * cfg["max_write_buffer_number"] * version["memtable_mem_overhead"]
    if not cfg["cache_index_and_filter_blocks"]:
        mem += d["meta_bytes"] / MB
    mem += version["base_overhead_mb"]
    mem += d["num_files"] * version["per_file_kb"] / 1024.0
    mem += w["client_threads"] * 2.0
    return mem


def lsm_shape(cfg: dict, inst: dict, version: dict) -> dict:
    w = inst["workload"]
    h = inst["hidden"]
    n_keys = float(w["num_keys"])
    entry_raw = w["key_bytes"] + w["value_bytes"]
    entry = entry_raw + 12.0
    block = cfg["block_size_kb"] * 1024.0
    comp = h["compressibility"]
    blk = (16384.0 / block) ** 0.08
    codec = cfg["compression"]
    k = version["codec_ratio"][codec]
    ratio = 1.0 if codec == "none" else min(1.0, k[0] + k[1] * comp * blk)
    data_raw = n_keys * entry
    data = data_raw * ratio
    base = cfg["max_bytes_for_level_base_mb"] * MB
    mult = float(cfg["max_bytes_for_level_multiplier"])
    if data <= base:
        levels_cont = 1.0
    else:
        levels_cont = 1.0 + math.log(data / base) / math.log(mult)
    levels = min(7, max(1, math.ceil(levels_cont - 1e-9)))
    if version["dynamic_level_bytes"]:
        levels_eff = max(1.0, levels_cont)
    else:
        levels_eff = float(levels)
    last_frac = 1.0 if levels == 1 else (mult - 1.0) / mult
    tfs = cfg["target_file_size_base_mb"] * MB
    num_files = data / tfs + cfg["level0_file_num_compaction_trigger"]
    bits = cfg["bloom_bits_per_key"]
    filter_keys = n_keys * ((1.0 - last_frac) if cfg["optimize_filters_for_hits"] else 1.0)
    filter_bytes = filter_keys * bits / 8.0 * version["filter_space_factor"]
    index_bytes = (data_raw / block) * (w["key_bytes"] + version["index_entry_bytes"])
    return {
        "entry_raw": entry_raw,
        "entry": entry,
        "ratio": ratio,
        "data_raw": data_raw,
        "data": data,
        "levels": levels,
        "levels_eff": levels_eff,
        "last_frac": last_frac,
        "num_files": num_files,
        "filter_bytes": filter_bytes,
        "index_bytes": index_bytes,
        "meta_bytes": filter_bytes + index_bytes,
        "block": block,
    }


def simulate(cfg: dict, inst: dict, version: dict) -> dict:
    """Noise-free steady-state metrics of one benchmark run (cfg must be valid)."""
    w = inst["workload"]
    hw = inst["hardware"]
    h = inst["hidden"]
    V = version
    d = lsm_shape(cfg, inst, V)

    n_keys = float(w["num_keys"])
    threads = float(w["client_threads"])
    cores = float(hw["cpu_cores"])
    f_get, f_put, f_scan = w["get"], w["put"], w["scan"]
    scan_len = float(w.get("scan_length", 0) or 0)
    theta = h["zipf_theta"]
    speed = h["cpu_speed"] * V["cpu_scale"]
    entry_raw, entry, ratio, block = d["entry_raw"], d["entry"], d["ratio"], d["block"]
    codec = cfg["compression"]
    comp_bps = V["compress_mbps"][codec] * MB * speed
    decomp_bps = V["decompress_mbps"][codec] * MB * speed

    # ---------------- memory ----------------
    mem = memory_mb(cfg, inst, V, d)
    # usable memory: the cgroup limit minus what the benchmark host itself holds
    # (unknown to the tuner; part of the deployment)
    avail = hw["memory_mb"] * h.get("memory_headroom", 1.0) - V["os_reserve_mb"]
    swap = hw.get("swap_mb", 0)
    oom = mem > avail + swap
    swapping = max(0.0, (mem - avail) / mem) if mem > avail else 0.0
    page_cache_bytes = 0.0
    if not cfg["use_direct_reads"]:
        page_cache_bytes = max(0.0, avail - mem) * MB * (1.0 - 0.35 * min(1.0, f_put * 1.5))

    # ---------------- caches ----------------
    keys_per_block = block / entry
    cache_bytes = cfg["block_cache_mb"] * MB
    meta = d["meta_bytes"]
    if cfg["cache_index_and_filter_blocks"]:
        meta_hit = min(1.0, (0.9 * cache_bytes / max(1.0, meta))) ** 0.5 if meta > 0 else 1.0
        meta_hit = min(0.999, meta_hit)
        data_cache = max(0.0, cache_bytes - min(meta, 0.9 * cache_bytes))
    else:
        meta_hit = 1.0
        data_cache = cache_bytes
    bc_slots = data_cache / (block + V["bc_entry_overhead"])
    h_bc = coverage(bc_slots, keys_per_block, n_keys, theta) * V["cache_policy_eff"]
    if page_cache_bytes > 0:
        pc_slots = page_cache_bytes / (block * ratio + 2048.0)
        h_pc_total = coverage(pc_slots, keys_per_block, n_keys, theta) * 0.95
    else:
        h_pc_total = 0.0
    h_total = max(h_bc, h_pc_total)
    h_pc = h_total - h_bc
    p_dev = 1.0 - h_total

    dev_lat = h["device_read_lat_us"]
    rbw = h["device_read_mbps"] * MB
    wbw = h["device_write_mbps"] * MB
    iops = h["device_iops"]

    # ---------------- per access costs (us) ----------------
    contention = V["bc_contention_us"] * max(0.0, threads - 1.0) / 8.0
    bc_hit_us = (V["bc_hit_us"] + contention) / speed
    decomp_us = (block / decomp_bps) * 1e6 if codec != "none" else block / (6e9) * 1e6
    copy_us = (block * ratio) / 4e9 * 1e6
    insert_us = (V["bc_insert_us"] + contention) / speed
    pc_us = (V["syscall_us"] / speed) + copy_us + decomp_us + insert_us
    dev_cpu_us = (V["syscall_us"] * (0.6 if cfg["use_direct_reads"] else 1.0)) / speed + decomp_us + insert_us
    dev_io_us = dev_lat + (block * ratio) / rbw * 1e6
    data_access_cpu = h_bc * bc_hit_us + h_pc * pc_us + p_dev * dev_cpu_us

    tfs_bytes = cfg["target_file_size_base_mb"] * MB
    keys_per_file = max(1.0, tfs_bytes / max(1.0, entry * ratio))
    if cfg["cache_index_and_filter_blocks"]:
        meta_block_bytes = keys_per_file * cfg["bloom_bits_per_key"] / 8.0 * V["filter_space_factor"]
        meta_block_bytes += (tfs_bytes / ratio / block) * (w["key_bytes"] + V["index_entry_bytes"]) * 0.25
        meta_miss_io = dev_lat + meta_block_bytes / rbw * 1e6
        meta_miss_cpu = (V["syscall_us"] + meta_block_bytes / 2e9 * 1e6) / speed
    else:
        meta_miss_io = 0.0
        meta_miss_cpu = 0.0
    meta_access_cpu = V["meta_access_us"] / speed + (1.0 - meta_hit) * meta_miss_cpu
    meta_access_io = (1.0 - meta_hit) * meta_miss_io

    # ---------------- LSM / write path ----------------
    wb_bytes = cfg["write_buffer_size_mb"] * MB
    nwb = cfg["max_write_buffer_number"]
    merge = cfg["min_write_buffer_number_to_merge"]
    trig = cfg["level0_file_num_compaction_trigger"]
    slow = cfg["level0_slowdown_writes_trigger"]
    base = cfg["max_bytes_for_level_base_mb"] * MB
    mult = float(cfg["max_bytes_for_level_multiplier"])
    flush_file = wb_bytes * merge * V["memtable_fill"] * ratio
    l0_l1 = 1.0 + min(25.0, min(base, d["data"]) / max(1.0, trig * flush_file))
    deeper = max(0.0, d["levels_eff"] - 1.0) * (mult + 1.0) / 2.0 * V["level_wa_factor"]
    wa = 1.0 + l0_l1 + deeper
    wb_entries = max(1.0, wb_bytes / entry)

    jobs = cfg["max_background_jobs"]
    flush_threads = max(1, jobs // 4)
    comp_threads = max(1, jobs - flush_threads)
    merge_bps = V["merge_mbps"] * MB * speed
    per_out_byte_us = 1e6 * ((1.0 / ratio) / decomp_bps + (1.0 / ratio) / comp_bps + (1.0 / ratio) / merge_bps) if codec != "none" \
        else 1e6 * (1.0 / merge_bps + 1.0 / (6e9))
    flush_byte_us = 1e6 * ((1.0 / ratio) / comp_bps + (1.0 / ratio) / (2.0 * merge_bps)) if codec != "none" else 1e6 / (2.0 * merge_bps)
    sync_us_per_byte = 0.0
    if cfg["bytes_per_sync_kb"] > 0:
        sync_us_per_byte = V["sync_call_us"] / (cfg["bytes_per_sync_kb"] * 1024.0)
    ingest_c = entry * ratio  # compressed bytes ingested per put
    bg_cpu_per_put = ingest_c * (flush_byte_us + (wa - 1.0) * per_out_byte_us) / speed \
        + ingest_c * wa * sync_us_per_byte
    bg_cpu = f_put * bg_cpu_per_put

    wal_us = (V["wal_us"] + entry_raw / 1e3) / speed
    mem_ins_us = V["memtable_insert_us"] * (1.0 + 0.06 * math.log2(wb_entries)) / speed
    put_cpu = wal_us + mem_ins_us
    if cfg["enable_pipelined_write"]:
        serial_us = max(wal_us, 0.5 * mem_ins_us) * 1.1
        put_cpu *= 1.05
    else:
        serial_us = wal_us + 0.5 * mem_ins_us
    serial_us /= (1.0 + 0.12 * min(threads * max(f_put, 0.0), 8.0))  # group commit

    comp_speed = 1e6 / per_out_byte_us * speed  # output bytes / s per compaction thread
    comp_cap = min(comp_threads, max(1.0, cores)) * comp_speed
    flush_speed = 1e6 / flush_byte_us * speed
    comp_demand_per_op = f_put * ingest_c * max(0.0, wa - 1.0)
    flush_demand_per_op = f_put * ingest_c

    flush_time = (wb_bytes * ratio) / max(1.0, flush_speed * flush_threads)

    def capacity(x: float) -> tuple[float, dict]:
        """Throughput the system can sustain when offered load x (ops/s).

        Decreasing in x: more load -> more compaction pressure (more L0 files
        per lookup, more active background threads), more write stalls.
        """
        rho_comp = min(1.2, x * comp_demand_per_op / comp_cap) if comp_demand_per_op > 0 else 0.0
        n_l0 = trig * 0.55 + max(0.0, min(1.0, (rho_comp - 0.7) / 0.3)) * (slow - trig) * 0.5
        n_mem = 1.0 + (merge - 1) * 0.5 + 0.35
        mem_probe = V["memtable_probe_us"] * (1.0 + 0.05 * math.log2(wb_entries)) * n_mem / speed
        runs = n_l0 + d["levels"]
        bits = cfg["bloom_bits_per_key"]
        fpr = V["fpr_base"] ** bits if bits > 0 else 1.0
        probes_last = max(0.0, runs - 1.0)
        probes_upper = max(0.0, runs * 0.45)
        probes = 0.88 * probes_last + 0.12 * probes_upper
        miss = h["missing_key_ratio"]
        # data-block accesses per get
        found_acc = 1.0 + probes * fpr
        if cfg["optimize_filters_for_hits"] and bits > 0:
            missing_acc = (runs - 1.0) * fpr + 1.0
        else:
            missing_acc = runs * fpr
        acc_get = (1.0 - miss) * found_acc + miss * missing_acc
        filt_checks = runs if bits > 0 else 0.0
        get_cpu = V["get_base_us"] / speed + mem_probe + filt_checks * V["bloom_probe_us"] / speed \
            + acc_get * (data_access_cpu + meta_access_cpu)
        get_dev_reads = acc_get * p_dev + acc_get * (1.0 - meta_hit)
        get_io = acc_get * (p_dev * dev_io_us + meta_access_io)

        if f_scan > 0:
            seek_runs = n_mem + n_l0 + d["levels"]
            blocks = scan_len * entry / block + 0.5
            seq_dev = p_dev * 0.35  # readahead turns most sequential block reads into hits
            scan_cpu = seek_runs * (V["seek_run_us"] / speed + data_access_cpu + meta_access_cpu) \
                + scan_len * V["next_us"] * (1.0 + 0.12 * seek_runs) / speed \
                + blocks * (h_bc * bc_hit_us + (1.0 - h_bc) * (pc_us if not cfg["use_direct_reads"] else dev_cpu_us))
            scan_dev_reads = seek_runs * p_dev + blocks * seq_dev
            scan_io = seek_runs * (p_dev * dev_io_us + meta_access_io) + blocks * seq_dev * dev_io_us
        else:
            scan_cpu = scan_io = scan_dev_reads = 0.0

        fg_cpu = f_get * get_cpu + f_put * put_cpu + f_scan * scan_cpu
        dev_reads = f_get * get_dev_reads + f_scan * scan_dev_reads
        io_wait = f_get * get_io + f_scan * scan_io

        # write stalls: L0 slowdown under compaction pressure, memtable stalls
        # when flushes cannot drain the immutable memtables in time
        slack = slow - trig
        p_l0 = 0.25 * min(1.0, rho_comp) ** 8 * (16.0 / (slack + 4.0))
        ingest_raw = x * f_put * entry_raw
        u_mem = ingest_raw * flush_time / (wb_bytes * max(1, nwb - merge)) if f_put > 0 else 0.0
        p_mem = min(0.5, 0.4 * min(1.5, u_mem) ** 4)
        stall_us = p_l0 * V["slowdown_delay_us"] + p_mem * flush_time * 1e6 * 0.5

        bounds = []
        active_bg = comp_threads * min(1.0, rho_comp * 1.3) + flush_threads * min(1.0, 0.2 + rho_comp)
        oversub = 1.0 / (1.0 + 0.04 * max(0.0, threads + active_bg - cores))
        cpu_cap = cores * 1e6 * oversub
        bounds.append(cpu_cap / max(1e-9, fg_cpu + bg_cpu))
        read_bytes = dev_reads * block * ratio + comp_demand_per_op
        write_bytes = f_put * entry_raw + flush_demand_per_op + comp_demand_per_op
        dev_busy = dev_reads / iops + read_bytes / rbw + write_bytes / wbw
        bounds.append(1.0 / max(1e-12, dev_busy))
        if comp_demand_per_op > 0:
            bounds.append(comp_cap / comp_demand_per_op)
        if flush_demand_per_op > 0:
            bounds.append(flush_threads * flush_speed / flush_demand_per_op)
        if f_put > 0:
            bounds.append(1e6 / (f_put * serial_us))
        lat_service = fg_cpu + io_wait + f_put * stall_us
        bounds.append(threads * 1e6 / max(1e-9, lat_service))
        return softmin(bounds), dict(fg_cpu=fg_cpu, bg_cpu=bg_cpu, cpu_cap=cpu_cap, dev_busy=dev_busy,
                                     n_l0=n_l0, p_l0=p_l0, p_mem=p_mem, get_cpu=get_cpu, get_io=get_io,
                                     get_dev_reads=get_dev_reads, scan_cpu=scan_cpu, scan_io=scan_io,
                                     scan_dev_reads=scan_dev_reads, put_cpu=put_cpu, stall_us=stall_us,
                                     flush_time=flush_time, runs=runs, rho_comp=rho_comp)

    # self-consistent throughput: x = capacity(x), capacity decreasing in x
    hi, _ = capacity(1.0)
    lo_log, hi_log = 0.0, math.log(max(2.0, hi))
    for _ in range(48):
        mid = 0.5 * (lo_log + hi_log)
        cap, _ = capacity(math.exp(mid))
        if cap >= math.exp(mid):
            lo_log = mid
        else:
            hi_log = mid
    x_star = math.exp(lo_log)
    _, result = capacity(x_star)
    result["x"] = x_star
    rho_comp = result["rho_comp"]

    x = result["x"]
    rho_cpu = min(0.999, x * (result["fg_cpu"] + result["bg_cpu"]) / result["cpu_cap"])
    rho_dev = min(0.98, x * result["dev_busy"])
    if swapping > 0:
        x = x / (1.0 + 30.0 * swapping)

    # ---------------- latency distribution ----------------
    q_dev = 1.0 + rho_dev / (1.0 - rho_dev + 0.05)
    run_queue = max(1.0, (threads + comp_threads * min(1.0, rho_comp)) / cores)
    q_cpu = 1.0 + (run_queue - 1.0) * rho_cpu * 0.6
    dev_unit = dev_io_us * q_dev
    burst_p = 0.0
    if cfg["bytes_per_sync_kb"] == 0:
        burst_p += 0.002 + 0.03 * min(1.0, x * (f_put * entry_raw + flush_demand_per_op + comp_demand_per_op) / wbw)
    burst_p += 0.0015 * (cfg["target_file_size_base_mb"] / 64.0) * min(1.0, rho_comp)
    burst_us = V["writeback_burst_us"]

    mixture: list[tuple[float, float]] = []

    def add_reads(weight, cpu_us, lam):
        if weight <= 0:
            return
        probs = poisson_pmf(max(0.0, lam), 10)
        for k, p in enumerate(probs):
            if p <= 1e-7:
                continue
            base_lat = cpu_us * q_cpu + k * dev_unit
            mixture.append((base_lat, weight * p * (1.0 - burst_p)))
            mixture.append((base_lat + burst_us, weight * p * burst_p))

    add_reads(f_get, result["get_cpu"], result["get_dev_reads"])
    add_reads(f_scan, result["scan_cpu"], result["scan_dev_reads"])
    if f_put > 0:
        p_stall = min(0.9, result["p_l0"] + result["p_mem"])
        put_lat = result["put_cpu"] * q_cpu + V["wal_sync_jitter_us"]
        stall_delay = (result["p_l0"] * V["slowdown_delay_us"] + result["p_mem"] * result["flush_time"] * 1e6 * 0.5) / p_stall if p_stall > 0 else 0.0
        mixture.append((put_lat, f_put * (1.0 - p_stall) * (1.0 - burst_p)))
        mixture.append((put_lat + burst_us * 0.5, f_put * (1.0 - p_stall) * burst_p))
        if p_stall > 0:
            mixture.append((put_lat + stall_delay, f_put * p_stall))
    p99 = lognormal_mixture_quantile(mixture, 0.99, V["latency_sigma"])
    if swapping > 0:
        p99 *= 1.0 + 100.0 * swapping
    avg_lat = threads * 1e6 / x

    return {
        "oom": oom,
        "throughput_ops_per_s": x,
        "avg_latency_us": avg_lat,
        "p99_latency_us": p99,
        "block_cache_hit_ratio": h_bc,
        "page_cache_hit_ratio": h_pc,
        "device_reads_per_op": (f_get * result["get_dev_reads"] + f_scan * result["scan_dev_reads"]),
        "write_amplification": wa if f_put > 0 else 0.0,
        "write_stall_fraction": min(1.0, result["p_l0"] + result["p_mem"]) if f_put > 0 else 0.0,
        "l0_files": result["n_l0"],
        "lsm_levels": d["levels"],
        "cpu_util": rho_cpu,
        "io_util": rho_dev,
        "compaction_util": min(1.0, rho_comp),
        "memory_used_mb": mem,
        "swap_used_mb": max(0.0, mem - avail),
        "db_size_mb": d["data"] / MB,
        "compression_ratio": ratio,
    }


# ----------------------------------------------------------------------------
# measurement noise (deterministic, paired across methods)
# ----------------------------------------------------------------------------


def gauss(seed_text: str) -> tuple[float, float]:
    digest = hashlib.sha256(seed_text.encode()).digest()
    u1 = (int.from_bytes(digest[:8], "big") + 1) / (2**64 + 2)
    u2 = (int.from_bytes(digest[8:16], "big") + 1) / (2**64 + 2)
    r = math.sqrt(-2.0 * math.log(u1))
    return r * math.cos(2 * math.pi * u2), r * math.sin(2 * math.pi * u2)


def canonical(cfg: dict) -> str:
    import json
    return json.dumps(cfg, sort_keys=True, separators=(",", ":"))

# ----------------------------------------------------------------------------
# engine versions exercised by the train slice
# ----------------------------------------------------------------------------

VERSIONS = {'7.10': {'defaults': {'block_cache_mb': 8},
          'cpu_scale': 1.0,
          'codec_ratio': {'snappy': (0.12, 1.3), 'lz4': (0.1, 1.28), 'zstd': (0.0, 1.0), 'none': (1.0, 0.0)},
          'compress_mbps': {'none': 6000, 'snappy': 430, 'lz4': 520, 'zstd': 105},
          'decompress_mbps': {'none': 6000, 'snappy': 1400, 'lz4': 2300, 'zstd': 560},
          'dynamic_level_bytes': False,
          'level_wa_factor': 1.0,
          'cache_mem_overhead': 1.06,
          'memtable_mem_overhead': 1.0,
          'base_overhead_mb': 110,
          'per_file_kb': 40,
          'os_reserve_mb': 200,
          'filter_space_factor': 1.0,
          'index_entry_bytes': 14,
          'fpr_base': 0.6185,
          'bc_entry_overhead': 96,
          'cache_policy_eff': 0.96,
          'bc_hit_us': 0.9,
          'bc_insert_us': 0.8,
          'bc_contention_us': 0.45,
          'syscall_us': 2.2,
          'meta_access_us': 0.35,
          'memtable_fill': 0.9,
          'merge_mbps': 260,
          'sync_call_us': 12.0,
          'wal_us': 1.2,
          'memtable_insert_us': 0.9,
          'memtable_probe_us': 0.35,
          'bloom_probe_us': 0.12,
          'get_base_us': 1.6,
          'seek_run_us': 1.1,
          'next_us': 0.16,
          'slowdown_delay_us': 1500.0,
          'writeback_burst_us': 2500.0,
          'wal_sync_jitter_us': 6.0,
          'latency_sigma': 0.45},
 '8.8': {'defaults': {'block_cache_mb': 32},
         'cpu_scale': 1.05,
         'codec_ratio': {'snappy': (0.12, 1.3), 'lz4': (0.1, 1.28), 'zstd': (0.0, 1.0), 'none': (1.0, 0.0)},
         'compress_mbps': {'none': 6000, 'snappy': 450, 'lz4': 560, 'zstd': 125},
         'decompress_mbps': {'none': 6000, 'snappy': 1500, 'lz4': 2500, 'zstd': 650},
         'dynamic_level_bytes': True,
         'level_wa_factor': 0.88,
         'cache_mem_overhead': 1.05,
         'memtable_mem_overhead': 1.0,
         'base_overhead_mb': 120,
         'per_file_kb': 36,
         'os_reserve_mb': 200,
         'filter_space_factor': 1.0,
         'index_entry_bytes': 13,
         'fpr_base': 0.6185,
         'bc_entry_overhead': 96,
         'cache_policy_eff': 0.965,
         'bc_hit_us': 0.85,
         'bc_insert_us': 0.75,
         'bc_contention_us': 0.4,
         'syscall_us': 2.1,
         'meta_access_us': 0.33,
         'memtable_fill': 0.9,
         'merge_mbps': 280,
         'sync_call_us': 12.0,
         'wal_us': 1.15,
         'memtable_insert_us': 0.85,
         'memtable_probe_us': 0.33,
         'bloom_probe_us': 0.11,
         'get_base_us': 1.5,
         'seek_run_us': 1.05,
         'next_us': 0.15,
         'slowdown_delay_us': 1500.0,
         'writeback_burst_us': 2500.0,
         'wal_sync_jitter_us': 6.0,
         'latency_sigma': 0.45}}
