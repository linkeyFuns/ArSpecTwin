"""Run-once paired recovery of selected saved exposure jobs, without new detector draws."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer import m1_velocity_exposure_run as exposure
from arspectwin.infer import m1_velocity_noise_run as noise
from arspectwin.infer.m1_width_law_forward import build_width_law_forward
from arspectwin.infer.m1_width_law_recovery import WidthLawFitDomain
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_planned_exposure_job as jobs
from arspectwin.simulate.m1_velocity_closure import score_velocity_source
from arspectwin.simulate.preview import load_m1_simulation_preview_config

INPUTS = "planned-recovery.inputs.json"
STATE = "planned-recovery.state.json"
RESULT = "planned-recovery.manifest.json"
ARRAYS = "planned-recovery.npz"
CLAIM = "runner.claim.json"
COUNTERS = (*noise.COUNTERS, "backend_builds", "generation_cpu_propagations")


class PlannedRecoveryConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    bundle_directory: Path
    bundle_manifest_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    selected_plan_row_indices: tuple[int, ...] = Field(min_length=1, max_length=4)
    endpoint_CPU_draw_index: int = Field(ge=0, le=8)
    max_nfev: int = Field(ge=1, le=200)
    max_forward_calls_per_attempt: int = Field(ge=1, le=1024)

    @model_validator(mode="after")
    def ordered_selection(self) -> PlannedRecoveryConfig:
        indices = self.selected_plan_row_indices
        if min(indices) < 0 or any(a >= b for a, b in zip(indices, indices[1:], strict=False)):
            raise ValueError("increasing unique nonnegative selected rows required")
        return self


def _load_context(source: Path) -> dict[str, Any]:
    state = exposure.inspect_exposure(source)
    spec = read_json(source / exposure.INPUTS)
    if not state["status"].startswith("completed") or state["error"] is not None:
        raise ValueError("completed linear exposure source required")
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("exposure context hash mismatch")
    inputs.check_sources(spec["source_bindings"])
    directory = Path(spec["task_directory"])
    original = read_json(directory / task.SPEC)
    request = task.ObservationTaskRequest.model_validate(original["request"])
    preview = load_m1_simulation_preview_config(request.preview_config).config
    if preview.intrinsic_lorentz_hwhm_m != 0 or preview.max_ilsf_truncated_mass_fraction is None:
        raise ValueError("Gaussian source and explicit ILSF truncation required")
    return dict(
        **{
            k: spec[k]
            for k in (
                "task_directory",
                "domains",
                "fit_wavelength_bounds_m",
                "source_grid_points",
                "relative_l2_tolerance",
                "active_max_relative_tolerance",
                "display_pivot_wavelength_m",
                "parent_closure_directory",
                "source_bindings",
            )
        },
        source_wavelength_bounds_m=[
            preview.source_wavelength_min_nm * 1e-9,
            preview.source_wavelength_max_nm * 1e-9,
        ],
        max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
    )


def inventory(root: Path) -> dict[str, str]:
    result = {}
    for path in sorted(root.rglob("*")):
        no_links(path)
        if not path.resolve().is_relative_to(root):
            raise ValueError("recovery inventory escape")
        if path.is_file() and path.name != STATE:
            result[path.relative_to(root).as_posix()] = pin(path)["sha256"]
    return result


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state.update(output_hashes=inventory(root), updated_utc=now())
    state["content_sha256"] = digest({k: v for k, v in state.items() if k != "content_sha256"})
    atomic_json(root / STATE, state)


def inspect_recovery(directory: str | Path) -> dict[str, Any]:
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
        raise ValueError("recovery state/input/inventory hash mismatch")
    for key in COUNTERS:
        if not 0 <= state[key] <= state["budget"][key + "_upper_bound"]:
            raise ValueError("recorded recovery budget exceeded")
    return state


def prepare_recovery(config_path: str | Path, directory: str | Path) -> Path:
    """Metadata/hashes only: do not decode arrays, construct a forward or fit."""
    path, raw = Path(config_path).resolve(), Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    cfg = PlannedRecoveryConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
    bundle_root = (path.parent / cfg.bundle_directory).resolve()
    jobs.safe_output(root, [bundle_root])
    manifest = bundle_root / "exposure-jobs.manifest.json"
    if pin(manifest)["sha256"] != cfg.bundle_manifest_sha256:
        raise ValueError("bundle manifest hash mismatch")
    bundle = read_json(manifest)
    if (
        bundle["status"] not in {"prepared", "prepared_with_retained_blocks"}
        or bundle["automatic_execution"] is not False
    ):
        raise ValueError("complete explicit-execution bundle required")
    parent_cfg = bundle["config"]
    parent = jobs.load_bound_plan(
        Path(parent_cfg["plan_directory"]), parent_cfg["plan_manifest_sha256"]
    )
    if len(bundle["rows"]) != len(parent["rows"]) or cfg.selected_plan_row_indices[-1] >= len(
        bundle["rows"]
    ):
        raise ValueError("bundle/selection plan identity mismatch")
    context = _load_context(Path(parent_cfg["source_exposure_directory"]))
    jobs.safe_output(
        root,
        [
            bundle_root,
            Path(context["task_directory"]),
            Path(context["parent_closure_directory"]),
            Path(parent_cfg["plan_directory"]),
            Path(parent_cfg["source_exposure_directory"]),
        ],
    )
    domains = {
        mode: WidthLawFitDomain.model_validate(context["domains"][mode]) for mode in noise.MODES
    }
    if len({d.initial_support_fractions for d in domains.values()}) != 1:
        raise ValueError("same declared start fractions required for paired recovery")
    sources = [
        *parent["source_bindings"],
        *parent["outputs"],
        *context["source_bindings"],
        pin(Path(parent_cfg["plan_directory"]) / "exposure-plan.manifest.json"),
        pin(manifest),
        bundle["config_origin"],
        *bundle["immutable_request_files"],
        pin(path),
    ]
    catalog: list[dict[str, Any]] = []
    observations: list[dict[str, Any]] = []
    slots: list[dict[str, Any]] = []
    selected_jobs: list[dict[str, Any]] = []
    instrument_hash = None
    for i, row in enumerate(bundle["rows"]):
        key = f"row-{i:03d}"
        plan = parent["rows"][i]
        if row["plan_row_index"] != i or any(
            row[k] != plan[k] for k in ("point_index", "mean_index", "policy_id")
        ):
            raise ValueError("bundle row identity mismatch")
        selected = i in cfg.selected_plan_row_indices
        record = dict(row, job_key=key, selected_for_recovery=selected)
        if row["status"] != "queued":
            if selected:
                raise ValueError("selected row has no executable exposure task")
            catalog.append(record)
            continue
        job = bundle_root / "jobs" / key
        no_links(job)
        if Path(row["job_directory"]) != job:
            raise ValueError("bounded registered job directory required")
        state = jobs.inspect_planned_exposure_job(job)
        record.update(status=state["status"], error=state["error"])
        catalog.append(record)
        if not selected:
            continue
        if state["status"] not in {"completed", "failed"}:
            raise ValueError("selected jobs must be terminal; never run them implicitly")
        request = read_json(job / "request.resolved.json")
        job_spec = read_json(job / "job.inputs.manifest.json")
        if (
            request["plan_row_index"] != i
            or request["plan_manifest_sha256"] != parent_cfg["plan_manifest_sha256"]
            or request["plan_directory"] != parent_cfg["plan_directory"]
            or request["source_exposure_directory"] != parent_cfg["source_exposure_directory"]
            or request["exposure_s"] != plan["plan"]["selected_exposure_s"]
        ):
            raise ValueError("selected job/plan identity mismatch")
        inputs.check_sources(job_spec["source_bindings"])
        current_hash = pin(job / "instrument.snapshot.json")["sha256"]
        if instrument_hash is not None and instrument_hash != current_hash:
            raise ValueError("one common fixed instrument snapshot required")
        instrument_hash = current_hash
        if cfg.endpoint_CPU_draw_index >= len(state["sample_statuses"]):
            raise ValueError("selected endpoint draw index absent")
        sources.extend(job_spec["source_bindings"])
        sources.extend(pin(p) for p in job.rglob("*") if p.is_file())
        selected_jobs.append(
            dict(
                job_key=key,
                directory=str(job),
                status=state["status"],
                exposure_s=request["exposure_s"],
            )
        )
        records = (
            read_json(job / "outputs/observations/observations.manifest.json")["records"]
            if state["status"] == "completed"
            else None
        )
        for draw in state["sample_statuses"]:
            oi, di = len(observations), draw["draw_index"]
            if records is not None and len(records) != len(state["sample_statuses"]):
                raise ValueError("all declared observation records required")
            ready = records is not None and records[di]["status"] == "ready"
            observations.append(
                dict(
                    observation_index=oi,
                    job_key=key,
                    job_directory=str(job),
                    point_index=row["point_index"],
                    source_draw_index=di,
                    draw_index=di,
                    noise_mode=draw["noise_mode"],
                    exposure_s=request["exposure_s"],
                    status="ready" if ready else "source_blocked",
                    error=None if ready else (draw["error"] or state["error"]),
                )
            )
            for mode in noise.MODES:
                dom = domains[mode]
                slots.append(
                    dict(
                        observation_index=oi,
                        point_index=row["point_index"],
                        job_key=key,
                        draw_index=di,
                        noise_mode=draw["noise_mode"],
                        exposure_s=request["exposure_s"],
                        mode=mode,
                        status="pending",
                        error=None,
                        parameters_SI=None,
                        synthetic_score=None,
                        parameter_names=dom.parameter_names,
                        parameter_units_SI=dom.parameter_units_SI,
                        endpoint_CPU_selected=di == cfg.endpoint_CPU_draw_index,
                        endpoint_CPU_status="pending"
                        if di == cfg.endpoint_CPU_draw_index
                        else "not_independently_checked",
                        attempts=[
                            dict(
                                attempt_index=j,
                                initial_support_fraction=f,
                                status="pending",
                                parameters_SI=None,
                                error=None,
                            )
                            for j, f in enumerate(dom.initial_support_fractions)
                        ],
                    )
                )
    attempts = sum(len(s["attempts"]) for s in slots)
    budget = dict(
        noise_draws_upper_bound=0,
        generation_cpu_propagations_upper_bound=0,
        backend_builds_upper_bound=1,
        optimizer_attempts_upper_bound=attempts,
        optimization_forward_calls_upper_bound=attempts * cfg.max_forward_calls_per_attempt,
        endpoint_cpu_propagations_upper_bound=sum(s["endpoint_CPU_selected"] for s in slots),
    )
    workspace = Path(__file__).resolve().parents[3]
    sources = merge_sources(
        [
            *sources,
            *(pin(p) for p in (workspace / "src/arspectwin").rglob("*.py")),
            pin(workspace / "workflows/run_planned_exposure_recovery.py"),
        ]
    )
    inputs.check_sources(sources)
    spec = dict(
        schema_version="1.0.0",
        method="saved_planned_exposure_same_observation_paired_recovery",
        config=cfg.model_copy(update={"bundle_directory": bundle_root}).model_dump(mode="json"),
        context={k: v for k, v in context.items() if k != "source_bindings"},
        catalog_rows=catalog,
        selected_jobs=selected_jobs,
        observations=observations,
        slots=slots,
        budget=budget,
        source_bindings=sources,
        weights_policy="exact_saved_sigma_and_mask_not_recomputed",
        nonselected_rows_are_preparation_snapshot=True,
        new_physical_process=False,
        preparation_scientific_calls=0,
        generation_metadata_read_by_fitter=False,
        data_origin="synthetic_development_not_experiment",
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
            inputs_sha256=pin(root / INPUTS)["sha256"],
            budget=budget,
            duration_s=None,
            **dict.fromkeys(COUNTERS, 0),
        ),
    )
    return root


def recovery_request(root: Path, spec: dict[str, Any]) -> dict[str, Any]:
    context, cfg = spec["context"], spec["config"]
    return dict(
        schema_version="1.0.0",
        observation_directory=str(root / "observations"),
        **{
            k: context[k]
            for k in (
                "domains",
                "fit_wavelength_bounds_m",
                "relative_l2_tolerance",
                "active_max_relative_tolerance",
            )
        },
        max_nfev=cfg["max_nfev"],
        max_forward_calls_per_attempt=cfg["max_forward_calls_per_attempt"],
        initialization_policy="support_fractions_only_no_truth_ML_saved_fit",
        generation_metadata_read_by_fitter=False,
    )


def join_observations(root: Path, spec: dict[str, Any], model: Any) -> Path:
    """Copy saved counts/sigma/masks/time exactly; preserve blocked records and geometry."""
    cache = {}
    for job in spec["selected_jobs"]:
        if job["status"] == "completed":
            packet = inputs.load_observation_packet(Path(job["directory"]) / "outputs/observations")
            if (
                packet.manifest.wavelength_medium != model.wavelength_medium.value
                or not np.array_equal(packet.arrays["pixel_centers_m"], model.pixel_centers_m)
                or not np.array_equal(packet.arrays["pixel_edges_m"], model.pixel_edges_m)
            ):
                raise ValueError("native geometry/medium cannot change")
            cache[job["job_key"]] = packet
    rows = spec["observations"]
    n, pixels = len(rows), model.pixel_centers_m.size
    arrays = dict(
        pixel_centers_m=model.pixel_centers_m.copy(),
        pixel_edges_m=model.pixel_edges_m.copy(),
        observed_counts=np.full((n, pixels), np.nan),
        sigma_counts=np.full((n, pixels), np.nan),
        usable_mask=np.zeros((n, pixels), dtype=bool),
        exposure_s=np.array([r["exposure_s"] for r in rows]),
    )
    records = []
    for row in rows:
        i, di = row["observation_index"], row["source_draw_index"]
        if row["job_key"] in cache:
            packet = cache[row["job_key"]]
            if float(packet.arrays["exposure_s"][di]) != row["exposure_s"]:
                raise ValueError("saved observation/selected exposure mismatch")
            for key in ("observed_counts", "sigma_counts", "usable_mask"):
                arrays[key][i] = packet.arrays[key][di]
        records.append(
            dict(
                observation_id=f"{row['job_key']}-draw-{di:03d}",
                status="ready" if row["status"] == "ready" else "blocked",
                source_status=row["status"],
                error_message=None if row["error"] is None else str(row["error"]),
                source_global_index=i,
            )
        )
    return inputs.write_observation_packet(
        root / "observations",
        packet_id=spec["config"]["study_id"],
        source_kind="simulation_development",
        wavelength_medium="air" if model.wavelength_medium.value == "air" else "vacuum",
        arrays=arrays,
        records=records,
        source_bindings=[*spec["source_bindings"], pin(root / INPUTS)],
    )


def save_result(
    root: Path,
    spec: dict[str, Any],
    slots: list[dict[str, Any]],
    state: dict[str, Any],
    arrays: dict[str, Any] | None = None,
    summary: dict[str, Any] | None = None,
) -> None:
    old = read_json(root / RESULT) if (root / RESULT).exists() else {}
    atomic_json(
        root / RESULT,
        dict(
            old,
            schema_version="1.0.0",
            status=state["status"],
            observations=spec["observations"],
            catalog_rows=spec["catalog_rows"],
            slots=slots,
            **{k: state[k] for k in COUNTERS},
            confidence_interval_computed=False,
            global_minimum_guaranteed=False,
            **({"summary": summary} if summary is not None else {}),
        ),
    )
    if arrays is not None:
        np.savez(root / ARRAYS, **arrays)
    checkpoint(root, state)


def summarize(observations: list[dict[str, Any]], slots: list[dict[str, Any]]) -> dict[str, Any]:
    pairs, groups = [], []
    for row in observations:
        paired = {s["mode"]: s for s in slots if s["observation_index"] == row["observation_index"]}
        a, b = (paired[m] for m in noise.MODES)
        finite = all(
            s.get("chi_square") is not None and np.isfinite(s["chi_square"]) for s in (a, b)
        )
        pairs.append(
            dict(
                observation_index=row["observation_index"],
                job_key=row["job_key"],
                draw_index=row["draw_index"],
                noise_mode=row["noise_mode"],
                wavelength_status=a["status"],
                velocity_status=b["status"],
                status="finite_pair" if finite else "missing_cost_pair",
                wavelength_minus_velocity_chi_square=float(a["chi_square"] - b["chi_square"])
                if finite
                else None,
            )
        )
    for job in dict.fromkeys(r["job_key"] for r in observations):
        for mode_of_noise in dict.fromkeys(
            r["noise_mode"] for r in observations if r["job_key"] == job
        ):
            members = [
                r["observation_index"]
                for r in observations
                if r["job_key"] == job and r["noise_mode"] == mode_of_noise
            ]
            group = dict(job_key=job, noise_mode=mode_of_noise, declared_observations=len(members))
            for mode in noise.MODES:
                selected = [
                    s for s in slots if s["observation_index"] in members and s["mode"] == mode
                ]
                finite_slots = [
                    s
                    for s in selected
                    if s["parameters_SI"] is not None and np.isfinite(s["parameters_SI"]).all()
                ]
                stats = dict(
                    declared_branches=len(selected),
                    finite_estimates=len(finite_slots),
                    interior_converged=sum(s["status"] == "converged" for s in selected),
                    status_counts=dict(Counter(s["status"] for s in selected)),
                )
                if mode == "constant_velocity":
                    values = np.asarray([s["parameters_SI"][2] for s in finite_slots])
                    stats.update(
                        velocity_mean_m_s=float(np.mean(values)) if values.size else None,
                        velocity_sample_sd_m_s=float(np.std(values, ddof=1))
                        if values.size > 1
                        else None,
                    )
                group[mode] = stats
            groups.append(group)
    return dict(
        pairs=pairs,
        groups=groups,
        off_and_stochastic_rows_are_separate=True,
        chi_square_difference_is_model_probability=False,
        confidence_interval_computed=False,
        finite_estimate_policy="include_limits_as_diagnostics_report_denominators_and_statuses",
        noisy_replicate_count_is_small=True,
    )


def export_tables(root: Path, slots: list[dict[str, Any]], summary: dict[str, Any]) -> None:
    parameters: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    for slot in slots:
        base = {
            k: slot[k]
            for k in ("observation_index", "job_key", "draw_index", "noise_mode", "mode", "status")
        }
        for j, (name, unit) in enumerate(
            zip(slot["parameter_names"], slot["parameter_units_SI"], strict=True)
        ):
            score = slot.get("synthetic_score")
            parameters.append(
                dict(
                    base,
                    parameter_name=name,
                    unit_SI=unit,
                    estimated_SI=None
                    if slot["parameters_SI"] is None
                    else slot["parameters_SI"][j],
                    synthetic_common_error_SI=None
                    if score is None
                    else score["common_absolute_errors_SI"][j],
                    synthetic_common_error_unit_SI=None
                    if score is None
                    else score["common_units_SI"][j],
                    synthetic_common_error_coordinate="sigma_at_display_pivot" if j == 2 else name,
                )
            )
        attempt_base = {k: v for k, v in base.items() if k != "status"}
        attempts.extend(
            dict(attempt_base, branch_status=base["status"], **a) for a in slot["attempts"]
        )
    for name, rows in (
        ("parameters-SI.csv", parameters),
        ("attempts.csv", attempts),
        ("paired-costs.csv", summary["pairs"]),
    ):
        with (root / name).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(
                handle, fieldnames=list(dict.fromkeys(k for r in rows for k in r))
            )
            writer.writeheader()
            writer.writerows(rows)


def execute_recovery(
    root: Path, spec: dict[str, Any], slots: list[dict[str, Any]], state: dict[str, Any]
) -> None:
    context = spec["context"]
    directory = Path(context["task_directory"])
    original = read_json(directory / task.SPEC)
    request = task.ObservationTaskRequest.model_validate(original["request"])
    loaded = load_general_spectrometer_config(
        Path(spec["selected_jobs"][0]["directory"]) / "instrument.snapshot.json"
    )
    reference_instrument = load_general_spectrometer_config(request.instrument_config)
    if loaded.config.model_dump(mode="json") != reference_instrument.config.model_dump(mode="json"):
        raise ValueError("saved continuum and exposure jobs require the same nominal instrument")
    model = loaded.model
    if model.nonlinearity_curvature != 0:
        raise ValueError("linear fixed detector required")
    with np.load(directory / "continuum-basis.npz", allow_pickle=False) as saved:
        corners = saved["corner_unit_rate_counts_s"].copy()
    state["backend_builds"] += 1
    backend = build_width_law_forward(
        model,
        original["physical_bindings"],
        np.asarray(request.lower_parameters_SI),
        np.asarray(request.upper_parameters_SI),
        corners,
    )
    join_observations(root, spec, model)
    fitter_request = recovery_request(root, spec)
    atomic_json(root / "recovery-request.json", fitter_request)
    grid = np.linspace(
        context["source_wavelength_bounds_m"][0],
        context["source_wavelength_bounds_m"][1],
        context["source_grid_points"],
    )
    state["phase"] = "fit_observations_without_truth"
    arrays = noise.recover_noise_packet(
        fitter_request,
        backend,
        grid,
        slots,
        state,
        context["max_ilsf_truncated_mass_fraction"],
        lambda values: save_result(root, spec, slots, state, values),
    )
    state["phase"] = "post_fit_synthetic_scoring"
    truth_rows = read_json(Path(context["parent_closure_directory"]) / "generation.manifest.json")[
        "rows"
    ]
    truth = {r["point_index"]: r["parameters_velocity_SI"] for r in truth_rows}
    for slot in slots:
        if slot["parameters_SI"] is not None:
            try:
                slot["synthetic_score"] = score_velocity_source(
                    slot["parameters_SI"],
                    slot["mode"],
                    truth[slot["point_index"]],
                    context["display_pivot_wavelength_m"],
                )
                slot["synthetic_reference_parameters_velocity_SI"] = truth[slot["point_index"]]
            except Exception as error:
                slot["scoring_error"] = dict(type=type(error).__name__, message=str(error))
    summary = summarize(spec["observations"], slots)
    arrays["line_centers_m"] = backend.line_centers_m
    save_result(root, spec, slots, state, arrays, summary)
    export_tables(root, slots, summary)


def run_recovery(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect_recovery(root)
    if state["status"] != "prepared" or (root / CLAIM).exists():
        raise ValueError("planned recovery runs once; no resume or overwrite")
    spec = read_json(root / INPUTS)
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("recovery input content hash mismatch")
    with (root / CLAIM).open("x", encoding="utf-8") as handle:
        handle.write(now())
    slots = spec["slots"]
    state.update(status="running", phase="check_sources")
    start = perf_counter()
    save_result(root, spec, slots, state)
    try:
        inputs.check_sources(spec["source_bindings"])
        execute_recovery(root, spec, slots, state)
        inputs.check_sources(spec["source_bindings"])
        for key in COUNTERS:
            if state[key] > spec["budget"][key + "_upper_bound"]:
                raise RuntimeError("declared budget exceeded: " + key)
        state.update(
            status="completed"
            if all(s["status"] == "converged" for s in slots)
            else "completed_with_retained_blocks_or_limits",
            phase="saved_result_rendering",
            status_counts=dict(Counter(s["status"] for s in slots)),
        )
        save_result(root, spec, slots, state)
        from arspectwin.infer.m1_planned_exposure_recovery_figures import render_recovery

        render_recovery(root)
        state["phase"] = "terminal"
    except BaseException as error:
        state.update(
            status="failed",
            phase="terminal",
            error=dict(type=type(error).__name__, message=str(error)),
        )
        for slot in slots:
            if slot["status"] == "pending":
                slot.update(status="study_failed", error=state["error"])
                for attempt in slot["attempts"]:
                    if attempt["status"] == "pending":
                        attempt.update(status="study_failed", error=state["error"])
    finally:
        state["duration_s"] = perf_counter() - start
        save_result(root, spec, slots, state)
    return root
