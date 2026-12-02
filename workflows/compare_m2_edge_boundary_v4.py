"""Compare explicitly supplied edge parameters with saved synthetic 16-state cases."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from arspectwin.kinetics.system import RateProcess
from arspectwin.kinetics.wall_edge_flux import EdgeFluxInput
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_balance_changes import ROOT
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.build_m2_wall_boundary import PARENT, BoundaryCase, Experiment, solve_boundary

SAVED = ROOT / "reports/m2_wall_boundary_20261103_v0.1.0"


def edge_case(original: BoundaryCase, ratio: float, speed_m_s: float) -> BoundaryCase:
    """Convert one explicitly supplied edge assumption into the original solver contract."""
    edge = EdgeFluxInput(
        original.case_id,
        original.area_m2,
        original.reference_ion_density_m3,
        ratio,
        speed_m_s,
        original.recycling_fraction,
        ((original.return_state_id, 1.0),),
        original.source_reference,
    )
    patch = edge.to_wall_patch()
    return BoundaryCase.model_validate(
        {**original.model_dump(), "ion_flux_m2_s": patch.outward_ion_flux_m2_s}
    )


def run(output: Path, ratio: float, nominal_speed: float, slow_speed: float) -> None:
    config_path = ROOT / "configs/m2_wall_boundary_20261103.json"
    _, source_a = checked_parent(PARENT, "neutral-ion.manifest.json")
    _, source_b = checked_parent(SAVED, "wall-boundary.manifest.json")
    original = Experiment.model_validate(read_json(config_path))
    source = merge_sources(
        [
            *source_a,
            *source_b,
            pin(config_path),
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/kinetics/wall_edge_flux.py"),
        ]
    )
    root = output.resolve()
    safe_output(root, [PARENT, SAVED, config_path])
    rows = []
    for index, policy in enumerate(("zero_onset", "clipped_table")):
        with (PARENT / "processes.csv").open(encoding="utf-8", newline="") as stream:
            processes = tuple(
                RateProcess(
                    r["process_id"],
                    r["from_state"],
                    r["to_state"] or None,
                    float(r["rate_s"]),
                    r["process_group"],
                    r["process_type"],
                )
                for r in csv.DictReader(stream)
                if r["onset_policy"] == policy
            )
        with np.load(PARENT / "matrices.npz", allow_pickle=False) as data:
            ids = tuple(str(x) for x in data[f"state_ids_{index}"])
        for case in original.cases:
            speed = slow_speed if case.case_id == "closed_slow" else nominal_speed
            converted = edge_case(case, ratio, speed)
            result = solve_boundary(ids, processes, converted)
            saved = SAVED / f"{policy}-{case.case_id}.population.npz"
            with np.load(saved, allow_pickle=False) as data:
                matrix_delta = float(np.max(np.abs(result.system.matrix_s - data["matrix_s"])))
                population_delta = float(
                    np.max(np.abs(result.solution.population_m3 - data["population_m3"]))
                )
                matrix_equal = bool(np.array_equal(result.system.matrix_s, data["matrix_s"]))
                population_equal = bool(
                    np.array_equal(result.solution.population_m3, data["population_m3"])
                )
            rows.append(
                dict(
                    policy=policy,
                    case=case.case_id,
                    ratio=ratio,
                    speed_m_s=speed,
                    flux_m2_s=converted.ion_flux_m2_s,
                    matrix_equal=matrix_equal,
                    max_matrix_difference=matrix_delta,
                    population_equal=population_equal,
                    max_population_difference_m3=population_delta,
                )
            )
    root.mkdir(parents=True, exist_ok=False)
    report = dict(
        status="completed"
        if all(r["matrix_equal"] and r["population_equal"] for r in rows)
        else "completed_with_differences",
        scope="synthetic saved-case equivalence",
        scientific_assumption="explicit synthetic ratio and speed; no self-consistent transport",
        source_bindings=source,
        cases=rows,
        population_solves=len(rows),
        rate_averages=0,
        spectrum_forwards=0,
    )
    report["content_sha256"] = digest(report)
    atomic_json(root / "edge-comparison.json", report)
    print(
        json.dumps(
            dict(
                status=report["status"],
                cases=len(rows),
                all_matrix_equal=all(r["matrix_equal"] for r in rows),
                all_population_equal=all(r["population_equal"] for r in rows),
            )
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ratio", type=float, required=True)
    parser.add_argument("--nominal-speed", type=float, required=True)
    parser.add_argument("--slow-speed", type=float, required=True)
    args = parser.parse_args()
    run(args.output, args.ratio, args.nominal_speed, args.slow_speed)


if __name__ == "__main__":
    main()
