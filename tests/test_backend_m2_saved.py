from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.m2_saved import SERVICES
from backend.main import app


@pytest.mark.parametrize("kind", ["comparison", "inversion", "node_comparison", "pixel_residuals"])
def test_saved_m2_reports_fail_closed_when_reports_are_missing(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = SERVICES[kind]

    def missing() -> None:
        raise RuntimeError("ValueError: registered saved M2 report required")

    monkeypatch.setattr(service, "_ensure", missing)
    with TestClient(app) as client:
        status = client.get(f"/api/m2/saved/{kind}/status")
        assert status.status_code == 200
        assert status.json()["available"] is False
        assert "saved M2 report required" in status.json()["message"]
        assert client.get(f"/api/m2/saved/{kind}/metadata").status_code == 409
