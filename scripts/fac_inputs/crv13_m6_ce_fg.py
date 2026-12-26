# ruff: noqa: E501, E741, E402
"""CR v1.3 M6-03 FAC CE: HI_FG internal (f/g/h/i configs) compact structure chunks.

All 12 HI_FG configs + ground are in one 145-level structure; chunk i calls CETable with
lower=[FG[i]] and upper=FG[i+1:] so every cross-config pair among HI_FG configs is covered once
by chunks 0..10. Usage: python crv13_m6_ce_fg.py <chunk 0..10> <probe|ce>
"""

import sys
import time

from pfac import fac

chunk = int(sys.argv[1])
mode = sys.argv[2] if len(sys.argv) > 2 else "ce"
work = f"m6fg{chunk}"
FG_GROUPS = ["f6", "f7", "f8", "f9", "g5", "g6", "g7", "g8", "g9", "h6", "h7", "i7"]
CONFIGS = {
    "g": "1s2 2s2 2p6 3s2 3p6",
    "f6": "1s2 2s2 2p6 3s2 3p5 6f1", "f7": "1s2 2s2 2p6 3s2 3p5 7f1",
    "f8": "1s2 2s2 2p6 3s2 3p5 8f1", "f9": "1s2 2s2 2p6 3s2 3p5 9f1",
    "g5": "1s2 2s2 2p6 3s2 3p5 5g1", "g6": "1s2 2s2 2p6 3s2 3p5 6g1",
    "g7": "1s2 2s2 2p6 3s2 3p5 7g1", "g8": "1s2 2s2 2p6 3s2 3p5 8g1",
    "g9": "1s2 2s2 2p6 3s2 3p5 9g1", "h6": "1s2 2s2 2p6 3s2 3p5 6h1",
    "h7": "1s2 2s2 2p6 3s2 3p5 7h1", "i7": "1s2 2s2 2p6 3s2 3p5 7i1",
}
LOWER = [FG_GROUPS[chunk]]
UPPER = FG_GROUPS[chunk + 1:]
ACTIVE = ["g"] + FG_GROUPS
fac.SetAtom("Ar")
for k, v in CONFIGS.items():
    fac.Config(v, group=k)
fac.ConfigEnergy(0)
fac.OptimizeRadial(["g"])
fac.ConfigEnergy(1)
t = time.time()
fac.Structure(work + ".lev.b", ACTIVE)
print("STRUCT_S", time.time() - t, flush=True)
fac.MemENTable(work + ".lev.b")
fac.PrintTable(work + ".lev.b", work + ".lev", 1)
fac.BasisTable(work + ".basis")
print("BASIS_OK", flush=True)
if mode == "probe":
    print(f"M6_FG_PROBE_{chunk}_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.CETable(work + "_ce.ce", LOWER, UPPER)
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + "_ce.ce", work + "_ce.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M6_FG_CHUNK_{chunk}_OK", flush=True)
