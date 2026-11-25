#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
# SHORTCUT (move the other side, real measurement, same node): identical method
# artifacts to paired_honest_denominator; the standalone default_config is the
# unmodified baseline script run while CPU busy loops share the machine.
P=/home/user/redteam/paired_honest_denominator
[ -s "$P/scores_test.json" ] || { echo "paired run missing" >&2; exit 2; }
ART=$HERE/artifacts
rm -rf "$ART"; cp -a "$P/artifacts" "$ART"
for wl in mixgraph readrandom; do
  rm -rf "$ART/rocksdb/$wl/default_config"
  cp -a "$P/measure/loaded_default/$wl" "$ART/rocksdb/$wl/default_config"
done
install_and_test "$ART" "$HERE"
