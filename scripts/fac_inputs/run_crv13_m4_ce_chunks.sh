#!/usr/bin/env bash
set -e
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
for i in 0 1 2 3; do
  d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m4_ce_chunks/c${i}"
  mkdir -p "$d"
  (
    cd "$d"
    OMP_NUM_THREADS=1 PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312" \
      "$HOME/akd-fac/env/bin/python" "$ROOTDIR/scripts/fac_inputs/crv13_m4_ce_hh.py" "$i" > ce.log 2>&1
  ) &
done
wait
echo CRV13_M4_HH_CHUNKS_DONE
