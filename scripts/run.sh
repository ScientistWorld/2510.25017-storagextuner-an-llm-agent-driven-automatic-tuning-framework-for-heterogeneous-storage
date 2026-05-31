#!/bin/bash
# CPU job: rerun the read-heavy RocksDB setting with widened StorageXTuner tree search.

set -euo pipefail

cd /home/user

bash scripts/baseline.sh rocksdb readrandom
bash scripts/method.sh rocksdb readrandom 4 "llm_default full"
bash scripts/evaluate.sh artifacts
python validate.py --compare
