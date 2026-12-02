"""Byte-preserving local copy with an explicit receipt, not a report rebasing tool."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "node_modules",
    "type-cache",
    ".hypothesis",
    "install-smoke",
    "site-packages-smoke",
    "code-wheel",
}
SKIP_FILES = {"AGENTS.md", ".coverage"}


def no_links(path: Path) -> None:
    for part in (path, *path.parents):
        if part.is_symlink() or part.is_junction():
            raise ValueError("copy through links/junctions is unsupported: " + str(part))


def file_hash(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return "sha256:" + value.hexdigest()


def inventory(source: Path, *, include_runtime: bool = True) -> tuple[list[Path], list[str]]:
    files, skipped = [], []

    def walk_error(error: OSError) -> None:
        raise error

    for base, directories, names in os.walk(source, followlinks=False, onerror=walk_error):
        root = Path(base)
        for name in sorted(directories[:]):
            child = root / name
            if (
                name in SKIP_DIRS
                or name.startswith("pytest-")
                or (name == ".venv" and not include_runtime)
            ):
                directories.remove(name)
                skipped.append(child.relative_to(source).as_posix() + "/")
            else:
                no_links(child)
        for name in sorted(names):
            path = root / name
            if name in SKIP_FILES or path.suffix in {".pyc", ".pyo"}:
                skipped.append(path.relative_to(source).as_posix())
                continue
            no_links(path)
            files.append(path)
    return sorted(files), sorted(skipped)


def save_receipt(path: Path, value: dict[str, Any]) -> None:
    no_links(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    no_links(temporary)
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
    temporary.replace(path)


def copy_workspace(
    source: Path, target: Path, receipt_path: Path, *, include_runtime: bool = True
) -> dict[str, Any]:
    source, target, receipt_path = (
        source.absolute(),
        target.absolute(),
        receipt_path.absolute(),
    )
    for path in (source, target, receipt_path):
        no_links(path)
    source, target = source.resolve(), target.resolve()
    if source.is_relative_to(target) or target.is_relative_to(source):
        raise ValueError("independent source/destination roots required")
    if not receipt_path.is_relative_to(target):
        raise ValueError("receipt must be inside destination")
    if receipt_path.exists():
        raise FileExistsError("new receipt required; no overwrite")
    if not source.is_dir():
        raise ValueError("source directory required")
    value: dict[str, Any] = dict(
        schema_version="1.0.0",
        source_root=str(source),
        destination_root=str(target),
        status="copying",
        created_utc=datetime.now(UTC).isoformat(),
        files=[],
        skipped=[],
        include_runtime=include_runtime,
        scientific_calls=0,
        original_git_copied=False,
        revoked_AGENT_instructions_copied=False,
        original_report_paths_rewritten=False,
        error=None,
    )
    save_receipt(receipt_path, value)
    try:
        paths, skipped = inventory(source, include_runtime=include_runtime)
        value["skipped"] = skipped
        value["planned_files"] = len(paths)
        value["planned_bytes"] = sum(path.stat().st_size for path in paths)
        save_receipt(receipt_path, value)
        for i, original in enumerate(paths, 1):
            relative = original.relative_to(source)
            copied = target / relative
            no_links(original)
            no_links(copied)
            copied.parent.mkdir(parents=True, exist_ok=True)
            if copied.exists():
                source_hash = file_hash(original)
                if not copied.is_file() or file_hash(copied) != source_hash:
                    raise FileExistsError("destination conflict: " + str(relative))
                action = "verified_existing"
            else:
                checksum = hashlib.sha256()
                with original.open("rb") as incoming, copied.open("xb") as outgoing:
                    for chunk in iter(lambda: incoming.read(1024 * 1024), b""):
                        checksum.update(chunk)
                        outgoing.write(chunk)
                source_hash = "sha256:" + checksum.hexdigest()
                action = "copied"
            if file_hash(original) != source_hash or file_hash(copied) != source_hash:
                raise ValueError(
                    "source changed during copy or destination mismatch: " + str(relative)
                )
            value["files"].append(
                dict(
                    relative_path=relative.as_posix(),
                    sha256=source_hash,
                    size_bytes=copied.stat().st_size,
                    action=action,
                )
            )
            if i % 250 == 0:
                save_receipt(receipt_path, value)
                print(f"Copied/verified {i}/{len(paths)} files", flush=True)
        value.update(
            status="copied_byte_identical",
            finished_utc=datetime.now(UTC).isoformat(),
        )
    except BaseException as error:
        value.update(
            status="failed_retained",
            error=dict(type=type(error).__name__, message=str(error)),
        )
        save_receipt(receipt_path, value)
        raise
    save_receipt(receipt_path, value)
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--without-runtime", action="store_true")
    args = parser.parse_args()
    value = copy_workspace(
        args.source, args.target, args.receipt, include_runtime=not args.without_runtime
    )
    print(
        json.dumps(
            dict(
                status=value["status"],
                files=len(value["files"]),
                bytes=value["planned_bytes"],
                skipped=len(value["skipped"]),
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
