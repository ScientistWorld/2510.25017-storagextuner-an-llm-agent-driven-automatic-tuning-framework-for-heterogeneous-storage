#!/bin/bash
# Score the baselines (default configuration, random search) on the train slice.

set -euo pipefail

cd /home/user
python eval/train/evaluate.py --registry baseline/tuners.json --output tmp/baselines_train.json
