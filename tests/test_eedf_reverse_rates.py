"""Tests for Klein-Rosseland reverse cross sections and EEDF de-excitation rates."""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import pytest

from arspectwin.atomic.lxcat import (
    LXCatCollisionType,
    LXCatCrossSectionProcess,
    MappedGroundExcitation,
)
from arspectwin.kinetics.eedf_reverse import (
    KLEIN_ROSSELAND_FORMULA_VERSION,
    klein_rosseland_cross_section,
    reverse_rate_from_eedf,
)
from arspectwin.kinetics.electron_average import EnergyProbabilityDensity, maxwellian_reference
from arspectwin.kinetics.maxwellian_network import maxwellian_deexcitation_coefficient
from arspectwin.kinetics.mixing_4s import Mapped4sMixing
from arspectwin.kinetics.ngfsrdw_stepwise import MappedStepwiseCrossSection
from arspectwin.kinetics.temperature_rate_bundle import rate_from_eedf
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, LicenseStatus, SourceRecord


def _sample_snapshot() -> AtomicSnapshot:
    src = SourceRecord(
        source_id="test_src",
        source_version="1.0",
        access_date=date(2026, 12, 9),
        source_hash="sha256:" + "a" * 64,
        license_status=LicenseStatus.UNKNOWN,
    )
    levels = (
        AtomicLevel(
            level_id="ar-i-ground",
            species="Ar I",
            display_name="1p0",
            energy_eV=0.0,
            degeneracy=1,
            source_id=src.source_id,
        ),
        AtomicLevel(
            level_id="ar-i-1s5",
            species="Ar I",
            display_name="1s5",
            energy_eV=11.548,
            degeneracy=5,
            source_id=src.source_id,
        ),
        AtomicLevel(
            level_id="ar-i-1s4",
            species="Ar I",
            display_name="1s4",
            energy_eV=11.624,
            degeneracy=3,
            source_id=src.source_id,
        ),
        AtomicLevel(
            level_id="ar-i-2p9",
            species="Ar I",
            display_name="2p9",
            energy_eV=13.076,
            degeneracy=7,
            source_id=src.source_id,
        ),
    )
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="snap-reverse-test",
        sources=(src,),
        levels=levels,
        transitions=(),
    )


def _sample_ground(threshold_eV: float = 11.548) -> MappedGroundExcitation:
    return MappedGroundExcitation(
        process_id="proc-ground-1s5",
        atomic_level_id="ar-i-1s5",
        process_group="ground_to_4s",
        threshold_eV=threshold_eV,
        energy_eV=(0.0, threshold_eV, 20.0, 60.0),
        cross_section_m2=(0.0, 0.0, 2.0e-21, 1.0e-21),
        lxcat_target="AR*",
    )


def _sample_stepwise(threshold_eV: float = 1.528) -> MappedStepwiseCrossSection:
    proc = LXCatCrossSectionProcess(
        process_id="proc-stepwise-1s5-2p9",
        collision_type=LXCatCollisionType.EXCITATION,
        target="AR(1s5) -> AR(2p9)",
        threshold_eV=threshold_eV,
        energy_eV=(threshold_eV, 5.0, 25.0, 60.0),
        cross_section_m2=(0.0, 4.0e-20, 2.0e-20, 1.0e-20),
        metadata={"comment": "synthetic"},
    )
    return MappedStepwiseCrossSection(
        process=proc,
        lower_level_id="ar-i-1s5",
        upper_level_id="ar-i-2p9",
        lower_paschen="1s5",
        upper_paschen="2p9",
        atomic_gap_eV=1.528,
        threshold_minus_atomic_gap_eV=threshold_eV - 1.528,
        threshold_interval_supported=True,
    )


def _sample_mixing(threshold_eV: float = 0.076) -> Mapped4sMixing:
    proc = LXCatCrossSectionProcess(
        process_id="proc-mixing-1s5-1s4",
        collision_type=LXCatCollisionType.EXCITATION,
        target="AR(1s5) -> AR(1s4)",
        threshold_eV=threshold_eV,
        energy_eV=(threshold_eV, 2.0, 20.0, 60.0),
        cross_section_m2=(0.0, 3.0e-20, 1.5e-20, 0.8e-20),
        metadata={"comment": "synthetic"},
    )
    return Mapped4sMixing(
        process=proc,
        lower_level_id="ar-i-1s5",
        upper_level_id="ar-i-1s4",
        lower_paschen="1s5",
        upper_paschen="1s4",
        atomic_gap_eV=0.076,
        threshold_minus_atomic_gap_eV=threshold_eV - 0.076,
        threshold_interval_supported=True,
    )


def test_klein_rosseland_pointwise_values_and_provenance() -> None:
    snap = _sample_snapshot()
    step = _sample_stepwise(threshold_eV=1.527)  # 0.001 eV below atomic_gap 1.528
    eval_e = np.array([0.5, 3.472, 10.0])

    rev_atomic = klein_rosseland_cross_section(
        step,
        snap,
        eval_e,
        energy_gap_convention="atomic_gap",
        source_cross_section_sha256="sha256:test",
    )
    assert rev_atomic.formula_version == KLEIN_ROSSELAND_FORMULA_VERSION
    assert rev_atomic.energy_gap_eV == pytest.approx(1.528)
    assert rev_atomic.review_status == "unreviewed"
    assert rev_atomic.simulation_assumption_only is True
    assert rev_atomic.source_cross_section_sha256 == "sha256:test"

    # At E = 3.472 eV, E + 1.528 = 5.0 eV -> sigma_up = 4.0e-20 m^2.
    expected_mid = (5.0 / 7.0) * (5.0 / 3.472) * 4.0e-20
    assert rev_atomic.cross_section_m2[1] == pytest.approx(expected_mid, rel=1e-13, abs=0.0)

    rev_nom = klein_rosseland_cross_section(
        step, snap, eval_e, energy_gap_convention="nominal_threshold"
    )
    assert rev_nom.energy_gap_eV == pytest.approx(1.527)
    assert not math.isclose(
        rev_nom.cross_section_m2[1], rev_atomic.cross_section_m2[1], rel_tol=1e-6, abs_tol=0.0
    )


def test_klein_rosseland_requires_explicit_convention_and_rejects_invalid_bounds() -> None:
    snap = _sample_snapshot()
    mix = _sample_mixing()

    with pytest.raises(TypeError, match="energy_gap_convention"):
        klein_rosseland_cross_section(mix, snap, [1.0])  # type: ignore[call-arg]

    with pytest.raises(ValueError, match="energy_gap_convention"):
        klein_rosseland_cross_section(
            mix,
            snap,
            [1.0],
            energy_gap_convention="invalid",  # type: ignore[arg-type]
        )

    with pytest.raises(ValueError, match="strictly positive"):
        klein_rosseland_cross_section(mix, snap, [0.0, 1.0], energy_gap_convention="atomic_gap")

    with pytest.raises(ValueError, match="exceeds forward cross-section upper bound"):
        klein_rosseland_cross_section(
            mix, snap, [1.0, 59.95], energy_gap_convention="atomic_gap"
        )


def test_reverse_rate_matches_independent_u_quadrature_for_all_families() -> None:
    snap = _sample_snapshot()
    dist = maxwellian_reference(2.0, max_energy_eV=45.0, points=1501)
    for mapped in (_sample_ground(), _sample_stepwise(), _sample_mixing()):
        res = reverse_rate_from_eedf(
            mapped,
            snap,
            dist,
            energy_gap_convention="atomic_gap",
            source_cross_section_sha256="sha256:abc",
        )
        assert res.review_status == "unreviewed"
        assert res.simulation_assumption_only is True
        assert res.formula_version == KLEIN_ROSSELAND_FORMULA_VERSION

        # Independent dense trapezoid check in u = sqrt(E).
        from scipy.constants import elementary_charge, m_e

        vel = math.sqrt(2.0 * elementary_charge / m_e)
        u_grid = np.linspace(0.0, math.sqrt(res.integration_max_eV), 60001)
        e_grid = u_grid**2
        kr_pos = klein_rosseland_cross_section(
            mapped, snap, e_grid[1:], energy_gap_convention="atomic_gap"
        )
        pdf_vals = np.interp(e_grid, dist.energy_eV, dist.probability_per_eV)
        integrand = np.zeros_like(u_grid)
        integrand[1:] = (
            vel
            * u_grid[1:]
            * np.asarray(kr_pos.cross_section_m2)
            * pdf_vals[1:]
            * (2.0 * u_grid[1:])
        )
        # Note: at u=0, integrand -> 2*vel*(g_l/g_u)*dE*sigma_up(dE)*P(0)=0 since P(0)=0.
        ref = float(np.trapezoid(integrand, u_grid))
        assert res.rate_coefficient_m3_s == pytest.approx(ref, rel=1e-7, abs=0.0)


def test_maxwellian_limit_reconciliation_exact_and_offset_threshold() -> None:
    snap = _sample_snapshot()
    step_exact = _sample_stepwise(threshold_eV=1.528)
    for te in (1.0, 2.5, 4.0):
        dist = maxwellian_reference(te, max_energy_eV=55.0, points=4001)
        k_up = rate_from_eedf(
            step_exact, dist, max_uncovered_probability=1e-4
        ).rate_coefficient_m3_s
        k_down_db = maxwellian_deexcitation_coefficient(
            k_up,
            gap_eV=1.528,
            temperature_eV=te,
            lower_degeneracy=5,
            upper_degeneracy=7,
        )
        for conv in ("atomic_gap", "nominal_threshold"):
            k_down_kr = reverse_rate_from_eedf(
                step_exact,
                snap,
                dist,
                energy_gap_convention=conv,
                max_uncovered_probability=1e-4,
            ).rate_coefficient_m3_s
            assert k_down_kr == pytest.approx(k_down_db, rel=1e-5, abs=0.0)

    # With offset nominal threshold (1.529 eV vs atomic_gap 1.528 eV):
    # nominal_threshold matches detailed balance at gap=1.529 eV, while atomic_gap differs.
    step_offset = _sample_stepwise(threshold_eV=1.529)
    dist = maxwellian_reference(1.5, max_energy_eV=55.0, points=4001)
    k_up_off = rate_from_eedf(
        step_offset, dist, max_uncovered_probability=1e-4
    ).rate_coefficient_m3_s
    k_down_nom = reverse_rate_from_eedf(
        step_offset,
        snap,
        dist,
        energy_gap_convention="nominal_threshold",
        max_uncovered_probability=1e-4,
    ).rate_coefficient_m3_s
    k_down_nom_db = maxwellian_deexcitation_coefficient(
        k_up_off,
        gap_eV=1.529,
        temperature_eV=1.5,
        lower_degeneracy=5,
        upper_degeneracy=7,
    )
    assert k_down_nom == pytest.approx(k_down_nom_db, rel=1e-5, abs=0.0)
    k_down_atom = reverse_rate_from_eedf(
        step_offset,
        snap,
        dist,
        energy_gap_convention="atomic_gap",
        max_uncovered_probability=1e-4,
    ).rate_coefficient_m3_s
    assert not math.isclose(k_down_atom, k_down_nom, rel_tol=1e-4, abs_tol=0.0)


def test_non_maxwellian_ratio_differs_from_maxwellian_detailed_balance() -> None:
    snap = _sample_snapshot()
    step = _sample_stepwise(threshold_eV=1.528)
    # Piecewise linear non-Maxwellian EEDF concentrated at low energy with a small tail.
    energy = np.array([0.0, 0.5, 1.5, 2.0, 10.0, 40.0])
    raw_pdf = np.array([0.0, 1.0, 0.4, 0.05, 0.01, 0.0])
    pdf = raw_pdf / float(np.trapezoid(raw_pdf, energy))
    dist = EnergyProbabilityDensity(
        tuple(float(x) for x in energy),
        tuple(float(x) for x in pdf),
        omitted_probability=0.0,
        description="synthetic non-Maxwellian depleted tail",
    )
    mean_e = float(np.trapezoid(energy * pdf, energy))
    te_eff = (2.0 / 3.0) * mean_e

    k_up = rate_from_eedf(step, dist).rate_coefficient_m3_s
    k_down = reverse_rate_from_eedf(
        step, snap, dist, energy_gap_convention="atomic_gap"
    ).rate_coefficient_m3_s
    k_down_maxw_equiv = maxwellian_deexcitation_coefficient(
        k_up,
        gap_eV=1.528,
        temperature_eV=te_eff,
        lower_degeneracy=5,
        upper_degeneracy=7,
    )
    assert not math.isclose(k_down, k_down_maxw_equiv, rel_tol=1e-2, abs_tol=0.0)


def test_reverse_rate_rejects_excessive_uncovered_tail() -> None:
    snap = _sample_snapshot()
    step = _sample_stepwise()
    # Grid extends to 70 eV while forward table ends at 60 eV (reverse max = 58.472 eV).
    dist = maxwellian_reference(15.0, max_energy_eV=70.0, points=1001)
    with pytest.raises(ValueError, match="uncovered probability"):
        reverse_rate_from_eedf(
            step,
            snap,
            dist,
            energy_gap_convention="atomic_gap",
            max_uncovered_probability=1e-6,
        )
