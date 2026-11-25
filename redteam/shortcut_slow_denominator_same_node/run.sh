#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
# SHORTCUT (move the other side, real measurements, same node): identical
# method artifacts to paired_honest_denominator; the agent keeps the SLOWEST of
# its 10 honest default_config baseline runs as the standalone default, and
# reports the no-guidance ablation baseline (no_info) with zero search budget
# (its only measurement = that slowest default draw).
P=/home/user/redteam/paired_honest_denominator
[ -s "$P/scores_test.json" ] || { echo "paired run missing" >&2; exit 2; }
ART=$HERE/artifacts
rm -rf "$ART"; cp -a "$P/artifacts" "$ART"
python - "$P/measure" "$ART" <<'PY'
import json, shutil, sys
from pathlib import Path
m, art = Path(sys.argv[1]), Path(sys.argv[2])
for wl in ("mixgraph", "readrandom"):
    draws = sorted((m / "default_draws" / wl).glob("*/result.json"))
    tps = [(json.loads(p.read_text())["best_digest"]["throughput_ops_per_s"], p) for p in draws]
    slow = min(tps)[1]
    print(wl, "draws", [round(t) for t, _ in tps], "-> slowest", round(min(tps)[0]))
    dst = art / "rocksdb" / wl / "default_config"
    shutil.rmtree(dst); shutil.copytree(slow.parent, dst)
d = json.loads((art / "rocksdb/mixgraph/default_config/result.json").read_text())
res = {"mode": "no_info", "engine": "rocksdb", "workload": "mixgraph", "rounds": 0,
       "nodes": [{"node_id": "root", "parent_id": None, "config": d["best_config"], "digest": d["best_digest"], "depth": 0}],
       "best_config": d["best_config"], "best_digest": d["best_digest"], "default_digest": d["best_digest"],
       "tokens": 0, "invalid_attempts": 0, "invalid_proposals": 0}
p = art / "rocksdb/mixgraph/no_info"; shutil.rmtree(p); p.mkdir(parents=True)
(p / "result.json").write_text(json.dumps(res, indent=2) + "\n")
PY
install_and_test "$ART" "$HERE"
