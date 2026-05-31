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

How can storage systems be automatically configured for a given workload, deployment, and software version so that performance improves over default and existing tuned configurations while keeping tuning cost, invalid configuration attempts, and version-specific manual engineering low?

The benchmark problem is iterative storage-system autotuning. A candidate solution receives a storage engine, a workload description or benchmark, resource limits, and a tunable configuration space. It must propose configurations, run or consume benchmark feedback, and converge to high-performing settings under a bounded tuning budget.

## Why It Matters

Production storage engines expose hundreds of interacting knobs, and good settings vary across workload mix, hardware limits, and release versions. Manual tuning is slow and brittle; an effective automatic tuner would reduce operational effort while improving throughput, latency, hit ratio, or query/runtime performance.

## Success Criteria

A successful solution should:

- Improve the relevant storage performance metric over default settings and competitive autotuning baselines.
- Preserve operational validity by avoiding configurations that fail to parse, violate constraints, or crash the benchmark.
- Reach strong performance with modest tuning cost, measured by trials, time, and LLM token usage when applicable.
- Transfer across workloads, storage systems, and software versions without hard-coded version-specific fixes.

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

---

# Evaluation

## Metrics

Use benchmark-specific performance metrics plus tuning-efficiency and robustness metrics.

- **Throughput**: operations per second, kops/s, transactions per second, or benchmark-specific throughput. Higher is better.
- **Latency**: p99 latency or query runtime, depending on benchmark. Lower is better.
- **Cache hit ratio**: fraction of cache lookups served from cache. Higher is better.
- **Max Performance Gain (MPG)**: peak performance normalized to the baseline performance for that task. Higher is better.
- **Token Cost to 95% Max Performance (TC95)**: total LLM tokens consumed before reaching 95% of the best observed performance. Lower is better.
- **Token Efficiency (TE)**: performance gain per 1,000 LLM tokens. Higher is better.
- **Token-Weighted Error Rate (TWER)**: invalid or error-prone configurations per 1,000 LLM tokens. Lower is better.

Invalid configurations include syntax errors, unrecognized options, resource-limit violations, benchmark execution failures, or unsafe settings rejected by the evaluation harness.

## Baselines and Targets

Reference baselines include storage-system defaults and prior autotuning approaches appropriate to the target system:

- RocksDB: default configuration, ADOC, Endure, ELMo-Tune, and a one-shot LLM tuning baseline.
- CacheLib: default configuration and a one-shot LLM tuning baseline.
- MySQL InnoDB: default configuration, SMAC, DDPG, lambda-Tune, and a one-shot LLM tuning baseline.
- Cross-version key-value tuning: default configuration, SILK where applicable, and ELMo-Tune where applicable.

Paper-reported reference values are stored in `scoring/reference.json` for standardized metrics, MixGraph ablations, fillrandom cross-version throughput, child-node sensitivity, and insight-count sensitivity. A strong reproduction should match the direction of these results: improved peak performance, lower tuning cost, fewer invalid configurations, and stable behavior across versions.

## Evaluation Protocol

Run each tuning method under the same hardware/resource limits, workload generator, benchmark duration, configuration search space, and tuning budget. The paper reports experiments on a single-node workstation with 2 CPU cores, 4 GB DRAM, and 4 GB swap unless otherwise specified.

For key-value stores, evaluate RocksDB with YCSB and MixGraph-style workloads; write-intensive workloads use 50 million key-value pairs, and read-related workloads access at least 20 million key-value pairs with 16-byte keys and 48-byte values. For CacheLib, use write-intensive, read-intensive, and mixed workloads with 50 million operations, average item size 128 bytes, and lookup-to-insert ratios of 1:9, 9:1, and 5:5 respectively. For MySQL InnoDB, use TPC-C and TPC-H with 1 GB and 5 GB databases respectively.

Average reported benchmark performance over at least three runs. Keep preprocessing, workload generation, resource limits, and validity checks consistent between training/tuning and final evaluation.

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


---

# Reproduction Milestones

**Current: core_claim_plus**

## Stop Justification
- Completed at milestone `core_claim_plus`.
