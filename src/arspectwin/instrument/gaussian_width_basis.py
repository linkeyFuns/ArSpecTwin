"""Native-pixel line-flux design matrix with independently variable Gaussian widths."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.constants import c
from scipy.special import ndtr

from arspectwin.instrument.affine_response_lines import AffineResponseGaussianLineOperator
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.spectra.gaussian_width_law import MAX_VELOCITY_SIGMA_OVER_C


@dataclass(frozen=True)
class GaussianWidthBasis:
    """Columns are counts per W m^-2 sr^-1 integrated line radiance; dark excluded."""

    affine: AffineResponseGaussianLineOperator
    pixel_indices: NDArray[np.int64]

    @classmethod
    def from_model(
        cls, model: GeneralSpectrometerModel, centers_m: Any, pixel_indices: Any
    ) -> GaussianWidthBasis:
        op = AffineResponseGaussianLineOperator.from_model(model, centers_m)
        indices = np.asarray(pixel_indices)
        if (
            indices.ndim != 1
            or not indices.size
            or not np.issubdtype(indices.dtype, np.integer)
            or np.any(indices < 0)
            or np.any(indices >= model.pixel_centers_m.size)
            or np.unique(indices).size != indices.size
        ):
            raise ValueError("unique in-range native pixel indices required")
        return cls(op, indices.astype(np.int64, copy=True))

    def matrix(self, velocity_sigma_m_s: float, ilsf_fwhm_m: float) -> NDArray[np.float64]:
        if (
            not np.isfinite(velocity_sigma_m_s)
            or velocity_sigma_m_s <= 0
            or velocity_sigma_m_s / c > MAX_VELOCITY_SIGMA_OVER_C
            or not np.isfinite(ilsf_fwhm_m)
            or ilsf_fwhm_m <= 0
        ):
            raise ValueError("positive Gaussian widths within nonrelativistic scope required")
        op = self.affine
        widths = op.line_centers_m * velocity_sigma_m_s / c
        combined = np.hypot(widths, ilsf_fwhm_m / (2 * np.sqrt(2 * np.log(2))))
        lo = (op.model.pixel_edges_m[self.pixel_indices, None] - op.line_centers_m) / combined
        hi = (op.model.pixel_edges_m[self.pixel_indices + 1, None] - op.line_centers_m) / combined
        fraction = np.where(lo > 0, ndtr(-lo) - ndtr(-hi), ndtr(hi) - ndtr(lo))
        moment = (
            op.response_slope_per_m
            * widths**2
            / combined
            * (np.exp(-0.5 * lo**2) - np.exp(-0.5 * hi**2))
            / np.sqrt(2 * np.pi)
        )
        return np.asarray(
            (fraction * op.response_at_centers + moment)
            * op.model.exposure_s
            * op.model.conversion_counts_m2_sr_per_joule
        )
