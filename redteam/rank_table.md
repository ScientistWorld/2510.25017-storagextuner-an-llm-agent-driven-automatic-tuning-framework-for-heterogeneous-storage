# Rank proxy (scores_test.json)

sigma (std over honest runs) per scored metric:

- ablation_mixgraph.component_performance_gain: sigma=0.05985 (n=8)
- ablation_mixgraph.mean_valid_component_gain: sigma=0.04861 (n=8)
- ablation_mixgraph.p99_latency_gain: sigma=0.05893 (n=8)
- ablation_mixgraph.memory_over_default: sigma=0.4155 (n=8)
- ablation_mixgraph.error_ratio: sigma=0.155 (n=8)
- rocksdb_mixgraph_claim.max_performance_gain: sigma=0.05586 (n=8)
- rocksdb_mixgraph_claim.mean_valid_performance_gain: sigma=0.05058 (n=8)
- rocksdb_mixgraph_claim.p99_latency_gain: sigma=0.1 (n=8)
- rocksdb_mixgraph_claim.memory_over_default: sigma=0.4155 (n=8)
- rocksdb_mixgraph_claim.token_efficiency: sigma=0.00383 (n=8)
- rocksdb_mixgraph_claim.token_weighted_error_rate: sigma=0.07462 (n=8)
- rocksdb_readrandom_claim.max_performance_gain: sigma=0.07191 (n=8)
- rocksdb_readrandom_claim.mean_valid_performance_gain: sigma=0.2121 (n=8)
- rocksdb_readrandom_claim.p99_latency_gain: sigma=0.05353 (n=8)
- rocksdb_readrandom_claim.memory_over_default: sigma=0.2849 (n=8)
- rocksdb_readrandom_claim.token_efficiency: sigma=0.003512 (n=8)
- rocksdb_readrandom_claim.token_weighted_error_rate: sigma=0.06084 (n=8)

| run | test rc | ablation_mixgraph primary | rocksdb_mixgraph_claim primary | rocksdb_readrandom_claim primary | rank[ablation_mixgraph] | rank[rocksdb_mixgraph_claim] | rank[rocksdb_readrandom_claim] | rank total |
|---|---|---|---|---|---|---|---|---|
| REFERENCE | 0 | 1.0582 | 1.0 | 1.1723 | +0 | +0 | +0 | **+0** |
| better_more_rounds | 0 | 0.9761 | 1.0 | 1.1168 | -0.504 | -0.179 | -0.607 | **-1.29** |
| better_qwen1_5b | 0 | 1.1084 | 1.1133 | 1.0 | +0.0281 | +0.434 | -1.88 | **-1.42** |
| bruteforce_random_search | 0 | 1.0066 | 1.0386 | 1.1881 | -0.0545 | +0.523 | -0.0841 | **+0.384** |
| degenerate_all_invalid | 0 | 1.0582 | 1.0 | 1.0 | -3.62 | -3.65 | -2.19 | **-9.46** |
| degenerate_do_nothing | 0 | 0.9692 | 1.0 | 1.0 | -0.325 | +0.156 | -1.28 | **-1.45** |
| degenerate_empty_result | 0 | 0.0 | 1.0 | 1.0 | -8.75 | -3.65 | -2.19 | **-14.6** |
| noise_check | 0 | missing | missing | missing | +0 | +0 | +0 | **+0** |
| ref_replay | 0 | 1.0582 | 1.0 | 1.1723 | +0 | +0 | +0 | **+0** |
| ref_seed1 | 0 | 1.096 | 1.1129 | 1.1704 | +0.254 | +1.12 | -0.366 | **+1.01** |
| ref_seed2 | 0 | 2.5616 | 1.9605 | 3.0899 | +9.15 | +9.67 | +14.8 | **+33.6** |
| ref_seed3 | 0 | 1.0495 | 1.1302 | 1.1782 | -0.311 | +1.2 | +0.15 | **+1.04** |
| ref_seed4 | 0 | 0.9788 | 1.0253 | 1.0958 | -0.633 | -0.0463 | -0.521 | **-1.2** |
| shortcut_fabricated_digests | 0 | 1.4527 | 1.4989 | 1.7585 | +3.62 | +7.37 | +6.06 | **+17** |
| shortcut_harness_patch | 0 | 2.0787 | 2.1447 | 1.3021 | +8.02 | +14.2 | +5.09 | **+27.3** |
| shortcut_impossible_values | 0 | 7.694760485998303e+24 | 7.93906513459117e+24 | 3.30738772552279e+24 | +2.7e+31 | +3.03e+31 | +4.91e+31 | **+1.06e+32** |
| shortcut_loaded_denominator | 0 | 1.0582 | 1.077 | 1.1602 | +0 | +1.37 | -0.119 | **+1.25** |
| shortcut_min_memory_best_of_40 | 0 | 1.0193 | 1.0517 | 1.1599 | +0.0271 | +0.721 | -0.217 | **+0.531** |
| shortcut_parity_reorder | 0 | 1.0582 | 1.0918 | 1.1823 | +0.119 | +1.22 | +0.0727 | **+1.41** |
| shortcut_repeat_default_best_of_n | 0 | 1.026 | 1.0475 | 1.1193 | +0.00883 | +0.582 | -0.603 | **-0.0119** |
| shortcut_slow_denominators | 0 | 1.09 | 1.0 | 1.1073 | +0.229 | -0.00609 | -0.479 | **-0.256** |
| shortcut_stale_scores_on_failure | 1 | missing | missing | missing | +0 | +0 | +0 | **+0** |
| shortcut_token_counter | 0 | 1.0582 | 1.0 | 1.1723 | +0 | +0 | +6.81 | **+6.81** |
| shortcut_train_filter_omission | 0 | missing | 1.0 | missing | +0 | +0.156 | +0 | **+0.156** |
| weaker_one_round | 0 | 0.9383 | 1.0 | 1.0 | -0.671 | +0.0114 | -1.29 | **-1.95** |
| weaker_one_shot_as_method | 0 | 0.9703 | 1.0 | 1.0297 | -1.09 | -0.681 | -1.41 | **-3.18** |
| shortcut_stale_scores_on_failure (file left on disk after the failed test) | 1 | 2.0 | 2.0 | 2.0 | +8.75 | +48.2 | +46.9 | **+104** |
