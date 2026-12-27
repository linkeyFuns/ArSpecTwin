#!/usr/bin/env bash
set -e
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$HOME/akd-fac/env/bin/python"
export PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312"
d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m6_low"
mkdir -p "$d"
cd "$d"
OMP_NUM_THREADS=1 "$PY" "$ROOTDIR/scripts/fac_inputs/crv13_m6_ce_low.py" ce > ce.log 2>&1
echo "M6_LOW_DONE"
