#!/bin/bash
# Train slice: run every tuner registered in baseline/tuners.json and
# method/tuners.json on the visible development instances in eval/train/ and
# score it with the same rules as the hidden test.  Tuner logs go to
# tmp/eval_logs/train/.

set -euo pipefail

cd /home/user
rm -f scoring/scores_train.json
python eval/train/evaluate.py --output scoring/scores_train.json "$@"
