# Evaluation Targets

## Aggregate: standardized_metrics

Aggregates the reproduced RocksDB workloads into the paper's standardized metric format for comparing iterative tuning against one-shot LLM tuning.

- **Metric**: `max_performance_gain` (higher is better)
- **Constraint metrics**: `token_efficiency` (higher is better), `token_weighted_error_rate` (lower is better)
- **Run**: `bash scripts/reproduce.sh`

## Primary: rocksdb_mixgraph_claim

Measures the scaled RocksDB reproduction of the central claim: automatic iterative tuning should improve over defaults and one-shot tuning without increasing invalid configuration errors.

- **Metric**: `max_performance_gain` (higher is better)
- **Constraint metrics**: `token_efficiency` (higher is better), `token_weighted_error_rate` (lower is better)
- **Run**: `bash scripts/reproduce.sh`

## Secondary: rocksdb_readrandom_claim

Measures whether the same RocksDB tuning setup improves a read-heavy workload, giving future agents an additional setting beyond the minimum mixed workload.

- **Metric**: `max_performance_gain` (higher is better)
- **Constraint metrics**: `token_efficiency` (higher is better), `token_weighted_error_rate` (lower is better)
- **Run**: `bash scripts/reproduce.sh`

## Secondary: ablation_mixgraph

Measures whether adding context, search, insight memory, dynamic feedback, and validation changes MixGraph tuning quality and invalid-proposal behavior.

- **Metric**: `throughput_ops_per_s` (higher is better)
- **Constraint metric**: `error_ratio` (lower is better)
- **Run**: `bash scripts/reproduce.sh`
