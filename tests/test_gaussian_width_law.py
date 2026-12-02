"""Width-law physical identities; geometric probes are not atomic measurements."""

import numpy as np
import pytest
from pydantic import ValidationError
from scipy.constants import c

from arspectwin.spectra.gaussian_width_law import GaussianWidthLaw
from arspectwin.spectra.lines import intrinsic_spectrum


def velocity_law(value: float = 1000.0) -> GaussianWidthLaw:
    return GaussianWidthLaw(
        mode="constant_velocity", velocity_sigma_m_s=value, wavelength_coordinate="vacuum"
    )


def test_velocity_width_scales_with_line_center_and_has_constant_fraction() -> None:
    centers = np.array([400e-9, 600e-9, 900e-9])
    widths = velocity_law().line_sigmas_m(centers)
    np.testing.assert_allclose(widths / centers, np.full(3, 1000 / c), rtol=1e-15)
    assert widths[2] / widths[0] == pytest.approx(2.25)


def test_switch_off_is_exact_constant_wavelength_and_pivot_match() -> None:
    pivot, sigma = 800e-9, 20e-12
    constant = GaussianWidthLaw(
        mode="constant_wavelength", constant_sigma_m=sigma, wavelength_coordinate="vacuum"
    )
    np.testing.assert_array_equal(constant.line_sigmas_m([500e-9, pivot, 900e-9]), [sigma] * 3)
    assert velocity_law(c * sigma / pivot).line_sigmas_m([pivot])[0] == pytest.approx(sigma)


def test_line_area_and_variance_follow_declared_velocity_width() -> None:
    center = 700e-9
    sigma = velocity_law().line_sigmas_m([center])[0]
    grid = np.linspace(center - 10 * sigma, center + 10 * sigma, 20001)
    profile = intrinsic_spectrum(grid, [center], [1.0], [sigma], [0.0])
    area = np.trapezoid(profile, grid)
    variance = np.trapezoid((grid - center) ** 2 * profile, grid) / area
    assert area == pytest.approx(1.0, rel=1e-12)
    assert variance == pytest.approx(sigma**2, rel=1e-10)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"mode": "constant_velocity", "velocity_sigma_m_s": 0},
        {"mode": "constant_velocity", "velocity_sigma_m_s": float("nan")},
        {"mode": "constant_velocity", "velocity_sigma_m_s": c * 0.002},
        {"mode": "constant_velocity", "velocity_sigma_m_s": 100, "constant_sigma_m": 1e-11},
        {"mode": "constant_wavelength", "constant_sigma_m": -1e-11},
        {"mode": "constant_wavelength", "constant_sigma_m": 1e-11, "velocity_sigma_m_s": 100},
        {"mode": "constant_velocity"},
        {"mode": "thermal_temperature", "velocity_sigma_m_s": 100},
        {"mode": "constant_velocity", "velocity_sigma_m_s": 100, "electron_temperature_K": 1000},
    ],
)
def test_ambiguous_nonfinite_or_out_of_scope_laws_rejected(kwargs: dict) -> None:
    with pytest.raises(ValidationError):
        GaussianWidthLaw(wavelength_coordinate="vacuum", **kwargs)


@pytest.mark.parametrize("centers", [[], [[1e-6]], [0], [-1], [float("inf")]])
def test_invalid_centers_rejected(centers: list) -> None:
    with pytest.raises(ValueError, match="centers"):
        velocity_law().line_sigmas_m(centers)


def test_air_is_explicit_approximation_not_silently_vacuum() -> None:
    law = GaussianWidthLaw(
        mode="constant_velocity",
        velocity_sigma_m_s=100,
        wavelength_coordinate="air_constant_index_approximation",
    )
    assert law.line_sigmas_m([800e-9])[0] == pytest.approx(800e-9 * 100 / c)
    with pytest.raises(ValidationError):
        GaussianWidthLaw(mode="constant_velocity", velocity_sigma_m_s=100)
