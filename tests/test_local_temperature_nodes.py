"""Scoped request and saved-library expansion; no rate averaging or CR solves."""

import numpy as np
import pytest

from workflows.build_m2_local_nodes import LocalNodeRequest
from workflows.m2_local_nodes_output import expand_saved_candidates


def request():
    return dict(
        schema_version="1.0.0",
        temperatures_eV=[2.25, 2.75],
        electron_density_m3=1e16,
        beta_1s4=0.01,
        beta_1s2=0.1,
    )


def test_authorized_request():
    assert LocalNodeRequest.model_validate(request()).temperatures_eV == (2.25, 2.75)


@pytest.mark.parametrize(
    "change",
    [
        dict(temperatures_eV=[2.25, 2.25]),
        dict(temperatures_eV=[2.5, 2.75]),
        dict(temperatures_eV=["2.25", 2.75]),
        dict(electron_density_m3=1e17),
        dict(beta_1s4=0.1),
        dict(unknown=1),
    ],
)
def test_out_of_scope_request_rejected(change):
    with pytest.raises(ValueError):
        LocalNodeRequest.model_validate(dict(request(), **change))


def base():
    return dict(
        temperature_eV=np.array([1.0, 2.0, 3.0, 4.0, 5.0]),
        candidate_line_radiance=np.ones((2, 5, 3)),
        candidate_expected_counts=np.ones((2, 5, 4)),
        candidate_ids=np.array([[f"p{p}-t{t}" for t in range(5)] for p in range(2)]),
    )


def test_expansion_preserves_old_candidates_and_excludes_query():
    old = base()
    temperatures, lines, counts, ids = expand_saved_candidates(
        old, (2.25, 2.75), np.full((2, 2, 3), 2.0), np.full((2, 2, 4), 3.0)
    )
    np.testing.assert_array_equal(temperatures, [1, 2, 2.25, 2.75, 3, 4, 5])
    np.testing.assert_array_equal(lines[:, [0, 1, 4, 5, 6]], old["candidate_line_radiance"])
    np.testing.assert_array_equal(counts[:, [0, 1, 4, 5, 6]], old["candidate_expected_counts"])
    np.testing.assert_array_equal(ids[:, [0, 1, 4, 5, 6]], old["candidate_ids"])
    assert 2.5 not in temperatures


@pytest.mark.parametrize(
    "temps,shape", [((2.5, 2.75), (2, 2, 3)), ((2.25, 2.25), (2, 2, 3)), ((2.25, 2.75), (2, 3, 3))]
)
def test_invalid_or_leaking_expansion_rejected(temps, shape):
    with pytest.raises(ValueError):
        expand_saved_candidates(base(), temps, np.ones(shape), np.ones((2, 2, 4)))
