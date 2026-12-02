"""Synthetic-vector tests for conditional, weighted mismatch directions."""

from __future__ import annotations

import numpy as np
import pytest

from arspectwin.identifiability.m1_response_background_directions import (
    compare_weighted_mismatch_directions,
)


def test_amplitude_projection_separates_shared_offset() -> None:
    response = np.array([1., 1., 0., 0., 0., 0.])
    background = np.array([1., 0., 1., 0., 0., 0.])
    nuisance = np.column_stack([
        np.eye(6)[:, 3], np.eye(6)[:, 4], np.eye(6)[:, 5], np.eye(6)[:, 0]
    ])
    result = compare_weighted_mismatch_directions(
        response, background, np.ones(6), np.ones(6, dtype=bool), nuisance
    )
    assert result["raw"]["cosine"] == pytest.approx(0.5)
    assert result["amplitude_only"]["acute_angle_deg"] == pytest.approx(90.0)
    assert result["all_fit_parameters"]["acute_angle_deg"] == pytest.approx(90.0)
    assert result["all_fit_parameters"]["nuisance_rank"] == 4


def test_absorbed_signature_is_explicit_not_false_orthogonality() -> None:
    nuisance = np.column_stack([
        np.eye(6)[:, 2], np.eye(6)[:, 3], np.eye(6)[:, 4], np.eye(6)[:, 0]
    ])
    result = compare_weighted_mismatch_directions(
        np.eye(6)[:, 0], np.eye(6)[:, 1], np.ones(6),
        np.ones(6, dtype=bool), nuisance,
    )
    assert result["amplitude_only"]["status"] == "signature_absorbed"
    assert result["amplitude_only"]["cosine"] is None
    assert result["amplitude_only"]["response_retained_norm_fraction"] == pytest.approx(0.0)


def test_invalid_weight_or_empty_mask_is_rejected() -> None:
    nuisance = np.ones((6, 4))
    with pytest.raises(ValueError, match="sigma"):
        compare_weighted_mismatch_directions(
            np.ones(6), np.ones(6), np.array([1., 1., 0., 1., 1., 1.]),
            np.ones(6, dtype=bool), nuisance,
        )
    with pytest.raises(ValueError, match="mask"):
        compare_weighted_mismatch_directions(
            np.ones(6), np.ones(6), np.ones(6), np.zeros(6, dtype=bool), nuisance,
        )
