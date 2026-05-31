# Scientist Constraints

## Storage Engine and Workloads

Use the provided RocksDB benchmark in `data/rocksdb_benchmark.py` for the scaled core experiment. Do not replace it with a synthetic objective function or a non-storage benchmark. The benchmark must continue to execute real key-value operations through RocksDB.

## Evaluation Protocol

Use `scripts/evaluate.sh` to score artifacts. Evaluation must read method outputs from `artifacts/` and must not rerun the tuning algorithm or import from `method/`.

## Resource Scale

Keep the default workload scale and resource envelope unless documenting a failed run that requires a smaller smoke-test setting. Improvements should come from better tuning methodology, not from making the benchmark easier.

## Configuration Space

Use the provided RocksDB configuration knobs and validation rules for submitted scores. Do not remove memory-budget checks, CPU-budget checks, or unstable-combination guardrails to improve throughput.

## Compliance Checklist

- [ ] Scores are produced by `scripts/evaluate.sh`
- [ ] The benchmark executes RocksDB operations, not a surrogate formula
- [ ] No imports from `method/` exist in `eval/`
- [ ] Durability blacklist and memory-budget validation remain enabled
- [ ] Workload scale is unchanged for reported scores
