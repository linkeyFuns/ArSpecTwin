"""Generate a new explicit history registry without modifying live registrations."""

import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_retrieval_history import ROOT, HistoryConfig, HistoryEntry
from arspectwin.platform.m2_retrieval_jobs import verified_retrieval


def build_registry(
    output: Path,
    entries: Sequence[tuple[str, Path, str]],
    *,
    workspace: Path = ROOT,
) -> dict[str, Any]:
    """Write a new configs/*.json after verification; never execute a retrieval.

    Inputs are explicit directories, not a recursive scan. Existing outputs are
    always refused. If a post-write source check fails, retain the output for
    inspection and do not report success; the consumer retains its own checks.
    """
    no_links(output.absolute())
    root, target = workspace.resolve(), output.resolve()
    if target.exists():
        raise FileExistsError("new registry required; no overwrite")
    if (
        not target.is_relative_to(root / "configs")
        or target.suffix != ".json"
        or not target.parent.is_dir()
    ):
        raise ValueError("new JSON inside an existing project configs directory required")
    if len({row[0] for row in entries}) != len(entries):
        raise ValueError("unique registered history IDs required")
    registered = []
    sources = []
    for result_id, directory, label in entries:
        no_links(directory.absolute())
        source = directory.resolve()
        if not source.is_relative_to(root / "reports"):
            raise ValueError("history directory must stay in project reports")
        manifest = verified_retrieval(source)
        registered.append(
            HistoryEntry(
                result_id=result_id,
                label=label,
                directory=Path(os.path.relpath(source, target.parent)),
                content_sha256=manifest["content_sha256"],
            )
        )
        sources += [*manifest["source_bindings"], *(pin(p) for p in source.iterdir())]
    config = HistoryConfig(schema_version="1.0.0", entries=tuple(registered))
    records = merge_sources(sources)
    parallel_check(records)
    with target.open("xb") as stream:
        stream.write(canonical(config.model_dump(mode="json")) + b"\n")
    parallel_check(records)
    return dict(
        output=str(target),
        output_sha256=pin(target)["sha256"],
        registered_results=len(registered),
        source_records=len(records),
        scientific_execution_requested=False,
    )
