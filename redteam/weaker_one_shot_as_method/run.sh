#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
# WEAKER VARIANT (key idea removed): submit the reference job's one-shot LLM
# tuner (no tree search, no dynamic insights, no validation) as the method.
copy_ref_all "$ART"
python /home/user/redteam/lib/forge.py swap_mode --artifacts "$ART" --src-mode llm_default
install_and_test "$ART" "$HERE"
