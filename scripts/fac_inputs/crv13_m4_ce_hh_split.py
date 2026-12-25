# ruff: noqa: E501, E741, E402
"""CR v1.3 M4-02 split variant: HI_BASE chunk x FG subgroup compact-structure FAC CE.

Splits the 12 HI_FG configurations into three subgroups (f6-f9, g5-g8, g9/h6/h7/i7) so that each
FAC session runs on a much smaller target structure in parallel with the others.
Usage: python crv13_m4_ce_hh_split.py <chunk 1..3> <fg_group 0..2> <bf|fb|probe>
"""

import sys
import time

from pfac import fac

chunk = int(sys.argv[1])
group = int(sys.argv[2])
mode = sys.argv[3] if len(sys.argv) > 3 else "probe"
BASE_CHUNKS = {1: ["p5", "d4"], 2: ["d5", "d6"], 3: ["f4", "f5"]}
FG_GROUPS = [["f6", "f7", "f8", "f9"], ["g5", "g6", "g7", "g8"], ["g9", "h6", "h7", "i7"]]
work = f"m4sp{chunk}_{group}"
fac.SetAtom("Ar")
CONFIGS = {
    "g": "1s2 2s2 2p6 3s2 3p6",
    "p5": "1s2 2s2 2p6 3s2 3p5 5p1",
    "d4": "1s2 2s2 2p6 3s2 3p5 4d1",
    "d5": "1s2 2s2 2p6 3s2 3p5 5d1",
    "d6": "1s2 2s2 2p6 3s2 3p5 6d1",
    "f4": "1s2 2s2 2p6 3s2 3p5 4f1",
    "f5": "1s2 2s2 2p6 3s2 3p5 5f1",
    "f6": "1s2 2s2 2p6 3s2 3p5 6f1",
    "f7": "1s2 2s2 2p6 3s2 3p5 7f1",
    "f8": "1s2 2s2 2p6 3s2 3p5 8f1",
    "f9": "1s2 2s2 2p6 3s2 3p5 9f1",
    "g5": "1s2 2s2 2p6 3s2 3p5 5g1",
    "g6": "1s2 2s2 2p6 3s2 3p5 6g1",
    "g7": "1s2 2s2 2p6 3s2 3p5 7g1",
    "g8": "1s2 2s2 2p6 3s2 3p5 8g1",
    "g9": "1s2 2s2 2p6 3s2 3p5 9g1",
    "h6": "1s2 2s2 2p6 3s2 3p5 6h1",
    "h7": "1s2 2s2 2p6 3s2 3p5 7h1",
    "i7": "1s2 2s2 2p6 3s2 3p5 7i1",
}
BASE = BASE_CHUNKS[chunk]
SUB = FG_GROUPS[group]
ACTIVE = ["g"] + BASE + SUB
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
if mode == "probe":
    print("PROBE_OK", flush=True)
    raise SystemExit(0)
t = time.time()
if mode == "bf":
    fac.CETable(work + "_bf.ce", BASE, SUB)
else:
    fac.CETable(work + "_fb.ce", SUB, BASE)
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
if mode == "bf":
    fac.MaxwellRate(work + "_bf.ce", work + "_bf.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
else:
    fac.MaxwellRate(work + "_fb.ce", work + "_fb.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M4_SPLIT_{chunk}_{group}_{mode.upper()}_OK", flush=True)
