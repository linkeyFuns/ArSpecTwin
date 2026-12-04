from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.m2_mechanism import service
from backend.main import app


def test_m2_mechanism_reports_missing_saved_reports_without_faking_availability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing() -> None:
        raise RuntimeError("ValueError: registered completed mechanism report required: residual")

    monkeypatch.setattr(service, "_ensure", missing)
    with TestClient(app) as client:
        status = client.get("/api/m2/mechanism/status")
        assert status.status_code == 200
        assert status.json()["available"] is False
        assert "mechanism report required" in status.json()["message"]
        assert client.get("/api/m2/mechanism/metadata").status_code == 409
        assert client.get("/api/m2/mechanism/lines/811.5311").status_code == 409
