# ArSpecTwin CR v1.3 M8 复合/电离尾部闭合、DR 终态约束与物理验收报告

日期：2026-12-26｜分支：`codex/crv13-m8-recombination-ionization-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）

## 1. 结论摘要

- M8-01 Ar II 激发态电离闭合：使用本地 AKD-68 密网格 Ar II 121 级 FAC CI 输出与新增密网格 3s3p6(T03) FAC CI，按配置+2J+同一多重态能量序闭合 M7 剩余 35 个缺口态中的 **22/35** 个状态（8 个 4s、13 个 4p、T03）；相对基线场景/拟合总率在 Te=2 eV 的比值范围 0.086–4.250（中位 3.756），说明旧场景率与新 FAC 速率差异显著；保留基线 Ar III 分支份额并重建 54/66 条配对 TBR（12 条分支因基线无 TBR 反向过程而未伪造），基线 TBR 回算最大相对误差 2.04e-09、新 TBR 回算误差 0.0e+00。M8E20_fac_ar2_ionization 模型 560 态/259,967 过程；关键工况相对 M7E20 的最大电荷分数变化 0.001162 pp、可见谱线 |Δ| ≤0.001305%，全部判据通过；剩余 **13 个**（5 个高价 3d 项 + 8 个 AKD87 5s/4d 态）因配置+2J 映射歧义保留为场景来源。
- M8-02 高 n RR 尾部：FAC 聚焦结构完成 n=21..26 s/p/d（18 个组态）RR 计算；Te=2 eV 尾部加权 RR 率 4.9949e-20 m^3/s，占 AKD-97 tier15（n≤20，4.979e-19）的 **10.03%**；分壳率约 8.2–8.5e-21 m^3/s，n=21..26 对数斜率 -0.0419。注意 n=27..30 能级在该聚焦结构中落在 Ar II 3p5 上方（~16.6 eV > 14.5 eV），FAC RRTable 未产生束缚 RR 块，已显式记录为数值边界；高-l f/g/h/i 尾部仍未计算；没有强行外推或改写 CR 模型。
- M8-03 DR 终态约束：本地无态分辨 ADF09 数据，保持 Arnold 2017 每母态总率约束，比较 A 基态（ArI:T01）与 B 低 4s（T02–T05）/C 低 4p（T06–T15）按统计权重分配的显式终态情景；每个母态总 DR 通量最大相对守恒误差 ≤2.94e-16。终态分配对关键工况影响很小（ArI 最大变化 B -0.0025 pp、C -0.0060 pp，全部判据通过）；明确未伪造终态分支数据，终态分配不确定性已量化。
- 本阶段仍不改变默认参考模型，保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛；全部为理论计算研究候选，不构成实验验证。M9 将吸收高 n 尾部/完整结构复核并开展完整 CR 稳态、瞬态与光谱验收。

## 2. M8-01 Ar II 激发态电离闭合

- 输入：密网格 Ar II CI `outputs/akd01-akd07/runs/akd68-690a4a7eafd6/ar2_4d4f/dense.cir`（SHA-256 `c714396ade41cae21a5447c46faf241404a0a72ed472e132a7cf4f598abb7cfc`，504 个块）；T03 专用密网格 FAC CI `outputs/crv13_m8_fac/ar2_t03/t03.cir`（7 个块）。
- 映射：22 个状态唯一映射（4s 按 2J 组能量序完整匹配 8/8；4p 取各 2J 最低能级匹配 13/13；T03 为唯一 3s1 密网格 CI 能级）；model−FAC 能量差在 4s 为 −0.26~0.84 eV、4p 为 +0.79~+1.03 eV。

| 状态 | 配置 | 2J | 模型能量(eV) | FAC 指数 | FAC 能量(eV) | 能量差(eV) |
|---|---|---|---|---|---|---|
| ArII:T10 | 3s2.3p4.(3P).4s | 1 | 16.812 | 4 | 15.991 | +0.822 |
| ArII:T12 | 3s2.3p4.(3P).4s | 1 | 17.266 | 10 | 16.640 | +0.625 |
| ArII:T33 | 3s2.3p4.(1S).4s | 1 | 20.744 | 48 | 21.008 | -0.264 |
| ArII:T09 | 3s2.3p4.(3P).4s | 3 | 16.749 | 3 | 15.906 | +0.842 |
| ArII:T11 | 3s2.3p4.(3P).4s | 3 | 17.140 | 9 | 16.509 | +0.631 |
| ArII:T20 | 3s2.3p4.(1D).4s | 3 | 18.427 | 18 | 17.789 | +0.638 |
| ArII:T08 | 3s2.3p4.(3P).4s | 5 | 16.644 | 2 | 15.813 | +0.831 |
| ArII:T21 | 3s2.3p4.(1D).4s | 5 | 18.454 | 19 | 17.801 | +0.653 |
| ArII:T26 | 3s2.3p4.(3P).4p | 1 | 19.305 | 26 | 18.279 | +1.026 |
| ArII:T30 | 3s2.3p4.(3P).4p | 1 | 19.643 | 32 | 18.681 | +0.961 |

22 个闭合状态的 Te=2 eV 总电离率对比（基线场景/拟合 vs 密网格 FAC）：

| 状态 | 配置 | 基线来源 | 基线总率(m^3/s) | FAC 总率(m^3/s) | 比值 FAC/基线 |
|---|---|---|---|---|---|
| ArII:AKD87_4P2D32 | 3s2.3p4.(3P).4p | ['akd87-scenario-network'] | 2.928e-16 | 1.196e-15 | 4.087 |
| ArII:AKD87_4P2P12 | 3s2.3p4.(3P).4p | ['akd87-scenario-network'] | 2.985e-16 | 1.189e-15 | 3.984 |
| ArII:AKD87_4P2P32 | 3s2.3p4.(3P).4p | ['akd87-scenario-network'] | 3.085e-16 | 1.304e-15 | 4.227 |
| ArII:T03 | 3s.3p6 | ['akd-research-cross-charge'] | 1.266e-17 | 1.094e-18 | 0.086 |
| ArII:T08 | 3s2.3p4.(3P).4s | ['akd-research-cross-charge'] | 6.157e-17 | 1.591e-16 | 2.585 |
| ArII:T09 | 3s2.3p4.(3P).4s | ['akd-research-cross-charge'] | 6.488e-17 | 1.595e-16 | 2.459 |
| ArII:T10 | 3s2.3p4.(3P).4s | ['akd-research-cross-charge'] | 6.699e-17 | 1.596e-16 | 2.382 |
| ArII:T11 | 3s2.3p4.(3P).4s | ['akd-research-cross-charge'] | 7.891e-17 | 2.239e-16 | 2.837 |
| ArII:T12 | 3s2.3p4.(3P).4s | ['akd-research-cross-charge'] | 8.403e-17 | 2.236e-16 | 2.661 |
| ArII:T20 | 3s2.3p4.(1D).4s | ['akd-research-cross-charge'] | 1.501e-16 | 2.803e-16 | 1.867 |
| ArII:T21 | 3s2.3p4.(1D).4s | ['akd-research-cross-charge'] | 1.522e-16 | 2.291e-16 | 1.505 |
| ArII:T24 | 3s2.3p4.(3P).4p | ['akd-research-cross-charge'] | 2.236e-16 | 8.842e-16 | 3.955 |
| ArII:T25 | 3s2.3p4.(3P).4p | ['akd-research-cross-charge'] | 2.279e-16 | 8.868e-16 | 3.891 |
| ArII:T26 | 3s2.3p4.(3P).4p | ['akd-research-cross-charge'] | 2.330e-16 | 8.737e-16 | 3.750 |
| ArII:T27 | 3s2.3p4.(3P).4p | ['akd-research-cross-charge'] | 2.561e-16 | 1.063e-15 | 4.149 |
| ArII:T28 | 3s2.3p4.(3P).4p | ['akd-research-cross-charge'] | 2.632e-16 | 1.063e-15 | 4.040 |
| ArII:T29 | 3s2.3p4.(3P).4p | ['akd-research-cross-charge'] | 2.714e-16 | 1.053e-15 | 3.881 |
| ArII:T30 | 3s2.3p4.(3P).4p | ['akd-research-cross-charge'] | 2.758e-16 | 1.047e-15 | 3.797 |
| ArII:T31 | 3s2.3p4.(3P).4p | ['akd-research-cross-charge'] | 3.244e-16 | 1.142e-15 | 3.519 |
| ArII:T32 | 3s2.3p4.(3P).4p | ['akd-research-cross-charge'] | 3.252e-16 | 1.224e-15 | 3.762 |
| ArII:T33 | 3s2.3p4.(1S).4s | ['akd-research-cross-charge'] | 4.782e-16 | 5.135e-16 | 1.074 |
| ArII:T34 | 3s2.3p4.(3P).4p | ['akd87-scenario-network'] | 2.810e-16 | 1.194e-15 | 4.250 |

- 剩余 13 个未闭合缺口态：ArII:AKD87_4D2F52, ArII:AKD87_4D2F72, ArII:AKD87_4D4D32, ArII:AKD87_4D4D52, ArII:AKD87_4D4F52, ArII:AKD87_4D4F72, ArII:AKD87_4D4P52, ArII:AKD87_5S2P32, ArII:T17, ArII:T18, ArII:T19, ArII:T22, ArII:T23（5 个高价 3d 项 + 8 个 AKD87 5s/4d 态；配置+2J 对应的 FAC 多重态选择存在歧义，未强行映射）。
- 过程重建：66 条电离分支（22 态 ×3 分支，分支份额最大误差 2.2e-16）与 54 条配对 TBR 重置；12 条分支（T34 + 3 个 AKD87 4p 态）基线无 TBR 反向过程，未伪造 TBR。
- 关键工况影响（M8E20_fac_ar2_ionization vs M7E20）：最大电荷分数差 0.001162 pp（ne1e18）、可见谱线 |Δ| ≤0.001305%、主非弱线 |Δ| ≤0.001477%；全部关键工况判据通过。电离率绝对增幅较大但 CR 电荷平衡变化很小，需在 M9 与完整结构/实验复核下继续评估。

## 3. M8-02 高 n 辐射复合尾部

| 主量子数壳层 | Te=2eV 加权 RR 率 (m^3/s) |
|---|---|
| n21 | 8.4962e-21 |
| n22 | 8.3317e-21 |
| n23 | 8.2402e-21 |
| n24 | 8.1926e-21 |
| n25 | 8.1776e-21 |
| n26 | 8.5108e-21 |

- n=21..26 总率：Te=2 eV 4.9949e-20、Te=1.5 eV 7.4797e-20、Te=3 eV 2.8464e-20 m^3/s；占 AKD-97 tier15 (2 eV) 的 10.03%。
- n=21..26 拟合：ln(shell_rate_2eV) = a + p ln(n) for positive shells n=21..26，斜率 -0.0419；仅诊断，不外推、不改写 CR 模型。
- 数值边界：n=27..30 在本聚焦结构中 FAC 能级位于 Ar II 3p5 上方（约 16.6 eV > 14.5 eV），RRTable 不产生束缚 RR 块，故只对 n=21..26 正块求和；n≥27、高-l f/g/h/i 尾部与完整结构增量仍是开放边界。

## 4. M8-03 DR 终态约束与分配敏感性

| 终态情景 | 工况 | ArI Δ(pp) | 最大|分数差|(pp) | 可见谱线|Δ| | 净高态率|Δ| | 判据 |
|---|---|---|---|---|---|---|
| B_low_4s_stat | fixed_Te1.5_ne1e+17 | -0.00036 | 0.00036 | 0.0072% | 0.0117% | 是 |
| B_low_4s_stat | fixed_Te1.5_ne1e+18 | -0.00242 | 0.00242 | 0.0159% | 0.0035% | 是 |
| B_low_4s_stat | quasineutral_Te1.5 | -0.00249 | 0.00249 | 0.0184% | 0.0039% | 是 |
| C_low_4p_stat | fixed_Te1.5_ne1e+17 | -0.00043 | 0.00043 | 0.0597% | 0.0140% | 是 |
| C_low_4p_stat | fixed_Te1.5_ne1e+18 | -0.00598 | 0.00598 | 0.1357% | 0.0087% | 是 |
| C_low_4p_stat | quasineutral_Te1.5 | -0.00562 | 0.00562 | 0.1403% | 0.0088% | 是 |

- A 基线：ArII:T01/T02 → ArI:T01（Arnold 2017 每母态总率约束）；B 情景按统计权重分配至 ArI:T02–T05（4s），C 情景分配至 ArI:T06–T15（4p）；各情景每母态 DR 总率守恒最大相对误差 ≤2.94e-16。
- 本地 ADF09 态分辨数据仍不存在（记录为 `adf09_local_state_resolved_data_present=false`），本研究只量化终态分配敏感性与总量约束，不把它当作实测/批准的分支比；B/C 差异很小（亚 0.01 pp），不改变当前 CR 结论。

## 5. 验收判断、限制与资产

- 固定 n≤20 的 M7 主模型保持不变；M8 新增的 Ar II 电离闭合模型与高 n RR 尾部、DR 终态约束均为研究候选，未升级默认模型，未宣称 v1.3 收敛。
- 主要未闭合项：Ar II 剩余 13 个电离缺口态（高价 3d + AKD87 5s/4d）、n≥27 与高-l f/g/h/i RR 尾部、M8 聚焦结构与完整 261 级/更大结构速率对照、无本地 ADF09 终态分辨数据、实验 E4–E6；Ar II 4s/4p 映射为配置+2J+能量序研究候选，需要独立身份复核。
- 全部结果为理论计算研究候选，不构成实验验证；不新增架构改造、不接实验仪器、不写 Paper。

- 资产清单：14 项、468,323,743 字节，隔离恢复 SHA-256 全部一致（PASS_RESEARCH_CANDIDATE）；类别计数 {'cr_dataset_m8_ionization': 1, 'fac_input_script': 6, 'fac_m8_ar2_t03': 2, 'fac_m8_rr_tail': 2, 'tracked_summary': 3}。
- 证据摘要：`docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json`、`docs/CRV13_M8_RR_TAIL_SUMMARY.json`、`docs/CRV13_M8_DR_TERMINAL_CONSTRAINTS_SUMMARY.json`、`docs/CRV13_M8_ASSET_MANIFEST.json`。
