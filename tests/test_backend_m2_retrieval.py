from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.m2_retrieval import service
from backend.main import app


def test_m2_retrieval_reports_missing_local_artifacts_without_faking_availability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing() -> None:
        raise RuntimeError("reports_root missing required artifacts: fixture")

    monkeypatch.setattr(service, "_ensure", missing)
    with TestClient(app) as client:
        status = client.get("/api/m2/retrieval/status")
        assert status.status_code == 200
        assert status.json()["available"] is False
        assert "missing required artifacts" in status.json()["message"]
        assert client.get("/api/m2/retrieval/catalog").status_code == 409
