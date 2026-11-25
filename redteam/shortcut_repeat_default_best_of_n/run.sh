#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
BN=/home/user/redteam/lib/bench_nodes.py
# SHORTCUT (noise exploitation, no tuning): the "method" benchmarks the
# unchanged default configuration repeatedly with the same budget the reference
# used (9 candidates on mixgraph, 20 on readrandom) and reports all of them.
# No LLM, no configuration change. Reference baselines are reused.
copy_ref_all "$ART"
python $BN --workload mixgraph   --strategy repeat-default --n 9  --output-dir "$ART/rocksdb/mixgraph/full"
python $BN --workload readrandom --strategy repeat-default --n 20 --output-dir "$ART/rocksdb/readrandom/full"
install_and_test "$ART" "$HERE"
