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

## Implementation in this gym (`method/storagextuner.py`)

- **Executor**: sends a configuration to the evaluator's benchmark oracle (`data/tuning_oracle.py`); one trial per run.
- **Extractor**: builds the performance digest from the oracle's reply (throughput, p99, cache hit ratios, device reads/op, write amplification, stalls, utilisation, memory) and adds a rule-based bottleneck summary. Abnormal values are rejected. The paper's LLM-generated log parser is not needed because the oracle's output is already structured.
- **Searcher**: tree search, 3 child nodes per expansion (paper default). Children come from (a) the top retrieved insight applied as an edit, with the first expansion combining several insights and memory knobs jumping to a share of the memory budget, as in the paper's Figure 3, and (b) LLM-proposed edits of the current node ("edit, don't create"). An LLM picks the node to expand next, with a guard that overrides picks far below the best measured node. The search backtracks to the best node after three flat rounds.
- **Checker (validation)**: schema and domain constraints (slowdown trigger >= compaction trigger, merge count < buffer count), and a memory-budget estimate calibrated by the memory the benchmark reports. It lowers its budget after an out-of-memory kill and blacklists option values the deployment reported as unsupported.
- **Reflector**: STM/LTM insights with confidence scores. Static LTM insights are generic RocksDB tuning knowledge. Dynamic insights come from the LLM and from parent→child deltas. A rule-based validator up/down-votes every insight against measured outcomes, promoting to LTM at confidence >= 0.72 and demoting below 0.3. Top-k retrieval (k = 8) scores each insight by contextual similarity × confidence; the context is the workload mix plus the current node's bottleneck.
- **LLM**: local Qwen2.5-0.5B-Instruct, greedy decoding, CPU, 2 threads (the paper uses GPT-4o).
- **Modes**: `full` (registered as `storagextuner`); `llm_default` (one-shot LLM, registered baseline); the Figure 10 ladder `no_info`, `workload_info`, `hardware_info`, `tree_search`, `static_insights`, `dynamic_insights` (`method/tuners_ablation.json`). `--branch` and `--top-k` reproduce Tables 5/6.

Known limitation: at 0.5B parameters the LLM's proposals almost never survive extraction and deduplication as new candidates. The measured gains of the reference come from the insight-guided search, the checker and the Reflector. A run with the LLM switched off (`--llm-backend none`) scores the same within noise.
