"""Versioned physical-context identities for newly created artifacts."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Literal

from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.schemas import StrictModel

CONTEXT_ROLE_ORDER = (
    "source_demo_manifest",
    "atomic_snapshot",
    "line_selection",
    "preview_config",
)
SHA256_PATTERN = r"^sha256:[0-9a-f]{64}$"
UTC_Z_PATTERN = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$"


class ContextRoleDigest(StrictModel):
    """One source-content digest in the fixed context-v2 role inventory."""

    role: Literal[
        "source_demo_manifest", "atomic_snapshot", "line_selection", "preview_config"
    ]
    sha256: str = Field(pattern=SHA256_PATTERN)
    source_ref: str | None = None

    @model_validator(mode="after")
    def project_relative_source_ref(self) -> ContextRoleDigest:
        if self.source_ref is None:
            return self
        path = PurePosixPath(self.source_ref)
        if (
            "\\" in self.source_ref
            or path.is_absolute()
            or PureWindowsPath(self.source_ref).drive
            or PureWindowsPath(self.source_ref).is_absolute()
            or ".." in path.parts
            or "." in path.parts
            or str(path) != self.source_ref
        ):
            raise ValueError("source_ref must be a normalized project-root-relative path")
        return self


def _validate_role_order(roles: tuple[ContextRoleDigest, ...]) -> None:
    if tuple(item.role for item in roles) != CONTEXT_ROLE_ORDER:
        raise ValueError("context-v2 roles must match the fixed role set and order")


def _canonical_preimage(roles: tuple[ContextRoleDigest, ...]) -> bytes:
    _validate_role_order(roles)
    payload = {
        "identity_schema": "context-v2",
        "hash_algorithm": "sha256",
        "roles": [{"role": item.role, "sha256": item.sha256[7:]} for item in roles],
    }
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def compute_context_v2_id(roles: tuple[ContextRoleDigest, ...]) -> str:
    """Hash the versioned, canonical role/digest preimage; paths are provenance only."""
    return "sha256:" + hashlib.sha256(_canonical_preimage(roles)).hexdigest()


class ContextIdentityV2(StrictModel):
    """Validated context-v2 identity payload suitable for a future sidecar."""

    schema_version: Literal["context-v2"]
    hash_algorithm: Literal["sha256"]
    id: str = Field(pattern=SHA256_PATTERN)
    roles: tuple[ContextRoleDigest, ...] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def id_matches_roles(self) -> ContextIdentityV2:
        _validate_role_order(self.roles)
        if self.id != compute_context_v2_id(self.roles):
            raise ValueError("context-v2 id does not match its role digests")
        return self


class ContextIdentitySidecarV2(StrictModel):
    """Versioned context-v2 identity while keeping legacy equivalence unproven."""

    schema_id: Literal["arspectwin.context-identity/2.0.0"] = Field(alias="schema")
    legacy_context_id: str
    legacy_relation: Literal["not_proven"]
    identity: ContextIdentityV2
    created_utc: str = Field(pattern=UTC_Z_PATTERN)

    @model_validator(mode="after")
    def valid_utc_timestamp(self) -> ContextIdentitySidecarV2:
        datetime.fromisoformat(self.created_utc.replace("Z", "+00:00"))
        return self


def load_context_identity_sidecar(
    sidecar_path: str | Path, *, project_root: str | Path
) -> ContextIdentitySidecarV2:
    """Load a context identity sidecar and verify every source reference it includes."""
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
    sidecar = ContextIdentitySidecarV2.model_validate(payload)

    for role in sidecar.identity.roles:
        if role.source_ref is None:
            continue
        source = (root / PurePosixPath(role.source_ref)).resolve(strict=True)
        if not source.is_relative_to(root):
            raise ValueError("SIDECAR_PATH_ESCAPE")
        if not source.is_file():
            raise ValueError("SOURCE_FILE_NOT_FOUND")
        if file_sha256(source) != role.sha256:
            raise ValueError("SOURCE_HASH_MISMATCH")
    return sidecar
