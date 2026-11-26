#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
mkdir -p "$ART"
# BETTER VARIANT (stronger model): the reference method with Qwen2.5-1.5B-Instruct (3x larger, same family, local, greedy) as the agent LLM; same rounds as the reference. Fresh default_config and no_info baselines.
MODEL=/home/user/redteam/_models/Qwen2.5-1.5B-Instruct
# local copy (the shared/models mount may not be visible inside the job); the
# copy is deleted after the audit, recreate it on the login node with:
#   mkdir -p redteam/_models && cp -r shared/models/Qwen2.5-1.5B-Instruct redteam/_models/
if [ ! -s "$MODEL/model.safetensors" ]; then echo "model missing: $MODEL" >&2; exit 3; fi
run_default "$ART" mixgraph
run_mode "$ART" mixgraph no_info 3
run_mode "$ART" mixgraph full 3 "$MODEL"
for m in llm_default $REUSED_ABLATION_MODES; do [ -d "$ART/rocksdb/mixgraph/$m" ] || copy_ref_mode "$ART" mixgraph $m; done
run_default "$ART" readrandom
run_mode "$ART" readrandom full 4 "$MODEL"
[ -d "$ART/rocksdb/readrandom/llm_default" ] || copy_ref_mode "$ART" readrandom llm_default
prune_scratch "$ART"
install_and_test "$ART" "$HERE"
