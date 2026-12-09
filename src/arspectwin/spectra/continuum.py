"""Electron-ion free-free (Bremsstrahlung) and free-bound (recombination) continuum emission.

All inputs and outputs use strict SI units (wavelength in m, densities in m^-3, T_e in eV,
path length in m, spectral radiance density in W m^-2 sr^-1 m^-1).

References and boundaries:
- Free-free Bremsstrahlung: Rybicki & Lightman (1979) Eq. 5.14b / Kunze (2009) Eq. 6.26,
  derived directly from SI fundamental constants (``scipy.constants``).
- Free-bound recombination: Biberman-Norman xi-factor approximation (Biberman & Norman 1967;
  Hofsaess 1978; Kunze 2009 Sec. 6.2). Uses a configurable effective ``xi_fb`` (default 1.5
  for Ar I optical/NIR continuum) without detailed subshell photoionization edges.
- Assumes Maxwellian electron distribution at ``electron_temperature_eV`` and optically thin
  continuum emission prior to optional slab transfer. Strictly ``simulation_assumption_only``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.constants import c as speed_of_light
from scipy.constants import e as elementary_charge
from scipy.constants import epsilon_0, h, m_e
from scipy.constants import k as boltzmann_k

from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.coordinates import convert_wavelength_medium, wavelength_medium_jacobian

FloatArray = NDArray[np.float64]

# SI prefactor for per-steradian per-metre continuum emissivity:
# C_ff_lambda = [8 * e^6 / (3 * m_e * c^2 * (4*pi*eps_0)^3)] * sqrt(2*pi / (3 * k_B * m_e))
# Units: W m^4 K^(1/2) sr^-1
_COULOMB_E2 = float(elementary_charge) ** 2 / (4.0 * math.pi * float(epsilon_0))
CONTINUUM_SI_PREFACTOR = (
    (8.0 * (_COULOMB_E2**3) / (3.0 * float(m_e) * float(speed_of_light) ** 2))
    * math.sqrt(2.0 * math.pi / (3.0 * float(boltzmann_k) * float(m_e)))
)
EV_TO_KELVIN = float(elementary_charge) / float(boltzmann_k)


@dataclass(frozen=True)
class ContinuumSpectrum:
    """Thin-limit continuum spectral radiance density components in W m^-2 sr^-1 m^-1."""

    wavelength_m: FloatArray
    free_free_W_m2_sr_m: FloatArray
    free_bound_W_m2_sr_m: FloatArray
    total_W_m2_sr_m: FloatArray
    integrated_free_free_W_m2_sr: float
    integrated_free_bound_W_m2_sr: float
    integrated_total_W_m2_sr: float
    wavelength_medium: WavelengthMedium
    simulation_assumption_only: bool = True


def electron_ion_continuum_spectrum(
    wavelength_m: ArrayLike,
    *,
    wavelength_medium: WavelengthMedium | str,
    electron_density_m3: float,
    ion_density_m3: float,
    electron_temperature_eV: float,
    line_of_sight_m: float,
    effective_ion_charge: float = 1.0,
    gaunt_ff: float = 1.2,
    biberman_xi_fb: float = 1.5,
    include_free_free: bool = True,
    include_free_bound: bool = True,
) -> ContinuumSpectrum:
    """Evaluate thin-limit continuum on the declared wavelength-medium coordinate."""

    wl = np.asarray(wavelength_m, dtype=np.float64)
    if wl.ndim != 1 or wl.size < 2 or not np.all(np.isfinite(wl)) or np.any(wl <= 0.0):
        raise ValueError("wavelength_m must be a finite positive 1-D array with at least 2 points")
    if np.any(np.diff(wl) <= 0.0):
        raise ValueError("wavelength_m must be strictly increasing")
    if not math.isfinite(electron_density_m3) or electron_density_m3 < 0.0:
        raise ValueError("electron_density_m3 must be finite and non-negative")
    if not math.isfinite(ion_density_m3) or ion_density_m3 < 0.0:
        raise ValueError("ion_density_m3 must be finite and non-negative")
    if not math.isfinite(electron_temperature_eV) or electron_temperature_eV <= 0.0:
        raise ValueError("electron_temperature_eV must be finite and positive")
    if not math.isfinite(line_of_sight_m) or line_of_sight_m <= 0.0:
        raise ValueError("line_of_sight_m must be finite and positive")
    if not math.isfinite(effective_ion_charge) or effective_ion_charge <= 0.0:
        raise ValueError("effective_ion_charge must be finite and positive")
    if not math.isfinite(gaunt_ff) or gaunt_ff < 0.0:
        raise ValueError("gaunt_ff must be finite and non-negative")
    if not math.isfinite(biberman_xi_fb) or biberman_xi_fb < 0.0:
        raise ValueError("biberman_xi_fb must be finite and non-negative")

    medium = WavelengthMedium(wavelength_medium)
    if medium is WavelengthMedium.AIR:
        formula_wl = convert_wavelength_medium(
            wl, source=WavelengthMedium.AIR, target=WavelengthMedium.VACUUM
        )
        density_jacobian = wavelength_medium_jacobian(
            formula_wl, source=WavelengthMedium.VACUUM, target=WavelengthMedium.AIR
        )
    else:
        formula_wl = wl
        density_jacobian = np.ones_like(wl)

    te_k = electron_temperature_eV * EV_TO_KELVIN
    # Dimensionless photon energy x = h*c / (lambda * k_B * T_e)
    x = (float(h) * float(speed_of_light)) / (formula_wl * float(boltzmann_k) * te_k)
    exp_neg_x = np.exp(-np.clip(x, 0.0, 700.0))
    one_minus_exp = -np.expm1(-np.clip(x, 0.0, 700.0))

    base = (
        CONTINUUM_SI_PREFACTOR
        * (effective_ion_charge**2)
        * electron_density_m3
        * ion_density_m3
        * line_of_sight_m
        / (formula_wl * formula_wl * math.sqrt(te_k))
    )

    ff = (
        np.asarray(base * gaunt_ff * exp_neg_x * density_jacobian, dtype=np.float64)
        if include_free_free
        else np.zeros_like(wl)
    )
    fb = (
        np.asarray(base * biberman_xi_fb * one_minus_exp * density_jacobian, dtype=np.float64)
        if include_free_bound
        else np.zeros_like(wl)
    )
    total = np.asarray(ff + fb, dtype=np.float64)

    return ContinuumSpectrum(
        wavelength_m=wl,
        free_free_W_m2_sr_m=ff,
        free_bound_W_m2_sr_m=fb,
        total_W_m2_sr_m=total,
        integrated_free_free_W_m2_sr=float(np.trapezoid(ff, wl)),
        integrated_free_bound_W_m2_sr=float(np.trapezoid(fb, wl)),
        integrated_total_W_m2_sr=float(np.trapezoid(total, wl)),
        wavelength_medium=medium,
    )
