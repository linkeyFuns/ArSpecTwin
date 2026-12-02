"""Run frozen native-batch tasks once within a declared CPU/optimizer/noise budget."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.infer import m1_observation_inputs as packets
from arspectwin.infer import m1_observation_task as task
from arspectwin.simulate import m1_predeclared_batch as batch
from arspectwin.simulate.m1_simulation_job import _canonical, _now

PLAN = "execution.plan.json"
STATE = "execution.state.json"
CLAIM = "execution.runner.claim.json"


def read(path: Path) -> dict[str, Any]:
    value: Any = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError("execution JSON must be a mapping")
    return value


def write(path: Path, value: Any) -> None:
    path.write_bytes(_canonical(value) + b"\n")


def totals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return dict(
        cpu_propagations=sum(r["state"]["new_cpu_propagation_count"] for r in rows),
        optimizer_attempts=sum(r["state"]["optimizer_attempt_count"] for r in rows),
        noise_draws=sum(r["state"]["new_noise_draw_count"] for r in rows),
        counts_complete=all(
            r["state"]["cpu_count_complete"] and r["optimizer_count_complete"] for r in rows
        ),
    )


def within_budget(actual: dict[str, Any], budget: dict[str, Any]) -> bool:
    return bool(
        actual["counts_complete"]
        and all(
            type(actual[k]) is int and 0 <= actual[k] <= budget[k]
            for k in ("cpu_propagations", "optimizer_attempts", "noise_draws")
        )
    )


def prepare(batch_directory: str | Path, directory: str | Path) -> Path:
    parent, destination = Path(batch_directory).resolve(), Path(directory).absolute()
    if any(p.is_symlink() for p in (destination, *destination.parents)):
        raise ValueError("execution output cannot traverse symlinks")
    root = destination.resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite execution")
    if root.is_relative_to(parent) or parent.is_relative_to(root):
        raise ValueError("execution output must be outside frozen batch")
    if batch.inspect_batch(parent)["status"] != "completed":
        raise ValueError("completed preparation required")
    plan = read(parent / batch.PLAN)
    queue = read(parent / batch.QUEUE)
    selected = {(s["case_id"], s["profile_id"]): s for s in plan["selections"]}
    if (
        len(queue["records"]) != len(selected)
        or queue["queue_kind"] != "prepared_inputs_not_completed_analysis"
    ):
        raise ValueError("complete prepared input queue required")
    sources = [
        batch.binding(p, role)
        for p, role in (
            (parent / batch.PLAN, "simulation_plan"),
            (parent / batch.STATE, "preparation_state"),
            (parent / batch.QUEUE, "preparation_queue"),
            (Path(__file__), "execution_workflow"),
        )
    ]
    rows = []
    seen = set()
    for row in queue["records"]:
        key = row["case_id"], row["profile_id"]
        if key not in selected or key in seen or row["status"] != "submitted":
            raise ValueError("one submitted task per declared selection required")
        seen.add(key)
        target = Path(row["task_directory"]).resolve()
        if not target.is_relative_to(parent / "tasks"):
            raise ValueError("task must belong to the frozen batch")
        state = task.inspect_observation_task(target)
        spec = read(target / task.SPEC)
        packets.check_sources(spec["source_bindings"])
        config = task.ObservationTaskRequest.model_validate(spec["request"])
        packet = packets.load_observation_packet(target)
        if (
            state["status"] != "submitted"
            or not state["cpu_count_complete"]
            or any(
                state[k] != 0
                for k in (
                    "new_cpu_propagation_count",
                    "optimizer_attempt_count",
                    "new_noise_draw_count",
                )
            )
            or len(packet.manifest.records) != 1
            or packet.manifest.records[0].status != "ready"
            or not np.isfinite(packet.arrays["exposure_s"]).all()
            or not (packet.arrays["exposure_s"] > 0).all()
            or file_sha256(target / task.SPEC) != row["task_input_manifest_sha256"]
        ):
            raise ValueError("untouched submitted task with one ready observation required")
        for field in ("source_physical_group", "split"):
            if row[field] != selected[key][field]:
                raise ValueError("predeclared selection identity mismatch")
        probe_count = len(task._probes(config))
        rows.append(
            dict(
                profile_id=row["profile_id"],
                case_id=row["case_id"],
                source_physical_group=row["source_physical_group"],
                split=row["split"],
                task_directory=str(target),
                initial_state_snapshot=state,
                maximum_cpu_propagations=4 + probe_count,
                maximum_optimizer_attempts=len(config.fit_arms)
                * len(config.initial_bound_fractions),
            )
        )
        sources.append(batch.binding(target / task.SPEC, "task_input_" + row["profile_id"]))
    budget = dict(
        cpu_propagations=sum(r["maximum_cpu_propagations"] for r in rows),
        optimizer_attempts=sum(r["maximum_optimizer_attempts"] for r in rows),
        noise_draws=0,
    )
    if budget != dict(cpu_propagations=30, optimizer_attempts=18, noise_draws=0):
        raise ValueError("this declared run requires the unchanged three-task 30/18/0 protocol")
    if any(Path(b["path"]).is_relative_to(root) for b in sources):
        raise ValueError("execution output contains an input source")
    packets.check_sources(sources)
    root.mkdir(parents=True, exist_ok=False)
    write(
        root / PLAN,
        dict(
            schema_version="1.0.0",
            method="run_once_prepared_native_recovery",
            batch_directory=str(parent),
            budget=budget,
            records=rows,
            source_bindings=sources,
            created_at_utc=_now(),
        ),
    )
    write(
        root / STATE,
        dict(
            status="prepared",
            plan_sha256=file_sha256(root / PLAN),
            records=[],
            remaining_slots=rows,
            actual=totals([]),
            error=None,
        ),
    )
    return root


def run(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state, plan = read(root / STATE), read(root / PLAN)
    if state["status"] != "prepared" or file_sha256(root / PLAN) != state["plan_sha256"]:
        raise ValueError("unchanged prepared execution required; no retry")
    packets.check_sources(plan["source_bindings"])
    with (root / CLAIM).open("xb") as stream:
        stream.write(_canonical(dict(timestamp_utc=_now())) + b"\n")
    state["status"] = "running"
    write(root / STATE, state)
    for index, row in enumerate(plan["records"]):
        target = Path(row["task_directory"])
        print("starting recovery: " + row["profile_id"], flush=True)
        error = None
        try:
            task.run_observation_task(target)
        except Exception as exc:
            error = dict(type=type(exc).__name__, message=str(exc))
        saved = task.inspect_observation_task(target)
        result = read(target / task.RESULT) if (target / task.RESULT).exists() else {}
        count_complete = (
            error is None
            and saved["status"].startswith("completed")
            and all(
                r["status"] not in {"pending", "task_failed", "sample_failed"}
                for r in result.get("sample_records", [])
            )
        )
        state["records"].append(
            dict(row, state=saved, optimizer_count_complete=count_complete, error=error)
        )
        state["remaining_slots"] = plan["records"][index + 1 :]
        state["actual"] = totals(state["records"])
        print(
            "finished recovery: "
            + row["profile_id"]
            + "; "
            + saved["status"]
            + "; CPU="
            + str(saved["new_cpu_propagation_count"])
            + "; optimizer starts="
            + str(saved["optimizer_attempt_count"]),
            flush=True,
        )
        if not within_budget(state["actual"], plan["budget"]):
            state.update(
                status="stopped_incomplete_or_exceeded_budget",
                error="Remaining declared slots retained; partial work is not assumed zero.",
            )
            write(root / STATE, state)
            return state
        write(root / STATE, state)
    packets.check_sources(plan["source_bindings"])
    state["status"] = (
        "completed"
        if all(r["state"]["status"] == "completed" for r in state["records"])
        else "completed_with_failures"
    )
    write(root / STATE, state)
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run", "status"))
    parser.add_argument("directory")
    parser.add_argument(
        "--batch", default="reports/m1_predeclared_simulation_batch_20261005_v0.1.0"
    )
    args = parser.parse_args()
    if args.action == "prepare":
        output = read(prepare(args.batch, args.directory) / STATE)
    elif args.action == "run":
        output = run(args.directory)
    else:
        output = read(Path(args.directory) / STATE)
    print(json.dumps(output, ensure_ascii=True, indent=2), flush=True)


if __name__ == "__main__":
    main()
