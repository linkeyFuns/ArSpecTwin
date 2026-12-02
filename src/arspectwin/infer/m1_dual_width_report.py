"""Saved fit scalar summaries; report rendering does not run optimizers."""

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def scalar_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    return dict(
        fit_count=len(records),
        status_counts=dict(Counter(r["status"] for r in records)),
        finite_velocity_error_count=sum(r["velocity_error_m_s"] is not None for r in records),
    )


def write_report(
    root: Path, spec: dict[str, Any], result: dict[str, Any], arrays: dict[str, Any]
) -> None:
    fits = result["fits"]
    fields = (
        "fit_index",
        "observation_index",
        "generator",
        "condition_index",
        "point_index",
        "pixel_count",
        "phase_fraction",
        "mode",
        "status",
        "parameters_SI",
        "velocity_error_m_s",
        "ilsf_error_nm",
        "chi_square",
        "basis_calls",
        "inter_start_log_support_separation",
        "local_rank",
        "normalized_singular_ratio",
    )
    tables = {
        "fit-summary.csv": [
            {k: json.dumps(r.get(k)) if k == "parameters_SI" else r.get(k) for k in fields}
            for r in fits
        ],
        "attempts.csv": [
            dict(fit_index=i, observation_index=r["observation_index"], mode=r["mode"], **a)
            for i, r in enumerate(fits)
            for a in r["attempts"]
        ],
        "line-radiances.csv": [
            dict(
                fit_index=i,
                observation_index=r["observation_index"],
                mode=r["mode"],
                line_index=k,
                integrated_radiance_W_m2_sr=value,
            )
            for i, r in enumerate(fits)
            for k, value in enumerate(r["line_radiances_W_m2_sr"] or [])
        ],
    }
    for name, rows in tables.items():
        columns = list(dict.fromkeys(k for row in rows for k in row)) or ["fit_index", "status"]
        with (root / name).open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerows(
                [
                    {k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in row.items()}
                    for row in rows
                ]
            )
    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "svg.fonttype": "none",
        }
    )
    modes = (("known_ilsf", "#136F93"), ("joint_widths", "#D18527"))
    generators = ("analytic_mean", "CPU_reference_mean")

    def save(fig: Any, name: str) -> None:
        fig.savefig(root / f"{name}.png", dpi=180, bbox_inches="tight")
        fig.savefig(root / f"{name}.svg", bbox_inches="tight")
        plt.close(fig)

    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    for column, generator in enumerate(generators):
        for mode, color in modes:
            selected = [
                r
                for r in fits
                if r["generator"] == generator
                and r["mode"] == mode
                and r["parameters_SI"] is not None
            ]
            if selected:
                x = [r["observation_index"] for r in selected]
                axes[0, column].scatter(
                    x, [r["parameters_SI"][0] for r in selected], color=color, s=28, label=mode
                )
                axes[1, column].scatter(
                    x,
                    [r["parameters_SI"][1] * 1e9 for r in selected],
                    facecolors="none" if mode == "known_ilsf" else color,
                    edgecolors=color,
                    s=30,
                    label=mode + (" (provided)" if mode == "known_ilsf" else ""),
                )
        axes[0, column].axhline(9000, color="#555555", ls=":", lw=1)
        axes[0, column].axhline(11500, color="#555555", ls=":", lw=1)
        axes[1, column].axhline(0.10, color="#555555", ls=":", lw=1)
        axes[0, column].set_title(generator)
        axes[0, column].set_ylabel("LOS velocity sigma (m/s)")
        axes[1, column].set_ylabel("Instrument Gaussian FWHM (nm)")
        for ax in axes[:, column]:
            ax.set_xlabel("Saved observation index")
            ax.grid(alpha=0.18)
            if ax.get_legend_handles_labels()[0]:
                ax.legend(fontsize=8)
    fig.suptitle("Saved noiseless line means: independent radiances profiled, not supplied")
    fig.tight_layout()
    save(fig, "recovered-widths")

    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    for column, generator in enumerate(generators):
        for mode, color in modes:
            selected = [
                r
                for r in fits
                if r["generator"] == generator
                and r["mode"] == mode
                and r["velocity_error_m_s"] is not None
            ]
            for ri, key in enumerate(("velocity_error_m_s", "ilsf_error_nm")):
                axes[ri, column].scatter(
                    [r["pixel_count"] for r in selected],
                    [abs(r[key]) for r in selected],
                    color=color,
                    s=28,
                    alpha=0.75,
                    label=mode + (" (provided ILSF)" if ri == 1 and mode == "known_ilsf" else ""),
                )
        axes[0, column].set_title(generator)
        axes[0, column].set_ylabel("Absolute velocity error (m/s)")
        axes[1, column].set_ylabel("Absolute ILSF FWHM error (nm)")
        for ax in axes[:, column]:
            ax.set_xlim(1800, 19000)
            ax.set_xscale("log", base=2)
            ax.set_xticks([2048, 4096, 8192, 16384], ["2048", "4096", "8192", "16384"])
            ax.set_xlabel("Native pixel count")
            ax.grid(alpha=0.18)
            if ax.get_legend_handles_labels()[0]:
                ax.legend(fontsize=8)
    fig.suptitle(
        "Synthetic reference errors, not measured precision; fixed source/response assumptions"
    )
    fig.tight_layout()
    save(fig, "width-errors-by-sampling")

    fig, axes = plt.subplots(2, 1, figsize=(12, 7))
    for generator, ax in zip(generators, axes, strict=True):
        candidates = [
            r for r in fits if r["generator"] == generator and r["chi_square"] is not None
        ]
        if candidates:
            worst = max(candidates, key=lambda r: r["chi_square"])
            oi = worst["observation_index"]
            for i, r in enumerate(fits):
                if r["observation_index"] != oi or r["parameters_SI"] is None:
                    continue
                color = dict(modes)[r["mode"]]
                ax.plot(
                    arrays[f"observation_{oi:03d}_pixel_centers_m"] * 1e9,
                    arrays[f"fit_{i:03d}_residual"],
                    color=color,
                    lw=1,
                    label=r["mode"],
                )
            ax.set_title(f"{generator}: post-selected largest objective, observation{oi}")
            ax.legend(fontsize=8)
        else:
            ax.text(
                0.5, 0.5, "No finite fit in this generator", transform=ax.transAxes, ha="center"
            )
        ax.set_xlabel("Native air wavelength (nm)")
        ax.set_ylabel("Weighted residual (counts / fixed sigma)")
        ax.grid(alpha=0.18)
    fig.suptitle("Post-selected residual displays only; not new independent propagation checks")
    fig.tight_layout()
    save(fig, "native-residuals")
    summary = scalar_summary(fits)
    for lang in ("zh", "en"):
        body = (
            "# 已知仪器宽度与双宽度联合恢复\n\n"
            "第148步，复用保存的无噪声谱，不生成新源、不抽噪、不重新数值卷积。"
            "解析期望谱用于匹配算子闭环；已有CPU期望谱用于数值生成误差对照，"
            "两类结果分开，不是实验验证。两臂使用相同原生像素和固定合成权重。\n\n"
            "仪器宽度已知臂只估计速度宽度；联合臂估计两种宽度。每条谱线的非负"
            "积分辐亮度在每次迭代独立求解，不把真实线强或真实速度交给求解器。"
            "响应倾斜、曝光、线心和纯高斯模型仍作为已知条件；不含连续背景。"
            "这不是完整温度/密度反演，也没有给出置信区间或全局唯一性证明。\n\n"
            "三起点、正值log边界、实际基底调用预算均保留。单线退化、触边、多起点"
            "不一致和不收敛状态不删除。已知臂的仪器宽度误差为零，是输入条件，"
            "不是估计精度。残差图按保存目标值事后选取最大者，仅用于显示。\n\n"
            if lang == "zh"
            else "# Known-ILSF versus joint-width recovery\n\n"
            "Step148 reuses saved noiseless spectra: no new source generation, noise or CPU "
            "convolution. Analytic means test matched-operator closure; saved CPU means test "
            "numerical-generation discrepancy. Results stay separate and are not experimental "
            "validation. Both arms use identical native pixels and fixed synthetic weights.\n\n"
            "Known-ILSF estimates velocity only; joint mode estimates both widths. Independent "
            "nonnegative integrated line radiances are profiled at every evaluation. Truth "
            "widths and strengths are not optimizer inputs. Response tilt, exposure, line centers "
            "and Gaussian form are known; no continuum. No full temperature/density inversion, "
            "confidence interval or global uniqueness proof.\n\n"
            "Three starts, positive log support and actual basis budgets retained. Degenerate, "
            "boundary, inconsistent-start and nonconverged states are not dropped. Zero ILSF "
            "error in the known arm is a provided input, not measured precision. Largest-objective "
            "residual displays are selected post hoc only for illustration.\n\n"
        )
        body += (
            f"Saved summary: `{summary}`.\n\n"
            f"Actual counters: `{result['counters']}`; {result['duration_s']:.3f} s.\n\n"
            "![Widths](recovered-widths.png)\n\n![Errors](width-errors-by-sampling.png)\n\n"
            "![Residuals](native-residuals.png)\n\n"
            "[Fits](fit-summary.csv) · [Every start](attempts.csv) · "
            "[Profiled radiances](line-radiances.csv)\n"
        )
        (root / f"results.{lang}.md").write_text(body, encoding="utf-8", newline="\n")
