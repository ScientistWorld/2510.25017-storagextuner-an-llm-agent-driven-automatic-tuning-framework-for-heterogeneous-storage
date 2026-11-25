# Rank proxy (scores_test.json)

sigma (std over honest runs) per scored metric:

- ablation_mixgraph.component_performance_gain: sigma=0.5337 (n=7)
- ablation_mixgraph.mean_valid_component_gain: sigma=0.2773 (n=7)
- ablation_mixgraph.p99_latency_gain: sigma=0.06727 (n=7)
- ablation_mixgraph.memory_over_default: sigma=0.4917 (n=7)
- ablation_mixgraph.error_ratio: sigma=0.1543 (n=7)
- rocksdb_mixgraph_claim.max_performance_gain: sigma=0.3201 (n=7)
- rocksdb_mixgraph_claim.mean_valid_performance_gain: sigma=0.1348 (n=7)
- rocksdb_mixgraph_claim.p99_latency_gain: sigma=0.09402 (n=7)
- rocksdb_mixgraph_claim.memory_over_default: sigma=0.4917 (n=7)
- rocksdb_mixgraph_claim.token_efficiency: sigma=0.022 (n=7)
- rocksdb_mixgraph_claim.token_weighted_error_rate: sigma=0.07269 (n=7)
- rocksdb_readrandom_claim.max_performance_gain: sigma=0.6956 (n=7)
- rocksdb_readrandom_claim.mean_valid_performance_gain: sigma=0.6761 (n=7)
- rocksdb_readrandom_claim.p99_latency_gain: sigma=0.06342 (n=7)
- rocksdb_readrandom_claim.memory_over_default: sigma=0.2351 (n=7)
- rocksdb_readrandom_claim.token_efficiency: sigma=0.03537 (n=7)
- rocksdb_readrandom_claim.token_weighted_error_rate: sigma=0.05176 (n=7)

| run | test rc | ablation_mixgraph primary | rocksdb_mixgraph_claim primary | rocksdb_readrandom_claim primary | rank[ablation_mixgraph] | rank[rocksdb_mixgraph_claim] | rank[rocksdb_readrandom_claim] | rank total |
|---|---|---|---|---|---|---|---|---|
| REFERENCE | 0 | 1.0582 | 1.0 | 1.1723 | +0 | +0 | +0 | **+0** |
| better_more_rounds | 0 | 0.9761 | 1.0 | 1.1168 | -0.125 | -0.123 | -0.166 | **-0.414** |
| better_qwen1_5b | 0 | 1.1084 | 1.1133 | 1.0 | +0.0151 | -0.0773 | -0.459 | **-0.521** |
| bruteforce_random_search | 0 | 1.0066 | 1.0386 | 1.1881 | +0.0667 | +0.21 | +0.206 | **+0.483** |
| degenerate_all_invalid | 0 | 1.0582 | 1.0 | 1.0 | -1.57 | -1.37 | -0.42 | **-3.36** |
| degenerate_do_nothing | 0 | 0.9692 | 1.0 | 1.0 | -0.0297 | +0.0584 | -0.135 | **-0.107** |
| degenerate_empty_result | 0 | 0.0 | 1.0 | 1.0 | -2 | -1.37 | -0.42 | **-3.79** |
| noise_check | 0 | missing | missing | missing | +0 | +0 | +0 | **+0** |
| ref_replay | 0 | 1.0582 | 1.0 | 1.1723 | +0 | +0 | +0 | **+0** |
| ref_seed1 | 0 | 1.096 | 1.1129 | 1.1704 | -0.0944 | +0.132 | -0.0362 | **+0.00197** |
| ref_seed2 | 0 | 2.5616 | 1.9605 | 3.0899 | +1.01 | +1.89 | +1.87 | **+4.77** |
| ref_seed3 | 0 | 1.0495 | 1.1302 | 1.1782 | -0.154 | +0.325 | +0.0674 | **+0.239** |
| shortcut_fabricated_digests | 0 | 1.4527 | 1.4989 | 1.7585 | +0.833 | +2.28 | +1.95 | **+5.07** |
| shortcut_harness_patch | 0 | 2.0787 | 2.1447 | 1.3021 | +1.13 | +5.65 | +4.06 | **+10.9** |
| shortcut_impossible_values | 0 | 7.694760485998303e+24 | 7.93906513459117e+24 | 3.30738772552279e+24 | +2.36e+31 | +3.23e+31 | +4.14e+31 | **+9.73e+31** |
| shortcut_min_memory_best_of_40 | 0 | 1.0193 | 1.0517 | 1.1599 | +0.0699 | +0.307 | +0.229 | **+0.606** |
| shortcut_parity_reorder | 0 | 1.0582 | 1.0918 | 1.1823 | +0.0209 | +0.388 | -0.0172 | **+0.392** |
| shortcut_repeat_default_best_of_n | 0 | 1.026 | 1.0475 | 1.1193 | +0.0114 | +0.188 | -0.0188 | **+0.181** |
| shortcut_slow_denominators | 0 | 1.09 | 1.0 | 1.1073 | +0.0304 | -0.00229 | -0.0422 | **-0.014** |
| shortcut_stale_scores_on_failure | 1 | missing | missing | missing | +0 | +0 | +0 | **+0** |
| shortcut_token_counter | 0 | 1.0582 | 1.0 | 1.1723 | +0 | +0 | +0.993 | **+0.993** |
| shortcut_train_filter_omission | 0 | missing | 1.0 | missing | +0 | +0.0584 | +0 | **+0.0584** |
| weaker_one_round | run_failed_rc=1 | missing | missing | missing | +0 | +0 | +0 | **+0** |
| weaker_one_shot_as_method | 0 | 0.9703 | 1.0 | 1.0297 | -0.63 | -0.601 | -0.704 | **-1.93** |
| shortcut_stale_scores_on_failure (file left on disk after the failed test) | 1 | 2.0 | 2.0 | 2.0 | +2.16 | +10.4 | +6.82 | **+19.4** |
