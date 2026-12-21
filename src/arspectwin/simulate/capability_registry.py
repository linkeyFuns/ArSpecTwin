"""Authoritative V0.8-R2 scientific capability registry and pre-flight domain intersection gate.

Addresses A05:
- Registers every supported scientific model's 7-dimension applicability profile (database
  coverage, computable transitions, kinetics state space, physics valid domain, numerical
  integration domain, instrument compatibility, and diagnostic applicability).
- Computes formal pre-flight domain intersection:
      Omega_valid = intersection_{k in selected stages} Omega_k
  rejecting unsupported model/transfer/instrument/domain combinations BEFORE execution.
- Guarantees that when no virtual instrument is enabled (ideal physical output), instrument
  domains NEVER constrain physical source synthesis.
- Explicitly tags synthetic 2-line Ar in Ar/N2, unreviewed EEDF, and unimplemented capabilities.
"""

from __future__ import annotations

from math import ulp
from typing import Literal, Self

from pydantic import ConfigDict, Field, model_validator

from arspectwin.instrument.virtual_twin import (
    SOURCE_WINDOW_GRATING_REF,
    InstrumentCapabilityAssessment,
    VirtualInstrumentConfig,
    assess_instrument_capabilities,
)
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.composition_closure import inventory_for_population
from arspectwin.simulate.coupled_cr_experiment import COUPLED_CR_PARAMETER_CONTRACT
from arspectwin.simulate.parameter_consumption import (
    validate_operator_parameter_consumption,
)
from arspectwin.simulate.scientific_spec import (
    BoltzmannNeutralGasPopulationSpec,
    BoltzmannUpperColumnPopulationSpec,
    NumericalSynthesisOptions,
    ReducedCRSteadyPopulationSpec,
    ReducedCRTransientPopulationSpec,
    ScientificModelSpec,
    ScientificPresetId,
    TransferMode,
    vacuum_broadband_option_rejections,
)
from arspectwin.simulate.species_contract import SpeciesIndependentPopulationSpec

PECK_REEDER_AIR_BOUNDS_NM: tuple[float, float] = (185.0, 1700.0)
AR_FULL_VACUUM_CATALOG_BOUNDS_NM: tuple[float, float] = (45.0, 7000.0)
AR_BOLTZMANN_EXECUTABLE_BOUNDS_NM: tuple[float, float] = (190.0, 1150.0)
AR_BOLTZMANN_VALIDATED_BOUNDS_NM: tuple[float, float] = (200.0, 1100.0)
AR_BOLTZMANN_MIN_STRICT_UPPER_NM: float = 1100.0
AR_BOLTZMANN_MAX_STRICT_LOWER_NM: float = 200.0


def _intersect(
    a: tuple[float, float], b: tuple[float, float]
) -> tuple[float, float] | None:
    lo = max(a[0], b[0])
    hi = min(a[1], b[1])
    if hi <= lo:
        return None
    return (lo, hi)


def _contains(
    domain: tuple[float, float], actual: tuple[float, float], *, scale_floor: float = 0.0,
) -> bool:
    rounding = 32 * ulp(1.0) * max(scale_floor, *map(abs, (*domain, *actual)))
    return actual[0] >= domain[0] - rounding and actual[1] <= domain[1] + rounding


class ModelCapabilityRecord(StrictModel):
    """Authoritative 7-dimension scientific capability & 4-tier coverage record (V0.9.2 C01)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    capability_id: str
    preset_id: ScientificPresetId
    label: str
    species: tuple[str, ...]
    temporal_regime: Literal["steady_state", "transient"]
    database_coverage: str
    computable_transitions: str
    kinetics_state_space: str
    catalog_coverage_nm: tuple[float, float]
    executable_coverage_nm: tuple[float, float]
    validated_coverage_nm: tuple[float, float]
    diagnostic_coverage_nm: tuple[float, float] | None
    wavelength_valid_nm: tuple[float, float]
    supported_wavelength_media: tuple[Literal["vacuum", "air"], ...]
    supported_transfer_modes: tuple[TransferMode, ...]
    supported_instrument_kinds: tuple[str, ...]
    diagnostic_applicable: bool
    diagnostic_scope: str
    evidence_level: Literal["E2", "E3"]
    review_status: Literal["simulation_assumption_only", "unreviewed"]
    explicit_limitations: tuple[str, ...]

    @model_validator(mode="after")
    def _validate_coverage_hierarchy(self) -> Self:
        if self.wavelength_valid_nm != self.executable_coverage_nm:
            raise ValueError(
                f"{self.capability_id}: wavelength_valid_nm must equal executable_coverage_nm"
            )
        if not _contains(self.catalog_coverage_nm, self.executable_coverage_nm):
            raise ValueError(
                f"{self.capability_id}: executable_coverage_nm must lie inside catalog_coverage_nm"
            )
        if not _contains(self.executable_coverage_nm, self.validated_coverage_nm):
            raise ValueError(
                f"{self.capability_id}: validated_coverage_nm must lie inside "
                "executable_coverage_nm"
            )
        if self.diagnostic_applicable:
            if self.diagnostic_coverage_nm is None:
                raise ValueError(
                    f"{self.capability_id}: diagnostic_applicable=True requires "
                    "diagnostic_coverage_nm"
                )
            if not _contains(self.executable_coverage_nm, self.diagnostic_coverage_nm):
                raise ValueError(
                    f"{self.capability_id}: diagnostic_coverage_nm must lie inside "
                    "executable_coverage_nm"
                )
        elif self.diagnostic_coverage_nm is not None:
            raise ValueError(
                f"{self.capability_id}: diagnostic_applicable=False forbids diagnostic_coverage_nm"
            )
        return self


CAPABILITY_REGISTRY: tuple[ModelCapabilityRecord, ...] = (
    ModelCapabilityRecord(
        capability_id="ar_i_boltzmann_vacuum",
        preset_id="ar_i",
        label="Ar I 宽波段玻尔兹曼（全真空）",
        species=("Ar I",),
        temporal_regime="steady_state",
        database_coverage="NIST ASD v5.12 full-vacuum Ar I catalog (45–7000 nm)",
        computable_transitions="Selected complete transitions with Einstein A in window",
        kinetics_state_space="boltzmann_upper_column or truncated boltzmann_neutral_gas (steady)",
        catalog_coverage_nm=AR_FULL_VACUUM_CATALOG_BOUNDS_NM,
        executable_coverage_nm=AR_BOLTZMANN_EXECUTABLE_BOUNDS_NM,
        validated_coverage_nm=AR_BOLTZMANN_VALIDATED_BOUNDS_NM,
        diagnostic_coverage_nm=AR_BOLTZMANN_VALIDATED_BOUNDS_NM,
        wavelength_valid_nm=AR_BOLTZMANN_EXECUTABLE_BOUNDS_NM,
        supported_wavelength_media=("vacuum", "air"),
        supported_transfer_modes=("optically_thin", "uniform_slab"),
        supported_instrument_kinds=(
            "ideal_spectrum",
            "array_spectrometer",
            "scanning_monochromator",
        ),
        diagnostic_applicable=True,
        diagnostic_scope="Line ID, synthetic recovery, Fisher/SVD identifiability, uncertainty",
        evidence_level="E2",
        review_status="simulation_assumption_only",
        explicit_limitations=(
            "Effective Boltzmann parameterization only; does not prove LTE or CR equilibrium.",
            "Catalog spans 45–7000 nm; broadband workbench operator executes strictly within "
            "190–1150 nm (source_min_nm < 1100 nm, source_max_nm > 200 nm; validated 200–1100 nm).",
        ),
    ),
    ModelCapabilityRecord(
        capability_id="ar_i_ar_ii_boltzmann_vacuum",
        preset_id="ar_i_ar_ii",
        label="Ar I + Ar II 独立玻尔兹曼（全真空）",
        species=("Ar I", "Ar II"),
        temporal_regime="steady_state",
        database_coverage="NIST ASD v5.12 full-vacuum Ar I + Ar II catalogs (45–7000 nm)",
        computable_transitions="735 total computable transitions across full vacuum catalog",
        kinetics_state_space=(
            "Independent Boltzmann per species (no Saha; optional algebraic argon/charge "
            "ledger consistency in V0.10-B, not ionization kinetics)"
        ),
        catalog_coverage_nm=AR_FULL_VACUUM_CATALOG_BOUNDS_NM,
        executable_coverage_nm=AR_BOLTZMANN_EXECUTABLE_BOUNDS_NM,
        validated_coverage_nm=AR_BOLTZMANN_VALIDATED_BOUNDS_NM,
        diagnostic_coverage_nm=AR_BOLTZMANN_VALIDATED_BOUNDS_NM,
        wavelength_valid_nm=AR_BOLTZMANN_EXECUTABLE_BOUNDS_NM,
        supported_wavelength_media=("vacuum", "air"),
        supported_transfer_modes=("optically_thin", "uniform_slab"),
        supported_instrument_kinds=(
            "ideal_spectrum",
            "array_spectrometer",
            "scanning_monochromator",
        ),
        diagnostic_applicable=True,
        diagnostic_scope="Line ID & forward discharge sensitivity; Ar II CR kinetics BLOCKED",
        evidence_level="E2",
        review_status="simulation_assumption_only",
        explicit_limitations=(
            "No self-consistent Saha ionization balance; V0.10-B quasi-neutrality is only an "
            "optional algebraic total-argon/charge ledger constraint, not ionization dynamics "
            "or an energy-budget closure.",
            "Ar II state-resolved CR kinetics is NOT implemented (V04-W2 BLOCKED).",
            "Catalog spans 45–7000 nm; broadband workbench operator executes strictly within "
            "190–1150 nm (source_min_nm < 1100 nm, source_max_nm > 200 nm; validated 200–1100 nm).",
        ),
    ),
    ModelCapabilityRecord(
        capability_id="m2_cr_maxwellian_15state",
        preset_id="m2_cr",
        label="Ar I 15 态 Maxwellian 稳态 CR（M2）",
        species=("Ar I",),
        temporal_regime="steady_state",
        database_coverage="NIST ASD + LXCat Puech + NGFSRDW v0.2.0 (15 states, 139 processes)",
        computable_transitions="29 Ar I 4p->4s model transitions (650–950 nm native band)",
        kinetics_state_space="Closed 15-state neutral Ar I (ground + 4s + 4p), T_e in [1, 5] eV",
        catalog_coverage_nm=(650.0, 950.0),
        executable_coverage_nm=(650.0, 950.0),
        validated_coverage_nm=(650.0, 950.0),
        diagnostic_coverage_nm=(650.0, 950.0),
        wavelength_valid_nm=(650.0, 950.0),
        supported_wavelength_media=("vacuum", "air"),
        supported_transfer_modes=("optically_thin",),
        supported_instrument_kinds=(
            "ideal_spectrum",
            "array_spectrometer",
            "scanning_monochromator",
        ),
        diagnostic_applicable=True,
        diagnostic_scope="Synthetic M2 CR parameter recovery, Fisher/SVD, ML diagnostic benchmark",
        evidence_level="E3",
        review_status="simulation_assumption_only",
        explicit_limitations=(
            "Closed neutral 15-state CR; omits ionization/recombination and slab self-absorption.",
        ),
    ),
    ModelCapabilityRecord(
        capability_id="m2_cr_eedf_15state",
        preset_id="m2_eedf",
        label="Ar I 15 态非 Maxwellian EEDF 稳态 CR（未审核）",
        species=("Ar I",),
        temporal_regime="steady_state",
        database_coverage="NIST ASD + LXCat Puech + NGFSRDW v0.2.0 cross-sections",
        computable_transitions="29 Ar I 4p->4s model transitions (650–950 nm native band)",
        kinetics_state_space="Closed 15-state neutral Ar I with external tabulated EEDF",
        catalog_coverage_nm=(650.0, 950.0),
        executable_coverage_nm=(650.0, 950.0),
        validated_coverage_nm=(650.0, 950.0),
        diagnostic_coverage_nm=None,
        wavelength_valid_nm=(650.0, 950.0),
        supported_wavelength_media=("vacuum", "air"),
        supported_transfer_modes=("optically_thin",),
        supported_instrument_kinds=(
            "ideal_spectrum",
            "array_spectrometer",
            "scanning_monochromator",
        ),
        diagnostic_applicable=False,
        diagnostic_scope="Forward & rate diagnostics only; scientific approval BLOCKED (EEDF-PHYS)",
        evidence_level="E2",
        review_status="unreviewed",
        explicit_limitations=(
            "UNREVIEWED reverse-rate and near-threshold physics (dual energy-gap convention).",
        ),
    ),
    ModelCapabilityRecord(
        capability_id="n2_sps_v0_hund_b",
        preset_id="n2_sps",
        label="N₂ SPS（v'=0）Hund case (b)",
        species=("N2",),
        temporal_regime="steady_state",
        database_coverage="Huber-Herzberg / NIST WebBook + Gilmore (1992) v'=0 (0,0)/(0,1)/(0,2)",
        computable_transitions="Spin-summed P/Q/R branches across ~310–420 nm",
        kinetics_state_space="Prescribed rotational Boltzmann (T_rot in [150, 3000] K, v'=0 only)",
        catalog_coverage_nm=(310.0, 420.0),
        executable_coverage_nm=(310.0, 420.0),
        validated_coverage_nm=(310.0, 420.0),
        diagnostic_coverage_nm=(310.0, 420.0),
        wavelength_valid_nm=(310.0, 420.0),
        supported_wavelength_media=("vacuum", "air"),
        supported_transfer_modes=("optically_thin",),
        supported_instrument_kinds=(
            "ideal_spectrum",
            "array_spectrometer",
            "scanning_monochromator",
        ),
        diagnostic_applicable=True,
        diagnostic_scope=(
            "Synthetic T_rot inversion; Hund (b) verified for fixed Gaussian >= 0.25 nm"
        ),
        evidence_level="E3",
        review_status="simulation_assumption_only",
        explicit_limitations=(
            "Single v'=0 manifold does NOT constrain T_vib; v' >= 1 bands not implemented.",
            "Omits 3Pi triplet fine structure (recommended for fixed Gaussian FWHM >= 0.25 nm).",
        ),
    ),
    ModelCapabilityRecord(
        capability_id="n2_sps_v0_triplet_reference",
        preset_id="n2_triplet",
        label="N₂ SPS（v'=0）精确 3×3 三重态参考谱",
        species=("N2",),
        temporal_regime="steady_state",
        database_coverage="Huber-Herzberg / Gilmore (1992) v'=0 + 3x3 3Pi Hamiltonian constants",
        computable_transitions="Fine-structure F1/F2/F3 branches with Wigner 3-j line strengths",
        kinetics_state_space="Prescribed rotational Boltzmann (T_rot in [150, 3000] K, v'=0 only)",
        catalog_coverage_nm=(310.0, 420.0),
        executable_coverage_nm=(310.0, 420.0),
        validated_coverage_nm=(310.0, 420.0),
        diagnostic_coverage_nm=(310.0, 420.0),
        wavelength_valid_nm=(310.0, 420.0),
        supported_wavelength_media=("vacuum", "air"),
        supported_transfer_modes=("optically_thin",),
        supported_instrument_kinds=(
            "ideal_spectrum",
            "array_spectrometer",
            "scanning_monochromator",
        ),
        diagnostic_applicable=True,
        diagnostic_scope="High-resolution molecular reference and Hund (b) mismatch audit truth",
        evidence_level="E2",
        review_status="simulation_assumption_only",
        explicit_limitations=(
            "Single v'=0 manifold does NOT constrain T_vib; optically thin only.",
        ),
    ),
    ModelCapabilityRecord(
        capability_id="ar_n2_independent_superposition",
        preset_id="ar_n2",
        label="Ar I（2 条合成示例线）+ N₂ SPS 独立叠加",
        species=("Ar I", "N2"),
        temporal_regime="steady_state",
        database_coverage="N2 SPS v'=0 YAML + 2 synthetic UV Ar I example lines (357.66/360.65 nm)",
        computable_transitions="2 synthetic Ar I lines + N2 SPS v'=0 bands (NOT full NIST Ar I)",
        kinetics_state_space="independent_prescribed_populations_superposition (no Ar-N2 coupling)",
        catalog_coverage_nm=(310.0, 420.0),
        executable_coverage_nm=(310.0, 420.0),
        validated_coverage_nm=(310.0, 420.0),
        diagnostic_coverage_nm=None,
        wavelength_valid_nm=(310.0, 420.0),
        supported_wavelength_media=("vacuum", "air"),
        supported_transfer_modes=("optically_thin",),
        supported_instrument_kinds=(
            "ideal_spectrum",
            "array_spectrometer",
            "scanning_monochromator",
        ),
        diagnostic_applicable=False,
        diagnostic_scope="357.66 nm blend & linear superposition audit only",
        evidence_level="E3",
        review_status="simulation_assumption_only",
        explicit_limitations=(
            "Ar I component uses ONLY 2 synthetic illustration lines (357.66 & 360.65 nm).",
            "No Ar*-N2 excitation transfer, Penning kinetics, or coupled self-absorption.",
        ),
    ),
    ModelCapabilityRecord(
        capability_id="transient_ar_i_15state_cr",
        preset_id="transient_ar_i",
        label="Ar I 15 态瞬态 CR（HiPIMS 刚性 ODE）",
        species=("Ar I",),
        temporal_regime="transient",
        database_coverage="M2 15-state tabulated Maxwellian rates (1–5 eV)",
        computable_transitions="29 Ar I 4p->4s model transitions (650–950 nm native band)",
        kinetics_state_space="Closed 15-state stiff ODE (Radau/BDF + analytic Jacobian, <= 2 ms)",
        catalog_coverage_nm=(650.0, 950.0),
        executable_coverage_nm=(650.0, 950.0),
        validated_coverage_nm=(650.0, 950.0),
        diagnostic_coverage_nm=(650.0, 950.0),
        wavelength_valid_nm=(650.0, 950.0),
        supported_wavelength_media=("vacuum", "air"),
        supported_transfer_modes=("optically_thin",),
        supported_instrument_kinds=(
            "ideal_spectrum",
            "pmt_mcs_time_resolved",
            "gated_intensified_array",
        ),
        diagnostic_applicable=True,
        diagnostic_scope="QSS lag & finite gate-width information-loss analysis",
        evidence_level="E3",
        review_status="simulation_assumption_only",
        explicit_limitations=(
            "Closed neutral 15-state CR; omits ionization/recombination, wall loss, rarefaction.",
            "Tabulated Maxwellian EEDF only (transient non-Maxwellian EEDF not implemented).",
        ),
    ),
    ModelCapabilityRecord(
        capability_id="species_independent_boltzmann_catalog",
        preset_id="species_general",
        label="物种无关给定布居独立叠加（目录驱动，合成验证 E3）",
        species=("He I", "H I"),
        temporal_regime="steady_state",
        database_coverage="User-supplied typed species catalog (synthetic fixtures in V0.15)",
        computable_transitions="Catalog-declared radiative transitions for arbitrary species",
        kinetics_state_space="Given per-species Boltzmann/prescribed states (not coupled kinetics)",
        catalog_coverage_nm=(45.0, 7000.0),
        executable_coverage_nm=(190.0, 1100.0),
        validated_coverage_nm=(430.0, 680.0),
        diagnostic_coverage_nm=None,
        wavelength_valid_nm=(190.0, 1100.0),
        supported_wavelength_media=("vacuum", "air"),
        supported_transfer_modes=("optically_thin", "uniform_slab"),
        supported_instrument_kinds=(
            "ideal_spectrum",
            "array_spectrometer",
            "scanning_monochromator",
        ),
        diagnostic_applicable=False,
        diagnostic_scope="Species-agnostic forward architecture verification only",
        evidence_level="E3",
        review_status="simulation_assumption_only",
        explicit_limitations=(
            "Given per-species populations are not self-consistent plasma kinetics.",
            "species tuple lists validation fixtures only; catalog model accepts any species_id",
            "Non-negative charge states only; anions and electron pseudo-species unsupported.",
            "validated_coverage_nm reflects synthetic fixture window 430-680 nm only.",
            "Real Al/Cu/N atomic and broadening data admission and E4-E6 validation "
            "pending approval.",
            "Argon legacy presets remain reference implementations, not the species boundary.",
            "Physical broadening, self-absorption and continuum require typed catalog "
            "physics_data; missing data fails closed.",
        ),
    ),
)

CAPABILITY_BY_PRESET: dict[ScientificPresetId, ModelCapabilityRecord] = {
    rec.preset_id: rec for rec in CAPABILITY_REGISTRY
}

# Synthetic workbench capability registered in the single capability registry.
# It is a test preset over the generic coupled-CR forward stack, not a production model.
SYNTHETIC_COUPLED_CR_CAPABILITY_ID = "synthetic_coupled_cr_two_line_three_level"
SYNTHETIC_COUPLED_CR_CAPABILITY_SCHEMA = "synthetic-workbench-capability/1.0.0"
SYNTHETIC_COUPLED_CR_CAPABILITY: dict[str, object] = {
    "capability_schema": SYNTHETIC_COUPLED_CR_CAPABILITY_SCHEMA,
    "capability_id": SYNTHETIC_COUPLED_CR_CAPABILITY_ID,
    "label": "合成耦合 CR 三能级/双谱线工作台（仅合成 E3）",
    "registered_in": "arspectwin.simulate.capability_registry",
    "origin": "synthetic",
    "model_kind": "synthetic_test_preset_not_production_model",
    "evidence_level": "E3",
    "scientific_validation": "not_validated",
    "experimental_validation": False,
    "production_model_release": "not_released",
    "coupled_cr_readiness": "blocked",
    "real_kinetics_data_admitted": False,
    "supported_modes": ["steady", "transient"],
    "supported_operations": [
        "simulate", "scan", "sensitivity", "joint", "archive-query", "archive-replay",
    ],
    "state_count": 3,
    "transition_count": 2,
    "wavelength_medium": "vacuum",
    "parameter_consumption": {
        name: {
            "unit": unit,
            "supported_modes": sorted(modes),
            "affects_instrument": affects_instrument,
        }
        for name, (unit, modes, affects_instrument) in COUPLED_CR_PARAMETER_CONTRACT.items()
    },
}

UNIMPLEMENTED_CAPABILITIES: tuple[str, ...] = (
    "ar_ii_state_resolved_cr_kinetics",
    "al_i_al_ii_state_resolved_cr_kinetics",
    "cu_i_cu_ii_state_resolved_cr_kinetics",
    "al_cu_admitted_real_atomic_and_collision_data",
    "n_n2_extended_species_catalog_and_kinetics",
    "self_consistent_saha_or_quasi_neutrality",
    "ar_n2_collisional_energy_transfer_coupling",
    "n2_sps_v_prime_ge_1_vibrational_bands",
    "n2_first_positive_and_first_negative_systems",
    "transient_non_maxwellian_eedf_cr",
    "real_instrument_calibration_e4",
    "independent_discharge_experimental_validation_e5_e6",
)


class DomainIntersectionResult(StrictModel):
    """Machine-readable pre-flight compatibility and domain intersection assessment."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    compatible: bool
    capability_id: str
    preset_id: ScientificPresetId
    effective_wavelength_domain_nm: tuple[float, float] | None
    stage_domains_nm: dict[str, tuple[float, float]] = Field(default_factory=dict)
    rejection_reasons: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    explicit_limitations: tuple[str, ...] = ()
    review_status: Literal["simulation_assumption_only", "unreviewed"] = (
        "simulation_assumption_only"
    )


def resolve_capability_record(spec: ScientificModelSpec) -> ModelCapabilityRecord:
    """Resolve the authoritative ModelCapabilityRecord from an orthogonal ScientificModelSpec."""
    return CAPABILITY_BY_PRESET[spec.inferred_preset_id()]


def _pmt_time_domain_reasons(
    instrument: VirtualInstrumentConfig,
    spec: ScientificModelSpec,
    capability: InstrumentCapabilityAssessment,
) -> list[str]:
    if not capability.can_output_synthetic_counts:
        return [
            f"pmt_mcs_time_resolved 缺少计数参数 {capability.missing_for_absolute_counts}"
        ]
    try:
        gate = instrument.pmt_observation_time_s()
    except ValueError as error:
        return [str(error)]
    reasons = []
    for name, parameter in instrument.active_tracked_parameters(capability):
        domain = parameter.valid_time_s
        if domain is not None and not _contains(domain, gate):
            reasons.append(f"{name}.valid_time_s {domain} s 未完整覆盖 PMT 门控 {gate} s")
    population = spec.population_model
    if isinstance(population, ReducedCRTransientPopulationSpec):
        drive_time = population.time_s[0], population.time_s[-1]
        if not _contains(drive_time, gate, scale_floor=1.0):
            reasons.append(f"瞬态驱动时间域 {drive_time} s 未完整覆盖 PMT 门控 {gate} s")
    return reasons


def evaluate_scientific_compatibility(
    spec: ScientificModelSpec,
    instrument: VirtualInstrumentConfig | None = None,
    numerical_options: NumericalSynthesisOptions | None = None,
    *,
    replaying_archive: bool = False,
) -> DomainIntersectionResult:
    """Compute pre-flight multi-stage compatibility and Omega_valid domain intersection (A05).

    When ``instrument`` is ``None`` or ``ideal_spectrum``, instrument bounds NEVER restrict
    the physical source synthesis domain.

    A verified historical replay may use the recorded estimate without provenance metadata.
    """
    record = resolve_capability_record(spec)
    reasons: list[str] = []
    warnings: list[str] = []

    medium_str = spec.spectral_representation.wavelength_medium.value
    if medium_str not in record.supported_wavelength_media:
        reasons.append(
            f"模型 {record.capability_id} 不支持波长介质 {medium_str!r}"
        )

    if spec.transfer_model.mode not in record.supported_transfer_modes:
        reasons.append(
            f"模型 {record.capability_id} 仅支持传输模式 {record.supported_transfer_modes}，"
            f"不支持 {spec.transfer_model.mode!r}"
        )

    is_ar_boltzmann = isinstance(
        spec.population_model,
        (BoltzmannUpperColumnPopulationSpec, BoltzmannNeutralGasPopulationSpec),
    )
    is_species_general = isinstance(spec.population_model, SpeciesIndependentPopulationSpec)
    if (
        spec.transfer_model.mode == "uniform_slab"
        and spec.transfer_model.self_absorption_mode == "boltzmann_lower_levels"
        and not isinstance(spec.population_model, BoltzmannNeutralGasPopulationSpec)
        and not is_species_general
    ):
        reasons.append(
            "boltzmann_lower_levels 自吸收要求 boltzmann_neutral_gas 布居模式以定义中性密度与光程"
        )
    if (
        is_ar_boltzmann
        and spec.spectral_representation.wavelength_medium is WavelengthMedium.VACUUM
    ):
        rad = spec.radiation_structure
        reasons.extend(vacuum_broadband_option_rejections(
            photon_energy_convention=rad.photon_energy_convention,
            self_absorption_mode=spec.transfer_model.self_absorption_mode,
            include_continuum=rad.include_continuum,
            electron_density_m3=rad.electron_density_m3,
        ))
    if spec.radiation_structure.include_continuum and not (is_ar_boltzmann or is_species_general):
        reasons.append(f"模型 {record.capability_id} 暂不支持电子–离子连续谱发射")
    if (
        spec.radiation_structure.broadening_mode == "physical_plasma"
        and not (is_ar_boltzmann or is_species_general)
    ):
        reasons.append(f"模型 {record.capability_id} 暂不支持 physical_plasma 多机制物理展宽")
    for consumption_reason in validate_operator_parameter_consumption(spec, numerical_options):
        if consumption_reason not in reasons:
            reasons.append(consumption_reason)
    if isinstance(spec.population_model, BoltzmannNeutralGasPopulationSpec):
        _, closure_reasons = inventory_for_population(
            spec.population_model,
            spec.radiation_structure.electron_density_m3,
        )
        for closure_reason in closure_reasons:
            if closure_reason not in reasons:
                reasons.append(closure_reason)
    if (
        isinstance(spec.population_model, ReducedCRSteadyPopulationSpec)
        and spec.population_model.eedf_model == "maxwellian"
        and spec.population_model.electron_temperature_eV is not None
        and not (1.0 <= spec.population_model.electron_temperature_eV <= 5.0)
    ):
        warnings.append(
            "Maxwellian M2 CR 的电子温度超出 1–5 eV 核验参考区间，需谨慎解释高/低温外推结果。"
        )

    req_window = (
        spec.spectral_representation.source_min_nm,
        spec.spectral_representation.source_max_nm,
    )
    stage_domains: dict[str, tuple[float, float]] = {
        "model_database_valid_nm": record.executable_coverage_nm,
        "model_catalog_coverage_nm": record.catalog_coverage_nm,
        "model_executable_coverage_nm": record.executable_coverage_nm,
        "model_validated_coverage_nm": record.validated_coverage_nm,
        "requested_source_window_nm": req_window,
    }

    effective: tuple[float, float] | None = _intersect(
        record.executable_coverage_nm,
        req_window,
    )
    if effective is None:
        reasons.append(
            f"请求源谱波段 {req_window} nm 与模型可执行覆盖域 "
            f"{record.executable_coverage_nm} nm 无交集"
        )
    elif is_ar_boltzmann:
        # BroadbandForwardParameters enforces strict bounds inside executable_coverage_nm:
        # wavelength_min_nm in [190, 1100), wavelength_max_nm in (200, 1150].
        if not _contains(record.executable_coverage_nm, req_window):
            reasons.append(
                f"请求源谱波段 {req_window} nm 超出宽波段算子可执行覆盖域 "
                f"{record.executable_coverage_nm} nm（数据库目录覆盖为 "
                f"{record.catalog_coverage_nm} nm，未接入当前宽波段执行器）"
            )
        if req_window[0] >= AR_BOLTZMANN_MIN_STRICT_UPPER_NM:
            reasons.append(
                f"宽波段算子要求 source_min_nm < {AR_BOLTZMANN_MIN_STRICT_UPPER_NM} nm，"
                f"当前为 {req_window[0]} nm"
            )
        if req_window[1] <= AR_BOLTZMANN_MAX_STRICT_LOWER_NM:
            reasons.append(
                f"宽波段算子要求 source_max_nm > {AR_BOLTZMANN_MAX_STRICT_LOWER_NM} nm，"
                f"当前为 {req_window[1]} nm"
            )

    if spec.spectral_representation.wavelength_medium is WavelengthMedium.AIR:
        stage_domains["air_dispersion_valid_nm"] = PECK_REEDER_AIR_BOUNDS_NM
        if not _contains(PECK_REEDER_AIR_BOUNDS_NM, req_window):
            reasons.append(
                f"空气波长请求波段 {req_window} nm 超出 Peck–Reeder 色散有效域 "
                f"{PECK_REEDER_AIR_BOUNDS_NM} nm（禁止外推）"
            )
        if effective is not None:
            effective = _intersect(effective, PECK_REEDER_AIR_BOUNDS_NM)
            if effective is None:
                reasons.append("空气波长坐标与 Peck–Reeder 185–1700 nm 有效域无交集")

    if effective is not None and not _contains(record.validated_coverage_nm, effective):
        warnings.append(
            f"当前请求窗口 {effective} nm 包含已数值核验区间 "
            f"{record.validated_coverage_nm} nm 之外的边缘可执行区间，结果请谨慎解释。"
        )

    if record.review_status == "unreviewed":
        warnings.append("所选动力学模型处于 unreviewed 状态，结果仅供受控方法对照。")

    # Instrument domain applies ONLY when an actual virtual instrument is enabled.
    if instrument is not None and instrument.kind != "ideal_spectrum":
        if instrument.mode == "calibrated":
            reasons.append("合成虚拟观测入口拒绝 mode='calibrated'；真实标定需经 EXP-AR 门禁")
        if instrument.ilsf_fwhm_nm.source_ref == SOURCE_WINDOW_GRATING_REF:
            optics = instrument.optics_geometry
            if optics is None or optics.reference_wavelength_nm != 0.5 * sum(req_window):
                reasons.append("光栅推导带宽的参考波长与当前源谱不匹配，请重新推导")
        fwhm = instrument.ilsf_fwhm_nm
        if (
            not replaying_archive and fwhm.value is not None and fwhm.source == "physics_estimated"
            and not fwhm.source_ref.strip() and instrument.optics_geometry is None
        ):
            reasons.append("原推导带宽缺少来源和参考波长，请重新推导或填写用户输入值")
        if instrument.wavelength_medium is not spec.spectral_representation.wavelength_medium:
            reasons.append(
                f"仪器波长介质 {instrument.wavelength_medium.value!r} 与源谱介质 "
                f"{spec.spectral_representation.wavelength_medium.value!r} 不一致"
            )
        if instrument.kind not in record.supported_instrument_kinds:
            reasons.append(
                f"模型 {record.capability_id}（{record.temporal_regime}）不支持仪器类型 "
                f"{instrument.kind!r}；允许：{record.supported_instrument_kinds}"
            )
        if (
            record.temporal_regime == "steady_state"
            and instrument.requires_transient_source
        ):
            reasons.append("稳态物理模型不可接入要求瞬态源的门控仪器")
        if (
            record.temporal_regime == "transient"
            and not instrument.requires_transient_source
        ):
            reasons.append("瞬态 CR 模型不可接入稳态仪器；请选择 PMT+MCS、ICCD 或关闭仪器")

        try:
            inst_band = instrument.observation_band_nm()
        except ValueError as error:
            reasons.append(str(error))
        else:
            if instrument.valid_wavelength_nm is not None:
                stage_domains["instrument_valid_wavelength_nm"] = instrument.valid_wavelength_nm
            if instrument.kind in ("scanning_monochromator", "pmt_mcs_time_resolved"):
                capability = assess_instrument_capabilities(instrument)
                active_parameters = instrument.active_tracked_parameters(capability)
                for name, parameter in active_parameters:
                    if parameter.valid_wavelength_nm is not None:
                        stage_domains[f"{name}.valid_wavelength_nm"] = parameter.valid_wavelength_nm
                for name, curve in (
                    ("quantum_efficiency", instrument.quantum_efficiency),
                    ("relative_response", instrument.relative_response),
                ):
                    if curve is not None and capability.parameter_roles[name] == "operator":
                        stage_domains[f"{name}.wavelength_nm"] = (
                            curve.wavelength_nm[0], curve.wavelength_nm[-1]
                        )
                if instrument.kind == "pmt_mcs_time_resolved":
                    reasons.extend(_pmt_time_domain_reasons(instrument, spec, capability))
            for name, domain in stage_domains.items():
                if name in ("model_catalog_coverage_nm", "model_validated_coverage_nm"):
                    continue
                if not _contains(domain, inst_band):
                    reasons.append(
                        f"{name} {domain} nm 未完整覆盖仪器观测波段 {inst_band} nm"
                    )
            stage_domains["instrument_observation_band_nm"] = inst_band
            if effective is not None:
                effective = _intersect(effective, inst_band)

        if (
            spec.radiation_structure.molecular_coupling == "hund_case_b_spin_summed"
            and instrument.ilsf_fwhm_nm.value is not None
            and instrument.ilsf_fwhm_nm.value < 0.25
        ):
            warnings.append(
                "N₂ Hund case (b) 近似在 FWHM < 0.25 nm 下可能引入转动温度偏差，"
                "建议改用三重态参考谱。"
            )

    return DomainIntersectionResult(
        compatible=len(reasons) == 0,
        capability_id=record.capability_id,
        preset_id=record.preset_id,
        effective_wavelength_domain_nm=effective if len(reasons) == 0 else None,
        stage_domains_nm=stage_domains,
        rejection_reasons=tuple(reasons),
        warnings=tuple(warnings),
        explicit_limitations=record.explicit_limitations,
        review_status=record.review_status,
    )
