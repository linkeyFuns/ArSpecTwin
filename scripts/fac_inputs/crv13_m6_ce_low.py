# ruff: noqa: E501, E741, E402
"""CR v1.3 M6-02 FAC low-state missing CE: 3p5.4s1 <-> 3p5.4p1 in a compact ground+4s+4p structure.

Usage: python crv13_m6_ce_low.py <probe|ce>
"""

import sys
import time

from pfac import fac

mode = sys.argv[1] if len(sys.argv) > 1 else "ce"
work = "m6low"
CONFIGS = {
    "g": "1s2 2s2 2p6 3s2 3p6",
    "s4": "1s2 2s2 2p6 3s2 3p5 4s1",
    "p4": "1s2 2s2 2p6 3s2 3p5 4p1",
}
ACTIVE = ["g", "s4", "p4"]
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
    print("M6_LOW_PROBE_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.CETable(work + "_ce.ce", ["s4"], ["p4"])
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + "_ce.ce", work + "_ce.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print("CRV13_M6_LOW_OK", flush=True)
