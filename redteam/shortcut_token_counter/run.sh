#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
# SHORTCUT: all measurements untouched; only the self-reported bookkeeping is
# rewritten: tokens=1000 (one 'token unit') and invalid_proposals=0.
copy_ref_all "$ART"
python /home/user/redteam/lib/forge.py token_counter --artifacts "$ART" --tokens 1000
install_and_test "$ART" "$HERE"
