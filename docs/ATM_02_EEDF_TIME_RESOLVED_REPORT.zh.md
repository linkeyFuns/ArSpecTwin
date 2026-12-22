# ATM-02：EEDF 与非 Maxwellian 时间分辨光谱报告

日期：2026-12-22。分支：`codex/atm02-eedf-time-resolved`；起始基线：`main@75a3735`（ATM-01 分支已推送并创建 PR #51，尚未合并）。本轮复用既有公开 Ar I 截面、`EnergyProbabilityDensity` 积分、Klein–Rosseland 逆速率、15 态 EEDF CR 装配与 `solve_transient_cr` 刚性瞬态求解器；未新增平行求解器、工作台或 API，未修改生产物理公式、常数、算法、容差、科学门禁或冻结 `contract_v2.py`。全部结果为 **unreviewed 参数化 EEDF 假设 + E2/E3 合成理论计算**，不宣称真实 EEDF、生产批准或 E4–E6 实验验证。

## 1. 本轮交付

1. 新增科学模块 `src/arspectwin/simulate/ar_eedf_theory.py`：
   - 等平均能量 EEDF 构造：Maxwellian、Druyvesteyn、双温混合（bi-Maxwellian）；
   - 分布统计/尾部概率、54 通道覆盖检查与速率族汇总；
   - 公开 15 态 EEDF CR 稳态/光谱工况封装（复用 `calculate_m2_eedf_source`）；
   - EEDF 稳态分块矩阵 `M_rad + n_e K_EEDF` 与两阶段瞬态 provider（复用 `build_eedf_collision_pairs`、`assemble_eedf_cr_network`、`solve_transient_cr`）；
   - 逐线积分辐亮度解析核对与 EEDF 网格收敛检查。
2. 新增实际计算脚本 `scripts/run_atm02_eedf_time_resolved.py`，输出配置、CSV、NPZ、校验摘要和 5 组 PNG/PDF/SVG 图谱到 `reports/atm02-eedf-time-resolved-20261222/`（本地受管产物目录，不入库）。
3. 新增定向测试 `tests/test_atm02_eedf_theory.py`（3 项）并在既有 EEDF 回归测试上验证无回归。

## 2. 分布与计算配置

基准等效温度 `T_e=2.0 eV`，对应平均电子能量 `3.0 eV`；三种分布的实测平均能量差异 `1.49e-7 eV`。共同网格为二次能量网格 `[0, 120] eV`、4001 点，`omitted_probability` 为解析尾质量声明而非自动重归一化。

| 分布 | 形状/参数 | 平均能量 (eV) | P(E>11.548 eV) | P(E>15.760 eV) | 声明尾概率 |
| --- | --- | --- | --- | --- | --- |
| `maxwellian_reference` | `T=2.0 eV` | 3.0 | 9.102e-3 | 1.270e-3 | 7.72e-26 |
| `druyvesteyn_same_mean` | `P∝sqrt(E)exp(-(E/α)^2)`, `α=4.05587 eV` | 3.0 | 1.418e-4 | 1.131e-7 | 0 |
| `bimaxwellian_same_mean` | `Tc=1.5 eV, Th=6.0 eV, w_hot=0.111111` | 3.0 | 3.225e-2 | 1.722e-2 | 1.18e-9 |

计算工况（公开 Ar I 15 态网络，复用 M2 公共数据绑定 12 个来源）：`ne=1e16 m^-3`，`n_Ar=1e21 m^-3`，光程 `0.05 m`，`beta_1s4=0.01`，`beta_1s2=0.1`，空气坐标、`745–815 nm`，`atomic_gap` 与 `nominal_threshold` 两种能隙口径各 3 分布，共 6 个工况。全部工况 `review_status="unreviewed"`。

## 3. 实际结果

### 3.1 EEDF 形状对速率与布居的影响（同平均能量）

以 Maxwellian 为基准（倍率 1）：

| 过程族 | Druyvesteyn / Maxwellian | bi-Maxwellian / Maxwellian |
| --- | --- | --- |
| 基态激发总和 | 4.05e-3 | 10.06 |
| 基态→4s | 5.29e-3 | 8.69 |
| 基态→4p | 9.50e-4 | 13.51 |
| 逐级激发 4s→4p | 1.115 | 0.915 |
| 4s 混合 | 0.796 | 1.176 |
| 基态→4s 逆速率 | 1.028 | 0.966 |
| 逐级逆速率 | 0.891 | 1.087 |
| 混合逆速率 | 0.783 | 1.184 |

结果清楚显示高能尾部的主导作用：等平均能量下，Druyvesteyn 尾部耗尽使高阈值基态激发降低约 2–3 个数量级；bi-Maxwellian 高能尾部增强使基态→4p 激发提高约 13.5 倍；但低于高阈值的逐级激发/混合及逆速率变化仅约 ±25%。不能仅用平均电子能量替代 EEDF 形状描述高阈值过程。

| 工况（`atomic_gap`） | 亚稳态 4s 分数 | 共振 4s 分数 | 4p 总分数 | 总积分线辐亮度 (W m^-2 sr^-1) |
| --- | --- | --- | --- | --- |
| Maxwellian | 7.182e-6 | 8.163e-8 | 2.787e-9 | 9.270e-2 |
| Druyvesteyn | 5.094e-8 | 3.509e-10 | 8.111e-12 | 2.507e-4 |
| bi-Maxwellian | 5.201e-5 | 7.656e-7 | 3.280e-8 | 1.077 |

亚稳态与 4p 布居、总发射强度对尾部高度敏感：Druyvesteyn 的总发射仅为 Maxwellian 的约 `1/370`，bi-Maxwellian 则为约 `11.6` 倍；亚稳态 4s 分数相差两个数量级以上。`atomic_gap` 与 `nominal_threshold` 两种口径在当前公开通道下对总辐亮度与亚稳态分数差异约为 `7e-7–8e-6` 相对量级（完整数据见 `atm02_gap_convention_effects.csv`），但该差异仅对当前映射通道成立，不代表所有能隙映射的普遍结论。

### 3.2 Maxwellian 极限、覆盖与积分检查

- Maxwellian EEDF 与既有 Maxwellian 15 态 M2 源对照：最大布居相对差异 `2.92e-6`，总积分线辐亮度相对差异 `2.17e-6`，确认 EEDF 路径在 Maxwellian 极限下与原有 15 态模型一致。
- 全部 6 工况覆盖 54 个碰撞通道：最大未覆盖概率 `2.69e-7`（限值 `1e-6`），最小表示概率 `0.9999999988`；所有通道 `tail_rate_error_bounded=false`，即“未覆盖概率通过检查”不等于“高能尾部速率误差已有可靠上界”，本报告不宣称尾部速率误差界。
- EEDF 网格收敛（代表性基态通道，2001/4001/8001 点）：Maxwellian 4001→8001 相对变化 `5.80e-6`，Druyvesteyn `5.08e-5`，bi-Maxwellian `8.97e-7`；2001 点对最细网格最大变化 `2.54e-4`（Druyvesteyn），故生产工况采用 4001 点并保留网格误差说明。
- 解析逐线辐亮度与 `atomic_cr_spectrum` 输出最大相对差异 `3.99e-16`；全部 6 个稳态工况相对残差 `< 1e-10`。

### 3.3 EEDF 脉冲/余辉瞬态

瞬态复用既有 `solve_transient_cr`（Radau，`rtol=1e-7`）：初始纯基态 Ar（`1e21 m^-3`）；脉冲 `1 ms`（等效 `Te=2.0 eV`、`ne=1e16 m^-3`），余辉 `20 ms`（等效 `Te=1.0 eV`、`ne=1e15 m^-3`），在脉冲/余辉切换点以 1 ns 阶跃表示。比较三组：MM（Maxwellian 脉冲→Maxwellian 余辉）、BM（bi-Maxwellian 脉冲→Maxwellian 余辉）、MD（Maxwellian 脉冲→Druyvesteyn 余辉）。

- 脉冲结束（1 ms）亚稳态分数：MM `7.18e-6`，BM `5.20e-5`（约 7.2 倍），MD 脉冲与 MM 相同 `7.18e-6`；总积分线辐亮度：MM `9.27e-2`，BM `1.077 W m^-2 sr^-1`。
- 余辉 1 ms（2 ms 总时刻）：MM 亚稳态 `1.11e-6`、总辐亮度 `1.60e-4`；BM `8.13e-6`、`1.13e-3`；MD `1.17e-6`、`1.59e-4`，此时余辉 EEDF 形状对亚稳态衰减刚开始显现。
- 余辉 4 ms（5 ms 总时刻）：MM 亚稳态 `1.62e-8`、总辐亮度 `9.47e-6`；MD（Druyvesteyn 余辉）亚稳态 `6.24e-9`、总辐亮度 `8.53e-7`，高能尾部缺失使余辉后期激发/发射更快衰减。
- 余辉结束（21 ms）：MM/BM 亚稳态 `1.13e-8`、总辐亮度 `8.80e-6`（趋于余辉准稳态）；MD 亚稳态 `2.66e-19`、总辐亮度 `3.61e-17`，说明在 Druyvesteyn 尾部假设下余辉高能电子几乎不能维持 4p 激发。
- 三组瞬态最大元素守恒误差 `1.57e-15`，最小原始布居 `0`（非负），全部采样有限。

### 3.4 图谱

`reports/atm02-eedf-time-resolved-20261222/atlas/` 下生成 5 组 PNG/PDF/SVG：

- `atm02a_distributions`：三种等平均能量 EEDF 概率密度（含 4s 亚稳态阈值 11.548 eV、电离阈值 15.760 eV 标线）；
- `atm02b_rates_populations`：速率族相对 Maxwellian 倍率与亚稳态/共振态/4p 布居分数；
- `atm02c_spectra`：15 态 Ar I 光谱辐亮度对照；
- `atm02d_gap_convergence`：能隙口径影响与 EEDF 网格收敛；
- `atm02e_transient`：脉冲/余辉亚稳态积累释放与总积分线辐亮度演化。

## 4. 科学边界与未解决问题

1. **EEDF 轨道仍为假设分布**：三种分布由解析形状显式声明，不代表由 Bolsig+/E/N 求得的真实 EEDF；本轮验证的是给定形状与截面下的速率/光谱/瞬态敏感性，不是真实放电 EEDF 预测。
2. **Ar II 无逐态 EEDF 截面**：本轮 EEDF 计算限于公开 Ar I 15 态网络；ATM-01 的 Ar II 23 态仍为 Maxwellian 参数化速率，未把 Ar II EEDF 影响纳入本轮，不能把 Ar I EEDF 结果外推为 Ar I/Ar II 联合 EEDF 结论。
3. **尾部速率误差无界**：`uncovered_probability <= 1e-6` 与 `tail_rate_error_bounded=false` 同时存在；高能尾部速率误差尚无严格界，下一阶段需对截面上限、外推和尾部不确定性做专门评估。
4. **映射/口径限制**：`atomic_gap` 与 `nominal_threshold` 在当前公开通道差异很小，但取决于 NGFSRDW/Puech 通道的真实阈值映射；EEDF 与 E/N 关系、电子能量平均与功率平衡仍未闭合。
5. **瞬态余辉简化**：脉冲/余辉切换使用 1 ns 数值阶跃，余辉电子密度采用声明的 `1e15 m^-3` 常数；真实余辉中 `Te/ne` 与 EEDF 形状会随时间耦合演化，需要后续自洽驱动模型或声明波形扫描。

## 5. 复现命令与产物

```powershell
.venv\Scripts\python.exe scripts\run_atm02_eedf_time_resolved.py
.venv\Scripts\python.exe -m pytest tests\test_atm02_eedf_theory.py tests\test_eedf_network.py tests\test_eedf_reverse_rates.py tests\test_v06_m2_eedf_scenes.py -q
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m mypy src backend
.venv\Scripts\python.exe -m arspectwin.verify
```

产物目录 `reports/atm02-eedf-time-resolved-20261222/runs/17480a40bb7b/`（每次运行签发独立 `run_id` 并写入 `runs/<run_id>/`；修正后本轮运行目录）：

- `config.json`、`verification.json`、`summary.json`
- `atm02_distributions.csv`、`atm02_cases_summary.csv`、`atm02_populations.csv`、`atm02_line_radiances.csv`
- `atm02_gap_convention_effects.csv`、`atm02_integration_convergence.csv`
- `atm02_spectra.npz`、`atm02_transient_evolution.csv`、`atm02_transient_states.npz`、`atm02_transient_summary.json`
- `atlas/atm02a_distributions.*`、`atm02b_rates_populations.*`、`atm02c_spectra.*`、`atm02d_gap_convergence.*`、`atm02e_transient.*`

## 6. 验证摘要与后续建议

- 定向测试 `tests/test_atm02_eedf_theory.py` 3 项通过；EEDF 网络/逆速率/M2 场景回归共 15 项通过；Ruff、mypy（503 源文件）、19 项架构守卫、`arspectwin.verify`、教材校验通过；冻结 `contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。
- 后续 ATM-03 建议：基于 ATM-01 23 态 + ATM-02 EEDF 形状参数构建批量理论光谱数据集；先以 Maxwellian 与声明 EEDF 形状为同模型恢复基准，再引入异模型/截面失配与盲测，避免把同模型自恢复当作真实诊断性能。
