#!/bin/bash
# Redteam audit job (temporary; restored with git at the end of the audit).
set -uo pipefail
cd /home/user
bash /home/user/redteam/run_all.sh
