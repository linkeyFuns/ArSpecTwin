"""FAC Ar I/Ar II anchor channels with explicit J/parity and two RR grids."""

import argparse
from math import exp, log
from pathlib import Path

from pfac import fac

TE_EV = [1.0 + i / 4 for i in range(15)]


def run(count: int) -> None:
    fac.SetAtom("Ar")
    fac.Closed("1s 2s 2p")
    neutral = {
        "g0": "3s2 3p6",
        "n4s": "3s2 3p5 4s1",
        "n4p": "3s2 3p5 4p1",
        "n3d": "3s2 3p5 3d1",
        "corr0": "3s1 3p6 4s1",
    }
    ion = {
        "g1": "3s2 3p5",
        "t03": "3s1 3p6",
        "a3d": "3s2 3p4 3d1",
        "a4p": "3s2 3p4 4p1",
        "a4d": "3s2 3p4 4d1",
        "a5s": "3s2 3p4 5s1",
    }
    for group, configuration in {**neutral, **ion}.items():
        fac.Config(group, configuration)
    fac.SetCILevel(0)
    fac.ConfigEnergy(0)
    fac.OptimizeRadial(["g0", "g1", "n4s", "a3d", "a4p"])
    fac.ConfigEnergy(1)
    fac.Structure("anchor.lev.b", list(neutral))
    fac.Structure("anchor.lev.b", list(ion))
    fac.MemENTable("anchor.lev.b")
    fac.PrintTable("anchor.lev.b", "anchor.lev", 1)
    fac.BasisTable("anchor.mix")
    fac.CITable("anchor.ci.b", ["g0", "n4s"], ["g1", "t03"])
    fac.MaxwellRate("anchor.ci.b", "anchor.cir", -1, -1, TE_EV)
    lo, hi = log(1e-5), log(150.0)
    grid = [exp(lo + i * (hi - lo) / (count - 1)) for i in range(count)]
    fac.SetPEGrid(grid)
    binary = f"anchor-{count}.rr.b"
    fac.RRTable(binary, ["g0", "n4s"], ["g1", "t03"])
    fac.PrintTable(binary, f"anchor-{count}.rr", 1)


if __name__ == "__main__":
    if Path("anchor.lev.b").exists():
        raise FileExistsError("use a new output directory")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rr-grid", required=True, type=int, choices=(32, 64))
    run(parser.parse_args().rr_grid)
