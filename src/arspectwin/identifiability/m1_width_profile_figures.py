"""Saved-only scientific figures for conditional width profiles."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from arspectwin.identifiability.m1_width_profile_constants import ARRAYS, RESULT
from arspectwin.learn.m1_frozen_predictor import read_json

COLORS = {"free_shapes": "#245a86", "saved_shapes": "#bd6b30", "frozen": "#67717b"}
NAMES = ("width-profile-objectives", "width-profile-nuisance", "width-profile-native-differences")


def render_results(directory: str | Path) -> None:
    root = Path(directory).resolve()
    if any((root / (name + "." + ext)).exists() for name in NAMES for ext in ("png", "svg")):
        raise FileExistsError("refusing to overwrite profile figures")
    payload = read_json(root / RESULT)
    slots = [
        (k, s) for k, s in enumerate(payload["slots"]) if s.get("baseline_chi_square") is not None
    ]
    indices = sorted({s["observation_index"] for _, s in slots})
    if not indices:
        return  # Failed/blocked rows remain in the manifest; no fabricated plots.
    with np.load(root / ARRAYS, allow_pickle=False) as saved:
        arrays = {name: saved[name].copy() for name in saved.files}

    def save(fig: Any, name: str) -> None:
        fig.savefig(root / (name + ".png"), dpi=170, bbox_inches="tight")
        fig.savefig(root / (name + ".svg"), bbox_inches="tight")
        plt.close(fig)

    style: dict[Any, Any] = {
        "font.size": 9,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.18,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    }
    with plt.rc_context(style):
        fig, axes = plt.subplots(
            1,
            len(indices),
            figsize=(5.3 * len(indices), 4.1),
            squeeze=False,
            constrained_layout=True,
        )
        for column, i in enumerate(indices):
            ax = axes[0, column]
            group = [(k, s) for k, s in slots if s["observation_index"] == i]
            for _, slot in group:
                points = slot["points"]
                x = [r["width_m"] * 1e12 for r in points]
                y = [
                    np.nan
                    if r.get("delta_profile_vs_saved_reference") is None
                    else r["delta_profile_vs_saved_reference"]
                    for r in points
                ]
                ax.plot(
                    x, y, marker="o", color=COLORS[slot["mode"]], label=slot["mode"], linewidth=1.7
                )
            slot = group[0][1]
            ax.plot(
                [p["width_m"] * 1e12 for p in slot["points"]],
                [
                    np.nan
                    if p.get("delta_frozen_vs_saved_reference") is None
                    else p["delta_frozen_vs_saved_reference"]
                    for p in slot["points"]
                ],
                "--",
                color=COLORS["frozen"],
                label="No nuisance adjustment",
            )
            ax.axvline(
                slot["reference_parameters_SI"][2] * 1e12,
                color="#35404a",
                linestyle=":",
                label="Saved joint width",
            )
            ax.axhline(0, color="#35404a", linewidth=0.7)
            ax.set(
                title=f"Observation {i} | saved {slot['source_fit_status']}",
                xlabel="Fixed intrinsic sigma / pm",
                ylabel="Chi-square minus saved joint reference",
            )
            ax.legend(fontsize=8)
        fig.suptitle(
            "Conditional width profiles | discrete local fits, no confidence interval", fontsize=12
        )
        save(fig, NAMES[0])

        fig, axes = plt.subplots(
            len(indices),
            3,
            figsize=(11, 3.25 * len(indices)),
            squeeze=False,
            constrained_layout=True,
        )
        for row, i in enumerate(indices):
            for _, slot in ((k, s) for k, s in slots if s["observation_index"] == i):
                valid = [p for p in slot["points"] if p.get("parameters_SI") is not None]
                x = [p["width_m"] * 1e12 for p in valid]
                for col, j, label in (
                    (0, 0, "Excitation temperature / K"),
                    (1, 4, "Response tilt / 1"),
                    (2, 5, "Background slope / 1"),
                ):
                    ax = axes[row, col]
                    ax.plot(
                        x,
                        [p["parameters_SI"][j] for p in valid],
                        "o-",
                        color=COLORS[slot["mode"]],
                        label=slot["mode"],
                    )
                    ax.set(
                        xlabel="Fixed intrinsic sigma / pm", ylabel=label, title=f"Observation {i}"
                    )
                    ax.legend(fontsize=8)
        fig.suptitle(
            "Nuisance compensation | both modes start from the same saved joint fit", fontsize=12
        )
        save(fig, NAMES[1])

        fig, axes = plt.subplots(
            len(indices),
            2,
            figsize=(11, 3.7 * len(indices)),
            squeeze=False,
            constrained_layout=True,
        )
        centers, edges = arrays["pixel_centers_m"], arrays["pixel_edges_m"]
        for row, i in enumerate(indices):
            group = [(k, s) for k, s in slots if s["observation_index"] == i]
            mask, sigma = arrays["fit_mask"][i], arrays["sigma_counts"][i]
            reference = arrays["saved_joint_reference_counts"][i]
            zoom = (centers >= 750e-9) & (centers < 753e-9)
            selected = np.flatnonzero(zoom)
            if selected.size:
                k, s = group[0]
                wi = len(s["points"]) - 1
                frozen = arrays[f"slot_{k}_frozen_predicted_counts"][wi]
                left = axes[row, 0]
                subset_edges = edges[selected[0] : selected[-1] + 2] * 1e9
                left.stairs(
                    arrays["observed_counts"][i, zoom],
                    subset_edges,
                    color="#a0a4a8",
                    label="Saved observed counts",
                )
                left.stairs(
                    reference[zoom], subset_edges, color="#35404a", label="Saved joint prediction"
                )
                left.stairs(
                    frozen[zoom],
                    subset_edges,
                    color=COLORS["frozen"],
                    linestyle="--",
                    label="Width only, 35 pm"
                    if s["points"][-1]["width_m"] == 35e-12
                    else "Width only, last grid point",
                )
                for k, slot in group:
                    prediction = arrays[f"slot_{k}_profile_predicted_counts"][-1]
                    left.stairs(
                        prediction[zoom],
                        subset_edges,
                        color=COLORS[slot["mode"]],
                        label=slot["mode"] + ", last point",
                    )
                left.set(
                    xlabel="Native wavelength / nm",
                    ylabel="Counts",
                    title=f"Observation {i} | native pixel-integrated line",
                )
                left.legend(fontsize=7)
            right = axes[row, 1]
            for k, slot in group:
                prediction = arrays[f"slot_{k}_profile_predicted_counts"][-1]
                right.plot(
                    centers[mask] * 1e9,
                    (prediction[mask] - reference[mask]) / sigma[mask],
                    color=COLORS[slot["mode"]],
                    label=slot["mode"] + ", last point",
                    linewidth=0.9,
                )
            right.set(
                xlabel="Native wavelength / nm",
                ylabel="(Model - saved reference) / sigma",
                title="Compensated spectrum change, original fit mask",
            )
            right.legend(fontsize=8)
        fig.suptitle(
            "Saved observation vs width perturbation | no interpolation or new noise", fontsize=12
        )
        save(fig, NAMES[2])
