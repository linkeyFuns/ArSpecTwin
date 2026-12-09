"""Deterministic calibrated-detector prediction for intrinsic M1/M2 spectra."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Literal, Protocol

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.instrument.experimental import CalibratedInstrumentContext
from arspectwin.instrument.general import simulate_general_spectrometer
from arspectwin.schemas import WavelengthMedium

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
BoolArray = NDArray[np.bool_]


class IntrinsicSpectrumLike(Protocol):
    """Array contract shared by `AtomicM1Spectrum` and `AtomicCRSpectrum`."""

    @property
    def wavelength_m(self) -> ArrayLike: ...

    @property
    def spectral_density_W_m2_sr_m(self) -> ArrayLike: ...

    @property
    def wavelength_medium(self) -> WavelengthMedium: ...


@dataclass(frozen=True)
class CalibratedDetectorPrediction:
    prediction_id: str
    source_model_kind: Literal["M1", "M2"]
    model_input_identity: Mapping[str, str]
    instrument_context_id: str
    instrument_compilation_config_file_sha256: str
    detector_electronics_snapshot_file_sha256: str
    preprocessing_id: str
    preprocessing_config_file_sha256: str
    calibration_file_sha256_by_role: Mapping[str, str]
    measurement_id: str
    pixel_index: IntArray
    source_wavelength_grid_sha256: str
    source_spectral_density_sha256: str
    expected_sample_linear_counts: FloatArray
    expected_dark_linear_counts: FloatArray
    expected_observed_linear_counts: FloatArray
    deterministic_sample_counts: FloatArray
    deterministic_dark_counts: FloatArray
    predicted_observed_counts: FloatArray
    sample_saturated_mask: BoolArray
    dark_saturated_mask: BoolArray
    bad_pixel_mask: BoolArray
    dark_subtraction_applied: bool
    stochastic_detector_enabled: Literal[False] = False
    cosmic_ray_process_enabled: Literal[False] = False


def _immutable_float(values: ArrayLike) -> FloatArray:
    result = np.asarray(values, dtype=np.float64).copy()
    result.flags.writeable = False
    return result


def _immutable_int(values: ArrayLike) -> IntArray:
    result = np.asarray(values, dtype=np.int64).copy()
    result.flags.writeable = False
    return result


def _immutable_bool(values: ArrayLike) -> BoolArray:
    result = np.asarray(values, dtype=np.bool_).copy()
    result.flags.writeable = False
    return result


def _array_sha256(values: NDArray[np.generic]) -> str:
    contiguous = np.ascontiguousarray(values)
    digest = hashlib.sha256()
    digest.update(contiguous.dtype.str.encode("ascii"))
    digest.update(json.dumps(contiguous.shape).encode("ascii"))
    digest.update(contiguous.tobytes())
    return f"sha256:{digest.hexdigest()}"


def _validate_identity(identity: Mapping[str, str]) -> Mapping[str, str]:
    if not identity:
        raise ValueError("model_input_identity must contain the fixed physical-input identities")
    copied = dict(identity)
    if any(not key or not value for key, value in copied.items()):
        raise ValueError("model-input identity keys and values must be non-empty")
    return MappingProxyType(copied)


def _validate_spectrum(
    spectrum: IntrinsicSpectrumLike,
    instrument: CalibratedInstrumentContext,
) -> tuple[FloatArray, FloatArray]:
    wavelength = np.asarray(spectrum.wavelength_m, dtype=np.float64)
    density = np.asarray(spectrum.spectral_density_W_m2_sr_m, dtype=np.float64)
    if wavelength.ndim != 1 or wavelength.size < 3 or density.shape != wavelength.shape:
        raise ValueError("intrinsic spectrum must use a matching one-dimensional grid")
    if not np.all(np.isfinite(wavelength)) or np.any(np.diff(wavelength) <= 0.0):
        raise ValueError("intrinsic-spectrum wavelength grid must be finite and increasing")
    if not np.all(np.isfinite(density)) or np.any(density < 0.0):
        raise ValueError("intrinsic spectral density must be finite and non-negative")
    if spectrum.wavelength_medium != instrument.model.wavelength_medium:
        raise ValueError("intrinsic spectrum and calibrated instrument wavelength medium differ")

    model = instrument.model
    if wavelength[0] > model.pixel_edges_m[0] or wavelength[-1] < model.pixel_edges_m[-1]:
        raise ValueError("intrinsic-spectrum grid does not cover all detector pixel edges")
    calibration_lower = max(
        float(model.ilsf_wavelength_m[0]),
        float(model.response_wavelength_m[0]),
    )
    calibration_upper = min(
        float(model.ilsf_wavelength_m[-1]),
        float(model.response_wavelength_m[-1]),
    )
    scale = max(abs(calibration_lower), abs(calibration_upper))
    tolerance = 32.0 * np.finfo(np.float64).eps * scale
    if (
        calibration_lower - float(wavelength[0]) > tolerance
        or float(wavelength[-1]) - calibration_upper > tolerance
    ):
        raise ValueError(
            "intrinsic-spectrum grid extends outside the ILSF/response calibration domain"
        )
    return _immutable_float(wavelength), _immutable_float(density)


def predict_calibrated_detector_counts(
    intrinsic_spectrum: IntrinsicSpectrumLike,
    instrument: CalibratedInstrumentContext,
    *,
    prediction_id: str,
    source_model_kind: Literal["M1", "M2"],
    model_input_identity: Mapping[str, str],
) -> CalibratedDetectorPrediction:
    """Map one intrinsic M1/M2 spectrum to deterministic experimental detector counts.

    `predicted_observed_counts` follows the preprocessing convention. For matched-dark-subtracted
    data, sample and dark acquisitions are independently passed through saturation, nonlinearity
    and ADC quantization before subtraction. No random detector noise or cosmic-ray process is
    enabled in this likelihood-facing path.
    """

    if not prediction_id:
        raise ValueError("prediction_id is required")
    if source_model_kind not in {"M1", "M2"}:
        raise ValueError("source_model_kind must be M1 or M2")
    identity = _validate_identity(model_input_identity)
    wavelength, density = _validate_spectrum(intrinsic_spectrum, instrument)
    model = instrument.model

    if instrument.dark_current_enabled:
        if model.dark_rate_counts_s != instrument.detector_dark_rate_counts_s:
            raise ValueError("enabled instrument dark current does not match its detector snapshot")
    elif model.dark_rate_counts_s != 0.0:
        raise ValueError("dark-subtracted instrument context must disable model dark current")

    acquisition_model = replace(
        model,
        dark_rate_counts_s=instrument.detector_dark_rate_counts_s,
    )
    sample = simulate_general_spectrometer(
        wavelength,
        density,
        acquisition_model,
        wavelength_medium=acquisition_model.wavelength_medium,
    )
    dark = simulate_general_spectrometer(
        wavelength,
        np.zeros_like(wavelength),
        acquisition_model,
        wavelength_medium=acquisition_model.wavelength_medium,
    )
    dark_subtraction_applied = not instrument.dark_current_enabled
    if dark_subtraction_applied:
        expected_observed = sample.expected_linear_counts - dark.expected_linear_counts
        predicted_observed = sample.counts - dark.counts
    else:
        expected_observed = sample.expected_linear_counts
        predicted_observed = sample.counts
    if np.any(predicted_observed < 0.0):
        raise ValueError("deterministic detector transfer produced negative observed counts")

    return CalibratedDetectorPrediction(
        prediction_id=prediction_id,
        source_model_kind=source_model_kind,
        model_input_identity=identity,
        instrument_context_id=instrument.context_id,
        instrument_compilation_config_file_sha256=(
            instrument.compilation_config_file_sha256
        ),
        detector_electronics_snapshot_file_sha256=(
            instrument.detector_electronics_snapshot_file_sha256
        ),
        preprocessing_id=instrument.preprocessing_id,
        preprocessing_config_file_sha256=(
            instrument.preprocessing_config_file_sha256
        ),
        calibration_file_sha256_by_role=MappingProxyType(
            dict(instrument.calibration_file_sha256_by_role)
        ),
        measurement_id=instrument.input_measurement_id,
        pixel_index=_immutable_int(instrument.input_pixel_index),
        source_wavelength_grid_sha256=_array_sha256(wavelength),
        source_spectral_density_sha256=_array_sha256(density),
        expected_sample_linear_counts=_immutable_float(sample.expected_linear_counts),
        expected_dark_linear_counts=_immutable_float(dark.expected_linear_counts),
        expected_observed_linear_counts=_immutable_float(expected_observed),
        deterministic_sample_counts=_immutable_float(sample.counts),
        deterministic_dark_counts=_immutable_float(dark.counts),
        predicted_observed_counts=_immutable_float(predicted_observed),
        sample_saturated_mask=_immutable_bool(sample.saturated_mask),
        dark_saturated_mask=_immutable_bool(dark.saturated_mask),
        bad_pixel_mask=_immutable_bool(sample.bad_pixel_mask),
        dark_subtraction_applied=dark_subtraction_applied,
    )
