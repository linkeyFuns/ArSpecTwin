"""Opt-in L1 DCMS open-boundary wall recycling and radiation-trapping CR solver.

Strict L0-L6 boundary: this L1 module never imports ``arspectwin.spectra`` (L2) or
``arspectwin.simulate`` (L6). Self-consistent optical-depth escape factors are
injected via the ``escape_evaluator`` callback from L6 orchestration.

All outputs are ``simulation_assumption_only`` research diagnostics; they do not
inherit closed-0D truncation applicability or constitute experimental validation.
"""

from __future__ import annotations

import math
import weakref
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Annotated, Any, Literal

import numpy as np
from pydantic import Field, model_validator

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import (
    _assemble_radiative_matrix,
    _charge_density,
    _dataset_component_matrices_with_diagnostics,
    _dataset_matrix,
    _package_solution,
    _solve_condition_matrix,
)
from arspectwin.kinetics.bohm_reference import cold_ion_bohm_speed
from arspectwin.kinetics.continuous_temperature import TemperatureEvaluationPolicy
from arspectwin.kinetics.dcms_physics_models import (
    ARGON_MASS_KG,
    DEFAULT_ION_NEUTRAL_CROSS_SECTION_M2,
    CrossFieldTransportModel,
    compute_cylinder_bohm_magnetized_loss,
)
from arspectwin.kinetics.rate_evaluation import RateEvaluation
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix
from arspectwin.schemas import StrictModel

GROUND_STATE_ID = "ArI:T01"
DEFAULT_RESONANCE_1S4_ID = "rad:ArI:T03->ArI:T01"
DEFAULT_RESONANCE_1S2_ID = "rad:ArI:T05->ArI:T01"
METASTABLE_4S_IDS = ("ArI:T02", "ArI:T04")
LOWER_TRAPPING_LEVEL_IDS = frozenset({"ArI:T01", "ArI:T02", "ArI:T03", "ArI:T04", "ArI:T05"})

EscapeEvaluator = Callable[[Mapping[str, float]], Mapping[str, tuple[float, float]]]


class DCMSBoundarySpec(StrictModel):
    """Explicit opt-in wall-loss/recycling and escape-factor assumptions for DCMS."""

    policy: Literal["dcms_open_boundary_v1"] = "dcms_open_boundary_v1"
    ion_loss_mode: Literal[
        "none",
        "explicit_frequency",
        "bohm_unmagnetized_ref_v1",
        "cylinder_bohm_magnetized_v1",
    ] = "bohm_unmagnetized_ref_v1"
    ion_wall_loss_s: Annotated[float, Field(ge=0.0, allow_inf_nan=False)] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    effective_loss_length_m: Annotated[float, Field(gt=0.0, allow_inf_nan=False)] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    chamber_radius_m: Annotated[float, Field(gt=0.0, allow_inf_nan=False)] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    chamber_length_m: Annotated[float, Field(gt=0.0, allow_inf_nan=False)] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    magnetic_field_T: Annotated[float, Field(ge=0.0, allow_inf_nan=False)] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    cross_field_transport_model: CrossFieldTransportModel | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    ion_neutral_cross_section_m2: Annotated[float, Field(gt=0.0, allow_inf_nan=False)] | None = (
        Field(default=None, exclude_if=lambda value: value is None)
    )
    axial_confinement_factor: (
        Annotated[float, Field(gt=0.0, le=1.0, allow_inf_nan=False)] | None
    ) = Field(default=None, exclude_if=lambda value: value is None)
    sheath_edge_factor: Annotated[float, Field(gt=0.0, le=1.0, allow_inf_nan=False)] = 0.5
    metastable_wall_loss_s: Annotated[float, Field(ge=0.0, allow_inf_nan=False)] = 0.0
    escape_factor_mode: Literal[
        "none", "explicit", "voigt_slab_self_consistent_v1", "mewe_self_consistent_v1"
    ] = "none"
    beta_1s4: Annotated[float, Field(gt=0.0, le=1.0, allow_inf_nan=False)] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    beta_1s2: Annotated[float, Field(gt=0.0, le=1.0, allow_inf_nan=False)] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    escape_length_m: Annotated[float, Field(gt=0.0, allow_inf_nan=False)] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    trapping_scope: Literal["vuv_resonance_4s", "ar1_ground_and_4s"] = "ar1_ground_and_4s"
    hot_electron_fraction: Annotated[float, Field(ge=0.0, lt=1.0, allow_inf_nan=False)] = Field(
        default=0.0, exclude_if=lambda value: value == 0.0,
    )
    hot_electron_temperature_eV: (
        Annotated[float, Field(gt=0.0, allow_inf_nan=False)] | None
    ) = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def validate_boundary_spec(self) -> DCMSBoundarySpec:
        cyl_fields = (
            self.chamber_radius_m,
            self.chamber_length_m,
            self.magnetic_field_T,
            self.cross_field_transport_model,
            self.ion_neutral_cross_section_m2,
            self.axial_confinement_factor,
        )
        if self.ion_loss_mode == "cylinder_bohm_magnetized_v1":
            if self.ion_wall_loss_s is not None or self.effective_loss_length_m is not None:
                raise ValueError(
                    "ion_loss_mode='cylinder_bohm_magnetized_v1' forbids "
                    "ion_wall_loss_s and effective_loss_length_m"
                )
            if self.chamber_radius_m is None or self.chamber_length_m is None:
                raise ValueError(
                    "ion_loss_mode='cylinder_bohm_magnetized_v1' requires "
                    "chamber_radius_m and chamber_length_m"
                )
        else:
            if any(field is not None for field in cyl_fields):
                raise ValueError(
                    "cylinder geometry/magnetic fields require "
                    "ion_loss_mode='cylinder_bohm_magnetized_v1'"
                )
            if self.ion_loss_mode == "none":
                if self.ion_wall_loss_s is not None or self.effective_loss_length_m is not None:
                    raise ValueError(
                        "ion_loss_mode='none' forbids ion_wall_loss_s and effective_loss_length_m"
                    )
            elif self.ion_loss_mode == "explicit_frequency":
                if self.ion_wall_loss_s is None or self.effective_loss_length_m is not None:
                    raise ValueError(
                        "ion_loss_mode='explicit_frequency' requires ion_wall_loss_s "
                        "and forbids effective_loss_length_m"
                    )
            elif (
                self.ion_loss_mode == "bohm_unmagnetized_ref_v1"
                and (self.effective_loss_length_m is None or self.ion_wall_loss_s is not None)
            ):
                raise ValueError(
                    "ion_loss_mode='bohm_unmagnetized_ref_v1' requires effective_loss_length_m "
                    "and forbids ion_wall_loss_s"
                )

        if self.escape_factor_mode == "explicit":
            if self.beta_1s4 is None and self.beta_1s2 is None:
                raise ValueError(
                    "escape_factor_mode='explicit' requires at least one of beta_1s4 or beta_1s2"
                )
            if self.escape_length_m is not None:
                raise ValueError("escape_factor_mode='explicit' forbids escape_length_m")
        else:
            if self.beta_1s4 is not None or self.beta_1s2 is not None:
                raise ValueError(
                    f"escape_factor_mode={self.escape_factor_mode!r} forbids explicit "
                    "beta_1s4 / beta_1s2"
                )
            if self.escape_factor_mode == "none" and self.escape_length_m is not None:
                raise ValueError("escape_factor_mode='none' forbids escape_length_m")
        if self.hot_electron_fraction > 0.0 and self.hot_electron_temperature_eV is None:
            raise ValueError("hot_electron_fraction > 0 requires hot_electron_temperature_eV")
        if self.hot_electron_fraction == 0.0 and self.hot_electron_temperature_eV is not None:
            raise ValueError("hot_electron_temperature_eV requires hot_electron_fraction > 0")
        return self


def compute_bohm_ion_wall_loss_s(
    te_eV: float,
    *,
    effective_loss_length_m: float,
    sheath_edge_factor: float = 0.5,
    charge: int = 1,
) -> float:
    """Return unmagnetized cold-ion Bohm loss frequency h_L * sqrt(Z) * u_B / L_eff (s^-1)."""
    if (
        isinstance(effective_loss_length_m, (bool, np.bool_))
        or not math.isfinite(effective_loss_length_m)
        or effective_loss_length_m <= 0.0
    ):
        raise ValueError("effective_loss_length_m must be finite and positive")
    if (
        isinstance(sheath_edge_factor, (bool, np.bool_))
        or not math.isfinite(sheath_edge_factor)
        or not 0.0 < sheath_edge_factor <= 1.0
    ):
        raise ValueError("sheath_edge_factor must be in (0, 1]")
    if isinstance(charge, (bool, np.bool_)) or charge < 1:
        raise ValueError("ion charge must be an integer >= 1")
    u_bohm = cold_ion_bohm_speed(te_eV, ARGON_MASS_KG)
    return float(sheath_edge_factor * math.sqrt(float(charge)) * u_bohm / effective_loss_length_m)


def mewe_escape_factor(tau0: float) -> float:
    """Return Mewe (1967) / Boffard et al. (2009) escape factor for line-center tau0."""
    if isinstance(tau0, (bool, np.bool_)) or not math.isfinite(tau0):
        raise ValueError(f"tau0 must be finite: {tau0}")
    if tau0 <= 0.0:
        return 1.0
    value = (2.0 - math.exp(-1.0e-3 * tau0)) / (1.0 + tau0)
    return float(min(1.0, max(1.0e-300, value)))


def _ion_loss_frequency(
    te_eV: float,
    spec: DCMSBoundarySpec,
    charge: int,
    *,
    neutral_density_m3: float | None = None,
    electron_neutral_momentum_rate_m3_s: float | None = None,
) -> float:
    if spec.ion_loss_mode == "none":
        return 0.0
    if spec.ion_loss_mode == "explicit_frequency":
        assert spec.ion_wall_loss_s is not None
        return float(spec.ion_wall_loss_s * math.sqrt(float(charge)))
    if spec.ion_loss_mode == "cylinder_bohm_magnetized_v1":
        if neutral_density_m3 is None:
            raise ValueError(
                "ion_loss_mode='cylinder_bohm_magnetized_v1' requires neutral_density_m3"
            )
        assert spec.chamber_radius_m is not None and spec.chamber_length_m is not None
        result = compute_cylinder_bohm_magnetized_loss(
            radius_m=spec.chamber_radius_m,
            length_m=spec.chamber_length_m,
            te_eV=te_eV,
            neutral_density_m3=neutral_density_m3,
            magnetic_field_T=0.0 if spec.magnetic_field_T is None else spec.magnetic_field_T,
            cross_field_transport_model=(
                spec.cross_field_transport_model or "bohm_diffusion_v1"
            ),
            ion_neutral_cross_section_m2=(
                spec.ion_neutral_cross_section_m2 or DEFAULT_ION_NEUTRAL_CROSS_SECTION_M2
            ),
            axial_confinement_factor=(
                1.0 if spec.axial_confinement_factor is None else spec.axial_confinement_factor
            ),
            charge=charge,
            electron_neutral_momentum_rate_m3_s=electron_neutral_momentum_rate_m3_s,
        )
        return result.nu_wall_s
    assert spec.effective_loss_length_m is not None
    return compute_bohm_ion_wall_loss_s(
        te_eV,
        effective_loss_length_m=spec.effective_loss_length_m,
        sheath_edge_factor=spec.sheath_edge_factor,
        charge=charge,
    )


def build_wall_recycling_processes(
    dataset: AtomicKineticDataset,
    te_eV: float,
    spec: DCMSBoundarySpec,
    *,
    neutral_density_m3: float | None = None,
    electron_neutral_momentum_rate_m3_s: float | None = None,
) -> tuple[tuple[RateProcess, ...], dict[str, Any]]:
    """Build nucleus-conserving wall-loss/recycling RateProcess entries returning to ArI:T01."""
    species_charge = {sp.species_id: int(sp.charge) for sp in dataset.species}
    level_ids = {level.level_id for level in dataset.snapshot.levels}
    processes: list[RateProcess] = []
    ion_freqs_by_charge: dict[int, float] = {}
    ion_state_ids: list[str] = []

    if spec.ion_loss_mode != "none":
        for level in dataset.snapshot.levels:
            charge = species_charge.get(level.species, 0)
            if charge < 1:
                continue
            freq = _ion_loss_frequency(
                te_eV,
                spec,
                charge,
                neutral_density_m3=neutral_density_m3,
                electron_neutral_momentum_rate_m3_s=electron_neutral_momentum_rate_m3_s,
            )
            ion_freqs_by_charge[charge] = freq
            if freq > 0.0:
                ion_state_ids.append(level.level_id)
                processes.append(
                    RateProcess(
                        process_id=f"dcms_wall:{level.level_id}->{GROUND_STATE_ID}",
                        from_state=level.level_id,
                        to_state=GROUND_STATE_ID,
                        rate_s=freq,
                        process_group="dcms_wall_ion_recycling",
                        process_type="wall_recycling",
                    )
                )

    metastable_count = 0
    if spec.metastable_wall_loss_s > 0.0:
        for sid in METASTABLE_4S_IDS:
            if sid in level_ids:
                metastable_count += 1
                processes.append(
                    RateProcess(
                        process_id=f"dcms_wall:{sid}->{GROUND_STATE_ID}",
                        from_state=sid,
                        to_state=GROUND_STATE_ID,
                        rate_s=float(spec.metastable_wall_loss_s),
                        process_group="dcms_wall_metastable_quenching",
                        process_type="wall_recycling",
                    )
                )

    if processes and GROUND_STATE_ID not in level_ids:
        raise ValueError(f"wall recycling requires neutral ground level {GROUND_STATE_ID}")

    ar2_freq = ion_freqs_by_charge.get(
        1,
        _ion_loss_frequency(
            te_eV,
            spec,
            1,
            neutral_density_m3=neutral_density_m3,
            electron_neutral_momentum_rate_m3_s=electron_neutral_momentum_rate_m3_s,
        ),
    )
    ar3_freq = ion_freqs_by_charge.get(
        2,
        _ion_loss_frequency(
            te_eV,
            spec,
            2,
            neutral_density_m3=neutral_density_m3,
            electron_neutral_momentum_rate_m3_s=electron_neutral_momentum_rate_m3_s,
        ),
    )
    summary: dict[str, Any] = {
        "ion_wall_loss_ar2_s": float(ar2_freq),
        "ion_wall_loss_ar3_s": float(ar3_freq),
        "metastable_wall_loss_s": float(spec.metastable_wall_loss_s),
        "wall_process_count": len(processes),
        "metastable_wall_process_count": metastable_count,
        "ion_wall_state_ids": ion_state_ids,
        "ion_freqs_by_charge": ion_freqs_by_charge,
    }
    if spec.ion_loss_mode == "cylinder_bohm_magnetized_v1" and neutral_density_m3 is not None:
        assert spec.chamber_radius_m is not None and spec.chamber_length_m is not None
        diag = compute_cylinder_bohm_magnetized_loss(
            radius_m=spec.chamber_radius_m,
            length_m=spec.chamber_length_m,
            te_eV=te_eV,
            neutral_density_m3=neutral_density_m3,
            magnetic_field_T=0.0 if spec.magnetic_field_T is None else spec.magnetic_field_T,
            cross_field_transport_model=(
                spec.cross_field_transport_model or "bohm_diffusion_v1"
            ),
            ion_neutral_cross_section_m2=(
                spec.ion_neutral_cross_section_m2 or DEFAULT_ION_NEUTRAL_CROSS_SECTION_M2
            ),
            axial_confinement_factor=(
                1.0 if spec.axial_confinement_factor is None else spec.axial_confinement_factor
            ),
            charge=1,
            electron_neutral_momentum_rate_m3_s=electron_neutral_momentum_rate_m3_s,
        )
        summary["magnetization_factor"] = diag.magnetization_factor
        summary["h_axial"] = diag.h_axial
        summary["h_radial_unmagnetized"] = diag.h_radial_unmagnetized
        summary["ion_mean_free_path_m"] = diag.ion_mean_free_path_m
        summary["cross_field_transport_model"] = diag.cross_field_transport_model
    return tuple(processes), summary


@dataclass(frozen=True)
class OpenBoundaryTeBundle:
    """Reusable Te-evaluated component matrices for fast density scans at fixed Te."""

    dataset_id: int
    te_eV: float
    temperature_policy: TemperatureEvaluationPolicy
    boundary_json: str
    neutral_density_m3: float | None
    electron_neutral_momentum_rate_m3_s: float | None
    state_ids: tuple[str, ...]
    components: dict[str, np.ndarray]
    eval_diagnostics: dict[str, Any]
    evaluations: list[RateEvaluation]
    te_bohm_eff: float
    wall_procs: tuple[RateProcess, ...]
    wall_summary: dict[str, Any]
    wall_matrix: np.ndarray
    static_rad_matrix: np.ndarray | None
    rad_tr_index: Mapping[str, tuple[int, int, float]]
    charge_by_id: Mapping[str, int]


_COMPONENT_CACHE_MAX_SIZE = 64
_COMPONENT_CACHE: OrderedDict[
    tuple[int, float, str, float, float | None],
    tuple[
        weakref.ref[AtomicKineticDataset],
        tuple[str, ...],
        dict[str, np.ndarray],
        dict[str, Any],
        list[RateEvaluation],
        float,
    ],
] = OrderedDict()


def clear_open_boundary_component_cache() -> None:
    """Clear the process-local weakref cache of Te-evaluated CR rate components."""
    _COMPONENT_CACHE.clear()


def _get_or_eval_te_components(
    dataset: AtomicKineticDataset,
    *,
    te_eV: float,
    temperature_policy: TemperatureEvaluationPolicy,
    f_hot: float,
    hot_te: float | None,
) -> tuple[tuple[str, ...], dict[str, np.ndarray], dict[str, Any], list[RateEvaluation], float]:
    key = (id(dataset), float(te_eV), str(temperature_policy), float(f_hot), hot_te)
    cached = _COMPONENT_CACHE.get(key)
    if cached is not None:
        ref, state_ids, components, eval_diag, evaluations, te_bohm_eff = cached
        if ref() is dataset:
            _COMPONENT_CACHE.move_to_end(key)
            return state_ids, components, eval_diag, evaluations, te_bohm_eff
        del _COMPONENT_CACHE[key]

    state_ids, components, eval_diagnostics, evaluations = (
        _dataset_component_matrices_with_diagnostics(
            dataset, te_eV, temperature_policy=temperature_policy, include_radiative=False,
        )
    )
    te_bohm_eff = float(te_eV)
    if f_hot > 0.0:
        assert hot_te is not None
        hot_state_ids, hot_components, hot_diag, hot_evaluations = (
            _dataset_component_matrices_with_diagnostics(
                dataset, hot_te, temperature_policy=temperature_policy, include_radiative=False,
            )
        )
        if hot_state_ids != state_ids:
            raise ValueError("bi-Maxwellian hot component state ordering mismatch")
        components = {
            unit: (1.0 - f_hot) * components[unit] + f_hot * hot_components[unit]
            for unit in ("s-1", "m3/s", "m6/s")
        }
        evaluations = [
            replace(
                ev_b,
                coefficient_si=(1.0 - f_hot) * ev_b.coefficient_si + f_hot * ev_h.coefficient_si,
                interpolation="bi_maxwellian_linear_blend",
            )
            for ev_b, ev_h in zip(evaluations, hot_evaluations, strict=True)
        ]
        eval_diagnostics = {
            **eval_diagnostics,
            "on_all_nodes": (
                bool(eval_diagnostics.get("on_all_nodes"))
                and bool(hot_diag.get("on_all_nodes"))
            ),
            "bi_maxwellian_hot_fraction": f_hot,
            "bi_maxwellian_hot_te_eV": hot_te,
        }
        te_bohm_eff = 1.0 / ((1.0 - f_hot) / float(te_eV) + f_hot / hot_te)

    _COMPONENT_CACHE[key] = (
        weakref.ref(dataset),
        tuple(state_ids),
        components,
        eval_diagnostics,
        evaluations,
        te_bohm_eff,
    )
    while len(_COMPONENT_CACHE) > _COMPONENT_CACHE_MAX_SIZE:
        _COMPONENT_CACHE.popitem(last=False)
    return tuple(state_ids), components, eval_diagnostics, evaluations, te_bohm_eff


def prepare_open_boundary_te_bundle(
    dataset: AtomicKineticDataset,
    *,
    te_eV: float,
    boundary: DCMSBoundarySpec,
    temperature_policy: TemperatureEvaluationPolicy = "frozen_default",
    neutral_density_m3: float | None = None,
    electron_neutral_momentum_rate_m3_s: float | None = None,
) -> OpenBoundaryTeBundle:
    """Pre-evaluate temperature-dependent CR matrices and wall processes at one Te."""
    f_hot = float(boundary.hot_electron_fraction)
    hot_te = (
        float(boundary.hot_electron_temperature_eV)
        if f_hot > 0.0 and boundary.hot_electron_temperature_eV is not None
        else None
    )
    state_ids, components, eval_diagnostics, evaluations, te_bohm_eff = _get_or_eval_te_components(
        dataset,
        te_eV=te_eV,
        temperature_policy=temperature_policy,
        f_hot=f_hot,
        hot_te=hot_te,
    )
    wall_procs, wall_summary = build_wall_recycling_processes(
        dataset,
        te_bohm_eff,
        boundary,
        neutral_density_m3=neutral_density_m3,
        electron_neutral_momentum_rate_m3_s=electron_neutral_momentum_rate_m3_s,
    )
    zero = np.zeros((len(state_ids), len(state_ids)), dtype=np.float64)
    wall_matrix = assemble_rate_matrix(state_ids, wall_procs).matrix_s if wall_procs else zero
    self_consistent = boundary.escape_factor_mode in (
        "voigt_slab_self_consistent_v1",
        "mewe_self_consistent_v1",
    )
    if not self_consistent:
        beta_init = (
            _explicit_escape_map(boundary)
            if boundary.escape_factor_mode == "explicit"
            else {}
        )
        static_rad_matrix = _assemble_radiative_matrix(
            dataset, state_ids, escape_factors=beta_init or None
        )
        rad_tr_index: dict[str, tuple[int, int, float]] = {}
    else:
        static_rad_matrix = _assemble_radiative_matrix(dataset, state_ids, escape_factors=None)
        pos_map = {sid: idx for idx, sid in enumerate(state_ids)}
        rad_tr_index = {
            tr.transition_id: (
                pos_map[tr.upper_level_id],
                pos_map[tr.lower_level_id],
                float(tr.einstein_a_s),
            )
            for tr in dataset.snapshot.transitions
        }
    species_charge = {sp.species_id: int(sp.charge) for sp in dataset.species}
    charge_by_id = {
        lv.level_id: species_charge.get(lv.species, 0) for lv in dataset.snapshot.levels
    }
    return OpenBoundaryTeBundle(
        dataset_id=id(dataset),
        te_eV=float(te_eV),
        temperature_policy=temperature_policy,
        boundary_json=boundary.model_dump_json(),
        neutral_density_m3=neutral_density_m3,
        electron_neutral_momentum_rate_m3_s=electron_neutral_momentum_rate_m3_s,
        state_ids=tuple(state_ids),
        components=components,
        eval_diagnostics=eval_diagnostics,
        evaluations=evaluations,
        te_bohm_eff=te_bohm_eff,
        wall_procs=wall_procs,
        wall_summary=wall_summary,
        wall_matrix=wall_matrix,
        static_rad_matrix=static_rad_matrix,
        rad_tr_index=rad_tr_index,
        charge_by_id=charge_by_id,
    )


def _explicit_escape_map(boundary: DCMSBoundarySpec) -> dict[str, float]:
    factors: dict[str, float] = {}
    if boundary.beta_1s4 is not None:
        factors[DEFAULT_RESONANCE_1S4_ID] = float(boundary.beta_1s4)
    if boundary.beta_1s2 is not None:
        factors[DEFAULT_RESONANCE_1S2_ID] = float(boundary.beta_1s2)
    return factors


def solve_atomic_kinetic_dataset_open_boundary(
    dataset: AtomicKineticDataset,
    *,
    te_eV: float,
    ne_m3: float,
    total_ar_m3: float,
    boundary: DCMSBoundarySpec,
    temperature_policy: TemperatureEvaluationPolicy = "frozen_default",
    escape_evaluator: EscapeEvaluator | None = None,
    max_trapping_iterations: int = 30,
    trapping_rtol: float = 1.0e-6,
    neutral_density_m3: float | None = None,
    electron_neutral_momentum_rate_m3_s: float | None = None,
    te_bundle: OpenBoundaryTeBundle | None = None,
) -> dict[str, Any]:
    """Solve steady-state CR with nucleus-conserving wall recycling and optional trapping."""
    if (
        isinstance(max_trapping_iterations, (bool, np.bool_))
        or max_trapping_iterations < 1
        or isinstance(trapping_rtol, (bool, np.bool_))
        or not math.isfinite(trapping_rtol)
        or trapping_rtol <= 0.0
    ):
        raise ValueError("max_trapping_iterations >= 1 and finite trapping_rtol > 0 required")
    self_consistent = boundary.escape_factor_mode in (
        "voigt_slab_self_consistent_v1",
        "mewe_self_consistent_v1",
    )
    if self_consistent and escape_evaluator is None:
        raise ValueError(
            f"escape_factor_mode={boundary.escape_factor_mode!r} requires escape_evaluator"
        )

    effective_n_g = (
        neutral_density_m3
        if neutral_density_m3 is not None
        else (total_ar_m3 if boundary.ion_loss_mode == "cylinder_bohm_magnetized_v1" else None)
    )
    if te_bundle is not None:
        if (
            te_bundle.dataset_id != id(dataset)
            or not math.isclose(te_bundle.te_eV, float(te_eV), rel_tol=0.0, abs_tol=0.0)
            or te_bundle.temperature_policy != temperature_policy
            or te_bundle.boundary_json != boundary.model_dump_json()
            or te_bundle.neutral_density_m3 != effective_n_g
            or te_bundle.electron_neutral_momentum_rate_m3_s
            != electron_neutral_momentum_rate_m3_s
        ):
            raise ValueError("te_bundle does not match requested dataset, Te, policy, or boundary")
        bundle = te_bundle
    else:
        bundle = prepare_open_boundary_te_bundle(
            dataset,
            te_eV=te_eV,
            boundary=boundary,
            temperature_policy=temperature_policy,
            neutral_density_m3=effective_n_g,
            electron_neutral_momentum_rate_m3_s=electron_neutral_momentum_rate_m3_s,
        )

    state_ids = bundle.state_ids
    components = bundle.components
    eval_diagnostics = bundle.eval_diagnostics
    evaluations = bundle.evaluations
    te_bohm_eff = bundle.te_bohm_eff
    wall_procs = bundle.wall_procs
    wall_summary = bundle.wall_summary
    f_hot = float(boundary.hot_electron_fraction)
    collisional_matrix = _dataset_matrix(components, ne_m3) + bundle.wall_matrix

    beta_map: dict[str, float] = (
        _explicit_escape_map(boundary) if boundary.escape_factor_mode == "explicit" else {}
    )
    tau0_map: dict[str, float] = {}
    iterations = 1
    converged = True
    max_rel_pop_change = 0.0

    if not self_consistent:
        assert bundle.static_rad_matrix is not None
        matrix = collisional_matrix + bundle.static_rad_matrix
        solved = _solve_condition_matrix(matrix, state_ids, total_ar_m3)
    else:
        assert escape_evaluator is not None
        prev_pop: np.ndarray | None = None
        converged = False
        solved = {}
        matrix = collisional_matrix
        for iteration in range(max_trapping_iterations):
            iterations = iteration + 1
            assert bundle.static_rad_matrix is not None
            if not beta_map:
                rad_matrix = bundle.static_rad_matrix
            else:
                rad_matrix = bundle.static_rad_matrix.copy()
                for tid, factor in beta_map.items():
                    meta = bundle.rad_tr_index.get(tid)
                    if meta is None:
                        continue
                    f_val = float(factor)
                    if not math.isfinite(f_val) or not 0.0 < f_val <= 1.0:
                        raise ValueError(
                            f"escape factor for {tid} must be in (0, 1]: {f_val}"
                        )
                    u_idx, l_idx, a_s = meta
                    delta_r = (f_val - 1.0) * a_s
                    rad_matrix[l_idx, u_idx] += delta_r
                    rad_matrix[u_idx, u_idx] -= delta_r
            matrix = collisional_matrix + rad_matrix
            solved = _solve_condition_matrix(matrix, state_ids, total_ar_m3)
            pop = np.asarray(solved["population_array_m3"], dtype=np.float64)
            pop_map = {sid: float(pop[i]) for i, sid in enumerate(state_ids)}
            evaluated = escape_evaluator(pop_map)

            max_rel_beta_change = 0.0
            next_beta: dict[str, float] = {}
            new_tau0: dict[str, float] = {}
            weight = 1.0 if iteration == 0 else 0.5
            for tid, (raw_beta, raw_tau0) in evaluated.items():
                if (
                    isinstance(raw_beta, (bool, np.bool_))
                    or isinstance(raw_tau0, (bool, np.bool_))
                    or not math.isfinite(raw_beta)
                    or raw_beta < 0.0
                    or not math.isfinite(raw_tau0)
                ):
                    raise ValueError(
                        f"escape_evaluator returned invalid value for {tid}: "
                        f"beta={raw_beta!r}, tau0={raw_tau0!r}"
                    )
                b_raw = float(min(1.0, max(1.0e-12, raw_beta)))
                b_old = float(beta_map.get(tid, 1.0))
                rel_b = abs(b_raw - b_old) / max(b_old, 1.0e-300)
                if rel_b > max_rel_beta_change:
                    max_rel_beta_change = rel_b
                b_new = math.exp(
                    (1.0 - weight) * math.log(max(b_old, 1.0e-12))
                    + weight * math.log(b_raw)
                )
                next_beta[tid] = float(min(1.0, max(1.0e-12, b_new)))
                new_tau0[tid] = float(raw_tau0)

            if prev_pop is not None:
                denom = np.maximum(prev_pop, 1.0e-12 * float(total_ar_m3))
                max_rel_pop_change = float(np.max(np.abs(pop - prev_pop) / denom))
            else:
                max_rel_pop_change = math.inf

            tau0_map = new_tau0
            prev_pop = pop
            if (
                iteration >= 1
                and max_rel_pop_change <= trapping_rtol
                and max_rel_beta_change <= trapping_rtol
            ):
                converged = True
                break
            beta_map = next_beta
        if not converged:
            raise ValueError(
                f"self-consistent radiation trapping did not converge in {max_trapping_iterations} "
                f"iterations (max_rel_pop_change={max_rel_pop_change:.3e})"
            )

    pop_final = np.asarray(solved["population_array_m3"], dtype=np.float64)
    species_charge = {sp.species_id: int(sp.charge) for sp in dataset.species}
    charge_by_id = {
        lv.level_id: species_charge.get(lv.species, 0) for lv in dataset.snapshot.levels
    }
    ion_wall_loss_flux = 0.0
    if boundary.ion_loss_mode != "none":
        freqs_by_charge = wall_summary["ion_freqs_by_charge"]
        for i, sid in enumerate(state_ids):
            z = charge_by_id.get(sid, 0)
            if z >= 1:
                ion_wall_loss_flux += float(pop_final[i]) * float(freqs_by_charge.get(z, 0.0))

    charge_density = _charge_density(dataset, pop_final)
    packaged = _package_solution(
        dataset,
        state_ids,
        matrix,
        solved,
        te_eV=te_eV,
        ne_m3=ne_m3,
        total_ar_m3=total_ar_m3,
        mode="fixed_ne",
        charge_neutrality_relative_error=None,
    )
    packaged["temperature_evaluation_diagnostics"] = eval_diagnostics
    packaged["rate_evaluations"] = evaluations
    packaged["radiative_escape_factors"] = beta_map
    packaged["wall_processes"] = wall_procs
    boundary_diag: dict[str, Any] = {
        "policy": boundary.policy,
        "ion_loss_mode": boundary.ion_loss_mode,
        "ion_wall_loss_ar2_s": wall_summary["ion_wall_loss_ar2_s"],
        "ion_wall_loss_ar3_s": wall_summary["ion_wall_loss_ar3_s"],
        "metastable_wall_loss_s": wall_summary["metastable_wall_loss_s"],
        "wall_process_count": wall_summary["wall_process_count"],
        "charge_balance_ratio_ni_over_ne": float(charge_density / max(float(ne_m3), 1.0e-300)),
        "ion_wall_loss_flux_m3_s": float(ion_wall_loss_flux),
        "escape_factor_mode": boundary.escape_factor_mode,
        "trapping_scope": boundary.trapping_scope,
        "trapping_iterations": int(iterations),
        "trapping_converged": bool(converged),
        "trapping_max_rel_pop_change": float(
            0.0 if not math.isfinite(max_rel_pop_change) else max_rel_pop_change
        ),
        "effective_beta_1s4": float(beta_map.get(DEFAULT_RESONANCE_1S4_ID, 1.0)),
        "effective_beta_1s2": float(beta_map.get(DEFAULT_RESONANCE_1S2_ID, 1.0)),
        "effective_tau0_1s4": (
            float(tau0_map[DEFAULT_RESONANCE_1S4_ID])
            if DEFAULT_RESONANCE_1S4_ID in tau0_map
            else None
        ),
        "effective_tau0_1s2": (
            float(tau0_map[DEFAULT_RESONANCE_1S2_ID])
            if DEFAULT_RESONANCE_1S2_ID in tau0_map
            else None
        ),
        "min_escape_factor": float(min(beta_map.values(), default=1.0)),
        "trapped_transition_count": int(sum(1 for val in beta_map.values() if val < 0.99)),
        "simulation_assumption_only": True,
    }
    if f_hot > 0.0:
        assert boundary.hot_electron_temperature_eV is not None
        boundary_diag["hot_electron_fraction"] = f_hot
        boundary_diag["hot_electron_temperature_eV"] = float(boundary.hot_electron_temperature_eV)
        boundary_diag["effective_bohm_te_eV"] = float(te_bohm_eff)
        boundary_diag["tbr_linear_blend_approx"] = True
    for extra_key in (
        "magnetization_factor",
        "h_axial",
        "h_radial_unmagnetized",
        "ion_mean_free_path_m",
        "cross_field_transport_model",
    ):
        if extra_key in wall_summary:
            boundary_diag[extra_key] = wall_summary[extra_key]
    packaged["boundary_diagnostics"] = boundary_diag
    return packaged
