"""Bounded single FAC 1.1.5 ionic correlation probe for Ar II L017 (3s2 3p4 3d 2P J=1/2).

Adds ionic radial optimization and correlation configurations (``3s1 3p5 4p1``,
``3s2 3p3 3d2``, ``3s2 3p4 5p1``) beyond R4.9's expanded basis and writes
``.lev``, ``.mix``, and ionic E1 ``.tr`` tables for identity evaluation under
the exact unchanged ``IDENTITY_CRITERIA``. Research evidence only.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from pfac import fac

RADIAL_POINTS = 1500
IONIC = {
    "g1": "3s2 3p5",
    "a4s": "3s2 3p4 4s1",
    "a4p": "3s2 3p4 4p1",
    "a3d": "3s2 3p4 3d1",
    "a4d": "3s2 3p4 4d1",
    "a5s": "3s2 3p4 5s1",
    "a5p": "3s2 3p4 5p1",
    "a3s": "3s1 3p6",
    "c3s4p": "3s1 3p5 4p1",
    "c3p3d2": "3s2 3p3 3d2",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    args = parser.parse_args()
    if Path(args.prefix + ".lev").exists():
        raise FileExistsError(f"refusing to overwrite existing FAC probe: {args.prefix}.lev")
    fac.SetAtom("Ar")
    fac.Closed("1s 2s 2p")
    for group, configuration in IONIC.items():
        fac.Config(configuration, group=group)
    fac.SetCILevel(0)
    fac.ConfigEnergy(0)
    fac.OptimizeRadial(["g1", "a4s", "a3d", "a4p"])
    fac.ConfigEnergy(1)
    fac.SetRadialGrid(RADIAL_POINTS)
    fac.Structure(args.prefix + ".lev.b", list(IONIC))
    fac.MemENTable(args.prefix + ".lev.b")
    fac.PrintTable(args.prefix + ".lev.b", args.prefix + ".lev", 1)
    fac.BasisTable(args.prefix + ".mix")
    fac.TransitionTable(
        args.prefix + ".tr.b",
        ["g1", "a4s", "a4p", "a3d", "a3s"],
        ["a3d", "a4p", "a4d", "a5s", "a5p", "c3s4p", "c3p3d2"],
    )
    fac.PrintTable(args.prefix + ".tr.b", args.prefix + ".tr", 1)
    print(f"R492_L017_PROBE_OK {args.prefix}", flush=True)


if __name__ == "__main__":
    main()
