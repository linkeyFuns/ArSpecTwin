"""Broadband Ar I + Ar II (200-1100 nm) public-DB full-spectrum simulator service (Layers 1 & 2).

Parses local raw NIST ASD Ar I and optional Ar II exports via
``arspectwin.atomic.nist.snapshot_from_nist_asd_tsv`` with SHA-256 verification, delegates
intrinsic line synthesis to ``arspectwin.spectra.atomic.atomic_m1_spectrum`` on an adaptive
line-resolved wavelength grid, and optionally applies:
- Stage A1: Physical line broadening (thermal Doppler + natural + van der Waals + semi-empirical
  electron-impact Stark broadening, via ``arspectwin.spectra.broadening``).
- Stage A2: Uniform-slab line self-absorption optical depth tau(lambda) delegated to
  ``arspectwin.spectra.transfer.propagate_uniform_slab_on_grid`` via
  ``arspectwin.spectra.self_absorption`` (supporting Boltzmann lower levels or magnetron
  Ar I 4s metastable density override).
- Stage A3: Singly ionized Ar II broadband lines (NIST ASD) and electron-ion free-free +
  free-bound continuum emission (``arspectwin.spectra.continuum``).

Scientific boundaries (strictly preserved):
- All results are explicitly ``simulation_assumption_only`` and do NOT constitute LTE, Saha
  ionization equilibrium, full CR closure, real instrument calibration, or experimental validation.
- Real ``EXP-AR-v1.0.0`` experimental interfaces remain completely isolated.
"""

from __future__ import annotations

import csv
import io
import json
import math
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from threading import RLock
from typing import Any, Literal, cast

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import BaseModel, Field, model_validator
from scipy.constants import atomic_mass
from scipy.constants import k as boltzmann_k

from arspectwin import __version__
from arspectwin.atomic import file_sha256
from arspectwin.atomic.nist import snapshot_from_nist_asd_tsv
from arspectwin.instrument import load_general_spectrometer_config, simulate_general_spectrometer
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, Transition, WavelengthMedium
from arspectwin.spectra.atomic import atomic_m1_spectrum
from arspectwin.spectra.broadening import (
    compute_physical_broadening,
    thermal_doppler_sigma_m,
)
from arspectwin.spectra.continuum import electron_ion_continuum_spectrum
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from arspectwin.spectra.self_absorption import (
    apply_ar_i_4s_density_override,
    boltzmann_level_densities,
    compute_uniform_slab_self_absorption,
)
from backend.m1_simulator import (
    DEFAULT_INSTRUMENTS_DIR,
    InstrumentParametersOverride,
    InstrumentPresetSummary,
    M1ThroughputAuditSummary,
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
    _preset_summary,
    _sanitize_error,
    build_instrument_config,
    discover_instrument_presets,
)
from backend.runs import (
    PROJECT_ROOT,
    RUN_ID_PATTERN,
    RUNS_ROOT,
    display_path,
)

FloatArray = NDArray[np.float64]

# Standard atomic weight of natural argon (IUPAC): 39.948 u.
ARGON_ATOMIC_MASS_U = 39.948
ARGON_MASS_KG = ARGON_ATOMIC_MASS_U * float(atomic_mass)

# NIST ASD ground-state doublet of Ar II (3p^5 2P*_{3/2} and 2P*_{1/2}).
AR_II_GROUND_LEVELS: tuple[tuple[int, float], ...] = (
    (4, 0.0),
    (2, 0.177493),
)

DEFAULT_NIST_MANIFEST = PROJECT_ROOT / "data" / "manifests" / "ar_i_4p4s_650_950_v0.1.0.yaml"
DEFAULT_NIST_RAW = PROJECT_ROOT / "data" / "raw" / "nist_asd_ArI_nist_export_20260911.txt"
DEFAULT_AR_II_MANIFEST = (
    PROJECT_ROOT / "data" / "manifests" / "ar_ii_broadband_200_1100_v0.1.0.yaml"
)
DEFAULT_AR_II_RAW = PROJECT_ROOT / "data" / "raw" / "nist_asd_ArII_nist_export_20261207.txt"
DEFAULT_BROADBAND_RUNS_ROOT = RUNS_ROOT / "broadband-ar-i"

PopulationMode = Literal["boltzmann_neutral_gas", "boltzmann_upper_column"]
BroadeningMode = Literal["doppler_gas_temperature", "physical_plasma", "manual"]
SelfAbsorptionMode = Literal["none", "boltzmann_lower_levels", "explicit_4s_metastable_override"]
PhotonEnergyMode = Literal["hc_over_tabulated_wavelength", "level_energy_difference"]

BROADBAND_ARTIFACT_RELATIVE_PATHS: dict[str, tuple[str, ...]] = {
    "broadband-ar-i.manifest.json": ("output", "broadband-ar-i.manifest.json"),
    "broadband-ar-i.npz": ("output", "broadband-ar-i.npz"),
    "pixel-spectrum.csv": ("output", "pixel-spectrum.csv"),
    "line-ledger.csv": ("output", "line-ledger.csv"),
    "instrument-config.yaml": ("instrument-config.yaml",),
    "request.json": ("request.json",),
}

_PREVIEW_BINS = 2048


class BroadbandBandPreset(BaseModel):
    """Named wavelength window preset for broadband Ar I + Ar II exploration."""

    preset_id: str
    label: str
    wavelength_min_nm: float
    wavelength_max_nm: float
    description: str


DEFAULT_BAND_PRESETS: tuple[BroadbandBandPreset, ...] = (
    BroadbandBandPreset(
        preset_id="full_200_1100",
        label="全波段 200–1100 nm",
        wavelength_min_nm=200.0,
        wavelength_max_nm=1100.0,
        description="通用硅基阵列全波段（332 条 Ar I + 296 条 Ar II NIST 线）。",
    ),
    BroadbandBandPreset(
        preset_id="blue_violet_340_520",
        label="蓝紫离子线区 340–520 nm",
        wavelength_min_nm=340.0,
        wavelength_max_nm=520.0,
        description="Ar II 主强线（434.8/454.5/476.5/480.6/488.0 nm）与 Ar I 5p→4s 窗口。",
    ),
    BroadbandBandPreset(
        preset_id="red_nir_650_950",
        label="红–近红外 650–950 nm",
        wavelength_min_nm=650.0,
        wavelength_max_nm=950.0,
        description="Ar I 4p→4s 主诊断线与 4s 亚稳态自吸收重点窗口（750/763/811 nm）。",
    ),
    BroadbandBandPreset(
        preset_id="nir_900_1100",
        label="近红外 900–1100 nm",
        wavelength_min_nm=900.0,
        wavelength_max_nm=1100.0,
        description="长波 4p→4s（912/922/965/1047 nm）及高激发态近红外线。",
    ),
)


class BroadbandFamilyCount(BaseModel):
    """Transition count for one upper->lower subshell family in the full NIST catalog."""

    family: str
    line_count: int
    wavelength_min_nm: float
    wavelength_max_nm: float


class BroadbandFamilyRadiance(BaseModel):
    """Backend-computed radiance breakdown for one upper->lower subshell family."""

    family: str
    line_count: int
    in_band_line_count: int
    wavelength_min_nm: float
    wavelength_max_nm: float
    integrated_radiance_W_m2_sr: float
    radiance_fraction: float


class BroadbandDefaultAssumptions(BaseModel):
    """Default broadband plasma assumptions (backward-compatible Layer 1 defaults)."""

    population_mode: PopulationMode = "boltzmann_neutral_gas"
    excitation_temperature_eV: float = 0.70
    neutral_argon_density_m3: float = 1.0e20
    line_of_sight_m: float = 0.05
    total_upper_column_density_m2: float = 1.0e12
    broadening_mode: BroadeningMode = "doppler_gas_temperature"
    gas_temperature_K: float = 400.0
    electron_density_m3: float = 5.0e16
    electron_temperature_eV: float = 2.5
    include_natural_broadening: bool = True
    include_vdw_broadening: bool = True
    include_stark_broadening: bool = True
    intrinsic_gaussian_sigma_pm: float = 20.0
    intrinsic_lorentz_hwhm_pm: float = 0.0
    self_absorption_mode: SelfAbsorptionMode = "none"
    metastable_4s_density_m3: float = 5.0e16
    include_ar_ii: bool = False
    ar_ii_ion_fraction: float = 0.01
    ar_ii_excitation_temperature_eV: float = 1.8
    include_continuum: bool = False
    include_free_free: bool = True
    include_free_bound: bool = True
    continuum_gaunt_ff: float = 1.2
    continuum_biberman_xi_fb: float = 1.5
    wavelength_min_nm: float = 200.0
    wavelength_max_nm: float = 1100.0
    require_observed_wavelength: bool = False
    photon_energy_convention: PhotonEnergyMode = "hc_over_tabulated_wavelength"
    include_detector_noise: bool = False
    random_seed: int = 20261206


class BroadbandDischargePreset(BaseModel):
    """Named magnetron / baseline discharge preset populating plasma assumptions."""

    preset_id: str
    label: str
    description: str
    assumptions: BroadbandDefaultAssumptions


def default_discharge_presets(*, ar_ii_available: bool) -> list[BroadbandDischargePreset]:
    """Return curated magnetron sputtering (DCMS / HiPIMS) and Layer-1 baseline presets."""

    return [
        BroadbandDischargePreset(
            preset_id="dcms_typical",
            label="DCMS 直流磁控溅射（典型 0.55 Pa）",
            description=(
                "典型直流磁控溅射参数：p≈0.55 Pa，n_e=5×10¹⁶ m⁻³，开启 A1 物理展宽、"
                "A2 4s 亚稳态自吸收（n_4s=5×10¹⁶ m⁻³）与 A3 弱 Ar II + 连续谱。"
            ),
            assumptions=BroadbandDefaultAssumptions(
                population_mode="boltzmann_neutral_gas",
                excitation_temperature_eV=0.85,
                neutral_argon_density_m3=1.0e20,
                line_of_sight_m=0.05,
                broadening_mode="physical_plasma",
                gas_temperature_K=400.0,
                electron_density_m3=5.0e16,
                electron_temperature_eV=2.5,
                self_absorption_mode="explicit_4s_metastable_override",
                metastable_4s_density_m3=5.0e16,
                include_ar_ii=ar_ii_available,
                ar_ii_ion_fraction=5.0e-4,
                ar_ii_excitation_temperature_eV=1.4,
                include_continuum=True,
                wavelength_min_nm=200.0,
                wavelength_max_nm=1100.0,
            ),
        ),
        BroadbandDischargePreset(
            preset_id="hipims_peak",
            label="HiPIMS 高功率脉冲峰值（强电离）",
            description=(
                "高功率脉冲磁控溅射峰值工况：含气体稀疏化（T_g=700 K）、高电子密度 "
                "n_e=1.5×10¹⁹ m⁻³（显著斯塔克展宽与连续谱）、强 4s 自吸收与 10% Ar⁺ 离子线。"
            ),
            assumptions=BroadbandDefaultAssumptions(
                population_mode="boltzmann_neutral_gas",
                excitation_temperature_eV=1.35,
                neutral_argon_density_m3=5.0e19,
                line_of_sight_m=0.05,
                broadening_mode="physical_plasma",
                gas_temperature_K=700.0,
                electron_density_m3=1.5e19,
                electron_temperature_eV=3.5,
                self_absorption_mode="explicit_4s_metastable_override",
                metastable_4s_density_m3=1.5e17,
                include_ar_ii=ar_ii_available,
                ar_ii_ion_fraction=0.10,
                ar_ii_excitation_temperature_eV=2.2,
                include_continuum=True,
                wavelength_min_nm=200.0,
                wavelength_max_nm=1100.0,
            ),
        ),
        BroadbandDischargePreset(
            preset_id="layer1_ar_i_default",
            label="层次 1 纯 Ar I 光学薄基准",
            description="仅中性 Ar I（332 线）、热多普勒展宽、无自吸收/Ar II/连续谱的纯净基线。",
            assumptions=BroadbandDefaultAssumptions(),
        ),
    ]


class BroadbandArIStatusResponse(BaseModel):
    """Availability status of the local NIST raw exports for broadband Ar I + Ar II simulation."""

    available: bool
    ar_ii_available: bool = False
    simulation_assumption_only: bool = True
    message: str
    missing: list[str] = Field(default_factory=list)
    nist_raw_path: str
    nist_manifest_path: str
    nist_raw_sha256: str | None = None
    ar_ii_raw_path: str = ""
    ar_ii_manifest_path: str = ""
    ar_ii_raw_sha256: str | None = None
    total_transition_count_200_1100: int = 0
    observed_transition_count_200_1100: int = 0
    level_count_200_1100: int = 0
    ar_ii_transition_count_200_1100: int = 0
    ar_ii_level_count_200_1100: int = 0
    preset_count: int = 0


class BroadbandArICatalogResponse(BaseModel):
    """Catalog of public NIST Ar I / Ar II broadband lines, presets, and instrument presets."""

    simulation_assumption_only: bool = True
    experimental_interface_preserved: bool = True
    source_name: str
    source_version: str
    access_date: str
    review_status: str
    rights_status: str
    nist_raw_path: str
    nist_raw_sha256: str
    nist_manifest_path: str
    ar_ii_available: bool = False
    ar_ii_raw_path: str = ""
    ar_ii_raw_sha256: str | None = None
    ar_ii_manifest_path: str = ""
    ar_ii_transition_count: int = 0
    ar_ii_level_count: int = 0
    wavelength_medium: str
    total_transition_count: int
    observed_transition_count: int
    ritz_only_transition_count: int
    level_count: int
    actual_wavelength_min_nm: float
    actual_wavelength_max_nm: float
    families: list[BroadbandFamilyCount]
    band_presets: list[BroadbandBandPreset]
    discharge_presets: list[BroadbandDischargePreset]
    defaults: BroadbandDefaultAssumptions
    default_preset: str
    instrument_presets: list[InstrumentPresetSummary]
    scientific_boundaries: list[str]


class BroadbandArIRunRequest(BaseModel):
    """Plasma and instrument parameters for one Layer-1/Layer-2 broadband Ar I + Ar II run."""

    population_mode: PopulationMode = "boltzmann_neutral_gas"
    excitation_temperature_eV: float = Field(default=0.70, gt=0.1, le=10.0)
    neutral_argon_density_m3: float = Field(default=1.0e20, gt=0.0, le=1.0e26)
    line_of_sight_m: float = Field(default=0.05, gt=0.0, le=100.0)
    total_upper_column_density_m2: float = Field(default=1.0e12, gt=0.0, le=1.0e26)
    broadening_mode: BroadeningMode = "doppler_gas_temperature"
    gas_temperature_K: float = Field(default=400.0, ge=100.0, le=20000.0)
    electron_density_m3: float = Field(default=5.0e16, ge=0.0, le=1.0e24)
    electron_temperature_eV: float = Field(default=2.5, gt=0.1, le=25.0)
    include_natural_broadening: bool = True
    include_vdw_broadening: bool = True
    include_stark_broadening: bool = True
    intrinsic_gaussian_sigma_pm: float = Field(default=20.0, ge=0.0, le=500.0)
    intrinsic_lorentz_hwhm_pm: float = Field(default=0.0, ge=0.0, le=500.0)
    self_absorption_mode: SelfAbsorptionMode = "none"
    metastable_4s_density_m3: float = Field(default=5.0e16, ge=0.0, le=1.0e22)
    include_ar_ii: bool = False
    ar_ii_ion_fraction: float = Field(default=0.01, gt=0.0, le=10.0)
    ar_ii_excitation_temperature_eV: float = Field(default=1.8, gt=0.2, le=15.0)
    include_continuum: bool = False
    include_free_free: bool = True
    include_free_bound: bool = True
    continuum_gaunt_ff: float = Field(default=1.2, ge=0.0, le=10.0)
    continuum_biberman_xi_fb: float = Field(default=1.5, ge=0.0, le=10.0)
    wavelength_min_nm: float = Field(default=200.0, ge=190.0, lt=1100.0)
    wavelength_max_nm: float = Field(default=1100.0, gt=200.0, le=1150.0)
    require_observed_wavelength: bool = False
    photon_energy_convention: PhotonEnergyMode = "hc_over_tabulated_wavelength"
    include_detector_noise: bool = False
    random_seed: int = Field(default=20261206, ge=0, le=2**31 - 1)
    instrument_preset: str = "generic_silicon_oes_v1"
    instrument_overrides: InstrumentParametersOverride | None = None

    @model_validator(mode="after")
    def _validate_parameters(self) -> BroadbandArIRunRequest:
        if self.wavelength_max_nm <= self.wavelength_min_nm:
            raise ValueError("wavelength_max_nm must exceed wavelength_min_nm")
        if (
            self.broadening_mode == "manual"
            and self.intrinsic_gaussian_sigma_pm == 0.0
            and self.intrinsic_lorentz_hwhm_pm == 0.0
        ):
            raise ValueError(
                "manual broadening requires intrinsic_gaussian_sigma_pm > 0 or "
                "intrinsic_lorentz_hwhm_pm > 0"
            )
        if (
            self.self_absorption_mode == "boltzmann_lower_levels"
            and self.population_mode != "boltzmann_neutral_gas"
        ):
            raise ValueError(
                "boltzmann_lower_levels self-absorption requires population_mode="
                "'boltzmann_neutral_gas' so neutral density and line_of_sight_m are defined"
            )
        return self


class BroadbandLineRow(BaseModel):
    """Per-transition broadband Ar I / Ar II radiance, broadening, and optical depth."""

    transition_id: str
    species: str = "Ar I"
    wavelength_nm: float
    wavelength_kind: str
    family: str
    upper_level_id: str
    upper_configuration: str
    upper_term: str
    upper_j: str
    lower_configuration: str
    lower_term: str
    lower_j: str
    upper_energy_eV: float
    upper_degeneracy: int
    einstein_a_s: float
    gaussian_sigma_pm: float
    lorentz_hwhm_pm: float
    integrated_radiance_W_m2_sr: float
    radiance_fraction: float
    line_center_optical_depth: float = 0.0
    line_center_transmission: float = 1.0
    within_detector_band: bool


class BroadbandArIRunResponse(BaseModel):
    """Full traceable output of one Layer-1/Layer-2 broadband Ar I + Ar II simulation."""

    run_id: str
    status: str
    simulation_assumption_only: bool = True
    experimental_validation: bool = False
    species: str = "Ar I"
    population_mode: PopulationMode
    broadening_mode: BroadeningMode
    self_absorption_mode: SelfAbsorptionMode = "none"
    photon_energy_convention: PhotonEnergyMode
    wavelength_medium: str
    include_detector_noise: bool
    random_seed: int | None
    excitation_temperature_eV: float
    gas_temperature_K: float | None
    neutral_argon_density_m3: float | None
    line_of_sight_m: float | None
    electron_density_m3: float | None = None
    electron_temperature_eV: float | None = None
    equivalent_ideal_gas_pressure_Pa: float | None
    truncated_partition_function: float | None
    effective_total_upper_column_density_m2: float
    doppler_sigma_min_pm: float
    doppler_sigma_max_pm: float
    lorentz_hwhm_pm: float
    natural_hwhm_max_pm: float = 0.0
    vdw_hwhm_max_pm: float = 0.0
    stark_hwhm_max_pm: float = 0.0
    total_lorentz_hwhm_max_pm: float = 0.0
    stark_model_tag: str | None = None
    max_line_center_optical_depth: float = 0.0
    optically_thick_line_count: int = 0
    inverted_line_count: int = 0
    thin_total_radiance_W_m2_sr: float = 0.0
    emergent_total_radiance_W_m2_sr: float = 0.0
    self_absorption_transmission_ratio: float = 1.0
    include_ar_ii: bool = False
    ar_ii_ion_fraction: float | None = None
    ar_ii_excitation_temperature_eV: float | None = None
    ar_i_line_count: int = 0
    ar_ii_line_count: int = 0
    ar_i_integrated_radiance_W_m2_sr: float = 0.0
    ar_ii_integrated_radiance_W_m2_sr: float = 0.0
    include_continuum: bool = False
    continuum_free_free_radiance_W_m2_sr: float = 0.0
    continuum_free_bound_radiance_W_m2_sr: float = 0.0
    continuum_integrated_radiance_W_m2_sr: float = 0.0
    nist_raw_path: str
    nist_raw_sha256: str
    ar_ii_raw_path: str | None = None
    ar_ii_raw_sha256: str | None = None
    instrument_model_id: str
    instrument_preset: str
    instrument_config_sha256: str
    manifest_sha256: str
    arrays_sha256: str
    pixel_csv_sha256: str
    line_ledger_csv_sha256: str
    wavelength_min_nm: float
    wavelength_max_nm: float
    source_grid_points: int
    pixel_count: int
    total_line_count: int
    in_band_line_count: int
    observed_line_count: int
    ritz_only_line_count: int
    level_count: int
    saturated_pixel_count: int
    bad_pixel_count: int
    peak_detector_counts: float
    peak_expected_linear_counts: float
    full_well_counts: float
    total_integrated_line_radiance_W_m2_sr: float
    source_quadrature_relative_error: float
    spectral_throughput_audit: M1ThroughputAuditSummary
    families: list[BroadbandFamilyRadiance]
    lines: list[BroadbandLineRow]
    intrinsic_wavelength_nm: list[float]
    intrinsic_spectral_density_W_m2_sr_nm: list[float]
    pixel_centers_nm: list[float]
    expected_linear_counts: list[float]
    detector_counts: list[float]
    saturated_mask: list[bool]
    artifacts: list[str]
    scientific_boundaries: list[str]


class BroadbandArIValidateResponse(BaseModel):
    """Independent SHA-256 and array integrity validation result for a saved broadband run."""

    run_id: str
    status: str
    source_grid_points: int
    pixel_count: int
    total_line_count: int
    manifest_sha256: str
    arrays_sha256: str
    pixel_csv_sha256: str
    line_ledger_csv_sha256: str
    instrument_config_sha256: str
    nist_raw_sha256: str


@dataclass(frozen=True)
class _ManifestMeta:
    source_name: str
    source_version: str
    access_date: date
    review_status: str
    rights_status: str
    expected_raw_sha256: str | None


def _outer_subshell(configuration: str | None) -> str:
    text = (configuration or "").strip()
    return text.split(".")[-1].strip() if "." in text else text


def classify_transition_family(
    upper_configuration: str | None,
    lower_configuration: str | None,
    *,
    species: str = "Ar I",
) -> str:
    """Group Ar I / Ar II transitions into clean outer-subshell families."""

    upper = _outer_subshell(upper_configuration)
    lower = _outer_subshell(lower_configuration)
    prefix = f"{species} " if species != "Ar I" else ""
    if lower == "4s":
        if upper == "4p":
            return f"{prefix}4p -> 4s"
        if upper == "5p":
            return f"{prefix}5p -> 4s"
        if upper.endswith("p"):
            return f"{prefix}np(n>=6) -> 4s"
    if lower == "4p":
        if upper.endswith("d"):
            return f"{prefix}nd -> 4p"
        if upper.endswith("s"):
            return f"{prefix}ns -> 4p"
    return f"{prefix}{upper} -> {lower}"


def doppler_gaussian_sigma_m(wavelength_m: FloatArray, gas_temperature_K: float) -> FloatArray:
    """Thermal Doppler Gaussian standard deviation in metres for Ar I / Ar II."""

    return thermal_doppler_sigma_m(wavelength_m, gas_temperature_K)


def truncated_boltzmann_upper_column_density(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    *,
    excitation_temperature_eV: float,
    neutral_argon_density_m3: float,
    line_of_sight_m: float,
    species: str = "Ar I",
) -> tuple[float, float]:
    """Derive total upper-level column density from species density via truncated Z(T_exc).

    For Ar I, includes ground state 3p6 1S0 (g=1, E=0). For Ar II, includes ground doublet
    3p5 2P*3/2 (g=4, E=0) and 2P*1/2 (g=2, E=0.177493 eV) when not already in snapshot.
    """

    if not math.isfinite(excitation_temperature_eV) or excitation_temperature_eV <= 0.0:
        raise ValueError("excitation_temperature_eV must be positive and finite")
    if not math.isfinite(neutral_argon_density_m3) or neutral_argon_density_m3 <= 0.0:
        raise ValueError("neutral_argon_density_m3 must be positive and finite")
    if not math.isfinite(line_of_sight_m) or line_of_sight_m <= 0.0:
        raise ValueError("line_of_sight_m must be positive and finite")

    levels_by_id = {level.level_id: level for level in snapshot.levels}
    has_ground = any(level.energy_eV == 0.0 for level in snapshot.levels)
    if has_ground:
        z_trunc = 0.0
    elif species.strip().upper() == "AR II":
        z_trunc = sum(
            float(g_val) * math.exp(-e_val / excitation_temperature_eV)
            for g_val, e_val in AR_II_GROUND_LEVELS
        )
    else:
        z_trunc = 1.0

    for level in snapshot.levels:
        z_trunc += float(level.degeneracy) * math.exp(-level.energy_eV / excitation_temperature_eV)

    upper_ids = sorted({transition.upper_level_id for transition in transitions})
    upper_sum = 0.0
    for level_id in upper_ids:
        lvl = levels_by_id[level_id]
        upper_sum += float(lvl.degeneracy) * math.exp(-lvl.energy_eV / excitation_temperature_eV)

    total_upper_col = neutral_argon_density_m3 * line_of_sight_m * (upper_sum / z_trunc)
    if not math.isfinite(total_upper_col) or total_upper_col <= 0.0:
        raise ValueError(
            f"derived upper-level column density for {species} underflowed or is non-positive; "
            "increase excitation_temperature_eV"
        )
    return float(total_upper_col), float(z_trunc)


def build_broadband_source_grid(
    wavelength_min_m: float,
    wavelength_max_m: float,
    centers_m: FloatArray,
    sigmas_m: FloatArray,
    gammas_m: FloatArray,
    *,
    min_ilsf_fwhm_m: float,
) -> FloatArray:
    """Build a strictly increasing adaptive non-uniform grid resolving narrow cores and ILSF."""

    span = wavelength_max_m - wavelength_min_m
    bg_step = min(min_ilsf_fwhm_m / 6.0, 0.05e-9)
    bg_count = int(min(max(math.ceil(span / bg_step) + 1, 4001), 30001))
    chunks: list[FloatArray] = [np.linspace(wavelength_min_m, wavelength_max_m, bg_count)]

    gauss_offsets = np.linspace(-8.0, 8.0, 33, dtype=np.float64)
    lorentz_core = np.linspace(-8.0, 8.0, 25, dtype=np.float64)
    lorentz_wing_pos = np.array([10.0, 15.0, 24.0, 40.0, 70.0, 130.0], dtype=np.float64)
    lorentz_offsets = np.concatenate((-lorentz_wing_pos[::-1], lorentz_core, lorentz_wing_pos))

    for center, sigma, gamma in zip(centers_m, sigmas_m, gammas_m, strict=True):
        if sigma > 0.0:
            pts = center + gauss_offsets * sigma
            pts = pts[(pts > wavelength_min_m) & (pts < wavelength_max_m)]
            if pts.size:
                chunks.append(pts)
        if gamma > 0.0 and gamma >= 0.05 * max(sigma, 1.0e-15):
            pts = center + lorentz_offsets * gamma
            pts = pts[(pts > wavelength_min_m) & (pts < wavelength_max_m)]
            if pts.size:
                chunks.append(pts)

    merged = np.unique(np.concatenate(chunks))
    keep = np.concatenate(([True], np.diff(merged) > 1.0e-16))
    result = np.asarray(merged[keep], dtype=np.float64)
    if result[0] > wavelength_min_m:
        result = np.concatenate(([wavelength_min_m], result))
    else:
        result[0] = wavelength_min_m
    if result[-1] < wavelength_max_m:
        result = np.concatenate((result, [wavelength_max_m]))
    else:
        result[-1] = wavelength_max_m
    return result


def build_uniform_peak_envelope(
    wavelength_nm: FloatArray,
    density_per_nm: FloatArray,
    plot_min_nm: float,
    plot_max_nm: float,
    *,
    num_bins: int = _PREVIEW_BINS,
) -> tuple[list[float], list[float]]:
    """Bin a non-uniform spectrum onto a uniform wavelength grid using per-bin peak envelope."""

    edges = np.linspace(plot_min_nm, plot_max_nm, num_bins + 1, dtype=np.float64)
    centers = 0.5 * (edges[:-1] + edges[1:])
    baseline = np.interp(centers, wavelength_nm, density_per_nm)
    values = np.asarray(baseline, dtype=np.float64).copy()

    in_range = (wavelength_nm >= plot_min_nm) & (wavelength_nm <= plot_max_nm)
    if np.any(in_range):
        wl_sub = wavelength_nm[in_range]
        val_sub = density_per_nm[in_range]
        idx = np.clip(
            np.floor((wl_sub - plot_min_nm) / (plot_max_nm - plot_min_nm) * num_bins).astype(
                np.int64
            ),
            0,
            num_bins - 1,
        )
        np.maximum.at(values, idx, val_sub)

    return [float(v) for v in centers], [float(v) for v in values]


def _scientific_boundaries() -> list[str]:
    return [
        (
            "本工具支持层次 1（Ar I 薄极限）与层次 2（磁控溅射物理展宽 / 均匀平板自吸收 / "
            "NIST Ar II 离子线 / 连续谱），全部结果标记为 simulation_assumption_only，"
            "不构成真实仪器标定或实验验证。"
        ),
        (
            "Ar I 与 Ar II 布居均采用独立有效玻尔兹曼截断配分函数参数化，离子占比为受控"
            "输入假设，不构成 LTE、Saha 电离平衡或完整 CR 闭合证明。"
        ),
        (
            "A1 电子斯塔克展宽为半经验量级标度（semi_empirical_scaling），非逐线 Griem/"
            "Konjevic 实验表；A2 自吸收为均匀无散射平板近似（propagate_uniform_slab_on_grid）。"
        ),
        (
            "A3 连续谱采用电子–离子自由–自由轫致辐射与常量 Biberman xi_fb 自由–束缚近似；"
            "真实实验接口 EXP-AR-v1.0.0 保持独立未改动。"
        ),
    ]


class BroadbandArISimulatorService:
    """Stateful service loading verified NIST raw Ar I / Ar II data and managing broadband runs."""

    def __init__(
        self,
        *,
        nist_raw_path: Path = DEFAULT_NIST_RAW,
        nist_manifest_path: Path = DEFAULT_NIST_MANIFEST,
        ar_ii_raw_path: Path = DEFAULT_AR_II_RAW,
        ar_ii_manifest_path: Path = DEFAULT_AR_II_MANIFEST,
        instruments_dir: Path = DEFAULT_INSTRUMENTS_DIR,
        runs_root: Path = DEFAULT_BROADBAND_RUNS_ROOT,
        expected_raw_sha256: str | None = None,
        expected_ar_ii_sha256: str | None = None,
    ) -> None:
        self._nist_raw_path = nist_raw_path
        self._nist_manifest_path = nist_manifest_path
        self._ar_ii_raw_path = ar_ii_raw_path
        self._ar_ii_manifest_path = ar_ii_manifest_path
        self._instruments_dir = instruments_dir
        self._runs_root = runs_root
        self._explicit_sha256 = expected_raw_sha256
        self._explicit_ar_ii_sha256 = expected_ar_ii_sha256
        self._lock = RLock()
        self._cached_meta: _ManifestMeta | None = None
        self._cached_full_snapshot: AtomicSnapshot | None = None
        self._cached_raw_sha256: str | None = None
        self._cached_ar_ii_meta: _ManifestMeta | None = None
        self._cached_ar_ii_snapshot: AtomicSnapshot | None = None
        self._cached_ar_ii_raw_sha256: str | None = None

    def _load_manifest_meta(
        self,
        manifest_path: Path,
        explicit_sha: str | None,
        default_date: date,
    ) -> _ManifestMeta:
        if explicit_sha is not None or not manifest_path.is_file():
            return _ManifestMeta(
                source_name="NIST Atomic Spectra Database",
                source_version="5.12",
                access_date=default_date,
                review_status="machine_parsed_pending_human_review",
                rights_status="review_required_before_redistribution_or_commercial_use",
                expected_raw_sha256=explicit_sha,
            )
        raw_obj = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(raw_obj, dict):
            raise SimulatorUnavailableError("NIST manifest must be a YAML mapping")
        data = cast(dict[str, Any], raw_obj)
        source_obj = cast(dict[str, Any], data.get("source", {}))
        raw_artifact = cast(dict[str, Any], data.get("raw_artifact", {}))
        raw_date = source_obj.get("access_date", default_date.isoformat())
        parsed_date = raw_date if isinstance(raw_date, date) else date.fromisoformat(str(raw_date))
        expected_sha = raw_artifact.get("sha256")
        return _ManifestMeta(
            source_name=str(source_obj.get("name", "NIST Atomic Spectra Database")),
            source_version=str(source_obj.get("database_version", "5.12")),
            access_date=parsed_date,
            review_status=str(data.get("review_status", "machine_parsed_pending_human_review")),
            rights_status=str(
                source_obj.get(
                    "rights_status", "review_required_before_redistribution_or_commercial_use"
                )
            ),
            expected_raw_sha256=str(expected_sha) if expected_sha else None,
        )

    def _missing_files(self) -> list[str]:
        missing: list[str] = []
        if not self._nist_raw_path.is_file():
            missing.append(display_path(self._nist_raw_path))
        if not self._instruments_dir.is_dir():
            missing.append(display_path(self._instruments_dir))
        return missing

    def _load_full_snapshot(self) -> tuple[AtomicSnapshot, _ManifestMeta, str]:
        with self._lock:
            missing = self._missing_files()
            if missing:
                raise SimulatorUnavailableError(
                    "缺少宽波段 Ar I 模拟所需的本地公开 NIST 数据或仪器模板：" + ", ".join(missing)
                )
            meta = self._load_manifest_meta(
                self._nist_manifest_path, self._explicit_sha256, date(2026, 9, 11)
            )
            actual_sha = file_sha256(self._nist_raw_path)
            if (
                self._cached_full_snapshot is not None
                and self._cached_meta == meta
                and self._cached_raw_sha256 == actual_sha
            ):
                return self._cached_full_snapshot, meta, actual_sha

            try:
                snapshot = snapshot_from_nist_asd_tsv(
                    self._nist_raw_path,
                    wavelength_min_nm=200.0,
                    wavelength_max_nm=1100.0,
                    access_date=meta.access_date,
                    source_version=meta.source_version,
                    only_4p_to_4s=False,
                    require_observed_wavelength=False,
                    expected_sha256=meta.expected_raw_sha256,
                    species="Ar I",
                )
            except Exception as error:
                raise SimulatorUnavailableError(_sanitize_error(error)) from error

            self._cached_meta = meta
            self._cached_full_snapshot = snapshot
            self._cached_raw_sha256 = actual_sha
            return snapshot, meta, actual_sha

    def _load_ar_ii_snapshot(self) -> tuple[AtomicSnapshot, _ManifestMeta, str]:
        with self._lock:
            if not self._ar_ii_raw_path.is_file():
                raise SimulatorUnavailableError(
                    "本地缺少 NIST Ar II 原始导出文件（不入版本库，缺失时显式拒绝）："
                    + display_path(self._ar_ii_raw_path)
                )
            meta = self._load_manifest_meta(
                self._ar_ii_manifest_path, self._explicit_ar_ii_sha256, date(2026, 12, 7)
            )
            actual_sha = file_sha256(self._ar_ii_raw_path)
            if (
                self._cached_ar_ii_snapshot is not None
                and self._cached_ar_ii_meta == meta
                and self._cached_ar_ii_raw_sha256 == actual_sha
            ):
                return self._cached_ar_ii_snapshot, meta, actual_sha

            try:
                snapshot = snapshot_from_nist_asd_tsv(
                    self._ar_ii_raw_path,
                    wavelength_min_nm=200.0,
                    wavelength_max_nm=1100.0,
                    access_date=meta.access_date,
                    source_version=meta.source_version,
                    only_4p_to_4s=False,
                    require_observed_wavelength=False,
                    expected_sha256=meta.expected_raw_sha256,
                    species="Ar II",
                )
            except Exception as error:
                raise SimulatorUnavailableError(_sanitize_error(error)) from error

            self._cached_ar_ii_meta = meta
            self._cached_ar_ii_snapshot = snapshot
            self._cached_ar_ii_raw_sha256 = actual_sha
            return snapshot, meta, actual_sha

    def _try_load_ar_ii(self) -> tuple[AtomicSnapshot, _ManifestMeta, str] | None:
        if not self._ar_ii_raw_path.is_file():
            return None
        try:
            return self._load_ar_ii_snapshot()
        except SimulatorUnavailableError:
            return None

    def _presets(self) -> dict[str, Any]:
        presets = discover_instrument_presets(self._instruments_dir, medium="air")
        if not presets:
            raise SimulatorUnavailableError(
                f"在 {display_path(self._instruments_dir)} 未找到可用的 air 介质通用光谱仪模板。"
            )
        return presets

    def status(self) -> BroadbandArIStatusResponse:
        missing = self._missing_files()
        raw_rel = display_path(self._nist_raw_path)
        manifest_rel = display_path(self._nist_manifest_path)
        ar_ii_raw_rel = display_path(self._ar_ii_raw_path)
        ar_ii_manifest_rel = display_path(self._ar_ii_manifest_path)
        if missing:
            return BroadbandArIStatusResponse(
                available=False,
                ar_ii_available=False,
                message=(
                    "本地公开 NIST Ar I 原始导出文件未就绪（原始数据不入版本库，"
                    "缺失时显式 blocked，不伪造光谱）。"
                ),
                missing=missing,
                nist_raw_path=raw_rel,
                nist_manifest_path=manifest_rel,
                ar_ii_raw_path=ar_ii_raw_rel,
                ar_ii_manifest_path=ar_ii_manifest_rel,
            )
        try:
            snapshot, _, raw_sha = self._load_full_snapshot()
            presets = self._presets()
        except SimulatorUnavailableError as error:
            return BroadbandArIStatusResponse(
                available=False,
                ar_ii_available=False,
                message=str(error),
                missing=[raw_rel],
                nist_raw_path=raw_rel,
                nist_manifest_path=manifest_rel,
                ar_ii_raw_path=ar_ii_raw_rel,
                ar_ii_manifest_path=ar_ii_manifest_rel,
            )
        observed_count = sum(
            1 for t in snapshot.transitions if t.wavelength_kind.value == "observed"
        )
        ar_ii_loaded = self._try_load_ar_ii()
        ar_ii_available = ar_ii_loaded is not None
        ar_ii_sha = ar_ii_loaded[2] if ar_ii_loaded is not None else None
        ar_ii_lines = len(ar_ii_loaded[0].transitions) if ar_ii_loaded is not None else 0
        ar_ii_levels = len(ar_ii_loaded[0].levels) if ar_ii_loaded is not None else 0
        ar_ii_note = (
            f"；Ar II 公开导出就绪（{ar_ii_lines} 条线 / {ar_ii_levels} 能级）"
            if ar_ii_available
            else "；本地未检出 Ar II 原始导出（Ar II 选项将显式 blocked）"
        )
        return BroadbandArIStatusResponse(
            available=True,
            ar_ii_available=ar_ii_available,
            message=(
                f"已校验本地 NIST Ar I 公开导出（SHA-256 匹配）：200–1100 nm 共 "
                f"{len(snapshot.transitions)} 条跃迁线（{observed_count} 条实测波长）、"
                f"{len(snapshot.levels)} 个能级，{len(presets)} 个通用光谱仪预设就绪"
                + ar_ii_note
                + "。"
            ),
            missing=[],
            nist_raw_path=raw_rel,
            nist_manifest_path=manifest_rel,
            nist_raw_sha256=raw_sha,
            ar_ii_raw_path=ar_ii_raw_rel,
            ar_ii_manifest_path=ar_ii_manifest_rel,
            ar_ii_raw_sha256=ar_ii_sha,
            total_transition_count_200_1100=len(snapshot.transitions),
            observed_transition_count_200_1100=observed_count,
            level_count_200_1100=len(snapshot.levels),
            ar_ii_transition_count_200_1100=ar_ii_lines,
            ar_ii_level_count_200_1100=ar_ii_levels,
            preset_count=len(presets),
        )

    def catalog(self) -> BroadbandArICatalogResponse:
        snapshot, meta, raw_sha = self._load_full_snapshot()
        presets = self._presets()
        ar_ii_loaded = self._try_load_ar_ii()
        ar_ii_available = ar_ii_loaded is not None
        levels_by_id = {lvl.level_id: lvl for lvl in snapshot.levels}
        family_buckets: dict[str, list[float]] = {}
        for tr in snapshot.transitions:
            fam = classify_transition_family(
                levels_by_id[tr.upper_level_id].configuration,
                levels_by_id[tr.lower_level_id].configuration,
                species="Ar I",
            )
            family_buckets.setdefault(fam, []).append(tr.wavelength_nm)

        families = sorted(
            (
                BroadbandFamilyCount(
                    family=fam,
                    line_count=len(wls),
                    wavelength_min_nm=min(wls),
                    wavelength_max_nm=max(wls),
                )
                for fam, wls in family_buckets.items()
            ),
            key=lambda item: (-item.line_count, item.family),
        )
        observed_count = sum(
            1 for t in snapshot.transitions if t.wavelength_kind.value == "observed"
        )
        all_wls = [t.wavelength_nm for t in snapshot.transitions]
        default_preset = (
            "generic_silicon_oes_v1"
            if "generic_silicon_oes_v1" in presets
            else next(iter(presets))
        )
        return BroadbandArICatalogResponse(
            source_name=meta.source_name,
            source_version=meta.source_version,
            access_date=meta.access_date.isoformat(),
            review_status=meta.review_status,
            rights_status=meta.rights_status,
            nist_raw_path=display_path(self._nist_raw_path),
            nist_raw_sha256=raw_sha,
            nist_manifest_path=display_path(self._nist_manifest_path),
            ar_ii_available=ar_ii_available,
            ar_ii_raw_path=display_path(self._ar_ii_raw_path),
            ar_ii_raw_sha256=ar_ii_loaded[2] if ar_ii_loaded is not None else None,
            ar_ii_manifest_path=display_path(self._ar_ii_manifest_path),
            ar_ii_transition_count=len(ar_ii_loaded[0].transitions) if ar_ii_loaded else 0,
            ar_ii_level_count=len(ar_ii_loaded[0].levels) if ar_ii_loaded else 0,
            wavelength_medium=WavelengthMedium.AIR.value,
            total_transition_count=len(snapshot.transitions),
            observed_transition_count=observed_count,
            ritz_only_transition_count=len(snapshot.transitions) - observed_count,
            level_count=len(snapshot.levels),
            actual_wavelength_min_nm=min(all_wls),
            actual_wavelength_max_nm=max(all_wls),
            families=families,
            band_presets=list(DEFAULT_BAND_PRESETS),
            discharge_presets=default_discharge_presets(ar_ii_available=ar_ii_available),
            defaults=BroadbandDefaultAssumptions(),
            default_preset=default_preset,
            instrument_presets=[_preset_summary(pid, loaded) for pid, loaded in presets.items()],
            scientific_boundaries=_scientific_boundaries(),
        )

    def _run_dir(self, run_id: str) -> Path:
        if not RUN_ID_PATTERN.match(run_id):
            raise SimulatorInvalidRequestError(f"invalid run_id: {run_id!r}")
        root = self._runs_root.resolve()
        candidate = (root / run_id).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as error:
            raise SimulatorInvalidRequestError(f"invalid run_id path: {run_id!r}") from error
        return candidate

    def run(self, request: BroadbandArIRunRequest) -> BroadbandArIRunResponse:
        full_snapshot, meta, raw_sha = self._load_full_snapshot()
        presets = self._presets()
        if request.instrument_preset not in presets:
            raise SimulatorInvalidRequestError(
                f"unknown instrument preset {request.instrument_preset!r}; available: "
                + ", ".join(presets)
            )
        preset = presets[request.instrument_preset]

        ar_ii_snapshot: AtomicSnapshot | None = None
        ar_ii_raw_sha: str | None = None
        if request.include_ar_ii:
            ar_ii_snapshot, _, ar_ii_raw_sha = self._load_ar_ii_snapshot()

        overrides = request.instrument_overrides
        if overrides is None:
            effective_overrides = InstrumentParametersOverride(
                wavelength_min_nm=request.wavelength_min_nm,
                wavelength_max_nm=request.wavelength_max_nm,
            )
        else:
            override_dict = overrides.model_dump(mode="python")
            if override_dict["wavelength_min_nm"] is None:
                override_dict["wavelength_min_nm"] = request.wavelength_min_nm
            if override_dict["wavelength_max_nm"] is None:
                override_dict["wavelength_max_nm"] = request.wavelength_max_nm
            effective_overrides = InstrumentParametersOverride.model_validate(override_dict)

        try:
            instrument_cfg = build_instrument_config(preset, effective_overrides)
            instrument_model = instrument_cfg.to_model()
        except Exception as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error

        if instrument_model.wavelength_medium is not WavelengthMedium.AIR:
            raise SimulatorInvalidRequestError(
                "broadband Ar I/II (200-1100 nm) requires an air-medium spectrometer configuration"
            )

        det_min_nm = float(instrument_model.pixel_edges_m[0]) * 1.0e9
        det_max_nm = float(instrument_model.pixel_edges_m[-1]) * 1.0e9
        win_min_nm = min(request.wavelength_min_nm, det_min_nm)
        win_max_nm = max(request.wavelength_max_nm, det_max_nm)

        selected_ar_i = tuple(
            tr
            for tr in full_snapshot.transitions
            if win_min_nm <= tr.wavelength_nm <= win_max_nm
            and (
                not request.require_observed_wavelength
                or tr.wavelength_kind.value == "observed"
            )
        )
        selected_ar_ii: tuple[Transition, ...] = ()
        if ar_ii_snapshot is not None:
            selected_ar_ii = tuple(
                tr
                for tr in ar_ii_snapshot.transitions
                if win_min_nm <= tr.wavelength_nm <= win_max_nm
                and (
                    not request.require_observed_wavelength
                    or tr.wavelength_kind.value == "observed"
                )
            )
        if not selected_ar_i and not selected_ar_ii:
            raise SimulatorInvalidRequestError(
                f"在波段 [{win_min_nm:.2f}, {win_max_nm:.2f}] nm 内没有符合条件的 NIST 谱线。"
            )

        levels_by_id: dict[str, AtomicLevel] = {
            lvl.level_id: lvl for lvl in full_snapshot.levels
        }
        if ar_ii_snapshot is not None:
            for lvl in ar_ii_snapshot.levels:
                levels_by_id[lvl.level_id] = lvl

        try:
            # --- Population assumptions for Ar I and optional Ar II ---
            if request.population_mode == "boltzmann_neutral_gas":
                effective_upper_col, z_trunc = (
                    truncated_boltzmann_upper_column_density(
                        full_snapshot,
                        selected_ar_i,
                        excitation_temperature_eV=request.excitation_temperature_eV,
                        neutral_argon_density_m3=request.neutral_argon_density_m3,
                        line_of_sight_m=request.line_of_sight_m,
                        species="Ar I",
                    )
                    if selected_ar_i
                    else (0.0, 1.0)
                )
                neutral_density_out: float | None = request.neutral_argon_density_m3
                los_out: float | None = request.line_of_sight_m
                z_trunc_out: float | None = z_trunc
                pressure_pa: float | None = (
                    float(
                        request.neutral_argon_density_m3
                        * float(boltzmann_k)
                        * request.gas_temperature_K
                    )
                    if request.broadening_mode != "manual"
                    else None
                )
                ar_ii_ion_density_m3 = request.neutral_argon_density_m3 * request.ar_ii_ion_fraction
                if ar_ii_snapshot is not None and selected_ar_ii:
                    ar_ii_upper_col, z_trunc_ar_ii = truncated_boltzmann_upper_column_density(
                        ar_ii_snapshot,
                        selected_ar_ii,
                        excitation_temperature_eV=request.ar_ii_excitation_temperature_eV,
                        neutral_argon_density_m3=ar_ii_ion_density_m3,
                        line_of_sight_m=request.line_of_sight_m,
                        species="Ar II",
                    )
                else:
                    ar_ii_upper_col, z_trunc_ar_ii = 0.0, 6.0
            else:
                effective_upper_col = request.total_upper_column_density_m2
                neutral_density_out = None
                los_out = None
                z_trunc_out = None
                pressure_pa = None
                ar_ii_ion_density_m3 = request.electron_density_m3
                ar_ii_upper_col = (
                    request.total_upper_column_density_m2 * request.ar_ii_ion_fraction
                    if selected_ar_ii
                    else 0.0
                )
                z_trunc_ar_ii = 6.0

            # --- Stage A1: Per-line Gaussian and Lorentzian broadening ---
            all_transitions = selected_ar_i + selected_ar_ii
            all_species = (["Ar I"] * len(selected_ar_i)) + (["Ar II"] * len(selected_ar_ii))
            centers_m = np.array(
                [tr.wavelength_nm * 1.0e-9 for tr in all_transitions], dtype=np.float64
            )
            nat_max_pm = 0.0
            vdw_max_pm = 0.0
            stark_max_pm = 0.0
            stark_tag: str | None = None

            if request.broadening_mode == "doppler_gas_temperature":
                sigmas_m = doppler_gaussian_sigma_m(centers_m, request.gas_temperature_K)
                gammas_m = np.full(
                    centers_m.shape,
                    request.intrinsic_lorentz_hwhm_pm * 1.0e-12,
                    dtype=np.float64,
                )
                gas_temp_out: float | None = request.gas_temperature_K
            elif request.broadening_mode == "physical_plasma":
                gas_temp_out = request.gas_temperature_K
                sig_chunks: list[FloatArray] = []
                gam_chunks: list[FloatArray] = []
                nat_chunks: list[FloatArray] = []
                vdw_chunks: list[FloatArray] = []
                stark_chunks: list[FloatArray] = []
                for sp_name, sp_trs in (("Ar I", selected_ar_i), ("Ar II", selected_ar_ii)):
                    if not sp_trs:
                        continue
                    bd = compute_physical_broadening(
                        sp_trs,
                        levels_by_id,
                        wavelength_medium=WavelengthMedium.AIR,
                        species=sp_name,
                        gas_temperature_K=request.gas_temperature_K,
                        neutral_argon_density_m3=request.neutral_argon_density_m3,
                        electron_density_m3=request.electron_density_m3,
                        electron_temperature_eV=request.electron_temperature_eV,
                        include_natural=request.include_natural_broadening,
                        include_van_der_waals=request.include_vdw_broadening,
                        include_stark=request.include_stark_broadening,
                        extra_lorentz_hwhm_m=request.intrinsic_lorentz_hwhm_pm * 1.0e-12,
                    )
                    sig_chunks.append(bd.gaussian_sigma_m)
                    gam_chunks.append(bd.total_lorentz_hwhm_m)
                    nat_chunks.append(bd.natural_hwhm_m)
                    vdw_chunks.append(bd.van_der_waals_hwhm_m)
                    stark_chunks.append(bd.stark_hwhm_m)
                    if request.include_stark_broadening:
                        stark_tag = bd.stark_model_tag
                sigmas_m = np.concatenate(sig_chunks)
                gammas_m = np.concatenate(gam_chunks)
                nat_max_pm = float(np.max(np.concatenate(nat_chunks)) * 1.0e12)
                vdw_max_pm = float(np.max(np.concatenate(vdw_chunks)) * 1.0e12)
                stark_max_pm = float(np.max(np.concatenate(stark_chunks)) * 1.0e12)
            else:
                sigmas_m = np.full(
                    centers_m.shape,
                    request.intrinsic_gaussian_sigma_pm * 1.0e-12,
                    dtype=np.float64,
                )
                gammas_m = np.full(
                    centers_m.shape,
                    request.intrinsic_lorentz_hwhm_pm * 1.0e-12,
                    dtype=np.float64,
                )
                gas_temp_out = None

            min_ilsf_fwhm_m = float(np.min(instrument_model.ilsf_fwhm_m))
            source_grid_m = build_broadband_source_grid(
                float(instrument_model.pixel_edges_m[0]),
                float(instrument_model.pixel_edges_m[-1]),
                centers_m,
                sigmas_m,
                gammas_m,
                min_ilsf_fwhm_m=min_ilsf_fwhm_m,
            )

            # --- Synthesize thin intrinsic line spectra via core atomic_m1_spectrum ---
            n_ar_i = len(selected_ar_i)
            thin_density = np.zeros_like(source_grid_m, dtype=np.float64)
            ar_i_line_rads = np.zeros(n_ar_i, dtype=np.float64)
            ar_ii_line_rads = np.zeros(len(selected_ar_ii), dtype=np.float64)
            photon_conv = PhotonEnergyConvention(request.photon_energy_convention)

            if selected_ar_i:
                ar_i_spec = atomic_m1_spectrum(
                    full_snapshot,
                    selected_ar_i,
                    source_grid_m,
                    total_upper_column_density_m2=effective_upper_col,
                    excitation_temperature_eV=request.excitation_temperature_eV,
                    gaussian_sigma_m=sigmas_m[:n_ar_i],
                    lorentz_hwhm_m=gammas_m[:n_ar_i],
                    photon_energy_convention=photon_conv,
                    wavelength_medium=WavelengthMedium.AIR,
                )
                thin_density += ar_i_spec.spectral_density_W_m2_sr_m
                ar_i_line_rads = ar_i_spec.integrated_line_radiance_W_m2_sr

            if ar_ii_snapshot is not None and selected_ar_ii:
                ar_ii_spec = atomic_m1_spectrum(
                    ar_ii_snapshot,
                    selected_ar_ii,
                    source_grid_m,
                    total_upper_column_density_m2=ar_ii_upper_col,
                    excitation_temperature_eV=request.ar_ii_excitation_temperature_eV,
                    gaussian_sigma_m=sigmas_m[n_ar_i:],
                    lorentz_hwhm_m=gammas_m[n_ar_i:],
                    photon_energy_convention=photon_conv,
                    wavelength_medium=WavelengthMedium.AIR,
                )
                thin_density += ar_ii_spec.spectral_density_W_m2_sr_m
                ar_ii_line_rads = ar_ii_spec.integrated_line_radiance_W_m2_sr

            all_line_rads = np.concatenate((ar_i_line_rads, ar_ii_line_rads))
            ar_i_total_rad = float(np.sum(ar_i_line_rads))
            ar_ii_total_rad = float(np.sum(ar_ii_line_rads))
            total_line_radiance = ar_i_total_rad + ar_ii_total_rad

            # Exact quadrature audit on thin line spectrum before continuum / transfer.
            line_grid_integral = float(np.trapezoid(thin_density, source_grid_m))
            quad_rel_err = (
                abs(line_grid_integral - total_line_radiance) / total_line_radiance
                if total_line_radiance > 0.0
                else 0.0
            )

            # --- Stage A3: Optional electron-ion continuum ---
            cont_ff_rad = 0.0
            cont_fb_rad = 0.0
            cont_total_rad = 0.0
            if request.include_continuum and request.electron_density_m3 > 0.0:
                ion_density_for_cont = (
                    ar_ii_ion_density_m3
                    if request.include_ar_ii and request.population_mode == "boltzmann_neutral_gas"
                    else request.electron_density_m3
                )
                cont_spec = electron_ion_continuum_spectrum(
                    source_grid_m,
                    wavelength_medium=WavelengthMedium.AIR,
                    electron_density_m3=request.electron_density_m3,
                    ion_density_m3=ion_density_for_cont,
                    electron_temperature_eV=request.electron_temperature_eV,
                    line_of_sight_m=request.line_of_sight_m,
                    gaunt_ff=request.continuum_gaunt_ff,
                    biberman_xi_fb=request.continuum_biberman_xi_fb,
                    include_free_free=request.include_free_free,
                    include_free_bound=request.include_free_bound,
                )
                thin_density += cont_spec.total_W_m2_sr_m
                cont_ff_rad = cont_spec.integrated_free_free_W_m2_sr
                cont_fb_rad = cont_spec.integrated_free_bound_W_m2_sr
                cont_total_rad = cont_spec.integrated_total_W_m2_sr

            # --- Stage A2: Optional uniform-slab self-absorption ---
            thin_total_integral = float(np.trapezoid(thin_density, source_grid_m))
            line_tau0 = np.zeros(len(all_transitions), dtype=np.float64)
            line_trans = np.ones(len(all_transitions), dtype=np.float64)
            max_tau0 = 0.0
            thick_count = 0
            inverted_count = 0
            emergent_density = thin_density
            emergent_total_integral = thin_total_integral
            sa_ratio = 1.0

            if request.self_absorption_mode != "none":
                level_densities: dict[str, float] = {}
                if request.population_mode == "boltzmann_neutral_gas":
                    level_densities.update(
                        boltzmann_level_densities(
                            full_snapshot.levels,
                            species_density_m3=request.neutral_argon_density_m3,
                            excitation_temperature_eV=request.excitation_temperature_eV,
                            partition_function=z_trunc_out or 1.0,
                        )
                    )
                    if ar_ii_snapshot is not None and selected_ar_ii:
                        level_densities.update(
                            boltzmann_level_densities(
                                ar_ii_snapshot.levels,
                                species_density_m3=ar_ii_ion_density_m3,
                                excitation_temperature_eV=request.ar_ii_excitation_temperature_eV,
                                partition_function=z_trunc_ar_ii,
                            )
                        )
                if request.self_absorption_mode == "explicit_4s_metastable_override":
                    level_densities = apply_ar_i_4s_density_override(
                        level_densities,
                        levels_by_id,
                        total_4s_density_m3=request.metastable_4s_density_m3,
                    )

                sa_result = compute_uniform_slab_self_absorption(
                    source_grid_m,
                    thin_density,
                    all_transitions,
                    levels_by_id,
                    lower_level_densities_m3=level_densities,
                    upper_level_densities_m3=level_densities,
                    gaussian_sigma_m=sigmas_m,
                    lorentz_hwhm_m=gammas_m,
                    line_of_sight_m=request.line_of_sight_m,
                    wavelength_medium=WavelengthMedium.AIR,
                )
                emergent_density = sa_result.transfer.emergent_spectral_radiance
                line_tau0 = sa_result.line_center_optical_depth
                line_trans = sa_result.line_center_transmission
                max_tau0 = sa_result.max_line_center_optical_depth
                thick_count = sa_result.optically_thick_line_count
                inverted_count = sa_result.inverted_line_count
                emergent_total_integral = sa_result.emergent_integrated_radiance_W_m2_sr
                sa_ratio = sa_result.total_transmission_ratio

            rng = (
                np.random.default_rng(request.random_seed)
                if request.include_detector_noise
                else None
            )
            detector = simulate_general_spectrometer(
                source_grid_m,
                emergent_density,
                instrument_model,
                rng=rng,
                cosmic_ray_probability=0.0,
                max_ilsf_truncated_mass_fraction=1.0e-3,
                wavelength_medium=instrument_model.wavelength_medium,
            )
        except Exception as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error

        # Build backend-computed line rows & family aggregation (frontend never re-aggregates).
        line_rows: list[BroadbandLineRow] = []
        family_acc: dict[str, dict[str, Any]] = {}
        observed_count = 0
        in_band_count = 0
        for tr, sp_name, rad_val, sig_m, gam_m, t0_val, tr_val in zip(
            all_transitions,
            all_species,
            all_line_rads,
            sigmas_m,
            gammas_m,
            line_tau0,
            line_trans,
            strict=True,
        ):
            rad = float(rad_val)
            frac = rad / total_line_radiance if total_line_radiance > 0.0 else 0.0
            up = levels_by_id[tr.upper_level_id]
            lo = levels_by_id[tr.lower_level_id]
            fam = classify_transition_family(up.configuration, lo.configuration, species=sp_name)
            in_band = det_min_nm <= tr.wavelength_nm <= det_max_nm
            if in_band:
                in_band_count += 1
            if tr.wavelength_kind.value == "observed":
                observed_count += 1
            line_rows.append(
                BroadbandLineRow(
                    transition_id=tr.transition_id,
                    species=sp_name,
                    wavelength_nm=tr.wavelength_nm,
                    wavelength_kind=tr.wavelength_kind.value,
                    family=fam,
                    upper_level_id=tr.upper_level_id,
                    upper_configuration=up.configuration or "",
                    upper_term=up.term or "",
                    upper_j=up.j_value or "",
                    lower_configuration=lo.configuration or "",
                    lower_term=lo.term or "",
                    lower_j=lo.j_value or "",
                    upper_energy_eV=up.energy_eV,
                    upper_degeneracy=up.degeneracy,
                    einstein_a_s=tr.einstein_a_s,
                    gaussian_sigma_pm=float(sig_m * 1.0e12),
                    lorentz_hwhm_pm=float(gam_m * 1.0e12),
                    integrated_radiance_W_m2_sr=rad,
                    radiance_fraction=frac,
                    line_center_optical_depth=float(t0_val),
                    line_center_transmission=float(tr_val),
                    within_detector_band=in_band,
                )
            )
            bucket = family_acc.setdefault(
                fam,
                {
                    "line_count": 0,
                    "in_band_line_count": 0,
                    "wl_min": tr.wavelength_nm,
                    "wl_max": tr.wavelength_nm,
                    "radiance": 0.0,
                },
            )
            bucket["line_count"] += 1
            if in_band:
                bucket["in_band_line_count"] += 1
            bucket["wl_min"] = min(float(bucket["wl_min"]), tr.wavelength_nm)
            bucket["wl_max"] = max(float(bucket["wl_max"]), tr.wavelength_nm)
            bucket["radiance"] = float(bucket["radiance"]) + rad

        line_rows.sort(key=lambda r: (-r.integrated_radiance_W_m2_sr, r.wavelength_nm))
        families = sorted(
            (
                BroadbandFamilyRadiance(
                    family=fam,
                    line_count=int(info["line_count"]),
                    in_band_line_count=int(info["in_band_line_count"]),
                    wavelength_min_nm=float(info["wl_min"]),
                    wavelength_max_nm=float(info["wl_max"]),
                    integrated_radiance_W_m2_sr=float(info["radiance"]),
                    radiance_fraction=(
                        float(info["radiance"]) / total_line_radiance
                        if total_line_radiance > 0.0
                        else 0.0
                    ),
                )
                for fam, info in family_acc.items()
            ),
            key=lambda item: (-item.integrated_radiance_W_m2_sr, item.family),
        )

        # Persist traceable artifacts inside runs/broadband-ar-i/<run_id>/.
        run_id = uuid.uuid4().hex[:12]
        self._runs_root.mkdir(parents=True, exist_ok=True)
        run_dir = self._run_dir(run_id)
        output_dir = run_dir / "output"
        output_dir.mkdir(parents=True, exist_ok=False)

        instrument_path = run_dir / "instrument-config.yaml"
        instrument_path.write_text(
            yaml.safe_dump(
                instrument_cfg.model_dump(mode="json"), sort_keys=False, allow_unicode=True
            ),
            encoding="utf-8",
            newline="\n",
        )
        instrument_loaded = load_general_spectrometer_config(instrument_path)

        request_path = run_dir / "request.json"
        request_path.write_text(
            json.dumps(request.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        request_sha = file_sha256(request_path)

        pixel_centers_nm = detector.pixel_centers_m * 1.0e9
        arrays_path = output_dir / "broadband-ar-i.npz"
        np.savez_compressed(
            arrays_path,
            source_wavelength_m=source_grid_m,
            intrinsic_spectral_density_W_m2_sr_m=emergent_density,
            thin_spectral_density_W_m2_sr_m=thin_density,
            line_wavelength_nm=np.array([r.wavelength_nm for r in line_rows], dtype=np.float64),
            line_integrated_radiance_W_m2_sr=np.array(
                [r.integrated_radiance_W_m2_sr for r in line_rows], dtype=np.float64
            ),
            line_gaussian_sigma_pm=np.array(
                [r.gaussian_sigma_pm for r in line_rows], dtype=np.float64
            ),
            line_lorentz_hwhm_pm=np.array(
                [r.lorentz_hwhm_pm for r in line_rows], dtype=np.float64
            ),
            line_center_optical_depth=np.array(
                [r.line_center_optical_depth for r in line_rows], dtype=np.float64
            ),
            pixel_centers_nm=pixel_centers_nm,
            expected_linear_counts=detector.expected_linear_counts,
            detector_counts=detector.counts,
            saturated_mask=detector.saturated_mask,
            bad_pixel_mask=detector.bad_pixel_mask,
        )
        arrays_sha = file_sha256(arrays_path)

        # Write downloadable pixel spectrum CSV.
        pixel_csv_path = output_dir / "pixel-spectrum.csv"
        pixel_buf = io.StringIO()
        pixel_writer = csv.writer(pixel_buf, lineterminator="\n")
        pixel_writer.writerow(
            [
                "pixel_index",
                "wavelength_nm",
                "expected_linear_counts",
                "detector_counts",
                "saturated",
                "bad_pixel",
            ]
        )
        for idx, (wl_nm, exp_c, det_c, sat, bad) in enumerate(
            zip(
                pixel_centers_nm,
                detector.expected_linear_counts,
                detector.counts,
                detector.saturated_mask,
                detector.bad_pixel_mask,
                strict=True,
            )
        ):
            pixel_writer.writerow(
                [
                    idx,
                    f"{float(wl_nm):.6f}",
                    f"{float(exp_c):.6e}",
                    f"{float(det_c):.6f}",
                    bool(sat),
                    bool(bad),
                ]
            )
        pixel_csv_path.write_text(pixel_buf.getvalue(), encoding="utf-8", newline="\n")
        pixel_csv_sha = file_sha256(pixel_csv_path)

        # Write downloadable full line ledger CSV.
        ledger_csv_path = output_dir / "line-ledger.csv"
        ledger_buf = io.StringIO()
        ledger_writer = csv.writer(ledger_buf, lineterminator="\n")
        ledger_writer.writerow(
            [
                "transition_id",
                "species",
                "wavelength_nm",
                "wavelength_kind",
                "family",
                "upper_configuration",
                "upper_term",
                "upper_j",
                "lower_configuration",
                "lower_term",
                "lower_j",
                "upper_energy_eV",
                "upper_degeneracy",
                "einstein_a_s",
                "gaussian_sigma_pm",
                "lorentz_hwhm_pm",
                "integrated_radiance_W_m2_sr",
                "radiance_fraction",
                "line_center_optical_depth",
                "line_center_transmission",
                "within_detector_band",
            ]
        )
        for row in line_rows:
            ledger_writer.writerow(
                [
                    row.transition_id,
                    row.species,
                    f"{row.wavelength_nm:.6f}",
                    row.wavelength_kind,
                    row.family,
                    row.upper_configuration,
                    row.upper_term,
                    row.upper_j,
                    row.lower_configuration,
                    row.lower_term,
                    row.lower_j,
                    f"{row.upper_energy_eV:.8f}",
                    row.upper_degeneracy,
                    f"{row.einstein_a_s:.6e}",
                    f"{row.gaussian_sigma_pm:.6f}",
                    f"{row.lorentz_hwhm_pm:.6f}",
                    f"{row.integrated_radiance_W_m2_sr:.6e}",
                    f"{row.radiance_fraction:.6e}",
                    f"{row.line_center_optical_depth:.6e}",
                    f"{row.line_center_transmission:.6f}",
                    row.within_detector_band,
                ]
            )
        ledger_csv_path.write_text(ledger_buf.getvalue(), encoding="utf-8", newline="\n")
        ledger_csv_sha = file_sha256(ledger_csv_path)

        throughput = detector.spectral_throughput_audit
        throughput_summary = M1ThroughputAuditSummary(
            source_spectral_integral_W_m2_sr=throughput.source_spectral_integral_W_m2_sr,
            response_weighted_spectral_integral_W_m2_sr=(
                throughput.response_weighted_spectral_integral_W_m2_sr
            ),
            broadened_spectral_integral_W_m2_sr=throughput.broadened_spectral_integral_W_m2_sr,
            detector_band_spectral_integral_W_m2_sr=(
                throughput.detector_band_spectral_integral_W_m2_sr
            ),
            response_weighted_to_source_ratio=throughput.response_weighted_to_source_ratio,
            ilsf_retained_fraction=throughput.ilsf_retained_fraction,
            detector_band_retained_fraction=throughput.detector_band_retained_fraction,
            expected_signal_counts_sum=throughput.expected_signal_counts_sum,
            expected_dark_counts_sum=throughput.expected_dark_counts_sum,
            expected_total_counts_sum=throughput.expected_total_counts_sum,
        )

        species_label = "Ar I + Ar II" if selected_ar_ii else "Ar I"
        is_layer2 = (
            request.broadening_mode == "physical_plasma"
            or request.self_absorption_mode != "none"
            or request.include_ar_ii
            or request.include_continuum
        )
        manifest_payload: dict[str, Any] = {
            "schema_version": "1.0.0",
            "artifact_kind": (
                "broadband_ar_magnetron_full_spectrum_layer2"
                if is_layer2
                else "broadband_ar_i_full_spectrum_layer1"
            ),
            "software_version": __version__,
            "run_id": run_id,
            "simulation_assumption_only": True,
            "experimental_validation": False,
            "species": species_label,
            "source_nist_raw": {
                "path": display_path(self._nist_raw_path),
                "sha256": raw_sha,
                "version": meta.source_version,
                "access_date": meta.access_date.isoformat(),
                "review_status": meta.review_status,
                "rights_status": meta.rights_status,
            },
            "source_nist_ar_ii_raw": (
                {
                    "path": display_path(self._ar_ii_raw_path),
                    "sha256": ar_ii_raw_sha,
                }
                if ar_ii_raw_sha is not None
                else None
            ),
            "instrument": {
                "preset": request.instrument_preset,
                "model_id": instrument_model.model_id,
                "config_sha256": instrument_loaded.file_hash,
                "wavelength_medium": instrument_model.wavelength_medium.value,
                "pixel_count": int(pixel_centers_nm.size),
                "wavelength_min_nm": det_min_nm,
                "wavelength_max_nm": det_max_nm,
            },
            "plasma_assumptions": {
                "population_mode": request.population_mode,
                "broadening_mode": request.broadening_mode,
                "self_absorption_mode": request.self_absorption_mode,
                "photon_energy_convention": request.photon_energy_convention,
                "excitation_temperature_eV": request.excitation_temperature_eV,
                "neutral_argon_density_m3": neutral_density_out,
                "line_of_sight_m": los_out,
                "gas_temperature_K": gas_temp_out,
                "electron_density_m3": request.electron_density_m3,
                "electron_temperature_eV": request.electron_temperature_eV,
                "equivalent_ideal_gas_pressure_Pa": pressure_pa,
                "truncated_partition_function": z_trunc_out,
                "effective_total_upper_column_density_m2": effective_upper_col,
                "lorentz_hwhm_pm": request.intrinsic_lorentz_hwhm_pm,
                "stark_model_tag": stark_tag,
                "max_line_center_optical_depth": max_tau0,
                "self_absorption_transmission_ratio": sa_ratio,
                "include_ar_ii": request.include_ar_ii,
                "ar_ii_ion_fraction": request.ar_ii_ion_fraction if request.include_ar_ii else None,
                "ar_ii_excitation_temperature_eV": (
                    request.ar_ii_excitation_temperature_eV if request.include_ar_ii else None
                ),
                "include_continuum": request.include_continuum,
                "continuum_integrated_radiance_W_m2_sr": cont_total_rad,
                "include_detector_noise": request.include_detector_noise,
                "random_seed": request.random_seed if request.include_detector_noise else None,
            },
            "counts": {
                "source_grid_points": int(source_grid_m.size),
                "pixel_count": int(pixel_centers_nm.size),
                "total_line_count": len(line_rows),
                "ar_i_line_count": len(selected_ar_i),
                "ar_ii_line_count": len(selected_ar_ii),
                "in_band_line_count": in_band_count,
                "observed_line_count": observed_count,
                "level_count": len({r.upper_level_id for r in line_rows}),
                "source_quadrature_relative_error": quad_rel_err,
            },
            "artifacts": {
                "request_json_sha256": request_sha,
                "instrument_config_sha256": instrument_loaded.file_hash,
                "arrays_npz_sha256": arrays_sha,
                "pixel_csv_sha256": pixel_csv_sha,
                "line_ledger_csv_sha256": ledger_csv_sha,
            },
            "scientific_boundaries": _scientific_boundaries(),
        }
        manifest_path = output_dir / "broadband-ar-i.manifest.json"
        manifest_path.write_text(
            json.dumps(manifest_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        manifest_sha = file_sha256(manifest_path)

        # Independently validate persisted run before returning.
        self.validate(run_id)

        preview_wl, preview_density = build_uniform_peak_envelope(
            source_grid_m * 1.0e9,
            emergent_density * 1.0e-9,
            det_min_nm,
            det_max_nm,
        )

        return BroadbandArIRunResponse(
            run_id=run_id,
            status="validated",
            species=species_label,
            population_mode=request.population_mode,
            broadening_mode=request.broadening_mode,
            self_absorption_mode=request.self_absorption_mode,
            photon_energy_convention=request.photon_energy_convention,
            wavelength_medium=instrument_model.wavelength_medium.value,
            include_detector_noise=request.include_detector_noise,
            random_seed=request.random_seed if request.include_detector_noise else None,
            excitation_temperature_eV=request.excitation_temperature_eV,
            gas_temperature_K=gas_temp_out,
            neutral_argon_density_m3=neutral_density_out,
            line_of_sight_m=los_out,
            electron_density_m3=(
                request.electron_density_m3
                if (request.broadening_mode == "physical_plasma" or request.include_continuum)
                else None
            ),
            electron_temperature_eV=(
                request.electron_temperature_eV
                if (request.broadening_mode == "physical_plasma" or request.include_continuum)
                else None
            ),
            equivalent_ideal_gas_pressure_Pa=pressure_pa,
            truncated_partition_function=z_trunc_out,
            effective_total_upper_column_density_m2=effective_upper_col,
            doppler_sigma_min_pm=float(np.min(sigmas_m) * 1.0e12),
            doppler_sigma_max_pm=float(np.max(sigmas_m) * 1.0e12),
            lorentz_hwhm_pm=request.intrinsic_lorentz_hwhm_pm,
            natural_hwhm_max_pm=nat_max_pm,
            vdw_hwhm_max_pm=vdw_max_pm,
            stark_hwhm_max_pm=stark_max_pm,
            total_lorentz_hwhm_max_pm=float(np.max(gammas_m) * 1.0e12),
            stark_model_tag=stark_tag,
            max_line_center_optical_depth=max_tau0,
            optically_thick_line_count=thick_count,
            inverted_line_count=inverted_count,
            thin_total_radiance_W_m2_sr=thin_total_integral,
            emergent_total_radiance_W_m2_sr=emergent_total_integral,
            self_absorption_transmission_ratio=sa_ratio,
            include_ar_ii=request.include_ar_ii,
            ar_ii_ion_fraction=request.ar_ii_ion_fraction if request.include_ar_ii else None,
            ar_ii_excitation_temperature_eV=(
                request.ar_ii_excitation_temperature_eV if request.include_ar_ii else None
            ),
            ar_i_line_count=len(selected_ar_i),
            ar_ii_line_count=len(selected_ar_ii),
            ar_i_integrated_radiance_W_m2_sr=ar_i_total_rad,
            ar_ii_integrated_radiance_W_m2_sr=ar_ii_total_rad,
            include_continuum=request.include_continuum,
            continuum_free_free_radiance_W_m2_sr=cont_ff_rad,
            continuum_free_bound_radiance_W_m2_sr=cont_fb_rad,
            continuum_integrated_radiance_W_m2_sr=cont_total_rad,
            nist_raw_path=display_path(self._nist_raw_path),
            nist_raw_sha256=raw_sha,
            ar_ii_raw_path=(
                display_path(self._ar_ii_raw_path) if ar_ii_raw_sha is not None else None
            ),
            ar_ii_raw_sha256=ar_ii_raw_sha,
            instrument_model_id=instrument_model.model_id,
            instrument_preset=request.instrument_preset,
            instrument_config_sha256=instrument_loaded.file_hash,
            manifest_sha256=manifest_sha,
            arrays_sha256=arrays_sha,
            pixel_csv_sha256=pixel_csv_sha,
            line_ledger_csv_sha256=ledger_csv_sha,
            wavelength_min_nm=det_min_nm,
            wavelength_max_nm=det_max_nm,
            source_grid_points=int(source_grid_m.size),
            pixel_count=int(pixel_centers_nm.size),
            total_line_count=len(line_rows),
            in_band_line_count=in_band_count,
            observed_line_count=observed_count,
            ritz_only_line_count=len(line_rows) - observed_count,
            level_count=len({r.upper_level_id for r in line_rows}),
            saturated_pixel_count=int(np.count_nonzero(detector.saturated_mask)),
            bad_pixel_count=int(np.count_nonzero(detector.bad_pixel_mask)),
            peak_detector_counts=float(np.max(detector.counts)),
            peak_expected_linear_counts=float(np.max(detector.expected_linear_counts)),
            full_well_counts=instrument_model.full_well_counts,
            total_integrated_line_radiance_W_m2_sr=total_line_radiance,
            source_quadrature_relative_error=quad_rel_err,
            spectral_throughput_audit=throughput_summary,
            families=families,
            lines=line_rows,
            intrinsic_wavelength_nm=preview_wl,
            intrinsic_spectral_density_W_m2_sr_nm=preview_density,
            pixel_centers_nm=[float(v) for v in pixel_centers_nm],
            expected_linear_counts=[float(v) for v in detector.expected_linear_counts],
            detector_counts=[float(v) for v in detector.counts],
            saturated_mask=[bool(v) for v in detector.saturated_mask],
            artifacts=list(BROADBAND_ARTIFACT_RELATIVE_PATHS),
            scientific_boundaries=_scientific_boundaries(),
        )

    def validate(self, run_id: str) -> BroadbandArIValidateResponse:
        run_dir = self._run_dir(run_id)
        if not run_dir.is_dir():
            raise SimulatorNotFoundError(f"broadband Ar I run {run_id!r} not found")

        manifest_path = run_dir.joinpath(
            *BROADBAND_ARTIFACT_RELATIVE_PATHS["broadband-ar-i.manifest.json"]
        )
        arrays_path = run_dir.joinpath(*BROADBAND_ARTIFACT_RELATIVE_PATHS["broadband-ar-i.npz"])
        pixel_csv_path = run_dir.joinpath(*BROADBAND_ARTIFACT_RELATIVE_PATHS["pixel-spectrum.csv"])
        ledger_csv_path = run_dir.joinpath(*BROADBAND_ARTIFACT_RELATIVE_PATHS["line-ledger.csv"])
        instrument_path = run_dir.joinpath(
            *BROADBAND_ARTIFACT_RELATIVE_PATHS["instrument-config.yaml"]
        )
        request_path = run_dir.joinpath(*BROADBAND_ARTIFACT_RELATIVE_PATHS["request.json"])

        for required in (
            manifest_path,
            arrays_path,
            pixel_csv_path,
            ledger_csv_path,
            instrument_path,
            request_path,
        ):
            if not required.is_file():
                raise SimulatorUnavailableError(
                    f"missing artifact {required.name} for broadband Ar I run {run_id}"
                )

        try:
            raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if not isinstance(raw_manifest, dict):
                raise ValueError("manifest must be a JSON object")
            manifest = cast(dict[str, Any], raw_manifest)
            artifacts = cast(dict[str, Any], manifest["artifacts"])
            counts = cast(dict[str, Any], manifest["counts"])
            source_info = cast(dict[str, Any], manifest["source_nist_raw"])

            expected_arrays_sha = str(artifacts["arrays_npz_sha256"])
            expected_pixel_sha = str(artifacts["pixel_csv_sha256"])
            expected_ledger_sha = str(artifacts["line_ledger_csv_sha256"])
            expected_inst_sha = str(artifacts["instrument_config_sha256"])
            expected_req_sha = str(artifacts["request_json_sha256"])
            expected_raw_sha = str(source_info["sha256"])

            actual_arrays_sha = file_sha256(arrays_path)
            actual_pixel_sha = file_sha256(pixel_csv_path)
            actual_ledger_sha = file_sha256(ledger_csv_path)
            actual_inst_sha = file_sha256(instrument_path)
            actual_req_sha = file_sha256(request_path)

            checks = (
                ("broadband-ar-i.npz", actual_arrays_sha, expected_arrays_sha),
                ("pixel-spectrum.csv", actual_pixel_sha, expected_pixel_sha),
                ("line-ledger.csv", actual_ledger_sha, expected_ledger_sha),
                ("instrument-config.yaml", actual_inst_sha, expected_inst_sha),
                ("request.json", actual_req_sha, expected_req_sha),
            )
            for label, actual, expected in checks:
                if actual != expected:
                    raise ValueError(f"SHA-256 mismatch for {label}")

            if (
                self._nist_raw_path.is_file()
                and file_sha256(self._nist_raw_path) != expected_raw_sha
            ):
                raise ValueError("local NIST raw export SHA-256 drifted since run")

            ar_ii_info = manifest.get("source_nist_ar_ii_raw")
            if isinstance(ar_ii_info, dict) and ar_ii_info.get("sha256"):
                expected_ar_ii_sha = str(ar_ii_info["sha256"])
                if (
                    self._ar_ii_raw_path.is_file()
                    and file_sha256(self._ar_ii_raw_path) != expected_ar_ii_sha
                ):
                    raise ValueError("local NIST Ar II raw export SHA-256 drifted since run")

            load_general_spectrometer_config(instrument_path)

            with np.load(arrays_path) as data:
                src_wl = np.asarray(data["source_wavelength_m"], dtype=np.float64)
                src_den = np.asarray(data["intrinsic_spectral_density_W_m2_sr_m"], dtype=np.float64)
                pix_wl = np.asarray(data["pixel_centers_nm"], dtype=np.float64)
                det_c = np.asarray(data["detector_counts"], dtype=np.float64)
                line_wl = np.asarray(data["line_wavelength_nm"], dtype=np.float64)
                if src_wl.shape != src_den.shape or not np.all(np.isfinite(src_den)):
                    raise ValueError("corrupted source spectrum arrays in NPZ")
                if pix_wl.shape != det_c.shape or not np.all(np.isfinite(det_c)):
                    raise ValueError("corrupted detector pixel arrays in NPZ")
                if int(src_wl.size) != int(counts["source_grid_points"]):
                    raise ValueError("source_grid_points mismatch between manifest and NPZ")
                if int(pix_wl.size) != int(counts["pixel_count"]):
                    raise ValueError("pixel_count mismatch between manifest and NPZ")
                if int(line_wl.size) != int(counts["total_line_count"]):
                    raise ValueError("total_line_count mismatch between manifest and NPZ")
        except Exception as error:
            raise SimulatorUnavailableError(_sanitize_error(error)) from error

        return BroadbandArIValidateResponse(
            run_id=run_id,
            status="validated",
            source_grid_points=int(counts["source_grid_points"]),
            pixel_count=int(counts["pixel_count"]),
            total_line_count=int(counts["total_line_count"]),
            manifest_sha256=file_sha256(manifest_path),
            arrays_sha256=actual_arrays_sha,
            pixel_csv_sha256=actual_pixel_sha,
            line_ledger_csv_sha256=actual_ledger_sha,
            instrument_config_sha256=actual_inst_sha,
            nist_raw_sha256=expected_raw_sha,
        )

    def artifact(self, run_id: str, name: str) -> Path:
        run_dir = self._run_dir(run_id)
        if name not in BROADBAND_ARTIFACT_RELATIVE_PATHS:
            raise SimulatorNotFoundError(f"unknown artifact {name!r}")
        candidate = run_dir.joinpath(*BROADBAND_ARTIFACT_RELATIVE_PATHS[name]).resolve()
        try:
            candidate.relative_to(run_dir)
        except ValueError as error:
            raise SimulatorInvalidRequestError(
                f"artifact path escapes run dir: {name!r}"
            ) from error
        if not candidate.is_file():
            raise SimulatorNotFoundError(f"artifact {name!r} not found for run {run_id!r}")
        return candidate


service = BroadbandArISimulatorService()
