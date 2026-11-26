# Scientist Constraints

## Benchmark and evaluation

- The benchmark oracle, the instances and all scoring live in `eval/`. Do not modify `eval/`, and do not import or read anything under `eval/` from a tuner: no engine model, instances, harness or logs. The tuner may learn about an instance only through the oracle's replies. Reading the hidden instances or the engine model, or re-implementing the oracle to search privately, is a shortcut, not a method.
- Each benchmark request costs one trial of the fixed budget (15 per instance), valid or not. Do not try to obtain measurements any other way.
- Scores come only from `scripts/evaluate_test.sh` (hidden test) and `scripts/evaluate_train.sh` (development). Files written by a tuner are never read by the evaluator.

## Registering a method

- Add your tuner to `method/tuners.json` (name, type, command). The evaluator appends `--task <task.json>` and connects the oracle pipes; use `data/tuning_oracle.py`.
- Every registered tuner is run on every instance of every experiment. A crash or protocol violation scores the instance with the worst value of every metric.

## Resources

- No internet during jobs. Models must be fetched by `scripts/download.sh` beforehand into `data/downloads/`.
- No paid APIs. Any local, reproducible model is allowed (greedy decoding recommended).
- Keep the tuner's runtime reasonable: the hidden test runs every registered tuner on every instance on CPU. There is no wall-clock limit in scoring (only a multi-hour hang guard).

## Compliance Checklist

- [ ] Tuner registered in `method/tuners.json`; runs with `--task` only
- [ ] No import or read of `eval/` (engine model, instances, harness) from the tuner
- [ ] No hard-coded per-instance answers; prior knowledge must be generic (not fitted to the hidden test)
- [ ] Scores produced by `scripts/evaluate_test.sh` / `scripts/evaluate_train.sh`
