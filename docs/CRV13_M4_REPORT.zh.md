# ArSpecTwin CR v1.3 M4 高激发态定向碰撞、约化一致性与低能 DR 审计报告

日期：2026-12-26｜分支：`codex/crv13-m4-highstate-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）

## 1. 结论摘要

- M4-01 缺失通道对级筛选：505 个显式 Ar I 态两两能量有序对共 127260 对，其中现有激发配对 33405 对、缺失 93855 对（二者闭合；M2E20 数据集全部激发过程 34496 条，另含涉及非目标态/超能级等 1091 条）；HI_BASE↔HI_FG 共 12384 对（HI_BASE→HI_FG 11732 + HI_FG→HI_BASE 652）。优先级代理（玻尔兹曼能隙加权，明示非测量贡献、非严格上界）显示 Te=1.5 eV 固定 ne 1e18 下 HI_BASE→HI_FG 居首。
- M4-02 高态间定向 FAC CE：HI_BASE（86 态）↔HI_FG（144 态）全部 12384 对（24768 条激发/退激发过程）完成计算并装入模型；M4E20 560 态/97055 过程、M4E15 430 态/70015、M4R20 306 态/44223、M4R15 303 态/43599；详细平衡重构误差 0，无未映射/重复/零速率块；38 个近简并跨序块按详细平衡翻转计入。
- M4-03 六组补充 vs 原五组替换控制：显式模型 Te=1.5 ne1e18 下缺失过程效应（Control−Old）ArI -1.031 pp、结构替换效应（Unified−Control）-0.853 pp、总效应（Unified−Old）-1.884 pp；准中性 Te1.5 下分别为 -1.136、-1.104、-2.240 pp，两类效应量级相当。
- M4-04 约化一致性与详细平衡：在 M2 新数据上补跑精确消元（M2E20/M2R20），重构 vs 显式布居差 ≤1.47e-11、分数差 ≤1.02e-09 pp、准中性 ne 差 ≤4.90e-12；超能级简并度差异（S11_15_p 181 vs 180、S16_20_d 240 vs 300）与有效能量偏移（−40 至 −55 meV）已量化，基组简并度改用变体对 12 工况最大分数影响 1.18e-07 pp；28 个因能量顺序被移除的聚合超能级跃迁（对应 6953 条显式跃迁）在高-高约化带（两端均属六个超能级）中占统计权重辐射 A 的 43.20%（未加权显式 A 占 38.86%），但关键工况高态总辐射通量占比仅 0.017%–0.063%；求值温度详细平衡重建（显式 33998 对，约化 7738 对，排除 1104 对 = 聚合有效过程 606 对 + 既有 ArII/ArIII 节点偏离 498 对，聚合对重建数为 0）使离网格温度最大分数变化 0.019 pp（显式）/0.017 pp（约化），网格节点差 <1e-14 pp。
- M4-05 原 12 工况回归（原 2pp/10% 判据不变）：显式 A 段（C10→M4E15）0/12、B 段（M4E15→M4E20）8/12；约化 A 段 0/12、B 段 12/12；两段联合显式 0/12、约化 0/12。
- M4-06 低能 DR 终态审计：决策 `KEEP_ARNOLD_TOTAL_DR_CONSTRAINT_NO_FINAL_STATE_ALLOCATION`；本地无可靠态分辨 DR 终态数据（ADF09 类文件缺失，AKD-95 FAC 低能共振 <4.5 eV 为 0 且 NIST 对齐重算未完成，状态 `PARTIAL_BLOCKED_NIST_ENERGY_SHIFT`），保留 3 条既有 DR 约束（Arnold 总率 2 条 + ArIII→ArII 1 条），不盲目分配末态；DR 占总复合通量份额 Te1.5 固定 ne1e18 为 1.44%、准中性 1.60%。
- 候选决策：保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认仍 `crv12_306state`，560 态及 M4 模型不升级为默认参考）。全部为理论计算研究候选，不构成实验验证。

## 2. M4-01 缺失通道对级优先级筛选

| 下态类 | 上态类 | 缺失配对数 | 能隙最小 (eV) | 能隙中位 (eV) | 能隙最大 (eV) | 能隙分箱 |
|---|---|---|---|---|---|---|
| HI_FG | HI_SPD_16_20 | 17512 | 0.003 | 0.242 | 0.683 | {"le_0.5eV": 16074, "0.5_1.0eV": 1438} |
| HI_FG | HI_SPD_11_15 | 16896 | 0.002 | 0.214 | 0.656 | {"le_0.5eV": 16496, "0.5_1.0eV": 400} |
| HI_SPD_11_15 | HI_SPD_16_20 | 12823 | 0.000 | 0.069 | 0.310 | {"le_0.5eV": 12823} |
| HI_BASE | HI_FG | 11732 | 0.000 | 0.465 | 1.585 | {"1.0_2.0eV": 2216, "0.5_1.0eV": 3184, "le_0.5eV": 6332} |
| HI_FG | HI_FG | 10296 | 0.000 | 0.110 | 0.551 | {"le_0.5eV": 10168, "0.5_1.0eV": 128} |
| HI_SPD_11_15 | HI_SPD_11_15 | 8385 | 0.000 | 0.080 | 0.283 | {"le_0.5eV": 8385} |
| HI_SPD_16_20 | HI_SPD_16_20 | 8385 | 0.000 | 0.026 | 0.209 | {"le_0.5eV": 8385} |
| HI_SPD_16_20 | HI_SPD_11_15 | 4077 | 0.000 | 0.124 | 0.182 | {"le_0.5eV": 4077} |
| HI_SPD_11_15 | HI_FG | 1824 | 0.001 | 0.066 | 0.177 | {"le_0.5eV": 1824} |
| HI_SPD_16_20 | HI_FG | 1208 | 0.000 | 0.041 | 0.077 | {"le_0.5eV": 1208} |

Te=1.5 eV 固定 ne 1e18 类对优先级（代理量，仅用于 FAC 优先级排序；前 8 行，共 13 类对）：

| 下态类 | 上态类 | 缺失对数 | 能隙最小 eV | 能隙中位 eV | 玻尔兹曼加权代理通量 (m^-3 s^-1) | 统一 k_ref 代理通量 (m^-3 s^-1) | 代理/涉及下态既有总损失 |
|---|---|---|---|---|---|---|---|
| HI_BASE | HI_FG | 11732 | 0.000 | 0.465 | 4.624e+17 | 5.262e+17 | 0.0172 |
| HI_SPD_11_15 | HI_SPD_16_20 | 12823 | 0.000 | 0.069 | 6.755e+16 | 5.227e+16 | 0.1751 |
| HI_SPD_11_15 | HI_SPD_11_15 | 8385 | 0.000 | 0.080 | 4.816e+16 | 3.695e+16 | 0.1256 |
| HI_FG | HI_SPD_16_20 | 17512 | 0.003 | 0.242 | 4.519e+16 | 3.907e+16 | 0.3124 |
| HI_FG | HI_SPD_11_15 | 16896 | 0.002 | 0.214 | 4.516e+16 | 3.792e+16 | 0.3122 |
| HI_FG | HI_FG | 10296 | 0.000 | 0.110 | 3.082e+16 | 2.437e+16 | 0.2142 |
| HI_SPD_16_20 | HI_SPD_16_20 | 8385 | 0.000 | 0.026 | 1.948e+16 | 1.477e+16 | 0.1047 |
| LOW | LOW | 51 | 0.010 | 0.188 | 1.190e+16 | 1.199e+16 | 0.0016 |

对级高优先级示例（Te=1.5 eV 固定 ne 1e18，按代理通量排序前 8）：

| 下态 | 下态类 | 上态 | 上态类 | 能隙 eV | 下态布居分数 | 代理通量 (m^-3 s^-1) |
|---|---|---|---|---|---|---|
| ArI:T04 | LOW | ArI:T07 | LOW | 1.353 | 7.37e-08 | 6.23e+14 |
| ArI:T04 | LOW | ArI:T10 | LOW | 1.449 | 7.37e-08 | 5.85e+14 |
| ArI:T04 | LOW | ArI:T12 | LOW | 1.559 | 7.37e-08 | 5.43e+14 |
| ArI:T07 | LOW | ArI:T08 | LOW | 0.019 | 2.15e-08 | 4.42e+14 |
| ArI:T07 | LOW | ArI:T09 | LOW | 0.077 | 2.15e-08 | 4.25e+14 |
| ArI:T07 | LOW | ArI:T10 | LOW | 0.096 | 2.15e-08 | 4.20e+14 |
| ArI:T07 | LOW | ArI:T11 | LOW | 0.197 | 2.15e-08 | 3.93e+14 |
| ArI:T07 | LOW | ArI:T12 | LOW | 0.207 | 2.15e-08 | 3.90e+14 |

- 说明：代理通量使用既有 HI_BASE→HI_BASE 中位速率并按 exp(-(ΔE−0.5 eV)/Te) 加权，只是优先级指示，不是测得贡献或严格上界；缺失对总数 93855（含 LOW→LOW 缺失 51 对，占比小）。

## 3. M4-02 HI_BASE↔HI_FG 定向 FAC CE 与装配

| chunk | 分块 | FAC lev | FAC cer | 块数 | 有效对数 |
|---|---|---|---|---|---|
| 0 | full | m4hh0.lev | m4hh0_bf.cer | 2304 | 2304 |
| 1 | full | m4hh1.lev | m4hh1_bf.cer | 3168 | 3168 |
| 2 | split_group_0 | m4sp2_0.lev | m4sp2_0_bf.cer | 1152 | 1152 |
| 2 | split_group_1 | m4sp2_1.lev | m4sp2_1_bf.cer | 1152 | 1152 |
| 2 | split_group_2 | m4sp2_2.lev | m4sp2_2_bf.cer | 1152 | 1152 |
| 3 | split_group_0 | m4sp3_0.lev | m4sp3_0_fb.cer | 1152 | 1152 |
| 3 | split_group_1 | m4sp3_1.lev | m4sp3_1_bf.cer | 1152 | 1152 |
| 3 | split_group_2 | m4sp3_2.lev | m4sp3_2_bf.cer | 1152 | 1152 |

- 覆盖：HI_BASE（86 态）×HI_FG（144 态）全部 12384/12384 个能量有序对（24768 条激发/退激发过程）；未映射 0、零速率 0、重复 0；近简并跨序块按详细平衡翻转 38 个；详细平衡重构最大误差 0.0e+00。
- 模型规模：M4E20 560 态/97055 过程，M4E15 430 态/70015，M4R20 306 态/44223，M4R15 303 态/43599（+24768 过程/模型）。
- 分块与结构：chunk 0/1 用 161/167 级紧凑结构；chunk 2/3 因全 FG 结构单方向耗时过长拆为 3 个 73 级子群结构（12 个 HI_FG 组态按 4 个一组），所有结构逐 (组态, 2J) 能级数与 505 Ar I 级 fast 结构完全一致（0 差异），映射为组态+2J+能量秩。chunk 3 group 0（4f/5f↔6f–9f）的 bf 参数顺序调用返回全 NaN 零阈值块，改用同一组态组的 fb 参数顺序调用（1152 块均有有限正阈值速率）；此为 FAC 拟合/分组数值行为，已记录在来源表中。
- 仍未计算：HI_SPD↔HI_FG、HI_SPD 内部/跨段、HI_FG↔HI_FG 与 HI_FG 高态内部 CE 仍是开放边界。

## 4. M4-03 六组补充 vs 原五组替换控制

| 模型 | 能级数 | 跃迁数 | 过程数 |
|---|---|---|---|
| OldE20_5groupCE | 560 | 86260 | 35825 |
| ControlE20_sixgroupAdd | 560 | 86260 | 72287 |
| M2E20_unified11group | 560 | 86260 | 72287 |
| OldR20_5groupCE | 306 | 22114 | 18615 |
| ControlR20_sixgroupAdd | 306 | 22114 | 19455 |
| M2R20_unified11group | 306 | 22114 | 19455 |

- 控制模型构造：保留旧五组 35825 条过程，补齐 M2 相对其缺失的全部 36462 条过程（其中 6 组 36400 条，旧组态到新 20p J=0 态的 62 条）；Unified 与 Control 过程数相同，二者差只包含重叠过程速率替换。

关键工况带符号 ArI 分数变化（pp）与通过情况：

| 对照 | 工况 | ArI Δ(pp, 带符号) | 最大|分数差|(pp) | 可见谱线|Δ| | 净高态率|Δ| | 判据 |
|---|---|---|---|---|---|---|
| explicit_missing_process_effect_control_minus_old | fixed_Te1.5_ne1e+18 | -1.031 | 1.031 | 1.32% | 2.20% | 是 |
| explicit_missing_process_effect_control_minus_old | quasineutral_Te1.5 | -1.136 | 1.136 | 0.20% | 2.92% | 是 |
| explicit_structure_replacement_effect_unified_minus_control | fixed_Te1.5_ne1e+18 | -0.853 | 0.853 | 0.37% | 1.74% | 是 |
| explicit_structure_replacement_effect_unified_minus_control | quasineutral_Te1.5 | -1.104 | 1.104 | 1.03% | 2.67% | 是 |
| explicit_total_unified_minus_old | fixed_Te1.5_ne1e+18 | -1.884 | 1.884 | 1.69% | 3.98% | 是 |
| explicit_total_unified_minus_old | quasineutral_Te1.5 | -2.240 | 2.240 | 1.23% | 5.68% | 否 |
| reduced_missing_process_effect_control_minus_old | fixed_Te1.5_ne1e+18 | -1.222 | 1.222 | 1.47% | 2.78% | 是 |
| reduced_missing_process_effect_control_minus_old | quasineutral_Te1.5 | -1.328 | 1.328 | 0.36% | 3.71% | 是 |
| reduced_structure_replacement_effect_unified_minus_control | fixed_Te1.5_ne1e+18 | -1.482 | 1.482 | 1.01% | 3.16% | 是 |
| reduced_structure_replacement_effect_unified_minus_control | quasineutral_Te1.5 | -2.068 | 2.068 | 1.42% | 5.31% | 否 |
| reduced_total_unified_minus_old | fixed_Te1.5_ne1e+18 | -2.704 | 2.704 | 2.46% | 6.02% | 否 |
| reduced_total_unified_minus_old | quasineutral_Te1.5 | -3.396 | 3.396 | 1.78% | 9.21% | 否 |

- 结论：CE 更新不是单纯增加 6 组数据；在保留旧五组过程速率的 Control 上补齐全部缺失过程（6 组 + 31 对旧组态→新 20p J=0 态）后，Unified−Control 仅反映原 5 组重叠过程的速率替换，其结构效应与新补缺失过程效应量级相当，需分别报告。

## 5. M4-04 约化一致性与详细平衡

M2 新数据（M2E20/M2R20）上的精确块消元（线性求解，不求逆）交叉验证：

| 工况 | 消元 vs 显式布居最大相对差 | 分数差 (pp) | 准中性 ne 相对差 | 重构全矩阵归一化残差 | R20 统计约化最大分数差 (pp) | R20 可见谱线|Δ| |
|---|---|---|---|---|---|---|
| fixed_Te1.5_ne1e+18 | 2.52e-12 | 1.34e-10 | 0.00e+00 | 8.51e-21 | 0.505 | 1.11% |
| fixed_Te2_ne1e+17 | 1.47e-11 | 9.32e-10 | 0.00e+00 | 2.14e-20 | 0.040 | 0.28% |
| quasineutral_Te1.5 | 1.02e-11 | 1.02e-09 | 4.90e-12 | 8.90e-21 | 0.315 | 0.97% |

超能级简并度与有效能量（显式态简并度加权均值 vs 基组超能级）：

| 超能级 | 显式态数 | 基组简并度 | 显式简并度之和 | 差 | 基组能量 eV | 显式加权均值能量 eV | 偏移 meV | 显式能量范围 eV |
|---|---|---|---|---|---|---|---|---|
| ArI:AKD98_S11_15_d | 60 | 300 | 300 | 0 | 15.6046 | 15.5509 | -53.7 | [15.459, 15.692] |
| ArI:AKD98_S11_15_p | 50 | 181 | 180 | 1 | 15.5698 | 15.5295 | -40.3 | [15.425, 15.683] |
| ArI:AKD98_S11_15_s | 20 | 60 | 60 | 0 | 15.5686 | 15.5189 | -49.6 | [15.410, 15.673] |
| ArI:AKD98_S16_20_d | 60 | 240 | 300 | -60 | 15.6444 | 15.5943 | -50.1 | [15.525, 15.720] |
| ArI:AKD98_S16_20_p | 50 | 180 | 180 | 0 | 15.6420 | 15.5872 | -54.8 | [15.515, 15.718] |
| ArI:AKD98_S16_20_s | 20 | 60 | 60 | 0 | 15.6260 | 15.5839 | -42.1 | [15.511, 15.712] |

- 简并度变体（S11_15_p=181、S16_20_d=240 基组值用于权重）：12 工况最大分数变化 1.18e-07 pp、可见谱线最大相对变化 1.7e-09（影响可忽略）。
- 被移除的非正能隙聚合跃迁：6953 条显式跃迁聚合为 28 个超能级对，其中 15 对两端均属六个 n=11–20 超能级（另 13 对指向 CRV11 能级，统计权重 A 合计 4.38 s^-1）。按约化模型统计权重（源态简并度/超能级简并度）计，高-高带被移除 A=74020.2 s^-1、可表示高-高带统计权重 A=97315.6 s^-1，占比 43.20%；按未加权显式 A 计占比 38.86%；关键工况高态总辐射通量占比 0.017%–0.063%（实际通量影响很小）。单能量超能级表示无法为其提供正能隙（基组或显式加权均值能量下能隙均非正），故不强行构造模型变体，而以一致的 A 占比与通量占比量化。
  - `ArI:AKD98_S11_15_d` → `ArI:AKD98_S16_20_d`：显式跃迁 750 条，聚合 A=3.882e-03 s^-1，有效正能隙 0.1253 eV（显式能隙范围 0.0887–0.1674 eV）。
  - `ArI:AKD98_S11_15_d` → `ArI:AKD98_S16_20_p`：显式跃迁 545 条，聚合 A=4.277e+02 s^-1，有效正能隙 0.1061 eV（显式能隙范围 0.0001–0.1775 eV）。
  - `ArI:AKD98_S11_15_d` → `ArI:AKD98_S16_20_s`：显式跃迁 222 条，聚合 A=1.411e-04 s^-1，有效正能隙 0.1343 eV（显式能隙范围 0.0064–0.1818 eV）。
  - `ArI:AKD98_S11_15_p` → `ArI:AKD98_S11_15_d`：显式跃迁 848 条，聚合 A=2.030e+04 s^-1，有效正能隙 0.0238 eV（显式能隙范围 0.0019–0.2227 eV）。
  - `ArI:AKD98_S11_15_p` → `ArI:AKD98_S16_20_d`：显式跃迁 647 条，聚合 A=5.028e+03 s^-1，有效正能隙 0.1111 eV（显式能隙范围 0.0543–0.1578 eV）。
  - `ArI:AKD98_S11_15_p` → `ArI:AKD98_S16_20_p`：显式跃迁 550 条，聚合 A=1.905e-02 s^-1，有效正能隙 0.1229 eV（显式能隙范围 0.0527–0.1680 eV）。

- 求值温度详细平衡重建（验证参考，生产求解器不变）：M2E20 一致配对 33998、排除 498（均为既有 ArII/ArIII 节点偏离对）；M2R20 一致配对 7738、排除 1104（其中聚合超能级有效过程 606 对 + 既有 ArII/ArIII 节点偏离 498 对；聚合对重建数为 0，未盲目套用）。

| 模型 | 工况 | 重建逆过程数 | 最大|分数差| (pp) | 可见谱线|Δ| | 净高态率|Δ| |
|---|---|---|---|---|---|
| M2E20_explicit | fixed_ne_Te1.1 | 33998 | 1.62e-02 | 0.0325% | 0.0961% |
| M2E20_explicit | fixed_ne_Te1.35 | 33998 | 1.90e-02 | 0.0087% | 0.0322% |
| M2E20_explicit | fixed_ne_Te1.7 | 33998 | 2.24e-03 | 0.0024% | 0.0146% |
| M2E20_explicit | fixed_ne_Te2.3 | 33998 | 1.69e-04 | 0.0003% | 0.0094% |
| M2E20_explicit | fixed_ne_Te1.5 | 33998 | 5.42e-18 | 0.0000% | 0.0000% |
| M2E20_explicit | quasineutral_Te1.35 | 33998 | 1.22e-02 | 0.0214% | 0.0373% |
| M2R20_reduced | fixed_ne_Te1.1 | 7738 | 1.35e-02 | 0.0355% | 0.0891% |
| M2R20_reduced | fixed_ne_Te1.35 | 7738 | 1.67e-02 | 0.0054% | 0.0294% |
| M2R20_reduced | fixed_ne_Te1.7 | 7738 | 1.99e-03 | 0.0022% | 0.0132% |
| M2R20_reduced | fixed_ne_Te2.3 | 7738 | 1.65e-04 | 0.0003% | 0.0085% |
| M2R20_reduced | fixed_ne_Te1.5 | 7738 | 8.33e-15 | 0.0000% | 0.0000% |
| M2R20_reduced | quasineutral_Te1.35 | 7738 | 9.51e-03 | 0.0191% | 0.0296% |

- 热平衡极限与合成/聚合验收：`tests/test_crv13_m4_detailed_balance.py` 合成两能级在网格中点用重建求解精确恢复 Boltzmann 分布（误差 <1e-10），节点上与规范求解一致；不一致配对不被覆盖；聚合约化有效对不被套用（重建数为 0）。

## 6. M4-05 原 12 工况回归（M4 高态间 CE 模型）

| 扩展段 | 通过数/12 | 通过工况 |
|---|---|---|
| A_explicit_C10_to_M4E15 | 0 | - |
| B_explicit_M4E15_to_M4E20 | 8 | fixed_Te1_ne1e+18, fixed_Te1.5_ne1e+16, fixed_Te1.5_ne1e+18, fixed_Te2_ne1e+16, fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te1.5, quasineutral_Te2 |
| A_reduced_C10_to_M4R15 | 0 | - |
| B_reduced_M4R15_to_M4R20 | 12 | fixed_Te1_ne1e+16, fixed_Te1_ne1e+17, fixed_Te1_ne1e+18, fixed_Te1.5_ne1e+16, fixed_Te1.5_ne1e+17, fixed_Te1.5_ne1e+18, fixed_Te2_ne1e+16, fixed_Te2_ne1e+17, fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te1.5, quasineutral_Te2 |

| 两段联合序列 | 通过数/12 | 通过工况 |
|---|---|---|
| explicit_C10_M4E15_M4E20 | 0 | - |
| reduced_C10_M4R15_M4R20 | 0 | - |

A/B 段关键工况（带符号与绝对值并列）：

| 段 | 工况 | 最大|分数差|(pp) | ArI Δ带符号 | 可见谱线|Δ| | 净高态率|Δ| | 判据 |
|---|---|---|---|---|---|---|
| A_explicit_C10_to_M4E15 | fixed_Te1.5_ne1e+16 | 6.004 | ArI -6.004 | 1.83% | 46.89% | 否 |
| A_explicit_C10_to_M4E15 | fixed_Te1.5_ne1e+17 | 17.379 | ArI -17.379 | 15.95% | 147.20% | 否 |
| A_explicit_C10_to_M4E15 | fixed_Te1.5_ne1e+18 | 17.369 | ArI -17.369 | 18.18% | 44.32% | 否 |
| A_explicit_C10_to_M4E15 | quasineutral_Te1.5 | 25.626 | ArI -25.626 | 9.72% | 127.76% | 否 |
| B_explicit_M4E15_to_M4E20 | fixed_Te1.5_ne1e+16 | 0.779 | ArI -0.779 | 1.51% | 9.33% | 是 |
| B_explicit_M4E15_to_M4E20 | fixed_Te1.5_ne1e+17 | 2.525 | ArI -2.525 | 1.73% | 29.22% | 否 |
| B_explicit_M4E15_to_M4E20 | fixed_Te1.5_ne1e+18 | 0.084 | ArI -0.084 | 0.93% | 0.12% | 是 |
| B_explicit_M4E15_to_M4E20 | quasineutral_Te1.5 | 0.284 | ArI -0.284 | 1.05% | 0.43% | 是 |
| A_reduced_C10_to_M4R15 | fixed_Te1.5_ne1e+16 | 4.759 | ArI -4.759 | 0.39% | 38.50% | 否 |
| A_reduced_C10_to_M4R15 | fixed_Te1.5_ne1e+17 | 19.584 | ArI -19.584 | 18.12% | 159.32% | 否 |
| A_reduced_C10_to_M4R15 | fixed_Te1.5_ne1e+18 | 17.861 | ArI -17.861 | 18.76% | 45.32% | 否 |
| A_reduced_C10_to_M4R15 | quasineutral_Te1.5 | 26.365 | ArI -26.365 | 9.63% | 130.28% | 否 |
| B_reduced_M4R15_to_M4R20 | fixed_Te1.5_ne1e+16 | 0.090 | ArI +0.090 | 2.81% | 1.02% | 是 |
| B_reduced_M4R15_to_M4R20 | fixed_Te1.5_ne1e+17 | 0.027 | ArI +0.027 | 2.41% | 0.24% | 是 |
| B_reduced_M4R15_to_M4R20 | fixed_Te1.5_ne1e+18 | 1.023 | ArI +1.023 | 2.87% | 1.43% | 是 |
| B_reduced_M4R15_to_M4R20 | quasineutral_Te1.5 | 1.083 | ArI +1.083 | 1.58% | 1.61% | 是 |

加入 HI_BASE↔HI_FG 高态间 CE 的单独效应（M2→M4）：

| 对比 | 工况 | 最大|分数差|(pp) | ArI Δ带符号 | 可见谱线|Δ| | 净高态率|Δ| | 净通量绝对误差 | 误差/总交换 |
|---|---|---|---|---|---|---|---|
| D_added_hh_ce_explicit_M2E20_to_M4E20 | fixed_Te1.5_ne1e+18 | 8.3282 | ArI -8.3282 | 11.265% | 14.876% | 4.68e+16 | 3.088% |
| D_added_hh_ce_explicit_M2E20_to_M4E20 | fixed_Te2_ne1e+17 | 0.3813 | ArI -0.3813 | 0.692% | 274.897% | 1.98e+15 | 3.519% |
| D_added_hh_ce_explicit_M2E20_to_M4E20 | quasineutral_Te1.5 | 9.9575 | ArI -9.9575 | 0.554% | 20.392% | 6.20e+16 | 5.420% |
| D_added_hh_ce_reduced_M2R20_to_M4R20 | fixed_Te1.5_ne1e+18 | 8.2181 | ArI -8.2181 | 11.185% | 15.036% | 4.62e+16 | 3.073% |
| D_added_hh_ce_reduced_M2R20_to_M4R20 | fixed_Te2_ne1e+17 | 0.3930 | ArI -0.3930 | 0.730% | 397.584% | 2.04e+15 | 3.637% |
| D_added_hh_ce_reduced_M2R20_to_M4R20 | quasineutral_Te1.5 | 9.6971 | ArI -9.6971 | 0.605% | 20.284% | 5.98e+16 | 5.334% |

准中性 Te1.5 密度反馈分离（相对 C10）：

| 模型 | C10 ne | 模型 ne | ne 相对变化 | 固定 C10 ne 下原子动力学 ArI Δ(pp) | 电子密度反馈 ArI Δ(pp) | 总变化 ArI Δ(pp) |
|---|---|---|---|---|---|---|
| M4E15_hh_explicit | 5.760e+17 | 8.323e+17 | +44.51% | -21.152 | -4.474 | -25.626 |
| M4E20_hh_explicit | 5.760e+17 | 8.351e+17 | +45.00% | -21.820 | -4.089 | -25.910 |
| M4R15_hh_reduced | 5.760e+17 | 8.397e+17 | +45.79% | -22.203 | -4.162 | -26.365 |
| M4R20_hh_reduced | 5.760e+17 | 8.289e+17 | +43.91% | -21.426 | -3.856 | -25.282 |

- 完整逐工况通量预算（RR/DR/TBR/电离绝对与净通量、级联存活率、低态布居、主线与线比）见 `docs/CRV13_M4_REGRESSION_SUMMARY.json`。

## 7. M4-06 低能 DR 终态审计

| DR 过程 | 母态 | 末态 | 物种 | 触及显式高态 |
|---|---|---|---|---|
| dr:ArIII:T01->ArII:T02 | ArIII:T01 | ArII:T02 | ArIII→ArII | 否 |
| arnold_dr:ArII:T01->ArI:T01 | ArII:T01 | ArI:T01 | ArII→ArI | 否 |
| arnold_dr:ArII:T02->ArI:T01 | ArII:T02 | ArI:T01 | ArII→ArI | 否 |

| 既有 DR 来源摘要 | 状态 |
|---|---|
| AKD_93_ARNOLD_DR_SOURCE_SUMMARY.json | PASS |
| AKD_94_DR_PER_PARENT_CAPTURE_SUMMARY.json | PASS |
| AKD_95_FAC_FS_DR_BENCHMARK_SUMMARY.json | PARTIAL_BLOCKED_NIST_ENERGY_SHIFT |
| AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json | PASS_RESEARCH_CANDIDATE_TOTAL_FLUX_CONSTRAINED |

| 工况 | DR 总通量 | RR 总通量 | TBR 总通量 | DR/总复合 |
|---|---|---|---|---|
| fixed_Te1.5_ne1e+18 | 1.179e+16 | 4.935e+17 | 3.126e+17 | 1.44% |
| quasineutral_Te1.5 | 8.290e+15 | 3.472e+17 | 1.618e+17 | 1.60% |

- 口径：上表基于 M2E20 显式模型，统计全部复合机制与末态物种（与 M4-05 回归通量预算一致，含 ArIII→ArII DR），非仅 ArI 末态。

- 决策：`KEEP_ARNOLD_TOTAL_DR_CONSTRAINT_NO_FINAL_STATE_ALLOCATION`；本地未发现态分辨低能 DR 终态数据（列表为空）；不分配末态、不伪造分支，保留 Arnold 逐母态总率约束与 AKD-96 已量化的分配敏感性（2 eV 下不同末态分配情景 ArI 分数差可达约 2.23 pp）。

## 8. 候选决策与必答问题

- 决策：保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认参考仍为 `crv12_306state`）。M4 在数据覆盖（新增 HI_BASE↔HI_FG 全部 12384 对高态间 CE）、物理核验（精确消元/详细平衡/DR 审计）上取得进展，但原 2pp/10% 判据下两段联合序列仍未优于 v1.2 冻结 6/12，且只覆盖了一类高态间碰撞，未达到替换默认参考的门槛。
- 1）完成了哪些新的原子动力学数据计算？— HI_BASE(86 态)↔HI_FG(144 态) 全部 12384 对 FAC CE（24768 条过程；chunk 0/1 紧凑结构与 chunk 2/3 三分组子结构，逐 (组态,2J) 能级数核验零差异）；M4 高态间 CE 装配模型 M4E20/M4E15/M4R20/M4R15；M4-01 对级缺失通道优先级；M4-03 六组控制模型；M4-04 精确消元/简并度/被移除跃迁/详细平衡重建；M4-06 DR 审计。
- 2）“约 40% 总交换”是否可作为科学结论？— 否，已在 M4-01 改为对级筛选并明示代理性质；M4-02 实测 HI_BASE↔HI_FG 加入后对 12 工况的影响见 D 表（M2→M4 显式/约化，量级至多约 9.958 pp 分数变化），说明显式量化取代代理估计。
- 3）CE 更新中“补 6 组”与“替换原 5 组”各占多少？— 显式 Te=1.5 ne1e18：缺失过程效应 -1.031 pp、结构替换效应 -0.853 pp；准中性 Te1.5：-1.136 vs -1.104 pp；两类效应均不可忽略。
- 4）精确约化、简并度、被移除跃迁与详细平衡是否闭合？— 精确消元已在 M2 数据上复现显式稳态（最大相对差 ≤1.47e-11）；基组简并度覆盖变体影响 ~1e-7 pp；28 个被移除聚合跃迁在高-高约化带统计权重 A 中占 43.20%（未加权显式 A 占 38.86%），但关键工况高态总辐射通量占比 <0.07%；求值温度详细平衡重建在网格节点与默认一致、离网格温度最大分数差 ≤0.02 pp，且聚合有效过程 606 对经节点检验被排除（另 498 对为既有 ArII/ArIII 偏离）。
- 5）n>20 与下一优先级？— 仍不优先扩展 n>20。剩余缺口为 HI_SPD↔HI_FG、HI_SPD 内部、HI_FG 内部高态间 CE，低能 DR 终态（无本地可靠数据）与激发态电离等；下一步按 M4-01 优先级继续定向高态间 CE 并保持原判据回归。

## 9. 限制与未解决问题

- M4-02 仅覆盖 HI_BASE↔HI_FG 一类高态间 CE；HI_SPD↔HI_FG、HI_SPD 内部/跨段、HI_FG 内部仍未计算。
- 紧凑结构相对 fast 结构存在约 −0.14 至 −0.17 eV 的统一能级偏移；映射按组态+2J+能量秩（计数逐项核验一致），38 个近简并跨序块按详细平衡翻转，属结构敏感性。
- 详细平衡重建与精确消元为验证参考，生产求解器保持原实现；网格节点间线性插值伪影（最多 ~39%）仍是生产路径的已知限制，建议下一轮评估按详细平衡在求值温度重建。
- 低能 DR 终态分支仍无可靠本地来源（PARTIAL_BLOCKED），未做末态分配；全部结果为理论计算研究候选，不构成实验验证（E0–E3）。

## 10. 证据文件

- `docs/CRV13_M4_MISSING_CHANNEL_PRIORITY_SUMMARY.json`、`docs/CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json`、`docs/CRV13_M4_CONTROL_SUMMARY.json`、`docs/CRV13_M4_EXACT_REDUCTION_SUMMARY.json`、`docs/CRV13_M4_REDUCTION_AUDIT_SUMMARY.json`、`docs/CRV13_M4_DETAILED_BALANCE_SUMMARY.json`、`docs/CRV13_M4_DR_LOW_ENERGY_AUDIT_SUMMARY.json`、`docs/CRV13_M4_REGRESSION_SUMMARY.json`、`docs/CRV13_M4_ASSET_MANIFEST.json`
- 资产清单 `docs/CRV13_M4_ASSET_MANIFEST.json`：33 项、522,875,280 字节，隔离恢复 SHA-256 全部一致（PASS_RESEARCH_CANDIDATE）；覆盖 FAC 输入脚本、FAC 输出、M4 数据集与 M4 摘要。
