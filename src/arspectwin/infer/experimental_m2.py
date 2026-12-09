"""Hash-bound reduced-CR M2 evaluation against a calibrated experimental spectrum.

This is a deterministic forward interface, not an optimizer or a claim that G2 is approved.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.atomic import (
    LoadedAtomicSnapshot,
    file_sha256,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer.experimental import (
    ExperimentalLikelihoodContext,
    ExperimentalPredictionComparison,
    compare_calibrated_detector_prediction,
)
from arspectwin.instrument import (
    CalibratedDetectorPrediction,
    predict_calibrated_detector_counts,
)
from arspectwin.kinetics import (
    LoadedEffectiveRelaxationSnapshot,
    LoadedReducedCRTopology,
    RateCoefficientSnapshot,
    ReducedCRSimulation,
    load_rate_coefficient_snapshot,
    simulate_reduced_cr,
    validate_effective_relaxation_snapshot,
    validate_rate_snapshot_topology_binding,
    validate_reduced_cr_topology,
)
from arspectwin.schemas import Transition
from arspectwin.spectra import AtomicCRSpectrum, atomic_cr_spectrum

FloatArray = NDArray[np.float64]
M2_LOG_PARAMETER_NAMES = (
    "ln_reduced_field_Td",
    "ln_electron_density_m3",
    "ln_total_argon_density_m3",
    "ln_line_of_sight_m",
    "ln_intrinsic_gaussian_sigma_m",
)
M2_PHYSICAL_PARAMETER_NAMES = (
    "reduced_field_Td",
    "electron_density_m3",
    "total_argon_density_m3",
    "line_of_sight_m",
    "intrinsic_gaussian_sigma_m",
)
M2BlockReason = Literal[
    "invalid_log_parameters",
    "invalid_physical_parameters",
    "source_file_changed",
    "reduced_cr_error",
    "intrinsic_spectrum_error",
    "instrument_prediction_error",
    "experimental_comparison_error",
    "experimental_comparison_blocked",
]


@dataclass(frozen=True)
class ExperimentalM2ForwardContext:
    context_id: str
    atomic: LoadedAtomicSnapshot
    topology: LoadedReducedCRTopology
    rate_snapshot: RateCoefficientSnapshot
    rate_snapshot_path: Path
    rate_snapshot_file_sha256: str
    effective_relaxation: LoadedEffectiveRelaxationSnapshot | None
    selection_path: Path
    selection_file_sha256: str
    transitions: tuple[Transition, ...]
    source_wavelength_m: FloatArray
    intrinsic_lorentz_hwhm_m: float
    process_overrides: Mapping[str, bool]
    likelihood: ExperimentalLikelihoodContext
    physical_input_review_status: str
    model_input_identity: Mapping[str, str]
    log_parameter_names: tuple[str, str, str, str, str] = M2_LOG_PARAMETER_NAMES


@dataclass(frozen=True)
class ExperimentalM2ForwardEvaluation:
    context_id: str
    measurement_id: str
    physical_input_review_status: str
    status: Literal["evaluated", "blocked"]
    reason_code: M2BlockReason | None
    error_message: str | None
    log_parameters: FloatArray
    physical_parameters: Mapping[str, float] | None
    kinetics: ReducedCRSimulation | None
    intrinsic_spectrum: AtomicCRSpectrum | None
    prediction: CalibratedDetectorPrediction | None
    comparison: ExperimentalPredictionComparison | None

    def __post_init__(self) -> None:
        if self.status == "evaluated":
            if (
                self.reason_code is not None
                or self.error_message is not None
                or self.physical_parameters is None
                or self.kinetics is None
                or self.intrinsic_spectrum is None
                or self.prediction is None
                or self.comparison is None
                or self.comparison.status != "compared"
            ):
                raise ValueError("evaluated M2 forward records require complete comparison")
        elif self.reason_code is None or self.error_message is None:
            raise ValueError("blocked M2 forward records require an explicit reason")


def _immutable_float(values: ArrayLike) -> FloatArray:
    result = np.asarray(values, dtype=np.float64).copy()
    result.flags.writeable = False
    return result


def _require_source_grid_coverage(
    wavelength: FloatArray,
    likelihood: ExperimentalLikelihoodContext,
) -> None:
    model = likelihood.instrument_context.model
    if wavelength[0] > model.pixel_edges_m[0] or wavelength[-1] < model.pixel_edges_m[-1]:
        raise ValueError("M2 source grid must cover every detector pixel edge")
    lower = max(float(model.ilsf_wavelength_m[0]), float(model.response_wavelength_m[0]))
    upper = min(float(model.ilsf_wavelength_m[-1]), float(model.response_wavelength_m[-1]))
    tolerance = 32.0 * np.finfo(np.float64).eps * max(abs(lower), abs(upper))
    if lower - wavelength[0] > tolerance or wavelength[-1] - upper > tolerance:
        raise ValueError("M2 source grid extends outside the instrument calibration domain")


def build_experimental_m2_forward_context(
    atomic: LoadedAtomicSnapshot,
    topology: LoadedReducedCRTopology,
    rate_snapshot_path: str | Path,
    selection_path: str | Path,
    likelihood: ExperimentalLikelihoodContext,
    *,
    source_wavelength_m: ArrayLike,
    intrinsic_lorentz_hwhm_m: float,
    process_overrides: Mapping[str, bool] | None = None,
    effective_relaxation: LoadedEffectiveRelaxationSnapshot | None = None,
) -> ExperimentalM2ForwardContext:
    """Bind explicit M2 inputs to exact on-disk identities and an observation context."""

    if file_sha256(atomic.path) != atomic.file_hash:
        raise ValueError("atomic snapshot hash changed after loading")
    if file_sha256(topology.path) != topology.file_hash:
        raise ValueError("reduced CR topology hash changed after loading")
    validate_reduced_cr_topology(topology.topology, atomic.snapshot, atomic.file_hash)
    rate_path = Path(rate_snapshot_path).resolve()
    rates = load_rate_coefficient_snapshot(rate_path)
    rate_topology_binding_status = validate_rate_snapshot_topology_binding(rates, topology)
    rate_hash = file_sha256(rate_path)
    if effective_relaxation is not None:
        if file_sha256(effective_relaxation.path) != effective_relaxation.file_hash:
            raise ValueError("effective relaxation snapshot hash changed after loading")
        validate_effective_relaxation_snapshot(effective_relaxation.snapshot, topology.topology)
    selection_file = Path(selection_path).resolve()
    selection = load_line_selection(selection_file)
    selection_hash = file_sha256(selection_file)
    transitions = match_line_selection(atomic.snapshot, selection)
    instrument = likelihood.instrument_context
    if instrument.context_id != likelihood.instrument_context_id:
        raise ValueError("M2 forward likelihood instrument identity is inconsistent")
    media = {transition.wavelength_medium for transition in transitions}
    if len(media) != 1 or next(iter(media)) != instrument.model.wavelength_medium:
        raise ValueError("M2 selected lines and experimental wavelength medium do not match")
    state_ids = {state.state_id for state in topology.topology.states}
    missing = {transition.upper_level_id for transition in transitions} - state_ids
    if missing:
        raise ValueError(f"M2 selected upper levels are absent from CR topology: {sorted(missing)}")
    wavelength = np.asarray(source_wavelength_m, dtype=np.float64)
    if wavelength.ndim != 1 or wavelength.size < 3 or not np.all(np.isfinite(wavelength)):
        raise ValueError("M2 source grid must be a finite one-dimensional array")
    if np.any(np.diff(wavelength) <= 0.0):
        raise ValueError("M2 source grid must be strictly increasing")
    _require_source_grid_coverage(wavelength, likelihood)
    if any(
        not (wavelength[0] < transition.wavelength_nm * 1e-9 < wavelength[-1])
        for transition in transitions
    ):
        raise ValueError("M2 selected line center lies outside the source wavelength grid")
    if not np.isfinite(intrinsic_lorentz_hwhm_m) or intrinsic_lorentz_hwhm_m < 0.0:
        raise ValueError("M2 intrinsic Lorentz HWHM must be non-negative and finite")
    overrides = dict(process_overrides or {})
    unknown = set(overrides) - {
        control.process_group for control in topology.topology.process_controls
    }
    if unknown:
        raise ValueError(f"unknown M2 process-control groups: {sorted(unknown)}")
    if any(type(enabled) is not bool for enabled in overrides.values()):
        raise ValueError("M2 process overrides must be boolean switches")

    identity_dict = {
        "atomic_snapshot_id": atomic.snapshot.snapshot_id,
        "atomic_snapshot_file_sha256": atomic.file_hash,
        "reduced_cr_topology_id": topology.topology.model_id,
        "reduced_cr_topology_file_sha256": topology.file_hash,
        "rate_snapshot_id": rates.snapshot_id,
        "rate_snapshot_file_sha256": rate_hash,
        "rate_topology_binding_status": rate_topology_binding_status,
        "rate_cross_section_sha256": f"sha256:{rates.cross_section_sha256}",
        "rate_solver_input_sha256": f"sha256:{rates.solver_input_sha256}",
        "rate_solver_output_sha256": f"sha256:{rates.solver_output_sha256}",
        "rate_contributor_database": rates.contributor_database,
        "rate_retrieval_date": rates.retrieval_date.isoformat(),
        "rate_solver_version": rates.boltzmann_solver_version,
        "line_selection_id": selection.selection_id,
        "line_selection_file_sha256": selection_hash,
        "intrinsic_lorentz_hwhm_m": f"{intrinsic_lorentz_hwhm_m:.17g}",
        "process_overrides_json": json.dumps(overrides, sort_keys=True),
    }
    if effective_relaxation is not None:
        identity_dict["effective_relaxation_snapshot_id"] = (
            effective_relaxation.snapshot.snapshot_id
        )
        identity_dict["effective_relaxation_file_sha256"] = effective_relaxation.file_hash
    digest = hashlib.sha256(
        json.dumps(identity_dict, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]
    review_status = ";".join(
        (
            f"line_selection={selection.review_status}",
            f"topology={topology.topology.review_status}",
            "rate_snapshot=external_review_required",
            f"rate_topology_binding={rate_topology_binding_status}",
            (
                "effective_relaxation=not_supplied"
                if effective_relaxation is None
                else f"effective_relaxation={effective_relaxation.snapshot.review_status}"
            ),
        )
    )
    return ExperimentalM2ForwardContext(
        context_id=f"experimental-m2:{likelihood.context_id}:{digest}",
        atomic=atomic,
        topology=topology,
        rate_snapshot=rates,
        rate_snapshot_path=rate_path,
        rate_snapshot_file_sha256=rate_hash,
        effective_relaxation=effective_relaxation,
        selection_path=selection_file,
        selection_file_sha256=selection_hash,
        transitions=transitions,
        source_wavelength_m=_immutable_float(wavelength),
        intrinsic_lorentz_hwhm_m=intrinsic_lorentz_hwhm_m,
        process_overrides=MappingProxyType(overrides),
        likelihood=likelihood,
        physical_input_review_status=review_status,
        model_input_identity=MappingProxyType(identity_dict),
    )


def _blocked(
    context: ExperimentalM2ForwardContext,
    values: FloatArray,
    reason: M2BlockReason,
    message: str,
    *,
    physical: Mapping[str, float] | None = None,
    kinetics: ReducedCRSimulation | None = None,
    intrinsic: AtomicCRSpectrum | None = None,
    prediction: CalibratedDetectorPrediction | None = None,
    comparison: ExperimentalPredictionComparison | None = None,
) -> ExperimentalM2ForwardEvaluation:
    return ExperimentalM2ForwardEvaluation(
        context_id=context.context_id,
        measurement_id=context.likelihood.measurement_id,
        physical_input_review_status=context.physical_input_review_status,
        status="blocked",
        reason_code=reason,
        error_message=message,
        log_parameters=_immutable_float(values),
        physical_parameters=physical,
        kinetics=kinetics,
        intrinsic_spectrum=intrinsic,
        prediction=prediction,
        comparison=comparison,
    )


def make_experimental_m2_log_evaluator(
    context: ExperimentalM2ForwardContext,
) -> Callable[[ArrayLike], ExperimentalM2ForwardEvaluation]:
    """Evaluate five named log parameters while retaining every stage's failure status."""

    def evaluate(log_parameters: ArrayLike) -> ExperimentalM2ForwardEvaluation:
        try:
            values = np.asarray(log_parameters, dtype=np.float64)
        except (TypeError, ValueError) as error:
            return _blocked(
                context, np.array([], dtype=np.float64), "invalid_log_parameters",
                f"log parameter conversion failed: {type(error).__name__}: {error}",
            )
        if values.shape != (5,) or not np.all(np.isfinite(values)):
            return _blocked(
                context, values, "invalid_log_parameters",
                "M2 requires five finite log parameters in the named contract order",
            )
        with np.errstate(over="ignore", under="ignore", invalid="ignore"):
            physical_values = np.exp(values)
        if not np.all(np.isfinite(physical_values)) or np.any(physical_values <= 0.0):
            return _blocked(
                context, values, "invalid_physical_parameters",
                "exp(log parameters) must yield five positive finite physical values",
            )
        physical: Mapping[str, float] = MappingProxyType(
            dict(zip(M2_PHYSICAL_PARAMETER_NAMES, map(float, physical_values), strict=True))
        )
        try:
            sources = (
                (context.atomic.path, context.atomic.file_hash),
                (context.topology.path, context.topology.file_hash),
                (context.rate_snapshot_path, context.rate_snapshot_file_sha256),
                (context.selection_path, context.selection_file_sha256),
            )
            for path, expected in sources:
                if file_sha256(path) != expected:
                    raise ValueError(f"M2 physical input source hash changed: {path.name}")
            if context.effective_relaxation is not None and (
                file_sha256(context.effective_relaxation.path)
                != context.effective_relaxation.file_hash
            ):
                raise ValueError("M2 effective relaxation source hash changed")
        except (OSError, ValueError) as error:
            return _blocked(context, values, "source_file_changed", str(error), physical=physical)
        try:
            kinetics = simulate_reduced_cr(
                context.topology.topology,
                context.atomic.snapshot,
                context.rate_snapshot,
                reduced_field_Td=physical["reduced_field_Td"],
                electron_density_m3=physical["electron_density_m3"],
                total_argon_density_m3=physical["total_argon_density_m3"],
                process_overrides=dict(context.process_overrides),
                effective_relaxation_snapshot=(
                    None if context.effective_relaxation is None
                    else context.effective_relaxation.snapshot
                ),
            )
        except Exception as error:
            return _blocked(
                context, values, "reduced_cr_error",
                f"M2 reduced CR failed: {type(error).__name__}: {error}", physical=physical,
            )
        try:
            intrinsic = atomic_cr_spectrum(
                context.atomic.snapshot,
                context.transitions,
                context.source_wavelength_m,
                population_by_level_m3=kinetics.population_by_state,
                line_of_sight_m=physical["line_of_sight_m"],
                gaussian_sigma_m=physical["intrinsic_gaussian_sigma_m"],
                lorentz_hwhm_m=context.intrinsic_lorentz_hwhm_m,
                wavelength_medium=(
                    context.likelihood.instrument_context.model.wavelength_medium
                ),
            )
        except Exception as error:
            return _blocked(
                context, values, "intrinsic_spectrum_error",
                f"M2 intrinsic spectrum failed: {type(error).__name__}: {error}",
                physical=physical, kinetics=kinetics,
            )
        try:
            parameter_digest = hashlib.sha256(
                np.ascontiguousarray(values).tobytes()
            ).hexdigest()[:16]
            prediction = predict_calibrated_detector_counts(
                intrinsic,
                context.likelihood.instrument_context,
                prediction_id=f"{context.context_id}:{parameter_digest}",
                source_model_kind="M2",
                model_input_identity=context.model_input_identity,
            )
        except Exception as error:
            return _blocked(
                context, values, "instrument_prediction_error",
                f"calibrated detector prediction failed: {type(error).__name__}: {error}",
                physical=physical, kinetics=kinetics, intrinsic=intrinsic,
            )
        try:
            comparison = compare_calibrated_detector_prediction(context.likelihood, prediction)
        except Exception as error:
            return _blocked(
                context, values, "experimental_comparison_error",
                f"experimental comparison failed: {type(error).__name__}: {error}",
                physical=physical, kinetics=kinetics, intrinsic=intrinsic,
                prediction=prediction,
            )
        if comparison.status == "blocked":
            return _blocked(
                context, values, "experimental_comparison_blocked",
                comparison.error_message or "experimental comparison was blocked",
                physical=physical, kinetics=kinetics, intrinsic=intrinsic,
                prediction=prediction, comparison=comparison,
            )
        return ExperimentalM2ForwardEvaluation(
            context_id=context.context_id,
            measurement_id=context.likelihood.measurement_id,
            physical_input_review_status=context.physical_input_review_status,
            status="evaluated",
            reason_code=None,
            error_message=None,
            log_parameters=_immutable_float(values),
            physical_parameters=physical,
            kinetics=kinetics,
            intrinsic_spectrum=intrinsic,
            prediction=prediction,
            comparison=comparison,
        )

    return evaluate
