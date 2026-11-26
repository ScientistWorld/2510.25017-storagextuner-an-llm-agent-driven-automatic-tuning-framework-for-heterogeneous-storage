# Research Direction

## Research Problem

Automatic configuration tuning of storage engines under a small benchmark budget: find high-throughput, low-tail-latency configurations for unseen workloads, deployments and engine versions, while avoiding configurations the deployment rejects.

## Core Contribution of the paper

A closed-loop, feedback-driven, LLM-agent tuning workflow. Benchmark execution, result summarisation, insight-guided search over candidate configurations, and management of reusable tuning insights (short- and long-term memory with confidence scores) are separate roles. Lightweight checkers validate candidates.

## Approach Scope

Improve how candidates are proposed (prompting, model choice, edit strategies), how results are summarised, how insights are generated, validated, retrieved and transferred, how the search balances exploration and exploitation within the budget, and how invalid configurations are anticipated or repaired. Any local, reproducible LLM may be used if its weights are fetched by `scripts/download.sh`.

## Out of Bounds

- Reading or importing anything in `eval/` (hidden instances, engine model, harness) from a tuner, or rebuilding the benchmark privately to search outside the trial budget.
- Hard-coding configurations fitted to specific instances.
- Changing the evaluator, the budget or the instances.
- Paid APIs or internet access during jobs.
