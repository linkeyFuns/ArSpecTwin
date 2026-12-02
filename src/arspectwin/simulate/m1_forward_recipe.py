"""Rebuild an M1 preview and scenario sweep from hash-bound source/config files."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

import yaml
from pydantic import Field, model_validator

from arspectwin import __version__
from arspectwin.atomic import file_sha256
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_scenario_sweep import (
    load_m1_scenario_sweep_config,
    run_m1_scenario_sweep,
    validate_m1_scenario_sweep_artifact,
    write_m1_scenario_sweep,
)
from arspectwin.simulate.preview import (
    build_m1_simulation_preview,
    validate_m1_simulation_preview_artifact,
    write_m1_simulation_preview,
)

INPUT_LABELS = (
    "preview_config", "scenario_config", "atomic_snapshot",
    "line_selection", "instrument_config",
)
METHOD = "hash_bound_m1_preview_then_scenario_sweep_from_inputs"
RunStatus = Literal["completed", "failed"]


class M1ForwardRecipeInput(StrictModel):
    path: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")

    @model_validator(mode="after")
    def relative_file_path(self) -> M1ForwardRecipeInput:
        if Path(self.path).is_absolute():
            raise ValueError("M1 forward recipe input paths must be relative to the recipe")
        return self


class M1ForwardRecipeConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    recipe_id: str = Field(min_length=1)
    inputs: dict[str, M1ForwardRecipeInput]

    @model_validator(mode="after")
    def exact_inputs(self) -> M1ForwardRecipeConfig:
        if set(self.inputs) != set(INPUT_LABELS):
            raise ValueError("M1 forward recipe requires exactly five named input files")
        return self


@dataclass(frozen=True)
class LoadedM1ForwardRecipe:
    config: M1ForwardRecipeConfig
    path: Path
    file_sha256: str
    inputs: tuple[tuple[str, Path, str], ...]


@dataclass(frozen=True)
class WrittenM1ForwardRecipeRun:
    directory: Path
    manifest_path: Path
    status: RunStatus


@dataclass(frozen=True)
class ValidatedM1ForwardRecipeRun:
    status: RunStatus
    completed_step_count: int
    manifest_file_sha256: str


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _input_list(loaded: LoadedM1ForwardRecipe) -> list[dict[str, str]]:
    return [
        {"label": label, "path": str(path), "sha256": digest}
        for label, path, digest in loaded.inputs
    ]


def _assert_inputs_unchanged(loaded: LoadedM1ForwardRecipe) -> None:
    if file_sha256(loaded.path) != loaded.file_sha256:
        raise ValueError("M1 forward recipe file hash mismatch")
    for label, path, digest in loaded.inputs:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 forward recipe input hash mismatch: {label}")


def load_m1_forward_recipe(path: str | Path) -> LoadedM1ForwardRecipe:
    recipe_path = Path(path).resolve()
    payload: Any = yaml.safe_load(recipe_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("M1 forward recipe must be a YAML mapping")
    config = M1ForwardRecipeConfig.model_validate(payload)
    inputs = tuple(
        (
            label,
            (recipe_path.parent / config.inputs[label].path).resolve(),
            config.inputs[label].sha256,
        )
        for label in INPUT_LABELS
    )
    loaded = LoadedM1ForwardRecipe(config, recipe_path, file_sha256(recipe_path), inputs)
    _assert_inputs_unchanged(loaded)
    return loaded


def _files(directory: Path, names: tuple[str, ...]) -> list[dict[str, str]]:
    return [
        {"path": str(directory / name), "sha256": file_sha256(directory / name)}
        for name in names
    ]


def _existing_files(directory: Path, names: tuple[str, ...]) -> list[dict[str, str]]:
    return _files(directory, tuple(name for name in names if (directory / name).is_file()))


def _failed_step(
    name: str, error: Exception, directory: Path, names: tuple[str, ...]
) -> dict[str, Any]:
    return {
        "name": name,
        "status": "failed",
        "files": _existing_files(directory, names),
        "error_type": type(error).__name__,
        "error_message": str(error),
    }


def execute_m1_forward_recipe(
    loaded: LoadedM1ForwardRecipe, directory: str | Path
) -> WrittenM1ForwardRecipeRun:
    """Never overwrite; retain a step failure and all successfully written prior outputs."""
    _assert_inputs_unchanged(loaded)
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 forward recipe run: {root}")
    root.mkdir(parents=True, exist_ok=False)
    manifest_path = root / "m1-forward-recipe-run.manifest.json"
    input_paths = {label: path for label, path, _ in loaded.inputs}
    steps: list[dict[str, Any]] = []
    preview = None
    try:
        _assert_inputs_unchanged(loaded)
        preview = build_m1_simulation_preview(
            input_paths["preview_config"], input_paths["atomic_snapshot"],
            input_paths["line_selection"], input_paths["instrument_config"],
        )
        written_preview = write_m1_simulation_preview(preview, root / "preview")
        preview_valid = validate_m1_simulation_preview_artifact(
            written_preview.output_directory
        )
        steps.append({
            "name": "preview",
            "status": "completed",
            "files": _files(root / "preview", (
                "spectrum-preview.manifest.json", "spectrum-preview.npz",
                "spectrum-preview.png",
            )),
            "preview_id": preview_valid.preview_id,
            "pixel_count": preview_valid.pixel_count,
            "selected_line_count": preview_valid.selected_line_count,
        })
    except Exception as error:
        steps.append(_failed_step(
            "preview", error, root / "preview",
            ("spectrum-preview.manifest.json", "spectrum-preview.npz", "spectrum-preview.png"),
        ))
        steps.append({
            "name": "scenarios", "status": "skipped_due_to_preview_failure", "files": []
        })
    if preview is not None and steps[0]["status"] == "completed":
        try:
            _assert_inputs_unchanged(loaded)
            scenario_config = load_m1_scenario_sweep_config(input_paths["scenario_config"])
            sweep = run_m1_scenario_sweep(
                preview, scenario_config,
                config_file_sha256=loaded.config.inputs["scenario_config"].sha256,
            )
            _assert_inputs_unchanged(loaded)
            written_sweep = write_m1_scenario_sweep(sweep, root / "scenarios")
            sweep_valid = validate_m1_scenario_sweep_artifact(written_sweep.directory)
            steps.append({
                "name": "scenarios",
                "status": "completed",
                "files": _files(root / "scenarios", (
                    "m1-scenarios.manifest.json", "m1-scenarios.npz",
                    "m1-scenarios.png",
                )),
                "scenario_count": sweep_valid.scenario_count,
                "scenario_status_counts": sweep_valid.status_counts,
            })
        except Exception as error:
            steps.append(_failed_step(
                "scenarios", error, root / "scenarios",
                ("m1-scenarios.manifest.json", "m1-scenarios.npz", "m1-scenarios.png"),
            ))
    status: RunStatus = "completed" if all(
        step["status"] == "completed" for step in steps
    ) else "failed"
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "software_version": __version__,
        "method": METHOD,
        "recipe_id": loaded.config.recipe_id,
        "recipe_path": str(loaded.path),
        "recipe_file_sha256": loaded.file_sha256,
        "input_files": _input_list(loaded),
        "status": status,
        "steps": steps,
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1ForwardRecipeRun(root, manifest_path, status)


def validate_m1_forward_recipe_run(directory: str | Path) -> ValidatedM1ForwardRecipeRun:
    root = Path(directory).resolve()
    manifest_path = root / "m1-forward-recipe-run.manifest.json"
    payload: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method") != METHOD
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    ):
        raise ValueError("M1 forward recipe run identity is invalid")
    loaded = load_m1_forward_recipe(payload["recipe_path"])
    if (
        payload.get("recipe_id") != loaded.config.recipe_id
        or payload.get("recipe_file_sha256") != loaded.file_sha256
        or payload.get("input_files") != _input_list(loaded)
    ):
        raise ValueError("M1 forward recipe run inputs differ from saved identity")
    steps = payload.get("steps")
    if not isinstance(steps, list) or len(steps) != 2 or [
        step.get("name") for step in steps
    ] != ["preview", "scenarios"]:
        raise ValueError("M1 forward recipe run step topology is invalid")
    if steps[0].get("status") == "failed" and (
        steps[1].get("status") != "skipped_due_to_preview_failure"
    ):
        raise ValueError("M1 forward recipe failed-preview dependency is invalid")
    for index, (name, filenames) in enumerate((
        ("preview", ("spectrum-preview.manifest.json", "spectrum-preview.npz",
                     "spectrum-preview.png")),
        ("scenarios", ("m1-scenarios.manifest.json", "m1-scenarios.npz",
                       "m1-scenarios.png")),
    )):
        step = steps[index]
        if step["status"] == "completed":
            expected = _files(root / name, filenames)
            if step.get("files") != expected:
                raise ValueError(f"M1 forward recipe {name} file hashes differ")
            if name == "preview":
                valid = validate_m1_simulation_preview_artifact(root / name)
                if (
                    step.get("preview_id") != valid.preview_id
                    or step.get("pixel_count") != valid.pixel_count
                    or step.get("selected_line_count") != valid.selected_line_count
                ):
                    raise ValueError("M1 forward recipe preview summary differs")
            else:
                scenario_valid = validate_m1_scenario_sweep_artifact(root / name)
                if (
                    step.get("scenario_count") != scenario_valid.scenario_count
                    or step.get("scenario_status_counts") != scenario_valid.status_counts
                ):
                    raise ValueError("M1 forward recipe scenario summary differs")
        elif step["status"] == "failed":
            if (
                step.get("files") != _existing_files(root / name, filenames)
                or not step.get("error_type")
            ):
                raise ValueError("M1 forward recipe failed step lacks explicit status")
        elif step["status"] == "skipped_due_to_preview_failure":
            if index != 1 or steps[0]["status"] != "failed" or step.get("files") != []:
                raise ValueError("M1 forward recipe skipped-step status is inconsistent")
        else:
            raise ValueError("M1 forward recipe step status is invalid")
    expected_status = "completed" if all(
        step["status"] == "completed" for step in steps
    ) else "failed"
    if payload.get("status") != expected_status:
        raise ValueError("M1 forward recipe run status is inconsistent")
    return ValidatedM1ForwardRecipeRun(
        cast(RunStatus, expected_status),
        sum(step["status"] == "completed" for step in steps),
        file_sha256(manifest_path),
    )
