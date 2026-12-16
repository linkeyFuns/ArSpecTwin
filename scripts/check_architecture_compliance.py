"""Emit and enforce the V0.9 architecture consistency report."""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import inspect
import json
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from fastapi.routing import APIRoute, APIRouter
from starlette.routing import BaseRoute
from typer.main import get_command

from arspectwin.cli import app as cli
from arspectwin.simulate.authoritative_entries import AUTHORITATIVE_TASK_ENTRIES
from arspectwin.simulate.capability_registry import CAPABILITY_REGISTRY
from arspectwin.simulate.scientific_spec import (
    PHYSICAL_QUANTITY_DICTIONARY,
    SCIENTIFIC_PRESETS,
    ScientificModelSpec,
)
from backend.main import app
from backend.virtual_lab import SWEEP_AXIS_BY_MODEL, VirtualCapabilitiesResponse
from backend.workbench_cli import execute as execute_cli
from backend.workbench_operations import WORKBENCH_OPERATIONS
from scripts.audit_v09_inventory import cli_leaves, python_inventory, rest_inventory
from scripts.generate_openapi_types import OUTPUT, generate

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend/src"
REGISTRY = ROOT / "docs/v09_compatibility_registry.json"
FROZEN_CONTRACT = "7a450905fba892d1a7f920458a69256384c46160"
WORKSPACES = ["科学模拟", "光谱分析", "虚拟实验", "数据与结果", "实验与系统"]
REQUIRED_TASKS = frozenset({
    "population_kinetics", "physical_spectrum", "virtual_observation", "line_id_and_fit",
    "parameter_inversion", "batch_virtual_experiments", "artifact_persistence_and_replay",
})


def _git_blob(path: Path) -> str:
    raw = path.read_bytes()
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()


def _source_body_covered(
    function: Callable[..., object], executed: dict[str, set[int]],
) -> bool:
    path = Path(inspect.getfile(function)).resolve()
    candidates = executed.get(path.relative_to(ROOT).as_posix(), set())
    if not candidates:
        return False
    _, start = inspect.getsourcelines(function)
    tree = ast.parse(path.read_bytes())
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        if node.name != function.__name__ or not start <= node.lineno <= start + 10:
            continue
        body = node.body[1:] if ast.get_docstring(node) is not None else node.body
        return any(
            any(line in candidates for line in range(statement.lineno, statement.end_lineno + 1))
            for statement in body if statement.end_lineno is not None
        )
    return False


def _coverage_data(path: Path) -> dict[str, set[int]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {
        Path(key).as_posix(): set(measurement["executed_lines"])
        for key, measurement in payload["files"].items()
    }


def _uses_operation(handler: Callable[..., object], operation: object) -> bool:
    return any(
        handler.__globals__.get(name) is operation for name in handler.__code__.co_names
    )


def _post_handlers(
    routes: Iterable[BaseRoute], prefix: str = "",
) -> Iterator[tuple[str, Callable[..., object]]]:
    for route in routes:
        if isinstance(route, APIRoute):
            if "POST" in route.methods:
                yield prefix + route.path, route.endpoint
            continue
        # FastAPI versions with lazy inclusion retain the original router and its prefix.
        original = getattr(route, "original_router", None)
        if isinstance(original, APIRouter):
            yield from _post_handlers(original.routes, prefix + route.include_context.prefix)


def audit(coverage_path: Path | None) -> dict[str, Any]:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    schema = app.openapi()
    paths = schema["paths"]
    schemas = schema["components"]["schemas"]
    rest_operations = rest_inventory()["operations"]
    navigation = (FRONTEND / "workspaces/navigation.ts").read_text(encoding="utf-8")
    nav_ids = set(re.findall(r"\bid: '([^']+)'", navigation))
    top_names = re.findall(r"id: '[^']+', label: '([^']+)', views:", navigation)
    checks: dict[str, dict[str, Any]] = {}

    def check(key: str, errors: list[str], **facts: object) -> None:
        checks[key] = {"status": "failed" if errors else "passed", "errors": errors, **facts}

    scientific_fields = set(ScientificModelSpec.model_fields)
    preset_ids = {entry.preset_id for entry in SCIENTIFIC_PRESETS}
    capability_ids = {entry.preset_id for entry in CAPABILITY_REGISTRY}
    capability_schema = schemas["VirtualCapabilitiesResponse"]
    contract_id = _git_blob(ROOT / "src/arspectwin/spectra/contract_v2.py")
    contract_errors = []
    if contract_id != FROZEN_CONTRACT:
        contract_errors.append("冻结 SpectrumV2 内容身份变更")
    if scientific_fields != set(schemas["ScientificModelSpec"]["properties"]):
        contract_errors.append("ScientificModelSpec 与已公开 Schema 的字段不同")
    if preset_ids != capability_ids or len(CAPABILITY_REGISTRY) != len(capability_ids):
        contract_errors.append("模型预设未逐项绑定唯一能力")
    check("科学模型契约", contract_errors, frozen_spectrum_v2=contract_id, presets=len(preset_ids))

    entries = {entry.field_name: entry for entry in PHYSICAL_QUANTITY_DICTIONARY}
    quantity_errors = []
    if len(entries) != len(PHYSICAL_QUANTITY_DICTIONARY):
        quantity_errors.append("物理量出现重复定义")
    if any(not (entry.unit and entry.definition and entry.domain) for entry in entries.values()):
        quantity_errors.append("物理量缺单位、定义或适用域")
    if not set(SWEEP_AXIS_BY_MODEL.values()) <= entries.keys():
        quantity_errors.append("批量扫描参数未登记物理量定义")
    if "physical_quantities" not in capability_schema["properties"] or (
        VirtualCapabilitiesResponse().physical_quantities != PHYSICAL_QUANTITY_DICTIONARY
    ):
        quantity_errors.append("能力接口未消费同一物理量字典")
    check("物理量权威定义", quantity_errors, quantity_count=len(entries))

    candidates = [
        sorted(path.rsplit(":", 2)[0] + ":" + path.rsplit(":", 2)[-1] for path in group)
        for group in python_inventory()["identical_function_body_candidates"]
    ]
    allowed = [set(group) for group in registry["registered_duplicate_groups"]]
    unregistered = [
        " / ".join(group) for group in candidates if not any(set(group) <= item for item in allowed)
    ]
    check("重复计算候选", unregistered, candidate_count=len(candidates))

    task_errors = []
    task_ids: set[str] = set()
    for task in AUTHORITATIVE_TASK_ENTRIES:
        route = task.authoritative_rest_entry.split()[0]
        if task.task_id in task_ids or not task.operations or any(
            task.operation(op.__name__) is not op for op in task.operations
        ):
            task_errors.append(f"{task.task_id} 缺少唯一可执行入口")
        if route not in paths or task.authoritative_frontend_tab not in nav_ids:
            task_errors.append(f"{task.task_id} 缺少现行 REST 或工作区入口")
        task_ids.add(task.task_id)
    if task_ids != REQUIRED_TASKS:
        task_errors.append("科研算子登记与必需的七类任务不一致")
    if {operation.task_id for operation in WORKBENCH_OPERATIONS} != REQUIRED_TASKS:
        task_errors.append("应用入口登记与必需的七类任务不一致")
    handlers = dict(_post_handlers(app.routes))
    commands = set()
    for operation in WORKBENCH_OPERATIONS:
        endpoint = handlers.get(operation.rest_path)
        if (
            "post" not in paths.get(operation.rest_path, {})
            or endpoint is None
            or not _uses_operation(endpoint, operation)
        ):
            task_errors.append(f"REST {operation.rest_path} 未调用已登记应用用例")
        if operation.command in commands or not _uses_operation(execute_cli, operation):
            task_errors.append(f"命令行 {operation.command} 未调用唯一已登记应用用例")
        commands.add(operation.command)
    check("权威调用入口", task_errors, tasks=sorted(task_ids), commands=sorted(commands))

    declarations_match = OUTPUT.is_file() and OUTPUT.read_bytes() == generate().encode()
    check("OpenAPI 与 TypeScript", [] if declarations_match else [
        "生成文件与当前后端 Schema 不同，请重新生成并提交",
    ], operations=len(rest_operations))

    shell = (FRONTEND / "App.tsx").read_text(encoding="utf-8")
    expected_archives = registry["archive_views"]
    current_components = [
        *sorted((FRONTEND / "workspaces").rglob("*.ts*")),
        *(FRONTEND / "components" / f"{name}.tsx" for name in (
            "VirtualInstrumentLab", "DiagnosticsWorkbench", "TransientMolecularWorkbench",
            "BroadbandArISimulator", "LineFit", "ExperimentInterface", "Portals",
        )),
        FRONTEND / "App.tsx",
    ]
    nav_errors = []
    if top_names != WORKSPACES or set(expected_archives) & nav_ids:
        nav_errors.append("一级导航与五个工作区定义不一致，或暴露了历史项目")
    for path in current_components:
        body = path.read_text(encoding="utf-8")
        if re.search(r"\bfetch\s*\(", body):
            nav_errors.append(f"未通过共享客户端：{path.relative_to(ROOT).as_posix()}")
        if re.search(r"from ['\"][^'\"]*/types(?:/legacy/[^'\"]*|/index)?['\"]", body):
            nav_errors.append(f"当前工作区引用历史类型：{path.relative_to(ROOT).as_posix()}")
    if re.search(r"components/(?:M1|M2|SyntheticRun|SpectrumPreview|SceneLab)", shell):
        nav_errors.append("主工作区直接挂载兼容页面")
    check("前端历史入口边界", nav_errors, workspaces=top_names)

    dependency = subprocess.run(
        [sys.executable, "-m", "scripts.audit_package_imports", "--check"],
        check=False, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    dependency_summary = next(
        (line for line in dependency.stdout.splitlines() if line.startswith("modules=")), "",
    )
    dependency_errors = []
    if dependency.returncode:
        dependency_errors = dependency.stderr.strip().splitlines() or ["依赖守卫退出异常"]
    check("依赖方向", dependency_errors, inventory=dependency_summary)
    cycles = [line for line in dependency.stdout.splitlines() if "_cycles=" in line]
    check("循环依赖", dependency_errors, historical_scc=cycles)

    live_routes = {f"{item['method']} {item['path']}" for item in rest_operations}
    live_cli = set(cli_leaves(get_command(cli)))
    archives = (FRONTEND / "legacy/ResearchArchive.tsx").read_text(encoding="utf-8")
    actual_archives = {
        key: "B" if role == "archive" else "C"
        for key, role in re.findall(r"id: '([^']+)', label: '[^']+', category: '([^']+)'", archives)
    }
    compat_errors = [
        *sorted(set(registry["compatibility_operations"]) - live_routes),
        *sorted(set(registry["preserved_cli_commands"]) - live_cli),
    ]
    if actual_archives != expected_archives:
        compat_errors.append("历史归档与兼容工具清单不匹配")
    for task in AUTHORITATIVE_TASK_ENTRIES:
        for adapter in (*task.registered_reference_entries, *task.compat_adapters):
            module, _, member = adapter.partition("::")
            if importlib.util.find_spec(module) is None:
                compat_errors.append(f"已登记的兼容模块缺失：{module}")
            elif member and not hasattr(importlib.import_module(module), member):
                compat_errors.append(f"已登记的兼容成员缺失：{adapter}")
    check("兼容实现登记", compat_errors, archive_views=len(actual_archives),
          rest_operations=len(registry["compatibility_operations"]),
          cli_leaves=len(registry["preserved_cli_commands"]))

    if coverage_path is None:
        checks["任务测试覆盖"] = {"status": "not_run", "errors": []}
    elif not coverage_path.is_file():
        check("任务测试覆盖", [f"缺少本次测试的覆盖报告 {coverage_path.name}"])
    else:
        covered = _coverage_data(coverage_path)
        measured = {
            task.task_id: [
                op.__name__ for op in task.operations if _source_body_covered(op, covered)
            ]
            for task in AUTHORITATIVE_TASK_ENTRIES
        }
        applications = {
            entry.command: _source_body_covered(entry.operator, covered)
            for entry in WORKBENCH_OPERATIONS
        }
        check(
            "任务测试覆盖", [
                *(task for task, executed in measured.items() if not executed),
                *(command for command, executed in applications.items() if not executed),
            ],
            coverage_source=coverage_path.name, covered_operations=measured,
            application_entry_coverage=applications,
        )

    return {"baseline": registry["source_commit"], "checks": checks}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coverage-json", type=Path, help="Coverage.py JSON from the test run.")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "docs/reports")
    args = parser.parse_args()
    report = audit(args.coverage_json)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    prefix = args.output_dir / "architecture-compliance"
    prefix.with_suffix(".json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n",
    )
    lines = ["# V0.9 架构一致性报告", "", f"审计基线 `{report['baseline']}`。", "",
             "| 检查 | 结果 |", "|---|---|"]
    for name, result in report["checks"].items():
        lines.append(f"| {name} | {result['status']} |")
    for name, result in report["checks"].items():
        if result["errors"]:
            lines.extend(["", f"## {name}", "", *(f"- {error}" for error in result["errors"])])
    lines.extend([
        "",
        "测试覆盖统计每类科研任务中已执行的权威函数体。跳过记录与执行环境见测试报告。",
        "",
        "指标与已登记循环依赖见 [JSON 报告](architecture-compliance.json)。",
        "",
    ])
    prefix.with_suffix(".md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    failed = [name for name, result in report["checks"].items() if result["status"] == "failed"]
    print(f"Architecture checks: {len(report['checks'])}; failed: {len(failed)}")
    if failed:
        parser.exit(1, "Failed architecture checks: " + ", ".join(failed) + "\n")


if __name__ == "__main__":
    main()
