"""Bounded one-factor presets and source-bound detector-window diagnostics.

This is read-only postprocessing of CPU artifacts, not a new physical model.
Window sums include background and dark counts; they are not isolated line radiance.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import Field

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import (
    SPEC_NAME,
    STATE_NAME,
    _canonical,
    validate_m1_simulation_job,
)

DIRECTORY = "scan-response.v0.1.0"
STATE = "scan-response.state.json"
MANIFEST = "scan-response.manifest.json"
CORE_HALF_WIDTH_M = 4.5e-10  # Software analysis window, not a measured physical width.
PRESETS: dict[str, dict[str, Any]] = {
    "temperature": {"field": "temperature_factor", "values": [0.9, 1.1]},
    "column_density": {"field": "column_density_factor", "values": [0.5, 1.5]},
    "width": {"field": "width_factor", "values": [0.75, 1.5]},
    "exposure": {"field": "exposure_factor", "values": [0.6, 1.4]},
}


class M1ScanRequest(StrictModel):
    axis: Literal["temperature", "column_density", "width", "exposure"]
    noisy_replicates: int = Field(default=1, ge=0, le=3, strict=True)
    random_seed: int = Field(default=202610033, ge=0, le=2**32 - 1, strict=True)


def scan_batch(request: M1ScanRequest) -> dict[str, Any]:
    """Reference factor 1 is added by the workbench, never duplicated in requested cases."""
    preset = PRESETS[request.axis]
    cases = []
    for value in preset["values"]:
        case = dict(
            temperature_factor=1.0,
            column_density_factor=1.0,
            width_factor=1.0,
            background_amplitude_factor=1.0,
            exposure_factor=1.0,
            response_tilt_fraction=None,
            background_slope_fraction=None,
        )
        case[preset["field"]] = value
        cases.append(case)
    return dict(
        cases=cases, noisy_replicates=request.noisy_replicates, random_seed=request.random_seed
    )


def window_response(
    pixel_centers_m: np.ndarray,
    counts: np.ndarray,
    usable_mask: np.ndarray,
    exposure_s: np.ndarray,
    line_centers_m: np.ndarray,
    core_half_width_m: float = CORE_HALF_WIDTH_M,
) -> list[list[dict[str, Any]]]:
    """Sum whole native pixels once, without trapz, baseline fit, or clipping.

    Invalid windows remain as null-valued status-bearing slots. Negative finite
    sums are retained (possible for read-noise observations).
    """
    x = np.asarray(pixel_centers_m, dtype=float)
    y, mask, exposure = np.asarray(counts), np.asarray(usable_mask), np.asarray(exposure_s)
    centers = np.asarray(line_centers_m, dtype=float)
    if (
        x.ndim != 1
        or len(x) < 2
        or not np.isfinite(x).all()
        or not np.all(np.diff(x) > 0)
        or y.ndim != 2
        or y.shape[1] != len(x)
        or mask.shape != y.shape
        or mask.dtype != np.bool_
        or exposure.shape != (len(y),)
        or centers.ndim != 1
        or not np.isfinite(centers).all()
        or not np.isfinite(core_half_width_m)
        or core_half_width_m <= 0
    ):
        raise ValueError("window geometry/count/mask/exposure alignment mismatch")
    windows = [np.flatnonzero(np.abs(x - center) <= core_half_width_m) for center in centers]
    result = []
    for row, valid, seconds in zip(y, mask, exposure, strict=True):
        values = []
        for center, indices in zip(centers, windows, strict=True):
            status = "ready"
            if not len(indices) or not x[0] <= center <= x[-1]:
                status = "outside_detector"
            elif center - core_half_width_m < x[0] or center + core_half_width_m > x[-1]:
                status = "incomplete_window"
            elif not np.isfinite(seconds) or seconds <= 0:
                status = "invalid_exposure"
            elif not np.isfinite(row[indices]).all():
                status = "nonfinite_window"
            elif not valid[indices].all():
                status = "incomplete_window"
            summed = float(np.sum(row[indices])) if status == "ready" else None
            rate = summed / float(seconds) if summed is not None else None
            if summed is not None and (
                not np.isfinite(summed) or rate is None or not np.isfinite(rate)
            ):
                status, summed, rate = "nonfinite_sum", None, None
            values.append(
                dict(
                    status=status,
                    pixel_count=len(indices),
                    usable_pixel_count=int(valid[indices].sum()),
                    sum_counts=summed,
                    rate_counts_s=rate,
                )
            )
        result.append(values)
    return result


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _source(path: Path) -> dict[str, str]:
    return dict(path=str(path.resolve()), sha256=file_sha256(path))


def _check_sources(sources: list[dict[str, str]]) -> None:
    for record in sources:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("scan response source changed: " + record["path"])


def _write_state(root: Path, state: dict[str, Any]) -> None:
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    state["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest()
    pending = root / "scan-response.pending.json"
    pending.write_bytes(_canonical(state) + b"\n")
    pending.replace(root / STATE)


def build_scan_response(job_directory: Path) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    job = job_directory.resolve()
    state = validate_m1_simulation_job(job)  # One gate per diagnostic run, never per UI poll.
    if state["status"] != "completed":
        raise ValueError("completed CPU artifacts required for scan response")
    manifest_path = job / "outputs/m1-operating-sweep.manifest.json"
    array_path = job / "outputs/m1-operating-sweep.npz"
    payload = _read(manifest_path)
    roles = {r["role"]: r for r in payload["source_records"]}
    bound = [roles[k] for k in ("atomic_snapshot", "line_selection")]
    _check_sources(bound)
    atomic = load_atomic_snapshot(bound[0]["path"])
    lines = sorted(
        match_line_selection(atomic.snapshot, load_line_selection(bound[1]["path"])),
        key=lambda line: line.wavelength_nm,
    )
    centers = np.asarray([line.wavelength_nm * 1e-9 for line in lines])
    media = {line.wavelength_medium for line in lines}
    if len(media) != 1:
        raise ValueError("mixed line wavelength media")
    with np.load(array_path, allow_pickle=False) as stored:
        arrays = {k: stored[k].copy() for k in stored.files}
    cases, samples = payload["case_records"], payload["sample_records"]
    if arrays["cpu_expected_counts"].shape[0] != len(cases) or arrays["sampled_counts"].shape[
        0
    ] != len(samples):
        raise ValueError("scan case/sample array alignment mismatch")
    exposure = np.asarray([r["exposure_s"] for r in cases], dtype=float)
    if [r["case_id"] for r in cases] != [r["scenario_id"] for r in payload["config"]["scenarios"]]:
        raise ValueError("scan case order mismatch")
    if any(r["case_id"] != cases[r["case_index"]]["case_id"] for r in samples):
        raise ValueError("scan sample/case identity mismatch")
    bad = arrays["bad_pixel_mask"]
    ideal_mask = np.broadcast_to(~bad, arrays["cpu_expected_counts"].shape)
    ideal = window_response(
        arrays["pixel_centers_m"], arrays["cpu_expected_counts"], ideal_mask, exposure, centers
    )
    observed = window_response(
        arrays["pixel_centers_m"],
        arrays["sampled_counts"],
        arrays["usable_mask"],
        np.asarray([exposure[r["case_index"]] for r in samples]),
        centers,
    )
    ref = [i for i, r in enumerate(cases) if r["case_id"] == "reference"]
    if len(ref) != 1:
        raise ValueError("exactly one reference required")
    baseline = ideal[ref[0]]
    rows = []
    for kind, records, windows in (
        ("cpu_ideal", cases, ideal),
        ("saved_observation", samples, observed),
    ):
        for index, (record, values) in enumerate(zip(records, windows, strict=True)):
            ci = index if kind == "cpu_ideal" else record["case_index"]
            upstream_ok = record["status"] in {"ready", "sampled", "saturation_limited"}
            for li, (line, value) in enumerate(zip(lines, values, strict=True)):
                value = dict(value)
                if not upstream_ok:
                    value.update(status="upstream_failed", sum_counts=None, rate_counts_s=None)
                denominator = baseline[li]["rate_counts_s"]
                ratio = (
                    value["rate_counts_s"] / denominator
                    if value["rate_counts_s"] is not None
                    and denominator is not None
                    and denominator > 0
                    else None
                )
                rows.append(
                    dict(
                        kind=kind,
                        record_index=index,
                        case_index=ci,
                        case_id=record["case_id"],
                        draw_index=record.get("draw_index"),
                        noise_mode=record.get("noise_mode", "ideal"),
                        upstream_status=record["status"],
                        exposure_s=float(exposure[ci]),
                        line_index=li,
                        transition_id=line.transition_id,
                        wavelength_m=float(centers[li]),
                        reference_rate_ratio=ratio,
                        **value,
                    )
                )
    sources = [_source(job / n) for n in (SPEC_NAME, STATE_NAME, "operating.config.json")]
    sources += [_source(manifest_path), _source(array_path), _source(Path(__file__))]
    sources += [_source(Path(r["path"])) for r in bound]
    result = dict(
        schema_version="1.0.0",
        job_id=state["job_id"],
        job_directory=str(job),
        method="native_pixel_window_sum_including_background_without_fitting",
        created_utc=datetime.now(UTC).isoformat(),
        core_half_width_m=CORE_HALF_WIDTH_M,
        wavelength_medium=next(iter(media)),
        atomic_sources=payload["atomic_sources"],
        source_bindings=sources,
        case_records=cases,
        sample_records=samples,
        line_count=len(lines),
        records=rows,
        scope=(
            "detector-window counts and counts/s including background and dark; "
            "not line radiance, population, or electron temperature"
        ),
        output_hashes={},
    )
    _check_sources(sources)
    return result, arrays


def _figure(payload: dict[str, Any], arrays: dict[str, np.ndarray], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = ["#203244", "#14678a", "#ad792e"]
    fig, axes = plt.subplots(2, 1, figsize=(10, 7), constrained_layout=True)
    x = arrays["pixel_centers_m"] * 1e9
    keep = (x >= 650) & (x <= 950)
    for ci, case in enumerate(payload["case_records"]):
        axes[0].plot(
            x[keep],
            arrays["cpu_expected_counts"][ci, keep],
            color=colors[ci % 3],
            lw=1,
            label=f"{case['case_id']} ({case['exposure_s']:.3g} s)",
        )
        rows = [r for r in payload["records"] if r["kind"] == "cpu_ideal" and r["case_index"] == ci]
        axes[1].plot(
            [r["wavelength_m"] * 1e9 for r in rows],
            [
                r["reference_rate_ratio"] if r["reference_rate_ratio"] is not None else np.nan
                for r in rows
            ],
            "o-",
            color=colors[ci % 3],
            lw=1,
            ms=4,
            label=case["case_id"],
        )
    axes[0].set_ylabel("Ideal detector counts")
    axes[1].set_ylabel("Window count rate / reference")
    axes[1].axhline(1, color="#aaa", lw=0.7, ls="--")
    for ax in axes:
        ax.set_xlabel(f"{payload['wavelength_medium']} wavelength / nm")
        ax.grid(alpha=0.2)
        ax.legend(fontsize=8)
    fig.suptitle(
        "Ar I one-factor scan — saved CPU artifacts\n"
        "Window sums include background; no line-radiance fit",
        fontsize=12,
    )
    fig.savefig(path, dpi=160)
    plt.close(fig)


def save_scan_response(job_directory: Path) -> dict[str, Any]:
    """Create an independent run-once sidecar; postprocessing failure never changes CPU state."""
    job = job_directory.resolve()
    root = job / DIRECTORY
    root.mkdir(exist_ok=False)
    state: dict[str, Any] = dict(job_id=job.name, status="running", artifacts={}, error=None)
    _write_state(root, state)
    try:
        payload, arrays = build_scan_response(job)
        csv_text = io.StringIO(newline="")
        writer = csv.DictWriter(csv_text, fieldnames=list(payload["records"][0]))
        writer.writeheader()
        writer.writerows(payload["records"])
        (root / "line-windows.csv").write_text(csv_text.getvalue(), encoding="utf-8")
        _figure(payload, arrays, root / "scan-comparison.png")
        for language in ("zh", "en"):
            text = (
                "# 单参数扫描响应\n\n窗口计数含源背景及暗计数，不是孤立谱线辐亮度。"
                "窗口半宽 0.45 nm；完整原像素求和，不插值、不扣背景、不拟合。"
                "计数率 = 窗口计数和 / 曝光时间；比值以本任务 CPU 基准为分母。"
                "失败和遮蔽窗口保留，CSV 空值不代表零；含噪重复不构成置信区间。\n\n"
                if language == "zh"
                else "# One-factor scan response\n\nWindow counts include source background "
                "and dark; they are not isolated line radiance. "
                "Half-width: 0.45 nm. Sum whole native pixels without interpolation, "
                "background subtraction, or fitting. "
                "Rate = window sum / exposure; ratios use this job's ideal reference. "
                "Failed/masked windows are retained; blank CSV values are not zeros. "
                "Noisy draws are not confidence intervals.\n\n"
            )
            text += (
                f"Job: `{job.name}` · {len(payload['case_records'])} cases · "
                f"{payload['line_count']} lines · {len(payload['records'])} window slots\n\n"
                "![CPU comparison](scan-comparison.png)\n\n"
                "[line-windows.csv](line-windows.csv) · "
                "[manifest](scan-response.manifest.json)\n"
            )
            (root / f"scan-response.{language}.md").write_text(text, encoding="utf-8")
        _check_sources(payload["source_bindings"])
        payload["output_hashes"] = {
            p.name: file_sha256(p) for p in root.iterdir() if p.name != STATE
        }
        (root / MANIFEST).write_bytes(_canonical(payload) + b"\n")
        state["status"] = "completed"
    except Exception as error:
        state["status"] = "failed"
        state["error"] = dict(type=type(error).__name__, message=str(error))
    state["artifacts"] = {p.name: file_sha256(p) for p in root.iterdir() if p.name != STATE}
    _write_state(root, state)
    return state


def inspect_scan_response(root: Path) -> dict[str, Any]:
    state = _read(root / STATE)
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    if state["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest():
        raise ValueError("scan response state checksum mismatch")
    for name, digest in state["artifacts"].items():
        path = root / name
        if path.is_symlink() or path.parent != root or file_sha256(path) != digest:
            raise ValueError("scan response output hash mismatch")
    return state


def read_scan_response(root: Path) -> dict[str, Any]:
    state = inspect_scan_response(root)
    if state["status"] != "completed":
        raise ValueError("completed scan response required")
    result = _read(root / MANIFEST)
    if result["job_id"] != state["job_id"] or result["job_directory"] != str(root.parent.resolve()):
        raise ValueError("scan response job binding mismatch")
    return result
