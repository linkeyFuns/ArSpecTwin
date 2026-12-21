"""Time-resolved coupled-CR spectra, exposure integration and synthetic observations.

Reuses piecewise-constant matrix-exponential propagation, ``atomic_cr_spectrum``,
``SpectrumV2``/``forward_spectrum``, the generic instrument twin and the already
validated knot-aware Gauss-Legendre gate integrator. Instantaneous spectra and
window-averaged expectation spectra are reported separately; stochastic detector
noise is sampled once for the integrated observation, never summed across time
slices. All fixtures are synthetic; no workbench production entry is added.
"""

from __future__ import annotations

import contextlib
import json
from dataclasses import dataclass, field, replace
from math import isclose, isfinite
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic.kinetic_admission import AdmittedKinetics
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.forward import ForwardResult, forward_spectrum
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.kinetics.coupled_cr import (
    Boundary,
    CoupledCRSystem,
    build_coupled_cr_system,
    evolve_coupled_cr_at_times,
)
from arspectwin.schemas import Transition, WavelengthMedium
from arspectwin.simulate.coupled_cr_forward import (
    CoupledCRPeriod,
    _array_sha256,
    _canonical_sha256,
    _instrument_model_payload,
    _RadianceSource,
    _serialize_broadcast,
    _test_only_inputs,
    _validate_period,
)
from arspectwin.simulate.transient_sr430 import integrate_transient_gate
from arspectwin.spectra.contract_v2 import SpectralGridDeclaration, spectrum_v2
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.cr import AtomicCRSpectrum, atomic_cr_spectrum
from arspectwin.spectra.photon_energy import (
    LEGACY_PHOTON_ENERGY_CONVENTION,
    PhotonEnergyConvention,
)
from arspectwin.spectra.tau import OpticalDepth, TauSourceKind, synthetic_test_optical_depth

FloatArray = NDArray[np.float64]

_SCHEMA_VERSION = "1.0.0"
_ARRAYS_NAME = "coupled-cr-timeline.npz"
_MANIFEST_NAME = "coupled-cr-timeline.manifest.json"
_ARRAY_NAMES = frozenset({
    "sample_times_s",
    "populations_m3",
    "wavelength_m",
    "time_resolved_spectral_density_W_m2_sr_m",
    "instant_line_radiance_W_m2_sr",
    "exposure_windows_s",
    "exposure_integrated_population_m3_s",
    "exposure_mean_population_m3",
    "exposure_mean_spectral_density_W_m2_sr_m",
    "exposure_expected_linear_counts",
    "exposure_counts",
})


@dataclass(frozen=True)
class CoupledCRExposureWindow:
    start_s: float
    end_s: float


@dataclass(frozen=True)
class CoupledCRExposureObservation:
    """One window-averaged spectrum plus a single exposure-integrated observation."""

    window: CoupledCRExposureWindow
    exposure_s: float
    integrated_population_m3_s: FloatArray
    mean_population_m3: FloatArray
    mean_spectrum: AtomicCRSpectrum
    integrated_line_radiance_W_s_m2_sr: FloatArray
    forward: ForwardResult
    quadrature_panels: int
    quadrature_relative_error: float
    instrument_model_sha256: str
    seed: int | None
    instrument_model_payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CoupledCRTimelineResult:
    state_ids: tuple[str, ...]
    sample_times_s: FloatArray
    populations_m3: FloatArray
    wavelength_m: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention
    spectral_density_unit: str
    time_unit: str
    transition_ids: tuple[str, ...]
    instant_line_radiance_W_m2_sr: FloatArray
    time_resolved_spectral_density_W_m2_sr_m: FloatArray
    exposures: tuple[CoupledCRExposureObservation, ...]
    networks: tuple[CoupledCRSystem, ...]
    durations_s: tuple[float, ...]
    origin: Literal["synthetic", "external"]
    synthetic_test_only: bool
    synthetic_test_only_inputs: tuple[str, ...]
    seed: int | None
    rng_policy: str
    instrument_model_id: str
    instrument_model_sha256: str
    scientific_validation: Literal["not_validated"] = "not_validated"
    line_of_sight_m: float = 0.0
    gaussian_sigma_m: float | list[float] = 0.0
    lorentz_hwhm_m: float | list[float] = 0.0
    instrument_model_payload: dict[str, Any] = field(default_factory=dict)
    optical_depth_source_kind: str = "synthetic_test_only"
    optical_depth_synthetic_test_only: bool = True


@dataclass(frozen=True)
class WrittenCoupledCRTimelineArtifact:
    output_directory: Path
    arrays_path: Path
    manifest_path: Path
    arrays_file_sha256: str
    manifest_file_sha256: str


@dataclass(frozen=True)
class ValidatedCoupledCRTimelineArtifact:
    path: Path
    manifest_file_sha256: str
    arrays_file_sha256: str
    state_ids: tuple[str, ...]
    synthetic_test_only: bool
    sample_count: int
    exposure_count: int


def _selected_transitions(
    dataset: AtomicKineticDataset, radiative_ids: tuple[str, ...],
) -> tuple[Transition, ...]:
    if len(set(radiative_ids)) != len(radiative_ids):
        raise ValueError("duplicate radiative transition ID")
    chosen = set(radiative_ids)
    transitions = tuple(
        item for item in dataset.snapshot.transitions if item.transition_id in chosen
    )
    if len(transitions) != len(chosen) or not transitions:
        raise ValueError("unknown or empty radiative transition selection")
    if len({item.wavelength_medium for item in transitions}) != 1:
        raise ValueError("selected transitions must share one wavelength medium")
    return transitions


def _validate_sample_times(times: ArrayLike, total_s: float) -> FloatArray:
    values = np.asarray(times, dtype=np.float64)
    if (
        values.ndim != 1 or values.size == 0 or not np.all(np.isfinite(values))
        or np.any(values < 0.0) or (values.size > 1 and np.any(np.diff(values) <= 0.0))
    ):
        raise ValueError("sample_times_s must be finite nonnegative strictly increasing")
    if values[-1] > total_s + 1e-12 * max(1.0, total_s):
        raise ValueError("sample time exceeds total schedule duration")
    return values


def _validate_windows(
    windows: tuple[CoupledCRExposureWindow, ...], total_s: float,
) -> tuple[CoupledCRExposureWindow, ...]:
    if not windows:
        return (CoupledCRExposureWindow(0.0, total_s),)
    previous_end = -1.0
    for index, window in enumerate(windows):
        if (
            isinstance(window.start_s, bool) or isinstance(window.end_s, bool)
            or not isfinite(window.start_s) or not isfinite(window.end_s)
            or window.start_s < 0.0 or window.end_s <= window.start_s
            or window.end_s > total_s + 1e-12 * max(1.0, total_s)
            or window.start_s < previous_end - 1e-12 * max(1.0, total_s)
        ):
            raise ValueError(f"invalid or overlapping exposure window at index {index}")
        previous_end = window.end_s
    return windows


def _window_population_mean(
    initial: ArrayLike,
    segments: tuple[tuple[CoupledCRSystem, float], ...],
    drive_knots: FloatArray,
    window: CoupledCRExposureWindow,
    *,
    max_panels: int,
    rtol: float,
) -> tuple[FloatArray, FloatArray, int, float]:
    nodes, weights = np.polynomial.legendre.leggauss(5)
    gl_fracs = 0.5 * (nodes + 1.0)
    gl_norm_weights = 0.5 * weights

    def evaluate(value: FloatArray) -> FloatArray:
        return evolve_coupled_cr_at_times(initial, segments, value)

    integral, _, panels, rel_error = integrate_transient_gate(
        evaluate,
        t_a=window.start_s, t_b=window.end_s, drive_knots=drive_knots,
        gl_fracs=gl_fracs, gl_norm_weights=gl_norm_weights,
        output_size=len(segments[0][0].system.state_ids),
        baseline=0.0, adaptive=True, max_panels=max_panels, rtol=rtol,
        enforce_seed_budget=False,
    )
    if not np.all(np.isfinite(integral)) or np.any(integral < 0.0):
        raise ValueError("exposure-integrated population is non-finite or negative")
    if not isfinite(rel_error) or rel_error > rtol:
        raise ValueError(
            f"exposure population quadrature did not converge: {rel_error:.3e} > {rtol:.3e}"
        )
    return integral, integral / (window.end_s - window.start_s), panels, rel_error


def run_coupled_cr_timeline(
    data: AtomicKineticDataset | AdmittedKinetics,
    *,
    process_ids: tuple[str, ...],
    radiative_ids: tuple[str, ...],
    periods: tuple[CoupledCRPeriod, ...],
    sample_times_s: ArrayLike,
    initial_population_m3: ArrayLike,
    exposures: tuple[CoupledCRExposureWindow, ...] = (),
    boundary: Boundary = "closed",
    wavelength_m: ArrayLike,
    wavelength_medium: WavelengthMedium | str,
    line_of_sight_m: float,
    gaussian_sigma_m: float | ArrayLike,
    lorentz_hwhm_m: float | ArrayLike,
    instrument_model: GeneralSpectrometerModel,
    optical_depth: OpticalDepth | None = None,
    photon_energy_convention: PhotonEnergyConvention | str = (
        LEGACY_PHOTON_ENERGY_CONVENTION
    ),
    seed: int | None = None,
    quadrature_rtol: float = 1e-5,
    max_quadrature_panels: int = 256,
) -> CoupledCRTimelineResult:
    """Compute populations, instantaneous spectra and exposure-integrated observations."""

    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or seed < 0):
        raise ValueError("seed must be a nonnegative integer or None")
    if not isfinite(quadrature_rtol) or quadrature_rtol <= 0.0:
        raise ValueError("quadrature_rtol must be positive and finite")
    if isinstance(max_quadrature_panels, bool) or not isinstance(max_quadrature_panels, int) or (
        max_quadrature_panels < 4
    ):
        raise ValueError("max_quadrature_panels must be an integer >= 4")
    if not periods:
        raise ValueError("at least one operating period is required")
    if not isfinite(line_of_sight_m) or line_of_sight_m <= 0.0:
        raise ValueError("line of sight must be positive and finite")
    dataset = data.dataset if isinstance(data, AdmittedKinetics) else data
    target_medium = WavelengthMedium(wavelength_medium)
    convention = PhotonEnergyConvention(photon_energy_convention)
    if instrument_model.wavelength_medium is not target_medium:
        raise ValueError("instrument and timeline wavelength media differ")
    transitions = _selected_transitions(dataset, radiative_ids)

    networks: list[CoupledCRSystem] = []
    durations: list[float] = []
    source_terms: list[tuple[tuple[str, float], ...]] = []
    loss_terms: list[tuple[tuple[str, float], ...]] = []
    for period in periods:
        sources, losses = _validate_period(period, mode="transient", boundary=boundary)
        source_terms.append(tuple((state, float(value)) for state, value in sources.items()))
        loss_terms.append(tuple((state, float(value)) for state, value in losses.items()))
        network = build_coupled_cr_system(
            data, process_ids=process_ids, radiative_ids=radiative_ids,
            electron_temperature_eV=period.electron_temperature_eV,
            electron_density_m3=period.electron_density_m3,
            boundary=boundary, source_m3_s=sources or None, loss_s=losses or None,
        )
        networks.append(network)
        durations.append(float(period.duration_s))
    segments = tuple(
        (network, duration) for network, duration in zip(networks, durations, strict=True)
    )
    total_s = float(sum(durations))
    times = _validate_sample_times(sample_times_s, total_s)
    windows = _validate_windows(exposures, total_s)
    state_ids = networks[0].system.state_ids
    populations = evolve_coupled_cr_at_times(initial_population_m3, segments, times)
    wavelength = np.asarray(wavelength_m, dtype=np.float64)

    grid = SpectralGridDeclaration(
        wavelength_medium=target_medium,
        photon_energy_convention=convention,
        spectral_density_unit=SpectralDensityUnit.PER_METRE,
    )
    instant_spectra: list[AtomicCRSpectrum] = []
    cube_rows: list[FloatArray] = []
    line_rows: list[FloatArray] = []
    for row in populations:
        spectrum = atomic_cr_spectrum(
            dataset.snapshot, transitions, wavelength,
            population_by_level_m3=dict(zip(state_ids, map(float, row), strict=True)),
            line_of_sight_m=line_of_sight_m,
            gaussian_sigma_m=gaussian_sigma_m, lorentz_hwhm_m=lorentz_hwhm_m,
            photon_energy_convention=convention, wavelength_medium=target_medium,
        )
        instant_spectra.append(spectrum)
        cube_rows.append(np.asarray(spectrum.spectral_density_W_m2_sr_m, dtype=np.float64))
        line_rows.append(np.asarray(spectrum.integrated_line_radiance_W_m2_sr, dtype=np.float64))
    cube = np.stack(cube_rows)
    instant_lines = np.stack(line_rows)

    tau = optical_depth
    if tau is None:
        if dataset.origin != "synthetic":
            raise ValueError("explicit optical depth is required for non-synthetic data")
        tau = synthetic_test_optical_depth(
            wavelength, wavelength_medium=target_medium, scale=0.0,
            source_id="coupled-cr-timeline-synthetic-zero-tau", confirm_test_only=True,
        )
    if not isinstance(tau, OpticalDepth):
        raise TypeError("optical_depth must be an OpticalDepth with an explicit source")
    test_only_inputs = _test_only_inputs(dataset, tau)
    tau_synthetic = bool(
        tau.source.synthetic_test_only
        or tau.source.kind is TauSourceKind.SYNTHETIC_TEST_ONLY
    )
    drive_knots = np.cumsum(np.asarray(durations, dtype=np.float64))
    exposure_observations: list[CoupledCRExposureObservation] = []
    for index, window in enumerate(windows):
        integral, mean_population, panels, rel_error = _window_population_mean(
            initial_population_m3, segments, drive_knots, window,
            max_panels=max_quadrature_panels, rtol=quadrature_rtol,
        )
        mean_spectrum = atomic_cr_spectrum(
            dataset.snapshot, transitions, wavelength,
            population_by_level_m3=dict(
                zip(state_ids, map(float, mean_population), strict=True)
            ),
            line_of_sight_m=line_of_sight_m,
            gaussian_sigma_m=gaussian_sigma_m, lorentz_hwhm_m=lorentz_hwhm_m,
            photon_energy_convention=convention, wavelength_medium=target_medium,
        )
        spectrum_v2_input = spectrum_v2(
            _RadianceSource(
                mean_spectrum.wavelength_m,
                mean_spectrum.spectral_density_W_m2_sr_m,
                mean_spectrum.wavelength_medium,
                mean_spectrum.photon_energy_convention,
            ),
            grid=grid,
        )
        exposure_s = window.end_s - window.start_s
        exposure_model = replace(instrument_model, exposure_s=exposure_s)
        window_seed: int | None = None
        if seed is None:
            rng = None
        else:
            derived = np.random.SeedSequence([seed, index]).generate_state(1, dtype=np.uint32)
            window_seed = int(derived[0])
            rng = np.random.default_rng(window_seed)
        forward = forward_spectrum(
            spectrum_v2_input, tau, instrument_model=exposure_model, rng=rng,
        )
        exposure_observations.append(CoupledCRExposureObservation(
            window=window,
            exposure_s=exposure_s,
            integrated_population_m3_s=integral,
            mean_population_m3=mean_population,
            mean_spectrum=mean_spectrum,
            integrated_line_radiance_W_s_m2_sr=(
                np.asarray(mean_spectrum.integrated_line_radiance_W_m2_sr, dtype=np.float64)
                * exposure_s
            ),
            forward=forward,
            quadrature_panels=panels,
            quadrature_relative_error=rel_error,
            instrument_model_sha256=_canonical_sha256(_instrument_model_payload(exposure_model)),
            seed=window_seed,
            instrument_model_payload=_instrument_model_payload(exposure_model),
        ))
    model_payload = _instrument_model_payload(instrument_model)
    return CoupledCRTimelineResult(
        state_ids=state_ids,
        sample_times_s=times,
        populations_m3=np.asarray(populations, dtype=np.float64),
        wavelength_m=wavelength,
        wavelength_medium=target_medium,
        photon_energy_convention=convention,
        spectral_density_unit=SpectralDensityUnit.PER_METRE.value,
        time_unit="s",
        transition_ids=tuple(instant_spectra[0].transition_ids),
        instant_line_radiance_W_m2_sr=instant_lines,
        time_resolved_spectral_density_W_m2_sr_m=cube,
        exposures=tuple(exposure_observations),
        networks=tuple(networks),
        durations_s=tuple(durations),
        origin=dataset.origin,
        synthetic_test_only=dataset.origin == "synthetic",
        synthetic_test_only_inputs=test_only_inputs,
        seed=seed,
        rng_policy=(
            "deterministic_no_rng" if seed is None
            else "numpy_seed_sequence_child_per_exposure"
        ),
        instrument_model_id=instrument_model.model_id,
        instrument_model_sha256=_canonical_sha256(model_payload),
        line_of_sight_m=float(line_of_sight_m),
        gaussian_sigma_m=_serialize_broadcast(gaussian_sigma_m),
        lorentz_hwhm_m=_serialize_broadcast(lorentz_hwhm_m),
        instrument_model_payload=model_payload,
        optical_depth_source_kind=tau.source.kind.value,
        optical_depth_synthetic_test_only=tau_synthetic,
    )


def write_coupled_cr_timeline_artifact(
    result: CoupledCRTimelineResult, output_directory: str | Path,
) -> WrittenCoupledCRTimelineArtifact:
    """Write a new non-overwriting timeline NPZ and checksummed manifest."""

    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite existing timeline artifact: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    arrays_path = directory / _ARRAYS_NAME
    manifest_path = directory / _MANIFEST_NAME
    exposures = result.exposures
    if any(item.forward.instrument_observation is None for item in exposures):
        raise ValueError("timeline artifact requires exposure instrument observations")
    arrays: dict[str, Any] = {
        "sample_times_s": np.asarray(result.sample_times_s, dtype=np.float64),
        "populations_m3": np.asarray(result.populations_m3, dtype=np.float64),
        "wavelength_m": np.asarray(result.wavelength_m, dtype=np.float64),
        "time_resolved_spectral_density_W_m2_sr_m": np.asarray(
            result.time_resolved_spectral_density_W_m2_sr_m, dtype=np.float64
        ),
        "instant_line_radiance_W_m2_sr": np.asarray(
            result.instant_line_radiance_W_m2_sr, dtype=np.float64
        ),
        "exposure_windows_s": np.asarray(
            [[item.window.start_s, item.window.end_s] for item in exposures],
            dtype=np.float64,
        ),
        "exposure_integrated_population_m3_s": np.asarray(
            [item.integrated_population_m3_s for item in exposures], dtype=np.float64
        ),
        "exposure_mean_population_m3": np.asarray(
            [item.mean_population_m3 for item in exposures], dtype=np.float64
        ),
        "exposure_mean_spectral_density_W_m2_sr_m": np.asarray(
            [item.mean_spectrum.spectral_density_W_m2_sr_m for item in exposures],
            dtype=np.float64,
        ),
        "exposure_expected_linear_counts": np.asarray(
            [cast(Any, item.forward.instrument_observation).expected_linear_counts
             for item in exposures],
            dtype=np.float64,
        ),
        "exposure_counts": np.asarray(
            [cast(Any, item.forward.instrument_observation).counts for item in exposures],
            dtype=np.float64,
        ),
    }
    try:
        np.savez_compressed(arrays_path, **arrays)
        arrays_hash = file_sha256(arrays_path)
        payload = {
            "schema_version": _SCHEMA_VERSION,
            "status": (
                "synthetic_software_test_only"
                if result.synthetic_test_only else "admitted_local_simulation_only"
            ),
            "origin": result.origin,
            "synthetic_test_only": result.synthetic_test_only,
            "scientific_validation": result.scientific_validation,
            "production_model_release": "not_released",
            "wavelength_medium": result.wavelength_medium.value,
            "photon_energy_convention": result.photon_energy_convention.value,
            "spectral_density_unit": result.spectral_density_unit,
            "time_unit": result.time_unit,
            "population_unit": "m-3",
            "instrument_model_id": result.instrument_model_id,
            "instrument_model_sha256": result.instrument_model_sha256,
            "instrument_model": result.instrument_model_payload,
            "identity": {
                "kinetics_origin": result.origin,
                "optical_depth_source_kind": result.optical_depth_source_kind,
                "optical_depth_synthetic_test_only": result.optical_depth_synthetic_test_only,
                "synthetic_test_only_inputs": list(result.synthetic_test_only_inputs),
            },
            "randomness": {
                "seed": result.seed,
                "rng_policy": result.rng_policy,
                "per_exposure_seed_sequence": result.seed is not None,
                "replay_scope": (
                    "deterministic_no_random_draws_without_seed"
                    if result.seed is None
                    else "numpy_seed_sequence_child_per_exposure_same_version"
                ),
                "seed_derivation": (
                    None if result.seed is None
                    else "numpy.random.SeedSequence([seed, exposure_index])"
                    ".generate_state(1, uint32)"
                ),
            },
            "state_ids": list(result.state_ids),
            "transition_ids": list(result.transition_ids),
            "curve_contract": {
                "instantaneous_spectra": "time_resolved_spectral_density_W_m2_sr_m",
                "instantaneous_line_series": "instant_line_radiance_W_m2_sr",
                "exposure_integrated": "mean spectrum times exposure; counts sampled once",
            },
            "run_parameters": {
                "line_of_sight_m": result.line_of_sight_m,
                "gaussian_sigma_m": result.gaussian_sigma_m,
                "lorentz_hwhm_m": result.lorentz_hwhm_m,
                "durations_s": list(result.durations_s),
            },
            "exposures": [
                {
                    "start_s": item.window.start_s,
                    "end_s": item.window.end_s,
                    "exposure_s": item.exposure_s,
                    "quadrature_panels": item.quadrature_panels,
                    "quadrature_relative_error": item.quadrature_relative_error,
                    "instrument_model_sha256": item.instrument_model_sha256,
                    "instrument_model": item.instrument_model_payload,
                    "seed": item.seed,
                }
                for item in exposures
            ],
            "array_sha256": {name: _array_sha256(value) for name, value in arrays.items()},
            "arrays_file_sha256": arrays_hash,
        }
        manifest_path.write_text(
            json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
            encoding="utf-8", newline="\n",
        )
    except Exception:
        for item in (arrays_path, manifest_path):
            with contextlib.suppress(OSError):
                item.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            directory.rmdir()
        raise
    return WrittenCoupledCRTimelineArtifact(
        output_directory=directory, arrays_path=arrays_path, manifest_path=manifest_path,
        arrays_file_sha256=arrays_hash, manifest_file_sha256=file_sha256(manifest_path),
    )


def validate_coupled_cr_timeline_artifact(
    output_directory: str | Path,
) -> ValidatedCoupledCRTimelineArtifact:
    """Verify timeline checksums, data contract and array shapes/nonnegativity."""

    directory = Path(output_directory).resolve()
    manifest_path = directory / _MANIFEST_NAME
    arrays_path = directory / _ARRAYS_NAME
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError(f"invalid timeline manifest: {error}") from error
    if not isinstance(payload, dict) or payload.get("schema_version") != _SCHEMA_VERSION:
        raise ValueError("unsupported timeline manifest schema")
    if payload.get("scientific_validation") != "not_validated":
        raise ValueError("timeline artifact must not claim scientific validation")
    if payload.get("production_model_release") != "not_released":
        raise ValueError("timeline artifact must not claim production release")
    if payload.get("status") not in (
        "synthetic_software_test_only", "admitted_local_simulation_only"
    ):
        raise ValueError("timeline artifact status is invalid")
    origin = payload.get("origin")
    synthetic = payload.get("synthetic_test_only")
    if origin not in ("synthetic", "external") or synthetic is not (
        origin == "synthetic"
    ):
        raise ValueError("timeline artifact origin/synthetic flag is inconsistent")
    if payload.get("status") != (
        "synthetic_software_test_only" if synthetic else "admitted_local_simulation_only"
    ):
        raise ValueError("timeline artifact status conflicts with origin")
    try:
        actual_hash = file_sha256(arrays_path)
    except OSError as error:
        raise ValueError(f"timeline arrays file is missing: {error}") from error
    if payload.get("arrays_file_sha256") != actual_hash:
        raise ValueError("timeline arrays hash does not match manifest")
    for key, expected in (
        ("wavelength_medium", None), ("photon_energy_convention", None),
        ("spectral_density_unit", "per_metre"), ("time_unit", "s"),
        ("population_unit", "m-3"),
    ):
        if expected is not None and payload.get(key) != expected:
            raise ValueError(f"timeline coordinate contract mismatch: {key}")
    if payload.get("wavelength_medium") not in {item.value for item in WavelengthMedium}:
        raise ValueError("timeline wavelength_medium is invalid")
    if payload.get("photon_energy_convention") not in {
        item.value for item in PhotonEnergyConvention
    }:
        raise ValueError("timeline photon_energy_convention is invalid")
    state_ids = payload.get("state_ids")
    transition_ids = payload.get("transition_ids")
    if (
        not isinstance(state_ids, list) or not state_ids
        or not isinstance(transition_ids, list) or not transition_ids
    ):
        raise ValueError("timeline state/transition IDs are missing")
    exposures_meta = payload.get("exposures")
    if not isinstance(exposures_meta, list) or not exposures_meta:
        raise ValueError("timeline exposures metadata is missing")
    identity = payload.get("identity")
    if not isinstance(identity, dict):
        raise ValueError("timeline identity contract is missing")
    inputs = identity.get("synthetic_test_only_inputs")
    if (
        not isinstance(inputs, list)
        or any(not isinstance(item, str) or not item for item in inputs)
        or len(set(inputs)) != len(inputs)
        or not set(inputs) <= {"synthetic_kinetics", "synthetic_optical_depth"}
    ):
        raise ValueError("timeline synthetic_test_only_inputs is invalid")
    tau_kind = identity.get("optical_depth_source_kind")
    tau_synthetic = identity.get("optical_depth_synthetic_test_only")
    if not isinstance(tau_kind, str) or not tau_kind or not isinstance(tau_synthetic, bool):
        raise ValueError("timeline optical-depth identity is missing or invalid")
    if tau_synthetic != ("synthetic_optical_depth" in inputs):
        raise ValueError("timeline optical-depth test flag conflicts with test-only inputs")
    if origin == "synthetic":
        if not synthetic or "synthetic_kinetics" not in inputs:
            raise ValueError("synthetic timeline must declare synthetic kinetics identity")
    elif synthetic or inputs or tau_synthetic:
        raise ValueError("external timeline must not declare test-only inputs")
    model_id = payload.get("instrument_model_id")
    model_sha = payload.get("instrument_model_sha256")
    model_payload = payload.get("instrument_model")
    if (
        not isinstance(model_id, str) or not model_id
        or not isinstance(model_sha, str) or not model_sha.startswith("sha256:")
        or len(model_sha) != 71
        or not isinstance(model_payload, dict)
        or model_payload.get("model_id") != model_id
        or _canonical_sha256(model_payload) != model_sha
        or model_payload.get("wavelength_medium") != payload.get("wavelength_medium")
    ):
        raise ValueError("timeline instrument model identity is missing or invalid")
    randomness = payload.get("randomness")
    if not isinstance(randomness, dict):
        raise ValueError("timeline randomness contract is missing")
    root_seed = randomness.get("seed")
    if root_seed is not None and (
        isinstance(root_seed, bool) or not isinstance(root_seed, int) or root_seed < 0
    ):
        raise ValueError("timeline random seed is invalid")
    expected_policy = (
        "deterministic_no_rng" if root_seed is None
        else "numpy_seed_sequence_child_per_exposure"
    )
    if (
        randomness.get("rng_policy") != expected_policy
        or randomness.get("per_exposure_seed_sequence") is not (root_seed is not None)
        or not isinstance(randomness.get("replay_scope"), str)
        or not randomness.get("replay_scope")
    ):
        raise ValueError("timeline randomness/replay contract is inconsistent")
    if root_seed is not None:
        derivation = randomness.get("seed_derivation")
        if not isinstance(derivation, str) or "SeedSequence" not in derivation:
            raise ValueError("timeline seed derivation metadata is missing")
    previous_end = -1.0
    exposure_models: list[dict[str, Any]] = []
    for index, meta in enumerate(exposures_meta):
        if not isinstance(meta, dict):
            raise ValueError("timeline exposure metadata must be objects")
        start = meta.get("start_s")
        end = meta.get("end_s")
        if (
            isinstance(start, bool) or isinstance(end, bool)
            or not isinstance(start, (int, float)) or not isinstance(end, (int, float))
            or not isfinite(float(start)) or not isfinite(float(end))
            or float(start) < 0.0 or float(end) <= float(start)
            or float(start) < previous_end - 1e-12
        ):
            raise ValueError("timeline exposure window metadata is invalid")
        previous_end = float(end)
        duration = meta.get("exposure_s")
        if (
            isinstance(duration, bool) or not isinstance(duration, (int, float))
            or not isfinite(float(duration))
            or not isclose(
                float(duration), float(end) - float(start),
                rel_tol=1e-12, abs_tol=0.0,
            )
        ):
            raise ValueError("timeline exposure duration metadata disagrees with window")
        panels = meta.get("quadrature_panels")
        rel_error = meta.get("quadrature_relative_error")
        if (
            isinstance(panels, bool) or not isinstance(panels, int) or panels < 2
            or isinstance(rel_error, bool) or not isinstance(rel_error, (int, float))
            or not isfinite(float(rel_error)) or float(rel_error) < 0.0
            or float(rel_error) > 1.0
        ):
            raise ValueError("timeline exposure quadrature metadata is invalid")
        exp_seed = meta.get("seed")
        if root_seed is None:
            if exp_seed is not None:
                raise ValueError("deterministic timeline exposure seed must be null")
        elif isinstance(exp_seed, bool) or not isinstance(exp_seed, int) or exp_seed < 0:
            raise ValueError("timeline exposure seed is invalid")
        else:
            expected_seed = int(
                np.random.SeedSequence([root_seed, index]).generate_state(1, dtype=np.uint32)[0]
            )
            if exp_seed != expected_seed:
                raise ValueError("timeline exposure seed does not match recorded derivation")
        exp_model = meta.get("instrument_model")
        exp_hash = meta.get("instrument_model_sha256")
        if (
            not isinstance(exp_model, dict)
            or not isinstance(exp_hash, str)
            or _canonical_sha256(exp_model) != exp_hash
            or exp_model.get("wavelength_medium") != payload.get("wavelength_medium")
            or not isclose(
                float(exp_model.get("exposure_s", -1.0)),
                float(meta.get("exposure_s", -1.0)), rel_tol=1e-12, abs_tol=0.0,
            )
        ):
            raise ValueError("timeline exposure instrument model identity is invalid")
        exposure_models.append(exp_model)
    array_hashes = payload.get("array_sha256")
    if not isinstance(array_hashes, dict) or set(array_hashes) != _ARRAY_NAMES:
        raise ValueError("timeline array_sha256 contract is incomplete")
    try:
        with np.load(arrays_path, allow_pickle=False) as loaded:
            if set(loaded.files) != _ARRAY_NAMES:
                raise ValueError("timeline arrays have missing or extra fields")
            arrays = {name: np.array(loaded[name], copy=True) for name in loaded.files}
    except (OSError, ValueError) as error:
        if isinstance(error, ValueError) and "timeline arrays" in str(error):
            raise
        raise ValueError(f"timeline arrays file is invalid: {error}") from error
    for name, array in arrays.items():
        finite = np.asarray(array, dtype=np.float64)
        if not np.all(np.isfinite(finite)):
            raise ValueError(f"timeline array is not finite: {name}")
        if name != "exposure_windows_s" and np.any(finite < 0.0):
            raise ValueError(f"timeline array is negative: {name}")
        if array_hashes.get(name) != _array_sha256(array):
            raise ValueError(f"timeline array digest mismatch: {name}")
    samples = arrays["sample_times_s"]
    populations = arrays["populations_m3"]
    wavelength = arrays["wavelength_m"]
    cube = arrays["time_resolved_spectral_density_W_m2_sr_m"]
    lines = arrays["instant_line_radiance_W_m2_sr"]
    windows = arrays["exposure_windows_s"]
    mean_pop = arrays["exposure_mean_population_m3"]
    n_exp = len(exposures_meta)
    pixel_count = model_payload.get("pixel_count")
    if isinstance(pixel_count, bool) or not isinstance(pixel_count, int) or pixel_count <= 0:
        raise ValueError("timeline instrument pixel_count is invalid")
    integrated_pop = arrays["exposure_integrated_population_m3_s"]
    mean_spectrum = arrays["exposure_mean_spectral_density_W_m2_sr_m"]
    expected_counts = arrays["exposure_expected_linear_counts"]
    exposure_counts = arrays["exposure_counts"]
    if (
        samples.ndim != 1 or samples.size == 0
        or np.any(np.diff(samples) <= 0.0)
        or populations.shape != (samples.size, len(state_ids))
        or wavelength.ndim != 1 or wavelength.size < 3
        or np.any(np.diff(wavelength) <= 0.0)
        or cube.shape != (samples.size, wavelength.size)
        or lines.shape != (samples.size, len(transition_ids))
        or windows.shape != (n_exp, 2)
        or np.any(windows[:, 1] <= windows[:, 0])
        or (n_exp > 1 and np.any(windows[1:, 0] < windows[:-1, 1] - 1e-12))
        or integrated_pop.shape != (n_exp, len(state_ids))
        or mean_pop.shape != (n_exp, len(state_ids))
        or mean_spectrum.shape != (n_exp, wavelength.size)
        or expected_counts.shape != exposure_counts.shape
        or expected_counts.ndim != 2 or expected_counts.shape[0] != n_exp
        or expected_counts.shape[1] != pixel_count
        or any(exp_model.get("pixel_count") != pixel_count for exp_model in exposure_models)
        or not np.allclose(
            integrated_pop,
            mean_pop * (windows[:, 1] - windows[:, 0])[:, None],
            rtol=1e-12, atol=0.0,
        )
    ):
        raise ValueError("timeline arrays have inconsistent shapes or exposure semantics")
    return ValidatedCoupledCRTimelineArtifact(
        path=directory,
        manifest_file_sha256=file_sha256(manifest_path),
        arrays_file_sha256=actual_hash,
        state_ids=tuple(state_ids),
        synthetic_test_only=bool(synthetic),
        sample_count=int(samples.size),
        exposure_count=len(exposures_meta),
    )
