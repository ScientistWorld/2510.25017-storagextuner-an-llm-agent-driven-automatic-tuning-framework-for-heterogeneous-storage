# Experiment Overview

## sqlite_core_claim

This experiment is the portable, scaled reproduction of the core storage-tuning claim on a local embedded storage engine. It checks whether an automatic tuner can improve a real storage workload over default and one-shot settings while maintaining a low invalid-configuration rate.

## sqlite_readrandom_claim

This experiment repeats the portable storage-tuning check on a read-heavy workload. It tests whether improvements hold outside the mixed workload used for the minimum reproduction while keeping the same robustness and efficiency measurements.

## sqlite_fillrandom_claim

This experiment repeats the portable storage-tuning check on a write-heavy workload. It tests whether improvements hold when most operations create or update records while preserving the same robustness and efficiency measurements.
