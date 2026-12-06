"""Discovery and process management for the legacy M1/M2 portal scripts."""

from __future__ import annotations

import ast
import os
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

from backend.schemas import PortalArgument, PortalInfo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = PROJECT_ROOT / "workflows"
LOG_ROOT = PROJECT_ROOT / "runs" / "portal-logs"
_URL = re.compile(r"https?://(?:127\.0\.0\.1|localhost):\d+[^\s\"'<>]*")


def _reject_flag_like(name: str, value: object) -> str:
    """Values are passed as separate argv tokens, so a leading ``-`` becomes a new option.

    Without this guard a request value like ``--language=en`` (or a JSON list element) turns
    into an extra flag for the child process instead of a value.
    """

    text = str(value)
    if text.startswith("-"):
        raise ValueError(f"{name} must not start with '-': {text}")
    return text


def _port_open(url: str, timeout: float = 0.5) -> bool:
    """True when something accepts TCP connections at the URL's host/port."""

    parts = urlsplit(url)
    if not parts.hostname or not parts.port:
        return False
    try:
        with socket.create_connection((parts.hostname, parts.port), timeout=timeout):
            return True
    except OSError:
        return False


def _literal(node: ast.AST | None) -> object | None:
    if node is None:
        return None
    try:
        return cast("object | None", ast.literal_eval(node))
    except (ValueError, TypeError):
        return None


def _arguments(path: Path) -> list[PortalArgument]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    result: list[PortalArgument] = []
    for node in ast.walk(tree):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_argument"
            and node.args
        ):
            continue
        flag = _literal(node.args[0])
        if not isinstance(flag, str):
            continue
        keywords = {item.arg: item.value for item in node.keywords if item.arg}
        positional = not flag.startswith("-")
        name = flag if positional else flag.lstrip("-").replace("-", "_")
        action = _literal(keywords.get("action"))
        nargs = _literal(keywords.get("nargs"))
        raw_choices = _literal(keywords.get("choices"))
        choices = (
            [str(value) for value in raw_choices]
            if isinstance(raw_choices, (list, tuple, set))
            else None
        )
        default = _literal(keywords.get("default"))
        type_node = keywords.get("type")
        type_name = type_node.id if isinstance(type_node, ast.Name) else _literal(type_node)
        required = not positional and keywords.get("default") is None and action != "store_true"
        if positional and nargs not in ("?", "*"):
            required = True
        if action == "store_true":
            kind = "bool"
        elif choices is not None:
            kind = "choice"
        elif type_name == "int":
            kind = "int"
        elif isinstance(nargs, int) and nargs > 1:
            kind = "json"
        else:
            kind = "text"
        help_text = _literal(keywords.get("help"))
        result.append(
            PortalArgument(
                name=name,
                required=required,
                kind=kind,
                default=default,
                choices=choices,
                help=str(help_text or ""),
                positional=positional,
            )
        )
    return result


def discover() -> dict[str, PortalInfo]:
    portals: dict[str, PortalInfo] = {}
    for path in sorted(WORKFLOWS.glob("serve_*.py")):
        name = path.stem.removeprefix("serve_")
        try:
            doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or ""
        except (OSError, SyntaxError, UnicodeDecodeError):
            doc = ""
        portals[name] = PortalInfo(
            name=name,
            description=doc.strip(),
            script=f"workflows/{path.name}",
            category="M2" if "m2" in name else "M1",
            arguments=_arguments(path),
        )
    return portals


@dataclass
class _Running:
    process: subprocess.Popen[bytes]
    url: str | None
    log_path: Path
    last_error: str | None = None


class PortalManager:
    def __init__(self) -> None:
        self._catalog = discover()
        self._running: dict[str, _Running] = {}

    def _argv(self, portal: PortalInfo, values: dict[str, object]) -> list[str]:
        argv = [sys.executable, str(PROJECT_ROOT / portal.script)]
        for argument in portal.arguments:
            value = values.get(argument.name)
            if argument.kind == "bool":
                if value and not argument.positional:
                    argv.append("--" + argument.name.replace("_", "-"))
                continue
            if value is None or value == "":
                if argument.required:
                    raise ValueError(f"missing required argument: {argument.name}")
                continue
            if (
                argument.kind == "choice"
                and argument.choices
                and str(value) not in argument.choices
            ):
                raise ValueError(f"invalid choice for {argument.name}: {value}")
            if argument.kind == "int":
                try:
                    value = int(str(value))
                except (TypeError, ValueError) as error:
                    raise ValueError(f"{argument.name} must be an integer") from error
                if value < 0:
                    # A leading '-' would be parsed as an option by the child argparse.
                    raise ValueError(f"{argument.name} must not be negative: {value}")
            elif argument.kind == "json":
                import json

                if not isinstance(value, list):
                    try:
                        value = json.loads(str(value))
                    except json.JSONDecodeError as error:
                        raise ValueError(f"{argument.name} must be a JSON list") from error
                if not isinstance(value, list):
                    raise ValueError(f"{argument.name} must be a JSON list")
                for item in value:
                    if not argument.positional:
                        argv.append("--" + argument.name.replace("_", "-"))
                    argv.append(_reject_flag_like(argument.name, item))
                continue
            else:
                value = _reject_flag_like(argument.name, value)
            if not argument.positional:
                argv.append("--" + argument.name.replace("_", "-"))
            argv.append(str(value))
        return argv

    def list(self) -> list[PortalInfo]:
        portals = []
        for name, portal in self._catalog.items():
            running = self._running.get(name)
            if running is not None and running.process.poll() is not None:
                self._running.pop(name, None)
                running = None
            portals.append(
                portal.model_copy(
                    update={
                        "running": running is not None,
                        "url": running.url if running else None,
                        "pid": running.process.pid if running else None,
                        "last_error": running.last_error if running else None,
                    }
                )
            )
        return portals

    def launch(self, name: str, values: dict[str, object]) -> _Running:
        portal = self._catalog.get(name)
        if portal is None:
            raise ValueError(f"unknown portal: {name}")
        current = self._running.get(name)
        if current is not None and current.process.poll() is None:
            return current
        argv = self._argv(portal, values)
        LOG_ROOT.mkdir(parents=True, exist_ok=True)
        log_path = LOG_ROOT / f"{name}-{int(time.time())}.log"
        env = os.environ.copy()
        env["PYTHONPATH"] = str(PROJECT_ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
        with log_path.open("wb") as log:
            process = subprocess.Popen(
                argv,
                cwd=PROJECT_ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        running = _Running(process=process, url=None, log_path=log_path)
        self._running[name] = running
        deadline = time.monotonic() + 12.0
        while time.monotonic() < deadline:
            text = log_path.read_text(encoding="utf-8", errors="replace")
            match = _URL.search(text)
            if match:
                url = match.group(0)
                # A portal typically prints its planned URL before the socket is bound, and a
                # crashed child can leave the line behind. Only accept the URL once the port
                # actually accepts connections and the child is still alive.
                if process.poll() is None and _port_open(url):
                    running.url = url
                    return running
            if process.poll() is not None:
                running.last_error = text[-2000:] or f"portal exited with code {process.returncode}"
                self._running.pop(name, None)
                raise RuntimeError(running.last_error)
            time.sleep(0.2)
        return running

    def stop(self, name: str) -> None:
        running = self._running.pop(name, None)
        if running is None:
            return
        if running.process.poll() is None:
            running.process.terminate()
            try:
                running.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                running.process.kill()
                running.process.wait(timeout=5)

    def stop_all(self) -> None:
        for name in list(self._running):
            self.stop(name)
