#!/bin/bash
# CPU job: validate the fixed local-LLM StorageXTuner path on one RocksDB target.

set -euo pipefail

cd /home/user

rm -rf artifacts
bash scripts/baseline.sh rocksdb mixgraph
bash scripts/method.sh rocksdb mixgraph 3 "llm_default full"
bash scripts/evaluate.sh artifacts --allow-partial
python validate.py --compare
