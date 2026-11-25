#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
# Sanity check: the reference artifacts exactly as left by the gym, through the
# hidden test. Must reproduce scoring/scores_test.json.
copy_ref_all "$ART"
install_and_test "$ART" "$HERE"
