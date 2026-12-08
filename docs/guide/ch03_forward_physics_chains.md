# 第 3 章｜三条物理正演链与均匀平板传输原语

> [← 上一章：原子数据与谱坐标](./ch02_atomic_data_and_coordinates.md) · [返回总目录](./README.md) · [下一章：通用光谱仪数字孪生 →](./ch04_instrument_digital_twin.md)

![F3 物理正演链](../assets/project_overview_16x9_20261206/figures/f3_forward_physics_chains_zh.png)

ArSpecTwin 的正演物理核心由**三条并行布居–发射路径**、**显式介质与均匀平板传输原语（L3）**以及**通用光谱仪数字孪生（L4）**组成。本章聚焦前两部分——即如何由等离子体参数构造物理量纲自洽的源谱密度 $I_\lambda(\lambda)$ 。

## 3.1 薄极限整线辐亮度与本征线型

在均匀、各向同性、自发辐射主导且光学薄（ $\tau \to 0$ ）条件下，从上能级 $u$ 跃迁至下能级 $l$ 的整线能量辐亮度为：

$$I_{ul} = \frac{N_u A_{ul} \Delta E_{ul}}{4\pi} \qquad [\mathrm{W\,m^{-2}\,sr^{-1}}]$$

其中 $N_u = n_u L$ 为上能级柱密度（ $\mathrm{m^{-2}}$ ）。整线辐亮度除以 $\Delta E_{ul}$ 即得整线光子辐亮度。同一上能级出发的两条支路，其能量分支比为 $A_1 \nu_1 / (A_2 \nu_2)$ ，光子分支比为 $A_1 / A_2$ ，均为面积积分量而非峰值高度比。

叠加归一化线型函数 $\varphi_\lambda(\lambda - \lambda_0)$ （满足 $\int \varphi_\lambda\,\mathrm{d}\lambda = 1$ ，单位 $\mathrm{m^{-1}}$ ）后，多谱线薄极限源谱密度为：

$$I_\lambda(\lambda) = \sum_{u,l} I_{ul}\,\varphi_\lambda(\lambda - \lambda_{ul})$$

ArSpecTwin 支持三种本征线型（位于 `src/arspectwin/spectra/lines.py`）：
- **Gaussian**：标准差为 $\sigma$ ，半高全宽 $\mathrm{FWHM} _ {\mathrm{G}} = 2\sqrt{2\ln 2}\,\sigma$ ；
- **Lorentz**：半高半宽（HWHM）为 $\gamma$ ，半高全宽 $\mathrm{FWHM} _ {\mathrm{L}} = 2\gamma$ ；
- **Voigt**：Gaussian 与 Lorentz 的精确卷积。

## 3.2 路径一：M1 窄波段玻尔兹曼模型（4p → 4s，12 线）

- **定位**：快速预览、基准对照、仪器参数敏感性与含噪反演消融的标准最小模型。
- **数据输入**：650–950 nm 的 NIST ASD 静态快照（14 个能级）与 12 条 $4p \to 4s$ 跃迁线表（`configs/models/ar_i_m0_line_selection_v0.1.0.yaml`）。
- **布居公式**：给定有效激发温度 $T_{\mathrm{exc}}$ 与选定上能级集合的总柱密度 $N_{\mathrm{upper,tot}}$ ，各上能级柱密度按玻尔兹曼权重在所选上能级集合内归一化：

$$N_u = N_{\mathrm{upper,tot}} \frac{g_u \exp\left(-E_u / k_{\mathrm{B}} T_{\mathrm{exc}}\right)}{\sum_{u'} g_{u'} \exp\left(-E_{u'} / k_{\mathrm{B}} T_{\mathrm{exc}}\right)}$$

- **适用边界**： $T_{\mathrm{exc}}$ 仅为上能级相对布居的有效表征尺度，不代表电子温度 $T_{\mathrm{e}}$ ，也不构成 LTE 或 Saha 电离平衡证明。核心实现见 `src/arspectwin/spectra/atomic.py::atomic_m1_spectrum` 与 `src/arspectwin/simulate/preview.py::build_m1_simulation_preview`。

## 3.3 路径二：宽波段中性 Ar I 模型（200–1100 nm，332 线）

- **定位**：覆盖紫外–可见–近红外（200–1100 nm）全部 332 条 Ar I 跃迁谱线 / 123 个能级（实测波长与 Ritz 波长可筛选）的宽波段全光谱模拟。
- **两项显式参数映射**（实现于 `backend/broadband_ar_i.py`，委托既有核心 `atomic_m1_spectrum`）：
  1. **热多普勒展宽（Thermal Doppler broadening）**：对每条谱线中心波长 $\lambda_0$ （ $\mathrm{m}$ ）与气体温度 $T_{\mathrm{g}}$ （ $\mathrm{K}$ ），Gaussian 标准差为：
     $$\sigma_{\mathrm{D}}(\lambda_0) = \lambda_0 \sqrt{\frac{k_{\mathrm{B}} T_{\mathrm{g}}}{m_{\mathrm{Ar}} c^2}}$$
     其中自然氩原子量 $m_{\mathrm{Ar}} = 39.948\,\mathrm{u}$ （IUPAC）， $k_{\mathrm{B}}, c, \mathrm{u}$ 取自 `scipy.constants`。适用条件：麦克斯韦速度分布的中性 Ar I；不自动推导压致/范德瓦尔斯/斯塔克展宽（附加 Lorentz HWHM $\gamma_{\mathrm{L}}$ 须由用户显式输入）。
  2. **基态参考截断配分函数（`boltzmann_neutral_gas` 模式）**：给定中性体密度 $n_{\mathrm{Ar}}$ （ $\mathrm{m^{-3}}$ ）、光程 $L$ （ $\mathrm{m}$ ）与 $T_{\mathrm{exc}}$ （ $\mathrm{eV}$ ），以 Ar I 基态 $3p^6\,^1S_0$ （ $g_0 = 1, E_0 = 0\,\mathrm{eV}$ ）及选定波段内 NIST 能级构造截断配分函数：
     $$Z_{\mathrm{trunc}}(T_{\mathrm{exc}}) = g_0 + \sum_i g_i \exp\left(-\frac{E_i}{k_{\mathrm{B}} T_{\mathrm{exc}}}\right)$$
     据此推导 $N_{\mathrm{upper,tot}}$ 后交给 `atomic_m1_spectrum`。
- **自适应非均匀源网格**：300–1000 K 下热多普勒 $\sigma_{\mathrm{D}}$ 仅约 $10^{-3}\,\mathrm{nm}$ ，若在 900 nm 宽波段用均匀网格将耗费数百万点。宽波段服务在每条谱线核心、翼部及仪器展宽尺度上自动加密采样，保证梯形积分相对误差受控且计算耗时保持在秒级。
- **适用边界**：仅含中性 Ar I 线谱，不含 Ar II 离子线、韧致/复合连续谱与自吸收 $\tau$ 。

## 3.4 路径三：M2 约化碰撞–辐射（CR）模型（15 态，139 过程）

- **定位**：脱离玻尔兹曼假设，从电子碰撞截面与辐射跃迁出发研究非平衡布居与谱形机制。
- **拓扑与数据**（`configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml`）：
  - **15 个中性态**：1 个基态 + 4 个 $4s$ 态（2 个亚稳态 `1s5`、`1s3` + 2 个共振态 `1s4`、`1s2`）+ 10 个 $4p$ 态（`2p1`–`2p10`）；
  - **139 个过程**：28 个基态正/逆电子碰撞（LXCat Puech）、29 个 $4p \to 4s$ 光学辐射（NIST）、2 个共振态净辐射回落（由逃逸因子 $\beta_{\mathrm{1s4}}, \beta_{\mathrm{1s2}}$ 控制）、68 个 $4s \leftrightarrow 4p$ 逐级正/逆碰撞（NGFSRDW 34 通道）与 12 个 $4s$ 态间混合正/逆碰撞（NGFSRDW 6 通道）。
- **速率系数与稳态方程**（`src/arspectwin/kinetics/reduced.py`、`system.py`）：
  在指定电子温度 $T_{\mathrm{e}}$ 的麦克斯韦分布 $f_{\mathrm{e}}(E)$ 下积分得正向速率系数：
  $$k_{ij}(T_{\mathrm{e}}) = \int_{E_{\mathrm{th}}}^{\infty} \sigma_{ij}(E)\,v(E)\,f_{\mathrm{e}}(E)\,\mathrm{d}E \qquad [\mathrm{m^3\,s^{-1}}]$$
  逆向速率由微观可逆性（详细平衡）严格推导。速率矩阵 $M$ 中一阶电子过程率为 $n_{\mathrm{e}} k_{ij}$ （通量为 $n_{\mathrm{e}} k_{ij} f_i$ ，不重复乘 $n_{\mathrm{e}}$ ），求解闭合稳态方程：
  $$M f = 0, \qquad \sum_{i=1}^{15} f_i = 1$$
  随后由 `src/arspectwin/spectra/cr.py::atomic_cr_spectrum` 结合 $n_{\mathrm{Ar}}$ 与 $L$ 输出 29 条 $4p \to 4s$ 谱线的薄极限源谱。
- **阈值政策与适用边界**：支持 `zero_onset` 与 `clipped_table` 两类近阈值截面处理政策；当前 34 个逐级通道未覆盖全部 40 对 $4s$– $4p$ 跃迁（如 751 nm 缺项候选 BSR 数据因能量对齐未决而保持隔离）；模型不联立求解电离/复合平衡、壁面输运与重粒子碰撞。

## 3.5 L3 均匀平板传输原语

在 `src/arspectwin/spectra/transfer.py` 中，ArSpecTwin 提供了均匀、无散射、无频率重分布介质下的解析辐射传输算子。沿视线在固定光谱坐标上满足 $\mathrm{d}I/\mathrm{d}s = j - \kappa I$ ，令薄极限发射 $I_{\mathrm{thin}} = j L$ 、光学厚度 $\tau = \kappa L \ge 0$ ，其数值稳定解析解为：

$$I_{\mathrm{out}} = I_{\mathrm{in}}\,\mathrm{e}^{-\tau} + I_{\mathrm{thin}}\,\frac{-\mathrm{expm1}(-\tau)}{\tau}$$

当 $\tau = 0$ 时右端因子精确取 $1$ ，退化为光学薄发射。

- **显式契约（`propagate_uniform_slab_on_grid`）**：强制要求传入严格递增的波长网格、显式 `air`/`vacuum` 介质标记与显式非负 `optical_depth`；`optical_depth=None` 直接报错拒绝，不静默假设零吸收。
- **当前定位**：作为已验证的 L3 原语保留，尚未在默认正演中由 Ar 布居自动推导自吸收 $\tau$ ；**逃逸因子 $\beta$ 不可直接代作 $\tau$**。

---

> [← 上一章：原子数据与谱坐标](./ch02_atomic_data_and_coordinates.md) · [返回总目录](./README.md) · [下一章：通用光谱仪数字孪生 →](./ch04_instrument_digital_twin.md)
