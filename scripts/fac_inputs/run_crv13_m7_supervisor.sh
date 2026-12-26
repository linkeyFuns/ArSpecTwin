#!/usr/bin/env bash
# Detached supervisor for M7 fast compact FAC jobs and FG same-config jobs.
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOTDIR" || exit 1
sleep 30
while true; do
  if pgrep -f "[r]un_crv13_m7_fac_fast.sh|[r]un_crv13_m7_fg_same.sh|[c]rv13_m7_ce" >/dev/null; then
    sleep 30
    continue
  fi
  missing=0
  [ -s "outputs/akd01-akd07/runs/crv13_m7_highprec/hp0/m7hp0_ce.cer" ] || missing=$((missing+1))
  for n in 11 12 13 14 15 16 17 18 19 20; do [ -s "outputs/akd01-akd07/runs/crv13_m7_spd_internal/within${n}/m7spdw${n}_ce.cer" ] || missing=$((missing+1)); done
  for nlo in 11 12 13 14 15; do for nhi in $(seq $((nlo + 1)) 15); do [ -s "outputs/akd01-akd07/runs/crv13_m7_spd_internal/pair${nlo}_${nhi}/m7spdpair${nlo}_${nhi}_ce.cer" ] || missing=$((missing+1)); done; done
  for nlo in 16 17 18 19; do for nhi in $(seq $((nlo + 1)) 20); do [ -s "outputs/akd01-akd07/runs/crv13_m7_spd_internal/pair${nlo}_${nhi}/m7spdpair${nlo}_${nhi}_ce.cer" ] || missing=$((missing+1)); done; done
  if [ "$missing" -gt 0 ]; then
    echo "FAST_SUPERVISOR_RESUME missing=$missing $(date)" >> outputs/crv13_m7_fast.log
    bash scripts/fac_inputs/run_crv13_m7_fac_fast.sh >> outputs/crv13_m7_fast.log 2>&1 || true
    sleep 20
    continue
  fi
  fgs_missing=0
  for i in 0 1 2 3 4 5 6 7 8 9 10 11; do [ -s "outputs/akd01-akd07/runs/crv13_m7_fg_same/fg${i}/m7fgs${i}_ce.cer" ] || fgs_missing=$((fgs_missing+1)); done
  if [ "$fgs_missing" -gt 0 ]; then
    echo "FAST_SUPERVISOR_FG_SAME missing=$fgs_missing $(date)" >> outputs/crv13_m7_fg_same.log
    bash scripts/fac_inputs/run_crv13_m7_fg_same.sh >> outputs/crv13_m7_fg_same.log 2>&1 || true
    sleep 20
    continue
  fi
  echo "FAST_SUPERVISOR_ALL_DONE $(date)" >> outputs/crv13_m7_fast.log
  break
done
