import hashlib
import json
import shutil
from pathlib import Path

import pytest
import yaml
from test_atomic_io import SYNTHETIC_YAML

from arspectwin.atomic.manifest import (
    load_atomic_snapshot_from_manifest,
    load_source_manifest,
    validate_source_manifest,
)


def _hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _bundle(root: Path) -> tuple[Path, dict]:
    (root / "data").mkdir(parents=True)
    raw = b"synthetic-source-only; no external atomic measurements\n"
    (root / "data/raw.txt").write_bytes(raw)
    snapshot = SYNTHETIC_YAML.replace("sha256:" + "0" * 64, "sha256:" + _hash(raw)).encode()
    (root / "data/snapshot.yaml").write_bytes(snapshot)
    payload = {
        "schema_version": "1.0.0",
        "manifest_id": "synthetic-source-bundle",
        "review_status": "unreviewed",
        "source": {
            "name": "synthetic-source",
            "species": "synthetic-test-species",
            "database_version": "test-only",
            "access_date": "2026-09-11",
        },
        "raw_artifact": {"path": "data/raw.txt", "sha256": _hash(raw), "bytes": len(raw)},
        "processed_artifact": {
            "path": "data/snapshot.yaml",
            "sha256": _hash(snapshot),
            "counts": {"levels": 2, "transitions": 1},
        },
    }
    path = root / "manifest.yaml"
    _save(path, payload)
    return path, payload


def _save(path: Path, payload: dict) -> None:
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")


@pytest.mark.parametrize(
    "suffix",
    [
        "redistribution_allowed: false\nredistribution_allowed: true\n",
        "rights:\n  redistribution_allowed: false\n  redistribution_allowed: true\n",
    ],
)
def test_duplicate_yaml_keys_cannot_override_permissions(tmp_path: Path, suffix: str) -> None:
    path, _ = _bundle(tmp_path)
    path.write_bytes(path.read_bytes() + suffix.encode())
    with pytest.raises(ValueError, match="duplicate YAML"):
        load_source_manifest(path)


def test_manifest_integrity_is_not_scientific_or_license_approval(tmp_path: Path) -> None:
    path, _ = _bundle(tmp_path)
    checked = validate_source_manifest(path, data_root=tmp_path)
    assert checked.manifest.integrity_status == "unchecked"
    assert checked.manifest.review_status == "unreviewed"
    assert checked.manifest.redistribution_allowed is None
    assert len(checked.checked_paths) == 2
    loaded = load_atomic_snapshot_from_manifest(path, data_root=tmp_path)
    assert loaded.integrity_status == "verified"
    assert loaded.snapshot.snapshot_id == "synthetic-test-snapshot"
    with pytest.raises(ValueError, match="redistribution blocked"):
        load_atomic_snapshot_from_manifest(path, data_root=tmp_path, for_release=True)


def test_manifest_hash_is_bound_before_parsing_and_reading_inputs(tmp_path: Path) -> None:
    path, _ = _bundle(tmp_path)
    expected = _hash(path.read_bytes())
    checked = validate_source_manifest(path, data_root=tmp_path, expected_sha256=expected)
    assert checked.manifest.integrity_status == "verified"
    path.write_bytes(path.read_bytes() + b"# drift\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        validate_source_manifest(path, data_root=tmp_path, expected_sha256=expected)


@pytest.mark.parametrize("which", ["raw.txt", "snapshot.yaml"])
def test_artifact_drift_or_missing_is_not_silently_accepted(tmp_path: Path, which: str) -> None:
    path, _ = _bundle(tmp_path)
    artifact = tmp_path / "data" / which
    artifact.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="mismatch"):
        validate_source_manifest(path, data_root=tmp_path)
    artifact.unlink()
    with pytest.raises(FileNotFoundError, match="missing source artifact"):
        validate_source_manifest(path, data_root=tmp_path)


def test_moving_a_bundle_preserves_identity_without_rewriting_manifests(tmp_path: Path) -> None:
    source = tmp_path / "source"
    path, _ = _bundle(source)
    before = {p.relative_to(source): p.read_bytes() for p in source.rglob("*") if p.is_file()}
    moved = tmp_path / "other machine"
    shutil.copytree(source, moved)
    result = load_atomic_snapshot_from_manifest(moved / path.name, data_root=moved)
    assert result.file_hash == "sha256:" + _hash(before[Path("data/snapshot.yaml")])
    assert before == {p.relative_to(moved): p.read_bytes() for p in moved.rglob("*") if p.is_file()}


@pytest.mark.parametrize(
    "bad_path",
    [
        "../escape",
        "/tmp/x",
        "C:/x",
        "C:x",
        "\\\\host\\share",
        "data/../../x",
        "",
        ".",
        "data/file:stream",
    ],
)
def test_path_escape_or_ambiguous_path_is_rejected(tmp_path: Path, bad_path: str) -> None:
    path, payload = _bundle(tmp_path)
    payload["raw_artifact"]["path"] = bad_path
    _save(path, payload)
    with pytest.raises(ValueError, match="path"):
        load_source_manifest(path)


def test_symlink_escape_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    path, payload = _bundle(root)
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"external")
    link = root / "link.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("host cannot create symlinks")
    payload["raw_artifact"].update(path="link.txt", sha256=_hash(outside.read_bytes()))
    _save(path, payload)
    with pytest.raises(ValueError, match="symlink"):
        validate_source_manifest(path, data_root=root)


@pytest.mark.parametrize("field", ["redistribution_allowed", "human_review_granted"])
def test_release_requires_both_explicit_permissions(tmp_path: Path, field: str) -> None:
    path, payload = _bundle(tmp_path)
    payload.update(redistribution_allowed=True, human_review_granted=True)
    payload[field] = False
    _save(path, payload)
    with pytest.raises(ValueError, match="redistribution blocked"):
        validate_source_manifest(path, data_root=tmp_path, for_release=True)


def test_release_checks_snapshot_source_license_as_well_as_manifest(tmp_path: Path) -> None:
    path, payload = _bundle(tmp_path)
    payload.update(redistribution_allowed=True, human_review_granted=True)
    _save(path, payload)
    load_atomic_snapshot_from_manifest(path, data_root=tmp_path, for_release=True)
    snapshot = tmp_path / "data/snapshot.yaml"
    content = snapshot.read_bytes().replace(b"license_status: reviewed", b"license_status: unknown")
    snapshot.write_bytes(content)
    payload["processed_artifact"]["sha256"] = _hash(content)
    _save(path, payload)
    with pytest.raises(ValueError, match="license"):
        load_atomic_snapshot_from_manifest(path, data_root=tmp_path, for_release=True)


@pytest.mark.parametrize("mutation", ["source_hash", "species", "source_version", "count"])
def test_rehashed_but_unbound_snapshot_is_rejected(tmp_path: Path, mutation: str) -> None:
    path, payload = _bundle(tmp_path)
    snapshot = tmp_path / "data/snapshot.yaml"
    content = snapshot.read_bytes()
    if mutation == "source_hash":
        content = content.replace(
            _hash((tmp_path / "data/raw.txt").read_bytes()).encode(), b"0" * 64
        )
    elif mutation == "species":
        content = content.replace(b"synthetic-test-species", b"other-species")
    elif mutation == "source_version":
        content = content.replace(b"source_version: test-only", b"source_version: wrong")
    else:
        payload["processed_artifact"]["counts"]["levels"] = 3
    snapshot.write_bytes(content)
    payload["processed_artifact"]["sha256"] = _hash(content)
    _save(path, payload)
    with pytest.raises(ValueError, match="source hash|species|version|count"):
        load_atomic_snapshot_from_manifest(path, data_root=tmp_path)


def test_release_checks_binding_even_without_atomic_flag(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from arspectwin.cli import app

    path, payload = _bundle(tmp_path)
    snapshot = tmp_path / "data/snapshot.yaml"
    content = snapshot.read_bytes()
    payload.update(redistribution_allowed=True, human_review_granted=True)
    snapshot.write_bytes(content)
    payload["processed_artifact"]["sha256"] = _hash(content)
    _save(path, payload)
    runner = CliRunner()
    args = ["data", "validate-source-manifest", str(path), "--data-root", str(tmp_path)]
    assert runner.invoke(app, args + ["--for-release"]).exit_code == 0
    tampered = content.replace(_hash((tmp_path / "data/raw.txt").read_bytes()).encode(), b"0" * 64)
    snapshot.write_bytes(tampered)
    payload["processed_artifact"]["sha256"] = _hash(tampered)
    _save(path, payload)
    failed = runner.invoke(app, args + ["--for-release"])
    assert failed.exit_code == 1
    assert "source hash" in failed.output


def test_cli_checks_source_chain_and_keeps_permissions_separate(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from arspectwin.cli import app

    path, _ = _bundle(tmp_path)
    runner = CliRunner()
    args = ["data", "validate-source-manifest", str(path), "--data-root", str(tmp_path), "--atomic"]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    record = json.loads(result.stdout)
    assert record["artifact_integrity"] == "verified"
    assert record["manifest_integrity"] == "unchecked"
    assert record["scientific_validation_performed"] is False
    assert record["redistribution_allowed"] is None
    assert runner.invoke(app, args + ["--for-release"]).exit_code == 1
    snapshot = tmp_path / "data/snapshot.yaml"
    digest = _hash(snapshot.read_bytes())
    valid = runner.invoke(app, ["data", "validate", str(snapshot), "--expected-sha256", digest])
    assert valid.exit_code == 0 and "integrity: verified" in valid.stdout
    snapshot.write_bytes(snapshot.read_bytes() + b"# changed\n")
    invalid = runner.invoke(app, ["data", "validate", str(snapshot), "--expected-sha256", digest])
    assert invalid.exit_code == 1
    assert runner.invoke(app, args).exit_code == 1


def test_source_metadata_and_access_date_are_validated(tmp_path: Path) -> None:
    path, payload = _bundle(tmp_path)
    payload["source"]["access_date"] = "2026-09-12"
    _save(path, payload)
    with pytest.raises(ValueError, match="access_date"):
        load_atomic_snapshot_from_manifest(path, data_root=tmp_path)
    payload["source"]["species"] = []
    _save(path, payload)
    with pytest.raises(ValueError, match="species"):
        load_source_manifest(path)


def test_file_inventory_without_source_identity_is_rejected(tmp_path: Path) -> None:
    path, payload = _bundle(tmp_path)
    payload.pop("source")
    _save(path, payload)
    with pytest.raises(ValueError, match="source name"):
        load_source_manifest(path)
    payload["source"] = {"name": "synthetic-source"}
    _save(path, payload)
    with pytest.raises(ValueError, match="retrieval date"):
        load_source_manifest(path)


def test_release_rejects_raw_only_inventory(tmp_path: Path) -> None:
    path, payload = _bundle(tmp_path)
    raw = payload.pop("raw_artifact")
    payload.pop("processed_artifact")
    payload["files"] = [raw]
    payload.update(redistribution_allowed=True, human_review_granted=True)
    _save(path, payload)
    assert validate_source_manifest(path, data_root=tmp_path).checked_paths
    with pytest.raises(ValueError, match="processed atomic snapshot"):
        validate_source_manifest(path, data_root=tmp_path, for_release=True)


def test_release_requires_declared_species_and_version(tmp_path: Path) -> None:
    path, payload = _bundle(tmp_path)
    payload.update(redistribution_allowed=True, human_review_granted=True)
    payload["source"].pop("species")
    _save(path, payload)
    with pytest.raises(ValueError, match="species and source version"):
        validate_source_manifest(path, data_root=tmp_path, for_release=True)


def test_multi_file_manifest_and_unverified_reference_scope(tmp_path: Path) -> None:
    path, payload = _bundle(tmp_path)
    raw = payload.pop("raw_artifact")
    payload.pop("processed_artifact")
    payload["files"] = [raw]
    payload["selection"] = {"path": "not-bound.yaml"}
    payload["rights"] = {"redistribution_allowed": False}
    _save(path, payload)
    checked = validate_source_manifest(path, data_root=tmp_path)
    assert checked.manifest.unverified_references == ("selection",)
    with pytest.raises(ValueError, match="processed_artifact"):
        load_atomic_snapshot_from_manifest(path, data_root=tmp_path)


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"schema_version": "2.0.0"},
        {"schema_version": "1.0.0", "status": "report"},
        {"schema_version": "1.0.0", "files": []},
    ],
)
def test_non_source_manifests_do_not_pass_as_valid_empty_inventory(
    tmp_path: Path, payload: object
) -> None:
    path = tmp_path / "manifest.yaml"
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        load_source_manifest(path)


@pytest.mark.parametrize(
    "mutation",
    ["invalid_hash", "duplicate", "permission_string", "conflict", "release_unknown", "bad_bytes"],
)
def test_malformed_inventory_or_permissions_fail_closed(tmp_path: Path, mutation: str) -> None:
    path, payload = _bundle(tmp_path)
    if mutation == "invalid_hash":
        payload["raw_artifact"]["sha256"] = "bad"
    elif mutation == "duplicate":
        payload["processed_artifact"]["path"] = payload["raw_artifact"]["path"]
    elif mutation == "permission_string":
        payload["redistribution_allowed"] = "false"
    elif mutation == "conflict":
        payload["redistribution_allowed"] = True
        payload["rights"] = {"redistribution_allowed": False}
    elif mutation == "release_unknown":
        payload["raw_artifact"]["tracked_in_release"] = True
    else:
        payload["raw_artifact"]["bytes"] = True
    _save(path, payload)
    with pytest.raises(ValueError):
        load_source_manifest(path)
