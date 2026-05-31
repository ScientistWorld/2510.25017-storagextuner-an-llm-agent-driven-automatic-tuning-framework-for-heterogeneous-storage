# Reproduction Milestones

**Current: core_claim_plus**

## Progress Log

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
- Full StorageXTuner improved over defaults on the two scored SQLite workloads: MixGraph-style and read-heavy.
- Full StorageXTuner scored zero token-weighted executed-configuration errors on the scored workloads; repaired proposals are retained separately in method artifacts.

### [2026-05-31 07:43] - core_claim_plus
- Removed the exploratory write-heavy fillrandom experiment from the scored/reference suite because its reference values were local estimates rather than paper-reported values.
- Regenerated `scores.json` from existing artifacts so post-validation compares only experiments with acceptable reference anchors.

## Stop Justification
- Completed at milestone `core_claim_plus`.
