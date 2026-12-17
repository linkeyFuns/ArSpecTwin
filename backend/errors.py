"""Shared backend domain exceptions decoupled from legacy M1/M2 simulator modules."""

from __future__ import annotations

from backend.runs import sanitize_paths


class SimulatorUnavailableError(RuntimeError):
    """Required public data, frozen artifact, or host prerequisite is unavailable (HTTP 409)."""


class SimulatorInvalidRequestError(ValueError):
    """Client scientific or transport request failed validation (HTTP 422)."""


class SimulatorNotFoundError(LookupError):
    """Requested run, cache entry, instrument config, or archive was not found (HTTP 404)."""


def sanitize_error(error: Exception) -> str:
    """Strip host-local absolute paths from exception messages before returning to callers."""
    return sanitize_paths(str(error))
