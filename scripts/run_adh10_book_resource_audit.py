# ruff: noqa: E501
"""ADH-10: audit external atomic-data resources listed in Kunze (2009) Appendix B.1 (metadata only)."""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

from arspectwin.atomic.data_hub import DataWorkbench, ResourceCatalog
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.data_hub.resources import GAP_RESOURCE_LINKS
from scripts.akd_common import ROOT, new_run_dir, write_json

TRACKED_SUMMARY = ROOT / "docs/ADH_10_BOOK_ATOMIC_DATA_RESOURCES_SUMMARY.json"
TRACKED_SNAPSHOT = ROOT / "docs/ADH_EXTERNAL_RESOURCES_SNAPSHOT.json"


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("adh10", run_id)
    workbench = DataWorkbench(ROOT)
    catalog = ResourceCatalog(ROOT)
    registry_ids = {asset.asset_id for asset in workbench.registry.all_assets()}
    summary = catalog.summary()
    resources = catalog.all_resources()
    linked_rows: list[dict[str, Any]] = []
    missing_links: list[dict[str, str]] = []
    for resource in resources:
        present = [aid for aid in resource.linked_asset_ids if aid in registry_ids]
        missing = [aid for aid in resource.linked_asset_ids if aid not in registry_ids]
        linked_rows.append(
            {
                "resource_id": resource.resource_id,
                "book_order": resource.book_order,
                "access_status": resource.access_status,
                "integration_state": resource.integration_state,
                "http_status": resource.http_status,
                "current_url": resource.current_url,
                "final_url": resource.final_url,
                "linked_asset_count": len(resource.linked_asset_ids),
                "linked_assets_present": present,
                "linked_assets_missing": missing,
            }
        )
        for asset_id in missing:
            missing_links.append({"resource_id": resource.resource_id, "asset_id": asset_id})
    query_examples = {
        "reachable": [r.resource_id for r in catalog.query(access_status="reachable")],
        "restricted": [r.resource_id for r in catalog.query(access_status="restricted")],
        "access_blocked": [r.resource_id for r in catalog.query(access_status="access_blocked")],
        "unavailable_at_check": [r.resource_id for r in catalog.query(access_status="unavailable_at_check")],
        "linked_local_assets": [r.resource_id for r in catalog.query(integration_state="linked_local_assets")],
        "partial_local_ingest": [r.resource_id for r in catalog.query(integration_state="partial_local_ingest")],
        "catalog_only": [r.resource_id for r in catalog.query(integration_state="catalog_only")],
        "bibliography": [r.resource_id for r in catalog.query(category="bibliography")],
    }
    gap_candidates = {
        gap_id: [
            {
                "resource_id": r.resource_id,
                "book_name": r.book_name,
                "access_status": r.access_status,
                "integration_state": r.integration_state,
                "current_url": r.current_url,
                "recommended_action": r.recommended_action,
            }
            for r in catalog.for_gap(gap_id)
        ]
        for gap_id in GAP_RESOURCE_LINKS
    }
    full_snapshot = {
        "schema_version": "adh-external-resources-snapshot/1.0.0",
        "research_only": True,
        "production_admission": False,
        "metadata_only": True,
        "note": "Public book resource list and access/verification metadata only; no copyrighted book text or restricted raw values embedded.",
        "manifest": RESOURCE_MANIFEST_REL,
        "manifest_sha256": sha256_file(ROOT / RESOURCE_MANIFEST_REL),
        **summary,
    }
    write_json(TRACKED_SNAPSHOT, full_snapshot)
    write_json(output_dir / "adh10_external_resources_full.json", full_snapshot)
    write_json(output_dir / "adh10_resource_query_examples.json", query_examples)
    write_json(output_dir / "adh10_gap_resource_candidates.json", gap_candidates)
    verdict = {
        "resources_listed_in_book_appendix_B1": 9,
        "reachable_at_check": len(query_examples["reachable"]),
        "restricted": len(query_examples["restricted"]),
        "access_blocked": len(query_examples["access_blocked"]),
        "unavailable_at_check": len(query_examples["unavailable_at_check"]),
        "linked_local_assets_resources": len(query_examples["linked_local_assets"]),
        "partial_local_ingest_resources": len(query_examples["partial_local_ingest"]),
        "catalog_only_resources": len(query_examples["catalog_only"]),
        "linked_asset_count_total": sum(row["linked_asset_count"] for row in linked_rows),
        "missing_linked_assets": missing_links,
        "new_numerical_data_ingested_this_round": 0,
        "note": "This round adds resource metadata/access verification only; no restricted or copyrighted data downloaded or embedded.",
    }
    result = {
        "milestone": "ADH-10 Kunze Appendix B.1 atomic-data resource audit and lightweight registry",
        "date": "2026-12-24",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "book": summary["book"],
        "manifest_path": RESOURCE_MANIFEST_REL,
        "manifest_sha256": sha256_file(ROOT / RESOURCE_MANIFEST_REL),
        "resource_rows": linked_rows,
        "query_examples": query_examples,
        "gap_resource_candidates": gap_candidates,
        "verdict": verdict,
        "tracked_snapshot": TRACKED_SNAPSHOT.relative_to(ROOT).as_posix(),
        "local_run_root": output_dir.relative_to(ROOT).as_posix(),
    }
    write_json(output_dir / "summary.json", result)
    write_json(TRACKED_SUMMARY, result)
    return result


RESOURCE_MANIFEST_REL = "data/manifests/adh10_book_atomic_data_resources_v1.0.0.yaml"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    result = run_study(args.run_id)
    print(json.dumps({
        "run_id": result["run_id"],
        "output_root": result["output_root"],
        "elapsed_s": result["elapsed_s"],
        "verdict": result["verdict"],
        "gap_candidates": {k: [v["resource_id"] for v in vals] for k, vals in result["gap_resource_candidates"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
