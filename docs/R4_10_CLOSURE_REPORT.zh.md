# R4.10 闭合报告：DCMS 开放边界全端闭环、辐射敏感度、 `F019` 归因与适用域矩阵

PR #91 与 #92 已按序合入 `main@6543fe6`。R4.10 在 [PR #93](https://github.com/linkeyFuns/ArSpecTwin/pull/93) 验收。开放边界、双麦克斯韦 EEDF 与自吸收传输为显式研究模式（`research_only=True`、`simulation_assumption_only=True`）。默认模型仍为 `crv12_306state`。

## PR #93 审查整改（2027-01-02）

- Playwright 测试服务器构建独立合成夹具和临时注册表。空资产根全套 Chromium 13 项通过、13 项因本地资产条件跳过。真实 585 态候选专项通过计算、保存、回读和复算。复现命令在 `frontend/` 执行 `npm run test:e2e -- --grep 'open-boundary DCMS'`。运行真实候选时同时设置 `ARSPECTWIN_CR_ASSET_ROOT` 和 `ARSPECTWIN_E2E_CR_MODEL`。
- 新计算的自吸收结果以 `forward.emissivity_basis = "intrinsic"` 标识本征体发射系数。`theory_radiance_W_m2_sr_nm` 是出射谱。孤立线模式的 `lines[].radiance_W_m2_sr` 是逐线出射辐亮度。网格传输模式的逐线量采用光学薄口径，由 `discrete_line_fields_transfer` 标识。整窗出射使用 `sampled_window_radiance_W_m2_sr`，`analytic_window_radiance_W_m2_sr` 对应该工况的光学薄线积分。
- 归档保存兼容浏览器对权威浮点值的整数拼写，并精确比较两个整数。历史归档继续按原始哈希读取。含旧自吸收发射系数或旧陷获诊断的归档与新计算逐值复算会报告差异，按新语义重算并保存可建立新版结果。
- 独立复审补齐两份科研脚本的 CSV 列名 `intrinsic_emissivity_W_m3_sr_nm` 和网格传输工作台的「窗外光学薄线辐亮度」标签。每次运行两个科研脚本都在本地创建独立输出目录，历史表格登记的文件保留原来的路径和字节。
- 逃逸因子报告采用最终布居求解矩阵中的因子。真实资产复算表明 `F019` 开放工况 `RR/CI = 7.71046e-5`、收支相对残差 `2.40444e-16`。产物 `outputs/r4-10/review-301bbc2/f019.json` 的 SHA-256 为 `99604169e5a92e238ffce1b9dad344e0d9df79da57b7f61bfe4790a2b61d8f91`。后文历史产物和摘要保留其原始计算口径。

磁化约束交叉点给出满足准中性所需的等效壁损失频率。独立输运输入与电子能量平衡的验收转入 [R4.11 计划](../tasks/plan.md#r411-dcms-零维全局模型与理论源谱)。

## 1. R4.10 全阶段交付总览

| 模块 | 状态 | 关键证据 |
| --- | --- | --- |
| L1 核守恒壁损失与自洽辐射陷获 | 完成 | [dcms_boundary.py](../src/arspectwin/kinetics/dcms_boundary.py)；零依赖 L2/L6；`bool`/`np.bool_` 与非有限值显式拒绝 |
| L1 双麦克斯韦 EEDF 线性混合（opt-in） | 完成 | `hot_electron_fraction` / `hot_electron_temperature_eV`；调和平均 Bohm 有效温度；默认键省略零漂移 |
| L2/L6 均匀平板逃逸因子与传输 | 完成 | [self_absorption.py](../src/arspectwin/spectra/self_absorption.py)、[cr_research.py](../src/arspectwin/simulate/cr_research.py)；纯洛伦兹 `half_tau >= 1e8` 渐近展开；窄窗 Voigt 核验一致性 `7.3 ppm` / `0.0125%` |
| CLI、OpenAPI 与 Web 工作台闭环 | 完成 | [core.py](../src/arspectwin/cli_commands/core.py)、[api.generated.ts](../frontend/src/api/generated/api.generated.ts)、[CRSimulationWorkspace.tsx](../frontend/src/workspaces/cr-simulation/CRSimulationWorkspace.tsx)、[CRResultPanels.tsx](../frontend/src/workspaces/cr-simulation/CRResultPanels.tsx) |
| 归档校验与跨资产根独立复算 | 完成 | [cr_research_archive.py](../backend/cr_research_archive.py) 修复 V8 `JSON.stringify` 大数整数往返 422；`0cae47547dae` 五项全通过 |
| 真实浏览器 Chromium E2E | 完成 | [r3_1_cr_workflow.spec.ts](../frontend/e2e/r3_1_cr_workflow.spec.ts) **3 passed / 1 skipped**（含开放边界 DCMS 保存与重载） |
| 专项物理研究（`F019`、44 异常、磁化/双温） | 完成 | [r410_closure_physics_study.py](../scripts/r410_closure_physics_study.py)；`outputs/r4-10/closure-study/summary.json` |

阶段一物理消融（ `S0–S3` ）与 12 工况 $T_{\mathrm{e}} \times L_{\mathrm{eff}}$ 扫参详情见 [R4.10 第一阶段报告](R4_10_DCMS_OPEN_BOUNDARY_SPECTRUM.zh.md)。

## 2. 专项一： `ArI:AKD82_F019` 复合回流根因闭合

此前 R4.9.4 观察到低温低密度闭合 0D 工况（ $T_{\mathrm{e}} = 1.0\ \mathrm{eV}$ 、 $n_{\mathrm{e}} = 10^{16}\ \mathrm{m^{-3}}$ ）下 `F019` 的辐射复合（RR）回流通量约为电离通量的千倍。本轮完成全渠道收支分解，**确认该比值源于辐射衰减主导激发态寿命，而非速率错误**：

| 指标 | 闭合 0D（ `1.0 eV, 1e16 m^-3` ） | DCMS `S3`（ `2.0 eV, 5e16 m^-3` ） |
| --- | --- | --- |
| `F019` 布居 ( $\mathrm{m^{-3}}$ ) | `4.362e5` | `3.561e11` |
| 总自发辐射率 $\sum A$ ( $\mathrm{s^{-1}}$ ) | `2.325e7` | `2.325e7` |
| 碰撞电离率 $n_{\mathrm{e}} k_{\mathrm{iz}}$ ( $\mathrm{s^{-1}}$ ) | `1.675e3` | `2.299e4` |
| $\sum A / (n_{\mathrm{e}} k_{\mathrm{iz}})$ | **`13,877.3`** | **`1,011.3`** |
| `RR / CI` 通量比 | **`1,100.1`** | **`0.0001`** |
| 辐射衰减 / 电离通量比 | `13,877.3` | — |
| 稳态收支相对残差 | `5.74e-16` | — |
| `F019→T07`（ `1248.17 nm` ）占 `T07` 总流入 | **`1.60%`** | — |

闭合 0D `1.0 eV` 下 `F019` 主要流入为激发 `5.798e12` 、辐射级联 `3.545e12` 、RR `8.039e11` 、退激发 `5.616e10` 、TBR `4.389e7` （单位 $\mathrm{m^{-3}\,s^{-1}}$ ）；主要流出为辐射衰减 `1.014e13` 、激发 `3.818e10` 、退激发 `2.221e10` 、电离 `7.308e8` 。与同族 `3d` 能级对比 `ArII:T01` 在 `1.0 eV` 的 $\alpha_{\mathrm{RR}} / g$ （总 RR = `7.962e-19 m^3 s^-1` ）：

| 能级 | 简并度 $g$ | 能量 (eV) | $\alpha_{\mathrm{RR}}$ ( $\mathrm{m^3\,s^{-1}}$ ) | $\alpha_{\mathrm{RR}} / g$ ( $\mathrm{m^3\,s^{-1}}$ ) | 占 `ArII:T01` 总 RR |
| --- | --- | --- | --- | --- | --- |
| `ArI:AKD82_F018` | 3 | 14.0425 | `1.591e-20` | `5.304e-21` | `2.00%` |
| `ArI:AKD82_F019` | 7 | 14.0690 | `4.570e-20` | `6.528e-21` | `5.74%` |
| `ArI:AKD82_F020` | 5 | 14.0790 | `3.142e-20` | `6.284e-21` | `3.95%` |
| `ArI:AKD82_F022` | 5 | 14.1256 | `2.145e-20` | `4.290e-21` | `2.69%` |
| `ArI:AKD82_F023` | 7 | 14.1570 | `2.428e-20` | `3.468e-21` | `3.05%` |

结论：`F019` 的 $\alpha_{\mathrm{RR}} / g$ 与邻近 `3d` 态处于同一窄区间（ `3.47–6.53 × 10^-21` ），高 `RR/CI` 属于低密度低温辐射主导区的正常物理现象，且对 `811.75 nm` 上能级 `T07` 贡献仅 `1.60%` ，在 DCMS 工况下降至 `0.0001` 。**该疑点闭合，无需单改 `F019` 速率**。

## 3. 专项二：44 条高置信度 NIST 辐射异常内存敏感度

基于只读审计 `outputs/r4-9-3/nist-and-coronal-recheck.json` （SHA-256 `ecdc07b9...` ），在不改动冻结资产的前提下构造两个内存变体：全部 44 条高置信度异常替换为 `nist_A_s-1` ，以及其中 25 条 `B+`/`B`/`C+`/`C` 较高等级子集。

| 工况与变体 | `200–1100 nm` 总辐射 ( $\mathrm{W\,m^{-2}\,sr^{-1}}$ ) | `415–455 nm` 蓝区 ( $\mathrm{W\,m^{-2}\,sr^{-1}}$ ) | `811.75 nm` | `750.59 nm` | `811.75 / 750.59` |
| --- | --- | --- | --- | --- | --- |
| DCMS `baseline_r494` | `0.37384` | `0.04744` | `0.05537` | `0.00951` | `5.8206` |
| DCMS `sens_nist_A_44_high_conf` | `0.35877`（ `-4.03%` ） | `0.02076`（ **`-56.25%`** ） | `0.05929`（ `+7.07%` ） | `0.00938`（ `-1.36%` ） | `6.3180`（ `+8.55%` ） |
| DCMS `sens_nist_A_high_grade_BC` | `0.36115`（ `-3.39%` ） | `0.02065`（ **`-56.48%`** ） | `0.05820`（ `+5.11%` ） | `0.00982`（ `+3.18%` ） | `5.9294`（ `+1.87%` ） |
| 闭合 0D `1.0 eV` `baseline` / `44` / `BC` | — | — | `7.768e-8` / `8.242e-8` / `8.174e-8` | `1.282e-8` / `1.267e-8` / `1.278e-8` | `6.060` / `6.504` / `6.397` |
| 闭合 0D `1.5 eV` `baseline` / `44` / `BC` | — | — | `6.164e-6` / `6.574e-6` / `6.489e-6` | `8.960e-7` / `8.824e-7` / `8.917e-7` | `6.880` / `7.451` / `7.278` |

关键边界结论：44 条异常对应的上能级与模型能量差 **`0.0294–0.2189 eV`**、波长差 **`0.44–573.11 nm`**。仅替换 $A_{ul}$ 虽把 `415–455 nm`（ `5p→4s` 蓝区）整体下调 **56% 以上**（揭示该窄带系统高估约 2.3×），但同时造成 FAC 能隙与 NIST 概率错配；**正式注册替换必须由负责人批准并同步重对齐能级能量、波长与碰撞阈值**。

## 4. 专项三：磁化约束准中性与双麦克斯韦 EEDF 扫参

统一基准： $p = 0.55\ \mathrm{Pa}$ 、 $T_{\mathrm{g}} = 400\ \mathrm{K}$ 、 $n_{\mathrm{e}} = 5 \times 10^{16}\ \mathrm{m^{-3}}$ 、 $L = 0.05\ \mathrm{m}$ 、 $\nu_{\mathrm{meta}} = 1000\ \mathrm{s^{-1}}$ 、自洽 Voigt 陷获（ $L_{\mathrm{esc}} = 0.025\ \mathrm{m}$ ）与 `uniform_slab_isolated_v1` 。

### 4.1 磁化约束等效壁损失交叉点（ $n_i / n_{\mathrm{e}} \approx 1$ ）

| $T_{\mathrm{e}}$ (eV) | $\nu_{\mathrm{qn}}$ ( $\mathrm{s^{-1}}$ ) | $\nu_{\mathrm{Bohm,ref}}$ ( $\mathrm{s^{-1}}$ ) | 约束比 $\nu_{\mathrm{qn}} / \nu_{\mathrm{Bohm,ref}}$ | $n_i / n_{\mathrm{e}}$ | `Ar II` 份额 | $n_{4\mathrm{s,meta}}$ ( $\mathrm{m^{-3}}$ ) | $\tau_0$ (`811.75`) / $T$ | `811.75 / 750.59` | `434.93 / 750.59` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2.0 | `842.3` | `54,946.3` | **`0.01533`** | `1.0008` | `5.025e-4` | `2.297e15` | `0.1444 / 0.9510` | `5.8209` | `6.061e-4` |
| 2.5 | `6,336.2` | `61,431.8` | **`0.10314`** | `1.0004` | `5.022e-4` | `9.865e15` | `0.6184 / 0.8142` | `5.7396` | `5.802e-4` |

在真实 DCMS 磁场抑制横场离子损失约 1–2 个量级的合理范围内，即可自然恢复准中性 $n_i / n_{\mathrm{e}} \approx 1$ 与 `Ar II` 份额 `5×10⁻⁴` ；同时 `Ar I` 主要谱线与 $\tau_0(811.75)$ 几乎不受离子壁损失率微调影响。

### 4.2 双麦克斯韦 EEDF 线性混合扫参（ $T_{\mathrm{hot}} = 4.5\ \mathrm{eV}$ 冻结节点，无磁场 $L_{\mathrm{eff}} = 0.02\ \mathrm{m}$ ）

| $T_{\mathrm{bulk}}$ (eV) | $f_{\mathrm{hot}}$ | $n_i / n_{\mathrm{e}}$ | `Ar II` 份额 | $n_{4\mathrm{s,meta}}$ ( $\mathrm{m^{-3}}$ ) | $\tau_0$ (`811.75`) / $T$ | `811.75 / 750.59` | `434.93 / 750.59` | `TBR / wall` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.5 | `0.00` | `0.0011` | `5.766e-7` | `2.112e14` | `0.0133 / 0.9953` | `5.5238` | `1.138e-7` | `2.24e-8` |
| 1.5 | `0.01` | `0.0309` | `1.549e-5` | `9.807e14` | `0.0617 / 0.9786` | `4.1985` | `6.371e-6` | `2.21e-8` |
| 1.5 | `0.03` | `0.0897` | `4.503e-5` | `2.538e15` | `0.1596 / 0.9461` | `4.0348` | `4.118e-5` | `2.16e-8` |
| 1.5 | `0.05` | `0.1477` | `7.415e-5` | `4.121e15` | `0.2590 / 0.9147` | `3.9776` | `4.553e-5` | `2.11e-8` |
| 1.5 | `0.10` | `0.2891` | `1.452e-4` | `8.192e15` | `0.5147 / 0.8413` | `3.8924` | `9.438e-5` | `1.98e-8` |
| 2.0 | `0.00` | `0.0154` | `7.707e-6` | `2.298e15` | `0.1445 / 0.9510` | `5.8206` | `2.679e-6` | `1.22e-8` |
| 2.0 | `0.01` | `0.0410` | `2.060e-5` | `3.177e15` | `0.1995 / 0.9333` | `5.3045` | `8.106e-6` | `1.21e-8` |
| 2.0 | `0.03` | `0.0919` | `4.614e-5` | `4.952e15` | `0.3108 / 0.8991` | `4.8916` | `2.548e-5` | `1.18e-8` |
| 2.0 | `0.05` | `0.1422` | `7.140e-5` | `6.750e15` | `0.4234 / 0.8664` | `4.6969` | `4.208e-5` | `1.16e-8` |
| 2.0 | `0.10` | `0.2655` | `1.333e-4` | `1.134e16` | `0.7107 / 0.7912` | `4.4444` | `8.377e-5` | `1.10e-8` |

全部工况下 `TBR / wall_loss <= 2.24e-8` ，证明双麦克斯韦实现中的三体复合线性混合近似在 DCMS 低气压工况下完全可忽略。 $f_{\mathrm{hot}} = 10\%$ 将 $T_{\mathrm{bulk}} = 1.5\ \mathrm{eV}$ 的 $n_i / n_{\mathrm{e}}$ 抬升约 **250×** 并使 $n_{4\mathrm{s,meta}}$ 达到 `8.19×10¹⁵ m⁻³` （与真实 DCMS 量级一致）；与磁化约束组合即可达到准中性。

## 5. 全端软件闭环与关键缺陷修复

1. **Web 工作台集成**：在「氩 CR 模拟」新增折叠面板「DCMS 开放边界与自吸收（研究假设）」、一键预设按钮「载入典型 DCMS 氩工况（0.55 Pa, 400 K, 2.0 eV）」（仅编辑草稿，不自动切换模型或运行）、密度模式下按需展示 $T_{\mathrm{g}}$ 输入、双麦克斯韦与 `uniform_slab_isolated_v1` / `uniform_slab_grid_v1` 预检，以及「求解与仪器诊断」中的只读 `boundary_diagnostics` 与 `transfer_summary` 面板。
2. **修复前端 `requestEquals` 误判**：改为逐字段归一化 `boundaryEquals` ，避免后端补齐默认 `trapping_scope: 'ar1_ground_and_4s'` 后触发「后端返回结果与请求不一致」。
3. **修复 V8 JSON 大数往返 HTTP 422**：ECMAScript `Number::toString` 将 `[1, 10^21)` 内的浮点（如 `9.95908445955489e+19`、`4.217221219103619e+19`）输出为无指数整数，Python `json.loads` 解析为 `int` 后与 `float` 字节不等。在 `backend/cr_research_archive.py` 的 `compare_results` 比较路径新增 `_normalize_json_numbers` 统一规整为 IEEE-754 `float64` （不修改 `_canonical_bytes`/`_digest` 哈希，仍严格拒绝布尔与真实数值篡改）。
4. **跨进程第二资产根归档复算**：`outputs/r4-10/closure-study/archive-replay-r410.json`（双麦克斯韦 `Te=2.0, Th=4.5, f_hot=0.03` + 自洽陷获 + `uniform_slab_isolated_v1` ， `run_id = 0cae47547dae` ）：`verified=true`、`identity_matched=true`、`numerical_matched=true`、`quality_matched=true`、`provenance_matched=true` ， `result_content_sha256 = 7215b363e468188c5c9071f1e662c986565e662669847a7254bf17542d09aabc` 。
5. **Playwright 真实 Chromium E2E**：以 `crv13_mcelroy45_r494_integrated_research_candidate` 实测 `r3_1_cr_workflow.spec.ts` ：**3 passed / 1 skipped**（默认工作区 51.6 s、高级工作区 557 ms、开放边界 DCMS 计算/诊断/保存与 `GET` 详情回读 55.9 s）。

## 6. 氩 CR 正演适用域与可信度矩阵（当前 R4.10 研究基线）

| 工况区间 | 光谱波段 / 谱线 | 适用模式 | 证据级别与可信度 | 主要限制 / 误差来源 |
| --- | --- | --- | --- | --- |
| 闭合 0D，`1.0 eV` 准中性 | `Ar I` 宽带 | 冻结节点、光学薄 | **E3 / 节点 1/12 通过** | 其他 11 节点及离网格 0/6 未达标；ADF11 低温低密度仍差 |
| DCMS `1.5–3.0 eV`, `0.55 Pa` | `Ar I 4p→4s`（ `750.59 / 763.72 / 811.75 / 912.55 nm` ） | 开放边界 + 自洽 Voigt 陷获 + 均匀平板 | **E2–E3 / 定性至半定量研究级** | `811.75 / 750.59` 受 ADF15 基准差异与未标定输运系数影响 |
| DCMS `1.5–3.0 eV`, `0.55 Pa` | `Ar I 5p→4s` 蓝区（ `415–455 nm` ） | 同上 | **受限（不可定量诊断）** | 44 条高置信度 NIST 差异线使该窄带系统高估约 **56%** |
| DCMS `1.5–3.0 eV`, `0.55 Pa` | `Ar II` 蓝区（ `434.93 / 480.74 nm` ） | 开放边界（磁化约束或双温） | **探索性** | 强依赖 $\nu_{\mathrm{ion}}$ 与 $f_{\mathrm{hot}}$ ；未含激发态 DR 终态率表 |
| DCMS `1.5–3.0 eV`, `0.55 Pa` | VUV 共振线（ `104.8 / 106.7 nm` ） | 开放边界 + 自洽陷获 | **假设敏感** | $\tau_0 \sim 66\text{–}249$ ，强依赖 $L_{\mathrm{esc}}$ 与均匀平板几何近似 |
| 任意 | 宽波段逐点 Voigt 线型 | `physical_voigt_v1` | **窄窗专用** | 受 300,000 区间上限约束；宽波段推荐 `uniform_slab_isolated_v1` |
| 含溅射金属靶材 / 实验反演 | 全波段 | 未支持 | **未准入（R5+）** | 缺金属原子（Al/Cu/Ti）淬灭、轴向梯度及 E4–E6 实验标定 |

## 7. 复算命令与本地证据清单（未入库 `outputs/r4-10/` ）

专项复算会创建 `outputs/r4-10/closure-study-<运行后缀>/`，启动时打印实际路径。下表登记整改前的历史产物。

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:PYTHONPATH = ''
# 1) 阶段二闭合专项研究与跨资产根归档复算
.venv\Scripts\python.exe -m scripts.r410_closure_physics_study
# 2) 命令行生成双麦克斯韦 + 磁化约束典型 DCMS 理论源谱
.venv\Scripts\python.exe -m arspectwin.cli cr-research `
  --model-id crv13_mcelroy45_r494_integrated_research_candidate `
  --asset-root outputs/r4-9-4/asset-root `
  --te 2.0 --ne 5e16 --gas-temp-k 400 --pressure-pa 0.55 --pressure-eos heavy_ideal_gas `
  --los-m 0.05 --min-nm 200 --max-nm 1100 `
  --ion-loss-length-m 0.02 --sheath-edge-factor 0.5 --metastable-wall-loss-s 1000 `
  --hot-electron-fraction 0.05 --hot-electron-te 4.5 `
  --escape-mode voigt_slab_self_consistent_v1 --transfer uniform_slab_isolated_v1 `
  --source-only --out outputs/r4-10/dcms-bimaxwellian.json
```

| 文件 | 大小（字节） | SHA-256 |
| --- | --- | --- |
| `outputs/r4-10/dcms-study/summary.json` | 121,372 | `c1d248a4bd07aed63b2e9f2b723923bb208887b470851145e4ffdbeb8317fa93` |
| `outputs/r4-10/dcms-study/dcms_te2p0_leff0p02_source_spectrum.csv` | 9,725,899 | `86efc7274e8e18e28be1e339a481fd1512da3b9a1c7ee6e94f2d6722b23c92f4` |
| `outputs/r4-10/dcms-study/dcms_te2p0_leff0p02_result.json` | 42,341,720 | `95a47d5a90980bae8fb1848e91e63f36549f9fc3242875bada266efba26d64ce` |
| `outputs/r4-10/cli-smoke.json` | 39,095,171 | `ec3a3e1bd2585350b52d06d267f476148ea42aa6bee284744718b49bcfcd079c` |
| `outputs/r4-10/closure-study/summary.json` | 42,615 | `66cfd344743a8eaff1f1cfb3e43fbdff89e0ffd7c874d1b5e7b5a7f4ebdc1016` |
| `outputs/r4-10/closure-study/dcms_quasineutral_source_spectrum.csv` | 6,479,546 | `661befd268009355c7103cd2d6bfc64ce7ce098958d106e36e0b068fa6ebe411` |
| `outputs/r4-10/closure-study/archive-replay-r410.json` | 4,509 | `360f1b9bdc5bfd96b7578bffe69b30d4f8ad03ff1074730bdffe4ee1bbb153d7` |

## 8. 保留给负责人批准与 R5 的后续事项

1. **PR 合并顺序**：PR #91（`codex/r4-8-atomic-kinetics-closure` → `main`）与 PR #92（`codex/r4-9-ar1-ar2-closure` → `r4-8`）均 CI 全绿，请负责人按 `PR #91 → PR #92` 顺序合并后再决定推送 `codex/r4-10-dcms-open-boundary` 并发起 PR。
2. **44 条辐射异常正式替换**：需负责人批准并联动对齐能级能量、波长与碰撞阈值后在独立新候选数据集中实施。
3. **激发态 DR 与历史资产恢复**：激发态终态分辨 DR 率表仍缺公开匹配数据；3 份历史 LXCat 导出链接失效与 M1 冻结报告目录缺失待原始备份恢复。
4. **R5 实验验证与可辨识性反演**：接入真实 DCMS OES 实测谱、仪器定标（`EXP-AR-v1.0.0`）与金属溅射种，开展参数反演与不确定性量化（E4–E6）。
