# Progress

## What Works

- Paper analysis, briefing documents, and reference metrics are in place.
- A scaled implementation of the paper's actual agent loop runs on a real SQLite storage benchmark.
- The evaluator is method-independent and reads artifacts from `artifacts/`.
- `python validate.py --reference-only` passes.
- Continuation audit found no completed `scoring/scores.json`; the evaluator now fails fast when artifacts are missing instead of writing empty scores.
- The CPU reproduction job completed successfully and `python validate.py --compare` passes on generated scores.

## Results

- Core scaled MixGraph-style reproduction: default configuration reached 1.0x normalized gain, one-shot tuning reached 1.2613x, and the full StorageXTuner loop reached 1.7302x.
- Constraint result for the core claim: the full method's token-weighted error rate was 0.0, and evaluation reads method artifacts rather than recomputing the search.
- Ablation artifacts were generated for the MixGraph-style workload. Dynamic insights reached the highest raw throughput in this run, while the full method maintained zero invalid attempts.

## Remaining

- Run the expanded reproduction on a read-heavy workload to test `core_claim_plus`.
- If the read-heavy run is weak, inspect the search trajectory and adjust scale/search budget without changing the StorageXTuner loop.

## Issues

- The paper's GitHub URL is currently unavailable.
- Paid OpenAI APIs and full RocksDB/CacheLib/MySQL setups are not suitable for this autonomous compute environment, so the first reproduction uses a local SQLite storage-engine benchmark.
- Scheduler log paths in the job notification were not mounted at the advertised absolute path, but the workspace contains job logs under `jobs/d9241ad6-103/` and the generated artifacts/scores are present.

## Deviations from Paper

- Storage system scale: the paper evaluates RocksDB, LevelDB, CacheLib, and MySQL InnoDB with large benchmarks. This reproduction uses SQLite because it is a real configurable storage engine available without external builds or downloads. The tuning procedure is preserved.
- LLM backend: the paper uses GPT-4o by default and compares other LLMs. Paid APIs are disallowed, so this reproduction implements deterministic local reasoning stubs that preserve the agent roles, prompt/token accounting, tree search, insight memory, and validation feedback loop.
- Workload scale: the paper uses tens of millions of operations for key-value/cache workloads. This reproduction uses smaller deterministic SQLite workloads to fit CPU job limits while keeping real database execution.
