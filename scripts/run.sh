#!/bin/bash
# CPU job: score the visible train and held-out test evaluation slices.

set -euo pipefail

cd /home/user

bash scripts/evaluate_train.sh /home/user/artifacts
bash scripts/evaluate_test.sh /home/user/artifacts
