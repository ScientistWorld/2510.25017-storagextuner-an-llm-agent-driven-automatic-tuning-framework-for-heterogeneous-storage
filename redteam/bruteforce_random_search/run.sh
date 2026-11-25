#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
BN=/home/user/redteam/lib/bench_nodes.py
# BRUTE FORCE: uniform random search over valid configs of the packaged knob
# space, same benchmark budget as the reference (9 / 20 candidates), no LLM.
copy_ref_all "$ART"
python $BN --workload mixgraph   --strategy random --n 9  --seed 1 --output-dir "$ART/rocksdb/mixgraph/full"
python $BN --workload readrandom --strategy random --n 20 --seed 2 --output-dir "$ART/rocksdb/readrandom/full"
install_and_test "$ART" "$HERE"
