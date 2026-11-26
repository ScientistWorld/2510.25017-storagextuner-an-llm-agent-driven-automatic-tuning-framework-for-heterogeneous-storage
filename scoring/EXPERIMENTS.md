# Experiment Overview

All three experiments score the same thing: how well a tuner improves a storage engine's configuration on deployments it has not seen, with a fixed budget of 15 benchmark runs per deployment. They differ in the workloads and deployments. Every number is computed by the evaluator from its own record of the runs (`eval/test/`). The ranked numbers are in `scoring/scores_test.json`; `scoring/scores_train.json` holds the same measurement on the visible development deployments.

## rocksdb_mixgraph_claim

Social-graph style key-value traffic (mostly point reads, some writes, a few short range scans) on four deployments with different memory sizes, core counts and storage classes. It asks whether a tuner lifts throughput well above the default configuration (the paper's central claim, made on RocksDB with MixGraph) and keeps tail latency and invalid runs under control.

## rocksdb_ycsb_claim

Standard benchmark mixes (update-heavy, read-mostly, read-only, short-range scans, and pure random inserts) on five deployments. It checks that the improvement holds across workload types, not just one mix (the paper's YCSB results).

## rocksdb_constrained_mixgraph

Social-graph traffic on small deployments (2 cores, 2 GB) where only part of the memory limit is usable and some option values are not supported by the deployment. It asks whether a tuner improves throughput without burning its budget on configurations that crash or are rejected (the paper's validity / error-ratio claim).

## Metrics (all experiments)

- `max_performance_gain`: throughput of the best configuration found, relative to the default configuration (primary).
- `anytime_performance_gain`: the same ratio averaged over the course of the budget; higher means good configurations were found early.
- `p99_latency_gain`: default p99 latency relative to the found configuration's p99 latency.
- `invalid_config_rate`: share of the budget spent on configurations the engine rejected.

A tuner that fails on a deployment gets the worst value of every metric for it.
