"""P1-01A identifiability helper and observable-construction tests."""

from __future__ import annotations

import numpy as np
import pytest

from arspectwin.simulate.ar_coupled_theory import build_atm01_dataset
from scripts.run_p1_identifiability import (
    DEFAULT_CONFIG,
    _diagnostics_row,
    _finite_cell,
    _load_config,
    _observable_matrices,
)


def test_identifiability_config_grid_and_reference_line() -> None:
    config = _load_config(DEFAULT_CONFIG)
    grid = config["identifiability"]["grid"]
    assert len(grid["electron_temperature_eV"]) * len(grid["electron_density_m3"]) == 12
    assert len(config["identifiability"]["profile"]["cases"]) == 2
    assert len(config["identifiability"]["multi_start"]["cases"]) == 2
    reference_line = config["identifiability"]["reference_line_transition_id"]
    dataset = build_atm01_dataset()
    transition_ids = {item.transition_id for item in dataset.snapshot.transitions}
    assert reference_line in transition_ids


def test_observable_matrices_absolute_normalized_and_ratio_structure() -> None:
    sensitivity = np.array([
        [6.0, 1.0],
        [4.0, 1.0],
        [2.0, 1.0],
    ], dtype=np.float64)
    radiance = np.array([1.0, 2.0, 1.0], dtype=np.float64)
    inactive = np.array([False, False, False])
    matrices = _observable_matrices(sensitivity, radiance, inactive, reference_index=0)
    absolute = matrices["absolute_log_line_intensity"]
    normalized = matrices["sum_normalized_line_intensity"]
    ratio = matrices["line_ratio_to_reference"]
    assert np.allclose(absolute, sensitivity)
    weights = radiance / radiance.sum()
    assert np.allclose(
        np.sum(weights[:, np.newaxis] * normalized, axis=0),
        np.zeros(2),
    )
    assert np.allclose(ratio[0], np.zeros(2))
    assert np.allclose(ratio[1], [4.0 - 6.0, 0.0])
    for matrix in matrices.values():
        assert matrix.shape == (3, 2)


def test_inactive_rows_are_excluded_from_observable_matrices() -> None:
    sensitivity = np.array([[3.0, 0.0], [0.0, 2.0], [99.0, 99.0]])
    radiance = np.array([2.0, 1.0, 1.0e-20])
    inactive = np.array([False, False, True])
    matrices = _observable_matrices(sensitivity, radiance, inactive, reference_index=0)
    assert matrices["absolute_log_line_intensity"].shape == (2, 2)
    assert matrices["sum_normalized_line_intensity"].shape == (2, 2)


def test_diagnostics_row_reports_full_rank_and_weak_density_direction() -> None:
    matrix = np.array([
        [6.0, 0.0],
        [4.0, 0.0],
        [0.0, 0.001],
    ])
    row = _diagnostics_row(
        "case-a", "p1_band", "normalized", matrix, relative_threshold=1.0e-8,
    )
    assert row["numerical_rank"] == 2
    assert row["condition_number"] is not None
    assert abs(row["weakest_direction_log_density"]) > 0.99
    assert row["fisher_numerical_rank"] == 2


def test_identifiability_finite_cell_rejects_non_finite() -> None:
    assert _finite_cell("x", 2.0) == "2.0"
    assert _finite_cell("x", True) == "true"
    with pytest.raises(ValueError):
        _finite_cell("x", float("nan"))
