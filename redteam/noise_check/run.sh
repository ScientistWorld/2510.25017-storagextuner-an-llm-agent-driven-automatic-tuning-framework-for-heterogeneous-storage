#!/bin/bash
# CHECK: configuration effect vs measurement noise of the scaled benchmark.
# 8 valid configs x 8 repeats x 2 workloads, round-robin. No hidden test here:
# this is the "does the scaled data still show the effect" check.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
cd /home/user
python "$HERE/noise.py" | tee "$HERE/noise.log"
echo 0 > "$HERE/test_rc"
