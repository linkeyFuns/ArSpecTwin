"""Run copied code with explicit, hash-bound read-only historical configurations."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
from pathlib import Path
from typing import Any

WORKFLOWS = {
    "demo": "workflows.serve_demo_hub",
    "scenarios": "workflows.serve_scenario_browser",
}


def local_entries() -> dict[str, Any]:
    """Default operation never loads the old-root links or touches the old directory."""
    workspace = Path(__file__).resolve().parents[1]
    index_path = workspace / "migrations/20261008_full_v0.1.1/import-index.json"
    index = json.loads(index_path.read_text("utf-8"))
    if index["status"] != "metadata_imported_not_scientifically_reexecuted":
        raise ValueError("completed local metadata import required")
    if index["destination_root"] != str(workspace):
        raise ValueError("local import identity mismatch")
    rows = {r["relative_path"]: r for r in index["files"]}
    entries = {}
    for name, relative in {
        "demo": "configs/platform/ar_i_m1_demo_hub_v0.1.0.yaml",
        "scenarios": "configs/platform/ar_i_m1_scenario_browser_v0.1.0.yaml",
    }.items():
        path = workspace / relative
        if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
            raise ValueError("local configuration must not follow links")
        actual = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != rows[relative]["local_sha256"]:
            raise ValueError("local registered configuration hash mismatch")
        entries[name] = dict(workflow=WORKFLOWS[name], config_path=str(path))
    # New development registrations do not rewrite the immutable migration index.
    profile = workspace / "configs/platform/local_workspace_entries_v0.1.0.json"
    if profile.exists():
        if any(p.is_symlink() or p.is_junction() for p in (profile, *profile.parents)):
            raise ValueError("local entry profile must not follow links")
        value = json.loads(profile.read_text("utf-8"))
        if (
            set(value) != {"schema_version", "workspace_root", "base_import_sha256", "entries"}
            or value["schema_version"] != "1.0.0"
            or value["workspace_root"] != str(workspace)
            or value["base_import_sha256"]
            != "sha256:" + hashlib.sha256(index_path.read_bytes()).hexdigest()
            or set(value["entries"]) != set(WORKFLOWS)
        ):
            raise ValueError("versioned local entry profile identity/import mismatch")
        for name, record in value["entries"].items():
            if set(record) != {"config_path", "config_sha256"}:
                raise ValueError("bounded local entry registration required")
            path = profile.parent / record["config_path"]
            if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
                raise ValueError("local entry configuration must not follow links")
            path = path.resolve()
            if not path.is_relative_to(workspace / "configs/platform"):
                raise ValueError("local entry configuration must remain in configs/platform")
            actual = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
            if actual != record["config_sha256"]:
                raise ValueError("versioned local entry configuration hash mismatch")
            entries[name] = dict(workflow=WORKFLOWS[name], config_path=str(path))
    return entries


def load_links(path: Path) -> dict[str, Any]:
    workspace = Path(__file__).resolve().parents[1]
    if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
        raise ValueError("migration links must not follow links/junctions")
    data = json.loads(path.read_text("utf-8"))
    if data["schema_version"] != "1.0.0" or Path(data["destination_root"]).resolve() != workspace:
        raise ValueError("migration destination identity mismatch")
    original = Path(data["source_root"]).resolve()
    if original.is_relative_to(workspace) or workspace.is_relative_to(original):
        raise ValueError("separate historical source required")
    for name in ("demo", "scenarios"):
        record = data["entries"][name]
        if record["workflow"] != WORKFLOWS[name]:
            raise ValueError("only registered migration workflows supported")
        config = Path(record["config_path"])
        if not config.resolve().is_relative_to(original) or any(
            p.is_symlink() or p.is_junction() for p in (config, *config.parents)
        ):
            raise ValueError("bounded non-linked historical config required")
        actual = "sha256:" + hashlib.sha256(config.read_bytes()).hexdigest()
        if actual != record["config_sha256"]:
            raise ValueError("historical config hash mismatch")
    return dict(data)


def assert_local_package() -> None:
    workspace = Path(__file__).resolve().parents[1]
    package = importlib.import_module("arspectwin")
    if package.__file__ is None or not Path(package.__file__).resolve().is_relative_to(
        workspace / "src"
    ):
        raise ValueError("copied workspace must import its own src, not the old editable package")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("demo", "scenarios"))
    parser.add_argument("--session-directory", type=Path)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--language", choices=("zh", "en"), default="zh")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be 0..65535")
    entries = local_entries()
    assert_local_package()
    if not args.check_only and args.mode == "scenarios" and args.session_directory is None:
        parser.error("a fresh --session-directory is required")
    entry = entries[args.mode]
    module = importlib.import_module(entry["workflow"])
    parameters = [
        entry["workflow"],
        entry["config_path"],
        "--port",
        str(args.port),
        "--language",
        args.language,
    ]
    if args.check_only:
        parameters.append("--check-only")
    if args.mode == "scenarios" and not args.check_only:
        parameters.extend(["--session-directory", str(args.session_directory.resolve())])
    old_arguments = sys.argv
    try:
        sys.argv = parameters
        module.main()
    finally:
        sys.argv = old_arguments


if __name__ == "__main__":
    main()
