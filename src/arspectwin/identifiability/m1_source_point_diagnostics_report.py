"""Saved-scalar local diagnostics report; no forward evaluations or array decoding."""

# ruff: noqa: E501 -- Bilingual document templates use readable literal sentences.

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

import arspectwin.infer.m1_saved_mean_robustness_report as csv_support

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from arspectwin.identifiability import m1_source_point_diagnostics as study
from arspectwin.infer import m1_saved_mean_robustness as parent
from arspectwin.infer.m1_saved_mean_robustness_report import write_csv
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output

MANIFEST = "source-diagnostics-report.manifest.json"
FIGURES = ("parameter-coupling", "temperature-information", "line-region-information")
LABELS = ("T_exc", "N_upper", "sigma_v", "B", "r", "b")


def tables(saved: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    points: list[dict[str, Any]] = []
    projections: list[dict[str, Any]] = []
    regions: list[dict[str, Any]] = []
    singular: list[dict[str, Any]] = []
    weak: list[dict[str, Any]] = []
    for p in saved["points"]:
        metrics = p["metrics"]
        points.append(
            dict(
                point_index=p["point_index"],
                source_temperature_K=p["source_parameters_SI"][0],
                source_velocity_sigma_m_s=p["source_parameters_SI"][2],
                status=p["status"],
                fit_pixel_count=p.get("fit_pixel_count"),
                prediction_evaluation_count=p.get("prediction_evaluation_count", 0),
                numerical_rank=metrics["numerical_rank"] if metrics else None,
                condition_number=metrics["condition_number"] if metrics else None,
                maximum_relative_column_change=p.get("step_check", {}).get(
                    "maximum_relative_column_change"
                ),
            )
        )
        for name, m in p.get("temperature_projections", {}).items():
            projections.append(dict(point_index=p["point_index"], scenario=name, **m))
        regions.extend(dict(point_index=p["point_index"], **r) for r in p.get("regions", []))
        if metrics:
            singular.extend(
                dict(point_index=p["point_index"], singular_mode_index=i, singular_value=s)
                for i, s in enumerate(metrics["singular_values"])
            )
            weak.extend(
                dict(
                    point_index=p["point_index"],
                    parameter_index=i,
                    parameter_label=LABELS[i],
                    support_coordinate_component=w,
                )
                for i, w in enumerate(metrics["weak_direction"])
            )
    return dict(
        points=points, projections=projections, regions=regions, singular=singular, weak=weak
    )


def figures(root: Path, saved: dict[str, Any]) -> None:
    points = saved["points"]
    labels = [
        f"{p['source_parameters_SI'][0]:.0f} K\n{p['source_parameters_SI'][2]:.0f} m/s"
        for p in points
    ]
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

    def finish(fig: Any, name: str) -> None:
        fig.savefig(root / f"{name}.png", dpi=160)
        fig.savefig(root / f"{name}.svg")
        plt.close(fig)

    cols = min(3, len(points))
    rows = (len(points) + cols - 1) // cols
    fig, axes = plt.subplots(
        rows, cols, figsize=(11, rows * 3.2), squeeze=False, constrained_layout=True
    )
    last = None
    for i, ax in enumerate(axes.ravel()):
        if i >= len(points):
            ax.set_visible(False)
            continue
        p = points[i]
        matrix = p["metrics"]["column_cosines"] if p["metrics"] else np.full((6, 6), np.nan)
        last = ax.imshow(np.asarray(matrix, dtype=float), vmin=-1, vmax=1, cmap="RdBu_r")
        ax.set_xticks(range(6), LABELS, rotation=40, ha="right", fontsize=8)
        ax.set_yticks(range(6), LABELS, fontsize=8)
        ax.set_title(labels[i].replace("\n", " / "), fontsize=10)
    if last is not None:
        fig.colorbar(
            last,
            ax=axes.ravel().tolist(),
            label="Weighted tangent cosine (not posterior correlation)",
            shrink=0.8,
        )
    fig.suptitle("Local parameter-direction similarity in the original fit pixels")
    finish(fig, FIGURES[0])

    fig, ax = plt.subplots(figsize=(11, 5.4), constrained_layout=True)
    colors = ("#244f83", "#5c83ad", "#cf6b2e", "#ba9d73")
    names = (
        "All free",
        "Response fixed",
        "Background amplitude + slope fixed",
        "Response + background fixed",
    )
    for k, (scenario, color, name) in enumerate(zip(study.ABLATIONS, colors, names, strict=True)):
        values = [
            p.get("temperature_projections", {})
            .get(scenario, {})
            .get("retained_information_fraction")
            for p in points
        ]
        y = [100 * v if v is not None else np.nan for v in values]
        ax.bar(np.arange(len(points)) + (k - 1.5) * 0.19, y, width=0.18, color=color, label=name)
    ax.set_xticks(range(len(points)), labels)
    ax.set_ylim(0, 105)
    ax.set_ylabel("Retained temperature tangent energy / %")
    ax.set_title(
        "Nuisance projection at the same source point; fixed parameters assumed exact", pad=55
    )
    ax.grid(axis="y", color="#d8e0e9", zorder=0)
    ax.set_axisbelow(True)
    ax.legend(fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.02), ncol=2)
    finish(fig, FIGURES[1])

    accepted = [p for p in points if p.get("regions")]
    fig, ax = plt.subplots(figsize=(11, 5), constrained_layout=True)
    if accepted:
        region_labels = [r["region_label"] for r in accepted[0]["regions"]]
        energy = np.full((len(points), len(region_labels)), np.nan)
        for i, p in enumerate(points):
            if p.get("regions"):
                energy[i] = [r["projected_temperature_energy_share"] for r in p["regions"]]
        view = ax.imshow(100 * energy, aspect="auto", cmap="Blues", vmin=0, vmax=100)
        ax.set_xticks(range(len(region_labels)), region_labels, rotation=40, ha="right", fontsize=8)
        ax.set_yticks(range(len(points)), [x.replace("\n", " / ") for x in labels], fontsize=9)
        fig.colorbar(view, ax=ax, label="Share of all-free projected T tangent energy / %")
    else:
        ax.text(0.5, 0.5, "No accepted diagnostic points", ha="center", transform=ax.transAxes)
    ax.set_title("Disjoint nearest-line windows + complement; not independent line measurements")
    finish(fig, FIGURES[2])


def render(directory: str | Path, output: str | Path) -> Path:
    raw = Path(directory).absolute()
    no_links(raw)
    source = raw.resolve()
    state = study.inspect(source)
    if not state["status"].startswith(("completed", "failed")):
        raise ValueError("terminal diagnostics required before rendering")
    spec, saved = read_json(source / study.INPUTS), read_json(source / study.RESULT)
    parent.check_seal(saved)
    parent.check_sources(spec["source_bindings"])
    if saved["status"] != state["status"] or saved["counters"] != {
        k: state[k] for k in study.COUNTERS
    }:
        raise ValueError("saved result/state counters or status mismatch")
    root = Path(output).absolute()
    no_links(root)
    root = root.resolve()
    safe_output(
        root,
        [
            source,
            Path(spec["config"]["source_directory"]),
            *(Path(p["source_directory"]) for p in spec["points"]),
        ],
    )
    root.mkdir(parents=True, exist_ok=False)
    data = tables(saved)
    atomic_json(root / "diagnostics-summary.json", saved)
    for key, filename in (
        ("points", "point-summary"),
        ("projections", "temperature-projections"),
        ("regions", "region-information"),
        ("singular", "singular-values"),
        ("weak", "weak-directions"),
    ):
        # Explicit header for an empty diagnostic table instead of silently dropping it.
        write_csv(root / f"{filename}.csv", data[key] or [dict(status="no_accepted_rows")])
    figures(root, saved)
    for lang in ("zh", "en"):
        title = "源点局部可辨识性诊断" if lang == "zh" else "Local source-point identifiability"
        note = (
            "固定速度模型，在合成源参数处使用原sigma、掩膜和曝光。两种支持坐标步长仅检查数值稳定性，不重拟合、不抽噪声、不做CPU传播。列余弦不是参数后验相关；SVD依赖声明坐标尺度。保留能量比例是温度导数在其他参数切空间投影后的平方范数比例，不是精度、置信区间或概率。参数固定对照假设独立约束完全准确，只是同点局部上限；谱线区域为最近线中心窗口的无重叠像素划分，不能解释成独立逐线测量。激发温度不等于电子温度。"
            if lang == "zh"
            else "Constant-velocity model at synthetic source parameters with the original sigma, mask and exposure. Two support-coordinate steps check numerical stability only: no fitting, noise draws or CPU propagation. Tangent cosines are not posterior correlations; SVD depends on declared coordinate scales. Retained energy is the squared-norm fraction of the temperature tangent after nuisance projection, not accuracy, a confidence interval or probability. Fixed-parameter cases assume exact independent constraints and are same-point local upper limits. Disjoint nearest-line windows partition pixels, not independent line measurements. Excitation temperature is not electron temperature."
        )
        headers = (
            [
                "源点",
                "状态",
                "数值秩",
                "条件数",
                "全自由温度能量保留 / %",
                "固定响应 / %",
                "固定背景 / %",
                "同时固定 / %",
            ]
            if lang == "zh"
            else [
                "Point",
                "Status",
                "Rank",
                "Condition",
                "All free / %",
                "Response fixed / %",
                "Background fixed / %",
                "Both fixed / %",
            ]
        )
        lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
        for p in saved["points"]:
            m = p["metrics"]

            def fmt(value: Any) -> str:
                return "—" if value is None else f"{value:.4g}"

            values = [
                p.get("temperature_projections", {}).get(s, {}).get("retained_information_fraction")
                for s in study.ABLATIONS
            ]
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(p["point_index"]),
                        p["status"],
                        str(m["numerical_rank"]) if m else "—",
                        fmt(m["condition_number"]) if m else "—",
                        *(fmt(100 * v) if v is not None else "—" for v in values),
                    ]
                )
                + " |"
            )
        text = (
            f"# {title}\n\n{note}\n\nStatus: `{state['status']}`; actual fast forward calls: {state['fast_forward_calls']}/{state['budget']['fast_forward_calls_upper_bound']}; zero fitting/noise/CPU calls.\n\n"
            + "\n".join(lines)
        )
        text += "\n\n" + "\n\n".join(f"![{name}]({name}.png)" for name in FIGURES)
        text += "\n\n## Numerical references\n\nSVD convention: [NumPy SVD documentation](https://numpy.org/doc/stable/reference/generated/numpy.linalg.svd.html). Local linear uncertainty caveat: [SciPy curve_fit documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.curve_fit.html). These document the numerical concepts, not validation of this plasma model.\n"
        (root / f"results.{lang}.md").write_text(text, encoding="utf-8")
    sources = merge_sources(
        [
            *spec["source_bindings"],
            pin(source / study.STATE),
            *(pin(source / name) for name in state["output_hashes"]),
            pin(Path(__file__)),
            pin(Path(csv_support.__file__)),
            pin(
                Path(__file__).resolve().parents[3] / "workflows/render_source_point_diagnostics.py"
            ),
        ]
    )
    parent.check_sources(sources)
    manifest = dict(
        directory=str(root),
        source_directory=str(source),
        source_bindings=sources,
        scientific_calls=0,
        array_decodes=0,
        status="rendered_pending_visual_review",
        output_hashes={p.name: pin(p)["sha256"] for p in sorted(root.iterdir())},
    )
    atomic_json(root / MANIFEST, parent.seal(manifest))
    inspect_report(root)
    return root


def inspect_report(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    manifest = read_json(root / MANIFEST)
    if manifest["content_sha256"] != digest(
        {k: v for k, v in manifest.items() if k != "content_sha256"}
    ):
        raise ValueError("report content hash mismatch")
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
