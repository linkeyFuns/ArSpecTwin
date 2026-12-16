"""Compose steady argon source and transfer models with native observations."""

from __future__ import annotations

import hashlib
import json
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
    BroadbandSourceResult,
    VacuumPlasmaSourceInput,
    calculate_native_vacuum_broadband_forward,
    calculate_vacuum_plasma_source,
)
from arspectwin.simulate.forward import execute_forward, population_states
from arspectwin.simulate.line_catalog import SpeciesLineLedger, select_vacuum_catalog
from arspectwin.simulate.m2_forward import (
    M2EEDFSourceInput,
    M2EEDFSourceResult,
    M2ForwardInput,
    M2ForwardResult,
    M2SourceInput,
    M2SourceResult,
    calculate_m2_eedf_source,
    calculate_m2_source,
)
from arspectwin.simulate.population import PopulationState
from arspectwin.simulate.scene_observation import (
    ArraySceneAcquisition,
    SceneAcquisition,
    SceneObservation,
    observe_exit_spectrum,
)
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


class SourceSynthesisSpec(StrictModel):
    """Instrument-free source and run identity for L1-L3 physical synthesis (V0.8-R3, A02)."""

    run_id: str = Field(pattern=r"^[0-9a-f]{12}$")
    sources: tuple[SceneSource, ...] = Field(min_length=1)
    wavelength_medium: Literal[WavelengthMedium.AIR, WavelengthMedium.VACUUM]
    transfer: Literal["optically_thin", "uniform_slab"]
    evidence: Literal["simulation_assumption_only"]


class SceneSpec(SourceSynthesisSpec):
    """Observed scene specification pairing a physical source with an explicit acquisition mode."""

    observation: Literal["array_expected_counts", "sr430_scan_expected_counts"]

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
    population_model: Literal[
        "maxwellian_cr",
        "eedf_cr",
        "prescribed_partial",
        "truncated_boltzmann",
        "molecular_rotational_boltzmann",
        "prescribed_ar_n2_superposition",
        "transient_maxwellian_cr",
    ]
    population_scope: Literal[
        "reduced_network", "prescribed_partial", "selected_upper_levels", "rotational_manifold"
    ]
    supports_absorption: bool = False
    supports_non_maxwellian_eedf: bool = False
    supports_transient: bool = False
    supports_molecular: bool = False
    supports_mixed_species: bool = False
    has_approved_calibration: Literal[False] = False
    supports_calibrated_absolute_counts: Literal[False] = False
    review_status: Literal["simulation_assumption_only", "unreviewed"] = (
        "simulation_assumption_only"
    )


_Result = TypeVar(
    "_Result", M2ForwardResult, ArIIEmissionPrediction, VacuumCatalogPrediction,
    BroadbandForwardResult,
)
_AtomicResult = TypeVar("_AtomicResult", M2ForwardResult, ArIIEmissionPrediction)
_SourceResult = TypeVar(
    "_SourceResult", BroadbandSourceResult, M2SourceResult, M2EEDFSourceResult,
)
DecoupledSourceInput = VacuumPlasmaSourceInput | M2SourceInput | M2EEDFSourceInput
DecoupledSourceResult = BroadbandSourceResult | M2SourceResult | M2EEDFSourceResult


@dataclass(frozen=True)
class SceneResult(Generic[_Result]):
    spec: SceneSpec
    capabilities: SceneCapabilities
    population: tuple[PopulationState, ...]
    intrinsic: SpectrumV2
    emergent: SpectrumV2
    observation: GeneralSpectrometerObservation
    native: _Result


@dataclass(frozen=True)
class SceneSpectrum(Generic[_SourceResult]):
    """Instrument-independent physical result and the identity of its inputs."""

    synthesis_spec: SourceSynthesisSpec
    capabilities: SceneCapabilities
    model_input_json: str
    intrinsic: SpectrumV2
    emergent: SpectrumV2
    emergent_sha256: str
    native: _SourceResult

    @property
    def population_states(self) -> tuple[PopulationState, ...]:
        """Validated population view(s) produced by the physical source model."""
        if isinstance(self.native, BroadbandSourceResult):
            return self.native.populations
        return (self.native.population,)


@dataclass(frozen=True)
class ObservedSceneResult(Generic[_SourceResult]):
    spec: SceneSpec
    spectrum: SceneSpectrum[_SourceResult]
    observation: SceneObservation


def vacuum_plasma_sources(inputs: VacuumPlasmaSourceInput) -> tuple[SceneSource, ...]:
    """Identify atomic source roles by species and source ID."""
    sources = [("Ar I", inputs.neutral_snapshot)]
    if inputs.parameters.include_ar_ii and inputs.ion_snapshot is not None:
        sources.append(("Ar II", inputs.ion_snapshot))
    return tuple(
        SceneSource(role=f"atomic:{species}:{source.source_id}", sha256=source.source_hash)
        for species, snapshot in sources for source in snapshot.sources
    )


def m2_scene_sources(
    inputs: M2SourceInput | M2EEDFSourceInput,
    *,
    extra_sources: tuple[SceneSource, ...] = (),
) -> tuple[SceneSource, ...]:
    """Identify atomic, resonance, and optional cross-section source roles for M2/EEDF scenes."""
    items: list[SceneSource] = [
        SceneSource(role=f"atomic:Ar I:{source.source_id}", sha256=source.source_hash)
        for source in inputs.atomic.sources
    ]
    items.extend(
        SceneSource(role=f"resonance:Ar I:{source.source_id}", sha256=source.source_hash)
        for source in inputs.resonance.sources
    )
    if isinstance(inputs, M2EEDFSourceInput) and inputs.source_sha256_by_family:
        for family, digest in sorted(inputs.source_sha256_by_family.items()):
            items.append(SceneSource(role=f"cross_section:{family}", sha256=digest))
    items.extend(extra_sources)
    return tuple(items)


def _spectrum_v2_from_cr(
    wavelength_m: NDArray[np.float64],
    density: NDArray[np.float64],
    medium: WavelengthMedium,
    convention: PhotonEnergyConvention,
) -> SpectrumV2:
    source = _RadianceSource(wavelength_m, density, medium, convention)
    return spectrum_v2(
        source,
        grid=SpectralGridDeclaration(medium, convention, SpectralDensityUnit.PER_METRE),
    )


def _bind_emergent_digest(model_input_json: str, emergent: SpectrumV2) -> str:
    digest = hashlib.sha256(model_input_json.encode())
    digest.update(np.asarray(emergent.wavelength_m, dtype="<f8").tobytes())
    digest.update(np.asarray(emergent.spectral_density, dtype="<f8").tobytes())
    return f"sha256:{digest.hexdigest()}"


def _validate_m2_scene_sources(
    spec: SourceSynthesisSpec,
    inputs: M2SourceInput | M2EEDFSourceInput,
) -> dict[str, str]:
    bound = {source.role: source.sha256 for source in spec.sources}
    if len(bound) != len(spec.sources):
        raise ValueError("M2 CR scene source roles must be unique")
    required = {source.role: source.sha256 for source in m2_scene_sources(inputs)}
    core_prefixes = ("atomic:", "resonance:")
    bound_core = {role: sha for role, sha in bound.items() if role.startswith(core_prefixes)}
    required_core = {role: sha for role, sha in required.items() if role.startswith(core_prefixes)}
    if bound_core != required_core:
        raise ValueError("scene atomic or resonance source roles/hashes differ from M2 snapshots")
    for role, sha in required.items():
        if bound.get(role) != sha:
            raise ValueError(f"scene source binding mismatch for required role {role!r}")
    return bound


def _snapshot_digest(snapshot: AtomicSnapshot) -> str:
    return f"sha256:{hashlib.sha256(snapshot.model_dump_json().encode()).hexdigest()}"


def _m2_channels_digest(inputs: M2SourceInput | M2EEDFSourceInput) -> str:
    payload = {
        "ground": [
            (g.process_id, g.atomic_level_id, g.threshold_eV, g.energy_eV, g.cross_section_m2)
            for g in inputs.ground_mapped
        ],
        "stepwise": [
            (
                s.process.process_id,
                s.lower_level_id,
                s.upper_level_id,
                s.process.threshold_eV,
                s.process.energy_eV,
                s.process.cross_section_m2,
            )
            for s in inputs.stepwise_mapped
        ],
        "mixing": [
            (
                m.process.process_id,
                m.lower_level_id,
                m.upper_level_id,
                m.process.threshold_eV,
                m.process.energy_eV,
                m.process.cross_section_m2,
            )
            for m in inputs.mixing_mapped
        ],
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return f"sha256:{hashlib.sha256(raw.encode()).hexdigest()}"


def _synthesize_m2_scene(
    spec: SourceSynthesisSpec,
    inputs: M2SourceInput | M2EEDFSourceInput,
) -> SceneSpectrum[M2SourceResult] | SceneSpectrum[M2EEDFSourceResult]:
    if spec.transfer != "optically_thin":
        raise ValueError(
            "M2 CR source scenes support only optically_thin transfer; "
            "resonance escape factors are kinetic rate factors, not uniform-slab optical depth"
        )
    if spec.wavelength_medium is not inputs.wavelength_medium:
        raise ValueError("scene wavelength medium differs from the M2 source input")
    bound = _validate_m2_scene_sources(spec, inputs)
    channels_sha256 = _m2_channels_digest(inputs)
    snapshot_meta = {
        "atomic": {
            "id": inputs.atomic.snapshot_id,
            "sha256": _snapshot_digest(inputs.atomic),
        },
        "resonance": {
            "id": inputs.resonance.snapshot_id,
            "sha256": _snapshot_digest(inputs.resonance),
        },
    }
    if isinstance(inputs, M2SourceInput):
        model_input_json = json.dumps(
            {
                "model": "m2_maxwellian_cr",
                "resonance_1s4_id": inputs.resonance_1s4_id,
                "resonance_1s2_id": inputs.resonance_1s2_id,
                "channels_sha256": channels_sha256,
                "electron_temperature_eV": inputs.electron_temperature_eV,
                "electron_density_m3": inputs.electron_density_m3,
                "neutral_argon_density_m3": inputs.neutral_argon_density_m3,
                "line_of_sight_m": inputs.line_of_sight_m,
                "beta_1s4": inputs.beta_1s4,
                "beta_1s2": inputs.beta_1s2,
                "onset_policy": inputs.onset_policy,
                "wavelength_medium": inputs.wavelength_medium.value,
                "photon_energy_convention": inputs.photon_energy_convention.value,
                "source_bounds_m": inputs.source_bounds_m,
                "sampling_fwhm_m": inputs.sampling_fwhm_m,
                "intrinsic_gaussian_sigma_pm": inputs.intrinsic_gaussian_sigma_pm,
                "intrinsic_lorentz_hwhm_pm": inputs.intrinsic_lorentz_hwhm_pm,
                "source_grid_points": inputs.source_grid_points,
                "snapshots": snapshot_meta,
                "sources": dict(sorted(bound.items())),
            },
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        computed_m2 = calculate_m2_source(inputs)
        intrinsic = _spectrum_v2_from_cr(
            computed_m2.intrinsic.wavelength_m,
            computed_m2.intrinsic.spectral_density_W_m2_sr_m,
            computed_m2.intrinsic.wavelength_medium,
            computed_m2.intrinsic.photon_energy_convention,
        )
        return SceneSpectrum(
            spec,
            SceneCapabilities(
                "maxwellian_cr",
                "reduced_network",
                supports_absorption=False,
                supports_non_maxwellian_eedf=False,
                supports_mixed_species=False,
            ),
            model_input_json,
            intrinsic,
            intrinsic,
            _bind_emergent_digest(model_input_json, intrinsic),
            computed_m2,
        )

    dist_canonical = json.dumps(
        {
            "energy_eV": inputs.distribution.energy_eV,
            "probability_per_eV": inputs.distribution.probability_per_eV,
            "omitted_probability": inputs.distribution.omitted_probability,
        },
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    dist_sha = f"sha256:{hashlib.sha256(dist_canonical.encode()).hexdigest()}"
    model_input_json = json.dumps(
        {
            "model": "m2_eedf_cr",
            "resonance_1s4_id": inputs.resonance_1s4_id,
            "resonance_1s2_id": inputs.resonance_1s2_id,
            "channels_sha256": channels_sha256,
            "energy_gap_convention": inputs.energy_gap_convention,
            "excited_onset_policy": inputs.excited_onset_policy,
            "review_status": "unreviewed",
            "distribution": {
                "description": inputs.distribution.description,
                "point_count": len(inputs.distribution.energy_eV),
                "max_energy_eV": inputs.distribution.energy_eV[-1],
                "represented_probability": inputs.distribution.represented_probability,
                "omitted_probability": inputs.distribution.omitted_probability,
                "sha256": dist_sha,
            },
            "electron_density_m3": inputs.electron_density_m3,
            "neutral_argon_density_m3": inputs.neutral_argon_density_m3,
            "line_of_sight_m": inputs.line_of_sight_m,
            "beta_1s4": inputs.beta_1s4,
            "beta_1s2": inputs.beta_1s2,
            "max_uncovered_probability": inputs.max_uncovered_probability,
            "wavelength_medium": inputs.wavelength_medium.value,
            "photon_energy_convention": inputs.photon_energy_convention.value,
            "source_bounds_m": inputs.source_bounds_m,
            "sampling_fwhm_m": inputs.sampling_fwhm_m,
            "intrinsic_gaussian_sigma_pm": inputs.intrinsic_gaussian_sigma_pm,
            "intrinsic_lorentz_hwhm_pm": inputs.intrinsic_lorentz_hwhm_pm,
            "source_grid_points": inputs.source_grid_points,
            "snapshots": snapshot_meta,
            "sources": dict(sorted(bound.items())),
        },
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    computed_eedf = calculate_m2_eedf_source(inputs)
    intrinsic = _spectrum_v2_from_cr(
        computed_eedf.intrinsic.wavelength_m,
        computed_eedf.intrinsic.spectral_density_W_m2_sr_m,
        computed_eedf.intrinsic.wavelength_medium,
        computed_eedf.intrinsic.photon_energy_convention,
    )
    return SceneSpectrum(
        spec,
        SceneCapabilities(
            "eedf_cr",
            "reduced_network",
            supports_absorption=False,
            supports_non_maxwellian_eedf=True,
            supports_mixed_species=False,
            review_status="unreviewed",
        ),
        model_input_json,
        intrinsic,
        intrinsic,
        _bind_emergent_digest(model_input_json, intrinsic),
        computed_eedf,
    )


@overload
def synthesize_scene(
    spec: SourceSynthesisSpec, inputs: VacuumPlasmaSourceInput,
) -> SceneSpectrum[BroadbandSourceResult]: ...


@overload
def synthesize_scene(
    spec: SourceSynthesisSpec, inputs: M2SourceInput,
) -> SceneSpectrum[M2SourceResult]: ...


@overload
def synthesize_scene(
    spec: SourceSynthesisSpec, inputs: M2EEDFSourceInput,
) -> SceneSpectrum[M2EEDFSourceResult]: ...


def synthesize_scene(
    spec: SourceSynthesisSpec, inputs: DecoupledSourceInput,
) -> (
    SceneSpectrum[BroadbandSourceResult]
    | SceneSpectrum[M2SourceResult]
    | SceneSpectrum[M2EEDFSourceResult]
):
    """Compute the physical spectrum once, independent of instrument detection."""
    if isinstance(inputs, (M2SourceInput, M2EEDFSourceInput)):
        return _synthesize_m2_scene(spec, inputs)
    if spec.wavelength_medium is not WavelengthMedium.VACUUM:
        raise ValueError("this source model requires a vacuum-medium scene")
    thin = inputs.parameters.self_absorption_mode == "none"
    if thin != (spec.transfer == "optically_thin"):
        raise ValueError("scene transfer does not match the vacuum plasma parameters")
    if inputs.parameters.include_detector_noise:
        raise ValueError("set the noise seed on the acquisition, not on the plasma source")
    bound = {source.role: source.sha256 for source in spec.sources}
    if len(bound) != len(spec.sources):
        raise ValueError("vacuum plasma scene source roles must be unique")
    if {source.role: source.sha256 for source in vacuum_plasma_sources(inputs)} != bound:
        raise ValueError("scene atomic source roles or hashes differ from the bound snapshots")
    snapshots = (("Ar I", inputs.neutral_snapshot), ("Ar II", inputs.ion_snapshot))
    model_input_json = json.dumps({
        "model": "vacuum_boltzmann",
        "parameters": inputs.parameters.model_dump(mode="json"),
        "source_bounds_m": inputs.source_bounds_m,
        "sampling_fwhm_m": inputs.sampling_fwhm_m,
        "atomic_snapshots": {
            species: {
                "id": atomic.snapshot_id,
                "sha256": f"sha256:{hashlib.sha256(atomic.model_dump_json().encode()).hexdigest()}",
            }
            for species, atomic in snapshots
            if atomic is not None and (species == "Ar I" or inputs.parameters.include_ar_ii)
        },
        "sources": dict(sorted(bound.items())),
    }, sort_keys=True, separators=(",", ":"), allow_nan=False)
    computed, intrinsic, emergent = synthesize_vacuum_plasma_spectra(inputs)
    return SceneSpectrum(
        spec, SceneCapabilities(
            "truncated_boltzmann", "selected_upper_levels",
            supports_absorption=True, supports_mixed_species=True,
        ),
        model_input_json, intrinsic, emergent,
        _bind_emergent_digest(model_input_json, emergent), computed,
    )


def synthesize_vacuum_plasma_spectra(
    inputs: VacuumPlasmaSourceInput,
) -> tuple[BroadbandSourceResult, SpectrumV2, SpectrumV2]:
    """Return native Ar radiation and its vacuum spectra, using level-energy differences."""
    computed = calculate_vacuum_plasma_source(inputs)
    intrinsic = _vacuum_density(
        computed.source_wavelength_m, computed.radiance.thin_density_W_m2_sr_m,
    )
    if inputs.parameters.self_absorption_mode == "none":
        return computed, intrinsic, intrinsic
    emergent = _vacuum_density(
        computed.source_wavelength_m, computed.radiance.emergent_density_W_m2_sr_m,
    )
    return computed, intrinsic, emergent


def observe_scene(
    spec: SceneSpec, spectrum: SceneSpectrum[_SourceResult], acquisition: SceneAcquisition,
) -> ObservedSceneResult[_SourceResult]:
    """Observe an existing scene. Run identity and acquisition may differ from synthesis."""
    origin = spectrum.synthesis_spec
    source_roles = {s.role: s.sha256 for s in spec.sources}
    if (
        spec.wavelength_medium is not origin.wavelength_medium
        or spec.transfer != origin.transfer
        or len(source_roles) != len(spec.sources)
        or source_roles != {s.role: s.sha256 for s in origin.sources}
    ):
        raise ValueError("observation scene does not match the synthesized source")
    array = isinstance(acquisition, ArraySceneAcquisition)
    if array != (spec.observation == "array_expected_counts"):
        raise ValueError("scene observation mode differs from the supplied acquisition")
    observation = observe_exit_spectrum(spectrum.emergent, acquisition)
    return ObservedSceneResult(spec, spectrum, observation)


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


@overload
def execute_scene(
    spec: SceneSpec, inputs: VacuumPlasmaSourceInput, *, acquisition: SceneAcquisition,
) -> ObservedSceneResult[BroadbandSourceResult]: ...


@overload
def execute_scene(
    spec: SceneSpec, inputs: M2SourceInput, *, acquisition: SceneAcquisition,
) -> ObservedSceneResult[M2SourceResult]: ...


@overload
def execute_scene(
    spec: SceneSpec, inputs: M2EEDFSourceInput, *, acquisition: SceneAcquisition,
) -> ObservedSceneResult[M2EEDFSourceResult]: ...


def execute_scene(
    spec: SceneSpec,
    inputs: (
        M2ForwardInput | ArIISceneInput | VacuumCatalogSceneInput | BroadbandForwardInput
        | DecoupledSourceInput
    ),
    *,
    acquisition: SceneAcquisition | None = None,
) -> (
    SceneResult[M2ForwardResult]
    | SceneResult[ArIIEmissionPrediction]
    | SceneResult[VacuumCatalogPrediction]
    | SceneResult[BroadbandForwardResult]
    | ObservedSceneResult[BroadbandSourceResult]
    | ObservedSceneResult[M2SourceResult]
    | ObservedSceneResult[M2EEDFSourceResult]
):
    """Run a supplied model with its native assumptions and retain its native result.

    Native inputs own plasma conditions, line broadening, optical path and instrument
    configuration. Unsupported scene preferences fail during spec validation.
    """
    if isinstance(inputs, VacuumPlasmaSourceInput):
        if acquisition is None:
            raise ValueError("decoupled source scenes require an explicit instrument acquisition")
        return observe_scene(spec, synthesize_scene(spec, inputs), acquisition)
    if isinstance(inputs, M2SourceInput):
        if acquisition is None:
            raise ValueError("decoupled source scenes require an explicit instrument acquisition")
        return observe_scene(spec, synthesize_scene(spec, inputs), acquisition)
    if isinstance(inputs, M2EEDFSourceInput):
        if acquisition is None:
            raise ValueError("decoupled source scenes require an explicit instrument acquisition")
        return observe_scene(spec, synthesize_scene(spec, inputs), acquisition)
    if acquisition is not None or spec.observation != "array_expected_counts":
        raise ValueError("legacy scene inputs require their native array acquisition")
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
