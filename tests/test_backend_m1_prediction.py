from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.m1_prediction import service
from backend.main import app


def test_m1_prediction_reports_missing_training_lineage_without_faking_availability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing() -> None:
        raise RuntimeError("FileNotFoundError: frozen training directory")

    monkeypatch.setattr(service, "_ensure", missing)
    with TestClient(app) as client:
        status = client.get("/api/m1/prediction/status")
        assert status.status_code == 200
        assert status.json()["available"] is False
        assert "frozen training" in status.json()["message"]
        assert client.get("/api/m1/prediction/catalog").status_code == 409
        assert client.get("/api/m1/prediction/views/0/model").status_code == 409
