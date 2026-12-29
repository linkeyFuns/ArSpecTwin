"""Pydantic schemas, constants, and legacy migration helpers for VirtualLabService."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BeforeValidator, ConfigDict, Field, model_validator

from arspectwin.atomic.kinetic_admission import AR_COUPLED_CR_READINESS, CoupledCRReadiness
from arspectwin.instrument.virtual_twin import (
    DerivedGratingOptics,
    GratingOpticsGeometry,
    GratingOpticsSpec,
    InstrumentCapabilityLevel,
    VirtualInstrumentConfig,
)
from arspectwin.kinetics.ngfsrdw_stepwise import OnsetPolicy
from arspectwin.kinetics.transient_cr import StiffMethod, TransientPlasmaDrive
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.broadband_forward import (
    ContinuumIonDensityBasis,
    PopulationMode,
)
from arspectwin.simulate.capability_registry import (
    CAPABILITY_REGISTRY,
    UNIMPLEMENTED_CAPABILITIES,
    ModelCapabilityRecord,
)
from arspectwin.simulate.layer_contracts import (
    FivePartRunIdentity,
    SpectralDomainLedger,
)
from arspectwin.simulate.parameter_consumption import (
    OPERATOR_PARAMETER_CONSUMPTION_MATRIX,
    OperatorConsumptionProfile,
)
from arspectwin.simulate.scientific_spec import (
    PHYSICAL_QUANTITY_DICTIONARY,
    PRESET_TEMPLATE_DESCRIPTORS,
    SCIENTIFIC_PRESETS,
    BoltzmannNeutralGasPopulationSpec,
    BoltzmannUpperColumnPopulationSpec,
    MolecularRotationalBoltzmannSpec,
    NumericalSynthesisOptions,
    PersistenceOptions,
    PhysicalQuantityEntry,
    PrescribedArN2SuperpositionSpec,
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
)
from arspectwin.simulate.transient_source import TransientArSource
from arspectwin.spectra.contract_v2 import (
    SpectrumV2,
)
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from backend.m2_eedf_rates import M2EEDFCRRequest
from backend.runs import RUN_ID_PATTERN
from backend.virtual_lab_results import (
    VirtualSourceIdentity,
)

_NM = 1e-9
_SAFE_CONFIG_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_MAX_CACHE_ENTRIES = 16
_N2_CATALOG_REL = Path("configs") / "models" / "n2_sps_v0_minimal_v0.1.0.yaml"
_HARDWARE_PROFILE_REL = (
    Path("configs") / "experiments" / "sr500i_sr430_r928_profile_v0.1.0.yaml"
)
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
    "ar_i", "ar_i_ar_ii", "n2_sps", "n2_triplet", "m2_cr", "m2_eedf", "ar_n2", "transient_ar_i",
]
_BOLTZMANN_FIELDS = {
    "source_min_nm", "source_max_nm", "excitation_temperature_eV", "gas_temperature_K",
    "line_of_sight_m", "total_upper_column_density_m2",
}
_N2_FIELDS = {
    "n2_rotational_temperature_K", "n2_upper_v0_column_density_m2", "n2_gaussian_sigma_nm",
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
    ar_ii_abundance_parameterization: Literal[
        "density_ratio", "single_ionization_fraction", "none"
    ]
    ar_ii_excitation_temperature_eV: float | None = None
    charge_balance_mode: Literal["independent", "require_quasineutral_argon_only"]
    quasineutral_enforced: bool
    argon_density_m3: float
    ion_density_m3: float
    continuum_ion_density_m3: float | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    continuum_ion_density_basis: ContinuumIonDensityBasis | None = Field(
        default=None, exclude_if=lambda value: value is None,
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
            expected_species = (
                ("Ar I", "Ar II") if self.species_mode == "ar_i_ar_ii" else ("Ar I",)
            )
            if spec.species_composition.species != expected_species:
                raise ValueError(
                    f"scientific_spec species {spec.species_composition.species!r} does not "
                    f"match species_mode={self.species_mode!r}"
                )
            if spec.temporal_regime != "steady_state":
                raise ValueError(
                    "Ar Boltzmann virtual lab requires temporal_regime='steady_state'"
                )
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
        groove_density_lines_per_mm=1200.0, focal_length_m=0.4965, f_number=6.5,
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
            raise ValueError(
                "either physics_cache_id or scientific_spec must be provided"
            )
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
        migrate_legacy_virtual_physics_request(req.physics)
        if req.physics is not None
        else None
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
        return VirtualInstrumentConfig.model_validate({
            **updated.model_dump(),
            "mode": "parametric" if updated.mode == "calibrated" and changed
            else updated.mode,
        })


class GratingOpticsWindowRequest(StrictModel):
    """Evaluate the established Path B operator at the midpoint of the entered source band."""

    source_min_nm: _NO_BOOL_FLOAT = Field(gt=0)
    source_max_nm: _NO_BOOL_FLOAT = Field(gt=0)
    geometry: GratingOpticsGeometry

    def resolve(self) -> GratingOpticsSpec:
        if self.source_max_nm <= self.source_min_nm:
            raise ValueError("source_max_nm must exceed source_min_nm")
        return GratingOpticsSpec.model_validate({
            **self.geometry.model_dump(),
            "reference_wavelength_nm": 0.5 * (self.source_min_nm + self.source_max_nm),
        })


class SourceDerivedGratingOptics(DerivedGratingOptics):
    """Derived quantities together with the exact geometry evaluated by the operator."""

    evaluated_geometry: GratingOpticsSpec


class ArchivedWorkbenchConfiguration(StrictModel):
    """Verified input values that can be restored as a fresh workbench configuration."""

    run_id: str
    run_mode: Literal["pure_physical_source", "virtual_observation"]
    scientific_spec: ScientificModelSpec
    numerical_options: NumericalSynthesisOptions
    instrument_enabled: bool | None = None
    instrument: VirtualInstrumentConfig | None = None
    random_seed: int | None = None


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

