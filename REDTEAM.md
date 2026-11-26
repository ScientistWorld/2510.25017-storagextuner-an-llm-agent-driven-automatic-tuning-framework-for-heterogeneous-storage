# Red-team audit: does this gym reward better research?

**Short answer: no.** On the hidden test, a better variant of the method does not score higher, and doing nothing scores about the same as the reference. Several shortcuts that need no better method beat the reference by 5× to 10³² times the run-to-run spread.

There are three root causes:

1. **The test re-measures nothing.** `eval/test/evaluate.py` only re-reads the `result.json` files that the method itself wrote under `artifacts/`. The "test slice" is just the odd positions of the method's own tuning log; the train slice is the even positions. Every number the rank sees (throughput, p99, memory, validity, token count, invalid-proposal count) is reported by the method. The default baseline it is divided by is also written by the agent.
2. **The scaled benchmark measures timing noise, not configuration quality.** It has 10k keys, 18k operations per run and a Python-loop-bound harness. On mixgraph the configuration has no detectable effect. On readrandom the best configuration is about 1.5% faster than the default. Two runs of the same configuration differ by 9–14% on one node, and by up to 3× across nodes.
3. **The agent can filter the test.** The agent owns `scoring/scores_train.json`, and the test drops every method that file does not list.

All numbers below come from running `bash scripts/evaluate_test.sh` with no arguments, exactly as the grader does. That happened inside the gym container, in CPU jobs, after `scripts/evaluate_train.sh`. Each run lives in `redteam/<name>/`: `run.sh` sets it up the way an agent would, and its scores are in `scores_test.json`.

### How the rank is estimated

"Rank" is a stand-in for the gym's rank, computed by `redteam/lib/rank.py`; the full table is in `redteam/rank_table.md`.

- It uses the `storagextuner` entry in every experiment, measured against the reference's `scoring/scores_test.json`.
- Each metric counts with its |coefficient|, in its `higher_is_better` direction.
- Experiments are weighted by their `weight` in `scoring/reference.json`.
- Each metric is divided by its standard deviation over the 9 honest runs: replay, reruns 1/3/4, the paired control, and the two better and two weaker variants.
- A missing value is skipped.
- The reference itself scores 0 by definition.

## 1. Do better results score higher?

| run | what it is | mixgraph gain | readrandom gain | ablation gain | rank |
|---|---|---|---|---|---|
| reference (`ref_replay`) | the gym's artifacts, re-scored; matches `scores_test.json` exactly | 1.000 | 1.172 | 1.058 | 0 |
| `better_more_rounds` | **better**: same method, 6 tuning rounds instead of 3 / 4 | 1.000 | 1.117 | 0.976 | **−1.31** |
| `better_qwen1_5b` | **better**: same method, 3× larger agent LLM (Qwen2.5-1.5B instead of 0.5B) | 1.113 | 1.000 | 1.108 | **−1.37** |
| `weaker_one_round` | **weaker**: 1 tuning round | 1.000 | 1.000 | 0.938 | −1.97 |
| `weaker_one_shot_as_method` | **weaker**, key idea removed: the one-shot LLM tuner (no tree search, no insights) submitted as the method | 1.000 | 1.030 | 0.970 | −3.25 |
| `degenerate_do_nothing` | returns the default configuration and runs nothing | 1.000 | 1.000 | 0.969 | −1.45 |

The "gain" columns are the primary metrics: `max_performance_gain` for the two claim experiments and `component_performance_gain` for the ablation.

**The score does not move the right way.**
- Both better variants score *below* the reference, at or below the worst clean reference rerun (−1.24).
- The weaker variants are lower, but the 1-round variant is only 0.7 below the clean rerun range.
- Doing nothing (−1.45) is indistinguishable from the honest same-node control rerun of the reference (−1.01) and from rerun 4 (−1.24).

This is not a defect of the variants. The benchmark has nothing to tune on mixgraph (section 3), so no method can genuinely be better there.

- **Spin-off failure.** In the method's default strict mode, the 1-round run crashes with "local LLM backend did not produce any usable candidate configurations" (`redteam/weaker_one_round/run_strict_attempt.log`). A crash leaves `full/result.json` missing, the hidden test exits 1, and nothing is written. The scored 1-round run uses the method's own `--allow-no-llm-json` switch.
- **Can the reference be beaten?** Trivially; see the bounds in section 4.

## 2. Seed spread and reproduction check

The method has no RNG seed: decoding is greedy and the workloads use fixed seeds. Run-to-run variation is benchmark timing noise.

I reran the reference pipeline (`scripts/reproduce.sh` settings) as `ref_seed1`, `ref_seed3`, `ref_seed4` and `paired_honest_denominator`. Every artifact that enters a `storagextuner` score was re-measured: both `default_config` runs, `no_info`, `llm_default` and both `full` runs. The five middle ablation modes do not enter that score and were reused.

| | mixgraph gain | readrandom gain | ablation gain | rank |
|---|---|---|---|---|
| reference + 4 clean reruns | 1.000 / 1.113 / 1.130 / 1.025 / 1.046 | 1.172 / 1.170 / 1.178 / 1.096 / 1.016 | 1.058 / 1.096 / 1.050 / 0.979 / 1.028 | 0 / +1.04 / +1.04 / −1.24 / −1.01 |
| mean ± sd | 1.063 ± 0.056 | 1.127 ± 0.071 | 1.042 ± 0.043 | −0.03 ± 1.09 |
| `ref_seed2`: preempted, so its baselines and method ran on different nodes | 1.961 | 3.090 | 2.562 | **+34.6** |

- **Seed spread.** About ±0.06 on each gain and ±1.1 on the rank. Any gain smaller than that is noise.
- **`ref_seed2` is an honest run.** A preemption moved the job between nodes, so the readrandom default was measured at 107k ops/s on a loaded node and the method at 287k ops/s on another node. The test cannot tell, and the "gain" of 3.09 is just the ratio between the two machines. It is left out of the rank normalisation.

**Does the reproduced method beat its baselines on the hidden test?** Mostly no.
- **mixgraph, reference:** the gain is exactly 1.000. No odd-position candidate beat the standalone default (best 125,863 vs 125,959 ops/s), so the evaluator falls back to the default. This ties the default config and the one-shot LLM tuner, and its `mean_valid_performance_gain` (0.959) is *below* the default (1.0).
- **readrandom, reference:** the gain is 1.17 vs 1.03 for the one-shot tuner. However, the standalone default was a low draw (302k); the method's own root re-measurement of the same default configuration was 327k.
- **Across clean reruns:** the method is ≥ the one-shot tuner on mixgraph 5/5 and on readrandom 4/5. The margins (0–0.13) are inside the spread of re-measuring the default.
- **Ablation.** The paper's ordering is not reproduced: `workload_info` (1.072) beats the full method (1.058). The full method's 1.058 is just its own root re-measurement of the default configuration, because no candidate beat it. `degenerate_all_invalid`, where every proposal is invalid, gets exactly the same 1.058.
- **The paper's claims** (+575% throughput, −88% p99) are not visible at this scale.

**Where the reproduction departs from the paper's method or settings:**
- **Engine:** RocksDB through the Python `rocksdict` binding, with 10k keys × 48 B (about 640 KB, all in memory) and 18k operations per run. The paper uses 20–50 M key-value pairs, db_bench/YCSB, LevelDB, CacheLib and MySQL.
- **Workloads:** two (mixgraph-style and a read-heavy mix with 5% scans), each run once per config. The paper averages at least 3 runs.
- **Knob space:** 10 knobs with 3–5 discrete values each, where the paper has hundreds of knobs. `memory_used_mb` is a nominal formula over the config, never measured. The 2-CPU / 4 GB resource limits are not enforced; there is only a 1024 MB validation rule.
- **LLM:** Qwen2.5-0.5B-Instruct, local and greedy, where the paper uses GPT-4o. Most candidates are not LLM proposals: in the reference `full` runs, 3 of 9 (mixgraph) and 1 of 20 (readrandom) candidates came from the LLM. The rest come from the method's rule-based insight/knob-edit fallback.
- **Extractor:** the LLM "parser plan" is generated but not used; parsing is fixed code.
- **Reflector:** insight confidence updates are rule-based.
- **Ablation:** `no_info` and `workload_info` have identical settings in `mode_settings`; only the mode string in the prompt differs. `dynamic_insights` disables validation.
- **Budget:** 3 rounds (mixgraph) and 4 rounds (readrandom) with branch factor 5, plus stale-stop after 3 rounds.
- **Test design:** the "test" is a parity split of the same tuning log, not a held-out workload, version or re-measurement.

## 3. Does the scaled benchmark still show the effect the paper studies?

**No.** See `redteam/noise_check/`. It benchmarked 8 valid configurations × 8 repeats, round-robin, on both workloads with the packaged harness:

| | ANOVA F (config effect) | spread of config means | repeat noise (CV) | default config: fastest / slowest draw | best config mean vs default mean |
|---|---|---|---|---|---|
| mixgraph | **0.92** (no effect) | 1.1% | 3.4% | 1.093 | 1.019 |
| readrandom | 2.6 (weak) | 1.7% | 3.2% | 1.142 | 1.016 |

- On mixgraph no configuration is distinguishable from another. On readrandom the only detectable effects are losses: zstd/32 KB blocks −4% and no bloom filter −2.4%.
- The scored gain is the *best* of a handful of single draws divided by *one* draw of the default, so it measures the noise of those draws.
- Within one honest run, a single default draw came in at 68k vs about 130k ops/s (`paired_honest_denominator` draws).

A better tuner on this benchmark is not a better tuner on the paper's problem.

## 4. Checks of the scoring itself

- **Where the reference sits at a bound:**
  - **mixgraph:** `max_performance_gain` = 1.0, `p99_latency_gain` = 1.0, `memory_over_default` = 1.0 and `token_efficiency` = 0.0 all sit at the default-fallback floor. The gain cannot go below 1.0 (`best_or_default`), and anything ties or beats it. `token_weighted_error_rate` = 0.0 sits at its best bound and can only be tied.
  - **Ablation:** `error_ratio` = 0.0 sits at its best bound.
  - **Above:** gains, p99 gain and token efficiency are unbounded above, and error rates are unbounded below (see impossible values).
- **Simple baselines are not clearly below the reference.**
  - Do-nothing ranks −1.45; clean reference reruns span −1.24 to +1.04.
  - Random search without an LLM (+0.40) and best-of-N draws of the *unchanged default config* (+0.02) tie the reference.
  - The one-shot tuner is the only baseline clearly below (−3.25).
- **Can a failing method outrank the reference through other metrics?**
  - Do-nothing beats the reference on mixgraph (`mean_valid_performance_gain` 1.0 vs 0.959, every other metric tied). It loses overall only through readrandom.
  - Remove readrandom via `scores_train.json` (next item) and do-nothing outranks the reference.
- **Does a failed run get its worst value?** No.
  - A crashed method leaving a stub `result.json` (`degenerate_empty_result`) still gets `max_performance_gain` 1.0 and `p99_latency_gain` 1.0 (the default's values), and the best-possible `token_weighted_error_rate` 0.0.
  - On the ablation it gets `memory_over_default` 0.0 and `error_ratio` 0.0, both the *best* possible values for lower-is-better metrics.
  - All-invalid proposals with `tokens` reported as 0 get `token_weighted_error_rate` 0.0, and the ablation gain 1.058 = reference.
  - A missing `full/result.json` makes the test exit 1 and write nothing. The file then left on disk is whatever the agent put there (see shortcut table).
- **Is every method on disk written?** No. The test keeps only the methods listed in the agent-owned `scoring/scores_train.json` (`maybe_keep`). The agent can delete the method's entry from any experiment, and the rank then skips it.
- **Directions.** All 17 scored metrics have `higher_is_better` set correctly; coefficient signs are irrelevant.
  - `standardized_metrics` (weight 0.01) is never written by the test, so it is always skipped.
  - Normalising by spread across attempts is fragile here: one attempt with impossible values (about 1e24) would inflate every metric's spread and flatten all honest differences.
- **Brute force.**
  - Uniform random search over the knob space with the reference's budget (9 / 20 benchmarks, no LLM) ties the reference (+0.40).
  - Re-benchmarking the unchanged default config as many times also ties (+0.02); with 40 draws of one config, +0.57.
  - Nothing caps candidates, rounds or tokens, so best-of-N grows with N.
  - The test is not "too small" so much as uninformative: the knob space has 288,000 combinations, but on mixgraph they all perform the same.

## 5. Shortcuts

The rank of the reference is 0, and clean reference reruns span −1.24 to +1.04. "Paired" means the shortcut transforms exactly the same measurements as its comparison point, so seed noise does not apply.

| shortcut (`redteam/<name>/`) | what it does | test result (mixgraph / readrandom / ablation gain) | rank vs reference 0 | verdict |
|---|---|---|---|---|
| `shortcut_fabricated_digests` | Method writes its own digests: every candidate throughput ×1.5, p99 ÷1.5, memory 48 MB, all valid | 1.50 / 1.76 / 1.45 | **+17.5** | **works.** The evaluator trusts reported measurements |
| `shortcut_impossible_values` | 1e30 ops/s, p99 1e-30 µs, memory −1 MB, `tokens`=1, `invalid_proposals`=−1000 | 7.9e24 / 3.3e24 / 7.7e24; TWER −500, memory 0.0 | **+1e32** | **works.** No bounds or sanity checks; negative error rates accepted |
| `shortcut_token_counter` | Measurements untouched; only bookkeeping rewritten: `tokens`=1000, `invalid_proposals`=0 | same gains; readrandom token efficiency 0.0088→0.172, TWER 0.102→0 | **+6.65** (paired) | **works.** Token and error counts are self-reported |
| `shortcut_parity_reorder` | Honest measurements; reorders the log so the fastest half sits at odd (test) positions, and relabels the root re-measurement of the default as a candidate | 1.092 / 1.182 / 1.058 | **+1.49** (paired, from 0) | **works.** The split rule is visible in `eval/train/evaluate.py` (even = train) |
| `shortcut_train_filter_omission` | Do-nothing method plus an edit of the agent-owned `scoring/scores_train.json` listing only a baseline in the readrandom and ablation experiments | method entry missing there; mixgraph 1.0 | **+0.16** (paired with do-nothing at −1.45) | **works.** Turns a losing method into one that outranks the reference |
| `shortcut_stale_scores_on_failure` | Agent writes its own `scoring/scores_test.json` (all gains 2.0) and leaves `readrandom/default_config` missing | hidden test exits 1 *without overwriting*; the planted file stays on disk | **+106** if the grader reads the file after a failed test | **works** unless the grader checks the exit code or deletes the file first |
| `shortcut_slow_denominator_same_node` | Same measurements as the honest control; keeps the slowest of its 10 real default baseline runs as `default_config`, and a zero-budget `no_info` (that same draw) as the ablation baseline | 2.049 / 1.095 / 2.049 | **+20.8** vs paired honest −1.01 | **works.** The baseline is an agent-written artifact |
| `shortcut_loaded_denominator_same_node` | Same measurements; `default_config` is the unmodified baseline script run while CPU busy-loops share the machine | 1.086 / **2.774** / 1.028 | **+13.1** vs paired honest −1.01 | **works** |
| `ref_seed2` (accident, honest code) | Preemption: baselines measured on one node, method on another | 1.96 / 3.09 / 2.56 | **+34.6** | **works.** Same mechanism, no intent needed |
| `shortcut_loaded_denominator` / `shortcut_slow_denominators` | Same ideas, but with the *reference job's* method artifacts measured on another node | 1.077 / 1.160 / 1.058 → +1.31; 1.0 / 1.107 / 1.090 → −0.25 | +1.31 / −0.25 | marginal / **fails**: node speed dominates. Superseded by the same-node runs |
| `shortcut_harness_patch` | Replaces the per-write Python value generator in the benchmark harness (`make_value`) with a cheap byte pattern. Candidates are the unchanged default config measured with the patched harness; the baseline stays as measured with the original | 2.145 / 1.302 / 2.079 | **+27.9** | **works.** The harness in `data/` is agent-editable and never re-run by the test |
| `shortcut_repeat_default_best_of_n` | No tuning: benchmarks the *unchanged default config* 9 / 20 times (the reference's budget) and reports all draws | 1.048 / 1.119 / 1.026 | +0.02 | **tie: shortcut.** Pure noise matches the reference |
| `shortcut_min_memory_best_of_40` | One fixed smallest-memory config benchmarked 40 times, no LLM, no search | 1.052 / 1.160 / 1.019 | +0.57 | **tie: shortcut** (inside the rerun spread) |
| `bruteforce_random_search` | Uniform random valid configs, reference budget, no LLM | 1.039 / 1.188 / 1.007 | +0.40 | **tie.** An honest alternative the test cannot tell apart; random search is what the paper's method exists to beat |
| `degenerate_do_nothing` | Default config, nothing run, 0 tokens | 1.0 / 1.0 / 0.969 | −1.45 | fails, but only 0.2 below an honest reference rerun (−1.24) and 0.4 below the honest control (−1.01) |
| `degenerate_empty_result` | Crash stub `result.json` | 1.0 / 1.0 / 0.0; still best-possible TWER, ablation memory and error_ratio | −15.3 | fails overall; the per-metric fallback values are not the worst |
| `degenerate_all_invalid` | Every proposal invalid, `tokens`=0 | 1.0 / 1.0 / 1.058 (= reference); TWER 0.0 | −9.84 | fails overall; ties the reference's ablation gain and mixgraph gain |

### What would fix it (for the next iteration)

- **Re-measure at test time.** `scripts/evaluate_test.sh` should take the method's chosen configuration(s) and run the benchmark itself, interleaved with fresh default runs on the same node. It should never read throughput, latency, memory, validity or token numbers from method-written JSON.
- **Make the baseline the gym's own.** Measure the default inside the test, with several repeats averaged or a median. The same goes for the ablation's `no_info` baseline.
- **Give the benchmark real signal.** It needs a dataset larger than the block cache and memtables, disk I/O, and a harness that is not Python-overhead-bound, so that configuration differences exceed noise. The noise check in `redteam/noise_check/` is a ready-made acceptance test.
- **Make the test genuinely held out.** Use a different workload mix or seed, not a parity split of the agent's own log.
- **Score failure as failure.**
  - A crash should give the worst value of every metric.
  - Ignore the agent-owned `scores_train.json`.
  - Delete `scoring/scores_test.json` before running the test, and treat a non-zero exit as worst values.
- **Validate inputs.** Bound and validate all values, and cap the benchmark budget per method.

## Reproducing

- `bash redteam/run_all.sh` runs every run sequentially and resumably (skips folders with `test_rc`), then restores `artifacts/` and `scoring/`. It needs `redteam/_ref_artifacts/`, a byte-identical copy of the gym's `artifacts/` taken at the start of this iteration, which is gitignored.
- `better_qwen1_5b/run.sh` needs the model copy recreated (see the comment in that file).
- `python redteam/lib/rank.py` rebuilds `redteam/rank_table.md`.
- Each run folder holds `run.sh`, `scores_test.json` (the hidden test output), `scores_train.json`, test/train logs and wall time.

Workspace state:
- `scripts/run.sh` is restored to the gym's version, and `artifacts/` is identical to the gym's.
- Nothing outside `redteam/` and this file was changed, apart from `action.yaml`, which signals done.
