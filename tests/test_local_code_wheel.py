"""Wheel content checks contain only software text fixtures, never atomic data."""

from __future__ import annotations

import hashlib
import importlib.util
import zipfile
from pathlib import Path
from typing import Any

import pytest


def _script() -> Any:
    path = Path(__file__).resolve().parents[1] / "workflows/build_local_code_wheel.py"
    spec = importlib.util.spec_from_file_location("local_code_wheel", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_wheel_verification_checks_exact_code_and_ui_bytes(tmp_path: Path) -> None:
    wheel = tmp_path / "software-fixture.whl"
    code = b"# software fixture\n"
    expected = {"arspectwin/__init__.py": "sha256:" + hashlib.sha256(code).hexdigest()}
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("arspectwin/__init__.py", code)
        archive.writestr("arspectwin-0.1.0.dist-info/METADATA", "software metadata")
    assert _script().verify_wheel(wheel, expected)["package_file_count"] == 1


def test_native_dataset_browser_resources_are_in_code_inventory() -> None:
    root = Path(__file__).resolve().parents[1]
    paths = _script().package_sources(root)
    assets = [p for p in paths if p.parent == root / "src/arspectwin/datasets/templates"]
    assert {p.name for p in assets} == {
        "m1_dataset_browser.html",
        "m1_dataset_browser.css",
        "m1_dataset_browser.js",
    }
    assert all(p.is_file() for p in assets)
    assert all(p.suffix in {".py", ".html", ".css", ".js"} for p in paths)


def test_declared_wheel_data_files_are_in_build_inventory() -> None:
    root = Path(__file__).resolve().parents[1]
    data_files = _script().wheel_data_files(root)

    # The wheel prefix carries the package version, so compare the inventory tails rather
    # than pinning a version here (a version bump is not an inventory change).
    assert all(name.startswith("arspectwin-") and ".data/data/" in name for name in data_files)
    assert {name.split(".data/data/", 1)[1] for name in data_files} == {
        "lib/src/arspectwin/simulate/m1_exposure_job_bundle.py",
        "lib/workflows/planned_exposure_jobs.py",
        "lib/workflows/serve_exposure_browser.py",
        "lib/python3.12/src/arspectwin/simulate/m1_exposure_job_bundle.py",
        "lib/python3.12/workflows/planned_exposure_jobs.py",
        "lib/python3.12/workflows/serve_exposure_browser.py",
        "lib/python3.13/src/arspectwin/simulate/m1_exposure_job_bundle.py",
        "lib/python3.13/workflows/planned_exposure_jobs.py",
        "lib/python3.13/workflows/serve_exposure_browser.py",
    }
    assert all(path.is_file() for path in data_files.values())


@pytest.mark.parametrize("mode", ["wrong_bytes", "physical_data", "missing_code", "duplicate"])
def test_wheel_rejects_nonwhitelisted_or_changed_payload(tmp_path: Path, mode: str) -> None:
    wheel = tmp_path / "rejected.whl"
    code = b"# software fixture\n"
    expected = {"arspectwin/__init__.py": "sha256:" + hashlib.sha256(code).hexdigest()}
    with zipfile.ZipFile(wheel, "w") as archive:
        if mode != "missing_code":
            archive.writestr(
                "arspectwin/__init__.py", b"different" if mode == "wrong_bytes" else code
            )
        if mode == "physical_data":
            archive.writestr("data/raw/not-allowed.txt", "not physical data; rejection fixture")
        if mode == "duplicate":
            with pytest.warns(UserWarning, match="Duplicate"):
                archive.writestr("arspectwin/__init__.py", code)
    with pytest.raises(ValueError):
        _script().verify_wheel(wheel, expected)
