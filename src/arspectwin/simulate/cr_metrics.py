# ruff: noqa: E501
"""Core CR research metrics: state-role-based channel fluxes, tagged RR cascade survival and line observables."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.state_roles import (
    StateRole,
    high_state_ids,
    low_state_ids,
    role_map_from_manifest,
    validate_state_role_lists,
)
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.kinetics.continuous_temperature import (
    TemperatureEvaluationPolicy,
    evaluate_dataset_processes,
)
from arspectwin.spectra.cr_observables import (
    band_radiance_sum,
    key_line_radiances_checked,
    thin_line_radiances,
)

DEFAULT_LOS_M = 0.05


def _safe_ratio(numerator: float | None, denominator: float | None) -> tuple[float | None, str]:
    if numerator is None or denominator is None:
        return None, "missing_key_line"
    num, den = float(numerator), float(denominator)
    if not np.isfinite(num) or not np.isfinite(den):
        return None, "non_finite"
    if den <= 0.0:
        return None, "zero_denominator"
    value = num / den
    return (float(value), "defined") if np.isfinite(value) else (None, "non_finite")


def compute_cr_metrics(
    dataset: AtomicKineticDataset,
    solved: Mapping[str, Any],
    roles: Mapping[str, StateRole],
    *,
    los_m: float = DEFAULT_LOS_M,
    temperature_policy: TemperatureEvaluationPolicy = "frozen_default",
    process_flux_source_id: str | None = None,
) -> dict[str, Any]:
    """Compute fluxes, tagged cascade survival, populations and line metrics from one converged solution."""
    levels = list(dataset.snapshot.levels)
    ids = [lv.level_id for lv in levels]
    idx = {sid: i for i, sid in enumerate(ids)}
    # Ensure roles come from the dataset's explicit Ar I role manifest.
    validate_state_role_lists(
        levels,
        low_state_ids=[sid for sid, role in roles.items() if role is StateRole.LOW_STATE],
        explicit_high_state_ids=[sid for sid, role in roles.items() if role is StateRole.EXPLICIT_HIGH_RYDBERG],
        high_superlevel_state_ids=[sid for sid, role in roles.items() if role is StateRole.HIGH_RYDBERG_SUPERLEVEL],
    )
    populations = np.asarray(solved["population_array_m3"], dtype=np.float64)
    matrix = np.asarray(solved["matrix"], dtype=np.float64)
    te = float(solved["te_eV"])
    ne = float(solved["ne_m3"])
    total = float(solved["total_ar_m3"])
    pops_map = {sid: float(populations[i]) for i, sid in enumerate(ids)}
    high_set = high_state_ids(roles)
    low_set = low_state_ids(roles)
    high_idx = [idx[sid] for sid in ids if sid in high_set]
    low_idx = [idx[sid] for sid in ids if sid in low_set]
    ar2_idx = [i for i, lv in enumerate(levels) if lv.species == "ArII"]
    flux: dict[str, float] = defaultdict(float)
    selected_process_fluxes: dict[str, float] = {}
    rr_by_state: dict[str, float] = defaultdict(float)
    rr_by_state_parent: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    cached_evals = solved.get("rate_evaluations")
    if isinstance(cached_evals, list) and len(cached_evals) == len(dataset.processes):
        evaluations = cached_evals
    else:
        evaluations, _eval_diag = evaluate_dataset_processes(dataset, te, policy=temperature_policy)
    is_specified_state = solved.get("mode") == "specified_state"
    for process, evaluation in zip(dataset.processes, evaluations, strict=True):
        frm, to = process.from_level_id, process.to_level_id
        if is_specified_state and levels[idx[frm]].species != levels[idx[to]].species:
            continue
        rate_s = evaluation.per_second(ne)
        f = rate_s * float(populations[idx[frm]])
        if process_flux_source_id is not None and process.source_id == process_flux_source_id:
            selected_process_fluxes[process.process_id] = f
        if process.kind == "recombination":
            if process.recombination_mechanism == "radiative" and frm in ("ArII:T01", "ArII:T02") and levels[idx[to]].species == "ArI":
                flux["RR_total"] += f
                if to in high_set:
                    flux["RR_to_high"] += f
                    flux["RR_to_high_" + frm] += f
                    rr_by_state[to] += f
                    rr_by_state_parent[frm][to] += f
                else:
                    flux["RR_to_low"] += f
            elif process.recombination_mechanism == "dielectronic":
                flux["DR_total"] += f
            elif process.recombination_mechanism == "three_body":
                flux["TBR_total"] += f
                if to in high_set:
                    flux["TBR_to_high"] += f
        elif process.kind == "ionization":
            if frm in high_set and levels[idx[to]].species == "ArII":
                flux["high_reionization_to_ArII"] += f
            elif frm in high_set:
                flux["high_ionization_other"] += f
        elif process.kind == "excitation":
            if frm not in high_set and to in high_set:
                flux["collisional_excitation_low_to_high"] += f
            elif frm in high_set and to not in high_set:
                flux["collisional_excitation_high_to_low"] += f
            elif frm in high_set and to in high_set:
                flux["collisional_excitation_high_internal"] += f
        elif process.kind == "deexcitation":
            if frm in high_set and to not in high_set:
                flux["collisional_deexcitation_high_to_low"] += f
            elif frm in high_set and to in high_set:
                flux["collisional_deexcitation_high_internal"] += f
    for transition in dataset.snapshot.transitions:
        if transition.upper_level_id in high_set:
            rate_flux = float(populations[idx[transition.upper_level_id]]) * float(transition.einstein_a_s)
            if transition.lower_level_id in high_set:
                flux["radiative_high_internal"] += rate_flux
            else:
                flux["radiative_high_to_low"] += rate_flux
    line_radiance_map = thin_line_radiances(dataset, pops_map, line_of_sight_m=los_m)
    visible = {
        t.transition_id: line_radiance_map[t.transition_id]
        for t in dataset.snapshot.transitions
        if 300.0 <= float(t.wavelength_nm) <= 900.0
    }
    visible_sum = band_radiance_sum(dataset, line_radiance_map, min_nm=300.0, max_nm=900.0)
    full_sum = float(sum(line_radiance_map.values()))
    key_lines, missing_key_lines, key_line_missing_reasons = key_line_radiances_checked(
        dataset, line_radiance_map
    )
    key_line_status = {
        name: ("defined" if name in key_lines else key_line_missing_reasons.get(name, "missing"))
        for name in ("ArI_811p75", "ArI_750p59", "ArII_480p74", "ArII_434p93")
    }
    ratio_ArII, ratio_ArII_status = _safe_ratio(key_lines.get("ArII_480p74"), key_lines.get("ArII_434p93"))
    ratio_ArI, ratio_ArI_status = _safe_ratio(key_lines.get("ArI_811p75"), key_lines.get("ArI_750p59"))
    undefined_metrics: list[str] = [f"key_line:{name}" for name in missing_key_lines]
    if ratio_ArII is None:
        undefined_metrics.append("key_ratio_ArII_480p74_over_434p93")
    if ratio_ArI is None:
        undefined_metrics.append("key_ratio_ArI_811p75_over_750p59")
    max_vis = max(visible.values()) if visible else 0.0
    main_lines: list[dict[str, Any]] = [
        {"transition_id": tid, "radiance_W_m2_sr": float(rad)}
        for tid, rad in visible.items() if rad >= max_vis * 0.01
    ] if (visible and max_vis > 0.0) else []
    if not visible:
        undefined_metrics.append("visible_NIR_300_900_line_sum_W_m2_sr:no_visible_lines")
    main_lines.sort(key=lambda row: -float(row["radiance_W_m2_sr"]))
    main_lines = main_lines[:10]
    survival: dict[str, Any] = {}
    if not is_specified_state and high_idx and sum(rr_by_state.values()) > 0:
        q_matrix = matrix[np.ix_(high_idx, high_idx)]
        ar2_set = set(ar2_idx)
        low_set_idx = set(low_idx)
        other_idx = [i for i in range(len(ids)) if i not in high_idx and i not in low_set_idx and i not in ar2_set]
        for label, state_flux in (
            ("total", rr_by_state),
            ("parent_T01", rr_by_state_parent.get("ArII:T01", {})),
            ("parent_T02", rr_by_state_parent.get("ArII:T02", {})),
        ):
            source = np.asarray([float(state_flux.get(ids[hi], 0.0)) for hi in high_idx], dtype=np.float64)
            total_f = float(source.sum())
            if total_f <= 0:
                survival[label] = {
                    "status": "NO_TAGGED_RR_INFLOW",
                    "tagged_rr_inflow_flux_m-3_s-1": 0.0,
                    "survival_probability": None,
                    "ionization_loss_probability": None,
                    "other_loss_probability": None,
                    "absorption_probability": None,
                    "balance_residual": None,
                }
                continue
            solve_method = "linear_solve"
            try:
                response = np.linalg.solve(-q_matrix, source)
            except np.linalg.LinAlgError:
                response = np.linalg.lstsq(-q_matrix, source, rcond=None)[0]
                solve_method = "least_squares_singular"
            p_low = float(np.sum(np.asarray(matrix[np.ix_(low_idx, high_idx)], dtype=np.float64) @ response) / total_f)
            p_ion = float(np.sum(np.asarray(matrix[np.ix_(ar2_idx, high_idx)], dtype=np.float64) @ response) / total_f)
            p_other = (
                float(np.sum(np.asarray(matrix[np.ix_(other_idx, high_idx)], dtype=np.float64) @ response) / total_f)
                if other_idx
                else 0.0
            )
            n_ar2 = float(sum(float(populations[i]) for i in ar2_idx))
            total_sink = p_low + p_ion + p_other
            survival[label] = {
                "status": "DEFINED",
                "linear_solve_method": solve_method,
                "tagged_rr_inflow_flux_m-3_s-1": total_f,
                "tagged_low_success_flux_m-3_s-1": p_low * total_f,
                "survival_probability": p_low,
                "ionization_loss_probability": p_ion,
                "other_loss_probability": p_other,
                "absorption_probability": 1.0 - p_low,
                "total_sink_probability": total_sink,
                "balance_residual": total_sink - 1.0,
                "tagged_cascade_effective_recomb_k_m3_s": (p_low * total_f) / max(ne * n_ar2, 1e-300),
            }
    n_ar2 = float(sum(float(populations[i]) for i in ar2_idx))
    net_high_flux = flux["RR_to_high"] + flux["TBR_to_high"] - flux["high_reionization_to_ArII"]
    fractions = {sp: float(sum(float(populations[i]) for i, lv in enumerate(levels) if lv.species == sp) / total) for sp in ("ArI", "ArII", "ArIII")}
    metric_status = {
        "visible_line_count": len(visible),
        "key_lines_all_present": not missing_key_lines,
        "missing_key_lines": missing_key_lines,
        "key_line_status": key_line_status,
        "key_ratio_status": {
            "key_ratio_ArII_480p74_over_434p93": ratio_ArII_status,
            "key_ratio_ArI_811p75_over_750p59": ratio_ArI_status,
        },
        "undefined_metrics": undefined_metrics,
        "missing_metrics_explicitly_marked": True,
    }
    return {
        "mode": solved.get("mode"), "te_eV": te, "ne_m3": ne, "total_ar_m3": total, "fractions": fractions,
        "relative_residual": float(solved["relative_residual"]), "full_matrix_normalized_residual": solved.get("full_matrix_normalized_residual"),
        "solver_path": solved.get("solver_path"),
        "solution_acceptance": solved.get("solution_acceptance"),
        "finite_nonnegative": bool(solved["finite_nonnegative"]),
        "total_density_relative_error": abs(float(populations.sum()) - total) / total,
        "charge_neutrality_relative_error": solved.get("charge_neutrality_relative_error"),
        "channel_fluxes_m-3_s-1": dict(flux),
        **({"selected_process_fluxes_m3_s": selected_process_fluxes}
           if process_flux_source_id is not None else {}),
        "gross_and_net_diagnostics": {
            "RR_total_minus_direct_flux": flux["RR_total"], "DR_flux": flux["DR_total"], "TBR_flux": flux["TBR_total"],
            "high_reionization_flux": flux["high_reionization_to_ArII"],
            "collisional_excitation_low_to_high_flux": flux["collisional_excitation_low_to_high"],
            "collisional_deexcitation_high_to_low_flux": flux["collisional_deexcitation_high_to_low"],
            "radiative_high_to_low_flux": flux["radiative_high_to_low"],
            "net_high_RR_plus_TBR_minus_reion_flux": net_high_flux,
            "net_high_effective_recomb_k_m3_s": net_high_flux / max(ne * n_ar2, 1e-300),
            "gross_RR_high_over_ne_n_ar2": flux["RR_to_high"] / max(ne * n_ar2, 1e-300),
        },
        "tagged_RR_cascade_survival": survival,
        "line_of_sight_m": float(los_m),
        "visible_NIR_300_900_line_sum_W_m2_sr": visible_sum,
        "full_band_line_sum_W_m2_sr": full_sum,
        "key_lines_W_m2_sr": key_lines,
        "key_ratio_ArII_480p74_over_434p93": ratio_ArII,
        "key_ratio_ArI_811p75_over_750p59": ratio_ArI,
        "metric_status": metric_status,
        "main_lines": main_lines,
        "visible_line_radiances_W_m2_sr": visible,
        "populations_m3": pops_map,
        "high_state_population_fraction": float(sum(float(populations[i]) for i in high_idx) / total),
        "low_state_population_fraction": float(sum(float(populations[i]) for i in low_idx) / total),
    }


def solve_and_measure(
    dataset: AtomicKineticDataset,
    *,
    roles: Mapping[str, StateRole] | Mapping[str, Any],
    mode: str,
    te_eV: float,
    total_ar_m3: float,
    ne_m3: float | None = None,
    los_m: float = DEFAULT_LOS_M,
    temperature_policy: TemperatureEvaluationPolicy = "frozen_default",
    process_flux_source_id: str | None = None,
) -> dict[str, Any]:
    role_map = roles if all(isinstance(v, StateRole) for v in roles.values()) else role_map_from_manifest(dataset, roles)
    solved = solve_cr_condition(
        dataset, mode=mode, te_eV=te_eV, total_ar_m3=total_ar_m3, ne_m3=ne_m3,
        temperature_policy=temperature_policy,
    )
    metrics = compute_cr_metrics(
        dataset, solved, role_map, los_m=los_m, temperature_policy=temperature_policy,
        process_flux_source_id=process_flux_source_id,
    )
    metrics["temperature_evaluation_diagnostics"] = solved.get("temperature_evaluation_diagnostics")
    return metrics


DEFAULT_CONVERGENCE_BUDGET: dict[str, float] = {
    "charge_fraction_max_change_pp": 2.0,
    "visible_NIR_radiance_relative_change": 0.10,
    "main_nonweak_line_relative_change": 0.10,
    "key_line_ratio_relative_change": 0.10,
    "high_state_effective_rate_relative_change": 0.10,
}


def _rel_defined(previous: float | None, current: float | None) -> tuple[float | None, str]:
    if previous is None or current is None:
        return None, "missing_value"
    p, c = float(previous), float(current)
    if not np.isfinite(p) or not np.isfinite(c):
        return None, "non_finite"
    if p == 0.0:
        return None, "zero_previous_value"
    value = abs(c - p) / abs(p)
    return (float(value), "defined") if np.isfinite(value) else (None, "non_finite")


def _rel(previous: float, current: float) -> float:
    value, _status = _rel_defined(previous, current)
    if value is None:
        raise ValueError("relative change is undefined")
    return value


def _criterion(value: float | None, limit: float) -> bool:
    return value is not None and bool(np.isfinite(value)) and value <= limit


def compare_cr_metrics(
    previous: Mapping[str, Any],
    current: Mapping[str, Any],
    *,
    budget: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Compare two CR metric snapshots against the fixed research convergence budget.

    Missing metrics and undefined relative changes are explicitly recorded and fail
    the corresponding criterion; they are never replaced with zero.
    """
    limits = {**DEFAULT_CONVERGENCE_BUDGET, **dict(budget or {})}
    undefined_relative_changes: dict[str, str] = {}
    fraction_changes = {
        sp: float(current["fractions"][sp]) - float(previous["fractions"][sp])
        for sp in ("ArI", "ArII", "ArIII")
    }
    max_pp = 100.0 * max(abs(value) for value in fraction_changes.values())
    vis_rel, vis_status = _rel_defined(
        previous.get("visible_NIR_300_900_line_sum_W_m2_sr"),
        current.get("visible_NIR_300_900_line_sum_W_m2_sr"),
    )
    if vis_rel is None:
        undefined_relative_changes["visible_NIR_relative_change"] = vis_status
    prev_visible = previous.get("visible_line_radiances_W_m2_sr", {})
    curr_visible = current.get("visible_line_radiances_W_m2_sr", {})
    line_ids = sorted(
        {row["transition_id"] for row in previous.get("main_lines", [])}
        | {row["transition_id"] for row in current.get("main_lines", [])}
    )
    line_rel: dict[str, float | None] = {}
    line_status: dict[str, str] = {}
    for tid in line_ids:
        if tid not in prev_visible:
            line_rel[tid], line_status[tid] = None, "missing_previous_line"
        elif tid not in curr_visible:
            line_rel[tid], line_status[tid] = None, "missing_current_line"
        else:
            line_rel[tid], line_status[tid] = _rel_defined(prev_visible[tid], curr_visible[tid])
        if line_rel[tid] is None:
            undefined_relative_changes[f"main_line:{tid}"] = line_status[tid]
    if not line_ids:
        max_line_rel: float | None = None
        undefined_relative_changes["main_nonweak_line_max_relative_change"] = "no_main_lines"
    elif any(value is None for value in line_rel.values()):
        max_line_rel = None
    else:
        max_line_rel = max(float(value) for value in line_rel.values() if value is not None)
    ratio_keys = ("key_ratio_ArII_480p74_over_434p93", "key_ratio_ArI_811p75_over_750p59")
    ratio_rel: dict[str, float | None] = {}
    ratio_status: dict[str, str] = {}
    for key in ratio_keys:
        ratio_rel[key], ratio_status[key] = _rel_defined(previous.get(key), current.get(key))
        if ratio_rel[key] is None:
            undefined_relative_changes[key] = ratio_status[key]
    max_ratio_rel = (
        None
        if any(value is None for value in ratio_rel.values())
        else max(float(value) for value in ratio_rel.values() if value is not None)
    )
    tagged_key = "total"
    prev_survival = previous.get("tagged_RR_cascade_survival", {}).get(tagged_key, {})
    curr_survival = current.get("tagged_RR_cascade_survival", {}).get(tagged_key, {})
    prev_tagged = prev_survival.get("tagged_cascade_effective_recomb_k_m3_s")
    curr_tagged = curr_survival.get("tagged_cascade_effective_recomb_k_m3_s")
    tagged_rel, tagged_status = _rel_defined(prev_tagged, curr_tagged)
    if tagged_rel is None:
        undefined_relative_changes["tagged_cascade_effective_rate_relative_change"] = tagged_status
    prev_net = previous.get("gross_and_net_diagnostics", {}).get("net_high_effective_recomb_k_m3_s")
    curr_net = current.get("gross_and_net_diagnostics", {}).get("net_high_effective_recomb_k_m3_s")
    net_rel, net_status = _rel_defined(prev_net, curr_net)
    if net_rel is None:
        undefined_relative_changes["net_high_effective_rate_relative_change"] = net_status
    criteria = {
        "charge_fraction_max_change_pp_le_2": _criterion(max_pp, limits["charge_fraction_max_change_pp"]),
        "visible_NIR_radiance_relative_change_le_10pct": _criterion(vis_rel, limits["visible_NIR_radiance_relative_change"]),
        "main_nonweak_line_change_le_10pct": _criterion(max_line_rel, limits["main_nonweak_line_relative_change"]),
        "key_line_ratio_change_le_10pct": _criterion(max_ratio_rel, limits["key_line_ratio_relative_change"]),
        "tagged_cascade_effective_rate_change_le_10pct": _criterion(tagged_rel, limits["high_state_effective_rate_relative_change"]),
        "net_high_effective_rate_change_le_10pct": _criterion(net_rel, limits["high_state_effective_rate_relative_change"]),
    }
    return {
        "fraction_delta": fraction_changes,
        "charge_fraction_max_change_pp": max_pp,
        "visible_NIR_relative_change": vis_rel,
        "main_nonweak_line_max_relative_change": max_line_rel,
        "key_line_ratio_relative_changes": ratio_rel,
        "key_line_ratio_status": ratio_status,
        "tagged_cascade_effective_rate_prev": None if prev_tagged is None else float(prev_tagged),
        "tagged_cascade_effective_rate_next": None if curr_tagged is None else float(curr_tagged),
        "tagged_cascade_effective_rate_relative_change": tagged_rel,
        "net_high_effective_rate_prev": None if prev_net is None else float(prev_net),
        "net_high_effective_rate_next": None if curr_net is None else float(curr_net),
        "net_high_effective_rate_relative_change": net_rel,
        "main_line_changes": line_rel,
        "main_line_change_status": line_status,
        "undefined_relative_changes": undefined_relative_changes,
        "criteria": criteria,
        "all_defined": not undefined_relative_changes,
        "all_criteria_met": all(criteria.values()),
    }
