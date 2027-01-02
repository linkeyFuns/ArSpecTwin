"""L1 species-constrained internal CR steady-state solver for specified plasma states.

Strict L0-L6 boundary: this L1 module only imports standard library, ``numpy``,
``arspectwin.atomic`` and ``arspectwin.kinetics``.

In ``specified_state`` mode, each argon charge-state density ``n_s`` is fixed externally
by the caller. Cross-charge processes (ionization, radiative/three-body/dielectronic/
effective recombination, or any process connecting distinct species) are explicitly
decoupled and reported rather than silently mutating the specified species totals.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import (
    _charge_density,
    _matrix_residual_diagnostics,
    _solve_condition_matrix,
)
from arspectwin.kinetics.continuous_temperature import (
    TemperatureEvaluationPolicy,
    evaluate_dataset_processes,
)
from arspectwin.kinetics.dcms_boundary import (
    DEFAULT_RESONANCE_1S2_ID,
    DEFAULT_RESONANCE_1S4_ID,
    GROUND_STATE_ID,
    METASTABLE_4S_IDS,
    DCMSBoundarySpec,
    EscapeEvaluator,
    _explicit_escape_map,
)
from arspectwin.kinetics.rate_evaluation import RateEvaluation, evaluate_radiative_rate
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix


def _check_positive_finite(name: str, value: float) -> float:
    if isinstance(value, (bool, np.bool_)) or not math.isfinite(value) or float(value) <= 0.0:
        raise ValueError(f"{name} must be finite and > 0: {value!r}")
    return float(value)


def _check_nonnegative_finite(name: str, value: float) -> float:
    if isinstance(value, (bool, np.bool_)) or not math.isfinite(value) or float(value) < 0.0:
        raise ValueError(f"{name} must be finite and >= 0: {value!r}")
    return float(value)


def _assemble_block_radiative_matrix(
    transitions: list[Any],
    sp_state_ids: tuple[str, ...],
    escape_factors: Mapping[str, float] | None = None,
) -> np.ndarray:
    items: list[RateProcess] = []
    for transition in transitions:
        evaluation = evaluate_radiative_rate(transition)
        rate_s = evaluation.coefficient_si
        if escape_factors is not None and transition.transition_id in escape_factors:
            factor = float(escape_factors[transition.transition_id])
            if not math.isfinite(factor) or not 0.0 < factor <= 1.0:
                raise ValueError(
                    f"escape factor for {transition.transition_id} must be in (0, 1]: {factor}"
                )
            rate_s *= factor
        items.append(
            RateProcess(
                process_id=transition.transition_id,
                from_state=transition.upper_level_id,
                to_state=transition.lower_level_id,
                rate_s=rate_s,
                process_group="atomic_kinetic_dataset_radiative",
                process_type="radiative",
            )
        )
    if not items:
        return np.zeros((len(sp_state_ids), len(sp_state_ids)), dtype=np.float64)
    return assemble_rate_matrix(sp_state_ids, tuple(items)).matrix_s


def _evaluate_processes_with_optional_bimaxwellian(
    dataset: AtomicKineticDataset,
    *,
    te_eV: float,
    temperature_policy: TemperatureEvaluationPolicy,
    f_hot: float,
    hot_te: float | None,
) -> tuple[list[RateEvaluation], dict[str, Any], float]:
    evaluations, eval_diagnostics = evaluate_dataset_processes(
        dataset, te_eV, policy=temperature_policy,
    )
    te_bohm_eff = float(te_eV)
    if f_hot > 0.0:
        assert hot_te is not None
        hot_evaluations, hot_diag = evaluate_dataset_processes(
            dataset, hot_te, policy=temperature_policy,
        )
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
    return evaluations, eval_diagnostics, te_bohm_eff


def solve_atomic_kinetic_dataset_specified_species(
    dataset: AtomicKineticDataset,
    *,
    te_eV: float,
    ne_m3: float,
    species_densities_m3: Mapping[str, float],
    temperature_policy: TemperatureEvaluationPolicy = "frozen_default",
    boundary: DCMSBoundarySpec | None = None,
    escape_evaluator: EscapeEvaluator | None = None,
    max_trapping_iterations: int = 30,
    trapping_rtol: float = 1.0e-6,
) -> dict[str, Any]:
    """Solve internal level distributions for externally specified species densities.

    Cross-charge transitions/processes are explicitly decoupled so each species'
    supplied number density is conserved independently.
    """
    te_val = _check_positive_finite("te_eV", te_eV)
    ne_val = _check_positive_finite("ne_m3", ne_m3)
    if (
        isinstance(max_trapping_iterations, (bool, np.bool_))
        or not isinstance(max_trapping_iterations, (int, np.integer))
        or max_trapping_iterations < 1
        or isinstance(trapping_rtol, (bool, np.bool_))
        or not math.isfinite(trapping_rtol)
        or trapping_rtol <= 0.0
    ):
        raise ValueError("max_trapping_iterations >= 1 and finite trapping_rtol > 0 required")
    if not species_densities_m3:
        raise ValueError("species_densities_m3 must contain at least one species density")

    known_species = [sp.species_id for sp in dataset.species]
    known_set = set(known_species)
    unknown = sorted(set(species_densities_m3.keys()) - known_set)
    if unknown:
        raise ValueError(
            f"unknown species in species_densities_m3: {', '.join(unknown)}; "
            f"allowed: {', '.join(known_species)}"
        )

    resolved_densities: dict[str, float] = {}
    for sp_id in known_species:
        raw_density = species_densities_m3.get(sp_id, 0.0)
        resolved_densities[sp_id] = _check_nonnegative_finite(
            f"species_densities_m3[{sp_id!r}]", raw_density,
        )
    total_ar_m3 = float(sum(resolved_densities.values()))
    if total_ar_m3 <= 0.0:
        raise ValueError("sum of species_densities_m3 must be > 0")

    f_hot = 0.0
    hot_te: float | None = None
    self_consistent_trapping = False
    if boundary is not None:
        if boundary.ion_loss_mode != "none":
            raise ValueError(
                "specified_state mode forbids cross-charge ion wall recycling; "
                "set boundary.ion_loss_mode='none'"
            )
        f_hot = float(boundary.hot_electron_fraction)
        if f_hot > 0.0:
            assert boundary.hot_electron_temperature_eV is not None
            hot_te = _check_positive_finite(
                "hot_electron_temperature_eV", boundary.hot_electron_temperature_eV,
            )
            if hot_te <= te_val:
                raise ValueError("hot_electron_temperature_eV must exceed bulk te_eV")
        self_consistent_trapping = boundary.escape_factor_mode in (
            "voigt_slab_self_consistent_v1",
            "mewe_self_consistent_v1",
        )
        if (
            self_consistent_trapping
            and resolved_densities.get("ArI", 0.0) > 0.0
            and escape_evaluator is None
        ):
            raise ValueError(
                f"escape_factor_mode={boundary.escape_factor_mode!r} requires "
                "escape_evaluator when ArI density > 0"
            )

    levels = list(dataset.snapshot.levels)
    state_ids = tuple(lv.level_id for lv in levels)
    species_by_level = {lv.level_id: lv.species for lv in levels}
    index_by_level = {lv.level_id: idx for idx, lv in enumerate(levels)}
    levels_by_species: dict[str, tuple[str, ...]] = {
        sp_id: tuple(lv.level_id for lv in levels if lv.species == sp_id)
        for sp_id in known_species
    }

    evaluations, eval_diagnostics, te_bohm_eff = _evaluate_processes_with_optional_bimaxwellian(
        dataset,
        te_eV=te_val,
        temperature_policy=temperature_policy,
        f_hot=f_hot,
        hot_te=hot_te,
    )

    intra_buckets: dict[str, dict[str, list[RateProcess]]] = {
        sp_id: {"s-1": [], "m3/s": [], "m6/s": []} for sp_id in known_species
    }
    excluded_kinds: Counter[str] = Counter()
    excluded_count = 0
    for process, evaluation in zip(dataset.processes, evaluations, strict=True):
        sp_from = species_by_level[process.from_level_id]
        sp_to = species_by_level[process.to_level_id]
        if sp_from != sp_to:
            excluded_count += 1
            excluded_kinds[process.kind] += 1
            continue
        unit = evaluation.canonical_unit
        if unit not in intra_buckets[sp_from]:
            raise ValueError(f"unsupported canonical kinetic rate unit: {unit}")
        intra_buckets[sp_from][unit].append(
            RateProcess(
                process_id=process.process_id,
                from_state=process.from_level_id,
                to_state=process.to_level_id,
                rate_s=evaluation.coefficient_si,
                process_group="atomic_kinetic_dataset",
                process_type=process.kind,
            )
        )

    intra_transitions: dict[str, list[Any]] = {sp_id: [] for sp_id in known_species}
    for transition in dataset.snapshot.transitions:
        sp_up = species_by_level[transition.upper_level_id]
        sp_lo = species_by_level[transition.lower_level_id]
        if sp_up != sp_lo:
            excluded_count += 1
            excluded_kinds["radiative_cross_species"] += 1
            continue
        intra_transitions[sp_up].append(transition)

    full_matrix = np.zeros((len(state_ids), len(state_ids)), dtype=np.float64)
    full_pop = np.zeros(len(state_ids), dtype=np.float64)
    per_species_residual: dict[str, float] = {}
    per_species_density_error: dict[str, float] = {}
    solved_species: list[str] = []
    zero_density_species: list[str] = []
    all_finite_nonnegative = True
    all_blocks_residual_ok = True
    all_blocks_conservation_ok = True
    max_condition_number: float | None = None
    total_rank = 0
    solver_paths: dict[str, str] = {}
    wall_procs: list[RateProcess] = []

    beta_map: dict[str, float] = (
        _explicit_escape_map(boundary)
        if boundary is not None and boundary.escape_factor_mode == "explicit"
        else {}
    )
    tau0_map: dict[str, float] = {}
    trapping_iterations = 0
    trapping_converged = True
    trapping_max_rel_pop_change = 0.0

    for sp_id in known_species:
        sp_state_ids = levels_by_species[sp_id]
        n_s = resolved_densities[sp_id]
        sp_indices = [index_by_level[sid] for sid in sp_state_ids]
        if n_s == 0.0:
            zero_density_species.append(sp_id)
            per_species_residual[sp_id] = 0.0
            per_species_density_error[sp_id] = 0.0
            solver_paths[sp_id] = "zero_density_exact"
            total_rank += len(sp_state_ids)
            continue

        if not sp_state_ids:
            raise ValueError(f"species {sp_id!r} has density > 0 but no levels in dataset")

        solved_species.append(sp_id)
        if len(sp_state_ids) == 1:
            full_pop[sp_indices[0]] = n_s
            per_species_residual[sp_id] = 0.0
            per_species_density_error[sp_id] = 0.0
            solver_paths[sp_id] = "single_level_exact"
            total_rank += 1
            continue

        zero_block = np.zeros((len(sp_state_ids), len(sp_state_ids)), dtype=np.float64)
        buckets = intra_buckets[sp_id]
        comp_s1 = (
            assemble_rate_matrix(sp_state_ids, tuple(buckets["s-1"])).matrix_s
            if buckets["s-1"]
            else zero_block.copy()
        )
        comp_m3 = (
            assemble_rate_matrix(sp_state_ids, tuple(buckets["m3/s"])).matrix_s
            if buckets["m3/s"]
            else zero_block.copy()
        )
        comp_m6 = (
            assemble_rate_matrix(sp_state_ids, tuple(buckets["m6/s"])).matrix_s
            if buckets["m6/s"]
            else zero_block.copy()
        )
        coll_block = comp_s1 + ne_val * comp_m3 + (ne_val * ne_val) * comp_m6

        if (
            sp_id == "ArI"
            and boundary is not None
            and boundary.metastable_wall_loss_s > 0.0
        ):
            sp_set = set(sp_state_ids)
            ar1_wall: list[RateProcess] = []
            for sid in METASTABLE_4S_IDS:
                if sid in sp_set:
                    ar1_wall.append(
                        RateProcess(
                            process_id=f"dcms_wall:{sid}->{GROUND_STATE_ID}",
                            from_state=sid,
                            to_state=GROUND_STATE_ID,
                            rate_s=float(boundary.metastable_wall_loss_s),
                            process_group="dcms_wall_metastable_quenching",
                            process_type="wall_recycling",
                        )
                    )
            if ar1_wall:
                if GROUND_STATE_ID not in sp_set:
                    raise ValueError(
                        f"wall quenching requires neutral ground level {GROUND_STATE_ID}"
                    )
                wall_mat = assemble_rate_matrix(sp_state_ids, tuple(ar1_wall)).matrix_s
                coll_block = coll_block + wall_mat
                wall_procs.extend(ar1_wall)

        sp_transitions = intra_transitions[sp_id]
        use_picard = sp_id == "ArI" and self_consistent_trapping
        if not use_picard:
            sp_escape = (
                beta_map
                if (
                    sp_id == "ArI"
                    and boundary is not None
                    and boundary.escape_factor_mode == "explicit"
                )
                else None
            )
            rad_block = _assemble_block_radiative_matrix(sp_transitions, sp_state_ids, sp_escape)
            block_matrix = coll_block + rad_block
            solved_block = _solve_condition_matrix(block_matrix, sp_state_ids, n_s)
        else:
            assert escape_evaluator is not None
            static_rad = _assemble_block_radiative_matrix(sp_transitions, sp_state_ids, None)
            pos_map = {sid: idx for idx, sid in enumerate(sp_state_ids)}
            rad_tr_index = {
                tr.transition_id: (
                    pos_map[tr.upper_level_id],
                    pos_map[tr.lower_level_id],
                    float(tr.einstein_a_s),
                )
                for tr in sp_transitions
            }
            prev_pop: np.ndarray | None = None
            trapping_converged = False
            solved_block = {}
            block_matrix = coll_block
            base_pop_map = {sid: 0.0 for sid in state_ids}
            for iteration in range(max_trapping_iterations):
                trapping_iterations = iteration + 1
                if not beta_map:
                    rad_block = static_rad
                else:
                    rad_block = static_rad.copy()
                    for tid, factor in beta_map.items():
                        meta = rad_tr_index.get(tid)
                        if meta is None:
                            continue
                        f_val = float(factor)
                        if not math.isfinite(f_val) or not 0.0 < f_val <= 1.0:
                            raise ValueError(
                                f"escape factor for {tid} must be in (0, 1]: {f_val}"
                            )
                        u_idx, l_idx, a_s = meta
                        delta_r = (f_val - 1.0) * a_s
                        rad_block[l_idx, u_idx] += delta_r
                        rad_block[u_idx, u_idx] -= delta_r
                block_matrix = coll_block + rad_block
                solved_block = _solve_condition_matrix(block_matrix, sp_state_ids, n_s)
                pop_ar1 = np.asarray(solved_block["population_array_m3"], dtype=np.float64)
                pop_map = dict(base_pop_map)
                for local_i, sid in enumerate(sp_state_ids):
                    pop_map[sid] = float(pop_ar1[local_i])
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
                    denom = np.maximum(prev_pop, 1.0e-12 * n_s)
                    trapping_max_rel_pop_change = float(np.max(np.abs(pop_ar1 - prev_pop) / denom))
                else:
                    trapping_max_rel_pop_change = math.inf
                tau0_map = new_tau0
                prev_pop = pop_ar1
                if (
                    iteration >= 1
                    and trapping_max_rel_pop_change <= trapping_rtol
                    and max_rel_beta_change <= trapping_rtol
                ):
                    trapping_converged = True
                    break
                beta_map = next_beta
            if not trapping_converged:
                raise ValueError(
                    f"self-consistent radiation trapping did not converge in "
                    f"{max_trapping_iterations} iterations "
                    f"(max_rel_pop_change={trapping_max_rel_pop_change:.3e})"
                )

        pop_block = np.asarray(solved_block["population_array_m3"], dtype=np.float64)
        block_diag = _matrix_residual_diagnostics(block_matrix, pop_block)
        block_norm_res = float(block_diag["full_matrix_normalized_residual"])
        block_err = abs(float(pop_block.sum()) - n_s) / n_s
        per_species_residual[sp_id] = block_norm_res
        per_species_density_error[sp_id] = block_err
        all_finite_nonnegative = all_finite_nonnegative and bool(solved_block["finite_nonnegative"])
        all_blocks_residual_ok = all_blocks_residual_ok and (block_norm_res <= 1e-8)
        all_blocks_conservation_ok = all_blocks_conservation_ok and (block_err <= 1e-10)
        solver_paths[sp_id] = str(solved_block.get("solver_path", "unknown"))
        total_rank += int(solved_block["rank"])
        cond = solved_block.get("condition_number")
        if cond is not None and math.isfinite(float(cond)):
            cond_f = float(cond)
            max_condition_number = (
                cond_f if max_condition_number is None else max(max_condition_number, cond_f)
            )

        idx_arr = np.asarray(sp_indices, dtype=np.intp)
        full_matrix[np.ix_(idx_arr, idx_arr)] = block_matrix
        full_pop[idx_arr] = pop_block

    full_diag = _matrix_residual_diagnostics(full_matrix, full_pop)
    full_norm_res = float(full_diag["full_matrix_normalized_residual"])
    combined_norm_res = max([full_norm_res, *per_species_residual.values()])
    total_error = abs(float(full_pop.sum()) - total_ar_m3) / total_ar_m3
    residual_ok = (full_norm_res <= 1e-8) and all_blocks_residual_ok
    total_ok = (total_error <= 1e-10) and all_blocks_conservation_ok
    fractions = {
        sp_id: float(
            sum(full_pop[i] for i, sid in enumerate(state_ids) if species_by_level[sid] == sp_id)
            / total_ar_m3
        )
        for sp_id in ("ArI", "ArII", "ArIII")
    }
    charge_density = _charge_density(dataset, full_pop)
    specified_diag: dict[str, Any] = {
        "resolved_species_densities_m3": resolved_densities,
        "excluded_cross_charge_process_count": int(excluded_count),
        "excluded_cross_charge_kinds": dict(sorted(excluded_kinds.items())),
        "per_species_matrix_normalized_residual": per_species_residual,
        "per_species_density_relative_error": per_species_density_error,
        "solved_species": solved_species,
        "zero_density_species": zero_density_species,
        "solver_paths": solver_paths,
        "ion_charge_density_m3": float(charge_density),
        "charge_balance_ratio_ni_over_ne": float(charge_density / ne_val),
        "charge_neutrality_relative_error": float(abs(charge_density - ne_val) / ne_val),
    }

    packaged: dict[str, Any] = {
        "mode": "specified_state",
        "te_eV": te_val,
        "ne_m3": ne_val,
        "total_ar_m3": total_ar_m3,
        "population_m3": {sid: float(full_pop[i]) for i, sid in enumerate(state_ids)},
        "population_array_m3": full_pop,
        "fractions": fractions,
        "relative_residual": combined_norm_res,
        "solver_reported_relative_residual": combined_norm_res,
        "full_matrix_max_abs_residual_m-3_s-1": float(
            full_diag["full_matrix_max_abs_residual_m-3_s-1"]
        ),
        "full_matrix_l2_residual_m-3_s-1": float(full_diag["full_matrix_l2_residual_m-3_s-1"]),
        "full_matrix_normalized_residual": combined_norm_res,
        "dropped_row": None,
        "dropped_row_residual_m-3_s-1": None,
        "constraint_row_replaced": True,
        "rank": int(total_rank),
        "condition_number": max_condition_number,
        "finite_nonnegative": all_finite_nonnegative,
        "total_density_relative_error": total_error,
        "charge_neutrality_relative_error": None,
        "matrix": full_matrix,
        "state_ids": state_ids,
        "solver_path": "block_diagonal_specified_species",
        "solution_acceptance": {
            "full_matrix_residual_ok": residual_ok,
            "nonnegative_ok": all_finite_nonnegative,
            "particle_number_conservation_ok": total_ok,
            "charge_neutrality_ok": None,
        },
        "temperature_evaluation_diagnostics": eval_diagnostics,
        "rate_evaluations": evaluations,
        "radiative_escape_factors": beta_map,
        "wall_processes": tuple(wall_procs),
        "specified_state_diagnostics": specified_diag,
    }
    if boundary is not None:
        boundary_diag: dict[str, Any] = {
            "policy": boundary.policy,
            "ion_loss_mode": boundary.ion_loss_mode,
            "ion_wall_loss_ar2_s": 0.0,
            "ion_wall_loss_ar3_s": 0.0,
            "metastable_wall_loss_s": float(boundary.metastable_wall_loss_s),
            "wall_process_count": len(wall_procs),
            "charge_balance_ratio_ni_over_ne": float(charge_density / ne_val),
            "ion_wall_loss_flux_m3_s": 0.0,
            "escape_factor_mode": boundary.escape_factor_mode,
            "trapping_scope": boundary.trapping_scope,
            "trapping_iterations": int(trapping_iterations if self_consistent_trapping else 1),
            "trapping_converged": bool(trapping_converged),
            "trapping_max_rel_pop_change": float(
                0.0
                if not math.isfinite(trapping_max_rel_pop_change)
                else trapping_max_rel_pop_change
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
            boundary_diag["hot_electron_temperature_eV"] = float(
                boundary.hot_electron_temperature_eV
            )
            boundary_diag["effective_bohm_te_eV"] = float(te_bohm_eff)
            boundary_diag["tbr_linear_blend_approx"] = True
        packaged["boundary_diagnostics"] = boundary_diag
    return packaged
