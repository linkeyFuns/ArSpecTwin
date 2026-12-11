"""Linear exposure scaling, fixed electronics, saturation and retained comparisons."""

from dataclasses import replace

import numpy as np
import pytest
from test_m1_velocity_noise import model

from arspectwin.infer import m1_velocity_exposure_run as runner
from arspectwin.instrument import simulate_general_spectrometer
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json


def config(tmp_path, monkeypatch):
    marker = tmp_path / "software.txt"
    marker.write_text("explicit software-only fixture", encoding="utf-8")
    domains = {}
    for mode in runner.noise.MODES:
        lo, hi = [14000, 5e9, 2e-11, 15000, -0.15, -0.25], [21000, 2e10, 3.5e-11, 45000, 0.15, 0.35]
        if mode == "constant_velocity":
            lo[2], hi[2] = 6000, 12000
        domains[mode] = dict(
            mode=mode,
            lower_parameters_SI=lo,
            upper_parameters_SI=hi,
            initial_support_fractions=[0.25, 0.5, 0.75],
            boundary_coordinate_tolerance=1e-4,
            inter_start_coordinate_tolerance=0.1,
        )
    monkeypatch.setattr(
        runner,
        "parent_metadata",
        lambda *args: dict(
            source_bindings=[pin(marker)],
            domains=domains,
            task_directory=str(tmp_path / "old-task"),
            observation_directory=str(tmp_path / "closure/observations"),
            parent_closure_directory=str(tmp_path / "closure"),
            reference_exposure_s=0.1,
            cohort=dict(
                source_observation_indices=[0, 2, 4],
                seeds=[20261005, 20261006],
                replicates_per_seed=3,
            ),
            fit_wavelength_bounds_m=[650e-9, 950e-9],
            source_grid_points=360001,
            relative_l2_tolerance=1e-3,
            active_max_relative_tolerance=7e-3,
            display_pivot_wavelength_m=800e-9,
        ),
    )
    path = tmp_path / "config.yaml"
    path.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                study_id="software-exposure",
                parent_noise_directory=str(tmp_path / "noise-parent"),
                exposures_s=[0.2, 0.5, 1.0],
                noise_mode="shot_read",
                endpoint_CPU_exposure_s=0.5,
                max_nfev=120,
                max_forward_calls_per_attempt=400,
            )
        )
    )
    return path


def test_counts_scale_including_dark_but_read_noise_does_not_scale():
    m = model()
    mean = np.full(16, 40.0) + m.dark_rate_counts_s * 0.1
    scaled, sigma = runner.scale_cpu_mean_and_sigma_counts(mean, m, 0.1, 0.5)
    np.testing.assert_array_equal(scaled, mean * 5)
    np.testing.assert_allclose(sigma**2, scaled + 3**2 + 1 / 12, rtol=1e-14)
    assert not np.allclose(sigma, 5 * np.sqrt(mean + 9 + 1 / 12))
    identity, _ = runner.scale_cpu_mean_and_sigma_counts(mean, m, 0.1, 0.1)
    np.testing.assert_array_equal(identity, mean)
    assert identity is not mean


def test_scaling_matches_cpu_linear_transport_analytic_software_fixture():
    # Arbitrary flat test function, not atomic, calibration or experimental data.
    m = model()
    grid = np.linspace(650e-9, 950e-9, 1001)
    density = np.full(grid.size, 2.0)
    base = simulate_general_spectrometer(
        grid, density, m, rng=None, wavelength_medium=m.wavelength_medium
    ).expected_linear_counts
    for t in (0.2, 0.5, 1.0):
        cpu = simulate_general_spectrometer(
            grid, density, replace(m, exposure_s=t), rng=None,
            wavelength_medium=replace(m, exposure_s=t).wavelength_medium,
        ).expected_linear_counts
        scaled, _ = runner.scale_cpu_mean_and_sigma_counts(base, m, 0.1, t)
        np.testing.assert_allclose(scaled, cpu, rtol=3e-14, atol=1e-14)


@pytest.mark.parametrize(
    "source_t,target_t,curvature", [(0, 0.5, 0), (0.1, -1, 0), (0.1, np.inf, 0), (0.1, 0.5, 0.1)]
)
def test_invalid_scaling_or_nonlinearity_rejected(source_t, target_t, curvature):
    with pytest.raises(ValueError):
        runner.scale_cpu_mean_and_sigma_counts(
            np.ones(16), replace(model(), nonlinearity_curvature=curvature), source_t, target_t
        )


def test_preparation_declares_high_exposure_control_no_reference_rerun(tmp_path, monkeypatch):
    root = runner.prepare_exposure(config(tmp_path, monkeypatch), tmp_path / "out")
    spec = read_json(root / runner.INPUTS)
    assert len(spec["mean_rows"]) == 9 and len(spec["draws"]) == 54 and len(spec["slots"]) == 108
    assert sum(len(s["attempts"]) for s in spec["slots"]) == 324
    assert sum(s["endpoint_CPU_selected"] for s in spec["slots"]) == 6
    assert all(s["exposure_s"] == 0.5 for s in spec["slots"] if s["endpoint_CPU_selected"])
    assert all(d["exposure_s"] != 0.1 for d in spec["draws"])
    assert len({tuple(d["seed_sequence_entropy"]) for d in spec["draws"]}) == 54
    assert all(len(d["seed_sequence_entropy"]) == 4 for d in spec["draws"])
    assert runner.inspect_exposure(root)["noise_draws"] == 0
    request = runner.noise.recovery_request(root, spec)
    assert not {"exposures_s", "truth", "mean_rows", "seeds", "cohort"} & set(request)


@pytest.mark.parametrize(
    "update",
    [
        dict(exposures_s=[0.1, 0.5]),
        dict(exposures_s=[0.5, 0.2]),
        dict(exposures_s=[0.2, 0.2]),
        dict(exposures_s=[0, 0.5]),
        dict(endpoint_CPU_exposure_s=0.3),
        dict(resume=True),
        dict(noise_mode="invented"),
    ],
)
def test_config_rejected_before_output(tmp_path, monkeypatch, update):
    path = config(tmp_path, monkeypatch)
    path.write_bytes(canonical(read_json(path) | update))
    with pytest.raises(ValueError):
        runner.prepare_exposure(path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_once_failure_keeps_all_rows_and_starts(tmp_path, monkeypatch):
    root = runner.prepare_exposure(config(tmp_path, monkeypatch), tmp_path / "out")

    def fail(*args):
        raise RuntimeError("explicit fixture failure")

    monkeypatch.setattr(runner, "execute_exposure", fail)
    with pytest.raises(RuntimeError):
        runner.run_exposure(root)
    result = read_json(root / runner.RESULT)
    assert runner.inspect_exposure(root)["status"] == "failed"
    assert all(
        r["status"] == "study_failed"
        for r in result["mean_rows"] + result["draws"] + result["slots"]
    )
    assert all(a["status"] == "study_failed" for s in result["slots"] for a in s["attempts"])
    with pytest.raises(ValueError, match="once"):
        runner.run_exposure(root)


def test_reference_summary_is_reused_and_empty_exposure_retains_denominators():
    empty = {
        "points": [
            dict(
                point_index=0,
                declared_draws=6,
                constant_velocity=dict(
                    declared_slots=6,
                    finite_estimates=0,
                    velocity_sample_sd_m_s=None,
                    boundary_slots=0,
                ),
            )
        ]
    }
    base = {
        "points": [
            dict(
                point_index=0,
                declared_draws=6,
                constant_velocity=dict(
                    declared_slots=6,
                    finite_estimates=6,
                    velocity_sample_sd_m_s=300,
                    boundary_slots=2,
                ),
            )
        ]
    }
    summary = runner.comparison_summaries(0.1, base, [(1.0, empty)])
    assert summary[0]["origin"] == "reused_saved_stage120_statistics"
    assert summary[0]["points"][0] == base["points"][0]
    assert summary[1]["points"][0]["constant_velocity"]["declared_slots"] == 6
    assert summary[1]["points"][0]["constant_velocity"]["finite_estimates"] == 0
    assert summary[1]["points"][0]["constant_velocity"]["velocity_sample_sd_m_s"] is None


def test_source_drift_and_inventory_rejected(tmp_path, monkeypatch):
    root = runner.prepare_exposure(config(tmp_path, monkeypatch), tmp_path / "out")
    (tmp_path / "software.txt").write_text("changed", encoding="utf-8")
    called = []
    monkeypatch.setattr(runner, "execute_exposure", lambda *args: called.append(True))
    with pytest.raises(ValueError):
        runner.run_exposure(root)
    assert not called
