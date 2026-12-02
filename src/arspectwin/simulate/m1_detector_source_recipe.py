"""Rebuild detector-pilot or width-truth source branches from bound inputs."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field, model_validator

from arspectwin import __version__
from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_background_ablation import (
    run_m1_background_ablation,
    validate_m1_background_ablation,
    write_m1_background_ablation,
)
from arspectwin.infer.m1_joint_backend_audit import (
    audit_m1_joint_backend,
    validate_m1_joint_backend_audit,
    write_m1_joint_backend_audit,
)
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_scenario_sweep import (
    load_m1_scenario_sweep_config,
    run_m1_scenario_sweep,
    validate_m1_scenario_sweep_artifact,
    write_m1_scenario_sweep,
)
from arspectwin.simulate.m1_source_continuum import (
    build_m1_source_continuum,
    validate_m1_source_continuum,
    write_m1_source_continuum,
)
from arspectwin.simulate.preview import (
    build_m1_simulation_preview,
    validate_m1_simulation_preview_artifact,
    write_m1_simulation_preview,
)

COMMON_LABELS = ("atomic_snapshot", "line_selection", "scenario_config", "background_config")
BRANCH_LABELS = (
    "baseline_2048", "pixel_4096", "pixel_8192",
    "read_noise_30", "full_well_10000", "half_conversion",
)
WIDTH_TRUTH_BRANCH_LABELS = ("ilsf_0p09", "ilsf_0p11")
STAGES = ("preview", "scenarios", "backend", "background", "source")
FILES = {
    "preview": ("spectrum-preview.manifest.json", "spectrum-preview.npz", "spectrum-preview.png"),
    "scenarios": ("m1-scenarios.manifest.json", "m1-scenarios.npz", "m1-scenarios.png"),
    "backend": ("m1-joint-backend.manifest.json", "m1-joint-backend.npz"),
    "background": ("m1-background-ablation.manifest.json", "m1-background-ablation.npz"),
    "source": ("m1-source-continuum.manifest.json", "m1-source-continuum.npz"),
}
METHOD = "six_hash_bound_m1_detector_source_branches_from_atomic_inputs"
WIDTH_TRUTH_METHOD = "two_hash_bound_m1_width_truth_branches_from_atomic_inputs"
RunStatus = Literal["completed", "failed"]


class BoundInput(StrictModel):
    path: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")

    @model_validator(mode="after")
    def relative_path(self) -> BoundInput:
        if Path(self.path).is_absolute():
            raise ValueError("detector source recipe inputs must be recipe-relative")
        return self


class BranchInputs(StrictModel):
    preview_config: BoundInput
    instrument_config: BoundInput


class M1DetectorSourceRecipeConfig(StrictModel):
    schema_version: Literal["1.0.0", "1.1.0"]
    recipe_id: str = Field(min_length=1)
    common: dict[str, BoundInput]
    branches: dict[str, BranchInputs]

    @model_validator(mode="after")
    def exact_topology(self) -> M1DetectorSourceRecipeConfig:
        required = (
            BRANCH_LABELS if self.schema_version == "1.0.0" else WIDTH_TRUTH_BRANCH_LABELS
        )
        if set(self.common) != set(COMMON_LABELS) or set(self.branches) != set(required):
            raise ValueError("source recipe common inputs or versioned branches differ")
        return self


@dataclass(frozen=True)
class LoadedM1DetectorSourceRecipe:
    config: M1DetectorSourceRecipeConfig
    path: Path
    sha256: str
    inputs: tuple[tuple[str, Path, str], ...]

    @property
    def branch_labels(self) -> tuple[str, ...]:
        return (
            BRANCH_LABELS
            if self.config.schema_version == "1.0.0" else WIDTH_TRUTH_BRANCH_LABELS
        )

    @property
    def method(self) -> str:
        return METHOD if self.config.schema_version == "1.0.0" else WIDTH_TRUTH_METHOD


@dataclass(frozen=True)
class WrittenM1DetectorSourceRecipeRun:
    directory: Path
    manifest_path: Path
    status: RunStatus


@dataclass(frozen=True)
class ValidatedM1DetectorSourceRecipeRun:
    status: RunStatus
    completed_stage_count: int
    stage_count: int
    manifest_file_sha256: str


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _input_list(loaded: LoadedM1DetectorSourceRecipe) -> list[dict[str, str]]:
    return [{"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in loaded.inputs]


def _assert_inputs(loaded: LoadedM1DetectorSourceRecipe) -> None:
    if file_sha256(loaded.path) != loaded.sha256:
        raise ValueError("detector source recipe file hash mismatch")
    for label, path, digest in loaded.inputs:
        if file_sha256(path) != digest:
            raise ValueError(f"detector source recipe input hash mismatch: {label}")


def load_m1_detector_source_recipe(path: str | Path) -> LoadedM1DetectorSourceRecipe:
    recipe_path = Path(path).resolve()
    payload: Any = yaml.safe_load(recipe_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("detector source recipe must be a YAML mapping")
    config = M1DetectorSourceRecipeConfig.model_validate(payload)
    inputs: list[tuple[str, Path, str]] = []
    for label in COMMON_LABELS:
        item = config.common[label]
        inputs.append((label, (recipe_path.parent / item.path).resolve(), item.sha256))
    branch_labels = (
        BRANCH_LABELS if config.schema_version == "1.0.0" else WIDTH_TRUTH_BRANCH_LABELS
    )
    for branch in branch_labels:
        for label in ("preview_config", "instrument_config"):
            item = getattr(config.branches[branch], label)
            inputs.append((
                f"{branch}.{label}", (recipe_path.parent / item.path).resolve(), item.sha256,
            ))
    loaded = LoadedM1DetectorSourceRecipe(
        config, recipe_path, file_sha256(recipe_path), tuple(inputs)
    )
    _assert_inputs(loaded)
    return loaded


def _files(directory: Path, stage: str, *, existing: bool = False) -> list[dict[str, str]]:
    return [{"path": str(directory / name), "sha256": file_sha256(directory / name)}
            for name in FILES[stage] if not existing or (directory / name).is_file()]


def _failed(stage: str, error: Exception, directory: Path) -> dict[str, Any]:
    return {
        "stage": stage, "status": "failed", "files": _files(directory, stage, existing=True),
        "error_type": type(error).__name__, "error_message": str(error),
    }


def execute_m1_detector_source_recipe(
    loaded: LoadedM1DetectorSourceRecipe, directory: str | Path,
) -> WrittenM1DetectorSourceRecipeRun:
    """Never overwrite; preserve a failed stage and skip only its own downstream stages."""
    _assert_inputs(loaded)
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite detector source recipe run: {root}")
    root.mkdir(parents=True, exist_ok=False)
    paths = {label: path for label, path, _ in loaded.inputs}
    branches: dict[str, list[dict[str, Any]]] = {}
    for branch in loaded.branch_labels:
        steps: list[dict[str, Any]] = []
        branches[branch] = steps
        preview = None
        for stage in STAGES:
            target = root / branch / stage
            if steps and steps[-1]["status"] != "completed":
                steps.append({
                    "stage": stage, "status": "skipped_due_to_dependency_failure", "files": [],
                })
                continue
            try:
                _assert_inputs(loaded)
                summary: dict[str, Any]
                if stage == "preview":
                    preview = build_m1_simulation_preview(
                        paths[f"{branch}.preview_config"], paths["atomic_snapshot"],
                        paths["line_selection"], paths[f"{branch}.instrument_config"],
                    )
                    write_m1_simulation_preview(preview, target)
                    valid_p = validate_m1_simulation_preview_artifact(target)
                    summary = {"pixel_count": valid_p.pixel_count,
                               "selected_line_count": valid_p.selected_line_count}
                elif stage == "scenarios":
                    assert preview is not None
                    config = load_m1_scenario_sweep_config(paths["scenario_config"])
                    sweep = run_m1_scenario_sweep(
                        preview, config,
                        config_file_sha256=loaded.config.common["scenario_config"].sha256,
                    )
                    write_m1_scenario_sweep(sweep, target)
                    valid_s = validate_m1_scenario_sweep_artifact(target)
                    summary = {"scenario_count": valid_s.scenario_count,
                               "status_counts": valid_s.status_counts}
                    if valid_s.status_counts.get("success") != valid_s.scenario_count:
                        raise ValueError("detector source scenario sweep has failed samples")
                elif stage == "backend":
                    backend = audit_m1_joint_backend(root / branch / "scenarios")
                    write_m1_joint_backend_audit(backend, target)
                    valid_b = validate_m1_joint_backend_audit(target)
                    summary = {"row_count": valid_b.row_count,
                               "within_tolerance_count": valid_b.within_tolerance_count}
                    if valid_b.within_tolerance_count != valid_b.row_count:
                        raise ValueError("detector source backend differs from CPU golden")
                elif stage == "background":
                    background = run_m1_background_ablation(
                        root / branch / "backend", paths["background_config"]
                    )
                    write_m1_background_ablation(background, target)
                    valid_g = validate_m1_background_ablation(target)
                    summary = {"row_count": valid_g.row_count,
                               "recovered_count": valid_g.recovered_count,
                               "boundary_limited_count": valid_g.boundary_limited_count}
                else:
                    source = build_m1_source_continuum(root / branch / "background")
                    write_m1_source_continuum(source, target)
                    valid_c = validate_m1_source_continuum(target)
                    summary = {"row_count": valid_c.row_count,
                               "compared_count": valid_c.compared_count}
                    if valid_c.compared_count != valid_c.row_count:
                        raise ValueError("detector source continuum comparison is incomplete")
                steps.append({
                    "stage": stage, "status": "completed", "files": _files(target, stage),
                    **summary,
                })
            except Exception as error:
                steps.append(_failed(stage, error, target))
    status: RunStatus = "completed" if all(
        step["status"] == "completed" for steps in branches.values() for step in steps
    ) else "failed"
    payload: dict[str, Any] = {
        "schema_version": loaded.config.schema_version,
        "validation_status": "simulation_assumptions_only",
        "software_version": __version__, "method": loaded.method,
        "recipe_id": loaded.config.recipe_id, "recipe_path": str(loaded.path),
        "recipe_sha256": loaded.sha256, "inputs": _input_list(loaded),
        "status": status, "branches": branches,
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest = root / "m1-detector-source-recipe-run.manifest.json"
    manifest.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1DetectorSourceRecipeRun(root, manifest, status)


def validate_m1_detector_source_recipe_run(
    directory: str | Path,
) -> ValidatedM1DetectorSourceRecipeRun:
    root = Path(directory).resolve()
    manifest = root / "m1-detector-source-recipe-run.manifest.json"
    payload: dict[str, Any] = json.loads(manifest.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") not in {"1.0.0", "1.1.0"}
            or payload.get("validation_status") != "simulation_assumptions_only"
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()):
        raise ValueError("detector source recipe run identity is invalid")
    loaded = load_m1_detector_source_recipe(payload["recipe_path"])
    if (payload.get("schema_version") != loaded.config.schema_version
            or payload.get("method") != loaded.method
            or payload.get("recipe_id") != loaded.config.recipe_id
            or payload.get("recipe_sha256") != loaded.sha256
            or payload.get("inputs") != _input_list(loaded)):
        raise ValueError("detector source recipe run inputs differ from saved identity")
    branches = payload.get("branches")
    if not isinstance(branches, dict) or set(branches) != set(loaded.branch_labels):
        raise ValueError("detector source recipe branch topology is invalid")
    for branch in loaded.branch_labels:
        steps = branches[branch]
        if not isinstance(steps, list) or [x.get("stage") for x in steps] != list(STAGES):
            raise ValueError(f"detector source recipe stage topology is invalid: {branch}")
        for index, step in enumerate(steps):
            stage = STAGES[index]
            target = root / branch / stage
            if step["status"] == "completed":
                if step.get("files") != _files(target, stage):
                    raise ValueError(f"detector source recipe file hashes differ: {branch}/{stage}")
                expected: tuple[Any, ...]
                saved: tuple[Any, ...]
                if stage == "preview":
                    valid_p = validate_m1_simulation_preview_artifact(target)
                    expected = (valid_p.pixel_count, valid_p.selected_line_count)
                    saved = (step.get("pixel_count"), step.get("selected_line_count"))
                elif stage == "scenarios":
                    valid_s = validate_m1_scenario_sweep_artifact(target)
                    expected = (valid_s.scenario_count, valid_s.status_counts)
                    saved = (step.get("scenario_count"), step.get("status_counts"))
                    if valid_s.status_counts.get("success") != valid_s.scenario_count:
                        raise ValueError("detector source completed scenarios contain failures")
                elif stage == "backend":
                    valid_b = validate_m1_joint_backend_audit(target)
                    expected = (valid_b.row_count, valid_b.within_tolerance_count)
                    saved = (step.get("row_count"), step.get("within_tolerance_count"))
                    if valid_b.within_tolerance_count != valid_b.row_count:
                        raise ValueError("detector source completed backend exceeds CPU tolerance")
                elif stage == "background":
                    valid_g = validate_m1_background_ablation(target)
                    expected = (valid_g.row_count, valid_g.recovered_count,
                                valid_g.boundary_limited_count)
                    saved = (step.get("row_count"), step.get("recovered_count"),
                             step.get("boundary_limited_count"))
                else:
                    valid_c = validate_m1_source_continuum(target)
                    expected = (valid_c.row_count, valid_c.compared_count)
                    saved = (step.get("row_count"), step.get("compared_count"))
                    if valid_c.compared_count != valid_c.row_count:
                        raise ValueError("detector source completed continuum is incomplete")
                if saved != expected:
                    raise ValueError(f"detector source recipe summary differs: {branch}/{stage}")
                if index and steps[index - 1]["status"] != "completed":
                    raise ValueError("detector source completed stage follows a failed dependency")
            elif step["status"] == "failed":
                if (step.get("files") != _files(target, stage, existing=True)
                        or not step.get("error_type")
                        or (index and steps[index - 1]["status"] != "completed")):
                    raise ValueError(
                        f"detector source failed stage is inconsistent: {branch}/{stage}"
                    )
            elif step["status"] == "skipped_due_to_dependency_failure":
                if (index == 0 or steps[index - 1]["status"] == "completed"
                        or step.get("files") != []):
                    raise ValueError(
                        f"detector source skipped stage is inconsistent: {branch}/{stage}"
                    )
            else:
                raise ValueError(f"detector source stage status is invalid: {branch}/{stage}")
    expected_status: RunStatus = "completed" if all(
        step["status"] == "completed" for steps in branches.values() for step in steps
    ) else "failed"
    if payload.get("status") != expected_status:
        raise ValueError("detector source recipe status is inconsistent")
    return ValidatedM1DetectorSourceRecipeRun(
        expected_status,
        sum(step["status"] == "completed" for steps in branches.values() for step in steps),
        len(loaded.branch_labels) * len(STAGES),
        file_sha256(manifest),
    )
