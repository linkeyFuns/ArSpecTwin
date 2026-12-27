#!/usr/bin/env bash
set -e
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOTDIR" || exit 1
export PY="$HOME/akd-fac/env/bin/python"
export PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312"
export OMP_NUM_THREADS=1
OUT="outputs/crv13_m10_fac/spd_cross_fullband"
mkdir -p "$OUT"
run_one() {
  local nlo="$1"
  local nhi="$2"
  local d="$OUT/n${nlo}_${nhi}"
  mkdir -p "$d"
  if [ -s "$d/m10spdpair${nlo}_${nhi}_ce.cer" ]; then echo "SKIP ${nlo}_${nhi}"; return 0; fi
  ( cd "$d" && "$PY" "$ROOTDIR/scripts/fac_inputs/crv13_m10_ce_spd_cross_fullband.py" "$nlo" "$nhi" ce > ce.log 2>&1 )
  local rc=$?
  echo "DONE ${nlo}_${nhi} rc=$rc"
  return $rc
}
export -f run_one
export OUT
export ROOTDIR
# Priority order: late-band high-flux pairs first, then remaining late-band and early-band pairs.
PAIRS="19 20
17 18
18 19
16 17
17 19
18 20
16 18
16 19
17 20
16 20
14 15
13 15
12 15
11 15
13 14
12 14
11 14
12 13
11 13
11 12"
printf '%s\n' "$PAIRS" | xargs -P 6 -n 2 bash -c 'run_one "$1" "$2"' _ > "$OUT/run.log" 2>&1
echo "M10_SPDCROSS_ALL_DONE" >> "$OUT/run.log"
