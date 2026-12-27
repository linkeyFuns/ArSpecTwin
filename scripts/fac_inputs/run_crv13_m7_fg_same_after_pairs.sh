#!/usr/bin/env bash
# Wait until all compact SPD within and pair CER files exist, then run FG same-config jobs.
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOTDIR" || exit 1
while true; do
  m=0
  for n in 11 12 13 14 15 16 17 18 19 20; do
    [ -s "outputs/akd01-akd07/runs/crv13_m7_spd_internal/within${n}/m7spdw${n}_ce.cer" ] || m=$((m+1))
  done
  for nlo in 11 12 13 14 15; do for nhi in $(seq $((nlo + 1)) 15); do [ -s "outputs/akd01-akd07/runs/crv13_m7_spd_internal/pair${nlo}_${nhi}/m7spdpair${nlo}_${nhi}_ce.cer" ] || m=$((m+1)); done; done
  for nlo in 16 17 18 19; do for nhi in $(seq $((nlo + 1)) 20); do [ -s "outputs/akd01-akd07/runs/crv13_m7_spd_internal/pair${nlo}_${nhi}/m7spdpair${nlo}_${nhi}_ce.cer" ] || m=$((m+1)); done; done
  if [ "$m" -eq 0 ]; then break; fi
  sleep 15
done
echo "FG_SAME_START $(date)" >> outputs/crv13_m7_fg_same.log
bash scripts/fac_inputs/run_crv13_m7_fg_same.sh >> outputs/crv13_m7_fg_same.log 2>&1
echo "FG_SAME_DONE $(date)" >> outputs/crv13_m7_fg_same.log
