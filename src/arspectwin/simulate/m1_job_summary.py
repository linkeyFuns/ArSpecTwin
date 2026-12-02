"""Read-only job aggregation into independent, durable simulation/inference snapshots."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import EV_TO_K, TARGET_NAMES, TARGET_UNITS
from arspectwin.learn import m1_job_prediction as inference
from arspectwin.simulate.m1_simulation_job import (
    SPEC_NAME,
    STATE_NAME,
    _canonical,
    inspect_m1_simulation_job,
)

SIMULATION_DIRECTORY = "batch-summary.simulation.v0.1.0"
PREDICTION_DIRECTORY = "batch-summary.predicted.v0.1.0"
MANIFEST = "job-summary.manifest.json"
STATE = "summary.state.json"


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _source(path: Path) -> dict[str, str]:
    return dict(path=str(path.resolve()), sha256=file_sha256(path))


def _check_sources(records: list[dict[str, str]]) -> None:
    for r in records:
        if file_sha256(r["path"]) != r["sha256"]:
            raise ValueError("summary source hash changed: " + r["path"])


def target_statistics(
    estimates_SI: Any, configured_truth_SI: Any, records: list[dict[str, Any]]
) -> dict[str, Any]:
    """Per-case metrics only, with explicit denominators and excluded status counts."""
    estimate, truth = np.asarray(estimates_SI), np.asarray(configured_truth_SI)
    if estimate.ndim != 2 or truth.shape != estimate.shape or len(records) != len(estimate):
        raise ValueError("statistics row/target alignment mismatch")
    accepted = np.asarray(
        [r["status"] in {"predicted", "predicted_with_warnings"} for r in records], dtype=bool
    )
    finite = np.isfinite(estimate).all(axis=1) & np.isfinite(truth).all(axis=1)
    eligible = accepted & finite
    difference = estimate[eligible] - truth[eligible]
    n = int(eligible.sum())
    blank = [None] * estimate.shape[1]
    return dict(
        status_counts=dict(Counter(r["status"] for r in records)),
        warning_row_count=sum(bool(r["warnings"]) for r in records),
        metric_row_count=n,
        metric_nonfinite_rejection_count=int((accepted & ~finite).sum()),
        mean_error_SI=np.mean(difference, axis=0).tolist() if n else blank,
        mae_SI=np.mean(np.abs(difference), axis=0).tolist() if n else blank,
        rmse_SI=np.sqrt(np.mean(difference**2, axis=0)).tolist() if n else blank,
    )


def build_job_summary(
    job_directory: str | Path, *, prediction_directory: str | Path | None = None
) -> dict[str, Any]:
    """Inspect saved artifacts without running models, physics, or random draws."""
    job = Path(job_directory).resolve()
    state = inspect_m1_simulation_job(job)
    if state["status"] not in {"completed", "failed"}:
        raise ValueError("terminal simulation job required for summary")
    config = _read(job / "operating.config.json")
    sources = [_source(job / n) for n in (SPEC_NAME, STATE_NAME, "operating.config.json")]
    sources += [_source(Path(__file__))]
    path = job / "outputs/m1-operating-sweep.manifest.json"
    payload = _read(path) if path.is_file() else {}
    if payload:
        if not any(
            r["path"] == "outputs/m1-operating-sweep.manifest.json" for r in state["artifacts"]
        ):
            raise ValueError("operating manifest is not in the checked job inventory")
        sources.append(_source(path))
    cases, observations = payload.get("case_records", []), payload.get("sample_records", [])
    if cases and len(cases) != len(config["scenarios"]):
        raise ValueError("summary case count mismatch")
    prediction, prediction_state = None, {"status": "not_requested", "error": None}
    if prediction_directory is not None:
        prediction_root = Path(prediction_directory).resolve()
        prediction_state = inference.inspect_job_prediction(prediction_root)
        inputs = _read(prediction_root / inference.INPUTS)
        if inputs["job_directory"] != str(job) or prediction_state["job_id"] != state["job_id"]:
            raise ValueError("prediction/summary job mismatch")
        sources += [_source(prediction_root / n) for n in (inference.STATE, inference.INPUTS)]
        if prediction_state["status"] == "completed":
            prediction = inference.read_job_prediction(prediction_root)
            if (
                prediction["sample_records"] != observations
                or prediction["target_names"] != list(TARGET_NAMES)
                or prediction["target_units"] != list(TARGET_UNITS)
            ):
                raise ValueError("prediction/summary observation or target mismatch")
            sources += [
                _source(prediction_root / n) for n in (inference.MANIFEST, inference.ARRAYS)
            ]
    rows = []
    for ci, scenario in enumerate(config["scenarios"]):
        actual = cases[ci] if cases else None
        if actual is not None and actual["case_id"] != scenario["scenario_id"]:
            raise ValueError("summary case identity mismatch")
        indices = [i for i, r in enumerate(observations) if r["case_index"] == ci]
        if any(observations[i]["case_id"] != scenario["scenario_id"] for i in indices):
            raise ValueError("summary observation identity mismatch")
        truth = None
        if actual is not None and "truth_physical" in actual:
            truth = np.asarray(actual["truth_physical"], dtype=float).copy()
            if truth.shape != (6,) or not np.isfinite(truth).all():
                raise ValueError("summary configured truth shape/value mismatch")
            truth[0] *= EV_TO_K
            truth = truth.tolist()
        metrics = {}
        if prediction is not None:
            if truth is None:
                raise ValueError("prediction has no configured case truth")
            expected = np.broadcast_to(truth, (len(indices), 6))
            saved_truth = np.asarray(prediction["configured_truth_SI"])[indices]
            if not np.array_equal(saved_truth, expected):
                raise ValueError("prediction/summary configured truth mismatch")
            estimates = np.asarray(prediction["predictions_SI"], dtype=float)
            for mi, name in enumerate(prediction["model_order"]):
                records = [prediction["records"][name][i] for i in indices]
                metrics[name] = target_statistics(estimates[indices, mi], saved_truth, records)
        rows.append(
            dict(
                case_index=ci,
                case_id=scenario["scenario_id"],
                group=scenario["group"],
                requested_parameters={
                    k: v for k, v in scenario.items() if k not in {"scenario_id", "group"}
                },
                status=actual["status"] if actual else "not_recorded",
                error_type=actual.get("error_type") if actual else None,
                error_message=actual.get("error_message") if actual else None,
                configured_truth_SI=truth,
                exposure_s=actual.get("exposure_s") if actual else None,
                peak_expected_counts=actual.get("peak_expected_counts") if actual else None,
                coarse_fine_relative_l2=actual.get("coarse_fine_relative_l2") if actual else None,
                expected_sample_count=1 + config["noisy_replicates"],
                recorded_sample_count=len(indices),
                sample_status_counts=dict(Counter(observations[i]["status"] for i in indices)),
                noisy_record_count=sum(observations[i]["noise_mode"] != "off" for i in indices),
                predictions=metrics,
            )
        )
    return dict(
        schema_version="1.0.0",
        job_id=state["job_id"],
        simulation_status=state["status"],
        simulation_error=state["error"],
        prediction_status=prediction_state["status"],
        prediction_error=prediction_state.get("error"),
        case_count=len(rows),
        expected_sample_count=sum(r["expected_sample_count"] for r in rows),
        recorded_sample_count=len(observations),
        case_records=rows,
        sample_records=observations,
        case_status_counts=dict(Counter(r["status"] for r in rows)),
        sample_status_counts=dict(Counter(r["status"] for r in observations)),
        model_order=prediction["model_order"] if prediction is not None else [],
        target_names=list(TARGET_NAMES),
        target_units=list(TARGET_UNITS),
        source_records=sources,
        excitation_eV_to_K=EV_TO_K,
        created_utc=datetime.now(UTC).isoformat(),
        new_training_fit_count=0,
        new_physical_simulation_count=0,
        new_noise_draw_count=0,
        scope=(
            "saved snapshot; per-case development diagnostics, "
            "not global model accuracy or uncertainty"
        ),
    )


def _texts(p: dict[str, Any]) -> dict[str, str]:
    case_stream, metric_stream = io.StringIO(newline=""), io.StringIO(newline="")
    cw, mw = (
        csv.writer(case_stream, lineterminator="\n"),
        csv.writer(metric_stream, lineterminator="\n"),
    )
    cw.writerow(
        [
            "case_id",
            "status",
            "exposure_s",
            "expected_samples",
            "recorded_samples",
            "sample_status_counts",
            "peak_expected_counts",
            "coarse_fine_relative_l2",
            *TARGET_NAMES,
        ]
    )
    mw.writerow(
        [
            "case_id",
            "model_id",
            "target",
            "unit",
            "metric_row_count",
            "warning_row_count",
            "status_counts",
            "mean_error_SI",
            "mae_SI",
            "rmse_SI",
        ]
    )
    for r in p["case_records"]:
        cw.writerow(
            [
                r["case_id"],
                r["status"],
                r["exposure_s"],
                r["expected_sample_count"],
                r["recorded_sample_count"],
                json.dumps(r["sample_status_counts"], sort_keys=True),
                r["peak_expected_counts"],
                r["coarse_fine_relative_l2"],
                *(r["configured_truth_SI"] or [None] * 6),
            ]
        )
        for model, metrics in r["predictions"].items():
            for k, target in enumerate(TARGET_NAMES):
                mw.writerow(
                    [
                        r["case_id"],
                        model,
                        target,
                        TARGET_UNITS[k],
                        metrics["metric_row_count"],
                        metrics["warning_row_count"],
                        json.dumps(metrics["status_counts"], sort_keys=True),
                        metrics["mean_error_SI"][k],
                        metrics["mae_SI"][k],
                        metrics["rmse_SI"][k],
                    ]
                )
    texts = {"cases.csv": case_stream.getvalue(), "metrics.csv": metric_stream.getvalue()}

    def format_value(value: Any) -> str:
        return "—" if value is None else format(value, ".8g")

    for lang in ("zh", "en"):
        zh = lang == "zh"
        lines = [
            "# 批量工况保存结果汇总" if zh else "# Saved batch-case summary",
            "",
            (
                "只读汇总，不重跑模拟或模型。激发温度不是电子温度；开发批次不代表总体精度。"
                "无效、排除与非物理状态保留，但不进入偏差统计。n=1 的 RMSE 只是一次绝对偏差，"
                "不是误差条或置信区间。"
                if zh
                else "Read-only aggregation; no simulation or model rerun. "
                "Excitation temperature is not "
                "electron temperature. Development batches do not establish global accuracy. "
                "Excluded, failed and nonphysical statuses are retained but omitted from metrics. "
                "For n=1, RMSE is a single absolute error, "
                "not uncertainty or a confidence interval."
            ),
            "",
            f"Job: `{p['job_id']}`",
            "",
            f"Simulation: {p['simulation_status']}; prediction: {p['prediction_status']}",
            "",
            f"Cases: {p['case_count']}; expected slots: {p['expected_sample_count']}; "
            f"recorded: {p['recorded_sample_count']}",
            "",
            "| Case | QC | Exposure / s | Recorded / expected | Sample status |",
            "|---|---|---:|---:|---|",
        ]
        for r in p["case_records"]:
            lines.append(
                f"| {r['case_id']} | {r['status']} | {format_value(r['exposure_s'])} | "
                f"{r['recorded_sample_count']} / {r['expected_sample_count']} | "
                f"{r['sample_status_counts']} |"
            )
        lines += [
            "",
            "## 逐工况参数偏差" if zh else "## Per-case target errors",
            "",
            "| Case | Model | Target | SI unit | n | Mean estimate−truth | MAE | RMSE |",
            "|---|---|---|---|---:|---:|---:|---:|",
        ]
        for r in p["case_records"]:
            for model, metrics in r["predictions"].items():
                for k, target in enumerate(TARGET_NAMES):
                    lines.append(
                        f"| {r['case_id']} | {model} | {target} | {TARGET_UNITS[k]} | "
                        f"{metrics['metric_row_count']} | "
                        + " | ".join(
                            format_value(metrics[key][k])
                            for key in ("mean_error_SI", "mae_SI", "rmse_SI")
                        )
                        + " |"
                    )
        for kind in ("simulation_error", "prediction_error"):
            if p[kind] is not None:
                lines += ["", f"{kind}: `{json.dumps(p[kind], ensure_ascii=False)}`"]
        lines += [
            "",
            "New fits / simulations / noise draws in aggregation: **0 / 0 / 0**.",
            "",
            "cases.csv / metrics.csv / job-summary.manifest.json retain inputs, counts and errors.",
            "",
        ]
        texts[f"job-summary.{lang}.md"] = "\n".join(lines)
    return texts


def _save_state(root: Path, state: dict[str, Any]) -> dict[str, Any]:
    state = {k: v for k, v in state.items() if k != "content_sha256"}
    state["updated_utc"] = datetime.now(UTC).isoformat()
    state["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(state)).hexdigest()
    temporary = root / "summary.state.tmp"
    temporary.write_bytes(_canonical(state) + b"\n")
    temporary.replace(root / STATE)
    return state


def save_job_summary(
    job_directory: str | Path,
    output_directory: str | Path,
    *,
    prediction_directory: str | Path | None = None,
) -> dict[str, Any]:
    job, root = Path(job_directory).resolve(), Path(output_directory).resolve()
    if (
        job.is_relative_to(root)
        or root.is_relative_to(job / "outputs")
        or root.is_relative_to(job / inference.SIDECAR)
    ):
        raise ValueError("summary must not overlap immutable simulation or prediction outputs")
    if root.exists():
        raise ValueError("summary directory exists; refusing overwrite")
    root.mkdir(parents=True, exist_ok=False)
    state = _save_state(
        root,
        dict(schema_version="1.0.0", job_id=job.name, status="running", error=None, artifacts={}),
    )
    try:
        p = build_job_summary(job, prediction_directory=prediction_directory)
        _check_sources(p["source_records"])
        texts = _texts(p)
        for name, content in texts.items():
            (root / name).write_text(content, encoding="utf-8", newline="\n")
        _check_sources(p["source_records"])
        p["output_hashes"] = {n: file_sha256(root / n) for n in texts}
        (root / MANIFEST).write_bytes(_canonical(p) + b"\n")
        state.update(
            job_id=p["job_id"],
            status="completed",
            artifacts={**p["output_hashes"], MANIFEST: file_sha256(root / MANIFEST)},
        )
    except BaseException as error:
        state.update(
            status="failed",
            error=dict(type=type(error).__name__, message=str(error)),
            artifacts={
                f.name: file_sha256(f) for f in root.iterdir() if f.is_file() and f.name != STATE
            },
        )
        _save_state(root, state)
        if not isinstance(error, Exception):
            raise
        return state
    return _save_state(root, state)


def inspect_job_summary(output_directory: str | Path) -> dict[str, Any]:
    root = Path(output_directory).resolve()
    state = _read(root / STATE)
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    if state["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest():
        raise ValueError("summary state hash mismatch")
    for name, digest in state["artifacts"].items():
        path = root / name
        if (
            path.is_symlink()
            or not path.resolve().is_relative_to(root)
            or file_sha256(path) != digest
        ):
            raise ValueError("summary output hash mismatch")
    return state


def read_job_summary(output_directory: str | Path) -> dict[str, Any]:
    root = Path(output_directory).resolve()
    if inspect_job_summary(root)["status"] != "completed":
        raise ValueError("completed summary required")
    return _read(root / MANIFEST)
