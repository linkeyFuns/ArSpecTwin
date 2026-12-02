"""Switchable detector-count background with modeled/ignored M1 recovery arms."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_m1_joint_shape_linearity import _artifacts
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.infer.m1_background_ablation import (
    M1BackgroundAblationConfig,
    _background_shape,
    run_m1_background_ablation,
    validate_m1_background_ablation,
    write_m1_background_ablation,
)
from arspectwin.infer.m1_joint_backend_audit import (
    audit_m1_joint_backend,
    write_m1_joint_backend_audit,
)


def _inputs(tmp_path: Path, *, enabled: bool = True) -> tuple[Path, Path]:
    _, joint_dir, _ = _artifacts(tmp_path)
    backend = audit_m1_joint_backend(joint_dir)
    backend_dir = write_m1_joint_backend_audit(backend, tmp_path / "backend").directory
    manifest = json.loads((joint_dir / "m1-scenarios.manifest.json").read_text(encoding="utf-8"))
    base = manifest["config"]["scenarios"][0]
    t, n, w = (
        base["excitation_temperature_eV"],
        base["total_upper_column_density_m2"],
        base["intrinsic_gaussian_sigma_m"],
    )
    config = {
        "schema_version": "1.0.0",
        "ablation_id": "synthetic-test-only",
        "background_enabled": enabled,
        "background_peak_fraction": 0.01,
        "background_slope_fraction": 0.2,
        "background_amplitude_lower_peak_fraction": 1e-5,
        "background_amplitude_upper_peak_fraction": 0.2,
        "lower_bounds": [0.7 * t, 0.5 * n, 0.7 * w],
        "upper_bounds": [1.3 * t, 2 * n, 1.3 * w],
        "initial_points": [[0.85 * t, 0.8 * n, 0.85 * w], [1.15 * t, 1.2 * n, 1.15 * w]],
        "initial_background_amplitude_multipliers": [0.5, 2.0],
        "line_window_half_width_m": 2e-9,
        "minimum_fit_pixels": 5,
        "relative_solution_tolerance_in_log_space": 0.1,
    }
    path = tmp_path / "background.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return backend_dir, path


def test_background_shape_is_positive_normalized_and_switchable() -> None:
    pixel = np.array([1.0, 2.0, 3.0])
    np.testing.assert_allclose(_background_shape(pixel, 0.2), [0.8, 1.0, 1.2])
    with pytest.raises(ValueError, match="background"):
        _background_shape(pixel, 1.1)
    with pytest.raises(ValueError):
        M1BackgroundAblationConfig.model_validate(
            {
                "schema_version": "1.0.0",
                "ablation_id": "invalid",
                "background_enabled": True,
                "background_peak_fraction": 0.0,
                "background_slope_fraction": 0.2,
                "background_amplitude_lower_peak_fraction": 1e-5,
                "background_amplitude_upper_peak_fraction": 0.2,
                "lower_bounds": [1.0, 1.0, 1.0],
                "upper_bounds": [2.0, 2.0, 2.0],
                "initial_points": [[1.5, 1.5, 1.5]],
                "initial_background_amplitude_multipliers": [1.0],
                "line_window_half_width_m": 1e-9,
                "minimum_fit_pixels": 5,
                "relative_solution_tolerance_in_log_space": 0.1,
            }
        )


def test_background_ablation_keeps_all_three_arms(tmp_path: Path) -> None:
    backend_dir, config_path = _inputs(tmp_path)
    result = run_m1_background_ablation(backend_dir, config_path)
    assert len(result.rows) == 27
    assert {row.arm for row in result.rows} == {"off_reference", "on_modeled", "on_ignored"}
    assert all(row.status in {"recovered", "boundary_limited"} for row in result.rows)
    assert all(row.status == "recovered" for row in result.rows if row.arm == "on_modeled")
    by_arm = {
        arm: [row for row in result.rows if row.arm == arm]
        for arm in ("off_reference", "on_modeled", "on_ignored")
    }
    assert all(
        ignored.chi_square is not None
        and modeled.chi_square is not None
        and ignored.chi_square > modeled.chi_square
        for ignored, modeled in zip(by_arm["on_ignored"], by_arm["on_modeled"], strict=True)
    )
    assert len(result.attempts) == 27 * 2
    assert result.estimated_physical.shape == (9, 3, 3)
    written = write_m1_background_ablation(result, tmp_path / "ablation")
    assert validate_m1_background_ablation(written.directory).recovered_count == 27
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_background_ablation(result, written.directory)
    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="arrays hash"):
        validate_m1_background_ablation(written.directory)


def test_background_switch_disables_both_on_arms(tmp_path: Path) -> None:
    backend_dir, config_path = _inputs(tmp_path, enabled=False)
    result = run_m1_background_ablation(backend_dir, config_path)
    assert [row.status for row in result.rows].count("disabled") == 18
    assert [row.status for row in result.rows].count("recovered") == 9
    assert len(result.attempts) == 9 * 2
    assert np.isnan(result.estimated_physical[:, 1:]).all()


def test_background_ablation_cli(tmp_path: Path) -> None:
    backend_dir, config_path = _inputs(tmp_path)
    output = tmp_path / "cli-background"
    run = CliRunner().invoke(
        app,
        [
            "simulate",
            "ablate-m1-background",
            str(backend_dir),
            str(config_path),
            str(output),
        ],
    )
    assert run.exit_code == 0, run.output
    assert "simulation assumptions only" in run.output
    assert validate_m1_background_ablation(output).row_count == 27
