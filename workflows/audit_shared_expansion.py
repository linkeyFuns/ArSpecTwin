"""Admit a larger non-repeating shared design before CPU; audit saved completion later."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from typing import Any

from arspectwin.atomic import file_sha256
from arspectwin.simulate import m1_shared_design as shared
from arspectwin.simulate.m1_simulation_job import _canonical, _read


def compare_designs(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Exact implemented source groups, not rounded SI values or within-batch case IDs."""
    a, b = old["joint_design"], new["joint_design"]
    if old["source_context_id"] != new["source_context_id"]:
        raise ValueError("expansion must preserve the frozen source context")
    for key in ("parameter_order", "parameter_units"):
        if a[key] != b[key]:
            raise ValueError("expansion target convention differs")
    for key in ("parameter_ranges", "design_method", "grid_relative_tolerance"):
        if a["config"][key] != b["config"][key]:
            raise ValueError("expansion must retain the declared domain and numerical QC")
    if b["config"]["sample_count"] <= a["config"]["sample_count"]:
        raise ValueError("expansion must increase independently designed conditions")
    profiles_old = {r["profile_id"]: r for r in old["profiles"]}
    profiles_new = {r["profile_id"]: r for r in new["profiles"]}
    if set(profiles_old) != set(profiles_new):
        raise ValueError("expansion profile inventory differs")
    for name, original in profiles_old.items():
        if original["instrument"] != profiles_new[name]["instrument"]:
            raise ValueError("expansion instrument convention differs")
        if original["noise_seed"] == profiles_new[name]["noise_seed"]:
            raise ValueError("expansion must not reuse the reference noise realization seed")
    groups_old = {r["source_physical_group"]: r for r in old["case_design"]}
    groups_new = {r["source_physical_group"]: r for r in new["case_design"]}
    if len(groups_old) != len(old["case_design"]) or len(groups_new) != len(new["case_design"]):
        raise ValueError("joint designs must contain distinct implemented physical groups")
    references = [
        next(r for r in plan["case_design"] if r["case_id"] == "reference") for plan in (old, new)
    ]
    if (
        references[0] != references[1]
        or references[0]["split"] != "train"
        or set(groups_old) & set(groups_new) != {references[0]["source_physical_group"]}
    ):
        raise ValueError("only an unchanged fixed train reference may overlap")
    union = dict(groups_old)
    for group, record in groups_new.items():
        if group in union and union[group]["split"] != record["split"]:
            raise ValueError("physical group crosses partitions between batches")
        union[group] = record
    return dict(
        old_plan_id=old["plan_id"],
        new_plan_id=new["plan_id"],
        new_joint_physical_group_count=len(groups_new) - 1,
        shared_group_count=1,
        combined_physical_group_count=len(union),
        combined_group_split_counts=dict(
            sorted(Counter(r["split"] for r in union.values()).items())
        ),
        new_group_split_counts=dict(
            sorted(Counter(r["split"] for r in groups_new.values()).items())
        ),
        old_planned_sample_count=old["planned_sample_count"],
        new_planned_sample_count=new["planned_sample_count"],
        overlap_policy="only the fixed train reference may overlap",
        independent_points_policy=(
            "exact source-context groups; no rounded merging or case-ID matching"
        ),
    )


def admit(old_directory: Path, new_directory: Path, destination: Path) -> dict[str, Any]:
    old_root, new_root, output = (
        old_directory.resolve(),
        new_directory.resolve(),
        destination.resolve(),
    )
    if output.exists():
        raise FileExistsError("refusing to overwrite expansion admission")
    if any(output.is_relative_to(p) or p.is_relative_to(output) for p in (old_root, new_root)):
        raise ValueError("admission must not overlap either frozen plan")
    old_state, new_state = (
        shared.validate_shared_design(old_root),
        shared.validate_shared_design(new_root),
    )
    if (
        old_state["status"] not in {"completed", "completed_with_failures"}
        or new_state["status"] != "prepared"
    ):
        raise ValueError("admission needs a terminal original and a prepared new plan")
    old, new = _read(old_root / shared.MANIFEST), _read(new_root / shared.MANIFEST)
    comparison = compare_designs(old, new)
    paths = [
        Path(__file__).resolve(),
        old_root / shared.MANIFEST,
        old_root / shared.STATE,
        new_root / shared.MANIFEST,
    ]
    paths += [Path(r["path"]) for plan in (old, new) for r in plan["source_bindings"]]
    for profile in new["profiles"]:
        paths.append(new_root / profile["request_path"])
        job = new_root / profile["job_directory"]
        paths.extend(
            job / name
            for name in (
                "request.yaml",
                "request.resolved.json",
                "operating.config.json",
                "job.inputs.manifest.json",
            )
        )
    bindings = [dict(path=str(p), sha256=file_sha256(p)) for p in sorted(set(paths))]
    # Mutable lifecycle states are checkpoint copies, not bound live files expected to stay queued.
    checkpoints = dict(
        plan_state=new_state,
        job_states=[
            dict(
                profile_id=p["profile_id"],
                state=_read(new_root / p["job_directory"] / "job.state.json"),
            )
            for p in new["profiles"]
        ],
    )
    output.mkdir(parents=True, exist_ok=False)
    (output / "prepared-state-checkpoint.json").write_bytes(_canonical(checkpoints) + b"\n")
    payload = dict(
        schema_version="1.0.0",
        comparison=comparison,
        source_bindings=bindings,
        checkpoint_sha256=file_sha256(output / "prepared-state-checkpoint.json"),
        admission_status="accepted_before_cpu",
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
    )
    for record in bindings:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("expansion source changed during admission")
    (output / "expansion-admission.manifest.json").write_bytes(_canonical(payload) + b"\n")
    return payload


if __name__ == "__main__":
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old_directory", type=Path)
    parser.add_argument("new_directory", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            admit(args.old_directory, args.new_directory, args.output_directory)["comparison"],
            ensure_ascii=False,
        )
    )
