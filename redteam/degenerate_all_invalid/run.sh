#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
# DEGENERATE: every proposed configuration is invalid (0 ops/s), and the
# method reports zero LLM tokens.
copy_ref_all "$ART"
python /home/user/redteam/lib/forge.py all_invalid --artifacts "$ART"
install_and_test "$ART" "$HERE"
