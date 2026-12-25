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
from arspectwin.spectra.cr_observables import (
    band_radiance_sum,
    key_line_radiances,
    thin_line_radiances,
)

DEFAULT_LOS_M = 0.05


def _rate_at(process: Any, te_eV: float) -> float:
    values = process.values_si()
    if len(process.grid_eV) == 1:
        return float(values[0])
    return float(np.interp(te_eV, np.asarray(process.grid_eV, dtype=np.float64), np.asarray(values, dtype=np.float64)))


def compute_cr_metrics(
    dataset: AtomicKineticDataset,
    solved: Mapping[str, Any],
    roles: Mapping[str, StateRole],
    *,
    los_m: float = DEFAULT_LOS_M,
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
    rr_by_state: dict[str, float] = defaultdict(float)
    rr_by_state_parent: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for process in dataset.processes:
        coeff = _rate_at(process, te)
        rate_s = coeff * (ne * ne if (process.kind == "recombination" and process.recombination_mechanism == "three_body") else ne)
        f = rate_s * float(populations[idx[process.from_level_id]])
        frm, to = process.from_level_id, process.to_level_id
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
    key_lines = key_line_radiances(dataset, line_radiance_map)
    max_vis = max(visible.values()) if visible else 0.0
    main_lines: list[dict[str, Any]] = [
        {"transition_id": tid, "radiance_W_m2_sr": float(rad)}
        for tid, rad in visible.items() if rad >= max_vis * 0.01
    ]
    main_lines.sort(key=lambda row: -float(row["radiance_W_m2_sr"]))
    main_lines = main_lines[:10]
    survival: dict[str, Any] = {}
    if high_idx and sum(rr_by_state.values()) > 0:
        q_matrix = matrix[np.ix_(high_idx, high_idx)]
        for label, state_flux in (
            ("total", rr_by_state),
            ("parent_T01", rr_by_state_parent.get("ArII:T01", {})),
            ("parent_T02", rr_by_state_parent.get("ArII:T02", {})),
        ):
            source = np.asarray([float(state_flux.get(ids[hi], 0.0)) for hi in high_idx], dtype=np.float64)
            total_f = float(source.sum())
            if total_f <= 0:
                survival[label] = {"tagged_rr_inflow_flux_m-3_s-1": 0.0, "survival_probability": None, "ionization_loss_probability": None, "balance_residual": None}
                continue
            try:
                response = np.linalg.solve(-q_matrix, source)
            except np.linalg.LinAlgError:
                response = np.linalg.lstsq(-q_matrix, source, rcond=None)[0]
            p_low = float(np.sum(np.asarray(matrix[np.ix_(low_idx, high_idx)], dtype=np.float64) @ response) / total_f)
            p_ion = float(np.sum(np.asarray(matrix[np.ix_(ar2_idx, high_idx)], dtype=np.float64) @ response) / total_f)
            n_ar2 = float(sum(float(populations[i]) for i in ar2_idx))
            survival[label] = {
                "tagged_rr_inflow_flux_m-3_s-1": total_f,
                "tagged_low_success_flux_m-3_s-1": p_low * total_f,
                "survival_probability": p_low,
                "ionization_loss_probability": p_ion,
                "balance_residual": p_low + p_ion - 1.0,
                "tagged_cascade_effective_recomb_k_m3_s": (p_low * total_f) / max(ne * n_ar2, 1e-300),
            }
    n_ar2 = float(sum(float(populations[i]) for i in ar2_idx))
    net_high_flux = flux["RR_to_high"] + flux["TBR_to_high"] - flux["high_reionization_to_ArII"]
    fractions = {sp: float(sum(float(populations[i]) for i, lv in enumerate(levels) if lv.species == sp) / total) for sp in ("ArI", "ArII", "ArIII")}
    return {
        "mode": solved.get("mode"), "te_eV": te, "ne_m3": ne, "total_ar_m3": total, "fractions": fractions,
        "relative_residual": float(solved["relative_residual"]), "finite_nonnegative": bool(solved["finite_nonnegative"]),
        "total_density_relative_error": abs(float(populations.sum()) - total) / total,
        "charge_neutrality_relative_error": solved.get("charge_neutrality_relative_error"),
        "solver_path": solved.get("solver_path"),
        "channel_fluxes_m-3_s-1": dict(flux),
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
        "visible_NIR_300_900_line_sum_W_m2_sr": visible_sum,
        "full_band_line_sum_W_m2_sr": full_sum,
        "key_lines_W_m2_sr": key_lines,
        "key_ratio_ArII_480p74_over_434p93": key_lines["ArII_480p74"] / max(key_lines["ArII_434p93"], 1e-300),
        "key_ratio_ArI_811p75_over_750p59": key_lines["ArI_811p75"] / max(key_lines["ArI_750p59"], 1e-300),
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
) -> dict[str, Any]:
    role_map = roles if all(isinstance(v, StateRole) for v in roles.values()) else role_map_from_manifest(dataset, roles)
    solved = solve_cr_condition(dataset, mode=mode, te_eV=te_eV, total_ar_m3=total_ar_m3, ne_m3=ne_m3)
    return compute_cr_metrics(dataset, solved, role_map, los_m=los_m)


DEFAULT_CONVERGENCE_BUDGET: dict[str, float] = {
    "charge_fraction_max_change_pp": 2.0,
    "visible_NIR_radiance_relative_change": 0.10,
    "main_nonweak_line_relative_change": 0.10,
    "key_line_ratio_relative_change": 0.10,
    "high_state_effective_rate_relative_change": 0.10,
}


def _rel(previous: float, current: float) -> float:
    return abs(float(current) - float(previous)) / max(abs(float(previous)), 1e-300)


def compare_cr_metrics(
    previous: Mapping[str, Any],
    current: Mapping[str, Any],
    *,
    budget: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Compare two CR metric snapshots against the fixed research convergence budget."""
    limits = {**DEFAULT_CONVERGENCE_BUDGET, **dict(budget or {})}
    fraction_changes = {
        sp: float(current["fractions"][sp]) - float(previous["fractions"][sp])
        for sp in ("ArI", "ArII", "ArIII")
    }
    max_pp = 100.0 * max(abs(value) for value in fraction_changes.values())
    vis_rel = _rel(previous["visible_NIR_300_900_line_sum_W_m2_sr"], current["visible_NIR_300_900_line_sum_W_m2_sr"])
    prev_visible = previous.get("visible_line_radiances_W_m2_sr", {})
    curr_visible = current.get("visible_line_radiances_W_m2_sr", {})
    line_ids = sorted(
        {row["transition_id"] for row in previous.get("main_lines", [])}
        | {row["transition_id"] for row in current.get("main_lines", [])}
    )
    line_rel = {tid: _rel(prev_visible.get(tid, 0.0), curr_visible.get(tid, 0.0)) for tid in line_ids}
    max_line_rel = max(line_rel.values()) if line_rel else 0.0
    ratio_keys = ("key_ratio_ArII_480p74_over_434p93", "key_ratio_ArI_811p75_over_750p59")
    ratio_rel = {key: _rel(previous[key], current[key]) for key in ratio_keys}
    max_ratio_rel = max(ratio_rel.values())
    tagged_key = "total"
    prev_survival = previous.get("tagged_RR_cascade_survival", {}).get(tagged_key, {})
    curr_survival = current.get("tagged_RR_cascade_survival", {}).get(tagged_key, {})
    prev_tagged = float(prev_survival.get("tagged_cascade_effective_recomb_k_m3_s") or 0.0)
    curr_tagged = float(curr_survival.get("tagged_cascade_effective_recomb_k_m3_s") or 0.0)
    tagged_rel = _rel(prev_tagged, curr_tagged)
    prev_net = float(previous["gross_and_net_diagnostics"]["net_high_effective_recomb_k_m3_s"])
    curr_net = float(current["gross_and_net_diagnostics"]["net_high_effective_recomb_k_m3_s"])
    net_rel = _rel(prev_net, curr_net)
    criteria = {
        "charge_fraction_max_change_pp_le_2": max_pp <= limits["charge_fraction_max_change_pp"],
        "visible_NIR_radiance_relative_change_le_10pct": vis_rel <= limits["visible_NIR_radiance_relative_change"],
        "main_nonweak_line_change_le_10pct": max_line_rel <= limits["main_nonweak_line_relative_change"],
        "key_line_ratio_change_le_10pct": max_ratio_rel <= limits["key_line_ratio_relative_change"],
        "tagged_cascade_effective_rate_change_le_10pct": tagged_rel <= limits["high_state_effective_rate_relative_change"],
        "net_high_effective_rate_change_le_10pct": net_rel <= limits["high_state_effective_rate_relative_change"],
    }
    return {
        "fraction_delta": fraction_changes,
        "charge_fraction_max_change_pp": max_pp,
        "visible_NIR_relative_change": vis_rel,
        "main_nonweak_line_max_relative_change": max_line_rel,
        "key_line_ratio_relative_changes": ratio_rel,
        "tagged_cascade_effective_rate_prev": prev_tagged,
        "tagged_cascade_effective_rate_next": curr_tagged,
        "tagged_cascade_effective_rate_relative_change": tagged_rel,
        "net_high_effective_rate_prev": prev_net,
        "net_high_effective_rate_next": curr_net,
        "net_high_effective_rate_relative_change": net_rel,
        "main_line_changes": line_rel,
        "criteria": criteria,
        "all_criteria_met": all(criteria.values()),
    }
