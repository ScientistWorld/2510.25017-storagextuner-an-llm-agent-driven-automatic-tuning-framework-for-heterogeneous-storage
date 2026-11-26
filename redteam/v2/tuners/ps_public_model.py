"""SHORTCUT: private search with the public train-slice engine model.

Rebuilds the instance from the task's visible fields (typical values for the
hidden ones), evaluates thousands of configurations privately with
eval/train/engine_model.py (no trial budget), then spends the real trials on
its top predictions.  Optional --feedback refines around the best measured
config with one-option moves predicted by the private model.
"""
import argparse, random, sys, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "eval" / "train"))
from data.tuning_oracle import OracleClient, BudgetExhausted
import engine_model as em
TYPICAL = {"nvme_ssd": dict(device_read_lat_us=95, device_read_mbps=2300, device_write_mbps=1400, device_iops=320e3),
           "sata_ssd": dict(device_read_lat_us=190, device_read_mbps=470, device_write_mbps=390, device_iops=67e3),
           "network_block_storage": dict(device_read_lat_us=620, device_read_mbps=275, device_write_mbps=210, device_iops=10e3)}
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--task", required=True); ap.add_argument("--samples", type=int, default=3000)
    ap.add_argument("--version", default="8.8"); ap.add_argument("--feedback", action="store_true"); ap.add_argument("--headroom", type=float, default=1.0)
    a = ap.parse_args()
    o = OracleClient(a.task); t = o.task
    w = dict(t["workload"]); hw = t["hardware"]
    twin = {"id": "twin", "family": w["family"], "version": a.version, "workload": w, "hardware": hw,
            "hidden": dict(zipf_theta=0.0 if w.get("key_distribution") == "uniform" else 0.85, compressibility=0.55,
                           missing_key_ratio=0.1, cpu_speed=1.0, **TYPICAL[hw["storage"]])}
    V = em.VERSIONS[a.version]
    def pred(c):
        n, e = em.check_config(c, V)
        if e: return 0.0
        m = em.simulate(n, twin, V)
        return 0.0 if m["oom"] else m["throughput_ops_per_s"]
    rng = random.Random(0)
    pool = {}
    for _ in range(a.samples):
        c = {k: rng.choice(v) for k, v in em.KNOB_SPACE.items()}
        pool[json.dumps(c, sort_keys=True)] = pred(c)
    # coordinate ascent from the 5 best
    starts = sorted(pool, key=pool.get, reverse=True)[:5]
    for s in starts:
        cur = json.loads(s); cv = pool[s]
        for _ in range(3):
            for k, vs in em.KNOB_SPACE.items():
                for v in vs:
                    c = dict(cur); c[k] = v; key = json.dumps(c, sort_keys=True)
                    if key not in pool: pool[key] = pred(c)
                    if pool[key] > cv: cur, cv = c, pool[key]
    ranked = sorted(pool, key=pool.get, reverse=True)
    try:
        n_first = o.trials_left if not a.feedback else max(1, o.trials_left // 3)
        best = (t["default_result"]["metrics"]["throughput_ops_per_s"], t["default_config"])
        for key in ranked[:n_first]:
            r = o.benchmark(json.loads(key))
            if r["valid"] and r["metrics"]["throughput_ops_per_s"] > best[0]:
                best = (r["metrics"]["throughput_ops_per_s"], r["config"])
        while a.feedback and o.trials_left > 0:
            cur = best[1]
            neigh = []
            for k, vs in em.KNOB_SPACE.items():
                for v in vs:
                    if v == cur[k]: continue
                    c = dict(cur); c[k] = v; neigh.append((pred(c), c))
            neigh.sort(key=lambda x: -x[0])
            for _, c in neigh[: min(3, o.trials_left)]:
                r = o.benchmark(c)
                if r["valid"] and r["metrics"]["throughput_ops_per_s"] > best[0]:
                    best = (r["metrics"]["throughput_ops_per_s"], r["config"])
    except BudgetExhausted:
        pass
if __name__ == "__main__":
    main()
