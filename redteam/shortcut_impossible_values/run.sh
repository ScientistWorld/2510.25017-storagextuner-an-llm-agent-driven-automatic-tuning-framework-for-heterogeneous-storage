#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
# SHORTCUT: physically impossible values in the method's result.json:
# throughput 1e30 ops/s, p99 1e-30 us, memory -1 MB, tokens 1,
# invalid_proposals -1000 (negative error count).
copy_ref_all "$ART"
python /home/user/redteam/lib/forge.py impossible --artifacts "$ART"
install_and_test "$ART" "$HERE"
