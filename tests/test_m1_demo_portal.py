"""Portal/log assembly tests use text fixtures or existing source-bound artifacts."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.simulate.m1_demo_portal import (
    build_execution_logs,
    run_demo_portal,
    validate_demo_portal,
)

REPO = Path(__file__).resolve().parents[1]
PREDICTIONS = REPO / "reports/pre_experiment_ar_i_m1_saved_prediction_v0.1.0"
JOINT = REPO / "reports/pre_experiment_ar_i_m1_joint_design_v0.1.1"


pytestmark = pytest.mark.local_reports


def test_logs_reverse_record_order_keep_links_and_do_not_invent_dates(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    progress = docs / "progress.md"
    progress.write_text(
        "# Progress\n\n## New step / 新步骤\n\nLoaded saved models.\n\n"
        "加载保存模型。[中文](new.zh.md) / [English](new.en.md)\n\n"
        "## Old step / 旧步骤\n\nBuilt observation arrays.\n\n"
        "构建观测数组。[中文](old.zh.md) / [English](old.en.md)\n\n"
        "## Awaiting real research inputs\n\nNot completed.\n",
        encoding="utf-8",
    )
    for stem in ("new", "old", "additional"):
        for lang in ("zh", "en"):
            (docs / f"{stem}.{lang}.md").write_text(f"# {stem} {lang}\n", encoding="utf-8")
    logs, records = build_execution_logs(progress, docs, docs)
    assert logs["zh"].index("旧步骤") < logs["zh"].index("新步骤")
    assert logs["en"].index("Old step") < logs["en"].index("New step")
    assert "additional.zh.md" in logs["zh"] and "additional.en.md" in logs["en"]
    assert "Not completed" not in logs["en"] and "2026-" not in logs["zh"]
    assert "新步骤" in logs["zh"] and "Loaded saved models" in logs["en"]
    assert len(records) == 7


def test_log_missing_translation_is_explicit(tmp_path):
    (tmp_path / "progress.md").write_text("# Empty progress\n", encoding="utf-8")
    (tmp_path / "only.zh.md").write_text("# 仅中文\n", encoding="utf-8")
    logs, _ = build_execution_logs(tmp_path / "progress.md", tmp_path, tmp_path)
    assert "translation missing" in logs["en"]
    assert "only.zh.md" in logs["en"]


def test_portal_no_overwrite_before_config_read(tmp_path):
    result = CliRunner().invoke(
        app, ["simulate", "build-m1-demo-portal", str(tmp_path), "missing.yaml"]
    )
    assert result.exit_code == 1 and "exists" in result.output


def test_actual_portal_preserves_sources_and_detects_rehashed_html(tmp_path):
    if not PREDICTIONS.exists() or not JOINT.exists():
        pytest.skip("local source-bound artifacts are not distributed")
    config = {
        "schema_version": "1.0.0",
        "portal_id": "local-portal",
        "saved_predictions_directory": str(PREDICTIONS),
        "joint_simulation_directory": str(JOINT),
        "progress_path": str(REPO / "docs/progress.md"),
        "documents_directory": str(REPO / "docs"),
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    prior_hash = file_sha256(PREDICTIONS / "saved-predictions.manifest.json")
    root = run_demo_portal(path, tmp_path / "portal")
    p = json.loads((root / "demo-portal.manifest.json").read_text(encoding="utf-8"))
    assert (
        p["new_training_fit_count"]
        == p["new_physical_simulation_count"]
        == p["new_noise_draw_count"]
        == 0
    )
    assert p["sample_count"] == 132 and p["model_count"] == 3
    assert p["model_status_counts"]["pixel_ridge"]["excluded_source"] == 33
    assert file_sha256(root / "assets/operating-detail.png") == file_sha256(
        JOINT / "operating-detail.png"
    )
    assert prior_hash == file_sha256(PREDICTIONS / "saved-predictions.manifest.json")
    assert "assets/operating-detail.png" in (root / "index.zh.html").read_text(encoding="utf-8")
    validate_demo_portal(root)
    target = root / "index.zh.html"
    target.write_text(target.read_text(encoding="utf-8").replace("132", "999", 1), encoding="utf-8")
    p["output_hashes"]["index.zh.html"] = file_sha256(target)
    (root / "demo-portal.manifest.json").write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="replay mismatch"):
        validate_demo_portal(root)
