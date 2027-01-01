# R4.10 第一阶段：DCMS 开放边界输运、辐射陷获与自吸收正演报告

状态：**本地完成，待全新独立只读复审**（分支 `codex/r4-10-dcms-open-boundary`，基线 `04f486e`）。所有新增选项均为显式 opt-in，标记为 `research_only=True`、`simulation_assumption_only=True`，不继承闭合 0D 模型截断适用域，不改动冻结模型、默认 `crv12_306state`、`configs/models/*`、`EXP-AR-v1.0.0` 或既有闭合 0D 默认输出。

## 1. 研究动机与范围

R4.9.4a 预演表明，在典型直流磁控溅射（DCMS）氩工况（ $p = 0.55\ \mathrm{Pa}$ 、 $T_{\mathrm{g}} = 400\ \mathrm{K}$ 、 $n_{\mathrm{Ar}} = 9.959 \times 10^{19}\ \mathrm{m^{-3}}$ 、 $n_{\mathrm{e}} = 5 \times 10^{16}\ \mathrm{m^{-3}}$ 、 $L = 0.05\ \mathrm{m}$ ）下，R4.9.4 综合候选虽已消除冻结 McElroy45 的 `396.25 nm` 异常霸榜线，但在 $T_{\mathrm{e}} = 1.5\text{–}2.5\ \mathrm{eV}$ 时闭合 0D 稳态碰撞辐射（CR）模型存在严重过电离（ $\mathrm{Ar\ II + Ar\ III}$ 达 `44.9%–99.5%` ），并显著低估 `Ar I 4s` 亚稳态/共振态数密度与光学厚度。

本轮在 **L0–L6 严格分层边界** 内新增三项显式可选物理模块：

1. **L1 核守恒壁损失与再循环**（[dcms_boundary.py](file:///D:/Dev/Projects/ArSpecTwin/src/arspectwin/kinetics/dcms_boundary.py)）：离子（ $\mathrm{Ar\ II / Ar\ III}$ ）和 `4s` 亚稳态（`ArI:T02`、`ArI:T04`）按指定频率返回中性基态 `ArI:T01`，严格守恒氩核总数。
2. **L1 自洽共振/4s 辐射陷获（Radiation Trapping）**：以对数阻尼 Picard 迭代求解自洽逃逸因子（Escape Factor） $\beta_{ul}$ ，经 L6 注入的 `escape_evaluator` 回调耦合 L2 本征展宽与光学厚度计算，确保 L1 零依赖 L2/L6。
3. **L2/L6 均匀平板自吸收辐射传输**（[self_absorption.py](file:///D:/Dev/Projects/ArSpecTwin/src/arspectwin/spectra/self_absorption.py)、[cr_research.py](file:///D:/Dev/Projects/ArSpecTwin/src/arspectwin/simulate/cr_research.py)）：提供隔离线均匀平板 `uniform_slab_isolated_v1` 与窄窗逐点 Voigt 网格均匀平板 `uniform_slab_grid_v1`，复用既有 `propagate_uniform_slab_on_grid`、`signed_line_center_optical_depth` 与 `compute_cr_physical_broadening`。

证据级别：**E2（解析极限与契约测试）/ E3（数值对照与窄窗网格交叉核验）**；含未标定的输运与几何假设（ $h_{\mathrm{L}}$ 、 $L_{\mathrm{eff}}$ 、 $\nu_{\mathrm{meta}}$ 、 $L_{\mathrm{esc}}$ ），不构成实验标定（E4–E6）或生产准入。

## 2. 物理公式与文献依据

### 2.1 冷离子 Bohm 壁损失参考频率（无磁场近似）

复用 `cold_ion_bohm_speed` 计算参考 Bohm 速度（Lieberman & Lichtenberg 2005, Ch. 6 & 10）：

$$
u_{\mathrm{B}} = \sqrt{\frac{e T_{\mathrm{e}}}{m_{\mathrm{Ar}}}}, \qquad \nu_{\mathrm{ion}, Z} = h_{\mathrm{L}} \sqrt{Z}\,\frac{u_{\mathrm{B}}}{L_{\mathrm{eff}}}
$$

其中 $m_{\mathrm{Ar}} = 39.948\ \mathrm{u}$ ， $Z \in \{1, 2\}$ 为离子电荷数， $h_{\mathrm{L}} \in (0, 1]$ 为鞘边密度比（默认 `0.5` ）， $L_{\mathrm{eff}}$ 为有效输运特征长度。该式忽略磁场约束、有限离子温度、电荷交换碰撞和多离子耦合，仅作为显式标注的开放边界参考。

### 2.2 线心光学厚度与 Voigt 均匀平板逃逸因子

线心光深复用 `signed_line_center_optical_depth`（Kunze 2009, Sec. 3.3）：

$$
\tau_0 = \frac{\lambda_0^4}{8\pi c} A_{ul} \left(\frac{g_u}{g_l} n_l - n_u\right) L\,\phi_{\mathrm{V}}(0; \sigma, \gamma)
$$

其中自洽辐射陷获默认取半平板厚度 $L_{\mathrm{esc}} = L / 2$ （也可经 `escape_length_m` 显式覆盖），并随每轮迭代的 $\mathrm{Ar\ I}$ 中性总数密度同步更新范德华（van der Waals）展宽。均匀平板线积分逃逸因子定义为（Ladenburg & Reiche 1913）：

$$
\Theta(\tau_0, a) = \int_{-\infty}^{\infty} \phi_{\mathrm{V}}(\lambda)\,\frac{1 - \exp\!\left[-\tau_0 \phi_{\mathrm{V}}(\lambda) / \phi_{\mathrm{V}}(0)\right]}{\tau_0 \phi_{\mathrm{V}}(\lambda) / \phi_{\mathrm{V}}(0)}\,\mathrm{d}\lambda, \qquad a = \frac{\gamma}{\sqrt{2}\,\sigma}
$$

数值实现见 `voigt_slab_escape_factor`： $\tau_0 \le 0$ 钳制为 `1.0` （无增益平板契约，负光深另行计数）；纯洛伦兹极限（ $\sigma = 0$ ）采用精确 Ladenburg–Reiche 表达式 $e^{-\tau_0/2}[I_0(\tau_0/2) + I_1(\tau_0/2)]$ （`scipy.special.ive`）；极薄区（ $\tau_0 < 10^{-6}$ ）采用精确二阶泰勒展开；一般 Voigt 情形采用变量变换 $u = u_{\mathrm{scale}}\tan\theta$ 的 96 点 Gauss–Legendre 求积（含洛伦兹翼尺度 $u_{\mathrm{wing}}$ ）。另保留 Mewe（1967）/ Boffard et al.（2009）经验式 `mewe_escape_factor`：

$$
\beta_{\mathrm{Mewe}}(\tau_0) = \frac{2 - \exp(-10^{-3}\tau_0)}{1 + \tau_0}
$$

### 2.3 自洽阻尼迭代

自洽模式在 $\ln\beta$ 空间执行阻尼 Picard 更新（第 0 步权重 `1.0` ，其后 `0.5` ， $\beta$ 钳制于 $[10^{-12}, 1]$ ），同时要求相对布居变化与原始 $\beta$ 相对变化均不超过 `trapping_rtol = 1e-6` ，否则显式抛出 `ValueError` 。

## 3. 软件接口与契约边界

| 层级 | 文件 | 变更要点 |
| --- | --- | --- |
| L1 | [atomic_dataset_solver.py](file:///D:/Dev/Projects/ArSpecTwin/src/arspectwin/kinetics/atomic_dataset_solver.py) | 抽出 `_assemble_radiative_matrix(..., escape_factors=None)` ；新增 `include_radiative: bool = True` |
| L1 | [dcms_boundary.py](file:///D:/Dev/Projects/ArSpecTwin/src/arspectwin/kinetics/dcms_boundary.py) | `DCMSBoundarySpec`、`compute_bohm_ion_wall_loss_s`、`mewe_escape_factor`、`build_wall_recycling_processes`、`solve_atomic_kinetic_dataset_open_boundary` |
| L2 | [self_absorption.py](file:///D:/Dev/Projects/ArSpecTwin/src/arspectwin/spectra/self_absorption.py) | 向量化 `voigt_slab_escape_factor` |
| L6 | [cr_research.py](file:///D:/Dev/Projects/ArSpecTwin/src/arspectwin/simulate/cr_research.py) | 新增可选 `boundary`、`forward.transfer`、`transfer_summary`、`boundary_diagnostics`；条件身份标签 `open-boundary-v1` 与状态 `OPEN_BOUNDARY_DCMS_RESEARCH_CANDIDATE` ；`truncation_passed=None` 等不继承闭合 0D 域 |
| 后端 | [cr_research_archive.py](file:///D:/Dev/Projects/ArSpecTwin/backend/cr_research_archive.py) | `_validate_bound_identity` 同步将 `result.input.boundary is not None` 计入 `has_state_ext` |
| CLI | [core.py](file:///D:/Dev/Projects/ArSpecTwin/src/arspectwin/cli_commands/core.py) | `cr-research` 新增 `--ion-loss-length-m`、`--ion-wall-loss-s`、`--metastable-wall-loss-s`、`--escape-mode`、`--escape-length-m`、`--transfer` |
| 前端类型 | [api.generated.ts](file:///D:/Dev/Projects/ArSpecTwin/frontend/src/api/generated/api.generated.ts) | 经 `python -m scripts.generate_openapi_types` 同步 OpenAPI 类型 |

默认请求（ `boundary=None, forward.transfer=None` ）不改变任何计算路径、身份哈希或 JSON 序列化字段（均声明 `exclude_if=lambda value: value is None` ）。`uniform_slab_grid_v1` 要求 `forward.policy='physical_voigt_v1'` 且受 300,000 区间上限约束；宽波段 `200–1100 nm` 推荐 `uniform_slab_isolated_v1` 。

## 4. DCMS 定量消融与扫参结果

统一基准输入：模型 `crv13_mcelroy45_r494_integrated_research_candidate` （数据集 SHA-256 `eb1943c1e99e89e3f7a9c807347347ea2f3a4f3453e690d6c70be93673deaff5` ）， $p = 0.55\ \mathrm{Pa}$ 、 $T_{\mathrm{g}} = 400\ \mathrm{K}$ （ $n_{\mathrm{Ar}} = 9.959 \times 10^{19}\ \mathrm{m^{-3}}$ ）、 $n_{\mathrm{e}} = 5 \times 10^{16}\ \mathrm{m^{-3}}$ 、 $L = 0.05\ \mathrm{m}$ 、默认 $L_{\mathrm{eff}} = 0.02\ \mathrm{m}$ 、 $h_{\mathrm{L}} = 0.5$ 、 $\nu_{\mathrm{meta}} = 1000\ \mathrm{s^{-1}}$ 、 $L_{\mathrm{esc}} = 0.025\ \mathrm{m}$ 、 `trapping_scope='ar1_ground_and_4s'` 。

### 4.1 四阶段单因素消融（ `S0`–`S3` ）

| 工况与阶段 | `Ar I` 份额 | `Ar II` 份额 | $n_i / n_{\mathrm{e}}$ | $n_{4\mathrm{s,meta}}$ ( $\mathrm{m^{-3}}$ ) | $n_{4\mathrm{s,res}}$ ( $\mathrm{m^{-3}}$ ) | 迭代 / 陷获跃迁 | $\tau_0$ (`811.75`) / $T$ | `811.75 / 750.59` | `434.93 / 750.59` | 首位谱线 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `2.0 eV` `S0_closed_thin` | 0.057489 | 9.109e-1 | — | 1.325e14 | 8.963e10 | — | — | 8.0158 | 26.445 | Ar II `434.93 nm` |
| `2.0 eV` `S1_wall_bohm` | 0.999993 | 7.011e-6 | 0.0140 | 2.092e15 | 1.421e12 | 1 / 0 | — | 7.3573 | 3.202e-6 | Ar I `811.75 nm` |
| `2.0 eV` `S2_wall_trapping` | 0.999992 | 7.707e-6 | 0.0154 | 2.298e15 | 5.207e13 | 14 / 64 | — | 6.1200 | 2.678e-6 | Ar I `811.75 nm` |
| `2.0 eV` `S3_wall_trapping_slab` | 0.999992 | 7.707e-6 | 0.0154 | 2.298e15 | 5.207e13 | 14 / 64 | 0.1445 / 0.9510 | 5.8206 | 2.679e-6 | Ar I `811.75 nm` |
| `2.5 eV` `S0_closed_thin` | 0.004801 | 6.136e-1 | — | 5.036e13 | 2.993e10 | — | — | 9.1021 | 292.52 | Ar II `434.93 nm` |
| `2.5 eV` `S1_wall_bohm` | 0.999951 | 4.906e-5 | 0.0977 | 8.990e15 | 5.367e12 | 1 / 0 | — | 7.9691 | 3.055e-5 | Ar I `811.75 nm` |
| `2.5 eV` `S2_wall_trapping` | 0.999948 | 5.183e-5 | 0.1032 | 9.870e15 | 1.997e14 | 15 / 66 | — | 7.0469 | 2.403e-5 | Ar I `811.75 nm` |
| `2.5 eV` `S3_wall_trapping_slab` | 0.999948 | 5.183e-5 | 0.1032 | 9.870e15 | 1.997e14 | 15 / 66 | 0.6187 / 0.8141 | 5.7392 | 2.404e-5 | Ar I `811.75 nm` |

关键物理观测（ `2.0 eV` ）：

- **壁损失主导价态翻转**：由 `S0` 至 `S1` ， `Ar II` 从 `91.09%` 降至 `7.01×10⁻⁶` ，主谱线由 Ar II 蓝区切回 `Ar I 811.75 / 912.55 / 763.72 nm` ，连续谱/线辐射比从 `1.76%` 降至 `3.32×10⁻⁸` 。
- **自洽辐射陷获抬升共振态**：`S2` 中 `effective_tau0_1s4 = 65.62` （ $\beta = 0.0381$ ）、 `effective_tau0_1s2 = 248.71` （ $\beta = 0.0140$ ）， $n_{4\mathrm{s,res}}$ 升高 **36.6×**（ $1.42 \times 10^{12} \to 5.21 \times 10^{13}\ \mathrm{m^{-3}}$ ）， `750.59 nm` 增强 `+31.4%` ， `811.75 nm` 增强 `+9.3%` 。
- **均匀平板自吸收**：`S3` 下 `750.59 nm` 保持光学薄（ $\tau_0 = 2.91 \times 10^{-4}$ ， $T = 0.9999$ ）， `811.75 nm` 衰减 `4.9%` （ `2.5 eV` 时衰减 `18.6%` ）， `763.72 nm` 衰减 `2.2%` ， `912.55 nm` 衰减 `1.8%` 。全谱（含 VUV 共振线）薄辐射 `111.09 → 1.97 W m⁻² sr⁻¹` （最大 $\tau_0 = 497.42$ ， `60` 条线 $\tau_0 > 0.1$ ， `16,806` 条负光深反转线钳制为无增益并显式计数）； `200–1100 nm` 带内总辐射 `0.3780 → 0.3738 W m⁻² sr⁻¹` （ `-1.11%` ）。
- 矩阵归一化残差均在 $10^{-26}\text{–}10^{-22}$ 量级，总密度相对误差 $\le 6.6 \times 10^{-16}$ 。

### 4.2 12 工况 $T_{\mathrm{e}} \times L_{\mathrm{eff}}$ 扫参（ `S3` 模式）

| $T_{\mathrm{e}}$ (eV) | $L_{\mathrm{eff}}$ (m) | `Ar II` 份额 | $n_i / n_{\mathrm{e}}$ | $\nu_{\mathrm{ArII}}$ ( $\mathrm{s^{-1}}$ ) | $n_{4\mathrm{s,meta}}$ ( $\mathrm{m^{-3}}$ ) | 迭代 | $\tau_0$ (`811.75`) / $T$ | $\tau_0$ (`763.72`) / $T$ | `811.75 / 750.59` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.5 | 0.01 | 2.883e-7 | 0.0006 | 95169.7 | 2.112e14 | 10 | 0.0133 / 0.9953 | 0.0059 / 0.9979 | 5.5238 |
| 1.5 | 0.02 | 5.766e-7 | 0.0011 | 47584.9 | 2.112e14 | 10 | 0.0133 / 0.9953 | 0.0059 / 0.9979 | 5.5238 |
| 1.5 | 0.05 | 1.441e-6 | 0.0029 | 19033.9 | 2.112e14 | 10 | 0.0133 / 0.9953 | 0.0059 / 0.9979 | 5.5238 |
| 2.0 | 0.01 | 3.853e-6 | 0.0077 | 109892.5 | 2.298e15 | 14 | 0.1445 / 0.9510 | 0.0638 / 0.9779 | 5.8206 |
| 2.0 | 0.02 | 7.707e-6 | 0.0154 | 54946.3 | 2.298e15 | 14 | 0.1445 / 0.9510 | 0.0638 / 0.9779 | 5.8206 |
| 2.0 | 0.05 | 1.927e-5 | 0.0384 | 21978.5 | 2.298e15 | 14 | 0.1445 / 0.9510 | 0.0638 / 0.9779 | 5.8206 |
| 2.5 | 0.01 | 2.591e-5 | 0.0516 | 122863.6 | 9.870e15 | 15 | 0.6187 / 0.8141 | 0.2733 / 0.9104 | 5.7392 |
| 2.5 | 0.02 | 5.183e-5 | 0.1032 | 61431.8 | 9.870e15 | 15 | 0.6187 / 0.8141 | 0.2733 / 0.9104 | 5.7392 |
| 2.5 | 0.05 | 1.296e-4 | 0.2580 | 24572.7 | 9.869e15 | 15 | 0.6186 / 0.8141 | 0.2733 / 0.9104 | 5.7393 |
| 3.0 | 0.01 | 6.830e-5 | 0.1360 | 134590.3 | 2.617e16 | 16 | 1.6358 / 0.6101 | 0.7228 / 0.7883 | 5.2955 |
| 3.0 | 0.02 | 1.366e-4 | 0.2720 | 67295.1 | 2.617e16 | 16 | 1.6357 / 0.6101 | 0.7227 / 0.7883 | 5.2956 |
| 3.0 | 0.05 | 3.414e-4 | 0.6800 | 26918.1 | 2.616e16 | 16 | 1.6353 / 0.6102 | 0.7226 / 0.7883 | 5.2959 |

诊断解读：在给定 `ne = 5e16 m^-3` 和无磁场 Maxwellian EEDF 假设下， $n_i / n_{\mathrm{e}}$ 随 $L_{\mathrm{eff}}$ 近似线性增大（电离源固定、壁损失 $\propto L_{\mathrm{eff}}^{-1}$ ），在 $T_{\mathrm{e}} = 3.0\ \mathrm{eV}$ 、 $L_{\mathrm{eff}} = 0.05\ \mathrm{m}$ 时达 `0.6800` ； `n_4s_meta` 对 $L_{\mathrm{eff}}$ 几乎不敏感（电子碰撞淬灭主导）。真实磁控溅射在更低有效电子温度下维持 $n_i / n_{\mathrm{e}} \approx 1$ 需引入磁场约束降低的有效壁损失因子或非麦克斯韦/双麦克斯韦高能电子尾（后续工作）。

### 4.3 窄窗逐点 Voigt 网格交叉核验（ `Te = 2.0 eV, L_eff = 0.02 m` ）

| 谱线 | 窗口 (nm) | 网格区间数 | 网格最大 $\tau$ | 隔离线 $\tau_0$ | 网格出射辐射 ( $\mathrm{W\,m^{-2}\,sr^{-1}}$ ) | 隔离线出射辐射 ( $\mathrm{W\,m^{-2}\,sr^{-1}}$ ) | 比值（网格 / 隔离） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ArI 811.75 nm` | `811.35–812.15` | 6,935 | 0.144435 | 0.144469 | 0.055372398 | 0.055372804 | `0.9999927` |
| `ArI 750.59 nm` | `750.20–751.00` | 7,497 | 0.00029129 | 0.00029130 | 0.009512073 | 0.009513262 | `0.9998750` |

两种传输实现对孤立谱线的相对一致性达到 **7.3 ppm**（ `811.75 nm` ）与 **0.0125%**（ `750.59 nm` ）。

### 4.4 44 条高置信度 NIST 异常辐射跃迁在 DCMS 光谱中的占比

基于只读审计 `outputs/r4-9-3/nist-and-coronal-recheck.json` （SHA-256 `ecdc07b9265fda43ad1b3d1efdca1175d8163b8f8762939f92c5cfbc3a413272` ），在 `Te = 2.0 eV, L_eff = 0.02 m, S3` 工况的 `200–1100 nm` 波段内：

- **44 条高置信度异常中 25 条落入 `200–1100 nm`**，合计贡献 **`0.047003 / 0.373836 W m⁻² sr⁻¹`（占带内总出射辐射 `12.57%` ）**。
- 前两位：`fac82_rad:ArI:AKD82_F031->ArI:T02` （ `434.92 nm` ， **`2.40%`** ）、 `fac82_rad:ArI:AKD82_F020->ArI:T06` （ `1057.90 nm` ， **`2.32%`** ）。这为第二阶段优先核准高权重辐射跃迁提供了明确量化依据。

## 5. 验证结果与复算命令

### 5.1 本轮工程与测试验收

- `ruff check --no-cache .`：通过（0 错误）。
- `mypy src backend`：通过（573 个源文件，0 错误）。
- `python -m scripts.audit_package_imports --check`：通过（V0.3 与 L0–L6 边界无违规）。
- `pytest` 定向（9 个测试文件，含 `test_r410_dcms_open_boundary.py` 5 项、Check 11 OpenAPI、Check 13 重复守卫及全部 19 项架构检查）：**89 passed**，1 warning（34.57 s）。
- `python -m arspectwin.verify`：全栈通过（Ruff、`mypy` 573 文件、48 项后端测试、`oxlint` 0/0、`tsc -b && vite build`）。
- `npm --prefix frontend run test`：**45 passed**，0 failed。
- CLI 冒烟验证：退出码 `0` ，输出 `OPEN_BOUNDARY_DCMS_RESEARCH_CANDIDATE` 、 `82,655` 线。

### 5.2 任意 DCMS 工况命令行调用

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:PYTHONPATH = ''
.venv\Scripts\python.exe -m arspectwin.cli cr-research `
  --model-id crv13_mcelroy45_r494_integrated_research_candidate `
  --asset-root outputs/r4-9-4/asset-root `
  --te 2.0 --ne 5e16 --total 9.959e19 --los-m 0.05 `
  --min-nm 200 --max-nm 1100 `
  --gas-temp-k 400 --pressure-pa 0.55 --pressure-eos heavy_ideal_gas `
  --ion-loss-length-m 0.02 --metastable-wall-loss-s 1000 `
  --escape-mode voigt_slab_self_consistent_v1 `
  --transfer uniform_slab_isolated_v1 `
  --source-only --out outputs/r4-10/dcms-custom.json
```

完整消融与扫参复算：

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:PYTHONPATH = ''
.venv\Scripts\python.exe -m scripts.r410_dcms_source_study
```

### 5.3 本地产物清单（未入库 `outputs/r4-10/` ）

| 文件 | 大小（字节） | SHA-256 |
| --- | --- | --- |
| `outputs/r4-10/dcms-study/summary.json` | 121,372 | `c1d248a4bd07aed63b2e9f2b723923bb208887b470851145e4ffdbeb8317fa93` |
| `outputs/r4-10/dcms-study/dcms_te2p0_leff0p02_source_spectrum.csv` | 9,725,899 | `86efc7274e8e18e28be1e339a481fd1512da3b9a1c7ee6e94f2d6722b23c92f4` |
| `outputs/r4-10/dcms-study/dcms_te2p0_leff0p02_result.json` | 42,341,716 | `7c3e221db9bbcdee1a066ee89160e8acb3e655449e2b979ed09718809ad6cf33` |
| `outputs/r4-10/cli-smoke.json` | 39,095,164 | `6133d6d5aeac5a0102843e74732d1f56a348036b7802a82e85aae42691a1701a` |

## 6. 局限性与第二阶段建议

1. **辐射数据精度**：44 条高置信度 NIST 差异线占 `200–1100 nm` 带内总辐射 `12.57%` ，其中 `434.92 nm` （ `F031→T02` ）和 `1057.90 nm` （ `F020→T06` ）居前；需逐条核准能级身份后再在独立研究候选中替换。
2. **磁化输运与 EEDF**：当前采用无磁场 Bohm 壁损失与单温麦克斯韦 EEDF，固定 $n_{\mathrm{e}}$ 下 $n_i / n_{\mathrm{e}}$ 偏低；第二阶段可评估双麦克斯韦/热电子尾、磁场约束系数以及 `F019` 复合回流通道核查。
3. **几何与谱线重叠**：均匀平板模型忽略靶前/基片轴向梯度、金属溅射原子（Al/Cu/Ti）淬灭/电荷交换与高密度线翼重叠；宽波段 `physical_voigt_v1` 仍受 300,000 区间上限约束。
4. **工程交付边界**：Web 工作台 UI 暂未暴露新增的 `boundary`/`transfer` 表单字段，仅 CLI/Python/REST API 与类型定义就绪；归档前端绑定与跨资产根独立复算待第二阶段按需补全。

## 7. 参考文献

1. Lieberman, M. A. & Lichtenberg, A. J., *Principles of Plasma Discharges and Materials Processing*, 2nd ed., Wiley, 2005 (Ch. 6, Ch. 10).
2. Mewe, R., *Relative intensity of helium spectral lines as a function of electron temperature and density*, Br. J. Appl. Phys. 18, 107 (1967).
3. Boffard, J. B., Jung, R. O., Lin, C. C. & Wendt, A. E., *Measurement of metastable and resonance level densities in rare-gas plasmas by optical emission spectroscopy*, Plasma Sources Sci. Technol. 18, 034005 (2009).
4. Kunze, H.-J., *Introduction to Plasma Spectroscopy*, Springer, 2009 (Sec. 3.3).
5. Ladenburg, R. & Reiche, F., *Über selektive Absorption*, Ann. Phys. 347, 181 (1913).
