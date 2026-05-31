#!/bin/bash
# Run the default storage-engine configuration baseline.

set -euo pipefail

cd /home/user

ENGINE="${1:-rocksdb}"
WORKLOAD="${2:-mixgraph}"
ARTIFACT_ROOT="${3:-artifacts}"
python baseline/default_config.py --engine "$ENGINE" --workload "$WORKLOAD" --output-dir "$ARTIFACT_ROOT/$ENGINE/$WORKLOAD/default_config"
bash scripts/evaluate.sh "$ARTIFACT_ROOT" --allow-partial
