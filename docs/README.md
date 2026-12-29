# docs/ 索引

- [R2 架构收口报告](R2_ARCHITECTURE_CLOSURE_REPORT.zh.md) · 当前唯一科研使用说明、统一模型入口、McElroy 科学证据、250 态内部对照与数据缺口表。
- 历史审计证据：[M10 理论光谱科研收敛](CRV13_M10_RESEARCH_READINESS.zh.md) · [McElroy 2024 Ar II 报告](MCELROY_2024_AR2_REPORT.zh.md)（非当前入口，保留冻结模型与历史证据）。

本目录收纳项目的说明书、物理与架构文档、阶段记录与专题设计说明。为兼顾**人类读者**与**编程智能体（Agent）**快速检索，核心文档集中列于下方。

---

## 1. 给人看（人类读者推荐顺序）

| 顺序 | 文档 | 说明 |
|---|---|---|
| 1 | [MANUAL.zh.md](./MANUAL.zh.md) · [English](./MANUAL.en.md) | **项目说明书（速览版）**（以 F1–F6 六幅 16:9 图为骨架，20–30 分钟看懂全貌） |
| 2 | [guide/README.md](./guide/README.md) | **系统实践指南（4 篇 10 章 + 2 附录）**（操作与模块速查参考） |
| 3 | [textbook/README.md](./textbook/README.md) | **跨学科系统教材（7 篇 18 章 + 4 附录 + 18 可运行实验 + 12 规范图）**（贯通等离子体物理、光谱学、仪器、实验、科学计算、CI 与 Agent 工程） |
| 4 | [16:9 项目说明图集](./assets/project_overview_16x9_20261206/README.md) | F1–F6 中英文对照高清 PNG / 可编辑 SVG / PDF |
| 5 | [PROJECT.md](./PROJECT.md) | 项目目标与边界 |
| 6 | [PHYSICS_MODELS.md](./PHYSICS_MODELS.md) · [PHYSICS_AUDIT.md](./PHYSICS_AUDIT.md) | 物理方程、单位、适用条件与 L0–L6 物理审查 |
| 7 | [launch_scripts.zh.md](./launch_scripts.zh.md) | 全部启动入口与环境前置清单 |
| 8 | [ADD_A_HOST.md](./ADD_A_HOST.md) | 换一台机器接管开发 |

## 2. 给 Agent 看（接管与协作必读）

| 顺序 | 文档 | 说明 |
|---|---|---|
| 1 | [../AGENTS.md](../AGENTS.md) | 编程智能体统一规约（硬约束、测试口径、Git 与汇报规范） |
| 2 | [ARCHITECTURE.md](./ARCHITECTURE.md) | 软件分层、真实包级依赖现状与四条主干数据流 |
| 3 | [project_status.zh.md](./project_status.zh.md) · [en](./project_status.en.md) | 当前阶段实测状态与未闭合边界 |
| 4 | [backend_error_codes.zh.md](./backend_error_codes.zh.md) | 全栈后端 HTTP 状态码、`/status` 缺失清单与校验边界 |
| 5 | [../TASKS.md](../TASKS.md) · [../tasks/todo.md](../tasks/todo.md) | 任务总览与逐轮留痕 |
| 6 | [开发与科研标准](standards/README.md) | 工程、科学、数据、架构、测试、协作、汇报和发布 |
| 7 | [V0.3 基线](V03_BASELINE.zh.md) · [V0.4 交接](V04_DELIVERY.zh.md) · [V0.5 正演](V05_FORWARD_ENGINE.zh.md) · [V0.5-B 观测](V05B_OBSERVATION.zh.md) | 阶段实测、统一正演、网格收敛与双仪器观测边界 |
| 8 | [V0.9.2 验收整改报告](V092_ACCEPTANCE_REMEDIATION_REPORT.zh.md) · [19 项架构合规报告](reports/architecture-compliance.md) | V0.9.2 科学契约闭合（C01–C11）、19 项自动化守卫与 $G _ {\mathrm{next}}$ 准入结论 |
| 9 | [V0.9.3 工作台验收报告](V093_WORKBENCH_ACCEPTANCE.zh.md) | 参数来源、请求与产物身份、浏览器验收及 V0.10 准入 |
| 10 | [V0.10-A Ar II 数据可用性审查](V010A_ARII_DATA_AUDIT.zh.md) · [V0.10 科学模型扩展方案](V010_MODEL_EXTENSION_PLAN.zh.md) · [V0.10-A 验收报告](V010A_ACCEPTANCE_REPORT.zh.md) | Ar II 四态数据矩阵、模型层次 A–D 设计、仪器 ILSF 坐标修复与 V0.10-B 准入 |
| 11 | [V0.10-B 受控总氩/电荷账本约束](V010B_COMPOSITION_CLOSURE.zh.md) | 层次 C 受控账本、独立布居显式化、边界声明与验证 |
| 12 | [V0.10-C 层次 C 收尾与补强](V010C_LAYER_C_CLOSURE.zh.md) | 层次 C 定义与证据身份确认、前端只读展示、S6/S7 处置与复核清单 |
| 13 | [V0.10-E 氩原子动力学数据审查与耦合模型准入](V010E_ARGON_KINETICS_ADMISSION.zh.md) | 数据可用性与授权矩阵、态分辨映射、速率核验及双电荷态设计 |
| 14 | [V0.10-E 后续：低电荷复合来源核对与 OPEN-ADAS 许可申请草稿](V010E_LOW_CHARGE_RECOMBINATION_LICENSE.zh.md) | Ar 目录低电荷 RR/DR 缺口复核、逐文件授权范围、待决缺口与许可申请草稿 |
| 15 | [V0.10-E 原子数据规范与耦合 CR 验证](V010E_ATOMIC_INFRASTRUCTURE.zh.md) | 规范表、数据准入、解析算例和 V0.10-F 接入顺序 |
| 16 | [V0.10-F 数据接入前置：接入规范、数据需求矩阵与适配骨架](V010F_DATA_INTAKE_PREP.zh.md) | 结构化元数据、准入门禁、回执模板、Ar I/Ar II 需求矩阵与合成适配骨架 |
| 17 | V0.10-F1/F2：[ADF 格式说明](V010F1_ADF_FORMAT_REFERENCE.zh.md) · [个人研究手册](V010F1_PERSONAL_DATA_RESEARCH_GUIDE.zh.md) · [23 态反应矩阵](V010F1_TARGET_NETWORK_MATRIX.zh.md) · [低电荷缺口](V010F1_LOW_CHARGE_RECOMBINATION_GAP.zh.md) · [Ar III 边界](V010F1_ARIII_BOUNDARY_PLAN.zh.md) · [接入清单](V010F1_DATA_INTAKE_CHECKLIST.zh.md) | 公开 ADF04/07/11 规范与合成解析器、个人研究手册、23 目标态矩阵、低电荷/Ar III 与许可后接入清单 |
| 18 | [V0.11-A 数据独立的耦合碰撞辐射计算引擎](V011A_COUPLED_CR_ENGINE.zh.md) | 解析器 R1–R3、多能级/多电荷态 CR 引擎、合成正演与归档链路、科学状态解耦及 V0.11-B 计划 |
| 19 | V0.11-B/C/D 与 V0.12-A：[引擎可靠性](V011B_ENGINE_RELIABILITY.zh.md) · [时间分辨光谱](V011C_TIME_RESOLVED_SPECTRA.zh.md) · [虚拟实验与灵敏度](V011D_VIRTUAL_EXPERIMENTS_SENSITIVITY.zh.md) · [耦合 CR 反演](V012A_COUPLED_CR_INVERSION.zh.md) · [ADR-0030](decisions/ADR-0030-coupled-cr-timeline-solver-boundaries.md) | 身份传播/归档契约/数值重放、时序与曝光积分、扫描/局部可辨识性/不确定度、统一合成反演与证据归档 |
| 20 | V0.12-B：[科学契约与工程可靠性](V012B_SCIENTIFIC_CONTRACT.zh.md) | 观测/仪器绑定、科学运行身份、参数消费、波段外灵敏度标记、归档兼容与 Windows HTTP 稳定性 |
| 21 | V0.12-C：[多时域联合光谱诊断](V012C_JOINT_DIAGNOSIS.zh.md) | 多窗口/多波段联合观测集合、共享/局部参数绑定、联合与单窗口比较、重叠窗口非独立约束与失配拒诊 |
| 22 | V0.12-D：[数值验证、模型评估与性能](V012D_VALIDATION_PERFORMANCE.zh.md) | 解析/级联/边界/极端速率/电荷守恒/曝光积分基准、证据等级防线、重复恢复统计与结果不变缓存性能基准 |
| 23 | V0.13-A：[统一科研工作台整合（合成耦合 CR）](V013A_UNIFIED_WORKBENCH.zh.md) | 单一权威服务/任务注册/CLI/REST/React 子页、扫描/灵敏度/联合诊断/归档查询重放、取消/过期/失败 E2E |
| 24 | V0.13-B：[实验数据与研究准备适配](V013B_RESEARCH_PREPARATION.zh.md) | 规范化只读文件接口、波长/响应标定复用、来源/单位/时间箱/积分窗口、理论-观测对齐残差与缺失原因阻塞 |

---

## 3. 目录与分区

| 分区 | 位置 | 内容 |
|---|---|---|
| 核心顶层文档 | `docs/*.md` | `MANUAL.*`、`ARCHITECTURE.*`、`PHYSICS_*`、`project_status.*` 等 |
| 系统实践指南 | [guide/](./guide/README.md)（13 份分章文档） | 4 篇 10 章 + 2 附录的完整技术指南与操作参考 |
| 跨学科系统教材 | [textbook/](./textbook/README.md)（23 份正文 + 18 实验 + 12 规范图） | 7 篇 18 章 + 4 附录：以光谱平台构建为主线讲透七大学科与 CI/Agent 实战 |
| M1 专题说明 | `docs/m1/`（287 份 `m1_*`） | M1 窄波段正演、曝光、反演、消融与演示专题 |
| M2 专题说明 | `docs/m2/`（222 份 `m2_*`） | M2 约化 CR、截面、温度库、残差与机制诊断专题 |
| 阶段笔记与审计 | `docs/notes/`（86 份） | 历史说明书、基线报告、配置/迁移/环境专题说明 |
| 架构决策 | [decisions/](./decisions/) | 重要技术决策及兼容验证 |
| 来源与许可 | [provenance/](./provenance/) | 第三方数据来源、许可、LXCat 适配策略 |
| 模型快照 | [models/](./models/) | 模型/拓扑的一次性说明 |
| 智能体使用记录 | [ai_usage/](./ai_usage/) | 与编码智能体协作的约定与记录 |
| 图片资源 | [assets/](./assets/) | 规范图集与文档插图（含 [16:9 项目说明图集](./assets/project_overview_16x9_20261206/README.md) 与 [科研图稿规范 v2](./scientific_figure_style_20261030.zh.md)） |
| 历史归档 | [history/](./history/) · [progress_log.md](./progress_log.md) | 早期规划、2026-10-28 旧状态页归档（`project_status_20261028.*.md`）与历史阶段日志（历史说明书已归入 `notes/`） |
| R1 架构收敛 | [R1_ARCHITECTURE_REPORT.zh.md](./R1_ARCHITECTURE_REPORT.zh.md) · [R1_ARCHITECTURE_INVENTORY.json](./R1_ARCHITECTURE_INVENTORY.json) | 全仓库盘点/迁移映射、CR 模型注册表与统一核心路径、306 态高态分类修正、PR #60–63 堆叠状态 |
| R1.1 架构收口 | [R1_1_ARCHITECTURE_CLOSURE_REPORT.zh.md](./R1_1_ARCHITECTURE_CLOSURE_REPORT.zh.md) · [R11_ARCHITECTURE_CLOSURE_SUMMARY.json](./R11_ARCHITECTURE_CLOSURE_SUMMARY.json) | 可迁移数据清单/隔离恢复、统一 SI 速率求值、全矩阵残差/守恒/缺失指标、306 态 12 工况冻结 |
| CR v1.3 定向物理 | [CRV13_REPORT.zh.md](./CRV13_REPORT.zh.md) · [CRV13_SPD_ASSEMBLY_SUMMARY.json](./CRV13_SPD_ASSEMBLY_SUMMARY.json) · [CRV13_CONVERGENCE_SUMMARY.json](./CRV13_CONVERGENCE_SUMMARY.json) | n=11–20 s/p/d 显式 FAC 模型、同数据约化/单因素对照、12 工况对照与候选决策（保留 v1.2 默认） |
| CR v1.3 M1 | [CRV13_M1_CONTROLS_REPORT.zh.md](./CRV13_M1_CONTROLS_REPORT.zh.md) · [CRV13_M1_CONTROLS_SUMMARY.json](./CRV13_M1_CONTROLS_SUMMARY.json) | 同源同截断显式/约化对照、准中性电子密度反馈分离、同截断交叉验证 |
| CR v1.3 M2–M3 | [CRV13_M2_M3_REPORT.zh.md](./CRV13_M2_M3_REPORT.zh.md) · [M2 装配摘要](./CRV13_M2_ASSEMBLY_SUMMARY.json) · [M3 回归摘要](./CRV13_M3_REGRESSION_SUMMARY.json) | 完整 11 组低态 FAC CE（26260 对）、19p/20p 混合重叠映射、电离/TBR/辐射审计、精确稳态约化、同源截断 A/B 段回归与资产清单 |
| CR v1.3 M4 | [CRV13_M4_REPORT.zh.md](./CRV13_M4_REPORT.zh.md) · [M4 装配摘要](./CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json) · [M4 回归摘要](./CRV13_M4_REGRESSION_SUMMARY.json) | HI_BASE↔HI_FG 12,384 对高态间 FAC CE、六组控制对照、M2 数据精确约化/详细平衡、低能 DR 终态审计与 M4 12 工况回归 |
| CR v1.3 M5 | [CRV13_M5_REPORT.zh.md](./CRV13_M5_REPORT.zh.md) · [M5 修正装配](./CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json) · [M5 公平截断摘要](./CRV13_M5_FAIR_CUTOFF_SUMMARY.json) · [M5 身份证据](./CRV13_M5_LEVEL_IDENTITY_SUMMARY.json) | 含同源高态间碰撞的 C10_hh 公平截断对照、BasisTable 混合重叠能级身份核验与 9g J=8 修正装配、打印公式/bf-fb/chunk1 跨结构速率核验、M5 修正模型精确消元/详细平衡/DR 物种分解 |
| CR v1.3 M6 | [CRV13_M6_REPORT.zh.md](./CRV13_M6_REPORT.zh.md) · [M6 缺失筛选](./CRV13_M6_MISSING_PRIORITY_SUMMARY.json) · [M6 偏离修复](./CRV13_M6_DEVIATION_REPAIR_SUMMARY.json) · [M6 统一装配](./CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json) · [M6 回归](./CRV13_M6_REGRESSION_SUMMARY.json) | 38,889 对新增 FAC CE（s/p/d 跨段、FG 跨组态内部、高优先 FG↔s/p/d、低态）、498 对 ArII/ArIII 偏离修复、M6 统一模型与 12 工况/边际影响/净通量相消回归 |
| CR v1.3 M7 | [CRV13_M7_REPORT.zh.md](./CRV13_M7_REPORT.zh.md) · [M7 模型对照](./CRV13_M7_MODEL_CONTROL_SUMMARY.json) · [M7 阻塞线分解](./CRV13_M7_LINE_BLOCKING_SUMMARY.json) · [M7 统一装配](./CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json) · [M7 高精度对照](./CRV13_M7_HIGHPREC_CHECK_SUMMARY.json) · [M7 约化验收](./CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json) · [M7 Ar II 准备](./CRV13_M7_AR2_TAIL_PREPARATION_SUMMARY.json) · [M7 回归](./CRV13_M7_REGRESSION_SUMMARY.json) · [M7 近简并敏感性](./CRV13_M7_NEAR_DEGENERATE_SENSITIVITY_SUMMARY.json) | 42,567 对剩余 FAC CE（FG↔s/p/d、s/p/d 跨/同 n、FG 同组态、低态 4p–4p）、旧 38 对反转修复与 C10/E15 裁剪、阻塞线精确分解、精确消元/R20 验收/丢失通量、完整 261 级高精度近简并对照、Ar II 尾部数据准备与 12 工况/边际/近简并敏感性回归 |
| CR v1.3 M8 | [CRV13_M8_REPORT.zh.md](./CRV13_M8_REPORT.zh.md) · [M8 Ar II 电离闭合](./CRV13_M8_AR2_IONIZATION_SUMMARY.json) · [M8 RR 尾部](./CRV13_M8_RR_TAIL_SUMMARY.json) · [M8 DR 终态约束](./CRV13_M8_DR_TERMINAL_CONSTRAINTS_SUMMARY.json) | 密网格 FAC Ar II 4s/4p 电离闭合 21/35 缺口态与 63/63 配对 TBR 重建、n=21..26 RR 尾部简并度归一 1.67% tier15（能级畸变披露）、DR 终态统计分配与总通量守恒、关键工况回归与资产清单 |
| CR v1.3 M9 | [CRV13_M9_REPORT.zh.md](./CRV13_M9_REPORT.zh.md) · [M9 分支电离/TBR](./CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json) · [M9 高态碰撞](./CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json) · [M9 尾部/复合](./CRV13_M9_TAIL_RECOMBINATION_SUMMARY.json) · [M9 DR 敏感性](./CRV13_M9_DR_SENSITIVITY_SUMMARY.json) · [M9 验收](./CRV13_M9_ACCEPTANCE_SUMMARY.json) · [M9 发布](./CRV13_M9_RELEASE_SUMMARY.json) | 21 态分支五终态电离/统一 TBR、同 n 3,250 对完整带替换生成唯一 M9 560 态显式候选、经验高 n RR 尾部/14 电离缺口/43 复合母态上界、DR D 情景、12 工况+离网格+瞬态验收、模型注册与隔离恢复/统一入口端到端示例 |
| CR v1.3 M10 | [CRV13_M10_REPORT.zh.md](./CRV13_M10_REPORT.zh.md) · [M10 3d 缺口](./CRV13_M10_AR2_3D_GAP_SUMMARY.json) · [M10 跨 n 完整带](./CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json) · [M10 尾部变体](./CRV13_M10_TAIL_VARIANTS_SUMMARY.json) · [M10 验收](./CRV13_M10_ACCEPTANCE_SUMMARY.json) · [M10 发布](./CRV13_M10_RELEASE_SUMMARY.json) | 同源截断适用域/LOS/独立 BDF 瞬态、20 n 对跨 n 完整带替换、5 主导 3d 缺口闭合、尾部闭合变体与缺失分支审计、M10 最终模型注册/跨目录恢复/统一入口 |
| McElroy 2024 Ar II | [MCELROY_2024_AR2_REPORT.zh.md](./MCELROY_2024_AR2_REPORT.zh.md) · [源审计](./MCELROY_2024_AR2_SOURCE_AUDIT_SUMMARY.json) · [映射审计](./MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json) · [单因素回归](./MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json) · [250 态对照](./MCELROY_2024_AR2_250STATE_COMPARISON_SUMMARY.json) · [发布](./MCELROY_2024_AR2_RELEASE_SUMMARY.json) | 作者授权 ADF04 ITYP=3 固定列解析（250 态/31,125 对/20 温度/有符号极限）、45 态 LSJ/能量/NIST 审计映射、45 态单因素统一候选（回归 0/12，默认不变）、独立 250 态内部 CR 对照（不晋升） |
| R2 架构收口 | [R2_ARCHITECTURE_CLOSURE_REPORT.zh.md](./R2_ARCHITECTURE_CLOSURE_REPORT.zh.md) · [数据产品](./R2_DATA_PRODUCT_SUMMARY.json) · [McElroy45 验收](./R2_MCELROY_ACCEPTANCE_SUMMARY.json) · [McElroy 证据](./R2_MCELROY_EVIDENCE_SUMMARY.json) · [250 内部审计](./R2_250_INTERNAL_AUDIT_SUMMARY.json) · [集成验收](./R2_INTEGRATION_SUMMARY.json) | 统一注册表驱动模型清单、bundle 打包/恢复与独立目录三端一致；McElroy45 当前哈希绑定同源截断证据（有限域 2/12）、981+9 通道/关键线/详细平衡/光谱物种归因；250 态内部对照正式登记、205 新态缺口与 7 对等能/极小 A 审计 |
| R3.1 前端收敛 | [R3_1_FRONTEND_CONVERGENCE.zh.md](./R3_1_FRONTEND_CONVERGENCE.zh.md) | 默认 CR 工作区与五区导航、共享 `crResearch` 状态与结果流、角色分组模型/冻结节点约束、科研级交互光谱图、模型对照/扫描、保存运行复算与共享分析、前后截图和验证记录 |
| R3.1.1 CR 可靠性 | [R3_1_1_CR_WORKBENCH_RELIABILITY.zh.md](./R3_1_1_CR_WORKBENCH_RELIABILITY.zh.md) | 大数组绘图稳定与性能、完整本地归档与复算原子性、准中性扫描、独立比较条件记录、默认模型/精确参数、状态分离、NIST 峰位识别区分与桌面截图验证 |
| R3.2 架构整理 | [R3_2_CONSOLIDATION_REPORT.zh.md](./R3_2_CONSOLIDATION_REPORT.zh.md) · [资产清单](./R3_2_REPOSITORY_INVENTORY.json) · [ADR-0031](./decisions/ADR-0031-autonomous-cr-kernel-data-layers-and-external-verification.md) · [ADR-0032](./decisions/ADR-0032-legacy-entry-lifecycle-and-retirement-gates.md) · [历史归档](./history/README.md) | CLI/后端/前端模块化、模块环 6→2、D0–D3 与外部验证层契约、MIT/启动分离整改、R4 来源审计去硬编码、全库静态引用分类与全量验收 |

---

## 4. 检索示例与维护规则

```bash
# 按专题目录检索
ls docs/m1/*zh.md
# 按关键词全文检索
rg -l "光学厚度" docs/
```

- **命名约定**：核心文档中英成对（`.zh.md` / `.en.md`）；阶段文档带日期且只追加不覆盖旧结论。
- **链接规则**：新增顶层文档须登记到本索引；`reports/`、`migrations/`、`outputs/` 属于本地科研产物（不入库），在 GitHub 上链接不可用不属于死链。
- **历史保留**：历史材料移入 `history/` 或 `progress_log.md` 时保留原文，不做追溯性改写。
