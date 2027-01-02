"""Research-only DCMS global balances, physics-driven losses, and (Te, ne) joint solver."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from math import copysign, exp, fsum, isfinite, log
from pathlib import Path
from typing import Annotated, Any, Final, Literal

import numpy as np
from pydantic import Field, FiniteFloat, model_validator
from scipy.constants import c as speed_of_light
from scipy.constants import e as elementary_charge
from scipy.constants import h as planck_h
from scipy.optimize import brentq

from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance
from arspectwin.kinetics.continuous_temperature import (
    CONTINUOUS_TEMPERATURE_POLICIES,
    TemperatureEvaluationPolicy,
)
from arspectwin.kinetics.dcms_boundary import (
    DCMSBoundarySpec,
    OpenBoundaryTeBundle,
    prepare_open_boundary_te_bundle,
    solve_atomic_kinetic_dataset_open_boundary,
)
from arspectwin.kinetics.dcms_ledger import DCMSLedger, dcms_ledger
from arspectwin.kinetics.dcms_physics_models import (
    DEFAULT_PUECH_MANIFEST,
    DEFAULT_PUECH_RAW,
    ElasticCrossSectionTable,
    compute_floating_sheath_wall_energy,
    compute_kramers_free_free_coefficient,
    compute_maxwellian_elastic_loss_coefficient,
    compute_thermal_recombination_capture_eV,
    load_local_puech_elastic_cross_section,
)
from arspectwin.schemas import StrictModel
from arspectwin.simulate.cr_research import (
    CRForwardOptions,
    CRResearchRequest,
    CRResearchResult,
    LoadedCRResearchModel,
    PrecomputedCRState,
    _build_escape_evaluator,
    _group_transitions_with_vacuum_centers,
    _resolve_total_ar_density,
    load_cr_research_model,
    run_cr_research_spectrum,
)
from arspectwin.spectra.broadening import AR_I_IONIZATION_EV, AR_II_IONIZATION_EV

MODEL_ID: Final = "crv13_mcelroy45_r494_integrated_research_candidate"
SCHEMA_VERSION_V1: Final = "dcms-global/1"
SCHEMA_VERSION_V2: Final = "dcms-global/2"
TEMPERATURE_NODES = tuple(1 + 0.25 * index for index in range(15))
TEMPERATURE_DOMAIN_MIN_EV: Final = 1.0
TEMPERATURE_DOMAIN_MAX_EV: Final = 4.5
CHARGE_SIGN_FLOOR = 1e-8
_ELECTRON_POWER_CLOSED_GROUPS: Final[frozenset[str]] = frozenset({
    "excitation",
    "deexcitation",
    "collisional_mixing",
    "ionization",
    "three_body",
    "radiative",
    "dielectronic",
    "bound_bound",
    "dcms_wall_ion_recycling",
    "dcms_wall_metastable_quenching",
})
Positive = Annotated[FiniteFloat, Field(gt=0, strict=True)]
Nonnegative = Annotated[FiniteFloat, Field(ge=0, strict=True)]
Reference = Annotated[str, Field(min_length=1, max_length=1000, pattern=r"\S")]


class _BranchDiscontinuityError(RuntimeError):
    """Raised when a tracked quasineutral branch vanishes during outer Te root finding."""


class DCMSElectronPower(StrictModel):
    """Explicit local electron losses and inputs. Zero is a declared modeling choice."""

    volume_m3: Positive
    absorbed_power_W: Nonnegative
    power_tolerance_W: Positive
    elastic_loss_coefficient_W_m3: Nonnegative
    free_free_loss_coefficient_W_m3: Nonnegative
    electron_wall_energy_eV: Nonnegative
    secondary_yield_per_lost_charge: Nonnegative
    secondary_energy_eV: Nonnegative
    rr_captured_energy_eV: Nonnegative
    dr_captured_energy_eV: Nonnegative
    reference: Reference


class DCMSPhysicsPowerSpec(StrictModel):
    """Physics-driven electron energy-loss closures for dcms-global/2."""

    volume_m3: Positive
    absorbed_power_W: Nonnegative
    power_tolerance_W: Positive
    elastic_model: Literal[
        "explicit", "lxcat_puech_local_v1", "tabulated_cross_section"
    ] = "lxcat_puech_local_v1"
    explicit_elastic_loss_coefficient_W_m3: Nonnegative | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    elastic_energy_eV: tuple[Nonnegative, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    elastic_sigma_m2: tuple[Nonnegative, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    puech_manifest_path: str | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    puech_raw_path: str | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    free_free_model: Literal["explicit", "kramers_gaunt_v1"] = "kramers_gaunt_v1"
    explicit_free_free_loss_coefficient_W_m3: Nonnegative | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    gaunt_ff: Positive = 1.0
    wall_energy_model: Literal[
        "explicit", "floating_sheath_maxwellian_v1", "linear_te_plus_sheath_v1"
    ] = "floating_sheath_maxwellian_v1"
    explicit_electron_wall_energy_eV: Nonnegative | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    wall_kinetic_energy_factor: Nonnegative = 2.0
    explicit_sheath_potential_eV: Nonnegative | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    recombination_capture_model: Literal["explicit", "thermal_mean_v1"] = "thermal_mean_v1"
    explicit_rr_captured_energy_eV: Nonnegative | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    explicit_dr_captured_energy_eV: Nonnegative | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    secondary_yield_per_lost_charge: Nonnegative = 0.0
    secondary_energy_eV: Nonnegative = 0.0
    secondary_power_source: Literal[
        "external_cathode_sheath", "included_in_absorbed_power"
    ] = "external_cathode_sheath"
    reference: Reference

    @model_validator(mode="after")
    def validate_physics_power(self) -> DCMSPhysicsPowerSpec:
        if self.elastic_model == "explicit":
            if self.explicit_elastic_loss_coefficient_W_m3 is None:
                raise ValueError(
                    "elastic_model='explicit' requires explicit_elastic_loss_coefficient_W_m3"
                )
        elif self.elastic_model == "tabulated_cross_section" and (
            self.elastic_energy_eV is None
            or self.elastic_sigma_m2 is None
            or len(self.elastic_energy_eV) != len(self.elastic_sigma_m2)
            or len(self.elastic_energy_eV) < 2
        ):
            raise ValueError(
                "elastic_model='tabulated_cross_section' requires matching "
                "elastic_energy_eV and elastic_sigma_m2 arrays (>=2 points)"
            )
        if (
            self.free_free_model == "explicit"
            and self.explicit_free_free_loss_coefficient_W_m3 is None
        ):
            raise ValueError(
                "free_free_model='explicit' requires explicit_free_free_loss_coefficient_W_m3"
            )
        if self.wall_energy_model == "explicit" and self.explicit_electron_wall_energy_eV is None:
            raise ValueError(
                "wall_energy_model='explicit' requires explicit_electron_wall_energy_eV"
            )
        if (
            self.wall_energy_model == "linear_te_plus_sheath_v1"
            and self.explicit_sheath_potential_eV is None
        ):
            raise ValueError(
                "wall_energy_model='linear_te_plus_sheath_v1' requires "
                "explicit_sheath_potential_eV"
            )
        if self.recombination_capture_model == "explicit" and (
            self.explicit_rr_captured_energy_eV is None
            or self.explicit_dr_captured_energy_eV is None
        ):
            raise ValueError(
                "recombination_capture_model='explicit' requires both "
                "explicit_rr_captured_energy_eV and explicit_dr_captured_energy_eV"
            )
        return self


class DCMSJointSolveSpec(StrictModel):
    """Search configuration for coupled (Te, ne) quasineutrality + power balance."""

    te_bracket_eV: tuple[Positive, Positive]
    density_bracket_m3: tuple[Positive, Positive]
    te_scan_points: Annotated[int, Field(ge=3, le=101, strict=True)] = 15
    density_scan_points: Annotated[int, Field(ge=5, le=101, strict=True)] = 25
    charge_rtol: Positive = 1e-4
    power_rtol: Positive = 1e-4
    max_solutions: Annotated[int, Field(ge=1, le=16, strict=True)] = 4

    @model_validator(mode="after")
    def validate_brackets(self) -> DCMSJointSolveSpec:
        if self.te_bracket_eV[0] >= self.te_bracket_eV[1]:
            raise ValueError("te_bracket_eV endpoints must increase strictly")
        if self.density_bracket_m3[0] >= self.density_bracket_m3[1]:
            raise ValueError("density_bracket_m3 endpoints must increase strictly")
        return self


class DCMSGlobalNode(StrictModel):
    te_eV: Positive
    ne_m3: Positive | None = None
    density_bracket_m3: tuple[Positive, Positive] | None = None

    @model_validator(mode="after")
    def valid_node(self) -> DCMSGlobalNode:
        if (self.ne_m3 is None) == (self.density_bracket_m3 is None):
            raise ValueError("supply either a fixed ne_m3 or a positive density bracket")
        if (
            self.density_bracket_m3 is not None
            and self.density_bracket_m3[0] >= self.density_bracket_m3[1]
        ):
            raise ValueError("density bracket endpoints must increase")
        return self


class DCMSGlobalRequest(StrictModel):
    """Versioned volume-averaged pure-argon bridge for CLI, API and external consumers."""

    schema_version: Literal["dcms-global/1", "dcms-global/2"]
    model_id: str = MODEL_ID
    pressure_Pa: Positive
    gas_temperature_K: Positive
    pressure_eos: Literal["heavy_ideal_gas", "two_temperature_ideal_gas"]
    boundary: DCMSBoundarySpec
    transport_reference: Reference
    electron_power: DCMSElectronPower | None = None
    physics_power: DCMSPhysicsPowerSpec | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    temperature_policy: TemperatureEvaluationPolicy | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    joint_solve: DCMSJointSolveSpec | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    nodes: Annotated[tuple[DCMSGlobalNode, ...], Field(max_length=15)] = ()
    min_nm: Annotated[FiniteFloat, Field(ge=200, le=1100)] = 200
    max_nm: Annotated[FiniteFloat, Field(ge=200, le=1100)] = 1100
    los_m: Positive
    spectrum: Literal["none", "optically_thin", "uniform_slab_isolated_v1"] = "none"

    @model_validator(mode="after")
    def valid_conditions(self) -> DCMSGlobalRequest:
        if self.max_nm <= self.min_nm:
            raise ValueError("max_nm must exceed min_nm")
        if self.boundary.ion_loss_mode == "none":
            raise ValueError("a DCMS global balance requires explicit ion wall transport")
        if self.electron_power is not None and self.physics_power is not None:
            raise ValueError("supply at most one of electron_power or physics_power")
        if (
            self.pressure_eos == "two_temperature_ideal_gas"
            and self.boundary.hot_electron_fraction > 0
        ):
            raise ValueError(
                "two_temperature_ideal_gas requires a single electron component in DCMS global"
            )
        hot = self.boundary.hot_electron_temperature_eV
        if self.schema_version == SCHEMA_VERSION_V1:
            if self.model_id != MODEL_ID:
                raise ValueError(f"dcms-global/1 is bound to {MODEL_ID}")
            if self.joint_solve is not None:
                raise ValueError("joint_solve requires schema_version='dcms-global/2'")
            if self.physics_power is not None:
                raise ValueError("physics_power requires schema_version='dcms-global/2'")
            if self.temperature_policy not in (None, "frozen_default"):
                raise ValueError(
                    "continuous temperature_policy requires schema_version='dcms-global/2'"
                )
            if not self.nodes:
                raise ValueError("dcms-global/1 requires at least one node")
            for node in self.nodes:
                if node.te_eV not in TEMPERATURE_NODES:
                    raise ValueError(
                        "DCMS global Te must be a frozen R4.9.4 node (1–4.5 eV, step 0.25 eV)"
                    )
            if hot is not None and hot not in TEMPERATURE_NODES:
                raise ValueError("hot electron temperature must be a frozen R4.9.4 node")
        else:
            effective_policy = self.temperature_policy or "continuous_upsilon_logte_v1"
            if not self.nodes and self.joint_solve is None:
                raise ValueError("dcms-global/2 requires nodes or joint_solve")
            if self.joint_solve is not None:
                if self.electron_power is None and self.physics_power is None:
                    raise ValueError("joint_solve requires electron_power or physics_power")
                if effective_policy not in CONTINUOUS_TEMPERATURE_POLICIES:
                    raise ValueError("joint_solve requires a continuous temperature_policy")
                te_lo, te_hi = self.joint_solve.te_bracket_eV
                if te_lo < TEMPERATURE_DOMAIN_MIN_EV or te_hi > TEMPERATURE_DOMAIN_MAX_EV:
                    raise ValueError(
                        f"joint_solve te_bracket_eV must lie inside "
                        f"[{TEMPERATURE_DOMAIN_MIN_EV}, {TEMPERATURE_DOMAIN_MAX_EV}] eV"
                    )
                if hot is not None and hot <= te_hi:
                    raise ValueError(
                        "hot_electron_temperature_eV must exceed joint_solve "
                        "te_bracket_eV upper bound"
                    )
            for node in self.nodes:
                if effective_policy == "frozen_default":
                    if node.te_eV not in TEMPERATURE_NODES:
                        raise ValueError(
                            "frozen_default requires R4.9.4 node Te (1–4.5 eV, step 0.25 eV)"
                        )
                elif not (TEMPERATURE_DOMAIN_MIN_EV <= node.te_eV <= TEMPERATURE_DOMAIN_MAX_EV):
                    raise ValueError(
                        f"node te_eV must lie inside "
                        f"[{TEMPERATURE_DOMAIN_MIN_EV}, {TEMPERATURE_DOMAIN_MAX_EV}] eV"
                    )
                if hot is not None and hot <= node.te_eV:
                    raise ValueError("hot_electron_temperature_eV must exceed bulk te_eV")
            if hot is not None:
                if effective_policy == "frozen_default" and hot not in TEMPERATURE_NODES:
                    raise ValueError("hot electron temperature must be a frozen R4.9.4 node")
                if effective_policy != "frozen_default" and not (
                    TEMPERATURE_DOMAIN_MIN_EV <= hot <= TEMPERATURE_DOMAIN_MAX_EV
                ):
                    raise ValueError(
                        f"hot_electron_temperature_eV must lie inside "
                        f"[{TEMPERATURE_DOMAIN_MIN_EV}, {TEMPERATURE_DOMAIN_MAX_EV}] eV"
                    )
        return self


class DCMSNodeResult(StrictModel):
    te_eV: FiniteFloat
    status: Literal[
        "fixed_density", "no_charge_bracket", "charge_closed", "power_mismatch", "closed", "failed"
    ]
    reason: str | None = None
    ne_m3: FiniteFloat | None = None
    total_argon_m3: FiniteFloat | None = None
    species_density_m3: dict[str, FiniteFloat] | None = None
    bracket_charge_relative_residuals: tuple[FiniteFloat, FiniteFloat] | None = None
    charge_density_residual_m3: FiniteFloat | None = None
    charge_relative_residual: FiniteFloat | None = None
    species_residual_m3_s: dict[str, FiniteFloat] | None = None
    nucleus_residual_m3_s: FiniteFloat | None = None
    electron_particle_residual_m3_s: FiniteFloat | None = None
    electron_particle_relative_residual: FiniteFloat | None = None
    ion_charge_flux_m3_s: dict[str, FiniteFloat] | None = None
    atomic_energy_W_m3: dict[str, FiniteFloat] | None = None
    atomic_energy_residual_W_m3: FiniteFloat | None = None
    atomic_energy_relative_residual: FiniteFloat | None = None
    escaping_bound_bound_photon_power_W_m3: FiniteFloat | None = None
    electron_energy_W_m3: dict[str, FiniteFloat] | None = None
    required_absorbed_power_W: FiniteFloat | None = None
    power_residual_W: FiniteFloat | None = None
    power_relative_residual: FiniteFloat | None = None
    spectrum: CRResearchResult | None = None
    physics_model_summary: dict[str, Any] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    ledger_process_groups_complete: bool | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    unaccounted_process_groups: tuple[str, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class DCMSJointBranchPoint(StrictModel):
    te_eV: FiniteFloat
    ne_m3: FiniteFloat
    branch_type: Literal["rising", "falling"]
    charge_relative_residual: FiniteFloat
    required_absorbed_power_W: FiniteFloat
    power_residual_W: FiniteFloat
    density_upper_clipped_m3: FiniteFloat | None = None


class DCMSFoldTransition(StrictModel):
    te_low_eV: FiniteFloat
    te_high_eV: FiniteFloat
    count_low: int
    count_high: int
    branches_low: list[Literal["rising", "falling"]]
    branches_high: list[Literal["rising", "falling"]]


class DCMSJointSolution(StrictModel):
    branch_type: Literal["rising", "falling"]
    te_eV: FiniteFloat
    ne_m3: FiniteFloat
    total_argon_m3: FiniteFloat
    species_density_m3: dict[str, FiniteFloat]
    charge_relative_residual: FiniteFloat
    electron_particle_relative_residual: FiniteFloat
    atomic_energy_relative_residual: FiniteFloat
    required_absorbed_power_W: FiniteFloat
    power_residual_W: FiniteFloat
    power_relative_residual: FiniteFloat
    escaping_bound_bound_photon_power_W_m3: FiniteFloat
    electron_energy_W_m3: dict[str, FiniteFloat]
    atomic_energy_W_m3: dict[str, FiniteFloat]
    ion_charge_flux_m3_s: dict[str, FiniteFloat]
    boundary_diagnostics: dict[str, Any]
    physics_model_summary: dict[str, Any] | None = None
    ledger_process_groups_complete: bool = True
    spectrum: CRResearchResult | None = None


class DCMSJointSolveResult(StrictModel):
    status: Literal["closed", "multiple_solutions", "no_solution", "branch_discontinuity", "failed"]
    temperature_policy: TemperatureEvaluationPolicy
    multiplicity_detected: bool
    truncated: bool = False
    zero_density_spurious_rejected: int = 0
    branch_discontinuities: list[str] = Field(default_factory=list)
    solutions: list[DCMSJointSolution] = Field(default_factory=list)
    te_branch_trace: list[DCMSJointBranchPoint] = Field(default_factory=list)
    fold_transitions: list[DCMSFoldTransition] = Field(default_factory=list)
    reason: str | None = None


class DCMSGlobalResult(StrictModel):
    schema_version: Literal["dcms-global/1", "dcms-global/2"] = SCHEMA_VERSION_V1
    input: DCMSGlobalRequest
    dataset_sha256: str
    condition_identity: str
    simulation_assumption_only: Literal[True] = True
    points: list[DCMSNodeResult]
    temperature_policy: TemperatureEvaluationPolicy | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    joint_solve: DCMSJointSolveResult | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


@dataclass(frozen=True)
class _ResolvedPowerCoefficients:
    volume_m3: float
    absorbed_power_W: float
    power_tolerance_W: float
    elastic_loss_W_m3: float
    free_free_loss_W_m3: float
    wall_energy_eV: float
    secondary_yield: float
    secondary_energy_eV: float
    rr_capture_eV: float
    dr_capture_eV: float
    secondary_power_source: Literal["external_cathode_sheath", "included_in_absorbed_power"]
    wall_flux_model: Literal["cathode_ion_yield", "floating_wall_self_consistent"]
    momentum_rate_m3_s: float | None
    summary: dict[str, Any] | None


def _effective_temperature_policy(request: DCMSGlobalRequest) -> TemperatureEvaluationPolicy:
    if request.schema_version == SCHEMA_VERSION_V1:
        return "frozen_default"
    return request.temperature_policy or "continuous_upsilon_logte_v1"


def _load_elastic_table(
    spec: DCMSPhysicsPowerSpec | None,
    cache: dict[str, ElasticCrossSectionTable],
) -> ElasticCrossSectionTable | None:
    if spec is None:
        return None
    if spec.elastic_model == "lxcat_puech_local_v1":
        manifest = (
            Path(spec.puech_manifest_path) if spec.puech_manifest_path else DEFAULT_PUECH_MANIFEST
        )
        raw = Path(spec.puech_raw_path) if spec.puech_raw_path else DEFAULT_PUECH_RAW
        key = f"puech:{manifest}:{raw}"
        if key not in cache:
            cache[key] = load_local_puech_elastic_cross_section(manifest, raw)
        return cache[key]
    if spec.elastic_model == "tabulated_cross_section":
        assert spec.elastic_energy_eV is not None and spec.elastic_sigma_m2 is not None
        return ElasticCrossSectionTable(
            energy_eV=spec.elastic_energy_eV,
            sigma_m2=spec.elastic_sigma_m2,
            source_sha256="inline-tabulated",
            reference=spec.reference,
        )
    return None


def _resolve_power_coefficients(
    request: DCMSGlobalRequest,
    te_eV: float,
    elastic_cache: dict[str, ElasticCrossSectionTable],
) -> _ResolvedPowerCoefficients | None:
    if request.electron_power is not None:
        p = request.electron_power
        return _ResolvedPowerCoefficients(
            volume_m3=p.volume_m3,
            absorbed_power_W=p.absorbed_power_W,
            power_tolerance_W=p.power_tolerance_W,
            elastic_loss_W_m3=p.elastic_loss_coefficient_W_m3,
            free_free_loss_W_m3=p.free_free_loss_coefficient_W_m3,
            wall_energy_eV=p.electron_wall_energy_eV,
            secondary_yield=p.secondary_yield_per_lost_charge,
            secondary_energy_eV=p.secondary_energy_eV,
            rr_capture_eV=p.rr_captured_energy_eV,
            dr_capture_eV=p.dr_captured_energy_eV,
            secondary_power_source="external_cathode_sheath",
            wall_flux_model="cathode_ion_yield",
            momentum_rate_m3_s=None,
            summary=None,
        )
    pp = request.physics_power
    if pp is None:
        return None
    f_hot = float(request.boundary.hot_electron_fraction)
    t_hot = request.boundary.hot_electron_temperature_eV
    summary: dict[str, Any] = {
        "elastic_model": pp.elastic_model,
        "free_free_model": pp.free_free_model,
        "wall_energy_model": pp.wall_energy_model,
        "recombination_capture_model": pp.recombination_capture_model,
        "secondary_power_source": pp.secondary_power_source,
        "reference": pp.reference,
    }
    momentum_rate: float | None = None
    if pp.elastic_model == "explicit":
        assert pp.explicit_elastic_loss_coefficient_W_m3 is not None
        elastic_c = float(pp.explicit_elastic_loss_coefficient_W_m3)
    else:
        table = _load_elastic_table(pp, elastic_cache)
        assert table is not None
        el = compute_maxwellian_elastic_loss_coefficient(
            table.energy_eV,
            table.sigma_m2,
            te_eV,
            request.gas_temperature_K,
            hot_electron_fraction=f_hot,
            hot_electron_temperature_eV=t_hot,
        )
        elastic_c = el.loss_coefficient_W_m3
        momentum_rate = el.momentum_rate_m3_s
        summary["elastic_diagnostics"] = {
            "source_sha256": table.source_sha256,
            "momentum_rate_m3_s": el.momentum_rate_m3_s,
            "loss_coefficient_W_m3": el.loss_coefficient_W_m3,
            "lieberman_approx_loss_W_m3": el.lieberman_approx_loss_W_m3,
            "tail_fraction_above_emax": el.tail_fraction_above_emax,
            "grid_refinement_rel_diff": el.grid_refinement_rel_diff,
        }
    if pp.free_free_model == "explicit":
        assert pp.explicit_free_free_loss_coefficient_W_m3 is not None
        ff_c = float(pp.explicit_free_free_loss_coefficient_W_m3)
    else:
        ff_c = compute_kramers_free_free_coefficient(
            te_eV,
            gaunt_ff=pp.gaunt_ff,
            hot_electron_fraction=f_hot,
            hot_electron_temperature_eV=t_hot,
        )
        summary["free_free_coefficient_W_m3"] = ff_c
    wall_flux_model: Literal["cathode_ion_yield", "floating_wall_self_consistent"] = (
        "cathode_ion_yield"
    )
    effective_secondary_yield = float(pp.secondary_yield_per_lost_charge)
    if pp.wall_energy_model == "explicit":
        assert pp.explicit_electron_wall_energy_eV is not None
        wall_e = float(pp.explicit_electron_wall_energy_eV)
    elif pp.wall_energy_model == "linear_te_plus_sheath_v1":
        assert pp.explicit_sheath_potential_eV is not None
        te_eff = (1.0 - f_hot) * te_eV + (f_hot * t_hot if t_hot is not None else 0.0)
        wall_e = pp.wall_kinetic_energy_factor * te_eff + float(pp.explicit_sheath_potential_eV)
        summary["wall_energy_eV"] = wall_e
    else:
        sh = compute_floating_sheath_wall_energy(
            te_eV,
            secondary_yield=pp.secondary_yield_per_lost_charge,
            hot_electron_fraction=f_hot,
            hot_electron_temperature_eV=t_hot,
            kinetic_factor=pp.wall_kinetic_energy_factor,
        )
        wall_e = sh.total_wall_energy_eV
        wall_flux_model = "floating_wall_self_consistent"
        effective_secondary_yield = float(sh.secondary_yield_effective)
        summary["sheath_diagnostics"] = {
            "sheath_potential_eV": sh.sheath_potential_eV,
            "mean_kinetic_energy_eV": sh.mean_kinetic_energy_eV,
            "total_wall_energy_eV": sh.total_wall_energy_eV,
            "secondary_yield_effective": sh.secondary_yield_effective,
            "space_charge_limited": sh.space_charge_limited,
            "net_current_relative_residual": sh.net_current_relative_residual,
        }
    if pp.recombination_capture_model == "explicit":
        assert (
            pp.explicit_rr_captured_energy_eV is not None
            and pp.explicit_dr_captured_energy_eV is not None
        )
        rr_cap = float(pp.explicit_rr_captured_energy_eV)
        dr_cap = float(pp.explicit_dr_captured_energy_eV)
    else:
        cap = compute_thermal_recombination_capture_eV(
            te_eV, hot_electron_fraction=f_hot, hot_electron_temperature_eV=t_hot
        )
        rr_cap = cap
        dr_cap = cap
        summary["thermal_capture_eV"] = cap
    return _ResolvedPowerCoefficients(
        volume_m3=pp.volume_m3,
        absorbed_power_W=pp.absorbed_power_W,
        power_tolerance_W=pp.power_tolerance_W,
        elastic_loss_W_m3=elastic_c,
        free_free_loss_W_m3=ff_c,
        wall_energy_eV=wall_e,
        secondary_yield=effective_secondary_yield,
        secondary_energy_eV=pp.secondary_energy_eV,
        rr_capture_eV=rr_cap,
        dr_capture_eV=dr_cap,
        secondary_power_source=pp.secondary_power_source,
        wall_flux_model=wall_flux_model,
        momentum_rate_m3_s=momentum_rate,
        summary=summary,
    )


def _condition_request(
    request: DCMSGlobalRequest,
    te_eV: float,
    ne_m3: float,
    temp_policy: TemperatureEvaluationPolicy,
) -> CRResearchRequest:
    forward = CRForwardOptions(
        observe=False, transfer=None if request.spectrum == "none" else request.spectrum
    )
    return CRResearchRequest(
        model_id=request.model_id,
        te_eV=te_eV,
        ne_m3=ne_m3,
        pressure_Pa=request.pressure_Pa,
        gas_temperature_K=request.gas_temperature_K,
        pressure_eos=request.pressure_eos,
        los_m=request.los_m,
        min_nm=request.min_nm,
        max_nm=request.max_nm,
        boundary=request.boundary,
        include_lines=False,
        forward=forward,
        temperature_policy=None if request.schema_version == SCHEMA_VERSION_V1 else temp_policy,
    )


def _effective_density_upper_bound(
    request: DCMSGlobalRequest, te_eV: float, lo_ne: float, hi_ne: float
) -> tuple[float, float | None]:
    if request.pressure_eos == "two_temperature_ideal_gas":
        max_physical_ne = 0.99 * request.pressure_Pa / (float(elementary_charge) * te_eV)
        if hi_ne > max_physical_ne:
            return max_physical_ne, max_physical_ne
    return hi_ne, None


def _build_power_and_ledger(
    request: DCMSGlobalRequest,
    loaded: LoadedCRResearchModel,
    state: dict[str, Any],
    *,
    ne_m3: float,
    total_ar_m3: float,
    resolved_power: _ResolvedPowerCoefficients | None,
) -> tuple[
    DCMSLedger,
    dict[str, float],
    float,
    float,
    float,
    float,
    dict[str, float] | None,
    float | None,
    float | None,
    float | None,
]:
    data = loaded.dataset
    offsets = {0: 0.0, 1: AR_I_IONIZATION_EV, 2: AR_I_IONIZATION_EV + AR_II_IONIZATION_EV}
    ledger = dcms_ledger(
        data,
        populations_m3=state["population_m3"],
        ne_m3=ne_m3,
        energy_offsets_eV=offsets,
        evaluations=state["rate_evaluations"],
        escape_factors=state["radiative_escape_factors"],
        wall_processes=state["wall_processes"],
    )
    if not ledger.ledger_process_groups_complete:
        raise ValueError(
            "DCMS ledger encountered unaccounted process groups: "
            + ", ".join(ledger.unaccounted_process_groups)
        )
    species_density = {
        name: float(fraction) * total_ar_m3 for name, fraction in state["fractions"].items()
    }
    energy = ledger.atomic_energy_W_m3
    beta = state["radiative_escape_factors"]
    pop = state["population_m3"]
    escaped_photon_power = fsum(
        pop[line.upper_level_id]
        * line.einstein_a_s
        * beta.get(line.transition_id, 1.0)
        * planck_h
        * speed_of_light
        / float(center)
        for lines, centers in _group_transitions_with_vacuum_centers(data)
        for line, center in zip(lines, centers, strict=True)
    )
    wall_charge = -ledger.charge_flux_m3_s.get("dcms_wall_ion_recycling", 0.0)
    gas_charge = fsum(
        value for key, value in ledger.charge_flux_m3_s.items() if key != "dcms_wall_ion_recycling"
    )
    particle_residual = fsum(ledger.charge_flux_m3_s.values())
    particle_relative = abs(particle_residual) / (
        fsum(map(abs, ledger.charge_flux_m3_s.values())) or 1.0
    )
    electron_terms: dict[str, float] | None = None
    required: float | None = None
    residual: float | None = None
    relative_power: float | None = None
    if resolved_power is not None:
        unsupported_groups = tuple(
            sorted(set(ledger.process_groups_present) - _ELECTRON_POWER_CLOSED_GROUPS)
        )
        if unsupported_groups:
            raise ValueError(
                "DCMS electron power closure does not account for process groups: "
                + ", ".join(unsupported_groups)
            )
        if resolved_power.wall_flux_model == "floating_wall_self_consistent":
            wall_electrons = wall_charge / (1.0 - resolved_power.secondary_yield)
            secondary = resolved_power.secondary_yield * wall_electrons
        else:
            secondary = resolved_power.secondary_yield * wall_charge
            wall_electrons = wall_charge + secondary  # Closed whole-volume net wall current.
        particle_residual = fsum((gas_charge, secondary, -wall_electrons))
        particle_relative = abs(particle_residual) / (
            abs(gas_charge) + secondary + wall_electrons or 1.0
        )
        secondary_heating = (
            -secondary * resolved_power.secondary_energy_eV * float(elementary_charge)
            if (
                resolved_power.secondary_power_source == "external_cathode_sheath"
                and secondary > 0.0
                and resolved_power.secondary_energy_eV > 0.0
            )
            else 0.0
        )
        terms: dict[str, float] = {
            "excitation_net": fsum(
                (energy.get("excitation", 0.0), energy.get("deexcitation", 0.0))
            ),
            "ionization": energy.get("ionization", 0.0),
            "three_body_heating": energy.get("three_body", 0.0),
            "rr_electron_capture": ledger.recombination_flux_m3_s.get("radiative", 0.0)
            * resolved_power.rr_capture_eV
            * float(elementary_charge),
            "dr_electron_capture": ledger.recombination_flux_m3_s.get("dielectronic", 0.0)
            * resolved_power.dr_capture_eV
            * float(elementary_charge),
            "elastic": ne_m3 * species_density.get("ArI", 0.0) * resolved_power.elastic_loss_W_m3,
            "free_free": ne_m3
            * (species_density.get("ArII", 0.0) + 4.0 * species_density.get("ArIII", 0.0))
            * resolved_power.free_free_loss_W_m3,
            "electron_wall": wall_electrons
            * resolved_power.wall_energy_eV
            * float(elementary_charge),
            "secondary_heating": secondary_heating,
        }
        if (
            request.schema_version == SCHEMA_VERSION_V2
            or "collisional_mixing" in energy
        ):
            terms["collisional_mixing"] = energy.get("collisional_mixing", 0.0)
        electron_terms = terms
        required = fsum(electron_terms.values()) * resolved_power.volume_m3
        residual = resolved_power.absorbed_power_W - required
        relative_power = abs(residual) / (abs(required) + resolved_power.absorbed_power_W or 1.0)
    return (
        ledger,
        species_density,
        escaped_photon_power,
        particle_residual,
        particle_relative,
        wall_charge,
        electron_terms,
        required,
        residual,
        relative_power,
    )


def _solve_state_at(
    request: DCMSGlobalRequest,
    loaded: LoadedCRResearchModel,
    *,
    te_eV: float,
    ne_m3: float,
    temp_policy: TemperatureEvaluationPolicy,
    te_bundle: OpenBoundaryTeBundle | None,
    electron_neutral_momentum_rate_m3_s: float | None,
) -> tuple[dict[str, Any], float]:
    data = loaded.dataset
    cr_input = _condition_request(request, te_eV, ne_m3, temp_policy)
    total, _ = _resolve_total_ar_density(cr_input, data, temp_policy)
    escape = None
    if request.boundary.escape_factor_mode in (
        "voigt_slab_self_consistent_v1",
        "mewe_self_consistent_v1",
    ):
        escape = _build_escape_evaluator(data, cr_input, ne_m3=ne_m3)
    state = solve_atomic_kinetic_dataset_open_boundary(
        data,
        te_eV=te_eV,
        ne_m3=ne_m3,
        total_ar_m3=total,
        boundary=request.boundary,
        temperature_policy=temp_policy,
        escape_evaluator=escape,
        neutral_density_m3=(
            total if request.boundary.ion_loss_mode == "cylinder_bohm_magnetized_v1" else None
        ),
        electron_neutral_momentum_rate_m3_s=electron_neutral_momentum_rate_m3_s,
        te_bundle=te_bundle,
    )
    require_solution_acceptance(state["solution_acceptance"], mode="fixed_ne")
    return state, total


def _prepare_bundle_if_constant_total(
    request: DCMSGlobalRequest,
    loaded: LoadedCRResearchModel,
    *,
    te_eV: float,
    temp_policy: TemperatureEvaluationPolicy,
    electron_neutral_momentum_rate_m3_s: float | None,
) -> OpenBoundaryTeBundle | None:
    if request.pressure_eos != "heavy_ideal_gas":
        # Under two-temperature EOS, total_ar_m3 depends on ne; skip caching neutral density.
        if request.boundary.ion_loss_mode == "cylinder_bohm_magnetized_v1":
            return None
        neutral_density = None
    else:
        cr_probe = _condition_request(request, te_eV, 1.0, temp_policy)
        neutral_density, _ = _resolve_total_ar_density(cr_probe, loaded.dataset, temp_policy)
        if request.boundary.ion_loss_mode != "cylinder_bohm_magnetized_v1":
            neutral_density = None
    return prepare_open_boundary_te_bundle(
        loaded.dataset,
        te_eV=te_eV,
        boundary=request.boundary,
        temperature_policy=temp_policy,
        neutral_density_m3=neutral_density,
        electron_neutral_momentum_rate_m3_s=electron_neutral_momentum_rate_m3_s,
    )


def _node(
    request: DCMSGlobalRequest,
    node: DCMSGlobalNode,
    loaded: LoadedCRResearchModel,
    temp_policy: TemperatureEvaluationPolicy,
    elastic_cache: dict[str, ElasticCrossSectionTable],
) -> DCMSNodeResult:
    resolved_power = _resolve_power_coefficients(request, node.te_eV, elastic_cache)
    momentum_rate = resolved_power.momentum_rate_m3_s if resolved_power is not None else None
    te_bundle = _prepare_bundle_if_constant_total(
        request,
        loaded,
        te_eV=node.te_eV,
        temp_policy=temp_policy,
        electron_neutral_momentum_rate_m3_s=momentum_rate,
    )
    bracket_residuals = None
    ne = node.ne_m3
    if node.density_bracket_m3 is not None:
        lo_ne, hi_ne = node.density_bracket_m3
        lo, hi = log(lo_ne), log(hi_ne)

        def charge_residual_at_density(density: float) -> float:
            trial, _ = _solve_state_at(
                request,
                loaded,
                te_eV=node.te_eV,
                ne_m3=density,
                temp_policy=temp_policy,
                te_bundle=te_bundle,
                electron_neutral_momentum_rate_m3_s=momentum_rate,
            )
            return float(trial["boundary_diagnostics"]["charge_balance_ratio_ni_over_ne"]) - 1.0

        left, right = bracket_residuals = (
            charge_residual_at_density(lo_ne),
            charge_residual_at_density(hi_ne),
        )
        values = {lo: left, hi: right}

        def charge_at(log_ne: float) -> float:
            if log_ne not in values:
                values[log_ne] = charge_residual_at_density(exp(log_ne))
            return values[log_ne]

        if min(abs(left), abs(right)) <= CHARGE_SIGN_FLOOR:
            return DCMSNodeResult(
                te_eV=node.te_eV,
                status="no_charge_bracket",
                reason=f"endpoint charge sign unresolved (floor {CHARGE_SIGN_FLOOR:g})",
                bracket_charge_relative_residuals=bracket_residuals,
            )
        if copysign(1.0, left) == copysign(1.0, right):
            return DCMSNodeResult(
                te_eV=node.te_eV,
                status="no_charge_bracket",
                bracket_charge_relative_residuals=bracket_residuals,
            )
        ne = exp(brentq(charge_at, lo, hi, xtol=1e-8, maxiter=48))
    assert ne is not None
    state, total = _solve_state_at(
        request,
        loaded,
        te_eV=node.te_eV,
        ne_m3=ne,
        temp_policy=temp_policy,
        te_bundle=te_bundle,
        electron_neutral_momentum_rate_m3_s=momentum_rate,
    )
    (
        ledger,
        species_density,
        escaped_photon_power,
        particle_residual,
        particle_relative,
        _wall_charge,
        electron_terms,
        required,
        residual,
        relative_power,
    ) = _build_power_and_ledger(
        request,
        loaded,
        state,
        ne_m3=ne,
        total_ar_m3=total,
        resolved_power=resolved_power,
    )
    charge_residual = ledger.charge_density_m3 - ne
    relative_charge = abs(charge_residual) / ne
    if node.density_bracket_m3 is not None and relative_charge > 1e-6:
        raise ValueError(
            f"charge root did not pass the relative residual gate: {relative_charge:.3g}"
        )
    status: Literal["fixed_density", "charge_closed", "power_mismatch", "closed"] = (
        "fixed_density" if node.density_bracket_m3 is None else "charge_closed"
    )
    if (
        resolved_power is not None
        and node.density_bracket_m3 is not None
        and required is not None
        and residual is not None
    ):
        status = (
            "closed"
            if required >= 0 and abs(residual) <= resolved_power.power_tolerance_W
            else "power_mismatch"
        )
    spectrum = None
    if request.spectrum != "none":
        cr_input = _condition_request(request, node.te_eV, ne, temp_policy)
        spectrum = run_cr_research_spectrum(
            cr_input,
            loaded=loaded,
            precomputed_state=PrecomputedCRState(
                dataset_sha256=str(loaded.entry["dataset_sha256"]),
                mode=cr_input.mode,
                te_eV=node.te_eV,
                ne_m3=ne,
                total_ar_m3=total,
                temperature_policy=temp_policy,
                boundary_json=request.boundary.model_dump_json(),
                solved=state,
            ),
        )
    is_v2 = request.schema_version == SCHEMA_VERSION_V2
    return DCMSNodeResult(
        te_eV=node.te_eV,
        status=status,
        ne_m3=ne,
        total_argon_m3=total,
        species_density_m3=species_density,
        bracket_charge_relative_residuals=bracket_residuals,
        charge_density_residual_m3=charge_residual,
        charge_relative_residual=relative_charge,
        species_residual_m3_s=ledger.species_residual_m3_s,
        nucleus_residual_m3_s=ledger.nucleus_residual_m3_s,
        electron_particle_residual_m3_s=particle_residual,
        electron_particle_relative_residual=particle_relative,
        ion_charge_flux_m3_s=ledger.charge_flux_m3_s,
        atomic_energy_W_m3=ledger.atomic_energy_W_m3,
        atomic_energy_residual_W_m3=ledger.atomic_energy_residual_W_m3,
        atomic_energy_relative_residual=ledger.atomic_energy_relative_residual,
        escaping_bound_bound_photon_power_W_m3=escaped_photon_power,
        electron_energy_W_m3=electron_terms,
        required_absorbed_power_W=required,
        power_residual_W=residual,
        power_relative_residual=relative_power,
        spectrum=spectrum,
        physics_model_summary=(
            resolved_power.summary if is_v2 and resolved_power is not None else None
        ),
        ledger_process_groups_complete=ledger.ledger_process_groups_complete if is_v2 else None,
        unaccounted_process_groups=ledger.unaccounted_process_groups if is_v2 else None,
    )


@dataclass(frozen=True)
class _RootCandidate:
    te_eV: float
    ne_m3: float
    branch_type: Literal["rising", "falling"]
    charge_rel_res: float
    required_power_W: float
    power_residual_W: float
    density_upper_clipped_m3: float | None


def _solve_single_bracket_root(
    request: DCMSGlobalRequest,
    loaded: LoadedCRResearchModel,
    *,
    te_eV: float,
    temp_policy: TemperatureEvaluationPolicy,
    spec: DCMSJointSolveSpec,
    resolved_power: _ResolvedPowerCoefficients,
    te_bundle: OpenBoundaryTeBundle | None,
    la: float,
    lb: float,
    ga: float,
    gb: float,
    clipped: float | None,
    eval_cache: dict[float, tuple[float, dict[str, Any], float]],
) -> _RootCandidate | None:
    momentum_rate = resolved_power.momentum_rate_m3_s
    branch: Literal["rising", "falling"] = "rising" if gb > ga else "falling"
    best_sample = {"lne": la if abs(ga) <= abs(gb) else lb, "abs_g": min(abs(ga), abs(gb))}

    def _eval(lne: float) -> tuple[float, dict[str, Any], float]:
        cached = eval_cache.get(lne)
        if cached is not None:
            return cached
        state, total = _solve_state_at(
            request,
            loaded,
            te_eV=te_eV,
            ne_m3=exp(lne),
            temp_policy=temp_policy,
            te_bundle=te_bundle,
            electron_neutral_momentum_rate_m3_s=momentum_rate,
        )
        g_val = float(state["boundary_diagnostics"]["charge_balance_ratio_ni_over_ne"]) - 1.0
        entry = (g_val, state, total)
        eval_cache[lne] = entry
        return entry

    def _tracked_charge_res(
        lne: float, _best: dict[str, float] = best_sample
    ) -> float:
        val, _state, _total = _eval(lne)
        if isfinite(val) and abs(val) < _best["abs_g"]:
            _best["lne"] = lne
            _best["abs_g"] = abs(val)
        return val

    lne_root = float(brentq(_tracked_charge_res, la, lb, xtol=1e-8, maxiter=48))
    val_root, state_root, total_root = _eval(lne_root)
    if not isfinite(val_root) or best_sample["abs_g"] < abs(val_root):
        lne_root = best_sample["lne"]
        val_root, state_root, total_root = _eval(lne_root)
    ne_root = exp(lne_root)
    (
        ledger,
        _sd,
        _esc,
        _pr,
        _prel,
        _wq,
        _eterms,
        req_W,
        res_W,
        _pow_rel,
    ) = _build_power_and_ledger(
        request,
        loaded,
        state_root,
        ne_m3=ne_root,
        total_ar_m3=total_root,
        resolved_power=resolved_power,
    )
    rel_q = abs(ledger.charge_density_m3 - ne_root) / ne_root
    if rel_q > spec.charge_rtol or req_W is None or res_W is None:
        return None
    return _RootCandidate(
        te_eV=te_eV,
        ne_m3=ne_root,
        branch_type=branch,
        charge_rel_res=rel_q,
        required_power_W=req_W,
        power_residual_W=res_W,
        density_upper_clipped_m3=clipped,
    )


def _track_branch_root_at_te(
    request: DCMSGlobalRequest,
    loaded: LoadedCRResearchModel,
    *,
    te_eV: float,
    anchor_log_ne: float,
    branch_type: Literal["rising", "falling"],
    temp_policy: TemperatureEvaluationPolicy,
    spec: DCMSJointSolveSpec,
    elastic_cache: dict[str, ElasticCrossSectionTable],
    half_width_log_ne: float = 0.55,
) -> _RootCandidate | None:
    lo_ne, hi_ne_raw = spec.density_bracket_m3
    hi_ne, clipped = _effective_density_upper_bound(request, te_eV, lo_ne, hi_ne_raw)
    if hi_ne <= lo_ne:
        return None
    la = max(log(lo_ne), anchor_log_ne - half_width_log_ne)
    lb = min(log(hi_ne), anchor_log_ne + half_width_log_ne)
    if la >= lb:
        return None
    resolved_power = _resolve_power_coefficients(request, te_eV, elastic_cache)
    assert resolved_power is not None
    momentum_rate = resolved_power.momentum_rate_m3_s
    te_bundle = _prepare_bundle_if_constant_total(
        request,
        loaded,
        te_eV=te_eV,
        temp_policy=temp_policy,
        electron_neutral_momentum_rate_m3_s=momentum_rate,
    )
    eval_cache: dict[float, tuple[float, dict[str, Any], float]] = {}

    def _eval_endpoint(lne: float) -> float:
        state, total = _solve_state_at(
            request,
            loaded,
            te_eV=te_eV,
            ne_m3=exp(lne),
            temp_policy=temp_policy,
            te_bundle=te_bundle,
            electron_neutral_momentum_rate_m3_s=momentum_rate,
        )
        g_val = float(state["boundary_diagnostics"]["charge_balance_ratio_ni_over_ne"]) - 1.0
        eval_cache[lne] = (g_val, state, total)
        return g_val

    ga = _eval_endpoint(la)
    gb = _eval_endpoint(lb)
    if not (isfinite(ga) and isfinite(gb)):
        return None
    if min(abs(ga), abs(gb)) <= CHARGE_SIGN_FLOOR:
        return None
    if copysign(1.0, ga) == copysign(1.0, gb):
        return None
    local_branch: Literal["rising", "falling"] = "rising" if gb > ga else "falling"
    if local_branch != branch_type:
        return None
    return _solve_single_bracket_root(
        request,
        loaded,
        te_eV=te_eV,
        temp_policy=temp_policy,
        spec=spec,
        resolved_power=resolved_power,
        te_bundle=te_bundle,
        la=la,
        lb=lb,
        ga=ga,
        gb=gb,
        clipped=clipped,
        eval_cache=eval_cache,
    )


def _find_charge_roots_at_te(
    request: DCMSGlobalRequest,
    loaded: LoadedCRResearchModel,
    *,
    te_eV: float,
    temp_policy: TemperatureEvaluationPolicy,
    spec: DCMSJointSolveSpec,
    elastic_cache: dict[str, ElasticCrossSectionTable],
) -> tuple[list[_RootCandidate], int]:
    lo_ne, hi_ne_raw = spec.density_bracket_m3
    hi_ne, clipped = _effective_density_upper_bound(request, te_eV, lo_ne, hi_ne_raw)
    if hi_ne <= lo_ne:
        return [], 0
    resolved_power = _resolve_power_coefficients(request, te_eV, elastic_cache)
    assert resolved_power is not None
    momentum_rate = resolved_power.momentum_rate_m3_s
    te_bundle = _prepare_bundle_if_constant_total(
        request,
        loaded,
        te_eV=te_eV,
        temp_policy=temp_policy,
        electron_neutral_momentum_rate_m3_s=momentum_rate,
    )
    ne_grid = np.geomspace(lo_ne, hi_ne, spec.density_scan_points)
    lne_grid = [log(float(ne_pt)) for ne_pt in ne_grid]
    eval_cache: dict[float, tuple[float, dict[str, Any], float]] = {}

    def charge_res(lne: float) -> float:
        cached = eval_cache.get(lne)
        if cached is not None:
            return cached[0]
        state, total = _solve_state_at(
            request,
            loaded,
            te_eV=te_eV,
            ne_m3=exp(lne),
            temp_policy=temp_policy,
            te_bundle=te_bundle,
            electron_neutral_momentum_rate_m3_s=momentum_rate,
        )
        g_val = float(state["boundary_diagnostics"]["charge_balance_ratio_ni_over_ne"]) - 1.0
        eval_cache[lne] = (g_val, state, total)
        return g_val

    vals = [charge_res(lne_pt) for lne_pt in lne_grid]
    roots: list[_RootCandidate] = []
    rejected = 0
    for idx in range(len(lne_grid) - 1):
        ga, gb = vals[idx], vals[idx + 1]
        if not (isfinite(ga) and isfinite(gb)):
            continue
        if min(abs(ga), abs(gb)) <= CHARGE_SIGN_FLOOR:
            rejected += 1
            continue
        if copysign(1.0, ga) == copysign(1.0, gb):
            continue
        la, lb = lne_grid[idx], lne_grid[idx + 1]
        cand = _solve_single_bracket_root(
            request,
            loaded,
            te_eV=te_eV,
            temp_policy=temp_policy,
            spec=spec,
            resolved_power=resolved_power,
            te_bundle=te_bundle,
            la=la,
            lb=lb,
            ga=ga,
            gb=gb,
            clipped=clipped,
            eval_cache=eval_cache,
        )
        if cand is not None:
            roots.append(cand)
    return roots, rejected


def solve_dcms_joint_balance(
    request: DCMSGlobalRequest,
    loaded: LoadedCRResearchModel,
    temp_policy: TemperatureEvaluationPolicy,
    elastic_cache: dict[str, ElasticCrossSectionTable],
) -> DCMSJointSolveResult:
    """Solve coupled quasineutrality + electron power balance in (Te, ln ne) space."""
    spec = request.joint_solve
    assert spec is not None
    te_grid = np.linspace(spec.te_bracket_eV[0], spec.te_bracket_eV[1], spec.te_scan_points)
    roots_by_te: list[list[_RootCandidate]] = []
    trace: list[DCMSJointBranchPoint] = []
    folds: list[DCMSFoldTransition] = []
    total_rejected = 0
    for te_val in te_grid:
        te_f = float(te_val)
        roots, rej = _find_charge_roots_at_te(
            request,
            loaded,
            te_eV=te_f,
            temp_policy=temp_policy,
            spec=spec,
            elastic_cache=elastic_cache,
        )
        total_rejected += rej
        roots_by_te.append(roots)
        for rc in roots:
            trace.append(
                DCMSJointBranchPoint(
                    te_eV=rc.te_eV,
                    ne_m3=rc.ne_m3,
                    branch_type=rc.branch_type,
                    charge_relative_residual=rc.charge_rel_res,
                    required_absorbed_power_W=rc.required_power_W,
                    power_residual_W=rc.power_residual_W,
                    density_upper_clipped_m3=rc.density_upper_clipped_m3,
                )
            )
    for idx in range(len(te_grid) - 1):
        low_b = [rc.branch_type for rc in roots_by_te[idx]]
        high_b = [rc.branch_type for rc in roots_by_te[idx + 1]]
        if low_b != high_b:
            folds.append(
                DCMSFoldTransition(
                    te_low_eV=float(te_grid[idx]),
                    te_high_eV=float(te_grid[idx + 1]),
                    count_low=len(low_b),
                    count_high=len(high_b),
                    branches_low=low_b,
                    branches_high=high_b,
                )
            )

    solutions: list[DCMSJointSolution] = []
    discontinuities: list[str] = []
    truncated = False

    def _package_solution(
        te_star: float, ne_star: float, branch: Literal["rising", "falling"]
    ) -> DCMSJointSolution | None:
        resolved_power = _resolve_power_coefficients(request, te_star, elastic_cache)
        assert resolved_power is not None
        te_bundle = _prepare_bundle_if_constant_total(
            request,
            loaded,
            te_eV=te_star,
            temp_policy=temp_policy,
            electron_neutral_momentum_rate_m3_s=resolved_power.momentum_rate_m3_s,
        )
        state, total = _solve_state_at(
            request,
            loaded,
            te_eV=te_star,
            ne_m3=ne_star,
            temp_policy=temp_policy,
            te_bundle=te_bundle,
            electron_neutral_momentum_rate_m3_s=resolved_power.momentum_rate_m3_s,
        )
        (
            ledger,
            species_density,
            escaped_photon_power,
            _pr,
            particle_relative,
            _wq,
            electron_terms,
            required,
            residual,
            relative_power,
        ) = _build_power_and_ledger(
            request,
            loaded,
            state,
            ne_m3=ne_star,
            total_ar_m3=total,
            resolved_power=resolved_power,
        )
        rel_q = abs(ledger.charge_density_m3 - ne_star) / ne_star
        if required is None or residual is None or relative_power is None or electron_terms is None:
            return None
        tol_w = max(
            resolved_power.power_tolerance_W,
            spec.power_rtol * max(abs(resolved_power.absorbed_power_W), abs(required), 1e-30),
        )
        if rel_q > spec.charge_rtol or abs(residual) > tol_w or required < 0.0:
            return None
        spectrum = None
        if request.spectrum != "none":
            cr_input = _condition_request(request, te_star, ne_star, temp_policy)
            spectrum = run_cr_research_spectrum(
                cr_input,
                loaded=loaded,
                precomputed_state=PrecomputedCRState(
                    dataset_sha256=str(loaded.entry["dataset_sha256"]),
                    mode=cr_input.mode,
                    te_eV=te_star,
                    ne_m3=ne_star,
                    total_ar_m3=total,
                    temperature_policy=temp_policy,
                    boundary_json=request.boundary.model_dump_json(),
                    solved=state,
                ),
            )
        return DCMSJointSolution(
            branch_type=branch,
            te_eV=te_star,
            ne_m3=ne_star,
            total_argon_m3=total,
            species_density_m3=species_density,
            charge_relative_residual=rel_q,
            electron_particle_relative_residual=particle_relative,
            atomic_energy_relative_residual=ledger.atomic_energy_relative_residual,
            required_absorbed_power_W=required,
            power_residual_W=residual,
            power_relative_residual=relative_power,
            escaping_bound_bound_photon_power_W_m3=escaped_photon_power,
            electron_energy_W_m3=electron_terms,
            atomic_energy_W_m3=ledger.atomic_energy_W_m3,
            ion_charge_flux_m3_s=ledger.charge_flux_m3_s,
            boundary_diagnostics=dict(state["boundary_diagnostics"]),
            physics_model_summary=resolved_power.summary,
            ledger_process_groups_complete=ledger.ledger_process_groups_complete,
            spectrum=spectrum,
        )

    def _is_duplicate(cand_te: float, cand_ne: float) -> bool:
        return any(
            abs(sol.te_eV - cand_te) <= 1e-5 * max(sol.te_eV, 1.0)
            and abs(log(sol.ne_m3) - log(cand_ne)) <= 1e-4
            for sol in solutions
        )

    def _register_solution(sol: DCMSJointSolution | None) -> bool:
        nonlocal truncated
        if sol is None or _is_duplicate(sol.te_eV, sol.ne_m3):
            return False
        if len(solutions) >= spec.max_solutions:
            truncated = True
            return True
        solutions.append(sol)
        return False

    for idx in range(len(te_grid) - 1):
        if truncated:
            break
        left_roots = roots_by_te[idx]
        right_roots = roots_by_te[idx + 1]
        for branch_type in ("rising", "falling"):
            lb_roots = [r for r in left_roots if r.branch_type == branch_type]
            rb_roots = [r for r in right_roots if r.branch_type == branch_type]
            if not lb_roots or not rb_roots:
                continue
            for r_left in lb_roots:
                r_right = min(rb_roots, key=lambda r: abs(log(r.ne_m3) - log(r_left.ne_m3)))
                p_lo, p_hi = r_left.power_residual_W, r_right.power_residual_W
                if p_lo == 0.0:
                    sol_lo = _package_solution(r_left.te_eV, r_left.ne_m3, branch_type)
                    if _register_solution(sol_lo):
                        break
                    continue
                if p_hi == 0.0:
                    sol_hi = _package_solution(r_right.te_eV, r_right.ne_m3, branch_type)
                    if _register_solution(sol_hi):
                        break
                    continue
                if copysign(1.0, p_lo) == copysign(1.0, p_hi):
                    continue
                log_ne_lo, log_ne_hi = log(r_left.ne_m3), log(r_right.ne_m3)
                te_lo, te_hi = r_left.te_eV, r_right.te_eV
                last_root: dict[str, float] = {}

                def outer_residual(
                    te_trial: float,
                    *,
                    _branch: Literal["rising", "falling"] = branch_type,
                    _te_lo: float = te_lo,
                    _te_hi: float = te_hi,
                    _p_lo: float = p_lo,
                    _p_hi: float = p_hi,
                    _log_ne_lo: float = log_ne_lo,
                    _log_ne_hi: float = log_ne_hi,
                    _last_root: dict[str, float] = last_root,
                ) -> float:
                    if te_trial == _te_lo:
                        _last_root["te_eV"] = _te_lo
                        _last_root["ne_m3"] = exp(_log_ne_lo)
                        return _p_lo
                    if te_trial == _te_hi:
                        _last_root["te_eV"] = _te_hi
                        _last_root["ne_m3"] = exp(_log_ne_hi)
                        return _p_hi
                    w = (te_trial - _te_lo) / (_te_hi - _te_lo)
                    anchor = (1.0 - w) * _log_ne_lo + w * _log_ne_hi
                    tracked = _track_branch_root_at_te(
                        request,
                        loaded,
                        te_eV=te_trial,
                        anchor_log_ne=anchor,
                        branch_type=_branch,
                        temp_policy=temp_policy,
                        spec=spec,
                        elastic_cache=elastic_cache,
                    )
                    if tracked is not None:
                        _last_root["te_eV"] = te_trial
                        _last_root["ne_m3"] = tracked.ne_m3
                        return tracked.power_residual_W
                    roots_t, _ = _find_charge_roots_at_te(
                        request,
                        loaded,
                        te_eV=te_trial,
                        temp_policy=temp_policy,
                        spec=spec,
                        elastic_cache=elastic_cache,
                    )
                    matching = [r for r in roots_t if r.branch_type == _branch]
                    if not matching:
                        raise _BranchDiscontinuityError(
                            f"branch '{_branch}' disappeared at Te={te_trial:.5f} eV "
                            f"within [{_te_lo:.5f}, {_te_hi:.5f}] eV"
                        )
                    chosen = min(matching, key=lambda r: abs(log(r.ne_m3) - anchor))
                    _last_root["te_eV"] = te_trial
                    _last_root["ne_m3"] = chosen.ne_m3
                    return chosen.power_residual_W

                try:
                    te_star = float(brentq(outer_residual, te_lo, te_hi, xtol=5e-5, maxiter=32))
                    if (
                        "te_eV" in last_root
                        and "ne_m3" in last_root
                        and abs(last_root["te_eV"] - te_star) <= 1e-12
                    ):
                        ne_star = last_root["ne_m3"]
                    else:
                        roots_final, _ = _find_charge_roots_at_te(
                            request,
                            loaded,
                            te_eV=te_star,
                            temp_policy=temp_policy,
                            spec=spec,
                            elastic_cache=elastic_cache,
                        )
                        matching_final = [r for r in roots_final if r.branch_type == branch_type]
                        if not matching_final:
                            raise _BranchDiscontinuityError(
                                f"branch '{branch_type}' vanished at converged Te={te_star:.5f} eV"
                            )
                        anchor = (
                            last_root["ne_m3"]
                            if "ne_m3" in last_root
                            else exp(0.5 * (log_ne_lo + log_ne_hi))
                        )
                        chosen_final = min(
                            matching_final, key=lambda r: abs(log(r.ne_m3) - log(anchor))
                        )
                        ne_star = chosen_final.ne_m3
                    if _register_solution(_package_solution(te_star, ne_star, branch_type)):
                        break
                except _BranchDiscontinuityError as exc:
                    discontinuities.append(str(exc))
            if truncated:
                break

    if len(solutions) == 1:
        status: Literal[
            "closed", "multiple_solutions", "no_solution", "branch_discontinuity", "failed"
        ] = "closed"
        reason = None
    elif len(solutions) > 1:
        status = "multiple_solutions"
        reason = f"detected {len(solutions)} coupled (Te, ne) roots across scan domain"
    elif discontinuities:
        status = "branch_discontinuity"
        reason = discontinuities[0]
    else:
        status = "no_solution"
        reason = "no sign-changing power balance root found on tracked quasineutral branches"

    return DCMSJointSolveResult(
        status=status,
        temperature_policy=temp_policy,
        multiplicity_detected=len(solutions) > 1,
        truncated=truncated,
        zero_density_spurious_rejected=total_rejected,
        branch_discontinuities=discontinuities,
        solutions=solutions,
        te_branch_trace=trace,
        fold_transitions=folds,
        reason=reason,
    )


def run_dcms_global(
    request: DCMSGlobalRequest,
    *,
    asset_root: Path | None = None,
    loaded: LoadedCRResearchModel | None = None,
) -> DCMSGlobalResult:
    """Evaluate fixed-density ledgers, node brackets, or coupled (Te, ne) solutions."""
    model = loaded or load_cr_research_model(request.model_id, asset_root=asset_root)
    if (
        model.entry.get("model_id") != request.model_id
        or model.dataset.snapshot.snapshot_id != request.model_id
    ):
        raise ValueError(
            "global energy offsets are bound to the registered argon level convention "
            "matching request.model_id"
        )
    if any(sp.element != "Ar" or sp.charge not in (0, 1, 2) for sp in model.dataset.species):
        raise ValueError("DCMS global energy offsets only support Ar I / Ar II / Ar III species")
    dataset_digest = str(model.entry["dataset_sha256"])
    identity = hashlib.sha256(f"{dataset_digest}\n{request.model_dump_json()}".encode()).hexdigest()
    temp_policy = _effective_temperature_policy(request)
    elastic_cache: dict[str, ElasticCrossSectionTable] = {}
    points: list[DCMSNodeResult] = []
    for node in request.nodes:
        try:
            points.append(_node(request, node, model, temp_policy, elastic_cache))
        except (ValueError, RuntimeError, ArithmeticError, OSError) as error:
            points.append(DCMSNodeResult(te_eV=node.te_eV, status="failed", reason=str(error)))
    joint_result: DCMSJointSolveResult | None = None
    if request.joint_solve is not None:
        try:
            joint_result = solve_dcms_joint_balance(request, model, temp_policy, elastic_cache)
        except (ValueError, RuntimeError, ArithmeticError, OSError) as error:
            joint_result = DCMSJointSolveResult(
                status="failed",
                temperature_policy=temp_policy,
                multiplicity_detected=False,
                reason=str(error),
            )
    return DCMSGlobalResult(
        schema_version=request.schema_version,
        input=request,
        dataset_sha256=dataset_digest,
        condition_identity=identity,
        points=points,
        temperature_policy=(
            temp_policy if request.schema_version == SCHEMA_VERSION_V2 else None
        ),
        joint_solve=joint_result,
    )
