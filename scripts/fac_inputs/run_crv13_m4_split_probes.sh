#!/usr/bin/env bash
set -e
MODE="${1:-probe}"
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
d="$ROOTDIR/outputs/akd01-akd07/runs/crv13_m4_split_probe"
mkdir -p "$d"
cd "$d"
for c in 2 3; do
  for g in 0 1 2; do
    OMP_NUM_THREADS=1 PYTHONPATH="$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312" \
      "$HOME/akd-fac/env/bin/python" "$ROOTDIR/scripts/fac_inputs/crv13_m4_ce_hh_split.py" "$c" "$g" "$MODE" > "probe_${c}_${g}.log" 2>&1
  done
done
echo M4_SPLIT_${MODE}_DONE
