"""Tiny metadata graphs, not physical or scientific validation."""

import json
import zipfile

import pytest

from workflows.localize_workspace import ImportGraph, canonical, checksum


def tree(tmp_path):
    root = tmp_path / "new"
    root.mkdir()
    old = str(tmp_path / "discarded")
    (root / "data").mkdir()
    payload = b"unchanged physical numbers\x00\x01"
    (root / "data/payload.npz").write_bytes(payload)
    metadata = dict(
        directory=old,
        source_bindings=[dict(path=old + "/data/payload.npz", sha256=checksum(payload))],
    )
    metadata["content_sha256"] = checksum(canonical(metadata))
    body = canonical(metadata)
    (root / "manifest.json").write_bytes(body)
    (root / "state.json").write_bytes(
        canonical(
            dict(
                directory=old,
                output_hashes={"manifest.json": checksum(body)},
                artifacts=[dict(path="manifest.json", sha256=checksum(body), size_bytes=len(body))],
            )
        )
    )
    return root, old, payload


def test_dependency_rehash_directory_identity_and_original_snapshot(tmp_path):
    root, old, payload = tree(tmp_path)
    graph = ImportGraph(root, old)
    graph.prepare()
    assert len(graph.rendered) == 2
    result = graph.publish(root / "migrations/v1")
    manifest = json.loads((root / "manifest.json").read_bytes())
    state = json.loads((root / "state.json").read_bytes())
    assert manifest["directory"] == str(root)
    assert manifest["content_sha256"] == checksum(
        canonical({k: v for k, v in manifest.items() if k != "content_sha256"})
    )
    assert state["output_hashes"]["manifest.json"] == checksum(
        (root / "manifest.json").read_bytes()
    )
    assert (root / "data/payload.npz").read_bytes() == payload
    assert state["artifacts"][0]["size_bytes"] == len((root / "manifest.json").read_bytes())
    with zipfile.ZipFile(root / "migrations/v1/pre-import-corpus.zip") as archive:
        assert json.loads(archive.read("manifest.json"))["directory"] == old
        assert archive.read("data/payload.npz") == payload
    assert result["scientific_runs"] == 0


def test_preexisting_or_external_evidence_refused(tmp_path):
    root, old, _ = tree(tmp_path)
    graph = ImportGraph(root, old)
    with pytest.raises(ValueError):
        graph.publish(tmp_path / "outside")
    output = root / "migrations/exists"
    output.mkdir(parents=True)
    with pytest.raises(ValueError):
        graph.publish(output)


def test_concurrent_local_edit_prevents_publication(tmp_path):
    root, old, _ = tree(tmp_path)
    graph = ImportGraph(root, old)
    (root / "manifest.json").write_bytes(b"user edit")
    with pytest.raises(ValueError, match="changed"):
        graph.publish(root / "migrations/v1")
    assert (root / "manifest.json").read_bytes() == b"user edit"


def test_invalid_historical_content_digest_is_not_silently_repaired(tmp_path):
    root, old, _ = tree(tmp_path)
    value = json.loads((root / "manifest.json").read_bytes())
    value["content_sha256"] = "sha256:" + "0" * 64
    (root / "manifest.json").write_bytes(canonical(value))
    graph = ImportGraph(root, old)
    graph.prepare()
    assert json.loads(graph.rendered["manifest.json"])["content_sha256"] == value["content_sha256"]


def test_identical_files_import_consistently_and_arbitrary_hash_retained(tmp_path):
    root, old, _ = tree(tmp_path)
    (root / "duplicate.json").write_bytes((root / "manifest.json").read_bytes())
    (root / "duplicate.yaml").write_bytes((root / "manifest.json").read_bytes())
    graph = ImportGraph(root, old)
    graph.prepare()
    assert graph.new_hashes["manifest.json"] == graph.new_hashes["duplicate.json"]
    assert graph.new_hashes["manifest.json"] == graph.new_hashes["duplicate.yaml"]
    assert graph.hash_value("sha256:" + "f" * 64) == "sha256:" + "f" * 64
