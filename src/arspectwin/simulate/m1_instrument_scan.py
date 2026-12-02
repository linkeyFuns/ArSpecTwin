"""Instrument-bound preset diagnostics on saved native pixels; never propagate or fit."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.simulate import m1_instrument_job as jobs
from arspectwin.simulate import m1_parameter_scan as golden
from arspectwin.simulate.m1_operating_sweep import M1OperatingScenario
from arspectwin.simulate.m1_simulation_job import SPEC_NAME, STATE_NAME, _canonical

DIRECTORY = golden.DIRECTORY
STATE = golden.STATE
MANIFEST = golden.MANIFEST
METHOD = "instrument_bound_preset_native_pixel_windows_without_fitting"
OUTPUTS = {
    MANIFEST,
    "line-windows.csv",
    "scan-comparison.png",
    "scan-response.zh.md",
    "scan-response.en.md",
}


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text("utf-8")))


def _source(path: Path) -> dict[str, str]:
    return dict(path=str(path.resolve()), sha256=file_sha256(path))


def _check_sources(records: list[dict[str, str]]) -> None:
    for record in records:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("instrument scan source hash mismatch: " + record["path"])


def _preset(job: Path, state: dict[str, Any]) -> golden.M1ScanRequest:
    admission = _read(job / "web-submission.manifest.json")
    clean = {k: v for k, v in admission.items() if k != "content_sha256"}
    if (
        admission["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest()
        or admission["job_id"] != state["job_id"]
        or admission["request_kind"] != "scan"
        or admission["job_input_manifest_sha256"] != state["input_manifest_sha256"]
    ):
        raise ValueError("instrument scan requires a frozen preset admission")
    request = golden.M1ScanRequest.model_validate(admission["scan_request"])
    batch = golden.scan_batch(request)
    expected = [M1OperatingScenario(scenario_id="reference", group="reference")]
    expected.extend(
        M1OperatingScenario.model_validate(
            dict(
                scenario_id=f"case_{i + 1:03d}",
                group=request.axis,
                **case,
            )
        )
        for i, case in enumerate(batch["cases"])
    )
    config = jobs.load_request(job).operating_sweep
    if (
        _canonical(batch) != _canonical(admission["parameters"])
        or config.random_seed != request.random_seed
        or config.noisy_replicates != request.noisy_replicates
        or tuple(expected) != config.scenarios
    ):
        raise ValueError("instrument preset/request replay mismatch")
    return request


def _line_context(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    roles = {r["role"]: r for r in payload["source_records"]}
    bound = [roles[key] for key in ("atomic_snapshot", "line_selection")]
    _check_sources(bound)
    atomic = load_atomic_snapshot(bound[0]["path"])
    lines = sorted(
        match_line_selection(atomic.snapshot, load_line_selection(bound[1]["path"])),
        key=lambda line: line.wavelength_nm,
    )
    records = [
        dict(
            transition_id=line.transition_id,
            wavelength_m=line.wavelength_nm * 1e-9,
            wavelength_medium=line.wavelength_medium,
        )
        for line in lines
    ]
    if not records or {r["wavelength_medium"] for r in records} != {
        payload["instrument_profile"]["wavelength_medium"]
    }:
        raise ValueError("instrument and selected-line wavelength media must agree")
    return records, [_source(Path(r["path"])) for r in bound]


def native_window_records(
    payload: dict[str, Any],
    arrays: dict[str, np.ndarray],
    lines: list[dict[str, Any]],
    pixel_edges_m: np.ndarray,
) -> list[dict[str, Any]]:
    """Use the unchanged golden sum and retain effective whole-pixel boundaries explicitly."""
    x = arrays["pixel_centers_m"]
    edges = np.asarray(pixel_edges_m)
    if (
        edges.shape != (len(x) + 1,)
        or not np.isfinite(edges).all()
        or not np.all(np.diff(edges) > 0)
        or not np.all((edges[:-1] < x) & (x < edges[1:]))
    ):
        raise ValueError("native pixel-edge alignment mismatch")
    cases, samples = payload["case_records"], payload["sample_records"]
    exposure = np.asarray([r["exposure_s"] for r in cases], float)
    if (
        arrays["cpu_expected_counts"].shape[0] != len(cases)
        or arrays["sampled_counts"].shape[0] != len(samples)
        or any(
            type(r["case_index"]) is not int
            or not 0 <= r["case_index"] < len(cases)
            or r["case_id"] != cases[r["case_index"]]["case_id"]
            for r in samples
        )
    ):
        raise ValueError("instrument scan case/sample alignment mismatch")
    centers = np.asarray([r["wavelength_m"] for r in lines])
    half = golden.CORE_HALF_WIDTH_M
    ideal = golden.window_response(
        x,
        arrays["cpu_expected_counts"],
        np.broadcast_to(~arrays["bad_pixel_mask"], arrays["cpu_expected_counts"].shape),
        exposure,
        centers,
        half,
    )
    observed = golden.window_response(
        x,
        arrays["sampled_counts"],
        arrays["usable_mask"],
        np.asarray([exposure[r["case_index"]] for r in samples]),
        centers,
        half,
    )
    reference = [i for i, row in enumerate(cases) if row["case_id"] == "reference"]
    if len(reference) != 1:
        raise ValueError("instrument scan requires exactly one reference")
    indices = [np.flatnonzero(np.abs(x - center) <= half) for center in centers]
    rows = []
    for kind, records, windows in (
        ("cpu_ideal", cases, ideal),
        ("saved_observation", samples, observed),
    ):
        for ri, (record, values) in enumerate(zip(records, windows, strict=True)):
            ci = ri if kind == "cpu_ideal" else record["case_index"]
            for li, (line, value) in enumerate(zip(lines, values, strict=True)):
                value = dict(value)
                if record["status"] not in {"ready", "sampled", "saturation_limited"}:
                    value.update(status="upstream_failed", sum_counts=None, rate_counts_s=None)
                denominator = ideal[reference[0]][li]["rate_counts_s"]
                baseline_ok = (
                    cases[reference[0]]["status"] in {"ready", "saturation_limited"}
                    and denominator is not None
                    and denominator > 0
                )
                ratio = (
                    value["rate_counts_s"] / denominator
                    if (value["rate_counts_s"] is not None and baseline_ok)
                    else None
                )
                if ratio is not None and not np.isfinite(ratio):
                    ratio = None
                selected = indices[li]
                rows.append(
                    dict(
                        kind=kind,
                        record_index=ri,
                        case_index=ci,
                        case_id=record["case_id"],
                        draw_index=record.get("draw_index"),
                        noise_mode=record.get("noise_mode", "ideal"),
                        upstream_status=record["status"],
                        exposure_s=float(exposure[ci]),
                        line_index=li,
                        transition_id=line["transition_id"],
                        wavelength_m=float(centers[li]),
                        window_lower_m=float(centers[li] - half),
                        window_upper_m=float(centers[li] + half),
                        native_lower_m=float(edges[selected[0]]) if len(selected) else None,
                        native_upper_m=float(edges[selected[-1] + 1]) if len(selected) else None,
                        pixel_width_m=float(np.diff(edges)[selected[0]]) if len(selected) else None,
                        reference_rate_ratio=ratio,
                        ratio_status="ready"
                        if ratio is not None
                        else "invalid_reference"
                        if not baseline_ok
                        else "window_unavailable",
                        **value,
                    )
                )
    return rows


def build_instrument_scan(job_directory: Path) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    job = job_directory.resolve()
    state = jobs.validate_instrument_job(job)  # One physical gate, not per browser poll.
    if state["status"] != "completed":
        raise ValueError("completed instrument CPU job required")
    request = _preset(job, state)
    manifest = job / "outputs/m1-operating-sweep.manifest.json"
    array_path = job / "outputs/m1-operating-sweep.npz"
    payload = _read(manifest)
    lines, atomic_bindings = _line_context(payload)
    instrument_request = jobs.load_request(job)
    instrument = load_general_spectrometer_config(instrument_request.instrument_config)
    with np.load(array_path, allow_pickle=False) as stored:
        arrays = {key: stored[key].copy() for key in stored.files}
    records = native_window_records(payload, arrays, lines, instrument.model.pixel_edges_m)
    sources = [
        _source(job / name)
        for name in (SPEC_NAME, STATE_NAME, "operating.config.json", "web-submission.manifest.json")
    ]
    sources += [
        _source(path)
        for path in (
            manifest,
            array_path,
            instrument.path,
            Path(__file__),
            Path(golden.__file__),
            Path(jobs.__file__),
        )
    ]
    sources += atomic_bindings
    result = dict(
        schema_version="1.0.0",
        method=METHOD,
        job_id=state["job_id"],
        job_directory=str(job),
        profile_id=instrument_request.profile_id,
        axis=request.axis,
        scan_request=request.model_dump(mode="json"),
        instrument_profile=payload["instrument_profile"],
        created_utc=datetime.now(UTC).isoformat(),
        core_half_width_m=golden.CORE_HALF_WIDTH_M,
        wavelength_medium=instrument.config.wavelength_medium,
        line_inventory=lines,
        atomic_sources=payload["atomic_sources"],
        selection_review_status=payload["selection_review_status"],
        source_bindings=sources,
        case_records=payload["case_records"],
        sample_records=payload["sample_records"],
        line_count=len(lines),
        records=records,
        window_status_counts=dict(sorted(Counter(r["status"] for r in records).items())),
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
        scope=(
            "whole native pixels with centers inside ±0.45 nm; background/dark included; "
            "effective edges vary by detector; no radiance fit or electron-temperature estimate"
        ),
        output_hashes={},
    )
    _check_sources(sources)
    return result, arrays


def _csv(payload: dict[str, Any]) -> bytes:
    stream = io.StringIO(newline="")
    # Canonical JSON sorts object keys; CSV must not depend on insertion order.
    writer = csv.DictWriter(stream, fieldnames=sorted(payload["records"][0]))
    writer.writeheader()
    writer.writerows(payload["records"])
    return stream.getvalue().encode("utf-8")


def _markdown(payload: dict[str, Any], language: str) -> str:
    info = payload["instrument_profile"]
    text = (
        "# 多仪器单参数扫描与谱线窗口\n\n"
        "窗口含源背景与暗计数，不是孤立谱线辐亮度。按像素中心落在谱线中心 ±0.45 nm 内，"
        "选择完整原像素求和；不插值、不扣背景、不拟合。CSV 同时记录请求窗口和实际像素边界。"
        "不同仪器的实际积分区间可能不同，不能把窗口求和直接等同同波段的连续积分。"
        "计数率除以各工况曝光；相对比值只以本仪器、本任务的 CPU 基准为分母。"
        "理想记录是饱和前线性计数；观测使用保存的饱和／坏像素掩码。"
        "失败及不可用窗口保留空值与状态，不当作零；含噪重复不是置信区间。"
        "激发温度不是电子温度。\n\n"
        if language == "zh"
        else "# Instrument-bound one-factor scans and line windows\n\n"
        "Window sums include continuum and dark, not isolated line radiance. Sum whole native "
        "pixels whose centers lie within ±0.45 nm; no interpolation, background subtraction "
        "or fit. "
        "CSV records requested bounds and effective pixel edges. Actual integration intervals "
        "differ across detectors. Divide by each exposure; ratios use this job/instrument's ideal "
        "reference only. Ideals are pre-saturation linear counts; observations use saved masks. "
        "Unavailable/failed windows retain status and nulls, never zeros. Draws are not confidence "
        "intervals; excitation temperature is not electron temperature.\n\n"
    )
    text += (
        f"Profile: `{payload['profile_id']}` · axis: `{payload['axis']}` · "
        f"job: `{payload['job_id']}`\n\n"
        f"Model: `{info['model_id']}` · {info['pixel_count']} pixels · "
        f"{payload['line_count']} selected lines · {len(payload['records'])} window slots\n\n"
        "![Saved CPU comparison](scan-comparison.png)\n\n"
        "[CSV](line-windows.csv) · [Manifest](scan-response.manifest.json)\n"
    )
    return text


def _inventory(root: Path) -> dict[str, str]:
    result = {}
    for path in root.iterdir():
        if path.name == STATE or path.name == "scan-response.pending.json":
            continue
        if path.is_symlink() or not path.is_file() or path.parent.resolve() != root.resolve():
            raise ValueError("instrument scan artifact escape")
        result[path.name] = file_sha256(path)
    return result


def save_instrument_scan(job_directory: Path) -> dict[str, Any]:
    job = job_directory.resolve()
    root = job / DIRECTORY
    root.mkdir(exist_ok=False)
    state: dict[str, Any] = dict(
        schema_version="1.0.0",
        method=METHOD,
        job_id=job.name,
        job_directory=str(job),
        profile_id=None,
        status="running",
        artifacts={},
        error=None,
        duration_s=None,
    )
    golden._write_state(root, state)
    started = perf_counter()
    try:
        payload, arrays = build_instrument_scan(job)
        state["profile_id"] = payload["profile_id"]
        (root / "line-windows.csv").write_bytes(_csv(payload))
        golden._figure(payload, arrays, root / "scan-comparison.png")
        for language in ("zh", "en"):
            (root / f"scan-response.{language}.md").write_bytes(
                _markdown(payload, language).encode("utf-8")
            )
        _check_sources(payload["source_bindings"])
        payload["output_hashes"] = _inventory(root)
        (root / MANIFEST).write_bytes(_canonical(payload) + b"\n")
        state["status"] = "completed"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state.update(artifacts=_inventory(root), duration_s=perf_counter() - started)
    golden._write_state(root, state)
    return state


def inspect_instrument_scan(root: Path) -> dict[str, Any]:
    state = _read(root / STATE)
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    if (
        root.is_symlink()
        or state["method"] != METHOD
        or state["schema_version"] != "1.0.0"
        or state["job_id"] != root.parent.name
        or state["job_directory"] != str(root.parent.resolve())
        or state["status"] not in {"running", "completed", "failed"}
        or state["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest()
    ):
        raise ValueError("instrument scan state identity/checksum mismatch")
    if state["status"] != "running":
        if (
            state["artifacts"] != _inventory(root)
            or not np.isfinite(state["duration_s"])
            or state["duration_s"] < 0
        ):
            raise ValueError("instrument scan output hash mismatch")
        if state["status"] == "failed" and not state["error"]:
            raise ValueError("failed instrument scan must retain its error")
        if state["status"] == "completed":
            if set(state["artifacts"]) != OUTPUTS or state["error"] is not None:
                raise ValueError("instrument scan complete artifact inventory mismatch")
            payload = _read(root / MANIFEST)
            if (
                payload["method"] != METHOD
                or payload["job_id"] != state["job_id"]
                or payload["job_directory"] != state["job_directory"]
                or payload["profile_id"] != state["profile_id"]
                or payload["output_hashes"]
                != {k: v for k, v in state["artifacts"].items() if k != MANIFEST}
            ):
                raise ValueError("instrument scan manifest/state binding mismatch")
    return state


def read_instrument_scan(root: Path) -> dict[str, Any]:
    state = inspect_instrument_scan(root)
    if state["status"] != "completed":
        raise ValueError("completed instrument scan response required")
    return _read(root / MANIFEST)


def validate_instrument_scan(root: Path) -> dict[str, Any]:
    payload = read_instrument_scan(root)
    _check_sources(payload["source_bindings"])
    rebuilt, _ = build_instrument_scan(root.parent)
    exclude = {"created_utc", "output_hashes"}
    if {k: v for k, v in payload.items() if k not in exclude} != {
        k: v for k, v in rebuilt.items() if k not in exclude
    } or (root / "line-windows.csv").read_bytes() != _csv(payload):
        raise ValueError("instrument scan numerical replay mismatch")
    for language in ("zh", "en"):
        if (root / f"scan-response.{language}.md").read_text("utf-8") != _markdown(
            payload, language
        ):
            raise ValueError("instrument scan Markdown replay mismatch")
    return inspect_instrument_scan(root)
