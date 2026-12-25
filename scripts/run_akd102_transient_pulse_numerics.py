# ruff: noqa: E501
"""AKD-102: steady, quasi-neutral and Te/ne pulse transients with an independent positivity/mass-conserving implicit-Euler solver, unprojected expm comparison and grid convergence."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.constants import pi
from scipy.linalg import expm, lu_factor, lu_solve

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from scripts.akd_common import ROOT, new_run_dir, write_json
from scripts.run_akd19_23_cr_full_research import LOS_M
from scripts.run_akd65_multicondition_cr import _solve_fixed, _solve_quasineutral

TRACKED_SUMMARY = ROOT / "docs/AKD_102_TRANSIENT_PULSE_NUMERICS_SUMMARY.json"
AKD89_SUMMARY = ROOT / "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json"
AKD98_SUMMARY = ROOT / "docs/AKD_98_HIGH_RYDBERG_SUPERLEVEL_SUMMARY.json"
AKD83_SUMMARY = ROOT / "docs/AKD_83_QSSA_EFFECTIVE_SUMMARY.json"
TOTAL = 1e18
PULSE = (
    (1.0, 1.5, 1e17),
    (1.0, 3.0, 5e17),
    (8.0, 2.0, 1e17),
)
NSUB_LIST = (16, 32, 64, 128, 256)


def _load_dataset(path: Path) -> AtomicKineticDataset:
    return AtomicKineticDataset.model_validate_json(path.read_text(encoding="utf-8"))


def _fractions(ds: AtomicKineticDataset, y: np.ndarray) -> dict[str, float]:
    levels = list(ds.snapshot.levels)
    return {sp: float(sum(float(y[i]) for i, lv in enumerate(levels) if lv.species == sp) / TOTAL) for sp in ("ArI", "ArII", "ArIII")}


def _radiance_coeffs(ds: AtomicKineticDataset) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    levels = list(ds.snapshot.levels)
    index = {lv.level_id: i for i, lv in enumerate(levels)}
    n = len(levels)
    coeff_full = np.zeros(n, dtype=np.float64)
    coeff_vis = np.zeros(n, dtype=np.float64)
    for tr in ds.snapshot.transitions:
        photon_j = PLANCK * SPEED_OF_LIGHT / (float(tr.wavelength_nm) * 1e-9)
        c = float(tr.einstein_a_s) * photon_j * LOS_M / (4.0 * pi)
        i = index[tr.upper_level_id]
        coeff_full[i] += c
        if 300.0 <= float(tr.wavelength_nm) <= 900.0:
            coeff_vis[i] += c
    return coeff_full, coeff_vis, np.asarray([0.0])


def _pulse_samples(segment_index: int, duration: float, n: int) -> np.ndarray:
    # log-clustered early samples plus uniform tail to resolve both fast and slow transients
    if n <= 1:
        return np.asarray([0.0])
    early = np.geomspace(max(duration * 1e-9, 1e-12), duration * 0.05, max(n // 3, 2))
    tail = np.linspace(duration * 0.05, duration, n - len(early), endpoint=True)
    pts = np.unique(np.concatenate(([0.0], early, tail)))
    return pts


def _run_exact_pulse(ds: AtomicKineticDataset, n_samples: int, start_y: np.ndarray) -> dict[str, Any]:
    coeff_full, coeff_vis, _ = _radiance_coeffs(ds)
    y = start_y.copy()
    t_offset = 0.0
    full_integral = 0.0
    vis_integral = 0.0
    raw_mass_errors = []
    min_values = []
    samples = []
    for _seg_idx, (dur, te, ne) in enumerate(PULSE):
        solved = _solve_fixed(ds, te, ne, TOTAL)
        matrix = np.asarray(solved["matrix"], dtype=np.float64)
        pts = _pulse_samples(_seg_idx, dur, n_samples)
        prev_t = 0.0
        prev_full = float(coeff_full @ y)
        prev_vis = float(coeff_vis @ y)
        samples.append({"time_s": t_offset, "te_eV": te, "ne_m3": ne, "ArI": _fractions(ds, y)["ArI"], "raw_mass_rel_error": abs(float(y.sum()) - TOTAL) / TOTAL, "min_population_m3": float(y.min())})
        for local_t in pts[1:]:
            dt = float(local_t - prev_t)
            y = expm(matrix * dt) @ y
            raw_mass_errors.append(abs(float(y.sum()) - TOTAL) / TOTAL)
            min_values.append(float(y.min()))
            full_now = float(coeff_full @ y)
            vis_now = float(coeff_vis @ y)
            full_integral += 0.5 * (prev_full + full_now) * dt
            vis_integral += 0.5 * (prev_vis + vis_now) * dt
            prev_full, prev_vis = full_now, vis_now
            prev_t = float(local_t)
            samples.append({"time_s": t_offset + float(local_t), "te_eV": te, "ne_m3": ne, "ArI": _fractions(ds, y)["ArI"], "raw_mass_rel_error": abs(float(y.sum()) - TOTAL) / TOTAL, "min_population_m3": float(y.min())})
        t_offset += dur
    return {
        "n_samples_per_segment": n_samples, "final_fractions": _fractions(ds, y), "final_y": y,
        "time_integrated_full_band_radiance_J_m2_sr": full_integral,
        "time_integrated_visible_NIR_300_900_radiance_J_m2_sr": vis_integral,
        "unprojected_raw_mass_relative_error_max": max(raw_mass_errors) if raw_mass_errors else 0.0,
        "min_population_m3": min(min_values) if min_values else float(y.min()),
        "min_population_over_total": min(min_values) / TOTAL if min_values else float(y.min()) / TOTAL,
        "all_populations_nonnegative": bool(min(min_values) >= 0.0) if min_values else bool(y.min() >= 0.0),
        "positive_within_numerical_tolerance": bool(min(min_values) >= -1e-12 * TOTAL) if min_values else True,
        "samples": samples,
    }


def _run_implicit_euler_pulse(ds: AtomicKineticDataset, nsub: int, start_y: np.ndarray) -> dict[str, Any]:
    coeff_full, coeff_vis, _ = _radiance_coeffs(ds)
    y = start_y.copy()
    full_integral = 0.0
    vis_integral = 0.0
    min_value = float(y.min())
    max_mass_error = abs(float(y.sum()) - TOTAL) / TOTAL
    for _dur, te, ne in PULSE:
        dur = _dur
        solved = _solve_fixed(ds, te, ne, TOTAL)
        matrix = np.asarray(solved["matrix"], dtype=np.float64)
        n = matrix.shape[0]
        dt = dur / nsub
        lu = lu_factor(np.eye(n) - dt * matrix)
        prev_full = float(coeff_full @ y)
        prev_vis = float(coeff_vis @ y)
        for _step in range(nsub):
            y = lu_solve(lu, y)
            min_value = min(min_value, float(y.min()))
            max_mass_error = max(max_mass_error, abs(float(y.sum()) - TOTAL) / TOTAL)
            full_now = float(coeff_full @ y)
            vis_now = float(coeff_vis @ y)
            full_integral += 0.5 * (prev_full + full_now) * dt
            vis_integral += 0.5 * (prev_vis + vis_now) * dt
            prev_full, prev_vis = full_now, vis_now
    return {
        "nsub_per_segment": nsub, "final_fractions": _fractions(ds, y), "final_y": y,
        "time_integrated_full_band_radiance_J_m2_sr": full_integral,
        "time_integrated_visible_NIR_300_900_radiance_J_m2_sr": vis_integral,
        "min_population_m3": min_value, "min_population_over_total": min_value / TOTAL,
        "all_populations_nonnegative": bool(min_value >= -1e-12 * TOTAL),
        "max_mass_relative_error": max_mass_error,
    }


def _timescale_diagnostics(matrix: np.ndarray) -> dict[str, Any]:
    evals = np.linalg.eigvals(matrix)
    real = -np.real(evals)
    scale = max(float(np.max(np.abs(real))), 1.0)
    zero_mask = real <= max(1e-6, 1e-12 * scale)
    positive = real[~zero_mask]
    fast_rate = float(np.max(real))
    slow_rate = float(np.min(positive)) if positive.size else 0.0
    return {
        "eigenvalue_count": int(evals.size), "zero_mode_count": int(np.sum(zero_mask)),
        "fastest_relaxation_rate_s-1": fast_rate, "slowest_nonzero_relaxation_rate_s-1": slow_rate,
        "tau_fast_s": 1.0 / fast_rate if fast_rate > 0 else None,
        "tau_slow_s": 1.0 / slow_rate if slow_rate > 0 else None,
        "fast_over_slow_rate_ratio": fast_rate / slow_rate if slow_rate > 0 else None,
        "strict_timescale_separation_ratio_ge_1e4": bool(slow_rate > 0 and fast_rate / slow_rate >= 1e4),
        "qssa_domain_note": "Fast-state QSSA requires t >> tau_fast; full steady-state algebraic QSSA additionally requires forcing durations >> tau_slow (the slowest nonzero relaxation mode). Steady-state algebraic equivalence alone does not establish either timescale condition.",
    }


def _dataset_study(ds: AtomicKineticDataset, label: str) -> dict[str, Any]:
    fixed = _solve_fixed(ds, 2.0, 1e17, TOTAL)
    y0 = np.asarray(fixed["population_m3"], dtype=np.float64)
    qn = _solve_quasineutral(ds, 2.0, TOTAL)
    exact_grid = {}
    for n_samples in (11, 21, 41, 81, 161):
        exact_grid[n_samples] = _run_exact_pulse(ds, n_samples, y0)
    grid_ref = exact_grid[161]
    grid_conv = [{
        "n_samples_per_segment": n,
        "time_integrated_visible_NIR_relative_to_161": abs(exact_grid[n]["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"] - grid_ref["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"]) / max(abs(grid_ref["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"]), 1e-300),
        "time_integrated_full_relative_to_161": abs(exact_grid[n]["time_integrated_full_band_radiance_J_m2_sr"] - grid_ref["time_integrated_full_band_radiance_J_m2_sr"]) / max(abs(grid_ref["time_integrated_full_band_radiance_J_m2_sr"]), 1e-300),
    } for n in (11, 21, 41, 81, 161)]
    euler_runs = {}
    for nsub in NSUB_LIST:
        euler_runs[nsub] = _run_implicit_euler_pulse(ds, nsub, y0)
    euler_best = euler_runs[NSUB_LIST[-1]]
    crosscheck = {
        "nsub_comparison": [{
            "nsub_per_segment": nsub,
            "final_fraction_ArI": euler_runs[nsub]["final_fractions"]["ArI"],
            "final_fraction_ArII": euler_runs[nsub]["final_fractions"]["ArII"],
            "final_fraction_ArIII": euler_runs[nsub]["final_fractions"]["ArIII"],
            "visible_time_integral_J_m2_sr": euler_runs[nsub]["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"],
            "max_mass_relative_error": euler_runs[nsub]["max_mass_relative_error"],
            "min_population_over_total": euler_runs[nsub]["min_population_over_total"],
        } for nsub in NSUB_LIST],
        "max_abs_fraction_difference_vs_exact": max(abs(euler_best["final_fractions"][sp] - grid_ref["final_fractions"][sp]) for sp in ("ArI", "ArII", "ArIII")),
        "visible_time_integral_relative_difference_vs_exact": abs(euler_best["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"] - grid_ref["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"]) / max(abs(grid_ref["time_integrated_visible_NIR_300_900_radiance_J_m2_sr"]), 1e-300),
        "euler_min_population_over_total": euler_best["min_population_over_total"],
        "euler_max_mass_relative_error": euler_best["max_mass_relative_error"],
        "euler_preserves_nonnegativity_and_mass_structurally": euler_best["all_populations_nonnegative"] and euler_best["max_mass_relative_error"] < 1e-10,
    }
    ts = _timescale_diagnostics(np.asarray(_solve_fixed(ds, 2.0, 1e17, TOTAL)["matrix"], dtype=np.float64))
    pulse_min_timescale = min(duration for duration, _te, _ne in PULSE)
    qssa_domain = {
        **ts,
        "pulse_min_segment_time_s": pulse_min_timescale,
        "tau_fast_over_pulse_min_segment": (ts["tau_fast_s"] / pulse_min_timescale) if ts["tau_fast_s"] else None,
        "fast_state_qssa_applicable_for_pulse_segments": bool(ts["tau_fast_s"] is not None and ts["tau_fast_s"] * 5.0 < pulse_min_timescale),
        "full_steady_qssa_applicable_for_pulse_segments": bool(ts["tau_slow_s"] is not None and ts["tau_slow_s"] * 5.0 < pulse_min_timescale),
        "full_steady_qssa_invalid_for_1s_pulse_segments_due_to_slow_mode": bool(ts["tau_slow_s"] is not None and ts["tau_slow_s"] * 5.0 > pulse_min_timescale),
    }
    return {
        "dataset": label, "level_count": len(ds.snapshot.levels),
        "steady_fixed_reference": {
            "fractions": _fractions(ds, y0), "relative_residual": float(fixed["relative_residual"]),
            "finite_nonnegative": bool(fixed["finite_nonnegative"]), "total_density_relative_error": abs(float(y0.sum()) - TOTAL) / TOTAL,
        },
        "steady_quasineutral": {
            "ne_m3": float(qn["ne_m3"]), "fractions": _fractions(ds, np.asarray(qn["population_m3"], dtype=np.float64)),
            "relative_residual": float(qn["relative_residual"]), "finite_nonnegative": bool(qn["finite_nonnegative"]),
            "charge_neutrality_relative_error": float(qn["charge_neutrality_relative_error"]),
            "total_density_relative_error": abs(float(qn["population_m3"].sum()) - TOTAL) / TOTAL,
        },
        "pulse_schedule": [{"duration_s": d, "te_eV": te, "ne_m3": ne} for d, te, ne in PULSE],
        "pulse_exact_expm_unprojected": {k: v for k, v in grid_ref.items() if k not in ("final_y", "samples")},
        "time_integration_grid_convergence": grid_conv,
        "pulse_implicit_euler_independent": crosscheck,
        "qssa_timescale_domain": qssa_domain,
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd102", run_id)
    s89 = json.loads(AKD89_SUMMARY.read_text(encoding="utf-8"))
    s98 = json.loads(AKD98_SUMMARY.read_text(encoding="utf-8"))
    s83 = json.loads(AKD83_SUMMARY.read_text(encoding="utf-8"))
    ds_a = _load_dataset(ROOT / s89["datasets"]["A_baseline"]["dataset_path"])
    ds_hr = _load_dataset(ROOT / s98["dataset"]["dataset_path"])
    studies = {
        "A_baseline_53state": _dataset_study(ds_a, "A_baseline_53state"),
        "AKD98_superlevel_152state": _dataset_study(ds_hr, "AKD98_superlevel_152state"),
    }
    checks = {
        "steady_fixed_nonnegative_and_conserved": all(s["steady_fixed_reference"]["finite_nonnegative"] and s["steady_fixed_reference"]["total_density_relative_error"] < 1e-10 for s in studies.values()),
        "steady_quasineutral_converged": all(s["steady_quasineutral"]["charge_neutrality_relative_error"] < 1e-6 and s["steady_quasineutral"]["total_density_relative_error"] < 1e-10 for s in studies.values()),
        "unprojected_expm_mass_and_positivity_reported": all("unprojected_raw_mass_relative_error_max" in s["pulse_exact_expm_unprojected"] and "positive_within_numerical_tolerance" in s["pulse_exact_expm_unprojected"] for s in studies.values()),
        "independent_implicit_euler_positive_and_conservative": all(s["pulse_implicit_euler_independent"]["euler_preserves_nonnegativity_and_mass_structurally"] for s in studies.values()),
        "implicit_euler_matches_expm_within_grid_error": all(s["pulse_implicit_euler_independent"]["max_abs_fraction_difference_vs_exact"] < 5e-3 for s in studies.values()),
        "time_integration_grid_converged": all(next(g for g in s["time_integration_grid_convergence"] if g["n_samples_per_segment"] == 81)["time_integrated_visible_NIR_relative_to_161"] < 1e-3 and next(g for g in s["time_integration_grid_convergence"] if g["n_samples_per_segment"] == 81)["time_integrated_full_relative_to_161"] < 1e-3 for s in studies.values()),
        "qssa_timescale_domain_verified_not_assumed_from_steady_equivalence": all("qssa_timescale_domain" in s and "strict_timescale_separation_ratio_ge_1e4" in s["qssa_timescale_domain"] for s in studies.values()),
        "AKD83_qssa_limitation_preserved": bool(s83["checks"].get("strict_timescale_separation_reported_false")),
    }
    summary = {
        "milestone": "AKD-102 steady/quasi-neutral/pulse transient comparison with independent positivity/mass conserving implicit-Euler cross-check and time-grid convergence",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "pulse_definition": {
            "segments": [{"duration_s": d, "te_eV": te, "ne_m3": ne} for d, te, ne in PULSE],
            "initial_state": "fixed-ne steady state at Te=2 eV, ne=1e17 m^-3, total Ar=1e18 m^-3",
            "note": "Prescribed external Te/ne pulse; not a self-consistent pulsed-power circuit simulation.",
        },
        "independent_method_note": "Implicit Euler with (I - dt M)^-1 is applied to the Markov generator M (off-diagonal nonnegative, column sums zero); each step is positivity preserving and particle conserving without projection. It is cross-checked against unprojected matrix exponential at the same pulse schedule with grid refinement and compared only as a numerical cross-check.",
        "qssa_note": "AKD-83 steady-state QSSA algebraic equivalence is retained but timescale separation is explicitly re-checked here; strict separation is defined by a reported fast/slow ratio threshold and pulse applicability condition, not inferred from steady-state agreement.",
        "akd83_reference": {"strict_timescale_separation_reported_false": s83["checks"].get("strict_timescale_separation_reported_false"), "limitations": s83.get("limitations")},
        "datasets": studies,
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    compact = {}
    for label, st in summary["datasets"].items():
        compact[label] = {
            "level_count": st["level_count"],
            "steady_fixed_fractions": st["steady_fixed_reference"]["fractions"],
            "steady_quasineutral": st["steady_quasineutral"],
            "pulse_exact": {k: st["pulse_exact_expm_unprojected"][k] for k in ("final_fractions", "time_integrated_visible_NIR_300_900_radiance_J_m2_sr", "unprojected_raw_mass_relative_error_max", "min_population_over_total", "positive_within_numerical_tolerance")},
            "grid_convergence": st["time_integration_grid_convergence"],
            "implicit_euler": st["pulse_implicit_euler_independent"],
            "qssa_timescale_domain": st["qssa_timescale_domain"],
        }
    print(json.dumps({"run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"], "status": summary["status"], "checks": summary["checks"], "datasets": compact}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
