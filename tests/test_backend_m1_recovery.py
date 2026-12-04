from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.m1_recovery import service
from backend.main import app


def test_m1_recovery_reports_missing_saved_results_without_faking_availability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing() -> None:
        raise RuntimeError("FileNotFoundError: atlas manifest")

    monkeypatch.setattr(service, "_ensure", missing)
    with TestClient(app) as client:
        status = client.get("/api/m1/recovery/status")
        assert status.status_code == 200
        assert status.json()["available"] is False
        assert "atlas manifest" in status.json()["message"]
        assert client.get("/api/m1/recovery/catalog").status_code == 409
        assert client.get("/api/m1/recovery/views/obs-000").status_code == 409
