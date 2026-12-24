# ruff: noqa: E501
"""ADH-11 NIFS ALADDIN/IEEJ retrieval, ingestion and cross-check tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.adapters import parse_asset

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.local_raw_data
@pytest.mark.local_processed_data
def test_nifs_aladdin_and_ieej_adapters_and_quality() -> None:
    workbench = DataWorkbench(ROOT)
    aladdin_asset = workbench.registry.get("nifs_aladdin_ar_ionization")
    aladdin = parse_asset(ROOT, aladdin_asset)
    assert aladdin.summary.adapter == "nifs_aladdin_html"
    assert aladdin.summary.processes == 2
    assert aladdin.summary.conversion_factor_to_si == 1e-4
    ar1 = sorted(aladdin.cross_sections, key=lambda cs: cs.charge)[0]
    ar2 = sorted(aladdin.cross_sections, key=lambda cs: cs.charge)[1]
    assert ar1.species == "ArI" and ar1.charge == 0 and abs(ar1.threshold_eV - 15.8) < 0.01
    assert ar2.species == "ArII" and ar2.charge == 1 and abs(ar2.threshold_eV - 27.4) < 0.01
    for cs in aladdin.cross_sections:
        assert len(cs.energy_grid_eV) >= 40
        assert all(b > a for a, b in zip(cs.energy_grid_eV, cs.energy_grid_eV[1:], strict=False))
        assert all(v >= 0.0 for v in cs.cross_section_m2)
        assert max(cs.cross_section_m2) > 1e-22
    ieej_asset = workbench.registry.get("nifs_ieej_ar_cross_sections")
    ieej = parse_asset(ROOT, ieej_asset)
    assert ieej.summary.adapter == "nifs_ieej_ascii"
    assert ieej.summary.processes == 8
    assert ieej.summary.conversion_factor_to_si == 1e-20
    processes = {cs.process for cs in ieej.cross_sections}
    assert {"elastic", "excitation", "ionization"} <= processes
    assert len([cs for cs in ieej.cross_sections if cs.process == "excitation"]) == 6
    for asset, bundle in ((aladdin_asset, aladdin), (ieej_asset, ieej)):
        report = workbench.gate.evaluate(asset, bundle)
        assert report.passed is True
        assert report.state == "pending_verification"
        assert report.production_admission is False
        assert asset.license_status == "public_scientific_data_with_review"
        assert asset.redistribution_allowed == "review_required"


def test_adh11_summary_and_catalog_snapshot() -> None:
    summary_path = ROOT / "docs/ADH_11_NIFS_DATA_RETRIEVAL_SUMMARY.json"
    snapshot_path = ROOT / "docs/ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json"
    if not summary_path.is_file() or not snapshot_path.is_file():
        pytest.skip("ADH-11 summary/snapshot not generated locally")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["research_only"] is True
    assert summary["production_admission"] is False
    assert summary["catalog_asset_count_after"] == 28
    ref = summary["crosscheck_at_2eV"]
    assert ref["aladdin_ar1_ground_rate_m3_s"] > 0
    assert ref["aladdin_ar2_ground_rate_m3_s"] > 0
    assert ref["ieej_ar1_ionization_rate_m3_s"] > 0
    assert ref["ratio_aladdin_ar1_to_adf07"] > 0
    assert ref["ratio_ieej_ar1_to_aladdin_ar1"] > 0
    assert len(summary["crosscheck_rows"]) == 15
    assert summary["derived_candidate"]["production_admission"] is False
    assert summary["derived_candidate"]["quality_state"] == "pending_verification"
    assert any("server argument error" in note for note in summary["source_status_notes"])
    assert "not closed" in summary["gap_impact"]["GAP-P0-RECOMB-AR2-AR1"].lower()
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    assert snapshot["asset_count"] == 28
    entries = {entry["asset_id"]: entry for entry in snapshot["entries"]}
    for asset_id in ("nifs_aladdin_ar_ionization", "nifs_ieej_ar_cross_sections", "derived_nifs_ar_ionization_rates"):
        assert asset_id in entries
        assert entries[asset_id]["quality_state"] == "pending_verification"
    assert entries["nifs_aladdin_ar_ionization"]["layer"] == "raw_source"
    assert entries["nifs_ieej_ar_cross_sections"]["layer"] == "raw_source"
    assert entries["derived_nifs_ar_ionization_rates"]["layer"] == "normalized_candidate"
    external = json.loads((ROOT / "docs/ADH_EXTERNAL_RESOURCES_SNAPSHOT.json").read_text(encoding="utf-8"))
    nifs = next(resource for resource in external["resources"] if resource["resource_id"] == "nifs_database")
    assert "nifs_aladdin_ar_ionization" in nifs["linked_asset_ids"]
    assert "nifs_ieej_ar_cross_sections" in nifs["linked_asset_ids"]
    assert nifs["integration_state"] == "partial_local_ingest"
