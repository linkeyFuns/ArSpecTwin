# ruff: noqa: E501
"""Authoritative CR research model registry and structured condition/evidence matching."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.state_roles import StateRole, role_map_from_manifest

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REGISTRY_PATH = ROOT / "configs/models/cr_model_registry_v1.0.0.json"
TE_TOL = 1e-9
DENSITY_REL_TOL = 1e-9


def _close(a: Any, b: Any, *, rel: float = DENSITY_REL_TOL) -> bool:
    if a is None or b is None:
        return False
    fa, fb = float(a), float(b)
    return abs(fa - fb) <= rel * max(abs(fa), abs(fb), 1e-300)


def load_registry(path: Path | None = None) -> dict[str, Any]:
    target = path or DEFAULT_REGISTRY_PATH
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("CR model registry must be a JSON object")
    if raw.get("schema_version") != "cr-model-registry/1":
        raise ValueError(f"unsupported CR model registry schema: {raw.get('schema_version')}")
    return raw


def get_model_entry(registry: dict[str, Any], model_id: str) -> dict[str, Any]:
    for entry in registry.get("models", []):
        if entry.get("model_id") == model_id:
            return dict(entry)
    raise KeyError(f"unknown CR model id: {model_id}")


def resolve_model_path(entry: dict[str, Any], root: Path | None = None) -> Path:
    base = root or ROOT
    return base / str(entry["dataset_path"])


def verify_model_dataset(entry: dict[str, Any], root: Path | None = None) -> AtomicKineticDataset:
    path = resolve_model_path(entry, root)
    if not path.is_file():
        raise ValueError(f"CR model dataset missing for {entry.get('model_id')}: {path}")
    actual = sha256_file(path)
    expected = str(entry["dataset_sha256"])
    if actual != expected:
        raise ValueError(f"CR model dataset hash mismatch for {entry.get('model_id')}: {actual} != {expected}")
    return AtomicKineticDataset.model_validate_json(path.read_text(encoding="utf-8"))


def model_state_roles(entry: dict[str, Any], dataset: AtomicKineticDataset | None = None) -> dict[str, StateRole]:
    if dataset is None:
        dataset = verify_model_dataset(entry)
    return role_map_from_manifest(dataset, entry.get("state_roles", {}))


def _match_row(rows: list[dict[str, Any]], *, mode: str, te_eV: float, ne_m3: float | None, total_ar_m3: float) -> dict[str, Any] | None:
    candidates = []
    for row in rows:
        if str(row.get("mode")) != mode:
            continue
        if not _close(row.get("te_eV"), te_eV, rel=1e-9):
            continue
        if not _close(row.get("total_ar_m3", 1e18), total_ar_m3, rel=DENSITY_REL_TOL):
            continue
        if mode == "fixed_ne" and (ne_m3 is None or not _close(row.get("ne_m3"), ne_m3, rel=DENSITY_REL_TOL)):
            continue
        candidates.append(row)
    if len(candidates) > 1:
        raise ValueError(f"ambiguous structured condition match: {len(candidates)} rows")
    return candidates[0] if candidates else None


def match_condition(
    entry: dict[str, Any],
    *,
    mode: str,
    te_eV: float,
    ne_m3: float | None,
    total_ar_m3: float,
    root: Path | None = None,
) -> dict[str, Any]:
    """Match a condition against the entry's own evidence; variants never inherit primary labels."""
    base = root or ROOT
    evidence_rel = entry.get("evidence_summary")
    if not evidence_rel:
        return {
            "condition_match": "NO_EVIDENCE_BOUND",
            "applied_model_id": entry.get("model_id"),
            "applicability_status": "VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE",
            "in_primary_applicability_domain": False,
            "scanned_condition": False,
            "matched_row": None,
            "error_bounds": None,
        }
    evidence = json.loads((base / str(evidence_rel)).read_text(encoding="utf-8"))
    ownership = evidence.get("model_identity", {})
    if ownership.get("dataset_sha256") and str(ownership["dataset_sha256"]) != str(entry.get("dataset_sha256")):
        raise ValueError("evidence summary dataset identity does not match model registry entry")
    rows = evidence.get("domain_rows", evidence.get("convergence_rows", []))
    matched = _match_row(rows, mode=mode, te_eV=te_eV, ne_m3=ne_m3, total_ar_m3=total_ar_m3)
    if matched is None:
        return {
            "condition_match": "OUT_OF_SCANNED_DOMAIN",
            "applied_model_id": entry.get("model_id"),
            "applicability_status": "OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED",
            "in_primary_applicability_domain": False,
            "scanned_condition": False,
            "matched_row": None,
            "error_bounds": None,
        }
    converged = bool(matched.get("converged", matched.get("converged_at_this_condition", False)))
    return {
        "condition_match": "MATCHED_STRUCTURED_CONDITION",
        "applied_model_id": entry.get("model_id"),
        "applicability_status": "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED" if converged else "SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS",
        "in_primary_applicability_domain": converged,
        "scanned_condition": True,
        "matched_row": matched,
        "error_bounds": None if converged else {k: v for k, v in matched.items() if k not in ("condition", "mode", "te_eV", "ne_m3", "converged")},
    }


def condition_identity(*, model_id: str, dataset_sha256: str, mode: str, te_eV: float, ne_m3: float | None, total_ar_m3: float) -> str:
    payload = {
        "model_id": model_id, "dataset_sha256": dataset_sha256, "mode": mode,
        "te_eV": round(float(te_eV), 12), "ne_m3": None if ne_m3 is None else float(f"{float(ne_m3):.12g}"), "total_ar_m3": float(f"{float(total_ar_m3):.12g}"),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
