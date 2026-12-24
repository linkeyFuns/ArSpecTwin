# ruff: noqa: E501
"""ADH-10 Kunze Appendix B.1 resource registry and lightweight integration tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from arspectwin.atomic.data_hub import DataWorkbench, ResourceCatalog

ROOT = Path(__file__).resolve().parents[1]


def test_book_resource_manifest_schema_and_queries() -> None:
    catalog = ResourceCatalog(ROOT)
    summary = catalog.summary()
    assert summary["resource_count"] == 9
    assert summary["checked_date"] == "2026-12-24"
    book = summary["book"]
    assert book["title"] == "Introduction to Plasma Spectroscopy"
    assert book["author"] == "Hans-Joachim Kunze"
    assert book["year"] == 2009
    assert book["doi"] == "10.1007/978-3-642-02233-3"
    assert "B.1" in book["appendix"]
    assert "not redistributed" in book["extraction_scope"].lower() or "not redistributed" in book["local_pdf_reference"].lower()
    orders = [row["book_order"] for row in summary["resources"]]
    assert orders == list(range(1, 10))
    assert len(catalog.query(access_status="reachable")) == 6
    assert len(catalog.query(access_status="restricted")) == 1
    assert len(catalog.query(access_status="access_blocked")) == 1
    assert len(catalog.query(access_status="unavailable_at_check")) == 1
    assert {r.resource_id for r in catalog.query(integration_state="linked_local_assets")} == {"nist_asd", "open_adas"}
    assert {r.resource_id for r in catalog.query(integration_state="partial_local_ingest")} == {"nifs_database"}
    assert len(catalog.query(category="bibliography")) == 2
    stark = catalog.get("stark_b")
    assert stark.access_status == "restricted"
    assert "2027" in stark.verification_note
    assert "do not bypass" in stark.recommended_action.lower() or "do not bypass" in stark.access_or_license_note.lower()
    iaea = catalog.get("iaea_amdis")
    assert iaea.access_status == "access_blocked" and iaea.http_status == 403
    assert catalog.get("weizmann_plasma_gate").http_status == 502


def test_workbench_external_resource_and_gap_candidates() -> None:
    workbench = DataWorkbench(ROOT)
    payload = workbench.external_resources()
    assert payload["summary"]["resource_count"] == 9
    assert payload["query"]["result_count"] == 9
    reachable = workbench.external_resources(access_status="reachable")
    assert reachable["query"]["result_count"] == 6
    for row in payload["rows"]:
        assert "linked_assets_present" in row and "linked_assets_missing" in row
    gaps = workbench.gap_analysis()
    candidates = gaps["external_resource_candidates"]
    assert [r["resource_id"] for r in candidates["GAP-P0-RECOMB-AR2-AR1"]] == ["nifs_database", "iaea_amdis", "open_adas"]
    assert [r["resource_id"] for r in candidates["GAP-P1-NO-A-MAPPING-CONFLICTS"]] == ["nist_asd", "bibl_bibliography", "ads_scix"]
    assert gaps["no_parameterized_rates_from_gaps"] is True


@pytest.mark.local_raw_data
@pytest.mark.local_processed_data
def test_adh10_summary_snapshot_and_linked_assets() -> None:
    summary_path = ROOT / "docs/ADH_10_BOOK_ATOMIC_DATA_RESOURCES_SUMMARY.json"
    snapshot_path = ROOT / "docs/ADH_EXTERNAL_RESOURCES_SNAPSHOT.json"
    if not summary_path.is_file() or not snapshot_path.is_file():
        pytest.skip("ADH-10 summary/snapshot not generated locally")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    assert summary["research_only"] is True
    assert summary["production_admission"] is False
    verdict = summary["verdict"]
    assert verdict["resources_listed_in_book_appendix_B1"] == 9
    assert verdict["reachable_at_check"] + verdict["restricted"] + verdict["access_blocked"] + verdict["unavailable_at_check"] == 9
    assert verdict["reachable_at_check"] == 6
    assert verdict["new_numerical_data_ingested_this_round"] == 0
    assert verdict["missing_linked_assets"] == []
    assert len(summary["gap_resource_candidates"]) == 5
    assert snapshot["metadata_only"] is True
    assert snapshot["resource_count"] == 9
    assert len(snapshot["resources"]) == 9
    for resource in snapshot["resources"]:
        assert resource["book_url"] and resource["current_url"]
        assert resource["verification_method"]
        assert resource["access_or_license_note"]
        assert "values" not in resource
    workbench = DataWorkbench(ROOT)
    existing = {asset.asset_id for asset in workbench.registry.all_assets()}
    for resource in snapshot["resources"]:
        assert all(asset_id in existing for asset_id in resource["linked_asset_ids"])
