# V0.16 前端同步更新：通用物种恢复、只读科研工作流与归档详情

日期：2026-12-21。分支：`feat/frontend-sync-v014-v016`（基于 `codex/v015-species-agnostic @ c3fbffb`；PR #47 与 #46 均未合入 `main`）。本轮只补前后端同步、薄路由/服务封装、只读展示与浏览器验收；未修改核心物理公式、常数、默认假设、数值算法、科学容差、科学门禁或冻结契约 `contract_v2.py`（blob `7a450905fba892d1a7f920458a69256384c46160`），未下载/导入受限真实数据，全部验证为原创合成夹具（E3/接口 E0）。

## 1. 改动范围

### 1.1 通用物种全链路前端一致性（V0.15/V0.16）

- `SourceResultView.tsx` 增加只读来源/适用边界面板：`evidence_level`、`charge_residual_m3`、目录 ID、目录来源与审查/许可/适用域状态、`explicit_limitations`、`missing_physics` 与非自洽/合成声明；`experimental_validation=false` 明示。
- `ResultsWorkspace.tsx` 对源谱/观测归档新增“查看归档详情”，只读展示 `result_summary`（`evidence_level`、`charge_residual_m3`、`missing_physics`、`scientific_scope`、`review_status`、目录 ID）及 `scientific_spec.species_catalog` 来源/审查状态；保留既有“恢复配置”、归档下载与冷重放。
- `backend/virtual_lab.py::archived_configuration` 从归档 `result.json` 严格解析只读 `ArchivedResultSummary`（拒绝非有限 JSON 常量；损坏按 409 处理），不修改旧归档字节；旧归档无结果字段时保持可选缺省。
- 前端未新增任何元素专用页面、导航或平行配置模型；Al/Cu 等物种仍通过同一“科学模拟”模板入口与统一结果/归档面板呈现。

### 1.2 光谱分析：通用物种单组分合成恢复

- 核心：复用既有 `simulate/species_recovery.py::recover_species_boltzmann_component`（仅复用 `fit_bounded_wls` 与通用正演，不新增求解器/算法）。
- 后端：`backend/diagnostics_engine.py` 新增 `SpeciesRecoveryRequest/Response` 与 `run_species_recovery`；`POST /api/diagnostics/species-recovery`（`backend/routers/diagnostics.py`），返回严格 `response_model`，包含真值/初值/拟合值、状态、拒诊原因、`evidence_level`（E3/E2）、`synthetic_test_only`、显式限制、`experimental_validation=false`、`scientific_validation=not_validated`。
- 治理：注册到 `ScientificTaskRegistry` 的 `parameter_inversion` 任务、`WORKBENCH_OPERATIONS`（`SPECIES_RECOVERY`）、`workbench_cli.py`（`species-recovery`）与 `scripts/check_architecture_compliance.py::REQUIRED_BINDINGS`，REST/CLI 共用同一用例。
- 前端：`AnalysisWorkspace.tsx` 新增“通用物种合成恢复”页签（`SpeciesRecoveryPanel.tsx`），从当前 `ScientificModelSpec` 动态读取可用 `boltzmann_upper_column` 组分与目录来源；结果区显式展示 `synthetic_recovery_only_E3`（或已准入 E2 限制）、证据等级、合成/来源限制、拒诊原因与阻塞原因；`workbenchState.ts` 增加请求序列号防乱序与配置修改即时失效（draft 编辑、ScientificModelSpec 更新均使旧恢复结果 stale/清空）。

### 1.3 实验与系统 / 数据与结果：只读研究准备与六阶段科研工作流

- 新增 `backend/research_interface.py` 薄适配层，仅委托 `research_preparation.py` / `research_workflow.py`：
  - `GET /api/experiment/research-preparation/status`：只读接口边界、阶段清单、三软件职责、E0/E3 证据与 `experimental_validation=false`；明确 `offline_adf_parsers_exposed=false`。
  - `POST /api/experiment/research-preparation/inspect`：仅仓库相对 POSIX 路径；拒绝绝对路径、`..`、反斜杠、盘符与符号链接/Windows junction；校验哈希绑定准备包，返回报告、阻塞缺失原因与光谱摘要（不返回数组/宿主机绝对路径）。
  - `POST /api/run/research-workflow/report`：只读执行六阶段归一化工作流（不注入诊断回调，未配置诊断时如实返回 `not_configured`/`blocked`），逐阶段返回状态、详情、比较残差与阻塞原因；不写原始文件、不归档。
  - `POST /api/run/research-workflow/validate-archive`：仓库相对路径校验工作流证据归档，严格 JSON（拒绝 `NaN`/`Infinity` 与非标准常量），返回脱敏摘要。
- `backend/main.py` 为 `RequestValidationError` 增加严格 JSON 安全错误处理器：含 `NaN`/`Infinity` 的请求稳定返回 422，不会因错误响应序列化非有限输入而 500。
- 数据/路径错误按 `docs/backend_error_codes.zh.md`：路径穿越/非法路径/请求结构错误 422；缺失文件/数据损坏/哈希不匹配/篡改/非严格 JSON 409；缺标定/缺授权/未配置诊断等科学准备阻塞以 200 返回显式状态与原因。
- 前端：`ResultsWorkspace.tsx` 新增“科研工作流（只读）”页签（`ResearchWorkflowPanel.tsx`），支持准备包校验、工作流报告阶段/阻塞展示与归档校验；`SystemWorkspace.tsx` 展示只读科研准备接口边界状态。`adf_parsers.py` 保持离线，不暴露到 Web UI。

### 1.4 前端交互与构建收口

- 新恢复诊断使用请求序号与 spec 版本检查，乱序/过期响应不覆盖新状态；模型/草稿修改即时失效旧诊断结果。
- `CoupledCRWorkbench.tsx` 将“取消请求”改为“停止等待（忽略响应）”，状态文案明确后端计算可能仍在运行、仅忽略客户端等待响应；同步更新 Playwright 用例，避免误导为终止后端计算。
- 重新执行生产构建 `frontend/dist/`，与当前源码同步（dist 保持本地构建产物边界）。

## 2. 验证结果

本轮实际执行（本地 Windows Python 3.13，2026-12-21；全部在项目 `.venv` 下）：

| 检查 | 结果 |
|---|---|
| `python -m scripts.generate_openapi_types --check` | 通过（与后端 schema 一致） |
| `python -m ruff check .` | All checks passed |
| `python -m mypy src backend` | 508 文件无问题 |
| `python -m scripts.audit_package_imports --check` | 通过（508 模块、128 包边；既有包环/模块环未新增） |
| `python -m scripts.check_architecture_compliance` | 19 项守卫 `failed: 0` |
| `python -m arspectwin.verify` | 通过（含后端 43 passed、Ruff/mypy、前端 lint/build） |
| `pytest tests/test_backend_*.py tests/test_v016_frontend_sync.py -q` | 46 passed |
| 相关回归（registry/research/species/authoritative entries） | 37 passed |
| 前端 `npm run lint` | 0 warning / 0 error（44 files） |
| 前端 `npm test` | 24 passed |
| 前端 `npm run build` | 通过 |
| 前端 `npm run test:e2e` | 11 passed（新增通用物种结果/归档详情/恢复 E2E 与只读科研准备/工作流 E2E，均 0 控制台/网络错误断言） |
| `python docs/textbook/verify_textbook.py` | 通过（0 断链、0 缺失锚点） |
| `git rev-parse HEAD:src/arspectwin/spectra/contract_v2.py` | `7a450905fba892d1a7f920458a69256384c46160`（未变） |

新增/修改测试覆盖：物种恢复 REST 成功、CLI 同用例、非法物种/非通用模型 422、`NaN` 请求 422、已准入 reviewed 来源 E2 边界；研究准备路径穿越/盘符/反向斜杠/符号链接或 junction 拒绝、缺标定阻塞 200、哈希不匹配 409、工作流未配置诊断阻塞、理论数组配对与 NaN 422、归档篡改/非严格 JSON 409、缺文件 409；前端新增恢复状态失效/乱序接口行为测试与 E2E。

## 3. 科学边界与未闭合风险

- 未修改已验证物理公式、常数、默认假设、求解算法、科学容差、实验门禁与冻结契约；`EXP-AR-v1.0.0` 保持 `PAUSED / BLOCKED`、层 D `BLOCKED`、`m2_eedf` `unreviewed`、`AR_COUPLED_CR_READINESS=blocked`。
- 全部新增输入/夹具为原创合成数据；通用物种恢复仅声明 E3（合成）或 E2（已准入来源仍非实验验证），不宣称 E4–E6；没有真实原子/碰撞数据或实验标定导入。
- 本地未执行完整未过滤全量 pytest 与带覆盖率 CI 迁移实测（本轮按任务要求执行后端定向/回归、前端与 E2E）；远端 CI/独立只读复审与推送/合并等待负责人授权。
- 归档详情摘要读取失败（非严格 JSON/损坏）按 409 拒绝；旧归档若缺少 `result_summary` 字段则显示为缺省而不伪造。

## 4. 回滚

本轮全部改动位于任务分支 `feat/frontend-sync-v014-v016`，各提交可独立回退；核心计算库与 `contract_v2.py` 未改。前端 `frontend/dist/` 为本地构建产物，可由源码重新构建；不涉及受限数据或受管运行归档改写。
