"""Noise-free full-CPU versus fast-self M1 recovery, with all starts retained."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_m1_joint_shape_linearity import _artifacts
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.infer.m1_joint_backend_audit import (
    audit_m1_joint_backend,
    write_m1_joint_backend_audit,
)
from arspectwin.infer.m1_joint_recovery_bias import (
    M1JointRecoveryBiasConfig,
    run_m1_joint_recovery_bias,
    validate_m1_joint_recovery_bias,
    write_m1_joint_recovery_bias,
)


def _fixture(tmp_path: Path) -> tuple[Path, Path]:
    _, joint_dir, _ = _artifacts(tmp_path)
    backend = audit_m1_joint_backend(joint_dir)
    backend_dir = write_m1_joint_backend_audit(backend, tmp_path / "backend").directory
    cpu = json.loads((joint_dir / "m1-scenarios.manifest.json").read_text(encoding="utf-8"))
    base = cpu["config"]["scenarios"][0]
    t = base["excitation_temperature_eV"]
    n = base["total_upper_column_density_m2"]
    w = base["intrinsic_gaussian_sigma_m"]
    payload = {
        "schema_version": "1.0.0",
        "recovery_id": "synthetic-test-only",
        "lower_bounds": [0.7 * t, 0.5 * n, 0.7 * w],
        "upper_bounds": [1.3 * t, 2.0 * n, 1.3 * w],
        "initial_points": [
            [0.85 * t, 0.8 * n, 0.85 * w],
            [1.15 * t, 1.2 * n, 1.15 * w],
        ],
        "line_window_half_width_m": 2e-9,
        "minimum_fit_pixels": 5,
        "relative_solution_tolerance_in_log_space": 0.1,
    }
    config_path = tmp_path / "recovery.yaml"
    config_path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    return backend_dir, config_path


def test_recovery_config_rejects_start_outside_bounds() -> None:
    with pytest.raises(ValueError):
        M1JointRecoveryBiasConfig.model_validate(
            {
                "schema_version": "1.0.0",
                "recovery_id": "bad",
                "lower_bounds": [1.0, 1.0, 1.0],
                "upper_bounds": [2.0, 2.0, 2.0],
                "initial_points": [[3.0, 1.5, 1.5]],
                "line_window_half_width_m": 1e-9,
                "minimum_fit_pixels": 4,
                "relative_solution_tolerance_in_log_space": 0.1,
            }
        )


def test_joint_recovery_retains_two_observations_and_all_attempts(tmp_path: Path) -> None:
    backend_dir, config_path = _fixture(tmp_path)
    result = run_m1_joint_recovery_bias(backend_dir, config_path)
    assert len(result.rows) == 9
    assert all(row.status == "recovered" for row in result.rows)
    assert len(result.attempts) == 9 * 2 * 2
    assert result.estimated_physical.shape == (9, 2, 3)
    assert np.all(np.isfinite(result.estimated_physical))
    written = write_m1_joint_recovery_bias(result, tmp_path / "recovery")
    assert validate_m1_joint_recovery_bias(written.directory).recovered_count == 9
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_joint_recovery_bias(result, written.directory)
    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="arrays hash"):
        validate_m1_joint_recovery_bias(written.directory)


def test_joint_recovery_cli(tmp_path: Path) -> None:
    backend_dir, config_path = _fixture(tmp_path)
    output = tmp_path / "cli-recovery"
    run = CliRunner().invoke(
        app,
        [
            "simulate",
            "recover-m1-joint-bias",
            str(backend_dir),
            str(config_path),
            str(output),
        ],
    )
    assert run.exit_code == 0, run.output
    assert "simulation assumptions only" in run.output
    assert validate_m1_joint_recovery_bias(output).row_count == 9


def test_joint_recovery_retains_insufficient_pixel_scenarios(tmp_path: Path) -> None:
    backend_dir, config_path = _fixture(tmp_path)
    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    payload["minimum_fit_pixels"] = 1000
    config_path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    result = run_m1_joint_recovery_bias(backend_dir, config_path)
    assert len(result.rows) == 9
    assert all(row.status == "insufficient_pixels" for row in result.rows)
    assert result.attempts == ()
    assert np.isnan(result.estimated_physical).all()
    written = write_m1_joint_recovery_bias(result, tmp_path / "insufficient")
    assert validate_m1_joint_recovery_bias(written.directory).recovered_count == 0
