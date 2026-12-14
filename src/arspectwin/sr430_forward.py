"""Build a source-bound SR430 prediction from a synthetic replay bundle."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, TypeVar

import numpy as np
from pydantic import Field

from arspectwin.atomic.io import read_verified_bytes
from arspectwin.experiment.sr430 import (
    SR430Prediction,
    SR430PredictionPoint,
    SR430ReplaySources,
    load_sr430_qc_waiver,
    load_sr430_wavelength_scan,
    validate_sr430_qc_waiver,
)
from arspectwin.forward import ForwardResult
from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError, ScanAxis, TimeBinSpec
from arspectwin.instrument.sr430 import (
    SR430Configuration,
    SR430SyntheticCalibration,
    predict_synthetic_sr430_counts,
)
from arspectwin.schemas import StrictModel, WavelengthMedium


class SR430SyntheticReplayRequest(StrictModel):
    """Input manifest. The prediction and its source files share a bundle directory."""

    schema_version: Literal["sr430-synthetic-replay-request/1"]
    model_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    sources: SR430ReplaySources


class _Configuration(StrictModel):
    chain_id: str
    grating: Literal[1, 2]
    entrance_slit_m: float
    exit_slit_m: float
    counting_settings_id: str

    def to_configuration(self) -> SR430Configuration:
        return SR430Configuration(
            instrument_id=self.chain_id,
            grating=self.grating,
            entrance_slit_m=self.entrance_slit_m,
            exit_slit_m=self.exit_slit_m,
            counting_settings_id=self.counting_settings_id,
        )


class _Acquisition(_Configuration):
    observation_sha256: str
    wavelength_medium: WavelengthMedium
    bin_count: int
    bin_width_s: float


class SR430SpectrumInput(StrictModel):
    """Emergent energy radiance per metre on its stated wavelength axis."""

    wavelength_medium: WavelengthMedium
    wavelength_m: tuple[float, ...]
    spectral_radiance_W_m2_sr_m: tuple[float, ...]

    @classmethod
    def from_forward_result(cls, result: ForwardResult) -> SR430SpectrumInput:
        """Use the post-transfer spectrum from the existing forward application."""
        return cls(
            wavelength_medium=result.wavelength_medium,
            wavelength_m=tuple(map(float, result.wavelength_m)),
            spectral_radiance_W_m2_sr_m=tuple(map(float, result.emergent_spectral_radiance)),
        )


class _Wavelength(StrictModel):
    wavelength_medium: WavelengthMedium
    minimum_setpoint_nm: float = Field(gt=0, allow_inf_nan=False)
    maximum_setpoint_nm: float = Field(gt=0, allow_inf_nan=False)
    offset_m: float


class _Optics(StrictModel):
    collection_etendue_m2_sr: float
    monochromator_passband_m: float
    monochromator_transmission: float


class _Response(StrictModel):
    wavelength_medium: WavelengthMedium
    wavelength_m: tuple[float, ...]
    quantum_efficiency: tuple[float, ...]


class _Counter(StrictModel):
    maximum_linear_rate_counts_s: float


class _Dark(StrictModel):
    dark_rate_counts_s: float


class _SyntheticReview(StrictModel):
    review_status: Literal["synthetic_test_only"]
    configuration: _Configuration
    approved_fixture_hashes: dict[str, str]


_Model = TypeVar("_Model", bound=StrictModel)


def _source(
    model: type[_Model], bundle: Path, manifest: SR430SyntheticReplayRequest, role: str
) -> _Model:
    ref = getattr(manifest.sources, role)
    relative = Path(ref.path)
    resolved = (bundle / relative).resolve()
    if relative.anchor or not resolved.is_relative_to(bundle):
        raise ValueError(f"SR430 {role} must be relative to its bundle directory")
    data, _ = read_verified_bytes(resolved, ref.sha256)
    return model.model_validate_json(data)


def generate_sr430_raw_prediction(
    scan_csv: Path,
    request_json: Path,
    *,
    qc_waiver_json: Path | None = None,
) -> SR430Prediction:
    """Generate v1 count data only from a hash-bound, explicitly synthetic fixture.

    The acquisition sidecar supplies settings absent from legacy CSV exports.
    The fixture review binds those settings and every calibration component.
    Non-saturation QC flags may be explicitly waived via ``qc_waiver_json``; hardware
    saturation is always rejected.
    """
    request_bytes, _ = read_verified_bytes(request_json, None)
    payload = json.loads(request_bytes)
    if not isinstance(payload, dict) or payload.get("schema_version") != (
        "sr430-synthetic-replay-request/1"
    ):
        raise ScanAcquisitionBlockedError(
            "sr430_calibration_required",
            "real SR430 predictions require reviewed instrument calibration and EXP-AR evidence",
        )
    request = SR430SyntheticReplayRequest.model_validate(payload)
    bundle = request_json.resolve().parent
    review = _source(_SyntheticReview, bundle, request, "calibration_review")
    calibration_roles = set(SR430ReplaySources.model_fields) - {"calibration_review", "model_input"}
    if review.approved_fixture_hashes != {
        role: getattr(request.sources, role).sha256 for role in calibration_roles
    }:
        raise ValueError("SR430 synthetic review does not bind the configuration and calibration")
    acquisition = _source(_Acquisition, bundle, request, "acquisition_configuration")
    scan = load_sr430_wavelength_scan(scan_csv, expected_sha256=acquisition.observation_sha256)
    if scan.saturation_reported:
        raise ValueError("SR430 scan requires review of saturation or quality flags")
    if qc_waiver_json is not None:
        waiver, _ = load_sr430_qc_waiver(qc_waiver_json)
        validate_sr430_qc_waiver(scan, waiver)
    elif scan.qc_flags_reported:
        raise ValueError("SR430 scan requires review of saturation or quality flags")
    if (scan.recorded_grating, scan.bin_count, scan.bin_width_s) != (
        acquisition.grating, acquisition.bin_count, acquisition.bin_width_s,
    ):
        raise ValueError("SR430 scan grating or window timing differs from acquisition settings")
    wavelength = _source(_Wavelength, bundle, request, "wavelength")
    if wavelength.wavelength_medium != acquisition.wavelength_medium:
        raise ValueError("SR430 wavelength calibration and acquisition media differ")
    setpoint_nm = np.array([point.setpoint_nm for point in scan.points])
    if (setpoint_nm[0] < wavelength.minimum_setpoint_nm
            or setpoint_nm[-1] > wavelength.maximum_setpoint_nm):
        raise ValueError("SR430 setpoint lies outside the wavelength calibration domain")
    spectrum = _source(SR430SpectrumInput, bundle, request, "model_input")
    optics = _source(_Optics, bundle, request, "line_shape")
    response = _source(_Response, bundle, request, "spectral_response")
    counter = _source(_Counter, bundle, request, "count_chain")
    dark = _source(_Dark, bundle, request, "dark")
    result = predict_synthetic_sr430_counts(
        source_axis=ScanAxis(np.array(spectrum.wavelength_m), spectrum.wavelength_medium),
        spectral_radiance_W_m2_sr_m=spectrum.spectral_radiance_W_m2_sr_m,
        setpoints=ScanAxis(setpoint_nm * 1e-9, acquisition.wavelength_medium),
        time_bins=TimeBinSpec(scan.bin_width_s, scan.bin_count),
        acquired_windows=tuple(point.acquired_windows for point in scan.points),
        configuration=acquisition.to_configuration(),
        calibration=SR430SyntheticCalibration(
            configuration=review.configuration.to_configuration(),
            response_axis=ScanAxis(np.array(response.wavelength_m), response.wavelength_medium),
            quantum_efficiency=response.quantum_efficiency,
            collection_etendue_m2_sr=optics.collection_etendue_m2_sr,
            monochromator_passband_m=optics.monochromator_passband_m,
            monochromator_transmission=optics.monochromator_transmission,
            wavelength_offset_m=wavelength.offset_m,
            dark_rate_counts_s=dark.dark_rate_counts_s,
            maximum_linear_rate_counts_s=counter.maximum_linear_rate_counts_s,
        ),
        synthetic_test_only=True,
    )
    return SR430Prediction(
        schema_version="sr430-raw-count-prediction/1",
        observation_sha256=scan.source_sha256,
        model_commit=request.model_commit,
        grating=scan.recorded_grating,
        wavelength_medium=acquisition.wavelength_medium,
        count_basis="raw_total_including_dark",
        sources=request.sources,
        points=tuple(
            SR430PredictionPoint(
                setpoint_nm=point.setpoint_nm, live_time_s=point.live_time_s,
                expected_counts=float(counts),
            )
            for point, counts in zip(scan.points, result.expected_raw_counts, strict=True)
        ),
    )
