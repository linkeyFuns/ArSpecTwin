# AKD-41 Ar II→Ar I 双分量复合闭合与 Ar II 电离分解报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`。本地运行：`762e389dc392`（`outputs/akd01-akd07/runs/akd41-762e389dc392/`，不入库）。跟踪摘要：[AKD_41_RR_DR_DECOMPOSITION_SUMMARY.json](AKD_41_RR_DR_DECOMPOSITION_SUMMARY.json)。本报告继续 Ar I/Ar II 收敛目标；Ar III 仅作闭合边界；全部为 E2/E3 研究结果，`production_admission=false`，未改生产/冻结契约，独立审查 pending。

## 1. 双分量 Ar II→Ar I 复合情景（NIFS Milne RR + ADF11 残差有效 DR）

- **目标**：在 AKD-40 发现 ADF11/NIFS 与 ATM-01 C 级 RR/DR 相差约 40–140 倍后，尝试区分总复合中的辐射复合（RR）与其余有效复合（DR/级联等）温度形状：RR 总量取本地 NIFS 总光吸收 Milne 代理（`x1` 与 `x0.5` 自旋/简并约定区间，形状随 Te 略降），其余残差 `ADF11 ACD stage1 − RR − TBR` 作为有效 DR/其他分量；仅整体调节现有 `ArII_RR_C` 与 `ArII_DR_C` 组，保持 TBR 配对，不拆成逐态新速率。迭代至显式总有效系数与 ADF11 目标失配 `<6e-14`。
- 结果（Te=1.0,1.5,2.0,2.5,3.0 eV）：

| Te | RR 目标 high/low (m³/s) | 残差 DR high/low (m³/s) | f_RR high/low | f_DR high/low | Ar I/II/III 分数 | 关键线最大变化 |
|---:|---:|---:|---:|---:|---|---:|
| 1.0 | 4.38e-20 / 2.19e-20 | 5.15e-20 / 7.34e-20 | 0.01239 / 0.00619 | 0.1845 / 0.2630 | 0.9841/0.0159/0.0 | 约 100% |
| 1.5 | 4.10e-20 / 2.05e-20 | 3.00e-20 / 5.05e-20 | 0.01420 / 0.00710 | 0.1007 / 0.1696 | 0.2136/0.7852/0.0012 | 94.7%/94.6% |
| 2.0 | 3.92e-20 / 1.96e-20 | 2.88e-20 / 4.84e-20 | 0.01568 / 0.00784 | 0.0964 / 0.1619 | 0.0113/0.8205/0.1682 | 96.73%/96.73% |
| 2.5 | 3.79e-20 / 1.89e-20 | 7.33e-20 / 9.22e-20 | 0.01697 / 0.00848 | 0.2536 / 0.3191 | 0.0006/0.2409/0.7585 | 119.58%/119.58% |
| 3.0 | 3.68e-20 / 1.84e-20 | 2.15e-19 / 2.33e-19 | 0.01810 / 0.00905 | 0.7898 / 0.8574 | 0.0001/0.0632/0.9367 | 99.66%/99.66% |

- **RR/DR 分配敏感性**：虽然 RR 与残差 DR 的绝对目标相差约 2 倍（NIFS high/low），但两者 total 相同，因此 Ar I/II/III 分数几乎完全一致（相对差 `<8e-7`），关键线最大变化也仅差 `1e-4` 以下量级；说明在现有通道拓扑下，**总有效复合系数尺度**（而非 RR/DR 内部划分）主导 Ar I/Ar II 电荷平衡与关键线强度。
- **限制**：NIFS Milne 是总光吸收代理、非态分辨部分光电离；ADF11 ACD 是有效粒子复合；将二者相减得到残差“DR/其他”只是双分量总量约束情景，不得解释为真实态分辨 DR 速率；`x1/x0.5` 自旋/简并约定区间仍未消除。

## 2. Ar II 有效电离 4.63 倍差异的来源分解（2 eV、ne=1e17）

- 按 2 eV 参考布居分解 Ar II 电离通量：
  - Ar II 基态 T01 基态电离速率 `1.497e-20 m³/s`，与 ADF11 SCD stage-2 `1.974e-20` 比值 `0.758`（与 AKD-40 一致）；
  - 模型**布居加权总有效电离系数** `9.131e-20 m³/s`，为 SCD stage-2 的 `4.63` 倍；
  - 分态贡献：ADF07 `ArII_ionization_ADF07_C`（4D/4F 项）占 **82.43%** 总通量，profile-shifted `ArII_ionization_C`（其他 Ar II 态）占 17.57%；其中 4D T04/T05/T06/T07 合计约 33.6%，4F T13/T14/T15/T16 合计约 32.5%，基态 T01/T02 合计约 16.4%。
- **重要澄清**：ADF11 SCD stage-2 是“基态起始的有效电离系数”，而模型的 `9.131e-20` 是按当前非 LTE 布居加权的总有效系数，两者定义不一一对应；4D/4F 尽管布居仅 `1e-5–3e-5` 量级，却因 ADF07 szd97 电离曲线极大而贡献 82% 通量，这也解释了为何其与 SCD stage-2 表面相差 4.63 倍。该差异不能简单判为“数据错”，但表明 **Ar II 4D/4F 等激发态电离曲线与布居分布是 Ar I/Ar II 收敛的核心不确定度**，需用 FAC/独立理论及 SCD 基态有效定义做一致口径对照；在核验前不应将 4D/4F 主导的 Ar II→Ar III 通量用于定量高 Te 外推（当前保守范围仍为 `Te <= 2.0 eV`）。

## 3. 对 Ar I / Ar II 收敛目标的结论

1. 当前模型 Ar I/Ar II 电荷平衡的首要不一致来自 **总复合尺度**（ATM-01 C 级 RR/DR 比 ADF11/NIFS 高约 40–140 倍），而不是 RR 与 DR 的内部比例；在总复合闭合前，Ar I/Ar II 绝对布居和诊断线强度仍只作条件性研究结果。
2. 双分量（NIFS RR + ADF11 残差）与 AKD-40 单总系数校准给出几乎相同的电荷分数与关键线变化（约 95–120% 差异），建议后续采用“总有效系数闭合 + 态分辨 RR/DR 数据替换”的双轨方案，而不是继续微调现有 C 级形状。
3. Ar II 4D/4F ADF07 电离主导 82% 的 Ar II 电离通量，必须与 FAC/独立理论及 ADF11 SCD 定义做一致口径复核；目前不改变 Ar III 仅作闭合边界、不扩展高价的策略。
4. 下一步仍按 Ar I/Ar II 收敛目标：获取/计算 Ar II→Ar I 低电荷态分辨 RR/DR/级联数据；独立交叉 Ar II 4D/4F 等激发态电离；补齐 Ar I 4s/4p 绝对电离与 Ar II 关键诊断线映射；在 `Te <= 2.0 eV` 保守区继续准备实验 E4–E6 验证与固定提交独立审查。

## 4. 交付物

- `akd41_rr_dr_two_component_scenarios.csv`
- `akd41_rr_high_low_comparison.csv`
- `akd41_ar2_ionization_decomposition.csv`
- `figures/fig_akd41_rr_dr_decomposition.svg/.pdf/.png`
- [fig_akd41_rr_dr_decomposition.png](../../outputs/akd01-akd07/runs/akd41-762e389dc392/figures/fig_akd41_rr_dr_decomposition.png)
