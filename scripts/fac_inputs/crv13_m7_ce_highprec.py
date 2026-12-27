# ruff: noqa: E501, E741, E402
"""CR v1.3 M7-02 small-sample higher-accuracy FAC check for near-degenerate SPD channels.

Uses the full n=11-20 s/p/d active space (ground + 30 configs) instead of the M6 chunked structure
(ground + one lower n + n=16-20) to recompute two selected near-degenerate config-pair sets:
  sample 0: lower 15d -> upper 16p (120 pairs)
  sample 1: lower 15p -> upper 16s (40 pairs)
Usage: python crv13_m7_ce_highprec.py <sample 0|1> <probe|ce>
"""

import sys
import time

from pfac import fac

sample = int(sys.argv[1])
mode = sys.argv[2] if len(sys.argv) > 2 else "ce"
work = f"m7hp{sample}"
CONFIGS = {"g": "1s2 2s2 2p6 3s2 3p6"}
for n in range(11, 21):
    for l in ("s", "p", "d"):
        CONFIGS[f"n{n}{l}"] = f"1s2 2s2 2p6 3s2 3p5 {n}{l}1"
ACTIVE = ["g"] + [f"n{n}{l}" for n in range(11, 21) for l in ("s", "p", "d")]
if sample == 0:
    LOWER, UPPER = ["n15d"], ["n16p"]
else:
    LOWER, UPPER = ["n15p"], ["n16s"]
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
    print(f"M7_HP_PROBE_{sample}_OK", flush=True)
    raise SystemExit(0)
t = time.time()
fac.CETable(work + "_ce.ce", LOWER, UPPER)
print("CETABLE_S", time.time() - t, flush=True)
t = time.time()
fac.MaxwellRate(work + "_ce.ce", work + "_ce.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M7_HP_{sample}_OK", flush=True)
