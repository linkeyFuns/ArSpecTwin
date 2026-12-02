"""Re-run fixed-radiance detector pilots from hash-bound source artifacts."""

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
from arspectwin.infer.m1_electronics_sensitivity import (
    build_m1_electronics_sensitivity,
    validate_m1_electronics_sensitivity,
    write_m1_electronics_sensitivity,
)
from arspectwin.infer.m1_pixel_sampling_comparison import (
    build_m1_pixel_sampling_comparison,
    validate_m1_pixel_sampling_comparison,
    write_m1_pixel_sampling_comparison,
)
from arspectwin.infer.m1_source_background_noise import (
    run_m1_source_background_noise,
    validate_m1_source_background_noise,
    write_m1_source_background_noise,
)
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_source_continuum import validate_m1_source_continuum

SOURCE_LABELS = (
    "baseline_2048", "pixel_4096", "pixel_8192",
    "read_noise_30", "full_well_10000", "half_conversion",
)
PIXEL_LABELS = SOURCE_LABELS[:3]
ELECTRONICS_LABELS = (SOURCE_LABELS[1], *SOURCE_LABELS[3:])
METHOD = "hash_bound_fixed_source_detector_noise_and_two_pilot_comparisons"
RunStatus = Literal["completed", "failed"]


class BoundFile(StrictModel):
    path: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")

    @model_validator(mode="after")
    def relative_path(self) -> BoundFile:
        if Path(self.path).is_absolute():
            raise ValueError("detector pilot input paths must be recipe-relative")
        return self


class BoundSource(StrictModel):
    path: str = Field(min_length=1)
    manifest_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")

    @model_validator(mode="after")
    def relative_path(self) -> BoundSource:
        if Path(self.path).is_absolute():
            raise ValueError("detector pilot source paths must be recipe-relative")
        return self


class M1DetectorPilotRecipeConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    recipe_id: str = Field(min_length=1)
    noise_config: BoundFile
    sources: dict[str, BoundSource]

    @model_validator(mode="after")
    def exact_sources(self) -> M1DetectorPilotRecipeConfig:
        if set(self.sources) != set(SOURCE_LABELS):
            raise ValueError("detector pilot recipe requires six named source artifacts")
        return self


@dataclass(frozen=True)
class LoadedM1DetectorPilotRecipe:
    config: M1DetectorPilotRecipeConfig
    path: Path
    sha256: str
    noise_config_path: Path
    sources: tuple[tuple[str, Path, str], ...]


@dataclass(frozen=True)
class WrittenM1DetectorPilotRecipeRun:
    directory: Path
    manifest_path: Path
    status: RunStatus


@dataclass(frozen=True)
class ValidatedM1DetectorPilotRecipeRun:
    status: RunStatus
    completed_step_count: int
    manifest_file_sha256: str


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _input_list(loaded: LoadedM1DetectorPilotRecipe) -> list[dict[str, str]]:
    return [{
        "label": label, "path": str(path), "manifest_sha256": digest,
    } for label, path, digest in loaded.sources]


def _assert_inputs(loaded: LoadedM1DetectorPilotRecipe) -> None:
    if file_sha256(loaded.path) != loaded.sha256:
        raise ValueError("detector pilot recipe file hash mismatch")
    if file_sha256(loaded.noise_config_path) != loaded.config.noise_config.sha256:
        raise ValueError("detector pilot noise config hash mismatch")
    for label, path, digest in loaded.sources:
        if file_sha256(path / "m1-source-continuum.manifest.json") != digest:
            raise ValueError(f"detector pilot source manifest hash mismatch: {label}")
        validate_m1_source_continuum(path)


def load_m1_detector_pilot_recipe(path: str | Path) -> LoadedM1DetectorPilotRecipe:
    recipe_path = Path(path).resolve()
    payload: Any = yaml.safe_load(recipe_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("detector pilot recipe must be a YAML mapping")
    config = M1DetectorPilotRecipeConfig.model_validate(payload)
    loaded = LoadedM1DetectorPilotRecipe(
        config, recipe_path, file_sha256(recipe_path),
        (recipe_path.parent / config.noise_config.path).resolve(),
        tuple((label, (recipe_path.parent / config.sources[label].path).resolve(),
               config.sources[label].manifest_sha256) for label in SOURCE_LABELS),
    )
    _assert_inputs(loaded)
    return loaded


def _files(
    directory: Path, names: tuple[str, ...], *, existing: bool = False,
) -> list[dict[str, str]]:
    return [{"path": str(directory / name), "sha256": file_sha256(directory / name)}
            for name in names if not existing or (directory / name).is_file()]


def _failed(name: str, error: Exception, directory: Path, names: tuple[str, ...]) -> dict[str, Any]:
    return {
        "name": name, "status": "failed", "files": _files(directory, names, existing=True),
        "error_type": type(error).__name__, "error_message": str(error),
    }


def execute_m1_detector_pilot_recipe(
    loaded: LoadedM1DetectorPilotRecipe, directory: str | Path,
) -> WrittenM1DetectorPilotRecipeRun:
    """Run each noise arm independently, then compare only complete arm sets."""
    _assert_inputs(loaded)
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite detector pilot recipe run: {root}")
    root.mkdir(parents=True, exist_ok=False)
    sources = {label: path for label, path, _ in loaded.sources}
    steps: list[dict[str, Any]] = []
    noise_names = ("m1-source-background-noise.manifest.json", "m1-source-background-noise.npz")
    for label in SOURCE_LABELS:
        target = root / label
        try:
            _assert_inputs(loaded)
            noise_result = run_m1_source_background_noise(
                sources[label], loaded.noise_config_path,
                source_amplitude_reference_directory=sources["baseline_2048"],
            )
            write_m1_source_background_noise(noise_result, target)
            valid_n = validate_m1_source_background_noise(target)
            steps.append({
                "name": label, "status": "completed", "files": _files(target, noise_names),
                "row_count": valid_n.row_count, "solved_count": valid_n.solved_count,
                "boundary_limited_count": valid_n.boundary_limited_count,
            })
        except Exception as error:
            steps.append(_failed(label, error, target, noise_names))
    for name, dependencies, filename in (
        ("pixel_comparison", PIXEL_LABELS, "m1-pixel-sampling-comparison.manifest.json"),
        ("electronics_comparison", ELECTRONICS_LABELS,
         "m1-electronics-sensitivity.manifest.json"),
    ):
        target = root / name
        if not all(next(step for step in steps if step["name"] == dep)["status"] == "completed"
                   for dep in dependencies):
            steps.append({"name": name, "status": "skipped_due_to_dependency_failure", "files": []})
            continue
        try:
            _assert_inputs(loaded)
            if name == "pixel_comparison":
                pixel_result = build_m1_pixel_sampling_comparison(
                    [root / dep for dep in dependencies]
                )
                write_m1_pixel_sampling_comparison(pixel_result, target)
                valid_p = validate_m1_pixel_sampling_comparison(target)
                summary = {"grid_count": valid_p.pixel_grid_count,
                           "pilot_pass_count": valid_p.pilot_pass_count}
            else:
                electronics_result = build_m1_electronics_sensitivity(
                    root / dependencies[0], [root / dep for dep in dependencies[1:]]
                )
                write_m1_electronics_sensitivity(electronics_result, target)
                valid_e = validate_m1_electronics_sensitivity(target)
                summary = {"variant_count": valid_e.variant_count,
                           "pilot_pass_count": valid_e.pilot_pass_count}
            steps.append({
                "name": name, "status": "completed", "files": _files(target, (filename,)),
                **summary,
            })
        except Exception as error:
            steps.append(_failed(name, error, target, (filename,)))
    status: RunStatus = "completed" if all(
        step["status"] == "completed" for step in steps
    ) else "failed"
    payload: dict[str, Any] = {
        "schema_version": "1.0.0", "validation_status": "simulation_assumptions_only",
        "software_version": __version__, "method": METHOD,
        "recipe_id": loaded.config.recipe_id, "recipe_path": str(loaded.path),
        "recipe_sha256": loaded.sha256,
        "noise_config_path": str(loaded.noise_config_path),
        "noise_config_sha256": loaded.config.noise_config.sha256,
        "sources": _input_list(loaded), "status": status, "steps": steps,
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest = root / "m1-detector-pilot-recipe-run.manifest.json"
    manifest.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1DetectorPilotRecipeRun(root, manifest, status)


def validate_m1_detector_pilot_recipe_run(
    directory: str | Path,
) -> ValidatedM1DetectorPilotRecipeRun:
    root = Path(directory).resolve()
    manifest = root / "m1-detector-pilot-recipe-run.manifest.json"
    payload: dict[str, Any] = json.loads(manifest.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") != "1.0.0"
            or payload.get("validation_status") != "simulation_assumptions_only"
            or payload.get("method") != METHOD
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()):
        raise ValueError("detector pilot recipe run identity is invalid")
    loaded = load_m1_detector_pilot_recipe(payload["recipe_path"])
    if (payload.get("recipe_id") != loaded.config.recipe_id
            or payload.get("recipe_sha256") != loaded.sha256
            or payload.get("noise_config_path") != str(loaded.noise_config_path)
            or payload.get("noise_config_sha256") != loaded.config.noise_config.sha256
            or payload.get("sources") != _input_list(loaded)):
        raise ValueError("detector pilot recipe run inputs differ from saved identity")
    steps = payload.get("steps")
    names = (*SOURCE_LABELS, "pixel_comparison", "electronics_comparison")
    if not isinstance(steps, list) or [step.get("name") for step in steps] != list(names):
        raise ValueError("detector pilot recipe step topology is invalid")
    for step in steps:
        name = step["name"]
        target = root / name
        files = (("m1-source-background-noise.manifest.json", "m1-source-background-noise.npz")
                 if name in SOURCE_LABELS else
                 ("m1-pixel-sampling-comparison.manifest.json",) if name == "pixel_comparison" else
                 ("m1-electronics-sensitivity.manifest.json",))
        if step["status"] == "completed":
            if step.get("files") != _files(target, files):
                raise ValueError(f"detector pilot recipe file hashes differ: {name}")
            if name in SOURCE_LABELS:
                valid_n = validate_m1_source_background_noise(target)
                if (step.get("row_count"), step.get("solved_count"),
                    step.get("boundary_limited_count")) != (
                    valid_n.row_count, valid_n.solved_count, valid_n.boundary_limited_count
                ):
                    raise ValueError(f"detector pilot noise summary differs: {name}")
            elif name == "pixel_comparison":
                valid_p = validate_m1_pixel_sampling_comparison(target)
                if (step.get("grid_count"), step.get("pilot_pass_count")) != (
                    valid_p.pixel_grid_count, valid_p.pilot_pass_count
                ):
                    raise ValueError("detector pilot pixel summary differs")
            else:
                valid_e = validate_m1_electronics_sensitivity(target)
                if (step.get("variant_count"), step.get("pilot_pass_count")) != (
                    valid_e.variant_count, valid_e.pilot_pass_count
                ):
                    raise ValueError("detector pilot electronics summary differs")
        elif step["status"] == "failed":
            if (step.get("files") != _files(target, files, existing=True)
                    or not step.get("error_type")):
                raise ValueError(f"detector pilot failed step lacks explicit status: {name}")
        elif step["status"] == "skipped_due_to_dependency_failure":
            deps = PIXEL_LABELS if name == "pixel_comparison" else ELECTRONICS_LABELS
            if (name in SOURCE_LABELS or step.get("files") != []
                    or all(next(x for x in steps if x["name"] == dep)["status"] == "completed"
                           for dep in deps)):
                raise ValueError(f"detector pilot skipped step is inconsistent: {name}")
        else:
            raise ValueError(f"detector pilot step status is invalid: {name}")
    expected: RunStatus = "completed" if all(
        step["status"] == "completed" for step in steps
    ) else "failed"
    if payload.get("status") != expected:
        raise ValueError("detector pilot run status is inconsistent")
    return ValidatedM1DetectorPilotRecipeRun(
        expected, sum(x["status"] == "completed" for x in steps),
        file_sha256(manifest),
    )
