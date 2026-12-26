# ruff: noqa: E501, E741, E402
"""CR v1.3 M7-02 FAC CE: one s/p/d lower-n -> one upper-n compact pair structure (7 configs).

Usage: python crv13_m7_ce_spd_pair.py <n_lo> <n_hi> <probe|ce>
For pairs involving n=19/20 both 19p and 20p configs are included as spectators in the
structure so the J=0 basis-mixing ambiguity set matches the 505-level fast reference.
"""

import sys
import time

from pfac import fac

n_lo = int(sys.argv[1])
n_hi = int(sys.argv[2])
mode = sys.argv[3] if len(sys.argv) > 3 else "ce"
work = f"m7spdpair{n_lo}_{n_hi}"
CONFIGS = {"g": "1s2 2s2 2p6 3s2 3p6"}
for n in (n_lo, n_hi):
    for l in ("s", "p", "d"):
        CONFIGS[f"n{n}{l}"] = f"1s2 2s2 2p6 3s2 3p5 {n}{l}1"
LOWER = [f"n{n_lo}{l}" for l in ("s", "p", "d")]
UPPER = [f"n{n_hi}{l}" for l in ("s", "p", "d")]
ACTIVE = ["g"] + LOWER + UPPER
if 19 in (n_lo, n_hi) or 20 in (n_lo, n_hi):
    for n_extra in (19, 20):
        key = f"n{n_extra}p"
        if key not in CONFIGS:
            CONFIGS[key] = f"1s2 2s2 2p6 3s2 3p5 {n_extra}p1"
        if key not in ACTIVE:
            ACTIVE.append(key)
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
    print(f"M7_SPDPAIR_PROBE_{n_lo}_{n_hi}_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.CETable(work + "_ce.ce", LOWER, UPPER)
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + "_ce.ce", work + "_ce.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M7_SPDPAIR_{n_lo}_{n_hi}_OK", flush=True)
