"""A source-hash-bound M1 recipe rebuilds forward artifacts without prior reports."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from test_m1_scenario_sweep import _config
from test_simulation_preview import _inputs
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.simulate import m1_forward_recipe as module
from arspectwin.simulate.m1_forward_recipe import (
    execute_m1_forward_recipe,
    load_m1_forward_recipe,
    validate_m1_forward_recipe_run,
)


def _recipe(tmp_path: Path) -> tuple[Path, tuple[Path, ...]]:
    preview_config, atomic, selection, instrument = _inputs(tmp_path)
    scenario_config = tmp_path / "synthetic-scenarios.yaml"
    scenario_config.write_text(
        yaml.safe_dump(_config().model_dump(mode="json")), encoding="utf-8"
    )
    files = {
        "preview_config": preview_config,
        "scenario_config": scenario_config,
        "atomic_snapshot": atomic,
        "line_selection": selection,
        "instrument_config": instrument,
    }
    recipe_path = tmp_path / "synthetic-recipe.yaml"
    recipe_path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "recipe_id": "synthetic-forward-recipe-test-only",
        "inputs": {
            label: {"path": path.name, "sha256": file_sha256(path)}
            for label, path in files.items()
        },
    }), encoding="utf-8")
    return recipe_path, tuple(files.values())


def test_forward_recipe_rebuilds_two_artifacts_and_replays(tmp_path: Path) -> None:
    recipe_path, _ = _recipe(tmp_path)
    loaded = load_m1_forward_recipe(recipe_path)
    written = execute_m1_forward_recipe(loaded, tmp_path / "run")
    assert written.status == "completed"
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert [step["status"] for step in payload["steps"]] == ["completed", "completed"]
    assert payload["steps"][1]["scenario_status_counts"]["success"] == 2
    assert validate_m1_forward_recipe_run(written.directory).status == "completed"
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        execute_m1_forward_recipe(loaded, written.directory)
    payload["steps"][1]["status"] = "failed"
    written.manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="identity"):
        validate_m1_forward_recipe_run(written.directory)


def test_recipe_rejects_stale_source_before_output(tmp_path: Path) -> None:
    recipe_path, files = _recipe(tmp_path)
    files[2].write_text("changed synthetic test bytes\n", encoding="utf-8")
    with pytest.raises(ValueError, match="input hash mismatch"):
        load_m1_forward_recipe(recipe_path)
    assert not (tmp_path / "run").exists()


def test_recipe_preserves_failed_second_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    recipe_path, _ = _recipe(tmp_path)
    loaded = load_m1_forward_recipe(recipe_path)

    def fail_scenarios(*args: object, **kwargs: object) -> None:
        raise ValueError("synthetic test-only scenario failure")

    monkeypatch.setattr(module, "run_m1_scenario_sweep", fail_scenarios)
    written = execute_m1_forward_recipe(loaded, tmp_path / "failed-run")
    assert written.status == "failed"
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert [step["status"] for step in payload["steps"]] == ["completed", "failed"]
    assert payload["steps"][1]["error_type"] == "ValueError"
    assert "synthetic test-only" in payload["steps"][1]["error_message"]
    assert validate_m1_forward_recipe_run(written.directory).status == "failed"


def test_forward_recipe_cli_uses_source_files_not_prior_reports(tmp_path: Path) -> None:
    recipe_path, _ = _recipe(tmp_path)
    output = tmp_path / "cli-run"
    result = CliRunner().invoke(
        app, ["simulate", "run-m1-forward-recipe", str(recipe_path), str(output)]
    )
    assert result.exit_code == 0, result.output
    assert "completed steps: 2" in result.output
    assert validate_m1_forward_recipe_run(output).status == "completed"
