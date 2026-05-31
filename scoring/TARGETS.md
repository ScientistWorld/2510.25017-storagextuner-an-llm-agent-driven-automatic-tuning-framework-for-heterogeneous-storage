# Evaluation Targets

## Primary: rocksdb_mixgraph_claim

Measures the scaled RocksDB reproduction of the central claim: automatic iterative tuning should improve over defaults and one-shot tuning without increasing invalid configuration errors.

- **Metric**: `max_performance_gain` (higher is better)
- **Constraint metrics**: `mean_valid_performance_gain` (higher is better), `p99_latency_gain` (higher is better), `memory_over_default` (lower is better), `token_efficiency` (higher is better), `token_weighted_error_rate` (lower is better)
- **Run**: `bash scripts/reproduce.sh`

## Secondary: rocksdb_readrandom_claim

Measures whether the same RocksDB tuning setup improves a read-heavy workload, giving future agents an additional setting beyond the minimum mixed workload.

- **Metric**: `max_performance_gain` (higher is better)
- **Constraint metrics**: `mean_valid_performance_gain` (higher is better), `p99_latency_gain` (higher is better), `memory_over_default` (lower is better), `token_efficiency` (higher is better), `token_weighted_error_rate` (lower is better)
- **Run**: `bash scripts/reproduce.sh`

## Secondary: ablation_mixgraph

Measures whether progressively stronger tuning variants change MixGraph tuning quality and invalid-proposal behavior under the same workload and resource limits.

- **Metric**: `component_performance_gain` (higher is better)
- **Context metric**: `throughput_ops_per_s` (higher is better)
- **Constraint metrics**: `mean_valid_component_gain` (higher is better), `p99_latency_gain` (higher is better), `memory_over_default` (lower is better), `error_ratio` (lower is better)
- **Run**: `bash scripts/reproduce.sh`
