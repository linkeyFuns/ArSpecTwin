"""Mathematical response-tilt constraint; provenance belongs to the caller."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ResponseTiltGaussianPrior:
    """Gaussian penalty on one signed, dimensionless pre-ILSF tilt fraction.

    No prior is imposed on temperature, density, width, amplitude or background
    slope. Constructing this object does not certify any calibration source.
    Pass None to the fit API to disable the penalty exactly.
    """

    mean_fraction: float
    standard_deviation_fraction: float

    def __post_init__(self) -> None:
        if (
            not np.isfinite(self.mean_fraction)
            or abs(self.mean_fraction) >= 1.0
            or not np.isfinite(self.standard_deviation_fraction)
            or self.standard_deviation_fraction <= 0.0
        ):
            raise ValueError("response prior requires |finite mean| < 1 and finite positive sigma")

    def chi_square(self, response_tilt_fraction: float) -> float:
        if not np.isfinite(response_tilt_fraction):
            raise ValueError("response tilt must be finite")
        return float(
            ((response_tilt_fraction - self.mean_fraction) / self.standard_deviation_fraction) ** 2
        )
