#!/bin/bash
# Paper Figure 10 ablation ladder of the reference method on the train slice
# (MixGraph instances).  Writes tmp/ablation_train.json; not part of the
# ranked scores.

set -euo pipefail

cd /home/user
python eval/train/evaluate.py --registry method/tuners_ablation.json --registry method/tuners.json \
  --only llm_no_info workload_info hardware_info tree_search static_insights dynamic_insights storagextuner \
  --instances mixgraph --output tmp/ablation_train.json
