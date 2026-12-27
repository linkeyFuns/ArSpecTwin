# ruff: noqa: E501, E741, E402
"""CR v1.3 M6-03 FAC CE: selected HI_FG config -> s/p/d group (n=11..15 or n=16..20).

Usage: python crv13_m6_ce_fgspd.py <fg_index 0..11> <spd_group 0|1> <probe|ce>
Compact structure contains ground + the selected HI_FG config + the selected 15 s/p/d configs.
"""

import sys
import time

from pfac import fac

fg_index = int(sys.argv[1])
spd_group = int(sys.argv[2])
mode = sys.argv[3] if len(sys.argv) > 3 else "ce"
FG_GROUPS = ["f6", "f7", "f8", "f9", "g5", "g6", "g7", "g8", "g9", "h6", "h7", "i7"]
FG_CONF = {
    "f6": "1s2 2s2 2p6 3s2 3p5 6f1", "f7": "1s2 2s2 2p6 3s2 3p5 7f1",
    "f8": "1s2 2s2 2p6 3s2 3p5 8f1", "f9": "1s2 2s2 2p6 3s2 3p5 9f1",
    "g5": "1s2 2s2 2p6 3s2 3p5 5g1", "g6": "1s2 2s2 2p6 3s2 3p5 6g1",
    "g7": "1s2 2s2 2p6 3s2 3p5 7g1", "g8": "1s2 2s2 2p6 3s2 3p5 8g1",
    "g9": "1s2 2s2 2p6 3s2 3p5 9g1", "h6": "1s2 2s2 2p6 3s2 3p5 6h1",
    "h7": "1s2 2s2 2p6 3s2 3p5 7h1", "i7": "1s2 2s2 2p6 3s2 3p5 7i1",
}
fg = FG_GROUPS[fg_index]
n_lo, n_hi = (11, 15) if spd_group == 0 else (16, 20)
work = f"m6fgspd{fg_index}_{spd_group}"
CONFIGS = {"g": "1s2 2s2 2p6 3s2 3p6", fg: FG_CONF[fg]}
for n in range(n_lo, n_hi + 1):
    for l in ("s", "p", "d"):
        CONFIGS[f"n{n}{l}"] = f"1s2 2s2 2p6 3s2 3p5 {n}{l}1"
UPPER = [f"n{n}{l}" for n in range(n_lo, n_hi + 1) for l in ("s", "p", "d")]
ACTIVE = ["g", fg] + UPPER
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
    print(f"M6_FGSPD_PROBE_{fg_index}_{spd_group}_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.CETable(work + "_ce.ce", [fg], UPPER)
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + "_ce.ce", work + "_ce.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M6_FGSPD_{fg_index}_{spd_group}_OK", flush=True)
