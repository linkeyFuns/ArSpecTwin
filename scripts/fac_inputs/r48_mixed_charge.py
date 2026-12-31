"""FAC 1.1.5 mixed-charge Ar I bound <-> Ar II excited/ground CI and RR inputs.

Builds a joint 18-electron Ar I bound structure and 17-electron Ar II ionic
structure in one FAC calculation. CI is computed from neutral Ar I bound groups
to Ar II ionic groups; RR is computed from Ar II ionic groups (including the
excited 3d/4p target groups) onto Ar I bound groups with a fixed internal grid
and QK_INTERPOLATE output. Research evidence only.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from pfac import fac

TE_EV = [round(1.0 + 0.25 * i, 2) for i in range(15)]
RADIAL_POINTS = 1500
INTERNAL_POINTS = 64
MASTER_POINTS = 64
WINDOW_POINTS = 32
WINDOW_STRIDE = 16

NEUTRAL = {
    "g0": "3s2 3p6",
    "n4s": "3s2 3p5 4s1",
    "n4p": "3s2 3p5 4p1",
    "n3d": "3s2 3p5 3d1",
}
IONIC = {
    "g1": "3s2 3p5",
    "a4s": "3s2 3p4 4s1",
    "a4p": "3s2 3p4 4p1",
    "a3d": "3s2 3p4 3d1",
}
CI_UPPER = ["a4s", "a4p", "a3d"]
RR_UPPER = ["a4s", "a4p", "a3d", "g1"]


def geom_grid(count: int) -> list[float]:
    lo, hi = math.log(1.0e-5), math.log(150.0)
    return [math.exp(lo + (hi - lo) * i / (count - 1)) for i in range(count)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--mode", choices=("ci", "rr", "tr"), required=True)
    parser.add_argument("--window", type=int, default=0)
    args = parser.parse_args()
    if Path(args.prefix + ".lev").exists():
        raise FileExistsError("use a new output directory for FAC products")

    fac.SetAtom("Ar")
    fac.Closed("1s 2s 2p")
    for group, configuration in {**NEUTRAL, **IONIC}.items():
        fac.Config(configuration, group=group)
    fac.SetCILevel(0)
    fac.ConfigEnergy(0)
    fac.OptimizeRadial(["g0", "g1", "n4s", "a3d", "a4p"])
    fac.ConfigEnergy(1)
    fac.SetRadialGrid(RADIAL_POINTS)
    fac.Structure(args.prefix + ".lev.b", list(NEUTRAL))
    fac.Structure(args.prefix + ".lev.b", list(IONIC))
    fac.MemENTable(args.prefix + ".lev.b")
    fac.PrintTable(args.prefix + ".lev.b", args.prefix + ".lev", 1)
    fac.BasisTable(args.prefix + ".mix")
    print(f"R48_STRUCTURE_OK {args.prefix}", flush=True)
    if args.mode == "ci":
        fac.CITable(args.prefix + ".ci.b", list(NEUTRAL), CI_UPPER)
        fac.MaxwellRate(args.prefix + ".ci.b", args.prefix + ".cir", -1, -1, TE_EV)
        print(f"R48_CI_OK {args.prefix}", flush=True)
    elif args.mode == "tr":
        fac.TransitionTable(args.prefix + ".tr.b", list(IONIC), list(IONIC))
        fac.PrintTable(args.prefix + ".tr.b", args.prefix + ".tr", 1)
        print(f"R48_TR_OK {args.prefix}", flush=True)
    else:
        if args.window not in (0, 1, 2):
            raise ValueError("window must be 0, 1 or 2")
        master = geom_grid(MASTER_POINTS)
        start = args.window * WINDOW_STRIDE
        fac.SetPEGrid(geom_grid(INTERNAL_POINTS))
        fac.SetUsrPEGrid(master[start:start + WINDOW_POINTS])
        fac.SetRecQkMode("interpolate")
        fac.RRTable(args.prefix + ".rr.b", list(NEUTRAL), RR_UPPER)
        fac.PrintTable(args.prefix + ".rr.b", args.prefix + ".rr", 1)
        print(f"R48_RR_OK {args.prefix}", flush=True)


if __name__ == "__main__":
    main()
