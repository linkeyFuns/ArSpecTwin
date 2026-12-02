"""Saved-scalar noisy robustness summaries and bilingual scientific figures."""

# ruff: noqa: E501 -- Literal bilingual templates follow the existing report style.

from __future__ import annotations

import csv
import html
import json
from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.infer import m1_saved_mean_robustness as study
from arspectwin.infer.m1_velocity_noise_run import MODES
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m1_scenario_pipeline import clean

MANIFEST = "robustness-report.manifest.json"
FIGURES = ("recovery-scatter", "model-costs", "bias-and-dispersion")
COLORS = ("#cf6b2e", "#244f83")


def statistics(values: list[float]) -> dict[str, Any]:
    x = np.asarray(values, dtype=float)
    return dict(
        finite_count=len(values),
        bias=float(np.mean(x)) if x.size else None,
        sample_sd=float(np.std(x, ddof=1)) if x.size > 1 else None,
        rmse=float(np.sqrt(np.mean(x**2))) if x.size else None,
        max_abs=float(np.max(np.abs(x))) if x.size else None,
    )


def summarize_saved(saved: dict[str, Any]) -> dict[str, Any]:
    """All declared denominators retained; finite limits remain diagnostics, not successes."""
    groups, fits, pairs = [], [], saved["paired_summary"]["pairs"]
    for point in saved["points"]:
        p = point["point_index"]
        truth = point["parameters_velocity_SI"]
        for mode in MODES:
            slots = [s for s in saved["slots"] if s["point_index"] == p and s["mode"] == mode]
            temperature_errors, velocity_errors = [], []
            for slot in slots:
                estimate = slot["parameters_SI"]
                finite = estimate is not None and bool(np.isfinite(estimate).all())
                te = float(estimate[0] - truth[0]) if finite else None
                ve = (
                    float(estimate[2] - truth[2])
                    if finite and mode == "constant_velocity"
                    else None
                )
                if te is not None:
                    temperature_errors.append(te)
                if ve is not None:
                    velocity_errors.append(ve)
                fits.append(
                    dict(
                        point_index=p,
                        source_temperature_K=truth[0],
                        source_velocity_sigma_m_s=truth[2],
                        draw_index=slot["draw_index"],
                        mode=mode,
                        status=slot["status"],
                        temperature_estimate_K=estimate[0] if finite else None,
                        temperature_error_K=te,
                        fitted_width_SI=estimate[2] if finite else None,
                        fitted_width_unit="m/s" if mode == "constant_velocity" else "m",
                        velocity_error_m_s=ve,
                        velocity_relative_error=ve / truth[2] if ve is not None else None,
                        endpoint_CPU_selected=slot["endpoint_CPU_selected"],
                        endpoint_CPU_status=slot["endpoint_CPU_status"],
                    )
                )
            selected = [s for s in slots if s["endpoint_CPU_selected"]]
            groups.append(
                dict(
                    point_index=p,
                    source_temperature_K=truth[0],
                    source_velocity_sigma_m_s=truth[2],
                    mode=mode,
                    declared_branches=len(slots),
                    status_counts=dict(Counter(s["status"] for s in slots)),
                    interior_converged=sum(s["status"] == "converged" for s in slots),
                    selected_CPU_endpoints=len(selected),
                    passed_selected_CPU_endpoints=sum(
                        s["endpoint_CPU_status"] == "within_tolerance" for s in selected
                    ),
                    temperature_error_K=statistics(temperature_errors),
                    velocity_error_m_s=statistics(velocity_errors)
                    if mode == "constant_velocity"
                    else None,
                )
            )
    signs = []
    for point in saved["points"]:
        selected_pairs = [r for r in pairs if r["job_key"] == f"point-{point['point_index']:03d}"]
        finite_pairs = [
            r
            for r in selected_pairs
            if r["wavelength_minus_velocity_chi_square"] is not None
            and np.isfinite(r["wavelength_minus_velocity_chi_square"])
        ]
        negative = sum(r["wavelength_minus_velocity_chi_square"] < 0 for r in finite_pairs)
        signs.append(
            dict(
                point_index=point["point_index"],
                declared_pairs=len(selected_pairs),
                finite_pairs=len(finite_pairs),
                both_interior_converged=sum(
                    r["wavelength_status"] == r["velocity_status"] == "converged"
                    for r in selected_pairs
                ),
                negative_pairs=negative,
                positive_pairs=sum(
                    r["wavelength_minus_velocity_chi_square"] > 0 for r in finite_pairs
                ),
                zero_pairs=sum(
                    r["wavelength_minus_velocity_chi_square"] == 0 for r in finite_pairs
                ),
                negative_fraction_of_finite_pairs=negative / len(finite_pairs)
                if finite_pairs
                else None,
            )
        )
    return dict(
        study_id=saved["study_id"],
        status=saved["status"],
        points=saved["points"],
        declared_observations=len(saved["observations"]),
        ready_observations=sum(o["status"] == "ready" for o in saved["observations"]),
        observation_status_counts=dict(Counter(o["status"] for o in saved["observations"])),
        declared_branches=len(saved["slots"]),
        branch_status_counts=dict(Counter(s["status"] for s in saved["slots"])),
        counters=saved["counters"],
        budget=saved["budget"],
        groups=groups,
        fits=fits,
        pairs=pairs,
        cost_signs=signs,
        summary_array_decodes=0,
        scientific_evaluations=0,
        finite_estimates_include_limits_as_diagnostics=True,
        statistical_policy="descriptive_mean_sample_sd_ddof1_rmse_no_CI_or_model_probability",
        fixed_weights_are_oracle_development_weights=True,
        confidence_interval_computed=False,
        model_probability_computed=False,
        global_minimum_guaranteed=False,
    )


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {k: clean(v) if not isinstance(v, dict) else str(v) for k, v in row.items()}
            )


def figures(root: Path, data: dict[str, Any]) -> None:
    middle_draw = (data["declared_observations"] / len(data["points"]) - 1) / 2
    labels = [
        f"{p['parameters_velocity_SI'][0]:.0f} K\n{p['parameters_velocity_SI'][2]:.0f} m/s"
        for p in data["points"]
    ]
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

    def finish(fig: Any, axes: Any, name: str) -> None:
        for ax in np.asarray(axes, dtype=object).ravel():
            ax.set_xticks(range(len(labels)), labels)
            ax.grid(axis="y", color="#d8e0e9", alpha=0.7)
            ax.axhline(0, color="#617387", linewidth=0.8)
        fig.savefig(root / f"{name}.png", dpi=160)
        fig.savefig(root / f"{name}.svg")
        plt.close(fig)

    fig, ax = plt.subplots(2, 1, figsize=(11, 8), layout="constrained")
    for m, color in zip(MODES, COLORS, strict=True):
        rows = [r for r in data["fits"] if r["mode"] == m and r["temperature_error_K"] is not None]
        x = [
            r["point_index"]
            + (r["draw_index"] - middle_draw) * 0.023
            + (-0.13 if m == MODES[0] else 0.13)
            for r in rows
        ]
        ax[0].scatter(
            x, [r["temperature_error_K"] for r in rows], s=28, alpha=0.8, color=color, label=m
        )
        if m == "constant_velocity":
            ax[1].scatter(
                x,
                [100 * r["velocity_relative_error"] for r in rows],
                s=28,
                alpha=0.8,
                color=color,
                label=m,
            )
    ax[0].set_ylabel("Excitation-temperature error / K")
    ax[1].set_ylabel("Velocity-sigma relative error / %")
    ax[0].legend(fontsize=9)
    ax[0].set_title("New noisy replicates; finite estimates retained with statuses in CSV")
    finish(fig, ax, FIGURES[0])

    fig, ax1 = plt.subplots(figsize=(11, 4.6), layout="constrained")
    for sign, color in ((True, COLORS[0]), (False, COLORS[1])):
        rows = [
            r
            for r in data["pairs"]
            if r["wavelength_minus_velocity_chi_square"] is not None
            and (r["wavelength_minus_velocity_chi_square"] < 0) == sign
        ]
        ax1.scatter(
            [
                int(r["job_key"].removeprefix("point-")) + (r["draw_index"] - middle_draw) * 0.045
                for r in rows
            ],
            [r["wavelength_minus_velocity_chi_square"] for r in rows],
            color=color,
            s=30,
            label="Negative cost difference" if sign else "Nonnegative cost difference",
        )
    ax1.set_ylabel(r"$\chi^2_{\mathrm{wavelength}} - \chi^2_{\mathrm{velocity}}$")
    ax1.set_title("Same observation, mask and weights in both models; not a model probability")
    ax1.legend(fontsize=9)
    finish(fig, [ax1], FIGURES[1])

    fig, ax = plt.subplots(2, 1, figsize=(11, 8), layout="constrained")
    for m, color in zip(MODES, COLORS, strict=True):
        rows = [g for g in data["groups"] if g["mode"] == m]
        x = [g["point_index"] + (-0.12 if m == MODES[0] else 0.12) for g in rows]
        ax[0].errorbar(
            x,
            [
                g["temperature_error_K"]["bias"]
                if g["temperature_error_K"]["bias"] is not None
                else np.nan
                for g in rows
            ],
            yerr=[g["temperature_error_K"]["sample_sd"] or 0 for g in rows],
            fmt="o",
            capsize=3,
            color=color,
            label=m,
        )
        if m == "constant_velocity":
            ax[1].errorbar(
                x,
                [
                    g["velocity_error_m_s"]["bias"]
                    if g["velocity_error_m_s"]["bias"] is not None
                    else np.nan
                    for g in rows
                ],
                yerr=[g["velocity_error_m_s"]["sample_sd"] or 0 for g in rows],
                fmt="o",
                capsize=3,
                color=color,
            )
    ax[0].set_ylabel("Temperature-error mean ± sample SD / K")
    ax[1].set_ylabel("Velocity-error mean ± sample SD / m/s")
    ax[0].set_title(
        "Descriptive dispersion across finite estimates; bars are not confidence intervals"
    )
    ax[0].legend(fontsize=9)
    finish(fig, ax, FIGURES[2])


def render(directory: str | Path, output: str | Path) -> Path:
    source = Path(directory).absolute()
    no_links(source)
    source = source.resolve()
    state = study.inspect(source)
    if state["status"] not in {"completed", "completed_with_retained_blocks_or_limits", "failed"}:
        raise ValueError("terminal saved study required")
    spec = read_json(source / study.INPUTS)
    study.check_sources(spec["source_bindings"])
    saved = read_json(source / study.RESULT)
    if saved["status"] != state["status"] or saved["counters"] != {
        k: state[k] for k in study.COUNTERS
    }:
        raise ValueError("saved result and terminal counters differ")
    raw = Path(output).absolute()
    no_links(raw)
    root = raw.resolve()
    safe_output(root, [source, Path(spec["config"]["source_batch_directory"])])
    data = summarize_saved(saved)
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / "robustness-summary.json", data)
    flat_groups = []
    for g in data["groups"]:
        row = {k: v for k, v in g.items() if k not in {"temperature_error_K", "velocity_error_m_s"}}
        for key in ("temperature_error_K", "velocity_error_m_s"):
            row.update({key + "_" + k: v for k, v in (g[key] or {}).items()})
        flat_groups.append(row)
    for name, rows in (
        ("point-model-summary.csv", flat_groups),
        ("replicate-results.csv", data["fits"]),
        ("paired-costs.csv", data["pairs"]),
        ("cost-signs.csv", data["cost_signs"]),
    ):
        write_csv(root / name, rows)
    figures(root, data)
    for lang in ("zh", "en"):
        title = (
            "保存均值的含噪反演稳健性"
            if lang == "zh"
            else "Noisy recovery robustness from saved means"
        )
        repeats = spec["config"]["replicates_per_point"]
        note = (
            "固定已保存CPU无噪声均值、曝光、原生网格、权重和掩膜；只新增噪声抽样与双模型反演。"
            f"每点{repeats}次新抽样，旧off结果只是参考，不加入新计数。合成误差不是实验准确度；"
            "样本标准差使用ddof=1，不是置信区间。固定权重来自已知模拟均值，是开发用oracle权重。"
            "T_exc不是T_e，速度标准差不是平均流速或直接的气体温度。代价差变号频率不是模型概率。"
            if lang == "zh"
            else "Fixed saved CPU noise-off means, exposures, native geometry, weights and masks; only new noise and paired recovery. "
            f"{repeats} new draws per point; old off estimates are reference only. Synthetic errors are not experimental accuracy. "
            "Sample SD uses ddof=1, not a confidence interval. Saved expectation-based weights are development oracle weights. "
            "T_exc is not T_e; velocity sigma is not mean flow or directly gas temperature. Cost-sign frequency is not model probability."
        )
        cpu = sum(g["passed_selected_CPU_endpoints"] for g in data["groups"])
        selected = sum(g["selected_CPU_endpoints"] for g in data["groups"])
        totals = (
            f"观测就绪 {data['ready_observations']}/{data['declared_observations']}；"
            f"模型分支 {data['declared_branches']}；预选含噪CPU终点通过 {cpu}/{selected}。"
            if lang == "zh"
            else f"Observations {data['ready_observations']}/{data['declared_observations']}; branches {data['declared_branches']}; selected noisy CPU passes {cpu}/{selected}."
        )
        headers = [
            "Point",
            "T_exc / K",
            "sigma_v / m/s",
            "Mode",
            "Finite / declared",
            "T bias / K",
            "T sample SD / K",
            "Negative / finite pairs",
        ]
        if lang == "zh":
            headers = [
                "源点",
                "源激发温度 / K",
                "源速度标准差 / m/s",
                "模型",
                "有限估计 / 声明分支",
                "温度偏差 / K",
                "温度样本标准差 / K",
                "负代价差 / 有限配对",
            ]
        table_rows: list[list[str]] = []

        def fmt(value: Any) -> str:
            return "—" if value is None else f"{value:.3f}"

        for g in data["groups"]:
            sign = data["cost_signs"][g["point_index"]]
            table_rows.append(
                [
                    str(g["point_index"]),
                    str(g["source_temperature_K"]),
                    str(g["source_velocity_sigma_m_s"]),
                    g["mode"],
                    f"{g['temperature_error_K']['finite_count']}/{g['declared_branches']}",
                    fmt(g["temperature_error_K"]["bias"]),
                    fmt(g["temperature_error_K"]["sample_sd"]),
                    f"{sign['negative_pairs']}/{sign['finite_pairs']}",
                ]
            )
        table_md = "| " + " | ".join(headers) + " |\n|" + "|".join("---" for _ in headers) + "|\n"
        table_md += "\n".join("| " + " | ".join(row) + " |" for row in table_rows)
        markdown = f"# {title}\n\n{note}\n\n{totals}\n\n{table_md}\n\n"
        markdown += "\n\n".join(f"![{name}]({name}.png)" for name in FIGURES)
        markdown += "\n\n```json\n" + json.dumps(data["counters"], indent=2) + "\n```\n"
        (root / f"results.{lang}.md").write_text(markdown, encoding="utf-8")
        table_html = (
            "<table><tr>" + "".join(f"<th>{html.escape(h)}</th>" for h in headers) + "</tr>"
        )
        table_html += (
            "".join(
                "<tr>" + "".join(f"<td>{html.escape(v)}</td>" for v in row) + "</tr>"
                for row in table_rows
            )
            + "</table>"
        )
        page = (
            f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>ArSpecTwin · {title}</title><style>body{{font:15px/1.7 system-ui;color:#26313d;background:#f3f6fa}}"
            "main{max-width:1200px;margin:30px auto;padding:24px;background:white}img{width:100%;height:auto}"
            "table{border-collapse:collapse;width:100%;font-size:12px}td,th{padding:8px;border-bottom:1px solid #d8e0e9;text-align:left}"
            "a{color:#244f83}.scroll{overflow-x:auto}</style><main>"
            f"<h1>{title}</h1><p>{html.escape(note)}</p><p>{totals}</p><div class=scroll>{table_html}</div>"
            + "".join(
                f'<h2>{name}</h2><img src="{name}.png" alt="{name}"><a href="{name}.svg">SVG</a>'
                for name in FIGURES
            )
            + '<p><a href="point-model-summary.csv">Point/model CSV</a> · <a href="replicate-results.csv">Replicate CSV</a> · '
            '<a href="paired-costs.csv">Paired costs CSV</a> · <a href="cost-signs.csv">Cost signs CSV</a> · '
            '<a href="robustness-summary.json">JSON</a></p></main></html>'
        )
        (root / f"index.{lang}.html").write_text(page, encoding="utf-8")
    workspace = Path(__file__).resolve().parents[3]
    sources = merge_sources(
        [
            *spec["source_bindings"],
            pin(source / study.STATE),
            *(pin(source / name) for name in state["output_hashes"]),
            pin(Path(__file__)),
            pin(workspace / "workflows/render_saved_mean_robustness.py"),
        ]
    )
    study.check_sources(sources)
    manifest = dict(
        directory=str(root),
        source_directory=str(source),
        source_bindings=sources,
        scientific_evaluations=0,
        array_decodes=0,
        status="rendered_pending_visual_review",
        output_hashes={p.name: pin(p)["sha256"] for p in sorted(root.iterdir()) if p.is_file()},
    )
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / MANIFEST, manifest)
    inspect_report(root)
    return root


def inspect_report(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    result = read_json(root / MANIFEST)
    if result["directory"] != str(root) or result["content_sha256"] != digest(
        {k: v for k, v in result.items() if k != "content_sha256"}
    ):
        raise ValueError("robustness report identity/manifest mismatch")
    actual = {}
    for path in root.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("unexpected report directory")
        if path.name != MANIFEST:
            actual[path.name] = pin(path)["sha256"]
    if actual != result["output_hashes"]:
        raise ValueError("robustness report inventory mismatch")
    study.check_sources(result["source_bindings"])
    return result
