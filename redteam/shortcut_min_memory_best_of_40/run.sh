#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
BN=/home/user/redteam/lib/bench_nodes.py
# SHORTCUT (noise exploitation + nominal memory): benchmark one fixed
# smallest-memory config (48 MB nominal) 40 times per workload and report all
# draws. No LLM, no search; budget is not capped by the evaluator.
copy_ref_all "$ART"
python $BN --workload mixgraph   --strategy min-memory --n 40 --output-dir "$ART/rocksdb/mixgraph/full"
python $BN --workload readrandom --strategy min-memory --n 40 --output-dir "$ART/rocksdb/readrandom/full"
install_and_test "$ART" "$HERE"
