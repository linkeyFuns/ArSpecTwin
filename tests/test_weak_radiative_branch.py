"""Conservation and analytic population response of an isolated research branch."""

import numpy as np
import pytest

from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)


def api():
    from workflows import build_m2_weak_radiative_branch

    return build_m2_weak_radiative_branch


def fixture():
    a = api()
    states = ("g", a.UPPER, a.LOWER)
    processes = (
        RateProcess("feed", "g", a.UPPER, 1),
        RateProcess("strong", a.UPPER, "g", 10),
        RateProcess("return", a.LOWER, "g", 1),
    )
    return states, processes


def test_two_cell_transfer_and_analytic_steady_population():
    a = api()
    states, ps = fixture()
    changed = a.with_candidate_branch(ps, state_ids=states, candidate_A_s=2)
    original = assemble_rate_matrix(states, ps)
    system = assemble_rate_matrix(states, changed)
    np.testing.assert_array_equal(
        system.matrix_s - original.matrix_s, [[0, 0, 0], [0, -2, 0], [0, 2, 0]]
    )
    np.testing.assert_array_equal(system.matrix_s.sum(axis=0), 0)
    result = solve_population(system, PopulationConstraint(1))
    np.testing.assert_allclose(result.population_m3, [12 / 15, 1 / 15, 2 / 15])
    assert changed[:-1] == ps and len(ps) == 3
    assert changed[-1].process_type == "spontaneous_emission"


def test_zero_returns_same_processes_and_reversed_collision_is_preserved():
    a = api()
    states, ps = fixture()
    assert a.with_candidate_branch(ps, state_ids=states, candidate_A_s=0) is ps
    collision = RateProcess(
        "collision", a.UPPER, a.LOWER, 4, "electron_4p_to_4s", "electron_collision"
    )
    changed = a.with_candidate_branch((*ps, collision), state_ids=states, candidate_A_s=1000)
    assert changed[-2] is collision and changed[-1].rate_s == 1000


@pytest.mark.parametrize("rate", [-1, float("nan"), float("inf")])
def test_invalid_rate_rejected(rate):
    states, ps = fixture()
    with pytest.raises(ValueError, match="finite non-negative"):
        api().with_candidate_branch(ps, state_ids=states, candidate_A_s=rate)


def test_unknown_state_and_existing_spontaneous_branch_rejected():
    a = api()
    states, ps = fixture()
    with pytest.raises(ValueError, match="state"):
        a.with_candidate_branch(ps, state_ids=states[:-1], candidate_A_s=1000)
    changed = a.with_candidate_branch(ps, state_ids=states, candidate_A_s=1000)
    with pytest.raises(ValueError, match="existing"):
        a.with_candidate_branch(changed, state_ids=states, candidate_A_s=1000)
    old = RateProcess("different-id", a.UPPER, a.LOWER, 1, "radiative", "spontaneous_emission")
    with pytest.raises(ValueError, match="existing"):
        a.with_candidate_branch((*ps, old), state_ids=states, candidate_A_s=1000)


@pytest.mark.parametrize("drift", [None, "source", "output"])
def test_source_admission_and_drift_rejection(tmp_path, monkeypatch, drift):
    from arspectwin.learn.m1_frozen_predictor import pin
    from arspectwin.platform.m1_native_jobs import atomic_json

    a = api()
    monkeypatch.setattr(a, "SRC", tmp_path)
    monkeypatch.setattr(a, "ROOT", tmp_path)
    source = tmp_path / "source.txt"
    source.write_text("source", encoding="utf-8")
    candidate = dict(
        candidate_id="radiative-2p5-1s2",
        upper_state=dict(level_id=a.UPPER),
        lower_state=dict(level_id=a.LOWER),
        candidate_A_s=1000,
        current_model_A_s=None,
        human_review_granted=False,
        primary_numeric_entry_verified=False,
    )
    atomic_json(tmp_path / "candidates.json", [candidate])
    atomic_json(
        tmp_path / "packet.json",
        dict(
            sources=[dict(path="source.txt", sha256=pin(source)["sha256"])],
            outputs={"candidates.json": pin(tmp_path / "candidates.json")["sha256"]},
        ),
    )
    atomic_json(
        tmp_path / "verification.json",
        dict(status="passed", packet_sha256=pin(tmp_path / "packet.json")["sha256"]),
    )
    if drift is None:
        accepted, bindings = a.candidate_input()
        assert accepted == candidate and len(bindings) == 4
    else:
        path = source if drift == "source" else tmp_path / "candidates.json"
        path.write_text("changed", encoding="utf-8")
        with pytest.raises(ValueError, match=drift + " drift"):
            a.candidate_input()


def test_build_refuses_existing_output_before_loading_inputs(tmp_path):
    sentinel = tmp_path / "saved.txt"
    sentinel.write_text("preserve", encoding="utf-8")
    with pytest.raises(FileExistsError, match="new independent"):
        api().build(tmp_path)
    assert sentinel.read_text(encoding="utf-8") == "preserve"
