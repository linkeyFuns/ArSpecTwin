"""Render saved line-only scan arrays; no propagation or fitting in this module."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def write_report(root: Path, spec: dict[str, Any], result: dict[str, Any],
                 arrays: dict[str, Any]) -> None:
    for name in ("rows", "diagnostics"):
        records = result[name]
        with (root / f"{name}.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows([{k: json.dumps(v) if isinstance(v, list) else v
                              for k, v in row.items()} for row in records])
    colors = ["#136F93", "#D18527", "#7E4C91", "#4B7963"]
    widths = spec["config"]["ilsf_fwhm_nm"]
    x = arrays["pixel_centers_m"] * 1e9
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "svg.fonttype": "none"})

    def save(fig: Any, name: str) -> None:
        fig.savefig(root / f"{name}.png", dpi=180, bbox_inches="tight")
        fig.savefig(root / f"{name}.svg", bbox_inches="tight")
        plt.close(fig)

    fig, axes = plt.subplots(3, 2, figsize=(13, 10), sharex=True)
    for point, ax in zip(spec["points"], axes.flat, strict=True):
        pi = point["point_index"]
        for row in result["rows"]:
            if row["point_index"] == pi:
                wi = widths.index(row["ilsf_fwhm_nm"])
                ax.plot(x, arrays["line_counts"][row["condition_index"]], lw=0.9,
                        color=colors[wi], label=f"ILSF {row['ilsf_fwhm_nm']:.2f} nm")
        p = point["parameters_velocity_SI"]
        ax.set_title(f"P{pi + 1}: T_exc={p[0]:.0f} K, sigma_v={p[2]:.0f} m/s")
        ax.set_xlim(650, 950)
        ax.set_ylabel("Line signal / native pixel (counts)")
        ax.grid(alpha=0.18)
    axes[0, 0].legend(fontsize=9)
    for ax in axes[-1]:
        ax.set_xlabel("Air wavelength (nm)")
    fig.suptitle("Fixed source, changed ILSF — 4096 native pixels; no continuum/dark in curves",
                 y=0.99)
    fig.tight_layout()
    save(fig, "native-line-spectra")

    fig, axes = plt.subplots(2, 2, figsize=(12, 8), sharex=True)
    indices = arrays["profile_line_indices"]
    offset = arrays["profile_offset_m"] * 1e9
    for ri, pi in enumerate((2, 3)):
        rows = [r for r in result["rows"] if r["point_index"] == pi]
        for li, k in enumerate(indices):
            ax = axes[ri, li]
            center = arrays["line_centers_m"][k] * 1e9
            row0 = rows[0]["condition_index"]
            ax.plot(offset, arrays["response_weighted_intrinsic_density_per_m"][row0, li]
                    * 1e-9, "--", color="#222222", lw=1.3, label="Response-weighted intrinsic")
            for row in rows:
                ci, wi = row["condition_index"], widths.index(row["ilsf_fwhm_nm"])
                ax.plot(offset, arrays["convolved_density_per_m"][ci, li] * 1e-9,
                        color=colors[wi], label=f"After ILSF {widths[wi]:.2f} nm")
            ax.set_title(f"P{pi + 1}, isolated Ar I {center:.3f} nm")
            ax.set_xlim(-0.38, 0.38)
            ax.set_ylabel("Weighted density (W m$^{-2}$ sr$^{-1}$ nm$^{-1}$)")
            ax.set_xlabel("Offset from air line center (nm)")
            ax.grid(alpha=0.18)
    axes[0, 0].legend(fontsize=8)
    fig.suptitle("Continuous isolated-line profiles: affine response applied BEFORE convolution")
    fig.tight_layout()
    save(fig, "intrinsic-convolved-lines")

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    for pi in range(len(spec["points"])):
        ds = [d for d in result["diagnostics"] if d["point_index"] == pi
              and d["region"] == "full_650_950"]
        axes[0].plot([d["ilsf_fwhm_nm"] for d in ds],
                     [abs(d["projected_column_correlation"]) for d in ds],
                     "o-", label=f"P{pi + 1}")
        axes[1].plot([d["ilsf_fwhm_nm"] for d in ds],
                     [d["normalized_singular_ratio"] for d in ds], "o-", label=f"P{pi + 1}")
    axes[0].set_ylabel("Absolute projected width-column correlation")
    axes[1].set_ylabel("Normalized Jacobian s_min / s_max")
    for ax in axes:
        ax.set_xlabel("Instrument Gaussian FWHM (nm)")
        ax.grid(alpha=0.18)
        ax.legend(ncol=3, fontsize=8)
    fig.suptitle("Local log-width geometry after removing 12 independent line amplitudes")
    fig.tight_layout()
    save(fig, "width-coupling")
    full = [d for d in result["diagnostics"] if d["region"] == "full_650_950"]
    correlation_range = [min(abs(d["projected_column_correlation"]) for d in full),
                         max(abs(d["projected_column_correlation"]) for d in full)]
    for lang in ("zh", "en"):
        if lang == "zh":
            body = (
                "# 速度本征宽度—仪器分辨率受控扫描\n\n"
                "第146步：固定6源点，只改仪器高斯FWHM，18个谱线工况。"
                "新曲线不含源连续背景与暗计数；不是完整观测谱。"
                "源端激发温度、柱密度、速度宽度、响应倾斜及曝光均沿用保存源点。"
                "速度宽度是声明的视线高斯标准差，不转换为气体或电子温度。\n\n"
                "谱线响应先相乘再卷积，按原生像素边界解析积分。"
                "改变ILSF后没有复用旧连续背景基底，仅复用原子数据及几何。"
                "连续孤立线图不是插值得到的像素谱；原生像素谱另图展示。\n\n"
                "局部导数针对log速度宽度/log仪器FWHM；固定每工况的合成谱线+暗"
                "计数散粒/读出/ADC权重，投影掉每条谱线独立振幅。"
                "这不是完整六参数反演，不含背景/波长标定/ILSF形状等扰动，"
                "不输出置信区间。三个波段的光子数和像素数不同，波段比较不能"
                "只归因于波长跨度。归一化奇异值比只衡量列的几何关系，不代表绝对精度。\n\n"
                "高斯卷积恒等式：sigma_comb,j²=(lambda_j sigma_v/c)²"
                "+(FWHM_inst/[2 sqrt(2 ln2)])²。不同波长理论上提供两个宽度的"
                "不同系数，但有限采样仍可能高度相关。高斯多普勒线型依据参见"
                "[NIST线型说明](https://physics.nist.gov/Pubs/AtSpec/node20.html)；"
                "本步不采用其热温度换算公式，而直接指定速度宽度。\n\n"
                f"全波段投影列相关系数绝对值范围：{correlation_range[0]:.6f}–"
                f"{correlation_range[1]:.6f}。18工况均留存两级导数及状态，"
                "6预选数值卷积核对；另外12项未独立数值传播。\n\n"
            )
        else:
            body = (
                "# Controlled velocity-width / instrument-resolution scan\n\n"
                "Step146: six fixed source points × three Gaussian instrument FWHMs. "
                "These are LINE-ONLY spectra, excluding source continuum and dark in curves; "
                "not full observations. Saved excitation temperature, column density, velocity "
                "width, response tilt and exposure are retained. LOS velocity sigma is not "
                "converted into electron or gas temperature.\n\n"
                "Affine response precedes convolution; counts use exact native-pixel integrals. "
                "No changed-ILSF continuum cache is reused. Continuous isolated profiles are "
                "analytic densities, not interpolated detector counts.\n\n"
                "Two-step derivatives use log velocity sigma/log instrument FWHM. Oracle "
                "line+dark shot/read/ADC weights are fixed within each condition; independent "
                "amplitudes of all12 lines are projected out. This is not six-parameter recovery "
                "and omits continuum/calibration/ILSF-shape nuisance. No intervals are reported. "
                "Regions differ in photons and pixels, not just wavelength span. Normalized "
                "singular ratios measure column geometry, not absolute precision.\n\n"
                "Gaussian variance identity: sigma_comb,j²=(lambda_j sigma_v/c)² + "
                "(FWHM_inst/[2 sqrt(2 ln2)])². Different wavelengths give distinct coefficients, "
                "but finite sampling can remain strongly correlated. See "
                "[NIST line shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html) for "
                "Gaussian Doppler profiles; this study specifies velocity width rather than "
                "using a thermal-temperature conversion.\n\n"
                f"Full-band absolute projected correlations: {correlation_range[0]:.6f}–"
                f"{correlation_range[1]:.6f}. All18 conditions retain two derivative levels; "
                "six preselected numerical convolution controls; "
                "12 not independently propagated.\n\n"
            )
        body += (f"Execution: `{result['counters']}`; {result['duration_s']:.3f} s.\n\n"
                 "![Intrinsic / convolved](intrinsic-convolved-lines.png)\n\n"
                 "![Native pixel spectra](native-line-spectra.png)\n\n"
                 "![Local width coupling](width-coupling.png)\n\n"
                 "[Conditions](rows.csv) · [Local diagnostics](diagnostics.csv) · "
                 "[Numerical manifest](velocity-instrument.manifest.json)\n\n"
                 "Next: controlled native pixel-density/phase ablation at fixed width and source; "
                 "no uncalibrated double-width default change.\n")
        (root / f"results.{lang}.md").write_text(body, encoding="utf-8", newline="\n")
