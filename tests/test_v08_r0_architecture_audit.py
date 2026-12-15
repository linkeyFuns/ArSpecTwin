"""V0.8-R0 frozen baseline integrity & live L0-L4 boundary audit tests.

Preserves the frozen R0 JSON snapshot checks (schema, < 1 MB size, A01-A14 debt register)
and frozen ``contract_v2.py`` blob check, while verifying live L0-L4 dependency cleanliness
and post-R1 remediation of registered P0 defects A03 and A04.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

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
    git_blob_sha1,
    scan_dependencies,
)

_R0_FILES = (
    "module_inventory.json",
    "dependency_baseline.json",
    "entry_point_map.json",
    "capability_matrix.json",
    "frontend_inventory.json",
    "tech_debt_register.json",
)


def test_frozen_contract_v2_blob_unchanged() -> None:
    assert git_blob_sha1(ROOT / FROZEN_CONTRACT_V2_REL) == EXPECTED_CONTRACT_V2_BLOB


def test_v08_r0_frozen_inventories_valid_and_under_1mb() -> None:
    total_bytes = 0
    loaded: dict[str, dict[str, object]] = {}
    for filename in _R0_FILES:
        path = OUT_DIR / filename
        assert path.is_file(), f"Missing R0 inventory: {path}"
        raw = path.read_bytes()
        total_bytes += len(raw)
        loaded[filename] = json.loads(raw.decode("utf-8"))

    assert total_bytes < MAX_INVENTORY_TOTAL_BYTES

    debt = loaded["tech_debt_register.json"]
    items = debt["items"]
    assert isinstance(items, list)
    ids = [item["id"] for item in items]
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
    for item in items:
        assert required_fields.issubset(item.keys())


def test_v08_r0_dependency_baseline_l0_to_l4_clean() -> None:
    dep = scan_dependencies()
    assert dep["v03_check_violations"] == []
    l0_l4_upward = [
        edge
        for edge in dep["l0_l6_nonconforming_or_scc_edges"]
        if edge["source_target_layer"] in {"L0", "L1", "L2/L3", "L4"}
    ]
    assert l0_l4_upward == []


def test_a04_zero_boundary_consistency_after_r1() -> None:
    """Verify A04 remediation: 0.0 is accepted consistently by request and core parameters."""
    req = VirtualPhysicsRequest(species_mode="ar_i_ar_ii", ar_ii_ion_fraction=0.0)
    assert req.ar_ii_ion_fraction == 0.0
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
def test_a03_remediated_upper_column_and_neutral_gas_sensitivity_local_nist(
    tmp_path: Path,
) -> None:
    """Verify A03 remediation on real local NIST ASD tables across both population modes."""
    _load_local_nist_or_skip()
    svc = VirtualLabService(source_root=ROOT, runs_root=tmp_path)
    base = {
        "species_mode": "ar_i",
        "source_min_nm": 740.0,
        "source_max_nm": 820.0,
        "source_sampling_fwhm_nm": 0.05,
        "excitation_temperature_eV": 1.0,
        "gas_temperature_K": 600.0,
    }

    # 1. Default boltzmann_upper_column scales strictly linearly with total_upper_column_density_m2.
    entries = []
    identities = []
    for col in (1.0e13, 1.0e15, 1.0e17):
        entry = svc._synthesize_entry(
            VirtualPhysicsRequest(**{**base, "total_upper_column_density_m2": col})
        )
        entries.append(entry)
        identities.append(_entry_identity(entry))

    assert len({ident.physical_state_sha256 for ident in identities}) == 3
    assert len({entry.spectrum_sha256 for entry in entries}) == 3
    integrals = [
        float(np.trapezoid(e.emergent.spectral_density, e.emergent.wavelength_m)) for e in entries
    ]
    assert np.isclose(integrals[1] / integrals[0], 100.0, rtol=1e-12)
    assert np.isclose(integrals[2] / integrals[1], 100.0, rtol=1e-12)

    # 2. Explicit boltzmann_neutral_gas scales strictly linearly with n_Ar and L.
    e_short = svc._synthesize_entry(
        VirtualPhysicsRequest(
            **{
                **base,
                "population_mode": "boltzmann_neutral_gas",
                "neutral_argon_density_m3": 1.0e20,
                "line_of_sight_m": 0.05,
            }
        )
    )
    e_long = svc._synthesize_entry(
        VirtualPhysicsRequest(
            **{
                **base,
                "population_mode": "boltzmann_neutral_gas",
                "neutral_argon_density_m3": 1.0e20,
                "line_of_sight_m": 0.20,
            }
        )
    )
    int_short = float(
        np.trapezoid(e_short.emergent.spectral_density, e_short.emergent.wavelength_m)
    )
    int_long = float(
        np.trapezoid(e_long.emergent.spectral_density, e_long.emergent.wavelength_m)
    )
    assert np.isclose(int_long / int_short, 4.0, rtol=1e-12)


@pytest.mark.local_raw_data
def test_a04_remediated_zero_and_split_abundance_local_nist(tmp_path: Path) -> None:
    """Verify A04 remediation: 0.0 cleanly disables Ar II and split fields match exact physics."""
    neutral_snap, ion_snap = _load_local_nist_or_skip()
    svc = VirtualLabService(source_root=ROOT, runs_root=tmp_path)

    # Zero abundance never crashes in either ar_i or ar_i_ar_ii.
    for mode in ("ar_i", "ar_i_ar_ii"):
        req = VirtualPhysicsRequest(species_mode=mode, ar_ii_ion_fraction=0.0)
        entry = svc._synthesize_entry(req)
        assert float(np.max(entry.emergent.spectral_density)) > 0.0

    # Neutral gas: density ratio r=0.5 equals single ionization fraction x=1/3 bit-for-bit.
    res_r = calculate_vacuum_plasma_source(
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
                ar_ii_to_ar_i_density_ratio=0.5,
                photon_energy_convention="level_energy_difference",
                include_detector_noise=False,
            ),
            neutral_snapshot=neutral_snap,
            ion_snapshot=ion_snap,
            source_bounds_m=(400e-9, 500e-9),
            sampling_fwhm_m=0.05e-9,
        )
    )
    res_x = calculate_vacuum_plasma_source(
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
                single_ionization_fraction=1.0 / 3.0,
                photon_energy_convention="level_energy_difference",
                include_detector_noise=False,
            ),
            neutral_snapshot=neutral_snap,
            ion_snapshot=ion_snap,
            source_bounds_m=(400e-9, 500e-9),
            sampling_fwhm_m=0.05e-9,
        )
    )
    assert res_r.assumptions.line_ion_density_m3 == pytest.approx(5.0e19, rel=1e-12)
    np.testing.assert_allclose(
        res_r.radiance.emergent_density_W_m2_sr_m,
        res_x.radiance.emergent_density_W_m2_sr_m,
        rtol=1e-13,
        atol=0.0,
    )
