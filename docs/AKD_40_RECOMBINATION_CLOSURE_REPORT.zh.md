# AKD-40 Ar II→Ar I 复合闭合检查报告（ADF11 有效系数 + NIFS Milne 约束）

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`。本地运行：`616f16fde107`（`outputs/akd01-akd07/runs/akd40-616f16fde107/`，不入库）。跟踪摘要：[AKD_40_RECOMBINATION_CLOSURE_SUMMARY.json](AKD_40_RECOMBINATION_CLOSURE_SUMMARY.json)。本报告继续 Ar I / Ar II 收敛目标，Ar III 仅作 Ar II 电离闭合边界；全部为 E2/E3 研究结果，`production_admission=false`，未改生产/冻结契约，独立审查 pending。

## 1. ADF11 stage 约定与模型有效电离系数核验（2 eV、ne=1e17 m^-3）

- Ar I 基态 ADF07 `dere07` 电离速率 `4.926e-18 m^3 s^-1`，ADF11 `scd89` stage-1 为 `1.395e-17 m^3 s^-1`，比值 `0.353`；Ar II 基态 ADF07 `szd97` 速率 `1.497e-20 m^3 s^-1`，ADF11 `scd89` stage-2 为 `1.974e-20 m^3 s^-1`，比值 `0.758`。这支持 stage 编号与电荷态（stage-1≈neutral→Ar+；stage-2≈Ar+→Ar2+；stage-1 ACD≈Ar+→neutral）的对应关系。
- 模型总有效电离系数：Ar I→Ar II 为 `4.926e-18`（几乎全部来自基态；与 SCD stage-1 比值 0.353）；Ar II→Ar III 为 `9.131e-20`（包含当前 4D/4F ADF07 电离曲线及其他 Ar II 态），为 SCD stage-2 的 `4.63` 倍。这表明 Ar II 激发态电离（特别是 4D/4F ADF07 曲线）与 ADF11 有效电离系数之间存在新的重要不一致，需要独立核验，不能把当前 Ar II 激发态电离称为已收敛。

## 2. NIFS 光吸收 Milne 关系的独立 Ar II→Ar I 复合量级约束

- 使用本地 NIFS Photoabsorption 表（NIFS-DATA-109，`data/raw/nifs_photoabsorption_ar_20261224.txt`，SHA-256 已按 manifest 核验）总光吸收截面作为 Ar I 基态总光电离通道代理，按 Milne 关系积分计算辐射复合系数上界/代理：电子动能积分到 60 eV，光子能量 15.937–100000 eV，低于 NIFS 起始阈值的 0–0.178 eV 电子区间未参与积分（明确截断）；采用自旋/简并度约定因子 1.0 与 0.5 给出范围。
- 结果：
  - Te=1.0 eV：`4.38e-20`（factor 1）/ `2.19e-20 m^3 s^-1`（factor 0.5），ADF11 ACD stage1 为 `9.53e-20`；
  - Te=2.0 eV：`3.92e-20` / `1.96e-20 m^3 s^-1`，ADF11 ACD stage1 为 `6.80e-20`，比值 `0.576/0.288`；
  - Te=3.0 eV：`3.68e-20` / `1.84e-20 m^3 s^-1`，ADF11 ACD stage1 为 `2.51e-19`，比值 `0.146`。
- **限制**：NIFS 表是 Ar 基态总光吸收截面，不是 Ar+ 的逐态部分光电离截面；该 Milne 值只作总量级/下界或代理，不能用于态分辨复合分配；不同自旋/简并度约定带来约 2 倍不确定度。
- **结论**：Milne 代理给出的 Ar II→Ar I 辐射复合在 2 eV 约 `2–4e-20 m^3 s^-1`，与 ADF11 ACD stage1（`6.8e-20`）同一量级，而当前模型 ATM-01 C 级 RR/DR 显式有效系数高达 `2.798e-18 m^3 s^-1`（约高 40–140 倍）。这进一步确认 AKD-39 的判断：Ar I/Ar II 收敛的首要阻塞是当前 C 级复合假设本身。

## 3. Te 依赖的 ADF11 复合校准情景

- 为消除 AKD-39 固定 2 eV 缩放因子在其它 Te 的失配，对每个 Te 迭代求解：保持与电离配对的 TBR 不变，调节 `ArII_RR_C/DR_C` 与 `ArIII_RR_C/DR_C` 整体因子，使 Ar II→Ar I、ArIII→Ar II 的有效复合系数分别匹配 `ADF11 ACD stage1/2 − TBR`。全部 Te 点在 3 次迭代内收敛到相对失配 `<3e-13`。
- 结果（仅情景；ADF11 有效系数不能拆分为逐态速率）：

| Te (eV) | f(ArII RR/DR) | f(ArIII RR/DR) | 校准后 ArII→ArI 有效系数 (m³/s) | ACD stage1 目标 | Ar I/II/III 分数 |
|---:|---:|---:|---:|---:|---|
| 1.0 | 0.02499 | 0.3237 | 9.531e-20 | 9.531e-20 | 0.9841 / 0.0159 / 0.0 |
| 1.5 | 0.02228 | 0.3332 | 7.095e-20 | 7.095e-20 | 0.2136 / 0.7852 / 0.0012 |
| 2.0 | 0.02430 | 0.3336 | 6.799e-20 | 6.799e-20 | 0.0113 / 0.8205 / 0.1682 |
| 2.5 | 0.04410 | 0.3876 | 1.112e-19 | 1.112e-19 | 0.0006 / 0.2409 / 0.7585 |
| 3.0 | 0.10915 | 0.6245 | 2.513e-19 | 2.513e-19 | 0.0001 / 0.0632 / 0.9367 |

- 与 AKD-39 固定因子（0.02430/0.3336）相比：1.5–2.0 eV 因子接近，但 2.5/3.0 eV 需要明显更大因子（0.044/0.109），说明不仅绝对归一化、复合温度形状也可能与 ADF11 有效曲线不一致；固定 2 eV 校准也会残留高 Te 失配。
- 校准情景下相对基线（AKD-24—30）关键 Ar I/Ar II 线最大变化在 1.0–3.0 eV 为 `95%–119.6%`（2 eV 为 `96.7%`）；Ar I 分数在 2 eV 从 0.347 降到 0.011，Ar II 分数从 0.611 升到 0.821。复合假设主导了 Ar I/Ar II 电荷平衡，高于 Ar I/Ar II 层集差异（0.125%）约三个数量级。
- 交付：`akd40_adf11_stage_convention.csv`、`akd40_milne_rr_nifs.csv`、`akd40_recombination_te_calibration.csv`、`akd40_recombination_fixed_scale_comparison.csv` 与 [fig_akd40_recombination_closure.png](../../outputs/akd01-akd07/runs/akd40-616f16fde107/figures/fig_akd40_recombination_closure.png)。

## 4. 对 Ar I / Ar II 收敛的结论与下一步

1. **Ar II→Ar I 复合尚未闭合**：当前 ATM-01 C 级 RR/DR 有效系数比 ADF11 ACD stage1 高 41 倍（2 eV），比 NIFS 总光吸收 Milne 代理高约 40–140 倍；在取得/计算可信低电荷态分辨 RR/DR/TBR/级联数据前，Ar I/Ar II 布居和诊断线绝对强度只能作为条件性研究结果，不能宣称收敛或用于定量诊断。
2. **复合双轨策略**：(a) 以 ADF11 ACD stage1/2 有效系数作为总账约束（仅整体缩放/对照，不拆态）；(b) 以 NIFS Milne 代理（总量级）和未来 ADF08/ADF09 或理论计算（态分辨）作为独立约束。两轨不得混算；当前结果表明 ADF11/NIFS 数量级一致，而 ATM-01 显式 RR/DR 需要系统性下调或替换。
3. **Ar II 激发态电离与 ADF11 SCD 也需复核**：当前模型总 Ar II 有效电离为 SCD stage2 的 4.63 倍（主要来自 4D/4F ADF07 等激发态通道），需与独立理论/更完整组态 FAC 交叉；这属于 Ar I/Ar II 收敛的另一主要不确定度。
4. **下一步（仍限 Ar I/Ar II，不扩展高价）**：优先获取/计算 Ar II→Ar I 低电荷态分辨 RR/DR/级联数据或经批准的有效系数双轨模型；复核 Ar II 激发态电离（4D/4F/4s/4p）与 SCD stage2 的差异；针对 Ar I 4s/4p 绝对电离数据补齐独立理论交叉；在复合闭合前暂停输出 Ar I/Ar II 定量“收敛”结论，并在 `Te <= 2.0 eV` 保守区继续开展 Ar I/Ar II 诊断线数据与实验验证准备。
