#!/usr/bin/env bash
set -e
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$HOME/akd-fac/env/bin/python"
export PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312"
export OMP_NUM_THREADS=1
pids=()
launch() {
  local kind="$1" a="$2" b="$3"
  local d script args cer
  if [ "$kind" = "fgp" ]; then
    d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m6_fg_internal/fg6_p${b}"
    script="$ROOTDIR/scripts/fac_inputs/crv13_m6_ce_fg_pair.py"
    args="$a $b ce"
    cer="$d/m6fgp${a}_${b}_ce.cer"
  else
    d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m6_fgspd/fg${a}_${b}"
    script="$ROOTDIR/scripts/fac_inputs/crv13_m6_ce_fgspd.py"
    args="$a $b ce"
    cer="$d/m6fgspd${a}_${b}_ce.cer"
  fi
  mkdir -p "$d"
  if [ -s "$cer" ]; then
    echo "SKIP $kind $a $b"
    return 0
  fi
  (
    cd "$d"
    "$PY" "$script" $args > ce.log 2>&1
  )
  echo "DONE $kind $a $b rc=$?"
}
for u in 7 8 9 10 11; do launch fgp 6 "$u" & pids+=("$!"); done
launch fgspd 0 0 &
pids+=("$!")
launch fgspd 5 0 &
pids+=("$!")
rc=0
for pid in "${pids[@]}"; do
  wait "$pid" || rc=1
done
echo "M6_MISSING_JOBS_DONE rc=${rc}"
exit "$rc"
