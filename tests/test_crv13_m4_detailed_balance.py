# ruff: noqa: E501
"""Data-independent and model-level checks for evaluation-temperature detailed-balance reconstruction (CR v1.3 M4-04)."""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

import pytest

from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess, KineticSpecies
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from arspectwin.kinetics.detailed_balance_evaluation import (
    find_detailed_balance_pairs,
    solve_cr_condition_detailed_balance,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ID = "synthetic-m4-db"
GRID = (1.0, 2.0, 3.0)


def _two_level_dataset(*, consistent: bool = True, gap_eV: float = 1.5) -> AtomicKineticDataset:
    g_low, g_up = 1, 3
    k_exc = (2.0e-14, 2.5e-14, 3.0e-14)
    k_deexc = tuple((g_low / g_up) * math.exp(gap_eV / t) * k for t, k in zip(GRID, k_exc, strict=True))
    if not consistent:
        k_deexc = (k_deexc[0] * 2.0, k_deexc[1] * 0.5, k_deexc[2] * 1.5)

    def _proc(process_id: str, frm: str, to: str, kind: str, values: tuple[float, ...]) -> KineticProcess:
        return KineticProcess.model_validate({
            "process_id": process_id, "from_level_id": frm, "to_level_id": to, "kind": kind,
            "recombination_mechanism": None, "quantity": "maxwellian_rate", "unit": "m3/s",
            "axis": "electron_temperature_eV", "grid_eV": GRID, "density_grid_m3": (),
            "values": values, "source_id": SOURCE_ID, "applicability": None, "uncertainty": None,
        })

    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1", origin="synthetic",
        species=(KineticSpecies(species_id="synthetic-X", element="X", atomic_number=1, charge=0),),
        snapshot=AtomicSnapshot(
            schema_version="1.0.0", snapshot_id="synthetic-m4-db",
            sources=(SourceRecord(source_id=SOURCE_ID, source_version="1", access_date=date(2026, 12, 26), source_hash="sha256:" + "b" * 64, license_status=LicenseStatus.REVIEWED),),
            levels=(
                AtomicLevel(level_id="g", species="synthetic-X", energy_eV=0.0, degeneracy=g_low, display_name="g", source_id=SOURCE_ID),
                AtomicLevel(level_id="e", species="synthetic-X", energy_eV=gap_eV, degeneracy=g_up, display_name="e", source_id=SOURCE_ID),
            ),
            transitions=(),
        ),
        processes=(
            _proc("exc", "g", "e", "excitation", k_exc),
            _proc("deexc", "e", "g", "deexcitation", k_deexc),
        ),
    )


def _boltzmann_ratio(temperature_eV: float, gap_eV: float, g_low: int, g_up: int) -> float:
    return (g_up / g_low) * math.exp(-gap_eV / temperature_eV)


def test_off_grid_detailed_balance_reconstruction_recovers_boltzmann_limit() -> None:
    dataset = _two_level_dataset()
    te_off_grid = 1.5
    default = solve_atomic_kinetic_dataset(dataset, te_eV=te_off_grid, ne_m3=1e18, total_ar_m3=1e18)
    pops_default = dict(zip(default["state_ids"], default["population_array_m3"], strict=True))
    ratio_default = pops_default["e"] / pops_default["g"]
    expected = _boltzmann_ratio(te_off_grid, 1.5, 1, 3)
    assert abs(ratio_default - expected) / expected > 1e-2  # linear interpolation at mid-node violates detailed balance
    rebuilt, info = solve_cr_condition_detailed_balance(dataset, mode="fixed_ne", te_eV=te_off_grid, ne_m3=1e18, total_ar_m3=1e18)
    assert info["consistent_pair_count"] == 1 and info["reconstructed_deexcitation_processes_at_Te"] == 1
    pops_rebuilt = dict(zip(rebuilt["state_ids"], rebuilt["population_array_m3"], strict=True))
    ratio_rebuilt = pops_rebuilt["e"] / pops_rebuilt["g"]
    assert ratio_rebuilt == pytest.approx(expected, rel=1e-10)
    assert rebuilt["solution_acceptance"]["full_matrix_residual_ok"] is True


def test_on_grid_nodes_reconstruction_matches_canonical_solver() -> None:
    dataset = _two_level_dataset()
    te_node = 2.0
    default = solve_atomic_kinetic_dataset(dataset, te_eV=te_node, ne_m3=1e18, total_ar_m3=1e18)
    rebuilt, _info = solve_cr_condition_detailed_balance(dataset, mode="fixed_ne", te_eV=te_node, ne_m3=1e18, total_ar_m3=1e18)
    assert rebuilt["population_array_m3"] == pytest.approx(default["population_array_m3"], rel=1e-12)


def test_inconsistent_pair_is_excluded_and_not_overridden() -> None:
    dataset = _two_level_dataset(consistent=False)
    pairs, info = find_detailed_balance_pairs(dataset)
    assert pairs == ()
    assert info["excluded_pair_count"] == 1 and info["excluded_reasons"].get("node_detailed_balance_deviation") == 1
    rebuilt, rebuilt_info = solve_cr_condition_detailed_balance(dataset, mode="fixed_ne", te_eV=1.5, ne_m3=1e18, total_ar_m3=1e18)
    assert rebuilt_info["reconstructed_deexcitation_processes_at_Te"] == 0


def test_aggregated_reduced_processes_are_not_blindly_overridden() -> None:
    summary_path = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
    if not summary_path.is_file():
        pytest.skip("M2 assembly summary absent")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    e20_path = ROOT / summary["models"]["M2E20_ce11_explicit"]["dataset_path"]
    r20_path = ROOT / summary["models"]["M2R20_ce11_reduced"]["dataset_path"]
    if not e20_path.is_file() or not r20_path.is_file():
        pytest.skip("local M2 datasets absent")
    e20 = AtomicKineticDataset.model_validate_json(e20_path.read_text(encoding="utf-8"))
    r20 = AtomicKineticDataset.model_validate_json(r20_path.read_text(encoding="utf-8"))
    pairs_e20, info_e20 = find_detailed_balance_pairs(e20)
    pairs_r20, info_r20 = find_detailed_balance_pairs(r20)
    assert info_e20["consistent_pair_count"] > 0
    # The statistical-weight reduced model has many aggregated effective pairs that do not satisfy pairwise node detailed balance.
    assert info_r20["excluded_pair_count"] > 0
    assert info_r20["excluded_by_category"]["aggregated_superlevel_effective"] == 606
    assert info_r20["excluded_by_category"]["pre_existing_pair"] == 498
    assert info_r20["aggregated_superlevel_pairs_reconstructed"] == 0
    assert all(not pair.deexcitation_process_id.startswith("crv13_super_reduced") for pair in pairs_r20)
    assert all(not pair.deexcitation_process_id.startswith("crv13_super_reduced") for pair in pairs_e20)
    assert len(pairs_r20) == info_r20["consistent_pair_count"] and len(pairs_e20) == info_e20["consistent_pair_count"]
