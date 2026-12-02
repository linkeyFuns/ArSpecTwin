from types import SimpleNamespace

import numpy as np
import pytest

from workflows.analyze_m2_excited_lines import compare


def test_line_ranking_and_shared_upper_level():
    transitions = [
        SimpleNamespace(upper_level_id="upper", transition_id="a", wavelength_nm=700),
        SimpleNamespace(upper_level_id="upper", transition_id="b", wavelength_nm=800),
    ]
    old = dict(
        state_ids=np.array(["upper"]),
        population_m3=np.array([2.0]),
        line_radiance=np.array([1.0, 3.0]),
    )
    new = dict(
        state_ids=np.array(["upper"]),
        population_m3=np.array([3.0]),
        line_radiance=np.array([1.5, 4.5]),
    )
    rows = compare(transitions, old, new, "test")
    assert [r["transition_id"] for r in rows] == ["b", "a"]
    assert all(r["relative_change"] == pytest.approx(0.5) for r in rows)
    new["line_radiance"][0] = 1.4
    with pytest.raises(ValueError, match="disagree"):
        compare(transitions, old, new, "test")


def test_reject_mismatched_state_order():
    old = dict(state_ids=np.array(["a"]), population_m3=np.array([1.0]), line_radiance=np.array([]))
    new = dict(state_ids=np.array(["b"]), population_m3=np.array([1.0]), line_radiance=np.array([]))
    with pytest.raises(ValueError, match="state order"):
        compare([], old, new, "test")
