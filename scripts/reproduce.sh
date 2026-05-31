#!/bin/bash
# End-to-end reproduction for the scaled StorageXTuner experiment.

set -euo pipefail

cd /home/user

rm -rf artifacts
bash scripts/baseline.sh rocksdb mixgraph
bash scripts/method.sh rocksdb mixgraph 6 "llm_default full"
bash scripts/baseline.sh rocksdb readrandom
bash scripts/method.sh rocksdb readrandom 6 "llm_default full"
bash scripts/evaluate.sh artifacts
python validate.py --compare
