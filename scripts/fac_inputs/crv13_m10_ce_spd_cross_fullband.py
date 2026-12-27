# ruff: noqa: E501, E741, E402
"""CR v1.3 M10-02 FAC CE: full-band s/p/d cross-n group pairs (131-level band structure).

Usage: python crv13_m10_ce_spd_cross_fullband.py <n_lo> <n_hi> <probe|ce>
Uses the same 131-level full-band structure as M9 within-n full-band:
band0 = ground + n=11..15 s/p/d, band1 = ground + n=16..20 s/p/d.
Requests CETable(LOWER, UPPER) for n_lo<n_hi pairs within the same band.
"""

import sys
import time

from pfac import fac

n_lo = int(sys.argv[1])
n_hi = int(sys.argv[2])
mode = sys.argv[3] if len(sys.argv) > 3 else "ce"
if n_hi <= 15:
    N_LIST = list(range(11, 16))
    band_label = "band0"
elif n_lo >= 16:
    N_LIST = list(range(16, 21))
    band_label = "band1"
else:
    raise SystemExit("n_lo/n_hi must be in the same band (11..15 or 16..20)")
work = f"m10spdpair{n_lo}_{n_hi}"
CONFIGS = {"g": "1s2 2s2 2p6 3s2 3p6"}
for n in N_LIST:
    for l in ("s", "p", "d"):
        CONFIGS[f"n{n}{l}"] = f"1s2 2s2 2p6 3s2 3p5 {n}{l}1"
LOWER = [f"n{n_lo}{l}" for l in ("s", "p", "d")]
UPPER = [f"n{n_hi}{l}" for l in ("s", "p", "d")]
ACTIVE = ["g"] + [f"n{n}{l}" for n in N_LIST for l in ("s", "p", "d")]
fac.SetAtom("Ar")
for k, v in CONFIGS.items():
    fac.Config(v, group=k)
fac.ConfigEnergy(0)
fac.OptimizeRadial(["g"])
fac.ConfigEnergy(1)
t = time.time()
fac.Structure(work + ".lev.b", ACTIVE)
print("STRUCT_S", time.time() - t, "BAND", band_label, flush=True)
fac.MemENTable(work + ".lev.b")
fac.PrintTable(work + ".lev.b", work + ".lev", 1)
fac.BasisTable(work + ".basis")
print("BASIS_OK", flush=True)
if mode == "probe":
    print(f"M10_SPDCROSS_PROBE_{n_lo}_{n_hi}_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.CETable(work + "_ce.ce", LOWER, UPPER)
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + "_ce.ce", work + "_ce.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M10_SPDCROSS_{n_lo}_{n_hi}_OK", flush=True)
