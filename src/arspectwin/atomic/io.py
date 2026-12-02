"""Read immutable atomic-data snapshots without embedding third-party data."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from arspectwin.schemas import AtomicSnapshot


@dataclass(frozen=True)
class LoadedAtomicSnapshot:
    snapshot: AtomicSnapshot
    file_hash: str
    path: Path


def file_sha256(path: str | Path) -> str:
    """Return a stable SHA-256 digest for a file."""

    file_path = Path(path)
    digest = hashlib.sha256()
    with file_path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return f"sha256:{digest.hexdigest()}"


def load_atomic_snapshot(path: str | Path) -> LoadedAtomicSnapshot:
    """Load and validate a YAML atomic snapshot.

    The loader rejects non-mapping YAML and every unknown schema field through Pydantic.
    """

    file_path = Path(path).resolve()
    with file_path.open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("atomic snapshot must be a YAML mapping")
    return LoadedAtomicSnapshot(
        snapshot=AtomicSnapshot.model_validate(payload),
        file_hash=file_sha256(file_path),
        path=file_path,
    )

