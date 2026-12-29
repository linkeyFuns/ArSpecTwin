<!-- R3.2 history archive index -->

# 当前任务

## R4.1 氩 CR 光谱正演

- VERIFYING。基线 `main@2afd859`，任务分支 `codex/r4-1-ar-forward`。
- 已验证独立源谱、可选观测、同路径跨入口计算、旧身份复算、三个真实标准工况、48 工况批量与恢复。以 R4.0 相同的单线程设置复算后，既有 27 工况的布居、源谱与适用域逐项一致。
- 复核 9 个电离态、14 个缺失分支与 T03 候选终态，按三个标准工况的当前通量和谱线贡献排序。候选数据准入等待终态身份、单位验证及负责人批准。
- 全量回归仍有验收项待闭合。步骤和使用方法见 [操作说明](docs/MANUAL.zh.md#r41-氩-cr-光谱正演)。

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
