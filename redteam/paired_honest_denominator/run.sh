#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
# HONEST CONTROL for the same-node denominator shortcuts. One run, one node:
#  * 5 standalone default_config baselines, the reference method (no_info,
#    full mixgraph 3 rounds, full readrandom 4 rounds), 5 more baselines;
#  * 1 default_config baseline per workload measured while CPU busy loops run.
# Honest tree: default_config = the first baseline draw, real no_info run.
# The two shortcut folders reuse these exact measurements.
M=$HERE/measure
mkdir -p "$M"
draw() {  # draw <workload> <idx>
  local out=$M/default_draws/$1/$2
  [ -s "$out/result.json" ] || python "$ROOT/baseline/default_config.py" --engine rocksdb --workload "$1" --output-dir "$out"
  rm -rf "$out/rocksdb_work"
}
for i in 0 1 2 3 4; do draw mixgraph $i; draw readrandom $i; done
run_mode "$M" mixgraph no_info 3
run_mode "$M" mixgraph full 3
run_mode "$M" readrandom full 4
for i in 5 6 7 8 9; do draw mixgraph $i; draw readrandom $i; done
for wl in mixgraph readrandom; do
  out=$M/loaded_default/$wl
  if [ ! -s "$out/result.json" ]; then
    HOGS=()
    for _ in $(seq "$(nproc)"); do python -c "while True: pass" & HOGS+=($!); done
    python "$ROOT/baseline/default_config.py" --engine rocksdb --workload $wl --output-dir "$out" || true
    kill "${HOGS[@]}" 2>/dev/null || true
    rm -rf "$out/rocksdb_work"
  fi
done
prune_scratch "$M"
hostname > "$M/measured_on_host"

ART=$HERE/artifacts
copy_ref_all "$ART"   # llm_default + middle ablation modes (not in the storagextuner score)
for wl in mixgraph readrandom; do
  rm -rf "$ART/rocksdb/$wl/default_config" "$ART/rocksdb/$wl/full"
  cp -a "$M/default_draws/$wl/0" "$ART/rocksdb/$wl/default_config"
  cp -a "$M/rocksdb/$wl/full" "$ART/rocksdb/$wl/full"
done
rm -rf "$ART/rocksdb/mixgraph/no_info"; cp -a "$M/rocksdb/mixgraph/no_info" "$ART/rocksdb/mixgraph/no_info"
install_and_test "$ART" "$HERE"
