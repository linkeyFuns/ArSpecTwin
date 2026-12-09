"""Source-separated CPU replay of saved M1 jobs, before saturation, noise and ADC.

Aggregate selected-line emission and the existing continuum are propagated separately.
No background is fitted to observations. Dark counts are included exactly once.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime
from importlib.metadata import version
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
from arspectwin.datasets.m1_learning import EV_TO_K, TARGET_NAMES, TARGET_UNITS
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.instrument import (
    GeneralSpectrometerModel,
    load_general_spectrometer_config,
    simulate_general_spectrometer,
)
from arspectwin.simulate import m1_parameter_scan as scans
from arspectwin.simulate.m1_simulation_job import (
    SPEC_NAME,
    STATE_NAME,
    _canonical,
    inspect_m1_simulation_job,
    validate_m1_simulation_job,
)
from arspectwin.simulate.m1_source_continuum import _source_continuum_shape
from arspectwin.simulate.preview import load_m1_simulation_preview_config
from arspectwin.spectra import atomic_m1_spectrum

DIRECTORY = "source-components.v0.1.0"
STATE = "components.state.json"
INPUTS = "components.inputs.json"
MANIFEST = "components.manifest.json"
ARRAYS = "components.npz"
CLOSURE_RTOL = 1e-11
CLOSURE_ATOL_COUNTS = 1e-8


def propagate_source(
    wavelength_m: np.ndarray,
    line_spectral_density_W_m2_sr_m: np.ndarray,
    background_spectral_density_W_m2_sr_m: np.ndarray,
    model: GeneralSpectrometerModel,
    *,
    lines_enabled: bool = True,
    background_enabled: bool = True,
    dark_enabled: bool = True,
    max_ilsf_truncated_mass_fraction: float | None = None,
) -> np.ndarray:
    """Switch existing source terms, return only linear expectation (never ADC counts)."""
    density = np.zeros_like(wavelength_m, dtype=float)
    for enabled, component in (
        (lines_enabled, line_spectral_density_W_m2_sr_m),
        (background_enabled, background_spectral_density_W_m2_sr_m),
    ):
        values = np.asarray(component, dtype=float)
        if values.shape != density.shape or not np.isfinite(values).all() or np.any(values < 0):
            raise ValueError("invalid component source density")
        if enabled:
            density += values
    current = model if dark_enabled else replace(model, dark_rate_counts_s=0.0)
    return simulate_general_spectrometer(
        wavelength_m,
        density,
        current,
        rng=None,
        cosmic_ray_probability=0.0,
        max_ilsf_truncated_mass_fraction=max_ilsf_truncated_mass_fraction,
        wavelength_medium=current.wavelength_medium,
    ).expected_linear_counts


def closure_statistics(
    saved_counts: np.ndarray, reconstructed_counts: np.ndarray
) -> dict[str, Any]:
    saved, reconstructed = np.asarray(saved_counts), np.asarray(reconstructed_counts)
    if (
        saved.ndim != 1
        or not len(saved)
        or saved.shape != reconstructed.shape
        or not np.isfinite(saved).all()
        or not np.isfinite(reconstructed).all()
    ):
        raise ValueError("invalid closure array shape or values")
    delta = reconstructed - saved
    norm = float(np.linalg.norm(saved))
    return dict(
        passed=bool(np.allclose(saved, reconstructed, rtol=CLOSURE_RTOL, atol=CLOSURE_ATOL_COUNTS)),
        relative_l2=float(np.linalg.norm(delta) / norm) if norm > 0 else None,
        maximum_absolute_error_counts=float(np.max(np.abs(delta))),
        rtol=CLOSURE_RTOL,
        atol_counts=CLOSURE_ATOL_COUNTS,
    )


def _grid_error(coarse: np.ndarray, fine: np.ndarray) -> float:
    if not np.isfinite(coarse).all() or not np.isfinite(fine).all():
        raise ValueError("nonfinite component expectation")
    norm = float(np.linalg.norm(fine))
    error = float(np.linalg.norm(coarse - fine))
    if norm == 0:
        if error != 0:
            raise ValueError("zero component has nonzero coarse expectation")
        return 0.0
    return error / norm


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _source(path: Path) -> dict[str, str]:
    return dict(path=str(path.resolve()), sha256=file_sha256(path))


def _check_sources(records: list[dict[str, str]]) -> None:
    for record in records:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("component source hash changed: " + record["path"])


def _sources(job: Path) -> list[dict[str, str]]:
    manifest = _read(job / "outputs/m1-operating-sweep.manifest.json")
    paths = [job / name for name in (SPEC_NAME, STATE_NAME, "operating.config.json")]
    paths += [
        job / "outputs" / name
        for name in ("m1-operating-sweep.manifest.json", "m1-operating-sweep.npz")
    ]
    paths += [Path(r["path"]) for r in manifest["source_records"]]
    package = Path(__file__).resolve().parents[1]
    # Bind implementations of the CPU source/operator chain, not only data snapshots.
    paths += [
        p
        for folder in ("atomic", "spectra", "instrument")
        for p in sorted((package / folder).glob("*.py"))
    ]
    paths += [
        Path(__file__),
        Path(scans.__file__),
        package / "schemas.py",
        package / "datasets/m1_learning.py",
        package / "simulate/preview.py",
        package / "simulate/m1_source_continuum.py",
        package / "infer/m1_response_tilt_mismatch.py",
    ]
    unique = dict.fromkeys(p.resolve() for p in paths)
    return [_source(p) for p in unique]


def _write_state(root: Path, state: dict[str, Any]) -> None:
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    state["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest()
    pending = root / "components.pending.json"
    pending.write_bytes(_canonical(state) + b"\n")
    pending.replace(root / STATE)


def reserve_job_components(job_directory: Path) -> Path:
    job = job_directory.resolve()
    upstream = inspect_m1_simulation_job(job)
    if upstream["status"] != "completed":
        raise ValueError("completed CPU job required for component decomposition")
    inputs = dict(
        schema_version="1.0.0",
        job_id=upstream["job_id"],
        job_directory=str(job),
        source_bindings=_sources(job),
        closure_rtol=CLOSURE_RTOL,
        closure_atol_counts=CLOSURE_ATOL_COUNTS,
        component_switches=dict(
            lines_only=[True, False, False],
            background_only=[False, True, False],
            dark_only=[False, False, True],
        ),
    )
    _check_sources(inputs["source_bindings"])
    root = job / DIRECTORY
    root.mkdir(exist_ok=False)
    (root / INPUTS).write_bytes(_canonical(inputs) + b"\n")
    _write_state(
        root,
        dict(
            job_id=upstream["job_id"],
            job_directory=str(job),
            status="queued",
            inputs_sha256=file_sha256(root / INPUTS),
            duration_s=None,
            artifacts={},
            error=None,
            result=None,
        ),
    )
    return root


def build_job_components(job: Path) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    upstream = validate_m1_simulation_job(job)  # One full read-only gate at execution.
    if upstream["status"] != "completed":
        raise ValueError("completed CPU artifacts required")
    p = _read(job / "outputs/m1-operating-sweep.manifest.json")
    roles = {r["role"]: r for r in p["source_records"]}
    atomic = load_atomic_snapshot(roles["atomic_snapshot"]["path"])
    transitions = match_line_selection(
        atomic.snapshot, load_line_selection(roles["line_selection"]["path"])
    )
    instrument = load_general_spectrometer_config(roles["instrument_config"]["path"])
    preview = load_m1_simulation_preview_config(roles["preview_config"]["path"]).config
    if not instrument.config.simulation_assumption_only:
        raise ValueError("declared simulation instrument required")
    if any(t.wavelength_medium != instrument.model.wavelength_medium for t in transitions):
        raise ValueError("component wavelength medium mismatch")
    with np.load(job / "outputs/m1-operating-sweep.npz", allow_pickle=False) as stored:
        saved = {name: stored[name].copy() for name in stored.files}
    pixel = saved["pixel_centers_m"]
    if not np.array_equal(pixel, instrument.model.pixel_centers_m):
        raise ValueError("component native axis mismatch")
    cases = p["case_records"]
    shape = (len(cases), len(pixel))
    arrays = {
        name: np.full(shape, np.nan)
        for name in (
            "line_counts",
            "source_background_counts",
            "dark_counts",
            "reconstructed_counts",
            "closure_residual_counts",
        )
    }
    arrays.update(
        pixel_centers_m=pixel,
        saved_expected_counts=saved["cpu_expected_counts"],
        bad_pixel_mask=saved["bad_pixel_mask"],
    )
    coarse_points, fine_points = p["source_grid_points_coarse"], p["source_grid_points_fine"]
    if coarse_points != preview.source_grid_points or fine_points != 2 * (coarse_points - 1) + 1:
        raise ValueError("component source grid differs from saved CPU grid")
    grids = [
        np.linspace(
            preview.source_wavelength_min_nm * 1e-9, preview.source_wavelength_max_nm * 1e-9, n
        )
        for n in (coarse_points, fine_points)
    ]
    cache: dict[tuple[float, ...], list[np.ndarray]] = {}
    calls = reused = 0
    records = []
    for ci, case in enumerate(cases):
        physical_SI = np.asarray(case["truth_physical"], dtype=float).copy()
        physical_SI[0] *= EV_TO_K  # Explicit boundary conversion from legacy CPU request.
        row = dict(
            case_index=ci,
            case_id=case["case_id"],
            upstream_status=case["status"],
            exposure_s=case["exposure_s"],
            configured_truth_SI=physical_SI.tolist(),
            status="upstream_failed",
            error=None,
            line_grid_relative_l2=None,
            background_grid_relative_l2=None,
            fine_closure=None,
            coarse_closure=None,
        )
        if case["status"] != "ready":
            row["error"] = dict(type=case.get("error_type"), message=case.get("error_message"))
            records.append(row)
            continue
        try:
            model = response_tilt_model(
                replace(instrument.model, exposure_s=case["exposure_s"]), physical_SI[4]
            )
            line_pair = []
            for grid in grids:
                line_source = atomic_m1_spectrum(
                    atomic.snapshot,
                    transitions,
                    grid,
                    excitation_temperature_eV=physical_SI[0] / EV_TO_K,
                    total_upper_column_density_m2=physical_SI[1],
                    gaussian_sigma_m=physical_SI[2],
                    lorentz_hwhm_m=0.0,
                    wavelength_medium=model.wavelength_medium,
                ).spectral_density_W_m2_sr_m
                line_pair.append(
                    propagate_source(
                        grid,
                        line_source,
                        np.zeros_like(grid),
                        model,
                        background_enabled=False,
                        dark_enabled=False,
                        max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
                    )
                )
                calls += 1
            arrays["line_counts"][ci] = line_pair[1]
            key = tuple(
                float(v)
                for v in (case["exposure_s"], physical_SI[3], physical_SI[4], physical_SI[5])
            )
            if key in cache:
                background_pair = cache[key]
                reused += 1
            else:
                background_pair = []
                for grid in grids:
                    density = physical_SI[3] * _source_continuum_shape(grid, physical_SI[5])
                    background_pair.append(
                        propagate_source(
                            grid,
                            np.zeros_like(grid),
                            density,
                            model,
                            lines_enabled=False,
                            dark_enabled=False,
                            max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
                        )
                    )
                    calls += 1
                cache[key] = background_pair
            arrays["source_background_counts"][ci] = background_pair[1]
            dark = model.dark_rate_counts_s * model.exposure_s
            arrays["dark_counts"][ci] = dark
            reconstructed = line_pair[1] + background_pair[1] + dark
            arrays["reconstructed_counts"][ci] = reconstructed
            arrays["closure_residual_counts"][ci] = reconstructed - saved["cpu_expected_counts"][ci]
            fine = closure_statistics(saved["cpu_expected_counts"][ci], reconstructed)
            coarse = closure_statistics(
                saved["coarse_expected_counts"][ci], line_pair[0] + background_pair[0] + dark
            )
            line_error = _grid_error(*line_pair)
            background_error = _grid_error(*background_pair)
            row.update(
                fine_closure=fine,
                coarse_closure=coarse,
                line_grid_relative_l2=line_error,
                background_grid_relative_l2=background_error,
            )
            if not fine["passed"] or not coarse["passed"]:
                raise ValueError("component sum disagrees with saved CPU golden expectation")
            if max(line_error, background_error) > p["config"]["grid_relative_tolerance"]:
                raise ValueError("component coarse/fine grid QC failed")
            row["status"] = "ready"
        except Exception as error:
            row.update(
                status="numerical_failed", error=dict(type=type(error).__name__, message=str(error))
            )
        records.append(row)
    centers = np.asarray(sorted(t.wavelength_nm * 1e-9 for t in transitions))
    mask = np.broadcast_to(~arrays["bad_pixel_mask"], shape)
    exposure = np.asarray([r["exposure_s"] for r in cases])
    window_components = {
        name: scans.window_response(pixel, arrays[name], mask, exposure, centers)
        for name in (
            "line_counts",
            "source_background_counts",
            "dark_counts",
            "saved_expected_counts",
        )
    }
    windows = []
    for ci, row in enumerate(records):
        for li, center in enumerate(centers):
            values = {
                name: windows_for_cases[ci][li]
                for name, windows_for_cases in window_components.items()
            }
            valid = row["status"] == "ready" and all(
                v["status"] == "ready" for v in values.values()
            )
            total = values["saved_expected_counts"]["sum_counts"]
            status = (
                "ready"
                if valid
                else row["status"]
                if row["status"] != "ready"
                else "incomplete_window"
            )
            out = dict(
                case_index=ci,
                case_id=row["case_id"],
                line_index=li,
                wavelength_m=float(center),
                exposure_s=row["exposure_s"],
                status=status,
                pixel_count=values["line_counts"]["pixel_count"],
            )
            for name, value in values.items():
                out[name] = value["sum_counts"] if valid else None
                out[name + "_per_s"] = value["rate_counts_s"] if valid else None
            out["selected_lines_fraction"] = (
                values["line_counts"]["sum_counts"] / total
                if valid and total is not None and total > 0
                else None
            )
            windows.append(out)
    result = dict(
        schema_version="1.0.0",
        job_id=upstream["job_id"],
        job_directory=str(job.resolve()),
        created_utc=datetime.now(UTC).isoformat(),
        method="source_separated_cpu_pre_adc_replay",
        parameter_names_SI=list(TARGET_NAMES),
        parameter_units_SI=list(TARGET_UNITS),
        case_records=records,
        window_records=windows,
        line_count=len(centers),
        case_status_counts=dict(Counter(r["status"] for r in records)),
        all_cases_ready=all(r["status"] == "ready" for r in records),
        core_half_width_m=scans.CORE_HALF_WIDTH_M,
        plot_wavelength_bounds_m=p["config"]["plot_wavelength_bounds_m"],
        focus_wavelength_bounds_m=p["config"]["focus_wavelength_bounds_m"],
        wavelength_medium=instrument.model.wavelength_medium,
        atomic_sources=p["atomic_sources"],
        selection_review_status=p["selection_review_status"],
        source_grid_points_coarse=coarse_points,
        source_grid_points_fine=fine_points,
        grid_relative_tolerance=p["config"]["grid_relative_tolerance"],
        closure_rtol=CLOSURE_RTOL,
        closure_atol_counts=CLOSURE_ATOL_COUNTS,
        cpu_component_propagation_count=calls,
        background_pair_reuse_count=reused,
        new_noise_draw_count=0,
        new_fit_count=0,
        software_versions={
            name: version(name) for name in ("numpy", "scipy", "matplotlib", "pydantic", "PyYAML")
        },
        scope=(
            "aggregate selected-line emission, assumed source continuum and dark before ADC; "
            "no fitted observation background or isolated single-transition window intensity"
        ),
    )
    return result, arrays


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(buffer.getvalue(), encoding="utf-8")


def _figure(root: Path, p: dict[str, Any], arrays: dict[str, np.ndarray]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ready = [r for r in p["case_records"] if r["status"] == "ready"]
    if not ready:
        return
    row = ready[0]
    ci = row["case_index"]
    x = arrays["pixel_centers_m"] * 1e9
    bounds = np.asarray(p["focus_wavelength_bounds_m"]) * 1e9
    keep = (x >= bounds[0]) & (x <= bounds[1])
    fig, axes = plt.subplots(2, 1, figsize=(10, 7), constrained_layout=True)
    for name, color, label in (
        ("saved_expected_counts", "#203244", "Saved CPU total"),
        ("line_counts", "#14678a", "All selected lines"),
        ("source_background_counts", "#ad792e", "Source continuum"),
        ("dark_counts", "#438067", "Dark counts"),
    ):
        axes[0].plot(x[keep], arrays[name][ci, keep], color=color, lw=1.2, label=label)
    axes[0].set_ylabel("Linear expectation / counts")
    for r in ready:
        windows = [w for w in p["window_records"] if w["case_index"] == r["case_index"]]
        axes[1].plot(
            [w["wavelength_m"] * 1e9 for w in windows],
            [
                w["selected_lines_fraction"] if w["selected_lines_fraction"] is not None else np.nan
                for w in windows
            ],
            "o-",
            lw=1,
            ms=4,
            label=r["case_id"],
        )
    axes[1].set_ylabel("Selected-line fraction in window")
    for ax in axes:
        ax.grid(alpha=0.2)
        ax.legend(fontsize=8)
        ax.set_xlabel(f"{p['wavelength_medium']} wavelength / nm")
    fig.suptitle(
        f"Ar I source decomposition — {row['case_id']} (top)\n"
        "Pre-ADC expectation; not a fitted observation",
        fontsize=12,
    )
    fig.savefig(root / "source-components.png", dpi=160)
    plt.close(fig)


def run_reserved_job_components(job_directory: Path, root: Path) -> dict[str, Any]:
    state = inspect_job_components(root)
    inputs = _read(root / INPUTS)
    if state["status"] != "queued" or inputs["job_directory"] != str(job_directory.resolve()):
        raise ValueError("components are not queued for this job")
    with (root / "runner.claim.json").open("xb") as stream:
        stream.write(_canonical(dict(job_id=state["job_id"])) + b"\n")
    state["status"] = "running"
    _write_state(root, state)
    start = perf_counter()
    try:
        _check_sources(inputs["source_bindings"])
        payload, arrays = build_job_components(job_directory.resolve())
        payload["source_bindings"] = inputs["source_bindings"]
        np.savez_compressed(root / ARRAYS, allow_pickle=False, **dict[str, Any](arrays))
        _write_csv(root / "component-windows.csv", payload["window_records"])
        _write_csv(root / "component-cases.csv", payload["case_records"])
        _figure(root, payload, arrays)
        for language in ("zh", "en"):
            text = (
                "# 源谱线／背景／暗计数分解\n\n"
                "选定谱线总贡献与已有源背景分别通过同一 CPU 仪器链路，"
                "暗计数仅加一次。不是从含噪观测拟合或扣除背景，也不是逐跃迁窗口辐亮度。"
                "闭合检查针对饱和、噪声和 ADC 之前的线性期望，不能将 ADC 结果分量直接相加。\n\n"
                if language == "zh"
                else "# Source-line / continuum / dark decomposition\n\n"
                "Aggregate selected lines and "
                "the existing source continuum pass through the same CPU instrument separately. "
                "Dark is added once. This is not a background fit/subtraction from observations "
                "or an isolated transition-window radiance. Closure concerns linear expectation "
                "before saturation, noise and ADC; ADC components cannot simply be added.\n\n"
            )
            text += (
                f"Job: `{state['job_id']}` · cases: {payload['case_status_counts']}\n\n"
                f"Closure: rtol={CLOSURE_RTOL}; atol={CLOSURE_ATOL_COUNTS} counts. "
                f"New noise / fits: 0 / 0.\n\n"
                "[Window CSV](component-windows.csv) · [Case QC](component-cases.csv) · "
                "[NPZ](components.npz) · [Manifest](components.manifest.json)\n\n"
            )
            if (root / "source-components.png").is_file():
                text += "![Source components](source-components.png)\n"
            (root / f"components.{language}.md").write_text(text, encoding="utf-8")
        _check_sources(inputs["source_bindings"])
        payload["output_hashes"] = {
            p.name: file_sha256(p)
            for p in root.iterdir()
            if p.name not in {STATE, INPUTS, "runner.claim.json"}
        }
        (root / MANIFEST).write_bytes(_canonical(payload) + b"\n")
        state.update(
            status="completed",
            result=dict(
                case_status_counts=payload["case_status_counts"],
                all_cases_ready=payload["all_cases_ready"],
                window_count=len(payload["window_records"]),
            ),
        )
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - start
    state["artifacts"] = {
        p.name: file_sha256(p)
        for p in root.iterdir()
        if p.name not in {STATE, INPUTS, "runner.claim.json"}
    }
    _write_state(root, state)
    return state


def inspect_job_components(root: Path) -> dict[str, Any]:
    state = _read(root / STATE)
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    if (
        state["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest()
        or file_sha256(root / INPUTS) != state["inputs_sha256"]
    ):
        raise ValueError("component state/input checksum mismatch")
    inputs = _read(root / INPUTS)
    if inputs["job_id"] != state["job_id"] or inputs["job_directory"] != state["job_directory"]:
        raise ValueError("component state/input job mismatch")
    for name, digest in state["artifacts"].items():
        path = root / name
        if path.is_symlink() or path.parent != root or file_sha256(path) != digest:
            raise ValueError("component output hash mismatch")
    return state


def read_job_components(root: Path) -> dict[str, Any]:
    state = inspect_job_components(root)
    if state["status"] != "completed":
        raise ValueError("completed components required")
    payload = _read(root / MANIFEST)
    if payload["job_id"] != state["job_id"] or payload["job_directory"] != state["job_directory"]:
        raise ValueError("component manifest/job mismatch")
    with np.load(root / ARRAYS, allow_pickle=False) as stored:
        data = {name: scans_result_nullable(stored[name].tolist()) for name in stored.files}
    return dict(payload, arrays=data)


def scans_result_nullable(value: Any) -> Any:
    if isinstance(value, list):
        return [scans_result_nullable(item) for item in value]
    return None if isinstance(value, float) and not np.isfinite(value) else value
