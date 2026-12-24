# ruff: noqa: E501
"""AKD-24 testable ADF04 effective-strength to Maxwellian rate conversions (research only)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

KELVIN_TO_EV = 8.617333262e-5
_RATE_CONSTANT_CM3_S = 8.629e-6


def _validate_positive(values: np.ndarray, label: str, *, allow_zero: bool = False) -> None:
    if np.any(~np.isfinite(values)):
        raise ValueError(f"{label} must be finite")
    if allow_zero:
        if np.any(values < 0.0):
            raise ValueError(f"{label} must be nonnegative")
    elif np.any(values <= 0.0):
        raise ValueError(f"{label} must be positive")


def maxwellian_excitation_rate_from_effective_strength(
    effective_strength: np.ndarray,
    temperature_eV: np.ndarray,
    *,
    lower_degeneracy: int,
    gap_adf_eV: float,
) -> np.ndarray:
    """Convert ADF04 ITYP=3 Upsilon to Maxwellian excitation rate in m3/s.

    ADF04 effective collision strengths do not include the threshold Boltzmann
    factor; the conversion explicitly multiplies by exp(-gap_adf / Te).
    """
    ups = np.asarray(effective_strength, dtype=np.float64)
    te = np.asarray(temperature_eV, dtype=np.float64)
    if ups.shape != te.shape:
        raise ValueError("Upsilon and temperature arrays must have the same shape")
    _validate_positive(ups, "effective collision strength", allow_zero=True)
    _validate_positive(te, "electron temperature")
    if isinstance(lower_degeneracy, bool) or not isinstance(lower_degeneracy, int) or lower_degeneracy <= 0:
        raise ValueError("lower degeneracy must be a positive integer")
    if not math.isfinite(gap_adf_eV) or gap_adf_eV < 0.0:
        raise ValueError("ADF transition energy gap must be finite nonnegative")
    te_k = te / KELVIN_TO_EV
    result = _RATE_CONSTANT_CM3_S * ups / (lower_degeneracy * np.sqrt(te_k)) * np.exp(-gap_adf_eV / te) * 1e-6
    if np.any(~np.isfinite(result)) or np.any(result < 0.0):
        raise ValueError("converted excitation rate is not finite nonnegative")
    return result


def maxwellian_deexcitation_rate_from_effective_strength(
    effective_strength: np.ndarray,
    temperature_eV: np.ndarray,
    *,
    upper_degeneracy: int,
) -> np.ndarray:
    """Return deexcitation rate in m3/s from the same ADF04 Upsilon/energy gap."""
    ups = np.asarray(effective_strength, dtype=np.float64)
    te = np.asarray(temperature_eV, dtype=np.float64)
    if ups.shape != te.shape:
        raise ValueError("Upsilon and temperature arrays must have the same shape")
    _validate_positive(ups, "effective collision strength", allow_zero=True)
    _validate_positive(te, "electron temperature")
    if isinstance(upper_degeneracy, bool) or not isinstance(upper_degeneracy, int) or upper_degeneracy <= 0:
        raise ValueError("upper degeneracy must be a positive integer")
    result = _RATE_CONSTANT_CM3_S * ups / (upper_degeneracy * np.sqrt(te / KELVIN_TO_EV)) * 1e-6
    if np.any(~np.isfinite(result)) or np.any(result < 0.0):
        raise ValueError("converted deexcitation rate is not finite nonnegative")
    return result


def detailed_balance_deexcitation_rate(
    excitation_rate_m3_s: np.ndarray,
    temperature_eV: np.ndarray,
    *,
    gap_eV: float,
    lower_degeneracy: int,
    upper_degeneracy: int,
) -> np.ndarray:
    """Compute k_ji = (g_i/g_j) exp(gap/Te) k_ij in m3/s."""
    rate = np.asarray(excitation_rate_m3_s, dtype=np.float64)
    te = np.asarray(temperature_eV, dtype=np.float64)
    if rate.shape != te.shape:
        raise ValueError("rate and temperature arrays must have the same shape")
    _validate_positive(rate, "excitation rate", allow_zero=True)
    _validate_positive(te, "electron temperature")
    if gap_eV < 0.0 or not math.isfinite(gap_eV):
        raise ValueError("gap must be finite nonnegative")
    if lower_degeneracy <= 0 or upper_degeneracy <= 0:
        raise ValueError("degeneracies must be positive")
    result = (lower_degeneracy / upper_degeneracy) * np.exp(gap_eV / te) * rate
    if np.any(~np.isfinite(result)) or np.any(result < 0.0):
        raise ValueError("detailed-balance deexcitation is not finite nonnegative")
    return result


def classify_adf_nist_transition(
    *,
    lower_id: str,
    upper_id: str,
    adf_lower_index: int,
    adf_upper_index: int,
    adf_gap_eV: float,
    nist_gap_eV: float,
) -> dict[str, Any]:
    """Classify a selected ADF04/NIST transition without nearest-energy remapping."""
    base = {
        "lower_id": lower_id,
        "upper_id": upper_id,
        "adf_lower_index": adf_lower_index,
        "adf_upper_index": adf_upper_index,
        "adf_gap_eV": adf_gap_eV,
        "nist_gap_eV": nist_gap_eV,
        "abs_gap_difference_eV": abs(adf_gap_eV - nist_gap_eV) if math.isfinite(adf_gap_eV) and math.isfinite(nist_gap_eV) else None,
    }
    if not (math.isfinite(adf_gap_eV) and math.isfinite(nist_gap_eV)) or adf_gap_eV <= 0.0 or nist_gap_eV <= 0.0:
        return {
            **base,
            "decision": "exclude_pending_manual_mapping",
            "reason": "NIST or ADF energy ordering conflicts; no nearest-energy reassignment allowed",
        }
    return {
        **base,
        "decision": "include_with_adf_gap_threshold",
        "reason": "consistent ordering; excitation threshold and detailed balance use ADF04 energy gap",
    }
