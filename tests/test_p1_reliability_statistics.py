"""P1-06 reliability statistics configuration and helper tests."""

from __future__ import annotations

import numpy as np
import pytest

from arspectwin.simulate.ar_coupled_theory import build_atm01_dataset
from scripts.run_p1_reliability_statistics import (
    DEFAULT_CONFIG,
    _assumptions,
    _format_cell,
    _gate_flags,
    _load_config,
    _NominalLineModel,
)


def test_reliability_config_declares_scenarios_and_instrument_cases() -> None:
    config = _load_config(DEFAULT_CONFIG)
    assert config["evidence_level"] == "E3"
    scenarios = config["line_reliability"]["scenarios"]
    assert len(scenarios) == 6
    kinds = {item["model_kind"] for item in scenarios}
    assert kinds == {"model_matched", "model_mismatch"}
    assert len(config["line_reliability"]["noise_seeds"]) == 30
    assert len(config["instrument_eedf_cases"]) == 2
    assert int(config["instrument_solve"]["max_evaluations"]) == 140


def test_assumptions_and_line_model_contract() -> None:
    assert _assumptions("nominal").tbr_mode == "detailed_balance"
    assert _assumptions("rate_high").tbr_scale == 10.0
    assert _assumptions("rate_low").ionization_scale == 0.3
    with pytest.raises(ValueError):
        _assumptions("bad")
    model = _NominalLineModel(build_atm01_dataset(), 1.0e18)
    assert len(model.ids) == 29
    vector = model.model_vector(2.0, 1.0e17)
    assert vector.shape == (29,)
    assert np.all(vector > 0.0)
    high = model.model_vector(2.0, 1.0e17, "rate_high")
    assert high.shape == (29,)
    assert not np.allclose(high, vector)


def test_format_cell_finite_contract() -> None:
    assert _format_cell(True, "x") == "true"
    assert _format_cell(None, "x") == ""
    assert _format_cell(1.5, "x") == "1.5"
    with pytest.raises(ValueError):
        _format_cell(float("nan"), "x")
    with pytest.raises(ValueError):
        _format_cell(float("inf"), "x")


def test_gate_flags_separate_model_mismatch_and_parameter_bias() -> None:
    matched_accept = _gate_flags(
        model_kind="model_matched", gate_accept=True, accuracy=True,
    )
    assert matched_accept == {
        "model_matched": True,
        "missed_bias_accept": False,
        "false_accept_model_mismatch": False,
        "false_reject_model_matched": False,
    }
    matched_biased = _gate_flags(
        model_kind="model_matched", gate_accept=True, accuracy=False,
    )
    assert matched_biased["missed_bias_accept"] is True
    assert matched_biased["false_accept_model_mismatch"] is False
    mismatch_accept = _gate_flags(
        model_kind="model_mismatch", gate_accept=True, accuracy=True,
    )
    assert mismatch_accept["false_accept_model_mismatch"] is True
    assert mismatch_accept["missed_bias_accept"] is False
    mismatch_reject = _gate_flags(
        model_kind="model_mismatch", gate_accept=False, accuracy=False,
    )
    assert mismatch_reject["false_accept_model_mismatch"] is False
    matched_reject = _gate_flags(
        model_kind="model_matched", gate_accept=False, accuracy=True,
    )
    assert matched_reject["false_reject_model_matched"] is True
