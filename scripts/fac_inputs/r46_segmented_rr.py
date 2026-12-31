"""FAC 1.1.5 segmented RR energy-grid probe for the R4.6 convergence audit.

Uses one shared 96-point logarithmic master grid (1e-5..150 eV) split into
three overlapping 48-point segments. Each segment is a separate FAC process so
overlap cross sections can be compared without exceeding FAC's user-grid limit.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from pfac import fac

MASTER_COUNT = 96
SEGMENT_COUNT = 3
WINDOW = 48
STRIDE = 24


def master_grid() -> list[float]:
    lo, hi = math.log(1e-5), math.log(150.0)
    return [math.exp(lo + (hi - lo) * i / (MASTER_COUNT - 1)) for i in range(MASTER_COUNT)]


def segment_points(index: int) -> list[float]:
    if not 0 <= index < SEGMENT_COUNT:
        raise ValueError("segment index out of range")
    master = master_grid()
    start = index * STRIDE
    return master[start:start + WINDOW]


def run(index: int) -> None:
    work = Path.cwd()
    prefix = f"seg{index}"
    if (work / f"{prefix}.lev.b").exists():
        raise FileExistsError("use a fresh output directory")
    fac.SetAtom("Ar")
    fac.Closed("1s 2s 2p")
    bound = {
        "ground": "3s2 3p6",
        "n4s": "3s2 3p5 4s1",
        "n4p": "3s2 3p5 4p1",
        "n3d": "3s2 3p5 3d1",
        "n5s": "3s2 3p5 5s1",
        "corr": "3s1 3p6 4s1",
    }
    ionic = {"ion": "3s2 3p5", "ion_corr": "3s1 3p6"}
    for key, config in (bound | ionic).items():
        fac.Config(key, config)
    fac.SetCILevel(0)
    fac.ConfigEnergy(0)
    fac.OptimizeRadial(["ground", "ion", "n4s", "n3d"])
    fac.ConfigEnergy(1)
    fac.Structure(f"{prefix}.lev.b", list(bound))
    fac.Structure(f"{prefix}.lev.b", list(ionic))
    fac.MemENTable(f"{prefix}.lev.b")
    fac.PrintTable(f"{prefix}.lev.b", f"{prefix}.lev", 1)
    fac.BasisTable(f"{prefix}.mix")
    points = segment_points(index)
    fac.SetPEGrid(points)
    fac.RRTable(f"{prefix}.rr.b", ["n4s", "n3d"], ["ion"])
    fac.PrintTable(f"{prefix}.rr.b", f"{prefix}.rr", 1)
    print(f"R46_SEG_OK {index} {len(points)} {points[0]:.6e} {points[-1]:.6e}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--segment", type=int, required=True, choices=range(SEGMENT_COUNT))
    run(parser.parse_args().segment)
