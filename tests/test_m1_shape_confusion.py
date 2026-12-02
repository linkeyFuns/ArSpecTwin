"""Common-mask, common-weight M1 finite-scenario shape geometry."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_m1_scenario_sweep import _config
from test_simulation_preview import _inputs
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.simulate import build_m1_simulation_preview
from arspectwin.simulate.m1_scenario_noise_exposure import (
    compare_m1_scenario_noise_exposures,
    write_m1_scenario_noise_exposure_report,
)
from arspectwin.simulate.m1_scenario_sweep import (
    run_m1_scenario_sweep,
    write_m1_scenario_sweep,
)
from arspectwin.simulate.m1_shape_confusion import (
    _shape_cosine,
    compare_m1_scenario_shape_confusion,
    validate_m1_shape_confusion,
    write_m1_shape_confusion,
)


def _inputs_for_confusion(tmp_path: Path) -> tuple[Path, Path, Path]:
    paths = _inputs(tmp_path)
    atomic_path, selection_path = paths[1], paths[2]
    atomic = yaml.safe_load(atomic_path.read_text(encoding="utf-8"))
    second_level = dict(atomic["levels"][1])
    second_level.update(level_id="upper-second", display_name="upper second", energy_eV=3.0)
    atomic["levels"].append(second_level)
    second_line = dict(atomic["transitions"][0])
    second_line.update(
        transition_id="synthetic-668-line-test-only", upper_level_id="upper-second",
        wavelength_nm=668.0, observed_wavelength_nm=668.0,
    )
    atomic["transitions"].append(second_line)
    atomic_path.write_text(yaml.safe_dump(atomic, sort_keys=False), encoding="utf-8")
    selection = yaml.safe_load(selection_path.read_text(encoding="utf-8"))
    second_selection = dict(selection["lines"][0])
    second_selection["observed_wavelength_nm"] = 668.0
    selection["lines"].append(second_selection)
    selection_path.write_text(yaml.safe_dump(selection, sort_keys=False), encoding="utf-8")
    preview = build_m1_simulation_preview(*paths)
    baseline = _config().scenarios[0]
    hotter = baseline.model_copy(update={
        "scenario_id": "hotter", "excitation_temperature_eV": 1.5,
    })
    broader = baseline.model_copy(update={
        "scenario_id": "broader", "intrinsic_gaussian_sigma_m": 0.5e-9,
    })
    config = _config().model_copy(update={"scenarios": (baseline, hotter, broader)})
    sweep = run_m1_scenario_sweep(
        preview, config, config_file_sha256="sha256:" + "f" * 64
    )
    scenario_dir = write_m1_scenario_sweep(sweep, tmp_path / "scenarios").directory
    instrument_path = paths[3]
    report = compare_m1_scenario_noise_exposures(
        scenario_dir, instrument_path, exposures_s=(0.1, 0.2)
    )
    noise_path = write_m1_scenario_noise_exposure_report(report, tmp_path / "noise.json")
    return noise_path, scenario_dir, instrument_path


def test_shape_cosine_distinguishes_parallel_orthogonal_and_zero() -> None:
    assert _shape_cosine(np.array([1.0, -1.0]), np.array([2.0, -2.0])) == pytest.approx(1.0)
    assert _shape_cosine(np.array([1.0, 0.0]), np.array([0.0, 1.0])) == pytest.approx(0.0)
    assert _shape_cosine(np.array([1.0, -1.0]), np.array([-2.0, 2.0])) == pytest.approx(-1.0)
    with pytest.raises(ValueError, match="zero shape residual"):
        _shape_cosine(np.zeros(2), np.array([1.0, 0.0]))


def test_confusion_uses_common_pixels_and_retains_complete_artifact(tmp_path: Path) -> None:
    sources = _inputs_for_confusion(tmp_path)
    report = compare_m1_scenario_shape_confusion(*sources, "hotter", "broader")
    assert len(report.rows) == 2
    assert all(row.status == "compared" for row in report.rows)
    assert report.common_mask.shape == (2, report.pixel_centers_m.size)
    assert report.standardized_residual.shape == (2, 2, report.pixel_centers_m.size)
    assert all(-1.0 <= row.signed_cosine <= 1.0 for row in report.rows)
    excluded = ~report.common_mask[:, None, :].repeat(2, axis=1)
    assert np.isnan(report.standardized_residual[excluded]).all()
    written = write_m1_shape_confusion(report, tmp_path / "confusion")
    assert written.figure_path.is_file()
    assert validate_m1_shape_confusion(written.directory).compared_count == 2
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_shape_confusion(report, written.directory)
    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="arrays hash"):
        validate_m1_shape_confusion(written.directory)


def test_confusion_rejects_identity_and_source_mismatch(tmp_path: Path) -> None:
    noise_path, scenario_dir, instrument_path = _inputs_for_confusion(tmp_path)
    with pytest.raises(ValueError, match="distinct"):
        compare_m1_scenario_shape_confusion(
            noise_path, scenario_dir, instrument_path, "hotter", "hotter"
        )
    payload = json.loads(noise_path.read_text(encoding="utf-8"))
    payload["instrument_config_file_sha256"] = "sha256:" + "0" * 64
    noise_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="content hash"):
        compare_m1_scenario_shape_confusion(
            noise_path, scenario_dir, instrument_path, "hotter", "broader"
        )


def test_one_line_temperature_change_remains_explicit_zero_shape(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    preview = build_m1_simulation_preview(*paths)
    baseline = _config().scenarios[0]
    hotter = baseline.model_copy(update={
        "scenario_id": "hotter", "excitation_temperature_eV": 1.5,
    })
    broader = baseline.model_copy(update={
        "scenario_id": "broader", "intrinsic_gaussian_sigma_m": 0.5e-9,
    })
    config = _config().model_copy(update={"scenarios": (baseline, hotter, broader)})
    sweep = run_m1_scenario_sweep(
        preview, config, config_file_sha256="sha256:" + "f" * 64
    )
    scenario_dir = write_m1_scenario_sweep(sweep, tmp_path / "one-line").directory
    report = compare_m1_scenario_noise_exposures(
        scenario_dir, paths[3], exposures_s=(0.2,)
    )
    report_path = write_m1_scenario_noise_exposure_report(report, tmp_path / "noise.json")
    confusion = compare_m1_scenario_shape_confusion(
        report_path, scenario_dir, paths[3], "hotter", "broader"
    )
    assert confusion.rows[0].status == "zero_shape_residual"
    assert confusion.rows[0].signed_cosine is None
    written = write_m1_shape_confusion(confusion, tmp_path / "one-line-confusion")
    assert validate_m1_shape_confusion(written.directory).compared_count == 0


def test_confusion_cli(tmp_path: Path) -> None:
    noise_path, scenario_dir, instrument_path = _inputs_for_confusion(tmp_path)
    output = tmp_path / "cli-confusion"
    result = CliRunner().invoke(app, [
        "simulate", "compare-m1-shape-confusion", str(noise_path), str(scenario_dir),
        str(instrument_path), str(output), "hotter", "broader",
    ])
    assert result.exit_code == 0, result.output
    assert "simulation assumptions only" in result.output
    assert validate_m1_shape_confusion(output).exposure_count == 2
