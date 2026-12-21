"""V0.8-R4 acceptance tests (G-R4): cross-entry equivalence & L0-L6 dependency guard ratchet."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from arspectwin.kinetics.electron_average import EnergyProbabilityDensity
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.authoritative_entries import (
    AUTHORITATIVE_TASK_BY_ID,
    AUTHORITATIVE_TASK_ENTRIES,
)
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    VacuumPlasmaSourceInput,
)
from arspectwin.simulate.line_catalog import load_nist_line_source
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from arspectwin.simulate.multispecies_scene import synthesize_ar_n2_independent_source
from arspectwin.simulate.scene import (
    SourceSynthesisSpec,
    synthesize_scene,
    vacuum_plasma_sources,
)
from arspectwin.simulate.transient_source import TransientArSourceEngine
from arspectwin.spectra.cr import atomic_cr_spectrum
from arspectwin.spectra.molecular_n2_reference import synthesize_n2_sps_triplet_reference
from arspectwin.spectra.molecular_n2_sps import (
    load_n2_sps_catalog,
    synthesize_n2_sps_spectrum,
)
from arspectwin.spectra.photon_energy import LEGACY_PHOTON_ENERGY_CONVENTION
from backend.m2_eedf_rates import M2EEDFCRRequest
from backend.virtual_lab import (
    ArN2SourceConditions,
    M2MaxwellianSourceConditions,
    VirtualLabService,
    VirtualPhysicsRequest,
    _bounded_n2_grid,
)

ROOT = Path(__file__).resolve().parents[1]
N2_CATALOG = ROOT / "configs/models/n2_sps_v0_minimal_v0.1.0.yaml"


def test_r4_authoritative_task_registry_covers_all_seven_research_tasks() -> None:
    assert len(AUTHORITATIVE_TASK_ENTRIES) == 8
    assert set(AUTHORITATIVE_TASK_BY_ID) == {
        "population_kinetics",
        "physical_spectrum",
        "virtual_observation",
        "line_id_and_fit",
        "parameter_inversion",
        "batch_virtual_experiments",
        "artifact_persistence_and_replay",
        "coupled_cr_synthetic_workbench",
    }


def test_r4_l0_to_l6_dependency_guard_passes_and_enforces_rules() -> None:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "audit_package_imports.py"), "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert "V0.3 dependency boundaries passed." in proc.stdout
    assert "L0-L6 architecture boundaries passed." in proc.stdout


def test_r4_cross_entry_equivalence_n2_sps_virtual_lab_vs_core(tmp_path: Path) -> None:
    """Verify VirtualLabService and core synthesize_n2_sps_spectrum produce bit-identical output."""
    svc = VirtualLabService(source_root=ROOT, runs_root=tmp_path)
    req = VirtualPhysicsRequest(
        species_mode="n2_sps",
        source_min_nm=333.0,
        source_max_nm=342.0,
        source_sampling_fwhm_nm=0.05,
        n2_rotational_temperature_K=650.0,
        n2_upper_v0_column_density_m2=2.0e14,
        n2_gaussian_sigma_nm=0.012,
    )
    entry = svc._synthesize_entry(req)

    catalog, catalog_sha = load_n2_sps_catalog(
        ROOT / "configs" / "models" / "n2_sps_v0_minimal_v0.1.0.yaml"
    )
    grid_m = _bounded_n2_grid(req, sigma_nm=None)
    direct = synthesize_n2_sps_spectrum(
        catalog,
        rotational_temperature_K=650.0,
        upper_v0_column_density_m2=2.0e14,
        wavelength_m=grid_m,
        wavelength_medium=WavelengthMedium.VACUUM,
        gaussian_sigma_m=0.012e-9,
        catalog_sha256=catalog_sha,
    )
    np.testing.assert_array_equal(entry.emergent.wavelength_m, direct.spectrum_v2.wavelength_m)
    np.testing.assert_array_equal(
        entry.emergent.spectral_density, direct.spectrum_v2.spectral_density
    )


@pytest.mark.local_raw_data
def test_r4_cross_entry_equivalence_ar_boltzmann_virtual_lab_vs_synthesize_scene(
    tmp_path: Path,
) -> None:
    """Verify VirtualLabService and core synthesize_scene(SourceSynthesisSpec) match bit-for-bit."""
    svc = VirtualLabService(source_root=ROOT, runs_root=tmp_path)
    if not svc._species_available("Ar I"):
        pytest.skip("Local NIST ASD Ar I table unavailable")

    req = VirtualPhysicsRequest(
        species_mode="ar_i",
        population_mode="boltzmann_neutral_gas",
        source_min_nm=740.0,
        source_max_nm=820.0,
        source_sampling_fwhm_nm=0.05,
        excitation_temperature_eV=1.0,
        gas_temperature_K=600.0,
        neutral_argon_density_m3=1.0e20,
        line_of_sight_m=0.10,
    )
    vlab_entry = svc._synthesize_entry(req)

    neutral = load_nist_line_source(
        ROOT / "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml", ROOT, "Ar I"
    )
    assert neutral.snapshot is not None
    params = BroadbandForwardParameters(
        population_mode="boltzmann_neutral_gas",
        wavelength_min_nm=740.0,
        wavelength_max_nm=820.0,
        excitation_temperature_eV=1.0,
        gas_temperature_K=600.0,
        neutral_argon_density_m3=1.0e20,
        line_of_sight_m=0.10,
        include_ar_ii=False,
        photon_energy_convention="level_energy_difference",
        include_detector_noise=False,
    )
    src_in = VacuumPlasmaSourceInput(
        parameters=params,
        neutral_snapshot=neutral.snapshot,
        source_bounds_m=(740.0 * 1e-9, 820.0 * 1e-9),
        sampling_fwhm_m=0.05 * 1e-9,
    )
    spec = SourceSynthesisSpec(
        run_id="abcdef012345",
        sources=vacuum_plasma_sources(src_in),
        wavelength_medium=WavelengthMedium.VACUUM,
        transfer="optically_thin",
        evidence="simulation_assumption_only",
    )
    scene_spec = synthesize_scene(spec, src_in)

    np.testing.assert_array_equal(
        vlab_entry.emergent.wavelength_m, scene_spec.emergent.wavelength_m
    )
    np.testing.assert_array_equal(
        vlab_entry.emergent.spectral_density, scene_spec.emergent.spectral_density
    )


@pytest.mark.local_raw_data
@pytest.mark.local_reports
@pytest.mark.parametrize("mode", ["m2_cr", "m2_eedf"])
def test_cross_entry_m2_maxwellian_and_eedf(mode: str, tmp_path: Path) -> None:
    repo = M2PublicSourceRepository.for_project_root(ROOT)
    maxwellian_available, eedf_available = repo.source_availability()
    if not (eedf_available if mode == "m2_eedf" else maxwellian_available):
        pytest.skip("local M2 source tables unavailable")
    densities = {"electron_density_m3": 2e16, "neutral_argon_density_m3": 1e21}
    if mode == "m2_cr":
        conditions = M2MaxwellianSourceConditions(**densities, electron_temperature_eV=2.8)
        physics_controls = {"maxwellian": conditions.model_dump(mode="json")}
        direct = repo.synthesize_maxwellian_source(
            electron_temperature_eV=2.8,
            electron_density_m3=2e16,
            neutral_argon_density_m3=1e21,
            beta_1s4=conditions.beta_1s4,
            beta_1s2=conditions.beta_1s2,
            onset_policy=conditions.onset_policy,
            source_bounds_m=(744.0 * 1e-9, 756.0 * 1e-9),
            sampling_fwhm_m=0.06 * 1e-9,
            line_of_sight_m=0.12,
            gaussian_sigma_pm=24.0,
            lorentz_hwhm_pm=2.0,
        )
    else:
        conditions = M2EEDFCRRequest(
            **densities, energy_eV=[0.0, 20.0, 40.0], probability_per_eV=[0.0, 0.05, 0.0],
            energy_gap_convention="atomic_gap", omitted_probability=0.0,
            description="R8 cross-entry triangular EEDF", beta_1s4=0.02, beta_1s2=0.12,
        )
        physics_controls = {"eedf": conditions.model_dump(mode="json")}
        direct = repo.synthesize_eedf_source(
            distribution=EnergyProbabilityDensity(
                (0.0, 20.0, 40.0), (0.0, 0.05, 0.0), 0.0, "R8 cross-entry triangular EEDF"
            ),
            energy_gap_convention="atomic_gap",
            electron_density_m3=2e16,
            neutral_argon_density_m3=1e21,
            beta_1s4=0.02,
            beta_1s2=0.12,
            source_bounds_m=(744.0 * 1e-9, 756.0 * 1e-9),
            sampling_fwhm_m=0.06 * 1e-9,
            line_of_sight_m=0.12,
            gaussian_sigma_pm=24.0,
            lorentz_hwhm_pm=2.0,
        )
    entry = VirtualLabService(ROOT, tmp_path)._synthesize_entry(
        VirtualPhysicsRequest.model_validate({
            "species_mode": mode, "source_min_nm": 744.0, "source_max_nm": 756.0,
            "source_sampling_fwhm_nm": 0.06, "line_of_sight_m": 0.12,
            "m2_gaussian_sigma_pm": 24.0, "m2_lorentz_hwhm_pm": 2.0, **physics_controls,
        })
    )
    np.testing.assert_array_equal(entry.emergent.wavelength_m, direct.emergent.wavelength_m)
    np.testing.assert_array_equal(entry.emergent.spectral_density, direct.emergent.spectral_density)
    assert entry.source_sha256_by_role == {
        row.role: row.sha256 for row in direct.synthesis_spec.sources
    }
    assert entry.review_status == direct.capabilities.review_status


def test_cross_entry_n2_triplet(tmp_path: Path) -> None:
    request = VirtualPhysicsRequest(
        species_mode="n2_triplet", source_min_nm=334.0, source_max_nm=341.0,
        n2_rotational_temperature_K=820.0, n2_upper_v0_column_density_m2=7e14,
        n2_gaussian_sigma_nm=0.027,
    )
    entry = VirtualLabService(ROOT, tmp_path)._synthesize_entry(request)
    catalog, _ = load_n2_sps_catalog(N2_CATALOG)
    direct = synthesize_n2_sps_triplet_reference(
        catalog, rotational_temperature_K=820.0, upper_v0_column_density_m2=7e14,
        wavelength_m=_bounded_n2_grid(request, sigma_nm=0.027),
        wavelength_medium=WavelengthMedium.VACUUM, gaussian_sigma_m=0.027e-9, max_j_upper=100,
    ).spectrum_v2
    np.testing.assert_array_equal(entry.emergent.wavelength_m, direct.wavelength_m)
    np.testing.assert_array_equal(entry.emergent.spectral_density, direct.spectral_density)


@pytest.mark.parametrize("triplet", [False, True])
def test_cross_entry_ar_n2_mixture(triplet: bool, tmp_path: Path) -> None:
    conditions = ArN2SourceConditions(
        ar_blend_population_m3=1.1e14, ar_isolated_population_m3=3e14,
        n2_rotational_temperature_K=780.0, n2_upper_v0_column_density_m2=6e14,
        n2_use_triplet_reference=triplet,
    )
    request = VirtualPhysicsRequest(
        species_mode="ar_n2", ar_n2=conditions, source_min_nm=352.0, source_max_nm=365.0,
        line_of_sight_m=0.13, ar_n2_gaussian_sigma_nm=0.019, n2_gaussian_sigma_nm=0.032,
    )
    entry = VirtualLabService(ROOT, tmp_path)._synthesize_entry(request)
    direct = synthesize_ar_n2_independent_source(
        N2_CATALOG,
        n2_rotational_temperature_K=conditions.n2_rotational_temperature_K,
        n2_upper_v0_column_density_m2=conditions.n2_upper_v0_column_density_m2,
        ar_blend_population_m3=conditions.ar_blend_population_m3,
        ar_isolated_population_m3=conditions.ar_isolated_population_m3,
        grid_m=_bounded_n2_grid(request, sigma_nm=0.019),
        medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.13,
        ar_sigma_m=0.019 * 1e-9,
        n2_sigma_m=0.032 * 1e-9,
        n2_use_triplet_reference=conditions.n2_use_triplet_reference,
    )
    np.testing.assert_array_equal(
        entry.emergent.wavelength_m, direct.combined_spectrum_v2.wavelength_m,
    )
    np.testing.assert_array_equal(
        entry.emergent.spectral_density, direct.combined_spectrum_v2.spectral_density,
    )
    for species, component in [
        ("Ar I", direct.ar_i_spectrum_v2), ("N₂ SPS", direct.n2_sps_spectrum_v2),
    ]:
        np.testing.assert_array_equal(
            entry.species_spectra[species].spectral_density, component.spectral_density,
        )
    assert entry.source_sha256_by_role == direct.species_provenance


@pytest.mark.local_raw_data
@pytest.mark.local_reports
def test_cross_entry_transient_snapshot_and_trajectory(tmp_path: Path) -> None:
    repo = M2PublicSourceRepository.for_project_root(ROOT)
    if not repo.source_availability()[0]:
        pytest.skip("local M2 source tables unavailable")
    request = VirtualPhysicsRequest.model_validate({
        "species_mode": "transient_ar_i", "source_min_nm": 744.0, "source_max_nm": 756.0,
        "m2_gaussian_sigma_pm": 24.0, "m2_lorentz_hwhm_pm": 2.0,
        "transient": {"method": "BDF", "drive": {
            "time_s": [0.0, 10e-6, 18e-6, 35e-6, 80e-6],
            "electron_temperature_eV": [1.0, 1.0, 3.8, 1.0, 1.0],
            "electron_density_m3": [1e14, 1e14, 5e17, 5e14, 1e14],
            "neutral_argon_density_m3": 1e21, "line_of_sight_m": 0.05,
        }},
    })
    entry = VirtualLabService(ROOT, tmp_path)._synthesize_entry(request)
    assert request.transient is not None
    direct = TransientArSourceEngine(repo).solve(request.transient.drive, method="BDF")
    solution = direct.solution
    preview = entry.transient_preview
    assert preview is not None
    np.testing.assert_array_equal(preview.time_s, solution.time_s)
    for index, state in enumerate(solution.state_ids):
        np.testing.assert_array_equal(
            preview.population_by_state_m3[state], solution.populations_m3[:, index],
        )
    assert preview.spectrum_time_s == 18e-6
    populations = dict(zip(solution.state_ids, solution.evaluate_at(18e-6).tolist(), strict=True))
    transitions = tuple(tr for tr in direct.atomic.transitions if tr.upper_level_id in populations)
    spectrum = atomic_cr_spectrum(
        direct.atomic, transitions,
        entry.emergent.wavelength_m, population_by_level_m3=populations, line_of_sight_m=0.05,
        gaussian_sigma_m=24e-12, lorentz_hwhm_m=2e-12,
        wavelength_medium=WavelengthMedium.VACUUM,
        photon_energy_convention=LEGACY_PHOTON_ENERGY_CONVENTION,
    )
    np.testing.assert_array_equal(
        entry.emergent.spectral_density, spectrum.spectral_density_W_m2_sr_m,
    )
    assert entry.source_sha256_by_role == {
        f"{row.role}:{row.path}": row.sha256 for row in direct.source_bindings
    }
