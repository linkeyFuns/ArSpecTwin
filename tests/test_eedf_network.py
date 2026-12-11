"""Tests for explicit 15-state, 139-process EEDF CR network assembly and steady-state solve."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from arspectwin.atomic.lxcat import (
    LXCatCollisionType,
    LXCatCrossSectionProcess,
    MappedGroundExcitation,
)
from arspectwin.kinetics.eedf_network import (
    EEDFCollisionPair,
    assemble_eedf_cr_network,
    build_eedf_collision_pairs,
    solve_eedf_cr_network,
)
from arspectwin.kinetics.electron_average import maxwellian_reference
from arspectwin.kinetics.maxwellian_network import (
    GroundExcitationCoefficient,
    assemble_maxwellian_network,
    maxwellian_deexcitation_coefficient,
)
from arspectwin.kinetics.mixing_4s import Mapped4sMixing
from arspectwin.kinetics.ngfsrdw_stepwise import MappedStepwiseCrossSection
from arspectwin.kinetics.resonance_4s import add_resonance_losses
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.kinetics.temperature_rate_bundle import rate_from_eedf
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)


def _synthetic_15_state_topology() -> tuple[
    AtomicSnapshot,
    AtomicSnapshot,
    tuple[MappedGroundExcitation, ...],
    tuple[MappedStepwiseCrossSection, ...],
    tuple[Mapped4sMixing, ...],
]:
    src = SourceRecord(
        source_id="syn_cr",
        source_version="1.0",
        access_date=date(2026, 12, 9),
        source_hash="sha256:" + "c" * 64,
        license_status=LicenseStatus.UNKNOWN,
    )
    s_levels = [
        AtomicLevel(
            level_id=f"ar-i-1s{5 - i}",
            species="Ar I",
            display_name=f"1s{5 - i}",
            energy_eV=11.54 + 0.08 * i,
            degeneracy=5 if i == 0 else (3 if i in (1, 3) else 1),
            configuration="3s2.3p5.4s",
            j_value=("2", "1", "0", "1")[i],
            source_id=src.source_id,
        )
        for i in range(4)
    ]
    p_levels = [
        AtomicLevel(
            level_id=f"ar-i-2p{10 - i}",
            species="Ar I",
            display_name=f"2p{10 - i}",
            energy_eV=12.90 + 0.06 * i,
            degeneracy=3 if i % 2 == 0 else 5,
            configuration="3s2.3p5.4p",
            source_id=src.source_id,
        )
        for i in range(10)
    ]
    all_levels = tuple(s_levels + p_levels)

    # 29 radiative 4p -> 4s transitions.
    transitions: list[Transition] = []
    idx = 0
    for p_lvl in p_levels:
        for s_lvl in s_levels[:3]:
            if len(transitions) >= 29:
                break
            idx += 1
            transitions.append(
                Transition(
                    transition_id=f"tr-{idx}",
                    upper_level_id=p_lvl.level_id,
                    lower_level_id=s_lvl.level_id,
                    wavelength_nm=750.0 + idx,
                    wavelength_medium=WavelengthMedium.AIR,
                    wavelength_kind=WavelengthKind.OBSERVED,
                    einstein_a_s=2.0e7,
                    source_id=src.source_id,
                )
            )

    atomic = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="syn-atomic-14",
        sources=(src,),
        levels=all_levels,
        transitions=tuple(transitions),
    )

    res_transitions = (
        Transition(
            transition_id="res-1s4",
            upper_level_id="ar-i-1s4",
            lower_level_id="ar-i-ground",
            wavelength_nm=106.666,
            wavelength_medium=WavelengthMedium.VACUUM,
            wavelength_kind=WavelengthKind.OBSERVED,
            einstein_a_s=1.2e8,
            transition_probability_reference="NIST_ASD",
            source_id=src.source_id,
        ),
        Transition(
            transition_id="res-1s2",
            upper_level_id="ar-i-1s2",
            lower_level_id="ar-i-ground",
            wavelength_nm=104.822,
            wavelength_medium=WavelengthMedium.VACUUM,
            wavelength_kind=WavelengthKind.OBSERVED,
            einstein_a_s=5.1e8,
            transition_probability_reference="NIST_ASD",
            source_id=src.source_id,
        ),
    )
    ground_lvl = AtomicLevel(
        level_id="ar-i-ground",
        species="Ar I",
        display_name="ground",
        energy_eV=0.0,
        degeneracy=1,
        configuration="3s2.3p6",
        term="1S",
        j_value="0",
        source_id=src.source_id,
    )
    resonance = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="syn-res",
        sources=(src,),
        levels=(ground_lvl, s_levels[1], s_levels[3]),
        transitions=res_transitions,
    )

    ground = tuple(
        MappedGroundExcitation(
            process_id=f"g-{lvl.level_id}",
            atomic_level_id=lvl.level_id,
            process_group="ground_to_4s" if "1s" in lvl.level_id else "ground_to_4p",
            threshold_eV=lvl.energy_eV,
            energy_eV=(0.0, lvl.energy_eV, 25.0, 80.0),
            cross_section_m2=(0.0, 0.0, 2.0e-21, 1.0e-21),
            lxcat_target=lvl.display_name,
        )
        for lvl in all_levels
    )

    stepwise: list[MappedStepwiseCrossSection] = []
    for s_lvl in s_levels:
        for p_lvl in p_levels:
            if len(stepwise) >= 34:
                break
            gap = p_lvl.energy_eV - s_lvl.energy_eV
            proc = LXCatCrossSectionProcess(
                process_id=f"s-{s_lvl.level_id}-{p_lvl.level_id}",
                collision_type=LXCatCollisionType.EXCITATION,
                target=f"{s_lvl.display_name}->{p_lvl.display_name}",
                threshold_eV=gap,
                energy_eV=(gap, 10.0, 40.0, 80.0),
                cross_section_m2=(0.0, 3.0e-20, 1.5e-20, 0.8e-20),
                metadata={},
            )
            stepwise.append(
                MappedStepwiseCrossSection(
                    process=proc,
                    lower_level_id=s_lvl.level_id,
                    upper_level_id=p_lvl.level_id,
                    lower_paschen=s_lvl.display_name,
                    upper_paschen=p_lvl.display_name,
                    atomic_gap_eV=gap,
                    threshold_minus_atomic_gap_eV=0.0,
                    threshold_interval_supported=True,
                )
            )

    mixing: list[Mapped4sMixing] = []
    for i in range(len(s_levels)):
        for j in range(i + 1, len(s_levels)):
            lo, hi = s_levels[i], s_levels[j]
            gap = hi.energy_eV - lo.energy_eV
            proc = LXCatCrossSectionProcess(
                process_id=f"m-{lo.level_id}-{hi.level_id}",
                collision_type=LXCatCollisionType.EXCITATION,
                target=f"{lo.display_name}->{hi.display_name}",
                threshold_eV=gap,
                energy_eV=(gap, 5.0, 30.0, 80.0),
                cross_section_m2=(0.0, 2.0e-20, 1.0e-20, 0.5e-20),
                metadata={},
            )
            mixing.append(
                Mapped4sMixing(
                    process=proc,
                    lower_level_id=lo.level_id,
                    upper_level_id=hi.level_id,
                    lower_paschen=lo.display_name,
                    upper_paschen=hi.display_name,
                    atomic_gap_eV=gap,
                    threshold_minus_atomic_gap_eV=0.0,
                    threshold_interval_supported=True,
                )
            )

    return atomic, resonance, ground, tuple(stepwise), tuple(mixing)


def test_assemble_and_solve_15_state_139_process_eedf_cr_matches_maxwellian_limit() -> None:
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_topology()
    te = 2.5
    ne = 1.0e16
    n_ar = 1.0e21
    escapes = {"ar-i-1s4": 0.01, "ar-i-1s2": 0.1}

    dist = maxwellian_reference(te, max_energy_eV=60.0, points=4001)
    pairs = build_eedf_collision_pairs(
        dist,
        atomic,
        ground,
        stepwise,
        mixing,
        energy_gap_convention="atomic_gap",
        max_uncovered_probability=1e-4,
    )
    net = assemble_eedf_cr_network(
        atomic,
        resonance,
        pairs,
        electron_density_m3=ne,
        escape_factors=escapes,
        energy_gap_convention="atomic_gap",
    )
    assert len(net.system.state_ids) == 15
    assert len(net.active_processes) == 139
    assert net.column_conservation_error <= 1e-14
    assert net.review_status == "unreviewed"
    assert net.simulation_assumption_only is True

    sol = solve_eedf_cr_network(net, neutral_argon_density_m3=n_ar)
    assert sol.min_population_m3 >= 0.0
    assert sol.normalization_rel_error <= 1e-10

    # Reconcile against independent Maxwellian detailed-balance 139-process network.
    levels_by_id = {lvl.level_id: lvl for lvl in atomic.levels}
    fwd_g = tuple(
        GroundExcitationCoefficient(
            ch.process_id,
            ch.atomic_level_id,
            ch.threshold_eV,
            rate_from_eedf(ch, dist, max_uncovered_probability=1e-4).rate_coefficient_m3_s,
        )
        for ch in ground
    )
    base_maxw = assemble_maxwellian_network(
        atomic,
        fwd_g,
        electron_temperature_eV=te,
        electron_density_m3=ne,
        ground_state_id="ar-i-ground",
        ground_degeneracy=1,
        distribution_model="Maxwellian",
        include_deexcitation=True,
        include_radiation=True,
    )
    with_res = add_resonance_losses(
        base_maxw,
        atomic,
        resonance,
        ground_state_id="ar-i-ground",
        escape_factors=escapes,
    )
    extra_procs: list[RateProcess] = []
    for ch in (*stepwise, *mixing):
        k_up = rate_from_eedf(ch, dist, max_uncovered_probability=1e-4).rate_coefficient_m3_s
        lo = levels_by_id[ch.lower_level_id]
        hi = levels_by_id[ch.upper_level_id]
        k_dn = maxwellian_deexcitation_coefficient(
            k_up,
            gap_eV=ch.atomic_gap_eV,
            temperature_eV=te,
            lower_degeneracy=lo.degeneracy,
            upper_degeneracy=hi.degeneracy,
        )
        extra_procs.append(
            RateProcess(
                f"ref-up:{ch.process.process_id}",
                lo.level_id,
                hi.level_id,
                ne * k_up,
                "ref_up",
                "Maxwellian_ref",
            )
        )
        extra_procs.append(
            RateProcess(
                f"ref-dn:{ch.process.process_id}",
                hi.level_id,
                lo.level_id,
                ne * k_dn,
                "ref_dn",
                "Maxwellian_ref",
            )
        )
    ref_sys = assemble_rate_matrix(
        with_res.system.state_ids,
        (*with_res.active_processes, *extra_procs),
    )
    ref_sol = solve_population(ref_sys, PopulationConstraint(total_density_m3=n_ar))
    assert np.allclose(sol.population.population_m3, ref_sol.population_m3, rtol=1e-5, atol=0.0)


def test_assemble_eedf_cr_network_rejects_missing_or_invalid_pairs() -> None:
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_topology()
    dist = maxwellian_reference(2.0, max_energy_eV=60.0, points=1001)
    pairs = build_eedf_collision_pairs(
        dist,
        atomic,
        ground,
        stepwise,
        mixing,
        energy_gap_convention="atomic_gap",
        max_uncovered_probability=1e-4,
    )

    with pytest.raises(ValueError, match="expected 54 paired EEDF channels"):
        assemble_eedf_cr_network(
            atomic,
            resonance,
            pairs[:-1],
            electron_density_m3=1e16,
            escape_factors={"ar-i-1s4": 0.01, "ar-i-1s2": 0.1},
            energy_gap_convention="atomic_gap",
        )

    bad_pair = EEDFCollisionPair(
        family=pairs[0].family,
        process_id=pairs[0].process_id,
        lower_level_id=pairs[0].lower_level_id,
        upper_level_id=pairs[0].upper_level_id,
        forward_rate_m3_s=pairs[0].forward_rate_m3_s,
        reverse_rate_m3_s=-1.0,
        energy_gap_convention="atomic_gap",
        energy_gap_eV=pairs[0].energy_gap_eV,
        atomic_gap_eV=pairs[0].atomic_gap_eV,
        nominal_threshold_eV=pairs[0].nominal_threshold_eV,
        lower_degeneracy=pairs[0].lower_degeneracy,
        upper_degeneracy=pairs[0].upper_degeneracy,
    )
    with pytest.raises(ValueError, match="non-finite or negative rate coefficient"):
        assemble_eedf_cr_network(
            atomic,
            resonance,
            (bad_pair, *pairs[1:]),
            electron_density_m3=1e16,
            escape_factors={"ar-i-1s4": 0.01, "ar-i-1s2": 0.1},
            energy_gap_convention="atomic_gap",
        )
