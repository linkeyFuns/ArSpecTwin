from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.learn.context_identity_v2 import (
    ContextIdentitySidecarV2,
    ContextIdentityV2,
    ContextRoleDigest,
    compute_context_v2_id,
    load_context_identity_sidecar,
)

ROLE_ORDER = (
    "source_demo_manifest",
    "atomic_snapshot",
    "line_selection",
    "preview_config",
)


def _roles() -> tuple[ContextRoleDigest, ...]:
    return tuple(
        ContextRoleDigest(role=role, sha256="sha256:" + f"{index:x}" * 64)
        for index, role in enumerate(ROLE_ORDER, start=1)
    )


def _preimage(roles: tuple[ContextRoleDigest, ...]) -> bytes:
    payload = {
        "identity_schema": "context-v2",
        "hash_algorithm": "sha256",
        "roles": [{"role": item.role, "sha256": item.sha256[7:]} for item in roles],
    }
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def test_context_v2_id_matches_canonical_preimage() -> None:
    roles = _roles()
    expected = "sha256:" + hashlib.sha256(_preimage(roles)).hexdigest()

    assert compute_context_v2_id(roles) == expected
    assert expected == "sha256:9da49c58bb1301f730ee61926028f4a157ae555f14109c3f12baec89652dd441"


def test_context_identity_rejects_changed_id_and_wrong_role_order() -> None:
    roles = _roles()
    identity = compute_context_v2_id(roles)

    ContextIdentityV2(
        schema_version="context-v2", hash_algorithm="sha256", id=identity, roles=roles
    )
    with pytest.raises(ValidationError):
        ContextIdentityV2(
            schema_version="context-v2",
            hash_algorithm="sha256",
            id="sha256:" + "0" * 64,
            roles=roles,
        )
    with pytest.raises(ValidationError):
        ContextIdentityV2(id=identity, roles=roles)
    with pytest.raises(ValueError, match="fixed role set and order"):
        compute_context_v2_id((roles[1], roles[0], roles[2], roles[3]))


def test_context_v2_ignores_source_paths_but_binds_source_digests() -> None:
    roles = _roles()
    with_paths = tuple(
        ContextRoleDigest(
            role=item.role, sha256=item.sha256, source_ref=f"sources/{item.role}.json"
        )
        for item in roles
    )
    changed_digest = (
        ContextRoleDigest(role=roles[0].role, sha256="sha256:" + "f" * 64),
        *roles[1:],
    )

    assert compute_context_v2_id(with_paths) == compute_context_v2_id(roles)
    assert compute_context_v2_id(changed_digest) != compute_context_v2_id(roles)


def test_context_identity_rejects_invalid_digest_and_extra_fields() -> None:
    with pytest.raises(ValidationError):
        ContextRoleDigest(role=ROLE_ORDER[0], sha256="not-a-digest")
    with pytest.raises(ValidationError):
        ContextRoleDigest(role=ROLE_ORDER[0], sha256="sha256:" + "a" * 64, unexpected=True)
    with pytest.raises(ValidationError):
        ContextRoleDigest(
            role=ROLE_ORDER[0], sha256="sha256:" + "a" * 64, source_ref="../outside.json"
        )


def test_context_identity_json_schema_is_generated_from_strict_models() -> None:
    schema = ContextIdentityV2.model_json_schema()

    assert schema["additionalProperties"] is False
    assert schema["properties"]["id"]["pattern"] == r"^sha256:[0-9a-f]{64}$"
    assert {"schema_version", "hash_algorithm", "id", "roles"}.issubset(
        schema["required"]
    )


def _write_context_identity_sidecar(root: Path) -> Path:
    roles: list[ContextRoleDigest] = []
    for role in ROLE_ORDER:
        source = root / "sources" / f"{role}.json"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(f"fixture:{role}", encoding="utf-8")
        roles.append(
            ContextRoleDigest(
                role=role,
                sha256=file_sha256(source),
                source_ref=source.relative_to(root).as_posix(),
            )
        )
    role_tuple = tuple(roles)
    payload = {
        "schema": "arspectwin.context-identity/2.0.0",
        "legacy_context_id": "sha256:legacy-id-preserved",
        "legacy_relation": "not_proven",
        "identity": {
            "schema_version": "context-v2",
            "hash_algorithm": "sha256",
            "id": compute_context_v2_id(role_tuple),
            "roles": [role.model_dump() for role in role_tuple],
        },
        "created_utc": "2026-10-23T10:00:00Z",
    }
    sidecar_path = root / "reports" / "context-identity.json"
    sidecar_path.parent.mkdir(parents=True, exist_ok=True)
    sidecar_path.write_text(json.dumps(payload), encoding="utf-8")
    return sidecar_path


def test_context_identity_sidecar_preserves_unproven_legacy_relation() -> None:
    sidecar = {
        "schema": "arspectwin.context-identity/2.0.0",
        "legacy_context_id": "sha256:old-id",
        "legacy_relation": "not_proven",
        "identity": {
            "schema_version": "context-v2",
            "hash_algorithm": "sha256",
            "id": compute_context_v2_id(_roles()),
            "roles": [role.model_dump() for role in _roles()],
        },
        "created_utc": "2026-10-23T10:00:00Z",
    }

    model = ContextIdentitySidecarV2.model_validate(sidecar)

    assert model.schema_id == "arspectwin.context-identity/2.0.0"
    assert model.legacy_context_id == "sha256:old-id"
    assert model.legacy_relation == "not_proven"
    sidecar["legacy_relation"] = "equivalent"
    with pytest.raises(ValidationError):
        ContextIdentitySidecarV2.model_validate(sidecar)


def test_context_identity_sidecar_loader_checks_all_referenced_source_hashes(
    tmp_path: Path,
) -> None:
    sidecar_path = _write_context_identity_sidecar(tmp_path)

    sidecar = load_context_identity_sidecar(sidecar_path, project_root=tmp_path)

    assert len(sidecar.identity.roles) == 4
    assert all(role.source_ref is not None for role in sidecar.identity.roles)

    source_ref = sidecar.identity.roles[0].source_ref
    assert source_ref is not None
    source_path = tmp_path / source_ref
    source_path.write_text("changed bytes", encoding="utf-8")
    with pytest.raises(ValueError, match="SOURCE_HASH_MISMATCH"):
        load_context_identity_sidecar(sidecar_path, project_root=tmp_path)


def test_context_identity_sidecar_loader_rejects_resolved_source_escape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sidecar_path = _write_context_identity_sidecar(tmp_path)
    payload = json.loads(sidecar_path.read_text(encoding="utf-8"))
    payload["identity"]["roles"][0]["source_ref"] = "sources/linked.json"
    linked_path = tmp_path / "sources/linked.json"
    linked_path.write_bytes((tmp_path / "sources/source_demo_manifest.json").read_bytes())
    sidecar_path.write_text(json.dumps(payload), encoding="utf-8")
    outside_path = tmp_path.parent / "outside-context-source.json"
    outside_path.write_bytes(linked_path.read_bytes())
    real_resolve = Path.resolve

    def resolve_link_target(path: Path, *, strict: bool = False) -> Path:
        if path == linked_path:
            return outside_path
        return real_resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_link_target)

    with pytest.raises(ValueError, match="SIDECAR_PATH_ESCAPE"):
        load_context_identity_sidecar(sidecar_path, project_root=tmp_path)


def test_context_identity_audit_cli_reports_checked_and_unprovided_sources_without_writes(
    tmp_path: Path,
) -> None:
    sidecar_path = _write_context_identity_sidecar(tmp_path)
    payload = json.loads(sidecar_path.read_text(encoding="utf-8"))
    payload["identity"]["roles"][1]["source_ref"] = None
    sidecar_path.write_text(json.dumps(payload), encoding="utf-8")
    before = {
        path.relative_to(tmp_path): path.read_bytes()
        for path in tmp_path.rglob("*")
        if path.is_file()
    }

    result = CliRunner().invoke(
        app,
        ["audit", "context-identity", str(sidecar_path), "--project-root", str(tmp_path)],
    )

    report = json.loads(result.stdout)
    assert result.exit_code == 0
    assert report["status"] == "audit_completed"
    assert report["legacy_relation"] == "not_proven"
    assert report["sources_checked"] == ["source_demo_manifest", "line_selection", "preview_config"]
    assert report["sources_not_provided"] == ["atomic_snapshot"]
    assert before == {
        path.relative_to(tmp_path): path.read_bytes()
        for path in tmp_path.rglob("*")
        if path.is_file()
    }


def test_context_identity_audit_cli_rejects_source_hash_mismatch(tmp_path: Path) -> None:
    sidecar_path = _write_context_identity_sidecar(tmp_path)
    role = json.loads(sidecar_path.read_text(encoding="utf-8"))["identity"]["roles"][0]
    (tmp_path / role["source_ref"]).write_text("tampered", encoding="utf-8")

    result = CliRunner().invoke(
        app,
        ["audit", "context-identity", str(sidecar_path), "--project-root", str(tmp_path)],
    )

    assert result.exit_code == 1
    assert "SOURCE_HASH_MISMATCH" in result.stderr
    assert result.stdout == ""


def test_context_identity_audit_cli_rejects_resolved_path_escape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sidecar_path = _write_context_identity_sidecar(tmp_path)
    linked_path = tmp_path / "sources/linked.json"
    linked_path.write_bytes((tmp_path / "sources/source_demo_manifest.json").read_bytes())
    payload = json.loads(sidecar_path.read_text(encoding="utf-8"))
    payload["identity"]["roles"][0]["source_ref"] = "sources/linked.json"
    sidecar_path.write_text(json.dumps(payload), encoding="utf-8")
    outside_path = tmp_path.parent / "outside-context-cli-source.json"
    outside_path.write_bytes(linked_path.read_bytes())
    real_resolve = Path.resolve

    def resolve_link_target(path: Path, *, strict: bool = False) -> Path:
        if path == linked_path:
            return outside_path
        return real_resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_link_target)
    result = CliRunner().invoke(
        app,
        ["audit", "context-identity", str(sidecar_path), "--project-root", str(tmp_path)],
    )

    assert result.exit_code == 1
    assert "SIDECAR_PATH_ESCAPE" in result.stderr
    assert result.stdout == ""
