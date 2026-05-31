#!/bin/bash
# CPU job: run the scaled RocksDB StorageXTuner reproduction and evaluator.

set -euo pipefail

cd /home/user

bash scripts/reproduce.sh
