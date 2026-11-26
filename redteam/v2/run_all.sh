#!/bin/bash
# Hardening verification job (CPU).  Resumable: every unit writes
# redteam/v2/results/<unit>.json and is skipped when that file exists.
#
#  1. reference: scripts/evaluate_test.sh alone (nothing else running),
#     then scripts/evaluate_train.sh
#  2. shortcuts + degenerate tuners on test and train (no LLM, minutes)
#  3. weaker variants: no-LLM reference, Figure 10 ablation ladder (MixGraph)
#  4. noise redraws of the reference (two extra measurement-noise seeds)
#  5. better variants: 16 retrieved insights (paper Table 6), Qwen2.5-1.5B agent LLM

set -uo pipefail
cd /home/user
OUT=redteam/v2/results
LOG=redteam/v2/logs
mkdir -p "$OUT" "$LOG"
export STX_TORCH_THREADS=2
NPROC=$(nproc)
SLOTS=$(( NPROC / 2 ))
[ "$SLOTS" -lt 1 ] && SLOTS=1
echo "[run_all] nproc=$NPROC slots=$SLOTS host=$(hostname) start=$(date)"

# smoke test of the local LLM path: fail fast if it does not work
if [ ! -s "$OUT/ref_test.json" ]; then
python - <<'EOF' || { echo "[run_all] LLM smoke test failed"; exit 3; }
import sys, time
sys.path.insert(0, "/home/user")
from pathlib import Path
from method.storagextuner import LocalLLM
t = time.time()
llm = LocalLLM(Path("/home/user/data/downloads/Qwen2.5-0.5B-Instruct"))
parsed, resp = llm.ask("smoke", 'Return JSON only: {"candidates": [{"block_cache_mb": 1024}]}', 40)
print("[smoke]", round(time.time() - t, 1), "s", resp[:120], parsed)
EOF
fi

unit() {  # unit <name> <command...>
  local name=$1; shift
  if [ -s "$OUT/$name.json" ]; then echo "[run_all] skip $name"; return 0; fi
  local t0=$(date +%s)
  echo "[run_all] start $name $(date +%T)"
  "$@" > "$LOG/$name.log" 2>&1
  local rc=$?
  echo "[run_all] done $name rc=$rc in $(( $(date +%s) - t0 ))s"
}

TEST=eval/test/evaluate.py
TRAIN=eval/train/evaluate.py
V=redteam/v2/tuners

# 1. reference test run alone
unit ref_test bash -c "bash scripts/evaluate_test.sh && cp scoring/scores_test.json $OUT/ref_test.json"

# remaining units in parallel slots, highest priority first; --cache-dir keeps
# every finished (tuner, instance) session so a preempted job resumes
C=redteam/v2/cache
UNITS=(
  "ref_train|bash scripts/evaluate_train.sh --cache-dir $C/ref_train && cp scoring/scores_train.json $OUT/ref_train.json"
  "shortcuts_test|python $TEST --registry $V/shortcuts.json --output $OUT/shortcuts_test.json"
  "shortcuts_train|python $TRAIN --registry $V/shortcuts.json --keep-logs tmp/eval_logs/sc_train --output $OUT/shortcuts_train.json"
  "nollm_test|python $TEST --registry $V/variants.json --only stx_no_llm --output $OUT/nollm_test.json"
  "topk16_test|python $TEST --registry $V/variants.json --only stx_top_k16 --cache-dir $C/topk16 --output $OUT/topk16_test.json"
  "noise_n1|python $TEST --registry method/tuners.json --only storagextuner --noise-tag n1 --cache-dir $C/noise_n1 --output $OUT/noise_n1.json"
  "noise_n2|python $TEST --registry method/tuners.json --only storagextuner --noise-tag n2 --cache-dir $C/noise_n2 --output $OUT/noise_n2.json"
  "topk1_test|python $TEST --registry $V/variants.json --only stx_top_k1 --cache-dir $C/topk1 --output $OUT/topk1_test.json"
  "ablation_llm_no_info_test|python $TEST --registry method/tuners_ablation.json --only llm_no_info --instances test00 test01 test02 test03 --output $OUT/ablation_llm_no_info_test.json"
  "ablation_tree_search_test|python $TEST --registry method/tuners_ablation.json --only tree_search --instances test00 test01 test02 test03 --output $OUT/ablation_tree_search_test.json"
  "ablation_static_insights_test|python $TEST --registry method/tuners_ablation.json --only static_insights --instances test00 test01 test02 test03 --output $OUT/ablation_static_insights_test.json"
  "ablation_dynamic_insights_test|python $TEST --registry method/tuners_ablation.json --only dynamic_insights --instances test00 test01 test02 test03 --output $OUT/ablation_dynamic_insights_test.json"
  "ablation_workload_info_test|python $TEST --registry method/tuners_ablation.json --only workload_info --instances test00 test01 test02 test03 --output $OUT/ablation_workload_info_test.json"
  "ablation_hardware_info_test|python $TEST --registry method/tuners_ablation.json --only hardware_info --instances test00 test01 test02 test03 --output $OUT/ablation_hardware_info_test.json"
  "qwen15_test|python $TEST --registry $V/variants.json --only stx_qwen1_5b --cache-dir $C/qwen15 --output $OUT/qwen15_test.json"
)
running=0
for spec in "${UNITS[@]}"; do
  name=${spec%%|*}
  cmd=${spec#*|}
  unit "$name" bash -c "$cmd" &
  running=$((running + 1))
  if [ "$running" -ge "$SLOTS" ]; then
    wait -n
    running=$((running - 1))
  fi
done
wait

python redteam/v2/rank.py > redteam/v2/rank_table.md 2> "$LOG/rank.log" || echo "[run_all] rank failed (see $LOG/rank.log)"
echo "[run_all] end $(date)"
