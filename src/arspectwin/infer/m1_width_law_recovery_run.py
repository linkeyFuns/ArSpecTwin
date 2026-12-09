"""Separate run-once recovery of saved observations under two unit-labelled width laws."""

from __future__ import annotations

import csv
import io
from collections import Counter
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator
from scipy.constants import c

from arspectwin.identifiability.m1_width_profile_run import source_metadata
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_joint_backend_audit import _signal_agreement
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.infer.m1_width_law_forward import build_width_law_forward
from arspectwin.infer.m1_width_law_recovery import (
    WidthLawFitDomain,
    fit_width_law_observation,
    source_and_law,
)
from arspectwin.instrument import simulate_general_spectrometer
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.m1_velocity_width_comparison import inspect_comparison
from arspectwin.simulate.preview import load_m1_simulation_preview_config
from arspectwin.spectra.gaussian_width_law import MAX_VELOCITY_SIGMA_OVER_C, WavelengthCoordinate
from arspectwin.spectra.lines import intrinsic_spectrum

INPUTS = "width-law-recovery.inputs.json"
STATE = "width-law-recovery.state.json"
RESULT = "width-law-recovery.manifest.json"
ARRAYS = "width-law-recovery.npz"
CLAIM = "runner.claim.json"
MODES = ("constant_wavelength", "constant_velocity")


class WidthLawRecoveryConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    comparison_directory: Path
    velocity_lower_m_s: float = Field(gt=0, allow_inf_nan=False)
    velocity_upper_m_s: float = Field(gt=0, allow_inf_nan=False)
    initial_support_fractions: tuple[float, ...] = Field(min_length=1, max_length=5)
    boundary_coordinate_tolerance: float = Field(gt=0, lt=1e-2)
    inter_start_coordinate_tolerance: float = Field(gt=0, lt=1)
    max_nfev: int = Field(ge=1, le=200)
    max_forward_calls_per_attempt: int = Field(ge=1, le=1024)

    @model_validator(mode="after")
    def velocity_domain(self) -> WidthLawRecoveryConfig:
        if not self.velocity_lower_m_s < self.velocity_upper_m_s <= c * MAX_VELOCITY_SIGMA_OVER_C:
            raise ValueError(
                "ordered independent velocity SI bounds within width-law scope required"
            )
        values = np.asarray(self.initial_support_fractions)
        if (
            not np.isfinite(values).all()
            or np.any((values <= 0) | (values >= 1))
            or np.any(np.diff(values) <= 0)
        ):
            raise ValueError("unique increasing interior support fractions required")
        return self


def comparison_metadata(directory: Path) -> dict[str, Any]:
    state = inspect_comparison(directory)
    if state["status"] not in {"completed", "completed_with_retained_blocks_or_failures"}:
        raise ValueError("completed saved width-law comparison required")
    spec, result = (
        read_json(directory / "velocity-width.inputs.json"),
        read_json(directory / "velocity-width.manifest.json"),
    )
    check_sources(spec["source_bindings"])
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("width-law source inputs hash mismatch")
    if (
        result["tolerances"]["relative_l2"] != 1e-3
        or result["tolerances"]["active_max_relative"] != 7e-3
    ):
        raise ValueError("original recorded CPU tolerances required")
    eligible = [r for r in result["rows"] if r["reference_parameters_SI"] is not None]
    if not eligible or any(r["status"] != "compared" for r in eligible):
        raise ValueError("eligible width-law cases must have recorded CPU admission")
    source = Path(spec["config"]["task_directory"])
    meta = source_metadata(source)
    return dict(
        task_directory=source,
        source_bindings=spec["source_bindings"],
        records=meta["records"],
        request=meta["spec"]["request"],
        endpoint_cpu_source_grid_points=result["source_grid_points"][-1],
        relative_l2_tolerance=1e-3,
        active_max_relative_tolerance=7e-3,
    )


def inventory(root: Path) -> dict[str, str]:
    value = {}
    for path in root.rglob("*"):
        if path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(root):
            raise ValueError("recovery inventory escape")
        if path.is_file() and path.name != STATE:
            value[path.relative_to(root).as_posix()] = pin(path)["sha256"]
    return value


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state["output_hashes"] = inventory(root)
    state["updated_utc"] = now()
    state.pop("content_sha256", None)
    state["content_sha256"] = digest(state)
    atomic_json(root / STATE, state)


def inspect_recovery(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = read_json(root / STATE)
    if state["directory"] != str(root) or state["content_sha256"] != digest(
        {k: v for k, v in state.items() if k != "content_sha256"}
    ):
        raise ValueError("recovery state identity/hash mismatch")
    if inventory(root) != state["output_hashes"]:
        raise ValueError("recovery output inventory mismatch")
    return state


def prepare_recovery(config_path: str | Path, output: str | Path) -> Path:
    path, root = Path(config_path).resolve(), Path(output).resolve()
    if root.exists():
        raise FileExistsError("new independent recovery directory required")
    cfg = WidthLawRecoveryConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
    comparison = (path.parent / cfg.comparison_directory).resolve()
    meta = comparison_metadata(comparison)
    workspace = Path(__file__).resolve().parents[3]
    protected = [
        comparison,
        meta["task_directory"],
        *(workspace / n for n in ("src", "data", "configs", "docs", "tests")),
    ]
    if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
        raise ValueError("new independent output directory required")
    domains = {}
    for mode in MODES:
        lo, hi = (list(meta["request"][n]) for n in ("lower_parameters_SI", "upper_parameters_SI"))
        if mode == "constant_velocity":
            lo[2], hi[2] = cfg.velocity_lower_m_s, cfg.velocity_upper_m_s
        domain = WidthLawFitDomain.model_validate(
            dict(
                mode=mode,
                lower_parameters_SI=lo,
                upper_parameters_SI=hi,
                initial_support_fractions=cfg.initial_support_fractions,
                boundary_coordinate_tolerance=cfg.boundary_coordinate_tolerance,
                inter_start_coordinate_tolerance=cfg.inter_start_coordinate_tolerance,
            )
        )
        domains[mode] = domain.model_dump(mode="json")
    slots = [
        dict(
            observation_index=r["observation_index"],
            observation_id=r["observation_id"],
            source_fit_status=r["status"],
            reference_parameters_SI=r["estimated_physical"],
            mode=mode,
            status="pending",
            error=None,
            parameters_SI=None,
            attempts=[
                dict(
                    attempt_index=k,
                    initial_support_fraction=f,
                    status="pending",
                    parameters_SI=None,
                    error=None,
                )
                for k, f in enumerate(cfg.initial_support_fractions)
            ],
        )
        for r in meta["records"]
        for mode in MODES
    ]
    eligible = sum(s["reference_parameters_SI"] is not None for s in slots)
    budget = dict(
        retained_case_slots=len(slots),
        retained_attempt_slots=len(slots) * len(cfg.initial_support_fractions),
        optimizer_attempts_upper_bound=eligible * len(cfg.initial_support_fractions),
        optimization_forward_calls_upper_bound=eligible
        * len(cfg.initial_support_fractions)
        * cfg.max_forward_calls_per_attempt,
        endpoint_line_forward_calls_upper_bound=eligible,
        endpoint_cpu_propagations_upper_bound=eligible,
        new_noise_draws=0,
        training_calls=0,
        learning_predictions=0,
        starts="predeclared_support_fractions_only_no_truth_ML_or_saved_solution_initialization",
    )
    sources = merge_sources(
        [
            *meta["source_bindings"],
            pin(path),
            *(pin(p) for p in comparison.rglob("*") if p.is_file()),
            *(pin(p) for p in (workspace / "src/arspectwin").rglob("*.py")),
            pin(workspace / "workflows/run_width_law_recovery.py"),
        ]
    )
    check_sources(sources)
    spec = dict(
        schema_version="1.0.0",
        method="independent_same_observation_width_law_recovery_fixed_ILSF",
        config=cfg.model_copy(update={"comparison_directory": comparison}).model_dump(mode="json"),
        task_directory=str(meta["task_directory"]),
        source_bindings=sources,
        domains=domains,
        slots=slots,
        budget=budget,
        endpoint_cpu_source_grid_points=meta["endpoint_cpu_source_grid_points"],
        relative_l2_tolerance=meta["relative_l2_tolerance"],
        active_max_relative_tolerance=meta["active_max_relative_tolerance"],
        created_utc=now(),
        instrument_ILSF_fixed=True,
        new_physical_process=False,
        confidence_interval_computed=False,
        measured_velocity_or_temperature=False,
    )
    spec["content_sha256"] = digest(spec)
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / INPUTS, spec)
    checkpoint(
        root,
        dict(
            directory=str(root),
            status="prepared",
            error=None,
            budget=budget,
            optimization_forward_calls=0,
            optimizer_attempts=0,
            endpoint_line_forward_calls=0,
            endpoint_cpu_propagations=0,
        ),
    )
    return root


def save_result(
    root: Path,
    slots: list[dict[str, Any]],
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
            status=state["status"],
            slots=slots,
            optimization_forward_calls=state["optimization_forward_calls"],
            optimizer_attempts=state["optimizer_attempts"],
            endpoint_line_forward_calls=state["endpoint_line_forward_calls"],
            endpoint_cpu_propagations=state["endpoint_cpu_propagations"],
            confidence_interval_computed=False,
            global_minimum_guaranteed=False,
            measured_velocity_or_temperature=False,
            **(extra or {}),
        ),
    )
    if arrays is not None:
        np.savez(root / ARRAYS, **arrays)
    checkpoint(root, state)


def execute_recovery(
    root: Path, spec: dict[str, Any], slots: list[dict[str, Any]], state: dict[str, Any]
) -> None:
    directory = Path(spec["task_directory"])
    cfg = WidthLawRecoveryConfig.model_validate(spec["config"])
    original = read_json(directory / task.SPEC)
    request = task.ObservationTaskRequest.model_validate(original["request"])
    model, packet = (
        task._load_instrument(request.instrument_config),
        inputs.load_observation_packet(directory),
    )
    preview = load_m1_simulation_preview_config(request.preview_config).config
    if preview.intrinsic_lorentz_hwhm_m != 0:
        raise ValueError("Gaussian source only")
    with np.load(directory / "continuum-basis.npz", allow_pickle=False) as saved:
        corners = saved["corner_unit_rate_counts_s"].copy()
    backend = build_width_law_forward(
        model,
        original["physical_bindings"],
        np.asarray(request.lower_parameters_SI),
        np.asarray(request.upper_parameters_SI),
        corners,
    )
    masks = packet.arrays["usable_mask"] & task._geometry(request, packet, model)
    with np.load(directory / "results.npz", allow_pickle=False) as saved:
        references = saved["predicted_counts"][request.fit_arms.index("joint_shapes")].copy()
        if not np.array_equal(masks, saved["fit_mask"]):
            raise ValueError("original fit mask cannot change")
    coordinate: WavelengthCoordinate = (
        "vacuum"
        if model.wavelength_medium == WavelengthMedium.VACUUM
        else "air_constant_index_approximation"
    )
    n, pixels, lines = len(slots), model.pixel_centers_m.size, len(backend.transitions)
    arrays = dict(
        packet.arrays,
        fit_mask=masks,
        saved_joint_reference_counts=references,
        line_centers_m=backend.line_centers_m,
    )
    for key in (
        "fitted_counts",
        "weighted_residuals",
        "endpoint_fast_line_counts",
        "endpoint_CPU_line_counts",
    ):
        arrays[key] = np.full((n, pixels), np.nan)
    arrays["attempt_predicted_counts"] = np.full(
        (n, len(cfg.initial_support_fractions), pixels), np.nan
    )
    arrays["endpoint_line_sigmas_m"] = np.full((n, lines), np.nan)
    grid = np.linspace(
        preview.source_wavelength_min_nm * 1e-9,
        preview.source_wavelength_max_nm * 1e-9,
        spec["endpoint_cpu_source_grid_points"],
    )
    save_result(
        root,
        slots,
        state,
        arrays,
        dict(
            inputs_manifest_sha256=pin(root / INPUTS)["sha256"],
            wavelength_coordinate=coordinate,
            instrument_ILSF_fixed=True,
            source_grid_points=grid.size,
            relative_l2_tolerance=spec["relative_l2_tolerance"],
            active_max_relative_tolerance=spec["active_max_relative_tolerance"],
            max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
            endpoint_CPU_scope="line_source_only_saved_continuum_unchanged",
            display_pivot_wavelength_m=8e-7,
        ),
    )
    for si, slot in enumerate(slots):
        if slot["reference_parameters_SI"] is None:
            slot.update(status="source_blocked", error="original saved joint slot has no estimate")
            for attempt in slot["attempts"]:
                attempt.update(status="source_blocked", error=slot["error"])
            save_result(root, slots, state, arrays)
            continue
        trace: dict[str, Any] = {}
        try:
            i = slot["observation_index"]
            domain = WidthLawFitDomain.model_validate(spec["domains"][slot["mode"]])
            slot.update(
                parameter_names=domain.parameter_names, parameter_units_SI=domain.parameter_units_SI
            )

            def forward(p: Any, exposure: float, fit_domain: WidthLawFitDomain = domain) -> Any:
                source_state, law = source_and_law(p, fit_domain.mode, coordinate)
                return backend.predict_counts_SI(source_state, law, exposure)

            exposure = float(packet.arrays["exposure_s"][i])
            result = fit_width_law_observation(
                forward,
                packet.arrays["observed_counts"][i],
                packet.arrays["sigma_counts"][i],
                masks[i],
                exposure,
                domain,
                max_nfev=cfg.max_nfev,
                max_forward_calls_per_attempt=cfg.max_forward_calls_per_attempt,
                trace=trace,
            )
            slot.update(
                {
                    k: v
                    for k, v in result.items()
                    if k
                    not in {"predicted_counts", "weighted_residuals", "attempt_predicted_counts"}
                }
            )
            slot["fit_status"] = result["status"]
            for key, source_key in (
                ("fitted_counts", "predicted_counts"),
                ("weighted_residuals", "weighted_residuals"),
                ("attempt_predicted_counts", "attempt_predicted_counts"),
            ):
                arrays[key][si] = result[source_key]
            if result["parameters_SI"] is not None:
                sigma = packet.arrays["sigma_counts"][i, masks[i]]
                old_residual = (
                    references[i, masks[i]] - packet.arrays["observed_counts"][i, masks[i]]
                ) / sigma
                slot.update(
                    saved_reference_chi_square=float(old_residual @ old_residual),
                    delta_chi_square_vs_saved_reference=float(
                        result["chi_square"] - old_residual @ old_residual
                    ),
                    exposure_s=exposure,
                )
                source_state, law = source_and_law(result["parameters_SI"], domain.mode, coordinate)
                slot["source_state_SI"], slot["width_law"] = (
                    source_state.model_dump(mode="json"),
                    law.model_dump(mode="json"),
                )
                widths, radiance = (
                    backend.line_sigmas_m(law),
                    backend.line_radiances_W_m2_sr(source_state),
                )
                state["endpoint_line_forward_calls"] += 1
                fast_line = backend.predict_line_counts_SI(source_state, law, exposure)
                arrays["endpoint_fast_line_counts"][si], arrays["endpoint_line_sigmas_m"][si] = (
                    fast_line,
                    widths,
                )
                density = intrinsic_spectrum(
                    grid, backend.line_centers_m, radiance, widths, np.zeros(lines)
                )
                state["endpoint_cpu_propagations"] += 1
                current = response_tilt_model(
                    replace(model, exposure_s=exposure), source_state.response_tilt_fraction
                )
                cpu_line = simulate_general_spectrometer(
                    grid,
                    density,
                    current,
                    rng=None,
                    max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
                    wavelength_medium=current.wavelength_medium,
                ).expected_linear_counts
                arrays["endpoint_CPU_line_counts"][si] = cpu_line
                dark = model.dark_rate_counts_s * exposure
                l2, maximum = _signal_agreement(cpu_line - dark, fast_line - dark)
                slot.update(
                    endpoint_CPU_relative_l2=l2,
                    endpoint_CPU_active_max_relative=maximum,
                    endpoint_CPU_status="within_tolerance"
                    if l2 <= spec["relative_l2_tolerance"]
                    and maximum <= spec["active_max_relative_tolerance"]
                    else "outside_tolerance",
                )
                if slot["endpoint_CPU_status"] != "within_tolerance":
                    slot["status"] = "endpoint_CPU_outside_tolerance"
        except Exception as error:
            slot.update(
                status="slot_failed", error=dict(type=type(error).__name__, message=str(error))
            )
            if trace.get("attempts"):
                slot["attempts"] = trace["attempts"]
            for attempt in slot["attempts"]:
                if attempt["status"] == "pending":
                    attempt.update(status="slot_failed", error=slot["error"])
        finally:
            state["optimization_forward_calls"] += trace.get("forward_calls", 0)
            state["optimizer_attempts"] += len(trace.get("attempts", []))
        save_result(root, slots, state, arrays)
    for actual, cap in (
        ("optimizer_attempts", "optimizer_attempts_upper_bound"),
        ("optimization_forward_calls", "optimization_forward_calls_upper_bound"),
        ("endpoint_line_forward_calls", "endpoint_line_forward_calls_upper_bound"),
        ("endpoint_cpu_propagations", "endpoint_cpu_propagations_upper_bound"),
    ):
        if state[actual] > spec["budget"][cap]:
            raise AssertionError("predeclared recovery budget exceeded")
    parameter_rows, attempt_rows = [], []
    for slot in slots:
        domain = WidthLawFitDomain.model_validate(spec["domains"][slot["mode"]])
        for j, (name, unit) in enumerate(
            zip(domain.parameter_names, domain.parameter_units_SI, strict=True)
        ):
            parameter_rows.append(
                dict(
                    observation_index=slot["observation_index"],
                    observation_id=slot["observation_id"],
                    mode=slot["mode"],
                    status=slot["status"],
                    parameter_name=name,
                    unit_SI=unit,
                    estimated_value=None
                    if slot["parameters_SI"] is None
                    else slot["parameters_SI"][j],
                )
            )
        for attempt in slot["attempts"]:
            attempt_rows.append(
                dict(observation_index=slot["observation_index"], mode=slot["mode"], **attempt)
            )
    for name, rows in (
        ("width-law-parameters-SI.csv", parameter_rows),
        ("width-law-attempts.csv", attempt_rows),
    ):
        text = io.StringIO(newline="")
        writer = csv.DictWriter(
            text, fieldnames=list(dict.fromkeys(k for row in rows for k in row))
        )
        writer.writeheader()
        writer.writerows(rows)
        (root / name).write_text(text.getvalue(), encoding="utf-8", newline="")
    from arspectwin.infer.m1_width_law_recovery_figures import render_recovery

    render_recovery(root)
    table = "\n".join(
        f"| {s['observation_index']} | {s['mode']} | {s['status']} | "
        f"{s.get('chi_square')} | {s.get('endpoint_CPU_status')} |"
        for s in slots
    )
    for lang in ("zh", "en"):
        title = (
            "两种本征宽度规律的独立恢复"
            if lang == "zh"
            else "Independent recovery under two intrinsic-width laws"
        )
        note = (
            "同一原生观测、原权重与掩码，固定ILSF；速度边界与初值单独声明。局部最小二乘，不计算置信区间，不推断热温度或物理准确率。"
            if lang == "zh"
            else (
                "Same native observations/weights/masks and fixed ILSF. "
                "Separate velocity-unit domain. Local WLS, no confidence interval, "
                "thermal-temperature or physical-accuracy inference."
            )
        )
        (root / ("width-law-recovery." + lang + ".md")).write_text(
            f"# {title}\n\n{note}\n\n"
            "| observation | law | status | chi square | CPU admission |\n"
            f"|---|---|---|---|---|\n{table}\n\n"
            "![Fit and residuals](width-law-recovery-fit.png)\n\n"
            "![Parameter shifts](width-law-recovery-parameters.png)\n\n"
            "![Recovered widths](width-law-recovery-widths.png)\n",
            encoding="utf-8",
        )


def run_recovery(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect_recovery(root)
    if state["status"] != "prepared" or (root / CLAIM).exists():
        raise ValueError("recovery runs once; no resume")
    spec = read_json(root / INPUTS)
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("recovery inputs hash mismatch")
    with (root / CLAIM).open("x", encoding="utf-8") as handle:
        handle.write(now())
    slots = spec["slots"]
    state["status"] = "running"
    save_result(root, slots, state)
    started = perf_counter()
    try:
        check_sources(spec["source_bindings"])
        execute_recovery(root, spec, slots, state)
        check_sources(spec["source_bindings"])
        state["slot_status_counts"] = dict(Counter(s["status"] for s in slots))
        state["status"] = (
            "completed"
            if all(s["status"] == "converged" for s in slots)
            else "completed_with_retained_blocks_or_limits"
        )
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        for slot in slots:
            if slot["status"] == "pending":
                slot.update(status="study_failed", error=state["error"])
                for attempt in slot["attempts"]:
                    attempt.update(status="study_failed", error=state["error"])
        raise
    finally:
        state["duration_s"] = perf_counter() - started
        save_result(root, slots, state)
    return root
