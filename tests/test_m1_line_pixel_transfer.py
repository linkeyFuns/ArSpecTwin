from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_simulation_preview import _inputs
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.simulate import (
    build_m1_line_pixel_transfer,
    build_m1_simulation_preview,
    write_m1_line_pixel_transfer,
)


def _two_line_inputs(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    paths = _inputs(tmp_path)
    _, atomic_path, selection_path, _ = paths
    atomic = yaml.safe_load(atomic_path.read_text(encoding="utf-8"))
    lower = dict(atomic["levels"][0])
    lower.update(level_id="lower-two", display_name="synthetic lower two", energy_eV=2.141)
    upper = dict(atomic["levels"][1])
    upper.update(level_id="upper-two", display_name="synthetic upper two", energy_eV=4.0)
    atomic["levels"].extend((lower, upper))
    transition = dict(atomic["transitions"][0])
    transition.update(
        transition_id="synthetic-667-line-test-only", upper_level_id="upper-two",
        lower_level_id="lower-two", wavelength_nm=667.0, observed_wavelength_nm=667.0,
    )
    atomic["transitions"].append(transition)
    atomic_path.write_text(yaml.safe_dump(atomic, sort_keys=False), encoding="utf-8")
    selection = yaml.safe_load(selection_path.read_text(encoding="utf-8"))
    selection["lines"].append({
        "observed_wavelength_nm": 667.0,
        "role": "synthetic_software_test",
        "rationale": "test-only second upper-level response",
    })
    selection_path.write_text(yaml.safe_dump(selection, sort_keys=False), encoding="utf-8")
    return paths


def test_line_transfer_reconstructs_single_line_and_writes_outputs(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    preview = build_m1_simulation_preview(*paths)
    transfer = build_m1_line_pixel_transfer(preview)
    assert transfer.response_counts_per_W_m2_sr.shape == (30, 1)
    assert transfer.line_signal_counts.shape == (30, 1)
    assert transfer.reconstruction_relative_l1 < 1e-10
    assert np.allclose(transfer.line_signal_counts[:, 0], transfer.nominal_signal_counts)
    assert transfer.pixel_status_counts["no_signal"] > 0
    assert transfer.pixel_status_counts["invalid_signal"] == 0
    assert all(abs(row.excitation_temperature_elasticity) < 1e-12 for row in transfer.pixel_rows
               if row.status == "supported" and row.excitation_temperature_elasticity is not None)
    written = write_m1_line_pixel_transfer(transfer, tmp_path / "transfer")
    with written.pixel_csv_path.open(newline="", encoding="utf-8") as stream:
        assert len(list(csv.DictReader(stream))) == 30
    assert written.figure_path.stat().st_size > 1000
    with np.load(written.arrays_path) as arrays:
        assert arrays["line_signal_counts"].shape == (30, 1)
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["atomic_snapshot_file_sha256"] == file_sha256(paths[1])
    assert manifest["arrays_file_sha256"] == file_sha256(written.arrays_path)
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_line_pixel_transfer(transfer, written.directory)


def test_two_upper_levels_produce_distinct_temperature_pixel_responses(tmp_path: Path) -> None:
    preview = build_m1_simulation_preview(*_two_line_inputs(tmp_path))
    transfer = build_m1_line_pixel_transfer(preview)
    assert transfer.response_counts_per_W_m2_sr.shape == (30, 2)
    assert transfer.reconstruction_relative_l1 < 1e-10
    assert np.allclose(
        np.sum(transfer.line_signal_counts, axis=1), transfer.nominal_signal_counts,
        rtol=1e-10, atol=1e-12,
    )
    near_660 = min(transfer.pixel_rows, key=lambda row: abs(row.pixel_center_wavelength_m - 660e-9))
    near_667 = min(transfer.pixel_rows, key=lambda row: abs(row.pixel_center_wavelength_m - 667e-9))
    assert near_660.status == near_667.status == "supported"
    assert near_660.excitation_temperature_elasticity is not None
    assert near_667.excitation_temperature_elasticity is not None
    assert abs(
        near_660.excitation_temperature_elasticity
        - near_667.excitation_temperature_elasticity
    ) > 0.1
    assert near_660.dominant_transition_id != near_667.dominant_transition_id


def test_line_transfer_cli_rejects_invalid_temperature_factors_early(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    output = tmp_path / "blocked"
    result = CliRunner().invoke(app, [
        "simulate", "decompose-m1-lines", *(str(path) for path in paths), str(output),
        "--low-factor", "0",
    ])
    assert result.exit_code == 1
    assert "temperature factors" in result.output
    assert not output.exists()
