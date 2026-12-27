# ruff: noqa: E501, E741, E402
"""CR v1.3 M6-02 FAC CE: high-n s/p/d cross-segment (n=11..15 -> n=16..20) compact structure chunks.

Usage (WSL FAC env): python crv13_m6_ce_spd.py <chunk 0..4> <probe|ce>
chunk selects lower n = 11 + chunk; lower configs = n s/p/d; upper configs = all n=16..20 s/p/d.
Each chunk produces all 130 x 26 = 3380 cross pairs (both energy directions).
"""

import sys
import time

from pfac import fac

chunk = int(sys.argv[1])
mode = sys.argv[2] if len(sys.argv) > 2 else "ce"
n_lower = 11 + chunk
work = f"m6spd{chunk}"
CONFIGS = {"g": "1s2 2s2 2p6 3s2 3p6"}
for n in range(11, 21):
    for l in ("s", "p", "d"):
        CONFIGS[f"n{n}{l}"] = f"1s2 2s2 2p6 3s2 3p5 {n}{l}1"
LOWER = [f"n{n_lower}{l}" for l in ("s", "p", "d")]
UPPER = [f"n{n}{l}" for n in range(16, 21) for l in ("s", "p", "d")]
ACTIVE = ["g"] + LOWER + UPPER
fac.SetAtom("Ar")
for k, v in CONFIGS.items():
    if k in ACTIVE:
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
    print(f"M6_SPD_PROBE_{chunk}_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.CETable(work + "_ce.ce", LOWER, UPPER)
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + "_ce.ce", work + "_ce.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M6_SPD_CHUNK_{chunk}_OK", flush=True)
