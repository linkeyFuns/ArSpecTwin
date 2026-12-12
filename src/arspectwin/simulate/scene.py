"""Compose steady argon source and transfer models with array observation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Literal, TypeVar, overload

import numpy as np
from numpy.typing import ArrayLike, NDArray
from pydantic import Field, field_validator

from arspectwin.atomic.io import normalize_sha256
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.general import GeneralSpectrometerObservation
from arspectwin.schemas import AtomicSnapshot, StrictModel, WavelengthMedium
from arspectwin.simulate.ar_ii_population import (
    ArIIEmissionPrediction,
    BoundArIIExternalPopulation,
    predict_ar_ii_emission,
)
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardInput,
    BroadbandForwardResult,
    calculate_native_vacuum_broadband_forward,
)
from arspectwin.simulate.forward import execute_forward, population_states
from arspectwin.simulate.line_catalog import SpeciesLineLedger, select_vacuum_catalog
from arspectwin.simulate.m2_forward import M2ForwardInput, M2ForwardResult
from arspectwin.simulate.population import PopulationState
from arspectwin.simulate.vacuum_line_forward import (
    VacuumLineForwardResult,
    predict_vacuum_line_spectrum,
)
from arspectwin.spectra.contract_v2 import SpectralGridDeclaration, SpectrumV2, spectrum_v2
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.photon_energy import PhotonEnergyConvention


class SceneSource(StrictModel):
    """A source identity registered by the caller that bound the input bytes."""

    role: str = Field(min_length=1)
    sha256: str

    @field_validator("sha256")
    @classmethod
    def _digest(cls, value: str) -> str:
        return normalize_sha256(value)


class SceneSpec(StrictModel):
    """Source and run identity plus explicit choices for the reference scene."""

    run_id: str = Field(pattern=r"^[0-9a-f]{12}$")
    sources: tuple[SceneSource, ...] = Field(min_length=1)
    wavelength_medium: Literal[WavelengthMedium.AIR, WavelengthMedium.VACUUM]
    transfer: Literal["optically_thin", "uniform_slab"]
    observation: Literal["array_expected_counts"]
    evidence: Literal["simulation_assumption_only"]


@dataclass(frozen=True, kw_only=True)
class ArIISceneInput:
    """Prescribed Ar II populations on an explicit source grid, in metres."""

    atomic: AtomicSnapshot
    state: BoundArIIExternalPopulation
    instrument: GeneralSpectrometerConfig
    wavelength_m: ArrayLike
    gaussian_sigma_m: float


@dataclass(frozen=True, kw_only=True)
class VacuumCatalogSceneInput:
    """Native vacuum catalogues and explicit thermal and instrument conditions."""

    ledgers: tuple[SpeciesLineLedger, ...]
    instrument: GeneralSpectrometerConfig
    gas_temperature_K: float
    allow_air_rows: bool


@dataclass(frozen=True)
class VacuumCatalogPrediction:
    spectrum: VacuumLineForwardResult
    by_species: dict[str, object]


@dataclass
class _RadianceSource:
    """Adapt read-only model results to the frozen SpectrumV2 factory interface."""

    wavelength_m: NDArray[np.float64]
    spectral_density_W_m2_sr_m: NDArray[np.float64]
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


@dataclass(frozen=True)
class SceneCapabilities:
    population_model: Literal["maxwellian_cr", "prescribed_partial", "truncated_boltzmann"]
    population_scope: Literal["reduced_network", "prescribed_partial", "selected_upper_levels"]
    supports_absorption: bool = False
    supports_non_maxwellian_eedf: Literal[False] = False
    supports_transient: Literal[False] = False
    supports_mixed_species: bool = False
    has_approved_calibration: Literal[False] = False
    supports_calibrated_absolute_counts: Literal[False] = False


_Result = TypeVar(
    "_Result", M2ForwardResult, ArIIEmissionPrediction, VacuumCatalogPrediction,
    BroadbandForwardResult,
)
_AtomicResult = TypeVar("_AtomicResult", M2ForwardResult, ArIIEmissionPrediction)


@dataclass(frozen=True)
class SceneResult(Generic[_Result]):
    spec: SceneSpec
    capabilities: SceneCapabilities
    population: tuple[PopulationState, ...]
    intrinsic: SpectrumV2
    emergent: SpectrumV2
    observation: GeneralSpectrometerObservation
    native: _Result


@overload
def execute_scene(spec: SceneSpec, inputs: M2ForwardInput) -> SceneResult[M2ForwardResult]: ...


@overload
def execute_scene(
    spec: SceneSpec, inputs: ArIISceneInput,
) -> SceneResult[ArIIEmissionPrediction]: ...


@overload
def execute_scene(
    spec: SceneSpec, inputs: VacuumCatalogSceneInput,
) -> SceneResult[VacuumCatalogPrediction]: ...


@overload
def execute_scene(
    spec: SceneSpec, inputs: BroadbandForwardInput,
) -> SceneResult[BroadbandForwardResult]: ...


def execute_scene(
    spec: SceneSpec,
    inputs: M2ForwardInput | ArIISceneInput | VacuumCatalogSceneInput | BroadbandForwardInput,
) -> (
    SceneResult[M2ForwardResult]
    | SceneResult[ArIIEmissionPrediction]
    | SceneResult[VacuumCatalogPrediction]
    | SceneResult[BroadbandForwardResult]
):
    """Run a supplied model with its native assumptions and retain its native result.

    Native inputs own plasma conditions, line broadening, optical path and instrument
    configuration. Unsupported scene preferences fail during spec validation.
    """
    if not isinstance(inputs, (
        M2ForwardInput, ArIISceneInput, VacuumCatalogSceneInput, BroadbandForwardInput,
    )):
        raise TypeError("unsupported scene model")
    if inputs.instrument.wavelength_medium is not spec.wavelength_medium:
        raise ValueError("scene wavelength medium differs from the instrument")
    if isinstance(inputs, BroadbandForwardInput):
        atomic = [inputs.neutral_snapshot]
        if inputs.parameters.include_ar_ii and inputs.ion_snapshot is not None:
            atomic.append(inputs.ion_snapshot)
        _require_scene_sources(spec, {
            source.source_hash for snapshot in atomic for source in snapshot.sources
        })
        return _vacuum_plasma_scene(spec, inputs)
    if spec.transfer != "optically_thin":
        raise ValueError("this population model supports only optically thin transfer")
    if not inputs.instrument.simulation_assumption_only:
        raise ValueError("this scene requires a simulation-only instrument configuration")
    if isinstance(inputs, VacuumCatalogSceneInput):
        return _catalog_scene(spec, inputs)
    if isinstance(inputs, M2ForwardInput):
        _require_scene_sources(spec, {
            source.source_hash
            for snapshot in (inputs.atomic, inputs.resonance) for source in snapshot.sources
        })
        m2 = execute_forward(inputs)
        return _scene_result(
            spec, SceneCapabilities("maxwellian_cr", "reduced_network"), population_states(m2), m2,
        )
    _require_scene_sources(spec, {inputs.state.file_sha256})
    ar_ii = predict_ar_ii_emission(
        inputs.atomic, inputs.state, inputs.instrument.to_model(), inputs.wavelength_m,
        gaussian_sigma_m=inputs.gaussian_sigma_m,
    )
    return _scene_result(
        spec, SceneCapabilities("prescribed_partial", "prescribed_partial"),
        (inputs.state.population,), ar_ii,
    )


def _scene_result(
    spec: SceneSpec, capabilities: SceneCapabilities,
    population: tuple[PopulationState, ...], native: _AtomicResult,
) -> SceneResult[_AtomicResult]:
    source = native.intrinsic
    intrinsic = spectrum_v2(
        _RadianceSource(
            source.wavelength_m, source.spectral_density_W_m2_sr_m,
            source.wavelength_medium, source.photon_energy_convention,
        ),
        grid=SpectralGridDeclaration(
            source.wavelength_medium,
            source.photon_energy_convention,
            SpectralDensityUnit.PER_METRE,
        ),
    )
    return SceneResult(
        spec, capabilities, population, intrinsic, intrinsic, native.detector, native,
    )


def _catalog_scene(
    spec: SceneSpec, inputs: VacuumCatalogSceneInput,
) -> SceneResult[VacuumCatalogPrediction]:
    if spec.wavelength_medium is not WavelengthMedium.VACUUM:
        raise ValueError("a vacuum-medium spectrometer is required for vacuum line synthesis")
    _require_scene_sources(spec, {ledger.manifest_sha256 for ledger in inputs.ledgers})
    instrument = inputs.instrument
    selection = select_vacuum_catalog(
        inputs.ledgers, wavelength_min_nm=instrument.wavelength_min_nm,
        wavelength_max_nm=instrument.wavelength_max_nm, native_only=inputs.allow_air_rows,
    )
    result = predict_vacuum_line_spectrum(
        selection.centres_m, selection.radiance_W_m2_sr, gas_temperature_K=inputs.gas_temperature_K,
        instrument=instrument.to_model(), enforce_work_budget=True,
    )
    intrinsic = _vacuum_density(result.wavelength_m, result.spectral_density_W_m2_sr_m)
    populations = tuple(
        ledger.vacuum_population for ledger in inputs.ledgers
        if ledger.vacuum_population is not None
    )
    return SceneResult(
        spec, SceneCapabilities(
            "truncated_boltzmann", "selected_upper_levels", supports_mixed_species=True,
        ),
        populations, intrinsic, intrinsic, result.detector,
        VacuumCatalogPrediction(result, selection.by_species),
    )


def _require_scene_sources(spec: SceneSpec, expected: set[str]) -> None:
    if not expected.issubset(source.sha256 for source in spec.sources):
        raise ValueError("scene sources do not cover the bound model inputs")


def _vacuum_density(wavelength_m: NDArray[np.float64], density: NDArray[np.float64]) -> SpectrumV2:
    source = _RadianceSource(
        wavelength_m,
        density,
        WavelengthMedium.VACUUM,
        PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
    )
    return spectrum_v2(source, grid=SpectralGridDeclaration(
        source.wavelength_medium, source.photon_energy_convention, SpectralDensityUnit.PER_METRE,
    ))


def _vacuum_plasma_scene(
    spec: SceneSpec, inputs: BroadbandForwardInput,
) -> SceneResult[BroadbandForwardResult]:
    thin = inputs.parameters.self_absorption_mode == "none"
    if thin != (spec.transfer == "optically_thin"):
        raise ValueError("scene transfer does not match the vacuum plasma parameters")
    if inputs.parameters.include_detector_noise:
        raise ValueError("vacuum plasma scene supports deterministic array acquisition only")
    computed = calculate_native_vacuum_broadband_forward(inputs)
    intrinsic = _vacuum_density(
        computed.source_wavelength_m, computed.radiance.thin_density_W_m2_sr_m,
    )
    emergent = intrinsic if thin else _vacuum_density(
        computed.source_wavelength_m, computed.radiance.emergent_density_W_m2_sr_m,
    )
    return SceneResult(
        spec, SceneCapabilities(
            "truncated_boltzmann", "selected_upper_levels",
            supports_absorption=True, supports_mixed_species=True,
        ),
        computed.populations, intrinsic, emergent, computed.detector, computed,
    )
