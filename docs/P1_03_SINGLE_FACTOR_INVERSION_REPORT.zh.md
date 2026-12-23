# P1-03 受控单因素失配反演矩阵报告

日期：2026-12-22。分支：`codex/p1-identifiability-baseline`（起点 `4494b86`）。本轮在既有统一反演栈上完成单因素失配矩阵，隔离速率假设、中性氩密度、公开 15 态模型内的 EEDF 形状与能隙口径对 Te/ne 反演偏差及残差可靠性判定的影响。全部为 E3 理论/合成计算，不宣称 E4–E6、真实 EEDF、真实仪器标定或生产模型批准；冻结 `contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`，`EXP-AR-v1.0.0` 保持 `PAUSED_BLOCKED`，层 D `BLOCKED`，`m2_eedf` `unreviewed`。

## 1. 配置与运行身份

- 配置：`configs/p1/p1_single_factor_inversion_v0.1.0.yaml`。
- 脚本：`scripts/run_p1_single_factor_inversion.py`；实际运行 run `f6a7b8c9d0e1`（约 18.9 s），本地输出：`outputs/p1-single-factor-inversion-v0.1.0/runs/f6a7b8c9d0e1/`（`single_factor_inversion_results.csv`、`single_factor_inversion_summary.json`、`config.snapshot.json`）。
- 运行设置：参考 Te=2.0 eV、ne=`1e17 m^-3`、总氩 `1e18 m^-3`（公共 15 态使用同中性密度）、光程 0.05 m；自由参数为 Te 与 ne（对数变换）；观测为 29 条 Ar I 可见/近红外积分线辐亮度组成的**受控线阵代理**（`calibrated_radiance`，坐标与 29 条线正波长对应），确定性期望值作为观测、WLS 方差取每条线辐亮度的 1% 相对标准差；`relative_solution_tolerance=1e-3`，最大求值 100；全部 8 例收敛。

该线阵代理用于隔离模型因素本身，不是仪器计数观测或真实实验数据；后续 P1-04 需在 P1 仪器计数层面复核。

## 2. 单因素对照设计

### 2.1 对齐 23 态动力学因素（同一拓扑/同一 EEDF Maxwellian）

| 算例 | 唯一变化因素 | 真值 → 拟合 |
| --- | --- | --- |
| `aligned_baseline_control` | 无（同模型对照） | 名义 → 名义 |
| `aligned_rate_ion3_tbr10_independent` | 电离/TBR 速率假设 | `ionization_scale=3`、`stepwise_ionization_scale=3`、`independent_scale`、`tbr_scale=10` → 名义 |
| `aligned_rate_ion0p3_detailed` | 电离速率假设 | `ionization_scale=0.3`、detailed balance → 名义 |
| `aligned_neutral_density_1e21` | 中性氩密度/总库存 | 真值 `total_argon=1e21` → 拟合固定 `1e18` |

### 2.2 公开 15 态模型内的 EEDF/能隙因素（原子拓扑/截面源/密度/能隙固定）

所有公开 15 态算例使用相同 29 条 Ar I 线、相同中性氩密度 `1e18`、相同电子密度 `1e17`、同一公开原子拓扑/截面源及能隙基线；拟合模型固定为公开 15 态 **Maxwellian + `atomic_gap`**，仅改变待估计的参考温度与电子密度。声明的分布族是唯一的外部输入变化，EEDF 形状改变会内生改变由分布积分的平均碰撞速率系数（不是额外独立混杂因素）。

| 算例 | 唯一变化因素 | 真值 → 拟合 |
| --- | --- | --- |
| `public_baseline_maxwellian_atomic` | 无（同模型对照） | Maxwellian/atomic_gap → Maxwellian/atomic_gap |
| `public_eedf_druyvesteyn` | EEDF 形状 | Druyvesteyn 等平均能量/atomic_gap → Maxwellian/atomic_gap |
| `public_eedf_bimaxwellian` | EEDF 形状 | bi-Maxwellian 等平均能量/atomic_gap → Maxwellian/atomic_gap |
| `public_gap_nominal_threshold` | 能隙口径 | Maxwellian/`nominal_threshold` → Maxwellian/`atomic_gap` |

## 3. 结果

| 算例 | 状态 / 求值 | 估计 Te / ne | Te / ne 相对误差 | 偏差方向 | 局部秩 / 条件数 | 可靠性判定 | `reduced_statistic` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `aligned_baseline_control` | converged / 4 | 2.0 / `1.0000e17` | `0` / `9.6e-16` | — | 2 / 524.7 | `reliable_under_model_assumptions`（accepted） | `2.23e-21` |
| `aligned_rate_ion3_tbr10_independent` | converged / 39 | 1.9992 / `8.7726e16` | `3.95e-4` / `0.12274` | Te 轻微低估，ne 低估 12.27% | 2 / 417.1 | `reliable_under_model_assumptions`（accepted） | `1.38e-4` |
| `aligned_rate_ion0p3_detailed` | converged / 19 | 2.0001 / `1.0258e17` | `3.68e-5` / `0.02575` | ne 高估 2.58% | 2 / 563.2 | `reliable_under_model_assumptions`（accepted） | `1.63e-6` |
| `aligned_neutral_density_1e21` | converged / 89 | 3.4262 / `9.9998e17` | `0.7131` / `8.9998` | Te 高估 71.3%，ne 达上界 `1e18`（约为真值 10 倍，相对误差 9.0） | 2 / 24.3 | `rejected_unreliable_diagnostic`（chi2 失配、非随机游程、局部异常） | `9713.9` |
| `public_baseline_maxwellian_atomic` | converged / 3 | 2.0 / `1.0000e17` | `0` / `9.6e-16` | — | 2 / 105.6 | `caution_elevated_residuals`（`clustered_residual_signs`，accepted=false） | `1.46e-26` |
| `public_eedf_druyvesteyn` | converged / 54 | 1.2 / `1.7249e16` | `0.40` / `0.82751` | Te 下限 `1.2`（-40%），ne 低估 82.75% | 2 / 654.6 | `rejected_unreliable_diagnostic`（边界解、chi2 失配、局部异常） | `3226.5` |
| `public_eedf_bimaxwellian` | converged / 40 | 3.0 / `9.0775e16` | `0.50` / `0.09225` | Te 上限 `3.0`（+50%），ne 低估 9.22% | 2 / 58.6 | `rejected_unreliable_diagnostic`（边界解、chi2 失配、局部异常） | `135.5` |
| `public_gap_nominal_threshold` | converged / 9 | 1.999999 / `1.0000078e17` | `1.61e-6` / `7.77e-6` | 可忽略 | 2 / 105.6 | `reliable_under_model_assumptions`（accepted） | `5.26e-8` |

### 3.1 关键发现

1. **同模型对照**：对齐 23 态无噪对照精确恢复且可靠 accepted；公开 15 态同模型对照同样精确恢复，但因 29 条确定性期望线的残差符号聚簇被标为 `caution_elevated_residuals`、`accepted=false`。再次说明无噪声闭环中的确定性残差结构会被现有残差门禁误判为 caution。
2. **速率假设失配**：速率高/低两种单因素失配均收敛且被引擎判为 `reliable_under_model_assumptions`，但 ne 分别低估 12.27% 与高估 2.58%，Te 偏差很小。残差型可靠性无法发现位于模型列空间内的速率参数偏差；这正是残差检验的“隐蔽失配”边界（与 P1-00 审计中 11.94% 低估的跨模型结果一致）。
3. **中性密度/幅度失配**：真值 `total_argon=1e21` 对拟合固定 `1e18` 时，拟合通过把 ne 推到上界 `1e18`（约为真值 10 倍）并抬高 Te 71.3% 来部分补偿幅度差异，但仍产生巨大残差（`reduced_statistic=9713.9`），被可靠性审计拒绝。说明未知中性密度/幅度标定与 ne 反演强烈简并；强失配可被残差发现，但发现前参数已严重偏置。
4. **纯 EEDF 形状失配**：在固定原子拓扑/截面源、密度与能隙准则后（仅改变声明的 EEDF 分布族，平均碰撞速率系数随分布积分内生变化），Druyvesteyn 与 bi-Maxwellian 真值分别导致 Te -40%（下界）/-50%（对应上界 +50%）、ne -82.75%/-9.22%，均被边界解、卡方失配与局部异常拒绝。此前 ATM-03 把密度/拓扑/速率/能隙混杂的偏差归因于 EEDF 形状的问题在本轮受控矩阵中被真正隔离；EEDF 形状本身确实可导致强参数偏置且可被残差门禁拒绝。
5. **能隙口径失配**：在 2 eV/`1e17 m^-3`/`1e18 m^-3` 参考点，`nominal_threshold` 对 `atomic_gap` 仅造成 `1.6e-6`/`7.8e-6` 相对偏差，可靠 accepted，说明该参考点下能隙口径影响很小；不能外推到其他工况。

## 4. 汇报要求的六个问题

1. **本轮科学发现**：在严格单因素控制下，速率假设失配产生 2.58%–12.27% 的 ne 偏差但仍通过残差可靠性；纯 EEDF 形状失配产生 40%–50% Te 和 9%–83% ne 偏差并被拒绝；中性密度/幅度失配与 ne 强简并且被残差拒绝；能隙口径在当前参考点影响极小；无噪声精确同模型对照可被残差门禁 caution。
2. **直接计算证据**：run `f6a7b8c9d0e1` 的 8 行单因素反演结果 CSV/JSON，含逐案例 Te/ne 估计、相对误差、偏差方向、局部秩/条件数、可靠性拒绝/提醒原因与 `reduced_statistic`。
3. **数值现象 vs 物理结论**：参数偏差与残差统计属于 E3 合成/受控模型现象；速率失配的“可靠”只是模型内残差可靠，不代表物理参数正确；EEDF 形状偏置已在受控条件下成立，但仍是参数化公开 15 态模型内的 E3 结论，不是真实放电验证。
4. **阻塞 Paper 1 的问题**：本轮观测为 29 条线辐亮度代理而非完整仪器计数，需在 P1 仪器配置下复核；单因素矩阵尚未包含光学深度/仪器响应/多因素交互；可靠性门禁的误接受/误拒绝统计仍需基于完整反演（而非仅残差合成）的系统校准；EEDF 公开数据只覆盖 Ar I 15 态。
5. **可转换的论文图稿**：Fig.5 模型失配与系统偏差（单因素偏差表/条形图：速率、密度、EEDF 形状、能隙）；Fig.3 参数简并与密度-幅度简并；Fig.6 残差检测与参数精度差异矩阵（accepted 但 ne 偏置 vs 被拒绝但仍有边界偏置）。
6. **下一轮如何进入 P1-04**：在 P1 仪器计数层面（P1-02 候选配置）重复速率/密度/EEDF 单因素矩阵，加入传统谱线比、WLS/MAP、RF 基线与信息量/可信区间方法对照；同时完成光学深度/多因素交互与非线性覆盖率验证，保持 E3 边界。

## 5. 产物与边界

- 本地输出（不入库）：`outputs/p1-single-factor-inversion-v0.1.0/runs/f6a7b8c9d0e1/`。
- 新增文件：`configs/p1/p1_single_factor_inversion_v0.1.0.yaml`、`scripts/run_p1_single_factor_inversion.py`、`tests/test_p1_single_factor_inversion.py`、本报告。
- 未改动生产物理公式、常数、数值算法、容差、可靠性门禁或冻结契约；全部保持 E3，未宣称 E4–E6、真实 EEDF/仪器标定或生产批准。
- 下一轮建议先对本轮提交做独立只读审查，再推进 P1-04 仪器计数层单因素矩阵与算法对照；负责人需确认公开 15 态覆盖域和真实仪器指标边界。
