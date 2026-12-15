"""V0.8-R4 acceptance tests (G-R4): cross-entry equivalence & L0-L6 dependency guard ratchet."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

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
from arspectwin.simulate.scene import (
    SourceSynthesisSpec,
    synthesize_scene,
    vacuum_plasma_sources,
)
from arspectwin.spectra.molecular_n2_sps import (
    load_n2_sps_catalog,
    synthesize_n2_sps_spectrum,
)
from backend.virtual_lab import VirtualLabService, VirtualPhysicsRequest, _bounded_n2_grid

ROOT = Path(__file__).resolve().parents[1]


def test_r4_authoritative_task_registry_covers_all_seven_research_tasks() -> None:
    assert len(AUTHORITATIVE_TASK_ENTRIES) == 7
    assert set(AUTHORITATIVE_TASK_BY_ID) == {
        "population_kinetics",
        "physical_spectrum",
        "virtual_observation",
        "line_id_and_fit",
        "parameter_inversion",
        "batch_virtual_experiments",
        "artifact_persistence_and_replay",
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
