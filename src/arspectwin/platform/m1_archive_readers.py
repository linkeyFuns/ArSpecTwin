"""Saved metadata/JSON adapters for archives; no NPZ decoding or numerical replay."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from arspectwin.infer.m1_native_recovery_bridge import INPUTS, inspect_recovery_bridge
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.infer.m1_observation_task import TARGET_NAMES, TARGET_UNITS
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import DOWNLOADS as LEARNING_DOWNLOADS
from arspectwin.platform.m1_recovery_browser import DOWNLOADS as RECOVERY_DOWNLOADS
from arspectwin.platform.m1_session_archive import Candidate, file_under, safe_path
from arspectwin.simulate.m1_instrument_job import inspect_instrument_job


def tree_bindings(root: Path) -> list[dict[str, Any]]:
    rows = []
    for path in sorted(root.rglob("*")):
        safe_path(path)
        if path.is_file():
            rows.append(pin(path))
        if len(rows) > 512:
            raise ValueError("archived source file limit exceeded")
    return rows


def manifest_sources(root: Path, relative: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    path = file_under(root, relative)
    value = read_json(path)
    sources = list(value.get("source_bindings", []))
    check_sources(sources)
    for name, expected in value.get("output_hashes", {}).items():
        output = file_under(path.parent, name)
        if pin(output)["sha256"] != expected:
            raise ValueError("archived output manifest hash mismatch")
        sources.append(pin(output))
    return value, [*sources, pin(path)]


def run_state(root: Path) -> dict[str, Any]:
    state = read_json(root / "run.state.json")
    if state.get("run_id") != root.name:
        raise ValueError("archived run ID mismatch")
    if "content_sha256" in state and state["content_sha256"] != digest(
        {k: v for k, v in state.items() if k != "content_sha256"}
    ):
        raise ValueError("archived run state hash mismatch")
    if state["status"].startswith("queued") or state["status"] in {
        "preparing",
        "running",
        "pairing",
        "prepared",
    }:
        raise ValueError("incomplete archived run is retained but never resumed")
    if "output_hashes" in state:
        actual = {
            p.relative_to(root).as_posix(): pin(p)["sha256"]
            for p in root.rglob("*")
            if p.is_file() and p != root / "run.state.json"
        }
        if state["output_hashes"] != actual:
            raise ValueError("archived run output inventory hash mismatch")
    return state


def empty(state: dict[str, Any]) -> dict[str, Any]:
    return dict(
        state=state, source_jobs=[], observations=[], parameters=[], curves=[], downloads={}
    )


def read_simulation(root: Path) -> dict[str, Any]:
    state = inspect_instrument_job(root)
    if state["status"] not in {"completed", "failed"}:
        raise ValueError("incomplete simulation is retained but never resumed")
    value = empty(state)
    inputs = read_json(root / "job.inputs.manifest.json")
    sources = list(inputs["source_bindings"])
    value["source_jobs"] = [str(root)]
    value["downloads"] = {"job.state.json": "job.state.json"}
    if state["status"] == "completed":
        manifest = read_json(root / "outputs/m1-operating-sweep.manifest.json")
        if (
            pin(root / "outputs/m1-operating-sweep.manifest.json")["sha256"]
            != state["result"]["manifest_sha256"]
        ):
            raise ValueError("simulation summary hash mismatch")
        value["instrument_profile"] = manifest["instrument_profile"]
        value["observations"] = [
            dict(r, observation_id=state["job_id"] + ":" + str(r["sample_index"]))
            for r in manifest["sample_records"]
        ]
        allowed = (
            "m1-operating-sweep.manifest.json",
            "m1-operating-sweep.npz",
            "scenario-summary.csv",
            "operating-detail.png",
            "operating-overview.png",
            "m1-operating-sweep.zh.md",
            "m1-operating-sweep.en.md",
        )
        value["downloads"].update(
            {n: "outputs/" + n for n in allowed if (root / "outputs" / n).is_file()}
        )
    value["source_bindings"] = merge_sources([*sources, *tree_bindings(root)])
    return value


def read_learning(root: Path, is_run: bool) -> dict[str, Any]:
    state = run_state(root) if is_run else read_json(root / "bridge.state.json")
    bridge = root / "bridge" if is_run else root
    value = empty(state)
    sources = tree_bindings(root)
    manifest_path = bridge / "bridge.manifest.json"
    if not manifest_path.exists():
        if not state["status"].startswith("failed"):
            raise ValueError("saved learning manifest required")
    else:
        if is_run and pin(manifest_path)["sha256"] != state.get("bridge_manifest_sha256"):
            raise ValueError("saved learning run/manifest hash mismatch")
        manifest, bound = manifest_sources(
            root, "bridge/bridge.manifest.json" if is_run else "bridge.manifest.json"
        )
        sources.extend(bound)
        inputs = read_json(bridge / "bridge.inputs.json")
        value["source_jobs"] = inputs["source_jobs"]
        value["observations"] = read_json(bridge / "observation-index.json")["records"]
        predictions = read_json(bridge / "predictions.json")["records"]
        value["parameters"] = [
            dict(
                p,
                observation_id=r["observation_id"],
                method_id=r["model_id"],
                method_kind="learning",
                status=r["status"],
                warnings=r["warnings"],
                error_message=r["error"],
                is_fixed=False,
            )
            for r in predictions
            for p in r["parameters"]
        ]
        value["saved_learning_status"] = manifest["status"]
        value["downloads"] = {
            n: ("bridge/" if is_run else "") + n
            for n in LEARNING_DOWNLOADS
            if (bridge / n).is_file()
        }
    value["source_bindings"] = merge_sources(sources)
    return value


def read_recovery(root: Path, is_run: bool) -> dict[str, Any]:
    state = run_state(root) if is_run else read_json(root / "job.state.json")
    recovery = root / "recovery" if is_run else root
    value = empty(state)
    sources = tree_bindings(root)
    value["downloads"] = (
        {"recovery-state.json": ("recovery/" if is_run else "") + "job.state.json"}
        if (recovery / "job.state.json").is_file()
        else {}
    )
    if is_run:
        value["downloads"]["run.state.json"] = "run.state.json"
    if (recovery / INPUTS).exists():
        inputs = read_json(recovery / INPUTS)
        sources.extend(inputs["source_bindings"])
        value["source_jobs"] = [inputs["source_job_directory"]]
        value["observations"] = [
            dict(r, observation_id=r["learning_observation_id"]) for r in inputs["identity_records"]
        ]
    else:
        inputs = {}
    if not state["status"].startswith("failed"):
        result = inspect_recovery_bridge(recovery)
        if not result["status"].startswith("completed"):
            raise ValueError("incomplete recovery is retained but never resumed")
        value["physical_state"] = result
        manifest = read_json(recovery / "task/observation-recovery.manifest.json")
        identities = {
            r["packet_observation_id"]: r["learning_observation_id"]
            for r in inputs["identity_records"]
        }
        value["parameters"] = [
            dict(
                observation_id=identities[r["observation_id"]],
                method_id=r["arm"],
                method_kind="physical",
                name=name,
                unit_SI=unit,
                value_SI=None if r["estimated_physical"] is None else r["estimated_physical"][i],
                is_fixed=r["arm"] == "fixed_shapes" and i >= 4,
                status=r["status"],
                warnings=[],
                best_on_boundary=r["best_on_boundary"],
                inconsistent_solutions=r["inconsistent_solutions"],
                error_message=r["error_message"],
            )
            for r in manifest["sample_records"]
            for i, (name, unit) in enumerate(zip(TARGET_NAMES, TARGET_UNITS, strict=True))
        ]
        if is_run and (root / "native-view.json").is_file():
            saved = read_json(root / "native-view.json")
            value["observations"] = [
                dict(r, observation_id=r["learning_observation_id"]) for r in saved["observations"]
            ]
            value["curves"] = [
                dict(r, fit_wavelength_bounds_m=saved["fit_wavelength_bounds_m"])
                for r in saved["curves"]
            ]
        if is_run and (root / "pairing/pairing.manifest.json").is_file():
            _, bound = manifest_sources(root, "pairing/pairing.manifest.json")
            sources.extend(bound)
            value["parameters"] = read_json(root / "pairing/paired-parameters.json")["records"]
        downloads = (
            RECOVERY_DOWNLOADS
            if is_run
            else {
                k: v.removeprefix("recovery/")
                for k, v in RECOVERY_DOWNLOADS.items()
                if v.startswith("recovery/")
            }
        )
        value["downloads"].update({n: p for n, p in downloads.items() if (root / p).is_file()})
    value["source_bindings"] = merge_sources(sources)
    return value


def read_saved_candidate(candidate: Candidate) -> dict[str, Any]:
    root = safe_path(candidate.directory)
    if not root.is_dir():
        raise ValueError("saved archive source directory missing")
    if candidate.kind == "simulation":
        return read_simulation(root)
    if candidate.kind in {"learning", "learning_run"}:
        return read_learning(root, candidate.kind.endswith("_run"))
    if candidate.kind in {"recovery", "recovery_run"}:
        return read_recovery(root, candidate.kind.endswith("_run"))
    if candidate.kind == "session":
        state = read_json(root / "platform.state.json")
        if state["status"] not in {"stopped", "failed_startup", "failed"}:
            raise ValueError("active/incomplete session retained without resuming")
        value = empty(state)
        sources = tree_bindings(root)
        if (root / "platform.inputs.json").is_file():
            sources.extend(read_json(root / "platform.inputs.json")["source_bindings"])
        value["source_bindings"] = merge_sources(sources)
        value["downloads"] = {
            n: n for n in ("platform.state.json", "platform.inputs.json") if (root / n).is_file()
        }
        return value
    raise ValueError("supported saved archive candidate required")
