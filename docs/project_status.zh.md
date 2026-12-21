# ArSpecTwin 当前项目说明与阶段进度

更新：2026-12-21（Asia/Shanghai） · [English](project_status.en.md) · [详细执行记录](progress.md)

## 2026-12-21 V0.16 前端同步：通用物种恢复、只读科研工作流与归档详情

在任务分支 `feat/frontend-sync-v014-v016`（基线 `codex/v015-species-agnostic @ c3fbffb`）完成前后端同步：`SourceResultView`/`ResultsWorkspace` 只读展示 `evidence_level`、`charge_residual_m3`、目录来源/审查状态、非自洽/合成限制，并为归档提供只读详情摘要；`AnalysisWorkspace` 新增通用物种单组分合成恢复（`POST /api/diagnostics/species-recovery`，复用既有 `species_recovery.py`、注册任务/CLI/操作与请求序列号失效）；`backend/research_interface.py` 经 `experiment.py`/`run.py` 暴露只读准备状态/校验与工作流报告/归档校验（严格仓库相对路径、链接拒绝、409/422、严格 JSON、未配置诊断显式阻塞、E0/E3 边界）；`SystemWorkspace` 展示只读科研准备接口边界；取消文案明确仅停止客户端等待。未改核心物理公式/常数/算法/容差/门禁或冻结 `contract_v2.py`；未导入受限真实数据，全部为原创合成 E3/接口 E0。验证：OpenAPI/TS 一致；Ruff；mypy 508；导入边界；19 项架构守卫 failed: 0；`arspectwin.verify`；后端定向 `46 passed` 与相关回归 `37 passed`；前端 lint 0/0、unit 24 passed、build、Playwright 11 passed；教材检查通过。未推送、未合并、未发布。详见 [V0.16 前端同步报告](V016_FRONTEND_SYNC.zh.md)。

## 2026-12-21 V0.15-R / V0.16 Al、Cu 物种扩展与统一架构验收（合成 E3）

完成连续阶段 V0.15-R → V0.16-A/B/C：`species_contract.py` 扩展多元素化学计量、区分非辐射/动力学物种、统一来源准入（来源/版本/哈希/许可/审查状态/状态映射/单位/适用域/不确定度声明）并将旧 `synthetic_fixture` 归一化为审查状态、默认待审查并取消自由旁路；`SpeciesPhysicsDataSpec` 以严格类型化数据承载原子/线级 Stark/碰撞对/连续谱参数；`species_forward.py` 在同一通用算子 `species_general_independent` 中支持跨物种给定布居、显式 Boltzmann 配分归一化、`physical_plasma` 展宽、均匀平板自吸收与电子–离子连续谱，缺失数据失败关闭、不套用 Ar 常数；`species_benchmarks.py` 提供 Al I/Al II、Cu I/Cu II、Ar–Al、Ar–Cu、Ar–Al–Cu 原创合成基准与 3 个模板，前端在同一科学模拟入口按目录/能力动态展示合成 E3 基准与组分参数；`virtual_sweep.py` 支持通用物种参数扫描，`species_recovery.py` 仅复用既有 WLS 与正演做单组分合成恢复。真实 Al/Cu 数据与逐态 CR 速率保持 `BLOCKED_DATA`；冻结契约、层 D、`m2_eedf`、`EXP-AR` 状态不变。验收：首轮与二轮独立审查整改后（固定提交 `fb7d468` 最终复核 Critical 0/Required 0/Suggestion 2）物种/新功能 17 passed、V0.8–V0.16 与后端 207 passed、mypy 507、19 项架构守卫 failed: 0、Ruff/OpenAPI/TS/前端 lint/unit/build 通过、Playwright E2E 9 passed；已推送 PR #47（`cf7be6a` 后续文档提交），未合并、未发布；本地全量覆盖率回归未完成、远端 CI 待结果。详见 [V0.16 报告](V016_AL_CU_SPECIES_ARCHITECTURE.zh.md)。

## 2026-12-21 V0.16 后续开发路线修订（Ar→Al→Cu→N/N₂）

完成后续物种扩展与科研路线修订：物种优先级明确为 **Ar（既有科学回归基准）→ Al（通用能力迁移验证）→ Cu（新架构可扩展性验证）→ N、N₂ 及其离子**，Ti 及其他金属暂缓。建立全库物种—物理模型—计算算子—数据需求—验证状态矩阵，并逐项审查给定布居、旧 Ar 中性气体 Boltzmann、稳态/瞬态 CR、物理展宽、自吸收、连续谱、辐射传输、虚拟仪器与多观测诊断能力：薄线给定布居、`SpectrumV2`、平板传输、虚拟仪器与诊断契约可跨物种复用；Ar 专用的中性气体宽带模型、展宽常数、4s 自吸收覆盖与连续谱默认参数需泛化为严格类型化物种数据；Al/Cu 真实原子/碰撞数据未获许可前保持 `BLOCKED`，仅允许原创合成夹具 `EXPERIMENTAL_SYNTHETIC_ONLY`/E3。修订后的 V0.16–V0.20 路线与验收标准见 [V0.16 路线修订](V016_SPECIES_ROADMAP_AL_CU.zh.md) 与 [ROADMAP.md](ROADMAP.md)；未改代码、物理公式、容差或门禁，冻结契约与层 D/m2_eedf/EXP-AR 状态不变。

## 2026-12-21 V0.15 战略纠偏：物种无关科学架构

在分支 `codex/v015-species-agnostic`（基线 `main @ 6957e89`）完成通用等离子体光谱科学架构整改：新增严格类型化物种目录契约（物种、粒子态、辐射跃迁、来源、过程网络含电子变化与电荷守恒、粒子库存与通用布居组件），开放受限字符串 `SpeciesId` 并新增目录驱动 `species_general` 能力/预设与 `species_general_independent` 算子，经既有 `ScientificModelSpec → CapabilityRegistry → ScientificTaskDispatcher` 链分派到只复用既有线辐射/线型/`SpectrumV2` 原语的通用正演；耦合 CR 数据集新增统一目录适配器并保留 `AdmittedKinetics` 门禁与 E3 边界。以原创 He I/H I 合成夹具验证同一入口正演、Boltzmann 与给定能态等价、电荷守恒/过程网络拒绝、同一仪器观测单物种与混合光谱；未导入真实 He I/H I 数据（NIST ASD 许可仍待确认，真实数据留待 V0.16）。仪器三状态与多软件只读接口保持，未建设采集系统或新增平台入口；已实现/已验证/待数据/仅设计分类及 V0.16–V0.20 路线见 [V0.15 报告](V015_SPECIES_AGNOSTIC_ARCHITECTURE.zh.md)。冻结契约、层 D/EXP-AR 等阻塞状态不变。
## 2026-12-21 V0.11-A 数据独立的耦合碰撞辐射计算引擎合入 main

经负责人授权，[PR #42](https://github.com/linkeyFuns/ArSpecTwin/pull/42) 已合入 `main`（merge commit `0df10be`，包含代码提交 `b6b640c` 与验收记录 `0099b2b`；远端源分支已自动删除）。交付 ADF07 单温度点与严格数值解析规则（R1/R2）、ADF04/ADF07/ADF11 原始解析结果到规范 `KineticProcess` 的显式转换接口（R3，独立验证单位、方向与形状，禁止有效系数冒充逐态基元过程）、完善后的通用耦合 CR 引擎（多能级/多电荷态、激发/去激发、辐射、二体/三体、开闭边界、稳态/瞬态、守恒、适用域与不确定度记录）以及基于既有 `atomic_cr_spectrum`/`forward_spectrum`/通用仪器的合成正演与 NPZ/清单归档校验链。合并前 CI run 50646310994 全绿（frontend、quality 3.12/3.13；full 在 PR 跳过）；合并后 push CI run 50648392548：success（frontend、quality 3.12、quality 3.13 pass，full skipped）。本地全量 CI 等效测试（`b6b640c`）3665 passed / 38 skipped / 378 deselected / 6 warnings；新增测试 21 passed；相关回归 132 passed / 1 skipped；覆盖率回归 404 passed / 1 skipped；19 项架构守卫 failed: 0；Ruff、mypy 491、OpenAPI、导入边界、教材、正演重放、前端 23 tests/lint/build/E2E 7 通过。全新只读复审固定提交 `0099b2b` 无 Critical/Required（首轮发现的 1 项小写 `d/e` 零值 token 误判已修复并补测）。全部输入为原创 synthetic 夹具，未下载/导入受限真实数据，不宣称真实 Ar 数据或实验验证；冻结 `contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160` 不变；`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`、`m2_eedf` 仍 `unreviewed`、层 D 仍 `BLOCKED`；未创建标签或发布。后续按 [V0.11-A 文档](V011A_COUPLED_CR_ENGINE.zh.md) §7 推进受许可真实数据与独立验证。


## 2026-12-20 V0.10-E 原子数据基础设施与耦合 CR 框架合入 main

[PR #38](https://github.com/linkeyFuns/ArSpecTwin/pull/38) 已按负责人授权合入 `main`（merge commit `64b911e`，包含固定提交 `4707957` 与 R1/R2 补修 `4af0fe5`；远端源分支已自动删除）。交付 `atomic-kinetics/1` 原子数据规范（区分截面、碰撞强度、热速率与有效系数）、`kinetic-admission/1` 本地准入与受限数据隔离、固定电子密度通用耦合 CR 参考求解器及原创解析对照，并在「实验与系统」工作区只读展示数据就绪状态。固定提交独立只读复审为 Critical 0 / Required 2 / Suggestion 4，R1（文献误链）与 R2（结构化字段范围表述）已在 `4af0fe5` 补修；S1–S4 非阻塞建议留待后续。PR 合并前 CI run 50591497920 与合并后 push CI run 50593758982 全绿（frontend、quality 3.12、quality 3.13；full 在 PR/push 跳过）；`workflow_dispatch` 全量矩阵 run 50595650778 全绿（`frontend`、`quality (3.12)`、`quality (3.13)` 均 success；`full`：3591 passed、419 skipped、16 warnings，约 12m40s）。冻结 `contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`、`m2_eedf` `unreviewed` 与层 D `BLOCKED` 不变；未创建标签或发布。真实 Ar I/Ar II 耦合模型仍等待书面许可、2024 年 Ar II 作者原始数据、低电荷逐态复合与独立科学核验。

## V0.10-D 合并与全量验证

[PR #37](https://github.com/linkeyFuns/ArSpecTwin/pull/37) 已合入 `main@4630e16`。同一提交的[常规 CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/50506724645)与[手动全量 CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/50510278250)均通过。未过滤 Python 任务 3579 通过、419 跳过、16 条警告。Python 3.12 与 3.13 的常规矩阵各 3579 通过、41 跳过、378 按标记过滤，架构守卫各 19 项通过。前端 23 项行为测试和 7 项 Chromium 通过。跳过项及原子线表回归与真实放电验证分别留证。

V0.10-E 的[氩动力学数据审查](V010E_ARGON_KINETICS_ADMISSION.zh.md)记录候选来源、态分辨映射、速率及两电荷态的准入。层次 D 等待数据授权、态映射、速率独立核验和负责人科学确认。

## 2026-12-19 V0.10-A/B/C 按序合入 main 与合并收口

经负责人授权，按 [PR #33](https://github.com/linkeyFuns/ArSpecTwin/pull/33)（V0.10-A）→ [PR #34](https://github.com/linkeyFuns/ArSpecTwin/pull/34)（V0.10-B）→ [PR #35](https://github.com/linkeyFuns/ArSpecTwin/pull/35)（V0.10-C）顺序合并至 `main`：merge commit `25b0e4e` → `17d8f7c` → `b0f79a6`；#34/#35 在底层合并后 base 改为 `main` 再合并，合并前均为 `MERGEABLE / CLEAN` 且检查全绿；远端任务分支由仓库自动删除。合并后 `main @ b0f79a6` 的 push CI run 50493206936 全绿（`frontend`、`quality (3.12)`、`quality (3.13)` success，`full` 在 push 事件下 skipped；`workflow_dispatch` 全量矩阵未运行）。冻结 `contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`、`m2_eedf` `unreviewed` 与层 D `BLOCKED` 不变；未创建标签或发布。有数据环境的 S7 复核清单与后续 B/C/D 范围待负责人决定。

## 2026-12-19 V0.10-C 层次 C 收尾与补强

在任务分支 `feat/v010c-layer-c-closure`（基线 `feat/v010b-composition-closure @ 5280427`，PR #33/#34 暂未合并）完成负责人确认的范围 A：归档层次 C 正式定义与证据身份（代数账本，`simulation_assumption_only`，仅 E0/E1/E3，无 E4–E6 实验证据）；在源谱结果与虚拟观测结果面板只读展示 `composition_inventory`（前端零科学计算，缺省或 `null` 不显示）；S6 维持仅记录适用域限制；S7 给出有数据环境复核清单。不改变既有物理公式、字段定义域、后端响应与冻结契约；层 D 仍 `BLOCKED`，`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`。详见 [V0.10-C 说明](V010C_LAYER_C_CLOSURE.zh.md)。

## 2026-12-19 V0.10-B 受控总氩/电荷账本约束与独立布居显式化

在任务分支 `feat/v010b-composition-closure`（基线 `feat/v010a-science-boundary @ a1e8332`）推进 V0.10-B：`BoltzmannNeutralGasPopulationSpec` 新增可选 `charge_balance_mode`（默认 `independent`，缺省不序列化）与 `total_argon_density_m3`；强制模式 `require_quasineutral_argon_only` 要求显式 Ar I+Ar II 组成与电子密度并在预检/执行以残差理由拒绝不一致；响应经 `composition_inventory` 显式报告独立布居身份与代数总氩/电荷账本。该账本不是电离动力学、不假设 LTE/Saha、不闭合能量收支；层 D 仍 `BLOCKED`；`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`。详见 [V0.10-B 说明](V010B_COMPOSITION_CLOSURE.zh.md)。

## 2026-12-19 V0.10-A 科学计算边界修复与 Ar II 动力学模型开发准备

在独立分支 `feat/v010a-science-boundary`（基线 `main @ 56befab`）开展 V0.10-A：修复波长相关仪器线宽（ILSF）的坐标问题——新增可选 `ilsf_fwhm_domain_nm` 物理波长定义域，窗口、偏置与适配编辑先冻结原物理坐标，保持参数来源、审核状态与数值坐标不变，旧配置与旧归档按原算法与原 `config_sha256` 重放；完成 [V0.10-A Ar II 数据可用性审查](V010A_ARII_DATA_AUDIT.zh.md) 与 [V0.10 科学模型扩展方案](V010_MODEL_EXTENSION_PLAN.zh.md)。`ARII-POP` 维持 `IN_PROGRESS`，`V04-W2`/`ARII-EXP` 维持 `BLOCKED`；`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`，`m2_eedf` 仍 `unreviewed`。详见 [V0.10-A 验收报告](V010A_ACCEPTANCE_REPORT.zh.md)。

## 2026-12-19 V0.9.2 / V0.9.3 合入 main 与 V0.10 工程准入

[PR #30](https://github.com/linkeyFuns/ArSpecTwin/pull/30)（V0.9.2，`0246d5e`）与 [PR #31](https://github.com/linkeyFuns/ArSpecTwin/pull/31)（V0.9.3，`b0eb845`）按顺序合并至 `main`（merge commit `ce4195a`、`ce43fb7`）。固定提交 `b0eb845` 独立复审 Critical 0 / Required 0 / Suggestion 0，PR 检查 frontend / quality (3.12) / quality (3.13) 通过，`workflow_dispatch` 全量矩阵 run 50453336089 绑定 `ce43fb7`（成功（`quality (3.12)`、`quality (3.13)`、`frontend`、`full` 四项均 success；`full` 任务 `3546 passed, 414 skipped, 16 warnings`））。两级基线整合、最终提交独立复审与 GitHub 完整检查构成 V0.10 主线物理扩展的工程前提；新物理模型、实验验证域与方案批准按各自证据及负责人决定登记。冻结 `contract_v2.py`（`7a450905fba892d1a7f920458a69256384c46160`）、`EXP-AR-v1.0.0` 与 `m2_eedf` 状态不变。

## 2026-12-18 V0.9.3 工作台正确性与复现

以 [V0.9.2 PR #30](https://github.com/linkeyFuns/ArSpecTwin/pull/30) 的 `0246d5e` 为基线。V0.9.3 修复仪器标定来源、科研请求快照、扫描轴和参数消费，补齐归档配置恢复和真实浏览器自动化。软件包与工作台版本为 `0.9.3`。独立审查、GitHub CI 与 V0.10 准入状况见 [验收报告](V093_WORKBENCH_ACCEPTANCE.zh.md) 和 [当前任务](../TASKS.md)。

## 2026-12-17 V0.9.2 科学契约闭合与科研工作台验收整改（C01–C11）

基于已合并至主线的 PR #29（`main @ 4dce0cc`），在工作分支 `refactor/v092-contract-and-capability-closure` 按 **P0（C01–C04）→ P1（C05–C10）→ P2（C11）** 完成针对性验收整改，未更改任何已验证物理公式、常数、冻结契约（`contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160`、`pyproject.toml` `0.2.0`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED` 与 `m2_eedf` `unreviewed` 均保持原状）：

- **科学契约硬缺陷闭合（C01–C04）**：`ModelCapabilityRecord` 拆分四级覆盖域（`catalog` / `executable` / `validated` / `diagnostic`），Ar Boltzmann 可执行域严格收紧至 `190–1150 nm`（且 `source_min_nm < 1100`、`source_max_nm > 200`），空气介质限制在 Peck–Reeder `185–1700 nm`；新增 `parameter_consumption.py` 建立全部 7 类算子参数消费矩阵并透出至 `/api/scene-lab/virtual/capabilities`，修复 M2、Ar/N₂ 与瞬态 CR 参数透传；前端五层状态机引入单调版本号与异步请求序列守卫，修改仪器或噪声/种子立即失效观测且严格保留源谱缓存；后端观测血缘 `_verify_parent_source_run` 强制核验存在性、源谱类型、磁盘 SHA-256（409）与五元身份匹配（422）。
- **五大工作区能力闭环、遗留接口治理与 19 项守卫（C05–C09）**：补齐五大科研工作区对应全部 7 类算子的参数编辑入口、仪器精细参数与配置读写、多仪器双轴扫描、共享光谱快速谱线识别、介质自动同步与一键窗口适配（保留源谱缓存）及动态执行域表单约束；三个平铺遗留端点（`/api/scene-lab/virtual/{check-compatibility,synthesize,observe}`）标注 OpenAPI `deprecated=True` 并附加标准弃用头与 `V1.0.0` 日落台账；`scripts/check_architecture_compliance.py` 扩展至 **19 项自动化架构守卫**。
- **实测验收与准入门禁（C10–C11）**：19 项架构守卫在实测覆盖模式下 **`19/19 PASS`**（[19 项架构合规报告](reports/architecture-compliance.md)）；`ruff check .` 0 错、`mypy src backend` 484 文件 0 错、`audit_package_imports` 484 模块 / 127 包边通过、v03 历史正演 `5/5` 精确复现、21 个 V0.8-R/V0.9.x/backend/CI 配置测试文件 `165 passed, 1 skipped, 0 failed`（唯一跳过为 Windows 沙盒 junction 权限）、前端 `oxlint` 0 warning / 0 error + `vite build` 通过 + `npm test` `7/7` 通过、`verify_textbook.py` 0 错；本地生产服务（`http://127.0.0.1:8192/`）完成五大工作区真实浏览器端到端验收（Uvicorn 服务端 25/25 `200 OK`，0 控制台/网络报错）。本地准入门禁 $G _ {\mathrm{next,local}} = \mathrm{TRUE}$ ，整体 $G _ {\mathrm{next}}$ 待负责人授权推送并完成远端 GitHub Actions 矩阵与 PR 合入后闭合。详见 [V0.9.2 验收整改报告](V092_ACCEPTANCE_REMEDIATION_REPORT.zh.md)。

## 2026-12-16 V0.9.1 全库架构收敛、科研能力统一与历史实现退役

在分支 `refactor/v091-architecture-consolidation`（基线 `main @ b2ea473`）完成 **V09.1-A 至 V09.1-H** 全部 9 阶段收敛提交，未更改任何已验证物理公式、常数、冻结契约（`contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160`、`pyproject.toml` `0.2.0`、`EXP-AR-v1.0.0` 只读隔离、`m2_eedf` `unreviewed`）：

- **科学模型与入口权威化**：`ScientificModelSpec` 成为新工作流唯一配置权威（覆盖 A1/A2/A3 宽波段、非 Maxwellian `TabulatedEEDFSpec` 与 10 套预设模板），`ScientificTaskRegistry` + `ScientificTaskDispatcher`（7 类独立物理求解器算子）将 REST 与 CLI 11 条用例统一至同一执行函数。
- **科研能力下沉与历史实现退役**：L1 速率去重（`build_maxwellian_temperature_rate_selection`），M2 源仓、瞬态 CR、Ar/N₂ 混合及 N₂ $T _ {\mathrm{rot}}$ 反演全部下沉至 `src/arspectwin/`，消除 `backend/virtual_lab.py` 对历史服务的反向依赖；永久删除 54 个历史前端文件、35 个旧后端路由/服务及 17 个旧 HTTP 测试（仅 `cdb8a3a` 单提交净删 22,116 行），后端收敛至 5 个权威业务路由（36 活跃路由）与统一只读版本化历史归档读取器 `/api/history/archives/*`。
- **前端五大工作区与统一运行血缘**：前端重构为 `app/` + 5 个正式科研工作区（科学模拟、光谱分析、虚拟实验、数据与结果、实验与系统）与五层状态管理（修改仪器不重算源谱，零前端物理换算，零 M1/M2/D5/D6 阶段导航）；交付 `UnifiedRunManifest`（`v091_run_manifest/1`）与 `GET /api/run/manifests/{kind}/{run_id}`，自动建立源谱→观测 `parent_run_id` 血缘且不伪造历史归档缺失字段。
- **实测验收**：15 项自动化架构守卫在覆盖率实测模式下 `15/15 PASS`（[V0.9.1 合规报告](reports/v091-architecture-compliance.md)）；`ruff check .` 0 错、`mypy src backend` 483 文件 0 错、`audit_package_imports` 通过（483 模块 / 127 包边）、v03 历史正演 `5/5` 精确复现、前端 `oxlint` 0 warning / 0 error + `tsc -b && vite build` 通过 + `npm test` 4/4 通过、`verify_textbook.py` 0 错；本地数据 V09.1/V09/V08/backend 套件 `153 passed`；CI 等价全量套件 `3538 passed, 37 skipped, 359 deselected, 1 failed`（失败项为既有 Windows 回环偶发项 `test_m1_recovery_platform.py`，单独复跑 `11 passed`）。远端 GitHub Actions 矩阵与 PR 合并待负责人授权后执行。

## 2026-12-16 V0.9 工作台整改与架构验收

本地分支完成五个工作区、权威科研入口、历史归档和运行重放的整合。两轮审查指出的必修项均已修订，包含九条实际分派和损坏归档的回归。112 项定向测试、十项架构检查、五组历史正演和前端构建通过。完整回归、固定提交复审及 GitHub 矩阵仍待闭合。 [工作台与跨入口验收](V09_WORKBENCH.zh.md) [架构一致性报告](reports/architecture-compliance.md)

## 2026-12-15 V0.8-R8 遗留问题收敛

PR #26 已合入 `main@75e91d4` 且主线 CI 通过。R8 修复观测适用域、Ar II 含量双向换算、Doppler 温度身份、预设校验及 PMT 通带，并补齐循环依赖守卫和跨入口对照。下一模块开发准入以 R8 独立复审与 CI 为准。详见 [R8 验收](V08R_REMEDIATION_ADMISSION_REPORT.zh.md#6-r8-遗留问题验收)。

## 2026-12-15 V0.8-R 系统架构整顿（R0–R7）与下一模块准入

基于 `main @ 19a5d5b`（PR #24、#25 合入且主线 CI 通过）冻结功能扩张并完成 **V0.8-R（R0–R7）** 全阶段架构与参数语义整顿（分支 `refactor/v08-r-architecture-remediation`，基于经独立只读审查通过的 R0 分支 `chore/v08-r0-architecture-audit @ 7800595`；最终代码提交 `9af26ac` 经二轮独立只读复审判定 **`G-R7 PASS`，Critical 0 / Required 0 / Suggestion 3**，满足 $G _ {\mathrm{next}} = \mathrm{TRUE}$ 下一模块开发准入条件）：

- 闭合 A01–A14 全部十四项技术债务：落地 [ADR-0029](decisions/ADR-0029-scientific-model-taxonomy-and-presets.md) 正交分层配置与 8 科研预设、[物理量字典](PHYSICAL_QUANTITY_DICTIONARY.zh.md)（Ar II 密度比 $r$ / 单电离比例 $x$ / 上态柱密度比拆分与 `0.0` 安全关闭）、A03 双布居模式隔离与单因素验证、前置 $\Omega _ {\mathrm{valid}}$ 能力注册表、无仪器 `SourceSynthesisSpec`、五类运行身份与五域波段账本、升级后的 L0–L6 依赖守卫、纯物理独立归档与冷重放，以及按科研任务重组的前端工作台。
- 保持冻结 `contract_v2.py`（`7a450905fba892d1a7f920458a69256384c46160`）、五组历史正演精确匹配、`0.2.0` 正式版本元数据与 `V07-A` Stage 1–3 暂缓边界不变。详见 [V0.8-R 准入报告](V08R_REMEDIATION_ADMISSION_REPORT.zh.md) 与 [V0.8-R0 审计报告](V08R0_ARCHITECTURE_BASELINE_AUDIT.zh.md)。

## 2026-12-14 V0.8-H 参数契约与工作台收敛

参数化虚拟仪器孪生已随 PR #23 合入 `main@7fb676c`，[主线 CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49243411387) 通过。
V0.8-H 在独立分支推进，首批覆盖虚拟仪器单位和适用域检查、未知暗计数降级与稳态扫描矩形通带对账。
ICCD 已接入共用的自适应门积分和阵列读出链。统一工作台已通过浏览器验证 N₂ Hund (b) 与三重态参考谱切换。Maxwellian M2 与非 Maxwellian EEDF 接入同一入口，本地数据测试确认两种模型都能用同一源谱执行阵列与扫描观测。
各工作包状态见 [任务表](../TASKS.md#v08-h-科学契约与工作台收敛) 与 [参数契约](V08H_INSTRUMENT_CONTRACT.zh.md)。
V07-A 真实标定仍暂缓。

## 2026-12-13 V0.6 合入 main（PR #19）并交付 V0.7-B / V0.7-C（瞬态 CR 与 N₂ 第二正系闭环）

PR #19（`9adcb7c`，[CI #49090061934](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49090061934) 全绿）已将 V0.6-A/B（`V06-00` 至 `V06-11`）合入 `main`。
任务分支 `arspectwin_v07_transient_and_n2` 在 `main@9adcb7c` 之上交付 **V0.7-B** 与 **V0.7-C**（软件包版本保持 `0.2.0`）：

- **V0.7-B（DONE）**：交付 HiPIMS 刚性瞬态 CR 求解器（`kinetics/transient_cr.py`，`Radau`/`BDF` + 解析 Jacobian + 凸 Metzler 温度表分解 + 粒子守恒/非负门禁）与有限门控瞬态 SR430 观测（`simulate/transient_sr430.py`，支持触发延迟、Gauss–Hermite 抖动卷积与瞬时峰值线性上限拦截），通过 2/15 态 `expm`、稳态极限与脉冲 QSS 滞后验证。
- **V0.7-C（DONE）**：完成 N₂ 第二正系（ $C^3\Pi_u \to B^3\Pi_g$ ）公开常数核查与谱表登记（`configs/models/n2_sps_v0_minimal_v0.1.0.yaml`，Huber–Herzberg / NIST WebBook + Gilmore 1992 $v'=0$ 三带），交付 `spectra/molecular_n2_sps.py`（Hund (b) 自旋求和 Hönl–London 因子、`SpectrumV2`、双仪器观测与含噪 $T_\mathrm{rot}$ 反演闭环）。详见 [V0.7-B/C 交付说明](V07_TRANSIENT_AND_N2_SPS.zh.md)。

## 2026-12-13 V0.5-B 已合并至 main 并交付 V0.6 科学诊断引擎全阶段（V06-00 至 V06-11）

PR #17（`84ffde6`，[主线 CI #47](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49064291794) 通过）与
PR #18（`0445dad`，[主线 CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49069580430) 通过）均已合入 `main`。
任务分支 `arspectwin_v06_diagnostics_engine` 已完成 **V06-00 至 V06-11**（软件包版本保持 `0.2.0`）：

- **V06-01（DONE）**：Maxwellian M2 与非 Maxwellian EEDF 15 态 CR 源谱与仪器观测解耦接入 `SceneSpectrum` / `observe_scene`，同一出射谱分别流向阵列与 SR430，保留双能隙与 `unreviewed` 状态。
- **V06-02 至 V06-04（DONE）**：交付统一反演问题契约（复用 WLS/MAP/多初值并补齐原始计数 Poisson MLE/MAP）、3319 源行 / 735 跃迁谱线识别与混叠诊断，以及真空 Ar I（含低计数 SR430 与 $(n_\mathrm{Ar}, L)$ 不可辨识案例）和 M2 CR 合成反演闭环。
- **V06-05 至 V06-07（DONE）**：交付边界安全局部 Fisher/SVD 可辨识性（分离数据专用秩与 MAP 先验精度）、六类可分离不确定度账本（含相关协方差 GLS 线性传播与播种 Monte Carlo 对照）以及双仪器虚拟实验设计对比。
- **V06-08 至 V06-09（DONE）**：交付多条件参数扫描与版本化合成数据集（`datasets/synthetic_sweep.py`，按物理条件组单次合成、保留原生阵列/SR430 坐标与规范字节哈希防篡改）及独立数据泄漏与外推留出审计（`datasets/leakage_audit.py`）。
- **V06-10 至 V06-11（DONE）**：交付统一科学诊断引擎后端 REST 与 React 工作台（`backend/diagnostics_engine.py`、`DiagnosticsWorkbench.tsx`，支持谱线识别、合成闭环、Fisher 相关性矩阵、六类不确定度、虚拟实验设计及防篡改产物下载）与 HiPIMS 瞬态动力学弛豫时间尺度/刚性比预研（`kinetics/relaxation_timescales.py`）。详见 [V0.6-A 交付说明](V06A_DIAGNOSTICS_ENGINE.zh.md)、[HiPIMS 瞬态预研](V06B_HIPIMS_TRANSIENT_PRESTUDY.zh.md)、[任务表](../TASKS.md) 与 [计划](../tasks/plan.md)。

## 2026-12-12 V0.5-B 共用出射谱与虚拟光谱实验室

历史开发从 PR #17 的 `ce32500` 分出 `codex/v05-observation-lab` 推进 V0.5-B（现已由 PR #18 合并至 `main`）：

- **V05-03B（DONE）**：在 7 场景 × 5 网格上补齐独立逐线、弱线、线比、峰位、FWHM、谱形与像素计数分项精度治理，见 [网格收敛报告](V05_GRID_BENCHMARK.zh.md#v05-03b-分项精度)。
- **V05-04A 至 V05-04C（DONE）**：源谱与仪器观测解耦，同一出射谱可接入通用阵列与合成 SR430，并验证选线范围、源积分域、响应有效域、窗外线翼及统一像素分段加和，见 [共用出射谱与观测](V05B_OBSERVATION.zh.md)。
- **V05-05A（DONE）**：虚拟光谱实验室支持七套阵列和合成 SR430 预设，可独立配置响应和采集。浏览器验证双仪器共用同一出射谱、正确拒绝越界通带，并可下载验收结果和来源清单。可变宽度伪 Voigt 阵列和矩形通带扫描均为合成模型。[工作台运行与导出](V05B_OBSERVATION.zh.md#虚拟光谱实验室v05-05a)

## 2026-12-12 V0.5 统一正演

V0.5 从 PR #16 合并提交 `005ce27` 开始。M2、外部 Ar II 布居与全真空批处理共享场景编排，
另可组合真空等离子体的物理展宽、连续谱和平板传输。旧五组正演基准精确匹配，真实标定和
独立实验继续按原科学门禁验收。工作包状态详见 [任务表](../TASKS.md)。
[统一正演交付](V05_FORWARD_ENGINE.zh.md) · [网格收敛结果](V05_GRID_BENCHMARK.zh.md) ·
[PR #16 合并后的主线 CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/48798476427)

## 2026-12-11 Ar I / Ar II 波段扩展

NIST ASD 5.12 全真空导出已按官方馆藏对账。Ar I 与 Ar II 共登记 3319 个线位、735 条
可计算线，其中 107 条位于原 200–1100 nm 数值区间之外。45–7000 nm 合成仪器预测生成
4096 个像素，短波端与 6985.274 nm Ar II 线已独立设窗复验。具体设备的响应和真实校准另行验收。
[批处理与数据准备](guide/ch07_workbench_reference.md#75-导出-ar-i--ar-ii-源表与薄谱线积分) ·
[真空谱像素预测](guide/ch07_workbench_reference.md#76-预测扩展波段的真空谱与像素计数)

## 2026-12-11 V0.4 接管

以合并后的 `0427d3b` 为基准。已交付可校验的布居与 Ar II 外部布居适配、EEDF 到阵列像素
正演、SR430 合成计数预测和 `spectra-object/1` 单向导入。五组历史正演精确匹配，168 个本地
D6 产物和四份已登记宽波段运行通过原验证器。真实仪器标定与独立观测待取得。
见 [V0.4 交接与复现](V04_DELIVERY.zh.md)、[工作包](../TASKS.md) 和 [验收计划](../tasks/plan.md)。

## 2026-12-11 Ar 放电混合谱交付

工作台和批处理入口均可运行直流磁控溅射（DCMS）与高功率脉冲磁控溅射（HiPIMS）峰值工况。两套合成谱覆盖 200–1100 nm，各含 332 条 Ar I 与 296 条 Ar II。短曝光算例的 2048 个探测器像素均未饱和，产物通过独立校验。计算采用给定工况，真实标定和独立观测继续通过 EXP-AR 接入。[运行方法](guide/ch07_workbench_reference.md#74-批量重放-ar-放电混合谱)

## 2026-12-11 Ar II 离子谱线项目启动

本地 Ar II 源表通过哈希核验。以 413.17232 nm 和 447.47591 nm 的同上能级跃迁，
完成首个独立薄谱参考和可复现积分对照。项目下一项工作是复核跃迁概率来源、邻线
及仪器分辨率下的混线。 [启动基线与重放](AR_II_PROJECT.zh.md)

## 2026-12-10 V0.3 接管

[当前基线](V03_BASELINE.zh.md) 覆盖实际依赖、现有 M1/M2/宽波段入口、环境和验证起点。
[开发交付与实测记录](V03_DELIVERY.zh.md) 记录本轮结果，[任务视图](../TASKS.md) 跟踪状态，[科研路线](ROADMAP.md) 跟踪阶段方向。
代码基准含 15 态正逆 EEDF CR 诊断和显式谱线介质门禁。EEDF 仍是未审查的模拟，
EXP-AR 需要真实校准与实测，软件包版本仍为 0.2.0。

V0.3 统一正演调用和布居视图见 [架构 §4.5](ARCHITECTURE.md#45-v03-应用正演)，
标定和外部数据边界见 [实验交接](V03_EXPERIMENT_HANDOFF.zh.md)。

## 2026-12-07 路线 A（磁控溅射放电）：层次 2 宽波段物理展宽、自吸收、Ar II 与连续谱

面向磁控溅射放电（DCMS / HiPIMS 峰值脉冲工况）完成路线 A 全部三阶段，既有 M1/M2 默认薄极限、哈希契约与 `EXP-AR-v1.0.0` 实验接口零改动：

- **A1 物理线型展宽**（`src/arspectwin/spectra/broadening.py`）：实现热多普勒、自然辐射、Lindholm–Foley 压致范德瓦尔斯（Ar–Ar 冲击近似）及半经验电子碰撞斯塔克展宽（`semi_empirical_scaling`）。
- **A2 均匀平板自吸收**（`src/arspectwin/spectra/self_absorption.py`）：实现含受激发射修正的逐线光学厚度 $\tau(\lambda)$ ，委托既有 `propagate_uniform_slab_on_grid`，支持玻尔兹曼下能级与磁控溅射 Ar I 4s 亚稳态密度覆盖（`explicit_4s_metastable_override`）。
- **A3 Ar II 离子线与连续谱**（`src/arspectwin/atomic/nist.py`、`src/arspectwin/spectra/continuum.py`）：NIST 解析器扩展 `species` 参数并接入本地 SHA-256 强校验的 NIST ASD v5.12 Ar II 导出（清单 `data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml`，200–1100 nm 共 296 条完整跃迁线）；新增全 SI 推导的自由–自由轫致辐射与 Biberman 自由–束缚复合连续谱。
- **全栈集成与验证**：宽波段工作台新增 DCMS / HiPIMS / 层次 1 工况预设、A1/A2/A3 控制面板、Ar I / Ar II 分物种账本筛选与 $\tau_0$ 诊断；`ruff check .` 0 错、`mypy src backend` 445 文件 0 问题、前端 `oxlint` 0 warning / 0 error、`vite build` 通过；后端与新物理测试 98 passed / 1 skipped（CI 无本地 raw 过滤 20 passed）；浏览器端到端实跑 HiPIMS 峰值工况（628 线、56,794 网格点、 $\tau_{0,\max}=2.244$ 、独立 SHA-256 复验通过）0 控制台错误。

## 2026-12-06 公开库模拟系统、实验接口保留与可观测性收口

本阶段保持 `src/arspectwin/` 物理公式、容差、哈希契约与 `EXP-AR-v1.0.0` 真实实验接口不变，先基于公开数据库与通用可配置仪器模板补齐模拟工作台并完成 P2 可观测性收口：

- **公开库正演与含噪模拟反演（4 个新页面）**：接入 Ar I 宽波段全光谱模拟（层次 1：NIST ASD v5.12 原始导出 200–1100 nm 全部 332 线 / 123 能级，支持 $T_\mathrm{exc}, n_\mathrm{Ar}, L, T_g$ 热多普勒展宽与截断配分函数、自适应非均匀源网格及像素/谱线 CSV 与 NPZ 独立 `/validate`）、M1 公开库模拟（12 线）、M2 约化 CR 公开库模拟（NIST + LXCat Puech + NGFSRDW v0.2.0，15 态 139 过程）以及 M1 含噪模拟反演与 Fisher 可辨识性诊断。
- **真实实验接口保留（1 个只读页面）**：新增「实验数据接口」面板（`GET /api/experiment/status`、`POST /api/experiment/inspect-intake`），只读呈现 `EXP-AR-v1.0.0` 标定/预处理契约与 `data/calibration/` 就绪态；当前按计划暂不接入真实仪器参数与实测数据，保留接口（`awaiting_experimental_data`）。
- **P2 可观测性收口**：13 个历史只读 `/status` 端点与 `/api/runs/{backup,restore}` 全部脱敏宿主机绝对路径并返回仓库内相对路径 `missing` 清单；新增 [backend_error_codes.zh.md](backend_error_codes.zh.md) 统一说明错误码与校验边界。
- **验证证据**：`arspectwin.verify` 通过（`ruff` 0 错、`mypy src backend` 440 文件 0 问题、`pytest tests/test_backend_*.py` `72 passed`、`npm run lint` 0 error / 15 warnings、`npm run build` 成功）；本机 CI 等价全量测试首跑 3229 passed（61 条回环 HTTP 用例受宿主机 `HTTP_PROXY` 返回 400），清空代理并设 `NO_PROXY` 后 22 个回环测试文件 `263 passed / 0 failed`；浏览器端到端检查 4 个新页面与 1 个历史 blocked 页均 0 控制台错误。
- **限制不变**：公开库模拟结果均为 `simulation_assumption_only`，不代表具体仪器标定或实测验证；真实仪器配置与实测数据待后续接入。

## 2026-12-05 全栈工作台（0.2.0）

本阶段未改变核心计算库、哈希/身份与 receipt 体系，新增统一 Web 工作台与工程门槛：

- 13 个只读页面迁入 React（M1 Demo/研究/曝光/预测/恢复；M2 检索/机制/混合/节点/五温度比较/反演/节点对比/像素残差）；
  31 个遗留门户统一启动、参数表单与 iframe 回退。缺本地科研产物时 `/status` 返回 200 + `available=false`，
  `catalog/metadata/views` 返回 409，不返回零数组或空曲线。
- FastAPI 单端口同源托管 `frontend/dist`，离线可运行、无 CDN；入口 `arspec-web` /
  `Start-ArSpecTwin-Fullstack.ps1`，一键验证 `arspec-verify`。
- 质量：`mypy strict` 覆盖 `src` 与 `backend`（不再整包关闭 `warn_return_any`）；CI 增加前端 lint/build
  与后端专项测试；CI 等价全量 **3263 passed / 37 skipped / 334 deselected / 0 failed**
  （37 skipped 全部为本地科研产物未分发，非代码缺陷）。
- 四轮独立复审收敛至 **Critical 0 / Required 0**；期间修复 `run_id` 路径逃逸、共享常量门户 CSP、
  前端对 `scan_accumulated_counts` 的二次聚合、类型门禁整包关闭。
- 限制不变：本机仍缺全部本地科研产物，13 个页面未做真实数据实跑；物理闭合、参数唯一性与实测精度
  仍未证。

## 当前边界、阻塞项与历史归档

- **工程与软件基线**：当前软件包元数据版本号为 `0.2.0`（科研原型）；开发解释器为项目内 `.venv`（Python 3.12 / 3.13，本机为 3.13.17），历史工作流兼容目录联接 `.venv-engineering-20261023` 保留在本地不入库。
- **长期阻塞项（需人工决策或外部数据）**：
  - 真实实验与标定：`EXP-AR`、`EXP-AR-SR430`、`V04-W4`、`ARII-EXP`（待同域标定、匹配暗测与独立放电实测）。
  - 科学数据与物理审查：`V04-W2` / `ARII-POP`（Ar II 态分辨动力学）、`B4 / C751`（候选 BSR 阈值与通道适用性）、`EEDF-PHYS`（能隙口径与近阈值物理）。
  - 工程与法务：`B5`（冻结产物绝对路径迁移方案）、`V03-REL`（根目录 `LICENSE` 为 MIT，`pyproject.toml` 为专有科研原型，待负责人确认）。
- **历史阶段正文归档**：2026-10-28 阶段的旧版项目状态正文（含 `JC1–JC3` 联合工况、旧 M2 里程碑表、阈值政策对照与历史工程说明）已原样归档至 [history/project_status_20261028.zh.md](history/project_status_20261028.zh.md)；更完整的历史流水账见 [progress_log.md](progress_log.md) 与 [tasks/todo.md](../tasks/todo.md)。
