from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.m1_demo_hub import service
from backend.main import app


def test_m1_demo_hub_reports_missing_saved_artifacts_without_faking_availability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing() -> None:
        raise RuntimeError("FileNotFoundError: exposure-jobs.manifest.json")

    monkeypatch.setattr(service, "_ensure", missing)
    with TestClient(app) as client:
        status = client.get("/api/m1/demo/status")
        assert status.status_code == 200
        assert status.json()["available"] is False
        assert "exposure-jobs.manifest.json" in status.json()["message"]
        assert client.get("/api/m1/demo/overview").status_code == 409
        assert client.get("/api/m1/demo/recovery/catalog").status_code == 409
