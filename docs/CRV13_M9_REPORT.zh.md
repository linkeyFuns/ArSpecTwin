# ArSpecTwin CR v1.3 M9 Ar I / Ar II 闭合可用版研究报告

日期：2026-12-27｜分支：`codex/crv13-m9-cr-closure-usable`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）

## 1. 结论摘要

- M9-01 堆叠阻塞收口：#70 本地资产依赖已从便携测试拆分（`local_processed_data` 标记，缺本地模型实际验收失败而非默认通过）；#69 约化丢失通量去掉额外简并度/组重复加权后重算，关键工况丢失份额为 ne1e16 0.036%、ne1e17 0.104%、ne1e18 0.271%、准中性 0.241%；M7 速率差字段单位为 s^-1（`delta_frequency_s-1_at_Te1p5`），报告与测试同步。#68 历史混杂比较不再作为主证据，改由 M7 同源裁剪公平段与 M9 同源裁剪 A/B 段覆盖（见第 5 节）。
- M9-02 高态碰撞重算：对 M7 新增 16,770 对 s/p/d 内部碰撞（33,540 条方向过程）在 Te=1.5 eV、ne=10^17 m^-3 按布居×速率通量排序，前 20 条占总通量 8.635%；对其中同 n 的 3,250 对（6,500 过程）全部采用 131 能级完整带 FAC 结果（n=17..20 新算，n=11..16 复用 M7 完整带输出），并与 focused 结构逐对比较（共同基组身份、独立积分、真实 FAC 阈值记录），用完整带结果替换生成 M9 统一显式模型（560 态/260,051 过程，SHA-256 `f1d190bb88d346722b7d862418c4d3f503e777c5ae3851c10a227c206b5e8dcd`）。相对分支电离前置模型关键工况最大电荷分数差 0.03347 pp，全部 2 pp/10% 判据通过；而同 n 完整带/focused 单对速率比中位数约 0.997–1.199、最大可达 7e2–1.9e8（集中于近简并阈值敏感对），表明单对结构敏感但当前 CR 总影响受控。跨 n 的 13,520 对仍为 focused 结构，仅排序未完整带重算，列入剩余阻塞。
- M9-03 跨电荷闭环：将 M8 已闭合的 21 个 Ar II 态按 FAC 密网格 Ar III 3p4 五个终态（2J+能量序对应 ArIII:T01..T05）显式分支电离，新增 105 条电离与 105 条统一阈值（χ = IP(Ar II ground) − E(Ar II state) + E(Ar III final)，IP=27.636772 eV，spread 2.84e-14 eV）TBR，替换 63+63 条（分支 TBR 回算误差 0.0e+00，基线 TBR 回算 2.04e-09）；其中 9/105 条 state→final 分支在 dense.cir 无速率块（ArII:T24/T27/T28/T34 子集），作为显式零值分支/TBR 保留以维持五终态索引并已披露（仅 96/105 为正），五分支和与 M8 三分支总和最大相对差 1.40%（分别对数插值所致，已逐态记录）；相对 M8 最大电荷分数变化 2.43e-08 pp，四关键工况判据全过。高 n RR 尾部改由 AKD-97 n=10..19 壳层幂律拟合（n10–19 斜率 -1.962，n15–19 -1.871）外推 n=21..30 经验尾部 3.4175e-21 m^3/s @2 eV（占 tier15 0.686%，拟合窗相对半宽 3.94%；高-l 缺失估计 7.16%），M8 聚焦尾部保留为带阈值畸变 caveat 的探索值，均不写入 CR 模型。剩余 14 个 Ar II 电离缺口态在 Te1.5/ne1e17 的通量份额为 7.166%（显式报告，不置零）；43 个激发 Ar II 复合母态给出 Kramers-like 通量上界，总上界/基态 RR 通量比 1.247e-06，明确为上界而非态分辨速率；本地无态分辨 ADF09（`adf09_local_state_resolved_data_present=false`），保留 Arnold 母态总率约束与 M8 B/C 终态分配敏感性，并在最终 M9 模型上追加 D（490 个显式高 ArI 态统计分配、总 DR 通量守恒 ≤1e-12，关键工况最大电荷变化 0.169 pp，全部判据通过）。
- M9-04 全工况验收：M9 唯一显式基线对原 12 工况全部求解（求解器全接受：是），按冻结 2 pp/10% 预算相对 M8E20 的有限域逐项通过 **12/12**，未通过 0/12（逐项 PASS/FAIL 表见第 5 节）；公平同源裁剪 A（C10→E15）通过 4/12、B（E15→E20）通过 4/12。补算 6 个离网格/扫描工况；基态与 20% 亚稳态初始化的瞬态时间步长（21 vs 41 点）收敛检查通过；全矩阵残差、非负性、粒子数守恒、准中性电荷守恒、TBR 总通量与主要谱线/可见波段绝对亮度均随结果返回。仅扫描工况内可证实者为有限域理论候选，未证明工况在统一入口标注为非主域/探索性状态，不由离散通过点推断连续域。
- M9-05 可用版本交付：通过既有模型注册与统一入口 `crv1_run` 提供可显式选择的 `crv13_m9_explicit_560`（role=`explicit_research_candidate`，560 态，510 Ar I = 15 低态 + 490 显式高态 + 5 超能级，45 Ar II，5 Ar III 边界；SHA-256 `f1d190bb88d346722b7d862418c4d3f503e777c5ae3851c10a227c206b5e8dcd`），资产清单登记本地模型/过程溯源 CSV、重建命令与隔离恢复命令；隔离目录恢复后 3 个端到端统一入口示例（Te=1.5/ne=1e17、Te=2/ne=1e17、准中性 Te=1.5）均实际加载模型并输出 560 态布居、价态分数、主要谱线与可见 300–900 nm 绝对亮度，全部使用 `explicit_asset_root` 且无 silent fallback。默认参考模型保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`），不为升级默认模型，不宣称 v1.3 全量收敛；全部结果为理论计算研究候选，不构成实验验证。

## 2. M9-01 堆叠阻塞收口与历史比较替换

- #70 本地资产依赖：`tests/test_crv13_m8_closure.py` 的便携测试只断言已入库摘要不变量；本地模型/资产哈希校验移至 `@pytest.mark.local_processed_data`，缺本地模型时该本地验收显式失败而不是跳过/默认通过。
- #69 显式通量重复加权：约化丢失通量按实际粒子通量 `flux` 加权，删去额外 statistical weight/group 权重；M7 约化验证摘要已重算，M7 报告的丢失份额同步更新。M7 速率变化字段统一为频率单位 s^-1，不再标注 m^3/s。
- #68 历史混杂比较：M7 已建立同源裁剪公平段（M7C10→M7E15、M7E15→M7E20）；M9 进一步以同一最终 M9 模型裁剪 C10/E15 形成同源公平 A/B 段，逐工况替代早期跨代混杂对比。冻结的 CR v1.2、M2–M8 模型与摘要未改写。

## 3. M9-02 高态 s/p/d 内部碰撞全文带替换与排序

排序条件：Te=1.5 eV、ne=10^17 m^-3、总 Ar 密度 10^18 m^-3；s/p/d 内部方向过程 33,540 条，总通量 1.3515e+19 m^-3 s^-1，前 20 条占 8.635%。前 10 条过程如下：

| 过程 | 类型 | n 变化 | 同 n | 能隙(eV) | Te1.5/ne1e17 速率(s^-1) | 通量(m^-3 s^-1) |
|---|---|---|---|---|---|---|
| crv13_m7_fac_excitation:ArI:CRV13_20p_tj6_r0->ArI:CRV13_19d_tj8_r0 | excitation | 20->19 | 否 | 1.0675e-03 | 2.717e+09 | 8.8130e+16 |
| crv13_m7_fac_deexcitation:ArI:CRV13_19d_tj8_r0->ArI:CRV13_20p_tj6_r0 | deexcitation | 19->20 | 否 | -1.0675e-03 | 2.115e+09 | 8.7163e+16 |
| crv13_m7_fac_excitation:ArI:CRV13_18p_tj6_r0->ArI:CRV13_17d_tj8_r0 | excitation | 18->17 | 否 | 1.5431e-03 | 1.801e+09 | 6.6600e+16 |
| crv13_m7_fac_deexcitation:ArI:CRV13_17d_tj8_r0->ArI:CRV13_18p_tj6_r0 | deexcitation | 17->18 | 否 | -1.5431e-03 | 1.403e+09 | 6.5084e+16 |
| crv13_m7_fac_excitation:ArI:CRV13_19p_tj6_r0->ArI:CRV13_18d_tj8_r0 | excitation | 19->18 | 否 | 1.2646e-03 | 1.801e+09 | 6.2150e+16 |
| crv13_m7_fac_deexcitation:ArI:CRV13_18d_tj8_r0->ArI:CRV13_19p_tj6_r0 | deexcitation | 18->19 | 否 | -1.2646e-03 | 1.402e+09 | 6.0571e+16 |
| crv13_m7_fac_excitation:ArI:CRV13_20p_tj4_r0->ArI:CRV13_19d_tj6_r0 | excitation | 20->19 | 否 | 9.9680e-04 | 2.589e+09 | 5.9519e+16 |
| crv13_m7_fac_deexcitation:ArI:CRV13_19d_tj6_r0->ArI:CRV13_20p_tj4_r0 | deexcitation | 19->20 | 否 | -9.9680e-04 | 1.851e+09 | 5.8934e+16 |
| crv13_m7_fac_excitation:ArI:CRV13_17p_tj6_r0->ArI:CRV13_16d_tj8_r0 | excitation | 17->16 | 否 | 1.8799e-03 | 1.440e+09 | 5.7376e+16 |
| crv13_m7_fac_deexcitation:ArI:CRV13_16d_tj8_r0->ArI:CRV13_17p_tj6_r0 | deexcitation | 16->17 | 否 | -1.8799e-03 | 1.122e+09 | 5.6048e+16 |

完整带 131 能级结构（n=11..15 复用 band0、n=16..20 复用/新算 band1；n=17..20 为本轮新算，n=11..16 复用同源 M7 完整带输出；FAC `CETable(GROUPS,GROUPS)`）对同 n 3 组 s/p/d 的 325 对逐对积分，与 M7 focused 结构比较（公共基组身份、J=0 歧义记录、打印速率回算）：

| 同 n 壳层 | 公共对数 | 完整/focused 最小比值 | 中位比值 | 最大比值 |
|---|---|---|---|---|
| n=11 | 325 | 1.4405e-01 | 1.1990 | 7.453e+02 |
| n=12 | 325 | 1.6484e-01 | 0.9967 | 4.327e+02 |
| n=13 | 325 | 1.4016e-01 | 1.0278 | 1.234e+02 |
| n=14 | 325 | 1.1990e-01 | 1.0930 | 6.480e+02 |
| n=15 | 325 | 2.0200e-02 | 1.0053 | 3.082e+03 |
| n=16 | 325 | 1.7729e-01 | 1.1805 | 2.002e+02 |
| n=17 | 325 | 6.4520e-02 | 0.9965 | 7.524e+01 |
| n=18 | 325 | 2.3621e-01 | 1.0582 | 7.337e+02 |
| n=19 | 325 | 7.3259e-03 | 1.0015 | 1.859e+08 |
| n=20 | 325 | 3.3832e-04 | 1.0264 | 4.740e+05 |

| 工况 | ArI Δ(pp) | 最大分数差(pp) | 可见谱线Δ | 主非弱线Δ | 净高态率Δ | 判据 |
|---|---|---|---|---|---|---|
| fixed_Te1.5_ne1e+17 | -0.03347 | 0.03347 | 0.02475% | 0.06801% | 1.12135% | 是 |
| fixed_Te1.5_ne1e+18 | -0.00305 | 0.00305 | 0.00070% | 0.02500% | 0.00444% | 是 |
| quasineutral_Te1.5 | -0.00461 | 0.00461 | 0.00393% | 0.02491% | 0.00727% | 是 |

- 过程重建：移除 M7 focused 同 n 过程 6500 条、加入完整带过程 6500 条，最终 560 态/260,051 过程；模型位于 `outputs/akd01-akd07/runs/crv13_m9_spd_internal-41193131cdd7/M9E20_fullband_within_dataset.json`。
- 阈值与方向：逐对记录 FAC 真实阈值与模型能隙对比；完整带/focused 比值大者集中在近简并阈值重排对，但整体 CR 电荷分数变化 <0.05 pp，方向贡献已记录在摘要 JSON。跨 n 13,520 对未做完整带重算，是本轮明确未闭合项。

## 4. M9-03 分支电离、TBR 重建、RR 尾部与复合缺口

### 4.1 Ar II → Ar III 五终态分支电离与统一 TBR

- 21 个闭合 Ar II 态 × 5 个 Ar III 3p4 终态 = 105 条电离分支；映射按 2J 分组与能量序唯一确定，能量差逐行记录（`final_state_mapping`）。
- dense.cir 缺失分支块：9 条（ArII:T24->ArIII:T03, ArII:T24->ArIII:T05, ArII:T27->ArIII:T02, ArII:T27->ArIII:T03, ArII:T27->ArIII:T05, ArII:T28->ArIII:T03, ArII:T28->ArIII:T05, ArII:T34->ArIII:T03, ArII:T34->ArIII:T05）在 FAC 中无速率块，保留为显式零值分支及配对零 TBR 以维持五终态结构，已明确披露并附注，不解释为计算得到的正速率；其余 96 条分支均为正。
- 分支总率与 M8 对比：五分支和与 M8 三分支总和最大相对差 1.400%（各态记录：ArII:T33=1.40%, ArII:T21=1.15%, ArII:T20=1.02%, ArII:T31=0.21%），源于 M8 对总率插值而 M9 对逐终态分支分别对数插值；检查使用 5% 相对容差，不再使用失效的绝对容差。
- 统一阈值：chi = IP(Ar II ground) - E(Ar II state) + E(Ar III final state)；Ar II ground IP=27.636772131 eV，基线 TBR 往返最大相对误差 2.04e-09，新分支 TBR 往返误差 0.0e+00。
- 相对 M8 的关键工况影响：最大电荷分数差 2.43e-08 pp、可见谱线相对变化 ≤0.00000002%，四关键工况判据全过；前置分支模型 b0a91dbd600eb1662377fd023f9ed072a6f7405d1cb04260b53ab93def96c9c3（560 态/260,051 过程）。

| 模型 Ar III 终态 | 2J | 模型能量(eV) | FAC 指数 | FAC 能量(eV) | 模型−FAC(eV) |
|---|---|---|---|---|---|
| ArIII:T03 | 0 | 0.1947 | 114 | 26.7229 | -26.5282 |
| ArIII:T05 | 0 | 4.1244 | 120 | 31.1985 | -27.0740 |
| ArIII:T02 | 2 | 0.1379 | 113 | 26.6239 | -26.4860 |
| ArIII:T01 | 4 | 0.0000 | 112 | 26.4970 | -26.4970 |
| ArIII:T04 | 4 | 1.7370 | 119 | 28.4065 | -26.6695 |

### 4.2 高 n RR 尾部（经验外推，不并入模型）

- AKD-97 n=10..19 壳层（s/p/d+f/g 有效正块）幂律拟合：n10–19 斜率 -1.9623（10 点），n15–19 斜率 -1.8714；预测 n=21..30 尾部 3.4175e-21 m^3/s @2 eV，拟合窗相对半宽 3.94%，占 AKD-97 tier15 总率 4.9792e-19 的 0.686%。
- 高-l 缺失：AKD-97 仅 n≤9 含 f/g/h/i，按 tier15 l 壳层比估计 n10–19 缺失约 7.16%（7.909e-22 m^3/s @2 eV，显式近似并带因子 2 不确定度）。
- M8 focused FAC n=21..26 尾部 8.3249e-21 m^3/s @2 eV 因阈值畸变仅作探索结构保留；本轮经验尾部与 focused 尾部均未写入 M9 CR 模型。

### 4.3 剩余电离缺口与激发 Ar II 复合母态

- 剩余 14 个 Ar II 电离缺口态（T03 + 5 个高价 3d 项 + 8 个 AKD87 5s/4d）：在 Te1.5/ne1e17 的总电离通量 1.3340e+12 m^-3 s^-1，占全部 Ar II 电离通量 1.8616e+13 的 7.166%；保留场景画像，不伪造零值/速率。
- 43 个激发 Ar II 复合母态：本地无态分辨数据，采用 Kramers-like 缩放给出通量上界（Kramers-like scaling upper bound k_bound = k_ground_total_RR * (g_parent/4) * (IP_ArI/(IP_ArI+E_parent))^3; explicit bound only, not a computed state-resolved RR rate and not entered into CR model.）。上界总通量 3.9372e+10 m^-3 s^-1，为基态 RR 通量 3.1571e+16 的 1.247e-06；仅作为上界，不当作速率也不写入 CR 模型。
- DR 终态：本地无态分辨 ADF09（`adf09_local_state_resolved_data_present=false`），保留 Arnold 母态总率约束；M8 的 B（低 4s）/C（低 4p）统计权重终态情景每母态守恒误差 ≤2.94e-16，关键工况判据全过。M9 在最终模型上追加 D（490 个显式高 ArI 态按统计权重分配、排除超能级），每母态总 DR 通量守恒误差 ≤1e-12，显式标记为反事实分配敏感性而非态分辨速率；关键工况影响见下表。

| DR D 情景工况 | ArI Δ(pp) | 最大分数差(pp) | 可见谱线Δ | 主非弱线Δ | 净高态率Δ | 判据 |
|---|---|---|---|---|---|---|
| fixed_Te1.5_ne1e+17 | -0.07649 | 0.07649 | 0.03117% | 0.15532% | 2.52839% | 是 |
| fixed_Te1.5_ne1e+18 | -0.14340 | 0.14340 | 0.06064% | 0.89052% | 0.20837% | 是 |
| quasineutral_Te1.5 | -0.16884 | 0.16884 | 0.12526% | 0.77958% | 0.26568% | 是 |


## 5. M9-04 全工况稳态、瞬态、光谱与物理守恒验收

统一 M9 显式基线：`outputs/akd01-akd07/runs/crv13_m9_spd_internal-41193131cdd7/M9E20_fullband_within_dataset.json`（SHA-256 `f1d190bb88d346722b7d862418c4d3f503e777c5ae3851c10a227c206b5e8dcd`）；参考模型 M8E20 与同源裁剪 M9C10/M9E15 由同一基线生成。预算冻结为 2 个百分点/10%，不调整阈值。

### 5.1 原始 12 工况相对 M8E20 逐项 PASS/FAIL（M9 收敛判据与求解器接收同时满足才算 PASS）

| 工况 | 模式 | Te(eV) | ne(m^-3) | ArI Δ(pp) | 最大分数差(pp) | 可见Δ | 主非弱线Δ | 净高态率Δ | 残差/非负/粒子/电荷 | 判定 |
|---|---|---|---|---|---|---|---|---|---|---|
| fixed_Te1_ne1e+16 | fixed_ne | 1 | 1e+16 | -0.0002 | 0.0002 | 0.011% | 0.013% | 0.250% | 是/是/是/n/a | **PASS** |
| fixed_Te1_ne1e+17 | fixed_ne | 1 | 1e+17 | -0.0008 | 0.0008 | 0.017% | 0.008% | 0.483% | 是/是/是/n/a | **PASS** |
| fixed_Te1_ne1e+18 | fixed_ne | 1 | 1e+18 | -0.0009 | 0.0009 | 0.008% | 0.005% | 0.004% | 是/是/是/n/a | **PASS** |
| fixed_Te1.5_ne1e+16 | fixed_ne | 1.5 | 1e+16 | -0.0184 | 0.0184 | 0.010% | 0.050% | 0.186% | 是/是/是/n/a | **PASS** |
| fixed_Te1.5_ne1e+17 | fixed_ne | 1.5 | 1e+17 | -0.0335 | 0.0335 | 0.025% | 0.068% | 1.121% | 是/是/是/n/a | **PASS** |
| fixed_Te1.5_ne1e+18 | fixed_ne | 1.5 | 1e+18 | -0.0030 | 0.0030 | 0.001% | 0.025% | 0.004% | 是/是/是/n/a | **PASS** |
| fixed_Te2_ne1e+16 | fixed_ne | 2 | 1e+16 | -0.0030 | 0.0030 | 0.001% | 0.038% | 0.087% | 是/是/是/n/a | **PASS** |
| fixed_Te2_ne1e+17 | fixed_ne | 2 | 1e+17 | -0.0051 | 0.0051 | 0.005% | 0.128% | 1.100% | 是/是/是/n/a | **PASS** |
| fixed_Te2_ne1e+18 | fixed_ne | 2 | 1e+18 | +0.0000 | 0.0000 | 0.000% | 0.000% | 0.000% | 是/是/是/n/a | **PASS** |
| quasineutral_Te1 | quasineutral | 1 | 准中性 | -0.0000 | 0.0000 | 0.011% | 0.025% | 0.025% | 是/是/是/是 | **PASS** |
| quasineutral_Te1.5 | quasineutral | 1.5 | 准中性 | -0.0046 | 0.0046 | 0.004% | 0.025% | 0.007% | 是/是/是/是 | **PASS** |
| quasineutral_Te2 | quasineutral | 2 | 准中性 | +0.0000 | 0.0000 | 0.000% | 0.000% | 0.000% | 是/是/是/是 | **PASS** |

- 求解器接受：全矩阵归一残差、非负性、粒子数守恒与准中性电荷守恒均逐工况返回；12 工况合计 PASS 12、FAIL 0。
- 净通量相消与绝对误差单列：`net_high_flux_abs_delta_m-3_s-1` 逐工况绝对值范围 3.461e+07–3.057e+13 m^-3 s^-1，`net_high_flux_delta_over_gross_exchange` 范围 2.858e-08–6.867e-04；相对变化与净通量绝对误差分列，不用相对量掩盖相消。
- 公平同源裁剪：A（M9C10→M9E15）通过 4/12，失败判据 {'fixed_Te1_ne1e+16': ['net_high_effective_rate_change_le_10pct'], 'fixed_Te1_ne1e+17': ['net_high_effective_rate_change_le_10pct'], 'fixed_Te1.5_ne1e+16': ['charge_fraction_max_change_pp_le_2', 'net_high_effective_rate_change_le_10pct'], 'fixed_Te1.5_ne1e+17': ['charge_fraction_max_change_pp_le_2', 'main_nonweak_line_change_le_10pct', 'net_high_effective_rate_change_le_10pct'], 'fixed_Te1.5_ne1e+18': ['charge_fraction_max_change_pp_le_2', 'main_nonweak_line_change_le_10pct'], 'fixed_Te2_ne1e+16': ['net_high_effective_rate_change_le_10pct'], 'fixed_Te2_ne1e+17': ['main_nonweak_line_change_le_10pct', 'net_high_effective_rate_change_le_10pct'], 'quasineutral_Te1.5': ['charge_fraction_max_change_pp_le_2', 'main_nonweak_line_change_le_10pct']}；B（M9E15→M9E20）通过 4/12，失败判据 {'fixed_Te1_ne1e+16': ['net_high_effective_rate_change_le_10pct'], 'fixed_Te1_ne1e+17': ['net_high_effective_rate_change_le_10pct'], 'fixed_Te1.5_ne1e+16': ['net_high_effective_rate_change_le_10pct'], 'fixed_Te1.5_ne1e+17': ['charge_fraction_max_change_pp_le_2', 'visible_NIR_radiance_relative_change_le_10pct', 'main_nonweak_line_change_le_10pct', 'net_high_effective_rate_change_le_10pct'], 'fixed_Te1.5_ne1e+18': ['charge_fraction_max_change_pp_le_2', 'main_nonweak_line_change_le_10pct'], 'fixed_Te2_ne1e+16': ['net_high_effective_rate_change_le_10pct'], 'fixed_Te2_ne1e+17': ['main_nonweak_line_change_le_10pct', 'net_high_effective_rate_change_le_10pct'], 'quasineutral_Te1.5': ['charge_fraction_max_change_pp_le_2', 'main_nonweak_line_change_le_10pct']}；M9 vs M8 通过 12/12。

### 5.2 离网格温度与局部密度扫描

| 工况 | 模式 | Te(eV) | 设定 ne | 结果 ne(m^-3) | ArI 分数 | ArII 分数 | 可见 300–900nm 绝对亮度(W m^-2 sr^-1) | 残差/非负/粒子 |
|---|---|---|---|---|---|---|---|---|
| offgrid_Te1p25_ne1e17 | fixed_ne | 1.25 | 1.0e+17 | 1.000e+17 | 0.90079 | 0.09921 | 2.6036e-04 | 是/是/是 |
| offgrid_Te1p75_ne1e17 | fixed_ne | 1.75 | 1.0e+17 | 1.000e+17 | 0.18338 | 0.81368 | 2.9209e-03 | 是/是/是 |
| offgrid_Te2p25_ne1e17 | fixed_ne | 2.25 | 1.0e+17 | 1.000e+17 | 0.01782 | 0.85736 | 1.5983e-02 | 是/是/是 |
| scan_Te1p5_ne3e16 | fixed_ne | 1.5 | 3.0e+16 | 3.000e+16 | 0.63120 | 0.36872 | 4.3830e-04 | 是/是/是 |
| scan_Te1p5_ne3e17 | fixed_ne | 1.5 | 3.0e+17 | 3.000e+17 | 0.32356 | 0.67624 | 2.9937e-03 | 是/是/是 |
| offgrid_quasineutral_Te1p75 | quasineutral | 1.75 | 准中性 | 9.600e+17 | 0.04498 | 0.95008 | 3.4379e-02 | 是/是/是 |


### 5.3 基态/20% 亚稳态初始化瞬态与时间步长收敛

| 初始化 | 时间网格 | 初始 ArI | 末态 ArI | 稳态 ArI | 1% 弛豫时间(s) | 时间积分可见亮度(J m^-2 sr^-1) | 最大质量误差/差异 |
|---|---|---|---|---|---|---|---|
| ground | 粗网格 21 | 1.000000 | 0.507537 | 0.507535 | 2.9243e+01 | 2.6250e+00 | 1.71e-04 |
| ground | 细网格 41 | 1.000000 | 0.507537 | 0.507535 | 2.9233e+01 | 2.6250e+00 | 1.71e-04 |
| ground | 步长差 |  |  |  | 1.026e-02 | Δvis=0.000e+00 | 最终-稳态=1.604e-06 |
| metastable_20pct_4s | 粗网格 21 | 1.000000 | 0.507537 | 0.507535 | 2.9243e+01 | 2.6261e+00 | 1.71e-04 |
| metastable_20pct_4s | 细网格 41 | 1.000000 | 0.507537 | 0.507535 | 2.9233e+01 | 2.6261e+00 | 1.71e-04 |
| metastable_20pct_4s | 步长差 |  |  |  | 1.026e-02 | Δvis=0.000e+00 | 最终-稳态=1.604e-06 |

- 网格梯形积分诊断相对差（不作主值）：ground 1.093%；metastable_20pct_4s 1.103%。

- 瞬态传播采用固定 Te/ne 下 560 态精确矩阵指数；时间积分亮度用 0–100 s 增广矩阵指数精确计算（原始线性传播，质量漂移已记录），21/41 点网格梯形积分仅作诊断而不作为主值；不包含时变驱动/等离子体反馈。时间网格比较覆盖采样、弛豫时间与末态-稳态一致性：弛豫时间差 <5%、精确可见积分相对差 <1e-3、末态-稳态差 <1e-3 全部满足；梯形积分网格差（约 1.1%）作为数值诊断单列。

## 6. M9-05 模型注册、隔离恢复、统一入口与适用域冻结

- 模型：`crv13_m9_explicit_560`，role=`explicit_research_candidate`，560 态（ArI 510 = 低态 15 + 显式高态 490 + 超能级 5，ArII 45，ArIII 5），260,051 过程；本地稳定副本 `outputs/crv13_m9_release/M9E20_explicit_560_dataset.json`，过程溯源 `outputs/crv13_m9_release/M9E20_explicit_560_provenance.csv`，SHA-256 `f1d190bb88d346722b7d862418c4d3f503e777c5ae3851c10a227c206b5e8dcd`（467,132,110 字节 + 溯源 34,852,050 字节）。
- 注册与资产：已写入 `configs/models/cr_model_registry_v1.0.0.json`（`asset_id`、state_roles、source/evidence summary、无本地路径字段、research_only=true、production_admission=false）与 `configs/models/cr_data_manifest_v1.0.0.json`（canonical_relpath `crv13_m9_explicit_560/dataset.json`、本地源 SHA/字节、local_only=true、restore_mode=local_copy_to_explicit_asset_root、重建命令）。默认参考检查：`是`（保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`）。
- 隔离恢复：在隔离目录显式恢复并校验 SHA-256 `f1d190bb88d346722b7d862418c4d3f503e777c5ae3851c10a227c206b5e8dcd`，`explicit_asset_root=true`，恢复模式 `local_copy_only`；恢复命令：`python -c "from arspectwin.simulate.cr_model_registry import restore_model_asset; print(restore_model_asset('crv13_m9_explicit_560', '<isolated_root>'))"`。
- 统一调用：`python -m scripts.crv1_run --model-id crv13_m9_explicit_560 --asset-root <isolated_root> --mode fixed_ne --te 1.5 --ne 1e17 --out m9_result.json`；以下隔离端到端示例均实际加载模型并输出布居/价态分数/谱线/适用域状态：

| 示例 | Te(eV) | 设定 ne | 结果 ne(m^-3) | ArI | ArII | 可见绝对亮度(W m^-2 sr^-1) | 主线数 | 布居数 | 全矩阵残差 | condition_match | applicability | 主域内 | 残差通过 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Te1p5_ne1e17 | 1.5 | 1e+17 | 1.000e+17 | 0.50754 | 0.49235 | 1.2537e-03 | 10 | 560 | 7.95e-22 | MATCHED_STRUCTURED_CONDITION | PRIMARY_APPLICABILITY_DOMAIN_CONVERGED | 是 | 是 |
| Te2_ne1e17 | 2 | 1e+17 | 1.000e+17 | 0.05516 | 0.91669 | 7.4088e-03 | 10 | 560 | 2.02e-22 | MATCHED_STRUCTURED_CONDITION | PRIMARY_APPLICABILITY_DOMAIN_CONVERGED | 是 | 是 |
| quasineutral_Te1p5 | 1.5 | 准中性 | 8.223e+17 | 0.17799 | 0.82172 | 7.2528e-03 | 10 | 560 | 1.34e-21 | MATCHED_STRUCTURED_CONDITION | PRIMARY_APPLICABILITY_DOMAIN_CONVERGED | 是 | 是 |

适用域冻结（仅扫描 12 工况中的可证实逐项结果；未列出的连续域为探索性/非主域状态）：

| 工况 | 有限域通过 | ArI Δ(pp) | 最大分数差(pp) | 可见Δ | 净高态率Δ |
|---|---|---|---|---|---|
| fixed_Te1_ne1e+16 | 是 | -0.0002 | 0.0002 | 0.011% | 0.250% |
| fixed_Te1_ne1e+17 | 是 | -0.0008 | 0.0008 | 0.017% | 0.483% |
| fixed_Te1_ne1e+18 | 是 | -0.0009 | 0.0009 | 0.008% | 0.004% |
| fixed_Te1.5_ne1e+16 | 是 | -0.0184 | 0.0184 | 0.010% | 0.186% |
| fixed_Te1.5_ne1e+17 | 是 | -0.0335 | 0.0335 | 0.025% | 1.121% |
| fixed_Te1.5_ne1e+18 | 是 | -0.0030 | 0.0030 | 0.001% | 0.004% |
| fixed_Te2_ne1e+16 | 是 | -0.0030 | 0.0030 | 0.001% | 0.087% |
| fixed_Te2_ne1e+17 | 是 | -0.0051 | 0.0051 | 0.005% | 1.100% |
| fixed_Te2_ne1e+18 | 是 | +0.0000 | 0.0000 | 0.000% | 0.000% |
| quasineutral_Te1 | 是 | -0.0000 | 0.0000 | 0.011% | 0.025% |
| quasineutral_Te1.5 | 是 | -0.0046 | 0.0046 | 0.004% | 0.007% |
| quasineutral_Te2 | 是 | +0.0000 | 0.0000 | 0.000% | 0.000% |

- 统一调用不静默回退：显式 `--model-id crv13_m9_explicit_560 --asset-root <isolated_root>` 解析到该资产 SHA；缺失/不匹配显式报错；默认调用仍指向 `crv12_306state`。

## 7. 剩余阻塞：物理来源、影响量级与最小下一步

| 阻塞 | 物理来源 | 影响量级 | 最小下一步 |
|---|---|---|---|
| 跨 n s/p/d 内部 13,520 对未做完整带重算 | 高态碰撞结构敏感性仅在同 n 3,250 对验证；跨 n 排名前 20 含 20p↔19d 等近简并通道 | 当前总电荷影响未定；同 n 完整带替换实测 ≤0.0335 pp | 对高 flux 跨 n 对（优先 n19/n20 与 n17/n18）分批执行 131 能级完整带 CETable + 共同基组映射 + 替换复算 |
| Ar II 剩余 14 个电离缺口态 | T03 + 5 高价 3d + 8 AKD87 5s/4d 缺可信 FAC 终态/阈值/匹配或探针能量不符 | Te1.5/ne1e17 电离通量份额 7.17%，仍用场景画像 | 逐态建立 FAC CI 探针，先修 T03 能级/阈值/终态，再闭合可匹配态并重建 TBR |
| 43 个激发 Ar II 复合母态无态分辨 RR/DR | 本地无 ADF09 态分辨数据，仅基态母态有 RR | Kramers-like 通量上界/基态 RR ≤1.25e-06，但 ER 通量未直接进入 CR | 优先获取/生成 ADF09 或 FAC 态分辨 RR/DR 率；继续以母态总率约束验证分支敏感性 |
| n>20 RR 尾部与高-l f/g/h/i | M8 FAC 聚焦尾部阈值畸变；AKD-97 仅 n≤9 含高-l | 经验尾部占 tier15 0.69%，高-l 缺失估计 7.16%（n10–19），未并入模型 | 扩展 AKD-97 高-l FAC/ADF09 至 n≥10 与 n>20，审计阈值后决定是否并入受控尾部变体 |
| DR 态分辨终态与分配 | 本地无 ADF09；Arnold 母态总率只约束总和 | B/C 终态分配相对基态影响 <0.01 pp，但真实分支未知 | 取得态分辨分支或开展 FAC DR 分支计算；保持母态总率守恒验证 |
| 连续参数域与离网格证据 | 仅 12 工况 + 6 扫描点；预算判据不保证连续域 | 未证明工况可能超出 2 pp/10%，不作推断 | 在有限域边界补点并标注非主域/探索性状态；调用方不得将域外结果作为主域结果 |
| 实验验证（E4–E6）与模型默认升级 | 无实验标定数据；理论模型候选 | 不宣称物理真实度超越理论/数值验收 | 先完成独立实验定标与跨机复现，再讨论默认模型升级 |


## 8. 证据、命令与资产

- 资产清单：42 项、504,302,380 字节，隔离恢复 SHA-256 全部一致（PASS_RESEARCH_CANDIDATE）；类别计数 {'cr_dataset_m9_release': 1, 'cr_dataset_m9_release_provenance': 1, 'fac_input_script': 10, 'fac_m9_spd_fullband': 16, 'fac_m9_spd_fullband_log': 5, 'registry_manifest': 2, 'test': 1, 'tracked_summary': 6}。
- 生成命令：`python -m scripts.run_crv13_m9_ionization_branch_tbr` → `python -m scripts.run_crv13_m9_spd_internal_priority` → `python -m scripts.run_crv13_m9_tail_recombination` → `python -m scripts.run_crv13_m9_acceptance` → `python -m scripts.run_crv13_m9_release`；资产清单重建：`python -m scripts.run_crv13_m9_assets`；报告渲染：`python -m scripts.render_crv13_m9_report`。
- 摘要/证据：`docs/CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json`、`docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json`、`docs/CRV13_M9_TAIL_RECOMBINATION_SUMMARY.json`、`docs/CRV13_M9_ACCEPTANCE_SUMMARY.json`、`docs/CRV13_M9_RELEASE_SUMMARY.json`、`docs/CRV13_M9_ASSET_MANIFEST.json`。
- 科学边界：全部为理论计算研究候选，不构成实验验证；M9 是显式可选研究候选，默认保持 `crv12_306state`（`KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`），不宣称 v1.3 收敛或生产准入。
