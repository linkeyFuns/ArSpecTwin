"""Authoritative Operator Parameter Consumption Matrix and pre-flight enforcement (V0.9.2 C02).

Prevents any scientific or numerical parameter accepted by ``ScientificModelSpec`` /
``NumericalSynthesisOptions`` from being silently ignored by the resolved physical operator.

Every registered scientific operator declares an explicit consumption status for every
configurable parameter:
- ``physics_consumed``: actively enters physical calculation equations.
- ``numerical_control``: actively controls grid discretization or ODE solver tolerances.
- ``provenance_only``: recorded for provenance/metadata only (no numerical effect).
- ``not_applicable``: not defined for this physical model family (non-default values rejected).
- ``unsupported``: physically meaningful in principle but not yet implemented by this operator
  (non-default / requested values rejected pre-flight).
"""

from __future__ import annotations

from typing import Literal

from pydantic import ConfigDict

from arspectwin.schemas import StrictModel
from arspectwin.simulate.scientific_spec import (
    BoltzmannNeutralGasPopulationSpec,
    BoltzmannUpperColumnPopulationSpec,
    BroadeningModelName,
    MolecularRotationalBoltzmannSpec,
    NumericalSynthesisOptions,
    PhotonEnergyConventionName,
    PrescribedArN2SuperpositionSpec,
    ReducedCRSteadyPopulationSpec,
    ReducedCRTransientPopulationSpec,
    ScientificModelSpec,
)
from arspectwin.simulate.species_contract import SpeciesIndependentPopulationSpec

OperatorKey = Literal[
    "ar_boltzmann_broadband",
    "m2_cr_steady_maxwellian",
    "m2_cr_steady_eedf",
    "n2_sps_hund_b",
    "n2_sps_triplet_reference",
    "ar_n2_independent_superposition",
    "transient_ar_i_stiff_cr",
    "species_general_independent",
]

ALL_OPERATOR_KEYS: tuple[OperatorKey, ...] = (
    "ar_boltzmann_broadband",
    "m2_cr_steady_maxwellian",
    "m2_cr_steady_eedf",
    "n2_sps_hund_b",
    "n2_sps_triplet_reference",
    "ar_n2_independent_superposition",
    "transient_ar_i_stiff_cr",
    "species_general_independent",
)

ParameterConsumptionStatus = Literal[
    "physics_consumed",
    "numerical_control",
    "provenance_only",
    "not_applicable",
    "unsupported",
]

DEFAULT_NUMERICAL_OPTIONS = NumericalSynthesisOptions()
DEFAULT_CONTINUUM_GAUNT_FF = 1.2
DEFAULT_CONTINUUM_BIBERMAN_XI_FB = 1.5


class OperatorParameterConsumptionEntry(StrictModel):
    """Consumption status of a single schema field for one scientific operator."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    parameter_path: str
    status: ParameterConsumptionStatus
    notes: str


class OperatorConsumptionProfile(StrictModel):
    """Complete parameter consumption contract for one scientific operator."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    operator_key: OperatorKey
    supported_broadening_modes: tuple[BroadeningModelName, ...]
    supported_photon_energy_conventions: tuple[PhotonEnergyConventionName, ...]
    entries: tuple[OperatorParameterConsumptionEntry, ...]


def resolve_operator_key(spec: ScientificModelSpec) -> OperatorKey:
    """Resolve the authoritative scientific operator key for a ScientificModelSpec."""
    pop = spec.population_model
    if isinstance(pop, (BoltzmannUpperColumnPopulationSpec, BoltzmannNeutralGasPopulationSpec)):
        return "ar_boltzmann_broadband"
    if isinstance(pop, ReducedCRSteadyPopulationSpec):
        if pop.eedf_model == "maxwellian":
            return "m2_cr_steady_maxwellian"
        return "m2_cr_steady_eedf"
    if isinstance(pop, MolecularRotationalBoltzmannSpec):
        if spec.radiation_structure.molecular_coupling == "exact_3pi_triplet_reference":
            return "n2_sps_triplet_reference"
        return "n2_sps_hund_b"
    if isinstance(pop, PrescribedArN2SuperpositionSpec):
        return "ar_n2_independent_superposition"
    if isinstance(pop, ReducedCRTransientPopulationSpec):
        return "transient_ar_i_stiff_cr"
    if isinstance(pop, SpeciesIndependentPopulationSpec):
        return "species_general_independent"
    raise ValueError(f"Unsupported population_model kind: {pop.kind!r}")


def _entry(
    parameter_path: str, status: ParameterConsumptionStatus, notes: str
) -> OperatorParameterConsumptionEntry:
    return OperatorParameterConsumptionEntry(
        parameter_path=parameter_path,
        status=status,
        notes=notes,
    )


def _common_non_broadband_entries(
    *,
    operator_label: str,
    supports_photon_convention: bool,
    supports_n2_bands: bool,
    supports_max_rotational_quantum: bool,
    supports_source_grid_points: bool,
    supports_transient_solver: bool,
) -> tuple[OperatorParameterConsumptionEntry, ...]:
    return (
        _entry(
            "radiation_structure.broadening_mode",
            "physics_consumed",
            f"{operator_label} 仅支持 manual 固定本征线宽模式；其他模式在预检拒绝。",
        ),
        _entry(
            "radiation_structure.gas_temperature_K",
            "unsupported",
            f"{operator_label} 暂未实现基于气体温度 T_g 的逐线热多普勒展宽推导。",
        ),
        _entry(
            "radiation_structure.gaussian_sigma_m",
            "physics_consumed",
            "参与 Voigt/Gaussian 发射线型卷积。",
        ),
        _entry(
            "radiation_structure.lorentz_hwhm_m",
            "physics_consumed",
            "参与 Voigt 洛伦兹半宽计算。",
        ),
        _entry(
            "radiation_structure.photon_energy_convention",
            "physics_consumed" if supports_photon_convention else "unsupported",
            (
                "透传至底层发射谱算子与 SpectrumV2 契约。"
                if supports_photon_convention
                else f"{operator_label} 严格按分子能级项差 (level_energy_difference) 定义光子能量。"
            ),
        ),
        _entry(
            "radiation_structure.include_continuum",
            "unsupported",
            f"{operator_label} 仅计算离散线谱/分子带，不支持电子–离子连续谱。",
        ),
        _entry(
            "radiation_structure.electron_density_m3",
            "not_applicable",
            "该算子不消费 radiation_structure.electron_density_m3"
            "（CR 电子密度由 population_model 提供）。",
        ),
        _entry(
            "radiation_structure.electron_temperature_eV",
            "not_applicable",
            "该算子不消费 radiation_structure.electron_temperature_eV"
            "（CR 电子温度由 population_model 提供）。",
        ),
        _entry(
            "radiation_structure.include_natural_broadening",
            "not_applicable",
            "仅 ar_boltzmann_broadband physical_plasma 模式消费。",
        ),
        _entry(
            "radiation_structure.include_vdw_broadening",
            "not_applicable",
            "仅 ar_boltzmann_broadband physical_plasma 模式消费。",
        ),
        _entry(
            "radiation_structure.include_stark_broadening",
            "not_applicable",
            "仅 ar_boltzmann_broadband physical_plasma 模式消费。",
        ),
        _entry(
            "radiation_structure.include_free_free",
            "not_applicable",
            "仅 ar_boltzmann_broadband 连续谱开启时消费。",
        ),
        _entry(
            "radiation_structure.include_free_bound",
            "not_applicable",
            "仅 ar_boltzmann_broadband 连续谱开启时消费。",
        ),
        _entry(
            "radiation_structure.continuum_gaunt_ff",
            "not_applicable",
            "仅 ar_boltzmann_broadband 连续谱开启时消费。",
        ),
        _entry(
            "radiation_structure.continuum_biberman_xi_fb",
            "not_applicable",
            "仅 ar_boltzmann_broadband 连续谱开启时消费。",
        ),
        _entry(
            "radiation_structure.require_observed_wavelength",
            "not_applicable",
            "仅 ar_boltzmann_broadband NIST 谱线筛选消费。",
        ),
        _entry(
            "radiation_structure.n2_band_ids",
            "physics_consumed" if supports_n2_bands else "not_applicable",
            "筛选 N₂ SPS 振动带。" if supports_n2_bands else "仅含 N₂ 分子带的算子消费。",
        ),
        _entry(
            "radiation_structure.max_rotational_quantum",
            "physics_consumed" if supports_max_rotational_quantum else "not_applicable",
            (
                "设定 N₂ 转动量子数截断上界。"
                if supports_max_rotational_quantum
                else "仅含 N₂ 分子带的算子消费。"
            ),
        ),
        _entry(
            "transfer_model.line_of_sight_m",
            "not_applicable",
            "该算子光程由 population_model.line_of_sight_m 或上态柱密度定义，"
            "不消费 transfer_model.line_of_sight_m。",
        ),
        _entry(
            "spectral_representation.wavelength_medium",
            "physics_consumed",
            "决定源谱网格介质及 Peck–Reeder 空气/真空色散转换。",
        ),
        _entry(
            "spectral_representation.source_sampling_fwhm_nm",
            "numerical_control",
            "控制源谱网格分辨率步长。",
        ),
        _entry(
            "numerical_options.source_sampling_fwhm_nm",
            "numerical_control",
            "若提供则覆盖 spectral_representation.source_sampling_fwhm_nm。",
        ),
        _entry(
            "numerical_options.source_grid_points",
            "numerical_control" if supports_source_grid_points else "not_applicable",
            (
                "控制自适应源谱网格基础点数。"
                if supports_source_grid_points
                else (
                    f"{operator_label} 仅按 source_sampling_fwhm_nm 构造源网格，"
                    "不消费 source_grid_points。"
                )
            ),
        ),
        _entry(
            "numerical_options.transient_rtol",
            "numerical_control" if supports_transient_solver else "not_applicable",
            (
                "刚性瞬态 ODE 求解器相对容差。"
                if supports_transient_solver
                else "仅瞬态 ODE 算子消费。"
            ),
        ),
        _entry(
            "numerical_options.transient_atol_rel",
            "numerical_control" if supports_transient_solver else "not_applicable",
            (
                "刚性瞬态 ODE 求解器相对绝对容差。"
                if supports_transient_solver
                else "仅瞬态 ODE 算子消费。"
            ),
        ),
    )


def _species_general_entries() -> tuple[OperatorParameterConsumptionEntry, ...]:
    base = {
        entry.parameter_path: entry
        for entry in _common_non_broadband_entries(
            operator_label="species_general_independent",
            supports_photon_convention=True,
            supports_n2_bands=False,
            supports_max_rotational_quantum=False,
            supports_source_grid_points=True,
            supports_transient_solver=False,
        )
    }
    overrides = (
        _entry(
            "radiation_structure.broadening_mode",
            "physics_consumed",
            "支持 manual 固定线宽或 physical_plasma 物种数据驱动多机制展宽。",
        ),
        _entry(
            "radiation_structure.gas_temperature_K",
            "physics_consumed",
            "仅 physical_plasma 模式下参与多普勒/vdW 展宽；manual 模式不得传入。",
        ),
        _entry(
            "radiation_structure.gaussian_sigma_m",
            "physics_consumed",
            "仅在 manual 模式下作为固定高斯展宽参与 Voigt/Gaussian 卷积。",
        ),
        _entry(
            "radiation_structure.lorentz_hwhm_m",
            "physics_consumed",
            "manual 模式下为固定洛伦兹半宽；physical_plasma 模式下作为附加洛伦兹半宽。",
        ),
        _entry(
            "radiation_structure.include_continuum",
            "physics_consumed",
            "启用时按粒子库存离子密度与目录 continuum_data 调用通用电子–离子连续谱。",
        ),
        _entry(
            "radiation_structure.electron_density_m3",
            "physics_consumed",
            "在 physical_plasma 含 Stark 或启用连续谱时参与计算；其他组合拒绝非空值。",
        ),
        _entry(
            "radiation_structure.electron_temperature_eV",
            "physics_consumed",
            "在 physical_plasma 含 Stark 或启用连续谱时参与计算；其他组合拒绝非空值。",
        ),
        _entry(
            "radiation_structure.include_natural_broadening",
            "physics_consumed",
            "physical_plasma 模式下启用/关闭自然展宽（公式通用）。",
        ),
        _entry(
            "radiation_structure.include_vdw_broadening",
            "physics_consumed",
            "physical_plasma 模式下启用/关闭由目录碰撞对数据驱动的 vdW 展宽。",
        ),
        _entry(
            "radiation_structure.include_stark_broadening",
            "physics_consumed",
            "physical_plasma 模式下启用/关闭由目录逐线 Stark 数据驱动的展宽。",
        ),
        _entry(
            "radiation_structure.include_free_free",
            "physics_consumed",
            "连续谱开启时选择是否计算自由–自由分量。",
        ),
        _entry(
            "radiation_structure.include_free_bound",
            "physics_consumed",
            "连续谱开启时选择是否计算自由–束缚分量。",
        ),
        _entry(
            "radiation_structure.continuum_gaunt_ff",
            "not_applicable",
            "通用物种连续谱从目录 physics_data.continuum_data 读取 gaunt_ff，拒绝全局覆盖。",
        ),
        _entry(
            "radiation_structure.continuum_biberman_xi_fb",
            "not_applicable",
            "通用物种连续谱从目录 physics_data.continuum_data 读取 xi_fb，拒绝全局覆盖。",
        ),
        _entry(
            "radiation_structure.require_observed_wavelength",
            "not_applicable",
            "通用目录按目录跃迁集合计算，不使用 NIST observed 波长筛选。",
        ),
        _entry(
            "transfer_model.line_of_sight_m",
            "physics_consumed",
            "uniform_slab 自吸收与连续谱要求显式光程；光学薄且无连续谱时拒绝非空值。",
        ),
        _entry(
            "spectral_representation.wavelength_medium",
            "physics_consumed",
            "决定源谱网格介质及空气/真空色散转换。",
        ),
        _entry(
            "spectral_representation.source_sampling_fwhm_nm",
            "numerical_control",
            "控制自适应源谱网格分辨率步长。",
        ),
        _entry(
            "numerical_options.source_grid_points",
            "numerical_control",
            "控制自适应源谱网格基础点数。",
        ),
    )
    for entry in overrides:
        base[entry.parameter_path] = entry
    return tuple(base.values())


OPERATOR_PARAMETER_CONSUMPTION_MATRIX: tuple[OperatorConsumptionProfile, ...] = (
    OperatorConsumptionProfile(
        operator_key="ar_boltzmann_broadband",
        supported_broadening_modes=("doppler_gas_temperature", "physical_plasma", "manual"),
        supported_photon_energy_conventions=(
            "level_energy_difference",
            "hc_over_tabulated_wavelength",
        ),
        entries=(
            _entry(
                "radiation_structure.broadening_mode",
                "physics_consumed",
                "支持 doppler_gas_temperature / physical_plasma / manual 三种本征展宽模式。",
            ),
            _entry(
                "radiation_structure.gas_temperature_K",
                "physics_consumed",
                "在 doppler_gas_temperature 与 physical_plasma 模式下参与计算；"
                "manual 模式下不得传入。",
            ),
            _entry(
                "radiation_structure.gaussian_sigma_m",
                "physics_consumed",
                "仅在 manual 展宽模式下参与计算；doppler/physical_plasma 模式下不得传入。",
            ),
            _entry(
                "radiation_structure.lorentz_hwhm_m",
                "physics_consumed",
                "参与 Voigt 附加洛伦兹半宽计算。",
            ),
            _entry(
                "radiation_structure.photon_energy_convention",
                "physics_consumed",
                "透传至 BroadbandForwardParameters 与 SpectrumV2。",
            ),
            _entry(
                "radiation_structure.include_continuum",
                "physics_consumed",
                "启用自由–自由与 Biberman 自由–束缚连续谱。",
            ),
            _entry(
                "radiation_structure.electron_density_m3",
                "physics_consumed",
                "在 physical_plasma（含 Stark）或启用至少一个连续谱分量时参与计算；"
                "未启用时不得传入。",
            ),
            _entry(
                "radiation_structure.electron_temperature_eV",
                "physics_consumed",
                "在 physical_plasma（含 Stark）或启用至少一个连续谱分量时参与计算；"
                "未启用时不得传入。",
            ),
            _entry(
                "radiation_structure.include_natural_broadening",
                "physics_consumed",
                "仅在 physical_plasma 模式下消费；非该模式修改开关在预检拒绝。",
            ),
            _entry(
                "radiation_structure.include_vdw_broadening",
                "physics_consumed",
                "仅在 physical_plasma 模式下消费；非该模式修改开关在预检拒绝。",
            ),
            _entry(
                "radiation_structure.include_stark_broadening",
                "physics_consumed",
                "仅在 physical_plasma 模式下消费；非该模式修改开关在预检拒绝。",
            ),
            _entry(
                "radiation_structure.include_free_free",
                "physics_consumed",
                "仅在 include_continuum=True 时生效。",
            ),
            _entry(
                "radiation_structure.include_free_bound",
                "physics_consumed",
                "仅在 include_continuum=True 时生效。",
            ),
            _entry(
                "radiation_structure.continuum_gaunt_ff",
                "physics_consumed",
                "仅在启用自由–自由连续谱分量时消费。",
            ),
            _entry(
                "radiation_structure.continuum_biberman_xi_fb",
                "physics_consumed",
                "仅在启用自由–束缚连续谱分量时消费。",
            ),
            _entry(
                "radiation_structure.require_observed_wavelength",
                "physics_consumed",
                "在真空与空气 NIST 线表筛选中控制是否仅保留实测中心波长跃迁。",
            ),
            _entry(
                "radiation_structure.n2_band_ids",
                "not_applicable",
                "Ar 原子宽波段算子不支持分子带筛选。",
            ),
            _entry(
                "radiation_structure.max_rotational_quantum",
                "not_applicable",
                "Ar 原子宽波段算子不支持分子转动截断。",
            ),
            _entry(
                "transfer_model.line_of_sight_m",
                "physics_consumed",
                "仅在 boltzmann_upper_column 且启用连续谱或自吸收时消费；"
                "boltzmann_neutral_gas 由 population_model.line_of_sight_m 定义。",
            ),
            _entry(
                "population_model.charge_balance_mode",
                "physics_consumed",
                "independent 保持独立电荷行为并如实报告电荷残差（若声明总氩密度仍两模式校验）；"
                "require_quasineutral_argon_only 要求显式电子密度等于 Ar+ 密度，"
                "不一致时在预检与执行明确拒绝。",
            ),
            _entry(
                "population_model.total_argon_density_m3",
                "physics_consumed",
                "可选声明的总氩密度；提供时在两种模式下均校验 n_Ar + n_Ar+ 与之相符，"
                "不一致时在预检与执行明确拒绝。",
            ),
            _entry(
                "spectral_representation.wavelength_medium",
                "physics_consumed",
                "选择真空或空气 NIST 源表与坐标介质。",
            ),
            _entry(
                "spectral_representation.source_sampling_fwhm_nm",
                "numerical_control",
                "控制自适应宽波段源谱网格加密步长。",
            ),
            _entry(
                "numerical_options.source_sampling_fwhm_nm",
                "numerical_control",
                "若提供则覆盖 spectral_representation.source_sampling_fwhm_nm。",
            ),
            _entry(
                "numerical_options.source_grid_points",
                "not_applicable",
                "宽波段算子使用自适应线核网格，不消费固定 source_grid_points。",
            ),
            _entry(
                "numerical_options.transient_rtol",
                "not_applicable",
                "稳态宽波段算子不使用 ODE 相对容差。",
            ),
            _entry(
                "numerical_options.transient_atol_rel",
                "not_applicable",
                "稳态宽波段算子不使用 ODE 绝对容差。",
            ),
        ),
    ),
    OperatorConsumptionProfile(
        operator_key="m2_cr_steady_maxwellian",
        supported_broadening_modes=("manual",),
        supported_photon_energy_conventions=(
            "level_energy_difference",
            "hc_over_tabulated_wavelength",
        ),
        entries=_common_non_broadband_entries(
            operator_label="m2_cr_steady_maxwellian",
            supports_photon_convention=True,
            supports_n2_bands=False,
            supports_max_rotational_quantum=False,
            supports_source_grid_points=True,
            supports_transient_solver=False,
        ),
    ),
    OperatorConsumptionProfile(
        operator_key="m2_cr_steady_eedf",
        supported_broadening_modes=("manual",),
        supported_photon_energy_conventions=(
            "level_energy_difference",
            "hc_over_tabulated_wavelength",
        ),
        entries=_common_non_broadband_entries(
            operator_label="m2_cr_steady_eedf",
            supports_photon_convention=True,
            supports_n2_bands=False,
            supports_max_rotational_quantum=False,
            supports_source_grid_points=True,
            supports_transient_solver=False,
        ),
    ),
    OperatorConsumptionProfile(
        operator_key="n2_sps_hund_b",
        supported_broadening_modes=("manual",),
        supported_photon_energy_conventions=("level_energy_difference",),
        entries=_common_non_broadband_entries(
            operator_label="n2_sps_hund_b",
            supports_photon_convention=False,
            supports_n2_bands=True,
            supports_max_rotational_quantum=True,
            supports_source_grid_points=False,
            supports_transient_solver=False,
        ),
    ),
    OperatorConsumptionProfile(
        operator_key="n2_sps_triplet_reference",
        supported_broadening_modes=("manual",),
        supported_photon_energy_conventions=("level_energy_difference",),
        entries=_common_non_broadband_entries(
            operator_label="n2_sps_triplet_reference",
            supports_photon_convention=False,
            supports_n2_bands=True,
            supports_max_rotational_quantum=True,
            supports_source_grid_points=False,
            supports_transient_solver=False,
        ),
    ),
    OperatorConsumptionProfile(
        operator_key="ar_n2_independent_superposition",
        supported_broadening_modes=("manual",),
        supported_photon_energy_conventions=("level_energy_difference",),
        entries=_common_non_broadband_entries(
            operator_label="ar_n2_independent_superposition",
            supports_photon_convention=False,
            supports_n2_bands=True,
            supports_max_rotational_quantum=True,
            supports_source_grid_points=False,
            supports_transient_solver=False,
        ),
    ),
    OperatorConsumptionProfile(
        operator_key="transient_ar_i_stiff_cr",
        supported_broadening_modes=("manual",),
        supported_photon_energy_conventions=(
            "level_energy_difference",
            "hc_over_tabulated_wavelength",
        ),
        entries=_common_non_broadband_entries(
            operator_label="transient_ar_i_stiff_cr",
            supports_photon_convention=True,
            supports_n2_bands=False,
            supports_max_rotational_quantum=False,
            supports_source_grid_points=True,
            supports_transient_solver=True,
        ),
    ),
    OperatorConsumptionProfile(
        operator_key="species_general_independent",
        supported_broadening_modes=("manual", "physical_plasma"),
        supported_photon_energy_conventions=(
            "level_energy_difference",
            "hc_over_tabulated_wavelength",
        ),
        entries=_species_general_entries(),
    ),
)

OPERATOR_CONSUMPTION_BY_KEY: dict[OperatorKey, OperatorConsumptionProfile] = {
    profile.operator_key: profile for profile in OPERATOR_PARAMETER_CONSUMPTION_MATRIX
}


def _check_non_default_continuum_fields(
    spec: ScientificModelSpec, reasons: list[str], op_key: OperatorKey
) -> None:
    rad = spec.radiation_structure
    if not rad.include_continuum:
        if not rad.include_free_free or not rad.include_free_bound:
            reasons.append(
                f"算子 {op_key} 未启用连续谱（include_continuum=False），"
                "不得修改 include_free_free / include_free_bound"
            )
        if (
            rad.continuum_gaunt_ff != DEFAULT_CONTINUUM_GAUNT_FF
            or rad.continuum_biberman_xi_fb != DEFAULT_CONTINUUM_BIBERMAN_XI_FB
        ):
            reasons.append(
                f"算子 {op_key} 未启用连续谱（include_continuum=False），"
                "continuum_gaunt_ff / continuum_biberman_xi_fb 不会参与计算"
            )
    else:
        if not rad.include_free_free and not rad.include_free_bound:
            reasons.append("启用连续谱需要至少一个自由–自由或自由–束缚分量")
        if not rad.include_free_free and rad.continuum_gaunt_ff != DEFAULT_CONTINUUM_GAUNT_FF:
            reasons.append("关闭自由–自由分量时不会消费 continuum_gaunt_ff")
        if (
            not rad.include_free_bound
            and rad.continuum_biberman_xi_fb != DEFAULT_CONTINUUM_BIBERMAN_XI_FB
        ):
            reasons.append("关闭自由–束缚分量时不会消费 continuum_biberman_xi_fb")


def _check_non_default_physical_broadening_flags(
    spec: ScientificModelSpec, reasons: list[str], op_key: OperatorKey
) -> None:
    rad = spec.radiation_structure
    if rad.broadening_mode != "physical_plasma" and (
        not rad.include_natural_broadening
        or not rad.include_vdw_broadening
        or not rad.include_stark_broadening
    ):
        reasons.append(
            f"算子 {op_key} 当前 broadening_mode={rad.broadening_mode!r}，"
            "自然/范德瓦尔斯/斯塔克展宽开关仅在 physical_plasma 模式下生效"
        )


def validate_operator_parameter_consumption(
    spec: ScientificModelSpec,
    numerical_options: NumericalSynthesisOptions | None = None,
) -> tuple[str, ...]:
    """Return pre-flight rejection reasons for any parameter not consumed by the target operator."""
    op_key = resolve_operator_key(spec)
    profile = OPERATOR_CONSUMPTION_BY_KEY[op_key]
    rad = spec.radiation_structure
    trans = spec.transfer_model
    pop = spec.population_model
    reasons: list[str] = []

    if rad.broadening_mode not in profile.supported_broadening_modes:
        reasons.append(
            f"算子 {op_key} 仅支持 broadening_mode={profile.supported_broadening_modes}，"
            f"不支持 {rad.broadening_mode!r}"
        )

    if rad.photon_energy_convention not in profile.supported_photon_energy_conventions:
        reasons.append(
            f"算子 {op_key} 仅支持 photon_energy_convention="
            f"{profile.supported_photon_energy_conventions}，"
            f"不支持 {rad.photon_energy_convention!r}"
        )

    if rad.broadening_mode == "manual":
        if rad.gas_temperature_K is not None:
            reasons.append(
                f"算子 {op_key} 在 broadening_mode='manual' 下不消费 gas_temperature_K，"
                "请移除该参数或切换至物理展宽模式"
            )
        if op_key in ("ar_boltzmann_broadband", "species_general_independent"):
            if (rad.gaussian_sigma_m is None or rad.gaussian_sigma_m == 0.0) and (
                rad.lorentz_hwhm_m == 0.0
            ):
                reasons.append(
                    f"{op_key} 在 manual 展宽模式下要求 gaussian_sigma_m > 0 或 lorentz_hwhm_m > 0"
                )
        elif rad.gaussian_sigma_m is None or rad.gaussian_sigma_m <= 0.0:
            reasons.append(f"算子 {op_key} 在 manual 展宽模式下要求显式提供正值 gaussian_sigma_m")
    elif rad.gaussian_sigma_m is not None:
        reasons.append(
            f"算子 {op_key} 在 broadening_mode={rad.broadening_mode!r} 下按物理模型推导高斯展宽，"
            "不消费手动 gaussian_sigma_m"
        )

    if op_key == "ar_boltzmann_broadband":
        closure_needs_electrons = (
            isinstance(pop, BoltzmannNeutralGasPopulationSpec)
            and pop.charge_balance_mode == "require_quasineutral_argon_only"
        )
        if not rad.uses_electron_inputs:
            if closure_needs_electrons:
                if rad.electron_temperature_eV is not None:
                    reasons.append(
                        "ar_boltzmann_broadband 的 charge_balance_mode 仅消费 "
                        "electron_density_m3；未启用连续谱与斯塔克展宽时不消费 "
                        "electron_temperature_eV"
                    )
            elif rad.electron_density_m3 is not None or rad.electron_temperature_eV is not None:
                reasons.append(
                    "ar_boltzmann_broadband 未启用连续谱与斯塔克展宽时，"
                    "electron_density_m3 / electron_temperature_eV 不会参与计算"
                )
        _check_non_default_continuum_fields(spec, reasons, op_key)
        _check_non_default_physical_broadening_flags(spec, reasons, op_key)
        if rad.n2_band_ids is not None:
            reasons.append("ar_boltzmann_broadband 不适用 n2_band_ids")
        if rad.max_rotational_quantum is not None:
            reasons.append("ar_boltzmann_broadband 不适用 max_rotational_quantum")
        if isinstance(pop, BoltzmannNeutralGasPopulationSpec) and trans.line_of_sight_m is not None:
            reasons.append(
                "boltzmann_neutral_gas 模式已由 population_model.line_of_sight_m 定义光程，"
                "不得同时设置 transfer_model.line_of_sight_m"
            )
        if (
            isinstance(pop, BoltzmannUpperColumnPopulationSpec)
            and trans.mode == "optically_thin"
            and not rad.include_continuum
            and trans.line_of_sight_m is not None
        ):
            reasons.append(
                "boltzmann_upper_column 光学薄且未启用连续谱时，光程已并入上态柱密度，"
                "transfer_model.line_of_sight_m 不会参与计算"
            )
    elif op_key == "species_general_independent":
        if rad.uses_electron_inputs:
            if rad.electron_density_m3 is None or rad.electron_temperature_eV is None:
                reasons.append(
                    "species_general_independent 启用 Stark 或连续谱时必须提供 "
                    "electron_density_m3 与 electron_temperature_eV"
                )
        elif rad.electron_density_m3 is not None or rad.electron_temperature_eV is not None:
            reasons.append(
                "species_general_independent 未启用 Stark 或连续谱时，"
                "不消费 radiation_structure.electron_density_m3 / electron_temperature_eV"
            )
        _check_non_default_continuum_fields(spec, reasons, op_key)
        _check_non_default_physical_broadening_flags(spec, reasons, op_key)
        if (
            rad.continuum_gaunt_ff != DEFAULT_CONTINUUM_GAUNT_FF
            or rad.continuum_biberman_xi_fb != DEFAULT_CONTINUUM_BIBERMAN_XI_FB
        ):
            reasons.append(
                "species_general_independent 从物种目录 physics_data.continuum_data 读取 "
                "gaunt_ff / biberman_xi_fb，不接受全局 continuum_gaunt_ff / "
                "continuum_biberman_xi_fb 覆盖"
            )
        if rad.require_observed_wavelength:
            reasons.append(f"算子 {op_key} 不适用 require_observed_wavelength=True")
        if rad.n2_band_ids is not None:
            reasons.append(f"算子 {op_key} 不适用 n2_band_ids")
        if rad.max_rotational_quantum is not None:
            reasons.append(f"算子 {op_key} 不适用 max_rotational_quantum")
        needs_line_of_sight = trans.mode == "uniform_slab" or rad.include_continuum
        if needs_line_of_sight:
            if trans.line_of_sight_m is None:
                reasons.append(
                    f"算子 {op_key} 在 uniform_slab 或连续谱模式下要求显式 "
                    "transfer_model.line_of_sight_m"
                )
        elif trans.line_of_sight_m is not None:
            reasons.append(
                f"算子 {op_key} 在光学薄且未启用连续谱时不消费 transfer_model.line_of_sight_m"
            )
        if trans.metastable_4s_density_m3 is not None:
            reasons.append(f"算子 {op_key} 不消费 Ar 专用 transfer_model.metastable_4s_density_m3")
    else:
        if rad.electron_density_m3 is not None or rad.electron_temperature_eV is not None:
            reasons.append(
                f"算子 {op_key} 不消费 radiation_structure.electron_density_m3 / "
                "electron_temperature_eV"
            )
        _check_non_default_continuum_fields(spec, reasons, op_key)
        _check_non_default_physical_broadening_flags(spec, reasons, op_key)
        if rad.require_observed_wavelength:
            reasons.append(f"算子 {op_key} 不适用 require_observed_wavelength=True")
        if trans.line_of_sight_m is not None:
            reasons.append(f"算子 {op_key} 不消费 transfer_model.line_of_sight_m")
        if op_key not in (
            "n2_sps_hund_b",
            "n2_sps_triplet_reference",
            "ar_n2_independent_superposition",
        ):
            if rad.n2_band_ids is not None:
                reasons.append(f"算子 {op_key} 不适用 n2_band_ids")
            if rad.max_rotational_quantum is not None:
                reasons.append(f"算子 {op_key} 不适用 max_rotational_quantum")

    if numerical_options is not None:
        if numerical_options.source_grid_points is not None and op_key not in (
            "m2_cr_steady_maxwellian",
            "m2_cr_steady_eedf",
            "transient_ar_i_stiff_cr",
            "species_general_independent",
        ):
            reasons.append(
                f"算子 {op_key} 使用自适应采样步长构造源谱网格，不消费 "
                "numerical_options.source_grid_points"
            )
        if op_key != "transient_ar_i_stiff_cr" and (
            numerical_options.transient_rtol != DEFAULT_NUMERICAL_OPTIONS.transient_rtol
            or numerical_options.transient_atol_rel != DEFAULT_NUMERICAL_OPTIONS.transient_atol_rel
        ):
            reasons.append(
                f"稳态算子 {op_key} 不使用瞬态 ODE 容差 "
                "numerical_options.transient_rtol / transient_atol_rel"
            )

    return tuple(reasons)


__all__ = [
    "ALL_OPERATOR_KEYS",
    "OPERATOR_CONSUMPTION_BY_KEY",
    "OPERATOR_PARAMETER_CONSUMPTION_MATRIX",
    "OperatorConsumptionProfile",
    "OperatorKey",
    "OperatorParameterConsumptionEntry",
    "ParameterConsumptionStatus",
    "resolve_operator_key",
    "validate_operator_parameter_consumption",
]
