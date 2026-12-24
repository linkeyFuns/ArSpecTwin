"""JSON-backed queryable catalog for Atomic Data Hub metadata (no raw content)."""
# ruff: noqa: E501

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .adapters import NormalizedBundle, parse_asset
from .models import AssetRecord, QualityReport
from .quality import QualityGate, quality_summary
from .registry import SourceRegistry, write_text_atomic


class AtomicCatalog:
    """Minimal metadata catalog; raw/restricted values remain in local files only."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.entries: dict[str, dict[str, Any]] = {}
        self.query_log: list[dict[str, Any]] = []

    def build(self, registry: SourceRegistry, gate: QualityGate | None = None) -> dict[str, Any]:
        quality_gate = gate or QualityGate()
        self.entries = {}
        for asset in registry.all_assets():
            bundle = parse_asset(registry.root, asset)
            report = quality_gate.evaluate(asset, bundle)
            self._store(asset, bundle, report)
        self.save()
        return self.summary(registry)

    def _store(self, asset: AssetRecord, bundle: NormalizedBundle, report: QualityReport) -> None:
        self.entries[asset.asset_id] = {
            "asset": asset.to_dict(),
            "parsed": bundle.summary.to_dict(),
            "quality": report.to_dict(),
            "quality_summary": quality_summary(report, bundle),
            "query_terms": {
                "species": list(asset.species),
                "process_types": list(asset.process_types),
                "source": f"{asset.source} {asset.asset_id}".lower(),
                "quality_state": report.state,
                "layer": asset.layer,
                "category": asset.category,
            },
        }

    def upsert_candidate(
        self,
        asset: AssetRecord,
        bundle: NormalizedBundle,
        report: QualityReport,
    ) -> None:
        self._store(asset, bundle, report)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": "atomic-data-hub-catalog/1.0.0",
            "research_only": True,
            "production_admission": False,
            "note": "Metadata-only catalog: paths, hashes, counts, units and quality states; no restricted raw values embedded.",
            "entries": self.entries,
        }
        write_text_atomic(self.path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    def load(self) -> None:
        if not self.path.is_file():
            self.entries = {}
            return
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        entries = payload.get("entries", {})
        self.entries = {str(k): dict(v) for k, v in entries.items()}

    def query(
        self,
        *,
        species: str | None = None,
        process: str | None = None,
        source: str | None = None,
        quality_state: str | None = None,
        layer: str | None = None,
        category: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for asset_id, entry in sorted(self.entries.items()):
            terms = entry.get("query_terms", {})
            if species and species not in terms.get("species", []):
                continue
            if process and not any(process.lower() in str(item).lower() for item in terms.get("process_types", [])):
                continue
            if source and source.lower() not in str(terms.get("source", "")).lower():
                continue
            if quality_state and terms.get("quality_state") != quality_state:
                continue
            if layer and terms.get("layer") != layer:
                continue
            if category and terms.get("category") != category:
                continue
            results.append(
                {
                    "asset_id": asset_id,
                    "name": entry["asset"]["name"],
                    "source": entry["asset"]["source"],
                    "species": entry["asset"]["species"],
                    "category": entry["asset"]["category"],
                    "layer": entry["asset"]["layer"],
                    "quality_state": entry["quality"]["state"],
                    "quality_grade": entry["quality"]["quality_grade"],
                    "license_status": entry["asset"]["license_status"],
                    "redistribution_allowed": entry["asset"]["redistribution_allowed"],
                    "file_count": len(entry["asset"]["files"]),
                    "files_present": sum(1 for f in entry["asset"]["files"] if f.get("exists")),
                    "adapter": entry["parsed"]["adapter"],
                    "records": entry["parsed"]["records"],
                    "limitations": entry["asset"]["limitations"],
                }
            )
        self.query_log.append(
            {
                "species": species,
                "process": process,
                "source": source,
                "quality_state": quality_state,
                "layer": layer,
                "category": category,
                "result_count": len(results),
            }
        )
        return results[:limit]

    def summary(self, registry: SourceRegistry | None = None) -> dict[str, Any]:
        entries = list(self.entries.values())
        states: dict[str, int] = {}
        layers: dict[str, int] = {}
        adapters: dict[str, int] = {}
        for entry in entries:
            state = str(entry["quality"]["state"])
            layer = str(entry["asset"]["layer"])
            adapter = str(entry["parsed"]["adapter"])
            states[state] = states.get(state, 0) + 1
            layers[layer] = layers.get(layer, 0) + 1
            adapters[adapter] = adapters.get(adapter, 0) + 1
        return {
            "catalog_path": str(self.path),
            "asset_count": len(entries),
            "states": states,
            "layers": layers,
            "adapters": adapters,
            "missing_files": registry.missing_files() if registry is not None else [],
        }

    def entry(self, asset_id: str) -> dict[str, Any]:
        if asset_id not in self.entries:
            raise KeyError(f"asset not in catalog: {asset_id}")
        return self.entries[asset_id]
