"""Render saved width laws, normalized source profiles and unchanged native observations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

from arspectwin.learn.m1_frozen_predictor import read_json

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = {"constant_wavelength": "#27618C", "constant_velocity": "#C16B2C"}
FAMILIES = ("velocity-width-laws", "velocity-width-native", "velocity-width-differences")


def finish(fig: Any, root: Path, name: str) -> None:
    for suffix in (".png", ".svg"):
        fig.savefig(root / (name + suffix), dpi=160, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def render_comparison(directory: str | Path) -> None:
    """No source evaluation, CPU propagation, fitted predictions, noise or interpolation."""
    root = Path(directory)
    if any(
        (root / (family + suffix)).exists() for family in FAMILIES for suffix in (".png", ".svg")
    ):
        raise FileExistsError("refusing to overwrite width comparison figures")
    manifest = read_json(root / "velocity-width.manifest.json")
    with np.load(root / "velocity-width.npz", allow_pickle=False) as saved:
        arrays = {key: saved[key].copy() for key in saved.files}
    rows = manifest["rows"]
    eligible = sorted({r["observation_index"] for r in rows if r["status"] == "compared"})
    if not eligible:
        return
    centers = arrays["line_centers_m"]
    x = arrays["pixel_centers_m"] * 1e9
    edges = arrays["pixel_edges_m"] * 1e9
    with plt.rc_context(
        {
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.2,
        }
    ):
        fig, axes = plt.subplots(1, 2, figsize=(12, 4.1), layout="constrained")
        for i in eligible:
            style = "-" if i == eligible[0] else "--"
            for ri, row in enumerate(rows):
                if row["observation_index"] != i or row["status"] != "compared":
                    continue
                label = f"Obs {i} | {row['mode']}"
                axes[0].plot(
                    centers * 1e9,
                    arrays["intrinsic_line_sigmas_m"][ri] * 1e12,
                    marker="o",
                    ls=style,
                    color=COLORS[row["mode"]],
                    label=label,
                    markersize=3,
                )
        axes[0].axvline(
            manifest["pivot_wavelength_m"] * 1e9, color="#56616C", ls=":", label="Matching pivot"
        )
        axes[0].set(
            xlabel="Line center / nm",
            ylabel="Intrinsic Gaussian sigma / pm",
            title="Same width at 800 nm; different wavelength law",
        )
        axes[0].legend(fontsize=8)
        for ri, row in enumerate(rows):
            if row["observation_index"] != eligible[0] or row["status"] != "compared":
                continue
            for k, line in enumerate((0, -1)):
                axes[1].plot(
                    arrays["source_profile_offset_m"] * 1e12,
                    arrays["source_unit_profiles_per_m"][ri, k] * 1e-12,
                    color=COLORS[row["mode"]],
                    ls="-" if k == 0 else "--",
                    label=f"{row['mode']} | {centers[line] * 1e9:.3f} nm",
                )
        axes[1].set(
            xlabel="Offset from own line center / pm",
            ylabel="Unit-area profile / pm$^{-1}$",
            title=f"Source profiles | observation {eligible[0]}",
        )
        axes[1].legend(fontsize=8)
        fig.suptitle("Gaussian width-law ablation | fixed source state, no refit", fontsize=13)
        finish(fig, root, FAMILIES[0])

        fig, axes = plt.subplots(
            len(eligible), 2, figsize=(12, 3.2 * len(eligible)), squeeze=False, layout="constrained"
        )
        for a, i in enumerate(eligible):
            for b, center in enumerate((centers[0], centers[-1])):
                left, right = center * 1e9 - 0.7, center * 1e9 + 0.7
                selected = np.flatnonzero((x >= left) & (x <= right))
                start, stop = int(selected[0]), int(selected[-1]) + 1
                ax = axes[a, b]
                ax.stairs(
                    arrays["observed_counts"][i, start:stop],
                    edges[start : stop + 1],
                    color="#929BA2",
                    linewidth=1,
                    label="Saved observation",
                )
                for ri, row in enumerate(rows):
                    if row["observation_index"] == i and row["status"] == "compared":
                        ax.stairs(
                            arrays["fast_total_counts"][ri, start:stop],
                            edges[start : stop + 1],
                            color=COLORS[row["mode"]],
                            label=row["mode"],
                            linewidth=1.6,
                            linestyle="--" if row["mode"] == "constant_velocity" else "-",
                        )
                ax.set(
                    xlabel="Native pixel wavelength / nm",
                    ylabel="Expected / observed counts",
                    title=f"Obs {i} | line {center * 1e9:.3f} nm",
                    xlim=(left, right),
                )
                ax.legend(fontsize=8)
        fig.suptitle("Original native pixels | only intrinsic width law switched", fontsize=13)
        finish(fig, root, FAMILIES[1])

        fig, axes = plt.subplots(
            len(eligible), 1, figsize=(12, 2.8 * len(eligible)), squeeze=False, layout="constrained"
        )
        for a, i in enumerate(eligible):
            mask = arrays["fit_mask"][i]
            for ri, row in enumerate(rows):
                if row["observation_index"] == i and row["status"] == "compared":
                    difference = (
                        arrays["fast_total_counts"][ri, mask]
                        - arrays["saved_joint_reference_counts"][i, mask]
                    ) / arrays["sigma_counts"][i, mask]
                    axes[a, 0].plot(
                        x[mask],
                        difference,
                        color=COLORS[row["mode"]],
                        linewidth=1,
                        label=row["mode"],
                    )
            axes[a, 0].axhline(0, color="#56616C", linewidth=0.7)
            axes[a, 0].set(
                xlabel="Original pixel center / nm",
                ylabel="Model change / saved sigma",
                title=f"Observation {i} | difference to saved reference, not fit residual",
            )
            axes[a, 0].legend(fontsize=8)
        fig.suptitle("Same-state detector signature | no new noise or fitted velocity", fontsize=13)
        finish(fig, root, FAMILIES[2])
