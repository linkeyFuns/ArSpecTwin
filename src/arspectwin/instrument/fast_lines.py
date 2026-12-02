"""Analytic line-to-pixel backend for a restricted Gaussian instrument contract."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.special import ndtr

from arspectwin.instrument.general import GeneralSpectrometerModel

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class GaussianLineInstrumentOperator:
    """Fast integrated-Gaussian response for a flat, linear spectrometer.

    This is a performance backend for isolated optically thin Gaussian lines. Construction
    rejects Lorentzian ILSF content, wavelength-dependent ILSF width, non-flat response, and
    detector nonlinearity instead of silently approximating them.
    """

    model: GeneralSpectrometerModel
    line_centers_m: FloatArray
    ilsf_sigma_m: float
    flat_response: float

    @classmethod
    def from_model(
        cls,
        model: GeneralSpectrometerModel,
        line_centers_m: ArrayLike,
    ) -> GaussianLineInstrumentOperator:
        """Validate the restricted backend contract and build an operator."""

        centers = np.asarray(line_centers_m, dtype=np.float64)
        if centers.ndim != 1 or centers.size == 0 or not np.all(np.isfinite(centers)):
            raise ValueError("line centers must be a non-empty finite one-dimensional array")
        if np.any((centers <= model.pixel_edges_m[0]) | (centers >= model.pixel_edges_m[-1])):
            raise ValueError("line centers must lie strictly inside the detector domain")
        if np.any(model.ilsf_lorentz_fraction != 0.0):
            raise ValueError("fast line operator requires a purely Gaussian ILSF")
        if not np.allclose(
            model.ilsf_fwhm_m,
            model.ilsf_fwhm_m[0],
            rtol=1e-12,
            atol=0.0,
        ):
            raise ValueError("fast line operator requires constant ILSF FWHM")
        if not np.allclose(model.response, model.response[0], rtol=1e-12, atol=0.0):
            raise ValueError("fast line operator requires a flat response")
        if model.nonlinearity_curvature != 0.0:
            raise ValueError("fast line operator requires zero nonlinearity curvature")
        gaussian_factor = 2.0 * np.sqrt(2.0 * np.log(2.0))
        return cls(
            model=model,
            line_centers_m=centers,
            ilsf_sigma_m=float(model.ilsf_fwhm_m[0] / gaussian_factor),
            flat_response=float(model.response[0]),
        )

    def expected_linear_counts(
        self,
        integrated_line_radiance_W_m2_sr: ArrayLike,
        intrinsic_gaussian_sigma_m: float,
    ) -> FloatArray:
        """Return pre-saturation expected counts for the configured detector pixels."""

        radiance = np.asarray(integrated_line_radiance_W_m2_sr, dtype=np.float64)
        if radiance.shape != self.line_centers_m.shape or not np.all(np.isfinite(radiance)):
            raise ValueError("line radiances must be finite and match the line centers")
        if np.any(radiance < 0.0):
            raise ValueError("line radiances must be non-negative")
        if not np.isfinite(intrinsic_gaussian_sigma_m) or intrinsic_gaussian_sigma_m <= 0.0:
            raise ValueError("intrinsic Gaussian sigma must be positive and finite")

        combined_sigma = np.sqrt(
            intrinsic_gaussian_sigma_m**2 + self.ilsf_sigma_m**2
        )
        lower_z = (
            self.model.pixel_edges_m[:-1, np.newaxis]
            - self.line_centers_m[np.newaxis, :]
        ) / combined_sigma
        upper_z = (
            self.model.pixel_edges_m[1:, np.newaxis]
            - self.line_centers_m[np.newaxis, :]
        ) / combined_sigma
        pixel_fractions = ndtr(upper_z) - ndtr(lower_z)
        integrated_radiance = pixel_fractions @ radiance
        expected = (
            integrated_radiance
            * self.flat_response
            * self.model.exposure_s
            * self.model.conversion_counts_m2_sr_per_joule
            + self.model.dark_rate_counts_s * self.model.exposure_s
        )
        return np.asarray(expected, dtype=np.float64)
