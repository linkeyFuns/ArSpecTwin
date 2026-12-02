"""Saved-only figures and bilingual offline result navigation; no scientific calls."""

# ruff: noqa: E501 -- embedded bilingual Markdown/HTML templates retain readable literal rows.

from __future__ import annotations

import csv
import html
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json

COLORS = {"constant_wavelength": "#244f83", "constant_velocity": "#cf6b2e"}
LABELS = {"constant_wavelength": "Constant wavelength", "constant_velocity": "Constant velocity"}


def _save(fig: Any, root: Path, name: str) -> None:
    for suffix in ("png", "svg"):
        fig.savefig(root / f"{name}.{suffix}", dpi=160, facecolor="white")
    plt.close(fig)


def _number(value: Any) -> str:
    return (
        "—"
        if value is None
        else f"{value:.6g}"
        if isinstance(value, (int, float))
        else html.escape(str(value))
    )


def render_pipeline(root: Path) -> None:
    """Read a frozen rendering snapshot, exact native arrays and source identities only."""
    target = root / "review"
    if target.exists():
        raise FileExistsError("independent pipeline review output required; no overwrite")
    sources = [
        pin(root / name)
        for name in (
            "scenario-pipeline.inputs.json",
            "render-snapshot.json",
            "scenario-pipeline.npz",
        )
    ]
    check_sources(sources)
    spec, result = (
        read_json(root / "scenario-pipeline.inputs.json"),
        read_json(root / "render-snapshot.json"),
    )
    cfg = spec["config"]
    observations, slots = result["observations"], result["slots"]
    with np.load(root / "scenario-pipeline.npz", allow_pickle=False) as saved:
        arrays = {
            key: saved[key].copy()
            for key in (
                "pixel_centers_m",
                "pixel_edges_m",
                "observed_counts",
                "usable_mask",
                "fitted_counts",
                "weighted_residuals",
            )
        }
    from arspectwin.infer import m1_observation_task as task
    from arspectwin.instrument import load_general_spectrometer_config

    original = read_json(Path(spec["context"]["task_directory"]) / task.SPEC)
    medium = load_general_spectrometer_config(
        original["request"]["instrument_config"]
    ).model.wavelength_medium.value
    x, edges = arrays["pixel_centers_m"] * 1e9, arrays["pixel_edges_m"] * 1e9
    points = [g["point_index"] for g in result["generation_rows"]]
    target.mkdir(exist_ok=False)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    xlabel = f"{medium.capitalize()} wavelength / nm"
    fig, axes = plt.subplots(len(points), 2, figsize=(12.8, 3.2 * len(points)), squeeze=False)
    for ri, point in enumerate(points):
        record = next(r for r in observations if r["point_index"] == point and r["draw_index"] == 0)
        i = record["observation_index"]
        for ci, ax in enumerate(axes[ri]):
            ax.stairs(arrays["observed_counts"][i], edges, color="#26313d", lw=1)
            ax.set(
                xlabel=xlabel,
                ylabel="Native pixel counts",
                xlim=(edges[0], edges[-1]) if ci == 0 else (810.2, 812.8),
                title=f"point-{point:03d} / off / {_number(record['exposure_s'])} s / {record['status']}",
            )
            ax.grid(alpha=0.18)
            if record["status"] != "ready":
                ax.text(
                    0.5,
                    0.5,
                    "Blocked source retained; no fabricated curve",
                    transform=ax.transAxes,
                    ha="center",
                )
    fig.suptitle("New-scenario pipeline: saved ideal spectra and native-pixel detail", y=0.99)
    fig.tight_layout(rect=(0, 0.045, 1, 0.945))
    fig.text(
        0.5,
        0.015,
        "Nominal fixed instrument; pixel-integrated counts, not continuous intrinsic profiles.",
        ha="center",
        fontsize=9,
    )
    _save(fig, target, "native-spectra")

    fig, axes = plt.subplots(len(points), 2, figsize=(12.8, 3.3 * len(points)), squeeze=False)
    for ri, point in enumerate(points):
        candidates = [
            r for r in observations if r["point_index"] == point and r["status"] == "ready"
        ]
        record = next(
            (r for r in candidates if r["noise_mode"] != "off"),
            candidates[0] if candidates else None,
        )
        ax, residual = axes[ri]
        if record is None:
            for panel in (ax, residual):
                panel.text(
                    0.5,
                    0.5,
                    "No ready observation; declared slots retained",
                    transform=panel.transAxes,
                    ha="center",
                )
            continue
        i = record["observation_index"]
        ax.stairs(
            arrays["observed_counts"][i], edges, color="#26313d", label="Saved observation", lw=1.5
        )
        for si, slot in enumerate(slots):
            if slot["observation_index"] == i:
                mode = slot["mode"]
                ax.stairs(
                    arrays["fitted_counts"][si],
                    edges,
                    color=COLORS[mode],
                    label=LABELS[mode],
                    lw=1,
                    ls="--" if mode == "constant_velocity" else "-",
                )
                values = np.where(
                    arrays["usable_mask"][i], arrays["weighted_residuals"][si], np.nan
                )
                residual.plot(x, values, color=COLORS[mode], label=LABELS[mode], lw=0.6, alpha=0.8)
        ax.set(
            xlabel=xlabel,
            ylabel="Native pixel counts",
            xlim=(810.2, 812.8),
            title=f"point-{point:03d} / draw {record['draw_index']} / {record['exposure_s']:g} s",
        )
        residual.set(
            xlabel=xlabel,
            ylabel="(fit - observation) / saved sigma",
            xlim=tuple(v * 1e9 for v in spec["context"]["fit_wavelength_bounds_m"]),
            title="Same saved weights and mask",
        )
        residual.axhline(0, color="#808991", lw=0.6)
        for panel in (ax, residual):
            panel.grid(alpha=0.18)
            panel.legend(fontsize=8, loc="upper left")
    fig.suptitle("New-scenario pipeline: paired native fits and saved weighted residuals", y=0.99)
    fig.tight_layout(rect=(0, 0.045, 1, 0.945))
    fig.text(
        0.5,
        0.015,
        "Local WLS; fixed nominal ILSF. Generation truth is used only after all fits return.",
        ha="center",
        fontsize=9,
    )
    _save(fig, target, "paired-fits")

    fig, axes = plt.subplots(2, 2, figsize=(12.8, 7.8))
    positions = np.arange(len(observations))
    labels = [f"{r['point_index']}/{r['draw_index']}\n{r['noise_mode']}" for r in observations]
    deltas = [
        p["wavelength_minus_velocity_chi_square"]
        if p["wavelength_minus_velocity_chi_square"] is not None
        else np.nan
        for p in result["summary"]["pairs"]
    ]
    axes[0, 0].bar(positions, deltas, width=0.58, color="#406681")
    axes[0, 0].set(
        title="Same-observation cost difference",
        ylabel="chi-square(wavelength) - chi-square(velocity)",
    )
    truth = {g["point_index"]: g["parameters_velocity_SI"] for g in result["generation_rows"]}
    axes[0, 1].scatter(
        positions,
        [truth[r["point_index"]][2] for r in observations],
        marker="x",
        color="#26313d",
        label="Declared source",
        s=40,
    )
    for slot in slots:
        estimate, score = slot["parameters_SI"], slot.get("synthetic_score")
        if estimate is None:
            continue
        i, mode = slot["observation_index"], slot["mode"]
        if mode == "constant_velocity":
            axes[0, 1].scatter(
                i,
                estimate[2],
                color=COLORS[mode],
                s=34,
                label="Recovered sigma" if i == 0 else None,
            )
        if score is not None:
            offset = -0.12 if mode == "constant_wavelength" else 0.12
            for ax, j, scale in ((axes[1, 0], 0, 1), (axes[1, 1], 2, 1e12)):
                ax.scatter(
                    i + offset,
                    score["common_absolute_errors_SI"][j] * scale,
                    color=COLORS[mode],
                    s=30,
                    label=LABELS[mode] if i == 0 else None,
                )
    axes[0, 1].set(
        title="Matched-law velocity recovery", ylabel="Line-of-sight velocity sigma / m s$^{-1}$"
    )
    axes[1, 0].set(
        title="Post-fit excitation-temperature error", ylabel="Estimated - declared source / K"
    )
    pivot = cfg["display_pivot_wavelength_m"] * 1e9
    axes[1, 1].set(
        title=f"Post-fit equivalent width error at {pivot:g} nm",
        ylabel="Equivalent wavelength sigma error / pm",
    )
    for ax in axes.flat:
        ax.set_xticks(positions, labels, fontsize=8)
        ax.grid(axis="y", alpha=0.18)
    for ax in (axes[0, 0], axes[1, 0], axes[1, 1]):
        ax.axhline(0, color="#808991", lw=0.7)
    for ax in (axes[0, 1], axes[1, 0], axes[1, 1]):
        handles, _ = ax.get_legend_handles_labels()
        if handles:
            ax.legend(fontsize=8)
    fig.suptitle("New-scenario pipeline: ideal and noisy recovery kept separate", y=0.99)
    fig.tight_layout(rect=(0, 0.065, 1, 0.945))
    fig.text(
        0.5,
        0.02,
        "No confidence intervals or model probabilities. Excitation temperature is not electron temperature.",
        ha="center",
        fontsize=9,
    )
    _save(fig, target, "recovery-diagnostics")

    with (root / "planning.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "point_index",
                "policy_id",
                "selected_for_execution",
                "status",
                "minimum_exposure_s",
                "maximum_exposure_s",
                "selected_exposure_s",
                "error",
            ],
        )
        writer.writeheader()
        for row in result["plans"]:
            plan = row["plan"] or {}
            writer.writerow(
                {
                    **{
                        k: row[k]
                        for k in (
                            "point_index",
                            "policy_id",
                            "selected_for_execution",
                            "status",
                            "error",
                        )
                    },
                    **{
                        k: plan.get(k)
                        for k in ("minimum_exposure_s", "maximum_exposure_s", "selected_exposure_s")
                    },
                }
            )
    for lang in ("zh", "en"):
        _write_navigation(target, root, spec, result, lang)
    check_sources(sources)
    (target / "render-receipt.json").write_bytes(
        canonical(
            dict(
                status="rendered_pending_manual_layout_review",
                source_bindings=sources,
                outputs=[pin(p) for p in sorted(target.iterdir()) if p.is_file()],
                scientific_evaluations=0,
                native_steps_use_original_edges=True,
                external_physical_data_added=False,
            )
        )
    )


def _write_navigation(
    target: Path, root: Path, spec: dict[str, Any], result: dict[str, Any], lang: str
) -> None:
    zh = lang == "zh"
    title = "新场景模拟—反演结果" if zh else "New-scenario simulation and recovery"
    caveat = (
        "M1合成开发场景、名义固定仪器。激发温度不是电子温度，视线速度标准差不是平均流速。局部拟合，不计算置信区间；含噪组仅两次抽样时只能作描述分析。"
        if zh
        else "M1 synthetic development with a fixed nominal instrument. Excitation temperature is not electron temperature; velocity sigma is not mean flow. Local fits, no confidence intervals; two noisy draws are descriptive only."
    )
    plans = "\n".join(
        f"|{r['point_index']}|{r['policy_id']}|{r['status']}|{_number((r['plan'] or {}).get('selected_exposure_s'))}|{r['selected_for_execution']}|"
        for r in result["plans"]
    )
    branches = "\n".join(
        f"|{s['job_key']}/{s['draw_index']}|{s['noise_mode']}|{s['mode']}|{s['status']}|{_number(s.get('chi_square'))}|{s['endpoint_CPU_status']}|"
        for s in result["slots"]
    )
    note = (
        "本页为保存报告快照，不运行计算、不实时核对哈希。最终执行状态和文件完整性请使用CLI的status命令检查；清单中的无解、失败、触边记录不得删除。"
        if zh
        else "This is a saved report snapshot: no computation or live hash checks. Use the CLI status command for final lifecycle/inventory verification; retain all infeasible, failed and bounded records."
    )
    markdown = (
        f"# {title}\n\n{spec['config']['pipeline_id']}\n\n{caveat}\n\n{note}\n\n"
        f"## {'曝光规划' if zh else 'Exposure planning'}\n\n|Point|Policy|Status|Selected s|Execution selected|\n|---|---|---|---:|---|\n{plans}\n\n"
        f"## {'双模型恢复' if zh else 'Paired recovery'}\n\n|Point/draw|Noise|Law|Status|Cost|CPU check|\n|---|---|---|---|---:|---|\n{branches}\n\n"
        "![Native spectra](native-spectra.png)\n\n![Paired fits](paired-fits.png)\n\n![Diagnostics](recovery-diagnostics.png)\n\n"
        "[SI parameters](../parameters-SI.csv) / [Starts](../attempts.csv) / [Paired costs](../paired-costs.csv) / "
        "[Planning](../planning.csv) / [Final manifest](../scenario-pipeline.manifest.json) / [State](../scenario-pipeline.state.json)\n"
    )
    (target / f"results.{lang}.md").write_text(markdown, encoding="utf-8")
    plan_rows = "".join(
        f"<tr><td>{r['point_index']}</td><td>{html.escape(r['policy_id'])}</td><td>{r['status']}</td><td>{_number((r['plan'] or {}).get('selected_exposure_s'))}</td><td>{r['selected_for_execution']}</td></tr>"
        for r in result["plans"]
    )
    parameter_rows = []
    for s in result["slots"]:
        p = s["parameters_SI"] or [None] * 6
        parameter_rows.append(
            f"<tr><td>{s['job_key']}/{s['draw_index']}</td><td>{s['noise_mode']}</td><td>{s['mode']}</td><td>{s['status']}</td>"
            + "".join(f"<td>{_number(v)}</td>" for v in p)
            + f"<td>{s['parameter_units_SI'][2]}</td><td>{s['endpoint_CPU_status']}</td></tr>"
        )
    navigation = (
        ["模拟谱", "规划状态", "恢复参数", "下载"]
        if zh
        else ["Spectra", "Plans", "Parameters", "Downloads"]
    )
    nav = " ".join(
        f'<a href="#{anchor}">{label}</a>'
        for anchor, label in zip(
            ("spectra", "plans", "parameters", "downloads"), navigation, strict=True
        )
    )
    downloads = " ".join(
        f'<a href="../{name}">{name}</a>'
        for name in (
            "parameters-SI.csv",
            "attempts.csv",
            "paired-costs.csv",
            "planning.csv",
            "scenario-pipeline.manifest.json",
            "scenario-pipeline.state.json",
            "scenario-pipeline.npz",
        )
    )
    count = len(result["observations"])
    counters = result["counters"]
    labels = (
        ["源点", "观测", "分支", "优化起点"]
        if zh
        else ["Source points", "Observations", "Branches", "Optimizer starts"]
    )
    metrics = "".join(
        f"<div>{label}<strong>{value}</strong></div>"
        for label, value in zip(
            labels,
            (
                len(result["generation_rows"]),
                count,
                len(result["slots"]),
                counters["optimizer_attempts"],
            ),
            strict=True,
        )
    )
    image_sections = "".join(
        f'<h3>{heading}</h3><img src="{name}.png" alt="{heading}"><p><a href="{name}.svg">SVG</a></p>'
        for name, heading in (
            ("native-spectra", "原生模拟谱 / Native spectra"),
            ("paired-fits", "双模型拟合与残差 / Paired fits and residuals"),
            ("recovery-diagnostics", "事后合成误差 / Post-fit synthetic errors"),
        )
    )
    page = f'''<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ArSpecTwin · {title}</title>
<style>body{{margin:0;background:#f3f6fa;color:#26313d;font:15px/1.6 system-ui,"Microsoft YaHei",sans-serif}}main{{max-width:1220px;margin:28px auto;padding:0 24px}}nav,section{{background:white;border:1px solid #d8e0e9;border-radius:6px;padding:20px;margin:18px 0}}nav{{background:#e8eff6;display:flex;gap:22px;flex-wrap:wrap}}a{{color:#244f83}}h1{{font-size:30px;margin-bottom:8px}}h2{{font-size:21px}}h3{{font-size:16px}}.metrics{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}.metrics div{{background:white;border:1px solid #d8e0e9;padding:16px}}strong{{display:block;font-size:28px}}img{{width:100%;height:auto}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}td,th{{padding:10px;border-bottom:1px solid #e4e9ef;text-align:left;white-space:nowrap}}th{{background:#edf2f8}}footer{{font-size:13px;color:#647382}}@media(max-width:650px){{.metrics{{grid-template-columns:repeat(2,1fr)}}}}</style>
<main><nav>{nav}<a href="index.{"en" if zh else "zh"}.html">{"English" if zh else "中文"}</a></nav>
<p>ArSpecTwin / M1 / CONFIG-DRIVEN PIPELINE</p><h1>{title}</h1><p>{html.escape(spec["config"]["pipeline_id"])} · {result["status"]}</p>
<p>{caveat}</p><div class="metrics">{metrics}</div><section id="plans"><h2>{navigation[1]}</h2><p>{html.escape(spec["config"]["execution_policy_id"])}：{"唯一执行策略；其他策略只规划，不创建观测。" if zh else "the only executed policy; other policies are planning-only controls."}</p>
<div class="scroll"><table><tr><th>Point</th><th>Policy</th><th>Status</th><th>Selected / s</th><th>Execution selected</th></tr>{plan_rows}</table></div></section>
<section id="spectra"><h2>{navigation[0]}</h2>{image_sections}</section><section id="parameters"><h2>{navigation[2]} · SI</h2><p>Width: constant_wavelength → m; constant_velocity → m s⁻¹. Background amplitude: W m⁻² sr⁻¹ m⁻¹. Slopes dimensionless.</p>
<div class="scroll"><table><tr><th>Point/draw</th><th>Noise</th><th>Law</th><th>Status</th><th>Texc / K</th><th>N / m⁻²</th><th>Width</th><th>Background</th><th>Response tilt</th><th>Background slope</th><th>Width unit</th><th>CPU check</th></tr>{"".join(parameter_rows)}</table></div></section>
<section id="downloads"><h2>{navigation[3]}</h2><p>{downloads}</p><p><a href="results.{lang}.md">Markdown</a></p></section><footer>{note}</footer></main></html>'''
    (target / f"index.{lang}.html").write_text(page, encoding="utf-8")
