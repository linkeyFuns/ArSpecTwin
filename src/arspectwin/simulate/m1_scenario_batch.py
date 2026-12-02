"""Finite synthetic scenario batches with aggregate ceilings and run-once children.

Planning/preparation reads metadata only. Execution reuses the existing pipeline;
the coordinator adds no physical process, retry, resume, or parallel worker.
"""

from __future__ import annotations

import tempfile
from collections import Counter
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import yaml
from pydantic import Field, model_validator

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.infer.m1_width_law_forward import M1WidthSourceState
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m1_scenario_browser import preview_recipe
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_scenario_pipeline as pipeline
from arspectwin.simulate.m1_planned_exposure_job import safe_output

INPUTS = "scenario-batch.inputs.json"
STATE = "scenario-batch.state.json"
CLAIM = "batch-runner.claim.json"
SUMMARY = "scenario-batch.summary.json"
TERMINAL = {"completed", "completed_with_retained_blocks_or_limits", "failed"}
KEY = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"


class BatchRecipe(StrictModel):
    recipe_id: str = Field(pattern=KEY)
    source_state: M1WidthSourceState
    velocity_sigmas_m_s: tuple[float, ...] = Field(min_length=1, max_length=4)
    random_seed: int = Field(ge=0, le=2**32 - 1)


class BatchCeilings(StrictModel):
    backend_builds_upper_bound: int = Field(ge=0, le=8)
    generation_cpu_propagations_upper_bound: int = Field(ge=0, le=32)
    generation_fast_predictions_upper_bound: int = Field(ge=0, le=32)
    scaled_mean_rows_upper_bound: int = Field(ge=0, le=32)
    noise_draws_upper_bound: int = Field(ge=0, le=256)
    optimizer_attempts_upper_bound: int = Field(ge=0, le=1728)
    optimization_forward_calls_upper_bound: int = Field(ge=0, le=1769472)
    endpoint_cpu_propagations_upper_bound: int = Field(ge=0, le=64)
    full_cpu_propagations_upper_bound: int = Field(ge=0, le=96)


class BatchRequest(StrictModel):
    schema_version: Literal["1.0.0"]
    batch_id: str = Field(pattern=KEY)
    base_pipeline_config: Path
    base_pipeline_config_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    recipes: tuple[BatchRecipe, ...] = Field(min_length=1, max_length=8)
    total_ceilings: BatchCeilings

    @model_validator(mode="after")
    def unique_children(self) -> BatchRequest:
        if len({r.recipe_id for r in self.recipes}) != len(self.recipes):
            raise ValueError("unique batch recipe identities required")
        if len({r.random_seed for r in self.recipes}) != len(self.recipes):
            raise ValueError("distinct explicit child seeds required")
        return self


def _seal(value: dict[str, Any]) -> dict[str, Any]:
    value["content_sha256"] = digest({k: v for k, v in value.items() if k != "content_sha256"})
    return value


def _check_seal(value: dict[str, Any]) -> None:
    if value["content_sha256"] != digest({k: v for k, v in value.items() if k != "content_sha256"}):
        raise ValueError("batch content hash mismatch")


def _check_sources(records: list[dict[str, Any]]) -> None:
    for record in records:
        no_links(Path(record["path"]))
    check_sources(records)


def _sum_budget(rows: list[dict[str, Any]]) -> dict[str, int]:
    result = {
        key + "_upper_bound": sum(r["budget"][key + "_upper_bound"] for r in rows)
        for key in pipeline.COUNTERS
    }
    result["full_cpu_propagations_upper_bound"] = (
        result["generation_cpu_propagations_upper_bound"]
        + result["endpoint_cpu_propagations_upper_bound"]
    )
    return result


def preview_batch(request_path: str | Path) -> dict[str, Any]:
    """Validate every child and the whole budget before allocating a batch directory."""
    path = Path(request_path).absolute()
    no_links(path)
    origin = pin(path)
    request = BatchRequest.model_validate(yaml.safe_load(path.read_bytes()))
    base = path.parent / request.base_pipeline_config
    no_links(base)
    base = base.resolve()
    base_pin = pin(base)
    if base_pin["sha256"] != request.base_pipeline_config_sha256:
        raise ValueError("batch base configuration hash mismatch")
    original = pipeline.ScenarioPipelineConfig.model_validate(yaml.safe_load(base.read_bytes()))
    parent = base.parent / original.parent_recovery_directory
    no_links(parent)
    parent = parent.resolve()
    workspace = Path(__file__).resolve().parents[3]
    rows: list[dict[str, Any]] = []
    bindings = [origin, base_pin]
    protected = {str(path.resolve()), str(base), str(parent)}
    # Temporary JSON metadata only, using the established single-recipe validator.
    # Scratch is local to this workspace, not to an arbitrary input document directory.
    scratch = workspace / "reports"
    no_links(scratch)
    with tempfile.TemporaryDirectory(prefix="batch-preview-", dir=scratch) as temporary:
        for recipe in request.recipes:
            cfg = pipeline.ScenarioPipelineConfig.model_validate(
                original.model_dump(mode="json")
                | recipe.model_dump(mode="json", exclude={"recipe_id"})
                | dict(pipeline_id=recipe.recipe_id, parent_recovery_directory=str(parent))
            )
            config_path = Path(temporary) / (recipe.recipe_id + ".json")
            atomic_json(config_path, cfg.model_dump(mode="json"))
            preview, sources = preview_recipe(config_path)
            bindings.extend(r for r in sources if Path(r["path"]) != config_path.resolve())
            protected.update(preview["protected_directories"])
            rows.append(
                dict(
                    recipe_id=recipe.recipe_id,
                    config=cfg.model_dump(mode="json"),
                    config_relative_path="configs/" + recipe.recipe_id + ".json",
                    run_relative_path="runs/" + recipe.recipe_id,
                    budget=preview["budget"],
                    source_points=preview["source_points"],
                    observation_slots=preview["observation_slots"],
                    branch_slots=preview["branch_slots"],
                )
            )
    budget = _sum_budget(rows)
    ceilings = request.total_ceilings.model_dump()
    if any(budget[k] > ceilings[k] for k in budget):
        raise ValueError("aggregate ceiling below declared worst-case batch budget")
    bindings.extend(
        pin(workspace / name)
        for name in (
            "src/arspectwin/simulate/m1_scenario_batch.py",
            "workflows/run_scenario_batch.py",
            "src/arspectwin/simulate/m1_scenario_pipeline.py",
            "src/arspectwin/simulate/m1_scenario_pipeline_report.py",
            "workflows/run_scenario_pipeline.py",
        )
    )
    sources = merge_sources(bindings)
    _check_sources(sources)
    return _seal(
        dict(
            schema_version="1.0.0",
            batch_id=request.batch_id,
            request=request.model_copy(update={"base_pipeline_config": base}).model_dump(
                mode="json"
            ),
            recipes=rows,
            budget=budget,
            total_ceilings=ceilings,
            source_points=sum(r["source_points"] for r in rows),
            observation_slots=sum(r["observation_slots"] for r in rows),
            branch_slots=sum(r["branch_slots"] for r in rows),
            source_bindings=sources,
            protected_paths=sorted(protected),
            preparation_scientific_calls=0,
            preparation_array_decodes=0,
            inherited_child_ceilings_raised=False,
            data_origin="explicit_synthetic_development_not_experiment",
            execution_policy="sequential_once_fail_fast_no_retry_no_resume",
        )
    )


def _inventory(root: Path) -> dict[str, str]:
    result = {}
    for path in sorted(root.rglob("*")):
        no_links(path)
        if not path.resolve().is_relative_to(root):
            raise ValueError("batch output escape")
        if path.is_file() and path != root / STATE:
            result[path.relative_to(root).as_posix()] = pin(path)["sha256"]
    return result


def _checkpoint(root: Path, state: dict[str, Any]) -> None:
    state.update(updated_utc=now(), output_hashes=_inventory(root))
    atomic_json(root / STATE, _seal(state))


def _refresh(root: Path, spec: dict[str, Any], state: dict[str, Any]) -> None:
    for recipe, child in zip(spec["recipes"], state["children"], strict=True):
        run = root / recipe["run_relative_path"]
        if not (run / pipeline.STATE).exists():
            if run.exists():
                child.update(status="partial_preparation", counters=None)
            continue
        try:
            result = pipeline.inspect_pipeline(run)
            child_spec = read_json(run / pipeline.INPUTS)
            _check_seal(child_spec)
            if child_spec["config"] != recipe["config"] or result["budget"] != recipe["budget"]:
                raise ValueError("child configuration/budget differs from frozen batch plan")
        except Exception as error:
            child.update(
                status="failed_integrity",
                counters=None,
                error=dict(type=type(error).__name__, message=str(error)),
            )
            continue
        child.update(
            status=result["status"],
            error=result["error"],
            duration_s=result["duration_s"],
            inputs_sha256=pin(run / pipeline.INPUTS)["sha256"],
            counters={k: result[k] for k in pipeline.COUNTERS},
        )
    state["counters"] = {
        k: sum((child["counters"] or {}).get(k, 0) for child in state["children"])
        for k in pipeline.COUNTERS
    }
    state["counter_accounting_complete"] = all(
        child["counters"] is not None for child in state["children"]
    )
    state["child_status_counts"] = dict(Counter(c["status"] for c in state["children"]))
    state["budget_violation"] = [
        k for k in pipeline.COUNTERS if state["counters"][k] > spec["budget"][k + "_upper_bound"]
    ]
    cpu = sum(
        state["counters"][k] for k in ("generation_cpu_propagations", "endpoint_cpu_propagations")
    )
    if cpu > spec["budget"]["full_cpu_propagations_upper_bound"]:
        state["budget_violation"].append("full_cpu_propagations")


def inspect_batch(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    state, spec = read_json(root / STATE), read_json(root / INPUTS)
    _check_seal(state)
    _check_seal(spec)
    if (
        state["directory"] != str(root)
        or spec["directory"] != str(root)
        or state["inputs_sha256"] != pin(root / INPUTS)["sha256"]
        or state["output_hashes"] != _inventory(root)
        or spec["budget"] != _sum_budget(spec["recipes"])
        or state["status"]
        not in {*TERMINAL, "preparing", "preparation_failed", "prepared", "running"}
    ):
        raise ValueError("batch identity/input/inventory/budget/status mismatch")
    checked = dict(state, children=[dict(c) for c in state["children"]])
    _refresh(root, spec, checked)
    for key in (
        "children",
        "counters",
        "counter_accounting_complete",
        "child_status_counts",
        "budget_violation",
    ):
        if checked[key] != state[key]:
            raise ValueError("saved batch accounting differs from child inventories")
    if state["budget_violation"] and state["status"] != "failed":
        raise ValueError("aggregate budget violation must be retained as failed")
    return state


def prepare_batch(request_path: str | Path, directory: str | Path) -> Path:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    spec = preview_batch(request_path)
    safe_output(root, [Path(p) for p in spec["protected_paths"]])
    spec.update(directory=str(root), created_utc=now())
    _seal(spec)
    root.mkdir(parents=True, exist_ok=False)
    (root / "configs").mkdir()
    (root / "runs").mkdir()
    atomic_json(root / INPUTS, spec)
    state = dict(
        directory=str(root),
        batch_id=spec["batch_id"],
        inputs_sha256=pin(root / INPUTS)["sha256"],
        status="preparing",
        phase="metadata_only_preparation",
        error=None,
        duration_s=None,
        children=[
            dict(
                recipe_id=r["recipe_id"],
                status="unprepared",
                error=None,
                duration_s=None,
                inputs_sha256=None,
                counters=dict.fromkeys(pipeline.COUNTERS, 0),
            )
            for r in spec["recipes"]
        ],
    )
    _refresh(root, spec, state)
    _checkpoint(root, state)
    try:
        for recipe in spec["recipes"]:
            cfg = root / recipe["config_relative_path"]
            atomic_json(cfg, recipe["config"])
            pipeline.prepare_pipeline(cfg, root / recipe["run_relative_path"])
            _refresh(root, spec, state)
            _checkpoint(root, state)
        _check_sources(spec["source_bindings"])
        state.update(status="prepared", phase="awaiting_explicit_run")
    except BaseException as error:
        state.update(
            status="preparation_failed", error=dict(type=type(error).__name__, message=str(error))
        )
        raise
    finally:
        _refresh(root, spec, state)
        _checkpoint(root, state)
    inspect_batch(root)
    return root


def _summary(root: Path, spec: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for recipe, child in zip(spec["recipes"], state["children"], strict=True):
        result_path = root / recipe["run_relative_path"] / pipeline.RESULT
        result = (
            read_json(result_path) if result_path.exists() and child["status"] in TERMINAL else {}
        )
        slots = result.get("slots", [])
        selected = [s for s in slots if s["endpoint_CPU_selected"]]
        rows.append(
            dict(
                **child,
                source_state=recipe["config"]["source_state"],
                velocity_sigmas_m_s=recipe["config"]["velocity_sigmas_m_s"],
                random_seed=recipe["config"]["random_seed"],
                budget=recipe["budget"],
                declared_source_points=recipe["source_points"],
                declared_observations=recipe["observation_slots"],
                ready_observations=sum(
                    o["status"] == "ready" for o in result.get("observations", [])
                ),
                declared_branches=recipe["branch_slots"],
                branch_status_counts=dict(Counter(s["status"] for s in slots)),
                declared_selected_CPU_endpoints=recipe["budget"][
                    "endpoint_cpu_propagations_upper_bound"
                ],
                selected_CPU_endpoints=len(selected),
                passed_selected_CPU_endpoints=sum(
                    s["endpoint_CPU_status"] == "within_tolerance" for s in selected
                ),
                exposure_plans=result.get("plans", []),
                paired_summary=result.get("summary"),
                fit_rows=[
                    {
                        k: s.get(k)
                        for k in (
                            "point_index",
                            "draw_index",
                            "noise_mode",
                            "mode",
                            "status",
                            "parameters_SI",
                            "parameter_units_SI",
                            "chi_square",
                            "synthetic_score",
                        )
                    }
                    for s in slots
                ],
                saved_report_relative_path=recipe["run_relative_path"] + "/review/index.zh.html"
                if (result_path.parent / "review/index.zh.html").exists()
                else None,
            )
        )
    return _seal(
        dict(
            schema_version="1.0.0",
            batch_id=spec["batch_id"],
            status=state["status"],
            inputs_sha256=state["inputs_sha256"],
            children=rows,
            counters=state["counters"],
            budget=spec["budget"],
            total_ceilings=spec["total_ceilings"],
            child_status_counts=state["child_status_counts"],
            counter_accounting_complete=state["counter_accounting_complete"],
            source_points=spec["source_points"],
            observation_slots=spec["observation_slots"],
            branch_slots=spec["branch_slots"],
            metadata_only=True,
            array_decodes=0,
            off_and_stochastic_rows_are_separate=True,
            confidence_interval_computed=False,
            model_probability_computed=False,
            global_minimum_guaranteed=False,
            scores_are_synthetic_design_errors=True,
        )
    )


def summarize_batch(directory: str | Path) -> dict[str, Any]:
    """Read sealed child JSON only; never decode arrays or start an execution."""
    root = Path(directory).absolute()
    state = inspect_batch(root)
    return _summary(root, read_json(root / INPUTS), state)


def run_batch(directory: str | Path) -> Path:
    """Explicit sequential execution. A failed child stops later untouched children."""
    root = Path(directory).absolute()
    state = inspect_batch(root)
    if state["status"] != "prepared" or (root / CLAIM).exists():
        raise ValueError("batch runs once; no implicit retry, resume or replay")
    spec = read_json(root / INPUTS)
    _check_sources(spec["source_bindings"])
    for recipe, child in zip(spec["recipes"], state["children"], strict=True):
        run = root / recipe["run_relative_path"]
        if child["status"] != "prepared" or (run / pipeline.CLAIM).exists():
            raise ValueError("all batch children must be fresh prepared run-once tasks")
        _check_sources(read_json(run / pipeline.INPUTS)["source_bindings"])
    with (root / CLAIM).open("x", encoding="utf-8") as stream:
        stream.write(now())
    started = perf_counter()
    state.update(status="running", phase="sequential_children")
    _checkpoint(root, state)
    interruption = None
    try:
        for recipe in spec["recipes"]:
            _check_sources(spec["source_bindings"])
            pipeline.run_pipeline(root / recipe["run_relative_path"])
            _refresh(root, spec, state)
            _checkpoint(root, state)
            if state["budget_violation"] or any(
                c["status"] in {"failed", "failed_integrity"} for c in state["children"]
            ):
                raise RuntimeError(
                    "child failure/budget violation retained; later children not run"
                )
            if any(
                c["recipe_id"] == recipe["recipe_id"] and c["status"] not in TERMINAL
                for c in state["children"]
            ):
                raise RuntimeError(
                    "executed child has no sealed terminal state; later children not run"
                )
        _check_sources(spec["source_bindings"])
        state["status"] = (
            "completed"
            if all(c["status"] == "completed" for c in state["children"])
            else "completed_with_retained_blocks_or_limits"
        )
    except BaseException as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            interruption = error
    finally:
        state.update(phase="terminal", duration_s=perf_counter() - started)
        _refresh(root, spec, state)
        atomic_json(root / SUMMARY, _summary(root, spec, state))
        _checkpoint(root, state)
    if interruption is not None:
        raise interruption
    return root
