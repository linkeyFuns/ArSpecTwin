# ruff: noqa: E501, E741, E402
"""CR v1.3 M2-02 FAC collisional excitation: complete 11 low-state groups -> n=11-20 s/p/d, chunked by n range.

Each chunk builds a compact structure containing only the 11 low-state groups and the
n-range s/p/d upper configurations of that chunk. Level identity is mapped back to the
505-level fast structure by configuration + 2J + state mixing/energy-rank evidence.
"""

import sys
import time

from pfac import fac

chunk = int(sys.argv[1])
N_RANGES = [(11, 12), (13, 14), (15, 16), (17, 18), (19, 20)]
n_lo, n_hi = N_RANGES[chunk]
work = f"m2ce{chunk}"
fac.SetAtom("Ar")
LOW11 = {
    "g": "1s2 2s2 2p6 3s2 3p6",
    "s": "1s2 2s2 2p6 3s2 3p5 4s1",
    "p": "1s2 2s2 2p6 3s2 3p5 4p1",
    "d3": "1s2 2s2 2p6 3s2 3p5 3d1",
    "s5": "1s2 2s2 2p6 3s2 3p5 5s1",
    "p5": "1s2 2s2 2p6 3s2 3p5 5p1",
    "d4": "1s2 2s2 2p6 3s2 3p5 4d1",
    "d5": "1s2 2s2 2p6 3s2 3p5 5d1",
    "d6": "1s2 2s2 2p6 3s2 3p5 6d1",
    "f4": "1s2 2s2 2p6 3s2 3p5 4f1",
    "f5": "1s2 2s2 2p6 3s2 3p5 5f1",
}
LOWER = ["g", "s", "p", "d3", "s5", "p5", "d4", "d5", "d6", "f4", "f5"]
UPPER = []
for n in range(n_lo, n_hi + 1):
    for l in ("s", "p", "d"):
        name = f"n{n}{l}"
        LOW11[name] = f"1s2 2s2 2p6 3s2 3p5 {n}{l}1"
        UPPER.append(name)
for k, v in LOW11.items():
    fac.Config(v, group=k)
fac.ConfigEnergy(0)
fac.OptimizeRadial(["g"])
fac.ConfigEnergy(1)
t = time.time()
fac.Structure(work + ".lev.b", list(LOW11.keys()))
print("STRUCT_S", time.time() - t, flush=True)
fac.MemENTable(work + ".lev.b")
fac.PrintTable(work + ".lev.b", work + ".lev", 1)
fac.BasisTable(work + ".basis")
print("BASIS_OK", flush=True)
t = time.time()
fac.CETable(work + ".ce", LOWER, UPPER)
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + ".ce", work + ".cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M2_CE_CHUNK_{chunk}_OK", flush=True)
