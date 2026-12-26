# ruff: noqa: E501, E741, E402
"""CR v1.3 M7-02 FAC CE: s/p/d intra-n group pairs using compact ground+ns+np+nd structure.

Usage: python crv13_m7_ce_spd_within_compact.py <n 11..20> <probe|ce>
Compact structure has only ground + the three s/p/d configurations of one n (about 27 levels),
reducing CE cost versus the full 131-level band structure while computing all 325 within-n pairs
via CETable(GROUPS, GROUPS) including same-config pairs.
"""

import sys
import time

from pfac import fac

n_val = int(sys.argv[1])
mode = sys.argv[2] if len(sys.argv) > 2 else "ce"
work = f"m7spdw{n_val}"
CONFIGS = {"g": "1s2 2s2 2p6 3s2 3p6"}
for l in ("s", "p", "d"):
    CONFIGS[f"n{n_val}{l}"] = f"1s2 2s2 2p6 3s2 3p5 {n_val}{l}1"
GROUPS = [f"n{n_val}{l}" for l in ("s", "p", "d")]
ACTIVE = ["g"] + GROUPS
# For n=19/20 include the partner 20p/19p config as a spectator in the structure so that
# the J=0 basis-mixing ambiguity set matches the 505-level fast reference (mapping only;
# CETable still requests groups of n_val only).
if n_val == 19:
    CONFIGS["n20p"] = "1s2 2s2 2p6 3s2 3p5 20p1"
    ACTIVE.append("n20p")
elif n_val == 20:
    CONFIGS["n19p"] = "1s2 2s2 2p6 3s2 3p5 19p1"
    ACTIVE.append("n19p")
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
    print(f"M7_SPDW_COMPACT_PROBE_{n_val}_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.CETable(work + "_ce.ce", GROUPS, GROUPS)
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + "_ce.ce", work + "_ce.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M7_SPDW_COMPACT_{n_val}_OK", flush=True)
