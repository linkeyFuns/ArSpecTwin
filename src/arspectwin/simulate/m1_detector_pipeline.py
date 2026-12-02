"""Bind a completed six-source run to a fresh detector-pilot replay."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml

from arspectwin import __version__
from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_detector_pilot_recipe import (
    SOURCE_LABELS,
    execute_m1_detector_pilot_recipe,
    load_m1_detector_pilot_recipe,
    validate_m1_detector_pilot_recipe_run,
)
from arspectwin.infer.m1_source_background_noise import (
    load_m1_source_background_noise_config,
)
from arspectwin.simulate.m1_detector_source_recipe import (
    validate_m1_detector_source_recipe_run,
)
from arspectwin.simulate.m1_source_continuum import validate_m1_source_continuum

METHOD = "validated_six_source_run_to_generated_pilot_recipe_and_replay"
RunStatus = Literal["completed", "failed"]


@dataclass(frozen=True)
class WrittenM1DetectorPipeline:
    directory: Path
    manifest_path: Path
    recipe_path: Path
    status: RunStatus


@dataclass(frozen=True)
class ValidatedM1DetectorPipeline:
    status: RunStatus
    completed_pilot_step_count: int
    manifest_file_sha256: str


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _relative(path: Path, base: Path) -> str:
    return os.path.relpath(path, base)


def _source_manifest_path(root: Path, label: str) -> Path:
    return root / label / "source" / "m1-source-continuum.manifest.json"


def _preflight(source_root: Path, noise_config: Path) -> tuple[str, str]:
    valid = validate_m1_detector_source_recipe_run(source_root)
    if valid.status != "completed" or valid.completed_stage_count != 30:
        raise ValueError("detector pipeline requires 30 completed upstream stages")
    source_run_hash = file_sha256(source_root / "m1-detector-source-recipe-run.manifest.json")
    load_m1_source_background_noise_config(noise_config)
    noise_hash = file_sha256(noise_config)
    for label in SOURCE_LABELS:
        validate_m1_source_continuum(source_root / label / "source")
    return source_run_hash, noise_hash


def _recipe_payload(
    source_root: Path, noise_config: Path, recipe_path: Path, noise_hash: str,
) -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "recipe_id": "m1-detector-pilot-from-six-source-run-v0.1.0",
        "noise_config": {
            "path": _relative(noise_config, recipe_path.parent), "sha256": noise_hash,
        },
        "sources": {
            label: {
                "path": _relative(source_root / label / "source", recipe_path.parent),
                "manifest_sha256": file_sha256(_source_manifest_path(source_root, label)),
            }
            for label in SOURCE_LABELS
        },
    }


def execute_m1_detector_pipeline(
    source_run_directory: str | Path,
    noise_config_path: str | Path,
    output_directory: str | Path,
) -> WrittenM1DetectorPipeline:
    """Generate a bound downstream recipe; retain a failed pilot run without overwrite."""
    source_root = Path(source_run_directory).resolve()
    noise_config = Path(noise_config_path).resolve()
    output_root = Path(output_directory).resolve()
    source_hash, noise_hash = _preflight(source_root, noise_config)
    if output_root.exists():
        raise FileExistsError(f"refusing to overwrite detector pipeline: {output_root}")
    output_root.mkdir(parents=True, exist_ok=False)
    recipe_path = output_root / "pilot-recipe.yaml"
    pilot_root = output_root / "pilot"
    pilot_manifest = pilot_root / "m1-detector-pilot-recipe-run.manifest.json"
    pilot_stage: dict[str, Any]
    try:
        recipe = _recipe_payload(source_root, noise_config, recipe_path, noise_hash)
        recipe_path.write_text(
            yaml.safe_dump(recipe, sort_keys=False, allow_unicode=True),
            encoding="utf-8", newline="\n",
        )
        loaded = load_m1_detector_pilot_recipe(recipe_path)
        if file_sha256(source_root / "m1-detector-source-recipe-run.manifest.json") != source_hash:
            raise ValueError("upstream detector source run changed during handoff")
        written_pilot = execute_m1_detector_pilot_recipe(loaded, pilot_root)
        validated_pilot = validate_m1_detector_pilot_recipe_run(written_pilot.directory)
        if validated_pilot.status == "completed":
            pilot_stage = {
                "status": "completed", "completed_step_count": validated_pilot.completed_step_count,
                "pilot_manifest_sha256": file_sha256(pilot_manifest),
            }
        else:
            pilot_stage = {
                "status": "failed", "completed_step_count": validated_pilot.completed_step_count,
                "pilot_manifest_sha256": file_sha256(pilot_manifest),
                "error_type": "DownstreamPilotFailed",
                "error_message": "downstream pilot run records failed or skipped steps",
            }
    except Exception as error:
        pilot_stage = {
            "status": "failed", "completed_step_count": None,
            "pilot_manifest_sha256": file_sha256(pilot_manifest)
            if pilot_manifest.is_file() else None,
            "error_type": type(error).__name__, "error_message": str(error),
        }
    status: RunStatus = "completed" if pilot_stage["status"] == "completed" else "failed"
    payload: dict[str, Any] = {
        "schema_version": "1.0.0", "validation_status": "simulation_assumptions_only",
        "software_version": __version__, "method": METHOD,
        "source_run_path": str(source_root), "source_run_manifest_sha256": source_hash,
        "noise_config_path": str(noise_config), "noise_config_sha256": noise_hash,
        "recipe_path": str(recipe_path),
        "recipe_sha256": file_sha256(recipe_path) if recipe_path.is_file() else None,
        "pilot_directory": str(pilot_root), "pilot_stage": pilot_stage,
        "status": status,
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest = output_root / "m1-detector-pipeline.manifest.json"
    manifest.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1DetectorPipeline(output_root, manifest, recipe_path, status)


def validate_m1_detector_pipeline(directory: str | Path) -> ValidatedM1DetectorPipeline:
    root = Path(directory).resolve()
    manifest = root / "m1-detector-pipeline.manifest.json"
    payload: dict[str, Any] = json.loads(manifest.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") != "1.0.0"
            or payload.get("validation_status") != "simulation_assumptions_only"
            or payload.get("method") != METHOD
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()):
        raise ValueError("detector pipeline manifest identity is invalid")
    source_root = Path(payload["source_run_path"]).resolve()
    noise_config = Path(payload["noise_config_path"]).resolve()
    source_hash, noise_hash = _preflight(source_root, noise_config)
    if (payload.get("source_run_manifest_sha256") != source_hash
            or payload.get("noise_config_sha256") != noise_hash
            or payload.get("recipe_path") != str(root / "pilot-recipe.yaml")
            or payload.get("pilot_directory") != str(root / "pilot")):
        raise ValueError("detector pipeline input paths or hashes differ")
    recipe_path = root / "pilot-recipe.yaml"
    if recipe_path.is_file():
        if payload.get("recipe_sha256") != file_sha256(recipe_path):
            raise ValueError("detector pipeline generated recipe hash differs")
        actual: Any = yaml.safe_load(recipe_path.read_text(encoding="utf-8"))
        expected = _recipe_payload(source_root, noise_config, recipe_path, noise_hash)
        if actual != expected:
            raise ValueError("detector pipeline generated recipe sources differ")
        load_m1_detector_pilot_recipe(recipe_path)
    elif payload.get("recipe_sha256") is not None:
        raise ValueError("detector pipeline generated recipe is missing")
    pilot_stage = payload.get("pilot_stage")
    if not isinstance(pilot_stage, dict):
        raise ValueError("detector pipeline pilot stage is missing")
    pilot_manifest = root / "pilot" / "m1-detector-pilot-recipe-run.manifest.json"
    if pilot_manifest.is_file():
        if pilot_stage.get("pilot_manifest_sha256") != file_sha256(pilot_manifest):
            raise ValueError("detector pipeline pilot manifest hash differs")
        valid_pilot = validate_m1_detector_pilot_recipe_run(root / "pilot")
        if (pilot_stage.get("status") != valid_pilot.status
                or pilot_stage.get("completed_step_count") != valid_pilot.completed_step_count):
            raise ValueError("detector pipeline pilot status differs")
        completed = valid_pilot.completed_step_count
    else:
        if (pilot_stage.get("status") != "failed"
                or pilot_stage.get("pilot_manifest_sha256") is not None
                or pilot_stage.get("completed_step_count") is not None):
            raise ValueError("detector pipeline absent pilot status is inconsistent")
        completed = 0
    if pilot_stage["status"] == "failed" and not pilot_stage.get("error_type"):
        raise ValueError("detector pipeline failure lacks an explicit error")
    expected_status: RunStatus = "completed" if pilot_stage["status"] == "completed" else "failed"
    if payload.get("status") != expected_status:
        raise ValueError("detector pipeline status is inconsistent")
    return ValidatedM1DetectorPipeline(expected_status, completed, file_sha256(manifest))
