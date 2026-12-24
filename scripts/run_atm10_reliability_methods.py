# ruff: noqa: E501
"""ATM-10: identifiability-aware trustworthy diagnostic method and risk-coverage evaluation.

Research-only candidate criteria; the production residual-based reliability gate is
called unchanged through the existing fit helper and is not modified.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.identifiability.local import fisher_diagnostics
from arspectwin.identifiability.profile import profile_wls
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    atm01_line_table,
    solve_atm01_steady,
)
from scripts.atm08_13_common import (
    MODEL_NE_MAX,
    MODEL_NE_MIN,
    MODEL_TE_MAX,
    MODEL_TE_MIN,
    ROOT,
    _line_vector_at_total,
    aligned_dataset,
    configure_figure_style,
    historical_cases,
    model_identity,
    new_run_dir,
    nominal_model,
    save_figure,
    write_csv,
    write_json,
)
from scripts.paper01_common import fit_line_vector

ACC_TE = 0.10
ACC_NE = 0.25
SIGMA_REL = 0.05
BOUNDS_TE = (MODEL_TE_MIN, MODEL_TE_MAX)
BOUNDS_NE = (MODEL_NE_MIN, MODEL_NE_MAX)
MAX_EVALUATIONS = 500
ADDITIONAL_STARTS = ((1.5, 1.0e19),)
_GRID: dict[str, Any] = {}


def _model_vector(te: float, ne: float) -> np.ndarray:
    return nominal_model().vector(float(te), float(ne))


def _global_grid() -> dict[str, Any]:
    if "vectors" not in _GRID:
        te_grid = np.linspace(MODEL_TE_MIN, MODEL_TE_MAX, 25)
        ne_grid = np.geomspace(MODEL_NE_MIN, MODEL_NE_MAX, 25)
        vectors = np.empty((te_grid.size, ne_grid.size, len(nominal_model().ids)), dtype=np.float64)
        for i, te in enumerate(te_grid):
            for j, ne in enumerate(ne_grid):
                vectors[i, j] = _model_vector(float(te), float(ne))
        _GRID["vectors"] = vectors
        _GRID["te"] = te_grid
        _GRID["ne"] = ne_grid
    return _GRID


def _line_chi2(pred: np.ndarray, observed: np.ndarray, sigma: np.ndarray) -> float:
    return float(np.sum(((np.asarray(pred) - observed) / sigma) ** 2))


def _profile_metrics(observed: np.ndarray, sigma: np.ndarray, local_chi2: float) -> dict[str, Any]:
    grid = _global_grid()
    vectors = grid["vectors"]
    te_grid = grid["te"]
    ne_grid = grid["ne"]
    diff = vectors - observed[None, None, :]
    chi2_grid = np.sum((diff / sigma[None, None, :]) ** 2, axis=2)
    min_chi2 = float(np.min(chi2_grid))
    flat_index = int(np.argmin(chi2_grid))
    grid_i, grid_j = np.unravel_index(flat_index, chi2_grid.shape)
    grid_te = float(te_grid[grid_i])
    grid_ne = float(ne_grid[grid_j])
    # grid profile over each parameter (minimum over the other).
    profile_te = np.min(chi2_grid, axis=1)
    profile_ne = np.min(chi2_grid, axis=0)
    ref = min_chi2
    within_te = profile_te - ref <= 3.841458820694124
    within_ne = profile_ne - ref <= 3.841458820694124
    def _ranges(grid_values: np.ndarray, mask: np.ndarray) -> tuple[int, float | None, bool]:
        indices = np.where(mask)[0]
        if indices.size == 0:
            return 0, None, True
        # count contiguous runs
        runs = 1 + int(np.count_nonzero(np.diff(indices) > 1)) if indices.size > 1 else 1
        width = float(math.log(float(grid_values[indices[-1]])) - math.log(float(grid_values[indices[0]])))
        bounded = bool(indices[0] > 0 and indices[-1] < grid_values.size - 1)
        return runs, width, not bounded
    te_runs, te_width, te_unbounded = _ranges(te_grid, within_te)
    ne_runs, ne_width, ne_unbounded = _ranges(ne_grid, within_ne)
    # Number of distinct local minima regions below min+9.
    local_minima = 0
    for i in range(1, chi2_grid.shape[0] - 1):
        for j in range(1, chi2_grid.shape[1] - 1):
            val = chi2_grid[i, j]
            if val <= min_chi2 + 9.0 and val <= chi2_grid[i - 1, j] and val <= chi2_grid[i + 1, j] and val <= chi2_grid[i, j - 1] and val <= chi2_grid[i, j + 1]:
                local_minima += 1
    return {
        "grid_min_chi2": min_chi2,
        "grid_min_temperature_eV": grid_te,
        "grid_min_density_m3": grid_ne,
        "grid_chi2_improvement_over_local": local_chi2 - min_chi2,
        "profile_te_95_width_log": te_width,
        "profile_ne_95_width_log": ne_width,
        "profile_te_runs": te_runs,
        "profile_ne_runs": ne_runs,
        "profile_te_unbounded": te_unbounded,
        "profile_ne_unbounded": ne_unbounded,
        "grid_local_minima_count": local_minima,
        "grid_profile_disagreement": bool(local_chi2 > min_chi2 + 25.0),
    }


def _local_diagnostics(
    te: float, ne: float, observed: np.ndarray, sigma: np.ndarray,
) -> dict[str, Any]:
    step = 1.0e-4
    base = _model_vector(te, ne)
    jac_cols = []
    for index in range(2):
        low = MODEL_TE_MIN if index == 0 else MODEL_NE_MIN
        high = MODEL_TE_MAX if index == 0 else MODEL_NE_MAX
        current = te if index == 0 else ne
        plus_value = min(max(current * math.exp(step), low), high)
        minus_value = min(max(current * math.exp(-step), low), high)
        if index == 0:
            plus = _model_vector(plus_value, ne)
            minus = _model_vector(minus_value, ne)
        else:
            plus = _model_vector(te, plus_value)
            minus = _model_vector(te, minus_value)
        delta = math.log(plus_value) - math.log(minus_value)
        jac_cols.append((plus - minus) / delta if abs(delta) > 1e-12 else np.zeros_like(base))
    jac = np.column_stack(jac_cols)
    weighted = jac / sigma[:, None]
    fisher = fisher_diagnostics(weighted, relative_threshold=1.0e-8)
    cov = None if fisher.covariance is None else np.asarray(fisher.covariance, dtype=np.float64)
    std_te = None if cov is None else float(math.sqrt(max(cov[0, 0], 0.0)))
    std_ne = None if cov is None else float(math.sqrt(max(cov[1, 1], 0.0)))
    corr = None if cov is None or std_te is None or std_ne is None else float(cov[0, 1] / max(std_te * std_ne, 1e-30))
    # nuisance derivatives at the estimate
    wavelengths = np.asarray(nominal_model().wavelengths_nm, dtype=np.float64)
    centered = (wavelengths - wavelengths.mean()) / (wavelengths.max() - wavelengths.min())
    nuisances = {
        "path_or_scale": base,
        "response_tilt": base * centered,
        "neutral_inventory": (
            _line_vector_at_total(te, ne, 1.0e18 * math.exp(step))
            - _line_vector_at_total(te, ne, 1.0e18 * math.exp(-step))
        ) / (2.0 * step),
    }
    # ionization rate scale derivative uses cached variant datasets.
    ion_plus = dataclasses.replace(ATM01Assumptions().validated(), ionization_scale=math.exp(step)).validated()
    ion_minus = dataclasses.replace(ATM01Assumptions().validated(), ionization_scale=math.exp(-step)).validated()
    def vector_variant(assumptions: ATM01Assumptions, t: float, n: float) -> np.ndarray:
        dataset = aligned_dataset(assumptions)
        steady = solve_atm01_steady(
            dataset, electron_temperature_eV=t, electron_density_m3=n, total_argon_m3=1.0e18,
        )
        table = atm01_line_table(
            dataset, steady.state_ids, steady.population_m3, line_of_sight_m=0.05,
        )
        lookup = {str(row["transition_id"]): float(row["integrated_line_radiance_W_m2_sr"]) for row in table}
        return np.asarray([lookup[item] for item in nominal_model().ids], dtype=np.float64)
    nuisances["ionization_rate_scale"] = (
        vector_variant(ion_plus, te, ne) - vector_variant(ion_minus, te, ne)
    ) / (2.0 * step)
    nuisance_inflation: dict[str, float | None] = {}
    for name, deriv in nuisances.items():
        aug = np.column_stack((weighted, deriv / sigma))
        try:
            cov_aug = np.linalg.inv(aug.T @ aug)
            std_te_aug = math.sqrt(max(float(cov_aug[0, 0]), 0.0))
            std_ne_aug = math.sqrt(max(float(cov_aug[1, 1]), 0.0))
            inf_te = None if std_te is None or std_te <= 0 else std_te_aug / std_te
            inf_ne = None if std_ne is None or std_ne <= 0 else std_ne_aug / std_ne
            nuisance_inflation[name] = max(inf_te or 0.0, inf_ne or 0.0)
        except np.linalg.LinAlgError:
            nuisance_inflation[name] = None
    valid_inflations = [v for v in nuisance_inflation.values() if v is not None]
    return {
        "fisher_rank": int(fisher.numerical_rank),
        "fisher_condition": float(fisher.condition_number) if math.isfinite(float(fisher.condition_number)) else None,
        "std_log_te": std_te,
        "std_log_ne": std_ne,
        "corr_te_ne": corr,
        "nuisance_inflation": nuisance_inflation,
        "max_nuisance_inflation": max(valid_inflations) if valid_inflations else None,
    }


def _profile_ci_flags(profile: dict[str, Any], std_te: float | None, std_ne: float | None) -> dict[str, Any]:
    return {
        "profile_te_bounded": not profile["profile_te_unbounded"],
        "profile_ne_bounded": not profile["profile_ne_unbounded"],
        "profile_multimodal": bool(profile["profile_te_runs"] > 1 or profile["profile_ne_runs"] > 1),
        "profile_te_width_log": profile["profile_te_95_width_log"],
        "profile_ne_width_log": profile["profile_ne_95_width_log"],
    }

def _fit_one(task: dict[str, Any]) -> dict[str, Any]:
    observed = np.asarray(task["observed"], dtype=np.float64)
    sigma = np.asarray(task["sigma"], dtype=np.float64)
    fit = fit_line_vector(
        nominal_model(), _make_observation(task), problem_id=f"atm10-{task['sample_id']}-{task['noise_label']}",
        bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE, max_evaluations=MAX_EVALUATIONS,
        relative_tolerance=1.0e-3, additional_starts=ADDITIONAL_STARTS, method="wls",
    )
    est_te = fit["estimated_temperature_eV"]
    est_ne = fit["estimated_density_m3"]
    result = fit["result"]
    converged = bool(result.status == "converged" and est_te is not None and est_ne is not None)
    truth_te = float(task["truth_te"])
    truth_ne = float(task["truth_ne"])
    te_err = None if est_te is None else abs(float(est_te) - truth_te) / truth_te
    ne_err = None if est_ne is None else abs(float(est_ne) - truth_ne) / truth_ne
    accuracy = bool(converged and te_err is not None and ne_err is not None and te_err <= ACC_TE and ne_err <= ACC_NE)
    boundary = bool(fit["result"].best_solution_on_boundary)
    multistart_inconsistent = bool(fit["result"].inconsistent_multistart)
    local_rank_full = bool(fit["identifiability"].is_locally_full_rank)
    baseline_verdict = fit["reliability"].verdict
    baseline_gate = bool(converged and baseline_verdict == "reliable_under_model_assumptions" and local_rank_full)
    if not converged or est_te is None or est_ne is None:
        row = {
            "sample_id": task["sample_id"], "split": task["split"], "layer": task["layer"],
            "noise_label": task["noise_label"], "truth_temperature_eV": truth_te, "truth_density_m3": truth_ne,
            "estimated_temperature_eV": est_te, "estimated_density_m3": est_ne,
            "te_relative_error": te_err, "ne_relative_error": ne_err, "accuracy_pass": accuracy,
            "converged": converged, "boundary": boundary, "multistart_inconsistent": multistart_inconsistent,
            "local_rank_full": local_rank_full, "baseline_verdict": baseline_verdict,
            "baseline_gate_accept": baseline_gate,
            "candidate_grade": "numerical_failure", "risk_score": 1000.0,
        }
        return row
    local = _local_diagnostics(float(est_te), float(est_ne), observed, sigma)
    profile = _profile_metrics(observed, sigma, _line_chi2(_model_vector(float(est_te), float(est_ne)), observed, sigma))
    # Candidate composite risk score and grade (observation-only features).
    residual_penalty = 0.0 if baseline_verdict == "reliable_under_model_assumptions" else (8.0 if "rejected" in baseline_verdict else 3.0)
    boundary_penalty = 10.0 if boundary else 0.0
    multistart_penalty = 8.0 if multistart_inconsistent else 0.0
    rank_penalty = 0.0 if local["fisher_rank"] == 2 else 15.0
    std_te = local["std_log_te"] if local["std_log_te"] is not None else 100.0
    std_ne = local["std_log_ne"] if local["std_log_ne"] is not None else 100.0
    uncertainty_penalty = max(std_te / ACC_TE, std_ne / ACC_NE)
    nuisance_penalty = 0.0 if local["max_nuisance_inflation"] is None else min(local["max_nuisance_inflation"] / 10.0, 10.0)
    profile_penalty = 0.0
    if profile["profile_te_unbounded"] or profile["profile_ne_unbounded"]:
        profile_penalty += 6.0
    if profile["grid_profile_disagreement"]:
        profile_penalty += 5.0
    if profile["profile_te_runs"] > 1 or profile["profile_ne_runs"] > 1:
        profile_penalty += 2.0
    risk_score = (
        residual_penalty + boundary_penalty + multistart_penalty + rank_penalty
        + uncertainty_penalty + nuisance_penalty + profile_penalty
    )
    # Grade taxonomy from observation-only criteria; truth only evaluated after.
    if (
        baseline_verdict == "reliable_under_model_assumptions"
        and not boundary and not multistart_inconsistent
        and local["fisher_rank"] == 2 and profile["grid_local_minima_count"] <= 1
        and not profile["grid_profile_disagreement"]
        and std_te <= 0.05 and std_ne <= 0.10
        and (local["max_nuisance_inflation"] is None or local["max_nuisance_inflation"] <= 5.0)
        and not profile["profile_te_unbounded"] and not profile["profile_ne_unbounded"]
    ):
        grade = "accurate_constrained"
    elif baseline_verdict == "reliable_under_model_assumptions" and not boundary and not multistart_inconsistent and local["fisher_rank"] == 2:
        if profile["profile_te_unbounded"] or profile["profile_ne_unbounded"] or std_ne > 0.25:
            grade = "range_only"
        else:
            grade = "partial_constrained"
    elif "rejected" in baseline_verdict and (
        "model_mismatch" in " ".join(fit["reliability"].rejection_reasons)
        or "residual" in " ".join(fit["reliability"].rejection_reasons)
    ):
        grade = "model_mismatch"
    elif not converged:
        grade = "numerical_failure"
    else:
        grade = "undiagnosable_or_reject"
    return {
        "sample_id": task["sample_id"], "split": task["split"], "layer": task["layer"],
        "noise_label": task["noise_label"], "truth_temperature_eV": truth_te, "truth_density_m3": truth_ne,
        "estimated_temperature_eV": float(est_te), "estimated_density_m3": float(est_ne),
        "te_relative_error": te_err, "ne_relative_error": ne_err, "accuracy_pass": accuracy,
        "converged": converged, "boundary": boundary, "multistart_inconsistent": multistart_inconsistent,
        "local_rank_full": local_rank_full, "baseline_verdict": baseline_verdict,
        "baseline_gate_accept": baseline_gate,
        "fisher_rank": local["fisher_rank"], "fisher_condition": local["fisher_condition"],
        "fisher_std_log_te": local["std_log_te"], "fisher_std_log_ne": local["std_log_ne"],
        "fisher_corr_te_ne": local["corr_te_ne"],
        "max_nuisance_inflation": local["max_nuisance_inflation"],
        "nuisance_inflation_json": local["nuisance_inflation"],
        "grid_min_temperature_eV": profile["grid_min_temperature_eV"],
        "grid_min_density_m3": profile["grid_min_density_m3"],
        "grid_chi2_improvement_over_local": profile["grid_chi2_improvement_over_local"],
        "profile_te_width_log": profile["profile_te_95_width_log"],
        "profile_ne_width_log": profile["profile_ne_95_width_log"],
        "profile_te_runs": profile["profile_te_runs"],
        "profile_ne_runs": profile["profile_ne_runs"],
        "profile_te_unbounded": profile["profile_te_unbounded"],
        "profile_ne_unbounded": profile["profile_ne_unbounded"],
        "grid_local_minima_count": profile["grid_local_minima_count"],
        "grid_profile_disagreement": profile["grid_profile_disagreement"],
        "risk_score": float(risk_score), "candidate_grade": grade,
    }


def _make_observation(task: dict[str, Any]) -> Any:
    from arspectwin.infer.unified_problem import DiagnosticObservation

    wavelengths = np.asarray(nominal_model().wavelengths_nm, dtype=np.float64)
    observed = np.asarray(task["observed"], dtype=np.float64)
    sigma = np.asarray(task["sigma"], dtype=np.float64)
    wavelength_m = wavelengths * 1.0e-9
    edges = np.empty(wavelength_m.size + 1, dtype=np.float64)
    edges[0] = wavelength_m[0] * 0.95
    edges[-1] = wavelength_m[-1] * 1.05
    edges[1:-1] = 0.5 * (wavelength_m[:-1] + wavelength_m[1:])
    channel_key = hashlib.sha256(b"atm10-lines|" + np.round(wavelength_m, 15).tobytes()).hexdigest()
    return DiagnosticObservation(
        observation_id=f"atm10-{task['sample_id']}-{task['noise_label']}",
        observation_kind="array_pixels", wavelength_medium=WavelengthMedium.VACUUM,
        coordinate_m=wavelength_m, coordinate_edges_m=edges,
        values=observed, variance=sigma ** 2, valid_mask=np.ones(observed.shape, dtype=bool),
        data_semantics="calibrated_radiance", data_origin="synthetic_simulation",
        evidence_level="E3", instrument_config_sha256="sha256:" + channel_key,
        source_provenance={"origin": "paper01_atm10_synthetic_line_observation"},
    )


def _summarize_metrics(rows: list[dict[str, Any]], accepted_callback: Any) -> list[dict[str, Any]]:
    thresholds = [3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 15.0, 25.0, 50.0, 100.0]
    out = []
    for name, predicate in [("baseline_residual_gate", lambda r: bool(r.get("baseline_gate_accept", False)))]:
        for split in ("design_validation", "evaluation_blind"):
            subset = [r for r in rows if r["split"] == split]
            accepted = [r for r in subset if predicate(r)]
            out.append(_metric_row(name, "fixed_gate", split, subset, accepted))
    for threshold in thresholds:
        for split in ("design_validation", "evaluation_blind"):
            subset = [r for r in rows if r["split"] == split]
            def pred(r: dict[str, Any], t: float = threshold) -> bool:
                return bool(r.get("candidate_grade") != "numerical_failure" and float(r.get("risk_score", 1e9)) <= t)
            accepted = [r for r in subset if pred(r)]
            out.append(_metric_row("candidate_composite", f"risk_threshold<={threshold:g}", split, subset, accepted))
    return out


def _metric_row(name: str, criterion: str, split: str, subset: list[dict[str, Any]], accepted: list[dict[str, Any]]) -> dict[str, Any]:
    def rate(items: list[dict[str, Any]], key: str) -> float | None:
        if not items:
            return None
        return sum(bool(item.get(key)) for item in items) / len(items)
    accepted_n = len(accepted)
    false_joint = [
        r for r in accepted
        if r.get("accuracy_pass") is False
    ]
    accurate_all = [r for r in subset if r.get("accuracy_pass") is True]
    true_accept = [r for r in accepted if r.get("accuracy_pass") is True]
    false_reject = [r for r in subset if r not in accepted and r.get("accuracy_pass") is True]
    def mcse(p: float | None, n: int) -> float | None:
        if p is None or n <= 0:
            return None
        return math.sqrt(max(p * (1.0 - p), 0.0) / n)
    coverage = accepted_n / len(subset) if subset else None
    false_reliable_rate = len(false_joint) / len(subset) if subset else None
    conditional_rate = len(false_joint) / accepted_n if accepted_n > 0 else None
    return {
        "method": name, "criterion": criterion, "split": split,
        "total_count": len(subset), "accepted_count": accepted_n,
        "coverage": coverage, "mcse_coverage": mcse(coverage, len(subset)),
        "accuracy_pass_rate_all": rate(subset, "accuracy_pass"),
        "accuracy_pass_rate_accepted": len(true_accept) / accepted_n if accepted_n > 0 else None,
        "false_reliable_joint_rate": false_reliable_rate,
        "mcse_false_reliable_joint_rate": mcse(false_reliable_rate, len(subset)),
        "false_reliable_conditional_rate": conditional_rate,
        "mcse_false_reliable_conditional_rate": mcse(conditional_rate, accepted_n),
        "false_reject_rate_among_accurate": (len(false_reject) / len(accurate_all)) if accurate_all else None,
    }


def _augment_metrics(rows: list[dict[str, Any]]) -> None:
    # Accepted marker for baseline gate used by metric row.
    for row in rows:
        row["accepted"] = bool(row.get("baseline_gate_accept", False))


def run_audit(run_id: str | None = None, *, workers: int = 4) -> dict[str, Any]:
    run_id, output_dir = new_run_dir("atm10", run_id)
    started = time.perf_counter()
    design_cases = historical_cases("validation")
    eval_cases = historical_cases("blind")
    tasks = []
    for split, cases in (("design_validation", design_cases), ("evaluation_blind", eval_cases)):
        for case in cases:
            vector = np.asarray(case["truth_vector"], dtype=np.float64)
            for noise_label in (101, 102):
                seed = int(hashlib.sha256(f"{case['sample_id']}|seed{noise_label}".encode()).hexdigest()[:8], 16)
                rng = np.random.default_rng(seed)
                factor = np.exp(SIGMA_REL * rng.standard_normal(vector.size) - 0.5 * SIGMA_REL ** 2)
                observed = vector * factor
                sigma = SIGMA_REL * np.maximum(observed, np.max(observed) * 1.0e-6)
                tasks.append({
                    "sample_id": case["sample_id"], "split": split, "layer": case["layer"],
                    "noise_label": noise_label, "truth_te": float(case["truth_temperature_eV"]),
                    "truth_ne": float(case["truth_density_m3"]),
                    "observed": observed, "sigma": sigma,
                })
    if workers > 1:
        with ProcessPoolExecutor(max_workers=int(workers)) as pool:
            rows = list(pool.map(_fit_one, tasks))
    else:
        rows = [_fit_one(task) for task in tasks]
    for row in rows:
        row["accepted_baseline"] = bool(row.get("baseline_gate_accept", False))
    metrics = _summarize_metrics(rows, lambda r: bool(r.get("baseline_gate_accept")))
    write_csv(output_dir / "atm10_diagnostics_results.csv", [
        {k: v for k, v in row.items() if k != "nuisance_inflation_json"} for row in rows
    ])
    write_csv(output_dir / "atm10_risk_coverage.csv", metrics)
    write_json(output_dir / "atm10_diagnostics_full_rows.json", rows)
    # Exact profile cross-check on 4 representative evaluation observations.
    exact_profile = []
    for row in [
        r for r in rows
        if r["split"] == "evaluation_blind"
        and r.get("estimated_temperature_eV") is not None
        and r.get("estimated_density_m3") is not None
    ][:4]:
        obs = next(t for t in tasks if t["sample_id"] == row["sample_id"] and t["noise_label"] == row["noise_label"])
        te0 = float(row["estimated_temperature_eV"])
        ne0 = float(row["estimated_density_m3"])
        if not (math.isfinite(te0) and math.isfinite(ne0)):
            continue
        reference = np.asarray([te0, ne0], dtype=np.float64)
        def forward(parameters: np.ndarray) -> np.ndarray:
            return _model_vector(float(parameters[0]), float(parameters[1]))
        bounds = (np.asarray([MODEL_TE_MIN, MODEL_NE_MIN]), np.asarray([MODEL_TE_MAX, MODEL_NE_MAX]))
        grid_te = np.linspace(max(MODEL_TE_MIN, te0 * 0.8), min(MODEL_TE_MAX, te0 * 1.25), 7)
        grid_ne = np.geomspace(max(MODEL_NE_MIN, ne0 * 0.2), min(MODEL_NE_MAX, ne0 * 5.0), 7)
        prof_te = profile_wls(obs["observed"], obs["sigma"], forward, reference, parameter_index=0, grid=grid_te, bounds=bounds)
        prof_ne = profile_wls(obs["observed"], obs["sigma"], forward, reference, parameter_index=1, grid=grid_ne, bounds=bounds)
        exact_profile.append({
            "sample_id": row["sample_id"], "noise_label": row["noise_label"],
            "best_chi2_te": float(np.min(prof_te.chi_square)),
            "best_chi2_ne": float(np.min(prof_ne.chi_square)),
            "success_te_count": int(np.count_nonzero(prof_te.success)),
            "success_ne_count": int(np.count_nonzero(prof_ne.success)),
            "te_chi2_range": float(np.max(prof_te.chi_square) - np.min(prof_te.chi_square)),
            "ne_chi2_range": float(np.max(prof_ne.chi_square) - np.min(prof_ne.chi_square)),
        })
    write_json(output_dir / "atm10_exact_profile_crosscheck.json", exact_profile)
    figures = _build_figures(output_dir, rows, metrics)
    elapsed = time.perf_counter() - started
    validation_candidates = [
        m for m in metrics
        if m["method"] == "candidate_composite"
        and m["split"] == "design_validation"
        and m["false_reliable_conditional_rate"] is not None
        and float(m["false_reliable_conditional_rate"]) <= 0.65
    ]
    selected_threshold_row = max(
        validation_candidates, key=lambda m: float(m["coverage"]),
    ) if validation_candidates else None
    selected_criterion = None if selected_threshold_row is None else selected_threshold_row["criterion"]
    evaluation_snapshot = None
    if selected_criterion is not None:
        evaluation_snapshot = next(
            m for m in metrics
            if m["method"] == "candidate_composite"
            and m["split"] == "evaluation_blind"
            and m["criterion"] == selected_criterion
        )
    summary = {
        "milestone": "ATM-10", "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": elapsed, "model_identity_sha256": model_identity(),
        "evidence_level": "E3", "production_modified": False,
        "design_validation_observations": sum(r["split"] == "design_validation" for r in rows),
        "evaluation_blind_observations": sum(r["split"] == "evaluation_blind" for r in rows),
        "grade_counts_design": {g: sum(r["split"] == "design_validation" and r["candidate_grade"] == g for r in rows) for g in sorted({r["candidate_grade"] for r in rows})},
        "grade_counts_evaluation": {g: sum(r["split"] == "evaluation_blind" and r["candidate_grade"] == g for r in rows) for g in sorted({r["candidate_grade"] for r in rows})},
        "baseline_residual_gate": next(m for m in metrics if m["method"] == "baseline_residual_gate" and m["split"] == "evaluation_blind"),
        "threshold_selection_rule": "on design_validation choose candidate threshold with max coverage subject to conditional false-reliable rate <= 0.65; evaluate fixed threshold on blind",
        "selected_threshold_criterion": selected_criterion,
        "candidate_validation_snapshot": selected_threshold_row,
        "candidate_evaluation_snapshot": evaluation_snapshot,
        "exact_profile_crosscheck_count": len(exact_profile),
        "figures": figures,
        "note": "Candidate diagnostic method is an unreviewed research method; production residual gate remains unchanged. Threshold selection uses only design_validation; blind evaluation is separated.",
    }
    write_json(output_dir / "summary.json", summary)
    return summary


def _build_figures(output_dir: Path, rows: list[dict[str, Any]], metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    import matplotlib.pyplot as plt

    configure_figure_style()
    figures = []
    # Risk-coverage
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.17, right=0.97, top=0.95, bottom=0.35)
    for split, style in (("design_validation", "o-"), ("evaluation_blind", "s--")):
        items = [m for m in metrics if m["method"] == "candidate_composite" and m["split"] == split and m["coverage"] is not None]
        items.sort(key=lambda m: float(m["coverage"]))
        ax.plot([m["coverage"] for m in items], [m["false_reliable_joint_rate"] for m in items], style, markersize=3.0, label=split)
    ax.set_xlabel("accepted coverage")
    ax.set_ylabel("false-reliable rate (joint)")
    ax.legend(frameon=False, loc="upper left")
    figures.append(save_figure(fig, output_dir, "fig10_risk_coverage", "Figure 10.1. Risk-coverage curves for the candidate composite diagnostic on validation design and blind evaluation observations."))
    # Grade counts
    grades = sorted({r["candidate_grade"] for r in rows})
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.20, right=0.97, top=0.95, bottom=0.42)
    x = np.arange(len(grades))
    width = 0.36
    for offset, split in ((-width / 2, "design_validation"), (width / 2, "evaluation_blind")):
        vals = [sum(r["split"] == split and r["candidate_grade"] == g for r in rows) for g in grades]
        ax.bar(x + offset, vals, width=width, label=split)
    ax.set_xticks(x)
    ax.set_xticklabels([g.replace("_", "\n") for g in grades], fontsize=6)
    ax.set_ylabel("observation count")
    ax.legend(frameon=False, fontsize=7)
    figures.append(save_figure(fig, output_dir, "fig10_grades", "Figure 10.2. Candidate diagnostic grades on the design validation and blind evaluation observations."))
    # Uncertainty vs error
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.17, right=0.88, top=0.95, bottom=0.35)
    for split, marker in (("design_validation", "o"), ("evaluation_blind", "s")):
        subset = [r for r in rows if r["split"] == split and r.get("fisher_std_log_ne") is not None and r.get("ne_relative_error") is not None]
        ax.scatter([r["fisher_std_log_ne"] for r in subset], [r["ne_relative_error"] for r in subset], s=10, facecolors="none", marker=marker, label=split)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel(r"local Fisher relative std of $n_{\mathrm{e}}$")
    ax.set_ylabel(r"actual relative error of $n_{\mathrm{e}}$")
    ax.legend(frameon=False, fontsize=7)
    figures.append(save_figure(fig, output_dir, "fig10_uncertainty_error", "Figure 10.3. Local Fisher relative standard deviation of electron density versus actual relative error for candidate diagnostics."))
    # Nuisance inflation
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.17, right=0.97, top=0.95, bottom=0.35)
    vals = [r["max_nuisance_inflation"] for r in rows if r.get("max_nuisance_inflation") is not None]
    ax.hist(vals, bins=18)
    ax.set_xlabel("maximum nuisance standard-deviation inflation")
    ax.set_ylabel("observation count")
    figures.append(save_figure(fig, output_dir, "fig10_nuisance_inflation", "Figure 10.4. Distribution of maximum nuisance-parameter standard-deviation inflation across fitted observations."))
    return figures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    summary = run_audit(args.run_id, workers=args.workers)
    print(json.dumps({
        "milestone": summary["milestone"], "run_id": summary["run_id"],
        "elapsed_s": summary["elapsed_s"],
        "baseline_eval": summary["baseline_residual_gate"],
        "candidate_eval": summary["candidate_evaluation_snapshot"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
