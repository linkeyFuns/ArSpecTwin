"""Strict data model for protocol replay sidecars; performs no file I/O."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Literal

from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.schemas import StrictModel

SHA256_PATTERN = r"^sha256:[0-9a-f]{64}$"
UTC_Z_PATTERN = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$"


def _validate_project_path(value: str) -> str:
    path = PurePosixPath(value)
    if (
        not value
        or "\\" in value
        or path.is_absolute()
        or PureWindowsPath(value).drive
        or PureWindowsPath(value).is_absolute()
        or not path.parts
        or ".." in path.parts
        or "." in path.parts
        or str(path) != value
    ):
        raise ValueError("path must be a normalized project-root-relative path")
    return value


class ParentProtocol(StrictModel):
    path: str = Field(min_length=1)
    actual_sha256: str = Field(pattern=SHA256_PATTERN)
    declared_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def safe_path(self) -> ParentProtocol:
        _validate_project_path(self.path)
        return self


class SourceRecordResult(StrictModel):
    role: str = Field(min_length=1)
    path: str = Field(min_length=1)
    declared_sha256: str = Field(pattern=SHA256_PATTERN)
    actual_sha256: str | None = Field(pattern=SHA256_PATTERN, default=None)
    status: Literal["matched", "missing", "mismatched"]

    @model_validator(mode="after")
    def consistent_status_and_path(self) -> SourceRecordResult:
        _validate_project_path(self.path)
        if self.status == "missing" and self.actual_sha256 is not None:
            raise ValueError("missing source must not have an actual digest")
        if self.status == "matched" and self.actual_sha256 != self.declared_sha256:
            raise ValueError("matched source digests must be equal")
        if self.status == "mismatched" and (
            self.actual_sha256 is None or self.actual_sha256 == self.declared_sha256
        ):
            raise ValueError("mismatched source digests must differ and be present")
        return self


class ReplayFileDigest(StrictModel):
    path: str = Field(min_length=1)
    sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def safe_path(self) -> ReplayFileDigest:
        _validate_project_path(self.path)
        return self


class ReplayAdapter(StrictModel):
    id: str = Field(min_length=1)
    sha256: str = Field(pattern=SHA256_PATTERN)


class ProtocolReplay(StrictModel):
    state: Literal["blocked", "passed", "failed"]
    adapter: ReplayAdapter
    inputs: tuple[ReplayFileDigest, ...] = ()
    outputs: tuple[ReplayFileDigest, ...] = ()

    @model_validator(mode="after")
    def unique_and_separate_paths(self) -> ProtocolReplay:
        paths = [item.path for item in (*self.inputs, *self.outputs)]
        if len(paths) != len(set(paths)):
            raise ValueError("replay input/output paths must be unique")
        return self


class ProtocolReplaySidecarV2(StrictModel):
    schema_id: Literal["arspectwin.protocol-replay/2.0.0"] = Field(alias="schema")
    parent_protocol: ParentProtocol
    legacy_status: Literal["unresolved_hash_mismatch", "unresolved_semantics"]
    source_records: tuple[SourceRecordResult, ...] = Field(min_length=1)
    replay: ProtocolReplay
    created_utc: str = Field(pattern=UTC_Z_PATTERN)

    @model_validator(mode="after")
    def unique_source_roles(self) -> ProtocolReplaySidecarV2:
        roles = [record.role for record in self.source_records]
        if len(roles) != len(set(roles)):
            raise ValueError("source record roles must be unique")
        datetime.fromisoformat(self.created_utc.replace("Z", "+00:00"))
        protected_paths = {
            self.parent_protocol.path,
            *(record.path for record in self.source_records),
            *(item.path for item in self.replay.inputs),
        }
        if protected_paths.intersection(item.path for item in self.replay.outputs):
            raise ValueError("replay outputs must not overwrite parent or input files")
        return self


class ProtocolReplayAuditReport(StrictModel):
    """Read-only integrity summary; it makes no claim about legacy validity."""

    schema_id: Literal["arspectwin.protocol-replay-audit/1.0.0"] = Field(alias="schema")
    status: Literal["audit_completed"]
    sidecar_path: str
    parent_protocol_path: str
    parent_protocol_actual_sha256: str = Field(pattern=SHA256_PATTERN)
    parent_protocol_declared_sha256: str = Field(pattern=SHA256_PATTERN)
    legacy_status: Literal["unresolved_hash_mismatch", "unresolved_semantics"]
    replay_state: Literal["blocked", "passed", "failed"]
    source_counts: dict[Literal["matched", "missing", "mismatched"], int]
    missing_source_roles: tuple[str, ...]
    mismatched_source_roles: tuple[str, ...]
    verified_file_count: int = Field(ge=1)


def _resolve_project_file(root: Path, relative_path: str, *, must_exist: bool) -> Path:
    target = (root / relative_path).resolve(strict=must_exist)
    if not target.is_relative_to(root):
        raise ValueError("SIDECAR_PATH_ESCAPE")
    if must_exist and not target.is_file():
        raise ValueError("SIDECAR_FILE_NOT_FOUND")
    return target


def _require_file_hash(path: Path, expected_sha256: str, error_code: str) -> None:
    if file_sha256(path) != expected_sha256:
        raise ValueError(error_code)


def load_protocol_replay_sidecar(
    sidecar_path: str | Path, *, project_root: str | Path
) -> ProtocolReplaySidecarV2:
    """Read and validate a sidecar and every referenced file without modifying artifacts."""
    root = Path(project_root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("PROJECT_ROOT_NOT_DIRECTORY")
    candidate = Path(sidecar_path)
    if not candidate.is_absolute():
        candidate = root / candidate
    sidecar_file = candidate.resolve(strict=True)
    if not sidecar_file.is_relative_to(root):
        raise ValueError("SIDECAR_PATH_ESCAPE")
    if not sidecar_file.is_file():
        raise ValueError("SIDECAR_FILE_NOT_FOUND")

    payload = json.loads(sidecar_file.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("SIDECAR_SCHEMA_INVALID")
    sidecar = ProtocolReplaySidecarV2.model_validate(payload)

    parent = _resolve_project_file(root, sidecar.parent_protocol.path, must_exist=True)
    _require_file_hash(parent, sidecar.parent_protocol.actual_sha256, "PARENT_HASH_MISMATCH")
    protected_files = {parent}

    for record in sidecar.source_records:
        source = _resolve_project_file(root, record.path, must_exist=record.status != "missing")
        if record.status == "missing":
            if source.exists():
                raise ValueError("SOURCE_RECORD_MISSING_STATE_MISMATCH")
        else:
            _require_file_hash(source, record.actual_sha256 or "", "SOURCE_HASH_MISMATCH")
            protected_files.add(source)

    for item in sidecar.replay.inputs:
        path = _resolve_project_file(root, item.path, must_exist=True)
        _require_file_hash(path, item.sha256, "REPLAY_FILE_HASH_MISMATCH")
        protected_files.add(path)
    for item in sidecar.replay.outputs:
        path = _resolve_project_file(root, item.path, must_exist=True)
        if path in protected_files:
            raise ValueError("REPLAY_OUTPUT_OVERWRITE")
        _require_file_hash(path, item.sha256, "REPLAY_FILE_HASH_MISMATCH")
    return sidecar


def inspect_protocol_replay_sidecar(
    sidecar_path: str | Path, *, project_root: str | Path
) -> ProtocolReplayAuditReport:
    """Return an in-memory audit report after verifying the sidecar's current file bindings."""
    root = Path(project_root).resolve(strict=True)
    candidate = Path(sidecar_path)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved_sidecar = candidate.resolve(strict=True)
    sidecar = load_protocol_replay_sidecar(resolved_sidecar, project_root=root)

    counts: dict[Literal["matched", "missing", "mismatched"], int] = {
        "matched": 0,
        "missing": 0,
        "mismatched": 0,
    }
    for record in sidecar.source_records:
        counts[record.status] += 1
    verified_file_count = (
        1
        + sum(record.status != "missing" for record in sidecar.source_records)
        + len(sidecar.replay.inputs)
        + len(sidecar.replay.outputs)
    )
    return ProtocolReplayAuditReport(
        schema="arspectwin.protocol-replay-audit/1.0.0",
        status="audit_completed",
        sidecar_path=resolved_sidecar.relative_to(root).as_posix(),
        parent_protocol_path=sidecar.parent_protocol.path,
        parent_protocol_actual_sha256=sidecar.parent_protocol.actual_sha256,
        parent_protocol_declared_sha256=sidecar.parent_protocol.declared_sha256,
        legacy_status=sidecar.legacy_status,
        replay_state=sidecar.replay.state,
        source_counts=counts,
        missing_source_roles=tuple(
            record.role for record in sidecar.source_records if record.status == "missing"
        ),
        mismatched_source_roles=tuple(
            record.role for record in sidecar.source_records if record.status == "mismatched"
        ),
        verified_file_count=verified_file_count,
    )
