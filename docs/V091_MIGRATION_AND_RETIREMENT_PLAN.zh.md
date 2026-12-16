# ArSpecTwin V0.9.1 架构迁移、历史退役与实施计划（V09.1-A）

编制日期：2026-12-16 · 基线：`main @ b2ea473` · 分支：`refactor/v091-architecture-consolidation`

本计划在 [科研能力总清单](V091_SCIENTIFIC_CAPABILITY_INVENTORY.zh.md) 与 [重复实现深度审计](V091_DUPLICATE_IMPLEMENTATION_AUDIT.zh.md) 的基础上，定义 V09.1-B 至 V09.1-H 的分阶段实施路线、精准退役清单、历史数据隔离方案、科学回归风险与工作量估算。

---

## 1. 分阶段提交路线图（Commit 1–9）

| Commit | 对应阶段 | 核心交付 | 主要改动范围 | 必过验证门禁 |
|---|---|---|---|---|
| **Commit 1** | `V09.1-A` | 全仓科研能力清单、重复实现审计、迁移与退役计划、任务登记 | `docs/V091_*.zh.md`、`TASKS.md`、`tasks/plan.md`、`tasks/todo.md` | `verify_textbook.py`、`ruff`、`mypy`、`audit_package_imports`、五组正演、74 项定向测试 |
| **Commit 2** | `V09.1-B` | `ScientificModelSpec` 权威化：`ScientificSynthesisRequest`、`TabulatedEEDFSpec`、扩展 A1/A2/A3 与 `air/vacuum` 支持、Preset 与 Model 严格分离、旧 `VirtualPhysicsRequest` 降级为显式迁移工具 | `src/arspectwin/simulate/scientific_spec.py`、`capability_registry.py`、`backend/virtual_lab.py`、`backend/routers/scene_lab.py`、等价迁移测试 | 等价性测试（全 8+1 预设旧请求 ↔ `ScientificModelSpec` 逐位一致）、`mypy strict` |
| **Commit 3** | `V09.1-C` | 统一可执行科研任务体系：`ScientificTaskDefinition` 合并 `AUTHORITATIVE_TASK_ENTRIES` 与 `WORKBENCH_OPERATIONS`，建立 `ScientificModelValidator` → `CapabilityResolver` → `ScientificTaskDispatcher` 显式注册分派，统一 REST/CLI/批处理入口 | 拟新增 `arspectwin.simulate.task_registry`、`arspectwin.simulate.dispatcher`，更新 `src/arspectwin/simulate/authoritative_entries.py`、`backend/workbench_operations.py`、`backend/workbench_cli.py` | 跨入口等价测试（REST vs CLI vs Python 用例逐项一致） |
| **Commit 4** | `V09.1-D` | 科研能力下沉与收敛：提取 L1 Maxwellian 速率装配助手、L6 公开 M2 源绑定器、瞬态与 Ar/N₂ 核心源谱用例、N₂ $T_{\mathrm{rot}}$ 跨模型反演用例、宽波段 A1/A2/A3 接入统一分派、扩展双轴扫描支持 M2/瞬态、解除 `virtual_lab.py` 对历史服务的全部反向依赖 | `src/arspectwin/kinetics/temperature_rate_bundle.py`、拟新增 `arspectwin.simulate.{m2_public_sources,transient_source}` 与 `arspectwin.infer.molecular_recovery`、`src/arspectwin/simulate/multispecies_scene.py`、`backend/{virtual_lab,diagnostics_engine,virtual_sweep}.py`、`scripts/virtual_sweep_reference.py` | 全 9 类科学模型正常/边界/极端/零贡献/收敛测试 + 五组冻结正演精确匹配 |
| **Commit 5** | `V09.1-E (API/契约)` | 统一 API 与数据契约：收口 `/api/simulation/*`（或统一 `/api/workbench/*` 与兼容说明）及 `/api/diagnostics/*`、OpenAPI 重新生成 TypeScript 契约、新增版本化只读历史归档读取器端点 | `backend/routers/`、拟新增 `backend.history_reader`、`scripts/generate_openapi_types.py`、`frontend/src/types/api.generated.ts` | OpenAPI/TS 一致性检查、`test_backend_*.py` |
| **Commit 6** | `V09.1-E (前端)` | 前端五大工作区彻底重构：重建 `app/`、`workspaces/{simulation,analysis,virtual-experiments,results,system}/`、`components/{spectrum,charts,forms,shared}/`、5 层统一状态管理（零重复参数、零物理换算、零阶段标签）、引入 Vitest + React Testing Library 行为测试 | `frontend/src/**`、`frontend/package.json` | `oxlint` 0 错、`tsc -b && vite build`、Vitest 覆盖五大工作区主流程 |
| **Commit 7** | `V09.1-F` | 历史页面与过时 API 正式退役：删除 30 个历史前端文件（含 `ResearchArchive.tsx`、M1/M2/D5/D6 旧页）、删除无外部依赖的旧计算 API（ `/api/workbench-v07/*`、`/api/scene-lab/{status,run,runs}`、`/api/broadband/ar-i/*`、`/api/spectrum/preview`、旧计算型 M1/M2 路由），保留历史数据版本化只读读取器 | 删除清单所列前端/后端/路由文件，同步清理测试与文档引用 | 全仓无断引用、`ruff`、`mypy`、历史归档冷读取测试 |
| **Commit 8** | `V09.1-G` | 统一科研运行管理：`RunManifest` + `ArtifactStore` 统一管理源谱、观测、诊断、扫描运行，建立 `parent_run_id` 谱↔观测↔诊断血缘关联，兼容只读历史 `runs/` 格式（不补齐推测值） | 拟新增统一 `run_store` 模块、`backend/workbench_run_index.py`、`virtual_lab_runs.py`、`virtual_sweep.py`、`diagnostics_engine.py` | 归档写入、防篡改 409、冷重放与历史格式只读测试 |
| **Commit 9** | `V09.1-H` | 自动化架构守卫（15 项 AST/路由/调用图/Schema/前端边界守卫）与全库回归验收，输出 `v091-architecture-compliance` JSON 与 Markdown 报告 | 升级 `scripts/check_architecture_compliance.py`、`.github/workflows/ci.yml`、拟新增 V0.9.1 架构与回归测试套件、生成 `docs/reports/` 下合规报告 | 全库 `ruff`、`mypy`、CI 等价 `pytest`、前端 lint/build/test、15 项守卫全绿 |

---

## 2. 目标核心契约设计摘要

### 2.1 统一科学模拟请求（`V09.1-B`）

用 `ScientificSynthesisRequest` 替代平铺 `VirtualPhysicsRequest` 作为权威入口：

- `scientific_spec: ScientificModelSpec`（唯一物理定义，覆盖物种构成、布居动力学、辐射结构含 A1 物理展宽/A3 连续谱/N₂ 耦合、A2 均匀平板传输、光谱表示含 `vacuum/air` 及范围；`ReducedCRSteadyPopulationSpec` 新增可选 `eedf_distribution: TabulatedEEDFSpec` ）；
- `numerical_options: NumericalSynthesisOptions`（源网格采样 FWHM、可选刚性 ODE 容差、高分辨率截断控制）；
- `persistence_options: PersistenceOptions`（ `save_artifacts: bool`、标签等）。

四层概念严格分离：
- **Scientific Preset**：后端模板工厂 `build_preset_scientific_spec(preset_id)`，只用于生成初始 `ScientificModelSpec`（包含原 8 预设 + 宽波段 DCMS / HiPIMS 预设）；
- **Scientific Model**：用户可自由编辑并通过验证的 `ScientificModelSpec` 实例；
- **Scientific Capability**：`CAPABILITY_REGISTRY` + `evaluate_scientific_compatibility` 定义每类模型的有效域 $\Omega_{\mathrm{valid}}$ 与允许的仪器/传输/诊断组合；
- **Scientific Operator**：`ScientificTaskDispatcher` 按模型族显式注册分派到各独立数学求解器（绝不写巨型 `if/elif` 链）。

### 2.2 统一任务定义与执行管道（`V09.1-C`）

建立单一 `ScientificTaskDefinition`（覆盖 `task_id`、`scientific_domain`、`request_schema`、`response_schema`、`authoritative_use_case`、`scientific_operators`、`capability_requirements`、`rest_bindings`、`cli_bindings`、`persistence_policy`、`validation_tests` ），统一替代 `AUTHORITATIVE_TASK_ENTRIES` 与 `WORKBENCH_OPERATIONS`：

- `population_kinetics`（稳态 CR / EEDF 速率诊断与布居 / 瞬态 CR 轨迹）
- `physical_spectrum`（统一 `ScientificSynthesisRequest` → 解耦物理源谱 + 可选动力学诊断）
- `virtual_observation`（缓存源谱或显式 `ScientificModelSpec` + `VirtualInstrumentConfig` → 5 类虚拟仪器观测）
- `line_identification`（高覆盖 NIST 谱线识别与混叠）
- `spectral_fitting`（单线有界拟合与分子带 $T_{\mathrm{rot}}$ 跨模型反演）
- `parameter_inversion`（统一反演闭环 + Fisher/SVD 可辨识性 + 6 类不确定度 + 失配拒诊 + 虚拟实验设计）
- `batch_virtual_sweep`（双轴物理 × 仪器扫描与泄漏审计，支持 Ar/N₂/M2/瞬态）
- `run_replay_and_audit`（统一受管运行检索、完整性校验与冷重放）

### 2.3 前端目录与五层状态（`V09.1-E`）

按目标结构收敛：

- `frontend/src/app/`：`App.tsx`、`navigation/workspaces.ts`、`providers/WorkbenchProvider.tsx`
- `frontend/src/workspaces/`：`simulation/`、`analysis/`、`virtual-experiments/`、`results/`、`system/`（仅此五大科研工作区，彻底移除 `legacy/` 目录和 M1/M2/D5/D6 分类）
- `frontend/src/components/`：`spectrum/`、`charts/`、`forms/`、`shared/`
- `frontend/src/api/`：`client.ts`、`generated/api.generated.ts`、`services/`
- `frontend/src/types/`：`scientific-model.ts`、`spectrum.ts`、`instrument.ts`、`diagnostics.ts`、`experiment.ts`、`run.ts`（删除 `types/legacy/*` ）
- 五层集中状态：
  1. `ScientificModelState`（当前权威 `ScientificModelSpec` + 源谱缓存 `physics_cache_id` + 失效判定）
  2. `InstrumentConfigurationState`（当前 `VirtualInstrumentConfig` + 路径 B 推导状态，变更绝不触发源谱重算）
  3. `ObservationState`（虚拟观测输出、瞬态热图/ICCD 读出与扫描结果）
  4. `AnalysisState`（谱线识别、单线拟合、Ar I/N₂ 反演、Fisher/不确定度、虚拟实验设计）
  5. `RunState`（统一运行索引、血缘关联、下载与冷重放）

---

## 3. 历史模块与旧 API 精确删除/退役清单

严格遵守 **§7.1 退役八项标准**：任何模块仅在能力迁出并通过科学等价验证、内部调用方迁完、历史数据只读能力受保障、删除前引用检查全清后，才执行删除并标记 `RETIRED`。

### 3.1 前端删除清单（共 33 个文件）

| 目标文件/目录 | 现用途 | 迁移归属 | 退役条件 | 目标状态 |
|---|---|---|---|---|
| `frontend/src/legacy/ResearchArchive.tsx` | 下拉菜单隐藏 18 个历史页面 | 历史数据经版本化只读读取器迁入 `workspaces/results/` | `results` 历史读取器上线后删除 | `RETIRE`（Commit 7） |
| `frontend/src/components/{DemoHub,M1Research,Exposure,Prediction,M1Recovery,Mechanism,Mixing,Nodes,M2Reports,M2Matrix,M2Saved}.tsx`（11 文件） | M1/M2 历史冻结报告只读壳 | 统一 `workspaces/results/HistoryArchiveViewer.tsx` | 只读版本化历史浏览器验收后删除 | `RETIRE`（Commit 7） |
| `frontend/src/components/{M1Simulator,M1RecoverySim,M2Simulator,M2EedfRates,M2Retrieval,SceneLab,SpectrumPreview,SyntheticRun}.tsx`（8 文件） | 旧版计算与演示表单 | `workspaces/simulation/`、`workspaces/analysis/`、`workspaces/results/` | 新五大工作区等价验证后删除 | `RETIRE`（Commit 7） |
| `frontend/src/legacy/scene/{SceneLabResults,SceneReferenceForm,useSceneReference}.ts*`（3 文件） | V0.5-B SceneLab 表单与状态 | `workspaces/simulation/` + `workspaces/virtual-experiments/` | 无消费者后删除 | `RETIRE`（Commit 7） |
| `frontend/src/types/legacy/{d6,historical,m1,m1-recovery,m2,m2-simulator,portals}.ts`（7 文件）+ `types/index.ts` | 旧版手写 TypeScript 接口 | `api/generated/` + 6 个分域类型文件 | 历史组件清退后删除 | `RETIRE`（Commit 7） |
| `frontend/src/components/BroadbandArISimulator.tsx`（1232 行） | 外挂宽波段模拟器 | A1/A2/A3 与 DCMS/HiPIMS 预设迁入 `workspaces/simulation/` | 宽波段能力在 `ScientificModelSpec` 回归通过后删除 | `MIGRATE_THEN_RETIRE`（Commit 6–7） |
| `frontend/src/components/TransientMolecularWorkbench.tsx` + `workspaces/molecular/*`（6 文件） | `/api/workbench-v07/*` 前端壳 | N₂ 反演迁入 `workspaces/analysis/`，瞬态/混合已在 `simulation/` | `/api/workbench-v07/*` 调用清零后删除 | `MIGRATE_THEN_RETIRE`（Commit 6–7） |
| `frontend/src/components/Portals.tsx` | 31 个遗留本地 HTTP 门户面板 | 见 §5 决策点 D-01（核对 `AGENTS.md` §4 与 V0.9.1 §6.2 边界） | 负责人确认后决定：收敛入 `workspaces/system/` 或删除前端面板仅保留 CLI 启动 | `PENDING_DECISION` |

### 3.2 后端旧 API 与服务退役清单

| 路由族 / 后端模块 | 路由数 | 当前活跃前端消费 | 外部依赖核查 | 处置方案 |
|---|---:|---|---|---|
| `/api/workbench-v07/*` + `backend/transient_molecular_workbench.py` + `routers/transient_molecular.py` | 4 | 仅 `useMolecularWorkbench.ts` | 无外部调用方（仅 1 个测试 `test_v07d_workbench_api.py` ） | **全部能力下沉至 `src/arspectwin/` 与统一诊断/模拟入口后直接删除**（Commit 7） |
| `/api/scene-lab/{status,run,runs/*}` + `backend/scene_lab.py` | 3 | 仅 `legacy/scene/` | 无外部调用方（仅 `test_backend_scene_lab.py` ） | 抽取 `_CODE_IDENTITY` 公共常量后删除旧路由与旧服务，旧 `runs/scene-lab/` 由版本化历史读取器只读兼容 |
| `/api/broadband/ar-i/*` + `backend/broadband_ar_i.py` + `routers/broadband_ar_i.py` | 5 | 仅外挂 `BroadbandArISimulator.tsx` | 无外部调用方（仅 `test_backend_broadband_ar_i.py` ） | A1/A2/A3 与 DCMS/HiPIMS 预设迁入 `ScientificModelSpec` 后删除旧路由，旧 `runs/broadband-ar-i/` 保留版本化只读读取 |
| `/api/spectrum/preview` + `backend/routers/spectrum.py` | 1 | 仅 `SpectrumPreview.tsx` | **0 个测试文件引用，无外部调用方** | 直接删除（Commit 7） |
| `/api/m1/simulator/*` + `/api/m1/recovery-sim/*` + 对应 service/router | 7 | 仅 `ResearchArchive` 旧页 | 无外部调用方（内核 `simulate/preview.py` 保留给 CLI 和五组基准） | 删除 HTTP 包装与旧页；保留 `arspectwin.simulate.preview` 内核 |
| `/api/m2/simulator/*`（除过渡期间的 `eedf-cr` 迁入统一入口外）+ `backend/m2_simulator.py` + `backend/m2_eedf_rates.py` | 8 | 仅 `ResearchArchive` 旧页 + `workbench_cli eedf-populations` | 无外部调用方 | 源绑定下沉至拟新增 `arspectwin.simulate.m2_public_sources`，EEDF 速率/CR 迁入统一科学任务入口后删除旧路由 |
| `/api/run/{execute,backup,restore,validate-artifact}` + `backend/runs.py` D6 路由 | 4 | 仅 `SyntheticRun.tsx` | CLI `arspec run *` 直接调 `arspectwin.run` / `portable.py`，不经 HTTP | 抽离公共 `PROJECT_ROOT`/`RUNS_ROOT`/`sanitize_paths` 助手；退役 D6 HTTP 演示路由，保留 `arspectwin.run`/`portable.py` 供历史归档校验 |
| `/api/m1/{demo,research,exposure,prediction,recovery}/*` + `/api/m2/{mechanism,mixing,nodes,saved,retrieval}/*` | 42 | 仅 `ResearchArchive` 11 个只读页 + `M2Retrieval` | 依赖本地 `reports/` 历史数据（见 §5 决策点 D-02） | **合并为统一的版本化历史归档只读 API**（ `GET /api/history/archives/*` ）分离数据读取与旧 UI，退役 10 个分散的 M1/M2 只读路由及后端包装 |
| `/api/portals/*` + `backend/portal_manager.py` + `backend/routers/portals.py` | 4 | `Portals.tsx` | `AGENTS.md` §4 要求保留标准库 HTTP 遗留门户 | 见 §5 决策点 D-01（明确保留后端安全白名单或同步退役前端） |
| `/api/experiment/*` + `backend/experiment_interface.py` | 2 | `ExperimentInterface.tsx` | `EXP-AR-v1.0.0` 强制只读隔离契约 | **永久保留**（隶属 `workspaces/results` 数据接入与 `workspaces/system` 设备标定状态） |

### 3.3 明确保留且严禁破坏的资产

- **冻结科学契约**：`src/arspectwin/spectra/contract_v2.py`（blob `7a450905fba892d1a7f920458a69256384c46160` ）只读冻结。
- **全部已验证科学内核**：`src/arspectwin/{atomic,kinetics,spectra,instrument,experiment,infer,identifiability,datasets,gates,review}` 中的物理公式、常数与数值容差不变。
- **原始与历史数据**：`data/` 清单、`configs/` 版本化配置、本地 `reports/` 与既有 `runs/` 历史目录只读保留，不删除、不改写、不补齐推测字段。
- **历史 `arspec` CLI 与 `workflows/`**：涉及历史冻结报告复现的 197 条 `arspec` 命令和 `workflows/*.py` 保持可复现边界，不盲目删除绑定历史产物的脚本。

---

## 4. 科学回归风险清单与缓解措施

| 风险 ID | 风险描述 | 严重级别 | 缓解与验收措施 |
|---|---|---|---|
| `RISK-01` | 扩展 `ScientificModelSpec` 支持宽波段 A1/A2/A3 与空气介质时，意外改变默认光学薄真空路径或破坏五组历史正演 | **P0** | 每阶段强制复跑 `scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json`（5 cases exact）与 `contract_v2.py` blob 校验 |
| `RISK-02` | 统一 N₂ 源谱截断量子数 $N_{\max}(T_{\mathrm{rot}})$ 与 `air/vacuum` 支持时，造成既有 `n2_sps` / `n2_triplet` 基准或 $T_{\mathrm{rot}}$ 反演偏差变化 | **P0** | 显式参数化 `max_rotational_quantum`（默认保持验证值或动态安全上界），补充 $T_{\mathrm{rot}} \in \{300, 650, 1500, 2800\}\,\mathrm{K}$ 与 FWHM $0.10/0.25/0.50\,\mathrm{nm}$ 双模型回归 |
| `RISK-03` | `VirtualPhysicsRequest` → `ScientificSynthesisRequest` 迁移导致已有 `runs/virtual_lab/` 历史归档无法冷重放 | **P1** | 保留显式只读迁移器 `migrate_legacy_virtual_physics_request()` 专用于历史 `request.json` 读取与等价测试，区分新身份与旧归档恢复 |
| `RISK-04` | M2 稳态 CR（ `0.3–15 eV` vs `1–5 eV` ）与瞬态 CR（ `1–5 eV` ）温度边界对齐时误放开越界外推 | **P1** | 稳态现算与瞬态查表分别声明各自物理有效域，绝不放宽瞬态查表 `[1, 5] eV` 边界 |
| `RISK-05` | 将 EEDF 纳入 `ScientificModelSpec` 后，前端或 API 意外淡化 `unreviewed` 标记或混淆 `atomic_gap` / `nominal_threshold` | **P0** | 模型校验器强制 `eedf_model="tabulated_eedf"` 必须携带 `review_status="unreviewed"` 与显式 `energy_gap_convention`，CI 守卫强制检查 |
| `RISK-06` | 删除 `/api/workbench-v07/*`、`/api/broadband/ar-i/*`、历史 M1/M2 路由时破坏 `test_backend_hardening.py` 或 `v09_compatibility_registry.json` 守卫 | **P1** | 先完成调用方迁移与新测试补齐，再同步升级架构守卫与退役登记表（V09.1-H 替换 V0.9 兼容锁定逻辑） |
| `RISK-07` | 引入前端行为测试框架（Vitest）在离线环境受限 | **P2** | 先检查本地 npm 缓存与离线安装可行性；若无外网访问，优先利用现有 Node 26 内置 `node:test` + TypeScript 编译或用户确认后再安装 `vitest` |

---

## 5. 工作量估算与需确认的关键决策点

### 5.1 阶段工作量估算

| 阶段 | 预计改动规模 | 复杂度 | 主要风险点 |
|---|---|---|---|
| `V09.1-A`（已完成） | 新增 3 份审计文档 + 更新任务记录 | 低 | 无代码变动 |
| `V09.1-B`（ScientificModelSpec 权威化） | ~12 文件（ `scientific_spec.py`、`capability_registry.py`、`virtual_lab.py`、测试） | 高 | A1/A2/A3 接入、EEDF 载荷、等价性测试 |
| `V09.1-C`（统一科研任务与分派） | ~10 文件（ `task_registry.py`、`dispatcher.py`、REST/CLI 绑定） | 中高 | 消除四处重复注册表、保证零新循环依赖 |
| `V09.1-D`（科研能力迁移下沉） | ~15 文件（L1 速率助手、M2 源绑定、瞬态/分子反演下沉、双轴扫描扩展） | 高 | 解除 `virtual_lab` 反向依赖、全 8+1 模型回归 |
| `V09.1-E`（API 统一 + 前端五大工作区重构） | ~45 文件（前端目录重组、5 层状态、UI 清理、前端测试） | 高 | 无重复状态、零物理换算、前端行为测试搭建 |
| `V09.1-F`（历史页面与 API 正式退役） | 删除 ~33 前端文件 + ~25 后端/路由文件，新增统一历史只读读取器 | 中高 | 彻底清引用且保障历史数据可读 |
| `V09.1-G`（统一运行管理） | ~10 文件（ `ArtifactStore`、`RunManifest`、血缘与版本化读取） | 中 | 兼容旧 `runs/` 冷重放 |
| `V09.1-H`（15 项架构守卫与全库验收） | ~8 文件（AST/路由/Schema 守卫、CI、报告） | 中 | 全库 pytest + 前端测试 + CI 矩阵 |

### 5.2 需项目负责人确认的 3 项边界决策

1. **决策点 D-01（标准库遗留门户 `/api/portals/*` 与 `Portals.tsx`）**：
   - `AGENTS.md` §4 要求"保留标准库 HTTP 遗留门户"，而 V0.9.1 §6.2 要求检查"历史门户"并删除无科研价值的旧页面。
   - **建议方案**：后端保留受白名单约束的遗留脚本 CLI 启动能力与安全机制；从产品主前端彻底移除 `Portals.tsx`（或仅在确认确有本地日常使用需求时于“实验与系统”保留精简启动列表）。默认建议**退役 `Portals.tsx` 与 `/api/portals/*` Web 包装，保留 `workflows/serve_*.py` 本地只读门户脚本**。
2. **决策点 D-02（11 个历史 M1/M2 只读浏览 API 共 42 条路由的退役方式）**：
   - 本机 `reports/` 产物按 V0.9.1 §7.3 应与旧 UI/旧工作台分离。
   - **建议方案**：建立 1 套精简的版本化只读历史归档读取器（ `GET /api/history/archives/{catalog,item,download}` ）挂载于“数据与结果”工作区，随后**删除全部 11 个旧 M1/M2 只读前端页面和 42 条分散的历史路由**，仅保留 `arspectwin.platform` / `datasets` 内核历史解析器。
3. **决策点 D-03（前端行为测试运行器依赖）**：
   - 当前 `frontend/package.json` 仅有 `react`、`vite`、`typescript`、`oxlint`、`tailwindcss`，无 `vitest` / `@testing-library/react`。
   - **建议方案**：如本机允许离线缓存或联网安装 `vitest` + `@testing-library/react` + `jsdom` 则直接接入并锁入 `package-lock.json`；否则使用 Node 26 原生 `node:test` + 编译后状态/API 契约行为测试覆盖五大工作区逻辑，不破坏离线构建约束。
