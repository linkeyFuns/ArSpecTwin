"""Run-once predeclared native validation follow-up, reusing frozen scientific APIs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter
from typing import Any

import yaml

from arspectwin.atomic import file_sha256
from arspectwin.identifiability import m1_analysis_queue as queue
from arspectwin.identifiability import m1_observation_sensitivity as sensitivity
from arspectwin.identifiability import m1_weak_direction_paths as paths
from arspectwin.infer import m1_native_batch_comparison as comparison
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.simulate import m1_predeclared_batch as batch
from arspectwin.simulate.m1_simulation_job import _canonical, _now
from workflows import render_native_batch_analysis as figures
from workflows import run_native_batch_analysis as analysis
from workflows import run_prepared_native_tasks as recovery

PLAN = "followup.plan.json"
STATE = "followup.state.json"
CLAIM = "followup.runner.claim.json"
STAGES = ("simulation", "recovery", "comparison", "analysis", "registration", "figures")


def read(path: Path) -> dict[str, Any]:
    return sensitivity._read(path)


def write(path: Path, payload: dict[str, Any]) -> None:
    path.write_bytes(_canonical(payload) + b"\n")


def execution_envelope(generation: dict[str, Any], nonzero_path_steps: int) -> dict[str, Any]:
    if generation["prepared_task_slots"] != 3:
        raise ValueError("unchanged three-task recovery protocol required")
    return dict(
        maximum_case_evaluations=generation["case_evaluations"],
        maximum_cpu_propagations=generation["coarse_fine_propagations"] + 30,
        maximum_optimizer_attempts=generation["future_optimizer_attempt_ceiling"],
        maximum_noise_draws=generation["noise_draws"],
        maximum_analysis_predictions=126 + 6 * nonzero_path_steps,
        fitting_arm_slots=generation["future_fit_arm_slots"],
        finite_path_slots=6 * (nonzero_path_steps + 1),
        prediction_policy="analysis_only_excludes_fit_objectives_and_comparison_replay",
        cpu_policy="coarse_and_fine_generation_plus_recovery_corners_and_probes",
    )


def prepare(config_path: str | Path, directory: str | Path) -> Path:
    origin, root = Path(config_path).resolve(), Path(directory).absolute()
    if any(p.is_symlink() for p in (root, *root.parents)):
        raise ValueError("follow-up destination must not traverse symlinks")
    config = yaml.safe_load(origin.read_bytes())
    if (
        set(config)
        != {
            "schema_version",
            "run_id",
            "batch_config",
            "sensitivity_config",
            "path_config",
            "registration_config",
        }
        or config["schema_version"] != "1.0.0"
    ):
        raise ValueError("explicit follow-up configuration mapping required")
    root = root.resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite follow-up")
    configs = {
        k: (origin.parent / config[k]).resolve()
        for k in ("batch_config", "sensitivity_config", "path_config", "registration_config")
    }
    directories = {s: str(root / ("batch" if s == "simulation" else s)) for s in STAGES}
    admitted = batch.plan_batch(configs["batch_config"], directories["simulation"])
    sc = sensitivity.SensitivityConfig.model_validate(
        yaml.safe_load(configs["sensitivity_config"].read_bytes())
    )
    wc = paths.WeakPathConfig.model_validate(yaml.safe_load(configs["path_config"].read_bytes()))
    qc = queue.QueueConfig.model_validate(
        yaml.safe_load(configs["registration_config"].read_bytes())
    )
    if (
        configs["sensitivity_config"].parent / sc.comparison_directory
    ).resolve() != root / "comparison":
        raise ValueError("sensitivity must refer to planned comparison directory")
    if (
        configs["path_config"].parent / wc.sensitivity_directory
    ).resolve() != root / "analysis/sensitivity":
        raise ValueError("paths must refer to planned sensitivity directory")
    current_paths = root / "analysis/paths"
    saved = []
    current = 0
    for entry in qc.groups:
        if (
            entry.saved_paths_directory is None
            or entry.pipeline_config
            or entry.saved_bundle_directory
        ):
            raise ValueError("follow-up registration is saved-path-only")
        path = (configs["registration_config"].parent / entry.saved_paths_directory).resolve()
        if path == current_paths:
            current += 1
        else:
            manifest, bindings = queue._saved_paths(path)
            saved.append(dict(physical_group=manifest["source_physical_group"], bindings=bindings))
    group = admitted["selections"][0]["source_physical_group"]
    if current != 1 or len(saved) != 3 or len({s["physical_group"] for s in saved}) != 3:
        raise ValueError("three distinct historical groups and one declared new group required")
    if group in {s["physical_group"] for s in saved} or any(qc.budget.model_dump().values()):
        raise ValueError("new group must be distinct; registration compute budget must be zero")
    bindings = list(admitted["source_bindings"])
    for item in saved:
        bindings.extend(item["bindings"])
    project = Path(__file__).resolve().parents[1]
    for path in (
        origin,
        *configs.values(),
        Path(__file__),
        project / "tests/test_validation_followup.py",
        Path(recovery.__file__),
        Path(analysis.__file__),
        Path(figures.__file__),
    ):
        bindings.append(batch.binding(path, "followup_declared_input"))
    sensitivity._protect_output(
        root,
        Path(admitted["shared_design"]["joint_design"]["config"]["source_demo_directory"]),
        bindings,
    )
    check_sources(bindings)
    plan = dict(
        schema_version="1.0.0",
        run_id=config["run_id"],
        created_at=_now(),
        stages=list(STAGES),
        directories=directories,
        configs={k: str(v) for k, v in configs.items()},
        source_bindings=bindings,
        source_physical_group=group,
        source_split="validation",
        generation_plan=admitted,
        envelope=execution_envelope(admitted["budget"], sum(t != 0 for t in wc.support_steps)),
        sensitivity_protocol=sc.model_dump(mode="json"),
        path_protocol=wc.model_dump(mode="json"),
        registration_protocol=qc.model_dump(mode="json"),
        execution_policy="sequential_once_no_retry_no_outcome_filtering_no_protocol_tuning",
    )
    root.mkdir(parents=True, exist_ok=False)
    write(root / PLAN, plan)
    write(
        root / STATE,
        dict(
            status="prepared",
            plan_sha256=file_sha256(root / PLAN),
            completed_stages=[],
            remaining_stages=list(STAGES),
            stage_results={},
            counts=None,
            active_stage=None,
        ),
    )
    return root


def execute_stage(plan: dict[str, Any], stage: str) -> dict[str, Any]:
    cfg, dirs = plan["configs"], {k: Path(v) for k, v in plan["directories"].items()}
    if stage == "simulation":
        batch.prepare_batch(cfg["batch_config"], dirs[stage])
        frozen = read(dirs[stage] / batch.PLAN)
        if frozen != plan["generation_plan"]:
            raise ValueError("generation plan changed after whole-run admission")
        return batch.run_batch(dirs[stage], progress=lambda s: print(s, flush=True))
    if stage == "recovery":
        recovery.prepare(dirs["simulation"], dirs[stage])
        return recovery.run(dirs[stage])
    if stage == "comparison":
        comparison.write_native_comparison(dirs["simulation"], dirs[stage])
        result = read(dirs[stage] / "comparison.manifest.json")
        return dict(
            status="completed",
            source_physical_group=result["source_physical_group"],
            task_count=len(result["tasks"]),
            report_cpu_propagation_count=result["report_cpu_propagation_count"],
            report_optimizer_attempt_count=result["report_optimizer_attempt_count"],
            report_noise_draw_count=result["report_noise_draw_count"],
        )
    if stage == "analysis":
        analysis.prepare(cfg["sensitivity_config"], cfg["path_config"], dirs[stage])
        return analysis.run(dirs[stage])
    if stage == "registration":
        queue.run_analysis_queue(cfg["registration_config"], dirs[stage])
        result = queue.inspect_analysis_queue(dirs[stage])
        return dict(status=result["status"], counts=result["counts"], coverage=result["coverage"])
    if stage == "figures":
        figures.render(dirs["analysis"] / "paths", dirs[stage])
        return dict(
            status="completed",
            figure_manifest_sha256=file_sha256(dirs[stage] / "figure.manifest.json"),
        )
    raise ValueError("undeclared stage")


def summarize(plan: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    results, envelope = state["stage_results"], plan["envelope"]
    gen = results["simulation"]["result"]["simulation"]
    fits = results["recovery"]["actual"]
    diagnostics = results["analysis"]["counts"]
    registration = results["registration"]["counts"]
    counts = dict(
        case_evaluations=gen["completed_job_case_evaluation_count"],
        generation_cpu_propagations=2 * gen["completed_job_case_evaluation_count"],
        recovery_cpu_propagations=fits["cpu_propagations"],
        cpu_propagations=2 * gen["completed_job_case_evaluation_count"] + fits["cpu_propagations"],
        optimizer_attempts=fits["optimizer_attempts"],
        noise_draws=gen["completed_job_noise_draw_count"] + fits["noise_draws"],
        analysis_predictions=diagnostics["analysis_prediction_evaluations"],
        counts_complete=fits["counts_complete"]
        and results["analysis"]["count_complete"]
        and registration["counts_complete"],
    )
    counts["within_budget"] = (
        counts["counts_complete"]
        and all(
            0 <= counts[k] <= envelope["maximum_" + k]
            for k in (
                "case_evaluations",
                "cpu_propagations",
                "optimizer_attempts",
                "noise_draws",
                "analysis_predictions",
            )
        )
        and all(
            registration[k] == 0
            for k in (
                "new_cpu_propagation_count",
                "new_optimizer_attempt_count",
                "new_noise_draw_count",
                "analysis_prediction_evaluation_count",
            )
        )
    )
    return counts


def run(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    plan, state = read(root / PLAN), read(root / STATE)
    if state["status"] != "prepared" or file_sha256(root / PLAN) != state["plan_sha256"]:
        raise ValueError("unchanged prepared follow-up required; no retry")
    check_sources(plan["source_bindings"])
    if any(Path(p).exists() for p in plan["directories"].values()):
        raise FileExistsError("refusing to overwrite any declared stage")
    with (root / CLAIM).open("xb") as claim:
        claim.write(_canonical(dict(plan_sha256=state["plan_sha256"], claimed_at=_now())) + b"\n")
    start = perf_counter()
    state.update(status="running", started_at=_now())
    try:
        for index, stage in enumerate(plan["stages"]):
            check_sources(plan["source_bindings"])
            state["active_stage"] = stage
            write(root / STATE, state)
            print("starting follow-up stage: " + stage, flush=True)
            result = execute_stage(plan, stage)
            state["stage_results"][stage] = result
            write(root / STATE, state)
            if result["status"] != "completed":
                raise ValueError("stage not cleanly completed; remaining stages preserved")
            state["completed_stages"].append(stage)
            state["remaining_stages"] = plan["stages"][index + 1 :]
            write(root / STATE, state)
            print("finished follow-up stage: " + stage, flush=True)
        state["counts"] = summarize(plan, state)
        if not state["counts"]["counts_complete"] or not state["counts"]["within_budget"]:
            raise ValueError("incomplete or exceeded follow-up compute budget")
        check_sources(plan["source_bindings"])
        state.update(status="completed", active_stage=None)
    except Exception as error:
        state.update(
            status="failed_preserved_no_retry",
            error=dict(type=type(error).__name__, message=str(error)),
        )
        raise
    finally:
        state.update(finished_at=_now(), duration_s=perf_counter() - start)
        write(root / STATE, state)
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pre = commands.add_parser("prepare")
    pre.add_argument("config")
    pre.add_argument("directory")
    for command in ("run", "status"):
        commands.add_parser(command).add_argument("directory")
    args = parser.parse_args()
    if args.command == "prepare":
        root = prepare(args.config, args.directory)
        print(json.dumps(read(root / PLAN)["envelope"], indent=2), flush=True)
    else:
        result = (
            run(args.directory) if args.command == "run" else read(Path(args.directory) / STATE)
        )
        print(
            json.dumps(
                {
                    k: result[k]
                    for k in ("status", "completed_stages", "remaining_stages", "counts")
                },
                indent=2,
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
