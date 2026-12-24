# AKD-43 / AKD-44 Ar II 4D/4F FAC 情景与 487.99 nm（4p 2D* 5/2）候选态仲裁报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`。本地运行：AKD-43 `8737646e6a5f`（`outputs/akd01-akd07/runs/akd43-8737646e6a5f/`）；AKD-44 `626df8b3fa57`（`outputs/akd01-akd07/runs/akd44-626df8b3fa57/`），均不入库。跟踪摘要：[AKD_43_AR2_4D4F_487P99_SUMMARY.json](AKD_43_AR2_4D4F_487P99_SUMMARY.json)、[AKD_44_AR2_4P2D5P_SUMMARY.json](AKD_44_AR2_4P2D5P_SUMMARY.json)。本报告继续 Ar I/Ar II 收敛目标，Ar III 仅作闭合边界；全部为 E2/E3 研究结果，`production_admission=false`，未改生产/冻结契约，独立审查 pending。

## 1. AKD-43：Ar II 4D/4F FAC 电离情景传播

- 在 AKD-42 的 FAC Ar II large `.cir`（以 ADF07 基态逐 Te 标定）基础上，构建 8 个 4D/4F 目标态（T04–T07、T13–T16）的 FAC 校准全曲线，**替换**当前 ADF07 4D/4F 总电离率，保留原有到 ArIII:T01/T02/T03 的分支比例并重算配对 TBR；目标态身份映射仍为 config+2J/能量交叉（非批准映射），只作情景。
- 结果（Te=1.0–3.0 eV，ne=1e17）：
  - Ar II 布居加权有效电离系数相对基线变为 `0.357 / 0.571 / 0.731 / 0.784 / 0.869`（Te=1.0/1.5/2.0/2.5/3.0 eV）；
  - 2 eV Ar III 边界分数 `0.04180 → 0.03088`（相对降低 26.1%）；1.5 eV `3.96e-5 → 2.26e-5`（相对 42.9%）；2.5 eV `0.5369 → 0.4763`（降低 11.3%）；3.0 eV `0.9011 → 0.8879`；
  - Ar I/Ar II 关键可见线最大相对变化：2 eV `1.17%`，3.0 eV `13.5%`；在低 Te 处因 Ar II 线弱、变化微小。
- **意义**：4D/4F FAC 理论不确定度显著影响 **Ar II 有效电离与 Ar III 边界分数**（2 eV ArIII 分数变化 26%），但对 Ar I/Ar II 可见线直接影响较小（2 eV 约 1%）。在 `Te <= 2.0 eV` 保守区，ArIII 分数受此影响为 0.031–0.042 量级；在更高 Te 必须携带该理论不确定度。基线 53 态与旧结果保持不变。

## 2. AKD-44：487.99 nm（Ar II 4p 2D* 5/2）候选态人工仲裁与 54 态情景

- **身份仲裁证据**：ADF04 `ssh42 ar1` 中 `(3p4 4p, multiplicity 2, l=2, odd, J=2.5)` 有重复候选：
  - index 35：`E_ADF=19.1148 eV`，从 `ArII:T11`（ADF index 11）到 35 的 E1 跃迁 `A=8.79e7 s^-1`、Upsilon≈34.4；
  - index 49：`E_ADF=21.2307 eV`，从 T11 到 49 的 `A=4.26e5 s^-1`、Upsilon≈0.0176。
  - NIST 原始真空线：`488.12263 nm`（空气 487.986 nm）`A=8.23e7 s^-1`，上态 `3s2.3p4.(3P).4p 2D* 5/2`，能量 `19.68005 eV`，下态 `ArII:T11`。
  - 依据 E1 跃迁 A 值/碰撞强度与 NIST 线证据，**人工选择 ADF index 35** 作为 `ArII:T34` 研究候选，拒绝 index 49；能量差 `0.565 eV` 明确记录，仍需人工审查批准，未写入 53 态基线。
- **54 态研究情景**：新增 `ArII:T34`（NIST 能量 19.68005 eV，g=6），加入 ADF04 相关跃迁转换的 68 条碰撞过程、9 条 NIST 活跃辐射线（含 488.1226、422.935、408.354、378.746、380.966、383.148、624.485、640.098、651.089 nm）以及 profile-shifted C 级电离/TBR 配对。仅在独立 54 态情景中求解，不改写 53 态基线。
- **结果（2 eV、ne=1e17）**：
  - `ArII:T34` 布居分数 `3.86e-9`（很小），但 488.1226 nm 线辐亮度 `5.14e-4 W m^-2 sr^-1`，与 480.74 nm 线比 `488.12/480.74 = 0.409`，说明该线虽由极小高能态布居产生，但 A 值大、具有诊断可见度；
  - Ar II 总分数由 `0.61111` 变为 `0.61245`（相对 +0.22%）；关键 Ar I/Ar II 线最大变化 `6.3%`（由新增 ArII:T34 与既有 4p/4s 态的碰撞耦合引起）；
  - 54 态情景仍为研究候选（新态碰撞数据来自未批准的 ADF04 重复身份候选，电离为 profile-shifted C 级近似），不得用于生产或未经审查的定量结论。
- **意义**：487.99 nm 经典 Ar II 诊断线的缺失原因已闭合为“上态 4p 2D* 5/2 未纳入 53 态目标集”；在显式保留 ADF04 重复身份仲裁证据的前提下，给出可复核的 54 态情景及该线 488.12/480.74 预测。下一步需人工批准该态身份/碰撞数据后，才可讨论纳入 ArII 目标态层集。

## 3. 交付物

- AKD-43：`akd43_ar2_4d4f_fac_scenario.csv`、`akd43_ar2_487p99_adjudication.csv`、`figures/fig_akd43_fac_4d4f_scenario.*`、[fig_akd43_fac_4d4f_scenario.png](../../outputs/akd01-akd07/runs/akd43-8737646e6a5f/figures/fig_akd43_fac_4d4f_scenario.png)；跟踪摘要 `docs/AKD_43_AR2_4D4F_487P99_SUMMARY.json`。
- AKD-44：`akd44_ar2_4p2d5p_adjudication.csv`、`akd44_ar2_4p2d5p_scenario.csv`、`akd44_new_radiative_lines.csv`、`figures/fig_akd44_ar2_4p2d5p.*`、[fig_akd44_ar2_4p2d5p.png](../../outputs/akd01-akd07/runs/akd44-626df8b3fa57/figures/fig_akd44_ar2_4p2d5p.png)；跟踪摘要 `docs/AKD_44_AR2_4P2D5P_SUMMARY.json`。

## 4. 下一步（仍限 Ar I/Ar II，不扩展高价）

1. 人工审查 `ArII:T34`（4p 2D*5/2）的 ADF04 index35 候选身份、能量差 0.565 eV 与完整碰撞/A 数据；批准前保持 53 态基线不变、该态仅作研究情景；
2. 将 FAC 4D/4F 理论不确定度纳入 AKD-35 相关不确定度传播与 AKD-37 诊断能力图，量化其对 Ar II 有效电离、Ar III 边界分数和 Ar I/II 线比的影响；
3. 继续优先闭合 Ar II→Ar I 低电荷态分辨 RR/DR/级联与 ADF11 有效系数双轨边界；完成 Ar I 4s/4p 绝对电离独立交叉；
4. 保持 `Te <= 2.0 eV` 保守区结论与非生产边界，完成固定提交独立审查后再决定提交/推送。
