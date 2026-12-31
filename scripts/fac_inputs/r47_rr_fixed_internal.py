"""FAC 1.1.5 Ar II -> Ar I radiative recombination with fixed internal grid.

One fixed logarithmic internal electron-energy grid is used (``SetPEGrid``) while
the printed sampling window is varied with ``SetUsrPEGrid`` (32-point windows
overlapping on a 64-point master grid). This isolates FAC's internal solver from
the output sampling grid so overlap and internal-grid convergence can be tested.
Research evidence only; no rate is admitted to a model.
"""

from __future__ import annotations

import argparse
import math

from pfac import fac

MASTER_COUNT = 64
WINDOW = 32
STRIDE = 16


def geom_points(count: int, lo: float = 1.0e-5, hi: float = 150.0) -> list[float]:
    return [
        math.exp(math.log(lo) + (math.log(hi) - math.log(lo)) * i / (count - 1))
        for i in range(count)
    ]


def window_points(index: int) -> list[float]:
    if index not in (0, 1, 2):
        raise ValueError("window index must be 0, 1 or 2")
    master = geom_points(MASTER_COUNT)
    start = index * STRIDE
    return master[start:start + WINDOW]


def run(
    prefix: str, internal_count: int, window: int, radial_points: int, qk_mode: str,
) -> None:
    fac.SetAtom("Ar")
    fac.SetRadialGrid(radial_points)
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
    for key, configuration in (bound | ionic).items():
        fac.Config(key, configuration)
    fac.SetCILevel(0)
    fac.ConfigEnergy(0)
    fac.OptimizeRadial(["ground", "ion", "n4s", "n3d"])
    fac.ConfigEnergy(1)
    fac.Structure(prefix + ".lev.b", list(bound))
    fac.Structure(prefix + ".lev.b", list(ionic))
    fac.MemENTable(prefix + ".lev.b")
    fac.PrintTable(prefix + ".lev.b", prefix + ".lev", 1)
    fac.SetPEGrid(geom_points(internal_count))
    fac.SetUsrPEGrid(window_points(window))
    fac.SetRecQkMode(qk_mode)
    fac.RRTable(prefix + ".rr.b", ["n4s", "n3d"], ["ion"])
    fac.PrintTable(prefix + ".rr.b", prefix + ".rr", 1)
    print(
        f"R47_RR_FIXED_OK internal={internal_count} window={window} "
        f"radial={radial_points} qk={qk_mode}",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--internal", type=int, required=True)
    parser.add_argument("--window", type=int, required=True)
    parser.add_argument("--radial", type=int, default=1500)
    parser.add_argument("--qk-mode", choices=("fit", "interpolate"), default="interpolate")
    args = parser.parse_args()
    run(args.prefix, args.internal, args.window, args.radial, args.qk_mode)


if __name__ == "__main__":
    main()
