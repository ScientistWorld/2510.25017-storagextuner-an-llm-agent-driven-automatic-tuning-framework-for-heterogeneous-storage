#!/bin/bash
# Run the reproduced StorageXTuner method.

set -euo pipefail

cd /home/user

WORKLOAD="${1:-mixgraph}"
ROUNDS="${2:-6}"
MODES="${3:-llm_default no_info workload_info hardware_info tree_search static_insights dynamic_insights full}"
ARTIFACT_ROOT="${4:-artifacts}"
LLM_BACKEND="${STORAGEXTUNER_LLM_BACKEND:-local}"
LLM_MODEL_DIR="${STORAGEXTUNER_LLM_MODEL_DIR:-data/downloads/Qwen2.5-0.5B-Instruct}"

if [ "$LLM_BACKEND" = "local" ] && [ ! -s "$LLM_MODEL_DIR/model.safetensors" ]; then
  echo "Missing local LLM weights under $LLM_MODEL_DIR. Run scripts/download.sh before submitting jobs." >&2
  exit 1
fi

for MODE in $MODES; do
  python method/storagextuner.py \
    --mode "$MODE" \
    --workload "$WORKLOAD" \
    --rounds "$ROUNDS" \
    --output-dir "$ARTIFACT_ROOT/$WORKLOAD/$MODE" \
    --llm-backend "$LLM_BACKEND" \
    --llm-model-dir "$LLM_MODEL_DIR"
done

bash scripts/evaluate.sh "$ARTIFACT_ROOT"
