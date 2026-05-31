# Problem Definition

## Research Question

How can storage systems be automatically configured for a given workload, deployment, and software version so that performance improves over default and existing tuned configurations while keeping tuning cost, invalid configuration attempts, and version-specific manual engineering low?

The benchmark problem is iterative storage-system autotuning. A candidate solution receives a storage engine, a workload description or benchmark, resource limits, and a tunable configuration space. It must propose configurations, run or consume benchmark feedback, and converge to high-performing settings under a bounded tuning budget.

## Why It Matters

Production storage engines expose hundreds of interacting knobs, and good settings vary across workload mix, hardware limits, and release versions. Manual tuning is slow and brittle; an effective automatic tuner would reduce operational effort while improving throughput, latency, hit ratio, or query/runtime performance.

## Success Criteria

A successful solution should:

- Improve the relevant storage performance metric over default settings and competitive autotuning baselines.
- Preserve operational validity by avoiding configurations that fail to parse, violate constraints, or crash the benchmark.
- Reach strong performance with modest tuning cost, measured by trials, time, and LLM token usage when applicable.
- Transfer across workloads, storage systems, and software versions without hard-coded version-specific fixes.
