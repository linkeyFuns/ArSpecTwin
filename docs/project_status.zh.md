<!-- R3.2 history archive index -->

# ArSpecTwin 当前项目说明与阶段进度

更新：2027-01-02（Asia/Shanghai） · [English](project_status.en.md) · [详细执行记录](progress.md)

PR #91 与 #92 已合入 `main@6543fe6`。R4.10 的 [PR #93](https://github.com/linkeyFuns/ArSpecTwin/pull/93) 已完成本地整改与复测，见 [审查整改](R4_10_CLOSURE_REPORT.zh.md#pr-93-审查整改2027-01-02)。[R4.11 计划](../tasks/plan.md#r411-dcms-零维全局模型与理论源谱) 已登记粒子和能量账本、放电预测与原子数据精化的验收条件。

R4.11 已在独立分支实现固定密度账本和冻结温度节点的准中性搜索，CLI、REST、浏览器共用服务。585 态真实候选的 2.0 eV 算例找到准中性正密度根，独立指定的吸收功率超差。详见 [R4.11 模型与复算](R4_11_DCMS_GLOBAL.zh.md)。

R4.13 已在本地分支 `codex/r4-13-forward-core-convergence`（起点 `main@8ace34b`，PR #93–#95 已合入主线）完成 Milestone M1 第 1 轮正演核心收敛：交付 L1 指定粒子状态内部 CR 求解器、双正演模式（ `specified_state` 与耦合 CR）统一输入契约、顶层电荷平衡残差与非准中性告警、三层光谱物理量语义及分物种虚拟仪器期望计数，并修复 `dcms_global.py` 单状态布居–光谱一致性（585 态实测 `max_species_density_rel_diff = 0.0` ）。仍为研究候选（未推送、未实验验证）。详见 [R4.13 报告](R4_13_FORWARD_CORE_CONVERGENCE.zh.md)。

R4.12 已在本地分支 `codex/r4-12-dcms-self-consistent` 交付 `dcms-global/2` 自洽 $(T_{\mathrm{e}}, \ln n_{\mathrm{e}})$ 求解器、L1 物理驱动能损与磁化圆柱输运模型、P2 过程组完整性守卫、NIST 精化独立研究候选、288 组多因素扫描（141 组闭合）与 `PVDPlasmaTwin` 纯文件跨项目真实联动，全部三套 Voigt 陷获代表工况均已闭合，雅可比条件数 `80,352.02`。仍为研究假设（未推送、未注册、未实验验证）。详见 [R4.12 报告](R4_12_DCMS_SELF_CONSISTENT.zh.md)。

## R4.10 DCMS 开放边界输运、辐射陷获与自吸收正演（闭合收尾历史记录）

在分支 `codex/r4-10-dcms-open-boundary`（基线 `04f486e`，阶段一 `7243b67`/`c9375e4` 已获独立 `APPROVE`，未推送）完成 R4.10 闭合收尾：新增 opt-in 双麦克斯韦 EEDF（调和平均 Bohm 有效温度）与 CLI 标志、同步 OpenAPI 与 React Web 工作台（折叠面板/一键预设/只读诊断与传输摘要），修复前端 `boundaryEquals` 与后端 `compare_results` 的 V8 大数整数往返 422（不改动摘要哈希）；Playwright Chromium E2E `3 passed / 1 skipped`（含开放边界 DCMS 保存与重载），第二资产根新进程归档复算 `0cae47547dae` 五项全通过。物理研究闭合 `F019` 根因（低密度 `RR/CI = 1,100.1` 属正常辐射主导， `F019→T07` 仅 `1.60%` ，DCMS 下 `0.0001` ），量化 44 条高置信度 NIST 差异线使 `415–455 nm` 蓝区下调 `56.25%` （不改冻结资产），并给出磁化约束准中性交叉点（ `2.0 eV` `1.533% Bohm` 、 `2.5 eV` `10.31% Bohm` ）与双麦克斯韦扫参及氩 CR 适用域矩阵。默认模型与闭合 0D 输出零改动；所有新增选项均标记 `simulation_assumption_only=True` 。[R4.10 闭合报告](R4_10_CLOSURE_REPORT.zh.md) · [第一阶段报告](R4_10_DCMS_OPEN_BOUNDARY_SPECTRUM.zh.md)

## R4.9.4 / R4.9.4a 综合氩研究候选与交付收口

在分支 `codex/r4-9-ar1-ar2-closure` 交付综合研究候选 `crv13_mcelroy45_r494_integrated_research_candidate`（585 能级、262,978 动力学过程、82,655 辐射跃迁，数据集 SHA-256 `eb1943c1e99e89e3f7a9c807347347ea2f3a4f3453e690d6c70be93673deaff5`），完成 CLI、REST、Web 工作台、批量计算与跨资产根归档复算闭环。R4.9.4a 修复 P1 `MCELROY_MODEL_IDS` 漏配（恢复 15 冻结节点策略与 `mcelroy-tabulated-nodes/1` 标识，拒绝离网格默认调用）、补齐只读能隙审计与重复/错配负例测试（`test_r494_integrated_candidate.py`）、将浏览器归档 E2E 绑定至本次保存签发的 `run_id`，并完成 DCMS 近似工况理论源谱与窄窗物理 Voigt 预演。冻结资产、默认 `crv12_306state` 与科学门禁未改；物理冻结仍受截断（节点 1/12）、ADF11/ADF15 偏差及闭合 0D 模型缺乏输运/壁损失与 4s 自吸收限制。[R4.9.4 报告](R4_9_4_INTEGRATED_CANDIDATE.zh.md)

## R4.2 氩等离子体物理模型完善与可信正演能力扩展

从 `main@53096b6` 在分支 `feat/r4-2-physics-and-domain` 推进（决策 `1A 2A 3A 4A`）。新增版本化连续电子温度求值候选（保留冻结 15 节点策略）、7 对等能态 `collisional_mixing` 契约、FAC 1.1.5 单位源码证明与缺失分支实跑、205 态光谱贡献排序、`physical_voigt_v1` 本征展宽、波长分辨体发射系数、气压/$T_g$ 理想气体与双温状态契约、批处理实现版本绑定、前端统一工作区同步，以及 ColRadPy 1.1 / OPEN-ADAS ADF11 独立外部对照。冻结模型、默认 `crv12_306state` 与历史归档保持零改动。[R4.2 报告](R4_2_PHYSICS_AND_DOMAIN_REPORT.zh.md) · [连续谱与自吸收审查](R4_2_CONTINUUM_AND_SELF_ABSORPTION_REVIEW.zh.md)

## R4.1 氩 CR 光谱正演

从 `main@2afd859` 接续已合并的 R3.2。现有 CR 核心与注册表提供独立理论源谱、可选仪器模拟和分价态发射输出，工作台提供三个标准工况。适用范围为均匀稳态、光学薄线发射。数值验收与模型截断证据随结果分别展示。[操作说明](MANUAL.zh.md#r41-氩-cr-光谱正演) · [当前验收状态](../TASKS.md)

## 2026-12-28 R3.1.1 CR 科研工作台可靠性与产品可用性收敛

在 `codex/r3-1-frontend-cr-workbench` 分支、PR #80 基线 `862c298` 上完成 R3.1.1：修复大数组展开风险（循环/归约极值 + 二分可见范围/悬停 + 逐像素 min/max 包络采样，保留峰值弱线且渲染点数像素化有界；覆盖 48k–300k 点与三模型叠加）；修复保存复算原子性（保存端点先权威重算核对身份/数值/质量后归档，manifest 与结果逐字段交叉校验，仅全部核验通过后更新保存记录，异常独立记录且不覆盖原归档，保存并发与归档加载竞争保护已补测）；补齐固定 ne Te/ne 与准中性 Te 扫描并明确拒绝准中性固定 ne；建立同工况模型独立比较条件记录，禁止全耦合与固定 Ar II 内部模型混比，仅同网格叠加；默认模型严格服从注册表默认，精确 round-trip 参数不再格式化截断；状态分离 draft/pending/result/stale/error 并保留上次结果；新增受控本地 `runs/cr_research` 完整归档（request/result/manifest 哈希绑定，支持列表/详情/保存/拒绝篡改/复算验证/删除/下载并接入统一运行索引与清单），前端刷新后可直接恢复完整结果；拆分 CR state/controller/planner/utils 与视图组件，新增 Te/ne 真实扫描关系图、图例显示隐藏、模型跃迁表 vs NIST 峰位识别区分、谱线表未请求提示与筛选按结果重置、三档桌面视口无溢出与 15 张工作区截图。验证：前端 lint/build 通过、单测 43 passed；Chromium E2E 默认 18 passed / 1 skipped（19 项），显式本地资产根真实 McElroy45 CLI/API/Web 对照 2 passed；Python 归档/R2 定向 22 passed、Ruff/mypy 536/19 项架构守卫/verify/教材通过；真实资产 CLI/API/权威重算归档/复算验证一致。科学边界不变：默认 `crv12_306state`、冻结数据/证据、McElroy 节点策略与 2/12 截断结论未改。详见 [R3.1.1 报告](R3_1_1_CR_WORKBENCH_RELIABILITY.zh.md)。

## 2026-12-28 R3.1 前端架构收敛与 CR 科研工作台整合

在 `codex/r3-1-frontend-cr-workbench` 分支以 main `21e0bbf` 为基础完成 R3.1 前端收敛：默认工作区改为“氩 CR 模拟”，一级导航统一为氩 CR 模拟/参数扫描与模型对照/光谱分析/数据与结果/系统与高级功能；移除重复的旧 `CRResearchPanel` 折叠入口，将系统状态、高级源谱合成、旧虚拟实验与合成 CR 测试夹具归入“系统与高级功能”。新增共享 `crResearch` 状态层，跨工作区保留模型/草稿/结果/保存运行，参数编辑仅标记过期而不清空结果；浏览器仅持久化运行摘要，复算调用真实接口并核验模型/数据集哈希/条件与观测身份。模型选择按注册表科学角色分组；后端目录新增 `temperature_nodes_eV`，McElroy 模型仅提供冻结节点；运行前后分别展示数据可用性、数值验收、物理适用性/证据状态与折叠的完整 SHA/来源/许可/警告。`SpectrumChart` 升级为定量可交互光谱图（悬停读数、缩放/拖拽/重置、线性/对数、多曲线叠加与峰值标记），并用于默认 CR 主区、共享光谱分析、模型对照与扫描点。`数据与结果` 可保存/导出/复算/载入 CR 运行。验证：前端 lint 0 warning、build 通过、单测 28 passed；Chromium E2E 默认 13 passed / 1 skipped（strict 需 CLI 环境变量），配置显式资产根与既有 R3 CLI 结果后 strict 项及真实 McElroy45 CLI/API 对照项通过；后端目录测试 2 passed、19 项架构守卫 failed: 0。所有 CR 结果仍为理论科研候选，不改默认 `crv12_306state`、冻结物理证据或生产准入边界；本地整改前后截图见 `reports/r3_1_frontend_redesign/`。详见 [R3.1 报告](R3_1_FRONTEND_CONVERGENCE.zh.md)。

## 2026-12-27 R2 架构收口（McElroy45 优先研究系统）

在 `codex/r2-mcelroy-architecture-closure` 分支以 main `c71fc35` 为基础完成 R2 架构收口（A–F 全部 PASS；软件架构闭合，不等于物理收敛或实验验证）：(A/B) 由受控注册表统一提供模型清单、角色、可用性、许可/DOI、hash、温度域、求解模式与证据状态，移除 API/前端硬编码白名单；`arspec cr-models / cr-restore / cr-research`、API 与浏览器工作台共用 `cr_research` 与 `solve_and_measure`，真实 McElroy45 资产在独立目录/显式资产根三端同工况结果逐字段一致（`condition_identity`/`observation_identity`/hash/布居/谱线/仪器计数相同，浏览器下载 JSON 核验通过），缺失文件/错 hash/未知模型/非法温度/内部模型准中性均显式拒绝且不回退；(C) 新增可重放构建入口 `scripts/build_mcelroy_ar2_data_product.py` 与 `arspec cr-package / cr-restore` 本地 hash-locked bundle（含模型、溯源、SHA-256、来源许可/DOI 恢复说明），数据产品复用新库 `arspectwin.atomic.mcelroy_product`，历史脚本仅作审计/兼容回归；全新系统临时目录与独立资产根恢复/计算验证通过；(D) McElroy45 当前模型哈希绑定同源 C10/E15/E20 截断证据：12 工况全算、求解器全接受，有限域 2/12（`fixed_Te1_ne1e+18`、`quasineutral_Te1`），其余 10 工况为受限/探索性并给误差界；来源敏感性相对 M10 0/12 单列，不替代物理收敛；(E) 250 态内部 CR `crv13_mcelroy250_internal_ar2` 正式登记为 `internal_comparison_only`（固定 Ar II 密度、仅 fixed_ne，250 态/62,236 正能隙碰撞过程/31,118 辐射跃迁），12 工况独立可运行；205 新态电离/TBR/RR/DR 全部缺口登记、未置零、不晋升 765 态；7 对等能碰撞审计为非禁戒有限 Υ 简并混合但受核心正能隙 schema 限制暂不纳入求解表，6,655 条极小 A 占位与 14 条缺失 FAC 分支零占位/9 个剩余缺口态 legacy 非零速率均明确披露；(F) 输出统一报告 [R2 架构收口报告](R2_ARCHITECTURE_CLOSURE_REPORT.zh.md)、数据产品/验收/证据/内部审计/集成摘要与测试记录；默认仍 `crv12_306state`，McElroy45 为优先显式研究候选，不宣称生产准入或全面物理收敛。


## 历史阶段状态归档

R2 之前的历史阶段状态条目已逐字节只读迁入 [project_status_pre_r2_20261227.zh.md](history/project_status_pre_r2_20261227.zh.md)（零删改，保留全部哈希与证据）。
