"""P1-04 diagnostic method helpers and configuration tests."""

from __future__ import annotations

import math

import numpy as np
import pytest

from arspectwin.simulate.ar_coupled_theory import build_atm01_dataset
from scripts.run_p1_diagnostic_methods import (
    DEFAULT_CONFIG,
    _csv_value,
    _information_diagnostics,
    _observation_from_lines,
    _ordered_visible_lines,
    _ratio_estimate,
    _read_config,
    _ridge_fit,
    _ridge_predict,
)


def test_method_config_declares_all_methods_and_controls() -> None:
    config = _read_config(DEFAULT_CONFIG)
    assert config["evidence_level"] == "E3"
    assert len(config["test_cases"]) == 6
    kinds = {case["kind"] for case in config["test_cases"]}
    assert kinds == {"in_domain", "rate_mismatch"}
    assert int(config["reference_case"]["max_evaluations"]) >= 300
    assert "Ridge" in config["boundaries"]["note"]
    assert "scikit-learn" in config["boundaries"]["note"]
    assert "instrument_count_validation" in config


def test_ridge_baseline_recovers_linear_map() -> None:
    rng = np.random.default_rng(7)
    features = rng.normal(size=(40, 4))
    coefficients = np.array([1.5, -0.5, 0.25, 2.0])
    targets = 0.7 + features @ coefficients
    model = _ridge_fit(features, targets, alpha=1.0e-10)
    predicted = _ridge_predict(model, features)
    assert np.allclose(predicted, targets, atol=1.0e-6)


def test_aligned_visible_line_proxy_has_29_positive_lines() -> None:
    ids, wavelengths, values = _ordered_visible_lines(
        build_atm01_dataset(), 2.0, 1.0e17, 1.0e18,
    )
    assert len(ids) == 29
    assert wavelengths.shape == (29,) and values.shape == (29,)
    assert np.all(np.diff(wavelengths) > 0.0)
    assert np.all(values > 0.0)
    assert "ArI:4p10->4s4" in ids
    assert "ArI:4p2->4s1" in ids


def test_method_csv_value_rejects_non_finite() -> None:
    assert _csv_value("x", 1.0) == "1.0"
    assert _csv_value("x", True) == "true"
    assert _csv_value("x", None) == ""
    with pytest.raises(ValueError):
        _csv_value("x", float("inf"))


def test_ratio_estimate_interpolates_table() -> None:
    wavelengths = np.array([500.0, 600.0, 700.0])
    observed = np.array([math.exp(1.5) * 100.0, 100.0, 1.0])
    table_te = np.array([1.0, 2.0, 3.0])
    table_log_ratio = np.array([0.0, 1.0, 2.0])

    def predictor(physical):
        te = float(physical["electron_temperature_eV"])
        return np.array([math.exp(te), 1.0, 1.0])

    te_est, ne_est = _ratio_estimate(
        observed, table_te, table_log_ratio, 0, 1, predictor, 1.0e17,
    )
    assert te_est == pytest.approx(2.5)
    assert ne_est > 0.0
    assert wavelengths.size == 3


def test_information_diagnostics_reports_rank_and_coverage() -> None:
    wavelengths = np.array([500.0, 600.0, 700.0])
    observation = _observation_from_lines(
        observation_id="info-test",
        wavelengths_nm=wavelengths,
        values=np.ones(3),
        variance=np.ones(3),
        provenance={"model": "test"},
    )

    def predictor(physical):
        te = float(physical["electron_temperature_eV"])
        ne = float(physical["electron_density_m3"]) * 1.0e-17
        return np.array([te, ne, te + ne])

    info = _information_diagnostics(
        predictor,
        observation,
        2.0,
        1.0e17,
        (1.0, 4.5),
        (1.0e15, 1.0e18),
        relative_step=1.0e-4,
        acceptance_threshold=100.0,
        confidence_sigma=1.0,
        truth_te=2.0,
        truth_ne=1.0e17,
    )
    assert info["available"] is True
    assert info["coverage_te"] is True
    assert info["coverage_ne"] is True
    assert info["accepted"] is True
    assert info["condition_number"] is not None
