"""Analytic software/numerical fixtures, not atomic or experimental data."""

import numpy as np
import pytest

from arspectwin.identifiability import m1_width_profile as profile
from arspectwin.identifiability.m1_observation_sensitivity import encode_support

LO = np.array([1.0, 1.0, 1.0, 1.0, -0.2, -0.3])
HI = np.array([4.0, 4.0, 4.0, 4.0, 0.2, 0.3])
BASE = np.array([2.0, 2.0, 2.0, 2.0, 0.0, 0.0])
V = np.eye(8)[:, :5]


def forward(p, exposure):
    q = encode_support(p, LO, HI)
    return exposure * (20 + V @ np.array([q[2] + 2 * q[4], q[0], q[1], q[3], q[5]]))


def study(mode="free_shapes", **kwargs):
    options = dict(max_nfev=80, max_forward_calls_per_attempt=256)
    options.update(kwargs)
    return profile.width_profile(
        forward,
        forward(BASE, 1.0),
        np.ones(8),
        np.ones(8, dtype=bool),
        1.0,
        BASE,
        LO,
        HI,
        (1.0, 2.0, 4.0),
        mode=mode,
        **options,
    )


def test_same_baseline_shape_ablation_detects_exact_compensation():
    free, saved = study(), study("saved_shapes")
    assert len(free["points"]) == len(saved["points"]) == 3
    for result in (free, saved):
        assert result["baseline_chi_square"] == pytest.approx(0)
        assert all(r["profile_chi_square"] <= r["frozen_chi_square"] for r in result["points"])
    assert max(r["profile_chi_square"] for r in free["points"]) < 1e-12
    assert saved["points"][0]["profile_chi_square"] == pytest.approx(0.25, abs=1e-10)
    assert saved["points"][2]["profile_chi_square"] == pytest.approx(0.25, abs=1e-10)


@pytest.mark.parametrize("mode", ["free_shapes", "saved_shapes"])
def test_width_is_literal_fixed_and_every_prediction_stays_inside_support(mode):
    seen = []

    def checked(p, exposure):
        assert np.all(p >= LO) and np.all(p <= HI)
        seen.append(p.copy())
        return forward(p, exposure)

    result = profile.width_profile(
        checked,
        forward(BASE, 1),
        np.ones(8),
        np.ones(8, dtype=bool),
        1,
        BASE,
        LO,
        HI,
        (1, 2, 4),
        mode=mode,
        max_nfev=40,
        max_forward_calls_per_attempt=256,
    )
    assert result["prediction_evaluation_count"] == len(seen)
    for row in result["points"]:
        assert row["parameters_SI"][2] == row["width_m"]
        if mode == "saved_shapes":
            assert row["parameters_SI"][4:] == BASE[4:].tolist()
    assert all(p[2] in {1, 2, 4} for p in seen[1:])
    assert len(result["attempts"]) == 6


def test_all_forward_evaluations_including_jacobian_are_budgeted():
    result = study(max_forward_calls_per_attempt=1)
    assert all(a["status"] == "forward_budget_exhausted" for a in result["attempts"])
    assert result["prediction_evaluation_count"] == 1 + 3 + 6
    assert all(a["forward_calls"] == 1 for a in result["attempts"])
    assert all(p["profile_chi_square"] is not None for p in result["points"])
    assert not any(p["status"] == "optimizer_converged" for p in result["points"])


def test_attempt_errors_remain_visible_with_frozen_candidate():
    calls = 0

    def sometimes_bad(p, exposure):
        nonlocal calls
        calls += 1
        if not np.array_equal(p[[0, 1, 3, 4, 5]], BASE[[0, 1, 3, 4, 5]]):
            raise ArithmeticError("analytic software failure")
        return forward(p, exposure)

    result = profile.width_profile(
        sometimes_bad,
        forward(BASE, 1),
        np.ones(8),
        np.ones(8, dtype=bool),
        1,
        BASE,
        LO,
        HI,
        (1, 2, 4),
        mode="free_shapes",
        max_nfev=40,
        max_forward_calls_per_attempt=256,
    )
    assert len(result["attempts"]) == 6 and result["prediction_evaluation_count"] == calls
    assert all(a["status"] == "numerical_failed" for a in result["attempts"])
    assert all(p["status"] == "frozen_candidate_only" for p in result["points"])


def test_masks_are_not_reselected_and_inactive_residuals_stay_nan():
    mask = np.array([True] * 7 + [False])
    y, sigma = forward(BASE, 1), np.ones(8)
    y[-1], sigma[-1] = np.nan, 0
    result = profile.width_profile(
        forward,
        y,
        sigma,
        mask,
        1,
        BASE,
        LO,
        HI,
        (1, 2, 4),
        mode="saved_shapes",
        max_nfev=40,
        max_forward_calls_per_attempt=256,
    )
    assert np.isnan(result["profile_weighted_residuals"][:, ~mask]).all()
    assert np.array_equal(result["fit_mask"], mask)


@pytest.mark.parametrize("bad_sigma", [0, -1, np.nan, np.inf])
def test_bad_active_weights_are_not_silently_dropped(bad_sigma):
    sigma = np.ones(8)
    sigma[0] = bad_sigma
    with pytest.raises(ValueError, match="active"):
        profile.width_profile(
            lambda *args: pytest.fail("should fail before prediction"),
            forward(BASE, 1),
            sigma,
            np.ones(8, dtype=bool),
            1,
            BASE,
            LO,
            HI,
            (1, 2, 4),
            mode="free_shapes",
            max_nfev=40,
            max_forward_calls_per_attempt=256,
        )


@pytest.mark.parametrize("widths", [(0.9, 2), (1, 4.1), (2, 1), (1, 1), (np.nan, 2)])
def test_declared_widths_never_widen_or_clip_original_bounds(widths):
    with pytest.raises(ValueError, match="width"):
        profile.width_profile(
            forward,
            forward(BASE, 1),
            np.ones(8),
            np.ones(8, dtype=bool),
            1,
            BASE,
            LO,
            HI,
            widths,
            mode="free_shapes",
            max_nfev=40,
            max_forward_calls_per_attempt=256,
        )


def test_gaussian_context_uses_sigma_not_fwhm_and_native_pixel_spacing():
    result = profile.resolution_context(np.array([1e-7, 2e-7, 3e-7]), 1e-10, (2e-11, 3.5e-11))
    assert result["pixel_spacing_median_m"] == pytest.approx(1e-7)
    assert result["ilsf_sigma_m"] == pytest.approx(1e-10 / (2 * np.sqrt(2 * np.log(2))))
    for row in result["width_context"]:
        assert row["combined_sigma_m"] ** 2 == pytest.approx(
            row["intrinsic_sigma_m"] ** 2 + result["ilsf_sigma_m"] ** 2, rel=1e-12, abs=0
        )
    assert "independently_estimated_ilsf" not in result
