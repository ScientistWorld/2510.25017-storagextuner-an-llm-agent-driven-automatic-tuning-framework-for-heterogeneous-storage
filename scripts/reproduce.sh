#!/bin/bash
# End-to-end reproduction: score every registered tuner (default config,
# random search, one-shot LLM tuning, StorageXTuner) on the train slice and
# on the hidden test slice.  CPU only; about an hour on a 2-core node.

set -euo pipefail

cd /home/user
bash scripts/evaluate_train.sh
bash scripts/evaluate_test.sh
cp scoring/scores_test.json scoring/scores.json
python validate.py --post-design
