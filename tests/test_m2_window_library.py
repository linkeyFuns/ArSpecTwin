import numpy as np

from workflows.build_m2_window_library import aperture_coverage


def test_window_coverage_preserves_nearest_line_tie_and_reports_clipping() -> None:
    masks, rows = aperture_coverage(
        pixels_nm=np.array([10.125, 10.75, 11.125, 11.875]),
        line_centers_nm=np.array([10.25, 11.25, 12.75]),
        pair_indices=[0, 2],
        low_nm=10.0,
        high_nm=12.0,
        half_width_nm=0.5,
    )
    assert [row["geometric_coverage"] for row in rows] == ["clipped", "full", "outside"]
    assert [row["pixel_count"] for row in rows] == [2, 1, 0]
    np.testing.assert_array_equal(masks["covered_two_line_mask"], [True, True, False, False])
    np.testing.assert_array_equal(masks["covered_ten_line_mask"], [True, True, True, False])
