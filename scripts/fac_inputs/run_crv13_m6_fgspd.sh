#!/usr/bin/env bash
set -e
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$HOME/akd-fac/env/bin/python"
export PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312"
base="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m6_fgspd"
mkdir -p "$base"
pids=()
# top four HI_FG configurations by missing outgoing flux: g5(4), h6(9), f6(0), g6(5); both SPD groups
for fg in 4 9 0 5; do
  for g in 0 1; do
    d="$base/fg${fg}_${g}"
    mkdir -p "$d"
    (
      cd "$d"
      OMP_NUM_THREADS=1 "$PY" "$ROOTDIR/scripts/fac_inputs/crv13_m6_ce_fgspd.py" "$fg" "$g" ce > ce.log 2>&1
    ) &
    pids+=("$!")
  done
done
rc=0
for pid in "${pids[@]}"; do
  wait "$pid" || rc=1
done
echo "M6_FGSPD_DONE rc=${rc}"
exit "$rc"
