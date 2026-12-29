"""Exercise the R4 source audit without licensed model files."""

import csv
import gzip
import json

import pytest

from arspectwin.atomic.data_hub.registry import sha256_file
from scripts.r4_audit_model_sources import _node_balance, audit_model


@pytest.fixture
def audit_fixture(tmp_path):
    def source(source_id, status):
        return {"source_id": source_id, "source_version": "fixture", "license_status": status}

    def process(process_id, source_id, kind, start, end):
        return {
            "process_id": process_id, "source_id": source_id, "kind": kind,
            "from_level_id": start, "to_level_id": end,
            "quantity": "rate", "unit": "m3/s",
            "values": [1.23e-14], "applicability": {"temperature_min_eV": 1.0},
        }

    fixture = {
        "snapshot": {
            "sources": [
                source("openadas-adf04-ssh42", "restricted"),
                source("mcelroy-2024-ar2-adf04", "reviewed"),
                source("nist-radiative", "unknown"),
            ],
            "levels": [
                {"level_id": "A", "source_id": "nist-radiative"},
                {"level_id": "B", "source_id": "nist-radiative"},
            ],
            "transitions": [
                {
                    "transition_id": "rad", "source_id": "nist-radiative",
                    "upper_level_id": "B", "lower_level_id": "A", "einstein_a_s": 9.87e6,
                },
                {
                    "transition_id": "rad2", "source_id": "nist-radiative",
                    "upper_level_id": "B", "lower_level_id": "A", "einstein_a_s": 9.87e6,
                },
            ],
        },
        "processes": [
            process("up", "openadas-adf04-ssh42", "excitation", "A", "B"),
            process("down", "mcelroy-2024-ar2-adf04", "deexcitation", "B", "A"),
        ],
    }
    asset = tmp_path / "dataset.json"
    asset.write_text(json.dumps(fixture), encoding="utf-8")
    provenance = tmp_path / "provenance.csv"
    provenance.write_text(
        "process_id,source_id,conversion_method\n"
        "up,openadas-adf04-ssh42,fixture_conversion\n"
        "down,openadas-adf04-ssh42,fixture_conflict\n"
        "rad,nist-radiative,radiative_fixture_conversion\n",
        encoding="utf-8",
    )
    descriptor = {
        "canonical_relpath": asset.name,
        "provenance": {"sha256": sha256_file(provenance)},
    }
    model = {
        "model_id": "fixture", "role": "fixture",
        "dataset_sha256": sha256_file(asset), "process_count": 2,
    }
    dest = tmp_path / "audit"
    dest.mkdir()
    return tmp_path, dest, model, descriptor


def test_model_audit_distinguishes_source_rights_and_provenance(audit_fixture):
    root, dest, model, asset = audit_fixture
    summary = audit_model(*audit_fixture)
    assert summary["openadas_direct_counts"] == {"excitation": 1}
    assert summary["level_source_counts"] == {"nist-radiative": 2}
    assert summary["radiative_provenance_checks"] == {"matched": 1, "snapshot_source": 1}
    assert summary["provenance_rows_outside_current_records"] == 0
    assert summary["provenance_checks"] == {
        "source_conflict": 1, "matched": 1, "opposite_collision_source_mismatch": 1,
    }
    path = dest / summary["matrix_file"]
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        rows = {row["record_id"]: row for row in csv.DictReader(stream)}
    assert rows["up"]["rights_evidence"].endswith("written_agreement_unverified")
    assert rows["up"]["temperature_min_eV"] == "1.0"
    assert rows["down"]["legacy_source_status"] == "reviewed"
    assert rows["down"]["rights_evidence"] == "author_authorization_with_citation_recorded"
    assert rows["down"]["conversion_method"] == ""
    assert rows["rad"]["provenance_link"] == "matched"
    assert rows["rad"]["conversion_method"] == "radiative_fixture_conversion"
    assert rows["rad2"]["provenance_link"] == "snapshot_source"
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        text = stream.read()
    assert "1.23e-14" not in text and "9870000" not in text
    second = root / "audit-replay"
    second.mkdir()
    assert audit_model(root, second, model, asset) == summary


@pytest.mark.parametrize("member", ["dataset.json", "provenance.csv"])
def test_model_audit_rejects_unverified_bytes(audit_fixture, member):
    root = audit_fixture[0]
    with (root / member).open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(ValueError, match="registered asset digest mismatch"):
        audit_model(*audit_fixture)


def test_mixed_source_records_can_share_a_balanced_pair():
    common = {"quantity": "maxwellian_rate", "unit": "m3/s", "grid_eV": [1.0, 2.0]}
    up = {**common, "from_level_id": "A", "to_level_id": "B", "values": [2e-14, 4e-14]}
    down = {**common, "values": [1e-14, 2e-14]}
    levels = {
        "A": {"energy_eV": 0.0, "degeneracy": 1},
        "B": {"energy_eV": 0.0, "degeneracy": 2},
    }
    assert _node_balance(up, down, levels) == (2, 0.0)
    assert _node_balance(up, {**down, "grid_eV": [1.0, 3.0]}, levels) is None
