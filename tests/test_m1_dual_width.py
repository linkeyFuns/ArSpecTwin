"""Independent Gaussian fixtures expose width swaps, leaked truth and false convergence."""

import importlib
import importlib.util
from dataclasses import replace

import numpy as np
import pytest
from scipy.constants import c
from scipy.special import ndtr

from arspectwin.instrument import load_general_spectrometer_config


def modules():
    for name in ("arspectwin.instrument.gaussian_width_basis", "arspectwin.infer.m1_dual_width"):
        assert importlib.util.find_spec(name) is not None, "Dual-width feature not implemented"
    return (
        importlib.import_module("arspectwin.instrument.gaussian_width_basis"),
        importlib.import_module("arspectwin.infer.m1_dual_width"),
    )


def fixture(velocity=9000.0, single_line=False):
    model = load_general_spectrometer_config(
        "configs/instruments/generic_silicon_oes_ilsf_0p10nm_4096px_v0.1.0.yaml"
    ).model
    model = replace(
        model,
        pixel_edges_m=np.linspace(690e-9, 920e-9, 4601),
        exposure_s=0.4,
        dark_rate_counts_s=0.0,
    )
    centers = np.array([700e-9] if single_line else [700e-9, 800e-9, 900e-9])
    amplitudes = np.array([0.001] if single_line else [0.0003, 0.0007, 0.001])
    indices = np.flatnonzero(np.min(abs(model.pixel_centers_m[:, None] - centers), axis=1) < 0.6e-9)
    widths = np.hypot(centers * velocity / c, 0.1e-9 / (2 * np.sqrt(2 * np.log(2))))
    lower = (model.pixel_edges_m[indices, None] - centers) / widths
    upper = (model.pixel_edges_m[indices + 1, None] - centers) / widths
    # Independent flat-response CDF calculation; never calls the production matrix builder.
    design = (ndtr(upper) - ndtr(lower)) * 0.4 * 1e8
    y = design @ amplitudes
    sigma = np.sqrt(y + 9.04)
    return model, centers, indices, amplitudes, design, y, sigma


def test_matrix_has_physical_line_flux_columns_and_no_dark() -> None:
    basis_module, _ = modules()
    model, centers, indices, _, expected, _, _ = fixture()
    basis = basis_module.GaussianWidthBasis.from_model(
        replace(model, dark_rate_counts_s=7.0), centers, indices
    )
    np.testing.assert_allclose(basis.matrix(9000, 0.1e-9), expected, rtol=1e-10, atol=1e-7)


def test_tilted_response_matches_independent_intrinsic_coordinate_quadrature() -> None:
    from scipy.integrate import quad

    from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model

    basis_module, _ = modules()
    model, _, _, _, _, _, _ = fixture()
    model = response_tilt_model(model, 0.9)
    center = 700e-9
    indices = np.flatnonzero(abs(model.pixel_centers_m - center) < 0.2e-9)
    intrinsic = center * 9000 / c
    instrument = 1e-10 / (2 * np.sqrt(2 * np.log(2)))
    expected = []
    for i in indices:

        def integrand(z, index=i):
            t = center + z * intrinsic
            response = np.interp(t, model.response_wavelength_m, model.response)
            fraction = ndtr((model.pixel_edges_m[index + 1] - t) / instrument) - ndtr(
                (model.pixel_edges_m[index] - t) / instrument
            )
            return response * np.exp(-z * z / 2) / np.sqrt(2 * np.pi) * fraction

        expected.append(quad(integrand, -10, 10, epsabs=1e-12)[0] * 0.4 * 1e8)
    actual = basis_module.GaussianWidthBasis.from_model(model, [center], indices).matrix(
        9000, 1e-10
    )
    np.testing.assert_allclose(actual[:, 0], expected, rtol=3e-11, atol=2e-6)


def test_rank_retains_one_observable_direction_when_other_column_is_inactive() -> None:
    basis_module, solver = modules()
    model, centers, indices, _, _, y, sigma = fixture()
    basis = basis_module.GaussianWidthBasis.from_model(model, centers, indices)
    result = solver.fit_widths(
        lambda v, w: basis.matrix(v, 1e-10),
        y,
        sigma,
        "joint_widths",
        solver.WidthFitSettings(),
        known_ilsf_fwhm_m=1e-10,
    )
    assert result["chi_square"] < 1e-8
    assert result["local_rank"] == 1


@pytest.mark.parametrize("velocity,width", [(0, 1e-10), (9000, 0), (np.nan, 1e-10)])
def test_matrix_rejects_invalid_widths(velocity, width) -> None:
    basis_module, _ = modules()
    model, centers, indices, *_ = fixture()
    with pytest.raises(ValueError):
        basis_module.GaussianWidthBasis.from_model(model, centers, indices).matrix(velocity, width)


@pytest.mark.parametrize("mode", ["known_ilsf", "joint_widths"])
def test_recover_widths_without_supplied_line_strengths(mode) -> None:
    basis_module, solver = modules()
    model, centers, indices, amplitudes, _, y, sigma = fixture()
    basis = basis_module.GaussianWidthBasis.from_model(model, centers, indices)
    result = solver.fit_widths(
        basis.matrix, y, sigma, mode, solver.WidthFitSettings(), known_ilsf_fwhm_m=0.1e-9
    )
    assert result["status"] == "interior_consistent"
    assert result["parameters_SI"][0] == pytest.approx(9000, rel=2e-5)
    assert result["parameters_SI"][1] == pytest.approx(1e-10, rel=2e-5)
    np.testing.assert_allclose(result["line_radiances_W_m2_sr"], amplitudes, rtol=2e-5)
    assert len(result["attempts"]) == 3
    assert result["confidence_interval_computed"] is False
    assert result["basis_calls"] <= 900


def test_all_attempt_budget_limits_are_retained() -> None:
    basis_module, solver = modules()
    model, centers, indices, _, _, y, sigma = fixture()
    basis = basis_module.GaussianWidthBasis.from_model(model, centers, indices)
    settings = solver.WidthFitSettings(max_basis_calls_per_attempt=2)
    result = solver.fit_widths(
        basis.matrix, y, sigma, "joint_widths", settings, known_ilsf_fwhm_m=0.1e-9
    )
    assert result["basis_calls"] <= 6
    assert result["status"] == "no_converged_start"
    assert all(a["status"] == "basis_budget_exhausted" for a in result["attempts"])
    assert len(result["attempts"]) == 3


def test_outside_source_width_stays_at_declared_boundary() -> None:
    basis_module, solver = modules()
    model, centers, indices, _, _, y, sigma = fixture(velocity=14000)
    basis = basis_module.GaussianWidthBasis.from_model(model, centers, indices)
    result = solver.fit_widths(
        basis.matrix, y, sigma, "known_ilsf", solver.WidthFitSettings(), known_ilsf_fwhm_m=0.1e-9
    )
    assert result["status"] == "boundary_limited"
    assert result["parameters_SI"][0] == pytest.approx(12000, rel=1e-5)
    assert result["boundary_indices"] == [0]


def test_single_line_good_fit_is_not_declared_unique_two_width_recovery() -> None:
    basis_module, solver = modules()
    model, centers, indices, _, _, y, sigma = fixture(single_line=True)
    basis = basis_module.GaussianWidthBasis.from_model(model, centers, indices)
    result = solver.fit_widths(
        basis.matrix, y, sigma, "joint_widths", solver.WidthFitSettings(), known_ilsf_fwhm_m=0.1e-9
    )
    assert result["chi_square"] < 1e-8
    assert result["status"] in {"inter_start_ambiguous", "locally_rank_deficient"}


def test_invalid_observations_rejected_before_optimization() -> None:
    basis_module, solver = modules()
    model, centers, indices, _, _, y, sigma = fixture()
    basis = basis_module.GaussianWidthBasis.from_model(model, centers, indices)
    with pytest.raises(ValueError):
        solver.fit_widths(
            basis.matrix,
            y,
            np.zeros_like(sigma),
            "joint_widths",
            solver.WidthFitSettings(),
            known_ilsf_fwhm_m=0.1e-9,
        )


def test_report_built_from_saved_fits_does_not_drop_failures() -> None:
    name = "arspectwin.infer.m1_dual_width_report"
    assert importlib.util.find_spec(name) is not None, "Dual-width report not implemented"
    report = importlib.import_module(name)
    fits = [
        dict(
            observation_index=0,
            mode="known_ilsf",
            status="interior_consistent",
            velocity_error_m_s=1,
            ilsf_error_nm=0,
        ),
        dict(
            observation_index=0,
            mode="joint_widths",
            status="no_converged_start",
            velocity_error_m_s=None,
            ilsf_error_nm=None,
        ),
    ]
    summary = report.scalar_summary(fits)
    assert summary["fit_count"] == 2
    assert summary["status_counts"]["no_converged_start"] == 1
    assert summary["finite_velocity_error_count"] == 1
