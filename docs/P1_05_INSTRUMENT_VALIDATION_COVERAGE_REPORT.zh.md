# P1-05 仪器计数层单因素验证与非线性覆盖率校准报告

日期：2026-12-22。分支：`codex/p1-identifiability-baseline`（起点 `f3001ad`）。本轮在 P1 4096 像素仪器计数层验证同模型/速率/中性密度单因素案例，并用 20 个噪声种子/案例对比局部 Fisher 区间与非线性 profile likelihood 覆盖率。全部为 E3 理论/合成计算，不宣称 E4–E6、真实仪器标定或生产模型批准；冻结 `contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`，`EXP-AR-v1.0.0` 保持 `PAUSED_BLOCKED`，层 D `BLOCKED`，`m2_eedf` `unreviewed`。

## 1. 配置与运行身份

- 配置：`configs/p1/p1_instrument_validation_and_coverage_v0.1.0.yaml`。
- 脚本：`scripts/run_p1_instrument_validation_coverage.py`；修复后最终运行 run `e5f6a7b8c9d1`（约 `126.5 s`），本地输出：`outputs/p1-instrument-validation-coverage-v0.1.0/runs/e5f6a7b8c9d1/`（`instrument_count_cases.csv`、`coverage_observations.csv`、`profile_curves.csv`、`instrument_validation_coverage_summary.json`、`config.snapshot.json`）；修复前 run `c9d0e1f2a3b4` 保留。
- 复用既有 `solve_coupled_cr_inversion`（同模型绑定）、`make_coupled_cr_inference_problem`/`BoundInferenceProblem`（显式跨模型绕过 binding）、`solve_inference_problem`、`analyze_local_identifiability`、`assess_diagnostic_reliability` 与 `profile_wls`；未修改生产公式、容差、可靠性门禁或冻结契约。

## 2. Part A：P1 仪器计数层单因素验证（4096 像素，期望计数观测）

仪器为 `700–950 nm / 4096 像素 / FWHM 0.15 nm`；参考工况 Te=2.0 eV、ne=`1e17 m^-3`；拟合边界 Te `[1,4.5] eV`、ne `[1e15,1e18] m^-3`（物理可行 <= 总氩 `1e18`）；同模型对照走绑定校验，速率/中性密度失配使用显式绕过绑定路径。

| 算例 | 状态 / 求值 | 估计 Te / ne | Te / ne 相对误差 | 局部秩 / 条件数 | 可靠性判定 | `reduced_statistic` |
| --- | --- | --- | --- | --- | --- | --- |
| `instrument_baseline_control` | converged / 3 | 2.0 / `1.0000e17` | `0` / `9.6e-16` | 2 / 552.8 | `caution_elevated_residuals`（correlated/clustered residual signs，accepted=false） | `4.03e-25` |
| `instrument_rate_high` | converged / 36 | 1.99799 / `8.7976e16` | `1.01e-3` / `0.12024` | 2 / 418.6 | `caution_elevated_residuals`（correlated/clustered residual signs，accepted=false） | `1.68e-8` |
| `instrument_rate_low` | converged / 21 | 2.00004 / `1.02588e17` | `2.19e-5` / `0.02588` | 2 / 580.9 | `caution_elevated_residuals`（correlated/clustered residual signs，accepted=false） | `1.81e-10` |
| `instrument_neutral_density_1e21` | converged / 83 | 3.42931 / `9.9999e17` | `0.71466` / `8.99991` | 2 / 25.3 | `rejected_unreliable_diagnostic`（chi2 失配、相干残差、非随机游程、局部异常） | `1295.84` |

- 与 P1-03 的 29 线代理结果高度一致：速率高/低失配分别造成 ne 低估 12.02% / 高估 2.59%，残差统计仍很小但可靠性为 caution（未 accepted）；中性密度失配使 Te 高估 71.5%、ne 推至上界 `1e18`（约为真值 10 倍），被可靠性拒绝。
- 仪器计数层参考基线精确恢复但可靠性为 caution（确定性无噪残差的符号聚簇），与无噪声精确同模型被严格门禁标记的现象一致。
- 运行耗时：基线约 3.9 s、速率高 18.2 s、速率低 11.7 s、中性密度 38.1 s。

## 3. Part B：非线性 WLS / profile likelihood 覆盖率校准（29 线代理，5% 对数正态噪声）

两个测试工况各 20 个噪声种子（201–220），共 40 组含噪 29 线辐亮度观测；WLS 复现 P1-04 的 29 线前向/统一反演栈；profile likelihood 使用既有 `profile_wls`（固定 Te 优化 ne、固定 ne 优化 Te，网格包含真值，Δχ² 阈值 1.0 与 3.8414）；局部 Fisher 区间在 WLS 估计点线性化。

| 工况 | WLS 收敛 | Te / ne 平均相对误差 | 局部 Fisher 1σ 覆盖率 Te / ne | 局部 Fisher 95%（1.96σ）覆盖率 Te / ne | Profile 1σ 覆盖率 Te / ne | Profile 95%（Δχ²=3.8414）覆盖率 Te / ne |
| --- | --- | --- | --- | --- | --- | --- |
| `coverage_te2p0_ne1e17` | 20/20 | `9.54% / 84.36%` | `60.0% / 60.0%` | `90.0% / 90.0%` | `65.0% / 65.0%` | `90.0% / 90.0%` |
| `coverage_te1p35_ne1p5e16` | 20/20 | `8.32% / 132.32%` | `55.0% / 60.0%` | `85.0% / 90.0%` | `65.0% / 65.0%` | `90.0% / 90.0%` |

- 40/40 噪声观测 WLS 均收敛；Te 误差约 8%–10%，ne 误差仍约 84%–132%，与 P1-01A/P1-02/P1-04 中 ne 弱方向一致。
- 局部 Fisher 1σ 覆盖率（`55%–60%`）低于名义 68.3%，95%（1.96σ）覆盖率 `85%–90%` 低于名义 95.4%；非线性 profile 1σ 覆盖率均为 `65%`，95%（Δχ²=3.8414）覆盖率为 `90%`。说明局部线性区间会低估不确定度，尤其 ne 方向；profile 略有改善但不能保证达到名义覆盖，后续论文区间报告需保留此校准限制。若 WLS 未收敛或任一 profile 网格点求解失败，对应覆盖率字段会留空而不会回退真值；本批 40/40 观测 WLS 收敛且 profile 点全部成功。
- 每个种子的 profile 曲线与 WLS 估计明细保存在 `profile_curves.csv`/`coverage_observations.csv`；这些是 5% 合成对数正态噪声代理下的 E3 结果，不是真实实验覆盖率。

## 4. 汇报要求的六个问题

1. **科学发现**：P1 仪器计数层与 29 线代理在单因素速率/密度失配下的偏差方向和量级一致；无噪同模型精确恢复仍被可靠性门禁判 caution；速率假设偏差位于残差可检测范围之外（rchi2 极小但 ne 偏差 2.6%–12.0%）；中性密度大幅失配被残差拒绝但参数已严重越界；40 个噪声观测中局部 Fisher 1σ/95% 覆盖不足，非线性 profile 改善有限但仍低于名义覆盖。
2. **直接计算证据**：run `c9d0e1f2a3b4` 的 4 行仪器计数案例表、40 行覆盖率观测表、1740 行 profile 曲线与汇总 JSON。
3. **数值现象 vs 物理结论**：所有结果均为 E3 合成/理论；仪器计数采用确定性期望计数以隔离模型偏差，覆盖率为 5% 对数正态噪声线代理；profile 覆盖率仅 20 种子/工况，受 profile 网格与边界取值约束，不能宣称真实仪器可靠诊断。
4. **阻塞 Paper 1 的问题**：仪器计数层 EEDF/拓扑/能隙失配矩阵未完成；非线性 profile 覆盖率种子数仍偏少且未在真实 Poisson/仪器响应标定下验证；可靠性门禁对无噪 caution 与速率偏差误接受的统计语义需统一；真实实验/E4–E6 仍缺。
5. **可转换的论文图稿**：Fig.5 仪器计数与线代理失配偏差一致性；Fig.3/Fig.4 局部 Fisher vs profile 覆盖率对比；Fig.6 方法/失效边界需结合更多算法与噪声种子。
6. **下一轮进入收口**：在 P1 仪器计数层补齐 EEDF/拓扑/能隙单因素与更多噪声种子，完成可靠性门禁误接受/误拒绝/覆盖率统一评估；在此之前先对本轮固定提交做独立只读审查，保持 E3 与全部门禁不变。

## 5. 产物与边界

- 本地输出（不入库）：`outputs/p1-instrument-validation-coverage-v0.1.0/runs/e5f6a7b8c9d1/`（修复前 run `c9d0e1f2a3b4` 保留）。
- 新增文件：`configs/p1/p1_instrument_validation_and_coverage_v0.1.0.yaml`、`scripts/run_p1_instrument_validation_coverage.py`、`tests/test_p1_instrument_validation_coverage.py`、本报告。
- 未修改生产物理公式、常数、算法、容差、门禁或冻结契约；全部 E3，未宣称 E4–E6、真实 EEDF/仪器标定或生产批准。
- 下一轮先对本轮提交做独立只读审查，再由负责人确认是否推进 P1 仪器计数层 EEDF/拓扑失配与真实仪器指标映射。
