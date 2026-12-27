# ruff: noqa: E501
"""CR v1.3 M9-04 acceptance: unified M9 explicit model, slices, 12 conditions, off-grid scans, transients and spectra."""

from __future__ import annotations

import argparse
import json
import math
import time
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.linalg import expm

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_metrics import (
    DEFAULT_CONVERGENCE_BUDGET,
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

TRACKED = ROOT / "docs/CRV13_M9_ACCEPTANCE_SUMMARY.json"
M9_ION = ROOT / "docs/CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json"
M9_SPD = ROOT / "docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json"
M8_ION = ROOT / "docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json"
TE = 1.5
NE = 1e17
LOS_M = 1.0


def _emission_weights(dataset: AtomicKineticDataset) -> tuple[np.ndarray, np.ndarray, dict[str, int]]:
    index = {lv.level_id: i for i, lv in enumerate(dataset.snapshot.levels)}
    full = np.zeros(len(index), dtype=np.float64)
    vis = np.zeros(len(index), dtype=np.float64)
    for tr in dataset.snapshot.transitions:
        photon_j = PLANCK * SPEED_OF_LIGHT / (float(tr.wavelength_nm) * 1e-9)
        value = float(tr.einstein_a_s) * photon_j * LOS_M / (4.0 * math.pi)
        i = index[tr.upper_level_id]
        full[i] += value
        if 300.0 <= float(tr.wavelength_nm) <= 900.0:
            vis[i] += value
    return full, vis, index


def _transient(dataset: AtomicKineticDataset, name: str, te: float, ne: float, total: float, high_metastable: bool, ngrid: int) -> dict[str, Any]:
    solved = _solve_fixed(dataset, te, ne, total)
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
    full_w, vis_w, _ = _emission_weights(dataset)
    times = np.concatenate(([0.0], np.geomspace(1e-9, 100.0, ngrid - 1)))
    full_rad = []
    vis_rad = []
    ar1_fracs = []
    mass_err = 0.0
    for t in times:
        y = np.asarray(expm(solved["matrix"] * float(t)) @ y0, dtype=np.float64) if t > 0 else y0.copy()
        raw_mass = float(y.sum())
        if not np.isfinite(raw_mass) or raw_mass <= 0:
            raise ValueError("transient mass invalid")
        mass_err = max(mass_err, abs(raw_mass - total) / total)
        y *= total / raw_mass
        y = np.maximum(y, 0.0)
        ar1_fracs.append(float(y[ar1_idx].sum() / total))
        full_rad.append(float(full_w @ y))
        vis_rad.append(float(vis_w @ y))

    def ar1_at(t: float) -> float:
        y = np.asarray(expm(solved["matrix"] * float(t)) @ y0, dtype=np.float64)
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

    def _exact_integral(weight: np.ndarray, t_end: float) -> float:
        n_state = int(solved["matrix"].shape[0])
        aug = np.zeros((n_state + 1, n_state + 1), dtype=np.float64)
        aug[:n_state, :n_state] = solved["matrix"]
        aug[:n_state, n_state] = y0
        e = np.asarray(expm(aug * float(t_end)), dtype=np.float64)
        return float(weight @ e[:n_state, n_state])

    return {
        "case": "metastable_20pct_4s" if high_metastable else "ground",
        "te_eV": te, "ne_m3": ne, "total_ar_m3": total, "n_time_points": int(ngrid),
        "steady_ArI_fraction": steady_ar1,
        "initial_ArI_fraction": ar1_fracs[0], "final_ArI_fraction": ar1_fracs[-1],
        "relaxation_time_to_1pct_of_steady_s": relax_time,
        "time_integrated_full_band_radiance_J_m2_sr": _exact_integral(full_w, 100.0),
        "time_integrated_visible_NIR_300_900_radiance_J_m2_sr": _exact_integral(vis_w, 100.0),
        "trapezoid_grid_time_integrated_visible_NIR_300_900_radiance_J_m2_sr": float(np.trapezoid(np.asarray(vis_rad), times)),
        "integration_method": "exact_augmented_matrix_exponential_over_0_to_100s; grid_trapezoid_retained_as_diagnostic_only",
        "max_mass_relative_error_after_projection": mass_err,
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m9_acceptance", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m9s = _read_json(M9_SPD)
    m8s = _read_json(M8_ION)
    m9e20 = AtomicKineticDataset.model_validate_json((ROOT / m9s["model"]["dataset_path"]).read_text(encoding="utf-8"))
    m8e20 = AtomicKineticDataset.model_validate_json((ROOT / m8s["model"]["dataset_path"]).read_text(encoding="utf-8"))
    c10_ids = {lv.level_id for lv in m9e20.snapshot.levels if not lv.level_id.startswith("ArI:CRV13_")}
    e15_ids = {lv.level_id for lv in m9e20.snapshot.levels if not lv.level_id.startswith("ArI:CRV13_") or any(str(lv.configuration).replace(".", "").replace(" ", "") == f"3p5{n}{ang}1" for n in range(11, 16) for ang in ("s", "p", "d"))}
    m9c10 = _slice_model(m9e20, c10_ids, "crv13-m9-c10-sliced-v1.0.0")
    m9e15 = _slice_model(m9e20, e15_ids, "crv13-m9-e15-sliced-v1.0.0")
    datasets = {"M9C10_sliced": m9c10, "M9E15_sliced": m9e15, "M9E20_unified_explicit": m9e20, "M8E20_fac_ar2_ionization": m8e20}
    model_paths = {}
    for name, ds in {"M9C10_sliced": m9c10, "M9E15_sliced": m9e15}.items():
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
            measured = solve_and_measure(ds, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL)
            per[cond["condition"]] = _snapshot(ds, measured)
        results[name] = per
        seconds[name] = time.perf_counter() - t0
        print(f"M9-04 solved {name} 12 conditions in {seconds[name]:.1f}s", flush=True)
    pair_specs = {
        "M9_vs_M8_explicit_12": ("M8E20_fac_ar2_ionization", "M9E20_unified_explicit"),
        "M9_fair_A_C10_to_E15": ("M9C10_sliced", "M9E15_sliced"),
        "M9_fair_B_E15_to_E20": ("M9E15_sliced", "M9E20_unified_explicit"),
    }
    comparisons = {}
    for label, (a, b) in pair_specs.items():
        comparisons[label] = [_pair_row(results[a][c["condition"]], results[b][c["condition"]], a, b, c) for c in conditions]
    per_cond = {label: {row["condition"]: row for row in rows} for label, rows in comparisons.items()}
    domain_rows = []
    for cond in conditions:
        c = cond["condition"]
        row = per_cond["M9_vs_M8_explicit_12"][c]
        acc = results["M9E20_unified_explicit"][c]["solution_acceptance"]
        converged = bool(row["all_criteria_met"] and acc["full_matrix_residual_ok"] and acc["nonnegative_ok"] and acc["particle_number_conservation_ok"])
        domain_rows.append({
            "condition": c, "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": cond["ne_m3"], "total_ar_m3": TOTAL,
            "converged": converged,
            "fraction_delta_signed_pp": row["fraction_delta_signed_pp"],
            "charge_fraction_max_abs_change_pp": row["charge_fraction_max_abs_change_pp"],
            "visible_NIR_abs_relative_change": row["visible_NIR_abs_relative_change"],
            "main_nonweak_line_max_abs_relative_change": row["main_nonweak_line_max_abs_relative_change"],
            "net_high_effective_rate_abs_relative_change": row["net_high_effective_rate_abs_relative_change"],
            "net_high_flux_delta_over_gross_exchange": row["net_high_flux_delta_over_gross_exchange"],
            "criteria": row["criteria"], "solver_acceptance": acc,
        })
    segments = {}
    for label in ("M9_fair_A_C10_to_E15", "M9_fair_B_E15_to_E20", "M9_vs_M8_explicit_12"):
        rows = per_cond[label]
        segments[label] = {
            "passed_count": sum(1 for row in rows.values() if row["all_criteria_met"]),
            "passed_conditions": [c for c in rows if rows[c]["all_criteria_met"]],
            "failed_criteria_by_condition": {c: [k for k, ok in rows[c]["criteria"].items() if not ok] for c in rows if not rows[c]["all_criteria_met"]},
        }
    # Off-grid scans
    off_conditions = [
        {"condition": "offgrid_Te1p25_ne1e17", "mode": "fixed_ne", "te_eV": 1.25, "ne_m3": 1e17},
        {"condition": "offgrid_Te1p75_ne1e17", "mode": "fixed_ne", "te_eV": 1.75, "ne_m3": 1e17},
        {"condition": "offgrid_Te2p25_ne1e17", "mode": "fixed_ne", "te_eV": 2.25, "ne_m3": 1e17},
        {"condition": "scan_Te1p5_ne3e16", "mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 3e16},
        {"condition": "scan_Te1p5_ne3e17", "mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 3e17},
        {"condition": "offgrid_quasineutral_Te1p75", "mode": "quasineutral", "te_eV": 1.75, "ne_m3": None},
    ]
    roles_m9 = state_roles_for_derived_dataset(base_entry, m9e20)
    offgrid = {}
    for cond in off_conditions:
        measured = solve_and_measure(m9e20, roles=roles_m9, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL)
        offgrid[cond["condition"]] = {
            "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": cond["ne_m3"], "total_ar_m3": TOTAL,
            "fractions": measured["fractions"], "ne_m3_result": measured["ne_m3"],
            "visible_NIR_300_900_line_sum_W_m2_sr": measured["visible_NIR_300_900_line_sum_W_m2_sr"],
            "solution_acceptance": measured["solution_acceptance"],
        }
    # Transients at Te1.5 ne1e17
    transients = {}
    for case, high_meta in (("ground", False), ("metastable_20pct_4s", True)):
        coarse = _transient(m9e20, "M9E20", TE, NE, TOTAL, high_meta, 21)
        fine = _transient(m9e20, "M9E20", TE, NE, TOTAL, high_meta, 41)
        transients[case] = {
            "coarse": coarse, "fine": fine,
            "relaxation_time_difference_s": None if coarse["relaxation_time_to_1pct_of_steady_s"] is None or fine["relaxation_time_to_1pct_of_steady_s"] is None else abs(coarse["relaxation_time_to_1pct_of_steady_s"] - fine["relaxation_time_to_1pct_of_steady_s"]),
            "visible_integral_relative_difference": abs(coarse["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"] - fine["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"]) / max(fine["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"], 1e-300),
            "final_vs_steady_ArI_fraction_difference": abs(coarse["final_ArI_fraction"] - coarse["steady_ArI_fraction"]),
            "trapezoid_grid_visible_integral_relative_difference_diagnostic": abs(coarse["trapezoid_grid_time_integrated_visible_NIR_300_900_radiance_J_m2_sr"] - fine["trapezoid_grid_time_integrated_visible_NIR_300_900_radiance_J_m2_sr"]) / max(fine["trapezoid_grid_time_integrated_visible_NIR_300_900_radiance_J_m2_sr"], 1e-300),
        }
    checks = {
        "budget_unchanged": dict(DEFAULT_CONVERGENCE_BUDGET) == FROZEN_BUDGET,
        "all_models_solved_12_conditions": all(len(results[n]) == 12 for n in datasets),
        "all_solver_acceptance_ok": all(row["solution_acceptance"]["full_matrix_residual_ok"] and row["solution_acceptance"]["nonnegative_ok"] and row["solution_acceptance"]["particle_number_conservation_ok"] for per in results.values() for row in per.values()),
        "all_quasineutral_acceptance_ok": all(row["solution_acceptance"]["charge_neutrality_ok"] for per in results.values() for row in per.values() if row["solution_acceptance"]["charge_neutrality_ok"] is not None),
        "two_fair_segments_reported": "M9_fair_A_C10_to_E15" in segments and "M9_fair_B_E15_to_E20" in segments,
        "offgrid_conditions_computed": len(offgrid) == len(off_conditions) and all(v["solution_acceptance"]["full_matrix_residual_ok"] for v in offgrid.values()),
        "transients_computed_and_converged": all(v["relaxation_time_difference_s"] is not None and v["relaxation_time_difference_s"] < 0.05 * max(v["fine"]["relaxation_time_to_1pct_of_steady_s"], 1e-12) and v["visible_integral_relative_difference"] < 1e-3 for v in transients.values()),
        "final_steady_consistency": all(v["final_vs_steady_ArI_fraction_difference"] < 1e-3 for v in transients.values()),
    }
    summary = {
        "milestone": "CR v1.3 M9-04 unified M9 explicit acceptance: 12 conditions, slices, off-grid scans, transients and spectra",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "model_identity": {"model_id": "crv13_m9_explicit_560", "dataset_path": m9s["model"]["dataset_path"], "dataset_sha256": m9s["model"]["dataset_sha256"]},
        "budget_reference": dict(DEFAULT_CONVERGENCE_BUDGET),
        "model_counts": {name: {"levels": len(ds.snapshot.levels), "transitions": len(ds.snapshot.transitions), "processes": len(ds.processes)} for name, ds in datasets.items()},
        "model_paths": model_paths, "model_solve_seconds": seconds,
        "domain_rows": domain_rows,
        "segments": segments,
        "comparisons": comparisons,
        "offgrid_conditions": offgrid,
        "transients": transients,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Acceptance budget is the frozen 2 pp / 10 % budget compared against M8E20; M9 changes are within budget in the scanned conditions where converged is true, but this does not imply the full continuous domain is converged.",
            "Transient trajectories use exact matrix exponential propagation on the fixed-ne 560-state matrix for ground and 20% metastable initializations; time-integrated radiances use the exact augmented matrix exponential over 0-100 s (raw linear propagation, observed mass drift recorded), while the 21/41-point grid trapezoid is kept only as a diagnostic (not used as primary value) and the grid-refinement check covers sampling, relaxation time and final-state consistency rather than ODE step truncation. No time-dependent drive or plasma feedback is included.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["comparisons"] = {
        label: [{**row, "prev_main_lines": row["prev_main_lines"][:3], "next_main_lines": row["next_main_lines"][:3]} for row in rows]
        for label, rows in summary["comparisons"].items()
    }
    tracked["tracked_summary_note"] = "main line snippets trimmed to top 3; full lists in output_root/summary.json"
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "segments": {k: v["passed_count"] for k, v in summary["segments"].items()}, "domain_pass": sum(1 for r in summary["domain_rows"] if r["converged"]), "offgrid": list(summary["offgrid_conditions"]), "transients": {k: {"relax_coarse": v["coarse"]["relaxation_time_to_1pct_of_steady_s"], "relax_fine": v["fine"]["relaxation_time_to_1pct_of_steady_s"], "relax_diff": v["relaxation_time_difference_s"], "vis_rel_diff": v["visible_integral_relative_difference"], "final_vs_steady": v["final_vs_steady_ArI_fraction_difference"]} for k, v in summary["transients"].items()}, "solve_seconds": summary["model_solve_seconds"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
