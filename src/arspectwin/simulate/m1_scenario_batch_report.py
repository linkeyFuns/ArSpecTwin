"""Saved-only temperature/velocity-width comparisons outside sealed batch outputs."""

# ruff: noqa: E501 -- Bilingual Markdown/HTML templates keep their literal layout.

from __future__ import annotations

import csv
import html
import os
from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate import m1_scenario_batch as batch
from arspectwin.simulate import m1_scenario_pipeline as pipeline
from arspectwin.simulate.m1_planned_exposure_job import safe_output

MANIFEST = "batch-comparison.manifest.json"
SUMMARY = "comparison-summary.json"
FIGURES = (
    "reference-spectra",
    "matched-recovery-errors",
    "paired-cost-differences",
    "temperature-response",
)
COLORS = ("#244f83", "#cf6b2e", "#43806f", "#755c87", "#658399", "#aa8051", "#405568", "#8d655e")


def _check_sources(records: list[dict[str, Any]]) -> None:
    for record in records:
        no_links(Path(record["path"]))
    check_sources(records)


def _invariant(config: dict[str, Any]) -> dict[str, Any]:
    ignored = {"pipeline_id", "source_state", "velocity_sigmas_m_s", "random_seed"}
    return {k: v for k, v in config.items() if k not in ignored} | dict(
        fixed_source={
            k: v for k, v in config["source_state"].items() if k != "excitation_temperature_K"
        },
        widths=config["velocity_sigmas_m_s"],
    )


def collect_saved_comparison(directory: str | Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Verify terminal batch and shared assumptions before decoding saved arrays."""
    root = Path(directory).absolute()
    no_links(root)
    root = root.resolve()
    summary = batch.summarize_batch(root)
    if summary["status"] not in batch.TERMINAL:
        raise ValueError("terminal batch required; prepared/running is not a scientific result")
    if not summary["counter_accounting_complete"]:
        raise ValueError("unverifiable batch counters cannot form a scientific comparison")
    if read_json(root / batch.SUMMARY) != summary:
        raise ValueError("saved batch summary differs from verified child results")
    spec = read_json(root / batch.INPUTS)
    reference = _invariant(spec["recipes"][0]["config"])
    if any(_invariant(r["config"]) != reference for r in spec["recipes"]):
        raise ValueError(
            "fixed source/instrument/policies/widths differ across temperature comparison"
        )
    temperatures = [
        r["config"]["source_state"]["excitation_temperature_K"] for r in spec["recipes"]
    ]
    if len(set(temperatures)) != len(temperatures):
        raise ValueError(
            "distinct temperature recipes required; replicates are not a temperature axis"
        )
    bindings = [pin(root / name) for name in (batch.INPUTS, batch.STATE, batch.SUMMARY)]
    points, fits, pairs, spectra = [], [], [], []
    decodes = 0
    common_edges = None
    wavelength_medium = None
    for recipe, child in zip(spec["recipes"], summary["children"], strict=True):
        run = root / recipe["run_relative_path"]
        child_spec = read_json(run / pipeline.INPUTS)
        bindings.append(pin(run / pipeline.INPUTS))
        result_path = run / pipeline.RESULT
        result = read_json(result_path) if result_path.exists() else {}
        if result_path.exists():
            bindings.append(pin(result_path))
        task_directory = Path(child_spec["context"]["task_directory"])
        # Use the same original instrument binding as the existing scientific pipeline.
        task_path = task_directory / task.SPEC
        original = read_json(task_path)
        instrument_path = task_directory / original["request"]["instrument_config"]
        model = load_general_spectrometer_config(instrument_path).model
        bindings.extend((pin(task_path), pin(instrument_path)))
        medium = model.wavelength_medium.value
        if wavelength_medium is not None and medium != wavelength_medium:
            raise ValueError("wavelength media differ; no implicit conversion/interpolation")
        wavelength_medium = medium
        cfg = recipe["config"]
        temperature = cfg["source_state"]["excitation_temperature_K"]
        means_path, arrays_path = run / "CPU-reference-means.npz", run / pipeline.ARRAYS
        arrays: dict[str, Any] = {}
        generated = any(g["status"] == "generated" for g in result.get("generation_rows", []))
        if generated:
            if not means_path.is_file() or not arrays_path.is_file():
                raise ValueError("admitted source needs saved reference and native geometry")
            bindings.extend((pin(means_path), pin(arrays_path)))
            _check_sources(bindings)
            with np.load(means_path, allow_pickle=False) as stored:
                arrays.update(
                    {
                        k: stored[k].copy()
                        for k in (
                            "pixel_centers_m",
                            "expected_linear_counts",
                            "reference_exposure_s",
                        )
                    }
                )
            with np.load(arrays_path, allow_pickle=False) as stored:
                arrays["pixel_edges_m"] = stored["pixel_edges_m"].copy()
                if not np.array_equal(arrays["pixel_centers_m"], stored["pixel_centers_m"]):
                    raise ValueError("reference/native wavelength geometry differs")
            decodes += 2
            centers, edges, means, exposures = (
                arrays[k]
                for k in (
                    "pixel_centers_m",
                    "pixel_edges_m",
                    "expected_linear_counts",
                    "reference_exposure_s",
                )
            )
            n = recipe["source_points"]
            if (
                centers.ndim != 1
                or centers.size < 2
                or edges.shape != (centers.size + 1,)
                or not np.isfinite(edges).all()
                or not np.isfinite(centers).all()
                or np.any(np.diff(edges) <= 0)
                or np.any(np.diff(centers) <= 0)
                or np.any(centers <= edges[:-1])
                or np.any(centers >= edges[1:])
                or means.shape != (n, centers.size)
                or exposures.shape != (n,)
                or not np.allclose(exposures, cfg["reference_exposure_s"], rtol=0, atol=1e-12)
            ):
                raise ValueError("saved spectrum shape/reference exposure/geometry invalid")
            if common_edges is not None and not np.array_equal(common_edges, edges):
                raise ValueError("native pixel geometries differ; no implicit interpolation")
            common_edges = edges
        for point_index, velocity in enumerate(cfg["velocity_sigmas_m_s"]):
            identity = dict(
                recipe_id=recipe["recipe_id"],
                point_index=point_index,
                excitation_temperature_K=temperature,
                velocity_sigma_m_s=velocity,
            )
            generation: dict[str, Any] = next(
                (g for g in result.get("generation_rows", []) if g["point_index"] == point_index),
                {},
            )
            slots = [s for s in result.get("slots", []) if s["point_index"] == point_index]
            observations = [
                o for o in result.get("observations", []) if o["point_index"] == point_index
            ]
            plans = [p for p in result.get("plans", []) if p["point_index"] == point_index]
            execution: dict[str, Any] = next((p for p in plans if p["selected_for_execution"]), {})
            off: dict[str, Any] = next(
                (s for s in slots if s["mode"] == "constant_velocity" and s["draw_index"] == 0), {}
            )
            selected = [s for s in slots if s["endpoint_CPU_selected"]]
            points.append(
                identity
                | dict(
                    generation_status=generation.get("status", "not_executed"),
                    generation_CPU_relative_l2=generation.get("CPU_relative_l2"),
                    generation_CPU_active_max_relative=generation.get("CPU_active_max_relative"),
                    execution_plan_status=execution.get("status", "not_executed"),
                    selected_exposure_s=(execution.get("plan") or {}).get("selected_exposure_s"),
                    control_status_counts=dict(
                        Counter(p["status"] for p in plans if not p["selected_for_execution"])
                    ),
                    declared_observations=1 + cfg["noisy_replicates"],
                    ready_observations=sum(o["status"] == "ready" for o in observations),
                    declared_branches=2 * (1 + cfg["noisy_replicates"]),
                    branch_status_counts=dict(Counter(s["status"] for s in slots)),
                    declared_CPU_endpoints=2,
                    passed_selected_CPU_endpoints=sum(
                        s["endpoint_CPU_status"] == "within_tolerance" for s in selected
                    ),
                    off_matched_temperature_estimate_K=(off.get("parameters_SI") or [None] * 6)[0],
                    off_matched_velocity_estimate_m_s=(off.get("parameters_SI") or [None] * 6)[2],
                )
            )
            for slot in slots:
                p = slot.get("parameters_SI") or [None] * 6
                score = slot.get("synthetic_score") or {}
                errors = score.get("common_absolute_errors_SI") or [None] * 6
                fits.append(
                    identity
                    | dict(
                        draw_index=slot["draw_index"],
                        noise_mode=slot["noise_mode"],
                        mode=slot["mode"],
                        status=slot["status"],
                        temperature_estimate_K=p[0],
                        temperature_error_K=errors[0],
                        column_density_estimate_m2=p[1],
                        fitted_width_SI=p[2],
                        fitted_width_unit=slot["parameter_units_SI"][2],
                        background_estimate_W_m2_sr_m=p[3],
                        response_tilt_estimate=p[4],
                        background_slope_estimate=p[5],
                        velocity_relative_error=score.get("velocity_relative_error"),
                        equivalent_width_error_m=errors[2],
                        display_pivot_wavelength_m=score.get("display_pivot_wavelength_m"),
                        chi_square=slot.get("chi_square"),
                        endpoint_CPU_selected=slot["endpoint_CPU_selected"],
                        endpoint_CPU_status=slot["endpoint_CPU_status"],
                    )
                )
            for pair in (child.get("paired_summary") or {}).get("pairs", []):
                if pair["job_key"] == f"point-{point_index:03d}":
                    pairs.append(identity | pair)
            if generation.get("status") == "generated":
                mean = arrays["expected_linear_counts"][point_index]
                if not np.isfinite(mean).all() or np.any(mean < 0):
                    raise ValueError("admitted reference counts must be finite and nonnegative")
                spectra.append(
                    identity
                    | dict(
                        edges_nm=arrays["pixel_edges_m"] * 1e9,
                        centers_nm=arrays["pixel_centers_m"] * 1e9,
                        counts=mean,
                    )
                )
    responses, response_spectra = [], []
    fit_bounds_nm = [v * 1e9 for v in child_spec["context"]["fit_wavelength_bounds_m"]]
    for width in reference["widths"]:
        reference_row = next(
            (
                s
                for s in spectra
                if s["velocity_sigma_m_s"] == width
                and s["excitation_temperature_K"] == min(temperatures)
            ),
            None,
        )
        if reference_row is None:
            continue
        base_counts, centers_nm = reference_row["counts"], reference_row["centers_nm"]
        active = (
            (centers_nm >= fit_bounds_nm[0])
            & (centers_nm < fit_bounds_nm[1])
            & (base_counts >= 0.01 * np.max(base_counts))
            & (base_counts > 0)
        )
        for row in (s for s in spectra if s["velocity_sigma_m_s"] == width):
            difference = row["counts"] - base_counts
            relative = np.full(base_counts.shape, np.nan)
            relative[active] = difference[active] / base_counts[active]
            responses.append(
                dict(
                    recipe_id=row["recipe_id"],
                    excitation_temperature_K=row["excitation_temperature_K"],
                    velocity_sigma_m_s=width,
                    reference_temperature_K=min(temperatures),
                    display_reference_peak_fraction=0.01,
                    active_native_pixels=int(active.sum()),
                    relative_l2=float(
                        np.linalg.norm(difference[active]) / np.linalg.norm(base_counts[active])
                    )
                    if active.any()
                    else None,
                    active_max_relative=float(np.max(np.abs(relative[active])))
                    if active.any()
                    else None,
                    display_mask_not_used_for_recovery=True,
                )
            )
            response_spectra.append(
                dict(
                    excitation_temperature_K=row["excitation_temperature_K"],
                    velocity_sigma_m_s=width,
                    centers_nm=centers_nm,
                    relative_percent=100 * relative,
                )
            )
    workspace = Path(__file__).resolve().parents[3]
    bindings.extend(
        pin(workspace / p)
        for p in (
            "src/arspectwin/simulate/m1_scenario_batch_report.py",
            "workflows/render_scenario_batch.py",
        )
    )
    sources = merge_sources(bindings)
    _check_sources(sources)
    return dict(
        batch_directory=str(root),
        batch_summary=summary,
        points=points,
        fits=fits,
        pairs=pairs,
        spectra=spectra,
        responses=responses,
        response_spectra=response_spectra,
        widths=reference["widths"],
        temperatures=sorted(temperatures),
        reference_exposure_s=spec["recipes"][0]["config"]["reference_exposure_s"],
        fit_wavelength_bounds_nm=fit_bounds_nm,
        wavelength_medium=wavelength_medium,
        array_decodes=decodes,
        noisy_replicates=spec["recipes"][0]["config"]["noisy_replicates"],
    ), sources


def _save(fig: Any, root: Path, name: str) -> None:
    fig.tight_layout(rect=(0, 0.065, 1, 0.945))
    for suffix in ("png", "svg"):
        fig.savefig(root / f"{name}.{suffix}", dpi=160, facecolor="white")
    plt.close(fig)


def _plots(root: Path, saved: dict[str, Any]) -> None:
    widths, temperatures = saved["widths"], saved["temperatures"]
    palette = dict(zip(temperatures, COLORS, strict=False))
    xlabel = f"{saved['wavelength_medium'].capitalize()} wavelength / nm"
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(len(widths), 2, figsize=(12.8, 3.1 * len(widths)), squeeze=False)
    for i, velocity in enumerate(widths):
        for j, ax in enumerate(axes[i]):
            for row in saved["spectra"]:
                if row["velocity_sigma_m_s"] == velocity:
                    ax.stairs(
                        row["counts"],
                        row["edges_nm"],
                        label=f"T_exc = {row['excitation_temperature_K']:g} K",
                        color=palette[row["excitation_temperature_K"]],
                        lw=1.1,
                    )
            ax.set(
                xlabel=xlabel,
                ylabel="Expected linear counts / pixel\n(including dark)",
                xlim=saved["fit_wavelength_bounds_nm"] if j == 0 else (810.2, 812.8),
                title=f"Velocity sigma {velocity:g} m/s / {'fit band' if j == 0 else 'native-pixel detail'}",
            )
            ax.grid(alpha=0.18)
            if ax.get_legend_handles_labels()[0]:
                ax.legend(fontsize=8)
            else:
                ax.text(0.5, 0.5, "No admitted saved spectrum", transform=ax.transAxes, ha="center")
    fig.suptitle("Temperature × velocity-width comparison: saved CPU reference spectra")
    fig.text(
        0.5,
        0.015,
        f"Common reference exposure {saved['reference_exposure_s']:g} s; native pixel edges; no interpolation or forward replay.",
        ha="center",
        fontsize=9,
    )
    _save(fig, root, FIGURES[0])

    fig, axes = plt.subplots(2, len(widths), figsize=(6.4 * len(widths), 7.8), squeeze=False)
    for j, velocity in enumerate(widths):
        for row in saved["fits"]:
            if row["velocity_sigma_m_s"] != velocity or row["mode"] != "constant_velocity":
                continue
            draw, off = row["draw_index"], row["noise_mode"] == "off"
            x = row["excitation_temperature_K"] + (
                0 if off else (draw - (saved["noisy_replicates"] + 1) / 2) * 100
            )
            for ax, value in (
                (axes[0, j], row["temperature_error_K"]),
                (
                    axes[1, j],
                    None
                    if row["velocity_relative_error"] is None
                    else 100 * row["velocity_relative_error"],
                ),
            ):
                if value is not None:
                    ax.scatter(
                        x,
                        value,
                        marker="o" if off else "x",
                        s=52 if off else 42,
                        color="#244f83" if off else "#cf6b2e",
                        label="Noise off" if off else "Shot/read draw",
                    )
        for i, ax in enumerate(axes[:, j]):
            ax.axhline(0, color="#808991", lw=0.7)
            ax.set(
                xlabel="Declared excitation temperature / K",
                xticks=temperatures,
                ylabel="Estimated - declared temperature / K"
                if i == 0
                else "Velocity sigma relative error / %",
                title=f"Matched constant-velocity law / sigma {velocity:g} m/s",
            )
            ax.grid(alpha=0.18)
            handles, labels = ax.get_legend_handles_labels()
            unique = dict(zip(labels, handles, strict=True))
            if unique:
                ax.legend(unique.values(), unique.keys(), fontsize=8)
    fig.suptitle("Saved post-fit synthetic errors: matched-law recovery")
    fig.text(
        0.5,
        0.015,
        f"No confidence intervals. {saved['noisy_replicates']} noisy draws per point; noisy x positions offset for legibility. Convergence does not guarantee accuracy.",
        ha="center",
        fontsize=9,
    )
    _save(fig, root, FIGURES[1])

    fig, axes = plt.subplots(1, len(widths), figsize=(6.4 * len(widths), 4.6), squeeze=False)
    for j, velocity in enumerate(widths):
        ax = axes[0, j]
        for row in saved["pairs"]:
            value = row["wavelength_minus_velocity_chi_square"]
            if row["velocity_sigma_m_s"] != velocity or value is None:
                continue
            off = row["noise_mode"] == "off"
            x = row["excitation_temperature_K"] + (
                0 if off else (row["draw_index"] - (saved["noisy_replicates"] + 1) / 2) * 100
            )
            ax.scatter(
                x, value, marker="o" if off else "x", color="#244f83" if off else "#cf6b2e", s=45
            )
        ax.axhline(0, color="#808991", lw=0.7)
        ax.set(
            xlabel="Declared excitation temperature / K",
            xticks=temperatures,
            ylabel="chi-square(wavelength) - chi-square(velocity)",
            title=f"Velocity sigma {velocity:g} m/s",
        )
        ax.grid(alpha=0.18)
    fig.suptitle("Paired model costs from the same saved observation and weights")
    fig.text(
        0.5,
        0.015,
        "Blue circles: noise off; orange crosses: shot/read draws. Positive difference favors velocity-law fit cost, not model probability.",
        ha="center",
        fontsize=9,
    )
    _save(fig, root, FIGURES[2])

    fig, axes = plt.subplots(1, len(widths), figsize=(6.4 * len(widths), 4.6), squeeze=False)
    for j, velocity in enumerate(widths):
        ax = axes[0, j]
        for row in saved["response_spectra"]:
            if row["velocity_sigma_m_s"] == velocity:
                ax.plot(
                    row["centers_nm"],
                    row["relative_percent"],
                    ls="",
                    marker=".",
                    ms=4,
                    color=palette[row["excitation_temperature_K"]],
                    label=f"T_exc = {row['excitation_temperature_K']:g} K",
                )
        ax.axhline(0, color="#808991", lw=0.7)
        ax.set(
            xlabel=xlabel,
            ylabel="Expected count difference from reference / %",
            xlim=saved["fit_wavelength_bounds_nm"],
            title=f"Velocity sigma {velocity:g} m/s",
        )
        ax.grid(alpha=0.18)
        if ax.get_legend_handles_labels()[0]:
            ax.legend(fontsize=8)
        else:
            ax.text(0.5, 0.5, "No admitted baseline spectrum", transform=ax.transAxes, ha="center")
    fig.suptitle(
        f"Saved temperature response relative to {min(temperatures):g} K at fixed reference exposure"
    )
    fig.text(
        0.5,
        0.015,
        "Native pixels above 1% of reference peak within fit band; display-only mask, not a new fit or CPU admission criterion.",
        ha="center",
        fontsize=9,
    )
    _save(fig, root, FIGURES[3])


def _csv(root: Path, name: str, rows: list[dict[str, Any]]) -> None:
    with (root / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(rows[0]) if rows else ["recipe_id", "point_index", "status"]
        )
        writer.writeheader()
        writer.writerows(
            {k: canonical_text(v) if isinstance(v, (dict, list)) else v for k, v in row.items()}
            for row in rows
        )


def canonical_text(value: Any) -> str:
    from arspectwin.learn.m1_frozen_predictor import canonical

    return canonical(value).decode("utf-8")


def _number(value: Any) -> str:
    return (
        "—"
        if value is None
        else f"{value:.6g}"
        if isinstance(value, (int, float))
        else html.escape(str(value))
    )


def _navigation(root: Path, saved: dict[str, Any], lang: str) -> None:
    zh = lang == "zh"
    title = "温度×速度展宽批量模拟对照" if zh else "Temperature × velocity-width batch comparison"
    caveat = (
        "M1合成场景，固定名义仪器。激发温度不等于电子温度；速度标准差不等于平均流速。有限含噪抽样只作描述，不计算置信区间或模型概率。"
        if zh
        else "M1 synthetic scenarios with a fixed nominal instrument. Excitation temperature is not electron temperature; velocity sigma is not mean flow. Finite noisy draws are descriptive, with no confidence intervals or model probabilities."
    )
    headings = (
        [
            "配方",
            "T_exc / K",
            "σ_v / m/s",
            "生成状态",
            "执行策略",
            "曝光 / s",
            "就绪/声明观测",
            "CPU通过/声明",
            "无噪声恢复 T / K",
            "无噪声恢复 σ_v / m/s",
        ]
        if zh
        else [
            "Recipe",
            "T_exc / K",
            "σ_v / m/s",
            "Generation",
            "Execution plan",
            "Exposure / s",
            "Ready/declared observations",
            "CPU passed/declared",
            "Off recovered T / K",
            "Off recovered σ_v / m/s",
        ]
    )
    cells = [
        [
            r["recipe_id"],
            r["excitation_temperature_K"],
            r["velocity_sigma_m_s"],
            r["generation_status"],
            r["execution_plan_status"],
            r["selected_exposure_s"],
            f"{r['ready_observations']}/{r['declared_observations']}",
            f"{r['passed_selected_CPU_endpoints']}/{r['declared_CPU_endpoints']}",
            r["off_matched_temperature_estimate_K"],
            r["off_matched_velocity_estimate_m_s"],
        ]
        for r in saved["points"]
    ]
    summary = saved["batch_summary"]
    counter_rows = [
        [k, summary["counters"][k], summary["budget"][k + "_upper_bound"]]
        for k in pipeline.COUNTERS
    ]
    links = []
    for child in summary["children"]:
        path = child["saved_report_relative_path"]
        if path:
            path = path.replace("index.zh.html", f"index.{lang}.html")
            relative = os.path.relpath(Path(saved["batch_directory"]) / path, root).replace(
                "\\", "/"
            )
            links.append(
                f'<a href="{html.escape(relative, quote=True)}">{html.escape(child["recipe_id"])}</a>'
            )
    note = (
        "本页只展示保存结果，不启动计算或实时核对文件。固定参考曝光谱与自动选择曝光的观测分开解释；失败/无解保留于CSV和JSON。"
        if zh
        else "Saved results only: no execution or live integrity verification. Common-reference spectra and automatically exposed observations are interpreted separately; failures/infeasible plans remain in CSV/JSON."
    )
    images = "\n".join(f"![{name}]({name}.png)" for name in FIGURES)
    table = (
        "|"
        + "|".join(headings)
        + "|\n|"
        + "|".join("---" for _ in headings)
        + "|\n"
        + "\n".join("|" + "|".join(_number(v) for v in row) + "|" for row in cells)
    )
    markdown = f"# {title}\n\n{summary['batch_id']} · {summary['status']}\n\n{caveat}\n\n{note}\n\n{table}\n\n{images}\n\n[Point CSV](point-summary.csv) / [All fits](recovery-rows.csv) / [Pairs](paired-costs.csv) / [Temperature response](temperature-response.csv) / [Summary]({SUMMARY}) / [Manifest]({MANIFEST})\n"
    (root / f"results.{lang}.md").write_text(markdown, encoding="utf-8")

    def table_html(headers: list[str], rows: list[list[Any]]) -> str:
        return (
            "<div class='scroll'><table><thead><tr>"
            + "".join(f"<th>{html.escape(h)}</th>" for h in headers)
            + "</tr></thead><tbody>"
            + "".join(
                "<tr>" + "".join(f"<td>{_number(v)}</td>" for v in row) + "</tr>" for row in rows
            )
            + "</tbody></table></div>"
        )

    figures = "".join(
        f'<h3>{name}</h3><img src="{name}.png" alt="{name}"><a href="{name}.svg">SVG</a>'
        for name in FIGURES
    )
    page = f'''<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ArSpecTwin · {title}</title>
<style>body{{margin:0;background:#f3f6fa;color:#26313d;font:15px/1.6 system-ui,"Microsoft YaHei",sans-serif}}main{{max-width:1220px;margin:28px auto;padding:0 24px}}section,nav{{background:white;border:1px solid #d8e0e9;border-radius:6px;padding:20px;margin:18px 0}}nav{{background:#e8eff6;display:flex;gap:22px;flex-wrap:wrap}}a{{color:#244f83}}h1{{font-size:30px}}h2{{font-size:21px}}h3{{font-size:16px}}img{{width:100%;height:auto}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}td,th{{padding:10px;border-bottom:1px solid #e4e9ef;text-align:left;white-space:nowrap}}th{{background:#edf2f8}}footer{{font-size:13px;color:#647382}}</style>
<main><nav><a href="#points">{"源点" if zh else "Points"}</a><a href="#figures">{"图示" if zh else "Figures"}</a><a href="#counts">{"实际/预算" if zh else "Actual/budget"}</a><a href="index.{"en" if zh else "zh"}.html">{"English" if zh else "中文"}</a></nav>
<h1>{title}</h1><p>{html.escape(summary["batch_id"])} · {summary["status"]}</p><p>{caveat}</p><p>{note}</p>
<section id="points"><h2>{"源点结果" if zh else "Source-point outcomes"}</h2>{table_html(headings, cells)}<p>{" / ".join(links)}</p></section>
<section id="figures">{figures}</section><section id="counts"><h2>{"实际计数与上界" if zh else "Actual counters and ceilings"}</h2>{table_html(["Counter", "Actual", "Ceiling"], counter_rows)}</section>
<section><a href="point-summary.csv">Point CSV</a> / <a href="recovery-rows.csv">All fits</a> / <a href="paired-costs.csv">Paired costs</a> / <a href="temperature-response.csv">Temperature response</a> / <a href="{SUMMARY}">JSON</a> / <a href="{MANIFEST}">Manifest</a></section><footer>Saved-only report · No scientific replay · No global-optimum guarantee</footer></main></html>'''
    (root / f"index.{lang}.html").write_text(page, encoding="utf-8")


def render_batch_comparison(directory: str | Path, output_directory: str | Path) -> Path:
    raw = Path(output_directory).absolute()
    no_links(raw)
    root = raw.resolve()
    saved, sources = collect_saved_comparison(directory)
    safe_output(root, [Path(saved["batch_directory"]), *[Path(r["path"]) for r in sources]])
    root.mkdir(parents=True, exist_ok=False)
    snapshot = {k: v for k, v in saved.items() if k not in {"spectra", "response_spectra"}}
    atomic_json(root / SUMMARY, snapshot)
    for name, key in (
        ("point-summary.csv", "points"),
        ("recovery-rows.csv", "fits"),
        ("paired-costs.csv", "pairs"),
        ("temperature-response.csv", "responses"),
    ):
        _csv(root, name, saved[key])
    _plots(root, saved)
    for lang in ("zh", "en"):
        _navigation(root, saved, lang)
    _check_sources(sources)
    manifest = dict(
        schema_version="1.0.0",
        directory=str(root),
        status="rendered_pending_visual_review",
        created_utc=now(),
        source_bindings=sources,
        source_batch_status=saved["batch_summary"]["status"],
        scientific_evaluations=0,
        new_optimizer_attempts=0,
        external_physical_data_added=False,
        array_decodes=saved["array_decodes"],
        source_points=len(saved["points"]),
        off_and_stochastic_rows_are_separate=True,
        source_reference_exposure_s=saved["reference_exposure_s"],
        original_native_edges_without_interpolation=True,
        output_hashes={p.name: pin(p)["sha256"] for p in sorted(root.iterdir()) if p.is_file()},
    )
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / MANIFEST, manifest)
    inspect_comparison(root)
    return root


def inspect_comparison(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    result = read_json(root / MANIFEST)
    if result["directory"] != str(root) or result["content_sha256"] != digest(
        {k: v for k, v in result.items() if k != "content_sha256"}
    ):
        raise ValueError("comparison identity/manifest hash mismatch")
    actual = {}
    for path in root.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("unexpected comparison directory")
        if path.name != MANIFEST:
            actual[path.name] = pin(path)["sha256"]
    if actual != result["output_hashes"]:
        raise ValueError("comparison output inventory mismatch")
    _check_sources(result["source_bindings"])
    return result
