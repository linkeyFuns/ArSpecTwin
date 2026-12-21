"""Batch synthetic coupled-CR virtual experiments and local sensitivity analysis.

Directly reuses the existing project-wide Jacobian/Fisher/SVD/correlation
components (``identifiability.local`` via ``scene_identifiability``), the six-category
uncertainty budget (``infer.uncertainty``) and the parameterized experiment contract.
No duplicate mathematics stack is introduced; all observations are synthetic and
missing uncertainty sources are explicitly recorded as unknown.
"""

from __future__ import annotations

import json
import time
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import product
from math import isfinite
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.identifiability.local import FisherDiagnostics, SvdDiagnostics
from arspectwin.identifiability.scene_identifiability import (
    LocalIdentifiabilityReport,
    analyze_local_identifiability,
)
from arspectwin.infer.uncertainty import (
    UncertaintyBudgetReport,
    UncertaintySourceRecord,
    build_uncertainty_budget,
)
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ParameterSpec,
)
from arspectwin.simulate.coupled_cr_experiment import (
    CoupledCRExperimentSpec,
    _dataset_of,
    bind_coupled_cr_inference_problem,
    coupled_cr_experiment_identity,
    evaluate_coupled_cr_experiment,
    make_coupled_cr_observation,
)
from arspectwin.simulate.coupled_cr_forward import (
    _array_sha256,
    _canonical_sha256,
    _instrument_model_payload,
)
from arspectwin.spectra.lines import line_centers_for_medium

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]

_SUPPORTED_SCAN_PARAMETERS = frozenset({
    "electron_temperature_eV", "electron_density_m3", "initial_population_scale",
    "pulse_duration_s", "instrument_exposure_s",
    "instrument_conversion_counts_m2_sr_per_joule", "instrument_ilsf_fwhm_m",
})


@dataclass(frozen=True)
class CoupledCRScanAxis:
    name: str
    unit: str
    values: tuple[float, ...]


@dataclass(frozen=True)
class CoupledCRScanDataset:
    dataset_id: str
    experiment_id: str
    axes: tuple[CoupledCRScanAxis, ...]
    parameter_cases: tuple[tuple[tuple[str, float], ...], ...]
    success_mask: BoolArray
    failure_reasons: tuple[str | None, ...]
    expected_counts: FloatArray
    sampled_counts: FloatArray
    pixel_centers_m: FloatArray
    seed: int | None
    elapsed_s: float
    lineage: dict[str, str]
    scientific_validation: Literal["not_validated"] = "not_validated"


@dataclass(frozen=True)
class CoupledCRSensitivityReport:
    problem_id: str
    parameter_names: tuple[str, ...]
    parameter_units: tuple[str, ...]
    evaluation_physical: dict[str, float]
    identifiability: LocalIdentifiabilityReport
    uncertainty_budget: UncertaintyBudgetReport
    observation_noise_status: Literal["quantified_synthetic", "unknown_unit_weight"]
    line_transition_ids: tuple[str, ...]
    line_sensitivity: FloatArray
    line_coverage_status: tuple[str, ...]
    line_valid_channel_counts: tuple[int, ...]
    band_sensitivity: FloatArray
    band_bounds_m: FloatArray
    data_svd: SvdDiagnostics
    data_fisher: FisherDiagnostics
    locality_caveat: str = (
        "Local Jacobian/Fisher/SVD describes only the nominal synthetic operating point; "
        "full local rank is not global identifiability or experimental validation."
    )


def _baseline_lineage(
    spec: CoupledCRExperimentSpec, baseline_params: Mapping[str, float], seed: int | None,
) -> dict[str, str]:
    dataset = _dataset_of(spec)
    if spec.instrument_model is None:
        raise ValueError("experiment spec requires an instrument_model")
    identity = coupled_cr_experiment_identity(spec, baseline_params)
    return {
        "experiment_id": spec.experiment_id,
        "mode": spec.mode,
        "origin": dataset.origin,
        "state_basis_sha256": _canonical_sha256(dataset.snapshot.model_dump(mode="json")),
        "kinetics_payload_sha256": identity.kinetics_payload_sha256,
        "kinetics_rate_table_sha256": identity.rate_table_sha256,
        "experiment_identity_sha256": identity.identity_sha256,
        "optical_depth_source_kind": identity.optical_depth_source_kind,
        "transfer_mode": identity.transfer_mode,
        "baseline_instrument_model_sha256": identity.baseline_instrument_sha256,
        "effective_instrument_model_sha256": identity.effective_instrument_sha256,
        "instrument_model_sha256": _canonical_sha256(
            _instrument_model_payload(spec.instrument_model)
        ),
        "process_ids": ",".join(spec.process_ids),
        "radiative_ids": ",".join(spec.radiative_ids),
        "baseline_parameters": json.dumps(
            dict(sorted(baseline_params.items())), separators=(",", ":"),
        ),
        "seed": "" if seed is None else str(seed),
        "scientific_validation": "not_validated",
    }


def run_coupled_cr_virtual_experiment_scan(
    spec: CoupledCRExperimentSpec,
    axes: tuple[CoupledCRScanAxis, ...],
    *,
    baseline_params: Mapping[str, float] | None = None,
    seed: int | None = None,
) -> CoupledCRScanDataset:
    """Run a deterministic Cartesian parameter scan with failure retention and lineage."""

    if not axes:
        raise ValueError("at least one scan axis is required")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or seed < 0):
        raise ValueError("seed must be a nonnegative integer or None")
    names = [axis.name for axis in axes]
    if len(set(names)) != len(names):
        raise ValueError("scan axis names must be unique")
    if not set(names) <= _SUPPORTED_SCAN_PARAMETERS:
        unsupported = sorted(set(names) - _SUPPORTED_SCAN_PARAMETERS)
        raise ValueError(f"unsupported scan axis names: {unsupported}")
    for axis in axes:
        if not axis.unit.strip():
            raise ValueError(f"scan axis {axis.name} requires a unit")
        if not axis.values or any(
            isinstance(value, bool) or not isfinite(float(value)) for value in axis.values
        ):
            raise ValueError(f"scan axis {axis.name} requires finite values")
    baseline = dict(baseline_params or {})
    if not set(baseline) <= _SUPPORTED_SCAN_PARAMETERS:
        raise ValueError("unsupported baseline parameter name")
    if set(baseline) & set(names):
        raise ValueError("baseline parameters cannot duplicate scanned axes")
    started = time.perf_counter()
    axis_values = [axis.values for axis in axes]
    cases: list[tuple[tuple[str, float], ...]] = []
    statuses: list[bool] = []
    failures: list[str | None] = []
    expected_rows: list[FloatArray] = []
    sampled_rows: list[FloatArray] = []
    pixel_centers: FloatArray | None = None
    for case_index, combination in enumerate(product(*axis_values)):
        params = dict(baseline)
        params.update({
            axis.name: float(value)
            for axis, value in zip(axes, combination, strict=True)
        })
        cases.append(tuple(sorted(params.items())))
        case_seed: int | None = None
        if seed is not None:
            state = np.random.SeedSequence([seed, case_index]).generate_state(1, dtype=np.uint64)
            case_seed = int(state[0] & np.uint64(0x7FFF_FFFF))
        try:
            prediction = evaluate_coupled_cr_experiment(spec, params, seed=case_seed)
        except ValueError as error:
            statuses.append(False)
            failures.append(str(error))
            expected_rows.append(np.zeros(0, dtype=np.float64))
            sampled_rows.append(np.zeros(0, dtype=np.float64))
            continue
        pixel_centers = prediction.pixel_centers_m
        statuses.append(True)
        failures.append(None)
        expected_rows.append(prediction.expected_counts)
        sampled_rows.append(prediction.sampled_counts)
    success = np.asarray(statuses, dtype=np.bool_)
    if pixel_centers is None:
        if spec.instrument_model is None:
            raise ValueError("experiment spec requires an instrument_model")
        pixel_centers = spec.instrument_model.pixel_centers_m
    shape = (len(cases), int(pixel_centers.size))
    expected = np.zeros(shape, dtype=np.float64)
    sampled = np.zeros(shape, dtype=np.float64)
    for index in np.flatnonzero(success):
        expected[index] = expected_rows[int(index)]
        sampled[index] = sampled_rows[int(index)]
    elapsed = time.perf_counter() - started
    lineage = _baseline_lineage(spec, baseline_params or {}, seed)
    identity_payload = {
        "axes": [(axis.name, axis.unit, axis.values) for axis in axes],
        "baseline": baseline,
        "cases": cases,
        "statuses": statuses,
        "failures": failures,
        "lineage": lineage,
        "expected_sha256": _array_sha256(expected),
        "sampled_sha256": _array_sha256(sampled),
    }
    dataset_id = _canonical_sha256(identity_payload)
    return CoupledCRScanDataset(
        dataset_id=dataset_id,
        experiment_id=spec.experiment_id,
        axes=axes,
        parameter_cases=tuple(cases),
        success_mask=success,
        failure_reasons=tuple(failures),
        expected_counts=expected,
        sampled_counts=sampled,
        pixel_centers_m=np.asarray(pixel_centers, dtype=np.float64),
        seed=seed,
        elapsed_s=elapsed,
        lineage=lineage,
    )


def _unknown_observation_budget(
    budget: UncertaintyBudgetReport, observation_noise_std: float | None,
) -> UncertaintyBudgetReport:
    if observation_noise_std is not None:
        return budget
    sources = dict(budget.sources)
    sources["observation_statistical_noise"] = UncertaintySourceRecord(
        category="observation_statistical_noise",
        status="unknown",
        method="observation_noise_unspecified",
        summary_note=(
            "Synthetic observation noise std was not provided; unit weights were used only "
            "for local sensitivity geometry. Observation-noise uncertainty is unknown."
        ),
    )
    return UncertaintyBudgetReport(
        problem_id=budget.problem_id,
        parameter_names=budget.parameter_names,
        parameter_units=budget.parameter_units,
        sources=sources,
        complete_scientific_uncertainty_quantified=False,
        caveats=budget.caveats + (
            "Observation noise distribution was not specified; do not interpret unit-weighted "
            "local covariance as a calibrated measurement uncertainty.",
        ),
    )


def analyze_coupled_cr_sensitivity(
    spec: CoupledCRExperimentSpec,
    *,
    problem_id: str,
    parameter_specs: tuple[ParameterSpec, ...],
    baseline_values: Mapping[str, float],
    observation: DiagnosticObservation | None = None,
    observation_noise_std_counts: float | None = None,
    relative_steps: float = 1e-5,
    relative_threshold: float = 1e-8,
    line_window_m: float = 5.0e-9,
    band_count: int = 4,
    calibration_record: UncertaintySourceRecord | None = None,
    atomic_data_record: UncertaintySourceRecord | None = None,
    numerical_record: UncertaintySourceRecord | None = None,
    model_approx_record: UncertaintySourceRecord | None = None,
) -> CoupledCRSensitivityReport:
    """Compute standardized local Jacobian, Fisher, SVD, correlations and line/band sensitivity."""

    if not isfinite(line_window_m) or line_window_m <= 0.0:
        raise ValueError("line_window_m must be positive and finite")
    if isinstance(band_count, bool) or not isinstance(band_count, int) or band_count < 1:
        raise ValueError("band_count must be a positive integer")
    if observation_noise_std_counts is not None and (
        isinstance(observation_noise_std_counts, bool)
        or not isfinite(observation_noise_std_counts)
        or observation_noise_std_counts <= 0.0
    ):
        raise ValueError("observation_noise_std_counts must be positive and finite or None")
    free = tuple(item for item in parameter_specs if item.role == "free")
    if not free:
        raise ValueError("sensitivity requires at least one free parameter")
    evaluation = {
        item.name: float(baseline_values.get(item.name, item.value)) for item in free
    }
    if observation is None:
        observation = make_coupled_cr_observation(
            spec,
            baseline_values,
            observation_id=f"{problem_id}-observation",
            noisy_seed=None,
            noise_model="noise_free_uniform",
            variance_floor_counts2=(
                1.0 if observation_noise_std_counts is None
                else float(observation_noise_std_counts) ** 2
            ),
        )
    bound: BoundInferenceProblem = bind_coupled_cr_inference_problem(
        spec,
        observation,
        problem_id=problem_id,
        parameter_specs=parameter_specs,
    )
    ident = analyze_local_identifiability(
        bound,
        evaluation_physical=evaluation,
        relative_steps=relative_steps,
        relative_threshold=relative_threshold,
    )
    budget = build_uncertainty_budget(
        bound,
        evaluation_physical=evaluation,
        identifiability=ident,
        calibration_record=calibration_record,
        atomic_data_record=atomic_data_record,
        numerical_record=numerical_record,
        model_approx_record=model_approx_record,
    )
    budget = _unknown_observation_budget(budget, observation_noise_std_counts)
    dataset = _dataset_of(spec)
    radiative = set(spec.radiative_ids)
    transitions = tuple(
        item for item in dataset.snapshot.transitions if item.transition_id in radiative
    )
    if not transitions:
        raise ValueError("sensitivity requires selected radiative transitions")
    line_centers, _ = line_centers_for_medium(transitions, spec.wavelength_medium)
    valid_mask = observation.valid_mask
    valid_centers = np.asarray(observation.coordinate_m[valid_mask], dtype=np.float64)
    jacobian = np.asarray(ident.standardized_jacobian, dtype=np.float64)
    if jacobian.shape != (valid_centers.size, len(free)):
        raise ValueError("standardized Jacobian shape does not match valid observation channels")
    line_sensitivity = np.full((len(transitions), len(free)), np.nan, dtype=np.float64)
    line_status: list[str] = []
    line_counts: list[int] = []
    coordinate_min = float(np.min(valid_centers))
    coordinate_max = float(np.max(valid_centers))
    for line_index, center in enumerate(line_centers):
        center_value = float(center)
        mask = np.abs(valid_centers - center_value) <= line_window_m
        count = int(np.count_nonzero(mask))
        if count == 0:
            status = (
                "not_computable"
                if center_value < coordinate_min or center_value > coordinate_max
                else "insufficient_coverage"
            )
            line_status.append(status)
            line_counts.append(0)
            continue
        line_status.append("covered")
        line_counts.append(count)
        line_sensitivity[line_index] = np.sqrt(np.mean(jacobian[mask] ** 2, axis=0))
    order = np.argsort(valid_centers, kind="stable")
    sorted_centers = valid_centers[order]
    sorted_jacobian = jacobian[order]
    actual_bands = min(band_count, sorted_centers.size)
    chunks = np.array_split(np.arange(sorted_centers.size), actual_bands)
    band_sensitivity = np.zeros((actual_bands, len(free)), dtype=np.float64)
    band_bounds = np.zeros((actual_bands, 2), dtype=np.float64)
    for band_index, chunk in enumerate(chunks):
        if chunk.size == 0:
            continue
        band_sensitivity[band_index] = np.sqrt(
            np.mean(sorted_jacobian[chunk] ** 2, axis=0)
        )
        band_bounds[band_index] = (
            float(sorted_centers[chunk[0]]), float(sorted_centers[chunk[-1]]),
        )
    return CoupledCRSensitivityReport(
        problem_id=problem_id,
        parameter_names=ident.parameter_names,
        parameter_units=ident.parameter_units,
        evaluation_physical=evaluation,
        identifiability=ident,
        uncertainty_budget=budget,
        observation_noise_status=(
            "quantified_synthetic"
            if observation_noise_std_counts is not None else "unknown_unit_weight"
        ),
        line_transition_ids=tuple(item.transition_id for item in transitions),
        line_sensitivity=line_sensitivity,
        line_coverage_status=tuple(line_status),
        line_valid_channel_counts=tuple(line_counts),
        band_sensitivity=band_sensitivity,
        band_bounds_m=band_bounds,
        data_svd=ident.data_svd,
        data_fisher=ident.data_fisher,
    )
