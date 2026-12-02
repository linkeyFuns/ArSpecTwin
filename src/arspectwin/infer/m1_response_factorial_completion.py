"""Add the missing aligned weak-response case using the frozen run-once fitter."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field

from arspectwin.infer import m1_response_constraint_recovery as child
from arspectwin.infer import m1_response_precision_sweep as previous
from arspectwin.infer import m1_saved_mean_robustness as parent
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_planned_exposure_job import safe_output

INPUTS, STATE, RESULT = child.INPUTS, child.STATE, child.RESULT
COUNTERS = child.COUNTERS
inspect = child.inspect


class CompletionConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    recovery_config: Path
    recovery_config_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    aligned_strong_directory: Path
    aligned_strong_inputs_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    aligned_strong_state_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    precision_directory: Path
    precision_inputs_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    precision_state_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    aligned_center: float = Field(allow_inf_nan=False)
    weak_standard_deviation: float = Field(gt=0, le=1, allow_inf_nan=False)


def sealed_source(
    root: Path, module: Any, input_hash: str, state_hash: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    no_links(root)
    root = root.resolve()
    if (
        pin(root / module.INPUTS)["sha256"] != input_hash
        or pin(root / module.STATE)["sha256"] != state_hash
    ):
        raise ValueError("registered saved-source identity mismatch")
    state = module.inspect(root)
    if not state["status"].startswith("completed") or state["error"] is not None:
        raise ValueError("completed saved-source required")
    spec, saved = read_json(root / module.INPUTS), read_json(root / module.RESULT)
    parent.check_seal(spec)
    parent.check_seal(saved)
    if saved["status"] != state["status"] or saved["counters"] != {k: state[k] for k in COUNTERS}:
        raise ValueError("saved result/state mismatch")
    return spec, saved, state


def check_design(
    plan: dict[str, Any],
    strong: dict[str, Any],
    precision_spec: dict[str, Any],
    precision_saved: dict[str, Any],
    cfg: CompletionConfig,
) -> None:
    for key in ("context", "domain", "points", "observations", "baseline", "budget"):
        if plan[key] != strong[key]:
            raise ValueError("aligned precision-only case requires unchanged " + key)
    for key in (
        "source_directory",
        "source_inputs_sha256",
        "source_state_sha256",
        "max_nfev",
        "max_forward_calls_per_attempt",
    ):
        if plan["config"][key] != strong["config"][key]:
            raise ValueError("unchanged source identity and optimizer limits required")
    a, b = strong["constraint"], plan["constraint"]
    if (
        not np.isclose(a["value"], cfg.aligned_center, rtol=0, atol=1e-12)
        or not np.isclose(b["value"], a["value"], rtol=0, atol=1e-12)
        or not a["standard_deviation"] < b["standard_deviation"]
        or b["standard_deviation"] != cfg.weak_standard_deviation
        or any(
            not np.isclose(p["parameters_velocity_SI"][4], b["value"], rtol=0, atol=1e-12)
            for p in plan["points"]
        )
        or b["source_kind"] != "synthetic_oracle"
        or b["independently_measured"]
        or b["used_current_oes_observations"]
    ):
        raise ValueError("source-aligned synthetic center with declared weaker precision required")
    if precision_spec["reference_saved"] != precision_saved["reference_saved"]:
        raise ValueError("saved precision reference changed")
    if (
        precision_saved["reference_saved"]["points"] != plan["points"]
        or precision_saved["reference_saved"]["baseline"] != plan["baseline"]
        or len(precision_saved["cases"]) != 2
        or len(precision_spec["strong_saved"]["cases"]) != 2
        or any(
            c["saved"]["constraint"]["standard_deviation"] != b["standard_deviation"]
            for c in precision_saved["cases"]
        )
    ):
        raise ValueError("same saved cohort and two weak offset arms required")


def preview(config_path: str | Path) -> dict[str, Any]:
    path = Path(config_path).absolute()
    no_links(path)
    cfg = CompletionConfig.model_validate(yaml.safe_load(path.read_bytes()))
    raw = path.parent / cfg.recovery_config
    no_links(raw)
    recovery = raw.resolve()
    if pin(recovery)["sha256"] != cfg.recovery_config_sha256:
        raise ValueError("registered recovery config mismatch")
    plan = child.preview(recovery)
    strong_root = path.parent / cfg.aligned_strong_directory
    precision_root = path.parent / cfg.precision_directory
    strong_spec, strong_saved, strong_state = sealed_source(
        strong_root, child, cfg.aligned_strong_inputs_sha256, cfg.aligned_strong_state_sha256
    )
    old_spec, old_saved, old_state = sealed_source(
        precision_root, previous, cfg.precision_inputs_sha256, cfg.precision_state_sha256
    )
    if old_saved["reference_saved"] != strong_saved:
        raise ValueError("aligned strong results differ from the six-case reference")
    check_design(plan, strong_spec, old_spec, old_saved, cfg)
    sources = merge_sources(
        [
            *plan["source_bindings"],
            *old_spec["source_bindings"],
            *strong_spec["source_bindings"],
            pin(strong_root / child.STATE),
            *(pin(strong_root / n) for n in strong_state["output_hashes"]),
            pin(precision_root / previous.STATE),
            *(pin(precision_root / n) for n in old_state["output_hashes"]),
            pin(path),
            pin(Path(__file__)),
            pin(
                Path(__file__).resolve().parents[3]
                / "workflows/run_response_factorial_completion.py"
            ),
        ]
    )
    parent.check_sources(sources)
    return parent.seal(
        plan
        | dict(
            factorial_config=cfg.model_dump(mode="json"),
            saved_precision_spec=old_spec,
            saved_precision_result=old_saved,
            source_bindings=sources,
            protected_paths=[
                str(strong_root.resolve()),
                str(precision_root.resolve()),
                *old_spec["protected_paths"],
            ],
            factorial_purpose="missing source-aligned weak case; three centers by two precisions",
            prior_fits_reused=6 * len(plan["slots"]),
            new_fit_slots=len(plan["slots"]),
        )
    )


def prepare(config_path: str | Path, directory: str | Path) -> Path:
    spec = preview(config_path)
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    safe_output(
        root,
        [Path(p) for p in spec["protected_paths"]]
        + [Path(spec["config"]["source_directory"]), Path(spec["context"]["task_directory"])],
    )
    spec.update(directory=str(root), created_utc=now())
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / INPUTS, parent.seal(spec))
    child.checkpoint(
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


def run(directory: str | Path) -> Path:
    # Only the new case is sent to the unchanged run-once executor. The saved
    # comparison fields in INPUTS never enter its allowlisted recovery request.
    return child.run(directory)


def status(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    no_links(root)
    state = read_json(root / STATE)
    parent.check_seal(state)
    if state["status"] != "running":
        return inspect(root)
    saved = read_json(root / RESULT)
    parent.check_seal(saved)
    return state | dict(
        completed_slots=sum(s["status"] not in ("pending", "fit_started") for s in saved["slots"]),
        declared_slots=len(saved["slots"]),
        live_counters_are_completed_checkpoint_lower_bounds=True,
        running_inventory_verification="deferred_until_stable_terminal",
    )
