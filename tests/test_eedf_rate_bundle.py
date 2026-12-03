"""Independent EEDF integration checks for ground, stepwise and mixing rates."""

from __future__ import annotations

from dataclasses import replace
from math import sqrt
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.constants import elementary_charge, m_e
from scipy.integrate import quad

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.atomic.lxcat import (
    map_ground_excitation_to_atomic_levels,
    parse_lxcat_cross_sections,
)
from arspectwin.kinetics.electron_average import EnergyProbabilityDensity
from arspectwin.kinetics.temperature_rate_bundle import rate_from_eedf
from tests.test_l1_real_data import (
    ATOMIC,
    MIXING_MANIFEST,
    ROOT,
    STEPWISE_MANIFEST,
    _mapped_processes,
)

_VELOCITY = sqrt(2.0 * elementary_charge / m_e)


def _wrapped(energy, sigma, threshold=0.0):
    table = SimpleNamespace(
        energy_eV=tuple(energy),
        cross_section_m2=tuple(sigma),
        threshold_eV=threshold,
    )
    return SimpleNamespace(process=table)


def _zero_onset_table(table):
    """Insert the declared threshold and enforce sigma=0 at/below it."""

    energy = np.asarray(table.energy_eV, dtype=np.float64)
    sigma = np.asarray(table.cross_section_m2, dtype=np.float64)
    threshold = float(table.threshold_eV)
    joined = np.unique(np.concatenate((energy, (threshold,))))
    zeroed = np.where(
        joined <= threshold,
        0.0,
        np.interp(joined, energy, sigma),
    )
    return replace(
        table,
        energy_eV=tuple(float(value) for value in joined),
        cross_section_m2=tuple(float(value) for value in zeroed),
    )


def _quad_rate(process, distribution: EnergyProbabilityDensity) -> float:
    table = process.process if hasattr(process, "process") else process
    energy = np.asarray(table.energy_eV, dtype=np.float64)
    sigma = np.asarray(table.cross_section_m2, dtype=np.float64)
    grid = np.asarray(distribution.energy_eV, dtype=np.float64)
    pdf = np.asarray(distribution.probability_per_eV, dtype=np.float64)
    upper = min(float(energy[-1]), float(grid[-1]))
    if upper <= table.threshold_eV:
        return 0.0
    points = sorted(
        {
            float(value)
            for value in (*energy, *grid)
            if table.threshold_eV < value < upper
        }
    )

    def integrand(value: float) -> float:
        return (
            _VELOCITY
            * sqrt(value)
            * float(np.interp(value, energy, sigma))
            * float(np.interp(value, grid, pdf))
        )

    return quad(
        integrand,
        float(table.threshold_eV),
        upper,
        points=points,
        epsabs=1e-30,
        epsrel=1e-12,
        limit=200,
    )[0]


def test_wrapped_process_matches_independent_quad() -> None:
    distribution = EnergyProbabilityDensity(
        (0.0, 1.0, 2.0),
        (0.0, 1.0, 0.0),
        0.0,
        "synthetic triangular EEDF",
    )
    process = _wrapped((0.0, 0.5, 1.0, 2.0), (0.0, 0.0, 2e-20, 1e-20), 0.5)
    result = rate_from_eedf(process, distribution)
    assert result.rate_coefficient_m3_s == pytest.approx(
        _quad_rate(process, distribution), rel=2e-12
    )
    assert result.uncovered_probability == 0.0
    assert result.tail_rate_error_bounded is False


def test_unnormalized_pdf_is_rejected_without_renormalization() -> None:
    with pytest.raises(ValueError, match="normalization"):
        EnergyProbabilityDensity(
            (0.0, 2.0),
            (1.0, 1.0),
            0.0,
            "synthetic unnormalized PDF",
        )


def test_material_uncovered_probability_is_rejected() -> None:
    distribution = EnergyProbabilityDensity(
        (0.0, 2.0),
        (0.5, 0.5),
        0.0,
        "synthetic uniform EEDF",
    )
    process = _wrapped((0.0, 1.0), (0.0, 1e-20), 0.0)
    with pytest.raises(ValueError, match="uncovered probability"):
        rate_from_eedf(process, distribution)


@pytest.mark.local_reports
@pytest.mark.local_raw_data
def test_real_14_34_6_processes_match_independent_quad() -> None:
    atomic = load_atomic_snapshot(ATOMIC).snapshot
    puech = parse_lxcat_cross_sections(
        (ROOT / "data/raw/lxcat_puech_ar_complete_20260911.txt").read_text(encoding="utf-8")
    )
    ground = map_ground_excitation_to_atomic_levels(puech, atomic, tolerance_eV=0.01)
    stepwise = _mapped_processes(atomic, STEPWISE_MANIFEST, mixing=False)
    mixing = _mapped_processes(atomic, MIXING_MANIFEST, mixing=True)
    assert (len(ground), len(stepwise), len(mixing)) == (14, 34, 6)
    for process in (*ground, *stepwise, *mixing):
        table = process.process if hasattr(process, "process") else process
        table = _zero_onset_table(table)
        process = SimpleNamespace(process=table) if hasattr(process, "process") else table
        upper = min(100.0, float(table.energy_eV[-1]))
        distribution = EnergyProbabilityDensity(
            (0.0, upper),
            (1.0 / upper, 1.0 / upper),
            0.0,
            "synthetic uniform EEDF for independent quadrature",
        )
        result = rate_from_eedf(process, distribution)
        assert result.rate_coefficient_m3_s == pytest.approx(
            _quad_rate(process, distribution), rel=2e-10
        )
