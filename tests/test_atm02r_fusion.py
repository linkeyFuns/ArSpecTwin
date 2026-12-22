"""ATM-02R aligned model, TBR pairing, neutral limit and numerical audit tests."""

from __future__ import annotations

import dataclasses
from typing import Any

import numpy as np
import pytest

from arspectwin.kinetics.coupled_cr import build_coupled_cr_system, solve_coupled_cr_steady
from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    atm01_line_table,
    build_atm01_dataset,
    build_neutral_15state_subset,
    solve_atm01_steady,
    solve_atm01_truncation_loss,
)
from arspectwin.simulate.ar_numerical_audit import audit_steady_convergence
from tests.test_v011a_coupled_cr_engine import _pipeline_dataset

TOTAL_AR_M3 = 1.0e18
TE_EV = 2.0
NE_M3 = 1.0e17


@pytest.fixture(scope="module")
def aligned_dataset() -> Any:
    return build_atm01_dataset()


def _rate_at(process: object, te: float = TE_EV) -> float:
    process = process  # type: ignore[assignment]
    grid = np.asarray(process.grid_eV, dtype=np.float64)  # type: ignore[attr-defined]
    values = np.asarray(process.values_si(), dtype=np.float64)  # type: ignore[attr-defined]
    return float(np.interp(te, grid, values))


def test_aligned_neutral_state_space_branches_and_processes(aligned_dataset: Any) -> None:
    dataset = aligned_dataset
    assert dataset.origin == "synthetic"  # type: ignore[attr-defined]
    assert len(dataset.snapshot.levels) == 23  # type: ignore[attr-defined]
    assert len(dataset.snapshot.transitions) == 37  # type: ignore[attr-defined]
    assert len(dataset.processes) == 152  # type: ignore[attr-defined]
    ar1_levels = [level for level in dataset.snapshot.levels if level.species == "ArI"]  # type: ignore[attr-defined]
    assert len(ar1_levels) == 15
    neutral_transitions = [
        transition for transition in dataset.snapshot.transitions  # type: ignore[attr-defined]
        if transition.upper_level_id.startswith("ArI:")
        and "resonance_escape" not in transition.transition_id
    ]
    assert len(neutral_transitions) == 29
    by_id = {transition.transition_id: transition for transition in dataset.snapshot.transitions}  # type: ignore[attr-defined]
    assert by_id["ArI:4p2->4s1"].einstein_a_s == pytest.approx(3.3e7)
    assert by_id["ArI:4p1->4s1"].einstein_a_s == pytest.approx(1.89e7)
    assert by_id["ArI:4s2->g:resonance_escape"].einstein_a_s == pytest.approx(1.32e6)
    assert by_id["ArI:4s4->g:resonance_escape"].einstein_a_s == pytest.approx(5.32e7)
    neutral = build_neutral_15state_subset(dataset)  # type: ignore[arg-type]
    assert len(neutral.snapshot.levels) == 15
    assert len(neutral.snapshot.transitions) == 31
    assert len(neutral.processes) == 108
    source_ids = {source.source_id for source in dataset.snapshot.sources}  # type: ignore[attr-defined]
    assert "nist-asd-5.12-Ar-I-2026-09-11" in source_ids


def test_strict_and_independent_tbr_modes_are_distinct(aligned_dataset: Any) -> None:
    base = ATM01Assumptions().validated()
    with pytest.raises(ValueError, match="detailed_balance"):
        build_atm01_dataset(dataclasses.replace(base, tbr_scale=10.0))
    strict_ion_hi = build_atm01_dataset(
        dataclasses.replace(base, ionization_scale=10.0),
    )
    processes_base = {p.process_id: p for p in aligned_dataset.processes}  # type: ignore[attr-defined]
    processes_hi = {p.process_id: p for p in strict_ion_hi.processes}
    base_tbr = _rate_at(processes_base["tbr:II:g1->I:g"])
    hi_tbr = _rate_at(processes_hi["tbr:II:g1->I:g"])
    assert hi_tbr == pytest.approx(base_tbr * 10.0, rel=1e-12)
    assert _rate_at(processes_hi["ion:I:g->ArII:g1"]) == pytest.approx(
        _rate_at(processes_base["ion:I:g->ArII:g1"]) * 10.0, rel=1e-12,
    )
    independent_hi = build_atm01_dataset(dataclasses.replace(
        base, tbr_mode="independent_scale", tbr_scale=1.0, ionization_scale=10.0,
    ))
    processes_ind = {p.process_id: p for p in independent_hi.processes}
    assert _rate_at(processes_ind["tbr:II:g1->I:g"]) == pytest.approx(
        base_tbr, rel=1e-12,
    )
    independent_tbr = build_atm01_dataset(dataclasses.replace(
        base, tbr_mode="independent_scale", tbr_scale=10.0,
    ))
    processes_ind_tbr = {p.process_id: p for p in independent_tbr.processes}
    assert _rate_at(processes_ind_tbr["tbr:II:g1->I:g"]) == pytest.approx(
        base_tbr * 10.0, rel=1e-12,
    )
    # Detailed-balance back-reconstruction at 2 eV for all 10 paired channels.
    levels = {level.level_id: level for level in aligned_dataset.snapshot.levels}  # type: ignore[attr-defined]
    thermal_inverse = (
        2.0 * np.pi * 9.1093837139e-31 * 1.602176634e-19 * TE_EV
        / (6.62607015e-34 ** 2)
    ) ** 1.5
    checked = 0
    for process in aligned_dataset.processes:  # type: ignore[attr-defined]
        if not process.process_id.startswith("ion:I:"):
            continue
        lower = process.from_level_id
        upper = process.to_level_id
        tbr_id = f"tbr:II:{upper.split(':')[1]}->I:{lower.split(':')[1]}"
        lower_level = levels[lower]
        upper_level = levels[upper]
        threshold = 15.7596119 - float(lower_level.energy_eV)
        if upper == "ArII:g2":
            threshold += 0.177493
        ion_rate = _rate_at(process)
        tbr_rate = _rate_at(processes_base[tbr_id])
        reconstructed = (
            tbr_rate
            * (2.0 * float(upper_level.degeneracy) / float(lower_level.degeneracy))
            * thermal_inverse * float(np.exp(-threshold / TE_EV))
        )
        assert reconstructed == pytest.approx(ion_rate, rel=1e-9)
        checked += 1
    assert checked == 10


def test_ar_iii_flux_closure_and_neutral_degeneration_limit(
    aligned_dataset: Any,
) -> None:
    truncation = solve_atm01_truncation_loss(
        aligned_dataset,  # type: ignore[arg-type]
        electron_temperature_eV=TE_EV,
        electron_density_m3=NE_M3,
        total_argon_reference_m3=TOTAL_AR_M3,
        ar_iii_rate_coefficient_m3_s=1.0e-17,
    )
    assert truncation["ar_iii_loss_flux_m3_s"] == pytest.approx(
        truncation["source_rate_m3_s"], rel=1e-10,
    )
    assert truncation["ar_iii_loss_flux_closure_relative_error"] < 1e-10

    neutral_dataset = build_neutral_15state_subset(aligned_dataset)  # type: ignore[arg-type]
    neutral_network = build_coupled_cr_system(
        neutral_dataset,
        process_ids=tuple(p.process_id for p in neutral_dataset.processes),
        radiative_ids=tuple(t.transition_id for t in neutral_dataset.snapshot.transitions),
        electron_temperature_eV=TE_EV,
        electron_density_m3=NE_M3,
    )
    neutral_population = solve_coupled_cr_steady(
        neutral_network, totals_m3={"Ar": TOTAL_AR_M3},
    )
    neutral_by_state = dict(zip(
        neutral_network.system.state_ids, neutral_population, strict=True,
    ))
    neutral_lines = {
        row["transition_id"]: float(row["integrated_line_radiance_W_m2_sr"])
        for row in atm01_line_table(
            neutral_dataset, neutral_network.system.state_ids, neutral_population,
            line_of_sight_m=0.05,
        )
    }
    weak_coupling = build_atm01_dataset(
        dataclasses.replace(ATM01Assumptions().validated(), charge_coupling_scale=1.0e-6),
    )
    coupled = solve_atm01_steady(
        weak_coupling,
        electron_temperature_eV=TE_EV,
        electron_density_m3=NE_M3,
        total_argon_m3=TOTAL_AR_M3,
    )
    coupled_by_state = dict(zip(coupled.state_ids, coupled.population_m3, strict=True))
    max_state_difference = max(
        abs(coupled_by_state[state_id] - neutral_by_state[state_id])
        / max(neutral_by_state[state_id], 1.0e-300)
        for state_id in neutral_by_state
    )
    assert max_state_difference < 1.0e-2
    coupled_lines = {
        row["transition_id"]: float(row["integrated_line_radiance_W_m2_sr"])
        for row in atm01_line_table(
            weak_coupling, coupled.state_ids, coupled.population_m3, line_of_sight_m=0.05,
        )
    }
    for line_id in ("ArI:4p2->4s1", "ArI:4p1->4s1", "ArI:4p5->4s1"):
        assert coupled_lines[line_id] == pytest.approx(
            neutral_lines[line_id], rel=1.0e-2,
        )
    full = solve_atm01_steady(
        aligned_dataset,  # type: ignore[arg-type]
        electron_temperature_eV=TE_EV,
        electron_density_m3=NE_M3,
        total_argon_m3=TOTAL_AR_M3,
    )
    assert full.ar_ii_fraction > 1.0e-3


def test_independent_equilibrated_steady_audit_on_synthetic_model() -> None:
    states, lines = audit_steady_convergence(
        _pipeline_dataset(),
        electron_temperature_values_eV=(2.0,),
        electron_density_values_m3=(1.0e17,),
        total_argon_m3=TOTAL_AR_M3,
    )
    assert len(states) == 5 and len(lines) == 3
    assert all(row["credibility"] == "credible" for row in states)
    assert all(row["credibility"] == "credible" for row in lines)
    assert all(float(row["reference_relative_residual"]) < 1.0e-12 for row in states)
    assert max(float(row["relative_error_scaled"]) for row in states) < 1.0e-12
