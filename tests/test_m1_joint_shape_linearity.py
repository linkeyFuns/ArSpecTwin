"""Full-CPU joint M1 perturbations against local shape Jacobians."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from test_m1_local_shape_steps import _step_sweep
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.identifiability.m1_joint_shape_linearity import (
    _relative_residual_error,
    build_m1_joint_shape_linearity,
    validate_m1_joint_shape_linearity,
    write_m1_joint_shape_linearity,
)
from arspectwin.identifiability.m1_local_shape_steps import (
    build_m1_local_shape_steps,
    write_m1_local_shape_steps,
)
from arspectwin.simulate import build_m1_simulation_preview
from arspectwin.simulate.m1_scenario_sweep import (
    M1ScenarioSpec,
    M1ScenarioSweepConfig,
    run_m1_scenario_sweep,
    write_m1_scenario_sweep,
)


def _artifacts(tmp_path: Path) -> tuple[Path, Path, Path]:
    local_sweep_dir, instrument_path = _step_sweep(tmp_path)
    local = build_m1_local_shape_steps(local_sweep_dir, instrument_path, exposure_s=0.1)
    local_dir = write_m1_local_shape_steps(local, tmp_path / "local-steps").directory
    manifest = json.loads(
        (local_sweep_dir / "m1-scenarios.manifest.json").read_text(encoding="utf-8")
    )
    paths = tuple(
        Path(next(item["path"] for item in manifest["input_files"] if item["label"] == label))
        for label in ("preview_config", "atomic_snapshot", "line_selection", "instrument_config")
    )
    preview = build_m1_simulation_preview(*paths)
    baseline = M1ScenarioSpec.model_validate(manifest["config"]["scenarios"][0])
    scenarios = [baseline]
    for fraction in (0.05, 0.1):
        for temperature_sign in (-1, 1):
            for width_sign in (-1, 1):
                scenarios.append(
                    baseline.model_copy(
                        update={
                            "scenario_id": (
                                f"joint-{fraction:g}-{temperature_sign:+d}-{width_sign:+d}"
                            ),
                            "excitation_temperature_eV": baseline.excitation_temperature_eV
                            * (1.0 + temperature_sign * fraction),
                            "intrinsic_gaussian_sigma_m": baseline.intrinsic_gaussian_sigma_m
                            * (1.0 + width_sign * fraction),
                        }
                    )
                )
    config = M1ScenarioSweepConfig.model_validate(
        {
            "schema_version": "1.0.0",
            "sweep_id": "synthetic-joint-shape-test-only",
            "grid_relative_tolerance": 1e-3,
            "scenarios": [item.model_dump() for item in scenarios],
        }
    )
    sweep = run_m1_scenario_sweep(preview, config, config_file_sha256="sha256:" + "e" * 64)
    joint_dir = write_m1_scenario_sweep(sweep, tmp_path / "joint-sweep").directory
    return local_dir, joint_dir, instrument_path


def test_relative_error_is_zero_for_exact_prediction_and_undefined_for_zero_actual() -> None:
    assert _relative_residual_error(np.array([1.0, 2.0]), np.array([1.0, 2.0])) == 0.0
    assert _relative_residual_error(np.zeros(2), np.ones(2)) is None
    with pytest.raises(ValueError, match="residual vectors"):
        _relative_residual_error(np.ones(2), np.ones(3))


def test_joint_full_forward_compares_linear_and_finite_additive_predictions(
    tmp_path: Path,
) -> None:
    local_dir, joint_dir, instrument_path = _artifacts(tmp_path)
    result = build_m1_joint_shape_linearity(local_dir, joint_dir, instrument_path)
    assert len(result.rows) == 8
    assert all(row.status == "compared" for row in result.rows)
    assert result.common_usable_pixel_count > 0
    assert result.actual_residual.shape == (8, result.pixel_centers_m.size)
    assert all(row.linear_error_fraction is not None for row in result.rows)
    assert all(row.interaction_error_fraction is not None for row in result.rows)
    written = write_m1_joint_shape_linearity(result, tmp_path / "joint-analysis")
    assert written.figure_path.is_file()
    assert validate_m1_joint_shape_linearity(written.directory).compared_count == 8
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_joint_shape_linearity(result, written.directory)
    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="arrays hash"):
        validate_m1_joint_shape_linearity(written.directory)


def test_joint_linearity_cli(tmp_path: Path) -> None:
    local_dir, joint_dir, instrument_path = _artifacts(tmp_path)
    output = tmp_path / "cli-joint"
    run = CliRunner().invoke(
        app,
        [
            "simulate",
            "analyze-m1-joint-shape",
            str(local_dir),
            str(joint_dir),
            str(instrument_path),
            str(output),
        ],
    )
    assert run.exit_code == 0, run.output
    assert "simulation assumptions only" in run.output
    assert validate_m1_joint_shape_linearity(output).row_count == 8
