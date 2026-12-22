"""ATM-02 EEDF distribution, rate-integration and transient theory tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from arspectwin.atomic.lxcat import MappedGroundExcitation
from arspectwin.kinetics.electron_average import EnergyProbabilityDensity, average_excitation_rate
from arspectwin.kinetics.transient_cr import TransientPlasmaDrive, solve_transient_cr
from arspectwin.simulate.ar_eedf_theory import (
    atomic_line_radiances,
    bimaxwellian_same_mean,
    build_atm02_distributions,
    build_eedf_phase_provider,
    build_eedf_rate_components,
    distribution_diagnostics,
    druyvesteyn_same_mean,
    eedf_integration_convergence,
    maxwellian_at_mean,
    run_public_15state_eedf_case,
)
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def public_inputs() -> Any:
    return M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()


def test_equal_mean_distributions_and_tail_ordering() -> None:
    distributions = build_atm02_distributions(2.0)
    names = [spec.name for spec in distributions]
    assert names == [
        "maxwellian_reference", "druyvesteyn_same_mean", "bimaxwellian_same_mean",
    ]
    means = [spec.mean_energy_eV for spec in distributions]
    assert max(means) - min(means) < 1e-5
    stats = {
        spec.name: distribution_diagnostics(spec.distribution) for spec in distributions
    }
    for spec in distributions:
        assert stats[spec.name]["represented_probability"] == pytest.approx(1.0, abs=1e-6)
        assert stats[spec.name]["mean_energy_eV"] == pytest.approx(3.0, abs=5e-5)
    tail_druy = stats["druyvesteyn_same_mean"]["probability_above_11p548354_eV"]
    tail_max = stats["maxwellian_reference"]["probability_above_11p548354_eV"]
    tail_bimax = stats["bimaxwellian_same_mean"]["probability_above_11p548354_eV"]
    assert tail_druy < tail_max < tail_bimax
    assert tail_bimax / tail_max > 2.0
    assert tail_max / tail_druy > 10.0
    maxwell_at_2 = maxwellian_at_mean(3.0)
    assert distribution_diagnostics(maxwell_at_2)["mean_energy_eV"] == pytest.approx(
        3.0, abs=1e-6,
    )
    with pytest.raises(ValueError, match="between cold and hot"):
        bimaxwellian_same_mean(3.0, cold_temperature_eV=2.0, hot_temperature_eV=2.5)
    with pytest.raises(ValueError, match="positive"):
        druyvesteyn_same_mean(0.0)


@pytest.mark.local_reports
@pytest.mark.local_raw_data
def test_public_15state_eedf_cases_and_coverage(public_inputs: Any) -> None:
    loaded = public_inputs
    maxwellian = maxwellian_at_mean(3.0)
    druy = druyvesteyn_same_mean(3.0)
    bimax = bimaxwellian_same_mean(3.0)
    results = []
    for name, distribution in (
        ("maxwellian", maxwellian), ("druy", druy), ("bimax", bimax),
    ):
        case = run_public_15state_eedf_case(
            loaded,
            distribution,
            distribution_name=name,
            case_id=name,
            energy_gap_convention="atomic_gap",
            source_grid_points=101,
        )
        assert case.result.review_status == "unreviewed"
        assert case.coverage["channel_count"] == 54
        assert case.coverage["all_channels_within_uncovered_limit"] is True
        assert case.coverage["tail_rate_error_bounded"] is False
        assert case.result.solution.population.relative_residual < 1e-10
        assert case.metastable_and_resonance["total_argon_m3"] == pytest.approx(
            1.0e21, rel=1e-10,
        )
        results.append(case)
    maxwell_case, druy_case, bimax_case = results
    assert (
        druy_case.metastable_and_resonance["metastable_4s_fraction_of_total"]
        < maxwell_case.metastable_and_resonance["metastable_4s_fraction_of_total"]
        < bimax_case.metastable_and_resonance["metastable_4s_fraction_of_total"]
    )
    assert sum(maxwell_case.line_radiance_by_transition.values()) > sum(
        druy_case.line_radiance_by_transition.values()
    )
    assert sum(bimax_case.line_radiance_by_transition.values()) > sum(
        maxwell_case.line_radiance_by_transition.values()
    )
    analytic = atomic_line_radiances(
        loaded.atomic_loaded.snapshot,
        maxwell_case.population_by_level_id,
        line_of_sight_m=0.05,
    )
    for transition_id, radiance in maxwell_case.line_radiance_by_transition.items():
        assert analytic[transition_id] == pytest.approx(radiance, rel=1e-12)


@pytest.mark.local_reports
@pytest.mark.local_raw_data
def test_phase_provider_transient_and_integration_convergence(public_inputs: Any) -> None:
    loaded = public_inputs
    pulse = build_eedf_rate_components(loaded, maxwellian_at_mean(3.0))
    afterglow = build_eedf_rate_components(loaded, maxwellian_at_mean(1.5))
    provider = build_eedf_phase_provider(
        pulse, afterglow, pulse_temperature_eV=2.0, afterglow_temperature_eV=1.0,
    )
    matrix = provider.rate_matrix_s(1.5, 1.0e16)
    assert matrix.shape == (15, 15)
    scale = np.maximum(1.0, np.max(np.abs(matrix), axis=0))
    assert np.max(np.abs(matrix.sum(axis=0)) / scale) < 1e-10
    with pytest.raises(ValueError, match="outside declared"):
        provider.rate_matrix_s(3.0, 1.0)
    drive = TransientPlasmaDrive(
        time_s=(0.0, 1.0e-4, 1.0e-4 + 1.0e-9, 1.0e-3),
        electron_temperature_eV=(2.0, 2.0, 1.0, 1.0),
        electron_density_m3=(1.0e16, 1.0e16, 1.0e15, 1.0e15),
        neutral_argon_density_m3=1.0e21,
        line_of_sight_m=0.05,
    )
    y0 = np.zeros(15)
    y0[0] = 1.0e21
    solution = solve_transient_cr(
        provider, drive, initial_populations_m3=y0,
        eval_times_s=np.linspace(0.0, 1.0e-3, 21),
        method="Radau", rtol=1.0e-7, atol_rel=1.0e-16,
    )
    assert solution.max_conservation_error < 1.0e-10
    assert np.all(solution.populations_m3 >= 0.0)
    assert np.all(np.isfinite(solution.populations_m3))
    assert solution.populations_m3[-1, 1:5].sum() > 0.0
    convergence = eedf_integration_convergence(
        loaded, maxwellian_at_mean, mean_energy_eV=3.0,
        sample_counts=(1001, 2001),
    )
    assert len(convergence) == 2
    assert abs(convergence[0]["mean_energy_eV"] - 3.0) < 1e-5
    assert all(row["tail_rate_error_bounded"] == 0.0 for row in convergence)
    assert all(row["max_uncovered_probability"] < 1e-6 for row in convergence)


def test_synthetic_threshold_cross_section_numeric_rates() -> None:
    """Pure synthetic analytic check: uniform EEDF and linear-threshold cross section."""

    process = MappedGroundExcitation(
        process_id="synthetic-linear-threshold",
        atomic_level_id="synthetic-level",
        process_group="electron_ground_to_4p",
        threshold_eV=2.0,
        energy_eV=(2.0, 6.0),
        cross_section_m2=(0.0, 4.0e-20),
        lxcat_target="synthetic-only",
    )
    distribution = EnergyProbabilityDensity(
        (0.0, 6.0), (1.0 / 6.0, 1.0 / 6.0), 0.0, "synthetic uniform",
    )
    result = average_excitation_rate(process, distribution)
    # Integrand sigma(E) sqrt(E) P over [2,6]: sigma=1e-20*(E-2), P=1/6.
    integral = (1.0e-20 / 6.0) * (
        (2.0 / 5.0) * (6.0 ** 2.5 - 2.0 ** 2.5)
        - 2.0 * (2.0 / 3.0) * (6.0 ** 1.5 - 2.0 ** 1.5)
    )
    velocity = np.sqrt(2.0 * 1.602176634e-19 / 9.1093837139e-31)
    assert result.rate_coefficient_m3_s == pytest.approx(
        float(velocity) * float(integral), rel=2e-12,
    )
    assert result.uncovered_probability == 0.0
    assert result.tail_rate_error_bounded is False
    # Equal-mean non-Maxwellian tail ordering on the same synthetic linear shape
    # extended to 120 eV so the EEDF tail above the cross-section support is negligible.
    wide_process = MappedGroundExcitation(
        process_id="synthetic-linear-threshold-wide",
        atomic_level_id="synthetic-level",
        process_group="electron_ground_to_4p",
        threshold_eV=2.0,
        energy_eV=(2.0, 120.0),
        cross_section_m2=(0.0, 1.18e-18),
        lxcat_target="synthetic-only",
    )
    maxima = build_atm02_distributions(2.0)
    rates = {
        spec.name: average_excitation_rate(
            wide_process, spec.distribution, max_uncovered_probability=1e-6,
        ).rate_coefficient_m3_s
        for spec in maxima
    }
    assert rates["druyvesteyn_same_mean"] < rates["maxwellian_reference"]
    assert rates["maxwellian_reference"] < rates["bimaxwellian_same_mean"]
