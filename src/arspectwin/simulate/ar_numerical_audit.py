"""Numerical convergence and credibility audits for coupled-CR theory outputs.

The canonical solver and transient integrator are not modified. Audits compare
their outputs against equilibrated independent linear algebra or tighter ODE
settings, record per-state and per-line errors, and flag values below declared
credibility floors as undecidable rather than reporting false precision.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.coupled_cr import (
    CoupledCRSystem,
    build_coupled_cr_system,
    solve_coupled_cr_steady,
)
from arspectwin.kinetics.transient_cr import (
    TransientPlasmaDrive,
    TransientRateMatrixProvider,
    solve_transient_cr,
)
from arspectwin.schemas import AtomicSnapshot

FloatArray = NDArray[np.float64]
PHOTON_ENERGY_FACTOR_J_M = float(6.62607015e-34 * 299792458.0)


@dataclass(frozen=True)
class SteadyAuditThresholds:
    canonical_clip_tolerance_fraction: float = 1.0e-12
    credible_population_fraction: float = 1.0e-10
    line_radiance_floor_fraction: float = 1.0e-12
    relative_error_tolerance: float = 1.0e-2


@dataclass(frozen=True)
class TransientAuditThresholds:
    credible_population_fraction: float = 1.0e-10
    line_radiance_floor_fraction: float = 1.0e-12
    relative_error_tolerance: float = 1.0e-2


def independent_equilibrated_matrix_solution(
    matrix_s: ArrayLike,
    *,
    total_population: float,
) -> tuple[FloatArray, float]:
    """Independent column-equilibrated augmented solve for a closed linear system."""

    if not math.isfinite(total_population) or total_population <= 0.0:
        raise ValueError("total_population must be positive and finite")
    matrix = np.asarray(matrix_s, dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[0] != matrix.shape[1] or matrix.shape[0] < 2:
        raise ValueError("matrix must be square with at least two states")
    if not np.all(np.isfinite(matrix)):
        raise ValueError("matrix must be finite")
    column_scale = np.max(np.abs(matrix), axis=0)
    column_scale = np.where(column_scale > 0.0, column_scale, 1.0)
    scaled = matrix / column_scale[np.newaxis, :]
    constraint = 1.0 / column_scale
    augmented = np.vstack((scaled, constraint[np.newaxis, :]))
    rhs = np.concatenate((
        np.zeros(matrix.shape[0], dtype=np.float64),
        np.asarray([total_population], dtype=np.float64),
    ))
    solution_y, _, _, _ = np.linalg.lstsq(augmented, rhs, rcond=None)
    for _ in range(3):
        population = solution_y / column_scale
        residual = matrix @ population
        correction_rhs = np.concatenate((
            -residual, np.asarray([0.0], dtype=np.float64),
        ))
        correction_y, _, _, _ = np.linalg.lstsq(
            augmented, correction_rhs, rcond=None,
        )
        solution_y = solution_y + correction_y
    population = np.asarray(solution_y / column_scale, dtype=np.float64)
    residual_norm = float(np.linalg.norm(matrix @ population))
    scale = max(
        float(np.linalg.norm(matrix, ord=2) * np.linalg.norm(population)),
        np.finfo(np.float64).tiny,
    )
    return population, residual_norm / scale


def independent_equilibrated_steady_solution(
    network: CoupledCRSystem,
    *,
    total_argon_m3: float,
) -> tuple[FloatArray, float]:
    """Independent column-equilibrated augmented solve with iterative refinement."""

    system = network.system
    if np.any(system.source_m3_s != 0.0):
        raise ValueError("independent closed audit requires zero source")
    return independent_equilibrated_matrix_solution(
        system.matrix_s, total_population=total_argon_m3,
    )


def _line_radiances(
    atomic: AtomicSnapshot,
    state_ids: Sequence[str],
    populations: Sequence[float],
    *,
    line_of_sight_m: float,
) -> dict[str, float]:
    lookup = dict(zip(state_ids, populations, strict=True))
    rows: dict[str, float] = {}
    for transition in atomic.transitions:
        upper = float(lookup.get(transition.upper_level_id, 0.0))
        wavelength_m = float(transition.wavelength_nm) * 1e-9
        rows[transition.transition_id] = (
            upper * line_of_sight_m * float(transition.einstein_a_s)
            * PHOTON_ENERGY_FACTOR_J_M / wavelength_m / (4.0 * math.pi)
        )
    return rows


def audit_steady_convergence(
    dataset: AtomicKineticDataset,
    *,
    electron_temperature_values_eV: Sequence[float],
    electron_density_values_m3: Sequence[float],
    total_argon_m3: float,
    line_of_sight_m: float = 0.05,
    process_ids: tuple[str, ...] | None = None,
    radiative_ids: tuple[str, ...] | None = None,
    thresholds: SteadyAuditThresholds | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Per-state and per-line numerical convergence/credibility rows."""

    policy = thresholds or SteadyAuditThresholds()
    selected_process_ids = (
        tuple(process.process_id for process in dataset.processes)
        if process_ids is None else process_ids
    )
    selected_radiative_ids = (
        tuple(transition.transition_id for transition in dataset.snapshot.transitions)
        if radiative_ids is None else radiative_ids
    )
    selected_radiative_set = set(selected_radiative_ids)
    state_rows: list[dict[str, Any]] = []
    line_rows: list[dict[str, Any]] = []
    atomic = dataset.snapshot
    for te in electron_temperature_values_eV:
        for ne in electron_density_values_m3:
            network = build_coupled_cr_system(
                dataset,
                process_ids=selected_process_ids,
                radiative_ids=selected_radiative_ids,
                electron_temperature_eV=float(te),
                electron_density_m3=float(ne),
            )
            canonical = solve_coupled_cr_steady(
                network, totals_m3={"Ar": float(total_argon_m3)},
            )
            reference, reference_residual = independent_equilibrated_steady_solution(
                network, total_argon_m3=float(total_argon_m3),
            )
            max_population = float(np.max(canonical))
            clip_floor = policy.canonical_clip_tolerance_fraction * max_population
            credible_floor = policy.credible_population_fraction * max_population
            canonical_lines = _line_radiances(
                atomic, network.system.state_ids, canonical.tolist(),
                line_of_sight_m=line_of_sight_m,
            )
            reference_lines = _line_radiances(
                atomic, network.system.state_ids, reference.tolist(),
                line_of_sight_m=line_of_sight_m,
            )
            active_line_values = [
                canonical_lines[transition.transition_id]
                for transition in atomic.transitions
                if transition.transition_id in selected_radiative_set
            ]
            max_line = max(active_line_values) if active_line_values else 0.0
            line_floor = policy.line_radiance_floor_fraction * max_line
            for index, state_id in enumerate(network.system.state_ids):
                canonical_value = float(canonical[index])
                reference_value = float(reference[index])
                absolute_error = abs(canonical_value - reference_value)
                relative_error = absolute_error / max(abs(reference_value), credible_floor)
                reasons: list[str] = []
                if canonical_value <= clip_floor:
                    reasons.append("canonical_at_or_below_solver_clip_floor")
                elif canonical_value <= credible_floor or reference_value <= credible_floor:
                    reasons.append("below_credible_population_floor")
                if relative_error > policy.relative_error_tolerance:
                    reasons.append("relative_error_exceeds_tolerance")
                if reference_value < 0.0:
                    reasons.append("negative_reference_population")
                state_rows.append({
                    "electron_temperature_eV": float(te),
                    "electron_density_m3": float(ne),
                    "state_id": state_id,
                    "canonical_population_m3": canonical_value,
                    "reference_population_m3": reference_value,
                    "absolute_error_m3": absolute_error,
                    "relative_error_scaled": relative_error,
                    "solver_clip_floor_m3": clip_floor,
                    "credible_population_floor_m3": credible_floor,
                    "reference_relative_residual": reference_residual,
                    "credibility": "credible" if not reasons else "undecidable",
                    "reasons": ";".join(reasons),
                })
            for transition in atomic.transitions:
                transition_id = transition.transition_id
                if transition_id not in selected_radiative_set:
                    continue
                canonical_radiance = canonical_lines[transition_id]
                reference_radiance = reference_lines[transition_id]
                absolute_error = abs(canonical_radiance - reference_radiance)
                relative_error = absolute_error / max(
                    abs(reference_radiance), line_floor,
                )
                upper_index = network.system.state_ids.index(transition.upper_level_id)
                reasons = []
                if canonical_radiance <= line_floor:
                    reasons.append("below_line_radiance_floor")
                if canonical[upper_index] <= credible_floor:
                    reasons.append("upper_population_below_credible_floor")
                if relative_error > policy.relative_error_tolerance:
                    reasons.append("relative_error_exceeds_tolerance")
                line_rows.append({
                    "electron_temperature_eV": float(te),
                    "electron_density_m3": float(ne),
                    "transition_id": transition_id,
                    "wavelength_nm": float(transition.wavelength_nm),
                    "canonical_radiance_W_m2_sr": canonical_radiance,
                    "reference_radiance_W_m2_sr": reference_radiance,
                    "absolute_error_W_m2_sr": absolute_error,
                    "relative_error_scaled": relative_error,
                    "line_radiance_floor_W_m2_sr": line_floor,
                    "credibility": "credible" if not reasons else "undecidable",
                    "reasons": ";".join(reasons),
                })
    return state_rows, line_rows


def audit_transient_convergence(
    provider: TransientRateMatrixProvider,
    drive: TransientPlasmaDrive,
    initial_populations_m3: ArrayLike,
    eval_times_s: ArrayLike,
    atomic: AtomicSnapshot,
    *,
    line_of_sight_m: float = 0.05,
    reference_method: Literal["Radau", "BDF"] = "Radau",
    reference_rtol: float = 1.0e-9,
    variants: tuple[tuple[Literal["Radau", "BDF"], float], ...] = (
        ("Radau", 1.0e-5),
        ("Radau", 1.0e-7),
        ("BDF", 1.0e-7),
    ),
    thresholds: TransientAuditThresholds | None = None,
    comparison_index: int = -1,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Compare transient state/line outputs across integrator tolerances and methods."""

    policy = thresholds or TransientAuditThresholds()
    times = np.asarray(eval_times_s, dtype=np.float64)
    reference = solve_transient_cr(
        provider,
        drive,
        initial_populations_m3=initial_populations_m3,
        eval_times_s=times,
        method=reference_method,
        rtol=reference_rtol,
        atol_rel=1.0e-16,
    )
    reference_populations = np.asarray(reference.populations_m3, dtype=np.float64)
    reference_final = reference_populations[comparison_index]
    total_density = float(drive.neutral_argon_density_m3)
    credible_population_floor = policy.credible_population_fraction * total_density
    reference_line_sums: list[float] = []
    for row in reference_populations:
        values = _line_radiances(
            atomic, reference.state_ids, row.tolist(),
            line_of_sight_m=line_of_sight_m,
        )
        reference_line_sums.append(float(sum(values.values())))
    peak_line = max(reference_line_sums) if reference_line_sums else 0.0
    line_floor = policy.line_radiance_floor_fraction * peak_line
    reference_final_lines = _line_radiances(
        atomic, reference.state_ids, reference_final.tolist(),
        line_of_sight_m=line_of_sight_m,
    )
    state_rows: list[dict[str, Any]] = []
    line_rows: list[dict[str, Any]] = []
    variant_summaries: list[dict[str, Any]] = []
    for method, rtol in variants:
        solution = solve_transient_cr(
            provider,
            drive,
            initial_populations_m3=initial_populations_m3,
            eval_times_s=times,
            method=method,
            rtol=rtol,
            atol_rel=1.0e-16,
        )
        population = np.asarray(solution.populations_m3[comparison_index], dtype=np.float64)
        variant_summaries.append({
            "method": method,
            "rtol": rtol,
            "max_conservation_error": float(solution.max_conservation_error),
            "min_raw_population_m3": float(solution.min_raw_population_m3),
            "nfev": int(solution.nfev),
        })
        for index, state_id in enumerate(reference.state_ids):
            reference_value = float(reference_final[index])
            variant_value = float(population[index])
            absolute_error = abs(variant_value - reference_value)
            relative_error = absolute_error / max(
                abs(reference_value), credible_population_floor,
            )
            reasons: list[str] = []
            if reference_value <= credible_population_floor:
                reasons.append("reference_below_credible_population_floor")
            if relative_error > policy.relative_error_tolerance:
                reasons.append("relative_error_exceeds_tolerance")
            state_rows.append({
                "method": method,
                "rtol": rtol,
                "state_id": state_id,
                "variant_population_m3": variant_value,
                "reference_population_m3": reference_value,
                "absolute_error_m3": absolute_error,
                "relative_error_scaled": relative_error,
                "credible_population_floor_m3": credible_population_floor,
                "credibility": "credible" if not reasons else "undecidable",
                "reasons": ";".join(reasons),
            })
        variant_lines = _line_radiances(
            atomic, reference.state_ids, population.tolist(),
            line_of_sight_m=line_of_sight_m,
        )
        for transition in atomic.transitions:
            transition_id = transition.transition_id
            reference_radiance = reference_final_lines[transition_id]
            variant_radiance = variant_lines[transition_id]
            absolute_error = abs(variant_radiance - reference_radiance)
            relative_error = absolute_error / max(abs(reference_radiance), line_floor)
            upper_index = reference.state_ids.index(transition.upper_level_id)
            reasons = []
            if reference_radiance <= line_floor:
                reasons.append("below_peak_relative_line_floor")
            if float(reference_final[upper_index]) <= credible_population_floor:
                reasons.append("upper_population_below_credible_floor")
            if relative_error > policy.relative_error_tolerance:
                reasons.append("relative_error_exceeds_tolerance")
            line_rows.append({
                "method": method,
                "rtol": rtol,
                "transition_id": transition_id,
                "wavelength_nm": float(transition.wavelength_nm),
                "variant_radiance_W_m2_sr": variant_radiance,
                "reference_radiance_W_m2_sr": reference_radiance,
                "absolute_error_W_m2_sr": absolute_error,
                "relative_error_scaled": relative_error,
                "line_radiance_floor_W_m2_sr": line_floor,
                "credibility": "credible" if not reasons else "undecidable",
                "reasons": ";".join(reasons),
            })
    summary = {
        "reference_method": reference_method,
        "reference_rtol": reference_rtol,
        "comparison_time_s": float(times[comparison_index]),
        "reference_max_conservation_error": float(reference.max_conservation_error),
        "reference_min_raw_population_m3": float(reference.min_raw_population_m3),
        "peak_total_line_radiance_W_m2_sr": peak_line,
        "line_radiance_floor_W_m2_sr": line_floor,
        "credible_population_floor_m3": credible_population_floor,
        "variants": variant_summaries,
    }
    return state_rows, line_rows, summary


__all__ = [
    "SteadyAuditThresholds",
    "TransientAuditThresholds",
    "audit_steady_convergence",
    "audit_transient_convergence",
    "independent_equilibrated_matrix_solution",
    "independent_equilibrated_steady_solution",
]
