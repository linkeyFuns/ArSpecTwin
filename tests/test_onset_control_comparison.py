"""Comparison admits only matching physical cases; response direction is descriptive."""

import pytest

from workflows.compare_m2_onset_controls import BASE, CHANGES, aligned_response, control_config


@pytest.mark.parametrize("case", CHANGES)
def test_policy_controls_differ_only_in_policy(case):
    zero = control_config(case, "zero_onset").model_dump()
    clipped = control_config(case, "clipped_table").model_dump()
    assert [k for k in zero if zero[k] != clipped[k]] == ["onset_policy"]
    field, value = CHANGES[case]
    assert [k for k in zero if zero[k] != BASE[k]] == [field]
    assert zero[field] == value


def pair():
    zero = dict(
        BASE,
        case="ne_x2",
        changed_field="electron_density_m3",
        total_signal_ratio=2.0,
        normalized_shape_relative_l2=0.01,
    )
    return zero, dict(
        zero,
        onset_policy="clipped_table",
        total_signal_ratio=2.1,
        normalized_shape_relative_l2=0.02,
    )


def test_metric_difference_and_same_direction():
    result = aligned_response(*pair())
    assert result["same_amplitude_direction"] and result["shape_metric_difference"] == 0.01


def test_direction_flip_is_reported_not_rejected_as_failure():
    zero, clipped = pair()
    clipped["total_signal_ratio"] = 0.5
    assert aligned_response(zero, clipped)["same_amplitude_direction"] is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("case", "other"),
        ("temperature_eV", 2.75),
        ("onset_policy", "zero_onset"),
        ("normalized_shape_relative_l2", float("nan")),
    ],
)
def test_misaligned_or_nonfinite_comparison_rejected(field, value):
    zero, clipped = pair()
    clipped[field] = value
    with pytest.raises(ValueError):
        aligned_response(zero, clipped)
