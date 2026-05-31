# Experiment Overview

## standardized_metrics

This experiment evaluates the overall quality of a storage-system tuner using normalized performance gain, efficiency of the tuning process, and robustness against invalid configuration attempts.

## ablation_mixgraph

This experiment tests whether the tuning result improves as more relevant information and safeguards are included in the tuning process. It is designed to separate useful tuning context from generic trial-and-error.

## sqlite_core_claim

This experiment is the portable, scaled reproduction of the core storage-tuning claim on a local embedded storage engine. It checks whether an automatic tuner can improve a real storage workload over default and one-shot settings while maintaining a low invalid-configuration rate.

## sqlite_readrandom_claim

This experiment repeats the portable storage-tuning check on a read-heavy workload. It tests whether improvements hold outside the mixed workload used for the minimum reproduction while keeping the same robustness and efficiency measurements.
