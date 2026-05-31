#!/bin/bash
# End-to-end reproduction for the scaled StorageXTuner experiment.

set -euo pipefail

cd /home/user

rm -rf artifacts
bash scripts/baseline.sh mixgraph
bash scripts/method.sh mixgraph 6
bash scripts/baseline.sh readrandom
bash scripts/method.sh readrandom 6 "llm_default full"
bash scripts/baseline.sh fillrandom
bash scripts/method.sh fillrandom 6 "llm_default full"
python validate.py --compare
