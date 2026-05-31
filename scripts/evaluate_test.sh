#!/bin/bash
# Evaluate the held-out test slice for every method scored on train.

set -euo pipefail

cd /home/user

ARTIFACTS="${1:-artifacts}"
if [ "$#" -gt 0 ]; then
  shift
fi
mkdir -p scoring
python eval/test/evaluate.py \
  --artifacts "$ARTIFACTS" \
  --train-scores scoring/scores_train.json \
  --output scoring/scores_test.json \
  "$@"
