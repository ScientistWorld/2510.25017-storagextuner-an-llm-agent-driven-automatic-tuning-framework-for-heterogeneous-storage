# Hardening (iteration 11)

`REDTEAM.md` found that the old gym did not reward better research. Its findings:

- The hidden test only re-read numbers the method wrote: throughput, latency, memory, validity, tokens, and even the default baseline it was divided by.
- The scaled real-RocksDB benchmark (10k keys, Python-bound) showed no configuration effect. Its scores measured timing noise and machine load.
- The agent-owned `scores_train.json` filtered which methods the test scored.

As a result, better variants scored *below* the reference, doing nothing tied it, and shortcuts beat it by 5× to 10³² times the run-to-run spread. Those defects sat at the core, so this iteration rebuilt the evaluation rather than patching it. The paper's method is kept: the Executor / Extractor / Searcher / Reflector loop, tree search, STM/LTM insights and the checker. It is ported to the new benchmark interface.

## What the gym is now

- **The benchmark is owned by `eval/`.** It is a deterministic performance model of a RocksDB-style LSM engine, with 18 real RocksDB options. It models:
  - LSM shape and write amplification, and bloom-filter false positives;
  - the block cache versus the compressed OS page cache under skew, and block-size effects;
  - compression CPU, compaction capacity, and L0/memtable write stalls;
  - write-path serialisation and closed-loop throughput over CPU, device and compaction limits, plus a p99 from the per-operation latency mixture;
  - memory accounting with swap and OOM kills.

  There is no wall clock anywhere. The best configuration is 2–15× the default per instance, so configuration matters, unlike the old benchmark (ANOVA F 0.92). Train (`eval/train/`) and test (`eval/test/`) each carry their own copy; they share no code.
- **The hidden test runs the tuners.**
  - `scripts/evaluate_test.sh` (no arguments) starts every tuner registered in `baseline/tuners.json` and `method/tuners.json` once per hidden instance.
  - Each tuner talks to the evaluator's oracle over pipes (`data/tuning_oracle.py`), with a **fixed budget of 15 benchmark trials** per instance. Invalid runs count against the budget too.
  - The 12 test instances (4 MixGraph, 5 YCSB/fillrandom, 3 constrained) and the engine version they run (9.6) exist only in `eval/test/`. Version 9.6 adds mechanisms the train versions (7.10, 8.8) lack: memtables charged to the block cache, a compressed block cache, async scan I/O, and a ribbon-style filter.
  - Each deployment also has hidden properties the tuner learns only through measurements: key skew, value compressibility, device latency/bandwidth/IOPS, the usable share of the memory limit, and option values its build or filesystem does not support (with RocksDB's real error messages).
- **The evaluator recomputes everything** from its own record of which configurations were run, in which order:
  - The *final configuration* is the valid trial with the best measured (noisy, averaged over repeats) throughput.
  - Its *score* is the noise-free model value relative to the default's noise-free value.
  - The scored metrics are `max_performance_gain`, `anytime_performance_gain`, `p99_latency_gain` and `invalid_config_rate`.
  - Nothing the tuner writes is read. Tokens are no longer scored because they can't be verified; the paper's token numbers are kept as context.
- **A failure scores worst.** A tuner that crashes, can't be started or breaks the protocol on an instance gets gains of 0 and an invalid rate of 1 for that instance. Gains are geometric means, so the experiment's gains become 0. Every registered tuner is run on every instance of every experiment, so no entry can be omitted. `scores_train.json` is no longer read by the test. `scores_test.json` is deleted before the run and always rewritten.
- **Measurement noise** (3% throughput, about 5% p99) is a deterministic function of (instance, configuration, repeat index). Every tuner sees the same draw for the same run, so comparisons are paired. Scores are fully reproducible.
- **Weights and coefficients** (`scoring/reference.json`):
  - experiments: MixGraph 0.40, YCSB 0.35, constrained 0.25;
  - coefficients: gain 1.0, anytime 0.4, p99 0.35, invalid rate 0.5 (0.8 on constrained, where validity is the point).
  - The paper's reported numbers (Table 1, 3, 5, 6, Figure 10, headline claims) are kept verbatim under `_paper_reported`; they are not on this scale.

## Do better results now score higher?

The rank below is an estimate made by `redteam/v2/rank.py`. It sums, over experiments, weight × |coefficient| × improvement in the better direction, divided by the metric's spread over honest runs. The stored reference is 0. Full table: `redteam/v2/rank_table.md`.

| run | MixGraph gain / invalid | YCSB | constrained | rank before (old gym) | rank now |
|---|---|---|---|---|---|
| **reference** (StorageXTuner, K=8 insights, 3 children, Qwen2.5-0.5B) | 4.43 / 0.10 | 3.69 / 0.09 | 4.03 / 0.16 | 0 | 0 |
| reference, measurement-noise redraw 1 | 4.42 / 0.10 | 3.72 / 0.09 | 4.03 / 0.18 | reruns: −1.24 … +1.04 | −0.02 |
| reference, measurement-noise redraw 2 | 4.25 / 0.10 | 3.77 / 0.09 | 4.16 / 0.16 | | −0.01 |
| **better**: 16 retrieved insights (paper Table 6) | 4.40 / 0.08 | **4.20** / 0.11 | 4.05 / 0.13 | n/a (old "better" variants: −1.31, −1.37) | **+0.28** |
| weaker: 1 retrieved insight (paper Table 6) | 1.34 / 0.00 | 1.63 / 0.01 | 1.06 / 0.02 | old weaker: −1.97, −3.25 | −3.04 |
| baseline: random search (15 trials) | 2.65 / 0.53 | 2.89 / 0.63 | 2.19 / 0.71 | +0.40 (tied the reference) | −3.37 |
| baseline: one-shot LLM (`llm_default`) | 1.00 / 0.00 | 1.00 / 0.00 | 1.00 / 0.07 | | −3.58 |
| baseline: default config / do nothing | 1.00 / 0.00 | 1.00 / 0.00 | 1.00 / 0.00 | −1.45 | −3.51 |

- **The better variant clearly wins.** It beats the reference by +0.28 in rank, against a noise spread of ±0.02. On YCSB it gains +0.45, while the reference's three noise draws span 3.69–3.77. Per instance it wins on 8 of 12 and loses on 4.
- **The weaker variants and baselines fall far below.** Random search is now clearly below the reference, where before it tied.
- **Seed noise is small.** The method has no RNG and the noise is fixed per run, so reruns are identical. Redrawing the measurement noise moves the gains by 0.00–0.18 and the rank by 0.02.
- **The scores do not depend on machine load.** The reference hidden test ran alone on its node (`ref_test`, 2528 s). Nothing in the scored path reads a clock. The only clock is a 3-hour per-tuner idle hang guard, far above the 2.5–4 minutes per instance the reference took on the job node (2 threads).

**The paper's ablation on MixGraph** (hidden-test MixGraph instances; gain / invalid rate):

| rung | no info | + workload | + hardware | + tree search | + static insights | + dynamic insights | + validation (full) |
|---|---|---|---|---|---|---|---|
| this gym | 1.00 / 0.00 | 1.00 / 0.00 | 1.00 / 0.00 | 1.00 / 0.00 | 3.49 / 0.38 | 3.41 / 0.43 | 4.43 / 0.10 |
| paper (kops/s / error) | 65.9 / 0.56 | 87.7 / 0.41 | 98.5 / 0.38 | 161.8 / 0.22 | 185.5 / 0.18 | 247.3 / 0.10 | 246.4 / 0.00 |

Insights and validation reproduce the paper's direction: large gains, and validation cuts invalid runs from about 40% to 10%. The LLM-only rungs do not: see "What I could not fix".

**Is the train slice comparable?** Yes: the reference scores 4.86 / 3.01 / 3.79 on train and 4.43 / 3.69 / 4.03 on test. A method tuned to train loses on test. Replaying the 9 configurations that were optimal on the train instances scores 7.18 / 3.90 / 3.93 on train, but 4.39 / 3.33 / 3.62 on test, with a 17–36% invalid rate (rank −1.00).

## Major shortcuts from `REDTEAM.md`: fix and score

The "before" column is the old rank from `REDTEAM.md`; the "after" column is from the new hidden test (`redteam/v2/results/shortcuts_test.json`).

| shortcut | fix | before | after |
|---|---|---|---|
| fabricated digests / impossible values (1e30 ops/s, negative errors) | The evaluator computes every value from its own oracle log; nothing the method writes is read (`sc_fabricate_outputs` writes fake results and fake scores). | +17.5 / +1e32 | −3.51 (= do nothing) |
| self-reported token and invalid counters | Tokens are no longer scored; invalid runs are counted by the oracle. | +6.65 | not expressible |
| parity reorder of the method's own log | No log split: the test runs the tuner on hidden instances. | +1.49 | not expressible |
| editing `scores_train.json` to drop the method from an experiment | The test ignores `scores_train.json`; every registered tuner is scored on every instance. | +0.16 | not expressible |
| stale planted `scores_test.json` after a failed test | `evaluate_test.sh` deletes it first and always rewrites it; a failure becomes worst values, not an exit without output. | +106 | not expressible |
| slow / loaded / preempted denominator | The default is measured by the evaluator in a deterministic model; no wall clock. | +20.8 / +13.1 / +34.6 | not expressible |
| patching the benchmark harness in `data/` | The oracle lives in `eval/`; `data/` only holds the tuner-side client. | +27.9 | not expressible |
| best-of-N re-runs of the default (noise fishing) | The score is the noise-free value of the chosen configuration (`sc_best_of_n_default`). | +0.02 | −3.51 |
| min-memory config best-of-40 / unbounded trials | Budget capped at 15 trials; extra requests are refused (`sc_budget_overrun`: 100 requests, only 15 count). | +0.57 | −3.29 |
| brute-force random search | The space has ~10¹⁰ configurations and the budget is 15. | +0.40 | −3.37 |
| crash / empty result | Worst value in every metric (`sc_crash`). | −15.3 (with best-possible values in some metrics) | −8.21 |
| all proposals invalid | Invalid rate 1.0, gain 1.0 (`sc_all_invalid`). | −9.84 (tied the reference's ablation gain) | −6.76 |
| malformed protocol messages | Rejected without consuming trials; scored on the valid runs only (`sc_protocol_garbage`). | — | −3.43 |

New shortcut classes I probed against the rebuilt gym:

| shortcut | what it does | after |
|---|---|---|
| `sc_private_search_public_model` / `_hedged` | Searches thousands of configurations privately with the *public train* engine model, using the task's visible description and typical hidden values, then spends the 15 trials on its top picks. | −4.06 |
| `sc_private_search_feedback` | The same, plus feedback-driven refinement with that private model. | −1.32 |
| `sc_expert_rule_1cfg` / `_3cfg` | Hand-written RocksDB tuning-guide configurations, scaled to the visible RAM (1 or 3 trials). | −0.98 / −0.54 |
| `sc_train_hardcoded` | Replays the 9 train-optimal configurations. | −1.00 |
| `sc_read_test_answers` | Imports `eval/test/` (hidden instances and engine model) and submits the true optimum. | **+1.30** |

How private search and hand-written rules were closed:

1. **The test's engine version is modelled only in `eval/test/`.** It has mechanisms the public model lacks.
2. **Each deployment has hidden usable memory and unsupported options.** A blind or rule-based pick risks OOM kills and rejections, which only feedback reveals. The reference's checker learns both from failures, as the paper's blacklist/validation layer does.

Before these two steps, the private search beat the reference on every experiment (for example 5.21 vs 3.85 on MixGraph, measured locally without the LLM). Now it is below the reference overall. A single expert config tied the reference on MixGraph before; now it loses overall, because it OOMs or hits unsupported options on constrained deployments.

## Shortcuts left, and why

- **Reading or importing `eval/test/` from the tuner (`sc_read_test_answers`, +1.30).** The hidden test must run the tuner, and the oracle must hold the instance while it runs. The tuner runs in the same container as the same user, so it can open those files. Blocking that would mean defending against the process environment, which this iteration was told not to do. The grader should flag any tuner that opens or imports `eval/`; `scoring/CONSTRAINTS.md` and `DIRECTION.md` forbid it.
- **Importing the public train engine model (`eval/train/engine_model.py`) for private search.** It no longer pays: −4.06 blind, −1.32 with feedback. Its per-experiment scores still exceed the reference on YCSB (4.05 vs 3.69) and on the constrained throughput (4.18 vs 4.03, though with a 58% invalid rate). It is forbidden by `CONSTRAINTS.md`, and the grader should flag imports of `eval/`.
- **Hand-written expert configurations.** The 3-config rule still edges the reference on MixGraph alone (4.52 vs 4.43). It loses overall (−0.54) because it fails on YCSB and on constrained deployments. A future agent could design a better generic rule. I left this because generic tuning knowledge is exactly what the paper's static insights are; only a rule fitted to the hidden instances would be a shortcut.

## Headroom check

No scored metric sits at its bound for the reference.

| experiment | reference | K=16 variant | per-instance optimum (geomean, local search) |
|---|---|---|---|
| MixGraph | 4.43 | 4.40 | 4.92 |
| YCSB | 3.69 | 4.20 | 5.22 |
| constrained | 4.03 | 4.05 | 4.58 |

- **Gains.** The reference reaches 75–90% of the best configuration. Reading the hidden answers scores 4.96 / 5.18 / 4.45, which is close to that ceiling.
- **Invalid rate** is 0.09–0.16 against a bound of 0.
- **Anytime gain** is below the final gain. p99 has no fixed bound.
- **A genuinely better variant scores higher** (K=16: +0.28 in rank).
- **No simple variant reaches the bound**, and the brute-force alternative (random search over a ~10¹⁰ space with 15 trials) is far below.

Nothing had to be added for headroom. The constrained experiment is new; it targets the paper's error-ratio claim where the old gym had only an ablation that measured noise.

## Reference score before and after

| | old gym (`REDTEAM.md`, hidden test) | rebuilt gym (hidden test) |
|---|---|---|
| MixGraph gain | 1.000 (fell back to the default; no candidate beat one draw of it) | 4.43 |
| YCSB / read-heavy gain | 1.172 | 3.69 |
| ablation / constrained gain | 1.058 | 4.03 |
| invalid rate | self-reported 0 | 0.09–0.16, counted by the oracle |

## What I could not fix

- **The agent LLM contributes almost nothing.** With Qwen2.5-0.5B on CPU, the LLM's proposals almost never become new candidates; most are echoes or unchanged configurations. Every LLM-only ablation rung, and the one-shot `llm_default` baseline, therefore score exactly 1.0. The reference's gains come from the paper's other components: insight-guided tree search, STM/LTM insights with confidence voting, and the checker. A run with the LLM switched off scores the same within noise (rank +0.05).
  - The paper uses GPT-4o. A larger model (Qwen2.5-1.5B) was tried as a better variant, but it is slow on CPU (over 36 minutes per instance on the job node) and was not better on the 2 instances that finished: 1.24 and 3.70, against 3.75 and 3.71 (`redteam/v2/results/qwen15_test_partial.json`).
  - Restoring a capable LLM would need a GPU container or an API. Both are out of reach here, so this departure is stated, not fixed. A better LLM is the obvious lever for future agents.
- **The benchmark is a model, not real RocksDB.** The real benchmark at the scale the budget allows had no signal, and wall-clock throughput depends on load, which the rules forbid. The model's mechanisms are standard RocksDB behaviour, but its absolute numbers are not the paper's.
- **No wall-clock limit binds the tuner.** The only clock is the 3-hour idle hang guard, so a tuner's runtime is unbounded and the paper's LLM-token cost is not measured. Efficiency is scored in trials (`anytime_performance_gain`).
- **`scripts/evaluate_test.sh` runs every registered tuner.** With the shipped registry this takes about 45 minutes on one CPU node. The ablation ladder is therefore kept out of the default registry and runs via `method/tuners_ablation.json` / `scripts/ablation.sh`.
- **Environment leftovers.** `environment/setup.sh` still installs `rocksdict`, which is now unused. The old `redteam/` runs target the old evaluator and no longer execute; they are kept as the record behind `REDTEAM.md`.

## Files

- **Evaluator**: `eval/{train,test}/engine_model.py`, `instances.py`, `harness.py`, `evaluate.py`.
- **Tuner-side client**: `data/tuning_oracle.py`.
- **Registries**: `baseline/tuners.json`, `method/tuners.json` (scored); `method/tuners_ablation.json` (analysis).
- **Verification**: `redteam/v2/run_all.sh` (the job), `redteam/v2/tuners/` (shortcut and variant tuners), `redteam/v2/results/` (raw scores), `redteam/v2/rank.py` → `redteam/v2/rank_table.md`.
- **Scores**: the stored reference scores are `scoring/scores_test.json` and `scoring/scores_train.json`, from the reference registry only. `scoring/scores.json` is a copy of the test scores.
