"""Read immutable atomic-data snapshots without embedding third-party data."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml

from arspectwin.atomic.lxcat import LXCatCrossSectionDataset, parse_lxcat_cross_sections
from arspectwin.schemas import AtomicSnapshot


@dataclass(frozen=True)
class LoadedAtomicSnapshot:
    snapshot: AtomicSnapshot
    file_hash: str
    path: Path
    expected_sha256: str | None = None

    @property
    def integrity_status(self) -> Literal["verified", "unchecked"]:
        return "verified" if self.expected_sha256 is not None else "unchecked"


@dataclass(frozen=True)
class LoadedCrossSectionSnapshot:
    dataset: LXCatCrossSectionDataset
    file_hash: str
    path: Path
    expected_sha256: str | None = None

    @property
    def integrity_status(self) -> Literal["verified", "unchecked"]:
        return "verified" if self.expected_sha256 is not None else "unchecked"


def load_cross_section_snapshot(
    path: str | Path, *, expected_sha256: str | None = None
) -> LoadedCrossSectionSnapshot:
    file_path = Path(path).resolve()
    content, actual = read_verified_bytes(file_path, expected_sha256)
    return LoadedCrossSectionSnapshot(
        dataset=parse_lxcat_cross_sections(content.decode("utf-8-sig")),
        file_hash=actual,
        path=file_path,
        expected_sha256=None if expected_sha256 is None else normalize_sha256(expected_sha256),
    )


def normalize_sha256(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"(?:sha256:)?[0-9a-fA-F]{64}", value):
        raise ValueError("expected SHA-256 must be 64 hex digits, optionally prefixed by sha256:")
    return "sha256:" + value.removeprefix("sha256:").lower()


def read_verified_bytes(path: Path, expected_sha256: str | None) -> tuple[bytes, str]:
    expected = None if expected_sha256 is None else normalize_sha256(expected_sha256)
    content = path.read_bytes()
    actual = "sha256:" + hashlib.sha256(content).hexdigest()
    if expected is not None and actual != expected:
        raise ValueError(f"SHA-256 hash mismatch: {path}")
    return content, actual


def parse_yaml_mapping(content: bytes, label: str) -> dict[str, Any]:
    def unique_keys(node: Any, visited: set[int]) -> None:
        if node is None or id(node) in visited:
            return
        visited.add(id(node))
        if isinstance(node, yaml.MappingNode):
            keys: set[str] = set()
            for key, value in node.value:
                if not isinstance(key, yaml.ScalarNode) or key.tag != "tag:yaml.org,2002:str":
                    raise ValueError(f"{label} requires string keys without YAML merges")
                if key.value in keys:
                    raise ValueError(f"duplicate YAML key in {label}: {key.value}")
                keys.add(key.value)
                unique_keys(value, visited)
        elif isinstance(node, yaml.SequenceNode):
            for item in node.value:
                unique_keys(item, visited)

    try:
        text = content.decode("utf-8-sig")
        unique_keys(yaml.compose(text), set())
        payload: Any = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ValueError(f"invalid {label} YAML: {error}") from error
    if not isinstance(payload, dict) or not all(isinstance(key, str) for key in payload):
        raise ValueError(f"{label} must be a YAML mapping with string keys")
    return payload


def file_sha256(path: str | Path) -> str:
    """Return a stable SHA-256 digest, retrying transient Windows sharing locks."""

    import time

    file_path = Path(path)
    digest = hashlib.sha256()
    last_error: PermissionError | None = None
    for attempt in range(50):
        try:
            digest = hashlib.sha256()
            with file_path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
            return f"sha256:{digest.hexdigest()}"
        except PermissionError as error:
            last_error = error
            if attempt == 49:
                raise
            time.sleep(0.02)
    assert last_error is not None
    raise last_error


def load_atomic_snapshot(
    path: str | Path, *, expected_sha256: str | None = None
) -> LoadedAtomicSnapshot:
    """Validate and hash the same bytes; integrity is distinct from scientific approval."""
    file_path = Path(path).resolve()
    content, actual = read_verified_bytes(file_path, expected_sha256)
    payload = parse_yaml_mapping(content, "atomic snapshot")
    if payload.get("schema_version") != "1.0.0":
        raise ValueError("unsupported atomic snapshot schema_version; expected 1.0.0")
    return LoadedAtomicSnapshot(
        snapshot=AtomicSnapshot.model_validate(payload),
        file_hash=actual,
        path=file_path,
        expected_sha256=None if expected_sha256 is None else normalize_sha256(expected_sha256),
    )
