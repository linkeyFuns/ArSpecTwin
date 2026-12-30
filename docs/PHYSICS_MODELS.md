# 物理量、方程与模型边界

[审查](PHYSICS_AUDIT.md) · [English](PHYSICS_MODELS.en.md)

| 环节 | 方程与单位 | 适用范围 |
|---|---|---|
| 能级与光子能量 | ΔE = hν = hc/λᵥₐ꜀，ν 用 Hz，λ 用 m，代码中能级 eV 差乘元电荷得到 J。 | 空气波长可用于线中心。能量采用能级差或有来源的真空频率。两者在数据库舍入精度内应相容。 |
| 粒子布居 | 柱密度 Nᵤ = ∫nᵤ ds，单位 m⁻²。均匀时 Nᵤ = nᵤL。M1 权重为 gᵤ exp[−Eᵤ/(kᴮTₑₓc)]。 | M1 仅对给定上能级集合归一化；M2 的 Tₑ 与气体温度 Tᵍ 是不同输入，不能由 M1 激发尺度直接替代。Boltzmann 权重不构成 LTE 或 Saha 平衡的证明。 |
| CR 与 EEDF | dn/dt = Mn，闭合稳态满足 Mn=0 且 ∑nᵢ 固定。速率 k = ∫σ(E)v(E)fₑ(E)dE，fₑ 对使用的能量坐标归一化。σ 为 m²，v 为 m/s，k 为 m³/s。 | 电子过程的一阶速率 nₑk。Maxwell 是具体参考输入。外给 EEDF 需与截面阈值、积分区间和归一化单位相容。 |
| 薄线辐亮度 | Iᵤₗ = NᵤAᵤₗ ΔE/(4π)，W m⁻² sr⁻¹。除以 ΔE 得到光子辐亮度。 | 各向同性、自发辐射、薄光学深度。相同上态的能量分支比为 A₁ν₁/(A₂ν₂)，光子分支比为 A₁/A₂。两者均为积分量。 |
| 线型与积分 | Iλ = ∑ Iᵤₗ φλ，φλ 面积为 1，单位 m⁻¹。Gaussian FWHM = 2√(2 ln 2) σ，Lorentz FWHM = 2γ。 | σ 是标准差，γ 是 HWHM；Voigt 是两者的卷积。峰高随宽度变化，有限窗口的面积可能丢失。本征线型在仪器响应之前。 |
| 通用仪器 | 相对响应乘源谱后做仪器线型作用，像素对谱密度积分，再乘曝光与有效转换系数，叠加暗计数。 | 当前是通用阵列假设。源谱密度、像素积分、期望计数、噪声实现及 ADC 数值分别保存。未来绝对光子计数需要收光通量及逐波长效率。 |

2026-12-03 L1 闭合：本机按 NGFSRDW v0.2.0 清单重新导出并校验 4 组逐级截面和 3 组 4s
混合截面，结合 Puech 基态参考速率，在 Te=2/4 eV、两种 onset policy 下重建
14 ground + 34 stepwise + 6 mixing 配对，并装配 139 过程节点。真实数据测试检查来源哈希、
严格覆盖、详细平衡和矩阵列守恒；原始 LXCat 数据仍禁止再分发/商用且未入库，哈希一致不代表
科学审批或实验验证。历史温度报告逐位复现仍未执行。

真空波长坐标满足 λ=c/ν，ω=2πν，波数 σ̃=1/λ，单位 m⁻¹。谱密度按绝对导数变换。Iν=Iλ λ²/c，Iω=Iν/(2π)，Iσ̃=Iλ λ²；若报告每 cm⁻¹，密度再乘 100。积分需同时变换坐标顺序和边界。分箱积分代表同一物理量，不能再乘一次密度 Jacobian。空气/真空转换涉及折射率及其色散，不能直接套用真空波长的密度导数。这些是后续统一转换的物理契约；真空坐标与谱密度因子的可执行契约与守恒测试见 [coordinates.py](../src/arspectwin/spectra/coordinates.py) 与 [test_spectral_coordinates.py](../tests/test_spectral_coordinates.py)，能量辐亮度与光子辐亮度换算也在同一实现中。默认正演路径尚未切换。 [NIST 光谱坐标](https://www.nist.gov/pml/atomic-spectroscopy-compendium-basic-ideas-notation-data-and-formulas/atomic-spectroscopy-0) · [NIST 谱线与分支](https://www.nist.gov/pml/atomic-spectroscopy-compendium-basic-ideas-notation-data-and-formulas/atomic-spectroscopy)

2026-12-09 L2 介质契约：`atomic_m1_spectrum` 与 `atomic_cr_spectrum` 均要求必填 `wavelength_medium`；显式传入 `air` 或 `vacuum` 时，谱线中心按 Peck–Reeder 标准空气色散转换到目标网格，线宽参数按目标网格坐标解释；转换仅在 185–1700 nm 范围内进行，不外推。调用者现在必须声明目标网格，省略参数不再用于冻结产物复现。新的真空坐标代码应显式传入 `wavelength_medium="vacuum"`，不得把 AIR 中心谱密度直接交给真空密度 Jacobian。光子能量约定与网格介质仍是两个独立选择。

## 宽波段布居范围与收支（V04-W1）

气体体密度模式对 Ar I 和 Ar II 分别采用截断 Boltzmann 配分函数和独立激发温度。
离子线谱体密度取中性体密度与输入相对比值的乘积。仅给定上态柱密度的模式使用该比值缩放
离子上态柱密度。连续谱在启用 Ar II 的气体体密度模式取同一个离子体密度，其余模式取输入
电子体密度作为有效单电荷离子密度。4s 覆盖将目标 4s 总量按统计权重回填吸收侧，不归一化其余
能级。发射与吸收只在匹配的上态及相同 Boltzmann 参数上有一致性依据，不能把部分布居加总视为
全物种收支。

在 V0.3 历史重放的 Ar I/II 合成输入下，线谱和连续谱使用的离子体密度均为
5.0e18 m⁻³，电子体密度为 1.5e19 m⁻³。若假设电子与单电荷 Ar II 是全部带电物种，
离子减电子的数密度差为 −1.0e19 m⁻³。这个差值表明独立输入没有施加准中性条件。
同一输入比较普通与 4s 覆盖吸收，Ar I 截断配分函数为 1.0108001603。表列 4s 体密度总量由
1.06329479e17 m⁻³ 变为 1.5e17 m⁻³，最大光学厚度由 1.53717 变为 2.24360。匹配上态的
发射与吸收柱密度最大相对差分别为 Ar I 的 1.77e−15、Ar II 的 8.37e−16。
结果只覆盖该合成工况。

若未来启用自洽模式，应以独立版本声明完整的粒子与带电物种清单、边界及来源，再以总氩密度和
净电荷残差对照现有模式。用于该对照的 Ar II 外部布居或已审查速率属于 V04-W2。物理模式切换
需负责人审批，现有宽波段结果仍按当前假设解释。

## 均匀介质传输

沿一条视线、在每个固定光谱坐标上，dI/ds = j − κI。λ 坐标下 jλ 的单位为 W m⁻³ sr⁻¹ m⁻¹，κλ 为 m⁻¹。令 Iₜₕᵢₙ = jL、τ=κL，解析解为 Iₒᵤₜ = Iᵢₙ exp(−τ) + Iₜₕᵢₙ [−expm1(−τ)/τ]，方括号在 τ=0 时取 1。输出可直接接现有仪器模拟输入。当前算子适用于发射及非负吸收、沿路径均匀、无散射和频率重分布。τ 需要由外部物理或受控假设给出；程序还没有从 Ar 布居和吸收线参数统一生成 τ。CR 外给逃逸因子表示过程速率修正，不能代作这里的 τ。 [实现](../src/arspectwin/spectra/transfer.py) · [传输解析解](https://crossfield.ku.edu/8901_2019A/readings/RybickiLightman_chap1.pdf#page=7)

2026-12-03 L3 契约：`propagate_uniform_slab_on_grid` 要求显式波长网格、`air`/`vacuum`
介质和 `optical_depth`。`optical_depth=None` 明确拒绝，不表示零吸收；网格必须为有限、正、
严格递增的一维数组，τ 必须可广播到该网格。返回值保留网格、介质、τ 和出射谱密度。
该入口仍是未接入生产正演的原语；不得把逃逸因子或默认零值冒充 τ。介质当前只作为坐标
元数据保留，不执行空气/真空转换；调用者必须保证源谱与仪器使用同一介质。

单色仪–PMT–SR430 扫描较适合把每个中心波长视为独立放电组，按透过率、收光效率、量子效率和时间核计算每次触发后的时间分箱期望值，再按实际接受触发累积。计数率非线性、脉冲重叠、忙时与计数上限需要设备数据。逐波长重复扫描的矩阵应保留每一行的触发次数、时间零点和不确定性。 [SR430 原厂手册](https://www.thinksrs.com/downloads/pdfs/manuals/SR430m.pdf)

## 层次 1：Ar I 宽波段多谱线全谱模型（2026-12-06）

面向 200–1100 nm 宽波段 Ar I 模拟（实现位于 `backend/broadband_ar_i.py`，委托核心 `snapshot_from_nist_asd_tsv`、`atomic_m1_spectrum` 与 `simulate_general_spectrometer`），在既有 M1 玻尔兹曼薄谱公式之上显式声明两项参数映射，不改写任何既有核函数：

- **热多普勒展宽（Thermal Doppler broadening）**：对中心波长 $\lambda_0$ （m）与气体温度 $T_g$ （K），Gaussian 标准差为

$$
\sigma_\mathrm{D}(\lambda_0) = \lambda_0 \sqrt{\frac{k_B T_g}{m_\mathrm{Ar} c^2}}
$$

  其中 $k_B$ 、 $c$ 与原子质量单位取自 `scipy.constants`，自然氩原子量 $m_\mathrm{Ar} = 39.948\,\mathrm{u}$ （IUPAC 标准值），对应 $\mathrm{FWHM} _ \mathrm{D} = 2\sqrt{2\ln 2}\,\sigma_\mathrm{D}$ 。来源：Kunze (2009) *Introduction to Plasma Spectroscopy* / NIST 标准公式。适用条件：麦克斯韦速度分布的中性 Ar I 原子；不包含压力/范德瓦尔斯/斯塔克展宽的自动推导（附加 Lorentz HWHM $\gamma_L$ 须由用户显式输入）。
- **基态参考的截断玻尔兹曼配分函数（`boltzmann_neutral_gas` 模式）**：给定中性 Ar 体密度 $n_\mathrm{Ar}$ （ $\mathrm{m}^{-3}$ ）、光程 $L$ （m）与有效激发温度 $T_\mathrm{exc}$ （eV），以 Ar I 基态 $3p^6\,^1S_0$ （ $g_0=1, E_0=0\,\mathrm{eV}$ ）及选定波段内 NIST Ar I 能级构成截断配分函数 $Z_\mathrm{trunc}(T_\mathrm{exc}) = g_0 + \sum_i g_i \exp(-E_i/T_\mathrm{exc})$ ，推导上能级总柱密度 $N_\mathrm{upper,tot} = n_\mathrm{Ar} L \sum_{u} g_u \exp(-E_u/T_\mathrm{exc}) / Z_\mathrm{trunc}(T_\mathrm{exc})$ 后直接交给 `atomic_m1_spectrum`。适用条件与边界：仅为有效玻尔兹曼模拟参数化（`simulation_assumption_only`），不构成局域热平衡（LTE）、Saha 电离平衡或完整碰撞–辐射（CR）求解证明；当前仅含中性 Ar I 线谱，不含 Ar II 离子线、连续谱或自吸收光学厚度 $\tau$ 。

## 层次 2：磁控溅射放电（DCMS / HiPIMS）宽波段物理展宽、自吸收、Ar II 与连续谱（2026-12-07）

面向磁控溅射放电（DCMS 与 HiPIMS 峰值脉冲工况）在层次 1 之上新增三组增量纯数值模块（不改写既有 M1/M2 薄极限默认、`spectra/transfer.py` 或 `spectra/tau.py` 的标定门禁），全部结果标记为 `simulation_assumption_only`：

- **A1 物理线型展宽**（[broadening.py](../src/arspectwin/spectra/broadening.py)）：
  - **热多普勒展宽**： $\sigma_\mathrm{D}(\lambda_0, T_g) = \lambda_0 \sqrt{k_B T_g / (m_\mathrm{Ar} c^2)}$ （m；Kunze 2009 §9.2， $m_\mathrm{Ar}=39.948\,\mathrm{u}$ ）。
  - **自然（辐射）展宽**： $\gamma_\mathrm{nat} = \lambda_0^2 A_{ul} / (4\pi c)$ （m，单跃迁自发辐射 HWHM 下界；Kunze 2009 §9.1）。
  - **压致范德瓦尔斯展宽（Ar–Ar 中性冲击近似）**：按 Lindholm–Foley 理论（Kunze 2009 Eq. 9.57 / Konjević 1999 *Phys. Rep.* 316, 339），以有效主量子数 $n^\ast _ k = Z_c\sqrt{E_\mathrm{H}/(E_\mathrm{ion}-E_k)}$ 、氢类平均方半径 $\overline{R_k^2}$ 及中性氩静态偶极极化率 $\alpha_\mathrm{Ar}=1.6411\times 10^{-30}\,\mathrm{m}^3$ （NIST CCCBDB）构造 $\Delta C_6 = \frac{e^2}{4\pi\varepsilon_0}\alpha_\mathrm{Ar}|\overline{R_u^2}-\overline{R_l^2}|$ ，得到 Lorentz HWHM $\gamma_\mathrm{vdW} = \frac{\lambda_0^2}{4\pi c}\cdot 8.18(\Delta C_6/\hbar)^{2/5}\bar{v}^{3/5} n_\mathrm{Ar}$ （m），其中 $\bar{v}=\sqrt{8 k_B T_g / (\pi \mu)}, \mu=m_\mathrm{Ar}/2$ 。适用条件：中性 Ar 为主扰动体的冲击近似。
  - **电子碰撞斯塔克展宽（半经验量级标度）**： $\gamma_\mathrm{Stark} = w_0 \cdot \mathrm{clip}((n^\ast _ u/n^\ast _ \mathrm{ref})^4, 0.1, 100)\cdot (n_e / 10^{22}\,\mathrm{m}^{-3})\cdot (T_e / 1\,\mathrm{eV})^{\alpha_S}$ （m；遵循 Griem 1974 / Konjević et al. 2002 线性 $n_e$ 标度与弱 $T_e$ 幂律，Ar I $\alpha_S=0.25$ 、Ar II $\alpha_S=-0.25$ ）。显式标注为 `semi_empirical_scaling`，不替代逐线实验斯塔克表。总 Lorentz HWHM 为 $\gamma_\mathrm{tot}=\gamma_\mathrm{nat}+\gamma_\mathrm{vdW}+\gamma_\mathrm{Stark}+\gamma_\mathrm{manual}$ 。
  - **波长介质契约（C1-9）**： `compute_physical_broadening` 要求显式传入 `wavelength_medium` 且与所选 `Transition` 介质一致，并在 `PhysicalBroadeningBreakdown` 记录该介质；当前保持表列波长直接代入上述公式的近似边界（不作 Peck–Reeder 导数跨介质线宽变换，200–1100 nm 空气/真空线宽导数差异约 0.05%–0.08%）。
- **A2 均匀平板自吸收与光学厚度 $\tau(\lambda)$**（[self_absorption.py](../src/arspectwin/spectra/self_absorption.py)）：
  - 逐线波长吸收系数 $\kappa_{ul}(\lambda) = \frac{\lambda_0^4}{8\pi c}\frac{g_u}{g_l} A_{ul} n_l\left(1 - \frac{g_l n_u}{g_u n_l}\right)\phi_\lambda(\lambda)$ （ $\mathrm{m}^{-1}$ ；Kunze 2009 §3.3 / Thorne 1988）， $\tau(\lambda) = L\sum_{ul}\max(\kappa_{ul}(\lambda), 0)$ 直接委托既有 `propagate_uniform_slab_on_grid` 计算出射谱。
  - 支持 `boltzmann_lower_levels` 与磁控溅射专用的 `explicit_4s_metastable_override`（按统计权重 $g_l$ 将显式输入的 4s 亚稳态总密度 $n_{4s}$ 覆盖到 Ar I 4s 下能级）。不含散射、空间非均匀或激光增益（反转跃迁按 0 截断并计数）。
- **A3 NIST Ar II 离子线与电子–离子连续谱**（[nist.py](../src/arspectwin/atomic/nist.py)、[continuum.py](../src/arspectwin/spectra/continuum.py)）：
  - Ar II 数据来自 NIST ASD v5.12 原始导出（清单 [ar_ii_broadband_200_1100_v0.1.0.yaml](../data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml)，200–1100 nm 共 296 条完整跃迁线，含 434.8/454.5/476.5/480.6/488.0 nm 强线）；以 Ar II 基态双重态 $3p^5\,^2P^\circ_{3/2}\,(g=4, E=0)$ 与 $3p^5\,^2P^\circ_{1/2}\,(g=2, E=0.177493\,\mathrm{eV})$ 及选定能级构造截断配分函数，离子占比 $f_{\mathrm{Ar}^+}$ 与 $T_\mathrm{exc,II}$ 为独立受控输入（不宣称 Saha 平衡）。
  - 自由–自由轫致辐射与 Biberman 自由–束缚复合连续谱（单位 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ；Rybicki & Lightman 1979 Eq. 5.14b / Kunze 2009 §6.2；全部常数由 `scipy.constants` 推导， $\bar{g} _ \mathrm{ff}$ 与 $\xi_\mathrm{fb}$ 为可配置有效常量近似，不含精细子壳层光致电离阶跃）：

  $$
  I_\lambda^\mathrm{cont}(\lambda) = L \cdot \frac{8 e^6}{3 m_e c^2 (4\pi\varepsilon_0)^3}\sqrt{\frac{2\pi}{3 k_B m_e T_e}} \frac{Z_\mathrm{eff}^2 n_e n_i}{\lambda^2}\left[\bar{g}_\mathrm{ff} e^{-x} + \xi_\mathrm{fb}(1 - e^{-x})\right],\quad x = \frac{hc}{\lambda k_B T_e}
  $$

    坐标约定：公式中的 $\lambda$ 按真空波长求值。若输入和输出轴声明为 `AIR`，实现先将空气波长转为真空波长计算原公式，再乘 $\lvert d\lambda _ {\mathrm{vac}}/d\lambda _ {\mathrm{air}}\rvert$ ，将谱密度表达为每单位空气波长；积分仍在声明的输出轴上进行。真空输入保持原公式逐点数值。空气转换仅适用于 Peck & Reeder 色散模型规定的 185–1700 nm 真空范围，超出范围会拒绝，不作外推。

## 受控总氩/电荷账本约束（V0.10-B 层次 C，2026-12-19）

面向均匀、仅含 Ar、Ar⁺ 与电子的显式组成，在既有 `boltzmann_neutral_gas` 独立布居参数化上增加**可选代数账本一致性约束**（实现位于 `src/arspectwin/simulate/composition_closure.py`，配置字段 `charge_balance_mode`、`total_argon_density_m3`）。给定中性氩密度 $n _ {\mathrm{Ar}}$ 与密度比 $r = n _ {\mathrm{Ar}^+}/n _ {\mathrm{Ar}}$ （或单电离分数 $x = n _ {\mathrm{Ar}^+}/(n _ {\mathrm{Ar}}+n _ {\mathrm{Ar}^+})$ ， $r=x/(1-x)$ ）： $n _ {\mathrm{Ar}^+} = r n _ {\mathrm{Ar}}$ ， $n _ {\mathrm{total}} = n _ {\mathrm{Ar}} + n _ {\mathrm{Ar}^+}$ ，电荷账本要求 $n _ {\mathrm{e,required}} = n _ {\mathrm{Ar}^+}$ ；声明总氩密度时校验 $n _ {\mathrm{total}}$ ，并报告核素残差 $n _ {\mathrm{total}} - n _ {\mathrm{total,declared}}$ 与电荷残差 $n _ {\mathrm{Ar}^+} - n _ {\mathrm{e,input}}$ （相对容差 $10^{-9}$ ）。默认 `independent` 模式保持独立电荷行为并如实报告电荷残差（若声明总氩密度，则两种模式均校验并在不一致时拒绝）；`require_quasineutral_argon_only` 强制显式 Ar I+Ar II 组成、显式电子密度与上述一致性（含总氩），违反时在预检与执行明确拒绝。

**边界**：该账本是代数记账约束，**不是**电离动力学方程，不求解 $\mathrm{d}n _ {\mathrm{Ar}^+}/\mathrm{d}t$ ，不推断电离/复合速率；独立布居参数化不因此自动成为自洽模型；不假设 LTE 或 Saha 平衡；电荷收支闭合不等于能量收支闭合；不得将 Ar II 相对谱线强度直接解释为电离率。仅覆盖 Ar I/Ar II/电子（不含 Ar²⁺、壁损失与输运）。层 D（含电离/复合的耦合 CR）保持 `BLOCKED`。

## R4.2 连续电子温度候选、总辐射寿命展宽与气压状态契约（2026-12-29）

本节增量能力均为显式可选，不改变既有默认 `frozen_default` 冻结节点、`thin_gaussian_v1` 固定高斯或 4 套冻结模型资产。详见 [R4.2 报告](R4_2_PHYSICS_AND_DOMAIN_REPORT.zh.md)。

- **成对详细平衡连续温度插值**（[continuous_temperature.py](../src/arspectwin/kinetics/continuous_temperature.py)）：
  - **激发 / 退激发**：从数据集自身节点退激发速率反演无量纲有效碰撞强度 $\Upsilon _ {ul}(T_k) = k _ {u\to l}(T_k)\,g_u\sqrt{T_k / c_{\mathrm{K\to eV}}} / (8.629\times 10^{-12})$ ，在 $\ln T_e$ 或 $T_e$ 上插值后成对重构 $k _ {u\to l}(T_e)$ 与 $k _ {l\to u}(T_e) = (g_u/g_l)\,k _ {u\to l}(T_e)\exp(-\Delta E / T_e)$ 。
  - **零能隙碰撞混合**（`collisional_mixing`）：要求不同能级且 $\lvert\Delta E\rvert \le 10^{-12}\,\mathrm{eV}$ ，满足 $k _ {j\to i} / k _ {i\to j} = g_i / g_j$ 。
  - **电离 / 三体复合**：从配对节点反推渠道有效电离能 $\chi _ {\mathrm{eff}}$ ，对阈值因子化速率 $R(T) = k _ {\mathrm{ion}}(T)\exp(\chi _ {\mathrm{eff}} / T)$ 做 $\ln R\text{–}\ln T$ 插值，再经 Saha–Boltzmann 关系生成三体复合系数 $\beta _ {\mathrm{TBR}}(T_e)$ 。
  - **边界**：仅在全过程温度域交集内插值，不外推；节点精确匹配原表速率。离网格结果不继承冻结节点截断收敛结论。
- **总辐射寿命自然展宽**（[cr_broadening.py](../src/arspectwin/simulate/cr_broadening.py)）：在 `physical_voigt_v1` 模式下，单跃迁自然 Lorentz HWHM 取全模型上下能级总辐射衰减率之和：

$$
\gamma _ {\mathrm{nat},ul} = \frac{\lambda _ 0^2}{4\pi c}\left(\sum _ k A _ {uk} + \sum _ j A _ {lj}\right)
$$

  并标注 `total_radiative_lifetime_hwhm`（严格不小于单跃迁下界 $\lambda _ 0^2 A _ {ul} / (4\pi c)$ ）。斯塔克展宽仍为半经验标度（`semi_empirical_scaling`），默认关闭。
- **气压与气体温度状态方程**（[cr_research.py](../src/arspectwin/simulate/cr_research.py)）：`heavy_ideal_gas` 采用 $p = n _ {\mathrm{Ar,tot}} k_B T_g$ ；`two_temperature_ideal_gas` 采用 $p = n _ {\mathrm{Ar,tot}} k_B T_g + n_e k_B T_e$ （准中性模式下耦合 `brentq` 求解）。该换算仅用于初始化总氩密度，不包含压力相关碰撞动力学。
