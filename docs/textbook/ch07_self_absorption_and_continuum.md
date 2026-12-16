> [← 上一章：第 6 章 自发辐射、光学薄光谱与五大物理线型展宽](./ch06_emission_and_line_broadening.md) · [返回总目录](./README.md) · [下一章：第 8 章 宽波段多尺度合成中的科学计算工程 →](./ch08_multiscale_scientific_computing.md)

# 第 7 章 自吸收、均匀平板辐射传输与电子–离子连续谱

> **学习目标与学科坐标**
> - **核心工程问题**：当磁控溅射等离子体中 Ar I 4s 亚稳态大量积聚（光学薄假设失效）、或 HiPIMS 高功率脉冲激发大量 $\mathrm{Ar}^+$ 离子线与高电子密度连续谱背景时，如何在不破坏既有光学薄与标定门禁的前提下，构建数值稳定、物理可追溯的均匀平板辐射传输、逐线自吸收、Ar II 离子线与全 SI 连续谱模型。
> - **学科交叉**：辐射传输与发射光谱学（标量 RTE、受激发射负吸收、4s 自吸收、玻尔兹曼测温偏差、Biberman–Norman 复合连续谱）× 等离子体物理（磁控溅射亚稳态积聚、非 Saha 独立电离参数化）× 科学计算与软件工程（`-expm1(-tau)/tau` 消除灾难性抵消、`np.clip(x, 0, 700)` 下溢保护、显式 $\tau$ 哈希绑定与标定阻断红线）。
> - **源码主线**：`src/arspectwin/spectra/transfer.py`、`src/arspectwin/spectra/self_absorption.py`、`src/arspectwin/spectra/tau.py`、`src/arspectwin/spectra/forward.py`、`src/arspectwin/spectra/continuum.py`、`src/arspectwin/simulate/broadband_forward.py`、`data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml`。

第 6 章我们在光学薄极限（ $\tau(\lambda) \ll 1$ ）下把激发态布居映射成了本征发射线谱。在实验室的真实低温氩磁控溅射放电中，这一理想图像很快就会撞上三个坚硬的物理现实：

1. **4s 亚稳态积聚打破光学薄假设**：Ar I 的两个 4s 亚稳态 $1s_5$ （ $J=2, 11.548\,\mathrm{eV}$ ）和 $1s_3$ （ $J=0, 11.723\,\mathrm{eV}$ ）向基态的偶极跃迁禁戒，其体密度在 DCMS 中可达 $10^{16}\text{–}10^{17}\,\mathrm{m}^{-3}$ ，在 HiPIMS 峰值更可达 $10^{17}\text{–}10^{18}\,\mathrm{m}^{-3}$ 。由于 4p→4s 强线（如 811.5 nm、763.5 nm）的下能级正是 4s 亚稳态，且本征多普勒线芯仅 $\sim 1\,\mathrm{pm}$ 宽，线芯光学厚度 $\tau_0$ 轻而易举超过 $1$ ，造成强烈的**自吸收（Self-Absorption）**，进而系统性扭曲玻尔兹曼斜率法测温；
2. **HiPIMS 强电离催生蓝紫 Ar II 离子线**：脉冲峰值期电子密度跃升至 $10^{19}\,\mathrm{m}^{-3}$ 量级，340–520 nm 窗口内涌现出 434.8/454.5/476.5/480.6/488.0 nm 等密集的 Ar II 强线，单靠中性 Ar I 目录已无法覆盖全波段特征；
3. **自由电子–离子碰撞抬升连续谱底噪**：当 $n_e n_i \propto n_e^2$ 放大近五个数量级时，电子–离子自由–自由轫致辐射（Bremsstrahlung）与自由–束缚复合（Recombination）连续谱从微弱背景成长为紫外–可见区不可忽视的连续底座。

本章将逐层剖析 ArSpecTwin 对上述三大物理过程的数学推导、浮点数值保护与严谨的科学门禁设计，特别厘清层次 2 受控模拟假设（`simulation_assumption_only`）与正式标定前向管线（`spectra/tau.py` 显式 `blocked`）之间的工程红线。

---

## 7.1 标量辐射传输方程与均匀非散射平板解析解

### 7.1.1 沿视线的标量辐射传输方程

考虑一束沿观测视线坐标 $s$ （单位 $\mathrm{m}$ ）传播的单色辐射。在给定波长 $\lambda$ （保持固定介质约定，如空气或真空）上，穿过微元路径 $\mathrm{d}s$ 时，单色谱辐亮度密度 $I_\lambda(s)$ （SI 单位： $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ）的变化由局域自发发射增益与局域净吸收衰减共同决定（Rybicki & Lightman 1979 §1.4；Kunze 2009 §3.1）：

$$
\frac{\mathrm{d}I_\lambda}{\mathrm{d}s} = j_\lambda(s) - \kappa_\lambda(s)\,I_\lambda(s)
$$

- **物理量与 SI 单位**：
  - $I_\lambda$ ：单色谱辐亮度密度， $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ；
  - $j_\lambda$ ：单色体发射系数（Spectral Volume Emissivity）， $\mathrm{W\,m^{-3}\,sr^{-1}\,m^{-1}}$ ；
  - $\kappa_\lambda$ ：单色线性净吸收系数（Net Absorption Coefficient，已扣除受激发射）， $\mathrm{m}^{-1}$ 。
- **适用条件与近似假设**：
  1. 稳态几何射线传输（光程时间 $L/c \sim 10^{-10}\,\mathrm{s}$ 远小于等离子体演化时间 $\gtrsim 10^{-6}\,\mathrm{s}$ ）；
  2. **无散射（Non-Scattering）**：忽略汤姆孙散射与共振散射光子重定向进入视线的积分项；
  3. **无频率重分布（No Frequency Redistribution）**：各波长通道 $\lambda$ 独立传播，吸收与再发射不在不同 $\lambda$ 之间耦合；
  4. **非负吸收（ $\kappa_\lambda \ge 0$ ）**：粒子数反转引起的激光增益（ $\kappa_\lambda < 0$ ）不在被动平板传输模型内。

### 7.1.2 均匀平板解析解与渐近物理行为

在等离子体沿视线 $s \in [0, L]$ 空间**均匀**（Uniform Slab）的假设下， $j_\lambda$ 与 $\kappa_\lambda$ 不依赖 $s$ 。定义两个核心积分量：
- 光学薄极限下的出射谱辐亮度密度： $I_{\mathrm{thin}}(\lambda) \equiv j_\lambda L$ （单位 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ）；
- 无量纲单色**光学厚度（Optical Depth）**： $\tau(\lambda) \equiv \kappa_\lambda L \ge 0$ （无量纲）。

在传输方程两端同乘积分因子 $e^{\kappa_\lambda s}$ ，得 $\frac{\mathrm{d}}{\mathrm{d}s}\left(I_\lambda e^{\kappa_\lambda s}\right) = j_\lambda e^{\kappa_\lambda s}$ 。从平板背面入射面 $s = 0$ （入射谱密度 $I_\lambda(0) = I_{\mathrm{in}}(\lambda)$ ）积分到出射面 $s = L$ （ $I_{\mathrm{out}}(\lambda) = I_\lambda(L)$ ）：

$$
I_{\mathrm{out}}(\lambda)\,e^{\kappa_\lambda L} - I_{\mathrm{in}}(\lambda) = \int_0^L j_\lambda e^{\kappa_\lambda s}\,\mathrm{d}s = j_\lambda\,\frac{e^{\kappa_\lambda L} - 1}{\kappa_\lambda}
$$

两边同乘 $e^{-\kappa_\lambda L} = e^{-\tau(\lambda)}$ ，并把 $j_\lambda / \kappa_\lambda = (j_\lambda L)/(\kappa_\lambda L) = I_{\mathrm{thin}} / \tau$ 代入，即得**均匀非散射平板解析解**（Rybicki & Lightman 1979 §1.4；`docs/PHYSICS_MODELS.md`）：

$$
I_{\mathrm{out}}(\lambda) = I_{\mathrm{in}}(\lambda)\,e^{-\tau(\lambda)} + I_{\mathrm{thin}}(\lambda)\,\frac{1 - e^{-\tau(\lambda)}}{\tau(\lambda)}
$$

定义**均匀平板自发辐射传输因子（Uniform-Slab Transmission Factor）**：

$$
T_{\mathrm{slab}}(\tau) \equiv \frac{1 - e^{-\tau}}{\tau}, \qquad T_{\mathrm{slab}}(0) \equiv \lim_{\tau \to 0^+} \frac{1 - e^{-\tau}}{\tau} = 1
$$

解析解的物理图像极为清晰：
1. **外部入射衰减项** $I_{\mathrm{in}} e^{-\tau}$ 即经典的比尔–朗伯定律（Beer–Lambert Law）：来自平板背后的辐射（如主动吸收光源、腔壁反射背景或前一段等离子体出射）呈指数衰减。
2. **自发射自吸收项** $I_{\mathrm{thin}} T_{\mathrm{slab}}(\tau)$ ：
   - **光学薄极限（ $\tau \ll 1$ ）**：泰勒展开得 $T_{\mathrm{slab}}(\tau) = 1 - \frac{\tau}{2} + \frac{\tau^2}{6} - \cdots$ 。当 $\tau = 0.1$ 时，线芯透射率已下降约 $4.84\%$ （这也是 `src/arspectwin/spectra/self_absorption.py` 以 $\tau_0 > 0.1$ 统计 `optically_thick_line_count` 的工程依据）；
   - **光学厚极限（ $\tau \gg 1$ ）**： $1 - e^{-\tau} \to 1$ ，故 $I_{\mathrm{out}}(\lambda) \to I_{\mathrm{thin}}(\lambda) / \tau(\lambda) = j_\lambda / \kappa_\lambda \equiv S_\lambda$ ，其中 $S_\lambda$ 称为**源函数（Source Function）**。此时无论再把光程 $L$ 拉长多少，出射谱线中心亮度都不再随 $L$ 增长，而是**饱和于局域源函数 $S_\lambda$**（若上下能级满足温度 $T$ 的玻尔兹曼比，则 $S_\lambda$ 严格退化为普朗克黑体谱 $B_\lambda(T)$ ——即基尔霍夫热辐射定律）。

---

## 7.2 均匀平板传输的浮点数值稳定性剖析

把解析解 $T_{\mathrm{slab}}(\tau) = (1 - e^{-\tau})/\tau$ 翻译成生产代码时，如果直接写成 `(1.0 - np.exp(-depth)) / depth`，在 IEEE 754 双精度浮点（`float64`，尾数 53 位，机器精度 $\epsilon_{\mathrm{mach}} = 2^{-52} \approx 2.22\times 10^{-16}$ ）下会立刻遭遇两类致命数值灾难：

1. **精确零点除零（`NaN` 污染）**：在宽波段光谱中，远离谱线中心 99% 以上的波长网格点满足 $\tau(\lambda) = 0$ （或处于数值下溢零区），`0.0 / 0.0` 直接产生 `NaN`，随后经像素积分与仪器卷积扩散至全谱。
2. **小 $\tau$ 区的灾难性抵消（Catastrophic Cancellation）**：当 $0 < \tau \ll 1$ 时， $e^{-\tau} \approx 1 - \tau$ 与 $1$ 极其接近。先计算 `np.exp(-depth)` 再与 `1.0` 相减，两个几乎相等的数相减会抹掉大量有效位：
   - $\tau = 10^{-8}$ 时，相对误差已劣化至 $\sim 10^{-8}$ （损失一半有效精度）；
   - $\tau = 10^{-16}$ 时， $e^{-\tau}$ 在 `float64` 中四舍五入为精确的 $1.0$ ，导致 `(1 - np.exp(-tau)) / tau` 算出灾难性的错误值 `0.0`（真实值应为 $1 - 5\times 10^{-17} \approx 1.0$ ），相对误差高达 **100%**！

现在打开 `src/arspectwin/spectra/transfer.py` 第 46–52 行，查看 ArSpecTwin 如何用一行教科书级的 NumPy 写法彻底根治上述问题：

```python
# expm1 evaluates 1 - exp(-depth) without subtracting nearly equal numbers.
slab_factor = np.divide(-np.expm1(-depth), depth, out=np.ones_like(depth), where=depth > 0)
with np.errstate(over="ignore"):
    emerged = incident * np.exp(-depth) + thin * slab_factor
if not np.isfinite(emerged).all():
    raise ValueError("emergent spectral radiance exceeds the finite range")
```

让我们逐项解剖这三处精妙设计：
- **`-np.expm1(-depth)`**：标准数学库（C99 `expm1` / NumPy `np.expm1`）专门针对 $|x| \ll 1$ 设计，在接近零时直接采用高阶泰勒或有理逼近求值 $e^x - 1 = x + \frac{x^2}{2!} + \frac{x^3}{3!} + \cdots$ ，完全绕过“先加 1 再减 1”的精度黑洞。因此当 $\tau = 10^{-16}$ 时，`-np.expm1(-1e-16) / 1e-16` 精确返回 `1.0`，全区间相对误差保持在 $1\text{–}2\,\mathrm{ulp}$ （ $\sim 10^{-16}$ ）。
- **`out=np.ones_like(depth), where=depth > 0`**：利用 `np.divide` 的条件掩膜机制，只在严格正的 `depth > 0` 位置执行除法；所有 `depth == 0` 的位置直接保留预填充的精确极限值 `1.0`，既无除零警告，也无 `NaN` 渗漏。
- **有限性与非负前置校验**：在进入计算前，函数已拒绝空数组、非有限值（`NaN`/`Inf`）、负光学厚度或负辐亮度以及形状不兼容数组；计算结束后再复查 `np.isfinite(emerged).all()`，拦截极端大 `thin` 与 `incident` 相加溢出。

### 性质验证：两段均匀平板拼接的半群等价性

均匀平板辐射传输算子 $\mathcal{T}(I_{\mathrm{in}}; I_{\mathrm{thin}}, \tau)$ 满足严格的物理自洽律——**半群拼接不变性（Semigroup Composition Invariance）**。将总长为 $L = L_1 + L_2$ 的同一均匀介质（共享同一源函数 $S_\lambda = j_\lambda / \kappa_\lambda$ ）拆分为前后两段，各段参数为 $I_{\mathrm{thin},1} = j_\lambda L_1, \tau_1 = \kappa_\lambda L_1$ 与 $I_{\mathrm{thin},2} = j_\lambda L_2, \tau_2 = \kappa_\lambda L_2$ 。令第一段出射 $I_1$ 作为第二段入射 $I_{\mathrm{in},2} = I_1$ ：

```math
\begin{aligned}
I_2 &= I_1 e^{-\tau_2} + S_\lambda(1 - e^{-\tau_2}) \\
    &= \left[I_{\mathrm{in}} e^{-\tau_1} + S_\lambda(1 - e^{-\tau_1})\right] e^{-\tau_2} + S_\lambda(1 - e^{-\tau_2}) \\
    &= I_{\mathrm{in}} e^{-(\tau_1 + \tau_2)} + S_\lambda\left[e^{-\tau_2} - e^{-(\tau_1 + \tau_2)} + 1 - e^{-\tau_2}\right] \\
    &= I_{\mathrm{in}} e^{-(\tau_1 + \tau_2)} + (I_{\mathrm{thin},1} + I_{\mathrm{thin},2})\frac{1 - e^{-(\tau_1 + \tau_2)}}{\tau_1 + \tau_2}
\end{aligned}
```

两段顺序调用 `propagate_uniform_slab` 的结果在代数上严格恒等于一次性穿过总光程 $L_1 + L_2$ 的结果！这一解析等价性被写入了回归测试 `tests/test_uniform_slab_transfer.py`，同时也是读者在扩展分段非均匀等离子体（多层洋葱模型或 Abel 变换层析）时验证多段串联算子的黄金基准。

---

## 7.3 逐线自吸收光学厚度 $\kappa_{ul}(\lambda)$ 的推导与 4s 亚稳态效应

### 7.3.1 含受激发射负吸收修正的逐线吸收系数推导

上一节把光学厚度 $\tau(\lambda)$ 当作已知输入；现在我们回到原子物理，推导一条从下能级 $l$ 到上能级 $u$ 的束缚–束缚跃迁对单色线性净吸收系数 $\kappa_{ul}(\lambda)$ 的贡献（Kunze 2009 §3.3；Thorne 1988）。

在频率坐标 $\nu$ 下，一束谱辐亮度密度为 $I_\nu$ 的射线沿微元距离 $\mathrm{d}s$ 传播，单位时间单位体积单位立体角单位频率内：
- 受激吸收消耗的能量为 $\frac{h\nu}{4\pi}\,n_l B_{lu}\,I_\nu\,\varphi_\nu(\nu)$ ；
- 受激发射沿**同一传播方向**补充的相干能量为 $\frac{h\nu}{4\pi}\,n_u B_{ul}\,I_\nu\,\varphi_\nu(\nu)$ （假设吸收线型与发射线型相同，即完全频率重分布/对称冲击极限下的共同线型 $\varphi_\nu(\nu)$ ）。

因此频率坐标下的净吸收系数（受激吸收减去“受激发射负吸收”）为：

$$
\kappa_{ul}(\nu) = \frac{h\nu}{4\pi}\left(n_l B_{lu} - n_u B_{ul}\right)\varphi_\nu(\nu) = \frac{h\nu}{4\pi}\,n_l B_{lu}\left(1 - \frac{B_{ul} n_u}{B_{lu} n_l}\right)\varphi_\nu(\nu)
$$

将第 6 章导出的爱因斯坦关系 $B_{ul} / B_{lu} = g_l / g_u$ 与 $B_{lu} = \frac{g_u}{g_l}\frac{c^2}{2 h \nu^3} A_{ul}$ 代入上式：

$$
\kappa_{ul}(\nu) = \frac{c^2}{8\pi \nu^2}\,\frac{g_u}{g_l}\,A_{ul}\,n_l\left(1 - \frac{g_l n_u}{g_u n_l}\right)\varphi_\nu(\nu)
$$

最后，将频率归一化线型 $\varphi_\nu(\nu)$ 变换到波长归一化线型 $\varphi_\lambda(\lambda)$ 。由概率守恒 $\varphi_\nu(\nu)\,|\mathrm{d}\nu| = \varphi_\lambda(\lambda)\,|\mathrm{d}\lambda|$ 及 $|\mathrm{d}\nu/\mathrm{d}\lambda| = c/\lambda^2$ ，在窄谱线中心附近（ $\lambda \approx \lambda_0, \nu \approx c/\lambda_0$ ）有 $\varphi_\nu(\nu) = \frac{\lambda_0^2}{c}\varphi_\lambda(\lambda)$ ，且 $c^2/\nu^2 = \lambda_0^2$ 。合并全部波长幂次，得到**波长坐标下的逐线净吸收系数**（Kunze 2009 §3.3；`docs/PHYSICS_MODELS.md`；`src/arspectwin/spectra/self_absorption.py`）：

$$
\kappa_{ul}(\lambda) = \frac{\lambda_0^4}{8\pi c}\,\frac{g_u}{g_l}\,A_{ul}\,n_l\left(1 - \frac{g_l n_u}{g_u n_l}\right)\varphi_\lambda(\lambda)
$$

- **SI 量纲逐项核验**：
  - 前置系数与波长四次方： $[\lambda_0^4 / (8\pi c)] = \mathrm{m^4 / (m\,s^{-1})} = \mathrm{m^3\,s}$ ；
  - 统计权重比 $[g_u / g_l] = 1$ ，受激修正因子 $\left[1 - \frac{g_l n_u}{g_u n_l}\right] = 1$ ；
  - $[A_{ul}] = \mathrm{s}^{-1}$ ， $[n_l] = \mathrm{m}^{-3}$ ；
  - 由此**线积分吸收系数** $K_{ul} \equiv \int_{-\infty}^{+\infty}\kappa_{ul}(\lambda)\,\mathrm{d}\lambda = \frac{\lambda_0^4}{8\pi c}\frac{g_u}{g_l}A_{ul}n_l\left(1 - \frac{g_l n_u}{g_u n_l}\right)$ 恰好**无量纲**（对应 `self_absorption.py` 第 154–162 行变量 `k_int`）；
  - 再乘以单位面积线型函数 $[\varphi_\lambda(\lambda)] = \mathrm{m}^{-1}$ ，即得 $[\kappa_{ul}(\lambda)] = \mathrm{m}^{-1}$ ，乘以光程 $[L] = \mathrm{m}$ 后得到无量纲光学厚度 $\tau_{ul}(\lambda) = L \kappa_{ul}(\lambda)$ 。

注意公式中强烈的 $\lambda_0^4$ 标度律：同样条件下，近红外 811.5 nm 谱线的 $\lambda_0^4$ 比紫外 400 nm 谱线大出整整 $(811.5/400)^4 \approx 16.9$ 倍！这也是为什么 Ar I 近红外 4p→4s 强线特别容易进入自吸收区的原因之一。

### 7.3.2 源码解剖：`src/arspectwin/spectra/self_absorption.py`

在 `src/arspectwin/spectra/self_absorption.py::compute_uniform_slab_self_absorption` 中，总光学厚度网格按多线非负累加构造，随后直接委托给第 7.2 节的 `propagate_uniform_slab_on_grid`：

$$
\tau(\lambda) = L \sum_{ul} \max\!\left(\kappa_{ul}(\lambda),\, 0\right)
$$

源码中有三项紧扣磁控溅射物理与科学诚实性的关键设计：

1. **两种下能级布居假设（`boltzmann_lower_levels` vs. `explicit_4s_metastable_override`）**：
   - 在 `boltzmann_lower_levels` 模式下，调用 `boltzmann_level_densities` 按截断配分函数给出所有能级体密度 $n_i = n_{\mathrm{tot}} g_i e^{-E_i / T_{\mathrm{exc}}} / Z_{\mathrm{trunc}}$ 。但在典型低温 DCMS（ $T_{\mathrm{exc}} \approx 0.7\text{–}0.85\,\mathrm{eV}$ ）下，单温玻尔兹曼分布会把 $11.55\,\mathrm{eV}$ 的 4s 亚稳态密度低估数个数量级（ $e^{-11.55/0.85} \approx 1.25\times 10^{-6}$ ，若 $n_{\mathrm{Ar}} = 10^{20}\,\mathrm{m}^{-3}$ 仅给 $\sim 10^{14}\,\mathrm{m}^{-3}$ ，而实测磁控溅射 $n_{4s}$ 常达 $5\times 10^{16}\text{–}2\times 10^{17}\,\mathrm{m}^{-3}$ ！）。
   - 为此，ArSpecTwin 提供了磁控溅射专用的 `explicit_4s_metastable_override` 模式：通过 `apply_ar_i_4s_density_override` 筛选全部外层组态为 `4s` 的 Ar I 能级（`_is_ar_i_4s_level` 识别 NIST Ar I 快照中的全部 4 个 4s 能级： $1s_5$ $J=2, g=5$ 、 $1s_4$ $J=1, g=3$ 、 $1s_3$ $J=0, g=1$ 、 $1s_2$ $J=1, g=3$ ，统计权重总和 $\sum_{4s} g_l = 12$ ），将用户显式指定的总 4s 密度 $n_{4s}$ 按统计权重比例 $n_l = n_{4s}\cdot g_l / \sum_{4s} g$ 覆盖到 4s 下能级。
   - **近似说明**：按 $g_l$ 均匀分配隐含了四个 4s 亚能级间因电子碰撞混合处于统计权重平衡的假设；而在真实低压辉光中，共振态 $1s_2/1s_4$ 因有共振辐射逃逸通道，其布居通常低于亚稳态 $1s_5/1s_3$ 。该近似的适用边界同样随 `simulation_assumption_only = True` 显式写入返回结构体 `SelfAbsorptionResult`。
2. **反转粒子数（激光增益）截断与显式计数**：
   在计算受激修正因子 `stim_factor = 1.0 - (lo.degeneracy * n_u) / (up.degeneracy * n_l)` 时，一旦某些自定义布居（例如在 `explicit_4s_metastable_override` 下设了极小的 $n_{4s}$ 但保持极高的 $T_{\mathrm{exc}}$ ）导致 $n_u / g_u \ge n_l / g_l$ ，就会出现**粒子数反转（Population Inversion）**，对应 $\kappa_{ul} \le 0$ 的光学受激放大（Lasing / Gain）。因为均匀被动吸收平板不允许负 $\tau$ ，代码第 149–151 行坚决执行：
   ```python
   if stim_factor <= 0.0:
       inverted_count += 1
       continue
   ```
   既不产生非法负吸收，也不静默吞掉异常，而是通过 `SelfAbsorptionResult.inverted_line_count` 如实向上汇报出现反转的谱线条数。
3. **不修改既有物理核，直接委托 `propagate_uniform_slab_on_grid`**：
   `self_absorption.py` 仅作为层次 2 的受控模拟上游，不绕过 `spectra/transfer.py`，也不触碰 `spectra/tau.py` 的真实标定阻断门禁。

### 7.3.3 线芯自吸收如何系统性扭曲玻尔兹曼测温？

利用第 6 章的精确物理展宽宽度与 `dcms_typical`（ $n_{4s} = 5\times 10^{16}\,\mathrm{m}^{-3}, L = 0.05\,\mathrm{m}$ ）、`hipims_peak`（ $n_{4s} = 1.5\times 10^{17}\,\mathrm{m}^{-3}, L = 0.05\,\mathrm{m}$ ）预设参数，我们实算三条最常用于玻尔兹曼图（Boltzmann Plot）测温的 Ar I 4p→4s 诊断线的线芯光学厚度 $\tau_0 = \tau(\lambda_0)$ 与线芯透射率 $T_{\mathrm{slab}}(\tau_0)$ ，见表 7.1：

| 谱线（nm） | 跃迁（Paschen） | $E_u$ （eV） | $g_u / g_l$ | $A_{ul}$ （ $\mathrm{s}^{-1}$ ） | DCMS $\tau_0$ | DCMS $T_{\mathrm{slab}}(\tau_0)$ | HiPIMS $\tau_0$ | HiPIMS $T_{\mathrm{slab}}(\tau_0)$ |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 811.5311 | $2p_9 \to 1s_5$ | 13.0757 | $7/5$ | $3.30\times 10^7$ | **1.406** | 0.536 | **2.976** | 0.318 |
| 763.5106 | $2p_6 \to 1s_5$ | 13.1718 | $5/5$ | $2.45\times 10^7$ | **0.622** | 0.745 | **1.303** | 0.559 |
| 750.3869 | $2p_1 \to 1s_2$ | 13.4799 | $1/3$ | $4.50\times 10^7$ | **0.216** | 0.899 | **0.442** | 0.809 |

表 7.1 揭示了一个在低温等离子体实验诊断中极具杀伤力的现象：
- **线芯平顶与选择性压低**：811.5 nm 因其 $g_u = 7$ 、大 $A_{ul}$ 与大 $\lambda_0^4$ ，在典型 DCMS 条件下线芯就已被压低将近一半（ $T_{\mathrm{slab}} = 0.536$ ），在 HiPIMS 峰值下更是骤降至光学薄亮度的 $31.8\%$ ！在波长展开图上（图 7.1 中栏），线芯吸收最强而两翼 $\tau(\lambda)$ 较小，导致出射轮廓顶部被“削平”甚至在非均匀冷边界下出现中心凹陷（**自反转，Self-Reversal**；注意均匀平板只产生平顶，不会产生双峰自反转——双峰自反转必须存在沿视线的温度或激发态梯度）。
- **玻尔兹曼斜率法的系统性高温偏差**：经典光学薄玻尔兹曼图把 $y_{ul} = \ln\left(\frac{I_{ul}\lambda_{0,ul}}{g_u A_{ul}}\right)$ 对上能级能量 $E_u$ 作线性回归，直线斜率为 $-1 / T_{\mathrm{exc}}$ 。对照表 7.1 的 $E_u$ 顺序：恰恰是**上能级能量最低**的 811.5 nm（ $13.076\,\mathrm{eV}$ ）与 763.5 nm（ $13.172\,\mathrm{eV}$ ）遭受了最剧烈的自吸收压低，而**上能级能量最高**的 750.4 nm（ $13.480\,\mathrm{eV}$ ，且 $g_u/g_l = 1/3$ 极小）几乎保持光学薄！结果在玻尔兹曼图上，左端点（低 $E_u$ ）被大幅下拉而右端点（高 $E_u$ ）几乎不动，拟合直线的负斜率绝对值被人为变小，从而**系统性地高估表观激发温度 $T_{\mathrm{exc}}$**（在 $\tau_0 \sim 2\text{–}3$ 时可高估 $30\%$ 乃至翻倍）。这也是为什么专业 OES 诊断必须检验同上能级分支比或避开强自吸收的 $1s_5$ 终态强线。

---

## 7.4 显式 $\tau$ 契约与物理红线

科研软件中最隐蔽的工程事故，往往不是程序崩溃，而是“在缺少物理数据时静默地填了一个看似合理的默认值 0”，让不知情的下游反演用户把“未提供吸收”误读成“经证实光学薄”。

为了从架构层面杜绝这类静默错误，ArSpecTwin 在 `src/arspectwin/spectra/transfer.py`、`src/arspectwin/spectra/tau.py` 与 `src/arspectwin/spectra/forward.py` 三层建立了极其严厉的**显式 $\tau$ 契约（Explicit Optical-Depth Contract）**：

1. **`optical_depth=None` 严禁解释为零吸收**：
   在 `propagate_uniform_slab_on_grid` 中，若传入 `optical_depth=None`，立即抛出 `ValueError("optical_depth is required; unprovided absorption is not zero")`；在顶层前向管线 `forward_spectrum(spectrum, tau, ...)` 中，传入 `tau=None` 立即抛出 `TauBlockedError("tau_missing", "optical depth is required; missing tau is not zero")`。调用方若要运行光学薄检验，必须显式构造零数组并声明来源，绝不能靠漏传参数“默认薄极限”。
2. **逃逸因子 $\beta$ 严禁冒充光学厚度 $\tau(\lambda)$**：
   第 4 章约化 CR 模型中的辐射逃逸因子（Escape Factor） $\beta \in (0, 1]$ 是对整个等离子体体积和整条谱线积分平均后的速率修正系数（用于把有效自发辐射率改写为 $\beta A_{ul}$ ），而辐射传输中的 $\tau(\lambda)$ 是沿特定观测视线的单色波长函数。二者既不是同一物理量，也不能做简单代换（见 `docs/PHYSICS_MODELS.md` L3 契约）。
3. **三种受控 `TauSourceKind` 与字节/数值双哈希绑定**（`src/arspectwin/spectra/tau.py`）：
   所有送入 `forward_spectrum` 的 `OpticalDepth` 对象必须携带不可变元数据 `TauSource` 与只读 NumPy 数组（`setflags(write=False)`），且严格区分三类来源：
   - `TauSourceKind.SYNTHETIC_TEST_ONLY`：仅用于软件单元测试的常量合成 $\tau$ ，必须经由工厂函数 `synthetic_test_optical_depth(..., confirm_test_only=True)` 显式确认（默认 `confirm_test_only=False` 直接抛 `TauBlockedError("tau_synthetic_confirmation_required", ...)`），并在结果 `ForwardResult.synthetic_test_only` 永久留痕；
   - `TauSourceKind.EXTERNAL_FILE`：通过 `load_optical_depth_json(path, expected_sha256=..., source_id=..., wavelength_medium=...)` 加载外部 JSON 文件，先逐字节校验原始文件 SHA-256（不匹配抛 `tau_hash_mismatch`），再严格核对 schema 版本 `1.0.0`、精确字段集合及介质一致性，最后铸造覆盖 `(wavelength_medium, wavelength_m, optical_depth)` 小端双精度字节的 `numerical_sha256`；
   - `TauSourceKind.DERIVED`（**真实标定 $\tau$ 推导显式 `blocked`**）：函数 `derive_optical_depth(...)` 在函数体中无条件抛出 `TauBlockedError("tau_derivation_requires_calibrated_density", ...)`；即使有人绕过工厂强行伪造一个 `kind=DERIVED` 的 `OpticalDepth` 实例，在消费边界 `validate_optical_depth_binding(tau)` 也会被二次拦截！

> **双轨分层说明**：读者务必分清两条职责完全不同的路径：
> - **层次 2 探索与教学模拟路径**（`src/arspectwin/spectra/self_absorption.py` + `src/arspectwin/simulate/broadband_forward.py`）：面向公开库宽波段模拟，按受控假设（玻尔兹曼或显式 $n_{4s}$ ）计算 $\tau(\lambda)$ 后直接调用 `propagate_uniform_slab_on_grid`，全部结果强制标记 `simulation_assumption_only = True`；
> - **正式可追溯实验前向路径**（`src/arspectwin/spectra/tau.py` + `src/arspectwin/spectra/forward.py`）：面向未来的真实实验标定与 `EXP-AR-v1.0.0` 反演闭环，在获得经标定的真实下能级绝对体密度与吸收截面清单审查前，`derive_optical_depth` 始终保持 `blocked`，绝不让模拟假设混充实验标定证据。

此外，`forward_spectrum` 在叠加通用光谱仪模拟后还会执行 `ForwardConservationAudit` 计数守恒审计（默认相对容差 `count_balance_tolerance = 1e-12`），验证期望像素总计数与系统通量审计和逐位一致，确保辐射传输到探测器之间不存在静默能量泄露。

---

## 7.5 Ar II 离子发射线与独立电离参数化

在低气压直流磁控溅射（DCMS）中，氩的电离度通常仅为 $10^{-4}\text{–}10^{-3}$ ，光谱几乎完全由中性 Ar I 发射线主导；但进入高功率脉冲磁控溅射（HiPIMS）峰值期，强靶电流使电离度飙升至 $1\%\text{–}20\%$ 甚至更高，340–520 nm 蓝紫波段随即亮起密集的**单电离氩离子（Ar II）**发射线。

### 7.5.1 NIST Ar II 宽波段目录与代表性强线

ArSpecTwin 通过来源清单 `data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml` 管理 NIST ASD v5.12 原始导出（2026-12-07 获取，原始文件 `data/raw/nist_asd_ArII_nist_export_20261207.txt` 受 `tracked_in_release: false` 版权隔离、运行时按 SHA-256 `2d911f49...764f8b9af` 校验）。解析器 `src/arspectwin/atomic/nist.py::snapshot_from_nist_asd_tsv` 在本地从 1934 条原始数据行中严格筛出 **296 条**具备完整 $A_{ki}, E_i, E_k, g_i, g_k$ 与组态字段的 200–1100 nm 空气波长 Ar II 跃迁（共 80 个能级）。表 7.2 列出磁控溅射蓝紫诊断窗口（340–520 nm）最具标志性的五条 Ar II $4p \to 4s$ 强线（实取自本地 NIST 快照）：

| 空气波长（nm） | 上能级组态 / 项 / $J$ | $g_u$ | $E_u$ （eV） | 下能级组态 / 项 / $J$ | $g_l$ | $E_l$ （eV） | $A_{ul}$ （ $\mathrm{s}^{-1}$ ） |
|---:|---|---:|---:|---|---:|---:|---:|
| 434.8064 | `3s2.3p4.(3P).4p` $^4D^\circ_{7/2}$ | 8 | 19.4945 | `3s2.3p4.(3P).4s` $^4P_{5/2}$ | 6 | 16.6439 | $1.171\times 10^8$ |
| 454.5052 | `3s2.3p4.(3P).4p` $^2P^\circ_{3/2}$ | 4 | 19.8672 | `3s2.3p4.(3P).4s` $^2P_{3/2}$ | 4 | 17.1400 | $4.710\times 10^7$ |
| 476.4864 | `3s2.3p4.(3P).4p` $^2P^\circ_{3/2}$ | 4 | 19.8672 | `3s2.3p4.(3P).4s` $^2P_{1/2}$ | 2 | 17.2658 | $6.400\times 10^7$ |
| 480.6020 | `3s2.3p4.(3P).4p` $^4P^\circ_{5/2}$ | 6 | 19.2229 | `3s2.3p4.(3P).4s` $^4P_{5/2}$ | 6 | 16.6439 | $7.800\times 10^7$ |
| 487.9863 | `3s2.3p4.(3P).4p` $^2D^\circ_{5/2}$ | 6 | 19.6800 | `3s2.3p4.(3P).4s` $^2P_{3/2}$ | 4 | 17.1400 | $8.230\times 10^7$ |

（注：Ar II 能级能量均以 $\mathrm{Ar}^+$ 自身基态 $3p^5\,^2P^\circ_{3/2}$ 为零点，其第一电离能 $E_{\mathrm{ion}}(\mathrm{Ar\ II}) = 27.62967\,\mathrm{eV}$ ；且 454.5052 nm 与 476.4864 nm 共享同一上能级 $4p\,^2P^\circ_{3/2}$ ，构成一对蓝紫波段的离子同上能级分支比对！）

### 7.5.2 独立控制参数 $f_{\mathrm{Ar}^+}$ 与 $T_{\mathrm{exc,II}}$ ：为何绝不使用 Saha 方程

在 `src/arspectwin/simulate/broadband_forward.py` 中，Ar II 的总离子体密度与激发态布居由两个与 Ar I 完全解耦的独立受控参数决定：
1. **离子相对占比 $f_{\mathrm{Ar}^+}$**（请求字段 `ar_ii_ion_fraction`）：在 `boltzmann_neutral_gas` 模式下定义 $n_{\mathrm{Ar}^+} = f_{\mathrm{Ar}^+}\,n_{\mathrm{Ar}}$ （`dcms_typical` 取 $5\times 10^{-4}$ ，`hipims_peak` 取 $0.10$ ）；
2. **Ar II 有效激发温度 $T_{\mathrm{exc,II}}$**（请求字段 `ar_ii_excitation_temperature_eV`）：以 Ar II 基态自旋–轨道双重态 `AR_II_GROUND_LEVELS = ((4, 0.0), (2, 0.177493))`（对应 $3p^5\,^2P^\circ_{3/2}, g=4, E=0$ 与 $3p^5\,^2P^\circ_{1/2}, g=2, E=0.177493\,\mathrm{eV}$ ）加上选定波段内的全部 NIST Ar II 能级，构造截断配分函数 $Z_{\mathrm{trunc,II}}(T_{\mathrm{exc,II}}) = 4 + 2 e^{-0.177493 / T_{\mathrm{exc,II}}} + \sum_i g_i e^{-E_i / T_{\mathrm{exc,II}}}$ ，再算出上能级总柱密度并委托核心 `atomic_m1_spectrum` 合成离子线谱。

> **为什么明确声明“独立受控输入，不宣称 Saha 平衡”**（`docs/PHYSICS_MODELS.md`；`src/arspectwin/simulate/broadband_forward.py`）：
> 在热力学平衡下，萨哈电离方程（Saha Equation）给出：
>
> $$
> \frac{n_e n_{\mathrm{Ar}^+}}{n_{\mathrm{Ar}}} = \frac{2 Z_{\mathrm{II}}(T)}{Z_{\mathrm{I}}(T)}\left(\frac{2\pi m_e k_B T}{h^2}\right)^{3/2}\exp\!\left(-\frac{E_{\mathrm{ion,I}}}{k_B T}\right)
> $$
>
> 将磁控溅射的典型电子温度 $T_e = 2.5\,\mathrm{eV}$ （ $\approx 2.9\times 10^4\,\mathrm{K}$ ）和 $n_e = 5\times 10^{16}\,\mathrm{m}^{-3}$ 代入 Saha 方程，右端因子 $\sim 10^{25}\,\mathrm{m}^{-3}$ ，由此推算出的“Saha 平衡电离比” $n_{\mathrm{Ar}^+}/n_{\mathrm{Ar}} \sim 10^8$ ——这完全违背事实！原因在于低气压磁控溅射中，电子碰撞电离是由**壁面双极扩散损失**而非**三体复合**来平衡的，体系远离 Saha 平衡达十个数量级以上。同理，离子激发能级通常由高能非麦克斯韦电子尾或经由基态离子分步激发驱动，其有效激发温度 $T_{\mathrm{exc,II}}$ 与中性 Ar I 的 $T_{\mathrm{exc,I}}$ 并不相同。因此，将 $f_{\mathrm{Ar}^+}$ 与 $T_{\mathrm{exc,II}}$ 暴露为透明、独立的受控模拟参数（`simulation_assumption_only`），既是物理诚实，也为未来接入离子 CR 速率方程预留了清晰的接口边界。

---

## 7.6 电子–离子连续谱的全 SI 推导与数值保护

除了离散的束缚–束缚线谱，等离子体中的自由电子在离子库仑场中减速或被离子俘获，会在整个紫外–可见–近红外波段发射平滑的**连续谱（Continuum Emission）**。

![图 7.1 均匀平板传输因子、4s 亚稳态自吸收线芯饱和与电子–离子连续谱](./figures/png/tb07_self_absorption_continuum.png)

### 7.6.1 自由–自由轫致辐射的全 SI 推导与量纲核验

高速自由电子（速度 $v$ ）掠过有效电荷数为 $Z_{\mathrm{eff}}$ 的离子（对 $\mathrm{Ar}^+$ 取 $Z_{\mathrm{eff}} = 1$ ）时，在库仑加速度下发射韧致辐射（Bremsstrahlung，即自由–自由跃迁 Free–Free Transition）。对服从电子温度 $T_e$ （单位 $\mathrm{K}$ ）麦克斯韦分布的电子群积分单次碰撞截面，Rybicki & Lightman (1979) Eq. 5.14b（亦见 Kunze 2009 Eq. 6.26）给出每单位体积、单位频率的全空间（ $4\pi\,\mathrm{sr}$ ）发射率。在高斯（CGS）单位制中：

$$
\varepsilon_\nu^{\mathrm{ff,\,CGS}} = \frac{2^5 \pi e^6}{3 m_e c^3}\left(\frac{2\pi}{3 k_B m_e}\right)^{1/2} T_e^{-1/2} Z_{\mathrm{eff}}^2 n_e n_i\, e^{-h\nu/(k_B T_e)}\,\bar{g}_{\mathrm{ff}}
$$

转换到国际单位制（SI）需执行三步精确变换：
1. **高斯制电荷到 SI 库仑常数替换**： $e_{\mathrm{CGS}}^2 \to \frac{e^2}{4\pi\varepsilon_0}$ ，故 $e_{\mathrm{CGS}}^6 \to \left(\frac{e^2}{4\pi\varepsilon_0}\right)^3$ ；
2. **全立体角转为每立体角发射系数** $j_\nu^{\mathrm{ff}} = \varepsilon_\nu^{\mathrm{ff}} / (4\pi)$ ：前置因子 $2^5 \pi / (4\pi) = 8$ ；
3. **频率坐标变换到波长坐标** $j_\lambda^{\mathrm{ff}} = j_\nu^{\mathrm{ff}}\left|\frac{\mathrm{d}\nu}{\mathrm{d}\lambda}\right| = j_\nu^{\mathrm{ff}}\frac{c}{\lambda^2}$ ：分母中的 $c^3$ 约去一次幂变为 $c^2$ ，并引入 $\lambda^{-2}$ 。

由此沿均匀光程 $L$ 积分，得到全 SI 制下的自由–自由连续谱辐亮度密度：

$$
I_\lambda^{\mathrm{ff}}(\lambda) = L\,j_\lambda^{\mathrm{ff}}(\lambda) = L \cdot C_{\mathrm{ff},\lambda}\,\frac{Z_{\mathrm{eff}}^2 n_e n_i}{\lambda^2 \sqrt{T_e}}\,\bar{g}_{\mathrm{ff}}\,e^{-x}, \qquad x \equiv \frac{hc}{\lambda k_B T_e}
$$

其中全 SI 前置物理常数（对应 `src/arspectwin/spectra/continuum.py::CONTINUUM_SI_PREFACTOR`）由基本常数直接导出：

$$
C_{\mathrm{ff},\lambda} \equiv \frac{8 e^6}{3 m_e c^2 (4\pi\varepsilon_0)^3}\sqrt{\frac{2\pi}{3 k_B m_e}} \approx 1.6321800957 \times 10^{-43}\;\mathrm{W\,m^4\,K^{1/2}\,sr^{-1}}
$$

#### 七步 SI 量纲逐项核验

避免从 CGS 抄错 $4\pi$ 或 $c$ 的幂次的最佳手段，是对 $C_{\mathrm{ff},\lambda}$ 亲自做完整的 SI 基本量纲核验：
1. 记库仑常数乘元电荷平方 $\alpha_C \equiv \frac{e^2}{4\pi\varepsilon_0}$ ，因为 $V(r) = \alpha_C / r$ 为势能（ $\mathrm{J}$ ），故 $[\alpha_C] = \mathrm{J\cdot m}$ ；
2. $[\alpha_C^3] = \mathrm{J^3\,m^3}$ ；
3. 分母 $[m_e c^2] = \mathrm{J}$ （电子静止能量），因此 $\left[\frac{\alpha_C^3}{m_e c^2}\right] = \mathrm{J^2\,m^3}$ ；
4. 根号内 $[k_B m_e] = (\mathrm{J\,K^{-1}})\cdot\mathrm{kg} = (\mathrm{kg\,m^2\,s^{-2}\,K^{-1}})\cdot\mathrm{kg} = \mathrm{kg^2\,m^2\,s^{-2}\,K^{-1}}$ ，开平方得 $[(k_B m_e)^{-1/2}] = \mathrm{kg^{-1}\,m^{-1}\,s\,K^{1/2}}$ ；
5. 利用 $\mathrm{J} = \mathrm{kg\,m^2\,s^{-2}}$ ，二者相乘：

$$
[C_{\mathrm{ff},\lambda}] = (\mathrm{J^2\,m^3})\cdot(\mathrm{kg^{-1}\,m^{-1}\,s\,K^{1/2}}) = \mathrm{J\cdot(kg\,m^2\,s^{-2})\cdot m^3 \cdot kg^{-1}\,m^{-1}\,s\,K^{1/2}} = \mathrm{J\,s^{-1}\,m^4\,K^{1/2}} = \mathrm{W\,m^4\,K^{1/2}}
$$

   （附上无量纲立体角因子的 $\mathrm{sr}^{-1}$ ，即 $\mathrm{W\,m^4\,K^{1/2}\,sr^{-1}}$ ）；
6. 乘以光程与粒子数因子 $\left[L \cdot \frac{n_e n_i}{\lambda^2 \sqrt{T_e}}\right] = \mathrm{m} \cdot \frac{\mathrm{m^{-3}\cdot m^{-3}}}{\mathrm{m^2 \cdot K^{1/2}}} = \mathrm{m^{-7}\,K^{-1/2}}$ ；
7. 最终乘积单位为 $(\mathrm{W\,m^4\,K^{1/2}\,sr^{-1}})\cdot(\mathrm{m^{-7}\,K^{-1/2}}) = \mathrm{W\,m^{-3}\,sr^{-1}} = \mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ，与本征谱辐亮度密度 $I_\lambda$ 丝毫不差！

### 7.6.2 Biberman–Norman 自由–束缚复合连续谱

当自由电子被离子直接俘获进入某个束缚激发态时，释放的自由–束缚（Free–Bound）光子能量等于电子动能加该束缚态结合能。对于高激发密集能级，把离散的束缚态按类氢准连续态积分求和（Kramers 近似），再引入修正非氢多电子原子实结构与量子亏损的 **Biberman 因子** $\xi_{\mathrm{fb}}(\lambda, T_e)$ （Biberman & Norman 1967；Hofsaess 1978；Kunze 2009 §6.2），自由–束缚复合连续谱与自由–自由项共用完全相同的 SI 前置常数 $C_{\mathrm{ff},\lambda}$ ，只是指数因子变为 $(1 - e^{-x})$ ：

$$
I_\lambda^{\mathrm{fb}}(\lambda) = L \cdot C_{\mathrm{ff},\lambda}\,\frac{Z_{\mathrm{eff}}^2 n_e n_i}{\lambda^2 \sqrt{T_e}}\,\xi_{\mathrm{fb}}\left(1 - e^{-x}\right)
$$

两者合并，即得 `src/arspectwin/spectra/continuum.py::electron_ion_continuum_spectrum` 实现的总电子–离子连续谱：

$$
I_\lambda^{\mathrm{cont}}(\lambda) = L \cdot C_{\mathrm{ff},\lambda}\,\frac{Z_{\mathrm{eff}}^2 n_e n_i}{\lambda^2 \sqrt{T_e}}\left[\bar{g}_{\mathrm{ff}}\,e^{-x} + \xi_{\mathrm{fb}}\left(1 - e^{-x}\right)\right], \qquad x = \frac{hc}{\lambda k_B T_e}
$$

- **物理直觉（为什么 $e^{-x}$ 与 $1 - e^{-x}$ 互补？）**：
  - 在**短波高能光子端（ $x = h\nu/(k_B T_e) \gg 1$ ）**：只有麦克斯韦高能尾的极少数电子能量超过 $h\nu$ 能发出韧致辐射，故 $e^{-x}$ 指数衰减；而低能自由电子只要被俘获到足够深的束缚态即可释放大于 $k_B T_e$ 的复合光子，故 $1 - e^{-x} \to 1$ ，**短波紫外–蓝光连续谱由自由–束缚复合主导**；
  - 在**长波低能光子端（ $x \ll 1$ ）**：韧致辐射的指数因子 $e^{-x} \to 1$ ，而复合连续谱因子 $1 - e^{-x} \approx x \to 0$ ，**长波近红外连续谱由自由–自由轫致辐射主导**；
  - 二者相等的**交叉无量纲光子能量**满足 $\bar{g} _ {\mathrm{ff}} e^{-x_\ast} = \xi_{\mathrm{fb}}(1 - e^{-x_\ast})$ ，解得 $x_\ast = \ln\left(1 + \bar{g} _ {\mathrm{ff}}/\xi_{\mathrm{fb}}\right)$ 。取代码默认 $\bar{g} _ {\mathrm{ff}} = 1.2$ 、 $\xi_{\mathrm{fb}} = 1.5$ 时， $x_\ast = \ln(1.8) \approx 0.5878$ ；在 HiPIMS $T_e = 3.5\,\mathrm{eV}$ 下对应交叉波长 $\lambda_\ast = hc / (x_\ast k_B T_e) \approx 603\,\mathrm{nm}$ ——短于 603 nm 复合占优，长于 603 nm 韧致占优（如图 7.1 右栏所示）。
- **近似假设与科学边界**：
  1. 假设自由电子服从单一温度 $T_e$ 的麦克斯韦分布；
  2. $\bar{g} _ {\mathrm{ff}}$ （默认 `1.2`）与 $\xi_{\mathrm{fb}}$ （默认 `1.5`，适用于 Ar I 可见–近红外区典型量级）为可配置有效常量，**不含**特定低激发子壳层（如 4s、4p 阈值）处的光致电离/复合吸收边阶跃，亦不含电子–中性原子韧致辐射（仅在极低电离度 $f < 10^{-4}$ 时相对电子–离子项才变得重要）；
  3. 仅计算光学薄连续谱（若随后开启 A2 自吸收，连续谱叠加在线谱之后统一经均匀平板传输，但当前 $\tau(\lambda)$ 仅含束缚–束缚线吸收、不含连续自由–自由逆韧致吸收）；所有结果标记 `simulation_assumption_only = True`。

### 7.6.3 源码数值保护与 DCMS / HiPIMS 连续谱量级对比

观察 `src/arspectwin/spectra/continuum.py` 第 90–95 行：

```python
te_k = electron_temperature_eV * EV_TO_KELVIN
# Dimensionless photon energy x = h*c / (lambda * k_B * T_e)
x = (float(h) * float(speed_of_light)) / (wl * float(boltzmann_k) * te_k)
exp_neg_x = np.exp(-np.clip(x, 0.0, 700.0))
one_minus_exp = -np.expm1(-np.clip(x, 0.0, 700.0))
```

这两行短小精悍的防御代码解决了连续谱在全参数空间的两端数值隐患：
1. **短波低温端截断 `np.clip(x, 0.0, 700.0)`**：由于 IEEE 754 `float64` 最小正规正数为 $2^{-1022} \approx 2.225\times 10^{-308} \approx e^{-708.4}$ ，当极低 $T_e$ 遇上极短紫外波长使 $x > 709$ 时，`np.exp(-x)` 会触碰下溢边界并可能触发某些浮点异常配置。截断至 `700.0`（ $e^{-700} \approx 9.86\times 10^{-305}$ ）既在物理上与零不可区分（相差 300 多个量级），又确保全阵列严格正规有限；
2. **长波高温端精确化 `-np.expm1(-...)`**：当近红外波长遇上高电子温度使 $x \ll 1$ 时（例如 $\lambda = 1100\,\mathrm{nm}, T_e = 10\,\mathrm{eV} \implies x \approx 0.113$ ，在更高 $T_e$ 或更长波段 $x \to 10^{-4}$ 甚至更小），用 `-np.expm1(-x)` 计算 $1 - e^{-x}$ 与第 7.2 节一样，彻底消除了近零相减的灾难性抵消。

最后，把 `dcms_typical`（ $n_e = n_i = 5\times 10^{16}\,\mathrm{m}^{-3}, T_e = 2.5\,\mathrm{eV}, L = 0.05\,\mathrm{m}$ ）与 `hipims_peak`（ $n_e = n_i = 1.5\times 10^{19}\,\mathrm{m}^{-3}, T_e = 3.5\,\mathrm{eV}, L = 0.05\,\mathrm{m}$ ）代入 `electron_ion_continuum_spectrum`（200–1100 nm 宽波段），实算结果见表 7.3：

| 放电工况 | $n_e n_i$ （ $\mathrm{m}^{-6}$ ） | 400 nm $I_\lambda^{\mathrm{ff}}$ / $I_\lambda^{\mathrm{fb}}$ （ $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ） | 800 nm $I_\lambda^{\mathrm{ff}}$ / $I_\lambda^{\mathrm{fb}}$ （ $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ） | 200–1100 nm 积分总连续谱（ $\mathrm{W\,m^{-2}\,sr^{-1}}$ ） |
|---|---:|---:|---:|---:|
| DCMS 典型 | $2.50\times 10^{33}$ | $0.292$ / $0.858$ | $0.145$ / $0.155$ | $6.95\times 10^{-7}$ |
| HiPIMS 峰值 | $2.25\times 10^{38}$ | $2.82\times 10^{4}$ / $5.02\times 10^{4}$ | $1.10\times 10^{4}$ / $7.64\times 10^{3}$ | $5.16\times 10^{-2}$ |

结果一目了然：因为连续谱正比于 $n_e n_i \propto n_e^2$ ，从 DCMS 跃迁到 HiPIMS 峰值时电子密度增长 300 倍，连续谱总能量暴涨近 **74,000 倍**！在 DCMS 中连续谱微弱到几乎被探测暗电流掩盖；而在 HiPIMS 峰值期，400 nm 处的蓝紫连续谱底座高达 $7.84\times 10^4\,\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ （即 $7.84\times 10^{-5}\,\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$ ），清晰抬升整个紫外–可见基线，且在 400 nm 处自由–束缚主导（ $64\%$ ）、800 nm 处自由–自由反超（ $59\%$ ），与前文的交叉波长 $\lambda_\ast \approx 603\,\mathrm{nm}$ 解析预测完全吻合。

---

## 7.7 动手实验

本章配套实验脚本为 [lab07_self_absorption_and_continuum.py](./labs/lab07_self_absorption_and_continuum.py)，无私有数据依赖，可在项目根目录直接运行：

```powershell
.venv/Scripts/python.exe docs/textbook/labs/lab07_self_absorption_and_continuum.py
```

**实验内容与检验目标**：
1. **传输因子数值稳定性对比**：在 $\tau \in [10^{-16}, 10^2]$ 对数网格上对比朴素公式 `(1 - np.exp(-tau)) / tau` 与 `src/arspectwin/spectra/transfer.py::propagate_uniform_slab` 的精度，复现 $\tau \le 10^{-15}$ 处的灾难性抵消，并验证两段均匀平板拼接的机器精度等价性。
2. **4s 亚稳态自吸收与玻尔兹曼测温偏差**：调用 `src/arspectwin/spectra/self_absorption.py::compute_uniform_slab_self_absorption`，在 DCMS 与 HiPIMS 两组 $n_{4s}$ 下计算 811.5/763.5/750.4 nm 的线芯光学厚度 $\tau_0$ 、平顶轮廓与出射积分辐亮度，并对出射谱直接执行光学薄玻尔兹曼直线拟合，定量测算自吸收导致的表观 $T_{\mathrm{exc}}$ 高估幅度。
3. **显式 $\tau$ 契约红线验证**：调用 `src/arspectwin/spectra/tau.py::derive_optical_depth` 与 `synthetic_test_optical_depth(..., confirm_test_only=False)`，实测捕获 `TauBlockedError` 阻断码，并验证 `propagate_uniform_slab_on_grid(..., optical_depth=None)` 拒绝零假设。
4. **电子–离子连续谱交叉波长与量纲核验**：调用 `src/arspectwin/spectra/continuum.py::electron_ion_continuum_spectrum`，核对 `CONTINUUM_SI_PREFACTOR` 数值、验证 200–1100 nm 间自由–自由与自由–束缚曲线在理论点 $\lambda_\ast = hc / (k_B T_e \ln(1 + \bar{g} _ {\mathrm{ff}}/\xi_{\mathrm{fb}}))$ 处精确相交。

---

## 7.8 习题与思考题

1. **（推导题：均匀平板与基尔霍夫定律）** 将第 6 章的光学薄体发射系数 $j_{ul}(\lambda) = \frac{1}{4\pi} n_u A_{ul} \frac{hc}{\lambda_0} \varphi_\lambda(\lambda)$ 与本章的逐线净吸收系数 $\kappa_{ul}(\lambda)$ 代入源函数定义 $S_\lambda \equiv j_{ul}(\lambda) / \kappa_{ul}(\lambda)$ 。证明当上下能级布居满足温度 $T$ 的玻尔兹曼关系 $n_u / n_l = (g_u/g_l)\exp(-hc / (\lambda_0 k_B T))$ 时，线型函数 $\varphi_\lambda(\lambda)$ 与爱因斯坦系数 $A_{ul}$ 全部精确约去，且 $S_\lambda$ 严格等于普朗克黑体谱辐亮度密度 $B_\lambda(T) = \frac{2hc^2}{\lambda_0^5}[\exp(hc/(\lambda_0 k_B T)) - 1]^{-1}$ 。
2. **（数值分析题：灾难性抵消误差界）** 证明在 IEEE 754 `float64` 算术下，对极小正数 $\tau \ll 1$ ，使用朴素公式 $\tilde{T}(\tau) = (1 - \mathrm{fl}(e^{-\tau}))/\tau$ 计算平板传输因子时，其最坏情况相对误差满足 $|\tilde{T}(\tau) - T_{\mathrm{slab}}(\tau)| / T_{\mathrm{slab}}(\tau) \approx \frac{\epsilon_{\mathrm{mach}}}{2\tau}$ 。据此估算若要求相对误差优于 $10^{-12}$ ，朴素公式在 $\tau$ 小于何值时即告失效？而 `-np.expm1(-tau) / tau` 为何不受此限制？
3. **（物理诊断题：用分支比反推自吸收光学厚度）** 考虑 Ar I 同一上能级 $2p_2$ 向下跃迁的两条线：696.5431 nm（终态为亚稳态 $1s_5$ ，假设 $\tau_{0,1} > 0$ ）与 826.4522 nm（终态为共振态 $1s_2$ ，假设近似光学薄 $\tau_{0,2} \approx 0$ ）。若仪器相对响应已标定，实测整线能量辐亮度比 $I_{826}/I_{696}$ 从光学薄理论值 $2.015$ 上升到了 $2.85$ ，试估算 696.5 nm 谱线的等效整线透射率（逃逸比），并定性说明为何仅用线芯透射率 $T_{\mathrm{slab}}(\tau_0)$ 估算会低估整线实际透射率（提示：比较线芯与两翼的 $\tau(\lambda)$ ）。
4. **（物理辨析题：平顶 vs. 自反转）** 证明对于均匀平板解析解 $I_{\mathrm{out}}(\lambda) = I_{\mathrm{thin}}(\lambda)\frac{1 - e^{-\tau(\lambda)}}{\tau(\lambda)}$ （令 $I_{\mathrm{in}} = 0$ ，且单条孤立线的发射与吸收共享同一单峰对称线型 $\varphi_\lambda(\lambda)$ ），出射谱 $I_{\mathrm{out}}(\lambda)$ 在线中心 $\lambda_0$ 处永远取极大值（最多趋于平坦），**不可能出现中心下凹的双峰“自反转（Self-Reversal）”**。并构造一个“两段均匀平板串联”模型（高温高发射内芯 + 低温高 4s 吸收外壳），说明自反转产生的必要物理条件。
5. **（连续谱计算题：双波长比测电子温度 $T_e$ ）** 在光学薄、且 $\bar{g} _ {\mathrm{ff}} = \xi_{\mathrm{fb}}$ 的简化情形下，自由–自由与自由–束缚总连续谱中括号项 $[\bar{g} _ {\mathrm{ff}} e^{-x} + \xi_{\mathrm{fb}}(1-e^{-x})]$ 会发生什么惊人的化简？由此回答：若 $\bar{g} _ {\mathrm{ff}} \approx \xi_{\mathrm{fb}}$ 为常数，能否仅靠两个波长的总连续谱强度比准确反演 $T_e$ ？若改为纯自由–自由轫致辐射主导的长波/X 射线区（或已知精细 $\xi_{\mathrm{fb}}(\lambda)$ ），双波长比灵敏度又如何变化？
6. **（编程作业：检验反转粒子数保护与 $\tau$ 阻断契约）** 编写验证脚本调用 `src/arspectwin/spectra/self_absorption.py::compute_uniform_slab_self_absorption`，人为构造一组 $n_u / g_u > n_l / g_l$ 的反转布居输入，验证：(a) `inverted_line_count` 精确等于反转跃迁数；(b) 传给 `transfer` 的 `optical_depth` 处处非负；(c) 再尝试以 `TauSourceKind.DERIVED` 构造 `OpticalDepth` 并传入 `src/arspectwin/spectra/forward.py::forward_spectrum`，验证其被 `validate_optical_depth_binding` 阻断并抛出 `TauBlockedError`。

---

## 7.9 参考文献

1. Rybicki, G. B., & Lightman, A. P. (1979). *Radiative Processes in Astrophysics*. New York: Wiley-Interscience.（第 1 章辐射传输方程与均匀平板解析解；第 5 章热轫致辐射 Eq. 5.14b）
2. Kunze, H.-J. (2009). *Introduction to Plasma Spectroscopy*. Springer Series on Atomic, Optical, and Plasma Physics, Vol. 56. Berlin: Springer.（第 3 章辐射传输与逐线吸收系数 §3.1–3.3；第 6 章自由–自由与自由–束缚连续谱 §6.2）
3. Thorne, A. P. (1988). *Spectrophysics* (2nd ed.). London: Chapman and Hall.（光学厚度、自吸收与生长曲线基础）
4. Biberman, L. M., & Norman, G. E. (1967). Continuous spectra of atomic gases and plasma. *Soviet Physics Uspekhi*, 10(1), 52–90.（Biberman–Norman 复合连续谱 $\xi$-因子原始理论）
5. Hofsaess, D. (1978). Emission continua of rare gas plasmas. *Journal of Quantitative Spectroscopy and Radiative Transfer*, 19(3), 339–352.（稀有气体氩等离子体 Biberman $\xi_{\mathrm{fb}}$ 因子参考量级）
6. Schulze, M., Yanguas-Gil, A., von Keudell, A., & Awakowicz, P. (2008). A robust method to measure metastable and resonant state densities from emission spectra in argon and argon-diluted low pressure plasmas. *Journal of Physics D: Applied Physics*, 41(6), 065206.（低温氩放电 4s 亚稳态/共振态自吸收与分支比诊断经典方法）
7. Gudmundsson, J. T., Brenning, N., Lundin, D., & Helmersson, U. (2012). High power impulse magnetron sputtering discharge. *Journal of Vacuum Science & Technology A*, 30(3), 030801.（HiPIMS 气体稀疏化、高电子密度、 $\mathrm{Ar}^+$ 强电离与磁控放电物理综述）
8. Kramida, A., Ralchenko, Yu., Reader, J., & NIST ASD Team (2024). *NIST Atomic Spectra Database* (ver. 5.12). National Institute of Standards and Technology, Gaithersburg, MD.（Ar I 与 Ar II 200–1100 nm 原始跃迁与能级数据）

---

> [← 上一章：第 6 章 自发辐射、光学薄光谱与五大物理线型展宽](./ch06_emission_and_line_broadening.md) · [返回总目录](./README.md) · [下一章：第 8 章 宽波段多尺度合成中的科学计算工程 →](./ch08_multiscale_scientific_computing.md)
