"""Saved-only exposure figures: descriptive scatter, nuisance bounds and saturation."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

from arspectwin.learn.m1_frozen_predictor import read_json

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = {0.1: "#465666", 0.2: "#27618C", 0.5: "#C16B2C", 1.0: "#8B5868"}
FAMILIES = (
    "velocity-exposure-stability",
    "velocity-exposure-costs",
    "velocity-exposure-saturation",
)


def finish(fig: Any, root: Path, family: str) -> None:
    for suffix in (".png", ".svg"):
        fig.savefig(root / (family + suffix), dpi=160, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def render_exposure(directory: str | Path) -> None:
    root = Path(directory)
    if any((root / (f + s)).exists() for f in FAMILIES for s in (".png", ".svg")):
        raise FileExistsError("refusing to overwrite exposure figures")
    result = read_json(root / "velocity-exposure.manifest.json")
    spec = read_json(root / "velocity-exposure.inputs.json")
    cases = result["comparisons"]
    exposures = [c["exposure_s"] for c in cases]
    points = cases[0]["points"]
    with np.load(root / "velocity-exposure.npz", allow_pickle=False) as saved:
        x, y = saved["pixel_centers_m"].copy() * 1e9, saved["observed_counts"].copy()
    with np.load(root / "linear-scaled-means.npz", allow_pickle=False) as saved:
        means = saved["scaled_expected_counts"].copy()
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
            len(points), 3, figsize=(14, 3 * len(points)), squeeze=False, layout="constrained"
        )
        for row, point in enumerate(points):
            pi = point["point_index"]
            rows = [next(p for p in c["points"] if p["point_index"] == pi) for c in cases]
            velocity_sd, temperature_sd = [], []
            for p in rows:
                v = p["constant_velocity"]
                velocity_sd.append(
                    np.nan if v["velocity_sample_sd_m_s"] is None else v["velocity_sample_sd_m_s"]
                )
                sd = v["common_error_sample_sd_SI"]
                temperature_sd.append(np.nan if sd is None else sd[0])
            for col, values, label in (
                (0, velocity_sd, "Velocity sample SD (m/s)"),
                (1, temperature_sd, "Excitation-temperature sample SD (K)"),
            ):
                axes[row, col].plot(exposures, values, "o-", color="#C16B2C", lw=1.3)
                for t, value in zip(exposures, values, strict=True):
                    if not np.isfinite(value):
                        axes[row, col].text(
                            t,
                            0.1,
                            "No fit:\nsaturated",
                            transform=axes[row, col].get_xaxis_transform(),
                            ha="center",
                            fontsize=9,
                            color="#8B5868",
                        )
                axes[row, col].set_ylabel(label)
                axes[row, col].set_ylim(bottom=0)
            positions = np.arange(len(exposures))
            bounds = [p["constant_velocity"]["boundary_slots"] for p in rows]
            unavailable = [
                p["constant_velocity"]["declared_slots"]
                - p["constant_velocity"]["finite_estimates"]
                for p in rows
            ]
            axes[row, 2].bar(
                positions - 0.17, bounds, 0.34, color="#C16B2C", label="Finite but bounded"
            )
            axes[row, 2].bar(
                positions + 0.17, unavailable, 0.34, color="#8B5868", label="No estimate / blocked"
            )
            axes[row, 2].set_xticks(positions, [f"{t:g}" for t in exposures])
            axes[row, 2].set_ylabel("Matched-law slots / 6 declared")
            axes[row, 2].set_ylim(0, 6.8)
            for col in (0, 1):
                axes[row, col].set_xticks(exposures)
                axes[row, col].set_xlim(0.05, 1.07)
            for ax in axes[row]:
                ax.set_xlabel("Single-exposure duration (s)")
                ax.set_title(f"Declared sigma_v={point['true_velocity_sigma_m_s']:.0f} m/s")
        axes[0, 2].legend(fontsize=8)
        fig.suptitle(
            "Exposure design | fixed 100 pm ILSF | six draws per point | 0.1 s baseline reused",
            fontsize=12,
        )
        finish(fig, root, FAMILIES[0])

        fig, axes = plt.subplots(
            1, len(points), figsize=(14, 4), squeeze=False, layout="constrained"
        )
        for col, point in enumerate(points):
            ax = axes[0, col]
            for case in cases:
                p = next(p for p in case["points"] if p["point_index"] == point["point_index"])
                values = p["wavelength_minus_velocity_chi_square"]
                t = case["exposure_s"]
                if values:
                    offsets = (np.arange(len(values)) - (len(values) - 1) / 2) * 0.006
                    ax.scatter(t + offsets, values, color=COLORS.get(t, "#465666"), s=32)
                else:
                    ax.text(
                        t,
                        0.1,
                        "Saturated:\nno cost pair",
                        ha="center",
                        fontsize=9,
                        color="#8B5868",
                        transform=ax.get_xaxis_transform(),
                    )
            ax.axhline(0, color="#777777", lw=1, ls="--")
            ax.set_xticks(exposures)
            ax.set_xlim(0.05, 1.07)
            ax.set_xlabel("Exposure (s); display offsets only")
            ax.set_ylabel("Chi-square: wavelength minus velocity")
            ax.set_title(f"Declared sigma_v={point['true_velocity_sigma_m_s']:.0f} m/s")
        fig.suptitle(
            "Shared observation within each law pair; independent draws across exposures"
            " | no model probability",
            fontsize=11,
        )
        finish(fig, root, FAMILIES[1])

        fig, axes = plt.subplots(
            len(points), 2, figsize=(13, 3 * len(points)), squeeze=False, layout="constrained"
        )
        for row, point in enumerate(points):
            pi = point["point_index"]
            reference = next(m for m in result["mean_rows"] if m["point_index"] == pi)
            peak_nm = float(x[np.nanargmax(means[reference["mean_index"]])])
            selected = (x >= peak_nm - 1.2) & (x <= peak_nm + 1.2)
            for t in spec["config"]["exposures_s"]:
                draw = next(
                    d for d in result["draws"] if d["point_index"] == pi and d["exposure_s"] == t
                )
                expected = means[draw["mean_index"]]
                sampled = y[draw["observation_index"]]
                color = COLORS.get(t, "#465666")
                axes[row, 0].plot(
                    x[selected],
                    expected[selected],
                    "--",
                    color=color,
                    lw=1,
                    label=f"{t:g} s pre-ADC mean",
                )
                axes[row, 0].plot(
                    x[selected],
                    sampled[selected],
                    "o-",
                    color=color,
                    lw=1,
                    ms=3,
                    label=f"{t:g} s counts: {draw['status']}",
                )
                axes[row, 1].plot(
                    x[selected],
                    (sampled / t)[selected],
                    "o-",
                    color=color,
                    lw=1,
                    ms=3,
                    label=f"{t:g} s observed rate",
                )
            axes[row, 0].axhline(65535, color="#777777", lw=1, ls=":", label="Declared full well")
            axes[row, 0].set_ylabel("Counts: expectation vs clipped observation")
            axes[row, 1].set_ylabel("Observed counts / exposure (counts/s)")
            axes[row, 0].set_title(
                f"Declared sigma_v={point['true_velocity_sigma_m_s']:.0f} m/s"
                " | strongest native peak"
            )
            axes[row, 1].set_title("Saturation distorts the apparent count rate")
            axes[row, 0].legend(fontsize=7, ncol=2)
            axes[row, 1].legend(fontsize=8)
            for ax in axes[row]:
                ax.set_xlabel("Air wavelength (nm)")
        finish(fig, root, FAMILIES[2])
    write_summaries(root, result)


def write_summaries(root: Path, result: dict[str, Any]) -> None:
    def fmt(x: float | None) -> str:
        return "NA" if x is None else f"{x:.3f}"

    table_rows = []
    for case in result["comparisons"]:
        for p in case["points"]:
            v = p["constant_velocity"]
            sd = v["common_error_sample_sd_SI"]
            table_rows.append(
                f"| {case['exposure_s']:g} | {p['true_velocity_sigma_m_s']:.0f} | "
                f"{v['finite_estimates']}/{v['declared_slots']} | {fmt(v['velocity_bias_m_s'])} | "
                f"{fmt(v['velocity_sample_sd_m_s'])} | {fmt(None if sd is None else sd[0])} | "
                f"{v['boundary_slots']} | "
                f"{p['velocity_lower_cost_pairs']}/{p['paired_finite_costs']} |"
            )
    rows = "\n".join(table_rows)
    statuses = dict(Counter(s["status"] for s in result["slots"]))
    draws = dict(Counter(d["status"] for d in result["draws"]))
    for lang, title, explanation, header, caution in (
        (
            "zh",
            "曝光量对照：稳定性与饱和边界",
            "0.1 s统计直接引用阶段120，不重新抽样或拟合。"
            "每点每曝光6次抽样，描述统计包含触边有限解。"
            "曝光间使用独立随机流，两模型在每份观测内配对。",
            "曝光(s) | 真σv(m/s) | 有限/声明 | 速度偏差(m/s) | 速度样本SD(m/s) | "
            "激发温度样本SD(K) | 触边 | 速度代价较低/有限对",
            "NA表示没有可统计估计，不是零误差。1 s饱和观测全部保存且不删强峰拟合。"
            "样本SD不是置信区间；代价差不是模型概率；激发温度不是电子温度。"
            "仪器ILSF和支持域固定，权重是CPU均值定义的开发权重。",
        ),
        (
            "en",
            "Exposure design: stability and saturation boundary",
            "The 0.1 s statistics are reused from stage 120 without drawing or fitting again. "
            "Six draws per point/exposure; finite bounded estimates remain "
            "in descriptive statistics. "
            "Draws are independent across exposures, paired between laws within an observation.",
            "Exposure (s) | True sigma_v (m/s) | Finite/declared | Velocity bias (m/s) | "
            "Velocity sample SD (m/s) | Excitation-T sample SD (K) | Bounds | "
            "Velocity lower cost/finite pairs",
            "NA means no estimate, not zero error. Saturated 1 s observations are retained without "
            "removing strongest peaks to fit. Sample SD is not a confidence interval; "
            "cost difference is not model probability; excitation temperature is not "
            "electron temperature. ILSF/supports "
            "are fixed; weights are development oracle weights from CPU means.",
        ),
    ):
        text = f"# {title}\n\n{explanation}\n\n| {header} |\n"
        text += f"|---|---|---|---|---|---|---|---|\n{rows}\n\n"
        text += f"Draw statuses: `{draws}`. Fit statuses: `{statuses}`.\n\n{caution}\n\n"
        for family in FAMILIES:
            text += f"![{family}]({family}.png)\n\n"
        (root / f"velocity-exposure.{lang}.md").write_text(text, encoding="utf-8")
