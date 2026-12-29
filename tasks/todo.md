## 2026-12-23 Paper 1 连续科研开发（ATM-03R—ATM-07）

1. **改动**。新增 `scripts/paper01_common.py` 与 `run_atm03r_audit.py`、`run_atm04_robust_inversion.py`、`run_atm05_identifiability.py`、`run_atm06_instrument_limits.py`、`run_atm07_mismatch_uncertainty.py`、`build_paper01_figures.py`、`build_paper01_evidence_index.py`、`tests/test_paper01_milestones.py` 与 `docs/PAPER01_ATM03R_ATM07_RESEARCH_REPORT.zh.md`；在本地 `outputs/paper01-instrument-aware-identifiability/` 生成各里程碑 run、15 幅图及统一证据索引。
2. **能力**。完成数据分层/真值隔离/完整性负例、稳健策略对照、Te-ne 目标面/局部灵敏度/profile/多起点/干扰参数分析、扩展仪器设计/扰动扫描、失配控制消融与 400 次重复反演统计、图稿 v2 与可重放证据索引；不新增平行求解器，不改生产物理/门禁/冻结契约。
3. **命令与结果**。实际运行：ATM-03R `d2e3f4a5b6c7`（split 60/20/64、0 跨组、真值隔离负例通过、完整性三负例拒绝）；ATM-04 `d4e5f6a7b8c9`（128 行，字典/分阶段历史盲测 25/26 收敛、15 精度通过）；ATM-05 `a1b2c3d4e5f6`（秩 2/条件数 521.69/弱方向 ne、profile 与干扰参数膨胀）；ATM-06 `a7b8c9d0e1f2`（75 设计/65 可行/21 代表/19 扰动，所需 SNR 45.9–160.4）；ATM-07 `b8c9d0e1f2a3`（400 次真实 WLS 全收敛，false-reliable 68%–77%）；图稿 `4567abcd8901` 15 幅；证据索引 `5678abcd9012`。`pytest ...`（P1 7 + ATM-03 3 + Paper1 1 文件）→ 55 passed；Ruff、mypy、19 项守卫、verify、教材检查通过。
4. **科学影响**。全 E3 理论与合成计算；无生产物理/数值/门禁修改；揭示 ne 弱方向与路径/尺度/库存/速率强简并、残差可靠不等于参数准确、速率失配漏拒诊、仪器采样/SNR 信息极限与公开 15 态 EEDF 单因素偏差；禁止将 Ar II Maxwellian 速率外推任意 EEDF；未宣称 E4–E6 或生产批准。
5. **已知问题与未运行项**。ATM-04 以 29 线代理重算全部 26+6 工况，历史 128 像素逐像素多初值重算为计算检查点；ATM-05 17×17 目标网格仅 1 格落入局部置信域，需自适应细化；ATM-06/07 噪声为合成代理/参数化情景，非真实标定/物理概率分布；同模型核心字典引导 87.5% 未达 90% 目标；Suggestion 项未全部清理；未推送/创建 PR/运行远端 CI。
6. **接续计划**。按里程碑提交并运行最终门禁；由负责人授权后推送/创建 PR，并对固定提交做独立只读审查。后续根据算力补齐 128 像素逐像素多初值重算、自适应目标网格、更多噪声种子与真实仪器标定边界；继续禁止把合成结果表述为真实实验验证。接手建议：任务与起始提交｜Paper 1 连续里程碑固定提交独立只读审查与计算检查点补齐，起点本轮提交；智能体或平台｜独立只读审查会话或 Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现、`high`；选择理由｜需核对代理观测边界、统计标签口径、图稿规范与 E3 证据；交付与验收｜无未闭环 Critical/Required、门禁通过、冻结身份不变、产物可复现。

## 2026-12-22 P1 独立审查 Required 修复

1. **改动**。按独立只读审查修复 6 项 Required：修正报告数字/措辞与任务记录耗时；P1-05 移除 WLS 失败时回退真值、校验 profile `success` 并对不可用覆盖率留空、使用行数无关种子（保持当前抽样）；P1-00 增加验证文件 SHA-256 绑定与必需输入硬失败；P1-03/04/05/06 将占位身份哈希改为实际模型/通道哈希，P1-06 仪器 EEDF provenance 改为显式真值语义；补充 8 项回归测试。
2. **能力**。失败输入不再静默产生虚假覆盖率/缺字段摘要；推理问题携带实际模型/观测通道身份；报告数值与本地运行证据、标签分母口径一致；测试覆盖可靠性标签、信息量 CI、公开线序、可信掩码与输入哈希。
3. **命令与结果**。修正后脚本复验：`run_p1_baseline_audit.py`（run `b1c2d3e4f5a7`，2.43 s）、`run_p1_single_factor_inversion.py`（run `c2d3e4f5a6b8`，19.00 s）、`run_p1_diagnostic_methods.py`（run `d3e4f5a6b7c9`，11.79 s）均成功且数值口径一致；完整重跑 P1-05（run `e5f6a7b8c9d1`，126.5 s）更新覆盖率口径为 local 1σ 55%–60%、95% 85%–90%，profile 1σ 65%、95% 90%，Te/ne 平均误差 8.3%–9.5%/84%–132%；完整重跑 P1-06（run `f6a7b8c9d0e2`，144.7 s）数值与前次一致；`pytest ...`（P1 7 文件 + ATM-03 3 文件）→ 51 passed；Ruff、mypy 506 文件、19 项架构守卫、`arspectwin.verify`、教材检查通过。
4. **科学影响**。无生产物理公式、常数、算法、容差、门禁或冻结契约修改；全部 E3；报告更正与 provenance/身份哈希修复不改变既有主要科学结论方向。
5. **已知问题与未运行项**。建议性审查项（如 P1-02 未用配置字段、盲测近邻距离阈值、MAP/WLS 优化器路径差异等）保留后续整理；未推送、未创建 PR、未运行远端 CI。
6. **接续计划**。由负责人授权推送/创建 PR；继续由独立只读审查确认 Required 闭环。接手建议：任务与起始提交｜P1 审查修复固定提交独立复审与 P1-05/P1-06 重放，起点本轮提交；智能体或平台｜独立只读审查会话与 Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现、`high`；选择理由｜需核对 Required 闭环、报告数字一致性与 provenance/哈希语义；交付与验收｜无未闭环 Critical/Required、门禁通过、冻结身份不变、产物可复现。

## 2026-12-22 P1-06：可靠性门禁统计与仪器计数 EEDF 对照

1. **改动**。新增 `configs/p1/p1_reliability_statistics_v0.1.0.yaml`、`scripts/run_p1_reliability_statistics.py`、`tests/test_p1_reliability_statistics.py`、报告 `docs/P1_06_RELIABILITY_STATISTICS_REPORT.zh.md`；实现 6 场景 × 30 种子可靠性统计与 P1 4096 像素仪器计数层公开 15 态 EEDF 对照（联合拓扑/速率/EEDF 范围明示）。
2. **能力**。可统计现有可靠性门禁的 false-accept/false-reject 与参数精度 missed-bias；可校验公开 15 态 EEDF 期望计数在 P1 仪器前向与对齐 23 态拟合下的行为；不新增求解器、不改门禁阈值。
3. **命令与结果**。`python scripts/run_p1_reliability_statistics.py --run-id f2a3b4c5d6e7` → 180 可靠性观测 + 2 仪器 EEDF 案例，约 144.0 s；模型匹配 false-reject 2/60，速率失配 false-accept 55/60，公开 EEDF 联合失配接受 0/60，参数 10% 精度仅 10/180 且 missed-bias 104/180；仪器公开 Maxwellian 对照 Te -38.7%/ne 达上界、Druyvesteyn Te -50%/ne -48.1%，均被拒绝；`pytest tests/test_p1_reliability_statistics.py tests/test_p1_instrument_validation_coverage.py tests/test_p1_diagnostic_methods.py tests/test_p1_single_factor_inversion.py tests/test_p1_instrument_scan.py tests/test_p1_baseline_audit.py tests/test_p1_identifiability.py tests/test_atm03_pilot_dataset.py tests/test_atm03_inversion_study.py tests/test_atm03_blind_robustness.py -q` → 43 passed；Ruff 通过；mypy 506 文件通过；19 项架构守卫 failed: 0（已恢复自动生成 docs/reports）；`arspectwin.verify` 通过；`docs/textbook/verify_textbook.py` PASSED。
4. **科学影响**。无生产物理公式、常数、算法、容差、门禁或冻结契约修改；全部 E3；发现现有残差门禁对速率失配高误接受、对 ne 弱方向导致的参数误差无法保证精度，公开 15 态联合失配可被拒绝但不能单一归因 EEDF 形状。
5. **已知问题与未运行项**。公开 15 态仪器对照仅 2 例且为确定性期望计数、80 预算失败已保留；ne 弱方向与速率失配需后续模型不确定性/诊断判据研究，且任何门禁/模型修改需负责人批准；真实仪器标定/E4–E6 未执行；未运行全套门禁/远端 CI；未推送、未创建 PR。
6. **接续计划**。运行 Ruff、mypy、定向 pytest、19 项架构守卫（运行后恢复自动生成 `docs/reports/architecture-*`）、`arspectwin.verify` 与 `docs/textbook/verify_textbook.py`，提交本分支；由负责人授权推送/PR。下一轮先对 P1 分支固定提交做独立只读审查，再由负责人决定是否推进模型不确定性/可靠性判据与仪器噪声标定。接手建议：任务与起始提交｜P1-06 固定提交独立只读审查与 P1 模型不确定性/可靠性判据收口，起点本轮提交；智能体或平台｜独立只读审查会话与 Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现、`high`；选择理由｜需核对门禁误接受/误拒绝统计、公开 EEDF 联合失配边界、仪器预算敏感性与 E3 边界；交付与验收｜无未闭环 Critical/Required、门禁通过、冻结身份不变、产物可复现。

## 2026-12-22 P1-05：仪器计数层失配验证与非线性覆盖率校准

1. **改动**。新增 `configs/p1/p1_instrument_validation_and_coverage_v0.1.0.yaml`、`scripts/run_p1_instrument_validation_coverage.py`、`tests/test_p1_instrument_validation_coverage.py`、报告 `docs/P1_05_INSTRUMENT_VALIDATION_COVERAGE_REPORT.zh.md`；在 P1 4096 像素仪器计数层验证对齐 23 态同模型/速率/中性密度单因素案例；用 29 线代理做 2 工况 × 20 种子的 WLS/profile 覆盖率校准。
2. **能力**。可在真实 P1 仪器前向计数观测上验证绑定同模型路径与显式跨模型绕过路径的偏差/残差/可靠性；可用既有 `profile_wls` 对多个噪声种子做非线性 profile 覆盖率与局部 Fisher 区间对比；不新增求解器、不改门禁。
3. **命令与结果**。`python scripts/run_p1_instrument_validation_coverage.py --run-id c9d0e1f2a3b4` → 4 仪器案例 + 40 覆盖率观测（1740 行 profile 曲线），约 128.9 s；仪器：基线精确 caution，速率高/低 ne -12.02%/+2.59% caution，中性密度 Te +71.5%/ne +900% 拒绝（rchi2=1295.8）；覆盖率：WLS 40/40 收敛，Te/ne 平均误差约 8%/61%–67%，局部 1σ 覆盖 60%–80%，profile 1σ 65%–85%、2σ 90%–100%；`pytest tests/test_p1_instrument_validation_coverage.py tests/test_p1_diagnostic_methods.py tests/test_p1_single_factor_inversion.py tests/test_p1_instrument_scan.py tests/test_p1_baseline_audit.py tests/test_p1_identifiability.py tests/test_atm03_pilot_dataset.py tests/test_atm03_inversion_study.py tests/test_atm03_blind_robustness.py -q` → 40 passed；Ruff 通过；mypy 506 文件通过；19 项架构守卫 failed: 0（已恢复自动生成 docs/reports）；`arspectwin.verify` 通过；`docs/textbook/verify_textbook.py` PASSED。
4. **科学影响**。无生产物理公式、常数、算法、容差、门禁或冻结契约修改；仪器层采用确定性期望计数，覆盖率采用 5% 对数正态线代理，均属 E3；结果显示局部 Fisher 区间存在欠覆盖、非线性 profile 有改善但 20 种子统计仍有限，不能宣称真实仪器可靠性或 E4–E6。
5. **已知问题与未运行项**。仪器计数层 EEDF/拓扑/能隙失配矩阵尚未完成；可靠性门禁误接受/误拒绝完整统计未统一；真实噪声标定/E4–E6 未执行；未运行全套门禁/远端 CI；未推送、未创建 PR。
6. **接续计划**。运行 Ruff、mypy、定向 pytest、19 项架构守卫（运行后恢复自动生成 `docs/reports/architecture-*`）、`arspectwin.verify` 与 `docs/textbook/verify_textbook.py`，提交本分支；由负责人授权推送/PR。下一轮补齐 P1 仪器计数层 EEDF/拓扑/能隙失配与更多噪声种子，再统一可靠性误接受/误拒绝/覆盖率评估。接手建议：任务与起始提交｜P1-05 固定提交独立只读审查与 P1 仪器计数层 EEDF/拓扑失配，起点本轮提交；智能体或平台｜独立只读审查会话与 Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现、`high`；选择理由｜需核对 profile 网格/阈值、局部 Fisher 欠覆盖解释、仪器计数失配一致性与 E3 边界；交付与验收｜无未闭环 Critical/Required、门禁通过、冻结身份不变、产物可复现。

## 2026-12-22 P1-04：诊断方法对照与 P1 仪器计数基线验证

1. **改动**。新增 `configs/p1/p1_diagnostic_methods_v0.1.0.yaml`、`scripts/run_p1_diagnostic_methods.py`、`tests/test_p1_diagnostic_methods.py` 与 `docs/P1_04_DIAGNOSTIC_METHODS_REPORT.zh.md`；在同一批含噪 29 线观测上比较谱线比、WLS、MAP、闭式 Ridge 与信息量 CI 方法；新增 P1 4096 像素仪器计数同模型基线验证。
2. **能力**。可复现地在同一观测与噪声下对比传统谱线比、WLS、MAP、岭回归基线与局部信息量置信区间方法的误差、覆盖率与接受率；可在 P1 仪器 4096 像素计数观测上调用既有耦合 CR 反演；不新增求解器、不改门禁。
3. **命令与结果**。`python scripts/run_p1_diagnostic_methods.py --run-id b8c9d0e1f2a3` → 18 组观测、90 行方法结果、约 12.6 s；域内 WLS Te/ne 8.47%/56.72%，MAP 5.36%/81.79%，Ridge 9.00%/61.65%，谱线比 22.35%/210.1%，信息量 CI 覆盖率 66.7%/83.3%、接受率 0%；速率失配误差增大且 MAP 先验中心与真值重合限制已注明；P1 仪器计数基线精确恢复（0/9.6e-16，3 evals，4.08 s，caution）；`pytest tests/test_p1_diagnostic_methods.py tests/test_p1_single_factor_inversion.py tests/test_p1_instrument_scan.py tests/test_p1_baseline_audit.py tests/test_p1_identifiability.py tests/test_atm03_pilot_dataset.py tests/test_atm03_inversion_study.py tests/test_atm03_blind_robustness.py -q` → 36 passed；Ruff 通过；mypy 506 文件通过；19 项架构守卫 failed: 0（已恢复自动生成 docs/reports）；`arspectwin.verify` 通过；`docs/textbook/verify_textbook.py` PASSED。
4. **科学影响**。无生产物理公式、常数、算法、容差、门禁或冻结契约修改；观测为 5% 对数正态噪声的线阵代理与 P1 仪器参考基线，全部 E3；说明 ne 弱方向在多种算法中均导致较大误差，信息量接受阈值与先验中心会显著影响结论，不能宣称真实仪器性能或 E4–E6。
5. **已知问题与未运行项**。未安装 scikit-learn，以闭式 Ridge 替代 RF 基线并在配置/报告中明示；P1 仪器计数层完整单因素失配矩阵、非线性 profile 覆盖率与更多噪声种子未完成；真实仪器标定/E4–E6 未执行；未运行全套门禁/远端 CI；未推送、未创建 PR。
6. **接续计划**。运行 Ruff、mypy、定向 pytest、19 项架构守卫（运行后恢复自动生成 `docs/reports/architecture-*`）、`arspectwin.verify` 与 `docs/textbook/verify_textbook.py`，提交本分支；由负责人授权推送/PR。下一轮在 P1 仪器计数层扩展单因素失配与方法对照，并做非线性 profile 覆盖率与多噪声种子统计。接手建议：任务与起始提交｜P1-04 固定提交独立只读审查与 P1 仪器计数层失配矩阵，起点本轮提交；智能体或平台｜独立只读审查会话与 Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现、`high`；选择理由｜需核对方法公平性、MAP 先验中心影响、Ridge 替代 RF 说明与 E3 边界；交付与验收｜无未闭环 Critical/Required、门禁通过、冻结身份不变、产物可复现。

## 2026-12-22 P1-03：受控单因素失配反演矩阵

1. **改动**。新增 `configs/p1/p1_single_factor_inversion_v0.1.0.yaml`、`scripts/run_p1_single_factor_inversion.py`、`tests/test_p1_single_factor_inversion.py` 与 `docs/P1_03_SINGLE_FACTOR_INVERSION_REPORT.zh.md`；在对齐 23 态与公开 15 态模型内分别建立单因素失配反演算例，复用 `BoundInferenceProblem`/`InferenceProblem`/`solve_inference_problem` 统一栈，不新增求解器。
2. **能力**。可分别隔离速率假设、中性密度/总库存、EEDF 形状与能隙口径对 Te/ne 反演偏差及残差可靠性判定的影响；输出逐案例估计值、相对误差、偏差方向、局部秩/条件数、可靠性原因与残差统计；支持后续在仪器计数层扩展对照。
3. **命令与结果**。`python scripts/run_p1_single_factor_inversion.py --run-id f6a7b8c9d0e1` → 8/8 收敛、18.9 s；对齐对照精确恢复 accepted；速率失配高/低案 ne -12.27%/+2.58% 且均 accepted；中性密度失配 Te +71.3%、ne 达上界约真值 10 倍且 rejected（rchi2=9713.9）；公开 EEDF Druyvesteyn/biMax Te -40%/+50%（边界）、ne -82.75%/-9.22% 均 rejected；能隙失配 1.6e-6/7.8e-6 accepted；公开对照精确恢复但 caution；`pytest tests/test_p1_single_factor_inversion.py tests/test_p1_instrument_scan.py tests/test_p1_baseline_audit.py tests/test_p1_identifiability.py tests/test_atm03_pilot_dataset.py tests/test_atm03_inversion_study.py tests/test_atm03_blind_robustness.py -q` → 32 passed；Ruff 通过；mypy 506 文件通过；19 项架构守卫 failed: 0（已恢复自动生成 docs/reports）；`arspectwin.verify` 通过；`docs/textbook/verify_textbook.py` PASSED。
4. **科学影响**。无生产物理公式、常数、算法、容差、可靠性门禁或冻结契约修改；本轮观测为 29 条线辐亮度受控代理（1% 相对方差、确定性期望值），全部 E3；确认纯 EEDF 形状失配本身可产生显著偏置并被残差拒绝，同时速率失配参数偏差可被残差门禁误接受。
5. **已知问题与未运行项**。尚未在 P1 仪器计数层复核单因素矩阵；光学深度/多因素交互与完整反演层可靠性覆盖率未完成；真实仪器标定/E4–E6 未执行；未运行全套门禁/远端 CI；未推送、未创建 PR。
6. **接续计划**。运行 Ruff、mypy、定向 pytest、19 项架构守卫（运行后恢复自动生成的 `docs/reports/architecture-*`）、`arspectwin.verify` 与 `docs/textbook/verify_textbook.py`，提交本分支；由负责人授权推送/PR。下一轮推进 P1-04：在 P1 仪器计数配置上重复单因素矩阵并开展传统谱线比、WLS/MAP、RF 基线与信息量/可信区间方法对照。接手建议：任务与起始提交｜P1-03 固定提交独立只读审查与 P1-04 算法/仪器计数层对照，起点本轮提交；智能体或平台｜独立只读审查会话与 Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现、`high`；选择理由｜需核对单因素控制是否唯一变化、线阵代理语义、残差误接受/拒绝解释与 E3 边界；交付与验收｜无未闭环 Critical/Required、门禁通过、冻结身份不变、产物可复现。

## 2026-12-22 P1-02：仪器信息损失扫描与可靠性统计校核

1. **改动**。新增 `configs/p1/p1_instrument_scan_v0.1.0.yaml`、`scripts/run_p1_instrument_information.py`、`tests/test_p1_instrument_scan.py` 与 `docs/P1_02_INSTRUMENT_INFORMATION_REPORT.zh.md`；扫描仪器波段/FWHM/采样比设计网格与代表配置，计算仪器计数局部 Fisher/CRLB 与所需 SNR，并调用未修改的 `assess_diagnostic_reliability` 做合成残差统计校准。
2. **能力**。可在 P1 参考工况上比较不同仪器设计的像素预算可行性、条件数、弱方向与达到目标局部精度的 SNR 需求；可对可靠性门禁统计 iid 噪声尺度、聚簇小残差、块状失配和异常值响应；复用既有 CR/仪器/诊断模块，不新增求解器或改门禁阈值。
3. **命令与结果**。`python scripts/run_p1_instrument_information.py --run-id e5f6a7b8c9d0` → 72 设计网格行（67 可行）、26 代表配置、80.0 s；26/26 局部秩 2 且弱方向由 ne 主导，条件数 visible 752–856、full 626–667、nir 628–686，ne 10% 所需 SNR 53–196；可靠性校准：尺度 0.5 全 reliable，尺度 1.0 191 reliable/9 caution，尺度 2/3 全 rejected，无噪聚簇小残差 caution，块状失配 ≥2 与异常值全 rejected；`pytest tests/test_p1_instrument_scan.py tests/test_p1_baseline_audit.py tests/test_p1_identifiability.py tests/test_atm03_pilot_dataset.py tests/test_atm03_inversion_study.py tests/test_atm03_blind_robustness.py -q` → 28 passed；Ruff 通过；mypy 506 文件通过；19 项架构守卫 failed: 0（已恢复自动生成 docs/reports）；`arspectwin.verify` 通过；`docs/textbook/verify_textbook.py` PASSED。
4. **科学影响**。无生产物理公式、常数、算法、容差、科学门禁或冻结契约修改；噪声水平使用显式合成相对高斯代理，噪声实现为局部线性化传播，不是实测探测器标定或完整非线性重拟合；全部保持 E3，不宣称 E4–E6、真实仪器推荐或生产批准。
5. **已知问题与未运行项**。P1-03 反演层面的单因素 EEDF/拓扑/密度/速率矩阵与可靠性覆盖率/误接受率完整校准尚未完成；P1-04 传统 vs ML 诊断对照未开始；P1-02 噪声代理未映射到真实探测器 Poisson/暗噪声/响应标定；未运行全套门禁/远端 CI；未推送、未创建 PR。
6. **接续计划**。运行 Ruff、mypy、定向 pytest、19 项架构守卫（运行后恢复自动生成的 `docs/reports/architecture-*`）、`arspectwin.verify` 与 `docs/textbook/verify_textbook.py`，提交本分支；由负责人授权推送/PR。下一轮进入 P1-03 单因素反演矩阵与 P1-04 诊断算法对照，并固定 P1-02 候选仪器配置用于后续全局简并研究。接手建议：任务与起始提交｜P1-02 固定提交独立只读审查与 P1-03 反演失配矩阵，起点本轮提交；智能体或平台｜独立只读审查会话与 Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现、`high`；选择理由｜需核对合成噪声代理边界、像素预算、Fisher/CRLB 解释与可靠性校准语义；交付与验收｜无未闭环 Critical/Required、门禁通过、冻结身份不变、产物可复现。

## 2026-12-22 P1：科学基线整改与本征可辨识性预研（P1-00 + P1-01A）

1. **改动**。新增 P1 配置 `configs/p1/p1_research_baseline_v0.1.0.yaml`、基线审计脚本 `scripts/run_p1_baseline_audit.py`、本征可辨识性脚本 `scripts/run_p1_identifiability.py`、对应测试 `tests/test_p1_baseline_audit.py`/`tests/test_p1_identifiability.py` 及报告 `docs/P1_BASELINE_AND_IDENTIFIABILITY_REPORT.zh.md`；修正 ATM-03 完整反演、盲测与试点报告的 ne 偏差方向、EEDF 联合失配归因、电荷统计分母及模型身份记录限制。
2. **能力**。可重放地完成物理可行域分类、物理组划分泄漏审计与组隔离策略预览、仪器采样指标与参考前向计数比较、可信掩码辐亮度占比审计、单因素失配矩阵、可靠性历史汇总；在 Te-ne 网格上计算谱线/本征光谱对数灵敏度、SVD/Fisher/弱方向、profile likelihood 与多起点反演；复用既有权威模块，不新增求解器/工作台。
3. **命令与结果**。`python scripts/run_p1_baseline_audit.py --run-id e3f4a5b6c7d8` → 物理可行 120/条件化 12/非物理 12，8/8 组跨集合、26/26 盲测近邻非盲测，P1 仪器 2.458/FWHM，单因素 7 行与光学深度 1 行；`python scripts/run_p1_identifiability.py --run-id d4e5f6a7b8c9` → 12 网格点、72 诊断行、profile 20 行、多起点 4 行全部收敛；`pytest tests/test_p1_baseline_audit.py tests/test_p1_identifiability.py tests/test_atm03_pilot_dataset.py tests/test_atm03_inversion_study.py tests/test_atm03_blind_robustness.py -q` → 23 passed；Ruff 通过；mypy 506 文件通过；19 项架构守卫 failed: 0（已恢复自动生成 docs/reports）；`arspectwin.verify` 通过（后端 43 passed、前端 lint/build）；`docs/textbook/verify_textbook.py` PASSED。
4. **科学影响**。无生产物理公式、常数、默认假设、数值算法、容差、科学门禁或冻结契约修改；全部 E3 理论/合成，未宣称 E4–E6、真实 EEDF/仪器标定或生产批准。确认旧 EEDF 失配结论为密度/拓扑/速率/能隙/EEDF 联合失配；揭示 P1 波段归一化观测对 ne 约束弱且局部满秩不等于可靠诊断。
5. **已知问题与未运行项**。历史 ATM-03 数据生成器的逐样本模型身份、跨模型 provenance 重写、旧脚本 CSV 非有限值处理和输入哈希校验仍未在生成器中修改，已在 P1 报告记录并留待后续 PR；P1-02 仪器系统扫描、可靠性统计校核（误接受/误拒绝/覆盖率）尚未执行；未运行全套门禁/远端 CI；未推送、未创建 PR。
6. **接续计划**。运行 Ruff、mypy、定向 pytest、19 项架构守卫（运行后恢复自动生成的 `docs/reports/architecture-*`）、`arspectwin.verify` 与 `docs/textbook/verify_textbook.py`，提交本分支；由负责人授权推送/PR。下一轮按 P1-02 系统扫描仪器 FWHM、采样间隔/FWHM、波段、SNR 与噪声实现并完成可靠性统计校核。接手建议：任务与起始提交｜P1-00/P1-01A 固定提交独立只读审查与 P1-02 仪器信息损失扫描，起点本轮提交；智能体或平台｜独立只读审查会话与 Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现、`high`；选择理由｜需核对单因素对照隔离、E3 边界、profile/SVD 解释与物理可行域；交付与验收｜无未闭环 Critical/Required、门禁通过、冻结身份不变、研究配置可重放。

## 2026-12-22 ATM-03：盲测反演、参数/噪声扰动与新增异模型失配

1. **改动**。新增 `scripts/run_atm03_blind_robustness.py`：读取完整数据集的盲测划分（26 例）执行同模型 core 盲测、charge 速率失配盲测、EEDF 形状失配盲测；新增代表案例的 4 起点参数扰动、Poisson 噪声种子 101/102 扰动，以及 15 态 Maxwellian/bi-Maxwellian/能隙口径 3 个异模型失配；加入 `--workers` 并行与逐步 CSV 落盘；新增 `tests/test_atm03_blind_robustness.py` 与报告 `docs/ATM_03_BLIND_ROBUSTNESS_REPORT.zh.md`。
2. **能力**。可在完整 144 工况盲测集上批量复用既有统一反演/可辨识性/可靠性栈，显式区分同模型盲测、受控跨模型失配、初始参数扰动与噪声实现扰动；异模型仅绕过 provenance 绑定并标注验证范围，不新增求解器/工作台。
3. **命令与结果**。`.venv/Scripts/python.exe scripts/run_atm03_blind_robustness.py --dataset-run outputs/atm03-aligned-theory-full-v0.1.0/runs/5df7a0ef05d8 --run-id b5c6d7e8f9a0 --workers 3` → 35 算例、884.05 s，本地输出 `outputs/atm03-blind-robustness-v0.1.0/runs/b5c6d7e8f9a0/`；core 盲测 3/8 收敛（Te/ne 最大误差 1.09e-6/1.01e-6，5/8 预算阻塞）；charge 盲测 7/9 收敛（5/9 满足 5%，ne 最大偏差 22.29%，2/9 阻塞）；EEDF 盲测 9/9 收敛但 9/9 拒绝且严重偏置；参数扰动 4/4 收敛且满足 5%；噪声种子 101 满足 5%、102 的 ne 偏差 9.42% 且两者 `reliable_under_model_assumptions`；新增异模型 3/3 收敛且 3/3 拒绝。首轮超适用域失败 run `a4b5c6d7e8f9` 保留；本轮修正适用域边界后重跑。
4. **科学影响**。无生产物理公式、常数、算法、容差、科学门禁或冻结契约修改；盲测使用数据集期望计数，噪声扰动使用数据集固定合成 Poisson 种子；全部 E3 合成/理论，不宣称 E4–E6、真实 EEDF 或生产模型批准。发现：引擎 `reliable_under_model_assumptions` 不保证 5% 参数精度；EEDF/15 态失配在残差型可靠性中被拒绝，但速率失配仍有系统参数偏差。
5. **已知问题与未运行项**。首轮参数扰动失败源于超适用域边界，已修正并重跑；core 5/8、charge 2/9 在 160 次求值预算内阻塞，低信号 core-0000 暗计数主导；本轮未扩展更高预算或多初值盲策略；EEDF 层仍仅公开 Ar I 15 态且未将 Ar II Maxwellian 速率外推为任意 EEDF；未推送分支、未创建 PR、未运行远端 CI。
6. **接续计划**。本轮已通过 Ruff、mypy（506 文件）、定向 pytest（12 passed）、19 项架构守卫（failed: 0，已恢复自动生成的 `docs/reports/architecture-*`）、`arspectwin.verify`（后端 43 passed、前端 lint/build、包验证）与 `docs/textbook/verify_textbook.py`（PASSED）并提交本分支；由负责人授权后再推送/PR。下一轮针对阻塞盲测引入多初值/更高预算并评估收敛覆盖率，扩展更多中性氩密度/能隙口径的 15 态与 23 态失配。接手建议：任务与起始提交｜ATM-03 盲测/扰动固定提交独立只读审查与阻塞案例盲策略改进，起点本轮提交；智能体或平台｜独立只读审查会话或 Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现、`high`；选择理由｜需核对适用域边界、盲测口径、噪声/初值扰动与异模型失配边界；交付与验收｜复审无未闭环 Critical/Required、门禁与冻结身份不变、产物可复现。

## 2026-12-22 ATM-03：完整理论光谱数据集与同模型/异模型合成参数反演

1. **改动**。新增 `configs/datasets/atm03_aligned_theory_full_v0.1.0.yaml`（144 工况：48 核心对齐 23 态 + 48 独立 TBR 电荷倍率敏感性 + 48 公开 Ar I 15 态 EEDF）；修改 `scripts/run_atm03_pilot_dataset.py` 的 `load_pilot_config` 接受 `atm03-aligned-theory-*`；新增 `scripts/run_atm03_inversion_study.py`、`tests/test_atm03_inversion_study.py` 与 `docs/ATM_03_FULL_DATASET_AND_INVERSION_REPORT.zh.md`，并在 `tests/test_atm03_pilot_dataset.py` 增加完整配置计数/划分测试。
2. **能力**。可复现生成 144 工况完整 E3 理论光谱数据集并保留逐状态/逐谱线可信掩码与 96/22/26 划分；复用现有反演栈执行同模型 synthetic cycle 与受控异模型失配（速率假设与 EEDF 形状）参数反演，输出参数误差、局部可辨识性、条件数、残差统计与可靠性判定；不新增平行求解器/工作台。
3. **命令与结果**。`.venv/Scripts/python.exe scripts/run_atm03_pilot_dataset.py --config configs/datasets/atm03_aligned_theory_full_v0.1.0.yaml` → 144 工况（run `5df7a0ef05d8`，142.88 s，约 71 MB），划分 96/22/26，状态 2299/629、谱线 3907/1037 可信/不可判定，最大残差 4.53e-18、最大守恒误差 7.68e-16，12 个公开 Ar I 绑定；`.venv/Scripts/python.exe scripts/run_atm03_inversion_study.py --dataset-run outputs/atm03-aligned-theory-full-v0.1.0/runs/5df7a0ef05d8 --run-id f3a4b5c6d7e8` → 6 算例（128.74 s）：同模型 4 算例全部收敛且满秩，Te/ne 相对误差最大 2.53e-9/2.40e-9（可靠性均为 `caution_elevated_residuals`，caution `clustered_residual_signs`，引擎 `accepted=false`）；异模型速率失配收敛（Te -0.12%、ne +11.94%，残差可靠性仍为 `reliable_under_model_assumptions`）；异模型 EEDF 失配收敛到 Te=1.5 eV 边界（-25%）、ne +194.7%，被 `solution_on_parameter_boundary;chi2_model_mismatch_exceeds_noise;localized_outlier_or_unknown_blend` 拒绝。定向 `pytest tests/test_atm03_pilot_dataset.py tests/test_atm03_inversion_study.py -q` → 8 passed；Ruff 通过；mypy `src backend` 506 文件通过；`python -m arspectwin.verify` 通过（后端 43 passed、前端 lint/build、包验证）；19 项架构守卫 failed: 0（已恢复自动生成的 docs/reports 报告）；`docs/textbook/verify_textbook.py` PASSED。
4. **科学影响**。无生产物理公式、常数、算法、容差、科学门禁或冻结契约修改；同模型恢复仅为 inverse-crime 合成闭环，异模型为受控合成失配且显式绕过 provenance 绑定；全部保持 E3 理论/合成边界，不宣称 E4–E6、真实 EEDF 或生产模型批准。
5. **已知问题与未运行项**。尚未推送分支、创建 ATM-03 PR 或运行远端 CI；同模型无噪声反演因残差符号聚簇被引擎标记 caution，未计入 `accepted`；含 Poisson 随机噪声的 60 预算反演此前基准未收敛，本轮未纳入最终 6 算例；EEDF 层依赖本地公开 Ar I 数据且仅限 Ar I 15 态；异模型 EEDF 失配在 60 预算下阻塞（本地诊断 run `e2f3a4b5c6d7`），120 预算下才收敛到边界偏置解；盲测与参数/噪声扰动尚未开展。
6. **接续计划**。运行 Ruff、mypy、定向 pytest、19 项架构守卫（运行后恢复自动生成的 `docs/reports/architecture-*`）、`arspectwin.verify` 与 `docs/textbook/verify_textbook.py`，提交本分支；再由负责人授权推送/PR。下一轮开展完整 144 工况盲测反演、参数/观测噪声扰动与更多异模型失配，继续限定公开 Ar I 覆盖域。接手建议：任务与起始提交｜ATM-03 完整数据集/反演固定提交独立只读审查与盲测反演推进，起点本轮提交；智能体或平台｜独立只读审查会话与 Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现、`high`；选择理由｜需核对 144 工况可复现性、可信掩码、同模型 inverse-crime 与异模型合成失配边界；交付与验收｜复审无未闭环 Critical/Required、门禁与冻结身份不变、产物可复现。

## 2026-12-22 ATM-02R：Ar 理论物理模型融合与数值校核
## 2026-12-22 ATM-03：理论光谱批量数据集与合成参数反演（试点配置初始化）

1. **改动**。从 `main@580c15b` 创建分支 `codex/atm03-pilot-dataset`；新增 `configs/datasets/atm03_aligned_theory_pilot_v0.1.0.yaml` 与 `scripts/run_atm03_pilot_dataset.py`、`tests/test_atm03_pilot_dataset.py`、`docs/ATM_03_PILOT_DATASET_REPORT.zh.md`，初始化并实际生成 72 个理论光谱试点样本（核心 Te–ne 24、独立 TBR 电荷倍率敏感性 24、公开 Ar I 15 态 EEDF 形状 24），包含模型身份、假设基线、观测/仪器/噪声配置、样本身份与划分、可信范围掩码规则、输出路径与验收条件。
2. **能力**。试点配置可在后续生成脚本中直接驱动现有对齐 23 态、`ar_eedf_theory` 与工作台观测能力；不可判定低布居 Ar II/弱线样本将保留记录但不进入监督目标；不新增平行求解器或工作台。
3. **命令与结果**。`python scripts/run_atm03_pilot_dataset.py` → 72 工况（run `a47d899e3c0d`，约 75.9 s，36 MB），划分 42/19/11，状态可信 1157/不可判定 307、谱线可信 1974/不可判定 498，最大残差 4.53e-18、最大守恒误差 6.40e-16；`pytest tests/test_atm03_pilot_dataset.py -q` → 3 passed；YAML 解析/计数/模型身份（23 态/152 过程/37 跃迁）校验通过。
4. **科学影响**。仅初始化 ATM-03 试点配置，无生产物理模型、常数、算法、容差、科学门禁或冻结契约修改；保持 E2/E3 理论/合成边界，未宣称 E4–E6。
5. **已知问题与未运行项**。EEDF 形状层依赖本地公开 Ar I 数据且仅限 Ar I 15 态；Ar II 无逐态 EEDF 截面；候选谱线在 pilot 中按可信下限自动掩码，不能将掩码行当作拟合零值；尚未推送或创建 ATM-03 PR；未运行远端 CI。
6. **接续计划**。实现试点数据集生成与验证（72 工况，唯一 run_id 输出，逐状态/逐谱线可信掩码、train/val/blind 划分、统计摘要）；试点通过后进入完整 ATM-03 数据集与合成反演。接手建议：任务与起始提交｜ATM-03 试点生成脚本实现，起点本分支提交；智能体或平台｜Codex Desktop 或可写实现代理（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜可写实现、`high`；选择理由｜基于已对齐模型扩展批量理论与可信过滤；交付与验收｜72 工况可复现生成、可信掩码与划分校验通过、门禁与冻结身份不变。

## 2026-12-22 ATM-02R：Ar 理论物理模型融合与数值校核

1. **改动**。完成 PR #51 整改并合并：ATM-01 自适应源谱网格（复用 `build_broadband_source_grid`；源积分 1.39e-4、计数 L1 8.77e-5）、Ar III 分支加权通量闭合（3.45e-13）、脚本唯一 run_id 目录。更新 ATM-02：测试添加 `local_reports`/`local_raw_data` marker 与纯合成截面数值测试；修复瞬态亚稳态摘要。新增 `ar_aligned_atomic.py`/`ar_coupled_aligned.py`/`ar_numerical_audit.py`/`run_atm02r_model_fusion.py`/`test_atm02r_fusion.py` 与融合报告；对齐 23 态中性拓扑到 NIST ASD 5.12/M2 15 态（29 辐射分支，152 过程/37 跃迁）；电离-TBR 10 通道配对、严格/独立模式分离；数值可信度审计；工作台 preset_options 与前端预设选择/布居展示。
2. **能力**。可分别计算严格详细平衡与独立 TBR 敏感性；对低布居 Ar II 4p 与余辉弱谱线给出逐状态/逐谱线误差与不可判定标记；完成中性退化、电荷耦合、EEDF 形状三层受控比较；工作台可选择 Ar 理论预设/三能级夹具并查看后端返回的布居原始值。
3. **命令与结果**。`python scripts/run_atm02r_model_fusion.py` → 修正后基准 Ar I/Ar II 0.93018/0.069816（旧 0.87718/0.12282）；Ar I 811.75 nm 5.870e-4 W m-2 sr-1（+38.7%）、750.59 nm 6.020e-4（旧 1.738e-8）；TBR 10 通道严格详细平衡最大残差 3.44e-16；中性退化最大态/线差 7.24e-2→7.80e-6/7.65e-6；稳态审计 368 状态/592 谱线行，60 状态/79 谱线不可判定；瞬态审计余辉末 MM/MD 所有谱线不可判定；EEDF 总辐亮度倍率 1/2.70e-3/11.61；Ruff、mypy、定向/回归测试 34 passed、架构守卫/verify/教材校验通过。
4. **科学影响**。对齐后中性态空间/辐射分支与公开 M2 拓扑一致（NIST 能量/A 参考），Ar II 与全部动力学仍为显式假设；Ar I 线辐亮度与离子丰度因真实 A/共振逃逸/完整通道显著改变；低布居 Ar II 激发态与余辉弱线不再被当作可信定量结果；未宣称 E4–E6、真实 EEDF 或生产批准。
5. **已知问题与未运行项**。Ar II 无逐态 EEDF 截面，EEDF 比较仅覆盖公开 Ar I 15 态；TBR 在当前密度域极弱；`tail_rate_error_bounded=false`；未做 E4–E6；BDF 瞬态弱尾出现 -2.72e3 m^-3 原始负值（在声明的容差门禁内但末态仍不可判定）；未重新运行远端 CI 前需完成本地门禁。
6. **接续计划**。完成本地全套门禁与 PR #52 更新推送后进入 ATM-03：基于对齐 23 态模型与 EEDF 形状参数构建批量理论光谱数据集、同模型恢复、参数扰动与异模型失配/盲测。接手建议：任务与起始提交｜ATM-02R 固定提交独立审查与 ATM-03 批次数据集设计，起点本轮提交；智能体或平台｜独立只读会话/Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现分离、`high`；选择理由｜需核对 NIST 对齐来源、假设边界与不可判定标记不夸大为实验验证；交付与验收｜复审无未闭环 Critical/Required、门禁与冻结身份不变、产物可复现。

## 2026-12-22 ATM-01：Ar Coupled Theoretical Simulation

1. **改动**。新增 `src/arspectwin/simulate/ar_coupled_theory.py`：23 态 Ar I/Ar II 参数化理论预设、64 条动力学过程（详细平衡正逆激发/退激发、分支电离、RR/DR/TBR、Ar II 内部碰撞）、27 条辐射跃迁、逐过程来源记录、稳态/光谱/截断/长时间极限/积分校验辅助。修改 `backend/coupled_cr_workbench.py` 接入 `preset="atm01_ar_coupled_23state"` 并在现有响应/归档中记录预设，默认夹具不变；重新生成 `frontend/src/api/generated/api.generated.ts` 与架构合规报告。新增 `scripts/run_atm01_coupled_theory.py`、`tests/test_atm01_ar_coupled_theory.py`、`docs/ATM_01_AR_COUPLED_THEORETICAL_REPORT.zh.md`。
2. **能力**。现有耦合 CR 求解器/光谱/时间线/扫描/敏感性工作流可实际求解 23 态 Ar I/Ar II 理论模型；工作台可输入 Te/ne/脉冲参数运行稳态或瞬态、查看光谱计数/布居并归档回放；ATM-01A–H 产物包括 48 工况布居矩阵、分量/混合光谱、逐线辐亮度、倍率敏感性、消融、瞬态、模型对照、Ar III 截断对照和 8 组 PNG/PDF/SVG 图谱。
3. **命令与结果**。`.venv/Scripts/python.exe scripts/run_atm01_coupled_theory.py` → 48 工况、64 过程/27 跃迁、基准 Ar II 分数 0.12282、最大稳态残差 1.52e-17、独立稠密差 1.20e-9、瞬态长时差 2.62e-10、光谱积分误差 5.61e-15、单位一致性 2.69e-16；`pytest tests/test_atm01_ar_coupled_theory.py tests/test_v013a_coupled_cr_workbench.py tests/test_v011a_coupled_cr_engine.py -q` → 17 passed；Ruff、mypy（503 源文件）、19 项架构守卫、`arspectwin.verify`、教材检查与冻结 blob 通过。
4. **科学影响**。首次以现有耦合 CR 引擎实际运行带 Ar I/Ar II 电荷收支的 23 态理论计算与二维参数空间；明确所有速率/能级/A 为参数化假设，结果仅 E2/E3 理论计算，不替代数据准入、生产模型批准或实验验证；未改变生产物理公式、常数、算法、容差或科学门禁。
5. **已知问题与未运行项**。Ar II 能级/A 与全部碰撞/复合速率为假设；固定外部 Te/ne；Te=1 eV 时 Ar II 4p 小布居被规范求解器裁剪导致 476/481 比值不可用；TBR 在基准密度域作用极弱、Ar III 仅开放损失近似；未做 E4–E6 实验验证、未推送/未合并、未运行远端 CI。
6. **接续计划**。固定提交独立只读审查与 PR（需负责人授权远端写入）；下一里程碑 ATM-02 聚焦 Maxwellian/非 Maxwellian EEDF 与时间分辨光谱，复用本预设与既有 EEDF 求解器。接手建议：任务与起始提交｜ATM-01 固定提交独立审查与 ATM-02 规划，起点本轮提交；智能体或平台｜Codex Desktop 或独立只读会话（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现分离、`high`；选择理由｜需核对参数化假设边界、能量/速率单位与实验结果不可冒充；交付与验收｜复审无未闭环 Critical/Required、门禁与冻结身份不变、ATM-01 产物可复现。

## 2026-12-22 ATM-02：EEDF 与非 Maxwellian 时间分辨光谱

1. **改动**。新增 `src/arspectwin/simulate/ar_eedf_theory.py`：等平均能量 Maxwellian/Druyvesteyn/bi-Maxwellian 分布构造与统计、54 通道覆盖检查、公开 15 态 EEDF 工况封装、EEDF 分块速率矩阵与两阶段瞬态 provider；新增 `scripts/run_atm02_eedf_time_resolved.py`、`tests/test_atm02_eedf_theory.py`、`docs/ATM_02_EEDF_TIME_RESOLVED_REPORT.zh.md`。未修改求解器、工作台/API 或冻结契约。
2. **能力**。在平均能量 3.0 eV 下量化 EEDF 高能尾部对基态/逐级激发、逆速率、亚稳态/4p 布居与光谱的影响，并复用既有 `solve_transient_cr` 计算脉冲/余辉中不同 EEDF 形状的亚稳态积累与发射演化。
3. **命令与结果**。`python scripts/run_atm02_eedf_time_resolved.py` → 6 稳态工况、3 瞬态组、5 图谱；Maxwellian 极限布居差 2.92e-6、总辐亮度差 2.17e-6；最大未覆盖概率 2.69e-7、所有通道 `tail_rate_error_bounded=false`；4001→8001 网格变化最大 5.08e-5；瞬态守恒误差 1.57e-15、线辐亮度单位差 3.99e-16；`pytest tests/test_atm02_eedf_theory.py tests/test_eedf_network.py tests/test_eedf_reverse_rates.py tests/test_v06_m2_eedf_scenes.py -q` → 15 passed；Ruff、mypy（503）、19 项架构守卫、`arspectwin.verify`、教材校验通过。
4. **科学影响**。同平均能量下 Druyvesteyn 尾部耗尽使高阈值基态激发降约 2–3 个数量级、亚稳态分数与总发射显著降低；bi-Maxwellian 尾部增强使基态→4p 激发约 13.5 倍、亚稳态与发射显著升高；证明仅靠平均能量不能描述高阈值过程。全部为公开截面上声明 EEDF 假设的未审查理论计算，不能替代真实 EEDF 诊断或生产批准。
5. **已知问题与未运行项**。Ar II 无逐态 EEDF 截面，本轮 EEDF 仅覆盖公开 Ar I 15 态；尾部速率误差无上界（`tail_rate_error_bounded=false`）；能隙口径与 E/N 关系/功率平衡未闭合；瞬态余辉采用声明常数 ne 与 1 ns 数值阶跃；未进行 E4–E6 实验验证，未推送/未合并、未运行远端 CI。
6. **接续计划**。ATM-01 PR #51 复审合并与 ATM-02 独立只读复审（均需负责人授权远端写入）；下一里程碑 ATM-03 构建 Maxwellian/EEDF 批量理论光谱数据集，并加入同模型恢复、参数扰动与异模型失配/盲测。接手建议：任务与起始提交｜ATM-02 固定提交独立只读审查与 ATM-03 规划，起点本轮提交；智能体或平台｜独立只读会话/Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/可写实现分离、`high`；选择理由｜需核对 EEDF 尾部声明、覆盖边界和合成诊断不夸大为实验验证；交付与验收｜复审无未闭环 Critical/Required、产物可复现、门禁与冻结身份不变。

## 2026-12-22 Ar Application Readiness（Ar 科研应用就绪阶段）

1. **改动**。更新 `scripts/run_ar_scientific_closure.py`：AR-08 图集 `pcolormesh` 非均匀物理坐标（光栅化）；CSV 改用 `csv.writer` 标准转义与 `.17g`/十进制坐标；原子数据库跃迁/逐线计算强度/采样峰/仪器观测峰分离；新增 `AR-LINE-01` 特征谱线分析案例、`atomic-data-review-checklist.json`、图集验证与 `AR-EXP-01` 阻塞/计划元数据；新增 CSV 转义测试；新增 `docs/AR_VISUALIZATION_REMEDIATION.zh.md`、`docs/AR_CHARACTERISTIC_LINE_ANALYSIS.zh.md`、`docs/AR_CORE_ATOMIC_DATA_REVIEW_CHECKLIST.zh.md`、`docs/AR_APPLICATION_READINESS_REPORT.zh.md`，更新 `docs/AR_EXP_01_EXPERIMENTAL_PREPARATION.zh.md`。
2. **能力**。修复 AR-08 非均匀波长网格等间距误显示；科研图集坐标/单位/来源/原子归属核验通过；Ar I/Ar II/CR 各 15 条特征线、657 行逐线积分强度、T_exc/Te/ne 灵敏度与线强比、自吸收/仪器分辨率影响与可辨识性结论可复现；核心原子数据人工复核清单明确区分完整性/单位/映射/适用域/人工审批；AR-EXP-01 明确记录本地缺失真实实验数据。
3. **命令与结果**。`python -m scripts.run_ar_scientific_closure`（默认新目录 `reports/ar-application-readiness-20261222`）→ 10 条目（9 案例 + AR-LINE-01）、33 项检查全部通过；`pytest tests/test_ar_scientific_closure_ii.py tests/test_v091_scientific_regressions.py tests/test_v09_authoritative_entries.py -q` → 35 passed（17 项新测试 + 18 项回归）；Ruff、mypy（502）、导入边界、19 项架构守卫、`arspectwin.verify`（43 backend、前端 lint 0/0/build）、教材检查通过；冻结 `contract_v2.py` blob 不变。
4. **科学影响**。无生产物理模型/常数/算法/容差/科学门禁变化；全部为模拟假设/本阶段数值验证（E2，`experimental_validation=false`），未宣称 E4–E6；层 D、`m2_eedf`、`EXP-AR-v1.0.0` 门禁不变；未伪造真实实验或人工审批结果。
5. **已知问题与未运行项**。本地无真实纯氩实验光谱，AR-EXP-01 保持 `BLOCKED_MISSING_EXPERIMENTAL_DATA`；核心原子数据人工复核未完成（`human_scientific_approval=not_granted`）；真实 Ar I/Ar II 耦合 CR 仍阻塞；未运行完整未过滤全量 pytest 与远端 CI；尚未提交/推送/创建 PR。
6. **接续计划**。完成固定提交独立只读复审后提交并在授权后推送 PR；下一里程碑等待负责人完成原子数据人工复核并提供合法纯氩实验光谱/标定元数据后执行 AR-EXP-01 实际比较。接手建议：任务与起始提交｜本阶段固定提交复审与数据准入，起点本轮提交；智能体或平台｜Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜可写实现与独立只读审查分离、`high`；选择理由｜需核对谱线身份与人工审批边界；交付与验收｜复审无未闭环 Critical/Required、门禁不变。


## 2026-12-21 Ar Scientific Closure II（PR #49 整改、独立验证与图集）

1. **改动**。更新 `scripts/run_ar_scientific_closure.py`：严格数据就绪检查（8 来源/14 文件、NGFSRDW、M2 绑定与反例原因）、失败非零退出、`.17g`/Decimal 坐标 CSV、运行元数据、采样峰值/真实跃迁分离、gap-safe 光谱绘图与图集生成、6 类独立参考验证、实验准备状态；新增 `tests/test_ar_scientific_closure_ii.py`（16 passed）与 `docs/AR_SCIENTIFIC_CLOSURE_II_REPORT.zh.md`、`docs/AR_SCIENTIFIC_CLOSURE_II_VALIDATION.zh.md`、`docs/AR_EXP_01_EXPERIMENTAL_PREPARATION.zh.md`。
2. **能力**。数据就绪假通过关闭并覆盖缺失/空映射/非法格式/摘要错误/NGFSRDW 缺失与篡改反例；验证失败非零退出且保留 `verification.json`；9 个 Ar 案例重跑输出 30 项全部通过；CSV 坐标亚 ULP 精度保留；真实 NIST/CR 跃迁表与采样峰值表分离；16 项光谱图检查无跨空白错误连线；独立 SVD/分支比/网格/平板/瞬态/仪器计数参考达到预设标准；6 幅图集及 AR-EXP-01 实验方案完成。
3. **命令与结果**。`python -m scripts.run_ar_scientific_closure` → 9 案例、30 项检查全通过（`checks_failed=0`）；`pytest tests/test_ar_scientific_closure_ii.py tests/test_v091_scientific_regressions.py tests/test_v09_authoritative_entries.py -q` → 34 passed；`ruff check .`、`mypy src backend`（502 文件）、导入边界、19 项架构守卫、`arspectwin.verify`（43 backend、前端 lint 0/0/build）、教材检查均通过；冻结 `contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160` 不变。
4. **科学影响**。未修改生产物理模型、常数、默认假设、算法、容差、实验门禁或冻结契约；全部为模拟假设/本阶段数值验证（E2、`simulation_assumption_only=true`、`experimental_validation=false`），未宣称 E4–E6；层 D、`m2_eedf`、`EXP-AR-v1.0.0` 门禁不变；真实实验数据缺失已显式记录，未伪造结果。
5. **已知问题与未运行项**。本地无真实纯氩实验光谱，AR-EXP-01 保持 `BLOCKED_MISSING_EXPERIMENTAL_DATA`；NIST/LXCat/NGFSRDW 清单仍为机器解析或 unreviewed，未完成人工审查；真实 Ar I/Ar II 耦合 CR 仍阻塞；未运行完整未过滤全量 pytest 与远端 CI（等待更新 PR #49）。
6. **接续计划**。等待固定提交独立只读复审并更新 PR #49；下一里程碑需负责人提供合法实验数据/标定元数据或层 D 许可数据后按退出条件推进。接手建议：任务与起始提交｜PR #49 固定提交复审与后续数据准入；智能体或平台｜Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查与数据准入规划、`high`；选择理由｜需分离复核科学验证口径与数据许可；交付与验收｜复审无未闭环 Critical/Required、CI 通过、门禁不变。


## 2026-12-21 V0.14-B 稳定候选验收（固定代码提交 `3eaef64`）

## 2026-12-21 Ar Scientific Closure（AR-01–AR-09 实际模拟与验证）

1. **改动**。新增 `scripts/run_ar_scientific_closure.py`、`docs/AR_SCIENTIFIC_CLOSURE_REPORT.zh.md`；更新任务与阶段记录；本地生成 `reports/ar-scientific-closure-20261221/`（9 个案例目录、CSV/NPZ、PNG/SVG/PDF、`manifest.json`、`verification.json`、`data-readiness.json` 与权威运行归档）。Phase 0 已合入 PR #46（merge `781d0f8`），PR #47/#48 保留不并入 `main`，V0.17 与非 Ar 物种暂停。
2. **能力**。通过既有 `VirtualLabService.synthesize_spec/observe_spec` 与 `run_workbench_sweep` 实际执行 AR-01 Ar I 宽波段、AR-02 Ar I+Ar II 混合、AR-03 15 态 Maxwellian CR、AR-04 激发温度扫描、AR-05 Te/ne 扫描、AR-06 光学薄/平板自吸收对照、AR-07 同源阵列与扫描仪器对照、AR-08 脉冲/余辉瞬态演化、AR-09 HiPIMS 高密度模拟工况；生成可复现配置、光谱/观测数据、主要谱线与图表、独立辐射/守恒/衰减/瞬态核对指标与本地数据就绪清单。
3. **命令与结果**。`python -m scripts.run_ar_scientific_closure` → 9 案例、23 项检查全通过（`checks_passed=23, checks_failed=0`）；独立复算 AR-01/AR-02 辐射相对差 6.21e-8/1.72e-8；AR-03/AR-05 CR 最大残差 3.35e-24/1.26e-23、列守恒最大误差 7.45e-9/1.49e-8（阈值 1e-6）；AR-06 最大线衰减 0.4617、光学薄极限差 0；AR-08 峰值 29.68 W m^-2 sr^-1（18 µs）；`ruff check .` 通过；`mypy src backend` 502 无问题；19 项架构守卫 failed: 0；`python -m arspectwin.verify` 通过（43 backend tests、前端 lint 0/0、build 通过）；定向科学回归 18 passed；教材检查 PASSED（23 核心文档，0 断链/缺失锚点）；`contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160` 不变。
4. **科学影响**。未修改任何物理公式、常数、默认假设、数值算法、科学容差、实验门禁或冻结契约；全部案例使用本地已有 Ar 数据与既有模型，输出为模拟假设/本阶段数值验证（服务报告 E2，`simulation_assumption_only=true`，`experimental_validation=false`）；未宣称 E4–E6；未导入受限/实验数据；未执行真实耦合 CR 或实验对照。
5. **已知问题与未运行项**。真实 Ar I/Ar II 耦合 CR（层 D）仍因逐态数据/电离末态与复合证据阻塞；未执行真实实验光谱对照；宽波段服务响应 `review_status` 未设置、NIST/LXCat 清单仍待人工审查；AR-03 nm 导出存在 15 个亚皮米网格显示重复（米制网格严格递增）；未运行完整全量未过滤 pytest 与远端 CI；未推送或创建 PR。
6. **接续计划**。先由负责人审阅 9 案例结果与本地数据就绪清单；若继续科研推进，优先获取可合法使用的 spectro-acq 纯 Ar 实验光谱做 AR-EXP-01 对照，或落实层 D 真实逐态数据许可与人工审查，同时保持 Ar 回归及所有阻塞门槛。接手建议：任务与起始提交｜本地成果审阅与下一阶段数据准入，起点本轮提交；智能体或平台｜Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜可写实现与独立只读审查分离、`high`；选择理由｜需要科研负责人决定实验数据与许可路径，并由独立会话核对结果；交付与验收｜负责人审阅通过、数据许可/对照计划明确，门禁与冻结身份不变。


1. **改动**。完成 R0/R1/R2/V0.14-A/B 验收收口：三轮独立只读审查整改（严格 JSON、归档路径隔离、标定契约、能力注册与五段式身份、联合完整归档、批准记录校验、工作流归档状态/阶段反向一致性），恢复 CI 实测 `measured` 合规报告，补全任务与验收矩阵文档。
2. **能力**。形成统一能力登记、参数消费、五段式身份、原生多观测与完整归档契约、只读科研工作流及明确阻塞原因；全部保持 E3/E0 边界。
3. **命令与结果**。定向 26 passed（最终校验修复 7 passed）；Windows 本地过滤全量 3711 passed / 38 skipped / 378 deselected / 6 warnings（25:54）；`tests/test_backend_*.py` 43 passed；Ruff、mypy 502、19 项架构守卫 failed: 0、OpenAPI/TS 一致、导入边界、教材检查通过；前端 lint/unit/build 与 Playwright 8 passed；PR CI `50740970305` 与 full CI `50744607731`（quality 3.12/3.13、frontend、full）全部 success；`contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160` 不变。
4. **科学影响**。未改物理公式、数值算法、默认假设、科学容差、实验门禁、冻结契约或 BLOCKED/PAUSED 状态；真实 E4–E6 未执行。
5. **已知问题与未运行项**。终审 Critical 0 / Required 0 / Suggestion 5（原子写入、归档 REST/CLI 入口、少量新分支测试、旧 1.0.0 重放语义、真实数据未授权）；未合并、未发布。
6. **接续计划**。等待负责人审查并批准后决定 PR #45 合并；合并后按非阻塞建议加固，真实数据接入需授权与 E4–E6 独立验证方案批准。接手建议：任务与起始提交｜PR #45 负责人决策，起点 `3eaef64`；智能体或平台｜Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露；工作模式与推理档｜只读复核与合并收口、`high`；选择理由｜需确认最终文档与 CI 记录；交付与验收｜负责人批准后合并、门禁与冻结身份不变。

## 2026-12-21 V0.13-R1/R2 二轮独立审查整改

1. **改动**。联合诊断归档校验增加 accepted/reliability verdict/拒诊理由交叉校验、字符串理由、problem/result/comparison 对象类型与数组集合严格校验，保留严格 JSON；工作台归档对 NaN/Infinity 统一 409；科研工作流合成诊断证据等级强制钳制 E3、非合成 E0，未配置诊断阶段显式 blocked；阻塞结果（含 evidence_archive）归档可写入并自校验，校验器检查状态/阶段/诊断一致性；补齐严格 JSON、篡改、钳制反例与阻塞归档测试。
2. **能力**。归档不可通过仅修改 manifest 伪造 accepted/拒诊证据；阻塞工作流归档可追溯且不会破坏验证；证据等级不会被诊断回调越级声明。
3. **命令与结果**。定向 6 个测试文件 26 passed；Ruff 全仓通过；mypy 502 文件通过；19 项架构守卫 failed: 0；OpenAPI/TypeScript 一致；教材检查 PASSED；前端 lint/unit/build 通过、Playwright 8 passed。最终全量带覆盖率回归与固定提交 CI/full CI 运行中。
4. **科学影响**。未修改物理公式、数值算法、默认假设、科学容差、实验门禁或冻结契约；证据保持合成 E3/接口 E0，全部 BLOCKED/PAUSED 状态不变。
5. **已知问题与未运行项**。最终固定提交的 3.12/3.13/full CI 与全量回归结果待确认；原子写入与联合归档/工作流归档尚未接入 REST/CLI（仅 Python 服务/测试调用）为已知非阻塞建议；真实 E4–E6 未执行。
6. **接续计划**。等待最终全量回归与 CI，更新验收矩阵、TASKS/plan/todo 与最终固定提交审查记录；未经负责人批准不合并、不发布。接手建议：任务与起始提交｜最终固定提验收与 CI 收口；智能体或平台｜Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露；工作模式与推理档｜独立只读审查、`high`；选择理由｜核对固定 SHA CI、门禁与冻结身份；交付与验收｜CI 全绿、无未闭环 Critical/Required、门禁不变。

## 2026-12-21 V0.13-R1/R2 与 V0.14-A 整改记录

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。R1：合成耦合 CR 能力字典迁入 `capability_registry.py`，由 `coupled_cr_experiment.py::COUPLED_CR_PARAMETER_CONTRACT` 生成参数消费；`CoupledCRExperimentIdentity` 新增 `five_part_identity`；工作台归档清单升级 1.1.0 并兼容 1.0.0；扩展架构守卫检查合成能力登记与参数契约一致；新增偏差矩阵文档。R2：联合观测集合载荷 1.1.0，记录物理波长范围、采集事件、物理/通道映射与协方差语义；新增排除 observation_id 的观测载荷摘要防止改 ID 重复；新增联合诊断完整归档写入/校验；`research_preparation` 对实验批准记录执行文件哈希、ID、人工审查批准与冻结协议验证，仅 ID 不再视为获准；补充 ID 改名重复、联合归档篡改、批准记录篡改测试。V0.14-A：新增 `research_workflow.py` 规范化工作流与归档校验、三软件职责边界与阻塞原因测试。
2. **能力**。能力注册/参数消费/运行身份统一到既有架构；联合诊断具备原生多观测元数据与完整证据归档；实验批准记录不再仅凭文本 ID 放行；科研工作流可在只读前提下完成校验、标准化、理论比较、可选诊断与归档并显式阻塞。
3. **命令与结果**。定向 `pytest tests/test_v012b_scientific_contract.py tests/test_v012c_joint_diagnosis.py tests/test_v012d_validation_performance.py tests/test_v013a_coupled_cr_workbench.py tests/test_v013b_research_preparation.py -q` → 24 passed；V0.14-A 新增 2 passed；Ruff 全仓通过；mypy 502 文件通过；19 项架构守卫 failed: 0；`contract_v2.py` blob 不变；教材检查待最终确认。R0 提交 `4cb5f9c` 已推送，GitHub 常规 CI 运行中。
4. **科学影响**。未改物理公式、数值算法、默认假设、科学容差或实验门禁；新增能力限于契约、归档、身份与只读工作流编排；证据保持合成 E3/接口 E0，层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED/BLOCKED`、`AR_COUPLED_CR_READINESS=blocked`。
5. **已知问题与未运行项**。完整适用回归、前端 lint/unit/build/E2E、远端 3.12/3.13/full CI 与固定提交独立只读复审待完成；真实 E4–E6 未执行；通用耦合 CR 未升级为生产 `ScientificModelSpec` 预设；客户端取消仍为取消等待；缓存/求解器未改动。
6. **接续计划**。V0.14-B：完成全量回归与远端 CI 记录，更新验收矩阵与任务记录，提交固定候选并进行独立只读审查，Critical/Required 闭环后向负责人汇报，未获批准不合并/发布。接手建议：任务与起始提交｜V0.14-B 稳定候选验收，起点本轮提交；智能体或平台｜Codex Desktop（备选 DeepSeek/Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜实现收尾与全新只读审查分离、`high`；选择理由｜需同时核对工程 CI、科学边界与冻结身份；交付与验收｜全量回归与 CI 记录、固定 SHA 无未闭环 Critical/Required、门禁不变。

# Te2/4扩展任务追踪

[计划与验收](plan.md) · [English](todo.en.md)。2026-10-22。

- [x] T1：读取适用指令、核对旧计划/冻结来源与结果；335保护文件无变化；确认28条
  ground速率可精确复用，新增积分160/新CR432/旧CR复用648的范围。
- [x] 检查点A：交付双语任务拆解、相邻Te方法及沿用门槛；本轮无新增质量门槛。
- [x] T2：测试先行实现Te2/4来源速率包（136逐级＋24混合新平均；28ground复用）。
- [x] 检查点B：来源/单位/映射/正逆关系和拒绝路径通过；四组文件读取均14/34/6。
- [x] T3：求432新布居并与648旧点精确合并，保存矩阵、过程、29线及origin映射。
- [x] 检查点C：核对1080坐标、守恒/残差、旧数组、调用计数与输出保护。
- [ ] T4：四相邻Te对的32设置、11,712最近记录、96阈值统计及科学图。
- [ ] T5：五轴审查、实际测试命令/结果/未运行项、双语结果、来源凭据与简明日志。
- [ ] 检查点D：逐项验收，任何Critical/Required问题处理；不将历史/定向结果当全库通过。

本轮状态：T3正式运行37.080秒，432新CR＋648精确复用，1080点及29线/139过程；
0新积分/源谱/仪器/拟合。1080矩阵独立重建完全一致，355旧哈希不变。
28新增/最终141相关测试通过，新文件Ruff/格式/严格类型通过；项目mypy313源通过。
项目Ruff863条诊断且有访问受限；先前全库pytest仍运行且有多项M1失败/error，
其收集不含本轮T3新测试，不可声称全库通过。旧M1只读复现见T2凭据，不改历史文件。
打包和CI未运行；无新门槛、无commit/push。T5/D整体未完成，下一步T4，不重算物理。
[T3双语说明与证据入口](../docs/m2/m2_temperature_population_grid.zh.md)。

## 2026-12-02 跨机器接管与 B3 测试隔离（本机）

> 本节的测试计数是第 1 轮口径，已被下面的第 2 轮最终记录取代；保留供追溯。

1. **实际修改的文件**
   - 新增 `tests/conftest.py`；修改 `pyproject.toml`、`.github/workflows/ci.yml`。
   - 修改 56 个 `tests/test_*.py`：按整文件或单个测试函数加 marker。
   - 修改 `tests/test_engineering_configuration.py`，同步 CI 命令守护断言。
   - `src/`、物理公式、数值算法、`reports/`、`data/` 均未改动。
2. **已实现的功能**
   - 注册 5 个 marker：`local_reports`、`local_raw_data`、`local_processed_data`、
     `requires_pwsh`、`requires_prepared_venv`。
   - `conftest.py` 在收集阶段按“目录存在非 `.gitkeep` 文件”判断可用性并自动 skip；
     空占位目录不再被误判为已有科研产物。
   - CI 默认排除上述 marker；手动全量运行仍由具备本地产物的开发机执行。
3. **执行的命令与真实结果**
   - `ruff check src tests`：All checks passed。
   - `mypy src`：386 个源文件无问题。
   - CI 等价全库（含三次迭代）最终：**2752 passed, 2 skipped, 395 deselected**。
   - 剩余 2 个 Windows 偶发项（`test_m1_common_band_dataset` 文件导出、
     `test_m1_exposure_browser` 并发）单独复跑 **3 passed**，判定为临时文件锁/并发问题，
     不是缺产物，也不是本轮改动引入。
4. **对科学计算的影响**
   - 无。未修改模型、单位、容差、数据或已冻结产物；仅调整测试收集和 CI 过滤。
5. **已知问题与未运行项**
   - CI 尚未在 GitHub 实际运行；未 commit、未 push。
   - 本机按 `docs/BASELINE_20261202.md` §5.4 建立了忽略的目录联接
     `.venv-engineering-20261023 → .venv`，用于准备环境相关测试；不进入版本库。
   - `docs/ADD_A_HOST.md` 称新克隆后 `tests/test_4s_mixing.py` 应 13 passed，实测为
     缺 `data/raw` 与 `reports/`（13 skipped），该说法待更正。
   - 全量测试在 Windows 下仍有文件锁偶发项；Linux CI 尚未验证。
6. **下一步建议**
   - 审查并提交本分支（`fix/b3-local-artifact-isolation`），再由用户决定是否推送。
   - 更正 `ADD_A_HOST.md` 的冒烟测试说明。
   - 之后按 `TASKS.md` 进入科研主线 T4，或先处理 B5 的路径绑定决策。

## 2026-12-02 阶段1工程收尾（第2轮）

1. **实际修改的文件**
   - 文档：`TASKS.md`、`README.md`、`docs/ADD_A_HOST.md`、`docs/ARCHITECTURE.md`、
     `docs/project_status.zh.md`，新增 `docs/environment_takeover_20261202.md`。
   - 测试隔离：`tests/conftest.py`；11 个已有 `pytest.skip` 守卫的文件移除整文件 marker；
     `tests/test_m2_window_plot.py` 改为只标记真正依赖准备环境的单个用例；
     新增 `tests/test_test_isolation.py`。
   - Windows I/O：新增 `src/arspectwin/atomic_io.py`、`tests/test_replace_with_retry.py`；
     在 10 处状态写入点接入有界重试，恢复原 `tests/test_atomic_io.py`（审查发现其被误覆盖）。
   - CI：`.github/workflows/ci.yml` 增加 `workflow_dispatch` 的 `full` 任务；
     `tests/test_engineering_configuration.py` 同步守护；`pyproject.toml` 排除
     `docs/assets` 历史绘图脚本并注册 marker。
   - `workflows/audit_shared_expansion.py`、`workflows/compare_m2_edge_boundary_v2.py`：
     仅换行与导入顺序修正，使 `ruff check .` 可执行，无逻辑变化。
   - 未修改物理模型、数值算法、科研数据或冻结产物。
2. **已实现的功能**
   - 进度记录与真实交付对齐：T4/T5 标注为历史已交付、待本机复现；A4/A6/A9 更正为完成。
   - B3 过度跳过修正：空目录/仅 `.gitkeep` 不算数据；有内部守卫的文件恢复原逻辑；
     修正旧文档中“test_4s_mixing 应 13 passed”的错误冒烟命令（实际应 8 passed 的另一组测试）。
   - Windows 原子替换：`PermissionError` 有界重试（50×20 ms），预算耗尽原样抛出。
   - CI：默认过滤 5 类 marker；手动全集任务保留，供查看缺失产物的跳过清单。
   - 记录 Windows/Linux 精确依赖版本与未验证边界。
3. **执行的命令与真实结果**
   - `ruff check .`：通过（排除 `docs/assets` 历史资产后）；`mypy src`：387 文件无问题。
   - 定向回归（原原子测试、重试测试、隔离测试、CI 守护、两个原偶发用例）：16 passed。
   - Windows CI 等价全量：**2788 passed / 2 failed / 39 skipped / 330 deselected**（16m16s）。
     2 个失败为 Windows 并发读 `run.state.json` 的 Errno 13，以及本地 HTTP
     `WinError 10053`；单独复跑 2 passed。如实保留，不称全绿。
   - Linux（WSL Ubuntu 26.04，Python 3.13.18）：指定 4 个文件 16 passed，
     原原子快照与重试测试 4 passed，`ruff check .` 通过；未跑 Linux 全量。
     （此 16 与 `docs/environment_takeover_20261202.md` 的 6 文件会话 17 为不同口径。）
4. **对科学计算的影响**
   - 无。仅测试基础设施、文件写入重试与文档；未改模型、单位、容差或数据。
5. **已知问题与未运行项**
   - GitHub Actions 尚未实际运行；未 push。
   - Windows 读侧并发与套接字时序仍有残余偶发，未通过重跑掩盖。
   - 本机无 `reports/`、`data/raw/`、`data/processed/` 内容，不能复现历史产物。
   - 独立审查指出并已修复：原 `test_atomic_io.py` 被误覆盖、A10 写入点口径过窄、
     CI `ruff check .` 因 `docs/assets` 历史脚本必红。
6. **下一步建议**
   - 本地提交本分支，不推送；如需合并，由用户决定后开 PR。
   - 进入阶段2：取得最小科研数据包，验证一条真实正演→仪器→检索→报告复现链。

## 2026-12-02 阶段2/3：本机复现链与谱坐标契约

1. **实际修改的文件**
   - 新增 `src/arspectwin/spectra/coordinates.py`、`tests/test_spectral_coordinates.py`。
   - 更新 `docs/PHYSICS_MODELS.md`、`docs/environment_takeover_20261202.md`、`TASKS.md`。
   - 本机恢复（不入库）：`data/raw/` 两份原始导出、`data/processed/` 原子快照、
     `reports/stage2_m1_*` 新运行产物、从旧 Git 恢复的 65 个小报告。
   - 未修改现有物理默认路径、模型公式、容差或历史证据。
2. **已实现的功能**
   - 阶段2：从备份 ZIP 恢复 Puech/NIST 原始数据，重建的原子快照 SHA-256 与既有
     forward 配方完全一致；跑通 forward 2/2、六源 30/30、探测器试筛 8/8（含配对反演）。
   - 阶段3：真空 λ/ν/ω/σ 坐标与谱密度 Jacobian 转换、积分守恒、能量↔光子辐亮度换算；
     空气波长未支持，默认正演未切换。
3. **执行的命令与真实结果**
   - `arspec data import-nist-asd ...`：14 能级、24 跃迁；快照 sha256 `5a1c04be…`。
   - `run-m1-forward-recipe` + validate：完成 2/2，三场景 success。
   - `run-m1-detector-source-recipe` + validate：完成 30/30。
   - `run-m1-detector-pipeline` + validate：完成 8/8。像素 4096/8192 pass、2048
     interior-only；电子学基线/转换 pass、读噪 fail、满阱饱和均保留。
   - 篡改拒绝：配方快照 hash 改全零 → 创建输出前失败；产物 NPZ 追加字节 →
     validate 非零；恢复后重新校验通过。
   - `pytest tests/test_spectral_coordinates.py`：Windows 8 passed；Linux 8 passed。
   - `ruff check .`：通过；`mypy src`：388 文件无问题。
4. **对科学计算的影响**
   - 未切换默认物理路径，未改模型与数据；新增模块仅提供显式真空坐标契约。
   - 阶段2 只证明“明确假设下的软件链可复算”，不是实验验证、仪器标定或物理精度结论。
5. **已知问题与未运行项**
   - B5 未修复：新清单仍含 `C:\Users\...` 绝对路径，跨机应重跑而非搬运报告。
   - 恢复数据来自 2026-10-08 快照，只有 Puech/NIST；缺 NGFSRDW、后期 M2 报告与实验数据。
   - Linux 未跑阶段2/3 全量；阶段2 未与历史冻结产物逐位比对。
   - 阶段3 默认约定切换需新模型版本与冻结基准对照，须用户批准。
6. **下一步建议**
   - 审查并本地提交本分支；阶段4 需要实际单色仪/PMT/SR430 资料与标定数据。
   - B5 若要根治，先写 ADR 决定“校验逻辑放宽”还是“新位置重算产物”。

## 2026-12-03 桌面 MVP：M1 参数化预览

1. **实际修改的文件**
   - 新增 `src/arspectwin/desktop/{__init__,m1_job,app}.py`。
   - 新增 `tests/test_desktop_m1_job.py`、`tests/test_desktop_app.py`、
     `docs/desktop_m1.zh.md`。
   - 更新 `pyproject.toml`（`desktop` extra、`arspec-desktop` 入口）、`README.md`、
     `TASKS.md`、`docs/environment_takeover_20261202.md`。
   - 未改物理公式、默认正演或历史产物。
2. **已实现的功能**
   - PySide6 桌面窗口：路径选择、模板载入、参数占位、后台线程运行、状态/日志/结果图。
   - 统一 `M1DesktopRequest`：激发温度、柱密度、Gaussian σ 未配置时拒绝运行；
     可选 Lorentz HWHM；作业目录独立且不覆盖。
   - 运行器复用 `build_m1_simulation_preview` + `write_m1_simulation_preview`，
     保存 request/state/config/output。
3. **执行的命令与真实结果**
   - `pytest tests/test_desktop_m1_job.py`：3 passed（含真实 M1 预览端到端）。
   - `pytest tests/test_desktop_app.py`：1 passed（离屏 Qt 表单映射）。
   - `QT_QPA_PLATFORM=offscreen python -m arspectwin.desktop.app --smoke-test`：exit 0。
   - Windows 原生平台窗口截图人工检查：中文与布局正常。
   - `ruff check src tests`、`mypy src`（391 文件）通过。
4. **对科学计算的影响**
   - 无；桌面层只调用现有 M1 预览 API，参数来自表单/模板。
5. **已知问题与未运行项**
   - 未打包安装包；未做真实鼠标交互全流程（仅离屏表单测试与截图）。
   - 仅 M1 预览；M2/通用模型、作业历史、真实仪器参数尚未接入。
   - 真实参数与数据仍需后期提供；界面中的占位不会被当作有效配置。
6. **下一步建议**
   - 先做打包与作业历史，再增加 M2 参数切片；保持参数契约与计算层解耦。

补充（2026-12-03）：作业历史与结果查看已完成。“作业历史”页扫描作业目录，展示状态、
参数、错误/结果目录与结果图，可打开作业文件夹；新增 3 个历史核心测试与 1 个 UI 测试，
合计桌面相关 8 tests passed。打包与 M2 参数切片仍未开始。

## 2026-12-03 L0–L6 物理模块接口审计

1. **实际修改的文件**
   - 新增 `docs/physics_module_audit_20261203.md`；更新 `TASKS.md` 与本节记录。
   - 未修改物理代码、默认路径、数据或历史产物；桌面层冻结，不再扩展。
2. **已实现的功能**
   - 只读盘点 L0–L6 的生产入口、契约、测试证据、缺口和层级违规。
   - 给出每层最小稳定 API、参数“后期输入”边界与验收测试清单。
3. **执行的命令与真实结果**
   - 两个只读审计代理分别检查 L0–L2 与 L3–L6；主会话复核关键静态结论：
     `transfer` 无生产调用、manifest 无读取、`conftest` 存在、17 处 platform/infer
     硬编码 reports 路径、L1 固定 139/14/34/6 断言。
   - 未新增全库测试；当前 `reports/` 为部分恢复数据，不作为科研回归基线。
4. **对科学计算的影响**
   - 无代码行为变化；审计结论是“没有一层可称为完全做好”。
5. **已知问题与未运行项**
   - L1 高级链被缺失 fixtures 阻断；L3 未接线；L4 无真实扫描/SR430；
     L5 无实验授权反演；L6 报告路径硬编码。
   - 桌面 MVP 保留但冻结，等待物理接口稳定后再接入。
6. **下一步建议**
   - P0：L0 最小 fixtures + `expected_sha256` + manifest loader；
     再把 4s/mixing 最小 fixtures 入库，补 L1 `coverage_mode/missing_pairs`；
     最后显式化 L2 air/真空策略。

## 2026-12-03 L0 数据、单位与来源契约

1. **实际修改的文件**
   - 新增 `src/arspectwin/atomic/manifest.py`、`tests/test_source_manifest.py`、
     `docs/l0_contract_20261203.md`。
   - 修改 `atomic/io.py`、`atomic/nist.py`、`atomic/lxcat.py`、`atomic/selection.py`、
     `schemas.py`、`cli.py` 及对应测试。
   - 未修改 L1/L2 公式、默认物理路径、数据文件或历史报告。
2. **已实现的功能**
   - 原子快照/截面的单次字节读取、期望 SHA-256 对账、`verified/unchecked` 状态。
   - 严格 YAML（重复键拒绝）、有限数值、跨物种引用、介质选择、NIST 分段表头。
   - 来源清单：raw/processed 与 files 布局、路径逃逸拒绝、来源名称/日期必填、
     文件大小/哈希、快照来源/版本/日期/物种/计数绑定。
   - 发布门：许可、人审、来源绑定分开检查；默认 CLI `--for-release` 也强制 processed 对账。
   - CLI：`data validate --expected-sha256`、`data validate-source-manifest`。
3. **执行的命令与真实结果**
   - L0 契约：Windows `259 passed, 1 skipped`；Linux `260 passed`。
   - L0 直接下游：`352 passed, 1 skipped`。跳过项是 Windows 无符号链接权限。
   - `ruff check .`、`mypy src`（393 文件）通过。
   - 真实数据：NIST 重建快照与既有文件逐字节一致（`5a1c04be…`）；Puech 42 过程
     `verified`；NGFSRDW 清单可解析但本机 raw 缺失，明确报 missing artifact。
   - 独立审查发现发布模式未强制 processed 对账、files 清单缺来源身份可被接受；
     已补默认 CLI 发布测试与 files-only 拒绝测试。
4. **对科学计算的影响**
   - 无物理公式或默认数值变化；补的是输入身份、单位/介质和来源链护栏。
5. **已知问题与未运行项**
   - 未做 NIST 行选择物理正确性、历史报告复现或全库测试。
   - NGFSRDW raw 缺失，L1 高级链仍不能完整回归。
   - 哈希一致不等于来源许可或科学批准；NIST 仍 unknown，LXCat 禁止再分发。
6. **下一步建议**
   - 进入 L2 本征谱/量纲一致性；再补 4s/mixing 合规 fixtures 进入 L1。

## 2026-12-03 L1 合规合成 fixtures 与覆盖契约

执行环境：Qoder Desktop，Step5 开发策略；宿主未暴露底层模型 ID，本记录不猜测厂商或版本。

1. **实际修改的文件**
   - 修改 `src/arspectwin/kinetics/temperature_rate_bundle.py`、
     `src/arspectwin/kinetics/temperature_node.py`。
   - 新增 `tests/test_l1_coverage.py`；更新 `TASKS.md` 与本记录。
   - 未修改物理公式、速率积分、真实数据、默认严格入口、桌面层或历史报告。
2. **已实现的功能**
   - `select_rate_records` 新增 `coverage_mode`：默认 `strict` 保持 14/34/6 冻结契约；
     `report_missing` 接受声明子集并返回 `MissingPair`，不补零、不外推。
   - `expected_stepwise_pairs` 可显式声明 34 通道清单；省略时按完整 4s/4p 物理清单报告缺失。
   - 新增 `assemble_temperature_node_with_coverage`，保留网络、覆盖模式和缺失对；
     旧 `assemble_temperature_node` 仍只接受 strict 139 过程选择。
   - 合成夹具覆盖 14 个激发态、29 条辐射支路、2 条共振支路、34 条逐级和 6 条混合配对。
3. **执行的命令与真实结果**
   - `pytest tests/test_l1_coverage.py -q`：`10 passed`。
   - 无本机产物依赖的 L1 回归（kinetics、stepwise、新覆盖测试）：`44 passed`。
   - 扩大回归（4s/mixing、source audit、temperature bundle/node）：`45 passed, 39 failed, 9 errors`；
     失败/error 均为缺失 `reports/m2_radiative_coverage_*`、`reference-rates.json` 或 NGFSRDW raw，
     未发现 AssertionError/ValidationError 代码回归。
   - `ruff check .`、`mypy src`（393 文件）、`git diff --check` 通过。
4. **对科学计算的影响**
   - 默认 strict 路径、139 过程护栏、详细平衡和速率数值不变；新增的是覆盖报告与显式子集装配。
   - 合成 fixtures 只验证软件契约，不是真实氩数据、来源验证或物理闭合证据。
5. **已知问题与未运行项**
   - 真实 4s/mixing fixtures 仍受来源与许可阻塞；NGFSRDW raw 缺失状态不变。
   - 未运行全库 pytest、Linux、历史冻结报告复现或高级模型审查。
   - `report_missing` 模式下 ground 缺失仍拒绝装配网络，但选择层会明确报告缺失 ground 对。
6. **下一步建议**
   - 对固定提交做独立审查；用户决定是否开 PR 或推送。
   - 后续进入 L3 显式 τ 契约，不接桌面层，不把测试原型提升为生产传输。

独立审查补充（固定提交 `bf51ceb`）：发现公开 `TemperatureRateSelection` 可绕过工厂，
伪造空 `missing_pairs` 后装配不完整网络。已新增 `coverage_basis` 与期望逐级清单，
节点装配按原子清单重算并核对缺失对；strict 明确拒绝 `expected_stepwise_pairs`。
新增伪造报告拒绝测试后，无产物依赖 L1 回归为 `46 passed`，全库 Ruff/mypy 通过。

## 2026-12-03 L1 真实数据闭合

执行环境：Qoder Desktop，Step5 开发策略；宿主未暴露底层模型 ID，本记录不猜测厂商或版本。

1. **实际修改的文件**
   - 新增 `data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml`、
     `data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml`。
   - 新增 `tests/test_l1_real_data.py`；修改 `tests/test_temperature_node.py`、
     `docs/PHYSICS_MODELS.md`、`TASKS.md` 与本记录。
   - NGFSRDW 原始文件仅恢复到本机 `data/raw/ngfsrdw_20261203/`，不入库。
2. **已实现的功能**
   - 通过当前 LXCat 会话重新导出 4 组逐级截面和 3 组 4s 混合截面，记录新 SHA-256；
     旧 v0.1.0 清单保留，不伪称字节身份不变。
   - 真实数据 fixture 校验清单/文件哈希、权利限制、34/6 支持通道、Te=2/4 详细平衡，
     并装配 139 过程节点、检查矩阵列守恒。
   - 温度节点测试改用当前真实数据 fixture，不再依赖缺失的历史 `rates.json`。
3. **执行的命令与真实结果**
   - L1 闭合回归（real data、temperature node、4s mixing、NGFSRDW stepwise、source audit、
     temperature bundle、coverage）：`80 passed`。
   - `ruff check .`、`mypy src`（393 文件）、`git diff --check` 通过。
   - 本机重建 `candidate-atomic.yaml` 与 Puech `reference-rates.json` 成功；均为忽略的科研产物。
4. **对科学计算的影响**
   - 当前约化 CR 的 14/34/6→139 过程速率链已用真实截面闭合；未改公式、积分器或默认阈值。
   - LXCat 仍禁止再分发/商用且未人审；通过测试不等于物理精度或实验验证。
5. **已知问题与未运行项**
   - 未运行 Linux、全库 pytest、历史冻结温度报告逐位复现或高级模型审查。
   - 真实数据只在本机可用；新克隆仍需按清单重新获取，且不得把 raw 文件提交入库。
6. **下一步建议**
   - 用户决定是否提交/推送 L1 分支；随后按计划进入高级模型审查。

## 2026-12-03 D1：L1 EEDF 泛化与温度速率工作流补强

执行环境：WorkBuddy 接管 Qoder 仓库；时间 2026-12-03 15:10:19 +08:00。

1. **实际修改的文件**
   - 修改 `src/arspectwin/kinetics/electron_average.py`、
     `src/arspectwin/kinetics/temperature_rate_bundle.py`。
   - 修改 `workflows/build_m2_temperature_rates.py`、
     `tests/test_temperature_rates_workflow.py`；新增 `tests/test_eedf_rate_bundle.py`。
   - 更新 `TASKS.md` 与本记录；未修改 L2 默认、物理公式、容差、真实数据或历史报告。
2. **已实现的功能**
   - EEDF 积分器接受基态截面表或逐级/混合包装对象，保留阈值、未覆盖概率和失败拒绝。
   - 新增 `rate_from_eedf` 类型化入口；独立 `scipy.integrate.quad` 交叉核对 14/34/6 通道。
   - 测试夹具显式归一化合成 PDF，并插入阈值点后按 `zero_onset` 制零阈值下样本。
   - 温度速率工作流可直接读取 v0.2.0 清单与基态参考目录，不再强制依赖旧 mixing baseline。
   - 缺基态参考时返回 `blocked/ground_reference_missing`，不创建输出、不补造历史产物。
3. **执行的命令与真实结果**
   - D1 定向回归：`27 passed`。
   - 温度节点下游回归：`11 passed`。
   - `ruff check .`：通过；`mypy src`：393 个源文件无问题；`git diff --check`：通过。
   - `test_local_nodes_recovery.py`：`2 failed, 6 errors`，均为缺失历史
     `reports/m2_local_temperature_nodes_20261026_v0.1.0` 产物，未发现本轮代码回归。
4. **对科学计算的影响**
   - 未改速率积分公式、默认阈值策略、L2 物理默认或数值容差；仅扩展输入类型与工作流接线。
   - 合成 EEDF 和独立积分只验证软件一致性，不是真实 EEDF、设备标定或实验验证。
5. **已知问题与未运行项**
   - 未运行全库 pytest、Linux、历史冻结报告逐位复现或高级模型审查。
   - 旧基态参考绑定旧版 `electron_average.py`，代码变更后不能继续通过历史身份检查；
     测试改为从真实 raw/atomic 在当前代码下重建临时参考，不改写历史报告。
   - 真实 τ、设备标定和实验协方差继续显式 blocked。
6. **下一步建议**
   - 提交 D1 并快进集成到 `feat/software-closure`；随后按 D2 显式双契约生产接线推进。

## 2026-12-03 L2 本征谱介质与量纲契约

执行环境：Qoder Desktop，Step5 开发策略；宿主未暴露底层模型 ID，本记录不猜测厂商或版本。

1. **实际修改的文件**
   - 修改 `src/arspectwin/spectra/{atomic,cr,lines,coordinates,photon_energy}.py`。
   - 修改 `tests/test_photon_energy_convention.py`、`tests/test_spectral_coordinates.py`、
     `tests/test_spectra.py`。
   - 更新 `docs/PHYSICS_MODELS.md`、`TASKS.md` 与本记录。
   - 未修改桌面层、L1 公式、默认物理调用参数、数据文件或历史报告。
2. **已实现的功能**
   - `atomic_m1_spectrum` 与 `atomic_cr_spectrum` 新增 `wavelength_medium` 关键字；
     显式 `air`/`vacuum` 请求按 Peck–Reeder 标准空气色散转换谱线中心。
   - 线宽参数在显式模式下按所选网格坐标解释；真空/空气往返转换拒绝 185–1700 nm 外外推。
   - 省略新参数时保留旧路径，表列中心直接放到数值网格；M1/CR 旧默认与显式 air 逐字节等价。
   - 增加 Gaussian/Lorentz 有限窗解析面积验收，以及空气中心在真空网格上的转换验收。
3. **执行的命令与真实结果**
   - L2 目标测试：`35 passed`。
   - L2 直接下游（预览、仪器预测、M1/M2 布居谱与后端审计）：`52 passed, 18 skipped`；
     跳过项均为本机 source-bound 数据/模型未分发。
   - `ruff check .`：通过；`mypy src`：393 个源文件无问题。
   - 首次新增 Lorentz 验收因测试公式系数写错而失败，修正为 `Δatan/π` 后通过；
     生产线型实现未改动。
4. **对科学计算的影响**
   - 默认物理路径与冻结产物数值不变；新增的是可显式选择的网格介质和单位边界。
   - 标准空气色散模型只用于坐标转换，不构成 NIST 行选择、吸收系数或实验标定验证。
5. **已知问题与未运行项**
   - 未运行全库 pytest；未验证 Linux；未做历史冻结报告逐位复现。
   - 现有生产调用仍省略 `wavelength_medium`，因此默认路径继续保留旧空气中心约定；
     迁移到真空网格需要逐入口显式传参并做冻结基准对照。
   - 未新增 L1 4s/mixing 入库 fixtures，NGFSRDW raw 缺失状态不变。
6. **下一步建议**
   - 审查并提交 `feat/l2-spectral-contracts`，由用户决定是否开 PR 或推送。
   - 下一批补 L1 合规小 fixtures 与 `coverage_mode/missing_pairs`；不接桌面层。

独立审查补充（固定提交 `85f5777`）：发现 CR 在显式介质转换后用转换中心计算 legacy 光子能量，
会使辐亮度随网格介质变化；已改为表列中心计算能量、转换中心生成线型。补充空气↔真空双向
辐亮度不变测试、独立表列公式基线、混合介质拒绝和非法坐标拒绝。L2 目标测试现为 `39 passed`，
`ruff check .`、`mypy src`、`git diff --check` 通过。该补充创建新提交，不改写 `85f5777`。

## 2026-12-03 L3 显式网格/介质/τ 传输契约

执行环境：Qoder Desktop，Step5 开发策略；宿主未暴露底层模型 ID，本记录不猜测厂商或版本。

1. **实际修改的文件**
   - 修改 `src/arspectwin/spectra/transfer.py`、`tests/test_uniform_slab_transfer.py`、
     `docs/PHYSICS_MODELS.md`、`TASKS.md` 与本记录。
   - 未修改传输公式、生产正演调用、仪器参数、桌面层或历史报告。
2. **已实现的功能**
   - 新增 `propagate_uniform_slab_on_grid`，显式绑定波长网格、air/vacuum 介质和 τ。
   - `optical_depth=None` 明确拒绝；网格必须有限、正、严格递增，τ 必须可广播。
   - 返回 `GridUniformSlabTransfer`，保留网格、介质、τ 与出射谱密度。
   - 保持 `propagate_uniform_slab` 原 API 和数值实现不变。
3. **执行的命令与真实结果**
   - `pytest tests/test_uniform_slab_transfer.py tests/test_instrument.py -q`：`17 passed`。
   - 覆盖 τ→0 恒等、薄/厚极限、非法输入、transfer→instrument 计数关系和两段等价。
   - `ruff check .`、`mypy src`（393 文件）、`git diff --check` 通过。
4. **对科学计算的影响**
   - 无默认数值变化；新增显式输入边界，未生成或伪造 τ，未接入生产链。
5. **已知问题与未运行项**
   - 未运行全库 pytest、Linux、历史报告复现或高级模型审查。
   - 真实 τ 数据来源仍未提供；逃逸因子不能替代 τ。
6. **下一步建议**
   - 对固定提交做独立审查；用户决定是否开 PR 或推送。
   - 后续进入 L4/L5 实验门禁闭环，不接桌面层。

独立审查补充（固定提交 `9428827`）：未发现 Critical/Required；采纳介质提前校验、
τ/入射谱形状拒绝测试和“介质仅作元数据”文档说明。L3 验收现为 `18 passed`，
`ruff check .`、`mypy src`、`git diff --check` 通过。

## 2026-12-03 L4/L5 实验 provider 身份与加权门禁

执行环境：Qoder Desktop，Step5 开发策略；宿主未暴露底层模型 ID，本记录不猜测厂商或版本。

1. **实际修改的文件**
   - 修改 `src/arspectwin/infer/experimental_trials.py`、
     `tests/test_experimental_instrument_context.py`、`TASKS.md` 与本记录。
   - 未修改物理公式、仪器参数、实验数据、授权策略、桌面层或历史报告。
2. **已实现的功能**
   - 试验汇总与产物记录计数方差 provider ID，以及完整校准协方差 provider 的 ID、
     版本、实现哈希、覆盖声明、审查者和审查时间。
   - 新增 M2 加权调试目标端到端测试：默认科学模式仍阻断，显式 debug 模式可计算 NLL，
     产物保留 provider 身份。
   - 保留既有静态协方差快照“单参考预测”限制；未从文件配置动态执行 provider 代码。
3. **执行的命令与真实结果**
   - `pytest tests/test_experimental_likelihood.py tests/test_experimental_instrument_context.py tests/test_multistart.py -q`：`54 passed`。
   - 覆盖无 provider/未审批阻断、协方差矩阵校验、M2 加权成功与默认未授权阻断。
   - `ruff check .`、`mypy src`（393 文件）、`git diff --check` 通过。
4. **对科学计算的影响**
   - 无默认数值或授权变化；只补可追溯身份和软件回归，不宣称实验验证或科学授权。
5. **已知问题与未运行项**
   - 未运行全库 pytest、Linux、真实实验数据或高级模型审查。
   - 文件式 rehearsal 仍未加载协方差 provider，默认 weighted=0；动态 provider 资产加载
     需要单独安全设计与批准，本轮不实现。
6. **下一步建议**
   - 对固定提交做独立审查；用户决定是否开 PR 或推送。
   - 后续进入 L6 `reports_root` 参数化，先做一个平台入口。

独立审查补充（固定提交 `61553ca`）：发现静态协方差快照的数据身份与批准标志未进入产物。
已补 snapshot ID、来源 ID/版本/哈希、metadata/NPZ/method 哈希和批准状态，并增加静态 provider
summary→artifact 全链路测试。M3 验收现为 `55 passed`，`ruff check .`、`mypy src`、
`git diff --check` 通过。

## 2026-12-03 L6 报告根参数化（首个平台入口）

执行环境：Qoder Desktop，Step5 开发策略；宿主未暴露底层模型 ID，本记录不猜测厂商或版本。

1. **实际修改的文件**
   - 修改 `src/arspectwin/platform/m2_retrieval_jobs.py`、
     `tests/test_m2_retrieval_jobs.py`、`TASKS.md` 与本记录。
   - 未修改检索算法、仪器/物理模型、历史清单、桌面层或科研数据。
2. **已实现的功能**
   - `M2RetrievalJobs` 新增 `reports_root`，用于重定位默认 saved demo、library 和 apertures。
   - 显式 `saved/library/apertures` 仍优先；省略时保持旧默认路径。
   - 显式 reports root 缺必要产物时抛出包含缺失路径的 ValueError，不静默替换数据。
3. **执行的命令与真实结果**
   - `pytest tests/test_m2_retrieval_jobs.py tests/test_m2_simulation_jobs.py tests/test_test_isolation.py -q`：`22 passed`。
   - 新增 reports root 重定位、完整检索和缺产物明确拒绝测试。
   - `ruff check .`、`mypy src`（393 文件）、`git diff --check` 通过。
4. **对科学计算的影响**
   - 无数值变化；只改平台输入根路径与缺产物错误口径。
5. **已知问题与未运行项**
   - 尚未清理 platform/infer 其余硬编码 reports 路径；未运行全库 pytest、Linux 或高级模型审查。
   - 历史清单绝对路径兼容策略仍需人工决策。
6. **下一步建议**
   - 对固定提交做独立审查；用户决定是否开 PR 或推送。
   - 后续按入口逐个参数化 reports_root，不一次性重写平台层。

独立审查补充（固定提交 `3f46cf0`）：发现 reports root 在非链接检查前被 resolve，符号链接/junction
可能绕过约束。已改为先 `absolute()` + `no_links()` 再 `resolve()`，并补链接根拒绝测试。
Windows 当前账户无符号链接权限，该用例跳过；L6 回归为 `22 passed, 1 skipped`，
`ruff check .`、`mypy src`、`git diff --check` 通过。

扩展收尾（2026-12-03）：继续完成 `M2SimulationJobs`、`SavedTemperatureComparison` 与
`m2_archive_compatibility` 的 `reports_root` 参数化；归档相对常量改为报告根内路径，
避免重复拼接 `reports/`。核心 L6 回归 `44 passed, 1 skipped`；扩大平台回归
`50 passed, 27 errors`，error 均为本机缺失 `reports/m2_residual_attribution_*` 等历史
产物，不是代码回归。`ruff check .`、`mypy src`、`arspec --help`、`git diff --check` 通过。
其余保存报告类已有 `project_root`，其 `reports/...` 注册项是相对路径，不再新增第二套根参数。

审查前全量验证（2026-12-03）：CI 等价过滤测试实际结果
`3064 passed, 37 skipped, 331 deselected, 5 warnings in 1067.30s`，退出码 0。
该结果覆盖当前 L6 分支；不等于依赖本机科研产物的未过滤全集，也不等于高级模型审查。

## 2026-12-03 多平台模型协作与防丢失交接制度

执行环境：Qoder Desktop，Step5 开发策略；宿主未暴露底层模型 ID，本记录不猜测厂商或版本。

1. **实际修改的文件**
   - 修改 `CONTRIBUTING.md`、`.github/PULL_REQUEST_TEMPLATE.md`、`docs/ADD_A_HOST.md`、
     `TASKS.md` 与本记录。
   - 未修改代码、测试、数据、物理模型或历史报告。
2. **已实现的功能**
   - 明确 Step5 是开发策略名，每次会话记录平台和实际模型 ID/版本。
   - 每个 PR 合并前由高级模型在全新只读会话审查固定提交，优先不同供应商。
   - 增加跨机器交接闸门：提交/推送、干净工作区、任务六项记录、科研产物单独备份与哈希。
   - PR 模板增加开发/审查模型身份、固定 commit、审查结论和产物备份字段。
3. **执行的命令与真实结果**
   - 文档与模板静态检查：`git diff --check` 通过。
   - 未运行代码测试；本轮无代码行为变化。
4. **对科学计算的影响**
   - 无；只改协作与可追溯流程，物理结论仍由人工签署。
5. **已知问题与未运行项**
   - 高级模型审查尚未在各 PR 实际执行；当前提交只完成独立代理复核。
   - 未运行 GitHub Actions、Linux 或跨机真实交接演练。
6. **下一步建议**
   - 按分支逐一开 PR，由用户选择高级模型审查；合并与推送仍由用户决定。

## 2026-12-03 软件闭环阶段 0：L2–L6 与 docs 按层集成

执行环境：WorkBuddy 接管；时间 2026-12-03 17:25:54 +08:00。

1. **实际修改的文件**
   - 新增 `docs/software_closure_sha_map.md`；更新 `TASKS.md` 与本记录。
   - 源码与测试改动全部来自既有分支的 12 个提交，使用 `git cherry-pick -x` 逐提交引入。
   - 未修改物理公式、默认参数、数据文件或历史报告。
2. **已实现的功能**
   - 在 `feat/software-closure` 上按 L2 → L3 → L4/L5 → L6 → docs 顺序引入全部既有成果。
   - 建立 `backup/pre-closure-20261203` → `7a03e5b` 回退指针。
   - 记录每个原提交 SHA 到新提交 SHA 的映射；各层原分支保持不变。
3. **执行的命令与真实结果**
   - 阶段 0 起点全量基线：`3073 passed, 36 skipped, 334 deselected, 0 failed`。
   - L2 定向：`37 passed`；L3：`30 passed`；L4/L5：`55 passed`；L6：`39 passed, 1 skipped`。
   - 集成后 14 个相关测试文件交叉回归：`161 passed, 1 skipped`。
   - `git diff --check` 通过；未推送。
4. **对科学计算的影响**
   - 无新增物理变化；仅把已有分层契约接入连续开发分支。
5. **已知问题与未运行项**
   - 全量基线耗时约 15m38s；最终全量门禁安排在 D6 完成后执行。
   - 真实 τ、设备标定和实验协方差继续保持显式 blocked。
6. **下一步建议**
   - 提交阶段 0 记录，建立 `feat/d2-spectral-contract-v2`，开始 `spectrum_v2` 双契约生产接线。

## 2026-12-03 D2：L2 双契约生产接线

执行环境：WorkBuddy 接管；时间 2026-12-03 17:33:52 +08:00。

1. **实际修改的文件**
   - 新增 `src/arspectwin/spectra/contract_v2.py`、`tests/test_spectral_contract_v2.py`、
     `workflows/generate_spectral_v2_golden.py`、`tests/fixtures/spectral_v2_golden.json`。
   - 修改 `src/arspectwin/spectra/__init__.py`、`TASKS.md` 与本记录。
   - 未修改 `atomic.py`、`cr.py`、`coordinates.py`、旧 CLI 或既有谱函数签名。
2. **已实现的功能**
   - 新增 `SpectralGridDeclaration`，强制声明波长介质、光子能量约定和谱密度单位。
   - 新增 `spectrum_v2`：复用坐标转换与谱密度 Jacobian；约定不一致、非法网格、负值和非真空频率坐标均拒绝。
   - 守恒硬门禁使用解析往返数组误差（默认容差 `1e-9`）；积分差保留为审计字段，避免把非线性坐标的离散求积误判为物理不守恒。
   - 新增 `compare_legacy_and_v2`，在 v2 网格上比较未转换旧路径与转换后新路径，输出峰位偏移、积分比和相对 L1 差异。
   - 入库 401 点合成金样本，绑定三个源码文件 SHA-256、配置 SHA-256、数组与容差，明确 `synthetic_test_only`。
3. **执行的命令与真实结果**
   - D2 新测试：`13 passed`。
   - D2 验收（v2、photon energy、coordinates、spectra、atomic CR）：`50 passed`。
   - `mypy src`：394 个源文件无问题；`ruff check .` 与 `git diff --check` 在提交前复核。
   - 开发中捕获并修正密度 Jacobian 倒数错误；最终空气→真空往返相对误差约 `5.4e-17`。
4. **对科学计算的影响**
   - 旧谱函数和默认数值路径不变；新边界只做显式坐标/单位转换与审计。
   - 合成金样本只验证软件契约，不是原子数据、设备标定或实验验证。
5. **已知问题与未运行项**
   - 空气→真空离散积分差约 `5.6e-6`，已如实写入金样本审计字段；硬门禁使用往返数组误差，未放宽容差。
   - 未运行全量 pytest；最终总门禁安排在 D6 完成后。
6. **下一步建议**
   - 提交 D2 并快进集成分支，进入 D3 版本化 forward 管线。

## 2026-12-03 D3：L3 版本化 forward 管线

执行环境：WorkBuddy 接管；时间 2026-12-03 17:38:09 +08:00。

1. **实际修改的文件**
   - 新增 `src/arspectwin/spectra/tau.py`、`src/arspectwin/spectra/forward.py`、
     `tests/test_forward_pipeline.py`。
   - 修改 `src/arspectwin/spectra/__init__.py`、`TASKS.md` 与本记录。
   - 未修改 `transfer.py`、仪器模型、薄光学默认或历史报告。
2. **已实现的功能**
   - 新增 `TauSource`/`OpticalDepth`：τ 必须声明 synthetic、外部文件或 derived 来源；外部/derived 必须带 SHA-256。
   - 新增 JSON τ 加载器，读取前核对文件字节哈希；缺输入、哈希篡改、非法值均明确拒绝。
   - 新增 `synthetic_test_optical_depth`，必须显式 `confirm_test_only=True`。
   - 真实 τ 推导固定返回 `blocked/tau_derivation_requires_calibrated_density`。
   - 新增 `forward_spectrum`：复用 `propagate_uniform_slab_on_grid`，可显式接仪器，记录 transfer 与计数守恒审计。
   - 为避免 `instrument.general → spectra → forward` 循环导入，forward 保持子模块入口，不在 `spectra/__init__` 顶层导出。
3. **执行的命令与真实结果**
   - D3 验收（uniform slab + forward pipeline）：`29 passed`。
   - `ruff check .`：通过；`mypy src`：396 个源文件无问题；`git diff --check` 在提交前复核。
   - 分段等价测试在 `1e-316` 尾部使用 `1e-300` 绝对容差，避免把次正规数舍入误判为物理差异。
4. **对科学计算的影响**
   - 旧薄光学路径不变；新管线显式选择，缺 τ 不默认零。
   - synthetic τ 只用于软件验收，不构成真实标定或实验验证。
5. **已知问题与未运行项**
   - 真实 τ 推导仍 blocked；外部 τ 只验证字节身份，不替代科学审查。
   - 未运行全量 pytest；最终总门禁安排在 D6 完成后。
6. **下一步建议**
   - 提交 D3 并快进集成分支，进入 D4 通用扫描采集与回放。

## 2026-12-03 D4：L4 通用扫描采集与回放

执行环境：WorkBuddy 接管；时间 2026-12-03 17:41:40 +08:00。

1. **实际修改的文件**
   - 新增 `src/arspectwin/instrument/acquisition.py`、`tests/test_scan_acquisition.py`。
   - 修改 `src/arspectwin/experiment/observation.py`、`src/arspectwin/experiment/preprocess.py`、
     `TASKS.md` 与本记录。
   - 未修改旧像素数组、预处理数值路径、仪器参数或历史报告。
2. **已实现的功能**
   - 新增 `ScanAxis`、`TimeBinSpec`、`RepeatAccumulation`、`ScanAcquisitionSpec` 与结果结构，
     覆盖中心波长、时间零点、time-bin、trigger 和重复累积。
   - 新增合成扫描回放：在每个中心构造窄带探针，复用 `simulate_general_spectrometer`，
     按 trigger/time-bin/repeat 生成 Poisson 计数；相同 seed 可复现。
   - 非 synthetic 请求缺单色仪/PMT/SR430 标定身份时返回 `scan_calibration_missing`；
     即使提供身份，本轮仍返回 `scan_real_hardware_not_authorized`。
   - observation/preprocess 新增 `pixel_channel_sample_labels` 兼容层，旧像素路径不变。
3. **执行的命令与真实结果**
   - D4 新测试：`8 passed`。
   - D4 验收（scan、observation adapter、preprocessing、instrument）：`25 passed`。
   - `ruff check .`：通过；`mypy src`：397 个源文件无问题；`git diff --check` 在提交前复核。
4. **对科学计算的影响**
   - 新回放只验证软件扫描合同，不是真实单色仪、PMT、SR430 标定或实验数据。
   - 旧 observation/preprocess 接口和数值路径未改变。
5. **已知问题与未运行项**
   - 真实硬件采集未授权；合成探针模型不代表真实扫描谱响应。
   - 未运行全量 pytest；最终总门禁安排在 D6 完成后。
6. **下一步建议**
   - 提交 D4 并快进集成分支，进入 D5 有界拟合与 multistart 适配。

独立审查补充（固定提交 `881da9a`）：补齐 `migrations/`、`outputs/`、`data/calibration/`
备份边界，PR 模板新增全新只读会话、审查范围、实际命令输出和合并闸门检查项。
`git diff --check` 与工程配置测试 `4 passed` 通过；高级模型实际审查仍未执行。

## 2026-12-03 D5：L5 有界拟合与 multistart 适配

执行环境：WorkBuddy 接管；时间 2026-12-03 17:47:09 +08:00。

1. **实际修改的文件**
   - 新增 `src/arspectwin/infer/bounded_fit.py`、`tests/test_bounded_fit.py`。
   - 修改 `TASKS.md` 与本记录；未修改旧 WLS/MAP、multistart、实验记录器或历史报告。
2. **已实现的功能**
   - 新增 `BoundedParameter`/`BoundedFitSpec`：参数边界、初始点、额外起点、缩放和硬评估预算。
   - 新增 `fit_bounded_wls`、`fit_bounded_wls_multistart` 与 `fit_bounded_experimental`。
   - 单起点与 multistart 均保留每次尝试的成功、优化失败或异常状态；预算耗尽不返回部分解。
   - 实验拟合依次检查 debug、数据/仪器审批、计数方差 provider、动态校准协方差 provider、静态协方差禁用和预算。
3. **执行的命令与真实结果**
   - D5 新测试：`12 passed`。
   - D5 相关回归（bounded fit、multistart、experimental likelihood、instrument context）：`67 passed`。
   - `ruff check .`：通过；`mypy src`：398 个源文件无问题；`git diff --check`：通过。
   - 开发中修正三个 WLS 测试夹具的标量/数组形状不匹配；生产拟合实现未为该测试问题放宽容差。
4. **对科学计算的影响**
   - 旧拟合入口与默认数值路径不变；新入口只在显式配置下施加边界、预算和实验门禁。
   - debug/synthetic 测试不构成真实实验协方差、设备标定或科学授权。
5. **已知问题与未运行项**
   - 未运行全库 pytest；最终总门禁安排在 D6 完成后。
   - 真实实验拟合仍受审批、协方差 provider 和预算边界约束，不自动获得科学有效性。
6. **下一步建议**
   - 提交 D5 并快进集成分支，进入 D6 统一 RunSpec、便携恢复与总门禁。

## 2026-12-03 D6：统一 RunSpec、便携恢复与总门禁

执行环境：WorkBuddy 接管；时间 2026-12-03 18:21:23 +08:00。

1. **实际修改的文件**
   - 新增 `src/arspectwin/run.py`、`src/arspectwin/portable.py`、`tests/test_unified_run.py`、
     `tests/fixtures/synthetic_run_config.json`、`docs/software_closure_run_guide.md`。
   - 修改 `src/arspectwin/cli.py`、`TASKS.md` 与本记录；未修改旧物理默认、旧 CLI 或历史报告。
2. **已实现的功能**
   - 新增 `RunSpec` 与 synthetic 配置：绑定配置、输出、reports root 和可选期望 SHA-256。
   - 配置一次读取为字节快照，哈希校验、JSON 解析、执行与产物记录使用同一份字节。
   - 新增 `arspec run validate|synthetic|validate-artifact|backup|restore|validate-portable`。
   - 产物包含输入快照、NPZ 数组、结果审计、manifest 与内容哈希 receipt；验证器重建完整身份。
   - 便携 ZIP 拒绝路径穿越、符号链接、重复/大小写别名、文件目录冲突和未列出条目。
   - 恢复先写 sibling staging，验证后改名；sidecar 最终改名失败时回退目标，不自动删除审计残留。
3. **执行的命令与真实结果**
   - D6 定向：`23 passed`；覆盖正负门禁、配置竞态、哈希/数组/receipt 篡改、便携往返和 CLI。
   - `ruff check .`：通过；`mypy src`：400 个源文件无问题；`arspec run --help`：通过。
   - 独立只读复核先后发现配置竞态、嵌套同名文件漏检、semantic 声明、备份源内目标和恢复失败路径；
     均已修复并补测试，未放宽容差或伪造身份。
4. **对科学计算的影响**
   - 新入口只执行显式 synthetic 软件验收；真实 τ、设备标定、实验协方差和科学授权继续 blocked。
   - 旧 L2 默认、旧函数签名和旧数值路径不变。
5. **已知问题与未运行项**
   - 最终 CI 等价全量测试正在运行；结果将追加到本节并写入交付文档。
   - 未执行真实硬件、真实实验拟合、Linux 全量、推送、main 合并或正式高级模型审查。
6. **下一步建议**
   - 全量门禁完成后据实记录，提交 D6、快进集成分支并汇总最终 SHA 与交付清单。

D6 最终门禁（2026-12-03 18:29:11 +08:00）：CI 等价过滤全量实际结果
`3169 passed, 37 skipped, 334 deselected, 5 warnings, 0 failed`，耗时 `1103.59s`。
警告为既有 Matplotlib `set_bad` 弃用与无标签图例警告，无失败。该结果不等同于缺本机科研产物的
未过滤全集、Linux 全量、真实实验验证或正式高级模型审查。随后提交 D6 并快进集成分支；
最终提交身份见 `docs/software_closure_delivery_20261203.md`。

## 2026-12-03 Qoder 审查问题修复（R01–R10、M01）

执行环境：WorkBuddy 接管；时间 2026-12-03 19:35:20 +08:00。分支 `fix/qoder-review-20261203`。

1. **实际修改的文件**
   - 源码：`spectra/{contract_v2,coordinates,photon_energy,tau,forward}.py`、
     `instrument/acquisition.py`、`infer/bounded_fit.py`、`run.py`、`portable.py`、
     `workflows/{build_m2_temperature_rates,generate_spectral_v2_golden}.py`。
   - 测试：`test_{spectral_contract_v2,forward_pipeline,photon_energy_convention,scan_acquisition,
     bounded_fit,temperature_rates_workflow,unified_run}.py`。
   - 金样本：`tests/fixtures/spectral_v2_golden.json`（R01 修正后重生成，容差不变）。
2. **已实现的功能**
   - R01 介质 Jacobian 改用含 Peck–Reeder 色散导数的完整表达式，独立解析导数验证，离散积分误差 9.5e-15。
   - R02 air→vacuum 迭代裁剪到真空有效域，185/1700nm 合法端点往返通过，超界仍拒绝。
   - R03 外部 τ JSON 增加必填 `wavelength_medium` 并拒绝未知字段与显式参数冲突。
   - R04 τ 数组只读冻结，数值 SHA-256 绑定并在 forward 消费重算；DERIVED 来源在 forward 明确 blocked。
   - R05 forward 拒绝 NaN/Inf 计数与审计值；R06 ScanAcquisition 强制整数/有限/非负计数与累计一致性。
   - R07 单起点预算耗尽保留失败 attempt；M01 实验 multistart 每次 attempt 评估数改增量。
   - R08 温度速率工作流把 raw 截面纳入来源绑定与漂移检查。
   - R09/R10 目录与 ZIP 共享 payload 验证器；强制必需产物、NPZ 可读性与 array_shapes/dtype/有限性校验。
3. **执行的命令与真实结果**
   - 定向回归：`204 passed`；物理契约组 `86 passed`；unified_run `38 passed`（含 repeat≠trigger 轴回归）。
   - Qoder 物理/D6 探针反例全部正确拒绝；R1 Jacobian 相对误差 0、R2 端点正常。
   - `ruff check .`、`mypy src`（400 文件）、`git diff --check` 均通过。
   - CI 等价全量：`3211 passed, 37 skipped, 334 deselected, 5 warnings, 1 failed`；
     唯一失败 `test_configured_integration.py::test_stopping_rejects_both_queues[configured]`
     为 Windows 本地 HTTP 连接中止（WinError 10053）偶发，单独复跑 `2 passed`，与本轮改动无关。
4. **对科学计算的影响**
   - 仅修正空气/真空谱密度转换的 Jacobian 与来源/身份边界；真实 τ、设备标定、实验授权仍 blocked。
   - L2 旧默认与旧数值路径不变。
5. **已知问题与未运行项**
   - 未运行真实硬件、真实实验拟合、Linux 全量或正式高级模型复审。
6. **下一步建议**
   - 由独立复审确认 R01–R10/M01 闭合后，提交并快进集成到 `feat/software-closure`。

## 2026-12-03 复审残余修复（F01–F04）

执行环境：WorkBuddy 接管；时间 2026-12-03 21:18:45 +08:00。分支 `fix/qoder-review-20261203`。

1. **实际修改的文件**
   - `src/arspectwin/spectra/tau.py`、`src/arspectwin/run.py`、
     `tests/test_forward_pipeline.py`、`tests/test_unified_run.py`。
2. **已实现的功能**
   - F01（R04 残余）：外部/derived τ 缺失数值绑定时在构造阶段拒绝，不再自动重签；
     数值绑定仅由 hash 校验的 loader 建立；synthetic τ 仍允许自动绑定。
   - F02（R10 残余）：产物验证器重算 `scan_counts.sum(axis=0)` 核验累计数组，拒绝 sum/mean 替换与偏移。
   - F03（R10 残余）：时间箱与触发轴由绑定配置（width/count/interval/time-zero）重建核验，拒绝轴数值漂移。
   - F04（R10 残余）：原始扫描计数必须非负整数、期望非负；观测 counts/expected 一维非负且与像素中心同长。
3. **执行的命令与真实结果**
   - 新增 7 个联动篡改反例（同时更新 NPZ 与 result.json 声明并重签身份）全部被三入口拒绝。
   - 定向回归：`211 passed`；unified_run+forward `73 passed`。
   - `ruff check .`、`mypy src`（400 文件）、`git diff --check` 均通过。
4. **对科学计算的影响**
   - 仅收紧外部 τ 来源真实性契约与合成产物结构校验；真实 τ、设备标定、实验授权仍 blocked。
5. **已知问题与未运行项**
   - 未运行真实硬件、真实实验拟合、Linux 全量或正式高级模型复审。
6. **下一步建议**
   - 提交 F01–F04 修复，交由独立复审再次确认，通过后快进集成。

## 2026-12-04 全栈阶段 0：FastAPI+React 骨架与最小闭环

执行环境：WorkBuddy 接管；时间 2026-12-04 04:40:20 +08:00。分支 `feat/software-closure`（F01–F04 已快进集成并推送）。

1. **实际修改的文件**
   - `AGENTS.md`（放宽 Web 约束 + 新增 §12 全栈层）、`pyproject.toml`（新增 `web` 可选依赖组）。
   - 新增 `backend/`（FastAPI：`main.py`、`schemas.py`、`routers/spectrum.py`）。
   - 新增 `frontend/`（React 19 + TS + Vite 8 + Tailwind 4：`src/App.tsx` 等）。
2. **已实现的功能**
   - 后端 FastAPI：`/api/health` 健康检查 + `/api/spectrum/preview` 合成单线正演（薄包装 `src/arspectwin`）。
   - 前端：ArSpecTwin 工作台页面，参数表单 + 原生 SVG 光谱图（源 vs 出射），Vite 代理 `/api` 到 8000。
   - 核心计算库 `src/arspectwin` 未改动，物理/哈希/身份体系不变。
3. **执行的命令与真实结果**
   - 后端 `preview` 逻辑：τ=0.2 时透射保留率 0.906346，synthetic_test_only=True。
   - `curl /api/health` 与 `/api/spectrum/preview`（直接 + 经前端代理）均返回正确 JSON。
   - 前端 `npm run build`（tsc + vite）通过；`ruff check backend/` 通过。
   - 提交 `907b229`。
4. **对科学计算的影响**
   - 无。仅新增 REST 薄包装与前端展示层，未改任何数值算法。
5. **已知问题与未运行项**
   - React 实际为 19（脚手架最新），非最初表述的 18；如需降级再处理。
   - 未做：后端 mypy 纳入、前端单元测试、生产托管（FastAPI 托管 dist）、D6 能力 Web 化。
6. **下一步建议**
   - 阶段 1：D6 能力 Web 化（RunSpec 运行/验证/便携备份恢复的 REST + 前端界面）。
   - 阶段 2：光谱/扫描/拟合可视化；阶段 3：M1/M2 门户整合。

## 2026-12-04 全栈阶段 1：D6 能力 Web 化

执行环境：WorkBuddy 接管；时间 2026-12-04 07:47:11 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：`backend/schemas.py`（SyntheticRunRequest 与 run 结果模型）、`backend/runs.py`（RunService）、
     `backend/routers/run.py`、`backend/main.py`（挂载 run 路由）、`.gitignore`（忽略 `/runs/`）。
   - 前端：`src/types.ts`、`src/components/{SpectrumChart,SpectrumPreview,SyntheticRun}.tsx`、
     `src/App.tsx`（tab 导航：光谱预览 / 合成运行）。
2. **已实现的功能**
   - 后端 REST：`POST /api/run/{execute,validate-artifact,backup,restore}`，薄包装
     `arspectwin.run` + `arspectwin.portable`；单位桥接 nm/pm → m；runs 目录 `runs/<run_id>/`。
   - 前端「合成运行」页：RunSpec 配置表单 → 运行 → 光谱曲线（出射辐射 vs 光学厚度）+ 审计摘要，
     以及验证/便携备份/恢复按钮。
3. **执行的命令与真实结果**
   - 直接调用：execute→validate→backup→restore 全链路 valid/completed；scan_counts 形状 (2,3,4,9)。
   - HTTP（经前端代理）：`/api/run/execute` 返回 valid + artifact_count=3；validate/backup/restore 均 completed。
   - 前端 `npm run build`（tsc + vite）通过；`ruff check backend/` 通过。
   - 提交 `372a28d`。
4. **对科学计算的影响**
   - 无。仅新增 REST 薄包装与前端界面，未改数值算法或哈希/身份体系。
5. **已知问题与未运行项**
   - 未做：后端 mypy 纳入、前端单元测试、生产托管（FastAPI 托管 dist）、扫描热力图可视化。
   - runs/ 目录本地保留不入库（.gitignore）。
6. **下一步建议**
   - 阶段 2：光谱/扫描/拟合可视化增强（扫描计数热力图、时间/触发轴、拟合界面）。
   - 阶段 3：M1/M2 门户整合到统一工作台。

## 2026-12-04 全栈阶段 2：扫描可视化与谱线拟合

执行环境：WorkBuddy 接管；时间 2026-12-04 07:58:51 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：`backend/schemas.py`（RunResultResponse 增时间轴/期望计数；新增 LineFit 模型）、
     `backend/runs.py`（返回 scan_time_bins_s/scan_trigger_times_s/scan_expected_counts）、
     `backend/routers/fit.py`（新增）、`backend/main.py`（挂载 fit 路由）。
   - 前端：`src/types.ts`、`src/components/{ScanHeatmap,LineFit}.tsx`（新增）、
     `SyntheticRun.tsx`（热力图 + 时间轴）、`App.tsx`（新增「谱线拟合」tab）。
2. **已实现的功能**
   - 合成运行页新增：触发时刻/时间箱中心展示 + 累计计数热力图（对 trigger 求和，time-bin × 中心）。
   - 新增「谱线拟合」页：合成含噪光谱 → fit_bounded_wls 恢复谱线中心/线宽，展示观测 vs 拟合曲线与尝试记录。
3. **执行的命令与真实结果**
   - 拟合：真值 750nm/150pm → 拟合 750.001nm/148.974pm，55 次评估，1 条 attempt。
   - 时间轴：scan_time_bins_s [0.125..0.875]、scan_trigger_times_s [0,1,2]。
   - HTTP（经前端代理）fit/line 返回 fitted；前端 `npm run build` 通过；`ruff check backend/` 通过。
   - 提交 `ff6fee3`。
4. **对科学计算的影响**
   - 无。仅新增可视化与薄包装；拟合复用 D5 有界 WLS，未改数值算法。
5. **已知问题与未运行项**
   - 热力图为单色深浅映射（未用期刊色阶）；扫描为合成数据，非真实实验拟合。
   - 未做：后端 mypy、前端单元测试、生产托管、多起点拟合界面。
6. **下一步建议**
   - 阶段 3：M1/M2 门户整合到统一工作台；或先补生产托管（FastAPI 托管 dist）与一键启动脚本。

## 2026-12-04 全栈阶段 3：M1/M2 门户索引页

执行环境：WorkBuddy 接管；时间 2026-12-04 08:30:38 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：`backend/routers/portals.py`（新增，扫描 `workflows/serve_*.py` 的 docstring）、
     `backend/schemas.py`（PortalInfo/PortalListResponse）、`backend/main.py`（挂载）。
   - 前端：`src/components/Portals.tsx`（新增）、`src/types.ts`、`src/App.tsx`（新增「M1/M2 门户」tab）。
2. **已实现的功能**
   - 新增 `/api/portals`：扫描 31 个 `serve_*.py`，返回名称/描述/脚本/分类（M1 17、M2 14）。
   - 前端「M1/M2 门户」页：按 M1/M2 分组展示所有遗留门户的名称、用途描述与启动脚本路径。
3. **执行的命令与真实结果**
   - HTTP（经前端代理）`/api/portals` 返回 31 个门户；前端 `npm run build` 通过；`ruff check backend/` 通过。
   - 提交 `232677e`。
4. **对科学计算的影响**
   - 无。仅新增门户索引/导航，未启动任何门户，未改数值算法。
5. **已知问题与未运行项**
   - 门户索引仅为导航，未真正整合门户的功能到 React；逐个门户的运行时重写仍是后续工作。
   - 未做：后端 mypy、前端单元测试、生产托管、一键启动脚本。
6. **下一步建议**
   - 补生产托管（FastAPI 托管 dist）+ 一键启动脚本；随后按需逐个把门户能力迁入 React。

## 2026-12-04 全栈阶段 3 全量接入：31 门户统一启动与嵌入

执行环境：WorkBuddy 接管；时间 2026-12-04 16:35:39 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：新增 `backend/portal_manager.py`；修改 `backend/routers/portals.py`、`backend/schemas.py`、
     `backend/main.py`、`pyproject.toml`（dev 增加 httpx）。
   - 前端：`src/components/Portals.tsx`、`src/types.ts`。
   - 旧门户 CSP：`m1_{demo_hub,exposure_browser,factorial_overview,portal,recovery_results_browser,
     research_overview,scenario_browser}.py` 允许 loopback iframe。
   - 测试：新增 `tests/test_backend_portals.py`；文档：`AGENTS.md`。
2. **已实现的功能**
   - `PortalManager` 扫描 31 个 `serve_*.py`，AST 提取参数（必填/类型/选项/默认值），
     白名单启动子进程（无 shell）、日志诊断、URL 检测、停止与关停清理。
   - REST：`GET /api/portals`、`POST /api/portals/{name}/launch|stop`、`GET /api/portals/{name}/logs`。
   - 前端「M1/M2 门户工作台」：动态参数表单、启动/停止、运行状态、日志错误、iframe 嵌入/新标签打开。
3. **执行的命令与真实结果**
   - 门户发现：31 个（M1 17 / M2 14），全部提取到参数；未知门户与缺必填参数返回 400。
   - 无本地报告的门户启动失败返回 422 + 完整 traceback（保留旧数据边界，不伪造可运行）。
   - 测试：`test_backend_portals.py` 6 passed；受影响旧门户组 14 + 81 + 11 passed。
   - 前端 `npm run build` 通过；`ruff check backend/ src/arspectwin/platform/` 通过。
   - 提交 `9edff92`。
4. **对科学计算的影响**
   - 无数值算法变化；仅放宽 7 个旧门户的 frame-ancestors 到 loopback，其他 CSP 指令不变。
5. **已知问题与未运行项**
   - 这是“统一启动 + 嵌入”接入层，不是 31 个门户业务页面的 React 重写；旧页面仍 iframe/新标签运行。
   - 多数门户依赖本地 reports/data，当前机器启动会按原边界拒绝；未做真实数据全部门户实跑。
   - 未做：后端 mypy、前端单元测试、生产托管、一键启动脚本。
6. **下一步建议**
   - 补生产托管与一键启动；按实际使用频率逐个把门户页面迁入 React，保留 iframe 回退。

## 2026-12-04 全栈生产托管与一键启动

执行环境：WorkBuddy 接管；时间 2026-12-04 16:55:35 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - `backend/main.py`（`create_app(frontend_dist)` + 同源静态托管）、新增 `src/arspectwin/web.py`、
     `Start-ArSpecTwin-Fullstack.ps1`、`pyproject.toml`（`arspec-web` 入口）。
   - 新增 `tests/test_backend_static.py`、`tests/test_web_launcher.py`；更新 `AGENTS.md`。
2. **已实现的功能**
   - 生产模式 FastAPI 同源托管 `frontend/dist`（`/`、`/assets/*`、favicon）；缺 bundle 返回 503 提示。
   - `arspec-web`：按需 `npm install` / `npm run build`，启动 uvicorn，自动打开浏览器；
     PowerShell 一键脚本默认 127.0.0.1:8000。
3. **执行的命令与真实结果**
   - 生产模式 8001 实测：`/` 返回 HTML、JS 资产 200、`/api/health` 与 preview 正常。
   - 测试：生产托管 + 启动器 + 门户接入共 11 passed；Ruff 通过；mypy 401 文件无问题。
   - PowerShell 启动脚本语法解析通过。
4. **对科学计算的影响**
   - 无。仅新增静态托管与启动入口。
5. **已知问题与未运行项**
   - 未跑全库测试；未做 HTTPS/反向代理/公网部署；Node/npm 为一键构建前置条件。
6. **下一步建议**
   - 推送到远端；按实际使用频率逐页把门户迁移为 React，保留 iframe 回退。

## 2026-12-04 M2 检索平台 React 迁移（第一页）

执行环境：WorkBuddy 接管；时间 2026-12-04 17:12:36 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：新增 `backend/m2_retrieval.py`、`backend/routers/m2_retrieval.py`；修改 `backend/main.py`。
   - 前端：新增 `src/components/M2Retrieval.tsx`、扩展 `src/types.ts` 与 `src/App.tsx`。
   - 测试：新增 `tests/test_backend_m2_retrieval.py`；更新 `AGENTS.md`。
2. **已实现的功能**
   - REST：`/api/m2/retrieval/{status,catalog,jobs,jobs/{id},jobs/{id}/artifacts/{name}}`，
     懒封装旧 `M2RetrievalJobs`，保留来源/哈希/候选库边界。
   - React「M2 检索」页：来源选择、任务提交/轮询、参数与温度 SSE 表、结果图与下载。
   - 缺本地候选库/保存模拟时显示 blocked 原因，catalog 返回 409，不伪造可运行。
3. **执行的命令与真实结果**
   - 状态端点实测 available=false，列出 3 个缺失 reports 产物；catalog 返回 409。
   - 测试：M2 检索 + 生产托管 + 门户 + 启动器共 12 passed；前端 build 通过；
     Ruff 通过；mypy 401 文件无问题。
4. **对科学计算的影响**
   - 无。复用旧检索实现，未改候选库、评分或科学算法。
5. **已知问题与未运行项**
   - 当前机器缺 1080 点候选库、retrieval-inputs.npz 和保存模拟，未做真实检索实跑。
   - 未做其余 30 个门户页面 React 化。
6. **下一步建议**
   - 数据补齐后验证 M2 检索全链路；继续迁移下一个高频门户（M1 Demo Hub 或 M2 机制/混合页）。

## 2026-12-04 M1 Demo Hub React 迁移（第二页）

执行环境：WorkBuddy 接管；时间 2026-12-04 17:20:30 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：新增 `backend/m1_demo_hub.py`、`backend/routers/m1_demo_hub.py`；修改 `backend/main.py`。
   - 前端：新增 `src/components/{DemoHub,StepSpectrum}.tsx`、扩展 `src/types.ts` 与 `src/App.tsx`。
   - 测试：新增 `tests/test_backend_m1_demo_hub.py`；更新 `AGENTS.md`。
2. **已实现的功能**
   - REST：`/api/m1/demo/{status,overview,simulation,recovery/catalog,recovery/observations,recovery/download}`。
   - React「M1 Demo」页：总览指标/曝光表、保存模拟谱原生像素阶梯图、恢复观测/拟合曲线/下载。
   - 缺保存曝光/恢复产物时明确 blocked，overview/catalog 返回 409。
3. **执行的命令与真实结果**
   - 状态端点实测 available=false，缺失 `reports/m1_exposure_jobs_20261007_v0.1.0/exposure-jobs.manifest.json`。
   - 测试：Demo Hub + M2 检索 + 生产托管 + 门户 + 启动器共 13 passed；前端 build 通过；
     Ruff 通过；mypy 401 文件无问题。
4. **对科学计算的影响**
   - 无。复用旧只读 DemoHub/ResultsBrowser，未执行新科学计算。
5. **已知问题与未运行项**
   - 当前机器缺保存曝光/恢复产物，未做真实 Demo Hub 数据实跑。
   - 未做其余 29 个门户页面 React 化。
6. **下一步建议**
   - 继续迁移 M2 机制/混合页；数据补齐后分别验证 Demo Hub 与 M2 检索全链路。

## 2026-12-04 M2 机制诊断 React 迁移（第三页）

执行环境：WorkBuddy 接管；时间 2026-12-04 18:06:28 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：新增 `backend/m2_mechanism.py`、`backend/routers/m2_mechanism.py`；修改 `backend/main.py`。
   - 前端：新增 `src/components/Mechanism.tsx`、扩展 `src/types.ts` 与 `src/App.tsx`。
   - 测试：新增 `tests/test_backend_m2_mechanism.py`；更新 `AGENTS.md`。
2. **已实现的功能**
   - REST：`/api/m2/mechanism/{status,metadata,lines/{nm},download/{name}}`。
   - React「M2 机制」页：三条谱线切换、残差/上能级/供体/主链路/流量变化表、保存图表与原始文件下载。
   - 缺 3 个机制报告时明确 blocked，metadata/lines 返回 409。
3. **执行的命令与真实结果**
   - 状态端点实测 available=false，缺失 `m2_residual_attribution_20261026_v0.1.0/...manifest.json`。
   - 测试：机制 + Demo Hub + M2 检索 + 生产托管 + 门户 + 启动器共 14 passed；
     前端 build 通过；Ruff 通过；mypy 401 文件无问题。
4. **对科学计算的影响**
   - 无。复用旧只读 `SavedMechanismDiagnostics`，未重算贡献或机制。
5. **已知问题与未运行项**
   - 当前机器缺 3 个机制诊断报告，未做真实机制数据实跑。
   - 未做其余 28 个门户页面 React 化。
6. **下一步建议**
   - 继续迁移 M2 混合扰动页；数据补齐后验证机制/混合全链路。

## 2026-12-04 M2 混合扰动 React 迁移（第四页）

执行环境：WorkBuddy 接管；时间 2026-12-04 18:18:51 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：新增 `backend/m2_mixing.py`、`backend/routers/m2_mixing.py`；修改 `backend/main.py`。
   - 前端：新增 `src/components/Mixing.tsx`、扩展 `src/types.ts` 与 `src/App.tsx`。
   - 测试：新增 `tests/test_backend_m2_mixing.py`；更新 `AGENTS.md`。
2. **已实现的功能**
   - REST：`/api/m2/mixing/{status,metadata,views/{policy},download/{token}}`。
   - React「M2 混合」页：zero_onset/clipped_table 切换、响应/割线/排序表、保存图表与原始文件下载。
   - 缺 2 个报告与 2 个验证文件时明确 blocked，metadata/views 返回 409。
3. **执行的命令与真实结果**
   - 状态端点实测 available=false，缺失 `m2_mixing_perturbation_20261027_v0.1.0/...manifest.json`。
   - 测试：混合 + 机制 + Demo Hub + M2 检索 + 生产托管 + 门户 + 启动器共 15 passed；
     前端 build 通过；Ruff 通过；mypy 401 文件无问题。
4. **对科学计算的影响**
   - 无。复用旧只读 `SavedMixingDiagnostics`，未求解、拟合或重算。
5. **已知问题与未运行项**
   - 当前机器缺混合报告/验证文件，未做真实混合数据实跑。
   - 未做其余 27 个门户页面 React 化。
6. **下一步建议**
   - 继续迁移 M2 节点/直接温度页；数据补齐后验证四页全链路。

## 2026-12-04 M2 节点/直接温度 React 迁移（第五页）

执行环境：WorkBuddy 接管；时间 2026-12-04 18:21:07 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：新增 `backend/m2_nodes.py`、`backend/routers/m2_nodes.py`；修改 `backend/main.py`。
   - 前端：新增 `src/components/Nodes.tsx`、扩展 `src/types.ts` 与 `src/App.tsx`。
   - 测试：新增 `tests/test_backend_m2_nodes.py`；更新 `AGENTS.md`。
2. **已实现的功能**
   - REST：`/api/m2/nodes/{status,metadata,views/{temperature}/{policy},download/{token}}`。
   - React「M2 节点」页：2.25/2.5/2.75 eV 与两策略切换、期望计数谱、summary、29 条光分支表、原始文件下载。
   - 缺直接温度报告时明确 blocked，metadata/views 返回 409。
3. **执行的命令与真实结果**
   - 状态端点实测 available=false，缺失 `m2_te2p5_forward_20261025_v0.1.1/te2p5.manifest.json`。
   - 测试：节点 + 混合 + 机制 + Demo Hub + M2 检索 + 生产托管 + 门户 + 启动器共 16 passed；
     前端 build 通过；Ruff 通过；mypy 401 文件无问题。
4. **对科学计算的影响**
   - 无。复用旧只读 `SavedTemperatureNodes`，未平均、求解或插值。
5. **已知问题与未运行项**
   - 当前机器缺直接温度报告，未做真实节点数据实跑。
   - 未做其余 26 个门户页面 React 化。
6. **下一步建议**
   - 继续迁移 M2 节点对比/像素残差页；数据补齐后验证五页全链路。

## 2026-12-04 M2 接入完成（8 页面 React + 6 平台 iframe）

执行环境：WorkBuddy 接管；时间 2026-12-04 18:26:19 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：新增 `backend/m2_saved.py`、`backend/routers/m2_saved.py`；修改 `backend/main.py`。
   - 前端：新增 `src/components/{M2Saved,M2Reports,M2Matrix}.tsx`；扩展 `src/App.tsx`。
   - 测试：新增 `tests/test_backend_m2_saved.py`；更新 `AGENTS.md`。
2. **已实现的功能**
   - 通用保存报告接入：五温度比较、反演诊断、节点对比、像素残差（status/metadata/views/download）。
   - React「M2 报告」页：四项切换，元数据表/策略视图/图表与原始文件下载。
   - React「M2 矩阵」页：14 个 M2 门户接入状态与运行状态；8 个 React、6 个统一启动/iframe。
3. **执行的命令与真实结果**
   - 四个保存报告状态端点均 available=false，分别列出缺失报告路径；metadata 409。
   - 测试：M2 全套 + 生产托管 + 门户 + 启动器共 20 passed；前端 build 通过；
     Ruff 通过；mypy 401 文件无问题。
4. **对科学计算的影响**
   - 无。全部复用旧只读保存报告类，未求解、拟合、重算或伪造。
5. **已知问题与未运行项**
   - 当前机器缺全部 M2 保存报告，页面均 blocked，未做真实数据实跑。
   - 6 个交互平台未 React 化，仍通过统一启动/iframe 使用。
6. **下一步建议**
   - 数据补齐后按矩阵逐页验证；再决定是否把 6 个交互平台迁入 React。

## 2026-12-04 M1 研究总览 React 迁移与全量接入总览

执行环境：WorkBuddy 接管；时间 2026-12-04 19:20:16 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：新增 `backend/m1_research.py`、`backend/routers/m1_research.py`；修改 `backend/main.py`。
   - 前端：新增 `src/components/M1Research.tsx`；`M2Matrix.tsx` 升级为全量 31 门户接入总览；
     扩展 `src/types.ts`、`src/App.tsx`（新增「M1 研究」tab、矩阵改名「接入总览」）。
   - 测试：新增 `tests/test_backend_m1_research.py`；更新 `AGENTS.md`。
2. **已实现的功能**
   - REST：`/api/m1/research/{status,catalog,artifacts/{snapshot}/{key}/{name}}`。
   - React「M1 研究」页：五个报告卡片、保存标量表、图表、文档与原始文件下载。
   - 「接入总览」：31 个门户（M1 17 / M2 14）的接入方式与运行状态，10 个 React 页面。
3. **执行的命令与真实结果**
   - 研究总览状态实测 available=false（source/report verification failed），catalog 返回 409。
   - 测试：M1 研究 + M2 全套 + 生产托管 + 门户 + 启动器共 21 passed；前端 build 通过；
     Ruff 通过；mypy 401 文件无问题。
4. **对科学计算的影响**
   - 无。复用旧只读 `ResearchOverview` 快照，未拟合、重算或生成科学调用。
5. **已知问题与未运行项**
   - 当前机器缺 5 个 M1 研究总览报告，页面 blocked；未做真实数据实跑。
   - 其余 M1 门户尚未逐页 React 化。
6. **下一步建议**
   - 继续迁移 M1 曝光/预测/场景页；数据补齐后验证 M1 研究总览全链路。

## 2026-12-04 M1 曝光浏览器 React 迁移

执行环境：WorkBuddy 接管；时间 2026-12-04 21:39:27 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：新增 `backend/m1_exposure.py`、`backend/routers/m1_exposure.py`；修改 `backend/main.py`。
   - 前端：新增 `src/components/{Exposure,TraceChart}.tsx`、扩展 `src/types.ts` 与 `src/App.tsx`。
   - 测试：新增 `tests/test_backend_m1_exposure.py`；更新 `AGENTS.md`。
2. **已实现的功能**
   - REST：`/api/m1/exposure/{status,catalog,views/{key},downloads/{key}/{name}}`。
   - React「M1 曝光」页：任务表选择、原生像素多轨迹图（支持空值断线）、错误与下载。
   - 缺 exposure bundle manifest 时明确 blocked，catalog/views 返回 409。
3. **执行的命令与真实结果**
   - 状态端点实测 available=false，缺失 `m1_exposure_jobs_20261007_v0.1.0/exposure-jobs.manifest.json`。
   - 测试：曝光 + M1 研究 + M2 全套 + 生产托管 + 门户 + 启动器共 22 passed；
     前端 build 通过；Ruff 通过；mypy 401 文件无问题。
4. **对科学计算的影响**
   - 无。复用旧只读 `ExposureBrowser`，未自动执行、未重算。
5. **已知问题与未运行项**
   - 当前机器缺曝光 bundle，未做真实曝光数据实跑。
   - 其余 M1 门户尚未逐页 React 化。
6. **下一步建议**
   - 继续迁移 M1 冻结预测/场景浏览器页。

## 2026-12-04 M1 冻结预测浏览器 React 迁移

执行环境：WorkBuddy 接管；时间 2026-12-04 22:14:45 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：新增 `backend/m1_prediction.py`、`backend/routers/m1_prediction.py`；修改 `backend/main.py`。
   - 前端：新增 `src/components/Prediction.tsx`、扩展 `src/types.ts` 与 `src/App.tsx`；
     `M2Matrix` 增加预测页 React 标记。
   - 测试：新增 `tests/test_backend_m1_prediction.py`；更新 `AGENTS.md`。
2. **已实现的功能**
   - REST：`/api/m1/prediction/{status,catalog,views/{index}/{model},spectra/{index}}`。
   - React「M1 预测」页：模型选择、观测表、原生光谱轨迹、已保存预测参数。
   - 缺冻结训练目录时明确 blocked，catalog/views 返回 409；不提供单行推理。
3. **执行的命令与真实结果**
   - 状态端点实测 available=false，缺失 `m1_intake_ridge_20261005_v0.1.0/feature-comparison.manifest.json`。
   - 测试：预测 + 曝光 + M1 研究 + M2 全套 + 生产托管 + 门户 + 启动器共 23 passed；
     前端 build 通过；Ruff 通过；mypy 401 文件无问题。
4. **对科学计算的影响**
   - 无。复用旧只读 `PredictionBrowser`，未训练、未重算、未推理。
5. **已知问题与未运行项**
   - 当前机器缺冻结训练目录，未做真实预测数据实跑。
   - 其余 M1 门户尚未逐页 React 化。
6. **下一步建议**
   - 继续迁移 M1 场景浏览器/恢复结果页。

## 2026-12-04 M1 恢复结果迁移与全栈阶段完成

执行环境：WorkBuddy 接管；时间 2026-12-04 22:25:21 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 后端：新增 `backend/m1_recovery.py`、`backend/routers/m1_recovery.py`；修改 `backend/main.py`。
   - 前端：新增 `src/components/M1Recovery.tsx`、扩展 `src/types.ts` 与 `src/App.tsx`；
     `M2Matrix` 增加恢复页 React 标记。
   - 测试：新增 `tests/test_backend_m1_recovery.py`；更新 `AGENTS.md`。
2. **已实现的功能**
   - REST：`/api/m1/recovery/{status,catalog,views/{key},download/{name}}`。
   - React「M1 恢复」页：观测选择、双模型拟合曲线、可用像素、下载。
   - 阶段完成：13 个 React 页面（M1 5 + M2 8）；其余门户统一启动/iframe。
3. **执行的命令与真实结果**
   - 恢复状态端点实测 available=false，缺失 `m1_planned_exposure_atlas_20261007_v0.1.0/planned-atlas.manifest.json`。
   - 测试：`tests/test_backend_*.py` 共 21 passed；此前定向 24 passed；前端 build 通过；
     Ruff 通过；mypy 401 文件无问题。
4. **对科学计算的影响**
   - 无。复用旧只读 `ResultsBrowser`，未拟合、未重算、未伪造。
5. **已知问题与未运行项**
   - 本机缺全部本地科研产物，13 个 React 页面均按数据边界 blocked；未做真实数据实跑。
   - 场景浏览器等其余门户尚未 React 化。
6. **下一步建议**
   - 数据补齐后按接入总览逐页验证；再按需迁移剩余 M1 交互门户。

## 2026-12-04 质量与可运维性收口

执行环境：WorkBuddy 接管；时间 2026-12-04 22:46:08 +08:00。分支 `feat/software-closure`。

1. **实际修改的文件**
   - 前端：`src/App.tsx`（两级分组导航：合成与分析 / M1 / M2 / 接入与运维）。
   - 质量：`pyproject.toml`（backend mypy override、`arspec-verify`）、`backend/*`（类型收口）、
     `.github/workflows/ci.yml`（mypy src backend、后端专项测试、frontend lint/build）、
     `tests/test_engineering_configuration.py`。
   - 新增：`src/arspectwin/verify.py`、`Verify-ArSpecTwin-Fullstack.cmd/.ps1`。
2. **已实现的功能**
   - 导航不再 15 个标签平铺，改为分组 + 子标签，窄屏可换行。
   - `mypy src backend` 通过；backend 仅对懒封装关闭 `warn_return_any`。
   - CI 新增 frontend job（npm ci/lint/build）与后端专项测试步骤。
   - 一键验证：`arspec-verify` 或 `.cmd`（避开 PowerShell 执行策略）。
3. **执行的命令与真实结果**
   - `python -m arspectwin.verify`：ruff、mypy src backend、后端测试、前端 lint/build 全部通过。
   - `pytest tests/test_engineering_configuration.py tests/test_backend_*.py`：25 passed。
4. **对科学计算的影响**
   - 无。仅工程结构、类型与 CI/导航改动。
5. **已知问题与未运行项**
   - 前端 lint 有 15 条 React Compiler 建议性 warning，0 error。
   - 未跑全库 3000+ 测试；未做真实科研数据实跑。
6. **下一步建议**
   - 数据补齐后逐页验证；再决定剩余交互门户迁移或部署加固。

## 2026-12-04 全栈改动全量回归（CI 等价）

执行环境：WorkBuddy 接管；时间 2026-12-04 23:49:09 +08:00。分支 `feat/software-closure`，HEAD `200b457`，工作树干净。

1. **实际修改的文件**
   - 本次只做验证，未改动代码；仅追加本记录。
2. **已实现的功能**
   - 无新增功能；确认全栈阶段（FastAPI 后端、React 前端、31 门户接入、生产托管）未对计算库与身份体系造成回归。
3. **执行的命令与真实结果**
   - `pytest -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv"`：
     **3243 passed / 37 skipped / 334 deselected / 0 failed**，1402.01s（23m22s）。
   - 对比基线：`491834e` 时为 3211→3219 passed；本次 +24，来自新增 12 个 `test_backend_*.py`（21 项）及启动器/托管相关用例。
   - `ruff check .`：All checks passed。
   - `mypy src backend`：432 个源文件无问题。
   - 前端 `npm run lint`：0 error / 15 warning（React Compiler 建议）；`npm run build`：成功（dist 301.64 kB JS，gzip 83.75 kB）。
4. **对科学计算的影响**
   - 无。全量测试覆盖含 hash/身份、τ 绑定、采集契约与 portable 恢复，均通过。
5. **已知问题与未运行项**
   - 37 skipped 全部为本地科研产物（M1 源绑定数据、模型、报告）未分发导致，属数据边界。
   - 13 个 React 页面仍未做真实数据实跑。
6. **下一步建议**
   - 补齐本地科研产物后逐页实测；再执行第二轮 Qoder 复审确认 F01–F04 闭合。

## 2026-12-05 第二轮复审（`4888d92`）修复 R01–R04

执行环境：WorkBuddy 接管；时间 2026-12-05 16:27:00 +08:00。分支 `feat/software-closure`。

复审结论：**不通过，Critical 0 / Required 4 / Minor 11**；任务 A（F01–F04）全部已闭合。
报告：`C:\Users\15418\WorkBuddy\Arspectwin\outputs\qoder_review_recheck2_20261205.md`。

1. **实际修改的文件**
   - `backend/runs.py`、`backend/routers/run.py`：`run_id` 格式约束 + `runs/` 包含断言（R01）。
   - `src/arspectwin/datasets/m1_analysis_queue_browser.py`、`learn/m1_prediction_browser.py`、
     `infer/m1_observation_workbench.py`：CSP 补 loopback（R02）。
   - `frontend/src/components/SyntheticRun.tsx`：取消前端二次聚合，改显示 trigger 切片（R03）。
   - `pyproject.toml` + 10 个 `backend/*.py`：恢复 `warn_return_any`，32 处逐点 `cast`（R04）。
   - `tests/conftest.py` + `pyproject.toml`：basetemp 按进程 PID 隔离（M02）。
   - `tests/test_backend_portals.py`、`tests/test_backend_run_paths.py`、两处门户 CSP 断言、
     `AGENTS.md`（blocked 语义与 R01–R04 硬约束）。
2. **已实现的功能**
   - 越权路径被双重拒绝：HTTP 层 422、服务层 `run_id_invalid`；合法 id 仍可验证/备份/恢复。
   - 31 门户中 10 个可嵌入门户的 CSP 全部允许 loopback；CSP 测试改为从目录动态发现。
   - 前端不再生成后端未绑定的聚合量；扫描形状改读产物实际维度。
3. **执行的命令与真实结果**
   - `pytest tests/test_backend_*.py tests/test_engineering_configuration.py`：43 passed。
   - `pytest tests/test_backend_run_paths.py`：18 passed。
   - `pytest tests/test_m1_analysis_queue_browser.py tests/test_m1_observation_workbench.py
     tests/test_m1_prediction_browser.py`：38 passed。
   - 两个 pytest 进程并发：8 passed + 63 passed（basetemp 隔离生效）。
   - `ruff check .` 通过；`mypy src backend` 432 文件无问题；前端 build/lint 通过。
4. **对科学计算的影响**
   - 无。仅访问控制、CSP、前端呈现与类型收口；计算库、哈希/身份体系未改。
5. **已知问题与未运行项**
   - M01（后端测试以 monkeypatch 伪造失败）、M06–M11 未处理；M03 socket 偶发属环境问题。
   - 13 个 React 页面仍未做真实数据实跑。
6. **下一步建议**
   - 等修复后全量回归通过 → 推送 → 用新 SHA 做第三轮复审（仅核 R01–R04 与误伤）。

## 2026-12-05 第三轮复审（`32bbc0b`）残留修复：R02-残留 + N01/N02

执行环境：WorkBuddy 接管；时间 2026-12-05 22:15:33 +08:00。分支 `feat/software-closure`。

第三轮结论：**不通过，Critical 0 / Required 1 / Minor 3**；R01、R03、R04 已闭合，R02 部分闭合。
报告：`C:\Users\15418\WorkBuddy\Arspectwin\outputs\qoder_review_recheck3_20261205.md`。

1. **实际修改的文件**
   - `src/arspectwin/datasets/m1_analysis_browser.py`、`m1_recovery_browser.py`：`_send` 改为
     `browser.CSP.replace("frame-ancestors 'none'", "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*")`，
     与 `analysis_queue_browser.py` 同写法；共享常量 `m1_browser.CSP` 不动（避免连带影响非门户消费者）。
   - `tests/test_backend_portals.py`：派生判据从"文件含 `frame-ancestors` 字面量"改为"文件含
     `Content-Security-Policy` 发射点"，并要求 ≥12 个发射模块 + 两个共享常量门户作为回归锚点。
   - `tests/test_backend_run_paths.py`：新增"非法 id 不落盘"与"目录联接（junction）逃逸被拒"两项（N02）。
2. **已实现的功能**
   - 12/12 个 CSP 发射门户均放行 loopback；`analysis_browser`、`native_recovery` 的工作台 iframe
     不再必然空白。
   - CSP 测试不再结构性失明：经共享常量发射的门户也会被断言，且计数下限防止静默跳过。
3. **执行的命令与真实结果**
   - 发射清单核对：12 个 emitter，全部 `loopback=True`（含两个新增）。
   - `pytest tests/test_backend_portals.py tests/test_backend_run_paths.py`：26 passed（无 skip，
     junction 用例实际执行）。
   - `ruff check .` 通过；`mypy src backend` 432 文件无问题；`git diff --check` 通过。
   - 全量回归：见提交前实测记录。
4. **对科学计算的影响**
   - 无。仅 CSP 头与测试；计算库、哈希体系未改。
5. **已知问题与未运行项**
   - N03（13 个页面端点无 `response_model`）按 Minor 保留；M01、M06–M11、O1–O9 未处理。
6. **下一步建议**
   - 全量通过后推送，用新 SHA 做第四轮复审（只核 R02 全覆盖与测试敏感度）。

## 2026-12-06 剩余 Minor 收口（M01/M06–M11、N03）

执行环境：WorkBuddy 接管；时间 2026-12-06 07:53:17 +08:00。分支 `main`。

1. **实际修改的文件**
   - `backend/portal_manager.py`：新增 `_reject_flag_like`、`_port_open`；`_argv` 拒绝 `-` 开头与负整数；
     `launch` 只接受"端口可连接 + 进程存活"的 URL。
   - `backend/runs.py`：新增 `display_path`（仓库相对路径）。
   - `backend/m1_{demo_hub,exposure,prediction,recovery,research}.py`、`backend/m2_retrieval.py`：
     `/status` 改用 `display_path`；缺配置的错误信息附带配置相对路径。
   - `backend/main.py`：`assets` 缺失时走 503；`favicon.svg` 缺失不注册路由；OpenAPI 版本读包版本。
   - `backend/routers/*`：33 个 `dict[str, object]` 端点补 `response_model`（N03）。
   - `src/arspectwin/web.py`：有 lockfile 时 `npm ci`。
   - `frontend/src/components/SpectrumChart.tsx`：`null` 断线 + 有限值过滤（M11）。
   - 测试：新增 `tests/test_backend_hardening.py`（12 项）；`tests/test_backend_portals.py` 增
     "打印 URL 但端口未监听"用例并注入 `_port_open`。
2. **已实现的功能**
   - 门户参数无法被注入为额外 flag；URL 就绪判定不再误判。
   - 半成品前端构建返回 503；状态载荷不含绝对路径；页面端点进入 OpenAPI schema。
3. **执行的命令与真实结果**
   - `pytest tests/test_backend_*.py tests/test_engineering_configuration.py tests/test_web_launcher.py`：61 passed。
   - `ruff check` 通过；`mypy src backend` 432 文件无问题；前端 build 成功、lint 0 error。
   - 全量回归：见提交前实测记录。
4. **对科学计算的影响**
   - 无。仅启动控制、路径呈现、响应模型与前端绘图；计算库与哈希体系未改。
5. **已知问题与未运行项**
   - M03（socket 偶发）未改代码，属整库高负载下的传输层偶发。
   - O1–O9 观察项仍未处理（其中 O6 已在前轮修掉）。
6. **下一步建议**
   - 推送后由 CI 复核；后续如需，可做一次仅核 Minor 的轻量复审。


## 2026-12-06 阶段 A：M1 公开原子库与可配置仪器正演模拟器

执行环境：Antigravity 本机；时间 2026-12-06 15:50:00 +08:00。分支 `feat/m1-public-db-simulator`。

1. **实际修改的文件**
   - 后端：新增 `backend/m1_simulator.py`、`backend/routers/m1_simulator.py`；修改 `backend/main.py` 挂载路由。
   - 前端：新增 `frontend/src/components/M1Simulator.tsx`；更新 `frontend/src/types.ts`、`frontend/src/App.tsx`（在「合成与分析」组首位接入「M1 公开库模拟」）。
   - 测试：新增 `tests/test_backend_m1_simulator.py`（4 项用例，含 3 项 CI 无本地数据可跑用例与 1 项 `@pytest.mark.local_processed_data` 本机 NIST 快照端到端用例）。
   - 未修改 `src/arspectwin/` 物理公式、容差、哈希契约或 `experiment/` 真实实验数据接口。
2. **已实现的功能**
   - REST：`GET /api/m1/simulator/{status,catalog}`、`POST /api/m1/simulator/run`、`POST /api/m1/simulator/runs/{run_id}/validate`、`GET /api/m1/simulator/runs/{run_id}/artifacts/{name}`，全部声明严格 Pydantic `response_model`。
   - 自动发现 `configs/instruments/*.yaml` 中 `simulation_assumption_only=true` 且介质匹配的阵列仪器预设（默认 `generic_silicon_oes_v1`），支持界面覆盖全部仪器参数并在 `runs/m1-sim/<run_id>/` 留存版本化 `instrument-config.yaml` 与 `preview-config.yaml`。
   - 薄复用 `build_m1_simulation_preview`、`write_m1_simulation_preview` 与 `validate_m1_simulation_preview_artifact`，返回权威逐线辐亮度、上能级布居、本征谱切片、探测器像素阶梯谱、网格收敛与通量审计、SHA-256 哈希及产物下载；前端不重算科学量。
   - 缺本地公开原子快照时 `/status` 返回 200（`available=false` + 相对路径 `missing` 清单，无绝对主机路径），`/catalog` 与 `/run` 返回 409；显式标注 `simulation_assumption_only=true` 与 `EXP-AR-v1.0.0` 实验接口保留隔离。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe -m arspectwin.verify`：退出码 0（`ruff check .` 通过、`mypy src backend` 434 文件 0 问题、`tests/test_backend_*.py` 58 passed、`npm run lint` 0 error / 15 warnings 无新增、`npm run build` 成功，dist JS 324.26 kB）。
   - 定向回归（`test_engineering_configuration` / `test_web_launcher` / `test_unified_run` / `test_forward_pipeline` / `test_spectral_contract_v2` / `test_scan_acquisition`）：`109 passed in 5.92s`。
   - CI 过滤验证（`tests/test_backend_m1_simulator.py -m "not local_processed_data"`）：`3 passed, 1 deselected in 2.69s`。
   - `git diff --check`：退出码 0。
   - PowerShell here-string 经 .venv/Scripts/python.exe -B -X utf8 - 执行只读审计：退出码 0，写出 65,282 字节、54 行 JSON，12 个来源绑定；报告 SHA-256 为 sha256:4f65f53370a1e49798d54c5849a1b4a7b8d84c7dba8dc1420cebecc5eab8095c。git check-ignore -v 确认为 .gitignore:33:/reports/。
4. **对科学计算的影响**
   - 无物理模型、单位、容差或哈希体系变化；所有计算均委托既有 `build_m1_simulation_preview`，并继续强制 `simulation_assumption_only=true` 与 `T_exc ≠ T_e` 声明；真实实验接口 `EXP-AR-v1.0.0` 未被触动。
5. **已知问题与未运行项**
   - 尚未跑 15–25 分钟 CI 等价全量 pytest（推送前需补跑）；未启动实时浏览器做页面视觉交互验收。
   - 当前仅接入通用阵列光谱仪模板与 M1（NIST 玻尔兹曼模型）；M2（LXCat 碰撞–辐射模型）与用户真实仪器 YAML 尚未接入。
   - 既有 13 个历史报告只读页的 `status.message` 仍透传底层异常中的绝对路径（未在本提交范围内改动）。
6. **下一步建议**
   - 启动 `arspec-web` 实看「M1 公开库模拟」页面渲染与交互；或录入您的真实仪器参数生成独立 `configs/instruments/<instrument>.yaml`。
   - 推进阶段 B：基于本机已有的 LXCat Puech + NGFSRDW 公开截面接入 M2 约化 CR 模拟器。
   - 推送本分支前跑一次 CI 等价全量测试。


## 2026-12-06 阶段 B：M2 约化 CR（NIST + LXCat）与可配置仪器正演模拟器

执行环境：Antigravity 本机；时间 2026-12-06 16:18:00 +08:00。分支 `feat/m1-public-db-simulator`。

1. **实际修改的文件**
   - 后端：提取 `backend/m1_simulator.py` 的仪器预设发现与覆盖函数供共用；新增 `backend/m2_simulator.py`、`backend/routers/m2_simulator.py`；修改 `backend/main.py` 挂载路由。
   - 前端：新增 `frontend/src/components/M2Simulator.tsx`；更新 `frontend/src/types.ts`、`frontend/src/App.tsx`（在「合成与分析」组新增「M2 CR 公开库模拟」）。
   - 测试：新增 `tests/test_backend_m2_simulator.py`（5 项用例：3 项 CI 无本地数据可跑用例 + 2 项 `@pytest.mark.local_reports`/`@pytest.mark.local_raw_data` 本机 `zero_onset`/`clipped_table` 双策略端到端用例）。
   - 未修改 `src/arspectwin/` 物理公式、容差、哈希契约或 `experiment/` 真实实验数据接口。
2. **已实现的功能**
   - REST：`GET /api/m2/simulator/{status,catalog}`、`POST /api/m2/simulator/run`、`POST /api/m2/simulator/runs/{run_id}/validate`、`GET /api/m2/simulator/runs/{run_id}/artifacts/{name}`，全部声明严格 Pydantic `response_model`。
   - 对接本机公开数据库：`reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml`（29 条 4p→4s 光学线）、`data/raw/nist_asd_ArI_nist_export_20260911.txt`（2 条 VUV 共振线）、`data/raw/lxcat_puech_ar_complete_20260911.txt`（14 基态激发）、`data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml`（34 逐级）与 `ar_i_4s_mixing_stage158_v0.2.0.yaml`（6 混合），加载前逐文件校验 SHA-256。
   - 委托核心库 `maxwellian_reference` + `average_excitation_rate` + `average_excited_rate` + `assemble_temperature_node`（15 态 139 过程）+ `solve_population` + `atomic_cr_spectrum` + `simulate_general_spectrometer`，支持任意 $T_e \in [0.3, 15.0]\,\text{eV}$、$n_e$、$n_\mathrm{Ar}$、光程 $L$、$\beta_{1s4}$/$\beta_{1s2}$、`zero_onset`/`clipped_table` 与可配置仪器参数；未改写冻结 `select_rate_records`，不伪造 `origin="saved_fine"`。
   - 每次运行落盘 `runs/m2-sim/<run_id>/` 并独立校验 manifest/NPZ/仪器配置哈希；缺文件或哈希不匹配时 `/status` 返回 200（`available=false` + 相对路径 `missing`），`/catalog` 与 `/run` 返回 409。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe -m arspectwin.verify`：退出码 0（`ruff check .` 通过、`mypy src backend` 436 文件 0 问题、`tests/test_backend_*.py` 63 passed、`npm run lint` 0 error / 15 warnings 无新增、`npm run build` 成功，dist JS 346.45 kB）。
   - CI 过滤验证（`tests/test_backend_m2_simulator.py -m "not local_reports and not local_raw_data"`）：`3 passed, 2 deselected in 1.89s`。
   - L1 与工程配置回归（`test_l1_real_data` / `test_l1_coverage` / `test_engineering_configuration`）：`18 passed in 1.21s`。
   - `git diff --check`：退出码 0。
4. **对科学计算的影响**
   - 无物理模型、单位、容差或哈希体系变化；全部积分、矩阵装配、稳态求解与仪器卷积均调用既有核，显式标注 Maxwellian $T_e$ 假设、34/40 逐级覆盖、光学薄近似与未人审 LXCat 限制；真实实验接口 `EXP-AR-v1.0.0` 保持隔离。
5. **已知问题与未运行项**
   - 尚未跑 15–25 分钟 CI 等价全量 pytest；尚未启动实时浏览器人工检查 M1/M2 模拟页视觉渲染。
   - 阶段 C（基于仪器参数的含噪模拟反演/曝光权衡 + 真实实验数据接口 `EXP-AR-v1.0.0` 只读就绪面板）尚未实施；用户真实仪器参数配置文件待提供。
6. **下一步建议**
   - 推进阶段 C：在工作台补齐「真实实验接口就绪与接收检查（`EXP-AR-v1.0.0`）」只读面板，以及基于选定仪器参数的含噪模拟反演/曝光权衡。
   - 启动 `arspec-web` 实测 M1 + M2 CR 两个公开库模拟器页面。
   - 待您的真实仪器参数就绪后生成版本化 `configs/instruments/<instrument>.yaml`；推送前跑一次 CI 等价全量测试。


## 2026-12-06 阶段 C：M1 含噪模拟反演/Fisher 可辨识性与真实实验接口（EXP-AR-v1.0.0）只读面板

执行环境：Antigravity 本机；时间 2026-12-06 17:43:00 +08:00。分支 `feat/m1-public-db-simulator`。

1. **实际修改的文件**
   - 后端：新增 `backend/m1_recovery_sim.py`、`backend/routers/m1_recovery_sim.py`、`backend/experiment_interface.py`、`backend/routers/experiment.py`；修改 `backend/main.py` 挂载路由。
   - 前端：新增 `frontend/src/components/M1RecoverySim.tsx`、`frontend/src/components/ExperimentInterface.tsx`；更新 `frontend/src/types.ts`、`frontend/src/App.tsx`（在「合成与分析」新增「模拟反演与可辨识性」，在「接入与运维」新增「实验数据接口」）。
   - 测试：新增 `tests/test_backend_m1_recovery_sim.py`（4 项用例，含 1 项 `@pytest.mark.local_processed_data` 本机 NIST 12 线实跑）与 `tests/test_backend_experiment_interface.py`（3 项用例）。
   - 未修改 `src/arspectwin/` 物理公式、优化器、容差、哈希契约或 `experiment/` 真实实验数据接口。
2. **已实现的功能**
   - M1 含噪模拟反演与可辨识性（`GET /api/m1/recovery-sim/status`、`POST /api/m1/recovery-sim/run`）：复用 `simulate_general_spectrometer`（随机散粒/读出/ADC/饱和掩膜）、`GaussianLineInstrumentOperator`、`detector_count_fit_mask`、`detector_count_standard_deviation_counts`、`make_m1_log_expected_count_forward`、`fit_bounded_wls` 与 `fisher_diagnostics`；支持 3 参数反演或固定本征线宽 2 参数消融，返回恢复对照、Fisher 秩/条件数/$\sigma[\ln T_\mathrm{exc}]$、相关矩阵及不可用像素断线的观测/拟合曲线；非纯 Gaussian ILSF 输入直接 422 拒绝。
   - 真实实验接口只读面板（`GET /api/experiment/status`、`POST /api/experiment/inspect-intake`）：只读展示 `EXP-AR-v1.0.0` 标定采集与预处理契约、`data/calibration/` 就绪态（当前无实测文件明确标为 `awaiting_experimental_data`）、6 类 SI 表结构及人机分离门禁，并提供限定仓库内相对路径的只读 `inspect_experiment_intake` 干跑校验。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe -m arspectwin.verify`：退出码 0（`ruff check .` 通过、`mypy src backend` 440 文件 0 问题、`tests/test_backend_*.py` 70 passed、`npm run lint` 0 error / 15 warnings 无新增、`npm run build` 成功，dist JS 370.47 kB）。
   - CI 过滤验证（`test_backend_m1_recovery_sim.py` + `test_backend_experiment_interface.py -m "not local_processed_data"`）：`6 passed, 1 deselected in 2.35s`。
   - 实验似然/仪器上下文/工程配置回归（`test_experimental_likelihood` / `test_experimental_instrument_context` / `test_engineering_configuration`）：`54 passed in 3.77s`。
   - `git diff --check`：退出码 0。
4. **对科学计算的影响**
   - 无物理公式、噪声模型、优化容差或实验门禁变化；含噪反演与 Fisher 警告明确标为 `simulation_assumption_only` 仿真设计工具，不构成实测标定或实验验证；`EXP-AR-v1.0.0` 接口保持只读与隔离。
5. **已知问题与未运行项**
   - 尚未跑 15–25 分钟 CI 等价全量 pytest；尚未在实时浏览器中逐页检查阶段 A/B/C 新增的 4 个页面布局与交互。
   - 用户实际仪器参数配置文件（`configs/instruments/<instrument>.yaml`）待提供；既有 13 个历史报告页 `status.message` 仍含异常绝对路径（P2 待收口）。
6. **下一步建议**
   - 启动 `arspec-web` 实测并浏览阶段 A/B/C 全部 4 个新页面（M1 公开库模拟、M2 CR 公开库模拟、模拟反演与可辨识性、实验数据接口）。
   - 录入您的实际仪器参数生成独立 `configs/instruments/<instrument>.yaml` 并验证。
   - 若准备推送或合并分支，先执行一次 CI 等价全量 pytest。


## 2026-12-06 阶段 A–C 浏览器实跑验收与长文本溢出修正

执行环境：Antigravity 本机 + 内置浏览器（`http://127.0.0.1:8000`）；时间 2026-12-06 17:51:00 +08:00。分支 `feat/m1-public-db-simulator`。

1. **实际修改的文件**
   - 前端：`frontend/src/components/M1Simulator.tsx`、`M2Simulator.tsx`、`M1RecoverySim.tsx`（仅增补 `min-w-0`、`break-all` 与 `w-full table-fixed` 防止长标识符与相关矩阵表头横向溢出）。
   - 未改动后端、计算库、测试或配置文件。
2. **已实现的功能**
   - 启动 `arspectwin.web --port 8000 --no-browser`，在浏览器中完成 4 个新页面（M1 公开库模拟、M2 CR 公开库模拟、模拟反演与可辨识性、实验数据接口）与 1 个历史 blocked 页面（M1 Demo Hub）的端到端点击与渲染核查，结束后关闭测试服务进程。
   - 修正浏览器验收发现的两处横向文本溢出（长审查状态名 `provisional_machine_parsed_pending_human_review` 与 Fisher 相关矩阵参数列头）。
3. **执行的命令与真实结果**
   - 浏览器端到端实跑（`http://127.0.0.1:8000`，0 条控制台错误，0 条非预期网络错误）：
     - M1 公开库模拟：`POST /api/m1/simulator/run` 200（`validated`、`converged`、90001 源网格点、峰值 `9174.0 / 65535`、0 饱和、总辐亮度 `4.410e-3`、12 线 + 10 上能级表、2 张 SVG 图、5 个产物下载链接），重验 `/validate` 200 通过。
     - M2 CR 公开库模拟：`POST /api/m2/simulator/run` 200（139 过程、rank 15、相对残差 `3.35e-24`、峰值 `65535.0 / 65535` 含 20 饱和像素、15 态布居 + 29 线表、`1148.8109 nm` 标为波段外、2 张 SVG 图、4 个产物下载链接），重验 `/validate` 200 通过。
     - 模拟反演与可辨识性：`POST /api/m1/recovery-sim/run` 200（`fitted`、20 次评估、rank 3/3、`σ[ln T_exc]=0.0530`、3 参数对照表与 3×3 相关矩阵、观测 vs 拟合 SVG 图）。
     - 实验数据接口：`GET /api/experiment/status` 200（`EXP-AR-v1.0.0`、`awaiting_experimental_data`、0 个标定文件、6 类 SI 表与 4 条门禁）；干跑缺清单返回预期 409 且页面正常提示。
     - 历史页 M1 Demo Hub：`GET /api/m1/demo/status` 200，blocked 面板布局正常。
   - 修正溢出后 `.venv\Scripts\python.exe -m arspectwin.verify`：退出码 0（`ruff` 通过、`mypy src backend` 440 文件 0 问题、`tests/test_backend_*.py` 70 passed、`npm run lint` 0 error / 15 warnings、`npm run build` 成功）。
4. **对科学计算的影响**
   - 无。仅前端卡片与表格换行样式调整。
5. **已知问题与未运行项**
   - 修正后的两处 CSS 换行已通过重新构建与静态校验，未二次重启浏览器重拍截图。
   - 推送本分支前仍需执行一次 15–25 分钟的 CI 等价全量 pytest。
6. **下一步建议**
   - 录入您的实际仪器参数表生成版本化 `configs/instruments/<instrument>.yaml`。
   - 若准备推送或合并 `feat/m1-public-db-simulator`，先跑一次 CI 等价全量 pytest。


## 2026-12-06 P2 可观测性收口与 CI 等价全量测试回归

执行环境：Antigravity 本机（Windows 11 / Python 3.13 `.venv`）；时间 2026-12-06 18:26:00 +08:00。分支 `feat/m1-public-db-simulator`（P2 代码提交 `0ac5214`）。

1. **实际修改的文件**
   - 后端：`backend/runs.py`（新增 `sanitize_paths`、`format_service_error`，并将 `backup_runs` / `restore_runs` 返回的 `backup_file` / `target_dir` 统一转为仓库内 POSIX 相对路径）；同步更新覆盖 13 个历史只读 `/status` 端点的 10 个服务模块（`backend/m1_{demo_hub,research,exposure,prediction,recovery}.py`、`backend/m2_{retrieval,mechanism,mixing,nodes,saved}.py`）。
   - 文档：新增 `docs/backend_error_codes.zh.md`（统一 HTTP 200/400/404/409/422/503 错误码表、`/status` 契约、`reason_code` 枚举及 O1 D6 自洽信任边界说明），并在 `docs/README.md` 登记。
   - 测试：`tests/test_backend_hardening.py` 新增 2 项回归用例（校验全部 13 个历史 `/status` 端点无宿主机绝对路径泄露且提供 `missing` 清单；校验 `/api/runs/backup` 与 `/api/runs/restore` 仅返回仓库内相对路径）。
   - 本记录：`tasks/todo.md`。
   - 未修改 `src/arspectwin/` 计算内核、物理模型、容差、哈希契约或 `experiment/` 真实实验数据接口。
2. **已实现的功能**
   - 全部 13 个历史只读页 `/status` 端点在缺本地报告进入 blocked 态时，不再向前端透传宿主机绝对路径（`C:\...` 等），统一改为脱敏后的摘要与结构化 `missing` 仓库内相对路径清单。
   - `/api/runs/backup` 与 `/api/runs/restore` 返回路径改为仓库内相对 POSIX 路径，消除宿主机绝对路径泄露。
   - 补齐后端统一错误码与诊断字段契约文档 `docs/backend_error_codes.zh.md`。
3. **执行的命令与真实结果**
   - 工程门禁 `.venv\Scripts\python.exe -m arspectwin.verify`（针对 `0ac5214`）：退出码 0（`ruff check .` 通过；`mypy src backend` 440 个源文件 0 问题；`pytest tests/test_backend_*.py` `72 passed, 1 warning in 10.56s`，含新增 2 项 P2 用例及本机数据模拟用例；`npm run lint` 0 error / 15 warnings across 28 files；`npm run build` 成功，dist JS `370.61 kB` / gzip `93.91 kB`）。
   - CI 等价全量 pytest（首跑，终端继承了宿主机 `HTTP_PROXY=http://127.0.0.1:53259` 且未设 `NO_PROXY`）：`pytest -q -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv"` → `61 failed, 3229 passed, 37 skipped, 338 deselected, 6 warnings in 1331.47s (0:22:11)`。61 项失败全部集中在 22 个访问 `http://127.0.0.1:<port>` 的 `urllib` 本地回环 HTTP 测试（被宿主机代理返回 `HTTP 400 Bad Request`），其余 3229 项全部通过。
   - 清空代理环境变量（`HTTP_PROXY=""`、`HTTPS_PROXY=""`、`NO_PROXY="127.0.0.1,localhost"`）后重跑全部 22 个受影响的回环 HTTP 测试文件（`test_configured_{integration,web}.py`、`test_m1_{demo_hub,exposure_browser,factorial_overview,native_job_browser,native_status_runtime,platform,prediction_browser,recovery_platform,recovery_results_browser,research_overview,scenario_browser,session_archive}.py`、`test_m2_{node_comparison,parallel_runtime,pixel_residuals,platform,retrieval_history,retrieval_runtime,saved_comparison,saved_inversion}.py`）：`263 passed in 102.87s (0:01:42)`，原 61 项失败全部通过（0 failed，未复现 `WinError 10053`）。
   - `git diff --check`：退出码 0。
4. **对科学计算的影响**
   - 无。仅收敛后端 `/status` 与备份恢复响应的路径脱敏、结构化缺失清单与错误码文档；物理计算、数值容差、哈希校验及 `EXP-AR-v1.0.0` 真实实验接口未变动。
5. **已知问题与未运行项**
   - CI 等价全量 3327 条选中测试在本机分两步完成（首跑 3229 条非回环用例通过 + 清空 `HTTP_PROXY` 后 22 个回环测试文件 263/263 全通过），尚未在无代理环境下一次性重跑整套 22 分钟单次全绿，也未在 Linux / GitHub Actions runner 实测。
   - 37 条 `skipped` 为未分发 source-bound 本地数据集/模型或非提权 Windows 无法建符号链接；338 条 `deselected` 为 marker 过滤的本地数据 / `requires_pwsh` / `requires_prepared_venv` 用例。
   - 尚未录入用户真实仪器参数生成独立 `configs/instruments/<instrument>.yaml`；尚未将分支 `feat/m1-public-db-simulator` 推送远端或合并至 `main`。
6. **下一步建议**
   - 由用户确认是否合并/推送 `feat/m1-public-db-simulator`（当前 6 个本地提交，未推送）或在 Linux CI 跑一次完整工作流。
   - 录入您的真实仪器参数表（波段、像素数、色散、ILSF、读出噪声、满井、量子效率与响应曲线）生成版本化 `configs/instruments/<instrument>.yaml`，用于 M1/M2 正演与模拟反演。
   - 待后续真实 Ar 实验光谱与标定文件就绪后，按 `EXP-AR-v1.0.0` 放入 `data/calibration/` 并通过「实验数据接口」面板校验接入。


## 2026-12-06 GitHub 仓库规范整理与推送合并准备

执行环境：Antigravity 本机（Windows 11 / Python 3.13 `.venv`）；时间 2026-12-06 18:57:00 +08:00。分支 `feat/m1-public-db-simulator`。

1. **实际修改的文件**
   - 文档与治理入口：`README.md`、`CHANGELOG.md`、`TASKS.md`、`AGENTS.md`、`docs/project_status.zh.md`、`docs/project_status.en.md`、`tasks/todo.md`。
   - 未修改 `.gitattributes`、`.gitignore`、`.github/workflows/ci.yml`、`src/arspectwin/`、`backend/`、`frontend/`、`configs/` 或 `experiment/` 真实实验数据接口。
2. **已实现的功能**
   - 按仓库规范对齐 GitHub 门面文档与治理记录：`README.md` 更新 18 组后端路由、4 个新工作台页面（公开库 M1/M2 模拟、含噪模拟反演/Fisher、`EXP-AR-v1.0.0` 实验接口只读面板）及错误码索引链接；`CHANGELOG.md` 的 `[Unreleased]` 补齐本批 Added/Fixed；`docs/project_status.{zh,en}.md` 中英成对追加 2026-12-06 状态；`TASKS.md` 追加 B18/B19；`AGENTS.md` §12 补充公开库模拟与 P2 可观测性约束；明确保持真实仪器配置与实测数据暂不接入、保留 `EXP-AR-v1.0.0` 接口。
   - 保持全部既有行尾策略不漂移（`README.md` 与 `docs/project_status.{zh,en}.md` 维持纯 CRLF，其余 4 份维持纯 LF）。
3. **执行的命令与真实结果**
   - 行尾字节与 Markdown 相对链接核查：6 份修改文件 CRLF/LF 零混杂；`docs/README.md` 0 缺链；`README.md` 与 `docs/project_status.{zh,en}.md` 仅余已文档化的本地 `reports/` 历史产物链接，无新增死链。
   - `git -c core.whitespace=cr-at-eol diff --check`：退出码 0。
   - `.venv\Scripts\python.exe -m arspectwin.verify`：退出码 0（`ruff check .` 通过、`mypy src backend` 440 文件 0 问题、`pytest tests/test_backend_*.py` `72 passed, 1 warning in 7.64s`、`npm run lint` 0 error / 15 warnings、`npm run build` 成功）。
   - `.venv\Scripts\python.exe -m pytest tests/test_engineering_configuration.py -q`：`4 passed in 0.39s`。
4. **对科学计算的影响**
   - 无。仅整理文档与仓库入口说明；物理公式、数值算法、容差、哈希契约及 `EXP-AR-v1.0.0` 真实实验接口未变动。
5. **已知问题与未运行项**
   - 即将按用户指令推送 `feat/m1-public-db-simulator`、创建 PR 并合并至 `main`（本批未另开独立第二智能体只读审查会话，PR 正文如实标注）。
   - Linux GitHub Actions CI 将在 PR 与 `main` 推送后自动执行，合并瞬间尚未等待其 15–20 分钟远端跑完。
6. **下一步建议**
   - 关注 GitHub Actions 对本次 `main` 推送的 Linux CI 结果（`quality` 3.12/3.13 + `frontend`）。
   - 后续按需录入真实光谱仪参数至 `configs/instruments/<instrument>.yaml`，并在实测与标定文件就绪后通过既有 `EXP-AR-v1.0.0` 接口接入。


## 2026-12-06 层次 1：Ar I 宽波段全光谱模拟器（200–1100 nm，332 线）

执行环境：Antigravity 本机（Windows 11 / Python 3.13 `.venv` + 内置浏览器）；时间 2026-12-06 20:14:00 +08:00。分支 `feat/broadband-ar-i-spectrum`（基于 `main` `d3f4392`）。

1. **实际修改的文件**
   - 后端：新增 `backend/broadband_ar_i.py`、`backend/routers/broadband_ar_i.py`；修改 `backend/main.py` 挂载 `/api/broadband/ar-i` 路由。
   - 前端：新增 `frontend/src/components/BroadbandArISimulator.tsx`；更新 `frontend/src/types.ts`、`frontend/src/App.tsx`（在「合成与分析」组首位新增「Ar I 全光谱模拟」标签页）。
   - 测试：新增 `tests/test_backend_broadband_ar_i.py`（5 项用例：4 项 CI 无本地数据可跑合成 NIST TSV 用例 + 1 项 `@pytest.mark.local_raw_data` 本机 332 线全波段与蓝紫子波段实跑用例）。
   - 文档：更新 `docs/PHYSICS_MODELS.md`（按 `AGENTS.md` §3 补充热多普勒展宽公式与基态参考截断配分函数的来源、单位与适用条件）、`docs/backend_error_codes.zh.md`（登记 `/api/broadband/ar-i/*` 状态码与 `/status` 契约）及 `tasks/todo.md`。
   - 未修改 `src/arspectwin/` 既有物理公式、容差、哈希契约、`.gitattributes` 或 `EXP-AR-v1.0.0` 真实实验数据接口。
2. **已实现的功能**
   - REST 接口：`GET /api/broadband/ar-i/{status,catalog}`、`POST /api/broadband/ar-i/run`、`POST /api/broadband/ar-i/runs/{run_id}/validate`、`GET /api/broadband/ar-i/runs/{run_id}/artifacts/{name}`，全部声明严格 Pydantic `response_model`；缺本地原始 NIST 文件或 SHA-256 不匹配时 `/status` 返回 200（`available=false` + 脱敏说明 + 仓库相对路径 `missing`），`/catalog` 与 `/run` 返回 409。
   - 对接本地 NIST ASD v5.12 原始导出 `data/raw/nist_asd_ArI_nist_export_20260911.txt`（经 `data/manifests/ar_i_4p4s_650_950_v0.1.0.yaml` SHA-256 强校验），通过既有 `snapshot_from_nist_asd_tsv(..., only_4p_to_4s=False)` 提取 200–1100 nm 全部 332 条 Ar I 跃迁谱线 / 123 个能级（134 条实测波长 + 198 条 Ritz 波长，覆盖 340.6–1095.1 nm）。
   - 支持等离子体参数输入：`boltzmann_neutral_gas`（$T_\mathrm{exc}, n_\mathrm{Ar}, L$ 经截断配分函数 $Z_\mathrm{trunc}$ 推导 $N_\mathrm{upper,tot}$ 与等效理想气体压强 $P_\mathrm{eq}$）与 `boltzmann_upper_column` 双布居模式；`doppler_gas_temperature`（$T_g$ 逐线热多普勒展宽 $\sigma_\mathrm{D}(\lambda)$ + 可选 Lorentz $\gamma_L$）与 `manual` 双展宽模式；波段快速预设（200–1100 / 340–480 / 650–950 / 900–1100 nm）、仅实测波长筛选、光子能量约定切换、可选探测器散粒+读出噪声（固定 seed 可复现）及可配置通用光谱仪模板覆盖。
   - 自适应非均匀源网格（同时解析窄多普勒核心、Lorentz 翼与 ILSF）委托既有 `atomic_m1_spectrum` 与 `simulate_general_spectrometer`；后端生成 2048 等间距显示桶峰值包络供前端 SVG 展示、后端聚合跃迁壳层族贡献表与 332 线账本，并将完整自适应数组、像素 CSV、谱线 CSV、仪器 YAML、请求 JSON 与 SHA-256 清单落盘至 `runs/broadband-ar-i/<run_id>/` 供独立 `/validate` 与下载。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe -m arspectwin.verify`（修正前端行限初始值 `30 → 20` 后重跑）：退出码 0（`ruff check .` 通过、`mypy src backend` 442 个源文件 0 问题、`pytest tests/test_backend_*.py` `77 passed, 1 warning`、`npm run lint` 0 error / 15 既有 warning on 29 files、`npm run build` 成功）。
   - CI 过滤验证（`pytest tests/test_backend_broadband_ar_i.py -m "not local_raw_data" -q`）：`4 passed, 1 deselected`。
   - 工程配置守卫测试（`pytest tests/test_engineering_configuration.py -q`）：`4 passed`。
   - 浏览器端到端实跑（`http://127.0.0.1:8000`，0 条控制台错误，0 条失败请求，0 横向溢出，测试服务已关闭）：
     - 200–1100 nm 默认工况（`run_id: 521baa9e6185`）：332 线 / 118 上能级、自适应 31612 点、网格积分相对误差 `2.21e-5`、ILSF 保留 `1.00035`、两张 SVG 图与 6 族贡献表及 6 个产物下载链接均正常渲染；点击 `/validate` 返回绿条 `validated`。
     - 340–480 nm 蓝紫区含噪工况（`run_id: ec9cf733c438`，seed `20261206`）：56 线 / 33 上能级、自适应 6297 点、峰值 `1976.0 / 65535`（0 饱和）、网格积分相对误差 `7.34e-6`。
     - 浏览器审查发现谱线账本行数下拉初始值（`30`）未落在 `20/50/100/500` 选项中导致界面显示“前 20 条”却渲染 30 行；已修正为 `20` 并重建 `frontend/dist`。
   - `git diff --check`：退出码 0。
4. **对科学计算的影响**
   - 未修改 `src/arspectwin/` 既有物理公式、容差或哈希校验；新增的热多普勒展宽与截断配分函数映射仅用于层次 1 宽波段模拟服务，并在 `docs/PHYSICS_MODELS.md`、API 响应与界面显式标注 `simulation_assumption_only`、玻尔兹曼近似、仅中性 Ar I（不含 Ar II、连续谱与自吸收 $\tau$）；真实实验接口 `EXP-AR-v1.0.0` 保持隔离。
5. **已知问题与未运行项**
   - 尚未执行 15–25 分钟 CI 等价全量 pytest，也尚未推送远端或在 Linux CI runner 验证。
   - 修正 `lineLimit`（`30 → 20`）后已重跑 `arspectwin.verify` 与重建 `frontend/dist`，未二次重启浏览器重拍截图。
   - 层次 2（Ar II 离子线、电离度/Saha 约定、压致/斯塔克展宽与连续谱）尚未开始。
6. **下一步建议**
   - 在本机启动 `.\Start-ArSpecTwin-Fullstack.ps1` 体验「Ar I 全光谱模拟」页面并核对您关注的等离子体工况与波段。
   - 若准备将 `feat/broadband-ar-i-spectrum` 推送合并至 `main`，先确认是否补跑全量 pytest 或直接开 PR 由 GitHub Actions Linux CI 全量验收。
   - 若需推进到层次 2（含 Ar II 离子线、物理展宽与连续谱），请明确目标放电工况（如 CCP/ICP/HiPIMS）与电离度/连续谱模型口径。


## 2026-12-06 16:9 项目可视化说明图集（中英文对照，F1–F6）

执行环境：Antigravity 本机（Windows 11 / Python 3.13 `.venv` + Inkscape）；时间 2026-12-06 22:49:00 +08:00。分支 `feat/project-overview-16x9-figures`（基于 `main` `6c9bf33`）。

1. **实际修改的文件**
   - 新增 `docs/assets/project_overview_16x9_20261206/`：`profile_16x9.json`、`build_figures.py`、`README.md` 及 `figures/` 下 F1–F6 中英文对照 12 组图件（共 12 个可编辑文字 SVG + 12 个 PDF + 12 个 `1920×1080` PNG）。
   - 更新 `docs/README.md`（登记 16:9 图集入口）与 `tasks/todo.md`。
   - 未修改 `src/arspectwin/`、`backend/`、`frontend/`、测试、配置、`.gitattributes` 或任何历史图件。
2. **已实现的功能**
   - 按 `docs/scientific_figure_style_20261030.zh.md`（科研图稿规范 v2）与 `profile.json` 语义排印体系建立 16:9 演示适配版 `profile_16x9.json`（`338.67 mm × 190.5 mm` / `960 pt × 540 pt`，70% 真缩小上下标、NIST 量符号斜正体、白底 + 科研蓝/科研橙虚线配色、保留可编辑文字）。
   - 完成 6 组中英文对照 16:9 永久说明图（不含日期、commit hash、阶段进度或临时页面/测试计数）：F1 项目定位与三域能力全景、F2 软件架构与模块边界、F3 物理正演多路径与仪器数字孪生、F4 含噪反演与 Fisher 可辨识性闭环、F5 可追溯性与 `EXP-AR` 实验隔离门禁、F6 多层次物理建模体系与方法论边界（`f6_modeling_hierarchy_{zh,en}`）。
   - 全部 12 张 `1920×1080` PNG 完成逐张目视核查，并同步修正版式细节与去过程化内容。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe docs\assets\project_overview_16x9_20261206\build_figures.py`：退出码 0，输出 12 SVG + 12 PDF + 12 PNG。
   - Python PNG 尺寸校验：全部 12 张 PNG 精确为 `1920×1080`。
   - `.venv\Scripts\python.exe -m arspectwin.verify`：退出码 0（`ruff check .` 通过、`mypy src backend` 442 文件 0 问题、`pytest tests/test_backend_*.py` `77 passed, 1 warning in 9.30s`、`npm run lint` 0 error / 15 既有 warnings、`npm run build` 成功）。
4. **对科学计算的影响**
   - 无。纯文档可视化资产新增，未修改任何物理模型、数值算法、容差、数据或既有历史图。
5. **已知问题与未运行项**
   - 本分支尚未提交或推送远端；未将新图直接嵌入 `README.md`（仅在 `docs/README.md` 与 `docs/assets/project_overview_16x9_20261206/README.md` 登记，待用户确认是否需嵌入首页 `README.md`）。
   - 未运行 CI 等价全量 pytest（本轮未触碰代码）。
6. **下一步建议**
   - 审阅 12 张图件；如需把其中 1–2 张（如 F1 或 F2）直接嵌入根目录 `README.md`，可随即挂入。
   - 确认无误后在分支 `feat/project-overview-16x9-figures` 提交并按需开 PR 合并至 `main`。


## 2026-12-07 README 瘦身与展示嵌入（A8）、以 F1–F6 为框架的双语说明书与仓库导航整理

执行环境：Antigravity 本机（Windows 11 / Python 3.13 `.venv`）；时间 2026-12-07 13:13:00 +08:00。分支 `docs/manual-and-repo-streamline`（基于 `main` `6a1bc44`）。

1. **实际修改的文件**
   - 新增：`docs/MANUAL.zh.md`、`docs/MANUAL.en.md`（以 F1–F6 六幅 16:9 永久图为骨架的面向人类读者完整说明书）。
   - 修改：`README.md`（完成 A8 瘦身：509 行精简至 94 行，顶部与架构节分别嵌入 F1/F2 展示图，区分人类读者与 Agent 双入口，维持原 CRLF 行尾）、`docs/progress_log.md`（无损归档原 `README.md` 中 330+ 行早期阶段进展并修正相对路径）、`docs/README.md`（升级为人/Agent 双视角总索引）、`TASKS.md`（A8 标为已完成）、`tasks/todo.md`。
   - 未移动根目录 22 个 `.ps1`/`.cmd` 脚本（审计确认其中 14 个被 `src/`、`tests/` 或 `workflows/` 硬引用），也未修改 `src/arspectwin/`、`backend/`、`frontend/`、测试或 `.gitattributes`。
2. **已实现的功能**
   - 根目录 `README.md` 直接展示 F1（系统全景）与 F2（软件架构），并提供人类/Agent 双通道入口。
   - 新增中英文成对说明书 `docs/MANUAL.{zh,en}.md`，按 F1–F6 六大主题串联系统定位、软件边界、三条物理正演链、含噪反演与 Fisher 可辨识性、防静默错误三道闸门与 `EXP-AR` 隔离区、五层建模体系，以及 5 分钟快速上手与术语速查。
   - 全量盘点根目录脚本与 `docs/` 引用，在不破坏既有测试与文档链接的前提下完成面向人与 Agent 的结构化整理。
3. **执行的命令与真实结果**
   - 相对链接与行尾字节校验：覆盖 `README.md`（94 行 CRLF / 25 链）、`docs/MANUAL.zh.md`（190 行 LF / 17 链）、`docs/MANUAL.en.md`（144 行 LF / 14 链）、`docs/README.md`（56 行 LF / 24 链）、`docs/progress_log.md`（1295 行 LF / 386 链），修正迁出段落 1 处 `./tasks/` 相对路径后 0 死链、行尾零混杂。
   - `.venv\Scripts\python.exe -m arspectwin.verify`：退出码 0（全栈 ruff / mypy strict 442 文件 / 后端 77 passed / 前端 lint & build 通过）。
4. **对科学计算的影响**
   - 无。纯文档与导航整理；物理模型、数值算法、容差、哈希契约与历史产物零改动。
5. **已知问题与未运行项**
   - 根目录保留的 18 个历史 `Start-ArSpecTwin-*.ps1` 脚本与 `docs/` 顶层 509 份历史 `m1_*`/`m2_*` 专题文档因被代码/测试/互相链接引用而未强行搬移；若后续决定做彻底路径迁移，需立专项同步更新全部引用。
   - 分支 `docs/manual-and-repo-streamline` 尚未提交、推送或合并。
6. **下一步建议**
   - 审阅新版 `README.md` 与 `docs/MANUAL.zh.md`；确认满意后提交并开 PR 合并至 `main`。


## 2026-12-07 仓库目录结构全量精简整理（根目录脚本归档 + `docs/` 分层归类）

执行环境：Antigravity 本机（Windows 11 / Python 3.13 `.venv`）；时间 2026-12-07 13:46:00 +08:00。分支 `refactor/repo-directory-structure`（基于 `main` `fcd2d90`）。

1. **实际修改的文件**
   - 根目录与脚本：将 18 个早期历史 `.ps1` 脚本迁入 `scripts/legacy/` 并新增 `scripts/legacy/README.md`，根目录仅保留 4 个主线入口（`Start-ArSpecTwin-Fullstack.ps1`、`Verify-ArSpecTwin-Fullstack.{ps1,cmd}`、`Start-ArSpecTwin.ps1`）；同步更新 `src/`、`workflows/`、`tests/` 共 16 个文件的脚本路径引用。
   - 文档目录整理：`docs/` 顶层 618 份 `.md` 精简为 23 份核心常青文档，其余 595 份按专题迁入 `docs/m1/`（287 份）、`docs/m2/`（222 份）、`docs/notes/`（86 份）；自动重写全仓库 609 份 Markdown 中 5,087 条相对链接与 10 条历史脚本链接，并同步更新 `src/`、`workflows/`、`tests/` 中 4 处 `docs/` 路径引用。
   - 入口更新：同步 `README.md`（维持 CRLF）、`docs/README.md`、`docs/launch_scripts.zh.md`、`tasks/todo.md`。
   - 未修改物理公式、数值算法、容差、`.gitattributes`、哈希绑定配置或 `workflows/`/`configs/` 模块路径。
2. **已实现的功能**
   - 根目录顶层文件从 32 个精简至 14 个；`docs/` 顶层 `.md` 从 618 份精简至 23 份，人和 Agent 均能一眼定位核心入口。
   - 全部 18 个历史脚本在 `scripts/legacy/` 中通过 `$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path` 保持原工作目录语义。
3. **执行的命令与真实结果**
   - PowerShell AST 语法校验：18 个迁移脚本 `syntax_errors=0`。
   - 全量链接与行尾审计：688 份 Markdown 迁移前后断链数持平且后续修复 10 条脚本链接，0 新增断链；6 份核心入口文档 0 死链、行尾零混杂。
   - 定向测试（`test_engineering_configuration.py`、`test_web_launcher.py`、`test_m1_demo_portal.py`、`test_m1_expanded_portal.py`）：`11 passed, 5 skipped in 2.51s`。
   - `.venv\Scripts\python.exe -m arspectwin.verify`：退出码 0（`ruff check .` 通过、`mypy src backend` 442 文件 0 问题、`pytest tests/test_backend_*.py` `77 passed, 1 warning in 14.22s`、`npm run lint` 0 error / 15 warnings、`npm run build` 成功）。
4. **对科学计算的影响**
   - 无。仅整理脚本与文档目录位置并同步相对路径引用；物理模型、数值结果与哈希校验契约不变。
5. **已知问题与未运行项**
   - `workflows/`（223 个模块）与 `configs/`（哈希绑定配置）保持原路径以保护 import 与清单校验；未运行 15–25 分钟 CI 等价全量 pytest（将随 PR/main 推送由 GitHub Actions Linux CI 自动执行）。
6. **下一步建议**
   - 关注 GitHub Actions 对本次 PR 与 `main` 的 Linux CI 验收结果。


## 2026-12-07 清理前端 15 条 `react(set-state-in-effect)` oxlint 告警

执行环境：Antigravity 本机（Windows 11 / Python 3.13 `.venv`）；时间 2026-12-07 14:32:00 +08:00。分支 `fix/frontend-oxlint-warnings`（基于 `main` `5fdc8ed`）。

1. **实际修改的文件**
   - 前端 10 个组件：`frontend/src/components/{DemoHub,Exposure,M1Recovery,M2Retrieval,M2Saved,Mechanism,Mixing,Nodes,Portals,Prediction}.tsx`。
   - 记录：`tasks/todo.md`。
   - 未修改 `src/arspectwin/`、`backend/`、测试、配置或物理计算逻辑。
2. **已实现的功能**
   - 移除 `useEffect` 顶层同步 `setState` 调用，统一改为带 `cancelled` 清理守卫的异步更新，消除全部 15 条 `react(set-state-in-effect)` warning 并防止快速切换选项时的异步竞态覆盖。
3. **执行的命令与真实结果**
   - `frontend`: `npm run lint` → **`Found 0 warnings and 0 errors.`**（29 files, 116 rules）。
   - `frontend`: `npm run build`（`tsc -b && vite build`）→ 通过（`dist/assets/index-C9UMnf7p.js 399.44 kB`）。
   - `.venv\Scripts\python.exe -m arspectwin.verify` → 退出码 0（`ruff` 0 错、`mypy src backend` 442 文件 0 问题、`pytest tests/test_backend_*.py` 77 passed、`npm run lint` 0 warning / 0 error、`npm run build` 成功）。
4. **对科学计算的影响**
   - 无。仅前端 React effect 生命周期清理。
5. **已知问题与未运行项**
   - 即将提交、推送并合并至 `main`，由 GitHub Actions `frontend` job 复验。
6. **下一步建议**
   - 后续按需推进科研主线开发。


## 2026-12-07 扩展编写《ArSpecTwin 实践指南》（4 篇 10 章 + 2 附录）

执行环境：Antigravity 本机（Windows 11 / Python 3.13 `.venv`）；时间 2026-12-07 17:58:00 +08:00。分支 `docs/user-guide`（基于 `main` `df96ef0`）。

1. **实际修改的文件**
   - 新增 `docs/guide/`（共 13 份中文分章文档）：`README.md`、`ch01_introduction.md`–`ch10_architecture_and_extension.md`、`appendix_a_formulas_and_units.md`、`appendix_b_troubleshooting_and_glossary.md`。
   - 更新：`README.md`（维持 CRLF）、`docs/README.md`、`docs/MANUAL.zh.md`、`tasks/todo.md`。
   - 未修改 `src/arspectwin/`、`backend/`、`frontend/`、测试或物理公式。
2. **已实现的功能**
   - 在 `docs/MANUAL.zh.md` 速览说明书之上，扩展完成方案 A 全套 4 篇 10 章 + 2 附录的中文系统实践指南：覆盖物理基础与三条正演链、通用光谱仪数字孪生、计数域有界反演与 Fisher 可辨识性、离线工作台与 CLI/Python API 实用参考、可追溯防静默错误工程实践与二次开发准入规范（减少教学/实验课占比，聚焦原理、边界与工程实践，无虚构算例或文献）。
   - 复用 F1–F6 永久 16:9 架构图并严格对齐仓库真实源码路径与 `docs/PHYSICS_MODELS.md`。
3. **执行的命令与真实结果**
   - 链接与行尾审计：覆盖 16 个文件共 120+ 条本地相对链接，0 死链、行尾零混杂。
   - `.venv\Scripts\python.exe -m arspectwin.verify`：退出码 0（`ruff` 0 错、`mypy src backend` 442 文件 0 问题、`pytest tests/test_backend_*.py` 77 passed、`npm run lint` 0 error / 0 warning、`npm run build` 成功）。
4. **对科学计算的影响**
   - 无。纯文档扩展；物理模型、数值容差与哈希契约不变。
5. **已知问题与未运行项**
   - 即将提交、推送并开 PR 合并至 `main`；本次仅提供中文完整版（术语附英文）。
6. **下一步建议**
   - 可随时按需增补英文版指南或随层次 2（Ar II / 压致与斯塔克展宽 / 连续谱）进展同步扩写第 3 章与附录 A。


## 2026-12-07 路线 A（磁控溅射放电）：层次 2 宽波段物理展宽（A1）、均匀平板自吸收（A2）、Ar II 与连续谱（A3）

执行环境：Antigravity 本机（Windows 11 / Python 3.13 `.venv` + 内置浏览器）；时间 2026-12-07 23:54:00 +08:00。分支 `feat/stage-a-magnetron-broadband-l2`（基于 `main` `b447c88`）。

1. **实际修改的文件**
   - 核心计算库：新增 `src/arspectwin/spectra/broadening.py`（A1）、`src/arspectwin/spectra/self_absorption.py`（A2）、`src/arspectwin/spectra/continuum.py`（A3）；修改 `src/arspectwin/atomic/nist.py`（增补向后兼容的 `species` 可选参数）与 `src/arspectwin/spectra/__init__.py`。
   - 数据清单：新增 `data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml`（绑定本机从 NIST ASD 获取的 `data/raw/nist_asd_ArII_nist_export_20261207.txt`，SHA-256 `2d911f494d8edaba7de4f03ac4eeaac5a0fc50295d8b4eeb4c6abd9764f8b9af`，原始文件留在被忽略的 `data/raw/`，不入库）。
   - 后端与前端：升级 `backend/broadband_ar_i.py`、`frontend/src/types.ts`、`frontend/src/components/BroadbandArISimulator.tsx`（完全保持旧请求字段默认向后兼容，新增 DCMS / HiPIMS / 层次 1 工况预设与 A1/A2/A3 控制与诊断展示）。
   - 测试：新增 `tests/test_spectra_broadening.py`、`tests/test_spectra_self_absorption.py`、`tests/test_spectra_continuum.py`；扩展 `tests/test_backend_broadband_ar_i.py`（新增合成与真实 628 线 HiPIMS 磁控溅射用例及缺 Ar II 原始文件返回 409 用例）。
   - 文档：`docs/PHYSICS_MODELS.md`、`docs/backend_error_codes.zh.md`、`docs/project_status.zh.md`、`TASKS.md`、`tasks/todo.md`。
   - 未修改既有 `atomic_m1_spectrum` / `atomic_cr_spectrum` / `transfer.py` / `tau.py` 公式与默认薄极限路径、`.gitattributes` 或 `EXP-AR-v1.0.0` 实验接口。
2. **已实现的功能**
   - **A1 物理线型展宽**：全 SI 实现热多普勒、自然辐射、Lindholm–Foley 压致范德瓦尔斯（Ar–Ar 冲击近似）及半经验电子碰撞斯塔克展宽（`semi_empirical_scaling`）。
   - **A2 均匀平板自吸收**：实现含受激发射修正的逐线光学厚度 $\tau(\lambda)$ 并直接委托 `propagate_uniform_slab_on_grid`，支持玻尔兹曼下能级与磁控溅射 Ar I 4s 亚稳态总密度覆盖（`explicit_4s_metastable_override`），在响应、NPZ 与 CSV 账本记录逐线 $\tau_0$、中心透射率与总透射比。
   - **A3 Ar II 离子线与连续谱**：支持 NIST ASD v5.12 Ar II（200–1100 nm 共 296 条完整跃迁，含 434.8/454.5/476.5/480.6/488.0 nm 强线）与全 SI 推导的电子–离子自由–自由轫致辐射 + Biberman 自由–束缚复合连续谱；缺本地 Ar II 导出时 `/status` 报 `ar_ii_available=false` 且开启 Ar II 请求返回 409，不伪造谱线。
   - **全栈磁控溅射工作台**：一键切换 DCMS / HiPIMS / 层次 1 预设，支持物种（Ar I / Ar II）与跃迁族双筛选，全产物落盘独立 SHA-256 `/validate`。
3. **执行的命令与真实结果**
   - `ruff check .`：All checks passed!
   - `mypy src backend`：Success: no issues found in 445 source files。
   - 前端 `npm run lint`：`Found 0 warnings and 0 errors.`（29 files, 116 rules）；`npm run build`：通过（`dist/assets/index-C7zhv7OF.js 405.70 kB`）。
   - 核心与后端测试（`test_backend_*.py` + `test_spectra_{broadening,self_absorption,continuum}.py` + `test_engineering_configuration.py`）：`98 passed, 1 skipped, 1 warning in 16.48s`（1 skipped 为沙箱内 Windows junction 权限限制）。
   - CI 无本地 raw 过滤测试（`-m "not local_raw_data"`）：`20 passed, 3 deselected in 4.58s`。
   - 浏览器端到端实跑（`http://127.0.0.1:8009`，0 控制台错误，0 失败请求，0 横向溢出，验收服务已关闭）：HiPIMS 峰值工况（`run_id: ca79ca5da66a`）628 线（Ar I 332 + Ar II 296）、56,794 自适应网格点、$\sigma_D=0.295\text{–}1.394\,\mathrm{pm}$、$\gamma_\max=10.3\,\mathrm{pm}$、$\tau_{0,\max}=2.244$、总透射比 $89.47\%$、Ar II 434.8064 / 487.9863 nm 清晰呈现、点击 `/validate` 返回绿条 `validated`。
4. **对科学计算的影响**
   - 既有 M1/M2 默认薄极限、容差、哈希契约与 `EXP-AR-v1.0.0` 实验接口均未改变。
   - 新增层次 2 模型全部显式标注 `simulation_assumption_only`、半经验斯塔克标度（非逐线实验表）、均匀无散射平板近似及受控非平衡离子占比（不构成 Saha/LTE 或实测验证）。
5. **已知问题与未运行项**
   - 尚未执行 15–25 分钟 CI 等价全量 pytest；当前更改保留在本地 `feat/stage-a-magnetron-broadband-l2` 分支，尚未 commit/push。
   - 本机 `data/raw/nist_asd_ArII_nist_export_20261207.txt` 按产物边界留在本地不入库；其他机器需按清单 `data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml` 重新获取，否则 Ar II 选项自动 blocked（Ar I 仍可用）。
6. **下一步建议**
   - 审阅并提交 `feat/stage-a-magnetron-broadband-l2` 分支（如需推送开 PR 由 GitHub Actions Linux CI 全量验收，请确认）。
   - 若需针对特定靶材金属（如 Ti / Cu / Al）在磁控溅射中叠加溅射金属原子/离子谱线，可在当前 NIST 多物种框架下直接扩展靶材清单。
   - 若需把 M2 约化 CR 与广义非麦克斯韦 EEDF / 含噪反演接入工作台，可接着推进路线 B。


## 2026-12-08 跨学科系统教材全本编著（7 篇 18 章 + 4 附录 + 18 可运行实验 + 12 规范图）

执行环境：Antigravity 本机（Windows 11 / Python 3.13 `.venv`）；时间 2026-12-08 04:32:00 +08:00。独立分支 `docs/textbook`（基于 `feat/stage-a-magnetron-broadband-l2` 提交 `a089211`）。

1. **实际修改的文件**
   - 新增全书主目录 `docs/textbook/`（共 82 个新增文件）：
     - 23 份核心 Markdown 文档：`README.md`、`ch01_oes_and_digital_twin.md` 至 `ch18_multi_agent_review_and_case_study.md`、`appendix_a_formula_and_code_index.md` 至 `appendix_d_glossary_and_references.md`（合计 7,835 行、546,078 非空白字符、165,011 中文字）；
     - 自动化核验脚本：`docs/textbook/verify_textbook.py`；
     - 18 个零私有数据依赖的可运行教学实验：`docs/textbook/labs/README.md` 及 `lab01_first_spectrum.py` 至 `lab18_review_audit_simulation.py`；
     - 12 幅遵循 `scientific_figure_style_20261030` v2 规范的可复现教材图稿：`docs/textbook/figures/README.md`、`generate_textbook_figures.py` 及 `svg/`、`pdf/`、`png/` 共 36 个导出文件。
   - 最小导航更新：`README.md`（顶部读者导航新增教材链接）、`docs/README.md`（总索引与目录分区登记 `docs/textbook/`）、`tasks/todo.md`（本节追加留痕）。
   - 核心计算库 `src/arspectwin/`、后端 `backend/`、前端 `frontend/`、`.github/workflows/ci.yml` 与 `.gitattributes` 均零改动。
2. **已实现的功能**
   - **全本 7 篇 18 章 + 4 附录完整成书**：以低温氩 OES 光谱模拟平台构建为主线，系统贯通等离子体物理、光谱学、仪器科学、实验物理与诊断、科学计算、科研软件工程（含第 16 章 CI/CD 逐行深度拆解）与编程智能体协作工程（含第 17–18 章治理与五大真实独立审查排错案例复盘）。
   - **可运行教学实验体系（18/18）**：全部实验直接调用 `arspectwin` / `backend` 真实生产 API，自带数值守恒或契约拒绝断言，不依赖本地未入库的 `reports/` 或 `data/raw/`。
   - **v2 规范可复现插图体系（12/12）**：全部由真实物理内核现场计算绘图，150 mm 成品宽、可编辑矢量 SVG/PDF + 300 dpi PNG，全部完成目视排版与上下标复核。
   - **独立只读审查闭环**：引入全新只读审查代理（零共享上下文）抽检全书与 `appendix_a`，审查结论 `Critical 0 / Required 3`；三项 Required（`tb06(b)` 对数纵轴与表 6.2 参数对齐、`tb10` 升级三面板 6 参数含置信椭圆、`lab01/06/09/12/18` 与章末描述 100% 对齐、附录 A F8.3/F9.2/F9.3/F13.1 公式代码对齐及 Ch 14 符号锚点）均已全部修复并重验闭环。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe docs\textbook\figures\generate_textbook_figures.py`：退出码 0（12 幅 SVG/PDF/PNG 全部生成，目视复核通过）。
   - `.venv\Scripts\python.exe docs\textbook\verify_textbook.py --run-labs`：退出码 0（`Textbook verification PASSED: 23 core markdown files, 18 labs (executed=True), 0 broken links, 0 missing repo anchors.`）。
   - `.venv\Scripts\python.exe -m ruff check .`：退出码 0（`All checks passed!`）。
   - `.venv\Scripts\python.exe -m mypy src backend`：退出码 0（`Success: no issues found in 445 source files`）。
   - `.venv\Scripts\python.exe -m pytest tests/test_engineering_configuration.py -q`：退出码 0（`4 passed in 0.58s`）。
4. **对科学计算的影响**
   - 无运行时代码变更；既有物理模型、公式、数值容差、哈希契约与 `EXP-AR-v1.0.0` 实验门禁保持零修改。
   - 全书严格贯彻 `simulation_assumption_only` 标注，未将任何模拟或合成反演结果表述为真实实验验证。
5. **已知问题与未运行项**
   - 未运行 15–25 分钟 CI 等价全量 `pytest` 与前端 `npm run build`（本轮未修改 `src/`、`backend/`、`frontend/` 与 `tests/`）。
   - 教材尚未配置 Quarto / Typst 一键排版导出 PDF 封面脚本（当前标准 Markdown + KaTeX + SVG/PDF 图稿已兼容直接导出）。
   - `docs/assets/project_overview_16x9_20261206/screenshots/` 为切分支前工作区遗留未跟踪文件，本轮未纳入 `docs/textbook` 提交。
   - 分支仅本地提交，尚未推送远端或创建 PR（待用户确认后决定是否推送）。
6. **下一步建议**
   - 审阅 `docs/textbook/` 成书与 `walkthrough.md` 总结；确认无误后可推送 `docs/textbook` 开 PR 由 GitHub Actions Linux CI 复验。
   - 如需出版级单册电子书/PDF，可基于当前标准 Markdown + `figures/pdf/` 矢量图直接补一份 `_quarto.yml` 或 Typst 封面配置一键编排成册。
   - 若后续在 `verify_textbook.py` 中接入 AST 级 `::Class.method` 符号校验，可进一步自动化防止未来源码重构导致的文档符号漂移。

## 2026-12-09 C1-1：统一运行入口接入 Spectrum v2 工厂

1. **实际修改的文件**
   - `src/arspectwin/run.py`：`_build_spectrum` 改由 `spectrum_v2` 构造结果；移除手工填写 `SpectrumV2` 与守恒审计字段。
   - `tests/test_unified_run.py`：新增真空、每米谱密度声明及积分/往返审计检查。
   - `tasks/plan.md`：新增 C1-1 范围、验收条件与回滚说明。
   - `tasks/todo.md`：本轮留痕。
2. **已实现的功能**
   - 合成统一运行入口现在声明真空介质、既有光子能量约定和每米谱密度，并通过 `spectrum_v2` 完成校验与守恒审计。
   - 输出仍是同一真空波长网格及每米谱密度；未修改 M1/CR 默认约定或谱线计算公式。
3. **执行的命令与真实结果**
   - 初始目标测试默认临时目录运行：`17 passed, 44 errors`；44 个错误均为 `D:\Dev\Projects\pytest-tmp-arspectwin-*` 创建权限拒绝。
   - 基线改用专用可写临时目录运行 `tests/test_unified_run.py`：`45 passed in 7.89s`。
   - `.venv\Scripts\python.exe -m pytest tests/test_spectral_contract_v2.py tests/test_unified_run.py tests/test_forward_pipeline.py -q --basetemp <专用临时目录>`：`90 passed in 8.16s`。
   - `.venv\Scripts\python.exe -m ruff check src tests`：`All checks passed!`。
   - `.venv\Scripts\python.exe -m mypy src backend`：`Success: no issues found in 445 source files`。
   - `.venv\Scripts\python.exe docs\textbook\verify_textbook.py`：通过（23 份核心 Markdown、18 个实验未执行、0 断链、0 缺失仓库锚点）。
   - `git diff --check`：通过。未运行全库 pytest、前端构建或 CI。
4. **对科学计算的影响**
   - 没有改变物理公式、数值算法、默认路径、输入数据或容差；仅让合成运行入口复用现有 v2 声明与审计工厂。
   - 合成结果仍明确为 `synthetic_test_only`，不构成实验验证。
5. **已知问题与未运行项**
   - 全库测试与前端构建未运行；默认 pytest 临时目录当前无写入权限，本轮使用可写的专用临时目录完成定向测试。
   - 本地分支尚未提交或推送；切分支前遗留的截图仍未跟踪且未改动。
6. **下一步建议**
   - 继续按 C1 路线盘点 L0–L6 尚未接入统一谱轴/单位声明的生产边界，先写验收口径，避免重复 D2 已完成部分。
   - 完成下一片后进行独立审查；如需开 PR，通过 GitHub Actions 验收。

## 2026-12-09 C1-2：冻结 Spectrum v2 数组快照

1. **实际修改的文件**
   - `src/arspectwin/spectra/contract_v2.py`：`SpectrumV2` 构造时复制三个数组并设为只读。
   - `tests/test_spectral_contract_v2.py`：覆盖源数组隔离与结果数组只读。
   - `tests/fixtures/spectral_v2_golden.json`：仅更新 `contract_v2.py` 的 SHA-256；生成器比较确认其余配置和数值字段不变。
   - `tasks/plan.md`：新增 C1-2 范围、验收及金样本保护条件。
   - `TASKS.md`：标记 C1 整体执行中、C1-1 与 C1-2 已验证。
   - `tasks/todo.md`：本轮留痕。
2. **已实现的功能**
   - `SpectrumV2.wavelength_m`、`spectral_density`、`density_coordinate` 是输入源数据的独立只读快照，避免构造后修改源或结果数组导致数据与守恒审计不一致。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe -m pytest tests/test_spectral_contract_v2.py tests/test_unified_run.py tests/test_forward_pipeline.py tests/test_scan_acquisition.py -q --basetemp <专用临时目录>`：`104 passed in 8.72s`。
   - `.venv\Scripts\python.exe -m ruff check src tests`：`All checks passed!`。
   - `.venv\Scripts\python.exe -m mypy src backend`：`Success: no issues found in 445 source files`。
   - `.venv\Scripts\python.exe docs\textbook\verify_textbook.py`：通过（23 份核心 Markdown、18 个实验未执行、0 断链、0 缺失仓库锚点）。
   - 金样本生成器差异核对：排除 `generated_at` 与代码身份哈希后，其余配置及数值载荷完全相等；唯一变更代码哈希为 `src/arspectwin/spectra/contract_v2.py`。
   - `git diff --check`：通过。未运行全库 pytest、前端构建或 CI。
4. **对科学计算的影响**
   - 未改公式、数值算法、容差或计算数组；只复制并保护谱契约快照，金样本的科学数值保持原样。
5. **已知问题与未运行项**
   - 全库测试、前端构建与 CI 未运行；本轮四个相关测试模块全部通过。
   - `feat/spectral-unit-contracts` 尚未提交或推送；切分支前遗留截图仍未跟踪、未改动。
6. **下一步建议**
   - 继续盘点 L0–L6 其他实际生产边界的介质、波长单位、谱密度单位和 photon-energy convention 传递情况；在 `tasks/plan.md` 先定义下一片验收范围。
   - C1 整体仍是执行中；完成剩余边界后再独立审查并决定是否提交/开 PR。

## 2026-12-09 C1-3：谱密度转换显式声明波长介质

1. **实际修改的文件**
   - `src/arspectwin/spectra/coordinates.py`：`convert_spectral_density` 新增必填 `wavelength_medium`；AIR 下拒绝频率/波数源或目标单位。
   - `src/arspectwin/spectra/contract_v2.py`、`src/arspectwin/spectra/forward.py`、`src/arspectwin/instrument/acquisition.py`：所有生产调用传递已声明介质。
   - `tests/test_spectral_coordinates.py`、`tests/test_forward_pipeline.py`：更新真空调用并新增空气单位边界和缺省介质拒绝测试。
   - `tests/fixtures/spectral_v2_golden.json`：只更新 `contract_v2.py` 与 `coordinates.py` 的 SHA-256；生成器核对数值/配置/容差未变。
   - `tasks/plan.md`、`TASKS.md`、`tasks/todo.md`：记录范围、状态与本轮结果。
2. **已实现的功能**
   - 谱密度转换现在要求显式标注空气/真空介质；空气波长可做每米与每纳米换算，含频率或波数密度的空气坐标会明确拒绝，必须先转换到真空并带上密度 Jacobian。
   - 真空下既有转换数值保持不变；物理默认路径与公式未切换。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe -m pytest tests/test_spectral_coordinates.py tests/test_spectral_contract_v2.py tests/test_forward_pipeline.py tests/test_unified_run.py tests/test_scan_acquisition.py -q --basetemp <专用临时目录>`：`115 passed in 6.93s`。
   - `.venv\Scripts\python.exe -m ruff check src tests`：`All checks passed!`。
   - `.venv\Scripts\python.exe -m mypy src backend`：`Success: no issues found in 445 source files`。
   - `.venv\Scripts\python.exe docs\textbook\verify_textbook.py`：通过（23 份核心 Markdown、18 个实验未执行、0 断链、0 缺失仓库锚点）。
   - 金样本生成器核对：所有配置、数值载荷和容差与原文件相等；仅更新两个实现文件的代码哈希。`git diff --check` 通过。
   - 未运行全库 pytest、前端构建或 CI。
4. **对科学计算的影响**
   - 未改变真空换算因子、空气色散公式、光子能量约定、容差或物理默认路径；新增介质门禁只防止把空气波长误代入真空频率/波数关系。
5. **已知问题与未运行项**
   - 这是低层 API 签名调整；仓库内调用点已全部传递 `wavelength_medium`，仓库外直接调用者需补传该参数。
   - 全库测试、前端构建与 CI 未运行；`feat/spectral-unit-contracts` 尚未提交或推送，原有未跟踪截图未改动。
6. **下一步建议**
   - 继续盘点 L0–L6 的其他谱线中心、线宽、强度/辐亮度、像素边界及观测数组接口，找出尚未携带单位或介质声明的真实生产边界。
   - 每个下一片先补验收口径，再新增不改变既有默认结果的契约门禁与回归测试。

## 2026-12-09 C1-4：连续谱真空公式与 AIR 输出轴对齐

1. **实际修改的文件**
   - `src/arspectwin/spectra/continuum.py`：要求显式介质；AIR 输入先转换为真空坐标求值，再以介质 Jacobian 转成每单位 AIR 波长的谱密度；结果记录介质。
   - `backend/broadband_ar_i.py`：连续谱调用显式传入其 AIR 网格声明。
   - `docs/textbook/labs/lab07_self_absorption_and_continuum.py`、`docs/textbook/figures/generate_textbook_figures.py`：教材连续谱示例显式声明真空介质。
   - `tests/test_spectra_continuum.py`：更新现有调用，新增 AIR 逐点/Jacobian、适用范围拒绝和积分网格收敛测试。
   - `docs/PHYSICS_MODELS.md`：记载真空公式、AIR 密度坐标转换与 185–1700 nm 色散适用范围。
   - `TASKS.md`、`tasks/plan.md`、`tasks/todo.md`：记录范围、验收边界与本轮状态。
2. **已实现的功能**
   - 连续谱函数必须接收 `VACUUM` 或 `AIR`。VACUUM 保持原公式；AIR 轴上按真空波长计算并乘既有介质密度 Jacobian，积分仍使用输入轴。
   - AIR 转换复用既有 Peck & Reeder 模型；超出 185–1700 nm 有效真空波长范围明确拒绝。
   - C1-4 实现与验收已完成：逐点 Jacobian、超范围拒绝、网格收敛和宽波段后端合成链路均通过。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe -m pytest tests/test_spectra_continuum.py -q --basetemp C:\Users\15418\.codex\visualizations\2026\12\08\01a2536d-a549-75f3-9514-f0d0a4feba89\pytest-c1-4-final`：`8 passed in 1.22s`。
   - `.venv\Scripts\python.exe -m ruff check src tests backend docs\textbook\labs\lab07_self_absorption_and_continuum.py docs\textbook\figures\generate_textbook_figures.py`：`All checks passed!`。
   - `.venv\Scripts\python.exe -m mypy src backend`：`Success: no issues found in 445 source files`。
   - `.venv\Scripts\python.exe docs\textbook\verify_textbook.py`：通过，23 份核心 Markdown、18 个实验未执行、0 断链、0 缺失仓库锚点。
   - `.venv\Scripts\python.exe -m pytest tests/test_backend_broadband_ar_i.py::test_broadband_stage_a_magnetron_layer2_synthetic -vv --basetemp C:\Users\15418\.codex\visualizations\2026\12\08\01a2536d-a549-75f3-9514-f0d0a4feba89\pytest-c1-4-elevated`：`1 passed, 1 warning in 2.45s`。本机受限运行的先前尝试由定时堆栈定位为卡在 Windows asyncio 本地 socket pair 初始化；允许本机回环通信后同一用例完成。
   - `git diff --check`：通过。
   - 手动网格收敛核对：AIR 轴 51、101、201、401 点相对 20,001 点真空积分参考的绝对差依次为 `3.0816e-05`、`7.7081e-06`、`1.9272e-06`、`4.8166e-07`、`1.2027e-07`；逐级约降至四分之一。
   - `.venv\Scripts\python.exe -m pytest tests/test_backend_broadband_ar_i.py::test_broadband_stage_a_magnetron_layer2_synthetic -vv --basetemp <专用目录>`：运行约 4 分钟仍无测试结果，人工中断，退出码 1；不计为通过。
4. **对科学计算的影响**
   - 未修改自由–自由或自由–束缚公式、有效系数、算法、容差与默认光子能量约定。真空输入保持原逐点结果；AIR 输入的连续谱逐点值按介质密度坐标转换发生预期变化，避免把 AIR 数值直接代入真空波长公式。
   - AIR/VACUUM 离散积分差只按实际梯形求积收敛数据报告，不宣称零误差或实验验证；所有结果仍为 `simulation_assumption_only`。
5. **已知问题与未运行项**
   - 全库 pytest、前端构建和 CI 未运行；宽波段集成测试输出了一条 Starlette/httpx 弃用警告，不影响本用例通过。
   - `feat/spectral-unit-contracts` 尚未提交或推送；既有未跟踪截图未修改。
6. **下一步建议**
   - 继续盘点 L0–L6 剩余生产边界，逐片定义验收并闭合。
   - C1-4 已验证；C1 整体继续保持执行中，待其余边界与独立审查完成再考虑整体收口。

## 2026-12-09 C1-5：M1 原子谱入口要求显式目标介质

1. **实际修改的文件**
   - `src/arspectwin/spectra/atomic.py`：`atomic_m1_spectrum` 的 `wavelength_medium` 改为必填。
   - 生产调用点：`src/arspectwin/identifiability/instrument_robustness.py`、`src/arspectwin/infer/experimental_m1.py`、`src/arspectwin/infer/m1_joint_response_background.py`、`src/arspectwin/infer/m1_observation_task.py`、`src/arspectwin/simulate/m1_batch.py`、`src/arspectwin/simulate/m1_instrument_job.py`、`src/arspectwin/simulate/m1_job_components.py`、`src/arspectwin/simulate/m1_operating_sweep.py`、`src/arspectwin/simulate/m1_scenario_sweep.py`、`src/arspectwin/simulate/preview.py`、`backend/m1_recovery_sim.py`：传递各自仪器模型或冻结上下文的介质声明。
   - `docs/textbook/labs/lab01_first_spectrum.py`：示例显式声明 AIR 轴。
   - `tests/test_atomic_m1.py`、`tests/test_m1_candidate_screen.py`、`tests/test_photon_energy_convention.py`：更新调用，覆盖必填参数及 AIR 字符串/枚举声明。
   - `tasks/plan.md`、`TASKS.md`、`tasks/todo.md`：记录现状、验收与本轮结果。
2. **已实现的功能**
   - 所有 M1 原子谱结果都由调用方明确声明目标 AIR/VACUUM 坐标；入口按已有色散转换线中心，结果介质标签取目标坐标。
   - AST 静态盘点共找到 24 个调用点；生产调用均显式传参，唯一缺参点是断言 API 拒绝缺参的负向测试。
   - C1-5 验收已完成，任务表将 C1-1 至 C1-5 标记为已验证；C1 整体仍执行中。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe -m pytest tests/test_atomic_m1.py tests/test_photon_energy_convention.py tests/test_m1_candidate_screen.py tests/test_unified_run.py tests/test_forward_pipeline.py -q --basetemp C:\Users\15418\.codex\visualizations\2026\12\08\01a2536d-a549-75f3-9514-f0d0a4feba89\pytest-c1-5`：`105 passed in 11.92s`。
   - `.venv\Scripts\python.exe -m pytest tests/test_experimental_instrument_context.py tests/test_m1_batch.py tests/test_m1_joint_response_background.py tests/test_m1_job_components.py tests/test_m1_instrument_robustness.py tests/test_m1_operating_sweep.py tests/test_m1_observation_task.py tests/test_m1_scenario_sweep.py tests/test_simulation_preview.py -q --basetemp C:\Users\15418\.codex\visualizations\2026\12\08\01a2536d-a549-75f3-9514-f0d0a4feba89\pytest-c1-5-prod-callers`：受限环境中 `105 passed, 7 failed`；7 项均为 `test_m1_job_components.py` 本机 HTTP 回环连接 `WinError 10013`，不是计算断言。
   - 同一组 9 个测试模块在允许本机回环通信的环境重跑：`112 passed in 45.77s`。
   - `.venv\Scripts\python.exe -m ruff check src tests backend docs\textbook\labs\lab01_first_spectrum.py`：`All checks passed!`。
   - `.venv\Scripts\python.exe -m mypy src backend`：`Success: no issues found in 445 source files`。
   - `.venv\Scripts\python.exe docs\textbook\verify_textbook.py`：通过，23 份核心 Markdown、18 个实验未执行、0 断链、0 缺失仓库锚点。
   - `.venv\Scripts\python.exe docs\textbook\labs\lab01_first_spectrum.py`：`Lab 01 PASSED`，仍标为 `simulation_assumption_only`。
   - AST 调用点审计：24 处调用，生产调用均传介质；唯一缺参测试为预期的 `TypeError` 负向断言。`git diff --check`：通过。
4. **对科学计算的影响**
   - 未改谱线辐射公式、线型、积分算法、容差或默认光子能量约定。受影响调用此前均通过上下文校验要求谱线与仪器介质相同，因此显式传参后数值保持不变；若外部直接调用者过去省略介质，现需补传目标网格介质。
5. **已知问题与未运行项**
   - 全库 pytest、前端构建和 CI 未运行；测试输出含一条 Starlette/httpx 弃用警告。
   - `feat/spectral-unit-contracts` 尚未提交或推送；切换分支前遗留的未跟踪截图未修改。
6. **下一步建议**
   - 继续审查 `simulate_general_spectrometer` 等直接接受裸波长/谱密度数组的生产入口，确认目标仪器介质声明是否足以阻止错误轴输入。
   - 按审计证据定义下一片 C1 验收；C1 整体保持执行中。

## 2026-12-09 C1-6：通用光谱仪入口要求显式输入介质

1. **实际修改的文件**
   - `src/arspectwin/instrument/general.py`：`simulate_general_spectrometer` 新增必填 `wavelength_medium`，检查输入谱声明与仪器模型介质一致；`GeneralSpectrometerModel` 构造时规范化介质枚举/字符串。
   - 32 个生产调用点已更新，分布在 `backend/` 与 `src/arspectwin/{identifiability,infer,instrument,simulate}/`；包含 `m1_width_law_recovery_run.py`、像素采样/速度扫描、M2 线响应库与种群谱等调用。
   - 32 个既有测试调用已更新，覆盖 `tests/test_general_instrument.py`、实验仪器上下文、M1/M2 仪器传播、连续背景、速度/宽度响应及均匀平板传输等模块；新增缺参和跨介质拒绝测试。
   - `TASKS.md`、`tasks/plan.md`、`tasks/todo.md`：同步验收状态与本轮结果。保留原有未跟踪截图目录，不作修改。
2. **已实现的功能**
   - 裸波长和谱密度数组进入通用光谱仪模拟时必须声明来源介质；缺参由 Python 签名拒绝，声明与模型介质不一致时抛出 `ValueError`。
   - 模型介质在构造时规范化为枚举，避免字符串形式 `"air"` 与 `WavelengthMedium.AIR` 因对象身份比较造成误拒绝。
   - AST 审计 66 处调用：65 处显式声明介质；唯一缺参处是专门验证缺参拒绝的负向测试。32 处生产调用及 32 处既有测试调用均已补齐。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe -m ruff check src tests`：`All checks passed!`。
   - `.venv\Scripts\python.exe -m mypy src backend`：`Success: no issues found in 445 source files`。
   - `.venv\Scripts\python.exe docs\textbook\verify_textbook.py`：通过，23 份核心 Markdown、18 个实验未执行、0 断链、0 缺失仓库锚点。
   - 定向回归：`.venv\Scripts\python.exe -m pytest -o addopts= --basetemp=<专用许可临时目录> tests/test_general_instrument.py tests/test_affine_response_lines.py tests/test_experimental_instrument_context.py tests/test_fast_line_instrument.py tests/test_gaussian_width_decomposition.py tests/test_line_response_library.py tests/test_linewise_gaussian.py tests/test_m1_candidate_screen.py tests/test_m1_constrained_width.py tests/test_m1_exposure_tradeoff.py tests/test_m1_joint_response_background.py tests/test_m1_operating_sweep.py tests/test_m1_source_continuum.py tests/test_m1_velocity_exposure.py tests/test_m1_width_response.py tests/test_uniform_slab_transfer.py -q`：`160 passed in 40.57s`。测试需要本机回环权限；普通受限运行曾出现 WinError 10013，授权本机回环后完整通过。
   - `git diff --check`：通过。首轮 pytest 默认临时路径创建遇 WinError 5；切换专用许可临时目录后测试正常启动。未运行全库 pytest、前端构建或 CI。
4. **对科学计算的影响**
   - 未改物理公式、光谱转换、线型、仪器响应、谱密度数值、像素积分算法、容差或计算数组；模型介质规范化只统一字符串与枚举表示。同介质路径继续调用既有数值链路，跨介质数组现在明确拒绝，不做隐式转换。
5. **已知问题与未运行项**
   - C1-1 至 C1-6 已验证，但 C1 整体未收口；L0–L6 其他生产边界仍待盘点。
   - 全库 pytest、前端构建、CI、独立审查和提交/推送未进行。
   - 工作分支仍为 `feat/spectral-unit-contracts`，本轮尚未提交；既有未跟踪截图目录保持原样。
6. **下一步建议**
   - 按 `docs/PHYSICS_AUDIT.md` 盘点剩余 L0–L6 生产接口的波长介质、波长单位和谱密度单位边界，形成下一片有明确验收的 C1 任务。
   - C1 全部边界闭合后再安排独立审查；此时不要把 C1-6 的通过等同于 C1 整体完成。

## 2026-12-09 C1-7：CR 原子谱入口要求显式目标介质

1. **实际修改的文件**
   - `src/arspectwin/spectra/cr.py`：`atomic_cr_spectrum` 的 `wavelength_medium` 改为必填。
   - 4 个生产调用点：`backend/m2_simulator.py`、`src/arspectwin/simulate/m2.py`、`src/arspectwin/simulate/m2_forward_stress.py`、`src/arspectwin/infer/experimental_m2.py`；分别从仪器配置、模型或冻结实验上下文传介质。
   - `tests/test_atomic_cr_spectrum.py`、`tests/test_photon_energy_convention.py`：更新正常调用并新增缺参拒绝覆盖。
   - `tasks/plan.md`、`TASKS.md`、`tasks/todo.md)：记录验收口径与结果。Lab 18 原 AIR/VACUUM 调用本已显式声明，本轮未修改该文件。
2. **已实现的功能**
   - CR 谱生成要求明确指定输入网格与线宽介质；原先默认跟随原子表介质的隐式路径已移除。
   - 所有生产调用显式从目标仪器/实验上下文传介质。AST 检出 16 个调用：4 个生产、10 个测试、2 个教材；测试中的两处 `**common` 调用由公共参数字典显式携带介质，唯一有意缺参的是 TypeError 负向测试。
   - 显式 AIR/VACUUM 仍通过既有 `line_centers_for_medium` 做线中心转换；接口变化不改谱线辐射计算。
3. **执行的命令与真实结果**
   - 修改前基线：`.venv\Scripts\python.exe -m pytest -o addopts= --basetemp=<专用许可临时目录> tests/test_atomic_cr_spectrum.py tests/test_photon_energy_convention.py -q`：`23 passed in 4.59s`。
   - 修改后定向及 M2/实验调用链：`.venv\Scripts\python.exe -m pytest -o addopts= --basetemp=<专用许可临时目录> tests/test_m2_population_spectrum.py tests/test_m2_population_spectrum_checked.py tests/test_backend_m2_simulator.py tests/test_experimental_instrument_context.py tests/test_atomic_cr_spectrum.py tests/test_photon_energy_convention.py -q`：`90 passed, 1 warning in 4.76s`；警告为 Starlette/httpx 测试客户端弃用提示。
   - `.venv\Scripts\python.exe -m ruff check src backend tests docs\textbook\labs\lab18_review_audit_simulation.py`：`All checks passed!`。
   - `.venv\Scripts\python.exe -m mypy src backend`：`Success: no issues found in 445 source files`。
   - 教材校验与 `git diff --check`：通过；全库 pytest、前端构建和 CI 未运行。
4. **对科学计算的影响**
   - 不改变 CR 速率、稳态布居、光子能量约定、辐射公式、线型、线宽数值、积分算法或容差。显式传入相同介质时保留旧的表格中心路径；不同介质继续执行原有坐标换算，不做隐式谱密度转换。
5. **已知问题与未运行项**
   - C1-1 至 C1-7 已验证，但 C1 尚未整体收口；审计文档中的 L0–L6 其他生产边界仍需按实际接口继续盘点。
   - 全库 pytest、前端构建、CI、独立审查、提交和推送未进行。
   - 工作树包含本轮前已经存在的 C1-1 至 C1-6 未提交改动，以及未跟踪截图目录；未清理或覆盖它们。
6. **下一步建议**
   - 继续检查其他裸数组/波长单位入口，先确定其对介质、波长单位、谱密度单位和 photon-energy convention 的真实数据契约，再划定 C1-8 验收范围。
   - C1 全部生产边界闭合后做独立审查，再决定提交与 PR；当前分支尚未提交。

## 2026-12-09 C1-8：均匀平板自吸收入口显式声明介质

1. **实际修改的文件**
   - `src/arspectwin/spectra/self_absorption.py`：移除介质默认值，并校验所选跃迁统一使用输入网格介质。
   - `tests/test_spectra_self_absorption.py`：既有数值测试显式传 AIR，新增缺参拒绝与跃迁/网格介质不匹配拒绝测试。
   - `tasks/plan.md`、`TASKS.md`、`tasks/todo.md`：记录本片范围、执行状态和验收证据。宽波段后端原本已显式传 AIR，本轮无需修改调用点。
2. **已实现的功能**
   - 调用者必须声明 AIR/VACUUM；接口拒绝所选跃迁混用介质，或与输入光谱网格声明不一致。
   - 后端宽波段 AIR 主链已有明确介质参数，同介质计算保持原路径。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe -m pytest -o addopts= --basetemp=<专用许可临时目录> tests/test_spectra_self_absorption.py tests/test_backend_broadband_ar_i.py -q`：`14 passed, 1 warning in 9.75s`。警告为 Starlette/httpx 测试客户端弃用提示。
   - `.venv\Scripts\python.exe -m ruff check src backend tests docs\textbook\labs\lab18_review_audit_simulation.py`：`All checks passed!`。
   - `.venv\Scripts\python.exe -m mypy src backend`：`Success: no issues found in 445 source files`。
   - `.venv\Scripts\python.exe docs\textbook\verify_textbook.py`：通过，23 份核心 Markdown、18 个实验未执行、0 断链、0 缺失仓库锚点；`git diff --check` 通过。
   - 未运行全库 pytest、前端构建或 CI。
4. **对科学计算的影响**
   - 不改自吸收系数公式、Voigt 线型、传输算子、容差或积分算法；本片只拒绝未声明介质或与跃迁数据介质不一致的输入，不进行新的跨介质换算。
5. **已知问题与未运行项**
   - C1-1 至 C1-8 已通过各自定向验收；C1 整体仍未收口，L0–L6 其他生产边界尚待盘点。
   - 全库测试、前端构建、CI、独立审查和提交/推送未运行/执行。
   - 工作树仍包含前序 C1 改动及既有未跟踪截图目录。
6. **下一步建议**
   - 下一片重点盘点 `compute_physical_broadening`：其从跃迁表读取中心计算线宽，后续若目标光谱介质可不同，需要先明确线宽坐标变换依据与适用条件；不在本片擅改展宽公式。
   - 同时盘点其他原始光谱数组 API 的介质/单位入口；逐项判断后再给出 C1 整体剩余工期，闭合后安排独立审查。

## 2026-12-09 C1-9：物理展宽的 AIR/VACUUM 坐标审计（待物理决策）

1. **实际修改的文件**
   - `docs/PHYSICS_MODELS.md`：修正已过期的 M1/CR 介质签名说明，移除“可以省略 wavelength_medium”的旧契约。
   - `tasks/plan.md`、`TASKS.md`、`tasks/todo.md`：记录展宽介质坐标审计证据与待决范围。
2. **已实现的功能**
   - 文档确认 `compute_physical_broadening` 当前从跃迁表列波长直接计算宽度，结果数组没有介质标签；生产使用点为宽波段 AIR 仿真。
   - 新增坐标差异估算和两种候选处理方案。未修改展宽代码、物理公式或数值结果。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe` 内计算 Peck–Reeder AIR/VACUUM 导数下的宽度比：200、811.5311、1100 nm 处，Doppler 直接代 AIR 的结果相对真空计算后映射至 AIR 分别低 0.04977%、0.05449%、0.05450%；`lambda^2` 宽度项分别低 0.08215%、0.08197%、0.08186%。
   - 源码/文档调用点核对：生产端只有 `backend/broadband_ar_i.py` 调用复合 `compute_physical_broadening`；直接宽度函数调用主要位于该模块与 `tests/test_spectra_broadening.py`。
   - 教材校验与 `git diff --check`：最终结果待本轮结束前运行。未运行测试、全库 pytest、前端构建或 CI，因为本轮仅做静态审计与文档修正。
4. **对科学计算的影响**
   - 无代码数值影响。所列差异是坐标映射的理论估算，不是实测误差或模型精度验证。
5. **已知问题与未运行项**
   - 精确 AIR 宽度映射还需为 Stark 半经验参考宽度 `w0` 明确基准波长和介质。
   - 按仓库 `AGENTS.md` 第 3 节，不能未经用户明确批准改变已验证公式；C1-9 不计入已验证实施片，C1 整体保持执行中。
6. **下一步建议**
   - 决定采用“真空公式计算后映射到目标坐标”，或保留现有公式并明确其表列波长近似及结果介质；收到决定前保持代码不变。

## 2026-12-09 C1-9 实施：物理展宽显式介质门禁（方案 2）

1. **实际修改的文件**
   - `src/arspectwin/spectra/broadening.py`：`PhysicalBroadeningBreakdown` 新增 `wavelength_medium` 字段；`compute_physical_broadening` 要求显式传入 `wavelength_medium` 并校验所选跃迁统一使用该介质（混用或不一致抛出 `ValueError`）。
   - `backend/broadband_ar_i.py`、`docs/textbook/labs/lab06_broadening_regimes.py`：显式传入 `WavelengthMedium.AIR`。
   - `tests/test_spectra_broadening.py`：更新调用并新增缺参（`TypeError`）、混用介质及介质不匹配（`ValueError`）回归测试。
   - `docs/PHYSICS_MODELS.md`、`TASKS.md`、`tasks/plan.md`、`tasks/todo.md`：记录介质契约与表列波长近似边界。
   - `workflows/generate_spectral_v2_golden.py`、`tests/fixtures/spectral_v2_golden.json`：补齐 `build_legacy()` 漏传的 `wavelength_medium=WavelengthMedium.AIR`，核对数值与配置完全不变后同步 `atomic.py` 代码哈希。
2. **已实现的功能**
   - 保持既有物理公式与数值结果不变；消除 `compute_physical_broadening` 隐式无介质契约，确保结果与跃迁表列介质一致。
3. **执行的命令与真实结果**
   - `.venv\Scripts\python.exe -m pytest tests/test_spectra_broadening.py tests/test_backend_broadband_ar_i.py -q`：`15 passed, 1 warning in 12.44s`。
   - `.venv\Scripts\python.exe -m pytest tests/test_spectra_broadening.py tests/test_spectra_self_absorption.py tests/test_spectra_continuum.py tests/test_spectral_contract_v2.py tests/test_spectral_coordinates.py tests/test_atomic_m1.py tests/test_atomic_cr_spectrum.py tests/test_general_instrument.py tests/test_photon_energy_convention.py tests/test_unified_run.py tests/test_forward_pipeline.py -q`：`163 passed in 6.46s`。
   - `.venv\Scripts\python.exe -B -X utf8 docs\textbook\labs\lab06_broadening_regimes.py`：`Lab 06 PASSED.`。
   - `.venv\Scripts\python.exe -B -X utf8 docs\textbook\verify_textbook.py`：`Textbook verification PASSED`（23 份核心 Markdown、18 个实验未执行、0 断链、0 缺失仓库锚点）。
   - `.venv\Scripts\python.exe -m arspectwin.verify` 与 `git diff --check`：通过（见最终合并前全栈验证）。
4. **对科学计算的影响**
   - 未改写展宽物理公式、数值算法或容差；同介质计算结果与先前逐元素一致，跨介质/混用介质输入被明确拒绝。
5. **已知问题与未运行项**
   - 若未来需要“真空公式 + Peck–Reeder 导数映射至 AIR”，需先为 Stark 半经验 `w0` 明确参考坐标并获批准后再新增版本化开关。
6. **下一步建议**
   - 完成全栈验证与独立审查后，将 `feat/spectral-unit-contracts` 合并入 `main`。

## 2026-12-08 Codex 接管与本周首个开发切片

1. **实际修改的文件**
   - 追加本节。接管基线为 `codex/Arspec` / `088659f`，与本地 `main` 和 `origin/main` 的记录一致。宽波段层次 2 与教材均已合入，见 GitHub PR #8、#9。接管前已有 3 张未跟踪的项目演示截图。
2. **已实现与已验证**
   - 当前平台通过生产同源 HTTP 冒烟。首页、前端 JS、健康检查、宽波段及 M1/M2 公开库状态均返回 200。本机 Ar II 可用，清点为 296 条线。实验接口返回 `awaiting_experimental_data`。
   - 后端回归包含本地 NIST 导出的 HiPIMS 模拟测试，验证 Ar I / Ar II 共 628 条线、正连续谱、谱线衰减及产物独立校验入口。验收服务已关闭。
3. **执行的命令与结果**
   - `.venv/Scripts/python.exe -m arspectwin.verify`：退出码 0。Ruff 通过，mypy 445 个源文件无问题，后端 80 passed / 1 warning（Starlette TestClient 的 httpx 弃用提示），前端 lint 与 build 均通过。
   - `.venv/Scripts/python.exe -m pytest tests/test_nist_parser.py tests/test_spectra_broadening.py tests/test_spectra_self_absorption.py tests/test_spectra_continuum.py tests/test_engineering_configuration.py -q -rs`：132 passed。
   - `.venv/Scripts/python.exe -m pytest tests/test_eedf_rate_bundle.py tests/test_temperature_rate_bundle.py tests/test_maxwellian_network.py -q -rs`：53 passed。
   - `.venv/Scripts/python.exe -X utf8 docs/textbook/verify_textbook.py --run-labs`：23 份正文检查通过，18 个实验全部执行通过。
   - [GitHub Actions CI #25](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/47966753561)：Ubuntu 的 Python 3.12 / 3.13 质量作业及前端作业均通过，手动触发的未过滤全集作业按配置跳过。
4. **对科学计算的影响**
   - 本轮为接管和验证。HiPIMS 为模拟证据，真实实验接口仍等待数据。
5. **已知问题与未运行项**
   - 受限终端内 Python 在 `asyncio` 的 `socketpair` 初始化阻塞，工作台和教材第 15 个实验已在普通 Windows 环境复验通过。本轮未运行本机未过滤全库、浏览器交互或历史报告逐位复现。
   - C751 候选截面兼容性及 B5 产物身份语义仍按既有边界处理。
6. **本周下一步**
   - 首片为 M2 电子能量分布（EEDF）速率诊断。先核对 `EnergyProbabilityDensity` 与 `rate_from_eedf` 的可复用接口，整理 14 个基态、34 个逐级、6 个 4s 混合前向通道及其来源、单位和覆盖检查。验收包括有效分布的独立积分对账，以及非法归一化或能量覆盖不足的显式拒绝。
   - M2 工作台当前仍按麦克斯韦分布计算。广义分布要接入完整碰撞–辐射（CR）求解前，单独验证逆过程数据与装配契约，再评估含噪反演。

## 2026-12-08 M2 电子能量分布速率诊断

1. **实际修改的文件**
   - 后端 `backend/m2_eedf_rates.py`、`backend/m2_simulator.py`、`backend/routers/m2_simulator.py`。前端 `frontend/src/components/{M2EedfRates,M2Simulator}.tsx`。测试 `tests/test_backend_m2_simulator.py`。文档 `docs/m2/m2_eedf_rates.zh.md`、`docs/backend_error_codes.zh.md`、`tasks/plan.md`、本记录。
2. **已实现的功能**
   - 公开库工作台和 `POST /api/m2/simulator/eedf-rates` 支持用户输入的表格能量分布，逐通道返回 14 基态、34 逐级与 6 个 4s 混合前向速率及覆盖区间。响应携带截面清单的校验哈希、原子快照 ID 与分布哈希。
   - 缺输入来源、截面哈希漂移或通道不全返回 409。输入结构、归一化或覆盖不合格返回 422。具有完整覆盖但低于阈值的分布返回有来源的零激发率。
3. **执行的命令与结果**
   - 新增 API 测试在改动前因端点缺失返回 404。最终 `.venv/Scripts/python.exe -m arspectwin.verify` 通过，mypy 检查 446 个源文件，后端 88 passed / 1 条既有 TestClient 弃用提示，前端 lint 和构建通过。
   - `.venv/Scripts/python.exe -m pytest tests/test_eedf_rate_bundle.py tests/test_temperature_rate_bundle.py tests/test_maxwellian_network.py tests/test_l1_real_data.py -q -rs`：55 passed。后端对账用同一个 0–40 eV 合成分布独立积分全部 54 个通道，沿用已有数值容差。
   - 浏览器从 M2 工作台提交示例观察到 54 行，来源清单可展开。无效归一化显示拒绝原因并移除旧账本。临时服务已关闭。
   - 独立工作树 feat/m2-eedf-rates 复验。M2 后端和 EEDF 测试在无本地数据时 12 passed / 5 deselected，加入清单指定的本机来源后 17 passed。
4. **对科学计算的影响**
   - 诊断复用既有积分器和零起始约定。现有麦克斯韦求解通过原回归，模拟结果仍按模拟假设标记。
5. **已知问题与未运行项**
   - 现有网络的逆系数由麦克斯韦公式生成，广义分布逆数据和显式正逆装配待审议。本机未跑未过滤全库，此改动未触发远端 CI。
6. **下一步建议**
   - 若进入广义分布的完整 CR 求解，先确定各通道的逆截面来源或经审阅的推导，并以麦克斯韦极限和矩阵守恒做独立回归。前向诊断方法见 [使用说明](../docs/m2/m2_eedf_rates.zh.md)。


## 2026-12-08 EEDF 前向诊断覆盖说明

1. **实际修改的文件**
   - `frontend/src/components/M2EedfRates.tsx`
   - `docs/m2/m2_eedf_rates.zh.md`
   - `tasks/todo.md`（本记录）
2. **已实现与已验证**
   - 页面与说明明确当前逐级速率为 40 对 4s→4p 候选中的 34 对；另 5 对来源表不覆盖名义阈值，1s3→2p9 在导出中缺项，均不外推、不补零。依据本机忽略审计 `reports/m2_eedf_source_coverage_20261208.json`，其 SHA-256 为 `sha256:5c99a8c8a85462158f917b53089e05956358443a5705c3a0e7b896bc17cd5d09`。
3. **执行的命令与真实结果**
   - `.venv/Scripts/python.exe -B -X utf8 docs/textbook/verify_textbook.py`：通过，23 份核心 Markdown、18 个实验元数据；未执行实验。
   - `git diff --check`：退出码 0。
   - GitHub Actions CI #32（提交 c15d497）：前端、Python 3.12、Python 3.13 均 success；两个 Python 作业各 3311 passed、41 skipped、343 deselected、16 warnings；`full` job 按工作流配置 skipped。
   - GitHub Actions CI #33（head aac1fec）：前端、Python 3.12、Python 3.13 均 success；两个 Python 作业各 3311 passed、41 skipped、343 deselected、16 warnings；`full` job 按配置 skipped。
4. **对科学计算的影响**
   - 仅补充覆盖说明；未修改计算代码、数据、物理公式或数值算法。
5. **已知问题与未运行项**
   - c15d497 推送后的当时状态为 PR #11 open、Ready for review；随后 aac1fec 更新收口记录。复核时远端 PR head 为 `aac1fec7650799517c26eaf83a1b23646d039b8f`、CI #33 success，仍 open、未合并。
   - 覆盖说明依赖本机忽略审计产物；来源物理清单仍待人工审查。
6. **下一步建议**
   - c15d497 与 aac1fec 的文档/UI 增量不在原审查范围；独立审查发现的阈值差值错误已修正并复核通过。逆向速率继续等待来源物理审阅；按既有指示不合并。

## 2026-12-08 EEDF 覆盖文档独立审查修正

1. **实际修改的文件**：`docs/m2/m2_eedf_rates.zh.md` 更正五处首采样点差值；`tasks/todo.md` 更新 PR/CI 状态并追加本次收尾记录。
2. **已实现与已验证**：文档明确五个阈值区间缺口的差值范围为 0.001–0.021 eV，其中 `1s2→2p10` 为 0.021 eV，其余四对各为 0.001 eV；`1s3→2p9` 来源过程缺项；六对均不外推、不补零。独立审查确认审计汇总 `mapped_supported=40` 为 34 个 stepwise 加 6 个 mixing，统计自洽。
3. **命令与结果**：EEDF 工作树 `git diff --check` 退出码 0；该工作树的 `docs/textbook/verify_textbook.py` 通过，23 份核心 Markdown、18 个实验元数据，0 断链、0 缺失仓库锚点。未运行 pytest、Ruff、mypy、前端 lint/build。
4. **科学计算影响**：仅纠正文档数值；未修改计算代码、原始数据、公式或算法。
5. **已知问题与未运行项**：文档修正提交 `839ae59` 已推送；其 CI #34 因随后同步 main 而在过滤全量测试完成前取消。同步后的当前 head 为 `ab84d8d`，CI #35 的前端、Python 3.12/3.13 作业均 success，`full` 按工作流配置 skipped。GitHub 正式 review 列表仍为空。
6. **下一步建议**：保持 PR #11 open、未合并，等待 GitHub 正式 review 和用户既有合并指示；逆向速率实现继续等待来源物理审议。

## 2026-12-08 EEDF 正向分支同步当前 main

1. **实际修改的文件**：merge commit `ab84d8d` 将当前 `origin/main@814002c` 同步到 `feat/m2-eedf-rates`，引入 24 个上游文档/校验文件；本记录追加于 `tasks/todo.md`。没有改动 EEDF 运行时代码或物理模型。
2. **已实现与已验证**：EEDF 分支现以 `814002c` 为祖先；远端比较为 ahead 7、behind 0。阈值差值文档已更正并经独立只读复核；PR #11 仍 open、Ready for review、未合并。
3. **命令与结果**：`git fetch origin main`、`git merge --no-edit origin/main` 无冲突；`git diff --check origin/main...HEAD` 退出码 0；当前分支 `docs/textbook/verify_textbook.py` 通过（23 份核心 Markdown、18 个实验元数据、0 断链/缺失锚点）。CI #35（head `ab84d8d`）前端、Python 3.12、Python 3.13 均 success；`full` job 按配置 skipped。未本地运行 pytest、Ruff、mypy。
4. **科学计算影响**：无。仅同步主干文档/Markdown 校验和修正文档事实；未改公式、算法、数据或计算代码。
5. **已知问题与未运行项**：GitHub 正式 review 列表为空；CI #34 在新 head 推送后取消，完整过滤套件结果由 #35 提供。逆过程阈值物理口径仍未获人工审议，逆率未实现。
6. **下一步建议**：维持 PR 未合并，等待正式审查；按用户既有指示不擅自合并。逆过程继续停在来源/物理证据审查门。

## 2026-12-08 下一科研构建准备：M2 广义 EEDF 逆过程门

1. **实际修改的文件**
   - 本准备分支仅追加 `tasks/plan.md` 与本记录；新分支 `feat/m2-eedf-reverse-rates` 从 EEDF 分支 `486e55c` 创建。父分支 PR #11 保持草稿且未合并。
2. **已完成与待执行**
   - 已形成逆截面/速率、Maxwellian 极限校验、显式 EEDF CR 网络三阶段计划。公式候选为 Klein–Rosseland 微观可逆关系，并记录 DOI、单位、统计权重与状态分辨适用条件。
   - 当前待执行第一门是逐通道审计来源名义阈值和精确原子能隙；在该门通过前，不实现反向数值算法或网络装配。
3. **实际检查与结果**
   - 在 EEDF 父工作树只读调用 `M2SimulatorService._load_public_inputs()`，装载并核对清单来源哈希，确认通道数 14/34/6。
   - 名义阈值与原子能隙最大绝对差：ground `0.001143870 eV`，stepwise `0.000497370 eV`，mixing `0.000521560 eV`。
   - Ground 14/14 个来源阈值低于原子能隙，且截面在能隙处为正；stepwise 为 22/34 个阈值高于能隙、12 个能隙处截面为正；mixing 为 5/6 个阈值高于能隙、1 个能隙处截面为正。
   - 这些是当前本地原始文件支持的模拟输入盘点，不是实测数据或新的速率计算。新准备分支没有本机 raw/report 文件；未在该分支运行测试。
4. **对科学计算的影响**
   - 无。本准备提交只增加计划和门槛，不修改 `src/arspectwin`、backend 运行代码、前端、公式或产物。
5. **已知问题与未运行项**
   - 来源阈值比精确能隙略高或略低，导致 Klein–Rosseland 逆截面低能端需确定一致的能量约定；不允许静默平移、外推或降低映射门槛。
   - EEDF 分支在同步当前 `main` 后的 PR CI 正在运行；未合并父分支。新分支缺失本机忽略的原始数据/报告，后续复验需以本机合法来源挂载或恢复，不得提交数据文件。
6. **下一步建议**
   - 先完成 54 通道能隙/来源阈值敏感性审计；给出逐通道支撑范围、E→0 行为及 Maxwellian 极限的独立数值对账方法，再开始反向率代码。不得提前接入完整 CR 或反演。


**收口复验（2026-12-08）**：EEDF 分支 GitHub Actions CI #29（head `486e55ce532615c56f4d11ddd22d6afe3c20bca1`）完成且 `success`：前端、Python 3.12 与 3.13 质量作业均通过，未过滤 `full` 作业按工作流配置跳过。PR #11 当前 Ready for review、open、`mergeable=true`、未合并；GitHub 正式 review 列表为空，独立只读审查结果记于 PR 描述。远端 `main@814002cc5f57b4498f2c9214b22e94d07b5c560b` 相对 head 分支分叉 3/3。此前暂不合并指示仍有效。

## 2026-12-08 EEDF PR 收尾状态与阈值来源语义审计

1. **实际修改的文件**
   - `tasks/plan.md`：修正 PR #11 状态并记录 LXCat 字段语义和 54 通道阈值/能隙审计结果。
   - `tasks/todo.md`：追加本轮六项留痕与 54 通道审计结论。
   - 忽略产物 `reports/m2_eedf_threshold_audit_20261208.json`：54 行逐通道结果；SHA-256 `sha256:4f65f53370a1e49798d54c5849a1b4a7b8d84c7dba8dc1420cebecc5eab8095c`。
   - 忽略产物 `reports/m2_eedf_source_coverage_20261208.json`：46 对候选的覆盖集合、45 个原始过程与来源哈希；34 个 stepwise + 6 个 mixing 受支持、5 个阈值区间不受支持、1 个导出缺项；SHA-256 `sha256:5c99a8c8a85462158f917b53089e05956358443a5705c3a0e7b896bc17cd5d09`。
2. **已实现与已验证**
   - PR #11 已为 Ready for review、open、未合并；GitHub API 显示 `mergeable=true`。
   - 当前远端 `main@814002cc5f57b4498f2c9214b22e94d07b5c560b` 与 EEDF head `486e55ce532615c56f4d11ddd22d6afe3c20bca1` 分叉：head ahead 3、behind 3。CI #29 在 EEDF head 成功，未过滤 `full` job 按工作流配置跳过。
   - 独立只读审查记录于 PR 描述（Critical/Important/Minor 均 0）；GitHub 正式 review 列表为空。
   - 原始表在精确能隙处覆盖且插值为正：ground 14/14、stepwise 30/34、mixing 4/6；其余 6 个通道无能隙处数据，未外推。当前 EEDF 零起始约定在能隙处为正：14/14、12/34、1/6。21 个原始正值因零起始约定被置零；27 个正值按候选 Klein–Rosseland 关系产生 E→0 的 1/E 渐近项。
   - 六个未覆盖通道均为 `threshold > gap` 且原始网格首点等于名义阈值；文件位于上述本机忽略产物，所有来源文件哈希与 12 项来源绑定已复核。
   - 本地 NGFSRDW 日期化导出 COMMENT 指向 Gangwar 等（2012）RDW 数据。按 SHA-256 绑定的 `20261203` 文件比对实际映射的 40 个通道：31 个 PARAM 与论文表 I 三位小数能级差一致，9 个相差 0.001 eV（stepwise 25/34、mixing 6/6 一致）。40 对候选中 34 对映射且阈值区间受支持；5 个来源过程首采样点高于阈值 0.001 eV，按代码规则过滤，另 1s3→2p9 在导出中缺失。该结果与既有 34/40 覆盖一致；40/40 个 stepwise/mixing 已映射通道统计权重均与论文表 I 一致，Paschen/J/壳层标签一一对应。论文能级表只支持来源报告精度解释，不能验证未舍入阈值或近阈值截面。来源 [论文 DOI](https://doi.org/10.1063/1.3693043)。
3. **执行的命令与真实结果**
   - `git status --short --branch`：位于 `feat/m2-eedf-reverse-rates`；仅 `tasks/plan.md`、`tasks/todo.md` 为修改。
   - `git diff --check`：退出码 0。
   - GitHub PR 状态、PR reviews、workflow runs 与 `main...feat/m2-eedf-rates` 对比分别读得 Ready/open/未合并、无正式 review、CI #29 success、分叉 3/3。
   - PowerShell 调用项目 `.venv` Python 对本地日期化 NGFSRDW 导出和论文表 I 做只读逐通道比对：以审计报告绑定的 7 个 `20261203` 原始文件按哈希复核；40 个已映射通道中 31 个精确匹配、9 个相差 0.001 eV；5 个 stepwise 过程首采样点比阈值高 0.001 eV，按代码规则过滤；第六个缺口 1s3→2p9 不在导出中；未计算速率。
   - 生成忽略产物 `reports/m2_eedf_source_coverage_20261208.json`：46 个候选、45 个来源过程，状态数 40/5/1；7 个原始文件哈希匹配 threshold audit 绑定；文件 28,118 字节、SHA-256 `sha256:5c99a8c8a85462158f917b53089e05956358443a5705c3a0e7b896bc17cd5d09`，`git check-ignore -v` 确认为 `/reports/` 忽略。
   - `.venv/Scripts/python.exe -B -X utf8 docs/textbook/verify_textbook.py`：退出码 0，23 份核心 Markdown、18 个实验元数据通过，未执行实验；本轮未运行 pytest、Ruff 或 mypy。
4. **对科学计算的影响**
   - 来源格式与论文能级表已做只读对照；结果支持 PARAM 采用来源能级差且报告到约 0.001 eV，但未验证未舍入阈值或近阈值物理。未改动运行时代码、截面数据、物理公式、容差或数值算法；未生成逆截面或新速率。
5. **已知问题与未运行项**
   - PR #11 仍未合并；此前“暂不合并”约束仍在，等待用户是否授权同步/合并。
   - EEDF PR 分支落后当前 `main` 三个提交，虽当前 GitHub 报告可合并，仍需在集成前复核同步后的 CI。
   - NGFSRDW 与 mixing 清单仍为 `threshold_model_physically_validated: false`；尚无人工物理审查。本轮未计算逆截面/速率或 CR；零起始约定的 E→0 项仍需审查。
6. **下一步建议**
   - 在用户授权集成后同步 EEDF 分支至当前 `main` 并重跑 PR CI；未获授权前保留 Ready for review 状态。
   - 阈值数据与元数据审计已完成，首门状态更新为“物理判定待审议”；保持反向率实现暂停。待人工审查确认采用 NGFSRDW 名义损失或本地精确能隙作为可逆能量差，并量化影响；若无法验证未舍入阈值/近阈值截面则保留缺口，不平移或外推。

## 2026-12-08 EEDF 逆过程来源文献交叉核对

1. **实际修改的文件**：`tasks/plan.md`（增加来源语义与解析敏感性说明）；`tasks/todo.md`（记录本轮六项收尾）。未改运行时代码、公式、原始数据或清单。
2. **已实现的功能**：完成只读文献语义交叉核对；物理阈值判定未完成，逆过程实现保持暂停。
3. **命令与验证**：追加后执行 `git diff --check` 与 `docs/textbook/verify_textbook.py`；文档校验通过：23 份核心 Markdown、18 个实验元数据，0 个断链、0 个缺失仓库锚点，未执行实验；git diff --check 退出码 0。未运行 pytest、Ruff、mypy。
4. **科学计算影响**：无代码/数据影响。0.2 eV 下指数因子变化 0.574%、0.249%、0.261% 仅为解析敏感性诊断，不代表速率误差或上界。
5. **已知问题与未运行项**：公开来源只能确认阈值字段为名义能量损失及论文报告精度，不能决定未舍入阈值或近阈值截面物理；未计算逆截面、速率或 CR。EEDF 正向 PR #11 当前 head 为 `d61a6ff`，已同步当前 main；CI #35 success，CI #36（任务日志更新）success，前端、Python 3.12、Python 3.13 质量作业均通过，`full` 按配置 skipped；PR Ready for review、未合并，GitHub 正式 review 列表为空。
6. **下一步建议**：EEDF 正向 PR 保持未合并，后续文档增量需补独立审查；由来源/物理审查确认可逆能量差定义，或取得更高精度的来源能级/截面证据；审议闭合前不平移、不外推、不实现逆率。

## 2026-12-08 EEDF 逆过程原始论文阈值范围补充

1. **实际修改的文件**：仅追加 tasks/plan.md 与 tasks/todo.md；保留此前两文件已有未提交修改。
2. **已实现与已验证**：依据 Gangwar 等（2012）论文补记其激发积分阈值、Maxwellian 详细平衡去激发语境、作者对阈值范围补算的说明，以及 1s2/1s4→2p 高能拟合只适用于 ≥50 eV 的范围限制。该证据没有关闭未舍入能隙/近阈值物理审议门。
3. **执行命令与结果**：反向工作树没有本地 .venv，使用主工作树解释器执行反向分支脚本：.venv/Scripts/python.exe -B -X utf8 C:/Users/15418/.codex/worktrees/m2-eedf-reverse/ArSpecTwin/docs/textbook/verify_textbook.py，退出码 0（23 份核心 Markdown、18 个实验元数据、0 断链、0 缺失仓库锚点，未执行实验）；反向 worktree 的 git diff --check 退出码 0。论文原文交叉核对见 DOI 10.1063/1.3693043。
4. **科学计算影响**：无代码、数据、公式、数值算法或来源清单变化；未计算逆截面、逆速率或 CR。
5. **已知问题与未运行项**：论文近阈值信息仍不足以判断来源 PARAM 与本地精确原子能隙应如何作为非 Maxwellian 微观可逆能量差；人工物理审议未完成。
6. **下一步建议**：先完成文档检查；继续保持逆率实现暂停，待人工确认能量差口径或取得更高精度原始阈值/近阈值数据后再进入数值实现。


## 2026-12-08 NGFSRDW 近阈值适用性文献补充

1. **实际修改的文件**：tasks/plan.md、tasks/todo.md，仅追加证据边界与本轮留痕。
2. **已实现与已验证**：核对 LXCat 平台综述第 4.16 节，原文说明 NGFSRDW 截面总体合理准确，但阈值附近除外；这加强了近阈值形状不可直接视为已验证的结论。
3. **执行命令与结果**：reverse 工作树 `git diff --check` 退出码 0；使用主工作树解释器执行 `docs/textbook/verify_textbook.py`，通过：23 份核心 Markdown、18 个实验元数据、0 断链、0 缺失锚点，未执行实验。未运行 pytest、Ruff 或 mypy。
4. **科学计算影响**：没有改代码、数据、公式、清单或数值结果；不据该综述推定能隙口径、阈值修正或逆截面。
5. **已知问题与未运行项**：名义损失与精确能隙的裁决、近阈值截面的适用性仍未通过人工物理审议；未计算逆截面、逆速率、CR 或光谱。
6. **下一步建议**：保持逆率实现暂停；需要来源方给出可逆能量差定义，或取得适用于阈值区间的高精度原始数据并完成物理审查。
来源：[Pitchford 等，LXCat 平台综述（2017），第 4.16 节](https://doi.org/10.1002/ppap.201600098)。

## 2026-12-09 EEDF 逆碰撞截面与速率积分第 1–2 阶段实现（双口径显式参数化）

1. **实际修改的文件**
   - 新增 `src/arspectwin/kinetics/eedf_reverse.py`：实现 `klein_rosseland_cross_section`、`reverse_rate_from_eedf`、`parse_energy_gap_convention` 及 `EEDFReverseCrossSection`、`ElectronReverseRateAverage`。
   - 新增 `tests/test_eedf_reverse_rates.py`：覆盖三类通道点值公式、显式 `energy_gap_convention` 必填及边界拒绝、独立 $u=\sqrt{E}$ 高密梯形积分对账、Maxwellian 极限（精确与偏移阈值）详细平衡对账、非 Maxwellian 分布与 Maxwellian 详细平衡差异。
   - `tasks/todo.md`：追加本轮六项留痕。
2. **已实现的功能**
   - 依用户批准采用显式双口径参数化（`"atomic_gap"` 或 `"nominal_threshold"`，无默认值），不平移、不外推原始截面表；保留 `formula_version="klein_rosseland_v1"`、`source_cross_section_sha256`、`review_status="unreviewed"` 与 `simulation_assumption_only=True`。
   - 速率积分采用 $u=\sqrt{E}$ 变量代换与 4 点 Gauss–Legendre 分段求积，精确消去 $1/E$ 阈值奇异性并覆盖未覆盖高能尾部拒绝。
3. **执行的命令与真实结果**
   - `pytest -o addopts= --basetemp=D:\Dev\Projects\pytest-tmp-arspectwin-reverse tests/test_eedf_reverse_rates.py tests/test_electron_rate_average.py -q`：`35 passed in 1.20s`。
   - `ruff check src/arspectwin/kinetics/eedf_reverse.py tests/test_eedf_reverse_rates.py`：`All checks passed!`。
   - `mypy src/arspectwin/kinetics/eedf_reverse.py`：`Success: no issues found in 1 source file`。
   - `docs/textbook/verify_textbook.py` 与 `git diff --check`：见提交前检查。未运行全库 pytest 与 CR 网络装配（第 3 阶段）。
4. **对科学计算的影响**
   - 新增纯函数路径，未修改既有 `maxwellian_deexcitation_coefficient`、麦克斯韦网络或默认物理路径；全部输出标为 `unreviewed` / `simulation_assumption_only`。
5. **已知问题与未运行项**
   - 第 3 阶段（显式正逆 15 态 CR 网络装配）与第 4 阶段（工作台接入）尚未实现；本机若缺少 `data/raw/` 公开源文件，仍需挂接合法公开数据集或夹具进行全通道对账。
6. **下一步建议**
   - 进入第 3 阶段：在 `kinetics/` 新增显式接收 EEDF 正逆系数对的 15 态 CR 网络装配入口，检查列守恒、非负归一化与 Maxwellian 极限闭合。

## 2026-12-09 EEDF 正逆 CR 网络装配与工作台接入（第 3–4 阶段收尾）

1. **实际修改的文件**
   - 新增 `src/arspectwin/kinetics/eedf_network.py`、`tests/test_eedf_network.py`：实现 `build_eedf_collision_pairs`、`assemble_eedf_cr_network` 与 `solve_eedf_cr_network`，构造 15 态 139 过程闭式 CR 矩阵并校验列守恒（`<= 1e-14`）、非负归一化（`<= 1e-10`）与稳态相对残差（`<= 1e-10`）。
   - 修改 `src/arspectwin/kinetics/eedf_reverse.py`：`_resolve_process` 兼容不含基态的 14 激发态 `AtomicSnapshot`（回退至 `ar-i-ground` 储库）。
   - 修改 `backend/m2_eedf_rates.py`、`backend/m2_simulator.py`、`backend/routers/m2_simulator.py`：新增 `POST /api/m2/simulator/eedf-cr` 端点、`M2EEDFCRRequest` / `M2EEDFCRResponse` 及 `solve_eedf_cr_channels` 服务。
   - 修改 `frontend/src/components/M2EedfRates.tsx`：在保留前向速率诊断的基础上新增显式 `energy_gap_convention`（`atomic_gap` / `nominal_threshold`）与等离子体参数表单、正逆速率账本及 15 态布居只读展示。
   - 修改 `tests/test_backend_m2_simulator.py`：新增 `eedf-cr` 缺参/缺源拒绝测试与公开库求解测试（`local_raw_data` 标记）。
   - `tasks/todo.md`：追加本轮六项留痕。
2. **已实现的功能**
   - 第 3 阶段（15 态 139 过程显式正逆 CR 网络）与第 4 阶段（后端 API + React 工作台只读接入）全部完成；全部结果保持 `review_status="unreviewed"`、`simulation_assumption_only=True`、`experimental_validation=False`。
3. **执行的命令与真实结果**
   - `ruff check .`：`All checks passed!`。
   - `mypy src backend`：`Success: no issues found in 448 source files`。
   - `pytest`（`test_eedf_reverse_rates.py`、`test_eedf_network.py`、`test_electron_rate_average.py`、`test_backend_m2_simulator.py`）：`47 passed, 6 skipped, 1 warning in 3.60s`（6 skipped 为 worktree 无本地 `data/raw` 的 `local_raw_data` 用例）。
   - `pytest`（全部 `tests/test_backend_*.py` 19 个文件）：`81 passed, 10 skipped, 1 warning in 12.81s`。
   - 前端 `npm run lint`（`oxlint`）：`0 warnings, 0 errors`（30 文件）；`npm run build`（`tsc -b && vite build`）：`42 modules` 构建成功（211ms）。
   - `docs/textbook/verify_textbook.py`：`PASSED`（23 份核心 Markdown、18 个实验未执行、0 断链、0 缺失仓库锚点）；`git diff --check` 退出码 0。
4. **对科学计算的影响**
   - 保留既有 Maxwellian 参考网络与温度节点入口不变；新增的 EEDF CR 网络在合成 15 态 139 过程与 Maxwellian 分布极限下与独立 Maxwellian 详细平衡参考解逐态一致（`rtol=1e-5`）。
5. **已知问题与未运行项**
   - 本 worktree 无 `data/raw/`，故 6 条 `local_raw_data` 用例（含 `test_eedf_cr_solves_15_state_139_process_on_public_sources`）在 worktree 内跳过；待合并至主仓或挂载 `data/raw/` 后复跑实数校验。
   - 本分支尚未合并至 `main` 或推送远端。
6. **下一步建议**
   - 由用户决定是否将 `feat/m2-eedf-reverse-rates` 合并入 `main` 并在主仓（含本地 `data/raw/`）复跑 `arspectwin.verify` 与 `local_raw_data` 专项测试。


## 2026-12-10 V0.3 A–B 接管与依赖治理

1. 更新 AGENTS、现行状态、架构与任务入口，新增 V0.3 基线、领域标准、静态依赖与正演对照脚本。改动涉及动力学步进输入、仪器尾部比较、历史反演审计的兼容常量和公共路径校验。
2. 断开动力学到学习/门户、仪器到反演的工具依赖。基准的十包 SCC 分为六包和三包，显式包边 115 → 113，六个文件级分量仍在。兼容常量导入和冻结角色、路径、哈希格式保持一致。
3. `pytest --collect-only -q` 收集 3721 项。修改前定向 `pytest -q --tb=short --basetemp=<独占系统临时目录>` 314 passed、1 skipped（junction 创建权限）、1 warning。B 阶段 `pytest tests/test_stepwise_input.py tests/test_line_tail_comparison.py tests/test_m1_joint_backend_audit.py tests/test_m1_frozen_predictor.py tests/test_atomic_io.py -q` 58 passed。Ruff、教材检查和 `git -c core.whitespace=cr-at-eol diff --check` 通过。
4. 本轮保持计算公式、默认假设、算法、容差和冻结产物。保留两份本地 M2 历史报告绑定的 `atomic/io.py` 源码字节。预先建立五个公开输入重放对照。
5. 全库执行、源码身份跨机迁移、许可裁决及实测仍待验证。GitHub 仓库元数据为公开，当前 HEAD 的 push CI 查询为空。
6. 接续 C–D，先整合正演调用再迁移宽波段编排，用已捕获的数组、CSV 与校验结果复核。


## 2026-12-10 V0.3 C–G 正演、布居与实验边界

1. 新增 `simulate/{forward,m2_forward,broadband_forward,population}.py`，更新三条后端服务和宽波段测试。同步架构、ADR-0028、V0.3 实验交接、状态与任务入口。
2. 工作台三条正演经统一应用入口运行。M2 与宽波段计算段脱离后端，保留模型与落盘契约。布居读取接口区分选中上态相对分数及柱密度尺度、CR 体密度、吸收侧截断或 4s 覆盖。标定及外部接口准备已登记。
3. `python -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json` 完全匹配五个公开输入案例（58 个数组和宽波段 4 份 CSV）。后端 90 passed / 1 skipped；新增布居测试单独 1 passed / 8 deselected。OpenAPI JSON 基准与当前 SHA-256 一致。46 个旧运行通过独立校验，原 M1 半成品目录两版均拒绝读取。
4. 科学公式、默认假设、容差与数据字节继续沿用。布居视图属于结果解释。宽波段保持现有非自洽离子输入、吸收侧 4s 覆盖、截断配分函数和其他模拟条件。
5. 确认本机仅有标定占位文件。只读检查同级 `spectra-platform` 的 `2385b5b` 对象契约；交换字段及夹具验收已列明，双仓适配与实测仍待开展。
6. 接续 H，完成合并层验证、回环运行及较宽回归；科学审查和发布授权继续按单独任务登记。


## 2026-12-10 V0.3 H 阶段验收

1. 新增 [V0.3 交付](../docs/V03_DELIVERY.zh.md)，更新任务状态、文档索引、换机入口和依赖检查脚本。源码范围以本轮 A–G 记录和 `git status` 为准。
2. A–H 阶段工作包均达到本轮验收。依赖守卫确认三条已移除反向边，且正演计算包不导入 HTTP 后端。保留本地五案例重放摘要。
3. `python -m ruff check .`、`python -m mypy src backend`（454 文件）、`python -m pip check` 均通过。 `python -m arspectwin.verify`：后端 91 passed / 1 skipped，前端 lint/build 通过。定向 pytest 394 passed / 1 skipped / 0 failed / 0 error。实际启动 `arspec-web`，首页与四个状态接口返回 200，CLI 输出 0.2.0。文档检查和保留 CRLF 的 diff 检查通过。
4. 五个输入算例的 58 个数组逐字节一致。两份宽波段线账本和两份像素 CSV 相同。核对 46 个旧运行继续可验证。校准、盲测和物理门禁维持原有证据等级。
5. 一键验证第一次因环境变量分词损坏 Windows 临时路径出现 40 个 setup error，修正路径语法后通过。扩展过滤测试发现宿主长路径问题，四条旧门户 409 在基准复现；缩短临时路径后两文件 26 passed。较宽过滤复跑已越过失败区段，未执行至形成全组统计，未运行未过滤全库、覆盖率及远端 CI。当前接手分支 `codex/renew` / `620757d`，保留本轮未提交修改。
6. 优先推进谱与仪器边界、真实标定与共享光谱夹具、宽波段与 EEDF 物理假设审核。许可证与包元数据先请项目负责人裁决，再统一发布材料。


## 2026-12-10 V03-FWD 光谱与仪器依赖拆分

1. **改动**。新增应用模块 `src/arspectwin/forward.py`，在原 `spectra.forward` 留下延迟兼容导出。D6 运行、光谱预览和拟合调用新入口。更新依赖守卫、兼容测试、架构与任务记录。
2. **能力**。旧路径仍导出同一个 `forward_spectrum`、`ForwardResult` 和 `ForwardConservationAudit`。仅导入兼容模块时不会加载仪器或应用正演。静态审计分开报告兼容边。光谱退出原三包强连通分量，余实验与仪器双包环。
3. **验证**。`python -m pytest -q --basetemp=<独占目录> tests/test_forward_pipeline.py tests/test_unified_run.py tests/test_scan_acquisition.py tests/test_backend_run_paths.py tests/test_backend_hardening.py` 从 121 passed 到 122 passed，两次均无失败或跳过，均有一条 Starlette/httpx 弃用告警。同一固定种子的 `run.input.json`、`result.json`、`result.npz`、`manifest.json` 字节一致，旧 ZIP 可恢复同字节的四份产物及原回执。147 个本轮前已有的 D6 输出或恢复目录仍全部有效。预览及拟合各一次 HTTP 200，迁移前后响应体字节相同。`python -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json` 五组完全匹配。Ruff、mypy（455 个文件）、依赖守卫和文档检查通过。
4. **科学影响**。计算代码仅迁移位置，除模块说明外抽象语法树与基准相同。公式、数值默认值、执行次序、科学声明和产物模式继续沿用。新运行时间戳与其回执摘要按原规则生成。
5. **范围和状态**。未运行全库或远端 CI，实验与仪器之间还有双包环。本轮为 `codex/renew` / `620757d` 工作树改动，较本地 `origin/main` 引用领先 19 个提交。已清理独立探针临时目录和本轮生成的六个合成测试运行，复验 147 个既有 D6 目录。
6. **接续**。新调用优先从 `arspectwin.forward` 导入。后续可按架构记录评估实验预处理与仪器校准契约的边界。


## 2026-12-10 V03-CAL 实验预处理与仪器校准边界

1. **改动**。在 `experiment/calibration_request.py` 和 `instrument/experimental.py` 定义接收方的只读输入契约。在依赖审计中检查两条反向边，在定向测试中验证双方独立导入。更新架构、实验交接和任务状态。
2. **边界与兼容**。校准请求读取通用仪器的几何字段和精确配置哈希。仪器编译读取已对齐的实测校准、测量与预处理身份、坏像素和明确的暗扣状态。原 Python 函数、包级导入、CLI 与 EXP-AR API 继续走原业务入口。
3. **验证**。`python -m pytest -q --basetemp=<独占目录> tests/test_backend_experiment_interface.py tests/test_experiment_intake.py tests/test_experimental_observation_adapter.py tests/test_experimental_preprocessing.py tests/test_calibration.py tests/test_calibration_acquisition_request.py tests/test_experimental_instrument_context.py tests/test_experimental_likelihood.py tests/test_experimental_rehearsal_files.py tests/test_general_instrument.py` 由 103 项通过增至 105 项通过，零失败、零跳过，均有一条 Starlette/httpx 弃用告警。历史标定请求目录通过 CLI 复验，合成基线的三份请求文件、一份 EXP-AR 入库报告、三组正演试验及清单共 10 份文件逐字节一致。旧合成产物再次通过原验证器。`python -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json` 五组完全匹配。Ruff、mypy、依赖守卫与教材检查均通过。
4. **科学影响**。两处业务函数体的抽象语法树与基准一致，沿用原数值算法、文件身份与人工复核门禁。包级依赖边由 117 降至 115，实验与仪器双包环解除，另有六包强连通分量。
5. **范围与状态**。实际标定和实验验证仍待观测证据，全库与远端 CI 未运行。当前 `codex/renew` / `620757d`，工作树保留本轮变更，较本地 `origin/main` 引用领先 19 个提交。
6. **接续**。实验适配和校准编译仍使用现有入口。拟接入真实仪器时，按实验交接记录核对来源、误差与验收。

## 2026-12-10 V0.3 固化与 SR430 实测重放准备

1. **改动**。在 `codex/renew` 固化代码 `5409604` 与文档 `f43c3d3`，登记单仪器重放验收。只读核查同级采集项目的 811.531 nm Ar I 灯谱、快检、波长标定和两份暗测来源。原始输入及派生报告留在本地。
2. **实测证据**。61 个波长点合计 150,693 个计数。每点按 8 窗与 0.33554432 s 窗长回算，导出计数率与整数舍入一致。复得峰位 811.133 nm、峰位偏差 −0.398 nm、半高全宽 0.170 nm。波长表匹配采集指纹；快检当时登记的暗谱只覆盖 200–700 nm。稍晚的 700–900 nm 暗测有相同的光栅、狭缝和计数窗元数据，须单独审核其适用性。可复查散列、数据与重算口径见 `reports/v03-sr430-811-readiness/report.json` 和同目录的 `recheck.py`。
3. **验证**。`python -m arspectwin.verify` 通过，含 Ruff、mypy 455 个源文件、后端 92 项、前端 lint/build。依赖守卫通过，五组公开正演重放精确匹配。EXP-AR 接入与标定定向 105 项通过，自吸收与扫描定向 19 项通过。用相同源文件产生的两份核查 JSON 字节相同。
4. **科学影响**。灯谱重算复用采集项目的离线峰位算法，快检背景由谱翼估计。固定既有 811 nm 自吸收测试夹具的 400 K、0.05 m 和上能级布居，三档 4s 下能级密度对应积分出射比 0.978、0.799、0.253。该结果登记为假设敏感性，数据见 `reports/v03-sr430-811-readiness/v04-fixture-sensitivity.json`；实测报告中的模型计数残差待生成。
5. **范围和状态**。本机 Python 3.13 按 CI 标记的回归为 3342 通过、37 跳过、1 失败、345 过滤。失败用例 `test_capabilities_cannot_cross_namespaces[m2-configured]` 的回环连接收到 `WinError 10053`。覆盖率模式复跑两个相关门户测试文件，26 项全部通过。失败用例与相关门户模块在本轮基线提交间没有差异。远端 CI 与未过滤全量未运行。G2 的 811 nm 波长仍落在已验证域外，候选旧扫描的出口狭缝或计数判别阈值与灯扫不同。扫描观测尚需对应的只读引入路径、同域仪器线型和光谱响应、匹配暗测与独立等离子体观测。执行环境拦截本轮测试临时目录的递归清理，独占测试目录留在本地。
6. **接续**。先确定一个光栅与窄波段，冻结同一采集设置下的暗测、波长与线型标定、响应、样本和留出数据。按 [验收计划](plan.md#exp-ar-首次单仪器实测重放2026-12-10) 对齐扫描坐标、活时间与计数，写出可溯源的观测、预测和有符号残差。

## 2026-12-10 SR430 常规扫描导入与计数对账

1. **改动**。在实验层新增 SR430 只读加载器和原始计数比较，在 `arspec experiment` 增加检查与对账入口。按采集源码确认的九列格式和完整性尾注读取，逐点用实采窗口数复算活时间。
2. **能力**。核对扫描设置轴、光栅、逐点活时间和原始累计计数，验证预测及模型输入、采集配置、标定和评审文件的精确哈希。报告记录比较代码的文件摘要、预测声明的提交、逐点观测和预测以及有符号残差。合成用例覆盖错坐标、错活时间、计数率不符、饱和和来源变更。采集端品质标记随结果保留。
3. **验证**。实采 694–698、760–766、806–814 nm 三份常规扫描分别导入 41、61、81 点，累计分别为 19708、28402、181876 计数，原始 CSV 哈希由独立命令复核。报告留在 `reports/sr430-scan-intake-20261210/`。811.531 nm 快检入口因缺逐点实采窗口列明确阻塞。定向 pytest 90 项通过。一键验证的后端 92 项通过，前端 lint/build、Ruff、mypy（456 个源文件）、依赖守卫、五组正演字节对照和教材检查通过。
4. **科学影响**。比较使用包含暗计数的原始累计口径，残差为预测减观测；观测计数的泊松标准差取原始计数平方根。校准与模型预测由有来源的输入提供，现有正演、拟合和科学审批照常沿用。
5. **范围和状态**。实际预测残差待同域波长、仪器线型、响应、计数链、匹配暗测及独立放电观测。真实 CSV 已通过导入验证，残差闭环用合成输入验证。未执行远端 CI 或未过滤全量。当前任务从 `codex/renew` 的 `c7e5af2` 基线推进，正式报告仍待输入。
6. **接续**。锁定一种采集设置及一段波长，收齐并审查配套文件。实测比较沿用 [实验交接的两个入口](../docs/V03_EXPERIMENT_HANDOFF.zh.md#sr430-离线重放的输入约定)，由实际预测和留出观测生成可复核残差。

## 2026-12-11 Ar II 离子谱线项目启动

1. **改动**。在 `codex/renew` 固化 SR430 接入提交 `31a99fe`，新增 `scripts/run_ar_ii_reference.py` 并以 `9e3c398` 固定首个 Ar II 独立正演。登记 [项目启动基线](../docs/AR_II_PROJECT.zh.md) 和验收任务。
2. **能力**。只读核验 Ar II 原表的物种、版本、哈希与波长介质。针对 413.17232 nm 和 447.47591 nm 同上能级谱线，输出采样谱与逐线积分，保留源表、代码、假设及报告身份。
3. **验证**。`python -m scripts.run_ar_ii_reference reports/ar-ii-reference-20261211` 生成 JSON 和 NPZ，独立复跑两文件字节完全一致。复读谱数组积分与解析行积分一致，源表 80 个能级、296 条线，292 条观测位置和 4 条仅有 Ritz 位置。光子能量、自吸收及宽波段定向 pytest 36 项通过，Ruff 和 mypy（456 个源文件）通过。
4. **科学影响**。固定上能级柱密度、指定合成线宽和能级差光子能量约定，用数值和解析关系核对了光学薄谱线分支。短波线除以长波线的能量辐亮度比为 3.17437867，光子数比为 2.93103448。既有模块的物理默认值未改。
5. **范围和状态**。原子数据的人工审查与分发许可待确认；离子布居、输运、仪器和真实实验的验证尚待开展。SR430 实测计数残差仍待合格的标定与独立观测。本轮未运行远端 CI 或未过滤全量，生成的数值产物保留本地。
6. **接续**。下一工作包复核候选 Ar II 跃迁概率来源、能级指认和混线，再建立有来源的离子布居与电荷输入。实测沿用同配置标定与独立观测的验收路径。

## 2026-12-11 Ar II 原子数据复核与合成计数闭环

1. **改动**。在 `codex/renew` 的 `4dc7799` 基线上扩展 NIST 波长目录，保留缺失跃迁参数的记录。新增线表审查、给定 Ar II 布居与阵列传播脚本，配套合成输入和定向用例。
2. **能力**。两条参考线核对到 ASD 的 T926 与 L11520，跃迁概率与 1992 年汇编表 3 一致。混线审查保留 412.96820 nm 无 Einstein A 的邻线，统一空气介质后计算单位邻线积分串入。给定布居路径核对氩核与电荷账目，并将六条已收录分支送入阵列仪器。
3. **验证**。定向 pytest 160 项通过，含新目录对缺参行及哈希漂移的检查。五组旧正演逐字节对照通过。Ruff、mypy（456 个源文件）通过。源表审查 JSON、合成计数 JSON 与 NPZ 复跑逐字节一致，使用独立积分与计数换算复得预期总计数 77,738.49。产物位于 `reports/ar-ii-review-20261211/`。
4. **科学影响**。0.25 nm 高斯情景下，412.96820 nm 邻线约 22.7% 的积分串入 413.17232 nm 的一个 FWHM 宽窗口，实际串入仍需邻线辐亮度与标定线型。给定布居的收支和计数验证属于合成闭环，既有模型默认值照常使用。
5. **范围与状态**。已查阅 OPEN-ADAS 候选态列表，目标上能级尚不能唯一对应。通过导入并覆盖两线的旧宽扫为汞灯全谱，配套标定、计数链和独立放电数据仍待取得。远端 CI 与未过滤全量未运行。
6. **接续**。用有来源的态分辨布居或已审查速率完成真实工况预测，待匹配的标定与独立 Ar II 扫描齐备后完成 SR430 计数残差验收。证据要求及重放见 [Ar II 项目](../docs/AR_II_PROJECT.zh.md)。

## 2026-12-11 Ar I 与 Ar II 放电光谱模拟交付

1. **改动**。工作台入口更新为「Ar 放电光谱模拟」，在工况目录标明所需物种。新增 `scripts/run_ar_discharge.py`，复用现有宽波段服务和两套放电工况，按独立运行目录落盘。同步更新使用指南与任务状态。
2. **能力**。两份源表就绪后运行 200–1100 nm 混合谱，导出谱数组、逐线账本、探测器像素、请求、仪器配置和清单。批处理生成含产物验证结果的 `argon-discharge.json`。缺少 Ar II 时工作台显示依赖，批处理在创建目录前暂停。
3. **验证**。默认曝光工况 `93f31a2c2c26` 与 `7819f313157d`，短曝光工况 `6ed47c1eb766` 与 `a13eba903d9c` 各通过独立产物验证。每组 332 条 Ar I 和 296 条 Ar II。DCMS 在 217 µs、HiPIMS 峰值在 1.77 µs 时均无饱和。曝光前后光学数组完全相同，探测器线性期望计数按曝光成比例。结果在 `reports/ar-discharge-20261211/`。 `python -m arspectwin.verify` 的 Ruff、mypy（456 个源文件）、93 项后端测试、前端 lint 和构建通过。三个定向文件共 27 项通过，其中包含一键检查覆盖的用例。五组正演基准完全匹配。通过 HTTP 检查首页、构建资产、混合工况目录和 EXP-AR 状态。教材检查和差异检查通过。
4. **科学影响**。沿用给定工况的有效布居和视线正演。HiPIMS 工况是峰值快照。两套短曝光由给定探测器的线性期望峰值选择，物理及仪器默认值沿用原设定。四份产物都标为模拟，实验验证标记为 false。
5. **范围和状态**。本轮从 `codex/renew` 的 `660b20b` 推进。实测接口保留，真实放电实验尚无验收结果。远端 CI 和未过滤全量未运行。现有 Starlette/httpx 弃用提示仍出现。
6. **接续**。日常运行通过工作台或 [放电混合谱批处理](../docs/guide/ch07_workbench_reference.md#74-批量重放-ar-放电混合谱)。如开展独立实测，再使用原 EXP-AR 接口及对应配置下的标定和观测。

## 2026-12-11 V04-W0 接管和 V0.3 验收收口

1. **改动**。Codex（gpt-6.2-sol）在 `codex/v04-physics-instrument-diagnostics` 从 `0427d3b` 开发。更新 CI、工程配置测试、AGENTS.md、任务表及计划。对照原规约与现行标准，保留物理审批、资料与产物边界、行尾、质量检查、PR 及独立审查，并补明禁止强推和 main 走 PR。
2. **能力**。两个 Python 质量作业执行已有模块依赖审查，配置测试核查确切命令。状态统一使用标准中的 `DONE`，科学证据等级独立。
3. **验证**。`gh pr checks 15` 的两个 Python 质量作业与前端成功，[主线 CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/48692125732) 同样成功，手动全量作业跳过。`python -m scripts.audit_package_imports --check` 通过，实测 456 模块、115 条包边。`python -m pytest -q tests/test_engineering_configuration.py` 4 通过。设回环 `NO_PROXY` 并用独占临时目录后，`tests/test_configured_integration.py tests/test_configured_web.py` 26 通过。仅针对 `capabilities_cannot_cross_namespaces` 另做四次进程级复跑，每次 2 通过、7 过滤。`python -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json` 五组精确匹配，含 58 个数组、四份 CSV 和产物校验。
4. **科学影响**。V0.3 结果、默认值与冻结证据继续沿用。没有从 CI 推导科研等级。
5. **范围和未验证项**。历史 WinError 10053 为回环连接中止，出现在应用状态断言之前。本轮无代理复跑未复现，无法确定触发事件与根因。旧 HTTP 400 代理问题另有历史对照。新增依赖守卫只做了本机执行，新分支无远端 CI。标定目录仅有占位文件。
6. **接续**。依工作包计划推进 W1 与 W3。如果回环故障再现，记录失败的客户端请求阶段、对应服务端事件与代理绕过条件。

## 2026-12-11 V04-W1 布居契约与宽波段收支

1. **改动**。更新 `simulate/{population,forward,m2_forward,broadband_forward}.py`、布居测试及宽波段适配断言，同步架构、物理模型、项目状态和任务表。回滚限于这些文件的本片差异。
2. **能力**。三条原生正演的布居视图带模型及原子态空间，校验能级身份、非负和有限性、分数与已声明总量。提供逐态柱密度转换。宽波段分别记录电子、线谱及连续谱的离子体密度，不将缺失态视为零。
3. **验证**。修改前三条后端模块 30 通过。修改后 `python -m pytest -q tests/test_population_state.py tests/test_backend_broadband_ar_i.py tests/test_backend_m2_simulator.py tests/test_backend_m1_simulator.py tests/test_spectra_self_absorption.py tests/test_atomic_m1.py tests/test_atomic_cr_spectrum.py`（加独占 `--basetemp`）48 通过，1 条既有 Starlette/httpx 弃用提示。`python -m ruff check .`、`python -m mypy src backend`（456 个文件）通过。五组历史正演同一命令重放，精确匹配。
4. **科学影响**。在 `scripts/check_forward_replay.py` 的 Ar I/II 输入上，通过 `execute_forward(BroadbandForwardInput(...))` 对比 `boltzmann_lower_levels` 与 `explicit_4s_metastable_override`。净带电物种数密度差在仅电子和 Ar II 的假设下为 −1.0e19 m⁻³。4s 总量从 1.06329479e17 变为 1.5e17 m⁻³，最大线中心光学厚度从 1.53717 到 2.24360，积分出射辐亮度由 7401.7943 到 7166.8628 W m⁻² sr⁻¹。匹配上态柱密度相对差小于 1.8e−15。现有算法与默认值继续沿用。
5. **范围和未验证项**。该对照属于受控合成计算。完整物种、电荷闭合与真实粒子数仍需外部证据。全库、前端与新分支 CI 未运行。
6. **接续**。复用体密度契约审查 Ar II 外部布居。W3 先用可审计合成输入串接光谱、扫描仪器与原始计数对账。

## 2026-12-11 V04-W3 SR430 合成预测

1. **改动**。新增 `instrument/sr430.py`、`sr430_forward.py`、预测命令及测试。实验交接记录输入及使用方法。
2. **能力**。从传播后谱辐亮度生成 SR430 原始计数期望。合成光路、响应、暗计数、时窗和有效重复数与扫描对齐。配置、波段、来源哈希和合成评审可复验，输出兼容原计数对账。
3. **验证**。`python -m pytest -q tests/test_sr430_prediction.py tests/test_sr430_replay.py tests/test_scan_acquisition.py tests/test_backend_experiment_interface.py tests/test_engineering_configuration.py` 46 通过，1 条既有 Starlette/httpx 提示。测试包含非零正演到原始计数、零/暗计数、曝光缩放、配置不匹配、超域、哈希和拒绝真实请求。
4. **科学影响**。矩形通带、稳态源和线性计数泊松过程为合成模型。已有 SR430 比较契约仍输出其历史观测离散量。已知计数期望与额外噪声、死时间或标定不确定度分开处理。
5. **范围**。真实模式缺少可用标定和审批。未接入仪器控制，当前保留 EXP-AR 既有门禁。
6. **接续**。以 811 nm 同域标定、配置指纹与独立观测检验真实扫描。按文件撤回新生成器时，旧对账仍可使用既有预测。

## 2026-12-11 V04-W4 811 nm 仪器标定准备

1. **改动**。在实验交接追加标定采集计划、最小重复数建议、留出规则、清单字段与核验命令。
2. **能力**。对灯谱、历史暗谱与后续候选暗测进行只读来源对照。设计包含波长与线型、PMT、响应、计数链及跨会话漂移。
3. **验证**。再次调用历史 `reports/v03-sr430-811-readiness/recheck.py` 中的 `audit(Path("../spectro-acq"))`。峰位 811.132708 nm，偏移 −0.398292 nm，半高全宽 0.170210 nm。61 点累计 150,693。六项来源摘要相同，`py32/sp_worker.py` 摘要变化，所有灯谱与暗测统计段相同。后续暗测 201 点及 12 项配置匹配，不是原灯扫记录的激活暗谱。
4. **科学影响**。本轮证据属于既有观察复算，偏差原因待区分。200–700 nm 历史暗谱不能覆盖 811 nm。
5. **范围**。同配置真实标定和独立放电观测缺失，E4/E5 阻塞。未重新写入历史报告。
6. **接续**。负责人确认仪器配置、拟合前验收标准、场次和留出，再以 pending 清单完成入库审查。

## 2026-12-11 V04-W2 Ar II 外部布居与态对应

1. **改动**。增加 `simulate/ar_ii_population.py`、本地调度脚本和输入/收支测试。记录 NIST 与 OPEN-ADAS 的候选态证据。
2. **能力**。外部输入绑定已核对的原子快照和本地上游数据来源，显式传递一对一状态映射。部分布居与总离子密度、总氩与电荷分别验收，新入口复用薄谱和阵列仪器。
3. **验证**。`python -m pytest -q tests/test_ar_ii_reference_assays.py tests/test_population_state.py tests/test_atomic_cr_spectrum.py` 19 通过。同一 NIST 源及合成上态输入转换为新格式，5 个数组逐字节相同，6 条线积分相等，总期望计数 77738.48793087319，合成氩核、电荷残差均 0。
4. **科学影响**。新收支门禁用于声明为均匀且仅含中性 Ar、Ar II 和电子的输入。旧参考重放口径、源码及历史数据继续沿用。
5. **范围**。查阅两个 OPEN-ADAS ADF04 候选及使用条款。项目参考共享上态的精细结构对应尚无足够证据，缺少受审速率包，Ar II 动力学保持阻塞。未引入原始 ADF04 文件。
6. **接续**。有合资格数据时核对母项、J、能量和分支，审查速率适用域与电荷态耦合后再引入离子动力学。

## 2026-12-11 V04-W5 EEDF 光谱正演

1. **改动**。提取 M2 公共布居到谱和像素路径，M2 服务和路由新增 `eedf-spectrum`。新增解析线积分及不同分布谱形对照。
2. **能力**。54 对正逆速率、139 过程、15 态布居通过同一 M2 光学与阵列算子输出 29 线积分、期望计数及饱和掩码。保留原布居响应。
3. **验证**。`python -m pytest -q tests/test_backend_m2_simulator.py tests/test_eedf_reverse_rates.py tests/test_eedf_network.py tests/test_eedf_rate_bundle.py` 29 通过，1 条既有 Starlette/httpx 弃用提示。五组重放精确匹配。归一化、未覆盖尾、独立逆率积分和 Maxwellian 极限均有定向覆盖。
4. **科学影响**。固定 `atomic_gap` 的两种三角分布的归一化线谱 L2 差为 0.0733322，固定第一种分布切换两套能隙口径的差为 8.4464e−8。四组合成的布居归一化相对误差最大 2.63e−16，残差最大 6.77e−22，64 或 86 个饱和像素如实登记。
5. **范围**。仍为 `simulation_assumption_only`，近阈值适用性与具体非 Maxwellian 物理结论待审核。网格外概率门禁不能作为速率误差界。
6. **接续**。用有来源的 EEDF 和受审阈值再做工况对照。两种默认正演数值计算与既有接口继续沿用。

## 2026-12-11 V04-W6 数据交换

1. **改动**。新增 `experiment/spectra_object.py`、导入命令、三点夹具、跨仓核对脚本和拒绝测试。
2. **能力**。读取 `spectra-object/1` 和版本化交换剖面，核对并保留计数、处理强度、介质、曝光、时间、仪器、标定、掩码、不确定度、来源、父子身份与历史。
3. **验证**。`python -m pytest -q tests/test_spectra_object_import.py tests/test_experimental_observation_adapter.py tests/test_experiment_intake.py tests/test_sr430_replay.py` 40 通过。`python -B -m scripts.check_spectra_exchange ../spectra-platform` 3 点、19 字段一致。上游 `b6968d6` 报扩展未登记提醒，仍通过结构校验并保留扩展。
4. **科学影响**。坐标换成 SI，标准差换成同量方差，不重采样或重算原始计数。外部数据导入与 EXP-AR 审批分开。
5. **范围**。使用无受限数据的合成夹具，未写采集仓或预处理仓。真实生产端仍需配置同一版本的扩展及来源字段。
6. **接续**。将该剖面用于有权处理的同域验证资料，并按原实验合同审核。

## 2026-12-11 V04-W7 综合验证与交接

1. **改动**。完成 V0.4 交接报告、项目状态、架构、任务记录与使用入口，保留 Git 分支供独立审查。
2. **能力**。汇总全栈、科学数值、历史产物和交换逐点证据。依赖审查从 456 模块/115 包边到 460 模块/121 包边，无新增包级强连通分量。
3. **验证**。`python -m arspectwin.verify` 94 项后端通过，前端 lint/build、Ruff、mypy（460 个源码文件）通过。定向物理和工程检查 181 通过。五组、58 个数组及四份 CSV 精确匹配。使用 `validate_run_artifact` 只读检查 168 个本地完整 D6 目录，四份已登记的 DCMS/HiPIMS 产物由 `BroadbandArISimulatorService.validate` 通过。
4. **科学影响**。历史默认正演及证据继续使用原口径。新增合成能力为相应假设下的 E1–E3 验证。
5. **范围**。GitHub PR #15 和主线 `0427d3b` 常规 CI 通过，手动全量跳过。V0.4 本地分支没有远端 CI，未运行未过滤全库。实测标定、独立实验、Ar II 动力学与 EEDF 科学签署按任务表保留。环境策略拦截递归清理，本轮独占测试目录保留在系统临时目录和项目同级目录。
6. **接续**。入口、适用域、科学阻塞和审核顺序见 [V0.4 交接](../docs/V04_DELIVERY.zh.md)。

## 2026-12-11 Ar I / Ar II 波段扩展首轮

1. **改动**。Codex 桌面，宿主未暴露实际模型 ID。以 `1018e8f` 建立 `codex/ar-full-spectrum`，
   新增与 NIST 快照共用的源行分类、`scripts.run_ar_line_catalog`、定向测试及工作台操作指南。
2. **能力**。本地报告 `reports/ar-full-spectrum-20261211-02/` 逐行登记 2395 个线位。Ar I
   461 行中 428 条可计算，原波段外有 80 条空气线、16 条真空线；Ar II 1934 行中 296 条可计算。
   全部原波段 628 个跃迁 ID 与工作台一致。CSV 的 SHA-256 为
   `8e2dfb199e9f87c366043e78327745d8e25178d0b029aaabb80545fe462a6771`。
3. **命令与结果**。`ruff check .` 通过；`mypy src backend scripts/run_ar_line_catalog.py`
   通过，覆盖 461 文件；`pytest tests/test_ar_line_catalog.py tests/test_nist_parser.py tests/test_photon_energy_convention.py tests/test_backend_broadband_ar_i.py -q`
   147 通过，1 条 Starlette 既有警告；`python -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json`
   五组精确匹配；`python docs/textbook/verify_textbook.py` 通过。
4. **科学影响**。给定 0.9 eV 激发温度、Ar I 和 Ar II 数密度及视线长度的光学薄线积分算例。
   复用截断玻尔兹曼归一化与能级差光子能。空气与真空逐行声明，缺跃迁概率留空。原 200–1100 nm
   工作台、冻结数据和真实实验门禁保持原有契约。
5. **已知问题与未运行项**。NIST 两个官方域名的导出端点均返回 HTTP 403，本轮 Ar II 仍只有原波段。
   未建立两种物种的全真空导出覆盖结论，未验收扩展仪器配置、标定与真实观测；未运行全库 pytest。
6. **接续计划**。用两份独立、可核验的全真空 ASD 导出重跑逐线摘要，分开核对短波和长波的覆盖与
   无概率跃迁，再按探测器及光学系统的有效波段接入展宽和响应。可撤销本轮提交回滚，原始数据及本地
   计算报告保留在版本库之外。

## 2026-12-11 Ar 全谱线真空谱与像素预测

1. **改动**。Codex 桌面，宿主未暴露实际模型 ID。基于 `99180b3`，增加真空谱正演、薄谱批处理的
   真空配置输入、带源谱和像素数组的 NPZ 导出，以及双物种与错误介质测试。
2. **能力**。使用合成真空仪器，80–110 nm 的 6 条 Ar I 线生成 160 像素，2025–2405 nm 的 10 条
   Ar I 线生成 800 像素。短曝光均无饱和，峰值期望线性计数分别为 800.845 和 16631.698。
   真空窗口的源积分相对解析高斯误差分别为 1.51e-9 和 7.98e-6。产物在
   `reports/ar-full-spectrum-20261211-vacuum-short/{vuv,ir}-verified/`，源表、仪器和数组哈希核验通过。
3. **命令与结果**。`ruff check .` 通过；`mypy src backend scripts/run_ar_line_catalog.py`
   通过，462 文件；`pytest tests/test_ar_line_catalog.py tests/test_nist_parser.py tests/test_photon_energy_convention.py tests/test_backend_broadband_ar_i.py -q`
   150 通过，1 条既有 Starlette 警告；五组正演精确匹配；教材检查通过。
4. **科学影响**。复用热多普勒线型、谱坐标和仪器响应算子。仅新真空入口提高线心采样密度，并对照
   解析入窗积分。指定范围内按线中心选线，不外推响应，窗口外谱翼保留截断损失。
   本机两次短曝光使用 1e-8 s、0.01 s，属于数值算例。原工作台空气正演默认网格未变。
5. **已知问题与未运行项**。NIST 馆藏统计中 Ar I 461 行、428 行有跃迁概率，Ar II 2858 行、307 行
   有跃迁概率。本机 Ar II 仅 1934 行，按总数相差 924 行。修正真空及概率列查询参数后，官方导出
   仍返回 HTTP 403。Ar II 的真空紫外和红外数值验证仅有合成用例，未获得扩展源表或真实标定。
   未运行全库 pytest。
6. **接续计划**。取得两份可溯源的全真空导出，核验两端各自的线位和跃迁概率覆盖，再按设备有效响应
   复验整条链。旧提交和本地计算产物独立保留，新功能可撤销本轮提交回滚。

## 2026-12-11 Ar I / Ar II 全真空源表与扩展波段收口

1. **改动**。Codex 桌面，宿主未暴露实际模型 ID。以 `cd9a3f0` 为本轮基线，新增两份锁定清单、
   `--full-vacuum`、按真空波段的覆盖统计、45–7000 nm 合成模板与本地全谱验收测试。
2. **能力**。Windows 原生 `curl.exe` 从官方 NIST ASD 取回两份无波段限制的原始 TSV。
   核对馆藏总数及跃迁概率后，Ar I 为 461 行／428 条可计算，Ar II 为 2858 行／307 条可计算。
   45–7000 nm 全谱包含全部 735 条可计算线，计数数组长 4096，饱和 0，源谱积分相对解析误差
   1.67e-8。资产在 `reports/ar-full-spectrum-20261211-official/`。额外设窗在
   `reports/ar-full-spectrum-20261211-endpoints/`，45–200 nm 预测 6 条 Ar I 和 10 条 Ar II 线，
   6980–6990 nm 窗口预测 6985.274 nm Ar II 线，像素峰 6985.275 nm。
3. **命令与结果**。`scripts.run_ar_line_catalog --full-vacuum` 实跑，参数见工作台参考 §7.6；
   `ruff check .` 通过；`mypy src backend scripts/run_ar_line_catalog.py` 通过，462 文件；
   `pytest tests/test_ar_line_catalog.py tests/test_nist_parser.py tests/test_photon_energy_convention.py tests/test_backend_broadband_ar_i.py -q`
   151 通过、1 条既有 Starlette 警告；五组历史正演精确匹配；教材校验通过。全谱在
   `reports/ar-full-spectrum-20261211-official-replay/` 独立重跑，四份产物字节一致。
4. **科学影响**。短波与长波合计增加原数值区间外 107 条可计算线；其余 2584 行保留线位，
   不推测缺失的跃迁概率。输出为截断布居下的光学薄合成算例，模板响应及曝光只是计算设定。
5. **已知问题与未运行项**。目标设备跨波段光路、效率及实测计数待在独立实验流程验证。未运行全库
   pytest。原始 TSV 和计算目录留在本地；仓库只登记来源清单、代码、测试、合成模板及说明。
6. **接续计划**。软件侧可用当前命令复算两种电荷态全谱，后续需要具体设备时用同介质、已定标
   响应开展实验验收。撤销本轮提交可回退命令及清单，原始文件及本地报告独立保留。

## 2026-12-11 PR #16 独立审查 Required 修复

1. **改动**。以 PR #16 的 `d9bf688` 为基线，修复窄线源网格、真空线积分误差门槛、交换谱对象
   `semantic_tags` 保留，以及 NIST 全不完整跃迁账本输出。共享网格生成器保留原有默认去重和背景步长，
   新真空/M2 入口显式启用精细线芯与背景采样。
2. **能力**。EEDF 2001 点请求和 1 pm 线宽可解析至仪器像素；响应同时返回请求点数与实际解析网格点数。
   VUV 超窄线积分误差超过 0.1% 时明确拒绝，不生成误导性像素结果。只有线位、无完整跃迁的源表仍导出
   零计算线与缺失字段覆盖。导入输出保留合成测试标签。
3. **命令与结果**。定向 `pytest`（NIST、交换导入、Ar 全谱目录、宽波段后端、M2 后端）160 项通过，
   1 条既有 Starlette 弃用警告；Ruff 通过；mypy 462 个源文件通过；教材校验 23 篇核心文档、18 个实验，
   0 断链、0 缺锚。新增 46.1234567 nm、0.03 K 窄线回归通过。全库 pytest 未运行。
4. **科学影响**。修复网格无法解析线宽时仍返回结果的数值失真；仪器/物理公式未改。仅新增真空与 M2
   入口请求的自适应网格加密；共享生成器默认采样保持不变。合成谱和合成设备响应不构成实验验收。
5. **已知问题与未运行项**。新 SHA GitHub CI 已通过（Python 3.12/3.13、前端；full 按工作流条件跳过）；
   独立审查已完成（Critical 0、Required 0、
   Suggestion 1：建议后续量化粗细网格预测收敛）。未运行全库 pytest。设备跨波段实测标定、人工科学审批
   及许可证门禁仍独立适用。
6. **接续计划**。代码修复 `f0baf8d` 与审查记录 `e74f3bc` 已推送到 `codex/ar-full-spectrum`，PR #16
   已更新完整审查命令、结果和限制。执行已授权合并至 `main` 后删除任务分支。回滚仅需撤销修复提交，保留原始 TSV
   和本地报告。

## 2026-12-12 V0.5 统一正演与数值收敛

1. **改动**。Codex，模型 `gpt-6.2-sol`，宿主未给出更细版本。从 `005ce27` 创建
   `codex/v05-forward-engine`。恢复历史 Maxwellian M2 的源网格，新增 `SceneSpec` 和
   `execute_scene`，将目录加载、逐行覆盖、积分和真空选线迁入应用层。登记能力矩阵、架构和复现命令。
2. **能力**。M2、给定布居 Ar II 和真空目录共用场景入口、谱契约及阵列响应。受控真空等离子体
   复用已有物理展宽、连续谱与平板传输，并可分别读取本征和出射谱。基准记录 7 场景 × 5 网格的
   源积分、谱形、峰位、线比、像素计数与计算成本。
3. **命令与结果**。`python -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json`
   输出 `5 cases matched exactly`。依赖守卫、Ruff、mypy（含三个脚本共 466 文件）与
   `arspectwin.verify` 通过。定向测试 199 项和后端一键验证 94 项通过，各有一条既有 Starlette
   弃用警告，两组有重叠。全真空、短窗、长窗与主线旧脚本同输入比较，12 份文件 SHA-256 全匹配。
   Ar I / Ar II 旧空气源表的 332 / 296 个 ID 与工作台一致，两个真空原始表摘要匹配各自清单。
   具体命令和旧基线 CI 见 [V0.5 交付](../docs/V05_FORWARD_ENGINE.zh.md)。
4. **科学影响**。EUV、VUV、可见、近红外与中红外对照表明，积分精度不能代表谱形和像素精度。
   EEDF 1 pm 相对于 200001 请求点数的像素 L1 差异从 0.1183% 降至 0.0724%。近红外强翼
   量化了窗外线型贡献。该结论限于已登记合成案例及其响应模型，见 [数值证据](../docs/V05_GRID_BENCHMARK.zh.md)。
5. **已知问题与未运行项**。V0.5 分支的独立评审和远端 CI 尚待收口，本地筛选回归单独登记。
   真空散射、增益及 4s 覆盖不进入新场景。真实标定、Ar II 动力学、EEDF 审核、冻结证据身份、
   许可与放电实验仍分别阻塞。
6. **接续计划**。完成固定提交独立评审，按授权运行分支 CI，再进入阵列与扫描观测统一工作包。
   代码可按任务提交撤销。本地复验留在 `reports/v05-verified-vacuum-20261212-070947/`，
   相应基线、数值 JSON 和图稿独立保留在 `reports/`。

## 2026-12-12 V0.5 独立复核与冻结基线

1. **改动**。Codex，模型 `gpt-6.2-sol`。固定审查起点 `115bd52`。补上场景来源摘要、纯物种
   快照、计算域和入窗积分校验，记入 `61ad9c7`。筛选测试发现已冻结的 `contract_v2.py`
   字节发生变化，恢复 `005ce27` 版本，类型适配移入场景层。
2. **能力**。错误摘要、错误物种、重复能级、场景窗口覆盖不足及失真的真空线积分均有明确拒绝。
   平板模型预算计入两次逐线计算，窗口分区使用真实像素边界。
3. **命令与结果**。对 `61ad9c7` 的独立复核完成主要探针，审查者随后触及额度限制。探针中
   有效截断 Gaussian 捕获比例为 0.9542355056，积分误差 1.88e-8，161 像素分区重加的最大差
   为 3.61e-16。主线 `005ce27` 的独立 Git 归档重算，3 个窗口的 12 份产物 SHA-256
   精确匹配。恢复冻结文件后，包含绑定哈希的定向组 56 项通过，Ruff、mypy（462 个源文件）
   通过，五组历史正演精确匹配。冻结源码摘要为
   `62878a313f5d792ff0a5ecbfa70caa15fa35103e4aa7adfb95d58f194e3c5b57`。
4. **科学影响**。新真空等离子体场景对超过 0.1% 的限窗线积分差拒绝输出像素。历史谱契约、原始
   数据和冻结夹具沿用原字节。有限窗口观测的数值检验保持在其合成条件和已声明仪器域内。
5. **已知问题与未运行项**。第一次本机 CI 筛选有 3408 通过、37 跳过、347 过滤、2 失败。
   冻结源码绑定已恢复并通过原测试。另一项在 Windows 回环连接以 `WinError 10053` 中止，
   对应用例和服务与主线无差异，短组重跑 7 项通过。修复后本机筛选回归执行中。
   分支 GitHub CI 和远端写入等待授权。
6. **接续计划**。固定最终提交并补只读复审记录，依据筛选回归输出核对综合状态。基线归档算例
   保存在 `reports/v05-archive-vacuum-20261212-071632/`。

## 2026-12-12 V0.5 本地综合复验与交接

1. **改动**。开发为 Codex，模型 `gpt-6.2-sol`。冻结身份修复后代码经过全新 Codex 只读会话
   独立复审，固定在 `207ab843fe9abbd7f188a4837019d833e3ea1cef`。宿主未公布审查模型的独立版本。
2. **能力**。四种场景的摘要错配均被拒绝。真空场景也拒绝错物种、重复能级、窗口不足和极窄线失真。
   更新交付说明及 V05-04 至 V05-08 的验收路线。
3. **命令与结果**。复审 56 项定向通过，mypy（466 文件）、Ruff、依赖守卫和教材检查通过，
   五组历史正演精确匹配，7 场景 × 5 网格的数值字段精确重现。结论为 Critical 0、Required 0、
   Suggestion 1。恢复后的本机回归命令为
   `python -m pytest -q -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv"`，
   3409 通过、37 跳过、347 过滤、1 失败，耗时 1164.93 s。日志为
   `reports/v05-local-filtered-20261212-132719.log`。第一轮发现的冻结绑定用例和回环用例本轮均通过。
4. **科学影响**。独立复审确认原数据、五组历史正演和三个真空窗口的 12 份产物身份保持一致。
   整窗积分门槛约束的是总量。逐线、弱线比例及像素各自的验收见下一阶段计划。
5. **已知问题与未运行项**。覆盖筛选第二轮出现另一项旧 Windows 回环用例
   `tests/test_m2_platform.py::test_untrusted_mutations_cannot_start_jobs[headers1]` 的
   `WinError 10053`，相关测试和服务源码与 `005ce27` 无差异。按
   `python -m pytest -q tests/test_m2_platform.py tests/test_configured_web.py` 单独复跑 25 项均通过。
   V0.5 分支尚无 GitHub CI，
   主线历史 CI 仅用作基准。真实标定、实验、动力学及许可继续按原门禁管理。
6. **接续计划**。本地草稿 PR 说明为 `reports/v05-github-pr-draft.md`。获授权后推送 V0.5 分支并开
   草稿 PR，核对 Python 3.12、3.13、前端以及实际分支 CI。先结束核心验收，再启动 V05-04。

## 2026-12-12 V0.5 本地 Linux 复验

1. **改动**。新增本地 Linux 验收记录。隔离验证使用固定提交 `dc47f19`、Ubuntu 子系统和
   Python 3.13.18。工作区与受版本管理的配置未参与环境安装。
2. **能力**。在无本机原始表的 Linux 条件下执行 CI 使用的筛选标记及工程检查，并复跑受
   Windows 回环异常影响的配置门户和 M2 门户用例。
3. **命令与结果**。隔离 Git 归档中 `ruff check .`、`mypy src backend`（463 个文件）和
   `python -m scripts.audit_package_imports --check` 通过。与 CI 相同标记的 pytest 为
   3402 通过、41 跳过、347 过滤、3 失败（532.79 s）。三项失败均为归档缺少 Git 元数据时
   无法运行 `git check-ignore`。在带 Git 元数据的同提交浅克隆中执行
   `python -m pytest -q tests/test_engineering_configuration.py tests/test_m2_platform.py tests/test_configured_web.py`，
   29 项全部通过（11.11 s）。日志分别为 `reports/v05-linux-local-20261212-135040.log`
   和 `reports/v05-linux-git-20261212-204646.log`。
4. **科学影响**。补充平台兼容性验证。科学假设、源表、历史输出与精度门槛沿用原有记录。
5. **已知问题与未运行项**。Windows 回环连接中止未在两组 Linux 验证中复现。本地 Linux 未
   执行覆盖率、Python 3.12 或 GitHub Actions。归档筛选结果与浅克隆复验分别记录。
6. **接续计划**。本地工程测试和相关回环用例已复验，综合验收仍需分支 GitHub CI。待负责人
   授权后按现有草稿推送、开 PR 并读取对应提交的 CI 结果。

## 2026-12-12 V0.5 草稿 PR 与 GitHub CI

1. **改动**。负责人授权后推送 `codex/v05-forward-engine`，创建到 `main` 的
   [草稿 PR #17](https://github.com/linkeyFuns/ArSpecTwin/pull/17)。此次更新任务状态和交付证据。
2. **能力**。固定代码经过独立复审。M2、外部 Ar II、全真空目录和真空等离子体共用场景入口，
   已验证原有接口重放与定量合成基准。
3. **命令与结果**。`git ls-remote` 核对首次 CI 分支提交为
   `7fdd8bca3ac4a597a4e8569db3ffcdd6db18cd0f`。`gh pr checks 17` 与 `gh run view`
   确认 Python 3.12、3.13 和前端作业成功。两组 Python 作业均通过 Ruff、mypy、依赖守卫及
   后端测试（各 82 通过、12 跳过）。带覆盖率的筛选 pytest 结果如下。[GitHub CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/48978721863)

   - Python 3.12。3405 通过、41 跳过、347 排除、16 条警告，覆盖率 73%，耗时 1222.80 s。
   - Python 3.13。3405 通过、41 跳过、347 排除、16 条警告，覆盖率 73%，耗时 758.08 s。

4. **科学影响**。本轮远端验收针对软件和已登记的合成场景。科学模型和实验审批没有新的结论。
5. **已知问题与未运行项**。`full` 仅在手动触发时运行，本次按配置跳过。Windows 回环
   中止及其定向复跑保留在前两轮记录中。真实标定、独立实验、Ar II 动力学、EEDF 审核、冻结
   产物迁移和许可证继续登记。PR 保持草稿，等待负责人决定合并时机。
6. **接续计划**。V05-04 先对齐阵列像素与 SR430 扫描时间箱的观测契约，按既有合成回放
   核对各自坐标、单位和有效采集窗口。后续 PR 检查见草稿页。

## 2026-12-12 V0.5-B 接管与 V05-03B 分项精度

1. **改动**。V0.5-B 本地分支 `codex/v05-observation-lab` 从 `ce32500` 建立。PR #17
   草稿与主线 `005ce27` 均已核对。更新任务表、验收计划及网格基准。
2. **能力**。基准在同一 7 场景和 5 网格上给出独立逐线、弱线、线比、峰、FWHM、形状和计数
   证据。亚计数偏差保留绝对量，零分母及截断宽度用空值表达。
3. **命令与结果**。`gh pr view 17` 和 `gh run list` 确认基线 CI 通过。两份 NIST 真空源表的
   `Get-FileHash` 结果与清单一致。`pytest -q tests/test_spectral_grid_benchmark.py` 6 项通过，
   Ruff 和 `mypy src backend scripts/benchmark_spectral_grid.py`（464 文件）通过。执行原配置
   生成 [35 组数值报告](../docs/V05_GRID_BENCHMARK.zh.md#v05-03b-分项精度)。最细档可判定
   的 FWHM 相对差为 1.59e-4 至 5.48e-4。
4. **科学影响**。复用 Gaussian/Voigt 和阵列算子，分开表达合成采样误差与积分器参考误差估计。
   较 V0.5 的旧数值指标变化在 4.45e-16 内。整窗验收门槛及生产默认值沿用原口径。
5. **已知问题与未运行项**。主峰被窗口剪断的两例没有 FWHM。此次证据限于已配置合成场景。
   工作包定向测试已运行，V0.5-B 的综合回归、独立审查和对应 GitHub CI 待完成。
6. **接续计划**。V05-04A/04B 复用现有阵列和 SR430 采集契约，先拆出仪器独立的源谱阶段，
   再在同一出射谱上验证两类观测。可按工作包撤销提交。

## 2026-12-12 V05-04A 至 V05-04C 共用出射谱与有限窗口

1. **改动**。从原宽波段计算拆出可单独运行的真空源谱。增加两个原生观测适配、场景来源角色
   绑定及数值对照，交付说明见 [V0.5-B 观测](../docs/V05B_OBSERVATION.zh.md)。
2. **能力**。源谱和采集分别建模。数组保留各像素及质量掩码，扫描保留设定波长、时间箱和
   窗数。选线范围、源积分域、响应有效域及观测窗口可分别核对。
3. **命令与结果**。场景测试 5 通过。旧接口定向组 63 通过、1 既有弃用警告。
   `scripts.check_forward_replay` 五组精确匹配。冻结 `contract_v2.py` 的 Git blob 保持
   `7a450905fba892d1a7f920458a69256384c46160`。同一出射谱的合成扫描期望为
   1.4000146、21938.9534，信号率以独立分段解析积分核对。Ruff、mypy 与依赖守卫通过。
4. **科学影响**。保留原默认窗口选择和公式。新路径扩大源积分域时可观测窗外谱线贡献。
   Lorentz 面积与 Gaussian 边界例作解析对照，源节点分组在统一像素上验证线性加和。
5. **已知问题与未运行项**。扫描仍限合成稳态和线性域，按原门禁拒绝真实设备请求。
   全窗口字节级复验及工作台验收延后至综合检查。
6. **接续计划**。接入虚拟实验室、运行产物与来源导出，再做浏览器验证和独立审查。

## 2026-12-12 仓库整理（分支、临时目录与状态文档）

1. **改动**。保留 `main`、`codex/v05-forward-engine`（PR #17 草稿）和当前正在开发的
   `codex/v05-observation-lab`（不改动 Codex 未提交的 `V05-05A` 源码与前端文件）；
   归档 `docs/project_status.{zh,en}.md` 中 2026-10-28 旧正文至
   `docs/history/project_status_20261028.{zh,en}.md`；更新 `docs/project_status.{zh,en}.md`、
   `docs/ARCHITECTURE.en.md` 与 `docs/README.md`。
2. **能力**。消除历史分支堆积、根目录 `.coverage` 与过期 `runs/` 堆积，状态页与英文概览同步到
   2026-12-12（V0.5 / V0.5-B），历史旧状态原文完整归档可追溯。
3. **命令与结果**。
   - 分支清理：`git branch -d codex/renew feat/eedf-and-spectral-contracts-rollup` 与
     `git branch -D codex/v04-physics-instrument-diagnostics`（先以 `git diff 1018e8f main --stat`
     核实其 36 文件内容已全部合入 `main`）。
   - 本地临时残留清理：删除根目录 `.coverage`；清理 `runs/` 下 2026-12-12 之前的 182 个历史运行目录，
     保留当日 11 个运行目录；`reports/`、`data/`、`.venv` 与 `.venv-engineering-20261023` 原样保留。
   - 校验：`.venv\Scripts\python.exe docs/textbook/verify_textbook.py`（23 篇核心文档、18 实验、0 断链）、
     `ruff check .`（0 错）、`mypy src backend`（466 文件 0 问题）、
     `scripts/audit_package_imports.py --check`（466 模块、122 条包边、V0.3 边界通过）全部通过；
     变更文档内所有仓库相对链接均已核验存在（6 处 `../../reports/...` 为本地科研产物引用）。
4. **科学影响**。无。仅整理分支、本地过期临时运行目录与状态文档，未修改任何物理公式、数值算法、
   冻结契约、原始数据或科学门禁。
5. **已知问题与未运行项**。未修改许可证与版本元数据（`V03-REL`，须负责人决策）；未改动 Codex 正在
   开发的 `V05-05A` 代码，也未执行 `git commit` 或远端推送，以免混入未完成的 `V05-05A` 工作树；
   未运行前端构建与全量 `pytest`。
6. **接续计划**。继续在 `codex/v05-observation-lab` 完成 `V05-05A` 后端测试、全栈验证与浏览器验收，
   随后进入 `V05B-CI` 综合验收并按负责人确认的节奏合入 PR #17 / `main`。

## 2026-12-12 V05-05A 虚拟光谱实验室收口与多样化仪器参数接入

1. **改动**。扩展 `backend/scene_lab.py` 与 `frontend/src/components/SceneLab.tsx`，将底层
   `GeneralSpectrometerConfig` 与 `SR430Configuration` / `SR430SyntheticCalibration` 已支持的硬件参数
   全部参数化暴露，并在 `GET /api/scene-lab/status` 中提供 7 套典型仪器预设。新增便携与本机后端专项
   测试 `tests/test_backend_scene_lab.py`。更新 `TASKS.md`、`docs/V05B_OBSERVATION.zh.md`、
   `docs/project_status.{zh,en}.md`。
2. **能力**。虚拟光谱实验室面向 190–1150 nm 真空氩等离子体（截断 Boltzmann，可选 Ar II 与均匀平板
   自吸收），同一物理出射谱可一键切换 4 套阵列预设（通用中等分辨、便携光纤宽线型/倾斜响应、高分辨科研
   CCD、高增益门控 ICCD）和 3 套 SR430 扫描预设（标准扫描、高分辨窄缝多窗、宽通带含波长偏置），并可展开
   完整硬件参数（阵列：起止 FWHM、ILSF Lorentz 占比、起止相对响应、转换系数、暗计数率、读出噪声、满阱
   饱和、ADC 位深、非线性曲率、设备标识；SR430：光栅 1/2、入出射狭缝、时间零点、起止 PMT 量子效率、
   集光通量、透过率、波长偏置、暗计数率、线性计数率上限、设备标识），只需调参数即可映射真实仪器条件。
3. **命令与结果**。
   - `.venv\Scripts\python.exe -m arspectwin.verify` 通过：`ruff check .` 0 错、`mypy src backend`
     466 文件 0 问题、后端专项测试 `98 passed`（1 条既有 Starlette 弃用警告）、前端 `oxlint` 0 warning /
     0 error（31 文件）、`tsc -b && vite build` 成功。
   - V0.5-B 核心定向组（`test_scene_observation.py`、`test_spectral_grid_benchmark.py`、
     `test_ar_line_catalog.py`、`test_sr430_prediction.py`、`test_spectral_contract_v2.py`、
     `test_backend_scene_lab.py`）：`52 passed`（13.64 s）。
   - `.venv\Scripts\python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json`：
     `5 cases matched exactly`。
   - 冻结 `src/arspectwin/spectra/contract_v2.py` Git blob 保持
     `7a450905fba892d1a7f920458a69256384c46160`。
   - `scripts/audit_package_imports.py --check` 通过（466 模块、122 条包边，V0.3 边界通过）。
   - `docs/textbook/verify_textbook.py` 通过（23 篇核心文档、18 实验，0 断链、0 缺锚）。
4. **科学影响**。未修改任何底层物理公式、数值算法、容差、原始数据或冻结契约；仅将底层已验证的仪器硬件
   参数暴露至虚拟实验室并强化 SR430 波长偏置叠加通带的源域覆盖校验。全部输出继续标注
   `simulation_assumption_only`，不构成真实仪器标定或实验验收。
5. **已知问题与未运行项**。未运行全库筛选 `pytest`、独立只读审查会话、浏览器交互实测与远端 GitHub CI；
   本地修改尚未提交或推送（等待负责人确认提交切分与 PR #17 合并节奏）。`EXP-AR`、`V04-W2`、`V03-REL`
   等既有阻塞项保持独立。
6. **接续计划**。按负责人确认将本分支改动分批提交（文档整理 + `V05-05A`），完成 `V05B-CI` 独立复审与
   GitHub CI 验收，随后与 PR #17 一并合入 `main`。

## 2026-12-13 V0.5-B 独立审查整改与完整兼容性重放

1. **改动**。Codex 开发，本会话宿主未公开实际模型版本。由全新只读 Codex 会话审查
   `adaabc182e754b743e31997f3f4489d5e2705402`，审查模型 ID 同样未公开。保留独立仪器
   参数和源采样，修正选线域、边界参考、SR430 时间坐标和端点舍入、空白配置及产物校验。
2. **能力**。切换预设保留源参数。真空选线覆盖输入域两端。扫描拒绝无法表示的时间箱，
   在浮点舍入内接纳相切通带。导出链接验证请求、清单和结果；新运行凭据有内容摘要。
   既有 `scene-lab/1` 保存其原清单与格式。
3. **命令与结果**。`pytest -q` 定向组（`scene_observation`、`spectral_grid_benchmark`、
   `ar_line_catalog`、`sr430_prediction`、`sr430_replay`、`spectral_contract_v2` 和
   `backend_scene_lab`）74 通过、1 条既有 Starlette 弃用警告。Ruff、mypy（含基准 467 文件）、
   教材、依赖守卫和前端 lint/build 通过。此前一键验证 98 项后端测试通过。
   浏览器阵列和 SR430 窄通带运行 `f2addf75c30c`、`9164faa479e4`，各 4388 点，共用
   出射谱摘要 `sha256:f2dfc0286786e1d3b382cf1a676c18457048639a8daad1620eba6620bdbd2aaf`。
   下载返回 200、越界通带返回 422。五组重放全匹配。复算
   `reports/v05b-vacuum-20261213-043337/` 的三个窗口，12 份产物匹配旧记录 SHA-256。
   冻结谱契约 Git blob 为 `7a450905fba892d1a7f920458a69256384c46160`。
4. **科学影响**。SR430 的光栅/狭缝用于标识，通带、传输和 QE 单独声明。新增稳定尾部参考
   用互补误差函数对照 7.50–7.51 及 8.10–8.11 个 Gaussian 标准差处的有限窗面积。
   旧仪器入口使用原有限窗口和积分习惯。模拟器输出属于合成预测。
5. **已知问题与未运行项**。首次独立审查 0 Critical、8 Required、1 Suggestion。必改项涉及
   预设重置、仪器语义、选线两端、空白配置、时间箱重合、Gaussian 深尾、SR430 相切和产物校验。
   建议项为提示线性期望与量化计数的区别，已补说明。固定整改提交复核和 GitHub CI 待完成。
6. **接续计划**。在干净提交复核整改结果与前端实跑，按负责人授权开草稿 PR 并核对对应 CI。
   PR #17 保持草稿。实验标定、实测、动力学和许可仍独立管理。

## 2026-12-13 V0.5-B 固定提交复核与浏览器实跑

1. **改动**。代码修复固定于 `3ec2c031e61122e7a95d8ef003dfbd2e55da41a2`。独立复审沿用
   全新只读 Codex 会话，宿主未暴露独立实际模型版本。修正报告中最细网格与全矩阵最大像素
   偏差的适用范围。
2. **能力**。入口验收含气体密度与均匀平板、Ar I + Ar II、阵列和扫描、正式的导出摘要链。
   预设切换保留源样本和摘要。曾生成的 `scene-lab/1` 导出仍可读取。
3. **命令与结果**。`python -m arspectwin.verify` 的 102 项后端用例通过，1 条既有
   Starlette 弃用警告，前端 lint、TypeScript 和 Vite 通过。74 项综合定向组通过。
   独立复审的 58 项定向、Ruff、mypy（467 文件）、依赖守卫、教材和独立前端构建均通过。
   五组历史重放精确匹配；三个真空窗口的 12 份产物哈希一致；冻结源码 Git blob
   `7a450905fba892d1a7f920458a69256384c46160`。实谱 1108.19 nm 计算返回 200。
   浏览器混合场景运行 `dc8f8a674c1f`（SR430，121 点）和 `08b5ae4dddfc`（阵列，256 像素），
   两次均输出 7483 源点、9 条 Ar I 与 18 条 Ar II，共同出射谱摘要为
   `sha256:0bed0c89c223f373b9eeda4775baa0da4bb9cc28cacf716692deebd14e8fc3fd`。
   实测两个运行的三份下载均返回 200，非法通带返回 422，浏览器无控制台错误。
4. **科学影响**。独立审查确认 8 项原必改和 1 项文档勘误均闭环。最终 Critical 0、Required 0、
   Suggestion 0。已验收工况不改动旧冻结源码、旧计算习惯以及科学结论等级。
5. **已知问题与未运行项**。当前 V0.5-B 分支的 GitHub PR 和工作流尚待负责人授权触发。
   PR #17 的 `ce32500` CI 仅证明上一阶段基线。远端全量 workflow_dispatch 与需真实实验
   产物的用例本轮尚未运行。
6. **接续计划**。取得授权后推送整改及记录，按堆叠草稿 PR 流程运行并核对实际 CI。原数据、
   基准报告及运行实例留在本机路径。

## 2026-12-13 V0.5-B PR 与 GitHub CI 收口

1. **改动**。在 `codex/v05-observation-lab` 推送固定复审及 CI 修复提交，开 PR #18。首轮 CI 发现
   场景状态缺失源诊断泄露临时绝对路径；提交 `2f22e67414e44bf8237553c982a58ff8b74b4deb`
   改为稳定仓库相对路径提示，并扩充对应断言。PR #17 已按原审查和 CI 证据先合入 `main`。
2. **能力**。数据缺失或校验失败时，`/api/scene-lab/status` 不返回宿主临时路径，继续说明可检查的
   仓库相对清单位置；阵列与 SR430 合成工作台契约保持不变。
3. **命令与结果**。定向缺失源测试 1 passed；后端专项 102 passed、1 条既有 Starlette 弃用警告；
   Ruff 变更文件通过；mypy 466 文件 0 问题。PR #18 CI 首轮因上述脱敏断言失败；修复头的
   [CI #49](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49064711354) 通过：Python 3.12
   `3423 passed, 41 skipped, 348 deselected, 16 warnings`；Python 3.13 同计数；前端 lint/build
   通过；`full` 作业按触发配置跳过。PR #17 合并提交 `84ffde66059c58a23ba894a90124bce79aed40eb`
   的[主线 CI #47](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49064291794) 通过：
   Python 3.12/3.13 各 `3405 passed, 41 skipped, 347 deselected, 16 warnings`，前端通过。
4. **科学影响**。只收紧诊断文本的主机路径脱敏；公式、数值算法、科学门槛、冻结源码和模拟假设均未改变。
   真实标定、独立实验与数据许可门禁仍独立。
5. **已知问题与未运行项**。独立复审固定头 `2f22e67` 为 Critical 0、Required 0、Suggestion 1；
   建议一般读盘错误与校验失败分开用词，当前安全诊断保持简洁。未运行全量 `workflow_dispatch`，
   以及需本地科研产物的用例。PR #18 的 GitHub CI 和主线 PR #17 合并后 CI 均已通过。
6. **接续计划**。合并 PR #18，核对合并后的 `main` 与主线 CI；ArSpecTwin V0.5-B 交付完成后，
   按 `TASKS.md` 进入后续延迟工作包。原始科研数据和 reports 保持本机独立存放。


## 2026-12-13 V0.6-A 统一动力学正演与科学诊断引擎（V06-00 至 V06-07）

1. **改动**。在任务分支 `arspectwin_v06_diagnostics_engine`（基线 `0445dad`）交付 V06-00 至 V06-07：
   - 修改 `src/arspectwin/simulate/m2_forward.py`、`src/arspectwin/simulate/scene.py`、`backend/scene_lab.py`（仅 4 行泛型收窄）；
   - 新增核心诊断模块 `src/arspectwin/infer/unified_problem.py`、`src/arspectwin/infer/line_identification.py`、`src/arspectwin/infer/scene_recovery.py`、`src/arspectwin/identifiability/scene_identifiability.py`、`src/arspectwin/infer/uncertainty.py`、`src/arspectwin/identifiability/experiment_design.py`；
   - 新增 6 份测试 `tests/test_v06_{m2_eedf_scenes,unified_inference_contract,line_identification,synthetic_recovery,identifiability_uncertainty,experiment_design}.py`；
   - 新增 [V06A_DIAGNOSTICS_ENGINE.zh.md](../docs/V06A_DIAGNOSTICS_ENGINE.zh.md)，更新 `TASKS.md`、`tasks/plan.md`、`README.md`、`docs/ARCHITECTURE.md`、`docs/project_status.{zh,en}.md`、`docs/V05_FORWARD_ENGINE.zh.md` 与 `docs/V05B_OBSERVATION.zh.md`。
2. **能力**。
   - **V06-01**：Maxwellian M2 与非 Maxwellian EEDF 15 态 CR 源谱与仪器观测真正解耦并接入 `SceneSpectrum` / `observe_scene`，同一不可变出射谱分别流向阵列与 SR430，保留双能隙口径、`unreviewed` 状态与旧 `M2ForwardInput` 兼容；拒绝平板吸收与多物种。
   - **V06-02 / V06-03**：统一反演契约区分正演身份、原生观测（保留 SR430 时间箱语义）、问题定义、求解结果与科学验证声明，复用 WLS/MAP/多初值并补齐原始计数 Poisson MLE/MAP；谱线识别复用 3319 源行 / 735 跃迁真空目录，支持非均匀网格峰检、跨介质/Observed-Ritz 匹配、缺 A 线识别候选、混叠与分支比。
   - **V06-04 至 V06-07**：打通光学薄 Ar I（阵列无噪/含噪掩码、低计数 SR430 Poisson MLE、$(n_\mathrm{Ar}, L)$ 不可辨识案例）与 M2 CR 合成反演闭环；边界安全局部 Fisher/SVD 诊断分离数据专用秩与 MAP 先验精度；六类可分离不确定度账本提供相关协方差 GLS 线性传播与播种 Monte Carlo 对照且缺失项严标 `unknown`；虚拟实验设计在同一合成状态下对比波段、分辨率、饱和、混线与 SR430 扫描信息量。
3. **命令与结果**。
   - 冻结 `src/arspectwin/spectra/contract_v2.py` Git blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。
   - `.venv/Scripts/python.exe -m ruff check .`：All checks passed。
   - `.venv/Scripts/python.exe -m mypy src backend`：Success: no issues found in 472 source files。
   - `.venv/Scripts/python.exe scripts/audit_package_imports.py --check`：`modules=472 package_edges=122`，V0.3 dependency boundaries passed（0 新增包边与包环）。
   - `.venv/Scripts/python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json`：`5 cases matched exactly.`。
   - `.venv/Scripts/python.exe docs/textbook/verify_textbook.py`：PASSED（23 core markdown files, 18 labs, 0 broken links, 0 missing repo anchors）。
   - 14 份定向回归（6 份 V0.6 专项 + `scene_observation`、`backend_scene_lab`、`eedf_network`、`eedf_reverse_rates`、`bounded_fit`、`sr430_prediction`、`spectral_contract_v2`、`ar_line_catalog`）：**`95 passed, 0 failed, 1 warning`**（1 条既有 Starlette 弃用警告；含真实 NIST 3319/735 源表与真实 NIST/LXCat M2+EEDF 场景测试）。
   - 独立只读代码审查（只读研究子智能体）：首轮 3 Critical / 11 Required 全部整改并补写回归测试，复审收敛至 **Critical 0、Required 0、Suggestion 3**。
4. **科学影响**。未修改任何已验证物理公式、默认网格、容差、冻结谱契约或实验门禁；软件正式版本保持 `0.2.0`。所有新增诊断、可辨识性、不确定度与虚拟实验设计均标明合成假设与局部性边界，不宣称真实仪器标定或实测参数验证；`experimental_validation=True` 严格要求观测与正演模型双侧已审。
5. **已知问题与未运行项**。未运行全库筛选 `pytest`（本轮验证覆盖 14 份核心定向回归共 95 项）、前端 `lint/build`（本轮未改动 `frontend/`）及远端 GitHub CI（尚未提交/推送，待负责人授权）；3 项独立复审非阻断建议（非均匀网格拉格朗日顶点相对中心平移防舍入、Gaussian 协方差白化辅助抽离、三项便携单元测试补充）留待后续迭代。既有科学阻塞项（Ar II 态分辨速率、自洽电离复合、EEDF 近阈值物理、真实 SR430 标定与 PMT 计数链、独立放电实测、HiPIMS 瞬态、B5 路径迁移、V03-REL 许可证）保持独立。
6. **接续计划**。待负责人审查工作树并授权提交/推送 PR、运行 GitHub CI 后，按 `TASKS.md` 与 `tasks/plan.md` 推进 V06-08 至 V06-11（多条件参数扫描与版本化合成数据集、分组留出与数据泄漏检查、统一诊断工作台及 HiPIMS 瞬态动力学预研）。


## 2026-12-13 V0.6-B 合成数据集、泄漏审计、统一诊断工作台与 HiPIMS 瞬态预研（V06-08 至 V06-11）

1. **改动**。在任务分支 `arspectwin_v06_diagnostics_engine`（接续已提交的 V0.6-A `3deab09` / `8585225`）交付 V06-08 至 V06-11：
   - 新增数据集与泄漏审计模块 `src/arspectwin/datasets/synthetic_sweep.py`、`src/arspectwin/datasets/leakage_audit.py`；
   - 新增动力学弛豫时间尺度分析模块 `src/arspectwin/kinetics/relaxation_timescales.py` 与预研报告 `docs/V06B_HIPIMS_TRANSIENT_PRESTUDY.zh.md`；
   - 新增诊断工作台薄后端 `backend/diagnostics_engine.py`、`backend/routers/diagnostics.py`（挂载于 `backend/main.py`）与前端组件 `frontend/src/components/DiagnosticsWorkbench.tsx`（接入 `frontend/src/App.tsx`，并在 `frontend/src/components/SpectrumChart.tsx` 增加可选对称负纵轴 `allowNegativeY` 支持白化残差展示）；
   - 新增 3 份专项测试 `tests/test_v06_synthetic_datasets.py`、`tests/test_v06_transient_timescales.py`、`tests/test_backend_diagnostics.py`；
   - 同步 `TASKS.md`、`tasks/plan.md`、`README.md`、`docs/ARCHITECTURE.md`、`docs/project_status.{zh,en}.md`、`docs/V06A_DIAGNOSTICS_ENGINE.zh.md` 及本记录。
2. **能力**。
   - **V06-08 / V06-09**：按唯一 `physical_group_id` 单次合成共享 `SceneSpectrum`，原样保留 `array_pixels` 与 `sr430_scan_bins`（含 `time_bin_edges_s`、`live_time_s`、`acquired_windows`），以规范小端长度前缀哈希绑定 `manifest.json` + `dataset.npz` 并原子落盘拒覆写；独立泄漏审计覆盖组重叠、出射谱重叠、近重复参数、观测数组内容重叠（直接重算活数组摘要）、组内参数不一致、空开发集与留出外推边界；采样模式强制显式唯一随机种子。
   - **V06-10**：通过 `/api/diagnostics/{status,identify-lines,synthetic-study,runs/{run_id}/artifacts/{name}}` 与 React「科学诊断引擎」面板统一展示观测/拟合谱、对称纵轴白化残差、局部 Fisher/SVD 相关性矩阵与最弱方向、六类可分离不确定度账本、虚拟实验设计对比与 3319/735 谱线识别结果；下载链路强制 `fullmatch`、符号链接/联接点拒绝与 `receipt.json` + `manifest.json` 双重 SHA-256 校验，前端零科学重算。
   - **V06-11**：对闭合齐次 Metzler 约化 CR 速率矩阵执行列守恒、Kosaraju 闭合连通分量与列均衡秩校验，精确输出特征值弛豫时间尺度、刚性比及隐式积分器建议，并联合评估脉冲时间尺度与 SR430 门控展宽对准稳态（QSS）近似的适用边界；明确区分稳态 SR430 分箱与真实时间分辨 HiPIMS 光谱，未建空壳瞬态求解器。
3. **命令与结果**。
   - 冻结 `src/arspectwin/spectra/contract_v2.py` Git blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。
   - `.venv/Scripts/python.exe -m arspectwin.verify`：全栈验证通过——`ruff check .` 0 错、`mypy src backend` 477 文件 0 问题、21 份后端测试 `105 passed, 1 warning`（既有 Starlette 弃用警告）、`oxlint` 32 文件 0 告警/0 错误、`tsc -b && vite build`（44 模块）通过。
   - `.venv/Scripts/python.exe scripts/audit_package_imports.py --check`：`modules=477 package_edges=123`，V0.3 dependency boundaries passed（0 禁止依赖边、0 新增包环）。
   - `.venv/Scripts/python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json`：`5 cases matched exactly.`。
   - `.venv/Scripts/python.exe docs/textbook/verify_textbook.py`：PASSED（23 core markdown files, 18 labs, 0 broken links, 0 missing repo anchors）；对 7 份本次编辑/新增 Markdown 直接运行 `check_markdown_file` 均返回 `[]`（0 GFM 公式/链接错误）。
   - V0.6-B 专项回归（`test_v06_synthetic_datasets.py`、`test_v06_transient_timescales.py`、`test_backend_diagnostics.py`）：`9 passed, 1 warning`；V0.6-A 6 份回归 `21 passed`（合计 30 项 V0.6 专项全通过）。
   - 独立只读代码审查（只读研究子智能体）：首轮 3 Critical / 8 Required / 4 Suggestion 整改后复审检出 1 项前端白化残差纵轴 Required（`R-NEW-1`）与 2 项 Suggestion，全部修复并复核收敛至 **Critical 0、Required 0、Suggestion 0（Approved）**。
4. **科学影响**。未修改任何已验证物理公式、默认网格、容差、冻结谱契约、历史正演或真实实验门禁；软件包版本元数据保持 `0.2.0`。合成扫描数据集、工作台诊断与 HiPIMS 弛豫诊断均标记 `E3` / `simulation_assumption_only` / `experimental_validation=false`，不宣称真实实验标定、实测参数验证或完整瞬态 CR 求解。
5. **已知问题与未运行项**。未运行全库筛选 `pytest` 与远端 GitHub CI（V0.6-B 尚未提交/推送，待负责人授权）；浏览器端人工点选未另行启动，前端由 `oxlint`、`tsc -b && vite build` 及 HTTP `TestClient` 覆盖。长期科学/工程阻塞项（Ar II 态分辨速率、Ar I/Ar II 自洽电离复合、EEDF 近阈值物理、真实 SR430 波长/线型标定与 PMT 计数链、独立放电实测、HiPIMS 瞬态实测与完整刚性 ODE 求解器、B5 路径迁移、V03-REL 许可证）维持独立门禁。
6. **接续计划**。待负责人审核 V0.6-B 工作树并授权本地提交、推送分支与创建 PR 运行 GitHub CI；后续按 V0.7 规划推进经审核的 HiPIMS 刚性 ODE 瞬态求解器与真实实验标定接入。


## 2026-12-13 阶段 A/B/C：V0.6 合入 main（PR #19）与 V0.7-B / V0.7-C 交付

1. **改动**。
   - **阶段 A**：在 `arspectwin_v06_diagnostics_engine` 创建 PR #19，CI #49090061934 全绿后以 `9adcb7c` 合入 `main`；基于 `origin/main` 切出任务分支 `arspectwin_v07_transient_and_n2`。
   - **阶段 B（V0.7-B）**：新增 `src/arspectwin/kinetics/transient_cr.py`、`src/arspectwin/simulate/transient_sr430.py` 与 `tests/test_v07_transient_cr_and_sr430.py`。
   - **阶段 C（V0.7-C）**：新增公开常数谱表 `configs/models/n2_sps_v0_minimal_v0.1.0.yaml`、`src/arspectwin/spectra/molecular_n2_sps.py` 与 `tests/test_v07_n2_sps_molecular_band.py`。
   - **文档同步**：新增 `docs/V07_TRANSIENT_AND_N2_SPS.zh.md`，同步 `TASKS.md`、`tasks/plan.md`、`docs/ARCHITECTURE.md`、`docs/project_status.{zh,en}.md`、`README.md` 与本记录。
2. **能力**。
   - **V0.7-B**：基于冻结 `assemble_temperature_node` 以显式辐射/电子碰撞过程组白名单无抵消分解 $\mathbf{M} _ \mathrm{rad} + n_e \mathbf{K}(T_e)$ ，采用 $1 / T_e$ Arrhenius 对数线性插值与对角重构保持 Metzler 非负与精确零列和；按驱动波形内部 $C^0$ 拐点分段调用 `Radau` / `BDF`（附精确解析 Jacobian、默认 `atol_rel=1e-16` 与分段致密输出守恒/非负硬门禁）防止跳过延迟短脉冲；`observe_transient_sr430` 复用 `atomic_cr_spectrum` 与 `predict_synthetic_sr430_counts` 执行有限门控 Gauss–Legendre 积分、触发延迟与 Gauss–Hermite 抖动卷积，并校验完整抖动门控边界与逐求积节点瞬时峰值计数率上限。
   - **V0.7-C**：核查 Huber–Herzberg / NIST WebBook 与 Gilmore et al. (1992) 公开常数并仅纳入直接核验的 $v'=0 \to v'' \in \{0, 1, 2\}$ 三带；实现 Hund (b) 自旋求和 Hönl–London 因子（精确满足 $2N'+1$ 求和规则）、同核 $^{14}\mathrm{N} _ 2$ 未分辨 $\Lambda$ 双重分裂均匀核自旋权重、完整收敛配分函数 $Q_\mathrm{rot}$ 归一化与尾部截断门禁、Voigt FWHM 网格分辨率门禁，产出不可变 `SpectrumV2` 直接接入既有阵列/SR430 观测及 V0.6 含噪 $T_\mathrm{rot}$ 反演与 Fisher 诊断。
3. **命令与结果**。
   - PR #19 GitHub Actions [CI #49090061934](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49090061934)：`frontend`（25s）、`quality (3.12)`（15m20s）、`quality (3.13)`（13m21s）全通过，`9adcb7c` 已合入 `main`。
   - 冻结 `src/arspectwin/spectra/contract_v2.py` Git blob 保持 `7a450905fba892d1a7f920458a69256384c46160`；`scripts.check_forward_replay` 五组历史正演 `5 cases matched exactly.`。
   - `.venv/Scripts/python.exe -m arspectwin.verify`：全栈验证通过（`ruff` 0 错、`mypy src backend` 480 文件 0 问题、21 份后端测试 `105 passed`、前端 `oxlint` 0 告警/0 错误、`tsc -b && vite build` 通过）。
   - `.venv/Scripts/python.exe scripts/audit_package_imports.py --check`：`modules=480 package_edges=123`，V0.3 dependency boundaries passed（0 新增包边、0 禁止依赖边、0 新增包环）。
   - `.venv/Scripts/python.exe docs/textbook/verify_textbook.py`：PASSED；全部 6 份新增/更新文档经 `check_markdown_file` 检查返回 0 错。
   - V0.7 专项测试（`test_v07_transient_cr_and_sr430.py`、`test_v07_n2_sps_molecular_band.py`）：`7 passed`（覆盖 2/15 态 `expm`、稳态极限、延迟 10 µs 短脉冲、Arrhenius 中点、门控越界、瞬时峰值超限、Hönl–London 求和规则、三带空气带头、双仪器兼容与含噪 $T_\mathrm{rot}$ 反演）。
   - 独立只读代码审查：首轮检出 3 Critical（驱动 $C^0$ 拐点跳脉冲、GL 内部节点漏检门控越界、`band_ids` 重复双计）、5 Required 与 4 Suggestion，全部整改并补写回归后复审收敛至 **Critical 0、Required 0（Approved）**。
4. **科学影响**。未改动任何已验证物理公式、默认网格、容差、冻结谱契约或真实实验门禁；软件包版本保持 `0.2.0`。V0.7-B 显式声明 4 项缺失瞬态物理（壁面扩散/淬灭、电离–复合、溅射金属冷却、气体稀薄化），V0.7-C 显式声明 Hund (b) 忽略自旋–轨道三重态分裂与 $v'=0$ 单振动级限制（不约束 $T_\mathrm{vib}$ ）；全部结果标为 `E2`/`E3`、`simulation_assumption_only=true`、`experimental_validation=false`。
5. **已知问题与未运行项**。V0.7 尚未触发远端 PR CI（即将推送开 PR 运行 Python 3.12 / 3.13 过滤全量套件与前端 CI）；N₂ $v' \ge 1$ 振动带与三重态精细结构留待后续独立核验原始文献后扩展；真实实验标定、独立放电实测与既定科学/许可阻塞项（`EXP-AR`、`V04-W2`、`EEDF-PHYS`、`B4/C751`、`B5`、`V03-REL`）维持独立门禁。
6. **接续计划**。提交并推送 `arspectwin_v07_transient_and_n2`，创建 PR 运行 GitHub Actions CI，待全绿后按授权合入 `main`；下一阶段等待真实实验标定与独立放电观测接入（V0.7-A）或推进 V0.8 物理约束学习域外评估。


## 2026-12-13 V0.7-D 科学验证、瞬态精度与多物种系统收敛（V07-D01 至 V07-D08）

1. **改动**。在基于 `main@041e35f`（PR #19 `9adcb7c`、PR #20 `041e35f`）的任务分支 `arspectwin_v07d_scientific_convergence` 完成 V07-D01 至 V07-D08：
   - 新增核心模块 `src/arspectwin/infer/validation_gate.py`、`src/arspectwin/spectra/molecular_n2_reference.py`、`src/arspectwin/simulate/multispecies_scene.py`、`src/arspectwin/infer/mismatch_diagnostics.py`、`src/arspectwin/experiment/v07a_sr430_protocol.py`（V07-A 可执行协议/分析器）与 `src/arspectwin/datasets/v08_ml_benchmark.py`（V0.8 八轴基准契约）；
   - 新增 8 份专项测试（6 份 `test_v07d_*.py` + `tests/test_v07a_experiment_readiness.py` + `tests/test_v08_ml_benchmark_prep.py`）；
   - 升级 `src/arspectwin/infer/unified_problem.py`（接入验证门禁、去重 Gaussian 白化）、`src/arspectwin/infer/line_identification.py`（中心化 Lagrange 峰位插值）、`src/arspectwin/kinetics/transient_cr.py`（暴露 `drive_knots_s` 与 `ode_step_times_s`）、`src/arspectwin/simulate/transient_sr430.py`（拐点切分自适应细分、有界连续峰值搜索、抖动尾截断与全协方差定律额外方差/箱间协方差）、`src/arspectwin/spectra/molecular_n2_sps.py` 与 `configs/models/n2_sps_v0_minimal_v0.1.0.yaml`（原文献表号/离心畸变审计与 `FWHM >= 0.25 nm` 适用域修正）；
   - 新增薄后端与模块化工作台 `backend/transient_molecular_workbench.py`、`backend/routers/transient_molecular.py`（挂载于 `backend/main.py`）与 `frontend/src/components/TransientMolecularWorkbench.tsx`（接入 `frontend/src/App.tsx`）；
   - 新增 6 份专项测试 `tests/test_v07d_validation_gate.py`、`tests/test_v07d_transient_precision.py`、`tests/test_v07d_n2_validation.py`、`tests/test_v07d_multispecies_ar_n2.py`、`tests/test_v07d_workbench_api.py`、`tests/test_v07d_model_mismatch.py`；
   - 新增 [V0.7-D 科学验证报告](docs/V07D_SCIENTIFIC_VALIDATION.zh.md)，同步 `TASKS.md`（映射 V05-08 → V07-C/D04/D05 并严格区分六类验证层级）、`tasks/plan.md`、`docs/ARCHITECTURE.md` 与本记录。
2. **能力**。
   - **V07-D02**：直接复用 EXP-AR `HumanReviewRecord` 与 `DatasetRole`，拒绝裸字符串审批声明，强校验磁盘审批文件 SHA-256、规范内容哈希、冻结评价协议、模型/代码版本/来源哈希、观测摘要、标定波段/介质/线性计数率域与独立留出角色；严格隔离 E4 标定与 E5/E6 独立实验验证。
   - **V07-D03**：实现双求解器（`Radau`/`BDF`）多工况瞬态收敛验证、节点间窄峰连续寻峰拦截（消除有限求积节点漏检盲区）与最大误差优先自适应细分，并量化高斯触发抖动尾截断（ $\mathrm{erfc}(x _ {\max})$ ）、逐触发超 Poisson 额外方差与箱间协方差。
   - **V07-D04 / V07-D05**：实现精确 $3 \times 3$ $^3\Pi _ {\mathrm{u}} \to {}^3\Pi _ {\mathrm{g}}$ 中间耦合三重态参考谱（Wigner 3-j 求和守恒 $< 10^{-12}$ 、 $A=0$ 精确坍缩至 Hund (b) $< 10^{-4}$ ），实测多分辨率跨模型 $T _ {\mathrm{rot}}$ 偏差并将 Hund (b) 适用域修正为 `FWHM >= 0.25 nm`；实现受控光学薄给定布居 Ar I + N₂ SPS 叠加场景、双仪器加和性与 357.66 nm 混线审计，显式拒绝自吸收与耦合动力学。
   - **V07-D06 / V07-D07 / V07-D08**：交付 `/api/workbench-v07/*` 与「瞬态与分子工作台」并在本地回环完成浏览器实跑 E2E；交付八轴模型失配拒诊判定器与隐匿型共线偏差实证；完成五模块工程复杂度审计，同步交付 V07-A（Andor+PMT+SR430，`BLOCKED`）实测方案契约与 V0.8 八项物理约束学习准入基准。
3. **命令与结果**。
   - 冻结 `src/arspectwin/spectra/contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`；`scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json` 返回 `5 cases matched exactly.`。
   - `.venv/Scripts/python.exe -m arspectwin.verify`：`Full-stack verification passed.`（`ruff check .` 0 错、`mypy src backend` 486 文件 0 问题、21 份后端测试 `105 passed`、`oxlint` 33 文件 0 告警/0 错、`tsc -b && vite build` 45 模块通过）。
   - `.venv/Scripts/python.exe scripts/audit_package_imports.py --check`：`modules=486 package_edges=123`，V0.3 dependency boundaries passed（0 新增包边、0 禁止边、0 新增模块环）。
   - V0.6 + V0.7 + V0.7-D 全部专项测试：`48 passed in 98.05s`（0 failed、0 skipped）。
   - 本地回环 `http://127.0.0.1:8017` 浏览器实跑 E2E（宿主机事实核验）：全部 4 项交互流程（N₂ 分子带/$T _ {\mathrm{rot}}$、Ar/N₂ 混合谱、HiPIMS 2-D SR430 热图与时间箱方差、未审核 EEDF 422 拦截）零未捕获控制台/JS 报错通过。
   - `docs/textbook/verify_textbook.py`：PASSED；全部 5 份新增/改动文档经 `check_markdown_file` 检查返回 0 错。
   - 独立只读代码审查（只读研究子智能体）：首轮检出 3 Critical（前端 422 数组报错崩溃、`calibration_max_linear_rate_counts_s` 缺原始计数时放行、`assess_diagnostic_reliability` 非有限残差与 `dof <= 0` 漏拦）与 5 Required（验证门禁 TOCTOU/原子写/模式守卫、自适应求积全局停止与工作量预算及抖动采样一致性、`molecular_n2_reference` 输入与分辨率门禁、工作台 422/JSON `inf`/占位哈希），全部整改并补写回归测试后复审收敛至 **Critical 0、Required 0（Approved）**。
4. **科学影响**。未改写任何已验证物理公式、默认网格、容差、冻结契约或实验审批规则；软件包版本元数据保持 `0.2.0`。实测修正了 N₂ Hund case (b) 最小模型的分辨率适用下界（由 0.10 nm 修正为 0.25 nm，因 0.10 nm 存在 +14.05% 系统正偏）。所有合成模块显式标注 `simulation_assumption_only=true`、`experimental_validation=false` 与缺失物理清单，未编造 $v' \ge 1$ 跃迁概率或真实实验数据。
5. **已知问题与未运行项**。已本地验收并完成独立只读复审（0 Critical / 0 Required）；因遵循 AGENTS.md §8 远端写入授权约束，尚未执行 `git push`、创建 PR 与触发远端 GitHub Actions CI（待负责人授权推送后即刻触发并盯守 CI）。真实实验标定与独立放电观测（V07-A / `EXP-AR`）因缺乏同配置实采数据继续保持 `BLOCKED`；既定长期科学/许可阻塞项（Ar II 态分辨动力学、EEDF 近阈值物理、`B4/C751`、`B5`、`V03-REL`）维持原门禁。
6. **接续计划**。待负责人授权推送 `arspectwin_v07d_scientific_convergence` 并开启 PR 运行 GitHub Actions CI；真实仪器标定数据（Andor + PMT + SR430）就绪后按 V07-A 与 V07-D02 审批门禁接入 E4/E5。


## 2026-12-14 V07-A Stage 0：真实 SR-500i + SR430 + R928 离线只读接入契约与实采核验

1. **改动**。在基于 `origin/main` `9294f8e`（PR #21 已合并，主线 CI `#49119451786` 通过）的任务分支 `arspectwin_v07a_stage0_sr430_intake` 完成 V07-A Stage 0（零硬件联机，本地实验室副本只读核验，零受限数据入库）：
   - 新增只读硬件档案 `configs/experiments/sr500i_sr430_r928_profile_v0.1.0.yaml`；
   - 新增只读适配与契约模块 `src/arspectwin/experiment/sr430_meta.py`、`src/arspectwin/experiment/sr430_time_resolved.py`；
   - 扩展 `src/arspectwin/experiment/v07a_sr430_protocol.py`、`src/arspectwin/experiment/sr430.py` 与 `src/arspectwin/sr430_forward.py`；
   - 新增 7 项可移植单元测试 `tests/test_v07a_stage0_sr430_adapters.py`；
   - 新增 [V07-A Stage 0 离线核验报告](docs/V07A_STAGE0_SR430_INTAKE.zh.md)，同步 `TASKS.md`、`tasks/plan.md`、`docs/ARCHITECTURE.md` 与本记录。
2. **能力**。
   - **主通道确立与物理约束**：确立接口 B（原生 SR430 9 列扫描 + 1024-bin 矩阵）+ V07-A 协议为主通道，明确排除 CCD 接口 C；登记 `SR-2357` 双光栅、R928 `[185, 900] nm` 硬截止（排除 `912.30 nm`）、出射狭缝机械刻度 `10`（未标定 µm）与滤光片轮 `> 600 nm` 长通二级滤光片槽位一致性核验门禁。
   - **`spectro-meta/1`、暗底与标定表只读适配**：`sr430_meta.py` 只读解析 `.meta.json`、合并/单光栅暗本底 CSV（禁非有限值与越域外推）及 `波长标定.json`（显式标注 `extrapolated`），`cross_check_scan_and_meta` 交叉核验光栅、窗口、起止波段、`nrec` 与内部 `bwth` 并输出未标定出射狭缝/本地高压/未标定触发抖动/缺腔压溯源告警。
   - **接口 B QC 豁免与显式相对形状模式**：`sr430.py` 逐点解析 `# qc_flags=wl:bits` 并将 `peak_bin >= 32767` 纳入不可豁免的饱和检测；新增 `SR430QCReviewWaiver`（强绑定 `observation_sha256`、带时区时间与位掩码覆盖，永不豁免饱和）；新增 `compare_sr430_relative_shape`（按 `live_time_s` 缩放速率基底并拟合单标量尺度，强制 `count_basis = "relative_shape_uncalibrated_etendue"`、`absolute_flux_calibrated = False`、`experimental_validation = False`）。
   - **1024-bin 时间分辨只读契约**：`sr430_time_resolved.py` 支持单波长波形与 2-D `(setpoints x n_bins)` 矩阵，强制单 bin `>= 32767` 饱和不可绕过、提供经验 Fano 因子（ $\mathrm{Var} / \mathrm{Mean}$ ）过离散审计、提供守恒门宽重分箱（默认拒绝 `< 100 µs`），并强制拒绝 Mode B 或未标定 Mode A 的物理 $t = 0$ 寿命声明。
3. **命令与结果**。
   - 冻结 `src/arspectwin/spectra/contract_v2.py` Git blob 保持 `7a450905fba892d1a7f920458a69256384c46160`；`scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json` 返回 `5 cases matched exactly.`。
   - `.venv/Scripts/python.exe scripts/audit_package_imports.py --check`：`modules=490 package_edges=123`，`V0.3 dependency boundaries passed.`（0 新增包边、0 禁止依赖边、0 新增模块环）。
   - 定向与回归测试（`test_v07a_stage0_sr430_adapters.py`、`test_v07a_experiment_readiness.py`、`test_sr430_prediction.py`、`test_sr430_replay.py`）：`35 passed`；全栈 `.venv/Scripts/python.exe -m arspectwin.verify` 通过（`ruff check .` 0 错、`mypy src backend` 490 文件 0 问题、105 项后端测试通过、前端 `oxlint` 0 告警/0 错、`tsc -b && vite build` 通过）。
   - 本机实采测试副本（`D:\下载\ArSpecTwin接口核查_测试资料_20261214`，严格只读零写入）端到端核验：11-20 实采 51 点 CSV（9 处位 1 翼部低计数，`sat=False`）与 `.meta.json` `consistent=True`；三份暗本底（701 点均值 `483.50 cps`、201 点 G2 `473.56 cps`）与 `波长标定.json`（G2 `811.531 nm` 准确标记 `extrapolated=True`）全部通过；11-20 Hg 365 nm 相对形状闭环无豁免拒诊、加位 1 豁免通过（双峰 `365.12 / 365.60 nm`，FWHM 约 `0.14 nm`）；`02_ArSpecTwin接入包` 通过 `inspect_experiment_intake`（`6/6`）并在 `assemble_experimental_observations(MACHINE_VALID)` 复现缺少 `pixel_index` 阻塞；V07-A 就绪门禁精准拦截 `700–912.3 nm` R928 截止超界与 7 项缺失标定。
   - `docs/textbook/verify_textbook.py`：PASSED；新增/更新文档 GFM 检查 0 错。
   - 独立只读代码审查（只读研究子智能体）：首轮检出 1 Critical（时间分辨单 bin 饱和校验与重分箱绕过）与 5 Required（扫描 CSV `peak_bin >= 32767` 与 `SR430Scan` QC 自洽、重分箱模型自校验、`cross_check_scan_and_meta` 波段/`nrec`/`bwth` 核对、暗底非有限波长防外推绕过、滤光片槽位一致性与截止区间校验），全部修复并补写回归后复审收敛至 **Critical 0、Required 0（Approved）**。
4. **科学影响**。未改写任何已验证物理公式、默认网格、容差、冻结谱契约或现有实验审批规则；软件包正式版本元数据保持 `0.2.0`。本阶段交付证据等级为 `E1`（硬件档案与离线只读解析/门禁），严格保持 `experimental_validation=false`、`absolute_flux_calibrated=false` 与 V07-A `status="BLOCKED"`，严禁将相对形状对比或离线解析宣称为 E4 标定或 E5 实验验证。
5. **已知问题与未运行项**。严格遵循 AGENTS.md §8 远端写入授权约束，本轮仅在本地分支 `arspectwin_v07a_stage0_sr430_intake` 完成提交，未执行 `git push` 或开启 PR；真实实验标定与独立放电实测（Stage 1–3：六孔滤光片轮登记与 `>= 600 nm` 长通滤光片验证、Ar 放电 G2 长波锚点、ND 线性上限、标准灯相对响应、Mode A 触发延迟/抖动与独立留出实测）仍待实验室联机补采，V07-A / `EXP-AR` 保持 `BLOCKED`。
6. **接续计划**。待负责人授权后推送 `arspectwin_v07a_stage0_sr430_intake` 开 PR 跑远端 CI 并合入 `main`；随后在实验室按 [Stage 0 报告](docs/V07A_STAGE0_SR430_INTAKE.zh.md) 第 4 节推进 Stage 1–3 真实标定与留出观测采集。


## 2026-12-14 V0.8 参数化虚拟仪器孪生（V08-A 至 V08-G）

1. **改动**。在基于 `origin/main` `cdb579e`（PR #22 已合并，主线 CI `#49230710760` 通过）的任务分支 `arspectwin_v08_virtual_instrument_twin` 交付 V08-A 至 V08-G：
   - 新增核心模块 `src/arspectwin/instrument/virtual_twin.py`、`src/arspectwin/simulate/virtual_observation.py`、`src/arspectwin/datasets/virtual_experiment_sweep.py`、`src/arspectwin/identifiability/virtual_instrument_sensitivity.py`，并扩展 `src/arspectwin/datasets/v08_ml_benchmark.py`；
   - 新增薄伴随服务 `backend/virtual_lab.py`，扩展 `backend/routers/scene_lab.py`；
   - 新增 `frontend/src/components/VirtualInstrumentLab.tsx` 并集成至 `frontend/src/components/SceneLab.tsx`（兼容 V0.5 归档模式）；
   - 新增 `tests/test_v08_virtual_instrument_twin.py` 与 `tests/test_backend_virtual_lab.py`；
   - 新增 [V0.8 虚拟仪器孪生报告](docs/V08_VIRTUAL_INSTRUMENT_TWIN.zh.md)，同步 `TASKS.md`、`docs/ROADMAP.md`、`docs/ARCHITECTURE.md`、`tasks/plan.md` 与本记录。
2. **能力**。
   - **V08-A/B/C**：建立版本化 `VirtualInstrumentConfig`（`ideal`/`parametric`/`calibrated`，5 类仪器，19 项 `TrackedParameter` 全覆盖溯源与禁 `bool` 强转）、能力分级与缺参降级门禁（含 PMT 降级光子辐亮度换算与对齐变量 FWHM）、路径 B 光栅物理推导（`physics_estimated`，不编造单色仪缺狭缝光通量）、可选 `sr500i_sr430_r928` 档案加载（保留 `exit_slit_um=unknown`）、严格稳态/瞬态隔离以及自适应网格与光电子级噪声放大的瞬态 ICCD 门控模型。
   - **V08-D**：交付 `/api/scene-lab/virtual/*` 与统一虚拟仪器工作台（支持关闭仪器直出物理谱、LRU 缓存复用源谱零重算动力学、快速/路径 B 光栅推导/JSON 导入保存与安全原子写入）。
   - **V08-E/F/G**：交付物理状态 × 虚拟仪器双轴批量扫描（单次物理合成复用与跨仪器分组泄漏拦截）、六类可执行虚拟仪器敏感性分析与仪器条件化 Ridge vs 仪器盲 Ridge vs 传统反演基准。
3. **命令与结果**。
   - 冻结 `src/arspectwin/spectra/contract_v2.py` blob 维持 `7a450905fba892d1a7f920458a69256384c46160`；`scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json` 返回 `5 cases matched exactly.`。
   - `scripts/audit_package_imports.py --check`：`modules=495 package_edges=125`、`V0.3 dependency boundaries passed.`（0 禁止边、0 新增包环）。
   - V0.8 核心/后端/兼容定向测试：`17 passed`；最终 `python -m arspectwin.verify` 全通过（`ruff` 0 错、`mypy src backend` 495 文件 0 问题、22 份后端测试 `107 passed`、前端 `oxlint` 34 文件 0 告警/0 错、`tsc -b && vite build` 46 模块通过）。
   - 本地回环 `http://127.0.0.1:8018` 浏览器真实交互 E2E：验证无仪器 N₂ SPS 源谱合成、参数化阵列观测、路径 B 光栅物理推导（`physics_estimated`）、关闭仪器降级 `ideal_physical_only` 并复用缓存源谱（`kinetics_recomputed=false`）及 JSON 配置保存，零未捕获控制台/JS/HTTP 错误。
   - `docs/textbook/verify_textbook.py` 与新增/变更文档 GFM 检查 0 错。
   - 独立只读代码审查（只读研究子智能体）：首轮检出 3 Critical 与 8 Required（ICCD 自适应网格、19 项参数全审计、合成算子严禁输出标定态、ICCD 电子学/噪声缩放、SR430 狭缝不编造、路径 B 单色仪光通量、符号与跨类互斥、`bool`/`NaN` 拦截、配置接口路径安全、降级光子换算与补测），全部修复并补写回归后复审收敛至 **0 Critical、0 Required（Approved）**。
4. **科学影响**。未修改任何已验证物理公式、默认网格、容差、冻结谱契约或现有实验审批规则；包版本元数据维持 `0.2.0`。合成虚拟观测算子严禁执行 `mode="calibrated"`，结果恒标 `calibrated_absolute_counts=False`、`simulation_assumption_only=True`、`experimental_validation=False`；V07-A Stage 1–3 保留为 `PAUSED / BLOCKED`，不伪造完成状态。
5. **已知问题与未运行项**。严格遵循 AGENTS.md §8 远端写入授权约束，本轮仅在本地分支 `arspectwin_v08_virtual_instrument_twin` 提交，尚未执行 `git push` 或开启 PR 触发远端 CI；ICCD 随机抽样的非线性曲率与完整 ADC 满阱映射记为后续细化项（不阻塞 V0.8）。
6. **接续计划**。待负责人授权推送 `arspectwin_v08_virtual_instrument_twin` 并创建 PR 跑 GitHub Actions CI；合并后可按需扩展真实标定算子接入或更多分子/瞬态参数化案例。

## 2026-12-14 V0.8-H 参数域与稳态响应核

1. **改动**。Codex `gpt-6.2-sol`，从 `main@7fb676c` 建立 `codex/v08-h-instrument-contracts`。在
   `instrument/virtual_twin.py`、`instrument/sr430.py` 和 `simulate/virtual_observation.py`
   增加单位、适用域及缺参保护，复用矩形通带积分。同步工作台的通带字段和几何推导入口。
2. **能力**。按输出路径登记参数用途。显式未知暗计数降级或拒绝。越界波段、错误单位和未实现的 ICCD
   非线性请求被拒绝。扫描相对形状与稳态计数使用同一通带、源网格和量子效率积分顺序。
3. **命令与结果**。基线 PR #23 合入 `7fb676c`，主线 [CI #62](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49243411387)
   成功。虚拟观测、后端、SR430 预测/重放、场景观测定向组 45 通过，含 1 条既有 Starlette 弃用警告。
   Ruff、mypy（495 文件）、依赖守卫（495 模块、125 包边）、教材校验、前端 lint/build 通过。五组历史
   正演精确匹配，冻结谱契约 Git blob 为 `7a450905fba892d1a7f920458a69256384c46160`。
4. **科学影响**。虚拟扫描光学预览改用矩形窗平均，相对形状使用完整通带积分。阵列相对响应加权顺序与
   完整计数的响应顺序一致。窄线光学窗和面积有解析对照，同源谱的相对扫描与扣暗信号率对账。
5. **已知问题与未运行项**。待独立复审、浏览器、任务分支 GitHub CI、混线及变分辨率专项。ICCD 瞬态
   门控精度和电子学仍由 H03 验收，硬件标定继续暂缓。
6. **接续计划**。补齐 H01/H02 审查与过渡工况，抽取可复用的瞬态求积核心，验证 ICCD 节点间窄峰。
   回滚按任务提交进行。科研运行目录单独保留。

## 2026-12-14 V0.8-H 独立审查整改与 ICCD 门积分

1. **改动**。独立只读 Codex 会话复核 `e815ad5`，审查模型版本未暴露。对能力降级、实际偏移域、
   扫描预览、响应端点、硬件通带来源和旧配置兼容的 7 项必改提出整改。共用既有瞬态 SR430 的
   拐点切分和自适应求积，使 ICCD 门积分有可检查的面板数和误差估计。
2. **能力**。扫描预览超域或超预算时仍可执行合法观测。旧配置的双曲线保留，扫描优先使用 QE。
   未知光学参数的能力评估与实际降级一致。ICCD 编号固定的窄脉冲可以通过共享求积积分。
3. **命令与结果**。独立审查基线 45 项通过，五组历史精确重放。独立混线扫描对照最大相对误差
   `3.70e-12`。阵列变宽双线对照的归一化形状最大绝对差 `5.29e-6`，像素积分最大相对差 `1.39e-5`。
   本轮含 V07-D 瞬态精度的定向组 51 项通过（1 条既有 Starlette 弃用警告），Ruff、mypy、依赖守卫、
   教材通过。前端 lint/build 与本地浏览器 81 点 N₂ 扫描、路径 B 通带写入通过，控制台无错误，
   测试服务已停止。冻结谱契约 blob 为 `7a450905fba892d1a7f920458a69256384c46160`。
4. **科学影响**。窄脉冲测试中原七点规则的采样值均为零，新门积分匹配三角脉冲解析面积。SR430
   保留原拐点及抖动处理，站点宽度依据仍为合成代理估计。
5. **已知问题与未运行项**。待整改固定提交复审、补充可移植混线和变宽对照、任务分支 GitHub CI。
   ICCD 峰值与完整读出链验收以及全物理模型工作台迁移仍在后续工作包。
6. **接续计划**。优先完成 H01/H02 的独立复验与 H03 读出链，再按计划接入其余源谱模型。回滚按任务
   提交执行，站点数据及实验状态继续由独立门禁管理。

## 2026-12-14 V0.8-H 变宽对照、ICCD 读出与 N₂ 参考谱

1. **改动**。以 `2373524` 为基线，补充变宽伪 Voigt 混线解析对照，重用 `instrument/general.py`
   的阵列读出链。`backend/virtual_lab.py` 与工作台接入现有 N₂ 三重态求解器和仪器适用性提示。
2. **能力**。ICCD 测量区分初级光电子、输出方差、饱和标记与量化读数。N₂ 的两条源谱共享原有
   阵列和扫描入口。工作台透传参数用途，本地实测高分辨率下的 Hund case (b) 精细结构提示。
3. **命令与结果**。V0.8 后端和核心、SR430 预测与重放、场景观测、V07-D 瞬态与 N₂ 定向组
   55 项通过，1 条既有 Starlette 弃用警告。Ruff、mypy（495 文件）、依赖守卫（125 包边）、
   前端 lint/build 通过。五组历史正演精确匹配。浏览器切换两类 N₂ 模型并运行观测，两个请求
   返回 200，控制台无错误，测试服务已停止。
4. **科学影响**。ICCD 波形积分和期望计数保留亮度、时间与增益关系。量化改为按满阱映射，非线性
   位于饱和之后。解析对照包含两条混线、变化的宽度、响应倾斜与分箱积分。三重态结果仍标 E2。
5. **已知问题与未运行项**。固定代码整改复审因独立会话额度中断，任务分支 CI 待运行。H03 还需
   瞬态峰值及门宽综合验证。非零 ICCD 抖动已测试为明确拒绝。其余模型和 H05–H08 验收待推进。
6. **接续计划**。按工作包复审当前改动，并复用已有 M2、EEDF、独立混合和瞬态算子接入统一工作台。
   回滚按独立提交执行，保留合成数据与冻结谱契约身份。

## 2026-12-14 V0.8-H 缓存一致性与波段复审整改

1. **改动**。独立只读会话审查 `7740a54`。修正缺失偏移时理想降级的波段检查，并按偏移后通带建立
   瞬态扫描源网格。虚拟工作台记录计算输入，拒绝旧缓存与修改后的参数配对。
2. **能力**。界面提示旧源谱对应上次输入，参数变动后禁用仪器复用，重新合成后恢复。带缓存和
   不匹配参数的 API 请求返回 422。偏移后同一物理通带的瞬态计数保持一致。
3. **命令与结果**。审查会话在 `7740a54` 核对 64 项定向用例、五组历史重放与冻结契约身份。
   整改后的虚拟仪器、场景、SR430、V07-D 瞬态与 N₂ 定向组 55 项通过，1 条既有 Starlette
   弃用警告。浏览器在 650 K 算例改到 700 K 后阻止复用，重算得到新缓存且恢复复用，控制台无错误。
4. **科学影响**。偏移校正应用于计算网格，避免合法通带误拒。缓存标识继续只用于性能，结果的
   持久身份与完整来源由后续工作包验收。
5. **已知问题与未运行项**。待复审当前提交与任务分支 GitHub CI。全模型接入、持久导出、数据集和
   机器学习基准继续推进。
6. **接续计划**。把已有 Maxwellian M2、EEDF、Ar/N₂ 和瞬态 Ar I 通过统一源谱入口接入工作台。
   按独立提交回滚，保留冻结契约和实验标定门禁。

## 2026-12-14 V0.8-H 阶段提交与 M2 源谱接入

1. **改动**。开发使用 Codex Desktop Windows / `gpt-6.2-sol`。在 `codex/v08-h-instrument-contracts` 接入 Maxwellian M2 和表格化 EEDF 源谱，收紧有效波段和显式缓存复用。修改 M2 服务、虚拟实验室、工作台和定向测试。
2. **能力**。15 态 CR 真空出射谱可供阵列与 SR430 扫描复用。API 返回实际文件来源哈希和审查状态，显式复用失效时返回 404。
3. **命令与结果**。虚拟仪器、M2、瞬态、SR430 和统一场景定向测试得到 `75 passed, 1 warning`，包括两类 M2 源谱的本地数据双仪器对照。Ruff、mypy（495 文件）、架构依赖守卫与前端 lint/build 通过。`python -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json` 得到 `5 cases matched exactly`。
4. **科学影响**。沿用既有 CR 及光学薄模型，EEDF 逆向速率保持未审查。冻结谱契约仍为 `7a450905fba892d1a7f920458a69256384c46160`。本轮没有新增本地实验或备份产物。
5. **已知问题与未运行项**。E4/E5 证据与 V07-A 标定暂缓。Ar/N₂ 和瞬态源谱的统一工作台接入、完整身份与导出、版本化数据集及正式机器学习基准待推进。固定提交的独立审查及 GitHub CI 记录见阶段 PR。
6. **接续计划**。按本阶段验证合入，并继续 [V0.8-H 计划](plan.md#v08-h-虚拟仪器科学契约与统一工作台2026-12-14)。需要回滚时通过独立 PR 撤销本次合并。

## 2026-12-14 PR #24 独立审查整改

1. **改动**。按 `6fc93c8` 的独立审查结论，在 ICCD 门内补充 ODE 内部时间步切分，收紧降级形状插值的源谱边界。
2. **能力**。恒定驱动下的快速布居弛豫进入有限门计数。形状降级执行到源谱边界，半皮米真实越界被拒绝。
3. **命令与结果**。`pytest tests/test_v08_virtual_instrument_twin.py -q --tb=short` 得到 `17 passed`。Radau 与 BDF 均在正常 ICCD 入口通过双态解析计数比对照。Ruff 和 mypy 通过。
4. **科学影响**。ICCD 门积分仍复用原求积和误差估计，新增分段依据来自同一个 CR 解的时间步。SR430 的历史观测算法沿用原始分段。
5. **已知问题与未运行项**。固定整改提交待独立复审和 GitHub CI。真实标定、跨条件复现及后续工作包待独立验收。
6. **接续计划**。审查和 CI 通过后合并 PR #24。需要回滚时通过独立 PR 撤销阶段合并。

## 2026-12-14 PR #24 后的混合谱与瞬态统一入口

1. **改动**。基于 `main@728f5e8`，在 `codex/v08-h-unified-sources` 复用已有独立布居叠加与瞬态 CR。开发平台为 OpenAI Codex／Windows，当前宿主未返回模型版本。新增两类合成瞬态仪器预设及工作台控件。
2. **能力**。混合谱保留 Ar I 和 N₂ 分量，支持两种 N₂ 近似。瞬态求解在仪器外执行，提供带时刻的源谱快照及布居曲线。ICCD 输出门内平均谱，PMT/MCS 保留波长×时间箱。显式缓存拒绝不匹配的方法或驱动。
3. **命令与结果**。虚拟实验室、旧 V0.7-D 工作台、混合谱、M2、瞬态、SR430 与统一场景的十文件定向组得到 `84 passed, 1 warning`。Ruff、mypy 495 文件、依赖守卫 125 包边通过，五组历史正演精确匹配。Playwright 驱动本地 Edge 验证混合谱的扫描复用、三重态切换、瞬态 ICCD 和 PMT/MCS 的同解复用及 17×8 原生观测。
4. **科学影响**。保留原 15 态求解方法与参数。合成 Ar I 示例线和 N₂ 采用独立布居、光学薄叠加。瞬态源谱快照、门内平均谱与实际原生观测各自带坐标。冻结谱契约 blob 为 `7a450905fba892d1a7f920458a69256384c46160`。
5. **已知问题与未运行项**。阶段分支独立复审和 CI 待闭合。工作台全量导出、版本化数据集与正式机器学习基准待验收。真实仪器标定暂缓。
6. **接续计划**。推进源、网格、仪器配置和观测的独立身份及完整科研产物。各提交可以单独回滚。

## 2026-12-15 虚拟观测身份、读出与本地存档

1. **改动**。Codex／Windows，模型版本未暴露。在 `codex/v08-h-unified-sources` 记录物理、谱表示、代码、仪器与观测身份。两个独立审查发现对应到混合模型标签和 ICCD 饱和掩码及读数图。
2. **能力**。可选择归档完整谱、仪器作用、原生数值、物理与仪器请求、来源清单和凭据。瞬态另存时间×波长数值阵列。相同代码、来源和种子可在空缓存重放。
3. **命令与结果**。`pytest tests/test_backend_virtual_lab.py -q --tb=short` 得到 `8 passed, 1 warning`。五组历史正演精确匹配。浏览器实跑混合标签、ICCD 线性与 ADC 读数、PMT/MCS 的 17×8 输出、NPZ 下载及重放摘要。合并后主线 CI #49290026732 通过。
4. **科学影响**。瞬态全谱复用原子光学薄发射算子的逐上态响应，快照切片与原谱对账。冻结 SpectrumV2 源码身份仍为 `7a450905fba892d1a7f920458a69256384c46160`。存档附科学限制，无真实仪器数据改动。
5. **已知问题与未运行项**。分支固定复审及 CI 待完成。本机前端构建有包体超过 Vite 的 500 kB 提示。后续版本化批量和正式 ML 基准继续执行。
6. **接续计划**。接通批量观测的分组泄漏检查和持久重放；保留本地科研产物，代码可以分别回滚。

## 2026-12-15 V08-H07 批量数据、泄漏及独立重放

1. **改动**。Codex／Windows，模型版本未暴露。共用批量执行器处理稳态与瞬态，复用已有合成数据规范摘要及近重复距离。新增版本化清单、带原生坐标的数组包和独立重放入口。
2. **能力**。按物理组做切分，仪器配置另外绑定组身份。验证组内参数、近重复状态、重复观测和空开发集。重放重新执行正式 M2 正演及虚拟仪器算子，核对数据包摘要。
3. **命令与结果**。`pytest tests/test_virtual_sweep_dataset.py tests/test_v08_virtual_instrument_twin.py -q --tb=short` 得到 `18 passed`，依赖守卫通过。`python -m scripts.virtual_sweep_reference` 分别生成并在独立进程重放稳态与瞬态，均为 6 组及 12 个观测。稳态摘要 `eb4d99ea53efd2647a364e430abdc7d72750e70740b8b66c9f68dd48ae61ac48`，瞬态 `88709c2116b245b33640391f978bc1ae7d17e624271a64f561017b7812d1acf4`。
4. **科学影响**。沿用已有 CR、波长响应和有限门模型。来源、合成证据和实验状态绑定在清单中。数据位于本机 `runs/v08h-reference-20261215/`，现行仓库忽略规则覆盖该目录。
5. **已知问题与未运行项**。尚待固定提交复审与任务分支 CI。科学数据包需在相同源码与来源下才能逐位重放。正式 ML 评价及真实实验门禁仍待独立验证。
6. **接续计划**。以带分组划分和仪器身份的正式 Ar I 正演数据推进诊断比较。回滚按提交执行，数据包保持历史可读。

## 2026-12-15 正式 M2 合成诊断基准与瞬态核验

1. **改动**。Codex／Windows，模型版本未暴露。交付实际 M2 / 虚拟阵列基准，保留原三线基准。虚拟 PMT/MCS 补上 ODE 时间步分段并保留原 SR430 直接调用的默认行为。修订原生计数存档单位和理想仪器配置重放。
2. **能力**。比较传统前向曲线反演、仪器盲模型、仪器条件化模型和物理约束模型。报告域内外误差、仪器留出、失配拒诊、区间和风险—覆盖率、数据来源及泄漏审计。虚拟 PMT 门积分保留原生计数并可捕获快弛豫。
3. **命令与结果**。12 文件定向组 `89 passed, 1 warning`，包含 PMT 解析比值、科研存档、批量和诊断门禁。Ruff、mypy 499 文件、五组精确重放通过。独立会话复验 `ad3d30b` 的两条 H06 Required，`8 passed, 1 warning`，无未关闭 Required。Ar I 与 Ar I/II 实际线表源谱分别通过阵列和扫描复用。首轮正式基准三个候选各有 8、8、5 个准入检查未通过，物理约束模型在留出仪器上的 RMSE 约 0.107 eV，传统反演约 0.119 eV。
4. **科学影响**。候选失败按原门禁记录。本基准只支持所声明的合成 M2、阵列及留出条件。真实仪器标定仍暂缓。冻结 SpectrumV2 的源文件 blob 为 `7a450905fba892d1a7f920458a69256384c46160`。
5. **已知问题与未运行项**。分支最终提交的独立复审及 GitHub CI 待闭合。诊断基准的学习候选均未获科学准入，E4–E6 证据仍待实验工作。
6. **接续计划**。以正式合成基准的失败切片作为后续研究依据。按任务提交回滚，保留本地数据包及证据摘要。

## 2026-12-15 PR #25 数据划分身份复审整改

1. **改动**。Codex／Windows，模型版本未暴露。独立复审指出基准归档使用了统一的开发角色。虚拟数据包版本 2 纳入外部基准队列角色，保留版本 1 的读取校验。
2. **能力**。训练、校准和留出组在持久清单及记录登记各自用途，分组审计仍逐对比较全部队列。队列数据包与需要开发集的完整数据包分别执行对应门禁。
3. **命令与结果**。`pytest tests/test_virtual_sweep_dataset.py tests/test_physics_diagnostic_benchmark.py tests/test_v08_virtual_instrument_twin.py -q --tb=short` 得到 `21 passed`。版本 1 的稳态、瞬态、校准和仪器留出实物清单均通过新读取器校验。
4. **科学影响**。本次修改更正数据用途标记，保留既有分组样本、数值算子和准入阈值。历史 SR430 默认配置摘要不变。
5. **已知问题与未运行项**。最终固定提交的审查与 GitHub CI 以 PR #25 记录为准。本基准学习候选未获正式科学准入。
6. **接续计划**。核对版本 2 实际产物、固定提交及远端验证。报告和数据包继续保存在本地。


## 2026-12-15 V0.8-R0 架构基线对齐与现状审计

1. **改动**。Antigravity（Gemini 4 Neon）／Windows，分支 `chore/v08-r0-architecture-audit`（基线 `main @ 19a5d5b`）。严格遵循零生产代码改动约束（`src/arspectwin/`、`backend/`、`frontend/`、`configs/`、`data/`、`scripts/audit_package_imports.py` 均零改动）：
   - 新增总报告 `docs/V08R0_ARCHITECTURE_BASELINE_AUDIT.zh.md` 与架构决策草案 `docs/decisions/ADR-0029-scientific-model-taxonomy-and-presets.md`；
   - 新增 6 份机读资产清单 `docs/v08_r0/{module_inventory,dependency_baseline,entry_point_map,capability_matrix,frontend_inventory,tech_debt_register}.json`（合计 `139,830` 字节 `< 1 MB`）；
   - 新增确定性只读审计脚本 `scripts/audit_v08_r0_baseline.py` 与审计/缺陷复现测试 `tests/test_v08_r0_architecture_audit.py`；
   - 同步更新 `TASKS.md`、`tasks/plan.md` 与本记录。
2. **能力**。建立 `main @ 19a5d5b` 可机读、可自动校验的架构基线（499 模块、127 包边、26 条 L5/L6 逆向与六包环边、93 REST 路径、196 CLI 命令、23 React Tab、31 遗留门户）；完成 A03 与 A04 的本地真实 NIST ASD 单因素数值复验，并新登记 A13（隐式未暴露 `neutral_argon_density_m3` 与 `ar_ii_excitation_temperature_eV`）与 A14（工作台内混用两套光子能量约定及默认首页滞后）；固化 R0 清单一致性检验、冻结契约保护与 A03/A04 `strict=True` 缺陷 `xfail` 标记。
3. **命令与结果**。
   - 冻结契约核验：`git hash-object src/arspectwin/spectra/contract_v2.py` → `7a450905fba892d1a7f920458a69256384c46160`（未改动）；
   - R0 基线生成与检验：`.venv\Scripts\python.exe scripts\audit_v08_r0_baseline.py --check` → `passed`（6 份清单 `139,830` 字节）；
   - 依赖守卫：`.venv\Scripts\python.exe scripts\audit_package_imports.py --check` → `modules=499 package_edges=127`，`V0.3 dependency boundaries passed.`（L0–L4 包级零逆向依赖，26 条非合规/环边集中于 L5–L6 六包环）；
   - A03 单因素实测（NIST 全真空 Ar I，740–820 nm）：经 `VirtualLabService` 将 `total_upper_column_density_m2` 调整为 `1e13 / 1e15 / 1e17 m⁻²`，光谱积分辐亮度恒为 `265.6735773261 W m⁻² sr⁻¹`、`max_abs_diff = 0.0`、`spectrum_sha256` 相同，但 `physical_state_sha256` 三次均变化；而改变 `line_of_sight_m`（`0.05/0.10/0.20 m`）积分严格按 `0.5x / 1x / 2x` 线性变化；
   - A04 单因素实测（NIST 全真空 Ar I + Ar II，400–500 nm）：`VirtualPhysicsRequest` 放行 `ar_ii_ion_fraction = 0.0` 后在 `ar_i` 与 `ar_i_ar_ii` 两种模式下均于 `BroadbandForwardParameters` 处抛出未捕获 `ValidationError`；`r = 0.05 / 0.50 / 0.95` 在中性气体分支按离子/中性密度比 `n_Ar+ = r * n_Ar`（对应单电离比例 `x = 0.0476 / 0.3333 / 0.4872`），在上态柱密度分支按上态柱密度比 `N_u,II = r * N_u,I`；
   - 质量门禁：`.venv\Scripts\python.exe -m ruff check .` → `All checks passed!`；`.venv\Scripts\python.exe -m mypy src backend` → `Success: no issues found in 499 source files`；
   - 新增测试（`PYTHONPATH=""` + 隔离 `--basetemp`）：本地完整口径 `tests/test_v08_r0_architecture_audit.py` → `6 passed, 2 xfailed`；CI 过滤口径 → `4 passed, 3 deselected, 1 xfailed`；
   - 五组历史正演对账：`.venv\Scripts\python.exe -m scripts.check_forward_replay --compare reports\v03-forward-reference-620757d.json` → `5 cases matched exactly.`；
   - 文档与 GFM 数学公式检查：`.venv\Scripts\python.exe docs\textbook\verify_textbook.py` → `PASSED`（23 core markdown files, 18 labs, 0 broken links, 0 missing repo anchors），且 `docs/V08R0_ARCHITECTURE_BASELINE_AUDIT.zh.md`、`docs/decisions/ADR-0029-scientific-model-taxonomy-and-presets.md` 与 `TASKS.md` 经 `check_markdown_file` 均返回 `[]`（0 错）。
4. **科学影响**。零生产物理算法、公式、默认值、容差、冻结产物或实验门禁改动；A03/A04/A13 均保持现状并提交负责人裁决（D-R1-01 至 D-R1-03），未擅自修改任何默认物理假设；V07-A Stage 1–3 与 E4–E6 真实实验门禁继续 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。A01–A14 处于已登记状态（其中 A03/A04 已获单因素数值实证），待 R1–R7 逐阶段整顿；本轮未运行全库 3000+ 项 pytest、前端构建或远端 GitHub CI（本轮零改动 `src/`、`backend/`、`frontend/`）；需负责人与独立只读审查者完成 `G-R0` 验收及 D-R1-01–D-R1-03 裁决。
6. **接续计划**。停止在 R0 交付点等待 `G-R0` 验收；获批并明确 D-R1-01（Ar 默认布居模式）、D-R1-02（Ar II 含量物理量字典与 0 值边界）、D-R1-03（ADR-0029 采纳）后，方切出 R1 分支推进科学分类与参数语义修复。回滚仅需丢弃本审计分支即可回到 `main @ 19a5d5b`。


## 2026-12-15 V0.8-R1 至 V0.8-R7 系统架构整顿与下一模块准入

1. **改动**。Antigravity（Gemini 4 Neon）／Windows，分支 `refactor/v08-r-architecture-remediation`（切自已获 `G-R0 PASS` 独立复审的 `chore/v08-r0-architecture-audit @ 7800595`，软件版本元数据保持 `0.2.0`）：
   - **R1（`6cced59`）**：新增 `src/arspectwin/simulate/scientific_spec.py`、`docs/PHYSICAL_QUANTITY_DICTIONARY.zh.md`、`tests/test_v08_r1_scientific_taxonomy_and_params.py`；更新 `src/arspectwin/simulate/broadband_forward.py`、`backend/virtual_lab.py`、`docs/decisions/ADR-0029-scientific-model-taxonomy-and-presets.md`（已采纳实施）与 `tests/test_v08_r0_architecture_audit.py`；
   - **R2（`bed7cab`）**：新增 `src/arspectwin/simulate/capability_registry.py` 与 `tests/test_v08_r2_capability_registry.py`；在 `backend/virtual_lab.py` 与 `backend/routers/scene_lab.py` 接入前置 $\Omega _ {\mathrm{valid}}$ 门禁及 `/api/scene-lab/virtual/{capabilities,check-compatibility}`；
   - **R3（`770c734`）**：新增 `src/arspectwin/simulate/layer_contracts.py` 与 `tests/test_v08_r3_layer_contracts.py`；更新 `src/arspectwin/simulate/scene.py`（无仪器 `SourceSynthesisSpec` 与广义 `SceneCapabilities`）、`backend/m2_simulator.py`（移除硬编码 `observation`）、`src/arspectwin/simulate/virtual_observation.py`（显式记录 `physical_integration_bounds_m`）与 `backend/virtual_lab.py`（透出 `photon_energy_convention`、`five_part_identity`、`domain_ledger`）；
   - **R4（`a9ef7e5`）**：新增 `src/arspectwin/simulate/authoritative_entries.py` 与 `tests/test_v08_r4_entries_and_dependency_guard.py`；升级 `scripts/audit_package_imports.py --check` 强制校验 L0–L6 架构分层与历史六包环棘轮；
   - **R5（`69c1e61`）**：更新 `backend/virtual_lab.py`、`backend/routers/scene_lab.py`，新增 `tests/test_v08_r5_pure_physics_artifacts_and_replay.py`，支持无仪器纯物理 `save_artifacts=True` 独立落盘及 `POST /api/scene-lab/virtual/runs/{run_id}/replay` 冷重放与防篡改 409 拦截；
   - **R6（`692d93e`）**：更新 `frontend/src/App.tsx`（按科研任务重组三大分组、隔离历史浏览器、默认首页切至 `sceneLab`）与 `frontend/src/components/VirtualInstrumentLab.tsx`（同步双布居模式、Ar II 拆分字段与纯物理独立归档）；
   - **R7（本提交）**：新增 `docs/V08R_REMEDIATION_ADMISSION_REPORT.zh.md`，同步 `docs/ARCHITECTURE.md`、`docs/project_status.zh.md`、`TASKS.md` 与本记录。
2. **能力**。完整闭合 A01–A14 全部十四项架构与科学参数技术债务：落实负责人裁决 D-R1-01/02/03（双布居判别联合、Ar II 三字段拆分与 0 值安全关闭、ADR-0029 正交分层与 8 科研预设）、前置能力注册表与域交集门禁、无仪器 `SourceSynthesisSpec`、五类运行身份与五域波段账本、升级版 L0–L6 依赖守卫、纯物理无仪器独立归档与确定性冷重放，以及按科研任务组织的前端工作台。
3. **命令与结果**。
   - 独立 R0 只读审查（`7800595`）：**`G-R0 PASS`（Critical 0 / Required 0 / Suggestion 3）**；
   - 冻结契约：`git hash-object src/arspectwin/spectra/contract_v2.py` → `7a450905fba892d1a7f920458a69256384c46160`（未改动）；
   - 五组历史正演：`.venv\Scripts\python.exe -m scripts.check_forward_replay --compare reports\v03-forward-reference-620757d.json` → `5 cases matched exactly.`；
   - 升级版 L0–L6 依赖守卫：`.venv\Scripts\python.exe scripts\audit_package_imports.py --check` → `modules=503 package_edges=127`（0 新增包边，L0–L4 零逆向依赖），`V0.3 dependency boundaries passed.` + `L0-L6 architecture boundaries passed.`；
   - 全栈一键验证：`.venv\Scripts\python.exe -m arspectwin.verify` → **`Full-stack verification passed.`**（`ruff check .` 0 错、`mypy src backend` 503 文件 0 问题、22 份后端专项测试 `113 passed, 1 warning`、前端 `oxlint` 34 文件 0 错 0 告警、`tsc -b && vite build` 46 模块通过）；
   - V0.8-R 全套 6 份专项测试（`test_v08_r0`–`test_v08_r5`，隔离 `--basetemp`）：本地完整口径 **`26 passed, 1 warning`**；CI 过滤口径 **`21 passed, 5 deselected, 1 warning`**；
   - 文档与 GFM 公式：`.venv\Scripts\python.exe docs\textbook\verify_textbook.py` 与全部新增/修改文档 `check_markdown_file` 校验均 0 错。
4. **科学影响**。修正了统一工作台 A03 参数未消费、A04 双语义混淆与 0 值异常、A13 隐式默认参数和 A14 光子能量约定不透明四项直接影响科研可信度的问题；五组既有历史正演逐字节保持精确匹配，冻结 `SpectrumV2` 零改动；`V07-A` Stage 1–3 与 `EXP-AR` 真实标定/实测继续保持 `PAUSED / BLOCKED`，EEDF 保持 `unreviewed`，Ar/N₂ 的 2 条合成示例线与未实现物理在能力注册表中显式标注。
5. **已知问题与未运行项**。未运行全库 3000+ 项全量 pytest 与远端 GitHub Actions CI（未推送远端，待负责人授权）；历史 L5–L6 六包强连通分量已纳入 L0–L6 守卫棘轮白名单（只减不增），留待后续专题拆解；R7 终审独立只读复核结论见下轮确认。
6. **接续计划**。待独立只读终审确认 Critical 0 / Required 0 且负责人核准推送与 PR 后，按常规 CI 合入 `main`，即可正式解除功能扩张冻结并进入下一科研模块开发。各阶段均为独立原子提交，可按阶段精确回滚。


## 2026-12-15 V0.8-R 首轮独立只读复审（`722132f`）五项 Required 与五项 Suggestion 闭环修复

1. **改动**。Antigravity（Gemini 4 Neon）／Windows，分支 `refactor/v08-r-architecture-remediation`（基于 `722132f`）。针对首轮独立只读复审结论（`HOLD FOR FIXES`：Critical 0 / Required 5 / Suggestion 5），逐项修复并补齐自动化回归测试：
   - `backend/virtual_lab.py`：
     - **REQ-1**：`VirtualPhysicsRequest._validate_bounds` 严格 fail-closed 拦截非 `ar_i`/`ar_i_ar_ii` 模式显式传入 `scientific_spec`，以及虚拟实验室不支持的 `uniform_slab`、`wavelength_medium="air"`、手动线宽、`include_continuum=True` 与物种不匹配；Ar II 载入改由 `spec.species_composition.species` 驱动；`_entry_identity` 数值设置与 `SpectrumV2` 光子能量约定同步消费 `spec`；
     - **REQ-2**：`resolve_scientific_spec()` 为 `ar_n2` 注入 `ar_gaussian_sigma_m`；新增 `_five_part_for_entry()` 在 `synthesize()` 与 `observe()` 统一把 EEDF 分布表写入 `extra_kinetics_payload`，消除 `m2_eedf` 与 `ar_n2` 的 `kinetics_state_sha256` 碰撞；
     - **REQ-3 & Sug-3**：`replay_run()` 遍历校验 `manifest["artifacts"]` 中全部已登记产物（含 `result.json` 与 `transient-spectra.npz`），任一篡改返回 HTTP 409；校验异常转译为 `SimulatorInvalidRequestError`（HTTP 422）；
     - **Sug-4**：`ar_i_ar_ii` 零 Ar II 辐射时 `line_counts["Ar II"] = 0`；
   - `src/arspectwin/simulate/scientific_spec.py`：`PrescribedArN2SuperpositionSpec` 新增可选 `ar_gaussian_sigma_m`；
   - `src/arspectwin/simulate/capability_registry.py`（**REQ-4**）：`evaluate_scientific_compatibility()` 补充 `instrument.wavelength_medium` 一致性校验与稳态源谱完整覆盖仪器通带（含 `wavelength_offset_nm` 与扫描单色仪半通带）检查；
   - `scripts/audit_package_imports.py`（**Sug-1**）：新增未登记 `arspectwin.*` 包 fail-closed 退出；
   - `frontend/src/components/VirtualInstrumentLab.tsx`（**Sug-2**）：切换单电离比例时自动按 $r / (1 + r)$ 换算、为 `ar_i_ar_ii` 默认配置 `400–500 nm` 窗口、`runObserve` 同步 `physicsResult` 时剥离观测 `run_id`/`artifacts` 避免重复展示；
   - `tests/test_v08_r{1,2,3,5}_*.py`：新增 6 项定向回归用例覆盖 REQ-1 至 REQ-4、Sug-3 与 Sug-4；
   - `docs/V08R_REMEDIATION_ADMISSION_REPORT.zh.md`（**REQ-5**）与 `TASKS.md`（**Sug-5**）：更正分支名，在二轮独立复审通过前诚实维持 `G-R7 = VERIFYING` 与 $G _ {\mathrm{next}} = \mathrm{PENDING}$ 。
2. **能力**。消除显式 `scientific_spec` 静默忽略、EEDF/`ar_n2` 五类身份碰撞、瞬态 `.npz` 归档篡改漏检、前置兼容检查漏检介质/半覆盖以及前端参数切换越界与链接重复等问题，全部具备确定性自动化回归防护。
3. **命令与结果**。
   - `.venv\Scripts\python.exe -m arspectwin.verify` → **`Full-stack verification passed.`**（`ruff check .` 0 错、`mypy src backend` 503 文件 0 问题、22 份后端测试 `113 passed, 1 warning`、前端 `oxlint` 34 文件 0 告警 0 错、`tsc -b && vite build` 46 模块通过）；
   - `.venv\Scripts\python.exe scripts\audit_package_imports.py --check` → `modules=503 package_edges=127`，`V0.3 dependency boundaries passed.` + `L0-L6 architecture boundaries passed.`；
   - V0.8-R 专项 6 份测试（`PYTHONPATH=""` + 隔离 `--basetemp`）：本地完整口径 **`32 passed, 1 warning`**；CI 过滤口径 **`25 passed, 7 deselected, 1 warning`**；
   - 五组历史正演：`.venv\Scripts\python.exe -m scripts.check_forward_replay --compare reports\v03-forward-reference-620757d.json` → `5 cases matched exactly.`；
   - 冻结契约：`git hash-object src/arspectwin/spectra/contract_v2.py` → `7a450905fba892d1a7f920458a69256384c46160`；
   - 文档校验：`verify_textbook.py` 通过，`TASKS.md` 与 `docs/V08R_REMEDIATION_ADMISSION_REPORT.zh.md` 经 `check_markdown_file` 返回 `[]`。
4. **科学影响**。不改变既有五组历史正演、冻结 `SpectrumV2` 或已裁决默认物理假设；强化了显式科学契约消费、身份抗碰撞、归档完整性与前置适用域拦截的严格性。
5. **已知问题与未运行项**。尚待二轮独立只读复审对本修复提交给出最终裁决；尚未运行全库 3000+ pytest 与远端 CI（未推送远端）。
6. **接续计划**。提交本修复后启动全新独立只读复审智能体复核 REQ-1 至 REQ-5 及全仓无新增回归；若达到 `Critical 0 / Required 0`，再行收口 `G-R7 = PASS` 与 `TASKS.md` 终态文档并交付负责人审批。


## 2026-12-15 V0.8-R 二轮独立只读终审（`9af26ac`）通过与 `G-R7` 收口

1. **改动**。Antigravity（Gemini 4 Neon）／Windows，分支 `refactor/v08-r-architecture-remediation`（纯文档收口，代码固定在经二轮独立只读复审通过的 `9af26ac`）：
   - 更新 `docs/V08R_REMEDIATION_ADMISSION_REPORT.zh.md`、`TASKS.md`、`docs/project_status.zh.md` 与本记录，正式登记 `9af26ac` 二轮独立只读复审结论（`VERDICT: PASS`，Critical 0 / Required 0 / Suggestion 3），将 `V08-R7` 置为 `DONE`、$G _ {\mathrm{R7}}$ 置为 `PASS`、$G _ {\mathrm{next}}$ 置为 `TRUE`。
2. **能力**。完整闭合 `V0.8-R` 八大硬门禁（ $G _ {\mathrm{R0}}$ 至 $G _ {\mathrm{R7}}$ ）与 A01–A14 十四项架构及参数语义债务，达成下一科研模块开发准入条件。
3. **命令与结果**。
   - 二轮独立只读复审（`9af26ac`，覆盖 `722132f..9af26ac` 与 `19a5d5b..9af26ac`）：**`VERDICT: PASS`（Critical: 0 | Required: 0 | Suggestion: 3）**；独立复跑 `audit_package_imports.py --check`（`modules=503 package_edges=127`）、`ruff`、`mypy`（503 文件）、V0.8-R 32 项测试、五组历史正演（`5 cases matched exactly.`）与 `verify_textbook.py` 全通过；
   - 本纯文档收口提交复检 `docs/textbook/verify_textbook.py` 与 3 份更新文档 `check_markdown_file` 均返回 `[]`（0 错），`git diff --check` 退出码 0；
   - 冻结契约 `src/arspectwin/spectra/contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`，`pyproject.toml` 版本号保持 `0.2.0`。
4. **科学影响**。纯文档终审收口，零代码、物理公式或数值结果变动；保持 `V07-A` Stage 1–3 与 `EXP-AR` E4–E6 `PAUSED / BLOCKED`、`m2_eedf` `unreviewed` 及未实现物理显式边界不变。
5. **已知问题与未运行项**。二轮独立复审提出的 2 项低优先级非阻塞代码建议（`scientific_spec` 省略 `gas_temperature_K` 与 `pmt_mcs_time_resolved` 前置半通带/ `preset_id` 交叉核验）已留痕登记于准入报告 §5.2；尚未推送远端或创建 PR（按 `AGENTS.md` §3/§8 等待负责人授权）；尚未运行全库 3000+ 项全量 pytest 与远端 GitHub Actions CI。
6. **接续计划**。向负责人交付本轮全阶段整顿成果，待负责人核准推送 `chore/v08-r0-architecture-audit` / `refactor/v08-r-architecture-remediation` 并通过 PR 与远端 CI 合并至 `main` 后，即可解除功能扩张冻结并进入下一科研模块开发。

## V0.8-R8 本地整改与验证

1. **改动**。Codex Desktop／Windows，分支 `codex/v08-r8-closure`，基线 `75e91d4`。补齐 Ar II 含量转换、科学配置校验、波长适用域、PMT 半通带及强连通分量守卫。
2. **能力**。显示口径改变时保留原始 Ar II 输入与缓存身份。显式 Doppler 温度参与计算及物理身份。观测入口和预检共用仪器通带。M2、EEDF、瞬态 Ar I、N₂ 三重态和 Ar/N₂ 混合谱已补齐跨入口回归。
3. **命令与结果**。`python -m arspectwin.verify` 通过，后端 `113 passed, 1 warning`，mypy 503 个源文件。R0–R8、虚拟实验室和虚拟仪器定向测试 `81 passed, 1 warning`。依赖守卫通过，`503` 模块和 `127` 包边。历史正演 `5 cases matched exactly.`。浏览器验证密度比 0.5 与电离比例约 1/3 的换算，以及电离比例 0.99 转密度比约 99，均保留缓存。教材检查无断链。
4. **科学影响**。显式温度、物种、布居与仪器波段按契约校验。Ar II 换算使用已有科学函数。冻结契约哈希为 `7a450905fba892d1a7f920458a69256384c46160`。
5. **已知问题与未运行项**。本地有 Starlette 测试客户端弃用和 Vite 包体大小提示。R8 远端完整 CI 尚待授权。开发准入等待 CI 与独立审查。
6. **接续计划**。固定本轮提交供独立复审。取得推送授权后开草稿 PR，运行 CI，复查审查讨论并记录准入结论。按任务提交可单独回滚。

## V0.8-R8 首轮独立复审修订

1. **改动**。独立只读审查固定提交 `4592712`，结论为 Critical 0、Required 4、Suggestion 2。修订 PMT 算子有效域、历史环路边登记、极端密度比转换和旧 Doppler 归档回读。
2. **能力**。保留合法的旧谱值对比。遇到采用外层温度的历史归档时，回读在内存恢复原计算输入并标记身份不匹配。扫描和 PMT 预检纳入算子有效域及响应曲线覆盖。
3. **命令与结果**。Windows 定向回归 `85 passed, 1 warning`，Ruff、mypy、依赖守卫、教材校验及五组历史正演对比通过。首轮独立复审还确认 PR #26 有两条仍待关闭的审查讨论。
4. **科学影响**。新请求的温度必须显式提供。历史归档的原清单、凭据和请求字节独立保留。光谱强度对比与身份核验分别记录。
5. **已知问题与未运行项**。首轮修订完成后需针对新固定提交复审。远端 CI 和审查讨论关闭等待负责人授权。
6. **接续计划**。复审通过后交付固定分支，由负责人授权推送并运行 GitHub CI。用后续 PR 的检查结果更新准入报告。

## V0.8-R8 二轮复审边界修订

1. **改动**。针对二轮复审复现的极端密度比、PMT 算子时间域及包依赖收缩补齐检查。
2. **能力**。后端复核浮点往返精度。PMT 预检及执行共用含抖动的门控区间，并拒绝溢出或相邻时间边界重合的配置。历史包分量允许缩小，模块新增成环边仍被拒绝。
3. **命令与结果**。本地定向回归 `87 passed, 1 warning`。Ruff、mypy、依赖守卫与五组历史正演通过。Linux 补充检查中的两项 M1 回环测试超时已在同机基线复现，首轮提交的 Linux 全量检查已停止。
4. **科学影响**。只接受可保持密度比的表示转换。抖动使用现有五阶节点，预检补充真实执行的时间约束。
5. **已知问题与未运行项**。GitHub 完整 CI 和旧 PR 讨论关闭待授权。未将合成或旧记录重放升级为实验证据。
6. **接续计划**。交付更新后的固定提交复核。远端检查通过后登记准入结果。

## V0.8-R8 最终只读复审与合并记录

1. **改动**。固定代码提交 `fa906b8f4e3b818e8ddb9cf720c489c9f572f880`。本记录提交更新准入链接。
2. **能力**。PMT 半通带、算子时间域、抖动越界及时间轴折叠均在预检阻断。基线的纯物理与阵列归档可比对谱值，阵列七份原生数组逐值一致。
3. **命令与结果**。只读复审在 Windows 上运行 Python 3.13.17，`87 passed, 1 warning`。Ruff、mypy 503 文件、依赖守卫、五组历史正演与教材检查通过。独立提取的 44 条环边与基线精确相等。结论为 Critical 0、Required 0、Suggestion 1。
4. **科学影响**。旧 Doppler 归档在校验完整性后恢复原气体温度。新计算身份与历史身份分开验证。
5. **已知问题与未运行项**。建议把历史包分量缩小的独立探针纳入持续回归。远端检查结论以 [PR #27](https://github.com/linkeyFuns/ArSpecTwin/pull/27/checks) 为准。
6. **接续计划**。通过 PR 闭合合并与工程准入，按 [准入报告](../docs/V08R_REMEDIATION_ADMISSION_REPORT.zh.md#6-r8-遗留问题验收) 核验。回滚时可按 R8 提交逆序执行。

## V09-00 全仓架构审计

1. **改动**。Codex Desktop／Windows，模型版本未暴露。基于 `ffd51cc` 建立三份审计文档及可复跑清点脚本。按入参、下游算子和数据身份追踪科研任务。
2. **能力**。记录 503 个模块、127 条包依赖、97 条 REST 路径、196 个 CLI 命令、23 个页面入口和 20 组相同函数体候选。按实际调用区分科学重复、兼容和科研版本。
3. **命令与结果**。清点脚本、依赖守卫及新增文档检查通过。R0–R8、虚拟实验室与虚拟仪器 `87 passed, 1 warning`。五组历史正演逐位匹配。R8 合并后的主线 CI 成功。
4. **科学影响**。本提交仅审计，不改变计算。冻结谱契约哈希为 `7a450905fba892d1a7f920458a69256384c46160`。
5. **已知问题与未运行项**。动态调用需要针对工作区采用入口回归。历史候选尚无删除准入。前端工作区与统一契约尚未实施。
6. **接续计划**。优先消除相同 Maxwellian 基态速率实现及 Ar 源谱包装重复，再处理入口契约和界面。审计提交可单独回滚。

## V09-01 首批权威实现收敛

1. **改动**。Codex Desktop／Windows。将两份 Maxwellian 基态成对速率合入 L1，并复用场景层的真空 Ar 本征谱和出射谱包装。
2. **能力**。稳态与瞬态使用同一个基态速率算子。场景和虚拟实验室调用同一真空源谱用例。
3. **命令与结果**。实存数据在 1、2.5、5 eV 的 14 组成对速率摘要均与整改前一致。场景、EEDF、R0–R8 和虚拟工作台定向回归 `99 passed, 1 warning`。Ruff、mypy 503 文件、依赖守卫及五组历史正演逐位对照通过。
4. **科学影响**。保留现有公式、顺序及光子能量约定。原生真空 Ar 仍要求能级差约定，旧宽波段路径独立保留。
5. **已知问题与未运行项**。入口注册仍有文字映射及若干专用兼容流程。完整 CI 等待后续阶段。
6. **接续计划**。将当前权威入口注册为实际可调用用例，逐一迁移适配器。阶段提交可单独回滚。

## V09-01 可执行登记与兼容入口

1. **改动**。Codex Desktop／Windows。七类任务绑定 Python 可调用对象。虚拟实验室、诊断、M2、旧场景、运行管理及单线拟合入口引用 L6 登记中的实现。
2. **能力**。单线拟合从 HTTP 数值编排迁移到科研用例，增加与相同请求模型绑定的 CLI 入口。EEDF 的计算共享零起始截面准备、Klein–Rosseland 成对速率、网络装配和布居求解。
3. **命令与结果**。定向 53 项通过，覆盖 R4、EEDF、旧后端与新增 CLI/REST 对照。两个单线拟合响应摘要及 OpenAPI 全量摘要与修改前一致。Ruff、mypy 504 文件、依赖守卫与五组历史正演通过。
4. **科学影响**。保留 EEDF 未审核标记、实际能隙与名义阈值模型、历史调用控制和 API 响应。
5. **已知问题与未运行项**。参考批处理的驱动脚本由数据集身份绑定。维持原入口，下一轮增加当前工作区用例和对照。归档统一发现及每任务的完整跨入口矩阵尚待验收。
6. **接续计划**。以现有 OpenAPI 生成当前前端 API 类型，分域隔离历史类型。回滚时按本提交单独撤销。

### V09-02 数据契约检查点

1. 改动：新增 OpenAPI 契约生成器、类型化请求客户端及分域类型目录。迁移虚拟实验室、诊断、单线拟合和真实实验接入。
2. 能力：模型目录、数据就绪以及初始波段由后端提供。虚拟仪器按能力登记筛选，默认由用户选择是否启用。
3. 命令与结果：相关后端及跨入口测试 15 项通过。TypeScript 与 Vite 构建、前端 lint、Ruff、mypy 和生成一致性均通过。
4. 科学影响：诊断工作台既有仪器分辨率换算移到后端请求策略，原固定容差接口保留。同一测试数据上的两种等效输入得到完全一致的诊断响应。
5. 已知问题与未运行项：Vite 仍报告主包大小超过 500 kB。尚未运行浏览器及完整套件。兼容工作台仍使用其已登记的历史类型。
6. 接续：交付五个工作区及共享运行状态，逐项核验旧页面、产物入口与剩余科学合同。

### V09-03 五个工作区检查点

1. 改动：新建工作区导航、历史归档和运行重放面板。科学模型选择器纳入宽波段入口。真实实验接入和设备、标定状态各有独立页面。
2. 能力：科学模拟直接输出物理源谱，虚拟实验可显式启用仪器并复用缓存。可在数据与结果输入已归档运行 ID 核验重放。
3. 命令与结果：35 项虚拟仪器、设备接入、静态托管与 R8 测试通过。生产构建和 lint 通过，入口包由 513.73 kB 降至 270.50 kB。回环浏览器合成 N₂、跨工作区复用、源谱冷重放及设备门禁检查通过，浏览器无错误。
4. 科学影响：虚拟观测显示未重算动力学并保留同一源谱摘要。冷重放匹配且五类运行身份一致。真实联机与标定沿用 PAUSED / BLOCKED。
5. 已知问题与未运行项：M1 Demo Hub 因本地冻结曝光清单缺失显示暂不可用。核对了归档菜单和 D6 入口。未验证缺失产物内容、全量归档与批量扫描。
6. 接续：分离表单、请求和结果。将批量扫描接入权威后端，再核对历史路由和架构一致性报告。

### V09-04 组件与执行层验收

1. **改动**。拆分四个页面的表单、请求状态和图表。新增本地工作台命令行、双轴扫描适配器和只读运行索引。宽波段接入生成类型和请求客户端。变更文件见本次提交。
2. **能力**。同源谱跨工作区观测，虚拟参数扫描每组只合成一次。数据与结果可在刷新后读取源谱、虚拟观测、诊断及宽波段归档。
3. **验证**。66 项定向测试通过。TypeScript 构建及前端 lint、Ruff、mypy 507 文件通过。历史五组正演逐位匹配。浏览器完成两组 N₂ 条件 × 两套阵列扫描、归档发现和冷重放。
4. **科学影响**。光栅参考波长的默认中点由后端解析，显式波长与等效波段得到相同结果。冷重放维持五类身份核验。带噪默认诊断在本次浏览器试算显示 `fit_budget_exhausted` 并按原设计报告真值点局部 Fisher 诊断。独立的无噪对照通过。
5. **未闭合项**。全量测试与两版本远端 CI 待核验。缺失的冻结曝光归档仍由历史页面报告条件不足。真正的联机和实测标定维持 `PAUSED / BLOCKED`。
6. **接续**。完成历史依赖登记、十项一致性报告与独立复审。软件变更可按任务提交撤销。平台为 Codex Windows，宿主未暴露开发模型的具体发布版本。

### V09-05 历史兼容治理

1. **改动**。逐项更新前端归属表，登记工作台保留的历史 REST、CLI 及已确认兼容重复候选。删除已被生成契约取代的旧宽波段 TypeScript 接口及其转发导出。
2. **能力**。历史归档和兼容工具保留原有业务入口及产物契约，新增自动核对登记的机制。
3. **验证**。清点 18 个归档与兼容入口、73 项既有 REST 操作及 196 条原 CLI 命令。V0.9 接口数量增加，所有登记历史操作仍可解析。对宽波段类型检索源码、测试、脚本和文档，实际消费者只使用生成契约。
4. **科学影响**。冻结光谱契约及五组历史结果通过现有核对命令。历史科学脚本与注册参考实现保留版本身份。
5. **未闭合项**。本机缺少 M1 冻结曝光清单。历史入口会按现有守卫报告产物缺失。
6. **接续**。在 GitHub Python 和前端矩阵中接入一致性审计，并完成独立复审。

### V09-06 架构守卫与本地验收

1. **改动**。增加十项架构审计，输出 JSON 与 Markdown。Python 版本矩阵在实际 pytest 覆盖报告生成后执行审计，保存报告供审查。
2. **能力**。自动核验八项科学预设、物理量字典映射、七类可执行任务、OpenAPI 类型、前端边界、兼容登记及既有循环约束。
3. **验证**。本地全栈验证的 114 项后端测试通过，独立的 83 项覆盖回归通过并产生 [报告](../docs/reports/architecture-compliance.md)。Ruff、mypy、前端锁文件安装、lint 与生产构建通过。五组历史正演逐位匹配，冻结 SpectrumV2 内容摘要复核通过。
4. **科学影响**。审计与 CI 只增加一致性检查。既有真实仪器与 EEDF 审批状态沿用科学门禁。
5. **未闭合项**。本地完整标记套件仍在运行。GitHub 远端矩阵与独立复审待验收。
6. **接续**。按固定提交审查任务的科学调用与界面结果，再核对全量测试及远端 CI。

### V09-06 首轮复审修订

1. **改动**。首轮独立审查基于 `e566112`，提出三项必修。修订涉及工作台模式与观测默认值、REST 和 CLI 的应用绑定、扫描归档与一致性守卫。文件清单见本轮提交。
2. **能力**。入口守卫检查七类任务及九条绑定路径，覆盖报告同时跟踪科学实现与应用调用。扫描可归档原生 NPZ 数组和运行清单，从运行面板下载与核验。兼容门户改用统一客户端。
3. **命令与结果**。定向覆盖回归 `111 passed, 1 warning`。十项架构检查通过，移除任务组及替换为无效 REST 入口均触发守卫。全栈验证的 114 项后端测试、Ruff、mypy 508 文件、前端 lint、生产构建和教材检查通过。浏览器核对 HiPIMS 的门控 ICCD 和 748–754 nm 默认值，扫描归档 `709bf3533386` 在刷新后找回，重放匹配且下载文件与原件的 SHA-256 一致。五组历史正演逐位匹配。
4. **科学影响**。恢复既有瞬态观测默认值。扫描对每组物理条件合成一次，对各仪器使用相同源谱。归档为合成数据，真实设备与实测标定沿用原审批状态。
5. **已知问题与未运行项**。此前完整标记套件在 Windows 得到 3564 通过、2 失败、37 跳过、367 过滤。两项失败分别为 M1 状态文件共享冲突和回环连接中断，所在文件单独复测共 39 项通过。修订后的完整回归和 GitHub 矩阵待结果。
6. **接续计划**。复审本轮固定提交，汇总完整回归。取得远端写入授权后发起 PR，按完整 CI 及独立复审结果决定合并。可按本轮提交回滚。

### V09-06 固定提交复审补修

1. **改动**。Codex Desktop／Windows，实际模型版本未暴露。对 `f0a0919` 的独立审查结论为 Critical 0、Required 2、Suggestion 0。修订归档加载、CLI 分派与架构守卫，文件清单见本轮提交。
2. **能力**。数组读取识别 NPZ 容器并验证成员类型。架构守卫逐项比较九条命令、任务与 REST 路径。测试通过实际 REST 和 CLI 分别调用其登记的同一应用用例。
3. **命令与结果**。定向回归 `112 passed, 1 warning`，十项架构检查通过。移除任一 `fit-line` 或 `sweep-replay` 绑定、错接另一 CLI 处理器均触发守卫。单独的归档异常与分派回归 `2 passed, 1 warning`。Ruff、mypy 508 文件及依赖守卫通过。
4. **科学影响**。只调整入口绑定与归档完整性处理。冷重放比较代码、数据来源和扫描结果身份，未升级现有科研证据等级。
5. **已知问题与未运行项**。`f0a0919` 上 Windows 完整标记套件为 3567 通过、2 失败、37 跳过、369 过滤，耗时 26 分 34 秒。失败为 M1 暴露并发测试的 `run.state.json` 读取权限冲突，以及 M1 恢复门户测试的回环连接中断（WinError 10053）。涉及的旧代码和用例与基线一致。补修版单独复测这两项均通过。补修版的 GitHub 双版本 Python 和前端矩阵待运行。
6. **接续计划**。交由全新只读会话核对最新固定提交。远端授权取得后提交 PR，合并以前记录独立复审及 CI 结果。可按本轮提交回滚。

### V09-06 归档读取错误补修

1. **改动**。Codex Desktop／Windows，实际模型版本未暴露。对 `0c6e68a` 的独立审查通过九条入口分派及删除、串接守卫。审查复现受密码保护的 NPZ 返回 500，本轮在公共数组读取层处理这类 ZIP 读取失败，并同步 README 的五个工作区说明。
2. **能力**。受密码保护的扫描归档通过 REST 下载或重放时返回 409，CLI 给出归档完整性错误。正常 NPZ 仍按清单校验和重放。
3. **命令与结果**。`pytest -q tests/test_v09_authoritative_entries.py::test_common_sweep_matches_api_and_batch tests/test_virtual_sweep_dataset.py` 为 `2 passed, 1 warning`。V0.8 分阶段用例、虚拟实验室和虚拟仪器回归为 `88 passed, 1 warning`。Ruff 与 mypy 508 文件通过。此前对 `0c6e68a` 的 CI 标记定向检查为 38 通过、7 过滤。
4. **科学影响**。校验文件可读性，不改变物理参数或数值数组。
5. **已知问题与未运行项**。GitHub 矩阵和最新提交的独立复审待验收。
6. **接续计划**。复审固定提交，在 GitHub CI 通过后按项目门禁决定合并。可按本轮提交回滚。

## 2026-12-16 V09.1-A 全仓科研能力盘点与迁移退役计划

1. **改动**。创建独立开发分支 `refactor/v091-architecture-consolidation`（基线 `main @ b2ea473`）。新增三份审计与计划文档：[能力总清单](../docs/V091_SCIENTIFIC_CAPABILITY_INVENTORY.zh.md)、[重复实现审计](../docs/V091_DUPLICATE_IMPLEMENTATION_AUDIT.zh.md)、[迁移与退役计划](../docs/V091_MIGRATION_AND_RETIREMENT_PLAN.zh.md)；同步登记 [TASKS.md](../TASKS.md) 与 [plan.md](plan.md)。本阶段按纪律禁止大规模删除与重构，零源码改动。
2. **能力**。完成全仓实测清点（508 Python 模块、130 包边、103 REST 操作 / 159 OpenAPI Schema、197 `arspec` CLI + 9 `workbench_cli`、68 前端 TS/TSX 文件、435 测试文件、7 个 `runs/` 子存储），形成 19 项科研能力 13 字段总清单、12 组重复实现 8 维度源码对照、19 组 AST 候选处置表、前端 33 文件与后端旧路由退役矩阵、Commit 1–9 分阶段实施路线及 3 项待负责人确认边界决策（D-01/D-02/D-03）。
3. **命令与结果**。
   - `ruff check .`：All checks passed!（0 错）；
   - `mypy src backend`：Success: no issues found in 508 source files；
   - `scripts/audit_package_imports.py --check`：`modules=508 package_edges=130`，V0.3 与 L0–L6 依赖边界通过；
   - `scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json`：`5 cases matched exactly.`；
   - `git rev-parse HEAD:src/arspectwin/spectra/contract_v2.py`：`7a450905fba892d1a7f920458a69256384c46160`；
   - `scripts.check_architecture_compliance`（输出至临时目录）：`Architecture checks: 10; failed: 0`；
   - 定向 V0.8-R / V0.9 / 虚拟实验室 pytest（8 文件）：`74 passed, 1 warning in 36.52s`；
   - 前端 `npm run lint`（oxlint）：0 warning / 0 error；`npm run build`（`tsc -b && vite build`）：通过；
   - `docs/textbook/verify_textbook.py` 通过（0 断链）；3 份新增 V09.1-A 审计文档与 `TASKS.md` 经 `check_markdown_file` 校验均 0 错。
4. **科学影响**。纯审计与规划阶段，零物理公式、数值算法、常数、契约或历史数据改动；`EXP-AR-v1.0.0`、`m2_eedf` `unreviewed` 与冻结 `contract_v2.py` 保持原状。
5. **已知问题与未运行项**。本轮未运行全库 3000+ 项全量 pytest 与远端 GitHub Actions CI；尚未推送远端。关键架构 P1 问题已登记：平铺 `VirtualPhysicsRequest` 双轨、`virtual_lab.py` 反向依赖 `TransientMolecularWorkbenchService`、宽波段 A1/A2/A3 被隔离在外挂 `BroadbandArISimulator.tsx`、`useMolecularWorkbench.ts` 仍在正式工作区调用 `/api/workbench-v07/*`、18 个历史页面藏于 `ResearchArchive.tsx`、前端无行为测试框架。
6. **接续计划**。先交付 Commit 1 审计汇报并确认 D-01（遗留门户前端边界）、D-02（11 个历史 M1/M2 只读路由收口方式）、D-03（前端行为测试运行器方案），随即进入 **V09.1-B（Commit 2）：`ScientificModelSpec` 权威化**。回滚时直接撤销 Commit 1 即可。


## 2026-12-16 V09.1-B 至 V09.1-H 全库架构收敛、能力统一与历史退役（Commit 2–9）

1. **改动**。在分支 `refactor/v091-architecture-consolidation`（基线 `main @ b2ea473`）按 Commit 2–9 分阶段落地：
   - Commit 2（`2b1bf73`）：扩展 `src/arspectwin/simulate/scientific_spec.py`、`capability_registry.py`、`layer_contracts.py` 与 `backend/virtual_lab.py`、`backend/routers/scene_lab.py`，新增 `tests/test_v091_scientific_model_spec.py`。
   - Commit 3（`b46bed7`）：新增 `src/arspectwin/simulate/task_registry.py`、`dispatcher.py`，派生 `authoritative_entries.py`，对齐 `backend/workbench_operations.py`、`workbench_cli.py`，新增 `tests/test_v091_task_registry_and_dispatch.py`。
   - Commit 4（`a9b5522`）：新增 `build_maxwellian_temperature_rate_selection`、`recommended_n2_rotational_cutoff`、`m2_public_sources.py`、`transient_source.py`、`multispecies_scene.py`、`infer/molecular_recovery.py`、`backend/errors.py`，迁移 N₂ $T _ {\mathrm{rot}}$ 与单线拟合至 `diagnostics_engine.py`，升级 `virtual_sweep.py` 直接消费 `ScientificModelSpec`，新增 `tests/test_v091_scientific_regressions.py`。
   - Commit 5–6（`39803fc`、`89c8326`）：新增 `backend/history_reader.py`、`backend/routers/history.py`、`tests/test_v091_history_archives.py`；彻底重构前端至 `frontend/src/{app,workspaces,components,api,hooks,types,utils}` 五大工作区与五层状态，新增 `frontend/tests/workbench.behavior.test.ts`。
   - Commit 7（`cdb8a3a`）：永久删除 54 个历史前端文件、35 个旧后端路由/服务及 17 个旧 HTTP 测试（单提交净删 22,116 行）；新增 `backend/code_identity.py`，将 `backend/main.py` 收敛至 5 个权威路由；重写 `scripts/check_forward_replay.py` 脱离 `backend.*` 依赖；重构 `scripts/run_ar_discharge.py` 接入 `ScientificModelSpec`。
   - Commit 8（`84888c2`）：新增 `backend/run_store.py`（`UnifiedRunManifest` / `v091_run_manifest/1`）与 `GET /api/run/manifests/{kind}/{run_id}`，在 `virtual_lab.py`、`diagnostics_engine.py`、`workbench_run_index.py` 建立 `parent_run_id` 血缘与独立仪器身份，新增 `tests/test_v091_run_management.py`。
   - Commit 9：升级 `scripts/check_architecture_compliance.py` 为 15 项自动化架构守卫并输出 `docs/reports/v091-architecture-compliance.{json,md}`，更新 `.github/workflows/ci.yml`（接入前端 `npm test` 与 V09.1 合规报告上传）、`tests/test_engineering_configuration.py`、15 篇教材路径指针与状态文档。
2. **能力**。全库建立单一权威科学模型契约（`ScientificModelSpec`）、Preset 与模型分离、单一可执行任务注册表与 7 算子显式分派器、REST/CLI 11 条用例同源执行、统一只读历史归档读取器、严格五大前端工作区与五层缓存隔离、统一运行清单与血缘追踪，以及 15 项覆盖 AST/路由/依赖/OpenAPI/前端/算法/覆盖率的 CI 架构守卫。
3. **命令与结果**。
   - `.venv\Scripts\python.exe -m ruff check .`：All checks passed!（0 错）；
   - `.venv\Scripts\python.exe -m mypy src backend`：Success: no issues found in 483 source files；
   - `.venv\Scripts\python.exe scripts/audit_package_imports.py --check`：`modules=483 package_edges=127`，V0.3 与 L0–L6 依赖边界通过，0 新增循环依赖；
   - `.venv\Scripts\python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json`：`5 cases matched exactly.`；
   - `git rev-parse HEAD:src/arspectwin/spectra/contract_v2.py`：`7a450905fba892d1a7f920458a69256384c46160`（冻结契约未变）；
   - 前端（`frontend/`）：`npm run lint`（oxlint 35 files）0 warning / 0 error；`npm run build`（`tsc -b && vite build`）41 modules 通过；`npm test`（Node v26.13.0 `node --test tests/*.test.ts`）`4 passed / 0 failed`；
   - 本地数据回归套件（`test_v091_*`、`test_v09_*`、`test_v08_r*`、`test_backend_*`、`test_v06_m2_eedf_scenes`、`test_engineering_configuration`）：`153 passed, 0 failed, 0 skipped`（102.35s）；
   - CI 等价全库带覆盖率套件（`-m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv" --cov=arspectwin --cov=backend`）：`3538 passed, 37 skipped, 359 deselected, 1 failed`（28m06s；唯一失败项为既有 Windows 回环偶发项 `tests/test_m1_recovery_platform.py::test_http_origin_capability_size_read_routes_and_owned_busy_gate` `WinError 10053`，该文件单独复跑 `11 passed in 4.37s`）；
   - 15 项自动化架构守卫（实测覆盖率模式 `--coverage-json v091-coverage.json`）：`V0.9.1 architecture checks: 15; failed: 0`；
   - `.venv\Scripts\python.exe docs/textbook/verify_textbook.py`：PASSED（23 篇教材 0 断链、0 缺失仓库路径）。
4. **科学影响**。全部已验证物理公式、常数、容差、求解器数学内核（Hund (b) vs 精确 3×3 $^3\Pi$ 三重态、Maxwellian CR vs 非 Maxwellian 查表 EEDF Klein–Rosseland、稳态 vs 刚性瞬态 CR、独立叠加 Ar/N₂ vs 耦合动力学、本征源谱 vs 仪器观测）均保持严格物理等价且未错误合并；`EXP-AR-v1.0.0` 保持 `PAUSED / BLOCKED` 只读隔离、`m2_eedf` 保持 `unreviewed`、`pyproject.toml` 保持 `0.2.0`、`data/raw/` 与 `reports/` 零破坏。
5. **已知问题与未运行项**。
   - 远端 GitHub Actions Linux（Python 3.12 / 3.13 + Node 22）CI 尚未触发（按规约未获授权前不推送远端/不创建 PR）；
   - 本地 `local_reports` / `local_processed_data` / `requires_prepared_venv` 359 条历史依赖本地大规模产物的用例在 CI 过滤下未运行（本地 raw 数据相关核心 153 条已全量实测通过）；
   - `backend/virtual_lab.py` 仍保留 2 个内部兼容平铺端点（`/api/scene-lab/virtual/{synthesize,observe}`）服务既有内部测试与过渡 CLI 别名（新前端已零调用），可于下一阶段完成外部依赖确认后彻底移除；
   - `src/arspectwin/` 内 6 组历史 M1/kinetics 模块级 SCC 循环依赖仍按基线棘轮锁死（零新增）。
6. **接续计划**。经负责人审查固定提交并授权后推送 `refactor/v091-architecture-consolidation`、创建 PR 并核验远端 GitHub Actions 全矩阵通过；若需回滚可按 Commit 1–9 任意边界回退至 `main @ b2ea473`。

## 2026-12-17 V0.9.2 P0 科学契约闭合（C01–C04）

执行环境：Antigravity／Windows；分支 `refactor/v092-contract-and-capability-closure`（基线 `main @ 4dce0cc`，PR #29 已合并）。

1. **改动**。
   - C01 四级覆盖域：`src/arspectwin/simulate/capability_registry.py`（`ModelCapabilityRecord` 拆分 `catalog_coverage_nm` / `executable_coverage_nm` / `validated_coverage_nm` / `diagnostic_coverage_nm` 并增加包含层级校验；`evaluate_scientific_compatibility` 收紧 Ar Boltzmann 可执行域至 190–1150 nm 且 `source_min_nm < 1100`、`source_max_nm > 200`，空气介质限制在 Peck–Reeder 185–1700 nm，超出核验域给出显式警告）。
   - C02 参数消费矩阵与透传修复：新增 `src/arspectwin/simulate/parameter_consumption.py`（7 类算子参数消费矩阵与预检器）；更新 `src/arspectwin/simulate/dispatcher.py`、`capability_registry.py`、`m2_public_sources.py`、`multispecies_scene.py`、`virtual_observation.py`、`backend/virtual_lab.py`、`frontend/src/api/generated/api.generated.ts`。
   - C03 前端防竞态与缓存失效：`frontend/src/hooks/workbenchState.ts`、`frontend/tests/workbench.behavior.test.ts`。
   - C04 运行血缘完整性校验：`backend/virtual_lab.py`（新增 `_verify_parent_source_run` 并在 `_observe_with_entry` 强制拦截）。
   - 回归测试与治理文档：新增 `tests/test_v092_p0_contract_closure.py`；登记 `tasks/plan.md`、`TASKS.md` 与 `tasks/todo.md`。
2. **能力**。
   - 消除 Ar Boltzmann 与空气色散“预检放行、执行越界崩溃”路径，前后端统一区分目录覆盖、可执行覆盖、核验覆盖与诊断覆盖四级波段。
   - `/api/scene-lab/virtual/capabilities` 透出全部 7 类算子参数消费矩阵；预检显式拒绝目标算子未消费参数（如稳态非 Ar Boltzmann 的自吸收/背景连续谱、瞬态 CR 未消费 `gaussian_sigma_m` 等）；M2 源谱正确消费 `wavelength_medium` / `photon_energy_convention` / `source_grid_points`，Ar/N₂ 独立叠加正确消费 `lorentz_hwhm_m` / `max_rotational_quantum`，瞬态 CR 观测链移除硬编码 `LEGACY_PHOTON_ENERGY_CONVENTION` 并消费请求中的 `photon_energy_convention`。
   - 前端状态机通过 `specRevision` / `instrumentRevision` 与请求序号丢弃乱序/过期异步响应；修改仪器参数、开关、噪声或随机种子时立即失效旧观测与兼容性结果，同时严格保留物理源谱缓存不重算等离子体动力学。
   - 观测运行绑定 `parent_run_id` 时强制核验 12 位十六进制格式、归档存在性、纯物理源谱类型、磁盘 SHA-256 完整性（篡改返回 409）、源谱哈希及五元物理/数值身份匹配（错配/非源谱/不存在返回 422）。
3. **命令与结果**。
   - `.venv\Scripts\python.exe -m pytest --basetemp <scratch>\pytest-v092-p0-v2 tests/test_v092_p0_contract_closure.py -v`：`14 passed, 0 failed, 0 skipped`；
   - `.venv\Scripts\python.exe -m pytest --basetemp <scratch>\pytest-v092-reg tests/test_v08_r*.py tests/test_v09*.py -q`（13 个文件）：`103 passed, 0 failed, 0 skipped`；
   - `.venv\Scripts\python.exe -m pytest --basetemp <scratch>\pytest-v092-backend tests/test_backend_diagnostics.py tests/test_backend_experiment_interface.py tests/test_backend_hardening.py tests/test_backend_run_paths.py tests/test_backend_static.py tests/test_backend_virtual_lab.py -q`：`42 passed, 1 skipped, 0 failed`（跳过项为沙盒环境下 Windows junction 权限拒绝 `tests/test_backend_run_paths.py:87`）；
   - `frontend/`：`npm run lint`（`oxlint`）0 warning / 0 error；`npm run build`（`tsc -b && vite build`）41 modules 通过；`npm test`（`node --test tests/*.test.ts`）`6 passed, 0 failed`；
   - `.venv\Scripts\python.exe -m ruff check .`：All checks passed!（0 错）；
   - `.venv\Scripts\python.exe -m mypy src backend`：Success: no issues found in 484 source files；
   - `.venv\Scripts\python.exe -m scripts.audit_package_imports --check`：`modules=484 package_edges=127`，V0.3 与 L0–L6 边界通过；
   - `.venv\Scripts\python.exe -m scripts.check_architecture_compliance`：`V0.9.1 architecture checks: 15; failed: 0`；
   - `.venv\Scripts\python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json`：`5 cases matched exactly.`；
   - `git hash-object src/arspectwin/spectra/contract_v2.py`：`7a450905fba892d1a7f920458a69256384c46160`（冻结契约字节未变）；
   - `.venv\Scripts\python.exe docs/textbook/verify_textbook.py`：PASSED（23 篇教材 0 断链、0 缺失仓库路径）；`TASKS.md` 全文及本轮 `tasks/plan.md`、`tasks/todo.md` 新增段落 GFM 数学公式与链接核验 0 错。
4. **科学影响**。未修改任何已验证物理公式、常数、截面数据、拟合边界或容差；Ar Boltzmann 默认行为、v03 五组历史正演、`EXP-AR-v1.0.0` `PAUSED / BLOCKED` 隔离、`m2_eedf` `unreviewed` 状态与软件包版本 `0.2.0` 全部保持不变。仅闭合配置到算子的参数透传缺口、收紧未验证/不可执行域预检并强化血缘完整性验证。
5. **已知问题与未运行项**。
   - 本轮为 V0.9.2 P0（C01–C04）交付，P1（C05–C10）与 P2（C11）尚未开始；
   - 未运行 3500+ 项全库标记 pytest 与远端 GitHub Actions CI；尚未推送远端或创建 PR；
   - `tests/test_backend_run_paths.py:87` 在当前沙盒下因 Windows junction 创建权限跳过 1 项。
6. **接续计划**。向负责人汇报 P0（C01–C04）实测证据，经确认后在同一任务分支继续推进 P1（C05–C10）与 P2（C11）；如需回滚可直接撤销本提交退回 `main @ 4dce0cc`。

## 2026-12-17 V0.9.2 P1 前端科研能力闭环、平铺接口弃用治理、19 项守卫与浏览器 E2E（C05–C10）

执行环境：Antigravity／Windows；分支 `refactor/v092-contract-and-capability-closure`（基线 `c159fe7`，上游 `main @ 4dce0cc`）。

1. **改动**。
   - C05 / C06 / C07 前端工作台与状态机：`frontend/src/types/scientific-model.ts`、`frontend/src/hooks/workbenchState.ts`、`frontend/src/workspaces/simulation/ModelSpecForm.tsx`、`frontend/src/workspaces/simulation/SimulationWorkspace.tsx`、`frontend/src/workspaces/simulation/SourceResultView.tsx`、`frontend/src/workspaces/virtual-experiments/VirtualExperimentsWorkspace.tsx`、`frontend/src/workspaces/analysis/AnalysisWorkspace.tsx`、`frontend/src/workspaces/system/SystemWorkspace.tsx`、`frontend/tests/workbench.behavior.test.ts`。
   - C08 平铺遗留端点治理：`backend/routers/scene_lab.py`、`docs/v09_compatibility_registry.json`。
   - C09 19 项架构守卫与回归测试：`scripts/check_architecture_compliance.py`、新增 `tests/test_v092_p1_governance_and_guards.py`。
   - 治理记录：`TASKS.md`、`tasks/todo.md`。
2. **能力**。
   - 五大科研工作区对齐 C02 7 算子参数消费矩阵：`ModelSpecForm` 按 `capability.executable_coverage_nm` 动态约束波长输入并完整呈现四级覆盖域及超核验域/空气 Peck–Reeder 色散告警；补齐 Ar Boltzmann 展宽/连续谱/光程/光子能量/Ar II 模式、M2 `onset_policy`/线宽/网格/EEDF、N₂ 与 Ar/N₂ 线宽/`max_rotational_quantum`/光程、瞬态 CR 驱动/ODE 容差/轨迹摘要、虚拟仪器精细参数与自定义配置保存/加载、多仪器扫描、共享光谱快速谱线识别，以及系统页四级覆盖域表与 7 算子参数消费矩阵。
   - 切换 `wavelength_medium` 时前端自动同步虚拟仪器波长介质并提示；源谱与仪器观测窗口失配时显示明确告警，并提供一键调用 `/api/scene-lab/virtual/adapt-instrument-window` 自动适配，严格保留物理源谱缓存不重算动力学。
   - 三个平铺遗留端点（`/api/scene-lab/virtual/{check-compatibility,synthesize,observe}`）在 OpenAPI 标记 `deprecated=True`，返回 `Deprecation: true`、`X-ArSpecTwin-Deprecated-Endpoint: true`、`X-ArSpecTwin-Successor-Endpoint` 与 `X-ArSpecTwin-Sunset-Phase: V1.0.0`，并在兼容性台账登记退役计划（禁止新前端调用）。
   - 架构合规守卫从 15 项扩展至 19 项，固化四级覆盖域包含关系、7 算子消费矩阵与预检拦截、父源谱血缘完整性验证及平铺遗留端点弃用治理的自动化回归拦截。
3. **命令与结果**。
   - `.venv\Scripts\python.exe -m ruff check .`：All checks passed!（0 错）；
   - `.venv\Scripts\python.exe -m mypy src backend`：Success: no issues found in 484 source files；
   - `.venv\Scripts\python.exe -m scripts.audit_package_imports --check`：`modules=484 package_edges=127`，V0.3 与 L0–L6 依赖边界通过；
   - `.venv\Scripts\python.exe -m scripts.check_architecture_compliance --output-dir <scratch>\compliance-v092-p1`：`V0.9.1 architecture checks: 19; failed: 0`；
   - `.venv\Scripts\python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json`：`5 cases matched exactly.`；
   - `git hash-object src/arspectwin/spectra/contract_v2.py`：`7a450905fba892d1a7f920458a69256384c46160`（冻结契约字节未变）；
   - `.venv\Scripts\python.exe -m pytest --basetemp <scratch>\pytest-v092-p1-all <20 个 V0.8-R / V0.9.x / backend 测试文件> -q`：`161 passed, 1 skipped, 0 failed`（132.11s；唯一跳过为当前沙盒 Windows junction 权限 `tests/test_backend_run_paths.py:87`）；
   - `frontend/`：`npm run lint`（`oxlint` 35 files）0 warning / 0 error；`npm run build`（`tsc -b && vite build`）41 modules 通过；`npm test`（`node --test tests/*.test.ts`）`7 passed, 0 failed`；
   - 真实浏览器 E2E（本地 `uvicorn backend.main:app --host 127.0.0.1 --port 8192` 托管 `frontend/dist`，结束后已停服）：五大工作区全流程通过（四级覆盖域展示、空气介质自动同步、源谱合成 `34a0d23a1bb6` / `physics_cache_id: 0664c80b9148`、缓存命中观测 `7466c26bd62b` 复用源谱且绑定 `parent_run_id: 34a0d23a1bb6`、双轴参数扫描泄漏审计 PASS、快速谱线识别 10 峰、单线轮廓拟合 `fitted`、N₂ $T _ {\mathrm{rot}}$ 诊断收敛 `692.8 K`、冷重放校验 `确定性重放完全一致`、45 条历史只读归档、`EXP-AR-v1.0.0` `PAUSED / BLOCKED` 与 7 算子消费矩阵）；浏览器 0 控制台/页内异常，Uvicorn 服务端日志确认全部 25 条请求返回 `200 OK` 且零调用已弃用平铺端点；
   - `.venv\Scripts\python.exe docs/textbook/verify_textbook.py`：PASSED（23 篇教材 0 断链、0 缺失仓库路径）；`TASKS.md` 全文及本轮 `tasks/todo.md` 新增段落 GFM 数学公式与链接核验 0 错。
4. **科学影响**。未修改任何已验证物理公式、常数、截面数据、拟合边界、容差或历史冻结产物；前端坚持零科学计算、零数据伪造，所有窗口适配、谱线识别、拟合与重放校验均委托权威后端与核心科学算子；`EXP-AR-v1.0.0` 维持 `PAUSED / BLOCKED` 只读隔离、`m2_eedf` 维持 `unreviewed`、软件包版本维持 `0.2.0`。
5. **已知问题与未运行项**。
   - P2（C11：V0.9.2 验收报告、正式刷新 `docs/reports/` 合规产物及 $G _ {\mathrm{next}}$ 准入门禁结论）尚未执行；
   - 未运行 3500+ 项全库标记 pytest 与远端 GitHub Actions CI；尚未推送远端或创建 PR；
   - `tests/test_backend_run_paths.py:87` 在当前沙盒下因 Windows junction 权限跳过 1 项。
6. **接续计划**。向负责人汇报 P1（C05–C10）代码、19 项架构守卫与真实浏览器 E2E 证据，经确认后执行 **P2（C11）** 收口验收报告与 $G _ {\mathrm{next}}$ 结论；如需回滚可直接撤销本提交退回 `c159fe7`。

## 2026-12-17 V0.9.2 P2 验收整改报告、实测覆盖合规刷新与 $G _ {\mathrm{next}}$ 收口（C11）

执行环境：Antigravity／Windows；分支 `refactor/v092-contract-and-capability-closure`（基线 `caf40ef`，上游 `main @ 4dce0cc`）。

1. **改动**。
   - 合规报告与脚本：`scripts/check_architecture_compliance.py`（标题与摘要更新为 V0.9.2 19 项守卫，保留既有输出文件名兼容 CI）、`docs/reports/architecture-compliance.{json,md}`、`docs/reports/v091-architecture-compliance.{json,md}`（以实测覆盖率 `v092-coverage.json` 刷新）。
   - 验收报告与项目状态：新增 `docs/V092_ACCEPTANCE_REMEDIATION_REPORT.zh.md`；同步更新 `docs/README.md`、`docs/project_status.zh.md`、`docs/project_status.en.md`、`CHANGELOG.md`、`TASKS.md` 与 `tasks/todo.md`。
2. **能力**。
   - 完整交付 V0.9.2 C01–C11 闭环验收报告，逐项对照 V0.9.1 审查发现、19 项自动化架构守卫（实测覆盖模式）、五大工作区真实浏览器 E2E 与保留科学边界，并给出严格的本地/远端分层 $G _ {\mathrm{next}}$ 准入判定。
   - 正式刷新仓库内 `docs/reports/` 19 项架构合规报告并保持 `.github/workflows/ci.yml` 产物上传契约完全兼容。
3. **命令与结果**。
   - 21 文件带覆盖率回归（`test_v08_r*.py`、`test_v09*.py`、6 个 `test_backend_*.py`、`test_engineering_configuration.py`）：`165 passed, 1 skipped, 0 failed`（108.79s；唯一跳过为 Windows 沙盒 junction 权限 `tests/test_backend_run_paths.py:87`）；
   - `.venv\Scripts\python.exe -m scripts.check_architecture_compliance --coverage-json <scratch>\v092-coverage.json`：`V0.9.2 architecture checks: 19; failed: 0`（`coverage_mode=measured`）；
   - `.venv\Scripts\python.exe -m ruff check .`（0 错）、`mypy src backend`（484 文件 0 错）、`scripts.audit_package_imports --check`（484 模块 / 127 包边通过）、`scripts.check_forward_replay`（`5 cases matched exactly.`）、`tests/test_v092_p1_governance_and_guards.py` + `tests/test_engineering_configuration.py`（`6 passed`）；
   - `.venv\Scripts\python.exe docs/textbook/verify_textbook.py`（PASSED，23 篇教材 0 断链、0 缺失仓库路径），全部新增/修改 Markdown 的 GFM 数学公式与纯 CRLF/LF 行尾核验 0 错。
4. **科学影响**。纯验收收口与文档/报告刷新阶段，未修改任何物理模型、数值算法、常数、容差、冻结 `contract_v2.py`（`7a450905fba892d1a7f920458a69256384c46160`）、`pyproject.toml`（`0.2.0`）、`EXP-AR-v1.0.0`（`PAUSED / BLOCKED`）或 `m2_eedf`（`unreviewed`）。
5. **已知问题与未运行项**。
   - 3500+ 项 CI 等价全量 pytest 尚未在本机重跑，远端 GitHub Actions（Python 3.12 / 3.13 + Node 22）矩阵待负责人授权推送分支与创建 PR 后触发；
   - `tests/test_backend_run_paths.py:87` 在当前 Windows 沙盒下因目录联接权限跳过 1 项；
   - 三个平铺遗留端点按 C08 登记在 `V1.0.0` 日落移除。
6. **接续计划**。向负责人交付 V0.9.2 全套（P0 + P1 + P2）实测证据与 [V0.9.2 验收整改报告](docs/V092_ACCEPTANCE_REMEDIATION_REPORT.zh.md)，经确认后决定是否在本机补跑全量 CI 等价测试，或授权推送 `refactor/v092-contract-and-capability-closure` 并发起 PR 至 `main`；如需回滚可按 `c159fe7`（P0）、`caf40ef`（P1）或本 P2 提交独立撤销。

### V0.9.3 A 基线审计

1. **改动**。Codex Desktop Windows，宿主未暴露实际模型版本。基于 `0246d5e` 建立独立任务分支，登记阶段验收。
2. **能力**。审计定位 `withTrackedValue` 继承过期来源、`runParameterSweep` 缺失仪器和表单版本，以及光学派生绕过共享控制器。按 [仪器契约](../docs/V08H_INSTRUMENT_CONTRACT.zh.md)、[架构](../docs/ARCHITECTURE.md) 和能力矩阵核对。
3. **命令与结果**。`npm test` 为 7 通过。三个 V0.9.2 P0/P1 与工程配置文件合计 20 通过、1 条既有 Starlette 警告。PR #30 的 Python 双版本和前端常规 CI 已通过。
4. **科学影响**。审计阶段仅登记问题和验证基线。物理与仪器算子使用既有契约。
5. **已知问题与未运行项**。V0.9.2 PR 仍开放。V0.9.3 的端到端、完整 CI 与独立复审等待候选提交。
6. **接续计划**。先修参数来源和现有状态守卫，再核对参数矩阵、复现与 E2E。阶段提交可独立撤销。

### V0.9.3 B 参数来源补修

1. **改动**。Codex Desktop Windows，宿主未暴露实际模型版本。修改仪器追踪契约、生成的 OpenAPI 类型和手动编辑入口。
2. **能力**。标定值被改写后进入未审核的用户假设状态，旧值与不确定度只留在历史证据字段。派生值使用后端返回的来源和原始数值。仪器编辑解除整套标定配置的有效状态。
3. **命令与结果**。`npm test` 9 通过，lint 和生产构建通过。仪器及后端专项 29 通过、1 条既有警告。Ruff、mypy 和五组历史正演对照通过。
4. **科学影响**。光栅派生入参和公式沿用核心实现。手动值不借用历史标定的有效域、误差或审核状态。无历史证据的现存追踪项维持原序列化字段。
5. **已知问题与未运行项**。新增可选字段需 Pydantic 2.12 的条件序列化。共享异步状态、端到端、完整 CI 及独立复审待验证。
6. **接续计划**。接入扫描和光学派生的快照与失效，随后核对参数矩阵与运行元数据。本提交可独立撤销。

### V0.9.3 B 配置快照与异步失效

1. **改动**。Codex Desktop Windows，宿主未暴露实际模型版本。共用控制器接管扫描草稿与光栅推导请求，补充源谱、观测、扫描和光栅的请求快照。
2. **能力**。扫描与观测独立记录状态。源谱、仪器、扫描草稿或光栅几何发生相关变化后，旧响应不能写回。光栅计算记录后端实际使用的几何及参考波长。改几何时撤销已过期的推导宽度。
3. **命令与结果**。前端行为测试 11 通过，lint 与生产构建通过。后端和契约专项 36 通过、1 条既有警告。Ruff、mypy 484 文件通过。合成光栅对照中，显式参考波长与波段中点的既有数值输出一致。
4. **科学影响**。扫描接收与源谱合成相同的数值选项，沿用后端消费和适用域检查。光栅公式和卷积算子继续复用已有实现。
5. **已知问题与未运行项**。扫描轴可选项和数值边界仍须接到同一后端规范。浏览器自动化、GitHub 矩阵和固定提交独立复审待验证。
6. **接续计划**。收敛轴校验和编辑控件，完成产物追溯、E2E 与交付。可独立回滚本提交。

### V0.9.3 B–E 参数契约、归档、浏览器与交付候选

1. **改动**。Codex Desktop Windows，宿主未暴露实际模型版本。接通科学规格、生成类型、共享异步状态、归档恢复和 GitHub 浏览器任务，更新 Python、OpenAPI 与 Web 包元数据为 `0.9.3`。
2. **能力**。扫描使用当前参数消费规则逐工况校验。保存操作过期时仅更新归档清单。配置恢复核验文件和请求，前端编辑采样宽度会解除之前的覆盖值。统一清单读取已入档的扫描代码与数据身份。收敛合成诊断请求并删除两个无引用类型。
3. **命令与结果**。首轮定向带覆盖回归 168 通过、1 条已有 Starlette 弃用警告。实测 19 项架构守卫通过。阶段补修的定向 Python 27 项、前端行为 15 项、Chromium 端到端 2 项、五组历史正演、Ruff 与 mypy 484 文件通过。L0–L6 依赖边审计为 484 模块和 127 包边。最新候选的独立复审与远端全量结果以交付 PR 为准。
4. **科学影响**。明确科学规格的取值、单位、校验、消费和归档过程。沿用物理公式、冻结光谱契约、已批准标定与实验门禁，模拟结果沿用既有实验验证属性。
5. **已知问题与未运行项**。早期平铺归档缺结构化模型时仍可检查和下载原产物，恢复到编辑器会明确报错。`m2_eedf` 仍为 `unreviewed`，`EXP-AR-v1.0.0` 仍为 `PAUSED / BLOCKED`。V0.9.2 上游合并及最终 CI 状态见交付 PR。
6. **接续计划**。按候选提交独立复审并运行 GitHub 完整检查。V0.10 工程准入、主线合入与真实设备门禁分别记录。回滚可按本轮各阶段提交撤销，软件归档留在本机受管目录。

### V0.9.3 D/E 固定提交复审补修

1. **改动**。Codex Desktop Windows，宿主未暴露实际模型版本。`04b4e5f` 在全新只读审查中报告 Critical 0、Required 4、Suggestion 1。对光学配置、丰度换算、连续谱参数以及诊断草稿分别补修。
2. **能力**。重新加载时核对源谱参考波长，后端拒绝失效光栅带宽。Ar II 两种表示使用后端转换结果。连续谱关闭最后一个分量时清理未消费的参数。拟合和分子诊断持久化各自草稿，过期结果与错误独立隔离。
3. **命令与结果**。首个候选独立运行两组 pytest 为 21 和 45 通过，前端 15 通过、Chromium 2 通过，五组正演精确匹配。补修后带覆盖回归 171 通过、19 项架构守卫实测通过。最终轮移除 E2E 末尾多余的结束符，重新通过 lint、前端 16 项行为测试、生产构建和无端口争用的 Chromium 4 项端到端测试。Ruff、mypy、生成类型与教材校验通过。完整证据在 [PR #31](https://github.com/linkeyFuns/ArSpecTwin/pull/31) 以提交为单位记录。
4. **科学影响**。持续复用既定换算、光学推导和辐射算子，对实际不参与计算的配置拒绝在预检，实验审批与冻结谱契约保持原证据。
5. **已知问题与未运行项**。上游 V0.9.2 [PR #30](https://github.com/linkeyFuns/ArSpecTwin/pull/30) 尚未合并，当前交付以其固定实现为基线。旧版归档用原代码及数据复验。
6. **接续计划**。独立复审新固定提交并重新运行 PR 检查和未过滤 GitHub Actions，按结果判定 V0.10 工程门槛。变更可按阶段提交撤销。

### V0.9.3 旧光学格式复审闭环

1. **改动**。Codex Desktop Windows，宿主未暴露实际模型版本。独立审查从 `ffc8da7` 解包复现 V0.9.2 旧格式缺口。新增活跃配置、预检与归档回放的针对性处理。
2. **能力**。无来源及光学参考的旧推导带宽可从原档案检查。加载到编辑器时清除活动值并保留历史证据。新观测和扫描明确拒绝仍带旧值的配置。已校验的历史运行可继续使用原请求回放。
3. **命令与结果**。FastAPI 预检、观测、扫描及冷重放等专项 43 通过，前端行为 16 通过，真实 Chromium 4 通过。五组历史正演精确匹配，OpenAPI 生成声明、Ruff、mypy 与生产构建通过。完整实测和远端链接在 [PR #31](https://github.com/linkeyFuns/ArSpecTwin/pull/31) 以固定提交登记。
4. **科学影响**。光学公式和波长介质规则继续沿用，草稿状态不借用旧来源。原归档字节、模型定义与实验审批门禁保持原证据。
5. **已知问题与未运行项**。合成诊断和实验设计的未提交草稿在切换工作区后回到初始值。真实设备与外部放电验证不在本轮实测范围内。
6. **接续计划**。独立复审新候选、运行完整 GitHub 检查，保留 V0.9.2 上游 PR 的血缘，并据此报告 V0.10 工程准入。

### V0.9.3 追加审查与多智能体交接规范

1. **改动**。Codex Desktop Windows，宿主未暴露实际模型 ID。固定审查 `dccf274` 相对 `0246d5e`。本地文档分支 `codex/v093-agent-handoff` 更新 AGENTS、协作流程和 PR 模板，补充下一轮接手建议及验收条件。
2. **能力**。每轮计划记录接手平台、具体模型、工作模式、推理档、选择理由和验收。实现者和独立审查者按实际工具及权限分工。
3. **命令与结果**。本轮定向 pytest 25 通过、1 条既有 Starlette 弃用警告，Node 行为测试 16 通过。独立审查的定向 pytest 36 通过，Chromium 4 通过，Ruff、mypy 484 文件和五组历史正演通过。`TestClient` 复现真空 Ar DCMS 连续谱在零电子密度时扫描轴公布 0 为可用下界、预检返回兼容、合成与扫描都返回 422。只接受手动展宽的 N₂ SPS 设置为多普勒展宽时，扫描轴接口仍提供气体温度，预检和执行拒绝。GitHub 双版本和全量工作流通过的记录仍绑定 `dccf274`。
4. **科学影响**。独立审查用合成响应夹具复现，真空响应峰随配置加载被直接解释为同数值的空气波长。763–764 nm 窗口的期望计数和约为 19048，按原真空坐标变换后的对照约为 24。此为软件数值复现。另一个必修来自扫描轴、预检与算子的参数适用域不一致。
5. **已知问题与未运行项**。独立结论为 Critical 0、Required 2、Suggestion 1。恢复旧归档可能按共用的 `preset_id` 显示错误模板名称，返回的物理规格保留原值。追加观察到 Ar II 以单电离分数配置时，密度比扫描轴的当前值显示为空。PR #31 为草稿，依赖仍开放的 PR #30。真实实验审批仍在各自的科学门禁。
6. **接续计划**。从 `dccf274` 开展新一轮补修。推荐 Antigravity · Gemini Neon · 可写实施、High，账号不可用时由 Codex · `gpt-6.3-astra` · 可写实施、`high` 接手。随后由 DeepSeek · `deepseek-v4-pro` · 全新只读审查、Thinking 复核介质坐标与扫描边界。理由、范围及验收命令见 [下一轮计划](plan.md#v093-追加审查后的下一轮计划)。本次规范和计划可按文档提交撤销。

### V0.9.3 仪器介质与扫描适用域补修

1. **改动**。Codex Desktop Windows，宿主未暴露实际模型 ID。基线为 PR #31 的 `dccf274`，沿用 `4d1c19c` 的多智能体交接规范。两项修复分别提交，可独立撤销。
2. **能力**。保存、恢复及切换源谱时保留仪器的响应曲线、波长相关带宽、当前及历史标定和原介质。跨介质观测及窗口适配给出明确错误。扫描轴、预检与求解共享适用域。真空 Ar 连续谱密度下界为开区间，N₂ 展宽选项超出算子支持时返回空轴列表，真空下不支持的 `explicit_4s_metastable_override` 保留参数名。Ar II 分数配置的轴当前值按既有密度比转换显示。
3. **命令与结果**。定向 `pytest` 52 通过，有一条既有 Starlette 弃用警告。`npm test` 17 通过，生产构建、lint、Chromium 端到端 5 项通过。Ruff、mypy 484 文件、OpenAPI 生成类型校验和五组历史正演精确对照通过。独立复审与 GitHub 检查在 [PR #31](https://github.com/linkeyFuns/ArSpecTwin/pull/31) 按固定提交记录。
4. **科学影响**。保留仪器曲线坐标与证据身份。宽波段正演公式、数值算法、实验验证属性和冻结光谱契约沿用原实现。跨介质用例是明确标记的合成夹具。
5. **已知问题与未运行项**。旧归档可能出现模板标签不精确的既有建议项。全量测试按 GitHub 工作流记录。上游 [PR #30](https://github.com/linkeyFuns/ArSpecTwin/pull/30) 与 V0.9.3 的准入分别核对。
6. **接续计划**。先对本轮固定候选做全新只读复审，通过后更新 PR #31。完成后推荐 DeepSeek · `deepseek-v4-pro` · Thinking 只读核对 PR #30、PR #31 的基线与 CI 绑定，以及 V0.10 的工程准入。DeepSeek 账号可用性待核实，备选为 Codex · `gpt-6.3-astra` · 只读审查、`high`。以 PR #31 实际发布 SHA 为起点，确认上游主线血缘、当前 SHA 的检查和合并顺序，并记录仍需负责人的决定。该任务以对照证据和依赖关系为主，适合独立复核。

### V0.9.3 合并收口与 V0.10 工程准入核对

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与版本。核对 PR #30 上 3 处 Codex 复审发现（P1 手动编辑冒用 calibrated 身份、P2 模板切换残留数值选项、P2 过期仪器适配响应不清 pending），确认 PR #31 已全部修复（`frontend/src/utils/instrumentEvidence.ts` 的 `withTrackedValue`/`editInstrument`、`SET_PRESET_SPEC` 重置数值选项、reducer 在修订失效时清除 `pending`）。将 PR #31 base 由 V0.9.2 分支重定向至 `main` 并转 ready，按顺序合并 PR #30（`0246d5e` → `ce4195a`）与 PR #31（`b0eb845` → `ce43fb7`）；两个特性分支随合并自动删除。更新 `TASKS.md`、`tasks/todo.md`、`docs/project_status.{zh,en}.md` 与 [V0.9.3 验收报告](../docs/V093_WORKBENCH_ACCEPTANCE.zh.md) 状态，触发 `workflow_dispatch` 全量矩阵（run 50453336089，`main @ ce43fb7`）。零源码改动。
2. **能力**。`main` 同时包含 V0.9.2（四级覆盖域、7 算子参数消费矩阵、`parent_run_id` 血缘校验、19 项架构守卫、Chromium E2E）与 V0.9.3（仪器活动/历史证据分离、异步请求快照、扫描适用域统一、归档配置恢复、版本 `0.9.3`）。两级基线整合完成，V0.10 工程准入待全量矩阵结果确认。
3. **命令与结果**。PR #30 CI：`frontend`、`quality (3.12)`、`quality (3.13)` 均 success；PR #31 CI：`frontend` 57s、`quality (3.12)` 19m0s、`quality (3.13)` 23m18s 均 pass；`contract_v2.py` blob 在 `0246d5e` 与 `b0eb845` 均为 `7a450905fba892d1a7f920458a69256384c46160`；血缘 `main→v092` 3 提交、`v092→v093` 13 提交线性。`workflow_dispatch` run 50453336089（quality 3.12/3.13、frontend、full）在 `ce43fb7` 上运行：成功（`quality (3.12)`、`quality (3.13)`、`frontend`、`full` 四项均 success；`full` 任务 `3546 passed, 414 skipped, 16 warnings`）。`python docs/textbook/verify_textbook.py` 通过（23 篇教材、0 断链）。本机未预置 `.venv`，未本地重跑全量套件。
4. **科学影响**。未更改任何物理公式、常数、数值算法、容差或冻结光谱契约；`EXP-AR-v1.0.0` 保持 `PAUSED / BLOCKED`，`m2_eedf` 保持 `unreviewed`。PR #30 的 P1 涉及证据身份（手动改值不得沿用 `calibrated` 审核身份），其修复随 PR #31 合入，历史标定移入 `previous_evidence`。版本元数据按 V0.9.3 交付由 `0.2.0` 更新为 `0.9.3`。
5. **已知问题与未运行项**。全量矩阵 run 50453336089 结果：成功（`quality (3.12)`、`quality (3.13)`、`frontend`、`full` 四项均 success；`full` 任务 `3546 passed, 414 skipped, 16 warnings`）。早期无结构化规格归档恢复到编辑器返回 409；三个平铺端点日落阶段 V1.0.0；本地未运行依赖 `reports/`、`data/raw/` 的测试；`docs/project_status.en.md` 此前缺少 V0.9.3 条目（本轮补入合入与准入摘要）。仍需负责人决定：V0.10 范围（新物理模型与实验验证域）、发布里程碑与 tag、独立复审账号可用性（DeepSeek `deepseek-v4-pro` 待核实）。
6. **接续计划**。V0.10 主线物理扩展的工程前提（两级基线整合 `ce4195a`/`ce43fb7`、最终提交独立复审 `b0eb845`、GitHub 完整检查 run 50453336089）闭合后，进入 V0.10 范围界定与登记。接手建议：任务与起始提交｜V0.10 工程准入核验与范围登记，起点 `main @ ce43fb7`；智能体或平台｜Codex Desktop（备选 DeepSeek，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选 `deepseek-v4-pro`）；工作模式与推理档｜规划 + 文档、`high`（备选只读审查、Thinking）；选择理由｜以对照两级基线与 CI 证据界定新物理范围，且与实现者分离以防自证；交付与验收｜在 `tasks/plan.md` 登记 V0.10 验收条件、列出需负责人决定的事项（新物理模型与实验验证域、早期归档兼容、平铺端点日落、发布里程碑），以 `ce43fb7` 全量矩阵成功与冻结契约指纹作为起点证据。真实设备 E4–E6 与 `EXP-AR` 门禁独立维持。

### V0.10-A 科学计算边界修复与 Ar II 动力学模型开发准备

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。基于 `main@56befab` 新建分支 `feat/v010a-science-boundary`。P1 修复：`VirtualInstrumentConfig` 新增可选 `ilsf_fwhm_domain_nm` 物理波长定义域及 `has_wavelength_dependent_ilsf` / `freeze_ilsf_domain` / `with_observation_band`；`_clamped_ilsf_curve_nm` 支持显式定义域并逐字节保留旧路径；`AdaptInstrumentWindowRequest.resolve` 与前端 `editInstrument` 冻结/锚定定义域；重新生成 OpenAPI 类型。新增 `tests/test_v010a_ilsf_domain.py` 与前端行为测试。文档：新增 [V0.10-A Ar II 数据可用性审查](../docs/V010A_ARII_DATA_AUDIT.zh.md)、[V0.10 科学模型扩展方案](../docs/V010_MODEL_EXTENSION_PLAN.zh.md)、[V0.10-A 验收报告](../docs/V010A_ACCEPTANCE_REPORT.zh.md)；登记 `tasks/plan.md`、`TASKS.md`、`CHANGELOG.md`、`docs/project_status.{zh,en}.md`、`docs/README.md`、`V08H_INSTRUMENT_CONTRACT.zh.md`，同步 `V093_WORKBENCH_ACCEPTANCE.zh.md` 最终测试数量与 CI 警告记录。零科学公式与速率改动。
2. **能力**。变化线宽 ILSF 在窗口、偏置或适配编辑后保持物理波长坐标与来源/审核状态；固定线宽与旧配置不需要定义域且 `config_sha256` 不变；旧归档原样重放。交付 Ar II 数据四态矩阵与模型层次 A–D 设计；确认仓库无 Ar II 碰撞/电离/复合数据，`ARII-POP` 维持 `IN_PROGRESS`，`V04-W2`/`ARII-EXP` 维持 `BLOCKED`。
3. **命令与结果**。`ruff check .` 通过；`mypy src backend` 484 文件无错；`audit_package_imports --check` 通过（484 模块/127 包边）；`generate_openapi_types --check` 一致；`tests/test_v010a_ilsf_domain.py` 14 passed；相关回归 68 passed / 5 skipped；带覆盖率回归（24 文件，含 EEDF 网络与瞬态 CR）201 passed / 51 skipped / 1 warning；19 项架构守卫实测 `failed: 0`；前端 `npm ci` 后 lint 0 warnings/0 errors（37 files）、build 通过、`npm test` 18 passed、Chromium E2E 5 passed；`verify_textbook.py` 通过；改动/新增文档 `check_markdown_file` 0 错；`contract_v2.py` blob 仍 `7a450905fba892d1a7f920458a69256384c46160`。五组历史正演与全量 pytest 未本地运行（缺 `data/raw/` 与 `reports/`），由有数据开发机与 PR/CI 复核。
4. **科学影响**。未改动任何已验证物理公式、常数、卷积/插值算法或冻结契约；旧配置沿用原波段锚定算法与原 `config_sha256`；新定义域路径仅在显式声明时启用，等价于把原隐式锚点显式化并冻结坐标。未新增或补造任何碰撞截面/速率；`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`、`m2_eedf` 仍 `unreviewed`；未提升科学验证等级。
5. **已知问题与未运行项**。独立只读复审待另一全新只读会话完成；本机缺 `data/raw/`、`reports/` 未运行 raw/report 标记测试与五组正演回放；既有 16 条 pytest 警告与 GitHub Actions Node 20 弃用通知保留记录；UI 尚未直接显示定义域值；V0.10-B 层次 C 定义待负责人批准。
6. **接续计划**。按 PR 检查与固定提交独立只读复审结果推进后续合并（不合并、不打 tag，等待授权）。下一轮接手建议：任务与起始提交｜V0.10-B 模型深化（层次 A 完善 + B 显式化 + 受控 C；D 保持 BLOCKED），起点本轮固定提交或合并后 `main`；智能体或平台｜Codex Desktop（备选 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜可写实施、`high`；选择理由｜在既有 L0–L6 与科学契约内实现受控账本约束并保持证据边界，与审查会话分离；交付与验收｜负责人批准层次 C 定义后实现并通过定向/全量回归与独立复审。回滚按本分支提交独立撤销。

### V0.10-A 两轮独立复审与补修

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。第一轮独立只读复审（`4df3516`）Critical 0 / Required 1 / Suggestion 4；第二轮（`c3d0739`）Critical 0 / Required 2 / Suggestion 3。补修提交 `c3d0739` 与 `9e2fae8` 分别闭合参数角色登记、前端失效派生带宽清除定义域、测试与文档一致性，并同步验收报告与 PR。
2. **能力**。`ilsf_fwhm_domain_nm` 在阵列/门控阵列配置中角色为 `operator`，扫描/PMT 与理想谱为 `inactive` 且扫描拒绝定义域；前端在起始宽度失效或宽度编辑转为固定时清除定义域，不再产生后端拒绝组合；冻结配置归档可重放 `replay_matched=true`。
3. **命令与结果**。`tests/test_v010a_ilsf_domain.py` 15 passed；3 文件定向 42 passed；8 文件相关回归 69 passed / 5 skipped；带覆盖率回归 202 passed / 51 skipped / 1 warning；19 项架构守卫实测 `failed: 0`；Ruff 与 mypy 484 文件通过；前端 18 passed、lint 0/0；文档校验通过。未改动物理公式、常数、容差与冻结契约（`contract_v2.py` blob `7a450905…`）；补修涉及参数角色元数据、前端配置编辑与测试。
4. **科学影响**。无新增物理公式/速率/常数/容差改动；本补修只涉及参数角色元数据、前端配置编辑一致性与文档/测试同步，不提升科学验证等级；`EXP-AR`、`m2_eedf` 状态不变。
5. **已知问题与未运行项**。第三轮固定提交复审待完成；本地无 `data/raw/`、`reports/` 未运行 raw/report 标记测试与五组正演回放；既有 16 条 pytest 警告与 Node 20 弃用通知保留记录；UI 未展示定义域值与 V0.10-B 层次 C 审批仍待负责人决定。
6. **接续计划**。第三轮独立只读复审通过且 PR CI 全绿后，由负责人授权决定合并（不得未授权合并或打 tag）。下一轮接手建议：任务与起始提交｜V0.10-B 模型深化（层次 A 完善 + B 显式化 + 受控 C；D 保持 BLOCKED），起点 `9e2fae8` 或合并后 `main`；智能体或平台｜Codex Desktop（备选 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜可写实施、`high`；选择理由｜在既有 L0–L6 与科学契约内实现受控账本约束并保持证据边界，与审查会话分离；交付与验收｜负责人批准层次 C 定义后实现并通过定向/全量回归与独立复审。回滚按本分支提交独立撤销。

### V0.10-A 第三轮复审补修与固定提交再冻结

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。第三轮独立复审（`9e2fae8` + `df0cd13`）Critical 0 / Required 2 / Suggestion 4：R1 为测试文件引入 Ruff E501 致 CI 失败而记录声称通过；R2 为分支头推进到 `bb0fca1` 但文档未同步固定提交。补修：`bb0fca1` 拆分超长行；`17dde18` 统一定义域清理语义（结果不满足变化线宽/数值起始宽度即清除，含冲突 patch）并补断言；本记录与验收报告、PR 同步。
2. **能力**。变化线宽 ILSF 定义域仅在有效前置条件下保留；起始宽度失效、宽度转为固定或冲突 patch 时清除为 null，不再产生后端拒绝组合；固定宽度不再携带冗余定义域。
3. **命令与结果**。`ruff check .` 通过；`mypy src backend` 484 文件通过；`tests/test_v010a_ilsf_domain.py` 15 passed；3 文件 42 passed；8 文件 69 passed / 5 skipped；带覆盖率回归（相同 Python 源码状态）202 passed / 51 skipped；19 项架构守卫 0 失败（Python 源码自 `c3d0739` 后未变，后续仅前端/测试/文档改动）；前端 `npm test` 18 passed、lint 0/0、build 通过、Chromium E2E 5 passed；教材与文档校验通过。`contract_v2.py` blob 仍 `7a450905…`。最新提交的 GitHub Actions 结果以 PR #33 为准。
4. **科学影响**。未改动物理公式、常数、容差、数值算法或冻结契约；仅参数角色元数据、前端配置编辑一致性、测试与文档记录变化；不提升科学验证等级，`EXP-AR` 与 `m2_eedf` 状态不变。
5. **已知问题与未运行项**。第四轮固定提交确认复审进行中；本机缺 `data/raw/`、`reports/` 未运行 raw/report 标记测试与五组正演回放；既有 16 条 pytest 警告与 Node 20 弃用通知保留记录；V0.10-B 层次 C 审批待负责人。
6. **接续计划**。第四轮复审通过且 PR CI 全绿后，由负责人授权决定合并（不得未授权合并或打 tag）。下一轮接手建议：任务与起始提交｜V0.10-B 模型深化（层次 A 完善 + B 显式化 + 受控 C；D 保持 BLOCKED），起点 `17dde18` 或合并后 `main`；智能体或平台｜Codex Desktop（备选 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜可写实施、`high`；选择理由｜在既有 L0–L6 与科学契约内实现受控账本约束并保持证据边界，与审查会话分离；交付与验收｜负责人批准层次 C 定义后实现并通过定向/全量回归与独立复审。回滚按本分支提交独立撤销。

### V0.10-A 第四轮独立只读复审确认

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。第四轮全新只读复审（固定提交 `17dde18` + 文档 `dcc0285`）Critical 0 / Required 0 / Suggestion 3；同步本记录、验收报告 §1/§6/§7/§11 与 PR #33 评论，无再改代码/测试。
2. **能力**。确认第三轮 Required 2 项（Ruff E501、固定提交漂移）与 Suggestion 4 项全部闭环；四轮复审后无未闭环 Critical/Required；固定提交与 HEAD 仅差文档；合并闸门在 CI 全绿前提下满足。
3. **命令与结果**。复审独立复跑：`tests/test_v010a_ilsf_domain.py` 15 passed、3 文件 42 passed、8 文件 69 passed / 5 skipped；Ruff（`17dde18` 与 HEAD）通过、mypy 484 通过、OpenAPI 一致、依赖边界通过、教材校验通过、前端 18 tests 与 lint 0/0 通过、`contract_v2.py` 指纹未变；`editInstrument` 各分支以只读 Node 复现并与后端校验一致。
4. **科学影响**。本补记无代码/测试/物理或证据等级变化；先前补修仍仅涉及参数角色元数据、前端配置编辑一致性、测试与文档。
5. **已知问题与未运行项**。PR #33 CI（run 50466679013，head `dcc0285`）在复审查询时 quality 3.12/3.13 仍在运行（frontend 已 success）；本机缺 `data/raw/`、`reports/` 未运行 raw/report 标记测试与五组正演回放；既有 16 条 pytest 警告与 Node 20 弃用通知保留；V0.10-B 层次 C 审批待负责人。
6. **接续计划**。待 PR #33 的 quality 3.12/3.13 全绿后，由负责人授权决定合并（不得未授权合并或打 tag）。下一轮接手建议：任务与起始提交｜V0.10-B 模型深化（层次 A 完善 + B 显式化 + 受控 C；D 保持 BLOCKED），起点 `17dde18` 或合并后 `main`；智能体或平台｜Codex Desktop（备选 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜可写实施、`high`；选择理由｜在既有 L0–L6 与科学契约内实现受控账本约束并保持证据边界，与审查会话分离；交付与验收｜负责人批准层次 C 定义后实现并通过定向/全量回归与独立复审。回滚按本分支提交独立撤销。

### V0.10-B 受控总氩/电荷账本约束与独立布居显式化

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。基于 `feat/v010a-science-boundary @ a1e8332` 新建分支 `feat/v010b-composition-closure`。新增 `src/arspectwin/simulate/composition_closure.py`（代数总氩/电荷账本）；`scientific_spec.py` 的 `BoltzmannNeutralGasPopulationSpec` 新增 `charge_balance_mode`（默认 `independent`，`exclude_if` 缺省不序列化）与 `total_argon_density_m3` 及结构性校验；`capability_registry.py` 预检汇总账本违规并同步能力说明；`parameter_consumption.py` 登记两项参数并细化电子密度消费规则；`backend/virtual_lab.py` 增加 `ArgonChargeInventorySummary`、`_CachedPhysicsEntry.composition_inventory` 及 `VirtualSynthesizeResponse`/`VirtualObserveResponse` 字段，`_op_ar_boltzmann_broadband` 评估账本；重生成 OpenAPI 类型。新增 `tests/test_v010b_composition_closure.py`（12 项本地 + 1 项 `local_raw_data`），新增 [V0.10-B 说明](../docs/V010B_COMPOSITION_CLOSURE.zh.md)，登记 `tasks/plan.md`、`TASKS.md`、`CHANGELOG.md`、`docs/project_status.{zh,en}.md`、`docs/README.md`、`docs/V010_MODEL_EXTENSION_PLAN.zh.md`、`docs/PHYSICS_MODELS.md`。零新增物理公式/截面/速率。
2. **能力**。`boltzmann_neutral_gas` 独立布居路径新增可选受控代数总氩/电荷账本；`require_quasineutral_argon_only` 强制显式 Ar I+Ar II 与电子密度并在预检/执行以含残差理由拒绝不一致；`independent` 默认保持旧行为并报告残差；响应新增 `composition_inventory` 显式记录独立布居身份、丰度参数化与 `T_exc,II`。层 D 仍 `BLOCKED`。
3. **命令与结果**。Ruff 通过；mypy 485 文件通过；依赖边界通过；OpenAPI 生成一致；`tests/test_v010b_composition_closure.py` 12 passed / 1 skipped；相关回归 11 文件 91 passed / 16 skipped；带覆盖率回归 214 passed / 52 skipped / 1 warning；19 项架构守卫 `failed: 0`；前端 lint 0/0、build 通过、test 18 passed、Chromium E2E 5 passed；`verify_textbook.py` 通过；改动/新增文档 Markdown 校验 0 错（历史既有问题不变）；`contract_v2.py` blob 仍 `7a450905…`。五组历史正演与 raw/report 标记用例未本地运行（缺 `data/raw/`、`reports/`）。
4. **科学影响**。仅新增代数记账约束与显式元数据；不改既有物理公式、常数、数值算法、冻结契约或已验证模型假设。准中性并非电离动力学；不假设 LTE/Saha；电荷闭合不等于能量闭合；不由 Ar II 相对谱强度解释电离率。`EXP-AR`、`m2_eedf` 状态不变；未提升验证等级。
5. **已知问题与未运行项**。独立只读复审待完成；本地缺 `data/raw/`、`reports/` 未运行带数据测试与五组回放；既有 16 条 pytest 警告与 Node 20 弃用通知保留；前端未展示新摘要；`boltzmann_upper_column` 与其它算子 `composition_inventory=None`（无总氩/电荷定义）；V0.10-C 范围待负责人决定。
6. **接续计划**。完成固定提交独立只读复审与 CI 全绿后按授权创建/推进 PR（不合并、不打标签）。接手建议：任务与起始提交｜V0.10-C 或 V0.10-B 收口后续，起点本分支固定提交或合并后 `main`；智能体或平台｜Codex Desktop（备选 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜规划 + 文档或可写实施、`high`；选择理由｜需对照层次 C 实现与数据审查证据界定下一阶段，与审查会话分开；交付与验收｜负责人决定下一步范围后实现并通过定向/全量回归与独立复审。回滚按本分支提交独立撤销。

### V0.10-B 首轮独立复审补修

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。首轮独立只读复审（`d5532ea`）Critical 0 / Required 4 / Suggestion 5。补修 `61b3445`：`composition_closure` 以 `consistent = not violations` 消除与违规列表矛盾，增加模式枚举与有限性校验；明确并统一“声明 `total_argon_density_m3` 在两种模式均校验并拒绝，电荷账本仅在 `require_quasineutral_argon_only` 执行”的语义（实现/消费矩阵/文档/测试）；synthesize 与 observe 归档 `result.json` 补 `composition_inventory`；`total_argon_density_m3` 上界提至 `1e28` 并登记 `PHYSICAL_QUANTITY_DICTIONARY`；清除文档零宽字符；新测试文件转 LF 并补单电离分数 spec 路径、independent 总氩、`consistent is False`、无效输入与归档断言；重生成 OpenAPI 类型。
2. **能力**。账本摘要 `consistent` 与违规一致；独立模式下电子残差仅报告而总氩声明仍校验；归档与 API 响应均包含 `composition_inventory`；边界输入显式拒绝。无新物理公式/速率/层 D 能力。
3. **命令与结果**。`tests/test_v010b_composition_closure.py` 14 passed / 1 skipped；相关回归 93 passed / 16 skipped；带覆盖率回归 216 passed / 52 skipped / 1 warning；19 项架构守卫 `failed: 0`；Ruff、mypy 485、依赖边界、OpenAPI 一致、前端 lint 0/0、build、test 18、Chromium E2E 5、教材与文档校验通过；`contract_v2.py` 指纹未变。
4. **科学影响**。仅修正账本语义一致性、显式元数据与归档透出；未改动物理公式、常数、数值算法或冻结契约；不提升验证等级；`EXP-AR`、`m2_eedf` 状态不变。
5. **已知问题与未运行项**。第二轮固定提交复审待完成；本地 `data/raw/`、`reports/` 为空未运行 raw/report 标记用例（含闭环合成/归档 API 测试 1 项）与五组正演回放；既有 16 条 pytest 警告与 Node 20 弃用通知保留；前端未展示摘要。
6. **接续计划**。第二轮独立只读复审通过且 CI 全绿后，由负责人授权决定合并（不得未授权合并或打标签）。接手建议同 V0.10-B 记录（起点本分支固定提交或合并后 `main`；首选 Codex Desktop/`gpt-6.3-astra` 高推理档，备选 DeepSeek/Antigravity 视账号可用性；负责人在合并前确认层次 C 正式定义与证据等级）。回滚按本分支提交独立撤销。

### V0.10-B 第二轮独立只读复审确认

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。第二轮全新只读复审（固定提交 `61b3445` + 文档 `968591a`）Critical 0 / Required 0 / Suggestion 2（非阻塞：分数路径 x→1 上界限制、observe 归档键的有数据复核）。同步本记录、V010B §6/§8、TASKS 与 PR #34 描述/评论；未再改代码/测试。
2. **能力**。确认第一轮 Required 4 项与 Suggestion 5 项全部闭环；层 C 受控账本、独立布居显式化、归档与响应透出一致；层 D 仍 BLOCKED。
3. **命令与结果**。复审独立复跑：`tests/test_v010b_composition_closure.py` 14 passed / 1 skipped、相关回归 93 passed / 16 skipped、归档/重放定向 4 passed / 5 skipped；Ruff、mypy 485、依赖边界 485/127、OpenAPI 一致、前端 18 tests 与 lint 0/0、教材校验通过；行尾与零宽字符扫描合规；`contract_v2.py` 指纹未变。
4. **科学影响**。本记录无代码/测试/物理变化；账本为代数一致性约束，非电离动力学、不闭合能量收支；未提升验证等级。
5. **已知问题与未运行项**。PR #34 最新提交 `6f2c474` 的 CI 已全绿（run 50473233776：frontend、quality 3.12、quality 3.13 pass，full 在 PR 上跳过）；本机缺 `data/raw/`、`reports/` 未运行 raw/report 标记用例与五组正演回放；既有警告保留；S6 分数路径极端上界仅记录限制。
6. **接续计划**。PR #34 CI 已全绿，由负责人授权决定合并（不得未授权合并或打标签）。下一轮建议同前：V0.10-C 或合并后续，起点本分支固定提交或合并后 `main`；首选 Codex Desktop/`gpt-6.3-astra` 高推理档，备选依据账号可用性；负责人在合并前确认层次 C 正式定义与证据等级。

### V0.10-C 层次 C 收尾与补强

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。基于 `feat/v010b-composition-closure @ 5280427` 新建分支 `feat/v010c-layer-c-closure`；负责人确认仅范围 A（S6 仅记录限制、堆叠分支、暂不合并）。新增 `frontend/src/utils/compositionInventory.ts`（纯标签/格式化助手）、`frontend/src/components/shared/CompositionInventorySummary.tsx`（只读面板）、`frontend/tests/compositionInventory.test.ts`；接入 `SourceResultView.tsx` 与 `VirtualExperimentsWorkspace.tsx`；E2E 增补合成 UI 夹具用例；新增 [V0.10-C 说明](../docs/V010C_LAYER_C_CLOSURE.zh.md)，登记 `tasks/plan.md`、`TASKS.md`、`CHANGELOG.md`、`docs/project_status.{zh,en}.md`、`docs/README.md`、`docs/V010_MODEL_EXTENSION_PLAN.zh.md`、`docs/V010B_COMPOSITION_CLOSURE.zh.md`。零新增物理公式/速率/字段域变更/后端改动。
2. **能力**。归档层次 C 正式定义与证据身份（`simulation_assumption_only`，仅 E0/E1/E3，无 E4–E6）；源谱结果与虚拟观测结果面板只读展示 `composition_inventory`（缺省/`null` 不显示，前端零科学计算）；S6 维持仅记录；S7 有数据环境复核清单。
3. **命令与结果**。前端 `npm test` 22 passed（新增 4）；lint 0/0；build 通过；Chromium E2E 6 passed（新增 1 合成 UI 夹具）；Ruff 通过；mypy 485 文件通过；OpenAPI 一致；`arspectwin.verify` 通过；带覆盖率回归 216 passed / 52 skipped / 1 warning；19 项架构守卫 `failed: 0`（已还原 `docs/reports/` 并删除覆盖率 JSON）；`verify_textbook.py` 通过；新增/改动文档 Markdown 校验 0 错（`CHANGELOG.md`、`tasks/plan.md`、`tasks/todo.md` 历史既有问题不变）；`contract_v2.py` blob 仍 `7a450905…`。raw/report 标记用例与五组正演回放未运行（本机 `data/raw/`、`reports/` 为空）。
4. **科学影响**。无物理公式、常数、容差、数值算法或字段定义域变化；证据等级不提升；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。固定提交独立只读复审待完成；本机缺 `data/raw/`、`reports/` 未运行 raw/report 标记用例（含 S7 复核项）与五组正演回放；E2E 新用例以合成 UI 夹具验证渲染契约，不代表真实 Ar 数据计算；S6 极端上界仅记录限制。
6. **接续计划**。完成固定提交独立只读复审与 PR CI 全绿（不合并、不打标签）。下一轮接手建议：任务与起始提交｜V0.10-C 收口或下一阶段（范围待负责人决定：B/C/D 候选），起点本分支固定提交或 PR 合并后 `main`；智能体或平台｜Codex Desktop（备选 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜规划或可写实施、`high`；选择理由｜下一阶段涉及数据许可与速率审查，需与实现/审查会话分离；交付与验收｜负责人确认下一范围后实施并通过定向/全量回归与固定提交独立复审。回滚按本分支提交独立撤销。

### V0.10-C 首轮独立只读复审确认与建议处置

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。首轮全新只读复审（固定提交 `b5c9cd6`）结论 Critical 0 / Required 0 / Suggestion 3（非阻塞）。处置：`docs/V010C_LAYER_C_CLOSURE.zh.md` §3 证据措辞改为“无 E2 解析或数值对照”；§5 S7 复核项 3 注明现有自动测试未断言 observe 归档、需数据机人工检查；§10 记录复审结论；E2E 用例标题改为明确标注注入合成夹具；同步 `TASKS.md` 与本记录。无代码逻辑、后端、Schema 或字段定义域改动。
2. **能力**。确认本轮为纯新增前端只读展示/测试与文档（16 文件、0 删除）；前端零物理换算；后端摘要 17 字段无遗漏错位、`null`/缺省不渲染；E2E 合成夹具标注明确；行尾与零宽字符合规；`contract_v2.py` 指纹未变。
3. **命令与结果**。复审独立复跑：前端 `npm test` 22 passed、lint 0/0、build、E2E 6 passed；`tests/test_v010b_composition_closure.py` 14 passed / 1 skipped；Ruff、mypy 485、OpenAPI 一致、`verify_textbook.py` 通过；`contract_v2.py` blob 仍 `7a450905…`。复审未复跑 `arspectwin.verify`、覆盖率回归（216/52）与 19 项架构守卫（首提交 `b5c9cd6` 已本地实测通过；避免触碰 `docs/reports/`）。
4. **科学影响**。无；不提升证据等级，层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。raw/report 标记用例（含 S7 复核项）与五组正演回放因本机 `data/raw/`、`reports/` 为空未运行；E2E 新增用例为合成 UI 夹具；PR #35 CI 待最终提交；S6 极端上界仅记录限制。
6. **接续计划**。最终提交（文档/测试标题处置）CI 全绿后由负责人决定合并顺序（PR #33 → #34 base 改 `main` → #35 base 改 `main`），不得未授权合并或打标签。下一轮接手建议同前：V0.10-C 收口或负责人选定的 B/C/D 范围；首选 Codex Desktop/`gpt-6.3-astra` 高推理档，备选依据账号可用性；负责人确认下一范围后实施并通过定向/全量回归与固定提交独立复审。回滚按本分支提交独立撤销。

### V0.10-C 第二轮独立只读复审确认

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。第二轮全新只读复审（固定提交 `e5ced4c`）结论 Critical 0 / Required 0 / Suggestion 1（非阻塞：E2 措辞可进一步对齐 `docs/standards/README.md`）。处置：`docs/V010C_LAYER_C_CLOSURE.zh.md` §3 统一为“无 E2 解析、独立数值基准或定向科学验证对照”、§10 记录第二轮结论；同步 `TASKS.md` 与本记录；无代码/后端/测试逻辑改动。
2. **能力**。确认首轮三项 Suggestion 全部关闭；`b5c9cd6..e5ced4c` 仅 4 个文档/测试标题/任务记录文件，无 `src/`、`backend/`、Schema、物理或字段域改动；行尾与零宽字符合规；`contract_v2.py` 指纹未变。
3. **命令与结果**。复审独立复跑：`verify_textbook.py` 通过；前端 `npm test` 22 passed、lint 0/0、build 通过、E2E 6 passed；`contract_v2.py` blob 仍 `7a450905…`。复审未复跑 Ruff、mypy、OpenAPI、`arspectwin.verify`、覆盖率回归（216/52）与 19 项守卫（首提交 `b5c9cd6` 已本地实测通过；后续仅文档/测试标题变化）。
4. **科学影响**。无；不提升证据等级；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。raw/report 标记用例（含 S7 复核项）与五组历史正演回放因本机 `data/raw/`、`reports/` 为空未运行；E2E 新增用例为合成 UI 夹具；最终提交 `c73b00c` 的 CI 已全绿（run 50488388638：frontend、quality 3.12、quality 3.13 pass，full 在 PR 上跳过）；S6 极端上界仅记录限制。
6. **接续计划**。最终提交 CI 已全绿，由负责人决定合并顺序（PR #33 → #34 base 改 `main` → #35 base 改 `main`），不得未授权合并或打标签。下一轮接手建议：任务与起始提交｜V0.10-C 收口或负责人选定的 B/C/D 范围，起点本分支固定提交或 PR 合并后 `main`；智能体或平台｜Codex Desktop（备选 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜规划或可写实施、`high`；选择理由｜后续涉及数据许可与速率审查，需与实现/审查会话分离；交付与验收｜负责人确认下一范围后实施并通过定向/全量回归与固定提交独立复审。回滚按本分支提交独立撤销。

### V0.10-A/B/C 合并收口

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。按负责人授权以 `docs/v010-merge-closure` 分支准备状态文档收口：更新 `TASKS.md`、`tasks/plan.md`、`docs/project_status.{zh,en}.md`、`docs/V010A_ACCEPTANCE_REPORT.zh.md`、`docs/V010B_COMPOSITION_CLOSURE.zh.md`、`docs/V010C_LAYER_C_CLOSURE.zh.md` 与本记录；未改代码/测试/数据/冻结产物。
2. **能力**。记录 PR #33（`25b0e4e`）→ PR #34（`17d8f7c`）→ PR #35（`b0f79a6`）按序合并至 `main`、#34/#35 base 改为 `main` 后合并、远端任务分支自动删除、合并后 `main @ b0f79a6` 的 push CI run 50493206936 全绿（full skipped）。
3. **命令与结果**。合并前 PR #33/#34/#35 均 `MERGEABLE / CLEAN` 且 `frontend`、`quality 3.12/3.13` 通过；`gh pr merge` 与 `gh pr edit --base main` 按序执行；`git fetch --prune`、`git checkout main`、`git pull --ff-only` 同步本地 `main @ b0f79a6`；push CI run 50493206936：frontend、quality (3.12)、quality (3.13) success，full skipped；本收口仅文档，`verify_textbook.py` 与文档校验结果见提交记录；`contract_v2.py` blob 仍 `7a450905…`。`workflow_dispatch` 全量矩阵未运行。
4. **科学影响**。无；不提升证据等级；未创建标签或发布；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。`full` 全量矩阵未运行（仅 `workflow_dispatch`）；raw/report 标记用例与五组历史正演回放仍因本机数据目录为空未运行；S6/S7 维持既有记录；状态文档中 V0.10-A/B/C 历史条目的分支描述为当时事实，由新增合并收口条目更新现态。
6. **接续计划**。合并收口文档 PR 待负责人授权合并（不得未授权合并或打标签）。下一轮接手建议：任务与起始提交｜下一阶段范围待负责人决定（B 层次 D 前置/OPEN-ADAS ADF04 许可、C Ar II 数据推进、D Ar I 速率审查等），起点 `main @ b0f79a6`；智能体或平台｜Codex Desktop（备选 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜规划或可写实施、`high`；选择理由｜涉及数据许可与速率审查，需与实现/审查会话分离；交付与验收｜负责人确认范围后实施并通过定向/全量回归与固定提交独立复审。回滚按本分支提交独立撤销。

### V0.10-D 物理约束计算闭环与动力学数据准备

1. **改动**。Codex Desktop Windows，宿主未暴露实际模型 ID。基线为 `main@2481610`，代码固定在 `codex/v010d-physical-constraints@281de68`。改动覆盖扫描、宽波段结果、科学模拟表单和归档回归。实现和说明分别提交，可独立撤销。
2. **能力**。强制准中性限制 Ar II 丰度和电子密度的单参数扫描，声明总氩限制丰度扫描。科学模拟表单可编辑约束模式和总氩，使用后端预检提示冲突。账本保留显式 Ar⁺ 密度，额外列出连续谱有效离子密度及其来源。
3. **命令与结果**。本地 Python 3.13 的带覆盖率 V0.8-R、V0.9.x、V0.10、后端和工程配置回归 210 项通过，零跳过或过滤，仅一条既有 Starlette 弃用警告。`scripts.check_architecture_compliance` 实测覆盖率守卫 19 项通过。收尾定向组成回归 20 项通过。前端 `npm test` 23 项、Chromium 7 项、lint 和生产构建通过。Ruff、mypy 485 文件、OpenAPI 生成声明、依赖审计和教材校验通过。五组历史正演精确匹配。
4. **科学影响**。复用已有账本方程、辐射计算和审批范围。用本地 NIST 线表对照空气和真空连续谱，固定电子密度和温度时，有效离子密度加倍对应二倍积分辐亮度。正演、带仪器观测与有效温度扫描均完成归档冷重放。冻结 `contract_v2.py` 的 Git 内容身份为 `7a450905fba892d1a7f920458a69256384c46160`。
5. **已知问题与未运行项**。本轮完成 OPEN-ADAS ADF04、ADF07、ADF11 候选公开元数据核对。耦合碰撞–辐射计算仍受态映射、速率验证和数据使用范围确认约束。新分支尚未推送，未运行 GitHub 全量矩阵或独立复审，真实校准和放电实验仍走各自门禁。
6. **接续计划**。先由 DeepSeek · `deepseek-v4-pro` · Thinking 对固定代码 `281de68` 做独立只读审查。该轮重点是核对新扫描拒绝、粒子数对照、归档重放及候选数据适用边界。账号可用性待核实，备选为 Codex · `gpt-6.3-astra` · `high` 只读审查。验收为同一 SHA 上定向回归结果、四类计算入口与候选来源留证，且无需阻塞性补修。候选数据的态映射和动力学实施随后按负责人确认范围推进。

### V0.10-D 首轮独立只读复审确认与建议处置

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档（建议的 DeepSeek/Codex 账号未调用、可用性未核实）。首轮全新只读复审（固定代码 `281de68` + 文档 `82bcb2c`）结论 Critical 0 / Required 0 / Suggestion 3（非阻塞）。处置 S1–S3：`tests/test_v010b_composition_closure.py` 增补准中性+总氩组合扫描拒绝参数化、独立+总氩模式电子密度扫描执行（raw 标记）与旧归档缺新字段重放夹具（raw 标记，重建 result/manifest/receipt 摘要）；`frontend/e2e/workbench.spec.ts` 新用例补注合成表单夹具；`docs/V09_WORKBENCH.zh.md` 澄清总氩密度字段仅对 `boltzmann_neutral_gas` 显示（预设 `ar_i` 为上态柱密度布居）；同步 `TASKS.md`、`tasks/plan.md` 与本记录。未改后端源码、物理公式、字段定义域或既有实现提交。
2. **能力**。确认扫描轴限制、前端组成约束表单、连续谱有效离子密度来源与归档重放口径；新增测试覆盖此前缺口（独立+总氩成功扫描、准中性+总氩组合拒绝、旧归档缺 `continuum_ion_density_m3`/`continuum_ion_density_basis` 重放匹配）。
3. **命令与结果**。`tests/test_v010b_composition_closure.py` 23 passed（原 20 + 3）；带覆盖率回归命令 `.venv/Scripts/python.exe -m pytest tests/test_v010a_ilsf_domain.py tests/test_v010b_composition_closure.py tests/test_v08_r*.py tests/test_v09*.py tests/test_v091_*.py tests/test_v092_*.py tests/test_v093_*.py tests/test_backend_*.py tests/test_engineering_configuration.py tests/test_eedf_network.py tests/test_v07_transient_cr_and_sr430.py --cov=arspectwin --cov=backend --cov-report=json:<tmp>.json -q` → 276 passed / 0 skipped / 1 既有警告；19 项架构守卫 `failed: 0`（已还原 `docs/reports/` 并删除临时覆盖率 JSON）；Ruff 通过；mypy 485 文件通过；OpenAPI 一致；`audit_package_imports --check` 通过；`verify_textbook.py` 通过；前端 23 passed、lint 0/0、build、Chromium E2E 7 passed。`contract_v2.py` blob 仍 `7a450905…`。复审会话已独立复跑 `check_forward_replay` 5 例精确匹配；本轮改动仅测试文件、E2E 注释与文档，未复跑五组正演。
4. **科学影响**。无物理公式、常数、容差、默认假设、字段定义域或证据等级变化；新增测试均为合成夹具（旧归档夹具已明确标注），非实验验证；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。分支尚未推送（无远端写入授权），GitHub CI/全量矩阵未运行；OPEN-ADAS `.dat` 链接与数值域未逐一核对（未下载数据）；本机测试在忽略目录 `runs/` 产生运行目录（未提交）；当前预设模板中 Ar I 单物种中性气体布居需经 API/自定义配置，常规 UI 模板为 Ar I+Ar II 中性气体布居。
6. **接续计划**。待负责人授权推送分支、创建 PR 并运行 CI（不得未授权合并或打标签）。下一轮接手建议：任务与起始提交｜V0.10-D 推送/PR/合并收口或下一阶段（耦合 CR 准入待态映射、速率与许可确认），起点本分支最终提交或合并后 `main`；智能体或平台｜Codex Desktop（备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜独立只读审查或可写实施、`high`；选择理由｜数据映射与许可属于高科学风险决策，需与实现会话分离；交付与验收｜负责人确认范围后实施并通过定向/全量回归、独立复审与 CI。回滚按本提交独立撤销。

### V0.10-E 原子动力学数据体系与耦合模型准入

1. **改动**。Codex Desktop Windows，宿主未暴露实现会话的精确模型 ID。基线 `main@4630e16`，本地分支 `codex/v010e-argon-kinetics-admission`。代码与测试、数据准入文档分别提交，可独立撤销。
2. **能力**。同步 PR #37 合并与全量状态。组成约束通行与准中性判定分别显示。用本地 NIST、Puech、NGFSRDW 清单和 OPEN-ADAS 公开目录完成候选矩阵、态映射审查、速率核验方案和双电荷态设计。复用已有中性/离子储库做合成解析和稳态对照。
3. **命令与结果**。V0.10-D 手动全量 CI 50510278250 四项通过。Python 未过滤任务 3579 通过、419 跳过、16 条警告。本轮 Windows 覆盖率回归 295 通过、19 项实测架构守卫通过、前端 23 项、Chromium 7 项，五组正演精确匹配。原子数据与契约专项另为 128 通过、1 项环境相关用例过滤。Ruff、mypy 485 文件、OpenAPI 与教材检查通过。首次全新只读复审的候选 `551791d` 结论 0 Critical / 1 Required / 1 Suggestion，复审运行 53 项 Python 测试通过、5 项过滤及 23 项前端测试通过，五组历史正演精确匹配。两处公式间距和合成测试温度表述已修订。
4. **科学影响**。后端约束、速率与冻结 SpectrumV2 文件身份均沿用。两电荷态对照是合成数值基准，应用层耦合模型仍处于设计审查。OPEN-ADAS 仅使用公开目录元数据。
5. **已知问题与未运行项**。历史 NGFSRDW v0.1.0 的本机四份原文件摘要与旧清单不符，对比用例实跑触发身份拒绝。v0.2.0 的七个逐级和混合文件摘要均通过。现行资料仍缺经审查的低电荷复合、逐态映射及集成许可。层次 D 保持 `BLOCKED`。V0.10-E 本地无远端分支，待固定候选复审收尾。计划中的两处历史断链与基线一致。
6. **接续计划**。对修订后固定候选复核后，以该候选为数据许可与缺口清单的起点。推荐 DeepSeek · `deepseek-v4-pro` · Thinking 只读推进公开来源核对和许可申请草稿，原因是需综合通道证据、权利范围及数据缺口。账号可用性待核实，备选为 Codex · `gpt-6.3-astra` · `high` 只读审查。验收为逐文件授权范围、低电荷复合及态映射缺口表交负责人裁决，批准后进入原始表与速率独立核验。

### V0.10-E 固定候选独立复审验收

1. **改动**。Codex Desktop Windows，最终固定候选 `46bf91c0fedfa755350fe60cd0633afe65a3177a`。本条记录只登记验收结论。
2. **能力**。首轮公式间距与合成温度表述已处置。验收包含展示语义、V0.10-D 全量 CI、数据与态映射审查、合成双电荷态分析及分级准入。
3. **命令与结果**。两轮独立审查均使用全新 Codex 只读会话，启动配置 `gpt-6.3-astra`、`high`。执行端未另提供模型 ID 核验回执。最终候选 Critical 0 / Required 0 / Suggestion 0。独立复跑 Python 合成对照 18 项、Node 23 项和教材检查均通过，全部变更 Markdown 无新增诊断。首轮已复跑五组历史正演，全部精确匹配。
4. **科学影响**。确认双电荷态基准仅用于合成对照。未开放生产耦合动力学，速率、公式与数据许可各自受原科学准入约束。
5. **已知问题与未运行项**。V0.10-E 仍为本地分支。归档的历史 NGFSRDW v0.1.0 原始文件须恢复到清单指定身份后才能复跑相关对比。层次 D 仍等待逐态、低电荷复合及许可证据，未验证真实放电。
6. **接续计划**。以 `46bf91c` 为科学审查起点，推荐 DeepSeek · `deepseek-v4-pro` · Thinking 只读核对低电荷复合来源并整理逐文件许可申请草稿。选择理由是并列核对数据渠道、态尺度和权限。账号可用性待核实，备选 Codex · `gpt-6.3-astra` · `high`。验收以负责人取得书面许可并确认目标态集、过程与数据适用域为准。

### V0.10-E 后续：低电荷复合来源核对与许可申请草稿

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档（建议的 DeepSeek · `deepseek-v4-pro` 与备选 Codex · `gpt-6.3-astra` 账号未调用、可用性未核实）。基于 `codex/v010e-argon-kinetics-admission @ 5f2d9d9` 新建分支 `codex/v010e-low-charge-license-prep`；新增 [V0.10-E 后续说明](../docs/V010E_LOW_CHARGE_RECOMBINATION_LICENSE.zh.md)，登记 `TASKS.md`、`tasks/plan.md`、`docs/README.md`、`docs/provenance/DATA_LICENSES.md` 并在 `docs/V010E_ARGON_KINETICS_ADMISSION.zh.md` 添加链接。未改代码、测试、物理公式、数据清单或冻结契约；未下载任何 OPEN-ADAS 数据文件，未发送许可申请。
2. **能力**。只读解析 OPEN-ADAS 氩元素目录（624 条，与页面标注一致）复核低电荷缺口：无 ADF08；ADF09 仅 Ar4+ 与 Ar6+–Ar17+（77 条）；ADF48 仅 Ar4+–Ar18+（30 条）；Ar1+ 无 ADF08/ADF09/ADF48 条目。新增记录目录条目 ADF07 `dere07#ar.dat`、ADF11 `prb89_ar.dat` 与旧版 `scd85/acd85/scd74/acd74`（仅目录元数据，内容未审查）。整理逐文件授权范围（含逐项授权问题）、剩余数据缺口表与中英文许可申请草稿（含官方条款原文与联系渠道）。
3. **命令与结果**。只读抓取 OPEN-ADAS 条款/关于/联系/ADF08/ADF09 说明与氩元素目录及 ADAS 官方联系页（2026-12-19）；本地脚本解析目录 624 条并按数据类/电荷态统计；`docs/textbook/verify_textbook.py` 通过；新增/改动文档 Markdown 校验 0 错（`tasks/plan.md`、`tasks/todo.md` 历史既有问题不变）；未运行 Python/前端测试（无代码/测试改动）；未下载数据、未发送申请。建议的 DeepSeek/Codex 账号未调用。
4. **科学影响**。无物理公式、参数、证据等级或数据状态变化；层次 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。确认为许可申请与缺口裁决提供可追溯依据，不构成许可、数据审查通过或速率批准。
5. **已知问题与未运行项**。分支尚未推送、未创建 PR；未发送许可申请、无书面许可；目录条目内容/版本/温区/哈希未核对（未下载）；ADAS 联系页邮箱为混淆显示，需负责人从官方页面核对；其他来源（LXCat Puech/NGFSRDW、NIST）权限仍待负责人决定；NGFSRDW v0.1.0 历史摘要不符未恢复。
6. **接续计划**。待负责人审定逐文件授权范围与剩余缺口表并由负责人发送许可申请；是否推送本分支/创建 PR 需授权。下一轮接手建议：任务与起始提交｜负责人审定并发送许可申请或选择其他低电荷复合来源，起点本分支固定提交或 V0.10-E 分支 `5f2d9d9`；智能体或平台｜Codex Desktop（备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜规划/文档或独立只读审查、`high`；选择理由｜涉及许可发送与科学假设决策，须与实现会话分离；交付与验收｜取得书面许可并归档后按 V0.10-E §2–§3 做文件级审查，层 D 仍 `BLOCKED`。回滚按本分支提交独立撤销。

### V0.10-E 外部复合文献与分段合成对照

1. **改动**。Codex Desktop Windows，宿主未暴露实际模型 ID。基线为 `codex/v010e-low-charge-license-prep@60d2b41`。在原许可说明中补外部复合文献与申请优先级，增加现有中性/离子网络的分段合成回归。
2. **能力**。定位 Vlček 的 Ar⁺ 辐射复合建模路径，登记低温三体 CR 和实验态分配对照，区分低电荷原子 DR 缺口。核对 `dere07#ar.dat` 电荷和项分辨率。分段基准涵盖正向占优、零驱动、返回占优、反序和半段拆分。
3. **命令与结果**。定向 pytest 中中性/离子网络、瞬态 CR/SR430 和组成账本共 46 通过、1 条既有 Starlette 警告。五组历史正演精确匹配。Ruff、教材与本轮 Markdown 检查通过。
4. **科学影响**。文献量纲与用途分别登记，冻结谱契约内容身份为 `7a450905fba892d1a7f920458a69256384c46160`。分段对照使用合成参数。新公式与生产速率仍按既有科学准入审查。
5. **已知问题与未运行项**。尚待确认可用的二体原子 DR 和 RR 的态分辨及适用域，书面授权申请待负责人审定、填写与发出。层次 D 仍 `BLOCKED`。未执行前端回归与远端 CI，工作范围为文档与后端测试。
6. **接续计划**。从本轮固定提交由 Codex · `gpt-6.3-astra` · `high` 独立只读审查。需核对原文、通道量纲和合成分段顺序，因此选择可核对仓库和论文的高推理档。备选 DeepSeek · `deepseek-v4-pro` · Thinking，账号可用性待核实。验收为逐源核对和复跑分段用例，授权后再开展原始表与逐态速率验证。

### V0.10-E 许可与复合资料独立复审

1. **改动**。主会话为 Codex Desktop Windows，宿主未暴露实际模型 ID。基线 `5f0a50f`，修订候选 `68ec6c7`。改动仅涉及许可说明及交付记录。
2. **能力**。许可英文草稿按公开 GitHub 仓库与本机回环工作台如实说明公开范围。待申请文件为 5 项，分别询问本地读取、派生结果展示及发表、再分发条件。科学记录分开列出 ACD 与 PRB 的用途。
3. **命令与结果**。首轮独立只读复审 `5f0a50f` 为 Critical 0 / Required 2 / Suggestion 1，三组定向 pytest 46 通过。主会话同组 46 通过、1 条既有警告，五组历史正演精确匹配。全新会话复审 `68ec6c7` 为 Critical 0 / Required 0 / Suggestion 0，独立复跑 19 项中性/离子测试通过，教材与差异检查通过。两次复审启动参数均为 Codex · `gpt-6.3-astra` · `high`，执行端未另提供模型核验回执。
4. **科学影响**。论文的 RR、三体 CR 复合和原子 DR 用途经复核。冻结光谱契约 blob 为 `7a450905fba892d1a7f920458a69256384c46160`。合成分段验收用于检验数值性质。
5. **已知问题与未运行项**。二体低电荷 DR、逐态速率和授权仍待核对。层次 D 处于 `BLOCKED`。申请待负责人填写和发送，本轮未下载受限数据，未运行远端 CI。
6. **接续计划**。以 `68ec6c7` 为起点，负责人审定并发出许可申请后，推荐 Codex · `gpt-6.3-astra` · `high` 独立只读核对回执和数据准入。选择理由是需核对许可范围、文件身份和科学适用域。备选 DeepSeek · `deepseek-v4-pro` · Thinking，账号可用性待核实。验收为五文件获准用途和限制逐项登记，且实际原始数据依获准范围再进入审查。

## V0.10-E 原子数据基础设施与耦合 CR 数学框架

1. **改动**：新增逐态原子数据、证据准入与耦合参考求解器。工作台能力接口和「实验与系统」增加只读就绪状态。Git 和源码包规则隔离本地科研数据。
2. **能力**：显式区分截面、碰撞强度、Maxwellian 热速率和有效系数。合成验证覆盖二能级、多态级联、双电荷态、开放与封闭、三体复合和数据准入。见 [V0.10-E 交付报告](../docs/V010E_ATOMIC_INFRASTRUCTURE.zh.md)。
3. **命令与结果**：组合定向 pytest 30 通过，前端 lint、build、23 项行为与 7 项端到端通过，Ruff、mypy（488 个文件）、包边界与五组历史正演通过。完整 GitHub CI 以草稿 PR 及同一 SHA 的手动工作流为准。
4. **科学影响**：合成算例属于解析/数值对照，验证软件数学路径。真实 Ar 独立对照、设备和实验验证尚未执行，D 继续受阻。
5. **已知问题与未运行项**：按负责人报告登记 OPEN-ADAS 及作者申请已发，等待许可和原表。低电荷逐态复合、末态分配和非线性准中性演化待闭合。
6. **接续计划**：V0.10-E 草稿 PR 固定提交、阅读覆盖与运行两套 CI｜Codex｜`gpt-6.3-astra`（实际 ID 待接手者核实，备选本轮 Codex GPT-6）｜`high`、新会话独立只读｜核对授权与快照身份及 A/B/C 回归｜复审结论、失败清单和运行证据。随后从复审固定提交接手 V0.10-F，由同平台 `high` 可写模式在授权工作站接入真实源，验收逐态映射、许可、转换和独立数值对照。当前执行使用 Codex GPT-6，接口未提供版本化模型 ID。

### V0.10-E 合并收口与全量矩阵

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。按负责人授权以 `docs/v010e-merge-closure` 分支准备合并收口文档：更新 `TASKS.md`、`tasks/plan.md`、`tasks/todo.md`、`docs/project_status.{zh,en}.md`、`docs/V010E_ATOMIC_INFRASTRUCTURE.zh.md`、`docs/V010E_ARGON_KINETICS_ADMISSION.zh.md`、`docs/V010E_LOW_CHARGE_RECOMBINATION_LICENSE.zh.md`、`CHANGELOG.md`；未改代码、测试、数据或冻结契约。
2. **能力**。记录 PR #38 合入 `main @ 64b911e`（固定提交 `4707957` + R1/R2 补修 `4af0fe5`）、独立复审 Critical 0 / Required 2 / Suggestion 4 与 R1/R2 补修、合并前/后 CI 全绿及 `workflow_dispatch` 全量矩阵 run 50595650778 全绿（`frontend`、`quality (3.12)`、`quality (3.13)` 均 success；`full`：3591 passed、419 skipped、16 warnings，约 12m40s）；注明 S1–S4 非阻塞建议留待后续、层次 D 仍 `BLOCKED`。
3. **命令与结果**。`gh pr ready 38`、`gh pr merge 38 --merge`、`git push`/`git pull --ff-only`、`gh workflow run ci.yml --ref main`；CI：run 50591497920（PR 合并前）、50593758982（合并后 push）、50595650778（workflow_dispatch 全量矩阵）；`verify_textbook.py` 与改动文档 Markdown 校验结果见提交；`contract_v2.py` blob 仍 `7a450905…`。
4. **科学影响**。无；不提升证据等级；未创建标签或发布；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。首轮复审 S1–S4 非阻塞建议未处置（许可状态日期戳、路径冒号/准入绕过防护与测试、文献元数据措辞、定向测试命令与 CI run 记录）；R1/R2 补修后未再开第二轮只读复审（仅文档改动，已本地校验与 CI 通过）；OPEN-ADAS 书面许可与 2024 Ar II 作者原始数据仍在等待；真实 Ar 耦合模型未验证。
6. **接续计划**。合并收口文档 PR 待负责人授权合并（不得未授权合并或打标签）。下一轮接手建议：V0.10-F 数据接入前置（等待许可/原始数据/低电荷复合来源）或处置 S1–S4，起点 `main @ 64b911e`；智能体或平台｜Codex Desktop（备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜规划或独立只读审查、或授权工作站上的可写实施、`high`；选择理由｜许可与科学假设需负责人确认，接入与审查分离；交付与验收｜书面许可归档后按 V0.10-E §5 与 V0.10-F 顺序实现并独立复审，层 D 仍 `BLOCKED`。回滚按本分支提交独立撤销。

### V0.10-F 数据接入前置：结构化元数据补齐（R2）与复审建议处置

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。基于 `main@9957662` 新建分支 `codex/v010f-data-intake-prep`。`src/arspectwin/atomic/kinetic_data.py` 新增 `KineticLevelMetadata`、`KineticApplicability`、`KineticUncertainty` 及 `AtomicKineticDataset.level_metadata`、`KineticProcess.applicability`/`uncertainty`；`src/arspectwin/atomic/kinetic_admission.py` 新增 `KineticConversionAssumptions` 与 `KineticAdmissionManifest.conversion_assumptions`；新增 `tests/test_v010f_kinetic_metadata.py`。文档同步 `docs/V010E_ATOMIC_INFRASTRUCTURE.zh.md`（规范字段、定向命令与 CI run 记录）、`docs/V010E_LOW_CHARGE_RECOMBINATION_LICENSE.zh.md`（许可状态时间戳与文献核实边界）、`docs/provenance/DATA_LICENSES.md`、`tasks/plan.md`、`TASKS.md` 与本记录。未下载/导入受限数据，未触碰层 D。
2. **能力**。`atomic-kinetics/1` 与 `kinetic-admission/1` 以可选结构化字段承载能级宇称、能量零点参考、能量不确定度、过程温密适用域、分布函数、亚稳分组、相对/绝对不确定度与转换级假设（能量零点、结合能）；校验重复/未知能级、边界成对与严格递增、适用域须落在表网格内、绝对不确定度单位须匹配过程单位；缺省字段保持旧合成夹具与旧回执兼容。S1/S3/S4：统一许可申请状态（负责人通报 2026-12-20 已提交，仓库无回执）、标注 Katsonis/Skrzypkowski/Shull 元数据未核实边界与 DOI、补写 30 项目标命令与 CI run 计数。
3. **命令与结果**。`pytest tests/test_v010f_kinetic_metadata.py tests/test_atomic_kinetic_infrastructure.py tests/test_neutral_ion.py tests/test_engineering_configuration.py` → 34 passed；带覆盖率回归（V0.10-C 文档同组文件 + 新测试）→ 250 passed / 56 skipped / 1 warning；19 项架构守卫 `failed: 0`（已还原 `docs/reports/` 并删除临时覆盖率 JSON）；Ruff 通过；mypy 488 文件通过；OpenAPI 一致；`audit_package_imports --check` 通过；`verify_textbook.py` 通过；前端 23 tests、lint 0/0、build 通过；`contract_v2.py` blob 仍 `7a450905…`。本机 `data/raw/`、`reports/` 为空，raw/report 标记用例按 marker 跳过；分支未推送、未创建 PR、CI 未运行。
4. **科学影响**。无物理公式、参数、数值算法或证据等级变化；新增字段仅承载与校验来源元数据，不产生真实速率、不把待授权数据标记为已批准；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。V0.10-E 复审 S2（路径冒号/绕过准入直接构造防护）不在本轮授权范围，保留为非阻塞建议；新增结构化字段均为可选，实际接入时仍须按来源填写并经科学准入复核；OPEN-ADAS 书面许可与 2024 Ar II 作者原始数据仍在等待；GitHub CI 与 19 项守卫远端结果待推送后确认。
6. **接续计划**。待负责人授权推送分支、创建 PR 与 CI；下一轮可开展 V0.10-F 数据接入（书面许可与原始数据到位后）或源格式适配预研。接手建议：任务与起始提交｜V0.10-F 推送/PR 与独立只读复审，起点本分支最终提交或合并后 `main`；智能体或平台｜Codex Desktop（备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜独立只读审查或可写实施、`high`；选择理由｜模式与准入规则影响后续真实数据接入，需与实现会话分离；交付与验收｜固定提交独立复审无未闭环 Critical/Required，CI 全绿后由负责人决定合并；层 D 保持 `BLOCKED` 直至科学准入获批。回滚按本分支提交独立撤销。

### V0.10-F 前置全量推进：S2 准入加固、接入规范与源格式骨架

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。在 `codex/v010f-data-intake-prep` 上续作：`src/arspectwin/atomic/kinetic_admission.py` 拒绝非规范/冒号/盘符/反斜杠/遍历路径与符号链接组件，并为 `AdmittedKinetics` 增加构造令牌；`src/arspectwin/kinetics/coupled_cr.py` 为 `CoupledCRSystem` 增加构造令牌；新增 `src/arspectwin/atomic/kinetic_adapters.py`（ADF04/ADF07/ADF11 合成转换与 LXCat 桥接，不解析真实 `.dat`、不新增物理公式）；新增 `tests/test_v010f_admission_hardening.py`、`tests/test_v010f_kinetic_adapters.py` 与 `docs/V010F_DATA_INTAKE_PREP.zh.md`；同步 `docs/README.md`、`TASKS.md`、`tasks/plan.md`、`docs/V010E_ATOMIC_INFRASTRUCTURE.zh.md` 与本记录。未下载/导入受限数据，未触碰层 D。
2. **能力**。S2：路径规范化、符号链接拒绝、直接构造绕过拒绝、含糊/未复核映射拒绝；C：Ar I/Ar II 数据需求与覆盖矩阵、`kinetic-admission/1` 回执模板、接收/转换/回执流程与隔离规范；D：ADF04（有效碰撞强度/热速率，不做碰撞强度到速率换算）、ADF07（电离热系数 cm3/s→m3/s）、ADF11（log10 温密网格展开、温度外层/密度内层、有效 CR 系数）与 LXCat 激发/电离截面桥接合成转换骨架。
3. **命令与结果**。定向 6 文件 `tests/test_v010f_kinetic_metadata.py tests/test_v010f_admission_hardening.py tests/test_v010f_kinetic_adapters.py tests/test_atomic_kinetic_infrastructure.py tests/test_neutral_ion.py tests/test_engineering_configuration.py` → 53 passed / 1 skipped（Windows 无符号链接权限）；带覆盖率回归 → 269 passed / 57 skipped / 1 warning；19 项架构守卫 `failed: 0`（已还原 `docs/reports/` 并删除临时覆盖率 JSON）；Ruff 通过；mypy 489 文件通过；OpenAPI 一致；`audit_package_imports --check` 通过；`verify_textbook.py` 通过；前端 23 tests、lint 0/0、build 通过；`contract_v2.py` blob 仍 `7a450905…`。分支未推送，未运行 GitHub CI 与 raw/report 标记用例（本机数据目录为空）。
4. **科学影响**。无物理公式、速率、截面、容差或证据等级变化；新增转换骨架仅保留已声明表格与单位换算，不生成真实 Ar 速率、不把待授权数据标为已批准；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。真实 ADF 文件字节解析、真实速率表与逐态映射审批未实现；OPEN-ADAS 书面许可与 2024 Ar II 作者原始数据仍在等待；符号链接用例仅在有权限环境运行；GitHub CI 与固定提交独立复审待推送后执行；结构化的实际来源填值须在数据接入时经科学准入复核。
6. **接续计划**。待负责人授权后一起推送 `codex/v010f-data-intake-prep`（含 V0.10-E 收尾与 V0.10-F 前置全部提交）、创建 PR 并做固定提交独立只读复审。下一轮接手建议：任务与起始提交｜V0.10-F 推送/复审或真实数据接入，起点本分支最终提交或合并后 `main`；智能体或平台｜Codex Desktop（备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜独立只读审查或授权工作站可写实施、`high`；选择理由｜许可范围、态映射与速率准入需与实现会话分离；交付与验收｜固定提交独立复审无未闭环 Critical/Required、CI 全绿；真实接入需书面许可归档、独立对照与负责人科学批准，层 D 保持 `BLOCKED`。回滚按本分支提交独立撤销。

### V0.10-F 前置最终整改与科学数据准备

1. **改动**。在 PR #40 原分支、`4ad97e0` 基线完成 R1–R3。过程及回执适用域接入矩阵装配，已准入矩阵与源项使用不可变快照，映射文档和实际端点判据统一。
2. **能力**。固定电子密度的态分辨 Maxwellian 求解器检查电子温密闭区间，并拒绝非 Maxwellian 与亚稳分组数据。兼容无扩展元数据的旧记录。完成 [首版科学设计](../docs/V010F_AR_CR_SCIENCE_PLAN.zh.md) 的 23 个目标能级、反应网络、数据矩阵、温密候选窗口和 Ar III 验证。
3. **命令与结果**。`pytest tests/test_v010f_kinetic_metadata.py tests/test_v010f_admission_hardening.py tests/test_v010f_kinetic_adapters.py tests/test_atomic_kinetic_infrastructure.py tests/test_neutral_ion.py tests/test_heldout_density.py tests/test_engineering_configuration.py` 73 通过、1 跳过；Ruff、mypy 489 文件、教材、前端 lint/build 与 23 项行为及 7 项 Chromium 测试通过，历史正演 5 例精确匹配。固定最终 SHA 的 19 项守卫、独立复审及两套 GitHub CI 证据集中在 PR #40。
4. **科学影响**。设计 E0；新增测试使用合成数据。维持层 D `BLOCKED`、`m2_eedf` 为 `unreviewed`、`EXP-AR-v1.0.0` 为 `PAUSED / BLOCKED` 与冻结 `contract_v2.py`。
5. **已知问题与未运行项**。Windows 本机因权限跳过符号链接测试，目录联接测试通过。书面许可、作者原始数据、逐态低电荷复合和 Ar III 数据仍待补齐，真实速率与实验独立对照尚未执行。
6. **接续计划**。固定 PR #40 最终整改提交｜Codex Desktop｜推荐 `gpt-6.3-astra`，备选 `gpt-6.2-astra`｜`high`、全新独立只读会话｜重点逐项复核 R1–R3、科学设计和门禁｜附固定提交、审查分级与可复跑记录。批准后的数据接入由授权工作站的可写会话执行并由新会话复核；验收逐文件许可、态映射、单位及独立物理对照。本轮实现为 Codex GPT-6，宿主未展示精确版本 ID。

### V0.10-F1/F2 原子数据科学研究与解析器开发

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。基线为 PR #40 `codex/v010f-data-intake-prep @ 0605148`（PR #40 未合并，等待负责人批准，未擅自合并）；新建本地分支 `codex/v010f1-atomic-data-parsers`。新增 `src/arspectwin/atomic/adf_parsers.py`（ADF04/ADF07/ADF11 解析器）与 `tests/test_v010f1_adf_parsers.py`；新增 `docs/V010F1_ADF_FORMAT_REFERENCE.zh.md`、`docs/V010F1_PERSONAL_DATA_RESEARCH_GUIDE.zh.md`、`docs/V010F1_TARGET_NETWORK_MATRIX.zh.md`、`docs/V010F1_LOW_CHARGE_RECOMBINATION_GAP.zh.md`、`docs/V010F1_ARIII_BOUNDARY_PLAN.zh.md`、`docs/V010F1_DATA_INTAKE_CHECKLIST.zh.md`；同步 `docs/README.md`、`docs/V010F_DATA_INTAKE_PREP.zh.md`、`docs/V010F_AR_CR_SCIENCE_PLAN.zh.md`、`tasks/plan.md`、`TASKS.md` 与本记录。未下载/导入真实受限数据，未新增物理公式、速率或映射推断。
2. **能力**。ADF04 基础 ITYP=3 固定列子集（拒绝高级母项/其他 ITYP/非激发类）、ADF07（NSEL/ISEL、eV 与 cm³/s）、ADF11 未分辨（log10 温密轴、温度外层/密度内层、Z1 分块；拒绝分辨/亚稳布局）均只忠实提取原始数值/单位并带结构与数值错误处理；6 项原创合成夹具；个人研究手册（本地 D:/Research/ArAtomicData 隔离、许可前置、回执模板）、ADF 格式参考（官方/实现假设/待确认分层）、23 目标态逐过程反应需求矩阵、低电荷 RR/DR/TBR 缺口报告、Ar III 边界评估计划与取得许可后的逐文件接入清单。
3. **命令与结果**。PR #40 `0605148` CI run 50606855116 全绿（未合并）；定向 8 文件 `pytest tests/test_v010f1_adf_parsers.py tests/test_v010f_kinetic_metadata.py tests/test_v010f_admission_hardening.py tests/test_v010f_kinetic_adapters.py tests/test_atomic_kinetic_infrastructure.py tests/test_neutral_ion.py tests/test_heldout_density.py tests/test_engineering_configuration.py` → 79 passed / 1 skipped；带覆盖率回归（`pytest tests/test_v010f1_adf_parsers.py tests/test_v010f_kinetic_metadata.py tests/test_v010f_admission_hardening.py tests/test_v010f_kinetic_adapters.py tests/test_atomic_kinetic_infrastructure.py tests/test_neutral_ion.py tests/test_heldout_density.py tests/test_v010a_ilsf_domain.py tests/test_v010b_composition_closure.py tests/test_v08_r*.py tests/test_v09*.py tests/test_v091_*.py tests/test_v092_*.py tests/test_v093_*.py tests/test_backend_*.py tests/test_engineering_configuration.py tests/test_eedf_network.py tests/test_v07_transient_cr_and_sr430.py --cov=arspectwin --cov=backend --cov-report=json:v010f1-coverage.json -q`）→ 351 passed / 1 skipped / 1 warning；19 项架构守卫 failed: 0（已还原 `docs/reports/` 并删除临时覆盖率 JSON）；Ruff、mypy 490 文件、OpenAPI 一致、`audit_package_imports --check`、`verify_textbook.py`、前端 23 tests / lint 0/0 / build 通过；`check_forward_replay` 5 例自比较一致；`contract_v2.py` blob 仍 `7a450905…`。分支未推送，未运行 GitHub CI；本机含本地数据（`data/raw/` 13 文件 + 1 子目录（共 14 项）、`reports/` 94 项、`data/processed/` 2 项），raw/report 标记用例实际执行并通过，仅符号链接用例因 Windows 权限跳过 1 项。
4. **科学影响**。无物理公式、速率、截面、容差或证据等级变化；解析器只读取公开格式并保留原始单位/log10 表示，不执行碰撞强度→速率、UHF/单位转换或映射推断；23 态矩阵与低电荷/Ar III 文档仅为 E0 需求与缺口登记；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。真实 ADAS 文件兼容性未验证（ADF04 仅基础子集、ADF11 拒绝分辨、ADF07 仅 7 段头 layout）；OPEN-ADAS 书面许可与 2024 Ar II 作者数据仍在等待，申请已提交但仓库无回执；符号链接用例仅 Windows 权限跳过；未运行全量套件与远端 CI；PR #40 尚未合并，新分支无 PR；未完成逐态映射/速率与 Ar III 定量评估。
6. **接续计划**。先在固定最终提交做全新只读独立复审（推荐 Codex Desktop `gpt-6.3-astra` 高推理，备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实；复审后按授权推送/PR/CI；不得未授权合并 PR #40 或发布）。个人真实数据研究由负责人许可后在本地独立执行；取得书面许可与原始表后按接入清单扩展真实文件解析（先核对格式差异与子集外结构）、单位/映射与独立对照，层 D 另行科学审批。回滚按本分支提交独立撤销。

### V0.10-F1/F2 第二轮复审残余建议处置

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。第二轮独立复审（固定提交 `66b30b5`）Critical 0 / Required 0 / Suggestion 4。处置：`src/arspectwin/atomic/adf_parsers.py` 支持/跳过 ADF11 手册示例纯虚线分隔行、STRG1/STRG2 允许 Fortran D/E 指数（仅拒绝其他字母/括号）、移除未用 `peek_stripped`、细化 ADF04 docstring；`tests/test_v010f1_adf_parsers.py` 增至 8 项（新增虚线分隔行含 resolved-like 拒绝、Fortran D/E 指数用例）；`docs/V010F1_ADF_FORMAT_REFERENCE.zh.md` 更新 IZ1MIN 原文语义、去掉 ADF07 不存在的 IL 变量、记录虚线分隔支持与夹具示例说明；同步 `TASKS.md`、`tasks/plan.md`、本记录。未下载/导入受限数据，未推送、未合并 PR #40。
2. **能力**。ADF11 未分辨解析支持手册式纯虚线分隔；ADF04 数值字段接受 `D/d/E/e` 指数而不误判为母项；ADF07/ADF11/ADF04 尾随允许纯虚线；文档与测试计数、命令一致。
3. **命令与结果**。`tests/test_v010f1_adf_parsers.py` 8 passed；定向 8 文件 81 passed / 1 skipped；带覆盖率回归 353 passed / 1 skipped / 1 warning；19 项架构守卫 failed: 0（已还原 `docs/reports/` 并删除临时覆盖率 JSON）；Ruff、mypy 490 文件、OpenAPI 一致、`verify_textbook.py` 通过；`contract_v2.py` blob 仍 `7a450905…`。分支未推送，未运行 GitHub CI。
4. **科学影响**。无物理公式、速率、截面、容差或证据等级变化；解析仍仅忠实提取，不做单位/物理转换或缺失值推断；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。真实 ADAS 文件兼容性仍未验证（待书面许可与原表）；完整全量套件未运行（此前 10 分钟超时）；Chromium E2E 未在本轮运行；PR #40 未合并、本分支未推送。
6. **接续计划**。待负责人授权推送 `codex/v010f1-atomic-data-parsers`、创建 PR 与 CI；是否合并 PR #40 由负责人另行批准（不得未授权合并/发布）。个人真实数据研究在书面许可后由负责人本地执行；真实文件接入按逐文件接入清单与独立复审进行。回滚按本分支提交独立撤销。

### V0.10-F1/F2 第三轮复审残余建议处置（S1–S3）

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。第三轮独立只读复审（固定提交 `03368f1`）Critical 0 / Required 0 / Suggestion 3。处置：`docs/V010F1_ADF_FORMAT_REFERENCE.zh.md` §1.2 明确 STRG1/STRG2 支持 Fortran `D/d/E/e` 指数且仅拒绝其他字母/括号母项标记，记录纯虚线尾随（至少 3 个 `-`）与 ADF11 系数行间虚线；§2.2/§3.2/§4 同步尾随规则；`tests/test_v010f1_adf_parsers.py` 增至 9 项（新增 ADF11 系数行间虚线、3 虚线尾随允许、2 虚线与含空格虚线拒绝）；修正 `tasks/todo.md` 笔误“ADF07/A AD11/ADF04”为“ADF07/ADF11/ADF04”；同步 `TASKS.md`、`tasks/plan.md`、本记录。未推送、未合并 PR #40。
2. **能力**。文档与实现一致：ADF04/07/11 指数、虚线分隔与尾随规则统一；ADF11 行间虚线已有自动测试；短虚线与含空格虚线边界明确。
3. **命令与结果**。`tests/test_v010f1_adf_parsers.py` 9 passed；定向 8 文件 82 passed / 1 skipped；带覆盖率回归 354 passed / 1 skipped / 1 warning；19 项架构守卫 failed: 0（已还原 `docs/reports/` 并删除临时覆盖率 JSON）；Ruff、mypy 490 文件、OpenAPI 一致、`verify_textbook.py` 通过；`contract_v2.py` blob 仍 `7a450905…`。分支未推送，未运行 GitHub CI。
4. **科学影响**。无物理公式、速率、截面、容差或证据等级变化；解析仍仅忠实提取、不做单位/物理转换或缺失值推断；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。真实 ADAS 文件兼容性仍未验证（等待书面许可与原表）；全量套件、Chromium E2E 未运行；PR #40 未合并、本分支未推送。
6. **接续计划**。待负责人授权推送 `codex/v010f1-atomic-data-parsers`、创建 PR 与 CI；是否合并 PR #40 与是否进行第四轮复审由负责人决定（不得未授权合并/发布）。个人真实数据研究在书面许可后由负责人本地执行；真实文件接入按接入清单与独立复审进行。回滚按本分支提交独立撤销。

### V0.10-F1/F2 第四轮独立只读复审确认（S1–S2 处置）

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。第四轮独立只读复审（固定提交 `d81a5dd`）Critical 0 / Required 0 / Suggestion 2；处置提交 `397513b` 仅修改 `docs/V010F1_ADF_FORMAT_REFERENCE.zh.md` 与 `tasks/todo.md`（+4/−4）：修正笔误“解析仍只见证提取”→“解析仍仅忠实提取”，并将虚线/分隔规则改为“内部含空格或标签不视为纯虚线（行首尾空白忽略）”、§2.2 改为 Fortran `D/d/E/e`。未改代码、测试、物理或契约；未推送、未合并 PR #40。
2. **能力**。文档与实现一致（`_is_delimiter_line` 先 `strip()` 后要求 ≥3 个 `-`；`_FORTRAN_FLOAT` 接受 `[EeDd]`；`_has_unsupported_parent_text` 仅拒绝非 DdEe 字母/括号）；S1–S2 闭环。第五轮复审（固定提交 `397513b`）Critical 0 / Required 0 / Suggestion 1，仅建议补记本六项记录，已由本提交处置。
3. **命令与结果**。第五轮复审独立核实：`git diff d81a5dd..397513b --stat` 仅 2 文档 +4/−4；`contract_v2.py` blob 仍 `7a450905…`；`verify_textbook.py` 通过（0 断链）；改动文件 LF、无零宽/BOM、`git diff --check` 干净；轻量复跑 `tests/test_v010f1_adf_parsers.py` 9 passed、`ruff check .` 通过；本机远端仅 `main` 与 `codex/v010f-data-intake-prep @ 0605148`，PR #40 仍 `OPEN`、`mergedAt=null`。全量套件、mypy、OpenAPI、Chromium E2E、GitHub CI 未运行（本轮仅文档改动）。
4. **科学影响**。无物理公式、速率、截面、容差或证据等级变化；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`；未下载/导入受限数据。
5. **已知问题与未运行项**。本分支 `codex/v010f1-atomic-data-parsers` 未推送、无 PR/CI；PR #40 未合并待负责人批准；真实 ADAS 文件兼容性、真实 Ar 速率与逐态映射/Ar III 定量评估仍待许可与数据；全量套件与 Chromium E2E 未运行。
6. **接续计划**。待负责人授权后推送 `codex/v010f1-atomic-data-parsers`、创建 PR 与 CI，并决定是否合并 PR #40（不得未授权合并/发布）。接手建议：任务与起始提交｜V0.10-F1/F2 推送/PR/CI 或 V0.10-F 真实数据接入，起点本分支最终提交或合并后 `main`；智能体或平台｜Codex Desktop（备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜独立只读审查或授权工作站可写实施、`high`；选择理由｜许可范围与真实文件差异需与实现会话分离；交付与验收｜固定提交复审无未闭环 Critical/Required、CI 全绿；真实接入按逐文件接入清单与独立对照执行，层 D 另行审批。回滚按本分支提交独立撤销。

### V0.10-F1/F2 阶段验收与交接

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。固定代码提交 `397513b`（含 `090f741` 记录提交）上完成阶段验收：核对本地分支/远端/差异与数据隔离，复跑定向与工程回归；本次仅追加验收记录到 `TASKS.md`、`tasks/plan.md` 与本记录，未改代码/测试/契约，未推送、未合并 PR #40。
2. **能力**。确认 `parse_adf04`/`parse_adf07`/`parse_adf11` 直接读取公开格式原始文本（固定列、`/` 分隔字段、温度/密度网格与原始单位），不是对已解析数组的格式转换；`kinetic_adapters.py` 仅为下游合成转换。确认隔离：`data/raw/`、`reports/`、`data/private/` 均被 `.gitignore` 忽略，跟踪仅 `data/raw/.gitkeep`；本机 raw 14 项、reports 94 项、processed 2 项均未入库；`D:/Research/ArAtomicData` 未创建；分支无受限数据或真实 ADF 文件。
3. **命令与结果**。`git status --short --branch` 干净，HEAD `090f741`；相对 PR #40 基线 `0605148` 14 文件 +1363 行；`git ls-files data/raw reports data/private` 仅 `.gitkeep`；`contract_v2.py` blob 仍 `7a450905…`。定向 8 文件 82 passed / 1 skipped；覆盖率回归 354 passed / 1 skipped / 1 warning；19 项架构守卫 failed: 0（已还原 `docs/reports/` 并删除 `v010f1-coverage.json`）；Ruff、mypy 490 文件、OpenAPI、导入边界、教材、`check_forward_replay` 5 例、`arspectwin.verify`（含后端 43 passed）通过；前端 23 tests、lint 0/0、build、Chromium E2E 7 passed。行尾检查：`adf_parsers.py`/测试/`tasks/plan.md`/`TASKS.md` CRLF 0，`tasks/todo.md` 27 行 CRLF、无零宽字符。GitHub CI 未运行（分支未推送）；PR #40 仍 `OPEN` 未合并。
4. **科学影响**。无物理公式、速率、截面、容差或证据等级变化；解析器仍为公开格式子集与原创合成夹具，不宣称真实 ADAS 文件兼容性或真实 Ar 速率验证；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。真实书面许可与原始数据未到位，真实 ADF 差异、逐态映射、低电荷 RR/DR/TBR 与 Ar III 定量评估未完成；符号链接用例因 Windows 权限跳过 1 项；全量 pytest 未运行（此前超时，本轮用覆盖率回归代替）；GitHub CI、PR 创建/更新未运行；PR #40 合并待负责人批准。
6. **接续计划**。将本次验收收口提交作为固定最终提交交独立只读复审；待负责人授权后推送 `codex/v010f1-atomic-data-parsers`、创建 PR 并运行 CI；是否合并 PR #40 由负责人另行批准（不得未授权合并/发布）。真实数据研究由负责人在书面许可后于仓库外本地执行；真实文件接入按逐文件接入清单与独立复审执行；层 D 另行科学审批。接手建议：任务与起始提交｜V0.10-F1/F2 固定最终提交独立只读复审，起点本次验收收口提交或 PR #40 合并后 `main`；智能体或平台｜Codex Desktop（备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜独立只读审查（新会话）或授权工作站可写实施、`high`；选择理由｜格式边界、数据隔离与科学计划需与实现会话分离；交付与验收｜固定提交复审无未闭环 Critical/Required、CI 全绿；层 D 保持 `BLOCKED` 直至科学准入获批。回滚：撤销本次文档提交即可。


### V0.11-A 数据独立的耦合碰撞辐射计算引擎

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。基线 `main @ de75adc`，新建分支 `codex/v011a-coupled-cr-engine`。修改 `src/arspectwin/atomic/adf_parsers.py`（R1 单点温度、R2 严格 token/溢出/下溢规则）、`src/arspectwin/atomic/kinetic_adapters.py`（R3 `adf04_processes_from_parsed`/`adf07_processes_from_parsed`/`adf11_processes_from_parsed` 与元数据）、`src/arspectwin/kinetics/coupled_cr.py`（单点范围、只读电子条件/回执适用域/过程记录）；新增 `src/arspectwin/simulate/coupled_cr_forward.py`（统一合成正演与归档校验）、`tests/test_v011a_adf_intake.py`、`tests/test_v011a_coupled_cr_engine.py`、`docs/V011A_COUPLED_CR_ENGINE.zh.md`；同步 `tests/test_v010f_admission_hardening.py`、`docs/README.md`、`docs/V010F1_ADF_FORMAT_REFERENCE.zh.md`、`docs/V010F_DATA_INTAKE_PREP.zh.md`、`TASKS.md`、`tasks/plan.md` 与本记录。未改前端/API/冻结契约，未下载/导入受限真实数据。
2. **能力**。R1：ADF07 单点解析/转换与下游精确边界、不外推；R2：固定列切片与空白分隔完整数值 token 规则，拒绝非法/粘连/溢出/下溢/缺失字段；R3：三类解析结果到规范 `KineticProcess` 的显式转换，独立验证单位、方向、形状与有效系数隔离；引擎：多能级/多电荷态、激发/退激发、辐射、二体/三体、开闭边界、稳态/瞬态、守恒、适用域与不确定度记录；统一链：数据读取→转换→网络→矩阵→布居→`atomic_cr_spectrum`→`spectrum_v2`/`forward_spectrum`→仪器计数→NPZ/清单归档与校验；科学状态六维解耦，合成归档明确 `not_validated`/`not_released`。
3. **命令与结果**。新增 `pytest tests/test_v011a_adf_intake.py tests/test_v011a_coupled_cr_engine.py -q` → **21 passed**（13+8）；相关回归（V0.10-F 解析/适配/元数据/准入、V0.10-E 原子动力学、既有正演）→ **132 passed / 1 skipped / 1 warning**；带覆盖率回归 → **404 passed / 1 skipped / 1 warning**；19 项架构守卫 **failed: 0**（已还原 `docs/reports/` 并删除临时 `v011a-coverage.json`）；Ruff、mypy **491** 文件、OpenAPI 一致、导入边界（491 模块/127 包边/L0–L6）、教材、正演重放、前端 23 tests/lint 0-0/build、Chromium E2E 7 passed；`contract_v2.py` blob `7a450905…` 不变；全量 CI 等效本地测试（代码提交 `b6b640c`）→ **3665 passed / 38 skipped / 378 deselected / 6 warnings**（17m24s）；独立只读子代理审查 Required 1（小写 `d/e` 零值 token 误判）已修复，开放边界清单/测试建议已补；GitHub CI 尚未运行（未推送）。所有测试输入为 synthetic。
4. **科学影响**。无新增碰撞强度→速率公式、无真实 Ar 速率或实验数据；K→eV 仅用精确 SI 玻尔兹曼常数作单位换算并列为待独立审查约定；ADF11 有效系数保持独立对照语义，不被当作逐态基元过程；求解器默认固定 Maxwellian 电子浴、线性域内插值、合成零光学厚度与通用仪器假设均仅用于数学/软件验证。层 D 保持 `BLOCKED`、`m2_eedf` 保持 `unreviewed`、`EXP-AR-v1.0.0` 保持 `PAUSED / BLOCKED`，`AR_COUPLED_CR_READINESS` 保持 `blocked`。
5. **已知问题与未运行项**。真实 ADF 文件兼容性、真实 Ar 速率/逐态映射、低电荷 RR/DR/TBR 与 Ar III 定量评估未执行；真实科学验证 E4–E6 未开展；符号链接测试因 Windows 权限跳过 1 项；GitHub CI 未运行（分支未推送）；固定最终提交的独立只读复审待授权后开展；未开放生产模型或前端入口。
6. **接续计划**。以固定最终提交交全新只读会话复审（推荐 Codex Desktop `gpt-6.3-astra` 高推理，备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实）；复审无未闭环 Critical/Required 并经负责人授权后再推送/PR/CI。后续按 [V0.11-A 文档 §7](../docs/V011A_COUPLED_CR_ENGINE.zh.md) 的 V0.11-B 计划推进真实数据适配/独立审查、求解器扩展的科学审批、不确定度传播与 E4–E6 验证；不得未授权放行层 D 或把待授权数据引入仓库/CI。回滚按本分支提交独立撤销。

### V0.11-A 合并收口

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。在合并后 `main @ 0df10be` 新建 `docs/v011a-merge-closure`，更新 `TASKS.md`、`tasks/plan.md`、本记录、`docs/V011A_COUPLED_CR_ENGINE.zh.md`、`docs/project_status.zh.md`、`docs/project_status.en.md`、`CHANGELOG.md` 的 V0.11-A 合并收口状态；未改代码、测试、数据或冻结契约。
2. **能力**。登记 PR #42 合入 `main`（merge commit `0df10be`，固定提交 `0099b2b`/代码提交 `b6b640c`，远端源分支自动删除）、合并前 CI run 50646310994 全绿、合并后 push CI run 50648392548：success（frontend、quality 3.12、quality 3.13 pass，full skipped）；汇总本地全量 CI 等效测试、独立只读复审与边界状态；V0.11-A 文档增加 §8 合并收口与回滚说明。
3. **命令与结果**。PR #42 合并前 CI run 50646310994：frontend pass 46s、quality (3.12) pass 18m36s、quality (3.13) pass 15m42s、full skipped；合并后 push CI run 50648392548：success（frontend、quality 3.12、quality 3.13 pass，full skipped）；本地全量 CI 等效测试（`b6b640c`）3665 passed / 38 skipped / 378 deselected / 6 warnings；新增 21 passed；相关回归 132 passed / 1 skipped；覆盖率回归 404 passed / 1 skipped；19 项守卫 failed: 0；Ruff、mypy 491、OpenAPI、导入边界、教材、正演重放、前端 23 tests/lint/build/E2E 7 通过；`contract_v2.py` blob `7a450905…` 不变。收口文档校验通过后提交。
4. **科学影响**。无新增物理公式、数据或实验验证；全部仍为 synthetic 数学/软件验证（E2/E3），真实科学验证 E4–E6 未执行；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`、`AR_COUPLED_CR_READINESS` `blocked` 不变；未下载/导入受限数据，未创建标签或发布。
5. **已知问题与未运行项**。真实 ADF 文件兼容性、真实 Ar 速率/逐态映射、低电荷 RR/DR/TBR 与 Ar III 定量评估未执行；非阻塞复审建议（归档附加字段校验、共享过程记录说明、既有 `adf11_effective_process` 直调溢出包装）留待后续；符号链接测试因 Windows 权限跳过 1 项。收口 PR 自身 CI 与合并记录见 PR。
6. **接续计划**。按 [V0.11-A 文档 §7](../docs/V011A_COUPLED_CR_ENGINE.zh.md) 的 V0.11-B 计划推进：B2 真实数据适配与转换验证（需书面许可与本地回执）、B3 求解器扩展科学审批、B4 不确定度传播、B5 真实科学验证 E4–E6；任何新物理公式或默认假设先提交依据与验证方案并获批准；不得把待授权数据引入仓库/CI 或绕过准入。接手建议：起点 `main @ 0df10be` 及后续收口合并提交；Codex Desktop（备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实）；`gpt-6.3-astra`（备选账号模型选单实际值）；`high`、独立只读审查或授权可写实施；交付与验收以固定提交复审无未闭环 Critical/Required、全量 CI 绿及层 D 保持 `BLOCKED` 为准。回滚按收口与 PR #42 提交独立撤销。


### V0.11-B 计算引擎可靠性完善

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。修改 `src/arspectwin/simulate/coupled_cr_forward.py`，新增 `tests/test_v011b_engine_reliability.py`、`docs/V011B_ENGINE_RELIABILITY.zh.md`，更新任务记录；未改冻结契约、前端或数据。
2. **能力**。B01 外部动力学 + 合成 tau 明确拒绝与身份贯通；B02 清单 1.1.0 坐标/单位/仪器模型/数组摘要契约与 legacy 只读兼容；B03 种子透传、确定性/随机模式与重放范围；B04 数值重放审计（文件完整性/契约/重算分离）与失败产物清理；B05 极端数值与边界失败原因测试。
3. **命令与结果**。`pytest tests/test_v011b_engine_reliability.py tests/test_v011a_coupled_cr_engine.py tests/test_v011a_adf_intake.py -q` → 26 passed；相关回归 `tests/test_forward_pipeline.py tests/test_v010f_admission_hardening.py tests/test_v010f_kinetic_metadata.py tests/test_v011a_coupled_cr_engine.py tests/test_v011b_engine_reliability.py` → 77 passed / 1 skipped；`ruff check .`、`mypy src backend`（491 文件）、`scripts.audit_package_imports --check` 通过；`contract_v2.py` blob `7a450905…` 不变。
4. **科学影响**。无新物理公式、速率、容差或证据等级变化；新归档契约仅记录明确输入与数值身份，不宣称真实 Ar 实验验证；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。旧 `1.0.0` 归档只读 legacy 验证、不补写未知字段；真实数据/实验未接入；符号链接测试在 Windows 跳过 1 项；全量 CI 留待最终阶段统一执行。
6. **接续计划**。继续 V0.11-C 时间分辨光谱正演；后续 D/反演阶段与最终全量回归/独立审查见对应记录。接手建议：起点本分支 B 阶段提交；Codex Desktop / DeepSeek / Antigravity 可用性待核实；高风险边界审查与实现分离。


### V0.11-C 时间分辨光谱正演

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。修改 `src/arspectwin/kinetics/coupled_cr.py`；新增 `src/arspectwin/simulate/coupled_cr_timeline.py`、`tests/test_v011c_time_resolved_spectra.py`、`docs/V011C_TIME_RESOLVED_SPECTRA.zh.md`、`docs/decisions/ADR-0030-coupled-cr-timeline-solver-boundaries.md`，更新任务记录；未改冻结契约/前端/数据。
2. **能力**。任意合法采样时刻布居矩阵；瞬时谱密度立方与特征线时间序列；时段/曝光窗口契约；自适应节点 Gauss–Legendre 曝光积分与平均布居/谱/线辐射；曝光长度映射仪器 exposure 且仅对积分观测一次性采样；时间线归档与摘要校验；ADR 列出稀疏刚性、连续驱动、电子自洽反馈待审批提案。
3. **命令与结果**。`pytest tests/test_v011c_time_resolved_spectra.py tests/test_v011b_engine_reliability.py tests/test_v011a_coupled_cr_engine.py tests/test_forward_pipeline.py -q` → 相关回归通过（C 4 passed）；`ruff check .`、`mypy src backend`（491 文件）、导入边界（L0–L6）通过；`contract_v2.py` blob `7a450905…` 不变。
4. **科学影响**。无新物理公式或默认假设；曝光积分复用既有审批积分方案，明确瞬时与积分观测区别及噪声单次采样；全部 synthetic E2/E3，不描述为真实 HiPIMS；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。稀疏刚性/连续驱动/自洽反馈仍为待审批提案；真实数据与 E4–E6 未执行；符号链接测试 Windows 跳过 1 项；最终全量回归留待阶段收尾。
6. **接续计划**。进入 V0.11-D 批量虚拟实验与灵敏度分析；后续 V0.12-A 反演与最终全量回归/独立只读审查见对应记录。接手建议：起点本分支 C 阶段提交；平台/模型按任务记录与宿主实际情况核实。


### V0.11-D 批量虚拟实验与灵敏度分析

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。新增 `src/arspectwin/simulate/coupled_cr_experiment.py`、`src/arspectwin/simulate/coupled_cr_sensitivity.py`、`tests/test_v011d_virtual_experiments_sensitivity.py`、`docs/V011D_VIRTUAL_EXPERIMENTS_SENSITIVITY.zh.md`，更新任务记录；未改冻结契约/前端/数据。
2. **能力**。参数化稳态/时间门控合成实验；温度、密度、初始布居、脉冲时长、仪器参数扫描；域预检与失败工况记录；稳定数据集身份/血缘/种子复现；局部标准化 Jacobian/Fisher/SVD/相关性、边界单侧差分、步长与秩亏检查；谱线/波段灵敏度；六类不确定度预算（未知显式记录、合成来源可覆盖）。
3. **命令与结果**。`pytest tests/test_v011d_virtual_experiments_sensitivity.py -q` → 4 passed；相关回归 C+B+A+D 通过；Ruff、mypy（实验/灵敏度模块）通过；`contract_v2.py` blob `7a450905…` 不变。
4. **科学影响**。无新物理公式/默认假设；仅复用既有可辨识性与不确定度组件；未将单位权重或合成噪声解释为真实测量不确定度；全部 synthetic E2/E3；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。真实验证 E4–E6 未执行；扫描结果当前为结构化内存数据集（身份/血缘完整）；缺少真实仪器/数据不确定度时保持 unknown；最终全量回归与独立审查留待阶段收尾。
6. **接续计划**。进入 V0.12-A 耦合 CR 参数反演，复用本阶段实验模型与既有 `infer.unified_problem`/可辨识性/诊断契约。接手建议：起点本分支 D 阶段提交；平台/模型按任务记录核实；高风险边界审查与实现分离。


### V0.12-A 耦合 CR 合成参数反演

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。新增 `src/arspectwin/simulate/coupled_cr_inversion.py`、`tests/test_v012a_coupled_cr_inversion.py`、`docs/V012A_COUPLED_CR_INVERSION.zh.md`，更新任务记录；未改冻结契约/前端/API/数据。
2. **能力**。稳态光谱单/多参数合成反演；时间门控曝光积分光谱合成反演；无噪声与合成噪声；多初值收敛与 attempts 保留；局部数据 Fisher 1σ 置信区间；残差/白化残差/失配诊断与拒诊；秩亏不可辨识拒诊；同模型合成闭环（inverse crime 警示）与独立工况范围区分；完整输入/观测/结果/证据归档与校验。
3. **命令与结果**。`pytest tests/test_v012a_coupled_cr_inversion.py -q` → 4 passed（4.25s）；B/C/D/A 相邻相关回归通过；Ruff、mypy 通过；`contract_v2.py` blob `7a450905…` 不变。
4. **科学影响**。无新物理公式/默认假设；只复用既有统一反演、可辨识性、不确定度与失配诊断组件；所有观测为 synthetic E3，同模型闭环仅软件验证，不宣称真实等离子体诊断有效；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`。
5. **已知问题与未运行项**。真实实验 E4–E6、标定/独立观测未接入；真实数据许可仍独立管理；“独立工况”仅由调用者显式声明 provenance，未自动验证实验独立性；最终全量 3.12/3.13 回归、19 项守卫、前端与独立只读审查留待阶段收尾。
6. **接续计划**。执行全量本地回归/守卫/前端与固定提交全新只读审查；修复重大问题后再考虑推送/PR（当前未获推送/合并授权）。后续真实数据与 E4–E6 仍受许可/准入/科学审批约束，不绕过层 D 门禁。接手建议：起点本分支最终提交；平台/模型实际可用性由接手者核实。

## 2026-12-21 V0.11-B/C/D/A 收尾验收与独立复审（固定提交 `ebd73fb`）

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。提交 `ebd73fb` 修复上轮只读复审两项 Required：`coupled_cr_timeline.py` 清单写入完整仪器模型参数与哈希、动力学/光学厚度身份、随机性/重放范围与派生规则，验证器核对身份、完整仪器与逐曝光有效仪器、窗口/积分误差、实际派生种子（按 `SeedSequence([seed,index])` 重算）、曝光数组形状与积分语义；逐曝光记录实际子种子并记录策略 `numpy_seed_sequence_child_per_exposure`。同时修正 `coupled_cr_experiment.py` 布尔参数拒绝与观测 provenance `value_semantics`（sampled/expected），补充身份/策略/种子/仪器篡改测试。文档更新 `docs/V011C_TIME_RESOLVED_SPECTRA.zh.md` 与 `docs/README.md` 索引。
2. **能力**。时间线归档具备与 V0.11-B 正演归档同级的自描述与防篡改契约，可核查每个曝光的种子派生与有效仪器；合成观测明确区分期望计数与采样计数；参数校验拒绝布尔伪装密度。
3. **命令与结果**。定向 B/C/D/A 18 passed；相关回归 201 passed / 1 skipped；Ruff 通过；mypy 495 文件通过；19 项架构守卫 failed: 0；导入边界 modules=495 package_edges=127；教材检查 PASSED；`contract_v2.py` blob 仍 `7a450905…`；前端 lint 0/0、23 tests、build 通过。全量 CI 等效本地测试两次：3681 passed / 2 failed / 38 skipped / 378 deselected / 6 warnings（15:15）与 3680 passed / 3 failed / 38 skipped / 378 deselected / 6 warnings（14:58）；失败均在未改动的 M1 旧 HTTP/并发测试，错误为 Windows `WinError 10053` 或临时 `run.state.json` `PermissionError`，孤立重跑可通过或偶发，相关源码不在本轮 diff；本机无 Python 3.12，3.12 覆盖仅由 CI 矩阵提供且当前未运行 GitHub CI。
4. **科学影响**。无新物理公式、默认假设或容差变化；只增强归档/可复现契约与校验；全部 synthetic E3，不宣称真实等离子体诊断或真实 HiPIMS；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED` 不变。
5. **已知问题与未运行项**。固定提交 `ebd73fb` 全新只读复审 Critical 0 / Required 0，4 条非阻塞建议留作后续加固（异常 `exposure_s: null` 转 `ValueError`、`kinetics_origin`/tau kind 交叉核对、数组形状/`seed=None` 直接篡改测试、schema 版本仍 `1.0.0`）；旧 M1 HTTP/并发测试在 Windows 本机偶发抖动待独立处置；Python 3.12 本地不可用；真实实验 E4–E6 与真实数据接入未执行；分支未推送、未合并、未发布、未创建标签。
6. **接续计划**。在收到负责人授权后再推送分支、创建 PR 并运行 GitHub CI（含 3.12/3.13 矩阵）；后续可选加固 4 条非阻塞建议或单列旧 M1 测试 Windows 抖动问题；真实数据/求解器扩展继续按许可、数据准入与科学审批推进。接手建议：任务与起始提交｜固定提交 `ebd73fb` 推送与 CI 收口或后续加固，起点本分支 HEAD；智能体或平台｜Codex Desktop（备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜授权可写实施或独立只读审查、`high`；选择理由｜涉及远端 CI 与后续科学边界需分离审查；交付与验收｜CI 3.12/3.13 通过、固定提交复审无未闭环 Critical/Required、层 D 等门禁不变。

## 2026-12-21 V0.13-R0 质量验收整改

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。R01：严格 JSON 测试不依赖 Linux/Windows 反演接受状态差异，稳定注入 NaN/Infinity/-Infinity 并断言篡改载荷写入；R02：工作台归档逐文件边界/符号链接/普通文件检查，补缺失文件、非法/非对象 JSON、非普通文件、链接与 list_runs 防护测试；R03：研究准备清单/光谱分别保存观测、相对响应、ILSF 波长网格与介质、扩展物理单位、不确定度与适用范围，标定覆盖不足阻塞、禁止隐式介质转换/外推；R04：ValidationEvidence dataclass 约束证据等级；更新 V013A/V013B 文档。
2. **能力**。修复 PR #45 CI 唯一失败用例；归档路径/JSON/链接隔离与实验标定契约可核查性增强，不弱化测试断言与科学阈值。
3. **命令与结果**。`pytest tests/test_v012b_scientific_contract.py tests/test_v012d_validation_performance.py tests/test_v013a_coupled_cr_workbench.py tests/test_v013b_research_preparation.py -q` → 19 passed；Ruff 全仓通过；mypy 501 文件通过；19 项架构守卫 failed: 0；教材检查 PASSED；`contract_v2.py` blob 不变；待推送复跑 GitHub 3.12/3.13 CI、Windows 回归及 full CI。
4. **科学影响**。无物理公式/数值算法/容差/门禁变更；标定网格/介质/适用范围显式保留，禁止隐式补全；全部合成 E2/E3，层 D/`m2_eedf`/EXP-AR 状态不变。
5. **已知问题与未运行项**。Linux/Windows 接受状态差异源于无噪极小残差符号诊断的平台微差，不在测试中固定接受状态；R1/R2/V14-A/B 未开始；full CI 需触发。
6. **接续计划**。提交并推送 R0 修复，观察 PR #45 3.12/3.13 CI；随后推进 R1 架构统一。接手建议：起点本分支 R0 提交；平台/模型实际可用性由接手者核实。

## 2026-12-21 V0.12-B/C/D + V0.13-A/B 最终验收与复审闭环（固定提交 `de71d63`）

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。两轮独立只读复审 Required 闭环：`6019abc` 修复观测绑定动力学/速率表/准入/光学厚度 provenance、扫描归档基于归一化耗时摘要重放、稳态后端拒绝瞬态字段、前端 pending 编辑失效竞态与重放 abort/序列守卫；`de71d63` 兼容旧扫描归档摘要并修复前端瞬态切稳态隐藏字段回归、`list_runs` 清单路径约束与重放失败残留徽标。新增对应后端/E2E 回归。
2. **能力**。五里程碑均达到阶段验收：科学契约加固与 Windows HTTP 稳定（V0.12-B）、多窗口/多波段联合诊断（V0.12-C）、独立解析/重复恢复/性能验证（V0.12-D）、统一合成耦合 CR 工作台与 CLI/REST/React 入口（V0.13-A）、只读实验研究准备适配（V0.13-B）；证据始终限定 synthetic E2/E3。
3. **命令与结果**。定向/回归：新增 20 项测试、耦合 CR 回归 42 passed、V0.13-A 后端/治理 27 passed、实验接口回归 26 passed；Ruff 全仓通过；mypy 501 文件；19 项架构守卫 failed: 0；OpenAPI 类型一致；教材 PASSED；前端 lint 0/0、23 unit、build、Playwright 8 passed；全量适用本地回归（Python 3.13.17）**3706 passed / 38 skipped / 378 deselected / 6 warnings（18:56）**；`contract_v2.py` blob `7a450905…` 不变。
4. **科学影响**。不更改已审批物理公式、默认假设或权威求解器；ADR-0030 仍为 Proposed；缓存优化结果摘要一致；全部合成 E2/E3 证据，未宣称真实实验 E4–E6；层 D、`m2_eedf`、`EXP-AR-v1.0.0` 门禁不变。
5. **已知问题与未运行项**。本机无 Python 3.12，3.12 矩阵依赖未运行的 GitHub CI；分支未推送/未合并/未发布（无授权）；真实数据准备需等待许可与审批；最终复核 6 条非阻塞建议记录在 `TASKS.md` 待后续加固。
6. **接续计划**。等待负责人决定是否授权推送/PR/运行 GitHub CI（含 3.12/3.13 质量矩阵与 full CI）及是否合并；合并前如需可继续处置非阻塞建议。接手建议：任务与起始提交｜固定提交 `de71d63` 推送、CI 收口或非阻塞加固；智能体或平台｜Codex Desktop（备选 DeepSeek `deepseek-v4-pro` Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/授权可写实施、`high`；选择理由｜涉及远端 CI 与科学边界最终确认；交付与验收｜推送后 CI 3.12/3.13 与前端全绿、固定提交复审无未闭环 Critical/Required、门禁与冻结身份不变。

## 2026-12-21 V0.13-B 实验数据与研究准备（提交 `9e463e0`）

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。新增 `simulate/research_preparation.py`（规范化只读研究准备清单/原始光谱/波长标定/相对响应/可选 ILSF、处理历史与对齐残差报告）与 `tests/test_v013b_research_preparation.py` 3 项；未改现有实验/标定接口或 EXP-AR-v1.0.0 冻结边界。
2. **能力**。原始光谱文件哈希校验且只读（字节不变），复用既有波长多项式标定与相对响应原语；保留来源/许可/单位/时间箱/积分窗口；缺失标定/授权显式阻塞不伪造结果；理论-观测网格/介质严格匹配后报告残差，网格不一致不隐式重采样。
3. **命令与结果**。`pytest tests/test_v013b_research_preparation.py -q` → 3 passed；实验接口/导入/观测/预处理回归 26 passed；Ruff 全仓通过；mypy 501 文件通过；19 项架构守卫 failed: 0；教材检查 PASSED；`contract_v2.py` blob `7a450905…` 不变。
4. **科学影响**。无新物理公式/默认假设；实验接口路径证据等级 E0 且 `experimental_validation=false`、`scientific_validation=not_validated`；合成夹具 E3；不宣称 E4–E6；层 D/EXP-AR 等门禁不变。
5. **已知问题与未运行项**。未接入真实实验数据或真实标定文件；未提供新的后端/前端入口（按规范化文件接口复用即可）；未运行完整适用全量回归、Python 3.12 本地矩阵与 GitHub CI。
6. **接续计划**。执行最终全量适用回归、前端复核与固定提交独立只读审查，Critical/Required 闭环后报告并等待负责人决定远端写入/PR/合并。接手建议：任务与起始提交｜最终固定提交独立审查与全量验收，起点本分支 HEAD；智能体或平台｜Codex Desktop（备选 DeepSeek `deepseek-v4-pro` Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查/验收、`high`；选择理由｜五里程碑需固定提交复核且涉及科学边界；交付与验收｜全量回归与静态检查结果明确、无未闭环 Critical/Required、冻结身份与门禁不变。

## 2026-12-21 V0.13-A 统一科研工作台整合（提交 `b25eb73`）

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。新增隔离合成夹具/能力元数据 `coupled_cr_synthetic.py`、`backend/coupled_cr_workbench.py`（模拟/扫描/灵敏度/联合/归档/重放服务）、任务注册 `coupled_cr_synthetic_workbench`、REST/CLI 统一绑定、OpenAPI 类型、前端 `CoupledCRWorkbench.tsx` 子页（虚拟实验工作区内）、后端测试与 Playwright E2E。
2. **能力**。同一权威服务支持稳态/瞬态模拟、时间工况/曝光窗口、参数扫描、灵敏度/不确定度、多窗口/多波段联合反演、归档查询与确定性重放；CLI 与 REST 共用任务操作；前端仅展示后端结果，支持取消请求、过期结果、失败提示与重放校验。
3. **命令与结果**。`pytest tests/test_v013a_coupled_cr_workbench.py tests/test_v09_authoritative_entries.py tests/test_v091_task_registry_and_dispatch.py tests/test_v08_r4_entries_and_dependency_guard.py -q` → 27 passed；前端 lint 0/0、23 unit、build 通过、Playwright 8 passed（含新 E2E）；Ruff 全仓通过；mypy 500 文件通过；OpenAPI 类型一致；19 项架构守卫 failed: 0；教材检查 PASSED；`contract_v2.py` blob `7a450905…` 不变。
4. **科学影响**。无新物理公式/默认假设；仅将既有合成能力接入工作台与归档；全部 synthetic E3，层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED` 不变，真实动力学未准入。
5. **已知问题与未运行项**。工作台仅开放合成夹具能力；真实数据/受阻模型未接入；完整适用全量回归与固定提交独立只读复审待五里程碑完成后执行。
6. **接续计划**。推进 V0.13-B 实验数据与研究准备模块：复用现有实验接缝，规范化原始光谱/格式/波长与响应标定适配、只读血缘、理论-观测对齐与报告，使用原创合成夹具验证并保持 EXP-AR-v1.0.0 冻结边界。接手建议：任务与起始提交｜V0.13-B 实验准备适配，起点 `b25eb73`；智能体或平台｜Codex Desktop（备选 DeepSeek `deepseek-v4-pro` Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜可写实现、`high`；选择理由｜仅复用现有实验接口与合成夹具，不引入真实受限数据；交付与验收｜适配/对齐/残差/报告/缺失原因/冻结边界测试通过。

## 2026-12-21 V0.12-D 数值验证、模型评估与性能（提交 `caf1e15`，补修 `629ddc3`）

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。新增 `src/arspectwin/simulate/coupled_cr_validation.py`（解析/独立参考验证套件、证据等级守卫、重复合成恢复统计、性能基准）、结果不变的 Voigt 轮廓与矩阵装配有界缓存；新增 `tests/test_v012d_validation_performance.py` 4 项、`docs/V012D_VALIDATION_PERFORMANCE.zh.md`；完善 ADR-0030 的稀疏/连续驱动/自洽反馈门槛；补修联合集合结构校验的可选参数绑定支持。
2. **能力**。独立验证覆盖二能级/三能级级联解析解、开闭边界、极端速率/时间尺度、电荷态与粒子守恒、曝光积分与计数平衡；证据等级不可用字符串升级，实验验证保持阻塞；重复恢复报告样本/接受/拒诊率/偏差/RMSE/覆盖率及生成器/预测器身份；性能基准记录状态/采样/像素/内存/耗时/加速比并验证结果摘要一致。
3. **命令与结果**。`pytest tests/test_v012d_validation_performance.py -q` → 4 passed；耦合 CR 回归（V0.11-A/B/C/D + V0.12-A/B/C/D）42 passed；Ruff 全仓通过；mypy 498 文件通过；19 项架构守卫 failed: 0；教材检查 PASSED；`contract_v2.py` blob `7a450905…` 不变。
4. **科学影响**。不更改物理公式、默认假设、权威求解器或容差；仅新增独立参考基准、证据边界和结果不变的缓存优化；全部 synthetic E2/E3，未宣称真实实验验证；层 D 等门禁不变。
5. **已知问题与未运行项**。缓存加速比在本机小规模基准约 0.9–1.0（主要耗时在仪器 ILSF，命中次数已验证），更大规模性能需后续测量；稀疏刚性/连续驱动/电子自洽反馈仍仅为 ADR-0030 提案；未运行完整全量回归与前端 E2E。
6. **接续计划**。推进 V0.13-A 统一科研工作台整合（稳态/瞬态模拟、扫描、灵敏度、联合反演、验证与归档查询重放），随后 V0.13-B 实验数据准备适配。接手建议：任务与起始提交｜V0.13-A 工作台后端/前端整合，起点 `629ddc3`；智能体或平台｜Codex Desktop（备选 DeepSeek `deepseek-v4-pro` Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜可写实现、`high`；选择理由｜需在稳定契约/验证基础上接入单一权威工作台入口；交付与验收｜CLI/后端/前端 E2E 与错误/取消/过期状态测试通过，门禁不变。

## 2026-12-21 V0.12-C 多时域联合光谱诊断（提交 `4971e40`）

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。新增 `src/arspectwin/simulate/coupled_cr_joint.py`：成员观测集合（窗口/波段/坐标/边界/掩码/仪器/噪声身份与摘要）、重复观测/混合介质/重叠窗口校验、`JointParameterBinding` 共享/局部参数绑定、透明通道索引联合桥接、联合反演报告与单窗口对照；新增 `tests/test_v012c_joint_diagnosis.py` 4 项与 `docs/V012C_JOINT_DIAGNOSIS.zh.md`。
2. **能力**。支持脉冲/余辉不同窗口与多波段联合拟合，保留成员证据与噪声协方差块；联合与单成员对比有效秩、条件数、强相关、接受状态与参数恢复；重叠曝光默认拒绝并禁止自动独立声明；模型失配可拒诊。
3. **命令与结果**。`pytest tests/test_v012c_joint_diagnosis.py -q` → 4 passed；B/C/D/A + V0.12-C 回归 30 passed；Ruff 全仓通过；mypy 497 文件通过；19 项架构守卫 failed: 0；教材检查通过；`contract_v2.py` blob `7a450905…` 不变。
4. **科学影响**。无新物理公式/默认假设；复用统一反演、可辨识性、失配与不确定度；全部 synthetic E3，未宣称真实实验诊断能力；层 D 等门禁不变。
5. **已知问题与未运行项**。联合反演归档写入/读取尚未实现（报告与证据对象在内存中完整，留待 V0.13-A 工作台归档整合）；重叠窗口仅规则记录与默认拒绝；未运行完整全量回归与前端 E2E。
6. **接续计划**。推进 V0.12-D 独立数值验证、重复恢复评估与性能基准；后续 V0.13-A 将联合诊断接入统一归档/查询/重放。接手建议：任务与起始提交｜V0.12-D 验证/性能实现，起点 `4971e40`；智能体或平台｜Codex Desktop（备选 DeepSeek `deepseek-v4-pro` Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜可写实现、`high`；选择理由｜需在联合与单窗口契约闭环后做数值基准与性能优化；交付与验收｜解析/守恒/重复恢复/性能测试通过，证据等级边界明确。

## 2026-12-21 V0.12-B 科学契约与工程可靠性（提交 `ecb0ce3`）

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。加固 `coupled_cr_experiment.py`：完整实验规范预检、`CoupledCRExperimentIdentity` 全量科学运行身份、观测/预测/仪器绑定校验、固定与自由仪器参数区分、瞬态有效仪器窗口哈希、参数单位/模式/消费校验、AdmittedKinetics 边界与合成观测拒绝外部数据；修复非零光学厚度 `transfer_mode` 标签；`coupled_cr_sensitivity.py` 波段外/覆盖不足谱线显式标记并移除最近像素回退；`coupled_cr_inversion.py` schema 1.1.0 + 旧版只读兼容、严格 JSON、0 维数组与非有限值处理、跨字段校验；平台 HTTP 增加有界非阻塞正文排空与共享文件读取重试/状态锁。新增 `tests/test_v012b_scientific_contract.py` 6 项与文档 `docs/V012B_SCIENTIFIC_CONTRACT.zh.md`。
2. **能力**。观测与预测不再仅凭数组长度匹配；科学输入变化可追踪身份并进入问题/观测/血缘；错误要求自由仪器参数哈希一致的问题消除；参数不再静默忽略；波段外谱线可区分不可计算与覆盖不足；反演归档版本演进且拒诊/非有限值可读回；Windows HTTP 拒绝/并发偶发失败得到独立修复且未删改测试。
3. **命令与结果**。`pytest tests/test_v012b_scientific_contract.py -q` → 6 passed；B/C/D/A 定向 26 passed（含新 6 项）；平台 HTTP/归档/恢复/配置集成 48 passed，关键拒绝与并发用例连续 5 轮通过；Ruff 全仓通过；mypy 496 文件通过；19 项架构守卫 failed: 0；导入边界 modules=496 package_edges=127；教材检查 PASSED；`contract_v2.py` blob `7a450905…` 不变。
4. **科学影响**。无新物理公式、默认假设或权威求解器变化；仅加固数据/身份契约、参数消费语义与归档兼容；全部 synthetic E2/E3，层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED` 不变。
5. **已知问题与未运行项**。外部 AdmittedKinetics 的端到端实验观测路径未接入合成观测（按设计拒绝）；未运行完整全量回归与前端 E2E；未评估真实实验 E4–E6；远端未推送/合并。
6. **接续计划**。推进 V0.12-C 多时域联合光谱诊断，复用新的观测绑定、身份与反演契约；继续按阶段提交与测试。接手建议：任务与起始提交｜V0.12-C 多窗口联合诊断实现与验收，起点 `ecb0ce3`；智能体或平台｜Codex Desktop（备选 DeepSeek `deepseek-v4-pro` Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜可写实现、`high`；选择理由｜多窗口/多波段联合契约需在已完成绑定基础上实现；交付与验收｜联合恢复/秩亏/失配/非独立声明测试与定向回归通过，门禁不变。

## 2026-12-21 V0.12-B/C/D 与 V0.13-A/B 里程碑启动

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。同步本地 `main` 到 `origin/main @ dd68c31`（PR #44 合并提交），新建任务分支 `codex/v012bcd-v013ab-cr-platform`；登记五个里程碑与验收范围，未修改科学代码。
2. **能力**。规划在既有耦合 CR 平台上连续交付：科学契约/运行身份与工程可靠性（V0.12-B）、多窗口/多波段联合诊断（V0.12-C）、解析/守恒/重复恢复/性能验证（V0.12-D）、统一科研工作台整合（V0.13-A）、实验数据研究准备适配（V0.13-B）。
3. **命令与结果**。基线定向 `pytest` 41 passed；`git status` 干净；无未合并 PR。
4. **科学影响**。本轮不新增物理公式、默认假设或权威求解器替换；ADR-0030 求解器扩展仍待审批；全部验证限定 synthetic E2/E3，真实实验 E4–E6 不宣称。
5. **已知问题与未运行项**。五个里程碑尚未实现；真实数据授权与 EXP-AR 标定仍阻塞；未授权远端写入/合并/发布。
6. **接续计划**。从 V0.12-B 契约加固开始，逐阶段提交与验收。接手建议：任务与起始提交｜五个连续里程碑实现与固定提交独立审查，起点本分支；智能体或平台｜Codex Desktop（备选 DeepSeek `deepseek-v4-pro` Thinking 或 Antigravity，账号可用性待核实）；具体模型名或模型 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜可写实现与独立只读审查分离、`high`；选择理由｜跨契约/诊断/性能/工作台/实验五层需分段验证；交付与验收｜每阶段定向测试/回归/静态检查/守卫/教材检查通过，Critical/Required 闭环，冻结身份与层 D 等门禁不变。

## 2026-12-21 PR #44 收尾修复：秩亏拒诊归档与瞬态曝光参数语义

1. **改动**。QoderCN Desktop，宿主未暴露实际模型 ID 与推理档。在 PR #44 分支从 `2b05d7b` 修复：`coupled_cr_inversion.py` 将非有限浮点序列化为 JSON 字符串 `"inf"`/`"-inf"`/`"nan"`，清单新增 `condition_number_finite`，验证器回读并校验 `rejection_reasons`、`is_data_locally_full_rank`、`data_effective_rank`、条件数有限性，允许秩亏拒诊报告归档；`coupled_cr_experiment.py` 对瞬态模式传入 `instrument_exposure_s` 明确抛出 `ValueError`（曝光仍由 `CoupledCRExposureWindow` 定义）。新增两项测试覆盖秩亏拒诊归档往返与瞬态曝光拒绝/窗口计数响应；同步 V0.11-D/V0.12-A 文档。
2. **能力**。拒诊结果不再因无穷条件数丢失归档证据，验证器可回读拒诊原因与秩亏/条件数证据；瞬态曝光参数不再静默无效，扫描可记录明确失败原因，稳态曝光扫描保持可用。
3. **命令与结果**。`pytest tests/test_v011d_virtual_experiments_sensitivity.py tests/test_v012a_coupled_cr_inversion.py -q` → 10 passed；B/C/D/A 定向 20 passed；Ruff 通过；mypy 495 文件通过；19 项架构守卫 failed: 0；导入边界 modules=495 package_edges=127；教材检查 PASSED；`contract_v2.py` blob `7a450905…` 不变。PR #44 推送到远端后此前 `2b05d7b` 的常规 CI run `50696895743` 已通过（quality 3.12/3.13、frontend；full skipped）；本轮修复提交 `0d60dd9` 及任务记录更新推送后需重跑常规 CI 并触发未过滤全量 CI，随后对最终 SHA 运行独立只读复审。
4. **科学影响**。无新物理公式、默认假设或容差变化；仅修复归档序列化与参数适用范围语义；全部 synthetic E2/E3，层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED` 不变。
5. **已知问题与未运行项**。未过滤全量 CI 尚未在当前修复 SHA 运行；GitHub CI 3.12/3.13 结果待本轮推送后确认；独立只读复审待最终 SHA；上一轮 4 条非阻塞建议未处理；Windows 本地旧 M1 HTTP/并发测试偶发抖动单独记录；真实实验 E4–E6 未执行。
6. **接续计划**。等待本轮常规与全量 CI 完成并对固定 SHA 做独立只读复审；验收条件为两项复现关闭、无未闭环 Critical/Required；之后由负责人决定 PR #44 合并。接手建议：任务与起始提交｜最终修复 SHA（PR #44 最新 HEAD）的 CI/复审收尾；智能体或平台｜Codex Desktop（备选 DeepSeek `deepseek-v4-pro` Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜宿主未暴露，由接手者核实；工作模式与推理档｜独立只读审查、`high`；选择理由｜需与实现会话分离核验两项修复；交付与验收｜固定 SHA 无未闭环 Critical/Required、常规与全量 CI 结果明确、层 D 等门禁不变。

## 2026-12-23 Paper 1 独立审查 C1/R1–R11 修复与重算

1. **改动**：修改 `scripts/paper01_common.py`（真实 provenance 断言、`audited_forward` 每次调用键集合与真值审计、R04 字段与评价点来源、CSV dict/list JSON 序列化）、`run_atm03r_audit.py`（v0.2.1、显式噪声映射 CSV、逐行准中性假设、真实完整性校验与临时微型负例、sample_index 哈希）、重写 `run_atm04_robust_inversion.py`（逐起点独立预算、共享 bundle 对照、正交分类、1% 含噪、协议盲测新保留、128 像素点测）、重写 `run_atm06_instrument_limits.py`（泊松+暗+读出方差 Fisher、饱和像素掩码、目标 SNR 曝光解析求解、暗受限全饱和优雅返回、完整 5×5×6 网格与 20 个像素级非线性反演）、重写 `run_atm07_mismatch_uncertainty.py`（6 个 E 单因素速率、复合对照、纯函数 MCSE/联合/条件虚假可靠率汇总、无噪对照）、`build_paper01_figures.py`（参数化上游 run ID、Times New Roman 数学字体、精确 150 mm 版式与 15 图内容修复）、`build_paper01_evidence_index.py`（参数化 run ID、实测 git commit/blob/脚本哈希、配置快照与失败/被替代清单、非固定重放命令），新增 `scripts/replay_paper01_evidence.py`，扩展 `tests/test_paper01_milestones.py` 至 9 项，重写研究报告 `docs/PAPER01_ATM03R_ATM07_RESEARCH_REPORT.zh.md`。未改 `src/`、`backend/`、冻结契约或科学门禁。
2. **能力**：能检出并拒绝 NPZ 值篡改、sample_index 篡改、错轴、错配置引用、错 ID 位置顺序与缺文件；真实拟合 predictor 层拦截泄漏 provenance 与多余参数键；能区分收敛、精度通过、局部满秩、边界、低信号、残差拒诊/警示与门禁接受；能计算带读出与暗噪声物理方差、满阱剔除的真实 CRLB 及目标峰值 SNR 所需曝光；能量化单因素与复合速率失配下有符号偏差、RMSE、覆盖率、联合/条件虚假可靠率及各自 MCSE，并提供全新 run ID 一键重放编排。
3. **命令与结果**：实际运行 ATM-03R（`f1e2d3c4b5a6`）、ATM-04（`b7c8d9e0f1a2`，约 350 s 量级）、ATM-06（`a6b7c8d9e0f1`，620.6 s，4 workers）、ATM-07（`f2e3d4c5b6a7`，181.5 s，3 workers，1000 次带噪拟合）；图稿生成 run `f8e9f0a1b2c3`（15 图 PDF 宽均 150.0 mm）。`ruff check` 全部修改/新增脚本通过；`mypy src backend` 506 文件无问题；`pytest tests/test_p1_*.py tests/test_paper01_milestones.py -q` **48 passed, 0 failed, 0 skipped**（另 `arspectwin.verify` 内 43 项后端测试 passed）；19 项架构守卫 `failed: 0`（生成的 `docs/reports/architecture-*` 已恢复）；`python -m arspectwin.verify` 全栈 PASSED（含前端 oxlint 与 vite build）；`verify_textbook.py` PASSED 且报告自建 GFM 公式空格/竖线检查 0 问题。
4. **科学影响**：确认收敛改善（逐起点历史盲测 18→25/26）不等于参数精度或残差可靠性改善；名义模型在 5% 噪声下 gate 接受 95% 但 Te≤10%/ne≤25% 精度通过仅 29%、联合虚假可靠率 68%（条件 71.6%）；单独激发倍率×3 造成平均 ne 偏差 +223.6%±25.8% 仍 99% 被门禁接受；无噪确定性偏差与带噪均值可反号（复合 rate_high -12.27% vs +29.13%±12.69%），源于观测依赖权重与非线性长尾；短曝光读出噪声与窄波段暗噪声/满阱饱和是仪器信息的主要非理想瓶颈。全部仍为 E3 合成证据。
5. **已知问题与未运行项**：ATM-04 同模型名义核心逐起点收敛 7/8（87.5%，低于 90% 期望）；全部 26 例 128 像素多策略重算未完成（仅做 2 例固定起点 160 预算点测，`full_pixel_recompute_completed=false`）；ATM-06 像素级真实非线性反演仅覆盖 20 个点（12 个 Te-ne 网格点 + 8 仪器点，固定初值与 60 预算），其余格未插值；ATM-05 仍为既有 17×17 粗网格 run（局部区域仅 1 网格点）；未跑 GitHub 远端 CI（本轮未推送），未做真实 E4–E6 验证（无批准数据），完整 `replay_paper01_evidence.py` 全链未从头串跑（各子步骤已分别独立实跑验证）。
6. **接续计划**：先本地提交修复（`<type>: <中文摘要>`，核对仅含 9 个脚本/测试、研究报告与三份任务记录，不提交 `outputs/` 或 `docs/reports`），随后运行 `build_paper01_evidence_index.py` 以预分配全新 run-id `b2c3d4e5f6a7` 生成绑定提交 SHA 的 `evidence_manifest.json` 并校验所有文件哈希匹配；对固定提交启动全新只读独立审查确认无未闭环 Critical/Required。未经负责人再次授权不 push、不合并 PR #54。接手建议：任务与起始提交｜本轮修复固定提交（分支 `codex/p1-identifiability-baseline`，由 `git log -1` 读取精确 SHA；父提交 `7ac7780`）｜智能体或平台｜Codex Desktop（或 Antigravity 独立会话）｜具体模型名或 ID｜由接手平台实际核实可用的推理模型 ID（账号可用性本轮未核实）｜工作模式与推理档｜独立只读审查模式，`high` 推理档；禁止写文件｜选择理由｜与本轮实现会话隔离，避免自查偏差｜交付与验收｜针对固定提交核对 C1/R1–R11 修复代码、新 run 产物数值与 manifest 哈希一致性、抽查 15 幅 PNG 成品与重放命令非覆盖性，输出按 Critical/Required/Suggestion 分级的报告，不做远端写入。
7. **二次独立复审补充（对应新增 2026-12-23 收尾段）**：二次独立审查对 `68cafc5` 判“轻量修正后可转 Merge-ready”，指出 3 项 Required（报告 6 个精度通过率转录错、accuracy 显式条件、图 2 色标裁切）及若干 Suggestion。已修正报告（精度列由 CSV 直接生成）、代码显式 converged/满秩并重跑 ATM-07 得 CSV 完全一致的 `f2e3d4c5b6a7`，重跑 ATM-03R/05 消除路径反斜杠（`f1e2d3c4b5a6`、`a1b2c3d4e5f6`，CSV 确定性一致），增加 `_save` 保存前视图内文字包围盒画布检查（10 项测试通过）并重新目视检查生成 `f8e9f0a1b2c3`；重放失败分支补 failure.json 与图稿失败中止。权威证据索引改由二次本地提交后生成 run `b2c3d4e5f6a7`。

## 2026-12-23 Paper 1 检查点补算（ATM-04 全像素、ATM-05 加密网格、ATM-06 像素多起点）

1. **改动**：在分支 `codex/p1-checkpoint-closure`（基于 `main@cb6ea3b`）修改 `scripts/run_atm04_robust_inversion.py`（新增历史 NPZ 真实 128 像素全 26 盲测多起点、并行 workers、候选 CSV 与 summary 字段）、`scripts/run_atm05_identifiability.py`（新增 81×81 局部加密网格与 `objective_surface_refined.npz/csv`、区域统计）、`scripts/run_atm06_instrument_limits.py`（像素反演改 4 起点×100 独立预算与 80 候选）、`scripts/replay_paper01_evidence.py`、`scripts/build_paper01_evidence_index.py`、`tests/test_paper01_milestones.py` 与报告/任务文档；未改 `src/`/`backend/`/冻结契约/科学门禁。
2. **能力**：支持真实历史 128 像素采样观测的逐起点独立预算反演与按观测 χ² 候选管理；支持密集局部目标网格区域统计；像素级反演支持多起点预算与候选追溯，结果如实保留阻塞与不可靠案例。
3. **命令与结果**：实际运行 ATM-05 `--run-id a5b6c7d8e9f0 --workers 2 --refined-points 81`（27.8 s，1σ 点 1→16/比 8.43→2.11，95% 点 1→38/比 2.19→1.31，0 边界截断）；ATM-06 `--run-id a6c1d2e3f4b5 --workers 7`（2246.7 s，20 点×4 起点×100 预算，收敛 14/20、可靠接受 8、精度 7，80 候选）；ATM-04 `--run-id a4b5c6d7e8f9 --pixel-cases 26 --pixel-workers 6`（1932.8 s，26 例完成、收敛 17、精度 4、可靠接受 7，78 候选，`full_pixel_recompute_completed: true`）；按新 run IDs 重生成图稿 `f9a0b1c2d3e4`（15 PNG 与 `f8e9f0a1b2c3` 逐字节一致）。门禁：Ruff 通过，pytest 51 passed（含新增 3 项检查点单测），mypy src backend 506 文件通过，19 项架构守卫 failed: 0（报告已恢复），教材/自建 GFM 检查通过。
4. **科学影响**：原三项检查点得到实际计算补全——ATM-04 128 像素真实采样下收敛 17/26、同模型核心 5/8（62.5%，仍低于 90% 目标）、精度仅 4/26、可靠接受 7/26（接受中仍有多例偏差超容差；EEDF 0/9 可靠接受）；ATM-06 多起点将收敛由 3/20 提至 14/20、可靠接受 1→8、精度 2→7，但 8 例可靠接受中 4 例参数超容差且 6 例仍阻塞被拒；ATM-05 局部加密后 95% 面积比 2.19→1.31，证明窄置信谷可被多格统计但离散仍有高估。全部仍为合成 E3 证据。
5. **已知问题与未运行项**：ATM-04 像素级核心收敛 5/8（62.5%）未达 90% 目标，历史 seed102 像素实现未纳入补算，且像素反演仅用标称拟合模型（与代理一致）；ATM-06 像素级实际反演仍仅 20 个点（12 Te-ne + 8 仪器），更高预算/更广网格未跑；完整 `replay_paper01_evidence.py` 未从头一次性串跑（各子步分别实跑并验证新产物哈希一致）；未推送分支、未创建/更新 PR（PR #54 已合并至 main@ecf1507，后续 main 文档提交 cb6ea3b）。
6. **接续计划**：本地提交检查点修改后以预分配 run-id `b4c5d6e7f8a9` 生成绑定提交 SHA 的证据索引并核验全部文件/代码哈希；由全新只读独立审查会话复核固定提交（重点核对 ATM-04 新像素结果、ATM-06 多起点选优无真值读取、报告数值与 CSV 一致、图稿哈希一致及未改生产代码）；随后由负责人决定是否推送分支/创建新 PR 或继续 Paper 1 手稿写作。接手建议：任务与起始提交｜分支 `codex/p1-checkpoint-closure` 最新本地检查点提交（父 `cb6ea3b`，`git log -1` 读取精确 SHA）｜智能体或平台｜Codex Desktop 或 Antigravity 全新会话｜具体模型名或 ID｜由接手平台核实可用推理模型 ID（账号可用性未核验）｜工作模式与推理档｜独立只读审查，`high` 推理档，禁止写文件｜选择理由｜与实现会话隔离核对数值、选优逻辑与边界声明｜交付与验收｜按 Critical/Required/Suggestion 输出审查报告，给出已运行检查与未运行项，不做远端写入。


## 2026-12-24 AKD-01—AKD-07 原子动力学数据闭环专项

1. **改动**：新增 `scripts/akd_common.py`、`scripts/run_akd01_03_audit.py`、`scripts/run_akd04_07_validation.py`、`scripts/run_akd04_fac_summary.py`、`scripts/fac_inputs/*.sf`、`tests/test_akd01_07_atomic_data_closure.py`、`docs/AKD_01_07_ATOMIC_DATA_CLOSURE_REPORT.zh.md`、`docs/AKD_03_AUTHOR_REQUEST_DRAFTS.zh.md`；未修改生产核心/门禁/冻结契约。
2. **能力**：完成 252 行逐过程缺口矩阵与 26 行态映射/54 公开通道核验/10 类来源目录/7 冲突；生成新数据驱动 Ar I 15 态外部研究数据集与 waiting 准入草稿；复用现有核心求解/矩阵验证 M2 数值等价与基线对照；运行 EEDF/瞬态/压力温度/条件数/合成仪器反演；在独立 WSL2 环境编译运行 FAC 1.1.5 完成 Ar II 初始结构与碰撞表并做配置/NIST/非负性检查；生成作者申请草稿。
3. **命令与结果**：`scripts.run_akd01_03_audit`（run `f6a7b8c9d0e1`，0.24 s）：252 gap rows、26 states、25 coverage、7 conflicts、10 sources；`scripts.run_akd04_fac_summary`：FAC 59/116 levels、唯一态匹配 39（重复键 22）能差中位 0.0764/最大 0.7475 eV、NIST 唯一目标 3/20@0.05 eV、6/20@0.2 eV（6 重复目标）、CE/CI 用户网格非负；`scripts.run_akd04_07_validation`（run `b8c9d0e1f2a3`，1.7 s）：新数据集 SHA `d9a76b...`、M2 等价 pop max 4.80e-15/line 4.69e-15、基线线比中位 0.116–1.905、同 29 线条件数 119.7 vs 628.2、EEDF 线比中位 0.00262、瞬态 1 ms 差 9.16e-13、合成反演 Te 6.6%/ne 43.3%；全部指定产物已形成并写出后校验。测试 4 passed；Ruff/mypy/19守卫/verify/教材通过。
4. **科学影响**：现有合法 54 对公开 Ar I 数据可作为研究级 EEDF/Maxwellian 候选并已形成新的数据驱动 Ar I 15 态中性 CR 模型；模型绝对线强与电荷分布仍强烈依赖速率来源/拓扑，Ar II/Ar III 与实验验证仍缺；FAC 初始输出仅未验证理论候选；不得以合成/理论结果冒充实验，不解除任何生产/层 D/EXP 阻塞。全部 E2/E3。
5. **已知问题与未运行项**：Ar II 已验证态分辨激发/电离/复合与 Ar III 边界缺失；FAC pfac 速率积分/详细平衡/唯一态映射未完成；合成反演 ne 误差 43.3% 未达标；无合法实验 OES E4–E6；受限原始数据仅本地；未推送/未创建 PR。
6. **接续计划**：先对固定提交做独立只读审查；继续通过 OPEN-ADAS（等待已有申请、不重复）、IAEA/NIFS 定向检索及 McElroy 2024/Tayal & Henry 1996/Chung 2021 作者申请获取 Ar II 数据；扩展 FAC/pfac 验证与 Ar III 边界；负责人批准后再考虑生产准入/推送。接手建议：任务与起始提交｜分支 `codex/akd01-akd07-atomic-data-closure` 最新提交｜智能体或平台｜独立只读审查/后续研究实施（平台核实模型 ID）｜工作模式与推理档｜独立只读或可写、`high`｜选择理由｜先核对数值/许可/证据边界再扩展数据｜交付与验收｜实际计算、测试、报告与审查，未授权不推送/不合并。

## 2026-12-24 AKD 补充：FAC pfac 速率与 Ar II 波长复核

1. **改动**：新增 `scripts/run_akd06_ar_ii_wavelength_audit.py`、`scripts/fac_inputs/akd04_pfac_rates.py`、`akd04_pfac_large.py`、`akd04_pfac_cross.py`；更新 `scripts/run_akd04_fac_summary.py` 解析 pfac 有效碰撞强度/速率表与配置收敛，更新验证打包和任务记录；未改生产核心/门禁/冻结契约。
2. **能力**：在独立 WSL 环境用 FAC pfac 完成 Ar II 小/大配置结构+CE+CI+MaxwellRate 有效碰撞强度/速率；核对 NIST Ar II 真空→标准空气转换，解析 Ar II 可见线偏移。
3. **命令与结果**：`scripts.run_akd06_ar_ii_wavelength_audit`（run `53a5772210c1`）3/3 可见线匹配 NIST 空气 ≤0.0006 nm；`scripts.run_akd04_fac_summary`：pfac 激发 114×8、电离 10×8 有限非负；按唯一 config+2J+tail 态键匹配 74 跃迁/592 点（40 跳过），FAC rate 列相对差中位 24.21%/最大约 1303%，cs 积分列中位 19.39%/最大约 1556.5%；`scripts.run_akd01_03_audit --run-id f6a7b8c9d0e1` 与 `scripts.run_akd04_07_validation --run-id b8c9d0e1f2a3 --audit-dir outputs/akd01-akd07/runs/akd0103-f6a7b8c9d0e1` 更新验收包（含 pfac/波长审计副本与 artifact_verification.json）。
4. **科学影响**：Ar II 可见线偏移已解释为空气/真空标注约定而非能级移位；FAC pfac 表可计算但配置未收敛、cs 列非 Υ 且速率单位/详细平衡待核验，不能进入生产/权威库；仍缺 Ar II/Ar III 权威动力学数据与实验验证（E2/E3）。
5. **已知问题与未运行项**：pfac rate 列最大差异约 1303%、cs 积分约 1556.5%（按唯一 config+2J+tail 态键匹配 74 跃迁/592 点）；速率列单位未确认；独立能量网格积分收敛、详细平衡、完整唯一态映射、Ar I/Ar III FAC 未完成；无合法实验数据；未推送/未创建 PR。
6. **接续计划**：先做固定提交独立只读审查；继续合法获取 Ar II 公共/作者数据并对 FAC 配置空间/积分收敛做进一步计算；负责人决定推送与后续准入。接手建议：任务与起始提交｜分支 `codex/akd01-akd07-atomic-data-closure` 最新提交｜智能体或平台｜独立审查/后续研究实施｜模型 ID 平台核实｜工作模式与推理档｜只读或可写、`high`｜选择理由｜先核验数值单位/许可再扩展｜交付与验收｜实际计算、测试、报告与审查。

## 2026-12-24 AKD 独立审查 R1–R6 与复审残项修复

1. **改动**：修复 `scripts/run_akd01_03_audit.py`（Ar II/地面电离分类、capability 前缀、合成 Ar II 标注、process coverage 阻塞计数）、`scripts/run_akd04_07_validation.py`（同 29 线条件数、schema-only 准入草稿与 raw_file_hashes、逐文件/聚合哈希、artifact 写出后校验、manifest 脚本/命令）、`scripts/run_akd04_fac_summary.py`（FAC 列语义、唯一 config+2J+tail 态匹配、NIST J/宇称/唯一目标、限制同步）、报告/TASKS/plan/todo。
2. **能力**：审查要求改为同集合条件数可复现、数据结构与许可状态诚实标注、FAC 匹配不再以索引/非唯一 heuristic 冒充物理态、产物哈希可校验且清单/文档一致。
3. **命令与结果**：`scripts.run_akd04_fac_summary`：唯一态匹配 39（重复键 22）能差中位 0.0764/最大 0.7475 eV，NIST 唯一目标 3/20@0.05 eV、6/20@0.2 eV（6 重复目标不计），pfac 74 跃迁/592 点唯一匹配（40 跳过），rate 列中位 24.21%/最大 1303%，cs 中位 19.39%/最大 1556.5%；`scripts.run_akd01_03_audit --run-id f6a7b8c9d0e1`：252 gap/25 coverage/全部块能力修正；`scripts.run_akd04_07_validation --run-id b8c9d0e1f2a3 --audit-dir outputs/akd01-akd07/runs/akd0103-f6a7b8c9d0e1`：条件数 119.7 vs 628.2（同 29 线）、dataset SHA `d9a76b...`、artifact_verification 23 文件哈希一致、required_artifacts_missing=[]。测试 4 passed；Ruff/教材检查通过。
4. **科学影响**：Ar II 可见线约定已确认是标准空气/真空标签问题；FAC 初始 Ar II 能力仍仅未验证理论候选（配置未收敛、cs 非 Υ、速率单位/详细平衡/独立能量积分未完成）；数据驱动 Ar I 15 态候选的 M2 等价与基线差异结论保持不变。
5. **已知问题与未运行项**：Ar II/Ar III 经验证动力学数据、E4–E6、FAC 速率单位/详细平衡/唯一态映射仍缺；测试覆盖仍有限（缺受限 LXCat 文件时核心数据集测试 skip）；未合并。
6. **接续计划**：提交修复并推送 PR #58 更新；按需再审查；继续合法获取 Ar II 数据与 FAC 收敛/详细平衡。接手建议：任务与起始提交｜PR #58 最新提交｜智能体或平台｜独立只读复审/后续研究实施｜模型 ID 平台核实｜工作模式与推理档｜只读或可写、`high`｜选择理由｜继续闭环审查与数据阻塞｜交付与验收｜修复可验证、边界不变。

## 2026-12-24 AKD-08 关键数据整理（Ar III NIST 结构/诊断线）

1. **改动**：新增 `scripts/run_akd08_key_data_curation.py`、`data/manifests/ar_iii_nist_asd_5.12_full_vacuum_20261224.yaml`、`docs/AKD_KEY_DATA_INDEX.json`；更新测试与 AKD 报告；未改生产核心/门禁/冻结契约，原始 NIST 导出仅本地。
2. **能力**：补充 Ar III 边界结构的 NIST 真空能级/谱线（300–950 nm 105 行、62 态）、Ar I 29 条关键线、Ar II NIST 120 条候选线及 18 项关键缺口优先级，统一给出真空/标准空气坐标、来源哈希与审查状态。
3. **命令与结果**：`scripts.run_akd08_key_data_curation --run-id b19323524c08`（0.14 s）：Ar III raw 509 行、105 线（36 带 A）、62 态；Ar I 29 线；Ar II 120 线；gap priorities 18；全部输出到 `outputs/akd01-akd07/runs/akd08-d6e7f8a9b0c1/` 与 `docs/AKD_KEY_DATA_INDEX.json`；测试 6 passed；Ruff/教材检查通过。
4. **科学影响**：Ar III 边界新增并列的本地 NIST 结构/谱线候选数据（未改写 state_mapping 占位符），但动力学仍缺失；关键线坐标/来源/审查状态显式可追溯，便于后续合法获取作者/数据库数据；不将结构数据冒充动力学或实验。
5. **已知问题与未运行项**：严格 NIST 快照解析因 Ar III 重复跃迁 ID 失败（仅人工行解析整理）；Ar III 碰撞/复合数据仍缺；无合法实验 OES E4–E6；未合并 PR。
6. **接续计划**：继续获取 Ar II/Ar III 授权动力学数据；后续可清理 NIST Ar III 重复 ID 映射并提交人工审查；按 PR #58 负责人决定合并/发布。接手建议：任务与起始提交｜PR #58 最新提交｜智能体或平台｜后续研究实施/独立审查｜模型 ID 平台核实｜工作模式与推理档｜可写/只读、`high`｜选择理由｜先补动力学数据再扩展生产模型｜交付与验收｜实际数据、测试、报告、审查。

## 2026-12-24 AKD-09 OPEN-ADAS 个人科研本地下载登记（本地提交）

1. **改动**：按负责人明确授权“执行，先下载，按个人科研条款使用”，本地下载 5 个 OPEN-ADAS 候选文件至已忽略目录 `data/raw/open_adas/`（`cllike_dcg07_ar1.dat`、`ssh42_cs_ic_ar1.dat`、`szd97_ar_ar1.dat`、`scd89_ar.dat`、`acd89_ar.dat`，合计 19,295,498 B）；新增 `scripts/run_akd09_open_adas_record.py`、`data/manifests/open_adas_personal_research_20261224.yaml`、`docs/AKD_OPEN_ADAS_PERSONAL_USE_RECORD.json`，更新报告、测试与任务记录；原始文件不入库，未改生产物理/求解器/门禁/冻结契约。
2. **能力**：为 OPEN-ADAS ADF04/ADF07/ADF11 候选文件记录来源 URL、字节数、SHA-256、授权范围、解析状态与限制，提供本地个人科研使用边界下的可追溯登记；ADF07 可由现有 `parse_adf07` 解析出 3 条 Ar II→Ar III 初始电荷态反应，ADF04 高级/母项表头与 ADF11 resolved/metastable 格式保留待人工审查适配。
3. **命令与结果**：`python -m scripts.run_akd09_open_adas_record` 校验 5 个本地文件并生成清单/记录（`file_count=5`、`total_bytes=19295498`，清单 SHA-256 与记录一致）；`pytest tests/test_akd01_07_atomic_data_closure.py -q` → 7 passed；Ruff 通过；`docs/textbook/verify_textbook.py` 通过；独立只读审查固定提交 `8c488d3`：Critical 0 项、数据/哈希/计数/解析声明/边界一致，Required 1 项（本条目六项结构与接手建议）已补齐。
4. **科学影响**：仅属 E1/E2 本地数据获取与格式/来源审计，无新增物理公式、无生产准入、无 E4–E6 验证；ADF04 项分辨数据不可拆为逐 J 速率，ADF11 SCD/ACD 仅可作为独立有效系数交叉核对，不得分解为逐态速率或与基元过程重复计数；ADF07 仅用于 Ar II→Ar III 通道，不得误用于 Ar I→Ar II。
5. **已知问题与未运行项**：ADF04 高级/母项表头与 ADF11 resolved/metastable 格式解析器暂不支持；ADF04 `ssh42` 与 NIST Ar II 态/J 映射未唯一；ADF07 3 条反应的科学审查、端点与单位核对待办；OPEN-ADAS 书面许可申请回执未归档、未获得再分发/商用许可；原始文件仅本地、未上传、不再分发；未合并 PR #58。
6. **接续计划**：先按顺序完成固定提交复审闭环；随后只读解析 OPEN-ADAS 文件头/网格/格式，补研究级、非生产准入的本地适配与态映射审计；核对 ADF07 3 条 Ar II→Ar III 反应的通道、阈值与单位；继续等待外部许可回执与作者数据。接手建议：任务与起始提交｜AKD-09 收口提交及 PR #58 固定提交｜智能体或平台｜后续研究实施/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/只读审查、`high`｜选择理由｜需同时处理高级原子数据格式、态映射与许可/非生产边界｜交付与验收｜可复核本地适配与 ADF07 审计、测试通过、报告/任务同步、无 Critical/Required 审查项、生产零改动。

## 2026-12-24 AKD-10/11 OPEN-ADAS 研究级格式适配与 ADF07 核对

1. **改动**：新增研究级适配器 `scripts/akd_open_adas_research.py`、审计脚本 `scripts/run_akd10_open_adas_format_audit.py` 与 `scripts/run_akd11_adf07_reaction_audit.py`，扩展 `tests/test_akd01_07_atomic_data_closure.py`，更新 AKD 报告与任务记录；补齐 8c488d3 独立审查 Required 项（六项 todo/接手建议、测试模块说明、本地文件条件哈希、旧许可日期化交叉引用）；未改生产物理/求解器/门禁/冻结契约，原始文件不入库。
2. **能力**：可研究级只读解析 ADF04 高级表头/项分辨与精细结构能级/跃迁、ADF11 IPRT/IGRD 有效系数网格，并输出 NIST Ar II 映射候选统计；可核对 ADF07 3 条 Ar II→Ar III 反应的通道、阈值、温度网格、速率范围与注释身份，不做生产准入或端点映射。
3. **命令与结果**：`python -m scripts.run_akd10_open_adas_format_audit --run-id cea3225b6552` → cllike 40 项/780 跃迁/8 温度点/NIST 40/40 项组（中位 0.0086 eV，最大 0.0887 eV）；ssh42 531 态/140715 跃迁/14 温度点，394 唯一身份键/137 重复行，108 双侧唯一候选，2/531@0.05 eV、16/531@0.2 eV；SCD/ACD 18 块×48×26，值有限；`python -m scripts.run_akd11_adf07_reaction_audit --run-id 716d5532dd16` → 3 条 Ar II→Ar III，24 点 0.6–4000 eV，阈值 27.6368/11.2719/9.9439 eV；`pytest tests/test_akd01_07_atomic_data_closure.py -q` → 9 passed；Ruff、教材检查通过。
4. **科学影响**：`cllike` 项组与 NIST 多重态一致性较好但不可拆 J；`ssh42` 缺少母项标签且混有 NIST 括号混合项，态映射未唯一，不能用于生产；ADF11 仅有效系数且未拆逐态；ADF07 通道确认为 Ar II→Ar III 且阈值与 NIST 3p4 3d 多重态能区自洽；全部 E1/E2，无 E4–E6，无生产改动。
5. **已知问题与未运行项**：`ssh42` 唯一态映射、NIST 236 个括号混合项解析、ADF11 单位/轴与亚稳态语义、ADF07 末态未分辨及模型端点映射仍需人工科学审查；无外部许可回执；未合并 PR #58。
6. **接续计划**：对当前提交做独立只读审查，再由负责人决定合并/发布；科研上继续人工审查 `ssh42` 母项/混合项映射、ADF11 有效系数独立对照与 ADF07 端点映射方案，保持研究隔离和生产零改动。接手建议：任务与起始提交｜AKD-10/11 收口提交及 PR #58 固定提交｜智能体或平台｜后续研究实施/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/只读审查、`high`｜选择理由｜需核对高级原子数据格式、NIST 态映射与有效系数非生产边界｜交付与验收｜可复核审计脚本、9 passed、报告/任务同步、无 Critical/Required 审查项、冻结契约不变。

## 2026-12-24 AKD-12 本地研究数据全量纳入与来源缺口收口

1. **改动**：新增 `scripts/run_akd12_local_data_intake_closure.py`，生成跟踪索引 `docs/AKD_LOCAL_DATA_INTAKE_INDEX.json`，扩展 `tests/test_akd01_07_atomic_data_closure.py`，更新 AKD 报告与任务记录；本地运行 `akd12-87a22437f3c0` 导出 8 个研究级规范化候选 CSV；原始受限/OPEN-ADAS 数值仅本地、不入库；未改生产物理/求解器/门禁/冻结契约。
2. **能力**：将本地已获授权或已登记的 13 类原子数据资产统一纳入研究级 intake 清单，逐资产记录授权声明、哈希、研究角色与生产准入状态；把 18 项缺口优先级重分类为“已有本地研究候选/剩余仅来源不足”，并保留不任意拆分 J、不拆有效系数、不补零的边界。
3. **命令与结果**：`python -m scripts.run_akd12_local_data_intake_closure` → run `akd12-87a22437f3c0`，13 类资产、8 个规范化候选导出、18 项缺口（6 项无研究数据来源阻塞、12 项 `source_insufficient`）；`pytest tests/test_akd01_07_atomic_data_closure.py -q` → 10 passed；Ruff、教材检查通过。
4. **科学影响**：NIST/LXCat/OPEN-ADAS/FAC/pfac 可用数据均已进入研究级候选层，剩余研究阻塞仅为来源不足；OPEN-ADAS ADF04/ADF07/ADF11 仍为研究候选（项分辨、未唯一映射、有效系数、未分辨末态），生产准入、许可再分发与 E4–E6 验证仍未放行。
5. **已知问题与未运行项**：ssh42 唯一态映射、ADF11 单位/轴与亚稳态语义、ADF07 末态分辨/端点映射、Ar II→Ar I 状态分辨复合、Ar I 电离/光致电离、Ar III 碰撞/复合来源仍缺；OPEN-ADAS 书面许可回执未归档；未合并 PR #58。
6. **接续计划**：对当前提交做独立只读审查并由负责人决定合并/发布；科研上优先补齐上述仍属来源不足的条目，同时保持授权声明与生产隔离。接手建议：任务与起始提交｜AKD-12 收口提交及 PR #58 固定提交｜智能体或平台｜后续研究实施/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/只读审查、`high`｜选择理由｜需核对授权声明、受限数据本地化边界与缺口重分类一致性｜交付与验收｜可复核 intake 索引/运行产物、10 passed、报告/任务同步、无 Critical/Required 审查项、冻结契约不变。

## 2026-12-24 AKD-13 网络检索补齐 Ar I 电离与 Ar III 激发

1. **改动**：新增 OPEN-ADAS 本地文件 `dere07_ar.dat`、`ca09_ar.dat`、`ssh42_cs_ic_ar2.dat`，更新 `scripts/run_akd09_open_adas_record.py`、清单/记录与 `scripts/run_akd12_local_data_intake_closure.py`，重跑 `akd12-4a5b6c7d8e9f` 并更新 `docs/AKD_LOCAL_DATA_INTAKE_INDEX.json`、报告、测试与任务记录；原始及派生受限数值仅本地、不入库，未改生产核心/门禁/冻结契约。
2. **能力**：研究级本地资产扩展至 16 类，新增 Ar I→Ar II 全阶段 ground-stage 电离交叉候选（`dere07` 与 `ca09`，各 18 条反应）和 Ar III 精细结构激发候选（`ssh42 ar2`，993 能级/492149 跃迁），并导出为本地规范化表；缺口矩阵 18 项中 8 项无研究数据来源阻塞、10 项仅来源不足。
3. **命令与结果**：`python -m scripts.run_akd09_open_adas_record` → 8 文件/84,837,358 bytes；`python -m scripts.run_akd12_local_data_intake_closure --run-id 4a5b6c7d8e9f` → 16 类资产、14 个规范化候选导出、18 项缺口（8 无来源阻塞/10 `source_insufficient`）；网络核对 OPEN-ADAS 氩目录 624 条，低电荷无 ADF08/09/38/39/48；`pytest tests/test_akd01_07_atomic_data_closure.py -q` → 11 passed；Ruff/教材检查通过。
4. **科学影响**：Ar I 基态电离和 Ar III 激发从“无来源”转为“已有本地研究候选（待人工审查/映射）”；`dere07`/`ca09` 是全阶段 ground-stage 表，不能代替 Ar I 激发态逐级电离；`ssh42 ar2` 为未验证理论候选，不能拆 J/未映射前不得生产准入；所有资产授权声明与 `production_admission=false` 保留。
5. **已知问题与未运行项**：剩余 10 项 `source_insufficient`：Ar II→Ar III 状态分辨末态、Ar II→Ar I DR/RR/TBR（仅有 ACD 有效对照）、Ar I 逐级电离、Ar III RR/DR/TBR、Ar I/Ar II 光致电离；OPEN-ADAS 书面许可回执未归档；未合并 PR #58。
6. **接续计划**：继续针对剩余来源不足项检索 NIST/TOPbase/VAMDC/IAEA/NIFS 及作者数据（重点是光致电离与低电荷复合）；对当前提交做独立只读审查，由负责人决定合并/发布。接手建议：任务与起始提交｜AKD-13 收口提交及 PR #58 固定提交｜智能体或平台｜后续研究实施/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/只读审查、`high`｜选择理由｜需核对新增 OPEN-ADAS 文件授权、规范化导出本地化边界与缺口重分类一致性｜交付与验收｜可复核 8 文件清单/16 类资产/8 项无阻塞、11 passed、报告/任务同步、无 Critical/Required 审查项、冻结契约不变。

## 2026-12-24 AKD-14 继续网络检索：NIFS 光吸收与低电荷复合边界

1. **改动**：新增 NIFS 光吸收原始表与清单 `data/manifests/nifs_photoabsorption_ar_20261224.yaml`，扩展 `scripts/run_akd12_local_data_intake_closure.py` 解析/导出 NIFS Table III，重跑 `akd12-5b6c7d8e9f01` 并更新 `docs/AKD_LOCAL_DATA_INTAKE_INDEX.json`、报告、测试与任务记录；原始/派生数据仅本地，未改生产核心/门禁/冻结契约。
2. **能力**：本地研究资产扩展至 17 类、15 个规范化候选导出；新增 Ar I 基态总光吸收截面（197 点，15.937–100000 eV）作为光致电离部分候选，并在授权清单中明确引用 NIFS-DATA-109、再分发/商用需审查。
3. **命令与结果**：下载 `nifs_photoabsorption_ar_20261224.txt`（13,607 bytes）；`python -m scripts.run_akd12_local_data_intake_closure --run-id 5b6c7d8e9f01` → 17 类资产/15 导出、18 项缺口（8 无来源阻塞/10 `source_insufficient`）；`pytest tests/test_akd01_07_atomic_data_closure.py -q` → 11 passed；Ruff/教材检查通过。
4. **科学影响**：Ar I 基态光吸收有本地研究数据候选，但 NIFS-DATA-109 是总光吸收（非部分电离通道/状态分辨），高能区含多电离贡献，不能替代部分/状态分辨光致电离；低电荷 Ar II→Ar I RR/DR/TBR 仍未补齐，Ar II/Ar III 光致电离仍无机器表。
5. **已知问题与未运行项**：NIFS AMDIS 脚本查询未返回记录；NIFS-DATA-109 再分发/商用许可未明确；Ar+ 光致电离（Covington 2009）与 Ar+–Ar4+ DR（Arnold et al.）仅为论文线索，需要作者数据/补充表；PR #58 未合并。
6. **接续计划**：人工复核 NIFS AMDIS 查询并定向检索/申请 TOPbase、VAMDC、IAEA/NIFS 及作者补充表；对当前提交做独立只读审查并由负责人决定合并/发布。接手建议：任务与起始提交｜AKD-14 收口提交及 PR #58 固定提交｜智能体或平台｜后续研究实施/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/只读审查、`high`｜选择理由｜需核对 NIFS 光吸收授权/部分候选边界与缺口重分类一致性｜交付与验收｜可复核 17 类资产/15 导出/11 passed、报告/任务同步、无 Critical/Required 审查项、冻结契约不变。

## 2026-12-24 AKD-15 补充检索与来源缺口整理

1. **改动**：仅更新报告（第 14/15 节补充检索结论与剩余来源清单）及任务记录；未新增本地数据文件或修改生产代码。
2. **能力**：明确剩余 10 项 `source_insufficient` 的检索边界与后续获取渠道：NIFS AMDIS-REC 需人工浏览器查询，低电荷光致电离/复合需作者数据申请或进一步数据库权限。
3. **命令与结果**：完成 NIFS AMDIS/ALADDIN、TOPbase/VAMDC/NORAD、IAEA/NIFS、Nahar/Pradhan/Trzhaskovskaya/Arnold/Covington 检索；未找到可直接下载机器表；保持 run `akd12-5b6c7d8e9f01` 结果（17 类资产/15 导出、8/10 缺口）；`pytest tests/test_akd01_07_atomic_data_closure.py -q` → 11 passed；Ruff/教材检查通过。
4. **科学影响**：不新增或编造数据；不改变 8 无来源阻塞/10 来源不足分类；Ar I 光吸收仅作为总光吸收部分候选；所有授权/生产边界不变。
5. **已知问题与未运行项**：NIFS AMDIS 查询接口脚本未成功返回记录；Covington/Arnold 数据需作者联系；低电荷状态分辨 RR/DR/TBR 与光致电离仍缺；PR #58 未合并。
6. **接续计划**：通过人工浏览器查询 NIFS AMDIS-REC/EXC/ION 并联系论文作者；对当前提交做独立只读审查并由负责人决定合并/发布。接手建议：任务与起始提交｜AKD-15 收口提交及 PR #58 固定提交｜智能体或平台｜后续研究实施/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/只读审查、`high`｜选择理由｜需核对检索结论、来源缺口清单与授权/生产边界｜交付与验收｜可复核报告/任务同步、11 passed、无 Critical/Required 审查项、冻结契约不变。
## 2026-12-23 Ar CR 标准数据全网检索审计与替换路线图

1. **改动**：在分支 `codex/ar-cr-standard-data-audit`（基于 `main@5ee3493`）新增 `docs/V010F2_AR_CR_STANDARD_DATA_AUDIT_20261223.zh.md`；修订 `docs/V010F1_LOW_CHARGE_RECOMBINATION_GAP.zh.md`（2026-12-23 增补）、`docs/V010F1_TARGET_NETWORK_MATRIX.zh.md`（DR 行与缺口总览）、`docs/V010F_AR_CR_SCIENCE_PLAN.zh.md`（配套链接）；更新 `TASKS.md`、`tasks/plan.md`、`tasks/todo.md`。未修改 `src/`、`backend/`、`scripts/`、数据清单、冻结契约或门禁，未下载受限数据。
2. **能力**：形成当前 23 态 CR 模型的逐项来源审计与外部数据源检索台账；可定位 Ar I 标准锚定、Ar II 合成结构与 NIST 实际能级/谱线偏差、152 条参数化过程覆盖缺口，并给出 P0–P4 替换顺序、许可边界与验收条件。
3. **命令与结果**：使用 `.venv` 实测对齐数据集（23 态、37 跃迁、152 过程：64 exc/64 deexc/10 ion/10 TBR/2 RR/2 DR；0/152 为已审查标准速率）；对照本地 NIST Ar II TSV 发现 `ArII:4s1=13.480 eV` 对应 NIST `3s3p6 2S1/2`，三条目标真空线 476.62/480.736/488.123 nm 与 A 值 6.4e7/7.8e7/8.23e7 s^-1 同模型合成值不一致；检索确认 Arnold 2015（DOI `10.1088/0953-4075/48/17/175005`）附录 A 两行 Ar+ DR 拟合系数与 `T^(-3/2) sum c_i exp(-E_i/T)` 公式（T 为 eV，T>1e-2 eV），仅 g1/g2 初态；OPEN-ADAS Ar1+ 无 ADF08/09/48，NIFS AMDIS 需注册，Chung 2021 数据需索取。`docs/textbook/verify_textbook.py` PASSED（23 core、0 broken links）；新文档 LF，任务记录保持 CRLF；未运行业务物理测试（无代码改动）。
4. **科学影响**：明确当前模拟结果仍以参数化假设为主，不能宣称已采用真实 Ar 动力学；Ar II 合成结构存在实质能级身份/波长/A 偏差，必须先做 P0 NIST 映射；Ar+ 基态双重态 DR 已有可追溯候选（Arnold 2015），但激发初态/逐末态分支、逐态 RR、目标域 TBR 仍缺；全部结论仍为 E3，层次 D 仍 BLOCKED，不改变既有 Paper 1 合成证据边界。
5. **已知问题与未运行项**：未获得 OPEN-ADAS 书面许可、2024 Ar II 作者原始数据、NIFS 注册账号或 Arnold 2015 ADF09 原表；2024 作者论文的完整题名/DOI 与请求回执未在仓库记录；未对 NIST Ar II 结构建立正式映射表或生成候选数据集；未实现 Ar I/Ar II 真实速率替换，未运行生产模型/测试；Arnold 2015 表格再利用与再分发条件未核实；本轮仅本地文档提交，未推送、未创建 PR。
6. **接续计划**：请负责人审阅审计报告并决定 P0（NIST Ar II 结构替换）及外部数据申请/回执补记；随后可按 P0 先产出 Ar II 唯一映射与影响评估，获批后再依次处理 P1（本地 LXCat Puech/NGFSRDW 审查）、P2（OPEN-ADAS/NIFS/2024 作者数据）、P3（Arnold DR 拟合与 ADF09 原表、RR/TBR）与 P4（Chung 2021/ADF11 交叉验证）；所有替换遵守来源摘要、许可、单位/阈值/详细平衡/映射复核与人工批准。接手建议：任务与起始提交｜分支 `codex/ar-cr-standard-data-audit` 本轮提交（父 `5ee3493`，`git log -1` 读取精确 SHA）｜智能体或平台｜Codex Desktop 或 Antigravity 全新会话｜具体模型名或 ID｜由接手平台核实可用推理模型 ID（账号可用性未核验）｜工作模式与推理档｜独立只读审查或数据接入实施，`high` 推理档｜选择理由｜涉及原子结构映射、许可与速率准入，需与审计会话分离；先审阅 P0 方案再写模型｜交付与验收｜固定提交审查意见无未闭环 Critical/Required，或按 P0 交付 NIST Ar II 映射表/影响评估（不改生产物理、不提交受限数据、保持 E3 与层 D BLOCKED）。

## 2026-12-23 P0：NIST Ar II 结构映射与影响评估

1. **改动**：新增 `scripts/audit_p0_ar_ii_nist_mapping.py`、`tests/test_p0_ar_ii_mapping.py`、`docs/P0_AR_II_NIST_MAPPING_IMPACT_REPORT.zh.md`；更新 `docs/V010F2_AR_CR_STANDARD_DATA_AUDIT_20261223.zh.md` 指针及 `TASKS.md`、`tasks/plan.md`、`tasks/todo.md`。未修改 `src/`、`backend/`、生产模型/速率/默认假设/门禁/冻结契约或数据清单；未导入受限数据；脚本仅在内存构建候选数据集，不写生产数据。
2. **能力**：脚本可在校验本地 NIST 清单/SHA 后按精确 `configuration+term+J` 唯一映射 8 个 Ar II 目标态（重复/错项即拒绝），核对三条设计线的真空/空气波长与 NIST A 值，汇总全部 NIST 辐射分支及 8 态内外份额，重建 20 条 Ar II 激发/退激发率并量化阈值/速率影响，并在内存构建 NIST 结构候选数据集比较参考稳态与谱线辐亮度。
3. **命令与结果**：`.venv/Scripts/python.exe -m scripts.audit_p0_ar_ii_nist_mapping --output-dir reports/p0-ar-ii-nist-mapping-20261223` 成功生成 10 个本地 JSON/CSV。实测：8/8 目标态唯一匹配；三条设计线为 476.61968 nm（→476.486443 nm 空气）`4p1→4s2` A=6.4e7、480.73635 nm（→480.602022）`4p2→4s1` A=7.8e7、488.12263 nm（→487.986343）`4p3→4s3` A=8.23e7；`4s1` 无 NIST 表列基态衰减，`4s2/4s3` 总 A=2.85e9/2.75e9 s⁻¹；`4p1/4p2/4p3` 外部支路份额 4.10%/42.58%/18.71%；`exc:II:g1->4s1` Te=2 eV 新/旧速率比 0.2056（1–4.5 eV 0.0423–0.4951）；反事实稳态 Ar II 分数 0.0698156→0.0698292，`4s1` 布居 2.55e8→1.46e13、`4p1` 2.08e2→7.75e6、`4s2/4s3` 降至约 3%，三条设计线辐亮度比 2.38e4/0.0395/0.0301；全部候选稳态残差 <7e-25、元素守恒误差 <2e-16。`ruff check` 新脚本/测试通过；`pytest tests/test_atm01_ar_coupled_theory.py tests/test_p0_ar_ii_mapping.py -q` 10 passed（1 个既有 Starlette 告警）；`docs/textbook/verify_textbook.py` PASSED；`git hash-object src/arspectwin/spectra/contract_v2.py` 仍为 `7a450905fba892d1a7f920458a69256384c46160`。
4. **科学影响**：确认旧合成 Ar II 结构不仅数值偏差大，`ArII:4s1` 等标签与 NIST 实际态不对应，旧三条可见线中两条配对错误、`4s1→g1` 衰减缺少 NIST 支撑；映射后的 NIST 结构使 Ar II 激发阈值、辐射寿命、内外分支和激发态布居产生显著变化。反事实表明若只替换结构而保留旧合成碰撞拓扑/公式并不纳入亚稳态损失与外部支路，会得到量级失真且不可作为预测；因此生产替换必须先修订 Ar II 辐射/碰撞拓扑、亚稳态损失与真实速率来源。全部仍为 E3，未作 E4–E6 声明，层 D 仍 `BLOCKED`。
5. **已知问题与未运行项**：本地 NIST 快照仍为 `machine_parsed_pending_human_review`，缺失 A 值的谱线不视为零；`4s1 (4P5/2)` 无表列基态衰减的具体亚稳态寿命/碰撞淬灭未取得独立来源；反事实候选只纳入 8 态内部 12 条 NIST 跃迁，未纳入 `4p→3d/其它4s` 外部级联，也未接入真实 Ar II 碰撞/复合速率；未做生产模型替换、未运行完整回归/全量测试、未修改手稿，未推送或创建 PR。
6. **接续计划**：请负责人审阅 `P0_AR_II_NIST_MAPPING_IMPACT_REPORT.zh.md` 并确认 8 态规范映射、三条可见线新配对、`4s1` 亚稳态损失策略及 `4p` 外部支路处理；确认后再开展新版 Ar II 辐射/碰撞拓扑与亚稳态/外部损失登记（P0 收尾），随后按 V010F2 路线推进真实 Ar II 速率接入（OPEN-ADAS/NIFS/2024 作者数据）与 P1 Ar I 数据。接手建议：任务与起始提交｜分支 `codex/ar-cr-standard-data-audit` 本轮 P0 提交（父 `524f100`，`git log -1` 读取精确 SHA）｜智能体或平台｜Codex Desktop 或 Antigravity 全新会话｜具体模型名或 ID｜由接手平台核实可用推理模型 ID（账号可用性未核验）｜工作模式与推理档｜独立只读审查或映射/拓扑实施，`high` 推理档｜选择理由｜涉及原子态身份、亚稳态损失与数据准入，需与实现会话分离并先获负责人确认｜交付与验收｜固定提交审查无未闭环 Critical/Required，或按确认后的 P0 收尾交付新版映射/拓扑与影响评估，保持 E3、不改未批准生产物理、不提交受限数据。

## 2026-12-23 P1：Ar I LXCat（Puech / NGFSRDW v0.2.0）审查与候选速率

1. **改动**：新增 `scripts/audit_p1_ar_i_lxcat_rates.py`、`tests/test_p1_ar_i_lxcat_rates.py`、`docs/P1_AR_I_LXCAT_REVIEW_REPORT.zh.md`；更新 `docs/P0_AR_II_NIST_MAPPING_IMPACT_REPORT.zh.md` 负责人确认记录、`docs/V010F2_AR_CR_STANDARD_DATA_AUDIT_20261223.zh.md` P1 指针及 `TASKS.md`、`tasks/plan.md`、`tasks/todo.md`。未修改 `src/`、`backend/`、生产模型/速率/默认假设/门禁/冻结契约或数据清单；未下载/导入新受限数据；脚本仅在内存构建候选数据集。
2. **能力**：脚本可核验 Puech/NGFSRDW v0.2.0 清单与原始 SHA，按完整 Paschen/组态/项/J/能量映射 14 条基态激发、34 条逐级与 6 条 4s 混合（拒绝非唯一/不匹配），记录 6 条逐级缺口、5 eV 重复行冲突与阈值差，复用现有 Maxwell 平均/详细平衡接口生成 54 对候选正逆速率，并比较旧合成速率、Puech 总电离与 23 态参考稳态/31 条 Ar I 线辐亮度影响；可显式区分 `zero_onset`/`clipped_table`/`keep_first`/`keep_last` 政策。
3. **命令与结果**：`.venv/Scripts/python.exe -m scripts.audit_p1_ar_i_lxcat_rates --output-dir reports/p1-ar-i-lxcat-rates-20261223` 成功生成 8 个本地 JSON/CSV。实测：Puech 42 过程（14 映射/26 未用/1 总电离，阈值差最大 0.001144 eV）；NGFSRDW 39 映射/34 支持/5 缺起始区间 + `1s3→2p9` 未导出；混合 6 对，`1s3→1s2` 5 eV 重复 6.340000e-20 vs 6.344250e-20 m²，keep_first/last 最大率差 2.51e-5；覆盖 54/60 对（对齐拓扑 108/108 过程）。Te=2 eV 候选/旧合成中位比：基态→4s 0.542（0.141–1.188）、基态→4p 0.180（0.102–0.395）、逐级 34.4（0.541–362.5）、混合 247.9（2.58–1126）；Puech 总电离 Te=2 eV 为旧合成基态分支和的 84.45 倍。反事实：Ar I/Ar II 分数 0.93018/0.06982→0.96200/0.03800，Ar I 4s1/4s3 降至约 0.51%/0.13%，31 线辐亮度候选/基线 0.0732–0.5599（中位 0.1548），zero/clipped 最大线差 12.75%；候选稳态残差 <2e-18、守恒误差 <2e-16。`ruff check` 新脚本/测试通过；`pytest tests/test_p1_ar_i_lxcat_rates.py tests/test_p0_ar_ii_mapping.py tests/test_atm01_ar_coupled_theory.py -q` 12 passed（1 个既有 Starlette 告警）；`docs/textbook/verify_textbook.py` PASSED；`git hash-object src/arspectwin/spectra/contract_v2.py` 仍为 `7a450905fba892d1a7f920458a69256384c46160`。
4. **科学影响**：确认当前对齐 23 态 Ar I 子网 54 对碰撞通道均可用本地 Puech/NGFSRDW 候选覆盖，旧合成参数化速率与公开截面平均存在显著差异（尤其逐级与 4s 混合中位低估数十至数百倍），直接把旧合成结果当作标准数据支持不成立；同时确认 6 条逐级缺口、4s/4p 电离、电子淬灭、Ar II 速率等仍未闭合，且 NGFSRDW 阈值政策在参考稳态可致最大 12.75% 线辐亮度差。全部为 E3 条件反事实，未作 E4–E6 声明，未改生产模型，层 D 仍 `BLOCKED`。
5. **已知问题与未运行项**：Puech/NGFSRDW 仍为未完成人工科学审查、非再分发/非商用来源，当前候选未获生产采用；Puech 总电离只有总量、无法分出 Ar II g1/g2；5 条 NGFSRDW 逐级缺阈值起始区间、1 条未导出；4s/4p 逐态电离/电子淬灭/4p 混合/BSR/IST-Lisbon/Biagi 未接入；反事实仅换 Ar I 108 过程而保留合成电离、TBR/RR/DR 与全部 Ar II，不能作为真实电荷平衡预测；未跑全量回归或生产模型替换，未修改手稿，未推送或创建 PR。
6. **接续计划**：请负责人审阅 P1 报告并决定候选速率采用范围、`zero_onset`/`clipped_table` 与 `keep_first` 政策及是否授权独立科学审查/进入生产（未批准前保持基线）；随后推进 P2：跟进 OPEN-ADAS 书面许可与原表、2024 Ar II 作者数据、NIFS 注册，并在获准/有预算前提下评估 BSR/IST-Lisbon/Biagi 交叉核对与 6 条逐级缺口补齐。接手建议：任务与起始提交｜分支 `codex/ar-cr-standard-data-audit` 本轮 P1 提交（父 `68cfe83`，`git log -1` 读取精确 SHA）｜智能体或平台｜Codex Desktop 或 Antigravity 全新会话｜具体模型名或 ID｜由接手平台核实可用推理模型 ID（账号可用性未核验）｜工作模式与推理档｜独立只读审查或数据接入实施，`high` 推理档｜选择理由｜涉及数据许可、阈值政策与生产速率准入，需与实现会话分离并先获负责人确认｜交付与验收｜固定提交审查无未闭环 Critical/Required，或按确认范围交付 P1 采用/拓扑修订与审查记录，保持 E3、不提交受限数据、保持层 D 未获批准时 `BLOCKED`。

## 2026-12-23 P1 生产接入（新混合预设）与 P2 准备

1. **改动**：修改 `src/arspectwin/simulate/ar_coupled_theory.py`（P1 混合预设常量/构建器/cache、108 条 Ar I 来源速率与详细平衡、来源记录、缺失源异常、`build_atm01_dataset`/`build_atm01_experiment_spec` 关键字参数）、`backend/coupled_cr_workbench.py`（新预设 Literal/能力/选项/可用性门控/simulate/scan/sensitivity/归档）、`frontend/src/workspaces/virtual-experiments/CoupledCRWorkbench.tsx`（P1 选项显示与标签）、`frontend/src/api/generated/api.generated.ts`（重新生成）；新增 `tests/test_p1_production_preset.py`、`docs/P1_INDEPENDENT_REVIEW_HANDOFF.zh.md`、`docs/P2_DATA_ACCESS_PREPARATION_20261223.zh.md`；更新 P1 报告 §9、V010F2 指针与 `TASKS.md`/`tasks/plan.md`/`tasks/todo.md`。旧 2.0.0 基线默认行为不变；未修改冻结契约/门禁，未下载/导入新受限原始数据。
2. **能力**：生产模型新增 `atm01_ar_coupled_23state_lxcat_p1` 混合预设（版本 `3.0.0`），在本地 Puech/NGFSRDW v0.2.0 文件可用时以 `zero_onset` 主政策与 `keep_first` 重复行选择提供 54 对 Ar I 激发/退激发来源速率；缺源时显式报错且工作台不列出该预设；旧合成基线仍可独立运行/回归；后端/前端 API schema 完成同步；独立审查交接与 P2 许可/注册草稿就绪（未产生任何外部发送/回执）。
3. **命令与结果**：P1 构建器已实测：旧 baseline `snapshot_id=atm01-ar-coupled-23state-aligned-v2`、152 过程/37 跃迁/23 态不变；P1 数据集 `snapshot_id=atm01-ar-coupled-23state-aligned-v3-lxcat-p1`、108 条 Ar I 过程替换、3 条 `restricted` LXCat 来源记录、缺失本地源 `project_root=tmp_path` 抛 `P1LxcatSourceUnavailableError`；工作台状态列出三预设，POST `/api/scene-lab/virtual/coupled-cr/simulate` P1 返回 200（23 态、E3），与旧预设布居不同。检查命令：Ruff 全通过；`mypy src backend` 506 文件无问题；`scripts.generate_openapi_types --check` 通过；`docs/textbook/verify_textbook.py` PASSED；`pytest tests/test_p1_production_preset.py tests/test_p1_ar_i_lxcat_rates.py tests/test_p0_ar_ii_mapping.py tests/test_atm01_ar_coupled_theory.py tests/test_atm02r_fusion.py tests/test_v013a_coupled_cr_workbench.py -q` 23 passed（1 既有 Starlette 告警）；`test_v011a_coupled_cr_engine.py` 12 passed；前端 `npm run lint` 0/0、`npm run test` 23 passed、`npm run build` 通过；`contract_v2.py` blob 仍 `7a450905fba892d1a7f920458a69256384c46160`。
4. **科学影响**：P1 Ar I 来源速率已作为独立可选混合预设进入生产工作台，旧合成基线仍保留用于历史 Paper 1/ATM 证据与对照；P1 预设中 Ar I 108 条过程使用本地 LXCat 速率，其余 44 条及 Ar II/复合仍为合成假设，6 条逐级缺口、Puech 总电离末态拆分与 4s/4p 电子淬灭仍未闭合；层 D 仍 `BLOCKED`、无 E4–E6 声明，独立审查尚未完成，不能把该预设计为已完整验证的真实 CR 模型。P2 许可/注册材料已准备但未发送/未取得回执。
5. **已知问题与未运行项**：独立只读审查尚未进行；P1 预设依赖本地忽略源（`data/raw/` 与 reports 原子快照），缺数据环境不可用且不在 CI 中默认列出；混合数据集保持 `origin="synthetic"` + `restricted` 来源记录，是否需要正式 `kinetic-admission/1` 路径待独立审查/负责人决定；P1 尚未推送、未创建 PR、未合并；P2 无 OPEN-ADAS/2024 作者/NIFS/LXCat 新数据，未做全库非定向测试与真实文件解析；前端仅验证现有 23 项单测与构建，未做浏览器端新预设交互实测。
6. **接续计划**：先由全新只读会话对本提交做独立审查（按 `docs/P1_INDEPENDENT_REVIEW_HANDOFF.zh.md` 清单），处理发现后再由负责人决定推送/合并或修订；随后负责人亲自完成 P2 外部动作（归档 OPEN-ADAS 许可回执、补记 2024 Ar II 论文题名/DOI/作者回执、NIFS 注册），并在获得授权后按 `V010F1_DATA_INTAKE_CHECKLIST` 与 P2 准备文件接入 ADF04/ADF07/ADF11 与作者/NIFS 数据。接手建议：任务与起始提交｜分支 `codex/ar-cr-standard-data-audit` 本轮 P1 生产接入提交（父 `dcaa2e5`，`git log -1` 读取精确 SHA）｜智能体或平台｜Codex Desktop 或 Antigravity 全新会话｜具体模型名或 ID｜由接手平台核实可用推理模型 ID（账号可用性未核验）｜工作模式与推理档｜独立只读审查，`high` 推理档，禁止写文件（或获负责人确认后的 P2 数据接入实施）｜选择理由｜涉及混合数据来源、生产预设/前后端接线与许可边界，必须与实现会话隔离｜交付与验收｜按 Critical/Required/Suggestion 输出独立审查报告，重点验证旧基线不变、P1 速率复算、来源/许可标签、工作台门控与测试覆盖；无未闭环 Critical/Required 后再由负责人决定推送/合并，P2 前须有书面许可/回执，保持层 D `BLOCKED`。
## 2026-12-23 ATM-08 物理基线重建与原子动力学审查

1. **改动**：新增 `scripts/atm08_13_common.py`、`scripts/run_atm08_physics_baseline.py`、`tests/test_atm08_physics_baseline.py`、`docs/ATM_08_PHYSICS_BASELINE_REPORT.zh.md`，更新任务记录；未修改生产物理公式/默认/门禁/冻结契约。
2. **能力**：复用现有 23 态稳态求解器完成来源/Paschen/电离度审查与准中性根搜索；输出外部电子浴域、模型适用域、准中性候选域、失败原因及全部布居/谱线；建立历史真值、像素传递矩阵与方差分离研究 helper。
3. **命令与结果**：`.venv/Scripts/python.exe -m scripts.run_atm08_physics_baseline --run-id a08c08c08c08`（22.1 s）：180 状态（144 初始+36 自适应），141 个准中性候选、39 个 `root_above_ne_search_max` 失败；候选域 Te 1–4.5 eV、压力 1–1000 Pa、Tg 300–1000 K、总氩 7.24e19–2.41e23 m⁻³；生成 3 幅 150 mm v2 图稿。`pytest tests/test_atm08_physics_baseline.py` 3 passed；Ruff 全通过；`verify_textbook.py` PASSED。
4. **科学影响**：明确旧模型仅有 Ar I NIST 原子参数与拓扑支撑，全部速率为参数化假设；在理想气体库存+外电子浴假设下存在大范围准中性候选，高库存/低温状态因超出自洽搜索域被保留为失败而非伪造成功；全部 E3，无 E4–E6 声明。
5. **已知问题与未运行项**：外部电子浴与准中性根不构成自洽放电模型；Ar II 结构、复合、激发态电离/淬灭与 Ar III 边界仍缺；未做实验验证。
6. **接续计划**：继续 ATM-09 像素观测统计与六类方法对照（历史 26 盲测 × seed101/102）。接手建议：任务与起始提交｜分支 `codex/atm08-atm13-research-convergence` 最新提交｜智能体或平台｜Qoder/Codex 续作｜具体模型名由平台核实｜工作模式与推理档｜可写研究实施、`high`｜选择理由｜按既定 ATM-08—13 顺序推进｜交付与验收｜每阶段实际计算、测试、图稿、报告与提交，最终独立只读审查无未闭环 Critical/Required。

## 2026-12-23 ATM-09 像素观测统计与反演方法对照

1. **改动**：新增 `scripts/run_atm09_observation_statistics.py`、`tests/test_atm09_observation_statistics.py`、`docs/ATM_09_OBSERVATION_STATISTICS_REPORT.zh.md`，更新任务记录；未修改生产求解器/目标函数/门禁/冻结契约。
2. **能力**：研究脚本能生成 128 像素合成观测、校验几何/坏点/饱和/噪声可重复、区分 oracle/observed/model 方差、修正曝光/读出噪声一致性并执行六类统计方法在历史 26 盲测×2 噪声与保留参数区上的独立非线性反演，输出分层误差/覆盖率/预算/错误归因。
3. **命令与结果**：`.venv/Scripts/python.exe -m scripts.run_atm09_observation_statistics --run-id a09a09a09a09 --workers 6`（42.8 s）：60 观测×6 方法=360 次拟合；曝光修正 +0.160%（1.96575→1.96889 s），预期 SNR 50.00/抽样 50.84；传递矩阵与完整正演总计数差 −1.997e-4；盲测精度通过率 log 0.346、Poisson 0.308、WLS/multistart 0.269、字典 0.231、混合读出 0.096；95% 覆盖 0.52–0.67；生成 4 幅图。测试 5 passed（含 ATM-08）；Ruff/教材检查通过。
4. **科学影响**：确认 ATM-06 曝光推导与读出噪声不一致并记录实际 SNR；六类方法在含模型失配盲测中均未同时实现高精度/高覆盖/低失败，局部 Fisher 置信区间明显欠覆盖；错误归因能区分优化失败与已收敛模型失配/偏置。全部 E3，未改生产门禁。
5. **已知问题与未运行项**：像素传递矩阵为线性近似（总计数误差 0.02%，线翼低计数像素有差异）；整体 RMSE 受 EEDF/电荷失配主导；未做实验验证；保留区仅 4 参数×2 噪声。
6. **接续计划**：推进 ATM-10 可辨识性感知可信诊断方法与 risk–coverage 独立设计/评估。接手建议：任务与起始提交｜分支 `codex/atm08-atm13-research-convergence` 最新提交｜智能体或平台｜续作研究实施｜模型 ID 由平台核实｜工作模式与推理档｜可写研究实施、`high`｜选择理由｜按 ATM-08—13 顺序推进｜交付与验收｜每阶段实际计算、测试、图稿、报告与提交，最终独立只读审查无未闭环 Critical/Required。

## 2026-12-23 ATM-10 可辨识性感知可信诊断方法

1. **改动**：新增 `scripts/run_atm10_reliability_methods.py`、`tests/test_atm10_reliability_methods.py`、`docs/ATM_10_RELIABILITY_METHODS_REPORT.zh.md`，更新任务记录；未修改生产残差门禁/公式/冻结契约。
2. **能力**：研究脚本在历史 validation/blind 严格分离的观测集上评估候选组合诊断判据（适用域、优化/多起点、Fisher、全局网格 profile/多峰、置信区间、干扰参数膨胀）与现有残差门禁的风险–覆盖、条件/联合虚假可靠、错误拒绝、有效覆盖与 MCSE，并用精确 `profile_wls` 做子集交叉核对。
3. **命令与结果**：`.venv/Scripts/python.exe -m scripts.run_atm10_reliability_methods --run-id a10a10a10a10 --workers 6`（24.4 s）；修正网格 profile 参考基准后设计集选定 `risk≤6`（validation 覆盖 0.341/条件虚假可靠 0.600/接受中精度通过 0.400）；盲测原残差门禁接受 29/52、覆盖 0.558、条件虚假可靠 0.655、准确样本错误拒绝 0.286；候选接受 15/52、覆盖 0.288、条件虚假可靠 0.667、错误拒绝 0.643；生成 4 幅图。测试/Ruff/教材检查通过。
4. **科学影响**：原残差门禁在跨模型失配下仍以约 65.5% 条件概率接受超容差拟合；候选组合判据未能超越门禁，说明仅追加局部 Fisher/网格 profile 特征不足以解决残差小但偏差大问题；风险–覆盖与 MCSE 需同时报告，不能以全面拒诊制造零风险假象。全部 E3，生产门禁未变。
5. **已知问题与未运行项**：盲测/validation 样本量有限（52/44 观测）；精确 profile 仅 4 个代表盲测交叉核对；全局网格 25×25 离散近似；未做 E4–E6 验证；候选判据为未审查研究实现。
6. **接续计划**：推进 ATM-11 固定资源预算的光谱观测最优设计与非线性重复验证。接手建议：任务与起始提交｜分支 `codex/atm08-atm13-research-convergence` 最新提交｜智能体或平台｜续作研究实施｜模型 ID 由平台核实｜工作模式与推理档｜可写研究实施、`high`｜选择理由｜按 ATM-08—13 顺序推进｜交付与验收｜每阶段实际计算、测试、图稿、报告与提交，最终独立只读审查无未闭环 Critical/Required。

## 2026-12-23 ATM-11 固定资源约束 OES 观测最优设计

1. **改动**：新增 `scripts/run_atm11_observation_design.py`、`tests/test_atm11_observation_design.py`、`docs/ATM_11_OBSERVATION_DESIGN_REPORT.zh.md`，更新任务记录；未修改生产配置/物理公式/门禁/冻结契约。
2. **能力**：研究脚本在 32 条模型谱线（29 Ar I + 3 合成 Ar II 候选）上按固定总光子预算与固定曝光比较绝对计数/窗口/Ar I 线/Ar II 线/归一化比值/多波段/多曝光/时间分辨静态代理，输出 D/E/A-optimal、弱方向、相对 CRLB、曝光/通道资源与贪心最简线集，并用 300 次真实非线性重复反演验证最简集与全线方案。
3. **命令与结果**：`.venv/Scripts/python.exe -m scripts.run_atm11_observation_design --run-id a11d11d11d11`（99.2 s）。固定光子 2000 counts：全 32 线 D-opt 10.149、std Te 0.273/ne 1.800；top8 Ar I D-opt 10.354、std 0.251/1.649；归一化比值 D-opt -6.688、ne std 101；Ar II 3 线曝光 4.1e6 s、std 0.710/6.422；多曝光 50/50 D-opt 10.073、静态时间代理相同；贪心 k=2 D-opt 11.466（高于全线），k=3 饱和 11.472。固定曝光 1 s：全线 std Te 0.048/ne 0.317。非线性 150 次/方案：k=2 收敛 1.000/准确 0.240/Te RMSE 0.248/ne RMSE 2.82；全线收敛 1.000/准确 0.107/Te RMSE 0.443/ne RMSE 10.77。生成 4 幅图；测试 9 passed、Ruff/教材检查通过。
4. **科学影响**：固定光子预算下集中测量强 Ar I 线比平均铺开全部弱线更有效，但 2 线最简集缺乏模型失配冗余；归一化比值不能确定绝对 ne；Ar II 合成分支线在有效域内仍过弱，只能辅助；多曝光与静态时间门控在本静态模型下无信息增益；低光子区局部 Fisher 明显低估非线性重复误差，观测设计必须联合报告资源预算、非线性验证和误差分布。全部 E3，生产门禁未变。
5. **已知问题与未运行项**：时间分辨仅为无瞬态模型静态代理；Ar II 线为合成候选且极弱；非线性重复仅在固定 2000 counts 低光子预算执行（未重复固定曝光 1 s 高光子区）；2000 counts 为选定低计数预算，不代表实验标定；未做 E4–E6 验证。
6. **接续计划**：推进 ATM-12 独立科学基准与公开参考数据核对（NIST ASD + 公开 Ar I 碰撞数据/LXCat 文献对照，不伪造实验数据、保持 E3）。接手建议：任务与起始提交｜分支 `codex/atm08-atm13-research-convergence` 最新提交｜智能体或平台｜续作研究实施｜模型 ID 由平台核实｜工作模式与推理档｜可写研究实施、`high`｜选择理由｜按 ATM-08—13 顺序推进｜交付与验收｜每阶段实际计算、测试、图稿、报告与提交，最终独立只读审查无未闭环 Critical/Required。

## 2026-12-23 ATM-12 独立科学基准与公开参考数据核对

1. **改动**：新增 `scripts/run_atm12_independent_benchmark.py`、`tests/test_atm12_independent_benchmark.py`、`docs/ATM_12_INDEPENDENT_BENCHMARK_REPORT.zh.md`，更新任务记录；未修改生产代码/速率/数据契约/冻结契约。
2. **能力**：研究脚本核验本地 NIST ASD/LXCat 来源哈希与审查/许可状态，解析 NIST 谱线与能级并与对齐模型匹配，使用公开 Puech/NGFSRDW 截面计算 Maxwellian 单过程速率对照对齐参数化速率，调用现有 M2 公开 15 态模型比较布居与 29 条谱线辐射率。
3. **命令与结果**：`.venv/Scripts/python.exe -m scripts.run_atm12_independent_benchmark --run-id a12e12e12e12`（4.2 s）。所有来源 SHA 校验通过；Ar I 15/15 能级、31/31 跃迁匹配 NIST（最大差 2.47e-4 nm），Ar II 6/8 能级、2/6 跃迁匹配且 3 条可见线存在约 0.13 nm 真空坐标偏移；Puech/对齐基速率比 0.0745–1.331 中位 0.184，NGFSRDW/对齐步进/混合速率比 0.372–1126 中位 33.7；M2 15 态满秩求解，激发态布居比 0.0014–0.582，29 线辐射率比 0.0761–0.359 中位 0.161、对数相关 0.980。生成 4 幅图；定向测试 12 passed，Ruff/教材检查通过。
4. **科学影响**：Ar I 谱线位置与 NIST 一致，但 Ar II 可见线真空坐标与代表性能级仍有疑点；对齐参数化速率与公开 Puech/NGFSRDW 数据相差约 5–34 倍中位数且分布宽，独立 M2 模型相对线强相关 0.98 但绝对强度约低 6 倍、布居分配差异大。说明现有 23 态模型仅可作 E3 合成研究，不得宣称实验标定/真实动力学预测；全部结论保持 E3。
5. **已知问题与未运行项**：未获得本地合法公开实验 OES 光谱/实验线比数据，无法做 E5/E6 实际观测验证；NIST/LXCat 本地数据待人工审查且不可再分发；NGFSRDW `zero_onset` 策略为清单声明；M2 与对齐模型波长约定不同（air vs vacuum）按跃迁 ID 映射；未运行实验标定。
6. **接续计划**：推进 ATM-13 Paper 1 研究收敛（问题/假设、文献缺口、推导与统计模型、退化/诊断能力相图、最优观测建议、约 20 幅候选图选主图、Results/Discussion/Limitations、claim registry 与完整证据重放）。接手建议：任务与起始提交｜分支 `codex/atm08-atm13-research-convergence` 最新提交｜智能体或平台｜续作研究实施｜模型 ID 由平台核实｜工作模式与推理档｜可写研究实施、`high`｜选择理由｜按 ATM-08—13 顺序收敛｜交付与验收｜每阶段实际计算、测试、图稿、报告与提交，最终全量检查与固定提交独立只读审查无未闭环 Critical/Required。

## 2026-12-23 ATM-13 Paper 1 研究收敛、证据重放与最终收尾

1. **改动**：新增 `scripts/build_atm13_paper_convergence.py`、`scripts/replay_atm08_atm13.py`、`tests/test_atm13_paper_convergence.py`、`docs/ATM_13_PAPER1_CONVERGENCE_REPORT.zh.md`、`docs/ATM_13_CLAIM_REGISTRY.json`，更新任务记录；未修改生产物理/统计/门禁/冻结契约。
2. **能力**：收敛 Paper 1 的研究问题/假设、文献缺口、模型与统计推导、设计/验证计划、简并弱方向、诊断能力相图、风险–覆盖、最优观测建议、Results/Discussion/Limitations；生成 20 幅候选图目录（选 10 幅主图）、14 条声明级 claim registry；完整重放脚本从头重跑各阶段并校验 CSV/摘要/图稿一致性与未重放原因。
3. **命令与结果**：`scripts.build_atm13_paper_convergence --run-id a13d13d13d13`（约 2.0 s）：20 候选图、10 主图、20 图哈希校验通过、14 claims；`scripts.replay_atm08_atm13`（run `d04a66f0a206`，225.15 s，overall_passed=true）：阶段新 run 为 ATM-08 `5e4ecfb2e17c`/22.05 s、ATM-09 `ff9154229f4f`/59.75 s、ATM-10 `ae3fdb6fbc3e`/32.53 s、ATM-11 `2355f32f9304`/101.96 s、ATM-12 `64099eb9d574`/3.55 s、ATM-13 `488a06b5a3fe`/1.38 s；19 CSV 全部逐字节一致，摘要可比字段一致，阶段及综合图稿内容一致（PNG 20 幅逐字节一致；PDF/SVG 仅生成时间戳与随机 SVG ID 不同，归一化内容一致）；无失败检查点/无未重放原因。检查：定向测试 15 passed；回归 51+53+25 passed；Ruff 全库通过；mypy 506 源文件通过；19 项架构守卫 failed:0；`arspectwin.verify` 通过；教材检查 PASSED；冻结 blob `7a450905fba892d1a7f920458a69256384c46160` 未变。
4. **科学影响**：完整收敛并如实报告：Ar I 与 NIST 一致而 Ar II 可见线约 0.13 nm 偏移；速率参数化与公开 Puech/NGFSRDW 中位差约 5/34 倍；M2 15 态相对线强相关 0.98 但绝对强度/布居差异大；原残差门禁与候选诊断均无法保证“接受即准确”，候选未超越基线；固定资源下强 Ar I 绝对计数最有效、比值失去绝对 ne、Ar II 合成线弱、多曝光/静态时间代理无增益、低光子 Fisher 低估非线性误差。全部 E3，无 E4–E6 或实验结论。
5. **已知问题与未运行项**：固定提交独立只读审查尚未执行（待全新只读会话）；未推送/未合并；全仓库 466 个测试文件未逐一执行，仅执行上述适用回归与全栈验证；无合法本地实验 OES 数据，未做仪器标定/E4–E6；瞬态模型、自洽电荷反馈与 Ar II 人工审查仍是后续前提。
6. **接续计划**：在本地提交 ATM-13 后，由固定提交和全新只读会话执行独立只读审查（重点核对 claim registry 数值/绑定、重放一致性口径、Ar II 偏移与速率差异表述、E3 边界及生产零改动），无未闭环 Critical/Required 后由负责人决定推送、合并或发布；下一研究阶段优先获取合法实验数据并提交自洽电荷反馈/Ar II 数据审批提案。接手建议：任务与起始提交｜分支 `codex/atm08-atm13-research-convergence` 最新本地提交｜智能体或平台｜全新只读独立审查会话（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜由平台核实可用推理模型｜工作模式与推理档｜独立只读审查、`high`，禁止写文件｜选择理由｜与实现会话隔离核对数值绑定、重放一致性和科学边界｜交付与验收｜Critical/Required/Suggestion 报告、已运行/未运行项，不做远端写入；随后由负责人决定推送/合并/发布。

## 2026-12-24 AKD-16 统一当前三个开发分支

1. **改动**：新建本地研究分支 `codex/ar-cr-full-v1-research`，合并 PR #56 `codex/ar-cr-standard-data-audit` 与 PR #57 `codex/atm08-atm13-research-convergence` 到 PR #58 起点 `58738e9`；解决 TASKS/plan/todo 合并冲突并保留各方历史；新增 `docs/AKD_16_UNIFIED_RESEARCH_BRANCH_REPORT.zh.md`。
2. **能力**：统一三条分支的 15 态/23 态 CR 模型、P1 LXCat 混合预设、ATM-08—13 验证与论文收敛脚本及 AKD-01—15 数据 intake/OPEN-ADAS/NIFS 候选，作为 Ar CR-Full v1.0 Research 的统一起点。
3. **命令与结果**：`git merge` 合并提交 `5c81e53`/`6f98d0c`；定向 pytest 35 passed；Ruff 通过；mypy 506 文件通过；`arspectwin.verify` 后端 43 passed/前端 lint+build 通过；教材检查通过。
4. **科学影响**：无新增物理公式或数据；仅整合既有研究/验证资产，未将 PR #56/#57/#58 生产化或合并到 main；冻结契约保持不变。
5. **已知问题与未运行项**：新分支尚未推送/创建 PR；完整 Ar I–Ar II–Ar III 数据驱动 CR 尚未构建；AKD-17—23 待推进；原始受限数据仍仅本地。
6. **接续计划**：进入 AKD-17 态映射与目标态集合，再进行 AKD-18 FAC 自主计算、AKD-19/20 电离/复合闭合、AKD-21/22 耦合 CR 与验证；由负责人决定是否推送新分支/合并。接手建议：任务与起始提交｜本地分支 `codex/ar-cr-full-v1-research`（`6f98d0c`）｜智能体或平台｜后续研究实现/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/只读审查、`high`｜选择理由｜需跨三条分支统一态映射、理论计算与 CR 求解边界｜交付与验收｜可复核统一报告、测试通过、无 Critical/Required、冻结契约不变。

## 2026-12-24 AKD-17 目标态身份与辐射跃迁身份审计

1. **改动**：新增 `scripts/run_akd17_target_state_mapping.py`、报告 `docs/AKD_17_TARGET_STATE_MAPPING_REPORT.zh.md`、测试 `tests/test_akd17_target_state_mapping.py` 与跟踪索引 `docs/AKD_17_TARGET_STATE_MAPPING.json`；本地运行 `akd17-a17b2c3d4e5f`，未改生产核心/冻结契约。
2. **能力**：建立 53 个研究候选目标态（Ar I 15、Ar II 33、Ar III 5）及 NIST 选中态辐射跃迁/ADF04 选中态激发跃迁候选身份表，显式处理重复态与多分量跃迁，保留未唯一映射与能量差。
3. **命令与结果**：`python -m scripts.run_akd17_target_state_mapping --run-id a17b2c3d4e5f` → 53 目标态；Ar I 31 对、Ar II 122 对、Ar III 12 分量/9 对 NIST 跃迁；ADF04 选中 Ar II 528/528、Ar III 10/10；`pytest tests/test_akd17_target_state_mapping.py -q` → 1 passed；Ruff/教材检查通过。
4. **科学影响**：为 Ar CR-Full v1 提供了可追溯目标态与跃迁身份基线；Ar II/Ar III 映射仍为研究候选（部分能量差最高约 0.76/2.24 eV），不得按最近能量自动确认；未将候选数据生产化。
5. **已知问题与未运行项**：Ar I NIST term 为 jK 记法；Ar II/III 仅覆盖 low-energy unique_both 子集；FAC 自主计算（AKD-18）、电离/复合闭合（AKD-19/20）、完整 CR 求解（AKD-21/22）与独立审查（AKD-23）未完成。
6. **接续计划**：进入 AKD-18 FAC 自主计算与配置/能量网格收敛；随后 AKD-19/20 补齐电离与复合过程。接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research`（`492415d` 后续 AKD-17 提交）｜智能体或平台｜后续研究实施/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/只读审查、`high`｜选择理由｜需核对目标态映射证据、重复态/多分量处理与未经审查不自动批准边界｜交付与验收｜可复核 AKD-17 索引/运行产物、测试通过、无 Critical/Required、冻结契约不变。

## 2026-12-24 AKD-18 FAC 自主计算与配置收敛首轮

1. **改动**：新增 `scripts/fac_inputs/akd18_*.sf`（Ar I/II/III small/large + ion deck）、`scripts/fac_inputs/akd18_pfac_species.py`、`scripts/run_akd18_fac_autonomous.py`、报告 `docs/AKD_18_FAC_AUTONOMOUS_REPORT.zh.md`、跟踪摘要 `docs/AKD_18_FAC_AUTONOMOUS_SUMMARY.json` 与测试 `tests/test_akd18_fac_autonomous.py`；输出仅在本地 `outputs/akd01-akd07/fac/akd18/`。
2. **能力**：FAC/pfac 自主计算覆盖 Ar I/II/III 三种电荷态，比较 small/large 组态能级与激发/电离 rate 列收敛、统计重复态键、检查表值有限非负并进行 NIST 前 20 能级 J/宇称交叉核对。
3. **命令与结果**：WSL pfac 运行 6 组（各约 9–39 s）；`python -m scripts.run_akd18_fac_autonomous` → Ar I/II/III 能级 29/55、64/121、86/162，共同唯一态 27/44/50，激发匹配 24/74/206，rate 列中位/最大相对差 9.14%/134.3%、24.21%/1303%、13.83%/389.4%；`pytest tests/test_akd18_fac_autonomous.py -q` → 1 passed。
4. **科学影响**：首轮表明当前 small/large 组态空间尚未收敛，FAC 结果只能作为独立理论候选；NIST 交叉核对仅为 J/宇称最近能量近似，不构成唯一身份映射；不将 FAC 数据冒充 R-matrix/实验或生产速率。
5. **已知问题与未运行项**：能量网格/求积收敛、FAC rate 绝对单位、详细平衡反演、近阈共振、更大 CI 空间、OPEN-ADAS/LXCat 交叉验证及不确定度传播未完成；未改生产/冻结契约。
6. **接续计划**：继续 AKD-18 收敛加密/FAC 单位与能量网格核验，然后推进 AKD-19 电离通道补齐与 AKD-20 RR/DR/TBR 理论闭合。接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research`（当前 AKD-18 提交）｜智能体或平台｜后续研究实施/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/只读审查、`high`｜选择理由｜需核对 FAC 配置收敛、单位语义与未验证理论候选边界｜交付与验收｜可复核 AKD-18 摘要/输出、测试通过、无 Critical/Required、冻结契约不变。

## 2026-12-24 AKD-19—AKD-23 Ar CR-Full v1.0 研究原型

1. **改动**：新增 `scripts/run_akd19_23_cr_full_research.py`、报告 `docs/AKD_19_23_CR_FULL_REPORT.zh.md`、跟踪摘要 `docs/AKD_19_23_CR_FULL_SUMMARY.json` 与测试 `tests/test_akd19_23_cr_full_research.py`；本地运行 `akd23-c23d4e5f6a7b`；未改生产核心/门禁/冻结契约。
2. **能力**：通过现有求解器契约运行 53 态 Ar I/II/III 耦合 CR 原型，含 Ar I LXCat 数据、Ar II/III ADF04 转换速率、NIST 辐射跃迁、C 级跨电荷电离/RR/DR/TBR 近似；可计算稳态/瞬态布居、电荷态分数、发射线表与情景敏感性。
3. **命令与结果**：`python -m scripts.run_akd19_23_cr_full_research --run-id c23d4e5f6a7b` → 53 态/1358 过程（B230/C1128）；稳态 5 个 Te 残差数值零级(<1e-17)、稳态/瞬态守恒 <1e-12；2 eV 分数 0.960764/0.037928/0.001308；瞬态 100 s 相对差 5.54e-8、质量误差 1.28e-16；122 线；情景最大线变化 48.98%（C 电离）/20.43%（B 激发）；`pytest tests/test_akd19_23_cr_full_research.py -q` → 1 passed。
4. **科学影响**：首个完整研究级多电荷态 CR 原型可运行，但 C 级跨电荷近似主导 Ar III 分数，不能冒充已验证预测；ADF04 转换/近阈共振/详细平衡与 Ar II 无 A 辐射对省略需独立审查。
5. **已知问题与未运行项**：独立科学审查 completed（Critical 0/Required 0，3 项非阻塞建议保留）；FAC 配置未收敛；C 级近似不确定度仅情景传播；仪器卷积/实验验证未做；未合并 PR #59。
6. **接续计划**：独立只读复验已完成（Critical 0/Required 0，3 项非阻塞建议保留）；由负责人决定合并/发布。接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research`（当前 AKD-19..23 提交）｜智能体或平台｜独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜只读审查、`high`｜选择理由｜需核对 C 级物理近似、能量次序冲突、无 A 辐射省略与 10 项验收边界｜交付与验收｜无 Critical/Required 或明确记录限制、测试通过、冻结契约不变。

## 2026-12-24 AKD-24—AKD-30 理论闭合、准中性、统一数据集与重放

1. **改动**：扩展 `scripts/run_akd19_23_cr_full_research.py`；新增 `scripts/ar_cr_rate_conversion.py`、`scripts/replay_akd24_30_research.py`、`tests/test_akd27_quasineutral_numeric.py`、`docs/AKD_24_30_CR_RESEARCH_REPORT.zh.md`；更新 `tests/test_akd19_23_cr_full_research.py`、`docs/AKD_19_23_CR_FULL_SUMMARY.json`；修复 `scripts/build_atm13_paper_convergence.py` 与 `scripts/replay_atm08_atm13.py` 的 claim registry 实际 replay run 绑定；未改生产/冻结契约。
2. **能力**：AKD-24 可独立测试 ADF04 Υ→速率转换与详细平衡、温度外推硬边界与 40 冲突逐对审计；AKD-25 实接 ADF07 全温度曲线（Ar I ground、Ar II ground/4D/4F）、Puech 电离交叉核对、Ar III 未分辨末态守恒分支与敏感性、FAC 收敛引用；AKD-26 129 对电离/TBR 全配对及 RR/DR 来源清单；AKD-27 固定 ne 与准中性 60 点扫描（59 收敛/1 秩边界失败）、投影前/不投影漂移报告、BDF 刚性瞬态交叉验证；AKD-28 辐射拓扑/缺失 A 与冲突情景预算、亚稳态共振/淬灭情景、逐层能级检查（当前 53 态未收敛）；AKD-29 统一 `AtomicKineticDataset` 与 300–900 nm 能量/光子辐亮度合成光谱；AKD-30 唯一 run 与代码/输入/产物哈希清单、本地重放与审查状态 pending 绑定。
3. **命令与结果**：`python -m scripts.run_akd19_23_cr_full_research` → run `69d6a7cb38a7`，53 态/1490 过程（B230/C1260），模型身份 `ac981f39243774576b3681601986ae1fc84379b7ef8c12382c1b57766e27f2f9`，2 eV 固定 ne 分数 0.347091/0.611112/0.041797；准中性 2 eV 总密度 1e18 为 0.346919/0.610816/0.042265、ne=6.9535e17；固定 ne 瞬态投影前最大相对误差 5.01e-8、不投影 100 s 漂移 4.91e-6；合成光谱 98 条可见/近红外线，前向线辐亮度差 3.85e-16、能流守恒误差 1.20e-16；`pytest tests/test_akd24_rate_conversion.py tests/test_akd27_quasineutral_numeric.py tests/test_akd19_23_cr_full_research.py -q` → 7 passed；`python -m scripts.replay_akd24_30_research` → replay `cd4d6d4f3590`、fresh `ab131b675541`、16 项检查全通过、18 产物哈希通过；`pytest tests/test_atm13_paper_convergence.py -q` → 3 passed；`python -m scripts.replay_atm08_atm13` → replay `768fcae8f38d`、223.67 s、overall_passed=true、fresh convergence `0512b95f5142`、claim registry 语义匹配且绑定实际 replay run；Ruff 全库、mypy 506 文件、arspectwin.verify（后端 43 passed、前端 lint/build）与教材检查 PASSED。
4. **科学影响**：电离实接后 Ar I 基态电离显著高于旧参数化（2 eV 附近 ADF07/Puech 相互接近），2 eV 电荷分数由旧的 0.960764/0.037928/0.001308 变为 0.347091/0.611112/0.041797；这说明旧 ATM-01 参数化电离 k0 被远低估，但新结果仍由 C 级近似、未映射态和封闭 Ar III 限制，不得当作已验证预测。缺失 A 情景表明 40 对无 A 辐射可显著改变 top-8 线（最大 88.95%），必须补齐；逐层检查表明当前 53 态下关键谱线尚未收敛。
5. **已知问题与未运行项**：当前 AKD-24—30 改动独立科学审查 pending；40 对能量次序冲突与 40 对无 A 仍待人工补齐/映射；无本地验证的 Arnold DR 拟合；ADF11 有效系数未混入；准中性低 ne 1 点因矩阵秩边界失败；Ar III 封闭/高 Te 边界与 C 级主导；无实验验证/E4–E6；未推送 PR 更新。
6. **接续计划**：固定本轮提交做全新只读独立科学审查（绑定实际 commit/run ID）；审查通过后由负责人决定推送 PR #59 更新/合并；后续优先补齐无 A 发光数据与能量次序人工映射、扩大能级层集并重做逐层收敛。接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research` 本轮提交｜智能体或平台｜全新只读独立审查会话（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜独立只读审查、`high`｜选择理由｜需核对全曲线/分支物理、缺失 A 误差预算、准中性边界、统一数据集/光谱和 ATM-13 绑定修复｜交付与验收｜Critical/Required 报告绑定实际 commit/run ID、测试与重放通过、冻结契约不变。

## 2026-12-24 AKD-31—AKD-38 科学收敛与诊断能力验证

1. **改动**：新增 `scripts/akd31_radiative_integration.py`、`scripts/run_akd31_38_science_convergence.py`、`scripts/fac_inputs/akd33_pfac_excited_ion.py`、`tests/test_akd31_radiative_integration.py`、`tests/test_akd31_38_science.py`、报告 `docs/AKD_31_38_SCIENCE_REPORT.zh.md` 与跟踪摘要 `docs/AKD_31_38_SCIENCE_SUMMARY.json`；保留 AKD-24—30 旧结果与冻结契约；未改生产物理/门禁。
2. **能力**：AKD-31 绝对辐射核对与细网格/理想/仪器卷积守恒；AKD-32 数据映射、详细平衡、电离/TBR 配对与不确定度矩阵；AKD-33 FAC 激发态电离补算形状交叉、过程通量/灵敏度排序与 ADF11 隔离；AKD-34 嵌套能级收敛、ArIII 适用域与解析极限；AKD-35 相关不确定性传播与基准边界；AKD-36 理想/阵列/扫描/时间门仪器正演；AKD-37 参数网格 Fisher/CRLB、仪器变异、线组合、Profile Likelihood 与扰动模型非线性反演；AKD-38 科研报告/图表/测试。
3. **命令与结果**：`python -m scripts.run_akd31_38_science_convergence` → run `3846f97df43f`，约 36.9 s；AKD-31 解析总能量 0.011940 W m^-2 sr^-1，旧粗网格误差 84.89%，修正误差 1.03e-8（PASS）；AKD-32 552 对详细平衡最大能隙标准差 1.37e-14 eV，15 项检查含 1 项 REVIEW（Puech/ADF07 中位比 0.829）；AKD-33 FAC 形状 7 行，ADF04 通量最大，RR/DR 关键线块变化 32.8%；AKD-34 53 态未收敛，ArIII≥10% 起始 2.25 eV；ADF07/ADF11 集总 ArIV 边界情景 4.0/4.5 eV ArIV 分数 4.7–16.4%；AKD-35 ArII 线比 0.556 [0.456,0.682]、ArIII 分数 [0.0168,0.128]；AKD-36 阵列/扫描面积误差 3.70e-6/2.74e-8；AKD-37 25 可辨识/10 弱/0 基线不可辨识、仪器变体 13/5/3、多时间窗 35 点全可辨识（中位 σlnTe/σlnNe=0.00148/0.0174）、18 反演 18 成功但 95% 覆盖 Te 0.611/Ne 0.056；`pytest tests/test_akd31_radiative_integration.py tests/test_akd31_38_science.py tests/test_akd24_rate_conversion.py tests/test_akd27_quasineutral_numeric.py tests/test_akd19_23_cr_full_research.py -q` → 12 passed；Ruff 全库、mypy 506 文件、`arspectwin.verify`（后端 43 passed、前端 lint/build）与教材检查通过；6 幅 v2 图生成并校验 canvas/宽度。
4. **科学影响**：纠正 AKD-29 绝对光谱错误并解释根因为粗网格遗漏本征窄线，而非线公式；证明旧 ADF04 转换详细平衡数值自洽但 NIST/ADF 能隙差 0.359 eV 及 40+40 缺失仍是系统误差；FAC/ADF11 仅作理论/上下文，不冒充实验或可信逐态数据；关键谱线在 53 态上限未收敛、ArIII 封闭边界限制高 Te；不确定性与模型失配主导诊断能力，线性 Fisher 区间严重欠覆盖，所有诊断结论必须条件化。
5. **已知问题与未运行项**：当前改动独立科学审查 pending；无 E4–E6 实验验证；ArII/III 低电荷 RR/DR/级联、缺失 A、能量次序冲突、FAC 绝对单位与唯一态映射尚未闭合；未修改旧结果、未推送；无 ADF08/09 或已验证 Arnold 拟合。
6. **接续计划**：固定本轮提交做全新只读独立科学审查（绑定实际 commit/run ID）；审查后由负责人决定提交/推送 PR；下一阶段优先补齐高影响原子数据与能级层集/ArIV 边界，再开展真实仪器实验验证。接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research` 当前提交｜智能体或平台｜全新只读独立科学审查会话（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜独立只读审查、`high`｜选择理由｜需核对绝对积分守恒、数据自洽/映射、FAC/ADF11 边界、能级收敛及诊断极限条件性结论｜交付与验收｜Critical/Required 报告绑定实际 commit/run ID、测试通过、冻结契约不变。

## 2026-12-24 阶段目标收束：Ar I 原子 + Ar II 一价离子收敛（不含高价）

1. **改动**：更新阶段目标与任务记录：`TASKS.md`、`tasks/plan.md`、`tasks/todo.md` 与 `docs/AKD_31_38_SCIENCE_REPORT.zh.md` 的当前目标范围；保留 AKD-31—38 历史科学结果和 Ar III/Ar IV 限制证据，不改写旧结果。
2. **能力/范围**：后续收敛只覆盖 Ar I 15 态与 Ar II 33 个候选态；Ar III 仅作 Ar II 电离闭合边界与适用域限制（当前 `Te <= 2.0 eV` 保守），Ar IV+ 不纳入收敛；不再将 Ar III RR/DR、Ar III 能级扩展或 Ar IV 边界作为本阶段交付目标。
3. **命令与结果**：本轮仅文档/目标更新，无需重跑数值模型；`python docs/textbook/verify_textbook.py` → PASSED；其余最新运行仍为 AKD-31—38 run `3846f97df43f`（Ruff/mypy/定向测试/verify 已通过）。
4. **科学影响**：阶段资源集中到 Ar I/Ar II 关键可见/近红外诊断线、亚稳态/4s/4p、Ar II 激发态与 Ar II→Ar I 低电荷复合/级联及 Ar I/II 态映射/A 值补齐；高 Te 结论明确标注为 Ar III 闭合边界下的条件性结果。
5. **已知问题与未运行项**：本轮未新增数值计算；Ar I/Ar II 数据缺口（无 A、能量次序冲突、FAC 绝对单位、Ar II→Ar I RR/DR/级联）、Ar I/II 能级集未收敛与独立科学审查仍未闭合。
6. **接续计划**：下一轮（AKD-39 起）按 Ar I + Ar II 收敛目标推进：优先 Ar I 亚稳态/4s/4p 与 Ar II 激发态数据补全、Ar II→Ar I 复合/级联、Ar I/II 嵌套能级集与诊断线收敛，并在 `Te <= 2.0 eV` 保守域内开展验证；接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research` 当前提交｜智能体或平台｜Ar I/Ar II 收敛实现/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/独立只读审查、`high`｜选择理由｜需聚焦 Ar I/II 态映射、数据补全、能级收敛与诊断能力｜交付与验收｜Ar I/II 收敛证据、测试通过、无 Critical/Required、冻结契约不变。

## 2026-12-24 AKD-39 Ar I/Ar II 复合预算、FAC 4s 电离与层集收敛

1. **改动**：新增 `scripts/run_akd39_ar1_ar2_convergence.py`、`tests/test_akd39_ar1_ar2_convergence.py`、报告 `docs/AKD_39_AR1_AR2_CONVERGENCE_REPORT.zh.md`、跟踪摘要 `docs/AKD_39_AR1_AR2_CONVERGENCE_SUMMARY.json`；仅聚焦 Ar I/Ar II，未扩展高价、未改生产/冻结契约。
2. **能力**：Ar II→Ar I 与 ArIII→ArII 复合预算对照 ADF11 ACD stage-1/2；ADF11 有效系数校准情景（整体缩放 C 级 RR/DR、保持 TBR 配对）与 ADF07/ADF11 stage 约定交叉；FAC Ar I `.cir` 经 ADF07 基态校准的 4s 电离情景；Ar I ground+4s 与 Ar II 配置层（到 4p/1S4s）必需关键线收敛检查。
3. **命令与结果**：`python -m scripts.run_akd39_ar1_ar2_convergence` → run `e1ffb20c15d5`（15.9 s）；ArII→ArI 显式有效系数 `2.798e-18 m3/s` vs ACD stage-1 `6.799e-20`（41.15×），ADF11 校准因子 `0.02430`/`0.3336`；2 eV 分数 `0.3471/0.6111/0.0418→0.0113/0.8205/0.1682`，关键线最大变 96.7%（1 eV 3950%）；FAC 校准/基线 Ar I 4s 速率比 65.9–146.5×（2 eV T02=85.4×），参考 ne 下 ArII 分数最大变 0.21%、亚稳态分数 ≤1.7%、关键线 ≤1.37%；分层：ArII 层1–6（22–43 态）缺 4p 关键线失败，层7（52 态）6 线齐全且相对 53 态差 0.125%；`pytest tests/test_akd39_ar1_ar2_convergence.py -q` → 1 passed；Ruff/报告教材检查通过，图 `fig_akd39_recomb_fac_convergence` 通过。
4. **科学影响**：Ar I/Ar II 收敛首要阻塞确定为 Ar II→Ar I 低电荷复合数据；当前 ATM-01 C 级 RR/DR 相对 ADF11 ACD 高约 41 倍，可导致 Ar I/II 离子平衡和诊断线一个数量级偏移；FAC 校准表明 Ar I 4s 电离速率当前被低估约两个数量级，虽在参考 ne 下对总电荷分数影响有限，但对高亚稳态/高功率工况重要；53 态下 6 条关键 Ar I/II 线需 4p 层并在 52/53 态间稳定到 0.125%。
5. **已知问题与未运行项**：ADF11 有效系数是整体阶段量、不能拆分为态分辨；本次仅做整体缩放情景，尚未完成低电荷 ArII→ArI RR/DR/级联来源与独立审查；FAC 绝对单位仍依赖 ADF07 基态校准；无实验 E4–E6；未推送/未提交。
6. **接续计划**：优先解决 Ar II→Ar I 低电荷 RR/DR/级联数据与 ADF11 有效系数边界（双轨对照、不混算），补全 Ar I 4s/4p 绝对电离/亚稳态输运评估与 Ar II 主要诊断线/缺失 A 数据，之后推进实验验证与固定提交独立审查；不扩展 Ar III/Ar IV 高价收敛。接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research` 当前提交｜智能体或平台｜Ar I/II 复合/亚稳态数据实现/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/独立只读审查、`high`｜选择理由｜需核对 ADF11 有效系数与逐态复合边界、Ar I 4s 电离与层集收敛证据｜交付与验收｜复合预算闭合/不确定度、测试通过、无 Critical/Required、冻结契约不变。

## 2026-12-24 AKD-40 Ar II→Ar I 复合闭合：ADF11 与 NIFS Milne 约束

1. **改动**：新增 `scripts/run_akd40_recombination_closure.py`、`tests/test_akd40_recombination_closure.py`、报告 `docs/AKD_40_RECOMBINATION_CLOSURE_REPORT.zh.md`、跟踪摘要 `docs/AKD_40_RECOMBINATION_CLOSURE_SUMMARY.json`；聚焦 Ar I/Ar II，Ar III 仅闭合边界。
2. **能力**：ADF11 SCD/ACD stage 约定核验；NIFS 光吸收表 Milne 总通道 RR 代理（自旋约定 1.0/0.5 区间与 NIFS 阈值截断说明）；Te 依赖自洽 ADF11 复合校准（保持 TBR 配对、仅整体缩放 RR/DR，迭代至 <3e-13）与固定 2 eV 因子对照。
3. **命令与结果**：`python -m scripts.run_akd40_recombination_closure` → run `616f16fde107`（16.4 s）；ArI ground/SCD1=0.353、ArII ground/SCD2=0.758、模型总 ArII 有效电离/SCD2=4.63；Milne 2 eV RR=3.92e-20/1.96e-20 m3/s vs ACD stage1 6.80e-20 vs ATM-01 2.798e-18；Te=1/1.5/2/2.5/3 eV 因子 f_ar2=0.02499/0.02228/0.02430/0.04410/0.10915，f_ar3=0.3237/0.3332/0.3336/0.3876/0.6245；2 eV 分数 0.0113/0.8205/0.1682，关键 ArI/II 线最大相对变化 95–119.6%（2 eV 96.7%）；`pytest tests/test_akd40_recombination_closure.py tests/test_akd39_ar1_ar2_convergence.py -q` → 2 passed；Ruff/教材检查通过，图 `fig_akd40_recombination_closure` 通过。
4. **科学影响**：ADF11 有效系数与 NIFS Milne 代理在 Ar II→Ar I 复合量级上相互支持（约 1e-19 m3/s），而当前 ATM-01 C 级 RR/DR 高约 40–140 倍；复合温度形状也需 Te 依赖修正。Ar I/Ar II 电荷平衡与诊断线强度在复合数据闭合前不具备定量收敛资格；Ar II 激发态总电离与 SCD stage2 4.63 倍差异亦需复核。
5. **已知问题与未运行项**：ADF11 为阶段有效系数、不可拆为逐态；NIFS 为总光吸收代理、非部分光电离；尚无 ADF08/ADF09 或状态分辨低电荷 RR/DR/级联数据；未做实验 E4–E6；未提交/未推送；独立审查 pending。
6. **接续计划**：优先获取/理论计算 Ar II→Ar I 低电荷态分辨 RR/DR/级联数据（或经批准的双轨有效系数模型）并核验 Ar II 激发态电离与 SCD stage2 差异，同时继续 Ar I 4s/4p 绝对电离与 Ar II 诊断线映射；保持 `Te <= 2.0 eV` 保守域、不扩展高价；完成固定提交独立审查。接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research` 当前提交｜智能体或平台｜低电荷复合数据接入/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/独立只读审查、`high`｜选择理由｜需闭合低电荷 RR/DR/级联与 ArII 激发态电离边界｜交付与验收｜复合闭合证据、测试通过、无 Critical/Required、冻结契约不变。

## 2026-12-24 AKD-41 Ar II→Ar I 双分量复合与 Ar II 电离分解

1. **改动**：新增 `scripts/run_akd41_rr_dr_decomposition.py`、`tests/test_akd41_rr_dr_decomposition.py`、报告 `docs/AKD_41_RR_DR_DECOMPOSITION_REPORT.zh.md` 与跟踪摘要 `docs/AKD_41_RR_DR_DECOMPOSITION_SUMMARY.json`；继续 Ar I/Ar II 收敛、不改生产/冻结契约。
2. **能力**：NIFS 总光吸收 Milne RR（自旋约定 high/low）+ ADF11 ACD stage1 残差有效 DR 双分量迭代闭合；RR/DR 分配敏感性；Ar II 电离通量按基态/ADF07 4D4F/其他 profile 分解，并对 SCD stage2 定义口径进行说明。
3. **命令与结果**：`python -m scripts.run_akd41_rr_dr_decomposition` → run `762e389dc392`（16.4 s）；双分量 10 行，总有效失配 <6e-14，2 eV 分数 0.0113/0.8205/0.1682、关键线变化 96.7%；RR high/low 分数相对差 <8e-7、关键线差 <0.01%；Ar II 基态 1.497e-20 vs SCD2 1.974e-20（0.758），布居加权总有效 9.131e-20（4.63×），ADF07 4D/4F 占 82.43%、其他 17.57%；`pytest tests/test_akd41_rr_dr_decomposition.py -q` → 1 passed；Ruff/教材检查通过，图 `fig_akd41_rr_dr_decomposition` 通过。
4. **科学影响**：Ar I/Ar II 离子平衡/关键线强度由总有效复合尺度主导，RR/DR 内部分配影响很小；ADF11/NIFS 支持总复合约 1e-19–1e-18 量级而 ATM-01 C 级高约 40–140 倍；Ar II 电离通量 82% 来自 4D/4F 态但 SCD stage2 为基态有效定义，需一致口径独立复核，不能简单判为数据冲突。
5. **已知问题与未运行项**：无态分辨低电荷 RR/DR/级联数据；NIFS 为总吸收代理；ADF11 不可拆态；4D/4F ADF07 电离需 FAC/独立理论核对；未做实验 E4–E6；未提交/未推送；独立审查 pending。
6. **接续计划**：按 Ar I/Ar II 范围推进“总有效系数闭合 + 态分辨数据替换”双轨；优先低电荷 Ar II→Ar I RR/DR/级联与 Ar II 4D/4F 电离独立交叉，并继续 Ar I 4s/4p 绝对电离与 Ar II 诊断线数据；保持 `Te <= 2.0 eV` 保守域，不扩展高价；完成固定提交独立审查。接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research` 当前提交｜智能体或平台｜低电荷复合/能级电离交叉实现/独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/独立只读审查、`high`｜选择理由｜需闭合复合尺度与 ArII 4D/4F 电离口径并保持 Ar I/II 范围｜交付与验收｜复合/电离闭合证据、测试通过、无 Critical/Required、冻结契约不变。

## 2026-12-24 AKD-42 Ar II 4D/4F FAC 交叉、经典 Ar II 线映射与情景鲁棒性

1. **改动**：新增 `scripts/run_akd42_ar1_ar2_crosschecks.py`、`tests/test_akd42_ar1_ar2_crosschecks.py`、报告 `docs/AKD_42_AR1_AR2_CROSSCHECKS_REPORT.zh.md`、跟踪摘要 `docs/AKD_42_AR1_AR2_CROSSCHECKS_SUMMARY.json`；聚焦 Ar I/Ar II，不改生产/冻结契约。
2. **能力**：FAC Ar II large `.cir` 以 ADF07 基态逐 Te 标定并对 3d 4D/4F 低态做独立电离率/温度形状对照；经典 480.60/487.99 nm 空气-真空换算与 NIST 原始表/目标态身份核查；汇总 AKD-39/40/41 六情景的离子分数与线比鲁棒性矩阵。
3. **命令与结果**：`python -m scripts.run_akd42_ar1_ar2_crosschecks` → run `63dcec71a7c0`（14.6 s）；FAC/模型 2 eV 比 0.569–0.611（中位 0.593，8 态），归一化形状比 0.265–1.743；480.60 nm air→480.736 vac→`ArII:T24->ArII:T08` 完整，487.99 nm air→488.1226 vac（A=8.23e7）缺上态 4p 2D*5/2；鲁棒性 ArII 480.74/434.93 比值变化 2e-8、ArI 811.75/750.59 变化 13.7%、ArI/II/III 分数范围 30.7×/1.34×/4.02×；`pytest tests/test_akd42_ar1_ar2_crosschecks.py -q` → 1 passed；Ruff/教材检查通过。
4. **科学影响**：FAC 支持 Ar II 4D/4F 电离远高于基态的量级，但其大小（约 40% 偏低）与高 Te 形状（数倍差异）不确定度仍是 Ar II 有效电离/Ar III 边界核心；480.60 nm 诊断线已闭合，487.99 nm 缺失定位为缺少 4p 2D*5/2 目标态，不能以半态补丁替代；共享下态 Ar II 比值在原子速率总尺度情景中极稳健，绝对分数/ArI 线比则高度敏感。
5. **已知问题与未运行项**：FAC 绝对列仍依赖 ADF07 基态标定，4D/4F 映射为理论交叉非批准身份；ArII 4p 2D*5/2 等经典线上态尚未加入（缺碰撞/完整映射）；低电荷复合与 ArI 4s/4p 数据缺口仍在；无实验 E4–E6；未提交/未推送；独立审查 pending。
6. **接续计划**：下一轮优先建立 4D/4F FAC 理论不确定度区间并与 SCD stage2 按基态有效定义一致口径对照；审查 ArII 4p 2D*5/2 等经典线上态的完整数据与候选准入；继续 ArII→ArI 低电荷复合与 ArI 4s/4p 绝对电离；保持 Ar I/II 范围与 `Te <= 2.0 eV` 保守域，不扩展高价；完成固定提交独立审查。接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research` 当前提交｜智能体或平台｜ArII 4D/4F 理论交叉/候选能级准入/只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/独立只读审查、`high`｜选择理由｜需统一 FAC/ADF07/SCD 口径并保持 Ar I/II 范围｜交付与验收｜4D/4F 不确定度/经典线准入方案、测试通过、无 Critical/Required、冻结契约不变。

## 2026-12-24 AKD-43/44 Ar II 4D/4F FAC 情景与 487.99 nm 候选态仲裁

1. **改动**：新增 `scripts/run_akd43_ar2_4d4f_487p99.py`、`scripts/run_akd44_ar2_4p2d5p.py`、`tests/test_akd43_44_ar2_4d4f_487p99.py`、报告 `docs/AKD_43_44_AR2_4D4F_487P99_REPORT.zh.md`、跟踪摘要 `docs/AKD_43_AR2_4D4F_487P99_SUMMARY.json`、`docs/AKD_44_AR2_4P2D5P_SUMMARY.json`；53 态基线未改写。
2. **能力**：FAC ArII 4D/4F 全曲线替换情景（保持分支与 TBR 配对）传播到 Ar II 有效电离与 Ar III 边界；ADF04 重复身份 4p 2D*5/2 候选（index35 vs49）基于 E1 A/Upsilon 与 NIST 488.12 nm 线人工仲裁；54 态情景加入 `ArII:T34` 并生成 68 碰撞过程与 9 条 NIST 辐射线，预测 488.12/480.74 线比。
3. **命令与结果**：`python -m scripts.run_akd43_ar2_4d4f_487p99` → run `8737646e6a5f`（18.8 s）；`python -m scripts.run_akd44_ar2_4p2d5p` → run `626df8b3fa57`（18.9 s）；AKD43 FAC情景 ArII 有效电离比 0.357/0.571/0.731/0.784/0.869（Te=1/1.5/2/2.5/3），2 eV ArIII 0.04180→0.03088（-26.1%），关键线变化 2 eV 1.17%、3 eV 13.5%；ADF index35 A=8.79e7/Upsilon34.4 与 index49 A=4.26e5/Upsilon0.0176 对比 NIST A=8.23e7；AKD44 54态情景 T34 布居 3.86e-9、488.12 nm 辐亮度 5.14e-4 W m^-2 sr^-1、488.12/480.74=0.409、ArII 分数 +0.22%、关键线最大 6.3%；`pytest tests/test_akd43_44_ar2_4d4f_487p99.py -q` → 2 passed；Ruff/教材检查通过。
4. **科学影响**：4D/4F 的 FAC 理论不确定度显著影响 Ar II 有效电离与 Ar III 边界（2 eV ArIII -26%）但 Ar I/II 可见线直接影响较小；487.99 nm 缺失已通过 E1 A 值与 NIST 线证据定位为 ADF04 重复身份候选（index35）问题，并量化该线若纳入的诊断可见度（488.12/480.74≈0.41）；所有新态/映射仍未人工批准、不进入生产或 53 态基线。
5. **已知问题与未运行项**：T34 身份/能量差 0.565 eV 与碰撞数据待人工批准；4D/4F 映射为理论交叉非批准身份；低电荷 ArII→ArI 复合与 ArI 4s/4p 绝对电离缺口仍在；无实验 E4–E6；未提交/未推送；独立审查 pending。
6. **接续计划**：将 4D/4F FAC 不确定度纳入 AKD-35 不确定度传播与 AKD-37 诊断能力图；对 `ArII:T34` 开展人工审查并决定是否纳入 ArII 候选层集；继续低电荷复合/ ArI 4s4p 数据闭合；保持 Ar I/II 范围、`Te <= 2.0 eV` 保守域，不扩展高价；完成固定提交独立审查。接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research` 当前提交｜智能体或平台｜ArII 4D/4F 不确定度传播/T34 准入审查/只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/独立只读审查、`high`｜选择理由｜需闭合 4D/4F 理论不确定度与 487.99 nm 候选身份并保持 Ar I/II 范围｜交付与验收｜不确定度/候选准入证据、测试通过、无 Critical/Required、冻结契约不变。

## 2026-12-24 AKD-45/46 本轮 Ar I/Ar II 收敛收尾

1. **改动**：新增 `scripts/run_akd45_46_convergence_closure.py`、`tests/test_akd45_46_convergence_closure.py`、报告 `docs/AKD_45_46_CONVERGENCE_CLOSURE_REPORT.zh.md`、跟踪摘要 `docs/AKD_45_46_CONVERGENCE_CLOSURE_SUMMARY.json`；未改基线/生产/冻结契约。
2. **能力**：把 FAC 4D/4F 理论不确定度（2 eV 区间 0.5689–1.0）加入 AKD-35 相关80抽样，保持电离/TBR配对；生成13项 Ar I/Ar II 收敛验收矩阵与明确科学结论。
3. **命令与结果**：`python -m scripts.run_akd45_46_convergence_closure` → run `8ac4eb67f7aa`（15.3 s）；ArI/II/III 分数区间 [0.118,0.642]/[0.340,0.785]/[0.0108,0.1049]；ArII 480.74/434.93 比值半宽5.08e-5，ArI 811.75/750.59 半宽0.0347；验收矩阵含 CLOSED_PASS 1、CLOSED_CONDITIONAL 2、CLOSED_NUMERICAL_REVIEW 1、CLOSED_WITH_RANGES 1、CLOSED_INTERNAL 1、CONDITIONAL 2、PARTIAL 1、PARTIAL_OPEN 1、OPEN_BLOCKER 1、OPEN 1、OPEN_PENDING 1；`pytest tests/test_akd45_46_convergence_closure.py -q` → 1 passed；Ruff/教材检查通过。
4. **科学影响**：本轮完成 Ar I/Ar II 收敛验收矩阵：数值/辐射链闭合；关键线层集条件收敛（需4p、52/53态差0.125%）；但物理布居/绝对强度未收敛，主因低电荷 ArII→ArI 复合（40–140×）与 ArII 4D/4F 激发态电离（82.4%通量）不确定度；诊断能力与不确定度区间仅条件性，不能在复合/4D4F未闭合前用于定量生产/实验宣称。
5. **已知问题与未运行项**：低电荷态分辨 RR/DR/级联数据缺失；ADF11不可拆态；4D/4F FAC绝对单位需独立验证；ArII:T34与T11/487.99 nm等需人工批准；无实验 E4–E6；本轮工作树改动未提交/未推送；独立审查 pending。
6. **接续计划**：待下一轮获取/计算低电荷态分辨 ArII→ArI RR/DR/级联数据与 ArII 4D/4F 独立理论口径；人工审查 T34 完整数据与 Ar I 4s/4p 绝对电离；在 `Te <= 2.0 eV` 保守区开展实验验证准备；固定提交独立审查后由负责人决定提交/推送。接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research` 当前提交｜智能体或平台｜低电荷复合数据/4D4F 理论/只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/独立只读审查、`high`｜选择理由｜本轮已明确收敛阻塞，突破需数据或人工审查｜交付与验收｜阻塞缓解证据、测试通过、无 Critical/Required、冻结契约不变。

## 2026-12-24 AKD-47—56 Ar I/Ar II CR 物理闭环专项

1. **改动**：新增统一模型 `scripts/ar_i_ii_cr_model.py`、主脚本 `scripts/run_akd47_56_unified_closure.py`、测试 `tests/test_akd47_56_unified_closure.py`、报告 `docs/AKD_47_56_UNIFIED_CLOSURE_REPORT.zh.md` 与跟踪摘要 `docs/AKD_47_56_UNIFIED_CLOSURE_SUMMARY.json`；未改生产/冻结契约。
2. **能力**：统一 Ar I/Ar II 研究模型 API（固定 ne/准中性稳态、分段 expm 瞬态含投影前误差、能量/光子线表、仪器卷积连续谱、重组/电离情景分离）；过程覆盖矩阵、ADF11有效路线双轨对照、Ar I/II 电离审计、网络准入审计、独立 Boltzmann/Saha/守恒/瞬态/能级/不确定性验证；修复 AKD-53 不确定性传播。
3. **命令与结果**：`python -m scripts.run_akd47_56_unified_closure` → run `183e3132f734`（20.2 s）；参考2 eV显式候选0.34709/0.61111/0.04180、ADF11校准0.01132/0.82047/0.16821、FAC4D4F0.35104/0.61807/0.03088、QN0.34692/0.61082/0.04227；ADF11有效阶段路线0.00464/0.95312/0.04224；AKD53修正半宽 ArI/II/III 0.573/0.305/1.170、ArII比值0.223；ArII52/53关键线最大差≤0.50%；瞬态步长差~3e-7；300–900 nm谱误差4.77e-7；14项验证矩阵7 PASS、1 FAIL/CONDITIONAL、1 OPEN_DISAGREEMENT、其余条件/开放项；`pytest tests/test_akd47_56_unified_closure.py -q` → 2 passed；Ruff/教材通过。
4. **科学影响**：形成可独立调用的 Ar I/Ar II 研究级 CR 模型与完整验证入口；明确数学/数值闭环已闭合，但数据闭环未闭合（低电荷 ArII→ArI 复合、ArII 4D/4F/ArI 4s 电离缺口），物理可信度条件受限，ArIII 仅闭合边界；不确定性区间与结构性情景分离，ArII 480.74/434.93 线比较稳健，绝对布居/强度不可作生产结论。
5. **已知问题与未运行项**：无低电荷态分辨 RR/DR/级联数据；ADF11不可拆态；4D/4F FAC绝对单位需独立验证；ArI 4s/4p亚稳态绝对电离不足；ArII:T34 4p2D*5/2待人工批准；无 E4–E6实验；独立审查 pending；工作树改动未提交/未推送。
6. **接续计划**：优先获取/计算低电荷态分辨 ArII→ArI 复合与 ArII 4D/4F/ArI 4s4p 电离数据或经批准双轨模型；人工审查 ArII:T34 与经典线；在条件适用域内验证统一模型并做固定提交独立只读审查；由负责人决定提交/推送。接手建议：任务与起始提交｜本地研究分支 `codex/ar-cr-full-v1-research` 当前提交｜智能体或平台｜低电荷复合数据接入/统一模型独立只读审查（备选 DeepSeek/Antigravity，账号可用性待核实）｜具体模型名或 ID｜平台核实｜工作模式与推理档｜可写实现/独立只读审查、`high`｜选择理由｜闭环已在数学/数值层成立，物理突破依赖缺失数据与人工批准｜交付与验收｜数据/审查闭环证据、测试通过、无 Critical/Required、冻结契约不变。

## 2026-12-24 ADH-01—08 Atomic Data Hub v1.0 实施与验收

1. **改动**：新增 `src/arspectwin/atomic/data_hub/`（models/registry/adapters/catalog/quality/fac_backend/gaps/dataset_builder/workbench/__main__）、`scripts/run_adh01_08_atomic_data_hub.py`、`tests/test_adh_atomic_data_hub.py`、报告 `docs/ADH_01_08_ATOMIC_DATA_HUB_REPORT.zh.md`、跟踪摘要 `docs/ADH_01_08_ATOMIC_DATA_HUB_SUMMARY.json` 与目录元数据快照 `docs/ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json`；同步 TASKS/plan/todo。未改生产/冻结契约、未移动冻结产物。
2. **能力**：轻量目录/质量门/适配器/FAC 受控后端/缺口分析/版本化数据集构建/CLI；24 条资产元数据可查询；基线 53 态数据与光谱可复现；真实 FAC 任务可生成、执行、解析并进入研究候选与 CR 情景；DR/级联等不支持能力显式记录。
3. **命令与结果**：`PYTHONPATH=. .venv/Scripts/python.exe scripts/run_adh01_08_atomic_data_hub.py --force-fac --timeout-s 300` → run `ca800225ad2b`，63.4 s；链 A PASS（53 levels/122 transitions/1368 kinetic=1490；布居差 5.61e-10；谱差 4.77e-7）；链 B COMPLETED（121 levels；504 blocks 匹配；最大速率差 1.96e-4；候选 CR 分数 0.35104/0.61807/0.03088）；链 C PARTIAL_PILOT（RR 2.1955e-19 m3/s；ADF11 6.799e-20，3.23×；NIFS 1.959—3.919e-20，5.60—11.21×）。`pytest tests/test_adh_atomic_data_hub.py tests/test_akd47_56_unified_closure.py -q`：9 passed；Ruff 通过；mypy data_hub 通过；verify_textbook 通过。
4. **科学影响**：数据接入/质量/缺口/数据集链路形成可运行闭环，所有新增 FAC 数据仍为研究候选、`production_admission=false`；链 B 复现已确认受控 FAC 结果可重复且 4D/4F CR 情景与 AKD-43 一致（最大分数差 4.24e-9）；链 C 证明当前 FAC RR 只能作为部分试点，绝对值高于 ADF11/NIFS 参考且缺 DR/级联/高束缚态/低能外推限制，不能宣称复合数据已闭合。
5. **已知问题与未运行项**：ArII→ArI DR/级联仍无来源与 `DRTable`；FAC `.cir` 绝对速率单位/状态映射未获人工批准；FAC RR 基态阈值 14.525/14.707 eV 与 NIST 15.7596 eV 差异约 8%；ArI 4s/4p FAC 配置已生成但未执行；ArII:T34 待人工批准；无 E4—E6 实验数据；独立审查 pending；`data/catalog/` 与 FAC/运行产物为本地未跟踪；未提交/未推送。
6. **接续计划**：先固定提交（包含 ADH 与 AKD-47—56 改动）并执行全新只读独立审查（绑定 commit 与 run `ca800225ad2b`）；再决定是否申请/计算更低阈值网格、无 DR/级联的补全路径及 ArII 4D/4F/ArI 4s/4p 绝对单位独立核验；保持 `production_admission=false`、`EXP-AR-v1.0.0` PAUSED/BLOCKED、layer D BLOCKED，不扩展高价离子。**接手建议**：任务与起始提交=当前 `codex/ar-cr-full-v1-research`（HEAD `092ba90` + 本轮未提交 AKD-47—56/ADH 改动）｜智能体或平台=新只读会话（建议 DeepSeek 或 Antigravity；账号可用性未核实）｜模型名/ID=推荐高推理档独立审查模型，实际模型 ID 由接手者核实（本会话未暴露）｜工作模式与推理档=独立只读审查，high｜选择理由=涉及数据许可/质量门/研究模型口径，需与实现分离；交付与验收=按固定提交与 run ID 核对三条验收链、质量门状态、数据闭环 NOT CLOSED 结论与无伪造执行声明，输出审查缺口后再由用户决定提交/合并。

## 2026-12-24 ADH-09 Ar I 4s/4p 缺口跟验

1. **改动**：新增 `scripts/run_adh09_ar1_4s4p_fac_followup.py`、报告第 8 节与 `docs/ADH_09_AR1_4S4P_FAC_FOLLOWUP_SUMMARY.json`；目录元数据快照更新为 25 条（新增 `fac_adh_ar1_4s4p_ionization`）；基线/生产/冻结契约未改。
2. **能力**：对 ADH 预生成 Ar I 4s/4p 受控 FAC 任务执行真实 WSL 计算，解析 17 levels/27 blocks，显式映射 Ar I 4s 四态，与既有 large 配置及 ADF07 基态校准对照，并将 FAC 4s 电离替换进入 CR 情景；4p 映射未解决时保持原始候选不静默映射。
3. **命令与结果**：`PYTHONPATH=. .venv/Scripts/python.exe scripts/run_adh09_ar1_4s4p_fac_followup.py --force-fac --timeout-s 300` → run `2fa85ef3cacc`，18.4 s，退出码 0、`cached_reuse=false`；17 levels 与 AKD-33 55 levels 共同键最大能量差 0.1755 eV；27 共同 blocks 中位速率差 15.94%；校准 4s/profile C 比 56.85–132.02；2 eV 分数 0.34709/0.61111/0.04180→0.34592/0.61220/0.04187（最大变化 1.17e-3），ArI 811.75/750.59 线比 1.54567→1.54349；候选 pending_verification/C_candidate；`pytest tests/test_adh_atomic_data_hub.py tests/test_akd47_56_unified_closure.py -q`：10 passed；Ruff/mypy/教材通过。
4. **科学影响**：新受控 FAC 任务复现 Ar I 4s 映射与数量级（较 AKD-39 旧 large 配置略低）；参考密度下 4s 电离变化对总分数影响小（2 eV 约 0.1%），与高亚稳态才是主要风险的判断一致；基线不因此改变。
5. **已知问题与未运行项**：Ar I 4p 映射未解决；绝对 `.cir` 单位未批准；结构小于 AKD-33 large（中位速率差约 16%、最大 24.7），不得宣称逐字节复现；高亚稳态输运/淬灭未建；无 E4–E6；独立审查 pending；未提交/未推送。
6. **接续计划**：优先解决 Ar I 4p 能级映射与绝对单位/独立理论核对，补充高亚稳态工况敏感性；整理待提交改动后按固定提交执行独立只读审查并由负责人决定提交/推送。接手建议：任务与起始提交=当前本地研究分支未提交工作树（HEAD `092ba90`）｜智能体或平台=新只读会话（建议 DeepSeek/Antigravity，账号可用性未核实）｜模型名/ID=高推理独立审查模型，实际 ID 由接手者核实｜工作模式与推理档=独立只读审查、high｜选择理由=涉及 Ar I 4p 映射与绝对单位批准判断，需独立复核｜交付与验收=固定提交与 run `2fa85ef3cacc` 核对 ADH-09/ADH-01—08 结论、测试与冻结契约未变，输出缺口后由用户决定提交/合并。

## 2026-12-24 ADH-10 Kunze 附录 B.1 资源核查与轻量数据管理

1. **改动**：新增 `data/manifests/adh10_book_atomic_data_resources_v1.0.0.yaml`、`src/arspectwin/atomic/data_hub/resources.py`、Workbench/CLI 外部资源查询与缺口资源候选、`scripts/run_adh10_book_resource_audit.py`、报告 `docs/ADH_10_BOOK_ATOMIC_DATA_RESOURCES_REPORT.zh.md`、摘要/快照与 `tests/test_adh10_book_resources.py`；未复制/跟踪书籍正文，未改生产/冻结契约。
2. **能力**：ResourceCatalog 离线校验与查询 9 个资源（按访问状态、接入状态、类别），自动校验关联本地资产存在性，并把 NIST/NIFS/OPEN-ADAS/IAEA AMDIS/BIBL/ADS 映射到固定缺口；CLI `resources` 可查询。
3. **命令与结果**：`PYTHONPATH=. .venv/Scripts/python.exe scripts/run_adh10_book_resource_audit.py` → run `380a4a879fe9`（0.19 s）；9 资源中 reachable=6、restricted=1、access_blocked=1、unavailable=1；已有本地资产关联 13 个 ID（缺失 0）；本轮新增数值数据 0。`pytest tests/test_adh10_book_resources.py tests/test_adh_atomic_data_hub.py tests/test_akd47_56_unified_closure.py -q` → 13 passed；Ruff、mypy data_hub、verify_textbook 通过。
4. **科学影响**：完成书籍附录公共资源入口与许可边界盘点；NIST/NIFS/OPEN-ADAS 已有链路继续作为主来源，NIFS/IAEA AMDIS 明确为 Ar II→Ar I 复合与电离缺口的下一步候选；Stark-B 为 Ar 线宽验证受限候选；ADS/SciX 与 BIBL 仅文献溯源，不混入数值数据集。
5. **已知问题与未运行项**：IAEA AMDIS 当前 403（需人工浏览器复核）；Stark-B 受限至 2027-01-04；Plasma Gate 502；NIFS 仅光吸收表已本地接入，碰撞/复合表尚未检索接入；未下载任何受限/版权数据；独立审查 pending；未提交/未推送。
6. **接续计划**：人工浏览器核查 IAEA AMDIS 许可与 Ar 数据；在许可范围内检索 NIFS 复合/电离表与 OPEN-ADAS 是否已有态分辨数据（不重复申请）；Stark-B 解禁后再评估 Ar I/II 展宽参数；所有新数据仍走 Registry→Adapter→Quality Gate→研究候选。接手建议：任务与起始提交=当前本地研究分支未提交工作树（HEAD `092ba90`）｜智能体或平台=新只读会话（建议 DeepSeek/Antigravity，账号可用性未核实）｜模型名/ID=高推理审查/数据接入模型，实际 ID 由接手者核实｜工作模式与推理档=独立只读审查或受限数据人工核查、high｜选择理由=涉及第三方资源许可与人工浏览器访问边界｜交付与验收=固定提交与 run `380a4a879fe9` 核对 9 项资源状态与未绕过访问控制，再决定数据获取或提交/合并。

## 2026-12-24 ADH-11 NIFS 公开 Ar 截面检索与 Data Hub 扩展

1. **改动**：新增本地公开原始数据清单 `data/manifests/nifs_aladdin_ar_20261224.yaml`、`data/manifests/nifs_ieej_ar_20261224.yaml`，Registry 2 个原始资产，`nifs_adapters.py` 适配器，派生候选归一化速率表，`scripts/run_adh11_nifs_data_retrieval.py`、测试 `tests/test_adh11_nifs_data_retrieval.py`、报告与摘要/目录快照；NIFS 外部资源清单关联更新；原始数据仅本地不跟踪。
2. **能力**：Data Hub 可注册/解析/质量门检查 ALADDIN HTML 截面表与 IEEJ 过程块，支持 cm²/10^-16 cm²→m² 换算、阈值/网格/非负/身份校验、Maxwell 积分速率候选生成与目录查询；外部资源候选与缺口映射持续维护。
3. **命令与结果**：`PYTHONPATH=. .venv/Scripts/python.exe scripts/run_adh11_nifs_data_retrieval.py` → run `532feb9ea812`（0.23 s）；catalog=28；2 eV 比值 ALADDIN ArI/ADF07=3.55、ALADDIN ArII/ADF07=2.79、IEEJ ArI/ADF07=1.92、IEEJ/ALADDIN=0.54；`run_adh10` 刷新后资源关联 ID=15；`pytest ... -q` → 15 passed；Ruff、mypy data_hub、verify_textbook 通过。
4. **科学影响**：首次把公开独立评估/编译的 Ar 基态电离截面真实接入 Data Hub 并量化来源离散度（2 eV 约 2–4 倍差异，低温 Ar II 差异更大）；确认现有 ADF07 基态锚点存在显著来源不一致，支持仅作研究情景/人工审查后再决定是否入 CR，不能宣称电离/复合闭合。
5. **已知问题与未运行项**：ALADDIN 仅基态、IEEJ 激发分组未态分辨；NIFS 新 Rails AMDIS REC 检索 POST 返回 Data Not Found/bad argument，需人工浏览器/注册核查；IAEA AMDIS 403、Stark-B 受限至 2027-01-04、Plasma Gate 502 未变化；未新增受限数据；无 E4–E6 实验；独立审查 pending；未提交/未推送。
6. **接续计划**：人工浏览器核查 NIFS 新 AMDIS REC/ION 与 IAEA AMDIS 许可并尝试获取 Ar II→Ar I 复合/重组数据；在许可范围内检查 OPEN-ADAS 态分辨数据（不重复申请）；决定是否将 ALADDIN/IEEJ 作为独立来源情景纳入验证（需人工批准）；所有新数据走 Registry→Adapter→Quality Gate→候选。接手建议：任务与起始提交=当前本地研究分支未提交工作树（HEAD `092ba90`）｜智能体或平台=新只读会话（建议 DeepSeek/Antigravity，账号可用性未核实）｜模型名/ID=高推理数据审查模型，实际 ID 由接手者核实｜工作模式与推理档=独立只读审查/受限资源人工核查、high｜选择理由=涉及公开数据来源离散度与第三方许可访问边界｜交付与验收=固定提交与 run `532feb9ea812` 核对 28 条目录、交叉核验与不绕过访问控制，决定提交/合并。

## 2026-12-24 ADH-12 公开来源电离情景与 Data Hub 状态查询

1. **改动**：新增 `DataWorkbench.status()` 与 CLI `status`、`scripts/run_adh12_ionization_source_scenarios.py`、摘要/报告与 `tests/test_adh12_ionization_source_scenarios.py`；基线/生产/冻结契约未改。
2. **能力**：一条命令查看 Data Hub 资产/质量/外部资源/缺口/闭环状态；使用 ADH-11 接入的 ALADDIN/IEEJ 基态截面生成显式来源情景，检验来源差异对 CR 布居/线比影响，不写回基线。
3. **命令与结果**：`PYTHONPATH=. .venv/Scripts/python.exe scripts/run_adh12_ionization_source_scenarios.py` → run `62c8ed0f57ac`（14.1 s）；6 情景残差 `<1e-12`；2 eV ALADDIN ArI 情景 ArI/II/III=0.13038/0.81395/0.05567（最大变化 0.21671），IEEJ ArI=0.21722/0.73266/0.05011（0.12987），ArII 基态 ALADDIN ArIII=0.04980；ArII 480.74/434.93 线比保持 0.55642；`pytest ... -q` 17 passed；Ruff/mypy/教材通过。
4. **科学影响**：基态电离来源离散度（ALADDIN/ADF07 3.55×、IEEJ/ADF07 1.92×）已足以使 Ar I 分数改变 0.13–0.22，显著改变离子平衡；共享下态 Ar II 线比稳健；证明在来源差异裁决前不能宣称物理布居/绝对强度收敛，也不能替换基线。
5. **已知问题与未运行项**：仅基态情景，无激发态/复合闭合；ALADDIN/IEEJ 仍 pending_verification；NIFS 新 AMDIS REC 检索失败/IAEA AMDIS 403/Stark-B 受限未变；独立审查 pending；本轮新改动未提交未推送。
6. **接续计划**：人工审查基态来源差异与 ADH-12 情景；人工浏览器核查 NIFS/IAEA 复合数据并尝试查找 Ar II→Ar I 态分辨数据；解决 Ar I 4p 映射/FAC 绝对单位；固定提交后执行全新只读独立审查。接手建议：任务与起始提交=当前研究分支（HEAD `2f51464` + ADH-12 未提交改动）｜智能体或平台=新只读会话（建议 DeepSeek/Antigravity，账号可用性未核实）｜模型名/ID=高推理审查模型，实际 ID 由接手者核实｜工作模式与推理档=独立只读审查/受限资源人工核查、high｜选择理由=涉及公开数据来源离散度与基线是否变更的人工决策｜交付与验收=核对 run `62c8ed0f57ac`、状态查询、来源差异影响与不替换基线声明，再决定提交/合并。

## 2026-12-24 PR #59 CI 收口与架构修复

1. **改动**：迁移数据集求解适配器到 `arspectwin.kinetics.atomic_dataset_solver`；拆分 `data_hub/records.py` 破除适配器环；抽取 `data_hub/cross_section_rates.py` 公共 Maxwell 积分；适配器复用 `fac_backend` 的 FAC 解析函数；更新 ADH 运行脚本与报告。
2. **能力**：保持 Data Hub 与 CR 求解器复用契约，同时满足项目 L0–L6 分层与无循环依赖守卫；不改变物理结果或基线。
3. **命令与结果**：`python -m scripts.check_architecture_compliance` → 19 项全部通过；`python -m scripts.audit_package_imports --check` → 通过；定向 ADH 测试 17 passed；Ruff、mypy、verify_textbook 通过（全量 CI 等价测试运行后确认）。
4. **科学影响**：无物理结果变更；仅模块边界与共享算法整理，`production_admission=false`、`contract_v2.py` 指纹不变。
5. **已知问题与未运行项**：等待全量覆盖测试结果与 CI 重跑；独立审查未完成；`data/catalog/` 与原始数据仍本地未跟踪。
6. **接续计划**：全量测试通过后提交 ADH-12+CI 修复、推送并更新 PR #59；待 CI 全绿后按负责人指令合并，随后记录合并状态并做收口验证。

## 2026-12-24 ADH-13 纸质/文献补齐轮次

1. **改动**：新增 `data/manifests/adh13_literature_resources_v1.0.0.yaml`、`data/manifests/ochkin_table5p3_ar1_20261224.yaml`、本地 transcription CSV（未跟踪）；新增 `literature.py`、`literature_adapters.py`、Source Registry 纸质资产、Workbench/CLI `literature` 与 status 文献汇总、`scripts/run_adh13_literature_backfill.py`、测试/报告/摘要；目录 28→29。
2. **能力**：Data Hub 可登记/查询纸质书、扫描报告、数据库/门户与经典印刷汇编，保留本地哈希与许可边界；可读取纸质表格转录并与 NIST 交叉核验，输出匹配率与差异，不污染基线。
3. **命令与结果**：`PYTHONPATH=. .venv/Scripts/python.exe scripts/run_adh13_literature_backfill.py` → run `f755a78d31a2`；13 行 Ar I 表 11 行匹配 NIST、2 行拓扑外未匹配；A 差中位 3.23%/最大 28.6%；波长差 +0.192–0.250 nm；NIFS-DATA 5 份报告本地扫描件无文本层，未解析；`pytest ... -q` → 21 passed；架构 19/19、Ruff/mypy/教材通过。
4. **科学影响**：验证了“纸质文献可作为交叉核验和线索来源，但旧/舍入 A 值不能替代当前 NIST ASD”；NIFS-DATA-072/054 为复合与激发态电离缺口提供下一步 OCR/文献线索；本轮没有新增可用于闭合 Ar II→Ar I 复合或 4D/4F/4s4p 电离的数值数据，缺口结论不变。
5. **已知问题与未运行项**：NIFS-DATA 报告为扫描图像，需 OCR/人工核对；纸质转录为本地版权受限材料，不入库不再分发；HITRAN/MSU/Wiley Appendix H 未下载数值（Wiley 旧链接仅跳转商店）；独立审查 pending；分支改动未提交/未推送。
6. **接续计划**：对 NIFS-DATA-072/054 做人工/OCR 选页提取并回写候选（需单位/页码/双重校验）；继续检索开放态分辨复合数据；人工审查纸质候选与来源差异后再决定是否提交/推送。接手建议：任务与起始提交=分支 `codex/adh13-literature-backfill`（基于 main `207dbd0`，当前改动未提交）｜智能体或平台=新只读会话（建议 DeepSeek/Antigravity，账号可用性未核实）｜模型名/ID=高推理文献数字化/审查模型，实际 ID 由接手者核实｜工作模式与推理档=人工/OCR 提取与独立只读审查、high｜选择理由=涉及版权材料本地转录、旧印刷值与 NIST 差异判断｜交付与验收=核对 run `f755a78d31a2`、21 passed、扫描报告未伪造数值、缺口状态不变后再决定提交/合并。

## 2026-12-25 ADH-13—15 + AKD-57—66 过夜闭环收尾

- 改动：完成 ADH-13—15 数据集绑定/FAC 可追溯复算/科学质量门与 AKD-57—66 全部脚本、摘要、验收矩阵、最终报告和 `tests/test_adh13_15_akd57_66.py`；新增 `models.user_energy_grid_eV` 与 FAC RR 网格修复。
- 能力：可分来源装配真实 CR 数据集并过科学质量门；FAC 自定义网格 RR 与分级组态收敛检查；DR/AI 接口与 CRM 支化探针；多源电离/复合/级联对比；4s/4p 与 4D/4F 映射、绝对单位与基组收敛；四套可追溯数据集与多条件固定 ne/准中性/瞬态 CR、谱线守恒和配对不确定度传播。
- 命令与结果：`.venv/Scripts/python.exe -m ruff check .` 全通过；`python -m mypy src backend` 525 文件通过；定向 pytest 31 passed；`python -m arspectwin.verify` 全栈通过；`python docs/textbook/verify_textbook.py` 通过；`python -m scripts.check_architecture_compliance` 19/19，`audit_package_imports --check` 通过（`docs/reports` 已还原）。本地运行 ID：`f29e36f4287e`、`81f3413e301b`、`01bb1c4e4766`、`18db350073f6`、`d335118d3184`、`ff1562ae019a`、`ad706ecc6d03`、`6cf018e6eb3b`、`85aab9a1da44`、`ecaaee1541f8`、`f73e8d07f8bd`、`7cc4c031526c`、`7ea6bdcf33b3`。
- 科学影响：推荐研究候选在 2 eV 下 Ar III 分数由 0.041797 变为 0.039174（-6.28%），可见总辐亮度 +0.277%；FAC tier4 RR 1.4538e-19 相对 ADF11 ACD 2.138 倍但仍未收敛；T34 仍为候选且缺少入射辐射通道；结构/随机不确定度显示来源差异仍主导绝对布局。
- 已知问题与未运行项：Rydberg n>=7 外推、低能 DR、40+40 缺口、4p 2D*/2P* 完整网络、Ar III 高离子边界、实验数据与独立审查均未闭合；未做生产/冻结契约修改，未做实验标定。
- 接续计划：接手建议｜起始提交 `dce84f1`｜平台 Codex 或 Antigravity 独立只读会话｜模型 ID 由接手者核实（备选可用 DeepSeek 只读审查）｜模式：固定提交只读审查，推理档以平台可用为准｜选择理由：最终交付前必须完成不受本轮上下文影响的独立审查并绑定运行 ID｜交付与验收：只读审查报告绑定 `dce84f1` 与上述运行 ID，逐项核对质量门/数据来源/守恒/未闭合声明；若需修复，另开修复提交并重算受影响结果，不自动标记 reviewed。

## 2026-12-25 AKD-67—68 阶段目标补充推进

- 改动：新增 `scripts/run_akd67_rr_rydberg_tail.py`、`docs/AKD_67_RR_RYDBERG_TAIL_SUMMARY.json`、`scripts/run_akd68_dense_ci_grid.py`、`docs/AKD_68_DENSE_CI_GRID_SUMMARY.json`，并把 AKD-67/68 结果补充到最终报告与回归测试。
- 能力：FAC RR 扩展至 n<=10 并量化 Rydberg 尾部收敛趋势；FAC CI 自定义 32 点密集电子能量网格，能够分辨打印截面与内部速率差异并量化网格分辨率影响。
- 命令与结果：AKD-67 运行 `1e5b0f3b3d70`：tier8 2 eV = `2.0774e-19 m^3 s^-1`，最后一步 +8.29%，未收敛；AKD-68 运行 `690a4a7eafd6`：密集网格打印积分/内部速率中位比 Ar I 0.996、Ar II 0.995，Ar II 内部速率比默认高 12.2–13.1%。`ruff check .` 通过；`pytest tests/test_adh13_15_akd57_66.py -q` 6 passed；架构 19/19、包导入边界、`verify_textbook.py` 通过。
- 科学影响：进一步证明 AKD-57 n<=6 结果只是开边界下界，n<=10 下 FAC RR/ADF11 ACD 仍约 3.05 倍；发现 Ar II 4D/4F 默认 CI 网格在近阈值偏粗（2 eV 速率 +12–13%），使 AKD-62 的网格系统不确定度显式化。
- 已知问题与未运行项：n>=11 Rydberg 尾部、低能 DR、40+40 缺口、4p 2D*/2P* 与 T34 完整通道、实验 E4–E6、独立审查仍开放；未做生产准入与冻结契约修改。
- 接续计划：接手建议｜起始提交 `3370712` 之上的 AKD-67/68 提交｜平台新只读会话｜模型 ID 由接手者核实（备选 DeepSeek/Codex）｜工作模式：独立只读审查与后续科学计算规划｜选择理由：先复核新增网格/尾部结论，再推进许可数据和 n>=11 尾部/低能 DR｜交付与验收：绑定固定提交与运行 ID 的审查记录，确认所有研究边界和未闭合声明未被夸大。

## 2026-12-25 AKD-69—80 第二轮过夜收尾

- 改动：新增 AKD-69—80 脚本/摘要/最终报告与 `tests/test_akd69_80_second_overnight.py`；通过 Atomic Data Hub 生成 5 套新研究数据集 A—E 及逐过程 provenance。
- 能力：完成 RR 物理定义/单位/Milne/零值积分核验、n≤15+4f/5f 尾部扩展、态分辨 RR 替换进入 CR、低能 DR 多组态探针、NIFS-054/072 OCR 证据化、ADF07 来源仲裁、密集网格电离接入与配对 TBR、5 数据集多工况 CR、全波段/可见波段分开报告。
- 命令与结果：Ruff 全库通过；mypy 525 文件通过；定向 `pytest tests/test_akd69_80_second_overnight.py tests/test_adh13_15_akd57_66.py -q` 11 passed；verify_textbook、架构 19/19、导入边界通过。运行 ID：`f6b01cad0b4b`、`81f063a79fe0`、`3a6226e7f0a7`、`a91296b7452b`、`f43c2efc5f46`、`39359e3d4d13`、`f7f6e7bd0b02`、`e8c1ae21ef74`、`63e1a03b3121`、`ccd1785f215c`、`033759c8aaa9`。
- 科学影响：新 FAC 态分辨 RR 为下界候选，2 eV Ar I 0.34709→0.07418、Ar II 0.61111→0.86600、Ar III 0.04180→0.05982，复合通量 -78.6%、可见辐亮度 +38.9%；密集电离使 Ar III +0.96%；RR/DR 未闭合，E 情景为结构边界。
- 已知问题与未运行项：n≥16/high-l Rydberg 尾部未收敛（n≤12→15 +27.4%）；低能 DR 无可靠候选；OCR 无可信数值表；40+40 与 4p/T34 通道未闭合；无 E4–E6 实验与正式独立审查。
- 接续计划：接手建议｜起始提交 `6b1b389`｜新只读会话（模型 ID 由接手者核实）｜模式：固定提交只读复审 + 后续 n≥16/nf/high-l FAC 与许可 DR 数据检索｜选择理由：先完成正式独立复审，再推进尾部收敛与缺失通道｜交付与验收：绑定提交/运行 ID 的审查记录与重算结果，禁止自动标记 reviewed。


## 2026-12-25 AKD-81—92 第三轮过夜：高 Rydberg 级联/再电离与多工况收口

1. **改动**：新增 `scripts/run_akd81_rr_convergence.py` 至 `scripts/run_akd92_third_round_acceptance.py`、摘要 `docs/AKD_81_...json` 至 `docs/AKD_92_...json`、最终报告 `docs/AKD_92_THIRD_ROUND_REPORT.zh.md` 与独立物理基准 `tests/test_akd81_92_physics_benchmarks.py`；本地 FAC 计算产物保存在 `outputs/`（未跟踪），受限原始数据本地备份清单位于 AKD-92 运行目录，未提交。
2. **能力**：完成 FAC RR n=16/20 与 f/g 扩展、A（140 能级）高 Rydberg 显式级联/碰撞/再电离扩展 CR 候选、QSSA 有效复合对比、FAC 阈值偏移分解与校准、双精细结构父态 DR 共振探针（修复 CRM 电荷告警，15 组态含高 n 双激发系列）、基态电离源差异分解、Ar II 12 个关键态完整网络、40+40 缺口审计/修复、A—E 统一 Hub 数据集、多工况/瞬态/时间积分谱、逐态非负与独立过程通量闭合验收。
3. **命令与结果**：`python -m pytest tests/test_akd81_92_physics_benchmarks.py tests/test_akd69_80_second_overnight.py tests/test_adh13_15_akd57_66.py -q` → 17 passed；`python -m ruff check ...` 全部新增脚本与测试通过；`python -m mypy src backend` → 525 files 无问题；`python -m scripts.run_akd66_repo_checks` 在固定分支通过（产物提交后更新）；运行 ID：`38c857e351be`、`22033c0442b0`、`24396f2fd3da`、`11d42e95d143`、`8256d14d152d`、`99ffd6769a60`、`eb836e562c35`、`09340b88897b`、`4442ac8b8e92`、`43e4a72f3a1a`、`b759295313b7`、`a79f41397ce5`；实现提交 `b28868e`。
4. **科学影响**：最小交付的高 Rydberg 扩展 CR 候选（AKD-82）在 2 eV 下把 ArI/ArII/ArIII 从基线 0.34709/0.61111/0.04180 推到 0.08884/0.85283/0.05833；高态总布居分数约 8.52e-8，级联到低态通量约 1.47e18 m-3 s-1、再电离约 9.12e15 m-3 s-1；RR 高 n 尾部仍未收敛（n≤16→20 2 eV +39.6%，温度步最大 56.9%）；低能 DR 在 4.5 eV 以下仍无记录（受限负边界，非零 DR 声明）；A—E 五套数据集与因子分离、QSSA 误差与完整误差预算均已记录。
5. **已知问题与未运行项**：FAC 4g/5g 未生成显式结构能级；高 n 储层为透明情景边界；RR 尾部/高 l 未收敛；低能 DR 无可靠候选且 C 数据集保持 0 新 DR；无 E4–E6 实验数据、无生产准入；独立只读审查尚待在最终固定提交上执行；`data/catalog/` 仍为既有未跟踪本地目录。
6. **接续计划**：继续在同一研究分支完成固定提交的独立只读复审并处理问题；优先推进 n>20/更高 l 与储层逐态化、CRM 外部许可低能 DR 文献/实验数据、FAC g 轨道支持排查；所有新数值仍需经 Hub、质量门和降级声明，不把研究候选或情景边界当作生产/实验闭合。


## 2026-12-25 AKD-92 独立只读审查修正记录

- 审查：固定提交 `9af5dd5` 全新只读子代理结论 `PASS_WITH_ISSUES`（无 Critical，6 项 Required）；脚本未自动标记 reviewed。
- 修正：AKD-85 改用 DR 表第 12 列总自电离率（2 eV 热权重 AI 1.58e12 s-1、稳定化 3.42e8 s-1、孤立共振候选 2.70e-20 m3/s；低能 DR 仍 OPEN，不进入模型）；AKD-83 明确最快慢模式约 3.5e-10 s、快块慢约 1258 倍，严格时间尺度分离不成立，仅以直接 L1 误差论证稳态 QSSA；AKD-90 修正 ArIII 主导条件（2.5 eV 仅 A/B，3 eV 全部）与真亚稳态初态（仅 T02/T03/T04），弛豫时间二分细化并记录归一化前质量误差；AKD-84/87/88 将逐态 NIST/ADF 明细移本地 CSV/完整 summary，tracked 仅保留计数/哈希/聚合；AKD-92 改为实际 `git ls-files` 与内容检查并增加无逐态受限表检查；补充 AKD-82 tier12 RR 与储层构成/CE 交换计数/详衡重建说明、AKD-86 阈值主因子近似说明。
- 最新运行 ID：AKD-82 `b247032590ef`、AKD-83 `dd61551abfbe`、AKD-84 `2cf3a2186ec6`、AKD-85 `e05f8d17b2d6`、AKD-87 `93e33dc97a2e`、AKD-88 `634f80e36932`、AKD-89 `1d0d6577fd75`、AKD-90 `1f6cbdf4425f`、AKD-91 `ebbc36b84de9`；AKD-92 修正后运行见最终摘要（`docs/AKD_92_THIRD_ROUND_ACCEPTANCE_SUMMARY.json`），reviewed 仍需人工确认。


## 2026-12-25 AKD-92 最终固定提交与验收

- 固定修正提交：`35466acae675322b398ac6c49e71ffd536161823`；AKD-92 最终运行 ID：`c45cb2d31c6f`；检查五项哈希/受限备份/审查未自动标记等全部为 true，状态 `PARTIAL_CLOSED_WITH_EXPLICIT_GAPS`；最终报告 `docs/AKD_92_THIRD_ROUND_REPORT.zh.md` 已绑定该提交与运行 ID。独立审查结论仍不自动写入 reviewed，人工最终确认与后续 RR/DR/实验数据仍开放。


## 2026-12-25 AKD-92 第二次独立只读复核

- 固定提交 `46b455e` 复核结论 `PASS`（无残余 Critical/Required）；仅留非阻断建议：AKD-86 阈值主因子注记归位、AKD-90 二分措辞、AKD-92 摘要字段显式检查。审查结果不自动写入 reviewed；人工最终确认与后续 RR/DR/实验数据仍开放。


## 2026-12-25 AKD-93—104 数据闭合与科学收敛专项（第四轮）

### 改动
- 新增 `scripts/run_akd93_arnold_dr_source.py` 至 `scripts/run_akd104_replayable_release.py`、`scripts/ar1_4s_classification.py` 与 `tests/test_akd93_104_closure.py`；修正 AKD-65/71/82/89/90/91 的 4s 亚稳/共振分类并重跑摘要。
- 新增 `docs/AKD_93_*` 至 `docs/AKD_104_*` 摘要与 `docs/AKD_104_FOURTH_ROUND_REPORT.zh.md`，在 AKD-92 报告添加 AKD-100 修正说明。

### 能力
- Arnold 2017 逐父态总 DR 以总通量约束方式进入 Hub 数据集；最终态分配以 B/C 敏感性显式区分。
- AKD-97 补齐合法高 l 轨道（6f—9f、6g—9g、6h—7h、7i），AKD-98 以 13 个 n 带/l 类超能级替换单一高 n 储层并区分孤立 RR 与密度相关净有效复合。
- AKD-99 完成 12 个 Ar II 新态 FAC 态身份/碰撞/电离/配对 TBR 验证及 3 条高影响缺失 A 修复；AKD-100 统一两亚稳/两共振分类；AKD-101 完成 2^3 因子控制与 Ar II/缺口修复单因素模型；AKD-102 完成独立正性/守恒数值交叉验证与 QSSA 时间尺度域；AKD-103/104 完成科学验收表、统一推荐数据集与 FAC/备份/PR 堆栈清单。

### 命令与结果
- `.venv/Scripts/python.exe -m ruff check .`：通过。
- `.venv/Scripts/python.exe -m mypy src backend`：通过（525 源文件）。
- `.venv/Scripts/python.exe -m pytest tests/test_akd93_104_closure.py tests/test_akd81_92_physics_benchmarks.py -q`：14 passed。
- `.venv/Scripts/python.exe docs/textbook/verify_textbook.py`：通过。
- AKD-93—104 各脚本均运行并通过检查（AKD-95 为 `PARTIAL_BLOCKED`，低能 DR 显式开放；其余为 PASS 或 PASS_RESEARCH_CANDIDATE）。

### 科学影响
- DR 捕获公式修正为返回该父态的分自电离率，总自电离率只用于稳定化竞争；总 DR 通量从基线经验 `1.8268e16` 约束到 Arnold 总通量约 `2.0335e15 m-3 s-1`（B/C 一致至 `1.3e-7`）。
- 孤立原子总 RR 2 eV 达 `4.9792e-19 m3/s`（tier14 +3.68%，tier12 +56.9%）；高 Rydberg 有效复合在 1e17 m-3 下超能级净 k_eff=`3.30e-20` vs 152 态模型 `5.65e-20 m3/s`，级联存活概率 0.173 vs 0.346。
- 单因素敏感度排序 RR > 缺口修复 > DR > Ar II 网络 > 电离；交互项显式报告，未将情景差值称为置信区间。隐式欧拉与未投影 expm 交叉核验通过，tau_fast≈3.5e-10 s、tau_slow≈7.2 s，说明 1 s 脉冲段不能用全稳态 QSSA 替代。

### 已知问题与未运行项
- 低能精细结构芯激发 Ar+ DR 仍开放（原始 FAC n=9—15 低于阈值，未伪造低能谱）。
- ADF09 末态分辨数据不可得；末态分配仅显式敏感性。
- 高 l f/g n≥10 与 20d 仍缺；19 条缺失 A 中 16 条开放；3 条 FAC 修复仅为研究候选。
- 独立只读复审仍待绑定最终固定提交（脚本不自动 reviewed）。

### 接续计划
- 任务与起始提交：本轮最终固定提交（提交后填写）｜全新只读会话（模型 ID 由接手者核实）｜只读复核与定向测试｜选择理由：新增多脚本、统一数据集与外部基准，需要固定提交复核｜交付与验收：绑定固定提交的复审记录、Ruff/mypy/定向 pytest/verify_textbook 与 AKD-103/104 摘要一致。


## 2026-12-25 CR v1 三阶段收口专项（起点 b0c58ba）

### 改动
- 新增 `scripts/run_crv1_assembly.py`、`scripts/run_crv1_convergence.py`、`scripts/run_crv1_release.py`、`scripts/crv1_run.py`、`tests/test_crv1_closure.py`；新增 `docs/CRV1_MODEL_ASSEMBLY_SUMMARY.json`、`docs/CRV1_CONVERGENCE_SUMMARY.json`、`docs/CRV1_MODEL_SUMMARY.json`、`docs/CRV1_REPORT.zh.md`。
- 未扩展无关模块、未新增大量能级、未修改冻结契约与生产默认、未降低严格门禁。

### 能力
- 阶段 1：统一 164 态数据集（ArI 114/ArII 45/ArIII 5；4762 跃迁/13446 过程）；tier15 RR 单一套 228 通道映射低态 15/显式高态 86/超能级 13，父态通道和相对差 T01 `1.92e-16`、T02 `2.17e-16`；旧 226 个 RR/2 个 DR 移除；AKD87 12 新态（79 跃迁/978 过程）、密集电离/TBR 48 覆盖、AKD88 白名单 21/80、Arnold DR2 过程；物理重复 0。AKD99 全局一对一匹配 11/12 歧义，不注入 FAC 数据，保留 AKD87 可追溯候选。
- 阶段 2：12 工况（Te 1/1.5/2；ne 1e16/1e17/1e18 固定 + 准中性），M0→M1（f_g 扩展）→M2（n16–20 扩展）；5/12 工况通过完整预算（fixed Te1/1.5/2 ne1e16、fixed Te2 ne1e17、quasineutral Te1），7/12 未通过并记录超限误差范围。参考工况标记 RR 级联存活率 `0.9594`（T01 0.9617、T02 0.9544），电离损失 0.0406，平衡残差 1e-16；分列 RR/DR/TBR/再电离/碰撞激发反馈。
- 阶段 3：发布 CR v1 推荐模型（数据集 SHA-256 `0300b66c...e0d`）、可运行入口 `python -m scripts.crv1_run`、主适用域 5 工况、7 个受限工况误差边界、敏感性对照与本地备份 10 文件校验。

### 命令与结果
- `.venv/Scripts/python.exe -m ruff check .`：通过。
- `.venv/Scripts/python.exe -m mypy src backend`：通过。
- `.venv/Scripts/python.exe -m pytest tests/test_crv1_closure.py tests/test_akd93_104_closure.py tests/test_akd81_92_physics_benchmarks.py -q`：19 passed。
- `.venv/Scripts/python.exe docs/textbook/verify_textbook.py`：通过；`scripts.run_akd66_repo_checks` 全部 returncode=0。
- PR #60–62 CI 全绿；PR #63 原先 frontend/quality3.13 通过、quality3.12 尚在运行，本轮提交后重新触发。

### 科学影响
- 修正旧 RR 与新 RR 混杂、低态 RR 漏项和 AKD87/密集电离缺失；按父态物理 ID 对账后 164 态而非 152 态。
- 真实级联存活概率与净高态通量分离：净通量含 TBR/再电离，不等于单俘获电子存活概率；参考工况净高态 k_eff=`1.350e-19`、标记级联 k=`2.494e-19 m3/s`，差异显著。
- 适用域明确限定：5 个通过完整收敛预算的工况为主适用域，其余工况必须带误差范围使用，不得静默外推。

### 已知问题与未运行项
- 7/12 工况未满足 10%/2pp 预算（高 ne 与准中性 Te≥1.5 的主要线比/分数/净高态率超限），仅在误差边界内使用。
- 低能精细结构 DR 仍为显式开放边界；AKD99 FAC 数据未注入；无实验 E4–E6 验证；未替换生产默认。
- CR v1 独立只读复审待固定提交完成后记录；本轮到达交付点即停止，不自动开启下一轮扩展。

### 接续计划
- 任务与起始提交：CR v1 最终固定提交（提交后填写）｜全新只读会话（模型 ID 由接手者核实）｜只读复核与定向测试｜选择理由：本轮修改统一数据集、收敛预算与可运行发布入口，需要固定提交复核｜交付与验收：绑定固定提交的复审记录、Ruff/mypy/定向 pytest/verify_textbook 与 CRV1_MODEL_SUMMARY 一致；本轮停止，不自动开新扩展。


## 2026-12-25 CR v1.1-rc 复核、失败归因与高态审计专项

### 改动
- 新增 `scripts/run_crv11_p1_failure_attribution.py`、`scripts/run_crv11_p2_superlevel_audit.py`、`scripts/run_crv11_release.py`、`tests/test_crv11_closure.py`；更新 `scripts/run_crv1_convergence.py`（唯一跃迁 ID 键线与物种校验）、`scripts/crv1_run.py`（适用域/误差边界标记与 `--manifest`）、`scripts/run_crv1_release.py`；新增 `docs/CRV11_P1_FAILURE_ATTRIBUTION_SUMMARY.json`、`docs/CRV11_P2_SUPERLEVEL_EXPLICIT_AUDIT_SUMMARY.json`、`docs/CRV11_MODEL_SUMMARY.json`、`docs/CRV11_REPORT.zh.md`。
- 未修改冻结契约、未替换生产默认、未降低严格门禁、未注入未核验 FAC/DR 数据；CR v1.1 原子数据集保持 CR v1 哈希 `0300b66c...e0d`（164 态）。

### 能力
- P0：修复 432.93/434.93 nm 混淆，键线改为唯一 ID `rad:ArII:T27->ArII:T08`（434.9286 nm 真空/434.81 nm 空气）、`rad:ArII:T24->ArII:T08`（480.7363/480.60）、`rad:ArI:T07->ArI:T02`、`rad:ArI:T15->ArI:T05`；12 工况重算，关键线比失败工况 5→0，严格通过率保持 5/12；入口输出 PRIMARY/SCANNED_RESTRICTED/OUT_OF_SCANNED 标记。
- P1：7 个失败工况全部归因；5 个仅净高态速率相对超限（4 个工况绝对净通量变化归一化总高态 RR 入流 3.2%–9.6%（fixed_Te1_ne1e18 为 18.85%），标记级联率变化 ≤8.1%）；2 个真实物理阻塞（fixed_Te1.5_ne1e18、quasineutral_Te1.5）由 f_g 超能级高态耦合导致（分数 4.64/6.74pp、主线 16.0/26.7%、TBR 高态 +147%/+217%）。
- P2：现有 AKD82 显式高态族散度审计，f_g 碰撞激发/退激发散度 18.46×/16.06×、d 系列 6.05×/7.95×；260 对超能级碰撞详细平衡最大相对误差 2.26e-16；未新跑 FAC，n≥10 f/g 与 20d 仍开放。
- P3/P4：Arnold DR 约束与分配敏感性保留；AKD99 仍 11/12 歧义未注入；19 缺失 A（16 剩余/4 目标带优先）留档；CR v1.1-rc 版本哈希 `f6ec670b...798c2`；明确未扩大主适用域，记录未解决物理与下一步最小任务。

### 命令与结果
- `.venv/Scripts/python.exe -m ruff check .`：通过；mypy 通过；`.venv/Scripts/python.exe -m pytest tests/test_crv11_closure.py tests/test_crv1_closure.py tests/test_akd93_104_closure.py tests/test_akd81_92_physics_benchmarks.py -q`：23 passed；`docs/textbook/verify_textbook.py`：通过；仓库检查全部 returncode=0。

### 科学影响
- 键线识别已按物种/真空空气/唯一 ID 固定，消除 5 个工况的伪线比失败；严格通过率仍为 5/12，不以外观 PASS 替代物理收敛。
- 主导物理阻塞收敛为 f_g 超能级在 Te=1.5 eV 高密度/准中性下的碰撞/电离/TBR 强耦合（有显式族散度正反对照）；其余 5 个失败为净高态通量抵消放大相对误差，需同时报告绝对与总量归一化误差。
- 本轮未扩大可信适用域；不宣称完成 CR v1.1 物理扩展。

### 已知问题与未运行项
- 未重算低能精细结构 DR FAC、未补 n≥10 f/g 与 20d、未重算代表性高态 FAC 碰撞/电离/TBR；AKD99 11/12 歧义与 4 条目标带缺失 A 仍待人工/唯一身份核定；无实验验证。
- 独立只读复审需在固定提交后完成；本轮到达 CR v1.1-rc 交付点即停止，不自动开展论文或外围开发。

### 接续计划
- 任务与起始提交：CR v1.1 最终固定提交（提交后填写）｜全新只读会话（模型 ID 由接手者核实）｜只读复核与定向测试｜选择理由：修改键线识别、适用域标记、失败归因与发布哈希，需要固定提交复核｜交付与验收：固定提交复审记录、Ruff/mypy/定向 pytest/verify_textbook 与 CRV11_MODEL_SUMMARY 一致；下一步最小必要任务仅列于报告，不自动开启。


## 2026-12-25 CR v1.1 下一步：显式 f_g FAC 探测

### 改动
- 新增 `scripts/run_crv11_fg_explicit_assembly.py`、`docs/CRV11_FG_EXPLICIT_CANDIDATE_SUMMARY.json`；FAC fast/CE 输入输出保留本地 `outputs/akd01-akd07/runs/crv11_p2_fg_fac/`（哈希记录于摘要）。
- 未修改 CR v1.1 主模型/生产默认/严格门禁。

### 能力与结果
- 完成 6f/7f/6g/7g fast FAC（结构/跃迁/CI/TBR，约 1.3 s）与缩减 CE（g/s/p→6f/7f/6g/7g，约 152.5 s）；构建 212 态差异候选（48 新显式态、9078 跃迁、15146 过程），拆分 tier15 RR 份额保持父态通道和差 `1.92e-16/3.94e-16`，f_g 超能级仅保留剩余份额（0.628/0.778）并缩放校准通道。
- 旧 CR v1→显式候选在参考及两个原阻塞工况均满足预算（最大分数差 0.74pp、可见 0.84%、主线 2.51%、标记级联率 1.54%、净高态率 2.68%）。
- 但 M0→显式候选在 fixed_Te1.5_ne1e18 / quasineutral_Te1.5 仍变化 5.57/8.50pp（主线 19.1%/34.2%），超原预算；证明阻塞核心是 f_g 高态本身必要贡献，不只是单类标度误差。主适用域未扩大，候选仅研究差异保留。

### 命令与结果
- Ruff、定向 pytest（新增候选断言）通过；报告教材校验通过。

### 已知问题与未接续
- 显式候选未写入主模型/生产；尚未将 f_g 纳入新基准态集重新定义两次扩展序列；n≥10 f/g、低能 DR、缺失 A 仍开放。


## 2026-12-25 显式 f_g 纳入基准后的收敛协议复算

- 新增 `scripts/run_crv11_fg_convergence.py`、`docs/CRV11_FG_CONVERGENCE_SUMMARY.json`；N0（去剩余 f_g 与 n16–20）→N1（加回剩余 f_g 超能级份额）→N2（完整 212 态）。
- 12 工况严格通过率仍 5/12；两个真实阻塞 fixed_Te1.5_ne1e18 / quasineutral_Te1.5 的 N0→N1 仍 5.84pp、主线 22.9%；N1→N2 quasineutral Te1.5 分数 2.68pp 仍超限；其余 5 个主要仅净高态相对速率超限。
- 结论：部分显式 6f/7f/6g/7g 不足，剩余 f_g 态（5g、6h/7h/7i、8f/8g/9f/9g）仍为真实必需贡献；主适用域未扩大。Te1 准中性改用扩展对数扫描+二分稳健求根解决低 ne 秩亏括号失败并记录。


## 2026-12-25 全 f_g 显式化与完整基准收敛复算

- 完成全部 12 个 f_g 组态（5g/6f-9f/6g-9g/6h/7h/7i）fast+CE FAC；构建 306 态差异候选（SHA `9666e6d2...e72dd`，144 新态、20984 跃迁、18483 过程；RR 父态通道和差 3.83e-16/3.94e-16；f_g 超能级移除）。
- 旧 CR v1→306 候选两阻塞工况变化 3.96/5.61pp、主线 17.3%/17.1%，超原预算；以 306 全 f_g 为基准做 C(n≤10)→A(n≤15)→B(n≤20) 两次扩展，严格通过 6/12（新增 fixed_Te1_ne18），两原始阻塞仍失败（fixed Te1.5 ne18 2.21/2.59pp 超限；quasi Te1.5 3.00/4.11pp、线 12%/16%、净高态率 21%）。
- 主模型未替换；全 f_g 候选仅研究差异保留；下一步需负责人决定是否采纳 306 态新基准或继续攻高密度/准中性耦合。


## 2026-12-25 CR v1.2-rc 基准固化、剩余阻塞与误差处理

- 新增 `scripts/run_crv12_release.py`、`docs/CRV12_MODEL_SUMMARY.json`；采用 306 态全 f_g 显式候选为 CR v1.2-rc 研究基准，版本哈希 `e33182f1...15d1`；CR v1.1 164 态保留历史；明确披露旧→新基线修正（Te1.5 ne1e18 +3.96pp、quasiTe1.5 +5.61pp）。
- 严格适用域 6/12：新增 fixed_Te1_ne1e18 通过；6 受限工况记录：fixed_Te1.5_ne1e18/quasiTe1.5 为剩余 n≥11 s/p/d 超能级电荷耦合（2.21/2.59pp 与 3.00/4.11pp），4 个仅净高态相对判据超限并记录绝对/gross 归一化误差（1.0%–7.3%）与标记级联率。
- 并行物理缺口状态记录：低能 DR PARTIAL_BLOCKED、AKD99 11/12 歧义、缺失 A 19/16/4、实验未验证；未伪造数据。可运行入口默认支持 CRV12 清单。

## 2026-12-25 R1 全仓库架构收敛与科研基准整理

### 改动
- 新增 `src/arspectwin/atomic/state_roles.py`、`src/arspectwin/spectra/cr_observables.py`、`src/arspectwin/simulate/cr_model_registry.py`、`src/arspectwin/simulate/cr_metrics.py`；重写 `src/arspectwin/kinetics/atomic_dataset_solver.py` 统一固定 ne/准中性核心求解；新增 `configs/models/cr_model_registry_v1.0.0.json`、`scripts/run_crv12_convergence.py`、`scripts/audit_r1_inventory.py`；重写 `scripts/crv1_run.py` 与 `scripts/run_crv12_release.py` 为注册表/核心绑定；更新修正后 `docs/CRV12_CONVERGENCE_SUMMARY.json`、`docs/CRV12_MODEL_SUMMARY.json`、R1 盘点/报告与文档；增强 `scripts/check_architecture_compliance.py` 第 13/14 守卫；更新 `tests/test_crv1_closure.py`、`tests/test_crv11_closure.py` 并新增 `tests/test_r1_architecture.py`。
### 能力
- 306 态高态分类修正为显式角色（低 15/显式高 230 含 144 个 `ArI:CRV11_*`/超能级 11），高态通量/标记级联/再电离与布居分数按真实角色统计；合成测试验证标签不变性。
- 唯一权威执行路径：registry → 核心 solver/metrics/observables → CLI/验收/发布；CLI 默认固定 `crv12_306state`，结构化工况匹配，变体不继承主域；历史 164/53 态仅显式对照。
- 修正后 306 态严格适用域仍 6/12（同 6 个通过/6 个受限），未更改阈值；发布版本哈希更新为 `e3843137…d4e3`；旧基线变化与新基线变化分开记录。
### 命令与结果
- `python -m ruff check .`：通过（0 错）；`python -m mypy src backend`：529 源文件通过；`python -m pytest tests/test_r1_architecture.py tests/test_crv1_closure.py tests/test_crv11_closure.py tests/test_akd93_104_closure.py tests/test_akd81_92_physics_benchmarks.py -q`：36 passed；`python -m pytest tests/test_v08_r4_entries_and_dependency_guard.py tests/test_v09_authoritative_entries.py tests/test_engineering_configuration.py tests/test_v013a_coupled_cr_workbench.py -q`：28 passed；治理守卫测试与全量过滤测试一并通过。
- `python -m scripts.run_crv12_convergence`：`PASS_RESEARCH_CANDIDATE`，6/12；`python -m scripts.run_crv12_release`：`PASS_RESEARCH_CANDIDATE_CRV12`，版本哈希 `e3843137…d4e3`；`python -m scripts.audit_r1_inventory` 生成盘点；`python -m scripts.check_architecture_compliance`：19/19 passed；`python docs/textbook/verify_textbook.py`：PASSED；前端 `npm run build` 与 `python -m arspectwin.verify` 通过。
- 全量 CI 等价过滤测试（902f773）：`3888 passed, 38 skipped, 420 deselected, 6 warnings in 1351.65s`；本地数据缺失用例按既有 marker/显式 skip 隔离，无失败未执行项。
- 独立只读复审（3c0e5d9 首次）：`PASS_WITH_ISSUES`，4 项 Required 已在 902f773 修复（测试缺失本地数据显式 skip；恢复 `run_model` 历史兼容并清理 `--manifest` 入口引用；报告与盘点数字对齐；回填本验证记录）；同时采纳残差按矩阵×布居尺度归一、守卫补查 `import scripts.x`、缺失数据集报错带 model_id/路径。最终固定提交 4504fd6 只读复核 `PASS`（无 Critical/Required；仅提示盘点 JSON head 生成于提交前工作树，PR #60→#61→#62→#63 合并顺序待负责人确认）。
### 科学影响
- 修正低估高态通量/级联存活的科学 bug，不改变电荷分数与谱线辐射指标；严格适用域未扩大，高密度/准中性 n≥11 s/p/d 阻塞仍显式开放。
- 纯重构保持 164 态参考数值等价（rel=1e-10）；未改物理公式、生产默认、冻结契约或严格门禁；未宣称实验验证。
### 已知问题与未运行项
- 6 个受限工况、低能 DR、AKD99 11/12 歧义、缺失 A、n≥11 s/p/d 显式 FAC 仍开放；无实验 E4–E6。
- 独立只读复审需在最终固定提交上由全新会话执行；不自动标记 reviewed；PR #60–63 不自动合并。
### 接续计划
- 任务与起始提交：R1 最终固定提交（提交后填写）｜全新只读会话（模型 ID 由接手者核实）｜只读复审 + 定向/全量验证复核｜选择理由：修正高态分类、统一核心路径并改注册/版本身份，需固定提交独立审查｜交付与验收：R1 报告/盘点/摘要一致，Ruff/mypy/19 守卫/测试/教材/前端构建通过，无未登记私有依赖；下一步仅在负责人确认合并顺序后再决定高态阻塞计算。

## 2026-12-25 R1.1 架构收口

### 改动
- 更新 `scripts/crv1_run.py`（`--asset-root`、清单解析与工况身份）、`scripts/run_crv12_convergence.py`、`scripts/run_crv12_release.py`、`scripts/check_architecture_compliance.py`（清单/资产/无隐式 dataset_path/R1.1 摘要守卫）；重写/新增 `src/arspectwin/simulate/cr_model_registry.py`、`src/arspectwin/kinetics/rate_evaluation.py`、`src/arspectwin/kinetics/atomic_dataset_solver.py`、`src/arspectwin/simulate/cr_metrics.py`、`src/arspectwin/spectra/cr_observables.py`、`src/arspectwin/atomic/data_hub/fac_backend.py`（TR 解析）；新增 `configs/models/cr_data_manifest_v1.0.0.json`、`scripts/run_r11_architecture_closure.py`、`docs/R1_1_ARCHITECTURE_CLOSURE_REPORT.zh.md`、`docs/R11_ARCHITECTURE_CLOSURE_SUMMARY.json`、`tests/test_r11_architecture.py`。
### 能力
- 模型数据通过清单与显式资产根解析/恢复；5 个模型隔离目录参考工况复现差 0.0；统一速率单位/密度幂次/超域报错；全矩阵残差与守恒校验；缺失谱线/未定义比值显式失败；CRv1.2 脚本在清单下继续工作，版本哈希保持 `e3843137…d4e3`。
### 命令与结果
- `python -m scripts.run_r11_architecture_closure`：`PASS_RESEARCH_CANDIDATE`，含身份检查共 6 项检查全通过；`pytest tests/test_r11_architecture.py -q`：7 passed；`pytest tests/test_r11_architecture.py tests/test_r1_architecture.py -q`：16 passed；`check_architecture_compliance`：19/19 passed；固定提交 `6cc3069` 全量过滤测试 `3895 passed / 41 skipped / 420 deselected / 6 warnings in 1380.48s`；R1.1 首次只读审查 `PASS_WITH_ISSUES` 的 3 项 Required（Ruff 导入、清单 4 资产来源字段/报告表述、冻结检查改为实际重算 C/A/B 并匹配失败判据）均已在 `6cc3069` 修复，并补充关键线真空/空气波长与工况身份校验。
### 科学影响
- 306 态物理数据与 12 工况严格域不变（6/12）；只修复数据可迁移性、单位语义、残差审计与缺失指标显式性；未改物理公式/生产默认/冻结契约。
### 已知问题与未运行项
- 数据仍为本地受限派生资产，只能显式本地复制恢复；FAC 理论候选未实验验证；CR v1.3 高激发态物理计算在进行中。
### 接续计划
- 任务与起始提交：R1.1 固定提交｜只读审查/独立验证会话（模型 ID 由接手者核实）｜核对清单/复现/单位/残差证据｜交付与验收：R1.1 摘要全通过、测试与守卫通过；随后进入 CR v1.3 候选对比。

## 2026-12-25 CR v1.3 高激发态定向收敛

### 改动
- 新增 `scripts/fac_inputs/crv13_spd_fast.py`、`crv13_spd_ce.py`、`crv13_spd_ce_fallback.py`、`crv13_spd_ce_chunk.py`、`crv13_spd_ce_oldstruct.py`、`crv13_spd_rr.py`、`run_crv13_ce_chunks.sh`；新增 `scripts/run_crv13_spd_assembly.py`、`scripts/run_crv13_analysis.py`、`scripts/render_crv13_report.py`、`tests/test_crv13_closure.py`、`docs/CRV13_SPD_ASSEMBLY_SUMMARY.json`、`docs/CRV13_CONVERGENCE_SUMMARY.json`、`docs/CRV13_REPORT.zh.md`。
### 能力
- 构建 n=11–20 s/p/d 显式 FAC E15/E20 模型、同数据约化 R15/R20、四类单因素模型；统一核心求解全部 12 工况；给出显式/约化交叉验证、低态布居/关键线比、净通量绝对/总交换通量误差、结构敏感性与候选决策。
### 命令与结果
- `python -m scripts.run_crv13_spd_assembly`：`PASS_RESEARCH_CANDIDATE`，E15 433 态/E20 560 态/R 与 F 306 态；`python -m scripts.run_crv13_analysis`：`PASS_RESEARCH_CANDIDATE`，v1.2 基线 6/12、显式 0/12、约化 1/12，`KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`；`pytest tests/test_crv13_closure.py -q`：3 passed；`ruff check .` 通过、`mypy src backend` 530 源文件通过、19/19 守卫通过；最终固定提交 `cc7bf5b` 全量过滤测试 `3898 passed / 38 skipped / 420 deselected / 6 warnings in 1365.05s`；固定提交独立只读复审 `PASS`（无 Critical/Required，3 条非阻断建议已修复于后续文档/测试提交）。
### 科学影响
- 显式 FAC n=11–20 s/p/d 与同数据约化均未改善冻结 6/12 严格域，不降门槛且不注册 v1.3；明确辐射级联/电离+TBR/碰撞为主要敏感通道，RR 影响小；CE 低态组仅为主导 5 组，完整 11 组与 n>20/DR 终态仍开放，未宣称物理闭环/实验验证。
### 已知问题与未运行项
- 完整 11 组低态 CE（单进程 2h 超时）、19p J=0 CE 匹配、f_g n≥10 RR/CE、n>20 尾部、低能 DR 终态分支、缺失 A、实验 E4–E6；最终固定提交复审待执行。
### 接续计划
- 任务与起始提交：CR v1.3 最终固定提交｜全新只读会话｜复审 R1.1+CR v1.3 证据与脚本｜交付与验收：报告/摘要/测试/守卫一致、原预算未降、PR #63 推送；下一轮最少补完整低态 CE 与 n>20 尾部并重复同一 12 工况预算。

## 2026-12-25 CR v1.3 M1 控制变量物理验证

### 改动
- 新增 `scripts/run_crv13_m1_controls.py`、`tests/test_crv13_m1_controls.py`、`docs/CRV13_M1_CONTROLS_SUMMARY.json`、`docs/CRV13_M1_CONTROLS_REPORT.zh.md`；README/ARCHITECTURE/project_status/docs 索引同步。
### 能力
- 同源同截断显式 C10→S15→E20（300/430/560 态）与约化 C10→R15→R20（300/303/306 态）序列；准中性 ne 反馈分离；同截断显式/约化交叉验证；全部 12 工况原预算与求解验收。
### 命令与结果
- `python -m scripts.run_crv13_m1_controls`：`PASS_RESEARCH_CANDIDATE`；显式同源 0/12、约化同源 1/12，`KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`；`pytest tests/test_crv13_m1_controls.py -q`：2 passed。
### 科学影响
- 0/12 不能归因于混合截断或全部归因于电子密度反馈：固定基线 ne 下原子动力学仍造成 -5.55pp（E20）/-4.27pp（R20）ArI 变化，电子密度反馈贡献约 -1.05pp/-0.81pp；CE 子集/19p 映射是下一轮最小必要工作。
### 已知问题与未运行项
- 未新增 FAC；M2 剩余 6 组低态 CE、19p J=0 映射、n>20 尾部、f_g n≥10、低能 DR 终态、缺失 A 与实验验证仍开放。
### 接续计划
- 任务与起始提交：M1 分支固定提交｜只读复审会话｜核对控制变量与反馈分解｜交付与验收：M1 摘要全检查通过、测试/守卫通过、未改默认模型；随后按 M2 最小范围补 CE 并重算同一 12 工况预算。

## 2026-12-26 CR v1.3 M2–M3 碰撞通道补全与物理收敛

### 改动
- 新增 FAC 输入脚本 `scripts/fac_inputs/crv13_m2_ce_full.py`、`crv13_m2_fast_basis.py`、并行脚本 `run_crv13_m2_ce_chunks.sh`；新增 `scripts/run_crv13_m2_channel_audit.py`、`run_crv13_m2_mixing_evidence.py`、`run_crv13_m2_assembly.py`、`run_crv13_m2_hh_screening.py`、`run_crv13_m3_ionization_tbr_audit.py`、`run_crv13_m3_radiative_audit.py`、`run_crv13_m3_onefactor.py`、`run_crv13_m3_cutoff_regression.py`、`run_crv13_m2_m3_assets.py`、`render_crv13_m2_m3_report.py`；新增 L2/L3 模块 `src/arspectwin/simulate/cr_superlevel_reduction.py`、`src/arspectwin/kinetics/exact_reduction.py`；新增测试 `tests/test_crv13_m3_exact_reduction.py`、`tests/test_crv13_m2_m3_closure.py`；新增跟踪摘要 `docs/CRV13_M2_*.json`、`docs/CRV13_M3_*.json`、`docs/CRV13_M2_M3_ASSET_MANIFEST.json` 与报告 `docs/CRV13_M2_M3_REPORT.zh.md`；同步 README/ARCHITECTURE/project_status/plan/TASKS。
### 能力
- 完整 11 组低态→n=11–20 s/p/d FAC CE（26260 对）与 19p/20p J=0 基混合重叠映射；M2E20/M2E15 显式与 M2R20/M2R15 约化同源模型；通道覆盖/超能级拆除审计；高态间碰撞优先级筛选；电离/TBR 与辐射级联独立审计；不求逆的精确稳态块消元参照；12 工况 A/B 段独立报告与固定 ne/密度反馈分离；资产哈希清单与隔离恢复校验。
### 命令与结果
- `.venv/Scripts/python.exe -m scripts.run_crv13_m2_channel_audit`：`PASS_RESEARCH_CANDIDATE`，removed_not_rebuilt 156→0，19p J=0 31 块量化。
- `.venv/Scripts/python.exe -m scripts.run_crv13_m2_mixing_evidence`：`PASS_RESEARCH_CANDIDATE`，4→4 全局最优混合重叠映射（总平方重叠 3.554 vs 次优 3.424）。
- `.venv/Scripts/python.exe -m scripts.run_crv13_m2_assembly`：`PASS_RESEARCH_CANDIDATE`，26260/26260 对，M2E20 560 / M2E15 430 / M2R20 306 / M2R15 303 态。
- `.venv/Scripts/python.exe -m scripts.run_crv13_m2_hh_screening`：`PASS_RESEARCH_CANDIDATE`，HI_BASE→HI_FG 上界代理约占总交换 40%。
- `.venv/Scripts/python.exe -m scripts.run_crv13_m3_ionization_tbr_audit`：`PASS_RESEARCH_CANDIDATE`（8 项检查全通过）；`run_crv13_m3_radiative_audit`：`PASS_RESEARCH_CANDIDATE`（8 项检查全通过）；`run_crv13_m3_onefactor`：`PASS_RESEARCH_CANDIDATE`。
- `.venv/Scripts/python.exe -m scripts.run_crv13_m3_exact_reduction_study`：`PASS_RESEARCH_CANDIDATE`，精确消元 vs 显式差 ≤3.53e-11；`run_crv13_m3_cutoff_regression`：`PASS_RESEARCH_CANDIDATE`，A 段 0/12、B 段显式 8/12、约化 12/12、联合 0/12。
- `.venv/Scripts/python.exe -m scripts.run_crv13_m2_m3_assets`：`PASS_RESEARCH_CANDIDATE`，45 项资产隔离恢复 SHA-256 全一致；`.venv/Scripts/python.exe -m scripts.render_crv13_m2_m3_report` 生成报告。
- `.venv/Scripts/python.exe -m pytest tests/test_crv13_m3_exact_reduction.py tests/test_crv13_m2_m3_closure.py -q`：22 passed（6 + 16）；`python -m ruff check .` 通过；`python -m mypy src backend` 532 文件通过；`python -m scripts.check_architecture_compliance` 19/19 passed；`python docs/textbook/verify_textbook.py` PASSED；全量过滤测试（`f66fe0e`）`3922 passed / 38 skipped / 420 deselected / 6 warnings in 1348.59s`。
- 独立只读审查：首次（`80b8854`）`PASS_WITH_ISSUES`，7 项 Required 全部修复于 `f66fe0e`（辐射级联份额只用高态上能级、FAC TR 逐跃迁能级+A 核对、TBR 独立公式实现与积分容差检查、TBR_to_high 定义与 DEFAULT_CONVERGENCE_BUDGET 比对、报告-清单一致与清单覆盖全部 9 份 M2/M3 摘要、19p/20p 候选限制与诚实叙述、CE 列/单位/详细平衡核验）；二次复核（`f66fe0e`）`PASS_WITH_ISSUES`，剩余 3 项 Required（混合证据结论硬编码数值、清单摘要计数措辞、回归摘要行尾仅在未合并中间提交出现的 CRLF→LF）已在最终提交闭合（最终文件 LF 与既有摘要一致，未改任何既有文件行尾）。
### 科学影响
- 补全 6 个缺失低态组 CE 并闭合 19p J=0 映射；精确消元证明显式稳态在固定速率矩阵下与块消截然等价（差异仅数值舍入），统计权重约化误差独立量化（0.326–1.325pp）；A/B 段分离显示 n10→15 为敏感段（0/12，4.6–16.6pp），n15→20 明显更稳定（显式 8/12、约化 12/12），支持高 n 尾部趋稳；高态间 CE（HI_BASE↔HI_FG 代理约占总交换 40%）被量化为下一优先级。未改冻结 v1.2 默认模型与判据，无实验验证宣称。
### 已知问题与未运行项
- 高态间 CE 未运行 FAC；激发-电离至激发 Ar II 能级、n>20 尾部、f_g n≥10 RR/CE、低能 DR 精细结构终态分支、缺失 A（19 项）与实验 E4–E6 未闭合；分块结构与 fast 结构 CE 重叠对存在结构差异（2 倍内 73.6%）。
### 接续计划
- 任务与起始提交：M2–M3 分支 `codex/crv13-m2-m3-collision-closure` 最终提交（代码/证据 `f66fe0e` + 最终文档/证据提交，见 git log）｜全新只读审查会话（模型 ID 由接手者核实）｜核对审计/装配/精确消元/回归与资产哈希；首次 7 项 Required 已闭合，二次剩余 3 项已在最终提交闭合｜选择理由：新增 FAC 数据与物理结论需固定提交独立审查｜交付与验收：下一轮优先定向高态间 FAC CE（HI_BASE↔HI_FG，上界代理约占总交换 40%）与低能 DR 终态约束，其次考虑按详细平衡在求值温度重构以消除 0.25 eV 线性插值伪影；暂不扩展 n>20。

## 2026-12-26 CR v1.3 M4 高态间定向碰撞与约化一致性

### 改动
- 新增 `scripts/run_crv13_m4_missing_channel_priority.py`、`run_crv13_m4_highhigh_assembly.py`、`run_crv13_m4_control_sixgroup.py`、`run_crv13_m4_reduction_audit.py`、`run_crv13_m4_detailed_balance.py`、`run_crv13_m4_dr_low_energy_audit.py`、`run_crv13_m4_regression.py`、`run_crv13_m4_assets.py`、`render_crv13_m4_report.py`；新增 FAC 输入 `scripts/fac_inputs/crv13_m4_ce_hh.py`、`crv13_m4_ce_hh_split.py` 与运行脚本；新增 L3 模块 `src/arspectwin/kinetics/detailed_balance_evaluation.py`；`cr_superlevel_reduction.py` 增加 `degeneracy_override` 可选参数；`run_crv13_m3_exact_reduction_study.py` 增加可选 `--assembly/--explicit-model/--reduced-model/--tracked/--milestone/--date` 参数（默认行为不变）；新增测试 `tests/test_crv13_m4_closure.py`、`tests/test_crv13_m4_detailed_balance.py`；新增 M4 摘要、报告与资产清单；同步 README/ARCHITECTURE/project_status/plan/TASKS。
### 能力
- 对级缺失通道优先级；HI_BASE↔HI_FG 全 12384 对高态间 CE 与 M4 模型；六组控制对照；M2 数据精确约化/简并度/被移除跃迁/求值温度详细平衡重建；低能 DR 审计；M4 12 工况 A/B 段回归与密度反馈分离。
### 命令与结果
- 运行 `run_crv13_m4_missing_channel_priority`、`run_crv13_m4_highhigh_assembly`、`run_crv13_m4_control_sixgroup`、`run_crv13_m4_reduction_audit`、`run_crv13_m4_detailed_balance`、`run_crv13_m4_dr_low_energy_audit`、`run_crv13_m4_regression`、`run_crv13_m4_assets`、`render_crv13_m4_report`：均 `PASS_RESEARCH_CANDIDATE`。
- `run_crv13_m3_exact_reduction_study --assembly docs/CRV13_M2_ASSEMBLY_SUMMARY.json --explicit-model M2E20_ce11_explicit --reduced-model M2R20_ce11_reduced --tracked docs/CRV13_M4_EXACT_REDUCTION_SUMMARY.json`：`PASS_RESEARCH_CANDIDATE`。
- 独立只读审查（固定 e88d39e）3 项 Required（M4-01 现有配对口径、被移除跃迁 A 占比权重口径、详细平衡排除分类）与相关 Minor 已修复并重算：M4-01 现有 33405 + 缺失 93855 = 127260；M4-03 Control 补齐全部 36462 条缺失过程（显式 -1.031/-0.853/-1.884pp）；M4-04 被移除跃迁高-高约化带统计权重 A 占比 43.20%（未加权 38.86%，通量 0.017–0.063%）；M4R20 排除 1104 = 606 聚合 + 498 既有偏离；资产清单 33 项。
- `.venv/Scripts/python.exe -m pytest tests/test_crv13_m4_closure.py tests/test_crv13_m4_detailed_balance.py tests/test_crv13_m3_exact_reduction.py tests/test_crv13_m2_m3_closure.py -q`：37 passed；全量 CI 等价 `pytest -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv"`：3937 passed、38 skipped、420 deselected、6 warnings（1372.41 s）；ruff 全通过、mypy 533 文件 0 问题、架构守卫 19/19、教材检查通过；独立只读复核（c32b8fb）APPROVE。
### 科学影响
- 高态间碰撞 HI_BASE↔HI_FG 的实测加入使 Te1.5 ne1e18 ArI 变化约 -8.3pp、准中性 -10.0pp，证明该类缺失通道不可再以假设代理代替；六组补充与原五组替换效应量级相当；M2 数据精确消元、简并度变体、被移除跃迁与求值温度详细平衡重建均给出量化边界；M4 回归 B 段显式 8/12、约化 12/12，A 段 0/12，未优于 v1.2 6/12，保持 v1.2 默认。
### 已知问题与未运行项
- 仅完成 HI_BASE↔HI_FG 一类高态间 CE；HI_SPD↔HI_FG、HI_SPD 内部/跨段、HI_FG 内部未算；低能 DR 终态无本地可靠数据；紧凑结构约 -0.15 eV 能级偏移与 38 个近简并翻转块属结构敏感性；生产求解器仍为线性插值。
### 接续计划
- 任务与起始提交：M4 审查固定提交 e88d39e（审查后修复 c32b8fb，最终文档提交见分支 HEAD）｜全新只读审查会话｜核对 M4 数据/模型/控制/约化/回归/资产哈希并闭合 Critical/Required｜下一轮按 M4-01 优先级继续 HI_SPD↔HI_FG 与 HI_SPD 内部高态间 CE，并评估按详细平衡在求值温度重建；仍不扩展 n>20。

## 2026-12-26 CR v1.3 M5 公平截断对照、能级身份与修正模型审计

### 改动
- 新增 `scripts/run_crv13_m5_fair_cutoff.py`、`run_crv13_m5_level_identity.py`、`run_crv13_m5_corrected_assembly.py`、`run_crv13_m5_detailed_balance_m4.py`、`run_crv13_m5_dr_audit_m4.py`、`run_crv13_m5_assets.py`、`render_crv13_m5_report.py`；新增 FAC 探针 `scripts/fac_inputs/crv13_m5_split_basis_probe.py`、`run_crv13_m5_split_basis_probes.sh`；新增测试 `tests/test_crv13_m5_closure.py`；新增 M5 摘要、报告与资产清单；同步 README/ARCHITECTURE/project_status/plan/TASKS。
### 能力
- 含同源高态间碰撞的公平 C10 截断对照；BasisTable 混合重叠能级身份核验与 9g J=8 修正装配；打印公式/bf-fb/跨结构独立速率核验；修正模型上的精确消元、详细平衡与 DR/RR 物种分解审计。
### 命令与结果
- 运行 `run_crv13_m5_corrected_assembly`、`run_crv13_m5_fair_cutoff`、`run_crv13_m5_level_identity`、`run_crv13_m5_detailed_balance_m4`、`run_crv13_m5_dr_audit_m4`、`run_crv13_m5_assets`、`render_crv13_m5_report` 与 `run_crv13_m3_exact_reduction_study --assembly docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json --explicit-model M5E20_hh_explicit --reduced-model M5R20_hh_reduced --tracked docs/CRV13_M5_EXACT_REDUCTION_M4_SUMMARY.json`：均 `PASS_RESEARCH_CANDIDATE`。
- WSL `bash scripts/fac_inputs/run_crv13_m5_split_basis_probes.sh`：9 个 split 结构 BasisTable 生成完成，能级与冻结 M4 split lev 逐一一致。
- 独立只读审查（首次固定 c03d563）：0 Critical / 2 Required（chunk1 split group2 实为指数 68/69 且补充结构未修正、报告存在未渲染占位符）+ Minors；修复提交 `9f2338f`：身份审计按结构自动检测互换并修正全部 11 个结构（失配 0）、chunk1 跨结构比较改用修正映射（总绝对差/参考 0.74%、>10% 对 399）、报告占位符修复并加断言、资产 40 项 597641523 字节；复核（固定 9f2338f）APPROVE（非阻塞建议 1e-6→1e-5 pp 措辞已在最终文档提交修正）。
- `.venv/Scripts/python.exe -m pytest tests/test_crv13_m5_closure.py tests/test_crv13_m4_closure.py tests/test_crv13_m4_detailed_balance.py tests/test_crv13_m3_exact_reduction.py tests/test_crv13_m2_m3_closure.py -q --no-header`：45 passed；全量 CI 等价 `pytest -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv"`：3945 passed、38 skipped、420 deselected、6 warnings（1369.61 s）；ruff 全通过、mypy 533 文件 0 问题、架构守卫 19/19、教材检查通过。
### 科学影响
- 公平 C10_hh 对照表明旧 A 段 0/12 中碰撞数据更新贡献显著（Te1.5 ne1e18 +14.914pp、准中性 +21.938pp），公平 A 仍仅 3/12，v1.3 未收敛；混合系数核验发现并修正 M4 分块映射中两个 9g J=8 近简并态互换（96 对/192 条过程，最大速率变化 97.9%）；修正模型上精确消元/详细平衡/DR 审计全部通过，DR 与 RR 首次按 ArII→ArI 与 ArIII→ArII 分开（M5E20 固定 Te1.5 ne1e18 DR 1.306e16，份额 1.441%）。
### 已知问题与未运行项
- 紧凑/分组结构省略低态组态导致自重叠最低 0.701；chunk1 跨结构速率中位差 1.43%、p95 30.1%；bf/fb 弱块最大相对差 15–35%；公平 A 仍 3/12；HI_SPD↔HI_FG、HI_SPD 内部/跨段、HI_FG 内部高态间 CE 未算；低能 DR 终态无本地可靠数据；生产求解器仍为线性插值；冻结 M4 摘要/模型未改，M5 修正模型仅为研究候选。
### 接续计划
- 任务与起始提交：M5 审查固定提交 c03d563（审查后修复 9f2338f，最终文档提交见分支 HEAD）｜全新只读审查会话｜核对 M5 公平对照/身份修正/审计与资产哈希并闭合 Critical/Required｜下一轮按 M5-02 独立速率敏感性继续评估剩余高态间 CE 类（HI_SPD↔HI_FG、HI_SPD 内部、HI_FG 内部）或对 9g 类近简并态扩展更高精度结构/混合核验；仍不扩展 n>20、不宣称 v1.3 收敛。

## 2026-12-26 CR v1.3 M6 高态碰撞数据闭合与统一模型回归

### 改动
- 新增 `scripts/run_crv13_m6_missing_priority.py`、`run_crv13_m6_deviation_repair.py`、`run_crv13_m6_unified_assembly.py`、`run_crv13_m6_regression.py`、`run_crv13_m6_assets.py`、`render_crv13_m6_report.py`；新增 FAC 输入 `scripts/fac_inputs/crv13_m6_ce_spd.py`、`crv13_m6_ce_fg.py`、`crv13_m6_ce_fg_pair.py`、`crv13_m6_ce_fgspd.py`、`crv13_m6_ce_low.py` 与运行脚本 `run_crv13_m6_*.sh`、`crv13_m6_resume_watcher.sh`；`cr_superlevel_reduction.py` 新增可选 `drop_direction_conflicts` 与 `preserve_unmapped_processes`；新增测试 `tests/test_crv13_m6_closure.py`；新增 M6 摘要、报告与资产清单；同步 README/ARCHITECTURE/project_status/plan/TASKS。
### 能力
- M5E20 缺失对重筛与截断公共数据核对；29 个分块 FAC CE（s/p/d 跨段、FG 内部跨组态、高优先 FG↔s/p/d、低态）与续算；ArII/ArIII 498 对详细平衡偏离修复；M6 统一显式/约化模型装配（含非映射过程保留与正确反转能序详细平衡）；12 模型 12 工况回归、公平 A/B 段、修复/新 CE 分离、通道批次边际影响、净通量相消诊断与近简并速率敏感性。
### 命令与结果
- WSL `bash scripts/fac_inputs/run_crv13_m6_all.sh` 与 `run_crv13_m6_missing_jobs.sh`：29 个源结构全部完成（25 主分块 + fg6 拆 5 个单组态对）。
- 运行 `run_crv13_m6_missing_priority`、`run_crv13_m6_deviation_repair`、`run_crv13_m6_unified_assembly`、`run_crv13_m6_regression`、`run_crv13_m6_assets`、`render_crv13_m6_report`：均 `PASS_RESEARCH_CANDIDATE`。
- 独立只读审查（固定 9d08540）：1 Critical / 3 Required（C1 约化丢失 43,786 条非映射显式过程、R1 反转能序详细平衡系数方向、R2 近简并巨速率未披露/敏感性、R3 报告 FGSPD 计数 0）与 Minors；修复提交 `0e889f6`（约化保留 61,993 条非映射过程、M6R20 63,835/M6R15 62,905、24 个 M6 反转块改用 g_high/g_low 并反算核验 4.0e-16、近简并审计与 M6E20_gapcut_0p01 敏感性模型、报告计数/格式修复）；复核（固定 0e889f6）仅要求清理报告布尔/列表与重复赋值，清理于 `fbb3df0` 后最终复核 APPROVE。
- `.venv/Scripts/python.exe -m pytest tests/test_crv13_m6_closure.py tests/test_crv13_m5_closure.py tests/test_crv13_m4_closure.py tests/test_crv13_m4_detailed_balance.py tests/test_crv13_m3_exact_reduction.py tests/test_crv13_m2_m3_closure.py -q --no-header`：51 passed；全量 CI 等价 `pytest -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv"`：3951 passed、38 skipped、420 deselected、6 warnings（1375.16 s）；ruff 全通过、mypy 533 文件 0 问题、架构守卫 19/19、教材检查通过。
### 科学影响
- 固定 n≤20 内新增 38,889 对 FAC CE（M6E20 174,833 过程）；M5→M6 显式关键工况 ArI 变化 -0.285pp（Te1.5 ne1e17，主非弱线 36.4% 仍超 10%）、-0.916pp（Te1.5 ne1e18）、-1.199pp（准中性），整体小于 M4 高态间碰撞效应（-2.86/-8.33/-9.96pp）；Te1.5 ne1e17 仍为主要阻塞工况；近简并敏感性显示剔除 <0.01 eV 新对后 Te1.5 ne1e17 主非弱线 35.6% 仍超 10%、ne1e18/quasi 仍通过，主结论不由巨速率单独造成；公平 A 显式由 M5 3/12 变为 1/12，v1.3 未收敛；约化 M6R20 在 Te1.5 ne1e18/准中性通过但 Te1.5 ne1e17 +7.005pp 未过（低密度约化偏差）。
### 已知问题与未运行项
- 剩余缺失约 42,582 对（HI_SPD 内部 16,770、其余 FG 组态↔s/p/d 24,960、FG 同组态 792、低态 46、LOW→HI_FG 14）；近简并高 Rydberg 速率对能隙敏感（主模型保留、敏感性已列）；冻结 M4/M5 既有 38 个反转块未改写；约化 R20 18 个方向冲突与低密度约化偏差；M6A 修复为理论一致化变体；低能 DR 终态、n>20、RR 尾部、Ar II 激发态电离与实验未闭合；生产求解器仍线性插值。
### 接续计划
- 任务与起始提交：M6 审查固定提交 9d08540（修复 0e889f6，最终文档 fbb3df0；复核 APPROVE）｜全新只读审查会话｜核对 M6 FAC 分块覆盖、映射、偏离修复、统一/约化模型、回归与资产哈希并闭合 Critical/Required｜下一轮按 M6 覆盖表继续剩余高态碰撞（HI_SPD 内部、其余 FG↔s/p/d、FG 同组态）并优先解决 Te1.5 ne1e17 主非弱线阻塞、低密度约化方向冲突/约化偏差与近简并速率全结构对照；仍不扩展 n>20、不宣称 v1.3 收敛。
## 2026-12-26 CR v1.3 M7 碰撞网络最终收口、约化/物理验收与 Ar II 尾部准备

### 改动
- 新增 `scripts/run_crv13_m7_model_control.py`、`run_crv13_m7_line_blocking.py`、`run_crv13_m7_unified_assembly.py`、`run_crv13_m7_reduction_validation.py`、`run_crv13_m7_highprec_comparison.py`、`run_crv13_m7_ar2_tail_preparation.py`、`run_crv13_m7_regression.py`、`run_crv13_m7_near_degenerate_sensitivity.py`、`run_crv13_m7_assets.py`、`render_crv13_m7_report.py` 与 FAC 输入脚本；`scripts/run_crv13_m6_unified_assembly.py` 增加可选 `auto_swap` 混合重叠自动互换映射（默认关闭）。
### 能力
- M7 用聚焦结构完成剩余 FAC 碰撞网络收口、阻塞谱线精确伴随线性响应分解、精确消元/统计约化误差与丢失通量量化、小样本完整结构高精度对照、Ar II 激发态电离/RR/DR 尾部数据盘点、12 工况回归与近简并敏感性，并生成报告与可恢复资产清单。
### 命令与结果
- 关键运行：M7-01 PASS；M7 统一装配 PASS（42,567 对新增、60 源、M7E20 259,967 过程）；M7-03 PASS；M7 精确消元 PASS；M7-04 约化验收 PASS；高精度对照 PASS；Ar II 准备 PASS；M7-05 回归 PASS；近简并敏感性 PASS；资产清单 PASS（221 项、1,737,782,839 字节）；M7 测试 8 passed；ruff 全通过、mypy 533 文件 0 问题、架构守卫 19/19、教材检查通过；全量 CI 等价 pytest 3959 passed/38 skipped/420 deselected/6 warnings in 1360.52s。
### 科学影响
- M6→M7 显式 Te1.5 ne1e17 ArI +7.137pp、主非弱线 16.34%、净高态率 67.64% 未过；ne1e18 +1.882pp、quasi +2.490pp 主非弱线仍超 10%；公平 A 显式 4/12、B 显式 4/12、B 约化 3/12、联合 4/12；边际主因为 spd_internal 累计 +6.9921pp（增量 +6.9852pp），其次 fgspd +0.1521pp；剔除 M7 新增 <0.01eV 8,584 条过程后 Te1.5 ne1e17 +3.633pp（主非弱线 9.29% 通过，但 2pp 与净高态率 32.14% 未过），ne1e18/quasi 通过；高精度对照（M6 spd4 vs 261 级完整结构，未覆盖 M7 focused 结构）显示结构敏感性不限于近简并（普通能隙约 0.176/0.179 eV 的对最大相对差 252.94/117.54，近简并对最大 8.15/2.38）；R20 低密度净高态率误差 54.91% 未过；保持 v1.2 默认，不宣称 v1.3 收敛。
### 已知问题与未运行项
- 近简并速率结构敏感性（仅 2 个小样本高精度对照，需完整结构/方法复核）；约化低密度偏差与方向冲突聚合丢失；低态剩余 15 对（14 对 4s(J=0)→FG 无正速率块 + 1 对 4s–4p 零速率）；Ar II 激发态电离 35 态专用数据缺口；RR/DR n>20 尾部、43 个激发态母态与 DR 终态分布未闭合；冻结 M6E20 保留原 38 个继承反转块；全量 CI 等价 pytest 3959 passed/38 skipped/420 deselected/6 warnings in 1360.52s、ruff/mypy 533 文件/架构守卫 19/19/教材检查通过；二次只读复核 23edfee APPROVE。
### 接续计划
- 任务与起始提交：M7 码与证据固定提交 23edfee（二次只读复核 APPROVE）｜全新只读会话（模型 ID 由接手者核实）｜只读复核与定向测试｜选择理由：本轮新增碰撞数据更改了动力学且近简并敏感性与 maxpp 7.137pp 等科学风险高，需核对 FAC 覆盖/映射、装配/回归、资产哈希与报告并闭合 Critical/Required｜交付与验收：固定提交复审记录、Ruff/mypy/定向 pytest/verify_textbook 与全量 CI 等价测试一致；下一步按 M8 数据准备优先补 Ar II 激发态电离 35 态专用数据、RR/DR n>20 尾部与 DR 终态约束，并用完整结构复核近简并速率；仍不扩展 n>20 生产模型、不宣称 v1.3 收敛。

## 2026-12-26 CR v1.3 M8 复合/电离尾部闭合、DR 终态约束与物理验收

### 改动
- 新增 M8 FAC 输入脚本 `crv13_m8_ar2_t03_ci.py`、`crv13_m8_rr_tail.py`，分析脚本 `run_crv13_m8_ar2_ionization.py`、`run_crv13_m8_rr_tail.py`、`run_crv13_m8_dr_terminal_constraints.py`、`run_crv13_m8_assets.py`、`render_crv13_m8_report.py` 与 `tests/test_crv13_m8_closure.py`。
### 能力
- M8 用密网格 FAC CI 闭合 21/35 个 Ar II 激发态电离缺口态并重建全部 63 条配对 TBR；计算并归一化高 n RR 尾部 n=21..26；量化 DR 终态分配与总通量守恒约束；生成报告、测试与隔离资产清单。
### 命令与结果
- M8 电离闭合 PASS（21/35 关闭、14 剩余、63/63 TBR 重建）；RR 尾部 PASS（18 正组态、1.67% tier15）；DR 终态 PASS（3 情景、通量守恒误差 ≤2.94e-16）；资产 PASS（17 项、468,340,415 字节）；M8 测试 5 passed；ruff 全通过、mypy 533 文件 0 问题、架构守卫 19/19、教材检查通过；全量 CI 等价 pytest 3964 passed/38 skipped/420 deselected/6 warnings in 1361.82s。
### 科学影响
- Ar II 缺口态新 FAC 总率相对旧场景中位高 3.762 倍，但关键工况电荷分数变化仅 0.00116 pp、判据全部通过；FAC 总率含额外 1D2/1S0 终态已披露；RR 尾部 n=21..26 按简并度 6 归一占 tier15 1.67%，但能级阈值畸变使壳层率约为 n19 趋势 2.4 倍，仅探索性估计；DR 终态分配最大 ArI 变化 0.0060 pp；默认模型和 CR 结论不变，未宣称 v1.3 收敛。
### 已知问题与未运行项
- 14 个 Ar II 电离缺口态（T03 + 高价 3d/5s/4d）、4s/4p 研究候选映射需独立复核；n≥27 RR 无块、n21..26 阈值畸变与高-l 尾部未闭合；无本地 ADF09 态分辨数据；M8 聚焦结构与完整结构速率对照未做。
### 接续计划
- 任务与起始提交：M8 码与证据固定提交 ef982ba（二次只读复核 APPROVE；后续文档/清理提交同步）｜全新只读会话（模型 ID 由接手者核实）｜只读复核与定向测试｜选择理由：新 FAC 电离数据、RR 尾部畸变与 DR 终态约束有科学风险，需核对映射、TBR、归一化、报告/资产与文档并闭合 Critical/Required｜交付与验收：固定提交复审记录、Ruff/mypy/定向 pytest/verify_textbook/全量 CI 等价测试一致；下一步进入 M9 完整结构复核、剩余 Ar II 电离/高-l 尾部与完整 CR 稳态、瞬态和光谱验收；不自动合并、不宣称 v1.3 收敛。


## 2026-12-27 CR v1.3 M9 Ar I/Ar II 闭合可用版

### 改动
- 新增 M9 FAC 输入 `scripts/fac_inputs/crv13_m9_ce_spd_within_fullband.py` 与运行脚本；分析脚本 `run_crv13_m9_ionization_branch_tbr.py`、`run_crv13_m9_spd_internal_priority.py`、`run_crv13_m9_tail_recombination.py`、`run_crv13_m9_dr_sensitivity.py`、`run_crv13_m9_acceptance.py`、`run_crv13_m9_release.py`、`run_crv13_m9_assets.py`、`render_crv13_m9_report.py` 与 `tests/test_crv13_m9_closure.py`；修正 M7 单位/重复加权与 M8 便携/本地验收拆分。
### 能力
- 建立唯一 M9 560 态/260,051 过程显式研究候选（分支电离/TBR + 同 n 完整带替换），完成尾部/复合缺口量化、DR 额外敏感性、12 工况+离网格+瞬态验收、模型注册/隔离恢复/统一入口端到端示例与资产清单。
### 命令与结果
- M9-01 M7 摘要重算/测试/资产 PASS；M9-03 分支 TBR PASS（105+105，替换 63+63；9/105 无块零值已披露）；M9-02 PASS（同 n 3,250 对完整带替换，模型 SHA `f1d190bb88d346722b7d862418c4d3f503e777c5ae3851c10a227c206b5e8dcd`）；M9-03 尾部/复合 PASS；M9 DR D PASS（守恒 1.5e-14）；M9-04 PASS（12/12 vs M8，公平 A/B 4/12、4/12）；M9-05 发布/隔离恢复/统一入口 PASS；资产 42 项/504,302,380 字节。
- M7–M9 closure tests 23 passed（M9 9、M7 8、M8 6，含本地资产校验）；ruff 全通过、mypy 533 文件 0 问题、架构守卫 19/19、教材检查通过；全量 CI 等价 pytest 3971 passed、1 failed（test_m1_recovery_results_browser.py::test_http_read_only_headers_byte_exact_download_and_origin 套接字超时，单独复跑 1 passed）、38 skipped、422 deselected、6 warnings（1370.75 s）；二次独立只读复审 APPROVE。
### 科学影响
- 分支电离/TBR 对 M8 最大影响 2.43e-08 pp；同 n 完整带替换对前置模型最大 0.03347 pp（判据全过）；M9 vs M8 12 工况 12/12；跨 n 13,520 对仍 focused；RR 尾部经验占 tier15 0.686%；剩余 14 电离缺口通量 7.17%；43 复合母态上界/基态 RR 1.25e-06；DR D 情景最大电荷变化 0.169 pp；默认仍 crv12_306state。
### 已知问题与未运行项
- 跨 n s/p/d 13,520 对完整带重算、14 个 Ar II 电离缺口态、43 个激发母态态分辨 RR/DR、n>20/高-l 尾部、DR 态分辨与实验 E4–E6 未闭合；连续域未由 12 工况推断；M9 为研究候选非默认。
### 接续计划
- 任务与起始提交：M9 提交与证据（独立只读审查后固定）｜全新只读会话｜只读复核与定向测试｜核对 M9 分支/TBR、完整带替换、DR/尾部、验收、注册/隔离恢复/资产哈希及 M7 修正；下一轮优先跨 n 高 flux 对完整带重算、剩余 14 个电离态与 43 个复合母态数据，不自动合并、不宣称 v1.3 收敛。

## 2026-12-27 CR v1.3 M10 最后一次集中物理收口

### 改动
- 新增 M10 跨 n FAC 输入与运行脚本、`run_crv13_m10_ar2_3d_gap.py`、`run_crv13_m10_spd_cross_fullband.py`、`run_crv13_m10_tail_variants.py`、`run_crv13_m10_acceptance.py`、`run_crv13_m10_release.py`、`run_crv13_m10_assets.py`、`render_crv13_m10_report.py`、`tests/test_crv13_m10_closure.py`；修改 `cr_metrics.py` 返回 `line_of_sight_m` 与 `crv1_run.py` 暴露 `--los-m`。
### 能力
- 完成同源截断适用域、LOS/瞬态守恒/独立瞬态、跨 n 完整带替换、3d 缺口闭合、尾部变体对照、M10 最终模型冻结与注册/跨目录恢复/统一入口交付。
### 命令与结果
- M10 3d 缺口 PASS（5 态闭合，剩余 9 态份额 0.0051%）；跨 n 完整带 PASS（20 对/13520 对）；尾部变体 PASS（2 变体、缺失分支 14 条审计）；验收 PASS（有限域 4/12，A/B 各 4/12、4/12，M10 vs M9 12/12）；发布/隔离恢复 PASS；资产 122 项/515,310,280 字节。
- M7–M10 closure tests 31 passed（M10 8、M9 9、M8 6、M7 8，含本地资产校验）；ruff 全通过、mypy 533 文件 0 问题、架构守卫 19/19、教材检查通过；全量 CI 等价 pytest 3979 passed、38 skipped、423 deselected、6 warnings（1374.32 s）；独立只读复审：首轮 1 Required（四份文档字节数）+若干 Minor 已修复并同步刷新资产清单（122 项/515,310,280 字节），二次复审 APPROVE（无 Critical/Required）
### 科学影响
- 跨 n 完整带替换后最终 M10 物理更新 12 工况判据 12/12（最大电荷变化 0.42298 pp）；3d 缺口剩下 0.0051% 通量；尾部变体最大电荷变化 ≤1.78e-01 pp；同源截断有限域 4/12，受限工况误差上界最大 10.60 pp；默认仍 crv12_306state。
### 已知问题与未运行项
- T03+8 个 AKD87 4d/5s 缺口态、经验尾部 sink 代理、DR 态分辨终态、受限 8 工况与连续域、实验 E4–E6 未闭合；M10 为研究候选非默认。
### 接续计划
- 任务与起始提交：M10 提交与证据（独立只读审查后固定）｜全新只读会话｜只读复核与定向测试｜核对同源截断适用域、LOS/瞬态守恒、跨 n 完整带、3d 缺口/尾部变体、注册/跨目录恢复与资产哈希；下一轮优先剩余 9 个 Ar II 缺口态、态分辨 RR/DR 与受限工况边界，不自动合并、不宣称 v1.3 收敛。

## M10 Integration & Research Readiness

1. 改动。分支 `codex/crv13-m10-research-readiness` 从 PR #72 的合并点 `fb9785e` 创建。收紧 M9/M10 适用域解释，交付共享研究运行入口、既有工作台模型选择、完整谱线导出和独立恢复。原模型与科学证据字节保留。
2. 能力。显式加载 M10 560 态，输出布居、价态、86,260 条辐射线、本征谱密度和虚拟仪器期望计数。校验和源失败不可推断为零或静默回落。区分相邻更新、同源截断、数值验收、实验验证和生产准入。
3. 验证。用独立目录恢复 122 项、515,310,280 字节，保留 20 个同名日志的目录身份。真实固定密度主域、受限域、两种仪器分辨率和准中性结果已运行。完整证据、最终 CI 与复审以 PR 对固定提交的验收记录为准。
4. 科学影响。默认仍为 CR v1.2。M10 是有限工况的理论研究候选。历史 12/12 物理更新与 4/12 同源截断独立披露；不改阈值、实验门禁及冻结模型。
5. 未闭合。9 态的专门电离、14 块缺失分支、高 n / 高 l、DR 终态分配及部分低态逐态覆盖见 [科研收敛报告](../docs/CRV13_M10_RESEARCH_READINESS.zh.md)。待补证据按科学研究任务保留。合并独立审批。
6. 接续建议。最终固定 SHA｜Codex Desktop｜推荐 `gpt-6.3-astra`，以接手时可用型号为准｜`high` 全新只读审查｜验证模型、验收语义与工程链路｜独立复审与同 SHA CI；科研使用限于报告列明的范围。当前实际实现为 Codex GPT-6，无法从宿主确认其版本化 ID。

## 2026-12-27 McElroy 2024 Ar II 权威数据接入与受控模型替换

1. 改动。分支 `codex/ar2-mcelroy-2024-ingest`（基于 `codex/crv13-m10-research-readiness`）新增 `arspectwin.atomic.adf_parsers.parse_adf04_fixed_ityp3`、Atomic Data Hub `mcelroy_ar2_2024_correct_bp_3` 注册与 `mcelroy_ar2_adf04_fixed` 适配、`born_bethe_limit` 可选字段、`adf04_fixed_rate_processes_from_parsed` Υ→SI Maxwellian 速率转换；新增 `scripts/run_mcelroy_ar2_source_audit.py`、`run_mcelroy_ar2_mapping_audit.py`、`run_mcelroy_ar2_single_factor.py`、`run_mcelroy_ar2_250_state_comparison.py`、`run_mcelroy_ar2_release.py`、`render_mcelroy_ar2_report.py`、`tests/test_mcelroy_ar2_ingestion.py`；新增来源记录、数据清单、六份摘要/报告与模型注册/数据清单条目，更新许可/引用/README/docs/状态/架构/冻结资产测试共享清单漂移白名单。原始 DAT 保持本地忽略，不新增平行数据架构、UI、论文或高价态。
2. 能力。完成作者授权 ADF04 ITYP=3 固定列来源接入、有符号 Born/Bethe 极限与严禁空白切分解析、Υ→SI 速率及详细平衡校验、M10 原 45 个 Ar II 态 LSJ/宇称/母项/NIST 能量身份映射、45 态单因素统一 560 态研究候选、12 工况/瞬态/关键 ArII 谱线/价态回归、独立 250 态内部 CR 截断/级联对照、M9 旧适用域误标核对与默认模型边界约束。
3. 命令与结果。源审计/映射/单因素结构/250 态/发布摘要均为 `PASS_RESEARCH_CANDIDATE`；固定 2 pp/10% 回归 0/12 FAIL（最大价态变化 0.886 pp、可见 NIR 最大 80.62%、12/12 关键线比超限）；McElroy targeted tests 14 passed（含本地 raw/processed 3 项及新增 M9 适用域回归测试），ruff 全通过，mypy 534 文件 0 问题，教材检查/全栈 verify 通过；全量 CI 等价 pytest 4008 passed、38 skipped、426 deselected、6 warnings（1539.66 s；新增 M9 回归测试随后定向通过）；独立只读复审 APPROVE（固定提交 192b92c；全新只读会话；Critical 0/Required 0/Suggestion 4；已补充报告与测试说明）。默认保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`）。
4. 科学影响。McElroy 2024 内部速率替换相对旧 OPEN-ADAS 45 态来源显著改变 ArII 关键线比（下降 21%–39%）与可见发射（最大 80.62%），单因素候选未通过冻结收敛预算，不能作为默认；250 态内部对照显示 45→250 对已有 45 态布居与关键线比影响较小（≤3.98e-5、≤4.70%），但新增 205 态带来 9,493 条可见线与可见总和 -11.58% 到 +34.78% 变化，跨价态未闭合故不晋升。全部为理论/评估研究候选，不构成实验验证。
5. 已知问题与未运行项。单因素回归验收未通过，需负责人审查物理差异/标准后再决定后续；250 态 205 新态跨价态连接未物理计算或闭合近似完成，未置零、不宣称闭合；NIST A 优先保留但源 A 比值跨度大；ColRadPy 空白读取丢失负极限符号；未做 UI/论文/高价态/实验 E4–E6。
6. 接续计划。任务与起始提交：审查固定提交 192b92c（后续仅补充报告/测试说明的文档提交不改变模型与数据）｜Codex Desktop，推荐 `gpt-6.3-astra` 或接手可用同代模型｜`high` 全新只读独立审查｜核对固定列解析/详细平衡、45 态逐态映射、45 态单因素回归失败披露、250 态不晋升与默认模型不变｜固定 SHA、证据目录、全量 CI 与独立审查记录；本轮实现 Qoder Desktop（宿主未提供可对外版本化模型 ID），不自动合并。

## 2026-12-27 R2 架构收口（McElroy45 优先研究系统）

1. 改动。分支 `codex/r2-mcelroy-architecture-closure` 基于 main `c71fc35`：`cr_research.py` 增加注册表驱动模型目录、模式/硬温度域校验、关键线/主要线/模型范围/许可字段；`scene_lab.py` 新增 models 端点并移除 research 白名单；`cr_model_registry.py` 增加 bundle 打包/恢复；`kinetic_adapters.py` 增加可选零能隙审计；新增 `atomic/mcelroy_product.py`、`scripts/build_mcelroy_ar2_data_product.py`、`run_r2_mcelroy_truncation.py`、`run_r2_mcelroy_evidence.py`、`run_r2_250_internal_audit.py`、`verify_r2_integration.py`、`render_r2_report.py`；CLI 新增 `cr-models/cr-restore/cr-package`；`CRResearchPanel.tsx`/API service/API 类型更新，真实浏览器 e2e 增加；注册表/数据清单登记 250 内部模型并补充证据/警告元数据；更新旧报告绝对变化表述、README/ARCHITECTURE/project_status/CHANGELOG/plan/tests。
2. 能力。统一三端模型入口与条件/观测身份；统一数据产品构建与 hash-locked bundle 独立目录恢复；McElroy45 981+9 通道比较、关键线/详细平衡/光谱物种归因；当前模型哈希绑定同源截断验收（有限域 2/12）；250 态内部对照正式登记及 205 新态跨价态/等能/极小 A/既有缺口清单；README 提供唯一当前科研使用说明与数据缺口表。
3. 命令与结果。数据产品/同源截断验收/证据/250 审计/集成摘要均 PASS；ruff 全通过、mypy 535 文件 0 问题、textbook PASSED；架构 19/19；前端 unit 23 passed、e2e 10 passed (1.1m)；真实资产 CLI/API/浏览器一致与显式拒绝通过；本地 Python 3.13 CI 等价全套 4021 passed, 38 skipped, 427 deselected, 6 warnings in 1619.11s (EXIT=0)；独立只读复审 APPROVE（固定提交 de25976；全新只读会话；Critical 0/Required 0/Suggestion 6，无阻塞项）；本机无 Python 3.12，远端 CI matrix 3.12/3.13 推进后记录。
4. 科学影响。McElroy45 可见谱变化主要由 981 对共同通道来源替换驱动（可见 NIR 绝对相对变化最大 80.62%，带符号为下降），新增 9 对贡献 <1.2%；434.93/480.74 nm 身份/单位/NIST A 优先一致；网格温度详细平衡严格、离网格线性插值残差已量化；同源截断有限域 2/12，与来源敏感性 0/12 分开；250 态内部对照保持物理等价但无跨价态闭合，205 新态未置零不晋升；全部为理论候选，不宣称生产准入或全面物理收敛，默认仍 crv12_306state。
5. 已知问题与未运行项。205 新态跨价态全部缺口；9 个剩余态 legacy 非零但无专门 FAC；14 条缺失分支零占位；7 对等能碰撞受核心正能隙 schema 限制暂不纳入求解表；离网格插值与 log-T 敏感性未做；NIST/McElroy A 差异；实验 E4–E6 与生产准入未做；本机无 3.12 解释器，3.12 由 CI matrix 验证。
6. 接续计划。任务与起始提交：审查固定提交 de25976（后续仅补充文档/架构合规报告）｜Qoder Desktop，推荐 Codex Desktop/`gpt-6.3-astra` 或接手可用同代模型｜`high` 全新只读审查｜核对统一入口/三端一致、bundle 独立恢复、McElroy 证据与截断证据 hash 绑定、250 内部登记/缺口披露、默认不变及文档缺口表｜固定 SHA、证据目录、全量/本地真实数据测试与独立审查记录；本轮实现 Qoder Desktop（宿主未提供可对外版本化模型 ID），不自动合并。


## R2 最终交付与架构冻结（承接已合并的 PR #75）

1. 改动。起点 `24e4c37`。共用速率求值器、资产打包恢复、证据加载、科研工作台文案和三端隔离验收已整改。
2. 能力。两个 McElroy 模型仅允许 15 个表节点，返回温度策略和有证据的截断差异。资产数据与溯源由仓库清单校验。
3. 命令与结果。`python -m scripts.run_r2_mcelroy_truncation --freeze-evidence reports/r2-final-freeze/truncation.json` 复算 36 次，三种截断模型各 12 工况。Python 3.12 与 3.13 定向回归均通过，Ruff、mypy、Markdown、19 项架构守卫和前端构建通过。最终独立三端日志与精确提交的 CI 结论见交付记录。
4. 科学影响。同源 2/12、来源变更 0/12 分列。McElroy45 净通量绝对差随模型、基线和求值策略绑定。1.75 eV 是表节点，1.3 和 1.7 eV 用于拒绝回归。
5. 已知问题。205 新态跨价态数据、7 对等能碰撞、9 个剩余电离态与 14 个缺失 FAC 分支仍见缺口表。原 PR 的远程 Codex 评论报告审查未完成，最终候选另行复审。
6. 接续计划。最终候选提交｜Codex Desktop｜`gpt-6.3-astra`（推荐，实际复审继承会话模型）｜全新独立只读、高推理｜检查恢复原子性、速率门控和证据身份｜最终 SHA、独立三端实跑与双版本 CI 齐备后停止。

## R2.1 科研使用能力完善

1. 改动。起点 `9055045`，新增离线温度、三模型谱和缺口脚本、4 项便携回归及实算手册。冻结的模型文件、速率逻辑、缺口证据与前端均未更改。
2. 能力。四模型从独立资产根恢复。严格、受限及虚拟仪器实跑具有三端导出证据。三模型在共享工况输出完整谱线、布居、200–1100 nm 光谱及亚波段仪器对照。
3. 命令与结果。实际命令见 `docs/R2_1_RESEARCH_WORKFLOW.zh.md`。本地 51 项相关回归、Ruff、mypy、19 项架构守卫和教材校验通过。R2 主线双版本 CI 通过，R2.1 为本地研究提交。
4. 科学影响。对数保形方法在两模型原始节点留一中表现更好，离网格谱维持探索边界。同源截断 2/12、来源对照 0/12 和插值差异分列。
5. 已知问题与未运行项。未在第二台工作站复现；本机从归档软件和干净环境复现。14 缺块、9 态、205 新态和 7 对等能记录在本地证据。现有速率和新温度方法仍分开。
6. 接续计划。固定研究提交｜Codex Desktop｜推荐 `gpt-6.3-astra`｜high，全新独立只读｜核对源有效碰撞强度、留一、详细平衡、实算报告和生产边界｜审查达标后结束专项。若实际科研提出连续温度使用需求，再以本轮证据交负责人决定。

## R2.2 第一阶段整改

1. 改动。对离线原型条件、观测及源表身份进行版本化绑定；更新生产节点警告；缺口排名前重新计算核对四个实算条件；提供轻量哈希索引。
2. 能力。不同方法和观测参数分别产生可追溯身份，异常工况或布居会拒绝用于排序。
3. 验证。定向身份回归、源资产重新求解和固定提交独立复核；完整温度科学评价另按后续专项记录。
4. 科学影响。研究原型与生产冻结策略分开，连续温度生产方案等待负责人批准。
5. 已知问题。来源和插值误差仍待更多工况审查；第二台工作站复现未执行。
6. 接续计划。固定提交｜Codex Desktop｜gpt-6.3-astra（可用性由接手者核实）｜high 全新只读｜校验科学身份与原始证据、提交 CI｜Critical/Required 为零后交负责人决定。

## R2.2 离线研究收口

1. 改动。增加混合节点留一和通量权重、FAC 资产核对和三模型参数扫描入口，补回归及轻量原始数据哈希索引。
2. 能力。可独立运行 990 对及 31,118 对的插值评估，以成对速率保持详细平衡，并生成带计算身份和质量状态的三模型完整光谱。
3. 命令与结果。见 [R2.2 离线流程](../docs/R2_2_OFFLINE_RESEARCH.zh.md)。复算 T03 窄范围 FAC 探针，四个冻结模型从归档恢复，两套 Python 定向回归各 49 项，架构守卫 19 项通过。
4. 科学影响。线性对数温度在部分加权留一中略优；保留三方法结果。离网格敏感性、同源截断 2/12 与来源替换 0/12 独立登记。54 份扫描结果数值通过，38 份按模型适用域保留受限状态。
5. 已知问题及未运行项。生产集成维持待批准。T03 复算未闭合源态能量偏差；8 个其他能级身份未证实，14 缺块与 205 态跨价态数据未闭合。7 对等能只保留离线系数。R2.1 草稿 PR #77 全量远端任务未运行，合并等待授权；本地研究分支单独记录测试。
6. 接续计划。固定研究提交｜Codex Desktop｜推荐 gpt-6.3-astra，实际 ID 待接手者核实，备选当前平台高级模型｜high、全新独立只读｜确认原始源表、混合留一和研究边界｜提交复核意见及本地索引，收口后只根据真实科研条件和负责人决定接续。

## R2.2 定向物理计算进展

1. 改动。新增 FAC 定向 CI 与 T03 审计脚本、等能混合和优先态核查、连续温度离线扫描。结果及哈希保存在本地 reports/r2-2 与 reports/r2-2-offgrid-20261228。
2. 能力。14 分支逐对和批量计算仍缺块，旁路控制产生非零结果。扩充关联组态后 T03 对五个终态各得到八个温度的非零候选，生成 40 个配对三体复合研究系数。
3. 验证。T03 源态能量差 0.436445 eV，前三终态阈值偏差约 1.55–1.59 eV；两个 J=0 和两个 J=2 的终态仍需独立映射，FAC 单位待确认。七对等能共 105 个点独立对照最大差 4.44e-16，平衡残差最大 2.71e-16。新增态优先候选 FAC 得到 203 块，态身份未唯一确定。
4. 科学影响。18 份 McElroy45 离网格真实观测通过数值验收，均标记域外探索。候选尚未进入冻结模型，正式新增过程数为零。
5. 未完成。连续温度正式策略等待负责人批准；未形成可准入的离子化过程，故未装配新模型、未进行 12 工况复验。主线 CI 与本轮固定提交复审另行登记。
6. 接续。固定提交｜Codex Desktop｜gpt-6.1-terra（可用性待核实）｜high 全新独立只读｜核验定向计算、态映射和证据身份｜明确 Critical/Required 与结果边界。

## R3.0 氩 CR 科研工作台交付

1. 改动。统一服务补齐数值验收字段检查和采样不足提示，CLI 与工作台开放像素数，工作台补齐光程、模型详情、布居查询与结构化导出。
2. 能力。四套模型与溯源哈希核验，真实模型贯通 CLI、Python、Web API 与浏览器。完整谱线、模型/工况标识、源谱和虚拟计数可导出。
3. 命令与结果。复算见 [工作台使用说明](../docs/R3_AR_CR_WORKBENCH.zh.md)。Python 3.12/3.13 各 56 项、前端行为 23 项、Chromium 11 项、架构守卫 19 项，Ruff、mypy 和教材校验通过。报告、图稿和截图保存在本地 reports/r3-ar-cr-7741d07。
4. 科学影响。真实固定密度、准中性和受限案例通过数值验收。McElroy45 复算保留 12/12 数值通过与 2/12 同源截断通过，历史来源替换 0/12 单列。离网格 1.4 eV 明确标记为探索。
5. 已知问题与未运行项。实验验证暂缓，连续温度正式策略待批准，T03 与其他候选尚待物理数据准入，R3 远端 CI 未触发。基线 7741d07 常规 CI 通过。
6. 接续。R3 固定提交｜Codex Desktop｜gpt-6.2-sol（可用性由接手者核实）｜high、全新独立只读｜固定复核真实资产与数值、前端和导出证据｜确认 CI、科学边界与发生变更的接口。

## R3.1 前端架构收敛与 CR 科研工作台整合

1. 改动。重构五区导航（默认“氩 CR 模拟”），移除旧 `CRResearchPanel` 重复入口并归档高级/夹具入口；将 CR 模型、草稿、结果、保存运行、复算、对照与扫描纳入 `workbenchState.ts` 共享 `crResearch` 切片；升级 `SpectrumChart`、新增 CR 主工作区/对照扫描/系统高级工作区及共享组件；后端模型目录补充权威 `temperature_nodes_eV` 并同步 OpenAPI 类型；更新前后端测试与文档。
2. 能力。打开即进行 Ar I/Ar II CR 理论计算；模型按科学角色分组，McElroy 仅允许冻结节点，内部模型明确固定 Ar II 密度；结果在参数编辑时标记过期但保留，可保存摘要、刷新后复算核验、导出 JSON/CSV、送入共享光谱分析；同工况模型对照与 Te/ne 扫描逐点调用真实研究接口并显式拒绝不兼容条件；定量光谱图支持悬停读数、缩放/拖拽/重置、线性/对数、多曲线与峰值标记。
3. 命令与结果。`npm --prefix frontend run lint` 0 warning/0 error；`npm --prefix frontend run build` 通过；`npm --prefix frontend test` 28 passed；`npm --prefix frontend run test:e2e` 默认 13 passed / 1 skipped（strict 需 CLI 结果环境变量），配置本地显式资产根与 R3 CLI 结果后 strict 项和真实 McElroy45 CLI/API 对照项通过；`.venv/Scripts/python.exe -m pytest tests/test_r2_architecture.py -k catalog` 2 passed；19 项架构守卫 failed: 0；`docs/textbook/verify_textbook.py` 0 broken links / 0 missing anchors；`mypy src backend` 535 files 0 issues；`python -m arspectwin.verify` 通过（后端专项 43 passed、Ruff/mypy/前端 lint/build）。
4. 科学影响。前端不重算科学量，不硬编码模型白名单或冻结节点；运行前后分离数据可用性、数值验收、物理适用性/证据状态，完整 SHA/来源/许可/长警告折叠；未通过判据和警告透明显示；不改变求解物理、默认模型、冻结证据或实验验证边界。
5. 已知问题与未运行项。默认 CI 环境缺少 strict CLI 结果时 strict E2E 仍按设计跳过；本轮未自动合并 PR，未修改连续温度正式策略、T03/205 态等未闭合物理数据；本地 `localStorage` 仅保存摘要，完整结果跨刷新需复算重建。
6. 接续计划。R3.1 提交｜Codex Desktop｜推荐 gpt-6.3-astra（可用性由接手者核实）｜high、全新独立只读｜核对共享状态、真实 CR 计算/保存复算/对照扫描与科学边界｜确认无重复入口、默认模型未变、真实资产 E2E 与截图证据后决定是否合并。

## R3.1.1 CR 科研工作台可靠性与产品可用性收敛

1. 改动。循环/归约与二分/像素包络采样重构 `SpectrumChart`；新增后端 `runs/cr_research` 完整归档与统一运行清单接入；拆分 CR state/controller/planner/views；实现精确参数、独立比较计划、准中性 Te 扫描、扫描关系图、模型跃迁表与 NIST 峰位识别分离、谱线表状态重置与说明、桌面截图布局。
2. 能力。300,001 点与三模型 144,003 点叠加稳定渲染且保留峰值/弱线；完整结果可保存、刷新恢复、独立复算并区分身份/数值/质量/来源，不覆盖原归档；固定 ne Te/ne 与准中性 Te 扫描全部可用；全耦合与内部模型禁止错误同工况比较；NIST 峰位识别仅识别不宣称反演。
3. 命令与结果。`npm run lint` 0/0；`npm run build` 通过；`npm test` 43 passed；Chromium 默认 18 passed / 1 skipped（19 项），显式资产根真实 McElroy45 对照 2 passed；`pytest tests/test_r3_1_1_cr_archive.py tests/test_r2_architecture.py` 22 passed（归档 6 项）；Ruff/mypy 536/19 项守卫/`arspectwin.verify`/教材通过；真实 CLI/API 无不一致字段且归档 verify=true。
4. 科学影响。不改物理公式、冻结数据集/默认模型/McElroy 节点策略/2-12 截断结论；前端不重算科学量；结果质量按结果自身模型身份展示；比较/扫描导出保留独立身份与差异，不以软件通过替代物理适用域或实验验证。
5. 已知问题与未运行项。保存端点会权威重算一次；复算验证状态为会话内且不写回归档；对照/扫描批量归档仅 JSON 导出；严格域真实资产 E2E 依赖本地显式资产根与 CLI 结果环境；独立审查/远端 CI 待固定提交后执行。
6. 接续计划。R3.1.1 固定提交｜Codex Desktop｜推荐 gpt-6.3-astra（可用性由接手者核实）｜high、全新独立只读｜核对归档完整性/复算语义/扫描与比较边界/绘图性能及真实资产证据｜确认 Critical/Required 清零与 CI 后决定是否合并。

## R3.1.2 氩 CR 工程终审与 R4.0 复算准备

1. 改动。扩展峰位识别请求到原始 300,001 点。加强归档读取与下载的身份核验、保存与删除的整目录切换，统一清单列出已验证文件的字节 SHA-256。
2. 能力。轻量摘要分页和按清单筛选幂等保存，完整下载有独立校验。旧 1.0.0 归档可读。
3. 命令与实测。真实默认谱、最大网格、窄谱和仪器期望计数由诊断 API 验证。100 份工程归档测试见 [终审说明](../docs/R3_1_2_CR_ENGINEERING_CLOSURE.zh.md)。Ruff、mypy、19 项架构守卫和项目验证入口已通过。
4. 科学影响。现有峰检阈值和适用域照常生效。候选归属以线表为依据。R4.0 冻结节点复算和诊断方法已登记，物理策略尚未调整。
5. 验证边界。完整本地套件与最终固定提交的远端 CI 分开记录。工程测试归档及原始科研结果留在本地。负责人决定合并。
6. 接续。R3.1.2 固定提交｜Codex Desktop｜gpt-6.2-sol，实际模型由接手者核实｜全新只读，high｜核对峰位原始数组和归档完整性｜关闭阻塞项与最终 CI。合并后依 [R4.0 方案](../docs/R4_AR_CR_RESEARCH_PLAN.zh.md) 由 Codex Desktop、gpt-6.2-sol、high 可写模式执行，验收三模型公共条件及可辨识性证据。

## PR #80 NumPy 类型检查整改

1. 改动。quality 安装为 NumPy 2.5.5 增加独立 CI 约束。
2. 能力。固定通过版类型声明，保留现有 mypy、覆盖率与架构检查命令。
3. 实测。fd5025a 的同环境仅切换 NumPy 后，2.5.5 类型检查通过，2.6.0 复现 GitHub 同类错误。详细日志位于本地 reports/r3_1_2_closure/numpy-mypy-fd5025a。
4. 科学影响。软件安装范围和物理计算代码未修改。未过滤测试继续使用项目正常解析的 NumPy。
5. 待验收。固定整改提交的 Python 3.12/3.13、前端及未过滤 CI，均记录最终通过和跳过情况。
6. 接续。PR #80 固定提交｜Codex Desktop｜gpt-6.2-sol，实际模型由接手者核实｜全新只读，high｜复核约束范围和验收证据｜负责人批准后才合并。

## R4.0 首批科研复算与冻结模型来源审计

1. 改动。新增 scripts/r4_audit_model_sources.py 与来源审计工作流说明。审计读取已验证的模型及溯源，只输出本地过程元数据。
2. 能力。三模型公共网格复算，补充温度节点、关键线比与虚拟仪器可辨识性。区分来源标签变化和节点详细平衡残差。
3. 命令与结果。主线 52439452824 通过。项目本地 reports/r4-ar-cr-f534d87 保留运行脚本、54 份观测、ColRadPy 同矩阵对照和四套来源矩阵。Ruff、8 项定向测试与教材校验通过。
4. 科学影响。27 工况数值验收通过，8 域内、19 受限。独立同矩阵证据限定于 45 态及 250 态 Ar II 内部单工况。四套资产和物理准入保持原登记版本。
5. 已知问题。OPEN-ADAS 书面系统集成与分发权利待核。间接衍生链路、新跨价态过程、ADF11/15 定量基准尚未验收。
6. 接续。当前 R4 审计与报告｜Codex Desktop｜gpt-6.2-sol，实际模型由接手者确认｜high、只读审查后由可写科研会话接续｜优先 T03 的态映射和 T22 分支｜门槛为许可、同条件独立复算与版本化证据。
