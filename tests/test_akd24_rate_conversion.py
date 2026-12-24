"""AKD-24 independent rate conversion and detailed-balance tests."""

from __future__ import annotations

import math

import numpy as np
import pytest

from scripts.ar_cr_rate_conversion import (
    KELVIN_TO_EV,
    classify_adf_nist_transition,
    detailed_balance_deexcitation_rate,
    maxwellian_deexcitation_rate_from_effective_strength,
    maxwellian_excitation_rate_from_effective_strength,
)


def test_adf04_conversion_has_threshold_factor_and_units() -> None:
    te = np.asarray([1.0, 2.0, 4.0])
    ups = np.asarray([2.0, 2.0, 2.0])
    gap = 10.0
    rate = maxwellian_excitation_rate_from_effective_strength(
        ups, te, lower_degeneracy=4, gap_adf_eV=gap
    )
    expected = (
        8.629e-6 * 2.0 / (4.0 * np.sqrt(te / KELVIN_TO_EV)) * np.exp(-gap / te) * 1e-6
    )
    assert np.allclose(rate, expected, rtol=1e-14)
    assert rate[1] > rate[0]  # threshold factor dominates at low Te
    with pytest.raises(ValueError, match="positive"):
        maxwellian_excitation_rate_from_effective_strength(
            ups, np.asarray([0.0, 2.0, 4.0]), lower_degeneracy=4, gap_adf_eV=gap
        )


def test_adf04_deexcitation_matches_detailed_balance() -> None:
    te = np.asarray([1.0, 2.0, 4.0])
    ups = np.asarray([1.5, 2.0, 3.0])
    gap = 4.5
    gl, gu = 4, 6
    exc = maxwellian_excitation_rate_from_effective_strength(
        ups, te, lower_degeneracy=gl, gap_adf_eV=gap
    )
    direct = maxwellian_deexcitation_rate_from_effective_strength(
        ups, te, upper_degeneracy=gu
    )
    by_balance = detailed_balance_deexcitation_rate(
        exc, te, gap_eV=gap, lower_degeneracy=gl, upper_degeneracy=gu
    )
    assert np.allclose(direct, by_balance, rtol=1e-14, atol=1e-300)
    assert np.all(direct > 0.0)


def test_energy_order_conflict_classifier_never_remaps() -> None:
    conflict = classify_adf_nist_transition(
        lower_id="ArII:T08",
        upper_id="ArII:T04",
        adf_lower_index=4,
        adf_upper_index=7,
        adf_gap_eV=0.284,
        nist_gap_eV=-0.237,
    )
    assert conflict["decision"] == "exclude_pending_manual_mapping"
    assert math.isclose(conflict["abs_gap_difference_eV"], 0.521, rel_tol=1e-12)
    normal = classify_adf_nist_transition(
        lower_id="ArII:T01",
        upper_id="ArII:T02",
        adf_lower_index=1,
        adf_upper_index=2,
        adf_gap_eV=0.193,
        nist_gap_eV=0.177,
    )
    assert normal["decision"] == "include_with_adf_gap_threshold"
