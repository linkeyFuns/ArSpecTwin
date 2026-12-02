"""Saved-feature display tests; all inputs are algebraic software fixtures."""

import json

import pytest
from test_m1_local_line_dataset import _source

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_local_line_report as report
from arspectwin.datasets import m1_local_lines as local


def test_report_crops_visible_native_pixels_and_preserves_frozen_sources(tmp_path, monkeypatch):
    config, _ = _source(tmp_path, monkeypatch)
    root = local.export_local_lines(config, tmp_path / "local")
    before = file_sha256(root / local.MANIFEST)
    monkeypatch.setattr(
        local, "build_local_line_dataset", lambda *a: pytest.fail("report reprojected")
    )
    out = report.write_local_line_report(root, tmp_path / "report")
    p = json.loads((out / report.MANIFEST).read_text("utf-8"))
    assert p["sample_count"] == 20
    assert p["new_feature_projection_count"] == p["new_training_fit_count"] == 0
    assert all(x["display_pixel_count"] < x["native_pixel_count"] for x in p["profiles"])
    assert all(x["maximum_common_local_abs_correlation"] > 0 for x in p["profiles"])
    assert file_sha256(root / local.MANIFEST) == before
    with pytest.raises(FileExistsError):
        report.write_local_line_report(root, out)
    with pytest.raises(ValueError, match="overlap"):
        report.write_local_line_report(root, root / "unsafe")


def test_report_refuses_mutated_feature_files(tmp_path, monkeypatch):
    config, _ = _source(tmp_path, monkeypatch)
    root = local.export_local_lines(config, tmp_path / "local")
    (root / local.ARRAYS).write_bytes(b"software-only corruption")
    with pytest.raises(ValueError, match="hash|inventory"):
        report.write_local_line_report(root, tmp_path / "report")
    assert not (tmp_path / "report").exists()
