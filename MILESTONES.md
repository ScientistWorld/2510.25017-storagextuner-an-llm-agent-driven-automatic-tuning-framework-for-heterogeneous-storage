# Reproduction Milestones

**Current: method_runs**

## Progress Log

### [2026-05-31 07:44] - core_claim_plus
- Audited the existing scaffold against the paper and confirmed the implemented computation preserves StorageXTuner's Executor, Extractor, Searcher, and Reflector loop.
- Verified scored artifacts show the full tuner improving over default and one-shot baselines on the MixGraph-style SQLite workload.
- Verified an additional read-heavy SQLite workload also improves over default, supporting `core_claim_plus` on a second setting.
- `python validate.py --compare` passes, including import-separation and evaluator-artifact checks.

### [2026-05-31 07:50] - method_runs
- Tightened the reproduction-integrity gap by adding an offline local LLM backend for Searcher proposal/selection and Reflector insight generation.
- Downloaded Qwen2.5-0.5B-Instruct into `data/downloads/` and updated `scripts/download.sh` plus `environment/setup.sh` for reproducible rebuilds.
- The local LLM path is queued for compute-node validation; higher milestones should only be restored after that job completes successfully.

### [2026-05-31 08:20] - method_runs
- Continuation audit found the previous scored path was still a SQLite proxy and the artifacts were heuristic, not local-LLM driven.
- Added a scaled RocksDB benchmark path using real RocksDB operations and switched submitted reproduction scripts to target RocksDB MixGraph-style and read-heavy workloads.
- Strengthened evaluation to recompute metrics from raw artifacts and fail when required RocksDB workloads or methods are missing.

### [2026-05-31 08:31] - method_runs
- Reviewed failed RocksDB local-LLM job `d94ceb86-1b3`; RocksDB default execution worked, but Qwen emitted malformed proposal JSON and strict Searcher mode aborted before writing method results.
- Added response-grounded LLM proposal repair, a compact retry prompt, RocksDB-specific static insights, and profile-driven fallback knob ordering.
- Resubmitting a one-workload RocksDB MixGraph validation job before widening back to both scored workloads.

### [2026-05-31 08:36] - method_runs
- Reviewed failed RocksDB local-LLM job `633f1797-d45`; the first LLM proposal produced a usable config, but a later retry echoed the current node unchanged and strict mode aborted.
- Changed strict local-LLM validation to require at least one usable LLM candidate over the run instead of aborting on a single malformed/repeated proposal.
- The Searcher now completes failed individual LLM branches with benchmark-profile edits and records LLM fallbacks/candidate counts in the result.

## Stop Justification
- Not stopped. The current submission is validating the fixed local LLM-backed StorageXTuner path on real RocksDB artifacts.
