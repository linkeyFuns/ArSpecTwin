"""Paired M1 recovery using source-propagated and detector-template backgrounds."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from test_m1_source_continuum import _artifact
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.infer.m1_source_background_recovery import (
    run_m1_source_background_recovery,
    validate_m1_source_background_recovery,
    write_m1_source_background_recovery,
)
from arspectwin.simulate.m1_source_continuum import (
    build_m1_source_continuum,
    write_m1_source_continuum,
)


def _source(tmp_path: Path, *, enabled: bool = True) -> Path:
    background_dir = _artifact(tmp_path, enabled=enabled)
    source = build_m1_source_continuum(background_dir)
    return write_m1_source_continuum(source, tmp_path / "source").directory


def test_source_background_recovery_compares_two_fitting_arms(tmp_path: Path) -> None:
    source_dir = _source(tmp_path)
    result = run_m1_source_background_recovery(source_dir)
    assert len(result.rows) == 18
    assert {row.arm for row in result.rows} == {"source_modeled", "source_ignored"}
    assert all(row.status in {"recovered", "boundary_limited"} for row in result.rows)
    assert all(row.status == "recovered" for row in result.rows if row.arm == "source_modeled")
    assert len(result.attempts) == 18 * 2
    assert result.estimated_physical.shape == (9, 2, 3)
    assert np.all(np.isfinite(result.estimated_physical))
    for modeled, ignored in zip(result.rows[::2], result.rows[1::2], strict=True):
        assert modeled.chi_square is not None
        assert ignored.chi_square is not None
        assert modeled.chi_square < ignored.chi_square
        assert modeled.shift_from_detector_template is not None
        assert ignored.shift_from_detector_template is not None
    written = write_m1_source_background_recovery(result, tmp_path / "recovery")
    assert validate_m1_source_background_recovery(written.directory).solved_count == 18
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_source_background_recovery(result, written.directory)
    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="arrays hash"):
        validate_m1_source_background_recovery(written.directory)


def test_source_background_switch_off_retains_disabled_rows(tmp_path: Path) -> None:
    source_dir = _source(tmp_path, enabled=False)
    result = run_m1_source_background_recovery(source_dir)
    assert len(result.rows) == 18
    assert all(row.status == "disabled" for row in result.rows)
    assert result.attempts == ()
    assert np.isnan(result.estimated_physical).all()
    written = write_m1_source_background_recovery(result, tmp_path / "disabled")
    assert validate_m1_source_background_recovery(written.directory).solved_count == 0


def test_source_background_recovery_cli(tmp_path: Path) -> None:
    source_dir = _source(tmp_path)
    output = tmp_path / "cli-recovery"
    run = CliRunner().invoke(
        app,
        [
            "simulate",
            "recover-m1-source-background",
            str(source_dir),
            str(output),
        ],
    )
    assert run.exit_code == 0, run.output
    assert "simulation assumptions only" in run.output
    assert validate_m1_source_background_recovery(output).row_count == 18
