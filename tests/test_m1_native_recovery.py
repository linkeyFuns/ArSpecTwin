"""SI adapter tests use algebraic counts, never synthetic atomic constants."""

import numpy as np
import pytest
from scipy.constants import Boltzmann, elementary_charge

from arspectwin.infer import m1_native_forward as backend
from arspectwin.infer import m1_native_recovery as recovery

LOW = np.asarray([1e4, 5e9, 2e-11, 1.5e4, -0.15, -0.25])
HIGH = np.asarray([2.2e4, 2e10, 3.5e-11, 4.5e4, 0.15, 0.35])


def test_starts_are_interior_and_only_depend_on_declared_bounds():
    starts = recovery.starts_from_bounds(LOW, HIGH, (0.25, 0.5, 0.75))
    assert starts.shape == (3, 6) and np.all(starts > LOW) and np.all(starts < HIGH)
    np.testing.assert_allclose(starts[1, :4], np.sqrt(LOW[:4] * HIGH[:4]))
    np.testing.assert_allclose(starts[1, 4:], (LOW[4:] + HIGH[4:]) / 2)
    with pytest.raises(ValueError, match="interior"):
        recovery.starts_from_bounds(LOW, HIGH, (0.0,))


@pytest.mark.parametrize("arm", ["joint_shapes", "fixed_shapes"])
def test_si_fit_preserves_units_masks_and_matches_algebraic_observation(arm):
    # Six independent numerical coordinates repeated twice; not a plasma model.
    center = recovery.starts_from_bounds(LOW, HIGH, (0.5,))[0]
    scales = np.asarray([1e4, 1e10, 1e-11, 1e4, 1, 1])

    def forward(values, exposure):
        return exposure * np.tile(100 + 30 * values / scales, 2)

    counts = forward(center, 0.2)
    counts[0] = np.nan  # Explicit unusable pixel, retained in the input vector.
    mask = np.ones(12, bool)
    mask[0] = False
    result, prediction = recovery.fit_observation_SI(
        counts,
        np.ones(12),
        mask,
        0.2,
        forward,
        LOW,
        HIGH,
        recovery.starts_from_bounds(LOW, HIGH, (0.25, 0.75)),
        arm=arm,
        fixed_shapes=(float(center[4]), float(center[5])),
        full_well_counts=65535,
        relative_solution_tolerance=0.1,
    )
    assert result["row"]["status"] == "converged" and len(result["attempts"]) == 2
    np.testing.assert_allclose(result["row"]["estimated_physical"], center, rtol=1e-5, atol=1e-7)
    np.testing.assert_allclose(prediction[mask], counts[mask], rtol=1e-6)
    assert result["row"]["fit_pixel_count"] == 11


def test_kelvin_conversion_exposure_and_dark_are_applied_once():
    seen = []

    def legacy(encoded):
        physical = np.r_[np.exp(encoded[:4]), encoded[4:]]
        seen.append(physical)
        return np.asarray([12.0, 20.0])  # One-second signal including dark.

    f = backend.NativeForward(np.zeros((4, 2)), legacy)
    point = recovery.starts_from_bounds(LOW, HIGH, (0.5,))[0]
    np.testing.assert_array_equal(f.predict_counts_SI(point, 0.25), [3.0, 5.0])
    assert seen[0][0] == pytest.approx(point[0] * Boltzmann / elementary_charge)
    np.testing.assert_array_equal(seen[0][1:], point[1:])
    with pytest.raises(ValueError, match="exposure"):
        f.predict_counts_SI(point, 0.0)


def test_failed_forward_attempts_are_retained():
    def fail(*a):
        raise ArithmeticError("software-only failed forward")

    result, pred = recovery.fit_observation_SI(
        np.ones(12),
        np.ones(12),
        np.ones(12, bool),
        0.1,
        fail,
        LOW,
        HIGH,
        recovery.starts_from_bounds(LOW, HIGH, (0.25, 0.75)),
        arm="joint_shapes",
        fixed_shapes=(0, 0.05),
        full_well_counts=65535,
        relative_solution_tolerance=0.1,
    )
    assert result["row"]["status"] == "fit_failed" and np.isnan(pred).all()
    assert len(result["attempts"]) == 2 and all(a["error_type"] for a in result["attempts"])


def test_invalid_selected_sigma_does_not_get_silently_dropped():
    sigma = np.ones(12)
    sigma[4] = 0
    result, _ = recovery.fit_observation_SI(
        np.ones(12),
        sigma,
        np.ones(12, bool),
        0.1,
        lambda values, exposure: np.ones(12),
        LOW,
        HIGH,
        recovery.starts_from_bounds(LOW, HIGH, (0.5,)),
        arm="joint_shapes",
        fixed_shapes=(0, 0.05),
        full_well_counts=65535,
        relative_solution_tolerance=0.1,
    )
    assert result["row"]["status"] == "sample_failed" and result["attempts"] == []


def test_backend_gate_retains_outside_tolerance_and_missing_rows():
    expected = np.asarray([20.0, 40.0, 80.0])
    good = recovery.backend_agreement(expected, expected, np.ones(3, bool), 0.1)
    bad = recovery.backend_agreement(expected, expected * 1.1, np.ones(3, bool), 0.1)
    missing = recovery.backend_agreement(expected, expected, np.zeros(3, bool), 0.1)
    assert good["status"] == "within_tolerance"
    assert bad["status"] == "outside_tolerance"
    assert missing["status"] == "numerical_failed" and missing["error"]
