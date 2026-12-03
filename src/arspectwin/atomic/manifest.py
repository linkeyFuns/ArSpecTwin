"""Read-only identity checks for raw/processed and multi-file source manifests."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from arspectwin.atomic.io import (
    LoadedAtomicSnapshot,
    file_sha256,
    load_atomic_snapshot,
    normalize_sha256,
    parse_yaml_mapping,
    read_verified_bytes,
)
from arspectwin.schemas import LicenseStatus


@dataclass(frozen=True)
class SourceArtifact:
    role: str
    path: str
    sha256: str
    size_bytes: int | None
    tracked_in_release: bool


@dataclass(frozen=True)
class SourceManifest:
    path: Path
    file_hash: str
    expected_sha256: str | None
    manifest_id: str
    review_status: str
    rights_status: str
    redistribution_allowed: bool | None
    commercial_use_allowed: bool | None
    human_review_granted: bool | None
    artifacts: tuple[SourceArtifact, ...]
    expected_counts: tuple[tuple[str, int], ...]
    species: str | None
    source_version: str | None
    source_access_date: date | None
    unverified_references: tuple[str, ...]

    @property
    def integrity_status(self) -> str:
        return "unchecked" if self.expected_sha256 is None else "verified"

    def require_redistribution_allowed(self) -> None:
        if self.redistribution_allowed is not True or self.human_review_granted is not True:
            raise ValueError(
                "redistribution blocked: explicit permission and human review required"
            )


@dataclass(frozen=True)
class ValidatedSourceManifest:
    manifest: SourceManifest
    data_root: Path
    checked_paths: tuple[Path, ...]


def _mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ValueError(f"{label} must be a mapping with string keys")
    return value


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string")
    return value


def _access_date(value: Any) -> date | None:
    if value is None:
        return None
    if type(value) is date:
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise ValueError("source access_date must be an ISO date")


def _permission(value: Any, label: str) -> bool | None:
    if value is not None and type(value) is not bool:
        raise ValueError(f"{label} must be a boolean or absent")
    return value


def _relative_path(value: Any) -> str:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise ValueError("artifact path must be a nonempty relative POSIX path")
    posix, windows = PurePosixPath(value), PureWindowsPath(value)
    if posix.is_absolute() or windows.drive or windows.root or ".." in posix.parts or ":" in value:
        raise ValueError("artifact path must remain inside the declared data root")
    if not posix.parts:
        raise ValueError("artifact path must identify a file")
    return posix.as_posix()


def _artifact(value: Any, role: str) -> SourceArtifact:
    item = _mapping(value, role)
    path = _relative_path(item.get("path"))
    sha256 = normalize_sha256(item.get("sha256"))
    size = item.get("bytes")
    if size is not None and (type(size) is not int or size < 0):
        raise ValueError("artifact bytes must be a non-negative integer")
    tracked = _permission(item.get("tracked_in_release"), "tracked_in_release")
    return SourceArtifact(role, path, sha256, size, tracked is True)


def load_source_manifest(path: str | Path, *, expected_sha256: str | None = None) -> SourceManifest:
    file_path = Path(path).resolve()
    content, actual = read_verified_bytes(file_path, expected_sha256)
    payload = parse_yaml_mapping(content, "source manifest")
    if payload.get("schema_version") != "1.0.0":
        raise ValueError("unsupported source manifest schema_version; expected 1.0.0")
    source = _mapping(payload.get("source", {}), "source")
    rights = _mapping(payload.get("rights", {}), "rights")
    if "files" in payload and ("raw_artifact" in payload or "processed_artifact" in payload):
        raise ValueError("source manifest must use exactly one artifact layout")
    artifacts: list[SourceArtifact] = []
    if "files" in payload:
        if not isinstance(payload["files"], list) or not payload["files"]:
            raise ValueError("source manifest files must be a nonempty list")
        artifacts.extend(_artifact(item, "raw") for item in payload["files"])
    elif "raw_artifact" in payload:
        artifacts.append(_artifact(payload["raw_artifact"], "raw"))
        if "processed_artifact" in payload:
            artifacts.append(_artifact(payload["processed_artifact"], "processed"))
    else:
        raise ValueError("unsupported source manifest: expected raw_artifact or files")
    paths = [Path(artifact.path) for artifact in artifacts]
    if len(set(paths)) != len(paths):
        raise ValueError("duplicate source artifact path")
    source_name = source.get("name", source.get("database", payload.get("database")))
    _text(source_name, "source name or database")
    retrieved = source.get(
        "access_date", source.get("retrieval_date", payload.get("local_retrieval_date"))
    )
    if retrieved is None:
        raise ValueError("source access_date or retrieval date is required")
    access_date = _access_date(retrieved)
    permissions = {}
    for key in ("redistribution_allowed", "commercial_use_allowed", "human_review_granted"):
        values = [
            _permission(container[key], key) for container in (payload, rights) if key in container
        ]
        if len(set(values)) > 1:
            raise ValueError(f"conflicting {key} declarations")
        permissions[key] = values[0] if values else None
    counts: list[tuple[str, int]] = []
    processed = _mapping(payload.get("processed_artifact", {}), "processed_artifact")
    for key, value in _mapping(processed.get("counts", {}), "counts").items():
        if key not in ("levels", "transitions") or type(value) is not int or value < 0:
            raise ValueError("atomic counts must be non-negative levels/transitions integers")
        counts.append((key, value))
    references = tuple(key for key in ("selection", "atomic_mapping") if key in payload)
    manifest = SourceManifest(
        path=file_path,
        file_hash=actual,
        expected_sha256=None if expected_sha256 is None else normalize_sha256(expected_sha256),
        manifest_id=_text(payload.get("manifest_id", file_path.stem), "manifest_id"),
        review_status=_text(payload.get("review_status", "unreviewed"), "review_status"),
        rights_status=_text(source.get("rights_status", "unknown"), "rights_status"),
        redistribution_allowed=permissions["redistribution_allowed"],
        commercial_use_allowed=permissions["commercial_use_allowed"],
        human_review_granted=permissions["human_review_granted"],
        artifacts=tuple(artifacts),
        expected_counts=tuple(counts),
        species=_text(source["species"], "species") if "species" in source else None,
        source_version=(
            _text(source["database_version"], "database_version")
            if "database_version" in source
            else None
        ),
        source_access_date=access_date,
        unverified_references=references,
    )
    if any(artifact.tracked_in_release for artifact in artifacts):
        manifest.require_redistribution_allowed()
    return manifest


def resolve_source_artifact(root: Path, artifact: SourceArtifact) -> Path:
    resolved = (root / artifact.path).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("artifact path escapes data root through a symlink")
    return resolved


def validate_source_manifest(
    path: str | Path,
    *,
    data_root: str | Path,
    expected_sha256: str | None = None,
    for_release: bool = False,
) -> ValidatedSourceManifest:
    manifest = load_source_manifest(path, expected_sha256=expected_sha256)
    root = Path(data_root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("data_root must be a directory")
    if for_release:
        manifest.require_redistribution_allowed()
        if not any(item.role == "processed" for item in manifest.artifacts):
            raise ValueError("release requires one processed atomic snapshot")
    checked: list[Path] = []
    for artifact in manifest.artifacts:
        artifact_path = resolve_source_artifact(root, artifact)
        if not artifact_path.is_file():
            raise FileNotFoundError(f"missing source artifact ({artifact.role}): {artifact.path}")
        if artifact.size_bytes is not None and artifact_path.stat().st_size != artifact.size_bytes:
            raise ValueError(f"artifact byte count mismatch: {artifact.path}")
        if file_sha256(artifact_path) != artifact.sha256:
            raise ValueError(f"artifact hash mismatch: {artifact.path}")
        checked.append(artifact_path)
    result = ValidatedSourceManifest(manifest, root, tuple(checked))
    if (for_release or any(item.tracked_in_release for item in manifest.artifacts)) and any(
        item.role == "processed" for item in manifest.artifacts
    ):
        _bound_atomic_snapshot(result, for_release=True)
    return result


def load_atomic_snapshot_from_manifest(
    path: str | Path,
    *,
    data_root: str | Path,
    expected_sha256: str | None = None,
    for_release: bool = False,
) -> LoadedAtomicSnapshot:
    checked = validate_source_manifest(path, data_root=data_root, expected_sha256=expected_sha256)
    return _bound_atomic_snapshot(checked, for_release=for_release)


def _bound_atomic_snapshot(
    checked: ValidatedSourceManifest, *, for_release: bool
) -> LoadedAtomicSnapshot:
    manifest = checked.manifest
    if for_release:
        manifest.require_redistribution_allowed()
        if manifest.species is None or manifest.source_version is None:
            raise ValueError("release requires declared species and source version")
    candidates = [artifact for artifact in manifest.artifacts if artifact.role == "processed"]
    if len(candidates) != 1:
        raise ValueError("atomic source manifest requires one processed_artifact")
    artifact = candidates[0]
    loaded = load_atomic_snapshot(
        resolve_source_artifact(checked.data_root, artifact), expected_sha256=artifact.sha256
    )
    raw_hashes = {item.sha256 for item in manifest.artifacts if item.role == "raw"}
    for source in loaded.snapshot.sources:
        if source.source_hash not in raw_hashes:
            raise ValueError(f"snapshot source hash not bound to raw artifacts: {source.source_id}")
        if manifest.source_version is not None and source.source_version != manifest.source_version:
            raise ValueError("snapshot source version differs from manifest")
        if (
            manifest.source_access_date is not None
            and source.access_date != manifest.source_access_date
        ):
            raise ValueError("snapshot source access_date differs from manifest")
        if for_release and source.license_status is not LicenseStatus.REVIEWED:
            raise ValueError("snapshot source license is not reviewed; release blocked")
    for name, count in manifest.expected_counts:
        if len(getattr(loaded.snapshot, name)) != count:
            raise ValueError(f"snapshot {name} count differs from manifest")
    if manifest.species is not None and any(
        level.species != manifest.species for level in loaded.snapshot.levels
    ):
        raise ValueError("snapshot species differs from manifest")
    return loaded
