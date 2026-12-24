"""ATM-08 physics baseline and quasineutral scan tests."""

from __future__ import annotations

import math

from arspectwin.simulate.ar_coupled_theory import ATM01Assumptions, build_atm01_dataset
from scripts.run_atm08_physics_baseline import (
    K_B,
    atomic_provenance_audit,
    find_quasineutral_root,
    gas_total_argon_density,
    pressure_from_inventory,
)


def test_ideal_gas_inventory_round_trip() -> None:
    density = gas_total_argon_density(100.0, 600.0)
    assert math.isclose(density, 100.0 / (K_B * 600.0), rel_tol=1e-15)
    assert math.isclose(pressure_from_inventory(density, 600.0), 100.0, rel_tol=1e-12)


def test_atomic_provenance_audit_counts() -> None:
    audit = atomic_provenance_audit()
    assert audit["level_counts_by_species"] == {"ArI": 15, "ArII": 8}
    assert audit["process_counts_by_kind"] == {
        "excitation": 64, "deexcitation": 64, "ionization": 10, "recombination": 14,
    }
    assert audit["aligned_stepwise_pairs"] == 34
    assert audit["aligned_mixing_pairs"] == 6
    assert audit["nist_aligned_ar_i_4p4s_transitions"] == 29
    assert audit["paschen_mapping"][0]["paschen_notation"] == "1s5"


def test_quasineutral_root_bracketed_and_inventory_failure() -> None:
    dataset = build_atm01_dataset(ATM01Assumptions())
    total_ar = gas_total_argon_density(50.0, 600.0)
    root = find_quasineutral_root(dataset, 2.0, total_ar)
    assert root["status"] == "bracketed"
    assert root["relative_mismatch"] < 1e-4
    assert 0.0 < root["ar_ii_fraction"] < 1.0
    assert root["ne_root_m3"] <= total_ar
    # Very large inventory beyond model density ceiling yields a real no-bracket record.
    huge_inventory = gas_total_argon_density(1000.0, 300.0)
    failed = find_quasineutral_root(dataset, 2.0, huge_inventory)
    assert failed["status"] == "no_bracket"
    assert failed["reason"] in ("root_above_ne_search_max", "no_quasineutral_root_in_interval")
