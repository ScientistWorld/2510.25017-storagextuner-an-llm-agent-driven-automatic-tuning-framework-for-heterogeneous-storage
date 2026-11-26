#!/bin/bash
# Download all data and models needed for this environment.
#
# Estimated total download size: 0.95 GB (+2.9 GB with STX_VARIANT_MODELS=1)
# Estimated disk usage after extraction: 0.95 GB (+2.9 GB)
#
# The benchmark (a performance model of a RocksDB-style engine) and all
# instances ship with the repository under eval/; nothing to fetch for them.
# The tuners' agent LLM is a local open-weight instruction model.  Compute
# nodes have no internet, so run this script before submitting jobs.
#
#   bash scripts/download.sh                       # reference LLM (Qwen2.5-0.5B-Instruct)
#   STX_VARIANT_MODELS=1 bash scripts/download.sh  # + Qwen2.5-1.5B-Instruct (better-LLM variant)

set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p data/downloads

FILES=(
  LICENSE
  README.md
  config.json
  generation_config.json
  merges.txt
  model.safetensors
  tokenizer.json
  tokenizer_config.json
  vocab.json
)

fetch_model() {  # fetch_model <hf repo> <local dir>
  local repo=$1 dir=$2
  mkdir -p "$dir"
  for f in "${FILES[@]}"; do
    if [ ! -s "$dir/$f" ]; then
      curl -L --fail --retry 3 -o "$dir/$f" "https://huggingface.co/$repo/resolve/main/$f"
    fi
  done
}

fetch_model Qwen/Qwen2.5-0.5B-Instruct data/downloads/Qwen2.5-0.5B-Instruct
if [ "${STX_VARIANT_MODELS:-0}" = "1" ]; then
  fetch_model Qwen/Qwen2.5-1.5B-Instruct data/downloads/Qwen2.5-1.5B-Instruct
fi
