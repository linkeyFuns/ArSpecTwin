from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest
import yaml
from test_m2_forward_replay import _config_paths, _file_inputs
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.simulate import (
    run_m2_rate_group_ranking_from_files,
    write_m2_rate_group_ranking,
)


def test_ranking_covers_all_groups_and_keeps_all_scenario_attempts(tmp_path: Path) -> None:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    ranking = run_m2_rate_group_ranking_from_files(
        replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path
    )
    assert len(ranking.groups) == 4
    assert {group.process_group for group in ranking.groups} == {
        "ground_to_4s", "ground_to_4p", "stepwise_4s_to_4p", "electron_relaxation"
    }
    assert all(len(group.audit.rows) == 54 for group in ranking.groups)
    assert all(sum(len(s.audit.records) for s in group.audit.scenarios) == 162
               for group in ranking.groups)
    assert [row.rank for row in ranking.rows] == [1, 2, 3, 4]
    assert all(row.ranking_status == "ranked" and row.baseline_count == 27
               and row.comparable_count == 27 for row in ranking.rows)
    scores = [row.median_absolute_elasticity for row in ranking.rows]
    assert all(score is not None for score in scores)
    assert scores == sorted(scores, reverse=True)

    written = write_m2_rate_group_ranking(ranking, tmp_path / "ranking")
    with written.csv_path.open(newline="", encoding="utf-8") as stream:
        assert len(list(csv.DictReader(stream))) == 4
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["ranking_csv_file_sha256"] == file_sha256(written.csv_path)
    unsigned = {key: value for key, value in manifest.items() if key != "content_sha256"}
    canonical = json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert manifest["content_sha256"] == "sha256:" + hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()
    assert len(manifest["group_artifacts"]) == 4
    for item in manifest["group_artifacts"]:
        assert file_sha256(written.directory / item["report_path"]) == item[
            "report_file_sha256"
        ]
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m2_rate_group_ranking(ranking, written.directory)


def test_ranking_never_scores_incomplete_baseline_conditions(tmp_path: Path) -> None:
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
    assert all(row.ranking_status == "incomplete" and row.rank is None
               and row.comparable_count == 0 and row.baseline_count == 1
               for row in ranking.rows)
    assert all(any(record.status == "model_failed" for scenario in group.audit.scenarios
                   for record in scenario.audit.records) for group in ranking.groups)
    written = write_m2_rate_group_ranking(ranking, tmp_path / "incomplete-ranking")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["ranked_group_count"] == 0
    first_report = json.loads(
        (written.directory / manifest["group_artifacts"][0]["report_path"])
        .read_text(encoding="utf-8")
    )
    assert any(record["status"] == "model_failed"
               for scenario in first_report["scenarios"]
               for record in scenario["forward_audit"]["records"])


def test_ranking_cli_rejects_missing_baseline_variant_before_output(tmp_path: Path) -> None:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    output = tmp_path / "blocked-ranking"
    result = CliRunner().invoke(app, [
        "simulate", "rank-m2-rate-groups", str(replay_path), str(grid_path), str(atomic_path),
        str(topology_path), str(rate_path), str(instrument_path), str(output),
        "--baseline-variant-id", "missing",
    ])
    assert result.exit_code == 1
    assert "baseline variant" in result.output
    assert not output.exists()
