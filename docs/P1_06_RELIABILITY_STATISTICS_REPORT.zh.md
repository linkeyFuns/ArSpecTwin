# P1-06 可靠性统计与仪器计数 EEDF 对照报告

日期：2026-12-22。分支：`codex/p1-identifiability-baseline`（起点 `44c898b`）。本轮统计现有可靠性门禁在多场景、多噪声种子下的误接受/误拒绝，并在 P1 4096 像素仪器计数层补充公开 15 态 EEDF 与对齐 23 态名义模型对照。全部为 E3 理论/合成计算，不宣称 E4–E6、真实仪器标定或生产模型批准；冻结 `contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`，`EXP-AR-v1.0.0` 保持 `PAUSED_BLOCKED`，层 D `BLOCKED`，`m2_eedf` `unreviewed`。

## 1. 配置与运行身份

- 配置：`configs/p1/p1_reliability_statistics_v0.1.0.yaml`。
- 脚本：`scripts/run_p1_reliability_statistics.py`；修复后最终运行 run `f6a7b8c9d0e2`（约 `144.7 s`），本地输出：`outputs/p1-reliability-statistics-v0.1.0/runs/f6a7b8c9d0e2/`（`reliability_scenario_observations.csv`、`instrument_eedf_cases.csv`、`reliability_statistics_summary.json`、`config.snapshot.json`）。
- 说明：首次仪器对照预算 80 次的两案例均 `fit_budget_exhausted`，该运行目录 `e1f2a3b4c5d6` 保留；提高至 140 次后的前次 run `f2a3b4c5d6e7` 与修复后 run `f6a7b8c9d0e2` 统计数值一致（修复仅涉及身份哈希/provenance 与标签辅助函数）。
- 可靠性门禁阈值、物理公式与默认参数未修改；噪声为 5% 对数正态线代理（30 种子/场景），仪器对照使用 P1 4096 像素仪器确定性期望计数。

## 2. Part A：可靠性门禁统计（6 场景 × 30 种子 = 180 观测）

场景：2 个模型匹配（域内参考点 Te=2/ne=`1e17`、域内低 ne 点 Te=1.35/ne=`1.5e16`）；2 个速率失配（`rate_high`/`rate_low`）；2 个公开 15 态 EEDF 联合失配（Druyvesteyn/bi-Maxwellian 对对齐 23 态名义拟合，含拓扑/速率/EEDF 组合变化，不是单一 EEDF 形状因果对照）。参数精度容差同时要求 Te/ne 相对误差 ≤10%。

| 场景类别 / 场景 | 观测数 | 可靠性判定统计 | gate_accept | 参数满足 10% 数 | 因偏差被接受（missed） |
| --- | --- | --- | --- | --- | --- |
| `in_domain_reference`（模型匹配） | 30 | 28 reliable / 1 caution / 1 rejected | 28/30 | 1/30 | 27 |
| `in_domain_low_ne`（模型匹配） | 30 | 30 reliable | 30/30 | 1/30 | 29 |
| `rate_mismatch_high`（模型失配） | 30 | 28 reliable / 2 caution | 28/30 | 3/30 | 25 |
| `rate_mismatch_low`（模型失配） | 30 | 27 reliable / 3 caution | 27/30 | 5/30 | 23 |
| `public_eedf_druyvesteyn_combined`（联合失配） | 30 | 30 rejected | 0/30 | 0/30 | 0 |
| `public_eedf_bimaxwellian_combined`（联合失配） | 30 | 30 rejected | 0/30 | 0/30 | 0 |

汇总：

- 模型匹配 60 观测中仅 2 个未被接受（**false-reject rate = 3.33%**）；但由于 5% 噪声下 ne 弱方向导致 ne 平均误差约 66%–121%，参数同时满足 10% 的仅 2/60，gate 接受但参数超容差（`missed_bias_accept`）共 **104/180（57.8%）**。
- 模型失配 120 观测中 55 个被接受（**false-accept rate = 45.83%**，按 `model_kind=model_mismatch` 的模型状态标签定义，不要求同时超出 10% 参数容差），全部来自速率失配场景（55/60）；公开 15 态 EEDF 联合失配 0/60 被接受（全部 rejected）。这 55 个被接受的失配观测中有 7 个（`rate_high` 3、`rate_low` 4）实际同时满足 10% 参数容差，其余 48 个参数超容差；若以 gate 接受为条件，`missed_bias_accept` 为 `104/113 = 92.0%`。
- 结论：**残差型可靠性门禁能拒绝公开 15 态/拓扑/速率联合大失配，但对速率假设失配存在高误接受率（约 92% 的速率失配观测被判 reliable），且对模型匹配但 ne 弱约束/噪声导致的参数偏差无法保证精度**。这确认了“模型内残差可靠 ≠ 参数物理正确”，需要将模型不确定性与参数精度分开报告。

## 3. Part B：P1 仪器计数层公开 15 态 EEDF 对照（2 案例）

仪器 `p1_visible_nir_4096`（700–950 nm、4096 像素、FWHM 0.15 nm）；真值为公开 Ar I 15 态 EEDF 期望计数，拟合为对齐 23 态 Maxwellian 名义模型；本对照同时改变公开 15 态/参数化 23 态拓扑与速率、Ar II 通道和 EEDF 形状，**属于联合失配，不能单一归因于 EEDF 形状**。

| 算例 | 状态 / 求值 | 估计 Te / ne | Te / ne 相对误差 | 局部秩 / 条件数 | 可靠性判定与原因 | `reduced_statistic` |
| --- | --- | --- | --- | --- | --- | --- |
| `instrument_public15_maxwellian_vs_aligned` | converged / 136 | 1.2251 / `1.0e18` | `0.3874` / `9.0` | 2 / 420.4 | `rejected_unreliable_diagnostic`；`solution_on_parameter_boundary`、`localized_outlier_or_unknown_blend`；caution correlated/clustered signs | `0.03806` |
| `instrument_public15_druyvesteyn_vs_aligned` | converged / 85 | 1.0 / `5.1943e16` | `0.50` / `0.48057` | 2 / 2820.0 | `rejected_unreliable_diagnostic`；`solution_on_parameter_boundary`；caution correlated/clustered signs | `2.38e-5` |

- 两个案例均收敛且被可靠性审计以边界解（部分含局部异常）拒绝：Maxwellian 案例 Te=`1.2251 eV` 偏低约 38.7%（非边界）、ne 到达 `1e18` 上界；Druyvesteyn 案例 Te 到达 `1.0 eV` 下界、ne=`5.19e16` 为中间值但偏差 48.1%。低 `reduced_statistic` 与边界拒绝并存说明仅看总残差不够，边界/结构诊断必要。
- 运行耗时约 `58.7 s` 与 `37.4 s`；80 次预算版本均为 `fit_budget_exhausted`（首次 run 保留）。

## 4. 汇报要求的六个问题

1. **科学发现**：在 180 组多场景合成观测中，现有可靠性门禁对模型匹配观测误拒绝率仅 3.3%，但对速率假设失配误接受率约 92%（55/60），对公开 15 态 EEDF 联合失配全部拒绝；模型匹配且被接受的观测中大量 ne 误差超过 10%，说明 gate 接受不等于精度保证。仪器计数层公开 15 态对照收敛到边界偏置解并被拒绝。
2. **直接计算证据**：最终 run `f2a3b4c5d6e7` 的 180 行场景观测 CSV、2 行仪器 EEDF CSV 与汇总 JSON；首次 80 预算 run `e1f2a3b4c5d6` 保留。
3. **数值现象 vs 物理结论**：上述误接受/误拒绝与偏差均为 E3 合成线代理/确定性仪器期望计数结果；公开 15 态与对齐 23 态差异为组合失配；不构成真实仪器性能或物理模型批准。
4. **阻塞 Paper 1 的问题**：速率假设失配的高误接受率需要纳入模型不确定性/敏感性分析或改进诊断判据（不得通过放宽/修改门禁伪造通过率，需负责人批准建模变更）；ne 弱方向导致参数精度不足；公开 EEDF 仪器计数只做了 2 例且为确定性期望计数，缺噪声种子；真实实验/E4–E6 仍缺。
5. **可转换的论文图稿**：Fig.5/Fig.6 可靠性门禁误接受/误拒绝与参数误差联合图；Fig.3 ne 弱方向/边界简并示例；补充可靠性统计表（混淆矩阵 + missed-bias）。
6. **下一轮**：固定本轮提交做独立只读审查；随后在负责人确认后，将模型不确定性情景与可靠性统计统一进论文诊断边界分析，并补充 P1 仪器计数层多样本噪声与 EEDF/拓扑/能隙单因素矩阵；继续限定 E3 边界。

## 5. 产物与边界

- 本地输出（不入库）：`outputs/p1-reliability-statistics-v0.1.0/runs/f6a7b8c9d0e2/`（80 预算失败 run `e1f2a3b4c5d6` 与修复前 140 预算 run `f2a3b4c5d6e7` 保留）。
- 新增文件：`configs/p1/p1_reliability_statistics_v0.1.0.yaml`、`scripts/run_p1_reliability_statistics.py`、`tests/test_p1_reliability_statistics.py`、本报告。
- 未修改生产物理公式、常数、算法、容差、可靠性门禁或冻结契约；全部 E3，未宣称 E4–E6、真实 EEDF/仪器标定或生产批准。
