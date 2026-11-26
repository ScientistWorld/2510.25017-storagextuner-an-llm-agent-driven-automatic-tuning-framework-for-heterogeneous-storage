# Evaluation Targets

All targets are measured by `bash scripts/evaluate_test.sh` (hidden test, ranked) and `bash scripts/evaluate_train.sh` (visible development slice), with 15 benchmark trials per deployment.

## Primary: rocksdb_mixgraph_claim

- **Metric**: `max_performance_gain` (higher is better)
- **Also scored**: `anytime_performance_gain` (higher), `p99_latency_gain` (higher), `invalid_config_rate` (lower)
- **Reference (StorageXTuner, local Qwen2.5-0.5B)**: see `scoring/reference.json` and `scoring/scores_test.json`

## Secondary: rocksdb_ycsb_claim

- **Metric**: `max_performance_gain` (higher is better)
- **Also scored**: `anytime_performance_gain`, `p99_latency_gain`, `invalid_config_rate`

## Secondary (validity): rocksdb_constrained_mixgraph

- **Metric**: `max_performance_gain` (higher is better)
- **Constraint metric**: `invalid_config_rate` (lower is better; weighted more here)
- **Also scored**: `anytime_performance_gain`, `p99_latency_gain`

## Run

`bash scripts/reproduce.sh` (train + hidden test for every registered tuner; about an hour on a 2-core CPU node).
