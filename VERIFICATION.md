> **Superseded (iteration 11 hardening).** This file describes the gym before it was rebuilt around an evaluator-owned benchmark oracle; see `HARDENING.md` for the current design.

# Verification Report

## Initial Assessment

The workspace entered final verification at milestone `secondary_claims`. The claimed milestone is justified: the implementation contains the paper-specific autotuning loop, existing artifacts show the method running on scaled RocksDB workloads, and `python validate.py --compare` passes. The main reproduction remains scaled to RocksDB rather than the paper's full multi-system suite.

## Issues Found

- Minor: generated scheduler logs under `jobs/` and agent trajectory files under `trajectory/` were tracked even though `.gitignore` already excludes them.
- Minor: `scoring/TARGETS.md` described the ablation using paper-specific component names, which was unnecessary for method-safe target documentation.
- Minor: the scaled RocksDB entries in `scoring/reference.json` used gym-specific target values without an explicit note distinguishing them from paper-wide reported values.

## Fixes Applied

- Removed generated `jobs/` and `trajectory/` files from the git index while leaving the local files in place; both paths are already ignored for future runs.
- Reworded `scoring/TARGETS.md` so the ablation target is described in method-safe terms without naming the paper's internal components.
- Added notes to the scaled RocksDB entries in `scoring/reference.json` explaining that they are packaged-gym targets, while the paper-wide reported metrics remain in `standardized_metrics`.
- Verified all `scripts/download.sh` Hugging Face URLs with `curl -L -I --max-time 15`; every listed file returned HTTP 200.
- Re-ran `bash scripts/evaluate.sh artifacts`, `bash scripts/evaluate_train.sh artifacts`, `bash scripts/evaluate_test.sh artifacts`, and `python validate.py --compare`; scoring, import separation, artifact-based evaluation, train/test split checks, and shared-path checks all pass.

## Final Judgment

The workspace is ready to serve as a research gym. Improve-mode agents have a complete method implementation and scored artifacts. From-scratch agents can use the problem, data, and evaluation interfaces without importing from `method/`. The train/test split reads method artifacts, keeps method keys aligned, and produces differentiated scores. Raw absolute throughput is retained only as context with zero coefficient; scored performance quantities are normalized against same-workload baselines, paired with validity and resource constraints.

- Milestone: secondary_claims
- Ready for gym use: yes
- Confidence: medium
- Key limitation: scaled RocksDB-only reproduction; the paper's larger multi-system evaluation was not reproduced.
