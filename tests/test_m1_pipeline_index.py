"""Pipeline-aware index topology; fixtures are software-only, not physical data."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from arspectwin.atomic import file_sha256
from arspectwin.simulate import m1_pipeline_index as module


def _chain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    source = tmp_path / "source"
    pipeline = tmp_path / "pipeline"
    width = tmp_path / "width"
    truth = tmp_path / "truth"
    for root in (source, pipeline, width, truth):
        root.mkdir()
    source_manifest = source / "m1-detector-source-recipe-run.manifest.json"
    source_manifest.write_text("{}\n", encoding="utf-8")
    truth_manifest = truth / "m1-detector-source-recipe-run.manifest.json"
    truth_manifest.write_text("{}\n", encoding="utf-8")
    pipeline_manifest = pipeline / "m1-detector-pipeline.manifest.json"
    pipeline_manifest.write_text(json.dumps({
        "source_run_path": str(source),
        "source_run_manifest_sha256": file_sha256(source_manifest),
        "pilot_directory": str(pipeline / "pilot"),
        "status": "completed",
    }), encoding="utf-8")
    width_manifest = width / "m1-width-pipeline-handoff.manifest.json"
    width_manifest.write_text(json.dumps({
        "detector_pipeline_path": str(pipeline),
        "detector_pipeline_manifest_sha256": file_sha256(pipeline_manifest),
        "source_run_path": str(source),
        "nominal_source_path": str(source / "pixel_8192" / "source"),
        "amplitude_reference_path": str(source / "baseline_2048" / "source"),
        "truth_sources": [
            {"label": label, "path": str(truth / label / "source"),
             "manifest_sha256": "sha256:" + char * 64}
            for label, char in (("ilsf_0p09", "a"), ("ilsf_0p11", "b"))
        ],
        "status": "completed",
    }), encoding="utf-8")
    monkeypatch.setattr(module, "validate_m1_detector_pipeline", lambda _: SimpleNamespace(
        status="completed", completed_pilot_step_count=8))
    monkeypatch.setattr(module, "validate_m1_width_pipeline_handoff", lambda _: SimpleNamespace(
        status="completed", completed_step_count=2))
    monkeypatch.setattr(module, "validate_m1_detector_source_recipe_run", lambda _: SimpleNamespace(
        status="completed", completed_stage_count=10))
    monkeypatch.setattr(module, "file_sha256", lambda path: (
        "sha256:" + "a" * 64 if "ilsf_0p09" in str(path) else
        "sha256:" + "b" * 64 if "ilsf_0p11" in str(path) else
        file_sha256(path)
    ))
    return pipeline, width, truth


def test_pipeline_index_resolves_only_bound_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipeline, width, truth = _chain(tmp_path, monkeypatch)
    paths = module.resolve_m1_pipeline_index_sources(pipeline, width, truth)
    source = tmp_path / "source"
    assert paths == (
        source / "pixel_8192" / "preview",
        pipeline / "pilot" / "pixel_comparison",
        pipeline / "pilot" / "electronics_comparison",
        width / "width_report",
        width / "figures",
    )


def test_pipeline_index_rejects_mixed_truth_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipeline, width, _ = _chain(tmp_path, monkeypatch)
    alien = tmp_path / "alien"
    alien.mkdir()
    (alien / "m1-detector-source-recipe-run.manifest.json").write_text("{}\n")
    with pytest.raises(ValueError, match="truth source paths"):
        module.resolve_m1_pipeline_index_sources(pipeline, width, alien)


def test_pipeline_index_rejects_rewired_width_pipeline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipeline, width, truth = _chain(tmp_path, monkeypatch)
    path = width / "m1-width-pipeline-handoff.manifest.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["detector_pipeline_path"] = str(tmp_path / "old-pipeline")
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="detector pipeline"):
        module.resolve_m1_pipeline_index_sources(pipeline, width, truth)
