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
import re
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Annotated, Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BeforeValidator, ConfigDict, Field, model_validator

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
from arspectwin.kinetics.transient_cr import StiffMethod, TransientPlasmaDrive
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.authoritative_entries import (
    observe_steady_spectrum_with_virtual_instrument,
    observe_transient_solution_with_virtual_instrument,
    synthesize_n2_sps_spectrum,
    synthesize_n2_sps_triplet_reference,
    synthesize_vacuum_plasma_spectra,
)
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    PopulationMode,
    VacuumPlasmaSourceInput,
)
from arspectwin.simulate.capability_registry import (
    CAPABILITY_REGISTRY,
    UNIMPLEMENTED_CAPABILITIES,
    DomainIntersectionResult,
    ModelCapabilityRecord,
    evaluate_scientific_compatibility,
)
from arspectwin.simulate.layer_contracts import (
    FivePartRunIdentity,
    SpectralDomainLedger,
    build_five_part_identity,
    build_spectral_domain_ledger,
)
from arspectwin.simulate.line_catalog import load_nist_line_source
from arspectwin.simulate.m2_forward import _build_m2_adaptive_source_grid
from arspectwin.simulate.scientific_spec import (
    PHYSICAL_QUANTITY_DICTIONARY,
    SCIENTIFIC_PRESETS,
    BoltzmannNeutralGasPopulationSpec,
    BoltzmannUpperColumnPopulationSpec,
    MolecularRotationalBoltzmannSpec,
    PhysicalQuantityEntry,
    PrescribedArN2SuperpositionSpec,
    RadiationStructureSpec,
    ReducedCRSteadyPopulationSpec,
    ReducedCRTransientPopulationSpec,
    ScientificModelSpec,
    ScientificPresetDescriptor,
    SpeciesCompositionSpec,
    SpectralRepresentationSpec,
    TransferModelSpec,
)
from arspectwin.simulate.virtual_observation import VirtualObservationResult
from arspectwin.spectra.contract_v2 import (
    SpectralGridDeclaration,
    SpectrumV2,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.cr import atomic_cr_spectrum
from arspectwin.spectra.molecular_n2_reference import TripletReferenceSpectrum
from arspectwin.spectra.molecular_n2_sps import (
    MolecularBandSpectrum,
    load_n2_sps_catalog,
)
from arspectwin.spectra.photon_energy import LEGACY_PHOTON_ENERGY_CONVENTION, PhotonEnergyConvention
from backend.m1_simulator import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.m2_eedf_rates import M2EEDFCRRequest
from backend.m2_simulator import (
    DEFAULT_M2_ATOMIC_SNAPSHOT,
    DEFAULT_MIXING_MANIFEST,
    DEFAULT_NIST_RAW,
    DEFAULT_PUECH_RAW,
    DEFAULT_STEPWISE_MANIFEST,
    PUECH_MANIFEST,
    M2MaxwellianSourceConditions,
    M2SimulatorService,
)
from backend.runs import PROJECT_ROOT, RUN_ID_PATTERN, RUNS_ROOT, display_path, sanitize_paths
from backend.transient_molecular_workbench import (
    ArN2SourceConditions,
    TransientArSource,
    TransientMolecularWorkbenchService,
)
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
_HARDWARE_PROFILE_REL = (
    Path("configs") / "experiments" / "sr500i_sr430_r928_profile_v0.1.0.yaml"
)
_SOURCE_MANIFESTS = {
    "Ar I": "ar_i_nist_asd_5.12_full_vacuum_20261211.yaml",
    "Ar II": "ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml",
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


@dataclass(frozen=True)
class _CachedPhysicsEntry:
    cache_id: str
    request: VirtualPhysicsRequest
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
    wavelength_medium: Literal["vacuum"] = "vacuum"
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
    physical_quantities: tuple[PhysicalQuantityEntry, ...] = PHYSICAL_QUANTITY_DICTIONARY
    unimplemented_do_not_claim: tuple[str, ...] = UNIMPLEMENTED_CAPABILITIES


class VirtualCompatibilityCheckRequest(StrictModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    physics: VirtualPhysicsRequest
    instrument_enabled: bool = True
    instrument: VirtualInstrumentConfig | None = None


class AdaptInstrumentWindowRequest(StrictModel):
    source_min_nm: _NO_BOOL_FLOAT = Field(gt=0)
    source_max_nm: _NO_BOOL_FLOAT = Field(gt=0)
    instrument: VirtualInstrumentConfig

    def resolve(self) -> VirtualInstrumentConfig:
        span = self.source_max_nm - self.source_min_nm
        margin = min(1.0, max(0.05, 0.05 * span))
        lower = self.source_min_nm + margin
        upper = self.source_max_nm - margin
        if upper <= lower:
            raise ValueError("source window is too narrow for the preset margin")
        clipped_min = max(self.instrument.band_min_nm, lower)
        clipped_max = min(self.instrument.band_max_nm, upper)
        start, stop = (clipped_min, clipped_max) if clipped_max > clipped_min else (lower, upper)
        return VirtualInstrumentConfig.model_validate({
            **self.instrument.model_dump(), "band_min_nm": start, "band_max_nm": stop,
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


def _entry_identity(entry: _CachedPhysicsEntry) -> VirtualSourceIdentity:
    request = entry.request
    if entry.species_mode in ("ar_i", "ar_i_ar_ii"):
        spec = request.resolve_scientific_spec()
        fields: dict[str, Any] = spec.active_physical_state_payload()
        # In boltzmann_upper_column, line selection window defines the normalized upper-level set.
        if isinstance(spec.population_model, BoltzmannUpperColumnPopulationSpec):
            fields["normalization_line_window_nm"] = [
                spec.spectral_representation.source_min_nm,
                spec.spectral_representation.source_max_nm,
            ]
        numerical: dict[str, Any] = {
            "source_min_nm": spec.spectral_representation.source_min_nm,
            "source_max_nm": spec.spectral_representation.source_max_nm,
            "source_sampling_fwhm_nm": spec.spectral_representation.source_sampling_fwhm_nm,
        }
    else:
        fields = request.model_dump(mode="json", include=_PHYSICAL_FIELDS[entry.species_mode])
        numerical = request.model_dump(mode="json", include={
            "source_min_nm", "source_max_nm", "source_sampling_fwhm_nm",
        })
    if request.eedf is not None:
        fields["eedf"].pop("description")
    if entry.transient_preview is not None:
        numerical["transient_method"] = fields["transient"].pop("method")
        numerical["trajectory_sha256"] = entry.transient_preview.trajectory_sha256
    return source_identity(
        model=entry.species_mode, physical_parameters=fields,
        source_sha256=entry.source_sha256_by_role or {}, numerical_settings=numerical,
        spectra={"intrinsic": entry.intrinsic, "emergent": entry.emergent,
                 **(entry.species_spectra or {})},
    )


def _five_part_for_entry(
    entry: _CachedPhysicsEntry,
    *,
    code_sha256: str,
    observation_sha256: str | None,
) -> FivePartRunIdentity:
    spec = entry.request.resolve_scientific_spec()
    extra_kinetics: dict[str, Any] | None = None
    if entry.request.eedf is not None:
        eedf_payload = entry.request.eedf.model_dump(mode="json")
        eedf_payload.pop("description", None)
        extra_kinetics = {"eedf_distribution": eedf_payload}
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
        extra_kinetics_payload=extra_kinetics,
    )


def _spectrum_curves(
    wavelength_m: NDArray[np.float64], intrinsic: NDArray[np.float64],
    emergent: NDArray[np.float64], *, convolved: NDArray[np.float64] | None = None,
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


def _bounded_n2_grid(
    request: VirtualPhysicsRequest, *, sigma_nm: float | None = None,
) -> NDArray[np.float64]:
    spacing_nm = min(request.source_sampling_fwhm_nm / 6.0, 0.005)
    if sigma_nm is not None:
        spacing_nm = min(spacing_nm, sigma_nm / 3.0)
    size = max(int(np.ceil((request.source_max_nm - request.source_min_nm) / spacing_nm)) + 1, 200)
    if size > 80_000:
        raise SimulatorInvalidRequestError("N₂ 源谱采样点数超过工作台预算（> 80000）")
    return np.linspace(request.source_min_nm * _NM, request.source_max_nm * _NM, size)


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
        self, source_root: Path, runs_root: Path, *, m2_service: M2SimulatorService | None = None,
    ) -> None:
        self.source_root = source_root
        self.runs_root = runs_root
        self.configs_root = runs_root / "virtual_instruments"
        self._artifacts = VirtualLabRunStore(runs_root / "virtual_lab")
        self._lock = RLock()
        self._cache: OrderedDict[str, _CachedPhysicsEntry] = OrderedDict()
        self._m2 = m2_service or M2SimulatorService(
            project_root=source_root,
            atomic_snapshot=source_root / DEFAULT_M2_ATOMIC_SNAPSHOT.relative_to(PROJECT_ROOT),
            nist_raw=source_root / DEFAULT_NIST_RAW.relative_to(PROJECT_ROOT),
            puech_raw=source_root / DEFAULT_PUECH_RAW.relative_to(PROJECT_ROOT),
            stepwise_manifest=source_root / DEFAULT_STEPWISE_MANIFEST.relative_to(PROJECT_ROOT),
            mixing_manifest=source_root / DEFAULT_MIXING_MANIFEST.relative_to(PROJECT_ROOT),
            puech_manifest=source_root / PUECH_MANIFEST.relative_to(PROJECT_ROOT),
        )
        self._molecular = TransientMolecularWorkbenchService(
            source_root / _N2_CATALOG_REL, plasma_database=self._m2,
        )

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
        m2_available, m2_eedf_available = self._m2.source_availability()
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
                        "iccd-gated-v08" if descriptor.temporal_regime == "transient"
                        else "array-standard-v08"
                    ),
                )
                for descriptor in SCIENTIFIC_PRESETS
            ),
        )

    def capabilities(self) -> VirtualCapabilitiesResponse:
        """Return authoritative backend scientific capability registry (G-R2)."""
        return VirtualCapabilitiesResponse()

    def check_compatibility(
        self, req: VirtualCompatibilityCheckRequest
    ) -> DomainIntersectionResult:
        """Pre-flight multi-stage domain intersection and compatibility check (G-R2)."""
        spec = req.physics.resolve_scientific_spec()
        instrument = req.instrument if req.instrument_enabled else None
        return evaluate_scientific_compatibility(spec, instrument)

    def synthesize_steady_source(
        self, request: VirtualPhysicsRequest,
    ) -> tuple[SpectrumV2, dict[str, str]]:
        """Execute the same instrument-free source transaction used by the single-run route."""
        if request.species_mode == "transient_ar_i":
            raise SimulatorInvalidRequestError("a steady batch requires a steady-state source")
        entry = self._synthesize_entry(request)
        return entry.emergent, entry.source_sha256_by_role or {}

    def _synthesize_entry(self, req: VirtualPhysicsRequest) -> _CachedPhysicsEntry:
        compat = evaluate_scientific_compatibility(req.resolve_scientific_spec(), None)
        if not compat.compatible:
            raise SimulatorInvalidRequestError("；".join(compat.rejection_reasons))
        if req.species_mode == "ar_n2":
            assert req.ar_n2 is not None
            mixed = self._molecular.synthesize_ar_n2_source(
                req.ar_n2,
                grid_m=_bounded_n2_grid(req, sigma_nm=min(
                    req.ar_n2_gaussian_sigma_nm, req.n2_gaussian_sigma_nm,
                )),
                medium=WavelengthMedium.VACUUM, line_of_sight_m=req.line_of_sight_m,
                ar_sigma_m=req.ar_n2_gaussian_sigma_nm * _NM,
                n2_sigma_m=req.n2_gaussian_sigma_nm * _NM,
            )
            return _CachedPhysicsEntry(
                cache_id=uuid.uuid4().hex[:12], request=req, species_mode=req.species_mode,
                intrinsic=mixed.combined_spectrum_v2, emergent=mixed.combined_spectrum_v2,
                spectrum_sha256=_sha256_spectrum(mixed.combined_spectrum_v2), line_counts={},
                scientific_scope="光学薄 Ar I 与 N₂ SPS 独立布居叠加。Ar I 为两条合成示例线。",
                review_status="simulation_assumption_only",
                source_sha256_by_role=mixed.species_provenance,
                species_spectra={
                    "Ar I": mixed.ar_i_spectrum_v2, "N₂ SPS": mixed.n2_sps_spectrum_v2,
                },
                coupling_regime=mixed.coupling_regime, n2_coupling_model=mixed.n2_coupling_model,
                missing_physics=mixed.missing_physics,
            )
        if req.species_mode == "transient_ar_i":
            return self._synthesize_transient_entry(req)
        if req.species_mode in ("m2_cr", "m2_eedf"):
            conditions = req.maxwellian if req.species_mode == "m2_cr" else req.eedf
            assert conditions is not None
            scene = self._m2.synthesize_cr_source(
                conditions,
                source_bounds_m=(req.source_min_nm * _NM, req.source_max_nm * _NM),
                sampling_fwhm_m=req.source_sampling_fwhm_nm * _NM,
                line_of_sight_m=req.line_of_sight_m,
                gaussian_sigma_pm=req.m2_gaussian_sigma_pm,
                lorentz_hwhm_pm=req.m2_lorentz_hwhm_pm,
            )
            return _CachedPhysicsEntry(
                cache_id=scene.synthesis_spec.run_id, request=req, species_mode=req.species_mode,
                intrinsic=scene.intrinsic, emergent=scene.emergent,
                spectrum_sha256=_sha256_spectrum(scene.emergent),
                line_counts={"Ar I CR": len(scene.native.intrinsic.transition_ids)},
                scientific_scope=(
                    "Ar I 15 态光学薄 CR，非 Maxwellian EEDF 逆向速率未审核。"
                    if req.species_mode == "m2_eedf" else
                    "Ar I 15 态 Maxwellian 碰撞辐射平衡与光学薄线谱。"
                ),
                review_status=scene.capabilities.review_status,
                source_sha256_by_role={x.role: x.sha256 for x in scene.synthesis_spec.sources},
            )
        if req.species_mode in ("n2_sps", "n2_triplet"):
            n2_path = self.source_root / _N2_CATALOG_REL
            if not n2_path.is_file():
                raise SimulatorUnavailableError(
                    "缺少 N2 SPS 常数配置 configs/models/n2_sps_v0_minimal_v0.1.0.yaml"
                )
            catalog, catalog_sha = load_n2_sps_catalog(n2_path)
            grid_m = _bounded_n2_grid(
                req,
                sigma_nm=req.n2_gaussian_sigma_nm if req.species_mode == "n2_triplet" else None,
            )
            res: MolecularBandSpectrum | TripletReferenceSpectrum
            if req.species_mode == "n2_triplet":
                try:
                    res = synthesize_n2_sps_triplet_reference(
                        catalog,
                        rotational_temperature_K=req.n2_rotational_temperature_K,
                        upper_v0_column_density_m2=req.n2_upper_v0_column_density_m2,
                        wavelength_m=grid_m,
                        wavelength_medium=WavelengthMedium.VACUUM,
                        gaussian_sigma_m=req.n2_gaussian_sigma_nm * _NM,
                        max_j_upper=100,
                    )
                except ValueError as error:
                    raise SimulatorInvalidRequestError(f"N₂ 三重态源谱：{error}") from error
                scope = "N₂ SPS v'=0 中间耦合三重态参考谱，包含精细结构，证据 E2。"
                line_label = "N2 SPS triplet (v'=0)"
            else:
                res = synthesize_n2_sps_spectrum(
                    catalog,
                    rotational_temperature_K=req.n2_rotational_temperature_K,
                    upper_v0_column_density_m2=req.n2_upper_v0_column_density_m2,
                    wavelength_m=grid_m,
                    wavelength_medium=WavelengthMedium.VACUUM,
                    gaussian_sigma_m=req.n2_gaussian_sigma_nm * _NM,
                    catalog_sha256=catalog_sha,
                )
                scope = "N₂ SPS v'=0 Hund case (b) 光学薄合成谱，使用自旋求和线强。"
                line_label = "N2 SPS (v'=0)"
            spec_sha = _sha256_spectrum(res.spectrum_v2)
            cache_id = uuid.uuid4().hex[:12]
            return _CachedPhysicsEntry(
                cache_id=cache_id,
                request=req,
                species_mode=req.species_mode,
                intrinsic=res.spectrum_v2,
                emergent=res.spectrum_v2,
                spectrum_sha256=spec_sha,
                line_counts={line_label: len(res.lines)},
                scientific_scope=scope,
                source_sha256_by_role={"n2_sps_catalog": catalog_sha},
            )

        # Ar I or Ar I + Ar II vacuum Boltzmann source
        spec = req.resolve_scientific_spec()
        include_ar_ii = "Ar II" in spec.species_composition.species
        try:
            neutral = load_nist_line_source(self._manifest_path("Ar I"), self.source_root, "Ar I")
            ion = (
                load_nist_line_source(self._manifest_path("Ar II"), self.source_root, "Ar II")
                if include_ar_ii
                else None
            )
        except (FileNotFoundError, ValueError, OSError) as err:
            raise SimulatorUnavailableError(
                f"Ar 原子线表不可用：{sanitize_paths(str(err))}"
            ) from err
        if neutral.snapshot is None or (ion is not None and ion.snapshot is None):
            raise SimulatorUnavailableError("Ar 原子线表缺少可计算跃迁")

        pop_spec = spec.population_model
        src_lo_nm = spec.spectral_representation.source_min_nm
        src_hi_nm = spec.spectral_representation.source_max_nm
        sampling_nm = spec.spectral_representation.source_sampling_fwhm_nm
        gas_temp_k = spec.radiation_structure.gas_temperature_K
        if gas_temp_k is None:
            raise SimulatorInvalidRequestError("Doppler 展宽需要显式 gas_temperature_K")
        try:
            if isinstance(pop_spec, BoltzmannNeutralGasPopulationSpec):
                params = BroadbandForwardParameters(
                    population_mode="boltzmann_neutral_gas",
                    wavelength_min_nm=src_lo_nm,
                    wavelength_max_nm=src_hi_nm,
                    excitation_temperature_eV=pop_spec.excitation_temperature_eV,
                    gas_temperature_K=gas_temp_k,
                    neutral_argon_density_m3=pop_spec.neutral_argon_density_m3,
                    line_of_sight_m=pop_spec.line_of_sight_m,
                    include_ar_ii="Ar II" in spec.species_composition.species,
                    ar_ii_to_ar_i_density_ratio=pop_spec.ar_ii_to_ar_i_density_ratio,
                    single_ionization_fraction=pop_spec.single_ionization_fraction,
                    ar_ii_excitation_temperature_eV=(
                        pop_spec.ar_ii_excitation_temperature_eV
                        if pop_spec.ar_ii_excitation_temperature_eV is not None
                        else req.ar_ii_excitation_temperature_eV
                    ),
                    photon_energy_convention=spec.radiation_structure.photon_energy_convention,
                    include_detector_noise=False,
                )
            elif isinstance(pop_spec, BoltzmannUpperColumnPopulationSpec):
                params = BroadbandForwardParameters(
                    population_mode="boltzmann_upper_column",
                    wavelength_min_nm=src_lo_nm,
                    wavelength_max_nm=src_hi_nm,
                    excitation_temperature_eV=pop_spec.excitation_temperature_eV,
                    gas_temperature_K=gas_temp_k,
                    total_upper_column_density_m2=pop_spec.total_upper_column_density_m2,
                    include_ar_ii="Ar II" in spec.species_composition.species,
                    ar_ii_to_ar_i_upper_column_ratio=pop_spec.ar_ii_to_ar_i_upper_column_ratio,
                    ar_ii_excitation_temperature_eV=(
                        pop_spec.ar_ii_excitation_temperature_eV
                        if pop_spec.ar_ii_excitation_temperature_eV is not None
                        else req.ar_ii_excitation_temperature_eV
                    ),
                    photon_energy_convention=spec.radiation_structure.photon_energy_convention,
                    include_detector_noise=False,
                )
            else:
                raise ValueError(
                    f"unsupported Ar Boltzmann population model: {pop_spec.kind!r}"
                )
            src_in = VacuumPlasmaSourceInput(
                parameters=params,
                neutral_snapshot=neutral.snapshot,
                ion_snapshot=ion.snapshot if ion is not None else None,
                source_bounds_m=(src_lo_nm * _NM, src_hi_nm * _NM),
                sampling_fwhm_m=sampling_nm * _NM,
            )
            src_res, intr, emer = synthesize_vacuum_plasma_spectra(src_in)
        except ValueError as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

        spec_sha = _sha256_spectrum(emer)
        counts = {"Ar I": src_res.lines.neutral_count}
        if include_ar_ii:
            counts["Ar II"] = (
                src_res.lines.ion_count if src_res.radiance.ion_line_total_W_m2_sr > 0.0 else 0
            )
        sources = {
            f"{species}:{role}": digest
            for species, data in (("Ar I", neutral), ("Ar II", ion)) if data is not None
            for role, digest in (
                ("manifest", data.manifest_sha256), ("raw_export", data.raw_sha256),
            )
        }
        return _CachedPhysicsEntry(
            cache_id=uuid.uuid4().hex[:12],
            request=req,
            species_mode=req.species_mode,
            intrinsic=intr,
            emergent=emer,
            spectrum_sha256=spec_sha,
            line_counts=counts,
            scientific_scope=(
                "全真空 Ar I/Ar II 玻尔兹曼光学薄/均匀平板合成物理源谱（E2，"
                "仪器无关，simulation_assumption_only=True）。"
            ),
            source_sha256_by_role=sources,
        )

    def _synthesize_transient_entry(self, request: VirtualPhysicsRequest) -> _CachedPhysicsEntry:
        conditions = request.transient
        assert conditions is not None
        drive = conditions.drive
        sigma_m = request.m2_gaussian_sigma_pm * 1e-12
        lorentz_m = request.m2_lorentz_hwhm_pm * 1e-12
        try:
            transient = self._molecular.solve_transient_source(drive, method=conditions.method)
            solution = transient.solution
            snapshot_s = drive.time_s[int(np.argmax(drive.electron_density_m3))]
            grid = _build_m2_adaptive_source_grid(
                transient.atomic, wavelength_medium=WavelengthMedium.VACUUM,
                lower_m=request.source_min_nm * _NM, upper_m=request.source_max_nm * _NM,
                sampling_fwhm_m=request.source_sampling_fwhm_nm * _NM,
                gaussian_sigma_m=sigma_m, lorentz_hwhm_m=lorentz_m, source_grid_points=1001,
            )
            populations = dict(zip(
                solution.state_ids, solution.evaluate_at(snapshot_s).tolist(), strict=True,
            ))
            transitions = tuple(
                tr for tr in transient.atomic.transitions if tr.upper_level_id in populations
            )
            native = atomic_cr_spectrum(
                transient.atomic, transitions, grid, population_by_level_m3=populations,
                line_of_sight_m=solution.line_of_sight_m,
                gaussian_sigma_m=sigma_m, lorentz_hwhm_m=lorentz_m,
                photon_energy_convention=LEGACY_PHOTON_ENERGY_CONVENTION,
                wavelength_medium=WavelengthMedium.VACUUM,
            )
            spectrum = spectrum_v2(
                _RawV2(native.wavelength_m, native.spectral_density_W_m2_sr_m,
                       native.wavelength_medium, native.photon_energy_convention),
                grid=SpectralGridDeclaration(
                    wavelength_medium=WavelengthMedium.VACUUM,
                    photon_energy_convention=LEGACY_PHOTON_ENERGY_CONVENTION,
                    spectral_density_unit=SpectralDensityUnit.PER_METRE,
                ),
            )
        except ValueError as error:
            raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error

        bindings = {f"{b.role}:{b.path}": b.sha256 for b in transient.source_bindings}
        trajectory_sha = hashlib.sha256(json.dumps({
            "model": "ar_i_15_state_transient_maxwellian",
            "conditions": conditions.model_dump(mode="json"), "sources": bindings,
            "state_ids": solution.state_ids,
        }, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8"))
        for array in (solution.time_s, solution.populations_m3):
            trajectory_sha.update(np.ascontiguousarray(array, dtype="<f8").tobytes())
        times = solution.time_s
        return _CachedPhysicsEntry(
            cache_id=uuid.uuid4().hex[:12], request=request, species_mode=request.species_mode,
            intrinsic=spectrum, emergent=spectrum, spectrum_sha256=_sha256_spectrum(spectrum),
            line_counts={"Ar I CR": len(transitions)},
            scientific_scope="15 态 Maxwellian 瞬态 CR，给定驱动和基态初值，真空光学薄源谱。",
            review_status="simulation_assumption_only", source_sha256_by_role=bindings,
            missing_physics=solution.missing_physics, transient_source=transient,
            transient_preview=VirtualTransientSourcePreview(
                trajectory_sha256=f"sha256:{trajectory_sha.hexdigest()}", method=solution.method,
                spectrum_time_s=snapshot_s, time_s=times.tolist(),
                electron_temperature_eV=np.interp(
                    times, drive.time_s, drive.electron_temperature_eV,
                ).tolist(),
                electron_density_m3=np.interp(
                    times, drive.time_s, drive.electron_density_m3,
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

    def synthesize(self, req: VirtualPhysicsRequest) -> VirtualSynthesizeResponse:
        entry = self._synthesize_entry(req)
        self._put_cache(entry)
        ident = _entry_identity(entry)
        spec = entry.request.resolve_scientific_spec()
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
        if req.save_artifacts:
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
                        gaussian_sigma_m=entry.request.m2_gaussian_sigma_pm * 1e-12,
                        lorentz_hwhm_m=entry.request.m2_lorentz_hwhm_pm * 1e-12,
                    )
                except ValueError as error:
                    raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error
            submitted_payload: dict[str, object] = {
                "run_mode": "pure_physical_source",
                "physics": {
                    **entry.request.model_dump(mode="json"),
                    "save_artifacts": False,
                },
            }
            scope = {
                "scientific_scope": entry.scientific_scope,
                "missing_physics": entry.missing_physics,
                "review_status": entry.review_status,
                "coupling_regime": entry.coupling_regime,
                "n2_coupling_model": entry.n2_coupling_model,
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
                    "resolved_scientific_spec": spec.model_dump(mode="json"),
                    "identities": identities,
                    "scope": scope,
                    "sources": entry.source_sha256_by_role or {},
                    "line_counts": entry.line_counts,
                    "spectra": {name: spectrum_record(s) for name, s in spectra.items()},
                    "transient_source": (
                        None
                        if source_preview is None
                        else source_preview.model_dump(mode="json")
                    ),
                },
                manifest={
                    "run_mode": "pure_physical_source",
                    "species_mode": entry.species_mode,
                    "identities": identities,
                    "sources": entry.source_sha256_by_role or {},
                    "scope": scope,
                },
                transient_spectra=transient_spectra,
            )
        return VirtualSynthesizeResponse(
            physics_cache_id=entry.cache_id,
            species_mode=entry.species_mode,
            spectrum_sha256=entry.spectrum_sha256,
            source_identity=ident,
            line_counts=entry.line_counts,
            scientific_scope=entry.scientific_scope,
            review_status=entry.review_status,
            source_sha256_by_role=entry.source_sha256_by_role or {},
            missing_physics=entry.missing_physics, transient_source=entry.transient_preview,
            coupling_regime=entry.coupling_regime, n2_coupling_model=entry.n2_coupling_model,
            photon_energy_convention=entry.emergent.grid.photon_energy_convention.value,
            five_part_identity=five_part,
            domain_ledger=ledger,
            resolved_scientific_spec=spec.model_dump(mode="json"),
            run_id=run_id,
            artifacts=artifacts,
            spectrum=_spectrum_curves(
                entry.emergent.wavelength_m, entry.intrinsic.spectral_density,
                entry.emergent.spectral_density, species=entry.species_spectra,
            ),
        )

    def replay_run(self, run_id: str) -> VirtualReplayVerificationResponse:
        """Cold-cache deterministic replay and integrity check for saved R5 runs."""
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

        try:
            obs_req = VirtualObserveRequest.model_validate({**submitted, "save_artifacts": False})
        except (ValueError, TypeError) as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
        replayed_obs = self.observe(obs_req)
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

    def observe(self, req: VirtualObserveRequest) -> VirtualObserveResponse:
        entry: _CachedPhysicsEntry | None = None
        kinetics_recomputed = False
        if req.physics_cache_id is not None:
            entry = self._get_cache(req.physics_cache_id)
            if entry is not None and req.physics is not None:
                cached_cmp = entry.request.model_copy(update={"save_artifacts": False})
                req_cmp = req.physics.model_copy(update={"save_artifacts": False})
                if cached_cmp != req_cmp:
                    raise SimulatorInvalidRequestError("物理输入与缓存不一致，请重新合成物理源谱")
            if entry is None and (req.require_cached or req.physics is None):
                raise SimulatorNotFoundError(
                    "未找到对应的物理源谱缓存，请重新点击合成物理源谱或附带 physics 参数"
                )
        if entry is None:
            assert req.physics is not None
            entry = self._synthesize_entry(req.physics)
            self._put_cache(entry)
            kinetics_recomputed = True

        wl_src = entry.emergent.wavelength_m
        src_lo_nm = float(wl_src[0]) / _NM
        src_hi_nm = float(wl_src[-1]) / _NM

        if not req.instrument_enabled or req.instrument is None:
            cfg = VirtualInstrumentConfig(
                config_id="ideal-physical-off",
                label="无仪器（纯物理本征/出射谱）",
                mode="ideal",
                kind="ideal_spectrum",
                wavelength_medium=WavelengthMedium.VACUUM,
                band_min_nm=src_lo_nm,
                band_max_nm=src_hi_nm,
                n_channels=min(int(wl_src.size), 2048),
            )
            enabled = False
        else:
            cfg = req.instrument
            enabled = cfg.kind != "ideal_spectrum"

        if enabled:
            compat = evaluate_scientific_compatibility(entry.request.resolve_scientific_spec(), cfg)
            if not compat.compatible:
                raise SimulatorInvalidRequestError("；".join(compat.rejection_reasons))

        try:
            if entry.transient_source is not None and enabled:
                obs = self._observe_transient(entry, cfg, random_seed=req.random_seed)
            else:
                obs = observe_steady_spectrum_with_virtual_instrument(
                    entry.emergent, cfg, random_seed=req.random_seed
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
                    None if scan.sampled_counts_per_bin is None
                    else scan.sampled_counts_per_bin.tolist()
                ),
                peak_instantaneous_rate_counts_s=scan.peak_instantaneous_rate_counts_s.tolist(),
                trigger_delay_s=scan.trigger_delay_s,
                trigger_jitter_std_s=scan.trigger_jitter_std_s,
            )
        elif (iccd := obs.iccd_readout) is not None:
            gate_mean = _spectrum_curves(
                obs.source_wavelength_m, obs.emergent_spectral_density,
                obs.emergent_spectral_density, convolved=convolved,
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
                    None if iccd.sampled_readout is None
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

        hund_n2 = entry.species_mode == "n2_sps" or (
            entry.request.ar_n2 is not None and not entry.request.ar_n2.n2_use_triplet_reference
        )
        identity = _entry_identity(entry)
        full_observation_arrays = observation_arrays(obs)
        bound_observation = observation_identity(
            identity, config_sha256=cfg.config_sha256, seed=req.random_seed,
            observation=obs, arrays=full_observation_arrays,
        )
        spec = entry.request.resolve_scientific_spec()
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
            spectrum_sha256=entry.spectrum_sha256,
            source_identity=identity, observation_sha256=bound_observation,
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
            source_sha256_by_role=entry.source_sha256_by_role or {},
            missing_physics=entry.missing_physics, transient_source=entry.transient_preview,
            coupling_regime=entry.coupling_regime, n2_coupling_model=entry.n2_coupling_model,
            time_resolved_counts=time_resolved, gate_mean_spectrum=gate_mean,
            iccd_readout=iccd_readout,
            applicability_notes=_n2_applicability(cfg, obs.output_capability) if hund_n2 else (),
            line_counts=entry.line_counts,
            spectrum=_spectrum_curves(
                wl_src, entry.intrinsic.spectral_density, entry.emergent.spectral_density,
                convolved=convolved, species=entry.species_spectra,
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
        )
        if not req.save_artifacts:
            return response

        spectra = {"intrinsic": entry.intrinsic, "emergent": entry.emergent,
                   **(entry.species_spectra or {})}
        source_preview = entry.transient_preview
        transient_spectra = None
        if source_preview is not None and (transient := entry.transient_source) is not None:
            try:
                transient_spectra = transient_spectral_arrays(
                    transient.solution, transient.atomic, entry.emergent,
                    snapshot_s=source_preview.spectrum_time_s,
                    gaussian_sigma_m=entry.request.m2_gaussian_sigma_pm * 1e-12,
                    lorentz_hwhm_m=entry.request.m2_lorentz_hwhm_pm * 1e-12,
                )
            except ValueError as error:
                raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error
        scope = {
            "scientific_scope": entry.scientific_scope, "missing_physics": entry.missing_physics,
            "review_status": entry.review_status,
            "applicability_notes": response.applicability_notes,
            "coupling_regime": entry.coupling_regime, "n2_coupling_model": entry.n2_coupling_model,
            "simulation_assumption_only": True, "experimental_validation": False,
        }
        identities = {
            **identity.model_dump(mode="json"),
            "five_part_identity": five_part.model_dump(mode="json"),
            "domain_ledger": ledger.model_dump(mode="json"),
            "photon_energy_convention": entry.emergent.grid.photon_energy_convention.value,
            "observation_sha256": bound_observation,
            "instrument_config_sha256": cfg.config_sha256, "spectrum_sha256": entry.spectrum_sha256,
        }
        run_id, artifacts = self._artifacts.write(
            submitted={
                "physics": entry.request.model_dump(mode="json"),
                "instrument_enabled": req.instrument_enabled and req.instrument is not None,
                "instrument": cfg.model_dump(mode="json"), "random_seed": req.random_seed,
            },
            result={
                "identities": identities,
                "spectra": {name: spectrum_record(spec) for name, spec in spectra.items()},
                "transient_source": (
                    None if source_preview is None else source_preview.model_dump(mode="json")
                ),
                "transient_spectra": None if transient_spectra is None else {
                    "order": ["time_s", "wavelength_m"], "transfer": "optically_thin",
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
                    "temporal_regime": obs.temporal_regime, "capability": obs.output_capability,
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
                "identities": identities, "sources": entry.source_sha256_by_role or {},
                "science": scope, "instrument_configuration": cfg.model_dump(mode="json"),
            },
            transient_spectra=transient_spectra,
        )
        return response.model_copy(update={"run_id": run_id, "artifacts": artifacts})

    @property
    def archive_root(self) -> Path:
        return self._artifacts.root

    def artifact(self, run_id: str, name: str) -> Path:
        return self._artifacts.artifact(run_id, name)

    def _observe_transient(
        self, entry: _CachedPhysicsEntry, config: VirtualInstrumentConfig, *,
        random_seed: int | None,
    ) -> VirtualObservationResult:
        source = entry.transient_source
        assert source is not None
        if config.wavelength_medium != WavelengthMedium.VACUUM:
            raise ValueError("瞬态工作台仪器与源谱必须使用相同的真空波长介质")
        return observe_transient_solution_with_virtual_instrument(
            source.solution, source.atomic, line_of_sight_m=source.solution.line_of_sight_m,
            config=config, intrinsic_gaussian_sigma_m=entry.request.m2_gaussian_sigma_pm * 1e-12,
            intrinsic_lorentz_hwhm_m=entry.request.m2_lorentz_hwhm_pm * 1e-12,
            random_seed=random_seed,
        )

    def derive_optics(self, optics: GratingOpticsSpec) -> DerivedGratingOptics:
        try:
            return derive_grating_spectrometer_parameters(optics)
        except ValueError as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

    def save_config(self, req: SaveInstrumentConfigRequest) -> SaveInstrumentConfigResponse:
        with self._lock:
            target = self._config_file(req.config_id, create_dir=True)
            tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
            try:
                reject_linked_path(tmp)
                tmp.write_text(req.config.model_dump_json(indent=2), encoding="utf-8")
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
            config_sha256=req.config.config_sha256,
            relative_path=display_path(target),
            config=req.config,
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
