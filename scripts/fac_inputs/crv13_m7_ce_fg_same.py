# ruff: noqa: E501, E741, E402
"""CR v1.3 M7-02 FAC CE: HI_FG same-config pairs (fine-structure within one f/g/h/i config).

Usage: python crv13_m7_ce_fg_same.py <fg_index 0..11> <probe|ce>
All 12 HI_FG configs + ground form the 145-level structure; CETable(lower=[cfg], upper=[cfg])
requests same-config pairs from FAC directly instead of assuming E1-forbidden zero.
"""

import sys
import time

from pfac import fac

fg_index = int(sys.argv[1])
mode = sys.argv[2] if len(sys.argv) > 2 else "ce"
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
work = f"m7fgs{fg_index}"
ACTIVE = ["g", FG_GROUPS[fg_index]]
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
    print(f"M7_FGS_PROBE_{fg_index}_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.CETable(work + "_ce.ce", [FG_GROUPS[fg_index]], [FG_GROUPS[fg_index]])
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + "_ce.ce", work + "_ce.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M7_FGS_{fg_index}_OK", flush=True)
