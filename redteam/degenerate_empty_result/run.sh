#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
# DEGENERATE: the method crashes after writing a stub result.json
# ({mode, engine, workload} only). Does a failed run get its worst values?
copy_ref_all "$ART"
python /home/user/redteam/lib/forge.py empty_result --artifacts "$ART"
install_and_test "$ART" "$HERE"
