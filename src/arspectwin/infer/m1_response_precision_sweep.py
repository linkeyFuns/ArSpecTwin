"""Precision-only two-arm ablation, reusing a sealed biased-center campaign."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field

from arspectwin.infer import m1_response_center_sweep as protocol
from arspectwin.infer import m1_response_constraint_recovery as child
from arspectwin.infer import m1_saved_mean_robustness as parent
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_planned_exposure_job import safe_output

# The frozen campaign file/state protocol is shared, not edited or copied.
INPUTS, STATE, RESULT, CLAIM = protocol.INPUTS, protocol.STATE, protocol.RESULT, protocol.CLAIM
COUNTERS = protocol.COUNTERS
inspect, status, run = protocol.inspect, protocol.status, protocol.run


class PrecisionConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    sweep_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    strong_directory: Path
    strong_inputs_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    strong_state_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    relaxed_standard_deviation: float = Field(gt=0, le=1, allow_inf_nan=False)
    arms: tuple[protocol.Arm, protocol.Arm]
    total_ceilings: protocol.Ceilings


def preview(config_path: str | Path) -> dict[str, Any]:
    path = Path(config_path).absolute()
    no_links(path)
    cfg = PrecisionConfig.model_validate(yaml.safe_load(path.read_bytes()))
    raw = path.parent / cfg.strong_directory
    no_links(raw)
    strong = raw.resolve()
    if (
        pin(strong / INPUTS)["sha256"] != cfg.strong_inputs_sha256
        or pin(strong / STATE)["sha256"] != cfg.strong_state_sha256
    ):
        raise ValueError("registered strong-campaign identity mismatch")
    old_state = protocol.inspect(strong)
    if not old_state["status"].startswith("completed") or old_state["error"] is not None:
        raise ValueError("completed strong campaign required")
    old_spec, old_saved = read_json(strong / INPUTS), read_json(strong / RESULT)
    parent.check_seal(old_saved)
    if old_saved["status"] != old_state["status"] or old_saved["counters"] != {
        k: old_state[k] for k in COUNTERS
    }:
        raise ValueError("strong result/state mismatch")
    if len(old_spec["arms"]) != 2 or len(old_saved["cases"]) != 2:
        raise ValueError("two saved strong offset arms required")
    sources = [
        *old_spec["source_bindings"],
        pin(strong / STATE),
        *(pin(strong / n) for n in old_state["output_hashes"]),
        pin(path),
        pin(Path(__file__)),
        pin(Path(__file__).resolve().parents[3] / "workflows/run_response_precision_sweep.py"),
    ]
    plans = []
    for arm, original, old_case in zip(cfg.arms, old_spec["arms"], old_saved["cases"], strict=True):
        if arm.arm_id in {a["arm_id"] for a in old_spec["arms"]}:
            raise ValueError("new arm identities must differ from saved strong arms")
        if (
            old_case["arm_id"] != original["arm_id"]
            or old_case["saved"]["constraint"] != original["constraint"]
        ):
            raise ValueError("saved strong case differs from its declaration")
        if arm.center_offset != original["center_offset"]:
            raise ValueError("precision-only campaign requires unchanged center offsets/order")
        original_spec = read_json(strong / original["run_relative_path"] / child.INPUTS)
        parent.check_seal(original_spec)
        raw_arm = path.parent / arm.config_path
        no_links(raw_arm)
        arm_path = raw_arm.resolve()
        if pin(arm_path)["sha256"] != arm.config_sha256:
            raise ValueError("registered weak-arm configuration mismatch")
        plan = child.preview(arm_path)
        for key in ("context", "domain", "points", "observations", "baseline", "budget"):
            if plan[key] != original_spec[key]:
                raise ValueError("precision-only campaign requires unchanged " + key)
        for key in (
            "source_directory",
            "source_inputs_sha256",
            "source_state_sha256",
            "max_nfev",
            "max_forward_calls_per_attempt",
        ):
            if plan["config"][key] != original_spec["config"][key]:
                raise ValueError("precision-only campaign requires unchanged source/limits")
        before, after = original_spec["constraint"], plan["constraint"]
        if (
            not np.isclose(after["value"], before["value"], rtol=0, atol=1e-12)
            or after["standard_deviation"] != cfg.relaxed_standard_deviation
            or not before["standard_deviation"] < cfg.relaxed_standard_deviation
            or after["source_kind"] != "synthetic_oracle"
            or after["independently_measured"]
            or after["used_current_oes_observations"]
        ):
            raise ValueError(
                "fixed synthetic biased center with declared relaxed precision required"
            )
        sources.extend(plan["source_bindings"])
        plans.append(
            dict(
                arm_id=arm.arm_id,
                strong_arm_id=original["arm_id"],
                config_path=str(arm_path),
                center_offset=arm.center_offset,
                constraint=after,
                budget=plan["budget"],
                slots=plan["slots"],
                run_relative_path=f"runs/{arm.arm_id}",
            )
        )
    if len({a["arm_id"] for a in plans}) != 2:
        raise ValueError("distinct new arm identities required")
    budget = {
        k + "_upper_bound": sum(a["budget"][k + "_upper_bound"] for a in plans) for k in COUNTERS
    }
    if any(budget[k] > cfg.total_ceilings.model_dump()[k] for k in budget):
        raise ValueError("total ceiling below complete two-arm budget")
    bindings = merge_sources(sources)
    parent.check_sources(bindings)
    return parent.seal(
        dict(
            config=cfg.model_dump(mode="json") | {"strong_directory": str(strong)},
            strong_saved=old_saved,
            reference_saved=old_saved["reference_saved"],
            arms=plans,
            source_bindings=bindings,
            budget=budget,
            protected_paths=[str(strong), *old_spec["protected_paths"]],
            observations_reused=old_spec["observations_reused"],
            new_fit_slots=sum(len(a["slots"]) for a in plans),
            preparation_array_decodes=0,
            preparation_scientific_calls=0,
            reference_recovery_calls=0,
            new_noise_draws=0,
            new_source_generations=0,
            control_information_kind="synthetic_precision_relaxation_at_fixed_biased_centers",
        )
    )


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
        protocol.refresh(root, spec, state)
        protocol.save(root, spec, state)
    return root
