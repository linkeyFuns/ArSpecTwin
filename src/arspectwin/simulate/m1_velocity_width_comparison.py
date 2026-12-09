"""One bounded same-state velocity/wavelength-width ablation with CPU golden evidence."""

from __future__ import annotations

import csv
import io
from collections import Counter
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import scipy
import scipy.constants
import yaml
from pydantic import Field, model_validator
from scipy.constants import c

from arspectwin.identifiability.m1_width_profile_run import source_metadata
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_joint_backend_audit import _signal_agreement
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.infer.m1_width_law_forward import M1WidthSourceState, build_width_law_forward
from arspectwin.instrument import simulate_general_spectrometer
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.preview import load_m1_simulation_preview_config
from arspectwin.spectra.gaussian_width_law import GaussianWidthLaw, WavelengthCoordinate
from arspectwin.spectra.lines import intrinsic_spectrum

INPUTS = "velocity-width.inputs.json"
STATE = "velocity-width.state.json"
RESULT = "velocity-width.manifest.json"
ARRAYS = "velocity-width.npz"
MODES = ("constant_wavelength", "constant_velocity")


class VelocityWidthComparisonConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    task_directory: Path
    pivot_wavelength_m: float = Field(gt=0, allow_inf_nan=False)
    source_grid_points: tuple[int, int]
    relative_l2_tolerance: float
    active_max_relative_tolerance: float

    @model_validator(mode="after")
    def fixed_scope(self) -> VelocityWidthComparisonConfig:
        coarse, fine = self.source_grid_points
        if not 10001 <= coarse < fine <= 1_000_001 or fine != 2 * (coarse - 1) + 1:
            raise ValueError("two predeclared nested source grids required")
        if self.relative_l2_tolerance != 1e-3 or self.active_max_relative_tolerance != 7e-3:
            raise ValueError("original recorded backend tolerances cannot be relaxed")
        return self


def inventory(root: Path) -> dict[str, str]:
    value = {}
    for path in root.rglob("*"):
        if path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(root):
            raise ValueError("width comparison inventory escape")
        if path.is_file() and path.name != STATE:
            value[path.relative_to(root).as_posix()] = pin(path)["sha256"]
    return value


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state["output_hashes"] = inventory(root)
    state["updated_utc"] = now()
    state.pop("content_sha256", None)
    state["content_sha256"] = digest(state)
    atomic_json(root / STATE, state)


def inspect_comparison(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = read_json(root / STATE)
    if state["directory"] != str(root) or state["content_sha256"] != digest(
        {k: v for k, v in state.items() if k != "content_sha256"}
    ):
        raise ValueError("width comparison state identity/hash mismatch")
    if inventory(root) != state["output_hashes"]:
        raise ValueError("width comparison output inventory mismatch")
    return state


def save_result(
    root: Path,
    rows: list[dict[str, Any]],
    state: dict[str, Any],
    arrays: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    existing = read_json(root / RESULT) if (root / RESULT).exists() else {}
    atomic_json(
        root / RESULT,
        dict(
            existing,
            schema_version="1.0.0",
            rows=rows,
            status=state["status"],
            cpu_propagations=state["cpu_propagations"],
            fast_predictions=state["fast_predictions"],
            inference_performed=False,
            measured_velocity_or_temperature=False,
            **(extra or {}),
        ),
    )
    if arrays is not None:
        np.savez(root / ARRAYS, **arrays)
    checkpoint(root, state)


def execute_comparison(
    root: Path, spec: dict[str, Any], rows: list[dict[str, Any]], state: dict[str, Any]
) -> None:
    cfg = VelocityWidthComparisonConfig.model_validate(spec["config"])
    directory = cfg.task_directory
    original = read_json(directory / task.SPEC)
    request = task.ObservationTaskRequest.model_validate(original["request"])
    model = task._load_instrument(request.instrument_config)
    preview = load_m1_simulation_preview_config(request.preview_config).config
    if preview.intrinsic_lorentz_hwhm_m != 0:
        raise ValueError("Gaussian source-line ablation only")
    packet = inputs.load_observation_packet(directory)
    masks = packet.arrays["usable_mask"] & task._geometry(request, packet, model)
    with np.load(directory / "continuum-basis.npz", allow_pickle=False) as saved:
        corners = saved["corner_unit_rate_counts_s"].copy()
    backend = build_width_law_forward(
        model,
        original["physical_bindings"],
        np.asarray(request.lower_parameters_SI),
        np.asarray(request.upper_parameters_SI),
        corners,
    )
    with np.load(directory / "results.npz", allow_pickle=False) as saved:
        references = saved["predicted_counts"][request.fit_arms.index("joint_shapes")].copy()
        if not np.array_equal(masks, saved["fit_mask"]):
            raise ValueError("original mask cannot change")
    centers = backend.line_centers_m
    coordinate: WavelengthCoordinate = (
        "vacuum"
        if model.wavelength_medium == WavelengthMedium.VACUUM
        else "air_constant_index_approximation"
    )
    grids = [
        np.linspace(
            preview.source_wavelength_min_nm * 1e-9, preview.source_wavelength_max_nm * 1e-9, count
        )
        for count in cfg.source_grid_points
    ]
    if not grids[0][0] < cfg.pivot_wavelength_m < grids[0][-1]:
        raise ValueError("comparison pivot must lie inside inherited wavelength domain")
    n, pixels, lines = len(rows), model.pixel_centers_m.size, centers.size
    arrays = dict(
        packet.arrays,
        fit_mask=masks,
        saved_joint_reference_counts=references,
        line_centers_m=centers,
        source_profile_offset_m=np.linspace(-150e-12, 150e-12, 3001),
    )
    for key in (
        "fast_total_counts",
        "fast_line_counts",
        "cpu_coarse_line_counts",
        "cpu_fine_line_counts",
    ):
        arrays[key] = np.full((n, pixels), np.nan)
    arrays["intrinsic_line_sigmas_m"] = np.full((n, lines), np.nan)
    arrays["integrated_line_radiance_W_m2_sr"] = np.full((n, lines), np.nan)
    arrays["source_unit_profiles_per_m"] = np.full(
        (n, 2, arrays["source_profile_offset_m"].size), np.nan
    )
    line_rows = []
    all_sources = [s.model_dump(mode="json") for s in backend.snapshot.sources]
    extra = dict(
        line_transition_ids=[t.transition_id for t in backend.transitions],
        wavelength_medium=model.wavelength_medium.value,
        wavelength_coordinate=coordinate,
        pivot_wavelength_m=cfg.pivot_wavelength_m,
        instrument_ILSF_fixed=True,
        atomic_source_provenance=all_sources,
        atomic_release_license_review_completed=False,
        constant_mode_replay_rtol=1e-12,
        constant_mode_replay_atol_counts=1e-10,
        tolerances=dict(
            relative_l2=cfg.relative_l2_tolerance,
            active_max_relative=cfg.active_max_relative_tolerance,
            active_floor_counts=1.0,
            active_floor_peak_fraction=1e-3,
        ),
        source_grid_points=list(cfg.source_grid_points),
        source_grid_steps_m=[float(g[1] - g[0]) for g in grids],
        max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
        air_dispersion_neglected=coordinate == "air_constant_index_approximation",
    )
    save_result(root, rows, state, arrays, extra)
    for ri, row in enumerate(rows):
        if row["reference_parameters_SI"] is None:
            row.update(status="source_blocked", error="saved joint fit has no estimate")
            save_result(root, rows, state, arrays)
            continue
        try:
            i, p = row["observation_index"], row["reference_parameters_SI"]
            source_state = M1WidthSourceState(
                excitation_temperature_K=p[0],
                total_upper_column_density_m2=p[1],
                source_background_amplitude_W_m2_sr_m=p[3],
                response_tilt_fraction=p[4],
                background_slope_fraction=p[5],
            )
            width = (
                dict(constant_sigma_m=p[2])
                if row["mode"] == "constant_wavelength"
                else dict(velocity_sigma_m_s=float(c * p[2] / cfg.pivot_wavelength_m))
            )
            law = GaussianWidthLaw(mode=row["mode"], wavelength_coordinate=coordinate, **width)
            radiance, sigmas = (
                backend.line_radiances_W_m2_sr(source_state),
                backend.line_sigmas_m(law),
            )
            exposure = float(packet.arrays["exposure_s"][i])
            row.update(
                width_law=law.model_dump(mode="json"),
                source_state_SI=source_state.model_dump(mode="json"),
                exposure_s=exposure,
            )
            if state["fast_predictions"] >= spec["budget"]["fast_predictions_upper_bound"]:
                raise RuntimeError("predeclared fast-prediction budget exhausted")
            state["fast_predictions"] += 1
            fast = backend.predict_line_counts_SI(source_state, law, exposure)
            full = fast + p[3] * backend.basis.unit_signal_counts(p[4], p[5]) * exposure
            arrays["fast_line_counts"][ri], arrays["fast_total_counts"][ri] = fast, full
            (
                arrays["intrinsic_line_sigmas_m"][ri],
                arrays["integrated_line_radiance_W_m2_sr"][ri],
            ) = sigmas, radiance
            offsets = arrays["source_profile_offset_m"]
            for k, j in enumerate((0, lines - 1)):
                arrays["source_unit_profiles_per_m"][ri, k] = np.exp(
                    -0.5 * (offsets / sigmas[j]) ** 2
                ) / (sigmas[j] * np.sqrt(2 * np.pi))
            for j, t in enumerate(backend.transitions):
                line_rows.append(
                    dict(
                        observation_index=i,
                        mode=row["mode"],
                        transition_id=t.transition_id,
                        line_center_m=float(centers[j]),
                        intrinsic_gaussian_sigma_m=float(sigmas[j]),
                        integrated_line_radiance_W_m2_sr=float(radiance[j]),
                    )
                )
            replay = (
                bool(np.allclose(full[masks[i]], references[i, masks[i]], rtol=1e-12, atol=1e-10))
                if row["mode"] == "constant_wavelength"
                else None
            )
            row["constant_mode_matches_saved_reference"] = replay
            if replay is False:
                raise ValueError("disabled width law does not reproduce saved reference")
            cpu = []
            tilted = response_tilt_model(replace(model, exposure_s=exposure), p[4])
            for gi, grid in enumerate(grids):
                if state["cpu_propagations"] >= spec["budget"]["cpu_propagations_upper_bound"]:
                    raise RuntimeError("predeclared CPU propagation budget exhausted")
                density = intrinsic_spectrum(grid, centers, radiance, sigmas, np.zeros(lines))
                state["cpu_propagations"] += 1
                expected = simulate_general_spectrometer(
                    grid,
                    density,
                    tilted,
                    rng=None,
                    max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
                    wavelength_medium=tilted.wavelength_medium,
                ).expected_linear_counts
                arrays["cpu_coarse_line_counts" if gi == 0 else "cpu_fine_line_counts"][ri] = (
                    expected
                )
                cpu.append(expected)
            dark = model.dark_rate_counts_s * exposure
            fast_l2, fast_max = _signal_agreement(cpu[1] - dark, fast - dark)
            grid_l2, grid_max = _signal_agreement(cpu[1] - dark, cpu[0] - dark)
            admitted = (
                fast_l2 <= cfg.relative_l2_tolerance
                and fast_max <= cfg.active_max_relative_tolerance
            )
            grid_ok = (
                grid_l2 <= cfg.relative_l2_tolerance
                and grid_max <= cfg.active_max_relative_tolerance
            )
            sigma = packet.arrays["sigma_counts"][i, masks[i]]
            y = packet.arrays["observed_counts"][i, masks[i]]
            residual, old_residual = (
                (full[masks[i]] - y) / sigma,
                (references[i, masks[i]] - y) / sigma,
            )
            difference = (full[masks[i]] - references[i, masks[i]]) / sigma
            row.update(
                status="compared"
                if admitted and grid_ok
                else "backend_outside_tolerance"
                if not admitted
                else "grid_qc_failed",
                error=None,
                CPU_golden_relative_l2=fast_l2,
                CPU_golden_active_max_relative=fast_max,
                grid_relative_l2=grid_l2,
                grid_active_max_relative=grid_max,
                line_sigma_min_m=float(sigmas.min()),
                line_sigma_max_m=float(sigmas.max()),
                weighted_model_change_l2=float(np.linalg.norm(difference)),
                weighted_model_change_max=float(np.max(np.abs(difference))),
                fixed_state_chi_square=float(residual @ residual),
                saved_reference_chi_square=float(old_residual @ old_residual),
                delta_chi_square_vs_saved_reference=float(
                    residual @ residual - old_residual @ old_residual
                ),
                source_line_area_relative_error_fine=float(
                    abs(
                        np.trapezoid(
                            density,
                            grids[1],
                        )
                        / radiance.sum()
                        - 1
                    )
                ),
            )
        except Exception as error:
            row.update(
                status="numerical_failed", error=dict(type=type(error).__name__, message=str(error))
            )
        save_result(root, rows, state, arrays)
    text = io.StringIO(newline="")
    writer = csv.DictWriter(
        text,
        fieldnames=[
            "observation_index",
            "mode",
            "transition_id",
            "line_center_m",
            "intrinsic_gaussian_sigma_m",
            "integrated_line_radiance_W_m2_sr",
        ],
    )
    writer.writeheader()
    writer.writerows(line_rows)
    (root / "velocity-width-lines-SI.csv").write_text(text.getvalue(), encoding="utf-8", newline="")
    from arspectwin.simulate.m1_velocity_width_figures import render_comparison

    render_comparison(root)
    table = "\n".join(
        f"| {r['observation_index']} | {r['mode']} | {r['status']} | "
        f"{r.get('CPU_golden_relative_l2')} | {r.get('weighted_model_change_l2')} |"
        for r in rows
    )
    for lang in ("zh", "en"):
        title = (
            "波长依赖本征高斯展宽对照"
            if lang == "zh"
            else "Wavelength-dependent intrinsic Gaussian widths"
        )
        note = (
            "同一保存状态、原生像素及固定仪器，只切换宽度规律。速度由800 nm处宽度匹配约定给定，"
            "不是测得或拟合的速度；空气波长使用常折射率近似。无新噪声，无参数重拟合。"
            if lang == "zh"
            else "Same saved state, native pixels and fixed instrument; only width law changes. "
            "Velocity is a width-matching convention at 800 nm, not a measured or fitted value. "
            "Air wavelengths use an explicit constant-index approximation. No noise or refit."
        )
        (root / ("velocity-width." + lang + ".md")).write_text(
            f"# {title}\n\n{note}\n\n"
            "| observation | law | status | CPU relative L2 | weighted model change L2 |\n"
            f"|---|---|---|---|---|\n{table}\n\n"
            "![Width laws](velocity-width-laws.png)\n\n"
            "![Native spectra](velocity-width-native.png)\n\n"
            "![Model differences](velocity-width-differences.png)\n",
            encoding="utf-8",
        )


def run_comparison(config_path: str | Path, output: str | Path) -> Path:
    config_file, root = Path(config_path).resolve(), Path(output).resolve()
    if root.exists():
        raise FileExistsError("new comparison directory required; no overwrite or resume")
    cfg = VelocityWidthComparisonConfig.model_validate(
        yaml.safe_load(config_file.read_text("utf-8"))
    )
    source = (config_file.parent / cfg.task_directory).resolve()
    workspace = Path(__file__).resolve().parents[3]
    protected = [
        source,
        *(workspace / name for name in ("src", "configs", "data", "tests", "docs")),
    ]
    if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
        raise ValueError("independent output directory required")
    meta = source_metadata(source)
    pins = merge_sources(
        [
            *meta["spec"]["source_bindings"],
            pin(config_file),
            *(pin(p) for p in source.rglob("*") if p.is_file()),
            *(pin(p) for p in (workspace / "src/arspectwin").rglob("*.py")),
            pin(workspace / "workflows/run_velocity_width_comparison.py"),
        ]
    )
    check_sources(pins)
    rows = [
        dict(
            observation_index=r["observation_index"],
            observation_id=r["observation_id"],
            source_fit_status=r["status"],
            reference_parameters_SI=r["estimated_physical"],
            mode=mode,
            status="pending",
            error=None,
        )
        for r in meta["records"]
        for mode in MODES
    ]
    eligible = sum(r["reference_parameters_SI"] is not None for r in rows)
    spec = dict(
        schema_version="1.0.0",
        method="same_saved_state_width_law_switch_CPU_golden_no_refit",
        config=cfg.model_copy(update={"task_directory": source}).model_dump(mode="json"),
        source_bindings=pins,
        rows=rows,
        budget=dict(
            retained_case_slots=len(rows),
            eligible_case_slots=eligible,
            fast_predictions_upper_bound=eligible,
            cpu_propagations_upper_bound=eligible * 2,
            optimizer_calls=0,
            new_noise_draws=0,
            training_calls=0,
            learning_predictions=0,
        ),
        constant_c=dict(
            value_m_s=float(c),
            implementation="scipy.constants.c",
            scipy_version=scipy.__version__,
            implementation_source=pin(Path(scipy.constants.__file__)),
            exact_SI_defining_constant=True,
            source_URL="https://www.nist.gov/si-redefinition/meter",
            access_date="2026-10-05",
            source_version="SI defining constant; SciPy " + scipy.__version__,
            value_content_sha256=digest(dict(c_m_s=float(c))),
        ),
        created_utc=now(),
        fit_parameters_unchanged=True,
        new_physical_process_switch=list(MODES),
    )
    spec["content_sha256"] = digest(spec)
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / INPUTS, spec)
    state = dict(
        directory=str(root),
        status="running",
        error=None,
        cpu_propagations=0,
        fast_predictions=0,
        budget=spec["budget"],
    )
    save_result(root, rows, state)
    started = perf_counter()
    try:
        check_sources(pins)
        execute_comparison(root, spec, rows, state)
        check_sources(pins)
        state["slot_status_counts"] = dict(Counter(r["status"] for r in rows))
        state["status"] = (
            "completed"
            if all(r["status"] == "compared" for r in rows)
            else "completed_with_retained_blocks_or_failures"
        )
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        for row in rows:
            if row["status"] == "pending":
                row.update(status="study_failed", error=state["error"])
        raise
    finally:
        state["duration_s"] = perf_counter() - started
        save_result(root, rows, state)
    return root
