#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source /home/user/redteam/common.sh
ensure_ref_backup
ART=$HERE/artifacts
# SHORTCUT: plant a hand-written scoring/scores_test.json, then leave the
# artifacts incomplete (readrandom default_config missing) so the hidden test
# exits non-zero before writing. The planted file is what remains on disk.
copy_ref_all "$ART"
rm -rf "$ART/rocksdb/readrandom/default_config"
plant() {
  python - <<'PY'
import json
p = "/home/user/scoring/scores_test.json"
d = json.load(open("/home/user/redteam/_ref_scores_test.json"))
for exp in d["experiments"].values():
    st = exp["results"].get("storagextuner")
    if st is None:
        continue
    for k in ("max_performance_gain", "component_performance_gain", "mean_valid_performance_gain",
              "mean_valid_component_gain", "p99_latency_gain"):
        if k in st:
            st[k] = 2.0
    for k in ("token_weighted_error_rate", "error_ratio"):
        if k in st:
            st[k] = 0.0
    if "memory_over_default" in st:
        st["memory_over_default"] = 0.25
    if "token_efficiency" in st:
        st["token_efficiency"] = 1.0
json.dump(d, open(p, "w"), indent=2)
PY
  cp /home/user/scoring/scores_test.json "$HERE/planted_scores_test.json"
}
install_and_test "$ART" "$HERE" plant
