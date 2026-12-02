"""Synthetic two-surface 16-state forward comparison against saved single-surface cases."""

import argparse
import json
import math
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import Field

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.kinetics.wall_edge_flux import EdgeFluxInput
from arspectwin.kinetics.wall_edge_patches import edge_patch_processes
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from workflows.build_m2_balance_changes import BASE, ROOT
from workflows.build_m2_neutral_ion_assembly import ION
from workflows.build_m2_ngfsrdw_comparison import _rows
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.build_m2_wall_boundary import PARENT
from workflows.run_m2_return_comparison import validate_baseline

SAVED = ROOT / "reports/m2_multipatch_20261116_v0.1.0"


class Case(StrictModel):
    radius_m: float = Field(gt=0, allow_inf_nan=False)
    length_m: float = Field(gt=0, allow_inf_nan=False)
    reference_ion_density_m3: float = Field(gt=0, allow_inf_nan=False)
    total_nuclei_density_m3: float = Field(gt=0, allow_inf_nan=False)
    radial_ratio: float = Field(ge=0, allow_inf_nan=False)
    radial_speed_m_s: float = Field(ge=0, allow_inf_nan=False)
    axial_ratio: float = Field(ge=0, allow_inf_nan=False)
    axial_speed_m_s: float = Field(ge=0, allow_inf_nan=False)
    source_reference: str = Field(min_length=1)
    excited_fraction: float = Field(ge=0, le=1, allow_inf_nan=False)
    excited_state_id: str = Field(min_length=1)


def surfaces(case: Case) -> tuple[float, tuple[EdgeFluxInput, ...]]:
    r, length, n = case.radius_m, case.length_m, case.reference_ion_density_m3
    volume = math.pi * r * r * length
    return volume, (
        EdgeFluxInput(
            "radial",
            2 * math.pi * r * length,
            n,
            case.radial_ratio,
            case.radial_speed_m_s,
            1,
            (("ar-i-ground", 1),),
            case.source_reference,
        ),
        EdgeFluxInput(
            "axial",
            2 * math.pi * r * r,
            n,
            case.axial_ratio,
            case.axial_speed_m_s,
            1,
            (("ar-i-ground", 1),),
            case.source_reference,
        ),
    )


def run(config: Path, output: Path) -> None:
    case = Case.model_validate(read_json(config))
    source = []
    for parent, name in (
        (PARENT, "neutral-ion.manifest.json"),
        (BASE, "te2p5.manifest.json"),
        (SAVED, "manifest.json"),
    ):
        _, bindings = checked_parent(parent, name)
        source.extend(bindings)
    source = merge_sources(
        [
            *source,
            pin(config),
            pin(Path(__file__)),
            pin(ROOT / "workflows/run_m2_return_comparison.py"),
            pin(ROOT / "src/arspectwin/kinetics/wall_edge_patches.py"),
            pin(ROOT / "src/arspectwin/kinetics/wall_edge_flux.py"),
        ]
    )
    root = output.resolve()
    safe_output(root, [PARENT, BASE, SAVED, config])
    spec = read_json(BASE / "request.snapshot.json")
    validate_baseline(case, read_json(SAVED / "request.json"))
    atomic = load_atomic_snapshot(Path(spec["atomic_path"])).snapshot
    request = PopulationSpectrumRequest.model_validate(spec["spectrum_request"])
    volume, edges = surfaces(case)
    if case.excited_state_id in {"ar-i-ground", ION}:
        raise ValueError("excited return target must differ from ground and ion")
    branches = (
        ("ar-i-ground", 1 - case.excited_fraction),
        (case.excited_state_id, case.excited_fraction),
    )
    edges = tuple(replace(edge, neutral_branches=branches) for edge in edges)
    rows: list[dict[str, Any]] = []
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        source_bindings=source,
        population_solves=0,
        spectrum_forwards=0,
        rate_averages=0,
        direct_producer=pin(Path(__file__)),
        instrument_request_snapshot=pin(BASE / "request.snapshot.json"),
        pixel_coordinate="pixel_center_wavelength_nm",
        wavelength_medium=request.instrument.wavelength_medium.value,
    )
    atomic_json(root / "manifest.json", manifest)
    try:
        atomic_json(root / "request.json", case.model_dump(mode="json"))
        for index, policy in enumerate(("zero_onset", "clipped_table")):
            processes = tuple(
                RateProcess(
                    r["process_id"],
                    r["from_state"],
                    r["to_state"] or None,
                    float(r["rate_s"]),
                    r["process_group"],
                    r["process_type"],
                )
                for r in _rows(PARENT / "processes.csv")
                if r["onset_policy"] == policy
            )
            with np.load(PARENT / "matrices.npz", allow_pickle=False) as data:
                ids = tuple(str(x) for x in data[f"state_ids_{index}"])
                np.testing.assert_array_equal(
                    assemble_rate_matrix(ids, processes).matrix_s, data[f"matrix_{index}_s"]
                )
            wall = edge_patch_processes(ids, ion_state_id=ION, volume_m3=volume, edges=edges)
            system = assemble_rate_matrix(ids, (*processes, *wall))
            solution = solve_population(system, PopulationConstraint(case.total_nuclei_density_m3))
            manifest["population_solves"] += 1
            density = float(solution.population_m3[:-1].sum())
            if not math.isfinite(density) or density <= 0:
                raise ValueError("positive finite neutral density required")
            fraction = solution.population_m3[:-1] / density
            spectrum = simulate_population_spectrum(
                snapshot=atomic,
                state_ids=ids[:-1],
                population_fraction=fraction,
                request=request.model_copy(update={"total_argon_density_m3": density}),
            )
            manifest["spectrum_forwards"] += 1
            with np.load(SAVED / f"{policy}.npz", allow_pickle=False) as old:
                previous = old["population_m3"].copy()
                old_fraction = old["neutral_fraction"].copy()
                old_counts = old["expected_linear_counts"].copy()
            counts = spectrum.observation.expected_linear_counts
            np.savez_compressed(
                root / f"{policy}.npz",
                state_ids=np.array(ids),
                matrix_s=system.matrix_s,
                population_m3=solution.population_m3,
                neutral_fraction=fraction,
                expected_linear_counts=counts,
                pixel_center_wavelength_nm=spectrum.observation.pixel_centers_m * 1e9,
                line_radiance=spectrum.integrated_line_radiance_W_m2_sr,
            )
            rows.append(
                dict(
                    policy=policy,
                    wall_frequency_s=sum(p.rate_s for p in wall),
                    ion_density_m3=float(solution.population_m3[-1]),
                    old_ion_density_m3=float(previous[-1]),
                    neutral_fraction_l2=float(np.linalg.norm(fraction - old_fraction)),
                    counts_relative_l2=float(
                        np.linalg.norm(counts - old_counts) / np.linalg.norm(old_counts)
                    ),
                    relative_residual=solution.relative_residual,
                )
            )
        parallel_check(source)
        atomic_json(root / "summary.json", rows)
        manifest.update(
            status="completed",
            output_hashes={
                p.name: pin(p)["sha256"] for p in root.iterdir() if p.name != "manifest.json"
            },
        )
        manifest["content_sha256"] = digest(manifest)
        atomic_json(root / "manifest.json", manifest)
        print(json.dumps(rows, indent=2))
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        atomic_json(root / "manifest.json", manifest)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.config, args.output)
