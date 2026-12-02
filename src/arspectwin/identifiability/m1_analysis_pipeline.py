"""Run-once native observation-to-analysis bundles using unchanged scientific APIs."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.identifiability import m1_observation_sensitivity as sensitivity
from arspectwin.identifiability import m1_weak_direction_paths as paths
from arspectwin.infer import m1_observation_comparison as comparison
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_native_recovery_run import inspect_native_recovery
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical, _now

STATE = "analysis-pipeline.state.json"
MANIFEST = "analysis-bundle.manifest.json"
PLAN = "analysis-pipeline.plan.json"
COMPARISON_MANIFEST = "comparison.manifest.json"
METHOD = "run_once_native_observation_analysis_orchestration"
RESOURCE_FIELDS = ("instrument_config", "atomic_snapshot", "line_selection", "preview_config")


class TaskEntry(StrictModel):
    alias: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")
    saved_task_directory: Path | None = None
    packet_export_config: Path | None = None
    request_preset: Path | None = None

    @model_validator(mode="after")
    def one_mode(self) -> TaskEntry:
        if not (
            (
                self.saved_task_directory is not None
                and self.packet_export_config is None
                and self.request_preset is None
            )
            or (
                self.saved_task_directory is None
                and self.packet_export_config is not None
                and self.request_preset is not None
            )
        ):
            raise ValueError("choose saved task OR frozen export plus request preset")
        return self


class SensitivityProtocol(StrictModel):
    support_steps: tuple[float, float]
    maximum_relative_column_change: float
    svd_relative_rank_tolerance: float
    active_bound_coordinate_tolerance: float


class PathProtocol(StrictModel):
    support_steps: tuple[float, ...]
    maximum_relative_linearity_error: float
    linear_norm_floor: float
    display_support_step: float


class PipelineConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
    tasks: tuple[TaskEntry, ...] = Field(min_length=2, max_length=16)
    sensitivity: SensitivityProtocol
    weak_paths: PathProtocol
    browser_port: int = Field(ge=1024, le=65535)

    @model_validator(mode="after")
    def declared_protocols(self) -> PipelineConfig:
        if len({e.alias for e in self.tasks}) != len(self.tasks):
            raise ValueError("task aliases must be unique")
        sensitivity.SensitivityConfig(
            schema_version="1.0.0",
            study_id="protocol",
            comparison_directory=Path("."),
            **self.sensitivity.model_dump(),
        )
        paths.WeakPathConfig(
            schema_version="1.0.0",
            study_id="protocol",
            sensitivity_directory=Path("."),
            **self.weak_paths.model_dump(),
        )
        return self


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError("JSON mapping required")
    return value


def _resolve(path: Path) -> Path:
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("symlinked pipeline paths forbidden")
    return path.resolve()


def _bindings(records: list[dict[str, Any]], *, verify: bool = True) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for r in records:
        name = str(_resolve(Path(r["path"])))
        if name in found and found[name]["sha256"] != r["sha256"]:
            raise ValueError("conflicting pipeline input identities")
        found[name] = dict(
            path=name, sha256=r["sha256"], role=r.get("role", "upstream_role_unspecified")
        )
    result = [found[k] for k in sorted(found)]
    if verify:
        inputs.check_sources(result)
    return result


def prepare_pipeline(config_path: str | Path) -> dict[str, Any]:
    """Read-only preflight: same source/group/split, protocol and distinct profiles."""
    origin = _resolve(Path(config_path).absolute())
    config = PipelineConfig.model_validate(yaml.safe_load(origin.read_bytes()))
    project = Path(__file__).resolve().parents[3]
    records = [
        dict(path=str(p.resolve()), sha256=file_sha256(p), role="pipeline_implementation")
        for p in (
            origin,
            Path(__file__),
            project / "workflows/run_analysis_pipeline.py",
            project / "tests/test_m1_analysis_pipeline.py",
        )
    ]
    protected = [project / name for name in ("src", "tests", "workflows", "configs", "data")]
    entries, protocols, groups = [], [], []
    for entry in config.tasks:
        if entry.saved_task_directory is not None:
            root = _resolve(origin.parent / entry.saved_task_directory)
            state = task.inspect_observation_task(root)
            if state["status"] not in {"completed", "completed_with_failures", "failed"}:
                raise ValueError("saved tasks must be terminal; never auto-resume")
            spec = _read(root / task.SPEC)
            request = task.ObservationTaskRequest.model_validate(spec["request"])
            packet = inputs.load_observation_packet(root)
            if (
                len(packet.manifest.records) != 1
                or packet.manifest.source_kind != "simulation_development"
            ):
                raise ValueError(
                    "paired adapter requires one frozen simulation observation per task"
                )
            observation = packet.manifest.records[0]
            source = next(
                b.path for b in packet.manifest.source_bindings if b.role == "source_manifest"
            )
            profile, index = observation.source_profile_id, observation.source_global_index
            records.extend(spec["source_bindings"])
            records.extend(
                dict(path=str(root / name), sha256=file_sha256(root / name), role="saved_task")
                for name in (task.STATE, *state["output_hashes"])
            )
            protected.append(root)
            mode, export_path = "saved_task", None
        else:
            if entry.packet_export_config is None or entry.request_preset is None:
                raise ValueError("new task needs an export and a preset")
            export_path = _resolve(origin.parent / entry.packet_export_config)
            export = inputs.FrozenObservationExportConfig.model_validate(
                yaml.safe_load(export_path.read_bytes())
            )
            if len(export.global_indices) != 1:
                raise ValueError("one observation per profile required by paired analysis")
            root = _resolve(export_path.parent / export.source_recovery_directory)
            if not inspect_native_recovery(root)["status"].startswith("completed"):
                raise ValueError("frozen recovery source must be completed")
            source = root / "native-recovery.manifest.json"
            preset_path = _resolve(origin.parent / entry.request_preset)
            request = task.ObservationTaskRequest.model_validate(
                yaml.safe_load(preset_path.read_bytes())
            )
            request = request.model_copy(
                update={
                    name: _resolve(preset_path.parent / getattr(request, name))
                    for name in RESOURCE_FIELDS
                }
            )
            profile, index = export.profile_id, export.global_indices[0]
            records.extend(
                dict(path=str(p), sha256=file_sha256(p), role="declared_task_input")
                for p in (
                    export_path,
                    preset_path,
                    source,
                    root / "native-recovery.state.json",
                    root / "native" / f"{profile}.npz",
                )
            )
            records.extend(_read(source)["source_bindings"])
            protected.append(root)
            mode = "new_task"
        # Source metadata only: never read target/estimated parameter values to select the group.
        source = _resolve(source)
        metadata = _read(source)
        matches = [
            r
            for r in metadata["sample_records"]
            if r["arm"] == metadata["config"]["fit_arms"][0]
            and r["profile_id"] == profile
            and r["global_sample_index"] == index
        ]
        if len(matches) != 1 or matches[0]["status"] == "excluded_noise_off_reference":
            raise ValueError("one declared noisy source observation required")
        groups.append(
            (str(source), matches[0]["source_physical_group"], matches[0]["frozen_split"])
        )
        if request.fit_arms != ("joint_shapes", "fixed_shapes"):
            raise ValueError("current paired figures require joint_shapes then fixed_shapes")
        protocols.append(request.model_dump(mode="json"))
        records.extend(
            dict(
                path=str(getattr(request, name)),
                sha256=file_sha256(getattr(request, name)),
                role="physical_resource",
            )
            for name in RESOURCE_FIELDS
        )
        entries.append(
            dict(
                alias=entry.alias,
                profile_id=profile,
                source_global_index=index,
                mode=mode,
                saved_task_directory=str(root) if mode == "saved_task" else None,
                packet_export_config=str(export_path) if export_path else None,
                request=request.model_dump(mode="json"),
            )
        )
    comparison.common_protocol(protocols)
    if len(set(groups)) != 1 or len({e["profile_id"] for e in entries}) != len(entries):
        raise ValueError("same frozen source/group/split and distinct instrument profiles required")
    return dict(
        config_path=str(origin),
        config=config.model_dump(mode="json"),
        tasks=entries,
        source_physical_group=groups[0][1],
        source_split=groups[0][2],
        source_bindings=_bindings(records),
        protected_directories=[str(p) for p in protected],
    )


def _state_write(root: Path, state: dict[str, Any]) -> None:
    state.pop("content_sha256", None)
    state["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(state)).hexdigest()
    pending = root / "analysis-pipeline.state.pending.json"
    pending.write_bytes(_canonical(state) + b"\n")
    pending.replace(root / STATE)


def _yaml(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        yaml.safe_dump(value, stream, sort_keys=False, allow_unicode=True)


def _inventory(root: Path) -> dict[str, str]:
    found = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("bundle inventory escape")
        if path.is_file() and path.name not in {
            STATE,
            MANIFEST,
            "analysis-pipeline.state.pending.json",
        }:
            found[path.relative_to(root).as_posix()] = file_sha256(path)
    return found


def _capture_task(row: dict[str, Any], arm_slots: list[dict[str, Any]]) -> None:
    root = Path(row["directory"])
    try:
        saved = (
            _read(root / task.RESULT).get("sample_records", [])
            if (root / task.RESULT).is_file()
            else []
        )
    except (OSError, ValueError) as error:
        saved = []
        row["status"] = "failed"
        row["error"] = dict(type=type(error).__name__, message=str(error))
    for slot in arm_slots:
        if slot["task_alias"] != row["alias"]:
            continue
        matches = [r for r in saved if r["arm"] == slot["arm"]]
        if len(matches) == 1:
            status = matches[0]["status"]
            slot.update(
                status="task_unavailable" if status in {"pending", "running"} else status,
                record=matches[0],
                error=row["error"],
            )
        else:
            slot.update(status="task_unavailable", record=None, error=row["error"])


def _counts(state: dict[str, Any]) -> dict[str, Any]:
    new = [t for t in state["tasks"] if t["mode"] == "new_task"]
    complete = all(
        t.get("execution_counts") is not None
        and t["execution_counts"].get("cpu_count_complete", False)
        for t in new
    )
    result: dict[str, Any] = dict(
        counts_complete=complete
        and all(
            s["status"] in {"completed", "skipped_dependency_failure"} for s in state["stages"]
        ),
        count_policy=(
            "recorded task counts; incomplete totals are lower bounds; "
            "saved-task history not charged"
        ),
        new_cpu_propagation_count=sum(
            t.get("execution_counts", {}).get("new_cpu_propagation_count", 0) or 0 for t in new
        ),
        new_optimizer_attempt_count=sum(
            t.get("execution_counts", {}).get("optimizer_attempt_count", 0) or 0 for t in new
        ),
        new_noise_draw_count=sum(
            t.get("execution_counts", {}).get("new_noise_draw_count", 0) or 0 for t in new
        ),
        analysis_prediction_evaluation_count=sum(
            s.get("prediction_evaluation_count", 0) for s in state["stages"]
        ),
    )
    return result


def _report(state: dict[str, Any], zh: bool) -> str:
    lines = [
        "# " + ("原生观测自动分析包" if zh else "Native observation automated analysis bundle"),
        "",
        ("运行状态：" if zh else "Execution status: ") + state["status"],
        "",
        (
            "一个预先声明的冻结物理组；不使用真值初值或参数真值打分。激发温度不是电子温度。"
            if zh
            else "One predeclared frozen physical group; no truth initialization or parameter "
            "truth scoring. Excitation temperature is not electron temperature."
        ),
        "",
        "```mermaid",
        "flowchart LR",
        " A[Observation tasks] --> B[Paired native comparison]",
        " B --> C[Local sensitivity]",
        " C --> D[Finite weak paths]",
        " D --> E[Read-only panel registration]",
        "```",
        "",
        "## " + ("任务与保留槽位" if zh else "Tasks and retained slots"),
        "",
        "| Alias | Profile | Mode | Status |",
        "|---|---|---|---|",
    ]
    lines.extend(
        f"| {t['alias']} | {t['profile_id']} | {t['mode']} | {t['status']} |"
        for t in state["tasks"]
    )
    lines += ["", "| Alias / arm | Status |", "|---|---|"]
    lines.extend(f"| {a['task_alias']} / {a['arm']} | {a['status']} |" for a in state["arm_slots"])
    lines += [
        "",
        "## " + ("阶段结果" if zh else "Stage results"),
        "",
        "| Stage | Status | Duration / s |",
        "|---|---|---:|",
    ]
    for s in state["stages"]:
        lines.append(f"| {s['name']} | {s['status']} | {s.get('duration_s')} |")
        if s["status"] == "completed":
            filename = {
                "comparison": "comparison",
                "sensitivity": "local-sensitivity",
                "finite_paths": "weak-direction-paths",
            }[s["name"]]
            lines.append(f"\n[{s['name']}]({s['name']}/{filename}.{'zh' if zh else 'en'}.md)\n")
        elif s["error"]:
            lines.append("\n`" + json.dumps(s["error"], ensure_ascii=False) + "`\n")
    lines += [
        "",
        "## " + ("计数与解释边界" if zh else "Counts and interpretation limits"),
        "",
        "```json",
        json.dumps(state["counts"], ensure_ascii=False, indent=2),
        "```",
        "",
        "## "
        + (
            "科学可用性（独立于执行完成）"
            if zh
            else "Scientific availability (separate from execution)"
        ),
        "",
        "```json",
        json.dumps(state["scientific_summary"], ensure_ascii=False, indent=2),
        "```",
        "",
        (
            "复用任务的历史 CPU／拟合次数不计入本次。计数不完整时是已记录下界，不当作零。"
            "任务技术失败使依赖阶段跳过；数值失败、不可用、越界与边界受限状态分别保留，"
            "不自动重试、不扩边界。"
            if zh
            else "Historical CPU/fit counts of reused tasks are not charged. Incomplete totals "
            "are recorded lower bounds, not zeros. Technical task failures skip dependent stages. "
            "Numerical failures, unavailable, infeasible and boundary-limited states remain "
            "distinct; no automatic retry or bound expansion."
        ),
        "",
        (
            "拟合采用原声明支持与入场容差；局部导数与有限路径只检验保存快速模型，"
            "不新增 CPU 导数认证。非剖面似然、置信区间或仪器精度排名。"
            if zh
            else "Fits retain declared support and admission tolerances. Local derivatives and "
            "paths test the saved fast model, not new CPU derivative certification. "
            "No profile likelihood, confidence intervals or instrument accuracy ranking."
        ),
        "",
        "[State](analysis-pipeline.state.json) / [Manifest](analysis-bundle.manifest.json) / "
        "[Frozen plan](analysis-pipeline.plan.json)",
        "",
    ]
    if state["browser_config"]:
        lines += [
            "## " + ("独立只读面板" if zh else "Separate read-only panel"),
            "",
            "```powershell",
            ".venv/Scripts/python workflows/serve_analysis_browser.py serve "
            f'"{state["browser_config"]}"',
            "```",
            "",
            (
                "不自动启动服务，不占用旧端口；显式配置新端口。"
                if zh
                else "No automatic server start or old-port takeover; "
                "use the explicitly configured port."
            ),
            "",
        ]
    return "\n".join(lines)


def run_analysis_pipeline(config_path: str | Path, directory: str | Path) -> Path:
    plan = prepare_pipeline(config_path)
    root = _resolve(Path(directory).absolute())
    if root.exists():
        raise FileExistsError("pipeline runs once; choose a new output directory")
    if any(
        root.is_relative_to(Path(p)) or Path(p).is_relative_to(root)
        for p in plan["protected_directories"]
    ) or any(Path(r["path"]).is_relative_to(root) for r in plan["source_bindings"]):
        raise ValueError("output overlaps registered input/source directories")
    inputs.check_sources(plan["source_bindings"])
    root.mkdir(parents=True, exist_ok=False)
    (root / PLAN).write_bytes(_canonical(plan) + b"\n")
    (root / "pipeline.claim.json").write_bytes(
        _canonical(dict(claimed_at_utc=_now(), no_auto_resume=True)) + b"\n"
    )
    config = PipelineConfig.model_validate(plan["config"])
    state: dict[str, Any] = dict(
        schema_version="1.0.0",
        method=METHOD,
        directory=str(root),
        study_id=config.study_id,
        status="running",
        phase="tasks",
        started_at_utc=_now(),
        source_physical_group=plan["source_physical_group"],
        source_split=plan["source_split"],
        tasks=[
            dict(
                alias=e["alias"],
                profile_id=e["profile_id"],
                mode=e["mode"],
                directory=e["saved_task_directory"] or str(root / "tasks" / e["alias"]),
                status="pending",
                error=None,
            )
            for e in plan["tasks"]
        ],
        arm_slots=[
            dict(
                task_alias=e["alias"],
                profile_id=e["profile_id"],
                arm=a,
                status="pending",
                record=None,
            )
            for e in plan["tasks"]
            for a in e["request"]["fit_arms"]
        ],
        stages=[
            dict(name=n, status="pending", error=None)
            for n in ("comparison", "sensitivity", "finite_paths")
        ],
        browser_config=None,
        errors=[],
    )
    started = perf_counter()
    _state_write(root, state)
    try:
        for entry, row in zip(plan["tasks"], state["tasks"], strict=True):
            request_path = root / "control" / f"request-{entry['alias']}.yaml"
            try:
                inputs.check_sources(plan["source_bindings"])
                request = dict(entry["request"])
                if entry["mode"] == "new_task":
                    packet_root = root / "packets" / entry["alias"]
                    inputs.export_frozen_observations(entry["packet_export_config"], packet_root)
                    request["observation_directory"] = str(packet_root)
                    request["task_id"] = (
                        "flow-"
                        + hashlib.sha256(
                            (config.study_id + ":" + entry["alias"]).encode()
                        ).hexdigest()[:20]
                        + "-"
                        + entry["alias"]
                    )
                    _yaml(request_path, request)
                    task.submit_observation_task(request_path, row["directory"])
                    row["status"] = "running"
                    _state_write(root, state)
                    task.run_observation_task(row["directory"])
                else:
                    _yaml(request_path, request)
                snapshot = task.inspect_observation_task(row["directory"])
                row.update(
                    status=snapshot["status"],
                    error=snapshot.get("error"),
                    execution_counts={
                        k: snapshot.get(k)
                        for k in (
                            "new_cpu_propagation_count",
                            "optimizer_attempt_count",
                            "new_noise_draw_count",
                            "cpu_count_complete",
                        )
                    },
                )
            except Exception as error:
                row.update(
                    status="failed", error=dict(type=type(error).__name__, message=str(error))
                )
                state["errors"].append(dict(task_alias=row["alias"], error=row["error"]))
            _capture_task(row, state["arm_slots"])
            if row["error"] is not None and not any(
                e.get("task_alias") == row["alias"] for e in state["errors"]
            ):
                state["errors"].append(dict(task_alias=row["alias"], error=row["error"]))
            _state_write(root, state)
        ready = all(t["status"] in {"completed", "completed_with_failures"} for t in state["tasks"])
        for stage in state["stages"]:
            if not ready:
                stage.update(
                    status="skipped_dependency_failure",
                    error=dict(
                        type="DependencyFailure",
                        message="preceding task or stage failed; no automatic retry",
                    ),
                )
                _state_write(root, state)
                continue
            begin = perf_counter()
            stage["status"], state["phase"] = "running", stage["name"]
            _state_write(root, state)
            try:
                inputs.check_sources(plan["source_bindings"])
                if stage["name"] == "comparison":
                    workbench = root / "control/workbench.yaml"
                    _yaml(
                        workbench,
                        dict(
                            schema_version="1.0.0",
                            host="127.0.0.1",
                            port=config.browser_port,
                            workspace_directory=str(root / "workbench"),
                            packets=[
                                dict(alias=t["alias"], directory=t["directory"])
                                for t in state["tasks"]
                            ],
                            request_presets=[
                                dict(
                                    alias=t["alias"],
                                    path=str(root / "control" / f"request-{t['alias']}.yaml"),
                                )
                                for t in state["tasks"]
                            ],
                            existing_tasks=[
                                dict(alias=t["alias"], directory=t["directory"])
                                for t in state["tasks"]
                            ],
                        ),
                    )
                    comparison.write_comparison(
                        workbench, [t["alias"] for t in state["tasks"]], root / "comparison"
                    )
                elif stage["name"] == "sensitivity":
                    path = root / "control/sensitivity.yaml"
                    _yaml(
                        path,
                        dict(
                            schema_version="1.0.0",
                            study_id=config.study_id + "-sens",
                            comparison_directory=str(root / "comparison"),
                            **config.sensitivity.model_dump(mode="json"),
                        ),
                    )
                    sensitivity.run_saved_sensitivity(path, root / "sensitivity")
                    stage["prediction_evaluation_count"] = _read(
                        root / "sensitivity" / sensitivity.MANIFEST
                    )["fast_prediction_evaluation_count"]
                else:
                    path = root / "control/finite-paths.yaml"
                    _yaml(
                        path,
                        dict(
                            schema_version="1.0.0",
                            study_id=config.study_id + "-paths",
                            sensitivity_directory=str(root / "sensitivity"),
                            **config.weak_paths.model_dump(mode="json"),
                        ),
                    )
                    paths.run_saved_weak_paths(path, root / "finite_paths")
                    stage["prediction_evaluation_count"] = _read(
                        root / "finite_paths" / paths.MANIFEST
                    )["fast_prediction_evaluation_count"]
                stage["status"] = "completed"
            except Exception as error:
                stage.update(
                    status="failed", error=dict(type=type(error).__name__, message=str(error))
                )
                state["errors"].append(dict(stage=stage["name"], error=stage["error"]))
                ready = False
            stage["duration_s"] = perf_counter() - begin
            _state_write(root, state)
        if ready:
            browser_path = root / "control/analysis-browser.yaml"
            _yaml(
                browser_path,
                dict(
                    schema_version="1.0.0",
                    host="127.0.0.1",
                    port=config.browser_port,
                    finite_paths_directory=str(root / "finite_paths"),
                ),
            )
            state["browser_config"] = str(browser_path)
        state["status"] = "completed" if ready else "failed"
    except BaseException as error:
        state["status"] = (
            "interrupted" if isinstance(error, (KeyboardInterrupt, SystemExit)) else "failed"
        )
        state["errors"].append(dict(type=type(error).__name__, message=str(error)))
        for row in state["tasks"]:
            if row["status"] in {"running", "pending"}:
                row["status"] = "interrupted_unavailable"
                row["error"] = dict(type=type(error).__name__, message=str(error))
                _capture_task(row, state["arm_slots"])
        for stage in state["stages"]:
            if stage["status"] in {"running", "pending"}:
                stage.update(
                    status="interrupted_unavailable",
                    error=dict(type=type(error).__name__, message=str(error)),
                )
        state["browser_config"] = None
    state.update(
        phase="terminal",
        completed_at_utc=_now(),
        duration_s=perf_counter() - started,
        counts=_counts(state),
    )
    state["arm_status_counts"] = dict(Counter(s["status"] for s in state["arm_slots"]))
    external = list(plan["source_bindings"])
    science: dict[str, Any] = {}
    for relative in (
        "comparison/" + COMPARISON_MANIFEST,
        "sensitivity/" + sensitivity.MANIFEST,
        "finite_paths/" + paths.MANIFEST,
    ):
        if (root / relative).is_file():
            try:
                content = _read(root / relative)
                external.extend(
                    r
                    for r in content.get("source_bindings", [])
                    if not Path(r["path"]).is_relative_to(root)
                )
                if relative.startswith("sensitivity/"):
                    science["sensitivity_status_counts"] = dict(
                        Counter(r["status"] for r in content["records"])
                    )
                elif relative.startswith("finite_paths/"):
                    science["path_status_counts"] = dict(
                        Counter(r["status"] for r in content["records"])
                    )
                    science["point_status_counts"] = dict(
                        Counter(p["status"] for r in content["records"] for p in r["points"])
                    )
            except (OSError, ValueError, KeyError, TypeError) as error:
                state.update(status="failed", browser_config=None)
                state["errors"].append(
                    dict(
                        partial_manifest=relative,
                        error=dict(type=type(error).__name__, message=str(error)),
                    )
                )
    state["scientific_summary"] = science
    # Preserve original hashes even for a drifted input; verify refuses that drift.
    bound = _bindings(external, verify=False)
    try:
        inputs.check_sources(bound)
    except (OSError, ValueError) as error:
        state.update(status="failed", browser_config=None)
        state["errors"].append(dict(type=type(error).__name__, message=str(error)))
    _state_write(root, state)
    for lang in ("zh", "en"):
        (root / f"analysis-bundle.{lang}.md").write_text(
            _report(state, lang == "zh"), encoding="utf-8"
        )
    manifest = dict(
        schema_version="1.0.0",
        method=METHOD,
        study_id=config.study_id,
        status=state["status"],
        source_bindings=bound,
        state_sha256=file_sha256(root / STATE),
        output_hashes=_inventory(root),
        counts=state["counts"],
        truth_policy="no_parameter_truth_access_or_scoring_no_truth_initialization",
        retry_policy="exclusive_new_directory_no_auto_retry_resume_or_old_task_mutation",
    )
    (root / MANIFEST).write_bytes(_canonical(manifest) + b"\n")
    return root


def inspect_analysis_bundle(directory: str | Path) -> dict[str, Any]:
    root = _resolve(Path(directory).absolute())
    state = _read(root / STATE)
    checksum = (
        "sha256:"
        + hashlib.sha256(
            _canonical({k: v for k, v in state.items() if k != "content_sha256"})
        ).hexdigest()
    )
    if (
        state["method"] != METHOD
        or state["directory"] != str(root)
        or state["content_sha256"] != checksum
    ):
        raise ValueError("pipeline state identity/checksum mismatch")
    return state


def verify_analysis_bundle(directory: str | Path) -> dict[str, Any]:
    """Hash/state/inventory checks only; no scientific replay or numerical execution."""
    root = _resolve(Path(directory).absolute())
    state, manifest = inspect_analysis_bundle(root), _read(root / MANIFEST)
    if (
        manifest["method"] != METHOD
        or manifest["status"] != state["status"]
        or file_sha256(root / STATE) != manifest["state_sha256"]
        or _inventory(root) != manifest["output_hashes"]
        or _counts(state) != state["counts"]
        or state["counts"] != manifest["counts"]
    ):
        raise ValueError("bundle state/inventory/count mismatch")
    inputs.check_sources(manifest["source_bindings"])
    if len(state["arm_slots"]) != 2 * len(state["tasks"]):
        raise ValueError("bundle lost planned arm slots")
    return state
