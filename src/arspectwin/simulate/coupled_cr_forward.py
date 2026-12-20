"""Synthetic-capable coupled-CR forward pipeline and artifact archiving.

The pipeline composes the existing canonical contracts and forward services:
canonical kinetic dataset -> ``build_coupled_cr_system`` / ``RateSystem`` ->
steady or transient populations -> ``atomic_cr_spectrum`` -> ``forward_spectrum``
-> instrument observation -> checksummed local artifact. It adds no workbench
endpoint and never labels synthetic fixtures as real argon data or validation.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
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
from arspectwin.spectra.tau import OpticalDepth, synthetic_test_optical_depth

FloatArray = NDArray[np.float64]

_SCHEMA_VERSION = "1.0.0"
_ARRAYS_NAME = "coupled-cr-forward.npz"
_MANIFEST_NAME = "coupled-cr-forward.manifest.json"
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
) -> CoupledCRForwardResult:
    """Run the canonical coupled-CR population, spectrum and instrument chain."""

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
    forward = forward_spectrum(spectrum, tau, instrument_model=instrument_model)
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
    np.savez_compressed(
        arrays_path,
        populations_m3=np.asarray(result.populations_m3, dtype=np.float64),
        final_population_m3=np.asarray(result.final_population_m3, dtype=np.float64),
        times_s=np.asarray(result.times_s, dtype=np.float64),
        wavelength_m=np.asarray(result.forward.wavelength_m, dtype=np.float64),
        intrinsic_spectral_density_W_m2_sr_m=np.asarray(
            result.intrinsic.spectral_density_W_m2_sr_m, dtype=np.float64
        ),
        integrated_line_radiance_W_m2_sr=np.asarray(
            result.intrinsic.integrated_line_radiance_W_m2_sr, dtype=np.float64
        ),
        emergent_spectral_radiance_W_m2_sr_m=np.asarray(
            result.forward.emergent_spectral_radiance, dtype=np.float64
        ),
        optical_depth=np.asarray(result.forward.optical_depth, dtype=np.float64),
        pixel_centers_m=np.asarray(observation.pixel_centers_m, dtype=np.float64),
        expected_linear_counts=np.asarray(observation.expected_linear_counts, dtype=np.float64),
        counts=np.asarray(observation.counts, dtype=np.float64),
        saturated_mask=np.asarray(observation.saturated_mask, dtype=np.bool_),
        bad_pixel_mask=np.asarray(observation.bad_pixel_mask, dtype=np.bool_),
        cosmic_ray_mask=np.asarray(observation.cosmic_ray_mask, dtype=np.bool_),
    )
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
        "state_ids": list(result.state_ids),
        "state_basis_sha256": first.state_basis_sha256,
        "admission_sha256": first.admission_sha256,
        "boundary": first.boundary,
        "selected_process_ids": [
            record.process_id for record in first.process_records if record.channel == "kinetic"
        ],
        "selected_radiative_ids": [
            record.process_id for record in first.process_records if record.channel == "radiative"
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
        "arrays_file_sha256": arrays_hash,
    }
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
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


def validate_coupled_cr_forward_artifact(
    output_directory: str | Path,
) -> ValidatedCoupledCRForwardArtifact:
    """Verify archive checksums, schema status and numerical array invariants."""

    directory = Path(output_directory).resolve()
    manifest_path = directory / _MANIFEST_NAME
    arrays_path = directory / _ARRAYS_NAME
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError(f"invalid coupled-CR manifest: {error}") from error
    if not isinstance(payload, dict):
        raise ValueError("coupled-CR manifest must be a JSON object")
    if payload.get("schema_version") != _SCHEMA_VERSION:
        raise ValueError("unsupported coupled-CR artifact schema version")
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
    if not isinstance(arrays_hash, str) or file_sha256(arrays_path) != arrays_hash:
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
    with np.load(arrays_path, allow_pickle=False) as arrays:
        if set(arrays.files) != _ARRAY_NAMES:
            raise ValueError("coupled-CR arrays have missing or unrecognized fields")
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
        if line_radiance.shape != (len(payload.get("selected_transition_ids", [])),):
            raise ValueError("coupled-CR line radiance shape does not match transitions")
        if (
            pixels.ndim != 1 or pixels.size < 2 or np.any(np.diff(pixels) <= 0.0)
            or expected_counts.shape != pixels.shape or counts.shape != pixels.shape
            or any(mask.shape != pixels.shape or mask.dtype != np.bool_ for mask in masks)
        ):
            raise ValueError("coupled-CR instrument arrays have inconsistent shapes")
    return ValidatedCoupledCRForwardArtifact(
        path=directory,
        manifest_file_sha256=file_sha256(manifest_path),
        arrays_file_sha256=arrays_hash,
        state_ids=tuple(state_ids),
        mode=cast(Literal["steady", "transient"], mode),
        synthetic_test_only=synthetic,
        population_rows=int(populations.shape[0]),
    )
