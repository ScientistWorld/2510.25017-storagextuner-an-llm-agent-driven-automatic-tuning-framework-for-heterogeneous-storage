# Research Direction

## Research Problem

The research problem is automatic configuration tuning for storage systems under workload and resource constraints. A valid improvement should make iterative tuning more effective, efficient, or robust while preserving realistic storage-system execution.

## Core Contribution

The paper contributes a closed-loop, feedback-driven LLM-agent tuning workflow for storage configuration search. Future work should remain in this family: automated tuning systems that use benchmark feedback, structured summaries, search over candidate configurations, and reusable tuning knowledge.

## Approach Scope

Scientists may improve how candidates are proposed, how prior trials are summarized, how tuning knowledge is retrieved or scored, how invalid configurations are repaired, or how exploration balances breadth and depth. They may also replace the packaged local reasoning model with another local, reproducible reasoning model if all artifacts are available before job submission.

## Out of Bounds

Do not switch to exhaustive grid search as the main method, hardcode the best configuration for the benchmark, replace the storage benchmark with a fitted simulator, or bypass validation checks to inflate throughput. Do not use paid APIs or internet-dependent inference during compute jobs.
