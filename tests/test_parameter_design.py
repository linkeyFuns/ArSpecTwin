from __future__ import annotations

import numpy as np
import pytest

from arspectwin.simulate import ParameterRange, sample_parameter_design


def test_sobol_design_is_reproducible_and_within_bounds() -> None:
    parameters = (
        ParameterRange("linear", 1.0, 2.0),
        ParameterRange("log", 1e10, 1e14, scale="log"),
    )
    first = sample_parameter_design(parameters, 16, method="sobol", seed=42)
    second = sample_parameter_design(parameters, 16, method="sobol", seed=42)
    np.testing.assert_array_equal(first.values, second.values)
    assert np.all((first.values[:, 0] >= 1.0) & (first.values[:, 0] <= 2.0))
    assert np.all((first.values[:, 1] >= 1e10) & (first.values[:, 1] <= 1e14))
    assert set(first.as_columns()) == {"linear", "log"}


def test_lhs_design_is_stratified_in_one_dimension() -> None:
    design = sample_parameter_design(
        (ParameterRange("value", 0.0, 1.0),),
        8,
        method="lhs",
        seed=7,
    )
    strata = np.floor(design.unit_samples[:, 0] * 8).astype(int)
    np.testing.assert_array_equal(np.sort(strata), np.arange(8))


def test_sobol_requires_power_of_two() -> None:
    with pytest.raises(ValueError, match="power of two"):
        sample_parameter_design(
            (ParameterRange("value", 0.0, 1.0),),
            10,
            method="sobol",
            seed=0,
        )


def test_log_range_must_be_positive() -> None:
    with pytest.raises(ValueError, match="must be positive"):
        ParameterRange("invalid", 0.0, 1.0, scale="log")

