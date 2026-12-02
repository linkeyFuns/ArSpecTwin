"""Scenario-only M1 spectrum comparisons; all atomic values are synthetic test fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_simulation_preview import _inputs
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.simulate import build_m1_simulation_preview
from arspectwin.simulate.m1_scenario_sweep import (
    M1ScenarioSpec,
    M1ScenarioSweepConfig,
    run_m1_scenario_sweep,
    validate_m1_scenario_sweep_artifact,
    write_m1_scenario_sweep,
)


def _config() -> M1ScenarioSweepConfig:
    return M1ScenarioSweepConfig(
        schema_version="1.0.0",
        sweep_id="synthetic-m1-scenario-sweep",
        grid_relative_tolerance=1e-3,
        scenarios=(
            M1ScenarioSpec(
                scenario_id="baseline",
                excitation_temperature_eV=1.0,
                total_upper_column_density_m2=1e7,
                intrinsic_gaussian_sigma_m=0.05e-9,
                intrinsic_lorentz_hwhm_m=0.0,
            ),
            M1ScenarioSpec(
                scenario_id="double-column",
                excitation_temperature_eV=1.0,
                total_upper_column_density_m2=2e7,
                intrinsic_gaussian_sigma_m=0.05e-9,
                intrinsic_lorentz_hwhm_m=0.0,
            ),
        ),
    )


def test_scenario_sweep_replays_full_forward_and_retains_artifact(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    preview = build_m1_simulation_preview(*paths)
    config = _config()
    sweep = run_m1_scenario_sweep(preview, config, config_file_sha256="sha256:" + "f" * 64)

    assert [row.status for row in sweep.rows] == ["success", "success"]
    assert all(row.grid_relative_l1 is not None for row in sweep.rows)
    assert all(row.grid_max_pixel_over_peak is not None for row in sweep.rows)
    baseline_difference = np.sum(np.abs(
        sweep.expected_linear_counts[0] - preview.detector.expected_linear_counts
    )) / np.sum(preview.detector.expected_linear_counts)
    assert baseline_difference < config.grid_relative_tolerance
    assert np.allclose(sweep.expected_linear_counts[1], 2 * sweep.expected_linear_counts[0])
    assert np.allclose(sweep.line_radiance_W_m2_sr[1], 2 * sweep.line_radiance_W_m2_sr[0])
    baseline_signal = sweep.expected_linear_counts[0] - sweep.dark_counts_per_pixel
    np.testing.assert_allclose(sweep.delta_signal_counts[0], 0.0, atol=1e-12)
    np.testing.assert_allclose(sweep.delta_signal_counts[1], baseline_signal, rtol=1e-12)
    assert sweep.rows[1].comparison_status == "compared"
    assert sweep.rows[1].relative_l1_difference == pytest.approx(1.0)
    assert sweep.rows[1].shape_total_variation == pytest.approx(0.0, abs=1e-12)

    written = write_m1_scenario_sweep(sweep, tmp_path / "scenario-output")
    assert written.figure_path.is_file()
    assert written.arrays_path.is_file()
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "simulation_assumptions_only"
    assert manifest["schema_version"] == "1.1.0"
    assert manifest["comparison_reference_scenario_id"] == "baseline"
    assert manifest["scenario_status_counts"] == {"success": 2, "qc_failed": 0, "model_failed": 0}
    assert validate_m1_scenario_sweep_artifact(written.directory).scenario_count == 2
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_scenario_sweep(sweep, written.directory)
    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="arrays hash"):
        validate_m1_scenario_sweep_artifact(written.directory)


def test_intrinsic_width_scenario_redistributes_pixels_without_changing_line_radiance(
    tmp_path: Path,
) -> None:
    preview = build_m1_simulation_preview(*_inputs(tmp_path))
    baseline = _config().scenarios[0]
    broad = baseline.model_copy(update={
        "scenario_id": "broader-line",
        "intrinsic_gaussian_sigma_m": 0.5e-9,
    })
    config = _config().model_copy(update={"scenarios": (baseline, broad)})
    sweep = run_m1_scenario_sweep(preview, config, config_file_sha256="sha256:" + "f" * 64)

    assert [row.status for row in sweep.rows] == ["success", "success"]
    assert np.allclose(sweep.line_radiance_W_m2_sr[0], sweep.line_radiance_W_m2_sr[1])
    assert not np.allclose(sweep.expected_linear_counts[0], sweep.expected_linear_counts[1])
    assert sweep.rows[1].shape_total_variation is not None
    assert sweep.rows[1].shape_total_variation > 0.0


def test_scenario_sweep_cli_and_failure_retention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _inputs(tmp_path)
    config_path = tmp_path / "scenario-config.yaml"
    config_path.write_text(
        yaml.safe_dump(_config().model_dump(mode="json"), sort_keys=False), encoding="utf-8"
    )
    output = tmp_path / "cli-output"
    result = CliRunner().invoke(app, [
        "simulate", "compare-m1-scenarios", str(config_path), *(str(path) for path in paths),
        str(output),
    ])
    assert result.exit_code == 0, result.output
    assert "simulation assumptions only" in result.output
    assert validate_m1_scenario_sweep_artifact(output).scenario_count == 2

    from arspectwin.simulate import m1_scenario_sweep as module

    original = module.atomic_m1_spectrum
    calls = 0

    def fail_second_scenario(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        if calls > 2:
            raise ValueError("synthetic forced failure")
        return original(*args, **kwargs)

    monkeypatch.setattr(module, "atomic_m1_spectrum", fail_second_scenario)
    preview = build_m1_simulation_preview(*paths)
    sweep = run_m1_scenario_sweep(
        preview, _config(), config_file_sha256="sha256:" + "f" * 64
    )
    assert [row.status for row in sweep.rows] == ["success", "model_failed"]
    assert sweep.rows[1].error_message == "synthetic forced failure"
    assert np.isnan(sweep.expected_linear_counts[1]).all()
    assert np.isnan(sweep.delta_signal_counts[1]).all()
    assert sweep.rows[1].comparison_status == "scenario_unavailable"
    failed_written = write_m1_scenario_sweep(sweep, tmp_path / "failed-scenario-output")
    failed_validated = validate_m1_scenario_sweep_artifact(failed_written.directory)
    assert failed_validated.status_counts == {"success": 1, "qc_failed": 0, "model_failed": 1}


def test_failed_reference_never_falls_back_to_another_scenario(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from arspectwin.simulate import m1_scenario_sweep as module

    preview = build_m1_simulation_preview(*_inputs(tmp_path))
    original = module.atomic_m1_spectrum
    calls = 0

    def fail_reference(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ValueError("synthetic reference failure")
        return original(*args, **kwargs)

    monkeypatch.setattr(module, "atomic_m1_spectrum", fail_reference)
    sweep = run_m1_scenario_sweep(
        preview, _config(), config_file_sha256="sha256:" + "f" * 64
    )
    assert [row.status for row in sweep.rows] == ["model_failed", "success"]
    assert sweep.rows[0].comparison_status == "scenario_unavailable"
    assert sweep.rows[1].comparison_status == "reference_unavailable"
    assert np.isnan(sweep.delta_signal_counts).all()
    written = write_m1_scenario_sweep(sweep, tmp_path / "missing-reference-output")
    assert validate_m1_scenario_sweep_artifact(written.directory).scenario_count == 2


def test_scenario_validator_rejects_incorrect_difference_after_rehash(tmp_path: Path) -> None:
    sweep = run_m1_scenario_sweep(
        build_m1_simulation_preview(*_inputs(tmp_path)),
        _config(), config_file_sha256="sha256:" + "f" * 64,
    )
    written = write_m1_scenario_sweep(sweep, tmp_path / "difference-output")
    with np.load(written.arrays_path, allow_pickle=False) as original:
        arrays = {name: original[name] for name in original.files}
    arrays["delta_signal_counts"][1, 0] += 1.0
    np.savez_compressed(written.arrays_path, **arrays)
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    manifest["arrays_file_sha256"] = file_sha256(written.arrays_path)
    written.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="difference array"):
        validate_m1_scenario_sweep_artifact(written.directory)
