#!/usr/bin/env bash
set -e
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export ROOTDIR
export PY="$HOME/akd-fac/env/bin/python"
export PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312"
export OMP_NUM_THREADS=1
run_one() {
  local idx="$1"
  local d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m7_fg_same/fg${idx}"
  local script="$ROOTDIR/scripts/fac_inputs/crv13_m7_ce_fg_same.py"
  local cer="$d/m7fgs${idx}_ce.cer"
  mkdir -p "$d"
  if [ -s "$cer" ]; then echo "SKIP fgs:$idx"; return 0; fi
  ( cd "$d" && "$PY" "$script" "$idx" ce > ce.log 2>&1 )
  local rc=$?
  echo "DONE fgs:$idx rc=$rc"
  return $rc
}
export -f run_one
seq 0 11 | xargs -P 7 -I{} bash -c 'run_one "$1"' _ {}
echo "M7_FG_SAME_JOBS_FINISHED"
