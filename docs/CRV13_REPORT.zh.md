# CR v1.3 高激发态定向收敛与 R1.1 架构收口报告

日期：2026-12-25｜分支：`codex/akd93-104-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）

## 1. 结论摘要

- R1.1 架构收口：`PASS_RESEARCH_CANDIDATE`；状态角色、可迁移数据清单、隔离目录恢复、SI/CGS 单位等价、完整矩阵残差/守恒与 306 态 12 工况冻结检查均通过。
- CR v1.3 定向计算：以 306 态 CR v1.2 为基线，完成 n=11–20 s/p/d 显式 FAC 模型（560 态）与同数据约化模型、四类单因素通道替换模型；CR v1.2 严格域 6/12，显式序列严格域 0/12，基线两阻塞工况显式序列通过 0/2。
- 候选决策：**`KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`**；显式/约化序列未优于 v1.2 冻结基线，原预算不降，CR v1.2 保持默认参考模型。
- 所有 FAC 结果为理论计算研究候选，不构成实验验证；归并/通道替换差异是结构敏感性，不是置信区间。

## 2. FAC 数据来源与计算配置

- FAC 版本 1.1.5，环境：WSL2 $HOME/akd-fac pfac Python 3.12；输入目录 `outputs/akd01-akd07/runs/crv13_spd_fac`；能量校正 1.0885374 eV（对齐 NIST Ar I 电离阈 15.7596119 eV）。
- 能量网格：RR 1e-4–200 eV；CE/CI 温度点 [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5] eV；RR 温度点 [1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5] eV；求解器温度网格 1.0–4.5 eV（步长 0.25 eV）。CE 低态组：['g', 's', 'p', 's5', 'd4']（mode=parallel_chunk_dominant_lower_groups）。
- 输入哈希：fast lev `c1ee1e0856a9c30c…`，TR `d0b9b1f4f0546c8c…`，CI `60948c7c807b845f…`，CE 合并 `2206b7d0db326d86…`，RR lev `0fed5210dab21a30…`，RR `c20dc21dd2f711dc…`。
- 映射可靠性：Deterministic FAC config + 2J + energy-rank mapping; base explicit states matched FAC counts exactly; no nearest-energy remapping; 20d included explicitly and in dedicated CRV13 SPD RR run; theoretical FAC candidate only, not experimental validation. 组态/跃迁/过程统计：E15 433 态、E20 560 态、R15/R20 与各单因素模型 306 态。

## 3. CR v1.2 基线与显式/约化模型 12 工况逐项对照

| 工况 | v1.2 冻结收敛 | v1.2 失败判据 | 显式序列收敛 | 显式序列失败判据 | B306→E20 ArI Δ(pp) | B306→E20 可见谱线相对变化 | B306→E20 净高态率相对变化 |
|---|---|---|---|---|---|---|---|
| fixed_Te1_ne1e+16 | 是 | - | 否 | explicit_or_reduced_C10_to_E15:net_high_effective_rate_change_le_10pct, explicit_cutoff_E15_to_E20:net_high_effective_rate_change_le_10pct | -0.121 | +4.89% | +73.97% |
| fixed_Te1_ne1e+17 | 否 | superlevel_cutoff_A15_to_B306:net_high_effective_rate_change_le_10pct | 否 | explicit_or_reduced_C10_to_E15:net_high_effective_rate_change_le_10pct, explicit_cutoff_E15_to_E20:net_high_effective_rate_change_le_10pct | -0.349 | +3.28% | +190.93% |
| fixed_Te1_ne1e+18 | 是 | - | 否 | explicit_or_reduced_C10_to_E15:net_high_effective_rate_change_le_10pct | -0.221 | +2.42% | +5.09% |
| fixed_Te1.5_ne1e+16 | 是 | - | 否 | explicit_or_reduced_C10_to_E15:charge_fraction_max_change_pp_le_2, explicit_or_reduced_C10_to_E15:net_high_effective_rate_change_le_10pct | -8.127 | +3.98% | +59.25% |
| fixed_Te1.5_ne1e+17 | 否 | superlevel_cutoff_A15_to_B306:net_high_effective_rate_change_le_10pct | 否 | explicit_or_reduced_C10_to_E15:charge_fraction_max_change_pp_le_2, explicit_or_reduced_C10_to_E15:visible_NIR_radiance_relative_change_le_10pct, explicit_or_reduced_C10_to_E15:main_nonweak_line_change_le_10pct, explicit_or_reduced_C10_to_E15:net_high_effective_rate_change_le_10pct, explicit_cutoff_E15_to_E20:net_high_effective_rate_change_le_10pct | -15.708 | +14.61% | +152.14% |
| fixed_Te1.5_ne1e+18 | 否 | superlevel_cutoff_C10_to_A15:charge_fraction_max_change_pp_le_2, superlevel_cutoff_A15_to_B306:charge_fraction_max_change_pp_le_2 | 否 | explicit_or_reduced_C10_to_E15:charge_fraction_max_change_pp_le_2, explicit_or_reduced_C10_to_E15:main_nonweak_line_change_le_10pct, explicit_or_reduced_C10_to_E15:net_high_effective_rate_change_le_10pct | -2.433 | +1.08% | +5.75% |
| fixed_Te2_ne1e+16 | 是 | - | 否 | explicit_or_reduced_C10_to_E15:main_nonweak_line_change_le_10pct, explicit_or_reduced_C10_to_E15:net_high_effective_rate_change_le_10pct | -1.647 | +1.95% | +40.29% |
| fixed_Te2_ne1e+17 | 是 | - | 否 | explicit_or_reduced_C10_to_E15:charge_fraction_max_change_pp_le_2, explicit_or_reduced_C10_to_E15:main_nonweak_line_change_le_10pct, explicit_or_reduced_C10_to_E15:net_high_effective_rate_change_le_10pct, explicit_cutoff_E15_to_E20:net_high_effective_rate_change_le_10pct | -2.543 | +3.12% | +103.75% |
| fixed_Te2_ne1e+18 | 否 | superlevel_cutoff_C10_to_A15:net_high_effective_rate_change_le_10pct, superlevel_cutoff_A15_to_B306:net_high_effective_rate_change_le_10pct | 否 | explicit_or_reduced_C10_to_E15:net_high_effective_rate_change_le_10pct | -0.247 | +0.03% | +9.13% |
| quasineutral_Te1 | 是 | - | 否 | explicit_or_reduced_C10_to_E15:visible_NIR_radiance_relative_change_le_10pct, explicit_or_reduced_C10_to_E15:main_nonweak_line_change_le_10pct, explicit_or_reduced_C10_to_E15:net_high_effective_rate_change_le_10pct | -0.036 | +27.87% | +31.03% |
| quasineutral_Te1.5 | 否 | superlevel_cutoff_C10_to_A15:charge_fraction_max_change_pp_le_2, superlevel_cutoff_C10_to_A15:main_nonweak_line_change_le_10pct, superlevel_cutoff_C10_to_A15:net_high_effective_rate_change_le_10pct, superlevel_cutoff_A15_to_B306:charge_fraction_max_change_pp_le_2, superlevel_cutoff_A15_to_B306:main_nonweak_line_change_le_10pct, superlevel_cutoff_A15_to_B306:net_high_effective_rate_change_le_10pct | 否 | explicit_or_reduced_C10_to_E15:charge_fraction_max_change_pp_le_2, explicit_or_reduced_C10_to_E15:main_nonweak_line_change_le_10pct, explicit_or_reduced_C10_to_E15:net_high_effective_rate_change_le_10pct | -6.608 | +4.43% | +23.51% |
| quasineutral_Te2 | 否 | superlevel_cutoff_C10_to_A15:net_high_effective_rate_change_le_10pct, superlevel_cutoff_A15_to_B306:net_high_effective_rate_change_le_10pct | 否 | explicit_or_reduced_C10_to_E15:net_high_effective_rate_change_le_10pct | -0.241 | +0.34% | +8.84% |

注：显式序列指 C_n10→E15(显式 n=11–15 + 剩余约化 n=16–20)→E20(显式 n=11–20)，原 2pp/10% 预算未修改；受限诊断同时给出净通量绝对误差/总交换通量归一化误差。

## 4. 高激发态收敛曲线与过程贡献

| 工况 | 模型 | ArI | ArII | ArIII | 标记存活率 | 净高态有效复合率 (m3/s) | 可见谱线 (W/m2/sr) |
|---|---|---|---|---|---|---|---|
| fixed_Te1.5_ne1e+18 | crv12_306state_C_n10 | 0.32246 | 0.67732 | 0.00022 | 0.8599 | -1.773e-19 | 0.01019 |
| fixed_Te1.5_ne1e+18 | E15_explicit_n11_15 | 0.23475 | 0.76500 | 0.00025 | 0.8157 | -2.215e-19 | 0.009399 |
| fixed_Te1.5_ne1e+18 | E20_explicit_n11_20 | 0.25005 | 0.74970 | 0.00025 | 0.824 | -2.145e-19 | 0.00965 |
| quasineutral_Te1.5 | crv12_306state_C_n10 | 0.42422 | 0.57561 | 0.00017 | 0.8989 | -1.093e-19 | 0.006341 |
| quasineutral_Te1.5 | E15_explicit_n11_15 | 0.27415 | 0.72563 | 0.00022 | 0.8418 | -2.03e-19 | 0.006953 |
| quasineutral_Te1.5 | E20_explicit_n11_20 | 0.28710 | 0.71268 | 0.00022 | 0.8494 | -1.964e-19 | 0.006983 |
| fixed_Te2_ne1e+17 | crv12_306state_C_n10 | 0.07730 | 0.89688 | 0.02582 | 0.9685 | 1.544e-19 | 0.007474 |
| fixed_Te2_ne1e+17 | E15_explicit_n11_15 | 0.05176 | 0.92171 | 0.02653 | 0.9407 | 6.402e-21 | 0.007245 |
| fixed_Te2_ne1e+17 | E20_explicit_n11_20 | 0.04968 | 0.92373 | 0.02659 | 0.9415 | -5.298e-21 | 0.007234 |

单因素通道替换（Te=1.5 eV 固定 ne=1e18 与准中性 Te=1.5，相对 B306 基线）：

- 12 工况求解代价（s）：{"B306_baseline": 31.78076319998945, "E15_explicit_n11_15": 63.78423409999232, "E20_explicit_n11_20": 106.73761859998922, "R15_reduced_n11_15": 32.78372149998904, "R20_reduced_n11_20": 32.171476599993184, "F_RR": 32.82507859999896, "F_radiative_cascade": 31.74706300001708, "F_ion_TBR": 31.831180600012885, "F_collisional": 31.880712999991374, "crv12_306state_C_n10": 30.82622280000942, "crv12_306state_A_n15": 32.12800260001677}

| 模型 | 工况 | ArI Δ(pp) | 可见谱线相对变化 | 净高态率相对变化 | 净通量绝对误差 | 误差/总交换通量 |
|---|---|---|---|---|---|---|
| F_RR | fixed_Te1.5_ne1e+18 | +0.047 | +0.06% | +0.11% | 2.629e+14 | +0.03% |
| F_RR | quasineutral_Te1.5 | +0.088 | +0.04% | +0.34% | 4.08e+14 | +0.09% |
| F_radiative_cascade | fixed_Te1.5_ne1e+18 | +4.343 | +6.76% | +11.29% | 2.442e+16 | +2.85% |
| F_radiative_cascade | quasineutral_Te1.5 | +6.341 | +2.49% | +27.57% | 2.733e+16 | +7.74% |
| F_ion_TBR | fixed_Te1.5_ne1e+18 | -6.222 | +8.37% | +14.00% | 3.499e+16 | +2.54% |
| F_ion_TBR | quasineutral_Te1.5 | -10.038 | +1.83% | +34.08% | 5.252e+16 | +6.17% |
| F_collisional | fixed_Te1.5_ne1e+18 | -2.123 | +0.36% | +5.04% | 1.194e+16 | +1.24% |
| F_collisional | quasineutral_Te1.5 | -5.129 | +4.67% | +18.64% | 2.542e+16 | +4.52% |

显式与同数据约化交叉验证（E vs R，关键工况）：

| 工况 | E15 vs R15 最大分数差 (pp) | E20 vs R20 最大分数差 (pp) | E20 vs R20 可见谱线相对变化 | E20 vs R20 净高态率相对变化 |
|---|---|---|---|---|
| fixed_Te1.5_ne1e+18 | 0.372 | 1.325 | +1.88% | +3.01% |
| quasineutral_Te1.5 | 0.674 | 1.524 | +0.05% | +4.24% |
| fixed_Te2_ne1e+17 | 0.004 | 0.326 | +0.64% | +140.57% |

低态布居与关键线比（B306 基线 / E20 显式 / R20 同数据约化）：

| 工况 | 状态 | 基态 T01 | 亚稳 T02+T04 | 共振 T03+T05 | ArII 480/434 | ArI 811/750 |
|---|---|---|---|---|---|---|
| fixed_Te1.5_ne1e+18 | B306 | 2.74379e-01 | 1.28651e-06 | 2.08003e-08 | 0.7076 | 10.76 |
| fixed_Te1.5_ne1e+18 | E20 | 2.50048e-01 | 1.23801e-06 | 1.98838e-08 | 0.7076 | 11.01 |
| fixed_Te1.5_ne1e+18 | R20 | 2.63300e-01 | 1.30840e-06 | 2.09270e-08 | 0.7076 | 11.07 |
| quasineutral_Te1.5 | B306 | 3.53171e-01 | 1.66837e-06 | 1.75834e-08 | 0.7118 | 10.89 |
| quasineutral_Te1.5 | E20 | 2.87095e-01 | 1.42717e-06 | 1.64594e-08 | 0.7109 | 11.08 |
| quasineutral_Te1.5 | R20 | 3.02331e-01 | 1.51226e-06 | 1.69888e-08 | 0.7112 | 11.21 |
| fixed_Te2_ne1e+17 | B306 | 7.51056e-02 | 3.47554e-06 | 4.93986e-09 | 0.6867 | 10.83 |
| fixed_Te2_ne1e+17 | E20 | 4.96791e-02 | 2.42588e-06 | 3.43992e-09 | 0.6867 | 10.73 |
| fixed_Te2_ne1e+17 | R20 | 5.29373e-02 | 2.63058e-06 | 3.68488e-09 | 0.6867 | 11.19 |

## 5. 结构敏感性（非置信区间）

- 说明：Structural sensitivities only; not confidence intervals and not experimental uncertainty.
- n 截断敏感性（超能级基线 C10→A15→B306，ArI 分数相对跨度）：{"fixed_Te1.5_ne1e+18": {"min": 0.27438102948778503, "max": 0.3224573771478673, "max_over_min": 1.1752174621905578, "relative_span": 0.17521746219055775}, "quasineutral_Te1.5": {"min": 0.35317350690184723, "max": 0.4242196421248626, "max_over_min": 1.2011649623615743, "relative_span": 0.2011649623615744}, "fixed_Te2_ne1e+17": {"min": 0.07510916118638189, "max": 0.07730379848410995, "max_over_min": 1.0292193024534266, "relative_span": 0.029219302453426618}}
- n 截断敏感性（显式序列 C10→E15→E20，ArI 分数相对跨度）：{"fixed_Te1.5_ne1e+18": {"min": 0.23474553014098776, "max": 0.3224573771478673, "max_over_min": 1.3736465054486873, "relative_span": 0.37364650544868727}, "quasineutral_Te1.5": {"min": 0.27414784585848434, "max": 0.4242196421248626, "max_over_min": 1.5474119112496896, "relative_span": 0.5474119112496897}, "fixed_Te2_ne1e+17": {"min": 0.04968162475302827, "max": 0.07730379848410995, "max_over_min": 1.5559837036005553, "relative_span": 0.5559837036005553}}
- 约化/显式归并模型敏感性：{"fixed_Te1.5_ne1e+18": {"E15_vs_R15_max_fraction_diff_pp": 0.3721695518318746, "E20_vs_R20_max_fraction_diff_pp": 1.3252475308819178}, "quasineutral_Te1.5": {"E15_vs_R15_max_fraction_diff_pp": 0.6744812226583408, "E20_vs_R20_max_fraction_diff_pp": 1.5236892314389072}, "fixed_Te2_ne1e+17": {"E15_vs_R15_max_fraction_diff_pp": 0.004375735716140305, "E20_vs_R20_max_fraction_diff_pp": 0.32584366163386363}}
- 关键速率通道结构敏感性（单因素替换）：{"F_RR": {"fixed_Te1.5_ne1e+18": {"max_fraction_diff_pp": 0.04674897108932763, "visible_rel": 0.0005717640087155096, "net_high_rate_rel": 0.0011430557474944281}, "quasineutral_Te1.5": {"max_fraction_diff_pp": 0.08751874929784909, "visible_rel": 0.0003740749414848785, "net_high_rate_rel": 0.003436901361982981}, "fixed_Te2_ne1e+17": {"max_fraction_diff_pp": 0.02914451242336108, "visible_rel": 0.00044036653804437444, "net_high_rate_rel": 0.012222514128159022}}, "F_radiative_cascade": {"fixed_Te1.5_ne1e+18": {"max_fraction_diff_pp": 4.342920154856644, "visible_rel": 0.06759977882426531, "net_high_rate_rel": 0.11287695658583245}, "quasineutral_Te1.5": {"max_fraction_diff_pp": 6.341122278469741, "visible_rel": 0.02494877691798976, "net_high_rate_rel": 0.2757111511271068}, "fixed_Te2_ne1e+17": {"max_fraction_diff_pp": 0.29850001790212993, "visible_rel": 0.003737750733588499, "net_high_rate_rel": 0.1255498483032338}}, "F_ion_TBR": {"fixed_Te1.5_ne1e+18": {"max_fraction_diff_pp": 6.221881699387008, "visible_rel": 0.08370885084573197, "net_high_rate_rel": 0.14002805857992692}, "quasineutral_Te1.5": {"max_fraction_diff_pp": 10.038418501169499, "visible_rel": 0.018338411857981875, "net_high_rate_rel": 0.34079707276698123}, "fixed_Te2_ne1e+17": {"max_fraction_diff_pp": 1.1615182418553611, "visible_rel": 0.018444762860816002, "net_high_rate_rel": 0.4809238457877232}}, "F_collisional": {"fixed_Te1.5_ne1e+18": {"max_fraction_diff_pp": 2.123080487984458, "visible_rel": 0.003629841208277597, "net_high_rate_rel": 0.05039272529191531}, "quasineutral_Te1.5": {"max_fraction_diff_pp": 5.129157288997716, "visible_rel": 0.046706280825927406, "net_high_rate_rel": 0.18635868195044095}, "fixed_Te2_ne1e+17": {"max_fraction_diff_pp": 1.4300728600037589, "visible_rel": 0.011924038602626768, "net_high_rate_rel": 0.5903721756322267}}}
- 数据来源/FAC 更新敏感性（B306→E20）：{"fixed_Te1.5_ne1e+18": {"max_fraction_diff_pp": 2.4331547693172304, "visible_rel": 0.01076203981843632, "main_line_rel": 0.08416210809699595}, "quasineutral_Te1.5": {"max_fraction_diff_pp": 6.607709144815593, "visible_rel": 0.04429310326418563, "main_line_rel": 0.2454310076304047}, "fixed_Te2_ne1e+17": {"max_fraction_diff_pp": 2.5427536433353617, "visible_rel": 0.031216905075590898, "main_line_rel": 0.3366038991112032}}

## 6. 四个必答问题

1. **本轮是否真正关闭了架构层面的遗留问题？** R1.1 已关闭显式角色、可迁移清单/隔离恢复、统一单位/超域规则、完整矩阵残差/守恒、缺失指标显式标记与旧版入口兼容；剩余限制是受限/本地派生资产只能显式本地复制恢复，不能自动下载。
2. **Ar I / Ar II CR 模型还有哪些物理过程未收敛？** 现有受限工况（v1.2: fixed_Te1_ne1e+17, fixed_Te1.5_ne1e+17, fixed_Te1.5_ne1e+18, fixed_Te2_ne1e+18, quasineutral_Te1.5, quasineutral_Te2；显式序列: fixed_Te1_ne1e+16, fixed_Te1_ne1e+17, fixed_Te1_ne1e+18, fixed_Te1.5_ne1e+16, fixed_Te1.5_ne1e+17, fixed_Te1.5_ne1e+18, fixed_Te2_ne1e+16, fixed_Te2_ne1e+17, fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te1.5, quasineutral_Te2）仍指向高 n s/p/d 尾部截断、复合级联与再电离/三体复合竞争及近抵消导致的净高态率相对放大；n>20 尾部、f_g n≥10 的 RR/CE、低能 Ar+ 精细结构 DR 终态分支、缺失 A 仍未闭合。
3. **哪些工况已收敛，哪些尚未收敛，为什么？** v1.2 严格域 6/12；显式序列严格域 0/12；具体逐项见表 3，失败判据均显式列于表中；是否优于基线由未修改的原预算决定，不通过降门槛提高通过率。
4. **下一轮最少还需要解决什么？** 针对仍有真实电荷/谱线阻塞的高密度与准中性工况，优先补齐影响布居/通量最大的 n≥11–20 通道（RR、CE、CI/TBR、级联），并在不改变冻结预算下完成另一独立方法/来源对照；若显式序列仍不优，保留 v1.2 参考模型并继续定位到具体 n/l/过程。

## 7. 来源、限制与未解决问题

- FAC fast/CE/RR 均为理论计算研究候选，不构成实验验证；DR 精细结构终态分支未分辨，保留 Arnold 总率约束。
- 本轮 CE 低态组为 ['g', 's', 'p', 's5', 'd4']（parallel_chunk_dominant_lower_groups），仅覆盖主导低态；计划中完整 11 组低态 CE 超出后台 2 小时预算，是明确的开放边界，因此 0/12 显式序列结论是在该 CE 子集条件下的结论。
- 一个 19p J=0 上能级在 83 能级分块结构与 507 能级 fast 结构间未匹配，31 个 CE 块被显式跳过；20d 已显式纳入并在专用 CRV13 SPD RR 中覆盖。
- n>20 尾部、f_g n≥10 的 RR/CE、低能 Ar+ 精细结构 DR 终态分支、缺失 A 与实验 E4–E6 验证仍未闭合；归并/通道差异是结构敏感性，不是置信区间。
- 工件：`docs/CRV13_SPD_ASSEMBLY_SUMMARY.json`、`docs/CRV13_CONVERGENCE_SUMMARY.json`、`outputs/akd01-akd07/runs/crv13_spd_fac/`、`outputs/akd01-akd07/runs/crv13_spd_chunks/`（本地 FAC 输入/输出，未上传）。
