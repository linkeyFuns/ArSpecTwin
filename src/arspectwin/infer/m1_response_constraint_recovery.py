"""Provenance-labelled Gaussian response constraints on saved native OES counts."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_saved_mean_robustness as parent
from arspectwin.infer.m1_joint_backend_audit import _signal_agreement
from arspectwin.infer.m1_width_law_recovery import (
    WidthLawFitDomain,
    fit_width_law_observation,
    source_and_law,
)
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_scenario_pipeline as pipeline
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m1_velocity_closure import cpu_total_counts, score_velocity_source
from arspectwin.spectra.gaussian_width_law import WavelengthCoordinate

INPUTS = "response-constraint.inputs.json"
STATE = "response-constraint.state.json"
RESULT = "response-constraint.manifest.json"
ARRAYS = "response-constraint.npz"
CLAIM = "runner.claim.json"
COUNTERS = (
    "backend_builds",
    "observation_packet_loads",
    "optimizer_attempts",
    "optimization_forward_calls",
    "endpoint_cpu_propagations",
)


class ResponseConstraint(StrictModel):
    schema_version: Literal["1.0.0"]
    constraint_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    parameter_name: Literal["response_tilt_fraction"]
    units: Literal["1"]
    value: float = Field(gt=-1, lt=1, allow_inf_nan=False)
    standard_deviation: float = Field(gt=0, le=1, allow_inf_nan=False)
    source_kind: Literal["synthetic_oracle", "independent_calibration"]
    independently_measured: bool
    used_current_oes_observations: Literal[False]
    admission_status: Literal["synthetic_design", "reviewed_calibration"]
    source_description: str = Field(min_length=20)
    source_bindings: tuple[inputs.SourceBinding, ...] = ()

    @model_validator(mode="after")
    def explicit_origin(self) -> ResponseConstraint:
        if self.source_kind == "synthetic_oracle":
            if self.independently_measured or self.admission_status != "synthetic_design":
                raise ValueError("oracle is not an independently measured calibration")
        elif (
            not self.independently_measured
            or self.admission_status != "reviewed_calibration"
            or not self.source_bindings
        ):
            raise ValueError("independent calibration requires declared review and pinned evidence")
        return self


def check_constraint(value: ResponseConstraint, domain: WidthLawFitDomain) -> None:
    if not domain.lower_parameters_SI[4] <= value.value <= domain.upper_parameters_SI[4]:
        raise ValueError("constraint center outside unchanged response support")
    parent.check_sources([r.model_dump(mode="json") for r in value.source_bindings])


def fit_constrained_observation(
    forward: Callable[[Any, float], Any],
    observed_counts: Any,
    sigma_counts: Any,
    fit_mask: Any,
    exposure_s: float,
    domain: WidthLawFitDomain,
    constraint: ResponseConstraint,
    *,
    max_nfev: int,
    max_forward_calls_per_attempt: int,
    trace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One labelled virtual residual, not a detector pixel; reuse frozen counted WLS."""
    check_constraint(constraint, domain)
    y, sigma, mask = np.asarray(observed_counts), np.asarray(sigma_counts), np.asarray(fit_mask)
    if (
        y.ndim != 1
        or sigma.shape != y.shape
        or mask.shape != y.shape
        or mask.dtype != np.bool_
        or mask.sum() < 7
    ):
        raise ValueError(
            "at least seven native active pixels required before constraint augmentation"
        )

    def augmented_forward(p: Any, exposure: float) -> Any:
        prediction = np.asarray(forward(p, exposure))
        if prediction.shape != y.shape:
            raise ValueError("native forward alignment required")
        # Shift by one only to satisfy the existing nonnegative data boundary.
        # ((r+1)-(r_cal+1))/sigma_r is exactly the desired response residual.
        return np.r_[prediction, p[4] + 1.0]

    result = fit_width_law_observation(
        augmented_forward,
        np.r_[y, constraint.value + 1.0],
        np.r_[sigma, constraint.standard_deviation],
        np.r_[mask, True],
        exposure_s,
        domain,
        max_nfev=max_nfev,
        max_forward_calls_per_attempt=max_forward_calls_per_attempt,
        trace=trace,
    )
    result.update(
        joint_chi_square=result.pop("chi_square"),
        spectrum_chi_square=None,
        constraint_chi_square=None,
        constraint_weighted_residual=None,
        objective_kind="spectral_WLS_plus_Gaussian_response_constraint",
        constraint=constraint.model_dump(mode="json"),
    )
    for attempt in result["attempts"]:
        attempt["joint_chi_square"] = attempt.pop("chi_square")
        if "best_evaluated_chi_square" in attempt:
            attempt["best_evaluated_joint_chi_square"] = attempt.pop("best_evaluated_chi_square")
    if result["parameters_SI"] is not None:
        residual = result["weighted_residuals"]
        result.update(
            spectrum_chi_square=float(residual[:-1][mask] @ residual[:-1][mask]),
            constraint_weighted_residual=float(residual[-1]),
            constraint_chi_square=float(residual[-1] ** 2),
        )
        if not np.isclose(
            result["joint_chi_square"],
            result["spectrum_chi_square"] + result["constraint_chi_square"],
            rtol=1e-10,
            atol=1e-8,
        ):
            raise ValueError("joint objective components do not reconcile")
    for key in ("predicted_counts", "weighted_residuals"):
        result[key] = result[key][:-1].copy()
    result["attempt_predicted_counts"] = result["attempt_predicted_counts"][:, :-1].copy()
    return result


class RecoveryConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    source_directory: Path
    source_inputs_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    source_state_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    constraint_snapshot: Path
    constraint_snapshot_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    max_nfev: int = Field(ge=1, le=200)
    max_forward_calls_per_attempt: int = Field(ge=1, le=1024)
    maximum_optimizer_attempts: int = Field(ge=1, le=192)
    maximum_optimization_forward_calls: int = Field(ge=1, le=196608)
    maximum_endpoint_cpu_propagations: int = Field(ge=1, le=8)


def preview(config_path: str | Path) -> dict[str, Any]:
    path = Path(config_path).absolute()
    no_links(path)
    cfg = RecoveryConfig.model_validate(yaml.safe_load(path.read_bytes()))
    raw_source, raw_constraint = (
        path.parent / cfg.source_directory,
        path.parent / cfg.constraint_snapshot,
    )
    no_links(raw_source)
    no_links(raw_constraint)
    source, snapshot = raw_source.resolve(), raw_constraint.resolve()
    if (
        pin(source / parent.INPUTS)["sha256"] != cfg.source_inputs_sha256
        or pin(source / parent.STATE)["sha256"] != cfg.source_state_sha256
        or pin(snapshot)["sha256"] != cfg.constraint_snapshot_sha256
    ):
        raise ValueError("registered source/constraint identity mismatch")
    state = parent.inspect(source)
    if not state["status"].startswith("completed") or state["error"] is not None:
        raise ValueError("completed saved noisy source required")
    original, saved = read_json(source / parent.INPUTS), read_json(source / parent.RESULT)
    if (
        cfg.max_nfev != original["config"]["max_nfev"]
        or cfg.max_forward_calls_per_attempt != original["config"]["max_forward_calls_per_attempt"]
    ):
        raise ValueError("unchanged per-start limits required")
    domain = WidthLawFitDomain.model_validate(original["context"]["domains"]["constant_velocity"])
    constraint = ResponseConstraint.model_validate(yaml.safe_load(snapshot.read_bytes()))
    check_constraint(constraint, domain)
    observations = [
        {k: o[k] for k in ("point_index", "draw_index", "observation_index", "status")}
        for o in saved["observations"]
    ]
    baseline = [
        {
            k: s[k]
            for k in (
                "point_index",
                "draw_index",
                "observation_index",
                "status",
                "parameters_SI",
                "chi_square",
            )
        }
        for s in saved["slots"]
        if s["mode"] == "constant_velocity"
    ]
    if (
        not 1 <= len(original["points"]) <= 8
        or not 1 <= len(observations) <= 64
        or [b["observation_index"] for b in baseline]
        != [o["observation_index"] for o in observations]
        or [o["observation_index"] for o in observations] != list(range(len(observations)))
        or len({(o["point_index"], o["draw_index"]) for o in observations}) != len(observations)
        or any(
            (b["point_index"], b["draw_index"]) != (o["point_index"], o["draw_index"])
            for b, o in zip(baseline, observations, strict=True)
        )
        or any(
            not any(
                o["point_index"] == p["point_index"] and o["draw_index"] == 0 for o in observations
            )
            for p in original["points"]
        )
    ):
        raise ValueError(
            "one matching baseline per declared observation and preselected first draws required"
        )
    slots = [
        dict(
            point_index=o["point_index"],
            draw_index=o["draw_index"],
            observation_index=o["observation_index"],
            mode="constant_velocity",
            status="pending",
            parameters_SI=None,
            error=None,
            endpoint_CPU_selected=o["draw_index"] == 0,
            endpoint_CPU_status="pending" if o["draw_index"] == 0 else "not_independently_checked",
            attempts=[
                dict(attempt_index=j, status="pending")
                for j in range(len(domain.initial_support_fractions))
            ],
        )
        for o in observations
    ]
    budget = dict(
        backend_builds_upper_bound=1,
        observation_packet_loads_upper_bound=1,
        optimizer_attempts_upper_bound=len(slots) * len(domain.initial_support_fractions),
        endpoint_cpu_propagations_upper_bound=sum(s["endpoint_CPU_selected"] for s in slots),
    )
    budget["optimization_forward_calls_upper_bound"] = (
        budget["optimizer_attempts_upper_bound"] * cfg.max_forward_calls_per_attempt
    )
    for k in ("optimizer_attempts", "optimization_forward_calls", "endpoint_cpu_propagations"):
        if budget[k + "_upper_bound"] > getattr(cfg, "maximum_" + k):
            raise ValueError("declared ceiling below full constrained recovery budget")
    sources = merge_sources(
        [
            *original["source_bindings"],
            pin(source / parent.STATE),
            *(pin(source / name) for name in state["output_hashes"]),
            pin(path),
            pin(snapshot),
            *(r.model_dump(mode="json") for r in constraint.source_bindings),
            pin(Path(__file__)),
            pin(
                Path(__file__).resolve().parents[3]
                / "workflows/run_response_constraint_recovery.py"
            ),
        ]
    )
    parent.check_sources(sources)
    points = [
        {
            k: p[k]
            for k in (
                "point_index",
                "parameters_velocity_SI",
                "display_pivot_wavelength_m",
                "exposure_s",
            )
        }
        for p in original["points"]
    ]
    return parent.seal(
        dict(
            config=cfg.model_dump(mode="json")
            | {"source_directory": str(source), "constraint_snapshot": str(snapshot)},
            context=original["context"],
            domain=domain.model_dump(mode="json"),
            constraint=constraint.model_dump(mode="json"),
            points=points,
            observations=observations,
            baseline=baseline,
            slots=slots,
            source_bindings=sources,
            budget=budget,
            preparation_array_decodes=0,
            preparation_scientific_calls=0,
            new_noise_draws=0,
            new_source_generations=0,
            old_baseline_fits=0,
        )
    )


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state.update(
        output_hashes={
            p.relative_to(root).as_posix(): pin(p)["sha256"]
            for p in sorted(root.rglob("*"))
            if p.is_file() and p != root / STATE
        },
        updated_utc=now(),
    )
    atomic_json(root / STATE, parent.seal(state))


def inspect(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    spec, state = read_json(root / INPUTS), read_json(root / STATE)
    parent.check_seal(spec)
    parent.check_seal(state)
    actual = {}
    for p in root.rglob("*"):
        no_links(p)
        if not p.resolve().is_relative_to(root):
            raise ValueError("constrained recovery inventory escape")
        if p.is_file() and p != root / STATE:
            actual[p.relative_to(root).as_posix()] = pin(p)["sha256"]
    if (
        spec["directory"] != str(root)
        or state["directory"] != str(root)
        or state["inputs_sha256"] != pin(root / INPUTS)["sha256"]
        or actual != state["output_hashes"]
        or state["budget"] != spec["budget"]
        or any(not 0 <= state[k] <= state["budget"][k + "_upper_bound"] for k in COUNTERS)
    ):
        raise ValueError("constrained identity/input/inventory/budget mismatch")
    return state


def prepare(config_path: str | Path, directory: str | Path) -> Path:
    spec = preview(config_path)
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    safe_output(
        root, [Path(spec["config"]["source_directory"]), Path(spec["context"]["task_directory"])]
    )
    spec.update(directory=str(root), created_utc=now())
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / INPUTS, parent.seal(spec))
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


def recover(
    request: dict[str, Any],
    backend: Any,
    grid: Any,
    slots: list[dict[str, Any]],
    state: dict[str, Any],
    on_slot: Callable[[dict[str, Any]], None],
) -> dict[str, Any]:
    """Only observations/domain/declared constraint; no source vectors or baseline estimates."""
    state["observation_packet_loads"] += 1
    packet = inputs.load_observation_packet(request["observation_directory"])
    model = backend.model
    x = model.pixel_centers_m
    geometry = (x >= request["fit_wavelength_bounds_m"][0]) & (
        x < request["fit_wavelength_bounds_m"][1]
    )
    if (
        packet.manifest.wavelength_medium != model.wavelength_medium.value
        or not np.array_equal(packet.arrays["pixel_centers_m"], x)
        or not np.array_equal(packet.arrays["pixel_edges_m"], model.pixel_edges_m)
        or np.any(packet.arrays["usable_mask"][:, ~geometry])
        or (
            model.bad_pixel_indices
            and np.any(packet.arrays["usable_mask"][:, model.bad_pixel_indices])
        )
    ):
        raise ValueError("unchanged native geometry/medium/mask required")
    arrays = {k: v.copy() for k, v in packet.arrays.items()}
    for name in ("fitted_counts", "weighted_residuals", "endpoint_CPU_total_counts"):
        arrays[name] = np.full((len(slots), x.size), np.nan)
    arrays["attempt_predicted_counts"] = np.full(
        (len(slots), len(slots[0]["attempts"]), x.size), np.nan
    )
    domain = WidthLawFitDomain.model_validate(request["domain"])
    constraint = ResponseConstraint.model_validate(request["constraint"])
    coordinate: WavelengthCoordinate = (
        "vacuum"
        if model.wavelength_medium.value == "vacuum"
        else "air_constant_index_approximation"
    )
    on_slot(arrays)
    for j, slot in enumerate(slots):
        i = slot["observation_index"]
        slot.update(
            parameter_names=domain.parameter_names, parameter_units_SI=domain.parameter_units_SI
        )
        if packet.manifest.records[i].status != "ready":
            slot.update(status="source_blocked", error=packet.manifest.records[i].error_message)
            for attempt in slot["attempts"]:
                attempt["status"] = "not_executed"
            if slot["endpoint_CPU_selected"]:
                slot["endpoint_CPU_status"] = "source_blocked"
            on_slot(arrays)
            continue
        trace: dict[str, Any] = {}
        cpu_trace: dict[str, Any] = {}
        slot["status"] = "fit_started"
        try:

            def forward(p: Any, exposure: float) -> Any:
                source, law = source_and_law(p, "constant_velocity", coordinate)
                return backend.predict_counts_SI(source, law, exposure)

            exposure = float(packet.arrays["exposure_s"][i])
            result = fit_constrained_observation(
                forward,
                packet.arrays["observed_counts"][i],
                packet.arrays["sigma_counts"][i],
                packet.arrays["usable_mask"][i],
                exposure,
                domain,
                constraint,
                max_nfev=request["max_nfev"],
                max_forward_calls_per_attempt=request["max_forward_calls_per_attempt"],
                trace=trace,
            )
            slot.update(
                {
                    k: v
                    for k, v in result.items()
                    if k
                    not in ("predicted_counts", "weighted_residuals", "attempt_predicted_counts")
                }
            )
            slot["fit_status"] = result["status"]
            arrays["fitted_counts"][j], arrays["weighted_residuals"][j] = (
                result["predicted_counts"],
                result["weighted_residuals"],
            )
            arrays["attempt_predicted_counts"][j] = result["attempt_predicted_counts"]
            if slot["endpoint_CPU_selected"]:
                slot["endpoint_CPU_status"] = "no_finite_estimate"
                if result["parameters_SI"] is not None:
                    slot["endpoint_CPU_status"] = "check_started"
                    cpu = cpu_total_counts(
                        backend,
                        grid,
                        result["parameters_SI"],
                        "constant_velocity",
                        exposure,
                        request["max_ilsf_truncated_mass_fraction"],
                        cpu_trace,
                    )
                    arrays["endpoint_CPU_total_counts"][j] = cpu
                    dark = model.dark_rate_counts_s * exposure
                    l2, maximum = _signal_agreement(cpu - dark, result["predicted_counts"] - dark)
                    ok = (
                        l2 <= request["relative_l2_tolerance"]
                        and maximum <= request["active_max_relative_tolerance"]
                    )
                    slot.update(
                        endpoint_CPU_status="within_tolerance" if ok else "outside_tolerance",
                        endpoint_CPU_relative_l2=l2,
                        endpoint_CPU_active_max_relative=maximum,
                    )
                    if not ok:
                        slot["status"] = "endpoint_CPU_outside_tolerance"
        except Exception as error:
            slot.update(status="slot_failed", error=f"{type(error).__name__}: {error}")
            for attempt in trace.get("attempts", []):
                slot["attempts"][attempt["attempt_index"]] = attempt
            for attempt in slot["attempts"]:
                if attempt["status"] == "pending":
                    attempt["status"] = "not_executed"
            if slot["endpoint_CPU_selected"]:
                slot["endpoint_CPU_status"] = (
                    "check_failed" if cpu_trace else "fit_failed_before_check"
                )
        finally:
            state["optimizer_attempts"] += len(trace.get("attempts", []))
            state["optimization_forward_calls"] += trace.get("forward_calls", 0)
            state["endpoint_cpu_propagations"] += cpu_trace.get("cpu_propagations", 0)
            # The trace belongs to the augmented fitter, but saved detector arrays
            # keep their native size even when an interruption prevents its return.
            for attempt in trace.get("attempts", []):
                slot["attempts"][attempt["attempt_index"]] = attempt
            if trace.get("predicted_counts") is not None:
                n = x.size
                arrays["fitted_counts"][j] = trace["predicted_counts"][:n]
                arrays["weighted_residuals"][j] = trace["weighted_residuals"][:n]
                arrays["attempt_predicted_counts"][j] = trace["attempt_predicted_counts"][:, :n]
        on_slot(arrays)
    return arrays


def run(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect(root)
    if state["status"] != "prepared" or (root / CLAIM).exists():
        raise ValueError("prepared constrained study runs once; no replay/resume")
    spec = read_json(root / INPUTS)
    parent.check_sources(spec["source_bindings"])
    with (root / CLAIM).open("x", encoding="utf-8") as stream:
        stream.write(now())
    arrays: dict[str, Any] = {}
    started = perf_counter()

    def save(flush: bool = False) -> None:
        if flush and arrays:
            np.savez(root / ARRAYS, **arrays)
        atomic_json(
            root / RESULT,
            parent.seal(
                pipeline.clean(
                    dict(
                        status=state["status"],
                        error=state["error"],
                        study_id=spec["config"]["study_id"],
                        constraint=spec["constraint"],
                        points=spec["points"],
                        baseline=spec["baseline"],
                        slots=spec["slots"],
                        counters={k: state[k] for k in COUNTERS},
                        budget=spec["budget"],
                        noise_draws=0,
                        old_baseline_fits=0,
                        source_generations=0,
                        confidence_interval_computed=False,
                    )
                )
            ),
        )
        checkpoint(root, state)

    interrupted = None
    try:
        state.update(status="running", phase="constrained_saved_observation_recovery")
        state["backend_builds"] += 1
        save()
        backend, grid = pipeline.build_runtime(spec)
        request = dict(
            observation_directory=str(Path(spec["config"]["source_directory"]) / "observations"),
            domain=spec["domain"],
            constraint=spec["constraint"],
            **{
                k: spec["context"][k]
                for k in (
                    "fit_wavelength_bounds_m",
                    "max_ilsf_truncated_mass_fraction",
                    "relative_l2_tolerance",
                    "active_max_relative_tolerance",
                )
            },
            **{k: spec["config"][k] for k in ("max_nfev", "max_forward_calls_per_attempt")},
            initialization_policy="support_fractions_only_not_old_estimates",
            source_vectors_and_scoring_targets_supplied=False,
            explicit_oracle_response_information=spec["constraint"]["source_kind"]
            == "synthetic_oracle",
        )
        atomic_json(root / "recovery-request.json", request)

        def on_slot(value: dict[str, Any]) -> None:
            nonlocal arrays
            arrays = value
            if any(state[k] > spec["budget"][k + "_upper_bound"] for k in COUNTERS):
                raise ValueError("constrained recovery budget exceeded")
            save()

        arrays = recover(request, backend, grid, spec["slots"], state, on_slot)
        truth = {p["point_index"]: p for p in spec["points"]}
        for slot in spec["slots"]:
            if slot["parameters_SI"] is not None:
                point = truth[slot["point_index"]]
                slot["synthetic_score"] = score_velocity_source(
                    slot["parameters_SI"],
                    "constant_velocity",
                    point["parameters_velocity_SI"],
                    point["display_pivot_wavelength_m"],
                )
        parent.check_sources(spec["source_bindings"])
        state["status"] = (
            "completed"
            if all(s["status"] == "converged" for s in spec["slots"])
            else "completed_with_retained_blocks_or_limits"
        )
    except BaseException as error:
        state.update(status="failed", error=f"{type(error).__name__}: {error}")
        for slot in spec["slots"]:
            if slot["status"] == "fit_started":
                slot.update(status="not_completed", error=state["error"])
                if slot["endpoint_CPU_selected"]:
                    slot["endpoint_CPU_status"] = "fit_not_completed"
            if slot["status"] == "pending":
                slot.update(status="not_executed", error=state["error"])
                if slot["endpoint_CPU_selected"]:
                    slot["endpoint_CPU_status"] = "not_executed"
            for attempt in slot["attempts"]:
                if attempt["status"] in ("pending", "running"):
                    attempt["status"] = "not_completed"
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            interrupted = error
    finally:
        state.update(phase="terminal", duration_s=perf_counter() - started)
        save(flush=True)
    if interrupted is not None:
        raise interrupted
    return root
