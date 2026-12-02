from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
import yaml
from test_m2_forward_replay import _config_paths, _file_inputs
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.simulate import (
    build_m2_pixel_sensitivity_atlas,
    run_m2_rate_group_ranking_from_files,
    write_m2_pixel_sensitivity_atlas,
)


def test_pixel_atlas_keeps_every_group_condition_and_pixel(tmp_path: Path) -> None:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    ranking = run_m2_rate_group_ranking_from_files(
        replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path
    )
    atlas = build_m2_pixel_sensitivity_atlas(ranking)
    assert atlas.pixel_count == 16
    assert len(atlas.rows) == 4 * 27 * 16
    assert len(atlas.summaries) == 4 * 16
    assert all(row.variant_id == "baseline" for row in atlas.rows)
    assert {summary.pixel_index for summary in atlas.summaries
            if summary.status == "complete"} == {7, 8}
    assert all(summary.comparable_count == 27 for summary in atlas.summaries
               if summary.status == "complete")
    for summary in atlas.summaries:
        if summary.status == "complete":
            whole_spectrum = next(row for row in ranking.rows
                                  if row.process_group == summary.process_group)
            assert summary.median_absolute_elasticity == pytest.approx(
                whole_spectrum.median_absolute_elasticity, rel=1e-12
            )
    assert all(row.status == "invalid_signal" for row in atlas.rows
               if row.pixel_index in {0, 15})
    assert all(row.status == "below_support_floor" for row in atlas.rows
               if row.pixel_index in {1, 2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 14})
    written = write_m2_pixel_sensitivity_atlas(atlas, tmp_path / "pixel-atlas")
    assert written.figure_path.stat().st_size > 1000
    with written.rows_csv_path.open(newline="", encoding="utf-8") as stream:
        assert len(list(csv.DictReader(stream))) == 1728
    with written.summary_csv_path.open(newline="", encoding="utf-8") as stream:
        assert len(list(csv.DictReader(stream))) == 64
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["figure_file_sha256"] == file_sha256(written.figure_path)
    assert manifest["rows_csv_file_sha256"] == file_sha256(written.rows_csv_path)
    assert manifest["summary_csv_file_sha256"] == file_sha256(written.summary_csv_path)
    assert manifest["row_status_counts"]["paired_success"] == 216
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m2_pixel_sensitivity_atlas(atlas, written.directory)


def test_pixel_atlas_retains_failed_conditions_as_blocked_pixels(tmp_path: Path) -> None:
    replay_path, original_grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    grid = yaml.safe_load(original_grid_path.read_text(encoding="utf-8"))
    grid["reduced_field_Td"] = [1.0]
    grid["electron_density_m3"] = [1.0]
    grid["total_argon_density_m3"] = [1.0]
    grid["variants"][0]["process_overrides"] = {"unknown_group": False}
    grid_path = tmp_path / "failed-grid.yaml"
    grid_path.write_text(yaml.safe_dump(grid), encoding="utf-8")
    ranking = run_m2_rate_group_ranking_from_files(
        replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path
    )
    atlas = build_m2_pixel_sensitivity_atlas(ranking)
    assert len(atlas.rows) == 4 * 16
    assert all(row.status == "blocked" and row.elasticity is None for row in atlas.rows)
    assert all(summary.status == "incomplete" for summary in atlas.summaries)
    written = write_m2_pixel_sensitivity_atlas(atlas, tmp_path / "failed-pixel-atlas")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["row_status_counts"]["blocked"] == 64


def test_pixel_atlas_cli_rejects_invalid_support_floor_before_output(tmp_path: Path) -> None:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    output = tmp_path / "blocked"
    result = CliRunner().invoke(app, [
        "simulate", "map-m2-pixel-sensitivity", str(replay_path), str(grid_path),
        str(atomic_path), str(topology_path), str(rate_path), str(instrument_path),
        str(output), "--relative-support-floor", "0",
    ])
    assert result.exit_code == 1
    assert "support floor" in result.output
    assert not output.exists()
