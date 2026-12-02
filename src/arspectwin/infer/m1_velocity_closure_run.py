"""Run-once deterministic CPU/fast velocity closure with truth-free recovery packets."""

from __future__ import annotations

import csv
import io
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.identifiability.m1_observation_sensitivity import encode_support
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_joint_backend_audit import _signal_agreement
from arspectwin.infer.m1_width_law_forward import (
    M1WidthLawForward,
    M1WidthSourceState,
    build_width_law_forward,
)
from arspectwin.infer.m1_width_law_recovery import (
    WidthLawFitDomain,
    fit_width_law_observation,
    source_and_law,
)
from arspectwin.infer.m1_width_law_recovery_run import inspect_recovery
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.m1_velocity_closure import (
    cpu_total_counts,
    generate_pair,
    score_velocity_source,
)
from arspectwin.simulate.preview import load_m1_simulation_preview_config
from arspectwin.spectra.gaussian_width_law import WavelengthCoordinate

INPUTS = "velocity-closure.inputs.json"
STATE = "velocity-closure.state.json"
RESULT = "velocity-closure.manifest.json"
ARRAYS = "velocity-closure.npz"
CLAIM = "runner.claim.json"
KINDS = ("cpu_total", "fast_self_control")
MODES = ("constant_wavelength", "constant_velocity")


class VelocityClosureConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    parent_recovery_directory: Path
    source_state: M1WidthSourceState
    velocity_sigmas_m_s: tuple[float, ...] = Field(min_length=1, max_length=8)
    exposure_s: float = Field(gt=0, allow_inf_nan=False)
    display_pivot_wavelength_m: float = Field(gt=0, allow_inf_nan=False)
    max_nfev: int = Field(ge=1, le=200)
    max_forward_calls_per_attempt: int = Field(ge=1, le=1024)

    @model_validator(mode="after")
    def ordered_points(self) -> VelocityClosureConfig:
        values = np.asarray(self.velocity_sigmas_m_s)
        if not np.isfinite(values).all() or np.any(values <= 0) or np.any(np.diff(values) <= 0):
            raise ValueError(
                "positive finite increasing declared synthetic velocity points required"
            )
        return self


def parent_metadata(directory: Path) -> dict[str, Any]:
    state = inspect_recovery(directory)
    spec = read_json(directory / "width-law-recovery.inputs.json")
    result = read_json(directory / "width-law-recovery.manifest.json")
    if (
        state["status"] not in {"completed", "completed_with_retained_blocks_or_limits"}
        or state["error"] is not None
    ):
        raise ValueError("completed source-bound parent study required")
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("parent input hash mismatch")
    inputs.check_sources(spec["source_bindings"])
    eligible = [s for s in result["slots"] if s["parameters_SI"] is not None]
    if not eligible or any(s.get("endpoint_CPU_status") != "within_tolerance" for s in eligible):
        raise ValueError("recorded parent endpoint CPU admission required")
    original = read_json(Path(spec["task_directory"]) / task.SPEC)
    return dict(
        source_bindings=merge_sources(
            [*spec["source_bindings"], *(pin(p) for p in directory.rglob("*") if p.is_file())]
        ),
        task_directory=spec["task_directory"],
        domains=spec["domains"],
        fit_wavelength_bounds_m=original["request"]["fit_wavelength_bounds_m"],
        source_grid_points=spec["endpoint_cpu_source_grid_points"],
        relative_l2_tolerance=spec["relative_l2_tolerance"],
        active_max_relative_tolerance=spec["active_max_relative_tolerance"],
    )


def inventory(root: Path) -> dict[str, str]:
    value = {}
    for path in root.rglob("*"):
        if path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(root):
            raise ValueError("closure inventory escape")
        if path.is_file() and path.name != STATE:
            value[path.relative_to(root).as_posix()] = pin(path)["sha256"]
    return value


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state["output_hashes"], state["updated_utc"] = inventory(root), now()
    state.pop("content_sha256", None)
    state["content_sha256"] = digest(state)
    atomic_json(root / STATE, state)


def inspect_closure(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = read_json(root / STATE)
    if state["directory"] != str(root) or state["content_sha256"] != digest(
        {k: v for k, v in state.items() if k != "content_sha256"}
    ):
        raise ValueError("closure state identity/hash mismatch")
    if inventory(root) != state["output_hashes"]:
        raise ValueError("closure output inventory mismatch")
    return state


def prepare_closure(config_path: str | Path, output: str | Path) -> Path:
    path, root = Path(config_path).resolve(), Path(output).resolve()
    if root.exists():
        raise FileExistsError("new independent closure directory required")
    cfg = VelocityClosureConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
    parent = (path.parent / cfg.parent_recovery_directory).resolve()
    meta = parent_metadata(parent)
    workspace = Path(__file__).resolve().parents[3]
    protected = [
        parent,
        Path(meta["task_directory"]),
        *(workspace / n for n in ("src", "data", "configs", "docs", "tests")),
    ]
    if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
        raise ValueError("new independent output directory required")
    domain = WidthLawFitDomain.model_validate(meta["domains"]["constant_velocity"])
    state = cfg.source_state
    generation: list[dict[str, Any]] = []
    for i, velocity in enumerate(cfg.velocity_sigmas_m_s):
        p = [
            state.excitation_temperature_K,
            state.total_upper_column_density_m2,
            velocity,
            state.source_background_amplitude_W_m2_sr_m,
            state.response_tilt_fraction,
            state.background_slope_fraction,
        ]
        q = encode_support(p, domain.lower_parameters_SI, domain.upper_parameters_SI)
        if np.any(q <= 0) or np.any(q >= 1):
            raise ValueError(
                "declared source points must be strictly inside velocity recovery support"
            )
        generation.append(
            dict(point_index=i, parameters_velocity_SI=p, status="pending", error=None)
        )
    slots: list[dict[str, Any]] = [
        dict(
            point_index=g["point_index"],
            generation_kind=kind,
            observation_index=2 * g["point_index"] + ki,
            mode=mode,
            status="pending",
            error=None,
            parameters_SI=None,
            attempts=[
                dict(
                    attempt_index=j,
                    initial_support_fraction=f,
                    status="pending",
                    parameters_SI=None,
                    error=None,
                )
                for j, f in enumerate(
                    WidthLawFitDomain.model_validate(
                        meta["domains"][mode]
                    ).initial_support_fractions
                )
            ],
        )
        for g in generation
        for ki, kind in enumerate(KINDS)
        for mode in MODES
    ]
    attempts = sum(len(s["attempts"]) for s in slots)
    budget = dict(
        retained_generation_points=len(generation),
        retained_observation_rows=2 * len(generation),
        retained_fit_slots=len(slots),
        retained_attempt_slots=attempts,
        generation_cpu_propagations_upper_bound=len(generation),
        generation_fast_predictions_upper_bound=len(generation),
        endpoint_cpu_propagations_upper_bound=len(slots),
        optimizer_attempts_upper_bound=attempts,
        optimization_forward_calls_upper_bound=attempts * cfg.max_forward_calls_per_attempt,
        new_noise_draws=0,
        training_calls=0,
        learning_predictions=0,
    )
    sources = merge_sources(
        [
            *meta["source_bindings"],
            pin(path),
            *(pin(p) for p in (workspace / "src/arspectwin").rglob("*.py")),
            pin(workspace / "workflows/run_velocity_closure.py"),
        ]
    )
    inputs.check_sources(sources)
    spec = dict(
        schema_version="1.0.0",
        method="deterministic_known_velocity_CPU_total_fast_self_control_closure",
        config=cfg.model_copy(update={"parent_recovery_directory": parent}).model_dump(mode="json"),
        **{k: v for k, v in meta.items() if k != "source_bindings"},
        source_bindings=sources,
        generation_rows=generation,
        slots=slots,
        budget=budget,
        created_utc=now(),
        data_origin="explicit_synthetic_development_not_experiment",
        instrument_ILSF_fixed=True,
        new_physical_process=False,
        no_random_noise=True,
        confidence_interval_computed=False,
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
            generation_cpu_propagations=0,
            generation_fast_predictions=0,
            endpoint_cpu_propagations=0,
            optimizer_attempts=0,
            optimization_forward_calls=0,
        ),
    )
    return root


def recovery_request(root: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """No generation parameters or selected old fits in the optimizer request."""
    return dict(
        schema_version="1.0.0",
        observation_directory=str(root / "observations"),
        domains=spec["domains"],
        fit_wavelength_bounds_m=spec["fit_wavelength_bounds_m"],
        max_nfev=spec["config"]["max_nfev"],
        max_forward_calls_per_attempt=spec["config"]["max_forward_calls_per_attempt"],
        relative_l2_tolerance=spec["relative_l2_tolerance"],
        active_max_relative_tolerance=spec["active_max_relative_tolerance"],
        initialization_policy="predeclared_support_fractions_only_no_truth_ML_saved_fit",
        generation_metadata_read_by_fitter=False,
    )


def save_result(
    root: Path,
    generation: list[dict[str, Any]],
    slots: list[dict[str, Any]],
    state: dict[str, Any],
    arrays: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    old = read_json(root / RESULT) if (root / RESULT).exists() else {}
    atomic_json(
        root / RESULT,
        dict(
            old,
            schema_version="1.0.0",
            status=state["status"],
            generation_rows=generation,
            slots=slots,
            **{
                k: state[k]
                for k in (
                    "generation_cpu_propagations",
                    "generation_fast_predictions",
                    "endpoint_cpu_propagations",
                    "optimizer_attempts",
                    "optimization_forward_calls",
                )
            },
            **(extra or {}),
        ),
    )
    if arrays is not None:
        np.savez(root / ARRAYS, **arrays)
    checkpoint(root, state)


def recover_packet(
    request: dict[str, Any],
    backend: M1WidthLawForward,
    grid_m: Any,
    slots: list[dict[str, Any]],
    state: dict[str, Any],
    max_truncation: float,
    on_slot: Callable[[dict[str, Any]], None],
) -> dict[str, Any]:
    """The fitting phase receives observation-only arrays, declared domains and instrument state."""
    packet = inputs.load_observation_packet(request["observation_directory"])
    x = backend.model.pixel_centers_m
    geometry = (x >= request["fit_wavelength_bounds_m"][0]) & (
        x < request["fit_wavelength_bounds_m"][1]
    )
    if (
        packet.manifest.wavelength_medium != backend.model.wavelength_medium.value
        or not np.array_equal(packet.arrays["pixel_centers_m"], x)
        or not np.array_equal(packet.arrays["pixel_edges_m"], backend.model.pixel_edges_m)
        or np.any(packet.arrays["usable_mask"][:, ~geometry])
        or (
            backend.model.bad_pixel_indices
            and np.any(packet.arrays["usable_mask"][:, backend.model.bad_pixel_indices])
        )
    ):
        raise ValueError("original native geometry and medium required; no interpolation")
    arrays = dict(packet.arrays, line_centers_m=backend.line_centers_m)
    n, pixels = len(slots), backend.model.pixel_centers_m.size
    for key in ("fitted_counts", "weighted_residuals", "endpoint_CPU_total_counts"):
        arrays[key] = np.full((n, pixels), np.nan)
    arrays["attempt_predicted_counts"] = np.full((n, len(slots[0]["attempts"]), pixels), np.nan)
    coordinate: WavelengthCoordinate = (
        "vacuum"
        if backend.model.wavelength_medium == WavelengthMedium.VACUUM
        else "air_constant_index_approximation"
    )
    on_slot(arrays)
    for si, slot in enumerate(slots):
        i = slot["observation_index"]
        domain = WidthLawFitDomain.model_validate(request["domains"][slot["mode"]])
        slot.update(
            parameter_names=domain.parameter_names, parameter_units_SI=domain.parameter_units_SI
        )
        if packet.manifest.records[i].status != "ready":
            slot.update(status="source_blocked", error=packet.manifest.records[i].error_message)
            for attempt in slot["attempts"]:
                attempt.update(status="source_blocked", error=slot["error"])
            on_slot(arrays)
            continue
        trace: dict[str, Any] = {}
        cpu_trace: dict[str, Any] = {}
        try:

            def forward(p: Any, exposure: float, dom: WidthLawFitDomain = domain) -> Any:
                source, law = source_and_law(p, dom.mode, coordinate)
                return backend.predict_counts_SI(source, law, exposure)

            mask = packet.arrays["usable_mask"][i]
            exposure = float(packet.arrays["exposure_s"][i])
            result = fit_width_law_observation(
                forward,
                packet.arrays["observed_counts"][i],
                packet.arrays["sigma_counts"][i],
                mask,
                exposure,
                domain,
                max_nfev=request["max_nfev"],
                max_forward_calls_per_attempt=request["max_forward_calls_per_attempt"],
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
                cpu = cpu_total_counts(
                    backend,
                    grid_m,
                    result["parameters_SI"],
                    domain.mode,
                    exposure,
                    max_truncation,
                    cpu_trace,
                )
                arrays["endpoint_CPU_total_counts"][si] = cpu
                dark = backend.model.dark_rate_counts_s * exposure
                l2, maximum = _signal_agreement(cpu - dark, result["predicted_counts"] - dark)
                slot.update(
                    endpoint_CPU_relative_l2=l2,
                    endpoint_CPU_active_max_relative=maximum,
                    endpoint_CPU_status="within_tolerance"
                    if l2 <= request["relative_l2_tolerance"]
                    and maximum <= request["active_max_relative_tolerance"]
                    else "outside_tolerance",
                )
                if slot["endpoint_CPU_status"] != "within_tolerance":
                    slot["status"] = "endpoint_CPU_outside_tolerance"
        except Exception as error:
            slot.update(
                status="slot_failed", error=dict(type=type(error).__name__, message=str(error))
            )
            if trace.get("attempts"):
                partial = {a["attempt_index"]: a for a in trace["attempts"]}
                slot["attempts"] = [partial.get(j, a) for j, a in enumerate(slot["attempts"])]
            for attempt in slot["attempts"]:
                if attempt["status"] == "pending":
                    attempt.update(status="slot_failed", error=slot["error"])
        finally:
            state["optimization_forward_calls"] += trace.get("forward_calls", 0)
            state["optimizer_attempts"] += len(trace.get("attempts", []))
            state["endpoint_cpu_propagations"] += cpu_trace.get("cpu_propagations", 0)
        on_slot(arrays)
    return arrays


def execute_closure(
    root: Path,
    spec: dict[str, Any],
    generation: list[dict[str, Any]],
    slots: list[dict[str, Any]],
    state: dict[str, Any],
) -> None:
    cfg = VelocityClosureConfig.model_validate(spec["config"])
    directory = Path(spec["task_directory"])
    original = read_json(directory / task.SPEC)
    old_request = task.ObservationTaskRequest.model_validate(original["request"])
    model = task._load_instrument(old_request.instrument_config)
    preview = load_m1_simulation_preview_config(old_request.preview_config).config
    max_truncation = preview.max_ilsf_truncated_mass_fraction
    if preview.intrinsic_lorentz_hwhm_m != 0 or max_truncation is None:
        raise ValueError("Gaussian-only source and explicit ILSF truncation limit required")
    with np.load(directory / "continuum-basis.npz", allow_pickle=False) as saved:
        corners = saved["corner_unit_rate_counts_s"].copy()
    backend = build_width_law_forward(
        model,
        original["physical_bindings"],
        np.asarray(old_request.lower_parameters_SI),
        np.asarray(old_request.upper_parameters_SI),
        corners,
    )
    grid = np.linspace(
        preview.source_wavelength_min_nm * 1e-9,
        preview.source_wavelength_max_nm * 1e-9,
        spec["source_grid_points"],
    )
    pixels, n = model.pixel_centers_m.size, 2 * len(generation)
    observation = dict(
        pixel_centers_m=model.pixel_centers_m.copy(),
        pixel_edges_m=model.pixel_edges_m.copy(),
        observed_counts=np.full((n, pixels), np.nan),
        sigma_counts=np.full((n, pixels), np.nan),
        usable_mask=np.zeros((n, pixels), dtype=bool),
        exposure_s=np.full(n, cfg.exposure_s),
    )
    records = []
    for g in generation:
        trace: dict[str, Any] = {}
        try:
            generated = generate_pair(
                backend,
                grid,
                g["parameters_velocity_SI"],
                cfg.exposure_s,
                tuple(spec["fit_wavelength_bounds_m"]),
                max_truncation,
                spec["relative_l2_tolerance"],
                spec["active_max_relative_tolerance"],
                trace,
            )
            g.update({k: v for k, v in generated.items() if not isinstance(v, np.ndarray)})
            if g["status"] != "generated":
                g["error"] = dict(type="GenerationAdmission", message=g["status"])
        except Exception as error:
            g.update(
                status="generation_failed",
                error=dict(type=type(error).__name__, message=str(error)),
            )
        finally:
            state["generation_cpu_propagations"] += trace.get("cpu_propagations", 0)
            state["generation_fast_predictions"] += trace.get("fast_predictions", 0)
        for ki, kind in enumerate(KINDS):
            i = 2 * g["point_index"] + ki
            for target, key in (
                ("observed_counts", "cpu_counts" if kind == "cpu_total" else "fast_counts"),
                ("sigma_counts", "sigma_counts"),
                ("usable_mask", "usable_mask"),
            ):
                if key in trace:
                    observation[target][i] = trace[key]
            records.append(
                dict(
                    observation_id=f"velocity-point-{g['point_index']}-{kind}",
                    status="ready" if g["status"] == "generated" else "blocked",
                    source_status=g["status"],
                    error_message=None if g["status"] == "generated" else str(g["error"]),
                    source_global_index=i,
                )
            )
        save_result(root, generation, slots, state)
    atomic_json(
        root / "generation.manifest.json",
        dict(
            schema_version="1.0.0",
            rows=generation,
            data_origin=spec["data_origin"],
            wavelength_medium=model.wavelength_medium.value,
            no_random_noise=True,
            source_grid_points=grid.size,
            source_grid_step_m=float(grid[1] - grid[0]),
            CPU_scope="line_plus_source_continuum_same_transport_dark_once",
            source_bindings=spec["source_bindings"],
        ),
    )
    inputs.write_observation_packet(
        root / "observations",
        packet_id=cfg.study_id,
        source_kind="simulation_development",
        wavelength_medium=model.wavelength_medium.value,
        arrays=observation,
        records=records,
        source_bindings=[
            *spec["source_bindings"],
            dict(pin(root / "generation.manifest.json"), role="synthetic_generation_manifest"),
        ],
    )
    request = recovery_request(root, spec)
    atomic_json(root / "recovery-request.json", request)
    state["phase"] = "recover_observation_only_packet"
    arrays = recover_packet(
        request,
        backend,
        grid,
        slots,
        state,
        max_truncation,
        lambda values: save_result(root, generation, slots, state, values),
    )
    # Generation parameters enter only after recover_packet has returned for all branches.
    state["phase"] = "post_fit_synthetic_scoring"
    truth_rows = read_json(root / "generation.manifest.json")["rows"]
    for slot in slots:
        slot["synthetic_score"] = (
            None
            if slot["parameters_SI"] is None
            else score_velocity_source(
                slot["parameters_SI"],
                slot["mode"],
                truth_rows[slot["point_index"]]["parameters_velocity_SI"],
                cfg.display_pivot_wavelength_m,
            )
        )
    for actual, cap in (
        ("generation_cpu_propagations", "generation_cpu_propagations_upper_bound"),
        ("generation_fast_predictions", "generation_fast_predictions_upper_bound"),
        ("endpoint_cpu_propagations", "endpoint_cpu_propagations_upper_bound"),
        ("optimizer_attempts", "optimizer_attempts_upper_bound"),
        ("optimization_forward_calls", "optimization_forward_calls_upper_bound"),
    ):
        if state[actual] > spec["budget"][cap]:
            raise RuntimeError("declared budget exceeded: " + actual)
    save_result(
        root,
        generation,
        slots,
        state,
        arrays,
        dict(
            display_pivot_wavelength_m=cfg.display_pivot_wavelength_m,
            data_origin=spec["data_origin"],
            confidence_interval_computed=False,
            global_minimum_guaranteed=False,
            instrument_ILSF_fixed=True,
            no_random_noise=True,
            CPU_scope="full_line_plus_source_continuum_at_generation_and_fit_endpoints",
            source_grid_points=grid.size,
            max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
        ),
    )
    export_tables(root, slots, generation)
    from arspectwin.infer.m1_velocity_closure_figures import render_closure

    render_closure(root)


def export_tables(
    root: Path, slots: list[dict[str, Any]], generation: list[dict[str, Any]]
) -> None:
    rows: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    for s in slots:
        true = generation[s["point_index"]]["parameters_velocity_SI"]
        for j in range(6):
            rows.append(
                dict(
                    point_index=s["point_index"],
                    generation_kind=s["generation_kind"],
                    mode=s["mode"],
                    status=s["status"],
                    parameter_name=s["parameter_names"][j],
                    unit_SI=s["parameter_units_SI"][j],
                    estimated_SI=None if s["parameters_SI"] is None else s["parameters_SI"][j],
                    true_native_SI=true[j] if j != 2 or s["mode"] == "constant_velocity" else None,
                    common_absolute_error_SI=None
                    if s["synthetic_score"] is None
                    else s["synthetic_score"]["common_absolute_errors_SI"][j],
                    common_error_unit_SI=None
                    if s["synthetic_score"] is None
                    else s["synthetic_score"]["common_units_SI"][j],
                )
            )
        attempts.extend(
            dict(
                point_index=s["point_index"],
                generation_kind=s["generation_kind"],
                mode=s["mode"],
                **a,
            )
            for a in s["attempts"]
        )
    for name, records in (
        ("velocity-closure-parameters-SI.csv", rows),
        ("velocity-closure-attempts.csv", attempts),
    ):
        text = io.StringIO(newline="")
        writer = csv.DictWriter(
            text, fieldnames=list(dict.fromkeys(k for row in records for k in row))
        )
        writer.writeheader()
        writer.writerows(records)
        (root / name).write_text(text.getvalue(), encoding="utf-8", newline="")


def run_closure(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect_closure(root)
    if state["status"] != "prepared" or (root / CLAIM).exists():
        raise ValueError("closure runs once; no resume")
    spec = read_json(root / INPUTS)
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("closure inputs hash mismatch")
    with (root / CLAIM).open("x", encoding="utf-8") as handle:
        handle.write(now())
    generation, slots = spec["generation_rows"], spec["slots"]
    state["status"], state["phase"] = "running", "generate_explicit_synthetic_sources"
    save_result(root, generation, slots, state)
    started = perf_counter()
    try:
        inputs.check_sources(spec["source_bindings"])
        execute_closure(root, spec, generation, slots, state)
        inputs.check_sources(spec["source_bindings"])
        state["slot_status_counts"] = dict(Counter(s["status"] for s in slots))
        state["status"] = (
            "completed"
            if all(s["status"] == "converged" for s in slots)
            else "completed_with_retained_blocks_or_limits"
        )
        state["phase"] = "terminal"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        for row in [*generation, *slots]:
            if row["status"] == "pending":
                row.update(status="study_failed", error=state["error"])
                for attempt in row.get("attempts", []):
                    attempt.update(status="study_failed", error=state["error"])
        raise
    finally:
        state["duration_s"] = perf_counter() - started
        save_result(root, generation, slots, state)
    return root
