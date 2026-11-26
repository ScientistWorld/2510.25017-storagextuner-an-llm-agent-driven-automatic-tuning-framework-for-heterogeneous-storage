# Problem Definition

## Research Question

How can a storage engine be configured automatically for a given workload, deployment and engine version, so that throughput (and tail latency) improve well beyond the out-of-the-box configuration, using only a small number of benchmark runs and without wasting runs on configurations the engine rejects?

## The task in this gym

A tuner is given one tuning instance at a time:

- an engine (a RocksDB-style LSM key-value store) and its version;
- a workload description (operation mix, key/value sizes, number of keys, client threads, key distribution);
- the deployment's hardware limits (CPU cores, memory limit, swap, storage class);
- the configuration space: 18 RocksDB options, each with a list of allowed values;
- the default configuration and one measured result for it;
- a budget of 15 benchmark trials.

The tuner proposes configurations and asks a benchmark oracle to run them. Each run consumes one trial whether or not the configuration is valid. A run reports throughput, average and p99 latency, cache hit ratios, device reads per operation, write amplification, write-stall share, CPU/IO/compaction utilisation, memory use and a one-line log. Rejected configurations report the engine's error message.

Part of every deployment is not described to the tuner and only shows up in measurements: key skew, value compressibility, device speed, how much of the memory limit is really usable, and option values the deployment's build or filesystem does not support. Measurements carry a few percent of run-to-run noise.

## Why It Matters

Production storage engines expose hundreds of interacting options, and good settings depend on workload mix, hardware and release version. Defaults are poor (a tiny block cache, no bloom filters), but the best configuration differs from deployment to deployment, and every benchmark run is expensive. A good tuner reaches strong configurations in few runs and avoids configurations that crash or are rejected.

## Success Criteria

- Higher throughput of the configuration the tuner finds, relative to the default configuration, on deployments it has never seen.
- Reaching good configurations early in the trial budget.
- Lower p99 latency than the default.
- Few trials spent on configurations the engine rejects (unknown values, broken constraints, unsupported options, out-of-memory kills).
