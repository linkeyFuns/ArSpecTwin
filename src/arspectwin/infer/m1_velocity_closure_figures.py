"""Saved-only deterministic closure figures and bilingual short summaries."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

from arspectwin.learn.m1_frozen_predictor import read_json

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = {"constant_wavelength": "#27618C", "constant_velocity": "#C16B2C"}
FAMILIES = ("velocity-closure-spectra", "velocity-closure-errors", "velocity-closure-costs")


def finish(fig: Any, root: Path, family: str) -> None:
    for suffix in (".png", ".svg"):
        fig.savefig(root / (family + suffix), dpi=160, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def render_closure(directory: str | Path) -> None:
    root = Path(directory)
    if any(
        (root / (family + suffix)).exists() for family in FAMILIES for suffix in (".png", ".svg")
    ):
        raise FileExistsError("refusing to overwrite closure figures")
    result = read_json(root / "velocity-closure.manifest.json")
    generation, slots = result["generation_rows"], result["slots"]
    with np.load(root / "velocity-closure.npz", allow_pickle=False) as saved:
        arrays = {key: saved[key].copy() for key in saved.files}
    ready = [g for g in generation if g["status"] == "generated"]
    if not ready:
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
            len(ready), 2, figsize=(13, 3 * len(ready)), squeeze=False, layout="constrained"
        )
        selected = np.flatnonzero((x >= 750) & (x <= 753))
        start, stop = int(selected[0]), int(selected[-1]) + 1
        for row, g in enumerate(ready):
            i = 2 * g["point_index"]
            ax, residual_ax = axes[row]
            ax.stairs(
                arrays["observed_counts"][i, start:stop],
                edges[start : stop + 1],
                color="#929BA2",
                label="CPU total expectation",
                linewidth=1.4,
            )
            for si, slot in enumerate(slots):
                if slot["observation_index"] == i and slot["parameters_SI"] is not None:
                    ax.stairs(
                        arrays["fitted_counts"][si, start:stop],
                        edges[start : stop + 1],
                        color=COLORS[slot["mode"]],
                        linestyle="--" if slot["mode"] == "constant_velocity" else "-",
                        label=slot["mode"],
                        linewidth=1,
                    )
                    mask = arrays["usable_mask"][i]
                    residual_ax.plot(
                        x[mask],
                        arrays["weighted_residuals"][si, mask],
                        color=COLORS[slot["mode"]],
                        label=slot["mode"],
                        linewidth=0.8,
                    )
            velocity = g["parameters_velocity_SI"][2]
            ax.set(
                xlabel="Native pixel wavelength / nm",
                ylabel="Expected / fitted counts",
                title=f"Declared velocity sigma {velocity:g} m/s",
            )
            residual_ax.set(
                xlabel="Original pixel center / nm",
                ylabel="(Fit - CPU expectation) / fixed sigma",
                title="Deterministic residual, not a random realization",
            )
            residual_ax.axhline(0, color="#56616C", linewidth=0.7)
            for panel in axes[row]:
                panel.legend(fontsize=8)
        fig.suptitle(
            "Known-velocity closure | CPU line + source continuum | fixed nominal ILSF", fontsize=13
        )
        finish(fig, root, FAMILIES[0])

        fig, axes = plt.subplots(2, 3, figsize=(13, 6.8), layout="constrained")
        titles = [
            "Excitation temperature error / K",
            "Upper column error / %",
            "Equivalent sigma error at 800 nm / %",
            "Source background error / %",
            "Response tilt error / fraction",
            "Background slope error / fraction",
        ]
        for mode, color in COLORS.items():
            for kind, style in (("cpu_total", "-"), ("fast_self_control", "--")):
                rows = [
                    (
                        g["parameters_velocity_SI"][2],
                        next(
                            s
                            for s in slots
                            if s["point_index"] == g["point_index"]
                            and s["mode"] == mode
                            and s["generation_kind"] == kind
                        ),
                    )
                    for g in ready
                ]
                valid = [(v, s) for v, s in rows if s["synthetic_score"] is not None]
                if not valid:
                    continue
                velocity = [v for v, _ in valid]
                score = np.array(
                    [
                        [
                            s["synthetic_score"]["common_absolute_errors_SI"][0],
                            100 * s["synthetic_score"]["common_relative_errors"][1],
                            100 * s["synthetic_score"]["common_relative_errors"][2],
                            100 * s["synthetic_score"]["common_relative_errors"][3],
                            s["synthetic_score"]["common_absolute_errors_SI"][4],
                            s["synthetic_score"]["common_absolute_errors_SI"][5],
                        ]
                        for _, s in valid
                    ]
                )
                for j, ax in enumerate(axes.flat):
                    ax.plot(
                        velocity,
                        score[:, j],
                        color=color,
                        linestyle=style,
                        marker="o" if kind == "cpu_total" else "x",
                        label=f"{mode} | {kind}",
                        markersize=4,
                    )
                    ax.set(title=titles[j], xlabel="Declared velocity sigma / m s$^{-1}$")
                    ax.axhline(0, color="#56616C", linewidth=0.6)
        axes[0, 0].legend(fontsize=7)
        fig.suptitle(
            "Synthetic design errors | CPU input vs fast self-control | no confidence intervals",
            fontsize=13,
        )
        finish(fig, root, FAMILIES[1])

        fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.5), layout="constrained")
        for mode, color in COLORS.items():
            for kind, style in (("cpu_total", "-"), ("fast_self_control", "--")):
                valid = [
                    (
                        g,
                        next(
                            s
                            for s in slots
                            if s["point_index"] == g["point_index"]
                            and s["mode"] == mode
                            and s["generation_kind"] == kind
                        ),
                    )
                    for g in ready
                ]
                valid = [(g, s) for g, s in valid if s.get("chi_square") is not None]
                if not valid:
                    continue
                velocity = [g["parameters_velocity_SI"][2] for g, _ in valid]
                cost = [s["chi_square"] for _, s in valid]
                axes[0].semilogy(
                    velocity,
                    np.maximum(cost, 1e-20),
                    color=color,
                    linestyle=style,
                    marker="o",
                    label=f"{mode} | {kind}",
                )
                if kind == "cpu_total":
                    axes[1].semilogy(
                        velocity, np.sqrt(cost), color=color, marker="o", label=f"Fitted {mode}"
                    )
        axes[1].semilogy(
            [g["parameters_velocity_SI"][2] for g in ready],
            [g["weighted_generation_difference_l2"] for g in ready],
            color="#56616C",
            linestyle=":",
            marker="s",
            label="CPU-fast difference before fitting",
        )
        axes[0].set(
            xlabel="Declared velocity sigma / m s$^{-1}$",
            ylabel="Weighted residual sum of squares",
            title="Deterministic cost | display floor $10^{-20}$ only",
        )
        axes[1].set(
            xlabel="Declared velocity sigma / m s$^{-1}$",
            ylabel="Weighted residual L2 norm",
            title="CPU input: fitted residual vs transport discrepancy",
        )
        for ax in axes:
            ax.legend(fontsize=7)
        fig.suptitle(
            "Objective comparisons are not noise significance or model probabilities", fontsize=13
        )
        finish(fig, root, FAMILIES[2])
    table = "\n".join(
        f"| {s['point_index']} | {s['generation_kind']} | {s['mode']} | "
        f"{s['status']} | {s.get('chi_square')} |"
        for s in slots
    )
    for lang in ("zh", "en"):
        title = (
            "已知速度源的确定性恢复闭环"
            if lang == "zh"
            else "Deterministic known-velocity recovery closure"
        )
        note = (
            "明确合成开发数据；固定仪器与权重，无随机噪声。真值仅事后评分，不参与拟合。"
            if lang == "zh"
            else (
                "Explicit synthetic development data, fixed instrument/weights, no random noise. "
                "Truth is post-fit scoring only."
            )
        )
        (root / ("velocity-closure." + lang + ".md")).write_text(
            f"# {title}\n\n{note}\n\n| point | input | law | status | cost |\n"
            f"|---|---|---|---|---|\n{table}\n\n"
            + "\n\n".join(f"![{family}]({family}.png)" for family in FAMILIES)
            + "\n",
            encoding="utf-8",
        )
