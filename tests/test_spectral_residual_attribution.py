"""Exact additive residual accounting, dark-offset handling and band boundaries."""

import numpy as np
import pytest

from arspectwin.identifiability.spectral_residual_attribution import (
    decompose_residual,
    partition_wavelength_bands,
)


def test_signed_residual_squared_contributions_and_known_dark():
    result = decompose_residual([12, 6, 4], [6, 4, 3], 2.0, dark_counts=2.0)
    np.testing.assert_array_equal(result.residual, [2, 0, 0])
    np.testing.assert_array_equal(result.squared_residual, [4, 0, 0])
    np.testing.assert_array_equal(result.sse_fraction, [1, 0, 0])
    assert result.total_sse == 4
    assert result.query_energy == 120
    assert result.relative_l2 == pytest.approx(np.sqrt(4 / 120))


def test_exact_fit_has_zero_fractions_without_nan():
    result = decompose_residual([2, 4], [1, 2], 2.0)
    assert result.total_sse == 0
    np.testing.assert_array_equal(result.sse_fraction, [0, 0])


@pytest.mark.parametrize(
    "query,candidate,scale,dark",
    [
        ([1], [1, 2], 1, 0),
        ([], [], 1, 0),
        ([[1]], [[1]], 1, 0),
        ([np.nan], [1], 1, 0),
        ([1], [np.inf], 1, 0),
        ([0], [1], 1, 0),
        ([1], [0], 1, 2),
        ([1], [1], -1, 0),
        ([1], [1], True, 0),
        ([1], [1], np.inf, 0),
        ([1], [1], 1, -1),
        ([1e308], [1], 1, 0),
    ],
)
def test_invalid_residual_contract_rejected(query, candidate, scale, dark):
    with pytest.raises(ValueError):
        decompose_residual(query, candidate, scale, dark_counts=dark)


def test_bands_are_left_closed_right_open_except_last_edge():
    sse, counts = partition_wavelength_bands([650, 675, 700], [1, 2, 4], [650, 675, 700])
    np.testing.assert_array_equal(sse, [1, 6])
    np.testing.assert_array_equal(counts, [1, 2])
    assert sse.sum() == 7 and counts.sum() == 3


@pytest.mark.parametrize(
    "axis,squared,edges",
    [
        ([650, 651], [1], [650, 700]),
        ([650, 650], [1, 2], [650, 700]),
        ([649, 651], [1, 2], [650, 700]),
        ([650, 701], [1, 2], [650, 700]),
        ([650], [-1], [650, 700]),
        ([650], [np.nan], [650, 700]),
        ([650], [1], [650, 650]),
        ([650], [1], [650, np.inf]),
        ([650], [1], [650]),
    ],
)
def test_invalid_band_partitions_rejected(axis, squared, edges):
    with pytest.raises(ValueError):
        partition_wavelength_bands(axis, squared, edges)
