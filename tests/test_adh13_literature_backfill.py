# ruff: noqa: E501
"""ADH-13 literature/print backfill tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from arspectwin.atomic.data_hub import DataWorkbench, LiteratureRegistry
from arspectwin.atomic.data_hub.adapters import parse_asset

ROOT = Path(__file__).resolve().parents[1]


def test_literature_registry_schema_and_queries() -> None:
    registry = LiteratureRegistry(ROOT)
    summary = registry.summary()
    assert summary["source_count"] == 11
    assert summary["kind_counts"]["report"] == 5
    assert summary["kind_counts"]["print_compilation"] == 2
    assert summary["kind_counts"]["database"] == 1
    assert summary["kind_counts"]["database_portal"] == 1
    assert summary["kind_counts"]["book"] == 1
    assert summary["kind_counts"]["book_appendix_online"] == 1
    assert len(registry.query(kind="report")) == 5
    assert len(registry.query(integration_state="print_candidate_ingested")) == 1
    assert len(registry.query(integration_state="external_link_only")) == 2
    assert registry.get("nifs_data_072_ar_bibliography").access_status == "local_pdf_scanned_no_text_layer"
    assert registry.get("hitran_database").url == "https://hitran.org/"
    assert registry.get("wiley_ochkin_appendix_h").access_status == "link_redirected_not_direct"
    assert any(item["source_id"] == "nifs_data_051_electron_ionization_1998" for item in summary["local_files"])


def test_workbench_literature_sources_and_status(tmp_path: Path) -> None:
    workbench = DataWorkbench(ROOT)
    payload = workbench.literature_sources(kind="report")
    assert payload["query"]["result_count"] == 5
    assert payload["summary"]["source_count"] == 11
    status = workbench.status(tmp_path / "missing.json")
    assert status["literature_sources"]["source_count"] == 11
    assert status["literature_sources"]["kind_counts"]["report"] == 5


@pytest.mark.local_raw_data
@pytest.mark.local_processed_data
def test_ochkin_print_asset_adapter_and_quality() -> None:
    workbench = DataWorkbench(ROOT)
    asset = workbench.registry.get("ochkin_table5p3_ar1_metastable")
    bundle = parse_asset(ROOT, asset)
    assert bundle.summary.adapter == "ochkin_print_table_csv"
    assert bundle.summary.transitions == 13
    assert len(bundle.transitions) == 13
    assert all(item.wavelength_nm and item.wavelength_nm > 0 for item in bundle.transitions)
    assert all(item.einstein_a_s and item.einstein_a_s > 0 for item in bundle.transitions)
    report = workbench.gate.evaluate(asset, bundle)
    assert report.passed is True
    assert report.state == "pending_verification"
    assert report.production_admission is False
    assert asset.redistribution_allowed is False
    assert asset.license_status == "copyrighted_book_local_research_transcription_only"


def test_adh13_summary_and_snapshot() -> None:
    path = ROOT / "docs/ADH_13_LITERATURE_BACKFILL_SUMMARY.json"
    if not path.is_file():
        pytest.skip("ADH-13 summary not generated locally")
    summary = json.loads(path.read_text(encoding="utf-8"))
    assert summary["research_only"] is True
    assert summary["production_admission"] is False
    assert summary["literature_registry"]["source_count"] == 11
    assert summary["print_candidate_ingest"]["catalog_asset_count_after"] == 29
    assert summary["print_candidate_ingest"]["quality_state"] == "pending_verification"
    cross = summary["ochkin_table5p3_vs_nist_crosscheck"]
    assert cross["print_rows"] == 13
    assert cross["matched_rows"] == 11
    assert cross["unmatched_rows"] == 2
    assert cross["A_relative_difference_median"] is not None
    assert cross["A_relative_difference_max"] is not None
    assert "not baseline replacement" in cross["note"]
    assert "not performed" in summary["nifs_data_report_status"]["numeric_extraction"]
    assert "still open" in summary["gap_impact"]["GAP-P0-RECOMB-AR2-AR1"]
    snapshot = json.loads((ROOT / "docs/ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json").read_text(encoding="utf-8"))
    assert snapshot["asset_count"] == 29
    entry = next(item for item in snapshot["entries"] if item["asset_id"] == "ochkin_table5p3_ar1_metastable")
    assert entry["quality_state"] == "pending_verification"
    assert entry["category"] == "radiative_transition"
