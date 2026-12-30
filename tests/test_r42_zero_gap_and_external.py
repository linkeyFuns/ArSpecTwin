# ruff: noqa: E501
"""Tests for R4.2 Stage 2: zero-gap collisional_mixing contract and external verification."""

from __future__ import annotations

from datetime import date

import pytest

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.kinetics.continuous_temperature import evaluate_dataset_processes
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, SourceRecord


def _zero_gap_dataset(*, energy_offset: float = 0.0) -> AtomicKineticDataset:
    src = SourceRecord(
        source_id="syn-src", source_version="v1", access_date=date(2026, 12, 29),
        source_hash=f"sha256:{'0' * 64}", license_status="unknown",
    )
    levels = (
        AtomicLevel(level_id="ArII:a", species="ArII", display_name="a", energy_eV=15.0, degeneracy=8, source_id="syn-src"),
        AtomicLevel(level_id="ArII:b", species="ArII", display_name="b", energy_eV=15.0 + energy_offset, degeneracy=10, source_id="syn-src"),
    )
    snap = AtomicSnapshot(schema_version="1.0.0", snapshot_id="syn-zg", sources=(src,), levels=levels, transitions=())
    grid = (1.0, 2.0, 4.0)
    k_ab = (1.0e-13, 7.0e-14, 5.0e-14)
    k_ba = tuple(k * (8.0 / 10.0) for k in k_ab)
    procs = (
        KineticProcess(
            process_id="mix:a->b", kind="collisional_mixing", quantity="maxwellian_rate",
            from_level_id="ArII:a", to_level_id="ArII:b", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=k_ab, source_id="syn-src",
        ),
        KineticProcess(
            process_id="mix:b->a", kind="collisional_mixing", quantity="maxwellian_rate",
            from_level_id="ArII:b", to_level_id="ArII:a", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=grid, values=k_ba, source_id="syn-src",
        ),
    )
    species = (KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),)
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1", origin="synthetic",
        snapshot=snap, species=species, processes=procs,
    )


def test_zero_gap_collisional_mixing_contract_and_detailed_balance() -> None:
    ds = _zero_gap_dataset(energy_offset=0.0)
    evals, diag = evaluate_dataset_processes(ds, 1.5, policy="continuous_upsilon_logte_v1")
    assert diag["paired_zero_gap_count"] == 1
    assert diag["max_exc_detailed_balance_residual"] < 1e-14
    by_id = {e.process_id: e.coefficient_si for e in evals}
    assert by_id["mix:b->a"] / by_id["mix:a->b"] == pytest.approx(8.0 / 10.0, rel=1e-14)

    with pytest.raises(ValueError, match="equal-energy levels"):
        _zero_gap_dataset(energy_offset=0.1)


def test_r42_candidates_registered_without_inheriting_primary_domain() -> None:
    from arspectwin.simulate.cr_research import (
        DEFAULT_CR_MODEL_ID,
        MCELROY45_R42_T03_MODEL_ID,
        MCELROY250_R42_ZERO_GAP_MODEL_ID,
        list_cr_research_models,
    )

    catalog = list_cr_research_models()
    assert catalog.default_model_id == DEFAULT_CR_MODEL_ID == "crv12_306state"
    by_id = {entry.model_id: entry for entry in catalog.models}

    for model_id, expected_levels, expected_processes, expected_modes in (
        (MCELROY250_R42_ZERO_GAP_MODEL_ID, 250, 62250, ["fixed_ne"]),
        (MCELROY45_R42_T03_MODEL_ID, 560, 260089, ["fixed_ne", "quasineutral"]),
    ):
        assert model_id in by_id
        entry = by_id[model_id]
        assert entry.level_count == expected_levels
        assert entry.process_count == expected_processes
        assert entry.supported_modes == expected_modes
        assert entry.temperature_nodes_eV is not None
        assert len(entry.temperature_nodes_eV) == 15
        assert entry.evidence_summary is None
        assert entry.production_admission is False

