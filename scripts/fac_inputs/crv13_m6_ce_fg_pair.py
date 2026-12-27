# ruff: noqa: E501, E741, E402
"""CR v1.3 M6-03 FAC CE: single HI_FG config-pair chunk (lower cfg -> upper cfg) for resumable split.

Usage: python crv13_m6_ce_fg_pair.py <lower_fg_index> <upper_fg_index> <probe|ce>
Structure contains ground + all 12 HI_FG configs (145 levels); CETable computes the 144 pairs
between the two selected HI_FG configs. Used to finish the remaining fg6 (lower g7) chunk in
5 parallel single-config-pair jobs after the 2h main runner window.
"""

import sys
import time

from pfac import fac

lower_idx = int(sys.argv[1])
upper_idx = int(sys.argv[2])
mode = sys.argv[3] if len(sys.argv) > 3 else "ce"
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
work = f"m6fgp{lower_idx}_{upper_idx}"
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
    print(f"M6_FGPAIR_PROBE_{lower_idx}_{upper_idx}_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.CETable(work + "_ce.ce", [FG_GROUPS[lower_idx]], [FG_GROUPS[upper_idx]])
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + "_ce.ce", work + "_ce.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M6_FGPAIR_{lower_idx}_{upper_idx}_OK", flush=True)
