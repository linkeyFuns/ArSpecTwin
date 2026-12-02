"""Fixed-order saved-learning/physics figures and bilingual diagnostic summaries."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

TARGETS = ("T_exc", "Column", "Sigma", "Background", "Response tilt", "Bg slope")


def plot(root: Path, result: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    methods = list(result["metrics"])
    values = np.asarray(
        [
            result["metrics"][m]["metrics"]["normalized_rmse"]
            if result["metrics"][m]["metrics"]
            else [np.nan] * 6
            for m in methods
        ]
    )
    fixed = methods.index("physics__fixed_shapes")
    values[fixed, 4:] = np.nan
    labels = [
        m.replace("learning__", "ML: ")
        .replace("physics__", "Physics: ")
        .replace("common_plus_local", "Combined")
        .replace("common_only", "Common")
        .replace("local_only", "Local")
        .replace("__instrument_aware", " + meta")
        .replace("__bands_only", "")
        .replace("training_mean", "Train mean")
        for m in methods
    ]
    vmax = max(1.0, float(np.nanmax(values))) if np.isfinite(values).any() else 1.0
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 9}):
        fig, ax = plt.subplots(figsize=(11, 6.5), layout="constrained")
        cmap = plt.get_cmap("YlOrRd").with_extremes(bad="#dddddd")
        im = ax.imshow(values, aspect="auto", vmin=0, vmax=vmax, cmap=cmap)
        for (i, j), value in np.ndenumerate(values):
            text = (
                "fixed"
                if i == fixed and j >= 4
                else f"{value:.3f}"
                if np.isfinite(value)
                else "unavailable"
            )
            ax.text(
                j,
                i,
                text,
                ha="center",
                va="center",
                fontsize=8,
                color="white" if value > 0.6 * vmax else "#222222",
            )
        ax.set_yticks(range(len(methods)), labels)
        ax.set_xticks(range(6), TARGETS)
        s = result["summary"]
        ax.set_title(
            f"Exact matched validation diagnostics: {s['complete_common_group_count']} groups / "
            f"{s['complete_common_observation_count']} observations\n"
            "Same saved observations; different representations and priors, not a blind ranking"
        )
        fig.colorbar(im, ax=ax, label="Group RMSE / frozen training-group SD; lower is better")
        fig.savefig(root / "matched-target-errors.png", dpi=170)
        plt.close(fig)


def markdown(p: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    lines = [
        "# "
        + (
            "冻结学习与物理反演的同观测诊断"
            if zh
            else "Same-observation frozen learning/physics diagnostics"
        ),
        "",
        (
            "只读保存结果与误差算术，不训练、不反演、不预测、不提特征。"
            if zh
            else "Saved values and error arithmetic only: "
            "no training, inversion, prediction or feature extraction."
        ),
        "",
        "```json",
        json.dumps(p["summary"], ensure_ascii=False, indent=2),
        "```",
        "",
        (
            "以下都来自相同完整配对子集。主对照平均只含两物理臂均自由的前四个参数；"
            "固定形状后两参是预设假设，不计入六自由参数恢复。触边拟合仍保留。"
            if zh
            else "All metrics use one complete matched subset. Headline mean uses the first four "
            "targets free in both physical arms. "
            "Fixed shape targets are assumptions, not six-free-target "
            "recovery. Boundary-limited fits remain."
        ),
        "",
        "| Method | Common four-target NRMSE mean | Six-target NRMSE mean |",
        "|---|---:|---:|",
    ]
    for name, row in p["metrics"].items():
        four, six = row["headline_four_target_score"], row["six_target_score"]
        lines.append(
            f"| {name} | {format(four, '.6f') if four is not None else 'unavailable'} | "
            f"{format(six, '.6f') if six is not None else 'not scored'} |"
        )
    lines += [
        "",
        "![Matched target errors](matched-target-errors.png)",
        "",
        (
            "误差统一除以冻结训练组标准差，真实 SI 值保存在配对表。"
            "学习误差减物理误差差值为正时，学习绝对误差较大。固定参数误差只作假设诊断。"
            "验证组已用于学习选 α，且物理臂使用参数边界、固定形状和原生像素；"
            "同一观测配对不等于同等先验或新盲测。残差 RMS 近 1 不证明参数恢复准确。"
            "激发温度不是电子温度。所有未匹配、排除、歧义和失败槽保留。"
            if zh
            else "Errors use frozen train-group SD; SI values remain in paired tables. "
            "A positive learning-minus-physical absolute-error difference "
            "means larger learned error. Fixed-target errors diagnose assumptions only. "
            "Validation groups selected learning alpha; physics uses parameter bounds, "
            "fixed shapes and native pixels. Same observations do not mean equal priors "
            "or a new blind test. Residual RMS near one does not prove parameter accuracy. "
            "Excitation temperature is not electron temperature. "
            "Unmatched, excluded, ambiguous and failed slots remain."
        ),
        "",
        "[Observation matches](observation-matches.csv) / "
        "[Learning coverage](learning-coverage.csv) / "
        "[Paired SI parameters](paired-parameters.csv) / [Arrays](paired-errors-SI.npz)",
        "",
        (
            "下一步：把冻结模型与结果加载接口接入现有分析工作台，提供模型选择、单观测参数预测显示"
            "与明确的资格／适用范围提示；不按本次验证误差修改 α、边界或特征。"
            if zh
            else "Next: expose frozen models and saved-result loading in the analysis workbench, "
            "with model selection, single-observation parameter displays "
            "and explicit eligibility/scope messages; "
            "do not retune alpha, bounds or features on these validation errors."
        ),
        "",
    ]
    return "\n".join(lines)
