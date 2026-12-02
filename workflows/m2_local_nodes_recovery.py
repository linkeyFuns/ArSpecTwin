"""Scoped recovery of the preserved two-node failure, never a completed parent."""

from pathlib import Path
from typing import Any

from arspectwin.kinetics.temperature_rate_bundle import PairedRate
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m2_parallel_runtime import parallel_check
from workflows.build_m2_ngfsrdw_comparison import _rows


def load_recovery(
    checkpoint: Path, workflow: Path, request: dict[str, Any]
) -> tuple[dict[tuple[float, str, str], PairedRate], list[dict[str, Any]], list[dict[str, Any]]]:
    no_links(checkpoint.absolute())
    cp = read_json(checkpoint / "checkpoint.json")
    failed = Path(cp["failed_directory"])
    no_links(failed.absolute())
    expected = {
        "local-nodes.manifest.json",
        "rates.json",
        "rate-diagnostics.csv",
        "request.snapshot.json",
    }
    protected = {Path(p["path"]).resolve(): p["sha256"] for p in cp["protected_files"]}
    if set(protected) != {failed.resolve() / name for name in expected}:
        raise ValueError("exact preserved four-file failure checkpoint required")
    sources: list[dict[str, Any]] = [pin(checkpoint / "checkpoint.json")]
    for path, sha in protected.items():
        no_links(path)
        record = pin(path)
        if record["sha256"] != sha:
            raise ValueError("recovery file hash mismatch")
        sources.append(record)
    manifest = read_json(failed / "local-nodes.manifest.json")
    if (
        cp["status"] != "failed_run_preserved_quota_stop"
        or manifest["status"] != "failed"
        or manifest["error"]["type"] != "FileExistsError"
        or [
            manifest[k]
            for k in ("new_rate_averages", "population_solves", "full_spectrum_forwards")
        ]
        != [160, 2, 2]
    ):
        raise ValueError("scoped failed-run identity required; not a completed artifact")
    saved_request = read_json(failed / "request.snapshot.json")
    if any(saved_request[k] != value for k, value in request.items()):
        raise ValueError("recovery request mismatch")
    # Only the failed orchestration file may differ; its exact old bytes are retained.
    snapshot = pin(checkpoint / "build_m2_local_nodes.snapshot.py")
    old = [
        r for r in manifest["source_bindings"] if Path(r["path"]).resolve() == workflow.resolve()
    ]
    if (
        len(old) != 1
        or old[0]["sha256"] != snapshot["sha256"]
        or cp["source_snapshot_sha256"] != snapshot["sha256"]
    ):
        raise ValueError("failed workflow snapshot mismatch")
    sources.extend(r for r in manifest["source_bindings"] if r not in old)
    sources.append(snapshot)
    sources = merge_sources(sources)
    parallel_check(sources)
    rows = [PairedRate.model_validate(r) for r in read_json(failed / "rates.json")["rate_records"]]
    lookup: dict[tuple[float, str, str], PairedRate] = {
        (r.electron_temperature_eV, r.onset_policy, r.process_id): r for r in rows
    }
    if (
        len(rows) != 188
        or len(lookup) != 188
        or any(sum(r.electron_temperature_eV == te for r in rows) != 94 for te in (2.25, 2.75))
    ):
        raise ValueError("188 unique paired rates at the two exact nodes required")
    diagnostics: list[dict[str, Any]] = [dict(r) for r in _rows(failed / "rate-diagnostics.csv")]
    keys = {(float(d["temperature_eV"]), d["onset_policy"], d["process_id"]) for d in diagnostics}
    required = {k for k, r in lookup.items() if k[0] == 2.25 and r.origin == "direct_average"}
    if len(diagnostics) != 80 or len(keys) != 80 or keys != required:
        raise ValueError("complete first-node integration diagnostics required")
    for d in diagnostics:
        key = (float(d["temperature_eV"]), d["onset_policy"], d["process_id"])
        r = lookup[key]
        if d["family"] != r.family or float(d["rate_coefficient_m3_s"]) != r.excitation_m3_s:
            raise ValueError("diagnostic coefficient identity mismatch")
    return lookup, diagnostics, sources
