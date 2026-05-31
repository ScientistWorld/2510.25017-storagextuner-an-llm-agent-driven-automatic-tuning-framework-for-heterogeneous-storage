# Evaluation Targets

## Primary: standardized_metrics

Measures whether an LLM-driven storage tuner achieves high normalized performance gain while remaining token-efficient and avoiding invalid configurations.

- **Metric**: `max_performance_gain` (higher is better)
- **Constraint metrics**: `token_efficiency` (higher is better), `token_weighted_error_rate` (lower is better)
- **Run**: `bash scripts/evaluate.sh artifacts` after generating method artifacts.

## Primary: ablation_mixgraph

Measures how storage tuning performance and invalid-configuration rate change as progressively richer tuning context and safeguards are available.

- **Metric**: `throughput_ops_per_s` (higher is better)
- **Constraint metric**: `error_ratio` (lower is better)
- **Run**: `bash scripts/evaluate.sh artifacts` after running the ablation modes.

## Primary: sqlite_core_claim

Measures the scaled local storage-engine reproduction of the central claim: automatic iterative tuning should improve over defaults and one-shot tuning without increasing invalid configuration errors.

- **Metric**: `max_performance_gain` (higher is better)
- **Constraint metrics**: `token_efficiency` (higher is better), `token_weighted_error_rate` (lower is better)
- **Run**: `bash scripts/reproduce.sh`

## Secondary: sqlite_readrandom_claim

Measures whether the same local storage-tuning setup improves a read-heavy workload, giving future agents an additional setting beyond the minimum mixed workload.

- **Metric**: `max_performance_gain` (higher is better)
- **Constraint metrics**: `token_efficiency` (higher is better), `token_weighted_error_rate` (lower is better)
- **Run**: `bash scripts/reproduce.sh`
