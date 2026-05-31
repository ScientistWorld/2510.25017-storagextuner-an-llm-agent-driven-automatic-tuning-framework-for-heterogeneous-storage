#!/bin/bash
# End-to-end reproduction for the scaled StorageXTuner experiment.

set -euo pipefail

cd /home/user

rm -rf artifacts
bash scripts/baseline.sh mixgraph
bash scripts/method.sh mixgraph 6
python validate.py --compare
