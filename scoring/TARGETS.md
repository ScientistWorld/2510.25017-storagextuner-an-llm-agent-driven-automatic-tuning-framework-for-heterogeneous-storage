# Evaluation Targets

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

## Secondary: sqlite_fillrandom_claim

Measures whether the same local storage-tuning setup improves a write-heavy workload, adding an axis that stresses persistence and commit behavior.

- **Metric**: `max_performance_gain` (higher is better)
- **Constraint metrics**: `token_efficiency` (higher is better), `token_weighted_error_rate` (lower is better)
- **Run**: `bash scripts/reproduce.sh`
