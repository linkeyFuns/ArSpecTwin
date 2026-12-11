"""Exact bilinear continuum basis for a linear pre-ILSF affine-response family."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.instrument.general import GeneralSpectrometerModel, simulate_general_spectrometer

FloatArray = NDArray[np.float64]
CPU_CONTINUUM_RELATIVE_TOLERANCE = 1e-10


def _bounds(values: tuple[float, float]) -> None:
    if not np.all(np.isfinite(values)) or not -1.0 < values[0] < values[1] < 1.0:
        raise ValueError("shape bounds must be finite, ordered and inside (-1, 1)")


@dataclass(frozen=True)
class BilinearContinuumBasis:
    """Four CPU-propagated unit-radiance corners; dark counts are excluded.

    The source shape is 1+b*x_source and pre-ILSF response is 1+r*x_response.
    Linear convolution and pixel integration preserve the r*b term exactly.
    This is not interpolation of arbitrary response curves or nonlinear detectors.
    Corner order is (low r, low b), (low r, high b), (high r, low b), (high r, high b).
    """

    response_bounds: tuple[float, float]
    background_bounds: tuple[float, float]
    corner_unit_signal_counts: FloatArray

    def __post_init__(self) -> None:
        _bounds(self.response_bounds)
        _bounds(self.background_bounds)
        corners = self.corner_unit_signal_counts
        if (
            corners.ndim != 2
            or corners.shape[0] != 4
            or corners.shape[1] == 0
            or not np.all(np.isfinite(corners))
            or np.any(corners < 0.0)
        ):
            raise ValueError("continuum corners must contain four finite nonnegative vectors")

    def unit_signal_counts(
        self, response_tilt_fraction: float, background_slope_fraction: float
    ) -> FloatArray:
        rlo, rhi = self.response_bounds
        blo, bhi = self.background_bounds
        if (
            not np.isfinite(response_tilt_fraction)
            or not np.isfinite(background_slope_fraction)
            or not rlo <= response_tilt_fraction <= rhi
            or not blo <= background_slope_fraction <= bhi
        ):
            raise ValueError("shape values must lie inside recorded basis bounds")
        u = (response_tilt_fraction - rlo) / (rhi - rlo)
        v = (background_slope_fraction - blo) / (bhi - blo)
        c = self.corner_unit_signal_counts
        return np.asarray(
            (1 - u) * ((1 - v) * c[0] + v * c[1]) + u * ((1 - v) * c[2] + v * c[3]),
            dtype=np.float64,
        )


def build_bilinear_continuum_basis(
    model: GeneralSpectrometerModel,
    source_wavelength_m: ArrayLike,
    response_bounds: tuple[float, float],
    background_bounds: tuple[float, float],
    *,
    max_truncated_mass_fraction: float | None = None,
) -> BilinearContinuumBasis:
    """Propagate positive SI unit-source corners through the CPU golden model."""
    _bounds(response_bounds)
    _bounds(background_bounds)
    grid = np.asarray(source_wavelength_m, dtype=np.float64)
    if (
        grid.ndim != 1
        or grid.size < 3
        or not np.all(np.isfinite(grid))
        or np.any(np.diff(grid) <= 0.0)
    ):
        raise ValueError("source wavelength grid must be finite and strictly increasing")
    if (
        model.nonlinearity_curvature != 0.0
        or model.response.shape != (2,)
        or not np.array_equal(model.response, np.ones(2))
    ):
        raise ValueError("bilinear basis requires a linear detector and flat unit baseline")
    coordinate = 2.0 * (grid - 0.5 * (grid[0] + grid[-1])) / (grid[-1] - grid[0])
    corners = []
    for r in response_bounds:
        tilted = replace(model, response=np.asarray([1 - r, 1 + r]))
        for b in background_bounds:
            expected = simulate_general_spectrometer(
                grid,
                1 + b * coordinate,
                tilted,
                rng=None,
                cosmic_ray_probability=0.0,
                max_ilsf_truncated_mass_fraction=max_truncated_mass_fraction,
                wavelength_medium=tilted.wavelength_medium,
            ).expected_linear_counts
            corners.append(expected - model.dark_rate_counts_s * model.exposure_s)
    return BilinearContinuumBasis(
        response_bounds, background_bounds, np.asarray(corners, dtype=np.float64)
    )
