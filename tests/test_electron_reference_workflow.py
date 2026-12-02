"""Exercise real artifact creation with synthetic, rights-marked source files."""

import csv
import importlib
import json

import pytest
import yaml
from test_lxcat_parser import SYNTHETIC_LXCAT, _atomic

from arspectwin.atomic import write_atomic_snapshot_yaml
from arspectwin.atomic.io import file_sha256


def workflow():
    return importlib.import_module("workflows.build_m2_electron_reference")


def files(tmp_path):
    raw = tmp_path / "cross-sections.txt"
    raw.write_text(
        SYNTHETIC_LXCAT.replace("2.000000e+0  1.000000e-20", "1.000000e+2  1.000000e-20"),
        encoding="utf-8",
    )
    atomic = tmp_path / "atomic.yaml"
    write_atomic_snapshot_yaml(_atomic(), atomic)
    metadata = tmp_path / "source.yaml"
    metadata.write_text(
        yaml.safe_dump(
            {
                "source": {"database": "synthetic test database", "retrieval_date": "2026-09-11"},
                "raw_artifact": {"sha256": file_sha256(raw).removeprefix("sha256:")},
                "rights": {"redistribution_allowed": False, "commercial_use_allowed": False},
                "review_status": "synthetic_only_pending_review",
            }
        ),
        encoding="utf-8",
    )
    return raw, atomic, metadata


def test_reference_artifact_retains_units_grid_diagnostics_and_input_identity(tmp_path):
    raw, atomic, metadata = files(tmp_path)
    before = tuple(p.read_bytes() for p in (raw, atomic, metadata))
    out = tmp_path / "new"
    result = workflow().build(raw, atomic, metadata, out, temperatures_eV=(1.0, 3.0, 5.0))
    assert result["status"] == "completed"
    assert result["CR_solves"] == 0
    assert tuple(p.read_bytes() for p in (raw, atomic, metadata)) == before
    saved = json.loads((out / "reference-rates.json").read_text(encoding="utf-8"))
    assert saved["model"] == "assumed_Maxwellian_reference_not_BOLSIG"
    assert saved["rate_axis"] == "electron_temperature_eV"
    assert saved["rate_unit"] == "m3/s"
    assert saved["rights"]["redistribution_allowed"] is False
    assert saved["tail_rate_error_bounded"] is False
    assert saved["reduced_field_Td"] is None
    assert len(saved["processes"]) == 1
    assert len(saved["rows"]) == 3
    rows = list(csv.DictReader((out / "rate-coefficients.csv").open(encoding="utf-8")))
    assert len(rows) == 3
    assert all(float(row["rate_coefficient_m3_s"]) > 0 for row in rows)
    assert (out / "rate-reference.png").is_file()
    assert not list(out.glob("*.yaml"))  # not importable as a fake BOLSIG rate snapshot
    with pytest.raises(FileExistsError):
        workflow().build(raw, atomic, metadata, out)
    (out / "rate-coefficients.csv").write_text("tampered", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        workflow().inspect(out)


def test_wrong_raw_identity_rejected_before_output(tmp_path):
    raw, atomic, metadata = files(tmp_path)
    raw.write_bytes(raw.read_bytes() + b"\n")
    out = tmp_path / "absent"
    with pytest.raises(ValueError, match="identity"):
        workflow().build(raw, atomic, metadata, out)
    assert not out.exists()


def test_database_display_suffix_does_not_override_pinned_source_identity(tmp_path):
    raw, atomic, metadata = files(tmp_path)
    raw.write_text(
        raw.read_text(encoding="utf-8").replace(
            "DATABASE:         synthetic test database", "DATABASE:         Puech database"
        ),
        encoding="utf-8",
    )
    spec = yaml.safe_load(metadata.read_text(encoding="utf-8"))
    spec["source"]["database"] = "Puech"
    spec["raw_artifact"]["sha256"] = file_sha256(raw).removeprefix("sha256:")
    metadata.write_text(yaml.safe_dump(spec), encoding="utf-8")
    result = workflow().build(raw, atomic, metadata, tmp_path / "new", temperatures_eV=(2.0,))
    assert result["status"] == "completed"


def test_different_contributor_name_still_rejected_with_matching_raw_hash(tmp_path):
    raw, atomic, metadata = files(tmp_path)
    spec = yaml.safe_load(metadata.read_text(encoding="utf-8"))
    spec["source"]["database"] = "different contributor"
    metadata.write_text(yaml.safe_dump(spec), encoding="utf-8")
    with pytest.raises(ValueError, match="database identity"):
        workflow().build(raw, atomic, metadata, tmp_path / "absent")
    assert not (tmp_path / "absent").exists()


def test_nested_frozen_result_is_not_modified(tmp_path):
    raw, atomic, metadata = files(tmp_path)
    frozen = tmp_path / "old"
    frozen.mkdir()
    marker = frozen / "old.manifest.json"
    marker.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="frozen"):
        workflow().build(raw, atomic, metadata, frozen / "child")
    assert not (frozen / "child").exists()
    assert marker.read_text(encoding="utf-8") == "{}"


@pytest.mark.parametrize("temperatures", [(10.0,), (2.0, 1.0), (), (float("nan"),)])
def test_bad_or_uncovered_temperature_request_creates_no_result(tmp_path, temperatures):
    raw, atomic, metadata = files(tmp_path)
    out = tmp_path / "absent"
    with pytest.raises(ValueError):
        workflow().build(raw, atomic, metadata, out, temperatures_eV=temperatures)
    assert not out.exists()
