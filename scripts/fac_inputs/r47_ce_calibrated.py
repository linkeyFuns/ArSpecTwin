"""FAC 1.1.5 Ar I ground/metastable -> high-state collisional excitation.

Reproduces the AKD-82 neutral structure and computes low-group (g, s, p) to
high-group excitation Maxwellian rates. In ``calibrated`` mode, level energies
are corrected (``fac.CorrectEnergy``) to the frozen McElroy45 / NIST-aligned
values used by the CR model, removing the FAC threshold mismatch. Outputs are
research evidence only and are not admitted to a model.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pfac import fac

CONFIGS = {
    "g": "1s2 2s2 2p6 3s2 3p6",
    "s": "1s2 2s2 2p6 3s2 3p5 4s1",
    "p": "1s2 2s2 2p6 3s2 3p5 4p1",
    "d3": "1s2 2s2 2p6 3s2 3p5 3d1",
    "s5": "1s2 2s2 2p6 3s2 3p5 5s1",
    "p5": "1s2 2s2 2p6 3s2 3p5 5p1",
    "d4": "1s2 2s2 2p6 3s2 3p5 4d1",
    "d5": "1s2 2s2 2p6 3s2 3p5 5d1",
    "d6": "1s2 2s2 2p6 3s2 3p5 6d1",
    "f4": "1s2 2s2 2p6 3s2 3p5 4f1",
    "f5": "1s2 2s2 2p6 3s2 3p5 5f1",
    "g4": "1s2 2s2 2p6 3s2 3p5 4g1",
    "ion": "1s2 2s2 2p6 3s2 3p5",
}
LOW = ["g", "s", "p"]
HIGH = ["d3", "s5", "p5", "d4", "d5", "d6", "f4", "f5", "g4"]
ALL = [*LOW, *HIGH]
TEMPERATURES_EV = [
    1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75,
    3.0, 3.25, 3.5, 3.75, 4.0, 4.25, 4.5,
]
RADIAL_POINTS = 1500


def run(prefix: str, mode: str, calibration_path: Path | None) -> None:
    fac.SetAtom("Ar")
    fac.SetRadialGrid(RADIAL_POINTS)
    for group, configuration in CONFIGS.items():
        fac.Config(configuration, group=group)
    fac.ConfigEnergy(0)
    fac.OptimizeRadial(["g"])
    fac.ConfigEnergy(1)
    if mode == "calibrated":
        if calibration_path is None:
            raise ValueError("calibrated mode requires --calibration")
        payload = json.loads(calibration_path.read_text(encoding="utf-8"))
        corrections = payload["energies_by_fac_index"]
        indices = [int(key) for key in corrections]
        energies = [float(corrections[str(index)]) for index in indices]
        fac.CorrectEnergy(indices, energies, 0)
    elif mode != "baseline":
        raise ValueError(f"unknown mode: {mode}")
    fac.Structure(prefix + ".lev.b", ALL + ["ion"])
    fac.MemENTable(prefix + ".lev.b")
    fac.PrintTable(prefix + ".lev.b", prefix + ".lev", 1)
    fac.CETable(prefix + ".ce", LOW, HIGH)
    fac.MaxwellRate(prefix + ".ce", prefix + ".cer", -1, -1, TEMPERATURES_EV)
    print(f"R47_CE_OK {mode} {prefix}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--mode", choices=("baseline", "calibrated"), required=True)
    parser.add_argument("--calibration", type=Path)
    args = parser.parse_args()
    run(args.prefix, args.mode, args.calibration)


if __name__ == "__main__":
    main()
