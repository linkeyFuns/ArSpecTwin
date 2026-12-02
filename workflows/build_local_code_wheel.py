"""Build an internal code-only wheel in a new staging directory, without downloads.

Run with an already-installed setuptools>=75/wheel runtime. Scientific data/configurations,
models, virtual environments and reports are not copied. This is not release approval.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tomllib
import zipfile
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path, PurePosixPath
from typing import Any


def _digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def verify_wheel(wheel: Path, expected: dict[str, str]) -> dict[str, Any]:
    """Require exact code/UI bytes and only standard project distribution metadata."""
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("duplicate wheel members")
        metadata = {
            "arspectwin-0.1.0.dist-info/" + name
            for name in ("METADATA", "WHEEL", "RECORD", "entry_points.txt", "top_level.txt")
        }
        if set(names) - set(expected) - metadata or not set(expected).issubset(names):
            raise ValueError("wheel contains unexpected or missing payload files")
        for name, digest in expected.items():
            if _digest(archive.read(name)) != digest:
                raise ValueError("wheel/source bytes mismatch: " + name)
        return dict(package_file_count=len(expected), member_count=len(names), members=names)


def _save_state(root: Path, state: dict[str, Any]) -> None:
    raw = json.dumps(state, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    temporary = root / "code-wheel.state.pending.json"
    with temporary.open("xb") as stream:
        stream.write(raw + b"\n")
    os.replace(temporary, root / "code-wheel.state.json")


def package_sources(root: Path) -> list[Path]:
    """Explicit code/UI inventory; never include scientific data or configurations."""
    package = sorted((root / "src/arspectwin").rglob("*.py"))
    for stem in ("m1_expanded_portal", "m1_workbench", "m1_scan_comparison"):
        package.extend(
            root / f"src/arspectwin/simulate/templates/{stem}.{ext}"
            for ext in ("html", "css", "js")
        )
    package.extend(
        root / f"src/arspectwin/datasets/templates/m1_dataset_browser.{ext}"
        for ext in ("html", "css", "js")
    )
    return package


def wheel_data_files(root: Path) -> dict[str, Path]:
    """Map declared setuptools data files to their wheel archive member names."""
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject["project"]
    archive_root = f"{project['name']}-{project['version']}.data/data"
    declarations = pyproject["tool"]["setuptools"]["data-files"]
    return {
        str(PurePosixPath(archive_root, destination, Path(source).name)): root / source
        for destination, sources in declarations.items()
        for source in sources
    }


def build_local_code_wheel(output_directory: Path) -> dict[str, Any]:
    root = Path(__file__).resolve().parents[1]
    output = output_directory.resolve()
    if output.exists():
        raise FileExistsError("code-wheel output already exists; choose a new directory")
    if output.is_relative_to(root / "src") or root.is_relative_to(output):
        raise ValueError("code-wheel output overlaps source checkout")
    # Check build dependencies before creating any output; never bootstrap them from a network.
    import setuptools.build_meta as backend

    setuptools_version = version("setuptools")
    if int(setuptools_version.split(".")[0]) < 75:
        raise ValueError("already-installed setuptools>=75 required")
    wheel_version = version("wheel")
    inputs = [root / "pyproject.toml", root / "README.md"]
    package = package_sources(root)
    inputs.extend(package)
    data_files = wheel_data_files(root)
    inputs.extend(data_files.values())
    records = []
    for path in inputs:
        if path.is_symlink() or not path.is_file():
            raise ValueError("missing/symlink code input: " + str(path))
        records.append(dict(path=str(path), sha256=_digest(path.read_bytes())))
    state: dict[str, Any] = dict(
        status="running",
        created_utc=datetime.now(UTC).isoformat(),
        purpose="internal_code_only_installation_smoke_not_release_approval",
        source_bindings=records,
        builder=dict(
            python=sys.version.split()[0],
            executable=sys.executable,
            setuptools=setuptools_version,
            wheel=wheel_version,
        ),
        scientific_data_included=False,
        redistributable_release_approved=False,
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
        error=None,
    )
    output.mkdir(parents=True)
    _save_state(output, state)
    previous = Path.cwd()
    try:
        stage = output / "staging"
        stage.mkdir()
        for path in inputs:
            target = stage / path.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        os.chdir(stage)
        wheel_name = backend.build_wheel(str(output))
        os.chdir(previous)
        expected = {
            path.relative_to(root / "src").as_posix(): _digest(path.read_bytes())
            for path in package
        }
        expected.update(
            {archive_path: _digest(path.read_bytes()) for archive_path, path in data_files.items()}
        )
        for record in records:
            if _digest(Path(record["path"]).read_bytes()) != record["sha256"]:
                raise ValueError("code source changed during wheel build")
        inspection = verify_wheel(output / wheel_name, expected)
        state.update(
            status="completed",
            wheel_name=wheel_name,
            wheel_sha256=_digest((output / wheel_name).read_bytes()),
            inspection=inspection,
        )
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    finally:
        os.chdir(previous)
    _save_state(output, state)
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    state = build_local_code_wheel(args.output_directory)
    print(json.dumps({key: state[key] for key in ("status", "error")}, ensure_ascii=False))
    if state["status"] != "completed":
        raise SystemExit(1)
    print(f"Code-only wheel: {args.output_directory.resolve() / state['wheel_name']}")
    print("Not a portable scientific-data bundle or release approval.")


if __name__ == "__main__":
    main()
