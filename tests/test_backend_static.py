from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import create_app


def _frontend(root: Path) -> Path:
    dist = root / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>ArSpecTwin test</body></html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    return dist


def test_production_app_serves_frontend_and_api_from_one_origin(tmp_path: Path) -> None:
    dist = _frontend(tmp_path)
    with TestClient(create_app(dist)) as client:
        root = client.get("/")
        assert root.status_code == 200
        assert "ArSpecTwin test" in root.text
        assert client.get("/index.html").status_code == 200
        assert client.get("/assets/app.js").text == "console.log('ok')"
        assert client.get("/favicon.svg").status_code == 200
        assert client.get("/api/health").json() == {"status": "ok"}


def test_missing_frontend_bundle_returns_actionable_503(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "missing")) as client:
        response = client.get("/")
        assert response.status_code == 503
        assert response.json()["status"] == "frontend_not_built"
        assert client.get("/api/health").status_code == 200
