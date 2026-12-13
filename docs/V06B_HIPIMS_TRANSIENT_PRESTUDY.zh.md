# ArSpecTwin V06-11：HiPIMS 瞬态动力学与时间分辨光谱预研

本预研严格区分 ArSpecTwin 现行稳态 SR430 时间分箱模型与高功率脉冲磁控溅射（HiPIMS）真实时间分辨发射光谱（OES），
基于既有 15 态 M2 速率矩阵定量分析时间尺度与刚性特征，并提出 V0.7+ 最小瞬态契约蓝图。本阶段**不实现未验证的完整瞬态碰撞–辐射（CR）求解器**。

## 1. 稳态 SR430 时间分箱 vs 真实时间分辨 HiPIMS 光谱

现行 [sr430.py](../src/arspectwin/instrument/sr430.py) 中的 `predict_synthetic_sr430_counts` 仅描述**稳态、线性计数区**的合成多通道定标器（MCS）观测：

| 维度 | 现行稳态 SR430 模型（V0.4–V0.6） | 真实时间分辨 HiPIMS 瞬态模型（V0.7+ 目标） |
|---|---|---|
| 等离子体状态 | 稳态布居 $\mathbf{M}\mathbf{n} = \mathbf{0}$ ，出射谱密度 $I_\lambda(\lambda)$ 不随时间变化 | 时变布居 $\mathrm{d}\mathbf{n}/\mathrm{d}t = \mathbf{M}(\boldsymbol{\theta}(t))\,\mathbf{n}(t) + \mathbf{s}(t)$ ，伴随 $T_e(t), n_e(t), f_e(E, t), n_\mathrm{Ar}(t)$ 演化 |
| 信号计数率 | 恒定速率 $R(\lambda_j)$ （ $\mathrm{counts\,s^{-1}}$ ），各时间箱期望完全相同： $\mu_{j,k} = (R(\lambda_j) + R_\mathrm{dark})\,\Delta t_\mathrm{bin}$ | 时变速率 $R(\lambda_j, t)$ ，单触发第 $k$ 箱期望为时间窗与触发响应卷积积分（见下式） |
| 触发与时间零点 | `time_zero_s` 仅用于时间轴标注与箱边界校验，不影响物理速率 | 触发延迟 $t_\mathrm{delay}$ 、脉冲抖动 $\sigma_\mathrm{jitter}$ 与门控响应 $g(t)$ 直接改变上升沿和余辉（afterglow）波形 |
| 光学厚度与自吸收 | 仅均匀稳态平板 $\tau(\lambda)$ ；M2 CR 仍为光学薄 4p→4s 辐射 | 脉冲内 Ar I 4s 亚稳态瞬态累积与气体稀薄化（gas rarefaction）导致 $\tau(\lambda, t)$ 剧烈变化 |
| 探测非线性与死时间 | 仅线性域门禁（超过 `maximum_linear_rate_counts_s` 直接拒绝） | HiPIMS 峰值强流下 PMT 脉冲堆积（pile-up）与 SR430 鉴频器死时间不可忽略，须经真实设备标定 |
| 重复脉冲累积 | 假设全部 $N_\mathrm{win}$ 次触发独立同分布稳态叠加 | 须记录逐脉冲放电电流/电压同步波形，区分周期稳态重复与脉冲间涨落 |

在真实时间分辨扫描中，若单色仪设定波长为 $\lambda_j$ 、重复接受 $N_\mathrm{trig}(\lambda_j)$ 次同步触发、第 $k$ 个时间箱为 $[t_k, t_k + \Delta t_\mathrm{bin}]$ ，则线性计数域内的箱期望光子计数应写为：

$$
\mu_{j,k} = N_\mathrm{trig}(\lambda_j)\,\int_{t_k}^{t_k + \Delta t_\mathrm{bin}} \left[\int R_\mathrm{inst}(\lambda; \lambda_j)\,I_\lambda^\mathrm{emergent}(\lambda, t')\,\mathrm{d}\lambda + R_\mathrm{dark}\right] \mathrm{d}t'
$$

当存在触发抖动核 $h_\mathrm{trig}(\delta t)$ 时，还须对 $I_\lambda^\mathrm{emergent}(\lambda, t' - \delta t)$ 与 $h_\mathrm{trig}$ 做时间卷积。因此，不能将现行稳态 SR430 的多箱输出解释为时间分辨 HiPIMS 波形预测。

## 2. 既有 15 态 M2 速率矩阵的弛豫时间尺度与刚性分析

借助新增纯诊断模块 [relaxation_timescales.py](../src/arspectwin/kinetics/relaxation_timescales.py)（对既有列守恒速率矩阵 $\mathbf{M}$ 求特征值 $\lambda_0 = 0, \mathrm{Re}(\lambda_{1\dots N-1}) < 0$ 并计算弛豫时间 $\tau_k = -1/\mathrm{Re}(\lambda_k)$ ），定量揭示了 Ar I 4s/4p 网络的强刚性（stiffness）：

1. **最快模式（4p 辐射退激发）**： $\tau_{\min} \sim 20\text{–}40\,\mathrm{ns}$ （由 $A_{ul} \sim 10^7\text{–}10^8\,\mathrm{s}^{-1}$ 主导），在微秒级脉冲内可快速跟踪 4s 布居与电子激发速率的变化。
2. **最慢模式（4s 亚稳态与共振俘获态弛豫）**：在低电子密度（ $n_e \sim 10^{16}\,\mathrm{m}^{-3}$ ）及共振俘获（ $\beta _ {\mathrm{1s4}} = 0.01$ ）工况下， $\tau_{\max}$ 落在数十微秒至毫秒量级；而在 HiPIMS 典型脉宽（ $20\text{–}200\,\mu\mathrm{s}$ ）与前沿上升时间（ $2\text{–}10\,\mu\mathrm{s}$ ）下， $\tau_{\max} / \tau_\mathrm{pulse} \gg 0.1$ ，**准稳态近似（QSS）必然失效**。
3. **数值积分器选型**：刚性比 $\tau_{\max} / \tau_{\min} \gg 10^2$ （典型值 $10^3\text{–}10^5$ ），显式欧拉或普通显式 Runge–Kutta 将受制于 $\Delta t \lesssim 10\,\mathrm{ns}$ 的稳定性步长限制；未来瞬态 CR 求解器必须采用隐式刚性求解器（如 BDF 或 Radau），并在每步校验非负性与粒子数守恒。

## 3. V0.7+ 最小瞬态动力学与观测契约蓝图

在开启完整瞬态实现前，建议按以下四层增量契约推进并逐项设置科学门禁：

1. **驱动波形契约（`TransientPlasmaDrive`）**：显式时间网格 $t$ （s）、 $T_e(t)$ 或时变 $f_e(E, t)$ 、 $n_e(t)$ 、 $n_\mathrm{Ar}(t)$ 、光程 $L$ 与初始布居 $\mathbf{n}(t_0)$ ，附插值方式与适用域边界声明。
2. **刚性 ODE 动力学求解器（`solve_transient_cr`）**：复用既有 M2/EEDF 矩阵装配原语，采用 `scipy.integrate.solve_ivp(..., method="Radau"|"BDF")` 附解析 Jacobian $\mathbf{M}(t)$ ；硬门禁校验粒子守恒 $\lvert \sum_i n_i(t) - n_\mathrm{Ar}(t)\rvert / n_\mathrm{Ar}(t)$ 、非负性与收敛步长。
3. **瞬态谱与时间门控观测（`observe_transient_sr430`）**：对给定时间箱 $[t_k, t_k + \Delta t]$ 积分出射谱密度，显式区分稳态与瞬态 SR430 契约；引入触发延迟与抖动参数，保留死时间/饱和拒绝门禁。
4. **独立物理与实验门禁**：
   - **解析/极限验证（E2）**：恒定驱动下 $t \to \infty$ 必须收敛至既有稳态 M2/EEDF 布居（相对误差 $\le 10^{-8}$ ）；阶跃驱动下 2 态/15 态指数弛豫与矩阵指数 $\exp(\mathbf{M} t)\,\mathbf{n} _ 0$ 逐点对账。
   - **缺失物理声明**：壁面扩散/淬灭、电离–复合（Ar I $\leftrightarrow$ Ar II）、溅射金属靶原子（如 Ti/Cu/Cr）碰撞冷却及气体稀薄化流体耦合在未获独立速率与实验标定前须显式标注缺失，不以经验拟合参数掩盖。
