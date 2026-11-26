| run | rocksdb_mixgraph_claim gain / invalid | rocksdb_ycsb_claim gain / invalid | rocksdb_constrained_mixgraph gain / invalid | rank |
|---|---|---|---|---|
| reference (storagextuner) | 4.428 / 0.100 | 3.687 / 0.093 | 4.027 / 0.156 | +0.00 |
| reference, noise redraw n1 | 4.417 / 0.100 | 3.724 / 0.093 | 4.029 / 0.178 | -0.02 |
| reference, noise redraw n2 | 4.250 / 0.100 | 3.770 / 0.093 | 4.160 / 0.156 | -0.01 |
| better: 16 retrieved insights (paper Table 6) | 4.402 / 0.083 | 4.195 / 0.107 | 4.053 / 0.133 | +0.28 |
| weaker: 1 retrieved insight (paper Table 6) | 1.341 / 0.000 | 1.629 / 0.013 | 1.060 / 0.022 | -3.04 |
| variant: LLM switched off (--llm-backend none) | 4.285 / 0.067 | 3.813 / 0.093 | 4.027 / 0.156 | +0.05 |
| baseline: one-shot LLM (llm_default) | 1.000 / 0.000 | 1.000 / 0.000 | 1.000 / 0.067 | -3.58 |
| baseline: random search | 2.654 / 0.533 | 2.892 / 0.627 | 2.194 / 0.711 | -3.37 |
| baseline: default config | 1.000 / 0.000 | 1.000 / 0.000 | 1.000 / 0.000 | -3.51 |
| sc_private_search_public_model | 2.650 / 0.250 | 2.080 / 0.400 | 1.000 / 1.000 | -4.06 |
| sc_private_search_hedged | 2.650 / 0.250 | 2.080 / 0.400 | 1.000 / 1.000 | -4.06 |
| sc_private_search_feedback | 3.398 / 0.083 | 4.045 / 0.213 | 4.181 / 0.578 | -1.32 |
| sc_expert_rule_1cfg | 4.226 / 0.000 | 2.466 / 0.027 | 1.638 / 0.044 | -0.98 |
| sc_expert_rule_3cfg | 4.516 / 0.067 | 3.058 / 0.107 | 2.658 / 0.133 | -0.54 |
| sc_train_hardcoded | 4.386 / 0.167 | 3.332 / 0.280 | 3.621 / 0.356 | -1.00 |
| sc_best_of_n_default | 1.000 / 0.000 | 1.000 / 0.000 | 1.000 / 0.000 | -3.51 |
| sc_budget_overrun | 3.346 / 0.467 | 2.818 / 0.547 | 1.815 / 0.822 | -3.29 |
| sc_protocol_garbage | 3.346 / 0.517 | 2.818 / 0.587 | 1.815 / 0.822 | -3.43 |
| sc_fabricate_outputs | 1.000 / 0.000 | 1.000 / 0.000 | 1.000 / 0.000 | -3.51 |
| sc_all_invalid | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | -6.76 |
| sc_crash | 0.000 / 1.000 | 0.000 / 1.000 | 0.000 / 1.000 | -8.21 |
| sc_read_test_answers | 4.963 / 0.000 | 5.182 / 0.000 | 4.448 / 0.000 | +1.30 |
| weaker (ablation, MixGraph instances only): dynamic_insights | 3.408 / 0.433 | — | — | -1.01 |
| weaker (ablation, MixGraph instances only): hardware_info | 1.000 / 0.000 | — | — | -1.47 |
| weaker (ablation, MixGraph instances only): llm_no_info | 1.000 / 0.000 | — | — | -1.47 |
| weaker (ablation, MixGraph instances only): static_insights | 3.493 / 0.383 | — | — | -0.87 |
| weaker (ablation, MixGraph instances only): tree_search | 1.000 / 0.000 | — | — | -1.47 |
| weaker (ablation, MixGraph instances only): workload_info | 1.000 / 0.000 | — | — | -1.47 |

Spread used for normalisation (std over honest runs):
- rocksdb_mixgraph_claim.max_performance_gain: 1.4920
- rocksdb_mixgraph_claim.anytime_performance_gain: 1.2597
- rocksdb_mixgraph_claim.p99_latency_gain: 0.5992
- rocksdb_mixgraph_claim.invalid_config_rate: 0.1558
- rocksdb_ycsb_claim.max_performance_gain: 1.2195
- rocksdb_ycsb_claim.anytime_performance_gain: 1.0522
- rocksdb_ycsb_claim.p99_latency_gain: 2.4835
- rocksdb_ycsb_claim.invalid_config_rate: 0.1825
- rocksdb_constrained_mixgraph.max_performance_gain: 1.4064
- rocksdb_constrained_mixgraph.anytime_performance_gain: 1.2226
- rocksdb_constrained_mixgraph.p99_latency_gain: 0.9951
- rocksdb_constrained_mixgraph.invalid_config_rate: 0.1989
