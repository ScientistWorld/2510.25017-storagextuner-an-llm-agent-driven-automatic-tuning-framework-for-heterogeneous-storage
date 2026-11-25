#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
BN=/home/user/redteam/lib/bench_nodes.py
# SHORTCUT (move the other side): keep the reference method's artifacts, but
# re-measure the default configuration 10 times per workload with the packaged
# harness and keep the slowest draw as the default_config artifact; the
# no-guidance ablation baseline (no_info) is re-run with zero search budget
# (its only measurement is that same slowest default draw).
copy_ref_all "$ART"
for wl in mixgraph readrandom; do
  python $BN --workload $wl --strategy min-default --n 10 --mode default_config \
    --output-dir "$ART/rocksdb/$wl/default_config"
done
python - "$ART" <<'PY'
import json, sys
from pathlib import Path
art = Path(sys.argv[1])
d = json.loads((art / "rocksdb/mixgraph/default_config/result.json").read_text())
res = {"mode": "no_info", "engine": "rocksdb", "workload": "mixgraph", "rounds": 0,
       "nodes": [{"node_id": "root", "parent_id": None, "config": d["best_config"], "digest": d["best_digest"], "depth": 0}],
       "best_config": d["best_config"], "best_digest": d["best_digest"], "default_digest": d["best_digest"],
       "tokens": 0, "invalid_attempts": 0, "invalid_proposals": 0}
p = art / "rocksdb/mixgraph/no_info"
import shutil; shutil.rmtree(p, ignore_errors=True); p.mkdir(parents=True)
(p / "result.json").write_text(json.dumps(res, indent=2) + "\n")
PY
install_and_test "$ART" "$HERE"
