"""Build the Paper 1 evidence figure set (style v2) from actual local outputs."""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm

try:
    from .paper01_common import EVIDENCE_ROOT, ROOT, write_json_artifact
except ImportError:
    from paper01_common import EVIDENCE_ROOT, ROOT, write_json_artifact

BLUE = "#275D7F"
ORANGE = "#A75425"
GRAY = "#686868"
LIGHT = "#F3F6F8"
TEXT = "#202020"
WIDTH_IN = 150.0 / 25.4

ATM03R = EVIDENCE_ROOT / "atm03r-runs" / "d2e3f4a5b6c7"
ATM04 = EVIDENCE_ROOT / "atm04-runs" / "d4e5f6a7b8c9"
ATM05 = EVIDENCE_ROOT / "atm05-runs" / "e5f6a7b8c9d0"
ATM06 = EVIDENCE_ROOT / "atm06-runs" / "a7b8c9d0e1f2"
ATM07 = EVIDENCE_ROOT / "atm07-runs" / "b8c9d0e1f2a3"
P1_BASELINE = ROOT / "outputs" / "p1-baseline-audit-v0.1.0" / "runs" / "b1c2d3e4f5a7"


def _style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Microsoft YaHei", "DejaVu Sans"],
        "mathtext.fontset": "stix",
        "font.size": 9,
        "axes.labelsize": 9,
        "axes.titlesize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "axes.edgecolor": GRAY,
        "axes.linewidth": 0.65,
        "xtick.color": GRAY,
        "ytick.color": GRAY,
        "text.color": TEXT,
        "axes.labelcolor": TEXT,
        "axes.facecolor": "#FFFFFF",
        "figure.facecolor": "#FFFFFF",
        "savefig.facecolor": "#FFFFFF",
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "lines.linewidth": 0.8,
        "axes.grid": False,
    })


def _save(fig: plt.Figure, directory: Path, name: str, caption: str) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=True)
    paths = {}
    for suffix in ("svg", "pdf", "png"):
        path = directory / f"{name}.{suffix}"
        fig.savefig(
            path,
            dpi=300 if suffix == "png" else None,
            bbox_inches="tight",
            pad_inches=0.03,
        )
        paths[suffix] = path
    plt.close(fig)
    return {
        "name": name,
        "caption": caption,
        "files": {suffix: str(path.relative_to(ROOT)) for suffix, path in paths.items()},
        "sha256": {suffix: hashlib.sha256(path.read_bytes()).hexdigest() for suffix, path in paths.items()},
    }


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"required figure input missing: {path}")
    return list(csv.DictReader(path.open(encoding="utf-8")))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    arguments = parser.parse_args()
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    _style()
    output_dir = EVIDENCE_ROOT / "figures" / run_id
    if output_dir.exists():
        raise FileExistsError(f"figure run exists: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=False)
    manifest: list[dict[str, Any]] = []

    # Fig 1: inventory/quasineutral domains
    rows = _read_csv(ATM03R / "quasineutral_consistency.csv")
    fig, ax = plt.subplots(figsize=(WIDTH_IN * 0.78, 3.0), constrained_layout=True)
    categories = {
        "external_electron_bath_quasineutral_mismatch": ("external bath: quasi-neutral mismatch", BLUE, "o"),
        "external_electron_bath_above_inventory": ("external bath: ne > Ar inventory", ORANGE, "s"),
    }
    for key, (label, color, marker) in categories.items():
        subset = [row for row in rows if row["category"] == key]
        if subset:
            ax.scatter(
                [float(row["external_electron_density_m3"]) for row in subset],
                [float(row["electron_temperature_eV"]) for row in subset],
                s=14, facecolors="none", edgecolors=color, marker=marker,
                linewidths=0.7, label=label,
            )
    ax.set_xscale("log")
    ax.set_xlabel(r"external $n_{\mathrm{e}}$ (m$^{-3}$)")
    ax.set_ylabel(r"$T_{\mathrm{e}}$ (eV)")
    ax.legend(frameon=False, loc="best")
    manifest.append(_save(
        fig, output_dir, "fig01_feasibility_quasineutral",
        "Figure 1. External electron-density inventory and quasi-neutral consistency audit of the aligned 96 cases.",
    ))

    # Fig 2: resolution-sampling plane colored by required SNR (3 band panels)
    info_rows = _read_csv(ATM06 / "instrument_information.csv")
    bands = ["full_300_950", "visible_450_850", "nir_700_950"]
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH_IN, 2.65), sharey=True, constrained_layout=True)
    for ax, band in zip(axes, bands, strict=True):
        subset = [row for row in info_rows if row["band"] == band]
        x = [float(row["sampling_per_fwhm"]) for row in subset]
        y = [float(row["fwhm_nm"]) for row in subset]
        c = [float(row["required_snr_for_10pct"]) for row in subset]
        scatter = ax.scatter(x, y, c=c, cmap="viridis", s=34, marker="o", edgecolors=TEXT, linewidths=0.3)
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.set_xlabel("samples per FWHM")
        ax.set_title(band.replace("_", " "), fontsize=8)
    axes[0].set_ylabel("ILSF FWHM (nm)")
    colorbar = fig.colorbar(scatter, ax=axes, shrink=0.85, pad=0.02)
    colorbar.set_label("required SNR for 10% ne std")
    manifest.append(_save(
        fig, output_dir, "fig02_resolution_sampling_plane",
        "Figure 2. Resolution-sampling plane colored by required SNR for 10% local ne precision.",
    ))

    # Fig 3: resolution-SNR relation per band
    fig, ax = plt.subplots(figsize=(WIDTH_IN * 0.72, 3.0), constrained_layout=True)
    markers = {"full_300_950": ("o", BLUE), "visible_450_850": ("s", ORANGE), "nir_700_950": ("^", GRAY)}
    for band, (marker, color) in markers.items():
        subset = [row for row in info_rows if row["band"] == band]
        ax.scatter(
            [float(row["fwhm_nm"]) for row in subset],
            [float(row["required_snr_for_10pct"]) for row in subset],
            marker=marker, color=color, s=30, facecolors="none", linewidths=0.8,
            label=band.replace("_", " "),
        )
    ax.set_xscale("log")
    ax.set_xlabel("ILSF FWHM (nm)")
    ax.set_ylabel("required SNR (10% ne std)")
    ax.legend(frameon=False)
    manifest.append(_save(
        fig, output_dir, "fig03_resolution_snr",
        "Figure 3. Resolution-SNR trade-off for representative instrument configurations.",
    ))

    # Fig 4: observable-form information comparison
    obs_rows = _read_csv(ATM05 / "observable_comparison.csv")
    fig, ax = plt.subplots(figsize=(WIDTH_IN * 0.9, 3.1), constrained_layout=True)
    labels = []
    values = []
    colors = []
    for row in obs_rows:
        labels.append(f"{row['line_scope']}\n{row['observable']}".replace("_", " "))
        values.append(float(row["condition_number"]))
        colors.append(BLUE if row["line_scope"] == "all_model_lines" else ORANGE)
    x = np.arange(len(labels))
    ax.bar(x, values, color=colors, width=0.7)
    ax.set_yscale("log")
    ax.set_xticks(x, labels, rotation=35, ha="right", fontsize=7)
    ax.set_ylabel("local condition number")
    manifest.append(_save(
        fig, output_dir, "fig04_observable_information",
        "Figure 4. Local condition number across line scopes and observable forms.",
    ))

    # Fig 5: Te-ne objective surface
    surface = np.load(ATM05 / "objective_surface.npz")
    te_grid = surface["te_grid"]
    ne_grid = surface["ne_grid"]
    delta = np.maximum(surface["delta_chi2"], 1.0e-4)
    fig, ax = plt.subplots(figsize=(WIDTH_IN * 0.78, 3.3), constrained_layout=True)
    mesh = ax.pcolormesh(
        te_grid, np.log10(ne_grid), delta.T,
        shading="auto", cmap="magma_r", norm=LogNorm(vmin=max(float(np.min(delta)), 1e-4), vmax=float(np.max(delta))),
    )
    ax.contour(te_grid, np.log10(ne_grid), delta.T, levels=[1.0, 3.841458820694124], colors=[BLUE, ORANGE], linewidths=0.8)
    ax.scatter([2.0], [17.0], marker="x", color=BLUE, s=35, linewidths=1.0, label="reference")
    ax.set_xlabel(r"$T_{\mathrm{e}}$ (eV)")
    ax.set_ylabel(r"$\log_{10}\,n_{\mathrm{e}}$ (m$^{-3}$)")
    colorbar = fig.colorbar(mesh, ax=ax, pad=0.02)
    colorbar.set_label(r"$\Delta\chi^2$")
    ax.legend(frameon=False, loc="best")
    manifest.append(_save(
        fig, output_dir, "fig05_objective_surface",
        "Figure 5. Te-ne objective surface with 1 and 95 percent Delta-chi-square contours.",
    ))

    # Fig 6: line sensitivity
    jac_rows = _read_csv(ATM05 / "jacobian_sensitivity.csv")
    wavelengths = [float(row["wavelength_nm"]) for row in jac_rows]
    te_sens = [float(row["dlogI_dlogTe"]) for row in jac_rows]
    ne_sens = [float(row["dlogI_dlogNe"]) for row in jac_rows]
    fig, ax = plt.subplots(figsize=(WIDTH_IN * 0.85, 3.0), constrained_layout=True)
    ax.plot(wavelengths, te_sens, "o-", color=BLUE, markersize=3, label=r"$\partial\ln I/\partial\ln T_{\mathrm{e}}$")
    ax.plot(wavelengths, ne_sens, "s--", color=ORANGE, markersize=3, label=r"$\partial\ln I/\partial\ln n_{\mathrm{e}}$")
    ax.set_xlabel("wavelength (nm)")
    ax.set_ylabel("dimensionless log sensitivity")
    ax.legend(frameon=False)
    manifest.append(_save(
        fig, output_dir, "fig06_line_sensitivity",
        "Figure 6. Relative line-radiance sensitivity to electron temperature and density.",
    ))

    # Fig 7: profile likelihood
    prof_rows = _read_csv(ATM05 / "profile_likelihood.csv")
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN * 0.95, 2.8), constrained_layout=True)
    for ax, parameter, truth in (
        (axes[0], "electron_temperature_eV", 2.0),
        (axes[1], "electron_density_m3", 1.0e17),
    ):
        subset = [row for row in prof_rows if row["parameter"] == parameter]
        ax.plot(
            [float(row["grid_value"]) for row in subset],
            [float(row["delta_chi_square"]) for row in subset],
            color=BLUE, marker="o", markersize=3,
        )
        ax.axhline(1.0, color=ORANGE, linestyle="--", linewidth=0.8)
        ax.axhline(3.841458820694124, color=GRAY, linestyle=":", linewidth=0.8)
        ax.axvline(truth, color=GRAY, linestyle="-.", linewidth=0.7)
        ax.set_xlabel(
            r"$T_{\mathrm{e}}$ (eV)" if parameter == "electron_temperature_eV"
            else r"$n_{\mathrm{e}}$ (m$^{-3}$)"
        )
        if ax is axes[0]:
            ax.set_yscale("symlog", linthresh=1.0)
            ax.set_ylabel(r"$\Delta\chi^2$ profile")
        if parameter == "electron_density_m3":
            ax.set_xscale("log")
    manifest.append(_save(
        fig, output_dir, "fig07_profile_likelihood",
        "Figure 7. One-dimensional profile likelihood curves for Te and ne.",
    ))

    # Fig 8: nuisance sensitivity
    nuis_rows = _read_csv(ATM05 / "nuisance_sensitivity.csv")
    fig, ax = plt.subplots(figsize=(WIDTH_IN * 0.78, 3.0), constrained_layout=True)
    names = [row["nuisance_parameter"].replace("_", " ") for row in nuis_rows]
    y = np.arange(len(names))
    te_inf = [float(row["std_inflation_factor_temperature"]) for row in nuis_rows]
    ne_inf = [float(row["std_inflation_factor_density"]) for row in nuis_rows]
    height = 0.35
    ax.barh(y - height / 2, te_inf, height=height, color=BLUE, label=r"$T_{\mathrm{e}}$ std inflation")
    ax.barh(y + height / 2, ne_inf, height=height, color=ORANGE, label=r"$n_{\mathrm{e}}$ std inflation")
    ax.set_yticks(y, names, fontsize=8)
    ax.set_xscale("log")
    ax.set_xlabel("marginalized std inflation factor")
    ax.legend(frameon=False)
    manifest.append(_save(
        fig, output_dir, "fig08_nuisance_sensitivity",
        "Figure 8. Marginalized local standard-deviation inflation from candidate nuisance parameters.",
    ))

    # Fig 9: multi-start candidates
    ms_rows = _read_csv(ATM05 / "multistart_candidates.csv")
    fig, ax = plt.subplots(figsize=(WIDTH_IN * 0.72, 3.0), constrained_layout=True)
    for row in ms_rows:
        if row["estimated_temperature_eV"] and row["estimated_density_m3"]:
            ax.scatter(
                [float(row["estimated_temperature_eV"])],
                [float(row["estimated_density_m3"])],
                s=34, color=BLUE if row["status"] == "converged" else ORANGE,
                marker="o" if row["status"] == "converged" else "s",
            )
            ax.annotate(row["start_id"].replace("start_", ""), (
                float(row["estimated_temperature_eV"]),
                float(row["estimated_density_m3"]),
            ), fontsize=7, xytext=(2, 2), textcoords="offset points")
    ax.scatter([2.0], [1.0e17], marker="x", color=ORANGE, s=45, linewidths=1.0, label="truth")
    ax.set_yscale("log")
    ax.set_xlabel(r"estimated $T_{\mathrm{e}}$ (eV)")
    ax.set_ylabel(r"estimated $n_{\mathrm{e}}$ (m$^{-3}$)")
    ax.legend(frameon=False)
    manifest.append(_save(
        fig, output_dir, "fig09_multistart_candidates",
        "Figure 9. Multi-start candidate solutions in Te-ne space.",
    ))

    # Fig 10: model mismatch signed bias
    ctrl_rows = _read_csv(ATM07 / "control_ablation.csv")
    fig, ax = plt.subplots(figsize=(WIDTH_IN * 0.92, 3.6), constrained_layout=True)
    names = [row["case_id"].replace("_", " ") for row in ctrl_rows]
    y = np.arange(len(names))
    te_bias = [float(row["signed_relative_bias_temperature"]) if row["signed_relative_bias_temperature"] else 0.0 for row in ctrl_rows]
    ne_bias = [float(row["signed_relative_bias_density"]) if row["signed_relative_bias_density"] else 0.0 for row in ctrl_rows]
    ax.barh(y - 0.2, te_bias, height=0.36, color=BLUE, label=r"Te signed bias")
    ax.barh(y + 0.2, ne_bias, height=0.36, color=ORANGE, label=r"ne signed bias")
    ax.axvline(0.0, color=GRAY, linewidth=0.65)
    ax.set_xscale("symlog", linthresh=0.05)
    ax.set_yticks(y, names, fontsize=7)
    ax.set_xlabel("signed relative parameter bias")
    ax.legend(frameon=False)
    manifest.append(_save(
        fig, output_dir, "fig10_model_mismatch_bias",
        "Figure 10. Signed relative bias from controlled single-factor model mismatches.",
    ))

    # Fig 11: reliability and accuracy rates from MC
    mc_rows = _read_csv(ATM07 / "monte_carlo_summary.csv")
    conditions = [row["condition_id"].replace("_", " ") for row in mc_rows]
    x = np.arange(len(conditions))
    fig, ax = plt.subplots(figsize=(WIDTH_IN * 0.92, 3.1), constrained_layout=True)
    width = 0.16
    series = (
        ("gate_accept_rate", "gate accept", BLUE),
        ("accuracy_pass_rate", "accuracy pass", "#4C8C6A"),
        ("false_reliable_rate", "false reliable", ORANGE),
        ("reject_rate", "rejected", GRAY),
    )
    for idx, (key, label, color) in enumerate(series):
        ax.bar(
            x + (idx - 1.5) * width,
            [float(row[key]) for row in mc_rows],
            width=width, color=color, label=label,
        )
    ax.set_xticks(x, conditions, rotation=15, ha="right", fontsize=8)
    ax.set_ylabel("fraction of Monte Carlo draws")
    ax.set_ylim(0.0, 1.05)
    ax.legend(frameon=False, ncol=2)
    manifest.append(_save(
        fig, output_dir, "fig11_reliability_rates",
        "Figure 11. Gate acceptance, parameter accuracy, false-reliable and rejection rates over 100 noise draws per condition.",
    ))

    # Fig 12: coverage comparison
    fig, ax = plt.subplots(figsize=(WIDTH_IN * 0.85, 3.0), constrained_layout=True)
    width = 0.16
    series_cov = (
        ("coverage_1sigma_temperature", r"Te 1$\sigma$", BLUE),
        ("coverage_1sigma_density", r"ne 1$\sigma$", ORANGE),
        ("coverage_95pct_temperature", r"Te 95%", "#6B8FA8"),
        ("coverage_95pct_density", r"ne 95%", "#C98C63"),
    )
    for idx, (key, label, color) in enumerate(series_cov):
        ax.bar(
            x + (idx - 1.5) * width,
            [float(row[key]) for row in mc_rows],
            width=width, color=color, label=label,
        )
    ax.axhline(0.6827, color=GRAY, linestyle="--", linewidth=0.7)
    ax.axhline(0.9545, color=GRAY, linestyle=":", linewidth=0.7)
    ax.set_xticks(x, conditions, rotation=15, ha="right", fontsize=8)
    ax.set_ylabel("empirical local-interval coverage")
    ax.set_ylim(0.0, 1.05)
    ax.legend(frameon=False, ncol=2)
    manifest.append(_save(
        fig, output_dir, "fig12_coverage_mc",
        "Figure 12. Empirical local Fisher interval coverage over 100 noise draws per condition.",
    ))

    # Fig 13: error quantiles
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN * 0.95, 2.9), constrained_layout=True)
    for ax, prefix, ylabel in (
        (axes[0], "temperature", r"$T_{\mathrm{e}}$ absolute relative error"),
        (axes[1], "density", r"$n_{\mathrm{e}}$ absolute relative error"),
    ):
        width_q = 0.25
        for idx, (pct, color) in enumerate((("05", BLUE), ("50", ORANGE), ("95", GRAY))):
            ax.bar(
                x + (idx - 1) * width_q,
                [float(row[f"percentile_{pct}_abs_{prefix}"]) for row in mc_rows],
                width=width_q, color=color, label=f"{pct}%",
            )
        ax.set_xticks(x, conditions, rotation=20, ha="right", fontsize=7)
        ax.set_yscale("log")
        ax.set_ylabel(ylabel)
        ax.legend(frameon=False)
    manifest.append(_save(
        fig, output_dir, "fig13_error_quantiles",
        "Figure 13. Absolute relative parameter error percentiles over Monte Carlo draws.",
    ))

    # Fig 14: ATM-04 strategy comparison
    strat_rows = _read_csv(ATM04 / "atm04_strategy_summary.csv")
    labels = [f"{row['dataset_version'].split('-')[0]}\n{row['strategy']}".replace("_", " ") for row in strat_rows]
    x2 = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.1), constrained_layout=True)
    conv = [int(row["converged_count"]) for row in strat_rows]
    acc = [int(row["accurate_count"]) for row in strat_rows]
    rel = [int(row["reliability_accepted_count"]) for row in strat_rows]
    ax.bar(x2 - 0.24, conv, width=0.24, color=BLUE, label="converged")
    ax.bar(x2, acc, width=0.24, color="#4C8C6A", label="accuracy pass")
    ax.bar(x2 + 0.24, rel, width=0.24, color=ORANGE, label="reliability accepted")
    ax.set_xticks(x2, labels, rotation=38, ha="right", fontsize=6.5)
    ax.set_ylabel("case count")
    ax.legend(frameon=False, ncol=3)
    manifest.append(_save(
        fig, output_dir, "fig14_robust_inversion_strategies",
        "Figure 14. ATM-04 strategy convergence, accuracy and reliability acceptance counts.",
    ))

    # Fig 15: single-factor EEDF/rate shape response from P1-00
    factor_rows = _read_csv(P1_BASELINE / "single_factor_matrix.csv")
    fig, ax = plt.subplots(figsize=(WIDTH_IN * 0.78, 2.9), constrained_layout=True)
    names = [row["case_id"].replace("factor_", "").replace("baseline_", "").replace("_", " ") for row in factor_rows]
    shape_l2 = [float(row["normalized_shape_relative_l2"]) if row["normalized_shape_relative_l2"] else 0.0 for row in factor_rows]
    x3 = np.arange(len(names))
    ax.bar(x3, shape_l2, color=BLUE, width=0.65)
    ax.set_yscale("symlog", linthresh=1e-6)
    ax.set_xticks(x3, names, rotation=35, ha="right", fontsize=7)
    ax.set_ylabel("normalized shape relative L2")
    manifest.append(_save(
        fig, output_dir, "fig15_single_factor_forward_matrix",
        "Figure 15. Controlled forward single-factor line-shape responses.",
    ))

    index = {
        "figure_run_id": run_id,
        "output_dir": str(output_dir.relative_to(ROOT)),
        "style_profile": "docs/assets/academic_figure_style_20261030/profile.json",
        "figure_count": len(manifest),
        "figures": manifest,
    }
    write_json_artifact(output_dir / "figures_manifest.json", index)
    print(json.dumps({
        "figure_run_id": run_id,
        "output_dir": str(output_dir.relative_to(ROOT)),
        "figure_count": len(manifest),
        "names": [item["name"] for item in manifest],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
