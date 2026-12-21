"""V08-D companion service: decoupled physical synthesis & parametric virtual instrument lab.

Keeps ``backend/scene_lab.py`` focused and backward-compatible while exposing:
- Instrument-free physical synthesis (``Ar I`` vacuum Boltzmann, ``Ar I + Ar II``, and
  ``N2 SPS`` molecular bands) cached by system-issued 12-hex ``physics_cache_id``;
- Decoupled virtual instrument observation reusing cached physical spectra without
  recomputing plasma kinetics (``kinetics_recomputed=False``);
- Path B grating optics derivation (``derive_grating_spectrometer_parameters``);
- Atomic, symlink-safe save & reload of user-defined ``VirtualInstrumentConfig`` JSON files.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import re
import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from threading import RLock
from typing import Annotated, Any, Literal

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import BeforeValidator, ConfigDict, Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.atomic.kinetic_admission import AR_COUPLED_CR_READINESS, CoupledCRReadiness
from arspectwin.atomic.nist import snapshot_from_nist_asd_tsv
from arspectwin.atomic_io import replace_with_retry
from arspectwin.common.filesystem import reject_linked_path
from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError
from arspectwin.instrument.virtual_twin import (
    DerivedGratingOptics,
    GratingOpticsGeometry,
    GratingOpticsSpec,
    InstrumentCapabilityLevel,
    VirtualInstrumentConfig,
    builtin_virtual_instrument_presets,
    derive_grating_spectrometer_parameters,
)
from arspectwin.kinetics.electron_average import EnergyProbabilityDensity
from arspectwin.kinetics.ngfsrdw_stepwise import OnsetPolicy
from arspectwin.kinetics.transient_cr import StiffMethod, TransientPlasmaDrive
from arspectwin.schemas import AtomicSnapshot, StrictModel, WavelengthMedium
from arspectwin.simulate.authoritative_entries import (
    observe_steady_spectrum_with_virtual_instrument,
    observe_transient_solution_with_virtual_instrument,
    synthesize_n2_sps_spectrum,
    synthesize_n2_sps_triplet_reference,
    synthesize_vacuum_plasma_spectra,
)
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    BroadbandSourceResult,
    ContinuumIonDensityBasis,
    PopulationMode,
    VacuumPlasmaSourceInput,
    _BroadbandDomain,
    _calculate_broadband_source,
)
from arspectwin.simulate.capability_registry import (
    CAPABILITY_BY_PRESET,
    CAPABILITY_REGISTRY,
    UNIMPLEMENTED_CAPABILITIES,
    DomainIntersectionResult,
    ModelCapabilityRecord,
    evaluate_scientific_compatibility,
)
from arspectwin.simulate.composition_closure import inventory_for_population
from arspectwin.simulate.dispatcher import (
    ScientificModelValidationError,
    ScientificTaskDispatcher,
    ValidatedModelContext,
)
from arspectwin.simulate.layer_contracts import (
    FivePartRunIdentity,
    SpectralDomainLedger,
    build_five_part_identity,
    build_spectral_domain_ledger,
)
from arspectwin.simulate.line_catalog import load_nist_line_source
from arspectwin.simulate.m2_forward import (
    M2SourceResult,
    _build_m2_adaptive_source_grid,
)
from arspectwin.simulate.m2_public_sources import (
    M2PublicSourceRepository,
    M2PublicSourceUnavailableError,
)
from arspectwin.simulate.multispecies_scene import synthesize_ar_n2_independent_source
from arspectwin.simulate.parameter_consumption import (
    OPERATOR_PARAMETER_CONSUMPTION_MATRIX,
    OperatorConsumptionProfile,
)
from arspectwin.simulate.scientific_spec import (
    PHYSICAL_QUANTITY_DICTIONARY,
    PRESET_TEMPLATE_BY_ID,
    PRESET_TEMPLATE_DESCRIPTORS,
    SCIENTIFIC_PRESETS,
    BoltzmannNeutralGasPopulationSpec,
    BoltzmannUpperColumnPopulationSpec,
    MolecularRotationalBoltzmannSpec,
    NumericalSynthesisOptions,
    PersistenceOptions,
    PhysicalQuantityEntry,
    PrescribedArN2SuperpositionSpec,
    PresetTemplateId,
    RadiationStructureSpec,
    ReducedCRSteadyPopulationSpec,
    ReducedCRTransientPopulationSpec,
    ScientificModelSpec,
    ScientificPresetDescriptor,
    ScientificPresetTemplateDescriptor,
    ScientificSynthesisRequest,
    SpeciesCompositionSpec,
    SpectralRepresentationSpec,
    TabulatedEEDFSpec,
    TransferModelSpec,
    build_preset_scientific_spec,
)
from arspectwin.simulate.transient_source import TransientArSource, TransientArSourceEngine
from arspectwin.simulate.virtual_observation import VirtualObservationResult
from arspectwin.spectra.contract_v2 import (
    SpectralGridDeclaration,
    SpectrumV2,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.cr import atomic_cr_spectrum
from arspectwin.spectra.molecular_n2_sps import load_n2_sps_catalog
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from backend.code_identity import UNIFIED_RUN_MANIFEST_SCHEMA
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.m2_eedf_rates import M2EEDFCRRequest
from backend.runs import PROJECT_ROOT, RUN_ID_PATTERN, RUNS_ROOT, display_path, sanitize_paths
from backend.virtual_lab_results import (
    VirtualSourceIdentity,
    observation_arrays,
    observation_identity,
    source_identity,
    spectrum_record,
    transient_spectral_arrays,
)
from backend.virtual_lab_runs import VirtualLabRunStore

_NM = 1e-9
_SAFE_CONFIG_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_MAX_CACHE_ENTRIES = 16
_N2_CATALOG_REL = Path("configs") / "models" / "n2_sps_v0_minimal_v0.1.0.yaml"
_HARDWARE_PROFILE_REL = Path("configs") / "experiments" / "sr500i_sr430_r928_profile_v0.1.0.yaml"
_SOURCE_MANIFESTS = {
    "Ar I": "ar_i_nist_asd_5.12_full_vacuum_20261211.yaml",
    "Ar II": "ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml",
}
_AIR_NIST_SOURCES = {
    "Ar I": (
        Path("data") / "manifests" / "ar_i_4p4s_650_950_v0.1.0.yaml",
        Path("data") / "raw" / "nist_asd_ArI_nist_export_20260911.txt",
    ),
    "Ar II": (
        Path("data") / "manifests" / "ar_ii_broadband_200_1100_v0.1.0.yaml",
        Path("data") / "raw" / "nist_asd_ArII_nist_export_20261207.txt",
    ),
}
VirtualPhysicsMode = Literal[
    "ar_i",
    "ar_i_ar_ii",
    "n2_sps",
    "n2_triplet",
    "m2_cr",
    "m2_eedf",
    "ar_n2",
    "transient_ar_i",
    "species_general",
]
_BOLTZMANN_FIELDS = {
    "source_min_nm",
    "source_max_nm",
    "excitation_temperature_eV",
    "gas_temperature_K",
    "line_of_sight_m",
    "total_upper_column_density_m2",
}
_N2_FIELDS = {
    "n2_rotational_temperature_K",
    "n2_upper_v0_column_density_m2",
    "n2_gaussian_sigma_nm",
}
_CR_WIDTHS = {"m2_gaussian_sigma_pm", "m2_lorentz_hwhm_pm"}
_PHYSICAL_FIELDS: dict[VirtualPhysicsMode, set[str]] = {
    "ar_i": _BOLTZMANN_FIELDS,
    "ar_i_ar_ii": _BOLTZMANN_FIELDS | {"ar_ii_ion_fraction"},
    "n2_sps": _N2_FIELDS,
    "n2_triplet": _N2_FIELDS,
    "m2_cr": _CR_WIDTHS | {"maxwellian", "line_of_sight_m"},
    "m2_eedf": _CR_WIDTHS | {"eedf", "line_of_sight_m"},
    "ar_n2": {"ar_n2", "line_of_sight_m", "ar_n2_gaussian_sigma_nm", "n2_gaussian_sigma_nm"},
    "transient_ar_i": _CR_WIDTHS | {"transient"},
    "species_general": set(),
}


def _reject_bool_num(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("数值参数不接受布尔值")
    return value


_NO_BOOL_FLOAT = Annotated[float, BeforeValidator(_reject_bool_num)]


@dataclass
class _RawV2:
    wavelength_m: NDArray[np.float64]
    spectral_density_W_m2_sr_m: NDArray[np.float64]
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


class BroadbandRadiationSummary(StrictModel):
    """Physical broadening, self-absorption, and continuum summary for Ar broadband sources."""

    broadening_mode: str
    self_absorption_mode: str
    include_continuum: bool
    equivalent_pressure_Pa: float | None = None
    max_natural_hwhm_pm: float = 0.0
    max_vdw_hwhm_pm: float = 0.0
    max_stark_hwhm_pm: float = 0.0
    stark_model: str | None = None
    max_line_center_optical_depth: float = 0.0
    optically_thick_line_count: int = 0
    transmission_ratio: float = 1.0
    continuum_total_W_m2_sr: float = 0.0
    free_free_W_m2_sr: float = 0.0
    free_bound_W_m2_sr: float = 0.0


class ArgonChargeInventorySummary(StrictModel):
    """V0.10-B layer-C algebraic argon/charge ledger summary (not ionization kinetics)."""

    population_model: Literal["independent_species_boltzmann"] = "independent_species_boltzmann"
    ar_ii_abundance_parameterization: Literal["density_ratio", "single_ionization_fraction", "none"]
    ar_ii_excitation_temperature_eV: float | None = None
    charge_balance_mode: Literal["independent", "require_quasineutral_argon_only"]
    quasineutral_enforced: bool
    argon_density_m3: float
    ion_density_m3: float
    continuum_ion_density_m3: float | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    continuum_ion_density_basis: ContinuumIonDensityBasis | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    total_argon_density_m3: float
    declared_total_argon_density_m3: float | None = None
    required_electron_density_m3: float
    input_electron_density_m3: float | None = None
    argon_nuclei_residual_m3: float = 0.0
    charge_number_residual_m3: float | None = None
    nuclei_consistent: bool
    quasineutral_consistent: bool | None = None
    consistent: bool
    assumption_note: str = (
        "独立布居假设下的代数总氩/电荷账本；不是电离动力学，不构成 LTE/Saha 平衡，"
        "也不闭合能量收支。"
    )


class KineticsDiagnosticsSummary(StrictModel):
    """Solver convergence and state-population diagnostics for steady 15-state CR/EEDF sources."""

    model: str
    state_count: int
    column_conservation_error: float
    relative_residual: float
    condition_number: float
    population_by_state_m3: dict[str, float] = Field(default_factory=dict)


@dataclass(frozen=True)
class _CachedPhysicsEntry:
    cache_id: str
    request: VirtualPhysicsRequest | None
    species_mode: VirtualPhysicsMode
    intrinsic: SpectrumV2
    emergent: SpectrumV2
    spectrum_sha256: str
    line_counts: dict[str, int]
    scientific_scope: str
    review_status: Literal["simulation_assumption_only", "unreviewed"] | None = None
    source_sha256_by_role: dict[str, str] | None = None
    species_spectra: dict[str, SpectrumV2] | None = None
    coupling_regime: str | None = None
    n2_coupling_model: str | None = None
    missing_physics: tuple[str, ...] = ()
    transient_source: TransientArSource | None = None
    transient_preview: VirtualTransientSourcePreview | None = None
    scientific_spec: ScientificModelSpec | None = None
    numerical_options: NumericalSynthesisOptions = NumericalSynthesisOptions()
    broadband_summary: BroadbandRadiationSummary | None = None
    composition_inventory: ArgonChargeInventorySummary | None = None
    kinetics_diagnostics: KineticsDiagnosticsSummary | None = None
    charge_residual_m3: float | None = None
    evidence_level: Literal["E2", "E3"] = "E2"

    def resolved_spec(self) -> ScientificModelSpec:
        if self.scientific_spec is not None:
            return self.scientific_spec
        assert self.request is not None
        return self.request.resolve_scientific_spec()


class M2MaxwellianSourceConditions(StrictModel):
    """Plasma inputs shared by all instruments observing the Maxwellian M2 source."""

    electron_temperature_eV: float = Field(default=2.5, ge=0.3, le=15.0, strict=True)
    electron_density_m3: float = Field(default=1e16, gt=0.0, strict=True, allow_inf_nan=False)
    neutral_argon_density_m3: float = Field(default=1e21, gt=0.0, strict=True, allow_inf_nan=False)
    beta_1s4: float = Field(default=0.01, ge=0.0, le=1.0, strict=True)
    beta_1s2: float = Field(default=0.1, ge=0.0, le=1.0, strict=True)
    onset_policy: OnsetPolicy = "zero_onset"


class ArN2SourceConditions(StrictModel):
    """Independent prescribed-population conditions for the Ar I + N2 SPS superposition."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True, frozen=True)

    n2_rotational_temperature_K: float = Field(default=650.0, ge=150.0, le=3000.0)
    n2_upper_v0_column_density_m2: float = Field(default=1.5e14, ge=1.0e11, le=1.0e21)
    ar_blend_population_m3: float = Field(default=1.0e14, gt=0.0, le=1.0e22)
    ar_isolated_population_m3: float = Field(default=1.2e14, gt=0.0, le=1.0e22)
    n2_use_triplet_reference: bool = False


class VirtualTransientDrive(TransientPlasmaDrive):
    """Bound the workload for the tabulated transient model at the public workbench entry."""

    time_s: tuple[_NO_BOOL_FLOAT, ...] = Field(min_length=2, max_length=64)
    electron_temperature_eV: tuple[_NO_BOOL_FLOAT, ...] = Field(min_length=2, max_length=64)
    electron_density_m3: tuple[_NO_BOOL_FLOAT, ...] = Field(min_length=2, max_length=64)
    neutral_argon_density_m3: _NO_BOOL_FLOAT = Field(ge=1e18, le=1e23)
    line_of_sight_m: _NO_BOOL_FLOAT = Field(gt=0.0, le=5.0)

    @model_validator(mode="after")
    def _validate_workbench_bounds(self) -> VirtualTransientDrive:
        if self.t_end_s - self.t_start_s > 2e-3:
            raise ValueError("transient drive duration exceeds the 2 ms workbench budget")
        if min(self.electron_temperature_eV) < 1.0 or max(self.electron_temperature_eV) > 5.0:
            raise ValueError("transient electron temperatures must lie within the 1–5 eV rate grid")
        if max(self.electron_density_m3) > 1e19:
            raise ValueError("transient electron density exceeds the workbench bound of 1e19 m^-3")
        return self


class VirtualTransientConditions(StrictModel):
    drive: VirtualTransientDrive
    method: StiffMethod = "Radau"


class VirtualPhysicsRequest(StrictModel):
    """Instrument-free physical plasma spectrum specification."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    species_mode: VirtualPhysicsMode = "ar_i"
    scientific_spec: ScientificModelSpec | None = None
    source_min_nm: _NO_BOOL_FLOAT = Field(default=740.0, ge=190.0, lt=1150.0)
    source_max_nm: _NO_BOOL_FLOAT = Field(default=820.0, gt=190.0, le=1150.0)
    source_sampling_fwhm_nm: _NO_BOOL_FLOAT = Field(default=0.05, ge=0.005, le=2.0)
    # Ar Boltzmann parameters (D-R1-01 / D-R1-02 / A13: explicit mode, no hidden defaults)
    population_mode: PopulationMode = "boltzmann_upper_column"
    excitation_temperature_eV: _NO_BOOL_FLOAT = Field(default=1.0, gt=0.1, le=10.0)
    gas_temperature_K: _NO_BOOL_FLOAT = Field(default=600.0, ge=250.0, le=5000.0)
    neutral_argon_density_m3: _NO_BOOL_FLOAT = Field(default=1.0e20, gt=0.0, le=1.0e26)
    line_of_sight_m: _NO_BOOL_FLOAT = Field(default=0.10, gt=0.0, le=5.0)
    total_upper_column_density_m2: _NO_BOOL_FLOAT = Field(default=1.0e15, gt=0.0, le=1.0e24)
    ar_ii_excitation_temperature_eV: _NO_BOOL_FLOAT = Field(default=1.8, gt=0.2, le=15.0)
    ar_ii_ion_fraction: _NO_BOOL_FLOAT = Field(default=0.05, ge=0.0, le=10.0)
    ar_ii_to_ar_i_density_ratio: _NO_BOOL_FLOAT | None = Field(default=None, ge=0.0, le=10.0)
    single_ionization_fraction: _NO_BOOL_FLOAT | None = Field(default=None, ge=0.0, lt=1.0)
    ar_ii_to_ar_i_upper_column_ratio: _NO_BOOL_FLOAT | None = Field(default=None, ge=0.0, le=10.0)
    # N2 SPS parameters
    n2_rotational_temperature_K: _NO_BOOL_FLOAT = Field(default=650.0, ge=150.0, le=3000.0)
    n2_upper_v0_column_density_m2: _NO_BOOL_FLOAT = Field(default=2.0e14, gt=0.0, le=1.0e21)
    n2_gaussian_sigma_nm: _NO_BOOL_FLOAT = Field(default=0.012, ge=0.002, le=0.5)
    maxwellian: M2MaxwellianSourceConditions | None = None
    eedf: M2EEDFCRRequest | None = None
    ar_n2: ArN2SourceConditions | None = None
    transient: VirtualTransientConditions | None = None
    ar_n2_gaussian_sigma_nm: _NO_BOOL_FLOAT = Field(default=0.012, ge=0.002, le=0.5)
    m2_gaussian_sigma_pm: _NO_BOOL_FLOAT = Field(default=20.0, gt=0.0, le=1e5)
    m2_lorentz_hwhm_pm: _NO_BOOL_FLOAT = Field(default=0.0, ge=0.0, le=1e5)
    save_artifacts: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def _validate_bounds(self) -> VirtualPhysicsRequest:
        if self.source_max_nm <= self.source_min_nm:
            raise ValueError("source_max_nm must exceed source_min_nm")
        if (self.species_mode == "m2_cr") != (self.maxwellian is not None):
            raise ValueError("maxwellian conditions must be supplied only for m2_cr")
        if (self.species_mode == "m2_eedf") != (self.eedf is not None):
            raise ValueError("eedf conditions must be supplied only for m2_eedf")
        if (self.species_mode == "ar_n2") != (self.ar_n2 is not None):
            raise ValueError("ar_n2 conditions must be supplied only for ar_n2")
        if (self.species_mode == "transient_ar_i") != (self.transient is not None):
            raise ValueError("transient conditions must be supplied only for transient_ar_i")
        explicit_abundance = [
            name
            for name, val in (
                ("ar_ii_to_ar_i_density_ratio", self.ar_ii_to_ar_i_density_ratio),
                ("single_ionization_fraction", self.single_ionization_fraction),
                ("ar_ii_to_ar_i_upper_column_ratio", self.ar_ii_to_ar_i_upper_column_ratio),
            )
            if val is not None
        ]
        if len(explicit_abundance) > 1:
            raise ValueError(
                f"at most one explicit Ar II abundance field may be set: got {explicit_abundance}"
            )
        if self.population_mode == "boltzmann_neutral_gas":
            if self.ar_ii_to_ar_i_upper_column_ratio is not None:
                raise ValueError(
                    "ar_ii_to_ar_i_upper_column_ratio requires "
                    "population_mode='boltzmann_upper_column'"
                )
        else:
            if (
                self.ar_ii_to_ar_i_density_ratio is not None
                or self.single_ionization_fraction is not None
            ):
                raise ValueError(
                    "ar_ii_to_ar_i_density_ratio and single_ionization_fraction require "
                    "population_mode='boltzmann_neutral_gas'"
                )
        if self.scientific_spec is not None:
            if self.species_mode not in ("ar_i", "ar_i_ar_ii"):
                raise ValueError(
                    "explicit scientific_spec is currently supported only for "
                    "species_mode in ('ar_i', 'ar_i_ar_ii')"
                )
            spec = self.scientific_spec
            expected_species = ("Ar I", "Ar II") if self.species_mode == "ar_i_ar_ii" else ("Ar I",)
            if spec.species_composition.species != expected_species:
                raise ValueError(
                    f"scientific_spec species {spec.species_composition.species!r} does not "
                    f"match species_mode={self.species_mode!r}"
                )
            if spec.temporal_regime != "steady_state":
                raise ValueError("Ar Boltzmann virtual lab requires temporal_regime='steady_state'")
            if not isinstance(
                spec.population_model,
                (BoltzmannUpperColumnPopulationSpec, BoltzmannNeutralGasPopulationSpec),
            ):
                raise ValueError(
                    f"unsupported Ar Boltzmann population model: {spec.population_model.kind!r}"
                )
            if spec.spectral_representation.wavelength_medium is not WavelengthMedium.VACUUM:
                raise ValueError(
                    "virtual lab Ar Boltzmann source requires wavelength_medium='vacuum'"
                )
            if spec.transfer_model.mode != "optically_thin":
                raise ValueError(
                    "virtual lab Ar Boltzmann source currently supports only "
                    "transfer_model.mode='optically_thin'"
                )
            rad = spec.radiation_structure
            if rad.broadening_mode != "doppler_gas_temperature":
                raise ValueError(
                    "virtual lab Ar Boltzmann source requires "
                    "broadening_mode='doppler_gas_temperature'"
                )
            if rad.include_continuum:
                raise ValueError(
                    "virtual lab Ar Boltzmann source does not support include_continuum=True"
                )
            if rad.lorentz_hwhm_m != 0.0 or rad.gaussian_sigma_m is not None:
                raise ValueError(
                    "virtual lab Ar Boltzmann source does not accept manual "
                    "gaussian_sigma_m or non-zero lorentz_hwhm_m"
                )
        return self

    def resolve_scientific_spec(self) -> ScientificModelSpec:
        """Map preset request or explicit scientific_spec to authoritative ADR-0029 spec."""
        if self.scientific_spec is not None:
            return self.scientific_spec
        if self.species_mode == "species_general":
            raise SimulatorInvalidRequestError(
                "species_general is catalog-driven and requires a full ScientificModelSpec "
                "through the scientific_spec synthesis entry; flat legacy requests are "
                "unsupported"
            )
        rep = SpectralRepresentationSpec(
            wavelength_medium=WavelengthMedium.VACUUM,
            source_min_nm=self.source_min_nm,
            source_max_nm=self.source_max_nm,
            source_sampling_fwhm_nm=self.source_sampling_fwhm_nm,
        )
        if self.species_mode in ("ar_i", "ar_i_ar_ii"):
            include_ar_ii = self.species_mode == "ar_i_ar_ii"
            comp = SpeciesCompositionSpec(
                species=("Ar I", "Ar II") if include_ar_ii else ("Ar I",),
                coupling_regime=(
                    "independent_superposition" if include_ar_ii else "single_species"
                ),
            )
            pop: BoltzmannUpperColumnPopulationSpec | BoltzmannNeutralGasPopulationSpec
            if self.population_mode == "boltzmann_neutral_gas":
                if include_ar_ii:
                    if self.single_ionization_fraction is not None:
                        pop = BoltzmannNeutralGasPopulationSpec(
                            excitation_temperature_eV=self.excitation_temperature_eV,
                            neutral_argon_density_m3=self.neutral_argon_density_m3,
                            line_of_sight_m=self.line_of_sight_m,
                            single_ionization_fraction=self.single_ionization_fraction,
                            ar_ii_excitation_temperature_eV=self.ar_ii_excitation_temperature_eV,
                        )
                    else:
                        ratio = (
                            self.ar_ii_to_ar_i_density_ratio
                            if self.ar_ii_to_ar_i_density_ratio is not None
                            else self.ar_ii_ion_fraction
                        )
                        pop = BoltzmannNeutralGasPopulationSpec(
                            excitation_temperature_eV=self.excitation_temperature_eV,
                            neutral_argon_density_m3=self.neutral_argon_density_m3,
                            line_of_sight_m=self.line_of_sight_m,
                            ar_ii_to_ar_i_density_ratio=ratio,
                            ar_ii_excitation_temperature_eV=self.ar_ii_excitation_temperature_eV,
                        )
                else:
                    pop = BoltzmannNeutralGasPopulationSpec(
                        excitation_temperature_eV=self.excitation_temperature_eV,
                        neutral_argon_density_m3=self.neutral_argon_density_m3,
                        line_of_sight_m=self.line_of_sight_m,
                    )
            else:
                if include_ar_ii:
                    uc_ratio = (
                        self.ar_ii_to_ar_i_upper_column_ratio
                        if self.ar_ii_to_ar_i_upper_column_ratio is not None
                        else self.ar_ii_ion_fraction
                    )
                    pop = BoltzmannUpperColumnPopulationSpec(
                        excitation_temperature_eV=self.excitation_temperature_eV,
                        total_upper_column_density_m2=self.total_upper_column_density_m2,
                        ar_ii_to_ar_i_upper_column_ratio=uc_ratio,
                        ar_ii_excitation_temperature_eV=self.ar_ii_excitation_temperature_eV,
                    )
                else:
                    pop = BoltzmannUpperColumnPopulationSpec(
                        excitation_temperature_eV=self.excitation_temperature_eV,
                        total_upper_column_density_m2=self.total_upper_column_density_m2,
                    )
            return ScientificModelSpec(
                preset_id=self.species_mode,
                temporal_regime="steady_state",
                species_composition=comp,
                population_model=pop,
                radiation_structure=RadiationStructureSpec(
                    broadening_mode="doppler_gas_temperature",
                    gas_temperature_K=self.gas_temperature_K,
                    photon_energy_convention="level_energy_difference",
                ),
                transfer_model=TransferModelSpec(mode="optically_thin"),
                spectral_representation=rep,
            )
        if self.species_mode in ("n2_sps", "n2_triplet"):
            return ScientificModelSpec(
                preset_id=self.species_mode,
                temporal_regime="steady_state",
                species_composition=SpeciesCompositionSpec(species=("N2",)),
                population_model=MolecularRotationalBoltzmannSpec(
                    rotational_temperature_K=self.n2_rotational_temperature_K,
                    upper_v0_column_density_m2=self.n2_upper_v0_column_density_m2,
                ),
                radiation_structure=RadiationStructureSpec(
                    broadening_mode="manual",
                    gaussian_sigma_m=self.n2_gaussian_sigma_nm * _NM,
                    molecular_coupling=(
                        "exact_3pi_triplet_reference"
                        if self.species_mode == "n2_triplet"
                        else "hund_case_b_spin_summed"
                    ),
                    photon_energy_convention="level_energy_difference",
                ),
                spectral_representation=rep,
            )
        if self.species_mode == "ar_n2":
            assert self.ar_n2 is not None
            return ScientificModelSpec(
                preset_id="ar_n2",
                temporal_regime="steady_state",
                species_composition=SpeciesCompositionSpec(
                    species=("Ar I", "N2"), coupling_regime="independent_superposition"
                ),
                population_model=PrescribedArN2SuperpositionSpec(
                    line_of_sight_m=self.line_of_sight_m,
                    ar_blend_upper_density_m3=self.ar_n2.ar_blend_population_m3,
                    ar_isolated_upper_density_m3=self.ar_n2.ar_isolated_population_m3,
                    ar_gaussian_sigma_m=self.ar_n2_gaussian_sigma_nm * _NM,
                    n2_rotational_temperature_K=self.ar_n2.n2_rotational_temperature_K,
                    n2_upper_v0_column_density_m2=self.ar_n2.n2_upper_v0_column_density_m2,
                ),
                radiation_structure=RadiationStructureSpec(
                    broadening_mode="manual",
                    gaussian_sigma_m=self.n2_gaussian_sigma_nm * _NM,
                    molecular_coupling=(
                        "exact_3pi_triplet_reference"
                        if self.ar_n2.n2_use_triplet_reference
                        else "hund_case_b_spin_summed"
                    ),
                    photon_energy_convention="level_energy_difference",
                ),
                spectral_representation=rep,
            )
        if self.species_mode == "m2_cr":
            assert self.maxwellian is not None
            return ScientificModelSpec(
                preset_id="m2_cr",
                temporal_regime="steady_state",
                species_composition=SpeciesCompositionSpec(species=("Ar I",)),
                population_model=ReducedCRSteadyPopulationSpec(
                    eedf_model="maxwellian",
                    line_of_sight_m=self.line_of_sight_m,
                    electron_density_m3=self.maxwellian.electron_density_m3,
                    neutral_argon_density_m3=self.maxwellian.neutral_argon_density_m3,
                    electron_temperature_eV=self.maxwellian.electron_temperature_eV,
                    beta_1s4=self.maxwellian.beta_1s4,
                    beta_1s2=self.maxwellian.beta_1s2,
                    onset_policy=self.maxwellian.onset_policy,
                    review_status="simulation_assumption_only",
                ),
                radiation_structure=RadiationStructureSpec(
                    broadening_mode="manual",
                    gaussian_sigma_m=self.m2_gaussian_sigma_pm * 1e-12,
                    lorentz_hwhm_m=self.m2_lorentz_hwhm_pm * 1e-12,
                    photon_energy_convention="hc_over_tabulated_wavelength",
                ),
                spectral_representation=rep,
            )
        if self.species_mode == "m2_eedf":
            assert self.eedf is not None
            return ScientificModelSpec(
                preset_id="m2_eedf",
                temporal_regime="steady_state",
                species_composition=SpeciesCompositionSpec(species=("Ar I",)),
                population_model=ReducedCRSteadyPopulationSpec(
                    eedf_model="tabulated_eedf",
                    line_of_sight_m=self.line_of_sight_m,
                    electron_density_m3=self.eedf.electron_density_m3,
                    neutral_argon_density_m3=self.eedf.neutral_argon_density_m3,
                    eedf_distribution=TabulatedEEDFSpec(
                        energy_eV=tuple(self.eedf.energy_eV),
                        probability_per_eV=tuple(self.eedf.probability_per_eV),
                        omitted_probability=self.eedf.omitted_probability,
                        description=self.eedf.description,
                    ),
                    beta_1s4=self.eedf.beta_1s4,
                    beta_1s2=self.eedf.beta_1s2,
                    energy_gap_convention=self.eedf.energy_gap_convention,
                    review_status="unreviewed",
                ),
                radiation_structure=RadiationStructureSpec(
                    broadening_mode="manual",
                    gaussian_sigma_m=self.m2_gaussian_sigma_pm * 1e-12,
                    lorentz_hwhm_m=self.m2_lorentz_hwhm_pm * 1e-12,
                    photon_energy_convention="hc_over_tabulated_wavelength",
                ),
                spectral_representation=rep,
            )
        assert self.transient is not None
        drive = self.transient.drive
        return ScientificModelSpec(
            preset_id="transient_ar_i",
            temporal_regime="transient",
            species_composition=SpeciesCompositionSpec(species=("Ar I",)),
            population_model=ReducedCRTransientPopulationSpec(
                time_s=drive.time_s,
                electron_temperature_eV=drive.electron_temperature_eV,
                electron_density_m3=drive.electron_density_m3,
                neutral_argon_density_m3=drive.neutral_argon_density_m3,
                line_of_sight_m=drive.line_of_sight_m,
                method=self.transient.method,
            ),
            radiation_structure=RadiationStructureSpec(
                broadening_mode="manual",
                gaussian_sigma_m=self.m2_gaussian_sigma_pm * 1e-12,
                lorentz_hwhm_m=self.m2_lorentz_hwhm_pm * 1e-12,
                photon_energy_convention="hc_over_tabulated_wavelength",
            ),
            spectral_representation=rep,
        )


class VirtualSpectrumCurves(StrictModel):
    wavelength_nm: list[float]
    intrinsic_W_m2_sr_nm: list[float]
    emergent_W_m2_sr_nm: list[float]
    convolved_W_m2_sr_nm: list[float] | None = None
    full_point_count: int
    species_W_m2_sr_nm: dict[str, list[float]] = Field(default_factory=dict)


class VirtualTransientSourcePreview(StrictModel):
    trajectory_sha256: str
    method: StiffMethod
    spectrum_time_s: float
    time_s: list[float]
    electron_temperature_eV: list[float]
    electron_density_m3: list[float]
    population_by_state_m3: dict[str, list[float]]
    state_labels: dict[str, str]


class VirtualTimeResolvedCounts(StrictModel):
    time_bin_edges_s: list[float]
    time_bin_centers_s: list[float]
    bin_live_time_s: list[list[float]]
    expected_counts_by_wavelength_and_bin: list[list[float]]
    sampled_counts_by_wavelength_and_bin: list[list[int]] | None
    peak_instantaneous_rate_counts_s: list[list[float]]
    trigger_delay_s: float
    trigger_jitter_std_s: float


class VirtualICCDReadout(StrictModel):
    expected_primary_photoelectrons: list[float]
    linear_variance_counts2: list[float]
    expected_full_well_mask: list[bool]
    sampled_saturated_mask: list[bool] | None
    gate_integration_panels: int
    gate_integration_relative_error_estimate: float


class VirtualSynthesizeResponse(StrictModel):
    physics_cache_id: str
    species_mode: VirtualPhysicsMode
    wavelength_medium: Literal["vacuum", "air"] = "vacuum"
    spectrum_sha256: str
    source_identity: VirtualSourceIdentity
    line_counts: dict[str, int]
    scientific_scope: str
    review_status: Literal["simulation_assumption_only", "unreviewed"] | None = None
    source_sha256_by_role: dict[str, str] = Field(default_factory=dict)
    missing_physics: tuple[str, ...] = ()
    coupling_regime: str | None = None
    n2_coupling_model: str | None = None
    transient_source: VirtualTransientSourcePreview | None = None
    broadband_summary: BroadbandRadiationSummary | None = None
    composition_inventory: ArgonChargeInventorySummary | None = None
    kinetics_diagnostics: KineticsDiagnosticsSummary | None = None
    evidence_level: Literal["E2", "E3"] = "E2"
    charge_residual_m3: float | None = None
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    photon_energy_convention: str | None = None
    five_part_identity: FivePartRunIdentity | None = None
    domain_ledger: SpectralDomainLedger | None = None
    resolved_scientific_spec: dict[str, Any] | None = None
    run_id: str | None = None
    artifacts: dict[str, str] = Field(default_factory=dict)
    spectrum: VirtualSpectrumCurves


class VirtualObserveRequest(StrictModel):
    """Observe either a cached physical spectrum or freshly synthesized plasma state."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    physics_cache_id: str | None = None
    physics: VirtualPhysicsRequest | None = None
    require_cached: bool = Field(default=False, strict=True)
    instrument_enabled: bool = True
    instrument: VirtualInstrumentConfig | None = None
    random_seed: int | None = Field(strict=True, default=None, ge=0, le=2**31 - 1)
    save_artifacts: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def _require_source(self) -> VirtualObserveRequest:
        if self.physics_cache_id is None and self.physics is None:
            raise ValueError("either physics_cache_id or physics specification must be provided")
        if self.require_cached and self.physics_cache_id is None:
            raise ValueError("require_cached requires physics_cache_id")
        return self


class VirtualObserveResponse(StrictModel):
    physics_cache_id: str
    kinetics_recomputed: bool
    species_mode: VirtualPhysicsMode
    wavelength_medium: Literal["vacuum", "air"] = "vacuum"
    spectrum_sha256: str
    source_identity: VirtualSourceIdentity
    observation_sha256: str
    instrument_enabled: bool
    config_id: str
    config_sha256: str
    mode: str
    kind: str
    capability_level: InstrumentCapabilityLevel
    calibrated_absolute_counts: Literal[False] = False
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    degradation_reasons: tuple[str, ...]
    assumption_parameters: tuple[str, ...]
    provenance_summary: dict[str, str]
    scientific_scope: str
    review_status: Literal["simulation_assumption_only", "unreviewed"] | None = None
    evidence_level: Literal["E2", "E3"] = "E2"
    charge_residual_m3: float | None = None
    source_sha256_by_role: dict[str, str] = Field(default_factory=dict)
    missing_physics: tuple[str, ...] = ()
    coupling_regime: str | None = None
    n2_coupling_model: str | None = None
    transient_source: VirtualTransientSourcePreview | None = None
    broadband_summary: BroadbandRadiationSummary | None = None
    composition_inventory: ArgonChargeInventorySummary | None = None
    kinetics_diagnostics: KineticsDiagnosticsSummary | None = None
    time_resolved_counts: VirtualTimeResolvedCounts | None = None
    gate_mean_spectrum: VirtualSpectrumCurves | None = None
    iccd_readout: VirtualICCDReadout | None = None
    applicability_notes: tuple[str, ...] = ()
    parameter_roles: dict[str, Literal["operator", "identity_only", "inactive"]] = Field(
        default_factory=dict
    )
    line_counts: dict[str, int]
    spectrum: VirtualSpectrumCurves
    observation_axis_nm: list[float]
    observation_unit: str
    sampled_observation_unit: str | None = None
    expected_observation: list[float]
    sampled_observation: list[float] | None
    run_id: str | None = None
    parent_run_id: str | None = None
    artifacts: dict[str, str] = Field(default_factory=dict)
    photon_energy_convention: str | None = None
    five_part_identity: FivePartRunIdentity | None = None
    domain_ledger: SpectralDomainLedger | None = None
    resolved_scientific_spec: dict[str, Any] | None = None


class SavedInstrumentConfigSummary(StrictModel):
    config_id: str
    label: str
    mode: str
    kind: str
    config_sha256: str
    relative_path: str


SweepAxis = Literal["excitation_temperature_eV", "n2_rotational_temperature_K"]
SWEEP_AXIS_BY_MODEL: dict[VirtualPhysicsMode, SweepAxis] = {
    "ar_i": "excitation_temperature_eV",
    "ar_i_ar_ii": "excitation_temperature_eV",
    "n2_sps": "n2_rotational_temperature_K",
    "n2_triplet": "n2_rotational_temperature_K",
}


class SourceWorkbenchPreset(StrictModel):
    """Starting window and local availability for an existing scientific preset."""

    preset_id: VirtualPhysicsMode
    available: bool
    source_window_nm: tuple[float, float]
    instrument_window_nm: tuple[float, float]
    default_instrument_id: str
    sweep_parameter: SweepAxis | None = None


class VirtualLabPresetsResponse(StrictModel):
    ar_i_available: bool
    ar_ii_available: bool
    m2_available: bool
    m2_eedf_available: bool
    n2_sps_available: bool
    hardware_profile_available: bool
    builtin_presets: tuple[VirtualInstrumentConfig, ...]
    saved_configs: tuple[SavedInstrumentConfigSummary, ...]
    scientific_presets: tuple[ScientificPresetDescriptor, ...] = SCIENTIFIC_PRESETS
    preset_templates: tuple[ScientificPresetTemplateDescriptor, ...] = PRESET_TEMPLATE_DESCRIPTORS
    workbench_presets: tuple[SourceWorkbenchPreset, ...] = ()
    default_source_preset_id: VirtualPhysicsMode = "n2_sps"
    grating_defaults: GratingOpticsGeometry = GratingOpticsGeometry(
        groove_density_lines_per_mm=1200.0,
        focal_length_m=0.4965,
        f_number=6.5,
        entrance_slit_um=50,
    )


class SaveInstrumentConfigRequest(StrictModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    config_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
    config: VirtualInstrumentConfig


class SaveInstrumentConfigResponse(StrictModel):
    config_id: str
    config_sha256: str
    relative_path: str
    config: VirtualInstrumentConfig


class VirtualCapabilitiesResponse(StrictModel):
    """Authoritative backend scientific capability registry & unimplemented boundary list (R2)."""

    capabilities: tuple[ModelCapabilityRecord, ...] = CAPABILITY_REGISTRY
    operator_parameter_consumption: tuple[OperatorConsumptionProfile, ...] = (
        OPERATOR_PARAMETER_CONSUMPTION_MATRIX
    )
    physical_quantities: tuple[PhysicalQuantityEntry, ...] = PHYSICAL_QUANTITY_DICTIONARY
    unimplemented_do_not_claim: tuple[str, ...] = UNIMPLEMENTED_CAPABILITIES
    coupled_cr_readiness: CoupledCRReadiness = AR_COUPLED_CR_READINESS


class VirtualCompatibilityCheckRequest(StrictModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    physics: VirtualPhysicsRequest
    instrument_enabled: bool = True
    instrument: VirtualInstrumentConfig | None = None


class ScientificCompatibilityRequest(StrictModel):
    """Authoritative V0.9.1 pre-flight compatibility check driven by ScientificModelSpec."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    scientific_spec: ScientificModelSpec
    numerical_options: NumericalSynthesisOptions | None = None
    instrument_enabled: bool = True
    instrument: VirtualInstrumentConfig | None = None


class ScientificObservationRequest(StrictModel):
    """Authoritative V0.9.1 virtual observation request driven by ScientificModelSpec or cache."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    physics_cache_id: str | None = None
    scientific_spec: ScientificModelSpec | None = None
    numerical_options: NumericalSynthesisOptions = Field(default_factory=NumericalSynthesisOptions)
    require_cached: bool = Field(default=False, strict=True)
    instrument_enabled: bool = True
    instrument: VirtualInstrumentConfig | None = None
    random_seed: int | None = Field(strict=True, default=None, ge=0, le=2**31 - 1)
    parent_run_id: str | None = None
    persistence_options: PersistenceOptions = Field(default_factory=PersistenceOptions)

    @model_validator(mode="after")
    def _require_source(self) -> ScientificObservationRequest:
        if self.physics_cache_id is None and self.scientific_spec is None:
            raise ValueError("either physics_cache_id or scientific_spec must be provided")
        if self.require_cached and self.physics_cache_id is None:
            raise ValueError("require_cached requires physics_cache_id")
        if self.parent_run_id is not None and not RUN_ID_PATTERN.fullmatch(self.parent_run_id):
            raise ValueError("parent_run_id must be a 12-hex system-issued run ID")
        return self

    def effective_spec(self) -> ScientificModelSpec | None:
        if self.scientific_spec is None:
            return None
        sampling = self.numerical_options.source_sampling_fwhm_nm
        if (
            sampling is None
            or sampling == self.scientific_spec.spectral_representation.source_sampling_fwhm_nm
        ):
            return self.scientific_spec
        rep = self.scientific_spec.spectral_representation.model_copy(
            update={"source_sampling_fwhm_nm": sampling}
        )
        return self.scientific_spec.model_copy(update={"spectral_representation": rep})


def migrate_legacy_virtual_physics_request(
    req: VirtualPhysicsRequest,
) -> ScientificSynthesisRequest:
    """Explicit lossless migration from flat VirtualPhysicsRequest to ScientificSynthesisRequest."""
    spec = req.resolve_scientific_spec()
    return ScientificSynthesisRequest(
        scientific_spec=spec,
        numerical_options=NumericalSynthesisOptions(
            source_sampling_fwhm_nm=spec.spectral_representation.source_sampling_fwhm_nm,
        ),
        persistence_options=PersistenceOptions(save_artifacts=req.save_artifacts),
    )


def migrate_legacy_virtual_observe_request(
    req: VirtualObserveRequest,
) -> ScientificObservationRequest:
    """Explicit lossless migration from VirtualObserveRequest to ScientificObservationRequest."""
    migrated_physics = (
        migrate_legacy_virtual_physics_request(req.physics) if req.physics is not None else None
    )
    return ScientificObservationRequest(
        physics_cache_id=req.physics_cache_id,
        scientific_spec=(
            migrated_physics.scientific_spec if migrated_physics is not None else None
        ),
        numerical_options=(
            migrated_physics.numerical_options
            if migrated_physics is not None
            else NumericalSynthesisOptions()
        ),
        require_cached=req.require_cached,
        instrument_enabled=req.instrument_enabled,
        instrument=req.instrument,
        random_seed=req.random_seed,
        persistence_options=PersistenceOptions(save_artifacts=req.save_artifacts),
    )


class AdaptInstrumentWindowRequest(StrictModel):
    source_min_nm: _NO_BOOL_FLOAT = Field(gt=0)
    source_max_nm: _NO_BOOL_FLOAT = Field(gt=0)
    instrument: VirtualInstrumentConfig
    source_wavelength_medium: WavelengthMedium | None = None

    def resolve(self) -> VirtualInstrumentConfig:
        if (
            self.source_wavelength_medium is not None
            and self.instrument.kind != "ideal_spectrum"
            and self.source_wavelength_medium is not self.instrument.wavelength_medium
        ):
            raise ValueError("仪器与源谱的波长介质不同，窗口适配要求介质一致")
        span = self.source_max_nm - self.source_min_nm
        margin = min(1.0, max(0.05, 0.05 * span))
        lower = self.source_min_nm + margin
        upper = self.source_max_nm - margin
        if upper <= lower:
            raise ValueError("source window is too narrow for the preset margin")
        clipped_min = max(self.instrument.band_min_nm, lower)
        clipped_max = min(self.instrument.band_max_nm, upper)
        start, stop = (clipped_min, clipped_max) if clipped_max > clipped_min else (lower, upper)
        changed = (start, stop) != (self.instrument.band_min_nm, self.instrument.band_max_nm)
        # A varying-width ILSF without explicit coordinates is anchored to the current
        # band; pin it first so moving the observation window keeps the width curve fixed.
        updated = self.instrument.with_observation_band(start, stop) if changed else self.instrument
        return VirtualInstrumentConfig.model_validate(
            {
                **updated.model_dump(),
                "mode": "parametric" if updated.mode == "calibrated" and changed else updated.mode,
            }
        )


class GratingOpticsWindowRequest(StrictModel):
    """Evaluate the established Path B operator at the midpoint of the entered source band."""

    source_min_nm: _NO_BOOL_FLOAT = Field(gt=0)
    source_max_nm: _NO_BOOL_FLOAT = Field(gt=0)
    geometry: GratingOpticsGeometry

    def resolve(self) -> GratingOpticsSpec:
        if self.source_max_nm <= self.source_min_nm:
            raise ValueError("source_max_nm must exceed source_min_nm")
        return GratingOpticsSpec.model_validate(
            {
                **self.geometry.model_dump(),
                "reference_wavelength_nm": 0.5 * (self.source_min_nm + self.source_max_nm),
            }
        )


class SourceDerivedGratingOptics(DerivedGratingOptics):
    """Derived quantities together with the exact geometry evaluated by the operator."""

    evaluated_geometry: GratingOpticsSpec


class ArchivedResultSummary(StrictModel):
    """Read-only scientific metadata recovered from an archived run result."""

    evidence_level: Literal["E2", "E3"] | None = None
    charge_residual_m3: float | None = None
    missing_physics: tuple[str, ...] = ()
    scientific_scope: str | None = None
    review_status: Literal["simulation_assumption_only", "unreviewed"] | None = None
    species_catalog_id: str | None = None


class ArchivedWorkbenchConfiguration(StrictModel):
    """Verified input values that can be restored as a fresh workbench configuration."""

    run_id: str
    run_mode: Literal["pure_physical_source", "virtual_observation"]
    scientific_spec: ScientificModelSpec
    numerical_options: NumericalSynthesisOptions
    instrument_enabled: bool | None = None
    instrument: VirtualInstrumentConfig | None = None
    random_seed: int | None = None
    result_summary: ArchivedResultSummary | None = None


class VirtualReplayVerificationResponse(StrictModel):
    """Deterministic cold-cache replay verification result for saved R5 artifacts."""

    run_id: str
    run_mode: Literal["pure_physical_source", "virtual_observation"]
    replay_matched: bool
    archived_spectrum_sha256: str
    replayed_spectrum_sha256: str
    archived_observation_sha256: str | None = None
    replayed_observation_sha256: str | None = None
    five_part_identity_matched: bool
    legacy_doppler_temperature_recovered: bool = False
    replayed_physics_cache_id: str


def _recover_archived_doppler_temperature(submitted: dict[str, Any]) -> bool:
    """Recover the pre-R8 fallback after archive integrity checks, in memory only."""
    physics = submitted.get("physics")
    if not isinstance(physics, dict) or physics.get("species_mode") not in ("ar_i", "ar_i_ar_ii"):
        return False
    spec = physics.get("scientific_spec")
    if not isinstance(spec, dict):
        return False
    radiation = spec.get("radiation_structure")
    if not isinstance(radiation, dict) or radiation.get("gas_temperature_K") is not None:
        return False
    if radiation.get("broadening_mode", "doppler_gas_temperature") != "doppler_gas_temperature":
        return False
    radiation["gas_temperature_K"] = physics.get("gas_temperature_K", 600.0)
    return True


def _preview_indices(size: int, *arrays: NDArray[np.float64]) -> NDArray[np.intp]:
    if size <= 2048:
        return np.arange(size, dtype=np.intp)
    edges = np.linspace(0, size - 1, 512, dtype=np.intp)
    picked: list[int] = [0, size - 1]
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        if hi > lo:
            for arr in arrays:
                seg = arr[lo:hi]
                picked.append(int(lo + np.argmax(seg)))
                picked.append(int(lo + np.argmin(seg)))
    return np.unique(np.asarray(picked, dtype=np.intp))


def _sha256_spectrum(spec: SpectrumV2) -> str:
    h = hashlib.sha256()
    h.update(spec.grid.wavelength_medium.value.encode("utf-8"))
    h.update(np.ascontiguousarray(spec.wavelength_m, dtype="<f8").tobytes())
    h.update(np.ascontiguousarray(spec.spectral_density, dtype="<f8").tobytes())
    return "sha256:" + h.hexdigest()


def _entry_evidence_level(entry: _CachedPhysicsEntry) -> Literal["E2", "E3"]:
    if entry.species_mode == "species_general":
        return entry.evidence_level
    record = CAPABILITY_BY_PRESET.get(entry.species_mode)
    if record is not None:
        return record.evidence_level
    return entry.evidence_level


def _entry_identity(entry: _CachedPhysicsEntry) -> VirtualSourceIdentity:
    spec = entry.resolved_spec()
    fields: dict[str, Any] = spec.active_physical_state_payload()
    if isinstance(spec.population_model, BoltzmannUpperColumnPopulationSpec):
        fields["normalization_line_window_nm"] = [
            spec.spectral_representation.source_min_nm,
            spec.spectral_representation.source_max_nm,
        ]
    pop_dump = fields.get("population_model")
    if isinstance(pop_dump, dict) and isinstance(pop_dump.get("eedf_distribution"), dict):
        pop_dump["eedf_distribution"] = {
            k: v for k, v in pop_dump["eedf_distribution"].items() if k != "description"
        }
    numerical: dict[str, Any] = {
        "wavelength_medium": spec.spectral_representation.wavelength_medium.value,
        "source_min_nm": spec.spectral_representation.source_min_nm,
        "source_max_nm": spec.spectral_representation.source_max_nm,
        "source_sampling_fwhm_nm": spec.spectral_representation.source_sampling_fwhm_nm,
    }
    if entry.numerical_options.source_grid_points is not None:
        numerical["source_grid_points"] = entry.numerical_options.source_grid_points
    if entry.transient_preview is not None:
        if isinstance(pop_dump, dict):
            numerical["transient_method"] = pop_dump.pop("method", entry.transient_preview.method)
        numerical["trajectory_sha256"] = entry.transient_preview.trajectory_sha256
    return source_identity(
        model=entry.species_mode,
        physical_parameters=fields,
        source_sha256=entry.source_sha256_by_role or {},
        numerical_settings=numerical,
        spectra={
            "intrinsic": entry.intrinsic,
            "emergent": entry.emergent,
            **(entry.species_spectra or {}),
        },
    )


def _five_part_for_entry(
    entry: _CachedPhysicsEntry,
    *,
    code_sha256: str,
    observation_sha256: str | None,
) -> FivePartRunIdentity:
    spec = entry.resolved_spec()
    return build_five_part_identity(
        spec,
        source_sha256_by_role=entry.source_sha256_by_role or {},
        code_sha256=code_sha256,
        trajectory_sha256=(
            entry.transient_preview.trajectory_sha256
            if entry.transient_preview is not None
            else None
        ),
        observation_sha256=observation_sha256,
    )


def _spectrum_curves(
    wavelength_m: NDArray[np.float64],
    intrinsic: NDArray[np.float64],
    emergent: NDArray[np.float64],
    *,
    convolved: NDArray[np.float64] | None = None,
    species: dict[str, SpectrumV2] | None = None,
) -> VirtualSpectrumCurves:
    components = {name: spec.spectral_density for name, spec in (species or {}).items()}
    arrays = [intrinsic, emergent, *components.values()]
    if convolved is not None:
        arrays.append(convolved)
    idx = _preview_indices(int(wavelength_m.size), *arrays)
    return VirtualSpectrumCurves(
        wavelength_nm=(wavelength_m[idx] / _NM).tolist(),
        intrinsic_W_m2_sr_nm=(intrinsic[idx] * _NM).tolist(),
        emergent_W_m2_sr_nm=(emergent[idx] * _NM).tolist(),
        convolved_W_m2_sr_nm=(None if convolved is None else (convolved[idx] * _NM).tolist()),
        full_point_count=int(wavelength_m.size),
        species_W_m2_sr_nm={
            name: (values[idx] * _NM).tolist() for name, values in components.items()
        },
    )


def _bounded_n2_grid_from_rep(
    rep: SpectralRepresentationSpec,
    *,
    sigma_nm: float | None = None,
) -> NDArray[np.float64]:
    spacing_nm = min(rep.source_sampling_fwhm_nm / 6.0, 0.005)
    if sigma_nm is not None:
        spacing_nm = min(spacing_nm, sigma_nm / 3.0)
    size = max(int(np.ceil((rep.source_max_nm - rep.source_min_nm) / spacing_nm)) + 1, 200)
    if size > 80_000:
        raise SimulatorInvalidRequestError("N₂ 源谱采样点数超过工作台预算（> 80000）")
    return np.linspace(rep.source_min_nm * _NM, rep.source_max_nm * _NM, size)


def _bounded_n2_grid(
    req: VirtualPhysicsRequest,
    *,
    sigma_nm: float | None = None,
) -> NDArray[np.float64]:
    """Compatibility helper forwarding legacy flat request to _bounded_n2_grid_from_rep."""
    return _bounded_n2_grid_from_rep(
        req.resolve_scientific_spec().spectral_representation,
        sigma_nm=sigma_nm,
    )


def _broadband_summary_from_result(
    params: BroadbandForwardParameters, result: BroadbandSourceResult
) -> BroadbandRadiationSummary:
    return BroadbandRadiationSummary(
        broadening_mode=params.broadening_mode,
        self_absorption_mode=params.self_absorption_mode,
        include_continuum=params.include_continuum,
        equivalent_pressure_Pa=result.assumptions.pressure_Pa,
        max_natural_hwhm_pm=result.assumptions.maximum_natural_hwhm_pm,
        max_vdw_hwhm_pm=result.assumptions.maximum_vdw_hwhm_pm,
        max_stark_hwhm_pm=result.assumptions.maximum_stark_hwhm_pm,
        stark_model=result.assumptions.stark_model,
        max_line_center_optical_depth=result.lines.maximum_center_optical_depth,
        optically_thick_line_count=result.lines.optically_thick_count,
        transmission_ratio=result.radiance.transmission_ratio,
        continuum_total_W_m2_sr=result.radiance.continuum_total_W_m2_sr,
        free_free_W_m2_sr=result.radiance.free_free_W_m2_sr,
        free_bound_W_m2_sr=result.radiance.free_bound_W_m2_sr,
    )


def _argon_inventory_summary(
    population: BoltzmannNeutralGasPopulationSpec,
    electron_density_m3: float | None,
) -> ArgonChargeInventorySummary:
    inventory, violations = inventory_for_population(population, electron_density_m3)
    if violations:
        raise ValueError("；".join(violations))
    return ArgonChargeInventorySummary(
        ar_ii_abundance_parameterization=inventory.ar_ii_abundance_parameterization,
        ar_ii_excitation_temperature_eV=inventory.ar_ii_excitation_temperature_eV,
        charge_balance_mode=inventory.charge_balance_mode,
        quasineutral_enforced=inventory.quasineutral_enforced,
        argon_density_m3=inventory.argon_density_m3,
        ion_density_m3=inventory.ion_density_m3,
        total_argon_density_m3=inventory.total_argon_density_m3,
        declared_total_argon_density_m3=inventory.declared_total_argon_density_m3,
        required_electron_density_m3=inventory.required_electron_density_m3,
        input_electron_density_m3=inventory.input_electron_density_m3,
        argon_nuclei_residual_m3=inventory.argon_nuclei_residual_m3,
        charge_number_residual_m3=inventory.charge_number_residual_m3,
        nuclei_consistent=inventory.nuclei_consistent,
        quasineutral_consistent=inventory.quasineutral_consistent,
        consistent=inventory.consistent,
    )


def _n2_applicability(
    config: VirtualInstrumentConfig,
    capability: InstrumentCapabilityLevel,
) -> tuple[str, ...]:
    omitted = "Hund case (b) 省略三重态精细结构。"
    if capability == "ideal_physical_only":
        return (omitted + "可用三重态参考谱对照理想源谱。",)
    if config.kind == "scanning_monochromator":
        return (omitted + "矩形通带宽度不可直接套用 Gaussian 0.25 nm 的数值验证边界。",)
    start = config.ilsf_fwhm_nm.value
    assert start is not None
    end = config.ilsf_fwhm_end_nm.value if config.ilsf_fwhm_end_nm is not None else start
    assert end is not None
    if min(start, end) < 0.25:
        return (omitted + "最小仪器 FWHM 小于 0.25 nm，建议用三重态参考谱核对混线及转动温度。",)
    if config.ilsf_lorentz_fraction.value != 0.0 or start != end:
        return (omitted + "0.25 nm 的既有证据限于固定 Gaussian 线型。",)
    return (omitted + "既有固定 Gaussian 对照限于 650 K 的 (0,0) 带及 0.25、0.50 nm。",)


class VirtualLabService:
    """Thread-safe companion service for V08-D unified virtual instrument lab."""

    def __init__(
        self,
        source_root: Path,
        runs_root: Path,
        *,
        m2_repo: M2PublicSourceRepository | None = None,
    ) -> None:
        self.source_root = source_root
        self.runs_root = runs_root
        self.configs_root = runs_root / "virtual_instruments"
        self._artifacts = VirtualLabRunStore(runs_root / "virtual_lab")
        self._lock = RLock()
        self._cache: OrderedDict[str, _CachedPhysicsEntry] = OrderedDict()
        self._archived_source_runs: dict[str, str] = {}
        self._m2_repo = m2_repo or M2PublicSourceRepository.for_project_root(source_root)
        self._transient_engine = TransientArSourceEngine(self._m2_repo)
        self._dispatcher = self._build_dispatcher()

    def _build_dispatcher(self) -> ScientificTaskDispatcher[_CachedPhysicsEntry]:
        dispatcher: ScientificTaskDispatcher[_CachedPhysicsEntry] = ScientificTaskDispatcher()
        dispatcher.register("ar_boltzmann_broadband", self._op_ar_boltzmann_broadband)
        dispatcher.register("m2_cr_steady_maxwellian", self._op_m2_cr_maxwellian)
        dispatcher.register("m2_cr_steady_eedf", self._op_m2_cr_eedf)
        dispatcher.register("n2_sps_hund_b", self._op_n2_sps_hund_b)
        dispatcher.register("n2_sps_triplet_reference", self._op_n2_sps_triplet_reference)
        dispatcher.register("ar_n2_independent_superposition", self._op_ar_n2_superposition)
        dispatcher.register("transient_ar_i_stiff_cr", self._op_transient_ar_i)
        dispatcher.register("species_general_independent", self._op_species_general_independent)
        return dispatcher

    @property
    def dispatcher(self) -> ScientificTaskDispatcher[_CachedPhysicsEntry]:
        return self._dispatcher

    def _manifest_path(self, species: str) -> Path:
        return self.source_root / "data" / "manifests" / _SOURCE_MANIFESTS[species]

    def _species_available(self, species: str) -> bool:
        try:
            src = load_nist_line_source(self._manifest_path(species), self.source_root, species)
            return src.snapshot is not None
        except (FileNotFoundError, ValueError, OSError):
            return False

    def _config_file(self, config_id: str, *, create_dir: bool = False) -> Path:
        if not _SAFE_CONFIG_ID_RE.fullmatch(config_id):
            raise SimulatorInvalidRequestError("配置 ID 仅允许字母、数字、点、下划线和连字符")
        try:
            reject_linked_path(self.runs_root)
            reject_linked_path(self.configs_root)
        except ValueError as err:
            raise SimulatorInvalidRequestError("配置根目录不可使用符号链接") from err
        if create_dir:
            try:
                self.configs_root.mkdir(parents=True, exist_ok=True)
            except OSError as err:
                raise SimulatorUnavailableError(
                    f"无法创建仪器配置目录：{sanitize_paths(str(err))}"
                ) from err
        target = self.configs_root / f"{config_id}.json"
        try:
            reject_linked_path(target)
        except ValueError as err:
            raise SimulatorInvalidRequestError("配置路径不可使用符号链接") from err
        if not target.resolve().is_relative_to(self.configs_root.resolve()):
            raise SimulatorInvalidRequestError("配置路径超出受管根目录")
        return target

    def presets(self) -> VirtualLabPresetsResponse:
        hw_candidate = self.source_root / _HARDWARE_PROFILE_REL
        hw_path = hw_candidate if hw_candidate.is_file() else None
        builtins = builtin_virtual_instrument_presets(hardware_profile_yaml=hw_path)
        saved: list[SavedInstrumentConfigSummary] = []
        if self.configs_root.is_dir():
            try:
                reject_linked_path(self.configs_root)
                for path in sorted(self.configs_root.glob("*.json")):
                    try:
                        reject_linked_path(path)
                        cfg = VirtualInstrumentConfig.model_validate_json(
                            path.read_text(encoding="utf-8")
                        )
                        saved.append(
                            SavedInstrumentConfigSummary(
                                config_id=path.stem,
                                label=cfg.label,
                                mode=cfg.mode,
                                kind=cfg.kind,
                                config_sha256=cfg.config_sha256,
                                relative_path=display_path(path),
                            )
                        )
                    except (ValueError, OSError):
                        continue
            except ValueError:
                pass
        m2_available, m2_eedf_available = self._m2_repo.source_availability()
        ar_i_available = self._species_available("Ar I")
        ar_ii_available = self._species_available("Ar II")
        n2_available = (self.source_root / _N2_CATALOG_REL).is_file()
        uv_windows = ((332.0, 383.0), (334.0, 381.0))
        ar_windows = ((740.0, 820.0), (745.0, 815.0))
        workbench = {
            "ar_i": (ar_i_available, ar_windows),
            "ar_i_ar_ii": (ar_i_available and ar_ii_available, ((400.0, 500.0), (405.0, 495.0))),
            "n2_sps": (n2_available, uv_windows),
            "n2_triplet": (n2_available, uv_windows),
            "ar_n2": (n2_available, uv_windows),
            "m2_cr": (m2_available, ar_windows),
            "m2_eedf": (m2_eedf_available, ar_windows),
            "transient_ar_i": (m2_available, ((744.0, 756.0), (748.0, 754.0))),
            "species_general": (False, ((350.0, 750.0), (400.0, 700.0))),
        }
        return VirtualLabPresetsResponse(
            ar_i_available=ar_i_available,
            ar_ii_available=ar_ii_available,
            m2_available=m2_available,
            m2_eedf_available=m2_eedf_available,
            n2_sps_available=n2_available,
            hardware_profile_available=hw_path is not None,
            builtin_presets=builtins,
            saved_configs=tuple(saved),
            workbench_presets=tuple(
                SourceWorkbenchPreset(
                    preset_id=descriptor.preset_id,
                    available=workbench[descriptor.preset_id][0],
                    source_window_nm=workbench[descriptor.preset_id][1][0],
                    instrument_window_nm=workbench[descriptor.preset_id][1][1],
                    sweep_parameter=SWEEP_AXIS_BY_MODEL.get(descriptor.preset_id),
                    default_instrument_id=(
                        "iccd-gated-v08"
                        if descriptor.temporal_regime == "transient"
                        else "array-standard-v08"
                    ),
                )
                for descriptor in SCIENTIFIC_PRESETS
            ),
        )

    def capabilities(self) -> VirtualCapabilitiesResponse:
        """Return authoritative backend scientific capability registry (G-R2)."""
        return VirtualCapabilitiesResponse()

    def _load_air_nist_snapshot(
        self,
        species: str,
        *,
        require_observed_wavelength: bool = False,
    ) -> tuple[AtomicSnapshot, str, str]:
        """Load and SHA-256 verify the local 200-1100 nm AIR NIST ASD export."""
        manifest_rel, raw_rel = _AIR_NIST_SOURCES[species]
        manifest_path = self.source_root / manifest_rel
        raw_path = self.source_root / raw_rel
        if not manifest_path.is_file() or not raw_path.is_file():
            raise FileNotFoundError(f"missing {species} AIR NIST manifest or raw export")
        manifest_data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest_data, dict):
            raise ValueError(f"invalid {species} NIST manifest")
        expected_sha = str(manifest_data.get("sha256", "")).strip()
        actual_sha = file_sha256(raw_path)
        if expected_sha and not expected_sha.startswith("sha256:"):
            expected_sha = f"sha256:{expected_sha}"
        if expected_sha and actual_sha != expected_sha:
            raise ValueError(f"{species} raw NIST export SHA-256 mismatch")
        access_raw = manifest_data.get("access_date")
        access_dt = (
            access_raw
            if isinstance(access_raw, date)
            else date.fromisoformat(str(access_raw or "2026-12-07"))
        )
        source_version = str(manifest_data.get("source_version", "5.12"))
        snapshot = snapshot_from_nist_asd_tsv(
            raw_path,
            wavelength_min_nm=200.0,
            wavelength_max_nm=1100.0,
            access_date=access_dt,
            source_version=source_version,
            require_observed_wavelength=require_observed_wavelength,
            expected_sha256=expected_sha or None,
            species=species,
        )
        return snapshot, file_sha256(manifest_path), actual_sha

    def build_preset_spec(self, template_id: PresetTemplateId) -> ScientificModelSpec:
        """Authoritative preset template factory returning a validated ScientificModelSpec."""
        if template_id not in PRESET_TEMPLATE_BY_ID:
            raise SimulatorInvalidRequestError(f"未知的科研预设模板：{template_id}")
        return build_preset_scientific_spec(template_id)

    def check_spec_compatibility(
        self,
        req: ScientificCompatibilityRequest,
        *,
        replaying_archive: bool = False,
    ) -> DomainIntersectionResult:
        """Authoritative V0.9.1 pre-flight domain intersection directly from ScientificModelSpec."""
        instrument = req.instrument if req.instrument_enabled else None
        numerical = req.numerical_options or NumericalSynthesisOptions()
        spec = ScientificSynthesisRequest(
            scientific_spec=req.scientific_spec,
            numerical_options=numerical,
        ).effective_spec()
        return evaluate_scientific_compatibility(
            spec,
            instrument,
            numerical_options=req.numerical_options,
            replaying_archive=replaying_archive,
        )

    def check_compatibility(
        self, req: VirtualCompatibilityCheckRequest
    ) -> DomainIntersectionResult:
        """Legacy compatibility check delegating to authoritative check_spec_compatibility."""
        return self.check_spec_compatibility(
            ScientificCompatibilityRequest(
                scientific_spec=req.physics.resolve_scientific_spec(),
                instrument_enabled=req.instrument_enabled,
                instrument=req.instrument,
            )
        )

    def synthesize_steady_source(
        self,
        request: VirtualPhysicsRequest,
    ) -> tuple[SpectrumV2, dict[str, str]]:
        """Execute the same instrument-free source transaction used by the single-run route."""
        migrated = migrate_legacy_virtual_physics_request(request)
        return self.synthesize_steady_spec(migrated.effective_spec(), migrated.numerical_options)

    def synthesize_steady_spec(
        self,
        spec: ScientificModelSpec,
        numerical: NumericalSynthesisOptions | None = None,
    ) -> tuple[SpectrumV2, dict[str, str]]:
        """Execute steady-state instrument-free synthesis directly from ScientificModelSpec."""
        if spec.temporal_regime != "steady_state":
            raise SimulatorInvalidRequestError("a steady batch requires a steady-state source")
        request = ScientificSynthesisRequest(
            scientific_spec=spec,
            numerical_options=numerical or NumericalSynthesisOptions(),
        )
        entry = self._synthesize_spec_entry(request.effective_spec(), request.numerical_options)
        return entry.emergent, entry.source_sha256_by_role or {}

    def _synthesize_entry(self, req: VirtualPhysicsRequest) -> _CachedPhysicsEntry:
        migrated = migrate_legacy_virtual_physics_request(req)
        return self._synthesize_spec_entry(
            migrated.effective_spec(),
            migrated.numerical_options,
            legacy_request=req,
        )

    def _synthesize_spec_entry(
        self,
        spec: ScientificModelSpec,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        try:
            return self._dispatcher.dispatch(
                spec,
                numerical,
                numerical_options=numerical,
                legacy_request=legacy_request,
            )
        except ScientificModelValidationError as err:
            raise SimulatorInvalidRequestError(str(err)) from err

    def _op_ar_n2_superposition(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        spec = ctx.spec
        mode = spec.inferred_preset_id()
        rep = spec.spectral_representation
        rad = spec.radiation_structure
        pop = spec.population_model
        assert isinstance(pop, PrescribedArN2SuperpositionSpec)
        medium = rep.wavelength_medium
        n2_sigma_m = float(rad.gaussian_sigma_m or 0.012e-9)
        ar_sigma_m = float(pop.ar_gaussian_sigma_m or n2_sigma_m)
        n2_path = self.source_root / _N2_CATALOG_REL
        if not n2_path.is_file():
            raise SimulatorUnavailableError("缺少 N2 SPS 常数配置文件")
        try:
            mixed = synthesize_ar_n2_independent_source(
                n2_path,
                n2_rotational_temperature_K=pop.n2_rotational_temperature_K,
                n2_upper_v0_column_density_m2=pop.n2_upper_v0_column_density_m2,
                ar_blend_population_m3=pop.ar_blend_upper_density_m3,
                ar_isolated_population_m3=pop.ar_isolated_upper_density_m3,
                grid_m=_bounded_n2_grid_from_rep(
                    rep,
                    sigma_nm=min(ar_sigma_m, n2_sigma_m) / _NM,
                ),
                medium=medium,
                line_of_sight_m=pop.line_of_sight_m,
                ar_sigma_m=ar_sigma_m,
                n2_sigma_m=n2_sigma_m,
                lorentz_hwhm_m=rad.lorentz_hwhm_m,
                band_ids=rad.n2_band_ids,
                max_rotational_quantum=rad.max_rotational_quantum,
                n2_use_triplet_reference=(rad.molecular_coupling == "exact_3pi_triplet_reference"),
            )
        except ValueError as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
        return _CachedPhysicsEntry(
            cache_id=uuid.uuid4().hex[:12],
            request=legacy_request,
            scientific_spec=spec,
            numerical_options=numerical,
            species_mode=mode,
            intrinsic=mixed.combined_spectrum_v2,
            emergent=mixed.combined_spectrum_v2,
            spectrum_sha256=_sha256_spectrum(mixed.combined_spectrum_v2),
            line_counts={},
            scientific_scope="光学薄 Ar I 与 N₂ SPS 独立布居叠加。Ar I 为两条合成示例线。",
            review_status="simulation_assumption_only",
            source_sha256_by_role=mixed.species_provenance,
            species_spectra={
                "Ar I": mixed.ar_i_spectrum_v2,
                "N₂ SPS": mixed.n2_sps_spectrum_v2,
            },
            coupling_regime=mixed.coupling_regime,
            n2_coupling_model=mixed.n2_coupling_model,
            missing_physics=mixed.missing_physics,
        )

    def _op_species_general_independent(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        from arspectwin.simulate.species_forward import (
            synthesize_species_independent_spectrum,
        )

        try:
            result = synthesize_species_independent_spectrum(ctx.spec, numerical)
        except ValueError as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
        return _CachedPhysicsEntry(
            cache_id=uuid.uuid4().hex[:12],
            request=legacy_request,
            scientific_spec=ctx.spec,
            numerical_options=numerical,
            species_mode="species_general",
            intrinsic=result.intrinsic_spectrum,
            emergent=result.emergent_spectrum,
            spectrum_sha256=_sha256_spectrum(result.emergent_spectrum),
            line_counts=result.line_counts,
            scientific_scope=(
                "物种目录驱动的给定布居独立叠加（非自洽动力学）；"
                + (
                    "仅合成 E3 正演架构验证，不宣称真实等离子体诊断或 E4–E6。"
                    if result.evidence_level == "E3"
                    else "已准入来源数据 E2 正演；仍非实验验证或 E4–E6。"
                )
            ),
            review_status="simulation_assumption_only",
            source_sha256_by_role=result.source_sha256_by_role,
            species_spectra=result.species_spectra,
            coupling_regime=ctx.spec.species_composition.coupling_regime,
            missing_physics=result.explicit_limitations,
            charge_residual_m3=result.charge_residual_m3,
            evidence_level=result.evidence_level,
        )

    def _op_transient_ar_i(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        return self._synthesize_transient_spec_entry(
            ctx.spec,
            numerical,
            legacy_request=legacy_request,
        )

    def _op_m2_cr_maxwellian(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        pop = ctx.spec.population_model
        assert isinstance(pop, ReducedCRSteadyPopulationSpec)
        assert pop.electron_temperature_eV is not None
        conditions = M2MaxwellianSourceConditions(
            electron_temperature_eV=pop.electron_temperature_eV,
            electron_density_m3=pop.electron_density_m3,
            neutral_argon_density_m3=pop.neutral_argon_density_m3,
            beta_1s4=pop.beta_1s4,
            beta_1s2=pop.beta_1s2,
            onset_policy=pop.onset_policy or "zero_onset",
        )
        return self._finalize_m2_steady_entry(
            ctx.spec,
            numerical,
            conditions,
            legacy_request=legacy_request,
        )

    def _op_m2_cr_eedf(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        pop = ctx.spec.population_model
        assert isinstance(pop, ReducedCRSteadyPopulationSpec)
        if pop.eedf_distribution is None:
            raise SimulatorInvalidRequestError(
                "tabulated_eedf 稳态 CR 需要显式提供 eedf_distribution"
            )
        if pop.energy_gap_convention is None:
            raise SimulatorInvalidRequestError(
                "tabulated_eedf 稳态 CR 需要显式提供 energy_gap_convention"
            )
        conditions = M2EEDFCRRequest(
            energy_eV=list(pop.eedf_distribution.energy_eV),
            probability_per_eV=list(pop.eedf_distribution.probability_per_eV),
            omitted_probability=pop.eedf_distribution.omitted_probability,
            description=pop.eedf_distribution.description,
            energy_gap_convention=pop.energy_gap_convention,
            electron_density_m3=pop.electron_density_m3,
            neutral_argon_density_m3=pop.neutral_argon_density_m3,
            beta_1s4=pop.beta_1s4,
            beta_1s2=pop.beta_1s2,
        )
        return self._finalize_m2_steady_entry(
            ctx.spec,
            numerical,
            conditions,
            legacy_request=legacy_request,
        )

    def _finalize_m2_steady_entry(
        self,
        spec: ScientificModelSpec,
        numerical: NumericalSynthesisOptions,
        conditions: M2MaxwellianSourceConditions | M2EEDFCRRequest,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        mode = spec.inferred_preset_id()
        rep = spec.spectral_representation
        rad = spec.radiation_structure
        pop = spec.population_model
        assert isinstance(pop, ReducedCRSteadyPopulationSpec)
        sigma_pm = float((rad.gaussian_sigma_m or 20.0e-12) * 1e12)
        lorentz_pm = float(rad.lorentz_hwhm_m * 1e12)
        photon_conv = PhotonEnergyConvention(rad.photon_energy_convention)
        grid_points = numerical.source_grid_points or 2001
        try:
            if isinstance(conditions, M2EEDFCRRequest):
                distribution = EnergyProbabilityDensity(
                    tuple(conditions.energy_eV),
                    tuple(conditions.probability_per_eV),
                    conditions.omitted_probability,
                    conditions.description,
                )
                scene: Any = self._m2_repo.synthesize_eedf_source(
                    distribution=distribution,
                    energy_gap_convention=conditions.energy_gap_convention,
                    electron_density_m3=conditions.electron_density_m3,
                    neutral_argon_density_m3=conditions.neutral_argon_density_m3,
                    beta_1s4=conditions.beta_1s4,
                    beta_1s2=conditions.beta_1s2,
                    source_bounds_m=(rep.source_min_nm * _NM, rep.source_max_nm * _NM),
                    sampling_fwhm_m=rep.source_sampling_fwhm_nm * _NM,
                    line_of_sight_m=pop.line_of_sight_m,
                    gaussian_sigma_pm=sigma_pm,
                    lorentz_hwhm_pm=lorentz_pm,
                    wavelength_medium=rep.wavelength_medium,
                    photon_energy_convention=photon_conv,
                    source_grid_points=grid_points,
                )
            else:
                scene = self._m2_repo.synthesize_maxwellian_source(
                    electron_temperature_eV=conditions.electron_temperature_eV,
                    electron_density_m3=conditions.electron_density_m3,
                    neutral_argon_density_m3=conditions.neutral_argon_density_m3,
                    beta_1s4=conditions.beta_1s4,
                    beta_1s2=conditions.beta_1s2,
                    onset_policy=conditions.onset_policy,
                    source_bounds_m=(rep.source_min_nm * _NM, rep.source_max_nm * _NM),
                    sampling_fwhm_m=rep.source_sampling_fwhm_nm * _NM,
                    line_of_sight_m=pop.line_of_sight_m,
                    gaussian_sigma_pm=sigma_pm,
                    lorentz_hwhm_pm=lorentz_pm,
                    wavelength_medium=rep.wavelength_medium,
                    photon_energy_convention=photon_conv,
                    source_grid_points=grid_points,
                )
        except M2PublicSourceUnavailableError as err:
            raise SimulatorUnavailableError(sanitize_paths(str(err))) from err
        except ValueError as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
        native = scene.native
        if isinstance(native, M2SourceResult):
            col_err = float(native.max_column_conservation_error)
            state_ids = native.network.system.state_ids
            pop_vals = native.solution.population_m3
            rel_res = float(native.solution.relative_residual)
            cond_num = float(native.solution.condition_number)
        else:
            eedf_sol = native.solution
            col_err = float(eedf_sol.network.column_conservation_error)
            state_ids = eedf_sol.network.system.state_ids
            pop_vals = eedf_sol.population.population_m3
            rel_res = float(eedf_sol.population.relative_residual)
            cond_num = float(eedf_sol.population.condition_number)
        kinetics_diag = KineticsDiagnosticsSummary(
            model=pop.eedf_model,
            state_count=len(state_ids),
            column_conservation_error=col_err,
            relative_residual=rel_res,
            condition_number=cond_num,
            population_by_state_m3={
                sid: float(val) for sid, val in zip(state_ids, pop_vals, strict=True)
            },
        )
        return _CachedPhysicsEntry(
            cache_id=scene.synthesis_spec.run_id,
            request=legacy_request,
            scientific_spec=spec,
            numerical_options=numerical,
            species_mode=mode,
            intrinsic=scene.intrinsic,
            emergent=scene.emergent,
            spectrum_sha256=_sha256_spectrum(scene.emergent),
            line_counts={"Ar I CR": len(scene.native.intrinsic.transition_ids)},
            scientific_scope=(
                "Ar I 15 态光学薄 CR，非 Maxwellian EEDF 逆向速率未审核。"
                if mode == "m2_eedf"
                else "Ar I 15 态 Maxwellian 碰撞辐射平衡与光学薄线谱。"
            ),
            review_status=scene.capabilities.review_status,
            source_sha256_by_role={x.role: x.sha256 for x in scene.synthesis_spec.sources},
            kinetics_diagnostics=kinetics_diag,
        )

    def _op_n2_sps_hund_b(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        spec = ctx.spec
        rep = spec.spectral_representation
        rad = spec.radiation_structure
        pop = spec.population_model
        assert isinstance(pop, MolecularRotationalBoltzmannSpec)
        n2_path = self.source_root / _N2_CATALOG_REL
        if not n2_path.is_file():
            raise SimulatorUnavailableError(
                "缺少 N2 SPS 常数配置 configs/models/n2_sps_v0_minimal_v0.1.0.yaml"
            )
        catalog, catalog_sha = load_n2_sps_catalog(n2_path)
        sigma_m = float(rad.gaussian_sigma_m or 0.012e-9)
        grid_m = _bounded_n2_grid_from_rep(rep, sigma_nm=None)
        try:
            sps_kwargs: dict[str, Any] = {
                "rotational_temperature_K": pop.rotational_temperature_K,
                "upper_v0_column_density_m2": pop.upper_v0_column_density_m2,
                "wavelength_m": grid_m,
                "wavelength_medium": rep.wavelength_medium,
                "gaussian_sigma_m": sigma_m,
                "lorentz_hwhm_m": rad.lorentz_hwhm_m,
                "band_ids": rad.n2_band_ids,
                "catalog_sha256": catalog_sha,
            }
            if rad.max_rotational_quantum is not None:
                sps_kwargs["max_n_upper"] = rad.max_rotational_quantum
            res = synthesize_n2_sps_spectrum(catalog, **sps_kwargs)
        except ValueError as error:
            raise SimulatorInvalidRequestError(f"N₂ SPS 源谱：{error}") from error
        return _CachedPhysicsEntry(
            cache_id=uuid.uuid4().hex[:12],
            request=legacy_request,
            scientific_spec=spec,
            numerical_options=numerical,
            species_mode=spec.inferred_preset_id(),
            intrinsic=res.spectrum_v2,
            emergent=res.spectrum_v2,
            spectrum_sha256=_sha256_spectrum(res.spectrum_v2),
            line_counts={"N2 SPS (v'=0)": len(res.lines)},
            scientific_scope="N₂ SPS v'=0 Hund case (b) 光学薄合成谱，使用自旋求和线强。",
            source_sha256_by_role={"n2_sps_catalog": catalog_sha},
        )

    def _op_n2_sps_triplet_reference(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        spec = ctx.spec
        rep = spec.spectral_representation
        rad = spec.radiation_structure
        pop = spec.population_model
        assert isinstance(pop, MolecularRotationalBoltzmannSpec)
        n2_path = self.source_root / _N2_CATALOG_REL
        if not n2_path.is_file():
            raise SimulatorUnavailableError(
                "缺少 N2 SPS 常数配置 configs/models/n2_sps_v0_minimal_v0.1.0.yaml"
            )
        catalog, catalog_sha = load_n2_sps_catalog(n2_path)
        sigma_m = float(rad.gaussian_sigma_m or 0.012e-9)
        grid_m = _bounded_n2_grid_from_rep(rep, sigma_nm=sigma_m / _NM)
        try:
            res = synthesize_n2_sps_triplet_reference(
                catalog,
                rotational_temperature_K=pop.rotational_temperature_K,
                upper_v0_column_density_m2=pop.upper_v0_column_density_m2,
                wavelength_m=grid_m,
                wavelength_medium=rep.wavelength_medium,
                gaussian_sigma_m=sigma_m,
                lorentz_hwhm_m=rad.lorentz_hwhm_m,
                band_ids=rad.n2_band_ids,
                max_j_upper=rad.max_rotational_quantum or 100,
            )
        except ValueError as error:
            raise SimulatorInvalidRequestError(f"N₂ 三重态源谱：{error}") from error
        return _CachedPhysicsEntry(
            cache_id=uuid.uuid4().hex[:12],
            request=legacy_request,
            scientific_spec=spec,
            numerical_options=numerical,
            species_mode=spec.inferred_preset_id(),
            intrinsic=res.spectrum_v2,
            emergent=res.spectrum_v2,
            spectrum_sha256=_sha256_spectrum(res.spectrum_v2),
            line_counts={"N2 SPS triplet (v'=0)": len(res.lines)},
            scientific_scope="N₂ SPS v'=0 中间耦合三重态参考谱，包含精细结构，证据 E2。",
            source_sha256_by_role={"n2_sps_catalog": catalog_sha},
        )

    def _op_ar_boltzmann_broadband(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        spec = ctx.spec
        mode = spec.inferred_preset_id()
        rep = spec.spectral_representation
        rad = spec.radiation_structure
        pop = spec.population_model
        medium = rep.wavelength_medium
        # Ar I or Ar I + Ar II Boltzmann broadband source (optically thin OR uniform slab A1/A2/A3,
        # supporting both VACUUM and AIR wavelength media via ScientificModelSpec).
        include_ar_ii = "Ar II" in spec.species_composition.species
        transfer = spec.transfer_model
        gas_temp_k = rad.gas_temperature_K
        if rad.broadening_mode in ("doppler_gas_temperature", "physical_plasma") and (
            gas_temp_k is None
        ):
            raise SimulatorInvalidRequestError(f"{rad.broadening_mode} 需要显式 gas_temperature_K")

        los_m = (
            pop.line_of_sight_m
            if isinstance(pop, BoltzmannNeutralGasPopulationSpec)
            else (transfer.line_of_sight_m or 0.05)
        )
        common_broadband: dict[str, Any] = {
            "wavelength_min_nm": rep.source_min_nm,
            "wavelength_max_nm": rep.source_max_nm,
            "broadening_mode": rad.broadening_mode,
            "gas_temperature_K": gas_temp_k if gas_temp_k is not None else 400.0,
            "electron_density_m3": (
                rad.electron_density_m3 if rad.electron_density_m3 is not None else 0.0
            ),
            "electron_temperature_eV": (
                rad.electron_temperature_eV if rad.electron_temperature_eV is not None else 2.5
            ),
            "include_natural_broadening": rad.include_natural_broadening,
            "include_vdw_broadening": rad.include_vdw_broadening,
            "include_stark_broadening": rad.include_stark_broadening,
            "intrinsic_gaussian_sigma_pm": (
                float(rad.gaussian_sigma_m * 1e12) if rad.gaussian_sigma_m is not None else 20.0
            ),
            "intrinsic_lorentz_hwhm_pm": float(rad.lorentz_hwhm_m * 1e12),
            "self_absorption_mode": transfer.self_absorption_mode,
            "metastable_4s_density_m3": (
                transfer.metastable_4s_density_m3
                if transfer.metastable_4s_density_m3 is not None
                else 0.0
            ),
            "include_ar_ii": include_ar_ii,
            "include_continuum": rad.include_continuum,
            "include_free_free": rad.include_free_free,
            "include_free_bound": rad.include_free_bound,
            "continuum_gaunt_ff": rad.continuum_gaunt_ff,
            "continuum_biberman_xi_fb": rad.continuum_biberman_xi_fb,
            "require_observed_wavelength": rad.require_observed_wavelength,
            "photon_energy_convention": rad.photon_energy_convention,
            "include_detector_noise": False,
        }
        composition_inventory: ArgonChargeInventorySummary | None = None
        try:
            if isinstance(pop, BoltzmannNeutralGasPopulationSpec):
                composition_inventory = _argon_inventory_summary(pop, rad.electron_density_m3)
                params = BroadbandForwardParameters(
                    population_mode="boltzmann_neutral_gas",
                    excitation_temperature_eV=pop.excitation_temperature_eV,
                    neutral_argon_density_m3=pop.neutral_argon_density_m3,
                    line_of_sight_m=pop.line_of_sight_m,
                    ar_ii_to_ar_i_density_ratio=pop.ar_ii_to_ar_i_density_ratio,
                    single_ionization_fraction=pop.single_ionization_fraction,
                    ar_ii_excitation_temperature_eV=(
                        pop.ar_ii_excitation_temperature_eV
                        if pop.ar_ii_excitation_temperature_eV is not None
                        else 1.8
                    ),
                    **common_broadband,
                )
            elif isinstance(pop, BoltzmannUpperColumnPopulationSpec):
                params = BroadbandForwardParameters(
                    population_mode="boltzmann_upper_column",
                    excitation_temperature_eV=pop.excitation_temperature_eV,
                    total_upper_column_density_m2=pop.total_upper_column_density_m2,
                    line_of_sight_m=los_m,
                    ar_ii_to_ar_i_upper_column_ratio=pop.ar_ii_to_ar_i_upper_column_ratio,
                    ar_ii_excitation_temperature_eV=(
                        pop.ar_ii_excitation_temperature_eV
                        if pop.ar_ii_excitation_temperature_eV is not None
                        else 1.8
                    ),
                    **common_broadband,
                )
            else:
                raise ValueError(f"unsupported Ar Boltzmann population model: {pop.kind!r}")

            if medium is WavelengthMedium.VACUUM:
                try:
                    neutral = load_nist_line_source(
                        self._manifest_path("Ar I"), self.source_root, "Ar I"
                    )
                    ion = (
                        load_nist_line_source(
                            self._manifest_path("Ar II"), self.source_root, "Ar II"
                        )
                        if include_ar_ii
                        else None
                    )
                except (FileNotFoundError, ValueError, OSError) as err:
                    raise SimulatorUnavailableError(
                        f"Ar 原子线表不可用：{sanitize_paths(str(err))}"
                    ) from err
                if neutral.snapshot is None or (ion is not None and ion.snapshot is None):
                    raise SimulatorUnavailableError("Ar 原子线表缺少可计算跃迁")
                src_in = VacuumPlasmaSourceInput(
                    parameters=params,
                    neutral_snapshot=neutral.snapshot,
                    ion_snapshot=ion.snapshot if ion is not None else None,
                    source_bounds_m=(rep.source_min_nm * _NM, rep.source_max_nm * _NM),
                    sampling_fwhm_m=rep.source_sampling_fwhm_nm * _NM,
                )
                src_res, intr, emer = synthesize_vacuum_plasma_spectra(src_in)
                sources = {
                    f"{sp}:{role}": digest
                    for sp, data in (("Ar I", neutral), ("Ar II", ion))
                    if data is not None
                    for role, digest in (
                        ("manifest", data.manifest_sha256),
                        ("raw_export", data.raw_sha256),
                    )
                }
            else:
                try:
                    neutral_air, n_msha, n_rsha = self._load_air_nist_snapshot("Ar I")
                    ion_air: AtomicSnapshot | None = None
                    i_msha: str | None = None
                    i_rsha: str | None = None
                    if include_ar_ii:
                        ion_air, i_msha, i_rsha = self._load_air_nist_snapshot("Ar II")
                except (FileNotFoundError, ValueError, OSError) as err:
                    raise SimulatorUnavailableError(
                        f"Ar 空气波长 NIST 线表不可用：{sanitize_paths(str(err))}"
                    ) from err
                src_res = _calculate_broadband_source(
                    params,
                    neutral_air,
                    ion_air,
                    _BroadbandDomain(
                        medium=WavelengthMedium.AIR,
                        source_bounds_m=(rep.source_min_nm * _NM, rep.source_max_nm * _NM),
                        line_selection_nm=(rep.source_min_nm, rep.source_max_nm),
                        sampling_fwhm_m=rep.source_sampling_fwhm_nm * _NM,
                    ),
                )
                photon_conv = PhotonEnergyConvention(rad.photon_energy_convention)
                grid_decl = SpectralGridDeclaration(
                    wavelength_medium=WavelengthMedium.AIR,
                    photon_energy_convention=photon_conv,
                    spectral_density_unit=SpectralDensityUnit.PER_METRE,
                )
                intr = spectrum_v2(
                    _RawV2(
                        src_res.source_wavelength_m,
                        src_res.radiance.thin_density_W_m2_sr_m,
                        WavelengthMedium.AIR,
                        photon_conv,
                    ),
                    grid=grid_decl,
                )
                emer = spectrum_v2(
                    _RawV2(
                        src_res.source_wavelength_m,
                        src_res.radiance.emergent_density_W_m2_sr_m,
                        WavelengthMedium.AIR,
                        photon_conv,
                    ),
                    grid=grid_decl,
                )
                sources = {"Ar I:manifest": n_msha, "Ar I:raw_export": n_rsha}
                if i_msha is not None and i_rsha is not None:
                    sources["Ar II:manifest"] = i_msha
                    sources["Ar II:raw_export"] = i_rsha
        except ValueError as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

        spec_sha = _sha256_spectrum(emer)
        if composition_inventory is not None:
            composition_inventory = composition_inventory.model_copy(
                update={
                    "continuum_ion_density_m3": src_res.assumptions.continuum_ion_density_m3,
                    "continuum_ion_density_basis": src_res.assumptions.continuum_ion_density_basis,
                }
            )
        counts = {"Ar I": src_res.lines.neutral_count}
        if include_ar_ii:
            counts["Ar II"] = (
                src_res.lines.ion_count if src_res.radiance.ion_line_total_W_m2_sr > 0.0 else 0
            )
        return _CachedPhysicsEntry(
            cache_id=uuid.uuid4().hex[:12],
            request=legacy_request,
            scientific_spec=spec,
            numerical_options=numerical,
            species_mode=mode,
            intrinsic=intr,
            emergent=emer,
            spectrum_sha256=spec_sha,
            line_counts=counts,
            scientific_scope=(
                f"{'全真空' if medium is WavelengthMedium.VACUUM else '空气波长'} "
                "Ar I/Ar II 玻尔兹曼合成物理源谱（支持物理展宽、均匀平板自吸收与连续谱，"
                "E2，仪器无关，simulation_assumption_only=True）。"
            ),
            source_sha256_by_role=sources,
            broadband_summary=_broadband_summary_from_result(params, src_res),
            composition_inventory=composition_inventory,
        )

    def _synthesize_transient_spec_entry(
        self,
        spec: ScientificModelSpec,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        pop = spec.population_model
        assert isinstance(pop, ReducedCRTransientPopulationSpec)
        rep = spec.spectral_representation
        rad = spec.radiation_structure
        sigma_m = float(rad.gaussian_sigma_m or 20.0e-12)
        lorentz_m = float(rad.lorentz_hwhm_m)
        try:
            drive = VirtualTransientDrive(
                time_s=pop.time_s,
                electron_temperature_eV=pop.electron_temperature_eV,
                electron_density_m3=pop.electron_density_m3,
                neutral_argon_density_m3=pop.neutral_argon_density_m3,
                line_of_sight_m=pop.line_of_sight_m,
            )
            try:
                transient = self._transient_engine.solve(
                    drive,
                    method=pop.method,
                    rtol=numerical.transient_rtol,
                    atol_rel=numerical.transient_atol_rel,
                )
            except M2PublicSourceUnavailableError as err:
                raise SimulatorUnavailableError(sanitize_paths(str(err))) from err
            solution = transient.solution
            snapshot_s = drive.time_s[int(np.argmax(drive.electron_density_m3))]
            grid = _build_m2_adaptive_source_grid(
                transient.atomic,
                wavelength_medium=rep.wavelength_medium,
                lower_m=rep.source_min_nm * _NM,
                upper_m=rep.source_max_nm * _NM,
                sampling_fwhm_m=rep.source_sampling_fwhm_nm * _NM,
                gaussian_sigma_m=sigma_m,
                lorentz_hwhm_m=lorentz_m,
                source_grid_points=numerical.source_grid_points or 1001,
            )
            populations = dict(
                zip(
                    solution.state_ids,
                    solution.evaluate_at(snapshot_s).tolist(),
                    strict=True,
                )
            )
            transitions = tuple(
                tr for tr in transient.atomic.transitions if tr.upper_level_id in populations
            )
            photon_conv = PhotonEnergyConvention(rad.photon_energy_convention)
            native = atomic_cr_spectrum(
                transient.atomic,
                transitions,
                grid,
                population_by_level_m3=populations,
                line_of_sight_m=solution.line_of_sight_m,
                gaussian_sigma_m=sigma_m,
                lorentz_hwhm_m=lorentz_m,
                photon_energy_convention=photon_conv,
                wavelength_medium=rep.wavelength_medium,
            )
            spectrum = spectrum_v2(
                _RawV2(
                    native.wavelength_m,
                    native.spectral_density_W_m2_sr_m,
                    native.wavelength_medium,
                    native.photon_energy_convention,
                ),
                grid=SpectralGridDeclaration(
                    wavelength_medium=rep.wavelength_medium,
                    photon_energy_convention=photon_conv,
                    spectral_density_unit=SpectralDensityUnit.PER_METRE,
                ),
            )
        except ValueError as error:
            raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error

        bindings = {f"{b.role}:{b.path}": b.sha256 for b in transient.source_bindings}
        conditions_dump = {
            "drive": drive.model_dump(mode="json"),
            "method": pop.method,
        }
        trajectory_sha = hashlib.sha256(
            json.dumps(
                {
                    "model": "ar_i_15_state_transient_maxwellian",
                    "conditions": conditions_dump,
                    "sources": bindings,
                    "state_ids": solution.state_ids,
                },
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
        )
        for array in (solution.time_s, solution.populations_m3):
            trajectory_sha.update(np.ascontiguousarray(array, dtype="<f8").tobytes())
        times = solution.time_s
        return _CachedPhysicsEntry(
            cache_id=uuid.uuid4().hex[:12],
            request=legacy_request,
            scientific_spec=spec,
            numerical_options=numerical,
            species_mode="transient_ar_i",
            intrinsic=spectrum,
            emergent=spectrum,
            spectrum_sha256=_sha256_spectrum(spectrum),
            line_counts={"Ar I CR": len(transitions)},
            scientific_scope="15 态 Maxwellian 瞬态 CR，给定驱动和基态初值，光学薄源谱。",
            review_status="simulation_assumption_only",
            source_sha256_by_role=bindings,
            missing_physics=solution.missing_physics,
            transient_source=transient,
            transient_preview=VirtualTransientSourcePreview(
                trajectory_sha256=f"sha256:{trajectory_sha.hexdigest()}",
                method=solution.method,
                spectrum_time_s=snapshot_s,
                time_s=times.tolist(),
                electron_temperature_eV=np.interp(
                    times,
                    drive.time_s,
                    drive.electron_temperature_eV,
                ).tolist(),
                electron_density_m3=np.interp(
                    times,
                    drive.time_s,
                    drive.electron_density_m3,
                ).tolist(),
                population_by_state_m3={
                    name: solution.populations_m3[:, column].tolist()
                    for column, name in enumerate(solution.state_ids)
                },
                state_labels={
                    "ar-i-ground": "Ar I 基态",
                    **{level.level_id: level.display_name for level in transient.atomic.levels},
                },
            ),
        )

    def _put_cache(self, entry: _CachedPhysicsEntry) -> None:
        with self._lock:
            self._cache[entry.cache_id] = entry
            self._cache.move_to_end(entry.cache_id)
            while len(self._cache) > _MAX_CACHE_ENTRIES:
                self._cache.popitem(last=False)

    def _get_cache(self, cache_id: str) -> _CachedPhysicsEntry | None:
        if not RUN_ID_PATTERN.fullmatch(cache_id):
            raise SimulatorInvalidRequestError("physics_cache_id 必须为 12 位十六进制")
        with self._lock:
            entry = self._cache.get(cache_id)
            if entry is not None:
                self._cache.move_to_end(cache_id)
            return entry

    def _build_synthesize_response(
        self,
        entry: _CachedPhysicsEntry,
        *,
        save_artifacts: bool,
        submitted_payload: dict[str, object],
    ) -> VirtualSynthesizeResponse:
        ident = _entry_identity(entry)
        spec = entry.resolved_spec()
        five_part = _five_part_for_entry(
            entry, code_sha256=ident.code_sha256, observation_sha256=None
        )
        ledger = build_spectral_domain_ledger(
            spec,
            physical_integration_nm=(
                float(entry.emergent.wavelength_m[0]) / _NM,
                float(entry.emergent.wavelength_m[-1]) / _NM,
            ),
        )
        run_id: str | None = None
        artifacts: dict[str, str] = {}
        if save_artifacts:
            spectra = {
                "intrinsic": entry.intrinsic,
                "emergent": entry.emergent,
                **(entry.species_spectra or {}),
            }
            transient_spectra = None
            source_preview = entry.transient_preview
            if source_preview is not None and (transient := entry.transient_source) is not None:
                try:
                    transient_spectra = transient_spectral_arrays(
                        transient.solution,
                        transient.atomic,
                        entry.emergent,
                        snapshot_s=source_preview.spectrum_time_s,
                        gaussian_sigma_m=float(
                            spec.radiation_structure.gaussian_sigma_m or 20.0e-12
                        ),
                        lorentz_hwhm_m=float(spec.radiation_structure.lorentz_hwhm_m or 0.0),
                    )
                except ValueError as error:
                    raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error
            scope = {
                "scientific_scope": entry.scientific_scope,
                "missing_physics": entry.missing_physics,
                "review_status": entry.review_status,
                "coupling_regime": entry.coupling_regime,
                "n2_coupling_model": entry.n2_coupling_model,
                "evidence_level": _entry_evidence_level(entry),
                "charge_residual_m3": entry.charge_residual_m3,
                "simulation_assumption_only": True,
                "experimental_validation": False,
            }
            identities = {
                **ident.model_dump(mode="json"),
                "five_part_identity": five_part.model_dump(mode="json"),
                "domain_ledger": ledger.model_dump(mode="json"),
                "photon_energy_convention": entry.emergent.grid.photon_energy_convention.value,
                "spectrum_sha256": entry.spectrum_sha256,
            }
            run_id, artifacts = self._artifacts.write(
                submitted=submitted_payload,
                result={
                    "run_mode": "pure_physical_source",
                    "species_mode": entry.species_mode,
                    "wavelength_medium": entry.emergent.grid.wavelength_medium.value,
                    "resolved_scientific_spec": spec.model_dump(mode="json"),
                    "identities": identities,
                    "scope": scope,
                    "sources": entry.source_sha256_by_role or {},
                    "line_counts": entry.line_counts,
                    "broadband_summary": (
                        None
                        if entry.broadband_summary is None
                        else entry.broadband_summary.model_dump(mode="json")
                    ),
                    "composition_inventory": (
                        None
                        if entry.composition_inventory is None
                        else entry.composition_inventory.model_dump(mode="json")
                    ),
                    "kinetics_diagnostics": (
                        None
                        if entry.kinetics_diagnostics is None
                        else entry.kinetics_diagnostics.model_dump(mode="json")
                    ),
                    "spectra": {name: spectrum_record(s) for name, s in spectra.items()},
                    "transient_source": (
                        None if source_preview is None else source_preview.model_dump(mode="json")
                    ),
                },
                manifest={
                    "unified_manifest_schema": UNIFIED_RUN_MANIFEST_SCHEMA,
                    "task_id": "SPEC_SYNTHESIZE",
                    "run_kind": "source",
                    "parent_run_id": None,
                    "execution_status": "completed",
                    "run_mode": "pure_physical_source",
                    "species_mode": entry.species_mode,
                    "wavelength_medium": entry.emergent.grid.wavelength_medium.value,
                    "identities": identities,
                    "sources": entry.source_sha256_by_role or {},
                    "scope": scope,
                },
                transient_spectra=transient_spectra,
            )
            with self._lock:
                self._archived_source_runs[entry.cache_id] = run_id
        return VirtualSynthesizeResponse(
            physics_cache_id=entry.cache_id,
            species_mode=entry.species_mode,
            wavelength_medium=entry.emergent.grid.wavelength_medium.value,
            spectrum_sha256=entry.spectrum_sha256,
            source_identity=ident,
            line_counts=entry.line_counts,
            scientific_scope=entry.scientific_scope,
            review_status=entry.review_status,
            source_sha256_by_role=entry.source_sha256_by_role or {},
            missing_physics=entry.missing_physics,
            transient_source=entry.transient_preview,
            coupling_regime=entry.coupling_regime,
            n2_coupling_model=entry.n2_coupling_model,
            photon_energy_convention=entry.emergent.grid.photon_energy_convention.value,
            five_part_identity=five_part,
            domain_ledger=ledger,
            resolved_scientific_spec=spec.model_dump(mode="json"),
            broadband_summary=entry.broadband_summary,
            composition_inventory=entry.composition_inventory,
            kinetics_diagnostics=entry.kinetics_diagnostics,
            evidence_level=_entry_evidence_level(entry),
            charge_residual_m3=entry.charge_residual_m3,
            run_id=run_id,
            artifacts=artifacts,
            spectrum=_spectrum_curves(
                entry.emergent.wavelength_m,
                entry.intrinsic.spectral_density,
                entry.emergent.spectral_density,
                species=entry.species_spectra,
            ),
        )

    def synthesize_spec(self, req: ScientificSynthesisRequest) -> VirtualSynthesizeResponse:
        """Authoritative V0.9.1 source synthesis directly from ScientificModelSpec."""
        spec = req.effective_spec()
        entry = self._synthesize_spec_entry(spec, req.numerical_options)
        self._put_cache(entry)
        normalized_req = ScientificSynthesisRequest(
            scientific_spec=spec,
            numerical_options=req.numerical_options,
            persistence_options=PersistenceOptions(save_artifacts=False),
        )
        return self._build_synthesize_response(
            entry,
            save_artifacts=req.persistence_options.save_artifacts,
            submitted_payload={
                "run_mode": "pure_physical_source",
                "schema_version": "v091_scientific_synthesis_request",
                "scientific_synthesis_request": normalized_req.model_dump(mode="json"),
            },
        )

    def synthesize(self, req: VirtualPhysicsRequest) -> VirtualSynthesizeResponse:
        """Legacy flat-request synthesis wrapper delegating to the authoritative engine."""
        entry = self._synthesize_entry(req)
        self._put_cache(entry)
        return self._build_synthesize_response(
            entry,
            save_artifacts=req.save_artifacts,
            submitted_payload={
                "run_mode": "pure_physical_source",
                "physics": {
                    **req.model_dump(mode="json"),
                    "save_artifacts": False,
                },
            },
        )

    def _archived_result_summary(
        self, run_id: str, spec: ScientificModelSpec,
    ) -> ArchivedResultSummary | None:
        try:
            result_path = self._artifacts.artifact(run_id, "result.json")
        except SimulatorNotFoundError:
            return None
        try:
            def _reject(token: str) -> Any:
                raise ValueError(f"non-standard JSON constant is not allowed: {token}")

            document = json.loads(
                result_path.read_bytes().decode("utf-8"), parse_constant=_reject
            )
            if not isinstance(document, dict):
                raise ValueError("archived result must be a JSON object")
            raw_scope = document.get("scope")
            if not isinstance(raw_scope, dict):
                raw_scope = document.get("scientific_scope")
            scope = raw_scope if isinstance(raw_scope, dict) else {}
            evidence = scope.get("evidence_level")
            if evidence not in ("E2", "E3"):
                evidence = None
            charge_raw = scope.get("charge_residual_m3")
            if charge_raw is None:
                charge: float | None = None
            elif (
                isinstance(charge_raw, bool)
                or not isinstance(charge_raw, (int, float))
                or not math.isfinite(float(charge_raw))
            ):
                charge = None
            else:
                charge = float(charge_raw)
            missing_raw = scope.get("missing_physics")
            missing = (
                tuple(str(item) for item in missing_raw)
                if isinstance(missing_raw, (list, tuple))
                else ()
            )
            scope_text = scope.get("scientific_scope")
            if not isinstance(scope_text, str):
                scope_text = (
                    document.get("scientific_scope")
                    if isinstance(document.get("scientific_scope"), str)
                    else None
                )
            review = scope.get("review_status")
            if review not in ("simulation_assumption_only", "unreviewed"):
                review = None
            catalog_id = (
                None
                if spec.species_catalog is None
                else spec.species_catalog.catalog_id
            )
            return ArchivedResultSummary(
                evidence_level=evidence,
                charge_residual_m3=charge,
                missing_physics=missing,
                scientific_scope=scope_text,
                review_status=review,
                species_catalog_id=catalog_id,
            )
        except (OSError, ValueError, UnicodeError) as error:
            raise SimulatorUnavailableError(
                "归档结果记录损坏、非严格 JSON 或含非有限值"
            ) from error

    def archived_configuration(self, run_id: str) -> ArchivedWorkbenchConfiguration:
        """Load the recorded configuration after verifying its run identity and digest."""
        request_path = self._artifacts.artifact(run_id, "request.json")
        try:
            submitted = json.loads(request_path.read_bytes())
            if not isinstance(submitted, dict):
                raise ValueError("archived request must be an object")
            schema = submitted.get("schema_version")
            if schema == "v091_scientific_synthesis_request":
                run_mode: Literal["pure_physical_source", "virtual_observation"] = (
                    "pure_physical_source"
                )
            elif schema == "v091_scientific_observation_request":
                run_mode = "virtual_observation"
            else:
                raise ValueError("unsupported archived workbench run mode")
            synthesis = ScientificSynthesisRequest.model_validate(
                submitted["scientific_synthesis_request"]
            )
            archived_spec = synthesis.effective_spec()
            summary = self._archived_result_summary(run_id, archived_spec)
            if run_mode == "pure_physical_source":
                return ArchivedWorkbenchConfiguration(
                    run_id=run_id,
                    run_mode=run_mode,
                    scientific_spec=archived_spec,
                    numerical_options=synthesis.numerical_options,
                    result_summary=summary,
                )
            observation = ScientificObservationRequest.model_validate(
                {
                    "scientific_spec": archived_spec,
                    "numerical_options": synthesis.numerical_options,
                    "instrument_enabled": submitted["instrument_enabled"],
                    "instrument": submitted.get("instrument"),
                    "random_seed": submitted.get("random_seed"),
                }
            )
            return ArchivedWorkbenchConfiguration(
                run_id=run_id,
                run_mode=run_mode,
                scientific_spec=archived_spec,
                numerical_options=synthesis.numerical_options,
                instrument_enabled=observation.instrument_enabled,
                instrument=observation.instrument,
                random_seed=observation.random_seed,
                result_summary=summary,
            )
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise SimulatorUnavailableError("归档缺少可恢复的完整科学配置") from error

    def replay_run(self, run_id: str) -> VirtualReplayVerificationResponse:
        """Cold-cache deterministic replay and integrity check for saved runs."""
        request_path = self._artifacts.artifact(run_id, "request.json")
        manifest_path = self._artifacts.artifact(run_id, "manifest.json")
        submitted = json.loads(request_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        # Verify every archived artifact registered in manifest (including result.json
        # and transient-spectra.npz when present) so any tampering fails closed with 409.
        verified_names = {"result.json"}
        for item in manifest.get("artifacts", []):
            if isinstance(item, dict) and isinstance(item.get("path"), str):
                verified_names.add(item["path"])
        for artifact_name in sorted(verified_names):
            if artifact_name in ("manifest.json", "receipt.json"):
                continue
            self._artifacts.artifact(run_id, artifact_name)
        recovered_temperature = _recover_archived_doppler_temperature(submitted)
        identities = manifest.get("identities", {})
        archived_spec_sha = str(identities.get("spectrum_sha256", ""))
        archived_five_part = identities.get("five_part_identity")
        if submitted.get("run_mode") == "pure_physical_source":
            if "scientific_synthesis_request" in submitted:
                try:
                    raw_spec_req = submitted["scientific_synthesis_request"]
                    if not isinstance(raw_spec_req, dict):
                        raise ValueError("archived scientific_synthesis_request must be an object")
                    spec_req = ScientificSynthesisRequest.model_validate(
                        {
                            **raw_spec_req,
                            "persistence_options": {"save_artifacts": False},
                        }
                    )
                except (ValueError, KeyError, TypeError) as err:
                    raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
                replayed = self.synthesize_spec(spec_req)
            else:
                try:
                    physics_obj = submitted["physics"]
                    if not isinstance(physics_obj, dict):
                        raise ValueError("archived physics request must be a JSON object")
                    req = VirtualPhysicsRequest.model_validate(
                        {**physics_obj, "save_artifacts": False}
                    )
                except (ValueError, KeyError, TypeError) as err:
                    raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
                replayed = self.synthesize(req)
            five_ok = not recovered_temperature and (
                archived_five_part is None
                or (
                    replayed.five_part_identity is not None
                    and replayed.five_part_identity.model_dump(mode="json") == archived_five_part
                )
            )
            matched = replayed.spectrum_sha256 == archived_spec_sha and five_ok
            return VirtualReplayVerificationResponse(
                run_id=run_id,
                run_mode="pure_physical_source",
                replay_matched=matched,
                archived_spectrum_sha256=archived_spec_sha,
                replayed_spectrum_sha256=replayed.spectrum_sha256,
                five_part_identity_matched=five_ok,
                legacy_doppler_temperature_recovered=recovered_temperature,
                replayed_physics_cache_id=replayed.physics_cache_id,
            )

        if "scientific_synthesis_request" in submitted:
            try:
                raw_synth = submitted["scientific_synthesis_request"]
                if not isinstance(raw_synth, dict):
                    raise ValueError("archived scientific_synthesis_request must be an object")
                obs_spec_req = ScientificObservationRequest.model_validate(
                    {
                        "scientific_spec": raw_synth.get("scientific_spec"),
                        "numerical_options": raw_synth.get("numerical_options") or {},
                        "instrument_enabled": submitted.get("instrument_enabled", True),
                        "instrument": submitted.get("instrument"),
                        "random_seed": submitted.get("random_seed"),
                        "persistence_options": {"save_artifacts": False},
                    }
                )
            except (ValueError, KeyError, TypeError) as err:
                raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
            replayed_obs = self.observe_spec(obs_spec_req, replaying_archive=True)
        else:
            try:
                obs_req = VirtualObserveRequest.model_validate(
                    {**submitted, "save_artifacts": False}
                )
            except (ValueError, TypeError) as err:
                raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
            replayed_obs = self.observe(obs_req, replaying_archive=True)
        archived_obs_sha = str(identities.get("observation_sha256", ""))
        five_ok = not recovered_temperature and (
            archived_five_part is None
            or (
                replayed_obs.five_part_identity is not None
                and replayed_obs.five_part_identity.model_dump(mode="json") == archived_five_part
            )
        )
        matched = (
            replayed_obs.spectrum_sha256 == archived_spec_sha
            and replayed_obs.observation_sha256 == archived_obs_sha
            and five_ok
        )
        return VirtualReplayVerificationResponse(
            run_id=run_id,
            run_mode="virtual_observation",
            replay_matched=matched,
            archived_spectrum_sha256=archived_spec_sha,
            replayed_spectrum_sha256=replayed_obs.spectrum_sha256,
            archived_observation_sha256=archived_obs_sha,
            replayed_observation_sha256=replayed_obs.observation_sha256,
            five_part_identity_matched=five_ok,
            legacy_doppler_temperature_recovered=recovered_temperature,
            replayed_physics_cache_id=replayed_obs.physics_cache_id,
        )

    def _verify_parent_source_run(
        self,
        parent_run_id: str,
        *,
        entry: _CachedPhysicsEntry,
        identity: VirtualSourceIdentity,
        five_part: FivePartRunIdentity,
    ) -> str:
        """Verify parent_run_id points to an intact, matching physical source run (V0.9.2 C04)."""
        if not RUN_ID_PATTERN.fullmatch(parent_run_id):
            raise SimulatorInvalidRequestError("parent_run_id 必须为系统签发的 12 位十六进制")
        try:
            manifest_path = self._artifacts.artifact(parent_run_id, "manifest.json")
            self._artifacts.artifact(parent_run_id, "result.json")
        except SimulatorNotFoundError as err:
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 不存在或缺少完整归档，拒绝绑定血缘"
            ) from err
        try:
            manifest = json.loads(manifest_path.read_bytes())
        except (OSError, ValueError) as err:
            raise SimulatorUnavailableError(
                f"父运行 {parent_run_id} 清单损坏，拒绝绑定血缘"
            ) from err
        if not isinstance(manifest, dict):
            raise SimulatorUnavailableError(f"父运行 {parent_run_id} 清单结构无效")
        artifacts_list = manifest.get("artifacts")
        if isinstance(artifacts_list, list) and any(
            isinstance(item, dict) and item.get("path") == "transient-spectra.npz"
            for item in artifacts_list
        ):
            try:
                self._artifacts.artifact(parent_run_id, "transient-spectra.npz")
            except SimulatorNotFoundError as err:
                raise SimulatorInvalidRequestError(
                    f"父运行 {parent_run_id} 缺少瞬态谱归档文件，拒绝绑定血缘"
                ) from err
        if (
            manifest.get("run_mode") != "pure_physical_source"
            or manifest.get("run_kind", "source") != "source"
        ):
            kind = manifest.get("run_kind")
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 不是纯物理源谱运行（run_kind={kind!r}），"
                "禁止作为观测父运行"
            )
        if manifest.get("execution_status", "completed") != "completed":
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 未处于 completed 状态，禁止绑定血缘"
            )
        parent_identities = manifest.get("identities")
        if not isinstance(parent_identities, dict):
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 缺少科学身份摘要，拒绝绑定血缘"
            )
        if parent_identities.get("spectrum_sha256") != entry.spectrum_sha256:
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 的源谱哈希与当前观测源谱不一致，拒绝绑定血缘"
            )
        if (
            parent_identities.get("physical_state_sha256") != identity.physical_state_sha256
            or parent_identities.get("spectral_representation_sha256")
            != identity.spectral_representation_sha256
        ):
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 的物理状态或谱表达身份与当前观测不一致，拒绝绑定血缘"
            )
        parent_fp = parent_identities.get("five_part_identity")
        if not isinstance(parent_fp, dict):
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 缺少五元运行身份，拒绝绑定血缘"
            )
        if parent_fp.get("instrument_observation_sha256") is not None:
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 包含仪器观测指纹，非纯物理源谱运行"
            )
        current_fp = five_part.model_dump(mode="json")
        for key in (
            "state_space_sha256",
            "kinetics_state_sha256",
            "radiation_model_sha256",
            "numerical_representation_sha256",
        ):
            if parent_fp.get(key) != current_fp.get(key):
                raise SimulatorInvalidRequestError(
                    f"父运行 {parent_run_id} 的五元身份字段 {key} 与当前观测不匹配，拒绝绑定血缘"
                )
        return parent_run_id

    def _observe_with_entry(
        self,
        entry: _CachedPhysicsEntry,
        *,
        kinetics_recomputed: bool,
        instrument_enabled: bool,
        instrument: VirtualInstrumentConfig | None,
        random_seed: int | None,
        save_artifacts: bool,
        submitted_payload_builder: Callable[[VirtualInstrumentConfig], dict[str, object]],
        parent_run_id: str | None = None,
        replaying_archive: bool = False,
    ) -> VirtualObserveResponse:
        spec = entry.resolved_spec()
        wl_src = entry.emergent.wavelength_m
        src_lo_nm = float(wl_src[0]) / _NM
        src_hi_nm = float(wl_src[-1]) / _NM

        if not instrument_enabled or instrument is None:
            cfg = VirtualInstrumentConfig(
                config_id="ideal-physical-off",
                label="无仪器（纯物理本征/出射谱）",
                mode="ideal",
                kind="ideal_spectrum",
                wavelength_medium=entry.emergent.grid.wavelength_medium,
                band_min_nm=src_lo_nm,
                band_max_nm=src_hi_nm,
                n_channels=min(int(wl_src.size), 2048),
            )
            enabled = False
        else:
            cfg = instrument
            enabled = cfg.kind != "ideal_spectrum"

        if enabled:
            compat = evaluate_scientific_compatibility(
                spec,
                cfg,
                numerical_options=entry.numerical_options,
                replaying_archive=replaying_archive,
            )
            if not compat.compatible:
                raise SimulatorInvalidRequestError("；".join(compat.rejection_reasons))

        try:
            if entry.transient_source is not None and enabled:
                obs = self._observe_transient(entry, cfg, random_seed=random_seed)
            else:
                obs = observe_steady_spectrum_with_virtual_instrument(
                    entry.emergent, cfg, random_seed=random_seed
                )
        except (ValueError, ScanAcquisitionBlockedError) as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

        obs_ax = obs.observation_axis_m
        obs_exp = obs.expected_observation
        obs_smp = obs.sampled_observation
        unit = obs.observation_unit
        time_resolved = None
        gate_mean = None
        iccd_readout = None
        sampled_unit = unit if obs_smp is not None else None
        convolved = obs.convolved_spectral_density
        if (scan := obs.native_transient_sr430) is not None:
            obs_exp = scan.expected_total_counts
            obs_smp = None if obs_smp is None else obs_smp.sum(axis=1)
            unit = "counts (sum over native time bins per setpoint)"
            sampled_unit = unit if obs_smp is not None else None
            time_resolved = VirtualTimeResolvedCounts(
                time_bin_edges_s=scan.time_bin_edges_s.tolist(),
                time_bin_centers_s=(
                    0.5 * (scan.time_bin_edges_s[:-1] + scan.time_bin_edges_s[1:])
                ).tolist(),
                bin_live_time_s=scan.bin_live_time_s.tolist(),
                expected_counts_by_wavelength_and_bin=scan.expected_counts_per_bin.tolist(),
                sampled_counts_by_wavelength_and_bin=(
                    None
                    if scan.sampled_counts_per_bin is None
                    else scan.sampled_counts_per_bin.tolist()
                ),
                peak_instantaneous_rate_counts_s=scan.peak_instantaneous_rate_counts_s.tolist(),
                trigger_delay_s=scan.trigger_delay_s,
                trigger_jitter_std_s=scan.trigger_jitter_std_s,
            )
        elif (iccd := obs.iccd_readout) is not None:
            gate_mean = _spectrum_curves(
                obs.source_wavelength_m,
                obs.emergent_spectral_density,
                obs.emergent_spectral_density,
                convolved=convolved,
            )
            convolved = None
            unit = "linear counts (ICCD gain-amplified expectation)"
            sampled_unit = "ADC-quantized counts (full-well scale)" if obs_smp is not None else None
            assert obs.temporal_quadrature_panel_count is not None
            assert obs.temporal_quadrature_relative_error_estimate is not None
            iccd_readout = VirtualICCDReadout(
                expected_primary_photoelectrons=iccd.expected_primary_photoelectrons.tolist(),
                linear_variance_counts2=iccd.linear_variance_counts2.tolist(),
                expected_full_well_mask=iccd.expected_full_well_mask.tolist(),
                sampled_saturated_mask=(
                    None
                    if iccd.sampled_readout is None
                    else iccd.sampled_readout.saturated_mask.tolist()
                ),
                gate_integration_panels=obs.temporal_quadrature_panel_count,
                gate_integration_relative_error_estimate=obs.temporal_quadrature_relative_error_estimate,
            )

        # Preview only the dense ideal axis. Instrument channels and time bins are native data.
        if not enabled and obs_ax.size > 2048:
            o_idx = _preview_indices(int(obs_ax.size), obs_exp)
            obs_ax = obs_ax[o_idx]
            obs_exp = obs_exp[o_idx]
            if obs_smp is not None:
                obs_smp = obs_smp[o_idx]

        hund_n2 = spec.radiation_structure.molecular_coupling == "hund_case_b_spin_summed"
        identity = _entry_identity(entry)
        full_observation_arrays = observation_arrays(obs)
        bound_observation = observation_identity(
            identity,
            config_sha256=cfg.config_sha256,
            seed=random_seed,
            observation=obs,
            arrays=full_observation_arrays,
        )
        five_part = _five_part_for_entry(
            entry,
            code_sha256=identity.code_sha256,
            observation_sha256=bound_observation if enabled else None,
        )
        phys_bounds_nm = (
            (
                float(obs.physical_integration_bounds_m[0]) / _NM,
                float(obs.physical_integration_bounds_m[1]) / _NM,
            )
            if obs.physical_integration_bounds_m is not None
            else (float(wl_src[0]) / _NM, float(wl_src[-1]) / _NM)
        )
        ledger = build_spectral_domain_ledger(
            spec,
            physical_integration_nm=phys_bounds_nm,
            instrument=cfg if enabled else None,
            detector_axis_nm=(
                (float(obs.observation_axis_m[0]) / _NM, float(obs.observation_axis_m[-1]) / _NM)
                if enabled and obs.observation_axis_m.size > 0
                else None
            ),
        )
        response = VirtualObserveResponse(
            physics_cache_id=entry.cache_id,
            kinetics_recomputed=kinetics_recomputed,
            species_mode=entry.species_mode,
            wavelength_medium=entry.emergent.grid.wavelength_medium.value,
            spectrum_sha256=entry.spectrum_sha256,
            source_identity=identity,
            observation_sha256=bound_observation,
            instrument_enabled=enabled,
            config_id=cfg.config_id,
            config_sha256=cfg.config_sha256,
            mode=cfg.mode,
            kind=cfg.kind,
            capability_level=obs.output_capability,
            calibrated_absolute_counts=obs.calibrated_absolute_counts,
            simulation_assumption_only=obs.simulation_assumption_only,
            degradation_reasons=obs.degradation_reasons,
            assumption_parameters=obs.capability.assumption_parameters,
            provenance_summary=obs.capability.provenance_summary,
            parameter_roles=obs.capability.parameter_roles,
            scientific_scope=entry.scientific_scope,
            review_status=entry.review_status,
            evidence_level=_entry_evidence_level(entry),
            charge_residual_m3=entry.charge_residual_m3,
            source_sha256_by_role=entry.source_sha256_by_role or {},
            missing_physics=entry.missing_physics,
            transient_source=entry.transient_preview,
            coupling_regime=entry.coupling_regime,
            n2_coupling_model=entry.n2_coupling_model,
            time_resolved_counts=time_resolved,
            gate_mean_spectrum=gate_mean,
            iccd_readout=iccd_readout,
            applicability_notes=_n2_applicability(cfg, obs.output_capability) if hund_n2 else (),
            line_counts=entry.line_counts,
            spectrum=_spectrum_curves(
                wl_src,
                entry.intrinsic.spectral_density,
                entry.emergent.spectral_density,
                convolved=convolved,
                species=entry.species_spectra,
            ),
            observation_axis_nm=(obs_ax / _NM).tolist(),
            observation_unit=unit,
            sampled_observation_unit=sampled_unit,
            expected_observation=obs_exp.tolist(),
            sampled_observation=(None if obs_smp is None else obs_smp.tolist()),
            photon_energy_convention=entry.emergent.grid.photon_energy_convention.value,
            five_part_identity=five_part,
            domain_ledger=ledger,
            resolved_scientific_spec=spec.model_dump(mode="json"),
            broadband_summary=entry.broadband_summary,
            composition_inventory=entry.composition_inventory,
            kinetics_diagnostics=entry.kinetics_diagnostics,
        )
        with self._lock:
            candidate_parent_run_id = parent_run_id or self._archived_source_runs.get(
                entry.cache_id
            )
        resolved_parent_run_id: str | None = None
        if candidate_parent_run_id is not None:
            resolved_parent_run_id = self._verify_parent_source_run(
                candidate_parent_run_id,
                entry=entry,
                identity=identity,
                five_part=five_part,
            )
        if not save_artifacts:
            return response.model_copy(update={"parent_run_id": resolved_parent_run_id})

        spectra = {
            "intrinsic": entry.intrinsic,
            "emergent": entry.emergent,
            **(entry.species_spectra or {}),
        }
        source_preview = entry.transient_preview
        transient_spectra = None
        if source_preview is not None and (transient := entry.transient_source) is not None:
            try:
                transient_spectra = transient_spectral_arrays(
                    transient.solution,
                    transient.atomic,
                    entry.emergent,
                    snapshot_s=source_preview.spectrum_time_s,
                    gaussian_sigma_m=float(spec.radiation_structure.gaussian_sigma_m or 20.0e-12),
                    lorentz_hwhm_m=float(spec.radiation_structure.lorentz_hwhm_m or 0.0),
                )
            except ValueError as error:
                raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error
        scope = {
            "scientific_scope": entry.scientific_scope,
            "missing_physics": entry.missing_physics,
            "review_status": entry.review_status,
            "evidence_level": _entry_evidence_level(entry),
            "charge_residual_m3": entry.charge_residual_m3,
            "applicability_notes": response.applicability_notes,
            "coupling_regime": entry.coupling_regime,
            "n2_coupling_model": entry.n2_coupling_model,
            "simulation_assumption_only": True,
            "experimental_validation": False,
        }
        identities = {
            **identity.model_dump(mode="json"),
            "five_part_identity": five_part.model_dump(mode="json"),
            "domain_ledger": ledger.model_dump(mode="json"),
            "photon_energy_convention": entry.emergent.grid.photon_energy_convention.value,
            "observation_sha256": bound_observation,
            "instrument_config_sha256": cfg.config_sha256,
            "spectrum_sha256": entry.spectrum_sha256,
        }
        run_id, artifacts = self._artifacts.write(
            submitted=submitted_payload_builder(cfg),
            result={
                "identities": identities,
                "wavelength_medium": entry.emergent.grid.wavelength_medium.value,
                "resolved_scientific_spec": spec.model_dump(mode="json"),
                "broadband_summary": (
                    None
                    if entry.broadband_summary is None
                    else entry.broadband_summary.model_dump(mode="json")
                ),
                "composition_inventory": (
                    None
                    if entry.composition_inventory is None
                    else entry.composition_inventory.model_dump(mode="json")
                ),
                "kinetics_diagnostics": (
                    None
                    if entry.kinetics_diagnostics is None
                    else entry.kinetics_diagnostics.model_dump(mode="json")
                ),
                "spectra": {name: spectrum_record(s) for name, s in spectra.items()},
                "transient_source": (
                    None if source_preview is None else source_preview.model_dump(mode="json")
                ),
                "transient_spectra": None
                if transient_spectra is None
                else {
                    "order": ["time_s", "wavelength_m"],
                    "transfer": "optically_thin",
                    "artifact": "transient-spectra.npz",
                },
                "observation": {
                    "observation_unit": (
                        response.observation_unit if scan is None else obs.observation_unit
                    ),
                    "sampled_unit": (
                        obs.observation_unit
                        if scan is not None and obs.sampled_observation is not None
                        else response.sampled_observation_unit
                    ),
                    "temporal_regime": obs.temporal_regime,
                    "capability": obs.output_capability,
                    "wavelength_medium": obs.wavelength_medium,
                    "temporal_quadrature_panel_count": obs.temporal_quadrature_panel_count,
                    "temporal_quadrature_relative_error_estimate": (
                        obs.temporal_quadrature_relative_error_estimate
                    ),
                    "arrays": {
                        name: array.tolist() for name, array in full_observation_arrays.items()
                    },
                },
                "scientific_scope": scope,
            },
            manifest={
                "unified_manifest_schema": UNIFIED_RUN_MANIFEST_SCHEMA,
                "task_id": "SPEC_OBSERVE",
                "run_kind": "observation",
                "parent_run_id": resolved_parent_run_id,
                "execution_status": "completed",
                "identities": identities,
                "sources": entry.source_sha256_by_role or {},
                "wavelength_medium": entry.emergent.grid.wavelength_medium.value,
                "science": scope,
                "instrument_configuration": cfg.model_dump(mode="json"),
            },
            transient_spectra=transient_spectra,
        )
        return response.model_copy(
            update={
                "run_id": run_id,
                "parent_run_id": resolved_parent_run_id,
                "artifacts": artifacts,
            }
        )

    def observe_spec(
        self,
        req: ScientificObservationRequest,
        *,
        replaying_archive: bool = False,
    ) -> VirtualObserveResponse:
        """Authoritative V0.9.1 observation directly from ScientificModelSpec or cache."""
        entry: _CachedPhysicsEntry | None = None
        kinetics_recomputed = False
        req_spec = req.effective_spec()
        if req.physics_cache_id is not None:
            entry = self._get_cache(req.physics_cache_id)
            if (
                entry is not None
                and req_spec is not None
                and (
                    entry.resolved_spec() != req_spec
                    or entry.numerical_options != req.numerical_options
                )
            ):
                raise SimulatorInvalidRequestError("物理输入与缓存不一致，请重新合成物理源谱")
            if entry is not None and req_spec is None:
                supplied_options = req.numerical_options.model_dump(exclude_unset=True)
                if entry.numerical_options.model_dump(include=set(supplied_options)) != (
                    supplied_options
                ):
                    raise SimulatorInvalidRequestError("数值选项与缓存不一致，请重新合成物理源谱")
            if entry is None and (req.require_cached or req_spec is None):
                raise SimulatorNotFoundError(
                    "未找到对应的物理源谱缓存，请重新点击合成物理源谱或附带 scientific_spec 参数"
                )
        if entry is None:
            assert req_spec is not None
            entry = self._synthesize_spec_entry(req_spec, req.numerical_options)
            self._put_cache(entry)
            kinetics_recomputed = True

        normalized_synth = ScientificSynthesisRequest(
            scientific_spec=entry.resolved_spec(),
            numerical_options=entry.numerical_options,
            persistence_options=PersistenceOptions(save_artifacts=False),
        )
        return self._observe_with_entry(
            entry,
            kinetics_recomputed=kinetics_recomputed,
            instrument_enabled=req.instrument_enabled,
            instrument=req.instrument,
            random_seed=req.random_seed,
            save_artifacts=req.persistence_options.save_artifacts,
            parent_run_id=req.parent_run_id,
            replaying_archive=replaying_archive,
            submitted_payload_builder=lambda cfg: {
                "schema_version": "v091_scientific_observation_request",
                "scientific_synthesis_request": normalized_synth.model_dump(mode="json"),
                "instrument_enabled": req.instrument_enabled and req.instrument is not None,
                "instrument": cfg.model_dump(mode="json"),
                "random_seed": req.random_seed,
            },
        )

    def observe(
        self,
        req: VirtualObserveRequest,
        *,
        replaying_archive: bool = False,
    ) -> VirtualObserveResponse:
        """Legacy flat-request observation wrapper delegating to the authoritative engine."""
        entry: _CachedPhysicsEntry | None = None
        kinetics_recomputed = False
        if req.physics_cache_id is not None:
            entry = self._get_cache(req.physics_cache_id)
            if entry is not None and req.physics is not None:
                if entry.request is not None:
                    cached_cmp = entry.request.model_copy(update={"save_artifacts": False})
                    req_cmp = req.physics.model_copy(update={"save_artifacts": False})
                    if cached_cmp != req_cmp:
                        raise SimulatorInvalidRequestError(
                            "物理输入与缓存不一致，请重新合成物理源谱"
                        )
                else:
                    migrated = migrate_legacy_virtual_physics_request(req.physics)
                    if (
                        entry.resolved_spec() != migrated.effective_spec()
                        or entry.numerical_options != migrated.numerical_options
                    ):
                        raise SimulatorInvalidRequestError(
                            "物理输入与缓存不一致，请重新合成物理源谱"
                        )
            if entry is None and (req.require_cached or req.physics is None):
                raise SimulatorNotFoundError(
                    "未找到对应的物理源谱缓存，请重新点击合成物理源谱或附带 physics 参数"
                )
        if entry is None:
            assert req.physics is not None
            entry = self._synthesize_entry(req.physics)
            self._put_cache(entry)
            kinetics_recomputed = True

        def _build_legacy_payload(cfg: VirtualInstrumentConfig) -> dict[str, object]:
            if entry.request is not None:
                return {
                    "physics": entry.request.model_dump(mode="json"),
                    "instrument_enabled": req.instrument_enabled and req.instrument is not None,
                    "instrument": cfg.model_dump(mode="json"),
                    "random_seed": req.random_seed,
                }
            normalized_synth = ScientificSynthesisRequest(
                scientific_spec=entry.resolved_spec(),
                numerical_options=entry.numerical_options,
                persistence_options=PersistenceOptions(save_artifacts=False),
            )
            return {
                "schema_version": "v091_scientific_observation_request",
                "scientific_synthesis_request": normalized_synth.model_dump(mode="json"),
                "instrument_enabled": req.instrument_enabled and req.instrument is not None,
                "instrument": cfg.model_dump(mode="json"),
                "random_seed": req.random_seed,
            }

        return self._observe_with_entry(
            entry,
            replaying_archive=replaying_archive,
            kinetics_recomputed=kinetics_recomputed,
            instrument_enabled=req.instrument_enabled,
            instrument=req.instrument,
            random_seed=req.random_seed,
            save_artifacts=req.save_artifacts,
            submitted_payload_builder=_build_legacy_payload,
        )

    @property
    def archive_root(self) -> Path:
        return self._artifacts.root

    def artifact(self, run_id: str, name: str) -> Path:
        return self._artifacts.artifact(run_id, name)

    def _observe_transient(
        self,
        entry: _CachedPhysicsEntry,
        config: VirtualInstrumentConfig,
        *,
        random_seed: int | None,
    ) -> VirtualObservationResult:
        source = entry.transient_source
        assert source is not None
        spec = entry.resolved_spec()
        if config.wavelength_medium != entry.emergent.grid.wavelength_medium:
            raise ValueError("瞬态工作台仪器与源谱必须使用相同的波长介质")
        return observe_transient_solution_with_virtual_instrument(
            source.solution,
            source.atomic,
            line_of_sight_m=source.solution.line_of_sight_m,
            config=config,
            intrinsic_gaussian_sigma_m=float(spec.radiation_structure.gaussian_sigma_m or 20.0e-12),
            intrinsic_lorentz_hwhm_m=float(spec.radiation_structure.lorentz_hwhm_m or 0.0),
            photon_energy_convention=entry.emergent.grid.photon_energy_convention,
            random_seed=random_seed,
        )

    def derive_optics(self, optics: GratingOpticsSpec) -> DerivedGratingOptics:
        try:
            return derive_grating_spectrometer_parameters(optics)
        except ValueError as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

    def save_config(self, req: SaveInstrumentConfigRequest) -> SaveInstrumentConfigResponse:
        config = req.config.model_copy(update={"config_id": req.config_id})
        with self._lock:
            target = self._config_file(req.config_id, create_dir=True)
            tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
            try:
                reject_linked_path(tmp)
                tmp.write_text(config.model_dump_json(indent=2), encoding="utf-8")
                replace_with_retry(tmp, target)
            except ValueError as err:
                raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
            except OSError as err:
                raise SimulatorUnavailableError(
                    f"保存仪器配置失败：{sanitize_paths(str(err))}"
                ) from err
            finally:
                if tmp.exists():
                    with contextlib.suppress(OSError):
                        tmp.unlink()
        return SaveInstrumentConfigResponse(
            config_id=req.config_id,
            config_sha256=config.config_sha256,
            relative_path=display_path(target),
            config=config,
        )

    def load_config(self, config_id: str) -> SaveInstrumentConfigResponse:
        target = self._config_file(config_id, create_dir=False)
        if not target.is_file():
            raise SimulatorNotFoundError(f"未找到仪器配置 {config_id}")
        try:
            cfg = VirtualInstrumentConfig.model_validate_json(target.read_text(encoding="utf-8"))
        except (ValueError, OSError) as err:
            raise SimulatorInvalidRequestError(
                f"仪器配置文件无效：{sanitize_paths(str(err))}"
            ) from err
        return SaveInstrumentConfigResponse(
            config_id=config_id,
            config_sha256=cfg.config_sha256,
            relative_path=display_path(target),
            config=cfg,
        )


virtual_lab_service = VirtualLabService(PROJECT_ROOT, RUNS_ROOT)
