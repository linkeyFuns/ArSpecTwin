"""Synthetic-capable coupled-CR forward pipeline and artifact archiving.

The pipeline composes the existing canonical contracts and forward services:
canonical kinetic dataset -> ``build_coupled_cr_system`` / ``RateSystem`` ->
steady or transient populations -> ``atomic_cr_spectrum`` -> ``forward_spectrum``
-> instrument observation -> checksummed local artifact. It adds no workbench
endpoint and never labels synthetic fixtures as real argon data or validation.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from math import isfinite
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
    evolve_coupled_cr,
    solve_coupled_cr_steady,
)
from arspectwin.kinetics.system import steady_state_residual
from arspectwin.schemas import Transition, WavelengthMedium
from arspectwin.spectra.contract_v2 import (
    SpectralGridDeclaration,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.cr import AtomicCRSpectrum, atomic_cr_spectrum
from arspectwin.spectra.photon_energy import (
    LEGACY_PHOTON_ENERGY_CONVENTION,
    PhotonEnergyConvention,
)
from arspectwin.spectra.tau import (
    OpticalDepth,
    TauSourceKind,
    synthetic_test_optical_depth,
)

FloatArray = NDArray[np.float64]

_SCHEMA_VERSION = "1.1.0"
_LEGACY_SCHEMA_VERSIONS = frozenset({"1.0.0"})
_ARRAYS_NAME = "coupled-cr-forward.npz"
_MANIFEST_NAME = "coupled-cr-forward.manifest.json"
_TIME_UNIT = "s"
_POPULATION_UNIT = "m-3"
_SPECTRAL_RADIANCE_UNIT = "W m-2 sr-1 m-1"
_ARRAY_NAMES = frozenset({
    "populations_m3",
    "final_population_m3",
    "times_s",
    "wavelength_m",
    "intrinsic_spectral_density_W_m2_sr_m",
    "integrated_line_radiance_W_m2_sr",
    "emergent_spectral_radiance_W_m2_sr_m",
    "optical_depth",
    "pixel_centers_m",
    "expected_linear_counts",
    "counts",
    "saturated_mask",
    "bad_pixel_mask",
    "cosmic_ray_mask",
})


@dataclass
class _RadianceSource:
    """Adapt read-only model results to the SpectrumV2 factory protocol."""

    wavelength_m: FloatArray
    spectral_density_W_m2_sr_m: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


@dataclass(frozen=True)
class CoupledCRPeriod:
    """One piecewise-constant electron condition and optional open-boundary terms."""

    electron_temperature_eV: float
    electron_density_m3: float
    duration_s: float = 0.0
    source_m3_s: tuple[tuple[str, float], ...] = ()
    loss_s: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class CoupledCRForwardResult:
    mode: Literal["steady", "transient"]
    state_ids: tuple[str, ...]
    times_s: FloatArray
    populations_m3: FloatArray
    final_population_m3: FloatArray
    networks: tuple[CoupledCRSystem, ...]
    durations_s: tuple[float, ...]
    relative_residual: float | None
    max_element_conservation_error: float | None
    intrinsic: AtomicCRSpectrum
    forward: ForwardResult
    origin: Literal["synthetic", "external"]
    synthetic_test_only: bool
    scientific_validation: Literal["not_validated"] = "not_validated"
    source_terms_by_period: tuple[tuple[tuple[str, float], ...], ...] = ()
    loss_terms_by_period: tuple[tuple[tuple[str, float], ...], ...] = ()
    wavelength_medium: WavelengthMedium = WavelengthMedium.VACUUM
    photon_energy_convention: PhotonEnergyConvention = LEGACY_PHOTON_ENERGY_CONVENTION
    spectral_density_unit: str = SpectralDensityUnit.PER_METRE.value
    time_unit: str = _TIME_UNIT
    instrument_model_id: str = ""
    instrument_model_sha256: str = ""
    seed: int | None = None
    rng_policy: str = "deterministic_no_rng"
    optical_depth_source_kind: str = "synthetic_test_only"
    optical_depth_synthetic_test_only: bool = True
    synthetic_test_only_inputs: tuple[str, ...] = ()
    line_of_sight_m: float = 0.0
    gaussian_sigma_m: float | list[float] = 0.0
    lorentz_hwhm_m: float | list[float] = 0.0
    instrument_model_payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class WrittenCoupledCRForwardArtifact:
    output_directory: Path
    arrays_path: Path
    manifest_path: Path
    arrays_file_sha256: str
    manifest_file_sha256: str


@dataclass(frozen=True)
class ValidatedCoupledCRForwardArtifact:
    path: Path
    manifest_file_sha256: str
    arrays_file_sha256: str
    state_ids: tuple[str, ...]
    mode: Literal["steady", "transient"]
    synthetic_test_only: bool
    population_rows: int
    schema_version: str = _SCHEMA_VERSION
    legacy_archive: bool = False
    contract_verified: bool = False
    coordinates_verified: bool = False
    instrument_identity_verified: bool = False


@dataclass(frozen=True)
class CoupledCRReplayAudit:
    """Separate file integrity, data-contract validation, and numerical recomputation audit."""

    path: Path
    file_integrity_verified: bool
    contract_verified: bool
    numerical_replay_verified: bool
    legacy_archive: bool
    max_population_abs_error: float
    max_spectrum_abs_error: float
    max_count_abs_error: float
    seed_replayed: int | None


def load_synthetic_kinetic_dataset(path: str | Path) -> AtomicKineticDataset:
    """Read a canonical JSON dataset and enforce the explicit synthetic origin."""

    dataset = AtomicKineticDataset.model_validate_json(
        Path(path).read_text(encoding="utf-8")
    )
    if dataset.origin != "synthetic":
        raise ValueError("load_synthetic_kinetic_dataset requires origin='synthetic'")
    return dataset


def _mapping_terms(items: tuple[tuple[str, float], ...], label: str) -> dict[str, float]:
    result: dict[str, float] = {}
    for state, value in items:
        if state in result:
            raise ValueError(f"duplicate {label} state: {state}")
        if isinstance(value, bool) or not isfinite(value) or value < 0.0:
            raise ValueError(f"{label} values must be finite and nonnegative")
        result[state] = float(value)
    return result


def _validate_period(
    period: CoupledCRPeriod, *, mode: Literal["steady", "transient"], boundary: Boundary,
) -> tuple[dict[str, float], dict[str, float]]:
    if (
        isinstance(period.electron_temperature_eV, bool)
        or not isfinite(period.electron_temperature_eV)
        or period.electron_temperature_eV <= 0.0
        or isinstance(period.electron_density_m3, bool)
        or not isfinite(period.electron_density_m3)
        or period.electron_density_m3 < 0.0
    ):
        raise ValueError("finite positive temperature and nonnegative density required")
    if mode == "transient" and (
        isinstance(period.duration_s, bool)
        or not isfinite(period.duration_s)
        or period.duration_s <= 0.0
    ):
        raise ValueError("transient period duration must be positive and finite")
    if mode == "steady" and not isfinite(period.duration_s):
        raise ValueError("steady condition duration metadata must be finite")
    sources = _mapping_terms(period.source_m3_s, "boundary source")
    losses = _mapping_terms(period.loss_s, "boundary loss")
    if boundary == "closed" and (sources or losses):
        raise ValueError("closed populations cannot include external sources or losses")
    return sources, losses


def _conservation_error(
    populations: FloatArray,
    elements: tuple[str, ...],
    reference: Mapping[str, float],
) -> float:
    element_array = np.asarray(elements)
    worst = 0.0
    for element, expected in reference.items():
        mask = element_array == element
        totals = populations[:, mask].sum(axis=1)
        error = float(np.max(np.abs(totals - expected)))
        relative = error / expected if expected > 0.0 else error
        worst = max(worst, relative)
    return worst


def _steady_relative_residual(network: CoupledCRSystem, population: FloatArray) -> float:
    system = network.system
    residual = steady_state_residual(system, population)
    scale = max(
        float(np.linalg.norm(system.source_m3_s)),
        float(np.linalg.norm(system.matrix_s, ord=2) * np.linalg.norm(population)),
        np.finfo(np.float64).tiny,
    )
    value = float(np.linalg.norm(residual) / scale)
    if not isfinite(value):
        raise ValueError("non-finite steady residual")
    return value


def _element_reference(
    populations: FloatArray, elements: tuple[str, ...],
) -> dict[str, float]:
    element_array = np.asarray(elements)
    return {
        element: float(populations[0, element_array == element].sum())
        for element in dict.fromkeys(elements)
    }


def _selected_transitions(
    dataset: AtomicKineticDataset, radiative_ids: tuple[str, ...],
) -> tuple[Transition, ...]:
    if len(set(radiative_ids)) != len(radiative_ids):
        raise ValueError("duplicate radiative transition ID")
    selected = set(radiative_ids)
    transitions = tuple(
        transition for transition in dataset.snapshot.transitions
        if transition.transition_id in selected
    )
    if len(transitions) != len(selected):
        raise ValueError("unknown radiative transition ID")
    if not transitions:
        raise ValueError("at least one radiative transition is required for a spectrum")
    if len({transition.wavelength_medium for transition in transitions}) != 1:
        raise ValueError("selected transitions must share one wavelength medium")
    return transitions


def _canonical_sha256(payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return "sha256:" + sha256(encoded).hexdigest()


def _array_sha256(values: Any) -> str:
    array = np.ascontiguousarray(values)
    digest = sha256()
    digest.update(str(array.dtype).encode("ascii"))
    digest.update(json.dumps(list(array.shape)).encode("ascii"))
    digest.update(array.tobytes())
    return "sha256:" + digest.hexdigest()


def _instrument_model_payload(model: GeneralSpectrometerModel) -> dict[str, Any]:
    return {
        "model_id": model.model_id,
        "wavelength_medium": model.wavelength_medium.value,
        "pixel_count": int(model.pixel_edges_m.size - 1),
        "exposure_s": float(model.exposure_s),
        "conversion_counts_m2_sr_per_joule": float(model.conversion_counts_m2_sr_per_joule),
        "dark_rate_counts_s": float(model.dark_rate_counts_s),
        "read_noise_std_counts": float(model.read_noise_std_counts),
        "full_well_counts": float(model.full_well_counts),
        "adc_bits": int(model.adc_bits),
        "nonlinearity_curvature": float(model.nonlinearity_curvature),
        "bad_pixel_indices": list(model.bad_pixel_indices),
        "curve_out_of_bounds_policy": model.curve_out_of_bounds_policy,
        "array_sha256": {
            "pixel_edges_m": _array_sha256(model.pixel_edges_m),
            "ilsf_wavelength_m": _array_sha256(model.ilsf_wavelength_m),
            "ilsf_fwhm_m": _array_sha256(model.ilsf_fwhm_m),
            "ilsf_lorentz_fraction": _array_sha256(model.ilsf_lorentz_fraction),
            "response_wavelength_m": _array_sha256(model.response_wavelength_m),
            "response": _array_sha256(model.response),
        },
    }


def _serialize_broadcast(value: float | ArrayLike) -> float | list[float]:
    array = np.asarray(value, dtype=np.float64)
    if array.ndim == 0:
        if not isfinite(float(array)):
            raise ValueError("line broadening parameter must be finite")
        return float(array)
    if array.ndim != 1 or not np.all(np.isfinite(array)):
        raise ValueError("line broadening parameter array must be finite 1-D")
    return [float(item) for item in array]


def _test_only_inputs(
    dataset: AtomicKineticDataset,
    optical_depth: OpticalDepth,
    *,
    is_validation: bool = False,
) -> tuple[str, ...]:
    inputs: list[str] = []
    if dataset.origin == "synthetic":
        inputs.append("synthetic_kinetics")
    tau_synthetic = bool(
        optical_depth.source.synthetic_test_only
        or optical_depth.source.kind is TauSourceKind.SYNTHETIC_TEST_ONLY
    )
    if tau_synthetic:
        inputs.append("synthetic_optical_depth")
    if dataset.origin != "synthetic" and tau_synthetic:
        raise ValueError(
            "external kinetics cannot be combined with synthetic_test_only optical depth"
        )
    if is_validation and dataset.origin == "external" and inputs:
        raise ValueError("external archive cannot carry test-only input flags")
    return tuple(inputs)


def run_coupled_cr_forward(
    data: AtomicKineticDataset | AdmittedKinetics,
    *,
    process_ids: tuple[str, ...],
    radiative_ids: tuple[str, ...],
    periods: tuple[CoupledCRPeriod, ...],
    mode: Literal["steady", "transient"] = "steady",
    initial_population_m3: ArrayLike | None = None,
    totals_m3: Mapping[str, float] | None = None,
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
) -> CoupledCRForwardResult:
    """Run the canonical coupled-CR population, spectrum and instrument chain."""

    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or seed < 0):
        raise ValueError("seed must be a nonnegative integer or None")
    if mode not in ("steady", "transient"):
        raise ValueError("mode must be steady or transient")
    if not periods:
        raise ValueError("at least one operating period is required")
    if mode == "steady" and len(periods) != 1:
        raise ValueError("steady mode requires exactly one operating period")
    if mode == "steady" and initial_population_m3 is not None:
        raise ValueError("steady mode does not use an initial population")
    if mode == "transient" and initial_population_m3 is None:
        raise ValueError("transient mode requires an initial population")
    if mode == "transient" and totals_m3 is not None:
        raise ValueError("transient mode cannot be assigned closed inventory totals")

    dataset = data.dataset if isinstance(data, AdmittedKinetics) else data
    target_medium = WavelengthMedium(wavelength_medium)
    convention = PhotonEnergyConvention(photon_energy_convention)
    if instrument_model.wavelength_medium is not target_medium:
        raise ValueError("instrument and pipeline wavelength media differ")
    transitions = _selected_transitions(dataset, radiative_ids)

    networks: list[CoupledCRSystem] = []
    durations: list[float] = []
    source_terms: list[tuple[tuple[str, float], ...]] = []
    loss_terms: list[tuple[tuple[str, float], ...]] = []
    for period in periods:
        sources, losses = _validate_period(period, mode=mode, boundary=boundary)
        source_terms.append(tuple((state, float(value)) for state, value in sources.items()))
        loss_terms.append(tuple((state, float(value)) for state, value in losses.items()))
        network = build_coupled_cr_system(
            data,
            process_ids=process_ids,
            radiative_ids=radiative_ids,
            electron_temperature_eV=period.electron_temperature_eV,
            electron_density_m3=period.electron_density_m3,
            boundary=boundary,
            source_m3_s=sources or None,
            loss_s=losses or None,
        )
        networks.append(network)
        durations.append(float(period.duration_s) if mode == "transient" else 0.0)

    first = networks[0]
    state_ids = first.system.state_ids
    elements = first.element_by_state
    relative_residual: float | None
    conservation_error: float | None
    if mode == "steady":
        population = solve_coupled_cr_steady(first, totals_m3=totals_m3)
        populations = population[np.newaxis, :]
        times = np.asarray([0.0], dtype=np.float64)
        relative_residual = _steady_relative_residual(first, population)
        conservation_error = (
            _conservation_error(populations, elements, totals_m3)
            if boundary == "closed" and totals_m3 is not None else None
        )
    else:
        assert initial_population_m3 is not None
        segments = tuple(
            (network, duration)
            for network, duration in zip(networks, durations, strict=True)
        )
        populations = evolve_coupled_cr(initial_population_m3, segments)
        times = np.concatenate((
            np.asarray([0.0], dtype=np.float64),
            np.cumsum(np.asarray(durations, dtype=np.float64)),
        ))
        relative_residual = None
        conservation_error = (
            _conservation_error(populations, elements, _element_reference(populations, elements))
            if boundary == "closed" else None
        )
    final_population = np.asarray(populations[-1], dtype=np.float64)

    intrinsic = atomic_cr_spectrum(
        dataset.snapshot,
        transitions,
        wavelength_m,
        population_by_level_m3=dict(zip(state_ids, map(float, final_population), strict=True)),
        line_of_sight_m=line_of_sight_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        photon_energy_convention=convention,
        wavelength_medium=target_medium,
    )
    spectrum = spectrum_v2(
        _RadianceSource(
            intrinsic.wavelength_m,
            intrinsic.spectral_density_W_m2_sr_m,
            intrinsic.wavelength_medium,
            intrinsic.photon_energy_convention,
        ),
        grid=SpectralGridDeclaration(
            wavelength_medium=target_medium,
            photon_energy_convention=convention,
            spectral_density_unit=SpectralDensityUnit.PER_METRE,
        ),
    )
    tau = optical_depth
    if tau is None:
        if dataset.origin != "synthetic":
            raise ValueError("explicit optical depth is required for non-synthetic data")
        tau = synthetic_test_optical_depth(
            spectrum.wavelength_m,
            wavelength_medium=target_medium,
            scale=0.0,
            source_id="coupled-cr-synthetic-zero-tau",
            confirm_test_only=True,
        )
    if not isinstance(tau, OpticalDepth):
        raise TypeError("optical_depth must be an OpticalDepth with an explicit source")
    test_only_inputs = _test_only_inputs(dataset, tau)
    rng = None if seed is None else np.random.default_rng(seed)
    forward = forward_spectrum(spectrum, tau, instrument_model=instrument_model, rng=rng)
    model_payload = _instrument_model_payload(instrument_model)
    if not isfinite(line_of_sight_m) or line_of_sight_m <= 0.0:
        raise ValueError("line of sight must be positive and finite")
    return CoupledCRForwardResult(
        mode=mode,
        state_ids=state_ids,
        times_s=np.asarray(times, dtype=np.float64),
        populations_m3=np.asarray(populations, dtype=np.float64),
        final_population_m3=final_population,
        networks=tuple(networks),
        durations_s=tuple(durations),
        relative_residual=relative_residual,
        max_element_conservation_error=conservation_error,
        intrinsic=intrinsic,
        forward=forward,
        origin=dataset.origin,
        synthetic_test_only=dataset.origin == "synthetic",
        source_terms_by_period=tuple(source_terms),
        loss_terms_by_period=tuple(loss_terms),
        wavelength_medium=target_medium,
        photon_energy_convention=convention,
        spectral_density_unit=SpectralDensityUnit.PER_METRE.value,
        time_unit=_TIME_UNIT,
        instrument_model_id=instrument_model.model_id,
        instrument_model_sha256=_canonical_sha256(model_payload),
        seed=seed,
        rng_policy="deterministic_no_rng" if seed is None else (
            "numpy_default_rng_single_stream"
        ),
        optical_depth_source_kind=tau.source.kind.value,
        optical_depth_synthetic_test_only=bool(
            tau.source.synthetic_test_only
            or tau.source.kind is TauSourceKind.SYNTHETIC_TEST_ONLY
        ),
        synthetic_test_only_inputs=test_only_inputs,
        line_of_sight_m=float(line_of_sight_m),
        gaussian_sigma_m=_serialize_broadcast(gaussian_sigma_m),
        lorentz_hwhm_m=_serialize_broadcast(lorentz_hwhm_m),
        instrument_model_payload=model_payload,
    )


def _record_payload(record: Any) -> dict[str, Any]:
    return {
        "process_id": record.process_id,
        "channel": record.channel,
        "from_state": record.from_state,
        "to_state": record.to_state,
        "quantity": record.quantity,
        "unit": record.unit,
        "source_id": record.source_id,
        "applicability": (
            None if record.applicability is None else record.applicability.model_dump(mode="json")
        ),
        "uncertainty": (
            None if record.uncertainty is None else record.uncertainty.model_dump(mode="json")
        ),
    }


def write_coupled_cr_forward_artifact(
    result: CoupledCRForwardResult,
    output_directory: str | Path,
) -> WrittenCoupledCRForwardArtifact:
    """Write a new non-overwriting NPZ + checksummed manifest archive."""

    observation = result.forward.instrument_observation
    if observation is None:
        raise ValueError("coupled-CR artifact requires an instrument observation")
    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite existing coupled-CR artifact: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    arrays_path = directory / _ARRAYS_NAME
    manifest_path = directory / _MANIFEST_NAME
    first = result.networks[0]
    arrays: dict[str, Any] = {
        "populations_m3": np.asarray(result.populations_m3, dtype=np.float64),
        "final_population_m3": np.asarray(result.final_population_m3, dtype=np.float64),
        "times_s": np.asarray(result.times_s, dtype=np.float64),
        "wavelength_m": np.asarray(result.forward.wavelength_m, dtype=np.float64),
        "intrinsic_spectral_density_W_m2_sr_m": np.asarray(
            result.intrinsic.spectral_density_W_m2_sr_m, dtype=np.float64
        ),
        "integrated_line_radiance_W_m2_sr": np.asarray(
            result.intrinsic.integrated_line_radiance_W_m2_sr, dtype=np.float64
        ),
        "emergent_spectral_radiance_W_m2_sr_m": np.asarray(
            result.forward.emergent_spectral_radiance, dtype=np.float64
        ),
        "optical_depth": np.asarray(result.forward.optical_depth, dtype=np.float64),
        "pixel_centers_m": np.asarray(observation.pixel_centers_m, dtype=np.float64),
        "expected_linear_counts": np.asarray(observation.expected_linear_counts, dtype=np.float64),
        "counts": np.asarray(observation.counts, dtype=np.float64),
        "saturated_mask": np.asarray(observation.saturated_mask, dtype=np.bool_),
        "bad_pixel_mask": np.asarray(observation.bad_pixel_mask, dtype=np.bool_),
        "cosmic_ray_mask": np.asarray(observation.cosmic_ray_mask, dtype=np.bool_),
    }
    try:
        np.savez_compressed(arrays_path, **arrays)
        conservation = result.forward.conservation
        arrays_hash = file_sha256(arrays_path)
        payload: dict[str, Any] = {
            "schema_version": _SCHEMA_VERSION,
            "status": (
                "synthetic_software_test_only"
                if result.synthetic_test_only else "admitted_local_simulation_only"
            ),
            "origin": result.origin,
            "mode": result.mode,
            "synthetic_test_only": result.synthetic_test_only,
            "scientific_validation": result.scientific_validation,
            "production_model_release": "not_released",
            "wavelength_medium": result.wavelength_medium.value,
            "photon_energy_convention": result.photon_energy_convention.value,
            "spectral_density_unit": result.spectral_density_unit,
            "spectral_radiance_unit": _SPECTRAL_RADIANCE_UNIT,
            "wavelength_unit": "m",
            "time_unit": result.time_unit,
            "population_unit": _POPULATION_UNIT,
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
                "expected_observation_deterministic": True,
                "sampled_counts_stochastic": result.seed is not None,
                "replay_scope": (
                    "deterministic_no_random_draws_without_seed"
                    if result.seed is None
                    else "same_numpy_version_same_seed_single_stream"
                ),
            },
            "run_parameters": {
                "line_of_sight_m": result.line_of_sight_m,
                "gaussian_sigma_m": result.gaussian_sigma_m,
                "lorentz_hwhm_m": result.lorentz_hwhm_m,
                "boundary": first.boundary,
                "period_count": len(result.networks),
            },
            "state_ids": list(result.state_ids),
            "state_basis_sha256": first.state_basis_sha256,
            "admission_sha256": first.admission_sha256,
            "boundary": first.boundary,
            "selected_process_ids": [
                record.process_id for record in first.process_records if record.channel == "kinetic"
            ],
            "selected_radiative_ids": [
                record.process_id
                for record in first.process_records
                if record.channel == "radiative"
            ],
            "selected_transition_ids": list(result.intrinsic.transition_ids),
            "process_records": [_record_payload(record) for record in first.process_records],
            "electron_conditions": [
                {
                    "electron_temperature_eV": network.electron_temperature_eV,
                    "electron_density_m3": network.electron_density_m3,
                    "duration_s": duration,
                    "source_m3_s": dict(source_terms),
                    "loss_s": dict(loss_terms),
                }
                for network, duration, source_terms, loss_terms in zip(
                    result.networks, result.durations_s,
                    result.source_terms_by_period, result.loss_terms_by_period,
                    strict=True,
                )
            ],
            "relative_residual": result.relative_residual,
            "max_element_conservation_error": result.max_element_conservation_error,
            "forward_conservation": {
                "source_integral_W_m2_sr": float(conservation.source_integral_W_m2_sr),
                "emergent_integral_W_m2_sr": float(conservation.emergent_integral_W_m2_sr),
                "transfer_retained_fraction": conservation.transfer_retained_fraction,
                "expected_signal_counts_sum": conservation.expected_signal_counts_sum,
                "expected_total_counts_sum": conservation.expected_total_counts_sum,
                "count_balance_relative_error": conservation.count_balance_relative_error,
            },
            "saturated_pixel_count": int(np.count_nonzero(observation.saturated_mask)),
            "bad_pixel_count": int(np.count_nonzero(observation.bad_pixel_mask)),
            "array_sha256": {name: _array_sha256(value) for name, value in arrays.items()},
            "arrays_file_sha256": arrays_hash,
        }
        manifest_path.write_text(
            json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    except Exception:
        for item in (arrays_path, manifest_path):
            with contextlib.suppress(OSError):
                item.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            directory.rmdir()
        raise
    return WrittenCoupledCRForwardArtifact(
        output_directory=directory,
        arrays_path=arrays_path,
        manifest_path=manifest_path,
        arrays_file_sha256=arrays_hash,
        manifest_file_sha256=file_sha256(manifest_path),
    )


def _finite_array(values: Any, name: str, *, nonnegative: bool = False) -> FloatArray:
    array = np.asarray(values, dtype=np.float64)
    if not np.all(np.isfinite(array)):
        raise ValueError(f"artifact {name} must be finite")
    if nonnegative and np.any(array < 0.0):
        raise ValueError(f"artifact {name} must be nonnegative")
    return array


def _finite_scalar(value: Any, name: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"manifest {name} must be numeric")
    number = float(value)
    if not isfinite(number) or (positive and number <= 0.0) or (not positive and number < 0.0):
        raise ValueError(f"manifest {name} has invalid numeric value")
    return number


def validate_coupled_cr_forward_artifact(
    output_directory: str | Path,
) -> ValidatedCoupledCRForwardArtifact:
    """Verify archive checksums, schema/coordinate contract and array invariants.

    Legacy ``1.0.0`` archives remain readable without rewriting: their missing
    coordinate/instrument metadata is reported as legacy (``contract_verified=False``)
    and is never invented or back-filled.
    """

    directory = Path(output_directory).resolve()
    manifest_path = directory / _MANIFEST_NAME
    arrays_path = directory / _ARRAYS_NAME
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError(f"invalid coupled-CR manifest: {error}") from error
    if not isinstance(payload, dict):
        raise ValueError("coupled-CR manifest must be a JSON object")
    schema_version = payload.get("schema_version")
    if schema_version not in ({_SCHEMA_VERSION} | _LEGACY_SCHEMA_VERSIONS):
        raise ValueError("unsupported coupled-CR artifact schema version")
    legacy = schema_version in _LEGACY_SCHEMA_VERSIONS
    if payload.get("scientific_validation") != "not_validated":
        raise ValueError("coupled-CR artifact must not claim scientific validation")
    if payload.get("production_model_release") != "not_released":
        raise ValueError("coupled-CR artifact must not claim production release")
    origin = payload.get("origin")
    if origin not in ("synthetic", "external"):
        raise ValueError("coupled-CR artifact origin is invalid")
    synthetic = payload.get("synthetic_test_only")
    if not isinstance(synthetic, bool) or synthetic != (origin == "synthetic"):
        raise ValueError("coupled-CR artifact synthetic flag conflicts with origin")
    expected_status = (
        "synthetic_software_test_only" if synthetic else "admitted_local_simulation_only"
    )
    if payload.get("status") != expected_status:
        raise ValueError("coupled-CR artifact status conflicts with synthetic flag")
    arrays_hash = payload.get("arrays_file_sha256")
    try:
        actual_arrays_hash = file_sha256(arrays_path)
    except OSError as error:
        raise ValueError(f"coupled-CR arrays file is missing or unreadable: {error}") from error
    if not isinstance(arrays_hash, str) or actual_arrays_hash != arrays_hash:
        raise ValueError("coupled-CR arrays hash does not match manifest")
    state_ids = payload.get("state_ids")
    if (
        not isinstance(state_ids, list) or not state_ids
        or any(not isinstance(item, str) or not item for item in state_ids)
        or len(set(state_ids)) != len(state_ids)
    ):
        raise ValueError("coupled-CR manifest state_ids must be unique non-empty strings")
    mode = payload.get("mode")
    if mode not in ("steady", "transient"):
        raise ValueError("coupled-CR manifest mode is invalid")
    transition_ids = payload.get("selected_transition_ids")
    if (
        not isinstance(transition_ids, list) or not transition_ids
        or any(not isinstance(item, str) or not item for item in transition_ids)
        or len(set(transition_ids)) != len(transition_ids)
    ):
        raise ValueError("coupled-CR selected_transition_ids must be unique non-empty strings")
    try:
        with np.load(arrays_path, allow_pickle=False) as loaded:
            if set(loaded.files) != _ARRAY_NAMES:
                raise ValueError("coupled-CR arrays have missing or unrecognized fields")
            arrays = {name: np.array(loaded[name], copy=True) for name in loaded.files}
    except (OSError, ValueError) as error:
        if isinstance(error, ValueError) and "coupled-CR arrays" in str(error):
            raise
        raise ValueError(f"coupled-CR arrays file is invalid: {error}") from error
    populations = _finite_array(
        arrays["populations_m3"], "populations_m3", nonnegative=True,
    )
    final_population = _finite_array(
        arrays["final_population_m3"], "final_population_m3", nonnegative=True,
    )
    times = _finite_array(arrays["times_s"], "times_s", nonnegative=True)
    wavelength = _finite_array(arrays["wavelength_m"], "wavelength_m", nonnegative=True)
    intrinsic = _finite_array(
        arrays["intrinsic_spectral_density_W_m2_sr_m"],
        "intrinsic_spectral_density_W_m2_sr_m",
        nonnegative=True,
    )
    line_radiance = _finite_array(
        arrays["integrated_line_radiance_W_m2_sr"],
        "integrated_line_radiance_W_m2_sr",
        nonnegative=True,
    )
    emergent = _finite_array(
        arrays["emergent_spectral_radiance_W_m2_sr_m"],
        "emergent_spectral_radiance_W_m2_sr_m",
        nonnegative=True,
    )
    optical_depth = _finite_array(
        arrays["optical_depth"], "optical_depth", nonnegative=True,
    )
    pixels = _finite_array(arrays["pixel_centers_m"], "pixel_centers_m", nonnegative=True)
    expected_counts = _finite_array(
        arrays["expected_linear_counts"], "expected_linear_counts", nonnegative=True,
    )
    counts = _finite_array(arrays["counts"], "counts", nonnegative=True)
    masks = tuple(
        np.asarray(arrays[name]) for name in (
            "saturated_mask", "bad_pixel_mask", "cosmic_ray_mask",
        )
    )
    if (
        populations.ndim != 2 or populations.shape[1] != len(state_ids)
        or populations.shape[0] != times.shape[0]
        or final_population.shape != (len(state_ids),)
        or not np.allclose(final_population, populations[-1], rtol=0.0, atol=0.0)
    ):
        raise ValueError("coupled-CR population and time arrays have inconsistent shapes")
    if (
        wavelength.ndim != 1 or wavelength.size < 3
        or np.any(np.diff(wavelength) <= 0.0)
        or intrinsic.shape != wavelength.shape
        or emergent.shape != wavelength.shape
        or optical_depth.shape != wavelength.shape
    ):
        raise ValueError("coupled-CR spectral arrays have inconsistent shapes")
    if line_radiance.shape != (len(transition_ids),):
        raise ValueError("coupled-CR line radiance shape does not match transitions")
    if (
        pixels.ndim != 1 or pixels.size < 2 or np.any(np.diff(pixels) <= 0.0)
        or expected_counts.shape != pixels.shape or counts.shape != pixels.shape
        or any(mask.shape != pixels.shape or mask.dtype != np.bool_ for mask in masks)
    ):
        raise ValueError("coupled-CR instrument arrays have inconsistent shapes")
    if legacy:
        return ValidatedCoupledCRForwardArtifact(
            path=directory,
            manifest_file_sha256=file_sha256(manifest_path),
            arrays_file_sha256=arrays_hash,
            state_ids=tuple(state_ids),
            mode=cast(Literal["steady", "transient"], mode),
            synthetic_test_only=synthetic,
            population_rows=int(populations.shape[0]),
            schema_version=str(schema_version),
            legacy_archive=True,
            contract_verified=False,
            coordinates_verified=False,
            instrument_identity_verified=False,
        )

    if payload.get("wavelength_medium") not in {item.value for item in WavelengthMedium}:
        raise ValueError("manifest wavelength_medium contract is missing or invalid")
    if payload.get("photon_energy_convention") not in {
        item.value for item in PhotonEnergyConvention
    }:
        raise ValueError("manifest photon_energy_convention contract is missing or invalid")
    expected_units = {
        "spectral_density_unit": SpectralDensityUnit.PER_METRE.value,
        "spectral_radiance_unit": _SPECTRAL_RADIANCE_UNIT,
        "wavelength_unit": "m",
        "time_unit": _TIME_UNIT,
        "population_unit": _POPULATION_UNIT,
    }
    if any(payload.get(key) != value for key, value in expected_units.items()):
        raise ValueError("manifest scientific coordinate/unit contract is missing or invalid")
    identity = payload.get("identity")
    if not isinstance(identity, dict):
        raise ValueError("manifest identity contract is missing")
    inputs = identity.get("synthetic_test_only_inputs")
    if (
        not isinstance(inputs, list)
        or any(not isinstance(item, str) or not item for item in inputs)
        or len(set(inputs)) != len(inputs)
        or not set(inputs) <= {"synthetic_kinetics", "synthetic_optical_depth"}
    ):
        raise ValueError("manifest synthetic_test_only_inputs is invalid")
    tau_kind = identity.get("optical_depth_source_kind")
    tau_synthetic = identity.get("optical_depth_synthetic_test_only")
    if not isinstance(tau_kind, str) or not tau_kind or not isinstance(tau_synthetic, bool):
        raise ValueError("manifest optical-depth identity is missing or invalid")
    if (tau_synthetic != ("synthetic_optical_depth" in inputs)):
        raise ValueError("manifest optical-depth test flag conflicts with test-only inputs")
    if origin == "synthetic":
        if not synthetic or "synthetic_kinetics" not in inputs:
            raise ValueError("synthetic archive must declare synthetic kinetics identity")
    elif synthetic or inputs or tau_synthetic:
        raise ValueError("external archive must not declare test-only inputs")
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
        or model_payload.get("pixel_count") != int(pixels.size)
        or model_payload.get("wavelength_medium") != payload.get("wavelength_medium")
    ):
        raise ValueError("manifest instrument model identity is missing or invalid")
    randomness = payload.get("randomness")
    if not isinstance(randomness, dict):
        raise ValueError("manifest randomness contract is missing")
    seed = randomness.get("seed")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or seed < 0):
        raise ValueError("manifest random seed is invalid")
    policy = randomness.get("rng_policy")
    expected_policy = "deterministic_no_rng" if seed is None else (
        "numpy_default_rng_single_stream"
    )
    if (
        policy != expected_policy
        or randomness.get("expected_observation_deterministic") is not True
        or randomness.get("sampled_counts_stochastic") is not (seed is not None)
        or not isinstance(randomness.get("replay_scope"), str)
        or not randomness.get("replay_scope")
    ):
        raise ValueError("manifest randomness/replay contract is inconsistent")
    run_parameters = payload.get("run_parameters")
    if not isinstance(run_parameters, dict):
        raise ValueError("manifest run_parameters is missing")
    _finite_scalar(run_parameters.get("line_of_sight_m"), "line_of_sight_m", positive=True)
    for key in ("gaussian_sigma_m", "lorentz_hwhm_m"):
        value = run_parameters.get(key)
        if isinstance(value, list):
            for item in value:
                _finite_scalar(item, key)
        else:
            _finite_scalar(value, key)
    array_hashes = payload.get("array_sha256")
    if not isinstance(array_hashes, dict) or set(array_hashes) != _ARRAY_NAMES:
        raise ValueError("manifest array_sha256 contract is incomplete")
    for name, array in arrays.items():
        if array_hashes.get(name) != _array_sha256(array):
            raise ValueError(f"manifest array digest mismatch: {name}")
    return ValidatedCoupledCRForwardArtifact(
        path=directory,
        manifest_file_sha256=file_sha256(manifest_path),
        arrays_file_sha256=arrays_hash,
        state_ids=tuple(state_ids),
        mode=cast(Literal["steady", "transient"], mode),
        synthetic_test_only=synthetic,
        population_rows=int(populations.shape[0]),
        schema_version=str(schema_version),
        legacy_archive=False,
        contract_verified=True,
        coordinates_verified=True,
        instrument_identity_verified=True,
    )


def replay_coupled_cr_forward_artifact(
    data: AtomicKineticDataset | AdmittedKinetics,
    output_directory: str | Path,
    *,
    process_ids: tuple[str, ...],
    radiative_ids: tuple[str, ...],
    periods: tuple[CoupledCRPeriod, ...],
    mode: Literal["steady", "transient"] = "steady",
    initial_population_m3: ArrayLike | None = None,
    totals_m3: Mapping[str, float] | None = None,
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
    relative_tolerance: float = 1e-10,
) -> CoupledCRReplayAudit:
    """Recompute from original inputs and compare with archived arrays.

    File integrity, data-contract validation and numerical recomputation are reported
    separately; matching hashes alone is never treated as scientific correctness.
    """

    if not isfinite(relative_tolerance) or relative_tolerance <= 0.0:
        raise ValueError("relative_tolerance must be positive and finite")
    validated = validate_coupled_cr_forward_artifact(output_directory)
    manifest_path = Path(output_directory).resolve() / _MANIFEST_NAME
    arrays_path = Path(output_directory).resolve() / _ARRAYS_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not validated.legacy_archive:
        if manifest.get("instrument_model_sha256") != _canonical_sha256(
            _instrument_model_payload(instrument_model)
        ):
            raise ValueError("replay instrument model differs from archived model identity")
        target_medium = WavelengthMedium(wavelength_medium)
        convention = PhotonEnergyConvention(photon_energy_convention)
        if manifest.get("wavelength_medium") != target_medium.value:
            raise ValueError("replay wavelength_medium differs from archive contract")
        if manifest.get("photon_energy_convention") != convention.value:
            raise ValueError("replay photon_energy_convention differs from archive contract")
        if manifest.get("randomness", {}).get("seed") != seed:
            raise ValueError("replay seed differs from archived randomness contract")
    replayed = run_coupled_cr_forward(
        data,
        process_ids=process_ids,
        radiative_ids=radiative_ids,
        periods=periods,
        mode=mode,
        initial_population_m3=initial_population_m3,
        totals_m3=totals_m3,
        boundary=boundary,
        wavelength_m=wavelength_m,
        wavelength_medium=wavelength_medium,
        line_of_sight_m=line_of_sight_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        instrument_model=instrument_model,
        optical_depth=optical_depth,
        photon_energy_convention=photon_energy_convention,
        seed=seed,
    )
    first = replayed.networks[0]
    if manifest.get("state_basis_sha256") != first.state_basis_sha256:
        raise ValueError("replay input dataset differs from archived state basis")
    if manifest.get("admission_sha256") != first.admission_sha256:
        raise ValueError("replay input dataset differs from archived admission identity")
    expected_arrays: dict[str, Any] = {
        "populations_m3": replayed.populations_m3,
        "final_population_m3": replayed.final_population_m3,
        "times_s": replayed.times_s,
        "wavelength_m": replayed.forward.wavelength_m,
        "intrinsic_spectral_density_W_m2_sr_m": replayed.intrinsic.spectral_density_W_m2_sr_m,
        "integrated_line_radiance_W_m2_sr": replayed.intrinsic.integrated_line_radiance_W_m2_sr,
        "emergent_spectral_radiance_W_m2_sr_m": replayed.forward.emergent_spectral_radiance,
        "optical_depth": replayed.forward.optical_depth,
    }
    if replayed.forward.instrument_observation is None:
        raise ValueError("coupled-CR replay requires an instrument observation")
    observation = replayed.forward.instrument_observation
    expected_arrays.update({
        "pixel_centers_m": observation.pixel_centers_m,
        "expected_linear_counts": observation.expected_linear_counts,
        "counts": observation.counts,
        "saturated_mask": observation.saturated_mask,
        "bad_pixel_mask": observation.bad_pixel_mask,
        "cosmic_ray_mask": observation.cosmic_ray_mask,
    })
    errors: dict[str, float] = {}
    with np.load(arrays_path, allow_pickle=False) as archived:
        for name, expected in expected_arrays.items():
            stored = np.asarray(archived[name])
            exp_array = np.asarray(expected)
            if stored.dtype == np.bool_ or exp_array.dtype == np.bool_:
                if not np.array_equal(stored, exp_array):
                    raise ValueError(f"numerical replay mismatch in boolean mask: {name}")
                errors[name] = 0.0
                continue
            exp_float = exp_array.astype(np.float64)
            stored_float = stored.astype(np.float64)
            if stored_float.shape != exp_float.shape:
                raise ValueError(f"numerical replay shape mismatch: {name}")
            if not np.allclose(
                stored_float, exp_float, rtol=relative_tolerance, atol=0.0,
            ):
                raise ValueError(f"numerical replay mismatch: {name}")
            errors[name] = (
                float(np.max(np.abs(stored_float - exp_float))) if stored_float.size else 0.0
            )
    return CoupledCRReplayAudit(
        path=Path(output_directory).resolve(),
        file_integrity_verified=True,
        contract_verified=validated.contract_verified,
        numerical_replay_verified=True,
        legacy_archive=validated.legacy_archive,
        max_population_abs_error=errors["populations_m3"],
        max_spectrum_abs_error=max(
            errors["intrinsic_spectral_density_W_m2_sr_m"],
            errors["emergent_spectral_radiance_W_m2_sr_m"],
        ),
        max_count_abs_error=max(errors["expected_linear_counts"], errors["counts"]),
        seed_replayed=seed,
    )
