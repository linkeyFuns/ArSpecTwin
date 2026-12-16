> [← 上一章：第 3 章 EEDF 与碰撞速率积分](./ch03_eedf_and_rate_integration.md) · [返回总目录](./README.md) · [下一章：第 5 章 奇异速率矩阵求解与机制归账 →](./ch05_rate_matrix_and_flux_budget.md)

# 第 4 章｜从玻尔兹曼近似到 15 态 139 过程约化碰撞–辐射模型

> **学科坐标**：等离子体物理（●） · 发射光谱学（●） · 软件工程（●）  
> **本章核心源码**：`src/arspectwin/spectra/lines.py` · `src/arspectwin/spectra/atomic.py` · `src/arspectwin/simulate/broadband_forward.py` · `configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml` · `src/arspectwin/kinetics/reduced.py` · `src/arspectwin/kinetics/resonance_4s.py` · `src/arspectwin/kinetics/temperature_rate_bundle.py` · `src/arspectwin/kinetics/temperature_node.py`  
> **配套实验**：[lab04_cr_topology_and_coverage.py](./labs/lab04_cr_topology_and_coverage.py)

---

## 学习目标

读完本章并完成配套实验后，读者应当能够：

1. 准确区分局域热平衡（LTE）、部分局域热平衡（pLTE）、日冕平衡（Corona Equilibrium）与碰撞–辐射（Collisional–Radiative, CR）四大激发态布居物理域，并运用麦克沃特（McWhirter）判据定量论证为何低温氩放电必然落在 CR 过渡区；
2. 推导 ArSpecTwin 中 M1 有效玻尔兹曼模型（`atomic_m1_spectrum`）与宽波段中性氩截断配分函数 $Z_{\mathrm{trunc}}(T_{\mathrm{exc}})$ （`boltzmann_neutral_gas` 模式）的数学映射，并清晰界定有效激发温度 $T_{\mathrm{exc}}$ 与电子温度 $T_{\mathrm{e}}$ 、气体温度 $T_{\mathrm{g}}$ 的本质区别；
3. 掌握 Ar I 15 态 139 过程约化 CR 网络的物理结构（1 基态 + 2 亚稳态 + 2 共振态 + 10 个 $4p$ 态，以及五类 139 个精确过程账本），并从阈值指数因子与截面量级解释为何经由 $4s$ 亚稳态的两步逐级激发在低温放电中常压倒基态直接激发；
4. 理解真空紫外（VUV）共振辐射囚禁与荷尔斯泰因（Holstein）逃逸因子 $\beta_{1\mathrm{s}4}, \beta_{1\mathrm{s}2}$ 的物理直觉与源码契约，严防将过程速率修正 $\beta$ 与视线辐射传输光学厚度 $\tau$ 混为一谈；
5. 剖析真实科研中的数据缺项与契约治理：为何 NGFSRDW 仅提供 34/40 个逐级通道、为何 751 nm 缺项的候选 BSR 数据因三套能量体系分歧而持续隔离，以及 `recompute_missing_pairs` 如何在代码层防止调用方伪造空 `missing_pairs` 绕过工厂校验。

---

## 4.1 等离子体态布居的四大物理域与 McWhirter 判据

发射光谱（OES）观测到的直接物理量是跃迁谱线强度 $I_{ul} \propto N_u A_{ul} \Delta E_{ul}$ ，它反映的是**上能级布居数密度 $n_u$**。然而，等离子体工艺与物理研究真正关心的往往是电子温度 $T_{\mathrm{e}}$ 、电子密度 $n_{\mathrm{e}}$ 和中性粒子密度 $n_{\mathrm{Ar}}$ 。连接微观布居 $\{n_i\}$ 与宏观等离子体参数的桥梁，就是激发态动力学平衡模型。按照电子碰撞速率 $n_{\mathrm{e}} k$ 与自发辐射速率 $A$ 的相对强弱，等离子体激发态布居可划分为四个经典的物理域（Fujimoto 2004；Kunze 2009 §5.2；van der Mullen 1990）。

### 4.1.1 四大物理域的控制方程

1. **局域热平衡（Local Thermodynamic Equilibrium, LTE）**：当电子密度极高时，几乎所有能级之间的电子碰撞激发与超弹性退激发速率都远大于自发辐射衰变速率（ $n_{\mathrm{e}} k_{ul} \gg A_{ul}$ ）。辐射逃逸造成的细致平衡破缺可忽略不计，所有束缚能级严格服从以单一温度 $T = T_{\mathrm{e}}$ 为参数的**玻尔兹曼分布（Boltzmann Distribution）**，且相邻电离态服从萨哈（Saha）电离平衡：

$$
\frac{n_u}{n_l} = \frac{g_u}{g_l} \exp\!\left(-\frac{E_u - E_l}{k_{\mathrm{B}} T_{\mathrm{e}}}\right)
$$

   典型环境：大气压电弧、高能激光诱导击穿光谱（LIBS）早期等离子体（ $n_{\mathrm{e}} \gtrsim 10^{23}\,\mathrm{m^{-3}}$ ）。

2. **部分局域热平衡（Partial LTE, pLTE）**：在中等偏高电子密度下（如电感耦合大气压等离子体或高功率脉冲峰值区），靠近电离连续谱的高激发里德伯态（相邻能级间距 $\Delta E \ll T_{\mathrm{e}}$ ，碰撞截面随有效主量子数 $n^{\ast 4}$ 剧增，而辐射寿命按 $n^{\ast 3}$ 增长）满足碰撞主导，呈现相对电离连续谱的萨哈–玻尔兹曼平衡；但低激发态与基态之间能隙巨大（如氩基态到 $4s$ 达 $11.55\,\mathrm{eV}$ ），依然远离玻尔兹曼分布。

3. **日冕平衡（Corona Equilibrium）**：在极低电子密度极限下（ $n_{\mathrm{e}} \to 0$ ，典型如太阳日冕或极稀薄低气压辉光），激发态一旦通过基态直接电子碰撞产生，还来不及经历第二次碰撞（既无超弹性退激发，也无经由亚稳态的逐级激发）便瞬间自发辐射回落：

$$
n_{\mathrm{e}}\,k_{0u}(T_{\mathrm{e}})\,n_0 = n_u \sum_{l < u} A_{ul} \quad \Longrightarrow \quad n_u = \frac{n_{\mathrm{e}}\,k_{0u}(T_{\mathrm{e}})}{\sum_{l < u} A_{ul}}\,n_0
$$

   在此极限下，发射谱线强度严格线性正比于 $n_{\mathrm{e}}$ ，且不同谱线之比仅取决于 $T_{\mathrm{e}}$ （这也是经典无亚稳态影响的纯日冕线比法测温的理论前提）。

4. **碰撞–辐射模型（Collisional–Radiative, CR Model）**：当电子密度处于中间宽广区间，电子碰撞激发、超弹性退激发、亚稳态累积与逐级激发、态间混合、自发辐射以及共振辐射囚禁等过程处于同一数量级时，既不能套用 LTE 玻尔兹曼公式，也不能简化为纯日冕公式，必须联立各能级的粒子数平衡方程组：

$$
\frac{\mathrm{d}\mathbf{n}}{\mathrm{d}t} = \mathbf{M}(T_{\mathrm{e}}, n_{\mathrm{e}}, \boldsymbol{\beta}, \dots)\,\mathbf{n} + \mathbf{s}
$$

   在准稳态（Quasi-Steady-State, QSS）下求解 $\mathbf{M}\mathbf{n} = \mathbf{0}$ 配合守恒约束。

### 4.1.2 McWhirter 判据与低温氩放电的量级定量检验

判断任意一对能隙为 $\Delta E$ 的能级是否满足碰撞主导（LTE 必要条件），经典工具是 **麦克沃特（McWhirter）判据**（McWhirter 1965；Cristoforetti et al. 2010；Kunze 2009 Eq. 5.56）：

$$
n_{\mathrm{e}} \ge 1.6 \times 10^{18}\,T_{\mathrm{e,K}}^{1/2}\,(\Delta E_{\mathrm{eV}})^3 \quad (\mathrm{m^{-3}})
$$

- **公式来源**：要求电子碰撞退激发速率至少为自发辐射速率的 10 倍（ $n_{\mathrm{e}} k_{ul} \ge 10 A_{ul}$ ），结合范雷格莫特（van Regemorter）半经验有效 Gaunt 因子近似推导得出（McWhirter 1965；Kunze 2009 §5.2）。
- **SI 单位与转换**： $n_{\mathrm{e}}$ 为 $\mathrm{m^{-3}}$ （原文献以 $\mathrm{cm^{-3}}$ 书写时系数为 $1.6\times 10^{12}$ ）； $T_{\mathrm{e,K}}$ 为开尔文电子温度（ $1\,\mathrm{eV} \approx 11604.518\,\mathrm{K}$ ）； $\Delta E_{\mathrm{eV}}$ 为跃迁能隙（ $\mathrm{eV}$ ）。
- **适用条件与近似假设**：仅适用于光学薄、空间均匀、时间稳态的等离子体；它是 LTE 的**必要条件而非充分条件**（若存在强空间梯度或瞬态脉冲，即便满足 McWhirter 判据仍可能严重偏离 LTE）。

现在把典型低温氩放电参数 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ （ $T_{\mathrm{e,K}} \approx 2.90\times 10^{4}\,\mathrm{K}$ ， $T_{\mathrm{e,K}}^{1/2} \approx 170.3$ ）代入 McWhirter 判据，分别检验两个关键能隙：

| 能级对 | 典型能隙 $\Delta E$ （ $\mathrm{eV}$ ） | $(\Delta E)^3$ | McWhirter 最小电子密度 $n_{\mathrm{e,min}}$ （ $\mathrm{m^{-3}}$ ） | 与典型低温氩放电对比 |
|---|---:|---:|---:|---|
| 基态 $3p^6 \leftrightarrow 4s$ | $11.55$ | $1540.8$ | $\approx 4.2 \times 10^{23}$ | 远高于 DCMS（ $10^{16}\text{–}10^{17}$ ）与 HiPIMS 峰值（ $10^{19}$ ） |
| $4s \leftrightarrow 4p$ 光学跃迁 | $1.55$ | $3.724$ | $\approx 1.0 \times 10^{21}$ | 仍高出 DCMS 4–5 个数量级、高出 HiPIMS 2 个数量级 |

结论一目了然：**在 $n_{\mathrm{e}} \sim 10^{16}\text{–}10^{19}\,\mathrm{m^{-3}}$ 的典型低温氩放电（辉光、容性/感性耦合射频放电、直流磁控溅射 DCMS 及高功率脉冲磁控溅射 HiPIMS）中，基态– $4s$ 与 $4s$ – $4p$ 均完全不满足 LTE 条件。** 与此同时，由于氩 $4s$ 壳层包含两个电偶极禁戒的**长寿命亚稳态**（`1s5`、`1s3`）以及因真空紫外自吸收而被大幅延长表观寿命的两个**共振态**（`1s4`、`1s2`）， $4s$ 态布居很容易累积到 $10^{-5}\text{–}10^{-3}\,n_{\mathrm{Ar}}$ 量级，使得两步逐级激发迅速破坏纯日冕平衡。因此，低温氩 OES 物理建模天然需要从工程上简便的“有效玻尔兹曼参数化（M1）”跃升到“约化碰撞–辐射动力学网络（M2）”。

---

## 4.2 M1 有效玻尔兹曼模型与宽波段截断配分函数

既然低温氩放电并不处于 LTE，为什么 ArSpecTwin 的 M1 谱线正演与 200–1100 nm 宽波段全谱模拟器仍保留了玻尔兹曼布居公式？答案在于**模型分层（Model Hierarchy）的工程价值**：在缺少高激发态（如 $5p, 4d, 5d, 6s$ 等 123 个 Ar I 能级或 296 条 Ar II 离子线）完整态分辨碰撞截面表的宽波段范围内，玻尔兹曼权重提供了一个仅含少量可控参数的**有效激发分布参数化（Effective Boltzmann Parameterization）**，可用于快速测试光谱仪数字孪生、线型展宽、自吸收算法以及开展受控的软件反演基准测试。关键在于：**在数学定义与文档契约上，永远不能把它包装成 LTE 证明！**

### 4.2.1 `atomic_m1_spectrum` 的上能级集合归一化与数值稳定化

在核心模块 `src/arspectwin/spectra/lines.py`（第 150–171 行）中，`boltzmann_population` 对给定的上能级集合 $\mathcal{U} = \{u_1, \dots, u_M\}$ 计算归一化相对布居：

$$
p_u(T_{\mathrm{exc}}) = \frac{g_u \exp\!\left(-E_u / T_{\mathrm{exc}}\right)}{\sum_{v \in \mathcal{U}} g_v \exp\!\left(-E_v / T_{\mathrm{exc}}\right)}, \qquad \sum_{u \in \mathcal{U}} p_u = 1
$$

- **公式来源**：有效玻尔兹曼上能级相对权重（`docs/PHYSICS_MODELS.md`；`src/arspectwin/spectra/lines.py::boltzmann_population`）。
- **SI 单位**： $E_u$ 与有效激发温度 $T_{\mathrm{exc}}$ 均以 $\mathrm{eV}$ 计， $g_u$ 无量纲， $p_u$ 无量纲。
- **适用条件与近似假设**：仅在选定上能级集合 $\mathcal{U}$ 内部归一化； $T_{\mathrm{exc}}$ 是表征上能级相对斜率的有效能量尺度，**不等于**电子温度 $T_{\mathrm{e}}$ 或气体温度 $T_{\mathrm{g}}$ 。

在浮点计算实现上，若直接计算 `weights * np.exp(-energy / T_exc)`，当 $E_u \approx 15\,\mathrm{eV}$ 且 $T_{\mathrm{exc}} = 0.02\,\mathrm{eV}$ 时，指数项 $\exp(-750)$ 会直接下溢为 `0.0`，导致 `0.0 / 0.0 = nan`。为此，`lines.py` 第 168–171 行采用标准的 **Log-Sum-Exp 平移稳定技巧**：

```python
log_population = np.log(weights) - energy / excitation_temperature_eV
log_population -= np.max(log_population)
population = np.exp(log_population)
return np.asarray(population / np.sum(population), dtype=np.float64)
```

减去最大值 `np.max(log_population)` 后，最大指数项恒等于 $\exp(0) = 1$ ，彻底杜绝了分子分母同时下溢或上溢的风险。

进一步看 `src/arspectwin/spectra/atomic.py::atomic_m1_line_radiance`（第 78–101 行）：当多条跃迁线共享同一个上能级（例如 `2p6` 同时向下跃迁到 `1s5`（763.5 nm）、`1s4`（800.6 nm）和 `1s2`（922.4 nm））时，代码首先通过集合去重提取唯一的 `upper_level_ids`，仅对去重后的上能级计算 `boltzmann_population`，再乘以用户给定的上能级总柱密度 $N_{\mathrm{upper,tot}} = \sum_{u \in \mathcal{U}} \int n_u\,\mathrm{d}s$ （单位 $\mathrm{m^{-2}}$ ），得到每条跃迁对应的上能级柱密度 $N_u = p_u N_{\mathrm{upper,tot}}$ 。这一去重步骤确保了**共享上能级绝不会被重复计数**，且同源上能级各分支线的能量辐亮度严格满足物理分支比 $I_{ul_1}/I_{ul_2} = (A_{ul_1} \Delta E_{ul_1}) / (A_{ul_2} \Delta E_{ul_2})$ 。

### 4.2.2 宽波段 `boltzmann_neutral_gas` 模式与截断配分函数 $Z_{\mathrm{trunc}}(T_{\mathrm{exc}})$

在 200–1100 nm 宽波段模拟器（`src/arspectwin/simulate/broadband_forward.py`）中，用户通常更习惯输入中性氩气体密度 $n_{\mathrm{Ar}}$ （ $\mathrm{m^{-3}}$ ）和光学视线长度 $L$ （ $\mathrm{m}$ ），而不是抽象的“上能级总柱密度 $N_{\mathrm{upper,tot}}$ ”。为此，`src/arspectwin/simulate/broadband_forward.py::truncated_boltzmann_upper_column_density`（第 584–633 行）定义了基于**截断配分函数（Truncated Partition Function）**的显式映射（`population_mode="boltzmann_neutral_gas"`）：

$$
Z_{\mathrm{trunc}}(T_{\mathrm{exc}}) = g_0 + \sum_{i \in \mathcal{L}_{\mathrm{snap}}} g_i \exp\!\left(-\frac{E_i}{T_{\mathrm{exc}}}\right)
$$

$$
N_{\mathrm{upper,tot}} = n_{\mathrm{Ar}}\,L\,\frac{\sum_{u \in \mathcal{U}_{\mathrm{band}}} g_u \exp\!\left(-E_u / T_{\mathrm{exc}}\right)}{Z_{\mathrm{trunc}}(T_{\mathrm{exc}})}
$$

- **公式来源**：基态参考的有限能级截断玻尔兹曼映射（`docs/PHYSICS_MODELS.md` 层次 1；`src/arspectwin/simulate/broadband_forward.py` 第 584–633 行）。
- **基态统计权重约定**：
  - 对中性 Ar I（基态 $3p^6\,^1S_0$ ， $g_0 = 1, E_0 = 0\,\mathrm{eV}$ ），当 200–1100 nm 光学快照未显式包含基态（因为基态跃迁位于 VUV $\le 106.7\,\mathrm{nm}$ ）时，代码显式置入基态项 $g_0 = 1$ ；
  - 对单电离 Ar II（层次 2 扩展，清单 `data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml`），其基态构型 $3p^5$ 分裂为两个精细结构双重态 $3p^5\,^2P^\circ_{3/2}\,(g=4, E=0\,\mathrm{eV})$ 与 $3p^5\,^2P^\circ_{1/2}\,(g=2, E=0.177493\,\mathrm{eV})$ ，代码通过常量 `AR_II_GROUND_LEVELS` 将二者之和 $4 + 2\exp(-0.177493 / T_{\mathrm{exc,II}})$ 显式计入 $Z_{\mathrm{trunc}}$ 。
- **适用条件、偏差分析与严正边界**：
  1. 在低温有效激发尺度（如 $T_{\mathrm{exc}} \le 1.0\,\mathrm{eV}$ ）下，由于 Ar I 最低激发态在 $11.55\,\mathrm{eV}$ ， $\exp(-11.55/1.0) \approx 9.6\times 10^{-6}$ ，故 $Z_{\mathrm{trunc}} \approx 1.000$ ，省略更高里德伯态引起的配分函数截断误差极小；但在高温假设（例如 $T_{\mathrm{exc}} > 2\text{–}3\,\mathrm{eV}$ ）下，大量未被 200–1100 nm 快照收录的高简并度里德伯态会使真实配分函数发散（需电离势降低截断），此时 $Z_{\mathrm{trunc}}$ 仅代表当前有限快照的归一化分母；
  2. 整个宽波段模拟结果在接口返回值与元数据中均被强制打上 `simulation_assumption_only` 标签，明确声明：**它既不是 LTE 或 Saha 电离平衡证明（Ar II 离子占比 `ar_ii_ion_fraction` 也是独立受控输入），也不能替代下一节的态分辨 CR 动力学求解**。

---

## 4.3 M2 15 态 139 过程约化 CR 网络的物理架构

要真实刻画低温氩 $650\text{–}950\,\mathrm{nm}$ 红–近红外核心诊断波段（ $4p \to 4s$ 跃迁系）的谱线强度关系与物理响应，必须放弃 M1 的单一玻尔兹曼温度假设，转向态分辨的碰撞–辐射网络。ArSpecTwin 的 M2 主线正是围绕一个经过严格来源绑定与哈希校验的 **15 态 139 过程约化中性氩 CR 模型** 构建的。

### 4.3.1 15 个态的精细结构与物理角色

在中性氩（ $Z=18$ ）的基态 $3s^2 3p^6\,^1S_0$ 之上，将一个 $3p$ 电子激发到 $4s$ 或 $4p$ 壳层，会与残留的 $3p^5$ 离子芯（ $J_c = 3/2$ 或 $1/2$ ）按 $jK$ 耦合（Racah 耦合，见第 2 章）分别形成 **4 个 $4s$ 精细能级** 与 **10 个 $4p$ 精细能级**。加上基态储库，总共构成 15 个离散状态。下表依据 `src/arspectwin/kinetics/ngfsrdw_stepwise.py`（第 28–43 行）与 `resonance_4s.py` 列出全部 15 态的精确锚定参数：

| 态分类 | Paschen 记号 | 壳层 | $J$ | 统计权重 $g=2J+1$ | NIST 锚定能级（ $\mathrm{eV}$ ） | 核心物理角色与代表性光学线 |
|---|---|---|---:|---:|---:|---|
| 基态储库（1） | `ground` | $3p^6$ | $0$ | $1$ | $0.00000000$ | 粒子数主储库（ $f_0 \approx 1$ ），所有激发最终源头 |
| $4s$ 亚稳态（2） | `1s5` | $4s$ | $2$ | $5$ | $11.54835442$ | 电偶极禁戒（ $\Delta J = 2$ ），寿命极长，逐级激发第一大供体 |
| | `1s3` | $4s$ | $0$ | $1$ | $11.72316039$ | 电偶极禁戒（ $J=0 \not\to 0$ ），第二亚稳态 |
| $4s$ 共振态（2） | `1s4` | $4s$ | $1$ | $3$ | $11.62359272$ | 允许 VUV 共振回落至基态（ $106.666\,\mathrm{nm}$ ），受辐射囚禁 $\beta_{1\mathrm{s}4}$ 调控 |
| | `1s2` | $4s$ | $1$ | $3$ | $11.82807116$ | 允许 VUV 共振回落至基态（ $104.822\,\mathrm{nm}$ ），受辐射囚禁 $\beta_{1\mathrm{s}2}$ 调控 |
| $4p$ 发光态（10） | `2p10` | $4p$ | $1$ | $3$ | $12.90701530$ | 最低 $4p$ 态，辐射 $912.3/965.8\,\mathrm{nm}$ |
| | `2p9` | $4p$ | $3$ | $7$ | $13.07571571$ | 仅能跃迁至 `1s5`，发射最著名强线 **$811.5311\,\mathrm{nm}$**（对亚稳态极敏感） |
| | `2p8` | $4p$ | $2$ | $5$ | $13.09487256$ | 发射 $801.5/842.5\,\mathrm{nm}$ |
| | `2p7` | $4p$ | $1$ | $3$ | $13.15314387$ | 发射 $772.4/810.4/866.8\,\mathrm{nm}$ |
| | `2p6` | $4p$ | $2$ | $5$ | $13.17177770$ | 发射 $763.5/800.6/922.4\,\mathrm{nm}$ |
| | `2p5` | $4p$ | $0$ | $1$ | $13.27303810$ | 发射 **$751.4652\,\mathrm{nm}$**（ $\to 1\mathrm{s}4$ ，本章 §4.5 缺项诊断核心） |
| | `2p4` | $4p$ | $1$ | $3$ | $13.28263902$ | 发射 $714.7/747.1/794.8/852.1\,\mathrm{nm}$ |
| | `2p3` | $4p$ | $2$ | $5$ | $13.30222747$ | 发射 $706.7/738.4/840.8\,\mathrm{nm}$ |
| | `2p2` | $4p$ | $1$ | $3$ | $13.32785705$ | 发射 $696.5/727.3/772.4/826.5\,\mathrm{nm}$ |
| | `2p1` | $4p$ | $0$ | $1$ | $13.47988682$ | 发射 **$750.3869\,\mathrm{nm}$**（ $\to 1\mathrm{s}2$ ，基态直接激发主导的经典测温参考线） |

在工程架构上，ArSpecTwin 针对两类动力学入口分别建立了严格的类型化拓扑：
- **外部 $E/N$ 速率快照路径**（`configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml` 与 `src/arspectwin/kinetics/reduced.py`）：通过 Pydantic 模型 `ReducedCRTopology` 将上述 15 个态（1 个 `ground_reservoir` + 4 个 `4s` + 10 个 `4p`）与原子快照文件哈希 `atomic_snapshot_sha256` 强绑定，并通过 8 组显式开关 `process_controls`（如 `electron_ground_to_4s`、`electron_4s_to_4p`、`effective_4s_to_ground`、`radiative_4p_to_4s`、`ionization_open_loss`）控制哪些物理过程允许入矩阵；特别地，当某过程 `to_state is None`（例如开启了 `ionization_open_loss`）时，`simulate_reduced_cr`（第 266–267 行）直接抛出 `ValueError("open loss requires an explicit source/ion closure model")`，绝不允许闭合中性求解器悄悄泄漏原子数。
- **麦克斯韦参考温度节点路径**（`src/arspectwin/kinetics/temperature_node.py`）：以 `assemble_maxwellian_network` 为底座，依次叠加 `add_resonance_losses`、`add_stepwise_pairs` 与 `add_4s_mixing_pairs`，在严格完整模式下精确装配出 139 个注册过程。

### 4.3.2 139 过程的精确分类账本

把上述 15 态之间的所有微观动力学过程按物理家族清点一遍，恰好得到如下严丝合缝的 **139 过程精确账本**（对应 `tests/test_l1_real_data.py` 与 `docs/project_status.zh.md` 的核心断言）：

| 过程家族 | 物理机制 | 单向通道数 | 双向/总过程数 | 一阶过程率表达式（ $\mathrm{s^{-1}}$ ） | 主要数据来源与状态 |
|---|---|---:|---:|---|---|
| 1. 基态电子碰撞 | $\mathrm{ground} \leftrightarrow 4s, 4p$ | $14$ | **$28$** | $n_{\mathrm{e}} k_{0i}$ 与 $n_{\mathrm{e}} k_{i0}$ | LXCat Puech 精细网格麦克斯韦参考 + 详细平衡 |
| 2. 光学自发辐射 | $4p \to 4s$ | $29$ | **$29$** | $A_{ul}$ | 绑定 NIST ASD v5.12 跃迁快照（650–950 nm 窗口外延完整 $4p\to 4s$ 支路） |
| 3. VUV 共振净回落 | $1\mathrm{s}4, 1\mathrm{s}2 \to \mathrm{ground}$ | $2$ | **$2$** | $\beta_{1\mathrm{s}4} A_{1\mathrm{s}4,0}$ 与 $\beta_{1\mathrm{s}2} A_{1\mathrm{s}2,0}$ | NIST 同源原始字节提取 VUV 106.7/104.8 nm + 外给 $\beta$ |
| 4. 逐级电子碰撞 | $4s \leftrightarrow 4p$ | $34$ | **$68$** | $n_{\mathrm{e}} k_{sp}$ 与 $n_{\mathrm{e}} k_{ps}$ | LXCat NGFSRDW v0.2.0（仅 34/40 满足阈值覆盖）+ 详细平衡 |
| 5. $4s$ 态间混合碰撞 | $4s_a \leftrightarrow 4s_b$ | $\binom{4}{2}=6$ | **$12$** | $n_{\mathrm{e}} k_{ab}$ 与 $n_{\mathrm{e}} k_{ba}$ | LXCat NGFSRDW v0.2.0 全部 6 对 $4s$ 精细结构跃迁 + 详细平衡 |
| **合计** | — | — | **$139$** | — | `temperature_node.py` 严格模式断言 `len(active) == 139` |

![图 4.1 Ar I 15 态 139 过程约化碰撞–辐射（CR）拓扑与 4s 亚稳/共振态动力学](./figures/png/tb04_ar_4s4p_cr_topology.png)

### 4.3.3 为什么经由 $4s$ 亚稳态的两步逐级激发往往压倒基态直接激发？

这是低温惰性气体等离子体光谱物理中最核心的动力学机制，也是为什么 M1 玻尔兹曼模型或纯日冕模型在低温氩中频频失效的根本原因。我们可以用一个简洁的量级比较把背后的物理机制看得一清二楚。

考虑 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ 、 $n_{\mathrm{e}} = 10^{16}\text{–}10^{18}\,\mathrm{m^{-3}}$ 的典型低温氩放电，比较向某个 $4p$ 能级（例如发射 $811.5311\,\mathrm{nm}$ 的 `2p9`）注入粒子的两条竞争途径：
- **路径 A（基态直接激发）**： $\mathrm{ground} \xrightarrow{k_{0\to 4p}} 4p$ ，归一化通量 $F_{\mathrm{dir}} = n_{\mathrm{e}} k_{0\to 4p} f_0 \approx n_{\mathrm{e}} k_{0\to 4p}$ ；
- **路径 B（亚稳态两步逐级激发）**： $\mathrm{ground} \to 4s \xrightarrow{k_{4s\to 4p}} 4p$ ，归一化通量 $F_{\mathrm{step}} = n_{\mathrm{e}} k_{4s\to 4p} f_{4s}$ 。

两者之比为：

$$
\frac{F_{\mathrm{step}}}{F_{\mathrm{dir}}} = \frac{k_{4s\to 4p}}{k_{0\to 4p}} \cdot f_{4s}
$$

虽然亚稳态只占总氩原子数的极小份额（通常 $f_{4s} \sim 10^{-5}\text{–}10^{-3}$ ），但速率系数之比 $k_{4s\to 4p} / k_{0\to 4p}$ 却被**双重物理杠杆**放大了 **4 到 6 个数量级**：

1. **指数阈值杠杆（Boltzmann 尾因子）**：基态到 `2p9` 的激发阈能高达 $\Delta E_{0\to 2\mathrm{p}9} \approx 13.08\,\mathrm{eV}$ ，在 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ 下，只有位于麦克斯韦分布遥远高能尾部的电子能够越过门槛： $\exp(-13.08 / 2.5) \approx 5.3\times 10^{-3}$ ；若在 $T_{\mathrm{e}} = 1.5\,\mathrm{eV}$ 下更骤降至 $\exp(-13.08/1.5) \approx 1.6\times 10^{-4}$ ！反观 `1s5` 到 `2p9` 的逐级激发阈能仅有 $\Delta E_{1\mathrm{s}5 \to 2\mathrm{p}9} \approx 1.53\,\mathrm{eV}$ ，处于 EEDF 主体峰区： $\exp(-1.53 / 2.5) \approx 0.54$ ，仅阈值指数一项就拉开 $10^2\text{–}10^3$ 倍差距！
2. **量子散射截面杠杆（偶极允许 vs. 禁戒/弱耦合）**： $4s \to 4p$ 是典型的单电子电偶极允许跃迁（ $\Delta \ell = +1$ ），对应极高的振子强度，其峰值电子碰撞截面可达 $10^{-19}\text{–}10^{-18}\,\mathrm{m^2}$ 量级；而基态 $3p^6 \to 3p^5 4p$ 是同宇称（电偶极禁戒）跃迁，峰值截面仅为 $10^{-22}\text{–}10^{-21}\,\mathrm{m^2}$ 量级，又拉开 $10^2\text{–}10^3$ 倍差距！

两项杠杆相乘，使得 $k_{4s\to 4p} / k_{0\to 4p} \sim 10^4\text{–}10^6$ ！因此，只要亚稳态布居分数累积到 $f_{1\mathrm{s}5} \sim 10^{-5}\text{–}10^{-4}$ ，两步逐级通量就足以与基态直接通量分庭抗礼甚至占据绝对主导。

**仓库实测数据印证（态分辨的巨大差异）**：查阅 `docs/m2/m2_751_donor_budget.zh.md` 记录的 139 过程稳态供体归账（ $T_{\mathrm{e}} = 2.5\,\mathrm{eV}, n_{\mathrm{e}} = 10^{16}\,\mathrm{m^{-3}}, \beta_{1\mathrm{s}4} = 0.01, \beta_{1\mathrm{s}2} = 0.1$ ）：
- 对 **$811.5311\,\mathrm{nm}$ 的上能级 `2p9`**（与 `1s5` 强偶极耦合），逐级供给占全部模型供给的 **$55.63\%$**（`zero_onset`）和 **$47.53\%$**（`clipped_table`），主供体正是 `1s5`；
- 相比之下，对 **$751.4652\,\mathrm{nm}$ 的上能级 `2p5`**（在尚未纳入缺失通道 `1s4 → 2p5` 的当前 34 通道模型中），已纳入的逐级供给仅占 **$0.86\%\text{–}1.37\%$**（其中 `1s5` 占已纳入逐级的 $91\%\text{–}92\%$ ），其余 $98.6\%\text{–}99.1\%$ 来自基态直接激发！

这组鲜明对比说明：**绝不能把某一条谱线（如 811 nm）的逐级激发主导结论笼统地外推到所有 $4p \to 4s$ 谱线（如 750 nm、751 nm）**——正是不同 $4p$ 能级对基态直接通道与 $4s$ 逐级通道敏感性的显著分化，才构成了多谱线 CR 诊断同时反演 $T_{\mathrm{e}}$ 、 $n_{\mathrm{e}}$ 与 $4s$ 动力学状态的物理基础。

---

## 4.4 共振辐射囚禁与逃逸因子 $\beta_{1\mathrm{s}4}, \beta_{1\mathrm{s}2}$

在 4 个 $4s$ 能级中，`1s5`（ $J=2$ ）和 `1s3`（ $J=0$ ）由于角动量选择定则禁止电偶极辐射回落到基态（ $J=0$ ），其自发辐射寿命长达数十秒，是真正的亚稳态；而 `1s4`（ $J=1$ ）和 `1s2`（ $J=1$ ）允许向基态发射极强的真空紫外（VUV）共振光子（分别位于真空波长 $106.666\,\mathrm{nm}$ 与 $104.822\,\mathrm{nm}$ ），其爱因斯坦系数 $A_{ul}$ 高达 $10^8\,\mathrm{s^{-1}}$ 量级，真空中的自然寿命仅数纳秒。

### 4.4.1 共振辐射囚禁与 Holstein 逃逸因子的物理直觉

按理说，寿命仅数纳秒的共振态布居应该微乎其微。然而在实际气体放电中，基态中性氩原子密度高达 $n_0 \sim 10^{20}\text{–}10^{23}\,\mathrm{m^{-3}}$ 。当一个 `1s4` 或 `1s2` 原子向基态发射出共振光子后，该光子在飞出等离子体之前极易被沿途的基态氩原子再次吸收，把另一个基态原子重新激发到共振态——这一“发射–再吸收–再发射”的多次散射循环被称为**共振辐射囚禁（Resonance Radiation Trapping / Imprisonment）**。

荷尔斯泰因（Holstein 1947, 1951）通过求解一维平板与无限长圆柱几何中的积分–微分输运方程，证明在基模衰减近似下，辐射囚禁对共振态净粒子数损失的宏观效应可以等效为把真空爱因斯坦系数 $A_{ul}$ 乘以一个无量纲的**逃逸因子（Escape Factor）** $\beta \in (0, 1]$ ：

$$
A_{\mathrm{eff}} = \beta\,A_{ul}
$$

- **公式来源**：Holstein 辐射囚禁基模理论（Holstein 1947 *Phys. Rev.* 72, 1212；Holstein 1951 *Phys. Rev.* 83, 1159；Lieberman & Lichtenberg 2005 §8.3）。
- **渐近标度直觉**（仅作物理量级理解，设特征几何半径为 $R$ 、线心光学厚度为 $\tau_0 = k_0 R \gg 1$ ）：
  - **纯多普勒展宽主导（低气压）**：由于高斯翼衰减极快，光子只能靠频移到吸收线芯之外逃逸，圆柱几何下的渐近标度为 $\beta_{\mathrm{D}} \approx \frac{1.60}{k_0 R \sqrt{\pi \ln(k_0 R)}}$ ；
  - **碰撞/洛伦兹展宽主导（较高气压）**：洛伦兹远翼按 $(\Delta \lambda)^{-2}$ 缓慢衰减，为光子打开了宽广的逃逸窗口，渐近标度变为 $\beta_{\mathrm{L}} \approx \frac{1.115}{\sqrt{\pi k_0 R}}$ （在 $k_0 R \sim 10^4$ 时，逃逸因子可小至 $10^{-3}\text{–}10^{-2}$ ，将共振态有效寿命拉长 2–3 个数量级，使其扮演“准亚稳态”角色！）。
- **适用条件与近似假设**：Holstein 解析公式严格依赖于完全频率重分布（Complete Frequency Redistribution, CFR）、空间均匀吸收体以及理想平板/圆柱边界几何；在复杂三维腔室（如磁控溅射非均匀靶面与基片区）中，不存在普适的解析闭式解。

### 4.4.2 源码解剖与红线辨析：`resonance_4s.py` 与 $\beta \neq \tau$

正因为逃逸因子强烈依赖具体的放电腔室几何、气温分布与气压，ArSpecTwin 在 `src/arspectwin/kinetics/resonance_4s.py` 中采取了极为克制的**显式假设契约**：

1. **严格的 $4s$ 四重态分类**（`classify_4s_levels`，第 21–36 行）：验证快照中恰好存在 4 个 `.4s` 能级，其 $J$ 值排序为 `["0", "1", "1", "2"]` 且统计权重满足 $g = 2J + 1$ ；自动将 $J = 1$ 标记为 `"resonance"`，将 $J \in \{0, 2\}$ 标记为 `"metastable"`。
2. **VUV 损失支路与可见/近红外观察快照物理隔离**（`extract_resonance_snapshot`，第 79–164 行）：验证原始 NIST 文件 SHA-256 与冻结原子快照一致后，专门从 `obs_wl_vac(nm)` 列提取 $104.0\text{–}107.0\,\mathrm{nm}$ 真空紫外共振跃迁（基态 $3s^2 3p^6\,^1S_0, J=0, g=1, E=0$ ），形成独立的真空介质共振快照，绝不污染空气波长的可见–近红外观察线表。
3. **拒绝隐式默认 $\beta$ 与明确定义数学边界**（`add_resonance_losses`，第 167–218 行）：
   - 调用者**必须**为两个共振态显式传入有限实数 $\beta \in [0, 1]$ （`escape_factors: dict[str, float]`），且严禁为亚稳态编造 E1 辐射衰减常数；
   - 将有效速率 $\beta A_{ul}$ 作为 `4s_resonance_ground_radiation` 过程写回基态 `ar-i-ground`，保持总原子数严格守恒；
   - **$\beta = 1$ 与 $\beta = 0$ 的含义界定**：文档字符串明确指出，`beta = 1` 是强加的光学薄逃逸极限；而 `beta = 0` 只是人为关闭共振净辐射损失的**数学对比边界**（在物理上不可能有绝对零逃逸的有限腔室），绝非求解出来的辐射囚禁模型。
4. **不可逾越的概念红线： $\beta$ 不是视线光学厚度 $\tau$ ！**
   在 `docs/PHYSICS_MODELS.md` 的 L3 契约中反复强调：**逃逸因子 $\beta_{1\mathrm{s}4}, \beta_{1\mathrm{s}2}$ 是动力学速率方程中对 VUV 104.8/106.7 nm 过程速率的全局有效修正，它不能替代、也不等于视线辐射传输方程 `src/arspectwin/spectra/transfer.py::propagate_uniform_slab_on_grid` 中针对 650–950 nm 可见/近红外 $4p \to 4s$ 谱线的波长分辨自吸收光学厚度 $\tau(\lambda)$ ！** 前者作用于动力学求解（决定各能级布居 $n_u$ ），后者作用于光子沿观测视线的出射输运（决定给定布居下观测到的线型凹陷与峰强衰减，详见第 7 章）。

---

## 4.5 真实科研中的数据缺项与契约治理：34/40、751 nm 与防绕过审查

在理想化的教材习题里，所有物理数据总是“完整、自洽且已给定”。但真实的前沿科研软件面对的恰恰是**不完整、跨来源冲突、带有使用许可限制的原始数据库**。ArSpecTwin 在 M2 约化 CR 建设过程中遇到的 34/40 逐级覆盖缺项与 751 nm 候选 BSR 数据隔离事件，是“科研软件如何诚实处理未知物理量”的绝佳活教材。

### 4.5.1 为什么逐级通道只有 34 对，而不是 $4 \times 10 = 40$ 对？

从组合数学上看，4 个 $4s$ 能级向 10 个 $4p$ 能级的电子碰撞激发共有 $4 \times 10 = 40$ 个物理状态对（注意：电子碰撞激发不限于电偶极选择定则，包括电子交换诱导的自旋翻转与四极跃迁，因此 `stepwise_4s4p.py::stepwise_pair_inventory` 明确列出全部 40 对）。

然而，当项目按清单 `data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml` 从 LXCat NGFSRDW 数据库导出原始理论截面并执行严格映射校验（`tests/test_l1_real_data.py` 第 51–69 行）时，发生了两级筛选：
1. 原始导出共含 $10 + 10 + 10 + 9 = 39$ 条记录（`1s3` 组仅含 9 条）；
2. 在这 39 条记录中，依据 §3.3.1 的严格阈值覆盖门禁（`threshold_interval_supported = bool(energy[0] <= threshold)`），**仅有 34 条在原始表中完整覆盖了名义阈值起点**，其余 5 条的首采样点严格高于名义阈值（再加上缺失的 1 条，共计 6 对缺项）。

按照科研软件的常见坏习惯，工程师往往会“顺手把缺的 6 对填 0，或者外推一下凑够 40 对”。ArSpecTwin 坚决拒绝了这两种粉饰太平的做法：**在 `stepwise_4s4p.py::validate_stepwise_coefficients` 中，程序明确报告缺失状态对，绝不用零速率冒充已知物理零值**；在冻结的 139 过程基线中，严格如实声明其仅包含 34 对已覆盖的逐级通道。

### 4.5.2 真实科研案例解剖：751 nm 缺项通道与 BSR 过程 62339 的隔离诊断

上述 6 个缺项中最受关注的是 **`1s4 → 2p5`**，因为 `2p5` 正是著名诊断线 **$751.4652\,\mathrm{nm}$**（`2p5 → 1s4`）的上能级！研究团队对该缺项展开了三步层层递进的隔离诊断（完整实证见 `docs/m2/m2_751_donor_budget.zh.md`、`docs/m2/m2_751_covered_rate.zh.md` 与 `docs/m2/m2_bsr_energy_alignment.zh.md`）：

1. **第一步：原 NGFSRDW 表的拒绝原因与覆盖区间量级诊断**
   - 原始 NGFSRDW 表（31 个点）覆盖 $1.650\text{–}1000\,\mathrm{eV}$ ，导出名义阈值为 $1.649\,\mathrm{eV}$ ，本地 NIST 原子能级差为 $1.64944538\,\mathrm{eV}$ 。因为首采样点 $1.650\,\mathrm{eV} > 1.649\,\mathrm{eV}$ ，存在 $0.001\,\mathrm{eV}$ 的未覆盖近阈值缺口，生产平均器 `average_ngfsrdw_maxwellian` 按规章六次全部拒绝该表。
   - 在不改变生产规则的前提下，团队编写了独立的**覆盖区间诊断**（`covered_interval_diagnostic`，标记 `eligible_for_temperature_rate_selection = false`），仅对原表已有区间 $[1.650, 1000]\,\mathrm{eV}$ 积分，测得 $T_{\mathrm{e}} = 2.25/2.50/2.75\,\mathrm{eV}$ 下的部分贡献为 **$1.310\text{–}1.428\times 10^{-13}\,\mathrm{m^3\,s^{-1}}$**。将其代入固定保存的 `1s4` 布居换算流量，发现这一单条缺项通道的贡献就相当于当前全部已纳入逐级供给的 **$0.82\text{–}1.36$ 倍**（占全部模型供给的 $1.09\%\text{–}1.19\%$ ）！这定量证明了该缺项绝非可忽略小量，值得优先寻找替代数据源。
2. **第二步：引入候选 BSR 过程 62339 却遭遇“三套能量体系分歧”**
   - 团队从 LXCat 取得基于 B-样条 R-矩阵（B-Spline R-Matrix, BSR；Zatsarinny, Wang & Bartschat 2014 *Phys. Rev. A* 89, 022706）的候选过程 62339。然而仔细核对元数据后，发现了令人警醒的**三套互不相等的能量体系**：

| 能量描述体系 | 初态 `1s4`（ $\mathrm{eV}$ ） | 末态 `2p5`（ $\mathrm{eV}$ ） | 激发能隙 $\Delta E$ （ $\mathrm{eV}$ ） |
|---|---:|---:|---:|
| 本地绑定 NIST 原子快照 | $11.62359272$ | $13.27303810$ | $1.64944538$ |
| LXCat 2016 组官方显示值 | $11.624$ | $13.396$ | $1.772$ |
| 2014 原论文表 I 理论列 | $11.794$ | $13.326$ | $1.532$ |

   - 更致命的是：核对同初态 `1s4` 的全部 10 条 $4p$ 通道后发现，“LXCat 数据库能隙 $-$ 本地 NIST 能隙”的偏差并非恒定偏移，而是在 **$0.1137\text{–}0.1666\,\mathrm{eV}$ 之间随末态变化**；同时原 BSR 截面表首采样点 $1.771330\,\mathrm{eV}$ 仍高于本地能隙 $1.64944538\,\mathrm{eV}$ 。
3. **第三步：科学克制——继续隔离，绝不“自动平移凑数”**
   - 在未获得数据提供方关于能量约定和近阈值转换规则的明确说明之前，若强行把 BSR 截面按常数平移到 NIST 阈值并塞入主网，将破坏详细平衡自洽性且引入不可控的人为误差。因此，ArSpecTwin 决定将 BSR 候选数据**永久保持在隔离状态**，直至外部依据到位并通过人工审查。

### 4.5.3 `coverage_mode` 双契约与防绕过审查加固案例

为了在工程层面同时支持“冻结 139 过程严守基线”与“诚实报告缺项的实验性子集探索”，`src/arspectwin/kinetics/temperature_rate_bundle.py` 与 `temperature_node.py` 设计了 `CoverageMode = Literal["strict", "report_missing"]` 双模式契约：

- **`coverage_mode = "strict"`**：死守冻结的 **14 基态 + 34 逐级 + 6 混合 = 54 组配对速率**（对应 139 个激活过程、0 个禁用过程），要求 `missing_pairs == ()` 且禁止自定义 `expected_stepwise_pairs`。
- **`coverage_mode = "report_missing"`**：允许传入显式子集（默认对照完整 40 对物理清单 `stepwise_pair_inventory(atomic)`，也可指定 `expected_stepwise_pairs`），如实收集并暴露所有未覆盖状态对为 `tuple[MissingPair, ...]`；同时设定一条不可退让的物理底线——**绝不允许缺少任何基态激发通道**（`any(pair.family == "ground" for pair in selection.missing_pairs)` 直接拒装配），且任何缺失通道都不会被静默填充为零速率。

**真实审查加固案例（防止绕过工厂伪造空 `missing_pairs`）**：
细读 `TemperatureRateSelection`（`temperature_rate_bundle.py` 第 204–216 行），它是一个普通的冻结 `@dataclass`：

```python
@dataclass(frozen=True)
class TemperatureRateSelection:
    electron_temperature_eV: float
    onset_policy: OnsetPolicy
    ground: tuple[GroundExcitationCoefficient, ...]
    stepwise: tuple[StepwiseExcitationCoefficient, ...]
    mixing: tuple[MixingCoefficient, ...]
    coverage_mode: CoverageMode = "strict"
    missing_pairs: tuple[MissingPair, ...] = ()
    coverage_basis: Literal["frozen_14_34_6", "declared_stepwise", "full_physical"] = (
        "frozen_14_34_6"
    )
    expected_stepwise_pairs: tuple[tuple[str, str], ...] = ()
```

在代码审查中出现了一个尖锐的攻击场景：虽然通过工厂函数 `select_rate_records(...)` 创建的 `TemperatureRateSelection` 一定诚实计算了 `missing_pairs`，但如果有调用者（或测试脚本/上游自动化流程）直接绕过工厂函数，手工实例化 `TemperatureRateSelection(..., stepwise=subset_of_10, coverage_mode="report_missing", missing_pairs=())`，把缺项列表伪造为空元组 `()` 传给装配函数 `assemble_temperature_node_with_coverage`，或者通过 `dataclasses.replace(selected, stepwise=selected.stepwise[:-1])` 偷偷删掉一条通道却保留旧的 `missing_pairs=()`（正如 `tests/test_temperature_node.py` 第 42–43 行构造的回归测试那样），会发生什么？

为此，研发团队在 `temperature_rate_bundle.py` 中抽出了独立的无状态重算函数 `recompute_missing_pairs(atomic, selection)`（第 219–262 行），并在 `temperature_node.py::assemble_temperature_node_with_coverage`（第 74–76 行）加上了一道不可绕过的二次复验闸门：

```python
actual_missing = recompute_missing_pairs(atomic, selection)
if actual_missing != selection.missing_pairs:
    raise ValueError("selection missing-pair coverage does not match atomic inventory")
```

这一加固设计的精髓在于**“不轻信传入的数据载体声明，而是从权威事实源（`atomic` 快照）与实际载荷独立重算覆盖率”**。即便调用方绕过工厂或用 `replace` 篡改了对象字段，只要声称的 `missing_pairs` 与实际传入的 `ground / stepwise / mixing` 清单有一丝出入，装配器就会当场拒绝构造速率矩阵！

---

## 4.6 约化 CR 模型的物理适用边界声明

科学建模的严谨性不仅体现在“模型包含了什么”，更体现在**清清楚楚地划定“模型没有包含什么”**。对照 `docs/project_status.zh.md` 与 `src/arspectwin/kinetics/reduced.py`，当前 15 态 139 过程约化 CR 模型的物理适用边界明确如下：

1. **不联立电离–复合平衡与离子态**：模型仅闭合在中性 Ar I 的 15 个态内（ $\sum_{i=0}^{14} f_i = 1$ ），不包含电离损失（ $n_e k_{\mathrm{ion}}$ ）、三体/辐射复合回填，也不包含 Ar II 激发态动力学。虽然 `configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml` 预留了 `ionization_open_loss` 开关，但闭合求解器在无显式离子源汇闭合模型时强制拒绝开启它。因此，在强电离工况（如 HiPIMS 峰值脉冲，电离度达 $5\%\text{–}30\%$ ）下，必须明确区分层次 2 宽波段参数化模拟（`simulation_assumption_only`）与本 15 态中性 CR 模型。
2. **不自洽求解壁面扩散与重粒子猝灭**：在低气压小腔室中，亚稳态 `1s5`、`1s3` 向腔室壁面的扩散去激发以及高气压下的 Ar–Ar 两体/三体缔合猝灭（形成 $\mathrm{Ar} _ 2^\ast$ 准分子）可能成为亚稳态的重要损失通道。在当前 139 过程麦克斯韦节点中未隐式注入壁面损失率；而在通用 `reduced.py` 入口中，已通过 `effective_relaxation_snapshot` 预留了显式定向回落至 `ar-i-ground` 的契约接口，供后续接入腔室几何模型时显式提供。
3. **不含更高激发态的辐射级联（ $5p, 3d, 5s \to 4p$ ）**：15 态网络在 $4p$ 壳层处截断，未纳入来自 $3d/5s/5p$ 等更高能级的向下自发辐射级联贡献。在高 $T_{\mathrm{e}}$ （如 $T_{\mathrm{e}} > 4\,\mathrm{eV}$ ）下，高能级级联对部分 $4p$ 态（尤其是 `2p10` 等低能 $4p$ 态）的贡献可能变得不可忽略。
4. **不含自洽多线辐射输运**：如 §4.4.2 所述，共振态仅使用外给标量逃逸因子 $\beta_{1\mathrm{s}4}, \beta_{1\mathrm{s}2}$ ，且 $4p \to 4s$ 跃迁在 CR 矩阵内部默认光学薄（自吸收在观测视线端另行显式建模，详见第 7 章）。

上述四条边界**是模型刻意界定的物理适用范围，而非软件缺陷**。在一切基于本模型的反演或灵敏度分析报告中，必须将结果限定在“15 态 139 过程条件模型”框架下解释。

---

## 4.7 动手实验：`lab04_cr_topology_and_coverage.py`

配套脚本 [lab04_cr_topology_and_coverage.py](./labs/lab04_cr_topology_and_coverage.py) 完全基于仓库公开配置文件与纯内存合成原子快照，不依赖受限 LXCat 原始文件，即可端到端复现本章的核心物理计算与工程防御机制。

在项目根目录激活 `.venv` 后运行：

```powershell
.venv/Scripts/python.exe docs/textbook/labs/lab04_cr_topology_and_coverage.py
```

**实验任务与观察要点**：

1. **McWhirter 判据量级表生成**：在 $T_{\mathrm{e}} \in [0.5, 5.0]\,\mathrm{eV}$ 范围内计算 Ar I 基态– $4s$ 、 $4s$ – $4p$ 与高里德伯相邻态的 LTE 临界电子密度，直观定位 DCMS、ICP 与 HiPIMS 各自所处的物理域；
2. **M1 截断配分函数与上能级布居敏感性**：在 $T_{\mathrm{exc}} \in [0.4, 3.0]\,\mathrm{eV}$ 区间计算 Ar I 与 Ar II 的截断配分函数 $Z_{\mathrm{trunc}}(T_{\mathrm{exc}})$ 及其对高能级纳入范围的依赖，验证 `boltzmann_population` 在极低 $T_{\mathrm{exc}} = 0.02\,\mathrm{eV}$ 下依然无下溢；
3. **15 态拓扑加载与守恒防线测试**：读取真实配置文件 `configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml`，打印 15 个态的角色与 8 组 `process_controls` 默认开关状态，并触发 `ionization_open_loss` 开启时的开放损失拦截异常；
4. **`recompute_missing_pairs` 防绕过演练**：构造一个刻意伪造 `missing_pairs=()` 的不完整 `TemperatureRateSelection`，传入 `assemble_temperature_node_with_coverage`，亲眼验证二次独立重算闸门如何当场抛出 `ValueError` 并拒绝构造有缺陷的 CR 矩阵。

---

## 4.8 习题与思考题

1. **McWhirter 判据边界计算**：对于氩原子高激发态（例如主量子数 $n = 6 \to 7$ ，能隙 $\Delta E \approx 0.18\,\mathrm{eV}$ ），计算在 $T_{\mathrm{e}} = 1.5\,\mathrm{eV}$ 下满足 McWhirter 判据所需的最小电子密度 $n_{\mathrm{e,min}}$ 。结合 §4.1.2 的计算结果，解释为什么在 $n_{\mathrm{e}} = 10^{19}\,\mathrm{m^{-3}}$ 的 HiPIMS 峰值脉冲中，Ar I 往往处于**部分局域热平衡（pLTE）**而非完全 LTE？
2. **分支比与共享上能级检验**：在 M1 模型下，假设选定两条共享上能级 `2p6`（ $E_u = 13.17177770\,\mathrm{eV}$ ）的跃迁线： $\lambda_1 = 763.5106\,\mathrm{nm}$ （ $A_1 = 2.45\times 10^7\,\mathrm{s^{-1}}$ ）与 $\lambda_2 = 800.6157\,\mathrm{nm}$ （ $A_2 = 4.90\times 10^6\,\mathrm{s^{-1}}$ ）。证明无论 $T_{\mathrm{exc}}$ 取何值、也无论采用 M1 玻尔兹曼模型还是 M2 完整 CR 模型，只要处于光学薄极限，这两条谱线的能量辐亮度之比 $I_1 / I_2$ 恒为常数，并计算该常数（精确至三位有效数字）。如果实验上测得该比值明显偏离理论分支比，最可能指向什么物理机制？
3. **两步逐级激发的临界亚稳态密度**：设在 $T_{\mathrm{e}} = 2.0\,\mathrm{eV}$ 下，基态激发到 `2p9` 的速率系数为 $k_{0\to 2\mathrm{p}9} \approx 2.0\times 10^{-18}\,\mathrm{m^3\,s^{-1}}$ ，而 `1s5` 到 `2p9` 的逐级速率系数为 $k_{1\mathrm{s}5 \to 2\mathrm{p}9} \approx 4.0\times 10^{-13}\,\mathrm{m^3\,s^{-1}}$ 。计算使逐级通量恰好等于基态直接通量所需的临界亚稳态分数 $f_{1\mathrm{s}5}^\ast$ 。若中性气体密度 $n_{\mathrm{Ar}} = 1.0\times 10^{20}\,\mathrm{m^{-3}}$ ，对应的亚稳态绝对密度 $n_{1\mathrm{s}5}^\ast$ 是多少？
4. **共振辐射囚禁量级估算**：在 $T_{\mathrm{g}} = 400\,\mathrm{K}$ 、 $n_{\mathrm{Ar}} = 1.0\times 10^{20}\,\mathrm{m^{-3}}$ 、特征腔室半径 $R = 0.05\,\mathrm{m}$ 条件下，已知 Ar I 共振线 $104.822\,\mathrm{nm}$ （`1s2 → ground`, $g_u = 3, g_l = 1, A_{ul} \approx 5.1\times 10^8\,\mathrm{s^{-1}}$ ）的纯多普勒线心吸收系数为 $k_0 = \frac{\lambda_0^3}{8\pi} \frac{g_u}{g_l} A_{ul} n_0 \sqrt{\frac{m_{\mathrm{Ar}}}{2\pi k_{\mathrm{B}} T_{\mathrm{g}}}}$ 。试计算无量纲光学厚度 $k_0 R$ 与 Holstein 多普勒逃逸因子 $\beta_{\mathrm{D}}$ 的量级，并求共振态 `1s2` 被囚禁后的等效辐射寿命 $\tau_{\mathrm{eff}} = (\beta_{\mathrm{D}} A_{ul})^{-1}$ 。
5. **751 nm 缺项的非线性反馈分析**：在 §4.5.2 中，固定保存布居下的覆盖区间诊断表明 `1s4 → 2p5` 的流量约占 `2p5` 全部已建模供给的 $1.1\%$ 。为什么 `docs/m2/m2_751_covered_rate.zh.md` 反复警告“不能直接宣称加入该通道后 751 nm 谱线强度一定精确增加 $1.1\%$ ”？请从 15 态速率方程的耦合结构出发，列举至少两条会改变这一线性外推的反馈机制（例如 `1s4` 消耗、超弹性逆过程 `2p5 → 1s4` 以及近阈值缺口贡献）。
6. **契约安全编程题**：阅读 `src/arspectwin/kinetics/temperature_node.py` 第 74–86 行，试分析：如果某研究者希望在 `report_missing` 模式下测试“移除全部 6 对 $4s$ 态间混合碰撞（`mixing = ()`），仅保留 14 基态 + 34 逐级”对 811 nm 谱线的影响，当前代码是否允许这样做？此时 `actual_missing` 将返回多少个 `MissingPair` 对象？如果改作移除 1 条基态激发通道，代码又会如何响应？

---

## 4.9 参考文献

1. Fujimoto, T. (2004). *Plasma Spectroscopy*. Oxford University Press.（第 4–6 章 LTE/pLTE/Corona/CR 四大物理域的系统理论）
2. Kunze, H.-J. (2009). *Introduction to Plasma Spectroscopy*. Springer.（第 5 章碰撞–辐射动力学与 McWhirter 判据、第 3 章光学厚度与自吸收）
3. McWhirter, R. W. P. (1965). Spectral intensities. In R. H. Huddlestone & S. L. Leonard (Eds.), *Plasma Diagnostic Techniques* (pp. 201–264). Academic Press.（McWhirter LTE 必要条件原始推导）
4. Holstein, T. (1947). Imprisonment of resonance radiation in gases. *Physical Review*, 72(12), 1212–1233; Holstein, T. (1951). Imprisonment of resonance radiation in gases. II. *Physical Review*, 83(6), 1159–1168.（共振辐射囚禁与逃逸因子经典理论）
5. van der Mullen, J. A. M. (1990). Excitation equilibria in plasmas; a classification. *Physics Reports*, 191(2–3), 109–220.（pLTE、平衡偏离分类与阶梯激发机制）
6. Zhu, X.-M., & Pu, Y.-K. (2010). Optical emission spectroscopy in low-temperature plasmas containing argon and nitrogen: Determination of the electron temperature and density by the line-ratio method. *Journal of Physics D: Applied Physics*, 43(40), 403001.（低温氩 $4s/4p$ CR 动力学与 750/751/811 nm 线比诊断综述）
7. Zatsarinny, O., Wang, Y., & Bartschat, K. (2014). Electron-impact excitation of argon at intermediate energies. *Physical Review A*, 89(2), 022706.（BSR 理论截面原论文，见 `docs/m2/m2_bsr_energy_alignment.zh.md`）
8. ArSpecTwin 仓库内实证与契约文档：`docs/PHYSICS_MODELS.md`、`docs/project_status.zh.md`、`docs/m2/m2_751_donor_budget.zh.md`、`docs/m2/m2_751_covered_rate.zh.md`、`docs/m2/m2_bsr_energy_alignment.zh.md`。

---

> [← 上一章：第 3 章 EEDF 与碰撞速率积分](./ch03_eedf_and_rate_integration.md) · [返回总目录](./README.md) · [下一章：第 5 章 奇异速率矩阵求解与机制归账 →](./ch05_rate_matrix_and_flux_budget.md)
