# ruff: noqa: E501, E741, E402
"""CR v1.3 M7-02 FAC low-state gap check: 4p <-> 4p same-config pairs and 4s -> selected FG configs.

Usage: python crv13_m7_ce_low_extra.py <pp|fg> <probe|ce>
pp: compact ground+3p5.4p1 structure, CETable(["p4"], ["p4"]) for same-config 4p pairs.
fg: compact ground+3p5.4s1+8 FG configs (5g,6g,7g,8g,9g,6h,7h,7i) structure,
    CETable(["s4"], FG groups) for the 14 missing 4s(F=0)->FG pairs and all other 4s->FG pairs.
"""

import sys
import time

from pfac import fac

kind = sys.argv[1]
mode = sys.argv[2] if len(sys.argv) > 2 else "ce"
if kind == "pp":
    work = "m7lowpp"
    CONFIGS = {"g": "1s2 2s2 2p6 3s2 3p6", "p4": "1s2 2s2 2p6 3s2 3p5 4p1"}
    ACTIVE = ["g", "p4"]
    LOWER, UPPER = ["p4"], ["p4"]
else:
    work = "m7lowfg"
    FG = ["g5", "g6", "g7", "g8", "g9", "h6", "h7", "i7"]
    CONFIGS = {"g": "1s2 2s2 2p6 3s2 3p6", "s4": "1s2 2s2 2p6 3s2 3p5 4s1"}
    FG_CONF = {
        "g5": "1s2 2s2 2p6 3s2 3p5 5g1", "g6": "1s2 2s2 2p6 3s2 3p5 6g1",
        "g7": "1s2 2s2 2p6 3s2 3p5 7g1", "g8": "1s2 2s2 2p6 3s2 3p5 8g1",
        "g9": "1s2 2s2 2p6 3s2 3p5 9g1", "h6": "1s2 2s2 2p6 3s2 3p5 6h1",
        "h7": "1s2 2s2 2p6 3s2 3p5 7h1", "i7": "1s2 2s2 2p6 3s2 3p5 7i1",
    }
    CONFIGS.update(FG_CONF)
    ACTIVE = ["g", "s4"] + FG
    LOWER, UPPER = ["s4"], FG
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
    print(f"M7_LOW_{kind}_PROBE_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.CETable(work + "_ce.ce", LOWER, UPPER)
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + "_ce.ce", work + "_ce.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M7_LOW_{kind}_OK", flush=True)
