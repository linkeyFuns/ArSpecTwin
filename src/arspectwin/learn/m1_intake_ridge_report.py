"""Saved incremental-learning results: fixed arm order and actual cohort labels."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.learn.m1_feature_comparison_report import COLORS, DISPLAY_SCALE, LABELS
from arspectwin.learn.m1_feature_inputs import INPUT_KINDS, FeatureInputs

SHORT = ("Common", "Local", "Combined")
TARGET_SHORT = ("T_exc", "Column", "Sigma", "Background", "Response tilt", "Bg slope")


def plot(root: Path, data: FeatureInputs, arrays: dict[str, Any], metrics: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    arms = arrays["arm_id"].tolist()
    names = [
        SHORT[INPUT_KINDS.index(a.split("__")[0])]
        + (" + meta" if a.endswith("instrument_aware") else "")
        for a in arms
    ]
    matrix = np.asarray(
        [
            metrics[a]["test"]["ridge"]["normalized_rmse"]
            if metrics[a]["test"]["ridge"]
            else [np.nan] * 6
            for a in arms
        ]
    )
    ng = data.payload["group_split_counts"]["test"]
    nr = data.payload["eligible_split_counts"]["test"]
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 9}):
        fig, ax = plt.subplots(figsize=(10.5, 5))
        vmax = max(1.0, float(np.nanmax(matrix))) if np.isfinite(matrix).any() else 1.0
        cm = plt.get_cmap("YlOrRd").copy()
        cm.set_bad("#dddddd")
        im = ax.imshow(matrix, aspect="auto", vmin=0, vmax=vmax, cmap=cm)
        for (i, j), value in np.ndenumerate(matrix):
            ax.text(
                j,
                i,
                f"{value:.3f}" if np.isfinite(value) else "failed",
                ha="center",
                va="center",
                color="white" if value > vmax * 0.6 else "#222222",
            )
        ax.set_xticks(range(6), TARGET_SHORT)
        ax.set_yticks(range(len(arms)), names)
        ax.set_title(
            f"Paired simulation development test: {ng} physical groups / {nr} observations"
        )
        fig.colorbar(im, ax=ax, label="Group RMSE / training-group SD; lower is better")
        fig.text(
            0.5,
            0.02,
            "All three instruments occur in training. No test-based retuning.",
            ha="center",
            fontsize=9,
        )
        fig.tight_layout(rect=(0, 0.06, 1, 1))
        fig.savefig(root / "target-errors.png", dpi=170)
        plt.close(fig)

        mask = data.arrays["eligible_for_model"] & (data.arrays["frozen_split"] == "test")
        truth = data.arrays["targets_SI"][mask] / DISPLAY_SCALE
        for mode in dict.fromkeys(a.split("__")[1] for a in arms):
            fig, axes = plt.subplots(2, 3, figsize=(12, 7))
            for t, ax in enumerate(axes.flat):
                limits = [truth[:, t]]
                for kind, color, short in zip(INPUT_KINDS, COLORS, SHORT, strict=True):
                    index = arms.index(kind + "__" + mode)
                    predicted = arrays["predictions_SI"][index, mask, t] / DISPLAY_SCALE[t]
                    finite = np.isfinite(predicted)
                    if finite.any():
                        ax.scatter(
                            truth[finite, t],
                            predicted[finite],
                            color=color,
                            label=short,
                            s=32,
                            alpha=0.75,
                            edgecolor="white",
                            linewidth=0.3,
                        )
                        limits.append(predicted[finite])
                values = np.concatenate(limits)
                low, high = float(values.min()), float(values.max())
                pad = max(0.06 * (high - low), 1e-8 * max(1.0, abs(low)))
                ax.plot([low - pad, high + pad], [low - pad, high + pad], ls="--", color="#555555")
                ax.set_xlim(low - pad, high + pad)
                ax.set_ylim(low - pad, high + pad)
                ax.set_title(LABELS[t])
                ax.set_xlabel("Simulated truth")
                ax.set_ylabel("Unclipped prediction")
                ax.grid(alpha=0.18)
            handles, labels = axes.flat[0].get_legend_handles_labels()
            fig.legend(handles, labels, loc="lower center", ncol=3)
            fig.suptitle(f"{mode}: {ng} saved development-test groups, not experimental accuracy")
            fig.tight_layout(rect=(0, 0.065, 1, 0.94))
            fig.savefig(root / f"parity.{mode}.png", dpi=170)
            plt.close(fig)


def markdown(p: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    text = [
        "# "
        + (
            "扩充模拟集：六基线实际训练与分组对照"
            if zh
            else "Expanded simulation cohort: six trained grouped baselines"
        ),
        "",
        f"Run: `{p['run_id']}`",
        "",
        (
            "使用第 106 步保存特征与原模拟标签。原生光谱、历史特征及物理反演不重算。"
            if zh
            else "Uses saved stage-106 observed features and source simulation labels. "
            "No spectrum generation, historical feature reprojection or physical inversion."
        ),
        "",
        f"Slots / eligible / physical groups: {p['cohort']['sample_count']} / "
        f"{p['cohort']['eligible_row_count']} / {p['cohort']['physical_group_count']}",
        "Eligible train / validation / test: "
        + " / ".join(
            str(p["cohort"]["eligible_split_counts"][s]) for s in ("train", "validation", "test")
        ),
        f"Fit attempts / failed candidates / nonphysical predictions: "
        f"{p['training_fit_attempt_count']} / {p['failed_candidate_count']} / "
        f"{p['nonphysical_prediction_count']}",
        "",
        (
            "训练组等权统计，验证组选 α，六模型保存冻结后才调用测试预测。"
            "不回并验证集训练，不裁剪非物理输出，所有排除槽和失败均保留。"
            if zh
            else "Equal physical-group training statistics; validation-only alpha selection. "
            "All six models saved before test prediction. No train+validation refit, "
            "no nonphysical-output clipping; excluded slots and failures retained."
        ),
        "",
        "| Input / mode | Alpha | Transformed features | Validation NRMSE mean | Test NRMSE mean |",
        "|---|---:|---:|---:|---:|",
    ]
    for arm in p["arm_ids"]:
        chosen = p["selected_models"][arm]
        val, test = (p["metrics"][arm][s]["ridge"] for s in ("validation", "test"))
        text.append(
            f"| {arm} | {chosen['alpha'] if chosen else 'failed'} | "
            f"{chosen['feature_count'] if chosen else '—'} | "
            f"{format(val['score'], '.6f') if val else 'failed'} | "
            f"{format(test['score'], '.6f') if test else 'failed'} |"
        )
    text += [
        "",
        (
            "逐目标测试 NRMSE = 分组 RMSE / 训练组标准差，越低越好，不是准确率百分比。"
            if zh
            else "Test target NRMSE = grouped RMSE / train-group SD; "
            "lower is better, not percent accuracy."
        ),
        "",
        "| Input / mode | " + " | ".join(TARGET_SHORT) + " |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    mean = p["metrics"][p["arm_ids"][0]]["test"]["train_mean"]
    text.append("| Train mean | " + " | ".join(f"{v:.6f}" for v in mean["normalized_rmse"]) + " |")
    for arm in p["arm_ids"]:
        result = p["metrics"][arm]["test"]["ridge"]
        text.append(
            f"| {arm} | "
            + (
                " | ".join(f"{v:.6f}" for v in result["normalized_rmse"])
                if result
                else "failed | — | — | — | — | —"
            )
            + " |"
        )
    text += [
        "",
        (
            "这是已有开发划分上的模拟对照，不是新盲测；三种仪器均见于训练。"
            "激发温度不是电子温度。局部特征是探测器对比与矩，不是纯谱线辐射。"
            "协方差完整保存但未用于 Ridge 似然加权或后验区间。"
            if zh
            else "Simulation comparison on existing development partitions, "
            "not a new blind test. All instruments occur in training. Excitation temperature "
            "is not electron temperature. Local features are detector contrasts/moments, "
            "not isolated line radiance. Covariance retained but not used for Ridge "
            "likelihood weighting or posterior intervals."
        ),
        "",
        "![Target errors](target-errors.png)",
        "",
        "![Without nominal metadata](parity.bands_only.png)",
        "",
        "![With nominal metadata](parity.instrument_aware.png)",
        "",
        "[All predictions](predictions.csv) / [Grouped target errors](group-target-errors.csv) / "
        "[Selection freeze](model-selection.manifest.json)",
        "",
        (
            "下一步：整理冻结学习预测与已有物理反演结果的联合诊断，明确可辨识参数与误差来源；"
            "不按本次测试结果改窗口、重划分或调 α。"
            if zh
            else "Next: joint diagnostic export of frozen learned predictions and "
            "existing physical-recovery results, separating identifiable targets and error "
            "sources; no test-based window, partition or alpha tuning."
        ),
        "",
    ]
    return "\n".join(text)
