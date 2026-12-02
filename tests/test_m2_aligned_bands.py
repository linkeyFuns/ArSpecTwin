import pytest

from workflows.compare_m2_aligned_bands import common_band, sum_signal


def test_common_band_and_dark_removal():
    (i0, j0), (i1, j1) = common_band([0, 1, 2, 3, 4], [0, 2, 4])
    assert (i0, i1, j0, j1) == (0, 4, 0, 2)
    assert sum_signal([1.1, 2.1, 3.1, 4.1], i0, i1, 0.1) == pytest.approx(10)
    assert sum_signal([3.1, 7.1], j0, j1, 0.1) == pytest.approx(10)


def test_no_shared_band_and_invalid_counts_rejected():
    with pytest.raises(ValueError, match="shared pixel boundaries"):
        common_band([0, 1, 2], [0.25, 1.25, 2.25])
    with pytest.raises(ValueError):
        sum_signal([1, float("nan")], 0, 2, 0)
