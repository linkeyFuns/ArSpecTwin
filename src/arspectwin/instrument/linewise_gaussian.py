"""Per-line Gaussian widths through the frozen affine-response instrument contract."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.special import ndtr

from arspectwin.instrument.affine_response_lines import AffineResponseGaussianLineOperator
from arspectwin.instrument.general import GeneralSpectrometerModel


@dataclass(frozen=True)
class LinewiseGaussianOperator:
    """Analytic pixel integration, including pre-ILSF affine-response first moments.

    Only intrinsic widths vary by line. ILSF is still constant Gaussian;
    non-affine response and nonlinear detector contracts are rejected.
    """

    affine: AffineResponseGaussianLineOperator

    @classmethod
    def from_model(
        cls, model: GeneralSpectrometerModel, line_centers_m: ArrayLike
    ) -> LinewiseGaussianOperator:
        return cls(AffineResponseGaussianLineOperator.from_model(model, line_centers_m))

    def expected_linear_counts(
        self,
        integrated_line_radiance_W_m2_sr: ArrayLike,
        intrinsic_line_sigmas_m: ArrayLike,
        *,
        pixel_indices: ArrayLike | None = None,
    ) -> NDArray[np.float64]:
        op = self.affine
        radiance = np.asarray(integrated_line_radiance_W_m2_sr, dtype=float)
        widths = np.asarray(intrinsic_line_sigmas_m, dtype=float)
        if (
            radiance.shape != op.line_centers_m.shape
            or not np.isfinite(radiance).all()
            or np.any(radiance < 0)
        ):
            raise ValueError("line radiances must be matching finite nonnegative vectors")
        if (
            widths.shape != op.line_centers_m.shape
            or not np.isfinite(widths).all()
            or np.any(widths <= 0)
        ):
            raise ValueError("line widths must be matching positive finite vectors")
        lower, upper = op.model.pixel_edges_m[:-1], op.model.pixel_edges_m[1:]
        if pixel_indices is not None:
            indices = np.asarray(pixel_indices)
            if (
                indices.ndim != 1
                or not indices.size
                or not np.issubdtype(indices.dtype, np.integer)
                or np.any(indices < 0)
                or np.any(indices >= lower.size)
                or np.unique(indices).size != indices.size
            ):
                raise ValueError("pixel indices must be unique nonempty in-range integers")
            lower, upper = lower[indices], upper[indices]
        combined = np.hypot(widths, op.ilsf_sigma_m)
        lo = (lower[:, None] - op.line_centers_m[None, :]) / combined[None, :]
        hi = (upper[:, None] - op.line_centers_m[None, :]) / combined[None, :]
        # Survival differences avoid subtracting two rounded-to-one upper-tail CDFs.
        fraction = np.where(lo > 0, ndtr(-lo) - ndtr(-hi), ndtr(hi) - ndtr(lo))
        moment = (
            (op.response_slope_per_m * widths**2 / combined)[None, :]
            * (np.exp(-0.5 * lo**2) - np.exp(-0.5 * hi**2))
            / np.sqrt(2 * np.pi)
        )
        pixel_radiance = (fraction * op.response_at_centers[None, :] + moment) @ radiance
        model = op.model
        return np.asarray(
            pixel_radiance * model.exposure_s * model.conversion_counts_m2_sr_per_joule
            + model.dark_rate_counts_s * model.exposure_s,
            dtype=np.float64,
        )
