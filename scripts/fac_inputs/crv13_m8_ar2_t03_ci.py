# ruff: noqa: E501, E402
"""CR v1.3 M8 FAC CI: Ar II core-excited 3s3p6 (T03) ionization to Ar III 3p4/3s3p5/3p6 finals.

Usage: python crv13_m8_ar2_t03_ci.py <probe|ce>
Uses the AKD-68 dense 32-point CI electron-energy grid (0.05-200 eV).
"""

import math
import sys
import time

from pfac import fac

mode = sys.argv[1] if len(sys.argv) > 1 else "ce"
CONFIGS = {
    "g": "1s2 2s2 2p6 3s2 3p5",
    "c": "1s2 2s2 2p6 3s1 3p6",
    "ion": "1s2 2s2 2p6 3s2 3p4",
    "ion_b": "1s2 2s2 2p6 3s1 3p5",
    "ion_c": "1s2 2s2 2p6 3p6",
}
fac.SetAtom("Ar")
for k, v in CONFIGS.items():
    fac.Config(v, group=k)
fac.ConfigEnergy(0)
fac.OptimizeRadial(["g"])
fac.ConfigEnergy(1)
t = time.time()
fac.Structure("t03.lev.b", ["g", "c", "ion", "ion_b", "ion_c"])
fac.MemENTable("t03.lev.b")
fac.PrintTable("t03.lev.b", "t03.lev", 1)
print("STRUCT_S", time.time() - t, flush=True)
if mode == "probe":
    print("M8_T03_CI_PROBE_OK", flush=True)
    raise SystemExit(0)
grid = [math.exp(math.log(0.05) + (math.log(200.0) - math.log(0.05)) * i / 31.0) for i in range(32)]
fac.SetCIEGrid(grid)
t = time.time()
fac.CITable("t03.ci.b", ["c"], ["ion", "ion_b", "ion_c"])
fac.MaxwellRate("t03.ci.b", "t03.cir", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("CI_S", time.time() - t, flush=True)
print("CRV13_M8_T03_CI_OK", flush=True)
