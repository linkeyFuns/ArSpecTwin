import numpy as np
import pytest

from workflows.export_m2_10pct_pixels import validate_pixels


def test_pixel_validation_preserves_order_and_values():
    centers, counts = validate_pixels([400, 401], [0, 1.5])
    np.testing.assert_array_equal(centers, [400, 401])
    np.testing.assert_array_equal(counts, [0, 1.5])


@pytest.mark.parametrize(
    "centers,counts",
    [([400, 400], [1, 2]), ([400], [1, 2]), ([400], [-1]), ([400], [float("nan")])],
)
def test_reject_bad_pixel_arrays(centers, counts):
    with pytest.raises(ValueError):
        validate_pixels(centers, counts)
