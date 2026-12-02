"""Observation-only ranking contracts on synthetic source-rate templates."""

from dataclasses import replace

import numpy as np
import pytest

from arspectwin.infer.m2_multiexposure_library import rank_multiexposure_counts
from tests.test_adjacent_pixel_preview import model


def fixture():
    m = replace(model(), dark_rate_counts_s=0)
    rates = np.ones((2, 1800))
    rates[0, :10] = 10
    rates[1, 10:20] = 10
    return m, rates, np.arange(1800) < 20


def test_recovers_shape_brightness_and_deterministic_ties():
    m, rates, aperture = fixture()
    times = np.array([0.01, 1.0])
    q = times[:, None] * rates[1] * 3
    result = rank_multiexposure_counts(q, times, rates, ("a", "b"), m, aperture)
    assert result.candidates[0].candidate_id == "b"
    assert result.candidates[0].brightness_scale == pytest.approx(3)
    assert result.candidates[0].weighted_sse < 1e-20
    tied = rank_multiexposure_counts(q, times, rates[[1, 1]], ("z", "a"), m, aperture)
    assert [r.candidate_id for r in tied.candidates] == ["a", "z"]


def test_bright_templates_cannot_discard_observations():
    m, rates, aperture = fixture()
    q = rates[0][None] * 2
    a = rank_multiexposure_counts(q, [1], rates, ("a", "b"), m, aperture)
    b = rank_multiexposure_counts(q, [1], rates * 1e6, ("a", "b"), m, aperture)
    assert a.usable_measurements == b.usable_measurements == 20
    assert a.candidates[0].candidate_id == b.candidates[0].candidate_id == "a"
    assert b.candidates[0].brightness_scale == pytest.approx(2e-6)
    np.testing.assert_allclose(
        [r.weighted_sse for r in a.candidates], [r.weighted_sse for r in b.candidates], atol=1e-20
    )


def test_brightness_shared_and_no_dark_clipping():
    m, rates, aperture = fixture()
    q = np.stack([rates[0] * 2, rates[0] * 4])
    result = rank_multiexposure_counts(q, [1, 1], rates[:1], ("a",), m, aperture)
    assert result.candidates[0].weighted_sse > 0
    dark_model = replace(m, dark_rate_counts_s=3)
    result = rank_multiexposure_counts(
        np.ones((1, 1800)), [1], rates[:1], ("a",), dark_model, aperture
    )
    assert result.candidates[0].brightness_scale == 0
    assert result.candidates[0].weighted_sse > 0


def test_observed_masks_and_explicit_missing_pixels():
    m, rates, aperture = fixture()
    q = rates[0][None].copy()
    q[0, 0] = m.full_well_counts
    valid = np.ones(q.shape, dtype=bool)
    valid[0, 1] = False
    out = rank_multiexposure_counts(q, [1], rates, ("a", "b"), m, aperture, valid_mask=valid)
    assert out.usable_measurements == out.unique_usable_pixels == 18


def test_invalid_empty_and_zero_templates_rejected():
    m, rates, aperture = fixture()
    q = rates[0][None]
    for times in ([0], [np.nan], [1, 2]):
        with pytest.raises(ValueError):
            rank_multiexposure_counts(q, times, rates, ("a", "b"), m, aperture)
    with pytest.raises(ValueError):
        rank_multiexposure_counts(q, [1], rates, ("a", "a"), m, aperture)
    with pytest.raises(ValueError):
        rank_multiexposure_counts(q, [1], rates * 0, ("a", "b"), m, aperture)
    with pytest.raises(ValueError):
        rank_multiexposure_counts(q, [1], rates, ("a", "b"), m, aperture & False)
