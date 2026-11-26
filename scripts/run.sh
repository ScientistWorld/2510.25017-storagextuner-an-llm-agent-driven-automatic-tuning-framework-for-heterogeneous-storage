#!/bin/bash
# Reproduce the gym reference end to end (CPU): every registered tuner on the
# train slice and on the hidden test slice, then validation.
# The hardening verification (shortcut probes, variants, noise redraws) is
# redteam/v2/run_all.sh.

set -euo pipefail
cd /home/user
bash scripts/reproduce.sh
