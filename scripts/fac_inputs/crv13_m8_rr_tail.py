# ruff: noqa: E501, E402
"""CR v1.3 M8 FAC RR high-n tail: radiative recombination to Ar II ground from Ar I n=21..30 s/p/d.

Usage: python crv13_m8_rr_tail.py <start_n 21> <end_n 30> <probe|rr>
Uses the AKD-57 63-point 1e-4..200 eV photon/electron energy grid and FAC RRTable.
"""

import sys
import time

import numpy as np
from pfac import fac

start_n = int(sys.argv[1]) if len(sys.argv) > 1 else 21
end_n = int(sys.argv[2]) if len(sys.argv) > 2 else 30
mode = sys.argv[3] if len(sys.argv) > 3 else "rr"
work = f"rr_tail_{start_n}_{end_n}"
CONFIGS = {"ar2_ground": "1s2 2s2 2p6 3s2 3p5", "rn_ground": "1s2 2s2 2p6 3s2 3p6"}
for n in range(start_n, end_n + 1):
    for ang in ("s", "p", "d"):
        CONFIGS[f"rn_{n}{ang}"] = f"1s2 2s2 2p6 3s2 3p5 {n}{ang}1"
fac.SetAtom("Ar")
for k, v in CONFIGS.items():
    fac.Config(v, group=k)
fac.ConfigEnergy(0)
fac.OptimizeRadial(["rn_ground"])
fac.ConfigEnergy(1)
lower = [k for k in CONFIGS if k != "ar2_ground"]
t = time.time()
fac.Structure(work + ".lev.b", lower)
fac.Structure(work + ".lev.b", ["ar2_ground"])
print("STRUCT_S", time.time() - t, flush=True)
fac.MemENTable(work + ".lev.b")
fac.PrintTable(work + ".lev.b", work + ".lev", 1)
grid = list(np.geomspace(1e-4, 1.0, 32)) + list(np.geomspace(1.0, 200.0, 32)[1:])
fac.SetPEGrid([float(v) for v in grid])
if mode == "probe":
    print(f"M8_RR_TAIL_PROBE_{start_n}_{end_n}_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.RRTable(work + ".rr.b", lower, ["ar2_ground"])
fac.PrintTable(work + ".rr.b", work + ".rr", 1)
print("RR_S", time.time() - t, flush=True)
print(f"CRV13_M8_RR_TAIL_{start_n}_{end_n}_OK", flush=True)
