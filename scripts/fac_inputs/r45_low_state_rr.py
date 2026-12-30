"""Independent Ar II ground-doublet capture into Ar I 4s and 3d with FAC."""

import argparse
from math import exp, log
from pathlib import Path

from pfac import fac


def run(count: int) -> None:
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
    fac.Structure("capture.lev.b", list(bound))
    fac.Structure("capture.lev.b", list(ionic))
    fac.MemENTable("capture.lev.b")
    fac.PrintTable("capture.lev.b", "capture.lev", 1)
    fac.BasisTable("capture.mix")
    fac.TransitionTable("capture.tr.b", ["ground", "n4p"], ["n4s", "n3d"], -1)
    fac.PrintTable("capture.tr.b", "capture.tr", 1)
    lo, hi = log(1e-5), log(150.0)
    fac.SetPEGrid([exp(lo + (hi - lo) * i / (count - 1)) for i in range(count)])
    fac.RRTable("capture.rr.b", ["n4s", "n3d"], ["ion"])
    fac.PrintTable("capture.rr.b", "capture.rr", 1)


if __name__ == "__main__":
    if Path("capture.lev.b").exists():
        raise FileExistsError("use a fresh output directory")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rr-grid", type=int, required=True, choices=(32, 64))
    run(parser.parse_args().rr_grid)
