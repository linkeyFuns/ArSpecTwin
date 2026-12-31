<!-- R3.2 history archive index -->

# 当前任务

## R4.6 氩原子动力学关键通道补全与物理收敛

- 本地完成，待独立复审。分支 `codex/r4-6-excitation-fac-closure` 基于 `main@ae6282f`。WP1 完成 811.75/750.59 nm 源项非负分解、3d 态 E1 与 AKD82 激发表审计及 ADF15 同口径对照；WP2 RR 严格积分门禁与 32/64/分段 96 网格复算完成，分段重叠不一致未准入；WP3 四个高贡献 Ar II 态映射均因 LS 项混合不唯一未准入（0 条），RR/DR 方向与来源边界已登记；WP4 E1 本地候选与 Top-25 六工况对照完成，全部数值接受，截断基线仍为 2/12 与 0/6。冻结模型、默认 `crv12_306state` 与既有门禁不变。详见 [R4.6 报告](docs/R4_6_EXCITATION_AND_FAC_CLOSURE.zh.md)。

- 整改 R4.6.1 已完成并本地复测：R1 候选产物独占写入/一致复用；R2 RR 至少 3 点、低能尾界与积分质量/物理准入分离；R3 两条谱线直接/间接复合分项修正并重跑；R4 分段能量网格强制校验；R5 E1 候选独立 SourceRecord 绑定。候选数据集 SHA-256 更新为 `7735dc6cbbf342df17ee2f03361f5da2f2fdf55d393cadf96302d04692caad62`，数值结论不变；仍待全新独立只读复审。

## R4.5 氩跨价态动力学与复合级联

- 已验证。560 态逐通道通量、811.75 nm 真空线源项归因、4s 和 3d 两套 FAC 网格及灵敏度。
- 已验证。72 次截断求解通过数值验收。原判据保持节点 2/12、两种连续策略各 0/6。585 态变体完成资产恢复、CLI、REST、Edge、导出、归档和复算。
- 受阻。部分低态 FAC RR 仍有网格差异，新增 Ar II 高贡献态跨价态映射和物理准入待完成。详见 [R4.5 实测](docs/R4_5_RECOMBINATION.zh.md)。
- 整改。独立只读复审（固定提交 `25c89bb`）提出的 R-1（超能级壳层归因）与 R-2（`outputs/r4-5/` 备份与 PR 交接记录）已处理：5 个 Rydberg 超能级单列，报告占比、减半速率数与 3d 能差已重算更正；未入库产物备份至主仓库 `outputs/r4-5/`，96 个文件、4,505,155,174 字节，树清单 SHA-256 `78bef2af7823fd0da9c5063132b21af45003534465131223e36690b285330f07`。整改提交仍待全新独立只读复审。

## R4.4 氩 CR 模型与原子动力学

- 已验证。565、570、585 态 Ar II 内部扩展对照各完成六个工况。FAC T03 电离、三体复合和辐射复合进入独立本地敏感度对照。两条 FAC 基态 RR 对照量化低密度影响。
- 已验证。外部报告工况身份和联合资产哈希、真实 ColRadPy 与 ADF11/ADF15 对照、连续谱和光学厚度工作台、CLI/API 及保存复算。#85 四项旧审查已关闭。
- 受阻。高贡献态 FAC 跨价态映射、可信域扩大、候选常规目录准入和新提交独立审查待完成。详见 [R4.4 实测](docs/R4_4_AR_CR_CLOSURE.zh.md)。

## R4.3 证据收口

已验证并完成。基线 `2edd7f6`，本地分支 `codex/r4-3-evidence-closure`。
48 条历史回放证据已核对，严格及受限工况 CLI/API 已实测。来源配置哈希与外部验证契约负例通过。
独立实验及全库回归未运行。见 [核验报告](docs/R4_3_EVIDENCE_CLOSURE.zh.md)。

## R4.2 氩等离子体物理模型完善与可信正演能力扩展

- PR #85 整改复验。ColRadPy 实际运行六工况，Voigt 入窗和仪器面积已校正，浏览器保留连续温度和气压字段，R4.1 的 48 个历史工况逐项复算通过。两套候选数据集已核对哈希并从独立资产根恢复。合并验收以固定提交 CI 与独立审查为准。
- R4.3 科研验证。两种插值策略已在六个离网格工况按既有同源截断判据比较。扩展 FAC 组态计算、连续谱和光学厚度离线结果保存在 `reports/r4-3/`，跨价态候选仍需逐态映射和准入验证。

- 基线 `main@53096b6`，任务分支 `feat/r4-2-physics-and-domain`；负责人决策 `1A 2A 3A 4A`。不改动 4 套冻结模型资产、默认 `crv12_306state`、`EXP-AR-v1.0.0` 或 `contract_v2.py`。
- 已完成：WP1 版本化连续电子温度候选（`continuous_upsilon_logte_v1` / `continuous_upsilon_te_v1`，560 态节点零误差、128,345 对激发详细平衡残差 $2.22\times 10^{-16}$ 、1,178 对电离/TBR 残差 $0.0$ ）；WP2 FAC 1.1.5 C 源码单位证实（ $10^{-16}\,\mathrm{m^3\,s^{-1}}$ ）、7 对等能态 `collisional_mixing` 正式契约与单因素验证、T03/9 态敏感度分析、14 缺失分支 WSL FAC 实跑、205 个新增 Ar II 态贡献排序及 2 个本地候选构建；WP4 `physical_voigt_v1` 物理展宽及连续谱/自吸收可行性审查；WP5 波长分辨体发射系数、气压/ $T_g$ 状态契约、批处理版本绑定与全端（Python/CLI/API/Web）贯通；WP6 ColRadPy 1.1 多工况 + OPEN-ADAS ADF11（`scd89`/`acd89`）独立外部对照。详见 [R4.2 报告](docs/R4_2_PHYSICS_AND_DOMAIN_REPORT.zh.md)。
- 独立只读复审（固定提交 `f1fdcfc`）：`Critical: 0`，`Required: 2`，`Suggestion: 3`。两项 Required（`draftMatchesRequest` 漏判新增字段、`_COMPILED_CACHE` 缺 `weakref` 生命周期绑定）及电离/TBR 实测残差填充已于 `47ce6ae` 修复并通过定向复测。
- 负责人审批（2026-12-29，`1 登记 2 批准 3 授权`）：已将 `crv13_mcelroy250_r42_zero_gap_candidate` 与 `crv13_mcelroy45_r42_t03_candidate` 登记进 `configs/models/cr_model_registry_v1.0.0.json` 和 `configs/models/cr_data_manifest_v1.0.0.json`（均保持 `evidence_summary: null`，不继承父模型主适用域；默认 `crv12_306state` 不变），并授权推送 `feat/r4-2-physics-and-domain` 向 `main` 提交 PR（不自动合并）。

## R4.1 氩 CR 光谱正演

- 固定提交 `04062df` 已独立只读复审。精确源谱身份及旧归档只读兼容修复见 `fd062dd`，该提交复审 Critical=0、Required=0。旧条件身份继续保留历史舍入规则。
- 常规最终回归 4091 通过、38 跳过、429 排除。未过滤回归 4378 通过、38 跳过、80 失败、62 错误；142 个失败或错误与上轮完全相同。旧 M1/M2 产物、兼容清单及 NGFSRDW 原始字节仍缺失或不匹配。全量验收仍受阻。日志见本地 `reports/r4-1-review/`。

- 正演功能已验证，全库验收 BLOCKED。基线 `main@2afd859`，任务分支 `codex/r4-1-ar-forward`，功能验收提交 `d6d2481`。
- 已验证独立源谱、可选观测、同路径跨入口计算、旧身份复算、三个真实标准工况、48 工况批量与恢复。以 R4.0 相同的单线程设置复算后，既有 27 工况的布居、源谱与适用域逐项一致。
- 复核 9 个电离态、14 个缺失分支与 T03 候选终态，按三个标准工况的当前通量和谱线贡献排序。候选数据准入等待终态身份、单位验证及负责人批准。
- 58 项定向回归、44 项前端行为测试、21 项浏览器测试、19 项实测覆盖率架构检查通过。未过滤回归 4373 通过、38 跳过、80 失败、62 错误。常规筛选回归 4085 通过、38 跳过、429 排除，CR v1 历史定量用例在单线程下失败、以双线程单独复跑通过。步骤见 [操作说明](docs/MANUAL.zh.md#r41-氩-cr-光谱正演)。

## R3.2 架构治理与代码仓库整理

- 状态为 DONE，已通过 PR #82 合并为 `a19a8b6`。固定提交 `3fb7d17` 的独立只读审查为 APPROVE，Critical=0 / Required=0。
- 已落实：负责人决策 1A（MIT 源码许可与数据许可分离）、2（R2 之前 4 份历史文档逐字节归档至 `docs/history/`，体积 -96.9%）、3A（D0–D3 + 独立外部验证层 ADR-0031）、4A（Web 启动分离安装/构建并校验 `index.html + assets/`）；CLI/后端/前端三大文件模块化；消除 4 组模块环（6 → 2）；`r4_audit_model_sources.py` 去硬编码；全库分类清单与 ADR-0032。详见 [R3.2 报告](docs/R3_2_CONSOLIDATION_REPORT.zh.md)。

## R4.0 氩 CR 首批科研复算与数据来源

- 已验证。PR #80 合入 `main@f534d87`，主线常规 CI 通过。本轮从该提交复算三个耦合模型的公共网格。
- 已验证。27 个模型工况和 54 份虚拟观测通过数值验收。适用域内 8 个，受限 19 个。新增 Ar II 45 态和 250 态的单工况 ColRadPy 同矩阵对照。证据保存在本地 `reports/r4-ar-cr-f534d87/`。
- 已验证。四套模型的直接来源和溯源文件校验、逐过程数据来源矩阵与反向过程标签审计详见 [R4 冻结模型来源审计](docs/R4_DATA_PROVENANCE_WORKFLOW.zh.md)。
- 待核。OPEN-ADAS 系统纳入或分发的适用书面回执、衍生链路和跨价态过程准入。先按本地研究用途完成证据核对。

## R3.1.2 工程终审与 R4.0 科研准备

- 已验证。PR #80 基线 `78ba7e5`。真实 560 态整谱识别、100 份工程归档性能、真实 CLI/API 归档复算已完成。[工程验收说明](docs/R3_1_2_CR_ENGINEERING_CLOSURE.zh.md)
- 验证中。固定提交独立复审和完整 CI 是合并前的验收条件。
- 整改。PR #80 的首次远端类型检查在 NumPy 2.6.0 出现回归。质量检查安装采用已验证的 NumPy 2.5.5，前端、未过滤测试和软件安装依赖保持自身解析范围。
- 待执行。R4.0 正式计算从阶段 A 合并后的主线开始。[复算方案](docs/R4_AR_CR_RESEARCH_PLAN.zh.md)

## R3.1.1 CR 科研工作台可靠性与产品可用性收敛

分支 `codex/r3-1-frontend-cr-workbench`（PR #80，基线 `862c298`）。[验收计划](tasks/plan.md#r311-cr-科研工作台可靠性与产品可用性收敛2026-12-28) · [报告](docs/R3_1_1_CR_WORKBENCH_RELIABILITY.zh.md)

| 工作包 | 状态 | 验收证据 |
|---|---|---|
| R311-01 大数组绘图稳定 | DONE | 循环/归约极值、二分/包络采样、峰值弱线保留；48k–300k 单测与 300k+3×144k E2E。 |
| R311-02 复算原子性与完整归档 | DONE | 受控 runs/cr_research 完整归档 + 统一运行清单；保存端点权威重算、manifest 与结果逐字段校验；仅核验通过后更新，异常独立记录；6 项后端/43 项单测/真实 E2E。 |
| R311-03 全合法扫描模式 | DONE | 固定 ne Te/ne + 准中性 Te；准中性 ne 明确拒绝；关系图与完整导出；单测/真实 E2E。 |
| R311-04 同工况比较语义 | DONE | 跨 model_scope 禁止混比、逐模型独立身份、仅同网格叠加；单测/真实 E2E。 |
| R311-05 状态/精度/界面与分析 | DONE | 默认模型遵守注册表、精确参数、draft/pending/result/stale/error 分离、模型跃迁表 vs NIST 识别、三视口截图。 |
| R311-06 独立审查与 PR | VERIFYING | 待最终固定提交、全新只读审查与远端 CI；不自动合并。 |

## R3.1 前端架构收敛与 CR 科研工作台整合

分支 `codex/r3-1-frontend-cr-workbench`（基线 `main@21e0bbf`）。[验收计划](tasks/plan.md#r31-前端架构收敛与-cr-科研工作台整合2026-12-28) · [报告](docs/R3_1_FRONTEND_CONVERGENCE.zh.md)

| 工作包 | 状态 | 验收证据 |
|---|---|---|
| UI-01 导航与信息架构 | DONE | 五区导航默认氩 CR 模拟；旧重复 CR 面板删除；高级/夹具入口明确标注。 |
| UI-02 共享 CR 状态与结果流 | DONE | `crResearch` 状态、stale 保留、保存摘要/复算/载入、共享光谱分析；单测 28 passed。 |
| UI-03 科学参数与质量状态 | DONE | 角色分组、冻结节点元数据、动态表单、预检、运行前后质量与折叠详情；目录测试 2 passed。 |
| UI-04 科研光谱与对照扫描 | DONE | 可交互定量 `SpectrumChart`；真实模型对照与 Te/ne 扫描 E2E。 |
| UI-05 端到端与截图 | DONE | 默认 E2E 13 passed / 1 skipped；显式资产根 strict 与真实 McElroy45 对照通过；本地前后截图已生成。 |
| UI-06 独立审查与 PR | PENDING | 待提交 PR、CI 与独立只读复核；不自动合并。 |

## M10 Integration & Research Readiness

基线 `main@fb9785e`，分支 `codex/crv13-m10-research-readiness`。[验收计划](tasks/plan.md#m10-integration--research-readiness)

| 工作包 | 状态 | 验收证据 |
|---|---|---|
| RC-01 集成 | DONE | #67–#72 已合并，使用单一收敛草稿 PR #73；累计差异及未跟踪目录已核对。 |
| RC-02 语义 | VERIFYING | 十二工况行为回归通过，复算中；M9 历史对照，M10 单独报告物理更新、截断和数值验收。 |
| RC-03 数据缺口 | DONE | 登记来源、已知敏感度与未知影响，保持速率字节及既有判据。 |
| RC-04–05 工作流和资产 | DONE | CLI/API 实跑、现有工作台选择；122 项隔离恢复、20 个日志无碰撞、独立安装与域外结果已验证。 |
| RC-06–08 验收和交付 | VERIFYING | 固定 SHA 的全量、科学复算及独立复审以 PR #73 与本地验收记录为准。 |


## 历史任务归档

R2 之前的历史任务记录已逐字节只读迁入 [tasks_pre_r2_20261227.md](docs/history/tasks_pre_r2_20261227.md)（零删改，保留全部哈希与证据）。
