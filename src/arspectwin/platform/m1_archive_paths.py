"""Shared safe-path helpers and candidate record for M1 session archives."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Candidate:
    kind: str
    directory: Path
    session: Path | None = None


def safe_path(path: Path) -> Path:
    absolute = path.absolute()
    if any(p.is_symlink() or p.is_junction() for p in (absolute, *absolute.parents)):
        raise ValueError("archive paths cannot use symlinks or junctions")
    return absolute.resolve()


def file_under(root: Path, relative: str) -> Path:
    value = Path(relative)
    if value.is_absolute() or ".." in value.parts:
        raise ValueError("archive artifact path escape")
    result = safe_path(root / value)
    if not result.is_relative_to(safe_path(root)) or not result.is_file():
        raise ValueError("registered archive artifact required")
    return result
