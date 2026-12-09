"""Traceable log-parameter M1 evaluation against a calibrated experimental spectrum."""

from __future__ import annotations

import hashlib
import re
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
from arspectwin.schemas import Transition
from arspectwin.spectra import atomic_m1_spectrum

FloatArray = NDArray[np.float64]
M1_LOG_PARAMETER_NAMES = (
    "ln_excitation_temperature_eV",
    "ln_total_upper_column_density_m2",
    "ln_intrinsic_gaussian_sigma_m",
)
M1PhysicalParameterName = Literal[
    "excitation_temperature_eV",
    "total_upper_column_density_m2",
    "intrinsic_gaussian_sigma_m",
]
M1BlockReason = Literal[
    "invalid_log_parameters",
    "invalid_physical_parameters",
    "source_file_changed",
    "intrinsic_spectrum_error",
    "instrument_prediction_error",
    "experimental_comparison_error",
    "experimental_comparison_blocked",
]


@dataclass(frozen=True)
class ExperimentalM1ForwardContext:
    context_id: str
    atomic: LoadedAtomicSnapshot
    selection_path: Path
    selection_file_sha256: str
    selection_id: str
    physical_input_review_status: str
    transitions: tuple[Transition, ...]
    source_wavelength_m: FloatArray
    intrinsic_lorentz_hwhm_m: float
    likelihood: ExperimentalLikelihoodContext
    model_input_identity: Mapping[str, str]
    log_parameter_names: tuple[str, str, str] = M1_LOG_PARAMETER_NAMES


@dataclass(frozen=True)
class ExperimentalM1ForwardEvaluation:
    context_id: str
    measurement_id: str
    physical_input_review_status: str
    status: Literal["evaluated", "blocked"]
    reason_code: M1BlockReason | None
    error_message: str | None
    log_parameters: FloatArray
    physical_parameters: Mapping[M1PhysicalParameterName, float] | None
    prediction: CalibratedDetectorPrediction | None
    comparison: ExperimentalPredictionComparison | None

    def __post_init__(self) -> None:
        if self.status == "evaluated":
            if (
                self.reason_code is not None
                or self.error_message is not None
                or self.physical_parameters is None
                or self.prediction is None
                or self.comparison is None
                or self.comparison.status != "compared"
            ):
                raise ValueError("evaluated M1 forward records require complete comparison")
        elif self.reason_code is None or self.error_message is None:
            raise ValueError("blocked M1 forward records require an explicit reason")


def _immutable_float(values: ArrayLike) -> FloatArray:
    result = np.asarray(values, dtype=np.float64).copy()
    result.flags.writeable = False
    return result


def _require_source_grid_coverage(
    source_wavelength_m: FloatArray,
    likelihood: ExperimentalLikelihoodContext,
) -> None:
    model = likelihood.instrument_context.model
    if (
        source_wavelength_m[0] > model.pixel_edges_m[0]
        or source_wavelength_m[-1] < model.pixel_edges_m[-1]
    ):
        raise ValueError("M1 source grid must cover every detector pixel edge")
    lower = max(float(model.ilsf_wavelength_m[0]), float(model.response_wavelength_m[0]))
    upper = min(float(model.ilsf_wavelength_m[-1]), float(model.response_wavelength_m[-1]))
    tolerance = 32.0 * np.finfo(np.float64).eps * max(abs(lower), abs(upper))
    if lower - source_wavelength_m[0] > tolerance or source_wavelength_m[-1] - upper > tolerance:
        raise ValueError("M1 source grid extends outside the instrument calibration domain")


def build_experimental_m1_forward_context(
    atomic: LoadedAtomicSnapshot,
    selection_path: str | Path,
    likelihood: ExperimentalLikelihoodContext,
    *,
    source_wavelength_m: ArrayLike,
    intrinsic_lorentz_hwhm_m: float,
) -> ExperimentalM1ForwardContext:
    """Freeze the reviewed file identities, selected transitions and M1 source grid."""

    if file_sha256(atomic.path) != atomic.file_hash:
        raise ValueError("atomic snapshot hash changed after loading")
    selection_file = Path(selection_path).resolve()
    selection = load_line_selection(selection_file)
    selection_hash = file_sha256(selection_file)
    transitions = match_line_selection(atomic.snapshot, selection)
    instrument = likelihood.instrument_context
    if instrument.context_id != likelihood.instrument_context_id:
        raise ValueError("M1 forward likelihood instrument identity is inconsistent")
    media = {transition.wavelength_medium for transition in transitions}
    if len(media) != 1 or next(iter(media)) != instrument.model.wavelength_medium:
        raise ValueError("M1 selected lines and experimental wavelength medium do not match")
    wavelength = np.asarray(source_wavelength_m, dtype=np.float64)
    if wavelength.ndim != 1 or wavelength.size < 3 or not np.all(np.isfinite(wavelength)):
        raise ValueError("M1 source grid must be a finite one-dimensional array")
    if np.any(np.diff(wavelength) <= 0.0):
        raise ValueError("M1 source grid must be strictly increasing")
    _require_source_grid_coverage(wavelength, likelihood)
    if not np.isfinite(intrinsic_lorentz_hwhm_m) or intrinsic_lorentz_hwhm_m < 0.0:
        raise ValueError("M1 intrinsic Lorentz HWHM must be non-negative and finite")
    if any(
        not (wavelength[0] < transition.wavelength_nm * 1e-9 < wavelength[-1])
        for transition in transitions
    ):
        raise ValueError("M1 selected line center lies outside the source wavelength grid")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", atomic.file_hash):
        raise ValueError("atomic snapshot file identity must use a SHA-256 digest")

    identity = MappingProxyType(
        {
            "atomic_snapshot_id": atomic.snapshot.snapshot_id,
            "atomic_snapshot_file_sha256": atomic.file_hash,
            "line_selection_id": selection.selection_id,
            "line_selection_file_sha256": selection_hash,
            "intrinsic_lorentz_hwhm_m": f"{intrinsic_lorentz_hwhm_m:.17g}",
        }
    )
    return ExperimentalM1ForwardContext(
        context_id=f"experimental-m1:{likelihood.context_id}:{selection.selection_id}",
        atomic=atomic,
        selection_path=selection_file,
        selection_file_sha256=selection_hash,
        selection_id=selection.selection_id,
        physical_input_review_status=selection.review_status,
        transitions=transitions,
        source_wavelength_m=_immutable_float(wavelength),
        intrinsic_lorentz_hwhm_m=intrinsic_lorentz_hwhm_m,
        likelihood=likelihood,
        model_input_identity=identity,
    )


def _blocked(
    context: ExperimentalM1ForwardContext,
    log_parameters: FloatArray,
    reason: M1BlockReason,
    message: str,
    *,
    physical: Mapping[M1PhysicalParameterName, float] | None = None,
    prediction: CalibratedDetectorPrediction | None = None,
    comparison: ExperimentalPredictionComparison | None = None,
) -> ExperimentalM1ForwardEvaluation:
    return ExperimentalM1ForwardEvaluation(
        context_id=context.context_id,
        measurement_id=context.likelihood.measurement_id,
        physical_input_review_status=context.physical_input_review_status,
        status="blocked",
        reason_code=reason,
        error_message=message,
        log_parameters=_immutable_float(log_parameters),
        physical_parameters=physical,
        prediction=prediction,
        comparison=comparison,
    )


def _parameter_identity(log_parameters: FloatArray) -> str:
    digest = hashlib.sha256(np.ascontiguousarray(log_parameters).tobytes()).hexdigest()
    return digest[:16]


def make_experimental_m1_log_evaluator(
    context: ExperimentalM1ForwardContext,
) -> Callable[[ArrayLike], ExperimentalM1ForwardEvaluation]:
    """Create an audited M1 evaluator, not an optimizer or electron-temperature estimator."""

    def evaluate(log_parameters: ArrayLike) -> ExperimentalM1ForwardEvaluation:
        try:
            values = np.asarray(log_parameters, dtype=np.float64)
        except (TypeError, ValueError) as error:
            return _blocked(
                context,
                np.array([], dtype=np.float64),
                "invalid_log_parameters",
                f"log parameter conversion failed: {type(error).__name__}: {error}",
            )
        if values.shape != (3,) or not np.all(np.isfinite(values)):
            return _blocked(
                context,
                values,
                "invalid_log_parameters",
                "M1 requires three finite log parameters in the named contract order",
            )
        with np.errstate(over="ignore", under="ignore", invalid="ignore"):
            physical_values = np.exp(values)
        if not np.all(np.isfinite(physical_values)) or np.any(physical_values <= 0.0):
            return _blocked(
                context,
                values,
                "invalid_physical_parameters",
                "exp(log parameters) must yield three positive finite physical values",
            )
        physical: Mapping[M1PhysicalParameterName, float] = MappingProxyType(
            dict(zip(
                (
                    "excitation_temperature_eV",
                    "total_upper_column_density_m2",
                    "intrinsic_gaussian_sigma_m",
                ),
                (float(value) for value in physical_values),
                strict=True,
            ))
        )
        try:
            if file_sha256(context.atomic.path) != context.atomic.file_hash:
                raise ValueError("atomic snapshot source hash changed")
            if file_sha256(context.selection_path) != context.selection_file_sha256:
                raise ValueError("line selection source hash changed")
        except (OSError, ValueError) as error:
            return _blocked(context, values, "source_file_changed", str(error), physical=physical)
        try:
            intrinsic = atomic_m1_spectrum(
                context.atomic.snapshot,
                context.transitions,
                context.source_wavelength_m,
                excitation_temperature_eV=physical["excitation_temperature_eV"],
                total_upper_column_density_m2=physical["total_upper_column_density_m2"],
                gaussian_sigma_m=physical["intrinsic_gaussian_sigma_m"],
                lorentz_hwhm_m=context.intrinsic_lorentz_hwhm_m,
                wavelength_medium=context.likelihood.instrument_context.model.wavelength_medium,
            )
        except Exception as error:
            return _blocked(
                context,
                values,
                "intrinsic_spectrum_error",
                f"M1 intrinsic spectrum failed: {type(error).__name__}: {error}",
                physical=physical,
            )
        try:
            prediction = predict_calibrated_detector_counts(
                intrinsic,
                context.likelihood.instrument_context,
                prediction_id=f"{context.context_id}:{_parameter_identity(values)}",
                source_model_kind="M1",
                model_input_identity=context.model_input_identity,
            )
        except Exception as error:
            return _blocked(
                context,
                values,
                "instrument_prediction_error",
                f"calibrated detector prediction failed: {type(error).__name__}: {error}",
                physical=physical,
            )
        try:
            comparison = compare_calibrated_detector_prediction(context.likelihood, prediction)
        except Exception as error:
            return _blocked(
                context,
                values,
                "experimental_comparison_error",
                f"experimental comparison failed: {type(error).__name__}: {error}",
                physical=physical,
                prediction=prediction,
            )
        if comparison.status == "blocked":
            return _blocked(
                context,
                values,
                "experimental_comparison_blocked",
                comparison.error_message or "experimental comparison was blocked",
                physical=physical,
                prediction=prediction,
                comparison=comparison,
            )
        return ExperimentalM1ForwardEvaluation(
            context_id=context.context_id,
            measurement_id=context.likelihood.measurement_id,
            physical_input_review_status=context.physical_input_review_status,
            status="evaluated",
            reason_code=None,
            error_message=None,
            log_parameters=_immutable_float(values),
            physical_parameters=physical,
            prediction=prediction,
            comparison=comparison,
        )

    return evaluate
