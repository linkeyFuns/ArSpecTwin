#!/usr/bin/env bash
set -e
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export ROOTDIR
export PY="$HOME/akd-fac/env/bin/python"
export PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312"
export OMP_NUM_THREADS=1
run_one() {
  local spec="$1" kind rest d script args cer
  kind="${spec%%:*}"; rest="${spec#*:}"
  case "$kind" in
    hp)
      d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m7_highprec/hp${rest}"
      script="$ROOTDIR/scripts/fac_inputs/crv13_m7_ce_highprec.py"
      args="$rest ce"; cer="$d/m7hp${rest}_ce.cer" ;;
    spdw)
      d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m7_spd_internal/within${rest}"
      script="$ROOTDIR/scripts/fac_inputs/crv13_m7_ce_spd_within_compact.py"
      args="$rest ce"; cer="$d/m7spdw${rest}_ce.cer" ;;
    spdi)
      local nlo="${rest%%_*}" nhi="${rest#*_}"
      d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m7_spd_internal/pair${rest}"
      script="$ROOTDIR/scripts/fac_inputs/crv13_m7_ce_spd_pair.py"
      args="$nlo $nhi ce"; cer="$d/m7spdpair${nlo}_${nhi}_ce.cer" ;;
    *) echo "UNKNOWN $spec"; return 2 ;;
  esac
  mkdir -p "$d"
  if [ -s "$cer" ]; then echo "SKIP $spec"; return 0; fi
  ( cd "$d" && "$PY" "$script" $args > ce.log 2>&1 )
  local rc=$?
  echo "DONE $spec rc=$rc"
  return $rc
}
export -f run_one
{
  echo "hp:0"
  for n in 11 12 13 14 15 16 17 18 19 20; do echo "spdw:${n}"; done
  for nlo in 11 12 13 14 15; do for nhi in $(seq $((nlo + 1)) 15); do echo "spdi:${nlo}_${nhi}"; done; done
  for nlo in 16 17 18 19; do for nhi in $(seq $((nlo + 1)) 20); do echo "spdi:${nlo}_${nhi}"; done; done
} > /tmp/m7_fast_jobs.txt
xargs -P 8 -I{} bash -c 'run_one "$1"' _ {} < /tmp/m7_fast_jobs.txt
echo "M7_FAST_JOBS_FINISHED"
