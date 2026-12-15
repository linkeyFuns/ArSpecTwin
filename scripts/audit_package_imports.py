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

# Authoritative L0-L6 layer ranks (V0.8-R4, A11).
PACKAGE_LAYER_RANK: dict[str, int] = {
    "arspectwin": 0,
    "arspectwin.schemas": 0,
    "arspectwin.atomic": 0,
    "arspectwin.common": 0,
    "arspectwin.atomic_io": 0,
    "arspectwin.kinetics": 1,
    "arspectwin.spectra": 2,
    "arspectwin.instrument": 4,
    "arspectwin.experiment": 4,
    "arspectwin.infer": 5,
    "arspectwin.identifiability": 5,
    "arspectwin.learn": 5,
    "arspectwin.datasets": 5,
    "arspectwin.gates": 5,
    "arspectwin.review": 5,
    "arspectwin.forward": 6,
    "arspectwin.sr430_forward": 6,
    "arspectwin.simulate": 6,
    "arspectwin.run": 6,
    "arspectwin.portable": 6,
    "arspectwin.platform": 6,
    "arspectwin.desktop": 6,
    "arspectwin.cli": 6,
    "arspectwin.web": 6,
    "arspectwin.verify": 6,
    "backend": 6,
}

# Frozen historical L5 -> L6 upward debt allowlist (ratchet ceiling; may only shrink!).
REGISTERED_HISTORICAL_L5_TO_L6_ALLOWLIST: set[tuple[str, str]] = {
    ("arspectwin.datasets", "arspectwin.simulate"),
    ("arspectwin.identifiability", "arspectwin.platform"),
    ("arspectwin.identifiability", "arspectwin.simulate"),
    ("arspectwin.infer", "arspectwin.platform"),
    ("arspectwin.infer", "arspectwin.simulate"),
    ("arspectwin.learn", "arspectwin.simulate"),
}

# Frozen historical package SCC ceiling (may only shrink!).
REGISTERED_HISTORICAL_PACKAGE_CYCLES: tuple[tuple[str, ...], ...] = (
    (
        "arspectwin.datasets",
        "arspectwin.identifiability",
        "arspectwin.infer",
        "arspectwin.learn",
        "arspectwin.platform",
        "arspectwin.simulate",
    ),
)
# Imports inside the six module SCCs at 75e91d4, relative to the arspectwin package.
HISTORICAL_CYCLIC_IMPORTS: dict[str, tuple[str, ...]] = {
    "datasets.m1_joint_learning": (
        "datasets.m1_learning",
        "simulate.m1_joint_design",
        "simulate.m1_operating_sweep",
    ),
    "datasets.m1_learning": (
        "datasets.m1_joint_learning",
        "datasets.m1_merged_learning",
        "infer.m1_operating_recovery",
    ),
    "datasets.m1_merged_learning": (
        "datasets.m1_learning",
        "learn.m1_evaluation_protocol",
        "learn.m1_frozen_evaluation",
    ),
    "identifiability.m1_width_profile_figures": (
        "identifiability.m1_width_profile_run",
    ),
    "identifiability.m1_width_profile_run": (
        "identifiability.m1_width_profile_figures",
    ),
    "infer.m1_operating_recovery": (
        "simulate.m1_operating_sweep",
    ),
    "infer.m1_planned_exposure_atlas": (
        "infer.m1_planned_exposure_atlas_figures",
    ),
    "infer.m1_planned_exposure_atlas_figures": (
        "infer.m1_planned_exposure_atlas",
    ),
    "kinetics.closure": (
        "kinetics.reduced",
    ),
    "kinetics.reduced": (
        "kinetics.closure",
    ),
    "learn.m1_branch_ablation": (
        "datasets.m1_learning",
        "learn.m1_ridge",
        "learn.m1_summary_ridge",
    ),
    "learn.m1_evaluation_protocol": (
        "datasets.m1_learning",
        "learn.m1_ridge",
        "learn.saved_prediction",
        "simulate.m1_joint_design",
        "simulate.m1_operating_sweep",
    ),
    "learn.m1_frozen_evaluation": (
        "datasets.m1_learning",
        "learn.m1_evaluation_protocol",
        "learn.saved_prediction",
        "simulate.m1_joint_design",
    ),
    "learn.m1_ridge": (
        "datasets.m1_learning",
    ),
    "learn.m1_summary_ridge": (
        "datasets.m1_learning",
        "learn.m1_ridge",
    ),
    "learn.saved_prediction": (
        "datasets.m1_learning",
        "learn.m1_branch_ablation",
        "learn.m1_ridge",
        "learn.m1_summary_ridge",
    ),
    "platform.m1_archive_readers": (
        "platform.m1_session_archive",
    ),
    "platform.m1_saved_comparison": (
        "simulate.m1_scenario_batch_report",
    ),
    "platform.m1_scenario_browser": (
        "platform.m1_saved_comparison",
    ),
    "platform.m1_session_archive": (
        "platform.m1_archive_readers",
    ),
    "simulate.m1_joint_design": (
        "datasets.m1_learning",
        "simulate.m1_operating_sweep",
    ),
    "simulate.m1_operating_sweep": (
        "simulate.m1_joint_design",
    ),
    "simulate.m1_scenario_batch": (
        "platform.m1_scenario_browser",
    ),
    "simulate.m1_scenario_batch_report": (
        "simulate.m1_scenario_batch",
    ),
}
REGISTERED_CYCLIC_MODULE_EDGES = frozenset(
    (f"arspectwin.{source}", f"arspectwin.{target}")
    for source, targets in HISTORICAL_CYCLIC_IMPORTS.items()
    for target in targets
)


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
        if len(component) > 1 or start in graph[start]:
            result.append(sorted(component))
    return result


def cyclic_import_edges(graph: dict[str, set[str]]) -> frozenset[tuple[str, str]]:
    """Return directed imports whose endpoints belong to the same cyclic SCC."""
    return frozenset(
        (source, target)
        for component in map(set, cycles(graph))
        for source in component
        for target in graph[source] & component
    )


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

        # V0.8-R4 L0-L6 architecture boundary enforcement (A11):
        # 1. Core packages must never import backend.
        backend_leaks = sorted(
            edge for edge in locations if edge[0].startswith("arspectwin") and edge[1] == "backend"
        )
        if backend_leaks:
            parser.exit(1, f"Forbidden arspectwin -> backend edges: {backend_leaks}\n")

        # 2. L0-L4 must have ZERO upward dependencies; L5->L6 may not grow beyond allowlist.
        unregistered = sorted(
            pkg
            for pkg in package_edges
            if pkg.startswith("arspectwin") and pkg not in PACKAGE_LAYER_RANK
        )
        if unregistered:
            parser.exit(1, f"Unregistered arspectwin packages in L0-L6 layer map: {unregistered}\n")

        upward_violations: list[tuple[str, str]] = []
        for src_pkg, dst_pkg in sorted(locations):
            src_rank = PACKAGE_LAYER_RANK.get(src_pkg)
            dst_rank = PACKAGE_LAYER_RANK.get(dst_pkg)
            if src_rank is None or dst_rank is None:
                continue
            if src_rank < dst_rank and (
                src_pkg,
                dst_pkg,
            ) not in REGISTERED_HISTORICAL_L5_TO_L6_ALLOWLIST:
                upward_violations.append((src_pkg, dst_pkg))
        if upward_violations:
            parser.exit(1, f"L0-L6 upward dependency violations: {upward_violations}\n")

        # 3. Package/module cycle ratchet: zero new cycles or SCC expansion permitted.
        historical_packages = tuple(map(frozenset, REGISTERED_HISTORICAL_PACKAGE_CYCLES))
        new_package_cycles = [
            component for component in cycles(package_edges)
            if not any(set(component) <= historical for historical in historical_packages)
        ]
        if new_package_cycles:
            parser.exit(1, f"Unregistered package cycle detected: {new_package_cycles}\n")
        new_cyclic_edges = cyclic_import_edges(module_edges) - REGISTERED_CYCLIC_MODULE_EDGES
        if new_cyclic_edges:
            parser.exit(1, f"Unregistered cyclic module imports: {sorted(new_cyclic_edges)}\n")

        print("V0.3 dependency boundaries passed.")
        print("L0-L6 architecture boundaries passed.")


if __name__ == "__main__":
    main()
