"""Run-once finite response-center offset campaign using the frozen constrained fitter."""

from __future__ import annotations

from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.infer import m1_response_constraint_recovery as child
from arspectwin.infer import m1_saved_mean_robustness as parent
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_planned_exposure_job import safe_output

INPUTS = "center-sweep.inputs.json"
STATE = "center-sweep.state.json"
RESULT = "center-sweep.manifest.json"
CLAIM = "runner.claim.json"
COUNTERS = child.COUNTERS


class Arm(StrictModel):
    arm_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    config_path: Path
    config_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    center_offset: float = Field(gt=-0.3, lt=0.3, allow_inf_nan=False)


class Ceilings(StrictModel):
    backend_builds_upper_bound: int = Field(ge=1, le=2)
    observation_packet_loads_upper_bound: int = Field(ge=1, le=2)
    optimizer_attempts_upper_bound: int = Field(ge=1, le=384)
    optimization_forward_calls_upper_bound: int = Field(ge=1, le=393216)
    endpoint_cpu_propagations_upper_bound: int = Field(ge=1, le=16)


class SweepConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    sweep_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    reference_directory: Path
    reference_inputs_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    reference_state_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    arms: tuple[Arm, Arm]
    total_ceilings: Ceilings

    @model_validator(mode="after")
    def opposite_offsets(self) -> SweepConfig:
        a, b = self.arms
        if a.arm_id == b.arm_id or not a.center_offset < 0 < b.center_offset:
            raise ValueError("distinct negative then positive offset arms required")
        return self


def preview(config_path: str | Path) -> dict[str, Any]:
    path = Path(config_path).absolute()
    no_links(path)
    cfg = SweepConfig.model_validate(yaml.safe_load(path.read_bytes()))
    raw = path.parent / cfg.reference_directory
    no_links(raw)
    reference = raw.resolve()
    if (
        pin(reference / child.INPUTS)["sha256"] != cfg.reference_inputs_sha256
        or pin(reference / child.STATE)["sha256"] != cfg.reference_state_sha256
    ):
        raise ValueError("registered reference identity mismatch")
    state = child.inspect(reference)
    if not state["status"].startswith("completed") or state["error"] is not None:
        raise ValueError("completed reference required")
    spec, saved = read_json(reference / child.INPUTS), read_json(reference / child.RESULT)
    parent.check_seal(saved)
    if saved["status"] != state["status"] or saved["counters"] != {k: state[k] for k in COUNTERS}:
        raise ValueError("reference result/state mismatch")
    c = spec["constraint"]
    if (
        c["source_kind"] != "synthetic_oracle"
        or c["independently_measured"]
        or any(
            not np.isclose(p["parameters_velocity_SI"][4], c["value"], rtol=0, atol=1e-12)
            for p in spec["points"]
        )
    ):
        raise ValueError("reference center must equal every declared synthetic source response")
    plans = []
    sources = [
        *spec["source_bindings"],
        pin(reference / child.STATE),
        *(pin(reference / n) for n in state["output_hashes"]),
        pin(path),
        pin(Path(__file__)),
        pin(Path(__file__).resolve().parents[3] / "workflows/run_response_center_sweep.py"),
    ]
    for arm in cfg.arms:
        raw_arm = path.parent / arm.config_path
        no_links(raw_arm)
        arm_path = raw_arm.resolve()
        if pin(arm_path)["sha256"] != arm.config_sha256:
            raise ValueError("registered arm configuration mismatch")
        plan = child.preview(arm_path)
        for key in ("context", "domain", "points", "observations", "baseline", "budget"):
            if plan[key] != spec[key]:
                raise ValueError("center-only campaign requires unchanged " + key)
        for key in (
            "source_directory",
            "source_inputs_sha256",
            "source_state_sha256",
            "max_nfev",
            "max_forward_calls_per_attempt",
        ):
            if plan["config"][key] != spec["config"][key]:
                raise ValueError("center-only campaign requires unchanged source/limits")
        altered = plan["constraint"]
        if (
            not np.isclose(altered["value"], c["value"] + arm.center_offset, rtol=0, atol=1e-12)
            or altered["standard_deviation"] != c["standard_deviation"]
            or altered["source_kind"] != "synthetic_oracle"
            or altered["independently_measured"]
            or altered["used_current_oes_observations"]
        ):
            raise ValueError("declared synthetic center offset with unchanged precision required")
        sources.extend(plan["source_bindings"])
        plans.append(
            dict(
                arm_id=arm.arm_id,
                config_path=str(arm_path),
                center_offset=arm.center_offset,
                constraint=altered,
                budget=plan["budget"],
                slots=plan["slots"],
                run_relative_path=f"runs/{arm.arm_id}",
            )
        )
    budget = {
        k + "_upper_bound": sum(a["budget"][k + "_upper_bound"] for a in plans) for k in COUNTERS
    }
    if any(budget[k] > cfg.total_ceilings.model_dump()[k] for k in budget):
        raise ValueError("total ceiling below complete two-arm budget")
    bindings = merge_sources(sources)
    parent.check_sources(bindings)
    return parent.seal(
        dict(
            config=cfg.model_dump(mode="json") | {"reference_directory": str(reference)},
            reference_saved=saved,
            arms=plans,
            source_bindings=bindings,
            budget=budget,
            protected_paths=[
                str(reference),
                spec["config"]["source_directory"],
                spec["context"]["task_directory"],
            ],
            observations_reused=len(spec["observations"]),
            new_fit_slots=sum(len(p["slots"]) for p in plans),
            preparation_array_decodes=0,
            preparation_scientific_calls=0,
            reference_recovery_calls=0,
            new_noise_draws=0,
            new_source_generations=0,
            control_information_kind="synthetic_deliberate_center_offsets_not_exact_oracle_centers",
        )
    )


def refresh(root: Path, spec: dict[str, Any], state: dict[str, Any]) -> None:
    counters = dict.fromkeys(COUNTERS, 0)
    for arm, record in zip(spec["arms"], state["children"], strict=True):
        run = root / arm["run_relative_path"]
        if not (run / child.STATE).exists():
            continue
        current = child.inspect(run)
        digest = pin(run / child.INPUTS)["sha256"]
        if record["inputs_sha256"] is not None and record["inputs_sha256"] != digest:
            raise ValueError("immutable child input identity changed")
        record.update(
            inputs_sha256=digest,
            child_status=current["status"],
            error=current["error"],
            duration_s=current["duration_s"],
            counters={k: current[k] for k in COUNTERS},
        )
        for k in COUNTERS:
            counters[k] += current[k]
    state.update(counters)
    if any(state[k] > spec["budget"][k + "_upper_bound"] for k in COUNTERS):
        raise ValueError("aggregate budget exceeded")


def save(root: Path, spec: dict[str, Any], state: dict[str, Any]) -> None:
    cases = []
    for arm, record in zip(spec["arms"], state["children"], strict=True):
        file = root / arm["run_relative_path"] / child.RESULT
        if file.exists():
            saved = read_json(file)
            parent.check_seal(saved)
        else:
            saved = dict(
                status=record["execution_status"],
                slots=[s | {"status": "not_executed"} for s in arm["slots"]],
                constraint=arm["constraint"],
            )
        cases.append(
            dict(
                arm_id=arm["arm_id"],
                center_offset=arm["center_offset"],
                execution_status=record["execution_status"],
                saved=saved,
            )
        )
    atomic_json(
        root / RESULT,
        parent.seal(
            dict(
                sweep_id=spec["config"]["sweep_id"],
                status=state["status"],
                error=state["error"],
                reference_saved=spec["reference_saved"],
                cases=cases,
                counters={k: state[k] for k in COUNTERS},
                budget=spec["budget"],
                observations_reused=spec["observations_reused"],
                new_fit_slots=spec["new_fit_slots"],
                reference_recovery_calls=0,
                new_noise_draws=0,
                new_source_generations=0,
                control_information_kind=spec["control_information_kind"],
            )
        ),
    )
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
        if p.is_file() and p != root / STATE:
            actual[p.relative_to(root).as_posix()] = pin(p)["sha256"]
    if (
        spec["directory"] != str(root)
        or state["directory"] != str(root)
        or state["inputs_sha256"] != pin(root / INPUTS)["sha256"]
        or actual != state["output_hashes"]
        or state["budget"] != spec["budget"]
    ):
        raise ValueError("campaign identity/input/inventory/budget mismatch")
    checked = dict(state, children=[dict(c) for c in state["children"]])
    refresh(root, spec, checked)
    if checked["children"] != state["children"] or any(checked[k] != state[k] for k in COUNTERS):
        raise ValueError("saved aggregate accounting differs from children")
    return state


def prepare(config_path: str | Path, directory: str | Path) -> Path:
    spec = preview(config_path)
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    safe_output(root, [Path(p) for p in spec["protected_paths"]])
    spec.update(directory=str(root), created_utc=now())
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / INPUTS, parent.seal(spec))
    state = dict(
        directory=str(root),
        status="preparing",
        phase="metadata_only",
        error=None,
        inputs_sha256=pin(root / INPUTS)["sha256"],
        duration_s=None,
        budget=spec["budget"],
        children=[
            dict(
                arm_id=a["arm_id"],
                execution_status="not_executed",
                child_status="unprepared",
                inputs_sha256=None,
                error=None,
                duration_s=None,
                counters=dict.fromkeys(COUNTERS, 0),
            )
            for a in spec["arms"]
        ],
        **dict.fromkeys(COUNTERS, 0),
    )
    try:
        for arm in spec["arms"]:
            child.prepare(arm["config_path"], root / arm["run_relative_path"])
        state.update(status="prepared", phase="awaiting_explicit_run")
    except BaseException as error:
        state.update(status="preparation_failed", error=f"{type(error).__name__}: {error}")
        raise
    finally:
        refresh(root, spec, state)
        save(root, spec, state)
    return root


def status(directory: str | Path) -> dict[str, Any]:
    """Atomic metadata progress during running; strict inventory only at stable phases."""
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    state = read_json(root / STATE)
    parent.check_seal(state)
    if state["status"] != "running":
        return inspect(root)
    spec = read_json(root / INPUTS)
    parent.check_seal(spec)
    if state["directory"] != str(root) or spec["directory"] != str(root):
        raise ValueError("live campaign identity mismatch")
    snapshots = []
    for arm in spec["arms"]:
        file = root / arm["run_relative_path"] / child.STATE
        no_links(file)
        value = read_json(file)
        parent.check_seal(value)
        snapshots.append(
            dict(
                arm_id=arm["arm_id"],
                status=value["status"],
                counters={k: value[k] for k in COUNTERS},
            )
        )
    return state | dict(
        live_children=snapshots,
        running_inventory_verification="deferred_until_stable_terminal",
        live_counters_are_completed_slot_checkpoint_lower_bounds=True,
    )


def run(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect(root)
    if state["status"] != "prepared" or (root / CLAIM).exists():
        raise ValueError("campaign runs once; no retry/resume/replay")
    spec = read_json(root / INPUTS)
    parent.check_sources(spec["source_bindings"])
    for arm in spec["arms"]:
        run_root = root / arm["run_relative_path"]
        if child.inspect(run_root)["status"] != "prepared" or (run_root / child.CLAIM).exists():
            raise ValueError("all children must be fresh prepared tasks")
        parent.check_sources(read_json(run_root / child.INPUTS)["source_bindings"])
    with (root / CLAIM).open("x", encoding="utf-8") as stream:
        stream.write(now())
    start = perf_counter()
    interrupt = None
    try:
        state["status"] = "running"
        for arm, record in zip(spec["arms"], state["children"], strict=True):
            state["phase"] = "running_" + arm["arm_id"]
            record["execution_status"] = "started"
            save(root, spec, state)
            parent.check_sources(spec["source_bindings"])
            child.run(root / arm["run_relative_path"])
            refresh(root, spec, state)
            record["execution_status"] = record["child_status"]
            save(root, spec, state)
            if record["child_status"] == "failed":
                raise RuntimeError("failed arm stops later untouched arms")
        parent.check_sources(spec["source_bindings"])
        state["status"] = (
            "completed"
            if all(c["child_status"] == "completed" for c in state["children"])
            else "completed_with_retained_blocks_or_limits"
        )
    except BaseException as error:
        state.update(status="failed", error=f"{type(error).__name__}: {error}")
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            interrupt = error
    finally:
        refresh(root, spec, state)
        for c in state["children"]:
            if c["execution_status"] == "started":
                c["execution_status"] = c["child_status"]
        state.update(phase="terminal", duration_s=perf_counter() - start)
        save(root, spec, state)
    if interrupt is not None:
        raise interrupt
    return root
