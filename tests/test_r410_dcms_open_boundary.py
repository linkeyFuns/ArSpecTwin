"""Asset-free analytical and contract tests for R4.10 DCMS open-boundary and transfer."""

from __future__ import annotations

import math
from datetime import date
from typing import Any

import numpy as np
import pytest
from scipy.special import ive
from scipy.special import voigt_profile as scipy_voigt_profile
from typer.testing import CliRunner

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.cli_commands.apps import app
from arspectwin.kinetics.bohm_reference import cold_ion_bohm_speed
from arspectwin.kinetics.dcms_boundary import (
    ARGON_MASS_KG,
    DCMSBoundarySpec,
    build_wall_recycling_processes,
    compute_bohm_ion_wall_loss_s,
    mewe_escape_factor,
    solve_atomic_kinetic_dataset_open_boundary,
)
from arspectwin.kinetics.system import assemble_rate_matrix
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, SourceRecord, Transition
from arspectwin.simulate.cr_model_registry import get_model_entry, load_registry
from arspectwin.simulate.cr_research import (
    CRForwardOptions,
    CRResearchRequest,
    LoadedCRResearchModel,
    cr_spectrum_identities,
    run_cr_research_spectrum,
)
from arspectwin.spectra.self_absorption import voigt_slab_escape_factor
from arspectwin.spectra.transfer import propagate_uniform_slab_on_grid
from backend.cr_research_archive import (
    _validate_bound_identity,
    _validate_mcelroy_node,
    compare_results,
)


def _gaussian_escape_series(tau0: float, n_terms: int = 80) -> float:
    return sum(((-tau0) ** k) / (math.factorial(k + 1) * math.sqrt(k + 1)) for k in range(n_terms))


def _synthetic_source() -> SourceRecord:
    return SourceRecord(
        source_id="syn-r410",
        source_version="v1",
        access_date=date(2027, 1, 1),
        source_hash=f"sha256:{'0' * 64}",
        license_status="unknown",
    )


def _synthetic_two_state_dataset(*, k_iz: float, alpha_rr: float) -> AtomicKineticDataset:
    src = _synthetic_source()
    levels = (
        AtomicLevel(
            level_id="ArI:T01", species="ArI", display_name="g", energy_eV=0.0,
            degeneracy=1, source_id="syn-r410", configuration="3p6",
        ),
        AtomicLevel(
            level_id="ArII:T01", species="ArII", display_name="ion", energy_eV=15.7596,
            degeneracy=4, source_id="syn-r410", configuration="3p5",
        ),
    )
    snap = AtomicSnapshot(
        schema_version="1.0.0", snapshot_id="syn-2s", sources=(src,),
        levels=levels, transitions=(),
    )
    procs = (
        KineticProcess(
            process_id="iz:1", kind="ionization", quantity="maxwellian_rate",
            from_level_id="ArI:T01", to_level_id="ArII:T01", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 4.0), values=(k_iz, k_iz),
            source_id="syn-r410",
        ),
        KineticProcess(
            process_id="rr:1", kind="recombination", recombination_mechanism="radiative",
            quantity="maxwellian_rate", from_level_id="ArII:T01", to_level_id="ArI:T01",
            unit="m3/s", axis="electron_temperature_eV", grid_eV=(1.0, 4.0),
            values=(alpha_rr, alpha_rr), source_id="syn-r410",
        ),
    )
    species = (
        KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
        KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
    )
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1", origin="synthetic",
        snapshot=snap, species=species, processes=procs,
    )


def _synthetic_three_state_trapping_dataset() -> AtomicKineticDataset:
    src = _synthetic_source()
    levels = (
        AtomicLevel(
            level_id="ArI:T01", species="ArI", display_name="g", energy_eV=0.0,
            degeneracy=1, source_id="syn-r410", configuration="3s2.3p6",
        ),
        AtomicLevel(
            level_id="ArI:T03", species="ArI", display_name="1s4", energy_eV=11.6236,
            degeneracy=3, source_id="syn-r410", configuration="3p5.4s1",
        ),
        AtomicLevel(
            level_id="ArII:T01", species="ArII", display_name="ion", energy_eV=15.7596,
            degeneracy=4, source_id="syn-r410", configuration="3p5",
        ),
    )
    res_tr = Transition(
        transition_id="rad:ArI:T03->ArI:T01",
        upper_level_id="ArI:T03", lower_level_id="ArI:T01",
        wavelength_nm=106.666, wavelength_medium="vacuum", wavelength_kind="ritz",
        einstein_a_s=1.32e8, source_id="syn-r410",
    )
    snap = AtomicSnapshot(
        schema_version="1.0.0", snapshot_id="syn-3s", sources=(src,),
        levels=levels, transitions=(res_tr,),
    )
    procs = (
        KineticProcess(
            process_id="exc:g->1s4", kind="excitation", quantity="maxwellian_rate",
            from_level_id="ArI:T01", to_level_id="ArI:T03", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 4.0), values=(1.0e-16, 1.0e-16),
            source_id="syn-r410",
        ),
        KineticProcess(
            process_id="deexc:1s4->g", kind="deexcitation", quantity="maxwellian_rate",
            from_level_id="ArI:T03", to_level_id="ArI:T01", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 4.0), values=(1.0e-15, 1.0e-15),
            source_id="syn-r410",
        ),
        KineticProcess(
            process_id="iz:g->ion", kind="ionization", quantity="maxwellian_rate",
            from_level_id="ArI:T01", to_level_id="ArII:T01", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 4.0), values=(1.0e-16, 1.0e-16),
            source_id="syn-r410",
        ),
        KineticProcess(
            process_id="rr:ion->g", kind="recombination", recombination_mechanism="radiative",
            quantity="maxwellian_rate", from_level_id="ArII:T01", to_level_id="ArI:T01",
            unit="m3/s", axis="electron_temperature_eV", grid_eV=(1.0, 4.0),
            values=(1.0e-18, 1.0e-18), source_id="syn-r410",
        ),
    )
    species = (
        KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
        KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
    )
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1", origin="synthetic",
        snapshot=snap, species=species, processes=procs,
    )


def test_voigt_slab_escape_factor_matches_gaussian_and_lorentz_analytical_limits() -> None:
    gauss_taus = np.array([0.0, 1.0e-7, 1.0e-2, 0.1, 1.0, 5.0, 20.0])
    got_g = voigt_slab_escape_factor(gauss_taus, 1.0e-12, 0.0)
    expected_g = np.array([_gaussian_escape_series(float(t)) for t in gauss_taus])
    assert np.allclose(got_g, expected_g, rtol=1.0e-6, atol=1.0e-12)

    lorentz_taus = np.array([0.01, 0.1, 1.0, 10.0, 100.0, 1000.0])
    expected_l = ive(0, 0.5 * lorentz_taus) + ive(1, 0.5 * lorentz_taus)
    got_l_exact = voigt_slab_escape_factor(lorentz_taus, 0.0, 1.0e-12)
    assert np.allclose(got_l_exact, expected_l, rtol=1.0e-6)

    # Large Voigt damping a = 100 must converge closely to the Lorentz limit.
    sigma_val = 1.0e-14
    gamma_val = 100.0 * math.sqrt(2.0) * sigma_val
    got_l_voigt = voigt_slab_escape_factor(lorentz_taus, sigma_val, gamma_val)
    assert np.allclose(got_l_voigt, expected_l, rtol=5.0e-4)

    # Cross-check mixed Voigt (a = 0.2, 1.0; tau0 = 2.5) against direct slab integration.
    # Use a symmetric log-spaced grid spanning ±1e-7 m (~7e4 * gamma) so Lorentz wings converge.
    half = np.geomspace(1.0e-15, 1.0e-7, 20000)
    grid = np.concatenate((-half[::-1], np.array([0.0]), half)) + 5.0e-7
    for a_val in (0.2, 1.0):
        s_m = 1.0e-12
        g_m = a_val * math.sqrt(2.0) * s_m
        phi = scipy_voigt_profile(grid - 5.0e-7, s_m, g_m)
        phi0 = float(scipy_voigt_profile(0.0, s_m, g_m))
        tau_grid = 2.5 * (phi / phi0)
        transferred = propagate_uniform_slab_on_grid(
            grid, phi, tau_grid, wavelength_medium="vacuum",
        )
        numeric_theta = float(np.trapezoid(transferred.emergent_spectral_radiance, grid))
        analytic_theta = float(voigt_slab_escape_factor(2.5, s_m, g_m))
        assert analytic_theta == pytest.approx(numeric_theta, rel=1.0e-4)

    # Non-gain contract: negative tau0 returns 1.0.
    assert voigt_slab_escape_factor(-0.5, 1.0e-12, 1.0e-13) == pytest.approx(1.0)

    # Pure Lorentz asymptotic regime above ive NaN threshold (~2.2e9), plus switch continuity.
    extreme_taus = np.array([2.0e8, 3.0e9, 1.0e10])
    got_extreme = voigt_slab_escape_factor(extreme_taus, 0.0, 1.0e-12)
    expected_extreme = np.sqrt(4.0 / (math.pi * extreme_taus)) * (1.0 - 1.0 / (4.0 * extreme_taus))
    assert np.all(np.isfinite(got_extreme))
    assert np.allclose(got_extreme, expected_extreme, rtol=1.0e-10)
    below_sw = float(voigt_slab_escape_factor(2.0e8 * (1.0 - 1.0e-6), 0.0, 1.0e-12))
    above_sw = float(voigt_slab_escape_factor(2.0e8 * (1.0 + 1.0e-6), 0.0, 1.0e-12))
    assert below_sw > above_sw
    assert (below_sw - above_sw) / below_sw == pytest.approx(1.0e-6, rel=1.0e-2)


def test_open_boundary_analytical_two_state_balance_and_conservation() -> None:
    k_iz, alpha_rr, nu_wall = 1.0e-15, 1.0e-18, 5.0e4
    ne, total = 5.0e16, 1.0e20
    ds = _synthetic_two_state_dataset(k_iz=k_iz, alpha_rr=alpha_rr)
    spec = DCMSBoundarySpec(ion_loss_mode="explicit_frequency", ion_wall_loss_s=nu_wall)
    procs, _summary = build_wall_recycling_processes(ds, 2.0, spec)
    wall_mat = assemble_rate_matrix(("ArI:T01", "ArII:T01"), procs).matrix_s
    assert np.allclose(wall_mat.sum(axis=0), 0.0, atol=1.0e-15)

    solved = solve_atomic_kinetic_dataset_open_boundary(
        ds, te_eV=2.0, ne_m3=ne, total_ar_m3=total, boundary=spec,
    )
    pop = solved["population_m3"]
    expected_ratio = (ne * k_iz) / (ne * alpha_rr + nu_wall)
    assert (pop["ArII:T01"] / pop["ArI:T01"]) == pytest.approx(expected_ratio, rel=1.0e-12)
    assert solved["total_density_relative_error"] < 1.0e-13
    assert solved["solution_acceptance"]["full_matrix_residual_ok"] is True
    assert solved["boundary_diagnostics"]["charge_balance_ratio_ni_over_ne"] == pytest.approx(
        pop["ArII:T01"] / ne, rel=1.0e-12,
    )


def test_bohm_reference_consistency_and_validation_errors() -> None:
    te = 2.0
    freq_z1 = compute_bohm_ion_wall_loss_s(te, effective_loss_length_m=0.02, sheath_edge_factor=0.5)
    u_b = cold_ion_bohm_speed(te, ARGON_MASS_KG)
    assert freq_z1 == pytest.approx(0.5 * u_b / 0.02, rel=1.0e-14)
    freq_z2 = compute_bohm_ion_wall_loss_s(
        te, effective_loss_length_m=0.02, sheath_edge_factor=0.5, charge=2,
    )
    assert freq_z2 / freq_z1 == pytest.approx(math.sqrt(2.0), rel=1.0e-14)

    with pytest.raises(ValueError, match="requires ion_wall_loss_s"):
        DCMSBoundarySpec(ion_loss_mode="explicit_frequency")
    with pytest.raises(ValueError, match="forbids ion_wall_loss_s"):
        DCMSBoundarySpec(
            ion_loss_mode="bohm_unmagnetized_ref_v1",
            effective_loss_length_m=0.02, ion_wall_loss_s=1.0e4,
        )
    with pytest.raises(ValueError, match="requires at least one"):
        DCMSBoundarySpec(
            ion_loss_mode="none", escape_factor_mode="explicit",
        )
    with pytest.raises(ValueError, match="requires mode='fixed_ne'"):
        CRResearchRequest(
            model_id="crv12_306state", mode="quasineutral", te_eV=2.0,
            boundary=DCMSBoundarySpec(
                ion_loss_mode="bohm_unmagnetized_ref_v1", effective_loss_length_m=0.02,
            ),
        )
    with pytest.raises(ValueError, match="requires forward.policy='physical_voigt_v1'"):
        CRResearchRequest(
            model_id="crv12_306state", mode="fixed_ne", te_eV=2.0, ne_m3=5e16,
            gas_temperature_K=400.0,
            forward=CRForwardOptions(policy="thin_gaussian_v1", transfer="uniform_slab_grid_v1"),
        )


def test_escape_factor_explicit_and_picard_self_consistent() -> None:
    ds = _synthetic_three_state_trapping_dataset()
    ne, total = 5.0e16, 1.0e20
    thin = solve_atomic_kinetic_dataset_open_boundary(
        ds, te_eV=2.0, ne_m3=ne, total_ar_m3=total,
        boundary=DCMSBoundarySpec(ion_loss_mode="explicit_frequency", ion_wall_loss_s=1.0e4),
    )
    beta = 0.01
    trapped = solve_atomic_kinetic_dataset_open_boundary(
        ds, te_eV=2.0, ne_m3=ne, total_ar_m3=total,
        boundary=DCMSBoundarySpec(
            ion_loss_mode="explicit_frequency", ion_wall_loss_s=1.0e4,
            escape_factor_mode="explicit", beta_1s4=beta,
        ),
    )
    a_val = 1.32e8
    k_de = 1.0e-15
    expected_boost = (a_val + ne * k_de) / (beta * a_val + ne * k_de)
    actual_boost = (
        (trapped["population_m3"]["ArI:T03"] / trapped["population_m3"]["ArI:T01"])
        / (thin["population_m3"]["ArI:T03"] / thin["population_m3"]["ArI:T01"])
    )
    assert actual_boost == pytest.approx(expected_boost, rel=1.0e-10)

    def make_eval(length_m: float, mode: str) -> Any:
        def evaluator(pop_map: dict[str, float]) -> dict[str, tuple[float, float]]:
            tau0 = 1.0e-17 * length_m * max(3.0 * pop_map["ArI:T01"] - pop_map["ArI:T03"], 0.0)
            if mode == "mewe":
                return {"rad:ArI:T03->ArI:T01": (mewe_escape_factor(tau0), tau0)}
            b = float(voigt_slab_escape_factor(tau0, 1.0e-13, 1.0e-14))
            return {"rad:ArI:T03->ArI:T01": (b, tau0)}

        return evaluator

    for mode in ("voigt_slab_self_consistent_v1", "mewe_self_consistent_v1"):
        eval_kind = "mewe" if "mewe" in mode else "voigt"
        small = solve_atomic_kinetic_dataset_open_boundary(
            ds, te_eV=2.0, ne_m3=ne, total_ar_m3=total,
            boundary=DCMSBoundarySpec(
                ion_loss_mode="explicit_frequency", ion_wall_loss_s=1.0e4,
                escape_factor_mode=mode,  # type: ignore[arg-type]
                escape_length_m=0.002,
            ),
            escape_evaluator=make_eval(0.002, eval_kind),
        )
        large = solve_atomic_kinetic_dataset_open_boundary(
            ds, te_eV=2.0, ne_m3=ne, total_ar_m3=total,
            boundary=DCMSBoundarySpec(
                ion_loss_mode="explicit_frequency", ion_wall_loss_s=1.0e4,
                escape_factor_mode=mode,  # type: ignore[arg-type]
                escape_length_m=0.05,
            ),
            escape_evaluator=make_eval(0.05, eval_kind),
        )
        assert small["boundary_diagnostics"]["trapping_converged"] is True
        assert large["boundary_diagnostics"]["trapping_converged"] is True
        assert large["population_m3"]["ArI:T03"] > small["population_m3"]["ArI:T03"]
        large_beta = large["boundary_diagnostics"]["effective_beta_1s4"]
        small_beta = small["boundary_diagnostics"]["effective_beta_1s4"]
        assert large_beta < small_beta
        assert large_beta == large["radiative_escape_factors"]["rad:ArI:T03->ArI:T01"]
        populations = large["population_m3"]
        excitation_per_upper_s = ne * 1.0e-16 * populations["ArI:T01"] / populations["ArI:T03"]
        recovered_beta = (excitation_per_upper_s - ne * k_de) / a_val
        assert large_beta == pytest.approx(recovered_beta, rel=1.0e-12)


def test_cr_research_open_boundary_identity_isolation_and_archive_validation() -> None:
    ds = _synthetic_three_state_trapping_dataset()
    entry = get_model_entry(load_registry(), "crv12_306state")
    entry = {
        **entry,
        "state_roles": {
            "low_state_ids": ["ArI:T01", "ArI:T03"],
            "explicit_high_state_ids": [],
            "high_superlevel_state_ids": [],
        },
        "temperature_bounds_eV": [1.0, 4.0],
    }
    loaded = LoadedCRResearchModel(entry, ds, "synthetic-unit", 0.0)

    req_thin = CRResearchRequest(
        model_id="crv12_306state", mode="fixed_ne", te_eV=2.0, ne_m3=5e16, total_ar_m3=1e20,
        gas_temperature_K=400.0, min_nm=700.0, max_nm=710.0,
        forward=CRForwardOptions(policy="thin_gaussian_v1", observe=False),
    )
    req_open = CRResearchRequest(
        model_id="crv12_306state", mode="fixed_ne", te_eV=2.0, ne_m3=5e16, total_ar_m3=1e20,
        gas_temperature_K=400.0, min_nm=700.0, max_nm=710.0,
        forward=CRForwardOptions(
            policy="thin_gaussian_v1", observe=False, transfer="uniform_slab_isolated_v1",
        ),
        boundary=DCMSBoundarySpec(
            ion_loss_mode="bohm_unmagnetized_ref_v1", effective_loss_length_m=0.02,
            escape_factor_mode="voigt_slab_self_consistent_v1",
        ),
    )

    thin_ids = cr_spectrum_identities(req_thin, entry["dataset_sha256"])
    open_ids = cr_spectrum_identities(req_open, entry["dataset_sha256"])
    assert thin_ids[1] != open_ids[1]

    res_thin = run_cr_research_spectrum(req_thin, loaded=loaded)
    res_open = run_cr_research_spectrum(req_open, loaded=loaded)
    assert res_thin.boundary_diagnostics is None
    assert res_open.condition_identity != res_thin.condition_identity
    assert res_open.applicability_status == "OPEN_BOUNDARY_DCMS_RESEARCH_CANDIDATE"
    assert res_open.truncation_passed is None
    assert res_open.boundary_diagnostics is not None
    assert res_open.boundary_diagnostics["trapping_converged"] is True
    assert res_open.forward is not None and res_open.forward.transfer_summary is not None
    assert res_open.forward.transfer_summary["transfer_mode"] == "uniform_slab_isolated_v1"
    _validate_bound_identity(res_thin)
    _validate_bound_identity(res_open)


def test_picard_rejects_invalid_escape_values_and_nonconvergence() -> None:
    ds = _synthetic_three_state_trapping_dataset()
    spec = DCMSBoundarySpec(
        ion_loss_mode="explicit_frequency",
        ion_wall_loss_s=1.0e4,
        escape_factor_mode="voigt_slab_self_consistent_v1",
        escape_length_m=0.02,
    )
    for bad_pair in (
        (float("nan"), 1.0),
        (0.5, float("nan")),
        (-0.1, 1.0),
        (float("inf"), 1.0),
        (True, 1.0),
        (np.bool_(True), 1.0),
        (0.5, np.bool_(False)),
    ):
        with pytest.raises(ValueError, match="escape_evaluator returned invalid value"):
            solve_atomic_kinetic_dataset_open_boundary(
                ds, te_eV=2.0, ne_m3=5.0e16, total_ar_m3=1.0e20, boundary=spec,
                escape_evaluator=lambda _p, bp=bad_pair: {"rad:ArI:T03->ArI:T01": bp},
            )
    for bad_rtol in (float("nan"), True, np.bool_(True)):
        with pytest.raises(ValueError, match="finite trapping_rtol"):
            solve_atomic_kinetic_dataset_open_boundary(
                ds, te_eV=2.0, ne_m3=5.0e16, total_ar_m3=1.0e20, boundary=spec,
                escape_evaluator=lambda _p: {"rad:ArI:T03->ArI:T01": (0.5, 1.0)},
                trapping_rtol=bad_rtol,  # type: ignore[arg-type]
            )
    toggle = {"i": 0}

    def oscillating(_p: dict[str, float]) -> dict[str, tuple[float, float]]:
        toggle["i"] += 1
        val = 0.05 if toggle["i"] % 2 else 0.95
        return {"rad:ArI:T03->ArI:T01": (val, 10.0)}

    with pytest.raises(ValueError, match="did not converge"):
        solve_atomic_kinetic_dataset_open_boundary(
            ds, te_eV=2.0, ne_m3=5.0e16, total_ar_m3=1.0e20, boundary=spec,
            escape_evaluator=oscillating, max_trapping_iterations=4,
        )


def test_cli_rejects_negative_metastable_and_standalone_escape_length(tmp_path: Any) -> None:
    import arspectwin.cli_commands.core  # noqa: F401

    runner = CliRunner()
    out_a = tmp_path / "neg_meta.json"
    res_a = runner.invoke(
        app,
        ["cr-research", "--metastable-wall-loss-s", "-1.0", "--out", str(out_a)],
    )
    assert res_a.exit_code == 1
    assert "metastable_wall_loss_s" in res_a.output

    out_b = tmp_path / "standalone_esc.json"
    res_b = runner.invoke(
        app,
        ["cr-research", "--escape-length-m", "-0.01", "--out", str(out_b)],
    )
    assert res_b.exit_code == 1
    assert "escape_length_m" in res_b.output

    out_c = tmp_path / "standalone_esc_pos.json"
    res_c = runner.invoke(
        app,
        ["cr-research", "--escape-length-m", "0.02", "--out", str(out_c)],
    )
    assert res_c.exit_code == 1
    assert "forbids escape_length_m" in res_c.output

    out_d = tmp_path / "sheath_bad.json"
    res_d = runner.invoke(
        app,
        ["cr-research", "--sheath-edge-factor", "1.5", "--out", str(out_d)],
    )
    assert res_d.exit_code == 1
    assert "sheath_edge_factor" in res_d.output

    out_e = tmp_path / "hot_missing_te.json"
    res_e = runner.invoke(
        app,
        ["cr-research", "--hot-electron-fraction", "0.05", "--out", str(out_e)],
    )
    assert res_e.exit_code == 1
    assert "hot_electron_temperature_eV" in res_e.output


def test_uniform_slab_isolated_and_grid_summary_consistency() -> None:
    src = _synthetic_source()
    levels = (
        AtomicLevel(
            level_id="ArI:T01", species="ArI", display_name="g", energy_eV=0.0,
            degeneracy=1, source_id="syn-r410", configuration="3s2.3p6",
        ),
        AtomicLevel(
            level_id="ArI:T02", species="ArI", display_name="1s5", energy_eV=11.548,
            degeneracy=5, source_id="syn-r410", configuration="3p5.4s1",
        ),
        AtomicLevel(
            level_id="ArI:T07", species="ArI", display_name="2p9", energy_eV=13.076,
            degeneracy=7, source_id="syn-r410", configuration="3p5.4p1",
        ),
        AtomicLevel(
            level_id="ArII:T01", species="ArII", display_name="ion", energy_eV=15.7596,
            degeneracy=4, source_id="syn-r410", configuration="3p5",
        ),
    )
    tr_811 = Transition(
        transition_id="rad:ArI:T07->ArI:T02",
        upper_level_id="ArI:T07", lower_level_id="ArI:T02",
        wavelength_nm=811.754227, wavelength_medium="vacuum", wavelength_kind="ritz",
        einstein_a_s=3.31e7, source_id="syn-r410",
    )
    snap = AtomicSnapshot(
        schema_version="1.0.0", snapshot_id="syn-811", sources=(src,),
        levels=levels, transitions=(tr_811,),
    )
    procs = (
        KineticProcess(
            process_id="exc:g->m", kind="excitation", quantity="maxwellian_rate",
            from_level_id="ArI:T01", to_level_id="ArI:T02", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 4.0), values=(1.0e-14, 1.0e-14),
            source_id="syn-r410",
        ),
        KineticProcess(
            process_id="deexc:m->g", kind="deexcitation", quantity="maxwellian_rate",
            from_level_id="ArI:T02", to_level_id="ArI:T01", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 4.0), values=(1.0e-15, 1.0e-15),
            source_id="syn-r410",
        ),
        KineticProcess(
            process_id="exc:m->p", kind="excitation", quantity="maxwellian_rate",
            from_level_id="ArI:T02", to_level_id="ArI:T07", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 4.0), values=(1.0e-13, 1.0e-13),
            source_id="syn-r410",
        ),
        KineticProcess(
            process_id="iz:g->ion", kind="ionization", quantity="maxwellian_rate",
            from_level_id="ArI:T01", to_level_id="ArII:T01", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 4.0), values=(1.0e-16, 1.0e-16),
            source_id="syn-r410",
        ),
        KineticProcess(
            process_id="rr:ion->g", kind="recombination", recombination_mechanism="radiative",
            quantity="maxwellian_rate", from_level_id="ArII:T01", to_level_id="ArI:T01",
            unit="m3/s", axis="electron_temperature_eV", grid_eV=(1.0, 4.0),
            values=(1.0e-18, 1.0e-18), source_id="syn-r410",
        ),
    )
    species = (
        KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
        KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
    )
    ds = AtomicKineticDataset(
        schema_version="atomic-kinetics/1", origin="synthetic",
        snapshot=snap, species=species, processes=procs,
    )
    entry = {
        **get_model_entry(load_registry(), "crv12_306state"),
        "state_roles": {
            "low_state_ids": ["ArI:T01", "ArI:T02", "ArI:T07"],
            "explicit_high_state_ids": [],
            "high_superlevel_state_ids": [],
        },
        "temperature_bounds_eV": [1.0, 4.0],
    }
    loaded = LoadedCRResearchModel(entry, ds, "synthetic-unit", 0.0)
    boundary = DCMSBoundarySpec(
        ion_loss_mode="explicit_frequency", ion_wall_loss_s=1.0e4,
    )
    req_iso = CRResearchRequest(
        model_id="crv12_306state", mode="fixed_ne", te_eV=2.0, ne_m3=5e16, total_ar_m3=1e20,
        gas_temperature_K=400.0, los_m=0.05, min_nm=811.35, max_nm=812.15,
        forward=CRForwardOptions(
            policy="physical_voigt_v1", observe=False, transfer="uniform_slab_isolated_v1",
        ),
        boundary=boundary,
    )
    res_iso = run_cr_research_spectrum(req_iso, loaded=loaded)
    assert res_iso.lines is not None and res_iso.forward is not None
    assert res_iso.forward.transfer_summary is not None
    line_rad = res_iso.lines[0].radiance_W_m2_sr
    kl_811 = next(k for k in res_iso.key_lines if k.name == "ArI_811p75")
    assert kl_811.radiance_W_m2_sr == pytest.approx(line_rad, rel=1.0e-12)
    assert res_iso.main_lines[0].radiance_W_m2_sr == pytest.approx(line_rad, rel=1.0e-12)
    assert res_iso.visible_line_radiance_W_m2_sr == pytest.approx(line_rad, rel=1.0e-12)
    assert res_iso.full_line_radiance_W_m2_sr == pytest.approx(line_rad, rel=1.0e-12)
    assert res_iso.full_line_radiance_W_m2_sr == pytest.approx(
        res_iso.forward.transfer_summary["emergent_full_line_radiance_W_m2_sr"], rel=1.0e-12,
    )
    assert line_rad < res_iso.forward.transfer_summary["thin_full_line_radiance_W_m2_sr"]

    req_thin_voigt = req_iso.model_copy(
        update={
            "forward": CRForwardOptions(
                policy="physical_voigt_v1", observe=False, transfer="optically_thin",
            ),
        },
    )
    res_thin_voigt = run_cr_research_spectrum(req_thin_voigt, loaded=loaded)
    assert res_thin_voigt.forward is not None and res_thin_voigt.lines is not None
    assert res_iso.forward.emissivity_basis == "intrinsic"
    assert res_iso.lines[0].emission_W_m3_sr == res_thin_voigt.lines[0].emission_W_m3_sr
    req_grid = req_iso.model_copy(
        update={
            "forward": CRForwardOptions(
                policy="physical_voigt_v1", observe=False, transfer="uniform_slab_grid_v1",
            ),
        },
    )
    res_grid = run_cr_research_spectrum(req_grid, loaded=loaded)
    assert res_grid.forward is not None and res_grid.forward.transfer_summary is not None
    assert res_grid.lines is not None
    gs = res_grid.forward.transfer_summary
    assert gs["discrete_line_fields_transfer"] == "optically_thin"
    assert gs["emergent_window_radiance_W_m2_sr"] < gs["thin_window_radiance_W_m2_sr"]
    assert res_grid.lines[0].radiance_W_m2_sr == res_thin_voigt.lines[0].radiance_W_m2_sr
    assert (
        res_grid.forward.analytic_window_radiance_W_m2_sr
        == res_thin_voigt.forward.analytic_window_radiance_W_m2_sr
    )
    assert res_grid.forward.sampled_window_radiance_W_m2_sr == gs[
        "emergent_window_radiance_W_m2_sr"
    ]
    for slab in (res_iso, res_grid):
        assert slab.forward is not None
        assert slab.theory_wavelength_nm == res_thin_voigt.theory_wavelength_nm
        assert slab.forward.emissivity_W_m3_sr_nm == res_thin_voigt.forward.emissivity_W_m3_sr_nm
        assert (
            slab.forward.species_emissivity_W_m3_sr_nm
            == res_thin_voigt.forward.species_emissivity_W_m3_sr_nm
        )
        assert max(slab.theory_radiance_W_m2_sr_nm) < max(res_thin_voigt.theory_radiance_W_m2_sr_nm)
    gaussian = CRForwardOptions(
        policy="thin_gaussian_v1", observe=False, transfer="uniform_slab_isolated_v1",
    )
    gaussian_req = req_iso.model_copy(update={"forward": gaussian})
    short = run_cr_research_spectrum(gaussian_req, loaded=loaded)
    long = run_cr_research_spectrum(gaussian_req.model_copy(update={"los_m": 0.1}), loaded=loaded)
    assert short.forward is not None and long.forward is not None
    assert long.forward.emissivity_W_m3_sr_nm == short.forward.emissivity_W_m3_sr_nm
    assert max(long.theory_radiance_W_m2_sr_nm) < 2 * max(short.theory_radiance_W_m2_sr_nm)
    assert res_grid.forward.out_of_window_line_radiance_W_m2_sr == pytest.approx(
        res_thin_voigt.forward.out_of_window_line_radiance_W_m2_sr, rel=1.0e-12,
    )
    assert any("discrete line summary fields remain optically thin" in w for w in res_grid.warnings)
    _validate_bound_identity(res_grid)


def test_bi_maxwellian_analytical_blend_bohm_and_validation() -> None:
    src = _synthetic_source()
    levels = (
        AtomicLevel(
            level_id="ArI:T01", species="ArI", display_name="g", energy_eV=0.0,
            degeneracy=1, source_id="syn-r410", configuration="3p6",
        ),
        AtomicLevel(
            level_id="ArII:T01", species="ArII", display_name="ion", energy_eV=15.7596,
            degeneracy=4, source_id="syn-r410", configuration="3p5",
        ),
    )
    snap = AtomicSnapshot(
        schema_version="1.0.0", snapshot_id="syn-bi", sources=(src,),
        levels=levels, transitions=(),
    )
    k_iz_b, k_iz_h = 1.0e-17, 1.0e-14
    alpha_b, alpha_h = 2.0e-18, 5.0e-19
    procs = (
        KineticProcess(
            process_id="iz:1", kind="ionization", quantity="maxwellian_rate",
            from_level_id="ArI:T01", to_level_id="ArII:T01", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(2.0, 4.5), values=(k_iz_b, k_iz_h),
            source_id="syn-r410",
        ),
        KineticProcess(
            process_id="rr:1", kind="recombination", recombination_mechanism="radiative",
            quantity="maxwellian_rate", from_level_id="ArII:T01", to_level_id="ArI:T01",
            unit="m3/s", axis="electron_temperature_eV", grid_eV=(2.0, 4.5),
            values=(alpha_b, alpha_h), source_id="syn-r410",
        ),
    )
    species = (
        KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
        KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
    )
    ds = AtomicKineticDataset(
        schema_version="atomic-kinetics/1", origin="synthetic",
        snapshot=snap, species=species, processes=procs,
    )
    f_h, t_b, t_h, l_eff, ne, total = 0.05, 2.0, 4.5, 0.02, 5.0e16, 1.0e20
    spec = DCMSBoundarySpec(
        ion_loss_mode="bohm_unmagnetized_ref_v1",
        effective_loss_length_m=l_eff,
        sheath_edge_factor=0.5,
        hot_electron_fraction=f_h,
        hot_electron_temperature_eV=t_h,
    )
    solved = solve_atomic_kinetic_dataset_open_boundary(
        ds, te_eV=t_b, ne_m3=ne, total_ar_m3=total, boundary=spec,
    )
    t_eff = 1.0 / ((1.0 - f_h) / t_b + f_h / t_h)
    nu_eff = compute_bohm_ion_wall_loss_s(
        t_eff, effective_loss_length_m=l_eff, sheath_edge_factor=0.5,
    )
    k_bi = (1.0 - f_h) * k_iz_b + f_h * k_iz_h
    a_bi = (1.0 - f_h) * alpha_b + f_h * alpha_h
    expected_ratio = (ne * k_bi) / (ne * a_bi + nu_eff)
    pop = solved["population_m3"]
    assert (pop["ArII:T01"] / pop["ArI:T01"]) == pytest.approx(expected_ratio, rel=1.0e-12)
    bd = solved["boundary_diagnostics"]
    assert bd["hot_electron_fraction"] == pytest.approx(f_h)
    assert bd["hot_electron_temperature_eV"] == pytest.approx(t_h)
    assert bd["effective_bohm_te_eV"] == pytest.approx(t_eff, rel=1.0e-12)
    assert bd["tbr_linear_blend_approx"] is True

    # Default hot_electron_fraction=0.0 omits bi-Maxwellian keys from spec & diagnostics.
    default_spec = DCMSBoundarySpec(
        ion_loss_mode="bohm_unmagnetized_ref_v1", effective_loss_length_m=l_eff,
    )
    assert "hot_electron_fraction" not in default_spec.model_dump()
    assert "hot_electron_temperature_eV" not in default_spec.model_dump()

    # Validation rejections.
    with pytest.raises(ValueError, match="requires hot_electron_temperature_eV"):
        DCMSBoundarySpec(
            ion_loss_mode="none", hot_electron_fraction=0.05,
        )
    with pytest.raises(ValueError, match="requires hot_electron_fraction > 0"):
        DCMSBoundarySpec(
            ion_loss_mode="none", hot_electron_temperature_eV=4.5,
        )
    with pytest.raises(ValueError, match="should be less than 1"):
        DCMSBoundarySpec(
            ion_loss_mode="none", hot_electron_fraction=1.0, hot_electron_temperature_eV=4.5,
        )
    with pytest.raises(ValueError, match="must exceed bulk te_eV"):
        CRResearchRequest(
            model_id="crv12_306state", mode="fixed_ne", te_eV=2.0, ne_m3=ne,
            boundary=DCMSBoundarySpec(
                ion_loss_mode="none", hot_electron_fraction=0.05, hot_electron_temperature_eV=2.0,
            ),
        )
    # Archive McElroy node validation rejects off-node hot_electron_temperature_eV.
    mc_req = CRResearchRequest(
        model_id="crv13_mcelroy45_r494_integrated_research_candidate",
        mode="fixed_ne", te_eV=2.0, ne_m3=ne,
        boundary=DCMSBoundarySpec(
            ion_loss_mode="none", hot_electron_fraction=0.05, hot_electron_temperature_eV=3.1,
        ),
    )
    with pytest.raises(ValueError, match="not a verified McElroy temperature node"):
        _validate_mcelroy_node(mc_req)


def test_archive_compare_results_tolerates_js_integer_float_roundtrip() -> None:
    ds = _synthetic_three_state_trapping_dataset()
    entry = {
        **get_model_entry(load_registry(), "crv12_306state"),
        "state_roles": {
            "low_state_ids": ["ArI:T01", "ArI:T03"],
            "explicit_high_state_ids": [],
            "high_superlevel_state_ids": [],
        },
        "temperature_bounds_eV": [1.0, 4.0],
    }
    loaded = LoadedCRResearchModel(entry, ds, "synthetic-unit", 0.0)
    req = CRResearchRequest(
        model_id="crv12_306state", mode="fixed_ne", te_eV=2.0, ne_m3=5e16, total_ar_m3=1e20,
        gas_temperature_K=400.0, min_nm=700.0, max_nm=710.0,
        forward=CRForwardOptions(policy="thin_gaussian_v1", observe=False),
        boundary=DCMSBoundarySpec(
            ion_loss_mode="bohm_unmagnetized_ref_v1", effective_loss_length_m=0.02,
            metastable_wall_loss_s=1000.0,
        ),
    )
    res_py = run_cr_research_spectrum(req, loaded=loaded)
    assert res_py.boundary_diagnostics is not None
    # Simulate browser V8 JSON.stringify dropping ".0" on 1000.0 and printing
    # numbers in [1, 1e21) as shortest-decimal integers (e.g. 9.95908445955489e+19).
    bd_js = {
        **res_py.boundary_diagnostics,
        "metastable_wall_loss_s": 1000,
        "ion_wall_loss_flux_m3_s": 99590844595548900000,
    }
    res_py_big = res_py.model_copy(
        update={
            "boundary_diagnostics": {
                **res_py.boundary_diagnostics,
                "ion_wall_loss_flux_m3_s": 9.95908445955489e+19,
            },
        },
    )
    res_js = res_py.model_copy(update={"boundary_diagnostics": bd_js})
    assert not compare_results(res_js, res_py_big, replay_archive=True).verified
    ver = compare_results(res_js, res_py_big, browser_submission=True)
    assert ver.verified is True
    assert ver.numerical_matched is True
    # Real numerical or bool changes must still be rejected.
    bd_bad = {**res_py.boundary_diagnostics, "metastable_wall_loss_s": 1001}
    res_bad = res_py.model_copy(update={"boundary_diagnostics": bd_bad})
    assert compare_results(res_bad, res_py, browser_submission=True).verified is False
    bd_bool = {**res_py.boundary_diagnostics, "metastable_wall_loss_s": True}
    res_bool = res_py.model_copy(update={"boundary_diagnostics": bd_bool})
    assert compare_results(res_bool, res_py, browser_submission=True).verified is False
    res_next_int = res_js.model_copy(update={"boundary_diagnostics": {
        **bd_js, "ion_wall_loss_flux_m3_s": bd_js["ion_wall_loss_flux_m3_s"] + 1,
    }})
    assert not compare_results(res_next_int, res_js, browser_submission=True).verified
    assert not compare_results(res_next_int, res_py_big, browser_submission=True).verified
    # Huge JSON ints (>= 1e21) stay exact without OverflowError.
    bd_huge_a = {**res_py.boundary_diagnostics, "metastable_wall_loss_s": 10**400}
    bd_huge_b = {**res_py.boundary_diagnostics, "metastable_wall_loss_s": 10**400 + 1}
    assert compare_results(
        res_py.model_copy(update={"boundary_diagnostics": bd_huge_a}),
        res_py.model_copy(update={"boundary_diagnostics": bd_huge_b}),
        browser_submission=True,
    ).verified is False
