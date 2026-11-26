#!/bin/bash
# Development scoring: the train slice (scripts/evaluate_train.sh), copied to
# scoring/scores.json.  The ranked numbers come from scripts/evaluate_test.sh.

set -euo pipefail

cd /home/user
bash scripts/evaluate_train.sh "$@"
cp scoring/scores_train.json scoring/scores.json
