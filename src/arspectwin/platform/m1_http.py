"""Bounded HTTP request-body helpers for loopback platform handlers."""

from __future__ import annotations

import select
from typing import Any

_MAX_DISCARD_BYTES = 65536


def read_request_body(handler: Any, length: int) -> bytes:
    """Read an already-validated bounded request body and record consumption."""

    data = handler.rfile.read(length)
    handler._arspec_body_read = True
    return bytes(data)


def discard_request_body(handler: Any, *, max_bytes: int = _MAX_DISCARD_BYTES) -> None:
    """Drain an unread POST body so Windows sockets do not reset on close.

    Rejection responses are often sent before the handler inspects the request body.
    Closing a Windows socket while receive bytes remain queued can turn the response
    into ``WinError 10053``/RST for the client. This helper only drains when the
    handler has not already consumed its body and only within a bounded byte budget.
    """

    if getattr(handler, "command", "") != "POST":
        return
    if getattr(handler, "_arspec_body_read", False):
        return
    if handler.headers.get("Transfer-Encoding"):
        handler.close_connection = True
        handler._arspec_body_read = True
        return
    raw_length = handler.headers.get("Content-Length", "0") or "0"
    try:
        length = int(raw_length)
    except (TypeError, ValueError):
        handler.close_connection = True
        handler._arspec_body_read = True
        return
    if length <= 0:
        handler._arspec_body_read = True
        return
    remaining = min(length, max_bytes)
    try:
        first = True
        while remaining > 0:
            timeout = 0.1 if first else 0.02
            first = False
            readable, _, _ = select.select([handler.connection], [], [], timeout)
            if not readable:
                break
            chunk = handler.rfile.read1(min(remaining, 8192))
            if not chunk:
                break
            remaining -= len(chunk)
    except (OSError, ValueError):
        pass
    handler._arspec_body_read = True
    if length > max_bytes:
        handler.close_connection = True
