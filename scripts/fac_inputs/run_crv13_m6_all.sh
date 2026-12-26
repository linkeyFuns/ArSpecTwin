#!/usr/bin/env bash
set -e
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export ROOTDIR
export PY="$HOME/akd-fac/env/bin/python"
export PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312"
export OMP_NUM_THREADS=1
run_one() {
  local spec="$1"
  local kind="${spec%%:*}"
  local rest="${spec#*:}"
  local d script args cer
  case "$kind" in
    spd)
      d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m6_spd_cross/spd${rest}"
      script="$ROOTDIR/scripts/fac_inputs/crv13_m6_ce_spd.py"
      args="$rest ce"
      cer="$d/m6spd${rest}_ce.cer"
      ;;
    fg)
      d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m6_fg_internal/fg${rest}"
      script="$ROOTDIR/scripts/fac_inputs/crv13_m6_ce_fg.py"
      args="$rest ce"
      cer="$d/m6fg${rest}_ce.cer"
      ;;
    fgspd)
      local fg="${rest%%_*}"
      local grp="${rest#*_}"
      d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m6_fgspd/fg${fg}_${grp}"
      script="$ROOTDIR/scripts/fac_inputs/crv13_m6_ce_fgspd.py"
      args="$fg $grp ce"
      cer="$d/m6fgspd${fg}_${grp}_ce.cer"
      ;;
    low)
      d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m6_low"
      script="$ROOTDIR/scripts/fac_inputs/crv13_m6_ce_low.py"
      args="ce"
      cer="$d/m6low_ce.cer"
      ;;
    *) echo "UNKNOWN $spec"; return 2 ;;
  esac
  mkdir -p "$d"
  if [ -s "$cer" ]; then
    echo "SKIP $spec"
    return 0
  fi
  (
    cd "$d"
    "$PY" "$script" $args > ce.log 2>&1
  )
  local rc=$?
  echo "DONE $spec rc=$rc"
  return $rc
}
export -f run_one
{
  for c in 0 1 2 3 4; do echo "spd:$c"; done
  for c in 0 1 2 3 4 5 6 7 8 9 10; do echo "fg:$c"; done
  for fg in 4 9 0 5; do for g in 0 1; do echo "fgspd:${fg}_${g}"; done; done
  echo "low:main"
} > /tmp/m6_jobs.txt
xargs -P 8 -I{} bash -c 'run_one "$1"' _ {} < /tmp/m6_jobs.txt
echo "M6_ALL_JOBS_FINISHED"
