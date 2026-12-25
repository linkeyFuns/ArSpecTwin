# ArSpecTwin CR v1.1-rc 复核、失败归因与高态审计报告

日期：2026-12-25

版本：`CR v1.1-rc-2026-12-25`，版本哈希 `f6ec670b8de0ac760f8394011de350bd2ab53485a843d9cf4d2dc39c718798c2`；原子数据集保持 CR v1 固定哈希 `0300b66c0dd507499373f53526e22d0aca7b097c835150dcf78f515b30e92e0d`（164 态）。本轮未注入任何未经核验的新 FAC/DR 速率，未替换生产默认，未降低严格门禁，未宣称实验验证；所有结果 `research_only=true`、`production_admission=false`。**本轮未扩大主适用域，不能宣称 v1.1 实现可信域扩展。**

## 1. P0 基准复核与关键线修复

- 复核确认旧键线 `ArII_432p93` 通过最近波长匹配错误落到 432.93 nm 附近极弱 Ar I 线（`fac82_rad:ArI:AKD82_F039->ArI:T04` 等），而非目标 Ar II 434.93 nm 真空线。
- 改为显式唯一跃迁 ID 与物种校验，禁止最近波长替代：
  - `ArI_811p75`: `rad:ArI:T07->ArI:T02`，真空 `811.7542 nm`，空气约 `811.53 nm`；
  - `ArI_750p59`: `rad:ArI:T15->ArI:T05`，真空 `750.5934 nm`，空气约 `750.39 nm`；
  - `ArII_480p74`: `rad:ArII:T24->ArII:T08`，真空 `480.7363 nm`，空气约 `480.60 nm`；
  - `ArII_434p93`: `rad:ArII:T27->ArII:T08`，真空 `434.9286 nm`，空气约 `434.81 nm`。
- 重算全部 12 工况：关键线比判据失败工况由 5 个降为 0 个；严格完整预算通过率仍为 **5/12**（未扩大域）。参考工况（Te=2 eV、ne=1e17 m^-3）键线辐亮度：ArI 811.75=`2.047e-4`、ArI 750.59=`1.887e-5`、ArII 480.74=`5.871e-4`、ArII 434.93=`8.550e-4 W m^-2 sr^-1`；ArII 480.74/434.93 比值 `0.6867`，ArI 811.75/750.59 比值 `10.845`。
- 运行入口 `scripts/crv1_run.py` 现输出 `applicability_status`、`in_primary_applicability_domain`、`scanned_condition`、`error_bounds`、`applicability_warning`；主域工况、受限工况与未扫描工况分别标记，禁止未扫描工况被当作已收敛调用。固定哈希与 164 态组成未改动；旧经验 RR/DR 未恢复。

## 2. P1 失败工况物理归因

产出 `scripts/run_crv11_p1_failure_attribution.py` 与 `docs/CRV11_P1_FAILURE_ATTRIBUTION_SUMMARY.json`。

严格预算未通过工况共 7 个，分两类：

### 2.1 仅净高态速率相对判据超限（5 个）

`fixed_Te1_ne1e17`、`fixed_Te1_ne1e18`、`fixed_Te1.5_ne1e17`、`fixed_Te2_ne1e18`、`quasineutral_Te2`。

- 这些工况的电荷分数变化 ≤0.89pp、可见—近红外积分辐亮度变化 ≤0.65%、主要非弱线变化 ≤2.02%、关键线比变化 ≤2.24%、真实标记 RR 级联有效复合率变化 ≤8.1%（全部 ≤10%）。
- 仅 `net_high_effective_recomb_k`（RR_high + TBR_high − reionization）相对变化为 10.1%–17.7% 超限。
- 净高态通量绝对变化归一化到高态 RR 入流：4 个工况最大 ≤9.6%（`fixed_Te1_ne1e17` 3.2%、`fixed_Te1.5_ne1e17` 3.7%、`fixed_Te2_ne1e18` 9.2%、`quasineutral_Te2` 9.6%）；`fixed_Te1_ne1e18` 为 **18.85%**（M0→M1，属中等幅度，不能称为小变化）。例如 `fixed_Te1_ne1e17` M0→M1 净通量从 `4.81e13` 到 `4.46e13 m^-3 s^-1`，绝对变化 `3.44e12`（约为高态 RR 入流 `1.28e14` 的 2.7%），但净量相对变化约 7.2%–10.1%；同条件下 TBR 高态入流变化 +137%，与再电离、RR 变化相抵，放大了净量相对误差。
- 归因：4 个工况为 `net_high_rate_relative_amplification_with_small_gross_normalized_absolute_change`，`fixed_Te1_ne1e18` 为 `net_high_rate_relative_amplification_with_moderate_gross_normalized_absolute_change`。真实标记级联率与放电电荷/谱线未出现同等幅度变化；仍按原预算不纳入主适用域，同时在调用结果中记录绝对变化、总量归一化变化与净量相对变化。

### 2.2 真实物理阻塞（2 个）

`fixed_Te1.5_ne1e18` 与 `quasineutral_Te1.5`。

- `fixed_Te1.5_ne1e18`：M0→M1 电荷分数变化 4.64pp、主要非弱线变化 16.0%、净高态 k 变化 12.0%；TBR 高态入流增加 146.8%，RR 高态 +15.5%，再电离 +27.6%；M1→M2 分数仍变 1.49pp（未超 2pp）、主线 6.6%。
- `quasineutral_Te1.5`：M0→M1 分数变化 6.74pp、主要线 26.7%、净高态 k 31.5%；M1→M2 分数仍变 2.50pp（超 2pp）；TBR 高态入流增加 217.1%，再电离 +52.19%，RR 高态 +33.6%。
- 两类高态过程与电荷态强耦合，且该变化由加入 f_g 超能级引发；TBR/高态电离是主导响应，不是近零净通量放大。归因：`true_physical_change_fg_superlevel_high_state_coupling`。
- 其他分组通量（亚稳态 T02/T04、共振态 T03/T05、Ar II 新态、超能级/显式高态）已在 P1 摘要逐工况分列；参考工况标记 RR 级联存活率仍为 0.9594（T01 0.9617、T02 0.9544），与净高态通量严格分离。

## 3. P2 高 Rydberg 超能级独立对照审计

产出 `scripts/run_crv11_p2_superlevel_audit.py` 与 `docs/CRV11_P2_SUPERLEVEL_EXPLICIT_AUDIT_SUMMARY.json`。本轮未新运行 FAC，使用现有 164 态数据集中已存在的 AKD82 显式高态（3d/4d/5d/6d/4f/5f/5s/5p）做独立族内散度与详细平衡审计：

- 显式 d 系列（4d/5d/6d）平均总 A 最大/最小比 1.96，电离 1.36，碰撞激发 6.05，退激发 7.95；
- 显式 f_g 系列（4f/5f）平均总 A 比 2.58，电离 2.09，碰撞激发 **18.46**，退激发 **16.06**；
- 13 个超能级碰撞对 260 对，2 eV 详细平衡最大相对误差 `2.26e-16`；阈值备注与能量校准一致性已记录；
- 结论：单类超能级标度对 f_g 碰撞通道误差可达一个量级以上，与 P1 在 Te=1.5 eV、高密度/准中性工况看到的主导阻塞一致。未把旧的 5s/5p/6d 标度代理冒充新显式态结果；n≥10 f/g 与 20d 仍为开放缺口，本轮没有伪造或外推填补。

## 4. P3 复合数据与 Ar II 关键态现状

- Arnold 2017 逐父态总 DR 约束保留；地面/4s 末态分配敏感性已量化：参考工况可见—近红外积分辐亮度相对变化 `0.0125%`，标记级联有效复合率相对变化 `<1e-12`，净高态 k 相对变化 `0.035%`。
- AKD-99 一对一全局态匹配仍有 **11/12 歧义**，本轮未注入 FAC 电离/TBR/碰撞/修复跃迁；保留 AKD-87 可追溯候选。19 条开放缺失 A（含 3 条已移除修复）中目标带 300–900 nm 共 6 条；剩余 16 条中 4 条位于目标带并列为优先待审缺口。
- Ar I 基态/亚稳态电离不同来源差异沿用 AKD-86 的物理差异/拟合域/阈值分解记录，本轮未重新裁决主导源。
- 低能精细结构 Ar+ DR 尚未在本轮重算：仍缺少 NIST 阈值对齐后的 FAC 自电离/辐射稳定化基准；没有伪造末态分辨 ADF09 或低能共振数据。该限制使 CR v1.1 只能作为研究候选，不得宣称已解决低能 DR 物理。

## 5. P4 统一发布、适用域与停止点

- 固定研究候选：`CR v1.1-rc-2026-12-25`，版本哈希 `f6ec670b8de0ac760f8394011de350bd2ab53485a843d9cf4d2dc39c718798c2`，原子数据集哈希保持 `0300b66c0dd507499373f53526e22d0aca7b097c835150dcf78f515b30e92e0d`。
- 12 工况严格通过率：CR v1（修复键线后）5/12；CR v1.1 5/12，**未扩大可信适用域**。主适用域仍为：`fixed_Te1_ne1e16`、`fixed_Te1.5_ne1e16`、`fixed_Te2_ne1e16`、`fixed_Te2_ne1e17`、`quasineutral_Te1`。
- 7 个受限工况解释与证据：
  - 5 个净高态相对判据失败（4 个小变化 ≤9.6% + 1 个中等变化 18.9%），主要由 TBR/再电离/RR 抵消放大净量相对误差；
  - 2 个真实物理失败由 f_g 超能级高态碰撞/电离/TBR 耦合引起，P2 独立显式族散度给出同方向正反对照（f_g 碰撞散度 18.5×）。
- 未解决物理限制与影响量级：f_g 高态碰撞/TBR/电离标度误差可达 1 个数量级以上，导致 Te=1.5 eV 高密度/准中性电荷分数 4.6–6.7pp、主线 16–27% 变化；高态净通量相对误差在 5 个工况放大约 10%–18%，绝对量/总高态 RR 入流为 4 个小变化工况的 3.2%–9.6% 与 fixed_Te1_ne1e18 的中等 18.85%；低能 DR 末态数据不可得。
- 下一步最小必要任务（不自动执行）：1) 对代表性 f_g 及高 n 显式态重算 FAC 碰撞激发/退激发、电离和 TBR 并替换超能级标度；2) 完成 NIST 阈值对齐的低能 Ar+ 精细结构 DR FAC 重算；3) 仅对影响目标谱线的 4 条缺失 A 缺口做唯一身份/A 值核定；4) 在不降低原预算前提下重跑 12 工况，目标先提高高密度和准中性通过率。
- 可运行入口：`python -m scripts.crv1_run --manifest docs/CRV11_MODEL_SUMMARY.json --te 2 --ne 1e17 --mode fixed_ne`（可加 `--out`）；返回逐态布居、谱线、键线 ID、标记级联存活及适用域/误差边界标记。
- 本轮到达 CR v1.1-rc 交付点后停止，不自动开展论文、仪器或外围开发。


## 6. 下一步显式 f_g FAC 探测结果（补记，2026-12-25）

按“下一步”执行了缩减版 CE 与显式 6f/7f/6g/7g 接入探测：
- FAC fast（结构/跃迁/CI/TBR）约 1.3 秒完成；缩减 CE（g/s/p 低态 → 6f/7f/6g/7g）耗时约 152.5 秒完成。
- 候选数据集：212 态（原 164 + 48 个显式 6f/7f/6g/7g 态）、9078 跃迁、15146 过程；SHA-256 `d6e9c31b72eacf56abcaae868a475eb66ecdfe4a278f272945832087d327fea4`。RR 按物理态拆分并保持两个父态通道总和相对差 `1.92e-16 / 3.94e-16`；f_g 超能级只保留剩余份额（统计剩余比例 0.628/0.778）并缩放其校准通道；旧 RR/DR 未恢复，研究门禁接受、严格门禁拒绝。
- 参考工况及两个原阻塞工况（fixed_Te1.5_ne1e18、quasineutral_Te1.5）相对旧 CR v1 全模型的变化均满足原预算：最大电荷分数差 ≤0.74pp、可见辐亮度 ≤0.84%、主线 ≤2.51%、标记级联率 ≤2.83%（含参考工况）、净高态 k ≤3.93%（含参考工况）。
- 但相对最小无 f_g 态集 M0，两个工况仍分别变化 **5.57pp / 8.50pp**，主线 19.1% / 34.2%，超 2pp/10% 原预算。结论：显式单类标度替换不是主阻塞的唯一原因；**f_g 高态本身是物理必需态集贡献**，省略 f_g 的 M0 扩展仍无法通过原收敛预算。因此**主适用域仍未扩大**，不把该候选写入生产或静默加入主模型；保留为研究差异候选，下一步应把 f_g 作为基准态集的一部分重新定义收敛序列（或进一步明确高密度适用域限制）。
- 候选证据：`docs/CRV11_FG_EXPLICIT_CANDIDATE_SUMMARY.json`；脚本 `scripts/run_crv11_fg_explicit_assembly.py`；本地 FAC 输入/输出哈希已记录在该摘要 `fac_inputs`。已知差异：因 CR v1 无显式 5g 态，418 条新态→5g 跃迁被跳过；5 个高 J 新态的 CI/TBR 仅有 T01 通道（CI 91 对而非 96 对），已按现有可追溯目标保守处理。


## 7. 新基准收敛协议复算（显式 f_g 纳入基准后）

产出 `scripts/run_crv11_fg_convergence.py` 与 `docs/CRV11_FG_CONVERGENCE_SUMMARY.json`。定义 N0（212 态候选去除剩余 f_g 超能级与 n16–20）→ N1（加回剩余 f_g 超能级 S5_6_f_g/S7_10_f_g 份额）→ N2（加回 n16–20，完整 212 态）。

- 12 工况严格通过率仍为 **5/12**，主适用域未扩大：`fixed_Te1_ne1e16`、`fixed_Te1.5_ne1e16`、`fixed_Te2_ne1e16`、`fixed_Te2_ne1e17`、`quasineutral_Te1`。
- 未通过仍为 7 个：`fixed_Te1_ne1e17`/`fixed_Te1_ne1e18`/`fixed_Te1.5_ne1e17`/`fixed_Te2_ne1e18`/`quasineutral_Te2` 主要仅净高态速率相对变化超限；`fixed_Te1.5_ne1e18`（N0→N1 分数 5.84pp、主线 22.9%）与 `quasineutral_Te1.5`（N0→N1 分数 5.84pp、主线 22.9%，N1→N2 分数 2.68pp 仍超 2pp）仍为真实 f_g 高态耦合阻塞。
- 结论：显式 6f/7f/6g/7g 改善了旧 CR v1 参考对照，但剩余 f_g 态（5g、6h/7h/7i、8f/8g/9f/9g 等）仍贡献必需的电荷与谱线变化；因此仅替换部分显式态不足以扩大适用域。下一最小任务需要把**全部 f_g 高态**显式化（或给出经核验的高 n 渐近率）并重新定义收敛基准，而不是继续在旧 M0/M1 对照上微调。
- 数值备注：Te=1 准中性在 212 态候选上因低 ne 基质数值秩亏，原固定扫描括号失败；本轮使用扩展对数扫描+二分稳健求根得到 ne≈1.6e15 附近根并正常通过，该数值处理已记录在脚本不改变物理模型。



## 8. 全 f_g 高态显式化与完整基准收敛复算

- 完成剩余 f_g 组态 5g/6h/7h/7i/8f/8g/9f/9g 的 fast FAC 与缩减 CE（全 12 个 f_g 组态 CE 约 683 s）；构建 306 态全 f_g 显式候选（144 个新显式态、20984 条跃迁、18483 个过程；新增 16272 条跃迁、279 对 CI/TBR、2146 对 CE、279 个 RR 过程），SHA-256 `9666e6d2de63515e00a23f889b7272249f52afe8916d794775ea1bf2885e72dd`。两个 f_g 超能级完全移除，RR 父态 2 eV 通道和相对差 `3.83e-16/3.94e-16`，无旧 RR/DR 恢复，研究门禁接受、严格门禁拒绝。
- 旧 CR v1→306 态全显式候选：参考工况满足预算；两个原阻塞工况变化分别为 `fixed_Te1.5_ne1e18` 分数 +3.96pp / 主线 17.3%、`quasineutral_Te1.5` 分数 +5.61pp / 主线 17.1%，超过原预算。说明显式全 f_g 率改变了模型基准，不能把旧模型“域内通过”直接沿用。
- 以 306 态全 f_g 显式态为新基准，检验剩余 s/p/d 超能级两次 n 带扩展：C（n≤10）→A（n≤15）→B（完整 306 态）。新基准下 **6/12** 工况通过严格预算（新增 `fixed_Te1_ne1e18`；原 5 个保持）；其余 6 个失败：`fixed_Te1.5_ne1e18`（两次扩展分数 2.21/2.59pp 超 2pp）、`quasineutral_Te1.5`（3.00/4.11pp、主线 12%/16%、净高态率 21%），以及 4 个仅净高态速率相对判据超限。
- 结论：全 f_g 显式化使新基准通过率由 5/12 提升到 6/12，但仍未解除两个原始真实阻塞；306 态候选保留为研究差异候选，主模型（CR v1.1 164 态）未替换、未扩散适用范围。下一步要么接受更复杂全 f_g 显式基准并重新定义 CR v1.2 适用域（需人工确认），要么继续解决高密度 Te1.5 准中性真实阻塞（目前仍指向高态碰撞/电离/TBR 与电荷耦合，而非单类标度）。
- 证据：`docs/CRV11_ALLFG_EXPLICIT_CANDIDATE_SUMMARY.json`、`docs/CRV11_ALLFG_CONVERGENCE_SUMMARY.json`、脚本 `scripts/run_crv11_allfg_explicit_assembly.py`、`scripts/run_crv11_allfg_convergence.py`。


## 9. CR v1.2-rc 基准固化与剩余阻塞/误差处理

- 采用 306 态全 f_g 显式候选为 `CR v1.2-rc-2026-12-25` 研究基准（SHA-256 `9666e6d2de63515e00a23f889b7272249f52afe8916d794775ea1bf2885e72dd`；版本哈希 `e33182f1d861ba0087d87c938d0fa7cad9cfdf6e66404954996bc2789e5d15d1`）。保留 CR v1.1 164 态为历史对照；明确披露基线修正：CR v1.1→CR v1.2 在 `fixed_Te1.5_ne1e18` ArI +3.96pp、`quasineutral_Te1.5` ArI +5.61pp、主线变化 17% 左右，属于基准改变而非域内延续。
- 适用域严格预算：**6/12** 通过（`fixed_Te1_ne1e16`、`fixed_Te1_ne1e18`、`fixed_Te1.5_ne1e16`、`fixed_Te2_ne1e16`、`fixed_Te2_ne1e17`、`quasineutral_Te1`）；其余 6 个为受限工况并记录误差：
  - `fixed_Te1.5_ne1e18` 与 `quasineutral_Te1.5`：真实高 n s/p/d 超能级电荷耦合，分数变化 2.21/2.59pp 与 3.00/4.11pp，后者主线 12%/16%、净高态率 21%；n≥11 s/p/d 完整显式 FAC 未完成，不能宣称解除。
  - 4 个仅净高态相对判据失败（`fixed_Te1_ne1e17`、`fixed_Te1.5_ne1e17`、`fixed_Te2_ne1e18`、`quasineutral_Te2`）：记录绝对净通量变化/高态 RR 总入流（约 1.0%–7.3%）及标记级联率变化，原判据不降；统一在 `docs/CRV12_MODEL_SUMMARY.json` 的 `domain_rows` 与误差表中按受限工况处理。
- 数值处理：全 306 态 Te=1 准中性低 ne 矩阵秩亏，`_solve_quasi_robust` 使用扩展对数扫描 + 直接约束行求解兜底并验证残差/守恒；全 f_g 基准下 `quasineutral_Te1` 正常通过。
- 4 项并行物理缺口（本轮未伪补）：低能精细结构 DR 仍 `PARTIAL_BLOCKED`（AKD95）；AKD99 全局匹配 11/12 歧义未注入 FAC；缺失 A 19 open / 16 剩余 / 4 目标带优先；实验 E4–E6 未宣称。证据：`docs/CRV12_MODEL_SUMMARY.json`、脚本 `scripts/run_crv12_release.py`；可运行入口 `python -m scripts.crv1_run --manifest docs/CRV12_MODEL_SUMMARY.json --te 2 --ne 1e17 --mode fixed_ne`。
