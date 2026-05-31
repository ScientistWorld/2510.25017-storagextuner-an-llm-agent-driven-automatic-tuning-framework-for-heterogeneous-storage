#!/bin/bash
# Evaluate the visible train slice from method artifacts.

set -euo pipefail

cd /home/user

ARTIFACTS="${1:-artifacts}"
if [ "$#" -gt 0 ]; then
  shift
fi
mkdir -p scoring
python eval/train/evaluate.py --artifacts "$ARTIFACTS" --output scoring/scores_train.json "$@"
