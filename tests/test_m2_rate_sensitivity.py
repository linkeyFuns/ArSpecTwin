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
    run_m2_forward_stress_from_files,
    run_m2_rate_sensitivity_from_files,
    write_m2_rate_sensitivity_audit,
)


def test_rate_sensitivity_retains_grid_and_switch_ablation(tmp_path: Path) -> None:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    audit = run_m2_rate_sensitivity_from_files(
        replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path,
        process_group="stepwise_4s_to_4p",
    )
    assert audit.process_ids == ("s-p",)
    assert tuple(scenario.scale_factor for scenario in audit.scenarios) == (0.9, 1.0, 1.1)
    assert audit.scenarios[0].audit.rate_scale_by_process_id == (("s-p", 0.9),)
    assert audit.scenarios[2].audit.manifest_record()["rate_scale_by_process_id"] == [
        ["s-p", 1.1]
    ]
    unscaled = run_m2_forward_stress_from_files(
        replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path
    )
    assert audit.scenarios[1].audit.records == unscaled.records
    assert all(len(scenario.audit.records) == 54 for scenario in audit.scenarios)
    assert len(audit.rows) == 54
    assert all(row.comparison_status == "paired_success" for row in audit.rows)
    baseline_rows = [row for row in audit.rows if row.variant_id == "baseline"]
    ablated_rows = [row for row in audit.rows if row.variant_id == "no_stepwise_4s_to_4p"]
    assert len(baseline_rows) == len(ablated_rows) == 27
    assert any(row.elasticity is not None and row.elasticity > 0 for row in baseline_rows)
    assert all(row.elasticity == pytest.approx(0.0, abs=1e-12) for row in ablated_rows)
    written = write_m2_rate_sensitivity_audit(audit, tmp_path / "sensitivity")
    payload = json.loads(written.report_path.read_text(encoding="utf-8"))
    assert payload["rate_snapshot_file_sha256"] == file_sha256(rate_path)
    assert payload["csv_file_sha256"] == file_sha256(written.csv_path)
    assert payload["comparison_status_counts"]["paired_success"] == 54
    unsigned = {key: value for key, value in payload.items() if key != "content_sha256"}
    canonical = json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert payload["content_sha256"] == "sha256:" + hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()
    with written.csv_path.open(newline="", encoding="utf-8") as stream:
        assert len(list(csv.DictReader(stream))) == 54
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m2_rate_sensitivity_audit(audit, written.directory)

    cli_output = tmp_path / "sensitivity-cli"
    cli = CliRunner().invoke(app, [
        "simulate", "sensitivity-m2-rate", str(replay_path), str(grid_path), str(atomic_path),
        str(topology_path), str(rate_path), str(instrument_path), "stepwise_4s_to_4p",
        str(cli_output),
    ])
    assert cli.exit_code == 0, cli.output
    assert "54 condition-variant rows" in cli.output
    assert (cli_output / "m2-rate-sensitivity.json").is_file()


def test_rate_sensitivity_preserves_failed_attempts(tmp_path: Path) -> None:
    replay_path, original_grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    grid = yaml.safe_load(original_grid_path.read_text(encoding="utf-8"))
    grid["reduced_field_Td"] = [1.0]
    grid["electron_density_m3"] = [1.0]
    grid["total_argon_density_m3"] = [1.0]
    grid["variants"].append({
        "variant_id": "invalid_switch",
        "process_overrides": {"unknown_group": False},
    })
    grid_path = tmp_path / "failure-grid.yaml"
    grid_path.write_text(yaml.safe_dump(grid), encoding="utf-8")
    audit = run_m2_rate_sensitivity_from_files(
        replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path,
        process_group="stepwise_4s_to_4p",
    )
    failed = next(row for row in audit.rows if row.variant_id == "invalid_switch")
    assert failed.comparison_status == "blocked"
    assert failed.low_status == failed.base_status == failed.high_status == "model_failed"
    assert failed.elasticity is None
    assert all(
        next(record for record in scenario.audit.records if record.variant_id == "invalid_switch")
        .reason_code == "kinetics_simulation_error"
        for scenario in audit.scenarios
    )


def test_rate_sensitivity_cli_rejects_invalid_group_without_output(tmp_path: Path) -> None:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    output = tmp_path / "blocked"
    result = CliRunner().invoke(app, [
        "simulate", "sensitivity-m2-rate", str(replay_path), str(grid_path), str(atomic_path),
        str(topology_path), str(rate_path), str(instrument_path), "missing_group", str(output),
    ])
    assert result.exit_code == 1
    assert "absent" in result.output
    assert not output.exists()
    with pytest.raises(ValueError, match="0 < low < 1 < high"):
        run_m2_rate_sensitivity_from_files(
            replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path,
            process_group="stepwise_4s_to_4p", low_factor=0.0,
        )
