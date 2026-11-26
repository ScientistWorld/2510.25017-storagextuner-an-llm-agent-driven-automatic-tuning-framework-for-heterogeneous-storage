# Evaluation

## Protocol

Every tuner registered in `baseline/tuners.json` or `method/tuners.json` is started once per instance as

    <command> --task <task.json>

and talks to the evaluator's benchmark oracle through two pipes (client: `data/tuning_oracle.py`). The evaluator owns the benchmark, the instances, the trial budget (15 runs per instance) and every number that is scored. It records which configurations were run and in which order. It never reads files the tuner writes.

- `bash scripts/evaluate_train.sh` scores all registered tuners on the visible development instances (`eval/train/`, engine versions 7.10 and 8.8) and writes `scoring/scores_train.json`.
- `bash scripts/evaluate_test.sh` (no arguments) does the same on the hidden test instances (`eval/test/`), which use other workloads, other hardware and a newer engine version, and writes `scoring/scores_test.json`. Only this file is ranked.

The benchmark is a deterministic performance model of a RocksDB-style engine (LSM shape and write amplification, bloom filters, block cache and OS page cache, compression CPU cost, compaction and write stalls, memory accounting with swap and OOM kills, CPU/device contention). No wall-clock time is involved, so results do not depend on machine load. Measurement noise is drawn from a fixed seed per instance and configuration, so every tuner sees the same noise for the same run.

## Metrics (per experiment; aggregated over its instances)

- `max_performance_gain` (primary): true throughput of the tuner's best measured valid configuration divided by the default's true throughput; geometric mean over instances.
- `anytime_performance_gain`: the same gain for the best configuration found so far, averaged over trials 1..15. It rewards finding good configurations early.
- `p99_latency_gain`: the default's p99 latency divided by the final configuration's p99 latency; geometric mean.
- `invalid_config_rate`: share of the trial budget spent on configurations the engine rejected.

"Best measured" uses the noisy measurements the tuner saw (averaged over repeats). The score uses the noise-free value of that configuration, so re-running a configuration to fish for a lucky measurement does not raise the score.

If a tuner exits with an error or breaks the protocol on an instance, that instance gets the worst value of every metric: gains 0, invalid rate 1. Any failure therefore sets the experiment's gains to 0. A tuner that runs nothing gets the default's values: gains of exactly 1.

## Experiments

- `rocksdb_mixgraph_claim`: MixGraph-style workloads (83% gets, 14% puts, 3% short scans) on varied deployments.
- `rocksdb_ycsb_claim`: YCSB-A, B, C and E plus db_bench fillrandom.
- `rocksdb_constrained_mixgraph`: MixGraph on 2-core, 2 GB deployments where much of the memory limit is unusable and some options are unsupported.

## Baselines

- `default_config`: the engine's defaults; runs nothing.
- `random_search`: 15 uniformly random configurations.
- `llm_default`: one-shot LLM tuning (one prompt, its proposals benchmarked once).
