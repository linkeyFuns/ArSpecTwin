# ruff: noqa: E501, E741, E402
"""CR v1.3 M4-02 targeted FAC collisional excitation between existing explicit high states (HI_BASE) and f/g high states (HI_FG).

Chunk = 2 HI_BASE configurations + all 12 HI_FG configurations. Both CE directions are tabulated:
  lower = chunk HI_BASE configs -> upper = HI_FG configs
  lower = HI_FG configs -> upper = chunk HI_BASE configs
so that every ordered pair with positive energy gap is available without negative-threshold blocks.
Usage: python crv13_m4_ce_hh.py <chunk 0..3> <bf|fb|maxwell_bf|maxwell_fb|probe>
FAC allows only one DB_CE output file per session, so each CE direction runs in its own process.
"""

import sys
import time

from pfac import fac

chunk = int(sys.argv[1])
mode = sys.argv[2] if len(sys.argv) > 2 else "bf"
probe = mode == "probe"
BASE_CHUNKS = [["d3", "s5"], ["p5", "d4"], ["d5", "d6"], ["f4", "f5"]]
work = f"m4hh{chunk}"
fac.SetAtom("Ar")
CONFIGS = {
    "g": "1s2 2s2 2p6 3s2 3p6",
    "d3": "1s2 2s2 2p6 3s2 3p5 3d1",
    "s5": "1s2 2s2 2p6 3s2 3p5 5s1",
    "p5": "1s2 2s2 2p6 3s2 3p5 5p1",
    "d4": "1s2 2s2 2p6 3s2 3p5 4d1",
    "d5": "1s2 2s2 2p6 3s2 3p5 5d1",
    "d6": "1s2 2s2 2p6 3s2 3p5 6d1",
    "f4": "1s2 2s2 2p6 3s2 3p5 4f1",
    "f5": "1s2 2s2 2p6 3s2 3p5 5f1",
    "f6": "1s2 2s2 2p6 3s2 3p5 6f1",
    "f7": "1s2 2s2 2p6 3s2 3p5 7f1",
    "f8": "1s2 2s2 2p6 3s2 3p5 8f1",
    "f9": "1s2 2s2 2p6 3s2 3p5 9f1",
    "g5": "1s2 2s2 2p6 3s2 3p5 5g1",
    "g6": "1s2 2s2 2p6 3s2 3p5 6g1",
    "g7": "1s2 2s2 2p6 3s2 3p5 7g1",
    "g8": "1s2 2s2 2p6 3s2 3p5 8g1",
    "g9": "1s2 2s2 2p6 3s2 3p5 9g1",
    "h6": "1s2 2s2 2p6 3s2 3p5 6h1",
    "h7": "1s2 2s2 2p6 3s2 3p5 7h1",
    "i7": "1s2 2s2 2p6 3s2 3p5 7i1",
}
BASE = BASE_CHUNKS[chunk]
FG = ["f6", "f7", "f8", "f9", "g5", "g6", "g7", "g8", "g9", "h6", "h7", "i7"]
ACTIVE = ["g"] + BASE + FG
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
if probe:
    print("PROBE_OK", flush=True)
    raise SystemExit(0)
fac.BasisTable(work + ".basis")
if mode in ("bf", "both"):
    t = time.time()
    fac.CETable(work + "_bf.ce", BASE, FG)
    print("CETABLE_BF_S", time.time() - t, flush=True)
if mode in ("fb", "both"):
    t = time.time()
    fac.CETable(work + "_fb.ce", FG, BASE)
    print("CETABLE_FB_S", time.time() - t, flush=True)
t = time.time()
if mode in ("bf", "maxwell_bf"):
    fac.MaxwellRate(work + "_bf.ce", work + "_bf.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
if mode in ("fb", "maxwell_fb"):
    fac.MaxwellRate(work + "_fb.ce", work + "_fb.cer", -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print("MAXWELL_S", time.time() - t, flush=True)
print(f"CRV13_M4_HH_CHUNK_{chunk}_{mode.upper()}_OK", flush=True)
