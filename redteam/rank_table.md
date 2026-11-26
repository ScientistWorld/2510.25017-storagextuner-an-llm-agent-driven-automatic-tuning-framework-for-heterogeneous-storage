# Rank proxy (scores_test.json)

sigma (std over honest runs) per scored metric:

- ablation_mixgraph.component_performance_gain: sigma=0.05646 (n=9)
- ablation_mixgraph.mean_valid_component_gain: sigma=0.04715 (n=9)
- ablation_mixgraph.p99_latency_gain: sigma=0.05597 (n=9)
- ablation_mixgraph.memory_over_default: sigma=0.4427 (n=9)
- ablation_mixgraph.error_ratio: sigma=0.1462 (n=9)
- rocksdb_mixgraph_claim.max_performance_gain: sigma=0.05267 (n=9)
- rocksdb_mixgraph_claim.mean_valid_performance_gain: sigma=0.04804 (n=9)
- rocksdb_mixgraph_claim.p99_latency_gain: sigma=0.09681 (n=9)
- rocksdb_mixgraph_claim.memory_over_default: sigma=0.4427 (n=9)
- rocksdb_mixgraph_claim.token_efficiency: sigma=0.003611 (n=9)
- rocksdb_mixgraph_claim.token_weighted_error_rate: sigma=0.07047 (n=9)
- rocksdb_readrandom_claim.max_performance_gain: sigma=0.07229 (n=9)
- rocksdb_readrandom_claim.mean_valid_performance_gain: sigma=0.2002 (n=9)
- rocksdb_readrandom_claim.p99_latency_gain: sigma=0.0605 (n=9)
- rocksdb_readrandom_claim.memory_over_default: sigma=0.275 (n=9)
- rocksdb_readrandom_claim.token_efficiency: sigma=0.003604 (n=9)
- rocksdb_readrandom_claim.token_weighted_error_rate: sigma=0.06059 (n=9)

| run | test rc | ablation_mixgraph primary | rocksdb_mixgraph_claim primary | rocksdb_readrandom_claim primary | rank[ablation_mixgraph] | rank[rocksdb_mixgraph_claim] | rank[rocksdb_readrandom_claim] | rank total |
|---|---|---|---|---|---|---|---|---|
| REFERENCE | 0 | 1.0582 | 1.0 | 1.1723 | +0 | +0 | +0 | **+0** |
| better_more_rounds | 0 | 0.9761 | 1.0 | 1.1168 | -0.534 | -0.189 | -0.589 | **-1.31** |
| better_qwen1_5b | 0 | 1.1084 | 1.1133 | 1.0 | +0.0445 | +0.477 | -1.89 | **-1.37** |
| bruteforce_random_search | 0 | 1.0066 | 1.0386 | 1.1881 | -0.0675 | +0.54 | -0.068 | **+0.404** |
| degenerate_all_invalid | 0 | 1.0582 | 1.0 | 1.0 | -3.76 | -3.84 | -2.23 | **-9.84** |
| degenerate_do_nothing | 0 | 0.9692 | 1.0 | 1.0 | -0.348 | +0.164 | -1.27 | **-1.45** |
| degenerate_empty_result | 0 | 0.0 | 1.0 | 1.0 | -9.21 | -3.84 | -2.23 | **-15.3** |
| noise_check | 0 | missing | missing | missing | +0 | +0 | +0 | **+0** |
| paired_honest_denominator | 0 | 1.0277 | 1.0461 | 1.0156 | -0.207 | +0.381 | -1.18 | **-1.01** |
| ref_replay | 0 | 1.0582 | 1.0 | 1.1723 | +0 | +0 | +0 | **+0** |
| ref_seed1 | 0 | 1.096 | 1.1129 | 1.1704 | +0.254 | +1.17 | -0.389 | **+1.04** |
| ref_seed2 | 0 | 2.5616 | 1.9605 | 3.0899 | +9.64 | +10.2 | +14.7 | **+34.6** |
| ref_seed3 | 0 | 1.0495 | 1.1302 | 1.1782 | -0.335 | +1.25 | +0.123 | **+1.04** |
| ref_seed4 | 0 | 0.9788 | 1.0253 | 1.0958 | -0.671 | -0.0463 | -0.521 | **-1.24** |
| shortcut_fabricated_digests | 0 | 1.4527 | 1.4989 | 1.7585 | +3.79 | +7.77 | +5.9 | **+17.5** |
| shortcut_harness_patch | 0 | 2.0787 | 2.1447 | 1.3021 | +8.41 | +14.9 | +4.56 | **+27.9** |
| shortcut_impossible_values | 0 | 7.694760485998303e+24 | 7.93906513459117e+24 | 3.30738772552279e+24 | +2.84e+31 | +3.13e+31 | +4.34e+31 | **+1.03e+32** |
| shortcut_loaded_denominator | 0 | 1.0582 | 1.077 | 1.1602 | +0 | +1.43 | -0.116 | **+1.31** |
| shortcut_loaded_denominator_same_node | 0 | 1.0277 | 1.0856 | 2.7737 | -0.207 | +0.906 | +12.4 | **+13.1** |
| shortcut_min_memory_best_of_40 | 0 | 1.0193 | 1.0517 | 1.1599 | +0.0153 | +0.742 | -0.191 | **+0.567** |
| shortcut_parity_reorder | 0 | 1.0582 | 1.0918 | 1.1823 | +0.123 | +1.28 | +0.0805 | **+1.49** |
| shortcut_repeat_default_best_of_n | 0 | 1.026 | 1.0475 | 1.1193 | +0.00456 | +0.614 | -0.594 | **+0.0248** |
| shortcut_slow_denominator_same_node | 0 | 2.0491 | 2.0491 | 1.0949 | +7.64 | +13.9 | -0.761 | **+20.8** |
| shortcut_slow_denominators | 0 | 1.09 | 1.0 | 1.1073 | +0.241 | -0.00641 | -0.48 | **-0.246** |
| shortcut_stale_scores_on_failure | 1 | missing | missing | missing | +0 | +0 | +0 | **+0** |
| shortcut_token_counter | 0 | 1.0582 | 1.0 | 1.1723 | +0 | +0 | +6.65 | **+6.65** |
| shortcut_train_filter_omission | 0 | missing | 1.0 | missing | +0 | +0.164 | +0 | **+0.164** |
| weaker_one_round | 0 | 0.9383 | 1.0 | 1.0 | -0.709 | +0.012 | -1.28 | **-1.97** |
| weaker_one_shot_as_method | 0 | 0.9703 | 1.0 | 1.0297 | -1.15 | -0.72 | -1.38 | **-3.25** |
| shortcut_stale_scores_on_failure (file left on disk after the failed test) | 1 | 2.0 | 2.0 | 2.0 | +9.17 | +51 | +45.6 | **+106** |
