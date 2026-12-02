"""Analytic Gaussian line-to-pixel backend with affine pre-ILSF response."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.special import ndtr

from arspectwin.instrument.general import GeneralSpectrometerModel

FloatArray = NDArray[np.float64]
CPU_GOLDEN_RELATIVE_L2_TOLERANCE = 5e-4


@dataclass(frozen=True)
class AffineResponseGaussianLineOperator:
    """Integrate a Gaussian line after affine response and Gaussian ILSF.

    The response multiplies the intrinsic source line *before* convolution.
    Its first moment is retained exactly, unlike multiplying output pixels by a tilt.
    The restricted backend rejects non-affine response, variable/non-Gaussian ILSF,
    and detector nonlinearity. CPU-golden agreement is tested separately.
    """

    model: GeneralSpectrometerModel
    line_centers_m: FloatArray
    ilsf_sigma_m: float
    response_at_centers: FloatArray
    response_slope_per_m: float

    @classmethod
    def from_model(
        cls,
        model: GeneralSpectrometerModel,
        line_centers_m: ArrayLike,
    ) -> AffineResponseGaussianLineOperator:
        centers = np.asarray(line_centers_m, dtype=np.float64)
        if (
            centers.ndim != 1
            or centers.size == 0
            or not np.all(np.isfinite(centers))
            or np.any(centers <= model.pixel_edges_m[0])
            or np.any(centers >= model.pixel_edges_m[-1])
        ):
            raise ValueError("line centers must be finite and inside the detector domain")
        if np.any(model.ilsf_lorentz_fraction != 0.0) or not np.allclose(
            model.ilsf_fwhm_m, model.ilsf_fwhm_m[0], rtol=1e-12, atol=0.0
        ):
            raise ValueError("affine line backend requires constant Gaussian ILSF")
        if model.nonlinearity_curvature != 0.0:
            raise ValueError("affine line backend requires zero detector nonlinearity")
        wavelength = model.response_wavelength_m
        response = model.response
        slope = float((response[-1] - response[0]) / (wavelength[-1] - wavelength[0]))
        affine = response[0] + slope * (wavelength - wavelength[0])
        if not np.allclose(response, affine, rtol=1e-12, atol=1e-14):
            raise ValueError("affine line backend requires affine response")
        at_centers = response[0] + slope * (centers - wavelength[0])
        if np.any(at_centers <= 0.0):
            raise ValueError("affine response must be positive at each line center")
        gaussian_factor = 2.0 * np.sqrt(2.0 * np.log(2.0))
        return cls(
            model,
            centers,
            float(model.ilsf_fwhm_m[0] / gaussian_factor),
            np.asarray(at_centers, dtype=np.float64),
            slope,
        )

    def expected_linear_counts(
        self,
        integrated_line_radiance_W_m2_sr: ArrayLike,
        intrinsic_gaussian_sigma_m: float,
        *,
        pixel_indices: ArrayLike | None = None,
    ) -> FloatArray:
        radiance = np.asarray(integrated_line_radiance_W_m2_sr, dtype=np.float64)
        if (
            radiance.shape != self.line_centers_m.shape
            or not np.all(np.isfinite(radiance))
            or np.any(radiance < 0.0)
        ):
            raise ValueError("line radiances must be finite, nonnegative and match centers")
        if not np.isfinite(intrinsic_gaussian_sigma_m) or intrinsic_gaussian_sigma_m <= 0.0:
            raise ValueError("intrinsic Gaussian sigma must be finite and positive")
        lower_edges = self.model.pixel_edges_m[:-1]
        upper_edges = self.model.pixel_edges_m[1:]
        if pixel_indices is not None:
            indices = np.asarray(pixel_indices)
            if (
                indices.ndim != 1
                or indices.size == 0
                or not np.issubdtype(indices.dtype, np.integer)
                or np.any(indices < 0)
                or np.any(indices >= lower_edges.size)
                or np.unique(indices).size != indices.size
            ):
                raise ValueError("pixel indices must be unique, nonempty in-range integers")
            lower_edges, upper_edges = lower_edges[indices], upper_edges[indices]
        combined_sigma = float(np.hypot(intrinsic_gaussian_sigma_m, self.ilsf_sigma_m))
        lower_z = (lower_edges[:, None] - self.line_centers_m[None, :]) / combined_sigma
        upper_z = (upper_edges[:, None] - self.line_centers_m[None, :]) / combined_sigma
        fraction = ndtr(upper_z) - ndtr(lower_z)
        standard_pdf_lower = np.exp(-0.5 * lower_z**2) / np.sqrt(2.0 * np.pi)
        standard_pdf_upper = np.exp(-0.5 * upper_z**2) / np.sqrt(2.0 * np.pi)
        first_moment = (
            self.response_slope_per_m
            * intrinsic_gaussian_sigma_m**2
            / combined_sigma
            * (standard_pdf_lower - standard_pdf_upper)
        )
        pixel_radiance = (fraction * self.response_at_centers[None, :] + first_moment) @ radiance
        return np.asarray(
            pixel_radiance * self.model.exposure_s * self.model.conversion_counts_m2_sr_per_joule
            + self.model.dark_rate_counts_s * self.model.exposure_s,
            dtype=np.float64,
        )
