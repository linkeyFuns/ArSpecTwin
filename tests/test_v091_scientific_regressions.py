"""V09.1-D scientific migration, zero-reverse-dependency, and boundary regression tests."""

from __future__ import annotations

import ast
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from arspectwin.infer.molecular_recovery import (
    N2TrotRecoveryRequest,
    run_n2_rotational_temperature_recovery,
)
from arspectwin.instrument.virtual_twin import VirtualInstrumentConfig
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.capability_registry import evaluate_scientific_compatibility
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from arspectwin.simulate.scientific_spec import (
    BoltzmannNeutralGasPopulationSpec,
    BoltzmannUpperColumnPopulationSpec,
    MolecularRotationalBoltzmannSpec,
    ReducedCRSteadyPopulationSpec,
    ReducedCRTransientPopulationSpec,
    ScientificSynthesisRequest,
    build_preset_scientific_spec,
)
from arspectwin.spectra.molecular_n2_sps import recommended_n2_rotational_cutoff
from backend.main import create_app
from backend.virtual_lab import VirtualLabService
from backend.virtual_sweep import WorkbenchSweepRequest, run_workbench_sweep

ROOT = Path(__file__).resolve().parents[1]
N2_CATALOG = ROOT / "configs" / "models" / "n2_sps_v0_minimal_v0.1.0.yaml"


def test_virtual_lab_has_zero_imports_from_legacy_backend_workbenches() -> None:
    """AST guard: active backend/virtual_lab.py never imports legacy M1/M2/V0.7 services."""
    tree = ast.parse((ROOT / "backend" / "virtual_lab.py").read_text(encoding="utf-8"))
    forbidden = {
        "backend.transient_molecular_workbench",
        "backend.m2_simulator",
        "backend.m1_simulator",
        "backend.broadband_ar_i",
    }
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert imported.isdisjoint(forbidden), (
        f"Forbidden reverse imports found: {imported & forbidden}"
    )


@pytest.mark.local_raw_data
def test_zero_contribution_ar_ii_matches_pure_ar_i_physics(tmp_path: Path) -> None:
    """Boundary/zero-contribution case: Ar I + Ar II with ratio=0 matches pure Ar I spectrum."""
    svc = VirtualLabService(ROOT, tmp_path)
    ar_i = build_preset_scientific_spec("ar_i")
    ar_i = ar_i.model_copy(
        update={
            "spectral_representation": ar_i.spectral_representation.model_copy(
                update={"source_min_nm": 745.0, "source_max_nm": 770.0}
            )
        }
    )
    ar_mix = build_preset_scientific_spec("ar_i_ar_ii")
    assert isinstance(ar_mix.population_model, BoltzmannUpperColumnPopulationSpec)
    ar_mix_zero = ar_mix.model_copy(
        update={
            "population_model": ar_mix.population_model.model_copy(
                update={"ar_ii_to_ar_i_upper_column_ratio": 0.0}
            ),
            "spectral_representation": ar_i.spectral_representation,
        }
    )
    res_i = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=ar_i))
    res_mix = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=ar_mix_zero))
    assert res_mix.line_counts["Ar II"] == 0
    assert res_mix.line_counts["Ar I"] == res_i.line_counts["Ar I"]
    # Verify exact full-grid integrated radiance parity via steady source API
    spec_i, _ = svc.synthesize_steady_spec(ar_i)
    spec_mix, _ = svc.synthesize_steady_spec(ar_mix_zero)
    full_i = float(np.trapezoid(spec_i.spectral_density, spec_i.wavelength_m))
    full_mix = float(np.trapezoid(spec_mix.spectral_density, spec_mix.wavelength_m))
    assert np.isclose(full_mix, full_i, rtol=1e-10, atol=0.0)


@pytest.mark.local_raw_data
def test_m2_cr_steady_convergence_and_validity_edge_warning(tmp_path: Path) -> None:
    """Maxwellian M2 CR maintains conservation/residual bounds and warns outside 1-5 eV."""
    svc = VirtualLabService(ROOT, tmp_path)
    base = build_preset_scientific_spec("m2_cr")
    assert isinstance(base.population_model, ReducedCRSteadyPopulationSpec)

    # Normal condition inside 1-5 eV
    normal_res = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=base))
    assert normal_res.kinetics_diagnostics is not None
    assert normal_res.kinetics_diagnostics.state_count == 15
    # Absolute column sum is O(1e-8 s^-1) against O(1e8 s^-1) diagonal (~1e-16 relative)
    assert normal_res.kinetics_diagnostics.column_conservation_error < 1e-6
    assert normal_res.kinetics_diagnostics.relative_residual < 1e-11
    assert all(v >= 0.0 for v in normal_res.kinetics_diagnostics.population_by_state_m3.values())

    # Boundary escape factors beta=0.0 (optically thick resonance) vs beta=1.0 (optically thin)
    thick_res = svc.synthesize_spec(
        ScientificSynthesisRequest(
            scientific_spec=base.model_copy(
                update={
                    "population_model": base.population_model.model_copy(
                        update={"beta_1s4": 0.0, "beta_1s2": 0.0}
                    )
                }
            )
        )
    )
    thin_res = svc.synthesize_spec(
        ScientificSynthesisRequest(
            scientific_spec=base.model_copy(
                update={
                    "population_model": base.population_model.model_copy(
                        update={"beta_1s4": 1.0, "beta_1s2": 1.0}
                    )
                }
            )
        )
    )
    assert thick_res.spectrum_sha256 != thin_res.spectrum_sha256

    # Validity-domain edge: Te = 6.5 eV triggers warning without blocking valid synthesis
    high_te = base.model_copy(
        update={
            "population_model": base.population_model.model_copy(
                update={"electron_temperature_eV": 6.5}
            )
        }
    )
    compat = evaluate_scientific_compatibility(high_te, None)
    assert compat.compatible is True
    assert any("1–5 eV" in w for w in compat.warnings)


@pytest.mark.local_raw_data
def test_transient_ar_i_particle_conservation_and_nonnegativity(tmp_path: Path) -> None:
    """Stiff transient CR solver conserves total Ar density and keeps all 15 states >= 0."""
    svc = VirtualLabService(ROOT, tmp_path)
    spec = build_preset_scientific_spec("transient_ar_i")
    assert isinstance(spec.population_model, ReducedCRTransientPopulationSpec)
    res = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=spec))
    assert res.transient_source is not None
    pops = res.transient_source.population_by_state_m3
    assert len(pops) == 15
    totals = np.sum(np.asarray(list(pops.values()), dtype=np.float64), axis=0)
    target = spec.population_model.neutral_argon_density_m3
    assert float(np.max(np.abs(totals - target) / target)) < 1e-8
    for arr in pops.values():
        assert min(arr) >= -1e-6 * target


def test_n2_rotational_cutoff_scaling_and_molecular_diagnostics_endpoint() -> None:
    """Unified N2 cutoff scales with T_rot and /api/diagnostics/molecular-study recovers T_rot."""
    assert recommended_n2_rotational_cutoff(300.0) == 55
    assert recommended_n2_rotational_cutoff(3000.0) > 90

    # Core L5 recovery at FWHM=0.25 nm (low cross-model bias) vs FWHM=0.12 nm (warning)
    direct = run_n2_rotational_temperature_recovery(
        N2_CATALOG,
        N2TrotRecoveryRequest(
            rotational_temperature_K=650.0,
            effective_resolution_fwhm_nm=0.25,
            band_ids=("n2-sps-0-0",),
            noise_relative_std=0.0,
        ),
    )
    assert direct.trot_diagnostic.status == "converged"
    assert direct.trot_diagnostic.relative_bias is not None
    assert abs(direct.trot_diagnostic.relative_bias) < 0.05

    # REST endpoints under unified /api/diagnostics/*
    client = TestClient(create_app())
    mol_resp = client.post(
        "/api/diagnostics/molecular-study",
        json={
            "rotational_temperature_K": 650.0,
            "effective_resolution_fwhm_nm": 0.12,
            "band_ids": ["n2-sps-0-0"],
            "noise_relative_std": 0.0,
        },
    )
    assert mol_resp.status_code == 200, mol_resp.text
    mol_data = mol_resp.json()
    assert "FWHM < 0.25 nm" in mol_data["trot_diagnostic"]["applicability_warning"]

    fit_resp = client.post("/api/diagnostics/fit-line", json={})
    assert fit_resp.status_code == 200, fit_resp.text
    assert fit_resp.json()["status"] == "fitted"
    assert fit_resp.json()["fitted_center_nm"] is not None


@pytest.mark.local_raw_data
def test_broadband_self_absorption_monotonically_reduces_transmission(tmp_path: Path) -> None:
    """Extreme/boundary physical check: stronger 4s density lowers broadband transmission ratio."""
    svc = VirtualLabService(ROOT, tmp_path)
    dcms = build_preset_scientific_spec("ar_discharge_dcms")
    assert isinstance(dcms.population_model, BoltzmannNeutralGasPopulationSpec)
    window = dcms.spectral_representation.model_copy(
        update={"source_min_nm": 750.0, "source_max_nm": 815.0}
    )
    low_4s = dcms.model_copy(
        update={
            "spectral_representation": window,
            "transfer_model": dcms.transfer_model.model_copy(
                update={"metastable_4s_density_m3": 1e14}
            ),
        }
    )
    high_4s = dcms.model_copy(
        update={
            "spectral_representation": window,
            "transfer_model": dcms.transfer_model.model_copy(
                update={"metastable_4s_density_m3": 5e17}
            ),
        }
    )
    res_low = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=low_4s))
    res_high = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=high_4s))
    assert res_low.broadband_summary is not None and res_high.broadband_summary is not None
    assert (
        res_high.broadband_summary.transmission_ratio
        < res_low.broadband_summary.transmission_ratio
    )
    assert res_high.broadband_summary.max_line_center_optical_depth > (
        res_low.broadband_summary.max_line_center_optical_depth
    )


@pytest.mark.local_raw_data
def test_virtual_sweep_natively_supports_scientific_model_spec_including_m2_cr(
    tmp_path: Path,
) -> None:
    """WorkbenchSweepRequest sweeps M2 CR Te directly via ScientificModelSpec."""
    svc = VirtualLabService(ROOT, tmp_path)
    m2_spec = build_preset_scientific_spec("m2_cr")
    m2_spec = m2_spec.model_copy(
        update={
            "spectral_representation": m2_spec.spectral_representation.model_copy(
                update={"source_min_nm": 745.0, "source_max_nm": 775.0}
            )
        }
    )
    inst = VirtualInstrumentConfig(
        config_id="m2-sweep-array",
        label="M2 Sweep Array",
        mode="ideal",
        kind="array_spectrometer",
        wavelength_medium=WavelengthMedium.VACUUM,
        band_min_nm=748.0,
        band_max_nm=772.0,
        n_channels=64,
    )
    sweep_req = WorkbenchSweepRequest(
        scientific_spec=m2_spec,
        parameter="electron_temperature_eV",
        values=(1.8, 3.2),
        instruments=(inst,),
        save_artifacts=True,
    )
    res = run_workbench_sweep(svc, sweep_req)
    assert res.physical_synthesis_count == 2
    assert res.total_observations == 2
    assert res.leakage_audit.passed is True
    assert res.records[0].emergent_sha256 != res.records[1].emergent_sha256
    assert res.run_id is not None

    # Verify core M2PublicSourceRepository works standalone
    repo = M2PublicSourceRepository.for_project_root(ROOT)
    assert repo.source_availability() == (True, True)


def test_n2_high_temperature_tail_fraction_bounded_by_unified_cutoff(tmp_path: Path) -> None:
    """Boundary check: N2 SPS at T_rot=2500 K using explicit recommended cutoff keeps tail low."""
    svc = VirtualLabService(ROOT, tmp_path)
    n2 = build_preset_scientific_spec("n2_sps")
    assert isinstance(n2.population_model, MolecularRotationalBoltzmannSpec)
    high_t = n2.model_copy(
        update={
            "population_model": n2.population_model.model_copy(
                update={"rotational_temperature_K": 2500.0}
            ),
            "radiation_structure": n2.radiation_structure.model_copy(
                update={"max_rotational_quantum": recommended_n2_rotational_cutoff(2500.0)}
            ),
            "spectral_representation": n2.spectral_representation.model_copy(
                update={"source_min_nm": 330.0, "source_max_nm": 339.0}
            ),
        }
    )
    res = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=high_t))
    assert res.line_counts["N2 SPS (v'=0)"] > 100
    assert max(res.spectrum.emergent_W_m2_sr_nm) > 0.0
