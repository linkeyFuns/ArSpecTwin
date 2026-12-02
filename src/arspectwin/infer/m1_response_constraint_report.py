"""Saved-only paired response-constraint report; never decode spectra or refit."""

# ruff: noqa: E501 -- Bilingual report templates keep complete readable sentences.

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from arspectwin.infer import m1_response_constraint_recovery as study
from arspectwin.infer import m1_saved_mean_robustness as parent
from arspectwin.infer import m1_saved_mean_robustness_report as support
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output

MANIFEST = "response-constraint-report.manifest.json"
FIGURES = ("paired-temperature-errors", "point-temperature-statistics", "response-and-costs")
NAVY, ORANGE = "#244f83", "#cf6b2e"
ABS_ERROR_TIE_TOLERANCE_K = 1e-6


def finite_parameters(value: Any) -> bool:
    return value is not None and np.asarray(value).shape == (6,) and bool(np.isfinite(value).all())


def finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and bool(np.isfinite(value))


def summarize_saved(saved: dict[str, Any]) -> dict[str, Any]:
    """Retain every declared pair; finite limited fits stay in descriptive statistics."""
    points = {p["point_index"]: p for p in saved["points"]}
    baseline, slots = saved["baseline"], saved["slots"]
    if len(baseline) != len(slots) or len({s["observation_index"] for s in slots}) != len(slots):
        raise ValueError("unique one-to-one saved pair inventory required")
    pairs: list[dict[str, Any]] = []
    costs: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    c = saved["constraint"]
    for old, new in zip(baseline, slots, strict=True):
        if any(old[k] != new[k] for k in ("point_index", "draw_index", "observation_index")):
            raise ValueError("saved pair identity mismatch")
        truth = points[new["point_index"]]["parameters_velocity_SI"]
        a, b = old["parameters_SI"], new["parameters_SI"]
        finite_a, finite_b = finite_parameters(a), finite_parameters(b)
        ea, eb = (
            float(a[0] - truth[0]) if finite_a else None,
            float(b[0] - truth[0]) if finite_b else None,
        )
        paired = ea is not None and eb is not None
        row = dict(
            point_index=new["point_index"],
            draw_index=new["draw_index"],
            observation_index=new["observation_index"],
            source_temperature_K=truth[0],
            source_velocity_sigma_m_s=truth[2],
            baseline_status=old["status"],
            constrained_status=new["status"],
            baseline_finite=finite_a,
            constrained_finite=finite_b,
            finite_pair=paired,
            baseline_temperature_error_K=ea,
            constrained_temperature_error_K=eb,
            abs_temperature_error_change_K=float(abs(eb) - abs(ea))
            if ea is not None and eb is not None
            else None,
            baseline_velocity_error_m_s=float(a[2] - truth[2]) if finite_a else None,
            constrained_velocity_error_m_s=float(b[2] - truth[2]) if finite_b else None,
            baseline_response_tilt=float(a[4]) if finite_a else None,
            constrained_response_tilt=float(b[4]) if finite_b else None,
            constraint_pull=float((b[4] - c["value"]) / c["standard_deviation"])
            if finite_b
            else None,
            endpoint_CPU_selected=new["endpoint_CPU_selected"],
            endpoint_CPU_status=new["endpoint_CPU_status"],
            both_interior_converged=old["status"] == new["status"] == "converged",
        )
        pairs.append(row)
        old_cost, spec_cost, joint, penalty = (
            old.get("chi_square"),
            new.get("spectrum_chi_square"),
            new.get("joint_chi_square"),
            new.get("constraint_chi_square"),
        )
        if all(finite_number(v) for v in (joint, spec_cost, penalty)) and not np.isclose(
            joint, spec_cost + penalty, rtol=1e-10, atol=1e-8
        ):
            raise ValueError("saved objective components do not reconcile")
        costs.append(
            dict(
                point_index=new["point_index"],
                draw_index=new["draw_index"],
                observation_index=new["observation_index"],
                baseline_status=old["status"],
                constrained_status=new["status"],
                baseline_spectrum_chi_square=old_cost,
                constrained_spectrum_chi_square=spec_cost,
                constraint_chi_square=penalty,
                constrained_joint_chi_square=joint,
                spectrum_chi_square_change=float(spec_cost - old_cost)
                if finite_number(old_cost) and finite_number(spec_cost)
                else None,
            )
        )
        for attempt in new["attempts"]:
            attempts.append(
                dict(
                    point_index=new["point_index"],
                    draw_index=new["draw_index"],
                    observation_index=new["observation_index"],
                    attempt_index=attempt["attempt_index"],
                    status=attempt["status"],
                    forward_calls=attempt.get("forward_calls", 0),
                    optimizer_nfev=attempt.get("optimizer_nfev"),
                    optimizer_success=attempt.get("optimizer_success", False),
                    joint_chi_square=attempt.get("joint_chi_square"),
                    best_evaluated_joint_chi_square=attempt.get("best_evaluated_joint_chi_square"),
                )
            )
    groups: list[dict[str, Any]] = []
    for point in saved["points"]:
        p = point["point_index"]
        rows = [r for r in pairs if r["point_index"] == p]
        group: dict[str, Any] = dict(
            point_index=p,
            source_temperature_K=point["parameters_velocity_SI"][0],
            source_velocity_sigma_m_s=point["parameters_velocity_SI"][2],
            declared_pairs=len(rows),
            finite_pairs=sum(r["finite_pair"] for r in rows),
            abs_error_improved_pairs=sum(
                r["abs_temperature_error_change_K"] < -ABS_ERROR_TIE_TOLERANCE_K
                for r in rows
                if r["finite_pair"]
            ),
            both_interior_converged=sum(r["both_interior_converged"] for r in rows),
        )
        for name in ("baseline", "constrained"):
            for metric in ("temperature_error_K", "velocity_error_m_s"):
                group[name + "_" + metric] = support.statistics(
                    [r[name + "_" + metric] for r in rows if r[name + "_" + metric] is not None]
                )
            group[name + "_status_counts"] = dict(Counter(r[name + "_status"] for r in rows))
        groups.append(group)
    changes = [r["abs_temperature_error_change_K"] for r in pairs if r["finite_pair"]]
    selected = [s for s in slots if s["endpoint_CPU_selected"]]
    return dict(
        study_id=saved["study_id"],
        status=saved["status"],
        constraint=c,
        groups=groups,
        pairs=pairs,
        costs=costs,
        attempts=attempts,
        declared_pairs=len(slots),
        finite_pairs=len(changes),
        abs_error_improved_pairs=sum(v < -ABS_ERROR_TIE_TOLERANCE_K for v in changes),
        abs_error_worsened_pairs=sum(v > ABS_ERROR_TIE_TOLERANCE_K for v in changes),
        abs_error_unchanged_pairs=sum(abs(v) <= ABS_ERROR_TIE_TOLERANCE_K for v in changes),
        abs_error_tie_tolerance_K=ABS_ERROR_TIE_TOLERANCE_K,
        mean_paired_abs_error_change_K=float(np.mean(changes)) if changes else None,
        baseline_status_counts=dict(Counter(s["status"] for s in baseline)),
        constrained_status_counts=dict(Counter(s["status"] for s in slots)),
        selected_CPU_endpoints=len(selected),
        passed_selected_CPU_endpoints=sum(
            s["endpoint_CPU_status"] == "within_tolerance" for s in selected
        ),
        counters=saved["counters"],
        budget=saved["budget"],
        confidence_interval_computed=False,
        model_probability_computed=False,
        new_noise_draws=0,
        old_baseline_fits=0,
        new_source_generations=0,
    )


def group_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for g in data["groups"]:
        for name in ("baseline", "constrained"):
            rows.append(
                dict(
                    point_index=g["point_index"],
                    source_temperature_K=g["source_temperature_K"],
                    source_velocity_sigma_m_s=g["source_velocity_sigma_m_s"],
                    branch=name,
                    declared_branches=g["declared_pairs"],
                    interior_converged=g[name + "_status_counts"].get("converged", 0),
                    boundary_limited=g[name + "_status_counts"].get("boundary_limited", 0),
                    **{"temperature_" + k: v for k, v in g[name + "_temperature_error_K"].items()},
                    **{"velocity_" + k: v for k, v in g[name + "_velocity_error_m_s"].items()},
                )
            )
    return rows


def figures(root: Path, data: dict[str, Any]) -> None:
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    pairs, groups = data["pairs"], data["groups"]
    labels = [
        f"{g['source_temperature_K']:.0f} K\n{g['source_velocity_sigma_m_s']:.0f} m/s"
        for g in groups
    ]

    def finish(fig: Any, name: str) -> None:
        fig.savefig(root / f"{name}.png", dpi=160)
        fig.savefig(root / f"{name}.svg")
        plt.close(fig)

    # Separate header, legend and data cells: an equal-aspect scatter must not
    # squeeze a multi-row legend into the title's axis-relative margin.
    fig = plt.figure(figsize=(9, 8), constrained_layout=True)
    layout = fig.add_gridspec(3, 1, height_ratios=(0.35, 1.1, 6.5))
    title_ax, legend_ax, ax = (fig.add_subplot(layout[i]) for i in range(3))
    title_ax.set_axis_off()
    legend_ax.set_axis_off()
    colors = (NAVY, ORANGE, "#477a67", "#895b92", "#8a7055", "#6786a6", "#5d666f", "#b98b65")
    finite = [r for r in pairs if r["finite_pair"]]
    extent = (
        max(
            [
                abs(r[k])
                for r in finite
                for k in ("baseline_temperature_error_K", "constrained_temperature_error_K")
            ]
            or [1]
        )
        * 1.12
    )
    extent = max(1.0, extent)
    for i, g in enumerate(groups):
        rows = [r for r in finite if r["point_index"] == g["point_index"]]
        ax.scatter(
            [r["baseline_temperature_error_K"] for r in rows],
            [r["constrained_temperature_error_K"] for r in rows],
            color=colors[i],
            marker="o" if i % 2 == 0 else "^",
            s=42,
            label=labels[i].replace("\n", " / "),
        )
    boundary = [
        r
        for r in finite
        if r["baseline_status"] == "boundary_limited"
        or r["constrained_status"] == "boundary_limited"
    ]
    if boundary:
        ax.scatter(
            [r["baseline_temperature_error_K"] for r in boundary],
            [r["constrained_temperature_error_K"] for r in boundary],
            facecolors="none",
            edgecolors="#b43636",
            s=110,
            linewidths=1.4,
            label="Boundary in either branch (retained)",
        )
    ax.plot(
        [-extent, extent],
        [-extent, extent],
        color="#6b7682",
        linestyle="--",
        linewidth=1,
        label="Equal signed error",
    )
    ax.axhline(0, color="#d2dbe3")
    ax.axvline(0, color="#d2dbe3")
    ax.set(
        xlim=(-extent, extent),
        ylim=(-extent, extent),
        xlabel="Saved unconstrained T error / K",
        ylabel="Gaussian-response constrained T error / K",
    )
    ax.set_aspect("equal", adjustable="box")
    title_ax.text(
        0.5,
        0.5,
        f"Same saved observations: {len(finite)}/{len(pairs)} finite pairs",
        transform=title_ax.transAxes,
        ha="center",
        va="center",
        fontsize=12,
    )
    handles, legend_labels = ax.get_legend_handles_labels()
    legend_ax.legend(handles, legend_labels, loc="center", ncol=2, fontsize=8)
    finish(fig, FIGURES[0])

    fig, axes = plt.subplots(1, 3, figsize=(14, 5), constrained_layout=True)
    for ax, metric, label in zip(
        axes,
        ("bias", "sample_sd", "rmse"),
        ("Mean signed error / K", "Sample SD (ddof=1) / K", "RMSE / K"),
        strict=True,
    ):
        for j, (name, color, title) in enumerate(
            (
                ("baseline", NAVY, "Saved unconstrained"),
                ("constrained", ORANGE, "Gaussian response constraint"),
            )
        ):
            values = [g[name + "_temperature_error_K"][metric] for g in groups]
            ax.bar(
                np.arange(len(groups)) + (j - 0.5) * 0.36,
                [v if v is not None else np.nan for v in values],
                width=0.34,
                color=color,
                label=title,
            )
        ax.set_xticks(range(len(groups)), labels, rotation=35, ha="right", fontsize=8)
        ax.set_ylabel(label)
        ax.grid(axis="y", color="#d8e0e9")
        ax.set_axisbelow(True)
        ax.axhline(0, color="#9cabb9", linewidth=0.8)
    axes[1].legend(fontsize=8, loc="lower center", bbox_to_anchor=(0.5, 1.02))
    fig.suptitle("Finite fits include boundary / limit diagnostics; no confidence intervals")
    finish(fig, FIGURES[1])

    fig, axes = plt.subplots(3, 1, figsize=(12, 9), sharex=True, constrained_layout=True)
    x = [r["observation_index"] for r in pairs]
    c = data["constraint"]
    axes[0].axhspan(
        c["value"] - c["standard_deviation"],
        c["value"] + c["standard_deviation"],
        color=ORANGE,
        alpha=0.12,
        label="Declared +/- sigma_r (not a fit interval)",
    )
    for name, color, label in (
        ("baseline", NAVY, "Saved unconstrained"),
        ("constrained", ORANGE, "Gaussian response constraint"),
    ):
        axes[0].plot(
            x,
            [
                r[name + "_response_tilt"] if r[name + "_response_tilt"] is not None else np.nan
                for r in pairs
            ],
            marker="o",
            markersize=3,
            linewidth=0,
            color=color,
            label=label,
        )
    axes[0].axhline(c["value"], color=ORANGE, linestyle="--", linewidth=1)
    axes[0].set_ylabel("Response tilt r / 1")
    axes[0].set_title(
        f"Explicit {c['source_kind']}: center={c['value']:.3g}, sigma_r={c['standard_deviation']:.3g}",
        pad=42,
    )
    axes[0].legend(fontsize=8, loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=3)
    for ax, key, ylabel in zip(
        axes[1:],
        ("spectrum_chi_square_change", "constraint_chi_square"),
        (
            "Spectrum chi-square change\n(constrained - baseline)",
            "Constraint chi-square\n((r - r_cal) / sigma_r)^2",
        ),
        strict=True,
    ):
        ax.bar(
            x,
            [r[key] if r[key] is not None else np.nan for r in data["costs"]],
            color=ORANGE,
            width=0.75,
        )
        ax.set_ylabel(ylabel)
        ax.axhline(0, color="#9cabb9", linewidth=0.8)
        ax.grid(axis="y", color="#d8e0e9")
        ax.set_axisbelow(True)
    axes[-1].set_xlabel(
        "Saved observation index (original order; all declared observations retained)"
    )
    finish(fig, FIGURES[2])


def markdown(root: Path, data: dict[str, Any], lang: str) -> None:
    zh = lang == "zh"
    c = data["constraint"]
    title = "响应约束配对恢复" if zh else "Paired response-constrained recovery"
    note = (
        "本报告复用同一批保存含噪观测及原sigma、掩膜、曝光、网格、支持域和起点；仅新增匹配速度模型的有限精度响应约束拟合。旧无约束基线不重拟合，未抽新噪声或生成源谱。约束来自明确的合成源设计信息（synthetic_oracle），不是独立实测校准，也不是从本批OES估计。标准差0.01是响应倾斜的无量纲绝对尺度，不是温度1%精度。激发温度不等于电子温度。"
        if zh
        else "The same saved noisy observations, sigma, mask, exposure, grid, support and starts are reused. Only finite-precision response-constrained matched-velocity fits are new; the saved unconstrained baseline is not refitted. No noise draws or source generation. The declared synthetic_oracle uses known source-design response information, not independent measured calibration or an estimate from this OES packet. Sigma_r=0.01 is an absolute dimensionless response-tilt scale, not 1% temperature accuracy. Excitation temperature is not electron temperature."
    )
    headers = (
        [
            "源T / K",
            "sigma_v / m/s",
            "有限对/声明",
            "基线bias / K",
            "约束bias / K",
            "基线SD / K",
            "约束SD / K",
            "基线RMSE / K",
            "约束RMSE / K",
        ]
        if zh
        else [
            "Source T / K",
            "sigma_v / m/s",
            "Finite/declared",
            "Baseline bias / K",
            "Constrained bias / K",
            "Baseline SD / K",
            "Constrained SD / K",
            "Baseline RMSE / K",
            "Constrained RMSE / K",
        ]
    )
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]

    def fmt(v: Any) -> str:
        return "—" if v is None else f"{v:.2f}"

    for g in data["groups"]:
        values = [
            str(g["source_temperature_K"]),
            str(g["source_velocity_sigma_m_s"]),
            f"{g['finite_pairs']}/{g['declared_pairs']}",
        ]
        for metric in ("bias", "sample_sd", "rmse"):
            values.extend(
                fmt(g[name + "_temperature_error_K"][metric])
                for name in ("baseline", "constrained")
            )
        lines.append("| " + " | ".join(values) + " |")
    interpretation = (
        "有限的边界/限额解仍计入描述性统计，状态单独报告，不算内点收敛。SD用ddof=1；少量重复的统计不是置信区间或总体概率。绝对温度误差改善对数只说明这批配对观测，不是成功率保证。光谱χ²按原活动像素计算，约束χ²只含一项，联合χ²为二者之和。候选按联合代价选择；与旧基线比较时只比较光谱χ²，不能把旧光谱代价与新联合代价混为同一目标。CPU终点事前选定为每源点draw0；未选的终点未独立核对。"
        if zh
        else "Finite boundary/limited estimates remain in descriptive statistics, with separate statuses; they are not interior successes. SD uses ddof=1. Small-repeat summaries are not confidence intervals or population probabilities. Counts of lower absolute T error describe these pairs only, not a guaranteed success rate. Spectrum chi-square uses the original active detector pixels; constraint chi-square has one labelled term; joint chi-square is their sum. Joint cost selects candidates, but only spectrum cost is compared with the baseline spectrum cost. CPU endpoints were preselected as draw0 at every source; unselected endpoints were not independently checked."
    )
    text = f"# {title}\n\n{note}\n\n"
    text += (
        f"约束：`{c['constraint_id']}`；中心r_cal={c['value']}，标准差sigma_r={c['standard_deviation']}；来源`{c['source_kind']}`；独立实测：否。\n\n"
        if zh and c["source_kind"] == "synthetic_oracle"
        else f"Constraint: `{c['constraint_id']}`; r_cal={c['value']}, sigma_r={c['standard_deviation']}; source=`{c['source_kind']}`; independently measured=`{c['independently_measured']}`.\n\n"
    )
    text += (
        r"$$\chi^2_{joint}=\sum_{i\in mask}[(\mu_i-y_i)/\sigma_i]^2+[(r-r_{cal})/\sigma_r]^2.$$"
        + "\n\n"
    )
    text += (
        f"终态：`{data['status']}`。基线状态：`{data['baseline_status_counts']}`；约束拟合状态：`{data['constrained_status_counts']}`。\n\n"
        if zh
        else f"Status: `{data['status']}`. Baseline statuses: `{data['baseline_status_counts']}`; constrained statuses: `{data['constrained_status_counts']}`.\n\n"
    )
    text += (
        f"有限配对：{data['finite_pairs']}/{data['declared_pairs']}；绝对温度误差改善/变差/持平：{data['abs_error_improved_pairs']} / {data['abs_error_worsened_pairs']} / {data['abs_error_unchanged_pairs']}。平均配对绝对误差变化：{fmt(data['mean_paired_abs_error_change_K'])} K（负值表示减小）。预选CPU终点通过：{data['passed_selected_CPU_endpoints']}/{data['selected_CPU_endpoints']}。\n\n"
        if zh
        else f"Finite pairs: {data['finite_pairs']}/{data['declared_pairs']}; lower / higher / equal absolute T error: {data['abs_error_improved_pairs']} / {data['abs_error_worsened_pairs']} / {data['abs_error_unchanged_pairs']}. Mean paired absolute-error change: {fmt(data['mean_paired_abs_error_change_K'])} K (negative means lower). Selected CPU passes: {data['passed_selected_CPU_endpoints']}/{data['selected_CPU_endpoints']}.\n\n"
    )
    text += "\n".join(lines) + "\n\n" + interpretation + "\n\n"
    text += (
        "绝对误差差值不超过1e-6 K按数值持平计，不将舍入误差算作改善。\n\n"
        if zh
        else "Absolute-error changes within 1e-6 K count as numerical ties, not improvements from rounding.\n\n"
    )
    text += "\n\n".join(f"![{name}]({name}.png)" for name in FIGURES)
    text += "\n\n## Numerical reference\n\n[SciPy least_squares documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html) describes the residual-vector least-squares objective with linear loss. The labelled augmented residual implements this numerical objective; the documentation does not validate the plasma model or the declared calibration precision.\n"
    text += "\nCSV: [paired observations](paired-observations.csv), [point statistics](point-statistics.csv), [objective components](objective-components.csv), [optimizer attempts](optimizer-attempts.csv). [JSON](constraint-summary.json). Saved-only reporting: 0 scientific calls, 0 array decodes.\n"
    (root / f"results.{lang}.md").write_text(text, encoding="utf-8")


def render(directory: str | Path, output: str | Path) -> Path:
    raw = Path(directory).absolute()
    no_links(raw)
    source = raw.resolve()
    state = study.inspect(source)
    if not state["status"].startswith(("completed", "failed")):
        raise ValueError("terminal constrained study required before rendering")
    spec, saved = read_json(source / study.INPUTS), read_json(source / study.RESULT)
    parent.check_seal(saved)
    parent.check_sources(spec["source_bindings"])
    if saved["status"] != state["status"] or saved["counters"] != {
        k: state[k] for k in study.COUNTERS
    }:
        raise ValueError("saved result/state mismatch")
    data = summarize_saved(saved)
    root = Path(output).absolute()
    no_links(root)
    root = root.resolve()
    safe_output(
        root,
        [source, Path(spec["config"]["source_directory"]), Path(spec["context"]["task_directory"])],
    )
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / "constraint-summary.json", data)
    for filename, rows in (
        ("paired-observations", data["pairs"]),
        ("point-statistics", group_rows(data)),
        ("objective-components", data["costs"]),
        ("optimizer-attempts", data["attempts"]),
    ):
        support.write_csv(root / f"{filename}.csv", rows or [dict(status="no_declared_rows")])
    figures(root, data)
    for lang in ("zh", "en"):
        markdown(root, data, lang)
    sources = merge_sources(
        [
            *spec["source_bindings"],
            pin(source / study.STATE),
            *(pin(source / name) for name in state["output_hashes"]),
            pin(Path(__file__)),
            pin(Path(support.__file__)),
            pin(
                Path(__file__).resolve().parents[3]
                / "workflows/render_response_constraint_recovery.py"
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
    saved = read_json(root / MANIFEST)
    parent.check_seal(saved)
    actual = {}
    for p in root.iterdir():
        no_links(p)
        if not p.is_file():
            raise ValueError("unexpected report directory")
        if p.name != MANIFEST:
            actual[p.name] = pin(p)["sha256"]
    if saved["directory"] != str(root) or actual != saved["output_hashes"]:
        raise ValueError("report identity/inventory mismatch")
    parent.check_sources(saved["source_bindings"])
    return saved
