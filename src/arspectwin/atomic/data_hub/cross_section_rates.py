"""Shared Maxwellian averaging for tabulated cross sections (research candidates)."""
# ruff: noqa: E501

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.constants import e as ELEMENTARY_CHARGE_C
from scipy.constants import m_e as ELECTRON_MASS_KG
from scipy.constants import pi


def maxwellian_rate_from_cross_section(cross_section: Any, temp_eV: float) -> float:
    """Maxwell-average a tabulated cross section with log-log interpolation on a dense grid."""
    energies_eV = np.asarray(cross_section.energy_grid_eV, dtype=np.float64)
    sigma_m2 = np.asarray(cross_section.cross_section_m2, dtype=np.float64)
    positive = (energies_eV > 0.0) & (sigma_m2 > 0.0)
    if not np.any(positive):
        return 0.0
    e_min = float(energies_eV[positive].min())
    e_max = min(float(energies_eV.max()), 1000.0)
    dense_eV = np.geomspace(e_min, e_max, 20000)
    dense_sigma = np.exp(
        np.interp(np.log(dense_eV), np.log(energies_eV[positive]), np.log(sigma_m2[positive]))
    )
    e_j = dense_eV * ELEMENTARY_CHARGE_C
    velocity = np.sqrt(2.0 * e_j / ELECTRON_MASS_KG)
    kt_j = temp_eV * ELEMENTARY_CHARGE_C
    f_e = (2.0 / math.sqrt(pi)) * np.sqrt(e_j) / (kt_j ** 1.5) * np.exp(-e_j / kt_j)
    return float(np.trapezoid(dense_sigma * velocity * f_e, e_j))
