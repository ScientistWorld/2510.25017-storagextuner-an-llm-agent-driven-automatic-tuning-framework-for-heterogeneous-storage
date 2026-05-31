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
