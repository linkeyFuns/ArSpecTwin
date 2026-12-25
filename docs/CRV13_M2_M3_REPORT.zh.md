# ArSpecTwin CR v1.3 M2–M3 碰撞通道补全与物理收敛报告

日期：2026-12-26｜分支：`codex/crv13-m2-m3-collision-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）

## 1. 结论摘要

- M2-01 通道覆盖审计：比较 B306/S15/E20/R15/R20 五模型逐状态类×通道族覆盖矩阵；拆除 n=11–20 超能级后原 6 个未计算低态组通道（3d/5p/5d/6d/4f/5f）在 M1 显式模型中未重建共 156 条（激发/退激发各半），M2 完整 11 组 CE 后降为 0 条。
- M2-02 完整 11 组低态 FAC CE 已完成并装配：26260 条（低态 11 组 101 个能级 → n=11–20 s/p/d 260 个显式态），与按能量排序期望配对数 26260 一致；五个 n 段分块 CE 并行完成（单块 CETABLE 约 2913–3353 s，墙钟约 56 分钟）；FAC 打印有效碰撞强度→速率列关系（5 个分块样本最大相对差 3.99e-05）、模型速率 vs 打印速率（3.24e-15）与全部 26260 对的详细平衡重构（最大相对差 0.0e+00）均已核验；19p/20p J=0 的 4 个分块态按基组态混合重叠的全局最优一一映射到 fast 结构 J=0 本征态（{"108": 366, "124": 396, "138": 490, "147": 500}；拒绝最近能量映射，裕度有限已如实记录），证据见 `docs/CRV13_M2_19P20P_MIXING_EVIDENCE.json`。
- M2-03 高激发态间碰撞：基于已有布居与通量完成筛选；按中位既有高态间速率与全部上态数的上界代理估计，缺失的 HI_BASE→HI_FG 类碰撞通量尺度约为总交换通量的 40%（Te=1.5 eV 固定 ne1e18 40.1%、准中性 40.8%、Te=2 ne1e17 19.1%），HI_SPD↔HI_FG 与 HI_SPD 内部类约 5%；该代理不是速率计算，本轮未对全部高态组合运行 FAC（受计算预算限制），作为有量化优先级的开放边界保留。
- M3-01 电离/TBR 审计：520 条 CI + 520 条配对 TBR 全部通过单位（m3/s、m6/s，密度幂次 ne^2）、逐态阈值（最小 0.0398 eV，零阈值修补 0 个）、双 Ar II 母态、详细平衡（审计脚本独立重实现公式，最大相对误差 4.5e-14）与代表性高态独立 Maxwell 积分核验（FAC 拟合积分/打印速率均值 0.88–1.02，阈值 0.8–1.2 检查通过）。
- M3-02 辐射级联审计：E20 全部 86260 条跃迁能级方向、能差与波长一致、无重复 (upper,lower)；260 个新态全部有出射辐射（寿命 9.97e-10–1.30e-05 s）；FAC TR 逐跃迁（65424 对）能级与 A 系数完全一致（缺失 0、多余 0，最大相对差 0.0e+00）；高态辐射通量到低态份额 0.800–0.804（物理区间 [0,1]）；RR 双母态约束完整、DR 仅保留 2 条 ArII→低态 + 1 条 ArIII→ArII 约束。
- M3-03 精确稳态约化：块消元（线性求解，不求逆）重构布居与显式稳态差 ≤ 3.53e-11（相对峰值），分数差 ≤ 2.24e-09 pp，准中性自洽 ne 差 ≤ 8.58e-12；统计权重约化 R20 归并误差独立量化为 fixed_Te1.5_ne1e+18 1.325 pp，fixed_Te2_ne1e+17 0.326 pp，quasineutral_Te1.5 1.291 pp（固定基线 ne）；数据无关 L/H/I 三态验收测试通过。
- M3-04 同源截断回归（原 2pp/10% 判据未改）：显式同源序列 C10→M2E15→M2E20 通过 0/12，约化同源序列 C10→M2R15→M2R20 通过 0/12；分段 A（n10→15）显式/约化均 0/12，B（n15→20）显式 8/12、约化 12/12，详见第 8 节。

## 2. M2-01 逐通道覆盖矩阵

| 模型 | 能级数 | 跃迁数 | 过程数 |
|---|---|---|---|
| B306 | 306 | 20984 | 18483 |
| S15 | 430 | 46454 | 27047 |
| E20 | 560 | 86260 | 35825 |
| M2E15_ce11_explicit | 430 | 46454 | 45247 |
| M2E20_ce11_explicit | 560 | 86260 | 72287 |
| R15 | 303 | 21477 | 18411 |
| R20 | 306 | 22114 | 18615 |

拆除超能级后未重建通道（按其他态组态、方向、通道族，M1 E20 相对 B306）：

| 其他组态 | 方向 | 通道族 | B306 超能级通道 | M1 E20 通道 | 状态 |
|---|---|---|---|---|---|
| 3p5.3d1 | explicit_band_to_other | deexcitation | 24 | 0 | removed_not_rebuilt |
| 3p5.3d1 | other_to_explicit_band | excitation | 24 | 0 | removed_not_rebuilt |
| 3p5.4f1 | explicit_band_to_other | deexcitation | 2 | 0 | removed_not_rebuilt |
| 3p5.4f1 | other_to_explicit_band | excitation | 2 | 0 | removed_not_rebuilt |
| 3p5.5d1 | explicit_band_to_other | deexcitation | 14 | 0 | removed_not_rebuilt |
| 3p5.5d1 | other_to_explicit_band | excitation | 14 | 0 | removed_not_rebuilt |
| 3p5.5f1 | explicit_band_to_other | deexcitation | 6 | 0 | removed_not_rebuilt |
| 3p5.5f1 | other_to_explicit_band | excitation | 6 | 0 | removed_not_rebuilt |
| 3p5.5p1 | explicit_band_to_other | deexcitation | 14 | 0 | removed_not_rebuilt |
| 3p5.5p1 | other_to_explicit_band | excitation | 14 | 0 | removed_not_rebuilt |
| 3p5.6d1 | explicit_band_to_other | deexcitation | 18 | 0 | removed_not_rebuilt |
| 3p5.6d1 | other_to_explicit_band | excitation | 18 | 0 | removed_not_rebuilt |

M2 完整 11 组 CE 后同一审计的未重建通道总数：0（6 个低态组的激发/退激发通道全部恢复）。

- 未映射 CE 块（M1 状态）：旧分块结构 19p J=0 上能级未匹配 31 块（状态 `ArI:CRV13_19p_tj0_r1`，FAC tail `3p-1(1)1.19p-1(1)0`）；M2 已按混合重叠映射闭合。
- 源数据零速率块：CE 0/8060、CI 0/1001、RR 0/1001；缺失通道均归类为未计算/未映射/截断/数据缺失，不以物理零替代。
- 状态分类：`verified_present` 4 项；`uncomputed` 3 项；`unmapped` 1 项；`truncated` 2 项；`missing_data` 2 项；`real_zero_observed`

## 3. M2-02 完整 11 组低态 FAC CE 与装配

| 低态组 | CE 配对数（到 260 个显式上态） |
|---|---|
| g | 260 |
| s | 1040 |
| p | 2600 |
| d3 | 3120 |
| s5 | 1040 |
| p5 | 2600 |
| d4 | 3120 |
| d5 | 3120 |
| d6 | 3120 |
| f4 | 3120 |
| f5 | 3120 |

- CE 配对总数 26260 / 期望 26260；分块块数统计：[{"chunk": 0, "n_range": [11, 12], "blocks": 5252, "mapped_pairs": 5252}, {"chunk": 1, "n_range": [13, 14], "blocks": 5252, "mapped_pairs": 5252}, {"chunk": 2, "n_range": [15, 16], "blocks": 5252, "mapped_pairs": 5252}, {"chunk": 3, "n_range": [17, 18], "blocks": 5252, "mapped_pairs": 5252}, {"chunk": 4, "n_range": [19, 20], "blocks": 5252, "mapped_pairs": 5252}]；跳过 {}；chunk 4 19p/20p J=0 混合重叠映射 {"108": 366, "124": 396, "138": 490, "147": 500}。
- 旧 5 组 CE 与新 11 组 CE 重叠配对一致性（同块结构差异）：共同配对 8029，新/旧速率比中位数 1.072，5–95 分位 0.551–9.155，2 倍因子内占比 73.6%；差异来自分块结构与 fast 结构的组态混合不同，是结构敏感性。
- CE 核验：FAC CEMaxwell 打印列关系（有效碰撞强度→速率）在 5 个分块样本上最大相对差 3.99e-05（4 位有效数字打印舍入量级）；模型插值速率 vs FAC 打印速率×1e-16 最大相对差 3.24e-15；装配后全部 26260 对激发/退激发过程按模型能量与简并度重算详细平衡最大相对差 0.0e+00。
- 装配模型：M2E20 560 态、M2E15 430 态、M2R20 306 态、M2R15 303 态；输入文件 SHA-256 见 `docs/CRV13_M2_ASSEMBLY_SUMMARY.json` 与资产清单。
- 19p/20p 映射证据（505 个 Ar I 束缚能级；507 行 fast 表含 2 个 Ar II 母态，J=0 本征态混合）：

| fast 能级索引 | 能量 (eV) | 19p/20p 权重 | 主导基组态 |
|---|---|---|---|
| 299 | 14.4211 | 0.009 | 3p+3(3)3.15p+1(3)0 |
| 316 | 14.4304 | 0.019 | 3p+3(3)3.16p+1(3)0 |
| 332 | 14.4382 | 0.050 | 3p+3(3)3.17p+1(3)0 |
| 348 | 14.4447 | 0.369 | 3p+3(3)3.18p+1(3)0 |
| 366 | 14.4502 | 0.903 | 3p+3(3)3.20p+1(3)0 |
| 396 | 14.4591 | 0.622 | 3p+3(3)3.20p+1(3)0 |
| 410 | 14.5222 | 0.006 | 3p-1(1)1.11p-1(1)0 |
| 419 | 14.5481 | 0.004 | 3p-1(1)1.12p-1(1)0 |
| 429 | 14.5673 | 0.004 | 3p-1(1)1.13p-1(1)0 |
| 439 | 14.5824 | 0.005 | 3p-1(1)1.14p-1(1)0 |
| 449 | 14.5943 | 0.007 | 3p-1(1)1.15p-1(1)0 |
| 459 | 14.6037 | 0.013 | 3p-1(1)1.16p-1(1)0 |
| 470 | 14.6115 | 0.032 | 3p-1(1)1.17p-1(1)0 |
| 480 | 14.6180 | 0.193 | 3p-1(1)1.18p-1(1)0 |
| 490 | 14.6236 | 0.908 | 3p-1(1)1.19p-1(1)0 |
| 500 | 14.6295 | 0.840 | 3p-1(1)1.20p-1(1)0 |

- 结论：19p/20p J=0 特征分散在多个混合本征态。在 19p/20p 权重 ≥0.3 的 fast J=0 候选（348, 366, 396, 490, 500）中，4 个 chunk 4 J=0 态按共享基混合重叠全局最优一一映射到 366, 396, 490, 500（平方重叠和 3.554，次优 3.290，裕度 0.264）；未匹配候选 [348] 由 chunk 3 的 18p J=0 按组态/2J/能量秩覆盖。chunk 108（86% 19p+3 核）映射到标注 3p5.20p1 的 fast 366（48% 20p+3 / 42% 19p+3 混合，模型态 20p_tj0_r0），属混合重叠支持的跨标签映射而非能量邻近；裕度有限已如实记录。直接 505 级 fast 结构 19p/20p CE 计算超出本轮计算预算，未采用。

| chunk 4 J=0 能级索引 | fast J=0 能级索引 | 共享基重叠 |
|---|---|---|
| 108 | 366 | 0.905 |
| 124 | 396 | 0.978 |
| 138 | 490 | 0.922 |
| 147 | 500 | 0.964 |

## 4. M2-03 高激发态间碰撞筛选

- 参考速率：使用 306 态基线既有 HI_BASE→HI_BASE 激发速率中位数 $k_{\mathrm{ref}}=$ 1.494e-14 m³/s（Te=1.5 eV，3655 条）。
- 关键工况下缺失高态间碰撞类的通量尺度上界估计（$\sum_i n_i n_e k_{\mathrm{ref}} N_{\mathrm{upper}}$）：

| 工况 | 下态类 | 上态类 | 下态布居分数 | 通量尺度上界 (m^-3 s^-1) | 占该工况总交换通量 |
|---|---|---|---|---|---|
| fixed_Te1.5_ne1e+18 | HI_BASE | HI_FG | 2.502e-07 | 5.382e+17 | 40.1% |
| fixed_Te1.5_ne1e+18 | HI_SPD_11_15 | HI_FG | 3.131e-08 | 6.733e+16 | 5.0% |
| fixed_Te1.5_ne1e+18 | HI_SPD_11_15 | HI_SPD_11_15 | 3.131e-08 | 6.078e+16 | 4.5% |
| fixed_Te1.5_ne1e+18 | HI_SPD_11_15 | HI_SPD_16_20 | 3.131e-08 | 6.078e+16 | 4.5% |
| fixed_Te1.5_ne1e+18 | HI_FG | HI_FG | 2.117e-08 | 4.554e+16 | 3.4% |
| quasineutral_Te1.5 | HI_BASE | HI_FG | 2.114e-07 | 3.344e+17 | 40.8% |
| quasineutral_Te1.5 | HI_SPD_11_15 | HI_FG | 2.928e-08 | 4.632e+16 | 5.6% |
| quasineutral_Te1.5 | HI_SPD_11_15 | HI_SPD_11_15 | 2.928e-08 | 4.182e+16 | 5.1% |
| quasineutral_Te1.5 | HI_SPD_11_15 | HI_SPD_16_20 | 2.928e-08 | 4.182e+16 | 5.1% |
| quasineutral_Te1.5 | HI_FG | HI_FG | 1.529e-08 | 2.419e+16 | 2.9% |
| fixed_Te2_ne1e+17 | HI_BASE | HI_FG | 4.795e-08 | 1.031e+16 | 19.1% |
| fixed_Te2_ne1e+17 | HI_SPD_11_15 | HI_FG | 1.771e-08 | 3.809e+15 | 7.0% |
| fixed_Te2_ne1e+17 | HI_SPD_11_15 | HI_SPD_11_15 | 1.771e-08 | 3.439e+15 | 6.4% |
| fixed_Te2_ne1e+17 | HI_SPD_11_15 | HI_SPD_16_20 | 1.771e-08 | 3.439e+15 | 6.4% |
| fixed_Te2_ne1e+17 | HI_SPD_16_20 | HI_FG | 5.864e-09 | 1.261e+15 | 2.3% |

- 筛查结论：按中位既有速率×全部上态数的上界代理，HI_BASE→HI_FG 是最大的缺失高态间碰撞类（Te=1.5 eV 固定 ne1e18 约占总交换通量 40.1%，准中性约 40.8%，Te=2 ne1e17 约 19.1%），其次为 HI_SPD_11_15→HI_FG（约 5%）与 HI_SPD 内部/跨段（各约 4.5%）。该代理不是速率计算且未考虑近阈值/禁戒跃迁的实际分布；本轮未运行高态间 FAC（单块 5252 跃迁的 153 级结构 CE 需约 50 分钟），不伪造速率，保留为有量化优先级的开放边界。

## 5. M3-01 电离与三体复合独立核验

| 检查项 | 结果 |
|---|---|
| 逐态 CI 通道数 | 520 |
| 配对 TBR 通道数 | 520 |
| 单位与密度幂次 | {"m3/s": 520, "m6/s": 520}；density_power={"1": 520, "2": 520} |
| 最小电离阈值 (eV) | 0.0398 |
| 零阈值修补个数 | 0 |
| 阈值与 FAC 块/NIST 对齐最大偏差 (eV) | 6.70e-08 |
| TBR 详细平衡最大相对误差（独立重实现公式） | 4.5e-14 |
| 模型 CI 速率 vs FAC 打印表最大相对差 | 3.26e-15 |

| 代表高态 | ArII 母态 | FAC 下能级索引 | FAC 阈值 (eV) | 模型阈值 (eV) | 拟合积分/打印速率均值 | 表值积分/打印速率均值 |
|---|---|---|---|---|---|---|
| ArI:CRV13_11s_tj4_r0 | ArII:T01 | 197 | 0.3499 | 0.3499 | 1.014 | 1.089 |
| ArI:CRV13_11s_tj4_r0 | ArII:T02 | 197 | 0.5320 | 0.5274 | 1.018 | 1.162 |
| ArI:CRV13_15d_tj8_r0 | ArII:T01 | 311 | 0.2422 | 0.2421 | 1.006 | 1.062 |
| ArI:CRV13_15d_tj8_r0 | ArII:T02 | 311 | 0.4242 | 0.4196 | 1.014 | 1.126 |
| ArI:CRV13_19p_tj2_r1 | ArII:T01 | 354 | 0.2237 | 0.2237 | 1.007 | 1.053 |
| ArI:CRV13_19p_tj2_r1 | ArII:T02 | 354 | 0.4058 | 0.4012 | 1.015 | 1.112 |
| ArI:CRV13_20d_tj6_r2 | ArII:T01 | 502 | 0.0401 | 0.0401 | 0.878 | 0.988 |
| ArI:CRV13_20d_tj6_r2 | ArII:T02 | 502 | 0.2222 | 0.2176 | 1.005 | 1.056 |

- 说明：FAC CI 打印速率列为 $10^{-10}$ cm³/s（×1e-16 → m³/s）；FAC CEMaxwell 打印速率列同为 $10^{-10}$ cm³/s（×1e-16 → m³/s），并以有效碰撞强度→速率的关系在分块样本上复核；独立 Maxwell 积分与独立详细平衡公式重实现为同一 FAC 数据的数值与单位核验，不是独立原子物理截面源；激发-电离至激发 Ar II 能级未包含。

## 6. M3-02 辐射级联网络核验

- E20 跃迁总数 86260，新态跃迁 65424；方向/能差/波长一致，重复 (upper,lower) 0；新态总辐射速率 7.704e+04–1.003e+09 s⁻¹，辐射寿命 9.97e-10–1.30e-05 s。
- FAC TR 逐跃迁核对：新态上能级共 65424 对与 spd.tr.txt 的能级对和 Einstein A 逐项一致（缺失 0、多余 0、未映射下能级 0，最大相对 A 差 0.0e+00）；逐组态总计不匹配 0 项。新态 RR 通道 520（ArII:T01/T02 双母态完整）；DR 过程 3（ArII→低态 2 + ArIII→ArII 1，触及显式高态 0；Arnold 总率约束保留，未重复累计）。

| 工况（Ar I 高态上能级） | 总高态辐射通量 (m^-3 s^-1) | 到低态份额 | 主要辐射高态 |
|---|---|---|---|
| fixed_Te1.5_ne1e+18 | 6.007e+18 | 80.0% | ArI:AKD82_F060 (3p5.5p1), ArI:AKD82_F026 (3p5.3d1), ArI:AKD82_F021 (3p5.3d1), ArI:AKD82_F032 (3p5.3d1) |
| quasineutral_Te1.5 | 4.926e+18 | 80.4% | ArI:AKD82_F060 (3p5.5p1), ArI:AKD82_F026 (3p5.3d1), ArI:AKD82_F021 (3p5.3d1), ArI:AKD82_F032 (3p5.3d1) |

M2 更新数据上的单因素通道替换（相对 B306，带符号差值见摘要 JSON，判据使用绝对值）：

| 模型 | 工况 | 最大绝对分数变化 (pp) | 可见谱线 |相对变化| | 净高态率 |相对变化| | 净通量误差/总交换 |
|---|---|---|---|---|---|
| F_RR | fixed_Te1.5_ne1e+18 | 0.047 | 0.06% | 0.11% | 0.03% |
| F_RR | quasineutral_Te1.5 | 0.088 | 0.04% | 0.34% | 0.09% |
| F_radiative_cascade | fixed_Te1.5_ne1e+18 | 4.343 | 6.76% | 11.29% | 2.85% |
| F_radiative_cascade | quasineutral_Te1.5 | 6.341 | 2.49% | 27.57% | 7.74% |
| F_ion_TBR | fixed_Te1.5_ne1e+18 | 6.222 | 8.37% | 14.00% | 2.54% |
| F_ion_TBR | quasineutral_Te1.5 | 10.038 | 1.83% | 34.08% | 6.17% |
| F_collisional | fixed_Te1.5_ne1e+18 | 3.679 | 1.34% | 8.56% | 2.09% |
| F_collisional | quasineutral_Te1.5 | 7.168 | 6.44% | 25.31% | 6.01% |


## 7. M3-03 精确稳态约化交叉验证

| 工况 | 精确消元 vs 显式布居最大相对差 | 分数差 (pp) | 准中性 ne 相对差 | 重构全矩阵归一化残差 | 总密度相对误差 | R20 统计约化最大分数差 (pp) | R20 可见谱线 |相对变化| |
|---|---|---|---|---|---|---|---|
| fixed_Te1.5_ne1e+18 | 2.47e-12 | 1.29e-10 | 0.00e+00 | 1.31e-20 | 5.12e-16 | 1.325 | 1.92% |
| fixed_Te2_ne1e+17 | 3.53e-11 | 2.24e-09 | 0.00e+00 | 3.13e-21 | 2.56e-16 | 0.326 | 0.65% |
| quasineutral_Te1.5 | 1.19e-11 | 1.08e-09 | 8.58e-12 | 4.59e-21 | 2.56e-16 | 1.291 | 2.01% |

- 数据无关 L/H/I 三态测试（L→H=2, H→L=3, H→I=5, I→H=7, L→I=11, I→L=13）：全稳态解 $(125,117,98)/340$，H 标记粒子流 L/I 概率 3/8、5/8；消元块重构对所有保留集参数化通过（`tests/test_crv13_m3_exact_reduction.py`）。
- 说明：精确消元仅作验证参考，不进入生产求解路径；R20 归并误差为结构敏感性，不是置信区间。

## 8. M3-04 同源截断与全 12 工况回归

| 扩展段 | 通过工况数/12 | 通过工况 |
|---|---|---|
| A_explicit_C10_to_M2E15 | 0 | - |
| B_explicit_M2E15_to_M2E20 | 8 | fixed_Te1_ne1e+18, fixed_Te1.5_ne1e+16, fixed_Te1.5_ne1e+18, fixed_Te2_ne1e+16, fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te1.5, quasineutral_Te2 |
| A_reduced_C10_to_M2R15 | 0 | - |
| B_reduced_M2R15_to_M2R20 | 12 | fixed_Te1_ne1e+16, fixed_Te1_ne1e+17, fixed_Te1_ne1e+18, fixed_Te1.5_ne1e+16, fixed_Te1.5_ne1e+17, fixed_Te1.5_ne1e+18, fixed_Te2_ne1e+16, fixed_Te2_ne1e+17, fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te1.5, quasineutral_Te2 |

| 两段联合序列 | 通过工况数/12 | 通过工况 |
|---|---|---|
| explicit_C10_M2E15_M2E20 | 0 | - |
| reduced_C10_M2R15_M2R20 | 0 | - |

A/B 两段关键工况（Te=1.5 eV：ne=1e16/1e17/1e18 与准中性）逐项：

| 段 | 工况 | 最大|分数差| (pp) | ArI 带符号 Δ | 可见谱线 |Δ| | 可见谱线带符号 Δ | 净高态率 |Δ| | 标记级联 |Δ| | 段内判据 |
|---|---|---|---|---|---|---|---|---|
| A_explicit_C10_to_M2E15 | fixed_Te1.5_ne1e+16 | 5.883 | ArI -5.883 | 1.24% | -1.24% | 46.10% | 2.15% | 否：charge_fraction_max_change_pp_le_2,net_high_effective_rate_change_le_10pct |
| A_explicit_C10_to_M2E15 | fixed_Te1.5_ne1e+17 | 14.099 | ArI -14.099 | 11.82% | -11.82% | 127.22% | 0.71% | 否：charge_fraction_max_change_pp_le_2,visible_NIR_radiance_relative_change_le_10pct,main_nonweak_line_change_le_10pct,net_high_effective_rate_change_le_10pct |
| A_explicit_C10_to_M2E15 | fixed_Te1.5_ne1e+18 | 8.039 | ArI -8.039 | 6.75% | -6.75% | 23.04% | 0.67% | 否：charge_fraction_max_change_pp_le_2,main_nonweak_line_change_le_10pct,net_high_effective_rate_change_le_10pct |
| A_explicit_C10_to_M2E15 | quasineutral_Te1.5 | 14.023 | ArI -14.023 | 9.74% | +9.74% | 81.24% | 1.98% | 否：charge_fraction_max_change_pp_le_2,main_nonweak_line_change_le_10pct,net_high_effective_rate_change_le_10pct |
| B_explicit_M2E15_to_M2E20 | fixed_Te1.5_ne1e+16 | 0.784 | ArI -0.784 | 1.50% | +1.50% | 9.31% | 1.49% | 是 |
| B_explicit_M2E15_to_M2E20 | fixed_Te1.5_ne1e+17 | 2.942 | ArI -2.942 | 2.12% | -2.12% | 66.30% | 1.08% | 否：charge_fraction_max_change_pp_le_2,net_high_effective_rate_change_le_10pct |
| B_explicit_M2E15_to_M2E20 | fixed_Te1.5_ne1e+18 | 1.086 | ArI -1.086 | 0.21% | -0.21% | 2.23% | 0.39% | 是 |
| B_explicit_M2E15_to_M2E20 | quasineutral_Te1.5 | 1.929 | ArI -1.929 | 1.59% | +1.59% | 4.83% | 0.26% | 是 |
| A_reduced_C10_to_M2R15 | fixed_Te1.5_ne1e+16 | 4.617 | ArI -4.617 | 1.02% | +1.02% | 37.51% | 2.91% | 否：charge_fraction_max_change_pp_le_2,net_high_effective_rate_change_le_10pct |
| A_reduced_C10_to_M2R15 | fixed_Te1.5_ne1e+17 | 16.558 | ArI -16.558 | 14.26% | -14.26% | 142.43% | 1.37% | 否：charge_fraction_max_change_pp_le_2,visible_NIR_radiance_relative_change_le_10pct,main_nonweak_line_change_le_10pct,net_high_effective_rate_change_le_10pct |
| A_reduced_C10_to_M2R15 | fixed_Te1.5_ne1e+18 | 9.554 | ArI -9.554 | 8.51% | -8.51% | 26.84% | 0.53% | 否：charge_fraction_max_change_pp_le_2,main_nonweak_line_change_le_10pct,net_high_effective_rate_change_le_10pct |
| A_reduced_C10_to_M2R15 | quasineutral_Te1.5 | 16.416 | ArI -16.416 | 10.25% | +10.25% | 92.03% | 2.07% | 否：charge_fraction_max_change_pp_le_2,visible_NIR_radiance_relative_change_le_10pct,main_nonweak_line_change_le_10pct,net_high_effective_rate_change_le_10pct |
| B_reduced_M2R15_to_M2R20 | fixed_Te1.5_ne1e+16 | 0.089 | ArI +0.089 | 2.80% | +2.80% | 1.00% | 1.58% | 是 |
| B_reduced_M2R15_to_M2R20 | fixed_Te1.5_ne1e+17 | 0.048 | ArI -0.048 | 2.34% | +2.34% | 0.67% | 1.56% | 是 |
| B_reduced_M2R15_to_M2R20 | fixed_Te1.5_ne1e+18 | 0.935 | ArI +0.935 | 2.85% | +2.85% | 1.84% | 1.16% | 是 |
| B_reduced_M2R15_to_M2R20 | quasineutral_Te1.5 | 0.831 | ArI +0.831 | 1.62% | +1.62% | 1.91% | 1.37% | 是 |

准中性自洽密度变化与固定密度控制（相对 C10 基线，ArI 分数带符号 pp）：

| 模型 | 工况 | C10 ne (m^-3) | 模型 ne (m^-3) | ne 相对变化 | 固定 C10 ne 下原子动力学 | 电子密度反馈 | 总变化 |
|---|---|---|---|---|---|---|---|
| M2E15_explicit_n11_15 | quasineutral_Te1 | 1.732e+15 | 1.953e+15 | +12.77% | -0.019 | -0.003 | -0.022 |
| M2E15_explicit_n11_15 | quasineutral_Te1.5 | 5.760e+17 | 7.162e+17 | +24.36% | -11.270 | -2.753 | -14.023 |
| M2E15_explicit_n11_15 | quasineutral_Te2 | 1.008e+18 | 1.016e+18 | +0.86% | -0.815 | -0.011 | -0.826 |
| M2E20_explicit_n11_20 | quasineutral_Te1 | 1.732e+15 | 1.967e+15 | +13.58% | -0.020 | -0.003 | -0.024 |
| M2E20_explicit_n11_20 | quasineutral_Te1.5 | 5.760e+17 | 7.355e+17 | +27.71% | -13.259 | -2.693 | -15.952 |
| M2E20_explicit_n11_20 | quasineutral_Te2 | 1.008e+18 | 1.018e+18 | +0.98% | -0.935 | -0.011 | -0.946 |
| M2R15_reduced_n11_15 | quasineutral_Te1 | 1.732e+15 | 1.831e+15 | +5.69% | -0.009 | -0.001 | -0.010 |
| M2R15_reduced_n11_15 | quasineutral_Te1.5 | 5.760e+17 | 7.402e+17 | +28.51% | -13.624 | -2.792 | -16.416 |
| M2R15_reduced_n11_15 | quasineutral_Te2 | 1.008e+18 | 1.018e+18 | +1.02% | -0.972 | -0.011 | -0.984 |
| M2R20_reduced_n11_20 | quasineutral_Te1 | 1.732e+15 | 1.814e+15 | +4.74% | -0.008 | -0.001 | -0.008 |
| M2R20_reduced_n11_20 | quasineutral_Te1.5 | 5.760e+17 | 7.319e+17 | +27.07% | -13.089 | -2.496 | -15.585 |
| M2R20_reduced_n11_20 | quasineutral_Te2 | 1.008e+18 | 1.017e+18 | +0.95% | -0.905 | -0.010 | -0.915 |

D：新旧物理数据替换差异：B306→M2R20/M2E20 为总数据替换（含 n=11–20 超能级→显式/聚合表征变化与完整 CE），D_OldR20→M2R20 与 D_OldE20→M2E20 为仅补齐 6 组低态 CE 的纯数据更新对照：

| 对比 | 工况 | 最大|分数差| (pp) | ArI 带符号 Δ | 可见谱线 |Δ| | 净高态率 |Δ| | 净通量绝对误差 | 误差/总交换 |
|---|---|---|---|---|---|---|---|
| D_B306_to_M2R20_newdata | fixed_Te1.5_ne1e+18 | 3.812 | ArI -3.812 | 1.66% | 8.85% | 2.143e+16 | 1.61% |
| D_B306_to_M2R20_newdata | fixed_Te2_ne1e+17 | 2.547 | ArI -2.547 | 2.64% | 103.91% | 1.322e+16 | 24.56% |
| D_B306_to_M2R20_newdata | quasineutral_Te1.5 | 8.480 | ArI -8.480 | 6.23% | 29.40% | 4.362e+16 | 5.39% |
| D_B306_to_M2E20_newdata | fixed_Te1.5_ne1e+18 | 4.317 | ArI -4.317 | 2.75% | 9.96% | 2.428e+16 | 1.81% |
| D_B306_to_M2E20_newdata | fixed_Te2_ne1e+17 | 2.586 | ArI -2.586 | 2.91% | 105.48% | 1.343e+16 | 24.83% |
| D_B306_to_M2E20_newdata | quasineutral_Te1.5 | 8.848 | ArI -8.848 | 5.72% | 30.52% | 4.570e+16 | 5.57% |
| D_OldR20_to_M2R20_ce_update | fixed_Te1.5_ne1e+18 | 2.704 | ArI -2.704 | 2.46% | 6.02% | 1.521e+16 | 1.14% |
| D_OldR20_to_M2R20_ce_update | fixed_Te2_ne1e+17 | 0.330 | ArI -0.330 | 0.15% | 142.31% | 1.713e+15 | 3.18% |
| D_OldR20_to_M2R20_ce_update | quasineutral_Te1.5 | 3.396 | ArI -3.396 | 1.78% | 9.21% | 1.844e+16 | 2.28% |
| D_OldE20_to_M2E20_ce_update | fixed_Te1.5_ne1e+18 | 1.884 | ArI -1.884 | 1.69% | 3.98% | 1.060e+16 | 0.79% |
| D_OldE20_to_M2E20_ce_update | fixed_Te2_ne1e+17 | 0.044 | ArI -0.044 | 0.22% | 46.26% | 2.267e+14 | 0.42% |
| D_OldE20_to_M2E20_ce_update | quasineutral_Te1.5 | 2.240 | ArI -2.240 | 1.23% | 5.68% | 1.240e+16 | 1.51% |

- 所有相对变化同时给出带符号差值与判据使用的绝对值；缺失指标不填零；完整逐工况/通量预算（RR/DR/TBR/电离绝对与净通量、级联存活率、低态布居、主线与线比）见 `docs/CRV13_M3_REGRESSION_SUMMARY.json`。

## 9. 资产清单与本地恢复

- 资产 47 项、共 539757336 字节（与本报告渲染时的清单 `docs/CRV13_M2_M3_ASSET_MANIFEST.json` 的 total_bytes 一致），隔离目录恢复校验全部 SHA-256 一致（`restore_mode=explicit_local_copy_only`，未上传受限数据）；清单覆盖全部 9 份 M2/M3 跟踪摘要与 FAC CE/混合基/数据集文件。

## 10. 候选决策与五个必答问题

- 决策：保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认参考仍为 `crv12_306state`，未注册 v1.3 默认候选）。综合依据：数据覆盖显著改善（11/11 低态组、6 个缺失组 156 条未重建通道降至 0、19p/20p 混合重叠映射闭合）；数值稳定性经精确消元与三态验收测试确认；但原 2pp/10% 判据下显式同源序列 0/12、约化同源序列 0/12（B 段显式 8/12、约化 12/12；A 段 0/12），未达到替换默认参考的门槛。
- 1）完成了哪些新的原子动力学数据计算？— FAC 1.1.5 完整 11 组低态 → n=11–20 s/p/d 分块 CE（5 个 n 段分块并行，各 5252 条，共 26260 对；含 3d/5p/5d/6d/4f/5f 6 个新低态组与 19p/20p J=0 混合重叠映射）；以及 19p/20p 混合基证据、M2 装配模型（M2E20/M2E15/M2R20/M2R15）、M3 电离/TBR 与辐射审计、精确消元参照与 12 工况同源回归。
- 2）原来缺失的高态碰撞通道是否已经恢复？— 由超能级拆除删除的 6 个低态组通道（156 条）已全部恢复（0 条未重建）；19p J=0 的 31 块缺口经混合重叠映射闭合；但高态间 CE（HI_BASE↔HI_FG 为最大类，代理尺度约占总交换 40%；HI_SPD↔HI_FG 与 HI_SPD 内部约 5%）仍未计算，属有量化优先级的开放边界。
- 3）n15→20 的稳定性是否得到进一步支持？— 见第 8 节 B 段：显式 B 段通过 8/12（失败 4 项：fixed_Te1_ne1e+16、fixed_Te1_ne1e+17 的净高态率 13.4%/31.4%，fixed_Te1.5_ne1e+17 分数 2.94 pp 与净高态率 66.3%，fixed_Te2_ne1e+17 净高态率 145.6%）、约化 B 段 12/12；相对 A 段（n10→15）的 0/12（Te=1.5 工况 ArI 变化 4.6–16.6 pp）显著更稳定，支持 n15→20 高态尾部趋稳，但不宣告完全收敛。
- 4）剩余误差来自原子数据、态截断、约化还是密度反馈？— 多因素并存：统计权重约化误差 fixed_Te1.5_ne1e+18 1.325 pp，fixed_Te2_ne1e+17 0.326 pp，quasineutral_Te1.5 1.291 pp（固定基线 ne）；CE 数据更新（OldE20→M2E20）单独造成 2.24 pp（quasineutral_Te1.5）；准中性 Te1.5 下 M2E20 相对 C10 的 ArI 总变化 -15.95 pp 中，固定基线 ne 下原子动力学 -13.26 pp、电子密度反馈 -2.69 pp；高态间 CE（HI_BASE↔HI_FG）与低能 DR 终态分支仍是未纳入的候选来源，不能归因于单一机制。
- 5）下一轮是否真的有必要扩展 n>20？— 没有必要优先扩展 n>20：B 段（n15→20）较 A 段（n10→15）显著稳定，主要阻塞在于未计算的高态间碰撞（尤其 HI_BASE↔HI_FG）、统计权重约化误差、低能 DR 精细结构终态与数据替换差异。下一轮优先级应是定向高态间 FAC CE 与 DR 终态约束，而不是扩大 n 截断；本轮停止，不自动启动新的架构/泛化工程。

## 11. 限制与未解决问题

- 全部 FAC/快速结构 CE/RR/CI 结果为理论计算研究候选，不构成实验验证（E0–E3 级）；所有敏感性为结构敏感性，不是置信区间。
- 高态间碰撞 CE（M2-03）仅完成筛选，未计算全组合；激发-电离至激发 Ar II 能级、n>20 尾部、f_g n≥10 的 RR/CE、低能 DR 精细结构终态分支、缺失 A 目标线（19 项开放）仍未闭合。
- 数据为本地受限派生资产，按显式本地复制恢复，未上传受限数据。
- 温度网格为 1.0–4.5 eV（步长 0.25 eV）线性插值：所有装配过程在网格节点严格满足详细平衡；在网格中点直接线性插值两侧速率时，受 exp(ΔE/T) 插值偏差影响，小能隙对的表观详细平衡偏离可达约 39%（插值伪影，非源数据不一致；后续可考虑按详细平衡在求值温度重构）。

## 12. 证据文件

- `docs/CRV13_M2_CHANNEL_COVERAGE_SUMMARY.json`、`docs/CRV13_M2_ASSEMBLY_SUMMARY.json`、`docs/CRV13_M2_19P20P_MIXING_EVIDENCE.json`、`docs/CRV13_M2_HH_SCREENING_SUMMARY.json`
- `docs/CRV13_M3_IONIZATION_TBR_AUDIT_SUMMARY.json`、`docs/CRV13_M3_RADIATIVE_AUDIT_SUMMARY.json`、`docs/CRV13_M3_EXACT_REDUCTION_SUMMARY.json`、`docs/CRV13_M3_ONEFACTOR_SUMMARY.json`、`docs/CRV13_M3_REGRESSION_SUMMARY.json`、`docs/CRV13_M2_M3_ASSET_MANIFEST.json`
