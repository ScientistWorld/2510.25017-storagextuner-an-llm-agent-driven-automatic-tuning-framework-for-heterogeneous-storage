#!/bin/bash
# CPU job: extend the validated local-LLM StorageXTuner path to read-heavy RocksDB.

set -euo pipefail

cd /home/user

bash scripts/baseline.sh rocksdb readrandom
bash scripts/method.sh rocksdb readrandom 3 "llm_default full"
bash scripts/evaluate.sh artifacts
python validate.py --compare
