"""Observe a common per-metre exit spectrum with native array or SR430 contracts."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, replace

import numpy as np
from numpy.typing import NDArray

from arspectwin.instrument.acquisition import ScanAxis, TimeBinSpec
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.general import (
    GeneralSpectrometerObservation,
    simulate_general_spectrometer,
)
from arspectwin.instrument.sr430 import (
    SR430Configuration,
    SR430CountExpectation,
    SR430SyntheticCalibration,
    predict_synthetic_sr430_counts,
)
from arspectwin.simulate.broadband_forward import validate_vacuum_forward_workload
from arspectwin.spectra.contract_v2 import SpectrumV2
from arspectwin.spectra.coordinates import SpectralDensityUnit

FloatArray = NDArray[np.float64]


@dataclass(frozen=True, kw_only=True)
class ArraySceneAcquisition:
    """Single exposure with the existing synthetic array config and optional noise seed."""

    instrument: GeneralSpectrometerConfig
    random_seed: int | None = None


@dataclass(frozen=True, kw_only=True)
class SR430SceneAcquisition:
    """SR430 setpoint axis, timing in seconds, and windows accumulated per setting."""

    setpoints: ScanAxis
    time_bins: TimeBinSpec
    acquired_windows: tuple[int, ...]
    configuration: SR430Configuration
    calibration: SR430SyntheticCalibration | None
    synthetic_test_only: bool
    random_seed: int | None = None


@dataclass(frozen=True)
class ArraySceneObservation:
    acquisition: ArraySceneAcquisition
    pixel_edges_m: FloatArray
    native: GeneralSpectrometerObservation
    configuration_sha256: str
    configuration_json: str

    @property
    def conditional_linear_variance_counts2(self) -> FloatArray:
        """Shot and read variance before saturation, bad pixels, nonlinearity and ADC."""
        read_noise = self.acquisition.instrument.read_noise_std_counts
        return self.native.expected_linear_counts + read_noise**2


@dataclass(frozen=True)
class SR430SceneObservation:
    acquisition: SR430SceneAcquisition
    time_bin_edges_s: FloatArray
    native: SR430CountExpectation
    configuration_sha256: str
    configuration_json: str


SceneAcquisition = ArraySceneAcquisition | SR430SceneAcquisition
SceneObservation = ArraySceneObservation | SR430SceneObservation


def _bind_configuration(payload: object) -> tuple[str, str]:
    data = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return f"sha256:{hashlib.sha256(data.encode()).hexdigest()}", data


def _resolve_sampling(wavelength_m: FloatArray, width_m: float) -> None:
    rounding_m = 32 * np.finfo(np.float64).eps * wavelength_m[-1]
    if np.max(np.diff(wavelength_m)) > width_m / 6 + rounding_m:
        raise ValueError("source sampling does not resolve the requested response width")


def observe_exit_spectrum(spectrum: SpectrumV2, acquisition: SceneAcquisition) -> SceneObservation:
    """Use the original counts operators on the same immutable physical spectrum."""
    if spectrum.grid.spectral_density_unit is not SpectralDensityUnit.PER_METRE:
        raise ValueError("scene observation requires energy radiance per metre")
    wavelength = spectrum.wavelength_m
    medium = spectrum.grid.wavelength_medium
    seed = acquisition.random_seed
    rng = None if seed is None else np.random.default_rng(seed)
    if isinstance(acquisition, ArraySceneAcquisition):
        config = acquisition.instrument
        if not config.simulation_assumption_only:
            raise ValueError("scene array observation requires a simulation-only instrument")
        model = config.to_model()
        if wavelength[0] < max(model.response_wavelength_m[0], model.ilsf_wavelength_m[0]) or (
            wavelength[-1] > min(model.response_wavelength_m[-1], model.ilsf_wavelength_m[-1])
        ):
            raise ValueError("source domain lies outside the array response or line-shape domain")
        _resolve_sampling(wavelength, float(np.min(model.ilsf_fwhm_m)))
        validate_vacuum_forward_workload(wavelength, 0, model)
        counts = simulate_general_spectrometer(
            wavelength, spectrum.spectral_density, model, wavelength_medium=medium,
            rng=rng, max_ilsf_truncated_mass_fraction=1e-3,
        )
        model.pixel_edges_m.setflags(write=False)
        digest, record = _bind_configuration({
            "instrument": config.model_dump(mode="json"), "random_seed": acquisition.random_seed,
        })
        return ArraySceneObservation(acquisition, model.pixel_edges_m, counts, digest, record)
    # Snapshot the mutable NumPy setpoints before binding timing and predicting counts.
    setpoints = ScanAxis(acquisition.setpoints.center_wavelengths_m.copy(),
                         acquisition.setpoints.wavelength_medium)
    setpoints.center_wavelengths_m.setflags(write=False)
    calibration = acquisition.calibration
    timing = acquisition.time_bins
    if type(timing.bin_count) is not int or not 1 <= timing.bin_count <= 1_000_000:
        raise ValueError("SR430 scene time-bin count must be an integer in [1, 1000000]")
    edges_s = timing.time_zero_s + np.arange(
        timing.bin_count + 1, dtype=np.float64,
    ) * timing.bin_width_s
    if not np.all(np.isfinite(edges_s)) or not np.all(np.diff(edges_s) > 0):
        raise ValueError("SR430 time-bin edges must be finite and strictly increasing")
    edges_s.setflags(write=False)
    if calibration is not None and acquisition.synthetic_test_only:
        _resolve_sampling(wavelength, calibration.monochromator_passband_m)
        if wavelength.size * setpoints.center_wavelengths_m.size > 900_000_000:
            raise ValueError("SR430 scene exceeds the source and setpoint evaluation budget")
    counts_sr430 = predict_synthetic_sr430_counts(
        source_axis=ScanAxis(wavelength, medium),
        spectral_radiance_W_m2_sr_m=spectrum.spectral_density,
        setpoints=setpoints, time_bins=acquisition.time_bins,
        acquired_windows=acquisition.acquired_windows,
        configuration=acquisition.configuration, calibration=calibration,
        synthetic_test_only=acquisition.synthetic_test_only, rng=rng, clip_coordinate_roundoff=True,
    )
    assert calibration is not None  # The native predictor rejects a missing calibration.
    calibration_record = asdict(calibration)
    calibration_record["response_axis"]["center_wavelengths_m"] = (
        calibration.response_axis.center_wavelengths_m.tolist()
    )
    digest, record = _bind_configuration({
        "calibration": calibration_record,
        "setpoints_m": setpoints.center_wavelengths_m.tolist(),
        "wavelength_medium": setpoints.wavelength_medium,
        "time_bins": asdict(acquisition.time_bins),
        "acquired_windows": acquisition.acquired_windows, "random_seed": acquisition.random_seed,
        "synthetic_test_only": acquisition.synthetic_test_only,
        "clip_coordinate_roundoff": True,
    })
    bound_acquisition = replace(acquisition, setpoints=setpoints)
    return SR430SceneObservation(bound_acquisition, edges_s, counts_sr430, digest, record)
