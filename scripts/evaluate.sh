#!/bin/bash
# Evaluate artifacts produced by baseline/ or method/.

set -euo pipefail

cd /home/user

ARTIFACTS="${1:-artifacts}"
mkdir -p scoring
python eval/evaluate_results.py --artifacts "$ARTIFACTS" --output scoring/scores.json
