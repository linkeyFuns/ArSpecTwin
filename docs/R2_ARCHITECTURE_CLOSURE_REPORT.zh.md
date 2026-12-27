# ArSpecTwin R2 架构收口报告（McElroy 2024 Ar II 研究系统）

> 本文记录已合并的 PR #75。当前限制和重新验收见 [R2 最终交付与架构冻结](./R2_FINAL_FREEZE.zh.md)。原独立复现测试的浏览器阶段清除了独立资产根，旧 PASS 不能作为三端独立复现的证据。

日期：2026-12-27。范围：以最新 main（c71fc35）为基础的统一模型入口、数据产品装配/打包/恢复、McElroy45 科学证据、250 态 Ar II 内部 CR 接口与数据缺口登记。研究候选系统，不构成实验验证或生产准入。

## 0. 最终交付判据

| 判据 | 状态 | 可核验依据 |
|---|---|---|
| A. 最新 560 态模型三端可用 | 历史记录，独立复现见最终报告 | 真实 McElroy45 资产经 CLI（`arspec cr-research`）、API（`/api/scene-lab/virtual/coupled-cr/research`）与浏览器工作台同一工况计算，`dataset_sha256`、`condition_identity`、`observation_identity`、布居、谱线、关键线和仪器期望计数一致；浏览结果从下载 JSON 与 API 逐字段核验 |
| B. 统一数据装配与求解，无重复正式入口 | PASS | 统一路径为 Data Hub source → 身份映射证据核验 → Υ→SI 速率转换 → 数据集装配 → 校验 → 注册表/清单 → 求解；唯一科研使用入口为 `arspec cr-models / cr-restore / cr-research` 与同一核心服务 `cr_research` + `solve_and_measure`；#74 构建入口 `scripts/build_mcelroy_ar2_data_product.py` 重放校验通过；历史脚本仅保留为审计证据/兼容回归 |
| C. 授权资产可重放及独立目录恢复 | PASS | 本地 hash-locked bundle（含模型、溯源、SHA-256、来源/许可/DOI 恢复说明）在全新系统临时目录和独立资产根经 `cr-restore` 恢复并验 hash；缺失文件、错 hash 在 CLI/API 均显式拒绝且不回退旧模型；原始 DAT 与模型仍本地不入库 |
| D. 12 工况计算完整、当前模型适用域如实登记 | PASS | McElroy45 同源裁剪 C10/E15/E20 公共数据逐条一致；12 工况全算且求解器接受；当前模型哈希绑定同源截断证据，有限域 2/12，其余 10 工况登记失败判据与观测截断差异；来源敏感性相对 M10 的 0/12 单独披露，不替代物理收敛 |
| E. 250 态内部 CR 可独立运行，跨价态缺口明确 | PASS | `crv13_mcelroy250_internal_ar2` 正式登记为 `internal_comparison_only`（固定 Ar II 密度，仅 `fixed_ne`），250 态/62,236 正能隙碰撞过程/31,118 辐射跃迁，12 工况独立求解；205 新态电离/TBR/RR/DR 全部显式登记为缺失、未置零、不晋升 765 态；7 对等能碰撞与 6,655 条极小 A 显式审计 |
| F. 全套测试及真实数据算例有可核验记录 | 历史测试记录 | 本地 Python 3.13（CI 等价过滤套件）: 4021 passed, 38 skipped, 427 deselected, 6 warnings in 1619.11s (EXIT=0); 前端 Python 3.13 / Node: lint/build OK；unit 23 passed；e2e 10 passed (1.1m)（含真实 McElroy45 浏览器工作台）; 本地全栈与架构守卫: verify 43 passed + 前端通过；architecture checks 19/19 passed（failed 0）；ruff 全通过；mypy 535 文件 0 问题；textbook PASSED; 本地真实资产专项: McElroy 14 passed；R2 定向/便携/本地 13 passed；独立目录 CLI/API/browser 同一工况逐字段一致；bundle restore 与缺失/错 hash/非法温度拒绝通过; Python 3.12: 本机无 Python 3.12 解释器（仅 3.13/3.14/3.15）；CI 配置 matrix 3.12/3.13，推送后远端质量任务记录最终结果；本地 3.13 全套与定向测试已通过 |

## 1. 实际物理模型与科学边界

| 模型 | 角色/范围 | 规模与 SHA-256 | 证据与默认边界 |
|---|---|---|---|
| `crv12_306state` | 历史参考 / 当前默认（不变） | 306 态 | 保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`；本轮不改写冻结证据 |
| `crv13_m10_explicit_560` | 冻结显式研究候选 | 560 态 / 260,071 过程，SHA `f3ce3e03…1fac` | 保留 M10 同源截断证据；不被本轮覆盖 |
| `crv13_mcelroy45_explicit_560` | R2 优先完善研究候选（`explicit_research_candidate`） | 560 态（510 Ar I + 45 Ar II + 5 Ar III）/ 260,089 过程 / 86,260 辐射跃迁，SHA `19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477` | 与当前模型哈希绑定的同源截断证据 `R2_MCELROY_ACCEPTANCE_SUMMARY.json`；不是生产默认也不宣称全面物理收敛 |
| `crv13_mcelroy250_internal_ar2` | 固定 Ar II 密度内部 CR 对照（`internal_comparison_only`） | 250 态 / 62,236 碰撞过程 / 31,118 辐射跃迁，SHA `79663419585fe603288ca23ca4b231e3478c4110dc78f974b7dcb13b6a4c4179` | 无 Ar I/Ar III、无跨价态过程，不晋升统一模型；205 个新态缺口显式登记 |

科学对象边界：Ar I 与 Ar II 为研究主体，Ar III 仅为跨价态边界；本轮不新增高价态、诊断方法、机器学习、论文或 UI 框架，不因 McElroy 与旧模型差异退回旧数据，也不把软件闭合写成物理收敛。

## 2. 统一入口与数据产品

- 安装：`.venv/Scripts/python.exe -m pip install -e ".[dev,web]"`（Python 3.12/3.13）。
- 模型清单：`arspec cr-models [--asset-root <dir>]`；API `GET /api/scene-lab/virtual/coupled-cr/models`；工作台“登记模型的氩理论光谱”从注册表动态获取模型、角色、可用性、许可/DOI、hash、温度域、求解模式和证据状态，不再硬编码白名单。
- 资产恢复：`arspec cr-restore --model-id <id> --bundle-dir <bundle_root> --asset-root <dir>`；本地打包：`arspec cr-package --model-id <id> --destination <bundle_root>`。
- 理论光谱计算：`arspec cr-research --model-id crv13_mcelroy45_explicit_560 --asset-root <dir> --mode fixed_ne --te 1.5 --ne 1e17 --out result.json`；API 同一 `POST /api/scene-lab/virtual/coupled-cr/research`，工作台调用同一端点；三端共享 `cr_research.run_cr_research_spectrum`、`solve_and_measure`、模型注册表、条件身份与结果契约。
- 可重放构建：`python -m scripts.build_mcelroy_ar2_data_product` 执行 source→identity mapping→Υ 转换→45 态候选与 250 态内部对照装配→求解验证→注册表/清单→本地 bundle 校验；缺原始 DAT/M10/NIST 时列出缺失文件及获取途径并拒绝。
- 统一资产：bundle 包含精确模型、溯源 CSV、BUNDLE_MANIFEST、SOURCE_AND_LICENSE 与 RESTORE 说明；McElroy DOI `10.1016/j.jqsrt.2024.109080` 与作者授权范围/日期保留；原始与混合授权数据仅本地/授权目录迁移，不上传公开仓库。
- 独立目录实跑：`explicit_asset_root`；同一工况 `fixed_ne, Te=1.5 eV, ne=1e17 m^-3, total=1e18 m^-3` 关键结果：

  - 模型 SHA-256 `19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477`；条件身份 `351e970524664bba04b473277f1573de7a4697a72101958bae70570eb29a4fc7`；观测身份 `1d06a6fb87054064fc488f91deabba2a84f81a087093b07fdf246f5f575ed79e`。
  - 价态分数 ArI=0.507441、ArII=0.492389、ArIII=1.695635e-04；谱线数 86260；可见线辐亮度 1.095159e-03 W m^-2 sr^-1；全带 1.326674e-02 W m^-2 sr^-1。
  - CLI 与 API 逐字段对比差异：[]；浏览器工作台真实资产端到端下载 JSON 对比通过；缺失/错 hash/未知模型/非法温度/内部模型准中性均显式拒绝（API 状态 {'missing_asset_api_status': 409, 'missing_asset_cli_exit': 1, 'hash_mismatch_api_status': 409, 'hash_mismatch_cli_exit': 1, 'unknown_model_api_status': 422, 'invalid_temperature_api_status': 422, 'invalid_temperature_cli_exit': 1, 'nonpositive_temperature_api_status': 422, 'internal_quasineutral_api_status': 422}）。

## 3. McElroy 专属科学证据

- **逐通道来源比较**：旧 Ar II 内部 981 对 / 1,962 方向过程；McElroy 990 对 / 1,980 方向过程；共同 981 对、新增 9 对、旧独有 0 对。共同对在 15 点 TE 网格最大速率相对差 9.24e+03，中位 0.826；新增 9 对均列出能级、组态、能隙、简并度与速率。
- **981 vs 9 归因**：在三个关键工况，981 对共同来源替换主导光谱变化（可见 NIR 绝对相对变化 12.68%、55.34%、80.83%），新增 9 对贡献 0.06%、0.28%、1.10%；总变化与冻结单因素摘要一致。
- **关键谱线复核**：480.74 nm `rad:ArII:T24->ArII:T08`（3s2.3p4.(3P).4p 4P* J=5/2 → 3s2.3p4.(3P).4s 4P J=5/2，ΔE=2.579048 eV，g=6/6，A=7.8e+07 s^-1）；434.93 nm `rad:ArII:T27->ArII:T08`（3s2.3p4.(3P).4p 4D* J=7/2 → 3s2.3p4.(3P).4s 4P J=5/2，ΔE=2.850679 eV，g=8/6，A=1.17e+08 s^-1）。两者真空介质、能隙波长一致性、NIST A 优先与旧模型一致；身份/单位核验通过。
- **求解温度详细平衡与插值**：990 对在求解/验收网格温度（1.0、1.5、2.0、4.5 eV）最大详细平衡相对误差 6.31e-16，与原始 Υ 线性插值重建误差 0.00e+00；原生 20 点网格最大误差 6.58e-16。1.3 eV 的历史独立线性速率插值出现最大 0.574 的详细平衡残差（极端近阈值对）；这是离散表插值限制，所有本轮 12 工况均位于网格点，不受影响，现行两套 McElroy 模型均拒绝离网格温度。
- **光谱与物种归因**：`fixed_Te1.5_ne1e+17` 可见 NIR 总辐亮度 1.253534e-03 → 1.095159e-03 W m^-2 sr^-1（绝对差 -1.583747e-04，带符号相对差 -12.63%，绝对相对差 12.63%），其中 ArII 贡献绝对差 -1.583347e-04；`fixed_Te2_ne1e+18` 可见总辐亮度 1.139899e-01 → 2.209654e-02（带符号相对差 -80.62%，绝对相对差 80.62%）。关键线 480.74/434.93 nm 上能级布居、直接激发、级联/复合入流与跨价态净通量分解均写入 `R2_MCELROY_EVIDENCE_SUMMARY.json`；直接激发下降与上能级布居下降同号主导，级联/跨价态项作为次级项明示。
- **旧报告字段更正**：旧 `MCELROY_2024_AR2_REPORT.zh.md` 表头将 `abs_relative_change` 写成无符号“相对变化”，本轮已改为“绝对相对变化”并明确带符号相对差、绝对差和物种分解见 R2 证据摘要。

## 4. 同源截断验收、来源敏感性与数值验收分开登记

- 当前模型哈希绑定：`validate model_identity.dataset_sha256 = 19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477`；registry 已将该证据绑定为 `same_source_cutoff_and_solver`。
- 同源 C10/E15/E20 裁剪公共数据逐条一致（层级 300/430/560）；12 工况求解器接受全部通过；截断有限域：fixed_Te1_ne1e+18, quasineutral_Te1（2/12）；受限 10 工况给出失败判据与观测截断差异。
- 截断敏感度概况：A 段通过 2/12，B 段通过 3/12；A 最大价态变化 10.604 pp，B 最大 5.317 pp；A/B 最大可见 NIR 绝对相对变化 13.60%/19.95%。
- 来源敏感性（冻结 McElroy45 vs M10 单因素回归）单独报告为 0/12，最大价态变化 0.886 pp、最大可见 NIR 变化 80.62%；它不被用于判定截断收敛，也不替代物理收敛声明。
- 数值验收与瞬态一致性：12 工况求解器残差/非负/粒子数守恒/准中性检查全部通过；继承冻结 McElroy45 两类瞬态验收，质量守恒最大相对误差 3.06e-11、末态与稳态 ArI 分数最大差 8.24e-07（模型哈希相同）。
- 原 2 pp/10% 预算未修改；未达到标准的点仍允许显式标注的探索性/受限计算，不降低门禁也不自动切换默认模型。

## 5. 250 态 Ar II 内部对照与跨价态缺口

- 正式模型 `crv13_mcelroy250_internal_ar2` 已进入同一注册表/资产清单/求解入口（固定 `fixed_ne`，`total_ar_m3` 为固定 Ar II 密度；与冻结 pre-R2 250 内部模型物理数值逐项一致）；12 工况独立求解全部通过，ArII 分数严格为 1、无 Ar I/Ar III 跨价态过程。
- 等能碰撞复核：7 对等能 McElroy 能级（如 L161/L162 等）具有非零 Υ（有限值），属于不同 LSJ/组态的简并碰撞混合而非物理禁戒；但当前核心 `AtomicKineticDataset` 校验要求严格正能量序，直接纳入同一求解数据集会被契约拒绝，故以显式审计保留在证据中、未置零也未声称禁戒，求解表暂排除；这属于已知 schema 限制与后续科学/架构决策项。
- 极小 A 与 NIST 优先：250 态内部模型含 6655 条 A≤1e-20（多数 1e-30 占位），可见辐亮度份额 1.16e-34；NIST 实验 A 优先 282 对。
- 与 45 态匹配块对照（`fixed_Te1.5_ne1e+17`）：共享可见线 404 条，新增可见线 9493 条，新增线占 250 态可见总辐亮度 14.11%；弱线最大相对变化显著（679.8 倍），级联/弱线尾部不可忽略。
- 205 个新态跨价态通道清单：205 态全部登记电离、TBR、RR、DR 四项来源为缺失（未计算、未置零、不得作为统一 765 态候选）；当前无经过身份核验的现有 FAC 数据可直接复用；按关键工况内部布居排序的最高优先态为 ArII:MC2024:L024, ArII:MC2024:L044, ArII:MC2024:L018, ArII:MC2024:L025, ArII:MC2024:L043（内部布居合计占比 1.750e-07）。本轮登记优先级与缺口，不虚构新跨价态速率。
- 已有 45 态剩余缺口诊断：9 个剩余缺口态（ArII:AKD87_4D4F72, ArII:T03, ArII:AKD87_4D4D52, ArII:AKD87_4D2F72, ArII:AKD87_4D4P52, ArII:AKD87_4D4F52, ArII:AKD87_4D4D32, ArII:AKD87_4D2F52, ArII:AKD87_5S2P32）当前使用 legacy/scenario-network 非零电离速率（每个 3 条分支），但缺乏专门态分辨 FAC 电离/TBR 闭合，非物理零；McElroy45 中这些态电离通量占 ArII 总电离通量 6.243e-06。14 条缺失 FAC 分支（M9 9 条 + M10 5 条，共 6 个态）在模型中对应 14 条零值占位过程（`all_values_zero=True`），显式披露为无 FAC 块占位而非物理零测量。

## 6. 数据缺口表（后续数据任务，不阻塞本轮架构交付）

| 缺口 | 受影响对象 | 当前处理 | 来源/获取路径 | 影响与优先度 |
|---|---|---|---|---|
| 205 个新 McElroy Ar II 态跨价态电离/TBR/RR/DR | L001–L250 中未映射到 M10 45 态的 205 态 | 未计算、未置零、不构建 765 态；仅保留 560 态统一模型与 250 态内部对照 | 需要身份核验的 FAC/密网格 CI、RR/DR 数据；现有 45 态数据不直接复用 | 阻塞 250 态晋升统一候选；按内部布居优先 L024/L044/L018 等 |
| 9 个 Ar II 剩余缺口态专用电离/TBR | ArII:AKD87_4D4F72, ArII:T03, ArII:AKD87_4D4D52, ArII:AKD87_4D2F72, ArII:AKD87_4D4P52, ArII:AKD87_4D4F52, ArII:AKD87_4D4D32, ArII:AKD87_4D2F52, ArII:AKD87_5S2P32 | legacy/scenario-network 非零速率，明确标记非专门闭合、非零填充 | 需专门密网格 FAC 电离/TBR（对应态身份核验后） | 当前通量占比低但数据完备性未闭合；不阻塞 R2 架构验收 |
| 14 条缺失 FAC 分支零值占位 | ArII:T24/T27/T28/T34/T22/T23 到 ArIII 终态 | 14 条零值过程显式披露，不解释为物理零 | 需补算缺失 dense/FAC 分支速率 | 影响对应分支电离/TBR 小通量；已记录 |
| 7 对等能 Ar II 碰撞 | L161/L162, L189/L190, L193/L194, L212/L213, L218/L219, L224/L225, L245/L246 | 非零 Υ 审计为非禁戒简并混合；核心 schema 正向能隙校验要求下未纳入求解表（未置零） | 需核心动力学数据集正能隙契约扩展审批 | 影响高阶混合/光谱尾部；不改变本轮 12 工况与 560/250 已验收结果 |
| 极小 A 占位值 | 250 内部模型中 6,655 条 A≤1e-20（1e-30 占位） | 保留并审计，NIST A 优先 282 对；辐亮度贡献可忽略 | 无可替代理论/实验 A 的跃迁保持占位语义 | 不驱动光谱；后续可补理论 A 或保持披露 |
| 离网格速率插值详细平衡残差 | McElroy45 全部 990 内部对，在 1.3 eV 等离网格 Te | 1.0/1.5/2.0/4.5 eV 网格上严格 ≤6.3e-16；离网格线性插值残差最大 0.574 已量化 | 可改详细平衡一致插值或 log-T 插值方案，需科学批准 | 不影响 12 个在网格验收工况；离网格求解现已拒绝 |
| Υ 温度插值敏感性 | 全部 McElroy Υ 数据 | 原生 20 点线性 Te 插值；未做 log-T/log-log 敏感性 | 后续做插值敏感性对照并决定是否升级 | 来源敏感性的一部分，非本轮阻塞 |
| 实验验证与默认生产准入 | 全部模型 | 未宣称 E4–E6；默认仍 `crv12_306state`；McElroy45 为显式优先研究候选 | 需独立实验数据、批准与验收 | 不属于软件架构闭合，保持开放 |

## 7. 测试与可复现证据分层

- CI 便携测试：不依赖本地受限数据；覆盖模型注册表/catalog、API 显式拒绝、单测、bundle 合成读写、前端 lint/build/unit、架构守卫。
- 本地真实数据测试（`local_raw_data`/`local_processed_data`）：真实 McElroy 源 SHA、映射/源审计、bundle hash、真实 McElroy45/250 模型、本地集成脚本。
- 独立目录复现：外部系统临时目录 + 独立资产根，bundle 恢复到非旧 outputs 路径，CLI/API 同一工况逐字段一致；浏览器真实资产 e2e 从下载 JSON 与 API 对比通过。
- 测试证据摘要：[R2_TEST_EVIDENCE.json](./R2_TEST_EVIDENCE.json)（本地 Python 3.13 CI 等价套件、前端/架构/真实资产与独立目录复现；Python 3.12 由 CI matrix 验证）。
- 关键入口命令：

```bash
python -m scripts.build_mcelroy_ar2_data_product
python -m scripts.run_r2_mcelroy_truncation
python -m scripts.run_r2_mcelroy_evidence
python -m scripts.run_r2_250_internal_audit
python -m scripts.verify_r2_integration --browser-e2e
python -m scripts.render_r2_report
```

## 8. 建议

- PR #75 已合并，最终验收状态见 R2 冻结报告；不建议将 McElroy45 或 250 态改为生产默认。
- 科学上继续使用 McElroy45 作为优先显式研究候选（保留 0/12 来源回归失败与 2/12 同源截断有限域标记），若需推进 250 态统一模型，优先补齐 205 新态跨价态数据并按缺口表排序开展工作。

