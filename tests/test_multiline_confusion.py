"""Hand-derived shape distances and discrete temperature alternatives."""

import importlib.util

import numpy as np
import pytest


def api():
    assert importlib.util.find_spec("arspectwin.identifiability.multiline_confusion") is not None, (
        "brightness-profiled multi-line comparison is not implemented"
    )
    from arspectwin.identifiability import multiline_confusion

    return multiline_confusion


def test_minimax_distance_is_half_log_ratio_range_not_an_arbitrary_normalization():
    # First/second line-wise ratios=1/2,1/8: optimal scale=1/4,
    # residual factors=2 and1/2, so d=ln2, not ln4 or0.
    d = api().profiled_shape_distances([[1.0, 1.0], [2.0, 8.0]])
    assert d.shape == (2, 2)
    assert d[0, 1] == pytest.approx(np.log(2))
    assert np.array_equal(d, d.T)
    assert np.array_equal(d.diagonal(), [0.0, 0.0])


def test_independent_brightness_and_line_permutation_leave_distance_unchanged():
    z = np.array([[1.0, 2.0, 4.0], [2.0, 8.0, 32.0], [7.0, 14.0, 28.0]])
    d = api().profiled_shape_distances(z)
    changed = api().profiled_shape_distances((z * [[4.0], [0.01], [80.0]])[:, [2, 0, 1]])
    np.testing.assert_allclose(changed, d, atol=2e-15, rtol=1e-14)
    assert d[0, 2] == pytest.approx(0, abs=1e-15)
    assert d[0, 1] == pytest.approx(np.log(2))


def test_extra_lines_cannot_reduce_the_same_pairs_minimax_shape_distance():
    z = [[1.0, 1.0, 1.0], [2.0, 2.0, 8.0]]
    assert api().profiled_shape_distances(np.array(z)[:, :2])[0, 1] == 0
    assert api().profiled_shape_distances(z)[0, 1] == pytest.approx(np.log(2))


def test_extreme_positive_radiances_are_compared_in_log_space_without_overflow():
    d = api().profiled_shape_distances([[1e-300, 1e300], [1e300, 1e-300]])
    assert np.isfinite(d).all()
    assert d[0, 1] == pytest.approx(600 * np.log(10))


@pytest.mark.parametrize("z", [[], [[1.0]], [[0.0, 1.0]], [[1.0, float("nan")]], [1, 2]])
def test_invalid_line_arrays_are_rejected(z):
    with pytest.raises(ValueError):
        api().profiled_shape_distances(z)


def test_nearest_alternative_excludes_same_temperature_and_respects_known_density():
    # Two ne groups. Same-ne Te1/3 ratio contrast gives d=ln2.
    # Unknown-ne adds exact cross-Te shape copies, so d=0 for every sample.
    z = [[1, 1], [1, 4], [1, 4], [1, 1]]
    d = api().profiled_shape_distances(z)
    settings = dict(temperature_eV=[1, 3, 1, 3], electron_density_m3=[1e15, 1e15, 1e16, 1e16])
    known = api().nearest_temperature_alternatives(d, **settings, density_known=True)
    assert known.nearest_indices.tolist() == [1, 0, 3, 2]
    np.testing.assert_allclose(known.log_distances, np.log(2))
    assert known.compared_unordered_pairs == 2
    unknown = api().nearest_temperature_alternatives(d, **settings, density_known=False)
    assert unknown.nearest_indices.tolist() == [3, 2, 1, 0]
    assert np.array_equal(unknown.log_distances, np.zeros(4))
    assert unknown.compared_unordered_pairs == 4


def test_ties_use_first_saved_index_and_missing_alternatives_rejected():
    d = np.zeros((3, 3))
    result = api().nearest_temperature_alternatives(
        d, temperature_eV=[1, 3, 5], electron_density_m3=[1, 1, 1], density_known=True
    )
    assert result.nearest_indices.tolist() == [1, 0, 0]
    for options in [
        dict(temperature_eV=[1, 1, 1], electron_density_m3=[1, 1, 1], density_known=False),
        dict(temperature_eV=[1, 3, 5], electron_density_m3=[1, 2, 3], density_known=True),
        dict(temperature_eV=[1, 3], electron_density_m3=[1, 1, 1], density_known=False),
    ]:
        with pytest.raises(ValueError):
            api().nearest_temperature_alternatives(d, **options)


def test_bad_distance_matrices_and_nonboolean_density_mode_rejected():
    settings = dict(temperature_eV=[1, 3], electron_density_m3=[1, 1], density_known=False)
    for d in [[[0, 1], [2, 0]], [[0, -1], [-1, 0]], [[1, 1], [1, 0]]]:
        with pytest.raises(ValueError):
            api().nearest_temperature_alternatives(d, **settings)
    settings["density_known"] = 1
    with pytest.raises(ValueError):
        api().nearest_temperature_alternatives(np.zeros((2, 2)), **settings)
