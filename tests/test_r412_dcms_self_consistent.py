"""Deterministic R4.12 unit tests for physics losses, ledger guards, and joint (Te, ne) solver."""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from scipy.constants import Boltzmann, elementary_charge, m_e
from typer.testing import CliRunner

from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess, KineticSpecies
from arspectwin.cli_commands import core
from arspectwin.kinetics.dcms_boundary import (
    DCMSBoundarySpec,
    clear_open_boundary_component_cache,
    prepare_open_boundary_te_bundle,
    solve_atomic_kinetic_dataset_open_boundary,
)
from arspectwin.kinetics.dcms_ledger import dcms_ledger
from arspectwin.kinetics.dcms_physics_models import (
    ARGON_MASS_KG,
    compute_cylinder_bohm_magnetized_loss,
    compute_floating_sheath_wall_energy,
    compute_kramers_free_free_coefficient,
    compute_maxwellian_elastic_loss_coefficient,
    compute_thermal_recombination_capture_eV,
)
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, SourceRecord, Transition
from arspectwin.simulate.cr_research import LoadedCRResearchModel
from arspectwin.simulate.dcms_global import (
    MODEL_ID,
    DCMSGlobalRequest,
    DCMSGlobalResult,
    run_dcms_global,
)
from arspectwin.spectra.broadening import AR_I_IONIZATION_EV
from backend.main import app
from backend.routers import scene_lab_cr_research
from scripts.r412_atomic_refinement import (
    apply_level_and_rate_refinements,
    select_nist_level_candidates,
)


def _source() -> SourceRecord:
    return SourceRecord(
        source_id="synth",
        source_version="1",
        access_date=date(2027, 1, 2),
        source_hash=f"sha256:{'0' * 64}",
        license_status="unknown",
    )


def _two_state_model(
    k_ion_vals: tuple[float, ...],
    alpha_rr_vals: tuple[float, ...],
    grid: tuple[float, ...] = (1.0, 2.0, 4.5),
    *,
    with_mixing: bool = False,
) -> LoadedCRResearchModel:
    g, exc, ion = "ArI:T01", "ArI:T02", "ArII:T01"
    levels = [
        AtomicLevel(
            level_id=g,
            species="ArI",
            display_name="g",
            energy_eV=0.0,
            degeneracy=1,
            source_id="synth",
        ),
        AtomicLevel(
            level_id=ion,
            species="ArII",
            display_name="ion",
            energy_eV=0.0,
            degeneracy=1,
            source_id="synth",
        ),
    ]
    procs = [
        KineticProcess(
            process_id="iz",
            from_level_id=g,
            to_level_id=ion,
            kind="ionization",
            quantity="maxwellian_rate",
            unit="m3/s",
            axis="electron_temperature_eV",
            grid_eV=grid,
            values=k_ion_vals,
            source_id="synth",
        ),
        KineticProcess(
            process_id="rr",
            from_level_id=ion,
            to_level_id=g,
            kind="recombination",
            recombination_mechanism="radiative",
            quantity="maxwellian_rate",
            unit="m3/s",
            axis="electron_temperature_eV",
            grid_eV=grid,
            values=alpha_rr_vals,
            source_id="synth",
        ),
    ]
    if with_mixing:
        levels.append(
            AtomicLevel(
                level_id=exc,
                species="ArI",
                display_name="exc",
                energy_eV=0.0,
                degeneracy=3,
                source_id="synth",
            )
        )
        procs.append(
            KineticProcess(
                process_id="mix_g_exc",
                from_level_id=g,
                to_level_id=exc,
                kind="collisional_mixing",
                quantity="maxwellian_rate",
                unit="m3/s",
                axis="electron_temperature_eV",
                grid_eV=grid,
                values=(1.0e-16,) * len(grid),
                source_id="synth",
            )
        )
    snap = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id=MODEL_ID,
        transitions=(),
        sources=(_source(),),
        levels=tuple(levels),
    )
    ds = AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        snapshot=snap,
        processes=tuple(procs),
        species=(
            KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
            KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
        ),
    )
    return LoadedCRResearchModel(
        {"model_id": MODEL_ID, "dataset_sha256": "a" * 64}, ds, "synth", 0.0
    )


def test_elastic_constant_cross_section_matches_analytic() -> None:
    sigma0 = 5.0e-20
    te = 2.0
    tg_k = 400.0
    tg_eV = tg_k * float(Boltzmann) / float(elementary_charge)
    e_grid = np.geomspace(1.0e-4, 150.0, 200)
    s_grid = np.full_like(e_grid, sigma0)
    res = compute_maxwellian_elastic_loss_coefficient(e_grid, s_grid, te, tg_k)
    v_bar = math.sqrt(8.0 * float(elementary_charge) * te / (math.pi * float(m_e)))
    expected_km = sigma0 * v_bar
    expected_cel = (
        (2.0 * float(m_e) / ARGON_MASS_KG)
        * float(elementary_charge)
        * 2.0
        * (te - tg_eV)
        * expected_km
    )
    assert res.momentum_rate_m3_s == pytest.approx(expected_km, rel=1.0e-3)
    assert res.loss_coefficient_W_m3 == pytest.approx(expected_cel, rel=1.0e-3)
    assert res.tail_fraction_above_emax < 1.0e-10
    assert res.grid_refinement_rel_diff < 1.0e-3

    # Exact thermal equilibrium (Te == Tg) must yield zero net elastic energy transfer
    # for both constant and energy-dependent cross sections.
    eq_const = compute_maxwellian_elastic_loss_coefficient(e_grid, s_grid, tg_eV, tg_k)
    assert eq_const.loss_coefficient_W_m3 == 0.0
    eq_dep = compute_maxwellian_elastic_loss_coefficient(
        e_grid, sigma0 * (1.0 + e_grid), tg_eV, tg_k
    )
    assert eq_dep.loss_coefficient_W_m3 == 0.0


def test_floating_sheath_bimaxwellian_and_cylinder_transport() -> None:
    sh = compute_floating_sheath_wall_energy(2.0)
    assert sh.total_wall_energy_eV / 2.0 == pytest.approx(6.679, abs=0.01)
    assert sh.net_current_relative_residual < 1.0e-12
    assert not sh.space_charge_limited

    sh_lim = compute_floating_sheath_wall_energy(2.0, secondary_yield=0.99)
    assert sh_lim.space_charge_limited
    assert sh_lim.secondary_yield_effective == pytest.approx(sh_lim.secondary_yield_critical)
    assert sh_lim.sheath_potential_eV < sh.sheath_potential_eV

    sh_bi = compute_floating_sheath_wall_energy(
        1.5, hot_electron_fraction=0.05, hot_electron_temperature_eV=4.5
    )
    assert sh_bi.net_current_relative_residual < 1.0e-12
    assert sh_bi.sheath_potential_eV > compute_floating_sheath_wall_energy(1.5).sheath_potential_eV

    ng = 0.55 / (float(Boltzmann) * 400.0)
    c0 = compute_cylinder_bohm_magnetized_loss(
        radius_m=0.05, length_m=0.05, te_eV=2.0, neutral_density_m3=ng, magnetic_field_T=0.0
    )
    cb = compute_cylinder_bohm_magnetized_loss(
        radius_m=0.05, length_m=0.05, te_eV=2.0, neutral_density_m3=ng, magnetic_field_T=0.03
    )
    assert c0.magnetization_factor == 1.0
    assert 0.0 < cb.magnetization_factor < 1.0
    assert cb.nu_wall_s < c0.nu_wall_s
    assert compute_kramers_free_free_coefficient(2.0) == pytest.approx(2.172e-38, rel=1.0e-2)
    assert compute_thermal_recombination_capture_eV(
        2.0, hot_electron_fraction=0.1, hot_electron_temperature_eV=4.5
    ) == pytest.approx(1.5 * 2.25)


def test_ledger_completeness_guard_and_collisional_mixing() -> None:
    model = _two_state_model((2.0e-15,) * 3, (2.0e-15,) * 3, with_mixing=True)
    req = DCMSGlobalRequest.model_validate({
        "schema_version": "dcms-global/2",
        "pressure_Pa": float(Boltzmann) * 400.0 * 1.0e18,
        "gas_temperature_K": 400.0,
        "pressure_eos": "heavy_ideal_gas",
        "los_m": 0.05,
        "transport_reference": "mixing ledger test",
        "boundary": {"ion_loss_mode": "explicit_frequency", "ion_wall_loss_s": 1600.0},
        "electron_power": {
            "volume_m3": 1.0e-3,
            "absorbed_power_W": 1.0,
            "power_tolerance_W": 0.01,
            "elastic_loss_coefficient_W_m3": 0.0,
            "free_free_loss_coefficient_W_m3": 0.0,
            "electron_wall_energy_eV": 4.0,
            "secondary_yield_per_lost_charge": 0.0,
            "secondary_energy_eV": 0.0,
            "rr_captured_energy_eV": 0.0,
            "dr_captured_energy_eV": 0.0,
            "reference": "mixing test",
        },
        "nodes": [{"te_eV": 2.0, "ne_m3": 1.0e17}],
    })
    res = run_dcms_global(req, loaded=model)
    pt = res.points[0]
    assert pt.status == "fixed_density"
    assert pt.ledger_process_groups_complete is True
    assert pt.unaccounted_process_groups == ()
    assert pt.electron_energy_W_m3 is not None
    assert "collisional_mixing" in pt.electron_energy_W_m3
    assert pt.electron_energy_W_m3["collisional_mixing"] == pytest.approx(0.0, abs=1.0e-15)

    # Also verify non-degenerate collisional_mixing energy enters electron budget and
    # unknown process groups fail completeness check.
    ds = model.dataset
    nondeg_levels = tuple(
        lv.model_copy(update={"energy_eV": 1.5}) if lv.level_id == "ArI:T02" else lv
        for lv in ds.snapshot.levels
    )
    nondeg_ds = ds.model_copy(
        update={"snapshot": ds.snapshot.model_copy(update={"levels": nondeg_levels})}
    )
    evals = solve_atomic_kinetic_dataset_open_boundary(
        ds, te_eV=2.0, ne_m3=9e16, total_ar_m3=1e18, boundary=req.boundary
    )["rate_evaluations"]
    ledger = dcms_ledger(
        nondeg_ds,
        populations_m3={"ArI:T01": 9e17, "ArI:T02": 1e16, "ArII:T01": 9e16},
        ne_m3=9e16,
        energy_offsets_eV={0: 0.0, 1: AR_I_IONIZATION_EV},
        evaluations=evals,
        escape_factors={},
        wall_processes=(),
    )
    assert "collisional_mixing" in ledger.process_groups_present
    assert ledger.atomic_energy_W_m3["collisional_mixing"] > 0.0
    assert ledger.ledger_process_groups_complete is True

    bad_proc = ds.processes[0].model_copy(update={"kind": "unexpected_kind"})
    bad_ds = ds.model_copy(update={"processes": (bad_proc, *ds.processes[1:])})
    bad_ledger = dcms_ledger(
        bad_ds,
        populations_m3={"ArI:T01": 9e17, "ArI:T02": 1e16, "ArII:T01": 9e16},
        ne_m3=9e16,
        energy_offsets_eV={0: 0.0, 1: AR_I_IONIZATION_EV},
        evaluations=evals,
        escape_factors={},
        wall_processes=(),
    )
    assert bad_ledger.ledger_process_groups_complete is False
    assert bad_ledger.unaccounted_process_groups == ("unexpected_kind",)


def test_open_boundary_te_bundle_matches_uncached() -> None:
    model = _two_state_model((1.0e-15, 2.0e-15, 5.0e-15), (2.0e-15, 2.0e-15, 1.0e-15))
    boundary = DCMSBoundarySpec(ion_loss_mode="explicit_frequency", ion_wall_loss_s=1600.0)
    bundle = prepare_open_boundary_te_bundle(
        model.dataset,
        te_eV=2.5,
        boundary=boundary,
        temperature_policy="continuous_upsilon_logte_v1",
    )
    uncached = solve_atomic_kinetic_dataset_open_boundary(
        model.dataset,
        te_eV=2.5,
        ne_m3=1.0e17,
        total_ar_m3=1.0e18,
        boundary=boundary,
        temperature_policy="continuous_upsilon_logte_v1",
    )
    cached = solve_atomic_kinetic_dataset_open_boundary(
        model.dataset,
        te_eV=2.5,
        ne_m3=1.0e17,
        total_ar_m3=1.0e18,
        boundary=boundary,
        temperature_policy="continuous_upsilon_logte_v1",
        te_bundle=bundle,
    )
    assert cached["population_m3"] == pytest.approx(uncached["population_m3"], rel=1e-14, abs=0.0)
    assert cached["boundary_diagnostics"] == uncached["boundary_diagnostics"]

    # Verify weakref _COMPONENT_CACHE hit matches a freshly cleared evaluation bitwise.
    clear_open_boundary_component_cache()
    cold_bundle = prepare_open_boundary_te_bundle(
        model.dataset,
        te_eV=2.5,
        boundary=boundary,
        temperature_policy="continuous_upsilon_logte_v1",
    )
    warm_bundle = prepare_open_boundary_te_bundle(
        model.dataset,
        te_eV=2.5,
        boundary=boundary,
        temperature_policy="continuous_upsilon_logte_v1",
    )
    assert warm_bundle.components["m3/s"] is cold_bundle.components["m3/s"]
    cold_sol = solve_atomic_kinetic_dataset_open_boundary(
        model.dataset,
        te_eV=2.5,
        ne_m3=1.0e17,
        total_ar_m3=1.0e18,
        boundary=boundary,
        temperature_policy="continuous_upsilon_logte_v1",
        te_bundle=cold_bundle,
    )
    warm_sol = solve_atomic_kinetic_dataset_open_boundary(
        model.dataset,
        te_eV=2.5,
        ne_m3=1.0e17,
        total_ar_m3=1.0e18,
        boundary=boundary,
        temperature_policy="continuous_upsilon_logte_v1",
        te_bundle=warm_bundle,
    )
    assert warm_sol["population_m3"] == cold_sol["population_m3"]


def test_joint_solver_analytic_closed_no_solution_and_see_source() -> None:
    # Monotonically rising ionization rate with Te creates a unique (Te*, ne*) root.
    model = _two_state_model((1.0e-15, 2.0e-15, 8.0e-15), (2.0e-15, 2.0e-15, 2.0e-15))
    base_req = {
        "schema_version": "dcms-global/2",
        "pressure_Pa": float(Boltzmann) * 400.0 * 1.0e18,
        "gas_temperature_K": 400.0,
        "pressure_eos": "heavy_ideal_gas",
        "los_m": 0.05,
        "transport_reference": "analytic joint test",
        "boundary": {"ion_loss_mode": "explicit_frequency", "ion_wall_loss_s": 1600.0},
        "physics_power": {
            "volume_m3": 1.0e-3,
            "absorbed_power_W": 1.2,
            "power_tolerance_W": 1.0e-4,
            "elastic_model": "explicit",
            "explicit_elastic_loss_coefficient_W_m3": 0.0,
            "free_free_model": "kramers_gaunt_v1",
            "wall_energy_model": "floating_sheath_maxwellian_v1",
            "recombination_capture_model": "thermal_mean_v1",
            "secondary_yield_per_lost_charge": 0.1,
            "secondary_energy_eV": 5.0,
            "secondary_power_source": "external_cathode_sheath",
            "reference": "analytic joint",
        },
        "joint_solve": {
            "te_bracket_eV": [1.5, 4.0],
            "density_bracket_m3": [1.0e15, 1.0e18],
            "te_scan_points": 11,
            "density_scan_points": 21,
        },
    }
    res = run_dcms_global(DCMSGlobalRequest.model_validate(base_req), loaded=model)
    assert res.joint_solve is not None
    assert res.joint_solve.status == "closed"
    sol = res.joint_solve.solutions[0]
    assert sol.charge_relative_residual < 1.0e-6
    assert sol.power_relative_residual < 1.0e-4
    assert sol.electron_energy_W_m3["secondary_heating"] < 0.0

    # included_in_absorbed_power avoids double counting secondary heating.
    inc_req = {
        **base_req,
        "physics_power": {
            **base_req["physics_power"],
            "secondary_power_source": "included_in_absorbed_power",
        },
    }
    res_inc = run_dcms_global(DCMSGlobalRequest.model_validate(inc_req), loaded=model)
    assert res_inc.joint_solve is not None and res_inc.joint_solve.solutions
    assert res_inc.joint_solve.solutions[0].electron_energy_W_m3["secondary_heating"] == 0.0

    # Impossibly high absorbed power returns no_solution.
    no_sol_req = {
        **base_req,
        "physics_power": {**base_req["physics_power"], "absorbed_power_W": 1.0e6},
    }
    res_none = run_dcms_global(DCMSGlobalRequest.model_validate(no_sol_req), loaded=model)
    assert res_none.joint_solve is not None
    assert res_none.joint_solve.status == "no_solution"

    # dcms-global/1 strictly rejects joint_solve and physics_power.
    with pytest.raises(ValueError, match="dcms-global/2"):
        DCMSGlobalRequest.model_validate({**base_req, "schema_version": "dcms-global/1"})


def test_dcms_global_v2_cli_api_parity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from arspectwin.simulate import dcms_global

    model = _two_state_model((1.0e-15, 2.0e-15, 8.0e-15), (2.0e-15, 2.0e-15, 2.0e-15))
    req = DCMSGlobalRequest.model_validate({
        "schema_version": "dcms-global/2",
        "pressure_Pa": float(Boltzmann) * 400.0 * 1.0e18,
        "gas_temperature_K": 400.0,
        "pressure_eos": "heavy_ideal_gas",
        "los_m": 0.05,
        "transport_reference": "cli/api parity",
        "boundary": {"ion_loss_mode": "explicit_frequency", "ion_wall_loss_s": 1600.0},
        "physics_power": {
            "volume_m3": 1.0e-3,
            "absorbed_power_W": 1.0,
            "power_tolerance_W": 1.0e-4,
            "elastic_model": "explicit",
            "explicit_elastic_loss_coefficient_W_m3": 0.0,
            "reference": "parity",
        },
        "joint_solve": {
            "te_bracket_eV": [1.5, 4.0],
            "density_bracket_m3": [1.0e15, 1.0e18],
            "te_scan_points": 9,
            "density_scan_points": 17,
        },
    })
    expected = run_dcms_global(req, loaded=model)
    monkeypatch.setattr(dcms_global, "load_cr_research_model", lambda *a, **k: model)
    monkeypatch.setattr(scene_lab_cr_research, "_load_research_model_or_http", lambda _id: model)
    src = tmp_path / "req.json"
    out = tmp_path / "res.json"
    src.write_text(req.model_dump_json(), encoding="utf-8")
    cli = CliRunner().invoke(core.app, ["dcms-global", str(src), "--out", str(out)])
    assert cli.exit_code == 0, cli.output
    assert DCMSGlobalResult.model_validate_json(out.read_bytes()) == expected
    with TestClient(app) as client:
        resp = client.post(
            "/api/scene-lab/virtual/coupled-cr/dcms-global", json=req.model_dump(mode="json")
        )
    assert resp.status_code == 200, resp.text
    assert DCMSGlobalResult.model_validate(resp.json()) == expected


def test_atomic_refinement_helpers_preserve_detailed_balance_and_wavelengths() -> None:
    anomalies = [
        {
            "state_id": "ArI:S_OK",
            "upper_e1_fingerprint_cosine": 0.999,
            "model_upper_energy_eV": 14.4,
            "nist_raw_rows": [{"Acc": "B+", "Ek(eV)": "14.50"}],
        },
        {
            "state_id": "ArI:S_LOW_COS",
            "upper_e1_fingerprint_cosine": 0.90,
            "model_upper_energy_eV": 14.2,
            "nist_raw_rows": [{"Acc": "B", "Ek(eV)": "14.25"}],
        },
        {
            "state_id": "ArI:S_BAD_ACC",
            "upper_e1_fingerprint_cosine": 0.999,
            "model_upper_energy_eV": 14.3,
            "nist_raw_rows": [{"Acc": "D", "Ek(eV)": "14.35"}],
        },
    ]
    accepted, _ = select_nist_level_candidates(anomalies)
    assert accepted == {"ArI:S_OK": 14.50}

    with pytest.raises(ValueError, match="duplicate NIST Ek"):
        select_nist_level_candidates([
            anomalies[0],
            {**anomalies[0], "state_id": "ArI:S_DUP"},
        ])

    src = _source()
    g, up, ion = "ArI:T01", "ArI:S_OK", "ArII:T01"
    snap = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="parent",
        sources=(src,),
        levels=(
            AtomicLevel(
                level_id=g,
                species="ArI",
                display_name="g",
                energy_eV=0.0,
                degeneracy=1,
                source_id="synth",
            ),
            AtomicLevel(
                level_id=up,
                species="ArI",
                display_name="u",
                energy_eV=14.4,
                degeneracy=3,
                source_id="synth",
            ),
            AtomicLevel(
                level_id=ion,
                species="ArII",
                display_name="i",
                energy_eV=0.0,
                degeneracy=4,
                source_id="synth",
            ),
        ),
        transitions=(
            Transition(
                transition_id="t1",
                upper_level_id=up,
                lower_level_id=g,
                wavelength_nm=86.10,
                wavelength_medium="vacuum",
                einstein_a_s=1.0e7,
                source_id="synth",
            ),
        ),
    )
    ds = AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        snapshot=snap,
        species=(
            KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
            KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
        ),
        processes=(
            KineticProcess(
                process_id="de", from_level_id=up, to_level_id=g, kind="deexcitation",
                quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV",
                grid_eV=(1.0, 2.0), values=(1.0e-15, 1.0e-15), source_id="synth",
            ),
            KineticProcess(
                process_id="ex", from_level_id=g, to_level_id=up, kind="excitation",
                quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV",
                grid_eV=(1.0, 2.0), values=(1.0e-21, 1.0e-18), source_id="synth",
            ),
            KineticProcess(
                process_id="iz", from_level_id=up, to_level_id=ion, kind="ionization",
                quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV",
                grid_eV=(1.0, 2.0), values=(1.0e-14, 1.0e-13), source_id="synth",
            ),
            KineticProcess(
                process_id="tbr", from_level_id=ion, to_level_id=up, kind="recombination",
                recombination_mechanism="three_body", quantity="maxwellian_three_body_rate",
                unit="m6/s", axis="electron_temperature_eV",
                grid_eV=(1.0, 2.0), values=(1.0e-38, 1.0e-39), source_id="synth",
            ),
        ),
    )
    refined, stats = apply_level_and_rate_refinements(
        ds,
        refined_model_id="refined",
        level_energy_updates_eV={up: 14.50},
        transition_a_updates={"t1": (5.0e6, {})},
        source_record=_source().model_copy(update={"source_id": "nist_ref"}),
    )
    assert stats["transitions_a_replaced"] == 1
    assert stats["max_abs_wavelength_gap_error_lt_100um_nm"] < 1.0e-9
    assert stats["max_excitation_detailed_balance_residual"] < 1.0e-14
    assert stats["max_ionization_tbr_detailed_balance_residual"] < 1.0e-13
    assert refined.snapshot.transitions[0].einstein_a_s == 5.0e6


def test_effective_recombination_rejected_in_electron_power_closure() -> None:
    model = _two_state_model((1.0e-15, 2.0e-15, 5.0e-15), (2.0e-15, 2.0e-15, 1.0e-15))
    ds = model.dataset
    eff_procs = tuple(
        p.model_copy(update={"recombination_mechanism": "effective"})
        if p.kind == "recombination"
        else p
        for p in ds.processes
    )
    eff_model = LoadedCRResearchModel(
        model.entry, ds.model_copy(update={"processes": eff_procs}), "synth-eff", 0.0
    )
    req = DCMSGlobalRequest.model_validate({
        "schema_version": "dcms-global/2",
        "pressure_Pa": float(Boltzmann) * 400.0 * 1.0e18,
        "gas_temperature_K": 400.0,
        "pressure_eos": "heavy_ideal_gas",
        "los_m": 0.05,
        "transport_reference": "effective reject test",
        "boundary": {"ion_loss_mode": "explicit_frequency", "ion_wall_loss_s": 1600.0},
        "electron_power": {
            "volume_m3": 1.0e-3,
            "absorbed_power_W": 1.0,
            "power_tolerance_W": 0.01,
            "elastic_loss_coefficient_W_m3": 0.0,
            "free_free_loss_coefficient_W_m3": 0.0,
            "electron_wall_energy_eV": 4.0,
            "secondary_yield_per_lost_charge": 0.0,
            "secondary_energy_eV": 0.0,
            "rr_captured_energy_eV": 0.0,
            "dr_captured_energy_eV": 0.0,
            "reference": "effective reject",
        },
        "nodes": [{"te_eV": 2.0, "ne_m3": 1.0e17}],
    })
    pt = run_dcms_global(req, loaded=eff_model).points[0]
    assert pt.status == "failed"
    assert pt.reason is not None and "effective" in pt.reason


@pytest.mark.parametrize("gamma_in", [0.1, 0.99])
def test_floating_sheath_flux_uses_clamped_secondary_yield(gamma_in: float) -> None:
    model = _two_state_model((1.0e-15, 2.0e-15, 5.0e-15), (2.0e-15, 2.0e-15, 1.0e-15))
    sh = compute_floating_sheath_wall_energy(2.0, secondary_yield=gamma_in)
    req = DCMSGlobalRequest.model_validate({
        "schema_version": "dcms-global/2",
        "pressure_Pa": float(Boltzmann) * 400.0 * 1.0e18,
        "gas_temperature_K": 400.0,
        "pressure_eos": "heavy_ideal_gas",
        "los_m": 0.05,
        "transport_reference": "floating wall flux test",
        "boundary": {"ion_loss_mode": "explicit_frequency", "ion_wall_loss_s": 1600.0},
        "physics_power": {
            "volume_m3": 1.0e-3,
            "absorbed_power_W": 1.0,
            "power_tolerance_W": 0.01,
            "elastic_model": "explicit",
            "explicit_elastic_loss_coefficient_W_m3": 0.0,
            "free_free_model": "kramers_gaunt_v1",
            "wall_energy_model": "floating_sheath_maxwellian_v1",
            "recombination_capture_model": "thermal_mean_v1",
            "secondary_yield_per_lost_charge": gamma_in,
            "secondary_energy_eV": 0.0,
            "reference": "floating wall flux",
        },
        "nodes": [{"te_eV": 2.0, "ne_m3": 1.0e17}],
    })
    pt = run_dcms_global(req, loaded=model).points[0]
    assert pt.status == "fixed_density"
    assert pt.electron_particle_relative_residual is not None
    assert pt.electron_particle_relative_residual < 1.0e-12
    assert pt.ion_charge_flux_m3_s is not None
    assert pt.electron_energy_W_m3 is not None
    wall_charge = -pt.ion_charge_flux_m3_s["dcms_wall_ion_recycling"]
    expected_wall = (
        (wall_charge / (1.0 - sh.secondary_yield_effective))
        * sh.total_wall_energy_eV
        * float(elementary_charge)
    )
    assert pt.electron_energy_W_m3["electron_wall"] == pytest.approx(expected_wall, rel=1.0e-12)
    assert pt.electron_energy_W_m3["secondary_heating"] == 0.0
    assert not math.copysign(1.0, pt.electron_energy_W_m3["secondary_heating"]) < 0.0


def test_http_dcms_global_forbids_custom_puech_paths() -> None:
    payload = {
        "schema_version": "dcms-global/2",
        "pressure_Pa": 0.55,
        "gas_temperature_K": 400.0,
        "pressure_eos": "heavy_ideal_gas",
        "los_m": 0.05,
        "transport_reference": "path guard test",
        "boundary": {"ion_loss_mode": "explicit_frequency", "ion_wall_loss_s": 1600.0},
        "physics_power": {
            "volume_m3": 1.0e-3,
            "absorbed_power_W": 1.0,
            "power_tolerance_W": 0.01,
            "elastic_model": "lxcat_puech_local_v1",
            "puech_raw_path": "C:/Windows/win.ini",
            "reference": "path guard",
        },
        "nodes": [{"te_eV": 2.0, "ne_m3": 1.0e17}],
    }
    with TestClient(app) as client:
        resp = client.post("/api/scene-lab/virtual/coupled-cr/dcms-global", json=payload)
        assert resp.status_code == 422, resp.text
        assert "puech_manifest_path" in resp.text

        payload_m = {
            **payload,
            "physics_power": {
                **payload["physics_power"],
                "puech_raw_path": None,
                "puech_manifest_path": "data/manifests/other.yaml",
            },
        }
        resp_m = client.post("/api/scene-lab/virtual/coupled-cr/dcms-global", json=payload_m)
        assert resp_m.status_code == 422, resp_m.text
