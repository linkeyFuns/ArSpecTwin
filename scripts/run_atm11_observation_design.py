# ruff: noqa: E501
"""ATM-11: fixed-resource optimal OES observation design and nonlinear validation.

Research-only Fisher design calculations using the existing aligned forward model;
new design metrics and nonlinear validation fittings are isolated from production.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import least_squares

from scripts.atm08_13_common import (
    MODEL_NE_MAX,
    MODEL_NE_MIN,
    MODEL_TE_MAX,
    MODEL_TE_MIN,
    REFERENCE_NE,
    REFERENCE_TE,
    ROOT,
    configure_figure_style,
    extended_line_ids,
    extended_line_vector,
    line_table_for,
    model_identity,
    new_run_dir,
    save_figure,
    write_csv,
    write_json,
)

SCALE_COUNTS_PER_RADIANCE = 1.0e7
READ_NOISE = 2.0
DARK_RATE = 0.2
PHOTON_BUDGET = 2000.0
FIXED_EXPOSURE = 1.0
NONLINEAR_DRAWS = 150
_STATE: dict[str, Any] = {}


def _line_metadata() -> dict[str, Any]:
    if "line_meta" not in _STATE:
        ids = list(extended_line_ids())
        table = line_table_for(REFERENCE_TE, REFERENCE_NE)
        lookup = {str(row["transition_id"]): row for row in table}
        wavelengths = np.asarray([float(lookup[item]["wavelength_nm"]) for item in ids], dtype=np.float64)
        species = np.asarray([
            str(lookup[item]["species"]) for item in ids
        ], dtype=object)
        vector = extended_line_vector(REFERENCE_TE, REFERENCE_NE)
        _STATE["line_meta"] = {
            "ids": ids, "wavelengths_nm": wavelengths, "species": species,
            "reference_vector": vector,
        }
    return _STATE["line_meta"]


def _log_sensitivity() -> np.ndarray:
    if "sensitivity" not in _STATE:
        meta = _line_metadata()
        step = 1.0e-4
        v = meta["reference_vector"]
        v_te_p = extended_line_vector(REFERENCE_TE * math.exp(step), REFERENCE_NE)
        v_te_m = extended_line_vector(REFERENCE_TE * math.exp(-step), REFERENCE_NE)
        v_ne_p = extended_line_vector(REFERENCE_TE, REFERENCE_NE * math.exp(step))
        v_ne_m = extended_line_vector(REFERENCE_TE, REFERENCE_NE * math.exp(-step))
        jac = np.column_stack((
            (v_te_p - v_te_m) / (2 * step),
            (v_ne_p - v_ne_m) / (2 * step),
        ))
        _STATE["sensitivity"] = np.where(
            v[:, None] > 0.0, jac / np.maximum(v[:, None], 1e-300), 0.0,
        )
    return _STATE["sensitivity"]


def _fisher_metrics(fisher: np.ndarray, *, exposure_s: float, total_signal_counts: float, channel_count: int) -> dict[str, Any]:
    fisher = np.asarray(fisher, dtype=np.float64)
    if fisher.shape != (2, 2) or not np.all(np.isfinite(fisher)):
        return {"rank": 0, "D_opt_logdet": None, "E_opt_min_eig": None, "A_opt_trace_cov": None, "relative_std_te": None, "relative_std_ne": None, "weak_direction": None, "corr_te_ne": None, "exposure_s": exposure_s, "total_signal_counts": total_signal_counts, "channel_count": channel_count}
    eigvals, eigvecs = np.linalg.eigh(fisher)
    rank = int(np.sum(eigvals > 1e-10 * max(float(np.max(eigvals)), 1e-300)))
    det = float(np.linalg.det(fisher))
    if rank == 2 and det > 0:
        cov = np.linalg.inv(fisher)
        std_te = math.sqrt(max(float(cov[0, 0]), 0.0))
        std_ne = math.sqrt(max(float(cov[1, 1]), 0.0))
        d_opt = math.log(det)
        e_opt = float(eigvals[0])
        a_opt = float(np.trace(cov))
        weak = eigvecs[:, 0].tolist()
        corr = float(cov[0, 1] / max(std_te * std_ne, 1e-300))
    else:
        std_te = std_ne = None
        d_opt = None
        e_opt = float(eigvals[0]) if eigvals.size else None
        a_opt = None
        weak = None
        corr = None
    return {
        "rank": rank,
        "D_opt_logdet": d_opt,
        "D_opt_per_photon": None if d_opt is None or total_signal_counts <= 0 else d_opt / total_signal_counts,
        "D_opt_per_channel": None if d_opt is None or channel_count <= 0 else d_opt / channel_count,
        "E_opt_min_eig": e_opt,
        "E_opt_per_photon": None if e_opt is None or total_signal_counts <= 0 else e_opt / total_signal_counts,
        "A_opt_trace_cov": a_opt,
        "relative_std_te": std_te,
        "relative_std_ne": std_ne,
        "weak_direction_log_te": None if weak is None else weak[0],
        "weak_direction_log_ne": None if weak is None else weak[1],
        "weak_direction_te_fraction": None if weak is None else abs(weak[0]),
        "corr_te_ne": corr,
        "exposure_s": exposure_s,
        "total_signal_counts": total_signal_counts,
        "channel_count": channel_count,
    }


def _exposure_for_budget(rates: np.ndarray, budget_mode: str) -> float:
    total_rate = float(np.sum(np.maximum(rates, 0.0)))
    if budget_mode == "fixed_photon":
        if total_rate <= 0.0:
            raise ValueError("design has zero signal photon rate")
        return PHOTON_BUDGET / total_rate
    if budget_mode == "fixed_exposure":
        return FIXED_EXPOSURE
    raise ValueError(budget_mode)


def evaluate_line_design(indices: list[int], *, budget_mode: str = "fixed_photon") -> dict[str, Any]:
    meta = _line_metadata()
    L = np.asarray(meta["reference_vector"], dtype=np.float64)
    S = _log_sensitivity()
    rates = L * SCALE_COUNTS_PER_RADIANCE
    selected = sorted(set(int(i) for i in indices))
    sel_rates = rates[selected]
    exposure = _exposure_for_budget(sel_rates, budget_mode)
    counts = sel_rates * exposure
    dark = DARK_RATE * exposure
    variance = counts + dark + READ_NOISE ** 2
    fisher = np.zeros((2, 2), dtype=np.float64)
    for k, index in enumerate(selected):
        if variance[k] > 0:
            derivative = counts[k] * S[index]
            fisher += np.outer(derivative, derivative) / variance[k]
    metrics = _fisher_metrics(
        fisher, exposure_s=exposure, total_signal_counts=float(np.sum(counts)),
        channel_count=len(selected),
    )
    metrics["selected_line_indices"] = selected
    metrics["selected_line_ids"] = [meta["ids"][i] for i in selected]
    return metrics


def evaluate_ratio_design(pairs: list[tuple[int, int]], *, budget_mode: str = "fixed_photon") -> dict[str, Any]:
    meta = _line_metadata()
    L = np.asarray(meta["reference_vector"], dtype=np.float64)
    S = _log_sensitivity()
    rates = L * SCALE_COUNTS_PER_RADIANCE
    used = sorted({i for pair in pairs for i in pair})
    exposure = _exposure_for_budget(rates[used], budget_mode)
    counts = {i: float(rates[i] * exposure) for i in used}
    dark = DARK_RATE * exposure
    fisher = np.zeros((2, 2), dtype=np.float64)
    for num, den in pairs:
        if num == den:
            continue
        var_num = counts[num] + dark + READ_NOISE ** 2
        var_den = counts[den] + dark + READ_NOISE ** 2
        var_log_ratio = var_num / max(counts[num], 1e-300) ** 2 + var_den / max(counts[den], 1e-300) ** 2
        jac = S[num] - S[den]
        fisher += np.outer(jac, jac) / var_log_ratio
    metrics = _fisher_metrics(
        fisher, exposure_s=exposure, total_signal_counts=float(sum(counts.values())),
        channel_count=len(pairs),
    )
    metrics["ratio_pairs"] = pairs
    return metrics


def evaluate_band_design(bands: list[list[int]], *, budget_mode: str = "fixed_photon") -> dict[str, Any]:
    meta = _line_metadata()
    L = np.asarray(meta["reference_vector"], dtype=np.float64)
    S = _log_sensitivity()
    rates = L * SCALE_COUNTS_PER_RADIANCE
    used = sorted({i for band in bands for i in band})
    exposure = _exposure_for_budget(rates[used], budget_mode)
    fisher = np.zeros((2, 2), dtype=np.float64)
    total_counts = 0.0
    for band in bands:
        band = [i for i in band if i is not None]
        if not band:
            continue
        band_L = float(np.sum(L[band]))
        band_rate = float(np.sum(rates[band]))
        count = band_rate * exposure
        total_counts += count
        variance = count + DARK_RATE * exposure + READ_NOISE ** 2
        if band_L <= 0 or variance <= 0:
            continue
        jac = np.sum(S[band] * L[band][:, None], axis=0) / band_L
        derivative = count * jac
        fisher += np.outer(derivative, derivative) / variance
    metrics = _fisher_metrics(
        fisher, exposure_s=exposure, total_signal_counts=total_counts, channel_count=len(bands),
    )
    metrics["band_count"] = len(bands)
    return metrics


def evaluate_multiexposure(indices: list[int], fractions: list[float], *, budget_mode: str = "fixed_photon") -> dict[str, Any]:
    meta = _line_metadata()
    L = np.asarray(meta["reference_vector"], dtype=np.float64)
    S = _log_sensitivity()
    rates = L * SCALE_COUNTS_PER_RADIANCE
    selected = sorted(set(int(i) for i in indices))
    base_exposure = _exposure_for_budget(rates[selected], budget_mode)
    fisher = np.zeros((2, 2), dtype=np.float64)
    total_counts = 0.0
    for fraction in fractions:
        exposure = base_exposure * fraction
        counts = rates[selected] * exposure
        dark = DARK_RATE * exposure
        variance = counts + dark + READ_NOISE ** 2
        for k, index in enumerate(selected):
            if variance[k] > 0:
                derivative = counts[k] * S[index]
                fisher += np.outer(derivative, derivative) / variance[k]
        total_counts += float(np.sum(counts))
    metrics = _fisher_metrics(fisher, exposure_s=base_exposure, total_signal_counts=total_counts, channel_count=len(selected) * len(fractions))
    metrics["exposure_fractions"] = fractions
    return metrics


def _greedy_line_sets() -> list[dict[str, Any]]:
    meta = _line_metadata()
    n_lines = len(meta["ids"])
    best_pair = None
    for first in range(n_lines):
        for second in range(first + 1, n_lines):
            metrics = evaluate_line_design([first, second])
            score = metrics["D_opt_logdet"]
            if score is None:
                continue
            if best_pair is None or score > best_pair[0]:
                best_pair = (score, [first, second], metrics)
    if best_pair is None:
        return []
    selected: list[int] = list(best_pair[1])
    initial = dict(best_pair[2])
    initial["set_size"] = 2
    initial["criterion"] = "greedy_max_D_opt_fixed_photon"
    rows = [initial]
    for size in range(3, 9):
        best = None
        for candidate in range(n_lines):
            if candidate in selected:
                continue
            trial = selected + [candidate]
            metrics = evaluate_line_design(trial)
            score = metrics["D_opt_logdet"]
            if score is None:
                continue
            if best is None or score > best[0]:
                best = (score, candidate, metrics)
        if best is None:
            break
        selected.append(best[1])
        row = dict(best[2])
        row["set_size"] = size
        row["criterion"] = "greedy_max_D_opt_fixed_photon"
        rows.append(row)
    return rows


def _nonlinear_one_fit(task: dict[str, Any]) -> dict[str, Any]:
    indices = task["indices"]
    exposure = float(task["exposure_s"])
    sampled = np.asarray(task["sampled"], dtype=np.float64)
    variance = np.asarray(task["variance"], dtype=np.float64)
    truth_te = float(task["truth_te"])
    truth_ne = float(task["truth_ne"])
    sigma = np.sqrt(np.maximum(variance, 1e-12))
    log_bounds = np.asarray([[math.log(MODEL_TE_MIN), math.log(MODEL_NE_MIN)],
                             [math.log(MODEL_TE_MAX), math.log(MODEL_NE_MAX)]])
    def predict(x: np.ndarray) -> np.ndarray:
        te = float(math.exp(float(x[0])))
        ne = float(math.exp(float(x[1])))
        line_vec = extended_line_vector(te, ne)
        rates = line_vec[indices] * SCALE_COUNTS_PER_RADIANCE
        total = rates * exposure + DARK_RATE * exposure
        return total
    x0 = np.array([math.log(2.0), math.log(1.0e17)])
    result = least_squares(
        lambda x: (predict(x) - sampled) / sigma, x0,
        bounds=(log_bounds[0], log_bounds[1]), method="trf",
        max_nfev=120, xtol=1e-5, ftol=1e-5, gtol=1e-5,
    )
    est_te = float(math.exp(float(result.x[0])))
    est_ne = float(math.exp(float(result.x[1])))
    te_err = abs(est_te - truth_te) / truth_te
    ne_err = abs(est_ne - truth_ne) / truth_ne
    return {
        "converged": bool(result.success),
        "evaluations": int(result.nfev),
        "estimated_temperature_eV": est_te,
        "estimated_density_m3": est_ne,
        "te_relative_error": te_err,
        "ne_relative_error": ne_err,
        "accuracy_pass": bool(result.success and te_err <= 0.10 and ne_err <= 0.25),
    }


def _nonlinear_validation(designs: dict[str, dict[str, Any]], output_dir: Path) -> list[dict[str, Any]]:
    rows = []
    meta = _line_metadata()
    truth_vector = np.asarray(meta["reference_vector"], dtype=np.float64)
    for name, design in designs.items():
        indices = design["selected_line_indices"]
        exposure = float(design["exposure_s"])
        rates = truth_vector[indices] * SCALE_COUNTS_PER_RADIANCE * exposure
        dark = DARK_RATE * exposure
        total = rates + dark
        tasks = []
        for draw in range(NONLINEAR_DRAWS):
            seed = int(hashlib.sha256(f"atm11|{name}|{draw}".encode()).hexdigest()[:8], 16)
            rng = np.random.default_rng(seed)
            sampled = rng.poisson(np.maximum(total, 0.0)).astype(np.float64)
            sampled += rng.normal(0.0, READ_NOISE, size=total.shape)
            sampled = np.maximum(sampled, 0.0)
            variance = np.maximum(sampled, 0.0) + READ_NOISE ** 2
            # fit uses observation-only variance; truth passed only for post-fit scoring
            tasks.append({
                "indices": indices, "exposure_s": exposure, "sampled": sampled,
                "variance": variance, "truth_te": REFERENCE_TE, "truth_ne": REFERENCE_NE,
            })
        # Sequential deterministic fit (fast; 150 draws x 2 designs).
        for draw, task in enumerate(tasks):
            fit = _nonlinear_one_fit(task)
            rows.append({"design": name, "draw": draw, **fit})
    return rows


def _build_figures(output_dir: Path, design_rows: list[dict[str, Any]], greedy_rows: list[dict[str, Any]], nonlinear_summary: list[dict[str, Any]]) -> list[dict[str, Any]]:
    import matplotlib.pyplot as plt

    configure_figure_style()
    figures = []
    fixed = [row for row in design_rows if row["budget_mode"] == "fixed_photon"]
    names = [row["design_name"] for row in fixed]
    x = np.arange(len(names))
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.17, right=0.97, top=0.92, bottom=0.44, wspace=0.4)
    vals_d = [row["D_opt_logdet"] if row["D_opt_logdet"] is not None else np.nan for row in fixed]
    vals_e = [row["E_opt_min_eig"] if row["E_opt_min_eig"] is not None else np.nan for row in fixed]
    axes[0].bar(x, vals_d)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([n.replace("_", "\n") for n in names], fontsize=5, rotation=90)
    axes[0].set_ylabel("D-optimal log det Fisher")
    axes[1].bar(x, vals_e)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels([n.replace("_", "\n") for n in names], fontsize=5, rotation=90)
    axes[1].set_yscale("log")
    axes[1].set_ylabel("E-optimal min eigenvalue")
    figures.append(save_figure(fig, output_dir, "fig11_design_criteria", "Figure 11.1. Fixed-photon-budget D-optimal and E-optimal Fisher criteria for candidate line, ratio, band, exposure and gated designs."))
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.16, right=0.84, top=0.95, bottom=0.35)
    sizes = [row["set_size"] for row in greedy_rows]
    d_vals = [row["D_opt_logdet"] if row["D_opt_logdet"] is not None else np.nan for row in greedy_rows]
    e_vals = [row["E_opt_min_eig"] if row["E_opt_min_eig"] is not None else np.nan for row in greedy_rows]
    ax.plot(sizes, d_vals, marker="o", markersize=3, label="D-optimal log det")
    ax2 = ax.twinx()
    ax2.semilogy(sizes, e_vals, marker="s", markersize=3, color="#A75425", label="E-optimal min eigenvalue")
    ax.set_xlabel("number of selected lines")
    ax.set_ylabel("D-optimal log det Fisher")
    ax2.set_ylabel("E-optimal min eigenvalue")
    ax.legend(frameon=False, loc="upper left")
    ax2.legend(frameon=False, loc="lower right")
    figures.append(save_figure(fig, output_dir, "fig11_minimal_line_set", "Figure 11.2. Greedy forward line selection under fixed photon budget: D-optimal and E-optimal information versus selected line count."))
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.17, right=0.97, top=0.95, bottom=0.35)
    labels = [row["design_name"] for row in nonlinear_summary]
    te_rmse = [row["te_rmse"] for row in nonlinear_summary]
    ne_rmse = [row["ne_rmse"] for row in nonlinear_summary]
    x2 = np.arange(len(labels))
    ax.bar(x2 - 0.18, te_rmse, width=0.36, label=r"$T_{\mathrm{e}}$")
    ax.bar(x2 + 0.18, ne_rmse, width=0.36, label=r"$n_{\mathrm{e}}$")
    ax.set_xticks(x2)
    ax.set_xticklabels([label.replace("_", "\n") for label in labels], fontsize=7)
    ax.set_yscale("log")
    ax.set_ylabel("nonlinear fit RMSE (relative)")
    ax.legend(frameon=False)
    figures.append(save_figure(fig, output_dir, "fig11_nonlinear_validation", "Figure 11.3. Empirical relative RMSE from repeated nonlinear pixel-channel inversions for the best minimal line design versus full-line reference at equal photon budget."))
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.17, right=0.97, top=0.95, bottom=0.35)
    ax.bar(x2 - 0.18, [row["accuracy_pass_rate"] for row in nonlinear_summary], width=0.36, label="accuracy pass")
    ax.bar(x2 + 0.18, [row["converged_rate"] for row in nonlinear_summary], width=0.36, label="converged")
    ax.set_xticks(x2)
    ax.set_xticklabels([label.replace("_", "\n") for label in labels], fontsize=7)
    ax.set_ylim(0.0, 1.05)
    ax.set_ylabel("rate")
    ax.legend(frameon=False)
    figures.append(save_figure(fig, output_dir, "fig11_nonlinear_rates", "Figure 11.4. Convergence and accuracy-pass rates for the nonlinear validation designs."))
    return figures


def run_audit(run_id: str | None = None) -> dict[str, Any]:
    run_id, output_dir = new_run_dir("atm11", run_id)
    started = time.perf_counter()
    meta = _line_metadata()
    ids = meta["ids"]
    wavelengths = meta["wavelengths_nm"]
    species = meta["species"]
    index_by_id = {name: i for i, name in enumerate(ids)}
    L = np.asarray(meta["reference_vector"], dtype=np.float64)
    design_rows: list[dict[str, Any]] = []

    def add_design(name: str, family: str, metrics: dict[str, Any], budget_mode: str, description: str) -> None:
        row = {"design_name": name, "family": family, "budget_mode": budget_mode, "description": description, **metrics}
        design_rows.append(row)

    all_indices = list(range(len(ids)))
    ar_i_indices = [i for i in all_indices if species[i] == "ArI"]
    ar_ii_indices = [i for i in all_indices if species[i] == "ArII"]
    top_ar_i = sorted(ar_i_indices, key=lambda i: float(L[i]), reverse=True)
    windows = {
        "window_300_650": [i for i in all_indices if 300 <= wavelengths[i] <= 650],
        "window_650_950": [i for i in all_indices if 650 <= wavelengths[i] <= 950],
        "window_700_800": [i for i in all_indices if 700 <= wavelengths[i] <= 800],
        "window_800_950": [i for i in all_indices if 800 <= wavelengths[i] <= 950],
        "window_650_1150": [i for i in all_indices if 650 <= wavelengths[i] <= 1150],
    }
    reference_line = index_by_id.get("ArI:4p2->4s1", top_ar_i[0])
    ratio_pairs = [(i, reference_line) for i in ar_i_indices if i != reference_line]
    reference_band = [i for i in all_indices if 650 <= wavelengths[i] <= 950]
    band_300_650 = [i for i in all_indices if 300 <= wavelengths[i] <= 650]
    for budget_mode in ("fixed_photon", "fixed_exposure"):
        add_design("full_all_32_absolute", "full_band_absolute", evaluate_line_design(all_indices, budget_mode=budget_mode), budget_mode, "All 29 Ar I + 3 Ar II lines absolute")
        add_design("ar_i_all29_absolute", "ar_i_main_lines", evaluate_line_design(ar_i_indices, budget_mode=budget_mode), budget_mode, "All Ar I proxy lines absolute")
        add_design("ar_i_top8_absolute", "ar_i_main_lines", evaluate_line_design(top_ar_i[:8], budget_mode=budget_mode), budget_mode, "Top 8 Ar I lines by reference radiance")
        add_design("ar_i_top16_absolute", "ar_i_main_lines", evaluate_line_design(top_ar_i[:16], budget_mode=budget_mode), budget_mode, "Top 16 Ar I lines")
        add_design("ar_ii_3_absolute", "ar_ii_candidate", evaluate_line_design(ar_ii_indices, budget_mode=budget_mode), budget_mode, "Three synthetic Ar II visible lines only")
        for name, inds in windows.items():
            add_design(name + "_absolute", "window", evaluate_line_design(inds, budget_mode=budget_mode), budget_mode, f"Lines within {name}")
        add_design("ar_i_ratios_to_811", "normalized_ratio", evaluate_ratio_design(ratio_pairs, budget_mode=budget_mode), budget_mode, "All Ar I line ratios to ArI:4p2->4s1 reference line")
        add_design("ar_i_top8_ratios", "normalized_ratio", evaluate_ratio_design([(i, reference_line) for i in top_ar_i[:8] if i != reference_line], budget_mode=budget_mode), budget_mode, "Top 6 ratios to reference line")
        add_design("multi_band_650_950_plus_300_650", "multi_band_joint", evaluate_band_design([reference_band, band_300_650], budget_mode=budget_mode), budget_mode, "Joint Ar I 650-950 plus Ar II 300-650 bands")
        add_design("multi_band_700_800_plus_800_950", "multi_band_joint", evaluate_band_design([windows["window_700_800"], windows["window_800_950"]], budget_mode=budget_mode), budget_mode, "Joint 700-800 and 800-950 bands")
        add_design("multi_exposure_50_50", "multi_exposure", evaluate_multiexposure(all_indices, [0.5, 0.5], budget_mode=budget_mode), budget_mode, "Two equal-exposure gates sharing total budget")
        add_design("multi_exposure_80_20", "multi_exposure", evaluate_multiexposure(all_indices, [0.8, 0.2], budget_mode=budget_mode), budget_mode, "Two unequal-exposure gates sharing total budget")
        add_design("time_resolved_static_proxy", "time_resolved_candidate", evaluate_multiexposure(ar_i_indices, [0.5, 0.5], budget_mode=budget_mode), budget_mode, "Static two-gate proxy sharing total exposure; requires transient model for real time-resolved dynamics")

    greedy_rows = _greedy_line_sets()
    # Best minimal design: smallest greedy set whose D-opt >= 0.90 of full all-32 fixed-photon D-opt.
    full_row = next(row for row in design_rows if row["design_name"] == "full_all_32_absolute" and row["budget_mode"] == "fixed_photon")
    full_d = float(full_row["D_opt_logdet"])
    minimal_row = next(
        (row for row in greedy_rows if row["D_opt_logdet"] is not None and row["D_opt_logdet"] >= 0.90 * full_d),
        greedy_rows[-1],
    )
    minimal_indices = minimal_row["selected_line_indices"]
    best_designs = {
        "minimal_greedy_lines": evaluate_line_design(minimal_indices),
        "full_all_32_absolute": evaluate_line_design(all_indices),
    }
    nonlinear_rows = _nonlinear_validation(best_designs, output_dir)
    nonlinear_summary = []
    for name in best_designs:
        subset = [row for row in nonlinear_rows if row["design"] == name]
        te_errs = np.asarray([row["te_relative_error"] for row in subset])
        ne_errs = np.asarray([row["ne_relative_error"] for row in subset])
        nonlinear_summary.append({
            "design_name": name,
            "draws": len(subset),
            "converged_rate": float(np.mean([row["converged"] for row in subset])),
            "accuracy_pass_rate": float(np.mean([row["accuracy_pass"] for row in subset])),
            "te_rmse": float(np.sqrt(np.mean(te_errs ** 2))),
            "ne_rmse": float(np.sqrt(np.mean(ne_errs ** 2))),
            "te_median_abs_error": float(np.median(te_errs)),
            "ne_median_abs_error": float(np.median(ne_errs)),
            "te_fisher_std": best_designs[name]["relative_std_te"],
            "ne_fisher_std": best_designs[name]["relative_std_ne"],
        })
    write_csv(output_dir / "atm11_design_metrics.csv", design_rows)
    write_csv(output_dir / "atm11_greedy_line_sets.csv", greedy_rows)
    write_csv(output_dir / "atm11_nonlinear_validation.csv", nonlinear_rows)
    write_csv(output_dir / "atm11_nonlinear_summary.csv", nonlinear_summary)
    figures = _build_figures(output_dir, design_rows, greedy_rows, nonlinear_summary)
    elapsed = time.perf_counter() - started
    summary = {
        "milestone": "ATM-11", "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": elapsed, "model_identity_sha256": model_identity(),
        "evidence_level": "E3", "production_modified": False,
        "fixed_photon_budget_counts": PHOTON_BUDGET,
        "fixed_exposure_s": FIXED_EXPOSURE,
        "dark_rate_counts_s": DARK_RATE, "read_noise_counts": READ_NOISE,
        "scale_counts_per_radiance": SCALE_COUNTS_PER_RADIANCE,
        "reference_condition": {"electron_temperature_eV": REFERENCE_TE, "electron_density_m3": REFERENCE_NE, "line_of_sight_m": 0.05},
        "line_ids": ids, "line_wavelengths_nm": [float(x) for x in wavelengths],
        "species": [str(s) for s in species],
        "minimal_effective_line_set": {
            "selected_line_ids": minimal_row["selected_line_ids"],
            "set_size": minimal_row["set_size"],
            "D_opt_logdet": minimal_row["D_opt_logdet"],
            "full_D_opt_logdet": full_d,
            "criterion": "smallest greedy set with fixed-photon D-opt >= 0.90 of full 32-line design",
        },
        "nonlinear_validation": nonlinear_summary,
        "figures": figures,
        "note": "Ar II lines are synthetic model lines and are designed only inside model/numerical credible domain; time-resolved candidate is a static two-gate proxy, not a transient dynamic design.",
    }
    write_json(output_dir / "summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_audit(args.run_id)
    print(json.dumps({
        "milestone": summary["milestone"], "run_id": summary["run_id"],
        "elapsed_s": summary["elapsed_s"],
        "minimal_set": summary["minimal_effective_line_set"],
        "nonlinear_validation": summary["nonlinear_validation"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
