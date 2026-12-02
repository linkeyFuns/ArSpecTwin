"""Covered integrals are diagnostics, never repaired total rates."""

import math
from dataclasses import replace

import pytest
from scipy.constants import elementary_charge, m_e

from arspectwin.atomic.lxcat import LXCatCollisionType, LXCatCrossSectionProcess
from arspectwin.kinetics.ngfsrdw_stepwise import average_ngfsrdw_maxwellian


def api():
    from workflows import build_m2_751_covered_rate

    return build_m2_751_covered_rate


def process():
    return LXCatCrossSectionProcess(
        "synthetic",
        LXCatCollisionType.EXCITATION,
        "synthetic lower -> upper",
        1.0,
        (2.0, 3.0, 8.0),
        (1e-20, 1e-20, 1e-20),
        {"COLUMNS": "Energy (eV) | Cross section (m2)"},
    )


def test_constant_sigma_matches_analytic_covered_interval_and_keeps_unknowns():
    p = process()
    r = api().covered_contribution(p, 2.0)
    prefactor = 2 / math.sqrt(math.pi) * math.sqrt(2 * elementary_charge / m_e) / 2**1.5
    integral = 1e-20 * (8 * math.exp(-1) - 20 * math.exp(-4))
    assert r["covered_contribution_m3_s"] == pytest.approx(prefactor * integral, rel=1e-10)
    assert (r["integration_min_eV"], r["integration_max_eV"]) == (2, 8)
    assert p.energy_eV == (2, 3, 8) and p.cross_section_m2 == (1e-20,) * 3
    for key in ("gap_contribution_m3_s", "tail_contribution_m3_s", "total_rate_coefficient_m3_s"):
        assert r[key] is None
    assert not r["eligible_for_temperature_rate_selection"]


def test_linear_sigma_matches_separate_analytic_moment():
    p = replace(process(), cross_section_m2=(2e-20, 3e-20, 8e-20))
    r = api().covered_contribution(p, 2.0)
    prefactor = 2 / math.sqrt(math.pi) * math.sqrt(2 * elementary_charge / m_e) / 2**1.5
    integral = 1e-20 * (40 * math.exp(-1) - 208 * math.exp(-4))
    assert r["covered_contribution_m3_s"] == pytest.approx(prefactor * integral, rel=1e-10)


@pytest.mark.parametrize("policy", ["zero_onset", "clipped_table"])
def test_original_total_integrator_still_rejects_both_policies(policy):
    p = process()
    api().covered_contribution(p, 2)
    with pytest.raises(ValueError, match="missing threshold interval"):
        average_ngfsrdw_maxwellian(p, 2, onset_policy=policy)


@pytest.mark.parametrize("temperature", [0, -1, True, float("nan"), float("inf")])
def test_invalid_temperature_rejected(temperature):
    with pytest.raises(ValueError, match="temperature"):
        api().covered_contribution(process(), temperature)


def test_supported_table_and_wrong_units_rejected():
    with pytest.raises(ValueError, match="unsupported threshold"):
        api().covered_contribution(replace(process(), threshold_eV=2), 2)
    with pytest.raises(ValueError):
        api().covered_contribution(replace(process(), metadata={"COLUMNS": "cm2"}), 2)
