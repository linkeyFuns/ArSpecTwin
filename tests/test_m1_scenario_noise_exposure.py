"""Assumption-only exposure/noise distances from a saved synthetic M1 scenario artifact."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from test_m1_scenario_sweep import _config
from test_simulation_preview import _inputs
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.simulate import build_m1_simulation_preview
from arspectwin.simulate.m1_scenario_noise_exposure import (
    _profile_brightness_distance,
    compare_m1_scenario_noise_exposures,
    validate_m1_scenario_noise_exposure_report,
    write_m1_scenario_noise_exposure_report,
)
from arspectwin.simulate.m1_scenario_sweep import (
    run_m1_scenario_sweep,
    write_m1_scenario_sweep,
)


def _artifact(tmp_path: Path) -> tuple[Path, Path, np.ndarray]:
    paths = _inputs(tmp_path)
    preview = build_m1_simulation_preview(*paths)
    sweep = run_m1_scenario_sweep(
        preview, _config(), config_file_sha256="sha256:" + "f" * 64
    )
    directory = write_m1_scenario_sweep(sweep, tmp_path / "scenarios").directory
    return directory, paths[3], sweep.expected_linear_counts


def test_fixed_weight_brightness_profile_separates_amplitude_and_shape() -> None:
    reference = np.array([10.0, 20.0])
    variance = np.ones(2)
    headroom = np.array([100.0, 100.0])
    scale, distance, limited = _profile_brightness_distance(
        reference, np.array([20.0, 40.0]), variance, headroom
    )
    assert scale == pytest.approx(2.0)
    assert distance == pytest.approx(0.0, abs=1e-12)
    assert not limited

    scale, distance, limited = _profile_brightness_distance(
        reference, np.array([20.0, 30.0]), variance, headroom
    )
    assert scale == pytest.approx(1.6)
    assert distance == pytest.approx(np.sqrt(20.0))
    assert not limited

    scale, distance, limited = _profile_brightness_distance(
        reference, np.array([20.0, 40.0]), variance, np.array([15.0, 100.0])
    )
    assert scale < 1.5
    assert scale == pytest.approx(1.5)
    assert distance > 0.0
    assert limited

    with pytest.raises(ValueError, match="zero reference signal"):
        _profile_brightness_distance(
            np.zeros(2), np.array([1.0, 2.0]), variance, headroom
        )


def test_exposure_distance_uses_two_independent_noise_variances_and_masks_saturation(
    tmp_path: Path,
) -> None:
    directory, instrument_path, expected = _artifact(tmp_path)
    base_s = 0.2
    high_s = base_s * 60000.0 / float(np.max(expected[1])) * 2.0
    report = compare_m1_scenario_noise_exposures(
        directory, instrument_path, exposures_s=(0.1, 0.2, high_s)
    )
    assert len(report.rows) == 6
    first, second, high = (report.rows[index] for index in (1, 3, 5))
    assert first.status == second.status == high.status == "compared"
    assert first.aggregate_standardized_distance is not None
    assert second.aggregate_standardized_distance is not None
    assert second.aggregate_standardized_distance > first.aggregate_standardized_distance
    assert high.excluded_saturated_pixel_count > 0
    assert high.usable_pixel_count < second.usable_pixel_count
    assert report.rows[0].aggregate_standardized_distance == pytest.approx(0.0)
    assert report.rows[0].profiled_brightness_scale == pytest.approx(1.0)
    assert report.rows[0].profiled_aggregate_standardized_distance == pytest.approx(0.0)
    assert second.brightness_profile_status == "profiled"
    assert second.profiled_brightness_scale == pytest.approx(2.0, rel=1e-12)
    assert second.profiled_aggregate_standardized_distance == pytest.approx(0.0, abs=1e-10)
    assert second.profiled_aggregate_standardized_distance < (
        second.aggregate_standardized_distance
    )

    quantization_step = 60000.0 / (2**16 - 1)
    scaled = expected * (0.1 / base_s)
    reference, alternative = scaled
    variance_sum = reference + alternative + 2.0 * quantization_step**2 / 12.0
    manual = float(np.sqrt(np.sum((alternative - reference) ** 2 / variance_sum)))
    assert first.aggregate_standardized_distance == pytest.approx(manual, rel=1e-12)


def test_exposure_report_is_bound_and_non_overwriting(tmp_path: Path) -> None:
    directory, instrument_path, _ = _artifact(tmp_path)
    report = compare_m1_scenario_noise_exposures(
        directory, instrument_path, exposures_s=(0.1, 0.2)
    )
    destination = tmp_path / "noise-report.json"
    write_m1_scenario_noise_exposure_report(report, destination)
    validated = validate_m1_scenario_noise_exposure_report(destination)
    assert validated.row_count == 4
    payload = json.loads(destination.read_text(encoding="utf-8"))
    assert payload["instrument_config_file_sha256"] == file_sha256(instrument_path)
    assert payload["comparison_assumption"] == "independent_frames_diagonal_count_variance"
    assert payload["schema_version"] == "1.1.0"
    assert payload["brightness_profile_assumption"] == "nonnegative_scale_fixed_noise_weights"
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_scenario_noise_exposure_report(report, destination)
    payload["rows"][1]["aggregate_standardized_distance"] = 999.0
    destination.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="content hash"):
        validate_m1_scenario_noise_exposure_report(destination)


def test_exposure_comparison_rejects_instrument_drift(tmp_path: Path) -> None:
    directory, instrument_path, _ = _artifact(tmp_path)
    instrument_path.write_text(
        instrument_path.read_text(encoding="utf-8") + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="instrument hash"):
        compare_m1_scenario_noise_exposures(
            directory, instrument_path, exposures_s=(0.1, 0.2)
        )


def test_exposure_report_refuses_source_drift_before_write(tmp_path: Path) -> None:
    directory, instrument_path, _ = _artifact(tmp_path)
    report = compare_m1_scenario_noise_exposures(
        directory, instrument_path, exposures_s=(0.1, 0.2)
    )
    manifest_path = directory / "m1-scenarios.manifest.json"
    manifest_path.write_text(
        manifest_path.read_text(encoding="utf-8") + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="input changed before write"):
        write_m1_scenario_noise_exposure_report(report, tmp_path / "changed-input.json")


def test_exposure_comparison_preserves_failed_reference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from arspectwin.simulate import m1_scenario_sweep as module

    paths = _inputs(tmp_path)
    preview = build_m1_simulation_preview(*paths)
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
    directory = write_m1_scenario_sweep(sweep, tmp_path / "failed-scenarios").directory
    report = compare_m1_scenario_noise_exposures(
        directory, paths[3], exposures_s=(0.2, 1e308)
    )
    assert [row.status for row in report.rows] == [
        "scenario_unavailable", "reference_unavailable",
        "scenario_unavailable", "reference_unavailable",
    ]
    assert all(row.aggregate_standardized_distance is None for row in report.rows)


def test_exposure_comparison_retains_overflow_rows(tmp_path: Path) -> None:
    directory, instrument_path, _ = _artifact(tmp_path)
    report = compare_m1_scenario_noise_exposures(
        directory, instrument_path, exposures_s=(0.2, 1e308)
    )
    assert [row.status for row in report.rows[2:]] == ["model_failed", "model_failed"]
    assert all(row.aggregate_standardized_distance is None for row in report.rows[2:])


def test_exposure_comparison_reads_legacy_scenario_artifact(tmp_path: Path) -> None:
    directory, instrument_path, _ = _artifact(tmp_path)
    arrays_path = directory / "m1-scenarios.npz"
    manifest_path = directory / "m1-scenarios.manifest.json"
    with np.load(arrays_path, allow_pickle=False) as original:
        arrays = {name: original[name] for name in original.files if name != "delta_signal_counts"}
    np.savez_compressed(arrays_path, **arrays)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["schema_version"] = "1.0.0"
    manifest.pop("comparison_reference_scenario_id")
    for row in manifest["scenario_rows"]:
        for field in (
            "comparison_status", "relative_l1_difference",
            "peak_absolute_difference_counts", "shape_total_variation",
        ):
            row.pop(field)
    manifest["arrays_file_sha256"] = file_sha256(arrays_path)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    report = compare_m1_scenario_noise_exposures(
        directory, instrument_path, exposures_s=(0.2,)
    )
    assert [row.status for row in report.rows] == ["compared", "compared"]


def test_exposure_comparison_cli_writes_report(tmp_path: Path) -> None:
    directory, instrument_path, _ = _artifact(tmp_path)
    output = tmp_path / "cli-noise.json"
    result = CliRunner().invoke(app, [
        "simulate", "compare-m1-scenario-noise", str(directory), str(instrument_path),
        str(output), "--exposures-s", "0.1,0.2",
    ])
    assert result.exit_code == 0, result.output
    assert "simulation assumptions only" in result.output
    assert "brightness profile statuses" in result.output
    assert validate_m1_scenario_noise_exposure_report(output).row_count == 4
    blocked = CliRunner().invoke(app, [
        "simulate", "compare-m1-scenario-noise", str(directory), str(instrument_path),
        str(output), "--exposures-s", "0.1,0.2",
    ])
    assert blocked.exit_code == 1
    assert "refusing to overwrite" in blocked.output
