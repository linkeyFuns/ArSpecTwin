"""Frozen cross-axis comparison of existing M1 scans; no forward replay or fitting."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import EV_TO_K
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_job_components as components
from arspectwin.simulate import m1_parameter_scan as scans
from arspectwin.simulate import m1_width_response as widths
from arspectwin.simulate.m1_operating_sweep import M1OperatingScenario
from arspectwin.simulate.m1_simulation_job import _canonical, validate_m1_simulation_job

AXES = ("exposure", "temperature", "column_density", "width")
DIRECTORY = "scan-comparison.v0.1.0"
STATE = "scan-comparison.state.json"
MANIFEST = "scan-comparison.manifest.json"
REFERENCE_RTOL = 1e-12
REFERENCE_ATOL_COUNTS = 1e-8
TEMPLATES = Path(__file__).parent / "templates"


class ScanDirectories(StrictModel):
    exposure: Path
    temperature: Path
    column_density: Path
    width: Path


class M1ScanComparisonConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    scans: ScanDirectories


@dataclass
class ScanBundle:
    axis: str
    job_directory: Path
    core: dict[str, Any]
    response: dict[str, Any]
    arrays: dict[str, np.ndarray]
    source_bindings: list[dict[str, str]]
    components: dict[str, Any] | None = None
    width: dict[str, Any] | None = None


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _source(path: Path) -> dict[str, str]:
    return dict(path=str(path.resolve()), sha256=file_sha256(path))


def _child(root: Path, name: str) -> Path:
    path = root / name
    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("comparison artifact escapes source directory")
    return path


def _check_sources(records: list[dict[str, str]]) -> None:
    for record in records:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("comparison source hash changed: " + record["path"])


def check_preset_binding(axis: str, admission: dict[str, Any]) -> scans.M1ScanRequest:
    request = scans.M1ScanRequest.model_validate(admission["scan_request"])
    if request.axis != axis:
        raise ValueError("comparison scan axis mismatch")
    if admission["parameters"] != scans.scan_batch(request):
        raise ValueError("comparison preset/request mismatch")
    return request


def load_scan_bundle(axis: str, job_directory: Path) -> ScanBundle:
    if job_directory.is_symlink():
        raise ValueError("comparison job cannot be a symlink")
    job = job_directory.resolve()
    state = validate_m1_simulation_job(job)  # One read-only gate; no forward/model replay.
    if state["status"] != "completed":
        raise ValueError("completed saved scan required")
    admission_path = _child(job, "web-submission.manifest.json")
    admission = _read(admission_path)
    clean = {k: v for k, v in admission.items() if k != "content_sha256"}
    if admission["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest():
        raise ValueError("comparison admission checksum mismatch")
    if admission.get("request_kind") != "scan" or admission["job_id"] != job.name:
        raise ValueError("comparison requires a bound preset scan")
    if admission["job_input_manifest_sha256"] != state["input_manifest_sha256"]:
        raise ValueError("comparison input manifest mismatch")
    request = check_preset_binding(axis, admission)
    response_root = _child(job, scans.DIRECTORY)
    response = scans.read_scan_response(response_root)
    _check_sources(response["source_bindings"])
    core = _read(_child(job, "outputs/m1-operating-sweep.manifest.json"))
    expected = [M1OperatingScenario(scenario_id="reference", group="reference").model_dump()]
    expected += [
        M1OperatingScenario.model_validate(
            dict(scenario_id=f"case_{i + 1:03d}", group=axis, **c)
        ).model_dump()
        for i, c in enumerate(scans.scan_batch(request)["cases"])
    ]
    if (
        core["config"]["scenarios"] != expected
        or core["config"]["random_seed"] != request.random_seed
        or core["config"]["noisy_replicates"] != request.noisy_replicates
        or response["case_records"] != core["case_records"]
        or response["sample_records"] != core["sample_records"]
    ):
        raise ValueError("comparison scan/core replay mismatch")
    _check_sources(core["source_records"])
    sources = list(response["source_bindings"]) + list(core["source_records"])
    sources += [
        _source(admission_path),
        _source(response_root / scans.STATE),
        _source(response_root / scans.MANIFEST),
    ]
    with np.load(_child(job, "outputs/m1-operating-sweep.npz"), allow_pickle=False) as stored:
        arrays = {
            k: stored[k].copy()
            for k in ("pixel_centers_m", "cpu_expected_counts", "bad_pixel_mask")
        }
    optional: dict[str, Any] = {}
    for name, module, reader in (
        ("components", components, components.read_job_components),
        ("width", widths, widths.read_width_response),
    ):
        root = _child(job, module.DIRECTORY)
        if not root.exists():
            optional[name] = None
            continue
        saved_state = (
            components.inspect_job_components(root)
            if name == "components"
            else widths.inspect_width_response(root)
        )
        if saved_state["status"] != "completed":
            optional[name] = dict(status=saved_state["status"], error=saved_state.get("error"))
            sources += [
                _source(root / n) for n in (module.STATE, module.INPUTS) if (root / n).exists()
            ]
            continue
        inherited = _read(root / module.INPUTS)["source_bindings"]
        _check_sources(inherited)
        optional[name] = reader(root)
        sources += inherited + [
            _source(root / n) for n in (module.STATE, module.INPUTS, module.MANIFEST)
        ]
    _check_sources(sources)
    return ScanBundle(axis, job, core, response, arrays, sources, **optional)


def _lines(bundle: ScanBundle) -> list[dict[str, Any]]:
    response = bundle.response
    ideal = [r for r in response["records"] if r["kind"] == "cpu_ideal"]
    count = response["line_count"]
    keys = [(r["case_index"], r["line_index"]) for r in ideal]
    if sorted(keys) != [(ci, li) for ci in range(3) for li in range(count)]:
        raise ValueError("comparison line slots missing or duplicated")
    lines = sorted((r for r in ideal if r["case_index"] == 0), key=lambda r: r["line_index"])
    signature = [
        dict(
            line_index=r["line_index"],
            transition_id=r["transition_id"],
            wavelength_m=r["wavelength_m"],
        )
        for r in lines
    ]
    if any(any(r[k] != signature[r["line_index"]][k] for k in signature[0]) for r in ideal):
        raise ValueError("comparison line identity mismatch")
    return signature


def _context(bundle: ScanBundle) -> dict[str, Any]:
    core, response = bundle.core, bundle.response
    return dict(
        base_physical=core["base_physical"],
        base_exposure_s=core["base_exposure_s"],
        parameter_order=core["parameter_order"],
        electronics={
            k: core[k]
            for k in ("dark_rate_counts_s", "read_noise_std_counts", "full_well_counts", "adc_bits")
        },
        source_hashes={
            r["role"]: r["sha256"]
            for r in core["source_records"]
            if r["role"] != "operating_config"
        },
        source_case_id=core["config"]["source_case_id"],
        plot_wavelength_bounds_m=core["config"]["plot_wavelength_bounds_m"],
        focus_wavelength_bounds_m=core["config"]["focus_wavelength_bounds_m"],
        wavelength_medium=response["wavelength_medium"],
        core_half_width_m=response["core_half_width_m"],
        lines=_lines(bundle),
    )


def _nullable(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return _nullable(value.tolist())
    if isinstance(value, list):
        return [_nullable(v) for v in value]
    if isinstance(value, dict):
        return {k: _nullable(v) for k, v in value.items()}
    return None if isinstance(value, float) and not np.isfinite(value) else value


def _ratio(value: Any, reference: Any) -> float | None:
    if (
        value is None
        or reference is None
        or not np.isfinite(value)
        or not np.isfinite(reference)
        or reference <= 0
    ):
        return None
    ratio = float(value / reference)
    return ratio if np.isfinite(ratio) else None


def _usable_case(case: dict[str, Any]) -> bool:
    # Linear expectation remains available in a saturation-limited case.
    return case["status"] in {"ready", "saturation_limited"}


def assemble_comparison(bundles: dict[str, ScanBundle]) -> dict[str, Any]:
    if set(bundles) != set(AXES):
        raise ValueError("exactly four scan axes required")
    baseline = bundles[AXES[0]]
    context = _context(baseline)
    x, bad = baseline.arrays["pixel_centers_m"], baseline.arrays["bad_pixel_mask"]
    if (
        x.ndim != 1
        or len(x) < 2
        or not np.isfinite(x).all()
        or not np.all(np.diff(x) > 0)
        or bad.shape != x.shape
        or bad.dtype != np.bool_
    ):
        raise ValueError("invalid comparison native geometry")
    ref_counts = baseline.arrays["cpu_expected_counts"][0]
    reference_evaluable = True
    result = []
    for axis in AXES:
        b = bundles[axis]
        if b.axis != axis or _context(b) != context:
            raise ValueError("comparison physical context mismatch")
        if not np.array_equal(x, b.arrays["pixel_centers_m"]) or not np.array_equal(
            bad, b.arrays["bad_pixel_mask"]
        ):
            raise ValueError("comparison native geometry mismatch")
        cases = b.core["case_records"]
        y = b.arrays["cpu_expected_counts"]
        if y.shape != (3, len(x)) or [c["case_id"] for c in cases] != [
            "reference",
            "case_001",
            "case_002",
        ]:
            raise ValueError("comparison case alignment mismatch")
        valid_reference = _usable_case(cases[0]) and _usable_case(baseline.core["case_records"][0])
        if valid_reference and np.isfinite(y[0]).all() and np.isfinite(ref_counts).all():
            if not np.allclose(y[0], ref_counts, rtol=REFERENCE_RTOL, atol=REFERENCE_ATOL_COUNTS):
                raise ValueError("comparison saved reference counts mismatch")
        else:
            reference_evaluable = False
        factors = [1, *scans.PRESETS[axis]["values"]]
        case_rows = []
        for ci, case in enumerate(cases):
            truth = case.get("truth_physical")
            truth_si = list(truth) if truth is not None else None
            if truth_si is not None:
                truth_si[0] *= EV_TO_K
            case_rows.append(
                dict(
                    case,
                    axis=axis,
                    job_id=b.job_directory.name,
                    factor=factors[ci],
                    configured_truth_SI=truth_si,
                )
            )
        cp = b.components if b.components and "window_records" in b.components else None
        wp = b.width if b.width and "window_records" in b.width else None
        component_rows = (
            {(r["case_index"], r["line_index"]): r for r in cp["window_records"]} if cp else {}
        )
        width_rows = (
            {(r["case_index"], r["line_index"]): r for r in wp["window_records"]} if wp else {}
        )
        reference_rows = {
            r["line_index"]: r
            for r in b.response["records"]
            if r["kind"] == "cpu_ideal" and r["case_index"] == 0
        }
        rows = []
        for original in b.response["records"]:
            row = dict(original, axis=axis, job_id=b.job_directory.name)
            ci, li = row["case_index"], row["line_index"]
            if not _usable_case(cases[ci]):
                row.update(status="upstream_failed", sum_counts=None, rate_counts_s=None)
            if row["status"] != "ready":
                row.update(sum_counts=None, rate_counts_s=None)
            ref = reference_rows[li]
            ref_rate = (
                ref["rate_counts_s"]
                if _usable_case(cases[0]) and ref["status"] == "ready"
                else None
            )
            row["reference_rate_ratio"] = _ratio(row["rate_counts_s"], ref_rate)
            row.update(
                component_status="not_requested"
                if b.components is None
                else b.components.get("status", "unavailable"),
                component_line_rate_counts_s=None,
                component_line_reference_ratio=None,
                component_background_rate_counts_s=None,
                component_dark_rate_counts_s=None,
                width_status="not_requested"
                if b.width is None
                else b.width.get("status", "unavailable"),
                line_peak_reference_ratio=None,
                nominal_fwhm_per_pixel=None,
                sampling_warnings=[],
            )
            # Components/width belong to ideal expectations, never noisy observations.
            if row["kind"] == "cpu_ideal" and cp:
                c, cr = component_rows[(ci, li)], component_rows[(0, li)]
                row["component_status"] = c["status"]
                if c["status"] == "ready" and _usable_case(cases[ci]):
                    row.update(
                        component_line_rate_counts_s=c["line_counts_per_s"],
                        component_background_rate_counts_s=c["source_background_counts_per_s"],
                        component_dark_rate_counts_s=c["dark_counts_per_s"],
                        component_line_reference_ratio=_ratio(
                            c["line_counts_per_s"],
                            cr["line_counts_per_s"] if cr["status"] == "ready" else None,
                        ),
                    )
            if row["kind"] == "cpu_ideal" and wp:
                w = width_rows[(ci, li)]
                row.update(
                    width_status=w["status"],
                    line_peak_reference_ratio=w["peak_reference_ratio"]
                    if _usable_case(cases[ci]) and w["status"] == "ready"
                    else None,
                    nominal_fwhm_per_pixel=w["width_budget"]["nominal_fwhm_per_pixel"],
                    sampling_warnings=w["width_budget"]["warnings"],
                )
            rows.append(_nullable(row))
        result.append(
            dict(
                axis=axis,
                job_id=b.job_directory.name,
                case_records=case_rows,
                recorded_sample_count=len(b.core["sample_records"]),
                records=rows,
                cpu_expected_counts=_nullable(y),
                atomic_sources=b.core["atomic_sources"],
                selection_review_status=b.core["selection_review_status"],
                components_status="completed"
                if cp
                else (b.components or {}).get("status", "not_requested"),
                width_status="completed" if wp else (b.width or {}).get("status", "not_requested"),
                optional_errors={
                    "components": (b.components or {}).get("error"),
                    "width": (b.width or {}).get("error"),
                },
            )
        )
    all_cases = [c for s in result for c in s["case_records"]]
    all_rows = [r for s in result for r in s["records"]]
    return dict(
        schema_version="1.0.0",
        created_utc=datetime.now(UTC).isoformat(),
        method="saved_native_cross_axis_comparison_without_forward_replay",
        scans=result,
        context=context,
        pixel_centers_m=x.tolist(),
        bad_pixel_mask=bad.tolist(),
        case_count=len(all_cases),
        recorded_sample_count=sum(s["recorded_sample_count"] for s in result),
        window_count=len(all_rows),
        case_status_counts=dict(Counter(c["status"] for c in all_cases)),
        window_status_counts=dict(Counter(r["status"] for r in all_rows)),
        reference_comparison=dict(
            status="ready" if reference_evaluable else "not_evaluable",
            rtol=REFERENCE_RTOL,
            atol_counts=REFERENCE_ATOL_COUNTS,
        ),
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
        scope=(
            "simulation assumptions; native total windows include continuum/dark; "
            "no parameter recovery"
        ),
    )


def _write_state(root: Path, state: dict[str, Any]) -> None:
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    state["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest()
    pending = root / "scan-comparison.pending.json"
    pending.write_bytes(_canonical(state) + b"\n")
    pending.replace(root / STATE)


def _figure(payload: dict[str, Any], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(12, 7.5), constrained_layout=True)
    titles = (
        "Exposure",
        "Excitation temperature",
        "Effective upper-column scale",
        "Intrinsic Gaussian width",
    )
    for ax, scan, title in zip(axes.flat, payload["scans"], titles, strict=True):
        for ci, color in ((1, "#14678a"), (2, "#ad792e")):
            rows = sorted(
                (r for r in scan["records"] if r["kind"] == "cpu_ideal" and r["case_index"] == ci),
                key=lambda r: r["line_index"],
            )
            x = [r["wavelength_m"] * 1e9 for r in rows]
            ax.plot(
                x,
                [
                    r["reference_rate_ratio"] if r["reference_rate_ratio"] is not None else np.nan
                    for r in rows
                ],
                "o",
                color=color,
                ms=4,
                label=f"total window, factor {scan['case_records'][ci]['factor']}",
            )
            key = (
                "line_peak_reference_ratio"
                if scan["axis"] == "width"
                else "component_line_reference_ratio"
            )
            if any(r[key] is not None for r in rows):
                ax.plot(
                    x,
                    [r[key] if r[key] is not None else np.nan for r in rows],
                    "+",
                    color=color,
                    ms=7,
                    label=(
                        f"{'native line peak' if scan['axis'] == 'width' else 'line component'}, "
                        "same factor"
                    ),
                )
        ax.axhline(1, color="#596c7d", ls="--", lw=0.8)
        ax.set_title(title, fontsize=11)
        ax.set_xlabel(f"{payload['context']['wavelength_medium']} wavelength / nm")
        ax.set_ylabel("Saved rate / own ideal reference")
        ax.grid(alpha=0.2)
        ax.legend(fontsize=7, loc="best")
    fig.suptitle(
        "Ar I four-axis comparison — existing CPU results\n"
        "Total windows include continuum/dark; no new simulation, fitting or width recovery",
        fontsize=12,
    )
    fig.savefig(path, dpi=160)
    plt.close(fig)


def build_saved_scan_comparison(config_path: Path, output_directory: Path) -> dict[str, Any]:
    config_path = config_path.resolve()
    config = M1ScanComparisonConfig.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )
    jobs = {axis: (config_path.parent / getattr(config.scans, axis)).absolute() for axis in AXES}
    root = output_directory.absolute()
    if root.is_symlink() or any(
        root.resolve().is_relative_to(j.resolve()) or j.resolve().is_relative_to(root.resolve())
        for j in jobs.values()
    ):
        raise ValueError("comparison output must not overlap input jobs")
    root.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    state: dict[str, Any] = dict(
        status="running",
        output_directory=str(root.resolve()),
        artifacts={},
        error=None,
        result=None,
    )
    (root / "comparison.request.json").write_bytes(
        _canonical(config.model_dump(mode="json")) + b"\n"
    )
    _write_state(root, state)
    try:
        bundles = {axis: load_scan_bundle(axis, job) for axis, job in jobs.items()}
        source_records = [
            _source(config_path),
            _source(Path(__file__)),
            _source(Path(scans.__file__)),
            _source(Path(__file__).with_name("m1_simulation_job.py")),
            _source(Path(__file__).resolve().parents[1] / "datasets/m1_learning.py"),
        ]
        source_records += [
            _source(TEMPLATES / f"m1_scan_comparison.{ext}") for ext in ("html", "css", "js")
        ]
        source_records += [r for b in bundles.values() for r in b.source_bindings]
        unique = {r["path"]: r for r in source_records}
        if any(unique[r["path"]]["sha256"] != r["sha256"] for r in source_records):
            raise ValueError("conflicting comparison source hashes")
        _check_sources(list(unique.values()))
        payload = assemble_comparison(bundles)
        payload["source_bindings"] = list(unique.values())
        (root / "comparison-data.json").write_bytes(_canonical(_nullable(payload)) + b"\n")
        rows = [r for s in payload["scans"] for r in s["records"]]
        fields = list(dict.fromkeys(k for r in rows for k in r))
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows({**r, "sampling_warnings": ";".join(r["sampling_warnings"])} for r in rows)
        (root / "window-response.csv").write_text(stream.getvalue(), encoding="utf-8")
        _figure(payload, root / "scan-comparison.png")
        for ext in ("css", "js"):
            (root / f"comparison.{ext}").write_bytes(
                (TEMPLATES / f"m1_scan_comparison.{ext}").read_bytes()
            )
        template = (TEMPLATES / "m1_scan_comparison.html").read_text(encoding="utf-8")
        for language in ("zh", "en"):
            (root / f"index.{language}.html").write_text(
                template.replace("{{LANG}}", language), encoding="utf-8"
            )
            note = (
                "# 四轴保存扫描对照\n\n只读取已保存任务，不重复正演、抽样或拟合。"
                "总窗口含背景与暗计数；分量与线宽诊断单独标明。"
                "激发温度不是电子温度。失败与空值保留。\n\n"
                if language == "zh"
                else "# Four-axis saved scan comparison\n\nSaved artifacts only; "
                "no forward replay, draws or fits. Total windows include continuum/dark; "
                "components and width diagnostics remain distinct. "
                "Excitation temperature is not electron temperature. Failures/nulls retained.\n\n"
            )
            note += (
                f"Cases: {payload['case_count']}; "
                f"recorded observations: {payload['recorded_sample_count']}; "
                f"window slots: {payload['window_count']}\n\n"
                "![Saved response comparison](scan-comparison.png)\n\n"
                f"[index](index.{language}.html) · [CSV](window-response.csv) · "
                f"[manifest]({MANIFEST})\n"
            )
            (root / f"comparison.{language}.md").write_text(note, encoding="utf-8")
        _check_sources(list(unique.values()))
        manifest = dict(
            schema_version="1.0.0",
            source_bindings=list(unique.values()),
            result={
                k: payload[k]
                for k in (
                    "case_count",
                    "recorded_sample_count",
                    "window_count",
                    "case_status_counts",
                    "window_status_counts",
                    "reference_comparison",
                )
            },
            output_hashes={p.name: file_sha256(p) for p in root.iterdir() if p.name != STATE},
        )
        (root / MANIFEST).write_bytes(_canonical(manifest) + b"\n")
        state.update(status="completed", result=manifest["result"])
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - start
    state["artifacts"] = {p.name: file_sha256(p) for p in root.iterdir() if p.name != STATE}
    _write_state(root, state)
    return state


def inspect_scan_comparison(root: Path) -> dict[str, Any]:
    if root.is_symlink():
        raise ValueError("comparison directory cannot be a symlink")
    state = _read(root / STATE)
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    if state["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest():
        raise ValueError("comparison state checksum mismatch")
    if state["output_directory"] != str(root.resolve()):
        raise ValueError("comparison directory binding mismatch")
    for name, digest in state["artifacts"].items():
        path = _child(root, name)
        if path.parent != root or file_sha256(path) != digest:
            raise ValueError("comparison artifact hash mismatch")
    return state


def read_scan_comparison(root: Path) -> dict[str, Any]:
    state = inspect_scan_comparison(root)
    if state["status"] != "completed":
        raise ValueError("completed saved comparison required")
    manifest = _read(root / MANIFEST)
    _check_sources(manifest["source_bindings"])
    for name, digest in manifest["output_hashes"].items():
        if state["artifacts"].get(name) != digest:
            raise ValueError("comparison manifest/output hash mismatch")
    return _read(root / "comparison-data.json")
