"""Traceable wavelength calibration primitives."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class PolynomialWavelengthCalibration:
    """Ascending-order polynomial wavelength solution in metres."""

    coefficients_m: FloatArray
    pixel_origin: float
    covariance_m2: FloatArray | None = None

    def __post_init__(self) -> None:
        coefficients = np.asarray(self.coefficients_m, dtype=np.float64)
        if coefficients.ndim != 1 or coefficients.size == 0:
            raise ValueError("calibration coefficients must be a non-empty one-dimensional array")
        if not np.all(np.isfinite(coefficients)) or not np.isfinite(self.pixel_origin):
            raise ValueError("calibration values must be finite")
        object.__setattr__(self, "coefficients_m", coefficients)
        if self.covariance_m2 is not None:
            covariance = np.asarray(self.covariance_m2, dtype=np.float64)
            expected = (coefficients.size, coefficients.size)
            if covariance.shape != expected or not np.all(np.isfinite(covariance)):
                raise ValueError("calibration covariance has an invalid shape or values")
            if not np.allclose(covariance, covariance.T, rtol=1e-12, atol=1e-30):
                raise ValueError("calibration covariance must be symmetric")
            eigenvalues = np.linalg.eigvalsh(covariance)
            if np.min(eigenvalues) < -1e-12 * max(float(np.max(np.abs(eigenvalues))), 1.0):
                raise ValueError("calibration covariance must be positive semidefinite")
            object.__setattr__(self, "covariance_m2", covariance)


def _design_matrix(pixel: FloatArray, order: int, origin: float) -> FloatArray:
    shifted = pixel - origin
    return np.vander(shifted, N=order + 1, increasing=True)


def map_wavelength(
    pixel: ArrayLike,
    calibration: PolynomialWavelengthCalibration,
    *,
    require_increasing: bool = True,
) -> FloatArray:
    """Map detector pixel coordinates to wavelength in metres."""

    pixels = np.asarray(pixel, dtype=np.float64)
    if pixels.ndim != 1 or not np.all(np.isfinite(pixels)):
        raise ValueError("pixel coordinates must be a finite one-dimensional array")
    design = _design_matrix(pixels, calibration.coefficients_m.size - 1, calibration.pixel_origin)
    wavelength = design @ calibration.coefficients_m
    if require_increasing and wavelength.size > 1 and np.any(np.diff(wavelength) <= 0.0):
        raise ValueError("wavelength calibration is not increasing over the requested pixels")
    return np.asarray(wavelength, dtype=np.float64)


def wavelength_standard_uncertainty(
    pixel: ArrayLike,
    calibration: PolynomialWavelengthCalibration,
) -> FloatArray:
    """Propagate polynomial coefficient covariance to pointwise wavelength uncertainty."""

    if calibration.covariance_m2 is None:
        raise ValueError("calibration does not contain coefficient covariance")
    pixels = np.asarray(pixel, dtype=np.float64)
    if pixels.ndim != 1 or not np.all(np.isfinite(pixels)):
        raise ValueError("pixel coordinates must be a finite one-dimensional array")
    design = _design_matrix(pixels, calibration.coefficients_m.size - 1, calibration.pixel_origin)
    variance = np.einsum("ij,jk,ik->i", design, calibration.covariance_m2, design)
    variance = np.maximum(variance, 0.0)
    return np.asarray(np.sqrt(variance), dtype=np.float64)

