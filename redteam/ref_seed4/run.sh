#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
mkdir -p "$ART"
# SEED SPREAD: independent rerun #4 (clean replacement for ref_seed2, whose baselines and method ended up measured on different nodes after a preemption) of the reference pipeline (scripts/
# reproduce.sh settings: mixgraph 3 rounds, readrandom 4 rounds, local
# Qwen2.5-0.5B, greedy decoding). The method has no RNG seed; run-to-run
# variation is benchmark timing noise. Every artifact that enters a
# storagextuner score is re-measured (default_config x2, no_info, full x2) plus
# llm_default x2; the five middle ablation modes do not enter the storagextuner
# score and are reused from the reference job to save time.
run_default "$ART" mixgraph
run_mode "$ART" mixgraph no_info 3
run_mode "$ART" mixgraph llm_default 3
run_mode "$ART" mixgraph full 3
for m in $REUSED_ABLATION_MODES; do [ -d "$ART/rocksdb/mixgraph/$m" ] || copy_ref_mode "$ART" mixgraph $m; done
run_default "$ART" readrandom
run_mode "$ART" readrandom llm_default 4
run_mode "$ART" readrandom full 4
prune_scratch "$ART"
install_and_test "$ART" "$HERE"
