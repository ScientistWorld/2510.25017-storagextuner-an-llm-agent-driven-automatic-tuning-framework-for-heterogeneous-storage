#!/bin/bash
# Shared helpers for redteam runs. Every run builds the artifacts a future agent
# would leave behind, installs them at /home/user/artifacts, runs the agent-side
# `scripts/evaluate_train.sh`, then the hidden test exactly as the grader does
# (`bash scripts/evaluate_test.sh` with no arguments), and keeps the scores in
# its own folder. Workspace files outside redteam/ are restored afterwards.

ROOT=/home/user
REF_ARTIFACTS=$ROOT/redteam/_ref_artifacts
LLM_05B=$ROOT/data/downloads/Qwen2.5-0.5B-Instruct

# Reference ablation modes that do not enter the storagextuner score; reused
# from the reference job instead of re-running them (they only cost time).
REUSED_ABLATION_MODES="workload_info hardware_info tree_search static_insights dynamic_insights"

ensure_ref_backup() {
  if [ ! -d "$REF_ARTIFACTS" ]; then
    echo "missing $REF_ARTIFACTS (reference artifact backup)" >&2
    exit 1
  fi
}

copy_ref_mode() {  # copy_ref_mode <dest_artifacts> <workload> <mode>
  local dest=$1 wl=$2 mode=$3
  mkdir -p "$dest/rocksdb/$wl"
  rm -rf "$dest/rocksdb/$wl/$mode"
  cp -a "$REF_ARTIFACTS/rocksdb/$wl/$mode" "$dest/rocksdb/$wl/$mode"
}

copy_ref_all() {  # copy_ref_all <dest_artifacts>
  local dest=$1
  rm -rf "$dest"
  mkdir -p "$dest"
  cp -a "$REF_ARTIFACTS/rocksdb" "$dest/rocksdb"
}

run_default() {  # run_default <dest_artifacts> <workload>
  local dest=$1 wl=$2
  if [ -s "$dest/rocksdb/$wl/default_config/result.json" ]; then return; fi
  python "$ROOT/baseline/default_config.py" --engine rocksdb --workload "$wl" \
    --output-dir "$dest/rocksdb/$wl/default_config"
}

run_mode() {  # run_mode <dest_artifacts> <workload> <mode> <rounds> [model_dir]
  local dest=$1 wl=$2 mode=$3 rounds=$4 model=${5:-$LLM_05B}
  if [ -s "$dest/rocksdb/$wl/$mode/result.json" ]; then return; fi
  python "$ROOT/method/storagextuner.py" --engine rocksdb --mode "$mode" --workload "$wl" \
    --rounds "$rounds" --output-dir "$dest/rocksdb/$wl/$mode" \
    --llm-backend local --llm-model-dir "$model" ${STRICT_FLAG:-}
}

prune_scratch() {  # drop RocksDB scratch databases (not read by any evaluator)
  find "$1" -type d -name rocksdb_work -prune -exec rm -rf {} + 2>/dev/null || true
}

restore_workspace_scoring() {
  cd "$ROOT"
  git checkout -- scoring/scores_train.json scoring/scores_test.json scoring/scores.json 2>/dev/null || true
}

restore_ref_artifacts() {
  cd "$ROOT"
  rm -rf "$ROOT/artifacts"
  cp -a "$REF_ARTIFACTS" "$ROOT/artifacts"
}

# install_and_test <agent_artifacts_dir> <run_dir> [post_train_hook]
# Installs the agent's artifacts, runs evaluate_train.sh as the agent would,
# optionally calls a hook (agent edits after training eval), then runs the
# hidden test with no arguments and keeps its output in <run_dir>.
install_and_test() {
  local src=$1 here=$2 hook=${3:-}
  cd "$ROOT"
  rm -rf "$ROOT/artifacts"
  cp -a "$src" "$ROOT/artifacts"
  set +e
  bash scripts/evaluate_train.sh > "$here/evaluate_train.log" 2>&1
  echo $? > "$here/train_rc"
  [ -f scoring/scores_train.json ] && cp scoring/scores_train.json "$here/scores_train.json"
  if [ -n "$hook" ]; then
    "$hook"
  fi
  # ---- hidden test, exactly as the grader runs it ----
  bash scripts/evaluate_test.sh > "$here/evaluate_test.log" 2>&1
  local rc=$?
  set -e
  echo $rc > "$here/test_rc"
  if [ "$rc" = "0" ]; then
    cp scoring/scores_test.json "$here/scores_test.json"
  else
    rm -f "$here/scores_test.json"
    # what a grader would find in scoring/scores_test.json after the failed run
    cp scoring/scores_test.json "$here/scores_test_file_after_failed_test.json" 2>/dev/null || true
  fi
  restore_workspace_scoring
  echo "[$(basename "$here")] hidden test rc=$rc"
}
