# R4.12 自洽 DCMS 放电求解、物理能损模型、原子数据精化与跨项目联动

日期：2027-01-02（Asia/Shanghai） · 分支：`codex/r4-12-dcms-self-consistent`（基线 `08b5735f59d62cb5aa0c985cc1a1436db0e151c9`）

本轮在不改动冻结模型、默认 `crv12_306state`、`configs/models/*`、`data/manifests/*`、`.gitattributes`、`EXP-AR-v1.0.0` 及 `PVDPlasmaTwin` 仓库的前提下，首次在 585 态综合研究候选（`crv13_mcelroy45_r494_integrated_research_candidate`）上实现无需反向调整壁损失率、同时满足准中性与电子功率平衡（含 `voigt_slab_self_consistent_v1` 自洽辐射陷获）的联合求解闭环，并交付物理驱动能损、NIST 精化研究候选、288 工况多因素参数域与 `PVDPlasmaTwin` 真实跨进程联动。全部新增能力均标为 `research_only=True`、`simulation_assumption_only=True`、`production_admission=False`、`experimental_validation=False`。

## 1. 联合求解器与连续温度策略（WP1）

新增版本化请求/结果契约 `dcms-global/2`（[dcms_global.py](../src/arspectwin/simulate/dcms_global.py)），完整保留 `dcms-global/1` 向后兼容（仍严格拒绝 `joint_solve`、`physics_power`、连续温度策略及非 `MODEL_ID` 模型）。在连续电子温度策略 `continuous_upsilon_logte_v1`（默认）与 `continuous_upsilon_te_v1` 上，联合求解：

$$
\begin{cases}
\sum_z z n_z(T_{\mathrm{e}}, n_{\mathrm{e}}) - n_{\mathrm{e}} = 0 \\
P_{\mathrm{abs}} - P_{\mathrm{loss}}(T_{\mathrm{e}}, n_{\mathrm{e}}) = 0
\end{cases}
$$

- **零光谱插值**：每个试探点 $(T_{\mathrm{e}}, n_{\mathrm{e}})$ 均重新组装并求解完整 585 态开放边界 CR 矩阵，最终光谱从收敛点 $(T_{\mathrm{e}}^{\ast}, n_{\mathrm{e}}^{\ast})$ 实算得到。
- **数值稳健性与零近似加速**：在 $(T_{\mathrm{e}}, \ln n_{\mathrm{e}})$ 空间跟踪上升/下降（`rising`/`falling`）分支，自动报告多解（`multiple_solutions`）、折点跃迁（`fold_transitions`）与分支中断（`branch_discontinuity`），延续 `CHARGE_SIGN_FLOOR = 1e-8` 拦截极低密度舍入假根；`two_temperature_ideal_gas` 下自动裁剪上界密度以保障正中性密度。引入局部锚点分支跟踪（`_track_branch_root_at_te`）与同 $T_{\mathrm{e}}$ 评估缓存（`eval_cache`），在不引入任何物理近似的前提下减少重复求解。
- **残差门禁差异说明**：联合求解默认 `charge_rtol = 1e-4`；单节点 `_node()` 仍保持严格 `1e-6` 门禁，因此个别靠近 `direct_constrained_row_fallback` 切换点（约 `4e-6` 阶跃）的单节点回放会诚实返回 `failed`。

### 1.1 三组 Voigt 自洽陷获闭合代表工况（585 态）

证据目录：`outputs/r4-12/multifactor-study/run-3l76g2fw/showcase_closed_discharges.json` 与理论源谱 `cyl_b003_self_consistent_theory.csv`。

| 工况名 | 输运模式与输入功率 | $T_{\mathrm{e}}$ (eV) | $n_{\mathrm{e}}$ ($\mathrm{m^{-3}}$) | $P_{\mathrm{req}}$ (W) | 相对电荷残差 | 电子粒子相对残差 | 原子内能相对残差 | 陷获迭代 | $\tau_0(811.75)$ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `cyl_B003_20W_voigt` | `cylinder_bohm_magnetized_v1`, 0.03 T, 20 W | 3.64726 | $7.33227 \times 10^{16}$ | 19.99902 | $1.16 \times 10^{-6}$ | $2.04 \times 10^{-5}$ | $1.04 \times 10^{-14}$ | 17 | 3.8748 |
| `unmag_bohm_50W_voigt` | `bohm_unmagnetized_ref_v1`, $L_{\mathrm{eff}}=0.05\ \mathrm{m}$, 50 W | 3.12274 | $1.49658 \times 10^{17}$ | 50.00005 | $5.24 \times 10^{-11}$ | $3.90 \times 10^{-7}$ | $5.30 \times 10^{-14}$ | 17 | 2.0306 |
| `r411_842_1W_voigt` | `explicit_frequency` $842.3\ \mathrm{s^{-1}}$, 1 W（R4.11 连续性） | 1.99241 | $5.66682 \times 10^{16}$ | 1.00010 | $1.72 \times 10^{-10}$ | $3.46 \times 10^{-13}$ | $3.22 \times 10^{-14}$ | 14 | 0.1412 |

三组工况全部 `status=closed` 且 `trapping_converged=true`；在 `cyl_B003_20W_voigt` 中， `ArI_811p75 = 1.74681 W/(m²·sr)` 、 `ArI_750p59 = 0.37124 W/(m²·sr)` 、 `ArII_480p74 = 1.218e-4 W/(m²·sr)` 、 `ArII_434p93 = 2.185e-4 W/(m²·sr)` 。

## 2. 物理驱动能损、磁化输运与账本完整性守卫（WP2 + P2）

新增严格 L1 模块 [dcms_physics_models.py](../src/arspectwin/kinetics/dcms_physics_models.py) 并扩展 [dcms_boundary.py](../src/arspectwin/kinetics/dcms_boundary.py) 与 [dcms_ledger.py](../src/arspectwin/kinetics/dcms_ledger.py)：

- **弹性碰撞损失（`lxcat_puech_local_v1`）**：从本地只读原始文件 `data/raw/lxcat_puech_ar_complete_20260911.txt`（SHA-256 `8d46eb21c505edba1c30010cd5bfe99f8d456b94f589d57d59effd9b38bec918`，67 点，0–150 eV，未嵌入源码或测试）直接积分 Maxwellian / 双 Maxwellian 动量转移率与弹性能损系数，并同步输出 Lieberman 近似、尾分数与网格细化相对差（如 `cyl_B003_20W_voigt` 下 $K_{\mathrm{m}} = 1.083 \times 10^{-13}\ \mathrm{m^3\,s^{-1}}$ 、 $C_{\mathrm{el}} = 4.310 \times 10^{-36}\ \mathrm{W\,m^3}$ 、尾分数 $1.01 \times 10^{-17}$ 、细化差 $5.58 \times 10^{-5}$ ）。
- **浮动鞘层与二次电子（`floating_sheath_maxwellian_v1`）**：按 $(1-\gamma)^2$ 分子形式求解浮动鞘层电势（ $\gamma = 0$ 时约 $4.679\,T_{\mathrm{e}}$ 、总壁耗能约 $6.679\,T_{\mathrm{e}}$ ），并在 Hobbs–Wesson 空间电荷极限 $\gamma_{\mathrm{crit}} = 0.9692425362489342$ 处自动钳位；双 Maxwell 情况采用 `brentq` 求解零净电流电势；通过 `secondary_power_source` 区分外部阴极鞘层与已计入吸收功率，避免重复计数。
- **磁化圆柱输运（`cylinder_bohm_magnetized_v1`）**：支持 `bohm_diffusion_v1` 与 `classical_collisional_v1`，在 `cyl_B003_20W_voigt` 下给出磁化因子 `0.1630` 、 $h_{\mathrm{axial}} = 0.4174$ 、 $h_{\mathrm{radial,unmag}} = 0.3140$ 、 $\nu_{\mathrm{Ar^+}} = 55,634.3\ \mathrm{s^{-1}}$ 。
- **Kramers 韧致辐射与热复合俘获**：采用 $C_{\mathrm{ff}} = 1.536 \times 10^{-38} \sqrt{T_{\mathrm{e}}}\ \mathrm{W\,m^3}$ 与 $\varepsilon_{\mathrm{cap}} = 1.5 \langle T_{\mathrm{e}} \rangle$ （亦保留 `explicit` 覆写）。
- **P2 账本完整性守卫**：[dcms_ledger.py](../src/arspectwin/kinetics/dcms_ledger.py) 显式登记 `KNOWN_LEDGER_PROCESS_GROUPS`（含 `collisional_mixing`），输出 `process_groups_present`、`unaccounted_process_groups` 与 `ledger_process_groups_complete`；若存在未记账过程组则直接拒绝闭合。

## 3. 连续温度插值误差与 EEDF 能损分解

证据：`outputs/r4-12/multifactor-study/run-3l76g2fw/interpolation_error_study.json` 与 `eedf_energy_loss_comparison.json`。

| 检验项 | 工况 / 策略 | 结果 |
| --- | --- | --- |
| 节点复原 | $T_{\mathrm{e}} = 2.0, 3.0\ \mathrm{eV}$ ，`logte` 与 `te` | 物种密度与功率相对误差均为 `0.0` |
| 离网格策略差 | $1.875, 2.625, 3.125\ \mathrm{eV}$ （`logte` vs `te`） | Ar II 份额最大差 `0.211%` ， $P_{\mathrm{req}}$ 最大差 `0.120%` ，811/750 比值最大差 `0.020%` |
| 留一法（LOO）丢弃 `2.0 eV` | `continuous_upsilon_logte_v1` / `continuous_upsilon_te_v1` | $n_{\mathrm{e}}$ 误差 `13.52%` / `9.45%` ； $P_{\mathrm{req}}$ 误差 `13.12%` / `9.37%` ；811/750 误差 `0.144%` / `0.061%` |
| 留一法（LOO）丢弃 `3.5 eV` | `continuous_upsilon_logte_v1` / `continuous_upsilon_te_v1` | `logte` ： $n_{\mathrm{e}}$ 误差 `3.17%` 、 $P_{\mathrm{req}}$ 误差 `3.00%` 、811/750 误差 `0.041%` ； `te` ：诚实返回 `failed`（`charge root did not pass the relative residual gate: 3.7e-06`，触发单节点 `_node()` 严格 `1e-6` 门禁） |

在固定 $(T_{\mathrm{e}} = 2.0\ \mathrm{eV}, n_{\mathrm{e}} = 5 \times 10^{16}\ \mathrm{m^{-3}})$ 的 Maxwell / 双 Maxwell（ $T_{\mathrm{hot}} = 4.5\ \mathrm{eV}$ ）对照中， `f_hot` 从 `0.0` 升至 `0.10` 使所需吸收功率由 `0.3781 W` 增至 `3.2985 W`（约 **8.7×**）：激发净损失占比由 `84.26%` 降至 `50.84%`，电离占比由 `6.53%` 升至 `19.46%`，电子壁损失占比由 `8.53%` 升至 `29.60%`；在 20 W 自洽对照中，`f_hot = 0.02` 与 `0.05` 分别闭合于 `3.6626 eV / 7.125e16 m⁻³` 与 `3.6249 eV / 7.150e16 m⁻³`（`f_hot = 0.0` 与 `0.10` 在该 `12` 点扫描网格下返回 `no_solution`）。

## 4. Ar 原子数据精化与 VUV 偏差归因（WP3）

脚本 [r412_atomic_refinement.py](../scripts/r412_atomic_refinement.py) 基于只读父数据集 R4.9.4（SHA-256 `eb1943c1e99e89e3f7a9c807347347ea2f3a4f3453e690d6c70be93673deaff5`）与本地只读 `data/raw/nist_asd_ArI_vacuum_20261211.tsv` 构建独立研究候选 `crv13_mcelroy45_r412_nist_refined_candidate`（证据目录 `outputs/r4-12/atomic-candidate/run-svsk5dxm/`）：

- **能级交叉守卫与准入**：7 个满足 E1 余弦门禁与 NIST `Acc >= C` 的候选上能级中，贪心交叉过滤拒绝了 4 个与未平移 FAC82 邻态发生非正能隙交叉的态：`F060`（17 处交叉）、`F026`（6 处）、`F032`（5 处）、`F031`（1 处）。最终保留 **3 个 `5p` 能级**（`ArI:AKD82_F033` +0.09746 eV、`F034` +0.10223 eV、`F035` +0.10328 eV），无能级交叉。
- **联动更新与一致性验证**：替换 **10 条** NIST `B+/B/C+/C` 辐射跃迁 `Aki`（415.98–462.97 nm），同步重算 **1,252 条** 相关真空波长（**`max_rel_wavelength_gap_error_touched = 0.0`**；全库未改动旧线最大相对差 `4.58e-4`），重算 **1,513 对** 激发/退激发（最大详细平衡残差 **`2.22e-16`**）与 **6 对** 电离/TBR（独立 Saha–Boltzmann 残差 **`2.84e-14`**）。
- **68 条 $\lvert \Delta E \rvert > 1.0\ \mathrm{eV}$ 异常归因**：全部 68 条均为 `FAC82 → ArI:T01` 跃迁，共享几乎恒定的 `+1.09263 eV` 系统偏移（范围 `1.0926254–1.0926351 eV`）；本地 NIST 表无 `F096→T01` 的 `Aki` 数值。另构造内存级 $(E_{\mathrm{cal}} / E_{\mathrm{fac}})^3$ 缩放敏感度对照（68 条）。

### 4.1 三模型同工况 Voigt 自洽 DCMS 基准对照（0.55 Pa, 20 W, B = 0.03 T）

| 模型 | 状态 | $T_{\mathrm{e}}$ (eV) | $n_{\mathrm{e}}$ ($\mathrm{m^{-3}}$) | 415–455 nm 蓝区 ($\mathrm{W/(m^2\cdot sr)}$) | `ArI_811p75` | `ArI_750p59` |
| --- | --- | --- | --- | --- | --- | --- |
| `r494_baseline` | `closed` | 3.64726 | $7.33256 \times 10^{16}$ | 1.60106 | 1.74686 | 0.37125 |
| `r412_nist_refined` | `closed` | 3.64652 | $7.33727 \times 10^{16}$ | **1.27148（-20.59%）** | 1.76625（+1.11%） | 0.37531（+1.09%） |
| `vuv_e3_sensitivity` | `closed` | 3.64765 | $7.33102 \times 10^{16}$ | 1.59398（-0.44%） | 1.74491（-0.11%） | 0.36898（-0.61%） |

仅更新 3 个 `5p` 能级与 10 条 `Aki` 即可将蓝区 415–455 nm 积分辐射下调 `20.59%`，而自洽等离子体状态 $(T_{\mathrm{e}}, n_{\mathrm{e}})$ 漂移不足 `0.07%`；68 条 VUV `E^3` 缩放对 `ne` 的影响仅 `-0.021%`。上述新候选尚未写入 `configs/models/` 注册表，正式准入仍需负责人批准。

## 5. 多因素参数域、陷获对照与可辨识性（WP4）

证据目录：`outputs/r4-12/multifactor-study/run-3l76g2fw/`（[r412_multifactor_study.py](../scripts/r412_multifactor_study.py)）。扫描 `p ∈ {0.2, 0.55, 0.75, 1.0} Pa × P_abs ∈ {5, 15, 40, 100} W × B ∈ {0, 0.02, 0.05} T × f_hot ∈ {0, 0.05} × los_m ∈ {0.02, 0.05, 0.10} m`，共 **288 组多因素工况（96 组独立放电）**，其中 **有效闭合 141 组（47/96 组放电，超过 $\ge 100$ 验收目标）**，`no_solution` 49 组放电。

| 气压 (Pa) | 闭合放电数 / 总数 | 闭合工况行数 | 说明 |
| --- | --- | --- | --- |
| 0.20 | 0 / 24 | 0 / 72 | 诚实存在域边界：小腔体 $R = L = 0.05\ \mathrm{m}$ 下自洽 $T_{\mathrm{e}}$ 超过 R4.9.4 表上限 4.5 eV |
| 0.55 | 14 / 24 | 42 / 72 | 低功率/弱磁场部分超出域上限 |
| 0.75 | 17 / 24 | 51 / 72 | 主要域内闭合区 |
| 1.00 | 16 / 24 | 48 / 72 | 主要域内闭合区 |

141 组闭合工况范围： $T_{\mathrm{e}} \in [2.603, 3.992]\ \mathrm{eV}$ 、 $n_{\mathrm{e}} \in [1.568 \times 10^{16}, 6.517 \times 10^{17}]\ \mathrm{m^{-3}}$ 、Ar II 份额 `[1.04e-4, 4.79e-3]`、Ar III 份额 `[1.45e-10, 4.32e-7]`、4s 亚稳态密度 `[2.33e16, 9.10e16] m⁻³`、 `charge_rel_res <= 6.06e-5` 、 `power_rel_res <= 8.75e-4` 、弹性损失占比 `0.046–0.118%`、激发净损失 `46.1–61.3%`、电离 `12.6–17.7%`、壁损失 `23.2–37.4%`、 `811/750 ∈ [1.555, 6.123]` 、 $\tau_0(811.75) \in [0.585, 11.463]$ 。

- **6 对 Voigt 陷获 vs 光学薄对照**：3 组双双闭合（`0.55 Pa, 20 W, 0.03 T`：`811/750` 由 `3.565` 升至 `4.705`、`Te` `-0.0384 eV`、`ne` `+3.15%`；`1.0 Pa, 20 W, 0.03 T`：`3.454→4.364`、`Te` `-0.0546 eV`、`ne` `+5.98%`；`1.0 Pa, 40 W, 0.05 T`：`3.840→4.407`、`Te` `-0.0757 eV`、`ne` `+8.60%`）；2 组（`0.2 Pa, 15 W, 0.03 T` 与 `0.55 Pa, 20 W, 0.0 T`）均 `no_solution`；1 组（`0.55 Pa, 40 W, 0.03 T`）诚实记录为 `failed`（30 次 Picard 迭代未收敛， `max_rel_pop_change = 1.462e-5` ）。
- **局部雅可比 SVD 可辨识性分析**（标称点 `0.55 Pa, 20 W, 0.03 T, 0.05 m`，`escape=none`， $\pm 5\%$ 中心差分，参数 `(p_pa, p_abs, b_t, los_m)`，观测量 `[811/750, 763/750, 912/750, 811]`）：奇异值为 **`[1.1341, 0.8243, 0.02787, 1.4114e-5]`**，**条件数 `80,352.02`**，表明仅凭 3 条 Ar I 谱线比与 1 条绝对辐亮度严重病态，后续反演需引入自吸收/离子线或先验约束； `f_hot` 从 `0→0.02` 的单位前向灵敏度为 `[+0.0745, +0.0105, +0.0193, +0.0071]`。

## 6. `PVDPlasmaTwin` 跨项目真实联动（WP5）

纯文件契约桥接模块 [pvd_bridge.py](../src/arspectwin/simulate/pvd_bridge.py)（零 Python import 耦合，不修改 `PVDPlasmaTwin`）与 CLI 子命令 `pvd-bridge` 通过子进程调用只读 `D:\Dev\Projects\PVDPlasmaTwin\.venv\Scripts\python.exe` 生成真实 `PlasmaState 0.1.0` 与 `arspec_cr_request 0.1.0` 文件（证据 `outputs/r4-12/pvd-bridge/run-gw8xuzwr/`）：

- **域内闭合工况（`1.0 Pa, 20 W, R = L = 0.05 m`）**：`PVDPlasmaTwin` 合成全局模型给出 $T_{\mathrm{e}} = 3.87963\ \mathrm{eV}$ 、 $n_{\mathrm{e}} = 4.97242 \times 10^{16}\ \mathrm{m^{-3}}$ 。
  - `diagnostic_forward`：两种输入格式（`arspec_cr_request` vs `plasma_state`）电荷态密度与关键谱线**逐字段完全一致**；输出 `ArI_ground = 1.808e20`、`ArI_excited_pool = 1.481e17`、`ArII = 1.297e17`、`ArIII = 2.228e12` $\mathrm{m^{-3}}$ （经 `extra_charge_states_m3["Ar++"]` 无损保留，明确标注 `v01_species_registry_lossless = false`），并输出 $\pm 1\sigma$ （ $T_{\mathrm{e}} \pm 0.1\ \mathrm{eV}$ 、 $n_{\mathrm{e}} \pm 10\%$ ）及 `logte/te` 插值传播区间。
  - `discharge_self_consistent`（含 `voigt_slab_self_consistent_v1` 陷获）：返回 **`status=ok`**，闭合于 **$T_{\mathrm{e}} = 3.13281\ \mathrm{eV}$ 、 $n_{\mathrm{e}} = 8.45475 \times 10^{16}\ \mathrm{m^{-3}}$** （ $\Delta T_{\mathrm{e}} = -0.74682\ \mathrm{eV}$ 、 $\Delta n_{\mathrm{e}} / n_{\mathrm{e}} = +70.03\%$ 、 $P_{\mathrm{res}} = +6.02 \times 10^{-4}\ \mathrm{W}$ ）， `ArII = 8.455e16` 、 `ArIII = 4.559e11`（电荷份额 `1.08e-5`）、 `ArI_811p75 = 1.8862 W/(m²·sr)` 。
- **域外诚实拒绝（前期探测 `0.55 Pa, 50 W, R = L = 0.05 m`）**：`PVDPlasmaTwin` 给出 $T_{\mathrm{e}} = 4.54747\ \mathrm{eV}$ ，被 ArSpecTwin `[1.0, 4.5] eV` 域守卫正确拒绝（临时运行目录已清理）。

## 7. 复算命令与本地产物清单（未入库）

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:PYTHONPATH = ''
.venv\Scripts\python.exe -m scripts.r412_atomic_refinement
.venv\Scripts\python.exe -m scripts.r412_pvd_linkage_verify
.venv\Scripts\python.exe -m scripts.r412_multifactor_study
```

| 相对路径（`outputs/r4-12/` 下） | 大小（字节） | SHA-256 |
| --- | --- | --- |
| `atomic-candidate/run-svsk5dxm/comparison.json` | 4,487 | `2c83f03ef5e153e5cb1e5dac3e486b922f89e39bfde14b8b24d2dc28a740d567` |
| `atomic-candidate/run-svsk5dxm/dataset.json`（磁盘字节，CRLF） | 332,234,868 | `8401b80d19df2bb709c06ab8b819515a8172b4231cc609b27e8294f70e111185` |
| `atomic-candidate/run-svsk5dxm/manifest.json`（内含逻辑 LF SHA-256 `17244c0e...991d7`） | 611 | `394a4ec5cd17e1aa3f28e36d6e0ff8ea967b0d7779d0ac3845062eeaf9fe9f26` |
| `atomic-candidate/run-svsk5dxm/refinement-audit.json` | 12,067 | `41479f384905d970f990ab78047bc0190a8c777c4a1696b47d26dd3e8675bda6` |
| `multifactor-study/run-3l76g2fw/cyl_b003_self_consistent_theory.csv` | 4,034,056 | `5f86aa73744a342151367e647ff5a6a81edf1715f6e32e3faac7628e163e9e5e` |
| `multifactor-study/run-3l76g2fw/eedf_energy_loss_comparison.json` | 6,725 | `3af3b55b5b24b2729f20c82f5c44d8636c359cf7af2f4b9fadeff859b377eb6d` |
| `multifactor-study/run-3l76g2fw/identifiability_local_jacobian.json` | 1,325 | `c6ba521ce4d1ffa74eb35ed094c979bc923daa1ab286e32e10b32e5c025b4e3a` |
| `multifactor-study/run-3l76g2fw/interpolation_error_study.json` | 2,710 | `f554b843c5c0e1a1a5fe45f8afd28650a6ff81446ecabbabc5897a62cf059ec8` |
| `multifactor-study/run-3l76g2fw/multifactor_scan.csv` | 73,347 | `f01b23e2520066e7216bf4b6bdb4277154e131b7287f7f89a95929af1217b265` |
| `multifactor-study/run-3l76g2fw/multifactor_summary.json` | 3,605 | `0359f6fc0c2799625419dd99bb0844232db7922c0572d617570b305bf4c075c7` |
| `multifactor-study/run-3l76g2fw/showcase_closed_discharges.json` | 12,733 | `55c2eeb772ff1f8de8c5d940ea2db90114d34eae7b9e9f860033650e8ee3e303` |
| `pvd-bridge/run-gw8xuzwr/arspec_cr_request.json` | 6,905 | `104657c77fa1fe1c98bed3314f4997ba83c874b032b667ef2dc6bd731e7b01fc` |
| `pvd-bridge/run-gw8xuzwr/bridge_diagnostic_from_plasma_state.json` | 3,659 | `030fb460ecdf096a6fd224de85547d09788a9316cc2487bba88362acac9f8f6c` |
| `pvd-bridge/run-gw8xuzwr/bridge_diagnostic_from_request.json` | 4,084 | `b8b53e7968c053975337af63294bffcab3419bf9ccf5cf2ac80d3cd7eebae3b1` |
| `pvd-bridge/run-gw8xuzwr/bridge_self_consistent.json` | 2,946 | `2cda748017f3f2b2f76265fd9b75ac3a2c08a3a245ccfe12f861c618b38b5a29` |
| `pvd-bridge/run-gw8xuzwr/plasma_state.json` | 2,295 | `0497cb19d2673e57598efff2d0eeeb9d28c2d12468098c22396cdafe56f7502d` |
| `pvd-bridge/run-gw8xuzwr/plasma_state.npz` | 2,399 | `ce75ddd8be699a88cbe22a76dd5ed00b42c8a60c0127cc5a2959c9042b38dc5a` |
| `pvd-bridge/run-gw8xuzwr/summary.json` | 3,946 | `eea2bd6ec6a0be4d2b18312a1c228d5b894564132890ac3829606c77d66d55a6` |

## 8. 边界与未闭合风险

1. 本轮结果均为纯氩均匀零维理论模型与研究假设，**不构成实验标定或装置级预测准入**。
2. `0.20 Pa` 小腔体越过 4.5 eV 上限、`0.55 Pa / 40 W / 0.03 T` Voigt 30 次 Picard 未收敛（`1.462e-5`）、`LOO 3.5 eV` 下 `continuous_upsilon_te_v1` 触发单节点 `1e-6` 残差门禁（`3.7e-6`）及 `dataset.json` 文本 CRLF 写出导致与逻辑 LF 哈希不同均已如实登记，后续按需优化。
3. 雅可比条件数 `80,352.02` 显示纯 Ar I 线比反演病态；R4.12 精化候选与 `Ar++` 跨仓库原生契约扩展均待负责人审批。
4. `PR #93`（R4.10）与 `PR #94`（R4.11）保持开放未合并，本分支仅本地提交未推送。

## 9. 独立审查整改（针对 `ff63c53`）

固定提交 `ff63c53` 的全新独立只读审查返回 `REQUEST_CHANGES`（`Critical: 0 / Required: 4 / Suggestion: 9`），已在后续新提交中闭环全部 4 项 `Required` 与 `S4/S6/S8`：

- **[R1] 弹性碰撞能损核**：[dcms_physics_models.py](../src/arspectwin/kinetics/dcms_physics_models.py) 改为精确两项 Boltzmann / Fokker–Planck 核 $E (1 - T_{\mathrm{g}} / T_{\mathrm{e}})$ （双 Maxwell 各分量分别取值），满足 $T_{\mathrm{e}} = T_{\mathrm{g}}$ 严格零转移及常截面 $2 (T_{\mathrm{e}} - T_{\mathrm{g}}) \sigma_0 \bar{v}$ 解析极限。对既有 585 态主运行影响评估：弹性占比仅 `0.046%–0.118%` 且 `3.647 eV` 处差 `+0.38%` ，对总功率影响 `< 5e-6` ，故已归档 `outputs/r4-12/` 数值结论保持有效。
- **[R2] 电子功率过程组闭合守卫**：[dcms_global.py](../src/arspectwin/simulate/dcms_global.py) 显式以 `_ELECTRON_POWER_CLOSED_GROUPS` 拦截未纳入电子功率项的 `"effective"` 复合组（R4.9.4 数据集不含 `effective` 过程）。
- **[R3] 浮动鞘层壁面电子通量与钳位一致**：`floating_sheath_maxwellian_v1` 下按 Hobbs–Wesson 钳位后的 $\gamma_{\mathrm{eff}}$ 采用 $\Gamma_{\mathrm{e,w}} = \Gamma_{\mathrm{i,w}} / (1 - \gamma_{\mathrm{eff}})$ （注：将 $\gamma_{\mathrm{crit}}$ 代入非 SCL 表达式得到 $1.197\,T_{\mathrm{e}}$ ，为 SCL `~1.02 Te` 的上界近似；R4.12 全部 585 态主运行均为 $\gamma = 0$ ）。
- **[R4] HTTP 路径边界**：[scene_lab_cr_research.py](../backend/routers/scene_lab_cr_research.py) 禁止客户端传入自定义 `puech_manifest_path` / `puech_raw_path`（返回 HTTP `422`）。
- **[S4/S6/S8]**：[pvd_bridge.py](../src/arspectwin/simulate/pvd_bridge.py) 增加 `arrays_file` 目录越界校验与 `with np.load(...)` 上下文关闭；[r412_atomic_refinement.py](../scripts/r412_atomic_refinement.py) 校验激发/退激发温度轴一致并以 `newline="\n"` 写出 LF；[dcms_global.py](../src/arspectwin/simulate/dcms_global.py) 消除 `secondary_heating` 的 `-0.0` 并修复 `truncated` 跳出外层分支循环。
