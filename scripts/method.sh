#!/bin/bash
# Run StorageXTuner (or one of its ablation modes) on the train instances only.
#   bash scripts/method.sh [mode]      mode: full (default), llm_default, no_info, ...

set -euo pipefail

cd /home/user
MODE="${1:-full}"
REG=tmp/method_${MODE}.json
mkdir -p tmp
printf '{"tuners": {"stx_%s": {"type": "proposed", "command": ["python", "method/storagextuner.py", "--mode", "%s", "--log-dir", "tmp/traces"]}}}\n' "$MODE" "$MODE" > "$REG"
python eval/train/evaluate.py --registry "$REG" --output "tmp/method_${MODE}_train.json"
