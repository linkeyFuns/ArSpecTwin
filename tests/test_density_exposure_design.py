"""Expected-count exposure design, equal integration and saturation masking."""

from dataclasses import replace

import numpy as np
import pytest

from tests.test_multiexposure_library import fixture
from workflows.build_m2_density_exposure_design import evaluate_design, saved_density_candidates


def test_expected_frames_scale_source_and_dark_at_same_total_budget():
    m, rates, aperture = fixture()
    m = replace(m, dark_rate_counts_s=0.2)
    single, one, info = evaluate_design(rates[0], rates, ("a", "b"), [1.01], m, aperture)
    joint, two, detail = evaluate_design(rates[0], rates, ("a", "b"), [0.01, 1.0], m, aperture)
    np.testing.assert_allclose(joint.sum(axis=0), single[0], rtol=1e-14)
    np.testing.assert_allclose(joint[0], 0.01 * (rates[0] + 0.2))
    assert info["total_exposure_s"] == detail["total_exposure_s"] == 1.01
    assert one.candidates[0].candidate_id == two.candidates[0].candidate_id == "a"
    assert detail["read_variance_per_pixel"] == pytest.approx(2 * m.read_noise_std_counts**2)
    assert info["read_variance_per_pixel"] == pytest.approx(m.read_noise_std_counts**2)


def test_short_exposure_recovers_saturated_window_without_candidate_masking():
    m, rates, aperture = fixture()
    rates[0, 0] = m.full_well_counts * 2
    _, single, info = evaluate_design(rates[0], rates, ("a", "b"), [1.01], m, aperture)
    _, joint, detail = evaluate_design(rates[0], rates, ("a", "b"), [0.01, 1.0], m, aperture)
    assert detail["short_only_pixels"] == 1
    assert joint.unique_usable_pixels == single.unique_usable_pixels + 1
    assert detail["saturated_window_measurements"] == info["saturated_window_measurements"] == 1
    assert info["nominal_first_saturation_s"] < 1


def test_unsaturated_split_exposure_pays_extra_read_noise_for_shape_residual():
    m, rates, aperture = fixture()
    _, one, _ = evaluate_design(rates[0], rates, ("a", "b"), [1.01], m, aperture)
    _, two, _ = evaluate_design(rates[0], rates, ("a", "b"), [0.01, 1.0], m, aperture)
    a = next(r.weighted_sse for r in one.candidates if r.candidate_id == "b")
    b = next(r.weighted_sse for r in two.candidates if r.candidate_id == "b")
    assert 0 < b < a


@pytest.mark.parametrize("times", [[0], [-1], [np.nan], []])
def test_invalid_exposures_rejected(times):
    m, rates, aperture = fixture()
    with pytest.raises(ValueError):
        evaluate_design(rates[0], rates, ("a", "b"), times, m, aperture)


def test_saved_density_candidates_use_case_identity_not_shared_node_numbers():
    library = dict(
        case_ids=np.array(["joint", "single"]),
        log_ne=np.array([[15.0, 15.500001], [15.0, 15.500009]]),
        source_signal_rates=np.array([np.ones((4, 3)), np.ones((4, 3)) * 2]),
    )
    rates, nodes, labels = saved_density_candidates(library, "single")
    np.testing.assert_array_equal(rates, np.full((4, 3), 2.0))
    assert nodes[1] == 15.500009
    assert labels[1]["log_ne"] == labels[3]["log_ne"] == 15.500009
    with pytest.raises(ValueError, match="identity"):
        saved_density_candidates(library, "missing")
