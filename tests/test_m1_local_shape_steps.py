"""Central, brightness-profiled M1 shape derivatives from complete CPU scenarios."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from test_m1_scenario_sweep import _config
from test_m1_shape_confusion import _inputs_for_confusion
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.identifiability.m1_local_shape_steps import (
    _central_fractional_difference,
    build_m1_local_shape_steps,
    validate_m1_local_shape_steps,
    write_m1_local_shape_steps,
)
from arspectwin.simulate import build_m1_simulation_preview
from arspectwin.simulate.m1_scenario_sweep import (
    run_m1_scenario_sweep,
    write_m1_scenario_sweep,
)


def _step_sweep(
    tmp_path: Path, *, monkeypatch: pytest.MonkeyPatch | None = None,
) -> tuple[Path, Path]:
    _, prior_dir, instrument_path = _inputs_for_confusion(tmp_path)
    prior = json.loads((prior_dir / "m1-scenarios.manifest.json").read_text(encoding="utf-8"))
    paths = tuple(Path(next(
        item["path"] for item in prior["input_files"] if item["label"] == label
    )) for label in ("preview_config", "atomic_snapshot", "line_selection", "instrument_config"))
    preview = build_m1_simulation_preview(*paths)
    baseline = _config().scenarios[0]
    scenarios = [baseline]
    for fraction in (0.05, 0.1):
        for sign, name in ((-1.0, "minus"), (1.0, "plus")):
            scenarios.append(baseline.model_copy(update={
                "scenario_id": f"temperature-{name}-{fraction:g}",
                "excitation_temperature_eV": baseline.excitation_temperature_eV * (
                    1.0 + sign * fraction
                ),
            }))
            scenarios.append(baseline.model_copy(update={
                "scenario_id": f"width-{name}-{fraction:g}",
                "intrinsic_gaussian_sigma_m": baseline.intrinsic_gaussian_sigma_m * (
                    1.0 + sign * fraction
                ),
            }))
    config = _config().model_copy(update={"scenarios": tuple(scenarios)})
    if monkeypatch is not None:
        from arspectwin.simulate import m1_scenario_sweep as module

        original = module.atomic_m1_spectrum

        def fail_plus_ten(*args: object, **kwargs: object) -> object:
            if np.isclose(kwargs["excitation_temperature_eV"], 1.1):
                raise ValueError("synthetic one-scenario failure")
            return original(*args, **kwargs)

        monkeypatch.setattr(module, "atomic_m1_spectrum", fail_plus_ten)
    sweep = run_m1_scenario_sweep(
        preview, config, config_file_sha256="sha256:" + "f" * 64
    )
    return write_m1_scenario_sweep(sweep, tmp_path / "step-sweep").directory, instrument_path


def test_central_fractional_difference_uses_log_parameter_scale() -> None:
    derivative = _central_fractional_difference(
        np.array([1.0, 2.0]), np.array([3.0, 4.0]), 0.1
    )
    np.testing.assert_allclose(derivative, [10.0, 10.0])
    with pytest.raises(ValueError, match="fraction"):
        _central_fractional_difference(np.ones(2), np.ones(2), 0.0)


def test_local_shape_steps_produce_two_comparable_jacobians(tmp_path: Path) -> None:
    scenario_dir, instrument_path = _step_sweep(tmp_path)
    result = build_m1_local_shape_steps(scenario_dir, instrument_path, exposure_s=0.1)
    assert [row.step_fraction for row in result.rows] == pytest.approx([0.05, 0.1])
    assert [row.status for row in result.rows] == ["computed", "computed"]
    assert all(not row.brightness_saturation_limited_ids for row in result.rows)
    assert result.jacobian.shape == (2, result.pixel_centers_m.size, 2)
    assert result.common_mask.any()
    assert all(row.numerical_rank == 2 for row in result.rows)
    assert result.rows[1].relative_change_from_finer is not None
    assert result.rows[1].relative_change_from_finer >= 0.0
    written = write_m1_local_shape_steps(result, tmp_path / "local-steps")
    assert written.figure_path.is_file()
    assert validate_m1_local_shape_steps(written.directory).computed_count == 2
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_local_shape_steps(result, written.directory)
    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="arrays hash"):
        validate_m1_local_shape_steps(written.directory)


def test_local_shape_steps_cli(tmp_path: Path) -> None:
    scenario_dir, instrument_path = _step_sweep(tmp_path)
    output = tmp_path / "cli-steps"
    result = CliRunner().invoke(app, [
        "simulate", "analyze-m1-local-shape", str(scenario_dir), str(instrument_path),
        str(output), "--exposure-s", "0.1",
    ])
    assert result.exit_code == 0, result.output
    assert "simulation assumptions only" in result.output
    assert validate_m1_local_shape_steps(output).step_count == 2


def test_local_shape_steps_preserve_one_failed_variant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario_dir, instrument_path = _step_sweep(tmp_path, monkeypatch=monkeypatch)
    result = build_m1_local_shape_steps(scenario_dir, instrument_path, exposure_s=0.1)
    assert [row.status for row in result.rows] == ["computed", "scenario_unavailable"]
    assert result.rows[1].unavailable_scenario_ids == ("temperature-plus-0.1",)
    assert np.isnan(result.jacobian[1]).all()
    written = write_m1_local_shape_steps(result, tmp_path / "failed-step-report")
    assert validate_m1_local_shape_steps(written.directory).computed_count == 1
