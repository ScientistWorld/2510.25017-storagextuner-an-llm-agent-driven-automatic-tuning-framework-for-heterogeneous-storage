> **Superseded (iteration 11 hardening).** This file describes the gym before it was rebuilt around an evaluator-owned benchmark oracle; see `HARDENING.md` for the current design.

# Train/Test Evaluation Design Notes

## Checks Performed

- Read `scripts/evaluate_train.sh` and `scripts/evaluate_test.sh` side by side. The wrappers point to separate slice evaluators and write `scoring/scores_train.json` / `scoring/scores_test.json`.
- Checked `eval/train/` and `eval/test/` for cross-imports and shared helper leakage. The two evaluators duplicate slice logic and do not import from each other.
- Checked that evaluators read method artifacts under `artifacts/**/result.json` rather than regenerating the tuning experiment inline.
- Checked for forbidden paper-agreement metric naming in the edited train/test/reference files. No metric optimizes distance to published numbers.
- Confirmed `scoring/scores_train.json` and `scoring/scores_test.json` are absent.
- Ran `bash -n` on both train/test wrapper scripts.

## Changes Made

- Fixed an improve-mode weakness: both train and test now discover additional target-method artifact modes from disk instead of scoring only the hardcoded paper modes. Known paper modes remain required unless `--allow-partial` is used, while extra non-ablation modes are scored under their artifact mode name.
- Added consistency-oriented benefit metrics to both slices:
  - `mean_valid_performance_gain` for claim experiments.
  - `mean_valid_throughput_ops_per_s` for the ablation experiment.
- Added constraint/triangulation metrics to both slices:
  - `p99_latency_gain` and `memory_over_default` for claim experiments.
  - `p99_latency_us` and `memory_used_mb` for the ablation experiment.
- Updated `scoring/reference.json` with metric descriptions and coefficients for the new metrics.
- Reweighted `scoring/reference.json` so train/test-computed scaled experiments carry the benchmark weight; the paper-table-only `standardized_metrics` entry is retained as context but has zero weight because the train/test split does not compute it.

## Runtime Concerns For Runner Iteration

- The split still slices proposals by even/odd trajectory index. That is lightweight and avoids rerunning RocksDB, but some short ablation trajectories have only a few candidates; watch for high variance or saturation.
- The new p99 and memory metrics assume selected digests include `p99_latency_us` and `memory_used_mb`. Current artifacts do; a future method emitting minimal `result.json` files must preserve those fields to receive nonzero scores.
- Throughput remains hardware-sensitive in absolute terms for the ablation metric. The claim experiments normalize against the default artifact, but ablation reports absolute throughput because that was the existing experiment structure. Runner should watch whether cross-node hardware variation makes ablation less stable than the normalized claim metrics.
- I did not run the Python evaluators or generate scores in this iteration, per instruction.
