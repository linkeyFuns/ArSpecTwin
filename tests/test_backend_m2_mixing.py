from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.m2_mixing import service
from backend.main import app


def test_m2_mixing_reports_missing_saved_reports_without_faking_availability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing() -> None:
        raise RuntimeError("ValueError: registered completed mixing report required")

    monkeypatch.setattr(service, "_ensure", missing)
    with TestClient(app) as client:
        status = client.get("/api/m2/mixing/status")
        assert status.status_code == 200
        assert status.json()["available"] is False
        assert "mixing report required" in status.json()["message"]
        assert client.get("/api/m2/mixing/metadata").status_code == 409
        assert client.get("/api/m2/mixing/views/zero_onset").status_code == 409
