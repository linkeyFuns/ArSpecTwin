# ruff: noqa: E501, E741, E402
"""CR v1.3 M9-02 FAC CE: full-band s/p/d intra-n group pairs for n=17..20.

Usage: python crv13_m9_ce_spd_within_fullband.py <n 16..20> <probe|ce>
Full band1 structure (ground + n=16..20 s/p/d, 131 levels) for direct comparison against
M7 focused within-n structures; CETable(GROUPS,GROUPS) requests all 325 pairs for n.
"""

import sys
import time

from pfac import fac

n_val = int(sys.argv[1])
mode = sys.argv[2] if len(sys.argv) > 2 else "ce"
N_LIST = list(range(16, 21))
work = f"m9spdwfb{n_val}"
CONFIGS = {"g": "1s2 2s2 2p6 3s2 3p6"}
for n in N_LIST:
    for l in ("s", "p", "d"):
        CONFIGS[f"n{n}{l}"] = f"1s2 2s2 2p6 3s2 3p5 {n}{l}1"
GROUPS = [f"n{n_val}{l}" for l in ("s", "p", "d")]
ACTIVE = ["g"] + [f"n{n}{l}" for n in N_LIST for l in ("s", "p", "d")]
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
    print(f"M9_SPDWFB_PROBE_{n_val}_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.CETable(work + "_ce.ce", GROUPS, GROUPS)
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + "_ce.ce", work + "_ce.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M9_SPDWFB_{n_val}_OK", flush=True)
