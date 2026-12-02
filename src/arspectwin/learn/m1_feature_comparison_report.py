"""Figures and bilingual summaries from frozen six-model results only."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.learn.m1_feature_inputs import INPUT_KINDS, FeatureInputs

LABELS = (
    "Excitation temperature / K",
    "Effective column scale / 10¹⁰ m⁻²",
    "Intrinsic Gaussian sigma / pm",
    "Background / 10⁴ W m⁻² sr⁻¹ m⁻¹",
    "Response tilt / 1",
    "Background slope / 1",
)
DISPLAY_SCALE = np.asarray([1.0, 1e10, 1e-12, 1e4, 1.0, 1.0])
COLORS = ("#24558C", "#C46B29", "#238176")
SHORT = ("Common", "Local", "Combined")


def plot_comparison(
    root: Path, data: FeatureInputs, arrays: dict[str, Any], metrics: dict[str, Any]
) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    with plt.rc_context(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    ):
        fig, axes = plt.subplots(2, 3, figsize=(12, 7))
        arms = arrays["arm_id"].tolist()
        for t, ax in enumerate(axes.flat):
            for j, arm in enumerate(arms):
                result = metrics[arm]["test"]["ridge"]
                if result is None:
                    ax.text(j, 0, "failed", rotation=90, va="bottom", fontsize=7)
                else:
                    ax.bar(
                        j,
                        result["normalized_rmse"][t],
                        width=0.72,
                        color=COLORS[INPUT_KINDS.index(arm.split("__")[0])],
                        hatch="//" if arm.endswith("instrument_aware") else None,
                    )
            baseline = metrics[arms[0]]["test"]["train_mean"]["normalized_rmse"][t]
            ax.axhline(baseline, color="#555555", ls="--", lw=1)
            ax.set_xticks(
                range(len(arms)),
                [
                    SHORT[INPUT_KINDS.index(a.split("__")[0])]
                    + (" + meta" if a.endswith("instrument_aware") else "")
                    for a in arms
                ],
                rotation=32,
                ha="right",
            )
            ax.set_xlim(-0.65, len(arms) - 0.35)
            ax.set_ylim(bottom=0)
            ax.set_title(LABELS[t])
            ax.set_ylabel("RMSE / train group SD")
            ax.grid(axis="y", alpha=0.18)
            ax.set_axisbelow(True)
        fig.legend(
            handles=[Patch(facecolor=c, label=s) for c, s in zip(COLORS, SHORT, strict=True)]
            + [
                Patch(
                    facecolor="white",
                    edgecolor="#555555",
                    hatch="//",
                    label="Nominal metadata interactions",
                )
            ],
            loc="lower center",
            ncol=4,
        )
        fig.suptitle("Paired development test: three physical groups; dashed = train mean")
        fig.tight_layout(rect=(0, 0.065, 1, 0.94))
        fig.savefig(root / "target-errors.png", dpi=170)
        plt.close(fig)
        selected = data.arrays["eligible_for_model"] & (data.arrays["frozen_split"] == "test")
        truth = data.arrays["targets_SI"][selected] / DISPLAY_SCALE
        modes = list(dict.fromkeys(a.split("__")[1] for a in arms))
        for mode in modes:
            fig, axes = plt.subplots(2, 3, figsize=(12, 7))
            for t, ax in enumerate(axes.flat):
                limits = [truth[:, t]]
                for k, color, short in zip(INPUT_KINDS, COLORS, SHORT, strict=True):
                    i = arms.index(k + "__" + mode)
                    predicted = arrays["predictions_SI"][i, selected, t] / DISPLAY_SCALE[t]
                    usable = np.isfinite(predicted)
                    if usable.any():
                        ax.scatter(
                            truth[usable, t],
                            predicted[usable],
                            s=30,
                            color=color,
                            label=short,
                            alpha=0.72,
                            edgecolor="white",
                            linewidth=0.3,
                        )
                        limits.append(predicted[usable])
                values = np.concatenate(limits)
                low, high = float(values.min()), float(values.max())
                pad = max(0.06 * (high - low), 1e-8 * max(1.0, abs(low)))
                ax.plot([low - pad, high + pad], [low - pad, high + pad], color="#555555", ls="--")
                ax.set_xlim(low - pad, high + pad)
                ax.set_ylim(low - pad, high + pad)
                ax.set_xlabel("Simulated truth")
                ax.set_ylabel("Unclipped prediction")
                ax.set_title(LABELS[t])
                ax.grid(alpha=0.18)
            handles, labels = axes.flat[0].get_legend_handles_labels()
            fig.legend(handles, labels, loc="lower center", ncol=3)
            title = (
                "No nominal metadata" if mode == "bands_only" else "Nominal metadata interactions"
            )
            fig.suptitle(title + ": saved development-test predictions, not experimental accuracy")
            fig.tight_layout(rect=(0, 0.065, 1, 0.94))
            fig.savefig(root / f"parity.{mode}.png", dpi=170)
            plt.close(fig)


def comparison_markdown(p: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    title = "三种输入分组预测对照" if zh else "Grouped three-input prediction comparison"
    text = [
        f"# {title}\n",
        f"Run: `{p['run_id']}`\n",
        (
            "这是模拟开发集上的输入消融，不是实验精度或独立最终盲测。"
            if zh
            else "Input ablation on simulation development data, "
            "not experimental accuracy or a final blind test."
        )
        + "\n",
        (
            "全部槽位保留，三支使用同一资格、物理分组与冻结划分。训练组等权统计；验证组选 α；"
            "模型先保存冻结，再按各划分独立预测测试，不回并训练，不裁剪输出。"
            if zh
            else "All slots retained; all arms share eligibility, physical groups "
            "and frozen partitions. Equal-group train statistics, validation-only alpha selection, "
            "saved models before test, "
            "separate split prediction batches, no train+validation refit or output clipping."
        )
        + "\n",
        f"Slots / eligible / physical groups: {p['cohort']['sample_count']} / "
        f"{p['cohort']['eligible_row_count']} / {p['cohort']['physical_group_count']}\n",
        "Eligible train / validation / test: "
        + " / ".join(
            str(p["cohort"]["eligible_split_counts"][s]) for s in ("train", "validation", "test")
        )
        + "\n",
        f"Fit attempts / failed candidates / nonphysical predictions: "
        f"{p['training_fit_attempt_count']} / {p['failed_candidate_count']} / "
        f"{p['nonphysical_prediction_count']}\n",
        "| Input / mode | α | Transformed features | Validation score | Test score |\n"
        "|---|---:|---:|---:|---:|\n",
    ]
    for arm in p["arm_ids"]:
        chosen = p["selected_models"][arm]
        val, test = (p["metrics"][arm][s]["ridge"] for s in ("validation", "test"))
        text.append(
            f"| {arm} | {chosen['alpha'] if chosen else 'failed'} | "
            f"{chosen['feature_count'] if chosen else '—'} | "
            f"{format(val['score'], '.6f') if val else 'failed'} | "
            f"{format(test['score'], '.6f') if test else 'failed'} |\n"
        )
    text += [
        "\n"
        + (
            "逐目标测试 NRMSE（RMSE / 训练组标准差，越低越好，不是准确率百分比）："
            if zh
            else "Target test NRMSE (RMSE / train group SD, lower is better; not percent accuracy):"
        )
        + "\n",
        "| Input / mode | T_exc | Column | Sigma | Background | Response tilt | Bg slope |\n"
        "|---|---:|---:|---:|---:|---:|---:|\n",
    ]
    mean = p["metrics"][p["arm_ids"][0]]["test"]["train_mean"]
    text.append(
        "| Train mean | " + " | ".join(f"{v:.6f}" for v in mean["normalized_rmse"]) + " |\n"
    )
    for arm in p["arm_ids"]:
        r = p["metrics"][arm]["test"]["ridge"]
        text.append(
            f"| {arm} | " + " | ".join(f"{v:.6f}" for v in r["normalized_rmse"]) + " |\n"
            if r
            else f"| {arm} | failed | — | — | — | — | — |\n"
        )
    text += [
        "\n"
        + (
            "局部特征为有符号探测器线性量，不是纯净谱线辐射或本征线宽；激发温度不是电子温度。"
            "协方差与交叉块保留，但 Ridge 不逆协方差加权，不给参数后验区间。"
            "三种仪器均已进入训练，不能宣称未见仪器泛化。失败候选与预测记录不删除。"
            if zh
            else "Local features are signed detector linear quantities, "
            "not pure-line radiance or intrinsic width. Excitation temperature is not electron "
            "temperature. Full covariance and cross blocks retained; Ridge does not "
            "inverse-covariance weight or supply posterior intervals. All instruments occur "
            "in training; no unseen-instrument generalization claim. "
            "Failed trials/predictions retained."
        )
        + "\n",
        "\n![Target errors](target-errors.png)\n",
    ]
    for mode in p["config"]["instrument_modes"]:
        text.append(f"\n![Parity {mode}](parity.{mode}.png)\n")
    text.append(
        "\n"
        + (
            "下一步：采用预固定参数边界的观测空间物理反演，复用原生 CPU 正演接口，"
            "与本次冻结预测对照逐目标比较；不据当前测试调整窗口或 α。"
            if zh
            else "Next: bounded observation-space physical recovery "
            "with predeclared parameter bounds, reusing native CPU forward APIs "
            "and these frozen target comparisons; do not tune windows "
            "or alpha using current test results."
        )
        + "\n"
    )
    return "".join(text)
