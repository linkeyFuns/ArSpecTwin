"""Saved width-scan diagnostics, not observed-FWHM estimation or inverse fitting."""

from __future__ import annotations

import hashlib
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
from arspectwin.simulate import m1_job_components as components
from arspectwin.simulate import m1_parameter_scan as scans
from arspectwin.simulate.m1_simulation_job import (
    _canonical,
    inspect_m1_simulation_job,
    validate_m1_simulation_job,
)
from arspectwin.spectra.atomic import atomic_m1_line_radiance

DIRECTORY = "width-response.v0.1.0"
STATE = "width-response.state.json"
INPUTS = "width-response.inputs.json"
MANIFEST = "width-response.manifest.json"
FWHM_PER_SIGMA = float(2.0 * np.sqrt(2.0 * np.log(2.0)))
SAMPLING_WARNING_PIXELS = 2.0  # Descriptive display guard, not an identifiability theorem.


def gaussian_width_budget(
    intrinsic_sigma_m: float,
    ilsf_fwhm_m: float,
    pixel_width_m: float,
    *,
    ilsf_enabled: bool = True,
    gaussian_assumption: bool = True,
) -> dict[str, Any]:
    """Stationary Gaussian pre-pixel width budget; no measured width is produced.

    The ILSF-off switch is analytical ablation only: saved CPU curves are not rerun.
    Sensitivity is d log(nominal FWHM)/d log(intrinsic sigma) at fixed ILSF.
    """
    if any(not np.isfinite(v) or v <= 0 for v in (intrinsic_sigma_m, ilsf_fwhm_m, pixel_width_m)):
        raise ValueError("positive finite SI widths required")
    if not np.isfinite(FWHM_PER_SIGMA * intrinsic_sigma_m):
        raise ValueError("intrinsic FWHM overflow")
    row: dict[str, Any] = dict(
        status="ready" if gaussian_assumption else "not_applicable_non_gaussian",
        intrinsic_sigma_m=float(intrinsic_sigma_m),
        intrinsic_fwhm_m=float(FWHM_PER_SIGMA * intrinsic_sigma_m),
        ilsf_fwhm_m=float(ilsf_fwhm_m) if ilsf_enabled else 0.0,
        pixel_width_m=float(pixel_width_m),
        nominal_convolved_fwhm_m=None,
        nominal_fwhm_per_pixel=None,
        intrinsic_log_width_sensitivity=None,
        ilsf_enabled=ilsf_enabled,
        warnings=[],
    )
    if not gaussian_assumption:
        return row
    sigma_ilsf = ilsf_fwhm_m / FWHM_PER_SIGMA if ilsf_enabled else 0.0
    sigma = float(np.hypot(intrinsic_sigma_m, sigma_ilsf))
    fwhm = float(FWHM_PER_SIGMA * sigma)
    if not np.isfinite(fwhm) or not np.isfinite(fwhm / pixel_width_m):
        raise ValueError("Gaussian budget overflow")
    row.update(
        nominal_convolved_fwhm_m=fwhm,
        nominal_fwhm_per_pixel=fwhm / pixel_width_m,
        intrinsic_log_width_sensitivity=float((intrinsic_sigma_m / sigma) ** 2),
    )
    if fwhm / pixel_width_m < SAMPLING_WARNING_PIXELS:
        row["warnings"].append("nominal_fwhm_lt_two_pixels")
    return row


def native_line_metrics(
    pixel_centers_m: np.ndarray,
    line_counts: np.ndarray,
    usable_mask: np.ndarray,
    exposure_s: float,
    line_centers_m: np.ndarray,
) -> dict[str, Any]:
    """Whole-detector sum and native-window peak/sum, without interpolation or fit."""
    x, y, mask = np.asarray(pixel_centers_m), np.asarray(line_counts), np.asarray(usable_mask)
    if y.shape != x.shape or mask.shape != x.shape or mask.dtype != np.bool_:
        raise ValueError("native line-array alignment mismatch")
    if np.any(y[np.isfinite(y)] < 0):
        raise ValueError("negative selected-line expectation")
    windows = scans.window_response(
        x, y[None, :], mask[None, :], np.array([exposure_s]), line_centers_m
    )[0]
    if not np.isfinite(exposure_s) or exposure_s <= 0:
        status = "invalid_exposure"
    elif not np.isfinite(y).all():
        status = "nonfinite_detector"
    elif not mask.all():
        status = "incomplete_detector"
    else:
        status = "ready"
    rate = float(np.sum(y) / exposure_s) if status == "ready" else None
    if rate is not None and not np.isfinite(rate):
        status, rate = "nonfinite_sum", None
    for center, row in zip(line_centers_m, windows, strict=True):
        row["peak_pixel_rate_counts_s"] = None
        if row["status"] == "ready":
            indices = np.flatnonzero(np.abs(x - center) <= scans.CORE_HALF_WIDTH_M)
            row["peak_pixel_rate_counts_s"] = float(np.max(y[indices]) / exposure_s)
            if not np.isfinite(row["peak_pixel_rate_counts_s"]):
                row.update(status="nonfinite_peak", peak_pixel_rate_counts_s=None)
    return dict(status=status, whole_detector_line_rate_counts_s=rate, windows=windows)


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _source(path: Path) -> dict[str, str]:
    return dict(path=str(path.resolve()), sha256=file_sha256(path))


def _require_prerequisites(job: Path) -> None:
    if inspect_m1_simulation_job(job)["status"] != "completed":
        raise ValueError("completed CPU job required")
    admission = _read(job / "web-submission.manifest.json")
    clean = {k: v for k, v in admission.items() if k != "content_sha256"}
    if admission["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest():
        raise ValueError("width scan admission checksum mismatch")
    if (
        admission.get("request_kind") != "scan"
        or admission.get("scan_request", {}).get("axis") != "width"
    ):
        raise ValueError("pure preset width scan required")
    request = scans.M1ScanRequest.model_validate(admission["scan_request"])
    if admission["parameters"] != scans.scan_batch(request):
        raise ValueError("width preset/request mismatch")
    root = job / components.DIRECTORY
    if root.is_symlink() or not root.resolve().is_relative_to(job):
        raise ValueError("component directory escapes width job")
    state = components.inspect_job_components(root)
    if (
        state["status"] != "completed"
        or state["job_directory"] != str(job)
        or state["job_id"] != admission["job_id"]
    ):
        raise ValueError("completed bound source components required")


def _sources(job: Path) -> list[dict[str, str]]:
    inherited = _read(job / components.DIRECTORY / components.INPUTS)["source_bindings"]
    components._check_sources(inherited)
    paths = [Path(r["path"]) for r in inherited]
    paths += [
        job / "web-submission.manifest.json",
        Path(__file__).resolve(),
        Path(__file__).with_name("m1_simulation_job.py"),
    ]
    paths += [
        job / components.DIRECTORY / name
        for name in (components.STATE, components.INPUTS, components.MANIFEST, components.ARRAYS)
    ]
    return [_source(p) for p in dict.fromkeys(p.resolve() for p in paths)]


def _write_state(root: Path, state: dict[str, Any]) -> None:
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    state["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest()
    pending = root / "width-response.pending.json"
    pending.write_bytes(_canonical(state) + b"\n")
    pending.replace(root / STATE)


def reserve_width_response(job_directory: Path) -> Path:
    job = job_directory.resolve()
    _require_prerequisites(job)
    inputs: dict[str, Any] = dict(
        job_id=job.name,
        job_directory=str(job),
        source_bindings=_sources(job),
        sampling_warning_pixels=SAMPLING_WARNING_PIXELS,
        core_half_width_m=scans.CORE_HALF_WIDTH_M,
    )
    components._check_sources(inputs["source_bindings"])
    root = job / DIRECTORY
    root.mkdir(exist_ok=False)
    (root / INPUTS).write_bytes(_canonical(inputs) + b"\n")
    _write_state(
        root,
        dict(
            job_id=job.name,
            job_directory=str(job),
            status="queued",
            duration_s=None,
            inputs_sha256=file_sha256(root / INPUTS),
            artifacts={},
            error=None,
            result=None,
        ),
    )
    return root


def _ratio(value: float | None, reference: float | None) -> float | None:
    if value is None or reference is None or reference <= 0:
        return None
    ratio = value / reference
    return float(ratio) if np.isfinite(ratio) else None


def build_width_response(job_directory: Path) -> dict[str, Any]:
    job = job_directory.resolve()
    _require_prerequisites(job)
    validate_m1_simulation_job(job)  # Read-only gate, no CPU source replay.
    cp = components.read_job_components(job / components.DIRECTORY)
    core = _read(job / "outputs/m1-operating-sweep.manifest.json")
    roles = {r["role"]: r for r in core["source_records"]}
    instrument = load_general_spectrometer_config(roles["instrument_config"]["path"])
    if not instrument.config.simulation_assumption_only:
        raise ValueError("width budget requires a declared simulation instrument")
    atomic = load_atomic_snapshot(roles["atomic_snapshot"]["path"])
    transitions = tuple(
        sorted(
            match_line_selection(
                atomic.snapshot, load_line_selection(roles["line_selection"]["path"])
            ),
            key=lambda t: t.wavelength_nm,
        )
    )
    centers = np.asarray([t.wavelength_nm * 1e-9 for t in transitions])
    if any(t.wavelength_medium != instrument.model.wavelength_medium for t in transitions):
        raise ValueError("width wavelength medium mismatch")
    with np.load(job / components.DIRECTORY / components.ARRAYS, allow_pickle=False) as a:
        x, y, bad = a["pixel_centers_m"].copy(), a["line_counts"].copy(), a["bad_pixel_mask"].copy()
    if not np.array_equal(x, instrument.model.pixel_centers_m) or y.shape != (
        len(cp["case_records"]),
        len(x),
    ):
        raise ValueError("width native geometry differs from source components")
    if [r["case_id"] for r in cp["case_records"]] != [r["case_id"] for r in core["case_records"]]:
        raise ValueError("width/component case order mismatch")
    configured = np.asarray([r["configured_truth_SI"] for r in cp["case_records"]])
    if len(configured) != 3 or [r["case_id"] for r in cp["case_records"]] != [
        "reference",
        "case_001",
        "case_002",
    ]:
        raise ValueError("three ordered width preset cases required")
    others = np.asarray([0, 1, 3, 4, 5])
    if not np.array_equal(
        configured[:, others], np.tile(configured[0, others], (3, 1))
    ) or not np.allclose(configured[:, 2] / configured[0, 2], [1, 0.75, 1.5], rtol=1e-14, atol=0):
        raise ValueError("width truth has other-factor drift")
    if any(r["exposure_s"] != cp["case_records"][0]["exposure_s"] for r in cp["case_records"]):
        raise ValueError("pure width scan requires fixed exposure")
    model = instrument.model
    stationary = bool(np.all(model.ilsf_fwhm_m == model.ilsf_fwhm_m[0]))
    gaussian = bool(np.all(model.ilsf_lorentz_fraction == 0))
    pixel_indices = np.searchsorted(model.pixel_edges_m, centers, side="right") - 1
    pixel_indices = np.clip(pixel_indices, 0, len(x) - 1)
    pixel_widths = np.diff(model.pixel_edges_m)[pixel_indices]
    ilsf = np.interp(centers, model.ilsf_wavelength_m, model.ilsf_fwhm_m)
    records, windows = [], []
    for ci, record in enumerate(cp["case_records"]):
        row = dict(
            case_index=ci,
            case_id=record["case_id"],
            status="upstream_failed",
            intrinsic_sigma_m=record["configured_truth_SI"][2],
            exposure_s=record["exposure_s"],
            source_selected_line_radiance_W_m2_sr=None,
            whole_detector_line_rate_counts_s=None,
            error=record.get("error"),
        )
        try:
            if record["status"] != "ready":
                raise ValueError("source component case is not ready")
            native = native_line_metrics(x, y[ci], ~bad, record["exposure_s"], centers)
            truth = core["case_records"][ci]["truth_physical"]
            radiances = atomic_m1_line_radiance(
                atomic.snapshot,
                transitions,
                total_upper_column_density_m2=truth[1],
                excitation_temperature_eV=truth[0],
            ).integrated_line_radiance_W_m2_sr
            row.update(
                status=native["status"],
                whole_detector_line_rate_counts_s=native["whole_detector_line_rate_counts_s"],
                source_selected_line_radiance_W_m2_sr=float(np.sum(radiances)),
                error=None,
            )
        except Exception as error:
            native = dict(
                windows=[
                    dict(
                        status="upstream_failed",
                        peak_pixel_rate_counts_s=None,
                        rate_counts_s=None,
                        pixel_count=0,
                    )
                    for _ in centers
                ]
            )
            radiances = np.full(len(centers), np.nan)
            row.update(
                status="upstream_failed" if record["status"] != "ready" else "numerical_failed",
                error=dict(type=type(error).__name__, message=str(error)),
            )
            for value in native["windows"]:
                value["status"] = row["status"]
        records.append(row)
        for li, center in enumerate(centers):
            budget = gaussian_width_budget(
                row["intrinsic_sigma_m"],
                float(ilsf[li]),
                float(pixel_widths[li]),
                gaussian_assumption=gaussian and stationary,
            )
            if gaussian and not stationary:
                budget["status"] = "not_applicable_nonstationary_ilsf"
            value = native["windows"][li]
            windows.append(
                dict(
                    case_index=ci,
                    case_id=row["case_id"],
                    line_index=li,
                    transition_id=transitions[li].transition_id,
                    wavelength_m=float(center),
                    status=value["status"],
                    width_budget=budget,
                    pixel_count=value["pixel_count"],
                    source_transition_radiance_W_m2_sr=float(radiances[li])
                    if np.isfinite(radiances[li])
                    else None,
                    peak_pixel_rate_counts_s=value["peak_pixel_rate_counts_s"],
                    window_line_rate_counts_s=value["rate_counts_s"],
                )
            )
    for row in records:
        row["source_radiance_reference_ratio"] = _ratio(
            row["source_selected_line_radiance_W_m2_sr"],
            records[0]["source_selected_line_radiance_W_m2_sr"],
        )
        row["whole_detector_reference_ratio"] = _ratio(
            row["whole_detector_line_rate_counts_s"],
            records[0]["whole_detector_line_rate_counts_s"],
        )
    for row in windows:
        ref = windows[row["line_index"]]
        row["peak_reference_ratio"] = _ratio(
            row["peak_pixel_rate_counts_s"], ref["peak_pixel_rate_counts_s"]
        )
        row["window_reference_ratio"] = _ratio(
            row["window_line_rate_counts_s"], ref["window_line_rate_counts_s"]
        )
    return dict(
        schema_version="1.0.0",
        job_id=job.name,
        job_directory=str(job),
        created_utc=datetime.now(UTC).isoformat(),
        method="saved_native_line_metrics_and_stationary_gaussian_width_budget",
        case_records=records,
        window_records=windows,
        case_status_counts=dict(Counter(r["status"] for r in records)),
        all_cases_ready=all(r["status"] == "ready" for r in records),
        window_status_counts=dict(Counter(r["status"] for r in windows)),
        width_budget_status_counts=dict(Counter(r["width_budget"]["status"] for r in windows)),
        wavelength_medium=cp["wavelength_medium"],
        line_count=len(centers),
        core_half_width_m=scans.CORE_HALF_WIDTH_M,
        atomic_sources=cp["atomic_sources"],
        selection_review_status=cp["selection_review_status"],
        instrument_assumption_only=True,
        stationary_gaussian_ilsf=gaussian and stationary,
        sampling_warning_pixels=SAMPLING_WARNING_PIXELS,
        software_versions=cp["software_versions"],
        new_noise_draw_count=0,
        new_fit_count=0,
        new_component_propagation_count=0,
        scope=(
            "nominal pre-pixel Gaussian budget, not observed FWHM or intrinsic-width recovery; "
            "native window uses aggregate selected lines"
        ),
    )


def _figure(root: Path, p: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ready = [r for r in p["case_records"] if r["status"] == "ready"]
    if not ready:
        return
    order = sorted(ready, key=lambda r: r["intrinsic_sigma_m"])
    x = [r["intrinsic_sigma_m"] * 1e9 for r in order]
    fig, axes = plt.subplots(2, 1, figsize=(9, 7), constrained_layout=True)
    axes[0].plot(
        x,
        [r["source_radiance_reference_ratio"] for r in order],
        "o-",
        color="#438067",
        label="Source integrated radiance",
    )
    axes[0].plot(
        x,
        [r["whole_detector_reference_ratio"] for r in order],
        "s--",
        color="#203244",
        label="Whole-detector selected-line rate",
    )
    focus = min(
        range(p["line_count"]),
        key=lambda i: abs(p["window_records"][i]["wavelength_m"] - 751.4652e-9),
    )
    rows = [
        next(
            w
            for w in p["window_records"]
            if w["case_index"] == r["case_index"] and w["line_index"] == focus
        )
        for r in order
    ]
    axes[0].plot(
        x,
        [r["peak_reference_ratio"] for r in rows],
        "o-",
        color="#14678a",
        label="Native window peak-pixel rate",
    )
    axes[0].plot(
        x,
        [r["window_reference_ratio"] for r in rows],
        "s--",
        color="#ad792e",
        label="Native window sum rate",
    )
    axes[0].set_ylabel("Value / reference (sigma = 0.020 nm)")
    budgets = [r["width_budget"] for r in rows]
    for key, label, color, dash in [
        ("intrinsic_fwhm_m", "Intrinsic Gaussian FWHM", "#14678a", "-"),
        ("ilsf_fwhm_m", "Assumed ILSF FWHM", "#ad792e", "--"),
        ("nominal_convolved_fwhm_m", "Nominal convolution FWHM (pre-pixel)", "#203244", "-"),
        ("pixel_width_m", "Native pixel width", "#438067", ":"),
    ]:
        axes[1].plot(
            x,
            [r[key] * 1e9 if r[key] is not None else np.nan for r in budgets],
            "o" + dash,
            color=color,
            label=label,
        )
    axes[1].set_ylabel("Width / nm")
    for ax in axes:
        ax.set_xlabel("Configured intrinsic sigma / nm")
        ax.grid(alpha=0.2)
        ax.legend(fontsize=8)
    fig.suptitle(
        f"M1 width response — {rows[0]['wavelength_m'] * 1e9:.4f} nm window\n"
        "Saved CPU components; nominal width is not a measured FWHM",
        fontsize=12,
    )
    fig.savefig(root / "width-response.png", dpi=160)
    plt.close(fig)


def run_reserved_width_response(job_directory: Path, root: Path) -> dict[str, Any]:
    state = inspect_width_response(root)
    inputs = _read(root / INPUTS)
    if state["status"] != "queued" or inputs["job_directory"] != str(job_directory.resolve()):
        raise ValueError("width response is not queued for this job")
    with (root / "runner.claim.json").open("xb") as s:
        s.write(_canonical(dict(job_id=state["job_id"])) + b"\n")
    state["status"] = "running"
    _write_state(root, state)
    start = perf_counter()
    try:
        components._check_sources(inputs["source_bindings"])
        p = build_width_response(job_directory)
        p["source_bindings"] = inputs["source_bindings"]
        components._write_csv(root / "width-cases.csv", p["case_records"])
        flat = [
            dict({k: v for k, v in row.items() if k != "width_budget"}, **row["width_budget"])
            if "width_budget" in row
            else row
            for row in p["window_records"]
        ]
        # Keep native QC and theoretical-budget status distinct in the flat export.
        for out, row in zip(flat, p["window_records"], strict=True):
            if "width_budget" in row:
                out.update(status=row["status"], width_budget_status=row["width_budget"]["status"])
        components._write_csv(root / "width-windows.csv", flat)
        _figure(root, p)
        for lang in ("zh", "en"):
            title = (
                "线宽与仪器分辨对照" if lang == "zh" else "Width and instrument-resolution response"
            )
            note = (
                "读取保存的谱线分量；源积分辐亮度、全探测器计数率、窗口峰值与计数和分开记录。"
                "名义高斯卷积 FWHM 在像素积分前，不是观测测宽或本征宽度反演。"
                "两个像素告警仅为展示保护，不是可辨识性判据。"
                if lang == "zh"
                else "Read saved line components. Source integrated radiance, whole-detector rate, "
                "native peak and window sum are distinct. Nominal Gaussian convolution FWHM is "
                "pre-pixel, not a measured width or recovery. The two-pixel warning is a display "
                "guard, not an identifiability criterion."
            )
            text = (
                f"# {title}\n\n{note}\n\nJob: `{state['job_id']}` · "
                f"cases: {p['case_status_counts']}\n\n"
                "[Cases](width-cases.csv) · [Windows](width-windows.csv) · "
                "[Manifest](width-response.manifest.json)\n\n"
            )
            if (root / "width-response.png").exists():
                text += "![Width response](width-response.png)\n"
            (root / f"width-response.{lang}.md").write_text(text, encoding="utf-8")
        components._check_sources(inputs["source_bindings"])
        p["output_hashes"] = {
            f.name: file_sha256(f)
            for f in root.iterdir()
            if f.name not in {STATE, INPUTS, "runner.claim.json"}
        }
        (root / MANIFEST).write_bytes(_canonical(p) + b"\n")
        state.update(
            status="completed",
            result=dict(
                case_status_counts=p["case_status_counts"],
                all_cases_ready=p["all_cases_ready"],
                window_count=len(p["window_records"]),
            ),
        )
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - start
    state["artifacts"] = {
        f.name: file_sha256(f)
        for f in root.iterdir()
        if f.name not in {STATE, INPUTS, "runner.claim.json"}
    }
    _write_state(root, state)
    return state


def inspect_width_response(root: Path) -> dict[str, Any]:
    state = _read(root / STATE)
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    if (
        state["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest()
        or file_sha256(root / INPUTS) != state["inputs_sha256"]
    ):
        raise ValueError("width response state/input checksum mismatch")
    inputs = _read(root / INPUTS)
    if inputs["job_id"] != state["job_id"] or inputs["job_directory"] != state["job_directory"]:
        raise ValueError("width response state/input identity mismatch")
    for name, digest in state["artifacts"].items():
        path = root / name
        if path.is_symlink() or path.parent != root or file_sha256(path) != digest:
            raise ValueError("width response output hash mismatch")
    return state


def read_width_response(root: Path) -> dict[str, Any]:
    state = inspect_width_response(root)
    if state["status"] != "completed":
        raise ValueError("completed width response required")
    p = _read(root / MANIFEST)
    if p["job_id"] != state["job_id"] or p["job_directory"] != state["job_directory"]:
        raise ValueError("width response manifest/job identity mismatch")
    return p
