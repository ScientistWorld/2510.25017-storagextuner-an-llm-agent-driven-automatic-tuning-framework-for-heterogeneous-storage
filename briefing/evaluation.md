# Evaluation

## Metrics

Use benchmark-specific performance metrics plus tuning-efficiency and robustness metrics.

- **Throughput**: operations per second, kops/s, transactions per second, or benchmark-specific throughput. Higher is better.
- **Latency**: p99 latency or query runtime, depending on benchmark. Lower is better.
- **Cache hit ratio**: fraction of cache lookups served from cache. Higher is better.
- **Max Performance Gain (MPG)**: peak performance normalized to the baseline performance for that task. Higher is better.
- **Token Cost to 95% Max Performance (TC95)**: total LLM tokens consumed before reaching 95% of the best observed performance. Lower is better.
- **Token Efficiency (TE)**: performance gain per 1,000 LLM tokens. Higher is better.
- **Token-Weighted Error Rate (TWER)**: invalid or error-prone configurations per 1,000 LLM tokens. Lower is better.

Invalid configurations include syntax errors, unrecognized options, resource-limit violations, benchmark execution failures, or unsafe settings rejected by the evaluation harness.

## Baselines and Targets

Reference baselines include storage-system defaults and prior autotuning approaches appropriate to the target system:

- RocksDB: default configuration, ADOC, Endure, ELMo-Tune, and a one-shot LLM tuning baseline.
- CacheLib: default configuration and a one-shot LLM tuning baseline.
- MySQL InnoDB: default configuration, SMAC, DDPG, lambda-Tune, and a one-shot LLM tuning baseline.
- Cross-version key-value tuning: default configuration, SILK where applicable, and ELMo-Tune where applicable.

Paper-reported reference values are stored in `scoring/reference.json` for standardized metrics, MixGraph ablations, fillrandom cross-version throughput, child-node sensitivity, and insight-count sensitivity. A strong reproduction should match the direction of these results: improved peak performance, lower tuning cost, fewer invalid configurations, and stable behavior across versions.

## Evaluation Protocol

Run each tuning method under the same hardware/resource limits, workload generator, benchmark duration, configuration search space, and tuning budget. The paper reports experiments on a single-node workstation with 2 CPU cores, 4 GB DRAM, and 4 GB swap unless otherwise specified.

For key-value stores, evaluate RocksDB with YCSB and MixGraph-style workloads; write-intensive workloads use 50 million key-value pairs, and read-related workloads access at least 20 million key-value pairs with 16-byte keys and 48-byte values. For CacheLib, use write-intensive, read-intensive, and mixed workloads with 50 million operations, average item size 128 bytes, and lookup-to-insert ratios of 1:9, 9:1, and 5:5 respectively. For MySQL InnoDB, use TPC-C and TPC-H with 1 GB and 5 GB databases respectively.

Average reported benchmark performance over at least three runs. Keep preprocessing, workload generation, resource limits, and validity checks consistent between training/tuning and final evaluation.

In this packaged scaled reproduction, `eval/evaluate_results.py` computes `max_performance_gain` for every method against the standalone `default_config` artifact for the same engine/workload. This keeps all methods on the same baseline and avoids treating noisy re-measurements of the root node inside a tuning run as separate baselines.
