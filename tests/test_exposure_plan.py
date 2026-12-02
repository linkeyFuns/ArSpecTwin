"""Exposure constraints on analytic software arrays; no invented physical data."""

from dataclasses import replace

import numpy as np
import pytest
from test_m1_velocity_noise import model

from arspectwin.instrument.exposure_plan import (
    ExposurePlanningPolicy,
    plan_exposure_from_expected_counts,
)


def policy(**updates):
    values = dict(
        minimum_peak_net_expected_counts=40000.0,
        maximum_full_well_fraction=0.8,
        noise_margin_standard_deviations=3.0,
        minimum_exposure_s=0.001,
        maximum_exposure_s=1.0,
        candidate_exposures_s=(0.1, 0.2, 0.4, 0.5, 1.0),
    )
    return ExposurePlanningPolicy(**(values | updates))


def means():
    # Arbitrary deterministic counts for testing algebra, not a detector calibration.
    return np.full(16, 10000.01)


def plan(**updates):
    values = dict(
        expected_linear_counts=means(),
        reference_exposure_s=0.1,
        model=model(),
        signal_target_mask=np.ones(16, dtype=bool),
        policy=policy(),
    )
    return plan_exposure_from_expected_counts(**(values | updates))


def test_interval_and_longest_supported_candidate():
    result = plan()
    assert result.status == "ready"
    assert result.minimum_exposure_s == pytest.approx(0.4)
    assert 0.51 < result.maximum_exposure_s < 0.53
    assert result.eligible_exposures_s == (0.4, 0.5)
    assert result.selected_exposure_s == 0.5
    assert len(result.candidates) == 5
    assert result.candidates[0].reason_codes == ("signal_target_not_met",)
    assert "headroom_exceeded" in result.candidates[-1].reason_codes
    assert "expected_full_well_exceeded" in result.candidates[-1].reason_codes


def test_upper_limit_satisfies_existing_noise_formula_with_fixed_read_noise():
    result = plan()
    mu = result.detector_peak_rate_counts_s * result.maximum_exposure_s
    variance_constant = 3.0**2 + 1.0**2 / 12.0
    assert mu + 3 * np.sqrt(mu + variance_constant) == pytest.approx(0.8 * 65535)
    assert result.fixed_noise_variance_counts_squared == pytest.approx(variance_constant)


def test_zero_margin_ablation_is_exact_mean_headroom_rule():
    result = plan(policy=policy(noise_margin_standard_deviations=0))
    assert result.maximum_exposure_s == pytest.approx(0.8 * 65535 / 100000.1)


def test_all_pixels_protect_detector_even_outside_signal_mask_and_marked_bad():
    mean = means()
    mean[15] = 50000.01
    mask = np.ones(16, dtype=bool)
    mask[15] = False
    result = plan(
        expected_linear_counts=mean,
        signal_target_mask=mask,
        model=replace(model(), bad_pixel_indices=(15,)),
    )
    assert result.protection_peak_pixel_index == 15
    assert result.signal_peak_pixel_index == 0
    assert result.status == "infeasible_interval"
    assert result.selected_exposure_s is None
    assert result.minimum_exposure_s > result.maximum_exposure_s
    assert len(result.candidates) == 5


def test_dark_is_subtracted_only_from_signal_target_not_protection():
    m = replace(model(), dark_rate_counts_s=200.0)
    result = plan(model=m, expected_linear_counts=np.full(16, 10020.0))
    assert result.signal_peak_rate_counts_s == pytest.approx(100000)
    assert result.detector_peak_rate_counts_s == pytest.approx(100200)
    assert result.minimum_exposure_s == pytest.approx(0.4)


def test_no_signal_and_read_margin_failure_are_explicit_not_zero_error():
    result = plan(expected_linear_counts=np.full(16, 0.01))
    assert result.status == "no_signal"
    assert result.minimum_exposure_s is None and result.selected_exposure_s is None
    margin_failure = plan(policy=policy(noise_margin_standard_deviations=1e6))
    assert margin_failure.status == "read_noise_margin_exceeds_headroom"
    assert margin_failure.selected_exposure_s is None


def test_no_hardware_candidate_does_not_silently_round_continuous_interval():
    result = plan(policy=policy(candidate_exposures_s=(0.1, 0.2, 1.0)))
    assert result.status == "no_supported_candidate"
    assert result.minimum_exposure_s < result.maximum_exposure_s
    assert result.selected_exposure_s is None
    assert len(result.candidates) == 3


def test_hardware_time_limits_are_reported_per_candidate():
    result = plan(policy=policy(minimum_exposure_s=0.45, maximum_exposure_s=0.48))
    assert result.minimum_exposure_s == 0.45 and result.maximum_exposure_s == 0.48
    assert result.status == "no_supported_candidate"
    assert "below_minimum_exposure" in result.candidates[2].reason_codes
    assert "above_maximum_exposure" in result.candidates[3].reason_codes


def test_target_conflict_retains_candidates_and_both_reasons():
    result = plan(
        expected_linear_counts=np.full(16, 11000.01),
        policy=policy(minimum_peak_net_expected_counts=60000),
    )
    assert result.status == "infeasible_interval"
    assert result.selected_exposure_s is None
    assert {c.exposure_s for c in result.candidates} == {0.1, 0.2, 0.4, 0.5, 1.0}
    assert {"signal_target_not_met", "headroom_exceeded"} <= set(result.candidates[3].reason_codes)


def test_rescaling_reference_leaves_plan_invariant_and_does_not_mutate_arrays():
    before = means()
    result = plan(expected_linear_counts=before)
    scaled = plan(expected_linear_counts=before * 2, reference_exposure_s=0.2)
    assert result == scaled
    np.testing.assert_array_equal(before, means())


@pytest.mark.parametrize(
    "update",
    [
        dict(reference_exposure_s=0),
        dict(reference_exposure_s=np.inf),
        dict(model=replace(model(), nonlinearity_curvature=0.1)),
        dict(expected_linear_counts=np.ones(15)),
        dict(expected_linear_counts=np.full(16, np.nan)),
        dict(expected_linear_counts=np.zeros(16)),
        dict(signal_target_mask=np.ones(16, dtype=int)),
        dict(signal_target_mask=np.zeros(16, dtype=bool)),
        dict(model=replace(model(), bad_pixel_indices=(0,))),
    ],
)
def test_invalid_mean_mask_time_or_nonlinearity_rejected(update):
    with pytest.raises(ValueError):
        plan(**update)


@pytest.mark.parametrize(
    "update",
    [
        dict(minimum_peak_net_expected_counts=0),
        dict(maximum_full_well_fraction=1),
        dict(maximum_full_well_fraction=0),
        dict(noise_margin_standard_deviations=-1),
        dict(minimum_exposure_s=2),
        dict(maximum_exposure_s=np.inf),
        dict(candidate_exposures_s=(0.1, 0.1)),
        dict(candidate_exposures_s=(0.2, 0.1)),
        dict(candidate_exposures_s=()),
        dict(candidate_exposures_s=(np.nan,)),
    ],
)
def test_invalid_software_policy_rejected(update):
    with pytest.raises(ValueError):
        policy(**update)
