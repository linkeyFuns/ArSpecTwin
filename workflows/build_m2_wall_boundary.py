"""Explicit synthetic wall closures on saved sixteen-state argon networks."""

import argparse
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.kinetics.particle_balance import ParticleBalance, particle_balance
from arspectwin.kinetics.system import (
    PopulationConstraint,
    PopulationSolution,
    RateProcess,
    RateSystem,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.kinetics.wall_recycling import WallPatchFlux, frozen_wall_processes
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from workflows.build_m2_balance_changes import BASE, CLIPPED, ROOT, ZERO
from workflows.build_m2_neutral_ion_assembly import ION
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import checked_parent

PARENT = ROOT / "reports/m2_neutral_ion_assembly_20261103_v0.1.0"


class BoundaryCase(StrictModel):
    case_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    mode: Literal["closed_total", "open_supply"]
    volume_m3: float = Field(gt=0, allow_inf_nan=False)
    area_m2: float = Field(gt=0, allow_inf_nan=False)
    ion_flux_m2_s: float = Field(gt=0, allow_inf_nan=False)
    reference_ion_density_m3: float = Field(gt=0, allow_inf_nan=False)
    recycling_fraction: float = Field(ge=0, le=1, allow_inf_nan=False)
    return_state_id: str = Field(min_length=1)
    source_reference: str = Field(min_length=1)
    total_nuclei_density_m3: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    ground_source_m3_s: float | None = Field(default=None, gt=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def closure_contract(self) -> "BoundaryCase":
        if self.mode == "closed_total":
            valid = (
                self.recycling_fraction == 1
                and self.total_nuclei_density_m3 is not None
                and self.ground_source_m3_s is None
            )
        else:
            valid = (
                self.recycling_fraction < 1
                and self.total_nuclei_density_m3 is None
                and self.ground_source_m3_s is not None
            )
        if not valid:
            raise ValueError(
                "closed total requires full return; open supply requires partial return"
            )
        return self


class Experiment(StrictModel):
    schema_version: Literal["1.0.0"]
    simulation_assumption_only: Literal[True]
    assumption_notes: tuple[str, ...] = Field(min_length=1)
    cases: tuple[BoundaryCase, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_cases(self) -> "Experiment":
        if len({c.case_id for c in self.cases}) != len(self.cases):
            raise ValueError("unique case IDs required")
        return self


@dataclass(frozen=True)
class BoundaryResult:
    system: RateSystem
    processes: tuple[RateProcess, ...]
    solution: PopulationSolution
    balance: ParticleBalance
    neutral_density_m3: float
    neutral_fraction: NDArray[np.float64]


def solve_boundary(
    state_ids: tuple[str, ...], processes: tuple[RateProcess, ...], case: BoundaryCase
) -> BoundaryResult:
    """Solve one explicit closure; project neutrals without discarding their density."""
    if state_ids[-1:] != (ION,) or "ar-i-ground" not in state_ids[:-1]:
        raise ValueError("neutral states followed by the registered aggregate ion required")
    patch = WallPatchFlux(
        "surface",
        case.area_m2,
        case.ion_flux_m2_s,
        case.recycling_fraction,
        ((case.return_state_id, 1.0),),
        case.source_reference,
    )
    wall = frozen_wall_processes(
        state_ids,
        ion_state_id=ION,
        reference_ion_density_m3=case.reference_ion_density_m3,
        volume_m3=case.volume_m3,
        patches=(patch,),
    )
    all_processes = processes + wall
    source = np.zeros(len(state_ids))
    source[state_ids.index("ar-i-ground")] = case.ground_source_m3_s or 0.0
    system = assemble_rate_matrix(state_ids, all_processes, source)
    constraint = (
        PopulationConstraint(case.total_nuclei_density_m3)
        if case.total_nuclei_density_m3 is not None
        else None
    )
    solution = solve_population(system, constraint)
    neutral = solution.population_m3[:-1]
    density = float(neutral.sum())
    if density <= 0 or not np.isfinite(density):
        raise ValueError("positive finite neutral density required for spectrum projection")
    ledger = particle_balance(state_ids, solution.population_m3, all_processes, source)
    return BoundaryResult(system, all_processes, solution, ledger, density, neutral / density)


def build(config_path: Path, output: Path) -> dict[str, Any]:
    no_links(config_path.absolute())
    experiment = Experiment.model_validate(read_json(config_path))
    sources = []
    for parent, name in (
        (PARENT, "neutral-ion.manifest.json"),
        (BASE, "te2p5.manifest.json"),
        (ZERO, "joint-condition.manifest.json"),
        (CLIPPED, "joint-policy.manifest.json"),
    ):
        _, bound = checked_parent(parent, name)
        sources.extend(bound)
    sources.append(pin(config_path))
    for relative in (
        "workflows/build_m2_wall_boundary.py",
        "tests/test_wall_boundary.py",
        "src/arspectwin/kinetics/wall_recycling.py",
        "src/arspectwin/kinetics/system.py",
        "src/arspectwin/kinetics/particle_balance.py",
        "src/arspectwin/simulate/m2_population_spectrum_checked.py",
        "src/arspectwin/simulate/m2_population_spectrum.py",
    ):
        sources.append(pin(ROOT / relative))
    sources = merge_sources(sources)
    spec = read_json(BASE / "request.snapshot.json")
    atomic = load_atomic_snapshot(Path(spec["atomic_path"])).snapshot
    request = PopulationSpectrumRequest.model_validate(spec["spectrum_request"])
    summaries = read_json(PARENT / "summary.json")["cases"]
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [PARENT, BASE, ZERO, CLIPPED, config_path])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("new independent output required")
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=sources,
        new_rate_averages=0,
        population_solve_attempts=0,
        population_solves=0,
        full_spectrum_forward_attempts=0,
        full_spectrum_forwards=0,
        completed_cases=[],
        simulation_assumption_only=True,
        default_promoted=False,
        electron_density_prescribed=True,
        charge_balance_solved=False,
        energy_balance_solved=False,
    )
    manifest = root / "wall-boundary.manifest.json"
    atomic_json(manifest, m)
    stem = ""
    state: dict[str, Any] = {}
    try:
        atomic_json(root / "request.snapshot.json", experiment.model_dump(mode="json"))
        rows: list[dict[str, Any]] = []
        for i, policy_info in enumerate(summaries):
            policy = policy_info["onset_policy"]
            parent = {"zero_onset": ZERO, "clipped_table": CLIPPED}[policy]
            coordinates = read_json(parent / "joint/request.snapshot.json")["config"]
            expected = dict(
                schema_version="1.0.0",
                temperature_eV=2.5,
                electron_density_m3=2e16,
                beta_1s4=0.02,
                beta_1s2=0.2,
                onset_policy=policy,
            )
            if coordinates != expected:
                raise ValueError("exact saved joint coordinates required")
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
            with np.load(PARENT / "matrices.npz", allow_pickle=False) as z:
                ids = tuple(str(s) for s in z[f"state_ids_{i}"])
                matrix = z[f"matrix_{i}_s"].copy()
            if len(ids) != 16 or len(processes) != 140:
                raise ValueError("registered sixteen-state/140-process parent required")
            np.testing.assert_array_equal(assemble_rate_matrix(ids, processes).matrix_s, matrix)
            with np.load(parent / "joint/spectra.npz", allow_pickle=False) as z:
                reference_fraction = z["population_fraction"].copy()
            for case in experiment.cases:
                stem = f"{policy}-{case.case_id}"
                state = dict(
                    status="running",
                    error=None,
                    onset_policy=policy,
                    case=case.model_dump(mode="json"),
                    coordinates=coordinates,
                )
                atomic_json(root / f"{stem}.state.json", state)
                m["population_solve_attempts"] += 1
                result = solve_boundary(ids, processes, case)
                m["population_solves"] += 1
                np.savez_compressed(
                    root / f"{stem}.population.npz",
                    state_ids=np.array(ids),
                    matrix_s=result.system.matrix_s,
                    source_m3_s=result.system.source_m3_s,
                    population_m3=result.solution.population_m3,
                    neutral_fraction=result.neutral_fraction,
                )
                atomic_json(root / f"{stem}.balance.json", asdict(result.balance))
                _csv(root / f"{stem}.processes.csv", [asdict(p) for p in result.processes])
                atomic_json(manifest, m)
                spectrum_request = request.model_copy(
                    update={"total_argon_density_m3": result.neutral_density_m3}
                )
                m["full_spectrum_forward_attempts"] += 1
                spectrum = simulate_population_spectrum(
                    snapshot=atomic,
                    state_ids=ids[:-1],
                    population_fraction=result.neutral_fraction,
                    request=spectrum_request,
                )
                m["full_spectrum_forwards"] += 1
                atomic_json(
                    root / f"{stem}.spectrum-request.json", spectrum_request.model_dump(mode="json")
                )
                np.savez_compressed(
                    root / f"{stem}.spectrum.npz",
                    transition_ids=np.array([t.transition_id for t in atomic.transitions]),
                    line_radiance_W_m2_sr=spectrum.integrated_line_radiance_W_m2_sr,
                    pixel_centers_m=spectrum.observation.pixel_centers_m,
                    expected_linear_counts=spectrum.observation.expected_linear_counts,
                )
                nu = case.area_m2 * case.ion_flux_m2_s / case.volume_m3
                nu /= case.reference_ion_density_m3
                ion = float(result.solution.population_m3[-1])
                rows.append(
                    dict(
                        onset_policy=policy,
                        case_id=case.case_id,
                        mode=case.mode,
                        wall_frequency_s=nu,
                        recycling_fraction=case.recycling_fraction,
                        ion_density_m3=ion,
                        neutral_density_m3=result.neutral_density_m3,
                        nuclei_density_m3=result.balance.total_density_m3,
                        ion_to_prescribed_electron_density=ion / 2e16,
                        ion_density_to_reference=ion / case.reference_ion_density_m3,
                        implied_ion_flux_m2_s=case.ion_flux_m2_s
                        * ion
                        / case.reference_ion_density_m3,
                        total_source_m3_s=result.balance.total_source_m3_s,
                        total_loss_m3_s=result.balance.total_loss_m3_s,
                        total_derivative_m3_s=result.balance.total_derivative_m3_s,
                        accounting_error_m3_s=result.balance.accounting_error_m3_s,
                        relative_residual=result.solution.relative_residual,
                        condition_number=result.solution.condition_number,
                        neutral_fraction_relative_l2=float(
                            np.linalg.norm(result.neutral_fraction - reference_fraction)
                            / np.linalg.norm(reference_fraction)
                        ),
                        density_ratio_to_saved_neutral_reference=result.neutral_density_m3
                        / request.total_argon_density_m3,
                        saturated_pixels=spectrum.diagnostics["saturated_pixels"],
                    )
                )
                state.update(status="completed", diagnostics=spectrum.diagnostics)
                atomic_json(root / f"{stem}.state.json", state)
                m["completed_cases"].append(stem)
                atomic_json(manifest, m)
        _csv(root / "summary.csv", rows)
        parallel_check(sources)
        m.update(
            status="completed",
            output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir() if p != manifest},
        )
        m["content_sha256"] = digest(m)
        atomic_json(manifest, m)
        return m
    except Exception as exc:
        if stem and state.get("status") == "running":
            state.update(status="failed", error=str(exc))
            atomic_json(root / f"{stem}.state.json", state)
        m.update(status="failed", error=str(exc))
        atomic_json(manifest, m)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.config, args.output)
