"""Six-case saved-scalar precision ablation; no fitting or array decoding."""

# ruff: noqa: E501 -- Bilingual report sentences remain readable.

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from arspectwin.infer import m1_response_center_report as saved_support
from arspectwin.infer import m1_response_constraint_report as parameter_support
from arspectwin.infer import m1_response_precision_sweep as study
from arspectwin.infer import m1_saved_mean_robustness as parent
from arspectwin.infer import m1_saved_mean_robustness_report as csv_support
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output

MANIFEST = "precision-report.manifest.json"
FIGURES = (
    "precision-temperature-shifts",
    "six-case-temperature-statistics",
    "weak-minus-strong-parameters",
)
COLORS = ("#7c858d", "#244f83", "#cf6b2e", "#e5a576", "#477a67", "#8eb7a4")


def summarize_saved(spec: dict[str, Any], saved: dict[str, Any]) -> dict[str, Any]:
    strong_saved = spec["strong_saved"]
    if saved["reference_saved"] != strong_saved["reference_saved"]:
        raise ValueError("saved aligned/unconstrained references changed")
    strong = saved_support.summarize_saved(strong_saved)
    weak = saved_support.summarize_saved(saved)
    if len(spec["arms"]) != 2 or len(saved["cases"]) != 2:
        raise ValueError("two declared weak arms required")
    new_names = []
    for plan, case in zip(spec["arms"], saved["cases"], strict=True):
        if case["arm_id"] != plan["arm_id"] or case["saved"]["constraint"] != plan["constraint"]:
            raise ValueError("weak case differs from sealed declaration")
        new_names.append(plan["arm_id"])
    descriptors = [strong["scenarios"][0], strong["scenarios"][2]]
    for i in range(2):
        descriptors.extend((strong["scenarios"][1 + i * 2], weak["scenarios"][1 + i * 2]))
    scenarios = []
    for d in descriptors:
        is_new = d["scenario"] in new_names
        sigma = (
            None
            if d["center"] is None
            else (
                next(
                    a["constraint"]["standard_deviation"]
                    for a in spec["arms"]
                    if a["arm_id"] == d["scenario"]
                )
                if is_new
                else strong["standard_deviation"]
            )
        )
        scenarios.append(
            d
            | dict(
                standard_deviation=sigma,
                reused=not is_new,
                label="Saved unconstrained"
                if sigma is None
                else f"Center {d['center']:.2f}, sigma {sigma:.2f}"
                + (" (saved)" if not is_new else " (new)"),
            )
        )
    if len({d["scenario"] for d in scenarios}) != 6:
        raise ValueError("six distinct comparison identities required")
    fits: list[dict[str, Any]] = []
    costs: list[dict[str, Any]] = []
    groups: list[dict[str, Any]] = []
    for d in scenarios:
        source = weak if not d["reused"] else strong
        meta = {k: d[k] for k in ("standard_deviation", "reused")}
        for r in source["fits"]:
            if r["scenario"] == d["scenario"]:
                pull = (
                    (r["response_tilt"] - d["center"]) / d["standard_deviation"]
                    if r["finite"] and d["center"] is not None
                    else None
                )
                fits.append(r | meta | dict(constraint_pull=pull))
        costs.extend(r | meta for r in source["costs"] if r["scenario"] == d["scenario"])
        groups.extend(r | meta for r in source["groups"] if r["scenario"] == d["scenario"])
    rows = {(r["scenario"], r["observation_index"]): r for r in fits}
    objective = {(r["scenario"], r["observation_index"]): r for r in costs}
    pairs, comparisons, point_changes = [], [], []
    for plan in spec["arms"]:
        for ref in (plan["strong_arm_id"], "aligned-reference"):
            selected = [r for r in fits if r["scenario"] == plan["arm_id"]]
            current_pairs = []
            for r in selected:
                a = rows[(ref, r["observation_index"])]
                finite = r["finite"] and a["finite"]
                nr, ar = (
                    objective[(r["scenario"], r["observation_index"])],
                    objective[(ref, r["observation_index"])],
                )
                p = dict(
                    scenario=r["scenario"],
                    comparison_reference=ref,
                    center=r["center"],
                    standard_deviation=r["standard_deviation"],
                    reference_standard_deviation=a["standard_deviation"],
                    point_index=r["point_index"],
                    draw_index=r["draw_index"],
                    observation_index=r["observation_index"],
                    weak_status=r["status"],
                    reference_status=a["status"],
                    finite_pair=finite,
                    absolute_temperature_error_change_K=abs(r["temperature_error_K"])
                    - abs(a["temperature_error_K"])
                    if finite
                    else None,
                    **{
                        "shift_" + k: r[k] - a[k] if finite else None
                        for k in saved_support.PARAMETERS
                    },
                    spectrum_chi_square_change=nr["spectrum_chi_square"] - ar["spectrum_chi_square"]
                    if finite
                    else None,
                )
                pairs.append(p)
                current_pairs.append(p)
            finite_pairs = [p for p in current_pairs if p["finite_pair"]]
            changes = [p["absolute_temperature_error_change_K"] for p in finite_pairs]
            comparisons.append(
                dict(
                    scenario=plan["arm_id"],
                    comparison_reference=ref,
                    declared_pairs=len(selected),
                    finite_pairs=len(finite_pairs),
                    mean_T_shift_K=float(np.mean([p["shift_temperature_K"] for p in finite_pairs]))
                    if finite_pairs
                    else None,
                    mean_absolute_T_error_change_K=float(np.mean(changes)) if changes else None,
                    lower_absolute_T_error=sum(v < -saved_support.TIE_K for v in changes),
                    higher_absolute_T_error=sum(v > saved_support.TIE_K for v in changes),
                    tied_absolute_T_error=sum(abs(v) <= saved_support.TIE_K for v in changes),
                )
            )
        for point in strong["points"]:
            matched = [g for g in groups if g["point_index"] == point["point_index"]]
            new = next(g for g in matched if g["scenario"] == plan["arm_id"])
            old = next(g for g in matched if g["scenario"] == plan["strong_arm_id"])
            point_changes.append(
                dict(
                    scenario=plan["arm_id"],
                    strong_reference=plan["strong_arm_id"],
                    point_index=point["point_index"],
                    **{
                        f"{metric}_change_K": new["temperature_error_K"][metric]
                        - old["temperature_error_K"][metric]
                        if new["temperature_error_K"][metric] is not None
                        and old["temperature_error_K"][metric] is not None
                        else None
                        for metric in ("bias", "sample_sd", "rmse")
                    },
                )
            )
    summaries = []
    for d in scenarios:
        case_rows = [r for r in fits if r["scenario"] == d["scenario"]]
        finite_rows = [r for r in case_rows if r["finite"]]
        summaries.append(
            dict(
                scenario=d["scenario"],
                center=d["center"],
                standard_deviation=d["standard_deviation"],
                reused=d["reused"],
                declared_fits=len(case_rows),
                finite_fits=len(finite_rows),
                mean_absolute_T_error_K=float(
                    np.mean([abs(r["temperature_error_K"]) for r in finite_rows])
                )
                if finite_rows
                else None,
                mean_signed_T_error_K=float(
                    np.mean([r["temperature_error_K"] for r in finite_rows])
                )
                if finite_rows
                else None,
                status_counts={
                    s: sum(r["status"] == s for r in case_rows)
                    for s in sorted({r["status"] for r in case_rows})
                },
            )
        )
    center_contrasts: list[dict[str, Any]] = []
    for low in [r for r in fits if r["scenario"] == scenarios[2]["scenario"]]:
        index = low["observation_index"]
        strong_high = rows[(scenarios[4]["scenario"], index)]
        weak_low = rows[(scenarios[3]["scenario"], index)]
        weak_high = rows[(scenarios[5]["scenario"], index)]
        finite = all(r["finite"] for r in (low, strong_high, weak_low, weak_high))
        strong_delta = strong_high["temperature_K"] - low["temperature_K"] if finite else None
        weak_delta = weak_high["temperature_K"] - weak_low["temperature_K"] if finite else None
        center_contrasts.append(
            dict(
                point_index=low["point_index"],
                draw_index=low["draw_index"],
                observation_index=index,
                finite_four_case_pair=finite,
                strong_low_status=low["status"],
                strong_high_status=strong_high["status"],
                weak_low_status=weak_low["status"],
                weak_high_status=weak_high["status"],
                strong_standard_deviation=scenarios[2]["standard_deviation"],
                weak_standard_deviation=scenarios[3]["standard_deviation"],
                low_center=scenarios[2]["center"],
                high_center=scenarios[4]["center"],
                strong_T_center_contrast_K=strong_delta,
                weak_T_center_contrast_K=weak_delta,
                contrast_change_K=weak_delta - strong_delta
                if weak_delta is not None and strong_delta is not None
                else None,
            )
        )
    finite_contrasts = [r for r in center_contrasts if r["finite_four_case_pair"]]
    mean_strong = (
        float(np.mean([r["strong_T_center_contrast_K"] for r in finite_contrasts]))
        if finite_contrasts
        else None
    )
    mean_weak = (
        float(np.mean([r["weak_T_center_contrast_K"] for r in finite_contrasts]))
        if finite_contrasts
        else None
    )
    contrast_summary = dict(
        declared_pairs=len(center_contrasts),
        finite_pairs=len(finite_contrasts),
        mean_strong_T_center_contrast_K=mean_strong,
        mean_weak_T_center_contrast_K=mean_weak,
        absolute_mean_contrast_reduction_percent=100 * (1 - abs(mean_weak) / abs(mean_strong))
        if mean_strong is not None
        and mean_weak is not None
        and abs(mean_strong) > saved_support.TIE_K
        else None,
        interpretation="paired high-minus-low center contrasts within each precision; nonlinear finite differences, not derivatives or accuracy scores",
    )
    return dict(
        sweep_id=saved["sweep_id"],
        status=saved["status"],
        scenarios=scenarios,
        points=strong["points"],
        fits=fits,
        costs=costs,
        groups=groups,
        pairs=pairs,
        comparisons=comparisons,
        point_changes=point_changes,
        case_summaries=summaries,
        center_contrasts=center_contrasts,
        center_contrast_summary=contrast_summary,
        new_counters=saved["counters"],
        new_budget=saved["budget"],
        absolute_error_tie_tolerance_K=saved_support.TIE_K,
        confidence_interval_computed=False,
        model_probability_computed=False,
        control_information_kind="deliberately_biased_synthetic_centers_with_declared_precision_relaxation",
    )


def figures(root: Path, data: dict[str, Any]) -> None:
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    scenarios, points = data["scenarios"], data["points"]
    groups = {(g["scenario"], g["point_index"]): g["temperature_error_K"] for g in data["groups"]}

    def finish(fig: Any, name: str) -> None:
        fig.savefig(root / (name + ".png"), dpi=160)
        fig.savefig(root / (name + ".svg"))
        plt.close(fig)

    def header(fig: Any, grid: Any, title: str, handles: list[Any], columns: int) -> None:
        ax = fig.add_subplot(grid[0, :])
        ax.axis("off")
        ax.text(0.5, 0.5, title, ha="center", va="center", fontsize=12)
        ax = fig.add_subplot(grid[1, :])
        ax.axis("off")
        ax.legend(handles=handles, loc="center", ncol=columns, fontsize=8)

    count_cols = min(3, len(points))
    count_rows = (len(points) + count_cols - 1) // count_cols
    fig = plt.figure(figsize=(12, count_rows * 3.1 + 1.2), constrained_layout=True)
    grid = fig.add_gridspec(count_rows + 2, count_cols, height_ratios=[0.3, 0.5] + [3] * count_rows)
    header(
        fig,
        grid,
        "Same-precision center contrast: high minus low temperature (not CI or derivative)",
        [
            Line2D(
                [],
                [],
                color=COLORS[1],
                marker="o",
                linestyle="none",
                label=f"Saved sigma {scenarios[2]['standard_deviation']:.2f}",
            ),
            Line2D(
                [],
                [],
                color="#7299bf",
                marker="o",
                linestyle="none",
                label=f"New sigma {scenarios[3]['standard_deviation']:.2f}",
            ),
        ],
        2,
    )
    for i, point in enumerate(points):
        ax = fig.add_subplot(grid[2 + i // count_cols, i % count_cols])
        index = point["point_index"]
        selected = [
            r
            for r in data["center_contrasts"]
            if r["point_index"] == index and r["finite_four_case_pair"]
        ]
        values = [
            float(np.mean([r[k] for r in selected])) if selected else np.nan
            for k in ("strong_T_center_contrast_K", "weak_T_center_contrast_K")
        ]
        positions = [scenarios[j]["standard_deviation"] for j in (2, 3)]
        ax.plot(positions, values, color="#aab8c7", linewidth=1)
        for x, y, color in zip(positions, values, (COLORS[1], "#7299bf"), strict=True):
            ax.scatter(x, y, color=color, s=45)
        ax.axhline(0, color="#d6e0e9", linewidth=0.8)
        ax.set_xticks([s["standard_deviation"] for s in scenarios[2:4]])
        ax.set_xlabel("Declared response sigma / 1")
        ax.set_ylabel("Mean high-minus-low T / K")
        ax.set_title(
            f"{point['parameters_velocity_SI'][0]:.0f} K / {point['parameters_velocity_SI'][2]:.0f} m/s",
            fontsize=10,
        )
    finish(fig, FIGURES[0])
    fig = plt.figure(figsize=(12, 8.5), constrained_layout=True)
    grid = fig.add_gridspec(4, 1, height_ratios=(0.3, 0.8, 3.2, 3.2))
    header(
        fig,
        grid,
        "Same saved draws: six-case temperature dispersion and RMSE; finite limits retained",
        [
            Patch(facecolor=color, hatch="//" if not s["reused"] else None, label=s["label"])
            for s, color in zip(scenarios, COLORS, strict=True)
        ],
        3,
    )
    labels = [
        f"{p['parameters_velocity_SI'][0]:.0f} K\n{p['parameters_velocity_SI'][2]:.0f} m/s"
        for p in points
    ]
    for i, (metric, label) in enumerate(
        (("sample_sd", "Sample SD (ddof=1) / K"), ("rmse", "Temperature RMSE / K"))
    ):
        ax = fig.add_subplot(grid[i + 2, 0])
        for j, (s, color) in enumerate(zip(scenarios, COLORS, strict=True)):
            values = [groups[(s["scenario"], p["point_index"])][metric] for p in points]
            ax.bar(
                np.arange(len(points)) + (j - 2.5) * 0.14,
                [v if v is not None else np.nan for v in values],
                width=0.135,
                color=color,
                hatch="//" if not s["reused"] else None,
            )
        ax.set_xticks(range(len(points)), labels, fontsize=9)
        ax.set_ylabel(label)
        ax.grid(axis="y", color="#d6e0e9")
        ax.set_axisbelow(True)
    finish(fig, FIGURES[1])
    fig = plt.figure(figsize=(12, 9), constrained_layout=True)
    grid = fig.add_gridspec(5, 1, height_ratios=(0.3, 0.5, 2.5, 2.5, 2.5))
    header(
        fig,
        grid,
        "Weak minus saved strong fits: same biased center, same observation",
        [
            Line2D(
                [],
                [],
                color=COLORS[2],
                marker="o",
                linestyle="none",
                label=f"Center {scenarios[2]['center']:.2f}",
            ),
            Line2D(
                [],
                [],
                color=COLORS[4],
                marker="o",
                linestyle="none",
                label=f"Center {scenarios[4]['center']:.2f}",
            ),
            Line2D(
                [],
                [],
                marker="o",
                linestyle="none",
                markerfacecolor="none",
                markeredgecolor="#b43636",
                label="Weak-branch boundary",
            ),
        ],
        3,
    )
    for i, (key, label) in enumerate(
        (
            ("shift_temperature_K", "Temperature shift / K"),
            ("shift_response_tilt", "Response tilt shift / 1"),
            ("shift_continuum_slope", "Continuum slope shift / 1"),
        )
    ):
        ax = fig.add_subplot(grid[i + 2, 0])
        for j in (2, 4):
            selected = [
                p
                for p in data["pairs"]
                if p["scenario"] == scenarios[j + 1]["scenario"]
                and p["comparison_reference"] == scenarios[j]["scenario"]
            ]
            ax.scatter(
                [p["observation_index"] for p in selected],
                [p[key] if p[key] is not None else np.nan for p in selected],
                color=COLORS[j],
                s=18,
            )
            limited = [
                p for p in selected if p["weak_status"] == "boundary_limited" and p[key] is not None
            ]
            if limited:
                ax.scatter(
                    [p["observation_index"] for p in limited],
                    [p[key] for p in limited],
                    facecolors="none",
                    edgecolors="#b43636",
                    s=60,
                )
        ax.axhline(0, color="#aab8c7", linewidth=0.8)
        ax.set_ylabel(label)
        ax.grid(axis="y", color="#e1e8ee")
        ax.set_axisbelow(True)
    ax.set_xlabel("Saved observation index")
    finish(fig, FIGURES[2])


def markdown(root: Path, data: dict[str, Any], lang: str) -> None:
    zh = lang == "zh"

    def fmt(v: Any) -> str:
        return "—" if v is None else f"{v:.2f}"

    def label(s: dict[str, Any]) -> str:
        return (
            (
                "无约束（保存）"
                if s["center"] is None
                else f"中心{s['center']:.2f}，σ={s['standard_deviation']:.2f}"
                + ("（保存）" if s["reused"] else "（新增）")
            )
            if zh
            else s["label"]
        )

    text = (
        "# 偏错响应约束的精度消融\n\n同一保存观测新增中心0.02/0.06、标准差0.03两组，复用无约束、源值一致0.04及两个标准差0.01偏移组。只改变偏移组的声明精度；不新增噪声、源谱或旧组重拟合。偏移中心是故意偏错的合成控制，非实测校准或准确oracle；冻结synthetic_oracle标签仅表示设计来源。\n\n"
        if zh
        else "# Precision ablation of biased response constraints\n\nNew centers0.02/0.06 with sigma_r=0.03 on the same saved observations; reuse unconstrained, aligned0.04 and both sigma0.01 offset cases. Only declared precision changes for the offset arms. No new noise, source spectra or saved-case refits. Offset centers are deliberately biased synthetic controls, not measured calibration or exact oracle centers; the frozen synthetic_oracle tag denotes design lineage only.\n\n"
    )
    text += f"Status: `{data['status']}`; new forwards {data['new_counters']['optimization_forward_calls']}/{data['new_budget']['optimization_forward_calls_upper_bound']}.\n\n"
    headings = (
        ["组别", "有限/声明", "平均绝对T误差 / K", "平均有符号误差 / K", "边界数"]
        if zh
        else [
            "Case",
            "Finite/declared",
            "Mean absolute T error / K",
            "Mean signed error / K",
            "Boundaries",
        ]
    )
    lines = ["| " + " | ".join(headings) + " |", "|" + "|".join("---" for _ in headings) + "|"]
    for s, summary in zip(data["scenarios"], data["case_summaries"], strict=True):
        lines.append(
            "| "
            + " | ".join(
                [
                    label(s),
                    f"{summary['finite_fits']}/{summary['declared_fits']}",
                    fmt(summary["mean_absolute_T_error_K"]),
                    fmt(summary["mean_signed_T_error_K"]),
                    str(summary["status_counts"].get("boundary_limited", 0)),
                ]
            )
            + " |"
        )
    text += "\n".join(lines) + "\n\n"
    names = {s["scenario"]: label(s) for s in data["scenarios"]}
    contrast = data["center_contrast_summary"]
    text += (
        f"同一精度下的高中心减低中心温度差：有限四组配对{contrast['finite_pairs']}/{contrast['declared_pairs']}，强约束平均差{fmt(contrast['mean_strong_T_center_contrast_K'])} K，弱约束平均差{fmt(contrast['mean_weak_T_center_contrast_K'])} K，平均差绝对值缩小{fmt(contrast['absolute_mean_contrast_reduction_percent'])}%。这是同精度有限中心差，不是导数、总体概率或准确性分数。弱组相对保存0.04的比较同时改变中心和精度，不能单独解释为净中心效应；本步未新增0.04/0.03组。\n\n"
        if zh
        else f"Within-precision high-minus-low T contrasts: {contrast['finite_pairs']}/{contrast['declared_pairs']} finite four-case pairs, mean strong contrast {fmt(contrast['mean_strong_T_center_contrast_K'])} K, weak {fmt(contrast['mean_weak_T_center_contrast_K'])} K, absolute mean contrast reduction {fmt(contrast['absolute_mean_contrast_reduction_percent'])}%. These are same-precision finite center contrasts, not derivatives, population probabilities or accuracy scores. Weak-versus-saved-aligned comparisons change both center and precision and cannot isolate net center effects; no aligned0.04/sigma0.03 case was added.\n\n"
    )
    for c in data["comparisons"]:
        text += (
            f"{names[c['scenario']]}相对{names[c['comparison_reference']]}：有限配对{c['finite_pairs']}/{c['declared_pairs']}，平均温度位移{fmt(c['mean_T_shift_K'])} K，平均绝对误差变化{fmt(c['mean_absolute_T_error_change_K'])} K；绝对误差降低/增加/持平为{c['lower_absolute_T_error']}/{c['higher_absolute_T_error']}/{c['tied_absolute_T_error']}。\n\n"
            if zh
            else f"{names[c['scenario']]} versus {names[c['comparison_reference']]}: {c['finite_pairs']}/{c['declared_pairs']} finite pairs, mean T shift {fmt(c['mean_T_shift_K'])} K, mean absolute-error change {fmt(c['mean_absolute_T_error_change_K'])} K; lower/higher/tied error counts {c['lower_absolute_T_error']}/{c['higher_absolute_T_error']}/{c['tied_absolute_T_error']}.\n\n"
        )
    headings = (
        [
            "源T / K",
            "源sigma_v / m/s",
            "组别",
            "bias / K",
            "SD / K",
            "RMSE / K",
            "有限/声明",
            "边界",
        ]
        if zh
        else [
            "Source T / K",
            "Source sigma_v / m/s",
            "Case",
            "Bias / K",
            "SD / K",
            "RMSE / K",
            "Finite/declared",
            "Boundaries",
        ]
    )
    lines = ["| " + " | ".join(headings) + " |", "|" + "|".join("---" for _ in headings) + "|"]
    for point in data["points"]:
        for s in data["scenarios"]:
            g = next(
                g
                for g in data["groups"]
                if g["point_index"] == point["point_index"] and g["scenario"] == s["scenario"]
            )
            m = g["temperature_error_K"]
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(g["source_temperature_K"]),
                        str(g["source_velocity_sigma_m_s"]),
                        label(s),
                        fmt(m["bias"]),
                        fmt(m["sample_sd"]),
                        fmt(m["rmse"]),
                        f"{m['finite_count']}/{g['declared_branches']}",
                        str(g["status_counts"].get("boundary_limited", 0)),
                    ]
                )
                + " |"
            )
    text += "\n".join(lines) + "\n\n"
    text += (
        "有限边界/限额结果保留，不算内点成功。SD采用ddof=1，不是均值误差条或置信区间；1e-6 K内计数值持平。六组共享同一观测，不是六倍独立抽样。首图连线只连接两个已计算精度，不表示连续敏感度或插值保证。弱减强及弱减0.04配对在CSV中明确分列，不能混为同一比较。约束pull按每组实际σ计算，不能沿用0.01。光谱、约束、联合代价分别保存；不同中心/精度的联合目标不能据大小排序校准真实性、模型概率或精度。CPU检查只验证后端一致性。所有误差只是这批合成源/抽样的描述，不是总体概率或实验精度；激发温度不等于电子温度。\n\n"
        if zh
        else "Finite boundaries/limits are retained, not interior successes. SD uses ddof=1, not mean-error bars or confidence intervals; changes within1e-6 K are ties. Six cases share observations, not six times the independent draws. First-figure segments join only two tested precisions, not a continuous sensitivity or interpolation guarantee. Weak-minus-strong and weak-minus-aligned pairs are explicitly separated in CSV. Pulls use each case's actual sigma, not a reused0.01 denominator. Spectrum/constraint/joint costs are separate; joint costs with different centers/precisions cannot rank calibration truth, model probabilities or precision. CPU checks establish backend agreement only. Errors describe this synthetic source/draw set, not population probabilities or experimental accuracy. Excitation temperature is not electron temperature.\n\n"
    )
    text += "\n\n".join(f"![{name}]({name}.png)" for name in FIGURES)
    text += "\n\nCSV: [fits](all-case-fits.csv), [point statistics](point-statistics.csv), [pairs](paired-shifts.csv), [costs](objective-components.csv), [precision changes](point-precision-changes.csv), [same-precision center contrasts](center-contrasts.csv). [JSON](precision-summary.json). Reporting: 0 scientific calls, 0 array decodes.\n"
    (root / f"results.{lang}.md").write_text(text, encoding="utf-8")


def render(directory: str | Path, output: str | Path) -> Path:
    raw = Path(directory).absolute()
    no_links(raw)
    source = raw.resolve()
    state = study.inspect(source)
    if not state["status"].startswith(("completed", "failed", "preparation_failed")):
        raise ValueError("terminal precision campaign required")
    spec, saved = read_json(source / study.INPUTS), read_json(source / study.RESULT)
    parent.check_seal(saved)
    parent.check_sources(spec["source_bindings"])
    if saved["status"] != state["status"] or saved["counters"] != {
        k: state[k] for k in study.COUNTERS
    }:
        raise ValueError("precision result/state mismatch")
    data = summarize_saved(spec, saved)
    root = Path(output).absolute()
    no_links(root)
    root = root.resolve()
    safe_output(root, [source, *(Path(p) for p in spec["protected_paths"])])
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / "precision-summary.json", data)
    group_rows = saved_support.group_rows(data)
    for g, r in zip(data["groups"], group_rows, strict=True):
        r["standard_deviation"] = g["standard_deviation"]
    for name, rows in (
        ("all-case-fits", data["fits"]),
        ("point-statistics", group_rows),
        ("paired-shifts", data["pairs"]),
        ("objective-components", data["costs"]),
        ("point-precision-changes", data["point_changes"]),
        ("center-contrasts", data["center_contrasts"]),
    ):
        csv_support.write_csv(root / (name + ".csv"), rows or [dict(status="no_rows")])
    figures(root, data)
    for lang in ("zh", "en"):
        markdown(root, data, lang)
    sources = merge_sources(
        [
            *spec["source_bindings"],
            pin(source / study.STATE),
            *(pin(source / n) for n in state["output_hashes"]),
            pin(Path(__file__)),
            pin(Path(saved_support.__file__)),
            pin(Path(csv_support.__file__)),
            pin(Path(parameter_support.__file__)),
            pin(
                Path(__file__).resolve().parents[3] / "workflows/render_response_precision_sweep.py"
            ),
        ]
    )
    parent.check_sources(sources)
    atomic_json(
        root / MANIFEST,
        parent.seal(
            dict(
                directory=str(root),
                source_directory=str(source),
                source_bindings=sources,
                scientific_calls=0,
                array_decodes=0,
                status="rendered_pending_visual_review",
                output_hashes={p.name: pin(p)["sha256"] for p in sorted(root.iterdir())},
            )
        ),
    )
    inspect_report(root)
    return root


def inspect_report(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    manifest = read_json(root / MANIFEST)
    parent.check_seal(manifest)
    actual = {}
    for p in root.iterdir():
        no_links(p)
        if not p.is_file():
            raise ValueError("unexpected report directory")
        if p.name != MANIFEST:
            actual[p.name] = pin(p)["sha256"]
    if manifest["directory"] != str(root) or actual != manifest["output_hashes"]:
        raise ValueError("report identity/inventory mismatch")
    parent.check_sources(manifest["source_bindings"])
    return manifest
