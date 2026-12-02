"""Inventory is evidence of absent local channels, not manufactured rate values."""

import csv
import json
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/lxcat_puech_ar_complete_20260911.txt"
META = ROOT / "data/manifests/lxcat_puech_ar_complete_20260911.yaml"
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
CANDIDATES = ROOT / "data/manifests/ar_i_stepwise_source_candidates_stage156_v0.1.0.yaml"


pytestmark = pytest.mark.local_raw_data


def workflow():
    return import_module("workflows.build_m2_stepwise_input_audit_units")


def test_audit_keeps_40_ground_excitations_separate_from_40_possible_stepwise_pairs(tmp_path):
    out = tmp_path / "audit"
    result = workflow().build(RAW, META, ATOMIC, CANDIDATES, out)
    assert result["status"] == "completed"
    data = json.loads((out / "source-audit.json").read_text(encoding="utf-8"))
    assert data["local_processes"] == 42
    assert data["local_ground_excitation_processes"] == 40
    assert data["local_verified_stepwise_pairs"] == 0
    assert data["possible_stepwise_pairs"] == 40
    assert data["stepwise_physics_ready"] is False
    assert (
        result["population_solves"]
        == result["new_rate_averages"]
        == result["spectra_generated"]
        == 0
    )
    assert (out / "rate-template.csv").read_text(encoding="utf-8").count("\n") == 1
    assert workflow().inspect(out)["status"] == "completed"
    with pytest.raises(FileExistsError):
        workflow().build(RAW, META, ATOMIC, CANDIDATES, out)
    (out / "state-pairs.csv").write_text("bad", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        workflow().inspect(out)


def test_changed_local_cross_sections_rejected_before_output(tmp_path):
    raw = tmp_path / "changed.txt"
    raw.write_bytes(RAW.read_bytes() + b"\n")
    out = tmp_path / "absent"
    with pytest.raises(ValueError, match="source"):
        workflow().build(raw, META, ATOMIC, CANDIDATES, out)
    assert not out.exists()


def test_new_audit_cannot_be_nested_in_frozen_atomic_bundle():
    out = ATOMIC.parent / "forbidden"
    with pytest.raises(ValueError):
        workflow().build(RAW, META, ATOMIC, CANDIDATES, out)
    assert not out.exists()


def test_elastic_mass_ratio_is_not_exported_as_an_energy_threshold(tmp_path):
    out = tmp_path / "audit"
    workflow().build(RAW, META, ATOMIC, CANDIDATES, out)
    with (out / "local-processes.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    elastic = next(row for row in rows if row["collision_type"] == "ELASTIC")
    assert elastic["threshold_eV"] == ""
    assert float(elastic["electron_to_atom_mass_ratio"]) == 1.36e-5
    excitation = next(row for row in rows if row["collision_type"] == "EXCITATION")
    assert float(excitation["threshold_eV"]) == 11.548
    assert excitation["electron_to_atom_mass_ratio"] == ""
