"""List explicit internal import edges and strongly connected components."""

from __future__ import annotations

import argparse
import ast
from collections import defaultdict
from importlib.util import resolve_name
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REMOVED_IMPORTS = {
    ("arspectwin.experiment", "arspectwin.instrument"),
    ("arspectwin.instrument", "arspectwin.experiment"),
    ("arspectwin.instrument", "arspectwin.infer"),
    ("arspectwin.kinetics", "arspectwin.learn"),
    ("arspectwin.kinetics", "arspectwin.platform"),
    ("arspectwin.spectra", "arspectwin.forward"),
    ("arspectwin.spectra", "arspectwin.instrument"),
}
FORWARD_PACKAGES = ("atomic", "common", "instrument", "kinetics", "simulate", "spectra")
LEGACY_FORWARD_IMPORT = ("arspectwin.spectra.forward", "arspectwin.forward")


def import_targets(node: ast.AST, package: str) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        base = "." * node.level + (node.module or "")
        base = resolve_name(base, package) if node.level else base
        return [base, *(f"{base}.{alias.name}" for alias in node.names)]
    return []


def package_key(name: str) -> str:
    if name.startswith("arspectwin."):
        return ".".join(name.split(".")[:2])
    return name.partition(".")[0]


def reachable(graph: dict[str, set[str]], start: str) -> set[str]:
    seen: set[str] = set()
    pending = [start]
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node)
            pending.extend(graph[node] - seen)
    return seen


def cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    remaining = set(graph)
    result = []
    while remaining:
        start = min(remaining)
        component = {node for node in reachable(graph, start) if start in reachable(graph, node)}
        remaining -= component
        if len(component) > 1:
            result.append(sorted(component))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Check the V0.3 dependency boundaries."
    )
    args = parser.parse_args()
    modules: dict[str, Path] = {}
    for base in (ROOT / "src", ROOT):
        directory = base / ("arspectwin" if base.name == "src" else "backend")
        for path in directory.rglob("*.py"):
            parts = path.relative_to(base).with_suffix("").parts
            name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
            modules[name] = path

    module_edges: dict[str, set[str]] = {name: set() for name in modules}
    package_edges: dict[str, set[str]] = {package_key(name): set() for name in modules}
    locations: dict[tuple[str, str], set[str]] = defaultdict(set)
    legacy_forward_locations: set[str] = set()
    for name, path in modules.items():
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        for node in ast.walk(ast.parse(path.read_bytes())):
            if not isinstance(node, ast.Import | ast.ImportFrom):
                continue
            targets = set(import_targets(node, package)) & modules.keys()
            # For from-package imports of submodules, record the explicit submodule targets.
            if isinstance(node, ast.ImportFrom):
                targets = {
                    target
                    for target in targets
                    if not any(other.startswith(target + ".") for other in targets)
                }
            for target in targets - {name}:
                location = f"{path.relative_to(ROOT).as_posix()}:{node.lineno}"
                if (name, target) == LEGACY_FORWARD_IMPORT:
                    legacy_forward_locations.add(location)
                    continue
                module_edges[name].add(target)
                edge = package_key(name), package_key(target)
                if edge[0] != edge[1]:
                    package_edges[edge[0]].add(edge[1])
                    locations[edge].add(location)

    for (source, target), refs in sorted(locations.items()):
        print(f"{source} -> {target} ({len(refs)} sites, e.g. {min(refs)})")
    if legacy_forward_locations:
        source, target = LEGACY_FORWARD_IMPORT
        refs_text = ", ".join(sorted(legacy_forward_locations))
        print(f"Legacy forward exports, reported separately: {source} -> {target} ({refs_text})")
    print(f"modules={len(modules)} package_edges={len(locations)}")
    print(f"package_cycles={cycles(package_edges)}")
    print(f"module_cycles={cycles(module_edges)}")
    if args.check:
        forbidden = (
            REMOVED_IMPORTS
            | {(f"arspectwin.{name}", "backend") for name in FORWARD_PACKAGES}
            | {("arspectwin.forward", "backend")}
        )
        violations = sorted(forbidden & locations.keys())
        if violations:
            parser.exit(1, f"Forbidden dependency edges: {violations}\n")
        print("V0.3 dependency boundaries passed.")


if __name__ == "__main__":
    main()
