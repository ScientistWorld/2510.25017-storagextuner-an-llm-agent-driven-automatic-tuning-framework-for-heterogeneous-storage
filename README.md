# StorageXTuner: An LLM Agent-Driven Automatic Tuning Framework for Heterogeneous Storage Systems

<!-- scope-note -->
> [!NOTE]
> **Not a full reproduction of the paper.** This environment keeps the paper's core problem at a reduced scale so it is easy to run. It measures an AI scientist's idea and how well it is carried out, not the full research loop.

| This paper | Scientist World, the framework this environment belongs to |
|:---:|:---:|
| <a href="https://arxiv.org/abs/2510.25017"><img alt="This paper on arXiv" src="https://img.shields.io/badge/arXiv-2510.25017-b31b1b?logo=arxiv&logoColor=white"></a> | <a href="https://arxiv.org/abs/2611.08478"><img alt="Scientist World on arXiv" src="https://img.shields.io/badge/arXiv-2611.08478-b31b1b?logo=arxiv&logoColor=white"></a> <a href="https://github.com/zlab-princeton/scientist_world"><img alt="Scientist World code" src="https://img.shields.io/badge/Code-Scientist_World-181717?logo=github&logoColor=white"></a> <a href="https://github.com/zlab-princeton/scientist_world_cli"><img alt="Command line code" src="https://img.shields.io/badge/Code-Command_line-181717?logo=github&logoColor=white"></a> |

| **Paper ID** | [2510.25017](https://arxiv.org/abs/2510.25017) |
|:---|:---|
| **Domain** | Systems / Storage Systems / Autotuning |
| **TL;DR** | The paper proposes a closed-loop, multi-agent LLM framework that tunes storage-system configurations across engines, workloads, and versions using benchmark feedback and managed tuning insights. |

## Summary

The paper addresses automatic configuration tuning for storage systems, where large knob spaces and workload/version differences make manual or system-specific tuning brittle. StorageXTuner splits the tuning workflow into specialized agents for execution, extraction, search, and reflection, then combines tree-based exploration with reusable, confidence-scored tuning insights. The system is evaluated on RocksDB, LevelDB, CacheLib, and MySQL InnoDB with workloads including YCSB, MixGraph, CacheBench-style profiles, TPC-C, and TPC-H. Reported results show large throughput, latency, hit-ratio, and tuning-efficiency gains over defaults, one-shot LLM tuning, and prior autotuners.

## Problem

How can storage systems be automatically configured for a given workload, deployment, and software version so that performance improves over default and existing tuned configurations while keeping tuning cost, invalid configuration attempts, and version-specific manual engineering low?

The benchmark problem is iterative storage-system autotuning. A candidate solution receives a storage engine, a workload description or benchmark, resource limits, and a tunable configuration space. It must propose configurations, run or consume benchmark feedback, and converge to high-performing settings under a bounded tuning budget.

## The paper's method

StorageXTuner is an LLM-agent-driven autotuning framework for heterogeneous storage systems. Its main contribution is a closed-loop tuning pipeline that separates benchmarking, performance summarization, configuration search, and insight management into specialized agents, then uses empirically validated tuning insights to guide future configuration exploration.

## Key results of the paper

- On RocksDB MixGraph and YCSB, StorageXTuner reports up to 575% throughput improvement and up to 88% p99 latency reduction across baselines; against ELMo-Tune on YCSB it reports up to 111% throughput improvement and 56% p99 latency reduction.
- On CacheLib, it reports up to 26% throughput improvement over default settings and up to 3.1 percentage-point cache hit-ratio improvement.
- On MySQL InnoDB, it reports up to 709% TPC-C throughput improvement over default settings and up to 71% TPC-H query-latency reduction.

## Run it

```bash
pip install sciworld
sw research 2510.25017 --mode innovate --agent claude-code
sw evaluate 2510.25017
```

## More

The full problem statement, method notes, evaluation protocol and reproduction log are in [DETAILS.md](DETAILS.md).

