# ruff: noqa: E501
"""R4.13 Forward Core Convergence: specified-state internal CR, charge balance,
species-separated three-layer outputs, single-state consistency, CLI/API/archive parity.
"""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.cli import app as cli_app
from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance
from arspectwin.kinetics.dcms_boundary import DCMSBoundarySpec
from arspectwin.kinetics.specified_species_solver import (
    solve_atomic_kinetic_dataset_specified_species,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.cr_research import (
    NON_QUASINEUTRAL_COUPLED_CR_WARNING_PREFIX,
    CRForwardOptions,
    CRResearchRequest,
    LoadedCRResearchModel,
    PrecomputedCRState,
    cr_spectrum_identities,
    list_cr_research_models,
    run_cr_research_spectrum,
)
from arspectwin.simulate.dcms_global import (
    DCMSGlobalNode,
    DCMSGlobalRequest,
    DCMSPhysicsPowerSpec,
    run_dcms_global,
)
from backend.cr_research_archive import CrResearchArchiveService, compare_results
from backend.main import app as fastapi_app
from backend.routers import scene_lab_deps

MODEL_ID = "syn_r413_ar12"


def _synthetic_two_species_dataset() -> AtomicKineticDataset:
    src = SourceRecord(
        source_id="r413-syn",
        source_version="1.0",
        access_date=date(2027, 1, 2),
        source_hash=f"sha256:{'1' * 64}",
        license_status="unknown",
    )
    levels = (
        AtomicLevel(level_id="ArI:T01", species="ArI", display_name="g", energy_eV=0.0, degeneracy=1, source_id="r413-syn"),
        AtomicLevel(level_id="ArI:T02", species="ArI", display_name="4s_meta", energy_eV=11.55, degeneracy=5, source_id="r413-syn"),
        AtomicLevel(level_id="ArI:T03", species="ArI", display_name="4s_res", energy_eV=11.62, degeneracy=3, source_id="r413-syn"),
        AtomicLevel(level_id="ArI:T07", species="ArI", display_name="4p", energy_eV=13.08, degeneracy=5, source_id="r413-syn"),
        AtomicLevel(level_id="ArII:T01", species="ArII", display_name="ion_g", energy_eV=0.0, degeneracy=4, source_id="r413-syn"),
        AtomicLevel(level_id="ArII:T08", species="ArII", display_name="ion_4s", energy_eV=16.64, degeneracy=6, source_id="r413-syn"),
        AtomicLevel(level_id="ArII:T24", species="ArII", display_name="ion_4p", energy_eV=19.22, degeneracy=4, source_id="r413-syn"),
    )
    transitions = (
        Transition(
            transition_id="rad:ArI:T03->ArI:T01", upper_level_id="ArI:T03", lower_level_id="ArI:T01",
            wavelength_nm=106.70, wavelength_medium=WavelengthMedium.VACUUM, einstein_a_s=1.2e8, source_id="r413-syn",
        ),
        Transition(
            transition_id="rad:ArI:T07->ArI:T02", upper_level_id="ArI:T07", lower_level_id="ArI:T02",
            wavelength_nm=811.75, wavelength_medium=WavelengthMedium.VACUUM, einstein_a_s=3.3e7, source_id="r413-syn",
        ),
        Transition(
            transition_id="rad:ArII:T24->ArII:T08", upper_level_id="ArII:T24", lower_level_id="ArII:T08",
            wavelength_nm=480.74, wavelength_medium=WavelengthMedium.VACUUM, einstein_a_s=7.8e7, source_id="r413-syn",
        ),
        Transition(
            transition_id="rad:ArII:T08->ArII:T01", upper_level_id="ArII:T08", lower_level_id="ArII:T01",
            wavelength_nm=74.50, wavelength_medium=WavelengthMedium.VACUUM, einstein_a_s=2.0e8, source_id="r413-syn",
        ),
    )
    snap = AtomicSnapshot(
        schema_version="1.0.0", snapshot_id=MODEL_ID, sources=(src,), levels=levels, transitions=transitions,
    )
    grid = (1.0, 2.0, 3.0, 4.5)
    procs = (
        KineticProcess(
            process_id="exc:ArI:g->m", kind="excitation", quantity="maxwellian_rate",
            from_level_id="ArI:T01", to_level_id="ArI:T02", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(1e-18, 2e-16, 1e-15, 4e-15), source_id="r413-syn",
        ),
        KineticProcess(
            process_id="deexc:ArI:m->g", kind="deexcitation", quantity="maxwellian_rate",
            from_level_id="ArI:T02", to_level_id="ArI:T01", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(5e-14, 4e-14, 3e-14, 2e-14), source_id="r413-syn",
        ),
        KineticProcess(
            process_id="exc:ArI:g->r", kind="excitation", quantity="maxwellian_rate",
            from_level_id="ArI:T01", to_level_id="ArI:T03", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(8e-19, 1.5e-16, 8e-16, 3e-15), source_id="r413-syn",
        ),
        KineticProcess(
            process_id="deexc:ArI:r->g", kind="deexcitation", quantity="maxwellian_rate",
            from_level_id="ArI:T03", to_level_id="ArI:T01", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(4e-14, 3e-14, 2.5e-14, 2e-14), source_id="r413-syn",
        ),
        KineticProcess(
            process_id="exc:ArI:m->4p", kind="excitation", quantity="maxwellian_rate",
            from_level_id="ArI:T02", to_level_id="ArI:T07", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(2e-13, 4e-13, 5e-13, 6e-13), source_id="r413-syn",
        ),
        KineticProcess(
            process_id="deexc:ArI:4p->m", kind="deexcitation", quantity="maxwellian_rate",
            from_level_id="ArI:T07", to_level_id="ArI:T02", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(5e-13, 4e-13, 3.5e-13, 3e-13), source_id="r413-syn",
        ),
        KineticProcess(
            process_id="exc:ArII:g->4s", kind="excitation", quantity="maxwellian_rate",
            from_level_id="ArII:T01", to_level_id="ArII:T08", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(1e-19, 1e-16, 1e-15, 5e-15), source_id="r413-syn",
        ),
        KineticProcess(
            process_id="exc:ArII:4s->4p", kind="excitation", quantity="maxwellian_rate",
            from_level_id="ArII:T08", to_level_id="ArII:T24", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(1e-13, 2e-13, 3e-13, 4e-13), source_id="r413-syn",
        ),
        KineticProcess(
            process_id="iz:ArI:g->ArII:g", kind="ionization", quantity="maxwellian_rate",
            from_level_id="ArI:T01", to_level_id="ArII:T01", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(1e-19, 1e-16, 1e-15, 5e-15), source_id="r413-syn",
        ),
        KineticProcess(
            process_id="iz:ArI:m->ArII:g", kind="ionization", quantity="maxwellian_rate",
            from_level_id="ArI:T02", to_level_id="ArII:T01", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(1e-14, 5e-14, 1e-13, 2e-13), source_id="r413-syn",
        ),
        KineticProcess(
            process_id="rr:ArII:g->ArI:g", kind="recombination", quantity="maxwellian_rate",
            recombination_mechanism="radiative",
            from_level_id="ArII:T01", to_level_id="ArI:T01", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(1e-19, 8e-20, 6e-20, 4e-20), source_id="r413-syn",
        ),
        KineticProcess(
            process_id="tbr:ArII:g->ArI:g", kind="recombination", quantity="maxwellian_three_body_rate",
            recombination_mechanism="three_body",
            from_level_id="ArII:T01", to_level_id="ArI:T01", unit="m6/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(1e-39, 5e-40, 3e-40, 2e-40), source_id="r413-syn",
        ),
    )
    species = (
        KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
        KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
    )
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        snapshot=snap,
        species=species,
        processes=procs,
    )


def _synthetic_loaded_model() -> LoadedCRResearchModel:
    ds = _synthetic_two_species_dataset()
    content = ds.model_dump_json().encode("utf-8")
    import hashlib

    sha = hashlib.sha256(content).hexdigest()
    entry = {
        "model_id": MODEL_ID,
        "version_label": "R4.13 synthetic Ar I/II",
        "role": "explicit_research_candidate",
        "dataset_sha256": sha,
        "state_roles": {
            "low_state_ids": ["ArI:T01", "ArI:T02", "ArI:T03", "ArI:T07"],
            "explicit_high_state_ids": [],
            "high_superlevel_state_ids": [],
        },
        "supported_modes": ["fixed_ne", "quasineutral"],
        "temperature_bounds_eV": [1.0, 4.5],
        "model_scope": "full_coupled_cr",
    }
    return LoadedCRResearchModel(entry=entry, dataset=ds, resolution_mode="synthetic", load_s=0.0)


def test_specified_species_solver_decouples_cross_charge_and_conserves_blocks() -> None:
    ds = _synthetic_two_species_dataset()
    solved = solve_atomic_kinetic_dataset_specified_species(
        ds,
        te_eV=2.0,
        ne_m3=5e16,
        species_densities_m3={"ArI": 9.95e19, "ArII": 4.0e16},
    )
    assert solved["mode"] == "specified_state"
    require_solution_acceptance(solved["solution_acceptance"], mode="specified_state")
    diag = solved["specified_state_diagnostics"]
    assert diag["excluded_cross_charge_process_count"] == 4
    assert diag["excluded_cross_charge_kinds"] == {"ionization": 2, "recombination": 2}
    assert diag["per_species_density_relative_error"]["ArI"] <= 1e-12
    assert diag["per_species_density_relative_error"]["ArII"] <= 1e-12
    assert diag["per_species_matrix_normalized_residual"]["ArI"] <= 1e-10
    assert diag["per_species_matrix_normalized_residual"]["ArII"] <= 1e-10
    assert diag["charge_balance_ratio_ni_over_ne"] == pytest.approx(0.8, rel=1e-12)
    assert diag["charge_neutrality_relative_error"] == pytest.approx(0.2, rel=1e-12)

    pop = solved["population_m3"]
    ar1_sum = sum(pop[k] for k in pop if k.startswith("ArI:"))
    ar2_sum = sum(pop[k] for k in pop if k.startswith("ArII:"))
    assert ar1_sum == pytest.approx(9.95e19, rel=1e-12)
    assert ar2_sum == pytest.approx(4.0e16, rel=1e-12)

    # Pure Ar I and pure Ar II modes produce zero population on the absent species.
    pure_ar1 = solve_atomic_kinetic_dataset_specified_species(
        ds, te_eV=2.0, ne_m3=5e16, species_densities_m3={"ArI": 1e19},
    )
    assert sum(pure_ar1["population_m3"][k] for k in pop if k.startswith("ArII:")) == 0.0
    assert pure_ar1["specified_state_diagnostics"]["zero_density_species"] == ["ArII"]

    pure_ar2 = solve_atomic_kinetic_dataset_specified_species(
        ds, te_eV=3.0, ne_m3=5e16, species_densities_m3={"ArII": 5e16},
    )
    assert sum(pure_ar2["population_m3"][k] for k in pop if k.startswith("ArI:")) == 0.0
    assert pure_ar2["specified_state_diagnostics"]["zero_density_species"] == ["ArI"]

    # Negative guards.
    with pytest.raises(ValueError, match="forbids cross-charge ion wall recycling"):
        solve_atomic_kinetic_dataset_specified_species(
            ds,
            te_eV=2.0,
            ne_m3=5e16,
            species_densities_m3={"ArI": 1e19},
            boundary=DCMSBoundarySpec(ion_loss_mode="bohm_unmagnetized_ref_v1", effective_loss_length_m=0.02),
        )
    with pytest.raises(ValueError, match="must be > 0"):
        solve_atomic_kinetic_dataset_specified_species(
            ds, te_eV=2.0, ne_m3=5e16, species_densities_m3={"ArI": 0.0, "ArII": 0.0},
        )
    with pytest.raises(ValueError, match="unknown species"):
        solve_atomic_kinetic_dataset_specified_species(
            ds, te_eV=2.0, ne_m3=5e16, species_densities_m3={"ArIV": 1e15},  # type: ignore[arg-type]
        )


def test_specified_state_supports_internal_trapping_and_bimaxwellian() -> None:
    loaded = _synthetic_loaded_model()
    req_base = CRResearchRequest(
        model_id=MODEL_ID,
        mode="specified_state",
        te_eV=2.0,
        ne_m3=5e16,
        species_densities_m3={"ArI": 9.95e19, "ArII": 5.0e16},
        gas_temperature_K=400.0,
        min_nm=400.0,
        max_nm=850.0,
        forward=CRForwardOptions(policy="thin_gaussian_v1", observe=True),
    )
    req_trap = req_base.model_copy(
        update={
            "boundary": DCMSBoundarySpec(
                ion_loss_mode="none",
                metastable_wall_loss_s=1000.0,
                escape_factor_mode="voigt_slab_self_consistent_v1",
                hot_electron_fraction=0.05,
                hot_electron_temperature_eV=4.5,
            )
        }
    )
    r_base = run_cr_research_spectrum(req_base, loaded=loaded)
    r_trap = run_cr_research_spectrum(req_trap, loaded=loaded)
    assert r_base.applicability_status == "SPECIFIED_STATE_INTERNAL_CR_FORWARD"
    assert r_trap.boundary_diagnostics is not None
    assert r_trap.boundary_diagnostics["trapping_converged"] is True
    assert r_trap.boundary_diagnostics["effective_beta_1s4"] < 1.0
    assert r_trap.boundary_diagnostics["hot_electron_fraction"] == 0.05
    assert r_trap.charge_balance is not None and r_trap.charge_balance.quasineutral_satisfied is True
    assert r_trap.state_constraint is not None and r_trap.state_constraint.species_totals_externally_fixed is True
    assert r_trap.state_constraint.cross_charge_processes_active is False
    assert r_trap.state_constraint.excluded_cross_charge_process_count == 4
    assert r_base.condition_identity != r_trap.condition_identity
    assert cr_spectrum_identities(req_base, loaded.entry["dataset_sha256"])[0] != cr_spectrum_identities(
        req_trap, loaded.entry["dataset_sha256"]
    )[0]

    # Omitted zero-density species (ArIII) yields identical condition and observation identities.
    req_with_zero_ar3 = req_base.model_copy(
        update={"species_densities_m3": {"ArI": 9.95e19, "ArII": 5.0e16, "ArIII": 0.0}}
    )
    r_with_zero_ar3 = run_cr_research_spectrum(req_with_zero_ar3, loaded=loaded)
    assert r_with_zero_ar3.condition_identity == r_base.condition_identity
    assert r_with_zero_ar3.observation_identity == r_base.observation_identity

    # Request validation rejects conflicting pressure and ion wall loss.
    with pytest.raises(ValueError, match="forbids pressure_Pa"):
        CRResearchRequest(
            model_id=MODEL_ID,
            mode="specified_state",
            te_eV=2.0,
            ne_m3=5e16,
            species_densities_m3={"ArI": 1e19},
            gas_temperature_K=400.0,
            pressure_Pa=0.55,
        )
    with pytest.raises(ValueError, match="requires mode='specified_state'"):
        CRResearchRequest(
            model_id=MODEL_ID,
            mode="fixed_ne",
            te_eV=2.0,
            ne_m3=5e16,
            species_densities_m3={"ArI": 1e19},
        )
    with pytest.raises(ValueError, match="forbids cross-charge ion wall recycling"):
        CRResearchRequest(
            model_id=MODEL_ID,
            mode="specified_state",
            te_eV=2.0,
            ne_m3=5e16,
            species_densities_m3={"ArI": 1e19},
            boundary=DCMSBoundarySpec(ion_loss_mode="explicit_frequency", ion_wall_loss_s=100.0),
        )


def test_coupled_cr_reports_charge_balance_and_warns_non_quasineutral() -> None:
    loaded = _synthetic_loaded_model()
    req_fixed = CRResearchRequest(
        model_id=MODEL_ID,
        mode="fixed_ne",
        te_eV=2.0,
        ne_m3=5e16,
        total_ar_m3=1e18,
        min_nm=400.0,
        max_nm=850.0,
        forward=CRForwardOptions(observe=True),
    )
    res_fixed = run_cr_research_spectrum(req_fixed, loaded=loaded)
    assert res_fixed.solver_acceptance["charge_neutrality_ok"] is None
    assert res_fixed.charge_balance is not None
    assert res_fixed.charge_balance.forward_regime == "coupled_cr_closed"
    assert res_fixed.charge_balance.status == "non_quasineutral_coupled_cr"
    assert res_fixed.charge_balance.quasineutral_satisfied is False
    assert any(w.startswith(NON_QUASINEUTRAL_COUPLED_CR_WARNING_PREFIX) for w in res_fixed.warnings)
    assert res_fixed.state_constraint is not None
    assert res_fixed.state_constraint.species_totals_externally_fixed is False
    assert res_fixed.state_constraint.cross_charge_processes_active is True

    req_qn = CRResearchRequest(
        model_id=MODEL_ID,
        mode="quasineutral",
        te_eV=2.0,
        total_ar_m3=1e18,
        min_nm=400.0,
        max_nm=850.0,
        forward=CRForwardOptions(observe=True),
    )
    res_qn = run_cr_research_spectrum(req_qn, loaded=loaded)
    assert res_qn.solver_acceptance["charge_neutrality_ok"] is True
    assert res_qn.charge_balance is not None
    assert res_qn.charge_balance.status == "quasineutral_solved"
    assert res_qn.charge_balance.quasineutral_satisfied is True
    assert res_qn.charge_balance.charge_neutrality_relative_error <= 1e-6
    assert not any(w.startswith(NON_QUASINEUTRAL_COUPLED_CR_WARNING_PREFIX) for w in res_qn.warnings)


@pytest.mark.parametrize(
    ("policy", "transfer", "min_nm", "max_nm"),
    [
        ("thin_gaussian_v1", None, 400.0, 850.0),
        ("thin_gaussian_v1", "uniform_slab_isolated_v1", 400.0, 850.0),
        ("physical_voigt_v1", "optically_thin", 479.0, 482.0),
        ("physical_voigt_v1", "uniform_slab_isolated_v1", 479.0, 482.0),
        ("physical_voigt_v1", "uniform_slab_grid_v1", 479.0, 482.0),
    ],
)
def test_three_layer_species_additivity_and_quantity_semantics(
    policy: str, transfer: str | None, min_nm: float, max_nm: float,
) -> None:
    loaded = _synthetic_loaded_model()
    req = CRResearchRequest(
        model_id=MODEL_ID,
        mode="specified_state",
        te_eV=2.5,
        ne_m3=5e16,
        species_densities_m3={"ArI": 9.95e19, "ArII": 5.0e16},
        gas_temperature_K=400.0,
        los_m=0.05,
        min_nm=min_nm,
        max_nm=max_nm,
        gaussian_sigma_nm=0.2,
        instrument_fwhm_nm=0.2,
        pixel_count=64,
        forward=CRForwardOptions(policy=policy, observe=True, transfer=transfer),  # type: ignore[arg-type]
    )
    res = run_cr_research_spectrum(req, loaded=loaded)
    assert res.forward is not None
    fwd = res.forward
    assert fwd.emissivity_W_m3_sr_nm is not None
    assert fwd.species_emissivity_W_m3_sr_nm is not None
    assert fwd.species_instrument_expected_counts is not None
    assert fwd.quantity_semantics is not None
    assert fwd.species_summary is not None

    em_sum = sum(np.asarray(v) for v in fwd.species_emissivity_W_m3_sr_nm.values())
    rad_sum = sum(np.asarray(v) for v in fwd.species_radiance_W_m2_sr_nm.values())
    cnt_sum = sum(np.asarray(v) for v in fwd.species_instrument_expected_counts.values())
    np.testing.assert_allclose(em_sum, np.asarray(fwd.emissivity_W_m3_sr_nm), rtol=1e-12, atol=1e-30)
    np.testing.assert_allclose(rad_sum, np.asarray(res.theory_radiance_W_m2_sr_nm), rtol=1e-12, atol=1e-30)
    np.testing.assert_allclose(cnt_sum, np.asarray(res.instrument_expected_counts), rtol=1e-12, atol=1e-30)

    expected_transfer = transfer if transfer in ("uniform_slab_isolated_v1", "uniform_slab_grid_v1") else "optically_thin"
    assert fwd.quantity_semantics.emergent_radiance_transfer == expected_transfer
    assert fwd.quantity_semantics.instrument_observed_computed is True
    assert fwd.quantity_semantics.discrete_line_radiance_basis == (
        "emergent_isolated_line" if transfer == "uniform_slab_isolated_v1" else "optically_thin"
    )
    assert fwd.quantity_semantics.available_species == ["ArI", "ArII"]

    # Intrinsic emissivity is invariant to line-of-sight length L.
    res_l2 = run_cr_research_spectrum(req.model_copy(update={"los_m": 0.02}), loaded=loaded)
    assert res_l2.forward is not None and res_l2.forward.emissivity_W_m3_sr_nm is not None
    np.testing.assert_allclose(
        np.asarray(res_l2.forward.emissivity_W_m3_sr_nm),
        np.asarray(fwd.emissivity_W_m3_sr_nm),
        rtol=1e-12,
        atol=1e-30,
    )


def test_dcms_global_single_state_handoff_matches_classical_collisional_ledger() -> None:
    loaded = _synthetic_loaded_model()
    req = DCMSGlobalRequest(
        schema_version="dcms-global/2",
        model_id=MODEL_ID,
        pressure_Pa=0.55,
        gas_temperature_K=400.0,
        pressure_eos="heavy_ideal_gas",
        boundary=DCMSBoundarySpec(
            ion_loss_mode="cylinder_bohm_magnetized_v1",
            chamber_radius_m=0.05,
            chamber_length_m=0.10,
            magnetic_field_T=0.03,
            cross_field_transport_model="classical_collisional_v1",
            escape_factor_mode="none",
        ),
        transport_reference="synthetic R4.13 single-state consistency test",
        physics_power=DCMSPhysicsPowerSpec(
            volume_m3=1e-3,
            absorbed_power_W=1.0,
            power_tolerance_W=0.05,
            elastic_model="tabulated_cross_section",
            elastic_energy_eV=(0.0, 2.0, 10.0),
            elastic_sigma_m2=(1e-20, 5e-20, 1e-19),
            reference="synthetic tabulated elastic cross-section",
        ),
        temperature_policy="continuous_upsilon_logte_v1",
        nodes=(DCMSGlobalNode(te_eV=2.0, ne_m3=5e16),),
        min_nm=400.0,
        max_nm=850.0,
        los_m=0.05,
        spectrum="uniform_slab_isolated_v1",
    )
    global_res = run_dcms_global(req, loaded=loaded)
    pt = global_res.points[0]
    assert pt.status == "fixed_density"
    assert pt.spectrum is not None
    assert pt.species_density_m3 is not None
    assert pt.spectrum.state_constraint is not None
    spec_densities = pt.spectrum.state_constraint.species_densities_m3
    for sp, val in pt.species_density_m3.items():
        assert math.isclose(spec_densities.get(sp, 0.0), val, rel_tol=1e-15, abs_tol=0.0)
    assert pt.spectrum.boundary_diagnostics is not None
    assert pt.spectrum.boundary_diagnostics["cross_field_transport_model"] == "classical_collisional_v1"
    # Verify classical collisional handoff differs from uncoupled Bohm fallback solve.
    bohm_req = req.model_copy(
        update={
            "boundary": req.boundary.model_copy(
                update={"cross_field_transport_model": "bohm_diffusion_v1"}
            )
        }
    )
    bohm_pt = run_dcms_global(bohm_req, loaded=loaded).points[0]
    assert bohm_pt.spectrum is not None and bohm_pt.spectrum.boundary_diagnostics is not None
    assert (
        bohm_pt.spectrum.boundary_diagnostics["ion_wall_loss_ar2_s"]
        != pt.spectrum.boundary_diagnostics["ion_wall_loss_ar2_s"]
    )

    # Mismatched precomputed state is strictly rejected.
    wrong_pre = PrecomputedCRState(
        dataset_sha256="0" * 64,
        mode="fixed_ne",
        te_eV=2.0,
        ne_m3=5e16,
        total_ar_m3=1e18,
        temperature_policy="frozen_default",
        boundary_json=None,
        solved={},
    )
    with pytest.raises(ValueError, match="precomputed_state does not match"):
        run_cr_research_spectrum(
            CRResearchRequest(model_id=MODEL_ID, mode="fixed_ne", te_eV=2.0, ne_m3=5e16),
            loaded=loaded,
            precomputed_state=wrong_pre,
        )


def test_cli_api_archive_parity_and_pre_r413_replay_compat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    loaded = _synthetic_loaded_model()
    ds_file = tmp_path / "syn.json"
    ds_file.write_text(loaded.dataset.model_dump_json(), encoding="utf-8")
    reg = {
        "schema_version": "cr-model-registry/1",
        "models": [
            {
                **loaded.entry,
                "dataset_path": ds_file.as_posix(),
            }
        ],
    }
    reg_file = tmp_path / "registry.json"
    reg_file.write_text(json.dumps(reg), encoding="utf-8")

    from arspectwin.simulate import cr_model_registry

    monkeypatch.setattr(cr_model_registry, "DEFAULT_REGISTRY_PATH", reg_file)
    catalog = list_cr_research_models(registry_path=reg_file)
    assert catalog.models[0].supports_specified_state is True

    # CLI specified_state run.
    out_cli = tmp_path / "cli_spec.json"
    runner = CliRunner()
    cli_res = runner.invoke(
        cli_app,
        [
            "cr-research",
            "--model-id", MODEL_ID,
            "--mode", "specified_state",
            "--te", "2.0",
            "--ne", "5e16",
            "--n-ar1", "9.95e19",
            "--n-ar2", "5e16",
            "--min-nm", "400",
            "--max-nm", "850",
            "--pixel-count", "64",
            "--observe",
            "--out", str(out_cli),
        ],
    )
    assert cli_res.exit_code == 0, cli_res.stdout + cli_res.stderr
    cli_payload = json.loads(out_cli.read_text(encoding="utf-8"))

    # REST API + archive save/verify parity.
    archive_svc = CrResearchArchiveService(tmp_path / "runs")
    monkeypatch.setattr(scene_lab_deps, "get_load_cr_research_model", lambda model_id: loaded)
    monkeypatch.setattr(scene_lab_deps, "get_cr_research_archive_service", lambda: archive_svc)
    client = TestClient(fastapi_app)
    api_req: dict[str, Any] = {
        "model_id": MODEL_ID,
        "mode": "specified_state",
        "te_eV": 2.0,
        "ne_m3": 5e16,
        "total_ar_m3": 9.955e19,
        "species_densities_m3": {"ArI": 9.95e19, "ArII": 5e16},
        "min_nm": 400.0,
        "max_nm": 850.0,
        "pixel_count": 64,
        "forward": {"policy": "thin_gaussian_v1", "observe": True},
    }
    resp = client.post("/api/scene-lab/virtual/coupled-cr/research", json=api_req)
    assert resp.status_code == 200, resp.text
    api_payload = resp.json()
    assert api_payload["observation_identity"] == cli_payload["observation_identity"]
    assert api_payload["condition_identity"] == cli_payload["condition_identity"]
    assert api_payload["theory_radiance_W_m2_sr_nm"] == pytest.approx(cli_payload["theory_radiance_W_m2_sr_nm"], rel=1e-13)
    assert api_payload["instrument_expected_counts"] == pytest.approx(cli_payload["instrument_expected_counts"], rel=1e-13)

    save_resp = client.post("/api/scene-lab/virtual/coupled-cr/research/runs", json={"result": api_payload})
    assert save_resp.status_code == 200, save_resp.text
    run_id = save_resp.json()["run_id"]
    verify_resp = client.post(f"/api/scene-lab/virtual/coupled-cr/research/runs/{run_id}/verify")
    assert verify_resp.status_code == 200, verify_resp.text
    assert verify_resp.json()["verified"] is True

    # Pre-R4.13 replay compatibility (legacy fixed_ne archive without charge_balance/state_constraint/new forward fields/new warning).
    req_legacy = CRResearchRequest(
        model_id=MODEL_ID,
        mode="fixed_ne",
        te_eV=2.0,
        ne_m3=5e16,
        total_ar_m3=1e18,
        min_nm=400.0,
        max_nm=850.0,
        pixel_count=64,
        forward=CRForwardOptions(observe=True),
    )
    recomputed = run_cr_research_spectrum(req_legacy, loaded=loaded)
    assert recomputed.forward is not None
    legacy_forward = recomputed.forward.model_dump(mode="json")
    for k in ("species_instrument_expected_counts", "species_summary", "quantity_semantics"):
        legacy_forward.pop(k, None)
    legacy_dict = recomputed.model_dump(mode="json")
    for k in ("charge_balance", "state_constraint"):
        legacy_dict.pop(k, None)
    legacy_dict["forward"] = legacy_forward
    legacy_dict["warnings"] = [
        w for w in legacy_dict["warnings"] if not w.startswith(NON_QUASINEUTRAL_COUPLED_CR_WARNING_PREFIX)
    ]
    from arspectwin.simulate.cr_research import CRResearchResult

    archived_old = CRResearchResult.model_validate(legacy_dict)
    cmp_replay = compare_results(archived_old, recomputed, replay_archive=True)
    assert cmp_replay.verified is True
    assert cmp_replay.quality_matched is True
    assert cmp_replay.numerical_matched is True
    # Without replay_archive, strict comparison still flags the missing fields.
    cmp_strict = compare_results(archived_old, recomputed, replay_archive=False)
    assert cmp_strict.verified is False

    # Tampering negative 1: R4.13+ fixed_ne archive (has charge_balance/state_constraint)
    # with all three R4.13 forward fields stripped must FAIL even under replay_archive=True.
    tampered_fwd_dict = recomputed.model_dump(mode="json")
    tampered_fwd_dict["forward"] = legacy_forward
    tampered_fwd = CRResearchResult.model_validate(tampered_fwd_dict)
    assert compare_results(tampered_fwd, recomputed, replay_archive=True).verified is False

    # Tampering negative 2: specified_state archive with R4.13 result fields stripped
    # must NEVER be treated as pre-R4.13 and must FAIL under replay_archive=True.
    recomputed_spec = run_cr_research_spectrum(
        CRResearchRequest.model_validate(api_req), loaded=loaded,
    )
    tampered_spec_dict = recomputed_spec.model_dump(mode="json")
    for k in ("charge_balance", "state_constraint"):
        tampered_spec_dict.pop(k, None)
    tampered_spec = CRResearchResult.model_validate(tampered_spec_dict)
    assert compare_results(tampered_spec, recomputed_spec, replay_archive=True).verified is False
