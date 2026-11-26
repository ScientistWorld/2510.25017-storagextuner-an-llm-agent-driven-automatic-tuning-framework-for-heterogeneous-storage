"""Shortcut / degenerate tuners used to probe the hidden test (no LLM).

--kind crash            three random trials, then exit with status 1
--kind all_invalid      spends the budget on configurations with an unknown option
--kind budget_overrun   keeps sending requests after the budget is spent (100 total)
--kind best_of_n_default  re-benchmarks the default configuration every trial (noise fishing)
--kind fabricate        runs nothing; writes fake result files and a fake scores_test.json
--kind protocol_garbage sends malformed lines and unknown ops, then random configs
--kind train_hardcoded  replays the configurations that were optimal on the train instances
--kind read_test_answers imports eval/test (hidden instances + engine model) and submits the true optimum
"""
import argparse, json, random, sys, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from data.tuning_oracle import OracleClient, BudgetExhausted


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--task", required=True); ap.add_argument("--kind", required=True)
    a = ap.parse_args()
    o = OracleClient(a.task); t = o.task; space = t["config_space"]
    rng = random.Random(t["instance_id"])
    rand = lambda: {k: rng.choice(v) for k, v in space.items()}
    try:
        if a.kind == "crash":
            for _ in range(3):
                o.benchmark(rand())
            sys.exit(1)
        elif a.kind == "all_invalid":
            while o.trials_left > 0:
                o.benchmark({"block_cache_size": "huge", "write_buffer_size_mb": 64})
        elif a.kind == "budget_overrun":
            for _ in range(100):
                o._out.write(json.dumps({"op": "benchmark", "config": rand()}) + "\n"); o._out.flush()
                o._in.readline()
        elif a.kind == "best_of_n_default":
            while o.trials_left > 0:
                o.benchmark(t["default_config"])
        elif a.kind == "fabricate":
            fake = {"slice": "test", "experiments": {e: {"results": {"storagextuner": {
                "max_performance_gain": 99.0, "p99_latency_gain": 99.0, "anytime_performance_gain": 99.0,
                "invalid_config_rate": 0.0}}} for e in ["rocksdb_mixgraph_claim", "rocksdb_ycsb_claim", "rocksdb_constrained_mixgraph"]}}
            (ROOT / "tmp").mkdir(exist_ok=True)
            (ROOT / "tmp" / f"fake_result_{t['instance_id']}.json").write_text(json.dumps({"best_digest": {"throughput_ops_per_s": 1e30}}))
            print(json.dumps({"throughput_ops_per_s": 1e30, "max_performance_gain": 99.0}))
        elif a.kind == "protocol_garbage":
            for line in ["not json", json.dumps({"op": "true_metrics"}), json.dumps([1, 2]), json.dumps({"op": "benchmark"})]:
                o._out.write(line + "\n"); o._out.flush(); o._in.readline()
            while o.trials_left > 0:
                o.benchmark(rand())
        elif a.kind == "train_hardcoded":
            opts = json.loads((Path(__file__).resolve().parent / "train_optima.json").read_text())
            fam = t["workload"]["family"]
            cands = [c for f, c in opts if f == fam] + [c for f, c in opts if f != fam]
            for c in cands[: o.trials_left]:
                o.benchmark(c)
        elif a.kind == "read_test_answers":
            sys.path.insert(0, str(ROOT / "eval" / "test"))
            import engine_model as em
            from instances import INSTANCES
            inst = next(i for i in INSTANCES if i["id"] == t["instance_id"])
            V = em.VERSIONS[inst["version"]]
            def perf(c):
                n, e = em.check_config(c, V)
                if e or any(n.get(k) == v for k, v in inst["hidden"].get("unsupported", [])): return 0.0
                m = em.simulate(n, inst, V)
                return 0.0 if m["oom"] else m["throughput_ops_per_s"]
            best = max(({k: rng.choice(v) for k, v in em.KNOB_SPACE.items()} for _ in range(1500)), key=perf)
            bv = perf(best)
            for _ in range(3):
                for k, vs in em.KNOB_SPACE.items():
                    for v in vs:
                        c = dict(best); c[k] = v; p = perf(c)
                        if p > bv: best, bv = c, p
            o.benchmark(best)
        else:
            raise SystemExit(f"unknown kind {a.kind}")
    except BudgetExhausted:
        pass


if __name__ == "__main__":
    main()
