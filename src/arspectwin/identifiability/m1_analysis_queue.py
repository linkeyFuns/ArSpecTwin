"""Predeclared multi-group analysis admission, isolation and saved-result reporting."""

from __future__ import annotations

import csv
import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.identifiability import m1_analysis_pipeline as flow
from arspectwin.identifiability import m1_weak_direction_paths as paths
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical, _now

STATE = "analysis-queue.state.json"
MANIFEST = "analysis-queue.manifest.json"
METHOD = "predeclared_group_isolated_analysis_queue"
COUNT_KEYS = (
    "new_cpu_propagation_count",
    "new_optimizer_attempt_count",
    "analysis_prediction_evaluation_count",
)
BUDGET_KEYS = (
    "maximum_new_cpu_propagations",
    "maximum_new_optimizer_attempts",
    "maximum_analysis_prediction_evaluations",
)


class GroupEntry(StrictModel):
    alias: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")
    saved_bundle_directory: Path | None = None
    saved_paths_directory: Path | None = None
    pipeline_config: Path | None = None

    @model_validator(mode="after")
    def one_mode(self) -> GroupEntry:
        if (
            sum(
                x is not None
                for x in (
                    self.saved_bundle_directory,
                    self.saved_paths_directory,
                    self.pipeline_config,
                )
            )
            != 1
        ):
            raise ValueError("choose exactly one saved bundle, saved paths, or pipeline config")
        return self


class ComputeBudget(StrictModel):
    maximum_new_cpu_propagations: int = Field(ge=0, strict=True)
    maximum_new_optimizer_attempts: int = Field(ge=0, strict=True)
    maximum_analysis_prediction_evaluations: int = Field(ge=0, strict=True)


class QueueConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    queue_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
    groups: tuple[GroupEntry, ...] = Field(min_length=1, max_length=64)
    budget: ComputeBudget
    execution_policy: Literal["sequential_continue_independent_no_retry"]

    @model_validator(mode="after")
    def unique_aliases(self) -> QueueConfig:
        if len({g.alias for g in self.groups}) != len(self.groups):
            raise ValueError("group aliases must be unique")
        return self


def zero_counts() -> dict[str, int]:
    return dict.fromkeys(COUNT_KEYS, 0)


def _read(path: Path) -> dict[str, Any]:
    return flow._read(path)


def _pin(path: Path, role: str) -> dict[str, str]:
    return dict(path=str(flow._resolve(path)), sha256=file_sha256(path), role=role)


def _saved_paths(root: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Hash and metadata checks; never replay predictions, derivatives or SVD."""
    manifest = _read(root / paths.MANIFEST)
    if manifest["method"] != paths.METHOD:
        raise ValueError("unexpected saved path method")
    bound = [*manifest["source_bindings"], _pin(root / paths.MANIFEST, "saved_paths_manifest")]
    for name, digest in manifest["output_hashes"].items():
        if Path(name).name != name:
            raise ValueError("invalid saved path output name")
        path = flow._resolve(root / name)
        if not path.is_relative_to(root) or file_sha256(path) != digest:
            raise ValueError("saved path output hash mismatch")
        bound.append(dict(path=str(path), sha256=digest, role="saved_path_output"))
    inputs.check_sources(bound)
    records = manifest["records"]
    pairs = [(r["profile_id"], r["arm"]) for r in records]
    if not pairs or len(set(pairs)) != len(pairs):
        raise ValueError("unique nonempty saved profile/arm records required")
    if any(r["arm"] not in {"joint_shapes", "fixed_shapes"} for r in records):
        raise ValueError("unexpected saved fit arm")
    expected_steps = manifest["config"]["support_steps"]
    if any([p["support_step"] for p in r["points"]] != expected_steps for r in records):
        raise ValueError("saved point inventory differs from declared steps")
    counts = dict(Counter(p["status"] for r in records for p in r["points"]))
    if counts != manifest["status_counts"]:
        raise ValueError("saved point status count mismatch")
    return manifest, bound


def _contracts(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        dict(profile_id=r["profile_id"], arm=r["arm"], planned_point_count=len(r["points"]))
        for r in manifest["records"]
    ]


def prepare_queue(config_path: str | Path) -> dict[str, Any]:
    """Preflight every declared group and budget before any queue output or computation."""
    origin = flow._resolve(Path(config_path).absolute())
    config = QueueConfig.model_validate(yaml.safe_load(origin.read_bytes()))
    project = Path(__file__).resolve().parents[3]
    bindings = [
        _pin(p, "queue_implementation")
        for p in (
            origin,
            Path(__file__),
            project / "workflows/run_analysis_queue.py",
            project / "tests/test_m1_analysis_queue.py",
        )
    ]
    protected = [str(project / p) for p in ("src", "tests", "workflows", "configs", "data")]
    entries = []
    for g in config.groups:
        records: list[dict[str, Any]] = []
        reservation = zero_counts()
        if g.pipeline_config is not None:
            cfg = flow._resolve(origin.parent / g.pipeline_config)
            plan = flow.prepare_pipeline(cfg)
            protected.extend(plan["protected_directories"])
            records.extend(plan["source_bindings"])
            records.append(_pin(cfg, "pipeline_config"))
            n = len(plan["tasks"])
            nonzero = sum(t != 0 for t in plan["config"]["weak_paths"]["support_steps"])
            reservation["analysis_prediction_evaluation_count"] = n * (42 + 2 * nonzero)
            for task in plan["tasks"]:
                if task["mode"] == "new_task":
                    starts = len(task["request"]["initial_bound_fractions"])
                    reservation["new_cpu_propagation_count"] += 4 + 2 * starts
                    reservation["new_optimizer_attempt_count"] += 2 * starts
            contracts = [
                dict(
                    profile_id=t["profile_id"],
                    arm=a,
                    planned_point_count=len(plan["config"]["weak_paths"]["support_steps"]),
                )
                for t in plan["tasks"]
                for a in t["request"]["fit_arms"]
            ]
            group, split = plan["source_physical_group"], plan["source_split"]
            directory, mode = None, "pipeline"
        else:
            cfg = None
            rel = g.saved_bundle_directory or g.saved_paths_directory
            if rel is None:
                raise ValueError("saved input required")
            directory = flow._resolve(origin.parent / rel)
            protected.append(str(directory))
            if g.saved_bundle_directory is not None:
                state = flow.verify_analysis_bundle(directory)
                manifest = _read(directory / flow.MANIFEST)
                records.extend(manifest["source_bindings"])
                records.extend(
                    _pin(directory / name, "saved_bundle_output")
                    for name in (flow.STATE, flow.MANIFEST, *manifest["output_hashes"])
                )
                group, split = state["source_physical_group"], state["source_split"]
                contracts = [
                    dict(profile_id=r["profile_id"], arm=r["arm"]) for r in state["arm_slots"]
                ]
                mode = "saved_bundle"
            else:
                manifest, records = _saved_paths(directory)
                group, split = manifest["source_physical_group"], manifest["source_split"]
                contracts, mode = _contracts(manifest), "saved_paths"
        entries.append(
            dict(
                alias=g.alias,
                mode=mode,
                source_directory=str(directory) if directory else None,
                pipeline_config=str(cfg) if cfg else None,
                source_physical_group=group,
                source_split=split,
                contracts=contracts,
                reservation=reservation,
                source_bindings=flow._bindings(records),
            )
        )
        bindings.extend(records)
    if len({e["source_physical_group"] for e in entries}) != len(entries):
        raise ValueError(
            "duplicate physical group: instruments or repeated analyses are not independent groups"
        )
    reservation = {k: sum(e["reservation"][k] for e in entries) for k in COUNT_KEYS}
    limits = config.budget.model_dump()
    if any(reservation[k] > limits[b] for k, b in zip(COUNT_KEYS, BUDGET_KEYS, strict=True)):
        raise ValueError("declared compute envelope exceeds budget; no queue created")
    return dict(
        config=config.model_dump(mode="json"),
        config_path=str(origin),
        groups=entries,
        source_bindings=flow._bindings(bindings),
        protected_directories=protected,
        reservation=reservation,
        budget_policy=(
            "conservative pre-execution admission, not OS resource or wall-time enforcement"
        ),
        prediction_policy=(
            "sensitivity/path predictions only; excludes comparison replay and fit objectives"
        ),
    )


def _path_slots(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    slots = []
    for r in manifest["records"]:
        sensitivity, points = r["source_sensitivity_record"], r["points"]
        slots.append(
            dict(
                profile_id=r["profile_id"],
                arm=r["arm"],
                fit_status=sensitivity["source_fit_record"]["status"],
                sensitivity_status=sensitivity["status"],
                path_status=r["status"],
                point_count=len(points),
                point_status_counts=dict(Counter(p["status"] for p in points)),
                linearity_status_counts=dict(
                    Counter(
                        p["metrics"]["linearity_status"] for p in points if p["metrics"] is not None
                    )
                ),
                error=r.get("upstream_error"),
                point_records=[
                    dict(support_step=p["support_step"], status=p["status"], error=p.get("error"))
                    for p in points
                ],
            )
        )
    return slots


def _unavailable(contract: dict[str, Any], alias: str) -> dict[str, Any]:
    return dict(
        group_alias=alias,
        **contract,
        fit_status="unavailable",
        sensitivity_status="unavailable",
        path_status="unavailable",
        point_count=None,
        point_status_counts={},
        linearity_status_counts={},
        error=None,
    )


def read_group(entry: dict[str, Any], directory: str | Path | None = None) -> dict[str, Any]:
    """Read saved identities and statuses, not parameter truth or scientific kernels."""
    root = flow._resolve(Path(directory or entry["source_directory"]))
    if entry["mode"] == "saved_paths":
        manifest, bound = _saved_paths(root)
        stages = [dict(name="finite_paths", status="saved", duration_s=None)]
        counts = dict(**zero_counts(), new_noise_draw_count=0, counts_complete=True)
        status, errors = "completed", []
        paths_root = root
        group, split = manifest["source_physical_group"], manifest["source_split"]
        slots = _path_slots(manifest)
    else:
        state = flow.verify_analysis_bundle(root)
        manifest = _read(root / flow.MANIFEST)
        bound = [
            *manifest["source_bindings"],
            *[
                _pin(root / name, "bundle_output")
                for name in (flow.MANIFEST, flow.STATE, *manifest["output_hashes"])
            ],
        ]
        stages, counts, status, errors = (
            state["stages"],
            state["counts"],
            state["status"],
            state["errors"],
        )
        group, split = state["source_physical_group"], state["source_split"]
        paths_root = root / "finite_paths"
        slots = [
            dict(_unavailable(c, entry["alias"]), fit_status=a["status"], error=a.get("error"))
            for c, a in zip(entry["contracts"], state["arm_slots"], strict=True)
        ]
        if (paths_root / paths.MANIFEST).is_file():
            path_manifest, path_bound = _saved_paths(paths_root)
            if (path_manifest["source_physical_group"], path_manifest["source_split"]) != (
                group,
                split,
            ):
                raise ValueError("bundle/path group identity mismatch")
            bound.extend(path_bound)
            slots = _path_slots(path_manifest)
        elif status == "completed":
            raise ValueError("completed bundle missing saved finite paths")
    links = [str(root / (paths.MANIFEST if entry["mode"] == "saved_paths" else flow.MANIFEST))]
    links.extend(
        str(p)
        for p in (
            paths_root / "weak-direction-paths.zh.md",
            paths_root / "weak-direction-paths.en.md",
            paths_root / "weak-path-native-changes.png",
        )
        if p.is_file()
    )
    return dict(
        status=status,
        errors=errors,
        slots=slots,
        stages=stages,
        counts=counts,
        links=links,
        source_physical_group=group,
        source_split=split,
        source_bindings=flow._bindings(bound),
    )


def _coverage(state: dict[str, Any]) -> dict[str, Any]:
    slots = state["slots"]
    return dict(
        physical_group_count=len(state["groups"]),
        processed_group_count=sum(g["status"] in {"reused", "completed"} for g in state["groups"]),
        group_status_counts=dict(Counter(g["status"] for g in state["groups"])),
        groups_by_split=dict(Counter(g["source_split"] for g in state["groups"])),
        instrument_ids=sorted({s["profile_id"] for s in slots}),
        fit_slot_count=len(slots),
        fit_status_counts=dict(Counter(s["fit_status"] for s in slots)),
        sensitivity_status_counts=dict(Counter(s["sensitivity_status"] for s in slots)),
        path_status_counts=dict(Counter(s["path_status"] for s in slots)),
        point_count=sum(s["point_count"] or 0 for s in slots),
        point_counts_complete=all(s["point_count"] is not None for s in slots),
        point_status_counts=dict(
            sum((Counter(s["point_status_counts"]) for s in slots), Counter())
        ),
        linearity_status_counts=dict(
            sum((Counter(s["linearity_status_counts"]) for s in slots), Counter())
        ),
        coverage_policy=(
            "declared groups/status inventory only; "
            "no continuous-domain coverage or pooled accuracy"
        ),
    )


def _counts(state: dict[str, Any]) -> dict[str, Any]:
    new = [g for g in state["groups"] if g["mode"] == "pipeline"]
    complete = all(g.get("execution_counts", {}).get("counts_complete", False) for g in new)
    counts = {k: sum(g.get("execution_counts", {}).get(k, 0) for g in new) for k in COUNT_KEYS}
    limits = state["budget"]
    within = all(counts[k] <= limits[b] for k, b in zip(COUNT_KEYS, BUDGET_KEYS, strict=True))
    return dict(
        **counts,
        new_noise_draw_count=sum(
            g.get("execution_counts", {}).get("new_noise_draw_count", 0) for g in new
        ),
        counts_complete=complete,
        observed_within_budget=within if complete else None,
        policy="saved history not charged; incomplete totals are lower bounds, not zeros",
    )


def _state_write(root: Path, state: dict[str, Any]) -> None:
    state.pop("content_sha256", None)
    state["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(state)).hexdigest()
    temporary = root / "analysis-queue.state.pending.json"
    temporary.write_bytes(_canonical(state) + b"\n")
    temporary.replace(root / STATE)


def _inventory(root: Path) -> dict[str, str]:
    inventory = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            raise ValueError("queue inventory escape")
        if (
            p.is_file()
            and p != root / STATE
            and p != root / MANIFEST
            and p.name != "analysis-queue.state.pending.json"
        ):
            inventory[p.relative_to(root).as_posix()] = file_sha256(p)
    return inventory


def _group_report(root: Path, group: dict[str, Any], slots: list[dict[str, Any]], zh: bool) -> str:
    lines = [
        "# " + ("物理组分析概览" if zh else "Physical-group analysis overview"),
        "",
        f"{group['alias']} / {group['source_physical_group']} / {group['source_split']}",
        "",
        ("处理状态：" if zh else "Processing state: ") + group["status"],
        "",
        (
            "保存阶段记录（复用时为历史耗时，不计入新增计算）："
            if zh
            else "Saved stage records (historical durations for reuse, not new compute):"
        ),
        "",
        "| Stage | Status | Recorded duration / s |",
        "|---|---|---:|",
    ]
    lines.extend(
        f"| {s['name']} | {s['status']} | {s.get('duration_s')} |" for s in group.get("stages", [])
    )
    lines += [
        "",
        "| Profile | Arm | Fit | Sensitivity | Path | Points |",
        "|---|---|---|---|---|---:|",
    ]
    lines.extend(
        f"| {s['profile_id']} | {s['arm']} | {s['fit_status']} | "
        f"{s['sensitivity_status']} | {s['path_status']} | {s['point_count']} |"
        for s in slots
    )
    lines += ["", ("来源产物（不改写）：" if zh else "Source artifacts (unchanged):"), ""]
    for p in group.get("links", []):
        rel = Path(os.path.relpath(p, root)).as_posix()
        lines.append(f"- [{Path(p).name}](<{rel}>)")
    if group.get("error"):
        lines += ["", "```json", json.dumps(group["error"], ensure_ascii=False, indent=2), "```"]
    lines += [
        "",
        (
            "激发温度不是电子温度；路径不是置信区间。"
            if zh
            else "Excitation temperature is not electron temperature; "
            "paths are not confidence intervals."
        ),
        "",
    ]
    return "\n".join(lines)


def _reports(root: Path, state: dict[str, Any]) -> None:
    for group in state["groups"]:
        folder = root / "groups" / group["alias"]
        folder.mkdir(parents=True, exist_ok=True)
        slots = [s for s in state["slots"] if s["group_alias"] == group["alias"]]
        for lang in ("zh", "en"):
            (folder / f"overview.{lang}.md").write_text(
                _group_report(folder, group, slots, lang == "zh"), encoding="utf-8"
            )
    for lang in ("zh", "en"):
        zh = lang == "zh"
        lines = [
            "# " + ("多物理组分析队列" if zh else "Multi-physical-group analysis queue"),
            "",
            ("运行状态：" if zh else "Execution state: ") + state["status"],
            "",
            "```mermaid",
            "flowchart LR",
            " A[Predeclared groups] --> B[Budget admission]",
            " B --> C[Sequential isolated groups]",
            " C --> D[Saved summaries / failures]",
            " D --> E[Bilingual reports / coverage CSV]",
            "```",
            "",
            "| Group | Mode | Split | Processing state |",
            "|---|---|---|---|",
        ]
        lines.extend(
            f"| {g['alias']} | {g['mode']} | {g['source_split']} | {g['status']} |"
            for g in state["groups"]
        )
        lines += ["", ("分组概览：" if zh else "Group overviews:"), ""]
        lines.extend(
            f"- [{g['alias']}](groups/{g['alias']}/overview.{lang}.md)" for g in state["groups"]
        )
        for label, value in (
            ("预算准入 / Admission envelope", state["reservation"]),
            ("实际新增计数 / New counts", state["counts"]),
            ("声明覆盖 / Declared coverage", state["coverage"]),
        ):
            lines += [
                "",
                "## " + label,
                "",
                "```json",
                json.dumps(value, ensure_ascii=False, indent=2),
                "```",
            ]
        lines += [
            "",
            (
                "预算是预执行工作量准入，不是墙钟或操作系统限流；复用历史不计入新增计算。"
                "覆盖仅为声明物理组和状态库存，不汇总跨仪器 χ² 为精度，不合并训练／测试划分。"
                if zh
                else "Budget is pre-execution admission, not wall-time or OS throttling. "
                "Saved history is not charged. Coverage is a declared group/status inventory, "
                "not accuracy or continuous-domain coverage. "
                "No pooled cross-instrument chi-square or train/test merging."
            ),
            "",
            "[CSV](coverage.csv) / [State](analysis-queue.state.json) / "
            "[Manifest](analysis-queue.manifest.json)",
            "",
        ]
        (root / f"analysis-queue.{lang}.md").write_text("\n".join(lines), encoding="utf-8")
    columns = (
        "group_alias",
        "source_physical_group",
        "source_split",
        "profile_id",
        "arm",
        "fit_status",
        "sensitivity_status",
        "path_status",
        "point_count",
        "point_status_counts",
        "error",
    )
    with (root / "coverage.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for s in state["slots"]:
            writer.writerow(
                {
                    k: json.dumps(s[k], ensure_ascii=False)
                    if isinstance(s.get(k), dict)
                    else s.get(k)
                    for k in columns
                }
            )


def run_analysis_queue(config_path: str | Path, directory: str | Path) -> Path:
    plan = prepare_queue(config_path)
    root = flow._resolve(Path(directory).absolute())
    if root.exists():
        raise FileExistsError("queue runs once; choose a new directory")
    if any(
        root.is_relative_to(Path(p)) or Path(p).is_relative_to(root)
        for p in plan["protected_directories"]
    ) or any(Path(r["path"]).is_relative_to(root) for r in plan["source_bindings"]):
        raise ValueError("queue output overlaps registered input/source roots")
    inputs.check_sources(plan["source_bindings"])
    root.mkdir(parents=True, exist_ok=False)
    (root / "analysis-queue.plan.json").write_bytes(_canonical(plan) + b"\n")
    (root / "queue.claim.json").write_bytes(
        _canonical(dict(claimed_at_utc=_now(), no_auto_resume=True)) + b"\n"
    )
    state: dict[str, Any] = dict(
        method=METHOD,
        schema_version="1.0.0",
        directory=str(root),
        queue_id=plan["config"]["queue_id"],
        status="running",
        started_at_utc=_now(),
        budget=plan["config"]["budget"],
        reservation=plan["reservation"],
        errors=[],
        groups=[
            dict(
                alias=e["alias"],
                mode=e["mode"],
                source_directory=e["source_directory"],
                source_physical_group=e["source_physical_group"],
                source_split=e["source_split"],
                status="pending",
                error=None,
                execution_started=False,
            )
            for e in plan["groups"]
        ],
        slots=[
            dict(
                _unavailable(c, e["alias"]),
                source_physical_group=e["source_physical_group"],
                source_split=e["source_split"],
            )
            for e in plan["groups"]
            for c in e["contracts"]
        ],
    )
    start = perf_counter()
    external = list(plan["source_bindings"])
    _state_write(root, state)
    try:
        for entry, row in zip(plan["groups"], state["groups"], strict=True):
            if entry["mode"] == "pipeline":
                prior = [g for g in state["groups"] if g.get("execution_started", False)]
                known = all(
                    g.get("execution_counts", {}).get("counts_complete", False)
                    and not g.get("envelope_breached", False)
                    for g in prior
                )
                within = all(
                    sum(g.get("execution_counts", {}).get(k, 0) for g in prior)
                    + entry["reservation"][k]
                    <= state["budget"][b]
                    for k, b in zip(COUNT_KEYS, BUDGET_KEYS, strict=True)
                )
                if not known or not within:
                    row.update(
                        status="skipped_budget_uncertainty",
                        error=dict(
                            type="BudgetUncertainty",
                            message="new compute blocked; saved groups may continue",
                        ),
                        execution_counts=dict(
                            **zero_counts(), new_noise_draw_count=0, counts_complete=True
                        ),
                    )
                    state["errors"].append(dict(group_alias=row["alias"], error=row["error"]))
                    for slot in state["slots"]:
                        if slot["group_alias"] == row["alias"]:
                            slot["error"] = row["error"]
                    _state_write(root, state)
                    continue
            row["status"] = "running"
            _state_write(root, state)
            target = None
            try:
                inputs.check_sources(entry["source_bindings"])
                target = (
                    root / "groups" / row["alias"] / "bundle"
                    if entry["mode"] == "pipeline"
                    else None
                )
                if target is not None:
                    row["execution_started"] = True
                    row["source_directory"] = str(target)
                    flow.run_analysis_pipeline(entry["pipeline_config"], target)
                saved = read_group(entry, target)
                if (saved["source_physical_group"], saved["source_split"]) != (
                    entry["source_physical_group"],
                    entry["source_split"],
                ):
                    raise ValueError("group identity changed after preflight")
                expected = {(s["profile_id"], s["arm"]) for s in entry["contracts"]}
                found = [(s["profile_id"], s["arm"]) for s in saved["slots"]]
                if set(found) != expected or len(found) != len(expected):
                    raise ValueError("group lost or duplicated predeclared fit slots")
                for slot in state["slots"]:
                    if slot["group_alias"] == row["alias"]:
                        match = next(
                            s
                            for s in saved["slots"]
                            if (s["profile_id"], s["arm"]) == (slot["profile_id"], slot["arm"])
                        )
                        slot.update(match)
                row.update(
                    stages=saved["stages"],
                    links=saved["links"],
                    source_errors=saved.get("errors", []),
                )
                external.extend(
                    r for r in saved["source_bindings"] if not Path(r["path"]).is_relative_to(root)
                )
                if entry["mode"] == "pipeline":
                    row["execution_counts"] = saved["counts"]
                    if saved["status"] == "interrupted":
                        raise KeyboardInterrupt("single-group pipeline interrupted")
                    if not saved["counts"].get("counts_complete", False):
                        raise ValueError(
                            "incomplete new-work accounting; budget compliance unknown"
                        )
                    if any(saved["counts"][k] > entry["reservation"][k] for k in COUNT_KEYS):
                        row["envelope_breached"] = True
                        raise ValueError("recorded work exceeds declared envelope")
                if saved["status"] != "completed":
                    raise ValueError(
                        "saved pipeline failed/interrupted: " + json.dumps(saved.get("errors", []))
                    )
                row["status"] = "completed" if entry["mode"] == "pipeline" else "reused"
            except Exception as error:
                if entry["mode"] == "pipeline" and "execution_counts" not in row:
                    row["execution_counts"] = dict(
                        **zero_counts(),
                        new_noise_draw_count=0,
                        counts_complete=not row["execution_started"],
                    )
                    if row["execution_started"] and target is not None:
                        try:
                            partial = flow.inspect_analysis_bundle(target)
                            row["execution_counts"] = partial.get("counts", row["execution_counts"])
                            row["source_errors"] = partial.get("errors", [])
                        except (OSError, ValueError, KeyError) as capture_error:
                            row["count_capture_error"] = dict(
                                type=type(capture_error).__name__, message=str(capture_error)
                            )
                row.update(
                    status="failed", error=dict(type=type(error).__name__, message=str(error))
                )
                state["errors"].append(dict(group_alias=row["alias"], error=row["error"]))
                for slot in state["slots"]:
                    if slot["group_alias"] == row["alias"] and slot["fit_status"] == "unavailable":
                        slot["error"] = row["error"]
            _state_write(root, state)
        state["status"] = (
            "completed"
            if all(g["status"] in {"completed", "reused"} for g in state["groups"])
            else "completed_with_failures"
        )
    except BaseException as error:
        state["status"] = (
            "interrupted" if isinstance(error, (KeyboardInterrupt, SystemExit)) else "failed"
        )
        state["errors"].append(dict(type=type(error).__name__, message=str(error)))
        for row in state["groups"]:
            if row["status"] in {"pending", "running"}:
                row.update(
                    status="interrupted_unavailable",
                    error=dict(type=type(error).__name__, message=str(error)),
                )
                for slot in state["slots"]:
                    if slot["group_alias"] == row["alias"]:
                        slot["error"] = row["error"]
    bound = flow._bindings(external, verify=False)
    # Keep each group's original binding identity, even when a later check detects drift.
    for row, entry in zip(state["groups"], plan["groups"], strict=True):
        try:
            inputs.check_sources(entry["source_bindings"])
        except (OSError, ValueError) as error:
            row.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
            state["errors"].append(dict(group_alias=row["alias"], error=row["error"]))
            if state["status"] == "completed":
                state["status"] = "completed_with_failures"
    try:
        inputs.check_sources(bound)
    except (OSError, ValueError) as error:
        state["errors"].append(dict(type=type(error).__name__, message=str(error)))
        if state["status"] == "completed":
            state["status"] = "completed_with_failures"
    state.update(
        completed_at_utc=_now(),
        duration_s=perf_counter() - start,
        coverage=_coverage(state),
        counts=_counts(state),
    )
    _state_write(root, state)
    _reports(root, state)
    manifest = dict(
        schema_version="1.0.0",
        method=METHOD,
        status=state["status"],
        state_sha256=file_sha256(root / STATE),
        output_hashes=_inventory(root),
        source_bindings=bound,
        coverage=state["coverage"],
        counts=state["counts"],
        reservation=state["reservation"],
        retry_policy="exclusive_directory_sequential_no_retry_or_resume",
        truth_policy="no_truth_selection_initialization_or_scoring",
    )
    (root / MANIFEST).write_bytes(_canonical(manifest) + b"\n")
    return root


def inspect_analysis_queue(directory: str | Path) -> dict[str, Any]:
    root = flow._resolve(Path(directory).absolute())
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
        raise ValueError("queue state identity/checksum mismatch")
    return state


def verify_analysis_queue(directory: str | Path) -> dict[str, Any]:
    """Hash, inventory and saved-count checks only; no fitting or scientific replay."""
    root = flow._resolve(Path(directory).absolute())
    state, manifest = inspect_analysis_queue(root), _read(root / MANIFEST)
    plan = _read(root / "analysis-queue.plan.json")
    if (
        manifest["method"] != METHOD
        or manifest["status"] != state["status"]
        or manifest["state_sha256"] != file_sha256(root / STATE)
        or manifest["output_hashes"] != _inventory(root)
    ):
        raise ValueError("queue manifest/state/output identity mismatch")
    if (
        _counts(state) != state["counts"]
        or _coverage(state) != state["coverage"]
        or manifest["counts"] != state["counts"]
        or manifest["coverage"] != state["coverage"]
        or manifest["reservation"] != state["reservation"]
    ):
        raise ValueError("queue count/coverage mismatch")
    expected = [
        (e["alias"], c["profile_id"], c["arm"]) for e in plan["groups"] for c in e["contracts"]
    ]
    if [(s["group_alias"], s["profile_id"], s["arm"]) for s in state["slots"]] != expected or [
        g["alias"] for g in state["groups"]
    ] != [g["alias"] for g in plan["groups"]]:
        raise ValueError("queue lost or reordered planned groups/slots")
    inputs.check_sources(manifest["source_bindings"])
    return state
