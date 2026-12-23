"""Build Paper 1 evidence figures in style v2 from explicit upstream run IDs."""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.text import Text
from PIL import Image

try:
    from .paper01_common import EVIDENCE_ROOT, ROOT, write_json_artifact
except ImportError:
    from paper01_common import EVIDENCE_ROOT, ROOT, write_json_artifact

BLUE = "#275D7F"
ORANGE = "#A75425"
GRAY = "#686868"
TEXT = "#202020"
WIDTH_MM = 150.0
WIDTH_IN = WIDTH_MM / 25.4
P1_BASELINE = ROOT / "outputs" / "p1-baseline-audit-v0.1.0" / "runs" / "b1c2d3e4f5a7"


def _style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Microsoft YaHei"],
        "mathtext.fontset": "custom",
        "mathtext.rm": "Times New Roman",
        "mathtext.it": "Times New Roman:italic",
        "mathtext.bf": "Times New Roman:bold",
        "font.size": 9,
        "axes.labelsize": 9,
        "axes.titlesize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "axes.edgecolor": GRAY,
        "axes.linewidth": 0.65,
        "xtick.color": TEXT,
        "ytick.color": TEXT,
        "text.color": TEXT,
        "axes.labelcolor": TEXT,
        "axes.facecolor": "#FFFFFF",
        "figure.facecolor": "#FFFFFF",
        "savefig.facecolor": "#FFFFFF",
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "lines.linewidth": 0.75,
        "axes.grid": False,
    })


def _save(fig: plt.Figure, directory: Path, name: str, caption: str) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=True)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    fw, fh = float(fig.bbox.width), float(fig.bbox.height)
    out_of_view_ticks: set[int] = set()
    for ax in fig.axes:
        x0, x1 = sorted(float(v) for v in ax.get_xlim())
        y0, y1 = sorted(float(v) for v in ax.get_ylim())
        for ticks, lo, hi in ((ax.xaxis.get_major_ticks(), x0, x1), (ax.yaxis.get_major_ticks(), y0, y1)):
            for tick in ticks:
                loc = float(tick.get_loc())
                if loc < lo or loc > hi:
                    out_of_view_ticks.add(id(tick.label1))
                    out_of_view_ticks.add(id(tick.label2))
    overflow = []
    checked_texts = 0
    for artist in fig.findobj(Text):
        if artist.get_visible() and artist.get_text().strip() and id(artist) not in out_of_view_ticks:
            checked_texts += 1
            bb = artist.get_window_extent(renderer)
            if bb.x0 < -2.0 or bb.y0 < -2.0 or bb.x1 > fw + 2.0 or bb.y1 > fh + 2.0:
                overflow.append((artist.get_text()[:30], [round(bb.x0, 1), round(bb.y0, 1), round(bb.x1, 1), round(bb.y1, 1)], round(fw, 1), round(fh, 1)))
    if overflow:
        raise ValueError(f"{name} has text outside canvas bounds: {overflow[:4]}")
    paths = {}
    for suffix in ("svg", "pdf", "png"):
        path = directory / f"{name}.{suffix}"
        fig.savefig(path, dpi=300 if suffix == "png" else None)
        paths[suffix] = path
    plt.close(fig)
    pdf_bytes = paths["pdf"].read_bytes()
    box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)\s*\]", pdf_bytes)
    if box is None:
        raise ValueError(f"PDF MediaBox not found for {name}")
    width_mm = float(box.group(1)) * 25.4 / 72.0
    if abs(width_mm - WIDTH_MM) > 0.05:
        raise ValueError(f"{name} width {width_mm:.3f} mm != 150 mm")
    if b"STIXGeneral" in pdf_bytes:
        raise ValueError(f"{name} PDF contains STIX math font")
    with Image.open(paths["png"]) as image:
        png_size = list(image.size)
    return {
        "name": name,
        "caption": caption,
        "pdf_width_mm": width_mm,
        "png_pixel_size": png_size,
        "pdf_embeds_times_new_roman": b"TimesNewRoman" in pdf_bytes,
        "text_artists_inside_canvas_count": checked_texts,
        "files": {s: paths[s].relative_to(ROOT).as_posix() for s in paths},
        "sha256": {s: hashlib.sha256(paths[s].read_bytes()).hexdigest() for s in paths},
    }


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"required figure input missing: {path}")
    return list(csv.DictReader(path.open(encoding="utf-8")))


def _opt_float(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    out = float(value)
    return out if np.isfinite(out) else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--atm03r-run-id", required=True)
    parser.add_argument("--atm04-run-id", required=True)
    parser.add_argument("--atm05-run-id", required=True)
    parser.add_argument("--atm06-run-id", required=True)
    parser.add_argument("--atm07-run-id", required=True)
    arguments = parser.parse_args()
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    _style()
    output_dir = EVIDENCE_ROOT / "figures" / run_id
    if output_dir.exists():
        raise FileExistsError(f"figure run exists: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=False)

    atm03r_dir = EVIDENCE_ROOT / "atm03r-runs" / arguments.atm03r_run_id
    atm04_dir = EVIDENCE_ROOT / "atm04-runs" / arguments.atm04_run_id
    atm05_dir = EVIDENCE_ROOT / "atm05-runs" / arguments.atm05_run_id
    atm06_dir = EVIDENCE_ROOT / "atm06-runs" / arguments.atm06_run_id
    atm07_dir = EVIDENCE_ROOT / "atm07-runs" / arguments.atm07_run_id
    manifest: list[dict[str, Any]] = []

    # Fig 1: quasineutral / electron bath inventory audit
    rows = _read_csv(atm03r_dir / "quasineutral_consistency.csv")
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 2.85))
    fig.subplots_adjust(left=0.14, right=0.97, top=0.95, bottom=0.28)
    categories = (
        ("external_electron_bath_quasineutral_mismatch", "external bath: mismatch", BLUE, "o"),
        ("external_electron_bath_above_inventory", "external bath: $n_{\\mathrm{e}}$ > Ar", ORANGE, "s"),
        ("self_consistent_quasineutral_candidate", "self-consistent candidate", "#4C8C6A", "^"),
    )
    for key, label, color, marker in categories:
        subset = [row for row in rows if row["category"] == key]
        if subset:
            ax.scatter(
                [float(row["external_electron_density_m3"]) for row in subset],
                [float(row["electron_temperature_eV"]) for row in subset],
                s=12, facecolors="none", edgecolors=color, marker=marker,
                linewidths=0.65, label=label,
            )
    ax.set_xscale("log")
    ax.set_xlabel(r"$n_{\mathrm{e}}\ (\mathrm{m}^{-3})$ (external)")
    ax.set_ylabel(r"$T_{\mathrm{e}}\ (\mathrm{eV})$")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.24), ncol=2)
    manifest.append(_save(
        fig, output_dir, "fig01_feasibility_quasineutral",
        "Figure 1. External electron-density and electron-temperature coordinates of the 96 aligned cases classified by inventory and quasineutrality.",
    ))

    # Fig 2: full 5x5 resolution-sampling CRLB map on the two non-overlapping sub-bands at SNR 50
    design_rows = _read_csv(atm06_dir / "design_grid.csv")
    snr_rows = _read_csv(atm06_dir / "resolution_snr_fisher.csv")
    fwhm_levels = (0.05, 0.15, 0.5, 1.0, 2.0)
    ratio_levels = (0.5, 1.0, 2.0, 4.0, 8.0)
    phase_bands = ("650-950 nm", "300-650 nm")
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN, 3.2))
    fig.subplots_adjust(left=0.09, right=0.75, top=0.90, bottom=0.23, wspace=0.28)
    grid_values = []
    lookup: dict[tuple[str, float, float], dict[str, str]] = {}
    design_lookup = {}
    for row in snr_rows:
        if abs(float(row["target_snr"]) - 50.0) < 1e-9:
            lookup[(row["band"], float(row["fwhm_nm"]), float(row["sampling_per_fwhm"]))] = row
    for row in design_rows:
        design_lookup[(row["band"], float(row["fwhm_nm"]), float(row["sampling_per_fwhm"]))] = row
    for band in phase_bands:
        for fwhm in fwhm_levels:
            for ratio in ratio_levels:
                d = design_lookup[(band, fwhm, ratio)]
                r = lookup.get((band, fwhm, ratio))
                if d["feasible_pixel_budget"] == "true" and r is not None and _opt_float(r["relative_std_log_ne"]) is not None and int(float(r["rank"])) == 2:
                    grid_values.append(float(r["relative_std_log_ne"]))
    vmin, vmax = min(grid_values), max(grid_values)
    for ax, band in zip(axes, phase_bands, strict=True):
        values = np.zeros((5, 5))
        mask_hatch = np.zeros((5, 5), dtype=int)
        for j, fwhm in enumerate(fwhm_levels):
            for i, ratio in enumerate(ratio_levels):
                d = design_lookup[(band, fwhm, ratio)]
                r = lookup.get((band, fwhm, ratio))
                if d["feasible_pixel_budget"] != "true":
                    values[j, i] = vmin
                    mask_hatch[j, i] = 1
                elif r is None or _opt_float(r["relative_std_log_ne"]) is None or int(float(r["rank"])) != 2:
                    values[j, i] = vmin
                    mask_hatch[j, i] = 2
                else:
                    values[j, i] = float(r["relative_std_log_ne"])
        mesh = ax.pcolormesh(
            np.arange(6) - 0.5, np.arange(6) - 0.5, values,
            cmap="viridis", norm=LogNorm(vmin=vmin, vmax=vmax),
        )
        for j in range(5):
            for i in range(5):
                if mask_hatch[j, i]:
                    rect = plt.Rectangle(
                        (i - 0.5, j - 0.5), 1.0, 1.0,
                        facecolor="#D8D8D8" if mask_hatch[j, i] == 1 else "#8A8A8A",
                        edgecolor="white", hatch="///" if mask_hatch[j, i] == 1 else "xx", linewidth=0.5,
                    )
                    ax.add_patch(rect)
        ax.set_xticks(range(5), [f"{v:g}" for v in ratio_levels])
        ax.set_yticks(range(5), [f"{v:g}" for v in fwhm_levels])
        ax.set_xlabel("pixels per FWHM")
        ax.set_title(f"band {band}", fontsize=9, pad=4)
    axes[0].set_ylabel("ILSF FWHM (nm)")
    cax = fig.add_axes([0.84, 0.34, 0.025, 0.56])
    cb = fig.colorbar(mesh, cax=cax)
    cb.ax.tick_params(labelsize=8)
    cb.outline.set_linewidth(0.6)
    fig.text(0.8525, 0.31, "CRLB rel. std\nof $n_{\\mathrm{e}}$ (SNR 50)", ha="center", va="top", fontsize=8)
    hatch_handles = [
        Rectangle((0, 0), 1, 1, facecolor="#D8D8D8", edgecolor="white", hatch="///", label="pixel budget"),
        Rectangle((0, 0), 1, 1, facecolor="#8A8A8A", edgecolor="white", hatch="xx", label="rank/sat. limit"),
    ]
    fig.legend(handles=hatch_handles, frameon=False, loc="lower left", bbox_to_anchor=(0.05, 0.01), ncol=2)
    manifest.append(_save(
        fig, output_dir, "fig02_resolution_sampling_plane",
        "Figure 2. Full 5x5 resolution-sampling maps of the log-parameter Cramer-Rao relative density standard deviation at target peak SNR 50 on the non-overlapping 650-950 nm and 300-650 nm sub-bands. Light hatched cells exceed the 32768-pixel budget; dark cross-hatched cells are rank-deficient or dark/full-well saturated.",
    ))

    # Fig 3: CRLB vs the six SNR levels (real curves)
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.95))
    fig.subplots_adjust(left=0.10, right=0.98, top=0.95, bottom=0.28, wspace=0.26)
    curve_specs = (
        (0.05, 0.5, "o", BLUE, "0.05 nm, 0.5 px/FWHM"),
        (0.15, 2.0, "s", ORANGE, "0.15 nm, 2 px/FWHM"),
        (0.5, 2.0, "^", "#4C8C6A", "0.5 nm, 2 px/FWHM"),
        (2.0, 2.0, "d", GRAY, "2.0 nm, 2 px/FWHM"),
    )
    for ax, metric_key, ylabel in (
        (axes[0], "relative_std_log_te", r"CRLB rel. std of $T_{\mathrm{e}}$"),
        (axes[1], "relative_std_log_ne", r"CRLB rel. std of $n_{\mathrm{e}}$"),
    ):
        for fwhm, ratio, marker, color, label in curve_specs:
            subset = [
                r for r in snr_rows
                if r["band"] == "650-950 nm"
                and float(r["fwhm_nm"]) == fwhm and float(r["sampling_per_fwhm"]) == ratio
                and _opt_float(r[metric_key]) is not None
            ]
            subset.sort(key=lambda r: float(r["target_snr"]))
            ax.plot(
                [float(r["target_snr"]) for r in subset],
                [float(r[metric_key]) for r in subset],
                marker=marker, color=color, markersize=3.5, markerfacecolor="none",
                linewidth=0.75, label=label,
            )
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xticks([5, 10, 20, 50, 100, 300], ["5", "10", "20", "50", "100", "300"])
        ax.set_xlabel("target peak SNR")
        ax.set_ylabel(ylabel)
    handles, labels_leg = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels_leg, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 0.01), ncol=2)
    manifest.append(_save(
        fig, output_dir, "fig03_resolution_snr",
        "Figure 3. Local Cramer-Rao relative standard deviations versus all six computed target peak SNR levels on the 650-950 nm band (Poisson signal and dark shot noise plus readout variance, unsaturated pixels only).",
    ))

    # Fig 4: observable-form condition number
    obs_rows = _read_csv(atm05_dir / "observable_comparison.csv")
    obs_label_map = {
        "absolute_log_intensity": "absolute ln I",
        "sum_normalized": "sum-normalized",
        "ratio_to_reference": "ratio to reference",
    }
    labels = []
    values = []
    colors = []
    for row in obs_rows:
        scope = "all 29 lines" if row["line_scope"] == "all_model_lines" else "700-950 nm"
        labels.append(f"{scope}: {obs_label_map.get(row['observable'], row['observable'])}")
        values.append(float(row["condition_number"]))
        colors.append(BLUE if row["line_scope"] == "all_model_lines" else ORANGE)
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 2.8))
    fig.subplots_adjust(left=0.32, right=0.97, top=0.95, bottom=0.24)
    y_pos = np.arange(len(labels))[::-1]
    ax.barh(y_pos, values, color=colors, height=0.62)
    ax.set_yticks(y_pos, labels)
    ax.set_xlim(0.0, max(values) * 1.15)
    ax.set_xlabel("local Jacobian condition number")
    legend_handles = [
        plt.Rectangle((0, 0), 1, 1, color=BLUE, label="all 29 lines"),
        plt.Rectangle((0, 0), 1, 1, color=ORANGE, label="700-950 nm subset"),
    ]
    ax.legend(handles=legend_handles, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=2)
    manifest.append(_save(
        fig, output_dir, "fig04_observable_information",
        "Figure 4. Local condition number for all 29 model lines and the 700-950 nm line subset across absolute log-intensity, sum-normalized and reference-ratio observables.",
    ))

    # Fig 5: objective surface (viridis dark low to bright high, distinct truth/grid-min markers, external legend)
    surface = np.load(atm05_dir / "objective_surface.npz")
    te_grid = surface["te_grid"]
    ne_grid = np.log10(surface["ne_grid"])
    delta = np.maximum(np.asarray(surface["delta_chi2"], dtype=np.float64), 1.0e-3)
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.05))
    fig.subplots_adjust(left=0.13, right=0.86, top=0.95, bottom=0.27)
    mesh = ax.pcolormesh(te_grid, ne_grid, delta.T, shading="auto", cmap="viridis", norm=LogNorm(vmin=1.0e-3, vmax=float(delta.max())))
    ax.scatter([float(surface["truth_te"])], [np.log10(float(surface["truth_ne"]))], marker="*", s=55, facecolor=ORANGE, edgecolor="white", linewidths=0.5, zorder=5)
    te_min_idx, ne_min_idx = np.unravel_index(
        int(np.argmin(surface["delta_chi2"])), surface["delta_chi2"].shape
    )
    min_te = float(te_grid[te_min_idx])
    ax.scatter([min_te], [ne_grid[ne_min_idx]], marker="D", s=22, facecolors="none", edgecolors="white", linewidths=0.9, zorder=6)
    ax.set_xlabel(r"$T_{\mathrm{e}}\ (\mathrm{eV})$")
    ax.set_ylabel(r"$\log_{10}\,[n_{\mathrm{e}}\,/\,(\mathrm{m}^{-3})]$")
    cax = fig.add_axes([0.89, 0.28, 0.025, 0.67])
    cb = fig.colorbar(mesh, cax=cax)
    cb.set_label(r"$\Delta\chi^2$ (log scale)", fontsize=8)
    cb.ax.tick_params(labelsize=8)
    legend_handles = [
        Line2D([0], [0], marker="*", linestyle="none", markerfacecolor=ORANGE, markeredgecolor="white", markersize=8, label="reference"),
        Line2D([0], [0], marker="D", linestyle="none", markerfacecolor="none", markeredgecolor=TEXT, markeredgewidth=0.9, markersize=5, label="grid min node"),
    ]
    fig.legend(handles=legend_handles, frameon=False, loc="lower center", bbox_to_anchor=(0.48, 0.015), ncol=2)
    manifest.append(_save(
        fig, output_dir, "fig05_objective_surface",
        "Figure 5. Two-dimensional Delta-chi-square surface on a viridis color scale (dark minimum to bright high values). The orange star marks the reference point; the open diamond marks the minimum node of the coarse 17x17 grid. The curved valley is narrower than the grid cell spacing, so the 1 and 3.84 level sets enclose only the minimum node and are not drawn as lines; local linearized ellipse areas and grid-to-ellipse area ratios are reported in ATM-05 summary.json.",
    ))

    # Fig 6: line sensitivity
    jac_rows = _read_csv(atm05_dir / "jacobian_sensitivity.csv")
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 2.75))
    fig.subplots_adjust(left=0.12, right=0.97, top=0.95, bottom=0.25)
    ax.plot([float(r["wavelength_nm"]) for r in jac_rows], [float(r["dlogI_dlogTe"]) for r in jac_rows], "o-", color=BLUE, markersize=2.8, label=r"$\partial\ln I\,/\,\partial\ln T_{\mathrm{e}}$")
    ax.plot([float(r["wavelength_nm"]) for r in jac_rows], [float(r["dlogI_dlogNe"]) for r in jac_rows], "s--", color=ORANGE, markersize=2.8, label=r"$\partial\ln I\,/\,\partial\ln n_{\mathrm{e}}$")
    ax.set_xlabel(r"wavelength ($\mathrm{nm}$)")
    ax.set_ylabel("log sensitivity (dimensionless)")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.21), ncol=2)
    manifest.append(_save(
        fig, output_dir, "fig06_line_sensitivity",
        "Figure 6. Logarithmic radiance sensitivity of the 29 proxy lines to electron temperature and electron density.",
    ))

    # Fig 7: profile likelihood on log10(1 + Delta-chi2) non-negative scale
    prof_rows = _read_csv(atm05_dir / "profile_likelihood.csv")
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.85))
    fig.subplots_adjust(left=0.10, right=0.98, top=0.90, bottom=0.28, wspace=0.28)
    for ax, parameter, ref_x, label, xscale in (
        (axes[0], "electron_temperature_eV", 2.0, r"$T_{\mathrm{e}}\ (\mathrm{eV})$", "linear"),
        (axes[1], "electron_density_m3", 1.0e17, r"$n_{\mathrm{e}}\ (\mathrm{m}^{-3})$", "log"),
    ):
        subset = sorted([r for r in prof_rows if r["parameter"] == parameter], key=lambda r: float(r["grid_value"]))
        xv = [float(r["grid_value"]) for r in subset]
        yv = [float(np.log10(1.0 + max(float(r["delta_chi_square"]), 0.0))) for r in subset]
        ax.plot(xv, yv, color=BLUE, marker="o", markersize=3, label="profile curve")
        ax.axhline(float(np.log10(2.0)), color=ORANGE, linestyle="--", linewidth=0.8, label=r"$\Delta\chi^2 = 1$")
        ax.axhline(float(np.log10(4.841458820694124)), color=GRAY, linestyle=":", linewidth=0.9, label=r"$\Delta\chi^2 = 3.84$")
        ax.axvline(ref_x, color=GRAY, linestyle="-.", linewidth=0.7)
        ax.set_xscale(xscale)
        ax.set_ylim(bottom=0.0)
        ax.set_xlabel(label)
        ax.set_ylabel(r"$\log_{10}(1+\Delta\chi^2)$" if ax is axes[0] else r"$\log_{10}(1+\Delta\chi^2)$")
        ax.set_title("temperature profile" if xscale == "linear" else "density profile", fontsize=8, pad=3)
    handles_p, labels_p = axes[0].get_legend_handles_labels()
    fig.legend(handles_p[:3], labels_p[:3], frameon=False, loc="lower center", bbox_to_anchor=(0.5, 0.01), ncol=3)
    manifest.append(_save(
        fig, output_dir, "fig07_profile_likelihood",
        "Figure 7. One-dimensional profile likelihood curves expressed as log10(1 + Delta-chi-square) on a non-negative axis. Dashed and dotted reference lines mark Delta-chi-square = 1 and 3.84; dash-dotted vertical lines mark the reference parameter value.",
    ))

    # Fig 8: nuisance sensitivity (merge path_length and identical absolute_scale column)
    nuis_rows = _read_csv(atm05_dir / "nuisance_sensitivity.csv")
    label_map = {
        "response_tilt": "response tilt",
        "path_length": "path length (= abs. scale)",
        "background_offset": "background offset",
        "neutral_argon_inventory": "total Ar inventory",
        "ionization_rate_scale": "ionization rate scale",
    }
    filtered = [r for r in nuis_rows if r["nuisance_parameter"] != "absolute_scale"]
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 2.95))
    fig.subplots_adjust(left=0.27, right=0.97, top=0.95, bottom=0.27)
    y = np.arange(len(filtered))[::-1]
    names = [label_map.get(r["nuisance_parameter"], r["nuisance_parameter"]) for r in filtered]
    te_inf = [float(r["std_inflation_factor_temperature"]) for r in filtered]
    ne_inf = [float(r["std_inflation_factor_density"]) for r in filtered]
    height = 0.34
    ax.barh(y + height / 2, te_inf, height=height, color=BLUE, label=r"$T_{\mathrm{e}}$ std inflation")
    ax.barh(y - height / 2, ne_inf, height=height, color=ORANGE, label=r"$n_{\mathrm{e}}$ std inflation")
    ax.set_yticks(y, names)
    ax.set_xscale("log")
    ax.set_xlim(0.75, max(max(te_inf), max(ne_inf)) * 1.35)
    ax.set_xticks([1, 2, 5, 10, 20, 50], ["1", "2", "5", "10", "20", "50"])
    ax.set_xlabel("marginalized std inflation factor")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.23), ncol=2)
    manifest.append(_save(
        fig, output_dir, "fig08_nuisance_sensitivity",
        "Figure 8. Marginalized local standard-deviation inflation when adding one candidate nuisance parameter at a time. Path length and absolute radiance scale produce the identical column in this linear-in-amplitude proxy model and are shown as a single combined entry; total Ar inventory denotes the total argon number density parameter.",
    ))

    # Fig 9: multistart start IDs, evaluations and final errors (no micro-scale parameter scatter)
    ms_rows = _read_csv(atm05_dir / "multistart_candidates.csv")
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.75))
    fig.subplots_adjust(left=0.09, right=0.98, top=0.93, bottom=0.25, wspace=0.30)
    codes = [f"S{i + 1}" for i in range(len(ms_rows))]
    x_ms = np.arange(len(ms_rows))
    axes[0].bar(x_ms, [int(float(r["evaluations"])) for r in ms_rows], color=BLUE, width=0.6)
    axes[0].set_xticks(x_ms, codes)
    axes[0].set_ylabel("function evaluations")
    axes[0].set_ylim(0.0, max(int(float(r["evaluations"])) for r in ms_rows) * 1.2)
    axes[0].set_title("cost to reach solution", fontsize=8, pad=3)
    travel = [
        float(np.hypot(
            np.log(float(r["estimated_temperature_eV"]) / float(r["start_temperature_eV"])),
            np.log(float(r["estimated_density_m3"]) / float(r["start_density_m3"])),
        ))
        for r in ms_rows
    ]
    axes[1].bar(x_ms, travel, width=0.6, color=ORANGE)
    axes[1].set_xticks(x_ms, codes)
    axes[1].set_ylabel(r"travel distance in $(\ln T_{\mathrm{e}},\ln n_{\mathrm{e}})$")
    axes[1].set_ylim(0.0, max(travel) * 1.2)
    axes[1].set_title("start-to-solution travel", fontsize=8, pad=3)
    start_desc = "; ".join(f"S{i + 1}=({float(r['start_temperature_eV']):.2g}, {float(r['start_density_m3']):.1e})" for i, r in enumerate(ms_rows))
    manifest.append(_save(
        fig, output_dir, "fig09_multistart_candidates",
        f"Figure 9. Function evaluations (left) and Euclidean travel distance in log-parameter space from each start to its converged solution (right) for start codes S1-S6 (initial pairs of electron temperature in eV and electron density in m^-3: {start_desc}). All six starts converged to the same solution within noise tolerance, so position scatter is not used.",
    ))

    # Fig 10: MC mean signed bias with 95% MCSE intervals plus deterministic bias (E single factors)
    mc_rows = _read_csv(atm07_dir / "monte_carlo_summary.csv")
    short_codes = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10"]
    bias_indices = [2, 3, 4, 5, 6, 7, 8, 9]
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN, 3.05))
    fig.subplots_adjust(left=0.11, right=0.98, top=0.93, bottom=0.30, wspace=0.26)
    for ax, bias_key, mcse_key, det_key, title in (
        (axes[0], "mean_signed_relative_bias_temperature", "mcse_mean_signed_bias_temperature", "deterministic_signed_bias_temperature", r"$T_{\mathrm{e}}$ signed bias"),
        (axes[1], "mean_signed_relative_bias_density", "mcse_mean_signed_bias_density", "deterministic_signed_bias_density", r"$n_{\mathrm{e}}$ signed bias"),
    ):
        sub = [mc_rows[i] for i in bias_indices]
        xv = np.arange(len(sub))
        means = [float(r[bias_key]) for r in sub]
        yerr = [1.96 * float(r[mcse_key]) for r in sub]
        det_vals = [float(r[det_key]) for r in sub]
        ax.bar(xv, means, width=0.58, color=[ORANGE if bias_indices[i] == 8 else BLUE for i in range(len(sub))], alpha=0.88)
        ax.errorbar(xv, means, yerr=yerr, fmt="none", ecolor=TEXT, elinewidth=0.75, capsize=2)
        ax.scatter(xv, det_vals, marker="D", s=14, facecolor="white", edgecolor=ORANGE, linewidths=0.7, zorder=5, label="noise-free det.")
        ax.axhline(0.0, color=GRAY, linewidth=0.65)
        ax.set_xticks(xv, [short_codes[i] for i in bias_indices])
        ax.set_ylabel("signed relative bias")
        ax.set_title(title, fontsize=9, pad=3)
        bound = max([abs(v) + e for v, e in zip(means, yerr, strict=True)] + [abs(d) for d in det_vals])
        ax.set_ylim(-bound * 1.25, bound * 1.25)
    leg_handles = [
        Line2D([0], [0], color=BLUE, linewidth=5, label="MC mean, single factor"),
        Line2D([0], [0], color=ORANGE, linewidth=5, label="MC mean, composite C9"),
        Line2D([0], [0], marker="D", linestyle="none", markerfacecolor="white", markeredgecolor=ORANGE, markersize=4.5, label="noise-free det."),
    ]
    fig.legend(handles=leg_handles, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 0.01), ncol=3)
    manifest.append(_save(
        fig, output_dir, "fig10_model_mismatch_bias",
        "Figure 10. Monte Carlo mean signed relative bias (bars) with +/-1.96 MCSE error bars and noise-free deterministic bias (diamonds) for rate factors: C3 excitation x3, C4 stepwise excitation x3, C5 mixing x3, C6 ionization x3 (isolated), C7 radiative recombination x3, C8 independent TBR x10, C9 composite rate_high (orange), C10 ionization x0.3. All use 100 draws at 5% line noise.",
    ))

    # Fig 11: MC rates (gate accept, accuracy pass, joint false-reliable, reject verdict)
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.05))
    fig.subplots_adjust(left=0.09, right=0.98, top=0.96, bottom=0.26)
    x_mc = np.arange(len(mc_rows))
    width_r = 0.20
    rate_series = (
        ("gate_accept_rate", "gate accept", BLUE),
        ("accuracy_pass_rate", "accuracy pass", "#4C8C6A"),
        ("false_reliable_joint_rate", "false-rel. (joint)", ORANGE),
        ("reject_verdict_rate", "reject verdict", GRAY),
    )
    for idx, (key, label, color) in enumerate(rate_series):
        ax.bar(x_mc + (idx - 1.5) * width_r, [float(r[key]) for r in mc_rows], width=width_r, color=color, label=label)
    ax.set_xticks(x_mc, short_codes)
    ax.set_ylabel("fraction of MC draws")
    ax.set_ylim(0.0, 1.10)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=4)
    manifest.append(_save(
        fig, output_dir, "fig11_reliability_rates",
        "Figure 11. Fractions over 100 draws per condition C1-C10: C1 nominal (Te=2 eV, ne=1e17 m^-3), C2 nominal at Te=1.35 eV, ne=1.5e16 m^-3, C3-C8 and C10 single rate factors (excitation x3, stepwise excitation x3, mixing x3, ionization x3, recombination x3, independent TBR x10, ionization x0.3), C9 composite rate_high. Accuracy pass uses Te <=10% and ne <=25% relative error; false-reliable (joint) is P(gate accept and not accuracy pass).",
    ))

    # Fig 12: coverage with MCSE error bars in Te / ne panels
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.95))
    fig.subplots_adjust(left=0.09, right=0.98, top=0.93, bottom=0.27, wspace=0.24)
    for ax, k1, m1, k95, m95, tag in (
        (axes[0], "coverage_1sigma_temperature", "mcse_coverage_1sigma_temperature", "coverage_95pct_temperature", "mcse_coverage_95pct_temperature", r"$T_{\mathrm{e}}$ interval coverage"),
        (axes[1], "coverage_1sigma_density", "mcse_coverage_1sigma_density", "coverage_95pct_density", "mcse_coverage_95pct_density", r"$n_{\mathrm{e}}$ interval coverage"),
    ):
        xv = np.arange(len(mc_rows))
        w_c = 0.36
        v1 = [float(r[k1]) if _opt_float(r[k1]) is not None else 0.0 for r in mc_rows]
        v95 = [float(r[k95]) if _opt_float(r[k95]) is not None else 0.0 for r in mc_rows]
        e1 = [1.96 * float(r[m1]) if _opt_float(r[m1]) is not None else 0.0 for r in mc_rows]
        e95 = [1.96 * float(r[m95]) if _opt_float(r[m95]) is not None else 0.0 for r in mc_rows]
        ax.bar(xv - w_c / 2, v1, width=w_c, color=BLUE, label="1-sigma")
        ax.bar(xv + w_c / 2, v95, width=w_c, color=ORANGE, label="95%")
        ax.errorbar(xv - w_c / 2, v1, yerr=e1, fmt="none", ecolor=TEXT, elinewidth=0.6, capsize=1.5)
        ax.errorbar(xv + w_c / 2, v95, yerr=e95, fmt="none", ecolor=TEXT, elinewidth=0.6, capsize=1.5)
        ax.axhline(0.6827, color=BLUE, linestyle="--", linewidth=0.7)
        ax.axhline(0.9545, color=ORANGE, linestyle="--", linewidth=0.7)
        ax.set_xticks(xv, short_codes)
        ax.set_ylim(0.0, 1.12)
        ax.set_ylabel("empirical coverage")
        ax.set_title(tag, fontsize=9, pad=3)
    leg_cov = [
        Line2D([0], [0], color=BLUE, linewidth=5, label="1-sigma (dashed: 68.3%)"),
        Line2D([0], [0], color=ORANGE, linewidth=5, label="95% (dashed: 95.45%)"),
    ]
    fig.legend(handles=leg_cov, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 0.01), ncol=2)
    manifest.append(_save(
        fig, output_dir, "fig12_coverage_mc",
        "Figure 12. Empirical local log-Fisher interval coverage with +/-1.96 MCSE error bars over draws possessing a local Fisher interval (up to 100 per condition C1-C10; same condition key as Figure 11).",
    ))

    # Fig 13: P5-P95 range lines with median markers (no negative/symlog ticks)
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.85))
    fig.subplots_adjust(left=0.09, right=0.98, top=0.93, bottom=0.26, wspace=0.26)
    for ax, prefix, title in (
        (axes[0], "temperature", r"$T_{\mathrm{e}}$ abs. relative error"),
        (axes[1], "density", r"$n_{\mathrm{e}}$ abs. relative error"),
    ):
        xv = np.arange(len(mc_rows))
        p05 = [max(float(r[f"percentile_05_abs_{prefix}"]), 1e-5) for r in mc_rows]
        p50 = [max(float(r[f"percentile_50_abs_{prefix}"]), 1e-5) for r in mc_rows]
        p95 = [max(float(r[f"percentile_95_abs_{prefix}"]), 1e-5) for r in mc_rows]
        ax.vlines(xv, p05, p95, color=BLUE, linewidth=1.6, label="5th-95th percentile")
        ax.plot(xv, p50, "o", color=ORANGE, markersize=3.8, label="50th percentile (median)")
        ax.set_yscale("log")
        ax.set_xticks(xv, short_codes)
        ax.set_ylabel("abs. relative error")
        ax.set_title(title, fontsize=9, pad=3)
    fig.legend(axes[0].get_legend_handles_labels()[0], axes[0].get_legend_handles_labels()[1], frameon=False, loc="lower center", bbox_to_anchor=(0.5, 0.01), ncol=2)
    manifest.append(_save(
        fig, output_dir, "fig13_error_quantiles",
        "Figure 13. Fifth-to-95th percentile range (vertical bars) and median (circles) of absolute relative parameter error over 100 draws per condition C1-C10 (same key as Figure 11).",
    ))

    # Fig 14: ATM-04 strategy fractions for historical blind vs new protocol blind
    strat_rows = _read_csv(atm04_dir / "atm04_strategy_summary.csv")
    strat_order = ["baseline_160", "per_start_multistart", "additional_starts_bundle", "dictionary_guided", "staged_budget"]
    strat_short = {"baseline_160": "base", "per_start_multistart": "per-start", "additional_starts_bundle": "bundle", "dictionary_guided": "dict", "staged_budget": "staged"}
    ds_order = ["atm03-historical-full-v0.1.0", "atm03r-split-v0.2.1"]
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.95), sharey=True)
    fig.subplots_adjust(left=0.09, right=0.98, top=0.93, bottom=0.26, wspace=0.20)
    for ax, ds, title in zip(axes, ds_order, ("historical blind", "protocol v0.2.1 blind"), strict=True):
        lookup_s = {(r["dataset_version"], r["strategy"]): r for r in strat_rows}
        sub = [lookup_s[(ds, s)] for s in strat_order if (ds, s) in lookup_s]
        xv = np.arange(len(sub))
        w_s = 0.25
        for off, key, color, label in (
            (-w_s, "converged_count", BLUE, "converged"),
            (0.0, "parameter_accuracy_pass_count", "#4C8C6A", "accuracy pass"),
            (w_s, "reliability_accepted_count", ORANGE, "gate accept (reliable)"),
        ):
            fracs = [int(float(r[key])) / float(r["case_count"]) for r in sub]
            ax.bar(xv + off, fracs, width=w_s, color=color, label=label)
        ax.set_xticks(xv, [strat_short.get(r["strategy"], r["strategy"]) for r in sub], rotation=20, ha="right")
        ax.set_ylim(0.0, 1.12)
        ax.set_title(title, fontsize=9, pad=3)
        ax.set_ylabel("fraction of cases" if ax is axes[0] else "")
    fig.legend(axes[0].get_legend_handles_labels()[0], axes[0].get_legend_handles_labels()[1], frameon=False, loc="lower center", bbox_to_anchor=(0.5, 0.01), ncol=3)
    manifest.append(_save(
        fig, output_dir, "fig14_robust_inversion_strategies",
        "Figure 14. Strategy fractions for converged fits, parameter accuracy pass (Te <=5%, ne <=10% and full local rank) and gate/reliability acceptance on noisy 1% 29-line proxy observations. Left: 26 historical blind cases across nominal, charge-rate and public-EEDF truth models. Right: blind cases assigned by protocol v0.2.1. Shared bundle 640 uses additional_starts_physical with a shared 640 budget; per-start runs four independent 160-evaluation starts and selects by observation chi-square only.",
    ))

    # Fig 15: P1 single-factor forward shape response on linear non-negative axis
    factor_rows = _read_csv(P1_BASELINE / "single_factor_matrix.csv")
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 2.9))
    fig.subplots_adjust(left=0.10, right=0.97, top=0.95, bottom=0.27)
    label15_map = {
        "baseline_public_15state_maxwellian_atomic": "15-state ref.",
        "factor_public_eedf_druyvesteyn": "Druyvesteyn",
        "factor_public_eedf_bimaxwellian": "bi-Maxwellian",
        "factor_public_gap_nominal_threshold": "energy gap",
        "baseline_aligned_23state_nominal": "23-state ref.",
        "factor_aligned_rate_ion_scale3_tbr10": "ion/TBR rate",
        "factor_aligned_neutral_density_high": "Ar density",
    }
    names15 = [label15_map.get(r["case_id"], r["case_id"]) for r in factor_rows]
    vals15 = [max(float(r["normalized_shape_relative_l2"]), 0.0) if r["normalized_shape_relative_l2"] else 0.0 for r in factor_rows]
    x15 = np.arange(len(names15))
    ax.bar(x15, vals15, color=BLUE, width=0.62)
    ax.set_xticks(x15, names15, rotation=25, ha="right")
    ax.set_ylim(0.0, max(vals15) * 1.15 if vals15 and max(vals15) > 0 else 1.0)
    ax.set_ylabel("normalized shape rel. L2")
    manifest.append(_save(
        fig, output_dir, "fig15_single_factor_forward_matrix",
        "Figure 15. Controlled forward single-factor normalized line-shape relative L2 responses on a non-negative linear scale (source: local P1 baseline forward matrix).",
    ))

    index = {
        "figure_run_id": run_id,
        "output_dir": output_dir.relative_to(ROOT).as_posix(),
        "style_profile": "docs/assets/academic_figure_style_20261030/profile.json",
        "width_mm_target": WIDTH_MM,
        "source_run_ids": {
            "ATM-03R": arguments.atm03r_run_id,
            "ATM-04": arguments.atm04_run_id,
            "ATM-05": arguments.atm05_run_id,
            "ATM-06": arguments.atm06_run_id,
            "ATM-07": arguments.atm07_run_id,
        },
        "figure_count": len(manifest),
        "figures": manifest,
    }
    write_json_artifact(output_dir / "figures_manifest.json", index)
    print(json.dumps({
        "figure_run_id": run_id,
        "output_dir": output_dir.relative_to(ROOT).as_posix(),
        "figure_count": len(manifest),
        "widths_mm": [round(item["pdf_width_mm"], 4) for item in manifest],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
