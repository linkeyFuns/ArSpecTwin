"""Hash-bound portable backup and restore for completed synthetic runs."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from arspectwin.atomic.io import file_sha256
from arspectwin.run import (
    _MANIFEST,
    _RECEIPT,
    RunBlockedError,
    _canonical,
    _digest,
    _read_json,
    _write_json,
    validate_run_artifact,
)

_MAX_ENTRIES = 10_000
_MAX_TOTAL_BYTES = 1_073_741_824


def _safe_archive_name(value: str) -> str:
    path = PurePosixPath(value)
    if (
        not value
        or path.is_absolute()
        or ".." in path.parts
        or "\\" in value
        or ":" in value
        or path.as_posix() != value
        or value in {".", _MANIFEST, _RECEIPT}
    ):
        raise RunBlockedError("portable_path_invalid", f"unsafe archive path: {value!r}")
    return value


def _receipt_path(archive_path: Path) -> Path:
    return archive_path.with_name(archive_path.name + ".receipt.json")


def _check_archive_file(path: Path) -> None:
    if path.is_symlink() or not path.is_file():
        raise RunBlockedError("portable_archive_missing", f"archive is missing or invalid: {path}")


def _read_archive_inventory(
    archive_path: Path,
) -> tuple[dict[str, bytes], dict[str, Any], dict[str, Any]]:
    _check_archive_file(archive_path)
    try:
        with zipfile.ZipFile(archive_path) as archive:
            infos = archive.infolist()
            if (
                len(infos) > _MAX_ENTRIES
                or sum(info.file_size for info in infos) > _MAX_TOTAL_BYTES
            ):
                raise RunBlockedError(
                    "portable_archive_too_large", "archive exceeds software limits"
                )
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                raise RunBlockedError(
                    "portable_archive_invalid", "archive contains duplicate paths"
                )
            for info in infos:
                if info.filename not in {_MANIFEST, _RECEIPT}:
                    _safe_archive_name(info.filename)
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise RunBlockedError(
                        "portable_link_forbidden", "archive links are not allowed"
                    )
            if _MANIFEST not in names or _RECEIPT not in names:
                raise RunBlockedError(
                    "portable_archive_invalid", "manifest and receipt are required"
                )
            payloads = {name: archive.read(name) for name in names}
    except (OSError, zipfile.BadZipFile, RuntimeError) as error:
        raise RunBlockedError("portable_archive_invalid", str(error)) from error
    try:
        manifest = json.loads(payloads[_MANIFEST].decode("utf-8"))
        receipt = json.loads(payloads[_RECEIPT].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RunBlockedError(
            "portable_archive_invalid", "manifest or receipt is not UTF-8 JSON"
        ) from error
    if not isinstance(manifest, dict) or not isinstance(receipt, dict):
        raise RunBlockedError("portable_archive_invalid", "manifest and receipt must be objects")
    body = {key: value for key, value in receipt.items() if key != "content_sha256"}
    if receipt.get("content_sha256") != _digest(body):
        raise RunBlockedError(
            "portable_receipt_hash_mismatch", "archive receipt hash does not match"
        )
    if (
        receipt.get("manifest_sha256")
        != "sha256:" + hashlib.sha256(payloads[_MANIFEST]).hexdigest()
    ):
        raise RunBlockedError(
            "portable_manifest_hash_mismatch", "archive manifest hash does not match"
        )
    if receipt.get("status") != "completed" or receipt.get("synthetic_test_only") is not True:
        raise RunBlockedError(
            "portable_run_not_completed", "only completed synthetic runs are portable"
        )
    records = manifest.get("artifacts")
    if not isinstance(records, list):
        raise RunBlockedError("portable_manifest_invalid", "manifest artifacts must be a list")
    expected_names = {_MANIFEST, _RECEIPT}
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("path"), str):
            raise RunBlockedError("portable_manifest_invalid", "invalid artifact record")
        name = _safe_archive_name(record["path"])
        expected_names.add(name)
        payload = payloads.get(name)
        if payload is None or len(payload) != record.get("bytes"):
            raise RunBlockedError("portable_artifact_missing", f"artifact size differs: {name}")
        if "sha256:" + hashlib.sha256(payload).hexdigest() != record.get("sha256"):
            raise RunBlockedError(
                "portable_artifact_hash_mismatch", f"artifact hash differs: {name}"
            )
    if expected_names != set(payloads):
        raise RunBlockedError("portable_inventory_mismatch", "archive contains unlisted artifacts")
    if receipt.get("scientific_validation_performed") is not False:
        raise RunBlockedError(
            "portable_scientific_claim_forbidden",
            "synthetic archive cannot claim scientific validation",
        )
    if manifest.get("synthetic_test_only") is not True:
        raise RunBlockedError(
            "portable_scientific_claim_forbidden", "archive manifest is not explicitly synthetic"
        )
    try:
        input_snapshot = json.loads(payloads["run.input.json"].decode("utf-8"))
        result = json.loads(payloads["result.json"].decode("utf-8"))
    except (KeyError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RunBlockedError(
            "portable_archive_invalid", "input or result JSON is invalid"
        ) from error
    input_config = input_snapshot.get("config") if isinstance(input_snapshot, dict) else None
    config_raw = (
        input_snapshot.get("config_bytes_utf8") if isinstance(input_snapshot, dict) else None
    )
    snapshot_config_sha256 = (
        "sha256:" + hashlib.sha256(config_raw.encode("utf-8")).hexdigest()
        if isinstance(config_raw, str)
        else None
    )
    bound_config = None
    if isinstance(config_raw, str):
        try:
            bound_config = json.loads(config_raw)
        except json.JSONDecodeError as error:
            raise RunBlockedError(
                "portable_archive_invalid", "bound config bytes are not valid JSON"
            ) from error
    if (
        not isinstance(input_config, dict)
        or input_config.get("synthetic_test_only") is not True
        or bound_config != input_config
        or not isinstance(bound_config, dict)
        or bound_config.get("synthetic_test_only") is not True
        or snapshot_config_sha256 is None
        or snapshot_config_sha256 != receipt.get("config_sha256")
        or input_snapshot.get("config_sha256") != snapshot_config_sha256
    ):
        raise RunBlockedError(
            "portable_scientific_claim_forbidden", "archive input is not a bound synthetic config"
        )
    if (
        not isinstance(result, dict)
        or result.get("synthetic_test_only") is not True
        or result.get("scientific_validation_performed") is not False
    ):
        raise RunBlockedError(
            "portable_scientific_claim_forbidden", "archive result has invalid synthetic semantics"
        )
    folded = [name.casefold() for name in payloads]
    if len(folded) != len(set(folded)):
        raise RunBlockedError(
            "portable_name_conflict", "archive paths alias on case-insensitive systems"
        )
    for name in payloads:
        parts = PurePosixPath(name).parts
        for length in range(1, len(parts)):
            prefix = str(PurePosixPath(*parts[:length]))
            if prefix in payloads or prefix.casefold() in folded:
                raise RunBlockedError(
                    "portable_name_conflict", "archive file/directory paths conflict"
                )
    return payloads, manifest, receipt


def backup_run(directory: str | Path, archive_path: str | Path) -> dict[str, object]:
    validated = validate_run_artifact(directory)
    source = Path(directory)
    target = Path(archive_path)
    if target.exists():
        raise RunBlockedError("portable_archive_exists", "archive path must not already exist")
    sidecar = _receipt_path(target)
    if sidecar.exists() or sidecar.is_symlink():
        raise RunBlockedError("portable_receipt_exists", "archive sidecar receipt already exists")
    source_root = source.resolve()
    if target.resolve().is_relative_to(source_root) or sidecar.resolve().is_relative_to(
        source_root
    ):
        raise RunBlockedError(
            "portable_target_inside_run", "archive and sidecar must be outside the source run"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    manifest = _read_json(source / _MANIFEST)
    try:
        with zipfile.ZipFile(target, mode="x", compression=zipfile.ZIP_DEFLATED) as archive:
            for record in manifest["artifacts"]:
                name = _safe_archive_name(record["path"])
                archive.write(source / name, arcname=name)
            archive.write(source / _MANIFEST, arcname=_MANIFEST)
            archive.write(source / _RECEIPT, arcname=_RECEIPT)
    except OSError as error:
        raise RunBlockedError("portable_backup_failed", str(error)) from error
    receipt: dict[str, object] = {
        "schema_version": "1.0.0",
        "status": "completed",
        "synthetic_test_only": True,
        "archive_file": target.name,
        "archive_sha256": file_sha256(target),
        "manifest_sha256": validated["manifest_sha256"],
        "run_receipt_sha256": validated["receipt_sha256"],
        "artifact_count": validated["artifact_count"],
        "scientific_validation_performed": False,
        "absolute_paths_omitted": True,
    }
    receipt["content_sha256"] = _digest(receipt)
    _write_json(sidecar, receipt)
    return {"archive": str(target), "receipt": str(sidecar), **receipt}


def restore_run(archive_path: str | Path, output: str | Path) -> dict[str, object]:
    source = Path(archive_path)
    target = Path(output)
    if target.exists():
        raise RunBlockedError("restore_output_exists", "restore target must not already exist")
    sidecar = target.with_name(target.name + ".restore.receipt.json")
    if sidecar.exists() or sidecar.is_symlink():
        raise RunBlockedError("restore_receipt_exists", "restore sidecar receipt already exists")
    payloads, _, archive_receipt = _read_archive_inventory(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=target.name + ".partial-", dir=target.parent))
    receipt_temp: Path | None = None
    try:
        for name, payload in payloads.items():
            destination = staging / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as stream:
                stream.write(payload)
        validated = validate_run_artifact(staging)
        receipt: dict[str, object] = {
            "schema_version": "1.0.0",
            "status": "completed",
            "synthetic_test_only": True,
            "archive_sha256": file_sha256(source),
            "archive_receipt_sha256": archive_receipt["content_sha256"],
            "restored_receipt_sha256": validated["receipt_sha256"],
            "manifest_sha256": validated["manifest_sha256"],
            "artifact_count": validated["artifact_count"],
            "automatic_resume": False,
            "scientific_validation_performed": False,
        }
        receipt["content_sha256"] = _digest(receipt)
        descriptor, temp_name = tempfile.mkstemp(
            prefix=sidecar.name + ".partial-", dir=target.parent
        )
        receipt_temp = Path(temp_name)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(_canonical(receipt) + b"\n")
        staging.rename(target)
        try:
            receipt_temp.rename(sidecar)
        except Exception:
            target.rename(staging)
            raise
    except Exception as error:
        raise RunBlockedError(
            "portable_restore_failed",
            "restore failed; target was not completed; "
            f"staging={staging}; receipt_temp={receipt_temp}: {error}",
        ) from error
    return {"restored": str(target), "receipt": str(sidecar), **receipt}


def validate_portable_receipt(
    receipt_path: str | Path, archive_path: str | Path
) -> dict[str, object]:
    sidecar = Path(receipt_path)
    archive = Path(archive_path)
    receipt = _read_json(sidecar)
    body = {key: value for key, value in receipt.items() if key != "content_sha256"}
    if receipt.get("content_sha256") != _digest(body):
        raise RunBlockedError(
            "portable_receipt_hash_mismatch", "sidecar receipt hash does not match"
        )
    if receipt.get("status") != "completed" or receipt.get("synthetic_test_only") is not True:
        raise RunBlockedError(
            "portable_run_not_completed", "sidecar is not a completed synthetic receipt"
        )
    if receipt.get("scientific_validation_performed") is not False:
        raise RunBlockedError(
            "portable_scientific_claim_forbidden", "sidecar cannot claim scientific validation"
        )
    if receipt.get("archive_sha256") != file_sha256(archive):
        raise RunBlockedError("portable_archive_hash_mismatch", "archive hash differs from sidecar")
    payloads, manifest, archived = _read_archive_inventory(archive)
    if receipt.get("manifest_sha256") != archived.get("manifest_sha256"):
        raise RunBlockedError(
            "portable_manifest_hash_mismatch", "sidecar manifest identity differs"
        )
    archived_receipt_file_sha256 = "sha256:" + hashlib.sha256(payloads[_RECEIPT]).hexdigest()
    if receipt.get("run_receipt_sha256") != archived_receipt_file_sha256:
        raise RunBlockedError(
            "portable_run_receipt_hash_mismatch", "sidecar run receipt identity differs"
        )
    if receipt.get("artifact_count") != len(manifest["artifacts"]):
        raise RunBlockedError("portable_inventory_mismatch", "sidecar artifact count differs")
    return {
        "status": "valid",
        "synthetic_test_only": True,
        "archive_sha256": receipt["archive_sha256"],
    }
