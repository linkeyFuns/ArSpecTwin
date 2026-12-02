"""Representative-pair pixel metrics; synthetic counts are not plasma data."""

from pathlib import Path

import numpy as np
import pytest

from arspectwin.instrument.general import build_generic_silicon_oes_model
from workflows.build_m2_adjacent_pixel_preview import (
    build,
    compare_counts,
    noisy_frame,
    window_masks,
)


def model():
    return build_generic_silicon_oes_model(
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1e6,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=0.2,
        read_noise_std_counts=3,
        full_well_counts=65535,
        wavelength_min_m=740e-9,
        wavelength_max_m=920e-9,
        pixel_count=1800,
    )


def test_apertures_are_nested_and_require_sampled_lines():
    m = model()
    centers = np.arange(750.0, 850.0, 10)
    masks = window_masks(m.pixel_centers_m * 1e9, centers, [0, 5])
    assert np.all(~masks["two_lines"] | masks["ten_lines"])
    assert masks["two_lines"].sum() == 20
    assert masks["ten_lines"].sum() == 100
    with pytest.raises(ValueError):
        window_masks(m.pixel_centers_m * 1e9, np.r_[centers[:9], 1000], [0, 5])
    with pytest.raises(ValueError):
        window_masks(m.pixel_centers_m * 1e9, centers, [0, 0])


def test_dark_subtracted_brightness_and_additional_pixels():
    m = model()
    q = np.full(1800, 10.02)
    a = np.full(1800, 20.02)
    masks = {"two_lines": np.arange(1800) < 20, "ten_lines": np.arange(1800) < 100}
    rows = compare_counts(q, a, m, masks)
    assert all(r["distance_fixed_variance"] < 1e-12 for r in rows)
    assert all(r["scale_alternative_to_query"] == pytest.approx(0.5) for r in rows)
    a[50:100] += 3
    rows = compare_counts(q, a, m, masks)
    assert rows[1]["distance_fixed_variance"] > rows[0]["distance_fixed_variance"]


def test_saturation_empty_windows_and_bad_counts_are_explicit():
    m = model()
    q = np.full(1800, m.full_well_counts, dtype=float)
    a = np.full(1800, 20.0)
    masks = {"two_lines": np.ones(1800, dtype=bool), "ten_lines": np.ones(1800, dtype=bool)}
    rows = compare_counts(q, a, m, masks)
    assert all(r["status"] == "no_usable_pixels" for r in rows)
    q[0] = np.nan
    with pytest.raises(ValueError):
        compare_counts(q, a, m, masks)


def test_noise_frames_are_reproducible_quantized_and_clipped():
    m = model()
    counts = np.linspace(0, 1e5, 1800)
    a, sat = noisy_frame(counts, m, 17)
    b, _ = noisy_frame(counts, m, 17)
    assert np.array_equal(a, b)
    assert a.min() >= 0 and a.max() <= m.full_well_counts
    assert sat.any() and np.all(a == np.rint(a))  # ADC step is exactly one count.


def test_existing_output_is_not_overwritten(tmp_path: Path):
    with pytest.raises(FileExistsError):
        build(tmp_path)
