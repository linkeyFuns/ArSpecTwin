"""Saved-only native sampling figures and bilingual scalar report."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def phase_envelopes(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Min/max are over declared grid phases, not noise confidence intervals."""
    groups: dict[tuple[int, int, str], list[dict[str, Any]]] = {}
    for d in records:
        groups.setdefault((d["point_index"], d["pixel_count"], d["noise_mode"]), []).append(d)
    result = []
    for (pi, count, noise), rows in sorted(groups.items()):
        values = [r["unknown_ILSF_velocity_norm"] for r in rows]
        known = [r["known_ILSF_velocity_norm"] for r in rows]
        finite = all(v is not None and np.isfinite(v) for v in values)
        low, high = (min(values), max(values)) if finite else (None, None)
        result.append(dict(point_index=pi, pixel_count=count, noise_mode=noise,
            phases=len(rows), known_ILSF_norm_min=min(known), known_ILSF_norm_max=max(known),
            unknown_ILSF_norm_min=low, unknown_ILSF_norm_max=high,
            unknown_ILSF_phase_max_min_ratio=high / low if low is not None and low > 0 else None,
            status="computed" if finite else "retained_unresolved_phase"))
    return result


def write_report(root: Path, spec: dict[str, Any], result: dict[str, Any],
                 arrays: dict[str, Any]) -> None:
    envelopes = phase_envelopes(result["diagnostics"])
    for name, records in (("conditions", result["rows"]), ("width-diagnostics", result[
            "diagnostics"]), ("line-pixel-phases", result["line_records"]),
            ("phase-envelopes", envelopes)):
        with (root / f"{name}.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows([{k: json.dumps(v) if isinstance(v, list) else v
                              for k, v in row.items()} for row in records])
    colors = ["#136F93", "#D18527", "#7E4C91", "#4B7963"]
    cfg = spec["config"]
    points, pixels, phases = cfg["point_indices"], cfg["pixel_counts"], cfg["phase_fractions"]
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "svg.fonttype": "none"})

    def save(fig: Any, name: str) -> None:
        fig.savefig(root / f"{name}.png", dpi=180, bbox_inches="tight")
        fig.savefig(root / f"{name}.svg", bbox_inches="tight")
        plt.close(fig)

    fig, axes = plt.subplots(2, 2, figsize=(12, 8), sharex=True)
    pi = points[0]
    # Row0: density at phase0. Row1: phase at2048 pixels.
    for column, k in enumerate(arrays["continuous_line_indices"]):
        center = arrays["line_centers_m"][k] * 1e9
        for ri in range(2):
            ax = axes[ri, column]
            ax.plot(arrays["continuous_offset_nm"],
                    arrays[f"point_{pi:03d}_continuous_counts_per_nm"][column],
                    "--", color="#222222", lw=1.5, label="Same continuous convolved line")
            selected = [r for r in result["rows"] if r["point_index"] == pi and (
                r["phase_fraction"] == 0 if ri == 0 else r["pixel_count"] == pixels[0])]
            for i, row in enumerate(selected):
                edges = arrays[f"geometry_{row['geometry_index']:03d}_pixel_edges_m"] * 1e9
                signal = arrays[f"case_{row['condition_index']:03d}_line_counts"]
                mask = (edges[1:] > center - 0.6) & (edges[:-1] < center + 0.6)
                indices = np.flatnonzero(mask)
                lo, hi = indices[0], indices[-1] + 1
                label = (f"{row['pixel_count']} pixels" if ri == 0 else
                         f"Grid phase {row['phase_fraction']:.2f} pixel")
                ax.stairs(signal[lo:hi] / np.diff(edges)[lo:hi], edges[lo:hi + 1] - center,
                          color=colors[i], lw=1.3, label=label)
            ax.set_xlim(-0.5, 0.5)
            ax.set_title(f"P{pi + 1}, Ar I {center:.3f} nm — " +
                         ("pixel density, phase0" if ri == 0 else "grid phase,2048 pixels"))
            ax.set_xlabel("Offset from air line center (nm)")
            ax.set_ylabel("Counts / pixel width (counts nm$^{-1}$)")
            ax.grid(alpha=0.18)
            if column == 0:
                ax.legend(fontsize=8)
    fig.suptitle("Fixed source and optical FWHM0.10nm: continuous reference vs pixel averages")
    fig.tight_layout()
    save(fig, "pixel-integrated-profiles")

    fig, axes = plt.subplots(len(points), 2, figsize=(11, 7), squeeze=False,
                             layout="constrained")
    maximum = max(d["unknown_ILSF_velocity_norm"] or 0 for d in result["diagnostics"])
    for ri, pi in enumerate(points):
        for column, mode in enumerate(("shot_only", "shot_read_ADC")):
            matrix = np.asarray([[next(d["unknown_ILSF_velocity_norm"] for d in result[
                "diagnostics"] if d["point_index"] == pi and d["pixel_count"] == n
                and d["phase_fraction"] == phase and d["noise_mode"] == mode)
                for phase in phases] for n in pixels], dtype=float)
            ax = axes[ri, column]
            heat = ax.imshow(matrix, origin="lower", aspect="auto", cmap="viridis",
                             vmin=0, vmax=maximum)
            ax.set_xticks(range(len(phases)), [str(p) for p in phases])
            ax.set_yticks(range(len(pixels)), [str(n) for n in pixels])
            for i in range(len(pixels)):
                for j in range(len(phases)):
                    ax.text(j, i, f"{matrix[i, j]:.1f}", ha="center", va="center",
                            color="white" if matrix[i, j] < 0.55 * maximum else "black")
            ax.set_title(f"P{pi + 1} — {mode}")
            ax.set_xlabel("Grid phase / interior pixel")
            ax.set_ylabel("Native pixels over200–1100nm")
    fig.colorbar(heat, ax=axes.ravel().tolist(),
                 label="Velocity norm after amplitude + ILSF removal")
    fig.suptitle("Local width sensitivity; shared color scale, not fitted uncertainty")
    save(fig, "phase-width-information")

    fig, axes = plt.subplots(1, len(points), figsize=(12, 4.8), squeeze=False)
    for pi, ax in zip(points, axes[0], strict=True):
        for mode, color in (("shot_only", colors[0]), ("shot_read_ADC", colors[1])):
            rows = [r for r in envelopes if r["point_index"] == pi and r["noise_mode"] == mode]
            low = np.asarray([r["unknown_ILSF_norm_min"] for r in rows], dtype=float)
            high = np.asarray([r["unknown_ILSF_norm_max"] for r in rows], dtype=float)
            ax.fill_between([r["pixel_count"] for r in rows], low, high, color=color,
                            alpha=0.15, label=mode + ": four-phase min–max")
            ax.plot([r["pixel_count"] for r in rows],
                    low, "o-", color=color)
            ax.plot([r["pixel_count"] for r in rows],
                    high, "o--", color=color)
        ax.set_xscale("log", base=2)
        ax.set_xticks(pixels, [str(n) for n in pixels])
        ax.set_xlabel("Native pixel count; fixed total line photons")
        ax.set_ylabel("Velocity norm after amplitude + ILSF removal")
        ax.set_title(f"P{pi + 1}, optical FWHM={cfg['ilsf_fwhm_nm']:.2f} nm")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.18)
    fig.suptitle("Sampling and per-pixel electronics: phase envelopes are NOT confidence intervals")
    fig.tight_layout()
    save(fig, "density-noise-envelopes")
    for lang in ("zh", "en"):
        body = (
            "# 固定光学分辨率下的像素密度与网格相位\n\n"
            "第147步：P3/P4两速度源×4像素密度×4网格相位，共32工况。"
            "固定源、曝光、响应与0.10nm光学ILSF；只含谱线信号。"
            "复用第146步两个4096像素/零相位基准及其两级导数与CPU参考，"
            "30个新工况，7个预选新数值参考；另外23工况未独立数值传播。\n\n"
            "内部边界整体移动指定像素比例；200–1100nm端点不变，首末像素吸收"
            "边界调整，不位于分析波段。网格相位不是每条谱线实际相位，实际位置"
            "在逐线CSV记录。总响应加权线光子保持；每像素暗/读出/ADC参数固定，"
            "因此总暗噪声与读出成本随像素数改变。\n\n"
            "仅散粒模式包含线信号和暗计数散粒；完整模式再加读出和ADC项。"
            "没有随机抽样。导数针对log速度/log仪器宽度，去除12条独立振幅；"
            "再去除仪器宽度列所得速度范数不是置信区间。背景与校准等扰动仍未纳入。"
            "四相位min–max是声明网格范围，不是统计误差条或连续最坏情形。\n\n"
            if lang == "zh" else
            "# Native density and grid phase at fixed optical resolution\n\n"
            "Step147:P3/P4×4 pixel densities×4 phases=32 conditions. Source, exposure, "
            "response and optical0.10nm ILSF fixed; line-only. Two saved4096/phase0 "
            "baselines, derivatives and CPU references reused. Thirty new conditions, "
            "seven preselected new numerical controls;23 not independently propagated.\n\n"
            "Only interior edges are translated. Detector endpoints200–1100nm stay fixed; "
            "first/last pixels absorb adjustments outside the analyzed band. Grid phase is "
            "not actual per-line phase; CSV records the latter. Integrated response-weighted "
            "line photons remain fixed. Electronics/dark per pixel remain fixed, so total "
            "dark/read contributions change with pixel count.\n\n"
            "Shot-only weights include line+dark shot variance; full weights add read and "
            "ADC terms. No random draws. Log-velocity/log-ILSF derivatives remove12 "
            "independent amplitudes; further removing ILSF gives a velocity sensitivity norm, "
            "not confidence intervals. Continuum/calibration nuisance omitted. Four-phase "
            "min–max is a declared-grid envelope, not statistical "
            "or continuous worst-case bounds.\n\n"
        )
        body += (f"Successful counters: `{result['counters']}`; {result['duration_s']:.3f} s.\n\n"
                 "![Pixel profiles](pixel-integrated-profiles.png)\n\n"
                 "![Phase and width information](phase-width-information.png)\n\n"
                 "![Density / electronics](density-noise-envelopes.png)\n\n"
                 "[Conditions](conditions.csv) · [Width diagnostics](width-diagnostics.csv) · "
                 "[Actual line phases](line-pixel-phases.csv) · "
                 "[Phase envelopes](phase-envelopes.csv)\n")
        (root / f"results.{lang}.md").write_text(body, encoding="utf-8", newline="\n")
