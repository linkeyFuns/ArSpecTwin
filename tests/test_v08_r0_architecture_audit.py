"""V0.8-R0 architecture baseline audit and A03/A04 defect reproduction tests.

Portable tests verify the frozen ``contract_v2.py`` blob, synchronization and size of
``docs/v08_r0/*.json`` inventories, L0-L4 package dependency cleanliness, and schema-level
A04 boundary mismatches. Tests marked ``local_raw_data`` execute full single-factor
numerical verification of A03 and A04 against local SHA-256 verified NIST ASD tables.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    VacuumPlasmaSourceInput,
    calculate_vacuum_plasma_source,
)
from arspectwin.simulate.line_catalog import load_nist_line_source
from backend.virtual_lab import VirtualLabService, VirtualPhysicsRequest, _entry_identity
from scripts.audit_v08_r0_baseline import (
    EXPECTED_CONTRACT_V2_BLOB,
    FROZEN_CONTRACT_V2_REL,
    MAX_INVENTORY_TOTAL_BYTES,
    OUT_DIR,
    ROOT,
    collect_all_inventories,
    git_blob_sha1,
)


def test_frozen_contract_v2_blob_unchanged() -> None:
    assert git_blob_sha1(ROOT / FROZEN_CONTRACT_V2_REL) == EXPECTED_CONTRACT_V2_BLOB


def test_v08_r0_inventories_in_sync_and_under_1mb() -> None:
    expected = collect_all_inventories()
    total_bytes = 0
    for filename, payload in expected.items():
        path = OUT_DIR / filename
        assert path.is_file(), f"Missing R0 inventory: {path}"
        raw = path.read_bytes()
        total_bytes += len(raw)
        assert json.loads(raw.decode("utf-8")) == payload, f"Out-of-sync inventory: {filename}"

    assert total_bytes < MAX_INVENTORY_TOTAL_BYTES

    debt = expected["tech_debt_register.json"]
    ids = [item["id"] for item in debt["items"]]
    for required_id in [f"A{idx:02d}" for idx in range(1, 15)]:
        assert required_id in ids
    required_fields = {
        "id",
        "title",
        "severity",
        "status",
        "standards_basis",
        "source_locations",
        "reproduction",
        "impact",
        "remediation_plan",
        "acceptance_criteria",
        "target_phase",
    }
    for item in debt["items"]:
        assert required_fields.issubset(item.keys())


def test_v08_r0_dependency_baseline_l0_to_l4_clean() -> None:
    dep = collect_all_inventories()["dependency_baseline.json"]
    assert dep["v03_check_violations"] == []
    l0_l4_upward = [
        edge
        for edge in dep["l0_l6_nonconforming_or_scc_edges"]
        if edge["source_target_layer"] in {"L0", "L1", "L2/L3", "L4"}
    ]
    assert l0_l4_upward == []


def test_a04_zero_boundary_mismatch_characterization() -> None:
    """Characterize A04 schema boundary mismatch: request allows 0.0, core forbids 0.0."""
    req = VirtualPhysicsRequest(species_mode="ar_i_ar_ii", ar_ii_ion_fraction=0.0)
    assert req.ar_ii_ion_fraction == 0.0

    with pytest.raises(ValidationError, match="greater than 0"):
        BroadbandForwardParameters(include_ar_ii=True, ar_ii_ion_fraction=0.0)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "V0.8-R0 registered P0 defect A04: VirtualPhysicsRequest accepts ar_ii_ion_fraction=0.0 "
        "while BroadbandForwardParameters rejects 0.0; pending R1 owner adjudication."
    ),
)
def test_a04_desired_zero_boundary_consistency() -> None:
    req = VirtualPhysicsRequest(species_mode="ar_i_ar_ii", ar_ii_ion_fraction=0.0)
    params = BroadbandForwardParameters(
        include_ar_ii=True,
        ar_ii_ion_fraction=req.ar_ii_ion_fraction,
    )
    assert params.ar_ii_ion_fraction == 0.0


def _load_local_nist_or_skip() -> tuple[object, object]:
    ar_i_manifest = ROOT / "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml"
    ar_ii_manifest = ROOT / "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml"
    try:
        neutral = load_nist_line_source(ar_i_manifest, ROOT, "Ar I")
        ion = load_nist_line_source(ar_ii_manifest, ROOT, "Ar II")
    except (FileNotFoundError, OSError, ValueError) as exc:
        pytest.skip(f"Local NIST ASD raw exports unavailable: {exc}")
    if neutral.snapshot is None or ion.snapshot is None:
        pytest.skip("Local NIST ASD snapshots missing computable transitions")
    return neutral.snapshot, ion.snapshot


@pytest.mark.local_raw_data
def test_a03_single_factor_characterization_local_nist(tmp_path: Path) -> None:
    """Single-factor numerical proof of A03 on real local NIST ASD tables."""
    neutral_snap, _ = _load_local_nist_or_skip()
    svc = VirtualLabService(source_root=ROOT, runs_root=tmp_path)
    base = {
        "species_mode": "ar_i",
        "source_min_nm": 740.0,
        "source_max_nm": 820.0,
        "source_sampling_fwhm_nm": 0.05,
        "excitation_temperature_eV": 1.0,
        "gas_temperature_K": 600.0,
        "line_of_sight_m": 0.10,
    }

    # 1. Varying total_upper_column_density_m2 by 1e4x changes physical_state_sha256
    #    but leaves spectral density bit-for-bit unchanged (A03 defect).
    entries = []
    identities = []
    for col in (1.0e13, 1.0e15, 1.0e17):
        entry = svc._synthesize_entry(
            VirtualPhysicsRequest(**{**base, "total_upper_column_density_m2": col})
        )
        entries.append(entry)
        identities.append(_entry_identity(entry))

    assert len({ident.physical_state_sha256 for ident in identities}) == 3
    assert len({entry.spectrum_sha256 for entry in entries}) == 1
    for entry in entries[1:]:
        diff = float(
            np.max(np.abs(entry.emergent.spectral_density - entries[0].emergent.spectral_density))
        )
        assert diff == 0.0

    # 2. Varying line_of_sight_m scales radiance strictly linearly (proving neutral_gas branch).
    e_los_short = svc._synthesize_entry(VirtualPhysicsRequest(**{**base, "line_of_sight_m": 0.05}))
    e_los_long = svc._synthesize_entry(VirtualPhysicsRequest(**{**base, "line_of_sight_m": 0.20}))
    int_short = float(
        np.trapezoid(e_los_short.emergent.spectral_density, e_los_short.emergent.wavelength_m)
    )
    int_long = float(
        np.trapezoid(e_los_long.emergent.spectral_density, e_los_long.emergent.wavelength_m)
    )
    assert np.isclose(int_long / int_short, 4.0, rtol=1e-12)

    # 3. Direct boltzmann_upper_column DOES scale linearly with total_upper_column_density_m2.
    res_lo = calculate_vacuum_plasma_source(
        VacuumPlasmaSourceInput(
            parameters=BroadbandForwardParameters(
                population_mode="boltzmann_upper_column",
                wavelength_min_nm=740.0,
                wavelength_max_nm=820.0,
                excitation_temperature_eV=1.0,
                gas_temperature_K=600.0,
                line_of_sight_m=0.10,
                total_upper_column_density_m2=1.0e13,
                photon_energy_convention="level_energy_difference",
                include_detector_noise=False,
            ),
            neutral_snapshot=neutral_snap,
            source_bounds_m=(740e-9, 820e-9),
            sampling_fwhm_m=0.05e-9,
        )
    )
    res_hi = calculate_vacuum_plasma_source(
        VacuumPlasmaSourceInput(
            parameters=BroadbandForwardParameters(
                population_mode="boltzmann_upper_column",
                wavelength_min_nm=740.0,
                wavelength_max_nm=820.0,
                excitation_temperature_eV=1.0,
                gas_temperature_K=600.0,
                line_of_sight_m=0.10,
                total_upper_column_density_m2=1.0e15,
                photon_energy_convention="level_energy_difference",
                include_detector_noise=False,
            ),
            neutral_snapshot=neutral_snap,
            source_bounds_m=(740e-9, 820e-9),
            sampling_fwhm_m=0.05e-9,
        )
    )
    uc_lo = float(
        np.trapezoid(res_lo.radiance.emergent_density_W_m2_sr_m, res_lo.source_wavelength_m)
    )
    uc_hi = float(
        np.trapezoid(res_hi.radiance.emergent_density_W_m2_sr_m, res_hi.source_wavelength_m)
    )
    assert np.isclose(uc_hi / uc_lo, 100.0, rtol=1e-12)


@pytest.mark.local_raw_data
@pytest.mark.xfail(
    strict=True,
    reason=(
        "V0.8-R0 registered P0 defect A03: VirtualLabService ignores total_upper_column_density_m2 "
        "in default boltzmann_neutral_gas branch; pending R1 owner adjudication."
    ),
)
def test_a03_desired_upper_column_sensitivity_local_nist(tmp_path: Path) -> None:
    _load_local_nist_or_skip()
    svc = VirtualLabService(source_root=ROOT, runs_root=tmp_path)
    base = {
        "species_mode": "ar_i",
        "source_min_nm": 740.0,
        "source_max_nm": 820.0,
        "source_sampling_fwhm_nm": 0.05,
        "excitation_temperature_eV": 1.0,
        "gas_temperature_K": 600.0,
        "line_of_sight_m": 0.10,
    }
    e1 = svc._synthesize_entry(
        VirtualPhysicsRequest(**{**base, "total_upper_column_density_m2": 1.0e13})
    )
    e2 = svc._synthesize_entry(
        VirtualPhysicsRequest(**{**base, "total_upper_column_density_m2": 1.0e15})
    )
    i1 = float(np.trapezoid(e1.emergent.spectral_density, e1.emergent.wavelength_m))
    i2 = float(np.trapezoid(e2.emergent.spectral_density, e2.emergent.wavelength_m))
    assert not np.isclose(i1, i2, rtol=1e-6)


@pytest.mark.local_raw_data
def test_a04_dual_branch_semantic_divergence_local_nist(tmp_path: Path) -> None:
    """Verify A04 dual physical semantics and uncaught ValidationError at 0.0."""
    neutral_snap, ion_snap = _load_local_nist_or_skip()
    svc = VirtualLabService(source_root=ROOT, runs_root=tmp_path)

    for mode in ("ar_i", "ar_i_ar_ii"):
        req = VirtualPhysicsRequest(species_mode=mode, ar_ii_ion_fraction=0.0)
        with pytest.raises(ValidationError, match="greater than 0"):
            svc._synthesize_entry(req)

    r_val = 0.5
    res_ng = calculate_vacuum_plasma_source(
        VacuumPlasmaSourceInput(
            parameters=BroadbandForwardParameters(
                population_mode="boltzmann_neutral_gas",
                wavelength_min_nm=400.0,
                wavelength_max_nm=500.0,
                excitation_temperature_eV=1.0,
                ar_ii_excitation_temperature_eV=1.8,
                neutral_argon_density_m3=1.0e20,
                line_of_sight_m=0.10,
                include_ar_ii=True,
                ar_ii_ion_fraction=r_val,
                photon_energy_convention="level_energy_difference",
                include_detector_noise=False,
            ),
            neutral_snapshot=neutral_snap,
            ion_snapshot=ion_snap,
            source_bounds_m=(400e-9, 500e-9),
            sampling_fwhm_m=0.05e-9,
        )
    )
    res_uc = calculate_vacuum_plasma_source(
        VacuumPlasmaSourceInput(
            parameters=BroadbandForwardParameters(
                population_mode="boltzmann_upper_column",
                wavelength_min_nm=400.0,
                wavelength_max_nm=500.0,
                excitation_temperature_eV=1.0,
                ar_ii_excitation_temperature_eV=1.8,
                total_upper_column_density_m2=1.0e15,
                line_of_sight_m=0.10,
                include_ar_ii=True,
                ar_ii_ion_fraction=r_val,
                photon_energy_convention="level_energy_difference",
                include_detector_noise=False,
            ),
            neutral_snapshot=neutral_snap,
            ion_snapshot=ion_snap,
            source_bounds_m=(400e-9, 500e-9),
            sampling_fwhm_m=0.05e-9,
        )
    )

    # Neutral gas branch computes ion density as n_Ar * r (density ratio, NOT x = r/(1+r)).
    assert res_ng.assumptions.line_ion_density_m3 == pytest.approx(5.0e19, rel=1e-12)
    # Upper column branch scales Ar II upper column directly as N_upper_ArI * r.
    assert res_uc.assumptions.line_ion_density_m3 is None
    uc_cols = {
        p.species: sum(p.column_populations_m2().values())
        for p in res_uc.populations
        if p.column_populations_m2() is not None
    }
    assert uc_cols["Ar II"] / uc_cols["Ar I"] == pytest.approx(r_val, rel=1e-12)
