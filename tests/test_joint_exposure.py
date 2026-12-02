"""Shared brightness and repeated read-noise/saturation trade-offs."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from tests.test_adjacent_pixel_preview import model
from workflows.build_m2_adjacent_pixel_preview import compare_counts
from workflows.build_m2_joint_exposure import build, compare_joint


def masks():
    return {"two_lines": np.arange(1800) < 20, "ten_lines": np.arange(1800) < 100}


def test_single_frame_matches_existing_comparison():
    m = model()
    q = np.linspace(1, 80000, 1800)
    a = np.linspace(2, 50000, 1800)
    for old, new in zip(
        compare_counts(q, a, m, masks()),
        compare_joint(q[None], a[None], m, (0.1,), masks()),
        strict=True,
    ):
        assert new["distance_fixed_variance"] == pytest.approx(old["distance_fixed_variance"])
        assert new["scale_alternative_to_query"] == pytest.approx(old["scale_alternative_to_query"])
        assert new["usable_measurements"] == old["usable_pixels"]


def test_brightness_is_shared_across_frames():
    m = replace(model(), dark_rate_counts_s=0)
    a = np.full((2, 1800), 10.0)
    q = np.stack([np.full(1800, 20.0), np.full(1800, 40.0)])
    joint = compare_joint(q, a, m, (0.1, 0.1), masks())
    assert all(r["distance_fixed_variance"] > 0 for r in joint)
    for i in (0, 1):
        assert compare_counts(q[i], a[i], m, masks())[0]["distance_fixed_variance"] < 1e-12


def test_splitting_unsaturated_exposure_has_read_noise_cost():
    m = replace(model(), dark_rate_counts_s=0)
    a = np.full(1800, 5.0)
    q = a.copy()
    q[:10] += 2
    joint = compare_joint(np.stack([q, q]), np.stack([a, a]), m, (0.5, 0.5), masks())
    single = compare_joint((2 * q)[None], (2 * a)[None], m, (1.0,), masks())
    assert all(
        a["distance_fixed_variance"] < b["distance_fixed_variance"]
        for a, b in zip(joint, single, strict=True)
    )


def test_short_frame_recovers_saturated_long_pixels():
    m = model()
    q = np.stack([np.full(1800, 1000.0), np.full(1800, 100000.0)])
    rows = compare_joint(q, q, m, (0.01, 1.0), masks())
    assert rows[0]["first_frame_only_pixels"] == rows[0]["unique_usable_pixels"] == 20
    assert rows[0]["usable_measurements"] == rows[0]["excluded_saturated_measurements"] == 20
    assert rows[0]["distance_fixed_variance"] == 0
    assert compare_joint(q[1:], q[1:], m, (1.0,), masks())[0]["status"] == "no_usable_pixels"


def test_invalid_frames_and_exposure_rejected():
    q = np.ones((1, 1800))
    for exposures in [(), (0.0,), (np.nan,), (1.0, 2.0)]:
        with pytest.raises(ValueError):
            compare_joint(q, q, model(), exposures, masks())
    with pytest.raises(ValueError):
        compare_joint(q * np.nan, q, model(), (1.0,), masks())


def test_existing_output_refused(tmp_path: Path):
    with pytest.raises(FileExistsError):
        build(tmp_path)
