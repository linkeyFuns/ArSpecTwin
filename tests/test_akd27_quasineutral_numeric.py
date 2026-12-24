"""AKD-24..30 data-independent numerical helper tests."""

from __future__ import annotations

import numpy as np
import pytest

from scripts.run_akd19_23_cr_full_research import (
    _ar3_branch_fractions,
    _charge_density,
    _charge_vector,
    _loglog_curve,
    _propagate_conservative,
)


def test_loglog_curve_interpolates_and_forbids_extrapolation() -> None:
    curve = _loglog_curve(np.asarray([1.0, 4.5]), np.asarray([1.0, 10.0]))
    assert np.isclose(curve[0], 1.0, rtol=1e-14)
    assert np.isclose(curve[-1], 10.0, rtol=1e-14)
    with pytest.raises(ValueError, match="extrapolation forbidden"):
        _loglog_curve(np.asarray([2.0, 4.4]), np.asarray([1.0, 2.0]))


def test_charge_weights_and_unresolved_branch_fractions_conserve() -> None:
    states = [
        {"species": "ArI"},
        {"species": "ArII"},
        {"species": "ArIII"},
        {"species": "ArIII"},
    ]
    assert np.allclose(_charge_vector(states), [0.0, 1.0, 2.0, 2.0])
    assert np.isclose(_charge_density(states, np.asarray([1.0, 2.0, 3.0, 4.0])), 2.0 + 6.0 + 8.0)
    target_by_id = {
        "ArIII:T01": {"species": "ArIII", "degeneracy": 9},
        "ArIII:T02": {"species": "ArIII", "degeneracy": 3},
        "ArIII:T03": {"species": "ArIII", "degeneracy": 1},
        "ArIII:T04": {"species": "ArIII", "degeneracy": 5},
        "ArIII:T05": {"species": "ArIII", "degeneracy": 1},
    }
    statistical = _ar3_branch_fractions(target_by_id, "statistical_3p")
    assert np.isclose(sum(statistical.values()), 1.0)
    assert np.isclose(statistical["ArIII:T01"], 9.0 / 13.0)
    assert np.isclose(statistical["ArIII:T02"], 3.0 / 13.0)
    assert np.isclose(statistical["ArIII:T03"], 1.0 / 13.0)
    assert _ar3_branch_fractions(target_by_id, "all_T01") == {"ArIII:T01": 1.0}
    with pytest.raises(ValueError, match="unsupported"):
        _ar3_branch_fractions(target_by_id, "unknown_mode")


def test_propagate_conservative_returns_mass_and_pre_projection_diagnostics() -> None:
    matrix = np.asarray([[-1.0, 1.0], [1.0, -1.0]], dtype=np.float64)
    y0 = np.asarray([1.0, 0.0], dtype=np.float64)
    y, diagnostics = _propagate_conservative(matrix, y0, 1.0, 1.0)
    assert np.isclose(float(y.sum()), 1.0, rtol=1e-14)
    assert y[0] > 0.0 and y[1] > 0.0
    assert diagnostics["propagation_steps"] >= 1
    assert diagnostics["pre_projection_relative_error_max_step"] >= 0.0
    assert diagnostics["pre_projection_relative_error_last_step"] >= 0.0
    assert diagnostics["projected_steps"] >= 0
