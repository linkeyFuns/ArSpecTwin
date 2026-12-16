"""Collect the live Python, REST, CLI, and frontend inventory for V0.9."""

from __future__ import annotations

import ast
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from typer.main import get_command

from arspectwin.cli import app as cli
from backend.main import app as web

ROOT = Path(__file__).resolve().parents[1]
HTTP_METHODS = {"get", "put", "post", "delete", "patch", "options", "head", "trace"}


def python_inventory() -> dict[str, object]:
    """List source files and candidates with the same substantial function body."""
    paths: dict[str, list[Path]] = {
        folder: sorted((ROOT / folder).rglob("*.py"))
        for folder in ("src/arspectwin", "backend", "scripts", "workflows", "tests")
    }
    bodies: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for folder in ("src/arspectwin", "backend", "scripts", "workflows"):
        for path in paths[folder]:
            for node in ast.walk(ast.parse(path.read_bytes())):
                if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                    continue
                body = node.body[1:] if ast.get_docstring(node) is not None else node.body
                if len(body) < 5:
                    continue
                key = tuple(ast.dump(statement) for statement in body)
                bodies[key].append(f"{path.relative_to(ROOT).as_posix()}:{node.lineno}:{node.name}")
    return {
        "files": {
            folder: [path.relative_to(ROOT).as_posix() for path in files]
            for folder, files in paths.items()
        },
        "identical_function_body_candidates": sorted(
            locations for locations in bodies.values() if len(locations) > 1
        ),
    }


def cli_leaves(command: Any, path: tuple[str, ...] = ()) -> list[str]:
    """Enumerate the real Typer command tree, including nested groups."""
    children = getattr(command, "commands", {})
    if not children:
        return [" ".join(path)]
    return [
        leaf for key, child in sorted(children.items())
        for leaf in cli_leaves(child, (*path, key))
    ]


def rest_inventory() -> dict[str, object]:
    """Record registered OpenAPI operations and their request and response schema links."""
    schema = web.openapi()
    return {
        "schemas": sorted(schema["components"]["schemas"]),
        "operations": [
            {
                "path": path,
                "method": method.upper(),
                "operation_id": operation["operationId"],
                "request_body": operation.get("requestBody"),
                "responses": operation["responses"],
            }
            for path, endpoints in sorted(schema["paths"].items())
            for method, operation in sorted(endpoints.items())
            if method in HTTP_METHODS
        ],
    }


def frontend_inventory() -> dict[str, object]:
    """Record declaration and fetch sites as leads for manual call-chain review."""
    source = ROOT / "frontend" / "src"
    paths = sorted([*source.rglob("*.ts"), *source.rglob("*.tsx")])
    declaration = re.compile(r"^(?:\s*export\s+)?\s*(?:type|interface)\s+(\w+)")
    call = re.compile(r"\bfetch\s*\(")
    inventory: dict[str, object] = {}
    for path in paths:
        lines = path.read_text(encoding="utf-8").splitlines()
        inventory[path.relative_to(ROOT).as_posix()] = {
            "lines": len(lines),
            "types": [
                {"line": number, "name": match[1]}
                for number, line in enumerate(lines, start=1)
                if (match := declaration.match(line))
            ],
            "fetch_sites": [
                {"line": number, "text": line.strip()}
                for number, line in enumerate(lines, start=1) if call.search(line)
            ],
        }
    return inventory


def main() -> None:
    """Write a deterministic inventory to standard output."""
    print(json.dumps({
        "python": python_inventory(),
        "rest": rest_inventory(),
        "cli": cli_leaves(get_command(cli)),
        "frontend": frontend_inventory(),
    }, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
