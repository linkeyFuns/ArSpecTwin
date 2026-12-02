"""Per-case checkpoints and failure accounting; cheap synthetic software fixtures."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json
from tests.test_mixing_perturbation import fixture


def inputs():
    four_s, ps = fixture()
    ps = (*ps, RateProcess("feed", "ground", "s0", 0.5))
    case = dict(
        onset_policy="zero_onset",
        temperature_eV=2.5,
        scope="all_six_pairs",
        factor=0.8,
        selected_up_process_ids=[
            p.process_id for p in ps if p.process_group == "electron_4s_mixing_up"
        ],
    )
    base = dict(processes=ps, state_ids=("ground", *four_s), four_s=four_s)
    return case, base


def counters():
    return dict(
        population_solve_attempts=0,
        population_solves=0,
        full_spectrum_forward_attempts=0,
        full_spectrum_forwards=0,
    )


def fake_forward(**kwargs):
    return SimpleNamespace(
        source_wavelength_m=np.array([1.0, 2.0, 3.0]),
        source_spectral_density_W_m2_sr_m=np.array([2.0, 3.0, 4.0]),
        integrated_line_radiance_W_m2_sr=np.array([2.0, 3.0]),
        observation=SimpleNamespace(
            pixel_centers_m=np.array([1.0, 2.0]), expected_linear_counts=np.array([4.0, 5.0])
        ),
        diagnostics=dict(
            random_noise_draws=0,
            checked_profile_branches=2,
            max_relative_branch_integral_error=1e-8,
        ),
    )


def api():
    from workflows import build_m2_mixing_perturbation

    return build_m2_mixing_perturbation


def test_case_saves_processes_arrays_state_and_counts(tmp_path, monkeypatch):
    a = api()
    case, base = inputs()
    m = counters()
    monkeypatch.setattr(a, "simulate_population_spectrum", fake_forward)
    row = a.execute_case(tmp_path, 0, case, base, None, None, m)
    assert row["status"] == "completed" and m == dict(
        population_solve_attempts=1,
        population_solves=1,
        full_spectrum_forward_attempts=1,
        full_spectrum_forwards=1,
    )
    state = read_json(tmp_path / "case-00.state.json")
    assert state["status"] == "completed" and state["error"] is None
    assert state["population_solved"] and state["spectrum_generated"]
    with np.load(tmp_path / "case-00.npz", allow_pickle=False) as z:
        assert z["matrix_s"].shape == (5, 5)
        assert z["population_fraction"].shape == (5,)
        assert z["expected_linear_counts"].tolist() == [4.0, 5.0]
    assert (tmp_path / "case-00.processes.csv").is_file()


@pytest.mark.parametrize("stage", ["solve", "forward", "save"])
def test_failure_retains_status_and_honest_attempt_counts(tmp_path, monkeypatch, stage):
    a = api()
    case, base = inputs()
    m = counters()
    monkeypatch.setattr(a, "simulate_population_spectrum", fake_forward)

    def fail(*args, **kwargs):
        raise ValueError("injected " + stage + " failure")

    if stage == "solve":
        monkeypatch.setattr(a, "solve_population", fail)
    elif stage == "forward":
        monkeypatch.setattr(a, "simulate_population_spectrum", fail)
    else:
        monkeypatch.setattr(a.np, "savez_compressed", fail)
    with pytest.raises(ValueError, match="injected"):
        a.execute_case(tmp_path, 0, case, base, None, None, m)
    state = read_json(tmp_path / "case-00.state.json")
    assert state["status"] == "failed" and stage in state["error"]["message"]
    assert state["population_solved"] is (stage != "solve")
    assert state["spectrum_generated"] is (stage == "save")
    assert m["population_solve_attempts"] == 1
    assert m["population_solves"] == (0 if stage == "solve" else 1)
    assert m["full_spectrum_forward_attempts"] == (0 if stage == "solve" else 1)
    assert m["full_spectrum_forwards"] == (1 if stage == "save" else 0)


def test_existing_case_is_not_overwritten(tmp_path, monkeypatch):
    a = api()
    case, base = inputs()
    m = counters()
    sentinel = tmp_path / "case-00.state.json"
    sentinel.write_bytes(b"preserve")
    monkeypatch.setattr(a, "simulate_population_spectrum", fake_forward)
    with pytest.raises(ValueError, match="exists"):
        a.execute_case(tmp_path, 0, case, base, None, None, m)
    assert sentinel.read_bytes() == b"preserve" and m["population_solve_attempts"] == 0


def test_bad_selection_fails_before_any_solve(tmp_path):
    a = api()
    case, base = inputs()
    m = counters()
    case["selected_up_process_ids"] = ["unknown"]
    with pytest.raises(ValueError):
        a.execute_case(tmp_path, 0, case, base, None, None, m)
    assert m["population_solve_attempts"] == 0
    assert read_json(tmp_path / "case-00.state.json")["status"] == "failed"


def test_complete_case_does_not_modify_baseline(tmp_path, monkeypatch):
    a = api()
    case, base = inputs()
    m = counters()
    original = base["processes"]
    monkeypatch.setattr(a, "simulate_population_spectrum", fake_forward)
    a.execute_case(tmp_path, 0, case, base, None, None, m)
    assert base["processes"] is original and original[1].rate_s == 2.0


def test_plan_coordinates_reject_duplicates_and_scope_expansion():
    a = api()
    cases = [
        dict(onset_policy=p, temperature_eV=t, scope=s, factor=f)
        for p in ("zero_onset", "clipped_table")
        for t in (2.25, 2.5, 2.75)
        for s in ("all_six_pairs", "donor_incident_three_pairs")
        for f in (0.8, 1.25)
    ]
    a.validate_cases(cases)
    for broken in (cases[:-1], cases + [cases[0]], [dict(cases[0], factor=2.0), *cases[1:]]):
        with pytest.raises(ValueError):
            a.validate_cases(broken)


def build_inputs(a):
    case, base = inputs()
    base.update(
        onset_policy=case["onset_policy"],
        temperature_eV=case["temperature_eV"],
        matrix_s=assemble_rate_matrix(base["state_ids"], base["processes"]).matrix_s,
        population_fraction=np.full(5, 0.2),
        line_radiance_W_m2_sr=np.ones(2),
        source_spectral_density_W_m2_sr_m=np.ones(3),
        expected_linear_counts=np.ones(2),
    )
    return dict(
        cases=[case, dict(case, factor=1.25)],
        bases=[base],
        atomic=None,
        request=None,
        plan=dict(fixed_conditions={}),
        sources=[pin(Path(a.__file__))],
        axes=dict(
            state_ids=np.array(base["state_ids"]),
            transition_ids=np.array(["l1", "l2"]),
            source_wavelength_m=np.array([1.0, 2.0, 3.0]),
            pixel_centers_m=np.array([1.0, 2.0]),
        ),
    )


@pytest.mark.parametrize("fail_second", [False, True])
@pytest.mark.local_reports
def test_build_keeps_completed_work_and_manifest_counts(tmp_path, monkeypatch, fail_second):
    a = api()
    x = build_inputs(a)
    monkeypatch.setattr(a, "load_inputs", lambda: x)
    calls = []

    def forward(**kwargs):
        calls.append(1)
        if fail_second and len(calls) == 2:
            raise ValueError("second case failed")
        return fake_forward(**kwargs)

    monkeypatch.setattr(a, "simulate_population_spectrum", forward)
    root = tmp_path / "output"
    if fail_second:
        with pytest.raises(ValueError, match="second case failed"):
            a.build(root)
    else:
        a.build(root)
    m = read_json(root / a.MANIFEST)
    assert m["status"] == ("failed" if fail_second else "completed")
    assert m["completed_cases"] == ([0] if fail_second else [0, 1])
    assert m["population_solves"] == 2 and m["full_spectrum_forwards"] == (1 if fail_second else 2)
    assert m["reused_baseline_cases"] == 1 and (root / "case-00.npz").is_file()
    assert digest({k: v for k, v in m.items() if k != "content_sha256"}) == m["content_sha256"]
    before = (root / "case-00.npz").read_bytes()
    with pytest.raises(FileExistsError, match="no overwrite"):
        a.build(root)
    assert (root / "case-00.npz").read_bytes() == before


def test_source_drift_rejected_before_loading_science(tmp_path, monkeypatch):
    a = api()
    monkeypatch.setattr(a, "PREP", tmp_path)
    source = tmp_path / "source.txt"
    source.write_text("before")
    atomic_json(
        tmp_path / "checkpoint.json",
        dict(status="H1_complete_H2_H3_pending", code=[pin(source)], evidence=[]),
    )
    source.write_text("changed")
    with pytest.raises(ValueError):
        a.load_inputs()
