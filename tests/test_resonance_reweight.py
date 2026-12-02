"""Only sourced resonance-return rates may change in an escape-factor scan."""

import importlib.util
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.kinetics.maxwellian_network import MaxwellianReferenceNetwork
from arspectwin.kinetics.resonance_4s import add_resonance_losses, extract_resonance_snapshot
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix

ROOT = Path(__file__).resolve().parents[1]
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"


pytestmark = pytest.mark.local_reports


def api():
    assert importlib.util.find_spec("arspectwin.kinetics.resonance_reweight") is not None, (
        "source-checked resonance escape reweighting is not implemented"
    )
    from arspectwin.kinetics import resonance_reweight

    return resonance_reweight


def fixture():
    atomic = load_atomic_snapshot(ATOMIC).snapshot
    resonance = extract_resonance_snapshot(
        ROOT / "data/raw/nist_asd_ArI_nist_export_20260911.txt", atomic
    )
    states = ("ground", *(level.level_id for level in atomic.levels))
    p = RateProcess("synthetic-ground-feed", "ground", states[1], 2.0)
    bare = MaxwellianReferenceNetwork(assemble_rate_matrix(states, (p,)), (p,), (), ())
    betas = {t.upper_level_id: 1.0 for t in resonance.transitions}
    base = add_resonance_losses(
        bare, atomic, resonance, ground_state_id="ground", escape_factors=betas
    )
    return atomic, resonance, base, betas


def test_independent_beta_changes_only_two_returns_and_keeps_base_immutable():
    atomic, resonance, base, before = fixture()
    requested = dict(zip(before, [0.01, 0.3], strict=True))
    saved = base.system.matrix_s.copy()
    full = api().reweight_resonance_escape(
        base, atomic, resonance, baseline_escape_factors=before, escape_factors=requested
    )
    assert np.array_equal(base.system.matrix_s, saved)
    assert full.active_processes[0] is base.active_processes[0]
    assert [p.process_id for p in full.active_processes] == [
        p.process_id for p in base.active_processes
    ]
    for p, q in zip(base.active_processes[1:], full.active_processes[1:], strict=True):
        assert q.rate_s == p.rate_s * requested[p.from_state]
        assert (q.from_state, q.to_state, q.process_type) == (
            p.from_state,
            p.to_state,
            p.process_type,
        )
    assert np.allclose(full.system.matrix_s.sum(axis=0), 0, rtol=0, atol=1e-8)
    same = api().reweight_resonance_escape(
        base, atomic, resonance, baseline_escape_factors=before, escape_factors=before
    )
    assert same is base


def test_zero_beta_is_explicit_zero_return_not_a_new_particle_sink():
    atomic, resonance, base, before = fixture()
    result = api().reweight_resonance_escape(
        base,
        atomic,
        resonance,
        baseline_escape_factors=before,
        escape_factors={s: 0.0 for s in before},
    )
    assert len(result.active_processes) == 3
    assert [p.rate_s for p in result.active_processes[1:]] == [0.0, 0.0]
    assert np.array_equal(
        result.system.matrix_s,
        assemble_rate_matrix(base.system.state_ids, (base.active_processes[0],)).matrix_s,
    )


@pytest.mark.parametrize(
    "bad", [{}, {"wrong": 0.5}, {"value": -1.0}, {"value": float("nan")}, {"value": True}]
)
def test_bad_beta_keys_values_or_types_rejected(bad):
    atomic, resonance, base, before = fixture()
    target = bad if "value" not in bad else {s: bad["value"] for s in before}
    with pytest.raises(ValueError):
        api().reweight_resonance_escape(
            base, atomic, resonance, baseline_escape_factors=before, escape_factors=target
        )


def test_wrong_baseline_beta_or_mutated_process_matrix_rejected():
    atomic, resonance, base, before = fixture()
    with pytest.raises(ValueError):
        api().reweight_resonance_escape(
            base,
            atomic,
            resonance,
            baseline_escape_factors={s: 0.5 for s in before},
            escape_factors=before,
        )
    bad = replace(
        base,
        active_processes=(
            replace(base.active_processes[0], rate_s=3.0),
            *base.active_processes[1:],
        ),
    )
    with pytest.raises(ValueError):
        api().reweight_resonance_escape(
            bad, atomic, resonance, baseline_escape_factors=before, escape_factors=before
        )
