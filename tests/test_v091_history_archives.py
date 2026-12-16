"""V09.1-E API tests for the unified versioned read-only historical archive reader."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.history_reader import HistoricalArchiveReaderService
from backend.main import create_app


def test_history_reader_handles_missing_root_gracefully(tmp_path: Path) -> None:
    """Read-only contract: missing reports/ root returns HTTP 200 shape with available=False."""
    reader = HistoricalArchiveReaderService(tmp_path / "nonexistent-reports")
    catalog = reader.list_archives()
    assert catalog.available is False
    assert catalog.total_archives == 0
    assert catalog.reason is not None


def test_history_reader_preserves_missing_fields_as_none_and_blocks_traversal(
    tmp_path: Path,
) -> None:
    """Historical reader never fabricates missing fields and blocks path traversal."""
    root = tmp_path / "reports"
    m2_dir = root / "m2_radiative_coverage_test"
    m2_dir.mkdir(parents=True)
    (m2_dir / "manifest.json").write_text(
        json.dumps({"schema_version": "0.1.0", "notes": "historical"}),
        encoding="utf-8",
    )
    (m2_dir / "metrics.csv").write_text("k,v\n1,2\n", encoding="utf-8")

    bare_dir = root / "m7_ar_i_m1_bare"
    bare_dir.mkdir(parents=True)
    (bare_dir / "notes.txt").write_text("bare historical artifact", encoding="utf-8")

    reader = HistoricalArchiveReaderService(root)
    cat = reader.list_archives()
    assert cat.available is True
    assert cat.total_archives == 2
    by_id = {a.archive_id: a for a in cat.archives}
    assert by_id["m2_radiative_coverage_test"].category == "m2_historical"
    assert by_id["m2_radiative_coverage_test"].schema_version == "0.1.0"
    assert by_id["m2_radiative_coverage_test"].model_version is None  # never fabricated
    assert by_id["m7_ar_i_m1_bare"].category == "m1_historical"
    assert by_id["m7_ar_i_m1_bare"].manifest_file is None
    assert by_id["m7_ar_i_m1_bare"].schema_version is None

    detail = reader.inspect_archive("m2_radiative_coverage_test")
    assert detail.manifest_preview == {"schema_version": "0.1.0", "notes": "historical"}
    assert detail.manifest_sha256 is not None and detail.manifest_sha256.startswith("sha256:")
    assert {f.relative_name for f in detail.files} == {"manifest.json", "metrics.csv"}

    # Path traversal blocked
    try:
        reader.resolve_file("m2_radiative_coverage_test", "../m7_ar_i_m1_bare/notes.txt")
        raise AssertionError("expected traversal rejection")
    except ValueError:
        pass


def test_history_routes_end_to_end() -> None:
    """Live FastAPI /api/history/archives endpoints work read-only over repo reports/."""
    client = TestClient(create_app())
    resp = client.get("/api/history/archives")
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["read_only"] is True
    assert payload["reader_version"] == "v091_readonly_v1"
    if payload["available"] and payload["total_archives"] > 0:
        first_id = payload["archives"][0]["archive_id"]
        det = client.get(f"/api/history/archives/{first_id}")
        assert det.status_code == 200, det.text
        assert det.json()["summary"]["archive_id"] == first_id

    bad = client.get("/api/history/archives/..%2Fetc")
    assert bad.status_code in (404, 422)
