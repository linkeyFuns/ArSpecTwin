"""Closure score/unit and CPU transport contracts; no invented atomic observations."""

from types import SimpleNamespace

import numpy as np
import pytest
from scipy.constants import c

from arspectwin.instrument import build_generic_silicon_oes_model
from arspectwin.simulate import m1_velocity_closure as closure


def source():
    return np.array([16500, 1.1e10, 9500, 30000, 0.04, 0.1])


def test_matched_score_zero_and_velocity_units():
    score = closure.score_velocity_source(source(), "constant_velocity", source(), 800e-9)
    np.testing.assert_array_equal(score["common_relative_errors"], np.zeros(6))
    assert score["velocity_relative_error"] == 0
    assert (
        score["width_score_kind"]
        == "sigma_at_declared_display_pivot_not_independent_line_measurement"
    )


def test_mismatched_width_compared_at_pivot_not_subtracted_from_velocity():
    p = source()
    p[2] = 800e-9 * source()[2] / c
    p[0] += 50
    p[4] -= 0.02
    score = closure.score_velocity_source(p, "constant_wavelength", source(), 800e-9)
    assert score["velocity_relative_error"] is None
    assert score["common_relative_errors"][2] == pytest.approx(0, abs=1e-14)
    assert score["common_absolute_errors_SI"][0] == 50
    assert score["common_absolute_errors_SI"][4] == pytest.approx(-0.02)


@pytest.mark.parametrize(
    "update", [dict(mode="bad"), dict(pivot=0), dict(estimate=[1, 2]), dict(truth=[1, 2])]
)
def test_invalid_score_inputs_rejected(update):
    kwargs = dict(estimate=source(), mode="constant_velocity", truth=source(), pivot=800e-9)
    kwargs.update(update)
    with pytest.raises(ValueError):
        closure.score_velocity_source(**kwargs)


def test_cpu_total_source_continuum_before_transport_and_no_noise(monkeypatch):
    model = build_generic_silicon_oes_model(
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1e8,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=0.1,
        read_noise_std_counts=3.0,
        full_well_counts=65535,
        wavelength_min_m=200e-9,
        wavelength_max_m=1100e-9,
        pixel_count=16,
    )
    grid = np.linspace(200e-9, 1100e-9, 1001)
    backend = SimpleNamespace(
        model=model,
        line_centers_m=np.array([]),
        line_sigmas_m=lambda law: np.array([]),
        line_radiances_W_m2_sr=lambda state: np.array([]),
    )
    monkeypatch.setattr(closure, "intrinsic_spectrum", lambda *args: np.zeros(grid.shape))
    seen = []

    def transport(x, density, inst, **kwargs):
        seen.append((x, density, inst, kwargs))
        return SimpleNamespace(expected_linear_counts=np.full(16, 7.0))

    monkeypatch.setattr(closure, "simulate_general_spectrometer", transport)
    trace = {}
    actual = closure.cpu_total_counts(
        backend, grid, source(), "constant_velocity", 0.125, 1e-3, trace
    )
    np.testing.assert_array_equal(actual, np.full(16, 7.0))
    np.testing.assert_allclose(seen[0][1], 30000 * (1 + 0.1 * np.linspace(-1, 1, grid.size)))
    assert seen[0][2].exposure_s == 0.125 and seen[0][3]["rng"] is None
    assert trace["cpu_propagations"] == 1


def test_pair_weights_and_mask_shared_and_cpu_admission_failure_retained(monkeypatch):
    model = build_generic_silicon_oes_model(
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1e8,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=0.1,
        read_noise_std_counts=3.0,
        full_well_counts=65535,
        wavelength_min_m=200e-9,
        wavelength_max_m=1100e-9,
        pixel_count=16,
    )
    backend = SimpleNamespace(model=model, predict_counts_SI=lambda *args: np.full(16, 30.0))
    monkeypatch.setattr(closure, "cpu_total_counts", lambda *args: np.full(16, 10.0))
    result = closure.generate_pair(
        backend,
        np.linspace(200e-9, 1100e-9, 1001),
        source(),
        0.1,
        (650e-9, 950e-9),
        1e-3,
        1e-3,
        7e-3,
    )
    assert result["status"] == "CPU_outside_tolerance"
    assert np.isfinite(result["cpu_counts"]).all() and np.isfinite(result["fast_counts"]).all()
    assert result["sigma_counts"].shape == (16,) and not result["usable_mask"].any()


def test_pair_expected_counts_are_not_random_draws(monkeypatch):
    model = build_generic_silicon_oes_model(
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1e8,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=0.1,
        read_noise_std_counts=3.0,
        full_well_counts=65535,
        wavelength_min_m=200e-9,
        wavelength_max_m=1100e-9,
        pixel_count=32,
    )
    backend = SimpleNamespace(model=model, predict_counts_SI=lambda *args: np.full(32, 10.0))
    monkeypatch.setattr(closure, "cpu_total_counts", lambda *args: np.full(32, 10.0))
    result = closure.generate_pair(
        backend,
        np.linspace(200e-9, 1100e-9, 1001),
        source(),
        0.1,
        (650e-9, 950e-9),
        1e-3,
        1e-3,
        7e-3,
    )
    assert result["status"] == "generated" and result["usable_mask"].sum() >= 7
    np.testing.assert_array_equal(result["cpu_counts"], result["fast_counts"])
