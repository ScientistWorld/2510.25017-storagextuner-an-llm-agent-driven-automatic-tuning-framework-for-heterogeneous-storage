#!/bin/bash
# Run the default storage-engine configuration baseline.

set -euo pipefail

cd /home/user

WORKLOAD="${1:-mixgraph}"
python baseline/default_config.py --workload "$WORKLOAD" --output-dir artifacts/default_config
bash scripts/evaluate.sh artifacts
