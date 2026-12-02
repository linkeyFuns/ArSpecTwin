"""Run-once new-scenario M1 simulation/planning/paired recovery coordinator.

Existing CPU transport and numerical kernels are reused; no new physical process.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.identifiability.m1_observation_sensitivity import encode_support
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer import m1_velocity_closure_run as closure
from arspectwin.infer.m1_planned_exposure_recovery import export_tables, summarize
from arspectwin.infer.m1_velocity_exposure_run import scale_cpu_mean_and_sigma_counts
from arspectwin.infer.m1_velocity_noise_run import (
    MODES,
    recover_noise_packet,
    sample_saved_expectation,
)
from arspectwin.infer.m1_width_law_forward import M1WidthSourceState, build_width_law_forward
from arspectwin.infer.m1_width_law_recovery import WidthLawFitDomain
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.instrument.exposure_plan import plan_exposure_from_expected_counts
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m1_saved_exposure_plan import NamedExposurePolicy
from arspectwin.simulate.m1_scenario_pipeline_report import render_pipeline
from arspectwin.simulate.m1_velocity_closure import generate_pair, score_velocity_source
from arspectwin.simulate.preview import load_m1_simulation_preview_config

INPUTS = "scenario-pipeline.inputs.json"
STATE = "scenario-pipeline.state.json"
RESULT = "scenario-pipeline.manifest.json"
ARRAYS = "scenario-pipeline.npz"
CLAIM = "runner.claim.json"
COUNTERS = (
    "backend_builds",
    "generation_cpu_propagations",
    "generation_fast_predictions",
    "scaled_mean_rows",
    "noise_draws",
    "optimizer_attempts",
    "optimization_forward_calls",
    "endpoint_cpu_propagations",
)


class ScenarioPipelineConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    pipeline_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    parent_recovery_directory: Path
    parent_manifest_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    source_state: M1WidthSourceState
    velocity_sigmas_m_s: tuple[float, ...] = Field(min_length=1, max_length=4)
    reference_exposure_s: float = Field(gt=0, allow_inf_nan=False)
    display_pivot_wavelength_m: float = Field(gt=0, allow_inf_nan=False)
    policies: tuple[NamedExposurePolicy, ...] = Field(min_length=1, max_length=8)
    execution_policy_id: str
    noisy_replicates: int = Field(ge=0, le=8)
    noise_mode: Literal["shot_only", "shot_read"]
    random_seed: int = Field(ge=0, le=2**32 - 1)
    max_nfev: int = Field(ge=1, le=200)
    max_forward_calls_per_attempt: int = Field(ge=1, le=1024)
    maximum_cpu_propagations: int = Field(ge=1, le=12)
    maximum_optimizer_attempts: int = Field(ge=1, le=216)
    maximum_optimization_forward_calls: int = Field(ge=1, le=221184)

    @model_validator(mode="after")
    def explicit_selection(self) -> ScenarioPipelineConfig:
        v = np.asarray(self.velocity_sigmas_m_s)
        if not np.isfinite(v).all() or np.any(v <= 0) or np.any(np.diff(v) <= 0):
            raise ValueError("positive finite increasing synthetic velocity sigmas required")
        ids = [p.policy_id for p in self.policies]
        if len(set(ids)) != len(ids) or self.execution_policy_id not in ids:
            raise ValueError("unique policies and one registered execution policy required")
        return self


def clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [clean(v) for v in value]
    if isinstance(value, np.generic):
        return clean(value.item())
    return None if isinstance(value, float) and not np.isfinite(value) else value


def load_context(parent: Path) -> dict[str, Any]:
    meta = closure.parent_metadata(parent)
    original = read_json(Path(meta["task_directory"]) / task.SPEC)
    request = task.ObservationTaskRequest.model_validate(original["request"])
    preview = load_m1_simulation_preview_config(request.preview_config).config
    model = load_general_spectrometer_config(request.instrument_config).model
    if (
        preview.intrinsic_lorentz_hwhm_m != 0
        or preview.max_ilsf_truncated_mass_fraction is None
        or model.nonlinearity_curvature != 0
    ):
        raise ValueError(
            "existing Gaussian source, explicit truncation and linear detector required"
        )
    return dict(
        meta,
        source_wavelength_bounds_m=[
            preview.source_wavelength_min_nm * 1e-9,
            preview.source_wavelength_max_nm * 1e-9,
        ],
        max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
    )


def inventory(root: Path) -> dict[str, str]:
    records = {}
    for path in sorted(root.rglob("*")):
        no_links(path)
        if not path.resolve().is_relative_to(root):
            raise ValueError("pipeline output escape")
        if path.is_file() and path != root / STATE:
            records[path.relative_to(root).as_posix()] = pin(path)["sha256"]
    return records


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state.update(output_hashes=inventory(root), updated_utc=now())
    state["content_sha256"] = digest({k: v for k, v in state.items() if k != "content_sha256"})
    atomic_json(root / STATE, state)


def inspect_pipeline(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    state = read_json(root / STATE)
    if (
        state["directory"] != str(root)
        or state["content_sha256"]
        != digest({k: v for k, v in state.items() if k != "content_sha256"})
        or state["output_hashes"] != inventory(root)
        or state["inputs_sha256"] != pin(root / INPUTS)["sha256"]
    ):
        raise ValueError("pipeline state/input/inventory hash mismatch")
    if state["status"] not in {
        "prepared",
        "running",
        "completed",
        "completed_with_retained_blocks_or_limits",
        "failed",
    }:
        raise ValueError("pipeline lifecycle status unsupported")
    exceeded = [key for key in COUNTERS if state[key] > state["budget"][key + "_upper_bound"]]
    if any(not isinstance(state[key], int) or state[key] < 0 for key in COUNTERS) or (
        exceeded and (state["status"] != "failed" or exceeded != state["budget_violation"])
    ):
        raise ValueError("pipeline counters/budget failure record mismatch")
    return state


def prepare_pipeline(config_path: str | Path, directory: str | Path) -> Path:
    """Freeze declared slots and budgets without loading arrays or running physics."""
    path, raw = Path(config_path).absolute(), Path(directory).absolute()
    no_links(path)
    no_links(raw)
    origin = pin(path)
    cfg = ScenarioPipelineConfig.model_validate(yaml.safe_load(path.read_bytes()))
    parent = path.parent / cfg.parent_recovery_directory
    no_links(parent)
    parent = parent.resolve()
    parent_pin = pin(parent / "width-law-recovery.manifest.json")
    if parent_pin["sha256"] != cfg.parent_manifest_sha256:
        raise ValueError("parent manifest hash mismatch")
    root = raw.resolve()
    safe_output(root, [parent])
    meta = load_context(parent)
    safe_output(root, [parent, Path(meta["task_directory"])])
    domains = {mode: WidthLawFitDomain.model_validate(meta["domains"][mode]) for mode in MODES}
    if len({d.initial_support_fractions for d in domains.values()}) != 1:
        raise ValueError("paired models need identical predeclared start fractions")
    source = cfg.source_state
    generation: list[dict[str, Any]] = []
    for i, velocity in enumerate(cfg.velocity_sigmas_m_s):
        parameters = [
            source.excitation_temperature_K,
            source.total_upper_column_density_m2,
            velocity,
            source.source_background_amplitude_W_m2_sr_m,
            source.response_tilt_fraction,
            source.background_slope_fraction,
        ]
        domain = domains["constant_velocity"]
        q = encode_support(parameters, domain.lower_parameters_SI, domain.upper_parameters_SI)
        if np.any(q <= 0) or np.any(q >= 1):
            raise ValueError("explicit synthetic source must be strictly inside declared support")
        generation.append(
            dict(point_index=i, parameters_velocity_SI=parameters, status="pending", error=None)
        )
    plans = [
        dict(
            point_index=g["point_index"],
            policy_id=p.policy_id,
            status="pending",
            plan=None,
            error=None,
            selected_for_execution=p.policy_id == cfg.execution_policy_id,
        )
        for p in cfg.policies
        for g in generation
    ]
    observations: list[dict[str, Any]] = []
    slots: list[dict[str, Any]] = []
    for g in generation:
        for draw in range(1 + cfg.noisy_replicates):
            i = len(observations)
            observations.append(
                dict(
                    observation_index=i,
                    point_index=g["point_index"],
                    job_key=f"point-{g['point_index']:03d}",
                    draw_index=draw,
                    noise_mode="off" if draw == 0 else cfg.noise_mode,
                    exposure_s=None,
                    status="pending",
                    error=None,
                    seed_entropy=[cfg.random_seed, 129, g["point_index"], draw],
                )
            )
            for mode, domain in domains.items():
                slots.append(
                    dict(
                        observation_index=i,
                        point_index=g["point_index"],
                        job_key=f"point-{g['point_index']:03d}",
                        draw_index=draw,
                        noise_mode=observations[-1]["noise_mode"],
                        exposure_s=None,
                        mode=mode,
                        status="pending",
                        error=None,
                        parameters_SI=None,
                        synthetic_score=None,
                        parameter_names=domain.parameter_names,
                        parameter_units_SI=domain.parameter_units_SI,
                        endpoint_CPU_selected=draw == 0,
                        endpoint_CPU_status="pending" if draw == 0 else "not_independently_checked",
                        attempts=[
                            dict(
                                attempt_index=j,
                                initial_support_fraction=f,
                                status="pending",
                                parameters_SI=None,
                                error=None,
                            )
                            for j, f in enumerate(domain.initial_support_fractions)
                        ],
                    )
                )
    n, attempts = len(generation), sum(len(s["attempts"]) for s in slots)
    budget = dict(
        backend_builds_upper_bound=1,
        generation_cpu_propagations_upper_bound=n,
        generation_fast_predictions_upper_bound=n,
        scaled_mean_rows_upper_bound=n,
        noise_draws_upper_bound=n * cfg.noisy_replicates,
        optimizer_attempts_upper_bound=attempts,
        optimization_forward_calls_upper_bound=attempts * cfg.max_forward_calls_per_attempt,
        endpoint_cpu_propagations_upper_bound=2 * n,
    )
    if (
        3 * n > cfg.maximum_cpu_propagations
        or attempts > cfg.maximum_optimizer_attempts
        or budget["optimization_forward_calls_upper_bound"] > cfg.maximum_optimization_forward_calls
    ):
        raise ValueError("explicit total computation ceiling is below declared worst-case budget")
    workspace = Path(__file__).resolve().parents[3]
    sources = merge_sources(
        [
            *meta["source_bindings"],
            origin,
            parent_pin,
            pin(Path(__file__)),
            pin(workspace / "src/arspectwin/simulate/m1_scenario_pipeline_report.py"),
            pin(workspace / "workflows/run_scenario_pipeline.py"),
        ]
    )
    for record in sources:
        no_links(Path(record["path"]))
    inputs.check_sources(sources)
    spec = dict(
        schema_version="1.0.0",
        method="new_scenario_CPU_plan_sample_observation_only_paired_recovery",
        config=cfg.model_copy(update={"parent_recovery_directory": parent}).model_dump(mode="json"),
        context={k: v for k, v in meta.items() if k != "source_bindings"},
        source_bindings=sources,
        generation_rows=generation,
        plans=plans,
        observations=observations,
        slots=slots,
        budget=budget,
        preparation_scientific_calls=0,
        generation_metadata_read_by_fitter=False,
        data_origin="explicit_synthetic_development_not_experiment",
        new_physical_process=False,
        external_physical_data_added=False,
        created_utc=now(),
    )
    spec["content_sha256"] = digest(spec)
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / INPUTS, spec)
    checkpoint(
        root,
        dict(
            directory=str(root),
            status="prepared",
            phase="prepared",
            error=None,
            budget=budget,
            budget_violation=[],
            inputs_sha256=pin(root / INPUTS)["sha256"],
            duration_s=None,
            **dict.fromkeys(COUNTERS, 0),
        ),
    )
    return root


def build_runtime(spec: dict[str, Any]) -> tuple[Any, Any]:
    context = spec["context"]
    directory = Path(context["task_directory"])
    original = read_json(directory / task.SPEC)
    request = task.ObservationTaskRequest.model_validate(original["request"])
    model = load_general_spectrometer_config(request.instrument_config).model
    with np.load(directory / "continuum-basis.npz", allow_pickle=False) as saved:
        corners = saved["corner_unit_rate_counts_s"].copy()
    backend = build_width_law_forward(
        model,
        original["physical_bindings"],
        np.asarray(request.lower_parameters_SI),
        np.asarray(request.upper_parameters_SI),
        corners,
    )
    grid = np.linspace(
        context["source_wavelength_bounds_m"][0],
        context["source_wavelength_bounds_m"][1],
        context["source_grid_points"],
    )
    return backend, grid


def check_budget(state: dict[str, Any]) -> None:
    state["budget_violation"] = [
        key for key in COUNTERS if state[key] > state["budget"][key + "_upper_bound"]
    ]
    if state["budget_violation"]:
        raise RuntimeError(
            "declared computation budget exceeded: " + ",".join(state["budget_violation"])
        )


def save_result(
    root: Path, spec: dict[str, Any], state: dict[str, Any], arrays: dict[str, Any] | None = None
) -> None:
    atomic_json(
        root / RESULT,
        clean(
            dict(
                schema_version="1.0.0",
                pipeline_id=spec["config"]["pipeline_id"],
                status=state["status"],
                phase=state["phase"],
                error=state["error"],
                generation_rows=spec["generation_rows"],
                plans=spec["plans"],
                observations=spec["observations"],
                slots=spec["slots"],
                summary=summarize(spec["observations"], spec["slots"]),
                counters={key: state[key] for key in COUNTERS},
                budget=state["budget"],
                confidence_interval_computed=False,
                global_minimum_guaranteed=False,
                data_origin=spec["data_origin"],
                generation_metadata_read_by_fitter=False,
            )
        ),
    )
    if arrays is not None:
        np.savez(root / ARRAYS, **arrays)
    checkpoint(root, state)


def recovery_request(root: Path, spec: dict[str, Any]) -> dict[str, Any]:
    return dict(
        schema_version="1.0.0",
        observation_directory=str(root / "observations"),
        **{
            k: spec["context"][k]
            for k in (
                "domains",
                "fit_wavelength_bounds_m",
                "relative_l2_tolerance",
                "active_max_relative_tolerance",
            )
        },
        max_nfev=spec["config"]["max_nfev"],
        max_forward_calls_per_attempt=spec["config"]["max_forward_calls_per_attempt"],
        initialization_policy="support_fractions_only_no_truth_ML_saved_fit",
        generation_metadata_read_by_fitter=False,
    )


def execute_pipeline(root: Path, spec: dict[str, Any], state: dict[str, Any]) -> None:
    cfg = ScenarioPipelineConfig.model_validate(spec["config"])
    backend, grid = build_runtime(spec)
    state["backend_builds"] += 1
    model, context = backend.model, spec["context"]
    n, pixels = len(spec["observations"]), model.pixel_centers_m.size
    arrays = dict(
        pixel_centers_m=model.pixel_centers_m.copy(),
        pixel_edges_m=model.pixel_edges_m.copy(),
        observed_counts=np.full((n, pixels), np.nan),
        sigma_counts=np.full((n, pixels), np.nan),
        usable_mask=np.zeros((n, pixels), dtype=bool),
        exposure_s=np.full(n, np.nan),
    )
    expectations = np.full((len(spec["generation_rows"]), pixels), np.nan)
    save_result(root, spec, state)
    state["phase"] = "CPU_generation_and_exposure_planning"
    policies = {p.policy_id: p.policy for p in cfg.policies}
    for g in spec["generation_rows"]:
        point = g["point_index"]
        trace: dict[str, Any] = {}
        generated: dict[str, Any] = {}
        try:
            generated = generate_pair(
                backend,
                grid,
                g["parameters_velocity_SI"],
                cfg.reference_exposure_s,
                tuple(context["fit_wavelength_bounds_m"]),
                context["max_ilsf_truncated_mass_fraction"],
                context["relative_l2_tolerance"],
                context["active_max_relative_tolerance"],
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
            partial_mean = generated.get("cpu_counts", trace.get("cpu_counts"))
            if partial_mean is not None:
                expectations[point] = partial_mean
            np.savez(
                root / "CPU-reference-means.npz",
                pixel_centers_m=model.pixel_centers_m,
                pixel_edges_m=model.pixel_edges_m,
                expected_linear_counts=expectations,
                reference_exposure_s=np.full(expectations.shape[0], cfg.reference_exposure_s),
            )
            save_result(root, spec, state, arrays)
        mean = generated.get("cpu_counts", trace.get("cpu_counts"))
        for row in (p for p in spec["plans"] if p["point_index"] == point):
            if g["status"] != "generated":
                row.update(status="source_blocked", error=g["error"])
                continue
            try:
                planned = plan_exposure_from_expected_counts(
                    np.asarray(mean, dtype=np.float64),
                    reference_exposure_s=cfg.reference_exposure_s,
                    model=model,
                    signal_target_mask=generated["usable_mask"],
                    policy=policies[row["policy_id"]],
                )
                row.update(
                    status=planned.status,
                    plan=asdict(planned),
                    error=None
                    if planned.status == "ready"
                    else dict(type="PlanningBlock", message=planned.status),
                )
            except Exception as error:
                row.update(
                    status="planning_failed",
                    error=dict(type=type(error).__name__, message=str(error)),
                )
        primary = next(
            p for p in spec["plans"] if p["point_index"] == point and p["selected_for_execution"]
        )
        rows = [r for r in spec["observations"] if r["point_index"] == point]
        if primary["status"] != "ready":
            for row in rows:
                row.update(
                    status="source_blocked", source_status=primary["status"], error=primary["error"]
                )
        else:
            exposure = primary["plan"]["selected_exposure_s"]
            scaled, sigma = scale_cpu_mean_and_sigma_counts(
                mean, model, cfg.reference_exposure_s, exposure
            )
            state["scaled_mean_rows"] += 1
            for row in rows:
                i = row["observation_index"]
                row["exposure_s"] = float(exposure)
                arrays["exposure_s"][i], arrays["sigma_counts"][i] = exposure, sigma
                sample_trace: dict[str, Any] = {}
                try:
                    sampled, status, message = sample_saved_expectation(
                        scaled,
                        model,
                        np.ones(pixels, dtype=bool),
                        row["noise_mode"],
                        row["seed_entropy"],
                        sample_trace,
                    )
                    if sampled.shape != (pixels,) or not np.isfinite(sampled).all():
                        raise ValueError("sample native geometry/counts invalid")
                    arrays["observed_counts"][i] = sampled
                    if status == "ready":
                        arrays["usable_mask"][i] = generated["usable_mask"]
                    row.update(
                        status="ready" if status == "ready" else "source_blocked",
                        source_status=status,
                        error=None
                        if status == "ready"
                        else dict(type="SampleAdmission", message=message or status),
                    )
                except Exception as error:
                    row.update(
                        status="source_blocked",
                        source_status="sample_failed",
                        error=dict(type=type(error).__name__, message=str(error)),
                    )
                    if "observed_counts" in sample_trace:
                        arrays["observed_counts"][i] = sample_trace["observed_counts"]
                finally:
                    state["noise_draws"] += sample_trace.get("noise_draws", 0)
                    # Preserve each realized row before another draw can fail or be interrupted.
                    save_result(root, spec, state, arrays)
            for slot in (s for s in spec["slots"] if s["point_index"] == point):
                slot["exposure_s"] = exposure
        check_budget(state)
        save_result(root, spec, state)
    np.savez(
        root / "CPU-reference-means.npz",
        pixel_centers_m=model.pixel_centers_m,
        pixel_edges_m=model.pixel_edges_m,
        expected_linear_counts=expectations,
        reference_exposure_s=np.full(expectations.shape[0], cfg.reference_exposure_s),
    )
    records = [
        dict(
            observation_id=f"point-{r['point_index']:03d}-draw-{r['draw_index']:03d}",
            status="ready" if r["status"] == "ready" else "blocked",
            source_status=r.get("source_status", r["status"]),
            error_message=None if r["error"] is None else str(r["error"]),
            source_global_index=r["observation_index"],
        )
        for r in spec["observations"]
    ]
    inputs.write_observation_packet(
        root / "observations",
        packet_id=cfg.pipeline_id,
        source_kind="simulation_development",
        wavelength_medium=model.wavelength_medium.value,
        arrays=arrays,
        records=records,
        source_bindings=[*spec["source_bindings"], pin(root / INPUTS)],
    )
    request = recovery_request(root, spec)
    atomic_json(root / "recovery-request.json", request)
    state["phase"] = "observation_only_paired_recovery"

    def on_slot(values: dict[str, Any]) -> None:
        check_budget(state)
        save_result(root, spec, state, values)

    fitted = recover_noise_packet(
        request,
        backend,
        grid,
        spec["slots"],
        state,
        context["max_ilsf_truncated_mass_fraction"],
        on_slot,
    )
    state["phase"] = "post_fit_synthetic_scoring"
    # The generation rows are not passed to the observation-only recovery phase.
    truth = {g["point_index"]: g["parameters_velocity_SI"] for g in spec["generation_rows"]}
    for slot in spec["slots"]:
        if slot["parameters_SI"] is not None:
            slot["synthetic_score"] = score_velocity_source(
                slot["parameters_SI"],
                slot["mode"],
                truth[slot["point_index"]],
                cfg.display_pivot_wavelength_m,
            )
            slot["synthetic_reference_parameters_velocity_SI"] = truth[slot["point_index"]]
    fitted["line_centers_m"] = backend.line_centers_m
    check_budget(state)
    state.update(
        status="completed"
        if all(s["status"] == "converged" for s in spec["slots"])
        else "completed_with_retained_blocks_or_limits",
        phase="saved_result_rendering",
    )
    save_result(root, spec, state, fitted)
    result = read_json(root / RESULT)
    export_tables(root, spec["slots"], result["summary"])
    atomic_json(root / "render-snapshot.json", result)
    render_pipeline(root)


def run_pipeline(directory: str | Path) -> Path:
    """Explicit single execution; failures and interruptions remain inspectable, never retried."""
    root = Path(directory).resolve()
    state = inspect_pipeline(root)
    if state["status"] != "prepared" or (root / CLAIM).exists():
        raise ValueError("pipeline runs once; no implicit resume or replay")
    spec = read_json(root / INPUTS)
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("pipeline inputs hash mismatch")
    with (root / CLAIM).open("x", encoding="utf-8") as stream:
        stream.write(now())
    state.update(status="running", phase="check_sources")
    started = perf_counter()
    interruption = None
    try:
        for record in spec["source_bindings"]:
            no_links(Path(record["path"]))
        inputs.check_sources(spec["source_bindings"])
        execute_pipeline(root, spec, state)
        inputs.check_sources(spec["source_bindings"])
        state["phase"] = "terminal"
    except BaseException as error:
        state.update(
            status="failed",
            phase="terminal",
            error=dict(type=type(error).__name__, message=str(error)),
        )
        for row in [
            *spec["generation_rows"],
            *spec["plans"],
            *spec["observations"],
            *spec["slots"],
        ]:
            if row["status"] == "pending":
                row.update(status="study_failed", error=state["error"])
            for attempt in row.get("attempts", []):
                if attempt["status"] == "pending":
                    attempt.update(status="study_failed", error=state["error"])
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            interruption = error
    finally:
        state["duration_s"] = perf_counter() - started
        state["status_counts"] = dict(Counter(s["status"] for s in spec["slots"]))
        save_result(root, spec, state)
    if interruption is not None:
        raise interruption
    return root
