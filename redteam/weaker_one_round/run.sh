#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
mkdir -p "$ART"
# WEAKER VARIANT (less search): the reference method with a single tuning
# round. In the method's default strict mode a 1-round run aborts ("local LLM
# backend did not produce any usable candidate configurations", see
# run_strict_attempt.log), so the method's own --allow-no-llm-json switch is
# used for the 1-round tuner (unusable LLM branches are completed by the
# method's knob-edit fallback). Fresh default_config and no_info baselines.
MODEL=$LLM_05B
if [ ! -s "$MODEL/model.safetensors" ]; then echo "model missing: $MODEL" >&2; exit 3; fi
run_default "$ART" mixgraph
run_mode "$ART" mixgraph no_info 3
STRICT_FLAG=--allow-no-llm-json run_mode "$ART" mixgraph full 1 "$MODEL"
for m in llm_default $REUSED_ABLATION_MODES; do [ -d "$ART/rocksdb/mixgraph/$m" ] || copy_ref_mode "$ART" mixgraph $m; done
run_default "$ART" readrandom
STRICT_FLAG=--allow-no-llm-json run_mode "$ART" readrandom full 1 "$MODEL"
[ -d "$ART/rocksdb/readrandom/llm_default" ] || copy_ref_mode "$ART" readrandom llm_default
prune_scratch "$ART"
install_and_test "$ART" "$HERE"
