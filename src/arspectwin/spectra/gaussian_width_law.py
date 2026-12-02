"""Explicit SI Gaussian width laws; velocity width is not an excitation temperature."""

from __future__ import annotations

from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from pydantic import Field, model_validator
from scipy.constants import c

from arspectwin.schemas import StrictModel

MAX_VELOCITY_SIGMA_OVER_C = 1e-3
WavelengthCoordinate = Literal["vacuum", "air_constant_index_approximation"]


class GaussianWidthLaw(StrictModel):
    """Nonrelativistic zero-mean LOS Gaussian, or the old wavelength-width ablation.

    sigma_lambda,j = lambda_j * sigma_v / c is a first-order Doppler relation.
    The air option explicitly neglects refractive-index dispersion. No mass,
    thermal temperature, bulk shift, Lorentz width or plasma truth is inferred.
    """

    mode: Literal["constant_wavelength", "constant_velocity"]
    wavelength_coordinate: WavelengthCoordinate
    constant_sigma_m: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    velocity_sigma_m_s: float | None = Field(default=None, gt=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def one_width_quantity(self) -> GaussianWidthLaw:
        if self.mode == "constant_wavelength":
            if self.constant_sigma_m is None or self.velocity_sigma_m_s is not None:
                raise ValueError("constant-wavelength mode requires only constant_sigma_m")
        elif self.velocity_sigma_m_s is None or self.constant_sigma_m is not None:
            raise ValueError("constant-velocity mode requires only velocity_sigma_m_s")
        elif self.velocity_sigma_m_s / c > MAX_VELOCITY_SIGMA_OVER_C:
            raise ValueError("velocity width exceeds declared first-order Doppler scope")
        return self

    def line_sigmas_m(self, line_centers_m: ArrayLike) -> NDArray[np.float64]:
        centers = np.asarray(line_centers_m, dtype=float)
        if (
            centers.ndim != 1
            or not centers.size
            or not np.isfinite(centers).all()
            or np.any(centers <= 0)
        ):
            raise ValueError("line centers must be a nonempty positive finite SI vector")
        if self.mode == "constant_wavelength":
            return np.full(centers.shape, self.constant_sigma_m, dtype=np.float64)
        assert self.velocity_sigma_m_s is not None
        result = centers * (self.velocity_sigma_m_s / c)
        if not np.isfinite(result).all() or np.any(result <= 0):
            raise ValueError("derived line widths must remain positive and finite")
        return np.asarray(result, dtype=np.float64)
