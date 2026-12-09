"""Operating-sweep contracts and numerical laws; no fabricated atomic data."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from arspectwin.instrument import build_generic_silicon_oes_model, simulate_general_spectrometer
from arspectwin.simulate import m1_operating_sweep as operating
from arspectwin.simulate.m1_operating_sweep import (
    M1OperatingScenario,
    M1OperatingSweepConfig,
    run_m1_operating_sweep,
    validate_m1_operating_sweep,
    write_m1_operating_sweep,
)


def _model():
    return build_generic_silicon_oes_model(
        wavelength_min_m=550e-9,
        wavelength_max_m=560e-9,
        pixel_count=8,
        ilsf_fwhm_m=0.1e-9,
        exposure_s=0.1,
        dark_rate_counts_s=2.0,
        read_noise_std_counts=3.0,
        full_well_counts=100.0,
        conversion_counts_m2_sr_per_joule=1e8,
    )


def _config(scenarios=None, noise=True):
    return M1OperatingSweepConfig(
        schema_version="1.0.0",
        sweep_id="software-fixture",
        source_demo_directory=Path("fixture"),
        source_case_id="control",
        random_seed=73030,
        noisy_replicates=2 if noise else 0,
        grid_relative_tolerance=1e-3,
        plot_wavelength_bounds_m=(550e-9, 560e-9),
        focus_wavelength_bounds_m=(552e-9, 558e-9),
        scenarios=scenarios or (M1OperatingScenario(scenario_id="reference", group="reference"),),
    )


def test_config_requires_identity_reference_and_unique_ids():
    with pytest.raises(ValueError, match="reference"):
        _config(
            (
                M1OperatingScenario(
                    scenario_id="changed", group="temperature", temperature_factor=2.0
                ),
            )
        )
    with pytest.raises(ValueError, match="unique"):
        _config((M1OperatingScenario(scenario_id="same", group="reference"),) * 2)
    with pytest.raises(ValueError):
        M1OperatingScenario(scenario_id="bad", group="width", width_factor=float("nan"))


def test_new_samples_are_seed_reproducible_and_noise_off_is_exact():
    config = _config()

    def evaluate(physical, model):
        return np.full(8, 10.0), np.full(8, 10.0)

    first = run_m1_operating_sweep(config, [1.0, 1.0, 1e-11, 1.0, 0.0, 0.0], _model(), evaluate)
    again = run_m1_operating_sweep(config, [1.0, 1.0, 1e-11, 1.0, 0.0, 0.0], _model(), evaluate)
    assert np.array_equal(first.arrays["sampled_counts"], again.arrays["sampled_counts"])
    assert np.array_equal(first.arrays["sampled_counts"][0], first.arrays["cpu_expected_counts"][0])
    assert not np.array_equal(first.arrays["sampled_counts"][1], first.arrays["sampled_counts"][2])
    assert first.payload["new_optimizer_attempt_count"] == 0
    off = run_m1_operating_sweep(
        _config(noise=False), [1.0, 1.0, 1e-11, 1.0, 0.0, 0.0], _model(), evaluate
    )
    assert off.arrays["sampled_counts"].shape == (1, 8)


def test_failures_qc_and_saturation_keep_all_declared_slots():
    config = _config(
        tuple(
            M1OperatingScenario(scenario_id=name, group=group, **values)
            for name, group, values in [
                ("reference", "reference", {}),
                ("failure", "temperature", dict(temperature_factor=2.0)),
                ("gridfail", "width", dict(width_factor=2.0)),
                ("saturated", "exposure", dict(exposure_factor=20.0)),
            ]
        )
    )

    def evaluate(physical, model):
        if physical[0] > 1.5:
            raise ValueError("software-only injected failure")
        fine = np.full(8, 10.0 * model.exposure_s / 0.1)
        return fine * (1.1 if physical[2] > 1.5e-11 else 1.0), fine

    result = run_m1_operating_sweep(config, [1.0, 1.0, 1e-11, 1.0, 0.0, 0.0], _model(), evaluate)
    assert [r["status"] for r in result.payload["case_records"]] == [
        "ready",
        "model_failed",
        "grid_qc_failed",
        "saturation_limited",
    ]
    assert len(result.payload["sample_records"]) == 12
    assert np.isnan(result.arrays["sampled_counts"][3:9]).all()
    assert result.arrays["saturated_mask"][9:].all()
    assert (result.arrays["sampled_counts"][10:] <= 100.0).all()
    assert not result.arrays["usable_mask"][9:].any()


def test_cpu_exposure_scales_signal_and_dark_but_density_does_not_scale_background():
    model = _model()
    grid = np.linspace(550e-9, 560e-9, 1001)
    # Smooth algebraic source functions, not atomic or calibration data.
    line = np.exp(-0.5 * ((grid - 555e-9) / 0.2e-9) ** 2)
    background = np.full(grid.size, 0.2)

    def cpu(source, current):
        return simulate_general_spectrometer(
            grid, source, current, rng=None, wavelength_medium=current.wavelength_medium
        ).expected_linear_counts

    first = cpu(line + background, model)
    np.testing.assert_allclose(
        cpu(line + background, replace(model, exposure_s=0.3)), 3 * first, rtol=1e-12, atol=1e-12
    )
    dark = model.dark_rate_counts_s * model.exposure_s
    background_signal = cpu(background, model) - dark
    np.testing.assert_allclose(
        cpu(2 * line + background, model) - dark - background_signal,
        2 * (first - dark - background_signal),
        rtol=1e-12,
        atol=1e-12,
    )


def test_written_bundle_retains_inventory_and_detects_mutation(tmp_path):
    result = run_m1_operating_sweep(
        _config(),
        [1.0, 1.0, 1e-11, 1.0, 0.0, 0.0],
        _model(),
        lambda physical, model: (np.full(8, 10.0), np.full(8, 10.0)),
    )
    root = write_m1_operating_sweep(result, tmp_path / "bundle")
    validate_m1_operating_sweep(root)
    assert (root / "index.zh.html").exists() and (root / "index.en.html").exists()
    with pytest.raises(ValueError, match="exists"):
        write_m1_operating_sweep(result, root)
    (root / "scenario-summary.csv").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        validate_m1_operating_sweep(root)


def test_weight_failure_preserves_nan_sample_slot(tmp_path, monkeypatch):
    def fail_weights(*args):
        raise ValueError("software-only weight failure")

    monkeypatch.setattr(operating, "detector_count_standard_deviation_counts", fail_weights)
    result = run_m1_operating_sweep(
        _config(),
        [1.0, 1.0, 1e-11, 1.0, 0.0, 0.0],
        _model(),
        lambda physical, model: (np.full(8, 10.0), np.full(8, 10.0)),
    )
    assert all(row["status"] == "sample_failed" for row in result.payload["sample_records"])
    assert np.isnan(result.arrays["sampled_counts"]).all()
    root = write_m1_operating_sweep(result, tmp_path / "failed-weights")
    validate_m1_operating_sweep(root)


def test_configuration_overflow_is_rejected_before_generation():
    config = _config(
        (
            M1OperatingScenario(scenario_id="reference", group="reference"),
            M1OperatingScenario(
                scenario_id="overflow", group="column_density", column_density_factor=1e308
            ),
        )
    )
    with pytest.raises(ValueError, match="overflow"):
        run_m1_operating_sweep(
            config,
            [1.0, 1e10, 1e-11, 1.0, 0.0, 0.0],
            _model(),
            lambda physical, model: (np.full(8, 10.0), np.full(8, 10.0)),
        )
