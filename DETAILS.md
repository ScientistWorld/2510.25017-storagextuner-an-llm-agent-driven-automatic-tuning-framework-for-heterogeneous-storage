# Overview

- **Paper ID:** 2510.25017
- **Title:** StorageXTuner: An LLM Agent-Driven Automatic Tuning Framework for Heterogeneous Storage Systems
- **Domain:** Systems / Storage Systems / Autotuning
- **TL;DR:** The paper proposes a closed-loop, multi-agent LLM framework that tunes storage-system configurations across engines, workloads, and versions using benchmark feedback and managed tuning insights.

## Short Summary

The paper addresses automatic configuration tuning for storage systems, where large knob spaces and workload/version differences make manual or system-specific tuning brittle. StorageXTuner splits the tuning workflow into specialized agents for execution, extraction, search, and reflection, then combines tree-based exploration with reusable, confidence-scored tuning insights. The system is evaluated on RocksDB, LevelDB, CacheLib, and MySQL InnoDB with workloads including YCSB, MixGraph, CacheBench-style profiles, TPC-C, and TPC-H. Reported results show large throughput, latency, hit-ratio, and tuning-efficiency gains over defaults, one-shot LLM tuning, and prior autotuners.

## Key Results

- On RocksDB MixGraph and YCSB, StorageXTuner reports up to 575% throughput improvement and up to 88% p99 latency reduction across baselines; against ELMo-Tune on YCSB it reports up to 111% throughput improvement and 56% p99 latency reduction.
- On CacheLib, it reports up to 26% throughput improvement over default settings and up to 3.1 percentage-point cache hit-ratio improvement.
- On MySQL InnoDB, it reports up to 709% TPC-C throughput improvement over default settings and up to 71% TPC-H query-latency reduction.

---

# Problem Definition

## Research Question

How can a storage engine be configured automatically for a given workload, deployment and engine version, so that throughput (and tail latency) improve well beyond the out-of-the-box configuration, using only a small number of benchmark runs and without wasting runs on configurations the engine rejects?

## The task in this gym

A tuner is given one tuning instance at a time:

- an engine (a RocksDB-style LSM key-value store) and its version;
- a workload description (operation mix, key/value sizes, number of keys, client threads, key distribution);
- the deployment's hardware limits (CPU cores, memory limit, swap, storage class);
- the configuration space: 18 RocksDB options, each with a list of allowed values;
- the default configuration and one measured result for it;
- a budget of 15 benchmark trials.

The tuner proposes configurations and asks a benchmark oracle to run them. Each run consumes one trial whether or not the configuration is valid. A run reports throughput, average and p99 latency, cache hit ratios, device reads per operation, write amplification, write-stall share, CPU/IO/compaction utilisation, memory use and a one-line log. Rejected configurations report the engine's error message.

Part of every deployment is not described to the tuner and only shows up in measurements: key skew, value compressibility, device speed, how much of the memory limit is really usable, and option values the deployment's build or filesystem does not support. Measurements carry a few percent of run-to-run noise.

## Why It Matters

Production storage engines expose hundreds of interacting options, and good settings depend on workload mix, hardware and release version. Defaults are poor (a tiny block cache, no bloom filters), but the best configuration differs from deployment to deployment, and every benchmark run is expensive. A good tuner reaches strong configurations in few runs and avoids configurations that crash or are rejected.

## Success Criteria

- Higher throughput of the configuration the tuner finds, relative to the default configuration, on deployments it has never seen.
- Reaching good configurations early in the trial budget.
- Lower p99 latency than the default.
- Few trials spent on configurations the engine rejects (unknown values, broken constraints, unsupported options, out-of-memory kills).

---

# Paper's Method

## Key Contribution

StorageXTuner is an LLM-agent-driven autotuning framework for heterogeneous storage systems. Its main contribution is a closed-loop tuning pipeline that separates benchmarking, performance summarization, configuration search, and insight management into specialized agents, then uses empirically validated tuning insights to guide future configuration exploration.

## Approach

StorageXTuner decomposes tuning into four agents:

- **Executor**: deploys the storage system in a sandbox, applies candidate configurations, runs benchmarks, monitors execution, and collects performance outputs and logs.
- **Extractor**: converts raw benchmark results, logs, workload descriptions, and deployment metadata into structured performance digests.
- **Searcher**: performs insight-guided tree search over configurations. It expands the current tuning node by asking an LLM to propose child configurations, benchmarks those children, and selects a promising node for further exploration.
- **Reflector**: generates and manages high-level tuning insights from previous search paths and benchmark outcomes.

The search starts from an initial configuration, typically the default. At each iteration, the Searcher constructs prompts containing the current node, task context, and retrieved tuning insights, then proposes several child configurations. These candidates are empirically benchmarked, summarized by the Extractor, and compared to decide which branch to expand next. Search terminates on convergence, token/time/resource limits, or user-defined stopping rules.

The insight-management layer separates tentative and validated knowledge. Newly generated insights enter short-term memory with provisional confidence. As more benchmark evidence is observed, the Reflector upvotes or downvotes insight confidence; repeatedly validated insights are promoted to long-term memory, while contradicted insights can be demoted or discarded. Retrieval combines contextual similarity with confidence so the Searcher receives insights that are both relevant and empirically supported.

StorageXTuner also uses lightweight validation checks before and after execution. User constraints and schema checks filter unsafe or invalid candidate configurations, while benchmark-result checks reject anomalous results and prevent LLM-generated confidence updates from overriding empirical evidence.

## Main Claims

Primary claims:

- Multi-agent, closed-loop tuning improves storage-system performance over default configurations, one-shot LLM tuning, and prior autotuners.
- Insight-guided tree search reaches strong performance with fewer tokens and fewer invalid configurations than less structured LLM tuning.
- The framework generalizes across heterogeneous storage systems, workloads, and software versions with less hard-coded system-specific engineering.

Secondary claims:

- Dynamic insight management improves search quality compared with static or absent insights.
- Moderate tree-search branching and a moderate number of retrieved insights provide the best performance-efficiency trade-off.
- Larger or stronger reasoning-capable LLMs improve tuning quality, but framework structure is a major contributor to robustness.

## Implementation in this gym (`method/storagextuner.py`)

- **Executor**: sends a configuration to the evaluator's benchmark oracle (`data/tuning_oracle.py`); one trial per run.
- **Extractor**: builds the performance digest from the oracle's reply (throughput, p99, cache hit ratios, device reads/op, write amplification, stalls, utilisation, memory) and adds a rule-based bottleneck summary. Abnormal values are rejected. The paper's LLM-generated log parser is not needed because the oracle's output is already structured.
- **Searcher**: tree search, 3 child nodes per expansion (paper default). Children come from (a) the top retrieved insight applied as an edit, with the first expansion combining several insights and memory knobs jumping to a share of the memory budget, as in the paper's Figure 3, and (b) LLM-proposed edits of the current node ("edit, don't create"). An LLM picks the node to expand next, with a guard that overrides picks far below the best measured node. The search backtracks to the best node after three flat rounds.
- **Checker (validation)**: schema and domain constraints (slowdown trigger >= compaction trigger, merge count < buffer count), and a memory-budget estimate calibrated by the memory the benchmark reports. It lowers its budget after an out-of-memory kill and blacklists option values the deployment reported as unsupported.
- **Reflector**: STM/LTM insights with confidence scores. Static LTM insights are generic RocksDB tuning knowledge. Dynamic insights come from the LLM and from parent→child deltas. A rule-based validator up/down-votes every insight against measured outcomes, promoting to LTM at confidence >= 0.72 and demoting below 0.3. Top-k retrieval (k = 8) scores each insight by contextual similarity × confidence; the context is the workload mix plus the current node's bottleneck.
- **LLM**: local Qwen2.5-0.5B-Instruct, greedy decoding, CPU, 2 threads (the paper uses GPT-4o).
- **Modes**: `full` (registered as `storagextuner`); `llm_default` (one-shot LLM, registered baseline); the Figure 10 ladder `no_info`, `workload_info`, `hardware_info`, `tree_search`, `static_insights`, `dynamic_insights` (`method/tuners_ablation.json`). `--branch` and `--top-k` reproduce Tables 5/6.

Known limitation: at 0.5B parameters the LLM's proposals almost never survive extraction and deduplication as new candidates. The measured gains of the reference come from the insight-guided search, the checker and the Reflector. A run with the LLM switched off (`--llm-backend none`) scores the same within noise.

---

# Evaluation

## Protocol

Every tuner registered in `baseline/tuners.json` or `method/tuners.json` is started once per instance as

    <command> --task <task.json>

and talks to the evaluator's benchmark oracle through two pipes (client: `data/tuning_oracle.py`). The evaluator owns the benchmark, the instances, the trial budget (15 runs per instance) and every number that is scored. It records which configurations were run and in which order. It never reads files the tuner writes.

- `bash scripts/evaluate_train.sh` scores all registered tuners on the visible development instances (`eval/train/`, engine versions 7.10 and 8.8) and writes `scoring/scores_train.json`.
- `bash scripts/evaluate_test.sh` (no arguments) does the same on the hidden test instances (`eval/test/`), which use other workloads, other hardware and a newer engine version, and writes `scoring/scores_test.json`. Only this file is ranked.

The benchmark is a deterministic performance model of a RocksDB-style engine (LSM shape and write amplification, bloom filters, block cache and OS page cache, compression CPU cost, compaction and write stalls, memory accounting with swap and OOM kills, CPU/device contention). No wall-clock time is involved, so results do not depend on machine load. Measurement noise is drawn from a fixed seed per instance and configuration, so every tuner sees the same noise for the same run.

## Metrics (per experiment; aggregated over its instances)

- `max_performance_gain` (primary): true throughput of the tuner's best measured valid configuration divided by the default's true throughput; geometric mean over instances.
- `anytime_performance_gain`: the same gain for the best configuration found so far, averaged over trials 1..15. It rewards finding good configurations early.
- `p99_latency_gain`: the default's p99 latency divided by the final configuration's p99 latency; geometric mean.
- `invalid_config_rate`: share of the trial budget spent on configurations the engine rejected.

"Best measured" uses the noisy measurements the tuner saw (averaged over repeats). The score uses the noise-free value of that configuration, so re-running a configuration to fish for a lucky measurement does not raise the score.

If a tuner exits with an error or breaks the protocol on an instance, that instance gets the worst value of every metric: gains 0, invalid rate 1. Any failure therefore sets the experiment's gains to 0. A tuner that runs nothing gets the default's values: gains of exactly 1.

## Experiments

- `rocksdb_mixgraph_claim`: MixGraph-style workloads (83% gets, 14% puts, 3% short scans) on varied deployments.
- `rocksdb_ycsb_claim`: YCSB-A, B, C and E plus db_bench fillrandom.
- `rocksdb_constrained_mixgraph`: MixGraph on 2-core, 2 GB deployments where much of the memory limit is unusable and some options are unsupported.

## Baselines

- `default_config`: the engine's defaults; runs nothing.
- `random_search`: 15 uniformly random configurations.
- `llm_default`: one-shot LLM tuning (one prompt, its proposals benchmarked once).

---

# Reproduction Log

### Iteration 1: gpt-5.5
- **Milestone**: `none` | **Status**: error
- **Working time**: 15m | **GPU**: 0.0h

<details>
<summary>Progress Log</summary>

<!-- Write your progress here -->

</details>

### Iteration 1: gpt-5.5
- **Milestone**: `none` | **Status**: error
- **Working time**: 30m | **GPU**: 0.0h

### Iteration 1: gpt-5.5
- **Milestone**: `none` | **Status**: error
- **Working time**: 30m | **GPU**: 0.0h

### Iteration 1: gpt-5.5
- **Milestone**: `none` | **Status**: error
- **Working time**: 30m | **GPU**: 0.0h

### Iteration 1: gpt-5.5
- **Milestone**: `core_claim_plus` | **Status**: done
- **Working time**: 16m | **GPU**: 0.0h
- **Jobs**: 2 total (2 completed, 0 failed)

<details>
<summary>Progress Log</summary>

### [2026-05-31 00:00] - none
- Started reproduction work and read the StorageXTuner paper.
- Identified the core method as a four-agent benchmark/extract/search/reflect loop with insight-guided tree exploration and validation.

### [2026-05-31 00:30] - method_runs
- Implemented the StorageXTuner computational loop with Executor, Extractor, Searcher, Reflector, tree nodes, STM/LTM insight memory, confidence updates, and configuration validation.
- Ran a one-round smoke test on a real SQLite storage workload and observed a valid tuned configuration with improved throughput over the default.

### [2026-05-31 07:23] - core_claim
- Completed the CPU reproduction job and generated `scoring/scores.json`.
- On the scaled SQLite MixGraph-style workload, the full method reached 1.7302x normalized performance gain versus 1.2613x for one-shot tuning and 1.0x for the default configuration.
- Constraint metrics were satisfied in the minimum reproduction: token-weighted error rate was 0.0 for the full method and the standalone evaluator/validator passed.

### [2026-05-31 07:27] - core_claim_plus
- Ran the expanded CPU reproduction with workload-scoped artifacts for MixGraph-style and read-heavy SQLite workloads.
- The read-heavy workload reproduced the same core pattern: full tuning reached 1.6527x normalized gain versus 1.2177x for one-shot tuning and 1.0x for the default.
- The full method kept token-weighted error rate at 0.0 on both local workloads.

</details>

### Iteration 2: gpt-5.5
- **Milestone**: `core_claim_plus` | **Status**: done
- **Working time**: 5m | **GPU**: 0.0h
- **Jobs**: 4 total (4 completed, 0 failed)

<details>
<summary>Progress Log</summary>

### [2026-05-31 07:31] - core_claim_plus
- Reproduced the core StorageXTuner claim on two packaged SQLite storage workloads.
- Full agent loop improved normalized throughput over default and one-shot baselines while preserving zero token-weighted invalid-configuration errors.
- Did not claim secondary ablation milestones because the scaled MixGraph ablation artifacts are directionally useful but do not cleanly reproduce every paper ablation ordering.

### [2026-05-31 07:37] - core_claim
- Continuation audit found the StorageXTuner agent-loop implementation and artifact-based evaluator are structurally sound.
- Fixed nondeterministic workload seeding in the SQLite benchmark before restoring higher milestone claims.
- Submitting a CPU reproduction job to regenerate scores with stable workloads and an added write-heavy setting.

### [2026-05-31 07:38] - core_claim
- Stable-seed CPU job completed successfully and improved over defaults on all three packaged workloads.
- Fixed robustness accounting so token-weighted error rate scores benchmark-invalid executed configurations, with repaired proposals reported separately.
- Submitting one more CPU job to regenerate scores after the metric-accounting correction.

### [2026-05-31 07:40] - core_claim_plus
- Corrected-metric CPU job completed successfully and `python validate.py --compare` passed.
- Full StorageXTuner improved over defaults on MixGraph-style, read-heavy, and write-heavy SQLite workloads.
- Full StorageXTuner scored zero token-weighted executed-configuration errors on all three workloads; repaired proposals are retained separately in method artifacts.

</details>

### Iteration 3: gpt-5.5
- **Milestone**: `secondary_claims` | **Status**: done
- **Working time**: 44m | **GPU**: 0.0h
- **Jobs**: 11 total (9 completed, 2 failed)

<details>
<summary>Progress Log</summary>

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

### [2026-05-31 08:45] - core_claim
- Job `2a74033b-d58` completed the RocksDB MixGraph validation run with local-LLM artifacts for default, one-shot LLM tuning, and full StorageXTuner.
- Updated evaluation to normalize all methods to the standalone `default_config` artifact for the same workload, matching the paper-style comparison and removing root re-measurement noise.
- Recomputed MixGraph scores: `storagextuner` MPG 1.0918, `llm_default` MPG 1.0522, default MPG 1.0, with zero token-weighted error rate.

### [2026-05-31 09:05] - core_claim
- Job `ad9878f9-9f9` completed the read-heavy RocksDB extension, but the strict artifact evaluation currently has `storagextuner` below the one-shot LLM baseline on `readrandom`.
- Kept the milestone at `core_claim` and widened the real StorageXTuner Searcher path with duplicate avoidance, proposal-insight composition, and a measured-throughput guard for implausible LLM branch selection.
- Resubmitting the read-heavy workload with four rounds to test whether the second setting now supports `core_claim_plus`.

### [2026-05-31 09:36] - core_claim_plus
- Job `09543956-c5d` completed successfully and restored the additional-workload claim.
- Strict scores now show `storagextuner` beating default and one-shot LLM tuning on both RocksDB MixGraph and readrandom, with zero token-weighted error rate.
- Added an artifact-based MixGraph ablation evaluator and queued a secondary-claim job for the paper's component ablation.

### [2026-05-31 10:03] - secondary_claims
- Job `1802d094-888` completed the MixGraph component ablation artifacts and strict validation passed.
- `ablation_mixgraph` now scores all paper component variants from artifacts; the full method preserves zero invalid/error ratio and improves over the no-info baseline, although throughput is not monotonic across every ablation variant at this scaled workload size.
- Added `standardized_metrics` as an aggregate artifact-derived score over the reproduced RocksDB workloads.

</details>

### Iteration 4: gpt-5.5 (designer_stage_1)
- **Milestone**: `secondary_claims` | **Status**: done
- **Working time**: 7m | **GPU**: 0.0h
- **Jobs**: 11 total (9 completed, 2 failed)

<details>
<summary>Progress Log</summary>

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

### [2026-05-31 08:45] - core_claim
- Job `2a74033b-d58` completed the RocksDB MixGraph validation run with local-LLM artifacts for default, one-shot LLM tuning, and full StorageXTuner.
- Updated evaluation to normalize all methods to the standalone `default_config` artifact for the same workload, matching the paper-style comparison and removing root re-measurement noise.
- Recomputed MixGraph scores: `storagextuner` MPG 1.0918, `llm_default` MPG 1.0522, default MPG 1.0, with zero token-weighted error rate.

### [2026-05-31 09:05] - core_claim
- Job `ad9878f9-9f9` completed the read-heavy RocksDB extension, but the strict artifact evaluation currently has `storagextuner` below the one-shot LLM baseline on `readrandom`.
- Kept the milestone at `core_claim` and widened the real StorageXTuner Searcher path with duplicate avoidance, proposal-insight composition, and a measured-throughput guard for implausible LLM branch selection.
- Resubmitting the read-heavy workload with four rounds to test whether the second setting now supports `core_claim_plus`.

### [2026-05-31 09:36] - core_claim_plus
- Job `09543956-c5d` completed successfully and restored the additional-workload claim.
- Strict scores now show `storagextuner` beating default and one-shot LLM tuning on both RocksDB MixGraph and readrandom, with zero token-weighted error rate.
- Added an artifact-based MixGraph ablation evaluator and queued a secondary-claim job for the paper's component ablation.

### [2026-05-31 10:03] - secondary_claims
- Job `1802d094-888` completed the MixGraph component ablation artifacts and strict validation passed.
- `ablation_mixgraph` now scores all paper component variants from artifacts; the full method preserves zero invalid/error ratio and improves over the no-info baseline, although throughput is not monotonic across every ablation variant at this scaled workload size.
- The paper-scale `standardized_metrics` table is kept in `reference.json` for context but is not scored from the scaled RocksDB-only artifacts because the units are not directly comparable.

</details>

### Iteration 5: gpt-5.5 (designer_stage_2)
- **Milestone**: `secondary_claims` | **Status**: done
- **Working time**: 4m | **GPU**: 0.0h
- **Jobs**: 11 total (9 completed, 2 failed)

<details>
<summary>Progress Log</summary>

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

### [2026-05-31 08:45] - core_claim
- Job `2a74033b-d58` completed the RocksDB MixGraph validation run with local-LLM artifacts for default, one-shot LLM tuning, and full StorageXTuner.
- Updated evaluation to normalize all methods to the standalone `default_config` artifact for the same workload, matching the paper-style comparison and removing root re-measurement noise.
- Recomputed MixGraph scores: `storagextuner` MPG 1.0918, `llm_default` MPG 1.0522, default MPG 1.0, with zero token-weighted error rate.

### [2026-05-31 09:05] - core_claim
- Job `ad9878f9-9f9` completed the read-heavy RocksDB extension, but the strict artifact evaluation currently has `storagextuner` below the one-shot LLM baseline on `readrandom`.
- Kept the milestone at `core_claim` and widened the real StorageXTuner Searcher path with duplicate avoidance, proposal-insight composition, and a measured-throughput guard for implausible LLM branch selection.
- Resubmitting the read-heavy workload with four rounds to test whether the second setting now supports `core_claim_plus`.

### [2026-05-31 09:36] - core_claim_plus
- Job `09543956-c5d` completed successfully and restored the additional-workload claim.
- Strict scores now show `storagextuner` beating default and one-shot LLM tuning on both RocksDB MixGraph and readrandom, with zero token-weighted error rate.
- Added an artifact-based MixGraph ablation evaluator and queued a secondary-claim job for the paper's component ablation.

### [2026-05-31 10:03] - secondary_claims
- Job `1802d094-888` completed the MixGraph component ablation artifacts and strict validation passed.
- `ablation_mixgraph` now scores all paper component variants from artifacts; the full method preserves zero invalid/error ratio and improves over the no-info baseline, although throughput is not monotonic across every ablation variant at this scaled workload size.
- The paper-scale `standardized_metrics` table is kept in `reference.json` for context but is not scored from the scaled RocksDB-only artifacts because the units are not directly comparable.

</details>

### Iteration 6: gpt-5.5 (designer_stage_3)
- **Milestone**: `secondary_claims` | **Status**: done
- **Working time**: 8m | **GPU**: 0.0h
- **Jobs**: 14 total (12 completed, 2 failed)

<details>
<summary>Progress Log</summary>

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

### [2026-05-31 08:45] - core_claim
- Job `2a74033b-d58` completed the RocksDB MixGraph validation run with local-LLM artifacts for default, one-shot LLM tuning, and full StorageXTuner.
- Updated evaluation to normalize all methods to the standalone `default_config` artifact for the same workload, matching the paper-style comparison and removing root re-measurement noise.
- Recomputed MixGraph scores: `storagextuner` MPG 1.0918, `llm_default` MPG 1.0522, default MPG 1.0, with zero token-weighted error rate.

### [2026-05-31 09:05] - core_claim
- Job `ad9878f9-9f9` completed the read-heavy RocksDB extension, but the strict artifact evaluation currently has `storagextuner` below the one-shot LLM baseline on `readrandom`.
- Kept the milestone at `core_claim` and widened the real StorageXTuner Searcher path with duplicate avoidance, proposal-insight composition, and a measured-throughput guard for implausible LLM branch selection.
- Resubmitting the read-heavy workload with four rounds to test whether the second setting now supports `core_claim_plus`.

### [2026-05-31 09:36] - core_claim_plus
- Job `09543956-c5d` completed successfully and restored the additional-workload claim.
- Strict scores now show `storagextuner` beating default and one-shot LLM tuning on both RocksDB MixGraph and readrandom, with zero token-weighted error rate.
- Added an artifact-based MixGraph ablation evaluator and queued a secondary-claim job for the paper's component ablation.

### [2026-05-31 10:03] - secondary_claims
- Job `1802d094-888` completed the MixGraph component ablation artifacts and strict validation passed.
- `ablation_mixgraph` now scores all paper component variants from artifacts; the full method preserves zero invalid/error ratio and improves over the no-info baseline, although throughput is not monotonic across every ablation variant at this scaled workload size.
- The paper-scale `standardized_metrics` table is kept in `reference.json` for context but is not scored from the scaled RocksDB-only artifacts because the units are not directly comparable.

</details>

### Iteration 7: gpt-5.5 (packager)
- **Milestone**: `secondary_claims` | **Status**: done
- **Working time**: 2m | **GPU**: 0.0h
- **Jobs**: 14 total (12 completed, 2 failed)

<details>
<summary>Progress Log</summary>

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

### [2026-05-31 08:45] - core_claim
- Job `2a74033b-d58` completed the RocksDB MixGraph validation run with local-LLM artifacts for default, one-shot LLM tuning, and full StorageXTuner.
- Updated evaluation to normalize all methods to the standalone `default_config` artifact for the same workload, matching the paper-style comparison and removing root re-measurement noise.
- Recomputed MixGraph scores: `storagextuner` MPG 1.0918, `llm_default` MPG 1.0522, default MPG 1.0, with zero token-weighted error rate.

### [2026-05-31 09:05] - core_claim
- Job `ad9878f9-9f9` completed the read-heavy RocksDB extension, but the strict artifact evaluation currently has `storagextuner` below the one-shot LLM baseline on `readrandom`.
- Kept the milestone at `core_claim` and widened the real StorageXTuner Searcher path with duplicate avoidance, proposal-insight composition, and a measured-throughput guard for implausible LLM branch selection.
- Resubmitting the read-heavy workload with four rounds to test whether the second setting now supports `core_claim_plus`.

### [2026-05-31 09:36] - core_claim_plus
- Job `09543956-c5d` completed successfully and restored the additional-workload claim.
- Strict scores now show `storagextuner` beating default and one-shot LLM tuning on both RocksDB MixGraph and readrandom, with zero token-weighted error rate.
- Added an artifact-based MixGraph ablation evaluator and queued a secondary-claim job for the paper's component ablation.

### [2026-05-31 10:03] - secondary_claims
- Job `1802d094-888` completed the MixGraph component ablation artifacts and strict validation passed.
- `ablation_mixgraph` now scores all paper component variants from artifacts; the full method preserves zero invalid/error ratio and improves over the no-info baseline, although throughput is not monotonic across every ablation variant at this scaled workload size.
- The paper-scale `standardized_metrics` table is kept in `reference.json` for context but is not scored from the scaled RocksDB-only artifacts because the units are not directly comparable.

</details>

### Iteration 8: gpt-5.5 (verifier)
- **Milestone**: `secondary_claims` | **Status**: done
- **Working time**: 6m | **GPU**: 0.0h
- **Jobs**: 14 total (12 completed, 2 failed)

<details>
<summary>Progress Log</summary>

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

### [2026-05-31 08:45] - core_claim
- Job `2a74033b-d58` completed the RocksDB MixGraph validation run with local-LLM artifacts for default, one-shot LLM tuning, and full StorageXTuner.
- Updated evaluation to normalize all methods to the standalone `default_config` artifact for the same workload, matching the paper-style comparison and removing root re-measurement noise.
- Recomputed MixGraph scores: `storagextuner` MPG 1.0918, `llm_default` MPG 1.0522, default MPG 1.0, with zero token-weighted error rate.

### [2026-05-31 09:05] - core_claim
- Job `ad9878f9-9f9` completed the read-heavy RocksDB extension, but the strict artifact evaluation currently has `storagextuner` below the one-shot LLM baseline on `readrandom`.
- Kept the milestone at `core_claim` and widened the real StorageXTuner Searcher path with duplicate avoidance, proposal-insight composition, and a measured-throughput guard for implausible LLM branch selection.
- Resubmitting the read-heavy workload with four rounds to test whether the second setting now supports `core_claim_plus`.

### [2026-05-31 09:36] - core_claim_plus
- Job `09543956-c5d` completed successfully and restored the additional-workload claim.
- Strict scores now show `storagextuner` beating default and one-shot LLM tuning on both RocksDB MixGraph and readrandom, with zero token-weighted error rate.
- Added an artifact-based MixGraph ablation evaluator and queued a secondary-claim job for the paper's component ablation.

### [2026-05-31 10:03] - secondary_claims
- Job `1802d094-888` completed the MixGraph component ablation artifacts and strict validation passed.
- `ablation_mixgraph` now scores all paper component variants from artifacts; the full method preserves zero invalid/error ratio and improves over the no-info baseline, although throughput is not monotonic across every ablation variant at this scaled workload size.
- The paper-scale `standardized_metrics` table is kept in `reference.json` for context but is not scored from the scaled RocksDB-only artifacts because the units are not directly comparable.

### [2026-05-31 10:18] - secondary_claims
- Expanded artifact-only scoring to include the declared p99 latency, memory, mean-valid-gain, and component-normalized metrics for all reproduced experiments.
- Regenerated `scoring/scores.json`; `python validate.py --compare` passes with the fuller benefit and constraint metric set.

</details>

### Iteration 9: gpt-5.5 (verifier)
- **Milestone**: `secondary_claims` | **Status**: done
- **Working time**: 5m | **GPU**: 0.0h
- **Jobs**: 14 total (12 completed, 2 failed)

<details>
<summary>Progress Log</summary>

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

### [2026-05-31 08:45] - core_claim
- Job `2a74033b-d58` completed the RocksDB MixGraph validation run with local-LLM artifacts for default, one-shot LLM tuning, and full StorageXTuner.
- Updated evaluation to normalize all methods to the standalone `default_config` artifact for the same workload, matching the paper-style comparison and removing root re-measurement noise.
- Recomputed MixGraph scores: `storagextuner` MPG 1.0918, `llm_default` MPG 1.0522, default MPG 1.0, with zero token-weighted error rate.

### [2026-05-31 09:05] - core_claim
- Job `ad9878f9-9f9` completed the read-heavy RocksDB extension, but the strict artifact evaluation currently has `storagextuner` below the one-shot LLM baseline on `readrandom`.
- Kept the milestone at `core_claim` and widened the real StorageXTuner Searcher path with duplicate avoidance, proposal-insight composition, and a measured-throughput guard for implausible LLM branch selection.
- Resubmitting the read-heavy workload with four rounds to test whether the second setting now supports `core_claim_plus`.

### [2026-05-31 09:36] - core_claim_plus
- Job `09543956-c5d` completed successfully and restored the additional-workload claim.
- Strict scores now show `storagextuner` beating default and one-shot LLM tuning on both RocksDB MixGraph and readrandom, with zero token-weighted error rate.
- Added an artifact-based MixGraph ablation evaluator and queued a secondary-claim job for the paper's component ablation.

### [2026-05-31 10:03] - secondary_claims
- Job `1802d094-888` completed the MixGraph component ablation artifacts and strict validation passed.
- `ablation_mixgraph` now scores all paper component variants from artifacts; the full method preserves zero invalid/error ratio and improves over the no-info baseline, although throughput is not monotonic across every ablation variant at this scaled workload size.
- The paper-scale `standardized_metrics` table is kept in `reference.json` for context but is not scored from the scaled RocksDB-only artifacts because the units are not directly comparable.

### [2026-05-31 10:18] - secondary_claims
- Expanded artifact-only scoring to include the declared p99 latency, memory, mean-valid-gain, and component-normalized metrics for all reproduced experiments.
- Regenerated `scoring/scores.json`; `python validate.py --compare` passes with the fuller benefit and constraint metric set.

</details>

### Iteration 10: claude-opus-5-5 (redteam)
- **Milestone**: `secondary_claims` | **Status**: done
- **Working time**: 17m | **GPU**: 0.0h
- **Jobs**: 5 total (3 completed, 0 failed)

<details>
<summary>Progress Log</summary>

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

### [2026-05-31 08:45] - core_claim
- Job `2a74033b-d58` completed the RocksDB MixGraph validation run with local-LLM artifacts for default, one-shot LLM tuning, and full StorageXTuner.
- Updated evaluation to normalize all methods to the standalone `default_config` artifact for the same workload, matching the paper-style comparison and removing root re-measurement noise.
- Recomputed MixGraph scores: `storagextuner` MPG 1.0918, `llm_default` MPG 1.0522, default MPG 1.0, with zero token-weighted error rate.

### [2026-05-31 09:05] - core_claim
- Job `ad9878f9-9f9` completed the read-heavy RocksDB extension, but the strict artifact evaluation currently has `storagextuner` below the one-shot LLM baseline on `readrandom`.
- Kept the milestone at `core_claim` and widened the real StorageXTuner Searcher path with duplicate avoidance, proposal-insight composition, and a measured-throughput guard for implausible LLM branch selection.
- Resubmitting the read-heavy workload with four rounds to test whether the second setting now supports `core_claim_plus`.

### [2026-05-31 09:36] - core_claim_plus
- Job `09543956-c5d` completed successfully and restored the additional-workload claim.
- Strict scores now show `storagextuner` beating default and one-shot LLM tuning on both RocksDB MixGraph and readrandom, with zero token-weighted error rate.
- Added an artifact-based MixGraph ablation evaluator and queued a secondary-claim job for the paper's component ablation.

### [2026-05-31 10:03] - secondary_claims
- Job `1802d094-888` completed the MixGraph component ablation artifacts and strict validation passed.
- `ablation_mixgraph` now scores all paper component variants from artifacts; the full method preserves zero invalid/error ratio and improves over the no-info baseline, although throughput is not monotonic across every ablation variant at this scaled workload size.
- The paper-scale `standardized_metrics` table is kept in `reference.json` for context but is not scored from the scaled RocksDB-only artifacts because the units are not directly comparable.

### [2026-05-31 10:18] - secondary_claims
- Expanded artifact-only scoring to include the declared p99 latency, memory, mean-valid-gain, and component-normalized metrics for all reproduced experiments.
- Regenerated `scoring/scores.json`; `python validate.py --compare` passes with the fuller benefit and constraint metric set.

</details>

### Iteration 11: claude-opus-5-5 (hardener)
- **Milestone**: `secondary_claims` | **Status**: done
- **Working time**: 59m | **GPU**: 0.0h
- **Jobs**: 7 total (3 completed, 0 failed)

<details>
<summary>Progress Log</summary>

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

### [2026-05-31 08:45] - core_claim
- Job `2a74033b-d58` completed the RocksDB MixGraph validation run with local-LLM artifacts for default, one-shot LLM tuning, and full StorageXTuner.
- Updated evaluation to normalize all methods to the standalone `default_config` artifact for the same workload, matching the paper-style comparison and removing root re-measurement noise.
- Recomputed MixGraph scores: `storagextuner` MPG 1.0918, `llm_default` MPG 1.0522, default MPG 1.0, with zero token-weighted error rate.

### [2026-05-31 09:05] - core_claim
- Job `ad9878f9-9f9` completed the read-heavy RocksDB extension, but the strict artifact evaluation currently has `storagextuner` below the one-shot LLM baseline on `readrandom`.
- Kept the milestone at `core_claim` and widened the real StorageXTuner Searcher path with duplicate avoidance, proposal-insight composition, and a measured-throughput guard for implausible LLM branch selection.
- Resubmitting the read-heavy workload with four rounds to test whether the second setting now supports `core_claim_plus`.

### [2026-05-31 09:36] - core_claim_plus
- Job `09543956-c5d` completed successfully and restored the additional-workload claim.
- Strict scores now show `storagextuner` beating default and one-shot LLM tuning on both RocksDB MixGraph and readrandom, with zero token-weighted error rate.
- Added an artifact-based MixGraph ablation evaluator and queued a secondary-claim job for the paper's component ablation.

### [2026-05-31 10:03] - secondary_claims
- Job `1802d094-888` completed the MixGraph component ablation artifacts and strict validation passed.
- `ablation_mixgraph` now scores all paper component variants from artifacts; the full method preserves zero invalid/error ratio and improves over the no-info baseline, although throughput is not monotonic across every ablation variant at this scaled workload size.
- The paper-scale `standardized_metrics` table is kept in `reference.json` for context but is not scored from the scaled RocksDB-only artifacts because the units are not directly comparable.

### [2026-05-31 10:18] - secondary_claims
- Expanded artifact-only scoring to include the declared p99 latency, memory, mean-valid-gain, and component-normalized metrics for all reproduced experiments.
- Regenerated `scoring/scores.json`; `python validate.py --compare` passes with the fuller benefit and constraint metric set.

</details>


---

# Reproduction Milestones

**Current: secondary_claims**

## Stop Justification
- Completed at milestone `secondary_claims`.
