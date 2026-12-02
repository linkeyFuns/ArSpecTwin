"""Default launch configuration is local even when the historical root is absent."""

import json

import pytest

from workflows import serve_migrated_workspace as entry
from workflows.localize_workspace import checksum


@pytest.fixture
def local(tmp_path, monkeypatch):
    root = tmp_path / "new"
    records = []
    for name in ("demo_hub", "scenario_browser"):
        relative = f"configs/platform/ar_i_m1_{name}_v0.1.0.yaml"
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"software fixture only")
        records.append(dict(relative_path=relative, local_sha256=checksum(path.read_bytes())))
    index = root / "migrations/20261008_full_v0.1.1/import-index.json"
    index.parent.mkdir(parents=True)
    value = dict(
        status="metadata_imported_not_scientifically_reexecuted",
        destination_root=str(root),
        original_identity=str(tmp_path / "absent-original"),
        files=records,
    )
    index.write_text(json.dumps(value), encoding="utf-8")
    monkeypatch.setattr(entry, "__file__", str(root / "workflows/entry.py"))
    return root, index, value


def test_default_uses_local_configurations_without_original(local):
    root, _, _ = local
    entries = entry.local_entries()
    assert set(entries) == {"demo", "scenarios"}
    assert all(record["config_path"].startswith(str(root)) for record in entries.values())


def test_local_configuration_drift_rejected(local):
    root, _, _ = local
    (root / "configs/platform/ar_i_m1_demo_hub_v0.1.0.yaml").write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash"):
        entry.local_entries()


def test_incomplete_import_rejected(local):
    _, index, value = local
    value["status"] = "failed_retained"
    index.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="completed"):
        entry.local_entries()


def write_profile(local):
    root, index, _ = local
    config = root / "configs/platform/ar_i_m1_scenario_browser_v0.1.1.yaml"
    config.write_bytes(b"new software catalogue fixture")
    profile = root / "configs/platform/local_workspace_entries_v0.1.0.json"
    value = dict(
        schema_version="1.0.0",
        workspace_root=str(root),
        base_import_sha256=checksum(index.read_bytes()),
        entries={
            name: dict(
                config_path=path.name,
                config_sha256=checksum(path.read_bytes()),
            )
            for name, path in {
                "demo": root / "configs/platform/ar_i_m1_demo_hub_v0.1.0.yaml",
                "scenarios": config,
            }.items()
        },
    )
    profile.write_text(json.dumps(value), encoding="utf-8")
    return profile, value, config


def test_new_profile_selects_version_without_rewriting_import(local):
    _, index, _ = local
    before = index.read_bytes()
    _, _, config = write_profile(local)
    assert entry.local_entries()["scenarios"]["config_path"] == str(config)
    assert index.read_bytes() == before


def test_new_profile_rejects_config_drift(local):
    _, _, config = write_profile(local)
    config.write_bytes(b"software drift")
    with pytest.raises(ValueError, match="hash"):
        entry.local_entries()


@pytest.mark.parametrize("field", ["workspace_root", "base_import_sha256"])
def test_profile_identity_or_import_drift_rejected(local, field):
    profile, value, _ = write_profile(local)
    value[field] += "-wrong"
    profile.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="identity/import"):
        entry.local_entries()


def test_profile_cannot_select_outside_platform_configs(local):
    root, _, _ = local
    profile, value, _ = write_profile(local)
    outside = root / "not-a-platform-config.json"
    outside.write_bytes(b"software-only file")
    value["entries"]["scenarios"] = dict(
        config_path=str(outside),
        config_sha256=checksum(outside.read_bytes()),
    )
    profile.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="configs/platform"):
        entry.local_entries()


def test_profile_cannot_override_workflow(local):
    profile, value, _ = write_profile(local)
    value["entries"]["scenarios"]["workflow"] = "unrelated.module"
    profile.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="bounded"):
        entry.local_entries()
