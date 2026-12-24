# ruff: noqa: E501
"""Book-derived external atomic-data resource registry (metadata only; no network at runtime)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

from .registry import default_root

RESOURCE_MANIFEST = Path("data/manifests/adh10_book_atomic_data_resources_v1.0.0.yaml")

GAP_RESOURCE_LINKS: dict[str, tuple[str, ...]] = {
    "GAP-P0-RECOMB-AR2-AR1": ("nifs_database", "iaea_amdis", "open_adas"),
    "GAP-P0-AR2-4D4F-IONIZATION": ("nifs_database", "iaea_amdis", "open_adas"),
    "GAP-P0-AR1-4S4P-IONIZATION": ("nifs_database", "iaea_amdis", "nist_asd"),
    "GAP-P1-AR2-487P99": ("nist_asd", "nifs_database", "open_adas"),
    "GAP-P1-NO-A-MAPPING-CONFLICTS": ("nist_asd", "bibl_bibliography", "ads_scix"),
}


@dataclass(frozen=True)
class BookReference:
    title: str
    author: str
    series: str
    year: int
    publisher: str
    isbn: str
    eisbn: str
    doi: str
    appendix: str
    local_pdf_reference: str
    extraction_scope: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ExternalResource:
    resource_id: str
    book_order: int
    book_name: str
    book_description: str
    organization: str
    book_url: str
    current_url: str
    alternate_urls: tuple[str, ...]
    category: str
    data_types: tuple[str, ...]
    access_status: str
    http_status: int | None
    final_url: str
    verification_method: str
    verification_note: str
    access_or_license_note: str
    ar_i_ii_relevance: str
    integration_state: str
    linked_asset_ids: tuple[str, ...]
    recommended_action: str
    version_observed: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ResourceCatalog:
    """Queryable registry of the atomic-data resources listed in Kunze (2009) Appendix B.1."""

    def __init__(self, root: Path | None = None, manifest_path: Path | None = None) -> None:
        self.root = default_root(root)
        self.manifest_path = Path(manifest_path) if manifest_path is not None else (self.root / RESOURCE_MANIFEST)
        self.checked_date: str = ""
        self.book: BookReference | None = None
        self._resources: dict[str, ExternalResource] = {}
        self.load()

    def load(self) -> None:
        if not self.manifest_path.is_file():
            self.checked_date = ""
            self.book = None
            self._resources = {}
            return
        payload = yaml.safe_load(self.manifest_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("external resource manifest must be a mapping")
        book_raw = payload.get("book", {})
        if not isinstance(book_raw, dict):
            raise ValueError("external resource manifest book block missing")
        self.checked_date = str(payload.get("checked_date", ""))
        self.book = BookReference(
            title=str(book_raw["title"]),
            author=str(book_raw["author"]),
            series=str(book_raw["series"]),
            year=int(book_raw["year"]),
            publisher=str(book_raw["publisher"]),
            isbn=str(book_raw["isbn"]),
            eisbn=str(book_raw["eisbn"]),
            doi=str(book_raw["doi"]),
            appendix=str(book_raw["appendix"]),
            local_pdf_reference=str(book_raw["local_pdf_reference"]),
            extraction_scope=str(book_raw["extraction_scope"]),
        )
        rows = payload.get("resources", [])
        if not isinstance(rows, list) or not rows:
            raise ValueError("external resource manifest contains no resources")
        allowed_access = {"reachable", "restricted", "access_blocked", "unavailable_at_check"}
        allowed_integration = {"linked_local_assets", "partial_local_ingest", "catalog_only"}
        records: dict[str, ExternalResource] = {}
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("external resource entry must be a mapping")
            resource = ExternalResource(
                resource_id=str(row["resource_id"]),
                book_order=int(row["book_order"]),
                book_name=str(row["book_name"]),
                book_description=str(row.get("book_description", "")),
                organization=str(row["organization"]),
                book_url=str(row["book_url"]),
                current_url=str(row["current_url"]),
                alternate_urls=tuple(str(v) for v in row.get("alternate_urls", [])),
                category=str(row["category"]),
                data_types=tuple(str(v) for v in row.get("data_types", [])),
                access_status=str(row["access_status"]),
                http_status=int(row["http_status"]) if row.get("http_status") is not None else None,
                final_url=str(row.get("final_url", row["current_url"])),
                verification_method=str(row.get("verification_method", "")),
                verification_note=str(row.get("verification_note", "")),
                access_or_license_note=str(row.get("access_or_license_note", "")),
                ar_i_ii_relevance=str(row.get("ar_i_ii_relevance", "")),
                integration_state=str(row["integration_state"]),
                linked_asset_ids=tuple(str(v) for v in row.get("linked_asset_ids", [])),
                recommended_action=str(row.get("recommended_action", "")),
                version_observed=str(row["version_observed"]) if row.get("version_observed") is not None else None,
            )
            if resource.resource_id in records:
                raise ValueError(f"duplicate external resource_id: {resource.resource_id}")
            if resource.access_status not in allowed_access:
                raise ValueError(f"unsupported access_status: {resource.access_status}")
            if resource.integration_state not in allowed_integration:
                raise ValueError(f"unsupported integration_state: {resource.integration_state}")
            if not resource.book_url or not resource.current_url:
                raise ValueError(f"resource missing URL: {resource.resource_id}")
            records[resource.resource_id] = resource
        orders = sorted(item.book_order for item in records.values())
        if orders != list(range(1, len(records) + 1)):
            raise ValueError("external resource book_order must be contiguous 1..N")
        if len(records) != 9:
            raise ValueError(f"expected 9 Appendix B.1 resources, found {len(records)}")
        self._resources = records

    def all_resources(self) -> tuple[ExternalResource, ...]:
        return tuple(sorted(self._resources.values(), key=lambda item: item.book_order))

    def get(self, resource_id: str) -> ExternalResource:
        if resource_id not in self._resources:
            raise KeyError(f"unknown resource_id: {resource_id}")
        return self._resources[resource_id]

    def query(
        self,
        *,
        access_status: str | None = None,
        integration_state: str | None = None,
        category: str | None = None,
    ) -> tuple[ExternalResource, ...]:
        rows = []
        for resource in self.all_resources():
            if access_status and resource.access_status != access_status:
                continue
            if integration_state and resource.integration_state != integration_state:
                continue
            if category and resource.category != category:
                continue
            rows.append(resource)
        return tuple(rows)

    def for_gap(self, gap_id: str) -> tuple[ExternalResource, ...]:
        return tuple(self.get(resource_id) for resource_id in GAP_RESOURCE_LINKS.get(gap_id, ()) if resource_id in self._resources)

    def summary(self) -> dict[str, Any]:
        resources = self.all_resources()
        return {
            "manifest_path": self.manifest_path.relative_to(self.root).as_posix() if self.manifest_path.is_relative_to(self.root) else str(self.manifest_path),
            "checked_date": self.checked_date,
            "book": self.book.to_dict() if self.book is not None else None,
            "resource_count": len(resources),
            "access_status_counts": {
                status: sum(1 for r in resources if r.access_status == status)
                for status in sorted({r.access_status for r in resources})
            },
            "integration_state_counts": {
                state: sum(1 for r in resources if r.integration_state == state)
                for state in sorted({r.integration_state for r in resources})
            },
            "resources": [r.to_dict() for r in resources],
        }
