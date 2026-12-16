> [← 上一章：第 5 章 奇异速率矩阵求解与机制归账](./ch05_rate_matrix_and_flux_budget.md) · [返回总目录](./README.md) · [下一章：第 7 章 自吸收、均匀平板辐射传输与连续谱 →](./ch07_self_absorption_and_continuum.md)

# 第 6 章 自发辐射、光学薄光谱与五大物理线型展宽

> **学习目标与学科坐标**
> - **核心工程问题**：如何把第 4–5 章算出的激发态粒子数分布（玻尔兹曼柱密度或碰撞–辐射体密度）严格映射为连续波长坐标上的本征谱辐亮度密度 $I_\lambda(\lambda)$ ，并在低温直流磁控溅射（DCMS）与高功率脉冲磁控溅射（HiPIMS）工况下定量拆解五大物理线型展宽机制。
> - **学科交叉**：等离子体物理（重粒子速度分布、中性碰撞与电子微场扰动）× 原子与发射光谱学（爱因斯坦系数、分支比、五大展宽物理模型）× 科学计算（复误差函数 `wofz` 稳定求值与退化分支防御）。
> - **源码主线**：`src/arspectwin/spectra/lines.py`、`src/arspectwin/spectra/atomic.py`、`src/arspectwin/spectra/cr.py`、`src/arspectwin/spectra/broadening.py`、`src/arspectwin/spectra/photon_energy.py`、`src/arspectwin/simulate/broadband_forward.py`。

前两章我们沿着“电子碰撞与辐射跃迁动力学”主线，完成了从电子能量分布函数（EEDF）到激发态布居数 $n_u$ （或柱密度 $N_u$ ）的求解。然而，光谱仪并不会直接“读出”等离子体中各能级的粒子数密度——它接收的是沿着有限视线（Line of Sight, LOS）射出、并按波长展开的电磁辐射能量流。

本章开启第三篇**发射光谱学、辐射传输与多尺度科学计算**。我们先从光学薄（Optically Thin）极限下的爱因斯坦自发辐射出发，厘清柱密度与体密度接口、光子能量约定与同上能级分支比的微妙差异；随后从第一性原理逐一推导热多普勒、自然辐射、压致范德瓦尔斯、电子碰撞斯塔克四类本征展宽以及 Voigt 卷积线型的复分析表达，并逐行解剖 ArSpecTwin 层次 2（Layer 2）物理展宽内核 `src/arspectwin/spectra/broadening.py` 与 `src/arspectwin/spectra/lines.py` 的实现边界；最后在 DCMS 与 HiPIMS 峰值两种真实磁控溅射参数下给出完整的量级对照。

---

## 6.1 爱因斯坦跃迁系数与光学薄整线辐亮度

### 6.1.1 爱因斯坦系数与细微平衡关系

考虑一个原子体系中的一对束缚态能级：上能级 $u$ （能量 $E_u$ 、统计权重 $g_u = 2J_u + 1$ ）与下能级 $l$ （能量 $E_l < E_u$ 、统计权重 $g_l = 2J_l + 1$ ），二者之间的跃迁中心频率满足 $\nu_0 = (E_u - E_l)/h$ 。1917 年爱因斯坦（Albert Einstein）以唯象辐射跃迁概率描述了束缚–束缚（Bound–Bound）辐射与原子布居耦合的三种基本过程（Rybicki & Lightman 1979 §1.6；Kunze 2009 §3.2）：

1. **自发辐射（Spontaneous Emission）**：处于上能级 $u$ 的原子在无外界辐射场驱动下自发跃迁至下能级 $l$ 并放出一个光子，单位时间跃迁概率为爱因斯坦自发辐射系数 $A_{ul}$ （SI 单位： $\mathrm{s}^{-1}$ ）。
2. **受激吸收（Photoabsorption）**：处于下能级 $l$ 的原子在频率 $\nu$ 附近的辐射场作用下吸收光子跃迁至上能级 $u$ 。
3. **受激发射（Stimulated Emission）**：处于上能级 $u$ 的原子在入射辐射场诱导下跃迁至下能级 $l$ ，发射出与入射光子同频、同向、同相的相干光子。

在光谱学与天体物理文献中，受激系数 $B_{lu}$ 与 $B_{ul}$ 存在两种常见的归一化约定：一种以**角度平均单色辐亮度**（Mean Specific Intensity） $J_\nu = \frac{1}{4\pi}\oint I_\nu\,\mathrm{d}\Omega$ （SI 单位： $\mathrm{W\,m^{-2}\,sr^{-1}\,Hz^{-1}}$ ）定义，另一种以**单色辐射能量密度** $u_\nu = \frac{4\pi}{c}J_\nu$ （SI 单位： $\mathrm{J\,m^{-3}\,Hz^{-1}}$ ）定义。采用 Rybicki & Lightman (1979) 与 Kunze (2009) 的标准辐亮度约定（ $I_\nu$ 约定），单位时间、单位体积内三种跃迁事件数分别为 $n_u A_{ul}$ 、 $n_l B_{lu} \bar{J}$ 与 $n_u B_{ul} \bar{J}$ ，其中 $\bar{J} = \int_0^\infty J_\nu \varphi_\nu(\nu)\,\mathrm{d}\nu$ 为线型加权平均辐亮度。此时 $B_{lu}, B_{ul}$ 的 SI 单位为 $\mathrm{m^2\,sr\,J^{-1}\,s^{-1}}$ （若改用 $u_\nu$ 约定，则数值放大 $c/(4\pi)$ 倍，单位为 $\mathrm{m^3\,J^{-1}\,s^{-2}}$ ）。

在热力学平衡（Thermodynamic Equilibrium）下，能级布居满足玻尔兹曼分布 $n_u / n_l = (g_u / g_l)\exp(-h\nu_0 / k_B T)$ ，辐射场满足普朗克黑体分布 $J_\nu = B_\nu(T) = \frac{2h\nu^3}{c^2}\left[\exp(h\nu / k_B T) - 1\right]^{-1}$ ，且向上的吸收速率严格等于向下的自发加受激发射速率：

$$
n_l B_{lu} B_\nu(T) = n_u A_{ul} + n_u B_{ul} B_\nu(T)
$$

将 $n_u / n_l$ 代入并要求该等式对任意温度 $T$ 恒成立，即可导出与等离子体热力学状态无关的纯原子常数关系——**爱因斯坦关系（Einstein Relations）**：

$$
g_l B_{lu} = g_u B_{ul}, \qquad \frac{A_{ul}}{B_{ul}} = \frac{2h\nu_0^3}{c^2}
$$

> **适用条件与物理说明**（Rybicki & Lightman 1979 §1.6；Kunze 2009 §3.2）：尽管推导借助了热力学平衡，但 $A_{ul}, B_{ul}, B_{lu}$ 完全由原子波函数与偶极跃迁矩阵元决定，与等离子体是否处于局域热平衡（LTE）无关。因此上述两组关系在高度非平衡的低温磁控溅射等离子体中依然严格成立。我们将在第 7 章直接借助这两组关系从 NIST 的 $A_{ul}$ 导出逐线自吸收系数 $\kappa_{ul}(\lambda)$ 。

### 6.1.2 光学薄整线辐亮度与柱密度/体密度接口区分

当等离子体对跃迁 $u \to l$ 处于**光学薄（Optically Thin）**极限（单色光学厚度 $\tau(\lambda) \ll 1$ ，重吸收可忽略）且发射**各向同性（Isotropic）**、受激发射与散射可忽略时，单位体积内自发辐射的功率发射系数（Integrated Volume Emissivity，单位 $\mathrm{W\,m^{-3}\,sr^{-1}}$ ）为：

$$
\varepsilon_{ul} = \frac{1}{4\pi}\, n_u A_{ul}\, \Delta E_{ul}
$$

其中 $n_u$ 为上能级体密度（ $\mathrm{m}^{-3}$ ）， $\Delta E_{ul}$ 为单光子能量（ $\mathrm{J}$ ），因子 $1/(4\pi)$ 源于全空间 $4\pi\,\mathrm{sr}$ 立体角均匀发射。沿观测视线路径 $s \in [0, L]$ 积分，便得到**光学薄整线辐亮度（Optically Thin Integrated Line Radiance）**（Kunze 2009 §3.2；见 `docs/PHYSICS_MODELS.md`）：

$$
I_{ul} = \int_0^L \varepsilon_{ul}(s)\,\mathrm{d}s = \frac{N_u A_{ul} \Delta E_{ul}}{4\pi}, \qquad N_u \equiv \int_0^L n_u(s)\,\mathrm{d}s
$$

- **SI 单位核验**： $[N_u] = \mathrm{m}^{-2}$ ， $[A_{ul}] = \mathrm{s}^{-1}$ ， $[\Delta E_{ul}] = \mathrm{J}$ ，故 $[I_{ul}] = \mathrm{J\,s^{-1}\,m^{-2}\,sr^{-1}} = \mathrm{W\,m^{-2}\,sr^{-1}}$ 。
- **光子辐亮度（Photon Radiance）**：将 $I_{ul}$ 除以单光子能量 $\Delta E_{ul}$ ，即得单位时间单位面积单位立体角发射的光子数 $\Phi_{ul} = I_{ul}/\Delta E_{ul} = N_u A_{ul} / (4\pi)$ （单位 $\mathrm{photons\,m^{-2}\,sr^{-1}\,s^{-1}}$ ）。
- **均匀视线特例**：若沿路径 $n_u(s) = n_u$ 为常数，则柱密度简化为 $N_u = n_u L$ 。

在 ArSpecTwin 源码中，柱密度接口与体密度接口被清晰地划分为三个层次，绝不允许静默混淆量纲：

1. **底层薄线原语 `src/arspectwin/spectra/lines.py::line_radiance`**：
   函数签名显式命名第一参数为 `upper_column_density_m2`（单位 $\mathrm{m}^{-2}$ ），以经典表列波长公式计算：
   ```python
   result = h * c * a_value * density / (4.0 * np.pi * wavelength)
   ```
   该函数强制校验 `density >= 0`、`a_value > 0`、`wavelength > 0` 且全有限，输入非柱密度会在后续量纲审计中直接暴露。
2. **M1 有效玻尔兹曼入口 `src/arspectwin/spectra/atomic.py::atomic_m1_line_radiance` 与 `atomic_m1_spectrum`**：
   M1 模型以选定跃迁集合所涉及的**去重上能级集合** $\{u\}$ 为归一化域，调用 `boltzmann_population(upper_energy, upper_degeneracy, excitation_temperature_eV)` 计算相对布居 $p_u = g_u e^{-E_u / T_{\mathrm{exc}}} / \sum_{u'} g_{u'} e^{-E_{u'}/T_{\mathrm{exc}}}$ （采用减去最大对数项 `log_population -= np.max(log_population)` 的 log-sum-exp 技巧防止浮点下溢/上溢），再乘以标量总上能级柱密度 `total_upper_column_density_m2` 得到各上能级柱密度 $N_u = p_u N_{\mathrm{upper,tot}}$ 。关键细节在于：若多个跃迁共享同一上能级 $u$ （如 Ar I $2p_2$ 能级同时向下发射 696.5 nm、727.3 nm、826.5 nm），`upper_level_ids` 先通过集合去重再按 `(energy_eV, level_id)` 排序，**避免同一上能级在归一化中被重复计数**。
   在宽波段层 `src/arspectwin/simulate/broadband_forward.py` 的 `boltzmann_neutral_gas` 模式下，上层服务进一步以基态和选定能级构造截断配分函数 $Z_{\mathrm{trunc}}(T_{\mathrm{exc}})$ ，把中性氩体密度 $n_{\mathrm{Ar}}$ 与光程 $L$ 映射为 $N_{\mathrm{upper,tot}} = n_{\mathrm{Ar}} L \sum_u g_u e^{-E_u/T_{\mathrm{exc}}} / Z_{\mathrm{trunc}}(T_{\mathrm{exc}})$ 后委托 `atomic_m1_spectrum`，并明确标记 `simulation_assumption_only`。
3. **M2 约化碰撞–辐射入口 `src/arspectwin/spectra/cr.py::atomic_cr_spectrum`**：
   CR 求解器输出的是各能级的**体密度**字典 `population_by_level_m3`（单位 $\mathrm{m}^{-3}$ ），因此该接口同时强制要求正有限光程参数 `line_of_sight_m`（单位 $\mathrm{m}$ ），在内部显式完成 $N_u = n_u \cdot L$ （`line_population_m3 * line_of_sight_m`）的乘法转换后再调用 `line_radiance` 或能级差公式。

此外，正如第 2 章所述，公式中 $\Delta E_{ul}$ 的数值取值存在两种显式可追踪约定（`src/arspectwin/spectra/photon_energy.py::PhotonEnergyConvention`）：
- `hc_over_tabulated_wavelength`（历史默认 `LEGACY_PHOTON_ENERGY_CONVENTION`）：直接取 $hc / \lambda_{\mathrm{tab}}$ 。当 $\lambda_{\mathrm{tab}}$ 为标准空气波长时，因空气折射率 $n_{\mathrm{air}} \approx 1.000275$ （红–近红外区），所得能量比真实真空能级差偏高约 $2.7\times 10^{-4}$ ；保留为默认仅为了冻结历史产物可逐位复现。
- `level_energy_difference`：直接取 $(E_u - E_l)\,e$ （由 NIST 能级表能量差乘元电荷 $e$ 得焦耳），物理上不受空气折射率偏移污染。

`atomic_m1_spectrum` 与 `atomic_cr_spectrum` 同时提供了 `wavelength_medium` 关键字：传入 `"air"` 或 `"vacuum"` 时通过 `line_centers_for_medium` 按 Peck–Reeder (1972) 标准空气色散（185–1700 nm 域内不外推）统一转换谱线中心；省略时保留表列中心以兼容冻结回归测试。

### 6.1.3 同上能级分支比：光子比与能量比的辨析

当同一上能级 $u$ 通过两条不同允许跃迁 $u \to l_1$ 与 $u \to l_2$ 发生自发辐射时，在光学薄极限下，二者辐亮度之比中完全消去了未知的上能级柱密度 $N_u$ 与几何光程 $L$ ，只留下纯原子常数：

$$
R_{\mathrm{ph}}(1,2) \equiv \frac{\Phi_{u l_1}}{\Phi_{u l_2}} = \frac{A_{u l_1}}{A_{u l_2}}, \qquad R_E(1,2) \equiv \frac{I_{u l_1}}{I_{u l_2}} = \frac{A_{u l_1}\,\Delta E_{u l_1}}{A_{u l_2}\,\Delta E_{u l_2}} = \frac{A_{u l_1}\,\lambda_{\mathrm{vac},2}}{A_{u l_2}\,\lambda_{\mathrm{vac},1}}
$$

这一简洁性质使**同上能级分支比（Branching Ratio）**成为发射光谱学中极少数“完全不依赖等离子体模型（无需 LTE、无需 EEDF、无需 CR 速率）”的实验诊断探针：
1. 若实验测得的两条同上能级谱线的相对辐亮度比显著偏离理论 $R_E$ ，而两线波长相距不远，则首要嫌疑是**自吸收效应**（第 7 章）——因为两条支路往往终止于不同下能级（例如一个终态为高密度 4s 亚稳态，另一个终态为低密度 4s 共振态），导致光学厚度 $\tau_1 \neq \tau_2$ ；
2. 若两条支路均确认光学薄，则实测计数比与理论 $R_E$ （或 $R_{\mathrm{ph}}$ ，取决于探测器以能量还是光子计数标定）之比直接给出光谱仪在这两个波长之间的**相对光谱响应比**（Relative Spectral Sensitivity），这就是经典的分支比相对标定法。

**算例 6.1（Ar I $2p_2$ 能级双支路核验）**：取 NIST ASD v5.12 中 Ar I $2p_2$ 能级（组态 `3s2.3p5.(2P*<1/2>).4p`，项 `2[1/2]`， $J=1, g_u=3, E_u=13.32785705\,\mathrm{eV}$ ）向下跃迁至 $1s_2$ （826.4522 nm， $A_1 = 1.53\times 10^7\,\mathrm{s}^{-1}$ ）与 $1s_5$ （696.5431 nm， $A_2 = 6.40\times 10^6\,\mathrm{s}^{-1}$ ）的两条常见诊断线：
- 光子分支比： $R_{\mathrm{ph}} = A_1 / A_2 = 1.53\times 10^7 / 6.40\times 10^6 = 2.390625$ ；
- 能量辐亮度分支比： $R_E = R_{\mathrm{ph}} \times (696.5431 / 826.4522) \approx 2.014845$ （用能级差 $(13.32785705 - 11.82807116)/(13.32785705 - 11.54835442)$ 核验完全相容至 $10^{-5}$ 量级，差异来自 696.5 nm 与 826.5 nm 间微弱的空气色散差，见 `src/arspectwin/spectra/photon_energy.py::audit_photon_energy_conventions`）。

如果初学者在对比理论能量辐亮度比 $R_E \approx 2.015$ 与光子计数型 CCD/PMT 实测比 $R_{\mathrm{ph}} \approx 2.391$ 时忘记乘以波长因子 $\lambda_2 / \lambda_1$ ，就会在 696–826 nm 区间引入高达 $18.6\%$ 的系统误差。

---

## 6.2 单位面积归一化线型函数与五大展宽机制完整推导

真实的原子谱线并不是严格单色的狄拉克 $\delta$ 函数，而是按一定的概率密度分布展宽在中心波长 $\lambda_0$ 周围。定义波长坐标上的**单位面积归一化线型函数（Area-Normalized Line Profile）** $\varphi_\lambda(\lambda - \lambda_0)$ （SI 单位： $\mathrm{m}^{-1}$ ），满足：

$$
\varphi_\lambda(\lambda - \lambda_0) \ge 0, \qquad \int_{-\infty}^{+\infty} \varphi_\lambda(\lambda - \lambda_0)\,\mathrm{d}\lambda = 1
$$

在光学薄极限下，多条孤立发射线叠加得到的**本征谱辐亮度密度（Intrinsic Spectral Radiance Density）**（SI 单位： $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ）为：

$$
I_\lambda^{\mathrm{thin}}(\lambda) = \sum_{ul} I_{ul}\,\varphi_\lambda\!\left(\lambda - \lambda_{0,ul};\,\sigma_{ul},\,\gamma_{ul}\right)
$$

这一线性叠加直接对应 `src/arspectwin/spectra/lines.py::intrinsic_spectrum`。必须强调两个基本约定：
1. **宽度参数定义**：高斯（Gaussian）线型使用**标准差** $\sigma$ （单位 $\mathrm{m}$ ），其半高全宽（Full Width at Half Maximum, FWHM）为 $\mathrm{FWHM} _ {\mathrm{G}} = 2\sqrt{2\ln 2}\,\sigma \approx 2.354820\,\sigma$ ；洛伦兹（Lorentzian）线型使用**半高半宽**（Half Width at Half Maximum, HWHM） $\gamma$ （单位 $\mathrm{m}$ ），其全宽为 $\mathrm{FWHM} _ {\mathrm{L}} = 2\gamma$ 。混用 FWHM 与 $\sigma$ （或 HWHM）会导致宽度偏差超过 2 倍、线芯峰高与自吸收光学厚度 $\tau_0$ 偏差同样超过 2 倍。
2. **本征线型位于辐射传输与仪器响应之前**：物理展宽决定原子自身的吸收与发射截面形状，因此必须先构造本征线型、再执行均匀平板自吸收传输（第 7 章）、最后才卷积光谱仪仪器线型函数（ILSF，第 9 章）。

下面我们逐一从第一性原理推导 ArSpecTwin 层次 2 物理展宽引擎 `src/arspectwin/spectra/broadening.py` 中的五项核心机制。

### 6.2.1 机制一：热多普勒展宽（Thermal Doppler Broadening）

处于温度 $T_g$ （K）的发光中性氩原子（或离子）沿观测视线方向具有速度分量 $v_s$ 。在局域重粒子麦克斯韦速度分布假设下， $v_s$ 服从一维高斯分布：

$$
f(v_s)\,\mathrm{d}v_s = \sqrt{\frac{m_{\mathrm{Ar}}}{2\pi k_B T_g}} \exp\!\left(-\frac{m_{\mathrm{Ar}} v_s^2}{2 k_B T_g}\right)\mathrm{d}v_s
$$

在低温等离子体中，氩原子的热运动速度 $v_{\mathrm{th}} \sim \sqrt{2 k_B T_g / m_{\mathrm{Ar}}} \approx 400\text{–}600\,\mathrm{m\,s^{-1}}$ ，远小于光速 $c \approx 2.998\times 10^8\,\mathrm{m\,s^{-1}}$ （ $v_s / c \sim 10^{-6}$ ），适用非相对论一阶多普勒频移：

$$
\frac{\Delta\lambda}{\lambda_0} = \frac{\lambda - \lambda_0}{\lambda_0} = \frac{v_s}{c} \implies v_s = c\frac{\Delta\lambda}{\lambda_0}, \quad \mathrm{d}v_s = \frac{c}{\lambda_0}\,\mathrm{d}\lambda
$$

将变量替换代入速度分布，立即得到单位面积归一化的高斯线型函数 $G(\Delta\lambda; \sigma_{\mathrm{D}})$ 与热多普勒标准差 $\sigma_{\mathrm{D}}$ （Kunze 2009 §9.2）：

$$
G(\Delta\lambda;\,\sigma_{\mathrm{D}}) = \frac{1}{\sigma_{\mathrm{D}}\sqrt{2\pi}} \exp\!\left(-\frac{\Delta\lambda^2}{2\sigma_{\mathrm{D}}^2}\right), \qquad \sigma_{\mathrm{D}}(\lambda_0, T_g) = \lambda_0 \sqrt{\frac{k_B T_g}{m_{\mathrm{Ar}} c^2}}
$$

- **公式来源与常数**：Kunze (2009) §9.2；`src/arspectwin/spectra/broadening.py::thermal_doppler_sigma_m` 中使用 `scipy.constants` 的 $k_B, c, u$ 与 IUPAC 自然氩标准原子量 `ARGON_ATOMIC_MASS_U = 39.948`（ $m_{\mathrm{Ar}} = 39.948\,\mathrm{u} \approx 6.63352\times 10^{-26}\,\mathrm{kg}$ ）。
- **SI 单位核验**： $[k_B T_g / (m_{\mathrm{Ar}} c^2)] = \mathrm{J} / (\mathrm{kg\,m^2\,s^{-2}}) = 1$ （无量纲），故 $[\sigma_{\mathrm{D}}] = [\lambda_0] = \mathrm{m}$ 。
- **适用条件与近似假设**：要求发光重粒子沿视线速度服从单一温度 $T_g$ 的麦克斯韦分布，不含靶面高速反冲溅射氩原子的非热双温尾、电离离子鞘层定向漂移（会引起额外多普勒频移或非对称展宽）及宏观湍流速度场。若需区分重粒子发射体质量（例如后续扩展到金属溅射原子），函数提供了显式关键字 `emitter_mass_kg`。

代入数值可获得直观的物理量级： $\sqrt{k_B / (m_{\mathrm{Ar}} c^2)} \approx 4.812\times 10^{-8}\,\mathrm{K}^{-1/2}$ 。因此对 Ar I 811.5311 nm 谱线，当 $T_g = 400\,\mathrm{K}$ 时 $\sigma_{\mathrm{D}} = 0.7811\,\mathrm{pm}$ （ $\mathrm{FWHM} _ {\mathrm{D}} = 1.839\,\mathrm{pm}$ ）；当 HiPIMS 气体加热至 $T_g = 700\,\mathrm{K}$ 时 $\sigma_{\mathrm{D}} = 1.0332\,\mathrm{pm}$ （ $\mathrm{FWHM} _ {\mathrm{D}} = 2.433\,\mathrm{pm}$ ）。

### 6.2.2 机制二：自然（辐射）展宽（Natural / Radiative Broadening）

即使在绝对零度且完全孤立的真空中，激发态原子也不可能具有绝对尖锐的能量。根据海森堡时间–能量不确定性原理（或经典阻尼偶极振子辐射阻尼模型，Kunze 2009 §9.1），寿命为 $\tau_u$ 的激发态具有有限能级宽度 $\Delta E_u \sim \hbar / \tau_u$ 。

由 Weisskopf–Wigner 量子电动力学理论，若上能级总自发辐射衰减率为 $\Gamma_u = \sum_{k < u} A_{uk}$ 、下能级总衰减率为 $\Gamma_l = \sum_{m < l} A_{lm}$ ，则电场振幅按 $e^{-(\Gamma_u + \Gamma_l)t/2} e^{-\mathrm{i}\omega_0 t}$ 指数衰减。对其作单边傅里叶变换并取功率谱归一化，得到角频率坐标下的洛伦兹线型，其角频率全宽（FWHM）为 $\Delta\omega_{\mathrm{nat}} = \Gamma_u + \Gamma_l$ 。

利用 $\omega = 2\pi c / \lambda$ 的微分关系 $|\mathrm{d}\omega| = \frac{2\pi c}{\lambda_0^2}|\mathrm{d}\lambda|$ ，把角频率半高全宽 $\Delta\omega_{\mathrm{nat}}$ 换算为波长半高半宽（HWHM） $\gamma_{\mathrm{nat}} = \frac{1}{2}\Delta\lambda_{\mathrm{nat}}$ ：

$$
\gamma_{\mathrm{nat}} = \frac{1}{2}\cdot\frac{\lambda_0^2}{2\pi c}\,\Delta\omega_{\mathrm{nat}} = \frac{\lambda_0^2}{4\pi c}(\Gamma_u + \Gamma_l) \ge \frac{\lambda_0^2 A_{ul}}{4\pi c}
$$

在 `src/arspectwin/spectra/broadening.py::natural_lorentz_hwhm_m` 中，ArSpecTwin 实现的是**单跃迁自发辐射下界（Single-Transition Lower Bound）**：

$$
\gamma_{\mathrm{nat}}(\lambda_0, A_{ul}) = \frac{\lambda_0^2 A_{ul}}{4\pi c}
$$

- **公式来源与 SI 单位**：Kunze (2009) §9.1； $[\lambda_0^2 A_{ul} / c] = \mathrm{m^2\,s^{-1} / (m\,s^{-1})} = \mathrm{m}$ 。
- **为何明确称为“单跃迁下界”**：当仅提供选定窗口内的部分跃迁清单（而非原子全波段完备跃迁表，例如未含真空紫外 $4s \to 3p^6$ 共振线 $A \sim 10^8\text{–}5\times 10^8\,\mathrm{s}^{-1}$ ）时，无法从当前输入子集闭合求和全部 $\sum A_{uk}$ 与 $\sum A_{lm}$ 。因此代码与文档（`docs/PHYSICS_MODELS.md`）明确标注公式给出的是单跃迁下界：对于终态为亚稳态（ $\Gamma_l \approx 0$ ）且强主支路（如 811.5 nm 几乎占满 $2p_9 \to 1s_5$ 单一衰变通道， $A = 3.30\times 10^7\,\mathrm{s}^{-1}$ ），单跃迁下界 $\gamma_{\mathrm{nat}} = 5.77\times 10^{-3}\,\mathrm{pm}$ 与真实总自然宽度极为接近；而对于终态为共振态 $1s_2/1s_4$ （向基态有 VUV 强衰变）的谱线，真实自然宽度可高出 1 个量级，但不改变其在磁控溅射中仍远小于热多普勒宽度的总体格局。

### 6.2.3 机制三：压致范德瓦尔斯展宽（van der Waals Pressure Broadening）

在中性气体背景中，处于激发态的发光原子 $A^\ast$ 与基态中性氩原子 $B$ （中性扰动体，Perturber）靠近时，即使二者都不带净电荷也没有永久电偶极矩，发光原子外层电子的瞬时偶极涨落仍会诱导扰动体产生瞬时偶极矩，从而产生二阶微扰吸引势——**范德瓦尔斯相互作用（van der Waals Interaction）**：

$$
V_k(r) = -\frac{C_{6,k}}{r^6}, \qquad k \in \{u, l\}
$$

当发光原子从上能级 $u$ 跃迁至下能级 $l$ 时，上下能级感受到的势能偏移之差引起跃迁角频率的瞬时偏移 $\Delta\omega(r) = -\Delta C_6 / (\hbar r^6)$ ，其中 $\Delta C_6 = |C_{6,u} - C_{6,l}|$ 。在**冲击近似（Impact Approximation）**下——即单次碰撞的持续时间 $\tau_{\mathrm{coll}} \sim \rho_W / \bar{v}$ （ $\rho_W$ 为 Weisskopf 碰撞半径）远小于两次碰撞之间的平均自由时间，且发射光子的频率失谐 $|\Delta\omega| \ll 1/\tau_{\mathrm{coll}}$ ——大量彼此独立、随机到达的碰撞对原子发射波列施加随机相位跳变，经傅里叶变换后产生对称的洛伦兹线型。

根据 **Lindholm–Foley 冲击理论**（Kunze 2009 Eq. 9.57–9.58；Konjević 1999 *Phys. Rep.* 316, 339），对 $r^{-6}$ 势积分相位偏移截面的解析结果为角频率全宽（FWHM）：

$$
\Delta\omega_{\mathrm{vdW}} = 8.18 \left(\frac{\Delta C_6}{\hbar}\right)^{2/5} \bar{v}^{3/5} n_{\mathrm{Ar}}
$$

转换到波长半高半宽（HWHM）即为：

$$
\gamma_{\mathrm{vdW}} = \frac{\lambda_0^2}{4\pi c}\,\Delta\omega_{\mathrm{vdW}} = \frac{\lambda_0^2}{4\pi c}\cdot 8.18 \left(\frac{\Delta C_6}{\hbar}\right)^{2/5} \bar{v}^{3/5} n_{\mathrm{Ar}}
$$

下面我们把系数 $\Delta C_6$ 与 $\bar{v}$ 的每一项都与 `src/arspectwin/spectra/broadening.py` 源码逐一对齐：

1. **有效主量子数（Effective Principal Quantum Number）**（`effective_principal_quantum_number`）：
   由于多电子氩原子的实心屏蔽效应，将束缚态能量 $E_k$ 按类氢里德伯公式映射为有效主量子数：

$$
n_k^* = Z_c \sqrt{\frac{E_{\mathrm{H}}}{\max(E_{\mathrm{ion}} - E_k,\, 0.05\,\mathrm{eV})}}
$$

   其中氢原子电离能 `HYDROGEN_IONIZATION_EV = 13.59843449` eV；对 Ar I 取核实电荷 $Z_c = 1$ 、电离能 `AR_I_IONIZATION_EV = 15.7596119` eV；对 Ar II 取 $Z_c = 2$ 、电离能 `AR_II_IONIZATION_EV = 27.62967` eV。结合能下限 `0.05 eV` 是防止极高里德伯能级或数据舍入导致分母趋零的显式数值护栏。
2. **类氢平均方半径 $\overline{R_k^2}$**（`mean_square_radius_m2` 与 `parse_outer_orbital_l`，Kunze 2009 Eq. 9.58）：

$$
\overline{R_k^2} = \frac{a_0^2}{2 Z_c^2}\,(n_k^*)^2\,\max\!\left(5(n_k^*)^2 + 1 - 3 l_k(l_k + 1),\, 1\right)
$$

   其中玻尔半径 $a_0$ 取自 `scipy.constants.physical_constants["Bohr radius"]`（`BOHR_RADIUS_M`），外层活性电子轨道角动量量子数 $l_k \in \{0,1,2,3,4,5\}$ 由 `parse_outer_orbital_l` 从 NIST 组态字符串的末端亚壳层（如 `3s2.3p5.(2P*<3/2>).4p` 抽出 `4p` $\to l=1$ ）正则提取，无法解析时回退为 $l=1$ 。
3. **中性氩偶极极化率与 $\Delta C_6$**：
   在 Unsöld 平均能量近似下，相互作用常数差取：

$$
\Delta C_6 = \frac{e^2}{4\pi\varepsilon_0}\,\alpha_{\mathrm{Ar}}\left|\overline{R_u^2} - \overline{R_l^2}\right|
$$

   其中中性氩静态偶极极化率（SI 体积单位）取自 NIST CCCBDB 与 Schwerdtfeger & Nagle (2019)：`AR_STATIC_POLARIZABILITY_M3 = 1.6411e-30` $\mathrm{m}^3$ （即 $1.6411\,\text{\AA}^3$ ）。
   **SI 量纲核验**： $[\frac{e^2}{4\pi\varepsilon_0}] = \mathrm{J\cdot m}$ ， $[\alpha_{\mathrm{Ar}}] = \mathrm{m^3}$ ， $[\overline{R^2}] = \mathrm{m^2}$ ，故 $[\Delta C_6] = \mathrm{J\cdot m^6}$ ，进而 $[\Delta C_6/\hbar] = \mathrm{m^6\,s^{-1}}$ ，于是 $[(\Delta C_6/\hbar)^{2/5} \bar{v}^{3/5} n_{\mathrm{Ar}}] = (\mathrm{m^{12/5} s^{-2/5}})(\mathrm{m^{3/5} s^{-3/5}})(\mathrm{m^{-3}}) = \mathrm{s^{-1}} = [\Delta\omega_{\mathrm{vdW}}]$ ，完全闭合！
4. **平均相对热速度 $\bar{v}$**：
   对 Ar–Ar 同核碰撞，约化质量 $\mu = m_{\mathrm{Ar}}/2$ （`reduced_mass = 0.5 * ARGON_MASS_KG`），麦克斯韦平均相对速度为：

$$
\bar{v} = \sqrt{\frac{8 k_B T_g}{\pi \mu}}
$$

- **适用条件与边界**：假设中性氩原子是主导中性扰动体（纯氩放电或氩主背景气体），满足冲击近似，且忽略了共振展宽（Resonance Broadening，仅当跃迁上下能级之一通过强偶极跃迁直接耦合到基态 $3p^6$ 时才显著，如终态为 $1s_2/1s_4$ 在高气压下的偶极–偶极自展宽）。此外，代码仅计算了对称展宽半宽 $\gamma_{\mathrm{vdW}}$ ，未引入范德瓦尔斯红移（在冲击理论中红移约为 $\Delta\omega_{\mathrm{shift}} \approx -0.36\,\Delta\omega_{\mathrm{vdW}}$ ）。

### 6.2.4 机制四：电子碰撞斯塔克展宽（Electron-Impact Stark Broadening）

当等离子体电离度升高、自由电子密度 $n_e$ 达到 $10^{18}\text{–}10^{22}\,\mathrm{m}^{-3}$ 量级时，高速运动的自由电子掠过发光原子产生的瞬态库仑微场成为决定洛伦兹线宽的主导因素。对于非氢原子（如 Ar I 和 Ar II），由于轨道角动量简并已被核实屏蔽解除，孤立谱线不表现线性斯塔克效应，而是表现**二次斯塔克效应（Quadratic Stark Effect）**：电场 $\mathbf{E}$ 通过微扰混入邻近相反宇称的偶极耦合能级 $u'$ ，产生能级频移 $\Delta E_u \propto \sum_{u'} |\langle u|\mathbf{d}|u'\rangle|^2 E^2 / (E_u - E_{u'})$ 。

在 Griem (1974) 半经典冲击理论与 Konjević et al. (2002) 精密实验汇总中，孤立非氢谱线的电子碰撞斯塔克半高半宽随电子密度呈严格**线性标度**（ $\gamma_{\mathrm{Stark}} \propto n_e$ ），而随电子温度 $T_e$ 仅呈弱幂律依赖（中性原子因碰撞截面随高速电子增强略呈弱正幂，单电离离子因双曲线库仑聚焦效应在低能区截面增大而呈弱负幂）。同时，偶极矩阵元平方近似按 $(n_u^\ast )^4$ 随有效主量子数急剧增长。

ArSpecTwin 的 `src/arspectwin/spectra/broadening.py::stark_lorentz_hwhm_m` 在缺乏全部 628 条宽波段 Ar I + Ar II 谱线的逐线实验斯塔克数据库时，采用如下显式受控的**半经验量级标度律（`semi_empirical_scaling`）**：

$$
\gamma_{\mathrm{Stark}}(\lambda_0, E_u;\, n_e, T_e) = w_0 \cdot \mathrm{clip}\!\left(\left(\frac{n_u^*}{n_{\mathrm{ref}}^*}\right)^4,\, 0.1,\, 100\right) \cdot \left(\frac{n_e}{10^{22}\,\mathrm{m}^{-3}}\right) \cdot \left(\frac{T_e}{1\,\mathrm{eV}}\right)^{\alpha_S}
$$

源码中各物种参考锚点常数见表 6.1：

| 物种 | 参考半宽 $w_0$ （ $\mathrm{m}$ ） | 参考有效主量子数 $n_{\mathrm{ref}}^\ast$ | 温度幂指数 $\alpha_S$ | 参考锚点条件 |
|---|---:|---:|---:|---|
| Ar I | $5.0\times 10^{-11}$ （ $50\,\mathrm{pm}$ ） | $2.30$ | $+0.25$ | $n_e = 10^{22}\,\mathrm{m}^{-3},\; T_e = 1.0\,\mathrm{eV}$ （4p 典型量级） |
| Ar II | $1.5\times 10^{-11}$ （ $15\,\mathrm{pm}$ ） | $2.58$ | $-0.25$ | $n_e = 10^{22}\,\mathrm{m}^{-3},\; T_e = 1.0\,\mathrm{eV}$ （4p 典型量级） |

> **科学边界硬声明（`semi_empirical_scaling` 与 `simulation_assumption_only`）**：
> 为什么 `PhysicalBroadeningBreakdown` 强制携带 `stark_model_tag: str = "semi_empirical_scaling"`，且 `docs/PHYSICS_MODELS.md` 与 `src/arspectwin/simulate/broadband_forward.py` 反复强调**该模型绝不可替代逐线实验斯塔克表（如 Griem 1974 / Konjević et al. 2002 逐线表）用于从实测线宽反演 $n_e$**？原因有四：
> 1. 真实二次斯塔克参数敏感依赖具体能级 $u$ 到最近相反宇称扰动能级 $u'$ 的精确能量间隔 $\Delta E_{u u'}$ ；同为 $4p$ 组态的不同 Ar I 谱线，其真实 $w$ 值可相差 $2\text{–}3$ 倍；
> 2. 截断区间 $\mathrm{clip}(\cdot, 0.1, 100)$ 是防止极高里德伯线发散的工程护栏，并非精确高 $n^\ast$ 量子计算；
> 3. 本标度仅给对称电子碰撞 HWHM，未包含准静态离子微场引起的非对称因子 $A$ （通常使 Ar I 线翼略微不对称）与斯塔克频移 $d$ ；
> 4. 因此本模型仅适用于**正向宽波段合成中的物理量级评估、HiPIMS 展宽机制切换演示与网格分辨率规划**（`simulation_assumption_only`），一旦开展基于斯塔克展宽的实测 $n_e$ 诊断，必须接入经过审查的逐线实验斯塔克表并按第 10 章标定门禁验证。

### 6.2.5 机制五：洛伦兹可加性与 Voigt 卷积线型的 Faddeeva 函数实现

在 `compute_physical_broadening` 中，所有独立的洛伦兹机制（自然展宽、范德瓦尔斯展宽、斯塔克展宽以及用户可选附加洛伦兹展宽 $\gamma_{\mathrm{manual}}$ ）如何合成？

设两个独立洛伦兹分布 $L(\Delta\lambda;\gamma_1)$ 与 $L(\Delta\lambda;\gamma_2)$ 的傅里叶特征函数分别为 $\widehat{L} _ 1(k) = e^{-\gamma_1 |k|}$ 与 $\widehat{L} _ 2(k) = e^{-\gamma_2 |k|}$ 。由卷积定理，二者卷积的傅里叶变换为 $\widehat{L} _ 1(k)\widehat{L} _ 2(k) = e^{-(\gamma_1+\gamma_2)|k|}$ ，逆变换回来仍是洛伦兹分布，且半高半宽**严格线性相加**：

$$
\gamma_{\mathrm{tot}} = \gamma_{\mathrm{nat}} + \gamma_{\mathrm{vdW}} + \gamma_{\mathrm{Stark}} + \gamma_{\mathrm{manual}}
$$

（注意对比：两个独立高斯分布卷积时是**方差相加** $\sigma_{\mathrm{tot}}^2 = \sigma_1^2 + \sigma_2^2$ ，而非标准差线性相加！）

最后，将统计独立的热多普勒高斯线型 $G(\Delta\lambda;\sigma)$ 与总洛伦兹线型 $L(\Delta\lambda;\gamma)$ 卷积，即得到光谱学中最核心的 **Voigt 线型（Voigt Profile）**（Kunze 2009 §9.6）：

$$
V(\Delta\lambda;\,\sigma,\gamma) = (G * L)(\Delta\lambda) = \int_{-\infty}^{+\infty} \frac{1}{\sigma\sqrt{2\pi}}\exp\!\left(-\frac{y^2}{2\sigma^2}\right)\frac{\gamma}{\pi\left[(\Delta\lambda - y)^2 + \gamma^2\right]}\,\mathrm{d}y
$$

#### 从实轴卷积到 Faddeeva 复误差函数的严格推导

直接用数值求积计算上述卷积既慢又在 $\gamma \ll \sigma$ （即磁控溅射典型工况！）时因洛伦兹核极尖而丧失精度。引入无量纲坐标：

$$
u = \frac{\Delta\lambda}{\sigma\sqrt{2}}, \qquad a = \frac{\gamma}{\sigma\sqrt{2}} > 0, \qquad t = \frac{y}{\sigma\sqrt{2}}
$$

其中 $a = \gamma / (\sigma\sqrt{2})$ 称为 **Voigt 阻尼参数（Voigt Parameter）**。代入积分化简为：

$$
V(\Delta\lambda;\,\sigma,\gamma) = \frac{1}{\sigma\sqrt{2\pi}} \cdot \frac{a}{\pi}\int_{-\infty}^{+\infty} \frac{e^{-t^2}}{(u - t)^2 + a^2}\,\mathrm{d}t
$$

观察积分核的复数恒等式：记复变量 $z = u + \mathrm{i}a = \frac{\Delta\lambda + \mathrm{i}\gamma}{\sigma\sqrt{2}}$ （位于上半复平面 $\operatorname{Im}(z) = a > 0$ ），则有：

$$
\frac{\mathrm{i}}{z - t} = \frac{\mathrm{i}}{(u - t) + \mathrm{i}a} = \frac{a + \mathrm{i}(u - t)}{(u - t)^2 + a^2} \implies \operatorname{Re}\!\left(\frac{\mathrm{i}}{z - t}\right) = \frac{a}{(u - t)^2 + a^2}
$$

因此，实积分恰好等于复积分的实部：

$$
\frac{a}{\pi}\int_{-\infty}^{+\infty}\frac{e^{-t^2}}{(u - t)^2 + a^2}\,\mathrm{d}t = \operatorname{Re}\!\left[\frac{\mathrm{i}}{\pi}\int_{-\infty}^{+\infty}\frac{e^{-t^2}}{z - t}\,\mathrm{d}t\right] = \operatorname{Re}[w(z)]
$$

这里 $w(z)$ 正是复分析与计算数学中著名的 **Faddeeva 函数（缩放互补复误差函数，Faddeeva Function）**：

$$
w(z) \equiv e^{-z^2}\mathrm{erfc}(-\mathrm{i}z) = \frac{\mathrm{i}}{\pi}\int_{-\infty}^{+\infty}\frac{e^{-t^2}}{z - t}\,\mathrm{d}t \quad (\operatorname{Im} z > 0)
$$

由此得到极其紧凑且在整个参数平面上高精度可计算的 Voigt 线型闭合式：

$$
V(\Delta\lambda;\,\sigma,\gamma) = \frac{\operatorname{Re}[w(z)]}{\sigma\sqrt{2\pi}}, \qquad z = \frac{\Delta\lambda + \mathrm{i}\gamma}{\sigma\sqrt{2}}
$$

利用 $w(z)$ 的级数与渐近展开，立即可看出 Voigt 线型的双重性格：
- **线芯（ $|\Delta\lambda| \lesssim \sigma$ ）**：当 $a \ll 1$ 时， $w(z) \approx e^{-u^2}$ ，线芯由高斯核心主导，峰高 $V(0) = \frac{e^{a^2}\mathrm{erfc}(a)}{\sigma\sqrt{2\pi}} \approx \frac{1 - 2a/\sqrt{\pi}}{\sigma\sqrt{2\pi}}$ ；
- **远翼（ $|\Delta\lambda| \gg \sigma, \gamma$ ）**：利用大自变量渐近展开 $w(z) \sim \frac{\mathrm{i}}{\sqrt{\pi}z}\left(1 + \frac{1}{2z^2} + \cdots\right)$ ，取实部得 $\operatorname{Re}[w(z)] \sim \frac{a}{\sqrt{\pi}(u^2 + a^2)}$ ，代入回 $V$ 恰好还原为洛伦兹远翼 $V(\Delta\lambda) \sim \frac{\gamma}{\pi \Delta\lambda^2}$ ！由于 $e^{-\Delta\lambda^2/(2\sigma^2)}$ 衰减远快于 $\Delta\lambda^{-2}$ ，**无论 $\gamma$ 多小（只要 $\gamma > 0$ ），在足够远的线翼上洛伦兹展宽永远会接管谱线形状**。

#### 源码解剖：`src/arspectwin/spectra/lines.py::voigt_profile`

让我们直接检查 ArSpecTwin 中 `voigt_profile` 的数值防御设计：

```python
if gaussian_sigma_m < 0.0 or lorentz_hwhm_m < 0.0:
    raise ValueError("line widths must be non-negative")
if gaussian_sigma_m == 0.0 and lorentz_hwhm_m == 0.0:
    raise ValueError("at least one line width must be positive")

offset = wavelength - center_m
if gaussian_sigma_m == 0.0:
    gamma = lorentz_hwhm_m
    result = gamma / (np.pi * (offset * offset + gamma * gamma))
    return np.asarray(result, dtype=np.float64)
if lorentz_hwhm_m == 0.0:
    normalizer = gaussian_sigma_m * np.sqrt(2.0 * np.pi)
    result = np.exp(-0.5 * (offset / gaussian_sigma_m) ** 2) / normalizer
    return np.asarray(result, dtype=np.float64)

z = (offset + 1j * lorentz_hwhm_m) / (gaussian_sigma_m * np.sqrt(2.0))
result = np.real(wofz(z)) / (gaussian_sigma_m * np.sqrt(2.0 * np.pi))
return np.asarray(result, dtype=np.float64)
```

这段不到 25 行的函数体现了三条经典的科学计算工程原则：
1. **调用工业级复误差函数 `scipy.special.wofz`**：底层链接 Steven G. Johnson 的 MIT Faddeeva 算法（分区采用 Poppe–Wijers、连分式与泰勒展开），在全复平面相对精度达 $\sim 10^{-13}\text{–}10^{-15}$ ，无须手工拼凑粗略的伪 Voigt 近似来替代物理本征线型（伪 Voigt 仅用于第 9 章经验仪器线型 ILSF）。
2. **显式退化分支消除除零**：当 `gaussian_sigma_m == 0.0` 时， $z$ 的分母为零，必须切入精确纯洛伦兹分支；当 `lorentz_hwhm_m == 0.0` 时，切入纯高斯分支避免无谓复数运算与微小虚部舍入噪声。
3. **双零狄拉克 $\delta$ 显式拒绝**：当 `gaussian_sigma_m == 0.0 and lorentz_hwhm_m == 0.0` 时，线型退化为广义函数 $\delta(\lambda - \lambda_0)$ ，在任何有限离散波长网格上都不存在可采样的逐点密度值；代码坚决抛出 `ValueError`（同步在 `src/arspectwin/simulate/broadband_forward.py` 的 `BroadbandArIRunRequest._validate_parameters` 前端校验），绝不静默返回零数组或给某一个最近网格点硬塞脉冲。

---

## 6.3 磁控溅射工况量级对比：DCMS vs. HiPIMS 峰值

物理公式的生命力在于代入真实工程参数后能否一眼看穿主导机制。ArSpecTwin 的 `src/arspectwin/simulate/broadband_forward.py::default_discharge_presets` 内置了两组典型磁控溅射参数预设：
- **直流磁控溅射（DCMS，`dcms_typical`）**：低气压 $p \approx 0.55\,\mathrm{Pa}$ 、 $n_{\mathrm{Ar}} = 1.0\times 10^{20}\,\mathrm{m}^{-3}$ 、 $T_g = 400\,\mathrm{K}$ 、 $n_e = 5.0\times 10^{16}\,\mathrm{m}^{-3}$ 、 $T_e = 2.5\,\mathrm{eV}$ ；
- **高功率脉冲磁控溅射峰值（HiPIMS，`hipims_peak`）**：强脉冲引起的气体加热与稀疏化（Gas Rarefaction）使 $T_g = 700\,\mathrm{K}$ 、 $n_{\mathrm{Ar}} = 5.0\times 10^{19}\,\mathrm{m}^{-3}$ ，而靶前高密度等离子体环内电子密度暴涨 300 倍至 $n_e = 1.5\times 10^{19}\,\mathrm{m}^{-3}$ 、 $T_e = 3.5\,\mathrm{eV}$ 。

为了展示不同气压与能级主量子数下的机制切换，表 6.2 汇总了由 `src/arspectwin/spectra/broadening.py` 实算的三条代表谱线（Ar I 811.5311 nm $4p\to 4s$ 、Ar I 415.859 nm $5p\to 4s$ 、Ar II 480.602 nm $4p\to 4s$ ）及一个大气压热等离子体参考点（ $p = 10^5\,\mathrm{Pa}, T_g = 1000\,\mathrm{K}, n_{\mathrm{Ar}} \approx 7.24\times 10^{24}\,\mathrm{m}^{-3}$ ）的逐项展宽分解：

| 谱线与工况 | $n_u^\ast$ | $\sigma_{\mathrm{D}}$ （ $\mathrm{pm}$ ） | $\mathrm{FWHM} _ {\mathrm{D}}$ （ $\mathrm{pm}$ ） | $\gamma_{\mathrm{nat}}$ （ $\mathrm{pm}$ ） | $\gamma_{\mathrm{vdW}}$ （ $\mathrm{pm}$ ） | $\gamma_{\mathrm{Stark}}$ （ $\mathrm{pm}$ ） | Voigt 参数 $a = \gamma_{\mathrm{tot}}/(\sigma_{\mathrm{D}}\sqrt{2})$ | 主导机制 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Ar I 811.531 nm（DCMS） | 2.251 | 0.7811 | 1.839 | $5.77\times 10^{-3}$ | $6.24\times 10^{-5}$ | $2.88\times 10^{-4}$ | $5.54\times 10^{-3}$ | 线芯：纯多普勒；线翼：自然展宽 |
| Ar I 811.531 nm（HiPIMS 峰值） | 2.251 | 1.0332 | 2.433 | $5.77\times 10^{-3}$ | $3.69\times 10^{-5}$ | $9.41\times 10^{-2}$ | $6.84\times 10^{-2}$ | 线芯：多普勒主导；线翼：斯塔克接管 |
| Ar I 750.387 nm（HiPIMS 峰值） | 2.444 | 0.9554 | 2.250 | $6.73\times 10^{-3}$ | $4.00\times 10^{-5}$ | $1.30\times 10^{-1}$ | $1.02\times 10^{-1}$ | 线芯：多普勒主导；斯塔克显著抬翼 |
| Ar I 415.859 nm $5p\to 4s$ （HiPIMS） | 3.324 | 0.5295 | 1.247 | $\sim 10^{-4}$ | $2.48\times 10^{-5}$ | $4.48\times 10^{-1}$ | $5.98\times 10^{-1}$ | 多普勒与斯塔克并驾齐驱（高 $n_u^\ast$ 放大） |
| Ar II 480.602 nm（HiPIMS 峰值） | 2.544 | 0.6119 | 1.441 | $4.78\times 10^{-3}$ | $7.55\times 10^{-6}$ | $1.55\times 10^{-2}$ | $2.35\times 10^{-2}$ | 线芯：多普勒绝对主导（离子束缚更紧） |
| Ar I 811.531 nm（大气压 $10^5\,\mathrm{Pa}, 1000\,\mathrm{K}$ ） | 2.251 | 1.2350 | 2.908 | $5.77\times 10^{-3}$ | $5.95$ | 视 $n_e$ 而定 | $\ge 3.41$ | 压致范德瓦尔斯彻底超越多普勒 |

![图 6.1 DCMS 与 HiPIMS 工况下 Ar I 811.5 nm 谱线的五大物理展宽分解与 Voigt 线型](./figures/png/tb06_broadening_regimes.png)

从表 6.2 与图 6.1 可以提炼出四条对低温等离子体实验与数值模拟至关重要的工程认识：

1. **低气压磁控溅射的“窄核心”特征**：无论 DCMS 还是 HiPIMS，Ar I 主诊断线（4p→4s）的本征半高全宽均在 $1.8\text{–}2.5\,\mathrm{pm}$ （ $0.0018\text{–}0.0025\,\mathrm{nm}$ ）量级。相比之下，工业和实验室常见的便携式光栅阵列光谱仪的仪器线型宽度（ILSF FWHM）通常为 $0.1\text{–}0.5\,\mathrm{nm}$ ，比本征多普勒宽整整宽了 **50–200 倍**！这意味着：
   - 用常规光栅光谱仪无法直接从 4p→4s 线宽读出气体温度 $T_g$ 或 $n_e$ （除非换用高分辨法布里–珀罗干涉仪、阶梯光栅光谱仪或高 $n^\ast$ 氢巴尔末/高里德伯 Ar I 谱线）；
   - **但绝对不能因此忽略本征线宽！** 正如第 7 章所示，逐线自吸收光学厚度 $\tau_0 \propto \varphi_\lambda(\lambda_0) \propto 1/\sigma_{\mathrm{D}}$ 完全取决于**本征线芯宽度**而非仪器宽度。如果错误地用 $0.2\,\mathrm{nm}$ 的仪器宽度去代替 $0.001\,\mathrm{nm}$ 的本征宽度算 $\tau_0$ ，会把自吸收低估 100 倍以上！
2. **HiPIMS 脉冲中斯塔克展宽的两种面貌**：在 HiPIMS 峰值（ $n_e = 1.5\times 10^{19}\,\mathrm{m}^{-3}$ ），对 811.5 nm（ $n_u^\ast = 2.251$ ），斯塔克半宽跃升 326 倍至 $0.094\,\mathrm{pm}$ ，比自然展宽大 16 倍，彻底接管对数坐标下的洛伦兹线翼（图 6.1 清晰显示 HiPIMS 线翼抬升约一个数量级）；而对上能级更高的 $5p\to 4s$ 跃迁（415.859 nm， $n_u^\ast = 3.324$ ），因子 $(n_u^\ast /n_{\mathrm{ref}}^\ast )^4$ 飙升至 $4.36$ ，使斯塔克全宽（ $0.895\,\mathrm{pm}$ ）逼近热多普勒全宽（ $1.247\,\mathrm{pm}$ ），Voigt 参数 $a$ 接近 $0.6$ 。
3. **范德瓦尔斯展宽的气压分水岭**：在 $0.55\,\mathrm{Pa}$ 磁控溅射低压下， $\gamma_{\mathrm{vdW}} \sim 6\times 10^{-5}\,\mathrm{pm}$ ，完全可以忽略；但当气压升高 5 个数量级进入大气压等离子体射流或电弧（ $10^5\,\mathrm{Pa}$ ）时， $\gamma_{\mathrm{vdW}}$ 线性飙升至 $5.95\,\mathrm{pm}$ ，反客为主成为第一大展宽项。ArSpecTwin 用同一套 SI 无量纲化代码同时覆盖了低压磁控与高压对照，避免硬编码经验近似在跨气压时失灵。
4. **对后续多尺度离散网格的倒逼**：要在 200–1100 nm（跨度 $900\,\mathrm{nm}$ ）的宽波段上精确积分 $\sigma_{\mathrm{D}} \sim 0.7\times 10^{-3}\,\mathrm{nm}$ 的本征 Voigt 线芯（每条线芯至少需 8–10 个采样点），均匀网格需要近千万个点，这直接催生了第 8 章的自适应非均匀源网格算法。

---

## 6.4 动手实验

本章配套实验脚本为 [lab06_broadening_regimes.py](./labs/lab06_broadening_regimes.py)，完全不依赖任何未入库私有数据，可直接在项目虚拟环境中运行：

```powershell
.venv/Scripts/python.exe docs/textbook/labs/lab06_broadening_regimes.py
```

**实验内容与检验目标**：
1. **同上能级分支比核验**：调用 `src/arspectwin/spectra/lines.py::line_radiance` 与 `src/arspectwin/spectra/atomic.py::atomic_m1_line_radiance`，验证同一上能级 $2p_2$ 下 826.4522 nm 与 696.5431 nm 的能量分支比 $R_E$ 与光子分支比 $R_{\mathrm{ph}}$ 对 `excitation_temperature_eV` 和 `total_upper_column_density_m2` 严格不变。
2. **五大物理展宽分解与工况切换**：调用 `src/arspectwin/spectra/broadening.py::compute_physical_broadening` 对比 DCMS、HiPIMS 峰值与大气压参考态下的 $\sigma_{\mathrm{D}}, \gamma_{\mathrm{nat}}, \gamma_{\mathrm{vdW}}, \gamma_{\mathrm{Stark}}$ 及 `stark_model_tag == "semi_empirical_scaling"`。
3. **Voigt 线型守恒与边界防御**：在宽窗口上用 `np.trapezoid` 检验 `voigt_profile` 的单位面积归一化误差，对比不同截断窗口（ $\pm 5\sigma, \pm 20\sigma, \pm 500\gamma$ ）下洛伦兹拖尾的能量截断损失，并实测验证 `sigma=0`、`gamma=0` 退化分支与双零 `ValueError` 拒绝行为。

---

## 6.5 习题与思考题

1. **（推导题：爱因斯坦系数单位约定转换）** 若某教材以辐射能量密度 $u_\nu = \frac{4\pi}{c}J_\nu$ 定义受激系数 $B_{lu}^{(u)}, B_{ul}^{(u)}$ ，请写出它们与本章 $I_\nu$ 约定下 $B_{lu}, B_{ul}$ 的换算因子，验证其 SI 单位，并证明两种约定下导出的热力学平衡普朗克公式完全一致。
2. **（计算题：分支比标定与介质误差）** 已知 Ar I $2p_2$ 能级还有第三条可见光支路 727.2936 nm（ $A = 1.83\times 10^6\,\mathrm{s}^{-1}$ ）。试计算 826.4522 nm 与 727.2936 nm 的光子分支比与能量分支比；若实验使用标定为“每光子计数”的探测器却误用了能量分支比，相对标定误差是多少？再用 `src/arspectwin/spectra/photon_energy.py` 估算空气波长替代真空波长给该分支比带来的二阶色散误差量级。
3. **（复分析推导题：Voigt 峰高与洛伦兹尾）** 从 $V(\Delta\lambda;\sigma,\gamma) = \operatorname{Re}[w(z)] / (\sigma\sqrt{2\pi})$ 出发，利用 $w(\mathrm{i}a) = e^{a^2}\mathrm{erfc}(a)$ （ $a \ge 0$ ）：
   - (a) 证明线中心峰高 $V(0;\sigma,\gamma)$ 严格随 $\gamma$ 单调递减；
   - (b) 推导在纯洛伦兹极限 $a \to \infty$ 时，利用 $\mathrm{erfc}(a) \sim \frac{e^{-a^2}}{\sqrt{\pi}a}$ 还原出 $V(0) \to \frac{1}{\pi\gamma}$ ；
   - (c) 计算当截断窗口取 $[-W, +W]$ 时，纯洛伦兹线型丢掉的翼部面积分数 $\delta(W) = 1 - \frac{2}{\pi}\arctan(W/\gamma)$ 。若要求截断损失小于 $10^{-3}$ ，窗口半宽 $W$ 至少应为多少倍 $\gamma$ ？
4. **（物理标度题：范德瓦尔斯展宽的温度依赖）** 固定气体**压强** $p = n_{\mathrm{Ar}} k_B T_g$ 不变（而非固定密度 $n_{\mathrm{Ar}}$ ），推导 Lindholm–Foley 范德瓦尔斯半宽 $\gamma_{\mathrm{vdW}}$ 随气体温度 $T_g$ 的幂律关系 $\gamma_{\mathrm{vdW}} \propto T_g^{\beta}$ ，求出指数 $\beta$ 并解释为何恒压升温反而使范德瓦尔斯展宽变窄。
5. **（工程批判题：半经验斯塔克标度的边界）** 在 `src/arspectwin/spectra/broadening.py::stark_lorentz_hwhm_m` 中，为何对 `Ar I` 取 $\alpha_S = +0.25$ 而对 `Ar II` 取 $\alpha_S = -0.25$ ？结合中性原子直线碰撞轨道与单电离离子吸引双曲线库仑轨道的物理图像解释符号差异，并说明若某用户试图直接调用 `stark_lorentz_hwhm_m` 反演实测 HiPIMS 谱线线宽来发表 $n_e$ 论文，你会如何按 `AGENTS.md` §3 给出否决意见。
6. **（编程作业：解析验证高斯与洛伦兹卷积特征）** 编写一小段调用 `src/arspectwin/spectra/lines.py::voigt_profile` 的验证脚本，在离散网格上用数值卷积（FFT 或直接积分）把纯高斯 $\sigma_1$ 与纯洛伦兹 $\gamma_1$ 卷积，与 `voigt_profile(..., sigma_1, gamma_1)` 比较最大相对误差；再验证两个 Voigt 线型 $(\sigma_1,\gamma_1)$ 与 $(\sigma_2,\gamma_2)$ 卷积的结果等于单个 Voigt 线型 $(\sqrt{\sigma_1^2+\sigma_2^2},\, \gamma_1+\gamma_2)$ 。

---

## 6.6 参考文献

1. Kunze, H.-J. (2009). *Introduction to Plasma Spectroscopy*. Springer Series on Atomic, Optical, and Plasma Physics, Vol. 56. Berlin: Springer.（第 3 章爱因斯坦系数与辐射发射；第 9 章热多普勒、自然、范德瓦尔斯、斯塔克与 Voigt 线型）
2. Rybicki, G. B., & Lightman, A. P. (1979). *Radiative Processes in Astrophysics*. New York: Wiley-Interscience.（第 1 章辐射基本量与爱因斯坦关系；第 10 章谱线展宽）
3. Konjević, N. (1999). Plasma broadening and shifting of non-hydrogenic spectral lines: Present status and applications. *Physics Reports*, 316(6), 339–401.（范德瓦尔斯 Lindholm–Foley 理论与非氢谱线展宽综述）
4. Konjević, N., Lesage, A., Fuhr, J. R., & Wiese, W. L. (2002). Experimental Stark widths and shifts for spectral lines of neutral and ionized atoms (A critical review of selected data for the period 1989 through 2000). *Journal of Physical and Chemical Reference Data*, 31(3), 819–927.（Ar I / Ar II 斯塔克宽度参考量级与温度依赖）
5. Griem, H. R. (1974). *Spectral Line Broadening by Plasmas*. New York: Academic Press.（电子碰撞斯塔克展宽半经典理论）
6. Schwerdtfeger, P., & Nagle, J. K. (2019). 2018 Table of static dipole polarizabilities of the neutral elements in the periodic table. *Molecular Physics*, 117(9–12), 1200–1225; 及 NIST Computational Chemistry Comparison and Benchmark Database (CCCBDB).（中性氩静态偶极极化率 $\alpha_{\mathrm{Ar}} = 1.6411\times 10^{-30}\,\mathrm{m}^3$ ）
7. Kramida, A., Ralchenko, Yu., Reader, J., & NIST ASD Team (2024). *NIST Atomic Spectra Database* (ver. 5.12). National Institute of Standards and Technology, Gaithersburg, MD.（Ar I / Ar II 跃迁波长、能级与 $A_{ki}$ 原始数据）
8. Thorne, A. P. (1988). *Spectrophysics* (2nd ed.). London: Chapman and Hall.（谱线轮廓、分支比与仪器分辨基础）

---

> [← 上一章：第 5 章 奇异速率矩阵求解与机制归账](./ch05_rate_matrix_and_flux_budget.md) · [返回总目录](./README.md) · [下一章：第 7 章 自吸收、均匀平板辐射传输与连续谱 →](./ch07_self_absorption_and_continuum.md)
