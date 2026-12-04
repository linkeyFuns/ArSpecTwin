from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.m2_nodes import service
from backend.main import app


def test_m2_nodes_reports_missing_saved_reports_without_faking_availability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing() -> None:
        raise RuntimeError("ValueError: registered completed direct-forward report required")

    monkeypatch.setattr(service, "_ensure", missing)
    with TestClient(app) as client:
        status = client.get("/api/m2/nodes/status")
        assert status.status_code == 200
        assert status.json()["available"] is False
        assert "direct-forward report required" in status.json()["message"]
        assert client.get("/api/m2/nodes/metadata").status_code == 409
        assert client.get("/api/m2/nodes/views/2.5/zero_onset").status_code == 409
