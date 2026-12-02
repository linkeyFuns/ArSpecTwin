"""Exclusive loopback bindings, including Windows SO_EXCLUSIVEADDRUSE."""

from __future__ import annotations

import socket
from http.server import HTTPServer
from typing import Any


def exclusive_bind(server: Any) -> None:
    server.allow_reuse_address = False
    server.allow_reuse_port = False
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        server.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    HTTPServer.server_bind(server)


def bind_owned_service(factory: Any, app: Any, port: int) -> Any:
    """Reuse the frozen handler/app API, not its reusable socket policy.

    A never-served ephemeral prototype supplies its handler and class. The owned
    server is exclusively bound before its first accept; no requested-port probe
    followed by a race-prone reusable bind. No upstream classes are mutated.
    """
    prototype = factory(app, port=0)
    try:
        cls = type("ExclusiveOwnedServer", (type(prototype),), {"server_bind": exclusive_bind})
        owned = cls(("127.0.0.1", port), prototype.RequestHandlerClass)
        if hasattr(prototype, "app"):
            owned.app = prototype.app
        return owned
    finally:
        prototype.server_close()
