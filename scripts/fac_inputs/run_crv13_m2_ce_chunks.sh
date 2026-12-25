#!/usr/bin/env bash
set -e
for i in 0 1 2 3 4; do
  d="/mnt/d/Dev/Projects/ArSpecTwin/outputs/akd01-akd07/runs/crv13_m2_ce_chunks/c${i}"
  mkdir -p "$d"
  (
    cd "$d"
    OMP_NUM_THREADS=1 PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312" \
      "$HOME/akd-fac/env/bin/python" /mnt/d/Dev/Projects/ArSpecTwin/scripts/fac_inputs/crv13_m2_ce_full.py "$i" > ce.log 2>&1
  ) &
done
wait
echo CRV13_M2_CE_CHUNKS_DONE
