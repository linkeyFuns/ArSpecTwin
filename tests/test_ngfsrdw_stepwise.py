"""Synthetic numerical fixtures test software, never Ar predictions."""

import importlib.util
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from scipy.constants import elementary_charge, m_e

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.atomic.lxcat import LXCatCollisionType, LXCatCrossSectionProcess

ROOT = Path(__file__).resolve().parents[1]
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"


def api():
    assert importlib.util.find_spec("arspectwin.kinetics.ngfsrdw_stepwise") is not None, (
        "state-resolved NGFSRDW mapping/integration is not implemented"
    )
    from arspectwin.kinetics import ngfsrdw_stepwise

    return ngfsrdw_stepwise


def process(**kwargs):
    p = LXCatCrossSectionProcess(
        "synthetic-step",
        LXCatCollisionType.EXCITATION,
        "Ar(3p5 4s J = 2 1s5) -> Ar(3p5 4p J = 1 2p10)",
        1.359,
        (1.35, 2.0, 10.0, 100.0),
        (1e-20, 1e-20, 1e-20, 1e-20),
        {"COLUMNS": "Energy (eV) | Cross section (m2)"},
    )
    return replace(p, **kwargs)


@pytest.mark.local_reports
def test_mapping_preserves_initial_state_gap_and_raw_arrays():
    a = api()
    atomic = load_atomic_snapshot(ATOMIC).snapshot
    p = process()
    mapped = a.map_ngfsrdw_processes((p,), atomic)[0]
    assert mapped.lower_level_id == "ar-i-level-6d4b0125ffa8"
    assert mapped.upper_level_id == "ar-i-level-bf86116793fc"
    assert mapped.atomic_gap_eV == pytest.approx(1.35866088, abs=1e-9)
    assert mapped.process is p
    assert mapped.threshold_interval_supported


@pytest.mark.parametrize(
    "change",
    [
        {"target": "Ar -> Ar(3p5 4p J = 1 2p10)"},
        {"target": "Ar(3p5 4s J = 0 1s5) -> Ar(3p5 4p J = 1 2p10)"},
        {"target": "Ar(3p5 4s J = 2 1s5) -> Ar(3p5 4p J = 2 2p10)"},
        {"metadata": {"COLUMNS": "Energy (eV) | Cross section (cm2)"}},
        {"threshold_eV": 13.0},
        {"cross_section_m2": (1e-20, float("nan"), 1e-20, 1e-20)},
        {"energy_eV": (1.35, 2.0, 2.0, 100.0)},
    ],
)
@pytest.mark.local_reports
def test_mapping_rejects_wrong_identity_units_threshold_or_nonfinite_tables(change):
    a = api()
    with pytest.raises(ValueError):
        a.map_ngfsrdw_processes((process(**change),), load_atomic_snapshot(ATOMIC).snapshot)


@pytest.mark.local_reports
def test_duplicate_pair_and_altered_atomic_definition_rejected():
    a = api()
    atomic = load_atomic_snapshot(ATOMIC).snapshot
    with pytest.raises(ValueError, match="duplicate"):
        a.map_ngfsrdw_processes((process(), process(process_id="other")), atomic)
    changed = atomic.levels[0].model_copy(update={"energy_eV": atomic.levels[0].energy_eV + 0.01})
    atomic = atomic.model_copy(update={"levels": (changed, *atomic.levels[1:])})
    with pytest.raises(ValueError, match="atomic"):
        a.map_ngfsrdw_processes((process(),), atomic)


def test_clipped_constant_sigma_matches_independent_maxwellian_integral():
    a = api()
    p = process(
        threshold_eV=1.0, energy_eV=(0.0, 1.0, 100.0), cross_section_m2=(1e-20, 1e-20, 1e-20)
    )
    r = a.average_ngfsrdw_maxwellian(p, 2.0, onset_policy="clipped_table")
    # Integral of E*exp(-E/T) from1 to100 for constant sigma; no production helpers.
    expected = 2 / math.sqrt(math.pi) * math.sqrt(2 * elementary_charge / m_e)
    expected *= 1e-20 * math.sqrt(2) * (1.5 * math.exp(-0.5) - 51 * math.exp(-50))
    assert r.rate_coefficient_m3_s == pytest.approx(expected, rel=1e-10)
    assert r.integration_min_eV == 1.0
    assert r.integration_max_eV == 100.0
    assert not r.tail_rate_error_bounded


def test_zero_onset_changes_only_threshold_to_first_above_sample():
    a = api()
    p = process(
        threshold_eV=1.0, energy_eV=(0.9, 2.0, 100.0), cross_section_m2=(1e-20, 1e-20, 1e-20)
    )
    clipped = a.average_ngfsrdw_maxwellian(p, 2.0, onset_policy="clipped_table")
    zero = a.average_ngfsrdw_maxwellian(p, 2.0, onset_policy="zero_onset")
    # Lost triangular cross section over1..2: int E*(2-E)*exp(-E/2)dE.
    lost = 24 * math.exp(-1) - 14 * math.exp(-0.5)
    prefactor = 2 / math.sqrt(math.pi) * math.sqrt(2 * elementary_charge / m_e) / 2**1.5
    assert clipped.rate_coefficient_m3_s - zero.rate_coefficient_m3_s == pytest.approx(
        prefactor * 1e-20 * lost, rel=1e-9
    )
    assert zero.onset_policy == "zero_onset"


@pytest.mark.parametrize(
    "change,temperature,policy",
    [
        ({"energy_eV": (1.4, 2.0, 10.0, 100.0)}, 2.0, "zero_onset"),
        ({"energy_eV": (1.35, 2.0, 3.0, 5.0)}, 2.0, "clipped_table"),
        ({}, 0.0, "zero_onset"),
        ({}, True, "zero_onset"),
        ({}, 2.0, "implicit_default"),
    ],
)
def test_average_rejects_missing_interval_tail_or_invalid_controls(change, temperature, policy):
    with pytest.raises(ValueError):
        api().average_ngfsrdw_maxwellian(process(**change), temperature, onset_policy=policy)


@pytest.mark.local_reports
def test_real_downloads_map39_and_only34_have_threshold_support():
    a = api()
    from arspectwin.atomic.lxcat import parse_lxcat_cross_sections

    ps = tuple(
        p
        for f in sorted((ROOT / "data/raw").glob("lxcat_ngfsrdw_ar_*_20261022.txt"))
        for p in parse_lxcat_cross_sections(f.read_text()).processes
    )
    mapped = a.map_ngfsrdw_processes(ps, load_atomic_snapshot(ATOMIC).snapshot)
    assert len(mapped) == 39
    assert sum(m.threshold_interval_supported for m in mapped) == 34
    assert len({(m.lower_level_id, m.upper_level_id) for m in mapped}) == 39
    rates = [
        a.average_ngfsrdw_maxwellian(m.process, 3.0, onset_policy="zero_onset")
        for m in mapped
        if m.threshold_interval_supported
    ]
    assert all(np.isfinite(r.rate_coefficient_m3_s) and r.rate_coefficient_m3_s > 0 for r in rates)
