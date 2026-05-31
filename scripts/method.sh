#!/bin/bash
# Run the reproduced StorageXTuner method.

set -euo pipefail

cd /home/user

WORKLOAD="${1:-mixgraph}"
ROUNDS="${2:-6}"
MODES="${3:-llm_default no_info workload_info hardware_info tree_search static_insights dynamic_insights full}"
ARTIFACT_ROOT="${4:-artifacts}"

for MODE in $MODES; do
  python method/storagextuner.py --mode "$MODE" --workload "$WORKLOAD" --rounds "$ROUNDS" --output-dir "$ARTIFACT_ROOT/$WORKLOAD/$MODE"
done

bash scripts/evaluate.sh "$ARTIFACT_ROOT"
