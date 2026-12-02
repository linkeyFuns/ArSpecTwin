from __future__ import annotations

import numpy as np
import pytest

from arspectwin.instrument import (
    PolynomialWavelengthCalibration,
    map_wavelength,
    wavelength_standard_uncertainty,
)


def test_linear_wavelength_mapping_and_uncertainty() -> None:
    calibration = PolynomialWavelengthCalibration(
        coefficients_m=np.array([700e-9, 0.1e-9]),
        pixel_origin=100.0,
        covariance_m2=np.diag([1e-24, 4e-28]),
    )
    pixels = np.array([100.0, 101.0, 102.0])
    np.testing.assert_allclose(map_wavelength(pixels, calibration), [700e-9, 700.1e-9, 700.2e-9])
    uncertainty = wavelength_standard_uncertainty(pixels, calibration)
    np.testing.assert_allclose(uncertainty**2, [1e-24, 1.0004e-24, 1.0016e-24])


def test_mapping_rejects_non_monotonic_solution() -> None:
    calibration = PolynomialWavelengthCalibration(
        coefficients_m=np.array([700e-9, -0.1e-9]),
        pixel_origin=0.0,
    )
    with pytest.raises(ValueError, match="not increasing"):
        map_wavelength([0.0, 1.0], calibration)

