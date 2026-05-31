# Experiment Overview

## rocksdb_mixgraph_claim

This experiment is the portable, scaled reproduction of the core storage-tuning claim on RocksDB. It checks whether an automatic tuner can improve a MixGraph-style key-value workload over default and one-shot settings while maintaining a low invalid-configuration rate.

All methods are normalized against the standalone `default_config` artifact for this workload. The score also tracks mean valid throughput, p99 latency, memory use, token efficiency, and invalid configuration behavior so improvements cannot come only from selecting a single fast but unstable candidate.

## rocksdb_readrandom_claim

This experiment repeats the RocksDB storage-tuning check on a read-heavy workload. It tests whether improvements hold outside the mixed workload used for the minimum reproduction while keeping the same robustness and efficiency measurements.

All methods are normalized against the standalone `default_config` artifact for this workload. The score also tracks mean valid throughput, p99 latency, memory use, token efficiency, and invalid configuration behavior so improvements have to remain robust under the same constraints.

## ablation_mixgraph

This experiment compares progressively stronger automatic tuning variants on the same MixGraph-style RocksDB workload. It checks whether richer context, iterative search, reusable feedback, and validation improve the best measured throughput while keeping invalid configuration behavior controlled.

This experiment reports absolute best throughput, throughput normalized to the no-guidance ablation, mean valid throughput, p99 latency, memory use, and an invalid/error ratio derived from each method artifact.
