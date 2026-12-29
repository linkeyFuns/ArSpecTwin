"""Run-once profiles of saved joint fits, with fixed observations and explicit budget."""

from __future__ import annotations

import csv
import io
from collections import Counter
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.identifiability.m1_width_profile import MODES, resolution_context, width_profile
from arspectwin.identifiability.m1_width_profile_constants import (
    ARRAYS as ARRAYS,
)
from arspectwin.identifiability.m1_width_profile_constants import (
    RESULT as RESULT,
)
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_native_forward import build_native_forward
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel

INPUTS = "width-profile.inputs.json"
STATE = "width-profile.state.json"
CLAIM = "runner.claim.json"
METHOD = "discrete_conditional_width_profile_same_joint_reference_shape_ablation"


class WidthProfileConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    task_directory: Path
    widths_m: tuple[float, ...] = Field(min_length=2, max_length=9)
    max_nfev: int = Field(ge=1, le=200)
    max_forward_calls_per_attempt: int = Field(ge=1, le=1024)

    @model_validator(mode="after")
    def increasing_widths(self) -> WidthProfileConfig:
        if (
            not np.isfinite(self.widths_m).all()
            or np.any(np.diff(self.widths_m) <= 0)
            or min(self.widths_m) <= 0
        ):
            raise ValueError("positive finite unique increasing widths required")
        return self


def source_metadata(directory: Path) -> dict[str, Any]:
    state = task.inspect_observation_task(directory)
    if state["status"] not in {"completed", "completed_with_failures"}:
        raise ValueError("terminal saved task required; no resume")
    spec = read_json(directory / task.SPEC)
    admission = read_json(directory / task.ADMISSION)
    if (
        admission["status"] != "admitted"
        or not admission["probe_records"]
        or any(r["status"] != "within_tolerance" for r in admission["probe_records"])
    ):
        raise ValueError("saved CPU-golden admission required")
    if (
        admission["relative_l2_tolerance"] != 1e-3
        or admission["active_max_relative_tolerance"] != 7e-3
    ):
        raise ValueError("unchanged recorded backend tolerances required")
    records = [
        r
        for r in read_json(directory / task.RESULT)["sample_records"]
        if r["arm"] == "joint_shapes"
    ]
    if len({r["observation_id"] for r in records}) != len(records) or not records:
        raise ValueError("one saved joint slot per observation required")
    return dict(spec=spec, records=records, admission=admission)


def inventory(root: Path) -> dict[str, str]:
    result = {}
    for path in root.rglob("*"):
        if path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(root):
            raise ValueError("profile inventory escape")
        if path.is_file() and path.name != STATE:
            result[path.relative_to(root).as_posix()] = pin(path)["sha256"]
    return result


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state["output_hashes"] = inventory(root)
    state["updated_utc"] = now()
    state.pop("content_sha256", None)
    state["content_sha256"] = digest(state)
    atomic_json(root / STATE, state)


def inspect_study(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = read_json(root / STATE)
    if state["content_sha256"] != digest(
        {k: v for k, v in state.items() if k != "content_sha256"}
    ) or state["directory"] != str(root):
        raise ValueError("profile state identity/hash mismatch")
    if state["output_hashes"] != inventory(root):
        raise ValueError("profile output inventory mismatch")
    return state


def prepare_study(config_path: str | Path, output: str | Path) -> Path:
    path, root = Path(config_path).resolve(), Path(output).resolve()
    cfg = WidthProfileConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
    source = (path.parent / cfg.task_directory).resolve()
    workspace = Path(__file__).resolve().parents[3]
    protected = [source, *(workspace / n for n in ("src", "configs", "data", "tests", "docs"))]
    if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
        raise ValueError("new independent profile directory required")
    if root.exists():
        raise FileExistsError("refusing to overwrite width profile")
    meta = source_metadata(source)
    bounds = meta["spec"]["request"]
    if (
        min(cfg.widths_m) < bounds["lower_parameters_SI"][2]
        or max(cfg.widths_m) > bounds["upper_parameters_SI"][2]
    ):
        raise ValueError("width grid cannot widen original task bounds")
    sources = merge_sources(
        [
            *meta["spec"]["source_bindings"],
            pin(path),
            *(pin(p) for p in source.rglob("*") if p.is_file()),
            *(pin(p) for p in (workspace / "src/arspectwin").rglob("*.py")),
            pin(workspace / "workflows/run_width_profile.py"),
        ]
    )
    bridge_path = source.parent / "native-recovery.inputs.json"
    identities = {}
    if bridge_path.is_file():
        bridge = read_json(bridge_path)
        identities = {r["packet_index"]: r for r in bridge["identity_records"]}
        sources = merge_sources([*sources, pin(bridge_path)])
    inputs.check_sources(sources)
    slots = [
        dict(
            observation_index=r["observation_index"],
            observation_id=r["observation_id"],
            original_identity=identities.get(r["observation_index"]),
            source_fit_status=r["status"],
            reference_parameters_SI=r["estimated_physical"],
            mode=mode,
            status="pending",
            points=[],
        )
        for r in meta["records"]
        for mode in MODES
    ]
    eligible = sum(s["reference_parameters_SI"] is not None for s in slots)
    count = eligible * len(cfg.widths_m)
    budget = dict(
        profile_point_slots=len(slots) * len(cfg.widths_m),
        eligible_point_slots=count,
        optimizer_attempts_upper_bound=count * 2,
        native_forward_calls_upper_bound=eligible
        + count
        + count * 2 * cfg.max_forward_calls_per_attempt,
        full_CPU_propagations=0,
        new_noise_draws=0,
        training_calls=0,
        learning_predictions=0,
        starts="saved_reference_and_predeclared_support_midpoint_no_continuation_or_truth",
        scipy_max_nfev_is_not_actual_forward_call_cap=True,
    )
    value = dict(
        schema_version="1.0.0",
        method=METHOD,
        study_id=cfg.study_id,
        config=cfg.model_copy(update={"task_directory": source}).model_dump(mode="json"),
        source_bindings=sources,
        source_request=bounds,
        saved_admission=meta["admission"],
        slots=slots,
        budget=budget,
        modes=list(MODES),
        confidence_interval_computed=False,
        parameter_names=list(task.TARGET_NAMES),
        parameter_units_SI=list(task.TARGET_UNITS),
        baseline_arm="joint_shapes",
        new_physical_process=False,
        created_utc=now(),
    )
    value["content_sha256"] = digest(value)
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / INPUTS, value)
    checkpoint(
        root,
        dict(
            method=METHOD,
            study_id=cfg.study_id,
            directory=str(root),
            status="prepared",
            error=None,
            native_forward_calls=0,
            optimizer_attempts=0,
            budget=budget,
        ),
    )
    return root


def save_result(
    root: Path,
    slots: list[dict[str, Any]],
    state: dict[str, Any],
    arrays: dict[str, Any] | None = None,
    context: dict[str, Any] | None = None,
) -> None:
    atomic_json(
        root / RESULT,
        dict(
            schema_version="1.0.0",
            method=METHOD,
            status=state["status"],
            slots=slots,
            resolution_context=context,
            native_forward_calls=state["native_forward_calls"],
            optimizer_attempts=state["optimizer_attempts"],
            confidence_interval_computed=False,
            inputs_manifest_sha256=pin(root / INPUTS)["sha256"],
            parameter_names=list(task.TARGET_NAMES),
            parameter_units_SI=list(task.TARGET_UNITS),
            global_minimum_guaranteed=False,
        ),
    )
    if arrays is not None:
        np.savez(root / ARRAYS, **arrays)
    checkpoint(root, state)


def execute_saved(
    root: Path, spec: dict[str, Any], slots: list[dict[str, Any]], state: dict[str, Any]
) -> None:
    cfg = WidthProfileConfig.model_validate(spec["config"])
    directory = cfg.task_directory
    packet = inputs.load_observation_packet(directory)
    request = task.ObservationTaskRequest.model_validate(spec["source_request"])
    model = task._load_instrument(request.instrument_config)
    geometry = task._geometry(request, packet, model)
    if np.any(model.ilsf_lorentz_fraction != 0) or not np.all(
        model.ilsf_fwhm_m == model.ilsf_fwhm_m[0]
    ):
        raise ValueError("this width diagnostic requires the inherited constant Gaussian ILSF")
    context = resolution_context(
        packet.arrays["pixel_edges_m"], float(model.ilsf_fwhm_m[0]), cfg.widths_m
    )
    with np.load(directory / "continuum-basis.npz", allow_pickle=False) as saved:
        corners = saved["corner_unit_rate_counts_s"].copy()
    backend = build_native_forward(
        model,
        read_json(directory / task.SPEC)["physical_bindings"],
        np.asarray(request.lower_parameters_SI),
        np.asarray(request.upper_parameters_SI),
        corners_counts_s=corners,
    )
    if backend.new_cpu_corner_evaluation_count != 0:
        raise AssertionError("profile cannot build new CPU corners")
    with np.load(directory / "results.npz", allow_pickle=False) as saved:
        original_predictions = saved["predicted_counts"].copy()
        fit_masks = saved["fit_mask"].copy()
    if not np.array_equal(fit_masks, packet.arrays["usable_mask"] & geometry):
        raise ValueError("saved mask differs from original geometry and usable mask")
    joint_index = request.fit_arms.index("joint_shapes")
    arrays = dict(
        packet.arrays,
        fit_mask=fit_masks,
        saved_joint_reference_counts=original_predictions[joint_index],
    )
    for slot_index, slot in enumerate(slots):
        i = slot["observation_index"]
        slot["points"] = [
            dict(
                width_index=k,
                width_m=w,
                status="pending",
                profile_chi_square=None,
                frozen_chi_square=None,
                parameters_SI=None,
                error=None,
            )
            for k, w in enumerate(cfg.widths_m)
        ]
        prefix = "slot_" + str(slot_index) + "_"
        for name in (
            "frozen_predicted_counts",
            "profile_predicted_counts",
            "profile_weighted_residuals",
        ):
            arrays[prefix + name] = np.full((len(cfg.widths_m), model.pixel_centers_m.size), np.nan)
        if slot["reference_parameters_SI"] is None:
            slot.update(status="source_blocked", error="saved joint fit has no estimate")
            for row in slot["points"]:
                row.update(status="source_blocked", error="saved joint fit has no estimate")
            save_result(root, slots, state, arrays, context)
            continue
        trace: dict[str, Any] = {}
        before_calls, before_attempts = state["native_forward_calls"], state["optimizer_attempts"]
        try:
            result = width_profile(
                backend.predict_counts_SI,
                packet.arrays["observed_counts"][i],
                packet.arrays["sigma_counts"][i],
                fit_masks[i],
                float(packet.arrays["exposure_s"][i]),
                slot["reference_parameters_SI"],
                request.lower_parameters_SI,
                request.upper_parameters_SI,
                cfg.widths_m,
                mode=slot["mode"],
                max_nfev=cfg.max_nfev,
                max_forward_calls_per_attempt=cfg.max_forward_calls_per_attempt,
                trace=trace,
            )
            baseline = result["baseline_predicted_counts"]
            baseline_ok = np.allclose(
                baseline[fit_masks[i]],
                original_predictions[joint_index, i, fit_masks[i]],
                rtol=1e-12,
                atol=1e-10,
            )
            if not baseline_ok:
                raise ValueError("saved forward endpoint replay mismatch at recorded tolerance")
            slot.update(
                points=result["points"],
                attempts=result["attempts"],
                baseline_chi_square=result["baseline_chi_square"],
                baseline_replay_rtol=1e-12,
                baseline_replay_atol_counts=1e-10,
                prediction_evaluation_count=result["prediction_evaluation_count"],
                optimizer_attempt_count=result["optimizer_attempt_count"],
                free_nuisance_indices=result["free_nuisance_indices"],
                status="profiled"
                if all(r["converged_attempts"] > 0 for r in result["points"])
                else "profiled_with_limits",
            )
            for name in (
                "frozen_predicted_counts",
                "profile_predicted_counts",
                "profile_weighted_residuals",
            ):
                arrays[prefix + name] = result[name]
        except Exception as error:
            slot.update(
                status="slot_failed",
                error=dict(type=type(error).__name__, message=str(error)),
                attempts=trace.get("attempts", []),
            )
            for row in slot["points"]:
                row.update(status="slot_failed", error=slot["error"])
        finally:
            state["native_forward_calls"] = before_calls + trace.get(
                "prediction_evaluation_count", 0
            )
            state["optimizer_attempts"] = before_attempts + trace.get("optimizer_attempt_count", 0)
            save_result(root, slots, state, arrays, context)
    if (
        state["native_forward_calls"] > spec["budget"]["native_forward_calls_upper_bound"]
        or state["optimizer_attempts"] > spec["budget"]["optimizer_attempts_upper_bound"]
    ):
        raise AssertionError("predeclared scientific budget exceeded")


def run_study(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect_study(root)
    if state["status"] != "prepared" or (root / CLAIM).exists():
        raise ValueError("profile runs once; create a new study instead of resume")
    with (root / CLAIM).open("x", encoding="utf-8") as handle:
        handle.write(now())
    spec = read_json(root / INPUTS)
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("profile inputs hash mismatch")
    slots = spec["slots"]
    for slot in slots:
        slot["points"] = [
            dict(
                width_index=k,
                width_m=w,
                status="pending",
                profile_chi_square=None,
                frozen_chi_square=None,
                parameters_SI=None,
            )
            for k, w in enumerate(spec["config"]["widths_m"])
        ]
    started = perf_counter()
    state["status"] = "running"
    save_result(root, slots, state)
    try:
        inputs.check_sources(spec["source_bindings"])
        execute_saved(root, spec, slots, state)
        inputs.check_sources(spec["source_bindings"])
        state["status"] = (
            "completed_with_retained_blocks_or_limits"
            if any(s["status"] != "profiled" for s in slots)
            else "completed"
        )
        value = read_json(root / RESULT)
        value["status"] = state["status"]
        atomic_json(root / RESULT, value)
        from arspectwin.identifiability.m1_width_profile_figures import render_results

        render_results(root)
        rows = [
            dict(
                observation_id=s["observation_id"],
                observation_index=s["observation_index"],
                mode=s["mode"],
                source_fit_status=s["source_fit_status"],
                **r,
            )
            for s in slots
            for r in s["points"]
        ]
        text = io.StringIO(newline="")
        writer = csv.DictWriter(text, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        writer.writeheader()
        writer.writerows(rows)
        (root / "width-profile-SI.csv").write_text(text.getvalue(), encoding="utf-8", newline="")
        for lang in ("zh", "en"):
            title = "本征宽度离散剖面" if lang == "zh" else "Discrete intrinsic-width profiles"
            note = (
                "固定原观测、权重、掩码和边界；saved_shapes冻结保存联合解的形状，不是原fixed_shapes方案。离散局部优化结果，不计算置信区间。"
                if lang == "zh"
                else "Original observations, weights, masks and bounds fixed. "
                "saved_shapes holds the saved joint solution's shapes, not legacy fixed_shapes. "
                "Discrete local optimization; no confidence interval."
            )
            table = "\n".join(
                f"| {s['observation_index']} | {s['mode']} | "
                f"{s['source_fit_status']} | {s['status']} |"
                for s in slots
            )
            (root / ("width-profile." + lang + ".md")).write_text(
                f"# {title}\n\n{note}\n\n| observation | mode | saved fit | profile |\n"
                f"|---|---|---|---|\n{table}\n\n![Profiles](width-profile-objectives.png)\n\n"
                "![Nuisance paths](width-profile-nuisance.png)\n\n"
                "![Native differences](width-profile-native-differences.png)\n",
                encoding="utf-8",
            )
        state["slot_status_counts"] = dict(Counter(s["status"] for s in slots))
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        for slot in slots:
            if slot["status"] == "pending":
                slot.update(status="study_failed", error=state["error"])
                for point in slot["points"]:
                    point.update(status="study_failed", error=state["error"])
        existing = read_json(root / RESULT)
        atomic_json(root / RESULT, dict(existing, status="failed", slots=slots))
        raise
    finally:
        state["duration_s"] = perf_counter() - started
        checkpoint(root, state)
    return root
