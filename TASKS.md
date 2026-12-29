# 当前任务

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

## 2026-12-24 AKD-47—56 Ar I/Ar II CR 物理闭环专项（本地研究分支）

- **范围/运行**：按阶段目标仅完成 Ar I/Ar II CR 物理闭环；Ar III 仅闭合边界，不扩展高价；权威 run `183e3132f734`（`outputs/akd01-akd07/runs/akd47-183e3132f734/`）；新增 `scripts/ar_i_ii_cr_model.py`（统一研究模型 API）、`scripts/run_akd47_56_unified_closure.py`、`tests/test_akd47_56_unified_closure.py`、报告 `docs/AKD_47_56_UNIFIED_CLOSURE_REPORT.zh.md` 与跟踪摘要 `docs/AKD_47_56_UNIFIED_CLOSURE_SUMMARY.json`；未改生产/冻结契约。
- **统一模型与结果**：`ArIArIICRModel` 提供固定 ne/准中性稳态、分段 expm 瞬态（投影前误差）、能量/光子线表与连续谱；参考 2 eV：显式候选 0.34709/0.61111/0.04180，ADF11 复合校准候选 0.01132/0.82047/0.16821，FAC 4D/4F 0.35104/0.61807/0.03088，QN 0.34692/0.61082/0.04227（ne=6.9535e17）；300–900 nm 谱积分误差 4.77e-7。过程覆盖矩阵含 17+ 组与显式缺口；ADF11 有效阶段路线 2 eV 分数 0.00464/0.95312/0.04224，与显式两路线不一致（OPEN_DISAGREEMENT）。
- **不确定性与收敛**：AKD-53 修复 AKD-45 回归（恢复逐跃迁对扰动、辐射 A 同时作用于速率/发射、RR/DR 阶段独立因子、4D/4F 配对同随机数）：2 eV ArI/II/III 分数半宽 0.573/0.305/1.170（4D/4F 配对宽度比 1.014/0.988/0.672）；ArII 480.74/434.93 半宽 0.223、ArI 811.75/750.59 0.341。嵌套层集：ArI ground+4s-only 缺关键线失败；ArII 52/53 态在 Te1.5–2.5、ne1e16–1e17 关键线差 ≤0.50% 满足 5% 预算；瞬态 100/200/400 步稳态差 ~3e-7，预投影误差 7.6e-8→2.9e-8。工作域随复合情景：ArIII<10% 最大 Te 基线 2.0 eV、ADF11 校准 1.75 eV、FAC 4D/4F 2.0 eV。
- **科学验收分层**：数学/数值闭环 CLOSED（稳态/QN/瞬态/谱、解析 Boltzmann/Saha、残差/守恒/步长、辐射 A 一致性通过）；数据闭环 NOT CLOSED（低电荷 ArII→ArI 态分辨复合、ArII 4D/4F/ArI 4s 电离数据缺口）；物理可信度 CONDITIONAL（受复合情景/4D4F/ArIII边界/Te-ne-总氩条件限制；共享下态 ArII 480.74/434.93 线比较稳健）；实验验证 OPEN；独立审查 OPEN_PENDING。
- **验证**：`pytest tests/test_akd47_56_unified_closure.py -q` → 2 passed；Ruff 全库通过；报告/任务教材检查 PASSED；模型模块与报告不宣称 E4–E6 或生产准入。

## 2026-12-24 AKD-45/46 本轮 Ar I/Ar II 收敛收尾（本地研究分支）

- **范围/运行**：Ar I 中性原子 + Ar II 一价离子收敛收尾；权威 run `8ac4eb67f7aa`（`outputs/akd01-akd07/runs/akd45-8ac4eb67f7aa/`）；新增 `scripts/run_akd45_46_convergence_closure.py`、`tests/test_akd45_46_convergence_closure.py`、报告 `docs/AKD_45_46_CONVERGENCE_CLOSURE_REPORT.zh.md` 与跟踪摘要 `docs/AKD_45_46_CONVERGENCE_CLOSURE_SUMMARY.json`；未改 53 态基线/生产/冻结契约。
- **关键结果**：AKD-45 初版传播经 AKD-53 复验发现遗漏逐跃迁对扰动且辐射 A 扰动未同步用于发射强度；AKD-53 修正后（80 抽样配对）：ArI 分数 [0.1538,0.5458]（半宽0.573，AKD-35 0.618）、ArII [0.4249,0.7870]（0.305，原0.337）、ArIII [0.0141,0.0907]（1.170，原2.067）；ArII 480.74/434.93 线比 [0.4648,0.6802]（半宽0.223），ArI 811.75/750.59 [1.1317,2.0729]（半宽0.341，原0.583）；4D/4F 配对宽度比 1.014/0.988/0.672。
- **收敛验收结论**：数值/辐射链 CLOSED_PASS（绝对积分/线形/仪器链守恒）；ArI/II 关键线拓扑 CLOSED_CONDITIONAL（需 4p 层，52/53 态差 0.125%）；物理布居与绝对强度 **NOT converged**：首要阻塞为 Ar II→Ar I 低电荷复合（ATM-01 比 ADF11/NIFS 高约 40–140 倍，总尺度导致 ArI/II 分数变化约一个数量级）和 ArII 4D/4F FAC/ADF07 不确定度（占82.4%通量、2 eV差约40%、形状数倍）；经典 487.99 nm 线需人工批准 ArII:T34（index35）候选，54态情景仅研究；仪器/诊断仅条件性，无 E4–E6，独立审查 pending；保守域 `Te <= 2.0 eV`。
- **本轮全部验证**：`pytest tests/test_akd45_46_convergence_closure.py -q` → 1 passed；AKD-39—46 定向测试 8 passed；Ruff 全库通过；教材检查 PASSED；此前 AKD-31/38 的 Ruff/mypy/verify 边界保持。

## 2026-12-24 AKD-43/44 Ar II 4D/4F FAC 情景与 487.99 nm 候选态仲裁（本地研究分支）

- **范围/运行**：继续 Ar I/Ar II 收敛；AKD-43 run `8737646e6a5f`（`outputs/akd01-akd07/runs/akd43-8737646e6a5f/`），AKD-44 run `626df8b3fa57`（`outputs/akd01-akd07/runs/akd44-626df8b3fa57/`）；新增 `scripts/run_akd43_ar2_4d4f_487p99.py`、`scripts/run_akd44_ar2_4p2d5p.py`、`tests/test_akd43_44_ar2_4d4f_487p99.py`、报告 `docs/AKD_43_44_AR2_4D4F_487P99_REPORT.zh.md` 与两份跟踪摘要；未改 53 态基线/生产/冻结契约。
- **AKD-43 结果**：将 8 个 4D/4F 态的 FAC 标定全曲线替换原 ADF07 4D/4F 总量（保留分支并重算 TBR）后，Ar II 布居加权有效电离系数相对基线为 0.357/0.571/0.731/0.784/0.869（Te=1/1.5/2/2.5/3 eV）；2 eV ArIII 边界分数 0.04180→0.03088（-26.1%），1.5 eV 相对 -42.9%，2.5 eV -11.3%；关键 Ar I/II 可见线最大变化 2 eV 1.17%、3 eV 13.5%。487.99 nm 上态仲裁：ADF04 重复身份候选 index35（E=19.1148 eV，从 T11 的 A=8.79e7 s^-1、Upsilon≈34.4）与 index49（21.2307 eV，A=4.26e5、Upsilon≈0.0176）；NIST 488.1226 nm A=8.23e7、J=5/2；依据 E1 证据人工选择 index35 为研究候选、拒绝 index49，仍待人工批准。
- **AKD-44 结果**：构造 54 态情景新增 `ArII:T34`（4p 2D*5/2，NIST 19.68005 eV，g=6），加入 68 条 ADF04 转换碰撞过程与 9 条 NIST 辐射线（含 488.1226、422.935、408.354、624.485、640.098 nm 等）+ profile C 级电离/TBR；2 eV T34 布居分数 3.86e-9，488.1226 nm 线辐亮度 5.14e-4 W m^-2 sr^-1，488.12/480.74=0.409；ArII 分数 0.61111→0.61245（+0.22%），关键 ArI/II 线最大变化 6.3%；仅情景、不写入基线。
- **验证/边界**：`pytest tests/test_akd43_44_ar2_4d4f_487p99.py -q` → 2 passed；Ruff 通过；教材检查 PASSED。`production_admission=false`；4D/4F 映射与 T34 身份/碰撞数据均需人工审查；无实验 E4–E6；独立审查 pending。

## 2026-12-24 AKD-42 Ar II 4D/4F FAC 电离交叉、经典 Ar II 线映射与情景鲁棒性（本地研究分支）

- **范围/运行**：继续 Ar I/Ar II 收敛；权威 run `63dcec71a7c0`（`outputs/akd01-akd07/runs/akd42-63dcec71a7c0/`）；新增 `scripts/run_akd42_ar1_ar2_crosschecks.py`、`tests/test_akd42_ar1_ar2_crosschecks.py`、报告 `docs/AKD_42_AR1_AR2_CROSSCHECKS_REPORT.zh.md` 与跟踪摘要 `docs/AKD_42_AR1_AR2_CROSSCHECKS_SUMMARY.json`；未改生产/冻结契约。
- **关键结果**：(1) FAC Ar II large 全初态 `.cir` 以 ADF07 基态逐 Te 标定后，低 3d 4D/4F 8 个态在 2 eV 的 FAC/模型电离率比值 0.569–0.611（中位 0.593），1–4.5 eV 归一化形状比 0.265–1.743（4D 约 0.32–1.61）；独立理论支持 4D/4F 远大于基态的量级，但 ADF07 4D/4F 曲线仍有约 40%（2 eV）至数倍（高 Te）理论不确定度，影响当前 82.43% Ar II 电离通量。(2) 经典 Ar II 480.60 nm air 对应真空 480.736 nm、模型 `ArII:T24->ArII:T08`（完整闭合）；487.99 nm air 对应 NIST 真空 488.1226 nm，A=8.23e7 s^-1，下态 ArII:T11 存在，但上态 4p 2D* 5/2 不在当前目标集，因此该经典诊断线缺失，不能只加辐射半态。(3) 2 eV 跨 6 个原子速率情景鲁棒性：ArI 分数 30.7 倍范围、ArII 1.34 倍、ArIII 4.02 倍；ArII 线比 480.74/434.93 仅 2e-8 变化（极稳健），ArI 线比 811.75/750.59 约 13.7% 变化。
- **结论/下一步**：Ar II 4D/4F 电离需以 FAC/独立理论给出不确定度区间并一致口径对照 SCD stage2；需审查将 ArII 4p 2D*5/2 等经典线上态纳入候选集（须完整碰撞/A/映射）；继续低电荷 ArII→ArI 复合闭合与 ArI 4s/4p 绝对电离；保持 Ar I/II 范围、`Te <= 2.0 eV` 保守域、不扩展高价。
- **验证**：`pytest tests/test_akd42_ar1_ar2_crosschecks.py -q` → 1 passed；Ruff 通过；教材检查 PASSED。

## 2026-12-24 AKD-41 Ar II→Ar I 双分量复合与 Ar II 电离分解（本地研究分支）

- **范围/运行**：继续 Ar I/Ar II 收敛；权威 run `762e389dc392`（`outputs/akd01-akd07/runs/akd41-762e389dc392/`）；新增 `scripts/run_akd41_rr_dr_decomposition.py`、`tests/test_akd41_rr_dr_decomposition.py`、报告 `docs/AKD_41_RR_DR_DECOMPOSITION_REPORT.zh.md` 与跟踪摘要 `docs/AKD_41_RR_DR_DECOMPOSITION_SUMMARY.json`；未改生产/冻结契约。
- **关键结果**：用 NIFS 总光吸收 Milne RR（高/低自旋约定）与 `ADF11 ACD stage1 − RR − TBR` 残差构造双分量复合情景；各 Te 迭代总有效系数与 ADF11 失配 <6e-14，2 eV 分数 0.0113/0.8205/0.1682，关键 Ar I/II 线最大变化 96.7%（1–3 eV 范围约 95–119.6%）；RR/DR 内部分配 high/low 对 Ar I/II/III 分数相对差 <8e-7、关键线差异 <0.01%，说明总复合尺度而非 RR/DR 划分主导。Ar II 电离通量分解：基态速率 1.497e-20 m³/s 与 SCD stage2 1.974e-20 比值 0.758；布居加权总有效 9.131e-20（4.63 倍），其中 ADF07 4D/4F 占 82.43%，profile C 其他态 17.57%；SCD stage2 是基态有效定义，与布居加权定义不可直接等同，但 4D/4F 贡献需独立理论复核。
- **结论/边界**：Ar I/Ar II 主要阻塞仍是总有效复合尺度（ATM-01 C 级 RR/DR 高约 40–140 倍）；后续采用“总有效系数闭合 + 态分辨 RR/DR 数据替换”双轨，不能拆 ADF11 到逐态；Ar II 4D/4F 电离与布居需独立交叉；保持 `Te <= 2.0 eV` 保守域，不扩展高价。
- **验证**：`pytest tests/test_akd41_rr_dr_decomposition.py -q` → 1 passed；Ruff 通过；图 `fig_akd41_rr_dr_decomposition` 生成并通过 canvas/宽度检查；教材检查 PASSED。

## 2026-12-24 AKD-40 Ar II→Ar I 复合闭合：ADF11 有效系数与 NIFS Milne 约束（本地研究分支）

- **范围/运行**：继续 Ar I/Ar II 收敛，Ar III 仅闭合边界；权威 run `616f16fde107`（`outputs/akd01-akd07/runs/akd40-616f16fde107/`）；新增 `scripts/run_akd40_recombination_closure.py`、`tests/test_akd40_recombination_closure.py`、报告 `docs/AKD_40_RECOMBINATION_CLOSURE_REPORT.zh.md` 与跟踪摘要 `docs/AKD_40_RECOMBINATION_CLOSURE_SUMMARY.json`；未改生产/冻结契约。
- **关键结果**：ADF11 stage 约定核验：ArI ground/SCD stage1 比值 0.353，ArII ground/SCD stage2 比值 0.758；但模型总 ArII 有效电离为 SCD stage2 的 4.63 倍（4D/4F 等激发态电离为主要来源），需复核。NIFS 总光吸收 Milne 代理（总通道，自旋约定 1.0/0.5 区间）：2 eV ArII→ArI RR 为 `3.92e-20 / 1.96e-20 m3/s`，ADF11 ACD stage1 为 `6.80e-20`（比值 0.576/0.288），相比 ATM-01 显式 RR/DR `2.798e-18` 低约 40–140 倍。Te 依赖自洽 ADF11 校准（保持 TBR 配对，仅整体缩放 RR/DR）在 1–3 eV 三次迭代收敛至失配 <3e-13，f_ar2=0.0250/0.0223/0.0243/0.0441/0.1091（Te=1/1.5/2/2.5/3 eV），f_ar3=0.3237/0.3332/0.3336/0.3876/0.6245；2 eV ArI/II/III 分数 0.0113/0.8205/0.1682，关键 ArI/II 线最大变化 95–119.6%（2 eV 96.7%）。
- **结论/边界**：Ar II→Ar I 低电荷复合是 Ar I/Ar II 收敛首要阻塞；ADF11 有效系数不能拆分到逐态，NIFS 总吸收仅为总量级代理；当前 ATM-01 C 级 RR/DR 与 ADF11/NIFS 数量级不一致，复合闭合前不得宣称 Ar I/Ar II 布居/绝对强度已收敛。保持 `Te <= 2.0 eV` 保守适用范围与 Ar III 闭合边界，不扩展高价。
- **验证**：`pytest tests/test_akd40_recombination_closure.py tests/test_akd39_ar1_ar2_convergence.py -q` → 2 passed；Ruff 通过；图 `fig_akd40_recombination_closure` 生成并通过 canvas/宽度检查；教材检查 PASSED。

## 2026-12-24 AKD-39 Ar I / Ar II 复合预算、FAC 4s 电离与层集收敛（本地研究分支）

- **范围**：遵循阶段目标收束，仅聚焦 Ar I（中性原子）与 Ar II（一价离子）；Ar III 仅作 Ar II 电离闭合上边界，Ar IV+ 不扩展。权威 run `e1ffb20c15d5`（`outputs/akd01-akd07/runs/akd39-e1ffb20c15d5/`）；新增 `scripts/run_akd39_ar1_ar2_convergence.py`、`tests/test_akd39_ar1_ar2_convergence.py`、报告 `docs/AKD_39_AR1_AR2_CONVERGENCE_REPORT.zh.md` 与跟踪摘要 `docs/AKD_39_AR1_AR2_CONVERGENCE_SUMMARY.json`；未改生产/冻结契约。
- **关键结果**：Ar II→Ar I 显式复合有效系数 `2.798e-18 m3/s` 为 ADF11 ACD stage-1 `6.799e-20 m3/s` 的 41.15 倍；SCD stage-2 与 ADF07 ArII 基态电离同量级（比值约 1.10），支持 stage 约定。ADF11 校准情景（仅整体缩放 C 级 RR/DR，TBR 保持配对）使 2 eV ArI/II/III 分数从 `0.3471/0.6111/0.0418` 变为 `0.0113/0.8205/0.1682`，关键线最大变化 96.7%（1.0 eV 达 3950%），说明 Ar II→Ar I 复合数据是 Ar I/II 现阶段首要阻塞。FAC Ar I 4s/亚稳态电离形状经 ADF07 基态校准后比当前 profile-shifted C 高约 65.9–146.5 倍（2 eV T02/T03/T04/T05 为 85.4/83.7/78.0/85.4），但当前参考 ne 下 Ar II 分数仅变 0.21%、亚稳态分数变 ≤1.7%、关键线变 ≤1.37%，高亚稳态密度条件下需重新评估。分层能级：Ar I ground+4s 缺失 4p 可见线（失败）；Ar II 前 6 层（22–43 态）缺 4p 线失败，加入 4p 层（52 态）后 6 条关键 Ar I/II 线齐全且相对 53 态最大变化 0.125%，最终 53 态为 0。
- **验证**：`pytest tests/test_akd39_ar1_ar2_convergence.py -q` → 1 passed；Ruff 新脚本/测试通过；图 `fig_akd39_recomb_fac_convergence`（150 mm v2）生成并通过 canvas/宽度检查；教材检查 PASSED。
- **结论/下一步**：Ar I/Ar II 最大未收敛项为低电荷 Ar II→Ar I RR/DR/级联数据与 ADF11 有效系数边界（禁止混算/拆态）；Ar I 4s/4p 绝对电离需独立理论校准；53 态下 6 条关键 Ar I/II 线已达 0.125% 层内稳定但被复合不确定度主导；继续聚焦 Ar I/II 复合数据/映射/实验验证，不扩展高价收敛。

## 2026-12-24 阶段目标收束：Ar I（原子）与 Ar II（一价离子）收敛，不纳入高价收敛

- **目标范围**：当前阶段以 Ar I（中性原子）与 Ar II（一价离子）为唯一收敛对象：Ar I 15 态（含 4s 亚稳态/共振态与 4p 态）的布居、可见/近红外线、亚稳态/逐级激发与电离；Ar II 33 个候选态的布居、可见/近红外诊断线（含 434.93/480.74/442.72 nm 等）、激发/退激发、Ar II 激发态电离与 Ar II→Ar I 复合/级联数据。
- **边界处理**：Ar III 不作为独立收敛目标，仅作为 Ar II 电离的上边界/闭合边界与适用域限制保留；Ar IV 及以上电荷态不纳入本阶段收敛工作，已有 ADF07/ADF11 集总 Ar IV 情景仅作为 `Te>3 eV` 失效边界说明。在当前模型下 `Te <= 2.0 eV`（Ar III 分数 <10%）为保守工作范围，高 Te 只作条件性结论。
- **收敛验收**：以 Ar I/Ar II 关键可见/近红外线比、关键布居/亚稳态分数与绝对辐射在误差预算内稳定为目标；优先补齐 Ar I/Ar II 主导通道（Ar I 亚稳态/4s/4p、Ar II 激发态与 Ar II→Ar I 复合、40 对无 A 与 40 对能量次序冲突中影响 Ar I/II 的部分），并完成 Ar I/II 嵌套能级集收敛与独立理论/实验交叉；高价 Ar III/Ar IV 收敛不再列入交付。
- **与研究记录关系**：AKD-31—38 的 Ar III/Ar IV 结果保留为已完成的历史限制证据，不删除、不覆盖；后续任务（AKD-39 起）按本收束目标执行。

## 2026-12-24 AKD-31—AKD-38 Ar CR-Full 科学收敛与诊断能力验证（本地研究分支）

- **运行与基线**：在 `codex/ar-cr-full-v1-research` 继续扩展；权威 run `3846f97df43f`（`outputs/akd01-akd07/runs/akd38-3846f97df43f/`）；保留 AKD-24—30 的 `69d6a7cb38a7` 与旧光谱结果不覆盖；新增 `scripts/akd31_radiative_integration.py`、`scripts/run_akd31_38_science_convergence.py`、`scripts/fac_inputs/akd33_pfac_excited_ion.py`、`tests/test_akd31_radiative_integration.py`、`tests/test_akd31_38_science.py`、报告 `docs/AKD_31_38_SCIENCE_REPORT.zh.md` 与跟踪摘要 `docs/AKD_31_38_SCIENCE_SUMMARY.json`；未改生产/冻结契约。
- **科学结果**：AKD-31 定位旧 0.001804 vs 0.002393 矛盾为本征窄线粗网格欠采样；解析总和 0.011940 W m^-2 sr^-1，修正细网格能量误差 1.03e-8、光子 7.93e-9，理想案例 ≤1e-6；AKD-32 552 对正逆速率能隙反演最大标准差 1.37e-14 eV，ADF04/NIST 能隙中位差 0.359 eV，ADF11 未混用；AKD-33 新跑 FAC 激发态电离仅用于归一化温度形状交叉（Ar I 4s 比值约 0.75–1.27，FAC 绝对单位未核验），ADF04 ArII 激发通量与灵敏度最高，RR/DR 对关键线/ArIII 影响大；AKD-34 53 态上限关键线未收敛，ArIII≥10% 从 2.25 eV、≥50% 从 2.5 eV，两能级解析/数值极限差 ≤2.2e-16；新增 ADF07 stage-3 + ADF11 ACD stage-3 集总 ArIV 边界情景：Te≤2.25 eV ArIV=0，4.0/4.5 eV ArIV 分数 4.7–16.4%、关键 ArIII 线变化同量级；AKD-35 80 次相关抽样给出 ArII 线比 0.556 [0.456,0.682]、ArIII 分数 [0.0168,0.128]，RR/DR 与 ADF07/ADF04 主导；AKD-36 阵列/扫描/时间门正演，能量面积误差 3.7e-6/2.74e-8，仪器参数均标理论假设；AKD-37 35 点中 25 可辨识/10 弱/0 基线不可辨识，2 eV Fisher σlnTe=3.59e-3、σlnNe=4.22e-2，模型误差主导 20 点；线比方案 2 eV σlnNe=12.77 无法独立约束 ne，多时间窗（1 s 瞬态门+稳态门）中位 σlnTe/σlnNe=0.00148/0.0174；18 次扰动模型反演因模型失配出现平均 |bias lnNe|=0.145 且线性 95% 覆盖率仅 6%，不能宣称普适诊断极限。
- **验证与边界**：定向回归 12 passed（含 AKD-31/38 新测试 5 项）；Ruff 全库、mypy 506 文件、`arspectwin.verify`（后端 43 passed、前端 lint/build）与教材检查通过；冻结 blob `7a450905...` 未变。`production_admission=false`；本轮改动独立只读科学审查仍 pending，不自动标记 completed；无实验 E4–E6。
- **下一阶段剩余问题（按收束目标）**：FAC 绝对单位/更大组态与 Ar I/Ar II 唯一态映射、Ar II→Ar I 低电荷复合/级联来源、40 对无 A 与 40 对能量次序冲突中 Ar I/Ar II 相关通道补齐、Ar I/Ar II 内部嵌套能级集收敛与高激发/亚稳态补齐、Ar I/Ar II 诊断线真实实验 E4–E6 验证、固定提交独立审查；Ar III 仅保留闭合边界与适用域限制，不开展高价收敛。

## 2026-12-24 AKD-24—AKD-30 Ar CR-Full 研究扩展（本地研究分支）

- **模型与运行**：在 `codex/ar-cr-full-v1-research` 继续扩展；权威 run `69d6a7cb38a7`（`outputs/akd01-akd07/runs/akd23-69d6a7cb38a7/`），53 态/1490 过程（B230/C1260），模型身份 `ac981f39243774576b3681601986ae1fc84379b7ef8c12382c1b57766e27f2f9`；新增 `scripts/ar_cr_rate_conversion.py`、`scripts/replay_akd24_30_research.py`、报告 `docs/AKD_24_30_CR_RESEARCH_REPORT.zh.md` 与数据无关数值测试 `tests/test_akd27_quasineutral_numeric.py`；未改生产/冻结契约。
- **能力**：AKD-24 速率转换/详细平衡独立函数、温度策略与 40 对能量次序冲突逐对排除；AKD-25 ADF07 `dere07`/`szd97` 全曲线与 Puech 电离交叉核对、初态阈值修正、Ar III 未分辨末态显式统计分支及敏感性；AKD-26 129 对电离/TBR 全配对与 RR/DR 来源审计（未混用 ADF11、无 Arnold 本地拟合）；AKD-27 固定 ne 与准中性 60 点扫描、投影前/不投影质量漂移显式报告、BDF 刚性瞬态；AKD-28 辐射拓扑/缺失 A 与冲突情景误差预算/亚稳态共振情景/逐层能级检查；AKD-29 统一 `AtomicKineticDataset` 与 300–900 nm 合成光谱；AKD-30 唯一 run 清单哈希、ATM-13 claim registry 绑定实际 replay run。
- **验证**：定向测试 7 passed（AKD-24 转换/数值 3 + AKD-27 数值 3 + CR 摘要 1）；AKD 本地重放 `cd4d6d4f3590`（fresh run `ab131b675541`）16 项检查全通过、18 产物哈希通过；ATM-13 定向测试 3 passed；ATM-08—13 完整重放 `768fcae8f38d`（223.67 s，overall_passed=true，claim registry 与实际 replay run 绑定通过）；Ruff 全库、mypy 506 文件、arspectwin.verify（后端 43 passed、前端 lint/build）与报告/任务文档教材检查通过。
- **边界/未闭合**：`production_admission=false`；当前 AKD-24—30 改动独立科学审查 pending（不自动标 completed，须绑定实际 commit/run ID）；缺失 A 情景 top-8 线最大变化约 88.95%，40 对能量次序冲突需人工映射；53 态上限下关键线逐层未收敛；C 级跨电荷近似与封闭 Ar III 主导高 Te；无实验 E4–E6。
- **产物**：本地 `outputs/akd01-akd07/runs/akd23-69d6a7cb38a7/`；跟踪摘要 `docs/AKD_19_23_CR_FULL_SUMMARY.json`（已更新为 AKD-24—30 扩展）、报告 `docs/AKD_24_30_CR_RESEARCH_REPORT.zh.md`、测试与重放脚本；原 AKD-19—23 报告保留历史基线记录。

## 2026-12-24 AKD-19—AKD-23 Ar CR-Full v1.0 研究原型（本地研究分支）

- **模型**：新增 `scripts/run_akd19_23_cr_full_research.py`，run `akd23-c23d4e5f6a7b`；53 态（Ar I 15/Ar II 33/Ar III 5）、1358 过程（B 230、C 1128），复用 `RateProcess`/`assemble_rate_matrix`/`solve_population`/`expm`，未改生产/冻结契约。Ar I 用本地 LXCat 54 对数据；Ar II/III 用 ADF04 ssh42 选中态有效碰撞强度转换（Ar II 488 对，40 对 ADF/NIST 能量次序冲突排除；Ar III 10 对）；NIST 选中态辐射跃迁 122 对（Ar II 40 对无 A 明确省略）；跨电荷电离/RR/DR/TBR 为显式 C 级近似与详细平衡。
- **验证**：稳态 Te 1.0–4.0 eV 残差数值零级(<1e-17)、总密度守恒误差 <1e-12、非负；2 eV 分数 Ar I 0.960764/Ar II 0.037928/Ar III 0.001308；瞬态分段传播+总量投影至 100 s 与稳态相对差 5.54e-8，质量误差 1.28e-16；122 条发射线表；C 级 ±50%/×2、B 级 ±20% 情景敏感性传播至电荷分数与线辐射率（C 电离低半值线最大变化约 48.98%）；闭合矩阵 CSV。
- **验收**：研究原型 9 项通过/部分，独立科学审查 completed（Critical 0/Required 0，3 项非阻塞建议保留）；C 级近似主导 Ar III 分数，ADF04 转换/近阈共振/详细平衡/FAC 未收敛等限制已记录；`production_admission=false`。
- **产物**：本地 `outputs/akd01-akd07/runs/akd23-c23d4e5f6a7b/`；跟踪摘要 `docs/AKD_19_23_CR_FULL_SUMMARY.json`、报告 `docs/AKD_19_23_CR_FULL_REPORT.zh.md`、测试 `tests/test_akd19_23_cr_full_research.py`。

## 2026-12-24 AKD-18 FAC 自主计算与配置收敛首轮（本地研究分支）

- **计算范围**：在 WSL2 FAC 1.1.5/pfac 独立环境为 Ar I、Ar II、Ar III 运行 small/large 组态空间结构、激发/电离表及 MaxwellRate（温度 1.0–4.5 eV）；输出本地 `outputs/akd01-akd07/fac/akd18/`，deck `scripts/fac_inputs/akd18_*.sf` 与 `akd18_pfac_species.py`。
- **结果**：能级 small/large：Ar I 29/55、Ar II 64/121、Ar III 86/162；共同唯一态 27/44/50；能量差中位/最大 Ar I 0.0177/0.176、Ar II 0.0679/0.747、Ar III 0.0456/0.374 eV；激发匹配跃迁 24/74/206，rate 列相对差中位/最大 Ar I 9.14%/134.3%、Ar II 24.21%/1303%、Ar III 13.83%/389.4%；电离匹配 2/10/13，表列有限非负。
- **NIST 交叉核对**：前20能级 J/宇称最近能量（唯最近目标）0.05/0.2 eV 内 Ar I 1/1、Ar II 3/8、Ar III 8/10（重复目标分别 11/9/4 行，非身份映射）。
- **结论/边界**：配置空间仍未收敛、rate 绝对单位/近阈共振/能量网格收敛/详细平衡/不确定度待核验；FAC 数据仍为独立理论候选，`research_only=true`、`production_admission=false`；新增跟踪摘要 `docs/AKD_18_FAC_AUTONOMOUS_SUMMARY.json` 与报告 `docs/AKD_18_FAC_AUTONOMOUS_REPORT.zh.md`；未改生产/冻结契约。

## 2026-12-24 AKD-17 目标态身份、重复态与辐射跃迁身份审计（本地研究分支）

- **目标态集合**：本地运行 `akd17-a17b2c3d4e5f` 生成 53 个研究候选目标态：Ar I 15（现有模型能级与 NIST 唯一态 1e-4 eV 内对应）、Ar II 33（`ssh42 ar1` 与 NIST <21 eV 严格 identity 双边唯一候选）、Ar III 5（`ssh42 ar2` 与 NIST 基组态 <5 eV 候选）。
- **重复态与跃迁身份**：Ar II ADF04 531 能级/394 唯一键/137 重复行，Ar III 993 能级/609 唯一键/384 重复行；NIST 选中态跃迁 Ar I 31 对、Ar II 122 对、Ar III 6 单对+3 多分量对（12 分量行）；ADF04 选中目标态激发跃迁 Ar II 528/528、Ar III 10/10，无重复目标对。
- **输出与边界**：本地 `outputs/akd01-akd07/runs/akd17-a17b2c3d4e5f/`（目标态表、NIST 选中跃迁身份表、ADF04 选中激发跃迁候选表、summary）；跟踪索引 `docs/AKD_17_TARGET_STATE_MAPPING.json` 与报告 `docs/AKD_17_TARGET_STATE_MAPPING_REPORT.zh.md`；全部 `identity_status=research_candidate_pending_human_review`、`production_admission=false`；未自动批准映射、未改生产/冻结契约。

## 2026-12-24 AKD-16 统一当前三个开发分支（本地研究分支）

- **统一分支**：新建 `codex/ar-cr-full-v1-research`，以 PR #58 `58738e9` 为起点，合并 PR #56 `codex/ar-cr-standard-data-audit`（`4cac022`，合并提交 `5c81e53`）与 PR #57 `codex/atm08-atm13-research-convergence`（`1f0fc42`，合并提交 `6f98d0c`）；任务文档冲突保留三方历史记录。
- **能力汇总**：统一包含 15 态 Ar I 数据驱动候选、23 态 Ar I–Ar II 参数化/PR #56 P1 LXCat 混合预设、ATM-08—13 验证/观测/可靠性/论文证据脚本、AKD-01—15 数据 intake/OPEN-ADAS/NIFS 研究候选；新增报告 `docs/AKD_16_UNIFIED_RESEARCH_BRANCH_REPORT.zh.md`。
- **验证**：定向 35 passed；Ruff 通过；mypy 506 文件通过；`arspectwin.verify` 后端 43 passed、前端 lint/build 通过；`contract_v2.py` blob 仍为 `7a450905...`。分支仅本地研究分支，未推送/未合并 main，PR #56/#57/#58 未改动。

## 2026-12-24 AKD-15 补充检索与来源缺口整理（无新增文件）

- **检索范围**：NIFS AMDIS/ALADDIN、自交/TOPbase/VAMDC/NORAD、IAEA ALADDIN 线索及 Nahar/Pradhan、Trzhaskovskaya、Arnold、Covington 等文献/数据页。
- **结果**：未发现可直接下载的 Ar II/Ar III 光致电离或 Ar II→Ar I 低电荷 RR/DR/TBR 机器表；NIFS AMDIS 页面免费但脚本化 POST 返回 0 记录（需人工浏览器复核），ALADDIN 仅 Ar 基态电离评估记录；论文线索为 Covington et al. 2009（Ar+ 27.4–60 eV 光致电离）与 Arnold et al. 2015 J. Phys. B 48 175005（Ar+–Ar4+ DR）。
- **整理**：维持 `akd12-5b6c7d8e9f01`（17 类资产/15 导出，8 项无研究来源阻塞/10 项 `source_insufficient`）；更新报告第 15 节补充检索与剩余来源清单；不新增本地文件、不改生产/冻结契约。

## 2026-12-24 AKD-14 继续网络检索：NIFS 光吸收与低电荷复合边界（本地提交）

- **检索结果**：核对 NIFS 原子分子数据库（dbshino.nifs.ac.jp）及 ALADDIN/Photoabsorption 页面：ALADDIN 有 Ar 基态电离评估记录但无低电荷复合表；脚本化 AMDIS EXC/ION/REC 查询未返回记录（需人工浏览器复核）；TOPbase/VAMDC/NORAD 检索未找到可直接下载的 Ar II/Ar III 光致电离/低电荷复合机器表，仅发现 Ar+ 27.4–60 eV 论文线索与 Ar+–Ar4+ DR 论文线索，需作者数据申请。
- **新增本地数据**：下载 NIFS Photoabsorption Database Ar 原子表（NIFS-DATA-109，Sakamoto et al. 2010；Berkowitz 2002）`data/raw/nifs_photoabsorption_ar_20261224.txt`（13,607 bytes，SHA-256 `3fe022e6ecac9b73001d6ef12af7d972aa109691eb8b2e6188507cc70121115b`），新增清单 `data/manifests/nifs_photoabsorption_ar_20261224.yaml`（free public access、需引用，redistribution/commercial `review_required`，raw 仅本地）。
- **收口更新**：重跑 `akd12-5b6c7d8e9f01`：17 类资产、15 个规范化导出；NIFS Table III 197 点总光吸收截面（15.937–100000 eV）加入为 Ar I 基态光吸收/光致电离部分候选；剩余仍为 8 项无研究来源阻塞 / 10 项 `source_insufficient`（photoionization 类由完全无源变为部分本地候选，但仍缺部分电离通道/状态分辨来源）。全部 `production_admission=false`，未改生产/冻结契约。

## 2026-12-24 AKD-13 网络检索补齐 Ar I 电离与 Ar III 激发（本地提交）

- **网络检索**：核对 OPEN-ADAS `/element/ar` 氩目录（624 条）及 ADF04/07/09/11 说明页；低电荷 Ar0+/Ar1+/Ar2+ 仅有 ADF04/ADF07/ADF15（Ar 另有 ADF11），无低电荷 ADF08/ADF09/ADF38/ADF39/ADF48，确认低电荷复合与光致电离在 OPEN-ADAS 无公开条目。
- **新增本地下载与登记（个人科研授权，仅本地）**：`dere07_ar.dat`（ADF07 Ar 全阶段电离 18 反应，0.863–86260 eV，ISEL1 Ar0→Ar1 IP 127113.0 cm⁻¹）、`ca09_ar.dat`（ADF07 CADW 18 反应，0.172–279200 eV，ISEL1 IP 127109.8 cm⁻¹）、`ssh42_cs_ic_ar2.dat`（ADF04 Ar III 激发，993 能级/492149 跃迁，14 温度点 ≈0.078–1551 eV）；OPEN-ADAS 清单/记录更新为 8 文件合计 84,837,358 bytes，原始与派生数值不入库、不再分发、`production_admission=false`。
- **收口结果**：AKD-12 脚本重跑 run `akd12-4a5b6c7d8e9f`，16 类资产、14 个规范化候选导出（ssh42 ar2 跃迁 gzip）；18 项缺口重分类为 8 项 `remaining_research_blocker=none`（新增 Ar I 基态电离、Ar III 激发）与 10 项 `source_insufficient`（Ar II→Ar III 状态分辨末态、Ar II→Ar I DR/RR/TBR、Ar I 逐级电离、Ar III RR/DR/TBR、Ar I/Ar II 光致电离等）；Ruff/教材检查通过，测试更新为 11 passed。

## 2026-12-24 AKD-12 本地研究数据全量纳入与来源缺口收口（本地提交）

- **纳入与授权**：新增 `scripts/run_akd12_local_data_intake_closure.py`，run `akd12-87a22437f3c0`；13 类本地资产纳入研究级 intake（NIST Ar I/II/III、LXCat Puech/NGFSRDW/4s mixing、OPEN-ADAS 5 文件、FAC/pfac、Ar I 15 态候选），本地源文件/清单哈希核验通过；跟踪索引 `docs/AKD_LOCAL_DATA_INTAKE_INDEX.json` 仅含元数据/授权/哈希，OPEN-ADAS 规范化数值导出（cllike 40 能级/780 跃迁、ssh42 531 能级/140715 跃迁、ADF07 3 反应/72 点、ADF11 SCD/ACD 各 22464 行）仅本地 `outputs/.../akd12-87a22437f3c0/`，不入库、不再分发。
- **缺口重分类**：18 项缺口优先级中 6 项已有本地研究数据候选且 `remaining_research_blocker=none`（Ar II 激发/退激发及验证项、Ar I 54 通道 ground/stepwise/mixing）；剩余 12 项均为 `source_insufficient`（其中 Ar II→Ar III 电离、Ar II→Ar I DR/RR、Ar III 激发为部分本地数据已加入但缺状态分辨/碰撞来源；其余为 Ar I 电离、Ar III 复合、Ar II→Ar I TBR、光致电离等完全缺源）。
- **边界与验证**：所有资产 `production_admission=false`；NIST 分发/商用 `review_required`；LXCat/OPEN-ADAS 不许可再分发或商用，OPEN-ADAS 为负责人个人科研授权、无书面再分发许可；FAC/pfac 为独立 GPL 理论候选；未改生产物理/求解器/门禁/冻结契约，无 E4–E6；`pytest tests/test_akd01_07_atomic_data_closure.py -q` → 10 passed，Ruff/教材检查通过。

## 2026-12-24 AKD-10/11 OPEN-ADAS 研究级格式适配与 ADF07 核对（本地提交）

- **AKD-10 格式适配**：新增 `scripts/akd_open_adas_research.py`、`scripts/run_akd10_open_adas_format_audit.py`；run `akd10-cea3225b6552`。ADF04 `cllike` 40 项/780 跃迁/8 温度点（含 780 Bethe 限）与 NIST 项组 40/40 匹配（质心中位差 0.0086 eV、最大 0.0887 eV，不能拆 J）；`ssh42` 531 态/140715 跃迁/14 温度点，但配置缺母项标记导致 137 行重复身份，严格唯一身份仅 108 个双侧唯一候选、2/531@0.05 eV、16/531@0.2 eV，映射未唯一；ADF11 SCD/ACD 各 18 块×48×26 log10 有效系数表有限，保持不拆逐态、不重复计数。
- **AKD-11 ADF07 核对**：新增 `scripts/run_akd11_adf07_reaction_audit.py`；run `akd11-716d5532dd16`。`szd97_ar_ar1.dat` 3 条反应全部 Ar II→Ar III（非 Ar I→Ar II），24 点温度 0.6–4000 eV，阈值 27.6368/11.2719/9.9439 eV；源注释标出 3 个初态 metastable code（3p5 2P、3p4 3d 4D、3p4 3d 4F）与未分辨 Ar III 末态 `*`；未做模型端点映射/生产准入。
- **审查与边界**：固定提交 `8c488d3` 独立只读审查 Critical 0、Required 1（AKD-09 六项 todo/接手建议）已补齐并推送 `b0f483c`；本轮仍研究隔离、无生产物理/求解器/门禁/冻结契约改动，E1/E2，无 E4–E6。
- **验证**：`pytest tests/test_akd01_07_atomic_data_closure.py -q` → 9 passed；Ruff、教材检查通过；本地原始 OPEN-ADAS 文件仍仅 `data/raw/open_adas/` 不入库。

## 2026-12-24 AKD-09 OPEN-ADAS 个人科研本地下载登记（本地提交）

- **授权**：负责人明确授权“执行，先下载，按个人科研条款使用”；本记录仅登记负责人授权下的本地个人科研使用，不等同于 OPEN-ADAS 再分发/商用许可，不重复发送既有申请。
- **本地文件**：已下载至已忽略目录 `data/raw/open_adas/`：`cllike_dcg07_ar1.dat`（ADF04，74,351 B）、`ssh42_cs_ic_ar1.dat`（ADF04，18,750,626 B）、`szd97_ar_ar1.dat`（ADF07，5,199 B）、`scd89_ar.dat`（ADF11 SCD，232,661 B）、`acd89_ar.dat`（ADF11 ACD，232,661 B），合计 19,295,498 B；原始文件不入库、不上传、不再分发。
- **登记与解析**：清单 `data/manifests/open_adas_personal_research_20261224.yaml`、记录 `docs/AKD_OPEN_ADAS_PERSONAL_USE_RECORD.json`（来源 URL、SHA-256、授权范围、限制）；现有 `parse_adf07` 解析 ADF07 得 3 条 Ar II→Ar III 反应；ADF04 高级/母项表头与 ADF11 resolved/metastable 格式解析器暂不支持，人工科学审查与态映射待办。
- **边界**：`tracked_in_release=false`、`production_admission=false`；未改生产物理/求解器/门禁/冻结契约；E1/E2 本地获取与格式/来源审计，无 E4–E6。
- **复现与测试**：新增 `scripts/run_akd09_open_adas_record.py`；`pytest tests/test_akd01_07_atomic_data_closure.py` 7 passed。

## 2026-12-24 AKD-08 关键数据整理（Ar III NIST 结构/诊断线、缺口优先级，本地提交）

- **Ar III NIST 本地导出**：公开 NIST ASD 查询获取 `data/raw/nist_asd_ArIII_vacuum_20261224.tsv`（509 行，SHA-256 `1adad9f0d8f827315835a8da8915e14c4c48de42ecaf6ebed7f5bae2cd8333a6`），登记本地清单 `data/manifests/ar_iii_nist_asd_5.12_full_vacuum_20261224.yaml`（`machine_parsed_pending_human_review`、原始文件仅本地不入库、再分发/商用待审查）；严格 `AtomicSnapshot` 解析因重复跃迁 ID 拒绝，仅人工行解析整理，未建生产快照。
- **关键数据包**：run `akd08-d6e7f8a9b0c1`，`outputs/akd01-akd07/runs/akd08-d6e7f8a9b0c1/`：`akd_ar_iii_nist_key_lines.csv` 105 行 300–950 nm 谱线记录（103 个唯一跃迁组，36 行带 A，4 行多极分量重复组已标记）、`akd_ar_iii_boundary_states.csv` 62 态（含 3s2 3p4 基组态）、`akd_ar_i_key_lines.csv` 29 条、`akd_ar_ii_nist_key_lines.csv` 120 条候选线、`akd_key_gap_priorities.csv` 18 项 P0/P1、`akd_key_data_index.json`（跟踪副本 `docs/AKD_KEY_DATA_INDEX.json`）。
- **边界**：上述均为 E2 结构/谱线整理、E3 模型引用；Ar III 碰撞/复合动力学仍缺，无 E4–E6；未改生产代码/门禁/冻结契约。新增脚本 `scripts/run_akd08_key_data_curation.py`，测试增加关键索引断言。

## 2026-12-24 AKD 补充：FAC pfac 速率积分与 Ar II 波长约定复核（同分支本地提交）

- **FAC pfac 有效碰撞强度/速率**：WSL 独立环境构建 pfac；Ar II 小/大配置MaxwellRate 表（cs 积分/rate 列）114 跃迁×8 Te（912 行）全部有限非负，电离表 10×8（80 行）全部有限非负；按唯一 (configuration, 2J, FAC parent tail) 态键匹配：59/116 能级共同唯一态 39（重复键 9+13），能差中位 0.076 eV/最大 0.747 eV；NIST 唯一目标 3/20@0.05 eV、6/20@0.2 eV（6 重复目标）；pfac 114 条中 74 条跃迁/592 点唯一匹配（40 跳过），rate 列相对差中位 24.21%/最大约 1303%，cs 积分列中位 19.39%/最大约 1556.5%（cs 非 Υ）；配置尚未收敛。FAC 速率列单位待核验、独立加密能量积分/详细平衡未完成，仅未验证理论候选。
- **Ar II 可见线约定**：NIST Ar II 真空波长经标准空气转换后与模型 476.487/480.602/487.986 nm 差 ≤0.0006 nm，确认约 0.13 nm 偏移为模型值空气波长但标记真空的约定问题；研究审计 run `akd06-53a5772210c1`，未改冻结生产快照。
- **更新权威运行**：缺口/来源审计 `akd0103-f6a7b8c9d0e1`；数据驱动验证包 `akd0407-b8c9d0e1f2a3`（含更新后的 FAC/pfac 摘要、修正分类与 Ar II 波长审计副本）；新增脚本 `scripts/run_akd06_ar_ii_wavelength_audit.py`、`scripts/fac_inputs/akd04_pfac_*.py`、`scripts/run_akd04_fac_summary.py` 更新；测试补充 pfac 解析测试。
- **独立审查 R1–R6 及复审残项修复**：条件数改为同 29 条非逃逸线（基线 628.2）；缺口矩阵修正 Ar II/地面电离分类、capability 前缀与合成 Ar II 跃迁标注；准入草稿改为 schema-only 并明确 raw manifest hash 对齐、raw_file_hashes/input_hashes 记录逐文件哈希与 NIST UNKNOWN 阻塞；FAC 采用唯一 config+2J+tail 态键匹配与 FAC 列语义、NIST J/宇称/唯一目标检查；artifact_verification 在 summary 最终化后计算 23 文件哈希全部一致；plan/todo 权威 run 与 manifest 脚本/命令同步；测试 4 passed。另需按反馈继续处理可选项（更多测试覆盖/清理无用表达式）。
- **校验与边界**：Ruff/mypy/19 守卫/verify/教材与测试见提交记录；生产核心/门禁/冻结契约未改；Ar II/Ar III 验证数据与 E4–E6 仍阻塞。

## 2026-12-24 AKD-01—AKD-07 原子动力学数据闭环专项（分支 codex/akd01-akd07-atomic-data-closure，本地提交）

- **数据与契约**：基于 `main@5ee3493` 新建分支；完成 252 行逐过程缺口矩阵、26 行态映射、25 类过程覆盖、7 条源冲突、10 类全球来源目录与许可/审查记录（最终 run `akd0103-f6a7b8c9d0e1`）。核对本地 54 对公开 Ar I 通道（Puech 14 ground + NGFSRDW 34 stepwise + 6 mixing，文件 SHA 通过；禁止再分发/商用、NGFSRDW unreviewed、人工审查未授予）——可作为本地研究 EEDF/Maxwellian 候选，生产准入仍阻塞。
- **数据驱动候选模型**：新增 `AtomicKineticDataset` 研究数据集（15 态、31 跃迁含 2 条共振逃逸、108 条过程、origin=external、admission 草稿 awaiting、未生产准入），SHA-256 `d9a76b9c3aab777eb15b8ecf84a55ea65347a67c2f362bac07773f6668ef26ca`（schema-only 准入草稿、load_admitted_compatible=false、SourceRecord raw hash 与 manifest 一致、逐文件哈希在 wrapper/input_hashes、未生产准入）；用现有 `assemble_rate_matrix/solve_population` 求解，8 个 Te 点相对现有 M2 公共 15 态引擎最大布居差 4.80e-15、最大线辐射率差 4.69e-15。
- **模型对照与验证**（最终 run `akd0407-b8c9d0e1f2a3`，1.7 s）：与原 23 态参数化基线共同 Ar I 线比中位随 Te 0.116–1.905，原基线 Ar II 分数 1.6e-5–0.925（合成假设）；局部 Jacobian 同 29 条非逃逸线条件数 119.7 vs 628.2（两侧谱线集合一致、均秩 2）；Druyvesteyn vs Maxwellian 线辐射率中位比 0.00262；1 ms 瞬态相对稳态差 9.16e-13；128 像素合成 WLS 反演 Te 误差 6.6%、ne 误差 43.3%（ne 未达 25%）。全部指定产物（gap matrix/source catalog/state mapping/process coverage/data quality/source conflicts/model applicability/benchmark_results/reproducible manifest）位于权威 run 目录。
- **FAC 独立计算**：在 WSL2 独立环境编译 FAC 1.1.5（GPL-3.0，未链接核心），完成 Ar II 配置 A/B 结构/跃迁/激发 + Ar II→Ar III 电离初始计算；59/116 能级，按唯一 config+2J+tail 匹配 39 共同态能差中位 0.0764 eV/最大 0.7475 eV（重复键 22，索引配对仅非物理参照）；NIST 唯一目标 3/20（0.05 eV）、6/20（0.2 eV），6 重复目标不计；用户网格激发/电离表值非负；近阈共振缺失、辅助拟合行含负系数、FAC 速率单位/独立能量积分/详细平衡/完整态映射未完成，仅作未验证理论候选。
- **文献/作者请求**：核查 Chung 2021（Atoms 9,100）、McElroy 2024（JQSRT 325,109080，CC BY 4.0）、Tayal & Henry 1996（J. Phys. B 29,3443）元数据；自动生成 4 封作者/LXCat 草稿（未发送、无编造邮箱）；OPEN-ADAS 已有申请不重复。
- **校验**：AKD 测试 4 passed；Ruff 全库/定向通过；mypy 506 文件通过；19 项架构守卫 failed:0；`arspectwin.verify` 通过；教材检查 PASSED；未修改生产求解器/速率/门禁/冻结契约（`contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160`）；E2/E3，无 E4–E6。
- **未闭环**：Ar II 已验证电子碰撞激发/电离/复合数据缺（OPEN-ADAS 待许可、作者数据待请求、IAEA/NIFS 定向检索待办）；Ar III 边界缺失；无合法实验 OES 数据；生产准入/层 D/`m2_eedf`/`EXP-AR-v1.0.0` 阻塞未解除；FAC 后续 pfac 速率积分/详细平衡/唯一态映射待办。接续建议：任务与起始提交｜分支 `codex/akd01-akd07-atomic-data-closure` 最新提交｜智能体或平台｜续作研究实施/独立审查（平台核实模型 ID）｜工作模式与推理档｜可写研究实施或只读审查、`high`｜选择理由｜继续获取 Ar II 数据或审查本轮结果｜交付与验收｜实际数据/计算、测试、报告与固定提交独立只读审查。
## 2026-12-23 P1 生产接入（新 P1 混合预设）与 P2 准备（分支 codex/ar-cr-standard-data-audit，本地提交，未推送）

负责人确认 P0 的 8 态映射与三条可见线配对，并批准 P1 候选（`zero_onset` 主政策、`keep_first` 重复行选择）进入生产模型；同步授权启动独立只读审查与 P2 许可/注册准备。按“新增版本、保留旧基线”实现：**旧 `atm01_ar_coupled_23state` / 2.0.0 基线保持不变，未修改旧默认值/门禁/冻结契约（blob 仍 `7a450905fba892d1a7f920458a69256384c46160`），未下载/导入新受限数据；全部保持 E3，层 D 仍 `BLOCKED`，工作台 `production_model_release` 仍 `not_released`、`real_kinetics_data_admitted` 仍 `False`。**

- **核心模型**：`src/arspectwin/simulate/ar_coupled_theory.py` 新增 `ATM01_P1_PRESET_ID="atm01_ar_coupled_23state_lxcat_p1"`、`ATM01_P1_MODEL_VERSION="atm01-aligned-assumptions/3.0.0"`、`ATM01_P1_EVIDENCE_LABEL`、`P1LxcatSourceUnavailableError`、`build_aligned_atm01_dataset_p1`；`build_atm01_dataset`/`build_atm01_experiment_spec` 增加 `ar_i_rate_source`（默认仍 `"synthetic"`）。P1 预设通过既有 `M2PublicSourceRepository` 读取本地 Puech/NGFSRDW v0.2.0，在 `_TE_GRID` 上计算 54 对（108 条激发/退激发）速率与详细平衡逆过程，其余 44 条过程保持合成；新增 3 条 `restricted` LXCat 来源记录；数据集 `origin="synthetic"` 作为混合/未 external-admitted 标记，snapshot_id 为 `atm01-ar-coupled-23state-aligned-v3-lxcat-p1`；本地文件缺失抛 `P1LxcatSourceUnavailableError`，速率缓存按 `(project_root, onset_policy)`。
- **工作台与前端**：`backend/coupled_cr_workbench.py` 新增 `CoupledCRPreset`（第三值）、状态能力项/选项与可用性检查（仅本地源存在时列出），`_build_spec` 路由 P1 并在缺源时抛 `SimulatorUnavailableError`（API 409），`simulate`/`scan`/`sensitivity` 响应接受新预设，归档 manifest capability_id 保留新预设；`frontend/src/workspaces/virtual-experiments/CoupledCRWorkbench.tsx` 仅当本地可用时显示新选项；`frontend/src/api/generated/api.generated.ts` 由 `python -m scripts.generate_openapi_types` 重新生成。
- **测试与门禁**：新增 `tests/test_p1_production_preset.py`（默认基线不变、P1 缺失源错误、108 过程替换/来源/许可/详细平衡、工作台状态与稳态请求、P1/旧预设布居差异）。检查：Ruff 全过；`mypy src backend` 506 文件通过；`scripts.generate_openapi_types --check` 通过；`docs/textbook/verify_textbook.py` PASSED；`pytest tests/test_p1_production_preset.py tests/test_p1_ar_i_lxcat_rates.py tests/test_p0_ar_ii_mapping.py tests/test_atm01_ar_coupled_theory.py tests/test_atm02r_fusion.py tests/test_v013a_coupled_cr_workbench.py -q` **23 passed, 1 warning**（既有 Starlette 告警）；`tests/test_v011a_coupled_cr_engine.py` 12 passed（此前单项）；前端 `npm run lint` 0/0、`npm run test` 23 passed、`npm run build` 通过；`ar_coupled_theory.py` 保持原 CRLF 行尾。
- **文档与 P2 准备**：发布 [P1 独立只读审查交接](docs/P1_INDEPENDENT_REVIEW_HANDOFF.zh.md)（固定提交、范围、重点清单、命令、边界）；新增 [P2 数据接入准备](docs/P2_DATA_ACCESS_PREPARATION_20261223.zh.md)（OPEN-ADAS 跟进、2024 作者催询、NIFS 注册说明、LXCat 政策、P2 接收门禁；所有草稿含占位符，未发送、未注册、未下载）；P1 报告新增 §9 生产接入记录；V010F2 审计更新指针；本轮无原始或受限派生产品入库。
- **待独立审查/负责人动作**：对上述本地提交做全新只读独立审查（重点核对旧基线不变、P1 速率与 `dcaa2e5` 候选表一致、来源/许可与缺失源错误路径、混合 origin 标签解释、工作台/前端接线与测试）；独立审查通过后再由负责人决定推送/合并。P2 需负责人亲自完成并归档 OPEN-ADAS 书面许可回执、补记 2024 论文题名/DOI/作者回执、注册 NIFS 并确认使用条款；未回执前不下载受限数据。

## 2026-12-23 P1：Ar I LXCat（Puech / NGFSRDW v0.2.0）审查与候选速率（分支 codex/ar-cr-standard-data-audit，本地提交，未推送）

负责人已确认 P0 的 8 态映射与三条可见线配对并批准 P1。P1 完成本地 Puech/NGFSRDW 数据核验、Ar I 15 态拓扑映射、候选 Maxwellian 速率、阈值/重复冲突审查与 23 态内存稳态反事实；**未修改 `src/`、`backend/`、生产模型/速率/默认假设/容差/门禁/冻结契约（blob 仍 `7a450905fba892d1a7f920458a69256384c46160`），未下载/导入受限数据，全部保持 E3，层 D 仍 `BLOCKED`。**

- **来源与权限**：Puech 清单/原始 SHA 通过（42 过程 = 弹性 1 + 激发 40 + 电离 1；14 条基态→4s/4p 映射；26 条激发在 15 态之外；阈值-NIST 能隙最大差 0.001144 eV）；NGFSRDW v0.2.0 逐级 4 文件/混合 3 文件 SHA 与过程数通过（39 映射、34 支持、5 缺阈值起始区间，另 `1s3→2p9` 未导出共 6 缺口；混合 6 对全支持；`1s3→1s2` 5 eV 重复 6.340000e-20 vs 6.344250e-20 m²，`keep_first` 主/`keep_last` 敏感性最大率差 2.51e-5）。两源许可仍 `redistribution_allowed=false`、`commercial_use_allowed=false`；NGFSRDW `review_status=unreviewed`、`human_review_granted=false`、`threshold_model_physically_validated=false`。
- **覆盖与速率对比**：对齐 23 态 Ar I 拓扑 54 对（14 基态 + 34 逐级 + 6 混合、108 条激发/退激发）全部由候选匹配；40 对物理逐级库存仍缺 6 对，不置零。Te=2 eV 候选/旧合成激发速率比：基态→4s 0.141–1.188（中位 0.542），基态→4p 0.102–0.395（中位 0.180），逐级 0.541–362.5（中位 34.4），4s 混合 2.58–1126（中位 247.9）；1.0–4.5 eV 全范围见报告。Puech 基态总电离 `lxcat-cb3f2db771db9778`（阈值 15.8 eV vs NIST 15.7596119 eV，58 点 15–200 eV）Te=2 eV 为 9.299e-18 m³/s，是旧合成基态分支和的 84.45 倍（1–4.5 eV 75.6–100.0 倍），但无 Ar II g1/g2 末态拆分，未替换。
- **23 态内存反事实**：仅替换 108 条 Ar I 激发/退激发（电离/TBR/RR/DR、Ar II 保留原合成值），Te=2 eV/ne=1e17/总氩 1e18 下 Ar I/Ar II 分数 0.93018/0.06982→0.96200/0.03800（zero_onset）与 0.96204/0.03796（clipped_table）；ArI 4s1/4s3 布居降至约 0.51%/0.13%，4p 各态约 7.3%–34.5%；31 条 Ar I 线辐亮度候选/基线 0.0732–0.5599（中位 0.1548）；两阈值政策线辐亮度最大相对差 12.75%（中位 0.74%）；zero/clipped 稳态残差分别 1.47e-18/1.81e-23，元素守恒误差 0/1.28e-16。反事实不是物理预测。
- **产物与门禁**：新增 `docs/P1_AR_I_LXCAT_REVIEW_REPORT.zh.md`、`scripts/audit_p1_ar_i_lxcat_rates.py`、`tests/test_p1_ar_i_lxcat_rates.py`，更新 P0 报告批准记录、V010F2 指针与三份任务记录；本地证据 `reports/p1-ar-i-lxcat-rates-20261223/`（8 个 JSON/CSV，不入库）。Ruff 通过；`pytest tests/test_p1_ar_i_lxcat_rates.py tests/test_p0_ar_ii_mapping.py tests/test_atm01_ar_coupled_theory.py -q` 12 passed（1 个既有 Starlette 告警）；`docs/textbook/verify_textbook.py` PASSED；冻结契约 blob 不变。
- **待负责人决定**：确认 P1 候选速率是否/在何范围采用（建议 `zero_onset` 主、`clipped_table` 敏感性、`keep_first` 重复行选择），并要求独立科学审查；确认 6 条逐级缺口、Puech 总电离末态、4s/4p 电子淬灭与 4p 混合的处理（继续阻塞或带影响预算）；批准后进入 P2（Ar II OPEN-ADAS/NIFS/2024 作者数据）并评估 BSR/IST-Lisbon/Biagi 交叉核对。

## 2026-12-23 P0：NIST Ar II 结构映射与影响评估（分支 codex/ar-cr-standard-data-audit，本地提交，未推送）

负责人批准 P0 后，完成本地 NIST ASD 5.12 Ar II 导出核验、8 态唯一映射、辐射分支/谱线映射、同公式 Ar II 碰撞阈值影响与内存稳态反事实评估。**未修改 `src/`、`backend/`、生产模型/速率/默认假设/容差/门禁/冻结契约（blob 仍 `7a450905fba892d1a7f920458a69256384c46160`），未导入受限数据，全部保持 E3，层 D 仍 `BLOCKED`。**

- **数据核验与映射**：NIST Ar II 清单/原始 TSV 摘要通过（83 能级、307 完整跃迁、2858 覆盖行；原始 SHA-256 `2c751c0e...e38c`）；8 个目标态按精确 `configuration+term+J` 唯一匹配（无能量最近回退）：`ArII:4s1` 由旧 13.480 eV 修正为 `3s2.3p4.(3P).4s 4P 5/2` 16.643854 eV（g=6），`4s2`=2P1/2 17.265834 eV（g=2），`4s3`=2P3/2 17.140027 eV（g=4），`4p1`=2P*3/2 19.867157 eV（g=4），`4p2`=4P*5/2 19.222902 eV（g=6），`4p3`=2D*5/2 19.680049 eV（g=6）。
- **谱线与辐射影响**：三条设计空气线 NIST 真空/空气/边为 476.61968 nm（476.486443 nm）`4p1→4s2` A=6.4e7；480.73635 nm（480.602022 nm）`4p2→4s1` A=7.8e7；488.12263 nm（487.986343 nm）`4p3→4s3` A=8.23e7，与设计空气波长差 <0.001 nm。旧模型 `4p1→4s1`（476.487）`4p2→4s2`（480.602）配对/线身份错误，`4p2→4s2` 在本地 NIST 无完整跃迁，`4s1→g1` 无 NIST 表列衰减（旧合成 A=1e8 对应错态）；`4s2/4s3` NIST 总 A=2.85e9/2.75e9 s⁻¹（寿命 0.351/0.364 ns）；`4p1/4p2/4p3` 分支 8/6/9 条，外部支路份额 4.10%/42.58%/18.71%。
- **阈值与稳态反事实**：保持旧参数化 Ar II 碰撞公式/索引配对，仅按 NIST 能级/简并度重建 20 条 Ar II 激发/退激发：`g1/g2→4s1` 阈值升至 16.646–16.644 eV、Te=2 eV 速率比 0.2056（1–4.5 eV 范围 0.0423–0.4951），`g→4s2/4s3` 约 0.731/0.787，`4s2→4p2` 约 1.365；g2 能量仅 +6.8e-7 eV，基态电离阈值因子变化 <1e-6。内存候选（12 条 NIST 8 态内部 Ar II 跃迁 + 31 条 Ar I，43 跃迁）在 Te=2 eV、ne=1e17、总氩 1e18 下 Ar II 分数 0.0698156→0.0698292，但 4s1 累积至 1.46e13（5.7e4 倍，因无表列衰减/亚稳态损失）、4p1 至 7.75e6（3.7e4 倍）、4s2/4s3 降至 3%、4p2/4p3 降至 4.6%/3.1%；设计线辐亮度候选/基线 2.38e4/0.0395/0.0301。该反事实说明**不能只替换结构到旧拓扑/公式**，不是物理预测。
- **产物与门禁**：新增 `docs/P0_AR_II_NIST_MAPPING_IMPACT_REPORT.zh.md`、`scripts/audit_p0_ar_ii_nist_mapping.py`、`tests/test_p0_ar_ii_mapping.py`，更新 V010F2 审计指针与三份任务记录；本地证据 `reports/p0-ar-ii-nist-mapping-20261223/`（不入库）。Ruff 通过；`pytest tests/test_atm01_ar_coupled_theory.py tests/test_p0_ar_ii_mapping.py` 10 passed（1 个 Starlette 依赖告警）；`docs/textbook/verify_textbook.py` PASSED；冻结契约 blob 不变。
- **待负责人确认**：确认 8 态规范映射与三条可见线新配对；决定 `4s1 (4P5/2)` 亚稳态寿命/碰撞淬灭/输运损失处理及 4p 外部支路（4p2 42.58% 等）进入显式损失还是扩态；确认后再开展 Ar II 辐射拓扑修订与真实 Ar II 碰撞速率接入（OPEN-ADAS/NIFS/2024 作者数据）。

## 2026-12-23 Ar CR 标准数据全网检索审计（分支 codex/ar-cr-standard-data-audit，本地文档提交，未推送）

基于 `main@5ee3493` 新建分支 `codex/ar-cr-standard-data-audit` 核对 Paper 1 / ATM-01 对齐 23 态 Ar I/Ar II 耦合 CR 模型的数据来源并完成全网/全库检索。本轮仅新增/更新审计与任务文档；未改生产物理、速率、默认假设、容差、门禁或冻结契约（blob 仍 `7a450905fba892d1a7f920458a69256384c46160`），未下载任何受限数据，全部保持 E3，层次 D 仍 `BLOCKED`。

- **模型来源实测**：对齐数据集为 23 态、37 条辐射跃迁、152 条过程（64 激发、64 退激发、10 电离、10 TBR、2 RR、2 DR）。Ar I 15 个能级与 29 条 4p→4s 线的能级/真空波长/A 值锚定本地 NIST ASD 5.12 快照；2 条 4s2/4s4 共振衰减为 NIST A 乘以假设逃逸因子（0.01/0.1）；Ar II 8 个能级与 6 条跃迁是 `atm01-hyp-ar2-structure-v2` 合成代表值；152 条碰撞/复合过程全部是 `ATM01Assumptions` 参数化理论假设（0/152 来自已审查标准速率）。
- **Ar II 身份偏差**：模型 `ArII:4s1 = 13.480 eV` 实际对应 NIST `3s3p6 2S1/2`（13.4798 eV），不是 `3s2 3p4 4s`（NIST 4s 能级约 16.64–17.27 eV）；模型三条可见线使用空气波长 476.487/480.602/487.986 nm 与合成 A 值 1.0e8/9.0e7/8.5e7 s^-1，NIST 本地真空快照为 476.62/480.736/488.123 nm、A=6.4e7/7.8e7/8.23e7 s^-1。任何真实动力学替换需先完成 P0 Ar II 结构映射。
- **检索结论**：OPEN-ADAS 当前 Ar1+ 无 ADF08/ADF09/ADF48（仅 ADF04/ADF07/ADF15，ADF11 为有效系数；Ar4+ 的 ADF09/48 不可借用）；NIFS AMDIS 需注册申请；Chung 2021（Atoms 9(4) 100）229 态中性 Ar I 模型数据向作者索取；新增 Arnold 等 2015（J. Phys. B 48 175005）公开接受稿附录 A：给出 Ar+ 2P°3/2 基态与 2P°1/2 亚稳态两行 DR 拟合系数 `T^(-3/2) sum c_i exp(-E_i/T)`（cm^3 s^-1，T 为 eV，T>1e-2 eV），数据采用 ADF09 格式并拟提交 ADAS；仅覆盖 Ar+ 基态双重态初态，缺 4s/4p 激发初态与逐末态分支。未找到可直接使用的 Ar+ 逐态 RR 公开表或 1–4 eV 低密度 TBR 标准数据。
- **文档与门禁**：新增 `docs/V010F2_AR_CR_STANDARD_DATA_AUDIT_20261223.zh.md`（来源核对、覆盖矩阵、P0–P4 替换顺序、验收与负责人决策）；同步修订 `docs/V010F1_LOW_CHARGE_RECOMBINATION_GAP.zh.md`（DR 状态增补）、`docs/V010F1_TARGET_NETWORK_MATRIX.zh.md`（DR 行由 miss 调整为 await 部分来源）、`docs/V010F_AR_CR_SCIENCE_PLAN.zh.md`（配套链接）。`docs/textbook/verify_textbook.py` PASSED（23 core、0 broken links）；未运行业务代码/物理测试（本轮无代码改动）。
- **待负责人决定**：批准 P0 用本地 NIST Ar II 快照替换合成结构；补记 OPEN-ADAS 许可申请回执与 2024 Ar II 论文完整题名/DOI/作者数据回执；决定 NIFS 注册；决定是否联系 Arnold 2015 作者/ADAS 获取 ADF09 原表与逐末态分支；对缺失的 Ar I 4s/4p 电离、Ar II 激发初态 DR、RR 与目标域 TBR 决定“继续阻塞”或带定量影响预算的近似。
## 2026-12-23 ATM-13 Paper 1 研究收敛、证据重放与最终收尾（分支 codex/atm08-atm13-research-convergence，本地提交）

- **收敛产物**：新增 `scripts/build_atm13_paper_convergence.py`、`scripts/replay_atm08_atm13.py`、`tests/test_atm13_paper_convergence.py`、`docs/ATM_13_PAPER1_CONVERGENCE_REPORT.zh.md`、`docs/ATM_13_CLAIM_REGISTRY.json`；权威运行 `a13d13d13d13`（约 2.0 s）。覆盖研究问题/假设、文献缺口表、物理与统计推导、设计/验证计划、简并/弱方向与失效归因、诊断能力相图、风险–覆盖对照、最优线集建议、Results/Discussion/Limitations、claim registry 与完整重放。
- **图表与绑定**：20 幅候选图（既有 ATM-08—12 共 19 幅 + 新增第 20 幅 `fig13_capability_phase_diagram` 诊断能力相图），选 10 幅主图；20 幅哈希全部校验通过（150 mm v2，SVG/PDF/300dpi PNG）。14 条 claim（C01–C14）绑定对应数据文件、配置、run ID、模型身份 `sha256:f688f76a195ba25e717cb1af068e251f5ca8a9b41de218e25c0038affc9cf3c3` 与重放脚本；修复 M2 激发态布居比范围为 0.0014–0.582。
- **完整重放**：最终 run `d04a66f0a206`（命令 `.venv/Scripts/python.exe -m scripts.replay_atm08_atm13`，225.15 s，`overall_passed=true`）；各阶段新 run：ATM-08 `5e4ecfb2e17c` 22.05 s、ATM-09 `ff9154229f4f` 59.75 s、ATM-10 `ae3fdb6fbc3e` 32.53 s、ATM-11 `2355f32f9304` 101.96 s、ATM-12 `64099eb9d574` 3.55 s、ATM-13 `488a06b5a3fe` 1.38 s；全部 19 个 CSV 逐字节一致、摘要可比字段一致、57 个阶段图稿与综合图内容一致（20 幅 PNG 逐字节一致；PDF/SVG 仅嵌入时间戳与 Matplotlib 随机 SVG ID 不同，归一化后内容逐字节一致）；失败检查点无、未重放原因无。
- **最终检查**：定向测试 ATM-08—13 共 15 passed；适用回归 ATM-03/Paper1 51 passed、M2/推理/温度速率相关 53 passed、ATM 系列 25 passed（含部分重复覆盖）；Ruff 全库通过；mypy 506 源文件无问题；19 项架构守卫 failed: 0；`arspectwin.verify` 通过（后端 43 passed、前端 lint/build、包验证）；教材/数学格式检查 PASSED；冻结 `src/arspectwin/spectra/contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。生产物理/统计/门禁/冻结契约未改；全部 E3（来源核验 E1/E2），无 E4–E6 声明。
- **未闭环/待办**：固定提交的独立只读审查尚未执行（需全新只读会话，无未闭环 Critical/Required 后由负责人决定）；未推送、未合并、未创建 PR；全仓库 466 个测试文件未逐一全跑，已执行所列适用回归与全栈验证；无合法实验 OES 数据，未做 E4–E6。

## 2026-12-23 ATM-12 独立科学基准与公开参考数据核对（分支 codex/atm08-atm13-research-convergence，本地提交）

- **来源核验**：run `a12e12e12e12`（4.2 s）。本地 NIST ASD 5.12 Ar I/Ar II 真空导出、LXCat Puech 与 NGFSRDW/mixing 全部 SHA-256 校验通过；NIST 解析 Ar I 461 行/428 完整跃迁/144 能级，Ar II 2858 行/307 完整跃迁/83 能级；审查状态 machine_parsed_pending_human_review；LXCat 导出均禁止再分发/商用，原始文件仅本地读取。
- **NIST 对照**：对齐 Ar I 15/15 能级（0.02 eV 内）与 31/31 跃迁（29 条 650–950 nm 代理线 + 2 条共振逃逸线，0.05 nm 内）匹配，最大波长差 2.47e-4 nm；Ar II 6/8 能级匹配、2/6 跃迁匹配，3 条可见 Ar II 线相对 NIST 真空线存在 0.1327/0.1344/0.1366 nm 系统偏移（疑似空气/真空约定或标注问题），另 1 条 74.420 vs 74.532 nm 未匹配。
- **单过程速率对照**：Puech 基态激发 Maxwellian 速率 / 对齐参数化速率（42 组）比值 0.0745–1.331、中位 0.184，仅 11.9% 在因子 2 内；NGFSRDW 步进/混合速率（80 组，`zero_onset`）比值 0.372–1126、中位 33.7，0 失败——对齐合成速率与公开理论数据差异大，仍属未验证参数化假设。
- **独立 M2 模型对照**：参考条件运行公开 M2 15 态 `calculate_m2_source`（满秩 15、残差 9.4e-24、条件数 2982）；14 个激发态布居分数 M2/对齐比值约 0.0014–0.582；29 条可见 Ar I 线辐射率比 0.0761–0.359、中位 0.161，对数相关 0.980（相对强弱排序较一致但绝对标度差约 6 倍）。
- **产物/校验**：新增 `scripts/run_atm12_independent_benchmark.py`、`tests/test_atm12_independent_benchmark.py`、`docs/ATM_12_INDEPENDENT_BENCHMARK_REPORT.zh.md`；本地 run 产物 CSV/JSON、4 幅 150 mm v2 图稿（不入库）。定向测试 12 passed（ATM-08—12）、Ruff/教材检查通过；未改生产代码/数据契约/速率；无本地合法实验光谱，未做 E4–E6，未伪造实验数据或文献。

## 2026-12-23 ATM-11 固定资源约束 OES 观测最优设计（分支 codex/atm08-atm13-research-convergence，本地提交）

- **计算**：run `a11d11d11d11`（99.2 s）。基于 29 条 Ar I 代理线 + 3 条模型内 Ar II 候选线（32 通道），在固定总光子预算（2000 counts）与固定曝光（1 s）两类公平约束下比较全波段绝对计数、窗口、Ar I 主/全线、Ar II 候选、归一化比值、多波段联合、多曝光 50/50 与 80/20、时间分辨静态双门代理；Fisher 权重严格使用计数导数 `c_i·S_i` 与含暗计数/读出噪声的方差（修正初版量纲错误）。固定光子下贪心选线 k=2（`ArI:4p10->4s4`+`ArI:4p1->4s1`）D-opt 11.466，高于全 32 线 10.149；k=3 加 `ArI:4p1->4s2` 后饱和 11.472。另对 k=2 与全 32 线各做 150 次泊松+读出噪声重复非线性 WLS（共 300 次）。
- **结果**：固定光子 2000 counts 下全 32 线相对 CRLB std Te 0.273/ne 1.800，top8 ArI 略优 0.251/1.649；归一化比值使绝对 ne 不可辨识（固定光子 ne std 101，固定曝光 17.8）；Ar II 3 线极弱（所需曝光 4.1e6 s，std 0.710/6.422）；多曝光不优于单曝光（D 10.073 vs 10.149），静态时间分辨代理无收益；多波段 650–950+300–650 秩 1。固定曝光 1 s 下全 32 线 std Te 0.048/ne 0.317，top8 0.055/0.362。非线性重复：k=2 收敛 1.000/准确通过 0.240/Te RMSE 0.248/ne RMSE 2.82；全 32 线收敛 1.000/准确通过 0.107/Te RMSE 0.443/ne RMSE 10.77，局部 Fisher 明显低估低光子非线性误差。
- **产物/校验**：新增 `scripts/run_atm11_observation_design.py`、`tests/test_atm11_observation_design.py`、`docs/ATM_11_OBSERVATION_DESIGN_REPORT.zh.md`；本地 `outputs/paper01-atm08-atm13/atm11-runs/a11d11d11d11/`（CSV/JSON、4 幅 150 mm v2 图稿，不入库）。定向测试 9 passed（ATM-08—11）、Ruff/教材检查通过；未改生产配置/公式/门禁/冻结契约。

## 2026-12-23 ATM-10 可辨识性感知可信诊断方法（分支 codex/atm08-atm13-research-convergence，本地提交）

- **计算**：run `a10a10a10a10`（24.4 s）。历史 validation 22×2=44 观测用于阈值设计，历史 blind 26×2=52 观测独立评估；候选组合判据含适用域/边界、多起点一致性、Fisher 秩/条件/相关性、25×25 全局网格 profile/多峰、置信区间与干扰参数（光程/标度、响应倾斜、总氩、电离速率）膨胀；原残差门禁经现有 `fit_line_vector` 保持不可变基线；另对 4 个盲测观测做精确 `profile_wls` 交叉核对。
- **结果**：修正网格 profile 参考基准（以网格最小 χ² 为参考，而非局部真值 χ²）后，设计集固定规则选 `risk≤6`（validation 覆盖 0.341、条件虚假可靠率 0.600、接受中精度通过率 0.400）；盲测评估：原残差门禁 29/52 接受、覆盖 0.558、条件虚假可靠 0.655、准确样本错误拒绝 0.286；候选 15/52 接受、覆盖 0.288、条件虚假可靠 0.667、错误拒绝 0.643——候选未超越基线，但明确报告 risk–coverage/MCSE（候选覆盖 MCSE≈0.063、条件虚假可靠 MCSE≈0.122），未以“拒绝全部”宣称 100% 可靠；候选方法标注为 unreviewed research method。
- **产物/校验**：新增 `scripts/run_atm10_reliability_methods.py`、`tests/test_atm10_reliability_methods.py`、`docs/ATM_10_RELIABILITY_METHODS_REPORT.zh.md`；本地 `outputs/paper01-atm08-atm13/atm10-runs/a10a10a10a10/`（CSV/JSON、4 幅 150 mm v2 图稿，不入库）。测试通过、Ruff/教材检查通过；未改生产门禁/公式/冻结契约。

## 2026-12-23 ATM-09 像素观测统计与反演方法对照（分支 codex/atm08-atm13-research-convergence，本地提交）

- **计算**：run `a09a09a09a09`（42.8 s）。128 像素传递矩阵（总计数与完整正演差 −1.997e-4）、坏点/饱和掩码、仪器身份与噪声可重复审计；明确 oracle/observed/model 三种方差并分别在参考工况记录（96.72/97.64/51.09 counts²）。统一实际读出噪声 2.0 counts：旧 ATM-06 曝光 1.96575 s（按 σ_read=0）修正为 1.96889 s（按 2.0），预期峰值 SNR=50.00、seed101 抽样 SNR=50.84。
- **方法对照**：历史 26 盲测（8 core+9 charge+9 EEDF）×seed101/102 + 4 保留参数区×2 =60 观测 ×6 方法（现有 WLS、对数空间高斯、Poisson MLE、混合读出模型方差、字典引导局部、多起点全局保留）=360 次非线性拟合。盲测精度通过率：log 0.346、Poisson 0.308、WLS/multistart 0.269、字典 0.231、混合读出 0.096；95% 覆盖普遍仅 0.52–0.67；整体 ne RMSE 受模型失配主导很大（1159–2958），错误归因区分优化失败（混合读出 0.50，其余 0.04–0.12）与已收敛失配/偏置；未见区保留测试单独报告。
- **产物/校验**：新增 `scripts/run_atm09_observation_statistics.py`、`tests/test_atm09_observation_statistics.py`、`docs/ATM_09_OBSERVATION_STATISTICS_REPORT.zh.md`；本地 `outputs/paper01-atm08-atm13/atm09-runs/a09a09a09a09/`（CSV/JSON、4 幅 150 mm v2 图稿，不入库）。测试 5 passed（含 ATM-08），Ruff 通过，教材检查 PASSED。未改生产目标函数/门禁/冻结契约。

## 2026-12-23 ATM-08 物理基线重建与原子动力学审查（分支 codex/atm08-atm13-research-convergence，本地提交）

从 `main@5ee3493` 新建分支，按 ATM-08—ATM-13 计划依次推进（研究隔离，不修改生产求解器/公式/默认假设/门禁/冻结契约；全部 E3）。

- **计算**：run `a08c08c08c08`。审查 23 态/37 跃迁/152 过程来源与 Paschen 映射，区分公开 NIST 参考参数、参数化理论假设、数值夹具与缺失机制；扫描 8 Te × 6 压力 × 3 Tg =144 状态并自适应加密 36 状态，共 180 状态；用现有稳态求解器加二分根搜索求自洽准中性候选，得 141 个候选、39 个无根失败（`root_above_ne_search_max`，未降低物理要求）；输出全部可解状态 23 态布居与 37 条理论谱线。
- **产物**：`scripts/atm08_13_common.py`（研究公共 helper：历史真值、线向量、128 像素线性传递矩阵、方差三分离、v2 图稿保存）、`scripts/run_atm08_physics_baseline.py`、`tests/test_atm08_physics_baseline.py`、`docs/ATM_08_PHYSICS_BASELINE_REPORT.zh.md`；本地 `outputs/paper01-atm08-atm13/atm08-runs/a08c08c08c08/`（CSV/JSON 与 3 幅 150 mm SVG/PDF/PNG 图稿，不入库）。
- **校验**：ATM-08 测试 3 passed；Ruff 通过；`verify_textbook.py` PASSED；无生产代码/冻结契约改动。

## 2026-12-23 Paper 1 检查点补算（分支 codex/p1-checkpoint-closure，待合并）

基于 `main@cb6ea3b` 新建分支 `codex/p1-checkpoint-closure` 补算三项原显式检查点，未改生产物理/门禁/冻结契约（blob 仍 `7a450905fba892d1a7f920458a69256384c46160`），全部保持 E3。

- **ATM-04（run `a4b5c6d7e8f9`）**：直接读取历史 `instrument_observations.npz` 的真实 128 像素 `sampled_counts_seed101`，对全部 26 盲测（17 aligned + 9 公开 EEDF）运行 3 个独立起点×160 预算的 `solve_coupled_cr_inversion`（按观测 χ² 选优，保留 78 候选），`full_pixel_recompute_completed: true`。结果：收敛 17/26、参数精度通过 4/26、可靠性接受 7/26；同模型核心 5/8（62.5%，仍低于 90% 目标）、速率敏感 5/9（接受 5、精度 1）、公开 EEDF 7/9 收敛但可靠接受 0/9。29 线代理 170 行除 `elapsed_s` 外与旧 run 完全一致；历史 `seed102` 像素实现未纳入补算。
- **ATM-05（run `a5b6c7d8e9f0`）**：新增 81×81 局部加密网格（Te 1.5–2.7 eV、ne 1e16–3e17 m^-3，格面积 4.23e-4 log²），1σ 阈值网格点由 1 增至 16、网格/椭圆面积比由 8.43 降至 2.11；95% 阈值点由 1 增至 38、面积比由 2.19 降至 1.31；无边界截断点。全局 17×17 与 profile 等旧 CSV 与旧 run 逐字节一致。
- **ATM-06（run `a6c1d2e3f4b5`）**：像素级反演改为 4 个确定性起点×100 独立预算（80 候选 CSV，按观测 χ² 选优），20 点中收敛 14（原 3）、可靠接受 8（原 1）、精度通过 7（原 2）；6 例预算耗尽全部被正确拒诊；8 例可靠接受中 4 例参数超容差（如 ne +212% 仍判 reliable）。分辨率–采样–SNR 与扰动 CSV 与旧 run 逐字节一致。
- **图稿与报告**：同一绘图输入按新 run IDs 重新生成图稿 run `f9a0b1c2d3e4`，15 幅 PNG 与 `f8e9f0a1b2c3` 逐字节一致（均 150.0 mm、Times New Roman、无 STIX）；研究报告 `docs/PAPER01_ATM03R_ATM07_RESEARCH_REPORT.zh.md` 已更新检查点结果、局限性、八问与权威 run IDs；`replay_paper01_evidence.py` 默认传 ATM-04 `--pixel-cases 26` 与 ATM-05 `--refined-points 81`；测试扩展至 12 项（`test_p1_*` + 里程碑共 51 passed）。
- **门禁与提交**：Ruff、mypy src backend（506 文件未变）、定向 pytest 51 passed、19 项架构守卫 failed: 0（自动报告已恢复）、教材与自建 GFM 公式检查通过；本地提交后生成绑定提交 SHA 的证据索引 run `b4c5d6e7f8a9`。未推送/未合并，待负责人授权。

## 2026-12-23 Paper 1 独立审查 C1/R1–R11 修复（已合并至 main@ecf1507）

针对独立只读审查（结论 Do Not Merge as-is）的 C1 与 R1–R11 完成代码修复并重算受影响产物，未修改生产物理、默认假设、数值容差、可靠性门禁与冻结契约。最终采用本地 run：ATM-03R `f1e2d3c4b5a6`、ATM-04 `b7c8d9e0f1a2`、ATM-05 `a1b2c3d4e5f6`（沿用未受代码缺陷影响计算，报告补充口径）、ATM-06 `a6b7c8d9e0f1`、ATM-07 `f2e3d4c5b6a7`、图稿 `f8e9f0a1b2c3`（15 幅）；修复提交后生成权威证据索引 run `b2c3d4e5f6a7`（绑定修复提交 `c256840`）。状态：PR #54 已合并至 `main@ecf1507`（merge commit，CI run `51264991918` 全绿），本地与远端 `main` 已同步，远端工作分支已自动删除。

- **ATM-03R（R5/R6/R7/R8）**：`validate_dataset_files` 校验同源 `config_sha256` 引用、外部文件哈希（含 NPZ 与 `sample_index.csv`）、数组轴、无重复 ID 及与 `sample_index.csv` 严格位置一致的 ID 顺序；临时微型数据集真实负例（缺文件、改值哈希、错轴、错配置引用、改 sample_index）全部通过，`observation_and_spectra_hashes_verified: true`。新协议独立版本 `atm03r-split-v0.2.1`（60/20/64，0 跨组，48 例公开 EEDF 盲测保留），显式噪声实现映射写入 CSV 并实测 `same_sample_seeds_kept_together: true`。准中性改为逐行精确 `(ionization_scale, tbr_mode, tbr_scale)` 数据集重算，`independent_tbr-0000` 修正为 `2.7276e15 m^-3`（72 失配/24 超库存/0 自洽不变）。
- **公共泄漏与序列化（R03/R04/R8）**：`fit_line_vector` 入口断言真实 observation provenance 无泄漏，内部 `audited_forward` 对每次前向调用检查键集合（仅 Te/ne）并做真值隔离断言；返回 `identifiability_evaluation_point` / `evaluation_point_origin` / `fit_status`；CSV 中 dict/list 用合法 JSON 序列化（`json.loads` 单测通过）。
- **ATM-04（R2/R3/R4 部分闭环）**：分类结局与 `model_regime` 正交分离，单列 `parameter_accuracy_pass_count` 与 `converged_accurate_count`（精度判据 Te≤5%、ne≤10% 且局部满秩），加入观测阈值判定的 `low_signal`。逐起点独立 160 预算多起点（4 起点独立运行、按观测 χ² 选优、保留候选 CSV）与共享预算 640 bundle 对照分开；分阶段标签与实际预算一致。全部观测改为 1% 对数正态含噪，新保留 8 例由 `atm03r-split-v0.2.1` 实际盲测分配产生。历史盲测收敛：基线 18/26 → 逐起点多起点 25/26（参数精度通过 11/26、可靠性接受 14/26）；同模型名义核心 8 例中逐起点 7/8 收敛（87.5%）；协议盲测 8 例逐起点 8/8 收敛（精度 3/8）。真实 128 像素反演完成 2 例点测（1 例收敛但 ne 误差 90%、1 例 160 预算耗尽），26 例全像素多策略重算明确未完成并记为检查点（`full_pixel_recompute_completed: false`）。
- **ATM-06（C1/R1）**：Fisher 改为泊松信号+暗计数+读出方差 `λ_sig + d + r²` 加权、对数参数雅可比，并显式剔除满阱饱和像素（`1e2` 满阱触发 23 像素饱和，CRLB 标准差从 0.163 翻倍到 0.316）。6 档 SNR（5–300）按峰值信噪比方程解真实曝光 t 逐格计算：75 设计格中 70 个像素预算可行对 × 6 = 420 行，380 个无饱和行达到的目标 SNR 最大误差 5.7e-14；40 行在暗受限长曝光下触发饱和被显式记录（144/420 行所需曝光 >0.1 天）。非重叠子波段 `650-950 nm` 与 `300-650 nm` 画完整 5×5 图；22 组曝光/暗/读出/满阱/波长偏移/响应倾斜扰动全部带显式参数列。完成 20 个真实像素级统一栈非线性反演（12 个 Te-ne 网格点 + 8 仪器条件）：17/20 在 60 预算耗尽且全部被正确拒诊，3 例收敛中仅 1 例 reliable 接受。
- **ATM-07（R9）**：10 工况 × 100 = 1000 次带噪真实非线性 WLS 拟合 + 10 次无噪对照（另 8 行 P1 控制表注明来源与组合属性）。E 速率增加激发、逐级激发、混合、电离、辐射复合 `rr_scale`、独立 `tbr_scale` 六个真正单因素扫描，并与复合 `rate_high` 对照。区分联合与条件虚假可靠率、reject/caution/non-accept 定义（精度阈值 Te 10%、ne 25% 写入正文）；补齐均值偏差、delta 法 RMSE、1σ/95% 覆盖（注明有效分母）和各比率的 MCSE。名义工况无噪 ne 偏差 ~0 而带噪均值 +42.43%±10.98%，复合 `rate_high` 无噪 -12.27% 而带噪均值 +29.13%±12.69%（噪声依赖权重与非线性长尾导致）；D 的 Te 偏差负号 -40.0% 明确写入报告。
- **R10/R11 与门禁**：新增 `scripts/replay_paper01_evidence.py` 用全新 UUID run ID 串接五个里程碑并把实际上游 run ID 传给图稿和索引脚本；图稿与索引上游 run ID 参数全部必填，manifest 重放命令只含无固定 run ID 的编排命令，含实测 git commit、`contract_v2.py` blob、脚本 SHA-256、全部 `config.snapshot.json`、失败/被替代清单与 POSIX 路径。15 幅图重做：Times New Roman 数学字体（实测 PDF 嵌入 TimesNewRoman，无 STIX）、Arial 标签、9/8 pt、精确 150.0 mm 宽（去掉 tight bbox）、`viridis`、非负/线性坐标修复及两轮实际 PNG 目视检查。门禁：Ruff 全过、mypy `src backend` 506 文件通过、`test_p1_*`+`test_paper01_milestones` 48 passed、19 项架构守卫 failed: 0（自动报告已恢复）、`arspectwin.verify` 全栈通过、教材/GFM 检查通过。全部保持 E3，未经负责人授权不推送/不合并 PR。
## 2026-12-23 Paper 1 连续科研开发（ATM-03R—ATM-07）

从合规提交 `6f97609` 连续完成五个里程碑并形成本地统一证据根 `outputs/paper01-instrument-aware-identifiability/`（证据索引 run `5678abcd9012`、图稿 run `4567abcd8901`，15 幅 style v2 图）。

- **ATM-03R（run `d2e3f4a5b6c7`）**：只读验证历史 144/26 工况与配置/验证哈希/冻结契约；新增 `atm03r-split-v0.2.0` 协议（train 60/validation 20/blind 64、0 个物理组与模型-参数区域跨集合、同一样本两份噪声种子同组、48 例公开 15 态 EEDF 全部跨模型保留盲测）；真值隔离负例通过；补记 R04 字段设计（见 ATM-04）；近零残差审计（严格零 reliable、浮点近零 caution、结构残差 rejected、200 随机 187 reliable/13 caution）；96 aligned 工况准中性审计（72 外部电子浴不匹配/24 高于库存，0 在 10% 自洽域）；完整性缺失/篡改/数组轴负例均拒绝；生成 8 行有符号偏差审计。
- **ATM-04（run `d4e5f6a7b8c9`）**：使用现有统一栈完成全部 26 历史盲测 + 6 新保留工况 × 4 策略（固定 160 对照、对数多起点、字典引导、分阶段预算）128 行结果；字典/分阶段历史盲测 25/26 收敛、15/26 精度通过、9/26 可靠性接受；同模型核心字典引导 7/8 收敛（87.5%，未达 90% 目标，低信号 0005 阻塞/0000 Te=1 边界）；新保留基线 6/6 精度通过；明确记录 128 像素逐像素重算为可恢复检查点。
- **ATM-05（run `a1b2c3d4e5f6`）**：17×17 Te-ne 目标面（局部 1σ/95% Δχ² 网格仅 1 点、网格加密检查点）；Jacobian/SVD/Fisher（秩 2、条件数 521.69、弱方向 [-0.150,0.989]）；profile likelihood、6 多起点候选、6 个干扰参数灵敏度（path/scale/neutral inventory 与 ne 相关 -0.9998、ne 标准差膨胀约 51 倍；ionization rate 与 ne 相关 +0.9993、膨胀 25.9 倍；response tilt 1.65 倍）；观测形式/波段信息比较。
- **ATM-06（run `a7b8c9d0e1f2`）**：3 波段 × 5 FWHM × 5 采样=75 配置（65 可行）；21 代表配置既有仪器正向+局部 Fisher（条件数 626–856、所需 SNR 45.9–160.4）；19 项曝光/暗计数/读出噪声/满阱/波长偏移/响应倾斜扰动（所需 SNR 78.3–141.4，暗计数 20/s 升至 141.4）；首次 ±0.1 nm 源谱覆盖失败 run `f6a7b8c9d0e1` 保留并修复为偏移源谱重算。
- **ATM-07（run `b8c9d0e1f2a3`）**：14 行控制/消融表（EEDF 形状、15/23 态拓扑组合、中性密度、能隙、速率、仪器/噪声，保留联合失配口径）；4 工况 × 100 独立噪声种子共 400 次真实非线性 WLS 反演全部收敛，报告有符号偏差、RMSE、5/50/95 分位、1σ/95% 局部覆盖率、拒诊率、gate 接受率、false-reliable 率与 MCSE（false-reliable 68%–77%、gate 接受 95%–98%、ne RMSE 111%–151%）；明确合成情景扫描不是有来源物理不确定度分布。
- **统一产物与报告**：`docs/PAPER01_ATM03R_ATM07_RESEARCH_REPORT.zh.md`；15 幅图（SVG/PDF/300 dpi PNG）及 `figures_manifest.json`；`evidence_manifest.json` 含重放命令、失败/被替代运行、恢复检查点与 result-to-evidence 清单。门禁：Ruff、mypy 506 文件、定向 pytest 55 passed、19 项架构守卫 failed: 0、`arspectwin.verify`、教材检查通过；冻结契约保持不变，全部 E3。


## 2026-12-22 P1 独立审查 Required 修复

针对 `3547690` 独立只读审查的 6 项 Required 完成整改：修正 P1-01 绝对对数线强弱 ne 方向 9/12、P1-04 仪器验证耗时 4.08 s、P1-03 EEDF 单因素措辞（固定原子拓扑/截面源/密度/能隙，仅声明分布族改变并内生改变平均速率）、P1-05 95%/1.96σ 与 profile 边界措辞、P1-06 false-accept 标签澄清（55 个接受失配中 7 个同时满足 10% 容差）与边界案例描述；P1-05 失败分支不再回退真值，profile 失败点留空并过滤统计，RNG 种子改为与行数无关（重跑后覆盖率数值更新）；修复后完整重跑 P1-05（run `e5f6a7b8c9d1`，126.5 s：local 1σ 55%–60%、95% 85%–90%，profile 1σ 65%、95% 90%，Te/ne 平均误差 8.3%–9.5%/84%–132%）与 P1-06（run `f6a7b8c9d0e2`，144.7 s，数值与前次一致），并同步报告运行身份与数值；P1-00 增加 `input_atm03` 验证文件 SHA-256 校验并要求历史反演/盲测输入文件存在；P1-03/04/05/06 用实际模型/通道身份哈希替换占位哈希，P1-06 仪器 EEDF 观测改用显式真值 provenance；补充可靠性标签、profile/覆盖率空值处理、信息量 CI、公开 15 态 29 线排序、可信掩码汇总与输入验证哈希回归测试。门禁：Ruff 通过、mypy 506 文件通过、定向 pytest 51 passed、19 项架构守卫 failed: 0、`arspectwin.verify` 通过、教材检查 PASSED；冻结 `contract_v2.py` blob 不变，全部保持 E3。


## 2026-12-22 P1-06：可靠性门禁统计与仪器计数 EEDF 对照

在 P1-05（`44c898b`）基础上新增 `configs/p1/p1_reliability_statistics_v0.1.0.yaml`、`scripts/run_p1_reliability_statistics.py`、`tests/test_p1_reliability_statistics.py` 与 `docs/P1_06_RELIABILITY_STATISTICS_REPORT.zh.md`。最终 run `f2a3b4c5d6e7`（约 144.0 s，本地 `outputs/p1-reliability-statistics-v0.1.0/runs/f2a3b4c5d6e7/`）：6 场景 × 30 噪声种子共 180 观测的可靠性统计显示，模型匹配观测 false-reject 率 3.33%（2/60），模型失配总 false-accept 率 45.83%（55/120）且全部来自速率失配场景（55/60，约 92% 被接受），公开 15 态 EEDF 联合失配 0/60 接受（全部 rejected）；参数同时满足 10% 容差仅 10/180，gate 接受但偏差超容差 missed-bias 104/180（57.8%），in-domain 接受 58/60 但参数满足 10% 仅 2/60。P1 4096 像素仪器计数层公开 15 态 Maxwellian 与 Druyvesteyn 对照（140 预算，2/2 收敛）：分别 Te -38.7%/ne 达 1e18 上界（rel 9.0）与 Te -50%/ne -48.1%，均因边界解等被拒绝（rchi2 0.038/2.38e-5）；80 预算失败 run `e1f2a3b4c5d6` 保留。全部 E3，未修改生产物理/门禁/冻结契约。


## 2026-12-22 P1-05：仪器计数层失配验证与非线性覆盖率校准

在 P1-04（`f3001ad`）基础上新增 `configs/p1/p1_instrument_validation_and_coverage_v0.1.0.yaml`、`scripts/run_p1_instrument_validation_coverage.py`、`tests/test_p1_instrument_validation_coverage.py` 与 `docs/P1_05_INSTRUMENT_VALIDATION_COVERAGE_REPORT.zh.md`。实际运行 run `c9d0e1f2a3b4`（约 128.9 s，本地 `outputs/p1-instrument-validation-coverage-v0.1.0/runs/c9d0e1f2a3b4/`）：P1 4096 像素仪器计数期望观测 4 例（同模型对照、速率高/低、中性密度 `1e21`）与 2 工况 × 20 噪声种子 29 线代理非线性 WLS/profile 覆盖率校准。仪器结果：基线精确恢复但 caution；速率高/低 ne 分别 -12.02%/+2.59%，rchi2 极小但均为 caution；中性密度失配 Te +71.5%、ne 推至上界（约 10 倍真值，相对误差 9.0）被拒绝（rchi2=1295.8），与 P1-03 线代理一致。覆盖率结果：40/40 噪声观测 WLS 收敛，Te/ne 平均误差约 7.9%–8.3%/61.3%–67.2%；局部 Fisher 1σ 覆盖率 Te 60%/ne 60%–80%，2σ 85%–100%；非线性 profile 1σ 覆盖率 65%–85%、2σ 90%–100%，显示局部区间欠覆盖、profile 改善但仍偏离名义覆盖。全部 E3，未修改生产公式/门禁/冻结契约。


## 2026-12-22 P1-04：诊断方法对照与 P1 仪器计数基线验证

在 P1-03（`d8a6969`）基础上新增 `configs/p1/p1_diagnostic_methods_v0.1.0.yaml`、`scripts/run_p1_diagnostic_methods.py`、`tests/test_p1_diagnostic_methods.py` 与 `docs/P1_04_DIAGNOSTIC_METHODS_REPORT.zh.md`。实际运行 run `b8c9d0e1f2a3`（约 12.6 s，本地 `outputs/p1-diagnostic-methods-v0.1.0/runs/b8c9d0e1f2a3/`）：在 6 个测试案例（4 个域内 Te-ne 点 + 2 个速率失配）× 3 噪声种子共 18 组 5% 对数正态含噪 29 线观测上比较谱线比、WLS、MAP、闭式 Ridge 与局部信息量/置信区间方法（因仓库无 scikit-learn 依赖，明确以 Ridge 替代 RF 基线并标注）；所有方法对 18 组观测均给出估计：域内 WLS 平均 Te/ne 误差 8.47%/56.72%，MAP 5.36%/81.79%，Ridge 9.00%/61.65%，谱线比 22.35%/210.1%；信息量 CI Te/ne 覆盖率 66.7%/83.3%、接受率 0%；速率失配下误差增大，MAP 因测试真值与先验中心重合而人为占优已注明；P1 4096 像素仪器计数参考基线通过既有 `solve_coupled_cr_inversion` 精确恢复（误差 0/9.6e-16，caution，accepted=false）。全部 E3，未修改生产物理/门禁/冻结契约。


## 2026-12-22 P1-03：受控单因素失配反演矩阵

在 P1-02（`4494b86`）基础上新增 `configs/p1/p1_single_factor_inversion_v0.1.0.yaml`、`scripts/run_p1_single_factor_inversion.py`、`tests/test_p1_single_factor_inversion.py` 与 `docs/P1_03_SINGLE_FACTOR_INVERSION_REPORT.zh.md`。实际运行 run `f6a7b8c9d0e1`（约 18.9 s，本地 `outputs/p1-single-factor-inversion-v0.1.0/runs/f6a7b8c9d0e1/`）：在 29 条 Ar I 积分线辐亮度受控代理观测上用既有统一反演栈完成 8 个单因素算例（对齐 23 态：同模型对照、电离/TBR 速率高/低、中性密度 1e21 vs 1e18；公开 15 态：Maxwellian 对照、Druyvesteyn/bi-Maxwellian EEDF 形状、nominal_threshold vs atomic_gap 能隙口径）。结果：对齐对照精确恢复且 accepted；速率失配高/低案 ne 分别低估 12.27% 与高估 2.58% 且均被引擎 `reliable_under_model_assumptions`（accepted=true），揭示残差可靠性对速率偏置的误接受；中性密度失配导致 Te 高估 71.3%、ne 达上界（约真值 10 倍）并被拒绝（rchi2=9713.9）；纯 EEDF 形状失配 Druyvesteyn/biMax 导致 Te -40%/+50%（边界）与 ne -82.75%/-9.22%，均被拒绝；能隙失配仅 1.6e-6/7.8e-6 偏差且可靠 accepted；公开 15 态同模型精确恢复但因确定性残差符号聚簇被判 caution。全部 E3，未修改生产物理/门禁/冻结契约。


## 2026-12-22 P1-02：仪器信息损失扫描与可靠性统计校核

在 P1-00/P1-01A（`f7f82e6`）基础上新增 `configs/p1/p1_instrument_scan_v0.1.0.yaml`、`scripts/run_p1_instrument_information.py`、`tests/test_p1_instrument_scan.py` 与 `docs/P1_02_INSTRUMENT_INFORMATION_REPORT.zh.md`。实际运行 run `e5f6a7b8c9d0`（约 80.0 s，本地 `outputs/p1-instrument-information-v0.1.0/runs/e5f6a7b8c9d0/`）：生成 3 波段 × 6 FWHM × 4 采样比共 72 配置设计网格（67 可行，5 因像素预算 >8192 不可行）；26 个可行代表配置全部局部秩 2 且弱方向 26/26 由 ne 主导，条件数 full 626–667、visible 752–856、nir 628–686，达到 10% 局部 ne 标准差所需 SNR 约 53–196（visible 最差配置 195.9），SNR 100 级别仍有 10 个配置需 >100；5 个 Poisson 采样实现的局部线性化误差显示 ne 弱方向导致单次实现散布大（种子 102–105 ne 约 -41% 至 +420%），300 次局部线性高斯覆盖率约 72%/96%（名义 68.3%/95.4%）；可靠性校准显示 iid 尺度 0.5 全 reliable、尺度 1.0 为 191 reliable/9 caution、尺度 2.0/3.0 全 rejected，无噪声小残差块状符号聚簇被判 caution，块状失配振幅 ≥2 与 6σ 异常值全部 rejected。全部 E3，未修改可靠性阈值或生产物理模型，冻结身份不变。


## 2026-12-22 P1：科学基线整改与本征可辨识性预研（P1-00 + P1-01A）

从 `main@bb9d1d2` 创建分支 `codex/p1-identifiability-baseline`，进入 Paper 1 论文驱动模式。新增 `configs/p1/p1_research_baseline_v0.1.0.yaml`、`scripts/run_p1_baseline_audit.py`、`scripts/run_p1_identifiability.py`、`tests/test_p1_baseline_audit.py`、`tests/test_p1_identifiability.py` 与 `docs/P1_BASELINE_AND_IDENTIFIABILITY_REPORT.zh.md`。P1-00 实际运行 run `e3f4a5b6c7d8`（约 2.4 s）：144 工况物理可行域审计（physical 120 / conditioned 12 / nonphysical 12，全部来自 core 高 ne 点）；历史 sample_id 划分 8/8 物理组跨集合、26/26 盲测存在非盲测物理近邻，组隔离策略预览 96/24/24；历史仪器 128 像素/FWHM=0.0295 欠采样，P1 研究仪器 4096 像素 700–950 nm 为 2.458/FWHM；可信掩码辐亮度审计显示 core 最大掩码辐亮度 0.480、EEDF 20/48 样本无任何可信谱线；完成公开 15 态/对齐 23 态单因素与组合对照矩阵（EEDF 形状、能隙、速率、密度、光学深度、仪器），确认旧“EEDF 形状失配”结论为联合失配；修正 ATM-03 报告中的 ne 方向、EEDF 归因与电荷统计分母错误。P1-01A 实际运行 run `d4e5f6a7b8c9`（约 102.8 s）：12 点 Te-ne 网格 × 2 波段 × 3 观测表示的 SVD/Fisher 分析（P1 band 归一化线强条件数中位 426、最大 5291，弱方向几乎纯 ne；全模型线条件数中位 14.36）、本征光谱条件数 373.07/弱方向纯 ne、profile likelihood 显示 ne 在 Δχ² 较小区间内跨约两个数量级、4 次多起点同模型反演全部收敛（误差 ≤4.4e-11，可靠性仍为 caution）；全部 E3，冻结 `contract_v2.py` blob 与既有门禁不变。


## 2026-12-22 ATM-03：盲测反演、参数/噪声扰动与新增异模型失配

基于完整 144 工况数据集（run `5df7a0ef05d8`）的盲测划分完成全部 26 例盲测反演（core 8、charge 9、EEDF 9）及参数/噪声扰动与 3 个新增 EEDF 异模型失配案例（共 35 算例）。新增 `scripts/run_atm03_blind_robustness.py`、`tests/test_atm03_blind_robustness.py` 与 `docs/ATM_03_BLIND_ROBUSTNESS_REPORT.zh.md`；首轮脚本误用超适用域参数箱（Te 下限 0.5 eV）并在参数扰动阶段触发适用域拒绝，失败 run `a4b5c6d7e8f9` 本地保留；修正参数边界到声明适用域 Te `[1.0, 4.5] eV`、ne `[1.0e15, 1.0e22] m^-3` 并加入并行执行后，run `b5c6d7e8f9a0`（3 workers，884.05 s）实际产出 35 行结果（本地 `outputs/atm03-blind-robustness-v0.1.0/runs/b5c6d7e8f9a0/`）：core 同模型盲测 3/8 收敛（误差 ≤1.09e-6/1.01e-6，均满秩但可靠性 caution）、5/8 预算阻塞；charge 盲测 7/9 收敛、5/9 在 5% 内、ne 最大偏差 22.29%；EEDF 盲测 9/9 收敛但 9/9 被可靠性拒绝且严重偏置；4 个初始值扰动全部收敛至真值（误差 ≤4.27e-9）；噪声种子 101/102 均收敛且引擎 accepted，但种子 102 ne 偏差 9.42%；3 个新增异模型失配全部收敛且被拒绝。全部保持 E3 合成/理论边界，不宣称 E4–E6、真实 EEDF 或生产模型批准；冻结 `contract_v2.py` blob 与既有科学门禁不变。


## 2026-12-22 ATM-03：完整理论光谱数据集与同模型/异模型合成参数反演

在试点（72 工况）基础上新增 `configs/datasets/atm03_aligned_theory_full_v0.1.0.yaml`（48 核心对齐 23 态 + 48 独立 TBR 电荷倍率敏感性 + 48 公开 Ar I 15 态 EEDF，共 144 工况），扩展 `scripts/run_atm03_pilot_dataset.py` 的配置标识校验并实际生成完整数据集（run `5df7a0ef05d8`，本地 `outputs/atm03-aligned-theory-full-v0.1.0/runs/5df7a0ef05d8/`；划分 96/22/26；状态可信 2299/不可判定 629，谱线可信 3907/不可判定 1037；最大稳态残差 4.53e-18、最大守恒误差 7.68e-16；12 个公开 Ar I 绑定；EEDF 覆盖域保持 [1.5,2.0] eV）。新增 `scripts/run_atm03_inversion_study.py` 与 `tests/test_atm03_inversion_study.py`，复用现有统一反演/可辨识性/可靠性栈完成 4 个同模型合成闭环工况（全部收敛且局部满秩，Te/ne 相对误差最大值 2.53e-9/2.40e-9；因 `clustered_residual_signs` 引擎可靠性均为 caution，`accepted=false` 如实保留）与 2 个异模型合成失配工况（速率假设失配收敛但 ne 偏置 11.94% 而残差可靠性仍通过；公开 Ar I 15 态 Druyvesteyn EEDF 失配收敛到 Te 下边界并被可靠性审计拒绝），产物本地 `outputs/atm03-inversion-study-v0.1.0/runs/f3a4b5c6d7e8/`（60 预算诊断 run `e2f3a4b5c6d7` 保留）。全部保持 E3 合成/理论边界，不宣称 E4–E6、真实 EEDF 或生产模型批准；冻结 `contract_v2.py` blob 与既有科学门禁不变。详见 `docs/ATM_03_FULL_DATASET_AND_INVERSION_REPORT.zh.md`。

## 2026-12-22 ATM-02R：Ar 理论物理模型融合与数值校核
## 2026-12-22 ATM-02R：Ar 理论物理模型融合与数值校核

基线 `main@73a2a43`（ATM-01 PR #51 已合并），任务分支 `codex/atm02-eedf-time-resolved`（PR #52 更新）。完成 ATM-01 三项整改（自适应源谱网格/Ar III 分支加权通量闭合/独立运行目录）并合并 PR #51；修复 ATM-02 本地数据测试 marker 与纯合成截面测试、瞬态亚稳态摘要；23 态预设中性部分与公开 M2/NIST 15 态、29 条辐射分支、14 基态/34 逐级/6 混合通道对齐（152 过程/37 跃迁，NIST 能量/A 参考、动力学仍参数化假设）；电离-TBR 扩展为 10 对完整配对并区分严格详细平衡与独立倍率敏感性模式；新增独立列平衡数值收敛与可信范围审计，标记低布居 Ar II 激发态与余辉极弱发射为不可判定；完成中性退化极限（耦合倍率 1→1e-4 差异 7.24e-2→7.80e-6）、电荷耦合、EEDF 形状三层比较；工作台新增 preset_options 元数据与前端预设选择/结果展示。全部保持 E2/E3 理论/合成边界；产物在 `reports/atm02r-ar-model-fusion-20261222/runs/4855ddb3f2f3/` 与修正后的 ATM-01/02 运行目录；详见 `docs/ATM_02R_MODEL_FUSION_REPORT.zh.md`。下一轮直接进入 ATM-03 理论光谱批量数据集与合成参数反演。

## 2026-12-22 ATM-01：Ar Coupled Theoretical Simulation（Ar I/Ar II 23 态耦合理论计算）

基线 `main@75a3735`（PR #50 合并后），任务分支 `codex/atm01-ar-coupled-theoretical`。本轮停止扩张 `run_ar_scientific_closure.py`，新增可求解的 23 态 Ar I（15 态）+ Ar II（8 态）参数化理论预设（`src/arspectwin/simulate/ar_coupled_theory.py`，64 条过程、27 条跃迁、逐过程来源与公式、`origin=synthetic`），并接入现有耦合 CR 工作台 `preset="atm01_ar_coupled_23state"`（simulate/scan/sensitivity；默认三能级夹具不变）。实际运行 ATM-01A–H：基准稳态、Ar I/Ar II/混合光谱、48 个 Te–ne 二维稳态工况、速率倍率与消融、脉冲/余辉瞬态、Boltzmann/公开 15 态 M2 CR 对照与 Ar III 截断损失对照，产物位于 `reports/atm01-ar-coupled-theory-20261222/`。全部为参数化理论假设与 E2/E3 合成计算（未进行 E4–E6，未宣称真实 Ar 动力学已验证或生产模型批准）；`EXP-AR-v1.0.0`、层 D、`m2_eedf`、冻结 `contract_v2.py` 保持不变。详见 `docs/ATM_01_AR_COUPLED_THEORETICAL_REPORT.zh.md`。

## 2026-12-22 ATM-02：EEDF 与非 Maxwellian 时间分辨光谱

基线 `main@75a3735`（ATM-01 分支 `codex/atm01-ar-coupled-theoretical` 已推送并创建 PR #51，未合并），任务分支 `codex/atm02-eedf-time-resolved`。复用既有公开 Ar I 截面、EEDF 积分、Klein–Rosseland 逆速率、15 态 EEDF CR 与刚性瞬态求解器，新增 `simulate/ar_eedf_theory.py` 与计算脚本 `scripts/run_atm02_eedf_time_resolved.py`：等平均能量 Maxwellian/Druyvesteyn/双温分布对照（6 工况双能隙口径）、54 通道覆盖/积分收敛校验、EEDF 脉冲/余辉瞬态（MM/BM/MD 三组）。全部为 unreviewed EEDF 假设与 E2/E3 合成理论计算（未宣称真实 EEDF、生产批准或 E4–E6）；产物在 `reports/atm02-eedf-time-resolved-20261222/`；未改生产公式/常数/算法/门禁/冻结契约。详见 `docs/ATM_02_EEDF_TIME_RESOLVED_REPORT.zh.md`。

## 2026-12-22 Ar Application Readiness（Ar 科研应用就绪阶段）

基线 `main@19911ff`（PR #49 合并后），任务分支 `codex/ar-application-readiness`。冻结 PR #47/非 Ar 物种与通用基础设施扩张；未修改生产物理模型、常数、算法、容差、科学门禁或冻结契约。完成必要整改：AR-08 时间分辨图改用非均匀物理坐标 `pcolormesh`；区分原子数据库跃迁、逐线计算强度、采样峰与仪器观测峰；CSV 使用标准转义与 `.17g`/十进制坐标精度；图集物理坐标/单位/来源/原子归属验证；新增 AR-LINE-01 特征谱线分析（Ar I/Ar II/CR 各 15 条、完整逐线 657 行、T_exc/Te/ne 响应、线强比、自吸收与仪器分辨率影响、可辨识性结论）；生成核心原子数据人工复核清单（15 态、29 CR 线、20 Ar II 线、Puech 14、NGFSRDW 34+6，人工审批 `not_granted`）与 AR-EXP-01 阻塞报告/准备清单。全部保持模拟假设/E2（未宣称 E4–E6）；`EXP-AR-v1.0.0` `PAUSED/BLOCKED`、层 D `BLOCKED`、`m2_eedf` `unreviewed`。详见 `docs/AR_APPLICATION_READINESS_REPORT.zh.md`。

## 2026-12-21 Ar Scientific Closure II（PR #49 整改、独立验证与图集）

基线 `main@781d0f8` 与 PR #49；分支 `codex/ar-scientific-closure`。完成 PR #49 审查闭环：严格核验 8 个必需数据来源/14 个原始与辅助文件（含实际使用的 NGFSRDW stage157 4 文件与 stage158 3 文件，全部 SHA-256 匹配，M2 loader 12 个来源绑定通过）；验证失败返回非零退出码并保留报告；CSV 使用 `.17g` 与十进制纳米文本（AR-03 33,378 行全部唯一）；记录运行时间与提交身份；区分 `sampled_peaks.csv` 与 `transitions.csv`；明确数据审查/模拟假设边界；所有 16 项光谱图检查无跨空白错误连线。建立六类独立参考验证（CR SVD 布居、共享上能级分支/强度、采样网格收敛、均匀平板解析、瞬态稳态极限、阵列/扫描计数积分）与 6 幅 Ar 科研图集；准备 AR-EXP-01 纯氩实验方案并记录本地缺失数据阻塞。全部保持 E2、禁止 E4–E6 宣称；层 D、`m2_eedf`、`EXP-AR-v1.0.0` 门禁不变。详见 `docs/AR_SCIENTIFIC_CLOSURE_II_REPORT.zh.md`。

## 2026-12-21 Ar Scientific Closure（AR-01–AR-09 实际运行与验证）

基线 `main @ 781d0f8`（PR #46 合并后），任务分支 `codex/ar-scientific-closure`。按阶段审查规划执行 Phase 0/1/2：审查并合入 PR #46 的非阻塞归档加固；保留 PR #47/#48 成果但不并入 `main`，暂停 V0.17 与非 Ar 物种扩张；通过既有权威入口 `VirtualLabService` 与 `run_workbench_sweep` 实际运行 AR-01–AR-09（含 AR-09 HiPIMS 高密度模拟工况、同源阵列/扫描仪器对照与独立 CR 矩阵残差核对），并生成配置、CSV/NPZ、PNG/SVG/PDF 谱图、独立核对报告与本地数据就绪清单。全部案例为模拟假设/本阶段数值验证，`experimental_validation=false`、E4–E6 未宣称；`EXP-AR-v1.0.0` 保持 `PAUSED / BLOCKED`、层 D `BLOCKED`、`m2_eedf` `unreviewed`、`AR_COUPLED_CR_READINESS=blocked`；冻结 `contract_v2.py` blob 不变。详见 `docs/AR_SCIENTIFIC_CLOSURE_REPORT.zh.md` 与本地产物 `reports/ar-scientific-closure-20261221/`。

## 2026-12-21 PR #45 合并与合并后加固

经负责人授权，PR #45 已合入 `main`（merge commit `6957e89`，包含 `4cb5f9c`、`08d646d`、`25feb12`、`e2ddf39`、`3eaef64`、`29d646e`）。合并后代码固定提交 `3eaef64` 的 PR CI run `50740970305` 与 full CI run `50744607731`（quality 3.12/3.13、frontend、full）全部成功，独立终审 Critical 0 / Required 0。当前在合并后分支 `codex/v014b-postmerge-hardening` 处理非阻塞加固：联合/工作流归档原子写入、工作流归档 prepared spectrum 与阻塞阶段组合收紧、补充反例测试与合并收口文档。冻结契约、E4–E6、层 D/EXP-AR 等边界不变。

## 2026-12-21 V0.13-R0/R1/R2 与 V0.14-A/B 连续整改

基线 `main @ dd68c31`，PR #45 分支 `codex/v012bcd-v013ab-cr-platform`（候选 `591b93c`）。本轮以质量收口、架构统一与科学计算加固为核心，不增加功能数量；保持单一权威实现、L0–L6、合成 E2/E3 边界与冻结 `contract_v2.py`。

| 里程碑 | 状态 | 进展 |
|---|---|---|
| V0.13-R0 质量验收整改 | DONE_LOCAL | R01 严格 JSON 篡改测试稳定注入 NaN/Infinity 并去掉对跨平台接受状态依赖；R02 归档 manifest/request/result 逐文件路径、链接、普通文件与严格 JSON 校验（NaN/Infinity 返回 409）及测试；R03 保留独立观测/响应/ILSF 标定网格、介质、扩展单位、不确定度与适用范围，禁止隐式介质转换/外推；R04 清理证据 dataclass 等建议 |
| V0.13-R1 架构统一与收敛 | DONE_LOCAL（二轮审查 Required 已关闭） | 偏差矩阵 `docs/V013R1R2_ARCHITECTURE_SCIENTIFIC_HARDENING.zh.md`；合成能力迁入 `capability_registry` 并由 `COUPLED_CR_PARAMETER_CONTRACT` 驱动；耦合 CR 身份新增五段式身份；工作台清单 1.1.0 兼容 1.0.0；兼容适配器调用者/退役条件记录；架构守卫扩展并通过；五段式身份与清单 1.1.0 测试断言补齐 |
| V0.13-R2 科学计算质量加固 | DONE_LOCAL（二轮审查 Required 已关闭） | 原生多观测集合载荷 1.1.0、ID 改名重复拒绝、协方差声明与对角线一致性、物理/通道映射与采集事件；联合诊断归档严格 JSON/必填段/数组集合/accepted-可靠性与理由交叉校验；批准记录哈希/人工审查/协议冻结验证（仅接口 E0）；补充归档篡改测试 |
| V0.14-A 科研工作流整合 | DONE_LOCAL（二轮审查回归已修复） | `research_workflow.py` 六阶段编排、三软件职责常量、只读原始文件、逐阶段阻塞原因、理论/实验分离；诊断证据等级统一钳制（合成 E3/非合成 E0），未配置诊断显式阻塞；阻塞结果归档可写入并自校验；`docs/V014A_RESEARCH_WORKFLOW.zh.md` |
| V0.14-B 稳定候选版本验收 | 通过固定代码提交 `3eaef64` 本地与远端验收（未合并/未发布） | 质量验收矩阵 `docs/V014B_ACCEPTANCE_MATRIX.zh.md`；PR CI `50740970305` 与 full CI `50744607731`（quality 3.12/3.13、frontend、full）全部 success；本地 Windows 全量过滤回归 3711 passed/38 skipped/378 deselected；Ruff、mypy 502、19 项守卫、OpenAPI/TS、导入边界、教材检查通过；前端 lint/unit/build 与 Playwright 8 passed；固定提交独立只读终审 Critical 0 / Required 0（5 项非阻塞建议） |

## V0.14-B 稳定候选验收记录（2026-12-21，固定代码提交 `3eaef64`）

1. **目标与完成情况**：连续完成 V0.13-R0 质量整改、V0.13-R1 架构收敛、V0.13-R2 科学加固、V0.14-A 科研工作流与 V0.14-B 稳定候选验收；代码提交链 `4cb5f9c`（R0）→ `08d646d`（R1/R2/A）→ `25feb12` → `e2ddf39` → `3eaef64`（三轮独立审查整改），均已推送 PR #45 分支；未合并、未打标签、未发布。
2. **科学计算能力变化**：未改物理公式、数值算法、默认假设、科学容差或实验门禁；增强标定网格/介质/适用域契约、原生多观测元数据、ID 改名重复拒绝、协方差一致性、完整联合/工作流归档校验与实验批准记录校验（接口层 E0），科研工作流串联只读预处理、理论比较、可选权威诊断与证据归档。
3. **架构偏差及整改**：形成偏差矩阵；合成能力统一登记到 `capability_registry` 且参数消费由统一契约生成；耦合 CR 身份携带五段式身份；工作台归档清单 1.1.0 兼容旧版 1.0.0；兼容适配器调用者/退役条件记录；架构守卫扩展并通过。
4. **修改文件与关键决定**：新增 `research_workflow.py` 与对应测试文档；更新耦合 CR 身份/联合/预处理/工作台/能力注册/守卫与架构、验收文档；`docs/reports` 恢复 CI 实测 measured 模式；证据等级统一钳制（合成 E3、实验接口 E0）。
5. **实际测试命令与结果**：定向 26 passed，最终校验修复定向 7 passed；Windows 本地过滤全量 **3711 passed / 38 skipped / 378 deselected / 6 warnings**（25:54，EXIT 0）；`pytest tests/test_backend_*.py` 43 passed；Ruff 全仓通过；mypy 502 文件通过；19 项架构守卫 failed: 0；OpenAPI/TypeScript 一致；导入边界 V0.3 与 L0–L6 通过；教材检查 PASSED；前端 lint/unit/build 通过、Playwright 8 passed；GitHub PR CI run `50740970305`（quality 3.12/3.13 + frontend）success；full CI run `50744607731`（quality 3.12/3.13 + frontend + full）success；`contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160` 不变。
6. **科学证据等级**：全部为原创合成 E2/E3 与实验接口 E0；未下载/导入受限真实数据；E4–E6 未执行且未被 E3 替代。
7. **已知问题及未运行项目**：真实 E4–E6 未执行；通用耦合 CR 未升级为生产 `ScientificModelSpec` 预设；客户端取消仍为取消等待；原子写入、归档写入接入 REST/CLI、少量新校验分支测试等为终审非阻塞建议；旧版 1.0.0 归档可读但因身份 schema 升级逐字节重放以 1.1.0 为准。
8. **回滚方式**：按提交独立回滚（`3eaef64` / `e2ddf39` / `25feb12` / `08d646d` / `4cb5f9c`）；不影响 `EXP-AR-v1.0.0` 冻结边界与既有数据。
9. **下一阶段计划**：等待负责人审查与批准后再决定 PR #45 合并；合并后可按非阻塞建议继续加固，真实数据接入须待授权与 E4–E6 独立验证方案批准；保持层 D `BLOCKED`、`m2_eedf` `unreviewed`、`AR_COUPLED_CR_READINESS=blocked`、`EXP-AR-v1.0.0` `PAUSED/BLOCKED`。

接手建议：任务与起始提交｜PR #45 负责人审查/合并决策，起点 `3eaef64`（含最终文档记录提交）；智能体或平台｜Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查与合并收口、`high`；选择理由｜需核对最终文档/CI 记录与负责人批准；交付与验收｜负责人批准后合并、保留冻结身份与门禁不变。

## 最终验收记录（2026-12-21，固定提交 `de71d63`）

基线 `main @ dd68c31d26a2148e89df17551dde5e8049932d47`，任务分支 `codex/v012bcd-v013ab-cr-platform`，最终 HEAD `de71d6345afd3f491577592de7b449a9d6772ddf`，工作树干净；未推送、未合并、未创建标签或发布（等待负责人授权）。

- 里程碑提交：V0.12-B `ecb0ce3`（记录 `0d1749f`）、V0.12-C `4971e40`（记录 `60a2b40`）、V0.12-D `caf1e15` + 补修 `629ddc3`（记录 `e45fa5a`）、V0.13-A `b25eb73`（记录 `4437032`）、V0.13-B `9e463e0`（记录 `c6d3324`）；独立复审修复 `6019abc`、`de71d63`。
- 定向与回归：新增 V0.12-B 6 / V0.12-C 4 / V0.12-D 4 / V0.13-A 3 / V0.13-B 3 共 20 项测试；V0.11/V0.12 耦合 CR 回归 42 passed；V0.13-A 后端/治理 27 passed；实验接口/导入/观测/预处理回归 26 passed；平台 HTTP 关键拒绝/并发用例连续多轮通过。
- 静态与契约：Ruff 全仓通过；mypy 501 文件无问题；19 项架构守卫 failed: 0；OpenAPI/TypeScript 类型一致；导入边界通过；教材检查 PASSED；`contract_v2.py` blob 仍为 `7a450905fba892d1a7f920458a69256384c46160`。
- 前端：lint 0 warnings/0 errors；23 unit passed；build 通过；Playwright 8 passed（含新合成耦合 CR 取消/过期/失败/稳态切换/归档重放 E2E）。
- 全量适用本地回归（Windows Python 3.13.17，CI 等效 marker 过滤）：**3706 passed / 38 skipped / 378 deselected / 6 warnings（18:56）**。本机无 Python 3.12，3.12 矩阵仅由未运行的 GitHub CI 覆盖；未授权远端写入，GitHub CI 未运行。
- 独立只读复审：首轮 `c6d3324` Critical 0 / Required 4（观测动力学/光学厚度 provenance、扫描归档耗时确定性、稳态静默瞬态字段、前端 pending 竞态）；修复提交 `6019abc` 复核 Critical 0 / Required 2（旧扫描归档摘要兼容、前端瞬态切稳态发送隐藏字段）；修复提交 `de71d63` 最终复核 **Critical 0 / Required 0**。非阻塞建议记录：`_read_run` 逐文件路径/链接校验、非对象清单 JSON 防护、旧扫描归档摘要策略说明/负例、验证证据 dataclass 约束、`approval_record_id` 仅文本校验、观测绑定可进一步核对过程/库存/边界不变量。
- 边界：全部验证为原创 synthetic E2/E3 夹具；未下载/导入受限真实数据；未改冻结契约或权威求解器；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`、`AR_COUPLED_CR_READINESS` `blocked` 保持不变；真实实验 E4–E6 未执行，生产模型未放行。

## 2026-12-21 V0.12-B/C/D 与 V0.13-A/B 连续开发

基线 `main @ dd68c31d26a2148e89df17551dde5e8049932d47`，任务分支 `codex/v012bcd-v013ab-cr-platform`。目标是在既有耦合 CR 正演、时间分辨、扫描、灵敏度与合成反演之上，完成科学契约加固、多时域联合诊断、独立数值验证/性能、统一科研工作台整合及实验研究准备适配。全部新增科学计算验证保持 synthetic E2/E3；不修改已审批物理公式/默认假设/权威求解器；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`、冻结 `contract_v2.py` 内容身份保持不变；未经授权不推送、不合并、不发布。

| 里程碑 | 状态 | 验收重点 |
|---|---|---|
| V0.12-B 科学契约与工程可靠性 | DONE（`ecb0ce3`） | 观测/预测坐标与仪器身份绑定、完整科学运行身份、参数单位/模式/消费拒绝、光学薄标签一致、波段外灵敏度显式标记、归档交叉校验与非有限值、AdmittedKinetics 边界、Windows HTTP 并发稳定性；新增定向测试 6 项，平台 HTTP 回归 48 passed 且关键用例连续 5 轮通过 |
| V0.12-C 多时域联合光谱诊断 | DONE（`4971e40`） | 多窗口/多波段联合观测集合、共享/局部参数绑定、联合 Fisher/相关性/秩亏对照、重叠窗口默认拒绝与警示、重复观测拒绝、失配拒诊；新增测试 4 项，改善/无改善/失配案例通过 |
| V0.12-D 数值验证、模型评估与性能 | DONE（`caf1e15` / 观测绑定补修 `629ddc3`） | 二/三能级解析、开闭边界、极端速率、电荷/粒子守恒、曝光积分与计数平衡基准；证据等级防线；重复恢复偏差/RMSE/拒诊率/覆盖率；性能基准与结果不变缓存优化；ADR-0030 补充；新增测试 4 项 |
| V0.13-A 统一科研工作台 | DONE（`b25eb73`） | 单一权威服务/任务注册/CLI/REST/React 子页整合模拟、扫描、灵敏度、联合反演、归档查询与重放；能力/参数消费元数据隔离合成能力；后端/治理 27 passed、前端 lint/23 unit/build/8 E2E 通过 |
| V0.13-B 实验数据与研究准备 | DONE（`9e463e0`） | 规范化只读文件接口、波长/响应标定复用、来源/单位/时间箱/积分窗口与处理历史、理论-观测残差对齐、缺失标定/授权阻塞；新增测试 3 项，实验接口回归 26 passed |

## PR #44 收尾与复审修复（2026-12-21，修复提交 `0d60dd9`）

分支 `codex/v011bcd-v012a-cr-platform`，基线 `main @ 5cf7627`，已推送并创建 [PR #44](https://github.com/linkeyFuns/ArSpecTwin/pull/44)；提交链 `2d25979 → d82f713 → d08899b → 095e19a → 0f05995 → ebd73fb → 2b05d7b → 0d60dd9`；未合并、未创建标签或发布。

- 本轮复审修复：修复 `write_coupled_cr_inversion_artifact` 对秩亏拒诊报告的归档失败（非有限值 JSON 显式记录为 `"inf"`/`"-inf"`/`"nan"`，新增 `condition_number_finite`；验证器回读 `rejection_reasons`、`is_data_locally_full_rank`、`data_effective_rank`、条件数有限性，并允许拒诊归档）；瞬态实验显式拒绝 `instrument_exposure_s`（曝光时长继续由 `CoupledCRExposureWindow` 定义），扫描中记录失败原因。新增秩亏拒诊归档往返与瞬态曝光语义测试。
- 本地验证（修复提交 `0d60dd9`）：定向 B/C/D/A 20 passed；Ruff 通过；mypy 495 文件无问题；19 项架构守卫 failed: 0；导入边界 modules=495 package_edges=127；教材检查 PASSED；`contract_v2.py` blob 仍为 `7a450905fba892d1a7f920458a69256384c46160`。
- 远端 CI 状态：PR #44 已推送并创建，GitHub 常规 CI 在 `2b05d7b` 已通过（run `50696895743`：quality 3.12 / quality 3.13 / frontend success，full skipped；Python 3.12 与 3.13 各 3,678 passed）；本轮修复提交 `0d60dd9` 及本任务记录更新推送后触发新一轮常规 CI，未过滤全量 CI 需按 `workflow_dispatch` 触发。Windows 本地旧 M1 HTTP/并发测试偶发抖动（`WinError 10053` / 临时文件 `PermissionError`，相关源码不在 diff）单独记录。
- 独立只读审查：固定提交 `ebd73fb` 全新审查 Critical 0 / Required 0；4 条非阻塞建议（异常 `exposure_s: null` 转 `ValueError`、`identity.kinetics_origin`/`optical_depth_source_kind` 交叉核对、数组形状/`seed=None` 归档直接篡改测试、schema 仍为 `1.0.0`）留作后续加固；本轮修复提交 `0d60dd9` 需在推送与 CI 后重新执行固定提交独立只读复审，验收条件为两项复现关闭、无未闭环 Critical/Required。
- 边界：全部为原创 synthetic 夹具与 E2/E3 证据；未下载/导入受限数据；未新增生产入口/API/前端科学计算；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`；真实实验 E4–E6 未执行，生产模型未放行。

## V0.12-A 耦合 CR 合成参数反演

基线 `main @ 5cf7627`，任务分支 `codex/v011bcd-v012a-cr-platform`。复用 `infer.unified_problem`、多初值有界优化、`identifiability`、`mismatch_diagnostics`、`infer.uncertainty` 将合成耦合 CR 正演接入统一诊断引擎；无新生产工作台/API/前端。全部 synthetic E3。

| 工作包 | 状态 | 验收 |
|---|---|---|
| 稳态合成反演 | 已完成 | 单/多参数恢复、无噪声/有噪声、多初值、局部 Fisher 1σ 区间、残差诊断；归档/校验 |
| 时间分辨合成反演 | 已完成 | 时间门控曝光积分观测接入统一反演；T/密度恢复；独立工况与同模型合成闭环范围显式区分 |
| 拒诊与失配诊断 | 已完成 | 常数速率秩亏拒诊、局部异常点模型失配拒诊、非合成观测拒绝、E5 声明拒绝；秩亏拒诊归档往返可读回拒诊原因与秩亏/条件数证据 |
| 证据归档 | 已完成 | problem/observation/result/identifiability/reliability/uncertainty/数组摘要齐全；`synthetic_recovery_only`/E3/inverse-crime 警示强制；非有限数值按 JSON 显式标记 |
| 验证 | 已完成 | `tests/test_v012a_coupled_cr_inversion.py` 5 passed；Ruff、mypy 通过；`contract_v2.py` blob 不变 |

说明：[V0.12-A 耦合 CR 反演](docs/V012A_COUPLED_CR_INVERSION.zh.md)。

## V0.11-D 批量虚拟实验与灵敏度分析

基线 `main @ 5cf7627`，任务分支 `codex/v011bcd-v012a-cr-platform`。复用既有 `infer`、`identifiability`、`infer.uncertainty` 与统一观测契约；全部 synthetic E2/E3，未接入真实数据或生产放行。

| 工作包 | 状态 | 验收 |
|---|---|---|
| 参数化合成实验契约 | 已完成 | `coupled_cr_experiment.py`：稳态/时间门控、T/密度/初始布居/脉冲时长/仪器参数变换、统一 DiagnosticObservation/InferenceProblem 适配；瞬态 `instrument_exposure_s` 明确拒绝，曝光由窗口定义 |
| 批量扫描与数据集 | 已完成 | 笛卡尔扫描、域预检与失败工况记录、稳定 dataset_id/血缘/种子复现；稳态与瞬态脉冲扫描测试 |
| 局部灵敏度与秩亏 | 已完成 | 标准化 Jacobian/Fisher/SVD/相关性、步长稳健、边界单侧差分、常数速率秩亏检测、谱线/波段灵敏度 |
| 不确定度与合成测试 | 已完成 | 复用六类 budget；缺噪声明确 unknown、不伪造；合成来源覆盖与类别分离测试 |
| 验证 | 已完成 | `tests/test_v011d_virtual_experiments_sensitivity.py` 5 passed；Ruff、mypy 通过；`contract_v2.py` blob 不变 |

说明：[V0.11-D 批量虚拟实验与灵敏度](docs/V011D_VIRTUAL_EXPERIMENTS_SENSITIVITY.zh.md)。

## V0.11-C 时间分辨光谱正演

基线 `main @ 5cf7627`，任务分支 `codex/v011bcd-v012a-cr-platform`。在既有分段常数矩阵指数求解器上扩展任意采样时刻、时间分辨谱/特征线时间序列、曝光积分与合成观测；复用 `atomic_cr_spectrum`、`SpectrumV2`、`forward_spectrum`、通用仪器与已审批 Gauss–Legendre 门控积分。全部为 synthetic E2/E3；不描述为真实 HiPIMS 实验。

| 工作包 | 状态 | 验收 |
|---|---|---|
| 任意时刻布居传播 | 已完成 | `evolve_coupled_cr_at_times` 输出时刻×状态矩阵，分段身份/时长/守恒/非负检查；与 `evolve_coupled_cr` 端点一致 |
| 时序契约与瞬时光谱 | 已完成 | 时段/采样/初始/源损失契约；`atomic_cr_spectrum` 生成时间分辨谱密度立方与特征谱线时间序列 |
| 曝光积分与观测 | 已完成 | `integrate_transient_gate` 自适应积分平均布居/谱/线辐射；曝光长度映射仪器 exposure，噪声仅在积分观测单次采样；曝光≠末时刻快照；计数平衡通过 |
| 归档与校验 | 已完成 | 时间线 NPZ/清单写入/验证（坐标、单位、动力学/光学厚度身份、完整仪器模型与哈希、逐曝光有效仪器/窗口/派生种子、随机性与重放范围、曝光数组语义/形状、数组 SHA-256、防覆盖、身份/策略/种子/仪器/摘要篡改拒绝） |
| 科学决策提案 | 已完成（提案） | [ADR-0030](docs/decisions/ADR-0030-coupled-cr-timeline-solver-boundaries.md)：稀疏刚性/连续驱动/自洽反馈待审批，不替换现行求解器 |
| 验证 | 已完成 | C 5 passed；B+C+D+A 定向 18 passed；Ruff、mypy、导入边界通过；`contract_v2.py` blob 不变 |

说明：[V0.11-C 时间分辨光谱](docs/V011C_TIME_RESOLVED_SPECTRA.zh.md) · [ADR-0030](docs/decisions/ADR-0030-coupled-cr-timeline-solver-boundaries.md)。

## V0.11-B 计算引擎可靠性完善

基线 `main @ 5cf7627`，任务分支 `codex/v011bcd-v012a-cr-platform`。仅完善合成正演与归档可靠性，未新增物理公式、前端入口或生产放行；全部验证为 synthetic E2/E3。

| 工作包 | 状态 | 验收 |
|---|---|---|
| B01 合成身份完整传播 | 已完成 | 外部 `AdmittedKinetics` + `synthetic_test_only` 光学厚度明确拒绝；合成/外部归档身份字段与验证器一致；旧归档 legacy 只读兼容 |
| B02 科学坐标与契约 | 已完成 | 清单 1.1.0 含介质、光子能量约定、密度/时间/布居单位、仪器模型参数与摘要、运行参数、逐数组 SHA-256；数组/单位/坐标篡改与缺失负例 |
| B03 噪声与重放 | 已完成 | `seed` 透传 `numpy.random.default_rng` 单一流；确定性期望/数字化稳定，同种子复现、不同种子变化；清单记录种子/策略/重放范围 |
| B04 归档与可复现性 | 已完成 | `replay_coupled_cr_forward_artifact` 分离文件完整性、契约与数值重算；覆盖失败清理、错来源/坐标/模型/时段/种子负例 |
| B05 数值稳定性 | 已完成 | 极端速率/时间尺度、零与近零密度、下溢/溢出/非有限、开闭边界、不连通网络与守恒/非负/残差失败原因测试；未降低容差 |

验证：新增 `tests/test_v011b_engine_reliability.py` 5 passed；V0.11-A+B 定向 26 passed；相关回归 77 passed / 1 skipped；Ruff、mypy 491、导入边界通过；`contract_v2.py` blob 不变。详见 [V0.11-B 说明](docs/V011B_ENGINE_RELIABILITY.zh.md)。



## V0.11-A 数据独立的耦合碰撞辐射计算引擎

基线 `main @ de75adc`，任务分支 `codex/v011a-coupled-cr-engine`。[PR #42](https://github.com/linkeyFuns/ArSpecTwin/pull/42) 已合入 `main`（merge commit `0df10be`，包含固定提交 `0099b2b`/代码提交 `b6b640c`；远端源分支已自动删除；合并前 CI run 50646310994 全绿；合并后 push CI run 50648392548：success（frontend、quality 3.12、quality 3.13 pass，full skipped））。在现有 `AtomicSnapshot`、`AtomicKineticDataset`、`KineticAdmissionManifest`、`RateSystem`、`CoupledCRSystem`、`atomic_cr_spectrum`、`forward_spectrum` 与通用仪器响应之上完成通用 CR 引擎与合成计算闭环。全部测试输入为原创 synthetic 夹具；不下载/导入受限真实数据，不放行生产模型。

| 工作包 | 状态 | 验收 |
|---|---|---|
| 开发前审查 | 已完成 | 核对 `AGENTS.md`、架构/物理模型与 V0.10-F 系列；基线 `main @ de75adc` |
| R1 ADF07 单温度点 | 已完成 | `parse_adf07` 允许 `NTE=1`；适配器/解析转换接受单点；下游只在精确网格温度取值，不外推；单点/多点/越界测试 |
| R2 数值解析规则 | 已完成 | `adf_parsers.py` 明确固定列切片与空白分隔完整 Fortran token 规则；拒绝粘连/非法 token、溢出、非零下溢、缺失/截断字段；负例测试 |
| R3 原始解析转换接口 | 已完成 | `adf04_processes_from_parsed`（K→eV、有效碰撞强度）、`adf07_processes_from_parsed`（eV/cm³/s 热电离速率）、`adf11_processes_from_parsed`（log10 温密→线性、温外密内、有效系数）；独立单位/方向/形状测试；有效系数禁止进入逐态基元求解 |
| 完整 CR 引擎 | 已完成（合成数学） | 多能级/多电荷态、激发/退激发、辐射、二体电离/复合、三体、开放/封闭边界、稳态/瞬态、粒子守恒、适用域与不确定度记录；`CoupledCRSystem` 保留只读元数据与构造令牌 |
| 统一合成正演与归档 | 已完成（合成软件） | `src/arspectwin/simulate/coupled_cr_forward.py`：JSON 读取→规范转换→反应网络→速率矩阵→布居→`atomic_cr_spectrum`→`forward_spectrum`/仪器→NPZ+清单归档与校验；无新前端入口 |
| 本地验收 | 已完成并合并 | 新增 21 passed；相关回归 132 passed / 1 skipped；覆盖率回归 404 passed / 1 skipped；19 项架构守卫 failed: 0；Ruff、mypy 491、OpenAPI、导入边界、教材、正演重放、前端 23 tests/lint/build/E2E 7 通过；`contract_v2.py` blob 不变；全量 CI 等效本地测试（`b6b640c`）3665 passed / 38 skipped / 378 deselected / 6 warnings（17m24s）；GitHub CI run 50646310994 全绿（frontend/quality 3.12/3.13；full 跳过）；合并后 push CI run 50648392548：success（frontend、quality 3.12、quality 3.13 pass，full skipped） |
| 真实数据与生产放行 | 未放行（等待许可/数据/审批） | 层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`；`AR_COUPLED_CR_READINESS` 保持 `blocked`；无受限数据入库 |

交付说明：[V0.11-A 计算引擎](docs/V011A_COUPLED_CR_ENGINE.zh.md) · 合并收口见该文档 §8。

## V0.10-F1/F2 原子数据科学研究与解析器开发

基线 PR #40 `codex/v010f-data-intake-prep @ 0605148`（PR #40 `OPEN / CLEAN`，待负责人批准合并，未擅自合并）；任务分支 `codex/v010f1-atomic-data-parsers`。双轨：轨 A 个人本地研究指南（不入库、不下载未授权数据）；轨 B 公开格式规范与原创合成夹具解析器。未新增物理公式/速率，层 D 仍 `BLOCKED`。

| 工作包 | 状态 | 验收 |
|---|---|---|
| 开发前审查与 PR #40 验收 | 已完成 | PR #40 `0605148` CI run 50606855116 全绿（frontend、quality 3.12/3.13）；未合并，等待负责人批准 |
| 公开 ADF 格式说明 | 已完成 | [V010F1_ADF_FORMAT_REFERENCE.zh.md](docs/V010F1_ADF_FORMAT_REFERENCE.zh.md)：ADF04/07/11 官方字段、单位、子集边界与待确认问题 |
| 通用解析器与原创夹具 | 已完成（合成夹具；待真实文件验证） | `src/arspectwin/atomic/adf_parsers.py`：`parse_adf04`/`parse_adf07`/`parse_adf11`；`tests/test_v010f1_adf_parsers.py` 9 项；不解析真实受限数据、不增加物理转换或推断缺失值 |
| 23 目标态反应需求矩阵 | 已完成 | [V010F1_TARGET_NETWORK_MATRIX.zh.md](docs/V010F1_TARGET_NETWORK_MATRIX.zh.md)：23 态占位标签、逐过程通道/状态、分支与扩态评估、禁止置零与自动映射 |
| 低电荷复合缺口与 Ar III 边界 | 已完成 | [V010F1_LOW_CHARGE_RECOMBINATION_GAP.zh.md](docs/V010F1_LOW_CHARGE_RECOMBINATION_GAP.zh.md)、[V010F1_ARIII_BOUNDARY_PLAN.zh.md](docs/V010F1_ARIII_BOUNDARY_PLAN.zh.md) |
| 个人研究手册与逐文件接入清单 | 已完成 | [V010F1_PERSONAL_DATA_RESEARCH_GUIDE.zh.md](docs/V010F1_PERSONAL_DATA_RESEARCH_GUIDE.zh.md)、[V010F1_DATA_INTAKE_CHECKLIST.zh.md](docs/V010F1_DATA_INTAKE_CHECKLIST.zh.md)；仓库分离、下载前置条件与回执模板 |
| 验证与交付 | 本地验收通过（第五轮复审 0/0/1 已补记；固定最终提交见验收记录；待负责人授权推送/PR/CI） | 定向 82 passed / 1 skipped；覆盖率回归（`pytest tests/test_v010f1_adf_parsers.py tests/test_v010f_kinetic_metadata.py tests/test_v010f_admission_hardening.py tests/test_v010f_kinetic_adapters.py tests/test_atomic_kinetic_infrastructure.py tests/test_neutral_ion.py tests/test_heldout_density.py tests/test_v010a_ilsf_domain.py tests/test_v010b_composition_closure.py tests/test_v08_r*.py tests/test_v09*.py tests/test_v091_*.py tests/test_v092_*.py tests/test_v093_*.py tests/test_backend_*.py tests/test_engineering_configuration.py tests/test_eedf_network.py tests/test_v07_transient_cr_and_sr430.py --cov=arspectwin --cov=backend --cov-report=json:v010f1-coverage.json -q`）354 passed / 1 skipped；19 项守卫 failed: 0；Ruff、mypy 490、OpenAPI、导入边界、教材、前端 23 tests/lint/build、五组正演自比较通过；真实文件与层 D 仍等待许可/数据/审批 |

覆盖率回归命令见上表；本机本地数据为 `data/raw/` 13 文件 + 1 子目录、`reports/` 94 项、`data/processed/` 2 项。

阶段验收固定最终提交：本次验收收口提交（`docs: 记录 V0.10-F1/F2 阶段验收与交接`）；代码与测试自 `fc14b7d` 后未变。GitHub CI 未运行（分支未推送，等待负责人批准）；PR #40 仍 `OPEN` 未合并。完整命令与结果见 [tasks/todo.md](tasks/todo.md) 与 [tasks/plan.md](tasks/plan.md)。

## V0.10-F 前置最终整改与科学数据准备

复用 [PR #40](https://github.com/linkeyFuns/ArSpecTwin/pull/40) 的 `codex/v010f-data-intake-prep`，审查基线 `4ad97e0`，主线基线 `9957662`。

| 工作包 | 状态 | 验收 |
|---|---|---|
| R1 温密与电子浴适用域 | 已验证 | 过程与回执约束取交集，定向测试覆盖域内、边界、域外及缺省元数据。 |
| R2 矩阵、源项身份 | 已验证 | 已准入系统保留不可变快照，负向测试覆盖数组内容及元数据。 |
| R3 能级映射语义 | 已验证 | 区分未使用候选与需要复核的端点，保持已有准入口径。 |
| 首版科学设计 | 已完成（E0） | [23 个目标态、数据覆盖、候选温密窗口及 Ar III 验证方案](docs/V010F_AR_CR_SCIENCE_PLAN.zh.md)。 |
| 固定提交复审和 CI | 执行中 | 本地定向 73 通过、1 跳过，前端 23 + 7 通过，历史正演 5 组精确匹配。候选 `1cf4919` 独立复审无 Critical 或 Required，两个文档建议已处置。最终 SHA 的复审与两套 CI 汇总到 PR #40。 |
| 实际数据与层 D | 受阻 | 等待书面许可、作者原表、低电荷逐态复合资料和科学审核。 |

## V0.10-F 数据接入前置：结构化元数据补齐（R2）与复审建议处置

基线 `main@9957662`，任务分支 `codex/v010f-data-intake-prep`。[开发计划](tasks/plan.md#v010f-数据接入前置结构化元数据补齐与复审建议处置2026-12-20) · [V0.10-F 接入规范与数据矩阵](docs/V010F_DATA_INTAKE_PREP.zh.md)

| 工作包 | 状态 | 验收 |
|---|---|---|
| A 结构化元数据补齐（R2） | 已完成 | 新增可选 `level_metadata`、`applicability`、`uncertainty`、`conversion_assumptions` 及校验；旧数据兼容；带覆盖率回归 269 passed / 57 skipped、19 项架构守卫 failed: 0 通过。 |
| B 准入加固（S2） | 已完成 | 拒绝非规范路径、符号链接和不合规构造；动力学过程及已选辐射跃迁的端点必须有复核映射。相关测试位于 `tests/test_v010f_admission_hardening.py`。 |
| C 接入规范与数据矩阵 | 已完成 | 新增《V0.10-F 数据接入前置》：Ar I/Ar II 数据需求覆盖矩阵、`kinetic-admission/1` 回执模板、接收转换流程、适配骨架边界与待决项。 |
| D 源格式适配骨架 | 已完成（合成夹具） | `src/arspectwin/atomic/kinetic_adapters.py`：ADF04/ADF07/ADF11 合成转换与 LXCat 桥接；不解析真实 `.dat`、不新增物理公式；新增 4 项测试。 |
| S1/S3/S4 复审建议处置 | 已完成 | 许可状态加 2026-12-20 时间戳并注明仓库无回执；文献元数据标注未核实边界与 DOI；定向 30 项命令（7 + 19 + 4）及 CI run 50591497920 / 50593758982 / 50595650778 计数写入文档与任务记录。 |
| 首轮推送、复审与 CI | 已验证 | PR #40 基线 `4ad97e0` 的常规 CI 通过；上一轮复审与需续办项见上节。 |
| 真实数据接入与层 D | 受阻 | 等待 OPEN-ADAS 书面许可、2024 Ar II 作者原始数据、低电荷逐态复合来源与科学批准；本轮不下载/不导入受限数据。 |

## V0.10-E 原子数据基础设施与耦合 CR 框架

远端基线 `main@4630e16`，本地资料基线 `b901259`，分支 `codex/v010e-atomic-infrastructure`。[验收计划](tasks/plan.md#v010-e-原子数据基础设施与耦合-cr-框架) **合并状态**：[PR #38](https://github.com/linkeyFuns/ArSpecTwin/pull/38) 已合入 `main`（merge commit `64b911e`，包含固定提交 `4707957` 与 R1/R2 补修 `4af0fe5`；远端分支已自动删除；合并前 CI run 50591497920 与合并后 push CI run 50593758982 全绿）。

| 工作包 | 状态 | 验收 |
|---|---|---|
| 数据规范与本地准入 | 已验证 | 区分截面、碰撞强度、热速率和有效系数，核验授权、版本、摘要、覆盖及态映射。 |
| 通用 CR 数学框架 | 已验证 | 原创合成稳态、瞬态、级联、电荷耦合、守恒和非负性。区分固定电子密度、准中性诊断、开放与封闭边界。 |
| 现有工作台就绪状态 | 已验证 | 通过原能力接口显示候选、数据缺口与等待授权，前端端到端已覆盖。 |
| 工程验收与 V0.10-F 计划 | 已完成并合并 | 定向 30 项（`pytest tests/test_atomic_kinetic_infrastructure.py tests/test_neutral_ion.py tests/test_engineering_configuration.py`：7 + 19 + 4）与五组正演回放通过；PR run 50591497920 与合并后 push run 50593758982（Python 3.12/3.13 各 3591 passed、41 skipped、378 deselected，架构守卫 19 项）、手动全量 run 50595650778（`full`：3591 passed、419 skipped、16 warnings）均全绿；独立复审 Critical 0 / Required 2 / Suggestion 4，R1/R2 已于 `4af0fe5` 补修，S1–S4 由 V0.10-F 前置处置。详见 [合并收口说明](docs/V010E_ATOMIC_INFRASTRUCTURE.zh.md#合并收口2026-12-20)。 |
| 真实 Ar 层次 D | 受阻 | 等待逐文件授权、Ar II 作者数据、低电荷逐态复合和独立科学对照。 |

## V0.10-E 后续：低电荷复合来源核对与 OPEN-ADAS 许可申请草稿

基线 `codex/v010e-argon-kinetics-admission @ 5f2d9d9`，任务分支 `codex/v010e-low-charge-license-prep`。[说明](docs/V010E_LOW_CHARGE_RECOMBINATION_LICENSE.zh.md) · [V0.10-E 准入报告](docs/V010E_ARGON_KINETICS_ADMISSION.zh.md) **合并状态**：相关文档已随 PR #38 合入 `main @ 64b911e`（提交 `60d2b41` 及其后续修订包含在 #38 历史中；本地分支 `codex/v010e-low-charge-license-prep` 未单独推送）。

| 工作包 | 状态 | 验收 |
|---|---|---|
| 低电荷复合目录只读核对 | 已完成 | OPEN-ADAS 氩目录 624 条解析：无 ADF08；ADF09 仅 Ar4+ 与 Ar6+–Ar17+（77 条）；ADF48 仅 Ar4+–Ar18+（30 条）；Ar1+ 无低电荷 RR/DR/ADF48 条目 |
| 新增目录条目登记 | 已完成 | `dere07#ar.dat` 的两个电离通道已核对。ADF11 ACD 为有效粒子复合系数，PRB 为辐射功率。文件内容待授权后审查。 |
| 逐文件授权范围与缺口表 | 已完成（待负责人审定） | 列出待申请 OPEN-ADAS 文件及逐项授权问题、其他来源边界、低电荷 RR/DR 与映射/假设缺口 |
| 许可申请草稿 | 已完成（负责人通报已提交申请；等待书面回复） | [申请底稿与范围](docs/V010E_LOW_CHARGE_RECOMBINATION_LICENSE.zh.md) 列出首批 5 个文件、公开仓库及获批后的本地数据边界；申请状态时间戳与文献核实边界已同步（2026-12-20），仓库未保存发送回执。 |
| 低电荷复合公开文献交叉核对 | 已验证 | [文献筛查](docs/V010E_LOW_CHARGE_RECOMBINATION_LICENSE.zh.md#6-目录之外的-ar--ar-来源筛查) 登记 Vlček 辐射复合路径、低温三体对照及仍缺的二体双电子复合。许可草稿与数据保存在本地的边界已对齐。 |
| 分段驱动合成基准 | 已验证 | 正序、零驱动、反序和半段拆分对照通过。定向 pytest 46 通过，五组历史正演精确匹配。 |
| 固定提交独立复审 | 已完成 | 修订候选 `68ec6c7` 通过全新只读复审，Critical 0 / Required 0 / Suggestion 0。独立复跑中性/离子网络测试 19 项通过。 |
| 后续科学准入 | 受阻 | 层次 D 继续 `BLOCKED`；需书面许可、低电荷复合来源与逐态速率核验 |

## V0.10-E 原子动力学数据体系与耦合模型准入

基线 `main@4630e16`，任务分支 `codex/v010e-argon-kinetics-admission`。[开发计划](tasks/plan.md#v010-e-原子动力学数据体系与耦合模型准入) **合并状态**：随 PR #38 合入 `main @ 64b911e`。

| 工作包 | 状态 | 验收 |
|---|---|---|
| V0.10-D 交付同步 | 已完成 | PR #37 已合并。主线常规 CI 与同一 SHA 的全量运行全部通过。 |
| 账本展示语义 | 已验证 | 独立模式可以通过组成约束，同时明确显示不满足或未校验准中性。 |
| 数据与映射审查 | 已完成 | [候选矩阵与态映射](docs/V010E_ARGON_KINETICS_ADMISSION.zh.md#2-态分辨映射审查报告) 含实际唯一、歧义和缺失样例。 |
| 速率验证与双电荷态设计 | 已验证 | 双电荷态合成解析和稳态对照通过。数据许可、低电荷复合及逐态映射仍在科学准入前。 |
| 固定提交复审 | 已完成 | 固定候选 `46bf91c` 全新独立只读复审通过，Critical 0 / Required 0 / Suggestion 0。295 项覆盖率回归、19 项架构守卫、23 项前端测试、7 项 Chromium 和五组正演对照通过。 |

## V0.10-D 物理约束计算闭环与动力学数据准备

基线 `main@2481610`，任务分支 `codex/v010d-physical-constraints`。[开发计划](tasks/plan.md#v010-d-物理约束计算闭环与动力学数据准备)

| 工作包 | 状态 | 验收 |
|---|---|---|
| P0 有数据环境回归 | 已验证 | 本机 NIST 线表覆盖 Ar 正演、仪器观测、温度扫描及三类冷重放。空气和真空连续谱均通过二倍积分辐亮度对照。五组历史正演精确匹配。 |
| P1 单参数扫描与账本约束 | 已验证 | 轴元数据和新扫描一致，独立轴仍可用，已存档运行沿原入口回放。 |
| P1 工作台交互与离子密度来源 | 已验证 | 可设置账本模式和总氩，用预检检查冲突，显示显式 Ar⁺ 和连续谱有效离子密度。 |
| P1 OPEN-ADAS 候选复查 | 已完成 | [候选登记](docs/V010A_ARII_DATA_AUDIT.zh.md) 区分 ADF04 态分辨数据、ADF07 电离通道和 ADF11 电荷态有效系数。 |
| P2 耦合 CR 实装准入 | 受阻 | 等待唯一态映射、独立速率核对及适用范围和许可确认。 |
| 本轮固定提交与交付 | 已完成并合并 | [PR #37](https://github.com/linkeyFuns/ArSpecTwin/pull/37) 合入 `main@4630e16`。本地覆盖率回归 276 项、架构守卫 19 项通过。主线 [常规 CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/50506724645) 与 [手动全量 CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/50510278250) 通过。未过滤 `full` 为 3579 通过、419 跳过、16 条警告。 |

## V0.10-C 层次 C 收尾与补强

基线 `feat/v010b-composition-closure @ 5280427`（PR #33/#34 未合并），任务分支 `feat/v010c-layer-c-closure`。验收见 [V0.10-C 开发计划](tasks/plan.md#v010-c-层次-c-收尾与补强2026-12-19) 与 [V0.10-C 说明](docs/V010C_LAYER_C_CLOSURE.zh.md)。**合并状态**：经负责人授权，PR #33（`25b0e4e`）→ PR #34（`17d8f7c`）→ PR #35（`b0f79a6`）按序合入 `main`；合并后 `main @ b0f79a6` push CI run 50493206936 全绿（full skipped）。

| 阶段 | 状态 | 证据或验收 |
|---|---|---|
| A 基线审计与范围确认 | 已完成 | 核对分支/PR/CI 与冻结指纹；负责人确认仅范围 A、S6 仅记录限制、堆叠分支、暂不合并。 |
| B 定义与证据等级归档 | 已完成 | V010C 文档记录层次 C 正式定义、证据身份（`simulation_assumption_only`，无 E4–E6）与 S6/S7。 |
| C 前端只读展示 | 已完成 | 共享只读面板接入源谱与观测结果；缺省/`null` 不显示；前端零科学计算；单测新增 4 项。 |
| D 测试与验收 | 已完成（两轮独立复审通过） | 前端 22 tests、lint 0/0、build、E2E 6（新增合成 UI 夹具用例）；Ruff、mypy 485、OpenAPI 一致、`arspectwin.verify`、覆盖率回归 216/52、19 项守卫 `failed: 0`、文档校验通过；raw/report 标记用例跳过已记录。 |
| E 复审与交付 | 已完成并合入 `main`（PR #35 merge commit `b0f79a6`） | 首轮固定提交 `b5c9cd6` 0/0/3、第二轮 `e5ced4c` 0/0/1（残余措辞已统一）；最终提交 CI run 50488388638 与文档提交 CI run 50490919437 全绿；PR #35 在 #34 合并后 base 改 `main` 并合并；未创建标签或发布。 |

## V0.10-B 受控总氩/电荷账本约束与独立布居显式化

基线 `feat/v010a-science-boundary @ a1e8332`（PR #33 未合并），任务分支 `feat/v010b-composition-closure`。验收见 [V0.10-B 开发计划](tasks/plan.md#v010-b-受控总氩电荷账本约束与独立布居显式化2026-12-19) 与 [V0.10-B 说明](docs/V010B_COMPOSITION_CLOSURE.zh.md)。**合并状态**：PR #33（`25b0e4e`）合并后 PR #34 base 改 `main` 并合并（merge commit `17d8f7c`），随后 PR #35 并入 `b0f79a6`。

| 阶段 | 状态 | 证据或验收 |
|---|---|---|
| A 范围界定与审计 | 已完成 | 复用 `BoltzmannNeutralGasPopulationSpec`、参数消费矩阵、预检与 `_CachedPhysicsEntry` 响应链；`tasks/plan.md` 登记验收与回滚。 |
| B 受控账本（层次 C） | 已完成（两轮独立复审通过） | `simulate/composition_closure.py` 代数账本；新增 `charge_balance_mode`（默认 `independent`，缺省不序列化）与可选 `total_argon_density_m3`；结构性校验与残差拒绝；`tests/test_v010b_composition_closure.py` 14 passed / 1 skipped。 |
| C 集成与响应 | 已完成 | 预检汇总账本违规；消费矩阵登记两项并细化电子密度规则；`composition_inventory` 透出 synthesize/observe；能力说明同步；OpenAPI 类型重生成。 |
| D 层次 B/A | 已完成 | 独立布居身份显式记录；缺省序列化兼容旧配置/归档；无新物理公式/速率。 |
| E 测试与验收 | 两轮独立复审通过（第二轮 0/0/2），已合入 `main`（PR #34 merge commit `17d8f7c`） | 新测试 14 passed / 1 skipped；相关回归 93 passed / 16 skipped；带覆盖率回归 216 passed / 52 skipped；19 项架构守卫 failed: 0；Ruff、mypy 485、依赖边界、OpenAPI、前端 lint/build/test/E2E、文档校验通过；首轮复审 4 Required + 5 Suggestion 已处置；合并前 CI run 50473233776 全绿（full skipped）。 |

## V0.10-A 科学计算边界修复与 Ar II 动力学模型开发准备

基线 `main@56befab`，工作分支 `feat/v010a-science-boundary`。验收见 [V0.10-A 开发计划](tasks/plan.md#v010-a-科学计算边界修复与-ar-ii-动力学模型开发准备2026-12-19)。**合并状态**：PR #33 已合入 `main`（merge commit `25b0e4e`），随后 #34/#35 依次并入至 `b0f79a6`。

| 阶段 | 状态 | 证据或验收 |
|---|---|---|
| A 基线审计与计划登记 | 已完成 | 核对 PR #30/#31/#32 已合并与 run 50453336089 四项 success；本地 `data/raw/`、`reports/` 为空；重建 Python 3.13 `.venv`；`tasks/plan.md` 登记验收与回滚。 |
| B 仪器 ILSF 坐标修复（P1） | 已完成（四轮独立复审通过） | 新增可选 `ilsf_fwhm_domain_nm` 物理波长定义域；后端窗口适配与前端 `editInstrument` 冻结原物理坐标，不改写来源与证据；`tests/test_v010a_ilsf_domain.py` 与前端行为测试；旧归档重放不改写。 |
| C Ar II 数据可用性审查（P1） | 已完成 | [V0.10-A Ar II 数据可用性审查](docs/V010A_ARII_DATA_AUDIT.zh.md)；`ARII-POP` 维持 `IN_PROGRESS`，`V04-W2`/`ARII-EXP` 维持 `BLOCKED`。 |
| D V0.10 模型扩展方案（P1） | 已完成 | [V0.10 科学模型扩展方案](docs/V010_MODEL_EXTENSION_PLAN.zh.md)；层次 A–D 设计、准中性边界、审批事项与 V0.10-B 准入。 |
| E 工程维护（P2） | 已完成 | 扫描轴/预检/执行语义核对；同步 V0.9.3 最终测试数量与 CI 警告记录；文档一致性检查。 |
| F 质量门禁与交付 | 已完成并合入 `main`（PR #33 merge commit `25b0e4e`） | Ruff/mypy/依赖边界/定向回归/19 项守卫/前端/文档校验/Chromium E2E 与固定提交独立复审（四轮，最终 Critical 0 / Required 0 / Suggestion 3）；PR #33 合并前 CI run 50467245465 全绿（full skipped）；详见 [V0.10-A 验收报告](docs/V010A_ACCEPTANCE_REPORT.zh.md)。 |

## V0.9.3 工作台正确性与复现

| 阶段 | 状态 | 证据或验收 |
|---|---|---|
| A 基线审计 | 已验证 | V0.9.2 固定为 `0246d5e`。后端 20 项和前端 7 项基线测试通过。 |
| B 正确性修复 | 已验证 | 活动证据与历史标定分离，异步计算和仪器保存绑定输入，扫描轴与算子消费规则共用。 |
| C 架构收敛 | 已验证 | 五工作区共享控制器，运行配置可恢复，统一清单显示扫描代码及数据摘要，删除两个无引用类型。 |
| D 本地测试与验证 | 已验证 | 带覆盖率回归 171 项、前端行为测试 16 项、Chromium 端到端 4 项及覆盖实测架构守卫 19 项通过。 |
| D 独立复审与远端检查 | 已合入 | 固定提交 `b0eb845` 独立复审 Critical 0 / Required 0 / Suggestion 0；[PR #31](https://github.com/linkeyFuns/ArSpecTwin/pull/31) 的 GitHub 检查 frontend / quality (3.12) / quality (3.13) 通过；`workflow_dispatch` 全量矩阵 run 50453336089 在 `ce43fb7` 上四项（quality 3.12/3.13、frontend、full）均 success（`full` 3546 passed, 414 skipped, 16 warnings）。 |
| E 交付 | 已合并 | 版本、变更记录与 [验收报告](docs/V093_WORKBENCH_ACCEPTANCE.zh.md) 已更新。[PR #31](https://github.com/linkeyFuns/ArSpecTwin/pull/31) 以 merge commit `ce43fb7` 合入 `main`（前置 [PR #30](https://github.com/linkeyFuns/ArSpecTwin/pull/30) → `ce4195a`）。 |

验收见 [V0.9.3 开发计划](tasks/plan.md#v093-工作台正确性与复现)。V0.9.3 交付基线为 [V0.9.2 PR #30](https://github.com/linkeyFuns/ArSpecTwin/pull/30) 的 `0246d5e`。

追加审查的两项必修已通过本地回归。真空仪器响应与标定保留原介质，扫描轴按现有宽波段求解约束与预检对齐。固定提交的独立复审和远端检查在 [PR #31](https://github.com/linkeyFuns/ArSpecTwin/pull/31) 登记。范围见 [下一轮计划](tasks/plan.md#v093-追加审查后的下一轮计划)。

**合并收口（2026-12-19）**：PR #30（V0.9.2）与 PR #31（V0.9.3）按顺序合并至 `main`（`ce4195a` → `ce43fb7`）；PR #30 上 3 处 Codex 复审发现（1×P1、2×P2）已在 V0.9.3 修复（`frontend/src/utils/instrumentEvidence.ts` 及共享状态 reducer）。`workflow_dispatch` 全量矩阵 run 50453336089 在 `ce43fb7` 上运行，结果 成功（`quality (3.12)`、`quality (3.13)`、`frontend`、`full` 四项均 success；`full` 任务 `3546 passed, 414 skipped, 16 warnings`）。V0.10 工程前提（两级基线整合、最终提交独立复审、GitHub 完整检查）与负责人决策项见 [本轮记录](tasks/todo.md)。

## V0.9.2 科学契约闭合与科研工作台验收整改

基线 `main@4dce0cc`（PR #29 已合并），工作分支 `refactor/v092-contract-and-capability-closure`。验收见 [开发计划](tasks/plan.md#v092-科学契约闭合与科研工作台验收整改2026-12-17)。

| 编号 | 优先级 | 状态 | 证据或验收 |
|---|---|---|---|
| C01 四级覆盖域与预检收敛 | P0 | DONE | `capability_registry.py` 拆分 `catalog_coverage_nm` / `executable_coverage_nm` / `validated_coverage_nm` / `diagnostic_coverage_nm`；Ar Boltzmann 可执行域严格对齐 190–1150 nm（`source_min_nm < 1100`、`source_max_nm > 200`），空气介质限制在 Peck–Reeder 185–1700 nm；`test_v092_p0_contract_closure.py` 覆盖 |
| C02 全 7 算子参数消费矩阵与透传修复 | P0 | DONE | 新增 `src/arspectwin/simulate/parameter_consumption.py` 并透出至 `/api/scene-lab/virtual/capabilities` 与预检；修复 M2 `wavelength_medium` / `photon_energy_convention` / `source_grid_points`、Ar/N₂ `lorentz_hwhm_m` / `max_rotational_quantum`、瞬态 CR `photon_energy_convention` 透传；未消费参数在预检拦截并同步 OpenAPI 生成类型 |
| C03 前端防竞态与仪器缓存失效 | P0 | DONE | `workbenchState.ts` 引入 `specRevision` / `instrumentRevision` 与异步请求序列守卫，丢弃过期/乱序响应；调整仪器或噪声/种子立即失效观测与兼容性结果且严格保留源谱缓存；`frontend/tests/workbench.behavior.test.ts` 6/6 通过 |
| C04 后端运行血缘完整性校验 | P0 | DONE | `backend/virtual_lab.py:_verify_parent_source_run` 强制校验 12 位 hex、纯物理源谱归档类型、SHA-256 归档完整性（409 拦截磁盘篡改）、源谱哈希与五元物理/数值身份匹配（422 拦截错配与不存在父运行） |
| C05 前端五大工作区科研编辑入口对账与恢复 | P1 | DONE | `ModelSpecForm.tsx` / `VirtualExperimentsWorkspace.tsx` / `AnalysisWorkspace.tsx` / `SystemWorkspace.tsx` / `SourceResultView.tsx` 补齐 7 类算子全参数编辑（Ar Boltzmann 展宽/连续谱/光程/光子能量/Ar II 模式切换，M2 `onset_policy`/线宽/网格/EEDF，N₂ 与 Ar/N₂ 线宽/`max_rotational_quantum`/光程，瞬态 CR 驱动/ODE 容差/轨迹摘要）、精细仪器参数与自定义配置保存/加载、多仪器扫描、共享光谱快速谱线识别及 7 算子消费矩阵 |
| C06 前端介质/源谱窗口与观测窗口同步 | P1 | DONE | `workbenchState.ts` 在切换 `wavelength_medium` 时自动同步仪器介质并给出 `syncNotice`；`SimulationWorkspace.tsx` 与 `VirtualExperimentsWorkspace.tsx` 展示源谱/仪器窗口失配告警并提供一键 `adapt-instrument-window` 适配（保留物理源谱缓存）；`frontend/tests/workbench.behavior.test.ts` 7/7 通过 |
| C07 ModelSpecForm 范围与四级覆盖域展示 | P1 | DONE | `ModelSpecForm.tsx` 动态按 `capability.executable_coverage_nm` 对齐波长输入上下界，完整展示目录/可执行/核验/诊断四级覆盖域及超核验域/空气 Peck–Reeder 色散告警；`SystemWorkspace.tsx` 能力表同步升级为四级覆盖列 |
| C08 VirtualLabService 与平铺遗留端点治理 | P1 | DONE | `backend/routers/scene_lab.py` 为 `/api/scene-lab/virtual/{check-compatibility,synthesize,observe}` 标注 OpenAPI `deprecated=True` 并附加 `Deprecation: true` / `X-ArSpecTwin-Deprecated-Endpoint` / `X-ArSpecTwin-Successor-Endpoint` / `X-ArSpecTwin-Sunset-Phase: V1.0.0` 响应头；`docs/v09_compatibility_registry.json` 登记退役计划；`test_v092_p1_governance_and_guards.py` 核验 |
| C09 架构守卫增补 C01–C04 回归拦截 | P1 | DONE | `scripts/check_architecture_compliance.py` 扩展至 19 项守卫（新增 `16_four_tier_coverage_domain_integrity`、`17_operator_parameter_consumption_matrix`、`18_parent_run_lineage_verification_guard`、`19_legacy_flat_endpoint_deprecation_governance`）并登记 V0.9.2 必选测试；实跑 `19/19 PASS` |
| C10 本地真实浏览器端到端验收 | P1 | DONE | 启动生产 `uvicorn backend.main:app` 托管 `frontend/dist`（`http://127.0.0.1:8192/`），真实浏览器完成五大工作区端到端闭环（四级覆盖、介质同步、源谱合成 `34a0d23a1bb6`、缓存命中观测 `7466c26bd62b` 含 `parent_run_id`、双轴扫描泄漏通过、快速谱线识别 10 峰、单线拟合、N₂ $T _ {\mathrm{rot}}$ 诊断、冷重放完全一致、45 条历史只读归档、`EXP-AR-v1.0.0` `PAUSED / BLOCKED` 与 7 算子矩阵）；服务端 25 条请求全 `200 OK`，0 控制台/网络报错 |
| C11 V0.9.2 验收报告与准入门禁结论 | P2 | DONE | 实测覆盖模式刷新 [19 项架构合规报告](docs/reports/architecture-compliance.md)（`19/19 PASS`，`coverage_mode=measured`）；交付 [V0.9.2 验收整改报告](docs/V092_ACCEPTANCE_REMEDIATION_REPORT.zh.md)（ $G _ {\mathrm{next,local}} = \mathrm{TRUE}$ ，总门禁待授权推送与远端 CI 合入）；同步 `docs/project_status.{zh,en}.md`、`docs/README.md`、`CHANGELOG.md` 与 `tasks/todo.md` |

## V0.9.1 全库架构收敛、科研能力统一与历史实现退役

基线 `main@b2ea473`，工作分支 `refactor/v091-architecture-consolidation`。验收见 [开发计划](tasks/plan.md#v091-全库架构收敛科研能力统一与历史实现退役)。

| 阶段 | 状态 | 证据或验收 |
|---|---|---|
| V09.1-A 全仓科研能力盘点与审计 | DONE | `8fd1ff1`：[能力总清单](docs/V091_SCIENTIFIC_CAPABILITY_INVENTORY.zh.md)、[重复实现审计](docs/V091_DUPLICATE_IMPLEMENTATION_AUDIT.zh.md)、[迁移与退役计划](docs/V091_MIGRATION_AND_RETIREMENT_PLAN.zh.md)（19 项科研能力、12 组重复映射、9 个分阶段提交路线） |
| V09.1-B ScientificModelSpec 权威化 | DONE | `2b1bf73`：`ScientificSynthesisRequest` / `ScientificObservationRequest`、`build_preset_scientific_spec` 10 模板、A1/A2/A3 与 `TabulatedEEDFSpec` 接入、`/api/scene-lab/virtual/spec/{check-compatibility,synthesize,observe}` 与 `test_v091_scientific_model_spec.py` |
| V09.1-C 科研计算入口统一 | DONE | `b46bed7`：`ScientificTaskRegistry` + `ScientificTaskDispatcher`（7 类独立求解器算子）、`WORKBENCH_OPERATIONS` ↔ FastAPI ↔ `workbench_cli` 11 条用例同源绑定与 `test_v091_task_registry_and_dispatch.py` |
| V09.1-D 科研能力迁移 | DONE | `a9b5522`：L1 `build_maxwellian_temperature_rate_selection` 去重、M2 源仓 / 瞬态 CR / Ar–N₂ 场景下沉至 `simulate/`、N₂ $T _ {\mathrm{rot}}$ 反演下沉至 `infer/molecular_recovery.py`、双轴扫描接 `ScientificModelSpec`、`virtual_lab.py` 零反向依赖与 `test_v091_scientific_regressions.py` |
| V09.1-E 前端彻底重构与历史只读接口 | DONE | `39803fc` + `89c8326`：统一只读版本化历史归档接口 `/api/history/archives/*`；前端收敛至严格五大工作区（`app/` + 5 `workspaces/` + 五层状态存储）、零物理换算、零阶段标签、`npm test` 4/4 行为测试通过 |
| V09.1-F 历史实现正式退役 | DONE | `cdb8a3a`：净删 22,116 行，永久退役 54 个历史前端文件、35 个旧后端路由/服务与 17 个旧 HTTP 测试；`backend/main.py` 仅挂载 5 个权威业务路由（36 活跃路由）；`scripts/check_forward_replay.py` 零 `backend.*` 依赖且 v03 5/5 精确复现 |
| V09.1-G 统一科研数据与运行管理 | DONE | `84888c2`：`backend/run_store.py` 交付 `UnifiedRunManifest`（`v091_run_manifest/1`）与 `GET /api/run/manifests/{kind}/{run_id}`，自动绑定纯物理源谱→虚拟观测 `parent_run_id` 血缘并保持仪器身份独立，不伪造 V0.9.1 前归档缺失字段 |
| V09.1-H 自动化架构守卫与全库验收 | DONE（待远端 CI） | 15 项 AST/路由/调用图/Schema/覆盖率架构守卫全通（[合规报告](docs/reports/v091-architecture-compliance.md)）；`ruff` 0 错、`mypy` 483 文件 0 错、`audit_package_imports` 483 模块 127 包边通过、前端 `lint/build/test` 通过、`verify_textbook.py` 0 错；本地数据 V09.1/V09/V08/backend 153 passed；CI 等价全量 3538 passed / 37 skipped / 359 deselected / 1 已知 Windows 回环偶发项（单独复跑 11 passed）；远端 GitHub Actions CI 待用户授权推送后核验 |

## V0.9 架构一致性与前端现代化

基线 `main@ffd51cc`，工作分支 `codex/v09-architecture`。验收见 [开发计划](tasks/plan.md#v09-架构一致性与前端现代化)。

| 阶段 | 状态 | 证据或验收 |
|---|---|---|
| V09-00 全仓审计 | DONE | [全仓审计](docs/V09_ARCHITECTURE_AUDIT.zh.md)、[前端审计](docs/V09_FRONTEND_AUDIT.zh.md)、[重复实现](docs/V09_DUPLICATE_IMPLEMENTATIONS.zh.md) |
| V09-01 后端入口 | DONE | 七类任务完成实际 REST、CLI 或批处理对照。独立运行的标识按各自归档校验。 |
| V09-02 数据契约 | DONE | 当前计算工作区使用生成类型、统一客户端和后端模型能力。原参数策略经等效输入复核。 |
| V09-03 前端信息架构 | DONE | 五个工作区本地构建通过。浏览器核验源谱跨页、参数扫描、归档发现与冷重放。 |
| V09-04 组件重构 | DONE | 四个重点页面分离表单、请求、结果与图表。受管产物归档在同一运行面板。 |
| V09-05 历史治理 | DONE | 18 个归档与兼容入口、73 项既有 REST 操作、196 条原 CLI 命令已登记并校验。 |
| V09-06 一致性 CI 与验收 | VERIFYING | 已修订两轮独立审查的必修项。112 项定向测试、十项架构检查以及浏览器扫描归档重放通过。完整回归、固定提交复审和 GitHub 矩阵待验收。 |

## V0.8-R8 遗留问题收敛

基线 `main@75e91d4`（PR #26 已合并，主线 CI 通过），当前分支 `codex/v08-r8-closure`。

| 工作包 | 状态 |
|---|---|
| Ar II 换算、显式温度与身份 | DONE |
| 有效域完整覆盖、预设校验、PMT 半通带 | DONE |
| 历史 SCC 守卫及五条跨入口对照 | DONE |
| CI、独立复审及开发准入 | 独立复审通过，合并与检查以 [PR #27](https://github.com/linkeyFuns/ArSpecTwin/pull/27) 为准 |

PR #25（`19a5d5b`，V0.8-H 统一源谱与基准，合并后主线 [CI #49482094503 通过](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49482094503)）、PR #24（`728f5e8`，V0.8-H 仪器契约）、PR #23（`7fb676c`，V0.8 虚拟仪器孪生）、PR #22（`cdb579e`，V07-A Stage 0）、PR #21（`9294f8e`，V0.7-D）、PR #20（`041e35f`，V0.7-B/C）与 PR #19（`9adcb7c`，V0.6）均已合并至 `main`。当前起冻结新增科研功能扩张，在分支 `refactor/v08-r-architecture-remediation`（基于独立审计基线 `chore/v08-r0-architecture-audit @ 7800595`）上推进 **V0.8-R 系统架构整顿（R0–R7）**，R0 审计总报告见 [V0.8-R0 架构基线审计报告](docs/V08R0_ARCHITECTURE_BASELINE_AUDIT.zh.md)，整顿验收报告见 [V0.8-R 准入报告](docs/V08R_REMEDIATION_ADMISSION_REPORT.zh.md)。
V0.8 交付见 [V0.8 虚拟仪器孪生报告](docs/V08_VIRTUAL_INSTRUMENT_TWIN.zh.md)，V07-A Stage 0 离线核验见 [Stage 0 报告](docs/V07A_STAGE0_SR430_INTAKE.zh.md)，V0.7-D 交付见 [V0.7-D 科学验证报告](docs/V07D_SCIENTIFIC_VALIDATION.zh.md)，V0.7 交付见 [瞬态 CR 与 N₂ SPS 交付](docs/V07_TRANSIENT_AND_N2_SPS.zh.md)，V0.6 交付见 [V0.6-A 科学诊断引擎](docs/V06A_DIAGNOSTICS_ENGINE.zh.md) 与 [HiPIMS 瞬态预研](docs/V06B_HIPIMS_TRANSIENT_PRESTUDY.zh.md)，V0.5 交付见 [统一正演交付](docs/V05_FORWARD_ENGINE.zh.md)、[数值收敛报告](docs/V05_GRID_BENCHMARK.zh.md) 与 [共用出射谱与观测](docs/V05B_OBSERVATION.zh.md)，历史交付见 [V0.4 交接](docs/V04_DELIVERY.zh.md)。
验收条件见 [计划](tasks/plan.md)，实测细节见 [逐轮记录](tasks/todo.md)。
历史任务视图可用 `git show 620757d:TASKS.md` 查阅。
V0.6 / V0.7 / V0.8-R 为研发与整顿阶段，软件包正式版本元数据保持 `0.2.0`（不得自动修改版本号）；`V07-A` Stage 1–3 继续 `PAUSED / BLOCKED`。

> **验证层级严格区分**：本表各项 `DONE` 仅指该工作包达到自身软件/数值/合成/审计验收条件，严格区分六类独立状态：
> (1) 软件实现完成；(2) 数值验证完成（解析/独立数值对照）；(3) 合成反演完成（E3 同/跨模型合成闭环）；(4) 科学模型适用性验证（模型近似边界与失配域）；(5) 真实仪器标定（E4，Andor+PMT+SR430 同域标定）；(6) 独立放电实验验证（E5–E6，独立留出实测）。E4 标定不得自动晋升为 E5 实验验证。

## V0.8-R 系统架构整顿（R0–R7，PR #26 已合并）

| 编号 | 阶段主题 | 状态 | 主要问题与验收门禁 |
|---|---|---|---|
| V08-R0 | 架构基线对齐与现状审计 | DONE | `7800595` 独立只读审查 `G-R0 PASS`（Critical 0 / Required 0 / Suggestion 3）；交付 [R0 审计报告](docs/V08R0_ARCHITECTURE_BASELINE_AUDIT.zh.md) 与 6 份机读清单（`139,830` 字节 `< 1 MB`） |
| V08-R1 | 科学分类与参数语义 | DONE | `6cced59` 落实负责人裁决 D-R1-01/02/03，交付 `scientific_spec.py`、[物理量字典](docs/PHYSICAL_QUANTITY_DICTIONARY.zh.md) 与 [ADR-0029](docs/decisions/ADR-0029-scientific-model-taxonomy-and-presets.md)，闭合 A01/A03/A04/A13（`G-R1`） |
| V08-R2 | 科学能力及覆盖范围 | DONE | `bed7cab` 交付 `capability_registry.py`、`/api/scene-lab/virtual/{capabilities,check-compatibility}` 与前置 $\Omega _ {\mathrm{valid}}$ 门禁，闭合 A05（`G-R2`） |
| V08-R3 | 层间科学数据契约 | DONE | `770c734` 交付无仪器 `SourceSynthesisSpec`、`layer_contracts.py`（五类身份与五域波段）并透出光子能量约定，闭合 A02/A06/A08/A09/A14（`G-R3`） |
| V08-R4 | 权威计算入口与依赖守卫 | DONE | `a9ef7e5` 交付 `authoritative_entries.py` 跨入口逐位等价测试与升级版 L0–L6 依赖守卫（0 新增包边、`127` 包边），闭合 A07/A11（`G-R4`） |
| V08-R5 | 科研产物及历史兼容 | DONE | `69c1e61` 交付无仪器纯物理独立归档（`save_artifacts=True`）、防篡改 409 校验与 `POST /runs/{run_id}/replay` 冷重放，闭合 A08/A09（`G-R5`） |
| V08-R6 | 前端工作台收敛 | DONE | `692d93e` 按科研任务重组 `App.tsx` 三大分组（隔离历史浏览器、默认首页切至 `sceneLab`）并同步 `VirtualInstrumentLab.tsx` 参数与归档，闭合 A10/A14（`G-R6`） |
| V08-R7 | 全仓验收与文档收口 | DONE | 交付 [V0.8-R 准入报告](docs/V08R_REMEDIATION_ADMISSION_REPORT.zh.md)；首轮独立复审（`722132f`）5 项 Required + 5 项 Suggestion 于 `9af26ac` 全部闭环，二轮独立只读复审（`9af26ac`）判定 **`G-R7 PASS`（Critical 0 / Required 0 / Suggestion 3）**， $G _ {\mathrm{next}} = \mathrm{TRUE}$ |

## V0.8-H 科学契约与工作台收敛（已随 PR #24 / #25 合入 `main @ 19a5d5b`）

| 编号 | 工作包 | 状态 | 当前证据或验收入口 |
|---|---|---|---|
| V08-H01 | 仪器参数消费、单位与适用域 | VERIFYING | 已合入 `main @ 19a5d5b`（[参数消费矩阵](docs/V08H_INSTRUMENT_CONTRACT.zh.md)）；新审计发现的 A01–A14 统一转入 `V0.8-R` 跟踪 |
| V08-H02 | 统一光谱响应核 | VERIFYING | 已合入 `main @ 19a5d5b`；稳态扫描对账和变宽阵列混线解析像素积分通过，纳入 `V0.8-R` 回归基线 |
| V08-H03 | 瞬态观测精度与探测器链 | VERIFYING | 已合入 `main @ 19a5d5b`；ICCD/PMT 门积分通过解析比值检查；五域波段绑定（A09）转入 `V08-R3/R5` |
| V08-H04 | 统一工作台物理模型接入 | VERIFYING | 已合入 `main @ 19a5d5b`；A01/A03/A04/A06/A13/A14 科学分类与参数消费问题转入 `V08-R1/R3` |
| V08-H05 | 科研身份与缓存失效 | VERIFYING | 已合入 `main @ 19a5d5b`；五类身份细分与 A03 哈希/计算背离转入 `V08-R1/R3` |
| V08-H06 | 完整科研产物与重放 | VERIFYING | 已合入 `main @ 19a5d5b`；纯物理无仪器独立落盘与重放（A08）转入 `V08-R5` |
| V08-H07 | 版本化批量实验治理 | VERIFYING | 已合入 `main @ 19a5d5b`；PR #25 已补齐队列角色身份校验，纳入 `V0.8-R` 基线 |
| V08-H08 | 正式物理机器学习基准 | VERIFYING | 已合入 `main @ 19a5d5b`；三个学习候选均未通过全部科学准入条件，维持未准入状态 |

## V0.8 工作包（参数化虚拟仪器孪生：理论与实验分离）

| 编号 | 工作包 | 状态 | 验收依据与映射 |
|---|---|---|---|
| V08-A | 物理层与仪器层解耦审计 | DONE | 审计全部正演与后端调用链并建立能力矩阵（见 [V0.8 报告](docs/V08_VIRTUAL_INSTRUMENT_TWIN.zh.md) §1）；确认源谱、稳态/瞬态契约与冻结 `contract_v2.py` 边界，保持五组历史正演精确匹配 |
| V08-B | 参数化虚拟仪器组件库与执行器 | DONE | 交付 `instrument/virtual_twin.py` 与 `simulate/virtual_observation.py`：支持无仪器理想谱、阵列光谱仪、扫描单色仪、PMT+MCS 瞬态与自适应网格/光电子级噪声放大 ICCD 门控；拦截非法组件与稳态/瞬态混用 |
| V08-C | 统一仪器参数契约与路径 B 物理推导 | DONE | 实现 `TrackedParameter`（19 项参数全覆盖溯源、禁 `bool` 强转）、`ideal`/`parametric`/`calibrated` 模式隔离、路径 B 光栅物理推导（`physics_estimated`）及可选 SR-500i 硬件档案加载（不编造出射狭缝） |
| V08-D | 统一虚拟光谱实验室（前后端与浏览器实跑） | DONE | 交付 `backend/virtual_lab.py`、`/api/scene-lab/virtual/*` 与 `VirtualInstrumentLab.tsx`（集成于 `SceneLab.tsx`）：支持关闭仪器、缓存复用零重算动力学、路径 B 推导与 JSON 配置保存/重放；本地回环浏览器 E2E 零报错通过 |
| V08-E | 双轴批量虚拟实验与泄漏审计 | DONE | 交付 `datasets/virtual_experiment_sweep.py`：物理状态 × 虚拟仪器双轴扫描，单组物理单次合成复用，按 `physical_group_id` 严格分组切分并验证跨仪器泄漏拦截 |
| V08-F | 虚拟仪器敏感性分析（六类可执行案例） | DONE | 交付 `identifiability/virtual_instrument_sensitivity.py`：覆盖分辨率混线、响应倾斜 $T _ {\mathrm{exc}}$ 偏差、时间门宽信息损失、噪声精度、仪器–等离子体耦合方差膨胀与波段 Fisher 信息量对比 |
| V08-G | 仪器条件化机器学习基准 | DONE | 扩展 `datasets/v08_ml_benchmark.py`：新增传统反演 vs 仪器盲 Ridge vs 仪器条件化 Ridge + 物理流形残差拒诊基准（独立校准集、确定性哈希），定量验证跨仪器泛化与失配主动拒诊 |

## V0.7-D 工作包（科学验证、瞬态精度与多物种系统收敛）

| 编号 | 工作包 | 状态 | 验收依据与映射 |
|---|---|---|---|
| V07-D01 | 综合验收与文档收口 | DONE | 已核验 PR #19（`9adcb7c`，CI `49091583336`）、PR #20（`041e35f`，CI `49095240460`）、冻结 `contract_v2.py` blob `7a450905...` 与五组历史正演；将 V05-08 映射至 V07-C/V07-D04；明确六类验证层级，保持 `0.2.0` |
| V07-D02 | 实验验证声明门禁 | DONE | 已交付 `infer/validation_gate.py` 并接入 `unified_problem.py`，直接复用 EXP-AR `HumanReviewRecord` 与 `DatasetRole`，强核验实存审批文件/哈希/模型与观测摘要/代码版本/标定域与留出角色，严格隔离 E4 与 E5–E6；0 新增包边/环，定向通过 |
| V07-D03 | 瞬态 CR 与门控观测精度 | DONE | 升级 `transient_cr.py`（暴露 `drive_knots_s` / `ode_step_times_s`）与 `transient_sr430.py`（拐点切分自适应细分 + 有界连续寻峰 + 抖动尾截断与全协方差定律额外方差/箱间协方差）；`Radau`/`BDF`、节点间窄峰拦截与抖动协方差定向通过 |
| V07-D04 | N₂ 分子光谱科学验证 | DONE | 补全 `n2_sps_v0_minimal_v0.1.0.yaml` 原文献表号/页码/离心畸变审计；交付 `spectra/molecular_n2_reference.py`（精确 3×3 $^3\Pi$ 中间耦合哈密顿量与 Wigner 3-j 线强），多分辨率跨模型反演将 Hund (b) 适用域修正为 `FWHM >= 0.25 nm` |
| V07-D05 | Ar/N₂ 多物种场景 | DONE | 交付 `simulate/multispecies_scene.py` 光学薄给定布居 Ar I + N₂ SPS 叠加场景，显式标注非耦合动力学、拒绝自吸收与耦合动力学，验证双仪器线性加和性与 357.66 nm 混线审计 |
| V07-D06 | 瞬态与分子光谱工作台 | DONE | 交付薄后端 `/api/workbench-v07/*` 与独立 React 面板 `TransientMolecularWorkbench.tsx`（N₂ 分子带/ $T _ {\mathrm{rot}}$ 、Ar/N₂ 混合谱、HiPIMS 驱动/4p vs QSS/2-D SR430 热图与 EEDF 拒绝拦截），本地回环浏览器实跑 E2E 零报错通过 |
| V07-D07 | 诊断鲁棒性与模型失配 | DONE | 交付 `infer/mismatch_diagnostics.py` 可机读拒绝判定器与八轴独立模型失配基准（网格、线型、频移、响应倾斜、未知混线、原子数据扰动、N₂ 精细结构、瞬态误用稳态），量化偏差、覆盖率失效与隐匿型共线偏差 |
| V07-D08 | 工程复杂度审计与 V07-A/V0.8 准备 | DONE | 抽离 `validation_gate.py`、去重 Gaussian 白化、中心化 Lagrange 峰位插值、独立工作台模块保持 `123` 包边与 0 新增环；交付 [V0.7-D 科学验证报告](docs/V07D_SCIENTIFIC_VALIDATION.zh.md)（含 V07-A `BLOCKED` 方案与 V0.8 八项基准） |
| V07-A-S0 | 真实 SR430 离线只读适配与实采核验（Stage 0） | DONE | 已通过 PR #22（`cdb579e`，主线 CI `#49230710760` 通过）合入 `main`；保留离线适配器、站点档案与科学审批契约作为可选实测接口 |
| V07-A | 真实仪器标定与独立放电观测（Stage 1–3） | PAUSED / BLOCKED | 负责人暂缓真实实验室联机与实测主线（战略转向通用理论模拟与参数化虚拟仪器孪生）；保留既有审批与门禁，缺同域实测维持 `BLOCKED`，不阻塞 V0.8 |
| V0.8-PREP | 物理约束机器学习基准准备 | DONE | 已交付可执行八项准入基准评估器 `datasets/v08_ml_benchmark.py`（传统参考、零泄漏分组留出、OOD、仪器变化、模型失配、覆盖率、主动拒诊、来源可溯）；本轮未开展无约束大规模训练 |

## V0.6 工作包（统一动力学正演与科学诊断引擎）

| 编号 | 工作包 | 状态 | 验收依据与映射 |
|---|---|---|---|
| V06-00 | 主线验收与任务收口 | DONE | 已核验 PR #17 (`84ffde6`)、PR #18 (`0445dad`) 与最新 `main` CI (`49069580430`)、冻结契约、五组历史正演与门禁；已同步状态文档并映射 V05-06/V05-07 |
| V06-01 | M2 与 EEDF 统一源谱接入 | DONE | Maxwellian M2 与非 Maxwellian EEDF 15 态 CR 源谱与仪器解耦接入 `SceneSpectrum`，同一出射谱分别进入阵列与 SR430；保留双能隙与 `unreviewed`；19 项定向与五组历史正演通过 |
| V06-02 | 统一反演问题契约 | DONE | 已交付 `unified_problem.py`，区分正演身份、原生阵列/SR430 观测、参数变换、似然语义门禁与验证声明；复用 WLS/MAP/多初值，4 项定向通过且 0 新增包边 |
| V06-03 | 谱线识别与光谱特征 | DONE | 已交付 `line_identification.py`，核对 3319 源行与 735 条可计算跃迁，支持峰检、跨介质/Observed-Ritz 匹配、缺 A 线识别候选、混叠与分支比；3 项定向通过 |
| V06-04 | 合成参数反演闭环 | DONE | 已交付 `scene_recovery.py`，覆盖光学薄 Ar I 无噪/含噪掩码反演、低计数 SR430 Poisson MLE、 $(n_\mathrm{Ar}, L)$ 不可辨识案例与 M2 CR 反演；4 项定向通过 |
| V06-05 | 灵敏度与可辨识性 | DONE | 已交付 `scene_identifiability.py`，复用 Fisher/SVD 诊断 $(n_\mathrm{Ar}, L)$ 秩亏方向及精细/粗糙分辨率与单线/三线波段对比，附局部性警示 |
| V06-06 | 不确定度分析 | DONE | 已交付 `uncertainty.py`，实现六类可分离不确定度账本、线性误差传播与播种 Monte Carlo 交叉核对，缺失项严标 `unknown`；3 项定向通过 |
| V06-07 | 虚拟实验设计 | DONE | 已交付 `experiment_design.py`，在同一合成 Ar I 状态下比较波段、分辨率、饱和、混线与 SR430 扫描的 Fisher D-最优性与相对不确定度，明确标示非真实仪器操作建议；1 项定向通过 |
| V06-08 | 多条件参数扫描与版本化合成数据集 | DONE | 已交付 `datasets/synthetic_sweep.py`，实现单组单合成、原生阵列/SR430 分离、原子写入与防篡改校验重放 |
| V06-09 | 物理条件分组留出与数据泄漏检查 | DONE | 已交付 `datasets/leakage_audit.py`，独立审计组 ID、出射谱摘要、参数近重复、观测数组内容重叠、空开发集及外推覆盖；3 项定向通过且 0 禁止依赖边 |
| V06-10 | 诊断结果可视化与统一科研工作台 | DONE | 已交付薄 REST 服务 `/api/diagnostics/*`（含 `receipt.json` 与符号链接拒绝）与 React `DiagnosticsWorkbench` 面板，展示观测/拟合谱、白化残差、Fisher 相关性、六类不确定度、虚拟设计与谱线识别；后端 HTTP/安全测试与前端 lint/build 通过 |
| V06-11 | HiPIMS 瞬态动力学预研 | DONE | 已交付 `kinetics/relaxation_timescales.py` 与 [HiPIMS 瞬态预研报告](docs/V06B_HIPIMS_TRANSIENT_PRESTUDY.zh.md)，定量区分稳态 SR430 分箱与瞬态光谱并实测 15 态刚性尺度与门控展宽，3 项定向通过，不建空壳求解器 |

## V0.7 工作包（HiPIMS 刚性瞬态 CR 与 N₂ 第二正系分子带闭环）

| 编号 | 工作包 | 状态 | 验收依据与映射 |
|---|---|---|---|
| V07-00 | V0.6 PR #19 CI 与主线合入 | DONE | PR #19 通过 GitHub Actions CI（`frontend`、`quality 3.12`、`quality 3.13`）并以 `9adcb7c` 合入 `main` |
| V07-B | HiPIMS 刚性瞬态 CR 与有限门控 SR430 | DONE | 已交付 `kinetics/transient_cr.py`（`Radau`/`BDF` + 解析 Jacobian + 守恒/非负门禁）与 `simulate/transient_sr430.py`（有限门控、触发延迟/抖动与瞬时峰值线性上限拦截）；2/15 态 `expm`、稳态极限与脉冲滞后 3 项定向通过 |
| V07-C | N₂ 第二正系数据核查与最小闭环 | DONE | 已核查 Huber–Herzberg / NIST WebBook 与 Gilmore (1992) 公开常数并登记 `configs/models/n2_sps_v0_minimal_v0.1.0.yaml`；交付 `spectra/molecular_n2_sps.py`（`SpectrumV2`、双仪器观测与含噪 $T_\mathrm{rot}$ 反演闭环），3 项定向通过且 0 新增包边 |

## 历史与长期门禁工作包

| 编号 | 工作包 | 状态 | 验收依据 |
|---|---|---|---|
| AR-FULL-COVERAGE | Ar I / Ar II 源表盘点与逐线导出 | DONE | 2395 个源行与哈希对账，原波段 628 个跃迁 ID 匹配 |
| AR-FULL-THIN | 扩展波段薄谱线积分 | DONE | 本地计算 724 条线，含 Ar I 原波段外 96 条；五组历史正演精确匹配 |
| AR-FULL-PIXEL | 真空谱线形状与像素预测 | DONE | 双物种合成对照通过；本机 Ar I 80–110 nm、2025–2405 nm 分别 6、10 条线到像素闭环 |
| AR-FULL-VAC | 两种电荷态全真空源表与扩展仪器验收 | DONE | 3319 行与馆藏统计对账；45–7000 nm 合成预测覆盖 735 条可计算线，另有短波及红外端设窗复验 |
| PR16-REVIEW | 独立审查 Required 修复与合并门禁 | DONE | 四项 Required 闭环，PR #16 已合并；合并后主线 CI 通过 |
| V05-00 | V0.5 接管与历史基准复验 | DONE | 主线 CI、源表、工程门禁已核。恢复旧 M2 网格后五组历史结果精确匹配。 |
| V05-01 | 统一正演场景 | DONE | M2、给定 Ar II 布居和全真空入口已接入。五组重放精确匹配，独立复审 0 Critical、0 Required。 |
| V05-02 | 全真空谱正演整合 | DONE | 735 条线、旧 628 个 ID、三个窗口的 12 份产物已核，平板路径本地通过。 |
| V05-03 | 数值网格和收敛 | DONE | 7 个合成算例、5 种网格、独立像素参考、EEDF 回归和资源预算已验证。 |
| V05-CI | 分支综合验收 | DONE | PR #17 已以 `84ffde6` 合并至 `main`，合并后主线 [CI #47](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49064291794) 通过（Python 3.12/3.13、前端通过；历史首轮 CI 见 [48978721863](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/48978721863)）。 |
| V05-03B | 数值精度分项治理 | DONE | 7 场景 × 5 网格，独立峰宽与弱线参考，零值及低计数测试 |
| V05-04A | 统一阵列与扫描观测契约 | DONE | 共用出射谱与独立观测配置，各自保留原坐标、计数和统计契约 |
| V05-04B | SR430 共用场景接入 | DONE | 同一谱双算子，与独立分段积分核对并覆盖参数和标定拒绝 |
| V05-04C | 源谱窗口与仪器边界 | DONE | 有限窗口、窗外线翼、串入及统一像素上的分段加和对照 |
| V05-05A | 虚拟光谱实验室 | DONE | 真空场景配置、7 套典型仪器预设、完整阵列/SR430 硬件参数、导出防篡改与全栈验证 |
| V05B-CI | V0.5-B 综合验收 | DONE | PR #18 已以 `0445dad` 合并至 `main`，合并后主线 [CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49069580430) 通过（代码头 `2f22e67` 独立复审 0 Critical、0 Required；PR CI #49/#50 通过）。 |
| V05-06 | 合成诊断、可辨识性与不确定度 | MAPPED | 已映射为 V06-02 至 V06-07（见上表） |
| V05-07 | 版本化合成数据集与分组留出 | MAPPED | 已映射为 V06-08 至 V06-09（见上表） |
| V05-08 | N₂ 第二正系分子光谱 | MAPPED | 已映射为 V07-C 与 V07-D04 / V07-D05（见上表） |
| V03-A | 实测依赖、能力与开发标准 | DONE | 基线、静态图、规约、文档和路线同步 |
| V03-B | 公共工具和反向依赖治理 | DONE | 字节、路径、锁行为及兼容导入对照 |
| V03-C | 三条链共享正演调用入口 | DONE | 模型分别运行，经现有业务入口调用 |
| V03-D | 宽波段科学编排迁入计算包 | DONE | 公开输入逐数组及账本等值，API 继续通过 |
| V03-E | 布居语义与一致性 | DONE | 明确部分布居及体密度、柱密度和归一化边界 |
| V03-F | 仪器和实验准备 | DONE | 实现、所需实测和验收证据逐项映射 |
| V03-G | 外部预处理数据边界 | DONE | 按实际 `spectra-platform` 契约设计本地接入 |
| V03-H | 回归与交付 | DONE | [交付报告](docs/V03_DELIVERY.zh.md)：394 项定向通过、五组逐字节对照、旧产物与启动核验 |
| V03-FWD | 光谱与仪器依赖拆分 | DONE | 122 项定向通过，D6 确定性产物与五组正演重放一致，147 个既有 D6 目录通过复验 |
| V03-CAL | 实验预处理与仪器校准边界 | DONE | 105 项定向通过，双向依赖解除，10 份产物逐字节一致，五组正演完全匹配 |
| V03-PIN | 固化并复验 V0.3 | DONE | `5409604` 与 `f43c3d3`；本机一键验证、依赖守卫和五组正演重放通过 |
| V03-REG | CI 筛选回归 | DONE | PR #15 和合并后主线常规 CI 通过；回环 26 项及原失败组四轮通过，历史连接中止未复现 |
| EXP-AR-SR430-A | 扫描数据来源核查 | DONE | 811.531 nm 灯谱计数与峰位已重算，波长表匹配，历史暗谱止于 700 nm |
| EXP-AR-SR430-B | 扫描导入与逐点原始计数对账 | DONE | 三份实采 CSV 共 183 点通过导入；来源校验与残差方向通过合成闭环 |
| EXP-AR-SR430 | 首个扫描型仪器离线重放 | BLOCKED | 待同域标定、匹配暗测、独立观测及据此生成的计数预测 |
| AR-DISCHARGE | Ar I 和 Ar II 放电正演 | DONE | DCMS 与 HiPIMS 峰值各生成 628 条线，两份短曝光运行独立复验且无饱和，实验接口通过 HTTP 核对 |
| ARII-SRC | Ar II 源表与谱坐标基线 | DONE | NIST ASD 本地导出哈希匹配，80 个能级、296 条跃迁通过逐线能量核对 |
| ARII-REF | Ar II 同上能级薄谱参考 | DONE | `9e3c398` 固定计算；逐线积分和分支关系对账，JSON 与 NPZ 字节可复现 |
| ARII-REVIEW | Ar II 源表与混线敏感性 | DONE | T926/L11520 与原文表 3 对账，检出 412.96820 nm 未定线强的邻线 |
| ARII-POP | Ar II 离子布居与阵列计数 | IN_PROGRESS | 给定布居闭环已验证，真实态分辨布居与速率对应待审查 |
| ARII-EXP | Ar II 独立放电实测验收 | BLOCKED | 两线附近的合格同配置标定、计数链与独立放电观测待取得 |
| C1 | 光谱单位与介质 | IN_PROGRESS | C1-1 至 C1-9 已有历史验收，更多生产边界待审核 |
| B4 / C751 | 候选 BSR 阈值与通道适用性 | BLOCKED | 独立数据及人工物理审查 |
| B5 | 冻结产物绝对路径迁移 | BLOCKED | 证据身份迁移方案与人工确认 |
| EEDF-PHYS | 对照两种能隙口径与近阈值物理 | BLOCKED | 来源适用域与人工审查 |
| EXP-AR | 实验接入与标定 | BLOCKED | 真实标定、测量、空白及独立评估 |
| V03-REL | 许可证声明冲突 | BLOCKED | 负责人确认包与仓库授权，详见基线 |

## V0.4 工作包

`DONE` 表示工作包达到自身验收条件。阶段证据和实验审批另列，旧表中的 `VERIFIED` 按已有验收归入 `DONE`。验收执行中的工作包用 `VERIFYING`。

| 编号 | 工作包 | 状态 | 当前验收范围 |
|---|---|---|---|
| V04-W0 | V0.3 验收收口 | DONE | PR 与主线常规 CI 通过，五组历史案例精确匹配，新增守卫本地通过，回环历史异常未复现 |
| V04-W1 | 物理状态与布居契约 | DONE | 三条正演适配发射/吸收视图，48 项定向通过，五组精确重放，宽波段收支与 4s 敏感性已记录 |
| V04-W2 | Ar II 布居与动力学 | BLOCKED | 外部布居及粒子/电荷收支已验证，映射表已交付；目标态可靠动力学数据待审查 |
| V04-W3 | SR430 扫描预测 | DONE | 合成正演到原始计数对账，46 项定向通过；真实标定门禁继续生效 |
| V04-W4 | 811 nm 真实标定 | BLOCKED | 灯谱已复算，执行方案、留出和入库步骤已交付；同域标定、独立放电观测及审核待取得 |
| V04-W5 | EEDF 审查与正演 | DONE | 双口径与敏感性对照，15 态经统一正演到谱与计数；29 项定向通过，科学审核仍独立 |
| V04-W6 | 跨仓库交换 | DONE | 上游和本机三点逐字段对账，40 项定向通过，EXP-AR 保持独立 |
| V04-W7 | 综合验收与交接 | DONE | 181 项定向、94 项后端、五组重放、168 份 D6 与四份宽波段产物复验 |
## 2026-12-23 二次独立复审轻量收尾（接 `68cafc5`）

对 `68cafc5` 的独立只读复审确认主体修复闭合、计算检查点声明诚实，并提出 3 项低成本 Required：报告 ATM-07 精度通过率 6 行手工转录错误、`accuracy` 代码缺少显式 converged/满秩条件、图 2 色标标题超出右边界。已完成：报告精度列改为由权威 CSV 直接生成并脚本逐行比对通过（C1=29%、C2=26%、C3=0%、C4=44%、C5=27%、C6=28%），更正 `verdict_reliable_rate` 与 `gate_accept_rate` 本批逐行相等的说明；`run_atm07_mismatch_uncertainty.py` 显式加入 converged 与满秩判断后重跑 run `f2e3d4c5b6a7`，全部 3 个 CSV 与旧 run 逐字节一致；ATM-03R/05 以 POSIX `.as_posix()` 路径重跑为 `f1e2d3c4b5a6` 与 `a1b2c3d4e5f6`（后者 CSV 与旧 run 逐字节一致）；图 2 色标标签移至色标下方居中、右热图右界收至 0.75 留足间距并加底纹图例，15 图统一启用保存前文字画布包围盒断言（新增单测负例）后生成最终图稿 run `f8e9f0a1b2c3`（15 幅宽均 150.0 mm，Read 复核图 2 原图与总览通过）；重放脚本在图稿失败时中止并写 failure.json；S2 相关 JSON 路径无反斜杠残留。门禁复跑通过（Ruff、pytest、19 架构守卫、教材/GFM）。

## 2026-12-24 ADH-01—08 Atomic Data Hub v1.0

- [x] ADH-01—08：新增轻量 Atomic Data Hub 包 `src/arspectwin/atomic/data_hub/`（Source Registry、Adapters/Models、Catalog、QualityGate、受控 FAC Backend、GapAnalyzer、DatasetBuilder、Workbench/CLI）与验收脚本 `scripts/run_adh01_08_atomic_data_hub.py`，运行 `ca800225ad2b`；跟踪摘要 `docs/ADH_01_08_ATOMIC_DATA_HUB_SUMMARY.json`、目录元数据快照 `docs/ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json`、报告 `docs/ADH_01_08_ATOMIC_DATA_HUB_REPORT.zh.md`。
- [x] 资产目录 24 条：17 个既有资产 + 5 个既有 FAC/派生/CR 基线 + 2 个新受控 FAC 候选；质量状态 research_usable=7 / pending_verification=16 / rejected_conflict=1（LXCat 4s-mixing 1s3 能量网格非严格递增，保留原始未修复）；全部 `production_admission=false`；本地 catalog `data/catalog/atomic_data_hub_catalog.json` 可查询。
- [x] 链 A：53 态基线由 `AtomicKineticDataset` 经既有 `RateProcess/assemble_rate_matrix/solve_population` 复现，53 levels/122 transitions/1368 kinetic processes（合计 1490），布居最大相对差 5.61e-10、分数差 2.35e-11、300—900 nm 合成谱相对差 4.77e-7；strict 模式拒绝，research_scenario 模式冻结 13 资产哈希与清单校验和。
- [x] 链 B：真实 WSL FAC 1.1.5 任务 `adh_gap_ar2_4d4f_ci`（退出码 0，产物本地 `outputs/adh01-08/fac/adh_gap_ar2_4d4f_ci_51886a3b07ca/`）：121 levels 与既有 AKD-33 一致、504 rate blocks 全部匹配（最大相对差 1.96e-4），非负有限；研究候选入库（pending_verification/C_candidate）；2 eV CR 情景 ArI/II/III=0.35104/0.61807/0.03088，对比基线 0.34709/0.61111/0.04180；绝对 .cir 单位仍未批准。
- [x] 链 C：真实 WSL FAC RR 试点 `adh_gap_ar2_rr_ar1`（退出码 0，产物本地 `outputs/adh01-08/fac/adh_gap_ar2_rr_ar1_c4cedc488d4c/`）：8 RR blocks，2 eV 简并加权 RR=2.1955e-19 m3/s；ADF11 ACD stage1=6.799e-20（3.23×），NIFS Milne 代理 1.959—3.919e-20（5.60—11.21×）；无 DRTable，缺 DR/级联/高束缚态，FAC 结构阈值 14.525/14.707 eV 低于 NIST 15.7596 eV；候选 pending，缺口仍 OPEN。
- [x] 缺口 P0/P1 矩阵、替代方案与受控 FAC 配置生成（不生成任意参数化速率）；DR/级联仍显式不支持；`pytest tests/test_adh_atomic_data_hub.py -q` 7 passed（另 `test_akd47_56_unified_closure.py` 2 passed）；Ruff、mypy data_hub、verify_textbook 通过；独立审查 OPEN_PENDING，未提交/未推送。

## 2026-12-24 ADH-09 Ar I 4s/4p 缺口跟验

- [x] ADH-09：真实 WSL FAC 任务 `adh_gap_ar1_4s4p_ci`（run `2fa85ef3cacc`，18.4 s，退出码 0、`cached_reuse=false`；产物本地 `outputs/adh01-08/fac/adh_gap_ar1_4s4p_ci_a667ef008b5a/`）；17 levels、27 rate blocks，全部有限非负；报告追加第 8 节，摘要 `docs/ADH_09_AR1_4S4P_FAC_FOLLOWUP_SUMMARY.json`，脚本 `scripts/run_adh09_ar1_4s4p_fac_followup.py`。
- [x] 显式 config+2J/core 映射 Ar I 4s 四态 `ArI:T02/T03/T04/T05`；4p 目标映射未解决，仅保留原始 FAC 候选；与 AKD-33 Ar I large（55 levels）共同 level key 17 个、最大能量差 0.1755 eV，27 共同 blocks 速率中位相对差 15.94%（结构截断，绝对单位未批准）。
- [x] ADF07 `dere07` 基态逐 Te 校准的 4s 速率/基线 profile C 比 56.85–132.02；2 eV CR 情景分数 0.34709/0.61111/0.04180→0.34592/0.61220/0.04187（最大变化 1.17e-3），ArII 480.74/434.93 线比不变，ArI 811.75/750.59 线比 1.54567→1.54349；候选 `fac_adh_ar1_4s4p_ionization` 以 pending_verification/C_candidate 入库，目录 25 条；`GAP-P0-AR1-4S4P-IONIZATION` 仍 PARTIAL_OPEN。
- [x] `pytest tests/test_adh_atomic_data_hub.py tests/test_akd47_56_unified_closure.py -q`：10 passed；Ruff、mypy data_hub、verify_textbook 通过；未改基线/生产/冻结契约，未提交/未推送，独立审查 OPEN_PENDING。

## 2026-12-24 ADH-10 Kunze 附录 B.1 原子数据资源核查与轻量接入

- [x] 读取本地书籍 Kunze, *Introduction to Plasma Spectroscopy*（Springer 2009，DOI `10.1007/978-3-642-02233-3`）附录 B.1 Data Centers（pp. 211–212），提取 9 个公开资源中心；未复制/跟踪受版权保护的书正文或 PDF。
- [x] 逐项核对当前入口/状态（2026-12-24）：reachable=6（NIST ASD、CHIANTI、NIFS、ADS/SciX、ADAS/OPEN-ADAS、BIBL）；restricted=1（Stark-B 302→受限 OBSpm 域，提示 2027-01-04 前受限）；access_blocked=1（IAEA AMDIS 403，需人工浏览器核查）；unavailable_at_check=1（Plasma Gate 502）；已有本地资产关联 3 项（NIST 4 项、NIFS 1 项、OPEN-ADAS 8 项，共 13 个关联 ID），本轮新增数值数据 0。
- [x] 新增资源清单 `data/manifests/adh10_book_atomic_data_resources_v1.0.0.yaml`、模块 `src/arspectwin/atomic/data_hub/resources.py`、Workbench/CLI `resources` 子命令与缺口 `external_resource_candidates`；生成跟踪摘要 `docs/ADH_10_BOOK_ATOMIC_DATA_RESOURCES_SUMMARY.json`、快照 `docs/ADH_EXTERNAL_RESOURCES_SNAPSHOT.json`、报告 `docs/ADH_10_BOOK_ATOMIC_DATA_RESOURCES_REPORT.zh.md`、脚本 `scripts/run_adh10_book_resource_audit.py` 与测试 `tests/test_adh10_book_resources.py`，运行 `380a4a879fe9`。
- [x] 验证：`pytest tests/test_adh10_book_resources.py tests/test_adh_atomic_data_hub.py tests/test_akd47_56_unified_closure.py -q` → 13 passed；Ruff、mypy data_hub、verify_textbook 通过；未改生产/冻结契约，未提交/未推送，独立审查 OPEN_PENDING。

## 2026-12-24 ADH-11 NIFS 公开 Ar 数据检索与接入

- [x] 从 NIFS ALADDIN 公开检索取得 Ar+00（Ar I 基态）50 点与 Ar+01（Ar II 基态）47 点评估电离截面（ACC=B，JPCRD-17/88 BELFAST）；从 NIFS/IEEJ 推荐数据集取得 Ar.dat（8 过程：弹性+6 激发组+电离）；原始文件仅本地 `data/raw/nifs_aladdin_20261224/`、`data/raw/nifs_ieej_ar_20261224/`（未跟踪），含哈希清单。
- [x] 新增 Source Registry 资产 `nifs_aladdin_ar_ionization`、`nifs_ieej_ar_cross_sections` 与适配器 `nifs_adapters.py`（ALADDIN cm²→m² 因子 1e-4；IEEJ 1e-16 cm²→m² 因子 1e-20；网格严格递增/有限非负检查）；质量门均 pending_verification/B_reference_scope，许可 public_scientific_data_with_review、再分发 review_required、production_admission=false。
- [x] 新增派生归一化候选 `derived_nifs_ar_ionization_rates`（1–4.5 eV Maxwell 速率表，本地运行 CSV）；catalog 25→28 条；NIFS 外部资源关联资产 1→3，总关联 ID 13→15。
- [x] 交叉核验（2 eV）：ALADDIN Ar I 1.7468e-17 vs ADF07 dere07 4.9261e-18（3.55×，1–4.5 eV 范围 1.51–4.33×）；ALADDIN Ar II 4.1742e-20 vs ADF07 szd97 1.4970e-20（2.79×，范围 1.61–11.73×）；IEEJ Ar I 9.4372e-18 vs ADF07 1.92×、vs ALADDIN 0.54×。仅基态/分组通道，不能闭合 4s/4p、4D/4F 或复合缺口；NIFS 新 Rails REC 简单检索 POST 返回 Data Not Found/bad argument，未取得重组数据，未伪造/未绕过。
- [x] 验证：`pytest tests/test_adh11_nifs_data_retrieval.py tests/test_adh10_book_resources.py tests/test_adh_atomic_data_hub.py tests/test_akd47_56_unified_closure.py -q` → 15 passed；Ruff、mypy data_hub、verify_textbook 通过；报告 `docs/ADH_11_NIFS_DATA_RETRIEVAL_REPORT.zh.md`、摘要 `docs/ADH_11_NIFS_DATA_RETRIEVAL_SUMMARY.json`、脚本 `scripts/run_adh11_nifs_data_retrieval.py`、测试 `tests/test_adh11_nifs_data_retrieval.py`；未提交/未推送，独立审查 OPEN_PENDING。

## 2026-12-24 ADH-12 公开来源电离情景与 Hub 状态入口

- [x] 新增 `DataWorkbench.status()` 与 CLI `status` 子命令：汇总 28 条目录状态（pending_verification=20/research_usable=7/rejected_conflict=1；raw_source=10/normalized_candidate=12/theory_raw=5/frozen=1）、9 项外部资源状态、5 项缺口优先级、数据闭环 NOT CLOSED 与下一步动作。
- [x] 新增 `scripts/run_adh12_ionization_source_scenarios.py` 与摘要 `docs/ADH_12_IONIZATION_SOURCE_SCENARIOS_SUMMARY.json`、报告 `docs/ADH_12_IONIZATION_SOURCE_SCENARIOS_REPORT.zh.md`：用 ADH-11 ALADDIN/IEEJ 基态速率构造 6 个显式 CR 情景（不改基线），run `62c8ed0f57ac`，残差 `<1e-12`。
- [x] 2 eV 结果：ArI 基态替换 ALADDIN 使 ArI/ArII/ArIII 由 0.34709/0.61111/0.04180 变为 0.13038/0.81395/0.05567（最大变化 0.21671）；IEEJ 为 0.21722/0.73266/0.05011（0.12987）；ArII 基态 ALADDIN 使 ArIII 升至 0.04980；ArII 480.74/434.93 线比保持 0.55642，ArI 811.75/750.59 随 ArI 基态来源变 1.54567→1.64065（ALADDIN）/1.57985（IEEJ）。结论：基态来源离散度已足以大幅影响离子分数，数据闭环仍未闭合，不更换基线。
- [x] 验证：`pytest tests/test_adh12_ionization_source_scenarios.py tests/test_adh11_nifs_data_retrieval.py tests/test_adh10_book_resources.py tests/test_adh_atomic_data_hub.py tests/test_akd47_56_unified_closure.py -q` → 17 passed；Ruff、mypy data_hub、verify_textbook 通过；未提交/未推送，独立审查 OPEN_PENDING。

## 2026-12-24 PR #59 CI 收口与架构修复

- [x] 修复 `audit_package_imports`/架构守卫失败：将 `solve_atomic_kinetic_dataset` 迁移至 `arspectwin.kinetics.atomic_dataset_solver`，消除 `atomic -> kinetics` 向上依赖；拆分归一化记录模型至 `data_hub/records.py`，消除 `adapters <-> nifs_adapters` 模块环；抽取公共 `maxwellian_rate_from_cross_section` 并复用 `fac_backend.parse_fac_levels/parse_fac_rate_table`，消除未登记重复函数体。
- [x] `python -m scripts.check_architecture_compliance` 19 项全部通过；`python -m scripts.audit_package_imports --check` 通过；定向 ADH 测试 17 passed；Ruff/mypy 通过。未修改冻结契约；独立审查仍 pending。

## 2026-12-24 ADH-13 纸质/报告文献补齐轮次

- [x] Ochkin *Spectroscopy of Low Temperature Plasma* (Wiley-VCH 2009) Table 5.3 p.253 的 Ar I 亚稳态 13 行跃迁参数人工转录到本地 `data/raw/ochkin_20261224/ochkin_table5p3_ar1_metastable.csv`（local-only，不可再分发；清单 `data/manifests/ochkin_table5p3_ar1_20261224.yaml`）；新增源资产 `ochkin_table5p3_ar1_metastable` 与适配器 `ochkin_print_table_csv`，质量状态 `pending_verification`、`production_admission=false`，目录 28→29。
- [x] 与本地 NIST AKD-17 选中跃迁表按项符号+J+近波长匹配：13 行中 11 行匹配（匹配 T06,T07,T08,T09,T10,T12,T13,T14 -> T02 及 T09,T12,T14 -> T04）；2 行未匹配（5p[5/2]3 420.067 nm、6p[3/2]2 355.43 nm，位于当前 15 态拓扑外）；波长差 +0.192–0.250 nm，A 相对差中位 3.23%、最大 28.6%；仅作纸质文献交叉核验，不替换基线。
- [x] 从 NIFS 公开报告页下载 5 份本地 PDF（NIFS-DATA-072 Ar 截面文献目录、051 1998 电离数据、054 复合经验公式对比、014 电离速率系数对比、039 AM 数据综述）；均为扫描件无文本层，已登记 LiteratureRegistry 元数据/文件哈希，不编造数值、未解析；HITRAN/MSU/Wiley Appendix H/NSRDS-NBS-4/22 等 11 个文献来源登记，新增 CLI `literature`，状态查询纳入 literature_sources。
- [x] 缺口未变：Ar II→Ar I 态分辨 RR/DR/级联、Ar II 4D/4F、Ar I 4s/4p 激发态电离仍未补齐；40 对无 A/能序冲突未静默填充；NIFS-DATA-072/054 列为下一轮 OCR/人工核对优先对象。
- [x] 验证：`pytest tests/test_adh13_literature_backfill.py tests/test_adh12_ionization_source_scenarios.py tests/test_adh11_nifs_data_retrieval.py tests/test_adh10_book_resources.py tests/test_adh_atomic_data_hub.py tests/test_akd47_56_unified_closure.py -q` → 21 passed；架构 19/19、audit imports、Ruff、mypy data_hub、verify_textbook 通过；新增报告 `docs/ADH_13_LITERATURE_BACKFILL_REPORT.zh.md`、摘要 `docs/ADH_13_LITERATURE_BACKFILL_SUMMARY.json`、脚本 `scripts/run_adh13_literature_backfill.py`、测试 `tests/test_adh13_literature_backfill.py`；分支 `codex/adh13-literature-backfill`，未提交/未推送，独立审查 OPEN_PENDING。


## 2026-12-25 ADH-13—15 + AKD-57—66 Ar I/Ar II CR 数据闭环过夜开发

- [x] ADH-13—15：完成真实来源绑定数据集装配、FAC 可追溯复算/真实取消与 CR 科学质量门；运行 `f29e36f4287e` / `81f3413e301b` / `01bb1c4e4766`，质量门与负例检查全部 PASS；基线 53 态、122 辐射、1368 动力学精确复现。
- [x] AKD-57—59：完成 5 级 FAC 分级组态 RR（tier4 2 eV = 1.4538e-19 m^3 s^-1，最后一步 +13.3% 未平台）、DR 接口/CRM 探针（低能 1–4.5 eV 无共振，不伪造低能 DR）、复合/级联/有效系数对比（显式模型总有效/ADF11 ACD = 41.15，不拆分 ADF11、不把残量当 DR）。
- [x] AKD-60—62：完成 Ar I 基态电离原始截面与统一积分仲裁（ALADDIN/IEEJ/Puech/FAC/ADF07 阈值、单位、插值与截断诊断；来源全部保留）；Ar I 4s/4p 14/14 映射与绝对速率/单位核验；Ar II 4D/4F 8/8 映射、FAC raw/校准对 ADF07 全温比较、小/大基组收敛及配对 TBR 重建（往返误差 0）。
- [x] AKD-63—66：完成 487.99 nm/T34 通道与 40+40 缺口审计（T34 入射辐射通道缺失，保持候选）；通过 Hub 装配 4 套可追溯数据集（基线/推荐候选/低复合/高复合）；完成固定 ne/准中性/低 T/高亚稳态初态/Te 扫描 CR、谱线/线比/守恒/配对不确定度传播与验收矩阵；最终报告 `docs/AKD_66_FINAL_RESEARCH_REPORT.zh.md`。
- [x] 验证：Ruff 全库通过；mypy 525 文件通过；定向 pytest 31 passed；`arspectwin.verify` 全栈通过；`verify_textbook.py` 通过；架构守卫 19/19 通过；包导入边界检查通过（本地生成报告已还原）。实现提交 `dce84f1`。
- [ ] 未闭合：FAC RR Rydberg n>=7、低能态分辨 DR、无 A/能序冲突 40+40、4p 2D*/2P* 与 T34 入射通道、Ar II 4D/4F 独立理论、实验 E4–E6 及独立只读审查；所有新数据均保持 research_only/production_admission=false，不改冻结契约与生产门禁。

## 2026-12-25 AKD-67—68 Rydberg 尾部与密集 CI 网格

- [x] AKD-67：FAC RR 扩展至 `n<=10`（tier5—tier8），2 eV 退化加权速率由 `1.4538e-19` 升至 `2.0774e-19 m^3 s^-1`；相邻变化 +10.9%、+9.5%、+8.7%、+8.3%，仍高于 5% 收敛阈值，n>=11 未外推；相对 ADF11 ACD stage-1 比值升至 3.055，低能复合缺口仍未闭合；运行 `1e5b0f3b3d70`。
- [x] AKD-68：用 FAC `SetCIEGrid` 32 点网格重算 Ar I 4s/4p 与 Ar II 4D/4F CI；打印截面独立积分/.cir 内部速率中位比由 0.822/0.622 改善至 0.996/0.995；Ar I 速率变化 <=0.45%，Ar II 4D/4F 内部速率在 2 eV 升高 12.2–13.1%，量化了默认网格分辨率系统项；不改写基线；运行 `98a45974a55b`。
- [x] 验证：Ruff 全库通过；新增 AKD-67/68 测试后定向 `pytest tests/test_adh13_15_akd57_66.py` 6 passed；架构守卫 19/19 与包导入边界检查通过（本地生成报告已还原）；`verify_textbook.py` 通过；未改变生产/冻结契约或独立审查状态（仍 OPEN_PENDING）。

## 2026-12-25 AKD-69—80 第二轮过夜：Ar I/Ar II 原子动力学实质性收敛

- [x] AKD-69：核验 FAC RR 列/单位/初末态/电子数/束缚性（352 未加权通道，无自电离下态）；Milne 中位残差 1.38e-5；共享/稳健积分差 8.58e-8；解析基准、零值不跨接及高能截断核验通过；运行 `f6b01cad0b4b`。
- [x] AKD-70：FAC RR 扩展 4f/5f 与 n≤15；2 eV 速率由 n≤10 `2.0774e-19` 升至 n≤15 `3.0958e-19 m^-3/s`，最后一步 +27.4%、最大温度步变化 29.3%，未收敛；记录 FAC 阈值约低 NIST 1.07 eV 系统项；运行 `81f063a79fe0`。
- [x] AKD-71：通过 Hub 装配 FAC 态分辨 RR 候选数据集；15 个 Ar I 目标态唯一映射，29 条未加权逐态通道替换旧 2 条经验 RR（非叠加），323 条高激发未映射通道显式保留不并入基态；2 eV Ar I/II/III 由 0.34709/0.61111/0.04180 变为 0.07422/0.86651/0.05927，总复合通量 -78.6%，可见辐亮度 +39.0%；运行 `3a6226e7f0a7`。
- [x] AKD-72—74：DR 扩展 7 组态探针 1215 条 AI、共振 9.81–28.0 eV、0–4.5 eV 无共振（CRM 告警限定为有界诊断，运行 `a91296b7452b`）；NIFS-054/072 共 339 页本地 OCR，仅确认引用/范围，未伪造数值入库（`f43c2efc5f46`）；ADF07 dere07/ca09 比率 5.31–21.26（2 eV 12.64×），保留 dere07 基线 + ca09 情景（`39359e3d4d13`）。
- [x] AKD-75—77：密集 32 点 CI 网格 FAC/ADF07 4D/4F 2 eV 比值 0.973–1.046（中位 1.021），24 电离+24 TBR 重建往返误差 0 并进入 Hub 数据集（`f7f6e7bd0b02`）；T34 关键上态 8 个列入下轮目标、40+40 缺口仍显式省略未造数（`e8c1ae21ef74`）。
- [x] AKD-78—80：Hub 装配 5 套数据集 A—E（A 1368、C/D/E 1395 动力学过程；D Ar I/II/III=0.07418/0.86600/0.05982；运行 `63e1a03b3121`）；5 数据集×7 工况 CR 与全波段/300–900 nm 分列、准中性/密度/残差核验通过（运行 `ccd1785f215c`）；验收矩阵 `PARTIAL_CLOSED_WITH_EXPLICIT_GAPS`（`033759c8aaa9`），报告 `docs/AKD_80_SECOND_OVERNIGHT_REPORT.zh.md`。
- [x] 只读审查与检查：以固定提交 `4aee56b` 做全新只读子代理审查 `PASS_WITH_ISSUES`，7 项问题已修正于 `6b1b389`；Ruff、mypy 525、定向 pytest 11 passed、verify_textbook、架构 19/19、包导入边界通过；所有结果 research_only/production_admission=false，未改冻结契约。
- [ ] 未闭合：RR n≥16/high-l Rydberg 尾部与 40% 高激发未映射末态的级联/再电离；低能态分辨 DR；40+40 缺口与完整 4p/T34 通道；独立 FAC 缺失 A 计算/文献高分辨率人工转录；E4–E6 实验与正式独立审查（OPEN_PENDING）。


## 2026-12-25 AKD-81—92 第三轮过夜：高 Rydberg 级联/再电离与多工况收口

- [x] AKD-81：FAC RR 扩展 f/g 与 n=16/20；tier12/13/14 2 eV 3.1738e-19 → 3.4414e-19 → 4.8027e-19 m3/s，最后一步 +39.6%、最大温度变化 56.9%，未达 5% 收敛；原始积分审计最大差 8.65e-8；运行 `38c857e351be`。
- [x] AKD-82：140 能级（86 显式高态 + 1 高 n 储层）、4366 辐射/11794 动力学高 Rydberg 扩展 CR 候选；2 eV ArI/II/III=0.08884/0.85283/0.05833；高态总分数 8.52e-8、级联到低态通量 1.47e18、再电离 9.12e15 m-3 s-1；RR 覆盖低态/显式/储层 49.2%/44.1%/6.7%；运行 `22033c0442b0`。
- [x] AKD-83—84：QSSA 参考低 ArI L1 偏差 2.48e-10、tau_fast 4.41e-7 s vs 最慢慢模式 7.07 s、有效/全显式总复合 0.9937；FAC-NIST 阈值偏移 1.09263 eV，原始 22 个能级倒置→平移后 0；截面重标度诊断 +13.5% 未入候选；运行 `24396f2fd3da` / `11d42e95d143`。
- [x] AKD-85—88：双父态 DR 分离文件修复 CRM 电荷告警 0，1562/1551 条共振、10.79–22.37 eV、0–4.5 eV 无记录，低能 OPEN，C 无新 DR（`8256d14d152d`）；源差异分解 ca09/dere07 2 eV 12.64×且阈值占比 7.8e-5（`99ffd6769a60`）；Ar II 65 态/12 关键态完整网络含 T34 8 条辐射入口（`eb836e562c35`）；21/40 缺失 A 候选、40/40 能序协调、详衡误差 4.1e-16（`09340b88897b`）。
- [x] AKD-89—91：A—E 统一 Hub 数据集（E 152 能级/4466 辐射/12852 动力学；E 2 eV ArI/II/III=0.09197/0.88263/0.02541）与因子分离（`4442ac8b8e92`）；60 工况逐态非负/总粒子/准中性/独立过程通量闭合、3 eV ArIII 边界与瞬态/积分谱（`43e4a72f3a1a`）；逐态非负口径修复、真亚稳态 T02/T03/T04、共振态 T05、全/可见波段字段分离与误差预算（`b759295313b7`）。
- [x] AKD-92：验收矩阵 `PARTIAL_CLOSED_WITH_EXPLICIT_GAPS`，A—E SHA 一致、冻结契约未变、受限本地备份未跟踪；新增 6 项独立物理基准测试通过；定向 pytest 17 passed、Ruff/mypy/repo checks 通过；实现提交 `b28868e`。待最终固定提交独立只读复审与 AKD_66_REPO_CHECKS 更新。
- [ ] 未闭合：RR n≥21/high-l 尾部；低能 DR；FAC g 轨道/储层逐态；E4–E6 实验；独立只读审查（不自动标记 reviewed）。


## 2026-12-25 AKD-92 审查修正补充

- [x] 固定提交 `9af5dd5` 独立只读审查 `PASS_WITH_ISSUES`；6 项 Required 已修正：DR 总 AI 列语义、QSSA 时间尺度判据、ArIII 域条件、真亚稳态初态、受限逐态明细移出 tracked 摘要、AKD-92 实际检查断言；重启运行 AKD-82/83/84/85/87/88/89/90/91 对应新 ID（`b247032590ef`、`dd61551abfbe`、`2cf3a2186ec6`、`e05f8d17b2d6`、`93e33dc97a2e`、`634f80e36932`、`1d0d6577fd75`、`1f6cbdf4425f`、`ebbc36b84de9`）。
- [ ] 未闭合项不变：RR n≥21/high-l、低能 DR、FAC g 轨道/储层逐态、E4–E6 实验、人工最终 reviewed 状态；独立审查结果不自动写入 reviewed。


## 2026-12-25 AKD-92 最终验收绑定

- [x] AKD-92 最终验收绑定修正提交 `35466ac`（运行 `c45cb2d31c6f`）：五套 A—E 数据集哈希一致、冻结契约 blob 未变、无生产准入、受限备份本地未跟踪、受限逐态明细不在 tracked 摘要、审查未自动标记；全部检查 true，状态 `PARTIAL_CLOSED_WITH_EXPLICIT_GAPS`。
- [ ] 人工最终 reviewed 确认、RR n>20/high-l、低能 DR、FAC g 轨道/储层逐态、E4–E6 实验仍开放。


## 2026-12-25 AKD-92 第二次独立只读复核

- [x] 固定提交 `46b455e` 第二次只读复核 `PASS`（无残余 Critical/Required）；建议仅非阻断；reviewed 状态仍待人工确认，不自动标记。


## 2026-12-25 AKD-93—104 第四轮收口状态

- 状态：脚本与摘要已完成，`docs/AKD_103_SCIENTIFIC_ACCEPTANCE_TABLE_SUMMARY.json` 与 `docs/AKD_104_REPLAYABLE_RELEASE_SUMMARY.json` 均为 `PASS_RESEARCH_CANDIDATE`；AKD-95 低能精细结构 DR 为 `PARTIAL_BLOCKED`；研究候选 `research_only=true`、`production_admission=false`，冻结契约 blob `7a450905fba892d1a7f920458a69256384c46160` 不变。
- 核心交付：Arnold 2017 逐父态总 DR 进入 Hub 复合模型（AKD-93/94/96）；高 Rydberg 有效复合收敛证据（AKD-97/98）；12 个 Ar II 新态 FAC 核验与高影响缺失 A 修复（AKD-99）；两亚稳/两共振统一（AKD-100）；因子控制与交互（AKD-101）；独立正性/守恒瞬态数值与 QSSA 域（AKD-102）；科学验收表（AKD-103）；统一推荐研究数据集、FAC/备份清单与 PR #60—62 堆叠链核验（AKD-104）。
- 验证：Ruff 0 错、mypy 525 源文件通过、定向 pytest 14 passed、verify_textbook 通过；仓库检查与最终提交绑定见 `docs/AKD_104_FOURTH_ROUND_REPORT.zh.md`。
- 独立只读复审：仍为 `PENDING_HUMAN_BOUND_FINAL_COMMIT`，需在最终固定提交上完成；脚本不自动标记 reviewed。
- 下轮优先：1) 固定提交独立复核；2) 补齐高 l f/g n≥10 与 20d 后重跑 AKD-97/98；3) NIST 阈值对齐的 Ar+ 芯激发高 Rydberg DR 计算；4) 16 条开放缺失 A 与 3 条 FAC 候选的人工核验；5) 获得合法 ADF09 末态分辨数据后再做最终态映射。


## 2026-12-25 CR v1 三阶段收口状态（起点 b0c58ba）

- 阶段 1 PASS_RESEARCH_CANDIDATE：统一 164 态（ArI 114/ArII 45/ArIII 5）；4762 跃迁、13446 过程；tier15 RR 单一套 228 通道父态通道和相对差 ≤2.2e-16；旧 RR/DR 移除；AKD87 12 新态、密集电离/TBR 48 覆盖、AKD88 白名单 21/80、Arnold DR 2 过程入模；物理重复 0；AKD99 全局匹配 11/12 歧义未注入 FAC。
- 阶段 2 PASS_RESEARCH_CANDIDATE：12 固定工况中 5 个满足完整收敛预算（fixed Te1/1.5/2 ne1e16、fixed Te2 ne1e17、quasineutral Te1），7 个未满足并列出误差范围；参考工况标记 RR 级联存活率 0.9594（T01 0.9617/T02 0.9544），电离损失 0.0406；RR/DR/TBR/再电离/碰撞反馈分列。
- 阶段 3 PASS_RESEARCH_CANDIDATE_CRV1：推荐模型数据集 SHA-256 `0300b66c0dd507499373f53526e22d0aca7b097c835150dcf78f515b30e92e0d`，入口 `python -m scripts.crv1_run`，适用域与 7 工况误差边界、敏感性对照、10 个本地备份校验已记录；未替换生产默认、未降低严格门禁、未宣称实验验证。
- 验证：Ruff 通过；mypy 525 源文件通过；定向 pytest 19 passed；verify_textbook 通过；仓库检查全 0。PR #60–62 CI 全绿；PR #63 待本轮提交 CI 刷新。
- 独立只读复审：待本轮固定提交完成后执行并记录；本轮到达交付点后停止，不自动开启下一轮扩展。


## 2026-12-25 CR v1.1-rc 复核与失败归因状态

- P0 完成：键线唯一 ID/物种/真空空气修复（ArII 434.93 nm 真空 = `rad:ArII:T27->ArII:T08`，不再误配 432.93 nm 弱 ArI 线）；12 工况重算，关键线比失败 5→0，严格通过率 5/12；运行入口明确 PRIMARY/SCANNED_RESTRICTED/OUT_OF_SCANNED 标记。
- P1 完成：7 失败工况全部归因；5 个仅净高态相对判据超限（4 个工况绝对变化/总高态 RR 入流 3.2%–9.6%、fixed_Te1_ne1e18 18.85%、标记级联率 ≤8.1%），2 个真实物理阻塞为 fixed_Te1.5_ne1e18 与 quasineutral_Te1.5 的 f_g 超能级高态耦合（分数 4.64/6.74pp、主线 16.0/26.7%、TBR +147%/+217%）。
- P2 审计完成：显式 f_g 碰撞激发/退激发族散度 18.46×/16.06×；超能级碰撞详细平衡误差 2.26e-16；未新跑 FAC，n≥10 f/g/20d 保持开放。
- CR v1.1-rc 固定：原子数据集哈希保持 `0300b66c...e0d`（164 态），版本哈希 `f6ec670b8de0ac760f8394011de350bd2ab53485a843d9cf4d2dc39c718798c2`；状态 `PASS_RESEARCH_CANDIDATE_DOMAIN_NOT_EXPANDED`；未扩大适用域且明确解释阻塞机制与正反对照。
- 验证：Ruff/mypy/定向 pytest 23 passed/verify_textbook/仓库检查通过；待固定提交独立复审并更新 PR #63 CI。


## 2026-12-25 CR v1.1 下一步显式 f_g 探测状态

- 完成 6f/7f/6g/7g fast FAC 与缩减 CE；构建 212 态差异候选（SHA-256 `d6e9c31b...7fea4`），RR 父态通道和保持 ≤3.9e-16；旧 CR v1→候选三工况均满足预算，但 M0→候选在 two blockers 仍 5.57/8.50pp 超限，证明 f_g 态集贡献是真实阻塞，主适用域未扩大；候选未写入主模型/生产，仅研究保留。详见 `docs/CRV11_FG_EXPLICIT_CANDIDATE_SUMMARY.json` 与报告补记。


## 2026-12-25 显式 f_g 基准收敛复算状态

- 新协议 N0→N1→N2（显式 6f/7f/6g/7g 纳入基准）：12 工况严格通过仍 5/12；fixed_Te1.5_ne1e18 与 quasineutral_Te1.5 仍由剩余 f_g 超能级导致 5.84pp/22.9% 变化，N1→N2 quasineutral Te1.5 分数 2.68pp 超限；主适用域未扩大。证据 `docs/CRV11_FG_CONVERGENCE_SUMMARY.json`；Te1 准中性稳健求根说明见报告 §7。


## 2026-12-25 全 f_g 显式化收敛复算状态

- 306 态全 f_g 候选（144 新态）SHA `9666e6d2...e72dd`，RR 父态和保持 ≤3.9e-16；全 f_g 基准 n 带扩展严格通过 6/12，两原始阻塞 fixed_Te1.5_ne1e18 与 quasineutral_Te1.5 仍失败（2.21/2.59pp 与 3.00/4.11pp）；主模型未替换，候选仅研究保留。证据 `docs/CRV11_ALLFG_EXPLICIT_CANDIDATE_SUMMARY.json`、`docs/CRV11_ALLFG_CONVERGENCE_SUMMARY.json`。


## 2026-12-25 CR v1.2-rc 研究基准状态

- CR v1.2-rc：306 态全 f_g 显式研究基准，版本哈希 `e33182f1...15d1`，严格适用域 6/12；6 受限工况明确（2 个 n≥11 s/p/d 超能级电荷耦合 + 4 个净高态相对判据），记录绝对净通量/gross 归一化误差与标记级联率；基线修正已披露，旧 CR v1.1 保留，未替换生产默认/未降门槛；并行物理缺口状态记录。

## 2026-12-25 R1 全仓库架构收敛与科研基准整理状态

- [x] R1-01 盘点：`docs/R1_ARCHITECTURE_INVENTORY.json` / `docs/R1_ARCHITECTURE_REPORT.zh.md`；153 个脚本分为权威活跃入口 3、共享能力 2、可复现历史 90、支持/历史 58；活跃入口及核心模块反向依赖历史脚本为 0；PR #60→#61→#62→#63 均 OPEN/MERGEABLE 堆叠，未合并/未重写远端。
- [x] R1-02 纠错：显式角色 manifest 覆盖全部 256 Ar I（低 15/显式高 230 含 144 `ArI:CRV11_*`/超能级 11）；核心求解/指标统一；修正后 306 态 12 工况严格域仍 6/12，未扩大域；合成标签不变性测试通过。
- [x] R1-03/R1-04：L0 `state_roles`、L1 `atomic_dataset_solver`、L2 `cr_observables`、L6 `cr_model_registry`/`cr_metrics`；`configs/models/cr_model_registry_v1.0.0.json` 登记 5 模型与显式角色；CLI 固定默认 `crv12_306state`；发布版本哈希 `e3843137…d4e3`，证据绑定修正后摘要；变体不继承主域。
- [x] R1-05：README/ARCHITECTURE/project_status/TASKS/todo/plan/docs 索引与 R1 报告更新；19 项守卫增强第 13/14 项（活跃入口依赖、核心反向依赖、清单引用、身份、角色、适用域一致）。
- [x] R1-06：164 态参考数值等价由 `test_crv1_closure.py` 复现（rel=1e-10）；新增 `tests/test_r1_architecture.py` 合成与身份基准；Ruff 通过、mypy 529 源文件通过、定向测试 36 passed、19/19 守卫、教材校验通过、前端构建/全栈验证通过、全量过滤测试（902f773）3888 passed / 38 skipped / 420 deselected / 6 warnings；首次独立复审 `PASS_WITH_ISSUES` 的 4 项 Required 已修复于 902f773；最终固定提交 4504fd6 只读复核 `PASS`（无 Critical/Required；仅提示盘点 JSON 的 head 生成于 f02c626 的提交前工作树）；PR #60→#61→#62→#63 合并顺序待负责人确认。
- [ ] 未闭合：高密度/准中性 n≥11 s/p/d 高态耦合（6 个受限工况）；并行物理缺口不变；人工 reviewed 未自动标记；PR #60→#61→#62→#63 合并不自动执行，需负责人确认合并顺序。

## 2026-12-25 R1.1 架构收口状态

- [x] 可迁移数据：注册表移除 `dataset_path`，新增 `configs/models/cr_data_manifest_v1.0.0.json`（5 模型资产/来源证明哈希、重建命令、FAC 版本/输入/RR 来源、本地复制恢复）；`cr_model_registry` 支持显式 `--asset-root`/`ARSPECTWIN_CR_ASSET_ROOT`，隔离目录恢复 5 模型并经统一 CLI 复现参考工况，最大差 0.0。
- [x] 统一单位与求解：新增 L1 `rate_evaluation` 统一 s⁻¹/m³s⁻¹/cm³s⁻¹/m⁶s⁻¹/cm⁶s⁻¹ 与密度幂次，超温度域默认报错；SI/CGS 矩阵相对差 2.02e-18、流量 8.94e-10；求解器完整矩阵残差（无非正常归零）、丢弃行残差、守恒/准中性/非负验收全部通过；缺失键线/未定义比值显式标记并判据失败。
- [x] 基线冻结：306 态 SHA 与 12 工况 6/12 不变，参考工况分数与冻结历史差 0.0；R1.1 报告 `docs/R1_1_ARCHITECTURE_CLOSURE_REPORT.zh.md`，摘要 `docs/R11_ARCHITECTURE_CLOSURE_SUMMARY.json`；`tests/test_r11_architecture.py` 7 项通过。
- [x] 验证与复审：R1.1 固定提交 `6cc3069` 全量过滤测试 `3895 passed / 41 skipped / 420 deselected / 6 warnings`；`tests/test_r11_architecture.py` 7 passed；首次 R1.1 只读审查 `PASS_WITH_ISSUES`（3 项 Required：Ruff 导入、清单 FAC 来源表述、12 工况冻结检查改为实际重算）已修复于 `6cc3069`；R1.1 摘要新增关键线 ID/真空空气波长/状态角色/工况身份检查并重跑通过。
- [ ] 下一阶段：CR v1.3 高激发态 s/p/d 定向 FAC 计算与显式/约化交叉验证（独立候选，不改 v1.2 默认除非原判据下更优）；最终固定提交复审与合并顺序由负责人确认。

## 2026-12-25 CR v1.3 高激发态定向收敛状态

- [x] FAC 计算：fast（n=11–20 s/p/d 结构/跃迁/CI；507 能级、66967 跃迁、1001 CI 块）与专用 RR（260 新态、520 通道）完成；CE 因完整 2 小时单进程超时，改用 5 个并行分块计算主导低态组 `g/4s/4p/5s/4d`（每块 ~7 分钟），完整 11 组低态 CE 显式留为开放边界。
- [x] 装配与对照：E15 433 态、E20 560 态、同数据约化 R15/R20 306 态、F_RR/F_radiative_cascade/F_ion_TBR/F_collisional 306 态；1 个 19p J=0 CE 上能级匹配差异 31 块显式跳过；12 工况全部求解通过全矩阵残差/守恒/准中性/非负与非缺失指标验收。
- [x] 结果：原预算下 v1.2 超能级基线 6/12 复现；显式序列 0/12、同数据约化序列 1/12、基线两阻塞工况显式通过 0/2 → **不优于 v1.2，保留 v1.2 默认参考，不注册 v1.3 候选**；单因素差值预算显示辐射级联（约 +4.3/+6.3pp ArI）、电离+TBR（约 -6.2/-10.0pp）和碰撞（约 -2.1/-5.1pp）主导，RR 影响 <0.1pp。报告 `docs/CRV13_REPORT.zh.md`，摘要 `docs/CRV13_SPD_ASSEMBLY_SUMMARY.json`/`docs/CRV13_CONVERGENCE_SUMMARY.json`；`tests/test_crv13_closure.py` 3 passed。
- [ ] 未闭合：完整 11 组低态 CE（3d/5p/5d/6d/4f/5f 等）与 19p J=0 CE 匹配、n>20 尾部、f_g n≥10 的 RR/CE、低能 Ar+ 精细结构 DR 终态分支、缺失 A 与实验验证。
- [x] 收尾：固定提交 `cc7bf5b` 独立只读复审 `PASS`（无 Critical/Required；3 条非阻断建议已修复：R11 摘要路径脱敏、CE 分源哈希断言增强、报告 run id 泛化）；全量过滤测试 `3898 passed / 38 skipped / 420 deselected`；PR #63 推送，不自动合并。

## 2026-12-25 CR v1.3 M1 控制变量验证状态

- [x] 同源同截断序列：C10 300 → S15 430（E20 去除 n=16–20 显式态）→ E20 560；C10 300 → R15 303（R20 去除 S16_20 超能级）→ R20 306。原预算下显式同源 0/12、约化同源 1/12，不优于 v1.2 的 6/12，保留 v1.2 默认，不注册 v1.3。
- [x] 准中性反馈分离：固定基线自洽 ne 下与模型自洽 ne 两步求解；quasineutral Te1.5 E20 总 ArI -6.61pp（固定 ne 原子动力学 -5.55pp、电子密度反馈 -1.05pp）；R20 总 -5.08pp（-4.27pp、-0.81pp）；Te1 ne 变化最大 +21.5% 但 ArI 总变化仅 -0.04pp。
- [x] 同截断交叉验证：n=11–15 E/R 最大分数差 0.47/0.84pp（固定 A/quasi Te1.5），n=11–20 1.33/1.52pp；低态布居/关键线比/净通量/存活率均在摘要中逐项记录；全部 12 工况残差/守恒/准中性/非负验收通过；`tests/test_crv13_m1_controls.py` 2 passed。
- [ ] 未闭合：M2 最小工作为补齐剩余 6 组低态 CE、修复 19p J=0 CE 映射并在同一控制协议下重算；暂不扩展 n>20，不开展 Paper；独立复审/PR 收尾。

## 2026-12-26 CR v1.3 M2–M3 碰撞通道补全与物理收敛状态

- [x] M2-01 通道覆盖审计：B306/S15/E20/R15/R20 + M2 模型逐状态类×通道族矩阵；M1 E20 拆除 n=11–20 超能级后 6 个未计算低态组（3d/4f/5d/5f/5p/6d）共 156 条激发/退激发通道未重建，M2 完整 CE 后 0 条未重建；19p J=0 31 块未映射与源数据零速率块统计显式记录；`docs/CRV13_M2_CHANNEL_COVERAGE_SUMMARY.json`。
- [x] M2-02 完整 11 组 FAC CE：5 个 n 段分块并行（各 5252 条，CETABLE 2913–3353 s，墙钟约 56 分钟）共 26260 对（11 组 101 能级 × 260 显式上态），无未映射/重复/零速率块；旧 5 组重叠 8029 对中位速率比 1.072（5–95 分位 0.551–9.155，2 倍内 73.6%）；19p/20p J=0 用基混合重叠全局最优 4→4 映射（108→366,124→396,138→490,147→500）闭合 31 块缺口；装配 M2E20 560 / M2E15 430 / M2R20 306 / M2R15 303 态；`docs/CRV13_M2_ASSEMBLY_SUMMARY.json`、`docs/CRV13_M2_19P20P_MIXING_EVIDENCE.json`。
- [x] M2-03 高态间碰撞筛选：以既有 HI_BASE→HI_BASE 速率中位 1.494e-14 m3/s 为上界代理，HI_BASE→HI_FG 为最大缺失类（Te=1.5 固定 ne1e18 约占总交换 40.1%，准中性 40.8%），HI_SPD↔HI_FG 与 HI_SPD 内部约 5%；受计算预算限制未运行高态间 FAC，作为开放边界记录；`docs/CRV13_M2_HH_SCREENING_SUMMARY.json`。
- [x] M3-01 电离/TBR 审计：520 CI + 520 配对 TBR；单位 m3/s 与 m6/s（密度幂次 2）；最小阈值 0.0398 eV、零阈值修补 0、阈值与 FAC/NIST 对齐最大偏差 6.7e-8 eV；双 Ar II 母态完整；TBR 详细平衡最大相对误差 0；代表高态独立 Maxwell 积分/打印速率比 0.878–1.018；模型 CI vs FAC 打印表最大相对差 3.3e-15；`docs/CRV13_M3_IONIZATION_TBR_AUDIT_SUMMARY.json`。
- [x] M3-02 辐射级联与单因素：E20 86260 条跃迁方向/能差/波长一致、无重复；260 新态均有出射辐射，寿命 9.97e-10–1.30e-05 s；FAC TR 逐组态计数一致；RR 520 双母态、DR 3 条约束保留；M2 数据单因素替换（固定 Te1.5 ne1e18 / 准中性 Te1.5）：RR 0.047/0.088pp、辐射级联 4.34/6.34pp、电离+TBR 6.22/10.04pp、碰撞 3.68/7.17pp；`docs/CRV13_M3_RADIATIVE_AUDIT_SUMMARY.json`、`docs/CRV13_M3_ONEFACTOR_SUMMARY.json`。
- [x] M3-03 精确稳态约化：块消元线性求解（不求逆），E20 消元 260 显式态后重构与显式稳态布居差 ≤3.53e-11、分数差 ≤2.24e-9 pp、准中性 ne 差 ≤8.58e-12；R20 统计权重归并误差 1.325/0.326/1.291 pp（固定基线 ne）；L/H/I 三态测试 (125,117,98)/340 与 3/8、5/8 通过；`docs/CRV13_M3_EXACT_REDUCTION_SUMMARY.json`、`tests/test_crv13_m3_exact_reduction.py`。
- [x] M3-04 同源截断回归（原 2pp/10% 预算）：A 段（C10→n≤15）显式/约化均 0/12（Te=1.5 分数变化 4.6–16.6pp）；B 段（n≤15→n≤20）显式 8/12、约化 12/12；两段联合 0/12；准中性 Te1.5 M2E20 相对 C10 的 ArI 总变化 -15.95pp（固定 ne -13.26pp、电子密度反馈 -2.69pp）；`docs/CRV13_M3_REGRESSION_SUMMARY.json`。
- [x] 决策与交付：保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认 `crv12_306state` 未改、未注册 v1.3 默认）；报告 `docs/CRV13_M2_M3_REPORT.zh.md`；资产清单 `docs/CRV13_M2_M3_ASSET_MANIFEST.json`（45 项、隔离恢复 SHA-256 全一致）；`tests/test_crv13_m2_m3_closure.py` 9 项、`tests/test_crv13_m3_exact_reduction.py` 6 项通过。
- [ ] 未闭合：高态间 CE（HI_BASE↔HI_FG 等）、激发-电离至激发 Ar II 能级、n>20 尾部、f_g n≥10 RR/CE、低能 DR 精细结构终态分支、缺失 A（19 项开放）与实验验证（E4–E6）。
- [x] 收尾与独立审查：首次独立只读审查（固定提交 `80b8854`）`PASS_WITH_ISSUES`，7 项 Required（辐射级联份额定义、FAC TR 逐跃迁 A 核对、TBR 独立实现、M3-04 flux/budget 定义、报告-清单一致、19p/20p 叙述、CE 核验）全部修复于 `f66fe0e`；二次只读复核（`f66fe0e`）`PASS_WITH_ISSUES`，剩余 3 项 Required（回归摘要行尾仅在未合并本地中间提交出现、混合证据结论硬编码数值、清单摘要计数措辞）已在本最终提交修复并重生成资产清单/报告；全量过滤测试（`f66fe0e`）`3922 passed / 38 skipped / 420 deselected / 6 warnings in 1348.59s`；`ruff check .` 通过、`mypy src backend` 532 文件通过、19/19 架构守卫通过、教材检查 PASSED、`tests/test_crv13_m2_m3_closure.py` 16 passed、`tests/test_crv13_m3_exact_reduction.py` 6 passed；PR 由分支 `codex/crv13-m2-m3-collision-closure` 创建，不自动合并。

## 2026-12-26 CR v1.3 M4 高态间定向碰撞与约化一致性状态

- [x] M4-01 缺失通道对级优先级：505 个显式 Ar I 态两两能量有序对 127260 对中现有激发配对 33405 对、缺失 93855 对（M2E20 全部激发过程 34496 条另记，含 1091 条涉及非目标态/超能级）；HI_BASE→HI_FG 11732 + HI_FG→HI_BASE 652 = 12384 对；代理通量（玻尔兹曼能隙加权）在 Te1.5 ne1e18 下 HI_BASE→HI_FG 居首；明示代理非测量贡献/非严格上界；`docs/CRV13_M4_MISSING_CHANNEL_PRIORITY_SUMMARY.json`。
- [x] M4-02 高态间定向 FAC CE：HI_BASE↔HI_FG 全部 12384/12384 对（24768 条过程），无未映射/零速率/重复，38 个近简并跨序块按详细平衡翻转；分块：chunk0/1 紧凑结构 + chunk2/3 三分组 73 级子结构（逐 (组态,2J) 能级数与 fast 零差异），chunk3 group0 因 bf 全 NaN 改用 fb 参数顺序（1152 有限块）；模型 M4E20 560/97055、M4E15 430/70015、M4R20 306/44223、M4R15 303/43599；`docs/CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json`。
- [x] M4-03 六组补充 vs 原五组替换控制：Control 保留旧 5 组并补齐 M2 相对其缺失的全部 36462 条过程（6 组 36400 + 旧组态→新 20p J=0 态 31 对 62 条），Unified−Control 仅替换重叠速率；显式 Te1.5 ne1e18 缺失过程效应 -1.031pp、结构替换效应 -0.853pp、总 -1.884pp；准中性 -1.136/-1.104/-2.240pp；约化 -1.222/-1.482/-2.704pp 与准中性 -1.328/-2.068/-3.396pp；`docs/CRV13_M4_CONTROL_SUMMARY.json`。
- [x] M4-04 约化与详细平衡：M2 数据精确消元差 ≤1.47e-11、分数差 ≤1.02e-9 pp、准中性 ne 差 ≤4.9e-12；简并度 181/180 与 240/300、有效能量偏移 -40 至 -55 meV、简并度变体影响 1.18e-7pp；28 个被移除聚合跃迁（6953 显式）在高-高约化带统计权重 A 中占 43.20%（未加权显式 A 38.86%）、关键工况高态总辐射通量占比 0.017–0.063%；求值温度详细平衡重建（显式 33998 对、约化 7738 对，排除 1104 对 = 606 聚合超能级有效过程 + 498 既有 ArII/ArIII 偏离，聚合对重建 0）网格节点一致、离网格最大 0.019pp；`docs/CRV13_M4_EXACT_REDUCTION_SUMMARY.json`、`docs/CRV13_M4_REDUCTION_AUDIT_SUMMARY.json`、`docs/CRV13_M4_DETAILED_BALANCE_SUMMARY.json`、`tests/test_crv13_m4_detailed_balance.py`。
- [x] M4-05 原 12 工况回归（原 2pp/10% 预算）：A 段显式/约化 0/12；B 段显式 8/12、约化 12/12；两段联合 0/12；加入 HI_BASE↔HI_FG CE 单独使 Te1.5 ne1e18 ArI -8.33pp（显式）/准中性 -9.96pp；准中性 Te1.5 M4E20 相对 C10 总变化 -25.91pp（固定 ne -21.82pp、密度反馈 -4.09pp）；`docs/CRV13_M4_REGRESSION_SUMMARY.json`。
- [x] M4-06 低能 DR 终态审计：决策 `KEEP_ARNOLD_TOTAL_DR_CONSTRAINT_NO_FINAL_STATE_ALLOCATION`；本地无态分辨 DR 数据（AKD-95 PARTIAL_BLOCKED、无 ADF09 类文件），保留 3 条 DR 约束、不分配末态；DR 占总复合 1.44%/1.60%；`docs/CRV13_M4_DR_LOW_ENERGY_AUDIT_SUMMARY.json`。
- [x] 交付：报告 `docs/CRV13_M4_REPORT.zh.md`、资产清单 `docs/CRV13_M4_ASSET_MANIFEST.json`（33 项、隔离恢复 SHA-256 全一致）、`tests/test_crv13_m4_closure.py` 11 项与 `tests/test_crv13_m4_detailed_balance.py` 4 项通过；保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`。
- [ ] 未闭合：HI_SPD↔HI_FG、HI_SPD 内部/跨段、HI_FG 内部高态间 CE；低能 DR 终态分支（无可靠本地数据）；激发-电离至激发 Ar II；n>20 尾部；实验 E4–E6。
- [ ] 收尾：全量回归、独立只读审查与 PR。

## 2026-12-26 CR v1.3 M5 公平截断对照、能级身份与修正模型审计状态

- [x] M5-01 公平截断对照：C10_hh = C10（300 态/18207 过程）+ 与 M4/M5 相同 24768 条高态间 CE 过程（12384 对，端点 230 态能级完全一致，无过程 ID 重叠）→ 300 态/42975 过程；12 工况原 2pp/10% 判据：公平 A 显式/约化均 3/12（通过 fixed_Te1_ne1e18、fixed_Te2_ne1e18、quasineutral_Te2），旧 A（C10 无高态间碰撞）0/12，公平 B 显式 8/12、约化 12/12，公平联合显式/约化均 3/12；公平 A 与旧 A ArI 差 Te1.5 ne1e18 +14.914pp、准中性 +21.938pp；C10 加高态间碰撞本身在 Te1.5 ne1e18 使 ArI -14.914pp、准中性 -21.938pp；`docs/CRV13_M5_FAIR_CUTOFF_SUMMARY.json`。
- [x] M5-02 身份混合证据与修正装配：WSL FAC 重建 9 个 split 结构 BasisTable（71 级 chunk1/73 级 chunk2/3，能级与冻结结构逐一一致）；全部 8 个实际源结构 + 3 个补充 split 结构混合重叠核验发现 split group-2 的 9g J=8 r2/r3 被能量排序互换（实际源 chunk2/3 group2 指数 70/71，补充 chunk1 split 指数 68/69；原失配实际 4 态 + 补充 2 态；原自重叠约 0.19 vs 混合最优约 0.98），按结构自动检测互换修正后 11 个结构失配 0、双射成立、最小自重叠 0.7013；38 个跨序翻转块端点最优匹配全部一致（最小自重叠 0.737）；打印公式最大误差 5.52e-5、模型 vs 打印 3.6e-15；bf/fb 块集合一致、总绝对差/参考 0.16–2.11%（弱块最大 15–35%），chunk3 group0 bf 1152 块全零/NaN、fb 1152 块有限；chunk1 跨结构 3168/3168 对，中位差 1.43%、总绝对差/参考 0.74%、p95 30.1%；修正模型 M5E20 560/97055、M5E15 430/70015、M5R20 306/44223、M5R15 303/43599，96 对/192 条过程变化（最大 97.9%），其余 12288 对与 M4 一致，冻结 M4 不改；`docs/CRV13_M5_LEVEL_IDENTITY_SUMMARY.json`、`docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json`。
- [x] M5-03 修正模型审计：M5E20/M5R20 精确消元最大相对差 2.79e-11、分数差 1.78e-9 pp、准中性 ne 差 2.52e-12；R20 统计约化差异 0.615/0.028/0.555pp；详细平衡一致配对显式 46382/约化 20122（较 M2 各 +12384），排除 498/1104（606 聚合超能级有效过程 + 498 既有 ArII/ArIII 偏离），聚合对重建 0，网格节点一致、离网格最大 0.0423/0.0383pp；DR 按物种拆分：M5E20 固定 Te1.5 ne1e18 DR 总 1.306e16（ArII→ArI 1.302e16、ArIII→ArII 4.226e13，份额 1.441%），准中性 1.069e16（份额 1.538%），RR ArII→ArI/ArIII→ArII 均单列；决策 `KEEP_ARNOLD_TOTAL_DR_CONSTRAINT_NO_FINAL_STATE_ALLOCATION`；`docs/CRV13_M5_EXACT_REDUCTION_M4_SUMMARY.json`、`docs/CRV13_M5_DETAILED_BALANCE_M4_SUMMARY.json`、`docs/CRV13_M5_DR_AUDIT_M4_SUMMARY.json`。
- [x] 交付：报告 `docs/CRV13_M5_REPORT.zh.md`、资产清单 `docs/CRV13_M5_ASSET_MANIFEST.json`（40 项、597641523 字节、隔离恢复 SHA-256 全一致）、`tests/test_crv13_m5_closure.py` 8 项与冻结 M4/CR 测试共 45 项通过；保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。
- [ ] 未闭合：HI_SPD↔HI_FG、HI_SPD 内部/跨段、HI_FG 内部高态间 CE；公平 A 仍 3/12；低能 DR 终态无本地可靠数据；bf/fb 弱块与 chunk1 跨结构速率结构敏感性；n>20 尾部；实验 E4–E6。
- [ ] 收尾：全量回归、独立只读审查与 PR。

## 2026-12-26 CR v1.3 M6 高态碰撞数据闭合与统一模型回归状态

- [x] M6-01 重筛与公共数据：M5E20 505 态 127,260 对中现有 45,789、缺失 81,471；M2E20 激发过程 46,880；M5E15 70,015 条全在 M5E20 且一致，C10_hh 24,768 条高态间过程与 M5E20 一致；`docs/CRV13_M6_MISSING_PRIORITY_SUMMARY.json`。
- [x] M6-02/03 新 FAC 数据：29 个源结构（25 主分块 + fg6 拆 5 个单组态对）共新增 38,889 对（77,778 过程）：s/p/d 跨段 16,900 全部、HI_FG 跨组态内部 9,504 全部（同组态 792 未算）、f6/g5/g6/h6↔全部 s/p/d 12,480 全部、低态 FAC 39 对中过滤已有 34 后新增 5 对（剩余 46 对）；映射无失配、最低自重叠 0.7952、打印公式误差 ≤6.71e-5、模型 vs 打印 ≤3.5e-15；M6 新对 24 个反转能序块按正确详细平衡系数（g_high/g_low）重建并反算核验（最大误差 4.0e-16，冻结 M4/M5 既有 38 块列为已知问题）；统一模型 M6E20 560/174,833、M6E15 430/101,513、M6R20 306/63,835（保留 61,993 条非映射显式过程 = M4 24,768 + M6 retained 19,018 + base 18,207，约化聚合 1,842，方向冲突丢弃 18）、M6R15 303/62,905；`docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json`。
- [x] M6-04 偏离修复：498 对 ArII/ArIII（488+10，同源 openadas-adf04-ssh42，最大节点相对偏离 8.42；Te1.5 ne1e18 首对 ArII:T01↔T02 通量份额 99.97%）退激发按激发表详细平衡重建，生成 M6A 修复模型（M5E20 一致 46,880/排除 0；M5R20 排除仅 606 聚合），关键工况 ArI 影响 ≤0.0034pp、可见谱线 ≤1.8%、判据全过；`docs/CRV13_M6_DEVIATION_REPAIR_SUMMARY.json`。
- [x] M6-05 统一模型回归：12 模型×12 工况（含 M6E20_gapcut_0p01 近简并敏感性模型），原 2pp/10% 预算不变；M5→M6 显式 5/12（Te1.5 ne1e17 ArI -0.285pp 但主非弱线 36.4% 超 10%；Te1.5 ne1e18 -0.916pp、准中性 -1.199pp 通过）、约化 4/12（Te1.5 ne1e17 +7.005pp 未过；ne1e18 +0.023pp、准中性 +0.208pp 通过）；公平 A 显式 1/12、约化 0/12；公平 B 显式 9/12、约化 2/12；公平联合显式 1/12、约化 0/12；边际关键工况 Te1.5 ne1e17：s/p/d 跨段 +1.012pp→叠加 FG 内部增量 +1.299pp（累计 -0.287pp）→FGSPD +0.0034pp→低态 +0.0021pp；近简并审计：新激发最大速率 1.960e-8 为旧最大 6.624e-10 的 29.6 倍，能隙 <0.01 eV 的 1,566 对占新激发速率和 91.8%，剔除 <0.01 eV 新对后 Te1.5 ne1e17 为 -0.451pp/主非弱线 35.6%（仍超）、ne1e18 -0.837pp 与准中性 -1.107pp 仍通过；净通量相消放大工况（M5→M6 显式 fixed_Te2_ne1e17、公平 A 显式 quasineutral_Te1）已标注；`docs/CRV13_M6_REGRESSION_SUMMARY.json`。
- [x] 交付：报告 `docs/CRV13_M6_REPORT.zh.md`、资产清单 `docs/CRV13_M6_ASSET_MANIFEST.json`（111 项、1293138543 字节、隔离恢复 SHA-256 全一致）、`tests/test_crv13_m6_closure.py` 6 项与冻结 M4/M5/CR 测试共 51 项通过；保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。
- [ ] 未闭合：HI_SPD 内部 16,770 对、其余 8 个 FG 组态↔s/p/d 24,960 对、FG 同组态 792 对、低态剩余 46 对；Te1.5 ne1e17 主非弱线仍超 10%；约化模型 18 个方向冲突过程及低密度约化偏差；低能 DR 终态；n>20、RR 高角动量尾部、Ar II 激发态电离边界与实验 E4–E6。
- [ ] 收尾：全量回归、独立只读审查与 PR。
## 2026-12-26 CR v1.3 M7 碰撞网络最终收口、约化/物理验收与 Ar II 尾部准备状态

- [x] M7-01 模型科学对照：从 M6E20 修复旧 38 对反转详细平衡并直接裁剪 C10/E15；公共能级/跃迁/过程逐条一致；旧 38 对修复在 12 工况最大影响 E20 0.0069pp/可见谱线 0.0067%/净高态率 0.169%，E15 0.0078pp/0.0074%/0.332%，全部 12 工况判据通过；`docs/CRV13_M7_MODEL_CONTROL_SUMMARY.json`。
- [x] M7-02 剩余 FAC 碰撞计算：完成并装配 42,567 对（85,134 条过程）：剩余 FG↔s/p/d 24,960、s/p/d 段内跨 n 13,520 + 同 n 3,250、FG 同组态 792、低态 4p–4p 45；低态剩余 15 对（14 对 4s(J=0)→FG 在 FAC low_fg 无正速率块 + 1 对 4s–4p 零速率，真实记录）；60 个源结构，映射失配 0、最小混合重叠 0.725、打印公式最大误差 7.42e-5、反转块 68 个反算误差 4.78e-16；M7E20 560/86,260/259,967、M7E15 430/46,454/144,917、M7R20 306/22,114/66,673、M7R15 303/21,477/65,161、M7C10 300/20,836/63,667；R20/R15 保留非映射显式过程 63,667 条；`docs/CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json`。
- [x] M7-03 主要谱线阻塞：Te1.5 ne1e17 最大可见主非弱线 rad:ArI:T12->ArI:T04（+36.35%，1.798e-5→2.452e-5 W m^-2 sr^-1）；精确伴随线性响应分解与布居变化一致，单条 crv13_m6_fac_excitation:ArI:T04->ArI:T12 贡献 +3.5556e8 m^-3（占 Δn 100.6%），分组 m6_low +3.5317e8、m6_fg_internal -3.9249e7、m6_spd_cross +3.9069e7；`docs/CRV13_M7_LINE_BLOCKING_SUMMARY.json`。
- [x] M7-04 约化与物理验收：M7E20 显式为主证据；精确消元复现显式（最大相对布居差 4.64e-10）；统计权重 R20 相对显式关键工况 max 分数差 1.585pp（Te1.5 ne1e17 ArI +1.585pp、可见 1.99%、主非弱线 3.2%、净高态率 54.91% 未过；ne1e18/quasi 全部通过）；超能级聚合丢失显式碰撞交换通量份额 ≤7.5e-5（内部 12,740 条 + 方向冲突 23,094 条显式过程，对应 350 个聚合方向冲突键）；决策 KEEP_EXPLICIT_AS_PRIMARY_EVIDENCE_REDUCED_NOT_FOR_LOW_DENSITY_ACCEPTANCE；`docs/CRV13_M7_EXACT_REDUCTION_SUMMARY.json`、`docs/CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json`。
- [x] M7-04 高精度对照与 Ar II 尾部准备：完整 n=11–20 s/p/d 261 级结构重算 15d→16p 120 对与 15p→16s 40 对；与 M6 spd4 分块结构（非 M7 focused 结构）比值中位 1.323/1.050；全网格最大相对差 252.94/117.54 来自普通能隙约 0.176/0.179 eV 的对（不在 <0.01 eV 近简并子集），近简并 64/20 对最大相对差 8.15/2.38，披露结构敏感性不限于近简并且未覆盖 M7 focused 结构；Ar II 45 态中专用电离截面 10 态、缺口 35 态；Ar II→Ar I 复合仅母态 ArII:T01/T02（43 激发态母态缺失），RR 1011/TBR 1005/DR 2，n>20 尾部与 DR 终态分布未闭合；8/8 本地 OPEN-ADAS 文件盘点；`docs/CRV13_M7_HIGHPREC_CHECK_SUMMARY.json`、`docs/CRV13_M7_AR2_TAIL_PREPARATION_SUMMARY.json`。
- [x] M7-05 12 工况回归（原 2pp/10% 预算不变）：M6→M7 显式 Te1.5 ne1e17 ArI +7.137pp（可见 10.54%、主非弱线 16.34%、净高态率 67.64% 未过）、ne1e18 +1.882pp（主非弱线 13.50% 未过）、quasi +2.490pp（主非弱线 13.65% 未过）；M6→M7 约化 ne1e17 +1.085pp（净高态率 45.72% 未过）、ne1e18 +0.479pp 与 quasi +0.680pp 通过；公平 A 显式 4/12、公平 B 显式 4/12、公平 B 约化 3/12、联合显式 4/12；边际阶段 spd_internal 累计 +6.9921pp（增量 +6.9852pp）为主因，fgspd 增量 +0.1521pp、fgsame +0.0068pp、旧38 +0.0069pp、低态 4p–4p +0.0001pp；净通量相消放大仅 quasineutral_Te1（显式 M6→M7）；剔除 M7 新增 <0.01eV 8,584 条过程后 Te1.5 ne1e17 ArI +3.633pp（主非弱线 9.29% 通过，但 2pp 与净高态率 32.14% 未过），ne1e18 +0.835pp 与 quasi +1.088pp 通过；`docs/CRV13_M7_REGRESSION_SUMMARY.json`、`docs/CRV13_M7_NEAR_DEGENERATE_SENSITIVITY_SUMMARY.json`。
- [x] 交付：报告 `docs/CRV13_M7_REPORT.zh.md`、资产清单 `docs/CRV13_M7_ASSET_MANIFEST.json`（221 项、1,737,782,839 字节，隔离恢复 SHA-256 全一致）、`tests/test_crv13_m7_closure.py` 8 项；保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。
- [ ] 未闭合：近简并速率结构敏感性（高精度完整结构对照仅 2 个小样本；需更完整结构/方法复核）、约化低密度偏差与方向冲突聚合丢失、低态剩余 15 对无正速率块/零速率（14 4s(J=0)→FG + 1 4s–4p）、Ar II 激发态电离 35 态缺口、RR/DR n>20 尾部与 43 激发态母态/DR 终态分布、实验 E4–E6；M6E20 冻结模型保留原 38 个继承反转块。
- [x] 收尾：全量 CI 等价 pytest 3959 passed/38 skipped/420 deselected/6 warnings in 1360.52 s；ruff 全通过、mypy 533 文件 0 问题、架构守卫 19/19、教材检查通过；二次只读复核 23edfee APPROVE；PR 基于 codex/crv13-m6-collision-closure。
## 2026-12-26 CR v1.3 M8 复合/电离尾部闭合、DR 终态约束与物理验收状态

- [x] M8-01 Ar II 激发态电离闭合：用本地 AKD-68 密网格联合 CI（116 Ar II + 5 Ar III）闭合 21/35 个 M7 缺口态（8 个 4s、13 个 4p；T03 探针经 FAC 3s1 能级 −5.174 eV、阈值与终态通道核验后拒绝）；4s/4p 配置+2J+能量序 21 行映射完整记录；Te=2 eV FAC/基线总率比 1.074–4.250（中位 3.762）；FAC 总率含 Ar III 1D2/1S0 额外终态（T33 99.7%、T21 64.5%、T20 46.5% 已披露）；保留 ArIII 3P 分支份额并重建全部 63/63 条配对 TBR（含 12 条 akd87_tbr；无缺失反向过程），基线/新缩放误差 2.04e-9/2.04e-9；M8E20_fac_ar2_ionization 560 态/259,967 过程；关键工况相对 M7E20 最大电荷变化 0.00116 pp、全部判据通过；剩余 14 个缺口态（T03 + 5 个高价 3d + 8 个 AKD87 5s/4d）；`docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json`。
- [x] M8-02 高 n RR 尾部：FAC 聚焦结构完成 n=21..26 s/p/d（18 组态正块），按上能级简并度和 6 归一；Te=2 eV 尾部 RR 8.325e-21 m^3/s（Te1.5 1.247e-20、Te3 4.744e-21），占 AKD-97 tier15 的 1.67%；n=21..26 对数斜率 -0.0419；n=21..26 能级阈值畸变（约 0.21 vs 物理 0.03 eV）导致壳层率约为 n19 趋势的 2.4 倍，仅作探索性聚焦结构估计，不外推、不改写 CR 模型；n=27..30 能级位于 Ar II 3p5 上方（~16.6 vs 14.5 eV）无 RR 块记录为数值边界；高-l 尾部仍开放；`docs/CRV13_M8_RR_TAIL_SUMMARY.json`。
- [x] M8-03 DR 终态约束：本地无 ADF09 态分辨数据（adf09=false），保持 Arnold 2017 每母态总率约束；A 基态 ArI:T01、B 4s 统计分配（T02–T05）、C 4p 统计分配（T06–T15）三情景每母态 DR 通量最大相对守恒误差 ≤2.94e-16；关键工况 ArI 最大变化 B -0.00249 pp/C -0.00598 pp，全部判据通过；终态分配敏感性已量化且不伪造分支；`docs/CRV13_M8_DR_TERMINAL_CONSTRAINTS_SUMMARY.json`。
- [x] 交付：报告 `docs/CRV13_M8_REPORT.zh.md`、资产清单 `docs/CRV13_M8_ASSET_MANIFEST.json`（17 项、468,340,415 字节，隔离恢复 SHA-256 全一致）、`tests/test_crv13_m8_closure.py` 5 项；保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。
- [ ] 未闭合：14 个 Ar II 电离缺口态（T03 + T17/T18/T19/T22/T23 + 8 个 AKD87 5s/4d）、4s/4p 研究候选身份复核、RR n≥27 与高-l f/g/h/i 尾部、n21..26 能级/阈值畸变、M8 聚焦结构 vs 完整结构速率对照、无本地 ADF09 终态分辨数据、实验 E4–E6。
- [x] 收尾：全量 CI 等价 pytest 3964 passed/38 skipped/420 deselected/6 warnings in 1361.82 s；ruff 全通过、mypy 533 文件 0 问题、架构守卫 19/19、教材检查通过；二次只读复核 ef982ba APPROVE；PR 基于 codex/crv13-m7-final-network-closure。

## 2026-12-27 CR v1.3 M9 Ar I/Ar II 闭合可用版状态

- [x] M9-01 堆叠阻塞收口：#70 CI 拆分便携摘要断言与本地资产验收；#69 约化丢失通量去双重加权重算（关键工况 0.036%/0.104%/0.271%/0.241%），M7 速率差字段改 s^-1；#68 历史比较改由同源裁剪 A/B 覆盖。
- [x] M9-02 高态 s/p/d 内部碰撞：全部 16,770 对（33,540 方向过程）排序；同 n 3,250 对（6,500 过程）用 131 能级完整带 FAC 替换 focused（逐对共同基组映射、公式/打印速率校核、真实阈值记录），跨 n 13,520 对保留 focused 仅排序；M9 统一显式模型 560 态/260,051 过程，SHA-256 `f1d190bb88d346722b7d862418c4d3f503e777c5ae3851c10a227c206b5e8dcd`；关键工况最大电荷变化 0.03347 pp、判据全过；`docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json`。
- [x] M9-03 分支电离/TBR：21 个闭合 Ar II 态映射 FAC 密网格 Ar III 3p4 五终态，新增 105 电离 + 105 TBR、替换 63+63（9/105 分支在 dense.cir 无速率块，保留显式零值并披露）；统一阈值 IP=27.636772 eV，TBR 往返误差基线 2.04e-09/分支 0.0e+00；相对 M8 最大电荷变化 2.43e-08 pp、四关键工况全过；`docs/CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json`。
- [x] M9-03 尾部/复合/DR：AKD-97 n=10–19 幂律（斜率 -1.962）外推 n=21..30 经验 RR 尾部 3.4175e-21 m^3/s @2 eV（0.686% tier15，高-l 缺失估计 7.16%），不并入模型；剩余 14 个电离缺口态 Te1.5/ne1e17 通量份额 7.17%；43 个激发 Ar II 复合母态 Kramers-like 上界/基态 RR 1.25e-06（bound 非 rate）；M9 DR 追加高显式态统计分配 D 情景（490 态、总通量守恒 1.5e-14、关键工况最大电荷变化 0.169 pp、判据全过）；`docs/CRV13_M9_TAIL_RECOMBINATION_SUMMARY.json`、`docs/CRV13_M9_DR_SENSITIVITY_SUMMARY.json`。
- [x] M9-04 全工况验收：M9 唯一显式基线（560 态/260,051 过程）原 12 工况相对 M8E20 12/12 PASS、求解器全接受；同源公平 A/B 段 4/12 与 4/12；6 离网格/扫描工况通过；基态与 20% 亚稳态初始化瞬态采用精确矩阵指数传播与增广积分，21/41 网格弛豫时间差 0.0103 s、末态-稳态差 1.60e-06、梯形网格诊断差约 1.09%（仅诊断），守恒/非负/残差/准中性/谱线绝对亮度随结果返回；`docs/CRV13_M9_ACCEPTANCE_SUMMARY.json`。
- [x] M9-05 可用版交付：注册 `crv13_m9_explicit_560`（role=`explicit_research_candidate`，research_only=true，production_admission=false，SHA-256 `f1d190bb88d346722b7d862418c4d3f503e777c5ae3851c10a227c206b5e8dcd`，本地稳定副本 `outputs/crv13_m9_release/M9E20_explicit_560_dataset.json` + 溯源 CSV），隔离恢复与三组统一入口示例实际输出 560 态布居/价态分数/谱线（最大残差 1.34e-21，全部 explicit_asset_root）；默认保持 crv12_306state；报告 `docs/CRV13_M9_REPORT.zh.md`、资产清单 42 项/504,302,380 字节、`tests/test_crv13_m9_closure.py`。
- [ ] 未闭合：跨 n s/p/d 13,520 对完整带重算；14 个 Ar II 电离缺口态；43 个激发 Ar II 复合母态态分辨速率；n>20 与高-l RR 尾部；DR 态分辨终态数据；连续域外推与实验 E4–E6。
- [x] 收尾：M7–M9 closure tests 23 passed（M9 9、M7 8、M8 6，含本地资产校验）；ruff 全通过、mypy 533 文件 0 问题、架构守卫 19/19、教材检查通过；全量 CI 等价 pytest 3971 passed、1 failed（test_m1_recovery_results_browser.py::test_http_read_only_headers_byte_exact_download_and_origin 套接字超时，单独复跑 1 passed）、38 skipped、422 deselected、6 warnings（1370.75 s）；二次独立只读复审 APPROVE。

## 2026-12-27 CR v1.3 M10 最后一次集中物理收口状态

- [x] M10-01 发布阻塞修复：适用域改用同源截断 A/B（有限域 4/12，A 4/12、B 4/12）；受限工况显式失败判据+误差上界（最大 10.60 pp），离网格探索性状态；LOS 统一 0.05 m/CLI `--los-m`/线性验证；瞬态 BDF+增广积分+矩阵指数交叉核验（质量 ≤1.05e-10、积分差 ≤8.46e-05）；M9 发布 P2（restore_mode/验证项表述）修正。
- [x] M10-02 跨 n 完整带：20 个 n 对 131 能级完整带 FAC 全部完成（13520 对 vs focused 13520），分批替换并记录 4 关键工况影响；最终替换 27040 条 focused 过程、加入 27040 条完整带过程；`docs/CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json`。
- [x] M10-03 3d 缺口/尾部：密网格 CI 闭合 5 个主导 3d 缺口态（T17/T18/T19/T22/T23；15+15 替换为 25+25，缺失 5 分支显式零值披露）；剩余 9 缺口态通量份额 0.0051%；审计 9+5=14 条缺失分支零值过程；建立 n>20 与 n>20+高-l 两个过程级尾部闭合变体（最大电荷变化 ≤1.78e-01 pp，判据全过）；`docs/CRV13_M10_AR2_3D_GAP_SUMMARY.json`、`docs/CRV13_M10_TAIL_VARIANTS_SUMMARY.json`。
- [x] M10-04 最终验收：冻结 M10 显式模型 560 态/260,071 过程（SHA-256 `f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac`）；12 工况逐项同源截断 A/B 有限域 4/12；M10 vs M9 物理更新判据 12/12（最大电荷变化 0.42298 pp）；6 离网格/扫描工况、独立 BDF/矩阵指数瞬态、质量守恒、弛豫/末态、稳态谱线/LOS 一致均通过；`docs/CRV13_M10_ACCEPTANCE_SUMMARY.json`。
- [x] M10-05 注册与交付：`crv13_m10_explicit_560`（role=`explicit_research_candidate`，research_only=true，production_admission=false，SHA-256 `f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac`），本地稳定副本/溯源、隔离与系统临时目录跨目录恢复、四类统一入口示例（有限域主域、有限域 LOS 2×、受限扫描带误差、离网格探索性）实际输出 560 态布居/价态分数/谱线；资产 122 项/515,310,280 字节；报告 `docs/CRV13_M10_REPORT.zh.md`、`tests/test_crv13_m10_closure.py`；默认保持 crv12_306state。
- [ ] 未闭合：T03+8 个 AKD87 4d/5s 缺口态（剩余通量 0.0051%）；经验高 n/高 l 尾部与 sink 代理；DR 态分辨终态；受限 8 工况与连续域；实验 E4–E6。
- [x] 收尾：M7–M10 closure tests 31 passed（M10 8、M9 9、M8 6、M7 8，含本地资产校验）；ruff 全通过、mypy 533 文件 0 问题、架构守卫 19/19、教材检查通过；全量 CI 等价 pytest 3979 passed、38 skipped、423 deselected、6 warnings（1374.32 s）；独立只读复审：首轮 1 Required（四份文档字节数）+若干 Minor 已修复并同步刷新资产清单（122 项/515,310,280 字节），二次复审 APPROVE（无 Critical/Required）

## 2026-12-27 McElroy 2024 Ar II 权威数据接入与受控模型替换状态

- [x] 来源接入与解析：现有 Atomic Data Hub 注册 `mcelroy_ar2_2024_correct_bp_3`（来源记录 DOI `10.1016/j.jqsrt.2024.109080`、授权范围/日期、原始 SHA-256 `2326a928c4cb42478844e59eafa69d3604003bc48b6b22d55472b086d6791100`、清单 `data/manifests/mcelroy_ar2_2024.yaml`；原始 DAT 仅本地不入库）；新增 `parse_adf04_fixed_ityp3` 固定列解析（首 8 字符双 4 字符索引、22×8 字符 A+20 Υ+有符号 Born/Bethe 极限、禁止空白切分与截面误读）与 `mcelroy_ar2_adf04_fixed` 适配、可选 `born_bethe_limit`、Υ→SI Maxwellian 速率并严格验证详细平衡；`docs/MCELROY_2024_AR2_SOURCE_AUDIT_SUMMARY.json` PASS。
- [x] 解析验收：250 态/31,125 唯一对/622,500 正 Υ/20 温度；10000 K 基态细结构 2→1 A=0.0527 s^-1、Υ=3.50、ΔE=0.17750 eV、k_exc≈6.145e-14 m³/s、k_deexc≈1.510e-13 m³/s；全部原生跃迁详细平衡最大相对误差 6.58e-16；有符号极限 -1530 到 476（8,101 负/22,846 正/178 零）；6,662 个极小 A 与 7 对等能审计；ColRadPy 1.1 交叉验证复现 250 态/20 温度/31,125 对/A/Υ 但空白切分丢失 8,101 个负极限符号（固定列解析器权威）。
- [x] 45 态身份映射与源 A 对照：M10 原 45 个 Ar II 态 45/45 一对一，39 单候选+6 组歧义按 NIST/模型能量分辨（次候选 >1.48 eV），最大 McElroy-模型能量差 9.60e-6 eV，简并度全一致，禁止序号匹配；NIST 实验 A 优先保留 182/182 重叠跃迁，McElroy 独有 808 对，比值 1.917e-4–771.6（中位 1.027）；映射 45 态中 97 个极小 A 对审计；`docs/MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json` PASS。
- [x] 45 态单因素统一研究候选：在 M10 560 态网络上移除 1,962 条旧 `openadas-adf04-ssh42` 内部 Ar II 过程、加入 1,980 条 McElroy 过程，过程数 260,071→260,089，86,260 条辐射跃迁（NIST 优先）与跨价态保持不变；模型 SHA-256 `19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477`；12 工况与两类瞬态完成（质量守恒误差 ≤3.06e-11、末态/稳态差 8.2e-7），但固定 2 pp/10% 回归验收 0/12（最大价态变化 0.886 pp、可见 NIR 最大变化 80.62%、主非弱线最大 88.90%、12/12 关键线比超限）；默认保持 `crv12_306state`，不宣称验收通过。
- [x] 独立 250 态内部 CR 对照：250 态/31,118 碰撞对（7 对等能跳过）/62,236 内部过程，31,118 辐射跃迁（NIST 优先 282 对）；45→250 激发态总分差 ≤3.98e-5、匹配 45 态布居差 ≤3.98e-5、关键线比变化 ≤4.70%，可见线总和 -11.58% 到 +34.78%、全带 +0.75% 到 +15.79%、新增 9,493 条可见线；205 个新态跨价态连接未计算、未置零、不宣称闭合，不晋升统一模型候选；`docs/MCELROY_2024_AR2_250STATE_COMPARISON_SUMMARY.json` PASS。
- [x] M9 旧适用域误标核对：基础 readiness 分支已修复（`HISTORICAL_MODEL_UPDATE_ONLY`，`truncation_passed=null`），`tests/test_crv13_m10_readiness.py` 12 工况测试通过；M10 保持 `same_source_cutoff_and_solver`。
- [x] 统一模型发布/报告/文档：注册仅可选 `crv13_mcelroy45_explicit_560`（explicit_research_candidate，research_only=true，production_admission=false，无适用域证据绑定，入口返回 `NO_EVIDENCE_BOUND`），隔离与系统临时目录恢复、显式资产根示例通过；资产清单 9 项/502,179,413 字节；报告 `docs/MCELROY_2024_AR2_REPORT.zh.md`、许可/引用、README/docs 索引/状态/架构已同步。
- [ ] 未闭合：单因素回归验收 0/12（关键 ArII 线比与可见/主非弱线差异显著），默认模型不切换；250 态 205 个新态跨价态连接、实验 E4–E6 与生产准入未闭合。
- [x] 收尾：McElroy targeted tests 14 passed（含本地 raw/processed 3 项及新增 M9 适用域回归测试）、ruff 全通过、mypy 534 文件 0 问题、教材检查/全栈 verify 通过；全量 CI 等价 pytest 4008 passed、38 skipped、426 deselected、6 warnings（1539.66 s；新增 M9 回归测试随后定向通过）；独立只读复审 APPROVE（固定提交 192b92c；全新只读会话；Critical 0/Required 0/Suggestion 4；已补充报告披露新增 9 对、源沉积-模型能隙差 1.58e-5 eV 与线性 Te 插值边界，强化来源记录测试；审查字段记录于 PR）。

## 2026-12-27 R2 架构收口（McElroy45 优先研究系统）状态

- [x] P0 统一主架构与三端入口：新增注册表驱动 `list_cr_research_models`/`GET /api/scene-lab/virtual/coupled-cr/models`，移除 `scene_lab.py` 与 `CRResearchPanel.tsx` 的模型硬编码白名单；CLI `cr-models/cr-restore/cr-research`、API、浏览器工作台共用 `cr_research` + `solve_and_measure` 与同一条件/观测身份；页面最小展示 Ar I/II/III 分数、关键线、源谱/仪器观测、适用域警告与完整 JSON 导出；缺资产/错哈希/未知模型/非法温度/内部模型准中性均显式拒绝。真实 McElroy45 独立目录、显式资产根三端同工况逐字段一致（hash `19ad000b…bf477`、条件身份/观测身份/布居/谱线/仪器计数相同，浏览器下载 JSON 核验）；`docs/R2_INTEGRATION_SUMMARY.json` PASS。
- [x] P0 统一数据产品与资产迁移：新增 `arspectwin.atomic.mcelroy_product` 与可重放构建入口 `scripts/build_mcelroy_ar2_data_product.py`（source→身份映射证据核验→Υ→SI 转换→45 态候选/250 内部对照装配→求解校验→注册表/清单→bundle），历史脚本保留审计/兼容用途；新增 `arspec cr-package/cr-restore` 与 hash-locked bundle（模型、provenance、BUNDLE_MANIFEST、来源/许可/DOI 恢复说明）；全新系统临时目录+独立资产根恢复/运行验证通过，默认仍 `crv12_306state`；`docs/R2_DATA_PRODUCT_SUMMARY.json` PASS。
- [x] P1 McElroy 科学证据：981 对旧/新共同通道 + 9 对新增通道逐通道比较，981 共同来源替换主导可见光谱变化、新增 9 对贡献小；434.93/480.74 nm 能级/波长/介质/能隙/简并度/A/单位复核；求解网格温度详细平衡 ≤6.3e-16、离网格线性插值残差最大 0.574 显式量化；三关键工况光谱归因含绝对差/带符号相对差/物种分解/上能级通量分解；旧报告 abs 表头已更正；`docs/R2_MCELROY_EVIDENCE_SUMMARY.json` PASS。
- [x] P1 当前模型同源截断验收：不改变状态/辐射数据，McElroy45 裁剪 C10/E15/E20 公共数据逐条一致，12 工况全算且求解器全接受；当前模型哈希绑定同源截断证据，有限域 2/12（`fixed_Te1_ne1e+18`、`quasineutral_Te1`），受限 10 工况显式失败判据与误差界；来源敏感性相对 M10 0/12 单独披露、不替代物理收敛；`docs/R2_MCELROY_ACCEPTANCE_SUMMARY.json` PASS。
- [x] P1 250 态 Ar II 内部接口：正式登记 `crv13_mcelroy250_internal_ar2`（`internal_comparison_only`，固定 Ar II 密度，仅 fixed_ne；250 态/62,236 正能隙碰撞过程/31,118 辐射跃迁，SHA `79663419…64179`）并进入统一注册表/清单/求解入口；7 对等能碰撞有限 Υ 审计为非禁戒简并混合但受核心正能隙校验暂不纳入求解表（未置零）；6,655 条极小 A 占位/NIST 优先 282 披露；205 新态电离/TBR/RR/DR 全部缺口登记（未置零、不晋升 765 态）；9 剩余缺口态 legacy 非零速率与 14 条 FAC 缺块零占位显式诊断；`docs/R2_250_INTERNAL_AUDIT_SUMMARY.json` PASS。
- [x] 最终文档/验证/交付：README 收敛为唯一当前科研使用说明 + 数据缺口表（历史入口标明审计证据）；ARCHITECTURE/项目状态/CHANGELOG/任务索引/报告更新；ruff 全通过、mypy 535 文件 0 问题、textbook PASSED；架构 19/19 PASS；前端 lint/build/unit 23 passed + e2e 10 passed (1.1m)；本地 Python 3.13 CI 等价全套 4021 passed, 38 skipped, 427 deselected, 6 warnings in 1619.11s (EXIT=0)；真实资产专项与集成脚本 PASS；本机无 Python 3.12，CI 3.12/3.13 matrix 由推送后远端记录。
- [ ] 未闭合：205 新态跨价态连接（电离/TBR/RR/DR）；45 态剩余 9 态专门 FAC 电离/TBR 与 14 条缺失分支；7 对等能碰撞的核心 schema 正能隙扩展审批；离网格插值详细平衡与 log-T 插值敏感性；NIST/McElroy A 差异；默认生产准入与实验 E4–E6。
- [x] 收尾：独立只读复审 APPROVE（固定提交 de25976；全新只读会话；Critical 0/Required 0/Suggestion 6；已修复任务记录重复段、更新项目状态日期并刷新架构合规报告；其余建议记录于 PR）；保持默认 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不自动合并。


## R2 最终交付与架构冻结

- 执行中：McElroy 两套模型表节点限制、可信 bundle 恢复、独立三端验证和科学展示。
- 待验证：12 工况复算、历史模型回归、完整 CI 和最终提交独立审查。

## R2.1 科研使用专项

- R2 合并后主线 `9055045` 的 Python 3.12、3.13 和前端 CI 通过；四套模型归档恢复及严格、受限真实工作台验收通过。详细证据在本地 `reports/r2-release-9055045`。
- R2.1 已验证离线温度原型、三模型共享算例和四类缺口排序。实际工作台仪器对照保持源谱不变。生产速率策略仍冻结，交付证据见本地 `reports/r2-1-research-9055045`。

## R2.2 连续温度与物理数据闭合

- 已完成：PR #77 合并至 main 3165a11；离线研究提交 988e79a 已恢复，三方法和三模型真实结果在本地。
- 已验证：14 缺块逐对及批量复算、T03 五终态候选速率、7 对等能守恒、18 份域外离网格光谱。T03 阈值、终态映射及 FAC 单位尚待核验。
- 待批准：选定连续温度策略后接入共享求值器和独立科研模型。保持既有模型与科学门禁。
- 待验证：合并后主线 CI、数据候选身份和 12 工况评估。实际生成的本地资产和计算日志须登记哈希与来源。
- 接续：固定提交｜Codex Desktop｜gpt-6.1-terra（实际可用性由接手者核实）｜high、全新独立只读｜核对科学数据身份、计算与门禁｜提交 Critical/Required 审查结论及证据。

## R3.0 氩 CR 工作台

- 已验证。PR #78 主线 7741d07 的 Python 3.12、3.13 和前端 CI 都通过。新分支复用四套已恢复资产和既有服务。
- 已完成。求解验收拒绝字段缺失及不适用的准中性值。工作台支持光程、仪器像素数、模型资料、数值判读、布居查询、JSON 和四类 CSV。
- 已验证。四套资产、Python 两版本各 56 项、Chromium 11 项及 19 项架构守卫通过。12 工况复算数值 12/12、同源截断 2/12。真实计算、截图和科研图见本地 reports/r3-ar-cr-7741d07。
- 受阻。连续温度正式入口仍待物理算法审批。T03 与其他缺口候选待阈值、单位和态映射验收。
- 接续。R3 固定提交｜Codex Desktop｜gpt-6.2-sol（平台可用性需核实）｜high、全新独立只读｜核验数值验收及科学身份｜对照浏览器实跑、四资产哈希和历史适用域。
