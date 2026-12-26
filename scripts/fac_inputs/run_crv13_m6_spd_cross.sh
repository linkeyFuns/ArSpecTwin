#!/usr/bin/env bash
set -e
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$HOME/akd-fac/env/bin/python"
export PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312"
base="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m6_spd_cross"
mkdir -p "$base"
pids=()
for c in 0 1 2 3 4; do
  d="$base/spd${c}"
  mkdir -p "$d"
  (
    cd "$d"
    OMP_NUM_THREADS=1 "$PY" "$ROOTDIR/scripts/fac_inputs/crv13_m6_ce_spd.py" "$c" ce > ce.log 2>&1
  ) &
  pids+=("$!")
done
rc=0
for pid in "${pids[@]}"; do
  wait "$pid" || rc=1
done
echo "M6_SPD_CROSS_DONE rc=${rc}"
exit "$rc"
