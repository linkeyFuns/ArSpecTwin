"""ATM-10 reliability-method tests."""

from __future__ import annotations

import numpy as np

from scripts.atm08_13_common import nominal_model
from scripts.run_atm10_reliability_methods import (
    _line_chi2,
    _make_observation,
    _metric_row,
    _profile_metrics,
)


def test_profile_grid_and_metric_helpers() -> None:
    vector = nominal_model().vector(2.0, 1.0e17)
    sigma = 0.05 * np.maximum(vector, np.max(vector) * 1.0e-6)
    profile = _profile_metrics(vector, sigma, _line_chi2(vector, vector, sigma))
    assert profile["grid_min_chi2"] <= 10.0
    assert profile["grid_min_temperature_eV"] > 1.5
    assert 1.0e16 < profile["grid_min_density_m3"] < 1.0e18
    assert profile["profile_te_runs"] >= 1
    assert profile["profile_ne_runs"] >= 1
    assert profile["grid_local_minima_count"] >= 1
    row = {
        "sample_id": "s", "split": "design", "layer": "core", "noise_label": 101,
        "truth_temperature_eV": 2.0, "truth_density_m3": 1.0e17,
        "estimated_temperature_eV": 2.0, "estimated_density_m3": 1.0e17,
        "te_relative_error": 0.0, "ne_relative_error": 0.0, "accuracy_pass": True,
        "converged": True, "boundary": False, "baseline_gate_accept": True,
    }
    metric = _metric_row("method", "criterion", "design", [row], [row])
    assert metric["accepted_count"] == 1
    assert metric["coverage"] == 1.0
    assert metric["false_reliable_joint_rate"] == 0.0
    assert metric["accuracy_pass_rate_accepted"] == 1.0
    obs = _make_observation({
        "sample_id": "s", "noise_label": 101,
        "observed": vector, "sigma": sigma,
    })
    assert obs.values.shape == vector.shape
    assert np.allclose(obs.variance, sigma ** 2)
