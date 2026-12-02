"""Analytic integrated-count fixtures, not atomic or experimental data."""

import numpy as np
import pytest

from arspectwin.learn.common_bands import extract_common_bands, make_band_geometry


def test_split_pixel_conserves_counts_and_preserves_correlated_uncertainty():
    geometry = make_band_geometry(
        np.array([1.0, 2.0, 3.0]) * 1e-9, np.array([1.0, 1.5, 3.0]) * 1e-9
    )
    np.testing.assert_allclose(geometry.weights, [[0.5, 0], [0.5, 1]], rtol=1e-12)
    result = extract_common_bands(
        geometry,
        np.array([[10.0, 20.0]]),
        np.array([[2.0, 3.0]]),
        np.ones((1, 2), bool),
        np.array([2.0]),
    )
    np.testing.assert_allclose(result.rate_counts_s, [[2.5, 12.5]], rtol=1e-12)
    np.testing.assert_allclose(
        result.covariance_counts2_s2, [[[0.25, 0.25], [0.25, 2.5]]], rtol=1e-12
    )
    assert result.valid.all()
    assert result.rate_counts_s.sum() == pytest.approx(15.0)
    assert result.covariance_counts2_s2.sum() == pytest.approx(13 / 4)
    assert np.linalg.eigvalsh(result.covariance_counts2_s2[0]).min() >= -1e-12


def test_flat_count_density_agrees_across_native_grids_in_si():
    bands = np.array([650.0, 703.0, 744.0, 799.0, 850.0, 950.0]) * 1e-9
    for pixel_count in (7, 91, 4096):
        edges = np.linspace(650e-9, 950e-9, pixel_count + 1)
        exposure = np.array([0.06, 0.16])
        density_counts_s_m = 2e9  # Controlled analytic observation density, not a calibration.
        counts = exposure[:, None] * density_counts_s_m * np.diff(edges)[None, :]
        geometry = make_band_geometry(edges, bands)
        result = extract_common_bands(
            geometry, counts, np.sqrt(counts), np.ones_like(counts, bool), exposure
        )
        np.testing.assert_allclose(
            result.rate_counts_s,
            np.broadcast_to(density_counts_s_m * np.diff(bands), (2, 5)),
            rtol=2e-12,
            atol=1e-12,
        )
        np.testing.assert_allclose(geometry.weights.sum(axis=0), 1.0, rtol=1e-12)
        assert result.valid.all()


def test_identity_geometry_and_negative_observations_are_not_clipped():
    edges = np.array([1.0, 2.0, 3.0]) * 1e-9
    geometry = make_band_geometry(edges, edges)
    counts = np.array([[-2.0, 10.0]])
    before = counts.copy()
    result = extract_common_bands(
        geometry, counts, np.ones_like(counts), np.ones_like(counts, bool), np.array([0.5])
    )
    np.testing.assert_array_equal(geometry.weights, np.eye(2))
    np.testing.assert_array_equal(result.rate_counts_s, [[-4.0, 20.0]])
    np.testing.assert_array_equal(counts, before)


def test_missing_pixel_invalidates_touched_bands_without_zero_imputation():
    geometry = make_band_geometry(
        np.array([1.0, 2.0, 3.0, 4.0]) * 1e-9, np.array([1.0, 1.5, 3.0, 4.0]) * 1e-9
    )
    result = extract_common_bands(
        geometry,
        np.array([[np.nan, 20.0, 30.0]]),
        np.array([[np.nan, 2.0, 3.0]]),
        np.array([[False, True, True]]),
        np.array([1.0]),
    )
    np.testing.assert_array_equal(result.valid, [[False, False, True]])
    assert np.isnan(result.rate_counts_s[0, :2]).all()
    assert np.isnan(result.covariance_counts2_s2[0, :2]).all()
    assert result.rate_counts_s[0, 2] == 30.0
    assert result.partial_rate_counts_s[0, 1] == 20.0
    assert result.status[0, 1] == "incomplete_pixels"


def test_whole_pixel_ablation_records_actual_subset_and_no_shared_pixel_covariance():
    geometry = make_band_geometry(
        np.array([1.0, 2.0, 3.0, 4.0]) * 1e-9, np.array([1.0, 2.5, 4.0]) * 1e-9, mode="whole_pixels"
    )
    np.testing.assert_array_equal(geometry.weights, [[1, 0, 0], [0, 0, 1]])
    np.testing.assert_allclose(geometry.covered_width_m, [1e-9, 1e-9])
    np.testing.assert_allclose(geometry.effective_bounds_m, [[1e-9, 2e-9], [3e-9, 4e-9]])
    result = extract_common_bands(
        geometry,
        np.array([[10.0, 20.0, 30.0]]),
        np.ones((1, 3)),
        np.ones((1, 3), bool),
        np.array([1.0]),
    )
    np.testing.assert_array_equal(result.rate_counts_s, [[10, 30]])
    assert result.valid.all() and (result.status == "ready_native_subset").all()
    assert result.covariance_counts2_s2[0, 0, 1] == 0


def test_outside_domain_and_empty_whole_pixel_band_preserve_invalid_status():
    edges = np.array([1.0, 2.0, 3.0]) * 1e-9
    for mode, bands, status in (
        ("fractional_overlap", [0.5, 1.5], "out_of_domain"),
        ("whole_pixels", [1.2, 1.8], "no_native_pixels"),
    ):
        geometry = make_band_geometry(edges, np.array(bands) * 1e-9, mode=mode)
        result = extract_common_bands(
            geometry, np.ones((1, 2)), np.ones((1, 2)), np.ones((1, 2), bool), np.array([1.0])
        )
        assert not result.valid.any() and np.isnan(result.rate_counts_s).all()
        assert result.status[0, 0] == status


@pytest.mark.parametrize(
    "edges,bands,mode",
    [
        ([1, 1, 2], [1, 2], "fractional_overlap"),
        ([1, 2], [2, 1], "fractional_overlap"),
        ([0, 2], [1, 2], "fractional_overlap"),
        ([1, np.nan], [1, 2], "fractional_overlap"),
        ([1, 2], [1, 2], "unsupported"),
    ],
)
def test_invalid_geometry_is_rejected(edges, bands, mode):
    with pytest.raises(ValueError):
        make_band_geometry(np.array(edges) * 1e-9, np.array(bands) * 1e-9, mode=mode)


@pytest.mark.parametrize("change", ["mask", "counts", "sigma", "exposure", "shape"])
def test_inconsistent_numeric_input_is_not_silently_accepted(change):
    geometry = make_band_geometry(np.array([1, 2, 3.0]) * 1e-9, np.array([1, 3.0]) * 1e-9)
    counts, sigma, mask, exposure = (
        np.ones((1, 2)),
        np.ones((1, 2)),
        np.ones((1, 2), bool),
        np.ones(1),
    )
    if change == "mask":
        mask = mask.astype(float)
    elif change == "counts":
        counts[0, 0] = np.nan
    elif change == "sigma":
        sigma[0, 0] = -1
    elif change == "exposure":
        exposure[0] = 0
    else:
        counts = counts[:, :1]
    with pytest.raises(ValueError):
        extract_common_bands(geometry, counts, sigma, mask, exposure)
