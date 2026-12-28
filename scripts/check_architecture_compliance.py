"""V0.9.1 automated 15-check architecture compliance guard and report generator.

Enforces Section 9 of the V0.9.1 architecture consolidation specification using
AST inspection, FastAPI APIRoute introspection, call-graph / dependency checks,
OpenAPI/TypeScript byte comparison, and frontend boundary scans.

Emits:
  - docs/reports/v091-architecture-compliance.json
  - docs/reports/v091-architecture-compliance.md
  - docs/reports/architecture-compliance.json (CI compatibility mirror)
  - docs/reports/architecture-compliance.md   (CI compatibility mirror)
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import inspect
import json
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable, Iterable, Iterator
from functools import partial
from pathlib import Path
from textwrap import dedent
from typing import Any

from fastapi.routing import APIRoute, APIRouter
from starlette.routing import BaseRoute

from arspectwin.simulate.authoritative_entries import AUTHORITATIVE_TASK_ENTRIES
from arspectwin.simulate.capability_registry import (
    CAPABILITY_REGISTRY,
    evaluate_scientific_compatibility,
)
from arspectwin.simulate.dispatcher import ALL_OPERATOR_KEYS
from arspectwin.simulate.parameter_consumption import (
    OPERATOR_PARAMETER_CONSUMPTION_MATRIX,
)
from arspectwin.simulate.scientific_spec import (
    PHYSICAL_QUANTITY_DICTIONARY,
    PRESET_TEMPLATE_DESCRIPTORS,
    SCIENTIFIC_PRESETS,
    ScientificModelSpec,
    build_preset_scientific_spec,
)
from arspectwin.simulate.task_registry import SCIENTIFIC_TASK_REGISTRY
from backend.main import app
from backend.virtual_lab import (
    SWEEP_AXIS_BY_MODEL,
    VirtualCapabilitiesResponse,
    VirtualLabService,
    virtual_lab_service,
)
from backend.workbench_cli import CLI_COMMANDS
from backend.workbench_operations import WORKBENCH_OPERATIONS
from scripts.audit_v09_inventory import python_inventory, rest_inventory
from scripts.generate_openapi_types import OUTPUT, generate

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend" / "src"
REGISTRY = ROOT / "docs" / "v09_compatibility_registry.json"
FROZEN_CONTRACT = "7a450905fba892d1a7f920458a69256384c46160"
EXPECTED_VERSION = "0.9.3"
WORKSPACES = ["氩 CR 模拟", "参数扫描与模型对照", "光谱分析", "数据与结果", "系统与高级功能"]

REQUIRED_BINDINGS: dict[str, tuple[str, str]] = {
    "synthesize-spec": ("physical_spectrum", "/api/scene-lab/virtual/spec/synthesize"),
    "synthesize": ("physical_spectrum", "/api/scene-lab/virtual/synthesize"),
    "observe-spec": ("virtual_observation", "/api/scene-lab/virtual/spec/observe"),
    "observe": ("virtual_observation", "/api/scene-lab/virtual/observe"),
    "identify-lines": ("line_id_and_fit", "/api/diagnostics/identify-lines"),
    "fit-line": ("line_id_and_fit", "/api/diagnostics/fit-line"),
    "synthetic-study": ("parameter_inversion", "/api/diagnostics/synthetic-study"),
    "molecular-study": ("parameter_inversion", "/api/diagnostics/molecular-study"),
    "sweep": ("batch_virtual_experiments", "/api/scene-lab/virtual/sweep"),
    "replay": ("artifact_persistence_and_replay", "/api/scene-lab/virtual/runs/{run_id}/replay"),
    "sweep-replay": (
        "artifact_persistence_and_replay",
        "/api/scene-lab/virtual/sweeps/{run_id}/replay",
    ),
    "coupled-cr-simulate": (
        "coupled_cr_synthetic_workbench", "/api/scene-lab/virtual/coupled-cr/simulate",
    ),
    "coupled-cr-scan": (
        "coupled_cr_synthetic_workbench", "/api/scene-lab/virtual/coupled-cr/scan",
    ),
    "coupled-cr-sensitivity": (
        "coupled_cr_synthetic_workbench", "/api/scene-lab/virtual/coupled-cr/sensitivity",
    ),
    "coupled-cr-joint": (
        "coupled_cr_synthetic_workbench", "/api/scene-lab/virtual/coupled-cr/joint",
    ),
    "coupled-cr-replay": (
        "coupled_cr_synthetic_workbench",
        "/api/scene-lab/virtual/coupled-cr/runs/{run_id}/replay",
    ),
}
REQUIRED_TASKS = frozenset(task for task, _ in REQUIRED_BINDINGS.values()) | {"population_kinetics"}

RETIRED_API_PREFIXES = (
    "/api/workbench-v07/",
    "/api/broadband/",
    "/api/m1/",
    "/api/m2/",
    "/api/portals",
    "/api/fit/line",
    "/api/spectrum/preview",
    "/api/scene-lab/status",
    "/api/scene-lab/run",
    "/api/scene-lab/runs",
    "/api/run/execute",
    "/api/run/validate-artifact",
    "/api/run/backup",
    "/api/run/restore",
)

RETIRED_BACKEND_IMPORTS = frozenset(
    {
        "backend.broadband_ar_i",
        "backend.m1_demo_hub",
        "backend.m1_exposure",
        "backend.m1_prediction",
        "backend.m1_recovery",
        "backend.m1_recovery_sim",
        "backend.m1_research",
        "backend.m1_simulator",
        "backend.m2_mechanism",
        "backend.m2_mixing",
        "backend.m2_nodes",
        "backend.m2_retrieval",
        "backend.m2_saved",
        "backend.m2_simulator",
        "backend.portal_manager",
        "backend.scene_lab",
        "backend.transient_molecular_workbench",
    }
)

REQUIRED_V091_TESTS = (
    "tests/test_v091_scientific_model_spec.py",
    "tests/test_v091_task_registry_and_dispatch.py",
    "tests/test_v091_scientific_regressions.py",
    "tests/test_v091_history_archives.py",
    "tests/test_v091_run_management.py",
    "tests/test_v092_p0_contract_closure.py",
    "tests/test_v092_p1_governance_and_guards.py",
    "frontend/tests/workbench.behavior.test.ts",
)

DEPRECATED_FLAT_ENDPOINTS = (
    "/api/scene-lab/virtual/check-compatibility",
    "/api/scene-lab/virtual/synthesize",
    "/api/scene-lab/virtual/observe",
)

MANUAL_SCIENTIFIC_REVIEW_ITEMS = [
    {
        "id": "MSR-01",
        "scope": "Ar I / Ar II Boltzmann 与 A1/A2/A3 宽波段展宽自吸收",
        "reason": "静态守卫无法代替跨温度/压力/光程的物理极值与谱线能量守恒复核",
        "evidence": (
            "scripts.check_forward_replay (v03 5/5 精确复现) "
            "+ test_v091_scientific_regressions"
        ),
    },
    {
        "id": "MSR-02",
        "scope": "M2 CR (Maxwellian) vs 非 Maxwellian 查表 EEDF (Klein-Rosseland)",
        "reason": "两种 EEDF 求解器数学内核不同；tabulated_eedf 仍保持 unreviewed 审查态",
        "evidence": "arspectwin.kinetics.temperature_rate_bundle + test_v06_m2_eedf_scenes",
    },
    {
        "id": "MSR-03",
        "scope": "N₂ SPS Hund (b) 近似 vs 精确 3x3 ³Π 三重态参考谱与 T_rot 反演",
        "reason": "需人工核验高分辨仪器 (< 0.25 nm) 下的三重态分裂与温度反演偏差界限",
        "evidence": (
            "arspectwin.infer.molecular_recovery "
            "+ test_v08_r4_entries_and_dependency_guard"
        ),
    },
    {
        "id": "MSR-04",
        "scope": "EXP-AR-v1.0.0 实验数据与 G2/标定审批门禁",
        "reason": "保持只读隔离 (PAUSED / BLOCKED)，不得由自动化重构解除实验标定门禁",
        "evidence": "backend.experiment_interface + /api/experiment/status",
    },
]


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


def _calls_operation(handler: Callable[..., object], operation: object) -> bool:
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and handler.__globals__.get(node.func.id) is operation
        for node in ast.walk(ast.parse(dedent(inspect.getsource(handler))))
    )


def _post_handlers(
    routes: Iterable[BaseRoute], prefix: str = "",
) -> Iterator[tuple[str, Callable[..., object]]]:
    for route in routes:
        if isinstance(route, APIRoute):
            if "POST" in route.methods:
                yield prefix + route.path, route.endpoint
            continue
        original = getattr(route, "original_router", None)
        if isinstance(original, APIRouter):
            yield from _post_handlers(original.routes, prefix + route.include_context.prefix)


def _all_api_paths(routes: Iterable[BaseRoute], prefix: str = "") -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for route in routes:
        if isinstance(route, APIRoute):
            for method in sorted(route.methods or ()):
                found.append((method, prefix + route.path))
            continue
        original = getattr(route, "original_router", None)
        if isinstance(original, APIRouter):
            found.extend(_all_api_paths(original.routes, prefix + route.include_context.prefix))
    return found


def _ast_class_locations(class_name: str) -> list[str]:
    locations: list[str] = []
    for root in (ROOT / "src", ROOT / "backend"):
        for path in sorted(root.rglob("*.py")):
            tree = ast.parse(path.read_bytes(), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and node.name == class_name:
                    locations.append(f"{path.relative_to(ROOT).as_posix()}:{node.lineno}")
    return locations


def _ast_imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    return imported


def _ast_imports_symbol(path: Path, symbol: str) -> bool:
    tree = ast.parse(path.read_bytes(), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(
            alias.name == symbol for alias in node.names
        ):
            return True
    return False


def audit(coverage_path: Path | None) -> dict[str, Any]:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    schema = app.openapi()
    paths = schema["paths"]
    schemas = schema["components"]["schemas"]
    rest_operations = rest_inventory()["operations"]
    checks: dict[str, dict[str, Any]] = {}

    def check(key: str, errors: list[str], **facts: object) -> None:
        checks[key] = {"status": "failed" if errors else "passed", "errors": errors, **facts}

    # 1. ScientificModelSpec uniqueness
    spec_defs = _ast_class_locations("ScientificModelSpec")
    c01_errors: list[str] = []
    if len(spec_defs) != 1 or not spec_defs[0].startswith(
        "src/arspectwin/simulate/scientific_spec.py:"
    ):
        c01_errors.append(
            f"ScientificModelSpec 必须唯一定义于 scientific_spec.py，实测 {spec_defs}"
        )
    if set(ScientificModelSpec.model_fields) != set(schemas["ScientificModelSpec"]["properties"]):
        c01_errors.append("ScientificModelSpec 与 OpenAPI Schema 属性不一致")
    check("01_scientific_model_spec_uniqueness", c01_errors, definitions=spec_defs)

    # 2. Physical quantity dictionary uniqueness
    entries = {entry.field_name: entry for entry in PHYSICAL_QUANTITY_DICTIONARY}
    c02_errors: list[str] = []
    if len(entries) != len(PHYSICAL_QUANTITY_DICTIONARY):
        c02_errors.append("物理量字典存在重复字段定义")
    if any(not (entry.unit and entry.definition and entry.domain) for entry in entries.values()):
        c02_errors.append("存在缺少单位、定义或适用域的物理量条目")
    if not set(SWEEP_AXIS_BY_MODEL.values()) <= entries.keys():
        c02_errors.append("存在未在物理量字典登记的扫描轴")
    if VirtualCapabilitiesResponse().physical_quantities != PHYSICAL_QUANTITY_DICTIONARY:
        c02_errors.append("能力接口与核心物理量字典不一致")
    check("02_physical_quantity_uniqueness", c02_errors, quantity_count=len(entries))

    # 3. Separation of Scientific Model vs Preset
    c03_errors: list[str] = []
    built_presets: list[str] = []
    for desc in PRESET_TEMPLATE_DESCRIPTORS:
        try:
            built = build_preset_scientific_spec(desc.template_id)
            if not isinstance(built, ScientificModelSpec):
                c03_errors.append(f"预设 {desc.template_id} 未产出 ScientificModelSpec")
            built_presets.append(desc.template_id)
        except Exception as err:
            c03_errors.append(f"预设 {desc.template_id} 构建失败: {err}")
    if len(built_presets) < 8:
        c03_errors.append("预设模板数量不足")
    check("03_model_vs_preset_separation", c03_errors, template_count=len(built_presets))

    # 4. Capability Registry completeness & dispatcher operator coverage
    preset_ids = {entry.preset_id for entry in SCIENTIFIC_PRESETS}
    capability_ids = {entry.preset_id for entry in CAPABILITY_REGISTRY}
    registered_ops = set(virtual_lab_service.dispatcher.registered_keys())
    c04_errors: list[str] = []
    if preset_ids != capability_ids or len(CAPABILITY_REGISTRY) != len(capability_ids):
        c04_errors.append("CAPABILITY_REGISTRY 未覆盖全部模型族或存在重复")
    expected_ops = set(ALL_OPERATOR_KEYS)
    if registered_ops != expected_ops:
        c04_errors.append(
            f"ScientificTaskDispatcher 算子未完整注册：{sorted(expected_ops - registered_ops)}"
        )
    check(
        "04_capability_registry_completeness",
        c04_errors,
        presets=len(preset_ids),
        operators=sorted(registered_ops),
    )

    # 5. Authoritative task execution binding
    c05_errors: list[str] = []
    task_ids: set[str] = set()
    reg_task_ids = set(SCIENTIFIC_TASK_REGISTRY.task_ids())
    for task in AUTHORITATIVE_TASK_ENTRIES:
        if task.task_id in task_ids or not task.operations or any(
            task.operation(op.__name__) is not op for op in task.operations
        ):
            c05_errors.append(f"{task.task_id} 缺少唯一可执行核心算子")
        if task.authoritative_rest_entry:
            route = task.authoritative_rest_entry.split()[0]
            if route not in paths:
                c05_errors.append(f"{task.task_id} 的权威 REST 路由 {route} 未注册")
        elif task.task_id != "population_kinetics":
            c05_errors.append(f"{task.task_id} 缺少权威 REST 路由绑定")
        task_ids.add(task.task_id)
    if task_ids != REQUIRED_TASKS or reg_task_ids != REQUIRED_TASKS:
        c05_errors.append(
            "SCIENTIFIC_TASK_REGISTRY / AUTHORITATIVE_TASK_ENTRIES 与必需任务集不一致"
        )
    check("05_authoritative_task_execution_binding", c05_errors, tasks=sorted(task_ids))

    # 6. REST / CLI use-case unity
    c06_errors: list[str] = []
    bindings = {
        entry.command: (entry.task_id, entry.rest_path) for entry in WORKBENCH_OPERATIONS
    }
    if bindings != REQUIRED_BINDINGS or len(bindings) != len(WORKBENCH_OPERATIONS):
        c06_errors.append("WORKBENCH_OPERATIONS 绑定与权威 REST/CLI 清单不一致")
    if set(CLI_COMMANDS) != REQUIRED_BINDINGS.keys():
        c06_errors.append("workbench_cli.CLI_COMMANDS 与 WORKBENCH_OPERATIONS 不一致")
    handlers = dict(_post_handlers(app.routes))
    for operation in WORKBENCH_OPERATIONS:
        endpoint = handlers.get(operation.rest_path)
        if (
            "post" not in paths.get(operation.rest_path, {})
            or endpoint is None
            or not _calls_operation(endpoint, operation)
        ):
            c06_errors.append(
                f"REST {operation.rest_path} 未通过已登记用例 {operation.command} 执行"
            )
        command_handler = CLI_COMMANDS.get(operation.command)
        if (
            not isinstance(command_handler, partial)
            or not command_handler.args
            or command_handler.args[0] is not operation
        ):
            c06_errors.append(f"CLI {operation.command} 未通过同一已登记用例执行")
    check("06_rest_cli_use_case_unity", c06_errors, commands=sorted(bindings))

    # 7 & 8. Python L0-L6 dependency direction + circular dependency ratchet
    dependency = subprocess.run(
        [sys.executable, "-m", "scripts.audit_package_imports", "--check"],
        check=False, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    dependency_summary = next(
        (line for line in dependency.stdout.splitlines() if line.startswith("modules=")), "",
    )
    c07_errors: list[str] = []
    if dependency.returncode:
        c07_errors.extend(dependency.stderr.strip().splitlines() or ["依赖方向守卫退出异常"])
    for py_path in sorted((ROOT / "backend").rglob("*.py")):
        bad_imports = _ast_imported_modules(py_path) & RETIRED_BACKEND_IMPORTS
        if bad_imports:
            c07_errors.append(
                f"{py_path.relative_to(ROOT).as_posix()} 引用已退役模块: {sorted(bad_imports)}"
            )
    check("07_python_dependency_direction", c07_errors, inventory=dependency_summary)

    cycles = [line for line in dependency.stdout.splitlines() if "_cycles=" in line]
    c08_errors = dependency.stderr.strip().splitlines() if dependency.returncode else []
    check("08_circular_dependency_ratchet", c08_errors, historical_scc=cycles)

    # 9. Frontend legacy entry boundary (strictly 5 workspaces, zero legacy dir/labels)
    c09_errors: list[str] = []
    nav_file = FRONTEND / "app" / "navigation" / "workspaces.ts"
    if not nav_file.is_file():
        c09_errors.append("缺少统一导航定义 frontend/src/app/navigation/workspaces.ts")
        top_names: list[str] = []
    else:
        nav_text = nav_file.read_text(encoding="utf-8")
        top_names = re.findall(r"label:\s*'([^']+)'", nav_text)
        if top_names != WORKSPACES:
            c09_errors.append(f"一级导航必须严格为五大科研工作区 {WORKSPACES}，实测 {top_names}")
    for forbidden in (
        FRONTEND / "legacy",
        FRONTEND / "App.tsx",
        FRONTEND / "workspaces" / "navigation.ts",
        FRONTEND / "types" / "legacy",
    ):
        if forbidden.exists():
            c09_errors.append(f"历史前端路径仍存在：{forbidden.relative_to(ROOT).as_posix()}")
    for ts_path in sorted(FRONTEND.rglob("*.ts*")):
        rel = ts_path.relative_to(ROOT).as_posix()
        body = ts_path.read_text(encoding="utf-8")
        if rel != "frontend/src/api/client.ts" and re.search(r"\bfetch\s*\(", body):
            c09_errors.append(f"存在绕过共享客户端的 fetch 调用：{rel}")
        if re.search(r"/api/(?:workbench-v07|m1|m2|broadband|portals)/", body):
            c09_errors.append(f"前端仍引用已退役 API 路径：{rel}")
    check("09_frontend_legacy_entry_boundary", c09_errors, workspaces=top_names)

    # 10. Frontend no duplicate scientific parameters or physics conversions
    c10_errors: list[str] = []
    forbidden_frontend_patterns = (
        (r"/api/scene-lab/virtual/synthesize\b", "调用旧版平铺合成端点"),
        (r"/api/scene-lab/virtual/observe\b", "调用旧版平铺观测端点"),
        (
            r"\b(?:const|let|var)\s+f_ion\s*=|\b[a-zA-Z_]\w*\s*/\s*\(\s*1(?:\.0)?\s*[+-]\s*[a-zA-Z_]\w*\s*\)",
            "前端复制电离度换算公式",
        ),
        (r"\bsyntheticDrive\b", "前端硬编码物理瞬态驱动生成器"),
    )
    for ts_path in sorted(FRONTEND.rglob("*.ts*")):
        rel = ts_path.relative_to(ROOT).as_posix()
        if rel == "frontend/src/api/generated/api.generated.ts":
            continue
        body = ts_path.read_text(encoding="utf-8")
        for pattern, desc in forbidden_frontend_patterns:
            if re.search(pattern, body):
                c10_errors.append(f"{rel}: {desc}")
    if not (FRONTEND / "app" / "providers" / "WorkbenchProvider.tsx").is_file():
        c10_errors.append("缺少统一前端状态提供者 WorkbenchProvider.tsx")
    check("10_frontend_no_duplicate_science_or_conversions", c10_errors)

    # 11. OpenAPI / TypeScript schema consistency
    declarations_match = OUTPUT.is_file() and OUTPUT.read_bytes() == generate().encode()
    check(
        "11_openapi_typescript_consistency",
        [] if declarations_match else ["api.generated.ts 与当前后端 OpenAPI Schema 不一致"],
        operations=len(rest_operations),
    )

    # 12. Retired API enforcement (live FastAPI APIRoute introspection)
    live_routes = _all_api_paths(app.routes)
    c12_errors: list[str] = []
    for method, route_path in live_routes:
        if any(route_path.startswith(prefix) for prefix in RETIRED_API_PREFIXES):
            c12_errors.append(f"已退役路由仍在运行：{method} {route_path}")
    check(
        "12_retired_api_enforcement",
        c12_errors,
        active_route_count=len(live_routes),
    )

    # 13. Duplicate scientific algorithm guard (AST + body fingerprint)
    c13_errors: list[str] = []
    for target_rel in (
        "src/arspectwin/simulate/m2_forward.py",
        "src/arspectwin/kinetics/transient_cr.py",
    ):
        if not _ast_imports_symbol(
            ROOT / target_rel, "build_maxwellian_temperature_rate_selection"
        ):
            c13_errors.append(
                f"{target_rel} 未消费统一的 build_maxwellian_temperature_rate_selection"
            )
    if not (ROOT / "src/arspectwin/infer/molecular_recovery.py").is_file():
        c13_errors.append("N₂ T_rot 反演核心算子未落位 L5 (arspectwin.infer.molecular_recovery)")
    candidates = [
        sorted(path.rsplit(":", 2)[0] + ":" + path.rsplit(":", 2)[-1] for path in group)
        for group in python_inventory()["identical_function_body_candidates"]
    ]
    allowed = [set(group) for group in registry["registered_duplicate_groups"]]
    for group in candidates:
        if not any(set(group) <= item for item in allowed):
            c13_errors.append("未登记重复函数体：" + " / ".join(group))
    # R1: active entries and core modules must not depend on historical private helpers.
    active_entries = (
        "scripts/crv1_run.py",
        "scripts/run_crv12_convergence.py",
        "scripts/run_crv12_release.py",
        "scripts/run_r11_architecture_closure.py",
        "scripts/run_crv13_spd_assembly.py",
        "scripts/run_crv13_analysis.py",
        "scripts/render_crv13_report.py",
        "scripts/run_crv13_m1_controls.py",
    )
    core_research_modules = (
        "src/arspectwin/atomic/state_roles.py",
        "src/arspectwin/simulate/cr_model_registry.py",
        "src/arspectwin/kinetics/atomic_dataset_solver.py",
        "src/arspectwin/kinetics/rate_evaluation.py",
        "src/arspectwin/simulate/cr_metrics.py",
        "src/arspectwin/spectra/cr_observables.py",
    )
    shared_helpers = {"ROOT", "new_run_dir", "write_csv", "write_json"}
    for rel in active_entries:
        path = ROOT / rel
        if not path.is_file():
            c13_errors.append(f"活跃科研入口缺失：{rel}")
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("scripts") and alias.name != "scripts.akd_common":
                        c13_errors.append(f"活跃科研入口导入历史脚本模块：{rel} <- {alias.name}")
                continue
            if not (isinstance(node, ast.ImportFrom) and node.module):
                continue
            if node.module.startswith("scripts") and node.module != "scripts.akd_common":
                c13_errors.append(f"活跃科研入口导入历史脚本模块：{rel} <- {node.module}")
            if node.module == "scripts.akd_common":
                names = {name.name for name in node.names}
                if not names <= shared_helpers:
                    c13_errors.append(f"活跃科研入口导入非共享工具：{rel}")
    for rel in core_research_modules:
        path = ROOT / rel
        if not path.is_file():
            c13_errors.append(f"核心科研模块缺失：{rel}")
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            else:
                continue
            if any(mod.startswith("scripts") for mod in modules):
                c13_errors.append(f"核心科研模块反向依赖历史脚本：{rel} <- {modules}")
    check(
        "13_duplicate_scientific_algorithm_guard",
        c13_errors,
        historical_registered_candidate_groups=len(candidates),
        active_research_entries=list(active_entries),
        core_research_modules=list(core_research_modules),
    )

    # 14. Run artifact contract consistency & frozen invariants
    c14_errors: list[str] = []
    contract_id = _git_blob(ROOT / "src/arspectwin/spectra/contract_v2.py")
    if contract_id != FROZEN_CONTRACT:
        c14_errors.append(f"冻结 SpectrumV2 契约发生变动：{contract_id}")
    if "UnifiedRunManifest" not in schemas:
        c14_errors.append("OpenAPI 缺少 UnifiedRunManifest 统一运行清单契约")
    if "/api/run/manifests/{kind}/{run_id}" not in paths:
        c14_errors.append("缺少统一运行清单查询端点 /api/run/manifests/{kind}/{run_id}")
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    if pyproject.get("project", {}).get("version") != EXPECTED_VERSION:
        c14_errors.append(f"pyproject.toml 版本号偏离目标值 {EXPECTED_VERSION}")
    # R1: registry model manifest references, identity and applicability consistency.
    registry_path = ROOT / "configs/models/cr_model_registry_v1.0.0.json"
    if not registry_path.is_file():
        c14_errors.append("缺少 CR 研究模型注册表")
    else:
        cr_registry = json.loads(registry_path.read_text(encoding="utf-8"))
        if cr_registry.get("schema_version") != "cr-model-registry/1":
            c14_errors.append("CR 模型注册表 schema_version 无效")
        model_ids = [m.get("model_id") for m in cr_registry.get("models", [])]
        if len(model_ids) != len(set(model_ids)):
            c14_errors.append("CR 模型注册表存在重复 model_id")
        if not {"crv12_306state", "crv1_164state"} <= set(model_ids):
            c14_errors.append("CR 模型注册表缺少当前候选或历史对照模型")
        for model in cr_registry.get("models", []):
            mid = model.get("model_id", "<unknown>")
            for ref_key in ("source_summary", "evidence_summary"):
                ref = model.get(ref_key)
                if ref and not (ROOT / ref).is_file():
                    c14_errors.append(f"模型 {mid} 的 {ref_key} 引用不存在：{ref}")
            roles = model.get("state_roles", {})
            low = roles.get("low_state_ids", [])
            explicit = roles.get("explicit_high_state_ids", [])
            superlevel = roles.get("high_superlevel_state_ids", [])
            all_roles = list(low) + list(explicit) + list(superlevel)
            ar1_count = model.get("ar1_level_count")
            if len(all_roles) != len(set(all_roles)) or len(set(all_roles)) != ar1_count:
                c14_errors.append(f"模型 {mid} 状态角色不互斥或未覆盖全部 Ar I 能级")
            if not model.get("asset_id"):
                c14_errors.append(f"模型 {mid} 未使用 asset_id 绑定可迁移数据清单")
            if "dataset_path" in model:
                c14_errors.append(f"模型 {mid} 仍含隐式 dataset_path，应通过数据清单解析")
        manifest_path = ROOT / "configs/models/cr_data_manifest_v1.0.0.json"
        if not manifest_path.is_file():
            c14_errors.append("缺少 CR 数据清单 configs/models/cr_data_manifest_v1.0.0.json")
        else:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest.get("schema_version") != "cr-model-data-manifest/1":
                c14_errors.append("CR 数据清单 schema_version 无效")
            assets = {a.get("asset_id"): a for a in manifest.get("assets", [])}
            for model in cr_registry.get("models", []):
                mid = model.get("model_id", "<unknown>")
                asset = assets.get(model.get("asset_id"))
                if asset is None:
                    c14_errors.append(f"模型 {mid} 未在数据清单登记")
                    continue
                if asset.get("dataset", {}).get("sha256") != model.get("dataset_sha256"):
                    c14_errors.append(f"模型 {mid} 数据清单哈希与注册表不一致")
                if not asset.get("canonical_relpath") or not asset.get("rebuild_commands"):
                    c14_errors.append(f"模型 {mid} 数据清单缺少迁移路径或重建命令")
                local_source = ROOT / str(asset.get("dataset", {}).get("local_source_path", ""))
                if local_source.is_file():
                    actual_sha = hashlib.sha256(local_source.read_bytes()).hexdigest()
                    if actual_sha != model.get("dataset_sha256"):
                        c14_errors.append(f"模型 {mid} 本地源数据集哈希与注册表不一致")
            candidate_asset = assets.get("crv12_306state", {})
            fac = candidate_asset.get("fac_provenance") or {}
            if not fac.get("fac_version") or not fac.get("fac_inputs") or not fac.get("rr_source"):
                c14_errors.append("crv12_306state 数据清单缺少 FAC 版本/输入/ RR 来源记录")
        candidate = next(
            (m for m in cr_registry.get("models", []) if m.get("model_id") == "crv12_306state"),
            {},
        )
        if candidate.get("evidence_summary") != "docs/CRV12_CONVERGENCE_SUMMARY.json":
            c14_errors.append("当前候选模型证据未绑定修正后的 CRV12_CONVERGENCE_SUMMARY.json")
        corrected_path = ROOT / "docs/CRV12_CONVERGENCE_SUMMARY.json"
        if corrected_path.is_file():
            corrected = json.loads(corrected_path.read_text(encoding="utf-8"))
            identity = corrected.get("model_identity", {}).get("dataset_sha256")
            if identity != candidate.get("dataset_sha256"):
                c14_errors.append("修正后收敛摘要与注册表模型数据集身份不一致")
            rows = corrected.get("domain_rows", [])
            if len(rows) != 12 or sum(1 for r in rows if r.get("converged")) != 6:
                c14_errors.append("修正后收敛摘要工况数或严格通过数与冻结基线 12/6 不一致")
            role_check = corrected.get("checks", {}).get(
                "role_manifest_high_states_include_explicit_144"
            )
            if not role_check:
                c14_errors.append("修正后收敛摘要未证明 144 个显式态纳入高态角色")
        else:
            c14_errors.append("缺少修正后收敛摘要 docs/CRV12_CONVERGENCE_SUMMARY.json")
        r11_path = ROOT / "docs/R11_ARCHITECTURE_CLOSURE_SUMMARY.json"
        if not r11_path.is_file():
            c14_errors.append("缺少 R1.1 架构收口摘要 docs/R11_ARCHITECTURE_CLOSURE_SUMMARY.json")
        else:
            r11 = json.loads(r11_path.read_text(encoding="utf-8"))
            r11_checks = r11.get("checks", {})
            if r11.get("status") != "PASS_RESEARCH_CANDIDATE" or not all(r11_checks.values()):
                c14_errors.append("R1.1 架构收口摘要未通过全部检查")
    check(
        "14_run_artifact_contract_consistency",
        c14_errors,
        frozen_spectrum_v2=contract_id,
        version=pyproject.get("project", {}).get("version"),
        cr_model_registry=str(registry_path.relative_to(ROOT)),
    )

    # 15. Scientific regression suite & optional coverage gate + manual review ledger
    c15_errors: list[str] = []
    for test_rel in REQUIRED_V091_TESTS:
        if not (ROOT / test_rel).is_file():
            c15_errors.append(f"缺少 V0.9.1 必需验证测试：{test_rel}")
    coverage_facts: dict[str, object] = {"coverage_mode": "static_presence_only"}
    if coverage_path is not None:
        if not coverage_path.is_file():
            c15_errors.append(f"缺少测试覆盖率文件：{coverage_path.name}")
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
            coverage_facts = {
                "coverage_mode": "measured",
                "coverage_source": coverage_path.name,
                "covered_operations": measured,
                "application_entry_coverage": applications,
            }
            for task_id, executed in measured.items():
                if not executed:
                    c15_errors.append(f"任务算子未在本次测试中被覆盖：{task_id}")
            for cmd, executed in applications.items():
                if not executed:
                    c15_errors.append(f"应用用例未在本次测试中被覆盖：{cmd}")
    check(
        "15_scientific_regression_and_manual_review",
        c15_errors,
        required_test_files=list(REQUIRED_V091_TESTS),
        manual_review_count=len(MANUAL_SCIENTIFIC_REVIEW_ITEMS),
        **coverage_facts,
    )

    # 16. Four-tier capability coverage domain integrity (V0.9.2 C01)
    c16_errors: list[str] = []
    for cap in CAPABILITY_REGISTRY:
        cat_lo, cat_hi = cap.catalog_coverage_nm
        exe_lo, exe_hi = cap.executable_coverage_nm
        val_lo, val_hi = cap.validated_coverage_nm
        if not (cat_lo <= exe_lo < exe_hi <= cat_hi):
            c16_errors.append(
                f"{cap.capability_id}: executable_coverage_nm={cap.executable_coverage_nm} "
                f"未包含于 catalog_coverage_nm={cap.catalog_coverage_nm}"
            )
        if not (exe_lo <= val_lo < val_hi <= exe_hi):
            c16_errors.append(
                f"{cap.capability_id}: validated_coverage_nm={cap.validated_coverage_nm} "
                f"未包含于 executable_coverage_nm={cap.executable_coverage_nm}"
            )
        if cap.diagnostic_coverage_nm is not None:
            d_lo, d_hi = cap.diagnostic_coverage_nm
            if not (exe_lo <= d_lo < d_hi <= exe_hi):
                c16_errors.append(
                    f"{cap.capability_id}: diagnostic_coverage_nm={cap.diagnostic_coverage_nm} "
                    f"未包含于 executable_coverage_nm={cap.executable_coverage_nm}"
                )
        if (
            cap.preset_id in ("ar_i", "ar_i_ar_ii")
            and cap.executable_coverage_nm != (190.0, 1150.0)
        ):
            c16_errors.append(
                f"{cap.capability_id}: Ar Boltzmann executable_coverage_nm 必须为 (190.0, 1150.0)，"
                f"实测 {cap.executable_coverage_nm}"
            )
    ar_probe_base = build_preset_scientific_spec("ar_i")
    ar_probe_oos = ar_probe_base.model_copy(
        update={
            "spectral_representation": ar_probe_base.spectral_representation.model_copy(
                update={"source_min_nm": 1200.0, "source_max_nm": 1300.0}
            )
        }
    )
    if evaluate_scientific_compatibility(ar_probe_oos).compatible:
        c16_errors.append("预检未拦截超出 Ar Boltzmann 可执行域的 1200-1300 nm 请求")
    check(
        "16_four_tier_coverage_domain_integrity",
        c16_errors,
        checked_capabilities=len(CAPABILITY_REGISTRY),
    )

    # 17. Operator parameter consumption matrix completeness & pre-flight gate (V0.9.2 C02)
    c17_errors: list[str] = []
    matrix_keys = [profile.operator_key for profile in OPERATOR_PARAMETER_CONSUMPTION_MATRIX]
    if len(matrix_keys) != len(set(matrix_keys)) or set(matrix_keys) != set(ALL_OPERATOR_KEYS):
        c17_errors.append(
            "OPERATOR_PARAMETER_CONSUMPTION_MATRIX 未完整覆盖全部 7 类算子或存在重复"
        )
    if (
        VirtualCapabilitiesResponse().operator_parameter_consumption
        != OPERATOR_PARAMETER_CONSUMPTION_MATRIX
    ):
        c17_errors.append("能力接口透出的 operator_parameter_consumption 与核心矩阵不一致")
    from arspectwin.simulate.capability_registry import (
        SYNTHETIC_COUPLED_CR_CAPABILITY,
        SYNTHETIC_COUPLED_CR_CAPABILITY_ID,
    )
    from arspectwin.simulate.coupled_cr_experiment import (
        COUPLED_CR_PARAMETER_CONTRACT,
    )
    synthetic_capability = SYNTHETIC_COUPLED_CR_CAPABILITY
    if synthetic_capability.get("registered_in") != (
        "arspectwin.simulate.capability_registry"
    ):
        c17_errors.append("合成耦合 CR 能力未登记到统一能力注册表")
    consumption = synthetic_capability.get("parameter_consumption", {})
    if not isinstance(consumption, dict) or set(consumption) != set(
        COUPLED_CR_PARAMETER_CONTRACT
    ):
        c17_errors.append("合成耦合 CR 参数消费未由统一参数契约生成")
    if SYNTHETIC_COUPLED_CR_CAPABILITY_ID not in str(synthetic_capability):
        c17_errors.append("合成耦合 CR 能力标识缺失")
    if _ast_imports_symbol(
        ROOT / "src/arspectwin/simulate/coupled_cr_synthetic.py",
        "SYNTHETIC_COUPLED_CR_CAPABILITY",
    ) is False:
        c17_errors.append("coupled_cr_synthetic 未复用统一能力注册表定义")
    unconsumed_probe = ar_probe_base.model_copy(
        update={
            "radiation_structure": ar_probe_base.radiation_structure.model_copy(
                update={"broadening_mode": "doppler_gas_temperature", "gaussian_sigma_m": 20.0e-12}
            )
        }
    )
    if evaluate_scientific_compatibility(unconsumed_probe).compatible:
        c17_errors.append("预检未拦截未被目标算子消费的参数 (doppler + gaussian_sigma_m)")
    check(
        "17_operator_parameter_consumption_matrix",
        c17_errors,
        operator_count=len(matrix_keys),
    )

    # 18. Parent run lineage & tamper verification guard (V0.9.2 C04)
    c18_errors: list[str] = []
    verify_fn = getattr(VirtualLabService, "_verify_parent_source_run", None)
    observe_entry_fn = getattr(VirtualLabService, "_observe_with_entry", None)
    if not callable(verify_fn) or not callable(observe_entry_fn):
        c18_errors.append("VirtualLabService 缺少 _verify_parent_source_run 或 _observe_with_entry")
    else:
        obs_tree = ast.parse(dedent(inspect.getsource(observe_entry_fn)))
        calls_verify = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "_verify_parent_source_run"
            for node in ast.walk(obs_tree)
        )
        if not calls_verify:
            c18_errors.append(
                "VirtualLabService._observe_with_entry 未调用 _verify_parent_source_run"
            )
    check("18_parent_run_lineage_verification_guard", c18_errors)

    # 19. Legacy flat endpoint deprecation governance (V0.9.2 C08)
    c19_errors: list[str] = []
    dep_registry = registry.get("deprecated_flat_endpoints", {})
    for ep in DEPRECATED_FLAT_ENDPOINTS:
        op_meta = paths.get(ep, {}).get("post")
        if op_meta is None:
            continue
        if op_meta.get("deprecated") is not True:
            c19_errors.append(f"遗留平铺端点 {ep} 未在 OpenAPI 中标记 deprecated=True")
        reg_entry = dep_registry.get(ep)
        if not isinstance(reg_entry, dict):
            c19_errors.append(f"v09_compatibility_registry.json 未登记遗留端点 {ep}")
            continue
        successor = reg_entry.get("successor")
        if not isinstance(successor, str) or successor not in paths:
            c19_errors.append(f"遗留端点 {ep} 的替代路由 {successor!r} 不在活跃 OpenAPI 路由中")
        if not reg_entry.get("sunset_phase"):
            c19_errors.append(f"遗留端点 {ep} 缺少明确下线阶段 sunset_phase")
        if reg_entry.get("frontend_usage_allowed") is not False:
            c19_errors.append(f"遗留端点 {ep} 必须声明 frontend_usage_allowed=false")
    for ts_path in sorted(FRONTEND.rglob("*.ts*")):
        rel = ts_path.relative_to(ROOT).as_posix()
        if rel == "frontend/src/api/generated/api.generated.ts":
            continue
        body = ts_path.read_text(encoding="utf-8")
        for ep in DEPRECATED_FLAT_ENDPOINTS:
            if ep in body:
                c19_errors.append(f"前端 {rel} 仍直接引用已弃用平铺端点 {ep}")
    check(
        "19_legacy_flat_endpoint_deprecation_governance",
        c19_errors,
        deprecated_flat_endpoints=list(DEPRECATED_FLAT_ENDPOINTS),
    )

    return {
        "schema_version": "v092_architecture_compliance/1",
        "baseline": "0246d5e",
        "checks": checks,
        "manual_scientific_review_items": MANUAL_SCIENTIFIC_REVIEW_ITEMS,
    }


def _render_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# ArSpecTwin V{EXPECTED_VERSION} 自动化架构合规报告（19 项守卫）",
        "",
        f"基线提交：`{report['baseline']}`；守卫总数：{len(report['checks'])} 项。",
        "",
        "| 编号与检查项 | 状态 | 关键摘要 |",
        "|---|---|---|",
    ]
    for name, result in report["checks"].items():
        summary_parts = [
            f"{k}={v}"
            for k, v in result.items()
            if k not in ("status", "errors", "covered_operations", "application_entry_coverage")
            and not isinstance(v, (list, dict))
        ]
        summary = ", ".join(summary_parts) if summary_parts else "ok"
        lines.append(f"| `{name}` | {result['status']} | {summary} |")

    for name, result in report["checks"].items():
        if result["errors"]:
            lines.extend(["", f"## 失败详情：{name}", ""])
            lines.extend(f"- {error}" for error in result["errors"])

    lines.extend(
        [
            "",
            "## 人工科学审查项（不可仅由静态守卫证明）",
            "",
            "| 编号 | 审查范围 | 人工审查原因 | 关联实测证据 |",
            "|---|---|---|---|",
        ]
    )
    for item in report["manual_scientific_review_items"]:
        lines.append(
            f"| {item['id']} | {item['scope']} | {item['reason']} | `{item['evidence']}` |"
        )
    lines.extend(
        [
            "",
            (
                "完整结构化指标见 "
                "[v091-architecture-compliance.json](v091-architecture-compliance.json)。"
            ),
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coverage-json", type=Path, help="Coverage.py JSON from the test run.")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "docs/reports")
    args = parser.parse_args()
    report = audit(args.coverage_json)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    json_text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    md_text = _render_markdown(report)
    for stem in ("v091-architecture-compliance", "architecture-compliance"):
        (args.output_dir / f"{stem}.json").write_text(json_text, encoding="utf-8", newline="\n")
        (args.output_dir / f"{stem}.md").write_text(md_text, encoding="utf-8", newline="\n")

    failed = [name for name, result in report["checks"].items() if result["status"] == "failed"]
    count = len(report["checks"])
    print(f"V{EXPECTED_VERSION} architecture checks: {count}; failed: {len(failed)}")
    if failed:
        parser.exit(1, "Failed architecture checks: " + ", ".join(failed) + "\n")


if __name__ == "__main__":
    main()
