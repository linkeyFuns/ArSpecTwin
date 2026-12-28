"""Read-only discovery across the workbench's existing run stores."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from arspectwin.common.filesystem import reject_linked_path
from arspectwin.schemas import StrictModel
from backend.cr_research_archive import CrResearchArchiveService
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.runs import RUN_ID_PATTERN
from backend.virtual_sweep import SWEEP_ARTIFACT_PATH, SWEEP_ARTIFACTS

_LEGACY_BROADBAND_ARTIFACTS: tuple[str, ...] = (
    "broadband-ar-i.manifest.json",
    "broadband-ar-i.npz",
    "pixel-spectrum.csv",
    "line-ledger.csv",
    "instrument-config.yaml",
    "request.json",
)

RunKind = Literal["source", "observation", "analysis", "broadband", "sweep", "cr_research"]
ExecutionStatus = Literal["completed", "failed", "blocked"]
INDEX_LIMIT = 50


class WorkbenchRunSummary(StrictModel):
    run_id: str
    kind: RunKind
    archived_at: datetime
    artifacts: dict[str, str]
    task_id: str | None = None
    parent_run_id: str | None = None
    execution_status: ExecutionStatus | None = None
    manifest_url: str | None = None


class WorkbenchRunIndex(StrictModel):
    runs: tuple[WorkbenchRunSummary, ...]
    limit: int = INDEX_LIMIT
    unavailable_stores: tuple[str, ...] = ()


@dataclass(frozen=True)
class RunStoreView:
    kind: Literal["observation", "analysis", "broadband", "sweep", "cr_research"]
    root: Path
    artifact: Callable[[str, str], Path]


_PREFIX = {
    "observation": "/api/scene-lab/virtual/runs",
    "analysis": "/api/diagnostics/runs",
    "broadband": "/api/run/manifests/broadband",
    "sweep": SWEEP_ARTIFACT_PATH,
    "cr_research": "/api/scene-lab/virtual/coupled-cr/research/runs",
}


def index_workbench_runs(stores: tuple[RunStoreView, ...]) -> WorkbenchRunIndex:
    """List recent runs through the existing artifact guards and link allowlists."""
    runs = []
    unavailable = []
    for store in stores:
        try:
            reject_linked_path(store.root.parent)
            reject_linked_path(store.root)
            children = tuple(store.root.iterdir())
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            unavailable.append(store.kind)
            continue
        candidates = []
        for child in children:
            if not RUN_ID_PATTERN.fullmatch(child.name):
                continue
            try:
                reject_linked_path(child)
                if child.is_dir():
                    candidates.append((child.stat().st_mtime, child.name))
            except (OSError, ValueError):
                continue
        recent = 0
        for _, run_id in sorted(candidates, reverse=True):
            if recent == INDEX_LIMIT:
                break
            summary = _read_run(store, run_id)
            if summary is not None:
                runs.append(summary)
                recent += 1
    runs.sort(key=lambda run: (run.archived_at, run.run_id), reverse=True)
    return WorkbenchRunIndex(runs=tuple(runs[:INDEX_LIMIT]), unavailable_stores=tuple(unavailable))


def _read_run(store: RunStoreView, run_id: str) -> WorkbenchRunSummary | None:
    manifest_name = "broadband-ar-i.manifest.json" if store.kind == "broadband" else "manifest.json"
    try:
        path = store.artifact(run_id, manifest_name)
        if store.kind == "cr_research":
            document, _ = CrResearchArchiveService(store.root).manifest_summary(run_id)
            timestamp = datetime.fromisoformat(document["archived_at"])
        else:
            document = json.loads(path.read_bytes())
            timestamp = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
        # The sweep store validates its run ID in the digest-bound definition.
        if not isinstance(document, dict) or (
            store.kind != "sweep" and document.get("run_id") != run_id
        ):
            return None
    except (
        KeyError, TypeError, OSError, ValueError, SimulatorInvalidRequestError,
        SimulatorNotFoundError, SimulatorUnavailableError,
    ):
        return None

    kind: RunKind = store.kind
    if store.kind == "broadband":
        artifacts = _LEGACY_BROADBAND_ARTIFACTS
    elif store.kind == "sweep":
        artifacts = SWEEP_ARTIFACTS
    elif store.kind == "analysis":
        artifacts = ("result.json", manifest_name)
    elif store.kind == "cr_research":
        artifacts = ("manifest.json", "request.json", "result.json")
    else:
        if document.get("run_mode") == "pure_physical_source":
            kind = "source"
        artifacts = ("result.json", manifest_name, "receipt.json", "request.json")
        inventory = document.get("artifacts", ())
        if isinstance(inventory, list) and any(
            isinstance(item, dict) and item.get("path") == "transient-spectra.npz"
            for item in inventory
        ):
            artifacts += ("transient-spectra.npz",)
    raw_task_id = document.get("task_id")
    task_id = raw_task_id if isinstance(raw_task_id, str) and raw_task_id else None
    raw_parent = document.get("parent_run_id")
    parent_run_id = raw_parent if isinstance(raw_parent, str) and raw_parent else None
    raw_status = document.get("execution_status")
    execution_status: ExecutionStatus | None = (
        raw_status if raw_status in ("completed", "failed", "blocked") else None
    )
    return WorkbenchRunSummary(
        run_id=run_id, kind=kind, archived_at=timestamp,
        artifacts={name: f"{_PREFIX[store.kind]}/{run_id}/artifacts/{name}" for name in artifacts},
        task_id=task_id,
        parent_run_id=parent_run_id,
        execution_status=execution_status,
        manifest_url=f"/api/run/manifests/{kind}/{run_id}",
    )
