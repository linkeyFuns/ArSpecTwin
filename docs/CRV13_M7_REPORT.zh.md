# ArSpecTwin CR v1.3 M7 碰撞网络最终收口与约化/物理验收报告

日期：2026-12-26｜分支：`codex/crv13-m7-final-network-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）

## 1. 结论摘要

- M7-01 模型科学对照：从 M6E20 修复旧 38 对反转能量序详细平衡后得到 M7E20_fliprepaired，并直接裁剪 C10（300 态、61993 过程）与 E15（430 态、101513 过程）；M7E15/C10 全部公共能级、跃迁与过程数值与父模型逐条一致。旧 38 对修复在 12 工况的最大影响：E20 分数变化 0.0069 pp、可见谱线相对变化 0.0067%、净高态率 0.169%；E15 对应最大 0.0078 pp / 0.0074% / 0.332%，全部 12 工况满足判据。
- M7-02 剩余 FAC 碰撞计算：共装配 42,567 对新增碰撞对（85,134 条激发/退激发过程；类别 fgspd_remaining=24960, spd_internal_cross=13520, spd_internal_within=3250, fg_same_config=792, low_missing=45）。剩余 FG 组态↔全部 s/p/d 配对 24960/24960；s/p/d 段内跨 n 13520/13519（13520 完整；期望差全部来自 19p/20p J=0 基组重映射）；s/p/d 同 n 组内（含同组态/不同 l）3250/3251（3250 完整；同上）低态缺口新增 45 对（45 对为 4p–4p 同组态；4s→FG 的 14 对基准缺失对在 FAC low_fg 中无正速率块，按选择定则/零速率记录，未伪造），剩余 15 对（4s(J=0)→FG 14 对 + 4s–4p 1 对）；FG 同组态 792 对已独立计算并装配 792/792。新模型过程数：M7E20 259967、M7E15 144917、M7R20 66673、M7R15 65161。
- M7-03 主要阻塞谱线定位：Te=1.5 eV、ne=10^17 m^-3 下 M5E20→M6E20 变化最大的可见主非弱线为 `rad:ArI:T12->ArI:T04`（3s2.3p5.(2P*<1/2>).4p → 3s2.3p5.(2P*<1/2>).4s），辐射亮度由 1.7982e-05 变为 2.4519e-05 W m^-2 sr^-1，相对变化 +36.352%。精确伴随线性响应分解（总和与上能级布居变化一致）：`crv13_m6_fac_excitation:ArI:T04->ArI:T12` 单条过程贡献 3.5556e+08 m^-3（占 Δn 的 100.6%），分组贡献 m6_low +3.5317e+08、m6_fg_internal -3.9249e+07、m6_spd_cross +3.9069e+07；阻塞不是高态碰撞或级联再电离主导，而是 M6 新增低态 4s→4p 缺失激发通道直接驱动 ArI:T04→T12。
- M7-04 约化与物理验收：M7E20 显式仍作为主证据；精确消元参照复现显式（全部工况最大相对布居差 <1e-8，最高 4.64e-10）；统计权重约化 R20 相对显式的关键工况最大电荷分数差 1.5850 pp（Te1.5 ne1e17 ArI +1.585 pp、可见谱线 |Δ| 1.99%、净高态率 |Δ| 54.91%，低密度净高态率判据未过；ne1e18 与准中性全部判据通过）；超能级聚合丢失的显式碰撞交换通量份额在关键工况为 fixed_Te1.5_ne1e+16=0.001%, fixed_Te1.5_ne1e+17=0.003%, fixed_Te1.5_ne1e+18=0.007%, quasineutral_Te1.5=0.007%（内部过程 12,740 条+方向冲突 23,094 条显式过程，对应 350 个聚合方向冲突键）。因此发布决定：`KEEP_EXPLICIT_AS_PRIMARY_EVIDENCE_REDUCED_NOT_FOR_LOW_DENSITY_ACCEPTANCE`。
- M7-04 高精度对照与 Ar II 数据准备：261 级完整 ground+n=11–20 s/p/d 结构对 15d→16p（120 对）与 15p→16s（40 对）高精度重算；与 M6 分块 spd4 结构（非 M7 新 focused 结构）比较，全网格最大相对差异 252.94 / 117.54 来自能隙约 0.176 eV / 0.179 eV 的普通 Rydberg 对（不在 <0.01 eV 近简并子集内），近简并对（sample0 64 对、sample1 20 对）网格最大相对差异为 8.15 / 2.38；表明结构敏感性不限于近简并，且 M7 新增 focused 结构速率尚未经完整结构高精度核验。Ar II 数据准备记录：45 个 Ar II 态中有专用截面来源 10 个、仅场景/拟合来源缺口 35 个；Ar II→Ar I 复合仅来自 ArII:T01, ArII:T02，其余 43 个激发态母态缺失，n>20 尾部与 DR 终态分布尚未闭合。
- M7-05 12 工况回归（原 2pp/10% 预算不变）：M6→M7 显式 Te1.5 ne1e17 ArI 变化 +7.137 pp、Te1.5 ne1e18 +1.882 pp、准中性 +2.490 pp；公平 A 段（M7C10→M7E15）显式 4/12，公平 B 段显式 4/12、约化 3/12，两段联合显式 4/12。Te1.5 ne1e17 仍为阻塞工况；未调整阈值，仍保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。
- 边际通道归因（Te1.5 ne1e17，相对 M6E20）：spd_internal（段内跨 n+同 n，16,770 对）累加 ArI +6.992 pp（本批增量 6.985 pp），是 M6→M7 变化主因；FGSPD 累加至 +7.144 pp（增量 0.152 pp），FG same-config 后 +7.137 pp；旧 38 对修复 +0.0069 pp、低态 4p–4p 增量 0.0001 pp。
- 近简并敏感性：剔除 M7 新增中模型能隙 <0.01 eV 的 8,584 条激发/退激发过程（4,292 对）后，M6→M7 显式 ArI 变化由 Te1.5 ne1e17 +7.137 pp 降为 +3.633 pp（主非弱线 16.3%→9.3% 该项通过，但仍因 ArI 变化超 2pp 与净高态率 32.1% 超 10% 判据未过），ne1e18 +0.835 pp 与准中性 +1.088 pp 判据通过；近简并通道贡献显著但非全部，且高精度对照显示结构敏感性不限于近简并，故主模型保留全部实际计算对并披露该敏感性。
- 固定 n≤20 主要碰撞网络本轮已完成剩余高态与段内 FAC 计算，但配对覆盖率不等于科学完成度：约化低密度偏差、近简并速率结构敏感性、Ar II 激发态电离、RR/DR 尾部（n>20）、DR 终态约束与实验验证仍开放。全部结果为理论计算研究候选，不构成实验验证。

## 2. M7-01 模型科学对照与旧 38 对反转速率修复

| 检查 | C10_in_E15 | E15_in_E20 | C10_in_E20 |
|---|---|---|---|
| 能级子集 | True | True | True |
| 过程子集/数值一致 | True/True | True/True | True/True |
| 跃迁子集/数值一致 | True/True | True/True | True/True |

| 模型 | 能级数 | 跃迁数 | 过程数 |
|---|---|---|---|
| M7E20_fliprepaired | 560 | 86260 | 174833 |
| M7E15_fromM7E20 | 430 | 46454 | 101513 |
| M7C10_fromM7E20 | 300 | 20836 | 61993 |

旧 38 对反转速率修复（按正确 (g_high/g_low)^2 缩放旧反转块）的影响：

| 对照 | 工况 | ArI Δ(pp) | 最大|分数差|(pp) | 可见谱线|Δ| | 净高态率|Δ| | 判据 |
|---|---|---|---|---|---|---|
| old38_repair_explicit_M6E20_to_M7E20 | fixed_Te1.5_ne1e+17 | +0.0069 | 0.0069 | 0.0067% | 0.0567% | 是 |
| old38_repair_explicit_M6E20_to_M7E20 | fixed_Te1.5_ne1e+18 | +0.0002 | 0.0002 | 0.0002% | 0.0003% | 是 |
| old38_repair_explicit_M6E20_to_M7E20 | quasineutral_Te1.5 | +0.0005 | 0.0005 | 0.0002% | 0.0007% | 是 |
| old38_repair_explicit_M6E15_to_M7E15 | fixed_Te1.5_ne1e+17 | +0.0078 | 0.0078 | 0.0074% | 0.0770% | 是 |
| old38_repair_explicit_M6E15_to_M7E15 | fixed_Te1.5_ne1e+18 | +0.0005 | 0.0005 | 0.0003% | 0.0007% | 是 |
| old38_repair_explicit_M6E15_to_M7E15 | quasineutral_Te1.5 | +0.0009 | 0.0009 | 0.0005% | 0.0012% | 是 |

- 修复方法：multiply both excitation and deexcitation tables by (g_high/g_low)^2 to convert old (g_low/g_high) prefactor to correct (g_high/g_low) detailed-balance reconstruction；共 38 对，全部来自冻结 M4/M5 模型继承的反转能量序显式块；M7-01 不改写冻结模型摘要。

## 3. M7-02 剩余 FAC 碰撞计算与统一 M7 模型

| 通道类 | 期望对数 | 实算计对数 | 覆盖情况 |
|---|---|---|---|
| fgspd_remaining | 24960 | 24960 | 缺 0 / 超 0 |
| spd_internal_cross | 13519 | 13520 | 缺 25 / 超 26 |
| spd_internal_within | 3251 | 3250 | 缺 26 / 超 25 |
| 低态缺口 | - | 45 | FAC 正速率 411，基线已有 366，M7 新增 45，剩余 15 |
| fg_same_config | 792 | 792 | 缺 0 / 超 0 |

- s/p/d 段内期望集合差异：跨 n missing/unexpected=25/26、同 n=26/25；缺失/超集全部只涉及 4 个 fast-J0 赋值态（cross=True、within=True），实算覆盖分别为 13,520 与 3,250 对（完整），不是通道缺失。

| 模型 | 能级数 | 跃迁数 | 过程数 |
|---|---|---|---|
| M7E15_unified_explicit | 430 | 46454 | 144917 |
| M7E20_unified_explicit | 560 | 86260 | 259967 |
| M7R15_unified_reduced | 303 | 21477 | 65161 |
| M7R20_unified_reduced | 306 | 22114 | 66673 |
| M7C10_sliced | 300 | 20836 | 63667 |

- FAC 来源与分块：60 个源结构（60 个分块），输入文件 combined SHA-256 `4aac2f7a877fed9ef50f8a0c25ef0b9c2753ca83b8c1b287403dc82582f8bc09`；映射最小共享基混合重叠 min(self_overlap)=0.7251，best-match 失配总数 0；打印公式最大相对误差 7.42e-05，模型 vs 打印最大误差 3.6e-15。
- 反转能量序块审计：新增源中反转块共 68 个，按 (g_high/g_low) 重建后的反算最大相对误差 4.78e-16。
- 结构策略：M7 段内与跨段 s/p/d 计算采用 ground+涉及组态的聚焦结构并按 n 对拆分（n=19/20 含 19p+20p 旁观组态保持 4 个 J=0 混合态集合；J=0 基组混合最优分配使少量跨 n 标签重映射，期望集合缺失/超集差全部涉及这 4 个 J=0 态并已显式核对）；FG same-config 为每配置独立结构（66 对/配置）；高精度对照使用完整 ground+n=11–20 s/p/d 261 级结构。
- 低密度/低态选择规则核实：同组态 4p–4p 与 FG 同组态由 FAC CETable 直接计算（不按电偶极辐射禁戒假定为零）；低态剩余 15 对 = 4s(J=0)→FG 14 对（FAC low_fg 对这些对无正速率块，其余 366 个正块均已在基线）+ 4s–4p 1 对（M6 低态 FAC 零速率），保留真实记录。
- 约化模型过程保留：M7R20/M7R15 保留显式非映射过程 63667/63667 与 63667/63667；M7R20 另生成 3006 条超能级聚合有效过程。
- 近简并速率审计：M7 新增激发最大 Te1.5 速率 3.213e-08 m^3/s，为旧过程最大 1.960e-08 的 1.64 倍；模型能隙 <0.01 eV 的 4292 对占新增激发速率和 95.0%；前 10/前 100 条占 8.0%/40.9%。
- 近简并高 Rydberg 速率对能量序和结构敏感；M7 保留全部实际计算对；M7-04 小样本高精度结构对照（比较 M6 spd4 跨带结构 vs 261 级完整结构，尚未覆盖 M7 focused 段内结构）披露结构敏感性（第 5 节），不以调阈值方式剔除。

## 4. M7-03 主要谱线阻塞定位与精确线性响应分解

| 排名 | 跃迁 | M5 辐射亮度 | M6 辐射亮度 | 相对变化 |
|---|---|---|---|---|
| 1 | rad:ArI:T12->ArI:T04 | 1.7982e-05 | 2.4519e-05 | +36.352% |
| 2 | rad:ArII:T27->ArII:T08 | 3.1985e-05 | 3.3125e-05 | +3.566% |
| 3 | rad:ArI:T07->ArI:T02 | 1.3587e-04 | 1.3811e-04 | +1.650% |
| 4 | rad:ArI:T08->ArI:T02 | 1.9879e-05 | 2.0196e-05 | +1.595% |
| 5 | rad:ArI:T08->ArI:T03 | 4.3720e-05 | 4.4417e-05 | +1.595% |
| 6 | fac82_rad:ArI:AKD82_F060->ArI:T05 | 1.8938e-04 | 1.8714e-04 | -1.184% |
| 7 | rad:ArII:T24->ArII:T08 | 2.3080e-05 | 2.3337e-05 | +1.112% |
| 8 | rad:ArI:T10->ArI:T02 | 4.4893e-05 | 4.5265e-05 | +0.830% |

- 最阻塞谱线：`rad:ArI:T12->ArI:T04`，上能级 ArI:T12（3s2.3p5.(2P*<1/2>).4p），下能级 ArI:T04（3s2.3p5.(2P*<1/2>).4s）， Einstein A = 1.860e+07 s^-1。
- 上能级布居：M5 9.7246e+08 → M6 1.3260e+09 m^-3，变化 +3.5350e+08（+36.352%），与辐射亮度变化一致。

| 分组 | 对 Δn 的贡献 (m^-3) |
|---|---|
| m6_low | +3.5317e+08 |
| m6_fg_internal | -3.9249e+07 |
| m6_spd_cross | +3.9069e+07 |
| m6_fgspd | +3.5865e+05 |
| m6a_ar2_ar3_db_repair | +1.5905e+05 |

前 10 条过程（精确伴随线性响应分解）：

| 过程 | 分组 | Te1.5 速率差 (m^3/s) | 布居贡献 (m^-3) |
|---|---|---|---|
| crv13_m6_fac_excitation:ArI:T04->ArI:T12 | m6_low | 9.491e+04 | +3.5556e+08 |
| crv13_m6_fac_deexcitation:ArI:CRV13_16p_tj0_r0->ArI:CRV13_15d_tj2_r1 | m6_spd_cross | 2.456e+09 | -3.0651e+07 |
| crv13_m6_fac_deexcitation:ArI:CRV13_16p_tj0_r0->ArI:CRV13_13d_tj2_r1 | m6_spd_cross | 1.464e+07 | +2.1949e+07 |
| crv13_m6_fac_excitation:ArI:CRV13_14p_tj0_r0->ArI:CRV13_16s_tj2_r0 | m6_spd_cross | 1.975e+07 | -1.3965e+07 |
| crv13_m6_fac_deexcitation:ArI:CRV13_16p_tj0_r0->ArI:CRV13_12d_tj2_r1 | m6_spd_cross | 1.914e+06 | +1.1225e+07 |
| crv13_m6_fac_deexcitation:ArI:CRV13_16p_tj0_r0->ArI:CRV13_15d_tj2_r0 | m6_spd_cross | 8.461e+07 | -8.1616e+06 |
| crv13_m6_fac_excitation:ArI:CRV13_16p_tj0_r1->ArI:CRV13_15d_tj2_r2 | m6_spd_cross | 1.960e+09 | +5.8324e+06 |
| crv13_m6_fac_excitation:ArI:CRV13_15p_tj0_r0->ArI:CRV13_16s_tj2_r0 | m6_spd_cross | 6.620e+08 | -5.5422e+06 |
| crv13_m6_fac_excitation:ArI:CRV13_12p_tj0_r0->ArI:CRV13_16s_tj2_r0 | m6_spd_cross | 1.339e+06 | -5.1453e+06 |
| crv13_m6_fac_deexcitation:ArI:CRV13_16p_tj0_r0->ArI:CRV13_14d_tj2_r1 | m6_spd_cross | 6.438e+08 | +4.8953e+06 |

- 上能级总流入/流出（M5→M6）：激发流入 3.094e+15→1.520e+16 m^-3 s^-1，辐射级联流入 2.903e+16→2.895e+16，自发辐射流出 3.224e+16→4.396e+16；gross 总源项差（高态激发/低态/复合/电离）见摘要 JSON（deexcitation_from_high:+9.98e+18, deexcitation_from_low:-1.38e+15, excitation_to_high_from_high:+1.01e+19, excitation_to_high_from_low:-4.80e+15, excitation_to_low_from_low:+1.51e+16, ionization_from_ArI:+1.94e+14）。
- 检查：worst_line_relative_change_matches_regression=True, linear_response_sums_to_population_change=True, group_contributions_sum=True, solver_population_matches_constrained_solve=True；线性响应分解总和与约束求解布居变化一致。

## 5. M7-04 约化模型验收、高精度 FAC 对照与 Ar II 尾部准备

| 精确消元工况 | 最大相对布居差 | 最大分数差 (pp) | ne 相对差 |
|---|---|---|---|
| fixed_Te1.5_ne1e+18 | 9.52e-12 | 0.0000 | 0.00e+00 |
| fixed_Te2_ne1e+17 | 4.64e-10 | 0.0000 | 0.00e+00 |
| quasineutral_Te1.5 | 1.44e-11 | 0.0000 | 1.12e-11 |

- 精确消元研究状态：PASS_RESEARCH_CANDIDATE；除 260 个显式 n=11–20 s/p/d 态后精确重构，与显式求解的布居差达到数值精度（<1e-8），作为模型约化参照。

统计权重约化 M7R20 相对显式 M7E20 的误差（关键工况）：

| 工况 | ArI Δ(pp) | 最大|分数差|(pp) | 可见谱线|Δ| | 主非弱线|Δ| | 净高态率|Δ| | 判据 |
|---|---|---|---|---|---|---|
| fixed_Te1.5_ne1e+16 | +1.4088 | 1.4088 | 0.80% | 2.2% | 14.91% | 否 |
| fixed_Te1.5_ne1e+17 | +1.5850 | 1.5850 | 1.99% | 3.2% | 54.91% | 否 |
| fixed_Te1.5_ne1e+18 | +0.1519 | 0.1519 | 0.34% | 1.0% | 0.22% | 是 |
| quasineutral_Te1.5 | +0.2248 | 0.2248 | 0.15% | 1.1% | 0.36% | 是 |

超能级聚合丢失的显式碰撞交换通量（以显式稳态布居和源态统计权重估计）：

| 工况 | 内部过程丢失通量份额 | 内部过程数 | 方向冲突丢失份额 | 方向冲突过程数 | 总丢失份额 |
|---|---|---|---|---|---|
| fixed_Te1.5_ne1e+16 | 0.000% | 12740 | 0.001% | 23094 | 0.001% |
| fixed_Te1.5_ne1e+17 | 0.001% | 12740 | 0.002% | 23094 | 0.003% |
| fixed_Te1.5_ne1e+18 | 0.002% | 12740 | 0.005% | 23094 | 0.007% |
| quasineutral_Te1.5 | 0.002% | 12740 | 0.005% | 23094 | 0.007% |

小样本高精度 FAC 对照（261 级完整 n=11–20 s/p/d 结构 vs M6 分块结构）：

| 样本 | 组态对 | 高精度覆盖 | 匹配 M6 | Te1.5 比值 min | 中位 | max | 全网格最大|相对差| | 近简并对数 / 最大|相对差| |
|---|---|---|---|---|---|---|---|---|
| 0 | 3p515d1→3p516p1 | 120/120 | 120 | 0.034 | 1.323 | 20.141 | 2.53e+02 | 64 / 8.15e+00 |
| 1 | 3p515p1→3p516s1 | 40/40 | 40 | 0.009 | 1.050 | 96.909 | 1.18e+02 | 20 / 2.38e+00 |

- 高精度对照解释：在完整 ground+n=11–20 s/p/d 261 级结构下，M6 spd4 分块结构的 15d→16p / 15p→16s 通道相对出现显著差异（全网格最大|相对差| 252.94 / 117.54，最大差异对能隙约 0.176 eV / 0.179 eV，属于普通 Rydberg 对而非 <0.01 eV 近简并子集；近简并配对最大差异 8.15 / 2.38；全样本中位比值 1.32 / 1.05）。该对照核验并披露了结构尺寸/混合敏感性，而不是宣称其已收敛；且它比较的是 M6 跨带分块结构，并未直接验证 M7 新增 focused 段内/跨 n 结构的速率，M7 focused 速率仍需后续完整结构复核。M7 保留所有实际计算通道并报告该不确定性。
- Ar II 激发态电离覆盖：45 个 Ar II 态（T 态 34、AKD87 标签 11）均有电离过程（135 条），但专用截面仅覆盖 10 个态（ArII:T01, ArII:T02, ArII:T04, ArII:T05, ArII:T06, ArII:T07, ArII:T13, ArII:T14, ArII:T15, ArII:T16），其余 35 个态仅依赖场景网络/跨电荷拟合来源；这是 M8 的第一优先数据缺口。
- Ar II→Ar I 复合与尾部：RR 1011 条、TBR 1005 条、DR 2 条；所有复合母态仅为 ArII:T01, ArII:T02，其余 43 个激发态母态缺失；模型显式 n 上限 20，无 n>20 尾部显式态/闭合数据，DR 仅 2 条局部拟合行且终态仅 ArI:T01 基态，缺少态分辨终态分布约束。
- 本地可用数据清单（仅准备/盘点，未新增速率）：8/8 个 OPEN-ADAS 文件在本地；ADF07 szd97 为 Ar II 基态电离 3 反应，ADF11 scd89/acd89 为有效系数（不得分解为态分辨速率或与基元过程重复计数），ADF04 ssh42 ar1/ar2 仍待科学映射复核，Arnold 2017 DR 仅基态终态局部拟合。

## 6. M7-05 统一 M7 模型 12 工况回归与边际影响

| 段/对照 | 通过数/12 | 通过工况 |
|---|---|---|
| fair_A_explicit_M7C10_to_M7E15 | 4 | fixed_Te1_ne1e+18, fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te2 |
| fair_B_explicit_M7E15_to_M7E20 | 4 | fixed_Te1_ne1e+18, fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te2 |
| fair_B_reduced_M7R15_to_M7R20 | 3 | fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te2 |
| M6_to_M7_explicit_M6E15_to_M7E15 | 8 | fixed_Te1_ne1e+17, fixed_Te1_ne1e+18, fixed_Te1.5_ne1e+17, fixed_Te1.5_ne1e+18, fixed_Te2_ne1e+17, fixed_Te2_ne1e+18, quasineutral_Te1.5, quasineutral_Te2 |
| M6_to_M7_explicit_M6E20_to_M7E20 | 3 | fixed_Te1_ne1e+18, fixed_Te2_ne1e+18, quasineutral_Te2 |
| M6_to_M7_reduced_M6R15_to_M7R15 | 6 | fixed_Te1_ne1e+18, fixed_Te1.5_ne1e+18, fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te1.5, quasineutral_Te2 |
| M6_to_M7_reduced_M6R20_to_M7R20 | 7 | fixed_Te1_ne1e+16, fixed_Te1.5_ne1e+18, fixed_Te2_ne1e+16, fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te1.5, quasineutral_Te2 |

关键工况（Te1.5 ne1e17 / ne1e18 / 准中性）对照：

| 对照 | 工况 | ArI Δ(pp) | 最大|分数差|(pp) | 可见谱线|Δ| | 主非弱线|Δ| | 净高态率|Δ| | 净通量绝对误差/总交换 | 判据 |
|---|---|---|---|---|---|---|---|---|
| M6_to_M7_explicit_M6E20_to_M7E20 | fixed_Te1.5_ne1e+17 | +7.137 | 7.137 | 10.54% | 16.3% | 67.64% | 9.893% | 否 |
| M6_to_M7_explicit_M6E20_to_M7E20 | fixed_Te1.5_ne1e+18 | +1.882 | 1.882 | 3.04% | 13.5% | 2.61% | 0.707% | 否 |
| M6_to_M7_explicit_M6E20_to_M7E20 | quasineutral_Te1.5 | +2.490 | 2.490 | 0.63% | 13.7% | 3.67% | 1.537% | 否 |
| M6_to_M7_reduced_M6R20_to_M7R20 | fixed_Te1.5_ne1e+17 | +1.085 | 1.085 | 0.95% | 2.2% | 45.72% | 1.588% | 否 |
| M6_to_M7_reduced_M6R20_to_M7R20 | fixed_Te1.5_ne1e+18 | +0.479 | 0.479 | 1.20% | 3.1% | 0.69% | 0.181% | 是 |
| M6_to_M7_reduced_M6R20_to_M7R20 | quasineutral_Te1.5 | +0.680 | 0.680 | 0.59% | 3.3% | 1.06% | 0.415% | 是 |
| fair_A_explicit_M7C10_to_M7E15 | fixed_Te1.5_ne1e+17 | -10.541 | 10.541 | 9.24% | 24.0% | 368.65% | 12.944% | 否 |
| fair_A_explicit_M7C10_to_M7E15 | fixed_Te1.5_ne1e+18 | -2.311 | 2.311 | 1.72% | 16.3% | 3.23% | 0.978% | 否 |
| fair_A_explicit_M7C10_to_M7E15 | quasineutral_Te1.5 | -3.233 | 3.233 | 1.44% | 16.9% | 4.89% | 2.093% | 否 |
| fair_B_explicit_M7E15_to_M7E20 | fixed_Te1.5_ne1e+17 | +5.295 | 5.295 | 10.95% | 11.7% | 61.58% | 7.339% | 否 |
| fair_B_explicit_M7E15_to_M7E20 | fixed_Te1.5_ne1e+18 | +2.683 | 2.683 | 6.03% | 20.1% | 3.65% | 1.008% | 否 |
| fair_B_explicit_M7E15_to_M7E20 | quasineutral_Te1.5 | +3.324 | 3.324 | 2.56% | 19.0% | 4.80% | 2.066% | 否 |

M7 通道批次边际影响（显式，相对 M6E20；关键工况 Te1.5 ne1e17）：

| 累加阶段 | 相对 M6E20 ArI Δ(pp) | 相对 M6E20 最大|分数差|(pp) | 本批增量最大|分数差|(pp) | 本批增量 ArI Δ(pp) | 相对 M6E20 可见谱线|Δ| | 净通量绝对误差/总交换 |
|---|---|---|---|---|---|---|
| base_M6E20 | +0.0000 | 0.0000 | - | +0.0000 | 0.000% | n/a |
| plus_old38_repair | +0.0069 | 0.0069 | 0.0069 | +0.0069 | 0.007% | n/a |
| plus_low_gap | +0.0069 | 0.0069 | 0.0001 | +0.0001 | 0.018% | n/a |
| plus_spd_internal | +6.9921 | 6.9921 | 6.9852 | +6.9852 | 10.264% | n/a |
| plus_fgspd | +7.1441 | 7.1441 | 0.1521 | +0.1521 | 10.545% | n/a |
| plus_fg_same | +7.1373 | 7.1373 | 0.0068 | -0.0068 | 10.543% | n/a |
| plus_all_M7E20 | +7.1373 | 7.1373 | 0.0000 | +0.0000 | 10.543% | n/a |

近简并敏感性（剔除 M7 新增 gap<0.01 eV 的 8,584 条过程，相对 M6E20）：

| 工况 | 完整 M7 ArI Δ(pp) | 剔除近简并 ArI Δ(pp) | 完整主非弱线|Δ| | 剔除近简并主非弱线|Δ| | 完整判据 | 剔除近简并判据 |
|---|---|---|---|---|---|---|
| fixed_Te1.5_ne1e+17 | +7.137 | +3.633 | 16.34% | 9.29% | 否 | 否 |
| fixed_Te1.5_ne1e+18 | +1.882 | +0.835 | 13.50% | 5.80% | 否 | 是 |
| quasineutral_Te1.5 | +2.490 | +1.088 | 13.65% | 5.87% | 否 | 是 |

- 剔除近简并后 Te1.5 ne1e17 的主非弱线|Δ| 为 9.29%（≤10%，该项通过），但 ArI 变化 +3.633 pp（>2 pp）与净高态率|Δ| 32.14%（>10%）仍导致判据未过；ne1e18 与准中性在剔除近简并后全部判据通过。

- 净通量相消诊断（相对净高态率误差 >10% 且净通量绝对误差/总交换 <1% 标为相消放大）：quasineutral_Te1（显式 M6→M7）；无（约化 M6→M7）。

## 7. 验收判断、限制与资产

- 固定 n≤20 主要碰撞网络本轮完成：M7E20 包含 M7-01 修复与 M7-02 新增通道；公平 A/B 分段与 M6→M7 对照显示 Te1.5 ne1e17 仍是主要阻塞工况（见上表）；2pp/10% 预算未调整，仍保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。
- 约化验收结论：显式 M7E20 作为主证据；R20 在低密度仍存在结构近似偏差且聚合丢失部分交换通量，未为降低能级数强行替换显式模型。
- 未闭合边界：Ar II 激发态电离专用数据缺口、RR/DR 尾部 n>20、DR 终态分布约束、高精度完整结构（含低态与高角动量组态）速率对照、低态剩余 15 对（14 对 4s(J=0)→FG 无正速率块 + 1 对 4s–4p 零速率）、统计权重约化的低密度处理与实验验证；M6E20（冻结）仍保留原 38 个继承反转块作为已知问题单列，M7 只在新 M7 模型修复。
- 全部结果为理论计算研究候选，不构成实验验证；不新增架构改造、不接实验仪器、不写 Paper。

- 资产清单：221 项、1,737,782,839 字节，隔离恢复 SHA-256 全部一致（PASS_RESEARCH_CANDIDATE）；含 M7 统一模型 5 个、M7-01 对照模型 3 个、FAC 源结构 lev/basis/cer 与摘要/脚本（类别计数 {'cr_dataset_control': 3, 'cr_dataset_unified': 5, 'fac_input_script': 18, 'fac_m7_fg_same': 36, 'fac_m7_fgspd': 48, 'fac_m7_highprec': 6, 'fac_m7_low': 6, 'fac_m7_spd_internal_cross': 60, 'fac_m7_spd_internal_within': 30, 'tracked_summary': 9}）。
- 证据摘要：`docs/CRV13_M7_MODEL_CONTROL_SUMMARY.json`、`docs/CRV13_M7_LINE_BLOCKING_SUMMARY.json`、`docs/CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json`、`docs/CRV13_M7_HIGHPREC_CHECK_SUMMARY.json`、`docs/CRV13_M7_EXACT_REDUCTION_SUMMARY.json`、`docs/CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json`、`docs/CRV13_M7_AR2_TAIL_PREPARATION_SUMMARY.json`、`docs/CRV13_M7_REGRESSION_SUMMARY.json`、`docs/CRV13_M7_NEAR_DEGENERATE_SENSITIVITY_SUMMARY.json`、`docs/CRV13_M7_ASSET_MANIFEST.json`。
