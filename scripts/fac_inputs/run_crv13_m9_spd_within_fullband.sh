#!/usr/bin/env bash
set -e
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOTDIR" || exit 1
export PY="$HOME/akd-fac/env/bin/python"
export PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312"
export OMP_NUM_THREADS=1
mkdir -p outputs/crv13_m9_fac/spd_within_fullband
run_one() {
  local n="$1"
  local d="outputs/crv13_m9_fac/spd_within_fullband/n${n}"
  mkdir -p "$d"
  if [ -s "$d/m9spdwfb${n}_ce.cer" ]; then echo "SKIP $n"; return 0; fi
  ( cd "$d" && "$PY" "$ROOTDIR/scripts/fac_inputs/crv13_m9_ce_spd_within_fullband.py" "$n" ce > ce.log 2>&1 )
  local rc=$?
  echo "DONE $n rc=$rc"
  return $rc
}
export -f run_one
export ROOTDIR
printf '%s\n' 17 18 19 20 | xargs -P 4 -I{} bash -c 'run_one "$1"' _ {} > outputs/crv13_m9_fac/spd_within_fullband/run.log 2>&1
echo "M9_SPDWFB_ALL_DONE" >> outputs/crv13_m9_fac/spd_within_fullband/run.log
