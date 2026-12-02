"""Width reporting from a completed detector pipeline keeps two truth sources explicit."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.infer import m1_width_pipeline_handoff as handoff


def _inputs(tmp_path: Path) -> tuple[Path, Path]:
    pipeline = tmp_path / "pipeline"
    pipeline.mkdir()
    source_run = tmp_path / "source-run"
    for label in ("baseline_2048", "pixel_8192"):
        (source_run / label / "source").mkdir(parents=True)
    (pipeline / "m1-detector-pipeline.manifest.json").write_text(
        json.dumps({"source_run_path": str(source_run)}), encoding="utf-8"
    )
    truths = {}
    for label, expected_fwhm_m in (("ilsf_0p09", 0.09e-9), ("ilsf_0p11", 0.11e-9)):
        root = tmp_path / label
        root.mkdir()
        manifest = root / "m1-source-continuum.manifest.json"
        manifest.write_text(label, encoding="utf-8")
        truths[label] = {
            "path": label,
            "manifest_sha256": file_sha256(manifest),
            "expected_ilsf_fwhm_m": expected_fwhm_m,
        }
    config = tmp_path / "truths.yaml"
    config.write_text(yaml.safe_dump({
        "schema_version": "1.0.0", "truth_set_id": "synthetic-width-test-only",
        "figure_scenario_id": "reference-assumption", "truths": truths,
    }), encoding="utf-8")
    return pipeline, config


def _mock_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        handoff, "validate_m1_detector_pipeline",
        lambda _: SimpleNamespace(status="completed", completed_pilot_step_count=8),
    )
    monkeypatch.setattr(handoff, "validate_m1_source_continuum", lambda _: None)
    monkeypatch.setattr(handoff, "_source_ilsf_fwhm_m", lambda root: (
        0.09e-9 if Path(root).name == "ilsf_0p09" else 0.11e-9
    ))


def test_handoff_rejects_changed_truth_before_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipeline, config = _inputs(tmp_path)
    _mock_checks(monkeypatch)
    (tmp_path / "ilsf_0p09" / "m1-source-continuum.manifest.json").write_text(
        "changed", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="truth manifest hash mismatch"):
        handoff.execute_m1_width_pipeline_handoff(pipeline, config, tmp_path / "run")
    assert not (tmp_path / "run").exists()


def test_handoff_retains_width_failure_and_skips_figures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipeline, config = _inputs(tmp_path)
    _mock_checks(monkeypatch)

    def fail_width(*args: object, **kwargs: object) -> None:
        raise ValueError("synthetic mismatch")

    monkeypatch.setattr(handoff, "build_m1_width_ablation_report", fail_width)
    written = handoff.execute_m1_width_pipeline_handoff(pipeline, config, tmp_path / "run")
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert written.status == "failed"
    assert payload["steps"][0]["status"] == "failed"
    assert payload["steps"][0]["error_type"] == "ValueError"
    assert payload["steps"][1]["status"] == "skipped_due_to_width_failure"
    assert handoff.validate_m1_width_pipeline_handoff(written.directory).status == "failed"
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        handoff.execute_m1_width_pipeline_handoff(pipeline, config, written.directory)
