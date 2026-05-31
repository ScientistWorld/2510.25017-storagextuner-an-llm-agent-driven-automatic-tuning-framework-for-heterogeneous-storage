# Progress

## What Works

- Paper analysis, briefing documents, and reference metrics are in place.
- A scaled implementation of the paper's agent loop runs, and the submitted path now targets a real RocksDB benchmark through the `rocksdict` binding.
- The evaluator is method-independent and reads artifacts from `artifacts/`.
- Continuation audit confirmed `method/` contains the recognizable StorageXTuner computation: Executor, Extractor, tree-based Searcher, Reflector STM/LTM insight management, candidate validation, and token/error accounting.
- `python validate.py --reference-only` passes.
- Continuation audit found no completed `scoring/scores.json`; the evaluator now fails fast when artifacts are missing instead of writing empty scores.
- Earlier SQLite smoke-test jobs completed and exposed useful validation issues, including nondeterministic workload seeding and repaired-proposal/TWER accounting.
- A stricter reproduction audit found that the previous default path used deterministic rule-based Searcher/Reflector behavior. The method now includes a local offline LLM backend for Searcher proposal/selection and Reflector insight generation, using Qwen2.5-0.5B-Instruct from `data/downloads/`.
- The local LLM-backed path has been queued for validation. Until that job returns, the active milestone is downshifted to `method_runs`.
- Continuation audit found that the last generated artifacts were still from the heuristic SQLite path and that `storagextuner` lost to `llm_default` on the read-heavy scored workload.
- The workspace now includes `data/rocksdb_benchmark.py`, a paper-relevant RocksDB workload harness, and `scripts/reproduce.sh` has been switched to RocksDB MixGraph-style and read-heavy runs.
- The evaluator now recomputes MPG, token efficiency, and token-weighted error rate from raw artifact fields and fails on missing required RocksDB workloads/methods in strict mode.
- Failed job `d94ceb86-1b3` confirmed the RocksDB baseline path executes on compute, then exposed brittle local-LLM proposal parsing. The Searcher now retries malformed proposal JSON and repairs candidates only from values present in the LLM response.
- Static insights and fallback knob ordering are now benchmark-profile driven, so the RocksDB run no longer uses SQLite-only knob names during Searcher expansion.
- Failed job `633f1797-d45` progressed one step further: the first local-LLM proposal yielded a valid RocksDB candidate, then a later retry repeated the current config and strict mode aborted. Strict local-LLM validation now checks run-level usefulness instead of aborting on one unusable proposal.
- Searcher artifacts now include `llm_candidate_configs` and `llm_repaired_candidates`, making it visible whether a run used recovered LLM candidates or profile-driven branch completion.
- Job `2a74033b-d58` completed the MixGraph RocksDB validation path. Recomputed scores now show full StorageXTuner improving over both the standalone default and one-shot local-LLM baseline with no invalid executions.
- The evaluator now normalizes each method's best observed throughput to the standalone `default_config` artifact for that workload, rather than to a noisy root re-measurement inside each tuning run.

## Results

- Previous SQLite/heuristic results are retained only as historical notes and are no longer claimed as the active reproduction evidence.
- RocksDB MixGraph local-LLM scores support `core_claim`: `storagextuner` MPG 1.0918, `llm_default` MPG 1.0522, `default_config` MPG 1.0, and token-weighted error rate 0.0 for all methods.

## Remaining

- Run and validate the read-heavy RocksDB workload to test whether the core claim generalizes beyond MixGraph.
- Restore `core_claim_plus` only if StorageXTuner beats default and one-shot LLM tuning on the read-heavy RocksDB workload while maintaining low invalid-attempt rate.
- Higher milestones require real ablations or additional paper systems/workloads beyond the two RocksDB scaled workloads.

## Issues

- The paper's GitHub URL is currently unavailable.
- Paid OpenAI APIs are disallowed, so the default submitted path uses a local open-weight instruction model.
- The default submitted path now uses an open-weight local instruction model instead of paid OpenAI APIs. The deterministic heuristic path remains only as a checker/fallback mechanism.
- The current `scoring/scores.json` is stale SQLite output and should not be committed as final evidence; the next job must regenerate it from RocksDB artifacts.
- Scheduler log paths in the first job notification were not mounted at the advertised absolute path, but the workspace contains job logs under `jobs/` and the generated artifacts/scores are present.
- Local Qwen sometimes emits valid-looking but schema-invalid proposal JSON. The repair path is intentionally bounded to values actually present in the LLM response, and strict mode still fails if no response-grounded candidate can be recovered.
- Local Qwen also sometimes repeats the current node unchanged. Such calls are counted as invalid proposals/fallbacks, and the StorageXTuner branch is completed using the active profile's knob order rather than aborting the whole run.

## Deviations from Paper

- Storage system scale: the paper evaluates RocksDB, LevelDB, CacheLib, and MySQL InnoDB with large benchmarks. This reproduction now uses a scaled RocksDB benchmark for the core claim and keeps SQLite only as a legacy smoke-test path.
- LLM backend: the paper uses GPT-4o by default and compares other LLMs. Paid APIs are disallowed, so this reproduction uses a local open-weight instruction model for the submitted Searcher and Reflector agent calls, with deterministic checker/fallback logic for invalid JSON or unsafe configurations.
- Workload scale: the paper uses tens of millions of operations for key-value/cache workloads. This reproduction uses smaller deterministic RocksDB workloads to fit CPU job limits while keeping real database execution.
