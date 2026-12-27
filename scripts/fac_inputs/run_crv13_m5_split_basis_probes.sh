#!/usr/bin/env bash
set -e
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m5_split_basis"
mkdir -p "$OUT"
cd "$OUT"
for c in 1 2 3; do
  for g in 0 1 2; do
    OMP_NUM_THREADS=1 PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312" \
      "$HOME/akd-fac/env/bin/python" "$ROOTDIR/scripts/fac_inputs/crv13_m5_split_basis_probe.py" "$c" "$g" "$OUT" > "basis_${c}_${g}.log" 2>&1
  done
done
echo M5_SPLIT_BASIS_DONE
