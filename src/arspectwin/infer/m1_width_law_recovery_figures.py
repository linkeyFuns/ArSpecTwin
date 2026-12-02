"""Saved-only fit, parameter-shift and line-width plots; never call a forward model."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
from scipy.constants import c

from arspectwin.learn.m1_frozen_predictor import read_json

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = {"constant_wavelength": "#27618C", "constant_velocity": "#C16B2C"}
FAMILIES = ("width-law-recovery-fit", "width-law-recovery-parameters", "width-law-recovery-widths")


def finish(fig: Any, root: Path, name: str) -> None:
    for suffix in (".png", ".svg"):
        fig.savefig(root / (name + suffix), dpi=160, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def render_recovery(directory: str | Path) -> None:
    root = Path(directory)
    if any(
        (root / (family + suffix)).exists() for family in FAMILIES for suffix in (".png", ".svg")
    ):
        raise FileExistsError("refusing to overwrite recovery figures")
    result = read_json(root / "width-law-recovery.manifest.json")
    slots = result["slots"]
    with np.load(root / "width-law-recovery.npz", allow_pickle=False) as saved:
        arrays = {key: saved[key].copy() for key in saved.files}
    eligible = sorted({s["observation_index"] for s in slots if s["parameters_SI"] is not None})
    if not eligible:
        return
    x, edges = arrays["pixel_centers_m"] * 1e9, arrays["pixel_edges_m"] * 1e9
    with plt.rc_context(
        {
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.2,
        }
    ):
        fig, axes = plt.subplots(
            len(eligible), 2, figsize=(13, 3.3 * len(eligible)), squeeze=False, layout="constrained"
        )
        selected = np.flatnonzero((x >= 750) & (x <= 753))
        start, stop = int(selected[0]), int(selected[-1]) + 1
        for a, i in enumerate(eligible):
            mask = arrays["fit_mask"][i]
            axes[a, 0].stairs(
                arrays["observed_counts"][i, start:stop],
                edges[start : stop + 1],
                color="#929BA2",
                label="Saved observation",
                linewidth=1,
            )
            for si, slot in enumerate(slots):
                if slot["observation_index"] == i and slot["parameters_SI"] is not None:
                    color = COLORS[slot["mode"]]
                    label = f"{slot['mode']} | {slot['fit_status']}"
                    axes[a, 0].stairs(
                        arrays["fitted_counts"][si, start:stop],
                        edges[start : stop + 1],
                        color=color,
                        label=label,
                        linestyle="--" if slot["mode"] == "constant_velocity" else "-",
                        linewidth=1.5,
                    )
                    axes[a, 1].plot(
                        x[mask],
                        arrays["weighted_residuals"][si, mask],
                        color=color,
                        linewidth=0.7,
                        alpha=0.85,
                        label=f"{slot['mode']} | chi²={slot['chi_square']:.3f}",
                    )
            axes[a, 0].set(
                xlabel="Native pixel wavelength / nm",
                ylabel="Observed / fitted counts",
                title=f"Observation {i} | original pixels",
                xlim=(750, 753),
            )
            axes[a, 1].set(
                xlabel="Original pixel center / nm",
                ylabel="(Fit - observation) / sigma",
                title=f"Observation {i} | saved weights, fixed ILSF",
            )
            axes[a, 1].axhline(0, color="#56616C", linewidth=0.7)
            for ax in axes[a]:
                ax.legend(fontsize=8)
        fig.suptitle(
            "Independent width-law recovery | same observations, no new noise", fontsize=13
        )
        finish(fig, root, FAMILIES[0])

        fig, axes = plt.subplots(2, 3, figsize=(13, 6.5), layout="constrained")
        titles = [
            "Excitation temperature change / K",
            "Upper column change / %",
            "Equivalent sigma at 800 nm / pm",
            "Source background change / %",
            "Response tilt change / fraction",
            "Background slope change / fraction",
        ]
        position = np.arange(len(eligible), dtype=float)
        for mode_index, mode in enumerate(COLORS):
            shifts = np.full((len(eligible), 6), np.nan)
            for a, i in enumerate(eligible):
                slot = next(s for s in slots if s["observation_index"] == i and s["mode"] == mode)
                if slot["parameters_SI"] is None:
                    continue
                p, reference = (
                    np.asarray(slot["parameters_SI"]),
                    np.asarray(slot["reference_parameters_SI"]),
                )
                equivalent = (
                    p[2] * result["display_pivot_wavelength_m"] / c
                    if mode == "constant_velocity"
                    else p[2]
                )
                shifts[a] = [
                    p[0] - reference[0],
                    100 * (p[1] / reference[1] - 1),
                    equivalent * 1e12,
                    100 * (p[3] / reference[3] - 1),
                    p[4] - reference[4],
                    p[5] - reference[5],
                ]
            for j, ax in enumerate(axes.flat):
                ax.bar(
                    position + (mode_index - 0.5) * 0.3,
                    shifts[:, j],
                    width=0.28,
                    color=COLORS[mode],
                    label=mode,
                )
                ax.set(title=titles[j], xticks=position, xticklabels=[f"Obs {i}" for i in eligible])
                if j != 2:
                    ax.axhline(0, color="#56616C", linewidth=0.7)
                else:
                    old = [
                        next(s for s in slots if s["observation_index"] == i)[
                            "reference_parameters_SI"
                        ][2]
                        * 1e12
                        for i in eligible
                    ]
                    ax.scatter(
                        position,
                        old,
                        color="#56616C",
                        marker="_",
                        s=120,
                        label="Saved width" if mode_index == 0 else None,
                    )
        axes[0, 0].legend(fontsize=8)
        axes[0, 2].legend(fontsize=8)
        fig.suptitle(
            "Parameter changes relative to saved joint fit | not error bars or confidence limits",
            fontsize=13,
        )
        finish(fig, root, FAMILIES[1])

        fig, axes = plt.subplots(
            1, len(eligible), figsize=(12, 4.2), squeeze=False, layout="constrained"
        )
        centers = arrays["line_centers_m"] * 1e9
        for a, i in enumerate(eligible):
            ax = axes[0, a]
            for si, slot in enumerate(slots):
                if slot["observation_index"] == i and slot["parameters_SI"] is not None:
                    ax.plot(
                        centers,
                        arrays["endpoint_line_sigmas_m"][si] * 1e12,
                        marker="o",
                        markersize=3,
                        color=COLORS[slot["mode"]],
                        label=slot["mode"],
                    )
            reference = next(s for s in slots if s["observation_index"] == i)[
                "reference_parameters_SI"
            ][2]
            ax.axhline(reference * 1e12, color="#56616C", ls="--", label="Saved joint width")
            ax.set(
                xlabel="Line center / nm",
                ylabel="Recovered intrinsic Gaussian sigma / pm",
                title=f"Observation {i} | conditional on nominal ILSF",
            )
            ax.legend(fontsize=8)
        fig.suptitle(
            "Recovered line-width patterns | finite declared support, no temperature conversion",
            fontsize=13,
        )
        finish(fig, root, FAMILIES[2])
