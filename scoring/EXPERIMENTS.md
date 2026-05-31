# Experiment Overview

## rocksdb_mixgraph_claim

This experiment is the portable, scaled reproduction of the core storage-tuning claim on RocksDB. It checks whether an automatic tuner can improve a MixGraph-style key-value workload over default and one-shot settings while maintaining a low invalid-configuration rate.

All methods are normalized against the standalone `default_config` artifact for this workload.

## rocksdb_readrandom_claim

This experiment repeats the RocksDB storage-tuning check on a read-heavy workload. It tests whether improvements hold outside the mixed workload used for the minimum reproduction while keeping the same robustness and efficiency measurements.

All methods are normalized against the standalone `default_config` artifact for this workload.
