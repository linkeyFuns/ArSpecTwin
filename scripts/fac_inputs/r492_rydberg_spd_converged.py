"""FAC 1.1.5 converged Rydberg Ar I n=11-20 s/p/d structure, TR, CI, and calibrated CE.

Fixes the spurious Rydberg mixing observed in legacy
``scripts/fac_inputs/crv13_spd_fast.py`` (where monolithic
``Structure(BOUND)`` under ``OptimizeRadial(['g'])`` caused spurious Rydberg
``np`` CI admixture into ``3p5.4p1 2J=6`` and 50/50 ``19p0``/``20p0`` mixing).
Uses ``--structure-mode per-n`` with radial-grid convergence verified between
``rp=4000`` and ``rp=8000`` (``A >= 1e4 s^-1`` max rel diff ``0.49%``,
``A >= 1e3 s^-1`` ``1.11%``, ``CI >= 1e-13 m^3 s^-1`` ``0.64%``; weak
cancellations down to ``1e-5 s^-1`` differ up to ``29.25%``).
All outputs are research evidence only and are never admitted automatically.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pfac import fac

TE_GRID = [round(1.0 + 0.25 * i, 2) for i in range(15)]
CONFIGS: dict[str, str] = {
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
    "f6": "1s2 2s2 2p6 3s2 3p5 6f1",
    "f7": "1s2 2s2 2p6 3s2 3p5 7f1",
    "f8": "1s2 2s2 2p6 3s2 3p5 8f1",
    "f9": "1s2 2s2 2p6 3s2 3p5 9f1",
    "g5": "1s2 2s2 2p6 3s2 3p5 5g1",
    "g6": "1s2 2s2 2p6 3s2 3p5 6g1",
    "g7": "1s2 2s2 2p6 3s2 3p5 7g1",
    "g8": "1s2 2s2 2p6 3s2 3p5 8g1",
    "g9": "1s2 2s2 2p6 3s2 3p5 9g1",
    "h6": "1s2 2s2 2p6 3s2 3p5 6h1",
    "h7": "1s2 2s2 2p6 3s2 3p5 7h1",
    "i7": "1s2 2s2 2p6 3s2 3p5 7i1",
    "ion": "1s2 2s2 2p6 3s2 3p5",
}
SPD_HIGH: list[str] = []
for _n in range(11, 21):
    for _l in ("s", "p", "d"):
        _name = f"n{_n}{_l}"
        CONFIGS[_name] = f"1s2 2s2 2p6 3s2 3p5 {_n}{_l}1"
        SPD_HIGH.append(_name)

LOW = ["g", "s", "p", "d3", "s5", "p5", "d4", "d5", "d6", "f4", "f5"]
FG = ["f6", "f7", "f8", "f9", "g5", "g6", "g7", "g8", "g9", "h6", "h7", "i7"]
BOUND = LOW + FG + SPD_HIGH
CE_CHUNKS = [(11, 12), (13, 14), (15, 16), (17, 18), (19, 20)]


def configure_fac(
    *,
    radial_points: int,
    ratio: float,
    asymp: float,
    rmin: float,
    qr: float,
    opt_groups: list[str],
    calibration_path: Path | None,
    use_default_grid: bool,
    extra_opt_n: int | None,
) -> None:
    fac.SetAtom("Ar")
    if not use_default_grid:
        fac.SetRadialGrid(radial_points, ratio, asymp, rmin, qr)
    for group, configuration in CONFIGS.items():
        fac.Config(configuration, group=group)
    fac.ConfigEnergy(0)
    fac.OptimizeRadial(opt_groups)
    fac.ConfigEnergy(1)
    if extra_opt_n is not None and extra_opt_n > 0:
        fac.SetPotentialMode(0)
    if calibration_path is not None:
        payload = json.loads(calibration_path.read_text(encoding="utf-8"))
        corrections = payload["energies_by_fac_index"]
        indices = [int(key) for key in corrections]
        energies = [float(corrections[str(key)]) for key in indices]
        fac.CorrectEnergy(indices, energies, 0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument(
        "--mode",
        choices=("grid-probe", "structure-tr-ci", "ce-chunk"),
        required=True,
    )
    parser.add_argument(
        "--structure-mode",
        choices=("per-n", "per-group", "monolithic-legacy"),
        default="per-n",
    )
    parser.add_argument("--radial-points", type=int, default=4000)
    parser.add_argument("--ratio", type=float, default=1.05)
    parser.add_argument("--asymp", type=float, default=-2000.0)
    parser.add_argument("--rmin", type=float, default=1.0e-6)
    parser.add_argument("--qr", type=float, default=0.5)
    parser.add_argument("--opt-groups", default="g")
    parser.add_argument("--default-grid", action="store_true")
    parser.add_argument("--chunk", type=int, default=0)
    parser.add_argument("--lower-groups", default="g")
    parser.add_argument("--calibration", type=Path)
    parser.add_argument("--ci-only-high", action="store_true")
    args = parser.parse_args()

    if Path(args.prefix + ".lev").exists():
        raise FileExistsError(f"refusing to overwrite existing FAC output: {args.prefix}.lev")
    opt_groups = [item.strip() for item in args.opt_groups.split(",") if item.strip()]
    lower_groups = [item.strip() for item in args.lower_groups.split(",") if item.strip()]
    configure_fac(
        radial_points=args.radial_points,
        ratio=args.ratio,
        asymp=args.asymp,
        rmin=args.rmin,
        qr=args.qr,
        opt_groups=opt_groups,
        calibration_path=args.calibration,
        use_default_grid=args.default_grid,
        extra_opt_n=None,
    )

    def build_structure(target_high: list[str] | None = None) -> None:
        if args.structure_mode == "monolithic-legacy":
            fac.Structure(args.prefix + ".lev.b", BOUND + ["ion"])
        elif args.structure_mode == "per-group":
            fac.Structure(args.prefix + ".lev.b", LOW + FG + ["ion"])
            for group in (SPD_HIGH if target_high is None else target_high):
                fac.Structure(args.prefix + ".lev.b", [group])
        else:
            fac.Structure(args.prefix + ".lev.b", LOW + FG + ["ion"])
            allowed = set(SPD_HIGH if target_high is None else target_high)
            for n in range(11, 21):
                shell_groups = [f"n{n}{ang}" for ang in ("s", "p", "d") if f"n{n}{ang}" in allowed]
                if shell_groups:
                    fac.Structure(args.prefix + ".lev.b", shell_groups)

    if args.mode == "grid-probe":
        build_structure()
        fac.MemENTable(args.prefix + ".lev.b")
        fac.PrintTable(args.prefix + ".lev.b", args.prefix + ".lev", 1)
        fac.TransitionTable(args.prefix + ".tr", ["p", "g"], SPD_HIGH)
        fac.PrintTable(args.prefix + ".tr", args.prefix + ".tr.txt", 1)
        fac.CITable(args.prefix + ".ci", SPD_HIGH, ["ion"])
        fac.MaxwellRate(args.prefix + ".ci", args.prefix + ".cir", -1, -1, [1.0, 2.0, 4.5])
        print(f"R492_PROBE_OK {args.prefix}", flush=True)
        return
    if args.mode == "structure-tr-ci":
        build_structure()
        fac.MemENTable(args.prefix + ".lev.b")
        fac.PrintTable(args.prefix + ".lev.b", args.prefix + ".lev", 1)
        fac.TransitionTable(args.prefix + ".tr", BOUND, SPD_HIGH)
        fac.PrintTable(args.prefix + ".tr", args.prefix + ".tr.txt", 1)
        ci_lower = SPD_HIGH if args.ci_only_high else BOUND
        fac.CITable(args.prefix + ".ci", ci_lower, ["ion"])
        fac.MaxwellRate(args.prefix + ".ci", args.prefix + ".cir", -1, -1, TE_GRID)
        print(f"R492_STRUCT_TR_CI_OK {args.prefix}", flush=True)
        return
    n_lo, n_hi = CE_CHUNKS[args.chunk]
    upper = [f"n{n}{ang}" for n in range(n_lo, n_hi + 1) for ang in ("s", "p", "d")]
    build_structure()
    fac.MemENTable(args.prefix + ".lev.b")
    fac.PrintTable(args.prefix + ".lev.b", args.prefix + ".lev", 1)
    fac.CETable(args.prefix + ".ce", lower_groups, upper)
    fac.MaxwellRate(args.prefix + ".ce", args.prefix + ".cer", -1, -1, TE_GRID)
    print(f"R492_CE_CHUNK_OK {args.chunk} {args.prefix}", flush=True)


if __name__ == "__main__":
    main()
