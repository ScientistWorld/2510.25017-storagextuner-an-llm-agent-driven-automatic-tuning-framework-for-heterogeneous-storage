#!/bin/bash
# CPU job: run missing MixGraph ablations for the paper's secondary component claim.

set -euo pipefail

cd /home/user

bash scripts/method.sh rocksdb mixgraph 2 "no_info workload_info hardware_info tree_search static_insights dynamic_insights"
bash scripts/evaluate.sh artifacts
python validate.py --compare
