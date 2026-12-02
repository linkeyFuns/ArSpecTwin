"""Bounded new CPU spectra plus truth-free task preparation, never fitting.

The original shared-design runner retains its numerical and failure semantics.
This admission layer freezes the design, cross-batch group check, requests and
budget before any evaluation. Completed preparation is not completed analysis.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.atomic_io import replace_with_retry
from arspectwin.datasets import m1_instrument as native
from arspectwin.infer import m1_native_dataset_packets as adapter
from arspectwin.infer import m1_observation_inputs as packets
from arspectwin.infer import m1_observation_task as tasks
from arspectwin.infer.m1_observation_comparison import common_protocol
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_shared_design as shared
from arspectwin.simulate.m1_simulation_job import _canonical, _now

PLAN = "batch.plan.json"
STATE = "batch.state.json"
CLAIM = "batch.runner.claim.json"
QUEUE = "task-input-queue.manifest.json"
METHOD = "predeclared_CPU_batch_and_truth_free_task_preparation_without_fitting"
RESOURCE_FIELDS = ("instrument_config", "atomic_snapshot", "line_selection", "preview_config")


class RequestPreset(StrictModel):
    profile_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$")
    request_preset: Path


class PredeclaredBatchConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    batch_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,55}$")
    shared_design_config: Path
    prior_shared_design_directories: tuple[Path, ...] = Field(min_length=1)
    analysis_split: Literal["validation"]
    maximum_case_evaluations: int = Field(ge=0)
    maximum_coarse_fine_propagations: int = Field(ge=0)
    maximum_noise_draws: int = Field(ge=0)
    maximum_optimizer_attempts: Literal[0]
    request_presets: tuple[RequestPreset, ...] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def unique_presets(self) -> PredeclaredBatchConfig:
        if len({r.profile_id for r in self.request_presets}) != len(self.request_presets):
            raise ValueError("unique request profiles required")
        return self


def binding(path: str | Path, role: str) -> dict[str, Any]:
    resolved = Path(path).resolve()
    return dict(path=str(resolved), sha256=file_sha256(resolved), role=role)


def _read(path: Path) -> dict[str, Any]:
    value: Any = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError("batch JSON must be a mapping")
    return value


def _write(path: Path, value: Any) -> None:
    path.write_bytes(_canonical(value) + b"\n")


def compare_prior_designs(new: dict[str, Any], previous: list[dict[str, Any]]) -> dict[str, Any]:
    """Exact-context/group exclusion; no independence or generalization claim."""
    current = new["joint_design"]
    groups: dict[str, str] = {}
    references = [r for r in new["case_design"] if r["case_id"] == "reference"]
    if len(references) != 1 or references[0]["split"] != "train":
        raise ValueError("one separate train reference required")
    reference = references[0]["source_physical_group"]
    for old in previous:
        if old["source_context_id"] != new["source_context_id"]:
            raise ValueError("cross-batch physical context mismatch")
        for key in ("parameter_order", "parameter_units"):
            if old["joint_design"][key] != current[key]:
                raise ValueError("cross-batch parameter contract mismatch")
        for key in ("parameter_ranges", "design_method", "grid_relative_tolerance"):
            if old["joint_design"]["config"][key] != current["config"][key]:
                raise ValueError("cross-batch assumption/numerical domain mismatch")

        def inventory(plan: dict[str, Any]) -> dict[str, Any]:
            return {p["profile_id"]: p["instrument"] for p in plan["profiles"]}

        if inventory(old) != inventory(new):
            raise ValueError("cross-batch native instrument inventory mismatch")
        for row in old["case_design"]:
            group, split = row["source_physical_group"], row["split"]
            if group in groups and groups[group] != split:
                raise ValueError("prior physical group crosses partitions")
            groups[group] = split
    new_groups = {r["source_physical_group"] for r in new["case_design"]}
    if len(new_groups) != len(new["case_design"]):
        raise ValueError("new design has repeated physical groups")
    if new_groups & groups.keys() != {reference} or groups.get(reference) != "train":
        raise ValueError("new design overlap must be only the fixed train reference")
    return dict(
        prior_group_count=len(groups),
        new_unique_group_count=len(new_groups - groups.keys()),
        union_group_count=len(new_groups | groups.keys()),
        shared_reference_group=reference,
        comparison="exact physical identity, not IID independence",
    )


def plan_batch(config_path: str | Path, directory: str | Path) -> dict[str, Any]:
    """Read-only preflight; selects validation cases before seeing CPU outcomes."""
    path = Path(config_path).resolve()
    destination = Path(directory).absolute()
    if any(p.is_symlink() for p in (destination, *destination.parents)):
        raise ValueError("batch destination must not traverse symbolic links")
    root = destination.resolve()
    config = PredeclaredBatchConfig.model_validate(yaml.safe_load(path.read_bytes()))
    shared_path = (path.parent / config.shared_design_config).resolve()
    design, _ = shared._assemble(shared_path, root / "simulation")
    if design["joint_design"]["config"]["noisy_replicates"] != 1:
        raise ValueError("this preparation capability requires one noisy replicate")
    sources = [
        binding(path, "batch_config"),
        binding(Path(__file__), "batch_implementation"),
        binding(Path(adapter.__file__), "adapter_implementation"),
    ]
    sources.extend(design["source_bindings"])
    repository = Path(__file__).resolve().parents[3]
    for name in (
        "workflows/run_simulation_batch.py",
        "tests/test_m1_native_dataset_packets.py",
        "tests/test_m1_predeclared_batch.py",
    ):
        sources.append(binding(repository / name, name.replace("/", "_")))
    previous = []
    old_roots = []
    for i, prior in enumerate(config.prior_shared_design_directories):
        old_root = (path.parent / prior).resolve()
        old_roots.append(old_root)
        if not shared.inspect_shared_design(old_root)["status"].startswith("completed"):
            raise ValueError("completed prior design required")
        old = _read(old_root / shared.MANIFEST)
        packets.check_sources(old["source_bindings"])
        previous.append(old)
        sources.extend(
            [
                binding(old_root / shared.MANIFEST, f"prior_manifest_{i}"),
                binding(old_root / shared.STATE, f"prior_state_{i}"),
            ]
        )
    cross_batch = compare_prior_designs(design, previous)
    if any(
        design["joint_design"]["config"]["design_seed"]
        == p["joint_design"]["config"]["design_seed"]
        for p in previous
    ):
        raise ValueError("new design seed must differ from declared prior designs")
    old_noise_seeds = {p["noise_seed"] for old in previous for p in old["profiles"]}
    if any(p["noise_seed"] in old_noise_seeds for p in design["profiles"]):
        raise ValueError("new domain-separated noise seeds overlap prior designs")
    profiles = {p["profile_id"]: p for p in design["profiles"]}
    if set(profiles) != {p.profile_id for p in config.request_presets}:
        raise ValueError("one request preset required per native profile")
    requests = {}
    for preset in config.request_presets:
        preset_path = (path.parent / preset.request_preset).resolve()
        raw = yaml.safe_load(preset_path.read_bytes())
        for field in (*RESOURCE_FIELDS, "observation_directory"):
            raw[field] = str((preset_path.parent / raw[field]).resolve())
        request = tasks.ObservationTaskRequest.model_validate(raw).model_dump(mode="json")
        if (
            file_sha256(request["instrument_config"])
            != profiles[preset.profile_id]["instrument"]["instrument_config_sha256"]
        ):
            raise ValueError("request instrument differs from simulation profile")
        requests[preset.profile_id] = request
        sources.append(binding(preset_path, "request_preset_" + preset.profile_id))
        for field in RESOURCE_FIELDS:
            sources.append(binding(request[field], f"request_{preset.profile_id}_{field}"))
    protocol = common_protocol(list(requests.values()))
    selections = [
        dict(
            profile_id=profile,
            case_id=case["case_id"],
            source_physical_group=case["source_physical_group"],
            split=case["split"],
            request=requests[profile],
        )
        for case in design["case_design"]
        if case["split"] == config.analysis_split
        for profile in profiles
    ]
    case_count = design["planned_case_count"]
    budget = dict(
        case_evaluations=case_count,
        coarse_fine_propagations=2 * case_count,
        noise_draws=design["planned_sample_count"] - case_count,
        optimizer_attempts=0,
        prepared_task_slots=len(selections),
        future_fit_arm_slots=len(selections) * len(protocol["fit_arms"]),
        future_optimizer_attempt_ceiling=len(selections)
        * len(protocol["fit_arms"])
        * len(protocol["initial_bound_fractions"]),
    )
    for key in (
        "case_evaluations",
        "coarse_fine_propagations",
        "noise_draws",
        "optimizer_attempts",
    ):
        if budget[key] > getattr(config, "maximum_" + key):
            raise ValueError("declared execution budget exceeded: " + key)
    if not selections:
        raise ValueError("predeclared validation tasks required")
    protected = old_roots + [Path(design["joint_design"]["config"]["source_demo_directory"])]
    if any(root == p or root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
        raise ValueError("batch destination overlaps frozen simulation inputs")
    if any(Path(b["path"]).is_relative_to(root) for b in sources):
        raise ValueError("batch destination contains an input source")
    packets.check_sources(sources)
    return dict(
        schema_version="1.0.0",
        method=METHOD,
        batch_id=config.batch_id,
        directory=str(root),
        shared_config_path=str(shared_path),
        expected_shared_manifest_sha256=native._digest(design),
        shared_design=design,
        source_bindings=sources,
        cross_batch=cross_batch,
        budget=budget,
        selections=selections,
        protocol=protocol,
        selection_policy=(
            "all frozen validation cases, one shot_read row per profile; no outcome filtering"
        ),
        evaluation_ready=False,
        model_training_performed=False,
    )


def _checkpoint(root: Path, state: dict[str, Any], status: str) -> None:
    state["status"] = status
    state["history"].append(dict(status=status, timestamp_utc=_now()))
    state["content_sha256"] = native._digest(
        {k: v for k, v in state.items() if k != "content_sha256"}
    )
    temporary = root / "batch.state.pending.json"
    _write(temporary, state)
    replace_with_retry(temporary, root / STATE)


def prepare_batch(config_path: str | Path, directory: str | Path) -> Path:
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite batch")
    plan = plan_batch(config_path, directory)
    root.mkdir(parents=True, exist_ok=False)
    _write(root / PLAN, plan)
    state: dict[str, Any] = dict(
        schema_version="1.0.0",
        method=METHOD,
        directory=str(root),
        plan_sha256=file_sha256(root / PLAN),
        history=[],
        result=None,
        error=None,
    )
    _checkpoint(root, state, "preparing")
    try:
        shared.prepare_shared_design(plan["shared_config_path"], root / "simulation")
        saved = _read(root / "simulation" / shared.MANIFEST)
        if native._digest(saved) != plan["expected_shared_manifest_sha256"]:
            raise ValueError("prepared shared design differs from admitted design")
        _checkpoint(root, state, "prepared")
    except Exception as exc:
        state["error"] = dict(type=type(exc).__name__, message=str(exc))
        _checkpoint(root, state, "failed")
        raise
    return root


def inspect_batch(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = _read(root / STATE)
    if (
        state["method"] != METHOD
        or state["directory"] != str(root)
        or state["content_sha256"]
        != native._digest({k: v for k, v in state.items() if k != "content_sha256"})
        or file_sha256(root / PLAN) != state["plan_sha256"]
    ):
        raise ValueError("batch state/plan identity or checksum mismatch")
    plan = _read(root / PLAN)
    packets.check_sources(plan["source_bindings"])
    if state.get("output_hashes") is not None:
        for relative, digest in state["output_hashes"].items():
            if file_sha256(adapter._safe_file(root, relative)) != digest:
                raise ValueError("batch preparation artifact hash mismatch")
    return state


def draw_native_overview(simulation: Path, destination: Path) -> None:
    """Saved native noise-off counts/exposure, not radiance or spectral density."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    manifest = _read(simulation / "dataset" / native.MANIFEST)
    design = _read(simulation / shared.MANIFEST)
    splits = {r["case_id"]: r["split"] for r in design["case_design"]}
    order = [r["case_id"] for r in design["case_design"]]
    fig, axes = plt.subplots(
        len(manifest["domains"]), 2, figsize=(12, 9), squeeze=False, layout="constrained"
    )
    colors = {
        case: ("#303030" if case == "reference" else plt.get_cmap("tab10")(i - 1))
        for i, case in enumerate(order)
    }
    for i, domain in enumerate(manifest["domains"]):
        path = adapter._safe_file(simulation / "dataset", domain["array_file"])
        if file_sha256(path) != manifest["output_hashes"][domain["array_file"]]:
            raise ValueError("plot source hash mismatch")
        with np.load(path, allow_pickle=False) as data:
            x = data["pixel_centers_m"] * 1e9
            spectra = data["spectra_counts"]
            exposure = data["exposure_s"]
        rows = [
            r
            for r in manifest["sample_records"]
            if r["profile_id"] == domain["profile_id"] and r["noise_mode"] == "off"
        ]
        for row in rows:
            position = row["domain_row_index"]
            rate = spectra[position] / exposure[position]
            for ax in axes[i]:
                ax.plot(
                    x,
                    rate,
                    color=colors[row["case_id"]],
                    lw=0.9,
                    linestyle="--" if row["case_id"] == "reference" else "-",
                    label=f"{row['case_id']} ({splits[row['case_id']]}; {row['status']})",
                )
        for j, ax in enumerate(axes[i]):
            ax.set_xlim((650, 950) if j == 0 else (749.5, 752.5))
            ax.set_title(domain["profile_id"] + (" | full window" if j == 0 else " | line detail"))
            ax.set_xlabel("Air wavelength (nm)")
            ax.set_ylabel("Native-pixel count rate (count/s)")
            ax.ticklabel_format(axis="y", style="sci", scilimits=(0, 0))
            ax.grid(alpha=0.2)
        axes[i, 0].legend(fontsize=7, loc="upper right")
    fig.suptitle(
        "New CPU spectra | four frozen joint conditions + separate reference\n"
        "Noise off; native grids; no interpolation or fitting",
        fontsize=12,
    )
    fig.savefig(destination, dpi=180)
    plt.close(fig)


def run_batch(
    directory: str | Path,
    *,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Run once: CPU generation, saved-data export, task submission. No fit calls."""
    root = Path(directory).resolve()
    state = inspect_batch(root)
    if state["status"] != "prepared":
        raise ValueError("only a prepared batch can run once")
    plan = _read(root / PLAN)
    with (root / CLAIM).open("xb") as stream:
        stream.write(_canonical(dict(pid=os.getpid(), timestamp_utc=_now())) + b"\n")
    _checkpoint(root, state, "running_simulation")
    queue_rows = []
    try:
        simulation = root / "simulation"
        result = shared.run_shared_design(simulation, progress=progress)
        for source_key, budget_key in (
            ("completed_job_case_evaluation_count", "case_evaluations"),
            ("completed_job_noise_draw_count", "noise_draws"),
        ):
            count = result["result"][source_key]
            if type(count) is not int or not 0 <= count <= plan["budget"][budget_key]:
                raise ValueError("reported CPU work exceeds admitted budget or has invalid type")
        _checkpoint(root, state, "preparing_tasks")
        for selection in plan["selections"]:
            case, profile = selection["case_id"], selection["profile_id"]
            identifier = case + "-" + profile
            task_root = root / "tasks" / identifier
            record = dict(
                profile_id=profile,
                case_id=case,
                source_physical_group=selection["source_physical_group"],
                split=selection["split"],
                task_directory=str(task_root),
                status="preparation_failed",
                error=None,
            )
            try:
                packet_root = adapter.export_native_observation(
                    simulation / "dataset",
                    simulation / shared.PARTITIONS,
                    root / "packets" / identifier,
                    packet_id=plan["batch_id"] + "-" + identifier,
                    profile_id=profile,
                    case_id=case,
                    expected_group=selection["source_physical_group"],
                    expected_split=selection["split"],
                    additional_bindings=[binding(root / PLAN, "predeclared_batch_plan")],
                )
                request = dict(
                    selection["request"],
                    task_id=plan["batch_id"] + "-" + identifier,
                    observation_directory=str(packet_root),
                )
                control = root / "requests" / (identifier + ".json")
                control.parent.mkdir(exist_ok=True)
                _write(control, request)
                tasks.submit_observation_task(control, task_root)
                task_state = tasks.inspect_observation_task(task_root)
                record.update(
                    status=task_state["status"],
                    prepared_state_snapshot=task_state,
                    task_input_manifest_sha256=file_sha256(task_root / tasks.SPEC),
                    request_path=str(control),
                    packet_directory=str(packet_root),
                )
                if progress:
                    progress("prepared task: " + identifier + "; optimizer executions: 0")
            except Exception as exc:
                record["error"] = dict(type=type(exc).__name__, message=str(exc))
                if progress:
                    progress(
                        "task preparation failed (slot retained): " + identifier + "; " + str(exc)
                    )
            queue_rows.append(record)
        queue = dict(
            schema_version="1.0.0",
            method=METHOD,
            batch_id=plan["batch_id"],
            plan_sha256=file_sha256(root / PLAN),
            records=queue_rows,
            queue_kind="prepared_inputs_not_completed_analysis",
            optimizer_execution_count=0,
            new_fit_count=0,
            selection_policy=plan["selection_policy"],
        )
        _write(root / QUEUE, queue)
        draw_native_overview(simulation, root / "native-case-overview.png")
        packets.check_sources(plan["source_bindings"])
        state["result"] = dict(
            simulation=result["result"],
            simulation_status=result["status"],
            prepared_task_count=sum(r["status"] == "submitted" for r in queue_rows),
            failed_preparation_count=sum(r["status"] == "preparation_failed" for r in queue_rows),
            optimizer_execution_count=0,
            new_fit_count=0,
            cross_batch=plan["cross_batch"],
        )
        # Task outputs are intentionally mutable in the next fitting step. The
        # immutable queue retains submission snapshots; each task has its own validator.
        state["output_hashes"] = {
            p.relative_to(root).as_posix(): file_sha256(p)
            for p in sorted(root.rglob("*"))
            if p.is_file()
            and not p.is_relative_to(root / "tasks")
            and p.name not in {STATE, "batch.state.pending.json"}
        }
        failed = result["status"] != "completed" or any(
            r["status"] != "submitted" for r in queue_rows
        )
        _checkpoint(root, state, "completed_with_failures" if failed else "completed")
    except Exception as exc:
        state["error"] = dict(type=type(exc).__name__, message=str(exc))
        if not (root / QUEUE).exists():
            remaining = plan["selections"][len(queue_rows) :]
            queue_rows.extend(
                dict(
                    profile_id=s["profile_id"],
                    case_id=s["case_id"],
                    source_physical_group=s["source_physical_group"],
                    split=s["split"],
                    status="not_prepared_due_to_batch_failure",
                    error=state["error"],
                )
                for s in remaining
            )
            _write(
                root / QUEUE,
                dict(queue_kind="failed_preparation_slots_preserved", records=queue_rows),
            )
        _checkpoint(root, state, "failed")
        raise
    return state
