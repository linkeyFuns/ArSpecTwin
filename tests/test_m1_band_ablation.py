"""Leave-one-neighborhood-out M1 shape diagnostics."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from test_m1_scenario_shape_atlas import _report
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.simulate.m1_band_ablation import (
    _profile_after_exclusion,
    build_m1_band_ablation,
    validate_m1_band_ablation,
    write_m1_band_ablation,
)
from arspectwin.simulate.m1_scenario_shape_atlas import (
    build_m1_scenario_shape_atlas,
    write_m1_scenario_shape_atlas,
)


def _atlas(tmp_path: Path) -> Path:
    report_path, scenario_dir, instrument_path = _report(tmp_path, (0.1, 0.2))
    atlas = build_m1_scenario_shape_atlas(
        report_path, scenario_dir, instrument_path, exposure_s=0.2
    )
    return write_m1_scenario_shape_atlas(atlas, tmp_path / "atlas").directory


def test_excluded_region_refits_brightness_on_remaining_pixels() -> None:
    result = _profile_after_exclusion(
        np.array([1.0, 1.0, 1.0]), np.array([2.0, 3.0, 4.0]),
        np.ones(3), np.full(3, 100.0), np.array([True, True, True]),
        np.array([0, 0, 1]), excluded_region=1,
    )
    assert result.status == "profiled"
    assert result.remaining_pixel_count == 2
    assert result.scale == pytest.approx(2.5)
    assert result.distance == pytest.approx(np.sqrt(0.5))


def test_exclusion_preserves_empty_and_zero_reference_statuses() -> None:
    args = (
        np.array([0.0, 0.0]), np.array([1.0, 2.0]), np.ones(2),
        np.full(2, 100.0), np.array([True, True]), np.array([0, 1]),
    )
    assert _profile_after_exclusion(*args, excluded_region=0).status == "reference_zero_signal"
    assert _profile_after_exclusion(*args, excluded_region=-2).status == "reference_zero_signal"
    all_one = np.array([0, 0])
    empty = _profile_after_exclusion(*args[:-1], all_one, excluded_region=0)
    assert empty.status == "no_remaining_pixels"
    assert empty.remaining_pixel_count == 0


def test_band_ablation_retains_scenarios_and_reports_refit(tmp_path: Path) -> None:
    atlas_dir = _atlas(tmp_path)
    ablation = build_m1_band_ablation(atlas_dir)
    assert len(ablation.rows) == 2 * (len(ablation.transition_ids) + 1)
    assert ablation.atlas_manifest_file_sha256.startswith("sha256:")
    alternative = [row for row in ablation.rows if row.scenario_id == ablation.scenario_ids[1]]
    assert all(row.status == "profiled" for row in alternative)
    assert all(row.remaining_pixel_count is not None for row in alternative)
    assert all(row.remaining_distance is not None for row in alternative)
    assert all(row.removed_pixel_count is not None for row in alternative)
    assert sum(row.removed_pixel_count for row in alternative) == (
        ablation.baselines[1].usable_pixel_count
    )
    assert all(row.remaining_distance <= ablation.baselines[1].distance + 1e-10
               for row in alternative)
    written = write_m1_band_ablation(ablation, tmp_path / "ablation")
    assert written.figure_path.is_file()
    assert validate_m1_band_ablation(written.directory).row_count == len(ablation.rows)
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_band_ablation(ablation, written.directory)


def test_band_ablation_rejects_changed_source_and_tampered_rows(tmp_path: Path) -> None:
    atlas_dir = _atlas(tmp_path)
    ablation = build_m1_band_ablation(atlas_dir)
    written = write_m1_band_ablation(ablation, tmp_path / "ablation")
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    payload["rows"][0]["remaining_distance"] = 123.0
    written.manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="content hash"):
        validate_m1_band_ablation(written.directory)
    payload["rows"][0]["remaining_distance"] = 0.0
    payload["rows"][len(ablation.transition_ids) + 1]["distance2_drop_fraction"] = 0.5
    payload.pop("content_sha256")
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    payload["content_sha256"] = "sha256:" + hashlib.sha256(canonical).hexdigest()
    written.manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="fraction"):
        validate_m1_band_ablation(written.directory)
    source_manifest = atlas_dir / "m1-scenario-shape.manifest.json"
    source_payload = json.loads(source_manifest.read_text(encoding="utf-8"))
    source_payload["exposure_s"] = 99.0
    source_manifest.write_text(json.dumps(source_payload), encoding="utf-8")
    with pytest.raises(ValueError, match="content hash|atlas"):
        build_m1_band_ablation(atlas_dir)


def test_band_ablation_cli(tmp_path: Path) -> None:
    atlas_dir = _atlas(tmp_path)
    output = tmp_path / "cli-ablation"
    result = CliRunner().invoke(app, [
        "simulate", "ablate-m1-bands", str(atlas_dir), str(output),
    ])
    assert result.exit_code == 0, result.output
    assert "simulation assumptions only" in result.output
    assert validate_m1_band_ablation(output).scenario_count == 2
