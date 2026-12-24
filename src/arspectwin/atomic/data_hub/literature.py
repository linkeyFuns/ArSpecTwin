# ruff: noqa: E501
"""Offline registry for print/PDF literature and external data links (research metadata only)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

from .registry import default_root, sha256_file

LITERATURE_MANIFEST = Path("data/manifests/adh13_literature_resources_v1.0.0.yaml")


@dataclass(frozen=True)
class LiteratureSource:
    source_id: str
    title: str
    authors: str
    year: int | None
    publisher: str
    kind: str
    identifier: str
    url: str | None
    local_reference: str | None
    access_status: str
    license_status: str
    redistribution_allowed: bool | str
    data_types: tuple[str, ...]
    relevance: str
    integration_state: str
    notes: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LiteratureRegistry:
    """Queryable metadata for print/report/database sources found in literature backfill."""

    def __init__(self, root: Path | None = None, manifest_path: Path | None = None) -> None:
        self.root = default_root(root)
        self.manifest_path = Path(manifest_path) if manifest_path is not None else (self.root / LITERATURE_MANIFEST)
        self.checked_date = ""
        self._sources: dict[str, LiteratureSource] = {}
        self.load()

    def load(self) -> None:
        if not self.manifest_path.is_file():
            self.checked_date = ""
            self._sources = {}
            return
        payload = yaml.safe_load(self.manifest_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("literature manifest must be a mapping")
        self.checked_date = str(payload.get("checked_date", ""))
        rows = payload.get("sources", [])
        if not isinstance(rows, list) or not rows:
            raise ValueError("literature manifest contains no sources")
        records: dict[str, LiteratureSource] = {}
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("literature source entry must be a mapping")
            source = LiteratureSource(
                source_id=str(row["source_id"]),
                title=str(row["title"]),
                authors=str(row.get("authors", "")),
                year=int(row["year"]) if row.get("year") is not None else None,
                publisher=str(row.get("publisher", "")),
                kind=str(row["kind"]),
                identifier=str(row.get("identifier", "")),
                url=str(row["url"]) if row.get("url") is not None else None,
                local_reference=str(row["local_reference"]) if row.get("local_reference") is not None else None,
                access_status=str(row["access_status"]),
                license_status=str(row["license_status"]),
                redistribution_allowed=row.get("redistribution_allowed", "review_required"),
                data_types=tuple(str(v) for v in row.get("data_types", [])),
                relevance=str(row.get("relevance", "")),
                integration_state=str(row["integration_state"]),
                notes=str(row.get("notes", "")),
            )
            if source.source_id in records:
                raise ValueError(f"duplicate literature source_id: {source.source_id}")
            if not source.title or not source.kind:
                raise ValueError(f"literature source missing title/kind: {source.source_id}")
            records[source.source_id] = source
        self._sources = records

    def all_sources(self) -> tuple[LiteratureSource, ...]:
        return tuple(sorted(self._sources.values(), key=lambda item: item.source_id))

    def get(self, source_id: str) -> LiteratureSource:
        if source_id not in self._sources:
            raise KeyError(f"unknown literature source_id: {source_id}")
        return self._sources[source_id]

    def query(
        self,
        *,
        kind: str | None = None,
        access_status: str | None = None,
        integration_state: str | None = None,
    ) -> tuple[LiteratureSource, ...]:
        rows = []
        for source in self.all_sources():
            if kind and source.kind != kind:
                continue
            if access_status and source.access_status != access_status:
                continue
            if integration_state and source.integration_state != integration_state:
                continue
            rows.append(source)
        return tuple(rows)

    def local_file_status(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for source in self.all_sources():
            if source.local_reference is None:
                continue
            path = self.root / source.local_reference
            exists = path.is_file()
            rows.append(
                {
                    "source_id": source.source_id,
                    "path": source.local_reference,
                    "exists": exists,
                    "bytes": path.stat().st_size if exists else None,
                    "sha256": sha256_file(path) if exists else None,
                }
            )
        return rows

    def summary(self) -> dict[str, Any]:
        sources = self.all_sources()
        return {
            "manifest_path": self.manifest_path.relative_to(self.root).as_posix() if self.manifest_path.is_relative_to(self.root) else str(self.manifest_path),
            "checked_date": self.checked_date,
            "source_count": len(sources),
            "kind_counts": {kind: sum(1 for s in sources if s.kind == kind) for kind in sorted({s.kind for s in sources})},
            "access_status_counts": {status: sum(1 for s in sources if s.access_status == status) for status in sorted({s.access_status for s in sources})},
            "integration_state_counts": {state: sum(1 for s in sources if s.integration_state == state) for state in sorted({s.integration_state for s in sources})},
            "local_files": self.local_file_status(),
            "sources": [s.to_dict() for s in sources],
        }
