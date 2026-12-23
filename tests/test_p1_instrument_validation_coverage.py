"""P1-05 instrument validation / nonlinear coverage helper tests."""

from __future__ import annotations

import numpy as np
import pytest

from arspectwin.simulate.ar_coupled_theory import build_atm01_dataset
from scripts.run_p1_instrument_validation_coverage import (
    DEFAULT_CONFIG,
    _aligned_assumptions,
    _cell_text,
    _coverage_rng_seed,
    _coverage_summary,
    _line_observation,
    _LineModel,
    _load_config,
    _parameter_specs,
    _unavailable_coverage_row,
)


def test_validation_config_declares_instrument_and_coverage_settings() -> None:
    config = _load_config(DEFAULT_CONFIG)
    assert config["evidence_level"] == "E3"
    assert len(config["instrument_cases"]) == 4
    assert len(config["profile_coverage"]["cases"]) == 2
    assert len(config["profile_coverage"]["noise_seeds"]) == 20
    assert config["profile_coverage"]["chi2_thresholds"][0] == 1.0
    assert int(config["p1_instrument"]["pixel_count"]) == 4096


def test_assumption_sets_and_parameter_specs_validate() -> None:
    assert _aligned_assumptions("nominal").tbr_mode == "detailed_balance"
    assert _aligned_assumptions("rate_high").tbr_mode == "independent_scale"
    assert _aligned_assumptions("rate_low").ionization_scale == 0.3
    with pytest.raises(ValueError):
        _aligned_assumptions("missing")
    te_spec, ne_spec = _parameter_specs((1.0, 4.5), (1.0e15, 1.0e18))
    assert te_spec.lower == pytest.approx(1.0)
    assert te_spec.upper == pytest.approx(4.5)
    assert ne_spec.upper == pytest.approx(1.0e18)
    assert te_spec.transform == "log" and ne_spec.transform == "log"


def test_line_model_and_observation_have_expected_structure() -> None:
    model = _LineModel(build_atm01_dataset(), 1.0e18)
    assert len(model.ids) == 29
    assert model.wavelengths.shape == (29,)
    assert np.all(np.diff(model.wavelengths) > 0.0)
    values = model.vector(2.0, 1.0e17)
    assert values.shape == (29,) and np.all(values > 0.0)
    sigma = 0.05 * values
    observation = _line_observation("test-obs", model.wavelengths, values, sigma)
    assert observation.values.shape == (29,)
    assert observation.raw_counts is None
    assert observation.data_semantics == "calibrated_radiance"
    edges = np.asarray(observation.coordinate_edges_m)
    assert edges.size == 30 and np.all(np.diff(edges) > 0.0)
    assert np.all(np.asarray(observation.variance) > 0.0)


def test_cell_text_rejects_nonfinite_and_formats_boolean() -> None:
    assert _cell_text("x", True) == "true"
    assert _cell_text("x", None) == ""
    assert _cell_text("x", 2.5) == "2.5"
    with pytest.raises(ValueError):
        _cell_text("x", float("nan"))


def test_coverage_rng_seed_preserves_expected_draws_and_is_row_independent() -> None:
    assert _coverage_rng_seed(0, 201) == 10201
    assert _coverage_rng_seed(1, 201) == 210201
    first = _coverage_rng_seed(1, 201)
    assert _coverage_rng_seed(1, 201) == first


def test_coverage_summary_ignores_unavailable_rows() -> None:
    unavailable = _unavailable_coverage_row(
        "c1", 201, 2.0, 1.0e17, {"status": "blocked", "reason_code": "x"},
    )
    covered = dict(unavailable)
    covered.update({
        "noise_seed": 202,
        "wls_status": "converged",
        "wls_reason_code": None,
        "temperature_relative_error": 0.1,
        "density_relative_error": 0.2,
        "local_1sigma_coverage_temperature": True,
        "local_1sigma_coverage_density": True,
        "local_2sigma_coverage_temperature": True,
        "local_2sigma_coverage_density": True,
        "profile_1sigma_coverage_temperature": True,
        "profile_1sigma_coverage_density": True,
        "profile_2sigma_coverage_temperature": True,
        "profile_2sigma_coverage_density": True,
    })
    summary = _coverage_summary([unavailable, covered])["c1"]
    assert summary["seed_count"] == 2
    assert summary["wls_converged"] == 1
    assert summary["local_1sigma_coverage_temperature"] == 1.0
    assert summary["profile_1sigma_coverage_temperature"] == 1.0
    assert summary["mean_temperature_relative_error"] == pytest.approx(0.1)
