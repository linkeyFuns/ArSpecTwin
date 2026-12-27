# ruff: noqa: E501
"""Authoritative CR research model registry, portable asset manifest and structured evidence matching."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.state_roles import StateRole, role_map_from_manifest

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REGISTRY_PATH = ROOT / "configs/models/cr_model_registry_v1.0.0.json"
DEFAULT_DATA_MANIFEST_PATH = ROOT / "configs/models/cr_data_manifest_v1.0.0.json"
ASSET_ROOT_ENV = "ARSPECTWIN_CR_ASSET_ROOT"
TE_TOL = 1e-9
DENSITY_REL_TOL = 1e-9


class CRDatasetMissingError(ValueError):
    """The explicitly resolved dataset does not exist."""


class CRDatasetDigestError(ValueError):
    """The resolved dataset bytes do not match the registered version."""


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


def load_data_manifest(path: Path | None = None, *, root: Path | None = None) -> dict[str, Any]:
    base = root or ROOT
    target = path or (base / "configs/models/cr_data_manifest_v1.0.0.json")
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("schema_version") != "cr-model-data-manifest/1":
        raise ValueError("unsupported CR data manifest")
    return raw


def get_model_entry(registry: dict[str, Any], model_id: str) -> dict[str, Any]:
    for entry in registry.get("models", []):
        if entry.get("model_id") == model_id:
            return dict(entry)
    raise KeyError(f"unknown CR model id: {model_id}")


def get_asset_entry(manifest: dict[str, Any], asset_id: str) -> dict[str, Any]:
    for asset in manifest.get("assets", []):
        if asset.get("asset_id") == asset_id:
            return dict(asset)
    raise KeyError(f"unknown CR asset id: {asset_id}")


def _asset_for_entry(
    entry: dict[str, Any],
    *,
    root: Path | None = None,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    asset_id = entry.get("asset_id")
    if not asset_id:
        return None
    loaded = manifest or load_data_manifest(root=root or ROOT)
    asset = get_asset_entry(loaded, str(asset_id))
    expected = str(entry.get("dataset_sha256", ""))
    if expected and str(asset.get("dataset", {}).get("sha256")) != expected:
        raise ValueError(f"CR data manifest hash does not match registry for {asset_id}")
    return asset


def resolves_from_explicit_asset_root(asset_root: Path | str | None) -> tuple[bool, Path | None]:
    if asset_root is not None:
        return True, Path(asset_root)
    env_value = os.environ.get(ASSET_ROOT_ENV)
    return (True, Path(env_value)) if env_value else (False, None)


def resolve_model_asset(
    entry: dict[str, Any],
    *,
    root: Path | None = None,
    asset_root: Path | str | None = None,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve model asset path explicitly through manifest and optional asset root."""
    base = root or ROOT
    asset = _asset_for_entry(entry, root=base, manifest=manifest)
    explicit, root_path = resolves_from_explicit_asset_root(asset_root)
    if asset is None:
        legacy = entry.get("dataset_path")
        if not legacy:
            raise ValueError(f"model entry has no asset_id or legacy dataset_path: {entry.get('model_id')}")
        path = base / str(legacy)
        return {"asset_id": None, "path": path, "resolution_mode": "legacy_entry_path", "explicit_asset_root": explicit}
    canonical_rel = str(asset["canonical_relpath"])
    if explicit and root_path is not None:
        path = root_path / canonical_rel
        mode = "explicit_asset_root"
    else:
        canonical_local = base / canonical_rel
        local_source = base / str(asset["dataset"]["local_source_path"])
        path = canonical_local if canonical_local.is_file() else local_source
        mode = "local_manifest_source"
    return {
        "asset_id": str(asset["asset_id"]),
        "path": path,
        "resolution_mode": mode,
        "explicit_asset_root": explicit,
        "asset": asset,
    }


def resolve_model_path(
    entry: dict[str, Any],
    root: Path | None = None,
    *,
    asset_root: Path | str | None = None,
) -> Path:
    return Path(resolve_model_asset(entry, root=root, asset_root=asset_root)["path"])


def verify_model_dataset(
    entry: dict[str, Any],
    root: Path | None = None,
    *,
    asset_root: Path | str | None = None,
) -> AtomicKineticDataset:
    resolved = resolve_model_asset(entry, root=root, asset_root=asset_root)
    path = Path(resolved["path"])
    try:
        content = path.read_bytes()
    except FileNotFoundError as error:
        raise CRDatasetMissingError(
            f"CR model dataset missing for {entry.get('model_id')} asset={resolved.get('asset_id')}: {path} "
            f"(resolution_mode={resolved['resolution_mode']}; restore via explicit local asset root)"
        ) from error
    actual = hashlib.sha256(content).hexdigest()
    expected = str(entry["dataset_sha256"])
    if actual != expected:
        raise CRDatasetDigestError(f"CR model dataset hash mismatch for {entry.get('model_id')}: {actual} != {expected}")
    return AtomicKineticDataset.model_validate_json(content)


def restore_model_asset(
    model_id: str,
    destination: Path | str,
    *,
    root: Path | None = None,
    registry: dict[str, Any] | None = None,
    manifest: dict[str, Any] | None = None,
    include_provenance: bool = True,
) -> dict[str, Any]:
    """Copy a local-only model asset to an isolated explicit asset root and verify hashes."""
    base = root or ROOT
    reg = registry or load_registry(base / "configs/models/cr_model_registry_v1.0.0.json")
    entry = get_model_entry(reg, model_id)
    asset = _asset_for_entry(entry, root=base, manifest=manifest)
    if asset is None:
        raise ValueError(f"model {model_id} has no portable asset manifest entry")
    source_resolved = resolve_model_asset(entry, root=base, manifest=manifest)
    source_path = Path(source_resolved["path"])
    if source_resolved["resolution_mode"] == "explicit_asset_root":
        source_path = base / str(asset["dataset"]["local_source_path"])
    if not source_path.is_file():
        raise ValueError(
            f"CR_ASSET_LOCAL_SOURCE_MISSING: model={model_id} expected local source {source_path}; "
            "restricted/local-only assets cannot be fetched automatically"
        )
    actual = sha256_file(source_path)
    if actual != str(asset["dataset"]["sha256"]):
        raise ValueError(f"local source hash mismatch for {model_id}: {actual}")
    dest_root = Path(destination)
    dest_dataset = dest_root / str(asset["canonical_relpath"])
    dest_dataset.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_path, dest_dataset)
    if sha256_file(dest_dataset) != str(asset["dataset"]["sha256"]):
        raise ValueError(f"restored dataset hash mismatch for {model_id}")
    restored: dict[str, Any] = {
        "model_id": model_id,
        "asset_id": str(asset["asset_id"]),
        "destination_root": str(dest_root),
        "dataset_relpath": str(asset["canonical_relpath"]),
        "dataset_sha256": str(asset["dataset"]["sha256"]),
        "provenance": None,
        "restore_mode": "local_copy_only",
        "source_resolution_mode": str(source_resolved["resolution_mode"]),
    }
    prov_meta = asset.get("provenance")
    if include_provenance and prov_meta:
        prov_source = base / str(prov_meta["local_source_path"])
        if prov_source.is_file() and sha256_file(prov_source) == str(prov_meta.get("sha256")):
            prov_rel = Path(str(asset["canonical_relpath"])).with_name("provenance.csv").as_posix()
            prov_dest = dest_root / prov_rel
            shutil.copy2(prov_source, prov_dest)
            if sha256_file(prov_dest) != str(prov_meta["sha256"]):
                raise ValueError(f"restored provenance hash mismatch for {model_id}")
            restored["provenance"] = {"relpath": prov_rel, "sha256": str(prov_meta["sha256"])}
    return restored


def verify_restored_asset(model_id: str, asset_root: Path | str, *, root: Path | None = None) -> dict[str, Any]:
    base = root or ROOT
    registry = load_registry(base / "configs/models/cr_model_registry_v1.0.0.json")
    entry = get_model_entry(registry, model_id)
    resolved = resolve_model_asset(entry, root=base, asset_root=asset_root)
    path = Path(resolved["path"])
    if not path.is_file():
        raise ValueError(f"restored asset missing for {model_id}: {path}")
    actual = sha256_file(path)
    if actual != str(entry["dataset_sha256"]):
        raise ValueError(f"restored asset hash mismatch for {model_id}: {actual}")
    return {
        "model_id": model_id,
        "asset_id": str(resolved["asset_id"]),
        "path": str(path),
        "sha256": actual,
        "resolution_mode": str(resolved["resolution_mode"]),
        "explicit_asset_root": bool(resolved["explicit_asset_root"]),
    }


def model_state_roles(entry: dict[str, Any], dataset: AtomicKineticDataset | None = None) -> dict[str, StateRole]:
    if dataset is None:
        dataset = verify_model_dataset(entry)
    return role_map_from_manifest(dataset, entry.get("state_roles", {}))


def state_roles_for_derived_dataset(entry: dict[str, Any], dataset: AtomicKineticDataset) -> dict[str, StateRole]:
    """Build explicit roles for a controlled subset/superset dataset derived from a registered model."""
    level_ids = {lv.level_id for lv in dataset.snapshot.levels}
    low_ids = [sid for sid in entry["state_roles"]["low_state_ids"] if sid in level_ids]
    super_ids = [sid for sid in entry["state_roles"]["high_superlevel_state_ids"] if sid in level_ids]
    low_set, super_set = set(low_ids), set(super_ids)
    explicit_high = [lv.level_id for lv in dataset.snapshot.levels if lv.species == "ArI" and lv.level_id not in low_set and lv.level_id not in super_set]
    return role_map_from_manifest(dataset, {"low_state_ids": low_ids, "explicit_high_state_ids": explicit_high, "high_superlevel_state_ids": super_ids})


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
    basis = entry.get("applicability_basis", "legacy_model_specific_evidence")
    if not evidence_rel:
        return {
            "condition_match": "NO_EVIDENCE_BOUND",
            "applied_model_id": entry.get("model_id"),
            "applicability_status": "VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE",
            "in_primary_applicability_domain": False,
            "scanned_condition": False,
            "matched_row": None,
            "error_bounds": None,
            "applicability_basis": "no_model_specific_evidence",
            "truncation_passed": None,
            "adjacent_update_passed": None,
            "observed_truncation_differences": None,
            "observed_net_flux_abs_differences_m3_s": None,
        }
    evidence = json.loads((base / str(evidence_rel)).read_text(encoding="utf-8"))
    ownership = evidence.get("model_identity", {})
    if ownership.get("dataset_sha256") and str(ownership["dataset_sha256"]) != str(entry.get("dataset_sha256")):
        raise ValueError("evidence summary dataset identity does not match model registry entry")
    if ownership.get("model_id") and ownership["model_id"] != entry.get("model_id"):
        raise ValueError("evidence summary model id does not match model registry entry")
    if basis == "same_source_cutoff_and_solver" and not (
        ownership.get("model_id") and ownership.get("dataset_sha256")
    ):
        raise ValueError("same-source cutoff evidence must bind model id and dataset digest")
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
            "applicability_basis": basis,
            "truncation_passed": None,
            "adjacent_update_passed": None,
            "observed_truncation_differences": None,
            "observed_net_flux_abs_differences_m3_s": None,
        }
    converged = bool(matched.get("converged", matched.get("converged_at_this_condition", False)))
    adjacent = None
    truncation = None
    net_flux_differences = None
    if basis == "historical_adjacent_model_update":
        adjacent = converged
        converged = False
        status = "HISTORICAL_MODEL_UPDATE_ONLY"
    elif basis == "same_source_cutoff_and_solver":
        solver = matched.get("solver_acceptance", {})
        cutoff_a = matched.get("same_source_A", {}).get("all_criteria_met")
        cutoff_b = matched.get("same_source_B", {}).get("all_criteria_met")
        truncation = cutoff_a is True and cutoff_b is True
        converged = truncation and all(solver.get(key) is True for key in (
            "full_matrix_residual_ok", "nonnegative_ok", "particle_number_conservation_ok",
        )) and (mode != "quasineutral" or solver.get("charge_neutrality_ok") is True)
        adjacent = matched.get("physics_update_vs_M9", {}).get("all_criteria_met")
        net_flux_differences = {}
        for label, key in (("A", "M10_fair_A_C10_to_E15"), ("B", "M10_fair_B_E15_to_E20")):
            comparisons = evidence.get("comparisons", {}).get(key, [])
            point = next((item for item in comparisons if item["condition"] == matched["condition"]), None)
            if point is not None and point.get("net_high_flux_abs_delta_m-3_s-1") is not None:
                net_flux_differences[label] = float(point["net_high_flux_abs_delta_m-3_s-1"])
        status = "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED" if converged else "SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS"
    else:
        status = "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED" if converged else "SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS"
    return {
        "condition_match": "MATCHED_STRUCTURED_CONDITION",
        "applied_model_id": entry.get("model_id"),
        "applicability_status": status,
        "applicability_basis": basis,
        "truncation_passed": truncation,
        "adjacent_update_passed": adjacent,
        "observed_truncation_differences": matched.get("truncation_error_bounds") if truncation is not None else None,
        "observed_net_flux_abs_differences_m3_s": net_flux_differences,
        "in_primary_applicability_domain": converged,
        "scanned_condition": True,
        "matched_row": matched,
        "error_bounds": None if converged or basis == "historical_adjacent_model_update" else {k: v for k, v in matched.items() if k not in ("condition", "mode", "te_eV", "ne_m3", "converged")},
    }


def condition_identity(*, model_id: str, dataset_sha256: str, mode: str, te_eV: float, ne_m3: float | None, total_ar_m3: float) -> str:
    payload = {
        "model_id": model_id, "dataset_sha256": dataset_sha256, "mode": mode,
        "te_eV": round(float(te_eV), 12), "ne_m3": None if ne_m3 is None else float(f"{float(ne_m3):.12g}"), "total_ar_m3": float(f"{float(total_ar_m3):.12g}"),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
