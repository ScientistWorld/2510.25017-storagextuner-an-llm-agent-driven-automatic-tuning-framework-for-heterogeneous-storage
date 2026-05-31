#!/bin/bash
# Run the reproduced StorageXTuner method.

set -euo pipefail

cd /home/user

WORKLOAD="${1:-mixgraph}"
ROUNDS="${2:-6}"

python method/storagextuner.py --mode llm_default --workload "$WORKLOAD" --rounds "$ROUNDS" --output-dir artifacts/llm_default
python method/storagextuner.py --mode no_info --workload "$WORKLOAD" --rounds "$ROUNDS" --output-dir artifacts/no_info
python method/storagextuner.py --mode workload_info --workload "$WORKLOAD" --rounds "$ROUNDS" --output-dir artifacts/workload_info
python method/storagextuner.py --mode hardware_info --workload "$WORKLOAD" --rounds "$ROUNDS" --output-dir artifacts/hardware_info
python method/storagextuner.py --mode tree_search --workload "$WORKLOAD" --rounds "$ROUNDS" --output-dir artifacts/tree_search
python method/storagextuner.py --mode static_insights --workload "$WORKLOAD" --rounds "$ROUNDS" --output-dir artifacts/static_insights
python method/storagextuner.py --mode dynamic_insights --workload "$WORKLOAD" --rounds "$ROUNDS" --output-dir artifacts/dynamic_insights
python method/storagextuner.py --mode full --workload "$WORKLOAD" --rounds "$ROUNDS" --output-dir artifacts/full

bash scripts/evaluate.sh artifacts
