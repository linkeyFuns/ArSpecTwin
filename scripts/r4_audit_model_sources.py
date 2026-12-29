"""Audit the source and usage-rights metadata of the four frozen Ar CR models.

The output describes existing products. It omits numeric rates, cross sections,
energies and raw source bytes. Keep the process-level outputs local.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_asset_entry,
    get_model_entry,
    load_data_manifest,
    load_registry,
)

DEFAULT_SOURCE_RIGHTS_PATH = ROOT / "configs/models/cr_source_rights_v1.0.0.json"
FIELDS = (
    "record_type", "record_id", "kind", "from_level_id", "to_level_id",
    "mechanism", "quantity", "unit", "source_id", "source_version", "source_hash",
    "legacy_source_status", "provider", "source_method", "reference", "rights_evidence",
    "source_asset_id", "conversion_method", "grade", "quality_state", "provenance_link",
    "temperature_min_eV", "temperature_max_eV", "density_min_m3", "density_max_m3",
    "electron_distribution", "metastable_group",
)


def load_source_rights_config(path: Path = DEFAULT_SOURCE_RIGHTS_PATH) -> dict[str, Any]:
    """Load the full declarative source-rights configuration JSON."""
    return _parse_source_rights_config(path.read_bytes())


def _parse_source_rights_config(raw: bytes) -> dict[str, Any]:
    payload = json.loads(raw)
    if payload.get("schema_version") != "cr-source-rights/1":
        raise ValueError(f"unsupported source rights schema: {payload.get('schema_version')!r}")
    if not isinstance(payload.get("sources"), dict):
        raise ValueError("source rights config missing 'sources' mapping")
    return dict(payload)


def load_source_rights(
    path: Path = DEFAULT_SOURCE_RIGHTS_PATH,
) -> dict[str, tuple[str, str, str, str]]:
    """Load declarative source-rights metadata from JSON configuration."""
    return _resolve_source_rights(load_source_rights_config(path))


def _resolve_source_rights(config: dict[str, Any]) -> dict[str, tuple[str, str, str, str]]:
    sources = config["sources"]
    resolved: dict[str, tuple[str, str, str, str]] = {}
    for source_id, entry in sources.items():
        if not isinstance(entry, dict):
            raise ValueError(f"invalid source rights entry for {source_id!r}")
        resolved[str(source_id)] = (
            str(entry.get("provider", "")),
            str(entry.get("source_method", "")),
            str(entry.get("reference", "")),
            str(entry.get("rights_evidence", "individual_rights_evidence_not_resolved")),
        )
    return resolved


def resolve_model_ids(
    registry: dict[str, Any],
    requested: list[str] | None = None,
    *,
    configured_defaults: list[str] | None = None,
) -> tuple[str, ...]:
    """Select frozen audit model IDs from CLI flags, declarative config, or registry."""
    if requested:
        return tuple(requested)
    if configured_defaults:
        return tuple(str(mid) for mid in configured_defaults)
    return tuple(
        str(entry["model_id"])
        for entry in registry.get("models", [])
        if entry.get("model_id") and entry.get("asset_id")
    )


def _indexed(rows: list[dict[str, Any]], field: str) -> dict[str, dict[str, Any]]:
    index = {}
    for row in rows:
        key = row[field]
        if key in index:
            raise ValueError(f"duplicate {field}: {key}")
        index[key] = row
    return index


def _metadata(
    source: dict[str, Any], source_rights: dict[str, tuple[str, str, str, str]]
) -> dict[str, Any]:
    source_id = source["source_id"]
    provider, method, reference, rights = source_rights.get(
        source_id, ("", "", "", "individual_rights_evidence_not_resolved")
    )
    return {
        "source_id": source_id,
        "source_version": source["source_version"],
        "source_hash": source.get("source_hash"),
        "legacy_source_status": source["license_status"],
        "provider": provider,
        "source_method": method,
        "reference": reference,
        "rights_evidence": rights,
    }


def _member_hash(path: Path, expected: str) -> str:
    actual = sha256_file(path)
    if actual != expected:
        raise ValueError(f"registered asset digest mismatch: {path.name}")
    return actual


def _provenance_link(
    row: dict[str, Any] | None, source_id: str, *, absent: str,
) -> dict[str, Any]:
    if row is None:
        return {"provenance_link": absent}
    if row["source_id"] != source_id:
        return {"provenance_link": "source_conflict"}
    return {
        "provenance_link": "matched",
        **{
            key: row.get(key)
            for key in ("source_asset_id", "conversion_method", "grade", "quality_state")
        },
    }


def _node_balance(
    up: dict[str, Any], down: dict[str, Any], levels: dict[str, dict[str, Any]],
) -> tuple[int, float] | None:
    if any(
        record.get("quantity") != "maxwellian_rate" or record.get("unit") != "m3/s"
        for record in (up, down)
    ) or up["grid_eV"] != down["grid_eV"]:
        return None
    lower, upper = levels[up["from_level_id"]], levels[up["to_level_id"]]
    gap = upper["energy_eV"] - lower["energy_eV"]
    degeneracy_ratio = upper["degeneracy"] / lower["degeneracy"]
    worst = 0.0
    for temperature, forward, reverse in zip(
        up["grid_eV"], up["values"], down["values"], strict=True,
    ):
        inferred = reverse * degeneracy_ratio * math.exp(-gap / temperature)
        scale = max(abs(forward), abs(inferred))
        if scale:
            worst = max(worst, abs(forward - inferred) / scale)
    return len(up["grid_eV"]), worst


def audit_model(
    asset_root: Path,
    output: Path,
    model: dict[str, Any],
    asset: dict[str, Any],
    source_rights: dict[str, tuple[str, str, str, str]] | None = None,
) -> dict[str, Any]:
    if source_rights is None:
        source_rights = load_source_rights()
    dataset_path = asset_root / asset["canonical_relpath"]
    provenance_path = dataset_path.with_name("provenance.csv")
    dataset_sha = _member_hash(dataset_path, model["dataset_sha256"])
    provenance_sha = _member_hash(provenance_path, asset["provenance"]["sha256"])
    with dataset_path.open(encoding="utf-8") as stream:
        dataset = json.load(stream)
    snapshot = dataset["snapshot"]
    sources = _indexed(snapshot["sources"], "source_id")
    levels = _indexed(snapshot["levels"], "level_id")
    transitions = _indexed(snapshot["transitions"], "transition_id")
    processes = _indexed(dataset["processes"], "process_id")
    if len(processes) != model["process_count"]:
        raise ValueError(f"unexpected registered process count: {model['model_id']}")
    level_sources = Counter(level["source_id"] for level in levels.values())
    for source_id in level_sources:
        if source_id not in sources:
            raise ValueError(f"unresolved level source: {source_id}")
    with provenance_path.open(encoding="utf-8-sig", newline="") as stream:
        provenance = _indexed(list(csv.DictReader(stream)), "process_id")
    usage: Counter[tuple[str, str]] = Counter()
    coverage: Counter[str] = Counter()
    radiative_coverage: Counter[str] = Counter()
    collisions: dict[tuple[str, str], dict[str, Any]] = {}
    ambiguous: set[tuple[str, str]] = set()
    mix: dict[tuple[str, str], dict[str, int | float]] = {}
    for record in processes.values():
        if record["kind"] == "excitation":
            endpoints = record["from_level_id"], record["to_level_id"]
            if endpoints in collisions:
                ambiguous.add(endpoints)
            else:
                collisions[endpoints] = record
    if ambiguous:
        coverage["excitation_endpoint_ambiguous"] = len(ambiguous)
    member = output / f"{model['model_id']}-source-matrix.csv.gz"
    with (
        member.open("xb") as file,
        gzip.GzipFile(fileobj=file, mode="wb", filename="", mtime=0) as zipped,
        io.TextIOWrapper(zipped, encoding="utf-8", newline="") as stream,
    ):
        writer = csv.DictWriter(stream, FIELDS, lineterminator="\n")
        writer.writeheader()
        for process_id, item in sorted(processes.items()):
            src = item["source_id"]
            src_metadata = _metadata(sources[src], source_rights)
            link = _provenance_link(provenance.get(process_id), src, absent="missing")
            coverage[link["provenance_link"]] += 1
            app = item.get("applicability") or {}
            writer.writerow({
                **src_metadata,
                "record_type": "kinetic", "record_id": process_id, "kind": item["kind"],
                "from_level_id": item["from_level_id"], "to_level_id": item["to_level_id"],
                "mechanism": item.get("recombination_mechanism"),
                "quantity": item["quantity"], "unit": item["unit"],
                **link,
                **{key: app.get(key) for key in FIELDS[-6:]},
            })
            usage[(src, item["kind"])] += 1
            if item["kind"] == "deexcitation":
                endpoints = item["to_level_id"], item["from_level_id"]
                forward = collisions.get(endpoints)
                if endpoints in ambiguous:
                    coverage["deexcitation_with_ambiguous_excitation"] += 1
                elif forward is None:
                    coverage["deexcitation_without_excitation"] += 1
                elif forward["source_id"] != src:
                    coverage["opposite_collision_source_mismatch"] += 1
                    group = mix.setdefault((forward["source_id"], src), {
                        "pairs": 0, "pairs_with_compatible_nodes": 0,
                        "nodes_compared": 0, "maximum_symmetric_relative_residual": 0.0,
                    })
                    group["pairs"] += 1
                    balance = _node_balance(forward, item, levels)
                    if balance is not None:
                        nodes, maximum = balance
                        group["pairs_with_compatible_nodes"] += 1
                        group["nodes_compared"] += nodes
                        residual = group["maximum_symmetric_relative_residual"]
                        group["maximum_symmetric_relative_residual"] = max(maximum, residual)
        for transition_id, item in sorted(transitions.items()):
            src = item["source_id"]
            link = _provenance_link(provenance.get(transition_id), src, absent="snapshot_source")
            radiative_coverage[link["provenance_link"]] += 1
            writer.writerow({
                **_metadata(sources[src], source_rights),
                "record_type": "radiative", "record_id": transition_id, "kind": "radiative",
                "from_level_id": item["upper_level_id"], "to_level_id": item["lower_level_id"],
                "quantity": "einstein_a", "unit": "1/s",
                **link,
            })
            usage[(src, "radiative")] += 1
    openadas: Counter[str] = Counter()
    for (source_id, kind), count in usage.items():
        if source_id.startswith("openadas-"):
            openadas[kind] += count
    return {
        "model_id": model["model_id"], "role": model["role"],
        "kinetic_process_count": len(processes), "radiative_transition_count": len(transitions),
        "level_count": len(levels), "dataset_sha256": dataset_sha,
        "provenance_sha256": provenance_sha,
        "matrix_file": member.name, "matrix_sha256": sha256_file(member),
        "source_counts": [
            {"source_id": src, "kind": kind, "count": count}
            for (src, kind), count in sorted(usage.items())
        ],
        "source_versions": [_metadata(sources[key], source_rights) for key in sorted(sources)],
        "level_source_counts": dict(sorted(level_sources.items())),
        "openadas_direct_counts": dict(sorted(openadas.items())),
        "provenance_checks": dict(coverage),
        "radiative_provenance_checks": dict(radiative_coverage),
        "opposite_collision_source_groups": [
            {"excitation_source_id": up, "deexcitation_source_id": down, **stats}
            for (up, down), stats in sorted(mix.items())
        ],
        "provenance_rows_outside_current_records": len(
            provenance.keys() - processes.keys() - transitions.keys()
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source-rights", type=Path, default=DEFAULT_SOURCE_RIGHTS_PATH)
    parser.add_argument(
        "--model-id",
        action="append",
        dest="model_ids",
        default=None,
        help="Optional model_id to audit (may be passed multiple times; defaults to registry).",
    )
    args = parser.parse_args()
    asset_root = args.asset_root.resolve(strict=True)
    args.out.mkdir(parents=True, exist_ok=False)
    data_manifest = load_data_manifest()
    registry = load_registry()
    rights_bytes = args.source_rights.read_bytes()
    rights_config = _parse_source_rights_config(rights_bytes)
    source_rights = _resolve_source_rights(rights_config)
    configured_defaults = rights_config.get("default_audit_model_ids")
    model_ids = resolve_model_ids(
        registry,
        requested=args.model_ids,
        configured_defaults=configured_defaults if isinstance(configured_defaults, list) else None,
    )
    results = []
    for model_id in model_ids:
        model = get_model_entry(registry, model_id)
        asset = get_asset_entry(data_manifest, model["asset_id"])
        result = audit_model(asset_root, args.out, model, asset, source_rights)
        results.append(result)
        print(
            model_id, result["kinetic_process_count"], result["openadas_direct_counts"], flush=True
        )
    evidence_files = (
        "configs/models/cr_model_registry_v1.0.0.json",
        "configs/models/cr_data_manifest_v1.0.0.json",
        "data/manifests/open_adas_personal_research_20261224.yaml",
        "data/manifests/mcelroy_ar2_2024.yaml",
    )
    summary = {
        "schema": "r4-frozen-model-source-audit/1",
        "purpose": "audit existing frozen products; no admission or redistribution authorization",
        "tool_sha256": sha256_file(Path(__file__)),
        "evidence_file_sha256": {
            **{p: sha256_file(ROOT / p) for p in evidence_files},
            "source_rights_config": hashlib.sha256(rights_bytes).hexdigest(),
        },
        "models": results,
    }
    with (args.out / "summary.json").open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
