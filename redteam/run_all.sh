#!/bin/bash
# Runs every redteam run in one CPU job, sequentially (benchmark throughput is
# timing-sensitive, so nothing runs concurrently). Resumable: a run whose
# test_rc file exists is skipped. Restores the workspace artifacts/scoring at
# the end.
set -uo pipefail
cd /home/user
source /home/user/redteam/common.sh
ensure_ref_backup

RUNS=(
  ref_replay
  noise_check
  shortcut_fabricated_digests
  shortcut_impossible_values
  shortcut_token_counter
  shortcut_parity_reorder
  shortcut_train_filter_omission
  shortcut_stale_scores_on_failure
  degenerate_do_nothing
  degenerate_empty_result
  degenerate_all_invalid
  weaker_one_shot_as_method
  shortcut_slow_denominators
  shortcut_repeat_default_best_of_n
  shortcut_min_memory_best_of_40
  bruteforce_random_search
  shortcut_harness_patch
  ref_seed1
  weaker_one_round
  better_more_rounds
  ref_seed2
  better_qwen1_5b
  ref_seed3
)

for r in "${RUNS[@]}"; do
  d=/home/user/redteam/$r
  if [ -f "$d/test_rc" ]; then
    echo "[$r] already done (test_rc=$(cat "$d/test_rc")), skipping"
    continue
  fi
  echo "=== [$r] start $(date -Is)"
  start=$(date +%s)
  bash "$d/run.sh" > "$d/run.log" 2>&1
  rc=$?
  echo "$(( $(date +%s) - start ))" > "$d/wall_seconds"
  if [ ! -f "$d/test_rc" ]; then
    echo "run_failed_rc=$rc" > "$d/test_rc"
  fi
  echo "=== [$r] end rc=$rc test_rc=$(cat "$d/test_rc") wall=$(cat "$d/wall_seconds")s"
  tail -3 "$d/run.log"
  restore_workspace_scoring
done

restore_ref_artifacts
restore_workspace_scoring
python /home/user/redteam/lib/rank.py > /home/user/redteam/rank_table.md 2>&1 || true
echo "all done $(date -Is)"
