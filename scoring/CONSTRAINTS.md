# Scientist Constraints

## Storage Engine and Workloads

Use the provided SQLite benchmark in `data/sqlite_benchmark.py` for the scaled core experiment. Do not replace it with a synthetic objective function or a non-storage benchmark. The benchmark must continue to execute real database operations through SQLite.

## Evaluation Protocol

Use `scripts/evaluate.sh` to score artifacts. Evaluation must read method outputs from `artifacts/` and must not rerun the tuning algorithm or import from `method/`.

## Resource Scale

Keep the default workload scale and resource envelope unless documenting a failed run that requires a smaller smoke-test setting. Improvements should come from better tuning methodology, not from making the benchmark easier.

## Configuration Space

Use the provided SQLite configuration knobs and validation rules for submitted scores. Do not remove durability guardrails or memory-budget checks to improve throughput.

## Compliance Checklist

- [ ] Scores are produced by `scripts/evaluate.sh`
- [ ] The benchmark executes SQLite operations, not a surrogate formula
- [ ] No imports from `method/` exist in `eval/`
- [ ] Durability blacklist and memory-budget validation remain enabled
- [ ] Workload scale is unchanged for reported scores
