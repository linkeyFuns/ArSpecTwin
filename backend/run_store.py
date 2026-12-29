"""V09.1-G unified scientific run manifest, ArtifactStore adapter, and lineage reader.

Every active scientific run (pure physical source, virtual instrument observation,
parameter sweep, and diagnostics analysis) shares a single ``UnifiedRunManifest``
inspection contract with explicit ``parent_run_id`` lineage, independent
``instrument_config_sha256`` vs physical ``spectrum_sha256`` / ``five_part_identity``,
and versioned read-only loading of pre-V0.9.1 archives without ever fabricating
absent metadata fields.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from arspectwin.schemas import StrictModel
from backend.code_identity import UNIFIED_RUN_MANIFEST_SCHEMA
from backend.cr_research_archive import CrResearchArchiveService
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.runs import RUN_ID_PATTERN
from backend.virtual_sweep import SWEEP_ARTIFACTS
from backend.workbench_run_index import (
    _LEGACY_BROADBAND_ARTIFACTS,
    _PREFIX,
    ExecutionStatus,
    RunKind,
    RunStoreView,
)


class ArtifactStoreEntry(StrictModel):
    """Single downloadable artifact bound to a verified run directory."""

    name: str
    download_url: str | None = None
    sha256: str | None = None
    size_bytes: int | None = None


class UnifiedRunManifest(StrictModel):
    """Unified V0.9.1 run lifecycle manifest across all scientific task stores."""

    schema_version: str = UNIFIED_RUN_MANIFEST_SCHEMA
    legacy_schema_version: str | None = None
    run_id: str
    run_kind: RunKind
    task_id: str | None = None
    parent_run_id: str | None = None
    execution_status: ExecutionStatus
    archived_at: datetime | None = None
    request_sha256: str | None = None
    spectrum_sha256: str | None = None
    observation_sha256: str | None = None
    instrument_config_sha256: str | None = None
    five_part_identity: dict[str, object] | None = None
    code_identity: dict[str, object] | None = None
    data_provenance: dict[str, str] = {}
    artifacts: tuple[ArtifactStoreEntry, ...] = ()
    error_info: dict[str, str] | None = None


def _as_optional_str(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _as_optional_dict(value: object) -> dict[str, object] | None:
    if not isinstance(value, dict):
        return None
    return {str(k): v for k, v in value.items()}


def _extract_provenance(
    document: dict[str, Any], sweep_definition: dict[str, object],
) -> dict[str, str]:
    provenance: dict[str, str] = {}
    for sources in (sweep_definition.get("source_sha256_by_role"), document.get("sources")):
        if isinstance(sources, dict):
            for role, digest in sources.items():
                if isinstance(role, str) and isinstance(digest, str):
                    provenance[role] = digest
    src_raw = document.get("source_raw_sha256")
    if isinstance(src_raw, str) and src_raw:
        provenance.setdefault("source_raw_sha256", src_raw)
    src_manifest = document.get("source_manifest")
    if isinstance(src_manifest, str) and src_manifest:
        provenance.setdefault("source_manifest", src_manifest)
    return provenance


def _extract_artifacts(
    store: RunStoreView,
    run_id: str,
    document: dict[str, Any],
) -> tuple[ArtifactStoreEntry, ...]:
    prefix = _PREFIX[store.kind]
    sha_by_name: dict[str, str | None] = {}
    size_by_name: dict[str, int | None] = {}

    raw_artifacts = document.get("artifacts")
    if isinstance(raw_artifacts, list):
        for item in raw_artifacts:
            if not isinstance(item, dict):
                continue
            name = item.get("path") or item.get("name")
            if isinstance(name, str):
                sha_by_name[name] = _as_optional_str(item.get("sha256"))
                size = item.get("bytes")
                size_by_name[name] = int(size) if isinstance(size, int) else None
    elif isinstance(raw_artifacts, dict):
        for name, digest in raw_artifacts.items():
            if isinstance(name, str):
                sha_by_name[name] = _as_optional_str(digest)

    manifest_name = "broadband-ar-i.manifest.json" if store.kind == "broadband" else "manifest.json"
    if store.kind == "broadband":
        names: tuple[str, ...] = _LEGACY_BROADBAND_ARTIFACTS
    elif store.kind == "sweep":
        names = SWEEP_ARTIFACTS
    elif store.kind == "analysis":
        names = ("result.json", manifest_name)
    elif store.kind == "cr_research":
        names = ("manifest.json", "request.json", "result.json")
    else:
        base = ("result.json", manifest_name, "receipt.json", "request.json")
        names = (
            (*base, "transient-spectra.npz") if "transient-spectra.npz" in sha_by_name else base
        )

    entries: list[ArtifactStoreEntry] = []
    for name in names:
        download_url = (
            None
            if store.kind == "broadband"
            else f"{prefix}/{run_id}/artifacts/{name}"
        )
        entries.append(
            ArtifactStoreEntry(
                name=name,
                download_url=download_url,
                sha256=sha_by_name.get(name),
                size_bytes=size_by_name.get(name),
            )
        )
    return tuple(entries)


def read_unified_run_manifest(
    store: RunStoreView,
    run_id: str,
    *,
    requested_kind: RunKind | None = None,
) -> UnifiedRunManifest:
    """Read and verify any run directory into a UnifiedRunManifest without fabricating fields."""
    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise SimulatorInvalidRequestError("运行 ID 必须为系统签发的 12 位十六进制")

    manifest_name = "broadband-ar-i.manifest.json" if store.kind == "broadband" else "manifest.json"
    path: Path = store.artifact(run_id, manifest_name)
    try:
        if store.kind == "cr_research":
            verified = CrResearchArchiveService(store.root).read_for_verify(run_id)
            archived_at = datetime.fromisoformat(verified.manifest["archived_at"])
            document = {
                **verified.manifest,
                "artifacts": [
                    {"name": name, "sha256": sha256(data).hexdigest(), "bytes": len(data)}
                    for name, data in verified.raw_files.items()
                ],
            }
        else:
            document = json.loads(path.read_bytes())
            archived_at = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
    except FileNotFoundError as err:
        raise SimulatorNotFoundError(f"未找到运行清单：{run_id}") from err
    except (OSError, ValueError) as err:
        raise SimulatorUnavailableError(f"无法读取运行清单：{run_id}") from err

    if not isinstance(document, dict):
        raise SimulatorUnavailableError(f"运行清单格式无效：{run_id}")
    if store.kind != "sweep" and document.get("run_id") != run_id:
        raise SimulatorUnavailableError(f"运行清单身份不符：{run_id}")

    actual_kind: RunKind = store.kind
    if store.kind == "observation" and document.get("run_mode") == "pure_physical_source":
        actual_kind = "source"
    if requested_kind is not None and requested_kind != actual_kind:
        raise SimulatorNotFoundError(
            f"运行 {run_id} 属于 {actual_kind!r}，不属于请求的 {requested_kind!r}"
        )

    identities = document.get("identities")
    ident_map: dict[str, Any] = identities if isinstance(identities, dict) else {}

    raw_status = document.get("execution_status")
    execution_status: ExecutionStatus = (
        raw_status if raw_status in ("completed", "failed", "blocked") else "completed"
    )
    raw_error = document.get("error_info")
    error_info: dict[str, str] | None = None
    if isinstance(raw_error, dict):
        error_info = {str(k): str(v) for k, v in raw_error.items()}

    unified_tag = _as_optional_str(document.get("unified_manifest_schema"))
    raw_schema = _as_optional_str(document.get("schema_version"))
    sweep_definition = (
        _as_optional_dict(document.get("definition")) or {} if store.kind == "sweep" else {}
    )
    code = _as_optional_dict(document.get("code"))
    sweep_code_hash = _as_optional_str(sweep_definition.get("code_sha256"))
    if code is None and sweep_code_hash is not None:
        code = {"source_tree_sha256": sweep_code_hash}

    return UnifiedRunManifest(
        schema_version=unified_tag or UNIFIED_RUN_MANIFEST_SCHEMA,
        legacy_schema_version=raw_schema,
        run_id=run_id,
        run_kind=actual_kind,
        task_id=_as_optional_str(document.get("task_id")),
        parent_run_id=_as_optional_str(document.get("parent_run_id")),
        execution_status=execution_status,
        archived_at=archived_at,
        request_sha256=_as_optional_str(document.get("request_sha256")),
        spectrum_sha256=_as_optional_str(ident_map.get("spectrum_sha256")),
        observation_sha256=_as_optional_str(ident_map.get("observation_sha256")),
        instrument_config_sha256=_as_optional_str(ident_map.get("instrument_config_sha256")),
        five_part_identity=_as_optional_dict(ident_map.get("five_part_identity")),
        code_identity=code,
        data_provenance=_extract_provenance(document, sweep_definition),
        artifacts=_extract_artifacts(store, run_id, document),
        error_info=error_info,
    )
