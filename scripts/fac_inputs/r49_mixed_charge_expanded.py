"""FAC 1.1.5 expanded mixed-charge Ar I bound <-> Ar II excited structure (R4.9).

Adds 4d/5s valence groups (and Ar II 3s1 3p6) to the R4.8 mixed-charge basis to
test whether the Ar II target level identities (L017/L046/L047) can be resolved
under the strict E1 fingerprint criteria. Research evidence only.
"""

from __future__ import annotations

import argparse
import json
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
    "n4d": "3s2 3p5 4d1",
    "n5s": "3s2 3p5 5s1",
}
IONIC = {
    "g1": "3s2 3p5",
    "a4s": "3s2 3p4 4s1",
    "a4p": "3s2 3p4 4p1",
    "a3d": "3s2 3p4 3d1",
    "a4d": "3s2 3p4 4d1",
    "a5s": "3s2 3p4 5s1",
    "a3s": "3s1 3p6",
}


def geom_grid(count: int) -> list[float]:
    lo, hi = math.log(1.0e-5), math.log(150.0)
    return [math.exp(lo + (hi - lo) * i / (count - 1)) for i in range(count)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument(
        "--mode", choices=("structure", "tr", "tr-neutral", "ci", "rr"), required=True,
    )
    parser.add_argument("--window", type=int, default=0)
    parser.add_argument("--upper-groups", default="a4p")
    parser.add_argument("--bound-groups", default="g0,n4s,n4p,n3d,n4d,n5s")
    parser.add_argument("--calibration", type=Path)
    args = parser.parse_args()
    if Path(args.prefix + ".lev").exists():
        raise FileExistsError("use a new output directory for FAC products")
    upper_groups = [item.strip() for item in args.upper_groups.split(",") if item.strip()]
    bound_groups = [item.strip() for item in args.bound_groups.split(",") if item.strip()]
    if not set(upper_groups) <= set(IONIC):
        raise ValueError(f"unknown upper groups: {upper_groups}")
    if not set(bound_groups) <= set(NEUTRAL):
        raise ValueError(f"unknown bound groups: {bound_groups}")

    fac.SetAtom("Ar")
    fac.Closed("1s 2s 2p")
    for group, configuration in {**NEUTRAL, **IONIC}.items():
        fac.Config(configuration, group=group)
    fac.SetCILevel(0)
    fac.ConfigEnergy(0)
    fac.OptimizeRadial(["g0", "g1", "n4s", "a3d", "a4p"])
    fac.ConfigEnergy(1)
    fac.SetRadialGrid(RADIAL_POINTS)
    if args.calibration is not None:
        corrections = json.loads(args.calibration.read_bytes())["energies_by_fac_index"]
        fac.CorrectEnergy([int(index) for index in corrections], list(corrections.values()), 0)
    fac.Structure(args.prefix + ".lev.b", list(NEUTRAL))
    fac.Structure(args.prefix + ".lev.b", list(IONIC))
    fac.MemENTable(args.prefix + ".lev.b")
    fac.PrintTable(args.prefix + ".lev.b", args.prefix + ".lev", 1)
    fac.BasisTable(args.prefix + ".mix")
    print(f"R49_STRUCTURE_OK {args.prefix}", flush=True)
    if args.mode == "structure":
        return
    if args.mode in ("tr", "tr-neutral"):
        if args.mode == "tr":
            fac.TransitionTable(args.prefix + ".tr.b", list(IONIC), list(IONIC))
        else:
            fac.TransitionTable(args.prefix + ".tr.b", ["n4s"], ["n4p"], -1)
        fac.PrintTable(args.prefix + ".tr.b", args.prefix + ".tr", 1)
        print(f"R49_TR_OK {args.prefix}", flush=True)
        return
    if args.mode == "ci":
        fac.CITable(args.prefix + ".ci.b", list(NEUTRAL), upper_groups)
        fac.MaxwellRate(args.prefix + ".ci.b", args.prefix + ".cir", -1, -1, TE_EV)
        print(f"R49_CI_OK {args.prefix}", flush=True)
        return
    if args.window not in (0, 1, 2):
        raise ValueError("window must be 0, 1 or 2")
    master = geom_grid(MASTER_POINTS)
    start = args.window * WINDOW_STRIDE
    fac.SetPEGrid(geom_grid(INTERNAL_POINTS))
    fac.SetUsrPEGrid(master[start:start + WINDOW_POINTS])
    fac.SetRecQkMode("interpolate")
    fac.RRTable(args.prefix + ".rr.b", bound_groups, upper_groups)
    fac.PrintTable(args.prefix + ".rr.b", args.prefix + ".rr", 1)
    print(f"R49_RR_OK {args.prefix} window={args.window}", flush=True)


if __name__ == "__main__":
    main()
