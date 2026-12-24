# ruff: noqa: E501
"""ATM-09: pixel observation statistics, ATM-06 exposure correction and inversion method comparison.

Research-only experiment: uses the existing aligned CR forward model and a linear
line-to-pixel instrument transfer matrix; new statistical objectives are isolated here
and are not promoted to production gates or algorithms.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import least_squares, minimize

from arspectwin.identifiability.local import fisher_diagnostics
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import compute_atm01_spectra, solve_atm01_steady
from scripts.atm08_13_common import (
    DARK_RATE_DEFAULT,
    FULL_WELL_DEFAULT,
    MODEL_NE_MAX,
    MODEL_NE_MIN,
    MODEL_TE_MAX,
    MODEL_TE_MIN,
    PIXEL_BAND_NM,
    PIXEL_COUNT,
    READ_NOISE_DEFAULT,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    ROOT,
    _build_pixel_instrument,
    aligned_dataset,
    configure_figure_style,
    default_pixel_model,
    exposure_for_target_snr,
    historical_cases,
    instrument_audit,
    model_identity,
    model_variance,
    new_run_dir,
    nominal_model,
    pixel_expected_counts,
    save_figure,
    simulate_pixel_observation,
    write_csv,
    write_json,
)

BOUNDS = ((MODEL_TE_MIN, MODEL_TE_MAX), (MODEL_NE_MIN, MODEL_NE_MAX))
LOG_BOUNDS = np.asarray(
    [[math.log(MODEL_TE_MIN), math.log(MODEL_NE_MIN)],
     [math.log(MODEL_TE_MAX), math.log(MODEL_NE_MAX)]],
    dtype=np.float64,
)
STARTS = ((2.0, 1.0e17), (1.3, 3.0e16), (3.0, 3.0e17), (1.5, 1.0e19))
ACC_TE = 0.10
ACC_NE = 0.25
MAX_EVALUATIONS = 80
_DICT_BUNDLE: dict[str, Any] = {}


def _pixel_predict(x: np.ndarray, matrix: np.ndarray, instrument: Any) -> np.ndarray:
    te = float(math.exp(float(x[0])))
    ne = float(math.exp(float(x[1])))
    te = min(max(te, MODEL_TE_MIN), MODEL_TE_MAX)
    ne = min(max(ne, MODEL_NE_MIN), MODEL_NE_MAX)
    vec = nominal_model().vector(te, ne)
    total, _ = pixel_expected_counts(vec, matrix, instrument)
    return total


def _dictionary_grid(matrix: np.ndarray, instrument: Any) -> dict[str, Any]:
    key = "grid"
    if key not in _DICT_BUNDLE:
        te_grid = np.geomspace(MODEL_TE_MIN, MODEL_TE_MAX, 11)
        ne_grid = np.geomspace(MODEL_NE_MIN, MODEL_NE_MAX, 13)
        preds = np.empty((te_grid.size, ne_grid.size, matrix.shape[0]), dtype=np.float64)
        for i, te in enumerate(te_grid):
            for j, ne in enumerate(ne_grid):
                preds[i, j] = _pixel_predict(np.array([math.log(te), math.log(ne)]), matrix, instrument)
        _DICT_BUNDLE[key] = {"te": te_grid, "ne": ne_grid, "pred": preds}
    return _DICT_BUNDLE[key]


def _local_fisher_covariance(
    x: np.ndarray, matrix: np.ndarray, instrument: Any, variance_choice: str,
    observed_variance: np.ndarray, valid: np.ndarray,
) -> dict[str, Any]:
    step = 1.0e-4
    jac_cols = []
    for index in range(2):
        xp = x.copy()
        xm = x.copy()
        xp[index] += step
        xm[index] -= step
        jac_cols.append(( _pixel_predict(xp, matrix, instrument) - _pixel_predict(xm, matrix, instrument) ) / (2 * step))
    jac = np.column_stack(jac_cols)
    pred = _pixel_predict(x, matrix, instrument)
    if variance_choice == "observed":
        var = observed_variance
    elif variance_choice == "model":
        var = model_variance(pred, instrument)
    elif variance_choice == "poisson":
        var = np.maximum(pred, 1.0e-9)
    else:
        raise ValueError(variance_choice)
    weighted = jac[valid] / np.sqrt(np.maximum(var[valid], 1.0e-12))[:, None]
    fisher = fisher_diagnostics(weighted, relative_threshold=1.0e-8)
    if fisher.covariance is None:
        return {
            "rank": int(fisher.numerical_rank),
            "condition_number": None if not math.isfinite(float(fisher.condition_number)) else float(fisher.condition_number),
            "std_log_te": None, "std_log_ne": None, "corr_te_ne": None,
            "full_rank": False,
        }
    cov = np.asarray(fisher.covariance, dtype=np.float64)
    std_te = float(math.sqrt(max(cov[0, 0], 0.0)))
    std_ne = float(math.sqrt(max(cov[1, 1], 0.0)))
    corr = float(cov[0, 1] / max(std_te * std_ne, 1.0e-30))
    return {
        "rank": int(fisher.numerical_rank),
        "condition_number": float(fisher.condition_number),
        "std_log_te": std_te,
        "std_log_ne": std_ne,
        "corr_te_ne": corr,
        "full_rank": bool(fisher.numerical_rank == 2),
    }


def _fit_wls(
    obs: np.ndarray, observed_variance: np.ndarray, valid: np.ndarray,
    matrix: np.ndarray, instrument: Any, x0: np.ndarray, max_nfev: int,
) -> tuple[np.ndarray, bool, int, bool]:
    sigma = np.sqrt(np.maximum(observed_variance[valid], 1.0e-12))
    target = obs[valid]
    def residual(x: np.ndarray) -> np.ndarray:
        return (_pixel_predict(x, matrix, instrument)[valid] - target) / sigma
    result = least_squares(
        residual, x0, bounds=(LOG_BOUNDS[0], LOG_BOUNDS[1]),
        method="trf", max_nfev=max_nfev, xtol=1.0e-5, ftol=1.0e-5, gtol=1.0e-5,
    )
    boundary = bool(np.any(x0 <= LOG_BOUNDS[0] + 1e-12) or np.any(x0 >= LOG_BOUNDS[1] - 1e-12))
    return np.asarray(result.x), bool(result.success), int(result.nfev), boundary


def _fit_log(obs, observed_variance, valid, matrix, instrument, x0, max_nfev):
    obs_eff = np.maximum(obs[valid], 0.5)
    sigma_log = np.sqrt(obs_eff + instrument.read_noise_std_counts ** 2) / obs_eff
    target = np.log(obs_eff)
    def residual(x):
        pred = np.maximum(_pixel_predict(x, matrix, instrument)[valid], 1.0e-12)
        return (np.log(pred) - target) / sigma_log
    result = least_squares(
        residual, x0, bounds=(LOG_BOUNDS[0], LOG_BOUNDS[1]),
        method="trf", max_nfev=max_nfev, xtol=1.0e-5, ftol=1.0e-5, gtol=1.0e-5,
    )
    return np.asarray(result.x), bool(result.success), int(result.nfev)


def _fit_poisson(obs, valid, matrix, instrument, x0):
    obs_pos = np.maximum(obs[valid], 0.0)
    def nll(x):
        pred = np.maximum(_pixel_predict(x, matrix, instrument)[valid], 1.0e-9)
        return float(np.sum(pred - obs_pos * np.log(pred)))
    result = minimize(
        nll, x0, method="L-BFGS-B", bounds=list(zip(LOG_BOUNDS[0], LOG_BOUNDS[1], strict=True)),
        options={"maxiter": 60, "ftol": 1.0e-9, "gtol": 1.0e-5},
    )
    return np.asarray(result.x), bool(result.success), int(result.nfev)


def _fit_mixed(obs, valid, matrix, instrument, x0):
    target = obs[valid]
    def nll(x):
        pred = _pixel_predict(x, matrix, instrument)[valid]
        var = np.maximum(pred, 0.0) + instrument.read_noise_std_counts ** 2
        return float(0.5 * np.sum((pred - target) ** 2 / var + np.log(2.0 * math.pi * var)))
    result = minimize(
        nll, x0, method="L-BFGS-B", bounds=list(zip(LOG_BOUNDS[0], LOG_BOUNDS[1], strict=True)),
        options={"maxiter": 60, "ftol": 1.0e-9, "gtol": 1.0e-5},
    )
    return np.asarray(result.x), bool(result.success), int(result.nfev)


def _fit_dictionary(obs, observed_variance, valid, matrix, instrument, max_nfev):
    grid = _dictionary_grid(matrix, instrument)
    sigma2 = np.maximum(observed_variance[valid], 1.0e-12)
    obs_valid = obs[valid]
    best = None
    for i, te in enumerate(grid["te"]):
        for j, ne in enumerate(grid["ne"]):
            pred = grid["pred"][i, j][valid]
            chi2 = float(np.sum((pred - obs_valid) ** 2 / sigma2))
            if best is None or chi2 < best[0]:
                best = (chi2, float(te), float(ne))
    assert best is not None
    x0 = np.array([math.log(best[1]), math.log(best[2])])
    x, ok, nfev, _ = _fit_wls(obs, observed_variance, valid, matrix, instrument, x0, max_nfev)
    return x, ok, nfev + int(grid["te"].size * grid["ne"].size)


def _fit_multistart(obs, observed_variance, valid, matrix, instrument, max_nfev):
    best = None
    total_evals = 0
    converged = False
    for start in STARTS:
        x0 = np.array([math.log(start[0]), math.log(start[1])])
        x, ok, nfev, _ = _fit_wls(obs, observed_variance, valid, matrix, instrument, x0, max_nfev)
        total_evals += nfev
        pred = _pixel_predict(x, matrix, instrument)[valid]
        sigma2 = np.maximum(observed_variance[valid], 1.0e-12)
        chi2 = float(np.sum((pred - obs[valid]) ** 2 / sigma2))
        if best is None or (ok and (not best[1] or chi2 < best[2])) or (not best[1] and chi2 < best[2]):
            best = (x, ok, chi2)
        converged = converged or ok
    assert best is not None
    return best[0], converged, total_evals


def _evaluate_fit(
    task: dict[str, Any], method: str, x: np.ndarray, success: bool, evals: int, variance_choice: str,
) -> dict[str, Any]:
    matrix = task["matrix"]
    instrument = task["instrument"]
    valid = task["valid"]
    truth_te = float(task["truth_te"])
    truth_ne = float(task["truth_ne"])
    est_te = float(math.exp(float(x[0])))
    est_ne = float(math.exp(float(x[1])))
    te_err = abs(est_te - truth_te) / truth_te
    ne_err = abs(est_ne - truth_ne) / truth_ne
    boundary = bool(
        np.any(x <= LOG_BOUNDS[0] + 1.0e-6) or np.any(x >= LOG_BOUNDS[1] - 1.0e-6)
    )
    fisher = _local_fisher_covariance(
        x, matrix, instrument, variance_choice, task["observed_variance"], valid,
    )
    if fisher["std_log_te"] is not None and fisher["std_log_ne"] is not None:
        log_truth_te = math.log(truth_te)
        log_truth_ne = math.log(truth_ne)
        std_te = float(fisher["std_log_te"])
        std_ne = float(fisher["std_log_ne"])
        cov1_te = abs(log_truth_te - math.log(est_te)) <= std_te
        cov1_ne = abs(log_truth_ne - math.log(est_ne)) <= std_ne
        cov95_te = abs(log_truth_te - math.log(est_te)) <= 1.96 * std_te
        cov95_ne = abs(log_truth_ne - math.log(est_ne)) <= 1.96 * std_ne
    else:
        cov1_te = cov1_ne = cov95_te = cov95_ne = None
    accuracy_pass = bool(
        success and not boundary and fisher["full_rank"] and te_err <= ACC_TE and ne_err <= ACC_NE
    )
    if not success or boundary:
        attribution = "optimizer_or_numerical_failure"
    elif not fisher["full_rank"] or (fisher["condition_number"] or 0.0) > 1.0e8:
        attribution = "information_insufficient_local_rank_or_conditioning"
    elif not accuracy_pass:
        attribution = "converged_inaccurate_model_mismatch_or_bias"
    else:
        attribution = "accurate_converged"
    return {
        "sample_id": task["sample_id"],
        "split": task["split"],
        "layer": task["layer"],
        "noise_realization_label": task["noise_label"],
        "method": method,
        "variance_model_used": variance_choice,
        "truth_temperature_eV": truth_te,
        "truth_density_m3": truth_ne,
        "estimated_temperature_eV": est_te,
        "estimated_density_m3": est_ne,
        "signed_relative_bias_temperature": (est_te - truth_te) / truth_te,
        "signed_relative_bias_density": (est_ne - truth_ne) / truth_ne,
        "relative_error_temperature": te_err,
        "relative_error_density": ne_err,
        "accuracy_pass": accuracy_pass,
        "converged": bool(success),
        "boundary": boundary,
        "evaluations": int(evals),
        "fisher_rank": fisher["rank"],
        "fisher_condition_number": fisher["condition_number"],
        "fisher_std_log_te": fisher["std_log_te"],
        "fisher_std_log_ne": fisher["std_log_ne"],
        "fisher_corr_te_ne": fisher["corr_te_ne"],
        "coverage_1sigma_te": cov1_te,
        "coverage_1sigma_ne": cov1_ne,
        "coverage_95pct_te": cov95_te,
        "coverage_95pct_ne": cov95_ne,
        "error_attribution": attribution,
    }


def _run_case_task(task: dict[str, Any]) -> list[dict[str, Any]]:
    matrix = task["matrix"]
    instrument = task["instrument"]
    obs = task["obs"]
    observed_variance = task["observed_variance"]
    valid = task["valid"]
    x0 = np.array([math.log(2.0), math.log(1.0e17)])
    rows = []
    x, ok, evals, _ = _fit_wls(obs, observed_variance, valid, matrix, instrument, x0, MAX_EVALUATIONS)
    rows.append(_evaluate_fit(task, "wls_observed", x, ok, evals, "observed"))
    x, ok, evals = _fit_log(obs, observed_variance, valid, matrix, instrument, x0, MAX_EVALUATIONS)
    rows.append(_evaluate_fit(task, "log_gaussian", x, ok, evals, "observed"))
    x, ok, evals = _fit_poisson(obs, valid, matrix, instrument, x0)
    rows.append(_evaluate_fit(task, "poisson_mle", x, ok, evals, "poisson"))
    x, ok, evals = _fit_mixed(obs, valid, matrix, instrument, x0)
    rows.append(_evaluate_fit(task, "mixed_readout_model_variance", x, ok, evals, "model"))
    x, ok, evals = _fit_dictionary(obs, observed_variance, valid, matrix, instrument, 60)
    rows.append(_evaluate_fit(task, "dictionary_guided_local", x, ok, evals, "observed"))
    x, ok, evals = _fit_multistart(obs, observed_variance, valid, matrix, instrument, 60)
    rows.append(_evaluate_fit(task, "multistart_global_retention", x, ok, evals, "observed"))
    return rows


def _summarize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    summary = []
    methods = sorted({row["method"] for row in rows})
    for method in methods:
        for split_filter in ("all", "blind", "heldout_region"):
            subset = [row for row in rows if row["method"] == method and (split_filter == "all" or row["split"] == split_filter)]
            if not subset:
                continue
            te_abs = np.array([row["relative_error_temperature"] for row in subset])
            ne_abs = np.array([row["relative_error_density"] for row in subset])
            te_signed = np.array([row["signed_relative_bias_temperature"] for row in subset])
            ne_signed = np.array([row["signed_relative_bias_density"] for row in subset])
            cov_keys = ("coverage_1sigma_te", "coverage_1sigma_ne", "coverage_95pct_te", "coverage_95pct_ne")
            cov_values = {}
            for key in cov_keys:
                vals = [bool(row[key]) for row in subset if row[key] is not None]
                cov_values[key] = sum(vals) / len(vals) if vals else None
            summary.append({
                "method": method,
                "split_filter": split_filter,
                "count": len(subset),
                "converged_rate": sum(bool(row["converged"]) for row in subset) / len(subset),
                "boundary_rate": sum(bool(row["boundary"]) for row in subset) / len(subset),
                "accuracy_pass_rate": sum(bool(row["accuracy_pass"]) for row in subset) / len(subset),
                "mean_signed_bias_temperature": float(np.mean(te_signed)),
                "mean_signed_bias_density": float(np.mean(ne_signed)),
                "rmse_temperature": float(np.sqrt(np.mean(te_abs ** 2))),
                "rmse_density": float(np.sqrt(np.mean(ne_abs ** 2))),
                "median_abs_error_temperature": float(np.median(te_abs)),
                "median_abs_error_density": float(np.median(ne_abs)),
                "p95_abs_error_temperature": float(np.percentile(te_abs, 95)),
                "p95_abs_error_density": float(np.percentile(ne_abs, 95)),
                "mean_evaluations": float(np.mean([row["evaluations"] for row in subset])),
                "median_evaluations": float(np.median([row["evaluations"] for row in subset])),
                **cov_values,
                "optimizer_failure_rate": sum(row["error_attribution"] == "optimizer_or_numerical_failure" for row in subset) / len(subset),
                "information_limited_rate": sum(row["error_attribution"] == "information_insufficient_local_rank_or_conditioning" for row in subset) / len(subset),
                "model_bias_rate": sum(row["error_attribution"] == "converged_inaccurate_model_mismatch_or_bias" for row in subset) / len(subset),
                "accurate_converged_rate": sum(row["error_attribution"] == "accurate_converged" for row in subset) / len(subset),
            })
    return summary


def _noise_and_exposure_audit(matrix: np.ndarray, instrument: Any) -> dict[str, Any]:
    audit = instrument_audit(instrument, matrix, nominal_model())
    reference = nominal_model().vector(REFERENCE_TE, REFERENCE_NE)
    total, signal = pixel_expected_counts(reference, matrix, instrument)
    base_instrument = _build_pixel_instrument(
        exposure_s=1.0, dark_rate_counts_s=DARK_RATE_DEFAULT, read_noise_std_counts=READ_NOISE_DEFAULT,
        full_well_counts=FULL_WELL_DEFAULT, band_nm=PIXEL_BAND_NM, pixel_count=PIXEL_COUNT,
    )
    # Corrected exposure uses the same read noise as the simulation (2.0 counts); old bug used 0.
    total_ref, signal_ref = pixel_expected_counts(reference, matrix, base_instrument)
    peak_rate = float(np.max(signal_ref))
    corrected_exposure = exposure_for_target_snr(peak_rate, DARK_RATE_DEFAULT, READ_NOISE_DEFAULT, 50.0)
    buggy_exposure = exposure_for_target_snr(peak_rate, DARK_RATE_DEFAULT, 0.0, 50.0)
    corrected_inst = _build_pixel_instrument(
        exposure_s=corrected_exposure, dark_rate_counts_s=DARK_RATE_DEFAULT,
        read_noise_std_counts=READ_NOISE_DEFAULT, full_well_counts=FULL_WELL_DEFAULT,
        band_nm=PIXEL_BAND_NM, pixel_count=PIXEL_COUNT,
    )
    corrected_total, corrected_signal = pixel_expected_counts(reference, matrix, corrected_inst)
    expected_snr = float(np.max(corrected_signal / np.sqrt(corrected_total + READ_NOISE_DEFAULT ** 2)))
    sim_a = simulate_pixel_observation(reference, matrix, corrected_inst, seed=101)
    sim_b = simulate_pixel_observation(reference, matrix, corrected_inst, seed=101)
    reproducibility = bool(np.array_equal(sim_a["sampled"], sim_b["sampled"]))
    observed_snr = float(np.max(sim_a["sampled"] / np.sqrt(np.maximum(sim_a["sampled"], 0.0) + READ_NOISE_DEFAULT ** 2)))
    # Stress saturation mask check with a small full well.
    stress_inst = _build_pixel_instrument(exposure_s=1.0, full_well_counts=500.0)
    stress = simulate_pixel_observation(reference, matrix, stress_inst, seed=202)
    # Full forward validation at reference (single condition; matrix is linear approximation).
    dataset = aligned_dataset()
    steady = solve_atm01_steady(dataset, electron_temperature_eV=REFERENCE_TE, electron_density_m3=REFERENCE_NE, total_argon_m3=REFERENCE_TOTAL_AR)
    from arspectwin.simulate.ar_coupled_theory import build_atm01_source_grid
    edges = instrument.pixel_edges_m
    grid = np.asarray(build_atm01_source_grid(
        dataset, lower_m=float(edges[0]), upper_m=float(edges[-1]),
        gaussian_sigma_m=0.04e-9, lorentz_hwhm_m=0.01e-9,
        sampling_fwhm_m=float(np.max(instrument.ilsf_fwhm_m)),
    ), dtype=np.float64)
    spectra = compute_atm01_spectra(
        dataset, steady.state_ids, steady.population_m3, grid,
        line_of_sight_m=0.05, gaussian_sigma_m=0.04e-9, lorentz_hwhm_m=0.01e-9,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    from arspectwin.instrument.general import simulate_general_spectrometer
    full = np.asarray(simulate_general_spectrometer(
        grid, np.asarray(spectra.mixed.spectral_density_W_m2_sr_m), instrument,
        wavelength_medium=WavelengthMedium.VACUUM,
    ).expected_linear_counts, dtype=np.float64)
    approx = total_ref
    return {
        **audit,
        "oracle_variance_mean": float(np.mean(sim_a["oracle_variance"])),
        "observed_variance_mean": float(np.mean(sim_a["observed_variance"])),
        "model_variance_mean": float(np.mean(model_variance(total_ref, instrument))),
        "variance_definitions": {
            "oracle": "truth expected total counts + read_noise_std^2",
            "observed": "max(observed counts,0) + read_noise_std^2",
            "model": "max(model predicted total counts,0) + read_noise_std^2",
        },
        "noise_reproducible_same_seed": reproducibility,
        "bad_pixel_count": int(np.count_nonzero(stress["bad_pixel_mask"])),
        "main_saturation_mask_count": int(np.count_nonzero(sim_a["saturated_mask"])),
        "stress_full_well_500_saturated_pixel_count": int(np.count_nonzero(stress["saturated_mask"])),
        "stress_full_well_500_valid_pixel_count": int(np.count_nonzero(stress["valid_mask"])),
        "exposure_audit": {
            "reference_peak_signal_rate_counts_s": peak_rate,
            "target_snr": 50.0,
            "actual_read_noise_std_counts": READ_NOISE_DEFAULT,
            "old_buggy_exposure_using_zero_read_noise_s": buggy_exposure,
            "corrected_exposure_s": corrected_exposure,
            "exposure_relative_change_due_to_bug": (corrected_exposure - buggy_exposure) / buggy_exposure,
            "achieved_expected_peak_snr": expected_snr,
            "achieved_sampled_peak_snr_seed101": observed_snr,
            "atm06_issue": "ATM-06 derived exposure with read_noise 0.0 but simulated with read noise 2.0 counts; ATM-09 uses consistent 2.0 counts and records achieved SNR.",
        },
        "matrix_vs_full_forward_reference_total_relative_difference": float((approx.sum() - full.sum()) / max(full.sum(), 1e-30)),
        "matrix_vs_full_forward_reference_sum_approx": float(approx.sum()),
        "matrix_vs_full_forward_reference_sum_full": float(full.sum()),
    }


def _build_figures(output_dir: Path, rows: list[dict[str, Any]], summary: list[dict[str, Any]], audit: dict[str, Any]) -> list[dict[str, Any]]:
    import matplotlib.pyplot as plt

    configure_figure_style()
    figures: list[dict[str, Any]] = []
    # Fig 1 method RMSE and coverage
    methods = [item["method"] for item in summary if item["split_filter"] == "blind"]
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.16, right=0.97, top=0.92, bottom=0.38, wspace=0.35)
    x = np.arange(len(methods))
    te_rmse = [next(item for item in summary if item["method"] == m and item["split_filter"] == "blind")["rmse_temperature"] for m in methods]
    ne_rmse = [next(item for item in summary if item["method"] == m and item["split_filter"] == "blind")["rmse_density"] for m in methods]
    axes[0].bar(x - 0.18, te_rmse, width=0.36, label=r"$T_{\mathrm{e}}$")
    axes[0].bar(x + 0.18, ne_rmse, width=0.36, label=r"$n_{\mathrm{e}}$")
    axes[0].set_yscale("log")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([m.replace("_", "\n") for m in methods], fontsize=6)
    axes[0].set_ylabel("RMSE relative error")
    axes[0].legend(frameon=False)
    axes[1].bar(x - 0.18, [next(item for item in summary if item["method"] == m and item["split_filter"] == "blind")["accuracy_pass_rate"] for m in methods], width=0.36, label="accuracy pass")
    axes[1].bar(x + 0.18, [next(item for item in summary if item["method"] == m and item["split_filter"] == "blind")["converged_rate"] for m in methods], width=0.36, label="converged")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels([m.replace("_", "\n") for m in methods], fontsize=6)
    axes[1].set_ylim(0.0, 1.05)
    axes[1].set_ylabel("rate")
    axes[1].legend(frameon=False, loc="lower right")
    figures.append(save_figure(
        fig, output_dir, "fig09_method_metrics",
        "Figure 9.1. Blind-test pixel-observation inversion method comparison: relative RMSE, accuracy pass and convergence rates across six statistical methods.",
    ))
    # Fig 2 bias vs method
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.17, right=0.97, top=0.92, bottom=0.38, wspace=0.35)
    for ax, key, label in (
        (axes[0], "mean_signed_bias_temperature", r"mean signed $T_{\mathrm{e}}$ bias"),
        (axes[1], "mean_signed_bias_density", r"mean signed $n_{\mathrm{e}}$ bias"),
    ):
        vals = [next(item for item in summary if item["method"] == m and item["split_filter"] == "blind")[key] for m in methods]
        ax.axhline(0.0, color="#686868", linewidth=0.6)
        ax.bar(x, vals, width=0.55)
        ax.set_xticks(x)
        ax.set_xticklabels([m.replace("_", "\n") for m in methods], fontsize=6)
        ax.set_ylabel(label)
    figures.append(save_figure(
        fig, output_dir, "fig09_method_bias",
        "Figure 9.2. Mean signed relative bias in electron temperature and density for each inversion method on the historical 26 blind cases with two noise realizations.",
    ))
    # Fig 3 variance separation and exposure audit
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.15, right=0.97, top=0.95, bottom=0.34)
    labels = ["oracle", "observed", "model"]
    vals = [audit["oracle_variance_mean"], audit["observed_variance_mean"], audit["model_variance_mean"]]
    ax.bar(labels, vals)
    ax.set_ylabel("mean pixel variance (counts$^2$)")
    figures.append(save_figure(
        fig, output_dir, "fig09_variance_separation",
        "Figure 9.3. Mean oracle, observed-data and model-predicted pixel variances at the reference condition used by the ATM-09 pixel observation audit.",
    ))
    # Fig 4 error attribution fractions
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.17, right=0.97, top=0.95, bottom=0.42)
    attrs = ["accurate_converged_rate", "model_bias_rate", "information_limited_rate", "optimizer_failure_rate"]
    bottom = np.zeros(len(methods))
    for attr in attrs:
        vals = np.array([next(item for item in summary if item["method"] == m and item["split_filter"] == "blind")[attr] for m in methods])
        ax.bar(x, vals, bottom=bottom, width=0.55, label=attr.replace("_rate", ""))
        bottom += vals
    ax.set_xticks(x)
    ax.set_xticklabels([m.replace("_", "\n") for m in methods], fontsize=6)
    ax.set_ylabel("fraction")
    ax.set_ylim(0.0, 1.02)
    ax.legend(frameon=False, fontsize=6, loc="upper center", bbox_to_anchor=(0.5, -0.30), ncol=2)
    figures.append(save_figure(
        fig, output_dir, "fig09_error_attribution",
        "Figure 9.4. Fractions of accurate-converged, model-bias, information-limited and optimizer/numerical-failure outcomes for each method on blind cases.",
    ))
    return figures


def run_audit(run_id: str | None = None, *, workers: int = 4) -> dict[str, Any]:
    run_id, output_dir = new_run_dir("atm09", run_id)
    started = time.perf_counter()
    instrument, matrix = default_pixel_model()
    audit = _noise_and_exposure_audit(matrix, instrument)
    blind_cases = historical_cases("blind")
    # Reserved unseen parameter region (4 conditions x 2 noise labels, nominal model).
    heldout_specs = [
        ("reserved_nominal_1", 3.6, 2.5e17),
        ("reserved_nominal_2", 3.8, 3.5e17),
        ("reserved_nominal_3", 4.1, 4.0e17),
        ("reserved_nominal_4", 3.3, 2.2e17),
    ]
    observation_tasks = []
    for case in blind_cases:
        truth_te = float(case["truth_temperature_eV"])
        truth_ne = float(case["truth_density_m3"])
        vector = np.asarray(case["truth_vector"], dtype=np.float64)
        for noise_label in (101, 102):
            seed = int(hashlib.sha256(
                f"{case['sample_id']}|seed{noise_label}".encode()
            ).hexdigest()[:8], 16)
            sim = simulate_pixel_observation(vector, matrix, instrument, seed=seed)
            obs = sim["sampled"]
            valid = sim["valid_mask"]
            observation_tasks.append({
                "sample_id": case["sample_id"],
                "split": "blind",
                "layer": case["layer"],
                "noise_label": noise_label,
                "truth_te": truth_te,
                "truth_ne": truth_ne,
                "obs": obs,
                "valid": valid,
                "observed_variance": sim["observed_variance"],
                "oracle_variance": sim["oracle_variance"],
                "matrix": matrix,
                "instrument": instrument,
            })
    for label, truth_te, truth_ne in heldout_specs:
        vector = nominal_model().vector(truth_te, truth_ne)
        for noise_label in (101, 102):
            seed = int(hashlib.sha256(f"{label}|seed{noise_label}".encode()).hexdigest()[:8], 16)
            sim = simulate_pixel_observation(vector, matrix, instrument, seed=seed)
            observation_tasks.append({
                "sample_id": label,
                "split": "heldout_region",
                "layer": "reserved_nominal_unseen_region",
                "noise_label": noise_label,
                "truth_te": truth_te,
                "truth_ne": truth_ne,
                "obs": sim["sampled"],
                "valid": sim["valid_mask"],
                "observed_variance": sim["observed_variance"],
                "oracle_variance": sim["oracle_variance"],
                "matrix": matrix,
                "instrument": instrument,
            })
    rows: list[dict[str, Any]] = []
    if workers > 1:
        with ProcessPoolExecutor(max_workers=int(workers)) as pool:
            for chunk in pool.map(_run_case_task, observation_tasks):
                rows.extend(chunk)
    else:
        for task in observation_tasks:
            rows.extend(_run_case_task(task))
    summary = _summarize(rows)
    write_csv(output_dir / "atm09_method_results.csv", rows)
    write_csv(output_dir / "atm09_method_summary.csv", summary)
    write_json(output_dir / "atm09_noise_exposure_audit.json", audit)
    figures = _build_figures(output_dir, rows, summary, audit)
    elapsed = time.perf_counter() - started
    run_summary = {
        "milestone": "ATM-09",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": elapsed,
        "model_identity_sha256": model_identity(),
        "evidence_level": "E3",
        "production_modified": False,
        "method_count": len({row["method"] for row in rows}),
        "observation_count": len(observation_tasks),
        "blind_historical_cases": len(blind_cases),
        "noise_realization_labels": [101, 102],
        "methods": sorted({row["method"] for row in rows}),
        "matrix_full_forward_total_relative_difference": audit["matrix_vs_full_forward_reference_total_relative_difference"],
        "figures": figures,
        "exposure_correction_summary": audit["exposure_audit"],
        "accuracy_tolerance_temperature": ACC_TE,
        "accuracy_tolerance_density": ACC_NE,
    }
    write_json(output_dir / "summary.json", run_summary)
    return run_summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    summary = run_audit(args.run_id, workers=args.workers)
    print(json.dumps({
        "milestone": summary["milestone"],
        "run_id": summary["run_id"],
        "elapsed_s": summary["elapsed_s"],
        "observation_count": summary["observation_count"],
        "method_count": summary["method_count"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
