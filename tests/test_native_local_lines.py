"""Analytic pixel-count fixtures, not atomic, calibration or experimental data."""

import numpy as np
import pytest
from scipy.special import ndtr

from arspectwin.learn.native_local_lines import extract_local_lines, make_local_geometry


def _geometry(mode="native_centers", centres=None):
    edges = np.linspace(700e-9, 702e-9, 201)
    lines = np.array([701.013e-9]) if centres is None else np.asarray(centres)
    return make_local_geometry(edges, lines, np.full(len(lines), 0.08e-9), mode=mode)


@pytest.mark.parametrize("mode", ["native_centers", "fractional_uniform"])
def test_affine_native_background_is_removed_without_truth_or_refitting(mode):
    g = _geometry(mode)
    x = (g.pixel_centers_m - g.line_centers_m[0]) / g.half_width_m[0]
    rates = np.diff(g.pixel_edges_m) * (2e10 + 3e9 * x)
    exposure = np.array([0.1, 0.3])
    counts = exposure[:, None] * rates
    result = extract_local_lines(
        g, counts, np.ones_like(counts), np.ones_like(counts, bool), exposure
    )
    np.testing.assert_allclose(result.rate_counts_s[:, :4], 0, atol=2e-13)
    main = g.region_weights[0, 0] @ rates
    np.testing.assert_allclose(result.rate_counts_s[:, 4], main, rtol=1e-12)
    assert result.valid.all()
    assert g.mode == mode


def test_linear_operator_and_full_covariance_match_independent_cpu_sum():
    g = _geometry(centres=[701.013e-9, 701.17e-9])
    rng = np.random.default_rng(410)
    counts = rng.normal(size=(2, len(g.pixel_centers_m)))
    sigma = rng.uniform(0.2, 2.0, counts.shape)
    exposure = np.array([0.07, 0.2])
    before = counts.copy()
    result = extract_local_lines(g, counts, sigma, np.ones_like(counts, bool), exposure)
    for i in range(2):
        expected = np.array([sum(w * counts[i]) / exposure[i] for w in g.operator])
        covariance = np.array(
            [
                [sum(a * b * sigma[i] ** 2) / exposure[i] ** 2 for b in g.operator]
                for a in g.operator
            ]
        )
        np.testing.assert_allclose(result.rate_counts_s[i], expected, rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(
            result.covariance_counts2_s2[i], covariance, rtol=1e-12, atol=1e-12
        )
        assert np.linalg.eigvalsh(covariance).min() >= -1e-10
    assert np.max(np.abs(result.covariance_counts2_s2[:, :5, 5:])) > 0
    assert g.neighbor_center_counts.max() > 0
    np.testing.assert_array_equal(counts, before)


def test_detector_gaussian_shape_changes_without_calling_it_intrinsic_width():
    g = _geometry()
    amplitudes = 100.0
    observations = []
    for width_m in (0.015e-9, 0.035e-9):
        counts = amplitudes * np.diff(ndtr((g.pixel_edges_m - g.line_centers_m[0]) / width_m))
        observations.append(counts)
    counts = np.asarray(observations)
    r = extract_local_lines(g, counts, np.ones_like(counts), np.ones_like(counts, bool), np.ones(2))
    assert r.rate_counts_s[0, 3] < r.rate_counts_s[1, 3]
    assert r.rate_counts_s[0, 1] > r.rate_counts_s[1, 1]
    assert r.valid.all()


def test_signed_features_and_missing_core_have_explicit_nan_dependencies():
    g = _geometry()
    counts = np.zeros((1, len(g.pixel_centers_m)))
    core = np.flatnonzero(g.region_weights[0, 1] > 0)[0]
    counts[0, core] = -5.0
    sigma, mask = np.ones_like(counts), np.ones_like(counts, bool)
    r = extract_local_lines(g, counts, sigma, mask, np.array([2.0]))
    assert r.rate_counts_s[0, 0] < 0 and r.rate_counts_s[0, 1] < 0
    mask[0, core] = False
    counts[0, core] = sigma[0, core] = np.nan
    r = extract_local_lines(g, counts, sigma, mask, np.array([2.0]))
    assert not r.valid[0, :4].any()
    assert np.isnan(r.rate_counts_s[0, :4]).all()
    assert np.isnan(r.covariance_counts2_s2[0, :4]).all()
    assert r.valid[0, 4] and r.rate_counts_s[0, 4] == 0
    assert (r.status[0, :4] == "incomplete_pixels").all()


def test_geometry_records_whole_native_support_and_boundary_ablation():
    g, alternate = _geometry(), _geometry("fractional_uniform")
    assert set(np.unique(g.region_weights)) <= {0.0, 1.0}
    assert ((alternate.region_weights > 0) & (alternate.region_weights < 1)).any()
    assert not np.array_equal(g.operator, alternate.operator)
    assert g.region_pixel_counts.min() >= 1
    np.testing.assert_allclose(g.half_width_m, [0.16e-9])
    assert np.max(np.abs(g.native_bounds_m - g.requested_bounds_m)) <= 1.01e-11


def test_out_of_domain_and_unresolved_core_are_retained_not_extrapolated():
    g = make_local_geometry(
        np.array([700e-9, 701e-9, 702e-9]), np.array([700.1e-9]), np.array([0.08e-9])
    )
    r = extract_local_lines(g, np.ones((1, 2)), np.ones((1, 2)), np.ones((1, 2), bool), np.ones(1))
    assert not r.valid.any() and np.isnan(r.rate_counts_s).all()
    assert (r.status == "out_of_domain").all()


@pytest.mark.parametrize("bad", ["edges", "centres", "fwhm", "mode", "window"])
def test_invalid_geometry_rejected(bad):
    edges, centres, fwhm = np.linspace(700e-9, 702e-9, 201), np.array([701e-9]), np.array([0.08e-9])
    kwargs = {}
    if bad == "edges":
        edges[1] = edges[0]
    elif bad == "centres":
        centres = np.array([np.nan])
    elif bad == "fwhm":
        fwhm[0] = 0
    elif bad == "mode":
        kwargs["mode"] = "unsupported"
    else:
        kwargs["core_fraction"] = 1.0
    with pytest.raises(ValueError):
        make_local_geometry(edges, centres, fwhm, **kwargs)


@pytest.mark.parametrize("bad", ["shape", "mask", "sigma", "counts", "exposure"])
def test_bad_observation_inputs_rejected(bad):
    g = _geometry()
    counts = np.ones((1, len(g.pixel_centers_m)))
    sigma, mask, t = counts.copy(), np.ones_like(counts, bool), np.array([0.1])
    if bad == "shape":
        counts = counts[:, :-1]
    elif bad == "mask":
        mask = mask.astype(float)
    elif bad == "sigma":
        sigma[0, 0] = -1
    elif bad == "counts":
        counts[0, 0] = np.nan
    else:
        t[0] = 0
    with pytest.raises(ValueError):
        extract_local_lines(g, counts, sigma, mask, t)
