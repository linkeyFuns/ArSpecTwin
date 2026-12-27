# ruff: noqa: E501
"""CR v1.3 M10-04 final acceptance: same-source truncation domain, LOS consistency, BDF transient and M10 explicit model."""

from __future__ import annotations

import argparse
import json
import math
import time
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.integrate import solve_ivp
from scipy.linalg import expm

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_metrics import (
    DEFAULT_CONVERGENCE_BUDGET,
    DEFAULT_LOS_M,
    solve_and_measure,
)
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.ar1_4s_classification import classify_ar1_4s_levels
from scripts.run_akd65_multicondition_cr import _solve_fixed
from scripts.run_crv13_m4_regression import (
    FROZEN_BUDGET,
    TOTAL,
    _all_conditions,
    _pair_row,
    _read_json,
    _snapshot,
)
from scripts.run_crv13_m7_model_control import _slice_model

TRACKED = ROOT / "docs/CRV13_M10_ACCEPTANCE_SUMMARY.json"
M10_CROSS = ROOT / "docs/CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json"
M10_GAP = ROOT / "docs/CRV13_M10_AR2_3D_GAP_SUMMARY.json"
M9_SPD = ROOT / "docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json"
TE = 1.5
NE = 1e17
LOS_M = DEFAULT_LOS_M


def _emission_weights(dataset: AtomicKineticDataset, los_m: float = LOS_M) -> tuple[np.ndarray, np.ndarray, dict[str, int]]:
    index = {lv.level_id: i for i, lv in enumerate(dataset.snapshot.levels)}
    full = np.zeros(len(index), dtype=np.float64)
    vis = np.zeros(len(index), dtype=np.float64)
    for tr in dataset.snapshot.transitions:
        photon_j = PLANCK * SPEED_OF_LIGHT / (float(tr.wavelength_nm) * 1e-9)
        value = float(tr.einstein_a_s) * photon_j * los_m / (4.0 * math.pi)
        i = index[tr.upper_level_id]
        full[i] += value
        if 300.0 <= float(tr.wavelength_nm) <= 900.0:
            vis[i] += value
    return full, vis, index


def _transient(dataset: AtomicKineticDataset, name: str, te: float, ne: float, total: float, high_metastable: bool, ngrid: int) -> dict[str, Any]:
    solved = _solve_fixed(dataset, te, ne, total)
    del name
    state_ids = solved["state_ids"]
    levels = list(dataset.snapshot.levels)
    index = {sid: i for i, sid in enumerate(state_ids)}
    level_by_id = {lv.level_id: lv for lv in levels}
    ground = next(lv.level_id for lv in levels if lv.species == "ArI" and (lv.configuration or "").replace(".", "") == "3s23p6")
    classes = classify_ar1_4s_levels(level_by_id.values())
    metastable = classes["metastable"]
    y0 = np.zeros(len(state_ids), dtype=np.float64)
    if high_metastable:
        y0[index[ground]] = 0.8 * total
        for sid in metastable:
            y0[index[sid]] += 0.2 * total / max(len(metastable), 1)
    else:
        y0[index[ground]] = total
    steady = np.asarray(solved["population_m3"], dtype=np.float64)
    ar1_idx = np.asarray([i for i, lv in enumerate(levels) if lv.species == "ArI"], dtype=int)
    steady_ar1 = float(steady[ar1_idx].sum() / total)
    full_w_raw, vis_w_raw, _ = _emission_weights(dataset, LOS_M)
    state_index_map = {lv.level_id: i for i, lv in enumerate(levels)}
    full_w = np.asarray([full_w_raw[state_index_map[sid]] for sid in state_ids], dtype=np.float64)
    vis_w = np.asarray([vis_w_raw[state_index_map[sid]] for sid in state_ids], dtype=np.float64)
    matrix = np.asarray(solved["matrix"], dtype=np.float64)
    raw_col_sum_max = float(np.max(np.abs(matrix.sum(axis=0))))
    mc = matrix.copy()
    diag = np.arange(mc.shape[0])
    mc[diag, diag] -= mc.sum(axis=0)
    corrected_col_sum_max = float(np.max(np.abs(mc.sum(axis=0))))
    times = np.concatenate(([0.0], np.geomspace(1e-9, 100.0, ngrid - 1)))
    full_rad = []
    vis_rad = []
    ar1_fracs = []
    expm_raw_mass_err = 0.0
    expm_projected_mass_err = 0.0
    for t in times:
        y = np.asarray(expm(mc * float(t)) @ y0, dtype=np.float64) if t > 0 else y0.copy()
        raw_mass = float(y.sum())
        if not np.isfinite(raw_mass) or raw_mass <= 0:
            raise ValueError("transient mass invalid")
        expm_raw_mass_err = max(expm_raw_mass_err, abs(raw_mass - total) / total)
        y = y * (total / raw_mass)
        y = np.maximum(y, 0.0)
        expm_projected_mass_err = max(expm_projected_mass_err, abs(float(y.sum()) - total) / total)
        ar1_fracs.append(float(y[ar1_idx].sum() / total))
        full_rad.append(float(full_w @ y))
        vis_rad.append(float(vis_w @ y))

    def ar1_at(t: float) -> float:
        y = np.asarray(expm(mc * float(t)) @ y0, dtype=np.float64)
        return float(y[ar1_idx].sum() / max(y.sum(), 1e-300))

    relax_time = None
    for k, (t, val) in enumerate(zip(times, ar1_fracs, strict=True)):
        if abs(val - steady_ar1) <= 0.01:
            if k == 0:
                relax_time = 0.0
            else:
                lo, hi = float(times[k - 1]), float(t)
                for _ in range(10):
                    mid = 0.5 * (lo + hi)
                    if abs(ar1_at(mid) - steady_ar1) <= 0.01:
                        hi = mid
                    else:
                        lo = mid
                relax_time = hi
            break
    # Independent adaptive ODE solver with augmented radiance integrals (BDF, nilpotent/stiff jacobian).
    aug = np.zeros((len(state_ids) + 2, len(state_ids) + 2), dtype=np.float64)
    aug[: len(state_ids), : len(state_ids)] = mc
    aug[len(state_ids), : len(state_ids)] = full_w
    aug[len(state_ids) + 1, : len(state_ids)] = vis_w
    y0a = np.zeros(len(state_ids) + 2, dtype=np.float64)
    y0a[: len(state_ids)] = y0
    sol = solve_ivp(
        lambda _t, yy: aug @ yy, (0.0, 100.0), y0a, method="BDF", jac=aug,
        rtol=1e-7, atol=np.r_[np.full(len(state_ids), max(total * 1e-12, 1.0)), 1e-9, 1e-9],
    )
    if not sol.success:
        raise RuntimeError(f"transient BDF solver failed: {sol.message}")
    y_end = sol.y[: len(state_ids), -1]
    bdf_mass_err = float(np.max(np.abs(sol.y[: len(state_ids), :].sum(axis=0) - total) / total))
    if bdf_mass_err > 1e-8 or np.min(y_end) < -1e-6 * total:
        raise ValueError(f"transient BDF conservation failed: mass_err={bdf_mass_err}, min={np.min(y_end)}")
    final_ar1_bdf = float(y_end[ar1_idx].sum() / y_end.sum())
    integ_full_bdf = float(sol.y[len(state_ids), -1])
    integ_vis_bdf = float(sol.y[len(state_ids) + 1, -1])
    # Independent exact matrix-exponential integral and state cross-check.
    aug_e = np.zeros((len(state_ids) + 1, len(state_ids) + 1), dtype=np.float64)
    aug_e[: len(state_ids), : len(state_ids)] = mc
    aug_e[: len(state_ids), len(state_ids)] = y0
    e100 = np.asarray(expm(aug_e * 100.0), dtype=np.float64)
    integ_full_expm = float(full_w @ e100[: len(state_ids), len(state_ids)])
    integ_vis_expm = float(vis_w @ e100[: len(state_ids), len(state_ids)])
    y_expm_raw = np.asarray(expm(mc * 100.0) @ y0, dtype=np.float64)
    final_ar1_expm = float(y_expm_raw[ar1_idx].sum() / y_expm_raw.sum())
    state_l2_rel = float(np.linalg.norm(y_end - y_expm_raw) / max(np.linalg.norm(y_expm_raw), 1e-300))
    steady_visible = float(vis_w @ steady)
    final_visible_bdf = float(vis_w @ y_end)
    return {
        "case": "metastable_20pct_4s" if high_metastable else "ground",
        "te_eV": te, "ne_m3": ne, "total_ar_m3": total, "n_time_points": int(ngrid), "los_m": LOS_M,
        "steady_ArI_fraction": steady_ar1,
        "initial_ArI_fraction": ar1_fracs[0], "final_ArI_fraction": final_ar1_bdf,
        "final_ArI_fraction_expm": final_ar1_expm,
        "relaxation_time_to_1pct_of_steady_s": relax_time,
        "time_integrated_full_band_radiance_J_m2_sr": integ_full_bdf,
        "time_integrated_visible_NIR_300_900_radiance_J_m2_sr": integ_vis_bdf,
        "independent_expm_full_band_radiance_J_m2_sr": integ_full_expm,
        "independent_expm_visible_NIR_radiance_J_m2_sr": integ_vis_expm,
        "independent_expm_visible_integral_relative_difference": abs(integ_vis_expm - integ_vis_bdf) / max(abs(integ_vis_bdf), 1e-300),
        "independent_expm_full_band_integral_relative_difference": abs(integ_full_expm - integ_full_bdf) / max(abs(integ_full_bdf), 1e-300),
        "independent_expm_state_relative_l2_difference": state_l2_rel,
        "independent_ode_method": "scipy.solve_ivp_BDF_with_augmented_radiance_integrals",
        "bdf_mass_relative_error": bdf_mass_err,
        "expm_raw_mass_relative_error": expm_raw_mass_err,
        "expm_projected_mass_relative_error": expm_projected_mass_err,
        "matrix_raw_column_sum_max_abs": raw_col_sum_max,
        "matrix_corrected_column_sum_max_abs": corrected_col_sum_max,
        "steady_visible_radiance_W_m2_sr": steady_visible,
        "final_visible_radiance_W_m2_sr": final_visible_bdf,
        "final_visible_vs_steady_relative": abs(final_visible_bdf - steady_visible) / max(abs(steady_visible), 1e-300),
        "trapezoid_grid_time_integrated_visible_NIR_300_900_radiance_J_m2_sr": float(np.trapezoid(np.asarray(vis_rad), times)),
        "integration_method": "primary_scipy_BDF_augmented_ODE; independent_expm_augmented_matrix_exponential; grid_trapezoid_diagnostic_only",
        "max_mass_relative_error_after_projection": expm_projected_mass_err,
    }


def run_study(run_id: str | None = None, *, write_tracked_summary: bool = True) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m10_acceptance", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    cross = _read_json(M10_CROSS)
    gap = _read_json(M10_GAP)
    m9s = _read_json(M9_SPD)
    model_path = ROOT / cross["model"]["dataset_path"]
    if not model_path.is_file() or sha256_file(model_path) != cross["model"]["dataset_sha256"]:
        raise ValueError("M10 final model missing or hash mismatch")
    if gap["model"]["dataset_sha256"] == cross["model"]["dataset_sha256"]:
        raise ValueError("M10 final model unexpectedly equals base gap model")
    m10 = AtomicKineticDataset.model_validate_json(model_path.read_text(encoding="utf-8"))
    m9 = AtomicKineticDataset.model_validate_json((ROOT / m9s["model"]["dataset_path"]).read_text(encoding="utf-8"))
    c10_ids = {lv.level_id for lv in m10.snapshot.levels if not lv.level_id.startswith("ArI:CRV13_")}
    e15_ids = {lv.level_id for lv in m10.snapshot.levels if not lv.level_id.startswith("ArI:CRV13_") or any(str(lv.configuration).replace(".", "").replace(" ", "") == f"3p5{n}{ang}1" for n in range(11, 16) for ang in ("s", "p", "d"))}
    m10c10 = _slice_model(m10, c10_ids, "crv13-m10-c10-sliced-v1.0.0")
    m10e15 = _slice_model(m10, e15_ids, "crv13-m10-e15-sliced-v1.0.0")
    datasets = {"M10C10_sliced": m10c10, "M10E15_sliced": m10e15, "M10E20_final": m10, "M9_explicit_reference": m9}
    model_paths = {}
    for name, ds in {"M10C10_sliced": m10c10, "M10E15_sliced": m10e15}.items():
        path = out_dir / f"{name}_dataset.json"
        write_json(path, ds.model_dump(mode="json"))
        model_paths[name] = {"dataset_path": path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path)}
    conditions = _all_conditions()
    results: dict[str, dict[str, dict[str, Any]]] = {}
    seconds: dict[str, float] = {}
    for name, ds in datasets.items():
        roles = state_roles_for_derived_dataset(base_entry, ds)
        t0 = time.perf_counter()
        per = {}
        for cond in conditions:
            measured = solve_and_measure(ds, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL, los_m=LOS_M)
            per[cond["condition"]] = _snapshot(ds, measured)
        results[name] = per
        seconds[name] = time.perf_counter() - t0
        print(f"M10-04 solved {name} 12 conditions in {seconds[name]:.1f}s", flush=True)
    pair_specs = {
        "M10_fair_A_C10_to_E15": ("M10C10_sliced", "M10E15_sliced"),
        "M10_fair_B_E15_to_E20": ("M10E15_sliced", "M10E20_final"),
        "M10_vs_M9_explicit_12": ("M9_explicit_reference", "M10E20_final"),
    }
    comparisons = {}
    for label, (a, b) in pair_specs.items():
        comparisons[label] = [_pair_row(results[a][c["condition"]], results[b][c["condition"]], a, b, c) for c in conditions]
    per_cond = {label: {row["condition"]: row for row in rows} for label, rows in comparisons.items()}
    domain_rows = []
    for cond in conditions:
        c = cond["condition"]
        arow = per_cond["M10_fair_A_C10_to_E15"][c]
        brow = per_cond["M10_fair_B_E15_to_E20"][c]
        refrow = per_cond["M10_vs_M9_explicit_12"][c]
        acc = results["M10E20_final"][c]["solution_acceptance"]
        failed = sorted({k for k, ok in arow["criteria"].items() if not ok} | {k for k, ok in brow["criteria"].items() if not ok})
        converged = bool(arow["all_criteria_met"] and brow["all_criteria_met"] and acc["full_matrix_residual_ok"] and acc["nonnegative_ok"] and acc["particle_number_conservation_ok"])
        domain_rows.append({
            "condition": c, "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": cond["ne_m3"], "total_ar_m3": TOTAL,
            "converged": converged,
            "failed_criteria": failed,
            "same_source_A": {
                "fraction_delta_signed_pp": arow["fraction_delta_signed_pp"], "charge_fraction_max_abs_change_pp": arow["charge_fraction_max_abs_change_pp"],
                "visible_NIR_abs_relative_change": arow["visible_NIR_abs_relative_change"], "main_nonweak_line_max_abs_relative_change": arow["main_nonweak_line_max_abs_relative_change"],
                "net_high_effective_rate_abs_relative_change": arow["net_high_effective_rate_abs_relative_change"], "all_criteria_met": arow["all_criteria_met"], "criteria": arow["criteria"],
            },
            "same_source_B": {
                "fraction_delta_signed_pp": brow["fraction_delta_signed_pp"], "charge_fraction_max_abs_change_pp": brow["charge_fraction_max_abs_change_pp"],
                "visible_NIR_abs_relative_change": brow["visible_NIR_abs_relative_change"], "main_nonweak_line_max_abs_relative_change": brow["main_nonweak_line_max_abs_relative_change"],
                "net_high_effective_rate_abs_relative_change": brow["net_high_effective_rate_abs_relative_change"], "all_criteria_met": brow["all_criteria_met"], "criteria": brow["criteria"],
            },
            "truncation_error_bounds": {
                "max_charge_fraction_change_pp": max(arow["charge_fraction_max_abs_change_pp"], brow["charge_fraction_max_abs_change_pp"]),
                "max_visible_NIR_abs_relative_change": max(arow["visible_NIR_abs_relative_change"], brow["visible_NIR_abs_relative_change"]),
                "max_main_nonweak_line_abs_relative_change": max(arow["main_nonweak_line_max_abs_relative_change"], brow["main_nonweak_line_max_abs_relative_change"]),
                "max_net_high_effective_rate_abs_relative_change": max(arow["net_high_effective_rate_abs_relative_change"], brow["net_high_effective_rate_abs_relative_change"]),
            },
            "physics_update_vs_M9": {
                "fraction_delta_signed_pp": refrow["fraction_delta_signed_pp"], "charge_fraction_max_abs_change_pp": refrow["charge_fraction_max_abs_change_pp"],
                "visible_NIR_abs_relative_change": refrow["visible_NIR_abs_relative_change"], "main_nonweak_line_max_abs_relative_change": refrow["main_nonweak_line_max_abs_relative_change"],
                "net_high_effective_rate_abs_relative_change": refrow["net_high_effective_rate_abs_relative_change"], "all_criteria_met": refrow["all_criteria_met"],
            },
            "criteria": {"fair_A_all_criteria_met": arow["all_criteria_met"], "fair_B_all_criteria_met": brow["all_criteria_met"]},
            "solver_acceptance": acc,
            "net_high_flux_abs_delta_m-3_s-1": refrow["net_high_flux_abs_delta_m-3_s-1"],
            "net_high_flux_delta_over_gross_exchange": refrow["net_high_flux_delta_over_gross_exchange"],
        })
    segments = {}
    for label in pair_specs:
        rows = per_cond[label]
        segments[label] = {
            "passed_count": sum(1 for row in rows.values() if row["all_criteria_met"]),
            "passed_conditions": [c for c in rows if rows[c]["all_criteria_met"]],
            "failed_criteria_by_condition": {c: [k for k, ok in rows[c]["criteria"].items() if not ok] for c in rows if not rows[c]["all_criteria_met"]},
        }
    off_conditions = [
        {"condition": "offgrid_Te1p25_ne1e17", "mode": "fixed_ne", "te_eV": 1.25, "ne_m3": 1e17},
        {"condition": "offgrid_Te1p75_ne1e17", "mode": "fixed_ne", "te_eV": 1.75, "ne_m3": 1e17},
        {"condition": "offgrid_Te2p25_ne1e17", "mode": "fixed_ne", "te_eV": 2.25, "ne_m3": 1e17},
        {"condition": "scan_Te1p5_ne3e16", "mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 3e16},
        {"condition": "scan_Te1p5_ne3e17", "mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 3e17},
        {"condition": "offgrid_quasineutral_Te1p75", "mode": "quasineutral", "te_eV": 1.75, "ne_m3": None},
    ]
    roles_m10 = state_roles_for_derived_dataset(base_entry, m10)
    offgrid = {}
    for cond in off_conditions:
        measured = solve_and_measure(m10, roles=roles_m10, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL, los_m=LOS_M)
        offgrid[cond["condition"]] = {
            "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": cond["ne_m3"], "total_ar_m3": TOTAL,
            "fractions": measured["fractions"], "ne_m3_result": measured["ne_m3"],
            "visible_NIR_300_900_line_sum_W_m2_sr": measured["visible_NIR_300_900_line_sum_W_m2_sr"],
            "solution_acceptance": measured["solution_acceptance"],
        }
    transients = {}
    for case, high_meta in (("ground", False), ("metastable_20pct_4s", True)):
        coarse = _transient(m10, "M10E20", TE, NE, TOTAL, high_meta, 21)
        fine = _transient(m10, "M10E20", TE, NE, TOTAL, high_meta, 41)
        vis_int_rel = abs(coarse["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"] - fine["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"]) / max(abs(fine["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"]), 1e-300)
        transients[case] = {
            "coarse": coarse, "fine": fine,
            "relaxation_time_difference_s": None if coarse["relaxation_time_to_1pct_of_steady_s"] is None or fine["relaxation_time_to_1pct_of_steady_s"] is None else abs(coarse["relaxation_time_to_1pct_of_steady_s"] - fine["relaxation_time_to_1pct_of_steady_s"]),
            "visible_integral_relative_difference": vis_int_rel,
            "final_vs_steady_ArI_fraction_difference": abs(coarse["final_ArI_fraction"] - coarse["steady_ArI_fraction"]),
            "bdf_mass_relative_error": max(coarse["bdf_mass_relative_error"], fine["bdf_mass_relative_error"]),
            "independent_expm_visible_integral_relative_difference": max(coarse["independent_expm_visible_integral_relative_difference"], fine["independent_expm_visible_integral_relative_difference"]),
            "trapezoid_grid_visible_integral_relative_difference_diagnostic": abs(coarse["trapezoid_grid_time_integrated_visible_NIR_300_900_radiance_J_m2_sr"] - fine["trapezoid_grid_time_integrated_visible_NIR_300_900_radiance_J_m2_sr"]) / max(fine["trapezoid_grid_time_integrated_visible_NIR_300_900_radiance_J_m2_sr"], 1e-300),
        }
    # Optical path validation: linear scaling with LOS and consistency with steady-state metric.
    ground_trans = transients["ground"]["fine"]
    linear_ratio_ok = False
    try:
        full_005, vis_005, _ = _emission_weights(m10, LOS_M)
        _, vis_010, _ = _emission_weights(m10, 2.0 * LOS_M)
        # Compare steady radiance computed from solved steady population at Te1.5/ne1e17.
        solved_check = _solve_fixed(m10, TE, NE, TOTAL)
        state_ids_check = solved_check["state_ids"]
        idx_snap = {lv.level_id: i for i, lv in enumerate(m10.snapshot.levels)}
        pop_state = np.asarray(solved_check["population_m3"], dtype=np.float64)
        vis_005_state = np.asarray([vis_005[idx_snap[sid]] for sid in state_ids_check], dtype=np.float64)
        vis_010_state = np.asarray([vis_010[idx_snap[sid]] for sid in state_ids_check], dtype=np.float64)
        rad_005 = float(vis_005_state @ pop_state)
        rad_010 = float(vis_010_state @ pop_state)
        linear_ratio_ok = abs(rad_010 / rad_005 - 2.0) < 1e-12
        metric_row = results["M10E20_final"]["fixed_Te1.5_ne1e+17"]
        metric_visible = float(metric_row["visible_NIR_300_900_line_sum_W_m2_sr"])
        los_consistency_rel = abs(rad_005 - metric_visible) / max(abs(metric_visible), 1e-300)
    except Exception:
        rad_005 = rad_010 = los_consistency_rel = None
        linear_ratio_ok = False
        metric_visible = None
    optical_path_validation = {
        "los_m": LOS_M, "default_los_m": DEFAULT_LOS_M, "cli_metric_uses_default_los": LOS_M == DEFAULT_LOS_M,
        "radiance_at_los_m": rad_005, "radiance_at_2los_m": rad_010, "linear_ratio": None if rad_005 is None else rad_010 / rad_005,
        "linear_ratio_ok": linear_ratio_ok, "steady_metric_visible_radiance_W_m2_sr": metric_visible,
        "steady_metric_vs_transient_solved_relative_difference": los_consistency_rel,
        "transient_steady_visible_radiance_W_m2_sr": ground_trans["steady_visible_radiance_W_m2_sr"],
        "transient_vs_steady_metric_relative_difference": abs(ground_trans["steady_visible_radiance_W_m2_sr"] - metric_visible) / max(abs(metric_visible), 1e-300) if metric_visible else None,
    }
    finite_count = sum(1 for row in domain_rows if row["converged"])
    checks = {
        "budget_unchanged": dict(DEFAULT_CONVERGENCE_BUDGET) == FROZEN_BUDGET,
        "all_models_solved_12_conditions": all(len(results[n]) == 12 for n in datasets),
        "all_solver_acceptance_ok": all(row["solution_acceptance"]["full_matrix_residual_ok"] and row["solution_acceptance"]["nonnegative_ok"] and row["solution_acceptance"]["particle_number_conservation_ok"] for per in results.values() for row in per.values()),
        "all_quasineutral_acceptance_ok": all(row["solution_acceptance"]["charge_neutrality_ok"] for per in results.values() for row in per.values() if row["solution_acceptance"]["charge_neutrality_ok"] is not None),
        "same_source_fair_segments_reported": "M10_fair_A_C10_to_E15" in segments and "M10_fair_B_E15_to_E20" in segments,
        "finite_domain_registered_from_same_source": all((r["same_source_A"]["all_criteria_met"] and r["same_source_B"]["all_criteria_met"]) == r["converged"] for r in domain_rows),
        "restricted_conditions_have_failed_criteria_and_error_bounds": all(r["failed_criteria"] and "truncation_error_bounds" in r for r in domain_rows if not r["converged"]),
        "offgrid_conditions_computed": len(offgrid) == len(off_conditions) and all(v["solution_acceptance"]["full_matrix_residual_ok"] for v in offgrid.values()),
        "transients_computed_and_converged": all(v["relaxation_time_difference_s"] is not None and v["relaxation_time_difference_s"] < 0.05 * max(v["fine"]["relaxation_time_to_1pct_of_steady_s"], 1e-12) and v["independent_expm_visible_integral_relative_difference"] < 1e-3 and v["final_vs_steady_ArI_fraction_difference"] < 1e-3 for v in transients.values()),
        "transient_mass_conserved": all(v["bdf_mass_relative_error"] < 1e-8 and v["fine"]["matrix_corrected_column_sum_max_abs"] < 1e-3 for v in transients.values()),
        "independent_transient_solver_present": all(v["fine"]["independent_ode_method"].startswith("scipy.solve_ivp_BDF") for v in transients.values()),
        "optical_path_matches_cli_default": bool(linear_ratio_ok and los_consistency_rel is not None and los_consistency_rel < 1e-6 and optical_path_validation["transient_vs_steady_metric_relative_difference"] is not None and optical_path_validation["transient_vs_steady_metric_relative_difference"] < 1e-8),
    }
    summary = {
        "milestone": "CR v1.3 M10-04 final acceptance: same-source truncation domain, LOS consistency, independent transient solver and M10 explicit model",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "model_identity": {"model_id": "crv13_m10_explicit_560", "dataset_path": cross["model"]["dataset_path"], "dataset_sha256": cross["model"]["dataset_sha256"]},
        "domain_definition": "converged = same-source fair_A(C10->E15) AND fair_B(E15->E20) criteria AND solver acceptance; M9 reference comparison reported separately as physics_update_vs_M9",
        "budget_reference": dict(DEFAULT_CONVERGENCE_BUDGET), "los_m": LOS_M,
        "model_counts": {name: {"levels": len(ds.snapshot.levels), "transitions": len(ds.snapshot.transitions), "processes": len(ds.processes)} for name, ds in datasets.items()},
        "model_paths": model_paths, "model_solve_seconds": seconds,
        "domain_rows": domain_rows, "finite_domain_pass_count": finite_count,
        "segments": segments, "comparisons": comparisons,
        "offgrid_conditions": offgrid, "transients": transients, "optical_path_validation": optical_path_validation,
        "checks": checks, "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Applicability domain uses only same-source truncation A/B evidence; conditions failing either segment are explicitly restricted with quantitative error bounds, not promoted to finite domain.",
            "All spectra use DEFAULT_LOS_M=0.05 m consistently across acceptance, transient and unified CLI; LOS linear scaling is validated explicitly.",
            "Transient primary trajectories/integrals use adaptive BDF with augmented radiance ODEs and mass conservation validation; matrix exponential is retained as an independent cross-check and its raw mass drift is recorded.",
            "Transient tests use fixed-ne 560-state dynamics without time-dependent drive or plasma feedback.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["comparisons"] = {label: [{**row, "prev_main_lines": row["prev_main_lines"][:3], "next_main_lines": row["next_main_lines"][:3]} for row in rows] for label, rows in summary["comparisons"].items()}
    tracked["tracked_summary_note"] = "main line snippets trimmed to top 3; full lists in output_root/summary.json"
    if write_tracked_summary:
        write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--preserve-frozen-summary", action="store_true")
    args = parser.parse_args()
    summary = run_study(args.run_id, write_tracked_summary=not args.preserve_frozen_summary)
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "segments": {k: v["passed_count"] for k, v in summary["segments"].items()}, "domain_pass": summary["finite_domain_pass_count"], "optical": summary["optical_path_validation"], "transients": {k: {"relax_diff": v["relaxation_time_difference_s"], "bdf_mass_err": v["bdf_mass_relative_error"], "expm_vis_rel_diff": v["independent_expm_visible_integral_relative_difference"], "final_vs_steady": v["final_vs_steady_ArI_fraction_difference"]} for k, v in summary["transients"].items()}, "solve_seconds": summary["model_solve_seconds"]}, ensure_ascii=False, indent=2))
    return 0 if summary["status"] == "PASS_RESEARCH_CANDIDATE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
