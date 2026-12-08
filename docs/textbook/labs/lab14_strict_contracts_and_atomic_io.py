"""Lab 14 (Ch 14): StrictModel contract defense and cross-platform atomic_io write test."""

from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

from pydantic import ValidationError

from arspectwin.atomic_io import replace_with_retry
from arspectwin.schemas import StrictModel


class DemoSnapshotContract(StrictModel):
    snapshot_id: str
    temperature_eV: float


def main() -> int:
    # 1. StrictModel forbids unknown fields and forbids post-init mutation
    extra_rejected = False
    try:
        DemoSnapshotContract(snapshot_id="s1", temperature_eV=2.0, undeclared_field=99)  # type: ignore[call-arg]
    except ValidationError:
        extra_rejected = True

    obj = DemoSnapshotContract(snapshot_id="s1", temperature_eV=2.0)
    mutation_rejected = False
    try:
        obj.temperature_eV = 3.0  # type: ignore[misc]
    except ValidationError:
        mutation_rejected = True

    # 2. Atomic write + SHA-256 verification + tamper detection in a temporary directory
    with tempfile.TemporaryDirectory(prefix="arspectwin-lab14-") as tmp:
        root = Path(tmp)
        target = root / "artifact.json"
        staging = root / "artifact.json.tmp"
        payload = b'{"snapshot_id":"s1","temperature_eV":2.0}\n'
        staging.write_bytes(payload)
        replace_with_retry(staging, target)
        expected_sha = hashlib.sha256(payload).hexdigest()
        actual_sha = hashlib.sha256(target.read_bytes()).hexdigest()
        assert actual_sha == expected_sha

        # Simulate 1-byte tamper
        target.write_bytes(payload + b" ")
        tampered_sha = hashlib.sha256(target.read_bytes()).hexdigest()
        tamper_detected = tampered_sha != expected_sha

    print("[Lab 14] Dual-Contract Defense & Atomic I/O Integrity Audit")
    print(f"  StrictModel rejects extra field:  {extra_rejected}")
    print(f"  StrictModel rejects mutation:     {mutation_rejected}")
    print(f"  Atomic replace SHA-256 matched:   {actual_sha == expected_sha}")
    print(f"  1-byte append tamper detected:    {tamper_detected}")

    assert extra_rejected is True
    assert mutation_rejected is True
    assert tamper_detected is True
    print("Lab 14 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
