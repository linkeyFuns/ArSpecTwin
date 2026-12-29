# ArSpecTwin 当前项目说明与阶段进度

更新：2026-12-28（Asia/Shanghai） · [English](project_status.en.md) · [详细执行记录](progress.md)

## 2026-12-28 R3.1.1 CR 科研工作台可靠性与产品可用性收敛

在 `codex/r3-1-frontend-cr-workbench` 分支、PR #80 基线 `862c298` 上完成 R3.1.1：修复大数组展开风险（循环/归约极值 + 二分可见范围/悬停 + 逐像素 min/max 包络采样，保留峰值弱线且渲染点数像素化有界；覆盖 48k–300k 点与三模型叠加）；修复保存复算原子性（保存端点先权威重算核对身份/数值/质量后归档，manifest 与结果逐字段交叉校验，仅全部核验通过后更新保存记录，异常独立记录且不覆盖原归档，保存并发与归档加载竞争保护已补测）；补齐固定 ne Te/ne 与准中性 Te 扫描并明确拒绝准中性固定 ne；建立同工况模型独立比较条件记录，禁止全耦合与固定 Ar II 内部模型混比，仅同网格叠加；默认模型严格服从注册表默认，精确 round-trip 参数不再格式化截断；状态分离 draft/pending/result/stale/error 并保留上次结果；新增受控本地 `runs/cr_research` 完整归档（request/result/manifest 哈希绑定，支持列表/详情/保存/拒绝篡改/复算验证/删除/下载并接入统一运行索引与清单），前端刷新后可直接恢复完整结果；拆分 CR state/controller/planner/utils 与视图组件，新增 Te/ne 真实扫描关系图、图例显示隐藏、模型跃迁表 vs NIST 峰位识别区分、谱线表未请求提示与筛选按结果重置、三档桌面视口无溢出与 15 张工作区截图。验证：前端 lint/build 通过、单测 43 passed；Chromium E2E 默认 18 passed / 1 skipped（19 项），显式本地资产根真实 McElroy45 CLI/API/Web 对照 2 passed；Python 归档/R2 定向 22 passed、Ruff/mypy 536/19 项架构守卫/verify/教材通过；真实资产 CLI/API/权威重算归档/复算验证一致。科学边界不变：默认 `crv12_306state`、冻结数据/证据、McElroy 节点策略与 2/12 截断结论未改。详见 [R3.1.1 报告](R3_1_1_CR_WORKBENCH_RELIABILITY.zh.md)。

## 2026-12-28 R3.1 前端架构收敛与 CR 科研工作台整合

在 `codex/r3-1-frontend-cr-workbench` 分支以 main `21e0bbf` 为基础完成 R3.1 前端收敛：默认工作区改为“氩 CR 模拟”，一级导航统一为氩 CR 模拟/参数扫描与模型对照/光谱分析/数据与结果/系统与高级功能；移除重复的旧 `CRResearchPanel` 折叠入口，将系统状态、高级源谱合成、旧虚拟实验与合成 CR 测试夹具归入“系统与高级功能”。新增共享 `crResearch` 状态层，跨工作区保留模型/草稿/结果/保存运行，参数编辑仅标记过期而不清空结果；浏览器仅持久化运行摘要，复算调用真实接口并核验模型/数据集哈希/条件与观测身份。模型选择按注册表科学角色分组；后端目录新增 `temperature_nodes_eV`，McElroy 模型仅提供冻结节点；运行前后分别展示数据可用性、数值验收、物理适用性/证据状态与折叠的完整 SHA/来源/许可/警告。`SpectrumChart` 升级为定量可交互光谱图（悬停读数、缩放/拖拽/重置、线性/对数、多曲线叠加与峰值标记），并用于默认 CR 主区、共享光谱分析、模型对照与扫描点。`数据与结果` 可保存/导出/复算/载入 CR 运行。验证：前端 lint 0 warning、build 通过、单测 28 passed；Chromium E2E 默认 13 passed / 1 skipped（strict 需 CLI 环境变量），配置显式资产根与既有 R3 CLI 结果后 strict 项及真实 McElroy45 CLI/API 对照项通过；后端目录测试 2 passed、19 项架构守卫 failed: 0。所有 CR 结果仍为理论科研候选，不改默认 `crv12_306state`、冻结物理证据或生产准入边界；本地整改前后截图见 `reports/r3_1_frontend_redesign/`。详见 [R3.1 报告](R3_1_FRONTEND_CONVERGENCE.zh.md)。

## 2026-12-27 R2 架构收口（McElroy45 优先研究系统）

在 `codex/r2-mcelroy-architecture-closure` 分支以 main `c71fc35` 为基础完成 R2 架构收口（A–F 全部 PASS；软件架构闭合，不等于物理收敛或实验验证）：(A/B) 由受控注册表统一提供模型清单、角色、可用性、许可/DOI、hash、温度域、求解模式与证据状态，移除 API/前端硬编码白名单；`arspec cr-models / cr-restore / cr-research`、API 与浏览器工作台共用 `cr_research` 与 `solve_and_measure`，真实 McElroy45 资产在独立目录/显式资产根三端同工况结果逐字段一致（`condition_identity`/`observation_identity`/hash/布居/谱线/仪器计数相同，浏览器下载 JSON 核验通过），缺失文件/错 hash/未知模型/非法温度/内部模型准中性均显式拒绝且不回退；(C) 新增可重放构建入口 `scripts/build_mcelroy_ar2_data_product.py` 与 `arspec cr-package / cr-restore` 本地 hash-locked bundle（含模型、溯源、SHA-256、来源许可/DOI 恢复说明），数据产品复用新库 `arspectwin.atomic.mcelroy_product`，历史脚本仅作审计/兼容回归；全新系统临时目录与独立资产根恢复/计算验证通过；(D) McElroy45 当前模型哈希绑定同源 C10/E15/E20 截断证据：12 工况全算、求解器全接受，有限域 2/12（`fixed_Te1_ne1e+18`、`quasineutral_Te1`），其余 10 工况为受限/探索性并给误差界；来源敏感性相对 M10 0/12 单列，不替代物理收敛；(E) 250 态内部 CR `crv13_mcelroy250_internal_ar2` 正式登记为 `internal_comparison_only`（固定 Ar II 密度、仅 fixed_ne，250 态/62,236 正能隙碰撞过程/31,118 辐射跃迁），12 工况独立可运行；205 新态电离/TBR/RR/DR 全部缺口登记、未置零、不晋升 765 态；7 对等能碰撞审计为非禁戒有限 Υ 简并混合但受核心正能隙 schema 限制暂不纳入求解表，6,655 条极小 A 占位与 14 条缺失 FAC 分支零占位/9 个剩余缺口态 legacy 非零速率均明确披露；(F) 输出统一报告 [R2 架构收口报告](R2_ARCHITECTURE_CLOSURE_REPORT.zh.md)、数据产品/验收/证据/内部审计/集成摘要与测试记录；默认仍 `crv12_306state`，McElroy45 为优先显式研究候选，不宣称生产准入或全面物理收敛。

## 2026-12-27 McElroy 2024 Ar II 权威数据接入与受控模型替换

在 `codex/ar2-mcelroy-2024-ingest` 分支完成 McElroy 2024 Ar II ADF04 ITYP=3 数据接入与受控替换：现有 Atomic Data Hub 新增 `mcelroy_ar2_2024_correct_bp_3` 来源与固定列解析适配，保留原始文件 SHA-256 `2326a928c4cb42478844e59eafa69d3604003bc48b6b22d55472b086d6791100`、DOI `10.1016/j.jqsrt.2024.109080`、作者授权范围/日期（任务记录 2026-12-27，原通信日期未单独提供）与引用；解析验收 250 态/31,125 唯一对/622,500 正 Υ/20 温度，保留 8,101 个负 Born/Bethe 极限符号，手算 10000 K 2→1 与全部原生跃迁详细平衡通过，ColRadPy 1.1 复现计数/A/Υ 但空白切分丢失负极限符号（固定列解析器权威）。45/45 个 M10 原 Ar II 态按规范化组态/LS 项/宇称/2J/简并度/NIST 能量一对一映射（39 单候选+6 组能量分辨歧义，最大能量差 9.60e-6 eV），保留 NIST 实验 A 优先（182 条重叠，McElroy/NIST 比值 1.9e-4–771.6），极小 A 与 7 对等能对显式审计。固定原 45 态网络单因素替换移除 1,962 条旧内部过程、加入 1,980 条 McElroy 过程，统一 560 态/260,089 过程显式研究候选 `crv13_mcelroy45_explicit_560`（SHA-256 `19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477`）；12 工况与两类瞬态（质量守恒误差 ≤3.06e-11、末态/稳态差 8.2e-7）完成，但固定 2 pp/10% 回归验收 0/12（最大价态变化 0.886 pp、可见 NIR 最大变化 80.62%、主非弱线最大 88.90%、12/12 关键 ArII 线比超限），默认保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`），不宣称验收通过。独立 250 态内部 CR 对照（31,118/31,125 对，7 对等能跳过，62,236 过程，NIST 优先 282 对）显示 45→250 激发态/匹配态布居差 ≤3.98e-5、关键线比变化 ≤4.70%，可见线总和变化 -11.58% 到 +34.78%、全带 +0.75% 到 +15.79%、新增 9,493 条可见线；205 个新态跨价态连接未计算、未置零、不宣称闭合，250 态不晋升统一候选。M9 旧适用域误标已在基础分支修复（`HISTORICAL_MODEL_UPDATE_ONLY`），由 readiness 测试核对。证据：[McElroy 报告](MCELROY_2024_AR2_REPORT.zh.md)、[源审计](MCELROY_2024_AR2_SOURCE_AUDIT_SUMMARY.json)、[映射审计](MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json)、[单因素回归](MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json)、[250 态对照](MCELROY_2024_AR2_250STATE_COMPARISON_SUMMARY.json)、[发布](MCELROY_2024_AR2_RELEASE_SUMMARY.json)、[资产清单](MCELROY_2024_AR2_ASSET_MANIFEST.json)。全部为理论/评估研究候选，不构成实验验证。

## 2026-12-27 CR v1.3 M10 最后一次集中物理收口

在 `codex/crv13-m10-final-physics-closure` 分支完成 M10（`PASS_RESEARCH_CANDIDATE`，显式可选研究候选，不改默认、不宣称 v1.3 收敛）：(1) M10-01 适用域改为真实同源截断 A/B 证据（有限域 4/12，A 4/12、B 4/12），受限工况返回失败判据与观测截断差异（最大 10.60 pp），离网格返回探索性状态；LOS 统一 0.05 m 并暴露 CLI `--los-m`（线性比 2.000000000000、稳态一致差 0.00e+00）；瞬态改用独立 BDF+增广积分与矩阵指数交叉核验（质量误差 ≤1.05e-10、积分相对差 ≤8.46e-05）；(2) M10-02 完成 20 个 n 对 13,520 对跨 n s/p/d 的 131 能级完整带 FAC 复核与分批替换（移除 27040 条 focused 过程、加入 27040 条完整带过程），最终模型 560 态/260,071 过程（SHA-256 `f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac`）；(3) M10-03 以 AKD-68 密网格 CI 闭合 5 个主导 3d Ar II 缺口态（T17/T18/T19/T22/T23；移除 15 电离+15 TBR、加入 25+25，5 条缺失分支显式零值披露），剩余 9 缺口态通量份额由 7.17% 降至 0.0051%；审计 9+5=14 条缺失分支零值电离并建立两个过程级高 n/高 l RR 尾部闭合变体（12 工况最大电荷变化 ≤1.78e-01 pp、判据全过）；(4) M10-04 原 12 工况同源截断 A/B 有限域 4/12、M10 相对 M9 物理更新判据 12/12（最大电荷变化 0.42298 pp），6 离网格与瞬态/稳态谱线/LOS 一致验收通过；(5) M10-05 注册 `crv13_m10_explicit_560`（role=`explicit_research_candidate`、560 态=510 Ar I（15 低态+490 显式高态+5 超能级）+45 Ar II+5 Ar III、SHA-256 `f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac`），资产清单 122 项/515,310,280 字节，隔离与系统临时目录跨目录恢复、有限域/受限/离网格统一入口示例均实际输出 560 态布居/价态分数/谱线；默认保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`）。证据：[M10 报告](CRV13_M10_REPORT.zh.md)、[M10 3d 缺口](CRV13_M10_AR2_3D_GAP_SUMMARY.json)、[M10 跨 n 完整带](CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json)、[M10 尾部变体](CRV13_M10_TAIL_VARIANTS_SUMMARY.json)、[M10 验收](CRV13_M10_ACCEPTANCE_SUMMARY.json)、[M10 发布](CRV13_M10_RELEASE_SUMMARY.json)、[资产清单](CRV13_M10_ASSET_MANIFEST.json)。全部为理论计算研究候选，不构成实验验证。

## 2026-12-27 CR v1.3 M9 Ar I/Ar II 闭合可用版

在 `codex/crv13-m9-cr-closure-usable` 分支完成 M9（`PASS_RESEARCH_CANDIDATE`，显式可选研究候选，不改默认、不宣称 v1.3 收敛）：(1) M9-01 收口堆叠阻塞：#70 本地资产依赖拆分为便携摘要断言 + `local_processed_data` 实际模型验收；#69 约化丢失交换通量去掉额外简并度/组权重后重算（ne1e16/17/18/quasi 为 0.036%/0.104%/0.271%/0.241%），M7 速率差单位统一 s^-1；#68 历史混杂比较改由 M7 同源裁剪与 M9 同源公平 A/B 段覆盖；(2) M9-02 对 16,770 对 s/p/d 内部碰撞（33,540 条方向过程）排序，对同 n 3,250 对（6,500 过程）完成 131 能级完整带 FAC 替换 focused，M9 统一显式模型 560 态/260,051 过程（SHA-256 `f1d190bb88d346722b7d862418c4d3f503e777c5ae3851c10a227c206b5e8dcd`），关键工况最大电荷变化 0.03347 pp、判据全过；跨 n 13,520 对仍 focused 仅排序；(3) M9-03 将 21 个闭合 Ar II 态分支到 FAC 密网格 Ar III 3p4 五个终态（105 电离 + 105 统一阈值 TBR，替换 63+63；9/105 分支在 dense.cir 无速率块，保留显式零值并披露；IP=27.636772 eV，基线 TBR 回算 2.04e-09；相对 M8 最大电荷变化 2.43e-08 pp）；AKD-97 n=10–19 经验幂律外推 n=21..30 尾部 3.4175e-21 m^3/s @2 eV（占 tier15 0.686%，高-l 缺失 7.16%，不并入模型）；剩余 14 个电离缺口态通量份额 7.17%；43 个激发 Ar II 复合母态 Kramers-like 上界为基态 RR 的 1.25e-06；M9 追加 DR 高显式态统计分配 D 情景（490 态、总通量守恒 1.5e-14、关键工况最大电荷变化 0.169 pp、全部判据通过）；(4) M9-04 统一 M9 显式模型原 12 工况相对 M8E20 12/12 PASS（求解器全接受），同源公平 A/B 段各 4/12 与 4/12，补算 6 个离网格/扫描工况；基态与 20% 亚稳态初始化瞬态（精确矩阵指数时间积分、21/41 网格弛豫/末态一致）通过；(5) M9-05 通过既有注册表与统一入口提供可显式选择 `crv13_m9_explicit_560`（role=`explicit_research_candidate`、560 态=510 Ar I（15 低态+490 显式高态+5 超能级）+45 Ar II+5 Ar III、SHA-256 `f1d190bb88d346722b7d862418c4d3f503e777c5ae3851c10a227c206b5e8dcd`），资产清单 42 项、504,302,380 字节，隔离恢复 SHA-256 全一致，三组统一入口端到端示例（最大全矩阵残差 1.34e-21）实际输出 560 态布居/价态分数/主要谱线与可见亮度；保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认仍 `crv12_306state`）；证据：[M9 报告](CRV13_M9_REPORT.zh.md)、[M9 分支电离/TBR](CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json)、[M9 高态碰撞](CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json)、[M9 尾部/复合](CRV13_M9_TAIL_RECOMBINATION_SUMMARY.json)、[M9 DR 敏感性](CRV13_M9_DR_SENSITIVITY_SUMMARY.json)、[M9 验收](CRV13_M9_ACCEPTANCE_SUMMARY.json)、[M9 发布](CRV13_M9_RELEASE_SUMMARY.json)、[资产清单](CRV13_M9_ASSET_MANIFEST.json)。全部为理论计算研究候选，不构成实验验证。

## 2026-12-26 CR v1.3 M8 复合/电离尾部闭合、DR 终态约束与物理验收

在 `codex/crv13-m8-recombination-ionization-closure` 分支完成 M8（`PASS_RESEARCH_CANDIDATE`，研究候选，不改默认、不宣称 v1.3 收敛）：(1) M8-01 用本地 AKD-68 密网格联合 CI（116 Ar II + 5 Ar III）按配置+2J+能量序闭合 21/35 个 M7 Ar II 电离缺口态（8 个 4s + 13 个 4p；T03 探针因 FAC 3s1 能级 −5.174 eV、阈值与终态通道不匹配而拒绝，未并入）；Te=2 eV FAC/基线总率比 1.074–4.250（中位 3.762）；FAC 总率包含 Ar III 1D2/1S0 额外终态（T33 99.7%、T21 64.5%、T20 46.5% 已披露）；保留 ArIII 分支份额并重建全部 63/63 条配对 TBR（含 12 条 akd87_tbr），基线/新缩放误差 2.04e-9/2.04e-9；M8E20_fac_ar2_ionization 560 态/259,967 过程；关键工况相对 M7E20 最大电荷变化 0.00116 pp、全部判据通过；剩余 14 个缺口态（T03 + 5 高价 3d + 8 个 AKD87 5s/4d）；(2) M8-02 FAC RR 高 n 尾部 n=21..26 s/p/d（18 组态，简并度 6 归一）Te=2 eV 总率 8.325e-21 m^3/s、占 AKD-97 tier15 的 1.67%；但 n21..26 能级阈值畸变（约 0.21 vs 物理 0.03 eV）使壳层率约为 n19 趋势 2.4 倍，仅作探索性估计；n=27..30 能级高于 Ar II 3p5（~16.6 vs 14.5 eV）无 RR 块记录为数值边界；高-l 尾部仍开放，未外推；(3) M8-03 DR 终态约束无本地 ADF09 态分辨数据，保持 Arnold 每母态总率约束，比较基态/低 4s/低 4p 统计分配情景，每母态通量守恒误差 ≤2.94e-16，关键工况 ArI 最大变化 -0.0060 pp，全部判据通过；保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认仍 `crv12_306state`）；证据：[M8 报告](CRV13_M8_REPORT.zh.md)、[M8 电离闭合](CRV13_M8_AR2_IONIZATION_SUMMARY.json)、[M8 RR 尾部](CRV13_M8_RR_TAIL_SUMMARY.json)、[M8 DR 终态](CRV13_M8_DR_TERMINAL_CONSTRAINTS_SUMMARY.json)、[资产清单](CRV13_M8_ASSET_MANIFEST.json)。全部为理论计算研究候选，不构成实验验证。


## 2026-12-26 CR v1.3 M7 碰撞网络最终收口、约化/物理验收与 Ar II 尾部准备

在 `codex/crv13-m7-final-network-closure` 分支完成 M7（`PASS_RESEARCH_CANDIDATE`，研究候选，不改默认、不宣称 v1.3 收敛）：(1) M7-01 从 M6E20 修复旧 38 对反转详细平衡（按 (g_high/g_low)^2 缩放）并直接裁剪 C10（300 态/61,993 过程）与 E15（430 态/101,513 过程），公共数据逐条一致，旧 38 对修复 12 工况最大影响 E20 0.0069pp、E15 0.0078pp；(2) M7-02 新增 42,567 对 FAC CE（85,134 条过程）：剩余 FG↔s/p/d 24,960、s/p/d 段内跨 n 13,520 + 同 n 3,250（含同组态）、FG 同组态 792、低态 4p–4p 45，低态剩余 15 对（14 4s(J=0)→FG FAC 无正速率块 + 1 4s–4p 零速率）；60 个源结构，映射失配 0、打印公式误差 7.42e-5、反转块 68 个反算误差 4.78e-16；M7E20 560/259,967、M7E15 430/144,917、M7R20 306/66,673、M7R15 303/65,161、M7C10 300/63,667；R20/R15 保留 63,667 条非映射显式过程（含 24,768 M4、19,018 M6、1,674 M7）；(3) M7-03 定位 Te1.5 ne1e17 最大可见主非弱线 rad:ArI:T12->ArI:T04（+36.35%），精确伴随线性响应分解显示 crv13_m6_fac_excitation:ArI:T04->ArI:T12 单条过程贡献 +3.5556e8 m^-3（占 Δn 100.6%），m6_low 分组 +3.5317e8； (4) M7-04 精确消元复现显式（最大相对布居差 4.64e-10）；R20 低密度偏差未过（Te1.5 ne1e17 ArI +1.585pp、可见 1.99%、主非弱线 3.2%、净高态率 54.91%），ne1e18/quasi 通过，保留显式为主证据；丢失交换通量份额 ≤7.5e-5；261 级高精度 FAC 对照 15d→16p 120 对与 15p→16s 40 对（比较 M6 spd4 分块结构而非 M7 focused 结构）显示结构敏感性不限于近简并：普通能隙约 0.176/0.179 eV 的对最大相对差 252.94/117.54，近简并 64/20 对最大 8.15/2.38；Ar II 45 态中专用电离截面仅 10 态（缺口 35），复合仅母态 ArII:T01/T02（43 激发态母态缺失），RR 1011/TBR 1005/DR 2，n>20 与 DR 终态分布未闭合； (5) M7-05 12 工况回归：M6→M7 显式 Te1.5 ne1e17 ArI +7.137pp（可见 10.54%、主非弱线 16.34%、净高态率 67.64% 未过）、ne1e18 +1.882pp、quasi +2.490pp（均主非弱线未过）；约化 ne1e17 +1.085pp（净高态率 45.72% 未过）、ne1e18/quasi 通过；公平 A 显式 4/12、公平 B 显式 4/12、公平 B 约化 3/12、联合显式 4/12；边际主因为 spd_internal 累计 +6.9921pp（增量 +6.9852pp），fgspd +0.1521pp、旧38 +0.0069pp、low +0.0001pp；剔除 M7 新增 <0.01eV 8,584 条过程（4,292 对）后 Te1.5 ne1e17 ArI +3.633pp（主非弱线 9.29% 通过，但 2pp 与净高态率 32.14% 未过），ne1e18 +0.835pp 与 quasi +1.088pp 通过；保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认仍 `crv12_306state`）。证据：[M7 报告](CRV13_M7_REPORT.zh.md)、[M7 统一装配](CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json)、[M7 回归](CRV13_M7_REGRESSION_SUMMARY.json)、[M7 近简并敏感性](CRV13_M7_NEAR_DEGENERATE_SENSITIVITY_SUMMARY.json)、[资产清单](CRV13_M7_ASSET_MANIFEST.json)。全部为理论计算研究候选，不构成实验验证。

## 2026-12-26 CR v1.3 M6 高态碰撞数据闭合与统一模型回归

在 `codex/crv13-m6-collision-closure` 分支完成 M6（`PASS_RESEARCH_CANDIDATE`，研究候选，不改默认、不宣称 v1.3 收敛）：(1) M6-01 在 M5E20 重筛缺失 81,471 对（现有 45,789 + 缺失 81,471 = 127,260）并核对截断公共数据一致；(2) M6-02/03 完成并装配 38,889 对新 FAC CE（s/p/d 跨段 n=11–20 全部 16,900 对；HI_FG 跨组态内部 9,504 对，同组态 792 未算；f6/g5/g6/h6↔全部 s/p/d 12,480 对；低态 FAC 39 对过滤基线 34 后新增 5 对、剩余 46 对），29 个源结构、映射无失配；统一模型 M6E20 560 态/174,833 过程、M6E15 430/101,513、M6R20 306/63,835（保留 61,993 条非映射显式过程、丢弃 18 个方向冲突聚合过程）、M6R15 303/62,905；M6 新对 24 个反转能序块按正确详细平衡系数重建并反算核验；(3) M6-04 审计 498 对 ArII/ArIII 详细平衡偏离（ArII 488 + ArIII 10，openadas-adf04-ssh42；首对 ArII:T01↔T02 占偏离对通量 99.97%）并生成 M6A 修复模型（关键工况影响 ≤0.0034 pp）；(4) M6-05 12 工况回归（12 模型含近简并敏感性模型）：M5→M6 显式 5/12（Te1.5 ne1e17 ArI -0.285pp、主非弱线 36.4% 未过；Te1.5 ne1e18 -0.916pp、准中性 -1.199pp 通过），约化 4/12（Te1.5 ne1e18 +0.023pp、准中性 +0.208pp 通过，Te1.5 ne1e17 +7.005pp 未过）；公平 A 显式 1/12、约化 0/12，公平 B 显式 9/12、约化 2/12；通道批次关键工况边际影响（Te1.5 ne1e17）：s/p/d 跨段 +1.012pp、叠加 FG 内部增量 +1.299pp（累计 -0.287pp）、FGSPD +0.0034pp、低态 +0.0021pp；近简并审计：新激发最大速率 1.960e-8 为旧最大 6.624e-10 的 29.6 倍，能隙 <0.01 eV 的 1,566 对占新激发速率和 91.8%，剔除 <0.01 eV 新对后关键工况结论不变（Te1.5 ne1e17 ArI -0.451pp、主非弱线 35.6% 仍超 10%；ne1e18/quasi 仍通过）；M4 高态间碰撞效应 -2.86pp 至 -9.96pp，M6 新 CE 显式效应 -0.285pp 至 -1.199pp 整体边际减小；净通量相消工况已单列。决策保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认仍 `crv12_306state`）；证据：[M6 报告](CRV13_M6_REPORT.zh.md)、[M6 统一装配摘要](CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json)、[M6 回归摘要](CRV13_M6_REGRESSION_SUMMARY.json)。全部为理论计算研究候选，不构成实验验证。

## 2026-12-26 CR v1.3 M5 公平截断对照、能级身份混合证据与修正模型审计

在 `codex/crv13-m5-fair-cutoff-identity-audit` 分支完成 M5（`PASS_RESEARCH_CANDIDATE`，研究候选，不改默认、不宣称 v1.3 收敛）：(1) M5-01 构造公平 C10_hh（C10 18207 + 24768 条高态间 CE = 42975 过程，230 端点与 M4 一致），12 工况显式/约化公平 A 段 3/12（原 C10 无高态间碰撞对照 0/12），公平 B 段显式 8/12、约化 12/12，公平联合 3/12；公平 A 与旧 A ArI 差 Te1.5 ne1e18 +14.914pp、准中性 +21.938pp；(2) M5-02 用 BasisTable 混合系数核验 8 个实际源结构，发现 split group-2 的 9g J=8 r2/r3 被能量排序互换（实际源指数 70/71、补充 chunk1 split 指数 68/69；原自重叠约 0.19 vs 混合最优约 0.98），按结构自动检测修正后 11 个结构失配 0、双射成立；38 个跨序块端点全部核验；打印公式最大误差 5.52e-5、模型 vs 打印 3.6e-15；bf/fb 同块集合、总绝对差/参考 0.16–2.11%（弱块最大 15–35%）；chunk1 跨结构 3168/3168 对、中位差 1.43%、总绝对差/参考 0.74%；修正装配 M5E20/M5E15/M5R20/M5R15 仅 96 对/192 条过程变化（最大 97.9%），冻结 M4 不改；(3) M5-03 在 M5 修正模型上重算：精确消元最大相对差 2.79e-11、分数差 1.78e-9 pp、准中性 ne 差 2.52e-12；详细平衡一致配对显式 46382/约化 20122（各 +12384），排除 498/1104（606 聚合 + 498 既有偏离），聚合对重建 0；离网格最大分数差 0.0423/0.0383 pp；DR 按物种拆分，M5E20 固定 Te1.5 ne1e18 DR 总 1.306e16（ArII→ArI 1.302e16、ArIII→ArII 4.226e13，份额 1.441%），准中性 1.069e16（份额 1.538%），保留 `KEEP_ARNOLD_TOTAL_DR_CONSTRAINT_NO_FINAL_STATE_ALLOCATION`。决策保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认仍 `crv12_306state`）；证据：[M5 报告](CRV13_M5_REPORT.zh.md)、[M5 修正装配摘要](CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json)、[M5 公平截断摘要](CRV13_M5_FAIR_CUTOFF_SUMMARY.json)、[M5 身份证据](CRV13_M5_LEVEL_IDENTITY_SUMMARY.json)。全部为理论计算研究候选，不构成实验验证。

## 2026-12-26 CR v1.3 M4 高态间定向碰撞、约化一致性与低能 DR 审计

在 `codex/crv13-m4-highstate-closure` 分支完成 M4（`PASS_RESEARCH_CANDIDATE`，研究候选，不改默认）：(1) M4-01 505 个显式 Ar I 态两两能量有序对 127260 个中现有激发配对 33405 对、缺失 93855 对（M2E20 全部激发过程 34496 条另记）；HI_BASE↔HI_FG 共 12384 对，按能隙/布居/既有总损失占比给出优先级代理（非测量贡献）；(2) M4-02 完成 HI_BASE(86 态)↔HI_FG(144 态) 全部 12384 对 FAC CE（24768 条过程；chunk 0/1 161/167 级紧凑结构，chunk 2/3 73 级三分组子结构，逐 (组态,2J) 计数零差异；38 个近简并跨序块按详细平衡翻转），装配 M4E20 560 态/97055 过程、M4E15 430/70015、M4R20 306/44223、M4R15 303/43599；(3) M4-03 控制对照（Control 保留旧 5 组并补齐 M2 缺失的全部 36462 条过程，含 6 组 36400 条与旧组态→新 20p J=0 态 62 条，Unified−Control 仅替换重叠速率）：显式 Te1.5 ne1e18 缺失过程效应 -1.031pp、结构替换效应 -0.853pp、总 -1.884pp；准中性 Te1.5 -1.136/-1.104/-2.240pp；(4) M4-04 在 M2 数据上复跑精确消元（差 ≤1.47e-11）、量化简并度（181 vs 180、240 vs 300，变体影响 1.18e-7pp）、28 个被移除聚合跃迁（高-高约化带统计权重 A 占比 43.20%、未加权显式 A 38.86%，关键工况通量占比 0.017–0.063%）、求值温度详细平衡重建（网格节点一致，离网格最大 0.019pp；排除 1104 对 = 606 聚合超能级有效过程 + 498 既有 ArII/ArIII 偏离，聚合对重建 0）；(5) M4-05 原 12 工况回归：A 段显式/约化 0/12，B 段显式 8/12、约化 12/12，加入 HI_BASE↔HI_FG CE 单独使 Te1.5 ne1e18 ArI 变化约 -8.3pp、准中性 -10.0pp；(6) M4-06 低能 DR 终态审计：本地无态分辨数据，保持 Arnold 总率约束、不分配末态（DR 占总复合 1.44%/1.60%）。决策保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认仍 `crv12_306state`）；证据：[M4 报告](CRV13_M4_REPORT.zh.md)、[M4 装配摘要](CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json)、[M4 回归摘要](CRV13_M4_REGRESSION_SUMMARY.json)。全部为理论计算研究候选，不构成实验验证。

## 2026-12-26 CR v1.3 M2–M3 碰撞通道补全与物理收敛

在 `codex/crv13-m2-m3-collision-closure` 分支完成 M2–M3（`PASS_RESEARCH_CANDIDATE`，研究候选，不改默认）：(1) M2-01 五模型（B306/S15/E20/R15/R20）逐通道覆盖审计，拆除 n=11–20 超能级后 6 个未计算低态组（3d/4f/5d/5f/5p/6d）共 156 条通道未重建，M2 完整 CE 后降为 0；(2) M2-02 五个 n 段分块并行完成完整 11 组低态→n=11–20 s/p/d FAC CE（101 能级 × 260 态 = 26260 对，单块 CETABLE 约 2913–3353 s），19p/20p J=0 以基混合重叠全局最优一一映射（108→366、124→396、138→490、147→500）闭合 31 块缺口，装配 M2E20 560 / M2E15 430 / M2R20 306 / M2R15 303 态；(3) M2-03 高态间碰撞筛选：HI_BASE→HI_FG 为最大缺失类（上界代理约占总交换 40%），未运行全组合 FAC，保留为有量化优先级的开放边界；(4) M3-01 电离/TBR 审计（520+520 通道、单位/密度幂次/阈值/双 Ar II 母态/详细平衡与独立 Maxwell 积分 0.878–1.018 全部核验）；(5) M3-02 辐射级联审计（86260 条跃迁方向/波长一致、FAC TR 一致、RR 双母态与 DR 3 条约束保持）与 M2 数据单因素替换（RR <0.1pp、级联 4.34/6.34pp、电离+TBR 6.22/10.04pp、碰撞 3.68/7.17pp）；(6) M3-03 精确稳态块消元（线性求解）与显式稳态差 ≤3.53e-11（相对峰值）、准中性 ne 差 ≤8.58e-12，R20 统计权重归并误差 1.325/0.326/1.291pp，L/H/I 三态验收测试通过；(7) M3-04 同源截断回归（原 2pp/10% 判据不变）：A 段（n10→15）显式/约化均 0/12，B 段（n15→20）显式 8/12、约化 12/12，两段联合 0/12；准中性 Te1.5 下 M2E20 相对 C10 的 ArI 总变化 -15.95pp（固定 ne 原子动力学 -13.26pp、电子密度反馈 -2.69pp）。综合数据覆盖、数值稳定性与原判据，保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认仍为 `crv12_306state`）。证据：[M2–M3 报告](CRV13_M2_M3_REPORT.zh.md)、[M2 装配摘要](CRV13_M2_ASSEMBLY_SUMMARY.json)、[M3 回归摘要](CRV13_M3_REGRESSION_SUMMARY.json)、[资产清单](CRV13_M2_M3_ASSET_MANIFEST.json)。仍为理论计算研究候选，无实验验证（E4–E6）。独立只读审查：首次（80b8854）7 项 Required 全部修复于 f66fe0e；二次复核（f66fe0e）剩余 3 项（混合证据结论硬编码、清单摘要计数措辞、仅本地未合并中间提交的回归摘要行尾）已在最终提交闭合；全量过滤测试（f66fe0e）`3922 passed / 38 skipped / 420 deselected / 6 warnings in 1348.59s`。

## 2026-12-25 CR v1.3 M1 控制变量物理验证

在合并 CR v1.3 阶段成果后新建分支 `codex/crv13-m1-same-source-control`，未新增 FAC/n>20/外围模块，仅用冻结数据完成 M1：同源同截断显式 C10(300)→S15(430)→E20(560) 与约化 C10→R15(303)→R20(306) 序列、准中性电子密度反馈分离、同截断显式/约化交叉验证。原预算未降：显式同源 0/12、约化同源 1/12，均不优于 v1.2 的 6/12，保留 `crv12_306state` 默认参考。准中性反馈分离显示 quasineutral Te=1.5 下 E20 总 ArI 变化 -6.61pp 中约 -5.55pp 来自固定基线 ne 下的原子动力学、约 -1.05pp 来自电子密度反馈；R20 分别为 -4.27pp 与 -0.81pp（总 -5.08pp）。证据：[M1 报告](CRV13_M1_CONTROLS_REPORT.zh.md)、[M1 摘要](CRV13_M1_CONTROLS_SUMMARY.json)。仍为理论计算研究候选，CE 仅覆盖 5 个主导低态组，完整 11 组 CE 与 19p J=0 映射为 M2 最小工作。

## 2026-12-25 CR v1.3 高激发态定向物理收敛结论

CR v1.3 定向计算完成（`PASS_RESEARCH_CANDIDATE`，研究候选）：基于 CR v1.2 306 态基线，FAC 1.1.5 计算 n=11–20 s/p/d（260 新显式态，含 20d）fast/CI/RR，并完成主导低态 g/4s/4p/5s/4d 的并行分块 CE（完整 11 组低态 CE 超出后台 2 小时预算，记为开放边界）；装配 E15 433 态、E20 560 态、同数据约化 R15/R20 306 态与 RR/辐射级联/电离+TBR/碰撞四类单因素模型。原 2pp/10% 预算不变：v1.2 基线严格域 6/12 复现，显式序列 0/12、同数据约化序列 1/12，基线两阻塞工况显式通过 0/2；**CR v1.3 未优于 v1.2，不注册新候选，保留 `crv12_306state` 为默认参考模型**。单因素差值显示辐射级联、电离/TBR 与碰撞通道是主要敏感项，RR 影响小；CE 子集与 n>20/DR 终态分支仍未闭合。证据：[CR v1.3 报告](CRV13_REPORT.zh.md)、[装配摘要](CRV13_SPD_ASSEMBLY_SUMMARY.json)、[收敛摘要](CRV13_CONVERGENCE_SUMMARY.json)。全部研究候选 `research_only=true / production_admission=false`，不改生产默认/严格门禁/冻结契约，无实验验证宣称。

## 2026-12-25 R1.1 架构收口：可迁移数据、统一单位与求解检查

完成 R1.1 架构收口（`PASS_RESEARCH_CANDIDATE`）：模型注册表移除隐式 `dataset_path`，由 `configs/models/cr_data_manifest_v1.0.0.json` 统一记录 5 个模型的资产/来源证明哈希、重建命令、FAC 输入与本地复制恢复方式；5 个模型恢复至隔离资产根后以统一 CLI 参考工况复现，与本地基线差 0.0。新增 L1 `rate_evaluation` 统一 cm/m 单位、密度幂次与温度域（超域默认报错不静默外推）；SI/CGS 等价矩阵相对差 2.02e-18、布居 L2 3.06e-10、流量 8.94e-10。求解器在原始完整矩阵上报告归一化残差/丢弃行残差/守恒/准中性/非负验收；缺失键线、未定义比值与缺失主线显式标记且判据失败。306 态数据集 SHA 与 12 工况 6/12 严格域冻结不变；证据见 [R1.1 架构收口报告](R1_1_ARCHITECTURE_CLOSURE_REPORT.zh.md) 与 [R11 摘要](R11_ARCHITECTURE_CLOSURE_SUMMARY.json)。研究候选仍 `research_only=true / production_admission=false`，未改生产默认、未降严格门禁、未动冻结契约、未上传受限数据。

## 2026-12-25 R1 全仓库架构收敛与科研基准整理

在 `codex/akd93-104-closure`（基线 `main@207dbd0`，提交栈计数见盘点 JSON）完成 R1 架构收敛：修复 306 态高态分类遗漏（144 个显式 `ArI:CRV11_*` 纳入高态通量/标记级联/再电离），显式角色互斥覆盖全部 Ar I；新增唯一核心求解/指标/注册表路径（L0 `state_roles`、L1 `atomic_dataset_solver`、L2 `cr_observables`、L6 `cr_model_registry`/`cr_metrics`），CLI 与验收共用同一实现；`configs/models/cr_model_registry_v1.0.0.json` 登记 53/164/306 态及 300/303 态变体，结构化匹配且变体不继承主域；306 态修正后 12 工况严格适用域仍 **6/12**，修正证据 `docs/CRV12_CONVERGENCE_SUMMARY.json`，发布版本哈希更新为 `e3843137…d4e3`（历史 `e33182f1…15d1` 与旧基线变化单独保留）。全仓库盘点、迁移映射与 PR #60→#61→#62→#63 堆叠状态见 [R1 架构收敛报告](R1_ARCHITECTURE_REPORT.zh.md) 与 [盘点 JSON](R1_ARCHITECTURE_INVENTORY.json)。研究候选仍 `research_only=true / production_admission=false`，未改生产默认、未降严格门禁、未动冻结契约、未上传受限数据；独立只读复审待最终固定提交完成。

## 2026-12-22 Ar Application Readiness（Ar 科研应用就绪阶段）

基线 `main@19911ff`，在 `codex/ar-application-readiness` 上完成 Ar 科研应用就绪阶段：修复 AR-08 非均匀波长网格时间分辨图的等间距显示（改用物理坐标 `pcolormesh`）；分离原子数据库跃迁、逐线计算强度、采样峰与仪器观测峰；CSV 标准转义/精度与图集坐标/单位/来源/归属核验；新增 AR-LINE-01 特征谱线分析（Ar I/Ar II/CR 特征线、657 行逐线积分强度、T_exc/Te/ne 响应、线强比、自吸收与仪器分辨率影响及可辨识性结论）；建立核心原子数据人工复核清单（15 态、29 CR 线、20 条核心 Ar II 线、Puech 14 条与 NGFSRDW 34+6 条过程；人工审批 `not_granted`）；AR-EXP-01 因本地无真实纯氩实验光谱明确标记 `BLOCKED_MISSING_EXPERIMENTAL_DATA` 并交付可运行准备流程/输入清单。脚本 10 条目、33 项检查全部通过；全部保持模拟假设/E2、未宣称 E4–E6；`EXP-AR-v1.0.0` `PAUSED/BLOCKED`、层 D `BLOCKED`、`m2_eedf` `unreviewed`、冻结 `contract_v2.py` blob 不变。详见 `docs/AR_APPLICATION_READINESS_REPORT.zh.md`。


## 2026-12-21 Ar Scientific Closure II（PR #49 整改、独立验证与图集）

在 `main@781d0f8` 与 PR #49 基础上完成 Closure II：严格核验 8 个必需数据来源/14 个原始与辅助文件（含实际使用的 NGFSRDW stage157/158 共 7 个原始文件，全部 SHA-256 匹配；M2 loader 12 个来源绑定验证通过）；修复验证失败退出码、CSV 精度/运行时间/提交身份、采样峰值与真实跃迁表分离、审查状态与模拟假设边界及跨空白连线；新增 16 项反例/行为测试与 6 类独立参考验证（CR SVD 布居、共享上能级分支/强度、网格收敛、均匀平板解析、瞬态稳态极限、阵列/扫描计数积分），生成 6 幅 Ar 科研图集与 AR-EXP-01 实验准备方案。9 个案例、30 项检查全部通过；全部保持模拟假设/本阶段数值验证（E2，未宣称 E4–E6），真实实验数据缺失与层 D 耦合 CR 阻塞已显式记录；`EXP-AR-v1.0.0` `PAUSED / BLOCKED`、层 D `BLOCKED`、`m2_eedf` `unreviewed`、`contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160` 不变。详见 `docs/AR_SCIENTIFIC_CLOSURE_II_REPORT.zh.md`。


## 2026-12-21 Ar Scientific Closure（AR-01–AR-09 实际运行与验证）

基线 `main @ 781d0f8`（PR #46 合并后），分支 `codex/ar-scientific-closure`。按阶段审查规划冻结横向扩张：PR #47/#48 保留但不并入 `main`，暂停 V0.17 与非 Ar 物种开发。通过既有权威入口实际执行 AR-01–AR-09 九个 Ar 科研计算案例（含 HiPIMS 高密度模拟工况、同源阵列/扫描仪器对照与独立 CR 矩阵残差核对），生成 `reports/ar-scientific-closure-20261221/` 下的可复现配置、CSV/NPZ、谱图、数据就绪清单与 23 项独立验证记录（全部通过）：AR-01/AR-02 独立 Einstein A/布居辐射复算相对差 6.21e-8/1.72e-8；AR-03/AR-05 CR 残差与守恒通过既有容差；AR-06 自吸收最大衰减 0.4617、光学薄极限差 0；AR-07 源身份一致且 256 通道有效；AR-08 脉冲峰值在 18 µs。全部为模拟假设/本阶段数值验证（E2、`simulation_assumption_only=true`、`experimental_validation=false`），未宣称 E4–E6；真实实验对照与层 D 耦合 CR 仍阻塞；`EXP-AR-v1.0.0` `PAUSED / BLOCKED`、层 D `BLOCKED`、`m2_eedf` `unreviewed`、`AR_COUPLED_CR_READINESS=blocked` 不变；`contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。详见 `docs/AR_SCIENTIFIC_CLOSURE_REPORT.zh.md`。


## 2026-12-21 V0.12-B/C/D、V0.13-A/B/R0/R1/R2 与 V0.14-A/B 合入 main

经负责人授权，[PR #45](https://github.com/linkeyFuns/ArSpecTwin/pull/45) 已合入 `main`（merge commit `6957e89`，代码提交 `4cb5f9c` → `08d646d` → `25feb12` → `e2ddf39` → `3eaef64`，验收记录 `29d646e`，本地源分支已清理）。本轮交付：

- **V0.12-B/C/D**：耦合 CR 实验规范/观测绑定/五段式科学身份、参数消费与归档 schema 1.1.0 兼容、Windows HTTP/共享文件稳定性；多窗口/多波段联合诊断、共享/局部参数绑定与重叠窗口非独立约束；解析/守恒/重复恢复/性能基准与结果保持缓存（ADR-0030 仍为 Proposed，未更换求解器）。
- **V0.13-A/B**：合成耦合 CR 唯一权威工作台服务绑定 REST/CLI/前端「虚拟实验 / 合成耦合 CR」；只读研究准备适配保留观测/响应/ILSF 网格、介质、扩展单位、不确定度与适用域，禁止隐式外推与介质换算，实验接口阻塞保持 E0。
- **V0.13-R0/R1/R2**：严格 JSON 测试稳定注入 NaN/Infinity；归档 manifest/request/result 逐文件路径/链接/普通文件/严格 JSON 校验，非法常量返回 409；合成能力登记并入 `capability_registry` 并由统一参数契约生成；工作台清单 1.1.0 兼容 1.0.0；联合观测载荷 1.1.0、改 ID 重复拒绝、协方差一致性、完整联合归档校验、批准记录哈希/人工审查/协议冻结验证。
- **V0.14-A/B**：新增只读规范化科研工作流（原始光谱→元数据校验→标定→标准化→理论/观测比较→可选权威诊断→证据归档），三软件职责边界明确，不建设采集系统；验收矩阵、独立终审（固定提交 `3eaef64`：Critical 0 / Required 0）、常规 CI `50740970305` 与 full CI `50744607731`（quality 3.12/3.13、frontend、full）全部 success；本地 Windows 过滤全量 3711 passed / 38 skipped / 378 deselected。全部验证为原创合成 E2/E3 与 E0 接口；`contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160` 不变；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`AR_COUPLED_CR_READINESS=blocked`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED` 不变；未创建标签或发布。详见 [V0.14-B 验收矩阵](V014B_ACCEPTANCE_MATRIX.zh.md) 与 [V0.13-R1/R2 加固说明](V013R1R2_ARCHITECTURE_SCIENTIFIC_HARDENING.zh.md)。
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
