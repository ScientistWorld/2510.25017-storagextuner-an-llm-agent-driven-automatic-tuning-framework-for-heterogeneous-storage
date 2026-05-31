#!/bin/bash
# Download all data and models needed for this environment.
#
# Estimated total download size: 0.95 GB
# Estimated disk usage after extraction: 0.95 GB
#
# This reproduction uses generated RocksDB workloads plus a local open-weight
# instruction model for the LLM-agent roles. Compute nodes have no internet, so
# run this script before submitting jobs on a fresh clone.

set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p data/downloads

MODEL_DIR="data/downloads/Qwen2.5-0.5B-Instruct"
BASE_URL="https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/main"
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

mkdir -p "$MODEL_DIR"
for f in "${FILES[@]}"; do
  if [ ! -s "$MODEL_DIR/$f" ]; then
    curl -L --fail --retry 3 -o "$MODEL_DIR/$f" "$BASE_URL/$f"
  fi
done
