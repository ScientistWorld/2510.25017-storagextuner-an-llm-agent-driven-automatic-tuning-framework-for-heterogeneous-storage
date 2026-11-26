#!/bin/bash
# Hidden test: run every tuner registered in baseline/tuners.json and
# method/tuners.json on the held-out instances in eval/test/ and score it.
# Takes no arguments; always rewrites scoring/scores_test.json (the old file
# is deleted first, so a failed run never leaves stale scores behind).

set -euo pipefail

cd /home/user
rm -f scoring/scores_test.json
python eval/test/evaluate.py --output scoring/scores_test.json
