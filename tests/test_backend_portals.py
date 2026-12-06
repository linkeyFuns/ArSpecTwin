from __future__ import annotations

import ast
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.portal_manager import PortalManager

ROOT = Path(__file__).resolve().parents[1]
LOOPBACK_FRAME_ANCESTORS = "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*"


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
    # The fake child only prints a URL; M07 requires the port to accept connections too.
    monkeypatch.setattr(
        "backend.portal_manager._port_open",
        lambda url, timeout=0.5: url == "http://127.0.0.1:43123/index.zh.html",
    )
    manager = PortalManager()
    running = manager.launch("research_overview", {"port": 0})
    assert running.url == "http://127.0.0.1:43123/index.zh.html"
    assert next(p for p in manager.list() if p.name == "research_overview").running
    manager.stop("research_overview")
    manager.stop("research_overview")
    assert not next(p for p in manager.list() if p.name == "research_overview").running


def test_launch_does_not_trust_a_printed_url_before_the_port_listens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """M07: printing ``http://...`` is not proof of readiness; the socket must accept."""

    class FakeProcess:
        pid = 4243
        returncode: int | None = None

        def __init__(self, argv: list[str], **kwargs: object) -> None:
            kwargs["stdout"].write(b"http://127.0.0.1:43124/index.zh.html\n")  # type: ignore[union-attr]

        def poll(self) -> int | None:
            return self.returncode

        def terminate(self) -> None:
            self.returncode = 0

        def wait(self, timeout: float | None = None) -> int:
            return 0

    monkeypatch.setattr("backend.portal_manager.subprocess.Popen", FakeProcess)
    monkeypatch.setattr("backend.portal_manager._port_open", lambda url, timeout=0.5: False)
    ticks = iter([0.0, 0.0, 1e9])
    monkeypatch.setattr("backend.portal_manager.time.monotonic", lambda: next(ticks))
    manager = PortalManager()
    running = manager.launch("research_overview", {"port": 0})
    assert running.url is None
    manager.stop("research_overview")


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


def _portal_runtime_modules(script: Path) -> list[Path]:
    """Return the ``arspectwin`` modules a ``serve_*.py`` entry point imports directly."""

    tree = ast.parse(script.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.ImportFrom)
            and node.module
            and node.module.startswith("arspectwin")
        ):
            modules.add(node.module)
    files: list[Path] = []
    for module in sorted(modules):
        relative = module.removeprefix("arspectwin.").replace(".", "/")
        candidate = ROOT / "src/arspectwin" / f"{relative}.py"
        if candidate.is_file():
            files.append(candidate)
    return files


def test_legacy_portal_csp_allows_only_loopback_workbench_embedding() -> None:
    """Every portal the workbench offers to embed must accept a loopback parent frame.

    The check is derived from the portal catalog and keys on the **emission point**
    (``Content-Security-Policy``) rather than on a ``frame-ancestors`` literal. Portals that
    build their policy from a shared constant (``m1_browser.CSP``) contain no such literal,
    so keying on the literal silently skipped them.
    """

    emitters: dict[str, str] = {}
    for portal in PortalManager().list():
        for module in _portal_runtime_modules(ROOT / portal.script):
            source = module.read_text(encoding="utf-8")
            if "Content-Security-Policy" not in source:
                continue
            emitters[module.name] = portal.name
            assert LOOPBACK_FRAME_ANCESTORS in source, (
                f"{portal.name} is offered as embeddable but {module.name} sends a "
                "Content-Security-Policy without the loopback frame-ancestors exception"
            )
            # The literal above only proves the allowance exists somewhere in the file; a
            # portal could keep the string (dead branch, unused variable, comment) and still
            # emit the untouched shared constant. Pin the emission itself.
            assert 'send_header("Content-Security-Policy", browser.CSP)' not in source, (
                f"{module.name} emits the unrestricted browser.CSP verbatim; it must send the "
                "loopback-widened policy instead"
            )
    # Guard the derivation itself: 12 catalog portals currently emit a CSP. A tighter count
    # would fail on legitimate refactors, but an empty/partial scan must never look green.
    assert len(emitters) >= 12
    # These two emit through the shared constant, so they are the regression anchors for the
    # "literal-only" blind spot found in the third review.
    assert {"m1_analysis_browser.py", "m1_recovery_browser.py"} <= set(emitters)
