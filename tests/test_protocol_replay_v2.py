from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.learn.protocol_replay_v2 import (
    ProtocolReplaySidecarV2,
    inspect_protocol_replay_sidecar,
    load_protocol_replay_sidecar,
)

SHA = "sha256:" + "a" * 64


def _payload() -> dict[str, object]:
    return {
        "schema": "arspectwin.protocol-replay/2.0.0",
        "parent_protocol": {
            "path": "reports/legacy/protocol.json",
            "actual_sha256": SHA,
            "declared_sha256": "sha256:" + "b" * 64,
        },
        "legacy_status": "unresolved_hash_mismatch",
        "source_records": [
            {
                "role": "source_demo_manifest",
                "path": "reports/source/manifest.json",
                "declared_sha256": SHA,
                "actual_sha256": SHA,
                "status": "matched",
            }
        ],
        "replay": {
            "state": "blocked",
            "adapter": {"id": "protocol-replay-v2", "sha256": SHA},
            "inputs": [],
            "outputs": [],
        },
        "created_utc": "2026-10-23T10:00:00Z",
    }


def _write_readable_sidecar(root: Path) -> Path:
    contents = {
        "reports/legacy/protocol.json": b"legacy protocol bytes",
        "reports/source/manifest.json": b"bound source bytes",
        "reports/replay/input.json": b"replay input",
        "reports/replay/output.json": b"replay output",
    }
    for relative, data in contents.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    payload = _payload()
    payload["parent_protocol"]["actual_sha256"] = "sha256:" + hashlib.sha256(  # type: ignore[index]
        contents["reports/legacy/protocol.json"]
    ).hexdigest()
    payload["source_records"][0]["declared_sha256"] = "sha256:" + hashlib.sha256(  # type: ignore[index]
        contents["reports/source/manifest.json"]
    ).hexdigest()
    payload["source_records"][0]["actual_sha256"] = payload["source_records"][0][  # type: ignore[index]
        "declared_sha256"
    ]
    payload["replay"]["inputs"] = [  # type: ignore[index]
        {
            "path": "reports/replay/input.json",
            "sha256": "sha256:" + hashlib.sha256(contents["reports/replay/input.json"]).hexdigest(),
        }
    ]
    payload["replay"]["outputs"] = [  # type: ignore[index]
        {
            "path": "reports/replay/output.json",
            "sha256": "sha256:" + hashlib.sha256(
                contents["reports/replay/output.json"]
            ).hexdigest(),
        }
    ]
    sidecar = root / "reports/sidecar.json"
    sidecar.write_text(json.dumps(payload), encoding="utf-8")
    return sidecar


def test_protocol_replay_sidecar_accepts_unresolved_legacy_hash_mismatch() -> None:
    model = ProtocolReplaySidecarV2.model_validate(_payload())

    assert model.legacy_status == "unresolved_hash_mismatch"
    assert model.parent_protocol.actual_sha256 != model.parent_protocol.declared_sha256
    assert model.replay.state == "blocked"


def test_protocol_replay_sidecar_rejects_source_status_mismatch() -> None:
    payload = _payload()
    payload["source_records"][0]["status"] = "mismatched"  # type: ignore[index]

    with pytest.raises(ValidationError):
        ProtocolReplaySidecarV2.model_validate(payload)


def test_protocol_replay_sidecar_rejects_unsafe_paths_and_duplicate_roles() -> None:
    payload = _payload()
    payload["parent_protocol"]["path"] = "reports/../outside.json"  # type: ignore[index]
    with pytest.raises(ValidationError):
        ProtocolReplaySidecarV2.model_validate(payload)

    payload = _payload()
    payload["source_records"].append(payload["source_records"][0])  # type: ignore[index]
    with pytest.raises(ValidationError):
        ProtocolReplaySidecarV2.model_validate(payload)


def test_protocol_replay_sidecar_rejects_output_overwrite_and_invalid_utc_date() -> None:
    payload = _payload()
    payload["replay"]["outputs"] = [  # type: ignore[index]
        {"path": "reports/legacy/protocol.json", "sha256": SHA}
    ]
    with pytest.raises(ValidationError):
        ProtocolReplaySidecarV2.model_validate(payload)

    payload = _payload()
    payload["created_utc"] = "2026-13-23T10:00:00Z"
    with pytest.raises(ValidationError):
        ProtocolReplaySidecarV2.model_validate(payload)


def test_protocol_replay_sidecar_rejects_unresolved_state_laundering_and_extra_fields() -> None:
    payload = _payload()
    payload["legacy_status"] = "validated"
    with pytest.raises(ValidationError):
        ProtocolReplaySidecarV2.model_validate(payload)

    payload = _payload()
    payload["unexpected"] = True
    with pytest.raises(ValidationError):
        ProtocolReplaySidecarV2.model_validate(payload)


def test_protocol_replay_sidecar_exposes_strict_json_schema() -> None:
    schema = ProtocolReplaySidecarV2.model_json_schema()

    assert schema["additionalProperties"] is False
    assert "schema" in schema["required"]


def test_read_only_loader_checks_all_referenced_file_hashes(tmp_path: Path) -> None:
    sidecar_path = _write_readable_sidecar(tmp_path)

    sidecar = load_protocol_replay_sidecar(sidecar_path, project_root=tmp_path)

    assert sidecar.legacy_status == "unresolved_hash_mismatch"
    assert sidecar.parent_protocol.actual_sha256 != sidecar.parent_protocol.declared_sha256


def test_read_only_loader_rejects_changed_referenced_file_hashes(tmp_path: Path) -> None:
    cases = (
        ("reports/legacy/protocol.json", "PARENT_HASH_MISMATCH"),
        ("reports/source/manifest.json", "SOURCE_HASH_MISMATCH"),
        ("reports/replay/input.json", "REPLAY_FILE_HASH_MISMATCH"),
        ("reports/replay/output.json", "REPLAY_FILE_HASH_MISMATCH"),
    )
    for index, (relative_path, error_code) in enumerate(cases):
        root = tmp_path / str(index)
        sidecar_path = _write_readable_sidecar(root)
        (root / relative_path).write_bytes(b"changed bytes")
        with pytest.raises(ValueError, match=error_code):
            load_protocol_replay_sidecar(sidecar_path, project_root=root)


def test_read_only_loader_rejects_resolved_path_escape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "project"
    sidecar_path = _write_readable_sidecar(root)
    outside = tmp_path / "outside.json"
    outside.write_bytes(b"outside")
    escaped_candidate = root / "reports/source/linked.json"
    payload = json.loads(sidecar_path.read_text(encoding="utf-8"))
    payload["source_records"][0]["path"] = "reports/source/linked.json"
    payload["source_records"][0]["declared_sha256"] = "sha256:" + hashlib.sha256(
        outside.read_bytes()
    ).hexdigest()
    payload["source_records"][0]["actual_sha256"] = payload["source_records"][0][
        "declared_sha256"
    ]
    sidecar_path.write_text(json.dumps(payload), encoding="utf-8")
    real_resolve = Path.resolve

    def resolve_link_target(path: Path, *, strict: bool = False) -> Path:
        if path == escaped_candidate:
            return outside
        return real_resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_link_target)

    with pytest.raises(ValueError, match="SIDECAR_PATH_ESCAPE"):
        load_protocol_replay_sidecar(sidecar_path, project_root=root)


def test_read_only_loader_rejects_output_resolving_to_parent_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "project"
    sidecar_path = _write_readable_sidecar(root)
    output_alias = root / "reports/replay/output-alias.json"
    payload = json.loads(sidecar_path.read_text(encoding="utf-8"))
    payload["replay"]["outputs"][0]["path"] = "reports/replay/output-alias.json"
    sidecar_path.write_text(json.dumps(payload), encoding="utf-8")
    parent_file = (root / "reports/legacy/protocol.json").resolve()
    real_resolve = Path.resolve

    def resolve_output_alias(path: Path, *, strict: bool = False) -> Path:
        if path == output_alias:
            return parent_file
        return real_resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_output_alias)

    with pytest.raises(ValueError, match="REPLAY_OUTPUT_OVERWRITE"):
        load_protocol_replay_sidecar(sidecar_path, project_root=root)


def test_read_only_loader_accepts_absent_source_only_when_marked_missing(tmp_path: Path) -> None:
    sidecar_path = _write_readable_sidecar(tmp_path)
    payload = json.loads(sidecar_path.read_text(encoding="utf-8"))
    payload["source_records"][0]["actual_sha256"] = None
    payload["source_records"][0]["status"] = "missing"
    sidecar_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="SOURCE_RECORD_MISSING_STATE_MISMATCH"):
        load_protocol_replay_sidecar(sidecar_path, project_root=tmp_path)

    payload["source_records"][0]["path"] = "reports/source/not-present.json"
    sidecar_path.write_text(json.dumps(payload), encoding="utf-8")

    loaded = load_protocol_replay_sidecar(sidecar_path, project_root=tmp_path)

    assert loaded.source_records[0].status == "missing"


def test_read_only_inspection_reports_integrity_without_resolving_legacy_status(
    tmp_path: Path,
) -> None:
    sidecar_path = _write_readable_sidecar(tmp_path)
    before = sidecar_path.read_bytes()

    report = inspect_protocol_replay_sidecar(sidecar_path, project_root=tmp_path)

    assert report.schema_id == "arspectwin.protocol-replay-audit/1.0.0"
    assert report.status == "audit_completed"
    assert report.legacy_status == "unresolved_hash_mismatch"
    assert report.replay_state == "blocked"
    assert report.source_counts == {"matched": 1, "missing": 0, "mismatched": 0}
    assert report.verified_file_count == 4
    assert sidecar_path.read_bytes() == before


def test_read_only_inspection_counts_missing_sources_but_does_not_claim_verification(
    tmp_path: Path,
) -> None:
    sidecar_path = _write_readable_sidecar(tmp_path)
    payload = json.loads(sidecar_path.read_text(encoding="utf-8"))
    payload["source_records"][0]["path"] = "reports/source/not-present.json"
    payload["source_records"][0]["actual_sha256"] = None
    payload["source_records"][0]["status"] = "missing"
    sidecar_path.write_text(json.dumps(payload), encoding="utf-8")

    report = inspect_protocol_replay_sidecar(sidecar_path, project_root=tmp_path)

    assert report.status == "audit_completed"
    assert report.source_counts == {"matched": 0, "missing": 1, "mismatched": 0}
    assert report.verified_file_count == 3
    assert report.missing_source_roles == ("source_demo_manifest",)


def test_protocol_replay_audit_cli_prints_json_without_writing(tmp_path: Path) -> None:
    sidecar_path = _write_readable_sidecar(tmp_path)
    before = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}

    result = CliRunner().invoke(
        app,
        ["audit", "protocol-replay", str(sidecar_path), "--project-root", str(tmp_path)],
    )

    report = json.loads(result.stdout)
    after = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}
    assert result.exit_code == 0
    assert report["schema"] == "arspectwin.protocol-replay-audit/1.0.0"
    assert report["status"] == "audit_completed"
    assert report["legacy_status"] == "unresolved_hash_mismatch"
    assert after == before


def test_protocol_replay_audit_cli_rejects_changed_parent_hash(tmp_path: Path) -> None:
    sidecar_path = _write_readable_sidecar(tmp_path)
    (tmp_path / "reports/legacy/protocol.json").write_bytes(b"tampered")

    result = CliRunner().invoke(
        app,
        ["audit", "protocol-replay", str(sidecar_path), "--project-root", str(tmp_path)],
    )

    assert result.exit_code == 1
    assert "PARENT_HASH_MISMATCH" in result.output


def test_protocol_replay_audit_cli_rejects_resolved_reference_escape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sidecar_path = _write_readable_sidecar(tmp_path)
    payload = json.loads(sidecar_path.read_text(encoding="utf-8"))
    payload["source_records"][0]["path"] = "reports/source/linked.json"
    linked_path = tmp_path / "reports/source/linked.json"
    linked_path.write_bytes((tmp_path / "reports/source/manifest.json").read_bytes())
    sidecar_path.write_text(json.dumps(payload), encoding="utf-8")
    outside_path = tmp_path.parent / "outside-source.json"
    outside_path.write_bytes(linked_path.read_bytes())
    real_resolve = Path.resolve

    def resolve_link_target(path: Path, *, strict: bool = False) -> Path:
        if path == linked_path:
            return outside_path
        return real_resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_link_target)
    result = CliRunner().invoke(
        app,
        ["audit", "protocol-replay", str(sidecar_path), "--project-root", str(tmp_path)],
    )

    assert result.exit_code == 1
    assert "SIDECAR_PATH_ESCAPE" in result.output
