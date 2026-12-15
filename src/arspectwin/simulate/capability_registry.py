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

from typing import Literal

from pydantic import ConfigDict, Field

from arspectwin.instrument.virtual_twin import VirtualInstrumentConfig
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.scientific_spec import (
    BoltzmannNeutralGasPopulationSpec,
    BoltzmannUpperColumnPopulationSpec,
    MolecularRotationalBoltzmannSpec,
    PrescribedArN2SuperpositionSpec,
    ReducedCRSteadyPopulationSpec,
    ReducedCRTransientPopulationSpec,
    ScientificModelSpec,
    ScientificPresetId,
    TransferMode,
)

PECK_REEDER_AIR_BOUNDS_NM: tuple[float, float] = (185.0, 1700.0)


class ModelCapabilityRecord(StrictModel):
    """Authoritative 7-dimension scientific capability & validity-domain record."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    capability_id: str
    preset_id: ScientificPresetId
    label: str
    species: tuple[str, ...]
    temporal_regime: Literal["steady_state", "transient"]
    database_coverage: str
    computable_transitions: str
    kinetics_state_space: str
    wavelength_valid_nm: tuple[float, float]
    supported_wavelength_media: tuple[Literal["vacuum", "air"], ...]
    supported_transfer_modes: tuple[TransferMode, ...]
    supported_instrument_kinds: tuple[str, ...]
    diagnostic_applicable: bool
    diagnostic_scope: str
    evidence_level: Literal["E2", "E3"]
    review_status: Literal["simulation_assumption_only", "unreviewed"]
    explicit_limitations: tuple[str, ...]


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
        wavelength_valid_nm=(45.0, 7000.0),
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
        kinetics_state_space="Independent Boltzmann per species (no Saha / no charge neutrality)",
        wavelength_valid_nm=(45.0, 7000.0),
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
            "No self-consistent Saha ionization balance or quasi-neutrality enforcement.",
            "Ar II state-resolved CR kinetics is NOT implemented (V04-W2 BLOCKED).",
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
)

CAPABILITY_BY_PRESET: dict[ScientificPresetId, ModelCapabilityRecord] = {
    rec.preset_id: rec for rec in CAPABILITY_REGISTRY
}

UNIMPLEMENTED_CAPABILITIES: tuple[str, ...] = (
    "ar_ii_state_resolved_cr_kinetics",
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
    if spec.preset_id is not None and spec.preset_id in CAPABILITY_BY_PRESET:
        return CAPABILITY_BY_PRESET[spec.preset_id]
    pop = spec.population_model
    if isinstance(pop, (BoltzmannUpperColumnPopulationSpec, BoltzmannNeutralGasPopulationSpec)):
        if "Ar II" in spec.species_composition.species:
            return CAPABILITY_BY_PRESET["ar_i_ar_ii"]
        return CAPABILITY_BY_PRESET["ar_i"]
    if isinstance(pop, ReducedCRSteadyPopulationSpec):
        return (
            CAPABILITY_BY_PRESET["m2_eedf"]
            if pop.eedf_model == "tabulated_eedf"
            else CAPABILITY_BY_PRESET["m2_cr"]
        )
    if isinstance(pop, ReducedCRTransientPopulationSpec):
        return CAPABILITY_BY_PRESET["transient_ar_i"]
    if isinstance(pop, MolecularRotationalBoltzmannSpec):
        return (
            CAPABILITY_BY_PRESET["n2_triplet"]
            if spec.radiation_structure.molecular_coupling == "exact_3pi_triplet_reference"
            else CAPABILITY_BY_PRESET["n2_sps"]
        )
    if isinstance(pop, PrescribedArN2SuperpositionSpec):
        return CAPABILITY_BY_PRESET["ar_n2"]
    raise ValueError(f"no registered capability record for population model {pop.kind!r}")


def _intersect(
    a: tuple[float, float], b: tuple[float, float]
) -> tuple[float, float] | None:
    lo = max(a[0], b[0])
    hi = min(a[1], b[1])
    if hi <= lo:
        return None
    return (lo, hi)


def evaluate_scientific_compatibility(
    spec: ScientificModelSpec,
    instrument: VirtualInstrumentConfig | None = None,
) -> DomainIntersectionResult:
    """Compute pre-flight multi-stage compatibility and Omega_valid domain intersection (A05).

    When ``instrument`` is ``None`` or ``ideal_spectrum``, instrument bounds NEVER restrict
    the physical source synthesis domain.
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

    stage_domains: dict[str, tuple[float, float]] = {
        "model_database_valid_nm": record.wavelength_valid_nm,
        "requested_source_window_nm": (
            spec.spectral_representation.source_min_nm,
            spec.spectral_representation.source_max_nm,
        ),
    }

    effective: tuple[float, float] | None = _intersect(
        record.wavelength_valid_nm,
        stage_domains["requested_source_window_nm"],
    )
    if effective is None:
        reasons.append(
            f"请求源谱波段 {stage_domains['requested_source_window_nm']} nm 与模型有效覆盖域 "
            f"{record.wavelength_valid_nm} nm 无交集"
        )

    if spec.spectral_representation.wavelength_medium is WavelengthMedium.AIR:
        stage_domains["air_dispersion_valid_nm"] = PECK_REEDER_AIR_BOUNDS_NM
        if effective is not None:
            effective = _intersect(effective, PECK_REEDER_AIR_BOUNDS_NM)
            if effective is None:
                reasons.append("空气波长坐标与 Peck–Reeder 185–1700 nm 有效域无交集")

    if record.review_status == "unreviewed":
        warnings.append("所选动力学模型处于 unreviewed 状态，结果仅供受控方法对照。")

    # Instrument domain applies ONLY when an actual virtual instrument is enabled.
    if instrument is not None and instrument.kind != "ideal_spectrum":
        if instrument.mode == "calibrated":
            reasons.append("合成虚拟观测入口拒绝 mode='calibrated'；真实标定需经 EXP-AR 门禁")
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

        offset_nm = float(instrument.wavelength_offset_nm.value or 0.0)
        half_passband_nm = (
            0.5 * float(instrument.ilsf_fwhm_nm.value or 0.0)
            if instrument.kind == "scanning_monochromator"
            else 0.0
        )
        inst_band = (
            instrument.band_min_nm + offset_nm - half_passband_nm,
            instrument.band_max_nm + offset_nm + half_passband_nm,
        )
        stage_domains["instrument_observation_band_nm"] = inst_band
        if record.temporal_regime == "steady_state":
            src_lo, src_hi = stage_domains["requested_source_window_nm"]
            if inst_band[0] < src_lo - 1e-9 or inst_band[1] > src_hi + 1e-9:
                reasons.append(
                    f"稳态源谱波段 {(src_lo, src_hi)} nm 未完整覆盖仪器观测通带 "
                    f"{(round(inst_band[0], 6), round(inst_band[1], 6))} nm"
                )
        if effective is not None:
            effective = _intersect(effective, inst_band)
            if effective is None:
                reasons.append(
                    f"仪器观测波段 {inst_band} nm 与有效物理源谱域无交集"
                )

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
