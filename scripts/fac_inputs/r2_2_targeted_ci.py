"""Reproduce the R2.2 argon CI probes in a new, empty working directory.

Run using the separately installed FAC/pFAC Python environment. Outputs are
theoretical candidates whose level identities and rate units require review.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from pfac import fac

CONFIGURATIONS = {
    "d": "1s2 2s2 2p6 3s2 3p4 3d1",
    "d4": "1s2 2s2 2p6 3s2 3p4 4d1",
    "g": "1s2 2s2 2p6 3s2 3p5",
    "ion": "1s2 2s2 2p6 3s2 3p4",
    "p": "1s2 2s2 2p6 3s2 3p4 4p1",
    "p5": "1s2 2s2 2p6 3s2 3p4 5p1",
    "s": "1s2 2s2 2p6 3s2 3p4 4s1",
    "s5": "1s2 2s2 2p6 3s2 3p4 5s1",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("correlation", "missing", "control"), required=True)
    args = parser.parse_args()
    if any(Path.cwd().glob("dense.*")):
        raise ValueError("run in an empty output directory")
    configs = dict(CONFIGURATIONS)
    if args.mode == "correlation":
        configs["ion_b"] = "1s2 2s2 2p6 3s1 3p5"
        configs["core"] = "1s2 2s2 2p6 3s1 3p6"
    fac.SetAtom("Ar")
    for group, configuration in configs.items():
        fac.Config(configuration, group=group)
    fac.ConfigEnergy(0)
    fac.OptimizeRadial(["g"])
    fac.ConfigEnergy(1)
    groups = ["g", "s", "p", "d", "s5", "p5", "d4"]
    if args.mode == "correlation":
        groups.append("core")
    groups.append("ion")
    if args.mode == "correlation":
        groups.append("ion_b")
    fac.Structure("dense.lev.b", groups)
    fac.MemENTable("dense.lev.b")
    fac.PrintTable("dense.lev.b", "dense.lev", 1)
    grid = [
        0.05000000000000001, 0.06533794754900049, 0.08538094779831877, 0.11157231777861001,
        0.14579812493878466, 0.19052300479985868, 0.24896764188982262, 0.32534069454391135,
        0.4251418647133092, 0.5555579371504494, 0.7259803071593394, 0.9486812646156831,
        1.239697734163579, 1.6199861106278934, 2.116931350526292, 2.766318990910431,
        3.614912102638194, 4.723818747128432, 6.172892430617253, 8.066482437145844,
        10.540948127663373, 13.774478317640074, 17.999922836656232, 23.52156028375002,
        30.737009441806233, 40.16586221443737, 52.48709997254578, 68.58798770010685,
        89.62796685682135, 117.12214794829104, 153.05041518943418, 200.0000000000001,
    ]
    fac.SetCIEGrid(grid)
    if args.mode == "correlation":
        fac.CITable("dense.ci.b", ["p", "d", "s5", "d4", "core"], ["ion", "ion_b"])
    elif args.mode == "missing":
        fac.CITable("dense.ci.b", [24, 29, 30, 33, 34, 35], [113, 114, 120])
    else:
        fac.CITable("dense.ci.b", [24, 29, 33], [112])
    fac.MaxwellRate("dense.ci.b", "dense.cir", -1, -1, [1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5])
    fac.PrintTable("dense.ci.b", "dense.ci.txt", 1)
    print(f"FAC_TARGETED_OK {args.mode}", flush=True)


if __name__ == "__main__":
    main()
