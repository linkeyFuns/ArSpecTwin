# R3.2 架构治理与代码仓库整理报告

- 分支：`chore/r3-2-architecture-consolidation`
- 起始基线：`main @ 1c052d0`（PR #81 已合并）
- 冻结契约：`src/arspectwin/spectra/contract_v2.py` git blob `7a450905fba892d1a7f920458a69256384c46160`
- 软件版本元数据：`0.9.3`（按 Check 14 守卫保持不变）
- 科学红线：默认模型保持 `crv12_306state`，未修改任何物理公式、常数、冻结数据集或 `EXP-AR-v1.0.0` 实验门禁。

## 1. 负责人确认的四项决策

| 决策项 | 结论 | 落实位置 |
| --- | --- | --- |
| 1A 软件许可元数据 | 统一为 MIT（代码与第三方原子数据许可完全分离） | `pyproject.toml`、`README.md`、`docs/provenance/DATA_LICENSES.md` |
| 2 历史文档归档 | R2 之前历史记录逐字节只读迁入 `docs/history/` | `TASKS.md`、`tasks/plan.md`、`tasks/todo.md`、`docs/project_status.zh.md` |
| 3A 数据分层口径 | D0 原始 / D1 标准化 / D2 模型专属 / D3 计算派生，外部验证独立 | [ADR-0031](decisions/ADR-0031-autonomous-cr-kernel-data-layers-and-external-verification.md)、[R4_DATA_PROVENANCE_WORKFLOW.zh.md](R4_DATA_PROVENANCE_WORKFLOW.zh.md) |
| 4A Web 启动分离 | 默认仅检查完整 `frontend/dist`（`index.html` + `assets/`），显式 `--setup` / `--build` 才安装构建 | `src/arspectwin/web.py`、`Start-ArSpecTwin-Fullstack.ps1` |

## 2. 整理前后核心指标对比

| 指标 | 整理前 (`1c052d0`) | 整理后 (R3.2) | 说明 |
| --- | --- | --- | --- |
| `src/arspectwin/cli.py` | 4,866 行（201 命令） | ~84 行（薄入口） | 保留普通文件以满足历史归档字节校验，子命令拆入 `src/arspectwin/cli_commands/`（14 个领域文件） |
| `backend/virtual_lab.py` | 3,164 行（42 方法） | 928 行（外观协调器） | 拆出 `virtual_lab_schemas.py`、`virtual_lab_cache.py`、`virtual_lab_synthesis.py`、`virtual_lab_observation.py`、`virtual_lab_archive.py` |
| `backend/routers/scene_lab.py` | 638 行（32 路由） | 24 行（路由汇聚） | 拆出 `scene_lab_virtual.py`、`scene_lab_sweep.py`、`scene_lab_coupled_cr.py`、`scene_lab_cr_research.py`、`scene_lab_deps.py` |
| `frontend/src/hooks/workbenchState.ts` | 1,651 行 | 30 行（薄重导出） | 拆出 `types/workbenchState.ts`（164 行）、`state/workbenchReducer.ts`（693 行）、`controllers/workbenchController.ts`（881 行） |
| 模块级循环依赖 (`module_cycles`) | 6 组 | **2 组** | 消除 L1 `kinetics.closure <-> reduced` 等 4 组环，棘轮白名单同步收缩 |
| 包级强连通分量 (`package_cycles`) | 1 组（6 包 SCC） | 1 组（6 包 SCC） | 历史 M1 管线依赖，见 §3 |
| 核心管理文档体积（4 份） | ~1,342 KB | **~42 KB**（-96.9%） | R2 之前历史逐字节只读归档至 `docs/history/`，零信息丢失 |
| `scripts/r4_audit_model_sources.py` | 硬编码 `MODEL_IDS` / `KNOWN_SOURCES` | 声明式配置驱动 | 从 `configs/models/cr_source_rights_v1.0.0.json` 与 `cr_model_registry_v1.0.0.json` 读取 |

## 3. 剩余 2 组历史模块环与 6 包 SCC 说明

本轮安全消除了 4 组模块级环（`kinetics.closure <-> reduced`、`identifiability.m1_width_profile_figures <-> run`、`infer.m1_planned_exposure_atlas <-> figures`、`platform.m1_archive_readers <-> m1_session_archive`），并收紧了 `scripts/audit_package_imports.py::HISTORICAL_CYCLIC_IMPORTS`。

保留的 2 组历史模块环与 6 包 SCC 均为历史 M1 学习/批处理管线：

1. 12 模块 M1 学习环（`datasets.m1_*` / `infer.m1_operating_recovery` / `learn.m1_*` / `simulate.m1_joint_design` / `simulate.m1_operating_sweep`）：强耦合六参数顺序 `PARAMETER_ORDER` 与冻结学习/评估协议，本轮不做高风险强拆。
2. 4 模块 M1 场景对比环（`platform.m1_saved_comparison` / `platform.m1_scenario_browser` / `simulate.m1_scenario_batch` / `simulate.m1_scenario_batch_report`）：历史批处理门户与只读浏览器互引，且多处源码路径被显式绑定用于完整性校验（`m1_scenario_browser.py:230`、`m1_scenario_batch.py:155`、`m1_scenario_batch_report.py:302`），故保留于棘轮白名单。

上述两环继续受 `audit_package_imports.py --check` 棘轮守卫保护，严禁新增任何环或边扩张。

## 4. 历史资产分类与工程卫生评估

- 全库分类清单见 [R3_2_REPOSITORY_INVENTORY.json](R3_2_REPOSITORY_INVENTORY.json)（v2 真实静态引用扫描，246.5 KB），覆盖 `scripts/`（241 直属文件：Active 36 / Research 205）、`workflows/`（223 直属文件：Active 57 / Research 121 / Legacy 45，单列 31 个 `serve*.py`）及根启动脚本，记录 `src`/`tests`/`scripts_workflows`/`docs` 引用数、打包绑定与兼容注册表绑定。
- 数据层与外部验证契约固化：`src/arspectwin/atomic/data_hub/models.py` 增加 `DataLayer`（D0–D3）与 `data_layer_for_asset_layer`（与质量等级/许可正交）；新增薄契约 [external_verification.py](../src/arspectwin/simulate/external_verification.py) 强隔离 `solver_verification`（禁止同数据宣称真实性）、`model_comparison` 与 `experimental_validation`。
- 按 [ADR-0032](decisions/ADR-0032-legacy-entry-lifecycle-and-retirement-gates.md)，本轮**未删除**任何 `workflows/serve*.py` 或 `pyproject.toml` `[tool.setuptools.data-files]` 绑定文件（`planned_exposure_jobs.py`、`serve_exposure_browser.py`、`m1_exposure_job_bundle.py`，受 `tests/test_local_code_wheel.py` 强校验）。
- **Ruff 目标版本**：已由 `py311` 升至 `py312`；保留 `ignore = ["UP040", "UP046", "UP047"]` 以避免 R3.2 对既有泛型/类型别名执行不安全的 PEP 695 运行时语法改动。
- **CI 后端测试评估**：`.github/workflows/ci.yml` 中 `pytest tests/test_backend_*.py -q` 作为快速失败冒烟步骤，紧随其后的全量过滤 pytest 生成 `v09-coverage.json` 供 Check 15 覆盖率门禁使用；两者均保留，不从覆盖率运行中排除后端测试（同时受 `tests/test_engineering_configuration.py` 锁定）。

## 5. 本地科研验收与 CI 边界

普通 CI（无本地授权数据）绿灯**不替代**以下本地科研验收：

- 冻结模型逐过程来源审计：`.venv/Scripts/python.exe -m scripts.r4_audit_model_sources --asset-root <asset_root> --out <out_dir>`
- 真实 McElroy45 CLI/API/Web 三端一致性：`arspec cr-research` 与显式资产根 E2E
- 依赖本地原始/处理/报告产物的 pytest marker：`local_reports`、`local_raw_data`、`local_processed_data`、`requires_pwsh`、`requires_prepared_venv`

## 6. 契约零漂移与验证摘要

- CLI 命令树对比：`201 == 201`（参数、类型、required 与 short_help 完全一致）
- OpenAPI Schema SHA-256：`e361854a61fec7ccb2d90e90fc79d3615ab10ca23dc83f179f62d200d217e53d`（50 paths，零漂移）
- 代表性数值回归基线：`ar_i`（`sha256:1456209b...`）与 `n2_sps`（`sha256:86091647...`）逐字节零漂移
- 冻结 `contract_v2.py` git blob：`7a450905fba892d1a7f920458a69256384c46160`（未变动）
- 架构守卫与检查：`ruff check .`（`py312`）0 错误、`mypy src backend` 0 错误（570 文件）、`audit_package_imports --check` 通过（`module_cycles` 6 → 2）、`check_architecture_compliance --coverage-json` **19/19 通过（Check 15 为真实 `measured` 模式，应用入口覆盖 16/16）**、`verify_textbook.py` 通过。
- 全量 CI 等价过滤 pytest：初轮 **4,058 passed, 40 skipped, 429 deselected**；定位并修复全部 3 处兼容性回归（`r4_audit_model_sources.py` 默认参数、`backend/virtual_lab_observation.py` 去掉 `TYPE_CHECKING` 反向导入、`scene_lab.py` 重导出 `load_cr_research_model`/`run_cr_research_spectrum`）后，复跑受影响全集全部通过。
- 前端全量验证：`npm run lint` 0 warnings / 0 errors；`npm run build` 通过；`npm test` 43 passed；Playwright E2E **18 passed, 1 skipped**（唯一 skip 为需显式 CLI 环境变量的 `strict` 项）。
- 本地真实冻结资产 R4 来源审计：`scripts/r4_audit_model_sources.py` 在 4 套冻结模型上实测通过（`crv12_306state` 18,483、`crv13_m10_explicit_560` 260,071、`crv13_mcelroy45_explicit_560` 260,089、`crv13_mcelroy250_internal_ar2` 62,236 过程；单独记录，不计入普通 CI）。
