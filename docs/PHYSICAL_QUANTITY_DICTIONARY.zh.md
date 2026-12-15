# ArSpecTwin 权威物理量与单位字典（V0.8-R1）

- **生效阶段**：V0.8-R1（2026-12-15，依据负责人裁决 D-R1-01 / D-R1-02 / D-R1-03）
- **权威代码注册表**：`src/arspectwin/simulate/scientific_spec.py::PHYSICAL_QUANTITY_DICTIONARY`
- **硬原则**：每个暴露给用户的科学输入字段必须拥有唯一物理定义、明确单位、适用域与互斥约束，并在对应布居模型中产生可验证的物理响应；禁止同一字段名在不同分支承担两种不同物理定义。

## 1. 温度类物理量（严禁混用）

| 标准字段名 | 符号 | 单位 | 物理含义 | 适用域 |
|---|---|---|---|---|
| `excitation_temperature_eV` | $T _ {\mathrm{exc}}$ | `eV` | Ar I 有效玻尔兹曼激发温度 | `(0.1, 10.0] eV` |
| `ar_ii_excitation_temperature_eV` | $T _ {\mathrm{exc,II}}$ | `eV` | Ar II 独立玻尔兹曼激发温度（不默认等于 $T _ {\mathrm{exc}}$ ） | `(0.2, 15.0] eV` |
| `electron_temperature_eV` | $T _ e$ | `eV` | 驱动 Maxwellian CR 与连续谱的电子温度 | `[1.0, 5.0] eV`（M2 查表）；`(0.1, 25.0] eV`（宽波段） |
| `gas_temperature_K` | $T _ g$ | `K` | 重粒子平动气体温度（热多普勒与范德瓦尔斯展宽） | `[100, 20000] K` |
| `n2_rotational_temperature_K` | $T _ {\mathrm{rot}}$ | `K` | N₂ $C^3\Pi _ u\,(v'=0)$ 转动玻尔兹曼温度 | `[150, 3000] K` |

## 2. 粒子密度、柱密度与光程（体密度与柱密度严禁混用）

| 标准字段名 | 符号 | 单位 | 物理含义 | 适用布居分支 | 互斥字段 |
|---|---|---|---|---|---|
| `neutral_argon_density_m3` | $n _ {\mathrm{Ar}}$ | `m⁻³` | 中性氩基态参考体密度 | `boltzmann_neutral_gas`、`reduced_cr_*` | `total_upper_column_density_m2` |
| `electron_density_m3` | $n _ e$ | `m⁻³` | 自由电子体密度 | `reduced_cr_*`、A1 Stark、A3 连续谱 | — |
| `line_of_sight_m` | $L$ | `m` | 均匀视线光程（均匀时 $N _ u = n _ u L$ ） | `boltzmann_neutral_gas`、`reduced_cr_*`、`ar_n2` | `boltzmann_upper_column` 下不作为发射归一化输入 |
| `total_upper_column_density_m2` | $N _ {\mathrm{upper}}$ | `m⁻²` | 选定 Ar I 上能级总柱密度 | `boltzmann_upper_column` | `neutral_argon_density_m3` |
| `n2_upper_v0_column_density_m2` | $N _ {\mathrm{upper}}(v'=0)$ | `m⁻²` | N₂ $C^3\Pi _ u\,(v'=0)$ 上能级总柱密度 | `molecular_rotational_boltzmann`、`ar_n2` | — |

## 3. Ar II 相对含量物理量拆分（D-R1-02 正式裁决）

原字段 `ar_ii_ion_fraction` 因在两分支中分别表示体密度比与上态柱密度比且与单电离比例混淆，现拆分为三个无歧义标准字段；`ar_ii_ion_fraction` 仅作为 `BroadbandForwardParameters` 历史五组重放兼容别名保留，并在全部入口统一允许 `0.0`（表示零 Ar II 贡献，不再抛出未捕获异常）：

| 标准字段名 | 数学定义 | 值域 | 适用分支 | 互斥字段 |
|---|---|---|---|---|
| `ar_ii_to_ar_i_density_ratio` | $r = n _ {\mathrm{Ar}^+} / n _ {\mathrm{Ar}}$ | $[0, 10]$ | `boltzmann_neutral_gas` | `single_ionization_fraction`、`ar_ii_to_ar_i_upper_column_ratio` |
| `single_ionization_fraction` | $x = n _ {\mathrm{Ar}^+} / (n _ {\mathrm{Ar}} + n _ {\mathrm{Ar}^+})$ ，换算 $r = x / (1 - x)$ | $[0, 1)$ | `boltzmann_neutral_gas` | `ar_ii_to_ar_i_density_ratio`、`ar_ii_to_ar_i_upper_column_ratio` |
| `ar_ii_to_ar_i_upper_column_ratio` | $N _ {u,\mathrm{II}} / N _ {u,\mathrm{I}}$ | $[0, 10]$ | `boltzmann_upper_column` | `ar_ii_to_ar_i_density_ratio`、`single_ionization_fraction` |

换算关系（由 `ion_density_ratio_from_ionization_fraction` 与 `ionization_fraction_from_ion_density_ratio` 提供唯一实现）：

$$
r = \frac{x}{1 - x}, \qquad x = \frac{r}{1 + r}
$$

## 4. 两种 Ar 玻尔兹曼归一化公式对照（D-R1-01）

- **`boltzmann_neutral_gas`（截断配分函数体密度锚定）**：

$$
N _ u = n _ {\mathrm{Ar}} L \frac{g _ u \exp(-E _ u / k _ B T _ {\mathrm{exc}})}{Z _ {\mathrm{trunc}}(T _ {\mathrm{exc}})}
$$

- **`boltzmann_upper_column`（选定上能级总柱密度归一化）**：

$$
N _ u = N _ {\mathrm{upper}} \frac{g _ u \exp(-E _ u / k _ B T _ {\mathrm{exc}})}{\sum _ {j \in \mathrm{upper}} g _ j \exp(-E _ j / k _ B T _ {\mathrm{exc}})}
$$

两种模式通过 `ScientificModelSpec` 判别联合严格隔离，严禁未参与计算的字段静默通过或仅影响哈希而不改变物理光谱。
