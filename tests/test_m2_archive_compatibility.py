"""Scoped historical-source relocation: preserve bytes and reject extra substitutions."""

import json
from threading import RLock
from types import SimpleNamespace

import pytest

from arspectwin.learn.m1_frozen_predictor import canonical, pin
from arspectwin.platform import m2_archive_compatibility as compat
from arspectwin.platform.m2_compatible_runtime import compatible_handler


@pytest.fixture
def historical(tmp_path, monkeypatch):
    root = tmp_path / "workspace"
    configs = root / "configs/platform"
    configs.mkdir(parents=True)
    for name, value in (
        ("ar_i_m1_platform_v0.1.0.yaml", {"diagnostics_directory": "old"}),
        ("ar_i_m1_native_platform_v0.1.0.yaml", {"base_platform_config": "base"}),
        ("ar_i_m1_recovery_platform_v0.1.0.yaml", {"native_platform_config": "native"}),
        ("ar_i_m1_archive_platform_v0.1.0.yaml", {"recovery_platform_config": "recovery"}),
    ):
        (configs / name).write_text(json.dumps(value), encoding="utf-8")
    cli = root / "src/arspectwin/cli.py"
    cli.parent.mkdir(parents=True)
    cli.write_text("# current runtime\n", encoding="utf-8")
    reports = root / "reports"
    snapshot = reports / compat.SNAPSHOT
    snapshot.parent.mkdir(parents=True)
    snapshot.write_bytes(b"# historical source\n")
    other = root / "unchanged.txt"
    other.write_bytes(b"unchanged")
    directory = reports / compat.DIAGNOSTICS
    directory.mkdir(parents=True)
    artifact = directory / "saved.txt"
    artifact.write_bytes(b"saved physical results")
    payload = dict(
        status="completed",
        source_bindings=[
            dict(pin(snapshot), path=str(cli), role="native_comparison_input"),
            pin(other),
        ],
        output_hashes={artifact.name: pin(artifact)["sha256"]},
    )
    manifest = directory / "joint-diagnostics.manifest.json"
    manifest.write_bytes(canonical(payload))
    (directory / "joint-diagnostics.state.json").write_bytes(b'{"status":"completed"}')
    monkeypatch.setattr(compat, "ROOT", root)
    monkeypatch.setattr(compat, "LEGACY_SHA", pin(snapshot)["sha256"])
    monkeypatch.setattr(compat, "DIAGNOSTIC_SHA", pin(manifest)["sha256"])
    return root, manifest, artifact, snapshot, other


def test_build_preserves_history_and_admits_only_exact_snapshot(historical, tmp_path):
    root, manifest, artifact, snapshot, _ = historical
    before = {p: p.read_bytes() for p in (manifest, artifact, snapshot)}
    output = tmp_path / "compat"
    compat.build(output)
    info = compat.inspect(output)
    assert info["status"] == "verified_historical_source_location_compatibility"
    assert info["scientific_revalidation"] is False
    derived = json.loads((output / "diagnostics/joint-diagnostics.manifest.json").read_text())
    old = json.loads(manifest.read_text())
    assert derived["source_bindings"][0]["path"] == str(output / "cli.historical.py")
    assert derived["source_bindings"][0]["sha256"] == old["source_bindings"][0]["sha256"]
    assert (output / "cli.historical.py").read_bytes() == snapshot.read_bytes()
    assert before == {p: p.read_bytes() for p in before}
    assert any(r["path"] == str(root / "src/arspectwin/cli.py") for r in info["sources"])
    with pytest.raises(FileExistsError):
        compat.build(output)


def test_reports_root_rebases_historical_inputs(historical, tmp_path):
    root, _, _, _, _ = historical
    output = tmp_path / "compat"
    compat.build(output, reports_root=root / "reports")
    info = compat.inspect(output, reports_root=root / "reports")
    assert info["status"] == "verified_historical_source_location_compatibility"


@pytest.mark.parametrize(
    "target", ["snapshot", "original", "output", "other", "manifest", "current_cli"]
)
def test_tamper_is_rejected(historical, tmp_path, target):
    root, manifest, _, _, other = historical
    output = tmp_path / "compat"
    compat.build(output)
    path = {
        "snapshot": output / "cli.historical.py",
        "original": manifest,
        "output": output / "diagnostics/saved.txt",
        "other": other,
        "manifest": output / compat.MANIFEST,
        "current_cli": root / "src/arspectwin/cli.py",
    }[target]
    path.write_bytes(b"tampered")
    with pytest.raises((ValueError, OSError)):
        compat.inspect(output)


def test_missing_snapshot_and_extra_relocation_rejected(historical, tmp_path):
    output = tmp_path / "compat"
    compat.build(output)
    derived = output / "diagnostics/joint-diagnostics.manifest.json"
    original_derived = derived.read_bytes()
    original_receipt = (output / compat.MANIFEST).read_bytes()
    payload = json.loads(derived.read_text())
    payload["source_bindings"][1]["path"] = str(output / "cli.historical.py")
    derived.write_bytes(canonical(payload))
    receipt = json.loads((output / compat.MANIFEST).read_text())
    receipt["output_hashes"]["diagnostics/joint-diagnostics.manifest.json"] = pin(derived)["sha256"]
    receipt["content_sha256"] = compat.digest(
        {k: v for k, v in receipt.items() if k != "content_sha256"}
    )
    (output / compat.MANIFEST).write_bytes(canonical(receipt))
    with pytest.raises(ValueError, match="permitted derivative"):
        compat.inspect(output)
    derived.write_bytes(original_derived)
    (output / compat.MANIFEST).write_bytes(original_receipt)
    (output / "cli.historical.py").unlink()
    with pytest.raises(FileNotFoundError, match="cli.historical.py"):
        compat.inspect(output)


def test_other_source_drift_rejected_before_generation(historical, tmp_path):
    *_, other = historical
    other.write_bytes(b"drift")
    output = tmp_path / "compat"
    with pytest.raises(ValueError, match="source hash mismatch"):
        compat.build(output)
    assert not output.exists()


def test_live_get_and_post_reject_drift_before_delegating(historical, tmp_path):
    output = tmp_path / "compat"
    compat.build(output)
    info = compat.inspect(output)
    runtime = SimpleNamespace(compatibility=info, gate=RLock(), servers={}, sources=info["sources"])
    calls = []

    class Base:
        path = "/archive/index.zh.html"
        server = None

        def m2_allowed(self):
            return True

        def m2_reply(self, status, *args):
            calls.append(status)

        def do_GET(self):
            calls.append("GET")

        def do_POST(self):
            calls.append("POST")

    handler = compatible_handler(Base, runtime)()
    handler.do_GET()
    handler.do_POST()
    assert calls == ["GET", "POST"]
    (output / "cli.historical.py").write_bytes(b"drift")
    handler.do_GET()
    handler.do_POST()
    assert calls == ["GET", "POST", 409, 409]
