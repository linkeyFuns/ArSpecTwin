"""Atomic replacement with bounded retries for transient Windows sharing locks."""

from __future__ import annotations

import os
import time
from pathlib import Path


def replace_with_retry(
    source: Path,
    target: Path,
    *,
    attempts: int = 50,
    delay_s: float = 0.02,
) -> None:
    """Replace ``target`` with ``source``, retrying transient Windows locks.

    Python's default ``open`` does not share delete access, so a concurrent reader on
    Windows can make ``os.replace`` fail with ``PermissionError`` (WinError 5/32).
    POSIX renames are unaffected by open readers. The original error is raised once
    the bounded retry budget is exhausted; this never hides a persistent failure.
    """
    if attempts < 1:
        raise ValueError("attempts must be positive")
    for attempt in range(attempts):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay_s)


def read_bytes_with_retry(
    path: Path,
    *,
    attempts: int = 50,
    delay_s: float = 0.02,
) -> bytes:
    """Read bytes while retrying transient Windows sharing locks."""

    if attempts < 1:
        raise ValueError("attempts must be positive")
    for attempt in range(attempts):
        try:
            return Path(path).read_bytes()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay_s)
    raise AssertionError("unreachable")
