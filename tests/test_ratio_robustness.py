"""Synthetic grids pin robustness, temperature response and same-upper exclusions."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic import load_atomic_snapshot


def api():
    assert importlib.util.find_spec("arspectwin.spectra.ratio_robustness") is not None, (
        "temperature-sensitive ratio screening is not implemented"
    )
    from arspectwin.spectra import ratio_robustness

    return ratio_robustness


def grid():
    # Axes:density,temperature,nuisance,line. R grows2→4→8; nuisance factor1.05.
    z = np.ones((2, 3, 2, 2))
    z[:, :, :, 0] = np.array([2.0, 4.0, 8.0])[None, :, None] * np.array([1.0, 1.05])[None, None, :]
    return z


def evaluate(z, **kwargs):
    settings = dict(
        temperature_eV=(1.0, 3.0, 5.0),
        upper_state_ids=("upper-a", "upper-b"),
        numerator_index=0,
        denominator_index=1,
        min_endpoint_ratio_change=0.1,
        max_nuisance_ratio_factor=1.1,
    )
    settings.update(kwargs)
    return api().evaluate_ratio(z, **settings)


def test_robust_monotonic_grid_matches_hand_derived_log_metrics():
    r = evaluate(grid())
    assert r.eligible
    assert r.monotonic_direction == "increasing"
    assert r.worst_nuisance_ratio_factor == pytest.approx(1.05)
    assert r.min_temperature_log_span == pytest.approx(np.log(4))
    assert r.confounding_score == pytest.approx(np.log(1.05) / np.log(4))


def test_density_is_included_in_nuisance_envelope_and_inverse_orientation_is_equivalent():
    z = grid()
    z[1, :, :, 0] *= 2
    r = evaluate(z)
    assert r.worst_nuisance_ratio_factor == pytest.approx(2.1)
    assert not r.eligible and "nuisance_spread_above_limit" in r.rejection_reasons
    inverse = evaluate(z, numerator_index=1, denominator_index=0)
    assert inverse.confounding_score == pytest.approx(r.confounding_score)
    assert inverse.monotonic_direction == "decreasing"


def test_flat_or_nonmonotonic_ratio_is_not_promoted_for_robustness():
    flat = evaluate(np.ones((2, 3, 2, 2)))
    assert not flat.eligible and flat.confounding_score is None
    assert "insufficient_Te_span" in flat.rejection_reasons
    z = grid()
    z[:, 1, :, 0] = 20
    assert not evaluate(z).eligible
    z = grid()
    z[1, :, :, 0] = np.array([8.0, 4.0, 2.0])[:, None]
    assert evaluate(z).monotonic_direction == "not_common_monotonic"


def test_same_upper_lines_invalid_controls_and_bad_arrays_rejected():
    for options in [
        dict(upper_state_ids=("same", "same")),
        dict(numerator_index=True),
        dict(temperature_eV=(1.0, 5.0, 3.0)),
        dict(max_nuisance_ratio_factor=0.9),
    ]:
        with pytest.raises(ValueError):
            evaluate(grid(), **options)
    for z in [np.ones((2, 3, 2)), np.zeros((2, 3, 2, 2)), grid() * float("nan")]:
        with pytest.raises(ValueError):
            evaluate(z)


@pytest.mark.local_reports
def test_representatives_are_in_band_unique_upper_and_strongest_energy_weighted_branch():
    root = Path(__file__).resolve().parents[1]
    atomic = load_atomic_snapshot(
        root / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
    ).snapshot
    reps = api().representative_branches(atomic, wavelength_min_nm=650.0, wavelength_max_nm=1100.0)
    assert len(reps) == 10
    assert len({t.upper_level_id for t in reps}) == 10
    assert all(650 <= t.wavelength_nm <= 1100 for t in reps)
    levels = {level.level_id: level for level in atomic.levels}
    for t in reps:

        def factor(branch):
            return branch.einstein_a_s * (
                levels[branch.upper_level_id].energy_eV - levels[branch.lower_level_id].energy_eV
            )

        alternatives = [
            b
            for b in atomic.transitions
            if b.upper_level_id == t.upper_level_id and 650 <= b.wavelength_nm <= 1100
        ]
        assert factor(t) == max(factor(b) for b in alternatives)


def test_unrepresentable_envelope_is_rejected_not_capped_as_a_finite_bound():
    z = np.ones((2, 3, 2, 2))
    z[0, :, :, 0] = 1e-300
    z[1, :, :, 0] = 1e300
    with pytest.raises(ValueError, match="envelope"):
        evaluate(z)
