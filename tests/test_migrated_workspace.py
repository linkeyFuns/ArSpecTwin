"""Migration launcher contracts without listeners or scientific work."""

import json
from types import SimpleNamespace

import pytest

from workflows import serve_migrated_workspace as entry
from workflows.copy_project_workspace import file_hash


@pytest.fixture
def links(tmp_path, monkeypatch):
    source, workspace = tmp_path / "old", tmp_path / "new"
    source.mkdir()
    workspace.mkdir()
    config = source / "config.json"
    config.write_text("{}", encoding="utf-8")
    value = dict(
        schema_version="1.0.0",
        source_root=str(source),
        destination_root=str(workspace),
        entries={
            name: dict(workflow=workflow, config_path=str(config), config_sha256=file_hash(config))
            for name, workflow in entry.WORKFLOWS.items()
        },
    )
    path = workspace / "links.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    monkeypatch.setattr(entry, "__file__", str(workspace / "workflows/entry.py"))
    return path, value, config, workspace


def test_exact_historical_links_accepted(links):
    path, value, _, _ = links
    assert entry.load_links(path) == value


def test_foreign_destination_rejected(links):
    path, value, _, _ = links
    value["destination_root"] += "-different"
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="identity"):
        entry.load_links(path)


def test_drifted_historical_config_rejected_without_write(links):
    path, _, config, _ = links
    config.write_text("drift", encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        entry.load_links(path)
    assert config.read_text("utf-8") == "drift"


def test_workflow_cannot_be_expanded(links):
    path, value, _, _ = links
    value["entries"]["demo"]["workflow"] = "unrelated.module"
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="registered"):
        entry.load_links(path)


def test_config_cannot_escape_source(links):
    path, value, _, workspace = links
    escape = workspace / "config.json"
    escape.write_text("{}", encoding="utf-8")
    value["entries"]["demo"]["config_path"] = str(escape)
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="bounded"):
        entry.load_links(path)


@pytest.mark.parametrize("local", [True, False])
def test_import_must_use_new_workspace_src(links, monkeypatch, local):
    _, _, config, workspace = links
    package_file = workspace / "src/arspectwin/__init__.py" if local else config
    monkeypatch.setattr(
        entry.importlib, "import_module", lambda _: SimpleNamespace(__file__=str(package_file))
    )
    if local:
        entry.assert_local_package()
    else:
        with pytest.raises(ValueError, match="own src"):
            entry.assert_local_package()
