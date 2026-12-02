"""Evaluate preregistered new CPU observations with frozen models, retaining all slots."""

from __future__ import annotations

import csv
import html
import io
import json
from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import TARGET_NAMES, TARGET_UNITS
from arspectwin.learn.m1_evaluation_protocol import (
    evaluate_common_rows,
    physical_to_SI,
    read_json,
    source_record,
    validate_protocol,
)
from arspectwin.learn.saved_prediction import SpectrumBatch
from arspectwin.simulate.m1_joint_design import validate_m1_joint_design

MANIFEST = "frozen-evaluation.manifest.json"
ARRAYS = "evaluation.npz"
REPLAY_ATOL = 1e-10


def _compute(root: Path) -> dict[str, Any]:
    context = validate_protocol(root)
    plan = context["plan"]
    simulation = root / "simulation"
    validate_m1_joint_design(simulation)
    source = read_json(simulation / "m1-operating-sweep.manifest.json")
    with np.load(simulation / "m1-operating-sweep.npz", allow_pickle=False) as a:
        observations = {k: a[k].copy() for k in a.files}
    actual_cases = physical_to_SI([r["truth_physical"] for r in source["case_records"]])
    if (
        not np.array_equal(actual_cases, plan["actual_case_truth_SI"])
        or [r["exposure_s"] for r in source["case_records"]] != plan["actual_case_exposure_s"]
        or [r["case_id"] for r in source["case_records"]][1:] != plan["evaluation_case_ids"]
        or len(source["sample_records"]) != plan["planned_observation_count"]
    ):
        raise ValueError("generated cases do not match frozen protocol")
    design_source = next(r for r in source["source_records"] if r["role"] == "operating_config")
    frozen_source = next(r for r in plan["source_records"] if r["role"] == "design_config")
    if design_source["sha256"] != frozen_source["sha256"]:
        raise ValueError("generated design configuration differs from frozen protocol")
    rows = source["sample_records"]
    case_indices = np.array([r["case_index"] for r in rows], dtype=int)
    case_ids = np.array([r["case_id"] for r in rows])
    draws = np.array([r["draw_index"] for r in rows], dtype=int)
    requested = np.isin(case_ids, plan["evaluation_case_ids"]) & (draws > 0)
    exposure = np.array([source["case_records"][i]["exposure_s"] for i in case_indices])
    models = context["models"]
    contract = models[0].contract
    batch = SpectrumBatch(
        observations["sampled_counts"],
        observations["usable_mask"],
        exposure,
        observations["pixel_centers_m"],
        contract["wavelength_medium"],
        "detector_integrated_counts",
        contract["instrument_source_hash"],
        tuple(f"{r['case_id']}:{r['draw_index']}" for r in rows),
        requested,
        observations["saturated_mask"],
        observations["bad_pixel_mask"],
    )
    results = [model.predict(batch) for model in models]
    predictions = np.stack([r.predictions_SI for r in results], axis=1)
    truth = actual_cases[case_indices]
    names = [model.reference.model_id for model in models]
    statistics = evaluate_common_rows(
        truth, predictions, case_ids, requested, np.array(plan["common_training_scale_SI"]), names
    )
    common = np.zeros(len(rows), bool)
    common[statistics["common_row_indices"]] = True
    records = {}
    for name, result in zip(names, results, strict=True):
        records[name] = [
            {
                **r,
                "source_sample_status": s["status"],
                "draw_index": s["draw_index"],
                "case_id": s["case_id"],
                "evaluation_requested": bool(requested[i]),
                "exclusion_reason": None
                if requested[i]
                else "fixed_reference"
                if s["case_id"] == "reference"
                else "noise_off_reference",
            }
            for i, (r, s) in enumerate(zip(result.records, rows, strict=True))
        ]
    arrays = dict(
        truth_SI=truth,
        predictions_SI=predictions,
        requested=requested,
        common_evaluable_mask=common,
        case_indices=case_indices,
        case_ids=case_ids,
        draw_indices=draws,
        exposure_s=exposure,
    )
    sources = [
        source_record("protocol", root / "protocol.json"),
        source_record("protocol_hash", root / "protocol.sha256"),
        source_record("report_algorithm", Path(__file__)),
        source_record("simulation_manifest", simulation / "m1-operating-sweep.manifest.json"),
        source_record("simulation_arrays", simulation / "m1-operating-sweep.npz"),
    ]
    p = dict(
        schema_version="1.0.0",
        run_id=plan["run_id"],
        protocol_created_utc=read_json(root / "protocol.json")["created_utc"],
        target_names=list(TARGET_NAMES),
        target_units=list(TARGET_UNITS),
        model_order=names,
        common_training_scale_SI=plan["common_training_scale_SI"],
        statistics=statistics,
        records=records,
        model_status_counts={
            name: dict(sorted(Counter(r["status"] for r in records[name]).items()))
            for name in names
        },
        source_case_status_counts=dict(
            sorted(Counter(r["status"] for r in source["case_records"]).items())
        ),
        source_sample_status_counts=dict(sorted(Counter(r["status"] for r in rows).items())),
        source_generation=dict(
            cpu_case_attempt_count=len(source["case_records"]),
            new_noise_draw_count=source["new_noise_draw_count"],
            novel_physical_case_count=plan["new_case_count"],
        ),
        new_training_fit_count=0,
        evaluation_step_new_physical_simulation_count=0,
        evaluation_step_new_noise_draw_count=0,
        source_records=sources,
        normalized_replay_atol=REPLAY_ATOL,
    )
    return dict(payload=p, arrays=arrays)


def _texts(context: dict[str, Any]) -> dict[str, str]:
    p, a = context["payload"], context["arrays"]
    statistics = p["statistics"]
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "model_id",
            "sample_id",
            "case_id",
            "draw_index",
            "status",
            "source_status",
            "evaluation_requested",
            "common_evaluable",
            "exclusion_reason",
            "warnings",
            *["truth_" + name for name in TARGET_NAMES],
            *TARGET_NAMES,
        ]
    )
    for j, name in enumerate(p["model_order"]):
        for i, r in enumerate(p["records"][name]):
            writer.writerow(
                [
                    name,
                    r["sample_id"],
                    r["case_id"],
                    r["draw_index"],
                    r["status"],
                    r["source_sample_status"],
                    r["evaluation_requested"],
                    bool(a["common_evaluable_mask"][i]),
                    r["exclusion_reason"],
                    ";".join(r["warnings"]),
                    *a["truth_SI"][i],
                    *[float(v) if np.isfinite(v) else "" for v in a["predictions_SI"][i, j]],
                ]
            )
    texts = {"evaluation.csv": stream.getvalue()}
    metrics_stream = io.StringIO(newline="")
    writer = csv.writer(metrics_stream, lineterminator="\n")
    writer.writerow(["model_id", "target", "unit", "mae_SI", "rmse_SI", "normalized_rmse", "r2"])
    for name, m in statistics["metrics"].items():
        for j, target in enumerate(TARGET_NAMES):
            writer.writerow(
                [
                    name,
                    target,
                    TARGET_UNITS[j],
                    m["mae_SI"][j],
                    m["rmse_SI"][j],
                    m["normalized_rmse"][j],
                    m["r2"][j],
                ]
            )
    texts["metrics.csv"] = metrics_stream.getvalue()
    for lang in ("zh", "en"):
        zh = lang == "zh"
        title = (
            "冻结模型的新工况独立评价"
            if zh
            else "Frozen-model evaluation on new operating conditions"
        )
        note = (
            f"仅限同一声明模拟域，{p['source_generation']['novel_physical_case_count']} 个新工况"
            "不是充分泛化证据。激发温度不是电子温度。"
            "评价前固定模型与规则，结果只作比较，不改写默认模型。逐组删除是敏感性检查，"
            "不是置信区间或显著性检验。"
            if zh
            else "Same declared simulation domain only; this small batch does not establish "
            "broad generalization. Excitation temperature is not electron temperature. "
            "Models/rules were frozen before generation; ranking is descriptive, "
            "not a new default selection. Group deletion is sensitivity, "
            "not confidence or significance."
        )
        lines = [
            f"# {title}",
            "",
            note,
            "",
            f"Run: `{p['run_id']}`",
            "",
            f"{'请求／共同可评价行／物理组' if zh else 'Requested/common rows/physical groups'}: "
            f"{statistics['requested_row_count']} / {statistics['common_row_count']} / "
            f"{statistics['common_group_count']}",
            "",
            "New training fits: 0. Reference and ideal rows remain stored, excluded from ranking.",
            "",
            "| Model | Score | T_exc RMSE / K | Background-slope RMSE | Background-slope R² |",
            "|---|---:|---:|---:|---:|",
        ]
        for name in p["model_order"]:
            m = statistics["metrics"].get(name)
            if m:
                r2 = "undefined" if m["r2"][5] is None else f"{m['r2'][5]:.6g}"
                lines.append(
                    f"| {name} | {m['score']:.6g} | {m['rmse_SI'][0]:.6g} | "
                    f"{m['rmse_SI'][5]:.6g} | {r2} |"
                )
            else:
                lines.append(f"| {name} | unavailable | — | — | — |")
        lines += [
            "",
            f"{'描述性排名' if zh else 'Descriptive ranking'}: "
            + " → ".join(statistics["ranking"]),
            "",
            "## 逐组删除检查" if zh else "## Single-group deletion",
            "",
            "| Model pair | Full score difference, first − second | Status |",
            "|---|---:|---|",
        ]
        for r in statistics["pair_stability"]:
            lines.append(
                f"| {r['first']} / {r['second']} | "
                f"{r['full_score_difference_first_minus_second']:.6g} | {r['status']} |"
            )
        lines += [
            "",
            "## 全行状态" if zh else "## All-row statuses",
            "",
            "| Model | Status | Rows |",
            "|---|---|---:|",
        ]
        for name in p["model_order"]:
            for status, count in p["model_status_counts"][name].items():
                lines.append(f"| {name} | {status} | {count} |")
        lines += [
            "",
            (
                "误差只在共同有限预测行上比较，失败不会以零误差填补；覆盖数另列。"
                "有限非物理解参与误差计算并另有状态，不裁剪。理想谱与固定参考不进入评价。"
                if zh
                else "Errors use common finite predictions; failures are not filled "
                "with zero error. "
                "Coverage is reported separately. Finite nonphysical estimates remain "
                "in metrics and QC, unclipped. "
                "Ideal spectra and fixed references are excluded."
            ),
            "",
            "Source CPU cases / noise draws: " + str(p["source_generation"]),
            "",
            "[All rows](evaluation.csv) · [Six-target metrics](metrics.csv) · "
            "[Frozen protocol](protocol.json) · [Source spectra](simulation/index."
            + lang
            + ".html)",
            "",
        ]
        texts[f"frozen-evaluation.{lang}.md"] = "\n".join(lines)
        texts[f"index.{lang}.html"] = (
            f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><title>{title}</title>'
            "<style>body{font:16px system-ui;max-width:1200px;margin:24px auto;"
            "padding:16px;color:#17324d}img{width:100%;height:auto}"
            "pre{white-space:pre-wrap;line-height:1.5}"
            "a{color:#165d78;margin-right:14px}</style>"
            f"<h1>{title}</h1><p>{html.escape(note)}</p>"
            '<p><a href="evaluation.csv">All rows CSV</a><a href="metrics.csv">SI metrics CSV</a>'
            '<a href="evaluation.npz">NPZ</a><a href="protocol.json">Frozen protocol</a>'
            f'<a href="simulation/index.{lang}.html">CPU spectra</a></p>'
            '<img src="evaluation-summary.png" '
            'alt="Frozen-model errors and group-deletion sensitivity">'
            "<pre>" + html.escape("\n".join(lines[4:])) + "</pre></html>"
        )
    return texts


def _plot(context: dict[str, Any], root: Path) -> None:
    p, a = context["payload"], context["arrays"]
    names, statistics = p["model_order"], p["statistics"]
    colors = ["#17324d", "#137a6f", "#b97312"]
    fig = plt.figure(figsize=(14, 9), layout="constrained")
    grid = fig.add_gridspec(2, 2)
    ax = fig.add_subplot(grid[0, :])
    if statistics["metrics"]:
        x = np.arange(6)
        width = 0.8 / len(names)
        for j, name in enumerate(names):
            ax.bar(
                x + (j - (len(names) - 1) / 2) * width,
                statistics["metrics"][name]["normalized_rmse"],
                width,
                color=colors[j % 3],
                label=name,
            )
        ax.set_xticks(
            x,
            [
                "Excitation T",
                "Upper column",
                "Intrinsic sigma",
                "Source background",
                "Response tilt",
                "Background slope",
            ],
        )
        ax.set_ylabel("RMSE / frozen training target scale")
        ax.legend()
        ax.grid(axis="y", alpha=0.15)
    else:
        ax.text(0.1, 0.5, "No common finite estimates", transform=ax.transAxes)
    ax.set_title("All new requested groups | common finite rows; coverage reported separately")
    slope = fig.add_subplot(grid[1, 0])
    mask = a["common_evaluable_mask"]
    if mask.any():
        actual = a["truth_SI"][mask, 5]
        for j, name in enumerate(names):
            slope.scatter(
                actual,
                a["predictions_SI"][mask, j, 5],
                s=28,
                alpha=0.65,
                color=colors[j % 3],
                label=name,
            )
        bounds = [float(actual.min()), float(actual.max())]
        slope.plot(bounds, bounds, "--", color="#666666", linewidth=1)
    slope.set_xlabel("Configured background slope / 1")
    slope.set_ylabel("Predicted background slope / 1")
    slope.set_title("Background slope | replicates retained")
    slope.grid(alpha=0.15)
    deletion = fig.add_subplot(grid[1, 1])
    rows = statistics["leave_one_group_out"]
    for j, name in enumerate(names):
        deletion.plot(
            np.arange(len(rows)),
            [r["scores"][name] for r in rows],
            "o-",
            color=colors[j % 3],
            label=name,
        )
    deletion.set_xlabel("Omitted physical group index")
    deletion.set_ylabel("Mean normalized RMSE")
    deletion.set_title("Single-group deletion sensitivity | not a confidence interval")
    deletion.grid(alpha=0.15)
    fig.suptitle(
        "Frozen M1 models on new simulation conditions | no refitting; not electron temperature"
    )
    fig.savefig(root / "evaluation-summary.png", dpi=150)
    fig.savefig(root / "evaluation-summary.svg")
    plt.close(fig)


def finish_evaluation(output_directory: str | Path) -> Path:
    root = Path(output_directory).resolve()
    # A completed or partially written evaluation must never be silently overwritten.
    if (root / MANIFEST).exists() or (root / ARRAYS).exists():
        raise ValueError("evaluation output exists; refusing overwrite")
    context = _compute(root)
    for r in context["payload"]["source_records"]:
        if file_sha256(r["path"]) != r["sha256"]:
            raise ValueError("evaluation source changed during prediction")
    texts = _texts(context)
    np.savez_compressed(root / ARRAYS, **context["arrays"])
    for name, content in texts.items():
        (root / name).write_text(content, encoding="utf-8", newline="\n")
    _plot(context, root)
    p = dict(
        context["payload"],
        output_hashes={
            name: file_sha256(root / name)
            for name in [ARRAYS, *texts, "evaluation-summary.png", "evaluation-summary.svg"]
        },
    )
    (root / MANIFEST).write_text(
        json.dumps(p, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return root


def validate_frozen_evaluation(output_directory: str | Path) -> None:
    root = Path(output_directory).resolve()
    p = read_json(root / MANIFEST)
    for r in p["source_records"]:
        if file_sha256(r["path"]) != r["sha256"]:
            raise ValueError("evaluation source hash mismatch: " + r["role"])
    context = _compute(root)
    if {k: v for k, v in p.items() if k != "output_hashes"} != context["payload"]:
        raise ValueError("evaluation metadata replay mismatch")
    texts = _texts(context)
    expected = {ARRAYS, *texts, "evaluation-summary.png", "evaluation-summary.svg"}
    if set(p["output_hashes"]) != expected:
        raise ValueError("evaluation output inventory mismatch")
    for name, digest in p["output_hashes"].items():
        if file_sha256(root / name) != digest:
            raise ValueError("evaluation output hash mismatch: " + name)
    with np.load(root / ARRAYS, allow_pickle=False) as a:
        if set(a.files) != set(context["arrays"]):
            raise ValueError("evaluation array inventory mismatch")
        for name, value in context["arrays"].items():
            saved = a[name]
            if name == "predictions_SI":
                scale = np.array(p["common_training_scale_SI"])
                match = saved.shape == value.shape and np.allclose(
                    saved / scale, value / scale, rtol=0, atol=REPLAY_ATOL, equal_nan=True
                )
            else:
                match = (
                    np.array_equal(saved, value, equal_nan=True)
                    if saved.dtype.kind != "U"
                    else np.array_equal(saved, value)
                )
            if not match:
                raise ValueError("evaluation prediction/array replay mismatch: " + name)
    for name, content in texts.items():
        if (root / name).read_text(encoding="utf-8") != content:
            raise ValueError("evaluation report replay mismatch: " + name)
