"""Analytic numerical-support error bounds for normalized pseudo-Voigt ILSFs."""

from __future__ import annotations

import numpy as np
from scipy.special import erfc


def pseudo_voigt_ilsf_truncated_mass_fraction(
    support_fwhm: float,
    lorentz_fraction: float,
) -> float:
    """Return the exact symmetric kernel area outside ±``support_fwhm`` FWHM.

    This measures support truncation only. Finite wavelength-grid boundaries and numerical
    quadrature can lose additional area and must be tested separately.
    """

    if not np.isfinite(support_fwhm) or support_fwhm <= 0.0:
        raise ValueError("support_fwhm must be positive and finite")
    if not np.isfinite(lorentz_fraction) or not 0.0 <= lorentz_fraction <= 1.0:
        raise ValueError("Lorentz fraction must lie between zero and one")
    gaussian_tail = float(erfc(2.0 * support_fwhm * np.sqrt(np.log(2.0))))
    lorentz_tail = float(2.0 * np.arctan(1.0 / (2.0 * support_fwhm)) / np.pi)
    return (1.0 - lorentz_fraction) * gaussian_tail + lorentz_fraction * lorentz_tail


def support_for_pseudo_voigt_mass_limit(
    initial_support_fwhm: float,
    lorentz_fraction: float,
    mass_limit: float,
) -> float:
    """Expand support monotonically until the analytic truncation bound is met."""

    if not np.isfinite(mass_limit) or not 0.0 < mass_limit < 1.0:
        raise ValueError("max truncated mass fraction must lie strictly between zero and one")
    if pseudo_voigt_ilsf_truncated_mass_fraction(
        initial_support_fwhm, lorentz_fraction
    ) <= mass_limit:
        return initial_support_fwhm
    lower = initial_support_fwhm
    upper = lower
    while pseudo_voigt_ilsf_truncated_mass_fraction(upper, lorentz_fraction) > mass_limit:
        lower = upper
        upper *= 2.0
        if not np.isfinite(upper):
            raise ValueError("requested ILSF truncated mass limit needs unbounded support")
    for _ in range(60):
        midpoint = 0.5 * (lower + upper)
        if pseudo_voigt_ilsf_truncated_mass_fraction(midpoint, lorentz_fraction) > mass_limit:
            lower = midpoint
        else:
            upper = midpoint
    return upper
