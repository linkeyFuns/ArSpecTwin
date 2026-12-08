# 第 9 章｜阵列光谱仪的光学与光电探测数字孪生

> [← 上一章：第 8 章 宽波段多尺度合成中的科学计算工程](./ch08_multiscale_scientific_computing.md) · [返回总目录](./README.md) · [下一章：第 10 章 时间分辨扫描采集与真实实验标定接口 →](./ch10_scan_acquisition_and_calibration.md)

---

## 本章学习目标与学科坐标

- **学科定位**：仪器科学（Instrumentation Science）为核心，科学计算（数值卷积、截断误差界、解析加速算子与容差审计）为支撑。
- **核心问题**：前三篇构造出的等离子体本征或出射光谱密度 $I_{\lambda}(\lambda)$ （单位 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ）是无法直接用肉眼或计算机读出的。真实实验室里，光线必须穿过光纤或收光透镜、经过光栅色散与入射狭缝展宽、投射到有限宽度的 CCD/CMOS 像素阵列上，再经由光电转换、暗电流累积、泊松光子散粒噪声、读出电子学噪声、满阱饱和与模数转换（ADC）量化，最终变成一个长度为 $N_{\mathrm{pix}}$ 的计数数组。
- **学完本章后你将掌握**：
  1. 阵列光谱仪从辐射场到像素读数的完整分层观测算子推导；
  2. 波长依赖相对响应 $R(\lambda)$ 的越界策略与浮点边界舍入防御；
  3. 波长依赖伪 Voigt 仪器线型函数（Instrument Line-Spread Function, ILSF）的积分算子形式、支撑截断解析质量界以及“边缘能量损失不得静默重归一化”的物理原则；
  4. 光电探测噪声（读出噪声主导 / 散粒噪声主导 / 满阱饱和三区）、非线性曲率与 ADC 量化的数学建模；
  5. 为什么 ArSpecTwin 中四套仪器前向后端（全链数值、均匀网格高斯、解析高斯、仿射响应高斯）**不存在自动等价保证**，必须依赖定量审计门限判定可用域。

> **科学边界声明**：本章讨论的通用硅基阵列光谱仪模型（`GeneralSpectrometerModel` / `build_generic_silicon_oes_model`）定义的是可配置几何与电子学模板，全部数值结果均为受控模拟假设（`simulation_assumption_only`），**不代表任何真实商品光谱仪的实测标定**；绝对辐射定标还需要收光几何立体角、光学透过率与标准灯逐波长效率标定（见第 10 章）。

---

## 9.1 从物理辐亮度到探测器读数的分层观测算子

在低温等离子体发射光谱（OES）诊断中，常见初学者错误是直接拿等离子体本征谱线峰值 $I_{\lambda}(\lambda_0)$ 去和实验测得的 CCD 计数值做比对。这两者在**物理量纲、谱线形状与统计性质**上都截然不同：

1. **量纲不同**：源谱密度 $I_{\lambda}$ 的 SI 单位是 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ，而探测器输出的是无量纲或计数单位（counts / ADU）；
2. **展宽尺度不同**：第 6 章已算过，低温氩磁控溅射中 Ar I 811.5 nm 的本征热多普勒半高全宽（FWHM）仅约 $2\text{–}3\,\mathrm{pm}$ ，而实验室常见的 Czerny–Turner 光栅阵列光谱仪的仪器分辨率（ILSF FWHM）通常在 $30\text{–}200\,\mathrm{pm}$ （ $0.03\text{–}0.20\,\mathrm{nm}$ ），比本征线宽宽出 $1\text{–}2$ 个数量级！因此探测器上看到的峰形主要由 **ILSF 与像素分箱** 决定，本征线宽信息被高度卷积压扁；
3. **统计特性不同**：本征谱是确定性连续函数，而探测器读数是叠加了离散光子计数泊松涨落、读出电路高斯热噪声、满阱硬截断与 ADC 离散量化的随机向量。

ArSpecTwin 在 `src/arspectwin/instrument/general.py::simulate_general_spectrometer` 中，把整条观测算子严格拆分为 **7 个先后有序的物理与数值阶段**，并把中间关键积分量记录在 `SpectralThroughputAudit` 中，保证每一步能量流向都可审计：

$$
I_{\lambda}(\lambda)
\xrightarrow{\text{① 相对响应 } R(\lambda)}
I_{\lambda}^{(R)}(\lambda) = R(\lambda)\,I_{\lambda}(\lambda)
\xrightarrow{\text{② 变宽 ILSF 卷积}}
I_{\lambda}^{(\mathrm{ILSF})}(\lambda)
\xrightarrow{\text{③ 像素分箱积分}}
E_p
\xrightarrow{\text{④ 曝光与暗底}}
\mu_p
\xrightarrow{\text{⑤ 噪声与宇宙射线}}
\tilde{y}_p
\xrightarrow{\text{⑥ 饱和与非线性}}
\check{y}_p
\xrightarrow{\text{⑦ ADC 量化与坏像元}}
y_p
$$

下面我们按这 7 个阶段，结合源码逐层展开数学推导与数值细节。

![图 9.1 阵列光谱仪数字孪生：伪 Voigt ILSF、像素分箱与读噪/散粒/饱和三区信噪比](./figures/png/tb09_instrument_noise_regimes.png)

---

## 9.2 相对光谱响应 $R(\lambda)$ 与浮点边界容差设计

### 9.2.1 光学系统响应的物理来源

真实光谱仪的光路包含光纤/石英窗透过率、反射镜反射率、闪耀光栅（Blazed Grating）衍射效率以及硅基 CCD/CMOS 传感器的量子效率（Quantum Efficiency, QE）。这些因素相乘得到一个随波长缓变的无量纲相对光谱响应曲线 $R(\lambda) \ge 0$ ：

$$
I_{\lambda}^{(R)}(\lambda) = R(\lambda)\,I_{\lambda}(\lambda)
$$

在 200–1100 nm 宽波段内，硅探测器在紫外（<350 nm）和近红外（>900 nm）的量子效率会急剧滚降；如果不把 $R(\lambda)$ 纳入前向模型，两条分居 750 nm 和 912 nm 的谱线强度比就会被系统性地扭曲，直接导致激发温度 $T_{\mathrm{exc}}$ 的反演偏差（第 10 章与第 11 章将定量分析响应倾斜引起的温度偏置）。

### 9.2.2 越界策略与 `32 * eps * scale` 容差解剖

在 `src/arspectwin/instrument/general.py::_interpolate_instrument_curve` 中，当我们需要把离散表列的响应曲线或 ILSF 曲线插值到源谱网格 `wavelength_m` 上时，必须明确回答一个看似琐碎却极易引入静默误差的问题：**如果源谱网格超出了仪器曲线的覆盖范围，程序应该怎么做？**

`numpy.interp` 的默认行为是把越界值悄悄钳位（clamp）到端点常数，这在科研计算中非常危险——你可能以为自己在用一条 650–950 nm 的标定曲线算 200–1100 nm 宽波段，结果 200–650 nm 全被悄悄填成了 650 nm 处的端点值！因此 ArSpecTwin 在 `GeneralSpectrometerModel` 中强制暴露了显式策略字段 `curve_out_of_bounds_policy: Literal["error", "constant_endpoint"] = "error"`，默认严格报错拒绝静默外推：

```python
# src/arspectwin/instrument/general.py::_interpolate_instrument_curve
scale = max(
    abs(float(wavelength_m[0])),
    abs(float(curve_wavelength_m[0])),
    abs(float(wavelength_m[-1])),
    abs(float(curve_wavelength_m[-1])),
)
coordinate_roundoff_m = 32.0 * np.finfo(np.float64).eps * scale
outside = (
    wavelength_m[0] < curve_wavelength_m[0] - coordinate_roundoff_m
    or wavelength_m[-1] > curve_wavelength_m[-1] + coordinate_roundoff_m
)
if outside and policy == "error":
    raise ValueError(f"{curve_name} curve does not cover the source grid")
```

注意这里一个非常精妙的科学计算细节：**为什么要留出 `32 * eps * scale` 的浮点边界容差？**
因为 YAML 配置以纳米（`nm`）存储端点（例如 `650.0`），读入后乘以 `1e-9` 转为米（`m`），而源网格可能由 `np.linspace` 或空气–真空坐标变换生成。在 IEEE 754 双精度浮点下（机器精度 $\epsilon \approx 2.22\times 10^{-16}$ ），同一物理端点 `650e-9` 与 `650.0 * 1e-9` 或 `linspace` 首末项之间可能相差 $1\text{–}4$ 个末位单位（ULP），即约 $10^{-22}\,\mathrm{m}$ 。如果没有 `32 * eps * scale`（约 $7\times 10^{-21}\,\mathrm{m}$ ，比原子核半径还小 6 个量级），合法对齐的网格就会因为末位舍入误触发越界异常；而真正的越界（哪怕仅 $1\,\mathrm{pm} = 10^{-12}\,\mathrm{m}$ ）仍远大于该容差，会被 100% 拦截。

---

## 9.3 波长依赖的伪 Voigt ILSF 卷积与截断尾审计

### 9.3.1 为什么 ILSF 是随波长变化的积分算子？

教科书入门例题常把光谱仪分辨率写成常数卷积 $(I \ast K)(\lambda) = \int I(\lambda') K(\lambda - \lambda')\,\mathrm{d}\lambda'$ 。但在真实光栅光谱仪中，光栅方程 $d(\sin\alpha + \sin\beta) = m\lambda$ 的线色散 $\mathrm{d}\lambda/\mathrm{d}x$ 随衍射角 $\beta(\lambda)$ 变化，且聚焦镜在不同像场位置存在球差与慧差，导致仪器线型宽度 $w(\lambda)$ （FWHM）与洛伦兹翼占比 $\eta(\lambda) \in [0, 1]$ 都是源波长 $\lambda'$ 的函数。

因此，严格的仪器展宽不是平移不变卷积，而是 **Fredholm 第一类积分算子**：

$$
I_{\lambda}^{(\mathrm{ILSF})}(\lambda) = \int_{\lambda_{\min}}^{\lambda_{\max}} K\!\left(\lambda - \lambda';\, w(\lambda'),\, \eta(\lambda')\right)\, I_{\lambda}^{(R)}(\lambda')\,\mathrm{d}\lambda'
$$

其中 ArSpecTwin 采用归一化的**伪 Voigt（Pseudo-Voigt）核**（`src/arspectwin/instrument/general.py::variable_pseudo_voigt_ilsf`）：

$$
K(\Delta\lambda;\, w, \eta) = (1 - \eta)\, G(\Delta\lambda;\, \sigma) + \eta\, L(\Delta\lambda;\, \gamma)
$$

这里高斯标准差 $\sigma = \frac{w}{2\sqrt{2\ln 2}}$ ，洛伦兹半高半宽 $\gamma = \frac{w}{2}$ 。由于 $\int_{-\infty}^{\infty} G\,\mathrm{d}\Delta\lambda = 1$ 且 $\int_{-\infty}^{\infty} L\,\mathrm{d}\Delta\lambda = 1$ ，对任意 $\eta \in [0, 1]$ ，伪 Voigt 核在全实轴上严格满足单位面积守恒 $\int_{-\infty}^{\infty} K\,\mathrm{d}\Delta\lambda = 1$ 。

### 9.3.2 非均匀网格上的“源点散射”离散化

回忆第 8 章：宽波段模拟的源谱网格 $\lambda_0 < \lambda_1 < \dots < \lambda_{M-1}$ 是**高度非均匀**的（谱线中心步长亚皮米，背景区步长数纳米）。传统 FFT 卷积或 `scipy.ndimage.gaussian_filter1d`（见 `src/arspectwin/instrument/detector.py::gaussian_ilsf`）都严格要求**均匀网格**，无法处理自适应非均匀源网格。

`variable_pseudo_voigt_ilsf` 采用了物理直观且兼容任意递增非均匀网格的**源点散射（Source-point Scatter）梯形求积**方案：
1. 先计算非均匀网格的梯形求积权重向量（`_trapezoid_weights`）：

   ```math
   \Delta_0 = \frac{\lambda_1 - \lambda_0}{2}, \qquad
   \Delta_j = \frac{\lambda_{j+1} - \lambda_{j-1}}{2}\quad (1 \le j \le M-2), \qquad
   \Delta_{M-1} = \frac{\lambda_{M-1} - \lambda_{M-2}}{2}
   ```

2. 遍历每个非零源点 $j$ ，取出当地的 $w_j = w(\lambda_j)$ 与 $\eta_j = \eta(\lambda_j)$ ，用 `np.searchsorted` 在截断支撑窗 $[\lambda_j - S w_j,\, \lambda_j + S w_j]$ （默认 $S = \text{support\_fwhm} = 12.0$ ）内切出受影响的接收网格切片 `[left:right]`，然后累加贡献：

   ```math
   I_{\lambda}^{(\mathrm{ILSF})}(\lambda_k) \mathrel{+}= I_{\lambda}^{(R)}(\lambda_j)\,\Delta_j\, K(\lambda_k - \lambda_j;\, w_j, \eta_j), \qquad k \in [\text{left}, \text{right})
   ```

### 9.3.3 洛伦兹长翼截断误差的解析界（`ilsf_accuracy.py`）

截断支撑窗 $S = 12$ 个 FWHM 够不够宽？我们来做一次严谨的解析误差推导！
对于纯高斯核（ $\eta = 0$ ），在 $\pm S\cdot\mathrm{FWHM}$ 之外丢失的尾部面积为：

$$
\varepsilon_{\mathrm{G}}(S) = \int_{|\Delta\lambda| > S w} G(\Delta\lambda;\, \sigma)\,\mathrm{d}\Delta\lambda = \mathrm{erfc}\!\left(2 S \sqrt{\ln 2}\right)
$$

当 $S = 12$ 时， $2 S \sqrt{\ln 2} \approx 19.98$ ， $\mathrm{erfc}(19.98) \approx 10^{-175}$ ，早就低于双精度下溢，截断误差严格为零。

**但只要引入哪怕一点洛伦兹成分（ $\eta > 0$ ），情况立刻剧变！** 洛伦兹函数按 $\Delta\lambda^{-2}$ 缓慢代数衰减，其截断尾面积为：

$$
\varepsilon_{\mathrm{L}}(S) = 2 \int_{S w}^{\infty} \frac{w/2}{\pi\left(x^2 + (w/2)^2\right)}\,\mathrm{d}x = \frac{2}{\pi}\arctan\!\left(\frac{1}{2 S}\right) \approx \frac{1}{\pi S}
$$

代入 $S = 12$ ： $\varepsilon_{\mathrm{L}}(12) = \frac{2}{\pi}\arctan(1/24) \approx 0.0265$ ，即 **纯洛伦兹翼在 $\pm 12\,\mathrm{FWHM}$ 截断会丢掉高达 2.65% 的能量！** 即使 $\eta = 0.2$ ，也会丢掉 0.53% 的谱线面积！

这正是 `src/arspectwin/instrument/ilsf_accuracy.py` 存在的价值：
- `pseudo_voigt_ilsf_truncated_mass_fraction(support_fwhm, lorentz_fraction)` 精确计算合并截断尾分数：

  ```math
  \varepsilon_{\mathrm{pV}}(S, \eta) = (1 - \eta)\,\mathrm{erfc}\!\left(2 S \sqrt{\ln 2}\right) + \eta\,\frac{2}{\pi}\arctan\!\left(\frac{1}{2 S}\right)
  ```

- 当调用方传入 `max_ilsf_truncated_mass_fraction`（如 $10^{-3}$ ）时，`support_for_pseudo_voigt_mass_limit` 通过倍增区间 + 60 步二分法自动扩张支撑半径 $S$ ，直到满足解析误差上界。例如当 $\eta = 0.25$ 、要求截断损失 $\le 10^{-3}$ 时，支撑半径必须自动扩张至 $S \approx 79.6\,\mathrm{FWHM}$ ！

### 9.3.4 严禁静默重归一化与 `SpectralThroughputAudit`

细心读源码的读者会发现 `detector.py::gaussian_ilsf` 与 `general.py::variable_pseudo_voigt_ilsf` 之间有一个深刻的设计差异：
- 早期均匀网格工具 `gaussian_ilsf` 在卷积后做了一次 `broadened *= before / after` 强制面积归一化；
- 而主生产路径 `variable_pseudo_voigt_ilsf` 在 docstring 中明确立下物理规约：**“Energy outside the supplied wavelength grid is intentionally lost rather than silently renormalized at an edge.”**（溢出源谱网格边界的能量必须忠实丢失，严禁在边缘静默重归一化！）

为什么？设想一条强谱线恰好落在探测器边缘（例如 1099.95 nm，而探测器截止在 1100.0 nm）。物理上，它向右半侧展宽的能量确实掉出了传感器芯片外，探测器只能收到一半光子。如果程序在边缘强行重归一化，就会凭空把逃出芯片的光子塞回芯片内的像元，造成虚假的亮边假象。

为了让用户清晰看见每一阶段究竟保留了多少能量，`src/arspectwin/instrument/throughput.py::build_spectral_throughput_audit` 忠实计算并落盘 `SpectralThroughputAudit` 账本：
- 源谱总积分 $\Phi_{\mathrm{src}} = \int I_{\lambda}\,\mathrm{d}\lambda$ ；
- 响应加权总积分 $\Phi_{R} = \int I_{\lambda}^{(R)}\,\mathrm{d}\lambda$ 及比值 $\Phi_R / \Phi_{\mathrm{src}}$ ；
- ILSF 展宽后总积分 $\Phi_{\mathrm{ILSF}} = \int I_{\lambda}^{(\mathrm{ILSF})}\,\mathrm{d}\lambda$ 及 `ilsf_retained_fraction` $= \Phi_{\mathrm{ILSF}} / \Phi_R$ ；
- 落入探测器全部像素的总积分 $\Phi_{\mathrm{det}} = \sum_p E_p$ 及 `detector_band_retained_fraction` $= \Phi_{\mathrm{det}} / \Phi_{\mathrm{ILSF}}$ 。

如果某次模拟中你看到 `ilsf_retained_fraction = 0.97`，你立刻知道有 3% 能量因翼部截断或源网格过窄而流失——问题被**暴露在阳光下**，而不是被静默归一化掩盖。

---

## 9.4 像素分箱、探测统计噪声、满阱饱和与电子学链路

### 9.4.1 像素积分与期望计数

经过 ILSF 展宽后的连续谱密度 $I_{\lambda}^{(\mathrm{ILSF})}(\lambda)$ 投射到第 $p$ 个像素的波长区间 $[\lambda_{p}^{\mathrm{left}}, \lambda_{p}^{\mathrm{right}}]$ 上，由第 8 章解剖过的 `integrate_pixels` 计算该像素截获的积分辐亮度：

$$
E_p = \int_{\lambda_p^{\mathrm{left}}}^{\lambda_p^{\mathrm{right}}} I_{\lambda}^{(\mathrm{ILSF})}(\lambda)\,\mathrm{d}\lambda \qquad [\mathrm{W\,m^{-2}\,sr^{-1}}]
$$

乘以曝光时间 $t_{\mathrm{exp}}$ （ $\mathrm{s}$ ）和有效辐射–计数转换系数 $C_{\mathrm{conv}}$ （`conversion_counts_m2_sr_per_joule`，单位 $\mathrm{counts\,m^2\,sr\,J^{-1}}$ ），再加上暗电流计数率 $r_{\mathrm{dark}}$ （ $\mathrm{counts\,s^{-1}}$ ）在曝光时间内的累积，得到第 $p$ 个像素的**饱和前线性期望计数**（`expected_linear_counts`）：

$$
\mu_p = E_p\, t_{\mathrm{exp}}\, C_{\mathrm{conv}} + r_{\mathrm{dark}}\, t_{\mathrm{exp}} \qquad [\mathrm{counts}]
$$

检验量纲： $[\mathrm{W\,m^{-2}\,sr^{-1}}]\cdot[\mathrm{s}]\cdot[\mathrm{counts\,m^2\,sr\,J^{-1}}] = [\mathrm{J\,m^{-2}\,sr^{-1}}]\cdot[\mathrm{counts\,m^2\,sr\,J^{-1}}] = [\mathrm{counts}]$ ，严格自洽！

### 9.4.2 泊松散粒噪声、读出噪声与信噪比三区特征

当调用 `simulate_general_spectrometer` 时：
- 若 `rng=None`，直接返回确定性期望计数（用于反演前向模型、敏感度 Jacobian 计算和无噪声基线对比）；
- 若传入显式 `np.random.Generator`，则调用 `src/arspectwin/instrument/detector.py::sample_detector` 叠加两类独立随机噪声：

$$
\tilde{y}_p = N_p + \epsilon_p, \qquad
N_p \sim \mathrm{Poisson}(\mu_p), \qquad
\epsilon_p \sim \mathcal{N}\!\left(0,\, \sigma_{\mathrm{read}}^2\right)
$$

其中 $N_p$ 反映光子到达与暗电子产生的量子离散性（泊松散粒噪声，方差等于均值 $\mu_p$ ）， $\epsilon_p$ 反映片上放大器与读出电路的热噪声（均值为 0、标准差为 $\sigma_{\mathrm{read}}$ 的高斯白噪声）。二者统计独立，故总方差与信噪比（Signal-to-Noise Ratio, SNR，忽略暗底时）满足：

$$
\mathrm{Var}(\tilde{y}_p) = \mu_p + \sigma_{\mathrm{read}}^2, \qquad
\mathrm{SNR}(\mu_p) = \frac{\mu_p}{\sqrt{\mu_p + \sigma_{\mathrm{read}}^2}}
$$

从图 9.1(b) 可清晰看到真实光电探测器的**三个工作区**：
1. **读噪主导区**（ $\mu_p \ll \sigma_{\mathrm{read}}^2$ ）： $\mathrm{SNR} \approx \mu_p / \sigma_{\mathrm{read}} \propto t_{\mathrm{exp}}$ ，此时曝光翻倍可使信噪比翻倍；
2. **散粒噪声主导区**（ $\sigma_{\mathrm{read}}^2 \ll \mu_p < C_{\mathrm{FW}}$ ）： $\mathrm{SNR} \approx \sqrt{\mu_p} \propto \sqrt{t_{\mathrm{exp}}}$ ，达到光子统计量子极限；
3. **满阱饱和区**（ $\tilde{y} _ p \ge C_{\mathrm{FW}}$ ）：电荷势阱溢满，信号被硬裁剪在满阱容量 $C_{\mathrm{FW}}$ （`full_well_counts`），谱线顶部被“削平”，强度信息彻底丢失。

此外，`simulate_general_spectrometer` 还支持可选宇宙射线尖峰注入（以概率 `cosmic_ray_probability` 叠加指数分布高脉冲，记录在 `cosmic_ray_mask` 中），随后按真实硬件信号链顺序执行：
1. **非负裁剪与满阱饱和**（`apply_saturation`）：生成布尔 `saturated_mask = (values >= full_well_counts)` 并裁剪至 $C_{\mathrm{FW}}$ ；
2. **弱非线性响应**（`_apply_nonlinearity`）：对 $|\alpha_{\mathrm{nl}}| < 1$ ，按二次曲率映射

   ```math
   \check{y}_p = y_{\mathrm{sat},p} + \alpha_{\mathrm{nl}}\, y_{\mathrm{sat},p}\left(1 - \frac{y_{\mathrm{sat},p}}{C_{\mathrm{FW}}}\right)
   ```

   该形式在 $0$ 和 $C_{\mathrm{FW}}$ 两端点不动，在中段引入平滑弯曲；
3. **ADC 位数离散量化**（`_quantize`）：对 $b = \text{adc\_bits} \in [1, 32]$ ，最大码字 $Q_{\max} = 2^b - 1$ ，将归一化信号四舍五入至整数码字后再缩放回等效计数域；
4. **坏像元置零与掩膜标记**（`bad_pixel_mask`）：把坏像元置零并显式写入布尔掩膜，供下游反演器（第 11 章）屏蔽。

值得注意的是，`GeneralSpectrometerObservation` 同时返回**饱和前线性期望 `expected_linear_counts`** 与**最终含噪/饱和/量化观测 `counts`** 以及三个独立布尔掩膜（`saturated_mask`、`bad_pixel_mask`、`cosmic_ray_mask`）。这种“分层产物保留”设计让研究者可以分别评估噪声、饱和、非线性与坏像元对反演精度的独立影响。

---

## 9.5 四套仪器前向后端的不等价性与定量审计

在运行一次正演预览时，全链数值卷积 `simulate_general_spectrometer` 耗时几十毫秒完全可以接受；但在第 11 章的六参数多起点非线性反演（需要调用前向模型数百上千次）或大规模参数扫描中，全链非均匀网格逐点卷积会成为明显的性能瓶颈。

为此，ArSpecTwin 历史上演化出了**四套不同的仪器前向计算后端**：

| 后端 | 代表模块 | 物理与数学假设 | 相对速度 |
|---|---|---|---|
| **① 全链数值后端（CPU 基准）** | `instrument/general.py::simulate_general_spectrometer` | 任意非均匀网格、任意波长依赖 $R(\lambda)$ 、任意变宽伪 Voigt ILSF、非线性/饱和/ADC | $1\times$ （最慢、最通用） |
| **② 均匀网格高斯卷积后端** | `instrument/detector.py::gaussian_ilsf` | 均匀源网格、常宽纯高斯 ILSF（卷积后重归一化） | 中等 |
| **③ 解析高斯快速后端** | `instrument/fast_lines.py::GaussianLineInstrumentOperator` | 孤立光学薄纯高斯线 + 平坦 $R$ + 常宽纯高斯 ILSF + 零非线性 | 快 $10^2\text{–}10^3\times$ |
| **④ 仿射响应解析高斯后端** | `instrument/affine_response_lines.py` | 在③基础上允许响应随波长做线性倾斜（仿射响应） | 快 $10^2\times$ |

### 9.5.1 解析高斯快速后端的数学推导（`fast_lines.py`）

为什么后端 ③ 能比全链数值卷积快上百倍？利用两个高斯函数的卷积仍是高斯函数这一解析恒等式！
若一条光学薄谱线的本征线型为标准差 $\sigma_{\mathrm{int}}$ 的高斯函数，而仪器 ILSF 为常宽标准差 $\sigma_{\mathrm{ILSF}} = \mathrm{FWHM} _ {\mathrm{ILSF}} / (2\sqrt{2\ln 2})$ 的纯高斯核，且相对响应 $R(\lambda) \equiv R_0$ 为常数，则卷积后的谱线严格是标准差为

$$
\sigma_{\mathrm{eff}} = \sqrt{\sigma_{\mathrm{int}}^2 + \sigma_{\mathrm{ILSF}}^2}
$$

的高斯函数！于是它在第 $p$ 个像素 $[\lambda_p^{\mathrm{left}}, \lambda_p^{\mathrm{right}}]$ 上的精确积分无需任何源波长网格，直接用标准正态累积分布函数 $\Phi(z)$ （`scipy.special.ndtr`）解析闭式求得：

$$
f_{p,j} = \Phi\!\left(\frac{\lambda_p^{\mathrm{right}} - \lambda_j}{\sigma_{\mathrm{eff}}}\right) - \Phi\!\left(\frac{\lambda_p^{\mathrm{left}} - \lambda_j}{\sigma_{\mathrm{eff}}}\right)
$$

整条光谱只需一次矩阵乘法 `integrated_radiance = pixel_fractions @ radiance`！

### 9.5.2 防静默近似的“契约拒绝”与误差门限审计

快速后端最危险的工程陷阱在于：**开发者在非平坦响应、含洛伦兹成分 ILSF 或非线性探测器上误用了快速解析后端，导致反演结果系统偏移却毫无察觉。**

ArSpecTwin 用两道防线彻底锁死这一风险：
1. **构造期硬拒绝**（`GaussianLineInstrumentOperator.from_model`）：检查到 `ilsf_lorentz_fraction != 0`、`ilsf_fwhm_m` 非恒定、`response` 非平坦或 `nonlinearity_curvature != 0` 时，直接抛出 `ValueError` 拒绝构造，**绝不静默做近似**；
2. **独立一致性审计**（`src/arspectwin/infer/m1_joint_backend_audit.py::audit_m1_joint_backend`）：即便满足构造条件，全链数值离散求积与解析 `ndtr` 之间仍存在网格离散化与支撑截断带来的微小差异。审计模块逐场景重新比对两套后端输出，计算全局相对 $L_2$ 差异与活跃像素（`cpu > max(1.0, 1e-3 * max(cpu))`）上的最大逐像素相对差异，并按显式门限（`RELATIVE_L2_TOLERANCE = 1e-3`，`ACTIVE_MAX_RELATIVE_TOLERANCE = 7e-3`）逐行给出 `within_tolerance` / `outside_tolerance` / `backend_unsupported` 审计表，绝不宣称“四套后端自动等价”。

---

## 9.6 动手实验：`lab09_spectrometer_noise_and_saturation.py`

请运行本章配套实验脚本 [lab09_spectrometer_noise_and_saturation.py](./labs/lab09_spectrometer_noise_and_saturation.py)：

```powershell
.venv\Scripts\python.exe docs/textbook/labs/lab09_spectrometer_noise_and_saturation.py
```

实验内容与观察要点：
1. 调用 `build_generic_silicon_oes_model` 与 `simulate_general_spectrometer`，分别在短曝光（读噪主导）、中曝光（散粒噪声主导）与超长曝光（满阱饱和）下仿真 Ar I 811.5 nm 观测计数，打印 `saturated_mask` 计数与三区实测 SNR；
2. 对比 `lorentz_fraction = 0.0` 与 `lorentz_fraction = 0.25` 在固定 `support_fwhm=12` 与开启 `max_ilsf_truncated_mass_fraction=1e-3` 时的 `SpectralThroughputAudit.ilsf_retained_fraction` 变化；
3. 验证 `GaussianLineInstrumentOperator.from_model` 在平坦纯高斯条件下与全链数值后端的一致性（打印相对 $L_2$ 误差），以及注入非零洛伦兹成分后被准确拒绝抛错。

---

## 9.7 习题与思考题

1. **概念辨析**：为什么实验室常见光栅阵列光谱仪（ $\mathrm{FWHM} _ {\mathrm{ILSF}} \approx 0.1\,\mathrm{nm}$ ）测出的低温氩 811.5 nm 谱线半宽，无法直接用来通过热多普勒公式反推气体温度 $T_{\mathrm{g}}$ ？如果想要从 OES 线宽反推 $T_{\mathrm{g}} \approx 500\,\mathrm{K}$ ，仪器分辨率至少需要达到什么数量级？
2. **解析推导**：由洛伦兹线型 $L(x; \gamma) = \frac{\gamma}{\pi(x^2 + \gamma^2)}$ 严格推导 `ilsf_accuracy.py` 中的公式 $\varepsilon_{\mathrm{L}}(S) = \frac{2}{\pi}\arctan\!\left(\frac{1}{2 S}\right)$ ，并计算当 $\eta = 0.5$ 、要求截断能量损失不超过 $10^{-4}$ 时，支撑半径 $S$ 至少需要多少个 FWHM？
3. **误差分析**：解释为什么 `variable_pseudo_voigt_ilsf` 拒绝在源谱网格边缘对卷积核做重归一化，而 `SpectralThroughputAudit` 却把 `ilsf_retained_fraction` 写入清单。如果在边缘强行重归一化，会对靠近探测器边界的谱线强度和激发温度拟合引入什么方向的系统误差？
4. **探测统计**：一台 16 bit 探测器满阱容量 $C_{\mathrm{FW}} = 65535\,\mathrm{counts}$ ，读出噪声 $\sigma_{\mathrm{read}} = 10\,\mathrm{counts}$ 。计算其从读噪主导过渡到散粒噪声主导的临界计数 $\mu_{\mathrm{cross}}$ ，以及在单个像素不饱和前提下所能达到的理论最高单次曝光 SNR。
5. **编程改造**：利用 `src/arspectwin/instrument/general.py` 构造一个具有线性倾斜相对响应（从 650 nm 的 $0.8$ 线性上升到 950 nm 的 $1.2$ ）的 `GeneralSpectrometerModel`，尝试将其传入 `GaussianLineInstrumentOperator.from_model`，记录异常信息；并对比倾斜响应前后 750.4 nm 与 811.5 nm 两条谱线的期望计数比变化了多少百分比。
6. **数值审计**：分析 `simulate_general_spectrometer` 中 `nonlinearity_curvature` 的公式 $\check{y} = y + \alpha y(1 - y/C_{\mathrm{FW}})$ ，证明当 $|\alpha| < 1$ 时映射在 $[0, C_{\mathrm{FW}}]$ 上严格单调递增，并说明为何 `__post_init__` 必须拒绝 $|\alpha| \ge 1$ 。

---

## 9.8 参考文献

1. Thorne, A., Litzén, U., & Johansson, S. (1999). *Spectrophysics: Principles and Applications*. Springer. (第 11–13 章：光栅光谱仪色散、仪器线型与探测器噪声基础)
2. Kunze, H.-J. (2009). *Introduction to Plasma Spectroscopy*. Springer. (第 10 章：实验光学仪器与辐射标定)
3. Janesick, J. R. (2001). *Scientific Charge-Coupled Devices*. SPIE Press. (CCD 散粒噪声、读出噪声、满阱容量与光子转移曲线经典专著)
4. ArSpecTwin 源码与文档：`src/arspectwin/instrument/general.py`、`src/arspectwin/instrument/detector.py`、`src/arspectwin/instrument/ilsf_accuracy.py`、`src/arspectwin/instrument/throughput.py`、`src/arspectwin/instrument/fast_lines.py`、`src/arspectwin/infer/m1_joint_backend_audit.py`。

---

> [← 上一章：第 8 章 宽波段多尺度合成中的科学计算工程](./ch08_multiscale_scientific_computing.md) · [返回总目录](./README.md) · [下一章：第 10 章 时间分辨扫描采集与真实实验标定接口 →](./ch10_scan_acquisition_and_calibration.md)
