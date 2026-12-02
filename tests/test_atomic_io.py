from __future__ import annotations

from pathlib import Path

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
