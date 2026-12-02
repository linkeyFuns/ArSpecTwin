"""A checked handoff binds six upstream sources to one downstream pilot run."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.simulate import m1_detector_pipeline as pipeline


def _inputs(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "source-run"
    source.mkdir()
    (source / "m1-detector-source-recipe-run.manifest.json").write_text(
        "upstream test only", encoding="utf-8"
    )
    for label in pipeline.SOURCE_LABELS:
        target = source / label / "source"
        target.mkdir(parents=True)
        (target / "m1-source-continuum.manifest.json").write_text(label, encoding="utf-8")
    noise = tmp_path / "noise.yaml"
    noise.write_text("schema_version: '1.0.0'\n", encoding="utf-8")
    return source, noise


def _mock_upstream(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        pipeline, "validate_m1_detector_source_recipe_run",
        lambda _: SimpleNamespace(status="completed", completed_stage_count=30),
    )
    monkeypatch.setattr(pipeline, "load_m1_source_background_noise_config", lambda _: None)
    monkeypatch.setattr(pipeline, "validate_m1_source_continuum", lambda _: None)
    monkeypatch.setattr(pipeline, "load_m1_detector_pilot_recipe", lambda p: SimpleNamespace(
        path=Path(p), config=SimpleNamespace(recipe_id="generated-test-only"),
    ))


def test_pipeline_compiles_all_six_source_paths_and_hashes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source, noise = _inputs(tmp_path)
    _mock_upstream(monkeypatch)

    def fake_run(_loaded: object, directory: Path) -> SimpleNamespace:
        directory.mkdir()
        manifest = directory / "m1-detector-pilot-recipe-run.manifest.json"
        manifest.write_text("pilot test only", encoding="utf-8")
        return SimpleNamespace(directory=directory, manifest_path=manifest, status="completed")

    monkeypatch.setattr(pipeline, "execute_m1_detector_pilot_recipe", fake_run)
    monkeypatch.setattr(
        pipeline, "validate_m1_detector_pilot_recipe_run",
        lambda _: SimpleNamespace(status="completed", completed_step_count=8),
    )
    written = pipeline.execute_m1_detector_pipeline(source, noise, tmp_path / "handoff")
    assert written.status == "completed"
    config = yaml.safe_load((written.directory / "pilot-recipe.yaml").read_text(encoding="utf-8"))
    assert set(config["sources"]) == set(pipeline.SOURCE_LABELS)
    for label in pipeline.SOURCE_LABELS:
        target = (written.directory / config["sources"][label]["path"]).resolve()
        assert target == (source / label / "source").resolve()
        assert config["sources"][label]["manifest_sha256"] == file_sha256(
            target / "m1-source-continuum.manifest.json"
        )
    assert pipeline.validate_m1_detector_pipeline(written.directory).status == "completed"
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        pipeline.execute_m1_detector_pipeline(source, noise, written.directory)


def test_pipeline_blocks_incomplete_upstream_before_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source, noise = _inputs(tmp_path)
    monkeypatch.setattr(
        pipeline, "validate_m1_detector_source_recipe_run",
        lambda _: SimpleNamespace(status="failed", completed_stage_count=29),
    )
    with pytest.raises(ValueError, match="30 completed"):
        pipeline.execute_m1_detector_pipeline(source, noise, tmp_path / "handoff")
    assert not (tmp_path / "handoff").exists()


def test_pipeline_preserves_downstream_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source, noise = _inputs(tmp_path)
    _mock_upstream(monkeypatch)

    def fail_pilot(*args: object) -> None:
        raise ValueError("synthetic downstream failure")

    monkeypatch.setattr(pipeline, "execute_m1_detector_pilot_recipe", fail_pilot)
    written = pipeline.execute_m1_detector_pipeline(source, noise, tmp_path / "handoff")
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert written.status == "failed"
    assert payload["pilot_stage"]["error_type"] == "ValueError"
    assert "synthetic downstream failure" in payload["pilot_stage"]["error_message"]
    assert pipeline.validate_m1_detector_pipeline(written.directory).status == "failed"
