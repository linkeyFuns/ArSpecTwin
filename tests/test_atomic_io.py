from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from arspectwin.atomic import file_sha256, load_atomic_snapshot

SYNTHETIC_YAML = """\
schema_version: 1.0.0
snapshot_id: synthetic-test-snapshot
sources:
  - source_id: synthetic-test-source
    source_version: test-only
    access_date: 2026-09-11
    source_hash: sha256:0000000000000000000000000000000000000000000000000000000000000000
    license_status: reviewed
levels:
  - level_id: lower
    species: synthetic-test-species
    display_name: lower
    energy_eV: 0.0
    degeneracy: 1
    source_id: synthetic-test-source
  - level_id: upper
    species: synthetic-test-species
    display_name: upper
    energy_eV: 1.0
    degeneracy: 3
    source_id: synthetic-test-source
transitions:
  - transition_id: synthetic-line
    upper_level_id: upper
    lower_level_id: lower
    wavelength_nm: 1000.0
    wavelength_medium: vacuum
    einstein_a_s: 1.0
    source_id: synthetic-test-source
"""


def test_load_atomic_snapshot_returns_content_identity(tmp_path: Path) -> None:
    path = tmp_path / "synthetic.yaml"
    path.write_text(SYNTHETIC_YAML, encoding="utf-8")
    loaded = load_atomic_snapshot(path)
    assert loaded.snapshot.snapshot_id == "synthetic-test-snapshot"
    assert loaded.file_hash == file_sha256(path)
    assert loaded.file_hash.startswith("sha256:")
    assert loaded.integrity_status == "unchecked"
    assert loaded.expected_sha256 is None


@pytest.mark.parametrize("prefix", ["", "sha256:"])
def test_expected_identity_checks_exact_bytes(tmp_path: Path, prefix: str) -> None:
    path = tmp_path / "synthetic.yaml"
    raw = SYNTHETIC_YAML.replace("\n", "\r\n").encode("utf-8")
    path.write_bytes(raw)
    expected = hashlib.sha256(raw).hexdigest()
    loaded = load_atomic_snapshot(path, expected_sha256=prefix + expected)
    assert loaded.integrity_status == "verified"
    assert loaded.expected_sha256 == loaded.file_hash == "sha256:" + expected
    assert path.read_bytes() == raw
    path.write_bytes(raw + b"\r\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        load_atomic_snapshot(path, expected_sha256=prefix + expected)


@pytest.mark.parametrize("expected", ["", "bad", "sha256:" + "z" * 64, "x" * 63])
def test_invalid_expected_hash_is_not_treated_as_unchecked(tmp_path: Path, expected: str) -> None:
    path = tmp_path / "synthetic.yaml"
    path.write_text(SYNTHETIC_YAML, encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        load_atomic_snapshot(path, expected_sha256=expected)


def test_load_parses_and_hashes_one_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "synthetic.yaml"
    original = SYNTHETIC_YAML.encode("utf-8")
    path.write_bytes(original)
    from arspectwin.atomic import io

    original_parse = io.yaml.safe_load

    def replace_after_read(payload):
        path.write_text(
            SYNTHETIC_YAML.replace("synthetic-test-snapshot", "changed"), encoding="utf-8"
        )
        return original_parse(payload)

    monkeypatch.setattr(io.yaml, "safe_load", replace_after_read)
    loaded = load_atomic_snapshot(path)
    assert loaded.snapshot.snapshot_id == "synthetic-test-snapshot"
    assert loaded.file_hash == "sha256:" + hashlib.sha256(original).hexdigest()


def test_cross_section_loader_binds_content_identity(tmp_path: Path) -> None:
    from test_lxcat_parser import SYNTHETIC_LXCAT

    from arspectwin.atomic import load_cross_section_snapshot

    path = tmp_path / "synthetic-lxcat.txt"
    content = SYNTHETIC_LXCAT.encode("utf-8")
    path.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    loaded = load_cross_section_snapshot(path, expected_sha256=digest)
    assert loaded.integrity_status == "verified"
    assert loaded.file_hash == "sha256:" + digest
    assert len(loaded.dataset.processes) == 2
    assert load_cross_section_snapshot(path).integrity_status == "unchecked"
    path.write_bytes(content + b"changed\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        load_cross_section_snapshot(path, expected_sha256=digest)


@pytest.mark.parametrize("payload", ["[]", "null", "schema_version: 2.0.0\nsnapshot_id: no"])
def test_rejects_unknown_format_or_nonmapping(tmp_path: Path, payload: str) -> None:
    path = tmp_path / "invalid.yaml"
    path.write_text(payload, encoding="utf-8")
    with pytest.raises(ValueError):
        load_atomic_snapshot(path)
