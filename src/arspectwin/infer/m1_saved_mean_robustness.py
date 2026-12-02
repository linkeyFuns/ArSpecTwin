"""Run-once finite noisy recovery from sealed pipeline noise-off CPU means.

No source generation, exposure replanning, old fitting replay, or training. Truth
is joined only after the observation-only paired recovery has returned.
"""

from __future__ import annotations

from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field

from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_velocity_noise_run as noise
from arspectwin.infer.m1_planned_exposure_recovery import export_tables, summarize
from arspectwin.infer.m1_width_law_recovery import WidthLawFitDomain
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_scenario_batch as batch
from arspectwin.simulate import m1_scenario_pipeline as pipeline
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m1_velocity_closure import score_velocity_source

INPUTS = "saved-mean-robustness.inputs.json"
STATE = "saved-mean-robustness.state.json"
RESULT = "saved-mean-robustness.manifest.json"
ARRAYS = "saved-mean-robustness.npz"
CLAIM = "runner.claim.json"
COUNTERS = pipeline.COUNTERS


class RobustnessConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    source_batch_directory: Path
    source_batch_inputs_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    source_batch_state_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    replicates_per_point: int = Field(ge=2, le=8)
    random_seed: int = Field(ge=0, le=2**32 - 1)
    noise_mode: Literal["shot_read"]
    max_nfev: int = Field(ge=1, le=200)
    max_forward_calls_per_attempt: int = Field(ge=1, le=1024)
    maximum_optimizer_attempts: int = Field(ge=1, le=384)
    maximum_optimization_forward_calls: int = Field(ge=1, le=393216)
    maximum_endpoint_cpu_propagations: int = Field(ge=0, le=16)


def check_sources(records: list[dict[str, Any]]) -> None:
    for record in records:
        no_links(Path(record["path"]))
    inputs.check_sources(records)


def seal(value: dict[str, Any]) -> dict[str, Any]:
    value["content_sha256"] = digest({k: v for k, v in value.items() if k != "content_sha256"})
    return value


def check_seal(value: dict[str, Any]) -> None:
    if value["content_sha256"] != digest({k: v for k, v in value.items() if k != "content_sha256"}):
        raise ValueError("robustness content hash mismatch")


def preview(config_path: str | Path) -> dict[str, Any]:
    """Metadata-only admission; validate all sources and ceilings before allocation."""
    path = Path(config_path).absolute()
    no_links(path)
    cfg = RobustnessConfig.model_validate(yaml.safe_load(path.read_bytes()))
    raw = path.parent / cfg.source_batch_directory
    no_links(raw)
    root = raw.resolve()
    if (
        pin(root / batch.INPUTS)["sha256"] != cfg.source_batch_inputs_sha256
        or pin(root / batch.STATE)["sha256"] != cfg.source_batch_state_sha256
    ):
        raise ValueError("registered source batch identity mismatch")
    state = batch.inspect_batch(root)
    if state["status"] != "completed" or state["error"] is not None:
        raise ValueError("completed batch with no failure required")
    parent_spec = read_json(root / batch.INPUTS)
    sources = [
        *parent_spec["source_bindings"],
        pin(path),
        *(pin(p) for p in sorted(root.rglob("*")) if p.is_file()),
    ]
    points: list[dict[str, Any]] = []
    observations: list[dict[str, Any]] = []
    slots: list[dict[str, Any]] = []
    context, fixed_config = None, None
    for recipe in parent_spec["recipes"]:
        child = root / recipe["run_relative_path"]
        spec = read_json(child / pipeline.INPUTS)
        check_seal(spec)
        saved = read_json(child / pipeline.RESULT)
        if saved["status"] != "completed":
            raise ValueError("all selected source pipelines must be completed")
        child_cfg = spec["config"]
        fixed = {
            k: v
            for k, v in child_cfg.items()
            if k not in {"source_state", "velocity_sigmas_m_s", "pipeline_id", "random_seed"}
        }
        if context is None:
            context, fixed_config = spec["context"], fixed
        elif context != spec["context"] or fixed != fixed_config:
            raise ValueError("same frozen instrument, domains and recovery settings required")
        if (
            cfg.random_seed == child_cfg["random_seed"]
            or cfg.max_nfev != child_cfg["max_nfev"]
            or cfg.max_forward_calls_per_attempt != child_cfg["max_forward_calls_per_attempt"]
        ):
            raise ValueError(
                "distinct root seed and unchanged per-attempt optimizer limits required"
            )
        domains = {m: WidthLawFitDomain.model_validate(context["domains"][m]) for m in noise.MODES}
        if len({d.initial_support_fractions for d in domains.values()}) != 1:
            raise ValueError("paired models must use the same declared starts")
        for g in saved["generation_rows"]:
            local = g["point_index"]
            off = [
                o
                for o in saved["observations"]
                if o["point_index"] == local and o["noise_mode"] == "off"
            ]
            endpoints = [
                s for s in saved["slots"] if s["point_index"] == local and s["noise_mode"] == "off"
            ]
            plans = [
                p
                for p in saved["plans"]
                if p["point_index"] == local and p["selected_for_execution"]
            ]
            if (
                g["status"] != "generated"
                or len(off) != 1
                or off[0]["status"] != "ready"
                or off[0]["source_status"] != "ready"
                or off[0]["draw_index"] != 0
                or len(endpoints) != 2
                or any(s["endpoint_CPU_status"] != "within_tolerance" for s in endpoints)
                or len(plans) != 1
                or plans[0]["status"] != "ready"
                or plans[0]["plan"]["selected_exposure_s"] != off[0]["exposure_s"]
            ):
                raise ValueError("admitted unrounded CPU noise-off mean and exposure required")
            point = len(points)
            points.append(
                dict(
                    point_index=point,
                    recipe_id=recipe["recipe_id"],
                    source_directory=str(child),
                    source_point_index=local,
                    source_observation_index=off[0]["observation_index"],
                    parameters_velocity_SI=g["parameters_velocity_SI"],
                    exposure_s=off[0]["exposure_s"],
                    display_pivot_wavelength_m=child_cfg["display_pivot_wavelength_m"],
                    reference_off_slots=endpoints,
                )
            )
            for draw in range(cfg.replicates_per_point):
                i = len(observations)
                observations.append(
                    dict(
                        observation_index=i,
                        point_index=point,
                        job_key=f"point-{point:03d}",
                        draw_index=draw,
                        noise_mode=cfg.noise_mode,
                        exposure_s=off[0]["exposure_s"],
                        seed_entropy=[cfg.random_seed, 138, point, draw],
                        status="pending",
                        error=None,
                    )
                )
                for mode, domain in domains.items():
                    slots.append(
                        dict(
                            observation_index=i,
                            point_index=point,
                            job_key=f"point-{point:03d}",
                            draw_index=draw,
                            noise_mode=cfg.noise_mode,
                            exposure_s=off[0]["exposure_s"],
                            mode=mode,
                            status="pending",
                            error=None,
                            parameters_SI=None,
                            synthetic_score=None,
                            parameter_names=domain.parameter_names,
                            parameter_units_SI=domain.parameter_units_SI,
                            endpoint_CPU_selected=draw == 0,
                            endpoint_CPU_status="pending"
                            if draw == 0
                            else "not_independently_checked",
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
    if not 1 <= len(points) <= 8:
        raise ValueError("bounded one-to-eight source points required")
    attempts = sum(len(s["attempts"]) for s in slots)
    budget = dict(
        backend_builds_upper_bound=1,
        generation_cpu_propagations_upper_bound=0,
        generation_fast_predictions_upper_bound=0,
        scaled_mean_rows_upper_bound=0,
        noise_draws_upper_bound=len(observations),
        optimizer_attempts_upper_bound=attempts,
        optimization_forward_calls_upper_bound=attempts * cfg.max_forward_calls_per_attempt,
        endpoint_cpu_propagations_upper_bound=2 * len(points),
    )
    if (
        attempts > cfg.maximum_optimizer_attempts
        or budget["optimization_forward_calls_upper_bound"] > cfg.maximum_optimization_forward_calls
        or budget["endpoint_cpu_propagations_upper_bound"] > cfg.maximum_endpoint_cpu_propagations
    ):
        raise ValueError("explicit study ceilings below full declared worst-case budget")
    workspace = Path(__file__).resolve().parents[3]
    sources.extend(
        pin(p) for p in (Path(__file__), workspace / "workflows/run_saved_mean_robustness.py")
    )
    sources = merge_sources(sources)
    check_sources(sources)
    return seal(
        dict(
            schema_version="1.0.0",
            method="saved_CPU_off_mean_new_noise_observation_only_recovery",
            config=cfg.model_copy(update={"source_batch_directory": root}).model_dump(mode="json"),
            context=context,
            points=points,
            observations=observations,
            slots=slots,
            budget=budget,
            source_bindings=sources,
            preparation_scientific_calls=0,
            preparation_array_decodes=0,
            generation_metadata_read_by_fitter=False,
            new_source_generations=0,
            initialization_policy="support_fractions_only_no_truth_ML_saved_fit",
            weights_policy="exact_saved_off_sigma_oracle_development_weights",
            endpoint_CPU_selection_policy="first_new_draw_each_point_both_models_predeclared",
            seed_sequence="[root_seed, 138, global_point_index, new_draw_index]",
            confidence_interval_computed=False,
            model_probability_computed=False,
            data_origin="synthetic_development_not_experiment",
        )
    )


def inventory(root: Path) -> dict[str, str]:
    result = {}
    for p in sorted(root.rglob("*")):
        no_links(p)
        if not p.resolve().is_relative_to(root):
            raise ValueError("robustness output escape")
        if p.is_file() and p != root / STATE:
            result[p.relative_to(root).as_posix()] = pin(p)["sha256"]
    return result


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state.update(output_hashes=inventory(root), updated_utc=now())
    atomic_json(root / STATE, seal(state))


def inspect(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    state, spec = read_json(root / STATE), read_json(root / INPUTS)
    check_seal(state)
    check_seal(spec)
    if (
        state["directory"] != str(root)
        or spec["directory"] != str(root)
        or state["inputs_sha256"] != pin(root / INPUTS)["sha256"]
        or state["output_hashes"] != inventory(root)
        or state["budget"] != spec["budget"]
    ):
        raise ValueError("robustness identity/input/inventory/budget mismatch")
    if any(not 0 <= state[k] <= spec["budget"][k + "_upper_bound"] for k in COUNTERS):
        raise ValueError("robustness recorded counters exceed declared budget")
    return state


def prepare(config_path: str | Path, directory: str | Path) -> Path:
    spec = preview(config_path)
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    safe_output(
        root,
        [Path(spec["config"]["source_batch_directory"]), Path(spec["context"]["task_directory"])],
    )
    spec.update(directory=str(root), created_utc=now())
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / INPUTS, seal(spec))
    checkpoint(
        root,
        dict(
            directory=str(root),
            status="prepared",
            phase="awaiting_explicit_run",
            error=None,
            duration_s=None,
            inputs_sha256=pin(root / INPUTS)["sha256"],
            budget=spec["budget"],
            **dict.fromkeys(COUNTERS, 0),
        ),
    )
    return root


def save(
    root: Path, spec: dict[str, Any], state: dict[str, Any], arrays: dict[str, Any] | None = None
) -> None:
    atomic_json(
        root / RESULT,
        pipeline.clean(
            dict(
                schema_version="1.0.0",
                study_id=spec["config"]["study_id"],
                status=state["status"],
                phase=state["phase"],
                error=state["error"],
                points=spec["points"],
                observations=spec["observations"],
                slots=spec["slots"],
                paired_summary=summarize(spec["observations"], spec["slots"]),
                counters={k: state[k] for k in COUNTERS},
                budget=state["budget"],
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
        **{k: spec["config"][k] for k in ("max_nfev", "max_forward_calls_per_attempt")},
        initialization_policy="support_fractions_only_no_truth_ML_saved_fit",
        generation_metadata_read_by_fitter=False,
    )


def run(directory: str | Path) -> Path:
    root = Path(directory).absolute().resolve()
    state = inspect(root)
    if state["status"] != "prepared" or (root / CLAIM).exists():
        raise ValueError("fresh prepared study runs once; no retry, resume or replay")
    spec = read_json(root / INPUTS)
    check_sources(spec["source_bindings"])
    with (root / CLAIM).open("x", encoding="utf-8") as stream:
        stream.write(now())
    start = perf_counter()
    state.update(status="running", phase="saved_mean_new_sampling")
    arrays: dict[str, Any] | None = None
    interruption = None
    try:
        backend, grid = pipeline.build_runtime(dict(context=spec["context"]))
        state["backend_builds"] += 1
        model = backend.model
        n, pixels = len(spec["observations"]), model.pixel_centers_m.size
        arrays = dict(
            pixel_centers_m=model.pixel_centers_m.copy(),
            pixel_edges_m=model.pixel_edges_m.copy(),
            observed_counts=np.full((n, pixels), np.nan),
            sigma_counts=np.full((n, pixels), np.nan),
            usable_mask=np.zeros((n, pixels), dtype=bool),
            exposure_s=np.full(n, np.nan),
        )
        cache = {}
        for point in spec["points"]:
            source = point["source_directory"]
            if source not in cache:
                cache[source] = inputs.load_observation_packet(Path(source) / "observations")
            packet = cache[source]
            i = point["source_observation_index"]
            if (
                packet.manifest.records[i].status != "ready"
                or packet.manifest.wavelength_medium != model.wavelength_medium.value
                or not np.array_equal(packet.arrays["pixel_centers_m"], model.pixel_centers_m)
                or not np.array_equal(packet.arrays["pixel_edges_m"], model.pixel_edges_m)
                or float(packet.arrays["exposure_s"][i]) != point["exposure_s"]
            ):
                raise ValueError("saved mean geometry/medium/exposure identity mismatch")
            mean, sigma, mask = (
                packet.arrays[k][i] for k in ("observed_counts", "sigma_counts", "usable_mask")
            )
            for row in (
                o for o in spec["observations"] if o["point_index"] == point["point_index"]
            ):
                j = row["observation_index"]
                trace: dict[str, Any] = {}
                arrays["sigma_counts"][j], arrays["exposure_s"][j] = sigma, point["exposure_s"]
                try:
                    sampled, status, message = noise.sample_saved_expectation(
                        mean,
                        model,
                        np.ones(pixels, dtype=bool),
                        spec["config"]["noise_mode"],
                        row["seed_entropy"],
                        trace,
                    )
                    arrays["observed_counts"][j] = sampled
                    if status == "ready":
                        arrays["usable_mask"][j] = mask
                    row.update(
                        status="ready" if status == "ready" else "source_blocked",
                        source_status=status,
                        error=None if status == "ready" else message or status,
                    )
                except Exception as error:
                    if "observed_counts" in trace:
                        arrays["observed_counts"][j] = trace["observed_counts"]
                    row.update(
                        status="source_blocked", source_status="sample_failed", error=str(error)
                    )
                finally:
                    state["noise_draws"] += trace.get("noise_draws", 0)
                    pipeline.check_budget(state)
                    save(root, spec, state, arrays)
        records = [
            dict(
                observation_id=f"point-{r['point_index']:03d}-new-{r['draw_index']:03d}",
                status="ready" if r["status"] == "ready" else "blocked",
                source_status=r.get("source_status", r["status"]),
                error_message=None if r["error"] is None else str(r["error"]),
                source_global_index=r["observation_index"],
            )
            for r in spec["observations"]
        ]
        inputs.write_observation_packet(
            root / "observations",
            packet_id=spec["config"]["study_id"],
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
            nonlocal arrays
            arrays = values
            pipeline.check_budget(state)
            # Scalar checkpoints per slot; complete arrays flushed on completion/interruption.
            save(root, spec, state)

        arrays = noise.recover_noise_packet(
            request,
            backend,
            grid,
            spec["slots"],
            state,
            spec["context"]["max_ilsf_truncated_mass_fraction"],
            on_slot,
        )
        state["phase"] = "post_fit_synthetic_scoring"
        truth = {p["point_index"]: p for p in spec["points"]}
        for slot in spec["slots"]:
            if slot["parameters_SI"] is not None:
                point = truth[slot["point_index"]]
                slot["synthetic_score"] = score_velocity_source(
                    slot["parameters_SI"],
                    slot["mode"],
                    point["parameters_velocity_SI"],
                    point["display_pivot_wavelength_m"],
                )
        check_sources(spec["source_bindings"])
        pipeline.check_budget(state)
        state["status"] = (
            "completed"
            if all(s["status"] == "converged" for s in spec["slots"])
            else "completed_with_retained_blocks_or_limits"
        )
    except BaseException as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        for row in [*spec["observations"], *spec["slots"]]:
            if row["status"] == "pending":
                row.update(status="not_executed", error=state["error"])
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            interruption = error
    finally:
        state.update(phase="terminal", duration_s=perf_counter() - start)
        save(root, spec, state, arrays)
        export_tables(root, spec["slots"], summarize(spec["observations"], spec["slots"]))
        checkpoint(root, state)
    if interruption is not None:
        raise interruption
    return root
