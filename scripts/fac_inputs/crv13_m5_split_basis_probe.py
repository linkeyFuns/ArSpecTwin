# ruff: noqa: E501, E741, E402
"""CR v1.3 M5-02 split-structure structure+basis probe for level-identity mixing evidence.

Re-builds the same compact 73-level split structures used by the M4 split CE runs in an isolated
output directory (never overwriting the M4 frozen .lev/.lev.b/.cer files) and writes BasisTable
mixing coefficients for the fast-following mixing-overlap audit.

Usage (WSL FAC env): python crv13_m5_split_basis_probe.py <chunk 1..3> <group 0..2> <outdir>
"""

import sys

from pfac import fac

chunk = int(sys.argv[1])
group = int(sys.argv[2])
outdir = sys.argv[3]
BASE_CHUNKS = {1: ["p5", "d4"], 2: ["d5", "d6"], 3: ["f4", "f5"]}
FG_GROUPS = [["f6", "f7", "f8", "f9"], ["g5", "g6", "g7", "g8"], ["g9", "h6", "h7", "i7"]]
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
work = f"{outdir}/m4sp{chunk}_{group}"
fac.SetAtom("Ar")
for k, v in CONFIGS.items():
    fac.Config(v, group=k)
fac.ConfigEnergy(0)
fac.OptimizeRadial(["g"])
fac.ConfigEnergy(1)
fac.Structure(work + ".lev.b", ACTIVE)
fac.MemENTable(work + ".lev.b")
fac.PrintTable(work + ".lev.b", work + ".lev", 1)
fac.BasisTable(work + ".basis")
print(f"M5_BASIS_PROBE_{chunk}_{group}_OK", flush=True)
