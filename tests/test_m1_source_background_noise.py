"""Noise ensemble paired recovery retains every synthetic draw and fit outcome."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_m1_source_background_recovery import _source
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.infer.m1_source_background_noise import (
    M1SourceBackgroundNoiseConfig,
    run_m1_source_background_noise,
    sample_m1_detector_counts,
    validate_m1_source_background_noise,
    write_m1_source_background_noise,
)
from arspectwin.instrument import load_general_spectrometer_config


def _config(
    tmp_path: Path,
    mode: str = "shot_read",
    repeats: int = 2,
    exposure_s: float | None = None,
) -> Path:
    path = tmp_path / f"noise-{mode}-{exposure_s}.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.0.0",
                "ensemble_id": "synthetic-paired-source-background-noise-test-only",
                "noise_mode": mode,
                "seed": 40812,
                "replicates_per_scenario": repeats,
                "scenario_ids": ["baseline"],
                "exposure_s": exposure_s,
            }
        ),
        encoding="utf-8",
    )
    return path


def test_detector_sampling_switches_and_reproducibility(tmp_path: Path) -> None:
    source = _source(tmp_path)
    manifest = json.loads((source / "m1-source-continuum.manifest.json").read_text())
    instrument_path = next(
        item["path"] for item in manifest["input_files"] if item["label"] == "instrument_config"
    )
    model = replace(
        load_general_spectrometer_config(instrument_path).model,
        read_noise_std_counts=3.0,
    )
    mean = np.full(model.pixel_centers_m.size, 10.25)
    off = sample_m1_detector_counts(mean, model, "off", np.random.default_rng(4))
    np.testing.assert_array_equal(off, mean)
    shot = sample_m1_detector_counts(mean, model, "shot_only", np.random.default_rng(4))
    read = sample_m1_detector_counts(mean, model, "shot_read", np.random.default_rng(4))
    step = model.full_well_counts / (2**model.adc_bits - 1)
    np.testing.assert_allclose(shot / step, np.rint(shot / step), atol=1e-12)
    assert not np.array_equal(shot, read)
    np.testing.assert_array_equal(
        read, sample_m1_detector_counts(mean, model, "shot_read", np.random.default_rng(4))
    )
    with pytest.raises(ValueError, match="non-negative"):
        sample_m1_detector_counts(np.array([-1.0]), model, "shot_read", np.random.default_rng(1))


def test_paired_noise_ensemble_retains_draws_fits_and_hashes(tmp_path: Path) -> None:
    source = _source(tmp_path)
    config = _config(tmp_path)
    result = run_m1_source_background_noise(source, config)
    assert len(result.rows) == 4
    assert len(result.attempts) == 8
    assert result.sampled_counts.shape == (1, 2, result.pixel_centers_m.size)
    assert result.estimated_physical.shape == (1, 2, 2, 3)
    assert [row.arm for row in result.rows] == [
        "source_modeled",
        "source_ignored",
        "source_modeled",
        "source_ignored",
    ]
    assert all(row.status in {"recovered", "boundary_limited"} for row in result.rows)
    assert not np.array_equal(result.sampled_counts[0, 0], result.sampled_counts[0, 1])
    repeat = run_m1_source_background_noise(source, config)
    np.testing.assert_array_equal(result.sampled_counts, repeat.sampled_counts)
    np.testing.assert_array_equal(result.estimated_physical, repeat.estimated_physical)
    written = write_m1_source_background_noise(result, tmp_path / "output")
    assert validate_m1_source_background_noise(written.directory).row_count == 4
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_source_background_noise(result, written.directory)
    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="arrays hash"):
        validate_m1_source_background_noise(written.directory)


def test_noise_off_matches_deterministic_pair(tmp_path: Path) -> None:
    from arspectwin.infer.m1_source_background_recovery import run_m1_source_background_recovery

    source = _source(tmp_path)
    result = run_m1_source_background_noise(source, _config(tmp_path, "off", 1))
    baseline = run_m1_source_background_recovery(source)
    np.testing.assert_allclose(result.estimated_physical[0, 0], baseline.estimated_physical[0])
    assert all(row.status in {"recovered", "boundary_limited"} for row in result.rows)


def test_exposure_scaling_has_baseline_ablation_and_saturation_status(tmp_path: Path) -> None:
    source = _source(tmp_path)
    manifest = json.loads((source / "m1-source-continuum.manifest.json").read_text())
    instrument_path = next(
        item["path"] for item in manifest["input_files"] if item["label"] == "instrument_config"
    )
    base_exposure_s = load_general_spectrometer_config(instrument_path).model.exposure_s
    baseline = run_m1_source_background_noise(source, _config(tmp_path, "off", 1))
    explicit = run_m1_source_background_noise(
        source, _config(tmp_path, "off", 1, base_exposure_s)
    )
    longer = run_m1_source_background_noise(
        source, _config(tmp_path, "off", 1, 2.0 * base_exposure_s)
    )
    np.testing.assert_array_equal(baseline.sampled_counts, explicit.sampled_counts)
    np.testing.assert_allclose(longer.sampled_counts, 2.0 * baseline.sampled_counts)
    saturated = run_m1_source_background_noise(source, _config(tmp_path, "off", 1, 1e6))
    assert [row.status for row in saturated.rows] == [
        "expected_saturated_fit_pixel",
        "expected_saturated_fit_pixel",
    ]
    assert np.isnan(saturated.sampled_counts).all()
    assert np.isnan(saturated.estimated_physical).all()
    written = write_m1_source_background_noise(saturated, tmp_path / "saturated-exposure")
    assert validate_m1_source_background_noise(written.directory).solved_count == 0


def test_saturated_draw_is_preserved_without_fitting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from arspectwin.infer import m1_source_background_noise as module

    source = _source(tmp_path)

    def saturated(
        mean: np.ndarray,
        model: object,
        mode: object,
        rng: object,
    ) -> np.ndarray:
        return np.full_like(mean, 1e9)

    monkeypatch.setattr(module, "sample_m1_detector_counts", saturated)
    result = run_m1_source_background_noise(source, _config(tmp_path, repeats=1))
    assert [row.status for row in result.rows] == ["saturated_fit_pixel", "saturated_fit_pixel"]
    assert result.attempts == ()
    assert np.isnan(result.estimated_physical).all()
    assert np.isfinite(result.sampled_counts).all()


def test_noise_ensemble_cli(tmp_path: Path) -> None:
    source = _source(tmp_path)
    config = _config(tmp_path, repeats=1)
    output = tmp_path / "cli-noise"
    run = CliRunner().invoke(
        app,
        [
            "simulate",
            "recover-m1-source-background-noise",
            str(source),
            str(config),
            str(output),
        ],
    )
    assert run.exit_code == 0, run.output
    assert "simulation assumptions only" in run.output
    assert validate_m1_source_background_noise(output).row_count == 2


def test_fixed_source_amplitude_reference_is_tracked_and_replayable(tmp_path: Path) -> None:
    source = _source(tmp_path)
    config = _config(tmp_path, repeats=1)
    ordinary = run_m1_source_background_noise(source, config)
    controlled = run_m1_source_background_noise(
        source, config, source_amplitude_reference_directory=source
    )
    np.testing.assert_array_equal(ordinary.sampled_counts, controlled.sampled_counts)
    assert {label for label, _, _ in controlled.input_files} >= {
        "amplitude_reference_manifest",
        "amplitude_reference_arrays",
    }
    written = write_m1_source_background_noise(controlled, tmp_path / "controlled")
    assert validate_m1_source_background_noise(written.directory).row_count == 2
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["source_amplitude_policy"] == "fixed_reference_source_radiance"
    output = tmp_path / "controlled-cli"
    run = CliRunner().invoke(
        app,
        [
            "simulate",
            "recover-m1-source-background-noise",
            str(source),
            str(config),
            str(output),
            "--amplitude-reference",
            str(source),
        ],
    )
    assert run.exit_code == 0, run.output
    assert validate_m1_source_background_noise(output).row_count == 2


def test_noise_config_rejects_duplicate_scenarios_and_excessive_ensemble() -> None:
    valid = {
        "schema_version": "1.0.0",
        "ensemble_id": "test",
        "noise_mode": "shot_only",
        "seed": 1,
        "replicates_per_scenario": 2,
        "scenario_ids": ["a"],
    }
    with pytest.raises(ValueError):
        M1SourceBackgroundNoiseConfig.model_validate({**valid, "scenario_ids": ["a", "a"]})
    with pytest.raises(ValueError):
        M1SourceBackgroundNoiseConfig.model_validate({**valid, "replicates_per_scenario": 10001})
