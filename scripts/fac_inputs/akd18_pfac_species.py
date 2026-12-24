# ruff: noqa: E501
"""AKD-18 pfac structure and Maxwellian-rate convergence runner (research only)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pfac import fac

SPECIES = {
    "ar1": {
        "g": "1s2 2s2 2p6 3s2 3p6",
        "s": "1s2 2s2 2p6 3s2 3p5 4s1",
        "p": "1s2 2s2 2p6 3s2 3p5 4p1",
        "d": "1s2 2s2 2p6 3s2 3p5 3d1",
        "s5": "1s2 2s2 2p6 3s2 3p5 5s1",
        "p5": "1s2 2s2 2p6 3s2 3p5 5p1",
        "d4": "1s2 2s2 2p6 3s2 3p5 4d1",
        "ion": "1s2 2s2 2p6 3s2 3p5",
    },
    "ar2": {
        "g": "1s2 2s2 2p6 3s2 3p5",
        "s": "1s2 2s2 2p6 3s2 3p4 4s1",
        "p": "1s2 2s2 2p6 3s2 3p4 4p1",
        "d": "1s2 2s2 2p6 3s2 3p4 3d1",
        "s5": "1s2 2s2 2p6 3s2 3p4 5s1",
        "p5": "1s2 2s2 2p6 3s2 3p4 5p1",
        "d4": "1s2 2s2 2p6 3s2 3p4 4d1",
        "ion": "1s2 2s2 2p6 3s2 3p4",
    },
    "ar3": {
        "g": "1s2 2s2 2p6 3s2 3p4",
        "s": "1s2 2s2 2p6 3s2 3p3 4s1",
        "p": "1s2 2s2 2p6 3s2 3p3 4p1",
        "d": "1s2 2s2 2p6 3s2 3p3 3d1",
        "s5": "1s2 2s2 2p6 3s2 3p3 5s1",
        "p5": "1s2 2s2 2p6 3s2 3p3 5p1",
        "d4": "1s2 2s2 2p6 3s2 3p3 4d1",
        "ion": "1s2 2s2 2p6 3s2 3p3",
    },
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--species", choices=sorted(SPECIES), required=True)
    parser.add_argument("--size", choices=("small", "large"), required=True)
    args = parser.parse_args()
    work = Path.cwd()
    work.mkdir(parents=True, exist_ok=True)
    cfg = SPECIES[args.species]
    groups = ["g", "s", "p", "d"] + (["s5", "p5", "d4"] if args.size == "large" else [])
    fac.SetAtom("Ar")
    for group in groups:
        fac.Config(cfg[group], group=group)
    fac.Config(cfg["ion"], group="ion")
    fac.ConfigEnergy(0)
    fac.OptimizeRadial(["g"])
    fac.ConfigEnergy(1)
    prefix = f"{args.species}_{args.size}"
    fac.Structure(f"{prefix}.lev.b", [*groups, "ion"])
    fac.MemENTable(f"{prefix}.lev.b")
    fac.PrintTable(f"{prefix}.lev.b", f"{prefix}.lev", 1)
    fac.CETable(f"{prefix}.ce.b", ["g"], ["s", "p", "d"])
    fac.CITable(f"{prefix}.ci.b", ["g"], ["ion"])
    te = [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5]
    fac.MaxwellRate(f"{prefix}.ce.b", f"{prefix}.cer", -1, -1, te)
    fac.MaxwellRate(f"{prefix}.ci.b", f"{prefix}.cir", -1, -1, te)
    (work / "pfac_meta.json").write_text(
        json.dumps(
            {
                "species": args.species,
                "size": args.size,
                "groups": groups,
                "configs": {group: cfg[group] for group in groups},
                "ion_config": cfg["ion"],
                "temperatures_eV": te,
                "outputs": [f"{prefix}.lev", f"{prefix}.cer", f"{prefix}.cir"],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"AKD18_PFAC_OK {args.species} {args.size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
