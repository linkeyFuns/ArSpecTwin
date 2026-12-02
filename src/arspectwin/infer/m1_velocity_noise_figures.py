"""Saved-only paired noise plots; scatter and sample SD are not confidence intervals."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

from arspectwin.learn.m1_frozen_predictor import read_json

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = {"constant_wavelength": "#27618C", "constant_velocity": "#C16B2C"}
LABELS = {"constant_wavelength": "Constant wavelength", "constant_velocity": "Constant velocity"}
FAMILIES = ("velocity-noise-summary", "velocity-noise-parameters", "velocity-noise-spectra")


def finish(fig: Any, root: Path, family: str) -> None:
    for suffix in (".png", ".svg"):
        fig.savefig(root / (family + suffix), dpi=160, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def render_noise(directory: str | Path) -> None:
    root = Path(directory)
    if any((root / (f + s)).exists() for f in FAMILIES for s in (".png", ".svg")):
        raise FileExistsError("refusing to overwrite noisy closure figures")
    result = read_json(root / "velocity-noise.manifest.json")
    points = result["summary"]["points"]
    slots, draws = result["slots"], result["draws"]
    with np.load(root / "velocity-noise.npz", allow_pickle=False) as saved:
        arrays = {
            k: saved[k].copy()
            for k in (
                "pixel_centers_m",
                "observed_counts",
                "usable_mask",
                "fitted_counts",
                "weighted_residuals",
            )
        }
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
        for pi, point in enumerate(points):
            velocity = point["true_velocity_sigma_m_s"]
            eligible = [
                s
                for s in slots
                if s["point_index"] == point["point_index"]
                and s["mode"] == "constant_velocity"
                and s["synthetic_score"] is not None
            ]
            for j, s in enumerate(eligible):
                offset = (j - (len(eligible) - 1) / 2) * 45
                axes[0].scatter(
                    velocity + offset,
                    100 * s["synthetic_score"]["velocity_relative_error"],
                    facecolors=COLORS[s["mode"]] if s["status"] == "converged" else "none",
                    edgecolors=COLORS[s["mode"]],
                    s=38,
                    label="Finite estimate (open: limited/failed check)" if pi == j == 0 else None,
                )
            costs = point["wavelength_minus_velocity_chi_square"]
            for j, value in enumerate(costs):
                axes[1].scatter(
                    velocity + (j - (len(costs) - 1) / 2) * 45,
                    value,
                    color="#465666",
                    s=32,
                    label="Paired finite costs" if pi == j == 0 else None,
                )
        for ax in axes:
            ax.axhline(0, color="#777777", lw=1, ls="--")
            ax.set_xlabel("Declared synthetic velocity sigma (m/s); deterministic display offsets")
            ax.set_xticks([p["true_velocity_sigma_m_s"] for p in points])
            ax.legend(fontsize=8)
        axes[0].set_ylabel("Recovered velocity error (%)")
        axes[0].set_title("Matched-law recovery: all finite estimates")
        axes[1].set_ylabel("Chi-square: wavelength minus velocity")
        axes[1].set_title("Positive favors velocity cost; not a model probability")
        fig.suptitle(
            "Paired shot/read/ADC noise | 6 draws per point | fixed 100 pm ILSF", fontsize=12
        )
        finish(fig, root, FAMILIES[0])

        fig, axes = plt.subplots(2, 3, figsize=(13, 7), layout="constrained")
        ylabels = (
            "Excitation-temperature error (K)",
            "Upper-column error (%)",
            "Width error at 800 nm (pm)",
            "Source-background amplitude error (%)",
            "Response-tilt error (dimensionless)",
            "Background-slope error (dimensionless)",
        )
        for k, ax in enumerate(axes.flat):
            for mode_index, (mode, color) in enumerate(COLORS.items()):
                for pi, point in enumerate(points):
                    eligible = [
                        s
                        for s in slots
                        if s["point_index"] == point["point_index"]
                        and s["mode"] == mode
                        and s["synthetic_score"] is not None
                    ]
                    for j, s in enumerate(eligible):
                        score = s["synthetic_score"]
                        value = score["common_absolute_errors_SI"][k]
                        if k in (1, 3):
                            value = 100 * score["common_relative_errors"][k]
                        elif k == 2:
                            value *= 1e12
                        ax.scatter(
                            point["true_velocity_sigma_m_s"]
                            + (mode_index - 0.5) * 190
                            + (j - (len(eligible) - 1) / 2) * 27,
                            value,
                            s=23,
                            facecolors=color if s["status"] == "converged" else "none",
                            edgecolors=color,
                            label=LABELS[mode] if pi == j == 0 else None,
                        )
            ax.axhline(0, color="#777777", lw=1, ls="--")
            ax.set_ylabel(ylabels[k])
            ax.set_xlabel("Declared velocity sigma (m/s)")
            ax.set_xticks([p["true_velocity_sigma_m_s"] for p in points])
        axes[0, 0].legend(fontsize=8)
        fig.suptitle(
            "Six-parameter compensation under shared noise | open markers retain limited solutions",
            fontsize=12,
        )
        finish(fig, root, FAMILIES[1])

        fig, axes = plt.subplots(
            len(points), 2, figsize=(13, 3 * len(points)), squeeze=False, layout="constrained"
        )
        x = arrays["pixel_centers_m"] * 1e9
        window = (x >= 749.8) & (x <= 753.2)
        for row, point in enumerate(points):
            draw = next(d for d in draws if d["point_index"] == point["point_index"])
            i = draw["observation_index"]
            axes[row, 0].plot(
                x[window],
                arrays["observed_counts"][i][window],
                "o",
                ms=3,
                color="#465666",
                label="Same noisy native counts",
            )
            for si, s in enumerate(slots):
                if s["observation_index"] != i:
                    continue
                color = COLORS[s["mode"]]
                axes[row, 0].plot(
                    x[window],
                    arrays["fitted_counts"][si][window],
                    color=color,
                    lw=1.3,
                    label=LABELS[s["mode"]] + ": " + s["status"],
                )
                mask = arrays["usable_mask"][i]
                axes[row, 1].plot(
                    x[mask], arrays["weighted_residuals"][si][mask], color=color, lw=0.6, alpha=0.8
                )
            axes[row, 0].set_title(
                f"Declared sigma_v={point['true_velocity_sigma_m_s']:.0f} m/s"
                " | first preselected draw"
            )
            axes[row, 0].set_ylabel("Native counts")
            axes[row, 0].legend(fontsize=8)
            axes[row, 1].axhline(0, color="#777777", lw=0.7)
            axes[row, 1].set_ylabel("(Prediction - observation) / saved sigma")
            axes[row, 1].set_title("Shared mask and CPU-defined development weights")
            for ax in axes[row]:
                ax.set_xlabel("Air wavelength (nm)")
        finish(fig, root, FAMILIES[2])
    write_summaries(root, result)


def write_summaries(root: Path, result: dict[str, Any]) -> None:
    rows = []
    for p in result["summary"]["points"]:
        v = p["constant_velocity"]

        def fmt(x: float | None) -> str:
            return "NA" if x is None else f"{x:.3f}"

        rows.append(
            f"| {p['true_velocity_sigma_m_s']:.0f} | "
            f"{v['finite_estimates']}/{v['declared_slots']} | "
            f"{fmt(v['velocity_bias_m_s'])} | {fmt(v['velocity_sample_sd_m_s'])} | "
            f"{fmt(v['velocity_rmse_m_s'])} | {v['boundary_slots']} | "
            f"{p['velocity_lower_cost_pairs']}/{p['paired_finite_costs']} |"
        )
    table = "\n".join(rows)
    statuses = dict(Counter(s["status"] for s in result["slots"]))
    cpu = dict(Counter(s["endpoint_CPU_status"] for s in result["slots"]))
    for lang, title, explanation, headers, limitations in (
        (
            "zh",
            "保存CPU期望谱的含噪声配对闭环",
            "偏差、样本标准差和RMSE均包含触边等有限估计；分母与状态单独保留。正代价差表示本次速度模型代价较低。",
            "真σv(m/s) | 有限/声明 | 偏差(m/s) | 样本SD(m/s) | RMSE(m/s) | 触边 | "
            "速度代价较低/有限对",
            "本次每点6次合成抽样，未计算置信区间或模型概率。"
            "权重来自已知CPU期望谱，是开发用oracle权重，不是实验估计。"
            "仪器ILSF固定100 pm；只对预选6个终点做独立完整CPU检查，其他终点未检查。"
            "触边结果不能作为无约束准确度。",
        ),
        (
            "en",
            "Paired noisy closure on saved CPU expectations",
            "Bias, sample SD and RMSE include bounded and other finite estimates, "
            "with denominators/statuses retained. Positive cost difference means "
            "lower velocity-law cost for that draw.",
            "True sigma_v (m/s) | Finite/declared | Bias (m/s) | Sample SD (m/s) | RMSE (m/s) | "
            "Boundary | Velocity lower cost/finite pairs",
            "Only six synthetic draws per point in this run; no confidence interval "
            "or model probability. Saved CPU-mean weights are development oracle weights, "
            "not experimental estimates. ILSF is fixed at 100 pm. Only six preselected "
            "endpoints receive independent full CPU checks; other endpoints remain unchecked. "
            "Bounded estimates do not establish unconstrained accuracy.",
        ),
    ):
        text = f"# {title}\n\n{explanation}\n\n| {headers} |\n"
        text += f"|---|---|---|---|---|---|---|\n{table}\n\n"
        text += f"Fit statuses: `{statuses}`. CPU statuses: `{cpu}`.\n\n{limitations}\n\n"
        text += "![Paired summary](velocity-noise-summary.png)\n\n"
        text += "![Parameter errors](velocity-noise-parameters.png)\n\n"
        text += "![Spectra and residuals](velocity-noise-spectra.png)\n"
        (root / f"velocity-noise.{lang}.md").write_text(text, encoding="utf-8")
