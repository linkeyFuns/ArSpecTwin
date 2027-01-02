"""Deterministic tests for the pure-file PVDPlasmaTwin 0.1.0 <-> ArSpecTwin bridge."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from scipy.constants import Boltzmann
from typer.testing import CliRunner

from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess, KineticSpecies
from arspectwin.cli_commands import core
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, SourceRecord
from arspectwin.simulate.cr_research import LoadedCRResearchModel
from arspectwin.simulate.dcms_global import MODEL_ID
from arspectwin.simulate.pvd_bridge import (
    PVDBridgeConfig,
    PVDBridgeResult,
    parse_pvd_source_file,
    run_pvd_bridge,
)


def _three_charge_model() -> LoadedCRResearchModel:
    g, ar2, ar3 = "ArI:T01", "ArII:T01", "ArIII:T01"
    snap = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id=MODEL_ID,
        transitions=(),
        sources=(
            SourceRecord(
                source_id="synth",
                source_version="1",
                access_date=date(2027, 1, 2),
                source_hash=f"sha256:{'0' * 64}",
                license_status="unknown",
            ),
        ),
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
                level_id=ar2,
                species="ArII",
                display_name="ar2",
                energy_eV=0.0,
                degeneracy=1,
                source_id="synth",
            ),
            AtomicLevel(
                level_id=ar3,
                species="ArIII",
                display_name="ar3",
                energy_eV=0.0,
                degeneracy=1,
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
            KineticSpecies(species_id="ArIII", element="Ar", atomic_number=18, charge=2),
        ),
        processes=(
            KineticProcess(
                process_id="iz1", from_level_id=g, to_level_id=ar2, kind="ionization",
                quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV",
                grid_eV=(1.0, 2.0, 4.5), values=(1.0e-15, 2.0e-15, 8.0e-15), source_id="synth",
            ),
            KineticProcess(
                process_id="rr1", from_level_id=ar2, to_level_id=g, kind="recombination",
                recombination_mechanism="radiative", quantity="maxwellian_rate", unit="m3/s",
                axis="electron_temperature_eV", grid_eV=(1.0, 2.0, 4.5),
                values=(2.0e-15, 2.0e-15, 2.0e-15), source_id="synth",
            ),
            KineticProcess(
                process_id="iz2", from_level_id=ar2, to_level_id=ar3, kind="ionization",
                quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV",
                grid_eV=(1.0, 2.0, 4.5), values=(1.0e-16, 5.0e-16, 2.0e-15), source_id="synth",
            ),
            KineticProcess(
                process_id="rr2", from_level_id=ar3, to_level_id=ar2, kind="recombination",
                recombination_mechanism="radiative", quantity="maxwellian_rate", unit="m3/s",
                axis="electron_temperature_eV", grid_eV=(1.0, 2.0, 4.5),
                values=(1.0e-15, 1.0e-15, 1.0e-15), source_id="synth",
            ),
        ),
    )
    return LoadedCRResearchModel(
        {"model_id": MODEL_ID, "dataset_sha256": "b" * 64}, ds, "synth", 0.0
    )


def test_pvd_bridge_lossless_ar3_envelope_and_multi_zone(tmp_path: Path) -> None:
    model = _three_charge_model()
    req_file = tmp_path / "arspec_cr_request.json"
    req_file.write_text(
        json.dumps({
            "schema": "arspec_cr_request",
            "schema_version": "0.1.0",
            "source_state": {"state_id": "synth-2zone", "mode": "A"},
            "mapping": {"ar_star_is_spectroscopic_level": False},
            "source_provenance": {
                "discharge_credibility": {"credible_for_full_period_analysis": False}
            },
            "warnings": ["Ar* excluded"],
            "records": [
                {
                    "time_s": 0.0,
                    "zone_id": "z1",
                    "zone_volume_m3": 1.0e-3,
                    "electron_temperature_eV": 2.2,
                    "electron_density_m3": 1.0e17,
                    "gas_pressure_Pa": float(Boltzmann) * 400.0 * 1.0e18,
                    "gas_temperature_K": 400.0,
                    "absorbed_power_W": 1.5,
                    "ar_ground_m3": 8.9e17,
                    "ar_ion_m3": 1.0e17,
                    "ar_star_effective_lumped_m3": 1.0e16,
                    "uncertainty_1sigma": {
                        "electron_temperature_eV": 0.1,
                        "electron_density_m3": 1.0e16,
                    },
                },
                {
                    "time_s": 1.0e-4,
                    "zone_id": "z2",
                    "zone_volume_m3": 2.0e-3,
                    "electron_temperature_eV": 2.5,
                    "electron_density_m3": 2.0e17,
                    "gas_pressure_Pa": float(Boltzmann) * 400.0 * 1.0e18,
                    "gas_temperature_K": 400.0,
                    "absorbed_power_W": 3.0,
                    "ar_ground_m3": 8.0e17,
                    "ar_ion_m3": 2.0e17,
                    "ar_star_effective_lumped_m3": None,
                    "uncertainty_1sigma": {},
                },
            ],
        }),
        encoding="utf-8",
    )
    src = parse_pvd_source_file(req_file)
    assert len(src.records) == 2

    cfg = PVDBridgeConfig.model_validate({
        "mode": "diagnostic_forward",
        "model_id": MODEL_ID,
        "boundary": {"ion_loss_mode": "explicit_frequency", "ion_wall_loss_s": 1600.0},
        "transport_reference": "pvd bridge test",
        "spectrum": "none",
        "propagate_uncertainty": True,
    })
    res = run_pvd_bridge(src, cfg, loaded=model)
    assert len(res.records) == 2
    assert [r.zone_id for r in res.records] == ["z1", "z2"]
    r0 = res.records[0]
    assert r0.status == "ok"
    assert r0.charge_state_densities_m3 is not None
    assert r0.charge_state_densities_m3["ArIII_m3"] > 0.0
    assert r0.pvd_v01_projection is not None
    assert r0.pvd_v01_projection.ar_iii_present is True
    assert r0.pvd_v01_projection.v01_species_registry_lossless is False
    assert r0.pvd_v01_projection.extra_charge_states_m3["Ar++"] == pytest.approx(
        r0.charge_state_densities_m3["ArIII_m3"]
    )
    assert r0.nucleus_conservation_rel_err is not None and r0.nucleus_conservation_rel_err < 1.0e-12
    assert r0.uncertainty_propagation is not None
    assert "electron_temperature_eV" in r0.uncertainty_propagation
    assert "temperature_interpolation_spread" in r0.uncertainty_propagation


def test_pvd_bridge_plasma_state_manifest_and_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from arspectwin.simulate import pvd_bridge as pvd_mod

    model = _three_charge_model()
    npz_path = tmp_path / "ps.npz"
    json_path = tmp_path / "ps.json"
    np.savez_compressed(
        npz_path,
        time_s=np.array([0.0]),
        electron_density_m3=np.array([[1.0e17]]),
        electron_temperature_eV=np.array([[2.0]]),
        gas_pressure_Pa=np.array([[float(Boltzmann) * 400.0 * 1.0e18]]),
        gas_temperature_K=np.array([[400.0]]),
        absorbed_power_W=np.array([[1.0]]),
        **{
            "species/Ar": np.array([[9.0e17]]),
            "species/Ar+": np.array([[1.0e17]]),
            "species/Ar*": np.array([[5.0e15]]),
        },
    )
    json_path.write_text(
        json.dumps({
            "kind": "PlasmaState",
            "schema_version": "0.1.0",
            "state_id": "ps-synth",
            "mode": "A",
            "arrays_file": "ps.npz",
            "zones": [{"id": "bulk", "volume_m3": 1.0e-3}],
        }),
        encoding="utf-8",
    )
    cfg_path = tmp_path / "cfg.json"
    out_path = tmp_path / "out.json"
    cfg = PVDBridgeConfig.model_validate({
        "mode": "discharge_self_consistent",
        "model_id": MODEL_ID,
        "boundary": {"ion_loss_mode": "explicit_frequency", "ion_wall_loss_s": 1600.0},
        "transport_reference": "cli bridge test",
        "physics_power_template": {
            "volume_m3": 1.0e-3,
            "absorbed_power_W": 1.0,
            "power_tolerance_W": 1.0e-4,
            "elastic_model": "explicit",
            "explicit_elastic_loss_coefficient_W_m3": 0.0,
            "reference": "cli bridge",
        },
        "joint_solve": {
            "te_bracket_eV": [1.5, 4.0],
            "density_bracket_m3": [1.0e15, 1.0e18],
            "te_scan_points": 9,
            "density_scan_points": 17,
        },
        "spectrum": "none",
    })
    cfg_path.write_text(cfg.model_dump_json(), encoding="utf-8")
    monkeypatch.setattr(pvd_mod, "load_cr_research_model", lambda *a, **k: model)
    cli = CliRunner().invoke(
        core.app, ["pvd-bridge", str(json_path), str(cfg_path), "--out", str(out_path)]
    )
    assert cli.exit_code == 0, cli.output
    parsed = PVDBridgeResult.model_validate_json(out_path.read_bytes())
    assert parsed.source_format == "plasma_state_0.1.0"
    assert parsed.records[0].status == "ok"
    assert parsed.records[0].solved_te_eV is not None
    assert parsed.records[0].pvd_v01_projection is not None
    assert parsed.records[0].pvd_v01_projection.ar_iii_present is True


def test_pvd_bridge_rejects_arrays_file_traversal(tmp_path: Path) -> None:
    manifest = tmp_path / "escape.json"
    manifest.write_text(
        json.dumps({
            "kind": "PlasmaState",
            "schema_version": "0.1.0",
            "state_id": "ps-escape",
            "mode": "A",
            "arrays_file": "../escape.npz",
            "zones": [{"id": "bulk", "volume_m3": 1.0e-3}],
        }),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="escapes manifest directory"):
        parse_pvd_source_file(manifest)
