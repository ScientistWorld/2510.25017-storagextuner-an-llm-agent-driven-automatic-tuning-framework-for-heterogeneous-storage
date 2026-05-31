#!/bin/bash
# Run the default storage-engine configuration baseline.

set -euo pipefail

cd /home/user

WORKLOAD="${1:-mixgraph}"
ARTIFACT_ROOT="${2:-artifacts}"
python baseline/default_config.py --workload "$WORKLOAD" --output-dir "$ARTIFACT_ROOT/$WORKLOAD/default_config"
bash scripts/evaluate.sh "$ARTIFACT_ROOT"
