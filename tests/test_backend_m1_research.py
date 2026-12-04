from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.m1_research import service
from backend.main import app


def test_m1_research_reports_missing_saved_reports_without_faking_availability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing() -> None:
        raise RuntimeError("ValueError: report directory must be within workspace/reports")

    monkeypatch.setattr(service, "_ensure", missing)
    with TestClient(app) as client:
        status = client.get("/api/m1/research/status")
        assert status.status_code == 200
        assert status.json()["available"] is False
        assert "report directory" in status.json()["message"]
        assert client.get("/api/m1/research/catalog").status_code == 409
