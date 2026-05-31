# Experiment Overview

## standardized_metrics

This experiment summarizes the reproduced RocksDB tuning workloads in the paper's standardized metric format. It is an aggregate view over existing artifacts, intended to compare iterative tuning against one-shot tuning on benefit and robustness metrics without rerunning any method.

## rocksdb_mixgraph_claim

This experiment is the portable, scaled reproduction of the core storage-tuning claim on RocksDB. It checks whether an automatic tuner can improve a MixGraph-style key-value workload over default and one-shot settings while maintaining a low invalid-configuration rate.

All methods are normalized against the standalone `default_config` artifact for this workload.

## rocksdb_readrandom_claim

This experiment repeats the RocksDB storage-tuning check on a read-heavy workload. It tests whether improvements hold outside the mixed workload used for the minimum reproduction while keeping the same robustness and efficiency measurements.

All methods are normalized against the standalone `default_config` artifact for this workload.

## ablation_mixgraph

This experiment compares progressively stronger automatic tuning variants on the same MixGraph-style RocksDB workload. It checks whether richer context, iterative search, reusable feedback, and validation improve the best measured throughput while keeping invalid configuration behavior controlled.

This experiment reports absolute best throughput and an invalid/error ratio derived from each method artifact.
