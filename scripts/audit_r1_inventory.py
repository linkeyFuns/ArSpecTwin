# ruff: noqa: E501
"""R1 repository inventory: sizes, research script classification, dependency edges and local-only artifact references."""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TRACKED_OUT = ROOT / "docs/R1_ARCHITECTURE_INVENTORY.json"
ACTIVE_RESEARCH = {
    "scripts/crv1_run.py": "authoritative research CLI (registry-bound fixed default model)",
    "scripts/run_crv12_convergence.py": "authoritative corrected 12-condition convergence acceptance",
    "scripts/run_crv12_release.py": "authoritative CR v1.2 release summary generator",
}
SHARED = {
    "scripts/akd_common.py": "shared run directory / JSON / CSV helpers used by AKD and R1 entries",
    "scripts/check_architecture_compliance.py": "architecture compliance guard and report generator",
}
DIRECTORY_GROUPS = ("src", "backend", "frontend", "scripts", "workflows", "docs", "configs", "tests", "data", "tasks")


def _git(*args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    return (proc.stdout or "").strip() if proc.returncode == 0 else ""


def _tracked_files() -> list[str]:
    files = [line for line in _git("ls-files").splitlines() if line]
    others = [line[3:] for line in _git("status", "--short").splitlines() if line.startswith("?? ")]
    excluded = ("outputs/", "data/catalog/")
    files.extend(path for path in others if not path.startswith(excluded) and (ROOT / path).is_file())
    return sorted(set(files))


def _line_count(path: Path) -> int:
    try:
        return len(path.read_text(encoding="utf-8", errors="ignore").splitlines())
    except OSError:
        return 0


def _classify(rel: str) -> tuple[str, str]:
    if rel in ACTIVE_RESEARCH:
        return "authoritative_active_research", ACTIVE_RESEARCH[rel]
    if rel in SHARED:
        return "shared_capability", SHARED[rel]
    name = Path(rel).name
    if name.startswith(("run_akd", "akd_", "replay_akd")):
        return "reproducible_historical_experiment", "historical AKD experiment/closure script kept for reproducibility"
    if name.startswith(("run_crv", "crv")) and name not in ACTIVE_RESEARCH:
        return "reproducible_historical_experiment", "historical CRV experiment/release script superseded by R1 active entries"
    if name.startswith(("run_adh", "adh_")):
        return "reproducible_historical_experiment", "historical ADH experiment script"
    if "candidate" in name or "probe" in name:
        return "deprecated_or_superseded_candidate", "candidate/probe script without active entry dependency"
    return "supporting_or_historical", "supporting script outside active CR research path"


def _module_imports(path: Path) -> dict[str, list[str]]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return {"scripts": [], "arspectwin": [], "private_script_symbols": []}
    scripts: list[str] = []
    core: list[str] = []
    private: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module.startswith("scripts"):
                scripts.append(node.module)
                private.extend(f"{node.module}.{alias.name}" for alias in node.names if alias.name.startswith("_"))
            elif node.module.startswith("arspectwin"):
                core.append(node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("scripts"):
                    scripts.append(alias.name)
                elif alias.name.startswith("arspectwin"):
                    core.append(alias.name)
    return {"scripts": sorted(set(scripts)), "arspectwin": sorted(set(core)), "private_script_symbols": sorted(set(private))}


def _scan_references(path: Path) -> dict[str, int]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    return {
        "outputs_path_mentions": len(re.findall(r"outputs/", text)),
        "absolute_windows_path_mentions": len(re.findall(r"[A-Za-z]:\\\\", text)),
    }


def build_inventory() -> dict[str, Any]:
    tracked = _tracked_files()
    counts: dict[str, dict[str, Any]] = defaultdict(lambda: {"files": 0, "lines": 0})
    extensions = Counter()
    for rel in tracked:
        path = ROOT / rel
        group = rel.split("/", 1)[0] if "/" in rel else "root"
        counts[group]["files"] += 1
        counts[group]["lines"] += _line_count(path)
        suffixes = "".join(path.suffixes[-2:]) if path.suffixes[-2:] == [".tar", ".gz"] else path.suffix
        extensions[suffixes or "<none>"] += 1
    script_paths = sorted(rel for rel in tracked if rel.startswith("scripts/") and rel.endswith(".py"))
    scripts: dict[str, dict[str, Any]] = {}
    dependency_edges: dict[str, list[str]] = {}
    private_imports: dict[str, list[str]] = {}
    local_refs: dict[str, dict[str, int]] = {}
    classification_counts: Counter[str] = Counter()
    for rel in script_paths:
        path = ROOT / rel
        category, rationale = _classify(rel)
        classification_counts[category] += 1
        imports = _module_imports(path)
        scripts[rel] = {
            "category": category,
            "rationale": rationale,
            "lines": _line_count(path),
            "imports_scripts": imports["scripts"],
            "imports_arspectwin": imports["arspectwin"],
        }
        if imports["scripts"]:
            dependency_edges[rel] = imports["scripts"]
        if imports["private_script_symbols"]:
            private_imports[rel] = imports["private_script_symbols"]
        local_refs[rel] = _scan_references(path)
    # dependency chain between main and current branch
    base = _git("merge-base", "main", "HEAD")
    ahead = _git("rev-list", "--count", "main..HEAD")
    behind = _git("rev-list", "--count", "HEAD..main")
    commits = _git("log", "--oneline", "main..HEAD").splitlines()
    outputs_dir = ROOT / "outputs"
    local_outputs_runs = 0
    if outputs_dir.is_dir():
        local_outputs_runs = sum(1 for p in outputs_dir.glob("*/runs/*") if p.is_dir())
    untracked = [line for line in _git("status", "--short").splitlines() if line]
    inventory = {
        "schema_version": "r1-architecture-inventory/1",
        "date": "2026-12-25",
        "research_only": True,
        "production_admission": False,
        "baseline_commit": base,
        "branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "head": _git("rev-parse", "HEAD"),
        "main_head": _git("rev-parse", "main"),
        "stack": {"commits_ahead_of_main": int(ahead or 0), "behind_main": int(behind or 0), "commits": commits},
        "tracked_file_count": len(tracked),
        "directory_counts": {k: counts[k] for k in sorted(counts) if k in DIRECTORY_GROUPS or k == "root"},
        "extension_counts": dict(extensions.most_common()),
        "script_count": len(scripts),
        "script_classification_counts": dict(classification_counts),
        "scripts": scripts,
        "script_dependency_edges": dependency_edges,
        "cross_script_private_symbol_imports": private_imports,
        "local_path_references": {k: v for k, v in local_refs.items() if v["outputs_path_mentions"] or v["absolute_windows_path_mentions"]},
        "local_only": {
            "outputs_present": outputs_dir.is_dir(),
            "outputs_run_directories": local_outputs_runs,
            "note": "outputs/, data raw/derived restricted assets and data/catalog are local-only and never uploaded.",
        },
        "working_tree_status": untracked,
        "core_research_modules": {
            rel: {
                "lines": _line_count(ROOT / rel),
                "layer": layer,
                "imports": _module_imports(ROOT / rel),
            }
            for rel, layer in (
                ("src/arspectwin/atomic/state_roles.py", "L0 atomic"),
                ("src/arspectwin/spectra/cr_observables.py", "L2 spectra"),
                ("src/arspectwin/kinetics/atomic_dataset_solver.py", "L1 kinetics"),
                ("src/arspectwin/simulate/cr_model_registry.py", "L6 simulate/research"),
                ("src/arspectwin/simulate/cr_metrics.py", "L6 simulate/research"),
            )
        },
        "migration_mapping": [
            {"from": "scripts/crv1_run.py (legacy manifest/run_model)", "to": "scripts/crv1_run.py registry-bound run_condition + arspectwin.simulate.cr_model_registry", "status": "done"},
            {"from": "scripts/run_crv11_allfg_convergence.py private solver/metrics", "to": "scripts/run_crv12_convergence.py + arspectwin.kinetics.atomic_dataset_solver + arspectwin.simulate.cr_metrics", "status": "done"},
            {"from": "scripts/run_crv12_release.py private _solve_cond_robust / _canonical_hash / KEY_LINES imports", "to": "core registry/metrics/observables + scripts.akd_common shared helpers only", "status": "done"},
            {"from": "historical CRV/AKD scripts and reports", "to": "kept in place for Git history and replay; classified in scripts mapping; no bulk move/delete", "status": "retained"},
        ],
        "duplicate_capability_notes": [
            "CR steady-state/quasineutral solving now has one core path in arspectwin.kinetics.atomic_dataset_solver; historical scripts remain frozen research records and are not imported by active entries.",
            "Line radiance and key-line identity live in arspectwin.spectra.lines / cr_observables; model/evidence/condition identity lives in arspectwin.simulate.cr_model_registry.",
        ],
    }
    return inventory


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(TRACKED_OUT))
    args = parser.parse_args()
    inventory = build_inventory()
    out_path = Path(args.out)
    out_path.write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({
        "out": str(out_path),
        "tracked_files": inventory["tracked_file_count"],
        "scripts": inventory["script_count"],
        "classification": inventory["script_classification_counts"],
        "stack": inventory["stack"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
