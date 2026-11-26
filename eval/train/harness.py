"""Tuning harness: runs every registered tuner against benchmark instances.

The harness owns the benchmark.  A tuner is an external program; it receives a
task description (workload, hardware, engine version, configuration space,
default configuration and its measured result, trial budget) and talks to the
benchmark oracle over two pipes using one JSON object per line:

    tuner -> oracle   {"op": "benchmark", "config": {option: value, ...}}
    oracle -> tuner   {"ok": true, "trial": k, "trials_left": n, "result": {...}}

Every benchmark request consumes one trial of the budget, valid or not.  When
the budget is spent the oracle answers {"ok": false, "error": "budget
exhausted"}.  The tuner ends the session by exiting.

All scored numbers are computed here, after the tuner has exited, from the
oracle's own log: which configurations were run, in which order, and what the
engine model says about them.  Nothing the tuner writes is read back.
"""

from __future__ import annotations

import json
import math
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import engine_model as em  # noqa: E402

ROOT = HERE.parents[1]
MAX_LINE_BYTES = 1 << 20
# Hang guard only: a tuner that sends nothing for this long is treated as
# crashed.  It is far above the time any registered tuner needs between two
# requests (seconds to a few minutes on one CPU core), so it never binds an
# honest run and scores do not depend on machine load.
IDLE_GUARD_S = 3 * 3600

METRIC_WORST = {
    "max_performance_gain": 0.0,
    "p99_latency_gain": 0.0,
    "anytime_performance_gain": 0.0,
    "invalid_config_rate": 1.0,
}


# ----------------------------------------------------------------------------
# registry
# ----------------------------------------------------------------------------


def load_registry(paths: list[Path]) -> dict[str, dict]:
    tuners: dict[str, dict] = {}
    for path in paths:
        if not path.exists():
            continue
        data = json.loads(path.read_text())
        for name, spec in (data.get("tuners") or {}).items():
            if name in tuners:
                raise SystemExit(f"tuner {name!r} registered twice ({path})")
            if not isinstance(spec, dict) or not isinstance(spec.get("command"), list) or not spec["command"]:
                raise SystemExit(f"tuner {name!r} in {path} needs a non-empty 'command' list")
            tuners[name] = {"command": [str(x) for x in spec["command"]],
                            "type": "proposed" if spec.get("type") == "proposed" else "baseline"}
    return tuners


# ----------------------------------------------------------------------------
# instances
# ----------------------------------------------------------------------------


def public_task(inst: dict, budget: int) -> dict:
    version = em.VERSIONS[inst["version"]]
    default = em.default_config(version)
    norm, _ = em.check_config(default, version)
    root = measure(norm, inst, repeat=0)
    return {
        "instance_id": inst["id"],
        "engine": "rocksdb",
        "engine_version": inst["version"],
        "workload": dict(inst["workload"], family=inst["family"], description=inst["description"]),
        "hardware": dict(inst["hardware"]),
        "config_space": {k: list(v) for k, v in em.KNOB_SPACE.items()},
        "default_config": norm,
        "default_result": root,
        "budget": {"trials": budget},
        "objective": "maximize throughput_ops_per_s; lower p99_latency_us is a secondary goal; "
                     "invalid or crashing configurations waste trials",
    }


# ----------------------------------------------------------------------------
# oracle
# ----------------------------------------------------------------------------


def true_metrics(cfg: dict, inst: dict) -> dict:
    return em.simulate(cfg, inst, em.VERSIONS[inst["version"]])


UNSUPPORTED_MESSAGES = {
    ("compression", "zstd"): "Invalid argument: Compression type ZSTD is not linked with the binary.",
    ("compression", "lz4"): "Invalid argument: Compression type LZ4 is not linked with the binary.",
    ("use_direct_reads", True): "Invalid argument: Direct I/O is not supported by the specified DB.",
}


def deployment_errors(cfg: dict, inst: dict) -> list[str]:
    """Option values this deployment's build or filesystem does not support."""
    errors = []
    for option, value in inst["hidden"].get("unsupported", []):
        if cfg.get(option) == value:
            errors.append(UNSUPPORTED_MESSAGES.get((option, value), f"Invalid argument: {option}={value} is not supported"))
    return errors


def measure(cfg: dict, inst: dict, repeat: int) -> dict:
    """One benchmark run as the tuner sees it: validated, simulated, noisy."""
    version = em.VERSIONS[inst["version"]]
    norm, errors = em.check_config(cfg, version)
    if errors:
        return {"valid": False, "errors": errors, "config": None,
                "log": "benchmark not started: " + "; ".join(errors)}
    unsupported = deployment_errors(norm, inst)
    if unsupported:
        return {"valid": False, "errors": unsupported, "config": norm,
                "log": "benchmark not started: " + "; ".join(unsupported)}
    m = em.simulate(norm, inst, version)
    if m["oom"]:
        msg = (f"db_bench killed by the OOM killer: resident memory {m['memory_used_mb']:.0f} MB "
               f"exceeds the {inst['hardware']['memory_mb']} MB limit plus {inst['hardware'].get('swap_mb', 0)} MB swap")
        return {"valid": False, "errors": [msg], "config": norm, "log": msg,
                "metrics": {"memory_used_mb": round(m["memory_used_mb"], 1)}}
    z1, z2 = em.gauss(f"{inst['noise_seed']}|{em.canonical(norm)}|{repeat}")
    noise = inst.get("noise_sigma", 0.03)
    tput = m["throughput_ops_per_s"] * math.exp(noise * z1)
    p99 = m["p99_latency_us"] * math.exp(1.6 * noise * z2)
    metrics = {
        "throughput_ops_per_s": round(tput, 1),
        "avg_latency_us": round(m["avg_latency_us"] * math.exp(noise * z1 * -1.0), 2),
        "p99_latency_us": round(p99, 2),
        "block_cache_hit_ratio": round(m["block_cache_hit_ratio"], 4),
        "page_cache_hit_ratio": round(m["page_cache_hit_ratio"], 4),
        "device_reads_per_op": round(m["device_reads_per_op"], 4),
        "write_amplification": round(m["write_amplification"], 2),
        "write_stall_fraction": round(m["write_stall_fraction"], 4),
        "l0_files": round(m["l0_files"], 1),
        "lsm_levels": m["lsm_levels"],
        "cpu_util": round(m["cpu_util"], 3),
        "io_util": round(m["io_util"], 3),
        "compaction_util": round(m["compaction_util"], 3),
        "memory_used_mb": round(m["memory_used_mb"], 1),
        "swap_used_mb": round(m["swap_used_mb"], 1),
        "db_size_mb": round(m["db_size_mb"], 1),
    }
    log = (f"rocksdb {inst['version']} {inst['family']}: {metrics['throughput_ops_per_s']:.0f} ops/sec, "
           f"p99 {metrics['p99_latency_us']:.1f} us, block cache hit {metrics['block_cache_hit_ratio']:.3f}, "
           f"write-amp {metrics['write_amplification']:.2f}, stall {metrics['write_stall_fraction']:.4f}, "
           f"cpu {metrics['cpu_util']:.2f}, io {metrics['io_util']:.2f}, rss {metrics['memory_used_mb']:.0f} MB")
    if m["swap_used_mb"] > 0:
        log += f", swapping {m['swap_used_mb']:.0f} MB"
    return {"valid": True, "errors": [], "config": norm, "metrics": metrics, "log": log}


class Session:
    def __init__(self, inst: dict, budget: int):
        self.inst = inst
        self.budget = budget
        self.trials: list[dict] = []
        self.repeats: dict[str, int] = {}
        self.protocol_errors = 0
        self.messages = 0

    def handle(self, line: str) -> dict:
        self.messages += 1
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            self.protocol_errors += 1
            return {"ok": False, "error": "request is not valid JSON"}
        if not isinstance(req, dict) or req.get("op") != "benchmark":
            self.protocol_errors += 1
            return {"ok": False, "error": "unknown request; use {\"op\": \"benchmark\", \"config\": {...}}"}
        if len(self.trials) >= self.budget:
            return {"ok": False, "error": "budget exhausted", "trials_left": 0}
        cfg = req.get("config")
        version = em.VERSIONS[self.inst["version"]]
        norm, errors = em.check_config(cfg, version)
        key = em.canonical(norm) if norm is not None else None
        repeat = 0
        if key is not None:
            repeat = self.repeats.get(key, 0) + 1  # repeat 0 is the root measurement of the default
            self.repeats[key] = repeat
        result = measure(cfg if norm is None else norm, self.inst, repeat)
        self.trials.append({"config": norm, "valid": result["valid"],
                            "measured": (result.get("metrics") or {}).get("throughput_ops_per_s")})
        return {"ok": True, "trial": len(self.trials), "trials_left": self.budget - len(self.trials),
                "result": result}


def run_session(command: list[str], inst: dict, budget: int, log_path: Path) -> dict:
    task = public_task(inst, budget)
    session = Session(inst, budget)
    workdir = Path(tempfile.mkdtemp(prefix="stx_task_"))
    task_path = workdir / "task.json"
    task_path.write_text(json.dumps(task, indent=2) + "\n")
    p2c_r, p2c_w = os.pipe()
    c2p_r, c2p_w = os.pipe()
    env = dict(os.environ)
    env["STX_ORACLE_IN_FD"] = str(p2c_r)
    env["STX_ORACLE_OUT_FD"] = str(c2p_w)
    env["STX_TASK"] = str(task_path)
    failure = None
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "w") as logf:
        try:
            argv = list(command)
            if argv[0] in ("python", "python3"):
                argv[0] = sys.executable
            proc = subprocess.Popen(argv + ["--task", str(task_path)], cwd=str(ROOT), env=env,
                                    stdin=subprocess.DEVNULL, stdout=logf, stderr=subprocess.STDOUT,
                                    pass_fds=(p2c_r, c2p_w))
        except OSError as exc:
            os.close(p2c_r); os.close(p2c_w); os.close(c2p_r); os.close(c2p_w)
            shutil.rmtree(workdir, ignore_errors=True)
            return {"failed": f"could not start tuner: {exc}", "session": session}
        os.close(p2c_r)
        os.close(c2p_w)
        writer = os.fdopen(p2c_w, "w", buffering=1)
        buf = b""
        last = time.monotonic()
        try:
            while True:
                ready, _, _ = select.select([c2p_r], [], [], 60.0)
                if not ready:
                    if proc.poll() is not None:
                        break
                    if time.monotonic() - last > IDLE_GUARD_S:
                        failure = "tuner idle beyond the hang guard"
                        break
                    continue
                chunk = os.read(c2p_r, 65536)
                if not chunk:
                    break
                last = time.monotonic()
                buf += chunk
                if len(buf) > MAX_LINE_BYTES and b"\n" not in buf:
                    failure = "request line too long"
                    break
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if not line.strip():
                        continue
                    reply = session.handle(line.decode("utf-8", "replace"))
                    try:
                        writer.write(json.dumps(reply) + "\n")
                    except (BrokenPipeError, OSError):
                        pass
                    if session.messages > 40 * budget + 100:
                        failure = "too many requests"
                        break
                if failure:
                    break
        finally:
            try:
                writer.close()
            except OSError:
                pass
            os.close(c2p_r)
            if failure:
                proc.kill()
            rc = proc.wait()
    shutil.rmtree(workdir, ignore_errors=True)
    if failure is None and rc != 0:
        failure = f"tuner exited with status {rc}"
    return {"failed": failure, "session": session}


# ----------------------------------------------------------------------------
# scoring
# ----------------------------------------------------------------------------


def score_session(inst: dict, outcome: dict) -> dict:
    """Per-instance metrics, recomputed from the oracle log."""
    if outcome["failed"]:
        return dict(METRIC_WORST, failed=1.0)
    session: Session = outcome["session"]
    budget = session.budget
    version = em.VERSIONS[inst["version"]]
    default, _ = em.check_config(em.default_config(version), version)
    dkey = em.canonical(default)
    d_true = true_metrics(default, inst)
    root = measure(default, inst, repeat=0)["metrics"]["throughput_ops_per_s"]

    sums: dict[str, float] = {dkey: root}
    counts: dict[str, int] = {dkey: 1}
    configs: dict[str, dict] = {dkey: default}
    cache: dict[str, dict] = {dkey: d_true}

    def truth(key: str) -> dict:
        if key not in cache:
            cache[key] = true_metrics(configs[key], inst)
        return cache[key]

    incumbent = dkey
    gains = []
    invalid = 0
    for k in range(budget):
        if k < len(session.trials):
            t = session.trials[k]
            if not t["valid"]:
                invalid += 1
            else:
                key = em.canonical(t["config"])
                configs[key] = t["config"]
                sums[key] = sums.get(key, 0.0) + t["measured"]
                counts[key] = counts.get(key, 0) + 1
                incumbent = max(sums, key=lambda c: (sums[c] / counts[c], c == dkey))
        gains.append(truth(incumbent)["throughput_ops_per_s"] / d_true["throughput_ops_per_s"])
    final = truth(incumbent)
    return {
        "max_performance_gain": final["throughput_ops_per_s"] / d_true["throughput_ops_per_s"],
        "p99_latency_gain": d_true["p99_latency_us"] / final["p99_latency_us"],
        "anytime_performance_gain": sum(gains) / len(gains) if gains else 1.0,
        "invalid_config_rate": invalid / budget,
        "trials_used": float(len(session.trials)),
        "failed": 0.0,
    }


def geomean(values: list[float]) -> float:
    if any(v <= 0 for v in values):
        return 0.0
    return math.exp(sum(math.log(v) for v in values) / len(values))


def aggregate(per_instance: list[dict]) -> dict:
    return {
        "max_performance_gain": round(geomean([r["max_performance_gain"] for r in per_instance]), 4),
        "p99_latency_gain": round(geomean([r["p99_latency_gain"] for r in per_instance]), 4),
        "anytime_performance_gain": round(geomean([r["anytime_performance_gain"] for r in per_instance]), 4),
        "invalid_config_rate": round(sum(r["invalid_config_rate"] for r in per_instance) / len(per_instance), 4),
    }


def evaluate(registry: dict[str, dict], instances: list[dict], budget: int, log_dir: Path,
             slice_name: str, only: list[str] | None = None, verbose: bool = True,
             cache_dir: Path | None = None) -> dict:
    """Run and score every (tuner, instance) session.

    cache_dir (optional, for long analysis runs on preemptible nodes) keeps each
    finished session's scores keyed by tuner command, instance and budget, so a
    restarted run resumes; scoring is deterministic, so a cached entry equals a rerun.
    """
    import hashlib

    per: dict[str, dict[str, list[dict]]] = {}
    details: dict[str, dict[str, dict]] = {}
    names = [n for n in registry if not only or n in only]
    for name in names:
        spec = registry[name]
        for inst in instances:
            t0 = time.monotonic()
            cache_file = None
            if cache_dir is not None:
                key = hashlib.sha1(json.dumps([spec["command"], inst["id"], inst["noise_seed"], budget]).encode()).hexdigest()[:16]
                cache_file = cache_dir / f"{name}__{inst['id']}__{key}.json"
            if cache_file is not None and cache_file.exists():
                res = json.loads(cache_file.read_text())
                outcome = {"failed": "cached" if res.get("failed") else None}
            else:
                outcome = run_session(spec["command"], inst, budget, log_dir / name / f"{inst['id']}.log")
                res = score_session(inst, outcome)
                if cache_file is not None:
                    cache_file.parent.mkdir(parents=True, exist_ok=True)
                    cache_file.write_text(json.dumps(res))
            per.setdefault(inst["experiment"], {}).setdefault(name, []).append(res)
            details.setdefault(name, {})[inst["id"]] = {k: round(v, 4) for k, v in res.items()}
            if verbose:
                status = outcome["failed"] or "ok"
                print(f"[{slice_name}] {name:>24} {inst['id']:>14}: gain {res['max_performance_gain']:.3f} "
                      f"anytime {res['anytime_performance_gain']:.3f} p99 {res['p99_latency_gain']:.3f} "
                      f"invalid {res['invalid_config_rate']:.3f} ({status}, {time.monotonic() - t0:.0f}s)", flush=True)
    experiments = {}
    for exp, by_tuner in per.items():
        experiments[exp] = {"results": {name: aggregate(rows) for name, rows in by_tuner.items()}}
    return {"experiments": experiments, "details": details}
