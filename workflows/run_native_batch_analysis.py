"""Freeze then execute one native saved-fit sensitivity/path analysis, without refitting."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter
from typing import Any

import yaml

from arspectwin.atomic import file_sha256
from arspectwin.identifiability import m1_native_batch_analysis as native
from arspectwin.identifiability import m1_observation_sensitivity as sensitivity
from arspectwin.identifiability import m1_weak_direction_paths as paths
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.simulate.m1_simulation_job import _canonical, _now

PLAN, STATE, CLAIM = "analysis.plan.json", "analysis.state.json", "analysis.runner.claim.json"


def prepare(sensitivity_config: str | Path, path_config: str | Path, directory: str | Path) -> Path:
    a, b, root = (
        Path(sensitivity_config).resolve(),
        Path(path_config).resolve(),
        Path(directory).absolute(),
    )
    config = sensitivity.SensitivityConfig.model_validate(yaml.safe_load(a.read_bytes()))
    weak = paths.WeakPathConfig.model_validate(yaml.safe_load(b.read_bytes()))
    comparison_root, payload, bindings = native.native_sources(a, config)
    bindings.append(native._pin(b, "declared_native_finite_path_config"))
    sensitivity._protect_output(root, comparison_root, bindings)
    root = root.resolve()
    if (b.parent / weak.sensitivity_directory).resolve() != root / "sensitivity":
        raise ValueError("finite path config must bind planned sensitivity destination")
    plan = dict(
        schema_version="1.0.0",
        created_at=_now(),
        adapter_method=native.ADAPTER_METHOD,
        source_physical_group=payload["source_physical_group"],
        source_split=payload["source_split"],
        sensitivity_config=str(a),
        path_config=str(b),
        source_bindings=bindings,
        sensitivity_directory=str(root / "sensitivity"),
        paths_directory=str(root / "paths"),
        sensitivity_protocol=config.model_dump(mode="json"),
        path_protocol=weak.model_dump(mode="json"),
        envelope=native.analysis_envelope(len(payload["tasks"]), weak),
        execution_policy="single_claim_no_retry_no_adaptive_steps_no_refitting",
    )
    inputs.check_sources(bindings)
    root.mkdir(parents=True, exist_ok=False)
    (root / PLAN).write_bytes(_canonical(plan) + b"\n")
    (root / STATE).write_bytes(
        _canonical(
            dict(
                status="prepared",
                plan_sha256=file_sha256(root / PLAN),
                completed_stages=[],
                counts=None,
                count_complete=False,
            )
        )
        + b"\n"
    )
    return root


def run(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    plan = sensitivity._read(root / PLAN)
    state = sensitivity._read(root / STATE)
    if state["status"] != "prepared" or file_sha256(root / PLAN) != state["plan_sha256"]:
        raise ValueError("unchanged prepared plan required")
    inputs.check_sources(plan["source_bindings"])
    if any(Path(plan[k]).exists() for k in ("sensitivity_directory", "paths_directory")):
        raise FileExistsError("refusing to overwrite native analysis results")
    with (root / CLAIM).open("xb") as claim:
        claim.write(_canonical(dict(plan_sha256=state["plan_sha256"], claimed_at=_now())) + b"\n")
    state.update(status="running", started_at=_now())
    (root / STATE).write_bytes(_canonical(state) + b"\n")
    start = perf_counter()
    try:
        native.run_native_sensitivity(plan["sensitivity_config"], plan["sensitivity_directory"])
        state["completed_stages"].append("sensitivity")
        (root / STATE).write_bytes(_canonical(state) + b"\n")
        paths.run_saved_weak_paths(plan["path_config"], plan["paths_directory"])
        state["completed_stages"].append("finite_paths")
        s = sensitivity._read(Path(plan["sensitivity_directory"]) / sensitivity.MANIFEST)
        p = sensitivity._read(Path(plan["paths_directory"]) / paths.MANIFEST)
        for result, limit in (
            (s, "maximum_sensitivity_predictions"),
            (p, "maximum_path_predictions"),
        ):
            if result["fast_prediction_evaluation_count"] > plan["envelope"][limit] or any(
                result[k] != 0
                for k in (
                    "new_cpu_propagation_count",
                    "new_optimizer_attempt_count",
                    "new_noise_draw_count",
                )
            ):
                raise ValueError("native saved-fit analysis exceeded declared envelope")
        inputs.check_sources(plan["source_bindings"])
        state.update(
            status="completed",
            count_complete=True,
            counts=dict(
                sensitivity_predictions=s["fast_prediction_evaluation_count"],
                finite_path_predictions=p["fast_prediction_evaluation_count"],
                analysis_prediction_evaluations=s["fast_prediction_evaluation_count"]
                + p["fast_prediction_evaluation_count"],
                new_cpu_propagations=0,
                new_optimizer_attempts=0,
                new_noise_draws=0,
            ),
            result_manifests=[
                native._pin(
                    Path(plan["sensitivity_directory"]) / sensitivity.MANIFEST,
                    "native_sensitivity_result",
                ),
                native._pin(
                    Path(plan["paths_directory"]) / paths.MANIFEST, "native_finite_path_result"
                ),
            ],
        )
    except Exception as error:
        state.update(
            status="failed_preserved_no_retry",
            error=dict(type=type(error).__name__, message=str(error)),
        )
        raise
    finally:
        state.update(finished_at=_now(), duration_s=perf_counter() - start)
        (root / STATE).write_bytes(_canonical(state) + b"\n")
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pre = commands.add_parser("prepare")
    pre.add_argument("sensitivity_config")
    pre.add_argument("path_config")
    pre.add_argument("directory")
    for command in ("run", "status"):
        commands.add_parser(command).add_argument("directory")
    args = parser.parse_args()
    if args.command == "prepare":
        print(prepare(args.sensitivity_config, args.path_config, args.directory))
    else:
        result = (
            run(args.directory)
            if args.command == "run"
            else sensitivity._read(Path(args.directory) / STATE)
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
