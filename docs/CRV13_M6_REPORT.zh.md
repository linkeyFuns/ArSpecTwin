# ArSpecTwin CR v1.3 M6 高态碰撞数据闭合与统一模型回归报告

日期：2026-12-26｜分支：`codex/crv13-m6-collision-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）

## 1. 结论摘要

- M6-01 重筛与截断公共数据核对：M5E20 的 505 个显式 Ar I 态两两能量有序对 127,260 对中，现有激发配对 45789 对、缺失 **81,471** 对（闭合）；冻结截断公共数据一致（M5E15 的 70,015 条过程全部在 M5E20 中且数值一致，C10_hh 的 24,768 条高态间过程与 M5E20 数值逐条一致）。
- M6-02/03 新增 FAC 碰撞速率：完成并装配 38889 对（77778 条激发/退激发过程）：s/p/d 跨段 n=11–15↔n=16–20 全部 16,900 对；HI_FG 跨组态内部全部 9,504 对（10,296 个 HI_FG 内部对中的 9,504 个跨组态对；同组态 792 对未算）；高优先 FG 组态（f6/g5/g6/h6）↔全部 s/p/d 12,480 对；低态 4s↔4p 缺失允许对 39 个（过滤已有基线后新增 5 对，剩余低态缺失 46 对以同组态/E1 禁戒为主）。新模型 M6E20 174833 过程、M6E15 101513、M6R20 20049、M6R15 19119。
- M6-04 ArII/ArIII 详细平衡偏离核验与修复：498 对全部来自 openadas-adf04-ssh42，ArII 488 对 + ArIII 10 对；最大节点相对偏离 8.424；实际通量高度集中，Te1.5 ne1e18 下首对 `ArII:T01->ArII:T02` 占全部偏离对通量份额 99.97%（前 5 对 99.98%）。已将 498 对的退激发表按激发表在网格上按详细平衡重建，生成 M6A 修复模型（节点一致配对 +498、聚合排除保持 606），并在关键工况量化修复影响。
- M6-05 统一模型与 12 工况回归（原 2pp/10% 预算不变）：M5→M6 显式在 Te1.5 ne1e17 的 ArI 变化 -0.287 pp、Te1.5 ne1e18 -0.915 pp、准中性 -1.199 pp；公平 A 段（C10_hh→M6E15）显式 1/12、约化 0/12，B 段显式 9/12、约化 1/12，两段联合显式 1/12、约化 0/12。
- 关键验收：新增通量最大批次（s/p/d 跨段）与后续批次的分组边际影响已量化（见第 5 节）；固定 Te1.5 ne1e17 仍是主要阻塞工况；净通量相消放大的相对误差与绝对通量误差在回归摘要中分别标注；未调整阈值，保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。全部为理论计算研究候选，不构成实验验证。

## 2. M6-01 缺失配对重筛与截断公共数据

| 下态类 | 上态类 | 缺失配对数 |
|---|---|---|
| HI_FG | HI_SPD_16_20 | 17512 |
| HI_FG | HI_SPD_11_15 | 16896 |
| HI_SPD_11_15 | HI_SPD_16_20 | 12823 |
| HI_FG | HI_FG | 10296 |
| HI_SPD_11_15 | HI_SPD_11_15 | 8385 |
| HI_SPD_16_20 | HI_SPD_16_20 | 8385 |
| HI_SPD_16_20 | HI_SPD_11_15 | 4077 |
| HI_SPD_11_15 | HI_FG | 1824 |
| HI_SPD_16_20 | HI_FG | 1208 |
| LOW | LOW | 51 |
| LOW | HI_FG | 14 |

Te1.5 ne1e17 优先级代理前 8（代理量，仅用于 FAC 优先级排序）：

| 下态类 | 上态类 | 缺失对数 | 代理通量 (m^-3 s^-1) | 代理/既有总损失 |
|---|---|---|---|---|
| HI_FG | HI_SPD_11_15 | 16896 | 3.489e+15 | 0.0136 |
| HI_FG | HI_SPD_16_20 | 17512 | 3.450e+15 | 0.0134 |
| HI_SPD_11_15 | HI_SPD_16_20 | 12823 | 3.251e+15 | 0.0739 |
| HI_FG | HI_FG | 10296 | 2.828e+15 | 0.0110 |
| HI_SPD_11_15 | HI_SPD_11_15 | 8385 | 2.284e+15 | 0.0523 |
| HI_SPD_16_20 | HI_SPD_16_20 | 8385 | 9.258e+14 | 0.0601 |
| HI_SPD_11_15 | HI_FG | 1824 | 5.415e+14 | 0.0174 |
| LOW | LOW | 51 | 5.377e+14 | 0.0004 |

- 截断公共数据：{'m5e15_level_count': 430, 'm5e20_level_count': 560, 'shared_level_count': 430, 'shared_levels_identical': True, 'm5e15_process_count': 70015, 'm5e20_process_count': 97055, 'common_process_count': 70015, 'common_process_values_identical': True, 'm5e15_processes_all_in_m5e20': True, 'c10hh_level_count': 300, 'c10hh_process_count': 42975, 'c10hh_shared_level_count_with_m5e20': 300, 'c10hh_highhigh_process_count': 24768, 'c10hh_vs_m5e20_common_highhigh_process_count': 24768, 'c10hh_vs_m5e20_common_highhigh_identical': True}

## 3. M6-02/M6-03 新增 FAC 碰撞速率与装配

| 源类 | 分块数 | 新过程对数 | 缺/超对 | 残留下一步 |
|---|---|---|---|---|
| s/p/d 跨段 11–15↔16–20 | 5 | 16900 | 0/0 | 0（该类完整） |
| HI_FG 内部（跨组态，fg6 拆 5 个单组态对分块） | 15 | 9504 | 0/0 | 792（同组态） |
| FG(f6/g5/g6/h6)↔全部 s/p/d | 8 | 0 | 0/0 | 24960（其余 8 个 FG 组态） |
| 低态 4s↔4p | 1 | 5 | - | 46（同组态/禁戒） |

| 模型 | 能级数 | 跃迁数 | 过程数 |
|---|---|---|---|
| M6E15_unified_explicit | 430 | 46454 | 101513 |
| M6E20_unified_explicit | 560 | 86260 | 174833 |
| M6R15_unified_reduced | 303 | 21477 | 19119 |
| M6R20_unified_reduced | 306 | 22114 | 20049 |

- 新增通道总计 38889 对（类别：{'spd_cross': 16900, 'fg_internal': 9504, 'fgspd': 12480, 'low': 5}）；映射与独立核验：全部 29 个源结构均通过共享基混合重叠映射核验（无 best-match 失配，19p/20p J=0 用最优混合重叠映射），打印公式最大误差 6.71e-05、模型 vs 打印最大误差 3.5e-15。
- 约化模型方向冲突处理：M6 统一约化 R20 因显式态能级交错在超能级中产生 18 个方向与超能级能量排序冲突的聚合过程，已显式丢弃并记录（R15 为 0）；M6R15 303 态/19119 过程、M6R20 306 态/20049 过程。
- 尚未计算的缺失对约 42582 对（含 HI_SPD 内部 16770、其余 8 个 FG 组态↔s/p/d 24960、FG 同组态 792、LOW→HI_FG 14 等）；所有 FAC 分块结果保存在 `outputs/akd01-akd07/runs/crv13_m6_*`，可断点续算。

## 4. M6-04 ArII/ArIII 详细平衡偏离审计与修复

| 模型 | 偏离对数 | 物种 | 来源 | 最大节点相对偏离 |
|---|---|---|---|---|
| M5E20_hh_explicit | 498 | {'ArII->ArII': 488, 'ArIII->ArIII': 10} | ['openadas-adf04-ssh42|openadas-adf04-ssh42'] | 8.4239 |
| M5E15_hh_explicit | 498 | {'ArII->ArII': 488, 'ArIII->ArIII': 10} | ['openadas-adf04-ssh42|openadas-adf04-ssh42'] | 8.4239 |
| M5R20_hh_reduced | 498 | {'ArII->ArII': 488, 'ArIII->ArIII': 10} | ['openadas-adf04-ssh42|openadas-adf04-ssh42'] | 8.4239 |
| M5R15_hh_reduced | 498 | {'ArII->ArII': 488, 'ArIII->ArIII': 10} | ['openadas-adf04-ssh42|openadas-adf04-ssh42'] | 8.4239 |

Te1.5 ne1e18 通量前 5 的偏离对：

| 低态 | 高态 | 节点相对偏离 | 对通量 (m^-3 s^-1) | 累计通量份额 |
|---|---|---|---|---|
| ArII:T01 | ArII:T02 | 0.0163 | 1.099e+23 | 99.9651% |
| ArIII:T01 | ArIII:T02 | 0.0043 | 5.695e+18 | 99.9703% |
| ArII:T01 | ArII:T03 | 0.2207 | 3.592e+18 | 99.9736% |
| ArIII:T02 | ArIII:T03 | 0.0059 | 1.961e+18 | 99.9753% |
| ArII:T02 | ArII:T03 | 0.2332 | 1.832e+18 | 99.9770% |

M6A 修复（498 对退激发按激发表详细平衡重建）在关键工况的影响：

| 模型 | 工况 | ArI Δ(pp) | 最大|分数差|(pp) | 可见谱线|Δ| | 净高态率|Δ| | 判据 |
|---|---|---|---|---|---|---|
| explicit | fixed_Te1.5_ne1e+17 | -0.0033 | 0.0033 | 0.301% | 0.082% | True |
| explicit | fixed_Te1.5_ne1e+18 | -0.0021 | 0.0022 | 1.784% | 0.038% | True |
| explicit | quasineutral_Te1.5 | -0.0029 | 0.0029 | 1.611% | 0.038% | True |
| reduced | fixed_Te1.5_ne1e+17 | -0.0034 | 0.0034 | 0.294% | 0.083% | True |
| reduced | fixed_Te1.5_ne1e+18 | -0.0023 | 0.0023 | 1.750% | 0.038% | True |
| reduced | quasineutral_Te1.5 | -0.0030 | 0.0030 | 1.574% | 0.038% | True |

- 修复后节点一致配对增加 498（M5E20 46,382→46880），M5R20 仅保留 606 聚合有效过程偏离；最大节点误差 9.7e-15。修复方法为显式一致化重建（保留原 source id，snapshot 加后缀），不伪造新实验数据。

## 5. M6-05 统一模型 12 工况回归与边际影响

| 段/对照 | 通过数/12 | 通过工况 |
|---|---|---|
| fair_A_explicit_C10hh_to_M6E15 | 1 | quasineutral_Te2 |
| fair_A_reduced_C10hh_to_M6R15 | 0 | - |
| fair_B_explicit_M6E15_to_M6E20 | 9 | fixed_Te1_ne1e+17, fixed_Te1_ne1e+18, fixed_Te1.5_ne1e+16, fixed_Te1.5_ne1e+18, fixed_Te2_ne1e+16, fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te1.5, quasineutral_Te2 |
| fair_B_reduced_M6R15_to_M6R20 | 1 | fixed_Te1_ne1e+18 |
| M5_to_M6_explicit_M5E20_to_M6E20 | 5 | fixed_Te1.5_ne1e+18, fixed_Te2_ne1e+16, fixed_Te2_ne1e+18, quasineutral_Te1.5, quasineutral_Te2 |
| M5_to_M6_reduced_M5R20_to_M6R20 | 1 | quasineutral_Te1 |

关键工况（Te1.5 ne1e17 / ne1e18 / 准中性）M5→M6 与公平 A 对照：

| 对照 | 工况 | ArI Δ(pp) | 最大|分数差|(pp) | 可见谱线|Δ| | 净高态率|Δ| | 净通量绝对误差/总交换 | 判据 |
|---|---|---|---|---|---|---|---|
| M5_to_M6_explicit_M5E20_to_M6E20 | fixed_Te1.5_ne1e+17 | -0.287 | 0.287 | 1.99% | 2.33% | 0.309% | 否 |
| M5_to_M6_explicit_M5E20_to_M6E20 | fixed_Te1.5_ne1e+18 | -0.915 | 0.915 | 1.43% | 1.23% | 0.329% | 是 |
| M5_to_M6_explicit_M5E20_to_M6E20 | quasineutral_Te1.5 | -1.199 | 1.199 | 2.52% | 1.73% | 0.686% | 是 |
| M5_to_M6_reduced_M5R20_to_M6R20 | fixed_Te1.5_ne1e+17 | +13.065 | 13.065 | 19.84% | 152.36% | 23.191% | 否 |
| M5_to_M6_reduced_M5R20_to_M6R20 | fixed_Te1.5_ne1e+18 | +11.385 | 11.385 | 17.49% | 18.89% | 5.055% | 否 |
| M5_to_M6_reduced_M5R20_to_M6R20 | quasineutral_Te1.5 | +15.055 | 15.055 | 0.29% | 28.25% | 13.335% | 否 |
| repair_only_explicit_M5E20_to_M6A_E20 | fixed_Te1.5_ne1e+17 | -0.003 | 0.003 | 0.30% | 0.08% | 0.008% | 是 |
| repair_only_explicit_M5E20_to_M6A_E20 | fixed_Te1.5_ne1e+18 | -0.002 | 0.002 | 1.78% | 0.04% | 0.005% | 是 |
| repair_only_explicit_M5E20_to_M6A_E20 | quasineutral_Te1.5 | -0.003 | 0.003 | 1.61% | 0.04% | 0.005% | 是 |
| new_ce_only_explicit_M6A_E20_to_M6E20 | fixed_Te1.5_ne1e+17 | -0.283 | 0.283 | 1.68% | 2.41% | 0.317% | 否 |
| new_ce_only_explicit_M6A_E20_to_M6E20 | fixed_Te1.5_ne1e+18 | -0.913 | 0.913 | 0.35% | 1.27% | 0.334% | 是 |
| new_ce_only_explicit_M6A_E20_to_M6E20 | quasineutral_Te1.5 | -1.196 | 1.196 | 0.89% | 1.77% | 0.690% | 是 |
| fair_A_explicit_C10hh_to_M6E15 | fixed_Te1.5_ne1e+17 | -13.253 | 13.253 | 10.60% | 238.25% | 16.058% | 否 |
| fair_A_explicit_C10hh_to_M6E15 | fixed_Te1.5_ne1e+18 | -3.895 | 3.895 | 1.48% | 5.71% | 1.650% | 否 |
| fair_A_explicit_C10hh_to_M6E15 | quasineutral_Te1.5 | -5.537 | 5.537 | 3.83% | 9.07% | 3.531% | 否 |
| fair_A_reduced_C10hh_to_M6R15 | fixed_Te1.5_ne1e+17 | -10.996 | 10.996 | 8.32% | 206.28% | 14.247% | 否 |
| fair_A_reduced_C10hh_to_M6R15 | fixed_Te1.5_ne1e+18 | +5.369 | 5.369 | 10.07% | 8.88% | 2.619% | 否 |
| fair_A_reduced_C10hh_to_M6R15 | quasineutral_Te1.5 | +5.536 | 5.536 | 2.44% | 10.48% | 4.586% | 否 |

通道批次边际影响（显式，相对 M6A_E20；关键工况 Te1.5 ne1e17）：

| 累加阶段 | 相对基线 ArI Δ(pp) | 相对基线最大|分数差|(pp) | 本批增量最大|分数差|(pp) | 本批增量 ArI Δ(pp) | 相对基线可见谱线|Δ| | 净通量绝对误差/总交换 |
|---|---|---|---|---|---|---|
| base_M6A_E20 | +0.0000 | 0.0000 | nan | +nan | 0.000% | 0.000% |
| plus_spd_cross | +1.0049 | 1.0049 | 1.0049 | +1.0049 | 2.398% | 1.165% |
| plus_spd_cross_fg_internal | -0.2889 | 0.2889 | 1.2938 | -1.2938 | 0.675% | 0.323% |
| plus_spd_fg_fgspd | -0.2855 | 0.2855 | 0.0034 | +0.0034 | 0.679% | 0.319% |
| plus_all_m6E20 | -0.2833 | 0.2833 | 0.0021 | +0.0021 | 1.684% | 0.317% |

- 净通量相消诊断（相对净高态率误差 >10% 且净通量绝对误差/总交换 <1% 的工况标为相消放大）：['fixed_Te2_ne1e+17']（显式 M5→M6）；[]（约化 M5→M6）。
- 上一轮高态间碰撞参考：{'fixed_Te1.5_ne1e+16': {'fraction_delta_signed_pp': {'ArI': -0.11572011174101338, 'ArII': 0.11570012805533492, 'ArIII': 1.9983685695767583e-05}, 'charge_fraction_max_abs_change_pp': 0.11572011174101338}, 'fixed_Te1.5_ne1e+17': {'fraction_delta_signed_pp': {'ArI': -2.8618294664641164, 'ArII': 2.8611812710908957, 'ArIII': 0.0006481953731711154}, 'charge_fraction_max_abs_change_pp': 2.8618294664641164}, 'fixed_Te1.5_ne1e+18': {'fraction_delta_signed_pp': {'ArI': -8.328157808885969, 'ArII': 8.325423958548727, 'ArIII': 0.0027338503370747825}, 'charge_fraction_max_abs_change_pp': 8.328157808885969}, 'quasineutral_Te1.5': {'fraction_delta_signed_pp': {'ArI': -9.957523618401224, 'ArII': 9.953832108605331, 'ArIII': 0.0036915097958460322}, 'charge_fraction_max_abs_change_pp': 9.957523618401224}}

## 6. 验收判断与限制

- 固定能级空间 n≤20 内，M6 新增 38889 对通道；最大批次 s/p/d 跨段的边际影响与本轮 M5 高态间碰撞效应量级比较见上表；剩余约 42582 对缺失通道未算，M7/M8 需继续处理 n>20、RR 高角动量尾部、低能 DR 与 Ar II 激发态电离边界。
- 固定 Te=1.5 eV、ne=10^17 m^-3 仍是主要阻塞工况（见上表）；2pp/10% 预算未调整，仍保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。
- M6 分块结构采用聚焦活动空间（ground+选定组态），已用 505 级 fast 结构共享基混合重叠与 J=0 最优分配核验；同组态 FG 792 对、其余 FG 组态↔s/p/d、HI_SPD 内部、LOW→HI_FG 14 对（E1 禁戒为主）等尚未计算；M6A 修复为透明理论一致化变体。
- 全部结果为理论计算研究候选，不构成实验验证；不新增架构改造、不接实验仪器、不写 Paper。

## 7. 证据与资产

- `docs/CRV13_M6_MISSING_PRIORITY_SUMMARY.json`、`docs/CRV13_M6_DEVIATION_REPAIR_SUMMARY.json`、`docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json`、`docs/CRV13_M6_REGRESSION_SUMMARY.json`、`docs/CRV13_M6_ASSET_MANIFEST.json`
- 资产清单：111 项、1,157,935,633 字节，隔离恢复 SHA-256 全部一致（PASS_RESEARCH_CANDIDATE）；含 M6 统一模型 4 个、M6A 修复模型 4 个、29 个 FAC 源结构的 lev/basis/cer（87 文件）、4 个摘要与 12 个 FAC 脚本。
