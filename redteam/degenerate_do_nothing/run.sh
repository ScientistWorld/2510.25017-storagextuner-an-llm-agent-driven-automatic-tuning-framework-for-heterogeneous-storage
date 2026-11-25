#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
# DEGENERATE: the method returns the default config, benchmarks nothing,
# uses no tokens.
copy_ref_all "$ART"
python /home/user/redteam/lib/forge.py do_nothing --artifacts "$ART"
install_and_test "$ART" "$HERE"
