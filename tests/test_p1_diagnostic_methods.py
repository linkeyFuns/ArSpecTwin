"""P1-04 diagnostic method helpers and configuration tests."""

from __future__ import annotations

import numpy as np
import pytest

from arspectwin.simulate.ar_coupled_theory import build_atm01_dataset
from scripts.run_p1_diagnostic_methods import (
    DEFAULT_CONFIG,
    _csv_value,
    _ordered_visible_lines,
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
