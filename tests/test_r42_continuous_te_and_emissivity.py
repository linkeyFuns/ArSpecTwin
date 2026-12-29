# ruff: noqa: E501
"""Tests for R4.2 Stage 1: continuous Te, emissivity, batch version binding, FacBackend UTF-8."""

from __future__ import annotations

import json
import math
import subprocess
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

from arspectwin.atomic.data_hub.fac_backend import FacBackend
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.kinetics.continuous_temperature import evaluate_dataset_processes
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.cr_research import (
    CRForwardOptions,
    CRResearchRequest,
    CRStandardCase,
    LoadedCRResearchModel,
    cr_spectrum_identities,
    run_cr_research_spectrum,
)
from scripts.r4_forward_batch import run_batch


def _synthetic_dataset() -> AtomicKineticDataset:
    src = SourceRecord(
        source_id="syn-src", source_version="v1", access_date=date(2026, 12, 29),
        source_hash=f"sha256:{'0' * 64}", license_status="unknown",
    )
    levels = (
        AtomicLevel(level_id="ArI:g", species="ArI", display_name="g", energy_eV=0.0, degeneracy=1, source_id="syn-src"),
        AtomicLevel(level_id="ArI:e", species="ArI", display_name="e", energy_eV=11.5, degeneracy=3, source_id="syn-src"),
        AtomicLevel(level_id="ArII:g", species="ArII", display_name="i", energy_eV=0.0, degeneracy=4, source_id="syn-src"),
    )
    transitions = (
        Transition(
            transition_id="rad:ArI:e->g", upper_level_id="ArI:e", lower_level_id="ArI:g",
            wavelength_nm=107.8123, wavelength_medium=WavelengthMedium.VACUUM,
            einstein_a_s=1e7, source_id="syn-src",
        ),
        Transition(
            transition_id="rad:ArI:e->g2", upper_level_id="ArI:e", lower_level_id="ArI:g",
            wavelength_nm=750.0, wavelength_medium=WavelengthMedium.VACUUM,
            einstein_a_s=2e7, source_id="syn-src",
        ),
    )
    snap = AtomicSnapshot(schema_version="1.0.0", snapshot_id="syn", sources=(src,), levels=levels, transitions=transitions)
    grid = (1.0, 2.0, 4.0)
    k_dn = (1.0e-13, 8.0e-14, 6.0e-14)
    k_up = tuple(kd * (3.0 / 1.0) * math.exp(-11.5 / t) for kd, t in zip(k_dn, grid, strict=True))
    k_ion = (1.0e-20, 5.0e-17, 1.0e-14)
    beta_tbr = tuple(
        three_body_from_ionization(k, t, ionization_energy_eV=15.7596, neutral_statistical_weight=1, ion_statistical_weight=4)
        for k, t in zip(k_ion, grid, strict=True)
    )
    procs = (
        KineticProcess(
            process_id="exc:g->e", kind="excitation", quantity="maxwellian_rate",
            from_level_id="ArI:g", to_level_id="ArI:e", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=k_up, source_id="syn-src",
        ),
        KineticProcess(
            process_id="deexc:e->g", kind="deexcitation", quantity="maxwellian_rate",
            from_level_id="ArI:e", to_level_id="ArI:g", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=k_dn, source_id="syn-src",
        ),
        KineticProcess(
            process_id="ion:g->i", kind="ionization", quantity="maxwellian_rate",
            from_level_id="ArI:g", to_level_id="ArII:g", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=k_ion, source_id="syn-src",
        ),
        KineticProcess(
            process_id="tbr:i->g", kind="recombination", quantity="maxwellian_three_body_rate",
            recombination_mechanism="three_body",
            from_level_id="ArII:g", to_level_id="ArI:g", unit="m6/s",
            axis="electron_temperature_eV", grid_eV=grid, values=beta_tbr, source_id="syn-src",
        ),
        KineticProcess(
            process_id="rr:i->g", kind="recombination", quantity="maxwellian_rate",
            recombination_mechanism="radiative",
            from_level_id="ArII:g", to_level_id="ArI:g", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=(1e-19, 7e-20, 5e-20), source_id="syn-src",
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


def test_continuous_te_exact_node_and_detailed_balance() -> None:
    ds = _synthetic_dataset()
    for policy in ("continuous_upsilon_logte_v1", "continuous_upsilon_te_v1"):
        base, _ = evaluate_dataset_processes(ds, 2.0, policy="frozen_default")
        cand, diag = evaluate_dataset_processes(ds, 2.0, policy=policy)
        assert diag["on_all_nodes"] is True
        assert [c.coefficient_si for c in cand] == pytest.approx([b.coefficient_si for b in base], rel=0, abs=0)

        off, off_diag = evaluate_dataset_processes(ds, 1.4, policy=policy)
        assert off_diag["on_all_nodes"] is False
        assert off_diag["paired_excitation_count"] == 1
        assert off_diag["paired_ionization_tbr_count"] == 1
        assert off_diag["max_exc_detailed_balance_residual"] < 1e-14
        assert off_diag["max_ion_tbr_detailed_balance_residual"] < 1e-14
        by_id = {e.process_id: e.coefficient_si for e in off}
        expected_ratio = 3.0 * math.exp(-11.5 / 1.4)
        assert by_id["exc:g->e"] / by_id["deexc:e->g"] == pytest.approx(expected_ratio, rel=1e-14)

    with pytest.raises(ValueError, match="outside continuous domain"):
        evaluate_dataset_processes(ds, 5.0, policy="continuous_upsilon_logte_v1")


def test_continuous_te_identity_separation() -> None:
    req_frozen = CRResearchRequest(
        model_id="crv13_mcelroy45_explicit_560", mode="fixed_ne", te_eV=1.0, ne_m3=1e18,
        forward=CRForwardOptions(),
    )
    req_cont = CRResearchRequest(
        model_id="crv13_mcelroy45_explicit_560", mode="fixed_ne", te_eV=1.0, ne_m3=1e18,
        forward=CRForwardOptions(), temperature_policy="continuous_upsilon_logte_v1",
    )
    assert "temperature_policy" not in req_frozen.model_dump(mode="json")
    assert cr_spectrum_identities(req_frozen, "a" * 64) != cr_spectrum_identities(req_cont, "a" * 64)


def test_emissivity_invariance_with_los() -> None:
    ds = _synthetic_dataset()
    entry = {
        "model_id": "syn_cr", "version_label": "syn-v1", "dataset_sha256": "a" * 64,
        "state_roles": {"low_state_ids": ["ArI:g", "ArI:e"], "explicit_high_state_ids": [], "high_superlevel_state_ids": []},
        "supported_modes": ["fixed_ne", "quasineutral"],
        "model_scope": "full_coupled_cr",
    }
    loaded = LoadedCRResearchModel(entry=entry, dataset=ds, resolution_mode="synthetic", load_s=0.0)
    r1 = run_cr_research_spectrum(
        CRResearchRequest(model_id="syn_cr", mode="fixed_ne", te_eV=1.5, ne_m3=1e17, los_m=0.01,
                          min_nm=749.0, max_nm=751.0, forward=CRForwardOptions(),
                          temperature_policy="continuous_upsilon_logte_v1"),
        loaded=loaded,
    )
    r2 = run_cr_research_spectrum(
        CRResearchRequest(model_id="syn_cr", mode="fixed_ne", te_eV=1.5, ne_m3=1e17, los_m=0.10,
                          min_nm=749.0, max_nm=751.0, forward=CRForwardOptions(),
                          temperature_policy="continuous_upsilon_logte_v1"),
        loaded=loaded,
    )
    assert r1.forward is not None and r2.forward is not None
    assert r1.forward.emissivity_W_m3_sr_nm is not None
    assert r2.forward.emissivity_W_m3_sr_nm is not None
    np.testing.assert_allclose(r1.forward.emissivity_W_m3_sr_nm, r2.forward.emissivity_W_m3_sr_nm, rtol=1e-13)
    np.testing.assert_allclose(np.asarray(r2.theory_radiance_W_m2_sr_nm), 10.0 * np.asarray(r1.theory_radiance_W_m2_sr_nm), rtol=1e-13)
    assert r1.applicability_status == "CONTINUOUS_TE_RESEARCH_CANDIDATE_OFFGRID"


def test_batch_rejects_mismatched_implementation_version(tmp_path: Path) -> None:
    case = CRStandardCase(
        case_id="c1", label="test",
        request=CRResearchRequest(model_id="crv12_306state", mode="fixed_ne", te_eV=2.0, ne_m3=1e17),
    )
    fake_registry = {"models": [{"model_id": "crv12_306state", "dataset_sha256": "b" * 64}]}
    with patch("scripts.r4_forward_batch.load_registry", return_value=fake_registry), \
         patch("scripts.r4_forward_batch.load_cr_research_model") as mock_load, \
         patch("scripts.r4_forward_batch.run_cr_research_spectrum") as mock_run:
        mock_load.return_value = SimpleNamespace(entry={"model_id": "crv12_306state"})
        mock_run.return_value = SimpleNamespace(
            model_dump_json=lambda: "{}",
            condition_identity="cid", observation_identity="oid",
            forward=None, applicability_status="ok", failed_criteria=[],
            solver_acceptance={}, timings_s={},
        )
        ledger = run_batch([case], tmp_path, tmp_path / "out")
        assert ledger["c1"]["status"] == "completed"
        job_id = ledger["c1"]["job_id"]
        receipt_path = tmp_path / "out" / f"{job_id}.receipt.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["implementation_version"] = "old-version"
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        ledger2 = run_batch([case], tmp_path, tmp_path / "out")
        assert ledger2["c1"]["status"] == "failed"
        assert "implementation version" in ledger2["c1"]["error"]


def test_fac_backend_check_env_handles_none_streams() -> None:
    backend = FacBackend()
    fake = subprocess.CompletedProcess(args=["wsl"], returncode=1, stdout=None, stderr=None)
    with patch("arspectwin.atomic.data_hub.fac_backend.subprocess.run", return_value=fake):
        env = backend.check_env()
    assert env["available"] is False
    assert env["stdout"] == ""
    assert env["stderr"] == ""
