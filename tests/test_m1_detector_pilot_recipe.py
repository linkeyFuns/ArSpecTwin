"""Detector pilot orchestration retains failures and checks bound inputs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.infer import m1_detector_pilot_recipe as recipe


def _inputs(tmp_path: Path) -> Path:
    sources = {}
    for label in recipe.SOURCE_LABELS:
        directory = tmp_path / label
        directory.mkdir()
        manifest = directory / "m1-source-continuum.manifest.json"
        manifest.write_text(label, encoding="utf-8")
        sources[label] = {"path": label, "manifest_sha256": file_sha256(manifest)}
    noise_config = tmp_path / "noise.yaml"
    noise_config.write_text("schema_version: '1.0.0'\n", encoding="utf-8")
    path = tmp_path / "recipe.yaml"
    path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "recipe_id": "synthetic-detector-pilot-test-only",
        "noise_config": {"path": "noise.yaml", "sha256": file_sha256(noise_config)},
        "sources": sources,
    }), encoding="utf-8")
    return path


def test_electronics_uses_4096_pixel_baseline() -> None:
    assert recipe.ELECTRONICS_LABELS == (
        "pixel_4096", "read_noise_30", "full_well_10000", "half_conversion",
    )


def test_detector_recipe_rejects_changed_source_before_creating_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(recipe, "validate_m1_source_continuum", lambda _: None)
    path = _inputs(tmp_path)
    (tmp_path / recipe.SOURCE_LABELS[0] / "m1-source-continuum.manifest.json").write_text(
        "changed", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="source manifest hash mismatch"):
        recipe.load_m1_detector_pilot_recipe(path)
    assert not (tmp_path / "run").exists()


def test_detector_recipe_records_independent_failures_and_skipped_comparisons(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(recipe, "validate_m1_source_continuum", lambda _: None)
    loaded = recipe.load_m1_detector_pilot_recipe(_inputs(tmp_path))

    def fail_noise(*args: object, **kwargs: object) -> None:
        raise ValueError("synthetic noise failure")

    monkeypatch.setattr(recipe, "run_m1_source_background_noise", fail_noise)
    written = recipe.execute_m1_detector_pilot_recipe(loaded, tmp_path / "run")
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert written.status == "failed"
    assert len(payload["steps"]) == 8
    assert all(step["status"] == "failed" for step in payload["steps"][:6])
    assert all(
        step["status"] == "skipped_due_to_dependency_failure" for step in payload["steps"][6:]
    )
    assert recipe.validate_m1_detector_pilot_recipe_run(written.directory).status == "failed"


def test_detector_recipe_rejects_tampered_run_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(recipe, "validate_m1_source_continuum", lambda _: None)
    loaded = recipe.load_m1_detector_pilot_recipe(_inputs(tmp_path))
    monkeypatch.setattr(recipe, "run_m1_source_background_noise", lambda *a, **k: None)
    written = recipe.execute_m1_detector_pilot_recipe(loaded, tmp_path / "run")
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    payload["status"] = "completed"
    written.manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="identity"):
        recipe.validate_m1_detector_pilot_recipe_run(written.directory)
