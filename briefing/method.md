# Paper's Method

## Key Contribution

StorageXTuner is an LLM-agent-driven autotuning framework for heterogeneous storage systems. Its main contribution is a closed-loop tuning pipeline that separates benchmarking, performance summarization, configuration search, and insight management into specialized agents, then uses empirically validated tuning insights to guide future configuration exploration.

## Approach

StorageXTuner decomposes tuning into four agents:

- **Executor**: deploys the storage system in a sandbox, applies candidate configurations, runs benchmarks, monitors execution, and collects performance outputs and logs.
- **Extractor**: converts raw benchmark results, logs, workload descriptions, and deployment metadata into structured performance digests.
- **Searcher**: performs insight-guided tree search over configurations. It expands the current tuning node by asking an LLM to propose child configurations, benchmarks those children, and selects a promising node for further exploration.
- **Reflector**: generates and manages high-level tuning insights from previous search paths and benchmark outcomes.

The search starts from an initial configuration, typically the default. At each iteration, the Searcher constructs prompts containing the current node, task context, and retrieved tuning insights, then proposes several child configurations. These candidates are empirically benchmarked, summarized by the Extractor, and compared to decide which branch to expand next. Search terminates on convergence, token/time/resource limits, or user-defined stopping rules.

The insight-management layer separates tentative and validated knowledge. Newly generated insights enter short-term memory with provisional confidence. As more benchmark evidence is observed, the Reflector upvotes or downvotes insight confidence; repeatedly validated insights are promoted to long-term memory, while contradicted insights can be demoted or discarded. Retrieval combines contextual similarity with confidence so the Searcher receives insights that are both relevant and empirically supported.

StorageXTuner also uses lightweight validation checks before and after execution. User constraints and schema checks filter unsafe or invalid candidate configurations, while benchmark-result checks reject anomalous results and prevent LLM-generated confidence updates from overriding empirical evidence.

## Main Claims

Primary claims:

- Multi-agent, closed-loop tuning improves storage-system performance over default configurations, one-shot LLM tuning, and prior autotuners.
- Insight-guided tree search reaches strong performance with fewer tokens and fewer invalid configurations than less structured LLM tuning.
- The framework generalizes across heterogeneous storage systems, workloads, and software versions with less hard-coded system-specific engineering.

Secondary claims:

- Dynamic insight management improves search quality compared with static or absent insights.
- Moderate tree-search branching and a moderate number of retrieved insights provide the best performance-efficiency trade-off.
- Larger or stronger reasoning-capable LLMs improve tuning quality, but framework structure is a major contributor to robustness.
