# ArSpecTwin CR v1.3 M10 Ar I / Ar II 最后一次集中物理收口报告

日期：2026-12-27｜分支：`codex/crv13-m10-final-physics-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）

收敛版释义：本历史记录中的 `error_bounds` / `truncation_error_bounds` 均指观测到的同源截断差异，不能作为严格数学上界。当前运行和验收见 [M10 理论光谱科研收敛](CRV13_M10_RESEARCH_READINESS.zh.md)。

## 1. 结论摘要

- **M10-01 发布阻塞修复**：适用域不再以 M9 相对 M8 的全模型小幅差异判定，而改用同一最终 M10 数据集自身的同源截断公平 A（C10→E15）与 B（E15→E20）证据；仅当 A、B 两侧 2 pp/10% 判据与求解器守恒同时通过才登记为有限域，本最终模型有限域为 **4/12** 工况，其余 8 个工况明确标注失败判据与同源截断观测差异，离网格运行返回 `OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED` 而不冒充主域结果。光程统一为 `DEFAULT_LOS_M=0.05 m` 并在 CLI 暴露 `--los-m`，验收/稳态/瞬态谱线亮度一致（线性加倍比值 2.000000000000，稳态与指标相对差 0.00e+00）；瞬态改用独立自适应 BDF+增广积分，质量守恒误差 ≤1.05e-10，并以矩阵指数独立交叉核验（可见积分相对差 ≤8.46e-05）。在 M10 候选与新摘要中修复 M9 发布时识别的两项 P2（隔离恢复摘要显式登记 `restore_mode`；验收/报告不再混用 LOS 或把未返回的详细平衡/TBR 回算列为已验收项目），冻结 M9 文件不改写。
- **M10-02 跨 n 主导误差**：对剩余 20 个 n 对（13520 对 / M7 13520 对）执行 131 能级完整带 FAC 复核并按优先批次替换（batch1 6 个 late-band 高 flux 对、batch2 4 个 late-band 对、batch3 10 个 early-band 对），最终模型替换 27040 条 focused 过程并加入 27040 条完整带过程，跨 n 全 20 对完整带/聚焦比值中位与最大差异见第 3 节；分批替换在 4 关键工况的 ArI 分数与谱线变化已逐批记录。最终 M10 显式模型 560 态/260,071 过程（SHA-256 `f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac`）。
- **M10-03 主导 Ar II 缺口闭合与尾部对照**：用 AKD-68 密网格联合 CI 闭合 5 个主导 3d 缺口态（T17/T18/T19/T22/T23，占原缺口通量 ~99.9%），TBR 统一阈值重建 25+25 条（替换 15+15）；密网格缺失分支 5 条显式零值并披露（20/25 为正）。剩余 9 个缺口态（T03 + 8 个 AKD87 4d/5s）在 Te1.5/ne1e17 的通量份额由 M9 7.17% 降至 **0.0051%**（1.015e+09 m^-3 s^-1）；缺口闭合对 4 关键工况最大电荷变化 0.00312 pp、判据全过。审计 M9 9 条 + M10 5 条缺失分支共 14 条零值电离过程，均显式披露而非伪造正速率；建立两个真正加入过程级复合通道的受控尾部变体（n>20 经验尾部、n>20+高-l 缺失），12 工况最大电荷变化分别 1.45e-01 pp 与 1.78e-01 pp，全部判据通过，明确为统计权重 sink 近似而非态分辨测量率。
- **M10-04 最终验收**：冻结单一 M10 显式模型，原 12 工况逐项比较实际同源截断（A/B）与 M9 参考差异；A 通过 4/12、B 通过 4/12、有限域 4/12；M10 相对 M9 12 工况物理更新判据通过 12/12（最大电荷变化 0.42298 pp）。补算 6 个离网格/扫描工况；瞬态采用独立 BDF+增广积分并以矩阵指数交叉核验，质量守恒/最终稳态/弛豫时间/可见积分均通过；稳态谱线亮度在验收、瞬态与统一入口之间 LOS 一致。仅有限域工况登记为主域，其余给出可量化的同源截断差异，不降低 2 pp/10% 判据。
- **M10-05 可用版本**：注册可显式选择研究候选 `crv13_m10_explicit_560`（role=`explicit_research_candidate`，research_only=true，production_admission=false，560 态，260,071 过程，SHA-256 `f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac`），维护本地稳定模型/溯源 CSV、重建与恢复命令。隔离恢复（含系统临时目录跨目录实际恢复）后统一入口四类示例（有限域主域、有限域 LOS 加倍、受限扫描带同源截断差异、离网格探索性）均实际加载资产并输出 560 态布居、价态分数、谱线和适用域状态；有限域主域返回 `PRIMARY_APPLICABILITY_DOMAIN_CONVERGED`，受限扫描返回 `SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS` 且 `error_bounds` 含失败判据与截断误差，离网格返回 `OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED` 仍可计算但不得作为主域结果。默认保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`）；全部为理论计算研究候选，不构成实验验证。

## 2. M10-01 发布阻塞修复与实际同源截断适用域

- 适用域定义：`converged = same-source fair_A(C10->E15) AND fair_B(E15->E20) criteria AND solver acceptance; M9 reference comparison reported separately as physics_update_vs_M9`。12 工况逐项判定见第 5 节；`match_condition` 对受限扫描工况返回显式失败判据与 `truncation_error_bounds`，对未扫描工况返回探索性/非主域状态。
- 光程验证：验收/稳态/瞬态统一使用 `LOS_M=0.05 m`；`LOS=0.05 m` 与 `2×LOS=0.1 m` 的稳态可见亮度比为 2.000000000000；稳态指标与求解布居直接计算的可见亮度相对差 0.00e+00；瞬态稳态可见亮度与稳态指标相对差 0.00e+00。CLI 新增 `--los-m`（默认 0.05 m）并在结果中返回 `line_of_sight_m`。
- 瞬态与守恒：主求解器为 `scipy.solve_ivp` BDF（增广辐射积分状态），独立交叉核验为矩阵指数/增广矩阵指数；BDF 质量相对误差 ≤1.05e-10，矩阵指数原始质量漂移（数值缩放误差）已单独记录，质量守恒检查以 BDF 轨迹为准；21/41 采样网格弛豫时间差 0.0103 s，末态-稳态差 8.23e-07。
- 在 M10 中修复 M9 发布 P2（冻结 M9 产物不改写）：M10 隔离恢复摘要在 `isolated_restore` 中显式给出 `restore_mode=local_copy_only`；验收/报告不把未返回的详细平衡/TBR 回算列为验收项；不宣称不存在的严格模式，仅使用注册表定义的 `PRIMARY_APPLICABILITY_DOMAIN_CONVERGED / SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS / OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED` 状态。

## 3. M10-02 跨 n 完整带复核与分批替换

共 20 个跨 n 对，完整带 131 能级结构（band0 n=11..15，band1 n=16..20）；总配对完整带 13520、focused 13520；最终替换 27040 条 focused 过程、加入 27040 条完整带过程。各 n 对完整带/focused 在 Te=1.5 eV 的比值与公共对如下：

| n 对 | 完整带对数 | focused 对数 | 公共对 | 完整/focused 最小 | 中位 | 最大 | 最大相对差 |
|---|---|---|---|---|---|---|---|
| 19/20 | 676 | 676 | 676 | 6.644e-03 | 1.0009 | 1.829e+02 | 18189.03% |
| 17/18 | 676 | 676 | 676 | 4.774e-02 | 1.1027 | 2.559e+01 | 2458.79% |
| 18/19 | 676 | 676 | 676 | 5.532e-02 | 1.0531 | 7.712e+01 | 7611.65% |
| 16/17 | 676 | 676 | 676 | 1.918e-03 | 1.4302 | 2.154e+02 | 21439.03% |
| 17/19 | 676 | 676 | 676 | 1.376e-02 | 0.8883 | 9.893e+01 | 9792.80% |
| 18/20 | 676 | 676 | 676 | 4.678e-02 | 0.7991 | 1.868e+02 | 18581.45% |
| 16/18 | 676 | 676 | 676 | 2.913e-02 | 1.1570 | 1.326e+01 | 1226.04% |
| 16/19 | 676 | 676 | 676 | 6.185e-02 | 1.1182 | 5.880e+01 | 5780.29% |
| 17/20 | 676 | 676 | 676 | 1.453e-02 | 0.9525 | 6.147e+02 | 61371.65% |
| 16/20 | 676 | 676 | 676 | 1.833e-02 | 1.2187 | 2.986e+02 | 29759.53% |
| 14/15 | 676 | 676 | 676 | 2.985e-02 | 1.0356 | 2.909e+02 | 28989.08% |
| 13/15 | 676 | 676 | 676 | 2.913e-02 | 0.8472 | 6.455e+01 | 6354.76% |
| 12/15 | 676 | 676 | 676 | 1.014e-02 | 0.9458 | 2.313e+01 | 2212.61% |
| 11/15 | 676 | 676 | 676 | 8.055e-03 | 0.9092 | 1.368e+01 | 1268.22% |
| 13/14 | 676 | 676 | 676 | 2.305e-02 | 1.0976 | 1.819e+03 | 181817.00% |
| 12/14 | 676 | 676 | 676 | 4.599e-02 | 0.9595 | 1.527e+01 | 1427.23% |
| 11/14 | 676 | 676 | 676 | 1.591e-02 | 1.0660 | 1.004e+02 | 9938.70% |
| 12/13 | 676 | 676 | 676 | 3.380e-02 | 1.0896 | 1.347e+02 | 13370.15% |
| 11/13 | 676 | 676 | 676 | 2.407e-02 | 0.9988 | 1.988e+01 | 1887.53% |
| 11/12 | 676 | 676 | 676 | 8.357e-02 | 1.3689 | 2.996e+02 | 29863.28% |

分批替换在 4 关键工况相对 M10 gap3d 基线的最大影响（batch1/2/3 为累计替换；batch3 即全部 20 对）：

| 批次 | ArI 分数最大绝对Δ(pp) | 最大分数绝对Δ(pp) | 可见谱线最大绝对Δ | 主非弱线最大绝对Δ | 净高态率最大绝对Δ | 4 个关键工况判据全过 |
|---|---|---|---|---|---|---|
| batch1_late_priority | 0.01258 | 0.01258 | 0.0266% | 0.0255% | 0.4163% | 是 |
| batch2_late_remaining | 0.00718 | 0.00718 | 0.0141% | 0.0146% | 0.2378% | 是 |
| batch3_early_band | 0.00680 | 0.00680 | 0.0538% | 0.0262% | 0.2251% | 是 |
| final_all_cross | 0.00680 | 0.00680 | 0.0538% | 0.0262% | 0.2251% | 是 |

- 分批方向：late-band 高 flux 对（优先 19/20、17/18、18/19、16/17 等）先替换，early-band 后替换；逐批贡献均记录于摘要 JSON。完整带/focused 单对最大差异集中于近简并阈值重排对，但最终 CR 总电荷/谱线影响见上表；全部 20 对均已完成完整带替换，M9 遗留跨 n 13,520 对阻塞关闭。

## 4. M10-03 Ar II 3d 缺口、缺失分支审计与尾部闭合变体

### 4.1 主导 3d 缺口态映射与过程重建

- 映射方法：2J-group energy-order continuation of dense 3p4.3d1 121-level structure; 5 states T17/T18/T19/T22/T23 mapped to FAC indices 20/21/23/33/34; research-candidate energy offsets recorded.
- 过程重建：移除 15 电离 + 15 TBR，新增 25 电离 + 25 TBR；统一阈值 IP=27.636772131 eV；分支和与密集总计最大相对差 0.596%；TBR 回算误差 0.0e+00。

| 状态 | 配置 | 2J | 模型能量(eV) | FAC 索引 | FAC 2J | FAC 能量(eV) | 模型−FAC(eV) |
|---|---|---|---|---|---|---|---|
| ArII:T17 | 3s2.3p4.(3P).3d | 1 | 18.2540 | 20 | 1 | 17.8154 | +0.4385 |
| ArII:T18 | 3s2.3p4.(3P).3d | 3 | 18.2881 | 21 | 3 | 17.8628 | +0.4253 |
| ArII:T19 | 3s2.3p4.(3P).3d | 5 | 18.3343 | 23 | 5 | 18.0323 | +0.3019 |
| ArII:T22 | 3s2.3p4.(1D).3d | 9 | 19.1161 | 33 | 9 | 18.7705 | +0.3456 |
| ArII:T23 | 3s2.3p4.(1D).3d | 7 | 19.1189 | 34 | 7 | 18.7912 | +0.3276 |

- 缺失分支披露：5 条（ArII:T22->ArIII:T02, ArII:T22->ArIII:T03, ArII:T22->ArIII:T05, ArII:T23->ArIII:T03, ArII:T23->ArIII:T05）在 dense.cir 无速率块，保留为显式零值分支及配对零 TBR，不解释为正速率；其余 20/25 分支为正。
- 剩余缺口：9 个（T03 + 8 个 AKD87 4d/5s），Te1.5/ne1e17 通量 1.015e+09 m^-3 s^-1，占全部 Ar II 电离通量 0.0051%（M9 为 7.17%）。

### 4.2 高 n / 高 l 尾部真正闭合变体与缺失分支审计

- 缺失分支审计：M9 9 条 + M10 3d 5 条；冻结 M10 模型中零值电离过程 14 条已逐条核对，显式保留并披露。

| 尾部变体 | 每母态有效 2 eV 系数(m^3/s) | T 幂律指数 | 新增过程数 | ArI 最大绝对Δ(pp) | 最大分数绝对Δ(pp) | 可见最大绝对Δ | 12 工况判据全过 |
|---|---|---|---|---|---|---|---|
| tail_n20plus | 3.4175e-21 | -0.873 | 54 | 1.45e-01 | 1.45e-01 | 7.01e-03 | 是 |
| tail_n20plus_highl | 4.2085e-21 | -0.873 | 54 | 1.78e-01 | 1.78e-01 | 8.61e-03 | 是 |

- 变体方法：Controlled empirical tail variant: rates from M9 AKD-97 n=10..19 power-law extrapolation (n>20) and optional high-l missing estimate; T scaling fitted to AKD-97 tier15 1.5/2/3 eV; distributed by degeneracy over explicit n=20 s/p/d target levels from ArII:T01/T02; not state-resolved measured rates.
- 这是过程级闭合变体对照（实际加入/求解复合通道），不是只给外推百分比；因 n>20 在受控 sink 代理中实现，明确不作为态分辨测量尾部，也未写入 M10 冻结主模型。每个基态母态精细结构态（T01/T02）各施加一次有效每母态系数，新增过程系数原始和为 2× 每母态系数（表中列每母态有效系数）。

## 5. M10-04 最终验收：同源截断、尾部敏感性与统一瞬态

冻结模型：`outputs/akd01-akd07/runs/crv13_m10_spd_cross_fullband-7d9ceeda6437/M10E20_final_dataset.json`（SHA-256 `f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac`）；原 12 工况逐项同源截断判定（A=C10→E15，B=E15→E20；PASS 需 A、B 与求解器守恒同时通过）：

| 工况 | A 通过 | B 通过 | 截断最大分数差(pp) | 截断可见最大绝对Δ | 截断主非弱线最大绝对Δ | 截断净高态率最大绝对Δ | 域判定 |
|---|---|---|---|---|---|---|---|
| fixed_Te1_ne1e+16 | 否 | 否 | 0.0497 | 4.474% | 2.968% | 39.916% | **限制**（net_high_effective_rate_change_le_10pct） |
| fixed_Te1_ne1e+17 | 否 | 否 | 0.2446 | 3.549% | 2.827% | 953.130% | **限制**（net_high_effective_rate_change_le_10pct） |
| fixed_Te1_ne1e+18 | 是 | 是 | 0.8908 | 6.878% | 2.674% | 3.026% | **PASS（有限域）** |
| fixed_Te1.5_ne1e+16 | 否 | 否 | 3.8024 | 5.568% | 5.289% | 31.905% | **限制**（charge_fraction_max_change_pp_le_2, net_high_effective_rate_change_le_10pct） |
| fixed_Te1.5_ne1e+17 | 否 | 否 | 10.6037 | 10.997% | 24.118% | 370.405% | **限制**（charge_fraction_max_change_pp_le_2, main_nonweak_line_change_le_10pct, net_high_effective_rate_change_le_10pct, visible_NIR_radiance_relative_change_le_10pct） |
| fixed_Te1.5_ne1e+18 | 否 | 否 | 2.6849 | 6.033% | 20.119% | 3.650% | **限制**（charge_fraction_max_change_pp_le_2, main_nonweak_line_change_le_10pct） |
| fixed_Te2_ne1e+16 | 否 | 否 | 0.7920 | 2.049% | 8.560% | 20.428% | **限制**（net_high_effective_rate_change_le_10pct） |
| fixed_Te2_ne1e+17 | 否 | 否 | 1.6888 | 1.968% | 26.511% | 234.621% | **限制**（main_nonweak_line_change_le_10pct, net_high_effective_rate_change_le_10pct） |
| fixed_Te2_ne1e+18 | 是 | 是 | 0.2260 | 0.243% | 0.229% | 5.923% | **PASS（有限域）** |
| quasineutral_Te1 | 是 | 是 | 0.0091 | 9.957% | 7.916% | 8.893% | **PASS（有限域）** |
| quasineutral_Te1.5 | 否 | 否 | 3.3257 | 2.561% | 19.033% | 4.900% | **限制**（charge_fraction_max_change_pp_le_2, main_nonweak_line_change_le_10pct） |
| quasineutral_Te2 | 是 | 是 | 0.2190 | 0.263% | 0.520% | 5.690% | **PASS（有限域）** |

- 有限域：**4/12 工况 PASS**（fixed_Te1_ne1e+18, fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te2）；其余 8 个工况仅作受限扫描结果并返回同源截断观测差异。M10 相对 M9 的物理更新在 12 工况判据通过 12/12（最大电荷变化 0.42298 pp）；该比较单列为物理更新审计，不参与适用域判定。
- 净通量相消单列：M10 vs M9 的 `net_high_flux_abs_delta_m-3_s-1` 绝对值范围 2.157e+07–8.262e+14 m^-3 s^-1，`net_high_flux_delta_over_gross_exchange` 范围 9.408e-08–9.674e-04。

### 5.1 离网格与扫描工况（探索性，非主域登记）

| 工况 | 模式 | Te(eV) | 设定 ne | 结果 ne(m^-3) | ArI | ArII | 可见亮度(W m^-2 sr^-1) | 残差/非负/粒子 |
|---|---|---|---|---|---|---|---|---|
| offgrid_Te1p25_ne1e17 | fixed_ne | 1.25 | 1.0e+17 | 1.000e+17 | 0.90077 | 0.09923 | 2.6034e-04 | 是/是/是 |
| offgrid_Te1p75_ne1e17 | fixed_ne | 1.75 | 1.0e+17 | 1.000e+17 | 0.18332 | 0.81356 | 2.9201e-03 | 是/是/是 |
| offgrid_Te2p25_ne1e17 | fixed_ne | 2.25 | 1.0e+17 | 1.000e+17 | 0.01764 | 0.84877 | 1.5826e-02 | 是/是/是 |
| scan_Te1p5_ne3e16 | fixed_ne | 1.5 | 3.0e+16 | 3.000e+16 | 0.63116 | 0.36876 | 4.3818e-04 | 是/是/是 |
| scan_Te1p5_ne3e17 | fixed_ne | 1.5 | 3.0e+17 | 3.000e+17 | 0.32351 | 0.67628 | 2.9935e-03 | 是/是/是 |
| offgrid_quasineutral_Te1p75 | quasineutral | 1.75 | 准中性 | 9.605e+17 | 0.04494 | 0.94963 | 3.4384e-02 | 是/是/是 |


### 5.2 瞬态：独立 BDF + 增广积分、矩阵指数交叉核验、质量守恒与 LOS

| 初始化 | 网格 | 初始 ArI | 末态 ArI(BDF) | 稳态 ArI | 1% 弛豫时间(s) | 时间积分全谱(J m^-2 sr^-1) | 时间积分可见(J m^-2 sr^-1) | BDF 质量误差 | expm 积分相对差 | expm 投影质量误差 |
|---|---|---|---|---|---|---|---|---|---|---|
| ground | 粗网格 21 | 1.000000 | 0.507464 | 0.507463 | 2.9243e+01 | 1.7192e+00 | 1.3124e-01 | 1.05e-10 | 8.46e-05 | 3.84e-16 |
| ground | 细网格 41 | 1.000000 | 0.507464 | 0.507463 | 2.9233e+01 | 1.7192e+00 | 1.3124e-01 | 1.05e-10 | 8.46e-05 | 5.12e-16 |
| ground | 网格/独立核验 |  |  |  | Δrelax=1.026e-02 |  |  | BDF质量=1.05e-10 | expm积分Δ=8.46e-05 | 最终-稳态=8.23e-07 |
| metastable_20pct_4s | 粗网格 21 | 1.000000 | 0.507464 | 0.507463 | 2.9243e+01 | 1.7208e+00 | 1.3129e-01 | 2.80e-11 | 8.45e-05 | 3.84e-16 |
| metastable_20pct_4s | 细网格 41 | 1.000000 | 0.507464 | 0.507463 | 2.9233e+01 | 1.7208e+00 | 1.3129e-01 | 2.80e-11 | 8.45e-05 | 3.84e-16 |
| metastable_20pct_4s | 网格/独立核验 |  |  |  | Δrelax=1.026e-02 |  |  | BDF质量=2.80e-11 | expm积分Δ=8.45e-05 | 最终-稳态=8.33e-07 |

- LOS=0.05 m 下：稳态可见亮度 1.2535e-03 W m^-2 sr^-1；LOS 线性比 2.000000000000；验收稳态指标与求解布居相对差 0.00e+00；瞬态稳态与稳态指标相对差 0.00e+00；梯形网格积分诊断相对差（不作主值）1.093%（ground）。

## 6. M10-05 注册、隔离恢复、统一调用与有限域登记

- 模型：`crv13_m10_explicit_560`，role=`explicit_research_candidate`，560 态（ArI 510 = 低态 15 + 显式高态 490 + 超能级 5，ArII 45，ArIII 5），260,071 过程；稳定副本 `outputs/crv13_m10_release/M10E20_explicit_560_dataset.json`，溯源 `outputs/crv13_m10_release/M10E20_explicit_560_provenance.csv`，SHA-256 `f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac`（466,241,028 + 35,340,740 字节）。
- 注册：`configs/models/cr_model_registry_v1.0.0.json`（research_only=true，production_admission=false，无 dataset_path）与 `configs/models/cr_data_manifest_v1.0.0.json`（canonical_relpath `crv13_m10_explicit_560/dataset.json`，local_only=true，local_copy_to_explicit_asset_root）；默认检查保持 `crv12_306state`（KEEP_CR_V1_2_AS_DEFAULT_REFERENCE）。
- 隔离恢复：SHA-256 `f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac`，explicit_asset_root=true，restore_mode=`local_copy_only`；恢复命令：`python -c "from arspectwin.simulate.cr_model_registry import restore_model_asset; print(restore_model_asset('crv13_m10_explicit_560', '<isolated_root>'))"`；统一调用：`python -m scripts.crv1_run --model-id crv13_m10_explicit_560 --asset-root <isolated_root> --mode fixed_ne --te 2.0 --ne 1e18 --los-m 0.05 --out m10_result.json`。系统临时目录跨目录恢复验证：`sha256=f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac`、explicit_asset_root=true、population_count=560、残差通过=是。
- 有限域工况：fixed_Te1_ne1e+18, fixed_Te2_ne1e+18, quasineutral_Te1, quasineutral_Te2；受限工况：fixed_Te1_ne1e+16, fixed_Te1_ne1e+17, fixed_Te1.5_ne1e+16, fixed_Te1.5_ne1e+17, fixed_Te1.5_ne1e+18, fixed_Te2_ne1e+16, fixed_Te2_ne1e+17, quasineutral_Te1.5。

| 示例 | 模式 | Te(eV) | LOS(m) | ArI | ArII | 可见亮度(W m^-2 sr^-1) | applicability_status | 主域内 | 有截断观测差异 | 全矩阵残差 | 残差通过 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| finite_domain_primary | fixed_ne | 2 | 0.05 | 0.01299 | 0.94210 | 1.1399e-01 | PRIMARY_APPLICABILITY_DOMAIN_CONVERGED | 是 | 否 | 4.25e-22 | 是 |
| finite_domain_primary_los_2x | fixed_ne | 2 | 0.1 | 0.01299 | 0.94210 | 2.2798e-01 | PRIMARY_APPLICABILITY_DOMAIN_CONVERGED | 是 | 否 | 4.25e-22 | 是 |
| restricted_scanned_with_error_bounds | fixed_ne | 1.5 | 0.05 | 0.50746 | 0.49241 | 1.2535e-03 | SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS | 否 | 是 | 9.61e-22 | 是 |
| offgrid_exploratory | fixed_ne | 1.75 | 0.05 | 0.18332 | 0.81356 | 2.9201e-03 | OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED | 否 | 否 | 2.53e-21 | 是 |

- 统一入口无 silent fallback：显式 `--model-id crv13_m10_explicit_560 --asset-root <isolated_root>` 解析该资产 SHA；受限/离网格工况仍可运行并返回明确状态与误差/探索性标记；默认为 `crv12_306state`。

## 7. 剩余阻塞：来源、影响与最小下一步

| 阻塞 | 物理来源 | 影响量级 | 最小下一步 |
|---|---|---|---|
| T03 + 8 个 AKD87 4d/5s Ar II 电离缺口态 | T03 探针能级/阈值不匹配；AKD87 4d/5s 项身份与 FAC 映射待核实 | Te1.5/ne1e17 剩余通量份额 0.0051%（已闭合 5 个主导 3d 态） | 逐态核实项身份并构建 FAC CI 探针，优先 4d 主导项，闭合后重建 TBR |
| 经验高 n/高 l RR 尾部与受控 sink 代理 | AKD-97 n>20 为经验幂律；高-l 缺失 7.16% 近似；M10 变体使用 n=20 显式态作为统计权重 sink | 两个尾部变体对 12 工况最大电荷变化 ≤1.78e-01 pp | 获取/生成 n>20 与 n>=10 高-l 态分辨 FAC/ADF09 尾部，替换 sink 代理并做长期收敛审计 |
| DR 最终态分辨数据缺失 | 本地无 ADF09；Arnold 母态总率只约束总和 | M8 B/C 与 M9 D 情景已量化分配敏感性，真实分支仍未知 | 取得态分辨 ADF09 或 FAC DR 分支；保留母态总率守恒验证 |
| 受限 8 个工况与连续参数域 | 同源截断 A/B 仅 4/12 通过；其余 8 个工况受限，6 个离网格点仅探索性 | 受限工况截断最大电荷差可达 10.60 pp；不以离散点推断连续域 | 在受限边界补高保真完整带/全通道数据并逐步缩小截断误差；调用方按 error_bounds 使用 |
| M10 vs M9 物理更新与模型默认升级 | M10 更新跨 n 完整带、3d 缺口与 3d/分支缺失披露；无实验标定 | 物理更新 12 工况判据通过 12/12；仍为理论候选 | 完成独立实验 E4–E6 标定与跨机复现后，再由负责人决定是否升级默认模型 |


## 8. 证据、命令与资产

- 资产清单：122 项、515,310,280 字节，隔离恢复 SHA-256 全部一致（PASS_RESEARCH_CANDIDATE）；类别计数 {'core_cli_metric': 2, 'cr_dataset_m10_release': 1, 'cr_dataset_m10_release_provenance': 1, 'fac_input_script': 9, 'fac_m10_spd_cross_fullband': 80, 'fac_m10_spd_cross_fullband_log': 21, 'registry_manifest': 2, 'test': 1, 'tracked_summary': 5}。
- 生成命令：`python -m scripts.run_crv13_m9_ionization_branch_tbr` → `python -m scripts.run_crv13_m9_spd_internal_priority` → `python -m scripts.run_crv13_m10_ar2_3d_gap` → `python -m scripts.run_crv13_m10_spd_cross_fullband` → `python -m scripts.run_crv13_m10_tail_variants` → `python -m scripts.run_crv13_m10_acceptance` → `python -m scripts.run_crv13_m10_release`；资产清单：`python -m scripts.run_crv13_m10_assets`；报告渲染：`python -m scripts.render_crv13_m10_report`。
- 证据：`docs/CRV13_M10_AR2_3D_GAP_SUMMARY.json`、`docs/CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json`、`docs/CRV13_M10_TAIL_VARIANTS_SUMMARY.json`、`docs/CRV13_M10_ACCEPTANCE_SUMMARY.json`、`docs/CRV13_M10_RELEASE_SUMMARY.json`、`docs/CRV13_M10_ASSET_MANIFEST.json`。
- 科学边界：全部为理论计算研究候选，不构成实验验证；M10 为显式可选研究候选，默认保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`），不宣称 v1.3 收敛或生产准入。
