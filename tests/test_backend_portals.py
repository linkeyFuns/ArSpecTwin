from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.portal_manager import PortalManager

ROOT = Path(__file__).resolve().parents[1]


def test_all_legacy_portals_are_discovered_with_arguments() -> None:
    portals = PortalManager().list()
    assert len(portals) == 31
    assert {portal.category for portal in portals} == {"M1", "M2"}
    assert all(portal.arguments for portal in portals)
    assert all((ROOT / portal.script).is_file() for portal in portals)


def test_portal_arguments_preserve_types_choices_and_required_flags() -> None:
    portals = {portal.name: portal for portal in PortalManager().list()}
    research = {argument.name: argument for argument in portals["research_overview"].arguments}
    assert research["port"].kind == "int"
    assert research["port"].default == 0
    assert research["language"].choices == ["zh", "en"]
    assert research["check_only"].kind == "bool"

    retrieval = {argument.name: argument for argument in portals["m2_retrieval_platform"].arguments}
    assert retrieval["compatibility"].required is True
    assert retrieval["session"].required is True


def test_launch_rejects_unknown_portal_and_missing_required_arguments() -> None:
    manager = PortalManager()
    with pytest.raises(ValueError, match="unknown portal"):
        manager.launch("not_a_portal", {})
    with pytest.raises(ValueError, match="missing required argument: compatibility"):
        manager.launch("m2_retrieval_platform", {})


def test_launch_detects_loopback_url_and_stop_is_idempotent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeProcess:
        pid = 4242
        returncode: int | None = None

        def __init__(self, argv: list[str], **kwargs: object) -> None:
            assert argv[1].endswith("serve_research_overview.py")
            stream = kwargs["stdout"]
            assert hasattr(stream, "write")
            stream.write(b"ArSpecTwin: http://127.0.0.1:43123/index.zh.html\n")
            stream.flush()

        def poll(self) -> int | None:
            return self.returncode

        def terminate(self) -> None:
            self.returncode = 0

        def wait(self, timeout: float | None = None) -> int:
            return 0

    monkeypatch.setattr("backend.portal_manager.subprocess.Popen", FakeProcess)
    manager = PortalManager()
    running = manager.launch("research_overview", {"port": 0})
    assert running.url == "http://127.0.0.1:43123/index.zh.html"
    assert next(p for p in manager.list() if p.name == "research_overview").running
    manager.stop("research_overview")
    manager.stop("research_overview")
    assert not next(p for p in manager.list() if p.name == "research_overview").running


def test_portal_api_lists_live_schema_and_rejects_bad_launches() -> None:
    with TestClient(app) as client:
        response = client.get("/api/portals")
        assert response.status_code == 200
        portals = response.json()["portals"]
        assert len(portals) == 31
        assert all("arguments" in portal for portal in portals)
        assert (
            client.post("/api/portals/not_a_portal/launch", json={"values": {}}).status_code == 400
        )
        assert (
            client.post(
                "/api/portals/m2_retrieval_platform/launch", json={"values": {}}
            ).status_code
            == 400
        )


def test_legacy_portal_csp_allows_only_loopback_workbench_embedding() -> None:
    files = [
        "m1_demo_hub.py",
        "m1_exposure_browser.py",
        "m1_factorial_overview.py",
        "m1_portal.py",
        "m1_recovery_results_browser.py",
        "m1_research_overview.py",
        "m1_scenario_browser.py",
    ]
    for name in files:
        source = (ROOT / "src/arspectwin/platform" / name).read_text(encoding="utf-8")
        assert "frame-ancestors 'none'" not in source
        assert "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*" in source
