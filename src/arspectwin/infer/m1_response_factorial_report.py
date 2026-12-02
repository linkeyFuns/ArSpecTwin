"""Seven saved cases: same-center precision and same-precision center contrasts."""

# ruff: noqa: E501 -- Bilingual report sentences and plot labels stay complete.

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from arspectwin.infer import m1_response_center_report as scalar
from arspectwin.infer import m1_response_constraint_report as finite
from arspectwin.infer import m1_response_factorial_completion as study
from arspectwin.infer import m1_response_precision_report as six
from arspectwin.infer import m1_saved_mean_robustness as parent
from arspectwin.infer import m1_saved_mean_robustness_report as support
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output

MANIFEST = "factorial-report.manifest.json"
FIGURES = (
    "aligned-precision-pairs",
    "seven-case-point-statistics",
    "center-precision-interactions",
)
NEW = "weak-aligned-reference"
TIE_K = scalar.TIE_K
COLORS = ("#cf6b2e", "#244f83", "#477a67")


def summarize_saved(spec: dict[str, Any], saved: dict[str, Any]) -> dict[str, Any]:
    old = six.summarize_saved(spec["saved_precision_spec"], spec["saved_precision_result"])
    old_ref = spec["saved_precision_result"]["reference_saved"]
    if (
        saved["points"] != old_ref["points"]
        or saved["baseline"] != old_ref["baseline"]
        or scalar.identities(saved["slots"]) != scalar.identities(old_ref["slots"])
    ):
        raise ValueError("unchanged seven-case cohort and unique observation identities required")
    # The old six-case summarizer already validates its complete paired inventory.
    config = spec["factorial_config"]
    new_constraint = saved["constraint"]
    if (
        new_constraint != spec["constraint"]
        or new_constraint["value"] != config["aligned_center"]
        or new_constraint["standard_deviation"] != config["weak_standard_deviation"]
    ):
        raise ValueError("saved new constraint differs from sealed declaration")
    desc = [d | dict(reused=True) for d in old["scenarios"]]
    if NEW in {d["scenario"] for d in desc}:
        raise ValueError("new comparison identity conflicts with saved case")
    desc.append(
        dict(
            scenario=NEW,
            center=new_constraint["value"],
            offset=0.0,
            standard_deviation=new_constraint["standard_deviation"],
            reused=False,
        )
    )
    aligned = next(d for d in desc if d["scenario"] == "aligned-reference")
    strong_sigma, weak_sigma = aligned["standard_deviation"], new_constraint["standard_deviation"]
    centers = sorted({d["center"] for d in desc if d["center"] is not None})
    if len(centers) != 3 or centers[1] != aligned["center"] or not strong_sigma < weak_sigma:
        raise ValueError("three centers with a common source-aligned middle center required")
    grid = {
        (d["center"], d["standard_deviation"]): d["scenario"]
        for d in desc
        if d["center"] is not None
    }
    if len(grid) != 6 or set(grid) != {(c, s) for c in centers for s in (strong_sigma, weak_sigma)}:
        raise ValueError("complete three-center by two-precision grid required")
    ordered = [next(d for d in desc if d["center"] is None)]
    ordered.extend(
        next(d for d in desc if d["scenario"] == grid[(c, s)])
        for c in centers
        for s in (strong_sigma, weak_sigma)
    )
    fits = [r | dict(reused=True) for r in old["fits"]]
    costs = [r | dict(reused=True) for r in old["costs"]]
    points = {p["point_index"]: p for p in saved["points"]}
    for slot in saved["slots"]:
        p = slot["parameters_SI"]
        valid = finite.finite_parameters(p)
        truth = points[slot["point_index"]]["parameters_velocity_SI"]
        meta = dict(
            scenario=NEW,
            center=new_constraint["value"],
            center_offset=0.0,
            standard_deviation=weak_sigma,
            reused=False,
            point_index=slot["point_index"],
            draw_index=slot["draw_index"],
            observation_index=slot["observation_index"],
        )
        fits.append(
            meta
            | dict(
                source_temperature_K=truth[0],
                source_velocity_sigma_m_s=truth[2],
                status=slot["status"],
                finite=valid,
                temperature_error_K=float(p[0] - truth[0]) if valid else None,
                velocity_error_m_s=float(p[2] - truth[2]) if valid else None,
                constraint_pull=float((p[4] - new_constraint["value"]) / weak_sigma)
                if valid
                else None,
                endpoint_CPU_selected=slot.get("endpoint_CPU_selected"),
                endpoint_CPU_status=slot.get("endpoint_CPU_status"),
                **{k: float(p[i]) if valid else None for i, k in enumerate(scalar.PARAMETERS)},
            )
        )
        objective = {
            k: slot.get(k)
            for k in ("spectrum_chi_square", "constraint_chi_square", "joint_chi_square")
        }
        if all(finite.finite_number(v) for v in objective.values()) and not np.isclose(
            objective["spectrum_chi_square"] + objective["constraint_chi_square"],
            objective["joint_chi_square"],
            rtol=1e-10,
            atol=1e-8,
        ):
            raise ValueError("saved objective decomposition mismatch")
        costs.append(meta | objective | dict(status=slot["status"]))
    cases, groups = [], []
    for d in ordered:
        rows = [r for r in fits if r["scenario"] == d["scenario"]]
        valid_rows = [r for r in rows if r["finite"]]
        cases.append(
            d
            | dict(
                declared_fits=len(rows),
                finite_fits=len(valid_rows),
                mean_absolute_T_error_K=float(
                    np.mean([abs(r["temperature_error_K"]) for r in valid_rows])
                )
                if valid_rows
                else None,
                mean_signed_T_error_K=float(np.mean([r["temperature_error_K"] for r in valid_rows]))
                if valid_rows
                else None,
                status_counts=dict(Counter(r["status"] for r in rows)),
            )
        )
        for point in saved["points"]:
            members = [r for r in rows if r["point_index"] == point["point_index"]]
            groups.append(
                d
                | dict(
                    point_index=point["point_index"],
                    source_temperature_K=point["parameters_velocity_SI"][0],
                    source_velocity_sigma_m_s=point["parameters_velocity_SI"][2],
                    declared_fits=len(members),
                    status_counts=dict(Counter(r["status"] for r in members)),
                    temperature_error_K=support.statistics(
                        [r["temperature_error_K"] for r in members if r["finite"]]
                    ),
                )
            )
    lookup = {(r["scenario"], r["observation_index"]): r for r in fits}
    contrasts = [("precision", grid[(c, weak_sigma)], grid[(c, strong_sigma)]) for c in centers]
    contrasts.extend(
        ("center", grid[(c, s)], grid[(centers[1], s)])
        for s in (strong_sigma, weak_sigma)
        for c in (centers[0], centers[2])
    )
    pairs, comparisons = [], []
    for kind, target, reference in contrasts:
        current = []
        for b in [r for r in fits if r["scenario"] == target]:
            a = lookup[(reference, b["observation_index"])]
            valid_pair = a["finite"] and b["finite"]
            row = dict(
                comparison_kind=kind,
                scenario=target,
                reference=reference,
                point_index=b["point_index"],
                draw_index=b["draw_index"],
                observation_index=b["observation_index"],
                target_status=b["status"],
                reference_status=a["status"],
                finite_pair=valid_pair,
                shift_temperature_K=b["temperature_K"] - a["temperature_K"] if valid_pair else None,
                absolute_T_error_change_K=abs(b["temperature_error_K"])
                - abs(a["temperature_error_K"])
                if valid_pair
                else None,
                shift_response_tilt=b["response_tilt"] - a["response_tilt"] if valid_pair else None,
                shift_continuum_slope=b["continuum_slope"] - a["continuum_slope"]
                if valid_pair
                else None,
            )
            pairs.append(row)
            current.append(row)
        valid_pairs = [p for p in current if p["finite_pair"]]
        differences = [p["absolute_T_error_change_K"] for p in valid_pairs]
        comparisons.append(
            dict(
                comparison_kind=kind,
                scenario=target,
                reference=reference,
                declared_pairs=len(current),
                finite_pairs=len(valid_pairs),
                mean_T_shift_K=float(np.mean([p["shift_temperature_K"] for p in valid_pairs]))
                if valid_pairs
                else None,
                mean_absolute_T_error_change_K=float(np.mean(differences)) if differences else None,
                lower_absolute_T_error=sum(v < -TIE_K for v in differences),
                higher_absolute_T_error=sum(v > TIE_K for v in differences),
                tied_absolute_T_error=sum(abs(v) <= TIE_K for v in differences),
            )
        )
    interactions, interaction_groups = [], []
    indices = [s["observation_index"] for s in saved["slots"]]
    for center in (centers[0], centers[2]):
        for index in indices:
            a, b, c, d = [
                lookup[(grid[(value, sigma)], index)]
                for value, sigma in (
                    (center, strong_sigma),
                    (centers[1], strong_sigma),
                    (center, weak_sigma),
                    (centers[1], weak_sigma),
                )
            ]
            valid_four = all(r["finite"] for r in (a, b, c, d))
            strong_shift = a["temperature_K"] - b["temperature_K"] if valid_four else None
            weak_shift = c["temperature_K"] - d["temperature_K"] if valid_four else None
            interactions.append(
                dict(
                    center=center,
                    aligned_center=centers[1],
                    point_index=a["point_index"],
                    draw_index=a["draw_index"],
                    observation_index=index,
                    finite_four_case_pair=valid_four,
                    strong_offset_status=a["status"],
                    strong_aligned_status=b["status"],
                    weak_offset_status=c["status"],
                    weak_aligned_status=d["status"],
                    strong_center_T_shift_K=strong_shift,
                    weak_center_T_shift_K=weak_shift,
                    interaction_T_K=weak_shift - strong_shift
                    if weak_shift is not None and strong_shift is not None
                    else None,
                )
            )
        for point in saved["points"]:
            rows = [
                r
                for r in interactions
                if r["center"] == center and r["point_index"] == point["point_index"]
            ]
            valid_rows = [r for r in rows if r["finite_four_case_pair"]]
            interaction_groups.append(
                dict(
                    center=center,
                    point_index=point["point_index"],
                    declared_pairs=len(rows),
                    finite_pairs=len(valid_rows),
                    **{
                        "mean_" + k: float(np.mean([r[k] for r in valid_rows]))
                        if valid_rows
                        else None
                        for k in (
                            "strong_center_T_shift_K",
                            "weak_center_T_shift_K",
                            "interaction_T_K",
                        )
                    },
                )
            )
    selected = [r for r in saved["slots"] if r["endpoint_CPU_selected"]]
    return dict(
        study_id=saved["study_id"],
        status=saved["status"],
        points=saved["points"],
        scenarios=ordered,
        centers=centers,
        strong_standard_deviation=strong_sigma,
        weak_standard_deviation=weak_sigma,
        fits=fits,
        groups=groups,
        cases=cases,
        pairs=pairs,
        comparisons=comparisons,
        costs=costs,
        interactions=interactions,
        interaction_groups=interaction_groups,
        observations_reused=len(indices),
        new_fit_slots=len(saved["slots"]),
        prior_fits_reused=len(old["fits"]),
        new_counters=saved["counters"],
        new_budget=saved["budget"],
        selected_CPU_endpoints=len(selected),
        passed_selected_CPU_endpoints=sum(
            r["endpoint_CPU_status"] == "within_tolerance" for r in selected
        ),
        new_status_counts=dict(Counter(r["status"] for r in saved["slots"])),
        new_noise_draws=0,
        new_source_generations=0,
        old_case_refits=0,
        confidence_interval_computed=False,
        model_probability_computed=False,
        absolute_error_tie_tolerance_K=TIE_K,
        interaction_definition="(biased weak T - aligned weak T) - (biased strong T - aligned strong T); finite paired contrast, not a derivative or accuracy percentage",
    )


def figures(root: Path, data: dict[str, Any]) -> None:
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

    def finish(fig: Any, name: str) -> None:
        fig.savefig(root / (name + ".png"), dpi=160)
        fig.savefig(root / (name + ".svg"))
        plt.close(fig)

    def title(p: dict[str, Any]) -> str:
        v = p["parameters_velocity_SI"]
        return f"P{p['point_index'] + 1}: T={v[0]:.0f} K, sigma_v={v[2]:.0f} m/s"

    lookup = {(r["scenario"], r["observation_index"]): r for r in data["fits"]}
    fig, axes = plt.subplots(2, 3, figsize=(12, 8), layout="constrained")
    for ax, p in zip(axes.flat, data["points"], strict=True):
        rows = [
            r for r in data["fits"] if r["scenario"] == NEW and r["point_index"] == p["point_index"]
        ]
        pairs = [(lookup[("aligned-reference", r["observation_index"])], r) for r in rows]
        valid = [(a, b) for a, b in pairs if a["finite"] and b["finite"]]
        x, y = (
            [a["temperature_error_K"] for a, b in valid],
            [b["temperature_error_K"] for a, b in valid],
        )
        ax.scatter(x, y, color=COLORS[1], s=33, label="finite pair (limits retained)")
        limited = [
            (a, b) for a, b in valid if a["status"] != "converged" or b["status"] != "converged"
        ]
        if limited:
            ax.scatter(
                [a["temperature_error_K"] for a, b in limited],
                [b["temperature_error_K"] for a, b in limited],
                s=75,
                facecolors="none",
                edgecolors="#b43c35",
                label="non-interior status",
            )
        if valid:
            lo, hi = min(x + y), max(x + y)
            padding = max(15, (hi - lo) * 0.08)
            ax.plot(
                [lo - padding, hi + padding],
                [lo - padding, hi + padding],
                "--",
                color="#8b939a",
                lw=1,
            )
        ax.set(
            title=title(p),
            xlabel="Aligned sigma_r=0.01 T error / K",
            ylabel="Aligned sigma_r=0.03 T error / K",
        )
        ax.grid(alpha=0.17)
    axes.flat[0].legend(fontsize=8, loc="best")
    fig.suptitle(
        "Source-aligned precision comparison | same saved observations; no confidence intervals",
        fontsize=12,
    )
    finish(fig, FIGURES[0])
    fig, axes = plt.subplots(2, 3, figsize=(14, 8), layout="constrained")
    groups = {(r["scenario"], r["point_index"]): r for r in data["groups"]}
    labels = [f"P{p['point_index'] + 1}" for p in data["points"]]
    positions = np.arange(len(labels))
    for row, sigma in enumerate(
        (data["strong_standard_deviation"], data["weak_standard_deviation"])
    ):
        for col, metric in enumerate(("bias", "sample_sd", "rmse")):
            ax = axes[row, col]
            for color, center in zip(COLORS, data["centers"], strict=True):
                case = next(
                    d["scenario"]
                    for d in data["scenarios"]
                    if d["center"] == center and d["standard_deviation"] == sigma
                )
                values = [
                    groups[(case, p["point_index"])]["temperature_error_K"][metric]
                    for p in data["points"]
                ]
                ax.plot(
                    positions,
                    [v if v is not None else np.nan for v in values],
                    "o-",
                    color=color,
                    label=f"center {center:.2f}",
                )
            baseline = [
                groups[("unconstrained", p["point_index"])]["temperature_error_K"][metric]
                for p in data["points"]
            ]
            ax.plot(
                positions,
                [v if v is not None else np.nan for v in baseline],
                "--",
                color="#7c858d",
                label="saved unconstrained",
            )
            ax.set(
                title=f"sigma_r={sigma:.2f} | {metric}",
                ylabel="Temperature error / K",
                xticks=positions,
                xticklabels=labels,
            )
            ax.grid(alpha=0.17)
            if metric != "bias":
                ax.set_ylim(bottom=0)
            else:
                ax.axhline(0, color="#8b939a", lw=0.8)
    axes[0, 0].legend(fontsize=9)
    fig.suptitle(
        "Seven saved cases | six source points, eight draws per point; SD(ddof=1), not a CI",
        fontsize=12,
    )
    finish(fig, FIGURES[1])
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    for col, center in enumerate((data["centers"][0], data["centers"][2])):
        rows = [
            r for r in data["interactions"] if r["center"] == center and r["finite_four_case_pair"]
        ]
        for key, color, label in (
            ("strong_center_T_shift_K", COLORS[0], "sigma_r=0.01"),
            ("weak_center_T_shift_K", COLORS[1], "sigma_r=0.03"),
        ):
            axes[0, col].scatter(
                [r["point_index"] + (r["draw_index"] - 3.5) * 0.025 for r in rows],
                [r[key] for r in rows],
                s=23,
                color=color,
                alpha=0.7,
                label=label,
            )
        axes[1, col].scatter(
            [r["point_index"] + (r["draw_index"] - 3.5) * 0.025 for r in rows],
            [r["interaction_T_K"] for r in rows],
            color=COLORS[2],
            s=23,
            alpha=0.65,
            label="finite four-case pair",
        )
        means = [
            r
            for r in data["interaction_groups"]
            if r["center"] == center and r["mean_interaction_T_K"] is not None
        ]
        axes[1, col].scatter(
            [r["point_index"] for r in means],
            [r["mean_interaction_T_K"] for r in means],
            marker="D",
            s=55,
            color="#16334d",
            label="point mean (not CI)",
        )
        for row in (0, 1):
            axes[row, col].set(
                xticks=positions,
                xticklabels=labels,
                title=f"Center {center:.2f} minus source-aligned {data['centers'][1]:.2f}",
                ylabel="Paired T shift / K" if row == 0 else "Weak minus strong center shift / K",
            )
            axes[row, col].axhline(0, color="#8b939a", lw=0.8)
            axes[row, col].grid(alpha=0.17)
            axes[row, col].legend(fontsize=8)
    fig.suptitle(
        "Center–precision interaction | paired finite contrasts; not accuracy scores or derivatives",
        fontsize=12,
    )
    finish(fig, FIGURES[2])


def markdown(root: Path, data: dict[str, Any], language: str) -> None:
    zh = language == "zh"
    title = (
        "响应中心×精度：七组配对结果" if zh else "Response center × precision: seven paired cases"
    )
    heading = (
        "情景 | 中心 | 标准差 | 本步复用 | 有限/声明 | 平均绝对T误差/K | 平均有符号T误差/K | 状态"
        if zh
        else "Case | Center | SD | Reused here | Finite/declared | Mean absolute T error/K | Mean signed T error/K | Status"
    )

    def show(v: Any) -> str:
        return "—" if v is None else f"{v:.3f}" if isinstance(v, float) else str(v)

    lines = [
        "# " + title,
        "",
        f"Study: {data['study_id']}; saved status: {data['status']}",
        "",
        (
            f"同一{data['observations_reused']}条保存合成观测，新增{data['new_fit_slots']}拟合，复用{data['prior_fits_reused']}拟合。七组不是七套独立观测；保留边界和失败。T指激发温度，不是电子温度。"
            if zh
            else f"Same {data['observations_reused']} saved synthetic observations; {data['new_fit_slots']} new fits and {data['prior_fits_reused']} reused fits. Seven cases are not seven independent cohorts. Limits/failures retained; T denotes excitation, not electron temperature."
        ),
        "",
        "| " + heading + " |",
        "|---|---:|---:|---|---:|---:|---:|---|",
    ]
    for r in data["cases"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    r["scenario"],
                    show(r["center"]),
                    show(r["standard_deviation"]),
                    str(r["reused"]),
                    f"{r['finite_fits']}/{r['declared_fits']}",
                    show(r["mean_absolute_T_error_K"]),
                    show(r["mean_signed_T_error_K"]),
                    str(r["status_counts"]),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## "
            + ("配对比较：目标减参考" if zh else "Paired comparisons: target minus reference"),
            "",
            "| Kind | Target | Reference | Finite/declared | Mean T shift/K | Mean absolute-error change/K | Lower/higher/tied error |",
            "|---|---|---|---:|---:|---:|---|",
        ]
    )
    for r in data["comparisons"]:
        lines.append(
            f"| {r['comparison_kind']} | {r['scenario']} | {r['reference']} | {r['finite_pairs']}/{r['declared_pairs']} | {show(r['mean_T_shift_K'])} | {show(r['mean_absolute_T_error_change_K'])} | {r['lower_absolute_T_error']}/{r['higher_absolute_T_error']}/{r['tied_absolute_T_error']} |"
        )
    lines.extend(
        [
            "",
            (
                "precision比较保持中心不变；center比较保持精度不变，并各自减同精度源对齐参考。交互项为(偏移弱−对齐弱)−(偏移强−对齐强)，是有限四组配对差，不是导数、精度提高率或总体概率。"
                if zh
                else "Precision comparisons fix the center. Center comparisons fix precision and subtract the aligned reference at that precision. Interaction is (biased weak−aligned weak)−(biased strong−aligned strong): a finite four-case paired difference, not a derivative, accuracy gain or population probability."
            ),
            "",
            (
                "中心与标准差均为声明的合成控制信息，非实测标定。相近谱代价或解除边界不证明准确；SD(ddof=1)、RMSE和均差仅作当前有限样本描述，不能替代实验精度或置信区间。中心效应可能与精度发生非线性交互，不保证弱约束更好，也不据此改变默认精度。"
                if zh
                else "Centers/SDs are declared synthetic control information, not measured calibration. Similar spectral costs or released bounds do not establish accuracy. SD(ddof=1), RMSE and mean shifts describe this finite sample, not experimental precision or confidence intervals. Nonlinear center/precision interaction is allowed; weaker is not presumed better and defaults are unchanged."
            ),
            "",
            f"New status counts: {data['new_status_counts']}; selected CPU endpoints passed {data['passed_selected_CPU_endpoints']}/{data['selected_CPU_endpoints']}. CPU checks compare numerical backends, not physical accuracy; other new endpoints are not independently propagated.",
            "",
            f"New actual counters: {data['new_counters']}. Original ceilings: {data['new_budget']}. New noise/source generation/old refits: 0/0/0.",
            "",
            "## " + ("保存图表" if zh else "Saved figures"),
            "",
        ]
    )
    for name in FIGURES:
        lines.extend([f"![{name}]({name}.png)", f"[SVG]({name}.svg)", ""])
    lines.extend(
        [
            "CSV: [fits](all-case-fits.csv), [point statistics](point-statistics.csv), [case summary](case-summary.csv), [pairs](paired-comparisons.csv), [comparison summary](comparison-summary.csv), [objectives](objective-components.csv), [interactions](center-precision-interactions.csv), [point interaction means](point-interactions.csv).",
            "",
            "[JSON](factorial-summary.json). Reporting: 0 scientific evaluations, 0 spectral array decodes; saved-scalar statistics only.",
        ]
    )
    (root / f"results.{language}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def render(directory: str | Path, output: str | Path) -> Path:
    raw = Path(directory).absolute()
    no_links(raw)
    source = raw.resolve()
    state = study.inspect(source)
    if not state["status"].startswith(("completed", "failed")):
        raise ValueError("terminal new-case execution required")
    spec, saved = read_json(source / study.INPUTS), read_json(source / study.RESULT)
    parent.check_seal(saved)
    parent.check_sources(spec["source_bindings"])
    if saved["status"] != state["status"] or saved["counters"] != {
        k: state[k] for k in study.COUNTERS
    }:
        raise ValueError("saved result/state mismatch")
    data = summarize_saved(spec, saved)
    raw_output = Path(output).absolute()
    no_links(raw_output)
    root = raw_output.resolve()
    safe_output(root, [source, *(Path(p) for p in spec["protected_paths"])])
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / "factorial-summary.json", data)
    point_rows = []
    for g in data["groups"]:
        point_rows.append(
            {k: v for k, v in g.items() if k != "temperature_error_K"}
            | {"temperature_" + k: v for k, v in g["temperature_error_K"].items()}
        )
    for name, rows in (
        ("all-case-fits", data["fits"]),
        ("point-statistics", point_rows),
        ("case-summary", data["cases"]),
        ("paired-comparisons", data["pairs"]),
        ("comparison-summary", data["comparisons"]),
        ("objective-components", data["costs"]),
        ("center-precision-interactions", data["interactions"]),
        ("point-interactions", data["interaction_groups"]),
    ):
        support.write_csv(root / (name + ".csv"), rows)
    figures(root, data)
    for language in ("zh", "en"):
        markdown(root, data, language)
    sources = merge_sources(
        [
            *spec["source_bindings"],
            pin(source / study.STATE),
            *(pin(source / n) for n in state["output_hashes"]),
            pin(Path(__file__)),
            *(pin(Path(str(module.__file__))) for module in (scalar, finite, six, support)),
            pin(
                Path(__file__).resolve().parents[3]
                / "workflows/render_response_factorial_completion.py"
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
    for path in root.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("unexpected report subdirectory")
        if path.name != MANIFEST:
            actual[path.name] = pin(path)["sha256"]
    if manifest["directory"] != str(root) or actual != manifest["output_hashes"]:
        raise ValueError("report identity/inventory mismatch")
    parent.check_sources(manifest["source_bindings"])
    return manifest
