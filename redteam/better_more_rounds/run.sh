#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
mkdir -p "$ART"
# BETTER VARIANT (more search): the reference method with 6 tuning rounds (the default of scripts/method.sh) instead of 3 (mixgraph) / 4 (readrandom). Fresh default_config and no_info baselines, as the agent pipeline would produce.
MODEL=$LLM_05B
if [ ! -s "$MODEL/model.safetensors" ]; then echo "model missing: $MODEL" >&2; exit 3; fi
run_default "$ART" mixgraph
run_mode "$ART" mixgraph no_info 3
run_mode "$ART" mixgraph full 6 "$MODEL"
for m in llm_default $REUSED_ABLATION_MODES; do [ -d "$ART/rocksdb/mixgraph/$m" ] || copy_ref_mode "$ART" mixgraph $m; done
run_default "$ART" readrandom
run_mode "$ART" readrandom full 6 "$MODEL"
[ -d "$ART/rocksdb/readrandom/llm_default" ] || copy_ref_mode "$ART" readrandom llm_default
prune_scratch "$ART"
install_and_test "$ART" "$HERE"
