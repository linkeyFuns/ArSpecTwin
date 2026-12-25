#!/usr/bin/env bash
set -e
for i in 0 1 2 3 4; do
  d="/mnt/d/Dev/Projects/ArSpecTwin/outputs/akd01-akd07/runs/crv13_spd_chunks/c${i}"
  mkdir -p "$d"
  (
    cd "$d"
    PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312" \
      "$HOME/akd-fac/env/bin/python" /mnt/d/Dev/Projects/ArSpecTwin/scripts/fac_inputs/crv13_spd_ce_chunk.py "$i" > ce.log 2>&1
  ) &
done
wait
echo CRV13_SPD_CE_CHUNKS_DONE
