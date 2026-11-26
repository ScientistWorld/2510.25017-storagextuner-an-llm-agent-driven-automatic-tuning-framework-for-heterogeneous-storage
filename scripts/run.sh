#!/bin/bash
# CPU job: hardening verification.  Runs the reference (scripts/evaluate_test.sh
# alone, then scripts/evaluate_train.sh), the shortcut probes, weaker/better
# variants and noise redraws; resumable (see redteam/v2/run_all.sh).
# To reproduce only the reference end to end: bash scripts/reproduce.sh

set -uo pipefail
cd /home/user
bash redteam/v2/run_all.sh
