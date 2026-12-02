"""Four-case saved-scalar center-offset comparison; no refitting or NPZ decoding."""

# ruff: noqa: E501 -- Bilingual templates keep complete readable sentences.

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from arspectwin.infer import m1_response_center_sweep as study
from arspectwin.infer import m1_response_constraint_report as parameter_support
from arspectwin.infer import m1_saved_mean_robustness as parent
from arspectwin.infer import m1_saved_mean_robustness_report as support
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output

MANIFEST = "center-offset-report.manifest.json"
FIGURES = (
    "temperature-bias-by-center",
    "temperature-dispersion-and-rmse",
    "paired-parameter-shifts",
)
PARAMETERS = (
    "temperature_K",
    "column_density_m2",
    "velocity_sigma_m_s",
    "continuum_amplitude_SI",
    "response_tilt",
    "continuum_slope",
)
COLORS = ("#7c858d", "#cf6b2e", "#244f83", "#477a67")
TIE_K = 1e-6


def identities(slots: list[dict[str, Any]]) -> list[tuple[int, int, int]]:
    return [(s["point_index"], s["draw_index"], s["observation_index"]) for s in slots]


def summarize_saved(saved: dict[str, Any]) -> dict[str, Any]:
    reference = saved["reference_saved"]
    expected = identities(reference["slots"])
    if len(set(expected)) != len(expected) or identities(reference["baseline"]) != expected:
        raise ValueError("unique aligned/unconstrained observation identities required")
    if len(saved["cases"]) != 2:
        raise ValueError("two declared offset cases required")
    ref_center = reference["constraint"]["value"]
    low, high = saved["cases"]
    descriptors = [
        dict(
            scenario="unconstrained",
            center=None,
            offset=None,
            reused=True,
            label="Saved unconstrained",
            slots=reference["baseline"],
        ),
        dict(
            scenario=low["arm_id"],
            center=low["saved"]["constraint"]["value"],
            offset=low["center_offset"],
            reused=False,
            label=f"Offset center {low['saved']['constraint']['value']:.3g}",
            slots=low["saved"]["slots"],
        ),
        dict(
            scenario="aligned-reference",
            center=ref_center,
            offset=0.0,
            reused=True,
            label=f"Saved aligned center {ref_center:.3g}",
            slots=reference["slots"],
        ),
        dict(
            scenario=high["arm_id"],
            center=high["saved"]["constraint"]["value"],
            offset=high["center_offset"],
            reused=False,
            label=f"Offset center {high['saved']['constraint']['value']:.3g}",
            slots=high["saved"]["slots"],
        ),
    ]
    if len({d["scenario"] for d in descriptors}) != 4:
        raise ValueError("distinct comparison scenario identities required")
    points = {p["point_index"]: p for p in reference["points"]}
    rows, costs, groups, pairs, comparisons = [], [], [], [], []
    sigma_r = reference["constraint"]["standard_deviation"]
    for d in descriptors:
        if identities(d["slots"]) != expected:
            raise ValueError("one saved slot per unchanged observation required in every case")
        for slot in d["slots"]:
            p = slot["parameters_SI"]
            finite = parameter_support.finite_parameters(p)
            truth = points[slot["point_index"]]["parameters_velocity_SI"]
            row = dict(
                scenario=d["scenario"],
                center=d["center"],
                center_offset=d["offset"],
                reused=d["reused"],
                point_index=slot["point_index"],
                draw_index=slot["draw_index"],
                observation_index=slot["observation_index"],
                source_temperature_K=truth[0],
                source_velocity_sigma_m_s=truth[2],
                status=slot["status"],
                finite=finite,
                temperature_error_K=float(p[0] - truth[0]) if finite else None,
                velocity_error_m_s=float(p[2] - truth[2]) if finite else None,
                constraint_pull=float((p[4] - d["center"]) / sigma_r)
                if finite and d["center"] is not None
                else None,
                endpoint_CPU_selected=slot.get("endpoint_CPU_selected"),
                endpoint_CPU_status=slot.get("endpoint_CPU_status", "not_in_baseline_copy"),
                **{name: float(p[i]) if finite else None for i, name in enumerate(PARAMETERS)},
            )
            rows.append(row)
            spectral = (
                slot.get("chi_square") if d["center"] is None else slot.get("spectrum_chi_square")
            )
            penalty, joint = (
                (None, None)
                if d["center"] is None
                else (slot.get("constraint_chi_square"), slot.get("joint_chi_square"))
            )
            if (
                spectral is not None
                and penalty is not None
                and joint is not None
                and all(parameter_support.finite_number(v) for v in (spectral, penalty, joint))
                and not np.isclose(
                    float(spectral) + float(penalty), float(joint), rtol=1e-10, atol=1e-8
                )
            ):
                raise ValueError("saved objective decomposition mismatch")
            costs.append(
                dict(
                    scenario=d["scenario"],
                    center=d["center"],
                    point_index=slot["point_index"],
                    draw_index=slot["draw_index"],
                    observation_index=slot["observation_index"],
                    status=slot["status"],
                    spectrum_chi_square=spectral,
                    constraint_chi_square=penalty,
                    joint_chi_square=joint,
                )
            )
        for point in reference["points"]:
            selected = [
                r
                for r in rows
                if r["scenario"] == d["scenario"] and r["point_index"] == point["point_index"]
            ]
            stats = support.statistics([r["temperature_error_K"] for r in selected if r["finite"]])
            groups.append(
                dict(
                    scenario=d["scenario"],
                    center=d["center"],
                    reused=d["reused"],
                    point_index=point["point_index"],
                    source_temperature_K=point["parameters_velocity_SI"][0],
                    source_velocity_sigma_m_s=point["parameters_velocity_SI"][2],
                    declared_branches=len(selected),
                    status_counts=dict(Counter(r["status"] for r in selected)),
                    temperature_error_K=stats,
                    velocity_error_m_s=support.statistics(
                        [r["velocity_error_m_s"] for r in selected if r["finite"]]
                    ),
                )
            )
    aligned = {r["observation_index"]: r for r in rows if r["scenario"] == "aligned-reference"}
    aligned_cost = {
        r["observation_index"]: r for r in costs if r["scenario"] == "aligned-reference"
    }
    for d in (descriptors[1], descriptors[3]):
        selected = [r for r in rows if r["scenario"] == d["scenario"]]
        for r in selected:
            a = aligned[r["observation_index"]]
            finite = a["finite"] and r["finite"]
            new_cost = next(
                x
                for x in costs
                if x["scenario"] == d["scenario"]
                and x["observation_index"] == r["observation_index"]
            )
            old_cost = aligned_cost[r["observation_index"]]
            pairs.append(
                dict(
                    scenario=d["scenario"],
                    center=d["center"],
                    center_offset=d["offset"],
                    point_index=r["point_index"],
                    draw_index=r["draw_index"],
                    observation_index=r["observation_index"],
                    aligned_status=a["status"],
                    offset_status=r["status"],
                    finite_pair=finite,
                    absolute_temperature_error_change_K=float(
                        abs(r["temperature_error_K"]) - abs(a["temperature_error_K"])
                    )
                    if finite
                    else None,
                    **{"shift_" + k: float(r[k] - a[k]) if finite else None for k in PARAMETERS},
                    spectrum_chi_square_change_from_aligned=float(
                        new_cost["spectrum_chi_square"] - old_cost["spectrum_chi_square"]
                    )
                    if parameter_support.finite_number(new_cost["spectrum_chi_square"])
                    and parameter_support.finite_number(old_cost["spectrum_chi_square"])
                    else None,
                )
            )
        finite_pairs = [p for p in pairs if p["scenario"] == d["scenario"] and p["finite_pair"]]
        changes = [p["absolute_temperature_error_change_K"] for p in finite_pairs]
        shifts = [p["shift_temperature_K"] for p in finite_pairs]
        comparisons.append(
            dict(
                scenario=d["scenario"],
                center=d["center"],
                declared_pairs=len(selected),
                finite_pairs=len(finite_pairs),
                lower_absolute_T_error=sum(v < -TIE_K for v in changes),
                higher_absolute_T_error=sum(v > TIE_K for v in changes),
                tied_absolute_T_error=sum(abs(v) <= TIE_K for v in changes),
                mean_temperature_shift_K=float(np.mean(shifts)) if shifts else None,
                mean_absolute_T_error_change_K=float(np.mean(changes)) if changes else None,
            )
        )
    return dict(
        sweep_id=saved["sweep_id"],
        status=saved["status"],
        reference_center=ref_center,
        standard_deviation=sigma_r,
        points=reference["points"],
        scenarios=[{k: v for k, v in d.items() if k != "slots"} for d in descriptors],
        fits=rows,
        costs=costs,
        groups=groups,
        pairs=pairs,
        comparisons=comparisons,
        new_counters=saved["counters"],
        new_budget=saved["budget"],
        confidence_interval_computed=False,
        model_probability_computed=False,
        offsets_are_deliberately_biased_synthetic_information=True,
        absolute_error_tie_tolerance_K=TIE_K,
    )


def group_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        dict(
            scenario=g["scenario"],
            center=g["center"],
            reused=g["reused"],
            point_index=g["point_index"],
            source_temperature_K=g["source_temperature_K"],
            source_velocity_sigma_m_s=g["source_velocity_sigma_m_s"],
            declared_branches=g["declared_branches"],
            interior_converged=g["status_counts"].get("converged", 0),
            boundary_limited=g["status_counts"].get("boundary_limited", 0),
            **{"temperature_" + k: v for k, v in g["temperature_error_K"].items()},
            **{"velocity_" + k: v for k, v in g["velocity_error_m_s"].items()},
        )
        for g in data["groups"]
    ]


def figures(root: Path, data: dict[str, Any]) -> None:
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    scenarios, points = data["scenarios"], data["points"]
    values = {(g["scenario"], g["point_index"]): g for g in data["groups"]}
    handles = [
        Line2D([], [], color=c, marker="o", linestyle="none", label=s["label"])
        for c, s in zip(COLORS, scenarios, strict=True)
    ]

    def finish(fig: Any, name: str) -> None:
        fig.savefig(root / (name + ".png"), dpi=160)
        fig.savefig(root / (name + ".svg"))
        plt.close(fig)

    def header(
        fig: Any, grid: Any, title: str, selected_handles: list[Line2D] | None = None
    ) -> None:
        t = fig.add_subplot(grid[0, :])
        t.axis("off")
        t.text(0.5, 0.5, title, ha="center", va="center", fontsize=12)
        legend = fig.add_subplot(grid[1, :])
        legend.axis("off")
        legend_handles = handles if selected_handles is None else selected_handles
        legend.legend(handles=legend_handles, loc="center", ncol=len(legend_handles), fontsize=8)

    cols = min(3, len(points))
    rows = (len(points) + cols - 1) // cols
    fig = plt.figure(figsize=(12, rows * 3.1 + 1.2), constrained_layout=True)
    grid = fig.add_gridspec(rows + 2, cols, height_ratios=[0.3, 0.5] + [3] * rows)
    header(
        fig,
        grid,
        "Controlled center offsets: mean signed temperature error (not confidence intervals)",
    )
    for i, p in enumerate(points):
        ax = fig.add_subplot(grid[2 + i // cols, i % cols])
        base = values[(scenarios[0]["scenario"], p["point_index"])]["temperature_error_K"]["bias"]
        if base is not None:
            ax.axhline(base, color=COLORS[0], linestyle="--", linewidth=1)
        for s, color in zip(scenarios[1:], COLORS[1:], strict=True):
            v = values[(s["scenario"], p["point_index"])]["temperature_error_K"]["bias"]
            ax.scatter(s["center"], v if v is not None else np.nan, color=color, s=45)
        ax.axhline(0, color="#d6e0e9", linewidth=0.8)
        ax.set_xticks([s["center"] for s in scenarios[1:]])
        ax.set_title(
            f"{p['parameters_velocity_SI'][0]:.0f} K / {p['parameters_velocity_SI'][2]:.0f} m/s",
            fontsize=10,
        )
        ax.set_xlabel("Declared response center / 1")
        ax.set_ylabel("Temperature bias / K")
    finish(fig, FIGURES[0])
    labels = [
        f"{p['parameters_velocity_SI'][0]:.0f} K\n{p['parameters_velocity_SI'][2]:.0f} m/s"
        for p in points
    ]
    fig = plt.figure(figsize=(12, 8), constrained_layout=True)
    grid = fig.add_gridspec(4, 1, height_ratios=(0.3, 0.5, 3.2, 3.2))
    header(fig, grid, "Same saved draws: temperature dispersion and RMSE; finite limits retained")
    for ai, (metric, label) in enumerate(
        (("sample_sd", "Sample SD (ddof=1) / K"), ("rmse", "Temperature RMSE / K"))
    ):
        ax = fig.add_subplot(grid[ai + 2, 0])
        for j, (s, color) in enumerate(zip(scenarios, COLORS, strict=True)):
            y = [
                values[(s["scenario"], p["point_index"])]["temperature_error_K"][metric]
                for p in points
            ]
            ax.bar(
                np.arange(len(points)) + (j - 1.5) * 0.19,
                [v if v is not None else np.nan for v in y],
                width=0.18,
                color=color,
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
        "Offset minus saved aligned fit: temperature / response / background-slope compensation",
        [
            handles[1],
            handles[3],
            Line2D(
                [],
                [],
                marker="o",
                linestyle="none",
                markerfacecolor="none",
                markeredgecolor="#b43636",
                label="Offset-branch boundary",
            ),
        ],
    )
    for i, (key, label) in enumerate(
        (
            ("shift_temperature_K", "Temperature shift / K"),
            ("shift_response_tilt", "Response tilt shift / 1"),
            ("shift_continuum_slope", "Continuum slope shift / 1"),
        )
    ):
        ax = fig.add_subplot(grid[i + 2, 0])
        for s, color in ((scenarios[1], COLORS[1]), (scenarios[3], COLORS[3])):
            pairs_for_case = [p for p in data["pairs"] if p["scenario"] == s["scenario"]]
            ax.scatter(
                [p["observation_index"] for p in pairs_for_case],
                [p[key] if p[key] is not None else np.nan for p in pairs_for_case],
                color=color,
                s=18,
            )
            limits = [
                p
                for p in pairs_for_case
                if p["offset_status"] == "boundary_limited" and p[key] is not None
            ]
            if limits:
                ax.scatter(
                    [p["observation_index"] for p in limits],
                    [p[key] for p in limits],
                    facecolors="none",
                    edgecolors="#b43636",
                    s=60,
                    linewidths=1,
                )
        ax.axhline(0, color="#aab8c7", linewidth=0.8)
        ax.set_ylabel(label)
        ax.grid(axis="y", color="#e1e8ee")
        ax.set_axisbelow(True)
    ax.set_xlabel("Saved observation index; red outlines mark offset-branch boundaries")
    finish(fig, FIGURES[2])


def markdown(root: Path, data: dict[str, Any], lang: str) -> None:
    zh = lang == "zh"
    title = "响应约束中心偏移对照" if zh else "Response-constraint center-offset comparison"
    note = (
        "同一48条保存观测的四组对照：旧无约束、两个新增偏移中心0.02/0.06，以及保存的源值一致中心0.04。约束标准差都为0.01；新增中心故意与合成源值偏离，不是实测校准或准确oracle。冻结接口中的synthetic_oracle标签只表示合成设计来源，实际偏移由本报告明确标注。原sigma、mask、曝光、支持域和起点不变，0新噪声/源生成/旧结果重拟合。"
        if zh
        else "Four cases on the same saved observations: saved unconstrained, two new offset centers 0.02/0.06, and saved source-aligned center 0.04. All constraint sigma_r values are 0.01. Offset centers are deliberately biased synthetic controls, not measured calibration or exact oracle centers. The frozen interface synthetic_oracle tag denotes design lineage only; offsets are explicitly labelled here. Original sigma, mask, exposure, supports and starts are unchanged; no new noise, source generation or refitting of saved cases."
    )
    text = f"# {title}\n\n{note}\n\n"
    text += (
        f"终态：`{data['status']}`；新增优化正演{data['new_counters']['optimization_forward_calls']}/{data['new_budget']['optimization_forward_calls_upper_bound']}。\n\n"
        if zh
        else f"Status: `{data['status']}`; new optimization forwards {data['new_counters']['optimization_forward_calls']}/{data['new_budget']['optimization_forward_calls_upper_bound']}.\n\n"
    )
    cols = (
        [
            "源T / K",
            "源sigma_v / m/s",
            "组别",
            "有限/声明",
            "bias / K",
            "SD / K",
            "RMSE / K",
            "边界数",
        ]
        if zh
        else [
            "Source T / K",
            "Source sigma_v / m/s",
            "Case",
            "Finite/declared",
            "Bias / K",
            "SD / K",
            "RMSE / K",
            "Boundaries",
        ]
    )
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]

    def fmt(v: Any) -> str:
        return "—" if v is None else f"{v:.2f}"

    for p in data["points"]:
        for s in data["scenarios"]:
            g = next(
                g
                for g in data["groups"]
                if g["scenario"] == s["scenario"] and g["point_index"] == p["point_index"]
            )
            m = g["temperature_error_K"]
            label = (
                (
                    "无约束（保存）"
                    if s["center"] is None
                    else f"中心{s['center']:.2f}" + ("（保存）" if s["reused"] else "（新增）")
                )
                if zh
                else s["label"]
            )
            cells = [
                str(g["source_temperature_K"]),
                str(g["source_velocity_sigma_m_s"]),
                label,
                f"{m['finite_count']}/{g['declared_branches']}",
                fmt(m["bias"]),
                fmt(m["sample_sd"]),
                fmt(m["rmse"]),
                str(g["status_counts"].get("boundary_limited", 0)),
            ]
            lines.append("| " + " | ".join(cells) + " |")
    text += "\n".join(lines) + "\n\n"
    for c in data["comparisons"]:
        text += (
            f"中心{c['center']:.2f}相对保存0.04：有限配对{c['finite_pairs']}/{c['declared_pairs']}，平均温度位移{fmt(c['mean_temperature_shift_K'])} K；绝对温度误差降低/增加/数值持平{c['lower_absolute_T_error']}/{c['higher_absolute_T_error']}/{c['tied_absolute_T_error']}，平均绝对误差变化{fmt(c['mean_absolute_T_error_change_K'])} K。\n\n"
            if zh
            else f"Center {c['center']:.2f} versus saved 0.04: {c['finite_pairs']}/{c['declared_pairs']} finite pairs, mean T shift {fmt(c['mean_temperature_shift_K'])} K; lower/higher/tied absolute T error {c['lower_absolute_T_error']}/{c['higher_absolute_T_error']}/{c['tied_absolute_T_error']}, mean absolute-error change {fmt(c['mean_absolute_T_error_change_K'])} K.\n\n"
        )
    text += (
        "有限边界/限额结果保留，不算内点成功。SD采用ddof=1，不是均值误差条或置信区间；1e-6 K内计数值持平。四组统计只是这批合成源与抽样，不能解释为总体概率或实验精度。不同中心的联合目标代表不同外部信息，不能按其大小给校准真实性或模型概率排序；光谱、约束、联合代价分别列在CSV。相对0.04的参数位移是非线性配对结果，不是因果导数或通用敏感度。CPU核对检查计算后端一致性，不证明约束中心正确。激发温度不等于电子温度。\n\n"
        if zh
        else "Finite boundary/limited fits are retained, not interior successes. SD uses ddof=1, not mean-error bars or confidence intervals; changes within 1e-6 K are numerical ties. Statistics describe this synthetic stress set, not population probabilities or experimental accuracy. Joint objectives condition on different external centers: do not rank calibration truth or model probabilities by those costs. Spectrum/constraint/joint costs are separate CSV columns. Paired parameter shifts are nonlinear fit comparisons, not causal derivatives or universal sensitivities. CPU checks test backend consistency, not center correctness. Excitation temperature is not electron temperature.\n\n"
    )
    text += "\n\n".join(f"![{n}]({n}.png)" for n in FIGURES)
    text += "\n\nCSV: [fits](all-case-fits.csv), [point statistics](point-statistics.csv), [paired shifts](paired-shifts.csv), [costs](objective-components.csv). [JSON](center-offset-summary.json). Reporting: 0 scientific calls, 0 NPZ decodes.\n"
    (root / f"results.{lang}.md").write_text(text, encoding="utf-8")


def render(directory: str | Path, output: str | Path) -> Path:
    raw = Path(directory).absolute()
    no_links(raw)
    source = raw.resolve()
    state = study.inspect(source)
    if not state["status"].startswith(("completed", "failed", "preparation_failed")):
        raise ValueError("terminal campaign required before rendering")
    spec, saved = read_json(source / study.INPUTS), read_json(source / study.RESULT)
    parent.check_seal(saved)
    parent.check_sources(spec["source_bindings"])
    if saved["status"] != state["status"] or saved["counters"] != {
        k: state[k] for k in study.COUNTERS
    }:
        raise ValueError("campaign result/state mismatch")
    data = summarize_saved(saved)
    root = Path(output).absolute()
    no_links(root)
    root = root.resolve()
    safe_output(root, [source, *(Path(p) for p in spec["protected_paths"])])
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / "center-offset-summary.json", data)
    for name, rows in (
        ("all-case-fits", data["fits"]),
        ("point-statistics", group_rows(data)),
        ("paired-shifts", data["pairs"]),
        ("objective-components", data["costs"]),
    ):
        support.write_csv(root / (name + ".csv"), rows or [dict(status="no_rows")])
    figures(root, data)
    for lang in ("zh", "en"):
        markdown(root, data, lang)
    sources = merge_sources(
        [
            *spec["source_bindings"],
            pin(source / study.STATE),
            *(pin(source / n) for n in state["output_hashes"]),
            pin(Path(__file__)),
            pin(Path(support.__file__)),
            pin(Path(parameter_support.__file__)),
            pin(Path(__file__).resolve().parents[3] / "workflows/render_response_center_sweep.py"),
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
