> [← 上一章：第 7 章 自吸收、均匀平板辐射传输与连续谱](./ch07_self_absorption_and_continuum.md) · [返回总目录](./README.md) · [下一章：第 9 章 阵列光谱仪的光学与光电探测数字孪生 →](./ch09_spectrometer_digital_twin.md)

# 第 8 章 宽波段多尺度合成中的科学计算工程

> **本章学科坐标**：科学计算（核心） · 原子与发射光谱学（核心） · 软件工程（核心） · 仪器科学（支撑）

### 学习目标

学完本章后，读者应当能够：

1. 量化低温氩等离子体宽波段发射光谱合成中存在的 $10^6$ 量级多尺度冲突（900 nm 宽波段跨度 vs. 亚皮米至皮米级热多普勒线芯），并严格论证均匀波长网格为何在精度、内存与计算耗时上陷入不可调和的困境；
2. 完整解剖 ArSpecTwin 自适应非均匀源网格构造算法（`src/arspectwin/simulate/broadband_forward.py::build_broadband_source_grid`），掌握背景分辨率基底、高斯线芯加密、洛伦兹远翼分层加密与近重合节点去重的数学依据；
3. 证明在非均匀网格上对像素内采样点直接求算术平均会系统性破坏能量守恒，并推导基于二分查找与局部线性边界插值的高效像素分箱积分算法（`src/arspectwin/spectra/lines.py::integrate_pixels`），将其时间复杂度由 $O(N_{\mathrm{grid}} N_{\mathrm{pix}})$ 降至 $O(N_{\mathrm{grid}} + N_{\mathrm{pix}}\log N_{\mathrm{grid}})$ ；
4. 理解显式光谱网格契约（`src/arspectwin/spectra/contract_v2.py::SpectralGridDeclaration`）的设计哲学，从数值求积截断误差出发解释“为何非线性坐标变换下的守恒硬门禁必须检查解析往返数组误差而非离散梯形积分差”，并掌握绑定源码与配置 SHA-256 的合成金样本防篡改机制；
5. 掌握 IEEE-754 双精度浮点数中次正规数（subnormal numbers）的渐进下溢机制，建立严谨的科学计算容差哲学——明确区分次正规尾部的物理合理豁免与掩盖算法缺陷的非法容差放宽。

---

## 8.1 光谱合成的多尺度数值瓶颈

在前两章中，我们分别建立了单条谱线的五大物理展宽模型（热多普勒、自然展宽、范德瓦尔斯压致展宽、电子碰撞斯塔克展宽以及 Voigt 卷积线型）以及均匀平板辐射传输与电子–离子连续谱方程。从解析物理的视角看，将第 6、7 章的公式推广到覆盖 $200\text{–}1100\,\mathrm{nm}$ 的硅基宽波段阵列光谱仪似乎只是一个简单的“循环求和”问题——把 NIST ASD 中的 332 条 Ar I 中性线与 296 条 Ar II 离子线（共 $M = 628$ 条谱线）逐一计算后叠加即可。

然而，一旦把这套解析公式落到离散计算机浮点网格上，科研软件立刻就会撞上一堵经典的**多尺度数值计算墙（Multiscale Numerical Wall）**。这道墙不是硬件不够快，而是源于等离子体微观发射线宽与宽波段宏观探测窗口之间横跨六个数量级的固有尺度分离（scale separation）。

### 8.1.1 尺度鸿沟的定量核算

考虑低温氩等离子体（例如直流磁控溅射 DCMS 或高功率脉冲磁控溅射 HiPIMS）中中性氩或一价氩离子的热多普勒（thermal Doppler）高斯标准差 $\sigma_{\mathrm{D}}$ （公式推导见第 6 章；实现见 `src/arspectwin/spectra/broadening.py::thermal_doppler_sigma_m`）：

$$
\sigma_{\mathrm{D}}(\lambda_0, T_{\mathrm{g}}) = \frac{\lambda_0}{c}\sqrt{\frac{k_{\mathrm{B}} T_{\mathrm{g}}}{m_{\mathrm{Ar}}}}
$$

- **公式来源**：麦克斯韦速度分布的一维视线投影与非相对论多普勒频移一阶近似（Kunze 2009 Eq. 9.20；Griem 1997）。
- **SI 单位**：中心波长 $\lambda_0$ 单位 $\mathrm{m}$ ；真空光速 $c = 2.99792458\times 10^8\,\mathrm{m\,s^{-1}}$ ；玻尔兹曼常数 $k_{\mathrm{B}} = 1.380649\times 10^{-23}\,\mathrm{J\,K^{-1}}$ ；气体温度 $T_{\mathrm{g}}$ 单位 $\mathrm{K}$ ；自然氩原子质量 $m_{\mathrm{Ar}} = 39.948\,\mathrm{u} \approx 6.63352\times 10^{-26}\,\mathrm{kg}$ ；由此 $\sigma_{\mathrm{D}}$ 单位为 $\mathrm{m}$ 。
- **适用条件与近似假设**：重粒子平动速度服从温度为 $T_{\mathrm{g}}$ 的局域麦克斯韦分布，且热速度远小于光速（ $v_{\mathrm{th}}/c \sim 10^{-6} \ll 1$ ）；对 HiPIMS 中可能存在的非热高能溅射中性原子或离子定向漂移，该单温高斯线型仅为受控近似假设。

将典型低温氩放电气体温度 $T_{\mathrm{g}} \in [300,\,1000]\,\mathrm{K}$ 与宽波段范围 $\lambda_0 \in [200,\,1100]\,\mathrm{nm}$ 代入上式，可以得到多普勒线芯宽度的真实数量级：

- 在室温附近 $T_{\mathrm{g}} = 300\,\mathrm{K}$ 时， $\sqrt{k_{\mathrm{B}} T_{\mathrm{g}} / m_{\mathrm{Ar}}} \approx 249.9\,\mathrm{m\,s^{-1}}$ ，无量纲相对宽度 $\sigma_{\mathrm{D}}/\lambda_0 \approx 8.33\times 10^{-7}$ ：
  - 紫外端 $\lambda_0 = 200\,\mathrm{nm}$ ： $\sigma_{\mathrm{D}} \approx 1.67\times 10^{-4}\,\mathrm{nm} = 0.167\,\mathrm{pm}$ ；
  - 红光诊断窗 $\lambda_0 = 750\,\mathrm{nm}$ ： $\sigma_{\mathrm{D}} \approx 6.25\times 10^{-4}\,\mathrm{nm} = 0.625\,\mathrm{pm}$ ；
  - 近红外端 $\lambda_0 = 1100\,\mathrm{nm}$ ： $\sigma_{\mathrm{D}} \approx 9.17\times 10^{-4}\,\mathrm{nm} = 0.917\,\mathrm{pm}$ 。
- 在 HiPIMS 峰值工况 $T_{\mathrm{g}} = 700\,\mathrm{K}$ 下（对应仓库真实预设 `hipims_peak`，见 `src/arspectwin/simulate/broadband_forward.py`），628 条 Ar I / Ar II 谱线的实测多普勒标准差范围为 $\sigma_{\mathrm{D}} = 0.295\text{–}1.394\,\mathrm{pm}$ （即 $2.95\times 10^{-4}\text{–}1.394\times 10^{-3}\,\mathrm{nm}$ ）。

将微观线芯尺度 $\sigma_{\mathrm{D}} \sim 10^{-3}\,\mathrm{nm}$ （紫外端甚至低至 $2\times 10^{-4}\,\mathrm{nm}$ ）与宽波段光谱仪总跨度 $\Delta\Lambda = 1100 - 200 = 900\,\mathrm{nm}$ 相比，两者的尺度比高达：

$$
\frac{\Delta\Lambda}{\sigma_{\mathrm{D}}} \sim \frac{900\,\mathrm{nm}}{10^{-3}\,\mathrm{nm}} \approx 10^6 \quad \text{（在 } 200\,\mathrm{nm}\text{ 紫外端更达 } 3\times 10^6\text{–}5\times 10^6\text{）}
$$

与此同时，该宽波段内还共存另外两个截然不同的波长尺度：
1. **斯塔克与压致洛伦兹远翼尺度**：在 HiPIMS 峰值高电子密度 $n_{\mathrm{e}} = 1.5\times 10^{19}\,\mathrm{m^{-3}}$ 下，半经验斯塔克半高半宽（HWHM）可达 $\gamma_{\max} \approx 10.3\,\mathrm{pm} = 1.03\times 10^{-2}\,\mathrm{nm}$ ，其按 $O(\Delta\lambda^{-2})$ 缓慢衰减的远翼可延伸数个纳米；
2. **仪器线型与探测器像素尺度**：通用宽波段硅基光谱仪（如 `configs/instruments/generic_silicon_oes_v1.yaml` 的 2048 像素模板）的像素宽度为 $\Delta\lambda_{\mathrm{pix}} = 900/2048 \approx 0.439\,\mathrm{nm}$ ，标称仪器线型函数半高全宽（ILSF FWHM）为 $0.50\,\mathrm{nm}$ ；高分辨窄窗配置（如 `configs/instruments/generic_silicon_oes_650_950nm_8192px_v0.1.0.yaml`）的像素宽度约 $0.0366\,\mathrm{nm}$ ，ILSF FWHM 约 $0.09\text{–}0.11\,\mathrm{nm}$ 。

### 8.1.2 均匀波长网格的双重绝境

为什么不能简单地用 `np.linspace(200e-9, 1100e-9, N)` 构造一张全局均匀网格？我们只需算两笔账就能看清均匀网格的“进退维谷”：

**第一笔账：若步长过粗，线芯“漏穿网格缝隙”导致能量严重不守恒。**
假设将均匀步长设在常见光谱仪采样尺度 $\Delta\lambda = 0.05\,\mathrm{nm}$ （对应 $N = 18001$ 点）。对于一条 $\sigma_{\mathrm{D}} = 10^{-3}\,\mathrm{nm}$ 的热多普勒谱线，相邻两个网格点的间距高达 $50\,\sigma_{\mathrm{D}}$ ！此时若谱线中心 $\lambda_0$ 恰好落在两个网格点正中央（距离最近节点 $25\,\sigma_{\mathrm{D}}$ ），则在全部网格点上 $\exp(-25^2/2) = \exp(-312.5) \approx 2\times 10^{-136}$ ，整条谱线在离散数组上几乎**彻底消失**，梯形求积得到的总辐亮度相对误差高达 $-100\%$ ！反之，若 $\lambda_0$ 恰好撞在某个网格点上，峰值 $1/(\sqrt{2\pi}\sigma_{\mathrm{D}})$ 乘以过宽的步长 $\Delta\lambda = 50\sigma_{\mathrm{D}}$ ，梯形面积将凭空暴涨至真实面积的 $50/\sqrt{2\pi} \approx 20$ 倍（相对误差 $+1900\%$ ）！即便将网格加密到 $\Delta\lambda = 2\sigma_{\mathrm{D}}$ ，在最坏相位下梯形积分误差仍超过 $10\%$ ，完全无法满足定量光谱反演与自吸收辐射传输的精度要求。

**第二笔账：若步长按最窄线芯加密，内存与算力彻底失控。**
要在梯形求积下把纯高斯线型的离散面积误差稳定控制在 $10^{-5}$ 以下，通常要求步长满足 $\Delta\lambda \le \sigma_{\mathrm{D}}/5$ （每半宽内采样 5 点以上）。即便仅按红光区 $\sigma_{\mathrm{D}} \sim 10^{-3}\,\mathrm{nm}$ 估算（即 $\Delta\lambda \le 2\times 10^{-4}\,\mathrm{nm}$ ），在 $900\,\mathrm{nm}$ 宽波段上所需的均匀网格点数已超过：

$$
N_{\mathrm{unif}} = \frac{900\,\mathrm{nm}}{2\times 10^{-4}\,\mathrm{nm}} + 1 = 4.5\times 10^6\text{ 点}
$$

若要同时精确分辨紫外 $200\,\mathrm{nm}$ 处 $\sigma_{\mathrm{D}} \approx 0.25\,\mathrm{pm}$ 的线芯（ $\Delta\lambda \le 5\times 10^{-5}\,\mathrm{nm}$ ），所需点数将进一步飙升至 $1.8\times 10^7$ 点。此时叠加 $M = 628$ 条谱线的计算代价是什么？

1. **Voigt 线型求值代价**：`src/arspectwin/spectra/lines.py::voigt_profile` 对每条混合展宽谱线调用 `scipy.special.wofz(z)`（复变 Faddeeva 函数）。对 $N_{\mathrm{unif}} = 4.5\times 10^6$ 点、 $M = 628$ 条线，需执行 $2.83\times 10^9$ 次复误差函数计算；即使每百万次 `wofz` 耗时 $30\,\mathrm{ms}$ ，仅光学薄发射合成一项就需耗时约 $85\,\mathrm{s}$ ，若同时开启阶段 A2 逐线吸收系数 $\kappa(\lambda)$ 计算（需再次遍历全部 628 条线），耗时翻倍至接近 3 分钟。
2. **内存与下游卷积灾难**：单个 `float64` 一维数组在 $1.8\times 10^7$ 点上占用 $144\,\mathrm{MB}$ ，而 `wofz` 需构造 `complex128` 中间数组（单次分配 $288\,\mathrm{MB}$ ），加之仪器卷积阶段 `variable_pseudo_voigt_ilsf`（见第 9 章）在 $\mathrm{FWHM} _ {\mathrm{ILSF}} = 0.5\,\mathrm{nm}$ 、支撑窗 $\pm 12\,\mathrm{FWHM} = \pm 6\,\mathrm{nm}$ 范围内对每个非零源点散射更新：在 $2\times 10^{-4}\,\mathrm{nm}$ 均匀步长下，单次支撑窗覆盖高达 $6\times 10^4$ 个目标网格点，全波段直接散射循环将达到 $O(10^{11})$ 次浮点运算——单次运行足以让普通科研工作站耗尽数十分钟！

更重要的是，在这 $4.5\times 10^6$ 至 $1.8\times 10^7$ 个均匀节点中，**超过 99% 的节点位于远离任何谱线中心的平坦连续谱或零值空白区**，它们对谱线形态与积分精度毫无贡献，纯粹是在空烧 CPU 与内存带宽。这一洞察直接引出了宽波段多尺度科学计算的核心武器：**自适应非均匀源网格（Adaptive Non-Uniform Source Grid）**。

---

## 8.2 自适应非均匀源网格构造解剖

既然谱线的剧烈梯度只集中在每条跃迁中心 $\lambda_k$ 附近的窄核心与缓衰减线翼，而宽波段其余区域只需解析平滑连续谱与仪器线型函数（ILSF），最自然的科学计算思想便是**按物理特征尺度局部加密、全局归并**：在谱线中心附近用皮米甚至亚皮米级细步长“贴身雕刻”线芯，在洛伦兹远翼按几何级数拉大步长平滑过渡，在空白与连续谱背景区则仅维持满足仪器分辨率所需的粗基底。

ArSpecTwin 在宽波段全光谱模拟服务 `src/arspectwin/simulate/broadband_forward.py::build_broadband_source_grid` 中用不到 50 行高度凝练的 NumPy 代码实现了这一构造策略。下面我们逐行解剖其数学设计与工程细节。

### 8.2.1 源码四层构造逻辑拆解

`build_broadband_source_grid` 的输入包括波段上下限 $[\lambda_{\min}, \lambda_{\max}]$ （单位 $\mathrm{m}$ ）、全部入选谱线的中心波长数组 `centers_m`、逐线高斯标准差 `sigmas_m`、逐线洛伦兹半高半宽 `gammas_m`，以及仪器全波段最小 ILSF 半高全宽 `min_ilsf_fwhm_m`。其构造严格分为四层：

**第一层：仪器分辨率与连续谱背景基底网格（Background Baseline Grid）**

```python
span = wavelength_max_m - wavelength_min_m
bg_step = min(min_ilsf_fwhm_m / 6.0, 0.05e-9)
bg_count = int(min(max(math.ceil(span / bg_step) + 1, 4001), 30001))
chunks: list[FloatArray] = [np.linspace(wavelength_min_m, wavelength_max_m, bg_count)]
```

这三行代码同时守住了三个物理与工程边界：
1. **ILSF 解析下限**：步长不超过 `min_ilsf_fwhm_m / 6.0`，确保在最窄仪器线型的单个 FWHM 内至少存在 6 个基底采样点，避免后续非均匀网格卷积 `variable_pseudo_voigt_ilsf` 时因目标节点过稀而出现卷积核失真或锯齿；
2. **连续谱与响应曲线平滑度上限**：步长同时封顶于 $0.05\,\mathrm{nm}$ （`0.05e-9`），即便仪器 FWHM 宽至 $1\text{–}2\,\mathrm{nm}$ ，在电子–离子轫致辐射/复合连续谱与仪器相对响应插值上仍具备充分精度；
3. **点数安全钳位 $[4001,\,30001]$**：对 $900\,\mathrm{nm}$ 宽波段、 $\mathrm{FWHM} _ {\mathrm{ILSF}} = 0.5\,\mathrm{nm}$ 的通用硅基模板， $\mathrm{bg\_step} = \min(0.0833\,\mathrm{nm}, 0.05\,\mathrm{nm}) = 0.05\,\mathrm{nm}$ ，给出 $\mathrm{bg\_count} = 18001$ 点；若换用超高分辨仪器（例如 $\mathrm{FWHM} _ {\mathrm{ILSF}} = 0.05\,\mathrm{nm}$ ），上限 `30001` 防止基底网格在全波段无节制膨胀，而窄窗（如 $50\,\mathrm{nm}$ ）下的下限 `4001` 保证窗口内始终有足够平滑的基底。

**第二层：逐线高斯线芯加密（Per-Line Gaussian Core Refinement）**

```python
gauss_offsets = np.linspace(-8.0, 8.0, 33, dtype=np.float64)
```

对每一条满足 $\sigma_k > 0$ 的谱线，生成以 $\lambda_k$ 为中心、覆盖 $[-8\sigma_k,\; +8\sigma_k]$ 的 33 个局部节点：

$$
\lambda_{k,m}^{(\mathrm{G})} = \lambda_k + \frac{m}{2}\,\sigma_k, \qquad m \in \{-16, -15, \dots, 0, \dots, +15, +16\}
$$

这一设计背后有两个严密的数值分析计算：
1. **核心步长 $h = 0.5\,\sigma_k$ 与梯形求积精度**：高斯函数 $g(x) = \frac{1}{\sqrt{2\pi}\sigma}\exp(-x^2/(2\sigma^2))$ 在全实轴上的复合梯形求积是一个著名的超收敛特例（由泊松求和公式 Poisson summation formula 给出，参见 Trefethen & Weideman 2014）：其相对积分误差为 $\epsilon_{\mathrm{trap}} \approx 2\exp(-2\pi^2 \sigma^2 / h^2)$ 。当 $h = 0.5\,\sigma$ 时：

$$
\epsilon_{\mathrm{trap}} \approx 2\exp(-8\pi^2) \approx 2\exp(-78.96) \approx 1.0\times 10^{-34} \ll \varepsilon_{\mathrm{mach}}
$$

   也就是说，仅仅每 $0.5\sigma$ 放一个点，高斯线芯的梯形求积离散误差就已远低于 IEEE-754 双精度浮点数的机器极限（ $2.22\times 10^{-16}$ ）！
2. **截断半径 $\pm 8\sigma_k$ 的质量尾**：位于 $[-8\sigma_k, +8\sigma_k]$ 之外的高斯面积份额为：

$$
\mathrm{erfc}\!\left(\frac{8}{\sqrt{2}}\right) = \mathrm{erfc}(4\sqrt{2}) \approx 1.24\times 10^{-15}
$$

   这同样压低到了双精度舍入噪声量级！同时在 $m=0$ 处恰好命中峰值中心 $\lambda_k$ ，杜绝了任何“错峰丢面积”的相位误差。

**第三层：条件触发的洛伦兹核心与几何远翼加密（Conditional Lorentzian Core & Geometric Wings）**

```python
lorentz_core = np.linspace(-8.0, 8.0, 25, dtype=np.float64)
lorentz_wing_pos = np.array([10.0, 15.0, 24.0, 40.0, 70.0, 130.0], dtype=np.float64)
lorentz_offsets = np.concatenate((-lorentz_wing_pos[::-1], lorentz_core, lorentz_wing_pos))
```

并且通过条件门限精准触发：

```python
if gamma > 0.0 and gamma >= 0.05 * max(sigma, 1.0e-15):
    pts = center + lorentz_offsets * gamma
```

为何要单独为洛伦兹分量引入一套分层加密，并加上 `gamma >= 0.05 * max(sigma, 1.0e-15)` 的触发门限？
- **物理与数值动机**：与高斯分布的超指数衰减 $\exp(-x^2/(2\sigma^2))$ 不同，洛伦兹线型 $L(x;\gamma) = \frac{\gamma}{\pi(x^2 + \gamma^2)}$ 呈代数慢衰减 $O(x^{-2})$ 。如果在 $\pm 8\gamma$ 处截断，残留的未解析尾部面积仍高达 $\frac{2}{\pi}\arctan(1/8) \approx 7.92\%$ ！因此必须在核心 $[-8\gamma_k, +8\gamma_k]$ （25 点，步长 $\frac{2}{3}\gamma_k$ ）之外，继续按近似对数/几何递增比例（公比约 $1.5\text{–}1.86$ ）布置双侧 6 级远翼节点 $\pm\{10, 15, 24, 40, 70, 130\}\gamma_k$ （每条线共 37 个洛伦兹节点）。在 $\pm 130\gamma_k$ 之外，洛伦兹解析尾质量已降至 $\frac{2}{\pi}\arctan(1/130) \approx 0.49\%$ ，而此处间距已自然过渡到与 $0.05\,\mathrm{nm}$ 的全波段基底网格衔接（例如当 $\gamma = 1\,\mathrm{pm}$ 时 $130\gamma = 0.13\,\mathrm{nm}$ ，已覆盖多个基底间隔），使更远处的微弱长翼由基底网格无缝承接，最终整条 Voigt 谱线的全波段梯形求积面积误差稳定控制在 $10^{-4}$ 甚至 $10^{-5}$ 量级以下。
- **门限的意义**：在低压纯热多普勒主导工况下，自然展宽 $\gamma_{\mathrm{nat}} \sim 10^{-3}\,\mathrm{pm}$ 远小于 $\sigma_{\mathrm{D}} \sim 0.5\,\mathrm{pm}$ （比值 $\gamma/\sigma < 0.002 \ll 0.05$ ），Voigt 线型的线芯与近翼完全由高斯尺度主导，此时若再围绕 $\gamma_{\mathrm{nat}}$ 生成 37 个飞米级超细点，既无精度收益又会白白增加 2.3 万个冗余节点。门限 `gamma >= 0.05 * max(sigma, 1.0e-15)` 既防止在纯洛伦兹（ $\sigma=0$ ）时因除零或过严而漏加密，又在 $\gamma \ll \sigma$ 时节省了大量无用算力。

**第四层：区间裁剪、排序去重、近重合节点清洗与边界锚定**

```python
merged = np.unique(np.concatenate(chunks))
keep = np.concatenate(([True], np.diff(merged) > 1.0e-16))
result = np.asarray(merged[keep], dtype=np.float64)
if result[0] > wavelength_min_m:
    result = np.concatenate(([wavelength_min_m], result))
else:
    result[0] = wavelength_min_m
if result[-1] < wavelength_max_m:
    result = np.concatenate((result, [wavelength_max_m]))
else:
    result[-1] = wavelength_max_m
```

这看似不起眼的收尾代码隐藏着两个至关重要的科学计算防御机制：
1. **剔除准重合节点（`np.diff(merged) > 1.0e-16`）**：不同谱线的翼部加密点或谱线点与基底点可能落在极其接近但浮点位差 $1\text{–}10\text{ ULP}$ 的位置（例如相距 $10^{-21}\,\mathrm{m}$ ）。`np.unique` 只合并严格相等的浮点数，无法合并这种“数值双生点”；尽管梯形积分对极短区间本身安全，但下游若涉及差分、插值权重或单调性严格检验，极窄区间容易诱发舍入病态。以 $10^{-16}\,\mathrm{m}$ （ $10^{-7}\,\mathrm{nm}$ ，比任何原子线宽小 5 个数量级以上）作为去重阈值，既绝对不损失物理分辨率，又彻底清除病态极短区间。
2. **边界严格锚定**：确保输出网格的首尾点严格等于 `wavelength_min_m` 与 `wavelength_max_m`，从而满足下游 `simulate_general_spectrometer` 与 `integrate_pixels` 对“源网格必须完全覆盖探测器所有像素边界”的硬契约。

### 8.2.2 真实 HiPIMS 628 线工况实测与“计算/预览”分离

在 ArSpecTwin 的全栈端到端验收记录（`tasks/todo.md` 层次 2 宽波段实跑，预设 `hipims_peak`）中，我们对 $200\text{–}1100\,\mathrm{nm}$ 宽波段上的全部 **628 条谱线**（332 条 NIST Ar I + 296 条 NIST Ar II）开启全部物理展宽（热多普勒 + 自然 + 范德瓦尔斯 + 半经验斯塔克，实测 $\sigma_{\mathrm{D}} = 0.295\text{–}1.394\,\mathrm{pm}$ ， $\gamma_{\max} = 10.3\,\mathrm{pm}$ ）、阶段 A2 均匀平板自吸收（ $\tau_{0,\max} = 2.244$ ，总透射比 $89.47\%$ ）与阶段 A3 电子–离子连续谱：

- **自适应源网格实测点数**：**56,794** 点（约 5.7 万点），其中基底约 18,001 点，628 条线的局部多普勒与洛伦兹加密净增约 38,793 点；
- **相比均匀网格的压缩比**：相对于满足 $200\,\mathrm{nm}$ 紫外多普勒线芯所需的 $1.5\times 10^7$ 均匀网格点，节点数压缩了 **约 260 倍**；相对于 $10^{-3}\,\mathrm{nm}$ 标称线芯对应的 $4.5\times 10^6$ 点也压缩了 **约 80 倍**，使包含 628 线 Voigt 发射、逐线自吸收与变宽 ILSF 卷积的完整正演在普通 CPU 上实现**秒级响应**；
- **实时能量守恒自检**：`src/arspectwin/simulate/broadband_forward.py` 在构造完光学薄线谱 `thin_density` 后，立即计算自适应网格上的数值积分与解析总辐亮度之差：

$$
\epsilon_{\mathrm{quad}} = \frac{\left|\int_{\lambda_{\min}}^{\lambda_{\max}} I_{\lambda,\mathrm{thin}}(\lambda)\,\mathrm{d}\lambda - \sum_{k=1}^{M} R_k\right|}{\sum_{k=1}^{M} R_k}
$$

  并将 `source_quadrature_relative_error` 显式写入运行清单与 API 响应，使网格离散精度始终处于可审计的透明状态，而不是“盲信网格够密”。

![图 8.1 宽波段自适应非均匀源网格与均匀网格的采样密度及面积积分误差对比](./figures/png/tb08_adaptive_vs_uniform_grid.png)

> **工程设计延伸：计算网格守能量 vs. 预览曲线保峰高**  
> 5.7 万点的非均匀本征源谱若直接传给浏览器前端绘图，不仅序列化体积庞大，而且普通屏幕宽度仅 1000–2000 像素，直接降采样极易“丢峰”。为此 `src/arspectwin/simulate/broadband_forward.py::build_uniform_peak_envelope` 采用 **2048 桶逐桶最大值包络（`np.maximum.at`）** 生成本征谱可视化预览。请务必区分二者的职责边界：**一切积分、辐射传输与仪器卷积计算只在完整 56,794 点自适应非均匀网格上进行以严格守恒能量；2048 点包络仅用于前端视觉预览，绝不参与任何物理量或积分计算**（符合 `AGENTS.md` §12 严禁前端二次聚合的原则）。

---

## 8.3 高效像素分箱积分算法

自适应非均匀网格解决了本征源谱合成的尺度冲突，却立刻把一个新挑战抛给了下一环——**探测器像素分箱（Pixel Binning）**。经过相对响应加权与仪器线型函数卷积后的光谱辐亮度 $I_{\lambda,\mathrm{ILSF}}(\lambda)$ （单位 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ）依然定义在非均匀源网格 $\{\lambda_i\} _ {i=0}^{N-1}$ 上，而阵列探测器由 $P$ 个相邻像素构成，第 $p$ 个像素覆盖波长区间 $[e_p, e_{p+1}]$ （由严格递增的像素边缘数组 `pixel_edges_m` 给出， $p = 0, 1, \dots, P-1$ ）。

### 8.3.1 为什么“像素内离散采样点取平均”在物理上是错误的？

在初学者的光谱模拟脚本中，一种高频出现的致命错误是这样写像素分箱的：找出落入 $[e_p, e_{p+1}]$ 内的源网格点，把它们的谱密度取算术平均，再乘以像素宽度 $(e_{p+1} - e_p)$ ：

$$
E_p^{(\mathrm{wrong})} = \left(\frac{1}{|S_p|}\sum_{i \in S_p} I_\lambda(\lambda_i)\right)(e_{p+1} - e_p), \qquad S_p = \{i : e_p \le \lambda_i < e_{p+1}\}
$$

为什么这个看似“直观”的公式在非均匀网格上是灾难性的错误？

1. **非均匀采样密度诱发权重畸变**：假设像素 $[e_p, e_{p+1}]$ 宽度为 $0.44\,\mathrm{nm}$ ，内部恰好包含一条半宽 $0.002\,\mathrm{nm}$ 的窄谱线。按第 8.2 节的自适应网格，这条仅占像素宽度 $1\%$ 的窄线芯内密集聚集了 33 个高数值采样点，而占像素宽度 $99\%$ 的平坦低值背景区只落入了 8 个基底点。若直接取算术平均，线芯高值将占据 $33/41 \approx 80.5\%$ 的权重，算出结果可能比真实像素积分高出 **数十倍**！
2. **破坏分段能量守恒**：当某个窄像素区间内部恰好没有源网格点（ $S_p = \emptyset$ ）时，算术平均公式直接遇到除零（`NaN`）或错误地赋值为 0；而跨像素边界处的局部面积被随意划归或遗漏，导致全探测器像素总和 $\sum_p E_p^{(\mathrm{wrong})} \neq \int_{e_0}^{e_P} I_\lambda(\lambda)\,\mathrm{d}\lambda$ ，彻底摧毁第 9 章将要介绍的 `SpectralThroughputAudit` 通量守恒账本。

物理上，硅基阵列探测器的第 $p$ 个像素收集的是落入该像素波长通带内的总辐射通量（像素积分辐亮度，单位 $\mathrm{W\,m^{-2}\,sr^{-1}}$ ）：

$$
E_p = \int_{e_p}^{e_{p+1}} I_{\lambda}(\lambda)\,\mathrm{d}\lambda
$$

- **公式来源**：理想矩形像素孔径函数（boxcar pixel response）下的光谱辐亮度积分定义。
- **SI 单位**： $I_\lambda$ 单位 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ， $\mathrm{d}\lambda$ 单位 $\mathrm{m}$ ，积分结果 $E_p$ 单位为 $\mathrm{W\,m^{-2}\,sr^{-1}}$ 。
- **适用条件与近似假设**：像素间无串扰、像素内光电灵敏度在单个像素宽度内视为均匀（像素级空间子结构由响应曲线与 ILSF 吸收）。

### 8.3.2 `integrate_pixels` 的二分定位与精确分段守恒实现

ArSpecTwin 在 `src/arspectwin/spectra/lines.py::integrate_pixels` 中实现了兼顾**严格分段能量守恒**与**近线性时间复杂度**的像素积分算法。我们先完整检视其核心实现：

```python
result = np.empty(edges.size - 1, dtype=np.float64)
# Values equal to a pixel edge belong to its boundary interpolation, not its interior.
first_inside = np.searchsorted(wavelength, edges[:-1], side="right")
after_inside = np.searchsorted(wavelength, edges[1:], side="left")
boundary_density = np.interp(edges, wavelength, density)
for index, (left, right) in enumerate(zip(edges[:-1], edges[1:], strict=True)):
    start = int(first_inside[index])
    stop = int(after_inside[index])
    x = np.concatenate(([left], wavelength[start:stop], [right]))
    y = np.concatenate(
        ([boundary_density[index]], density[start:stop], [boundary_density[index + 1]])
    )
    result[index] = np.trapezoid(y, x)
return result
```

这段仅有 15 行的代码凝聚了极高的数值计算巧思，值得逐条细读：

1. **前置契约防线（Fail-Fast Validation）**：进入主循环之前，函数强制验证三项条件：① `wavelength`、`density`、`edges` 均为有限一维数组且长度匹配（源网格与边缘均至少 2 点）；② `np.diff(wavelength) <= 0.0` 或 `np.diff(edges) <= 0.0` 立即报错（强制严格递增，否则二分查找前提失效）；③ 若 `edges[0] < wavelength[0]` 或 `edges[-1] > wavelength[-1]` 立即抛 `ValueError`——**严禁在源网格未覆盖像素时静默用端点外推**。
2. **`side="right"` 与 `side="left"` 的边界数学精准性**：
   - 对左像素边界 $e_p$ ，调用 `np.searchsorted(wavelength, e_p, side="right")` 返回满足 $\lambda_k > e_p$ 的**第一个**严格内部索引 `start`；
   - 对右像素边界 $e_{p+1}$ ，调用 `np.searchsorted(wavelength, e_{p+1}, side="left")` 返回满足 $\lambda_k \ge e_{p+1}$ 的**第一个**索引 `stop`。
   - 由此切片 `wavelength[start:stop]` 精确收集了开区间 $(e_p, e_{p+1})$ 内的**全部严格内部源网格节点**！如果某个源网格节点恰好与像素边缘重合（ $\lambda_k = e_p$ 或 $\lambda_k = e_{p+1}$ ），它不会混入内部切片，而是统一由左右端点 `left` / `right` 及其 `np.interp` 值承载。这就保证了拼接数组 `x = [left, wavelength[start:stop], right]` 永远严格递增、绝无重复端点，并且当像素内部不含任何源节点（`start == stop`，即单个源网格区间横跨整个像素）时，切片为空，`x = [left, right]`，自动优雅地退化为该像素上的精确线性插值梯形 $\frac{1}{2}(I_{\mathrm{lin}}(e_p) + I_{\mathrm{lin}}(e_{p+1}))(e_{p+1}-e_p)$ ！
3. **代数级严格分段能量守恒定理**：
   记 $\tilde{I}(\lambda)$ 为由离散样本 $\{(\lambda_i, I_i)\} _ {i=0}^{N-1}$ 唯一确定的连续分段线性插值函数。由于在每个像素 $[e_p, e_{p+1}]$ 上，我们在两个端点注入了 $\tilde{I}(e_p)$ 与 $\tilde{I}(e_{p+1})$ ，并完整保留了开区间 $(e_p, e_{p+1})$ 内 $\tilde{I}$ 的全部折点 $\lambda_{\mathrm{start}}, \dots, \lambda_{\mathrm{stop}-1}$ ，因此在每段子区间上 $\tilde{I}$ 都是精确的仿射线性函数，复合梯形公式对其**无任何截断误差**！从而满足恒等式：

$$
\sum_{p=0}^{P-1} E_p = \sum_{p=0}^{P-1} \int_{e_p}^{e_{p+1}} \tilde{I}(\lambda)\,\mathrm{d}\lambda = \int_{e_0}^{e_P} \tilde{I}(\lambda)\,\mathrm{d}\lambda
$$

   特别地，当探测器波段与源网格首尾对齐（ $e_0 = \lambda_0,\, e_P = \lambda_{N-1}$ ）时，所有像素积分之和与全源网格梯形积分 `np.trapezoid(density, wavelength)` 在精确算术下**完全恒等**（双精度浮点下相对误差仅在 $10^{-15}\text{–}10^{-16}$ 机器舍入量级），完全不受源网格非均匀程度或像素划分方式的影响！

### 8.3.3 时间复杂度分析与数量级对比

若采用朴素的布尔掩膜方法（对每个像素执行 `mask = (wavelength > left) & (wavelength < right)`），每个像素都要扫描全长 $N_{\mathrm{grid}}$ 的源网格，总时间复杂度为 $O(N_{\mathrm{grid}} \cdot N_{\mathrm{pix}})$ 。而在 `integrate_pixels` 中：
- 两次向量化 `np.searchsorted` 在有序数组上对 $N_{\mathrm{pix}}$ 个像素边界执行二分查找，总开销为 $O(N_{\mathrm{pix}} \log N_{\mathrm{grid}})$ ；
- 一次向量化 `np.interp` 同样只需 $O(N_{\mathrm{pix}} \log N_{\mathrm{grid}})$ （或顺序双指针 $O(N_{\mathrm{grid}} + N_{\mathrm{pix}})$ ）；
- 主循环中，每个内部源节点 $\lambda_i$ 严格只落入唯一一个开区间 $(e_p, e_{p+1})$ ，因此全部 $P$ 次 `np.trapezoid` 处理的节点总数不超过 $N_{\mathrm{grid}} + 2N_{\mathrm{pix}}$ ！

总时间复杂度由此锐减至：

$$
T(N_{\mathrm{grid}}, N_{\mathrm{pix}}) = O\!\left(N_{\mathrm{grid}} + N_{\mathrm{pix}} \log N_{\mathrm{grid}}\right)
$$

以 HiPIMS 宽波段（ $N_{\mathrm{grid}} = 56{,}794$ ）配高分辨探测器（ $N_{\mathrm{pix}} = 8{,}192$ ）为例：
- 朴素掩膜扫描： $N_{\mathrm{grid}} \cdot N_{\mathrm{pix}} \approx 4.65 \times 10^8$ 次比较与内存访问；
- `searchsorted` 索引切片： $N_{\mathrm{grid}} + N_{\mathrm{pix}} \log_2 N_{\mathrm{grid}} \approx 5.68\times 10^4 + 1.29\times 10^5 \approx 1.86\times 10^5$ 次基本操作，计算量骤降超过 **2500 倍**，在 Python/NumPy 中数毫秒即可完成！

---

## 8.4 双契约生产接线与合成金样本

在真实科研软件的长期演化中，科学计算工程不仅关乎“算得快、算得准”，更关乎“**如何在不破坏既有已验证旧管线的前提下，把严格的新物理/坐标契约安全接入生产代码，并防止未来的无意修改悄悄破坏数值一致性**”。ArSpecTwin 的光谱契约升级层（`src/arspectwin/spectra/contract_v2.py`）及其配套合成金样本（`tests/fixtures/spectral_v2_golden.json`）提供了一个教科书级别的工程范本。

### 8.4.1 `SpectralGridDeclaration`：把隐式约定变成不可绕过的显式三元组

在早期科研脚本中，一条光谱数组通常只是一对裸浮点向量 `(wavelength_m, spectral_density)`，调用者默默认定“大概是空气波长吧”“大概是每米密度吧”“光子能量大概用 $hc/\lambda$ 吧”。正如第 2 章所剖析的，空气与真空波长在可见–近红外区相差约 $2.7\times 10^{-4}$ （在 $750\,\mathrm{nm}$ 处差出约 $0.206\,\mathrm{nm}$ ，已接近甚至超过高分辨光谱仪的整条线宽！），一旦模块之间在介质或单位上各执一词，误差会静默潜伏并污染整个反演链。

为在不改动旧函数（`atomic_m1_spectrum`、`cr_spectrum`）签名的前提下根治这一隐患，`src/arspectwin/spectra/contract_v2.py` 定义了不可变数据类 `SpectralGridDeclaration`，强制每一个 `spectrum_v2` 调用显式声明三元组：

1. **`wavelength_medium`（波长介质）**：`WavelengthMedium.AIR` 或 `WavelengthMedium.VACUUM`；
2. **`photon_energy_convention`（光子能量约定）**：`hc_over_tabulated_wavelength` 或 `level_energy_difference`；
3. **`spectral_density_unit`（谱密度坐标单位）**：`per_metre`、`per_nanometre`、`per_hertz`、`per_radian_per_second`、`per_metre_wavenumber`、`per_centimetre_wavenumber`（定义于 `src/arspectwin/spectra/coordinates.py::SpectralDensityUnit`）。

同时，`spectrum_v2` 设立了两道极具物理纪律性的硬阻断防线：
- **禁止通过坐标转换篡改光子能量约定**：`if source_convention is not grid.photon_energy_convention: raise ValueError(...)`。因为光子能量约定属于上游辐射率 $R_{ul} = \frac{h\nu_{ul}}{4\pi} A_{ul} N_u$ 的物理计算本身，绝非下游坐标变换所能“补救”的——若需切换约定，调用者必须重新生成源谱；
- **空气介质严禁直接转频率/波数谱密度**：`_density_coordinate_supported` 明确拒绝在 `WavelengthMedium.AIR` 下请求 `per_hertz`、`per_radian_per_second` 或波数密度坐标，因为基本色散关系 $\nu = c / \lambda_{\mathrm{vac}}$ 仅在真空中成立，必须先显式经过标准空气折射率色散转换进入真空坐标。

### 8.4.2 深刻的数值分析课：解析往返数组误差 vs. 离散梯形积分差

当 `spectrum_v2` 将一条旧谱从源介质 $\lambda_{\mathrm{src}}$ （每米谱密度 $S_{\lambda,\mathrm{src}}$ ）转换到目标介质 $\lambda_{\mathrm{tgt}}$ 与目标谱密度坐标 $u(\lambda_{\mathrm{tgt}})$ 时，它严格应用两步解析雅可比（Jacobian）守恒变换（实现见 `src/arspectwin/spectra/coordinates.py`）：

$$
S_{\lambda,\mathrm{tgt}}(\lambda_{\mathrm{tgt}}) = S_{\lambda,\mathrm{src}}(\lambda_{\mathrm{src}}) \cdot \left|\frac{\mathrm{d}\lambda_{\mathrm{src}}}{\mathrm{d}\lambda_{\mathrm{tgt}}}\right|, \qquad S_u(u) = S_{\lambda,\mathrm{tgt}}(\lambda_{\mathrm{tgt}}) \cdot \left|\frac{\mathrm{d}\lambda_{\mathrm{tgt}}}{\mathrm{d}u}\right|
$$

其中标准空气与真空波长满足 $\lambda_{\mathrm{air}} = \lambda_{\mathrm{vac}} / n(\lambda_{\mathrm{vac}})$ （Peck–Reeder 1972 色散公式），其包含色散导数项的精确介质雅可比由 `wavelength_medium_jacobian` 给出：

$$
\left|\frac{\mathrm{d}\lambda_{\mathrm{air}}}{\mathrm{d}\lambda_{\mathrm{vac}}}\right| = \frac{1}{n(\lambda_{\mathrm{vac}})} - \frac{\lambda_{\mathrm{vac}}\,n'(\lambda_{\mathrm{vac}})}{n(\lambda_{\mathrm{vac}})^2}
$$

- **公式来源**：链式求导法则结合标准干燥空气 Peck–Reeder (1972) 折射率色散模型（`src/arspectwin/spectra/photon_energy.py::standard_air_refractive_index_derivative`）。
- **SI 单位**： $\lambda_{\mathrm{air}}, \lambda_{\mathrm{vac}}$ 单位 $\mathrm{m}$ ； $n(\lambda_{\mathrm{vac}})$ 无量纲； $n'(\lambda_{\mathrm{vac}})$ 单位 $\mathrm{m^{-1}}$ ；雅可比无量纲。
- **适用条件与近似假设**：标准大气干燥空气（ $15\,^\circ\mathrm{C}, 101325\,\mathrm{Pa}, 0.03\%\,\mathrm{CO_2}$ ）在 $185\text{–}1700\,\mathrm{nm}$ 有效；真空坐标到频率/波数的转换严格按 $\left|\mathrm{d}\lambda/\mathrm{d}\nu\right| = \lambda^2/c$ 等精确代数式执行。

现在，一个极易让经验不足的工程师掉入陷阱的数值分析问题浮现了：**如何检验 `spectrum_v2` 满足“能量守恒”？**

直觉上，很多人会直接写一条硬断言：要求变换后的离散梯形积分 $\int_{\mathrm{trap}} S_u(u)\,\mathrm{d}u$ 与源网格离散梯形积分 $\int_{\mathrm{trap}} S_{\lambda}(\lambda)\,\mathrm{d}\lambda$ 的相对差小于严格容差（比如 `1e-9`）。然而，**这个直觉在非线性坐标变换下是数学上不成立的**！

让我们用经典数值分析误差公式揭开真相。对光滑函数 $f$ 在步长为 $h_i$ 的离散网格上施加复合梯形求积，其与精确积分之间的余项由欧拉–麦克劳林（Euler–Maclaurin）公式给出：

$$
\int_{a}^{b} f(x)\,\mathrm{d}x - T_h(f) = -\frac{1}{12}\sum_{i} f''(\xi_i)\,h_i^3
$$

尽管在连续微积分意义下， $\int S_u(u)\,\mathrm{d}u = \int S_\lambda(\lambda)\,\mathrm{d}\lambda$ 严格相等，但是当坐标映射 $u = g(\lambda)$ 是**非线性映射**（例如 $u = c/\lambda$ 的反比映射，或含色散的空气–真空转换 $\lambda_{\mathrm{vac}} = n(\lambda_{\mathrm{vac}})\lambda_{\mathrm{air}}$ ）时：
1. 原来均匀分布的节点 $\{\lambda_i\}$ 映射为非均匀节点 $\{u_i = g(\lambda_i)\}$ ；
2. 被积函数 $S_u(u) = S_\lambda(g^{-1}(u))/|g'(g^{-1}(u))|$ 的二阶导数 $S_u''(u)$ 额外引入了映射曲率 $g'', g'''$ ；
3. 因此，源域梯形离散误差 $-\frac{1}{12}\sum S_\lambda''(\eta_i)(\Delta\lambda_i)^3$ 与目标域梯形离散误差 $-\frac{1}{12}\sum S_u''(\xi_i)(\Delta u_i)^3$ **绝不会相互抵消**！两者之差天然存在一个 $O(h^2)$ 的离散求积残差——网格步长每减半，该差异才按约 $1/4$ 的二阶速率收敛（仓库测试 `tests/test_spectral_contract_v2.py::test_medium_jacobian_integral_error_converges_quadratically` 正是在 $N = 1001, 2001, 4001$ 上验证了 `errors[1] < errors[0] / 3.5` 与 `errors[2] < errors[1] / 3.5` 的严格二阶收敛律！）。

ArSpecTwin 的开发演进史与当前实测数字生动印证了这一现象：
- **开发阶段 D2 的真实教训（见 `tasks/todo.md` D2 记录）**：在早期构建空气→真空转换测试时，开发者首先捕获并修正了密度雅可比误取倒数的公式错误；修正后，逐点解析往返（空气 $\to$ 真空 $\to$ 空气）的相对数组误差降至 **$5.4\times 10^{-17}$**（接近双精度理论极限），但同一网格上的空气→真空离散梯形积分相对差仍约为 **$5.6\times 10^{-6}$**。如果当时把“离散积分差 $< 10^{-9}$ ”设为硬门禁，那么完全正确的物理变换反而会报错失败；如果为了通过门禁而把容差放宽到 `1e-5`，则会同时掩盖真正严重的公式错误！
- **当前代码实测对比**：在后续将色散导数项 $-\lambda_{\mathrm{vac}} n'/n^2$ 完整并入 `wavelength_medium_jacobian` 后，当前合成金样本（ $730\text{–}770\,\mathrm{nm}$ ，401 点，空气→真空，`per_nanometre`）实测：
  - `conservation_roundtrip_max_relative_error` $= 2.18\times 10^{-16}$ ；
  - `conservation_integral_relative_error` $= 1.09\times 10^{-13}$ ；
  而将同一条金样本谱转换到强非线性的真空频率坐标 `per_hertz`（ $\nu = c/\lambda_{\mathrm{vac}}$ ）时，当前代码实测：
  - `roundtrip_max_relative_error` 依然稳居 **$1.09\times 10^{-16}$**（机器精度）；
  - `integral_relative_error` 则跃升至 **$1.78\times 10^{-8}$**（在更宽波段或更粗采样网格上会进一步扩大至 $10^{-6}$ 量级）。

因此，`src/arspectwin/spectra/contract_v2.py::spectrum_v2` 确立了一项极为清醒的双轨审计架构：
1. **硬守恒门禁（Hard Gate）**：检验正逆解析变换的逐样本往返最大相对误差：

$$
\epsilon_{\mathrm{rt}} = \max\!\left(\max_i \frac{|\lambda_i^{\mathrm{back}} - \lambda_i|}{\lambda_i},\;\; \frac{\max_i |S_i^{\mathrm{back}} - S_i|}{\max_i S_i}\right) \le \mathrm{tol}_{\mathrm{rel}} \quad (\text{默认 } 10^{-9})
$$

   任何雅可比公式错误、符号颠倒或反演不一致都会在此被以 $10^{-9}$ 乃至 $10^{-15}$ 精度瞬间捕获；
2. **离散求积审计字段（Audit Field）**：`integral_relative_error` 不作为强行否决的硬门禁，也**绝不静默丢弃**，而是连同 `source_integral`、`target_integral` 一并固化在 `SpectralConservationAudit` 数据类中供上游审查网格分辨率是否充分。与此同时，`compare_legacy_and_v2` 负责在 v2 网格上对照未转换旧路径与转换后新路径，显式量化旧路径未做空气–真空修正时产生的真实峰位偏移（`peak_shift_m`）与相对 $L_1$ 差异。

### 8.4.3 合成金样本（Golden Sample）的防篡改密码学绑定

为了杜绝“有人悄悄改了核心公式或坐标变换算法，顺手改松测试让 CI 变绿”的科研软件隐患，ArSpecTwin 通过独立生成脚本 `workflows/generate_spectral_v2_golden.py` 产出一份轻量级入库测试夹具 `tests/fixtures/spectral_v2_golden.json`（明确标注 `"synthetic_test_only": true`，采用虚拟的 $750\,\mathrm{nm}$ 单线，仅用于软件契约验证，绝非原子数据或实验证据）。

打开 `tests/fixtures/spectral_v2_golden.json` 的头部，可以看到四重锁死的防篡改绑定结构（由 `tests/test_spectral_contract_v2.py::test_golden_sample_and_code_hashes` 与 `test_golden_config_hash_is_bound` 联合守护）：

| 绑定层 | 金样本字段 | 锁定内容与防篡改作用 |
|---|---|---|
| **源码字节锁** | `code_sha256` | 同时锁定 `src/arspectwin/spectra/contract_v2.py`、`src/arspectwin/spectra/atomic.py`、`src/arspectwin/spectra/coordinates.py` 三个源码文件的 SHA-256 哈希；任何未同步重审金样本的源码改动直接触发红灯 |
| **配置规范锁** | `config` + `config_sha256` | 对规范化 JSON（`sort_keys=True, separators=(",", ":")`）求哈希，锁定 401 点网格、`gaussian_sigma_m=1.5e-10`、`relative_tolerance=1e-9` 等全部生成参数 |
| **双路径数值锁** | `legacy` + `v2` | 同时冻结旧路径与 v2 路径的波长数组、谱密度数组、积分值及两项守恒审计误差 |
| **显式容差锁** | `tolerances` | 将验收容差本身写入受版本控制的 JSON：`wavelength_m` (`atol=1e-20, rtol=0.0`)、`spectral_density` (`rtol=1e-12, atol=0.0`)、`integral` (`rtol=1e-12, atol=0.0`)，防止测试脚本私下放宽阈值 |

这种“源码哈希 + 配置哈希 + 数值数组 + 容差协议”四位一体的合成金样本设计，把原本依赖人工记忆的数值回归审查转化为自动、确定、不可抵赖的密码学防线。

---

## 8.5 科学计算中的次正规数与容差哲学

在科学计算测试的编写与审查中，最容易引发争议也最考验工程师功底的环节，莫过于**数值容差（`rtol` 与 `atol`）的设定**。设得太紧，正常 IEEE-754 浮点舍入会导致无休止的误报；设得太松，真正的物理公式错误会被掩盖在绿色的测试报告之下。下面我们结合 ArSpecTwin 中两个真实的次正规数（subnormal numbers）工程案例，阐明严肃科研软件的容差哲学。

### 8.5.1 IEEE-754 双精度浮点数与次正规渐进下溢

现代科学计算默认采用 IEEE-754 binary64（64 位双精度浮点数）：1 位符号位、11 位指数位、52 位显式尾数位（加 1 位隐含前导 `1`，共 53 位有效二进制精度）。其三个核心数值边界为：
- **机器精度（Machine Epsilon）**： $\varepsilon_{\mathrm{mach}} = 2^{-52} \approx 2.2204\times 10^{-16}$ （即相邻正规浮点数的最小相对间隔，1 ULP 对应相对精度约 $10^{-16}$ ）；
- **最小正规正数（Smallest Positive Normal）**：`np.finfo(float).tiny` $= 2^{-1022} \approx 2.2251\times 10^{-308}$ ；
- **最小次正规正数（Smallest Positive Subnormal）**： $2^{-1074} \approx 4.9407\times 10^{-324}$ 。

当一个非零浮点结果落入区间 $(0,\; 2^{-1022})$ 时，指数域全部归零，硬件取消隐含前导 `1`，进入**次正规数（渐进下溢, gradual underflow）**区域。此时浮点数的**绝对分辨率**锁定在固定量子 $\delta_{\mathrm{sub}} = 2^{-1074} \approx 4.94\times 10^{-324}$ ，但有效尾数位数随着数值减小从 52 位线性缩水至 1 位！因此，在次正规区域内，仅仅 **1 个最末位量子（1 ULP）的舍入差异**，就会造成急剧放大的**相对误差**：

$$
\frac{\delta_{\mathrm{sub}}}{x} = \frac{4.94\times 10^{-324}}{x} \gg \varepsilon_{\mathrm{mach}} \qquad (\text{当 } x \ll 2.225\times 10^{-308})
$$

### 8.5.2 真实案例一：分段辐射传输尾部 $10^{-316}$ 的 `atol=1e-300`

在 `tests/test_forward_pipeline.py::test_two_uniform_segments_match_one_slab` 中，测试验证均匀平板辐射传输的严格半群可加性：一段总光学厚度 $\tau = 0.70$ 的均匀平板，必须在逐波长点上严格等价于两段各为 $\tau = 0.35$ 、薄发射各为一半的均匀平板串联：

$$
I_{\mathrm{out}}\!\left(I_{\mathrm{thin}},\,0.70\right) \equiv I_{\mathrm{out}}\!\left(\tfrac{1}{2}I_{\mathrm{thin}},\,0.35;\; I_{\mathrm{inc}} = I_{\mathrm{out}}\!\left(\tfrac{1}{2}I_{\mathrm{thin}},\,0.35\right)\right)
$$

该测试在 $500\text{–}502\,\mathrm{nm}$ 上放置了一条 $\sigma = 0.02\,\mathrm{nm}$ 的高斯谱线。在距线芯约 $38\sigma$ 处的远翼网格点上，高斯指数项 $\exp(-38^2/2) \approx \exp(-722) \approx 10^{-314}$ 使谱密度自然跌入了双精度次正规区。实测该用例的两段 vs. 单段输出得到如下惊人的对照数据：

- **全部正规浮点数区域**（ $s_1 > 2.225\times 10^{-308}$ ，覆盖主峰 $\sim 2\times 10^7$ 到线翼 $10^{-307}$ 超过 314 个数量级）：最大相对误差仅为 **$2.45\times 10^{-16}$**（约 $1.1\text{ ULP}$ ），物理与算法精度无可挑剔；
- **次正规尾部节点**（共 22 个点处于次正规区，最坏点 $s_1 = 2.83499675\times 10^{-316}$ ， $s_2 = 2.8349968\times 10^{-316}$ ）：两者的绝对差恰好为 **1 个次正规量子** $|s_2 - s_1| = 5\times 10^{-324}$ ，但这 1 个量子在 $2.835\times 10^{-316}$ 的分母上折算出的相对误差竟高达 **$1.74\times 10^{-8}$**！

如果测试只写 `assert_allclose(s2, s1, rtol=1e-14, atol=0.0)`，程序就会在这个毫无物理意义的 $10^{-316}$ 远翼点上报错失败。此时，糟糕的改法是把 `rtol` 放宽到 `1e-7`——那会连主峰 $10^7$ 处丢失 7 位有效数字的严重 bug 一并放行！而正确的科学计算做法（正是 `tests/test_forward_pipeline.py` 第 135–140 行所采用的）是：

```python
np.testing.assert_allclose(
    second.emergent_spectral_radiance,
    single.emergent_spectral_radiance,
    rtol=1e-14,
    atol=1e-300,
)
```

保持主峰与全部正规浮点区的 `rtol=1e-14` **纹丝不动**，仅用 `atol=1e-300`（仍比主峰小 307 个数量级、略高于次正规阈值 $2.225\times 10^{-308}$ ）精准豁免 IEEE-754 渐进下溢区！

### 8.5.3 真实案例二：仿射高斯远翼的次正规负下溢守卫

在仪器解析后端（第 9 章 `AffineResponseGaussianLineOperator`）与全链参考的比对中，还出现了另一种更隐蔽的次正规现象：在谱线极远翼，标准正态密度差 $\phi(z_{\mathrm{lo}}) - \phi(z_{\mathrm{hi}})$ 与 CDF 差相减时，可能产生约 $-1.3\times 10^{-311}$ 的次正规微小负值。

若直接把整个数组用 `np.maximum(x, 0.0)` 静默截零，则会掩盖未来可能出现的实质负计数 bug（例如公式符号写反导致 `-1e-12` 甚至 `-1.0`）；若一刀切拒绝任何 `< 0` 的浮点数，又会误杀合法的次正规浮点尾。为此，`src/arspectwin/instrument/line_tail_comparison.py` 设立了精细的次正规专用边界：

```python
SUBNORMAL_NEGATIVE_LIMIT_COUNTS = float(1024 * np.finfo(float).tiny)
```

其数值约为 $2.28\times 10^{-305}$ ：一方面**不做截零**（保留原始带符号数组参与全量相对 $L_2$ 误差计算，并由 `tests/test_line_tail_comparison.py::test_subnormal_retained_without_clipping` 严格检验原数组未被修改）；另一方面，只要出现任何低于 `-SUBNORMAL_NEGATIVE_LIMIT_COUNTS` 的正规负数（测试中显式校验 `-1e-290`、`-1e-12`、`-1.0`），立即抛出 `ValueError` 阻断！

### 8.5.4 严肃科研软件的容差四条铁律

综合上述两个真实工程案例与 `AGENTS.md` §3 的硬性要求，我们提炼出科学计算测试的容差四条铁律：
1. **绝不为“让测试变绿”而放宽主峰相对容差 `rtol`**；
2. **任何非零 `atol` 必须给出物理量级或 IEEE-754 边界的定量论证**（如次正规阈值 `1e-300` 相对 $10^7$ 主峰是 $10^{-307}$ ）；
3. **区分“算法截断误差”（应随网格加密按理论阶次收敛，如 $O(h^2)$ ）与“浮点舍入噪声”（受限于 $\varepsilon_{\mathrm{mach}}$ 或 $\delta_{\mathrm{sub}}$ ）**，绝不把截断误差的容差冒充为机器精度，也不把机器精度外的正常二阶求积差误判为物理不守恒；
4. **保留原始误差审计字段而不静默裁剪**，让下溢、截断与离散残差在审计报告中清晰可见。

---

## 8.6 动手实验：宽波段自适应网格与像素分箱基准测试

本章配套的独立实验脚本位于 [lab08_adaptive_grid_benchmark.py](./labs/lab08_adaptive_grid_benchmark.py)（无需私有实验数据，可在项目 `.venv` 中直接运行）：

```powershell
.venv\Scripts\python.exe docs\textbook\labs\lab08_adaptive_grid_benchmark.py
```

### 实验内容与观察重点

1. **多尺度采样对比**：在 $200\text{–}1100\,\mathrm{nm}$ 宽波段上构造一组含窄热多普勒线芯（ $\sigma_{\mathrm{D}} \sim 0.3\text{–}1.3\,\mathrm{pm}$ ）与显著斯塔克洛伦兹翼的合成多线光谱，分别在均匀网格（不同步长）与 `src/arspectwin/simulate/broadband_forward.py::build_broadband_source_grid` 生成的自适应非均匀网格上求值，对比网格点数、运行时间以及数值梯形积分相对解析总辐亮度的误差 $\epsilon_{\mathrm{quad}}$ ；
2. **像素分箱守恒性验证**：调用 `src/arspectwin/spectra/lines.py::integrate_pixels` 将自适应非均匀网格上的谱密度分箱至阵列像素，对比“像素内离散点直接平均”与“精确局部线性边界插值积分”的巨大差异，验证精确算法的总和守恒误差达到机器精度；
3. **`spectrum_v2` 双轨守恒实验**：对测试谱执行 `AIR -> VACUUM` 与 `per_nanometre` / `per_hertz` 转换，直接观察解析往返误差（ $\sim 10^{-16}$ ）与非线性离散梯形积分差（ $10^{-13}\text{–}10^{-8}$ ）之间的数量级分离，并加密网格验证后者的 $O(h^2)$ 收敛律。

---

## 8.7 习题与思考题

1. **【尺度计算】** 设低温氩等离子体气体温度 $T_{\mathrm{g}} = 350\,\mathrm{K}$ ，电子密度极低（可忽略斯塔克与压致展宽）。试计算 Ar I $4p\to 4s$ 典型谱线 $696.543\,\mathrm{nm}$ 与 $912.297\,\mathrm{nm}$ 以及紫外 Ar II 谱线 $358.844\,\mathrm{nm}$ 的热多普勒标准差 $\sigma_{\mathrm{D}}$ 与半高全宽 $\mathrm{FWHM} _ {\mathrm{D}} = 2\sqrt{2\ln 2}\,\sigma_{\mathrm{D}}$ 。若要求在 $200\text{–}1100\,\mathrm{nm}$ 上用全局均匀网格满足每条线至少 $\Delta\lambda \le \sigma_{\mathrm{D}}/5$ ，总共需要多少个节点？单条 `complex128` 数组占多少内存？
2. **【超收敛与截断误差推导】** 利用泊松求和公式证明：在步长为 $h$ 的无限均匀网格上，对归一化高斯函数 $G(x;\sigma)$ 施加复合梯形求积的相对误差约为 $2\exp(-2\pi^2 \sigma^2 / h^2)$ 。比较 $h = 2\sigma$ 、 $h = \sigma$ 与 $h = 0.5\sigma$ 三个步长下的求积误差；进一步推导洛伦兹函数 $L(x;\gamma)$ 在 $[-s\gamma, +s\gamma]$ 处截断的精确剩余尾质量，并计算在 `build_broadband_source_grid` 的最远加密点 $s = 130$ 处残余质量为多少。
3. **【边界索引反例构造】** 在 `src/arspectwin/spectra/lines.py::integrate_pixels` 中，如果把 `first_inside = np.searchsorted(wavelength, edges[:-1], side="right")` 错误地改成 `side="left"`，同时保持 `after_inside` 为 `side="left"`，试构造一个具体的 5 点源网格与 2 像素示例，展示在什么情况下数组 `x` 会出现重复端点？这种重复端点对 `np.trapezoid(y, x)` 的结果是否必然致命，还是会破坏后续哪些依赖严格递增网格的算子？
4. **【算法复杂度与内存局部性】** 设源网格点数 $N_{\mathrm{grid}} = 6\times 10^4$ 、像素数 $N_{\mathrm{pix}} = 8192$ 。试从理论上分析：能否将 `integrate_pixels` 中逐像素循环进一步改写为完全向量化的前缀和（cumulative trapezoid integral）算法？若采用全局前缀和 $F_i = \int_{\lambda_0}^{\lambda_i} \tilde{I}(\lambda)\,\mathrm{d}\lambda$ ，再用 $E_p = F(e_{p+1}) - F(e_p)$ 求像素积分，当一条极弱谱线位于极强谱线的右侧长波区时，前缀和相减可能引发什么浮点精度风险（提示：大数吃小数 / 灾难性相消）？为什么 `integrate_pixels` 宁愿保留局部 `np.trapezoid` 而不使用全局前缀和相减？
5. **【非线性坐标求积二阶收敛】** 已知真空波长 $\lambda \in [200,\,1100]\,\mathrm{nm}$ 上常值谱密度 $S_\lambda(\lambda) \equiv 1\,\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ，精确积分为 $9\times 10^{-7}\,\mathrm{W\,m^{-2}\,sr^{-1}}$ 。将其按解析雅可比转换至频率坐标 $\nu = c/\lambda$ （ $S_\nu(\nu) = \lambda^2/c$ ），证明在 $N$ 点等间距波长网格上对变换后点集 $(\nu_i, S_\nu(\nu_i))$ 直接做梯形求积会产生非零误差，并估算 $N = 1001$ 与 $N = 2001$ 时的误差比值。
6. **【次正规数编程分析】** 参照 `tests/test_forward_pipeline.py::test_two_uniform_segments_match_one_slab` 的设定，编写一段 20 行以内的 Python 脚本，统计该测试中全部 2001 个网格点里分别有多少点落入“零值”“次正规数”“正规数”三个区间，并打印出每个区间内的最大绝对差与最大相对差。据此撰写一段 150 字以内的代码审查意见，向协作者解释为什么此处使用 `rtol=1e-14, atol=1e-300` 既安全又必要。

---

## 8.8 参考文献

1. **IEEE Std 754-2019**: *IEEE Standard for Floating-Point Arithmetic*, Institute of Electrical and Electronics Engineers, 2019.（第 8.5 节双精度正规数与次正规数渐进下溢标准）
2. **Higham, N. J.** (2002): *Accuracy and Stability of Numerical Algorithms* (2nd ed.), SIAM.（数值求积误差、灾难性相消与容差分析经典教材）
3. **Trefethen, L. N. & Weideman, J. A. C.** (2014): "The Exponentially Convergent Trapezoidal Rule", *SIAM Review*, 56(3), 385–458.（高斯型光滑函数梯形求积指数超收敛理论）
4. **Peck, E. R. & Reeder, K.** (1972): "Dispersion of Air", *Journal of the Optical Society of America*, 62(8), 958–962.（`wavelength_medium_jacobian` 与空气–真空转换所依据的标准空气色散公式）
5. **Poppe, G. P. M. & Wijers, C. M. J.** (1990): "More efficient computation of the complex error function", *ACM Transactions on Mathematical Software*, 16(1), 38–46.（`scipy.special.wofz` 计算 Voigt 线型的底层算法基础）
6. **Kunze, H.-J.** (2009): *Introduction to Plasma Spectroscopy*, Springer.（第 8.1 节热多普勒线宽与等离子体谱线尺度量级参考）
7. **Kramida, A., Ralchenko, Yu., Reader, J., and NIST ASD Team** (2024): *NIST Atomic Spectra Database (ver. 5.12)*, National Institute of Standards and Technology, Gaithersburg, MD.（ArSpecTwin 宽波段 332 条 Ar I 与 296 条 Ar II 跃迁目录来源）

---

> [← 上一章：第 7 章 自吸收、均匀平板辐射传输与连续谱](./ch07_self_absorption_and_continuum.md) · [返回总目录](./README.md) · [下一章：第 9 章 阵列光谱仪的光学与光电探测数字孪生 →](./ch09_spectrometer_digital_twin.md)
