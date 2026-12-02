"""Six-branch upstream source recipe keeps hashes and failed stages explicit."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.simulate import m1_detector_source_recipe as recipe


def _config(tmp_path: Path, *, width_truths: bool = False) -> Path:
    names = {
        "atomic_snapshot": "atomic.yaml",
        "line_selection": "lines.yaml",
        "scenario_config": "scenarios.yaml",
        "background_config": "background.yaml",
        "preview_config": "preview.yaml",
        "instrument_config": "instrument.yaml",
    }
    files = {}
    for label, name in names.items():
        path = tmp_path / name
        path.write_text(f"synthetic {label}\n", encoding="utf-8")
        files[label] = {"path": name, "sha256": file_sha256(path)}
    path = tmp_path / "source-recipe.yaml"
    path.write_text(yaml.safe_dump({
        "schema_version": "1.1.0" if width_truths else "1.0.0",
        "recipe_id": "synthetic-six-source-test-only",
        "common": {name: files[name] for name in recipe.COMMON_LABELS},
        "branches": {
            label: {
                "preview_config": files["preview_config"],
                "instrument_config": files["instrument_config"],
            }
            for label in (
                recipe.WIDTH_TRUTH_BRANCH_LABELS if width_truths else recipe.BRANCH_LABELS
            )
        },
    }), encoding="utf-8")
    return path


def test_source_recipe_rejects_stale_input_before_output(tmp_path: Path) -> None:
    path = _config(tmp_path)
    (tmp_path / "atomic.yaml").write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="input hash mismatch"):
        recipe.load_m1_detector_source_recipe(path)
    assert not (tmp_path / "run").exists()


def test_source_recipe_retains_all_failed_branch_stages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    loaded = recipe.load_m1_detector_source_recipe(_config(tmp_path))

    def fail_preview(*args: object, **kwargs: object) -> None:
        raise ValueError("synthetic preview failure")

    monkeypatch.setattr(recipe, "build_m1_simulation_preview", fail_preview)
    written = recipe.execute_m1_detector_source_recipe(loaded, tmp_path / "run")
    assert written.status == "failed"
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert len(payload["branches"]) == 6
    for steps in payload["branches"].values():
        assert [step["status"] for step in steps] == [
            "failed", "skipped_due_to_dependency_failure",
            "skipped_due_to_dependency_failure", "skipped_due_to_dependency_failure",
            "skipped_due_to_dependency_failure",
        ]
        assert "synthetic preview failure" in steps[0]["error_message"]
    assert recipe.validate_m1_detector_source_recipe_run(written.directory).status == "failed"
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        recipe.execute_m1_detector_source_recipe(loaded, written.directory)


def test_source_recipe_rejects_tampered_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    loaded = recipe.load_m1_detector_source_recipe(_config(tmp_path))
    monkeypatch.setattr(recipe, "build_m1_simulation_preview", lambda *a: None)
    written = recipe.execute_m1_detector_source_recipe(loaded, tmp_path / "run")
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    payload["status"] = "completed"
    written.manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="identity"):
        recipe.validate_m1_detector_source_recipe_run(written.directory)


def test_two_width_truth_branches_preserve_stage_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    loaded = recipe.load_m1_detector_source_recipe(_config(tmp_path, width_truths=True))

    def fail_preview(*args: object, **kwargs: object) -> None:
        raise ValueError("synthetic two-truth preview failure")

    monkeypatch.setattr(recipe, "build_m1_simulation_preview", fail_preview)
    written = recipe.execute_m1_detector_source_recipe(loaded, tmp_path / "truth-run")
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert set(payload["branches"]) == set(recipe.WIDTH_TRUTH_BRANCH_LABELS)
    assert payload["schema_version"] == "1.1.0"
    for steps in payload["branches"].values():
        assert [step["status"] for step in steps] == [
            "failed", "skipped_due_to_dependency_failure",
            "skipped_due_to_dependency_failure", "skipped_due_to_dependency_failure",
            "skipped_due_to_dependency_failure",
        ]
    valid = recipe.validate_m1_detector_source_recipe_run(written.directory)
    assert valid.status == "failed"
    assert valid.stage_count == 10
