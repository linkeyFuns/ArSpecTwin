# 第 12 章｜Fisher 信息矩阵、参数补偿与可辨识性诊断

> [← 上一章：第 11 章 计数域参数反演与病态非线性优化](./ch11_count_domain_inversion.md) · [返回总目录](./README.md) · [下一章：第 13 章 实验物理的科学认识论：门禁、盲测与旁路学习 →](./ch13_experimental_epistemology_gates.md)

---

## 学习目标与学科坐标

- **学科定位**：光谱学（● 核心）、实验物理与诊断（● 核心）、科学计算（● 核心）。
- **核心问题**：当计数域非线性拟合给出约化卡方 $\chi^2_\nu \approx 1$ 、残差图看起来像一片毫无结构的白噪声时，我们能否据此宣称反演得到的电子温度或激发温度已经可靠锁定？当多个物理与仪器参数联手抵消彼此的光谱信号时，如何用数学工具精确指出“究竟哪几个参数在互相补偿”、给出诚实的统计误差下界，并把一个抽象的像素级谱差一路回溯到具体的跃迁谱线、上能级与电子碰撞供体？
- **读完本章后，你应当能够**：
  1. 严格区分**结构可辨识性（Structural Identifiability）**与**实践可辨识性（Practical Identifiability）**，阐明“拟合残差小”绝不等价于“参数可唯一恢复”；
  2. 推导中心差分雅可比矩阵（Central-Difference Jacobian）的截断误差与浮点舍入误差最优权衡，理解 `finite_difference_jacobian` 步长防御机制及无量纲标准化灵敏度 `standardized_sensitivity`；
  3. 运用奇异值分解（Singular Value Decomposition, SVD）诊断数值秩、条件数与右奇异向量揭示的参数补偿弱方向（Sloppy Directions）；
  4. 从高斯/近似泊松似然推导 Fisher 信息矩阵（Fisher Information Matrix, FIM）与 Cramér–Rao 下界（Cramér–Rao Lower Bound, CRLB），并阐明为何 `fisher_diagnostics` 在秩亏时宁可返回 `covariance=None` 也绝不使用 Moore–Penrose 伪逆制造虚假误差棒；
  5. 掌握剖面似然（Profile Likelihood，`profile_wls`）与非线性置信区间分析，并结合 ArSpecTwin 五温度库 10 线 vs. 2 线对照、 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ 留出真值亮度补偿翻转以及有符号残差归账（`spectral_residual_attribution.py`）三个真实物理案例，建立完整的光谱可辨识性诊断思维。

---

## 12.1 拟合残差小不等于参数可辨识：结构可辨识性与实践可辨识性

在实验光谱诊断实践中，最常见也最具欺骗性的认知误区，莫过于把“曲线贴合得很好（ $\chi^2_\nu \approx 1$ 或 $R^2 > 0.999$ ）”等同于“拟合出来的等离子体参数是准确的”。第 11 章已经展示了多起点优化中可能出现“不同初值收敛到相近卡方、却对应迥异物理参数”的现象；本章将从参数空间到观测空间的微分几何与统计信息理论出发，正面剖析这一现象的根本原因——**参数不可辨识性（Non-Identifiability）与参数补偿（Parameter Compensation / Trade-off）**。

从数学定义上，可辨识性（Identifiability）必须严格区分为两个层次：

### 1. 结构可辨识性（Structural Identifiability）

假设我们拥有**完全无噪、连续无限采样、且物理与仪器正演模型精确无误**的理想观测 $\boldsymbol{\mu}(\boldsymbol{\theta}) = \mathcal{F}(\boldsymbol{\theta})$ 。如果对参数空间 $\Omega$ 内任意两个不同的参数向量 $\boldsymbol{\theta} _ 1 \neq \boldsymbol{\theta} _ 2$ ，都有

$$
\mathcal{F}(\boldsymbol{\theta}_1) \neq \mathcal{F}(\boldsymbol{\theta}_2)
$$

（即正演映射 $\mathcal{F}$ 在 $\Omega$ 上是全局单射的，或在 $\boldsymbol{\theta}^\star$ 邻域内是局部单射的），则称该模型是**结构可辨识的**。反之，如果存在一条穿越 $\boldsymbol{\theta}^\star$ 的非平凡参数曲线 $\boldsymbol{\theta}(s)$ ，使得沿整条曲线正演输出恒定不变（ $\mathcal{F}(\boldsymbol{\theta}(s)) \equiv \mathcal{F}(\boldsymbol{\theta}^\star)$ ），则模型存在**结构不可辨识性**（又称解析简并 / Exact Degeneracy）。

在低温氩 OES 物理模型中，典型的结构不可辨识例子俯拾皆是：
- **单线观测中的 $(T_{\mathrm{exc}}, N_{\mathrm{tot}})$ 精确简并**：若仅观测单条光学薄发射线，其积分辐亮度 $I_{ul} \propto N_{\mathrm{tot}} \frac{g_u A_{ul}}{Z(T_{\mathrm{exc}})} \mathrm{e}^{-E_u / (k_{\mathrm{B}} T_{\mathrm{exc}})}$ 只给出一个标量方程，无法唯一解出两个未知数，增大 $T_{\mathrm{exc}}$ 与按比例压低 $N_{\mathrm{tot}}$ 可以精确保持 $I_{ul}$ 纹丝不动；
- **光学薄均匀平板中的密度–光程乘积简并**：光学薄总辐亮度仅通过柱密度乘积 $N_{\mathrm{col}} = n_{\mathrm{Ar}} L$ 进入方程，只要不引入依赖绝对体密度的压致展宽或碰撞–辐射非线性效应，单靠光学薄线强绝对无法分开中性氩密度 $n_{\mathrm{Ar}}$ 与发光区几何厚度 $L$ ；
- **未标定绝对增益与总柱密度简并**：若光谱仪绝对辐亮度定标系数 $G$ 与上能级总柱密度 $N_{\mathrm{tot}}$ 同时作为自由参数，观测计数只依赖于乘积 $G N_{\mathrm{tot}}$ ，二者沿双曲线 $G N_{\mathrm{tot}} = \mathrm{const}$ 严格结构简并。

结构不可辨识性是模型方程本身的固有代数/微分缺陷，**再怎么提高曝光时间、再怎么降低探测器噪声，都不可能靠更多同类型数据加以消除**；唯一的出路是增加新的独立物理观测量（如多条不同上能级的谱线）、引入外部独立标定，或者重新参数化合并为可辨识的组合量（例如 ArSpecTwin 在光学薄 M1 模型中直接以总柱密度 `total_upper_column_density_m2` 而非分开的 $n$ 与 $L$ 作为状态参数）。

### 2. 实践可辨识性（Practical Identifiability）

即使一个模型在理想无噪条件下严格满足结构可辨识性（例如用 12 条具有不同上能级能量 $E_u$ 的 Ar I 谱线联合拟合第 11 章的六参数模型），在**有限信噪比、有限波长覆盖、有限仪器分辨率以及存在冗余干扰参数（Nuisance Parameters）**的实际观测条件下，沿着参数空间的某些特定组合方向扰动参数，所引起的光谱变化 $\Delta \boldsymbol{\mu}$ 可能远远小于探测器的随机噪声标准差 $\boldsymbol{\sigma}$ 。

这种“理论上映射是单射的，但实际上在统计不确定度范围内无法被数据有效区分”的现象，称为**实践不可辨识性（Practical Non-Identifiability）**。例如：
- 当所有入选谱线的上能级能量跨度 $\Delta E_u = E_{u,\max} - E_{u,\min}$ 远小于热能 $k_{\mathrm{B}} T_{\mathrm{exc}}$ 时（例如 Ar I $4\mathrm{p}$ 组态十个能级本身仅分布在 $12.91\text{–}13.48\,\mathrm{eV}$ ，跨度仅 $\sim 0.57\,\mathrm{eV}$ ！），玻尔兹曼斜率因子 $\exp(-\Delta E_u / k_{\mathrm{B}} T_{\mathrm{exc}})$ 对高温区 $T_{\mathrm{exc}}$ 的变化极其迟钝；
- 当仪器相对响应倾斜 $s_R$ 未知时，一条上能级能量较高的短波线相对长波线的增强，既可以归因于激发温度 $T_{\mathrm{exc}}$ 升高，也可以归因于短波端相对响应上翘（ $s_R < 0$ ）；
- 当本征热多普勒线宽 $\sigma_{\mathrm{int}}$ 远小于光谱仪 $\sigma_{\mathrm{ILSF}}$ 时（见 11.5.2 节）， $\sigma_{\mathrm{int}}$ 几乎被仪器线型完全掩埋。

在 ArSpecTwin 的可辨识性子包 `src/arspectwin/identifiability/` 中，针对上述问题构建了由浅入深、层层递进的四层诊断武器库：
1. **一阶局部灵敏度与 SVD 诊断**（`local.py::finite_difference_jacobian`, `standardized_sensitivity`, `svd_diagnostics`）：在线性化切空间中量化条件数与参数补偿弱方向；
2. **局部 Fisher 信息矩阵与 Cramér–Rao 误差下界**（`local.py::fisher_diagnostics`）：给出满秩条件下的理论最优渐近方差与参数相关矩阵，并在秩亏时诚实阻断；
3. **有限振幅非线性剖面似然**（`profile.py::profile_wls`）：跳出局部二次近似，在全参数区间扫描弯曲山谷与不对称置信界；
4. **离散库留出亮度补偿与像素–谱线–能级–供体有符号归账**（`deterministic_spectrum_distance.py`、`spectral_residual_attribution.py`）：在多物理机制耦合的碰撞–辐射模型（M2）中解耦幅度信息与谱形信息，并把谱差精准追溯至微观原子与碰撞通道。

---

## 12.2 中心差分 Jacobian 与无量纲标准化灵敏度

局部可辨识性诊断的数学基石是正演映射 $\boldsymbol{\mu}: \mathbb{R}^{m} \to \mathbb{R}^{N}$ 在参考参数点 $\boldsymbol{\theta} \in \mathbb{R}^{m}$ 处的一阶导数——**雅可比矩阵（Jacobian Matrix）** $J(\boldsymbol{\theta}) \in \mathbb{R}^{N \times m}$ ，其第 $(p, i)$ 个元素为：

$$
J_{pi}(\boldsymbol{\theta}) = \frac{\partial \mu_p(\boldsymbol{\theta})}{\partial \theta_i}, \qquad p = 0, \dots, N-1,\quad i = 0, \dots, m-1
$$

- **公式来源**：多元微积分一阶泰勒展开 $\boldsymbol{\mu}(\boldsymbol{\theta} + \Delta\boldsymbol{\theta}) = \boldsymbol{\mu}(\boldsymbol{\theta}) + J(\boldsymbol{\theta})\Delta\boldsymbol{\theta} + O(\|\Delta\boldsymbol{\theta}\|^2)$ ；源码见 `src/arspectwin/identifiability/local.py::finite_difference_jacobian`；
- **SI 单位**： $J_{pi}$ 的单位为 $[\mu_p] / [\theta_i]$ （在计数域与自然对数参数空间中为 $\mathrm{counts}$ ，在线性物理参数空间中随列变化）；
- **适用条件与近似假设**：正演映射在 $\boldsymbol{\theta}$ 邻域内至少三阶连续可微（ $C^3$ ），不含阶跃截断（如满阱硬削顶或分段硬阈值跳变）。

### 12.2.1 中心差分步长的数值分析：截断误差 vs. 舍入误差

在包含复杂原子跃迁求和、碰撞–辐射矩阵求解与伪 Voigt 仪器卷积的通用科研正演中，我们往往无法（或不便为所有物理分支维护）手工解析导数，因此需要高精度数值微分。`src/arspectwin/identifiability/local.py::finite_difference_jacobian` 采用**二阶中心差分（Central Difference）**格式逐列计算 $J$ ：

$$
\hat{J}_{pi} = \frac{\mu_p(\boldsymbol{\theta} + h_i \mathbf{e}_i) - \mu_p(\boldsymbol{\theta} - h_i \mathbf{e}_i)}{2 h_i}
$$

其中 $\mathbf{e} _ i$ 为第 $i$ 个标准基向量。为什么不选计算量减半的一阶前向差分 $[\mu_p(\boldsymbol{\theta}+h_i\mathbf{e} _ i) - \mu_p(\boldsymbol{\theta})]/h_i$ ？为什么步长 $h_i$ 既不能太大也不能太小？我们对 $\mu_p(\boldsymbol{\theta} \pm h_i \mathbf{e} _ i)$ 做三阶泰勒展开并相减：

$$
\mu_p(\boldsymbol{\theta} + h_i \mathbf{e}_i) - \mu_p(\boldsymbol{\theta} - h_i \mathbf{e}_i) = 2 h_i \frac{\partial \mu_p}{\partial \theta_i} + \frac{1}{3} h_i^3 \frac{\partial^3 \mu_p}{\partial \theta_i^3} + O(h_i^5)
$$

偶次项（特别是二阶导数项）精确抵消！除以 $2h_i$ 后，中心差分的**截断误差（Truncation Error）**仅为 $O(h_i^2)$ ：

$$
E_{\mathrm{trunc}}(h_i) \approx \frac{1}{6}\left|\frac{\partial^3 \mu_p}{\partial \theta_i^3}\right| h_i^2
$$

然而，在 IEEE 754 双精度浮点数（`float64`，机器精度 $\epsilon_{\mathrm{mach}} = 2^{-52} \approx 2.22 \times 10^{-16}$ ）运算中，每一次正演求值 $\tilde{\mu} _ p$ 都伴随绝对量级约为 $\epsilon_{\mathrm{mach}} |\mu_p|$ 的舍入噪声。当 $h_i$ 过小时，分子发生严重的大数相减有效数字抵消（Catastrophic Cancellation），除以极小的 $2h_i$ 后产生**浮点舍入误差（Round-off Error）**：

$$
E_{\mathrm{round}}(h_i) \approx \frac{\epsilon_{\mathrm{mach}}\,|\mu_p|}{h_i}
$$

将两项误差叠加并求导极小化总误差上界 $E(h_i) = c_1 h_i^2 + c_2 \epsilon_{\mathrm{mach}} / h_i$ ：

$$
\frac{\mathrm{d} E}{\mathrm{d} h_i} = 2 c_1 h_i - \frac{c_2 \epsilon_{\mathrm{mach}}}{h_i^2} = 0 \implies h_i^\star \sim \left(\frac{c_2}{2 c_1}\right)^{1/3} \epsilon_{\mathrm{mach}}^{1/3} \approx 6.06 \times 10^{-6} \cdot \theta_{i,\mathrm{scale}}
$$

- **公式来源**：经典数值微分误差最优平衡理论（如 Press et al., *Numerical Recipes*; Nocedal & Wright, §8.1）；
- **源码锚点与关键防御**：这一推导直接解释了为何 `finite_difference_jacobian` 的默认相对步长设定为 `relative_steps = 1e-5`（对于含离散网格插值或较粗容差迭代的正演，如 `backend/m1_recovery_sim.py` 第 359 行，则审慎放宽至 `1e-4` 以抵御前向数值毛刺）。更值得细读的是源码第 59 行的步长公式：

```python
step = relative[index] * max(abs(point[index]), 1.0)
```

为什么要加上 `max(abs(point[index]), 1.0)` 这道看似不起眼的下限保护？设想我们正在评估两个完全合法的物理参考点：
1. 六参数模型中的平坦响应与水平背景基准态 $s_R = 0, s_B = 0$ ；
2. 对数空间中的 $T_{\mathrm{exc}} = 1.0\,\mathrm{eV}$ ，此时 $\eta_0 = \ln(1.0) = 0.0$ ！

如果草率地写成 `step = relative[index] * abs(point[index])`，在这些零点处 `step` 会直接坍缩为 `0.0`，立刻触发除零产生 `NaN`；即便只是接近零点（如 $s_R = 10^{-12}$ ），过小的 `step` 也会彻底摧毁浮点有效数字。加入 `max(abs(point[index]), 1.0)` 后，当参数绝对值大于 $1$ 时保持相对比例缩放，当参数靠近或等于 $0$ 时自动平稳过渡到绝对步长 `relative[index]`，一举消除了零点奇异性。此外，函数在前后向扰动求值后均检查输出形状是否变化（`if forward.shape != base.shape or backward.shape != base.shape`），防止自适应网格前向模型在扰动时悄然改变输出维度。

### 12.2.2 无量纲标准化灵敏度与噪声加权 Jacobian

原始 Jacobian $J_{pi} = \partial \mu_p / \partial \theta_i$ 的不同列往往带有完全不同的物理单位（例如 $\mathrm{counts/eV}$ 与 $\mathrm{counts/m}$ ），直接比较各列范数或对其做奇异值分解在物理上毫无意义——只需把线宽单位从 $\mathrm{m}$ 换成 $\mathrm{nm}$ ，对应列的奇异值就会瞬间缩小 $10^9$ 倍！

为了在不同物理量与不同像元噪声水平之间建立可比的灵敏度度量，`src/arspectwin/identifiability/local.py::standardized_sensitivity` 实现了双侧缩放的无量纲标准化灵敏度矩阵 $S \in \mathbb{R}^{N \times m}$ ：

$$
S_{pi} = \frac{\partial \mu_p}{\partial \theta_i} \cdot \frac{\theta_{i,\mathrm{scale}}}{\sigma_p}
$$

- **公式来源**：`src/arspectwin/identifiability/local.py::standardized_sensitivity`（第 72–88 行）；
- **SI 单位**： $\theta_{i,\mathrm{scale}} > 0$ 与 $\theta_i$ 同量纲， $\sigma_p > 0$ （`observation_scales`）与 $\mu_p$ 同量纲，故 $S_{pi}$ 严格**无量纲**；
- **物理与统计直观**： $|S_{pi}|$ 表示“当第 $i$ 个参数变动一个特征尺度 $\theta_{i,\mathrm{scale}}$ 时，在第 $p$ 个像元上引起的期望计数变化相当于该像元噪声标准差 $\sigma_p$ 的多少倍”。显然，若某列所有元素都远小于 $1$ （ $\|S_{:,i}\| _ 2 \ll 1$ ），说明即使参数大幅波动一个特征尺度，所产生的光谱信号仍完全淹没在随机噪声之下。

在后续计算 Fisher 信息矩阵时，我们特别使用**行噪声加权 Jacobian（Noise-Weighted Jacobian）** $\tilde{J}$ ：

$$
\tilde{J}_{pi} = \frac{1}{\sigma_p} \frac{\partial \mu_p}{\partial \theta_i}
$$

它等价于在 `standardized_sensitivity` 中令 `parameter_scales = np.ones(m)`、`observation_scales = sigma_counts`（见 `backend/m1_recovery_sim.py` 第 360 行 `weighted_jacobian = jacobian / sigma_counts[fit_mask, np.newaxis]`）。请注意：当参数本身已经是对数编码 $\eta_i = \ln \theta_i$ 时， $\tilde{J}$ 的前几列天然自带 $\theta_i$ 因子（ $\frac{1}{\sigma_p}\frac{\partial \mu_p}{\partial \ln \theta_i} = \frac{\theta_i}{\sigma_p}\frac{\partial \mu_p}{\partial \theta_i}$ ），已经自动完成了相对尺度无量纲化。

---

## 12.3 奇异值分解（SVD）数值秩、条件数与参数补偿弱方向

拿到噪声加权 Jacobian $\tilde{J} \in \mathbb{R}^{N \times m}$ （通常有效像元数 $N \gg m$ ）之后，如何一眼看穿参数空间中是否存在“多个参数联手补偿、观测谱几乎不变”的退化方向？线性代数中最锋利的手术刀是**经济型奇异值分解（Thin Singular Value Decomposition, Thin SVD）**，源码实现于 `src/arspectwin/identifiability/local.py::svd_diagnostics`：

$$
\tilde{J} = U \Sigma V^\mathrm{T} = \sum_{k=1}^{m} s_k \mathbf{u}_k \mathbf{v}_k^\mathrm{T}
$$

- **公式来源**：Golub & Van Loan, *Matrix Computations*；源码见 `src/arspectwin/identifiability/local.py::svd_diagnostics`（第 91–117 行，调用 `np.linalg.svd(matrix, full_matrices=False)`）；
- **矩阵结构与性质**：
  - $U = [\mathbf{u} _ 1, \dots, \mathbf{u} _ m] \in \mathbb{R}^{N \times m}$ 列正交（ $U^\mathrm{T} U = I_m$ ），每一列 $\mathbf{u} _ k$ 代表数据空间（像元波长轴）上的单位正交光谱响应模态；
  - $\Sigma = \mathrm{diag}(s_1, s_2, \dots, s_m)$ 为非负降序奇异值对角阵， $s_1 \ge s_2 \ge \dots \ge s_m \ge 0$ ；
  - $V = [\mathbf{v} _ 1, \dots, \mathbf{v} _ m] \in \mathbb{R}^{m \times m}$ 为正交矩阵（ $V^\mathrm{T} V = V V^\mathrm{T} = I_m$ ），在 NumPy 返回值 `right = V.T`（即 `SvdDiagnostics.right_singular_vectors`）中，**第 $k$ 行 `right[k, :]`** 即为第 $k$ 个单位右奇异向量 $\mathbf{v} _ k^\mathrm{T}$ 。

### 12.3.1 右奇异向量如何直接揭示参数补偿？

考虑在参考点 $\boldsymbol{\theta}^\star$ 处沿任意单位方向 $\mathbf{d} \in \mathbb{R}^m$ （ $\|\mathbf{d}\| _ 2 = 1$ ）施加微小参数扰动 $\Delta \boldsymbol{\theta} = \delta\,\mathbf{d}$ 。在一阶线性化近似下，观测数据空间中的加权卡方增量（信噪比平方增量）为：

$$
\Delta \chi^2(\Delta \boldsymbol{\theta}) \approx \left\|\tilde{J}\Delta \boldsymbol{\theta}\right\|_2^2 = \delta^2 \left\|U \Sigma V^\mathrm{T} \mathbf{d}\right\|_2^2 = \delta^2 \sum_{k=1}^{m} s_k^2 \left(\mathbf{v}_k^\mathrm{T} \mathbf{d}\right)^2
$$

若恰好取 $\mathbf{d} = \mathbf{v} _ k$ （第 $k$ 个右奇异方向），正交性立即给出极其简洁的几何恒等式：

$$
\Delta \chi^2(\delta\,\mathbf{v}_k) \approx s_k^2 \delta^2
$$

这揭示了奇异值谱与右奇异向量的深刻物理图景：
- **强方向（Stiff Directions，大奇异值 $s_1, s_2$ ）**：即使 $\delta$ 极小， $\Delta \chi^2 = s_k^2 \delta^2$ 也会急剧飙升。对应的 $\mathbf{v} _ 1, \mathbf{v} _ 2$ 通常是那些显著改变全谱总计数幅值或主谱线峰值的参数组合，被观测数据死死锁住；
- **弱方向（Sloppy Directions，末位极小奇异值 $s_m$ ）**：即使沿着 $\mathbf{v} _ m$ 做大幅度参数联合移动， $\Delta \chi^2 = s_m^2 \delta^2$ 依然微乎其微，完全淹没在 $\Delta \chi^2 \sim 1$ 的统计涨落之内！查看向量 $\mathbf{v} _ m$ 中绝对值显著非零的分量及其正负号，就能直接读出**参数补偿的精确配方**。

以 ArSpecTwin 的六参数 M1 模型为例（参见 `src/arspectwin/identifiability/m1_response_background_directions.py` 中的局部切空间方向余弦诊断）：
1. 在 $650\text{–}950\,\mathrm{nm}$ 波段中，若将 $\ln T_{\mathrm{exc}}$ 调高（短波/高 $E_u$ 谱线相对增强）的同时将 $s_R$ 调正（长波端相对响应抬高、短波端相对响应压低），两者的斜率效应在谱线相对比值上近乎抵消；再配合微调 $\ln N_{\mathrm{tot}}$ 补平整体幅度，三者共同构成典型的低奇异值补偿模态；
2. 类似地，当连续谱背景较弱或波长区间较窄时，源谱背景斜率 $s_B$ 与响应倾斜 $s_R$ 在连续谱基线上产生高度共线的线性倾斜信号，因为 $(1 + s_R \xi)(1 + s_B \xi) = 1 + (s_R + s_B)\xi + s_R s_B \xi^2$ ！当 $|s_R|, |s_B| \ll 1$ 时，二次项 $s_R s_B \xi^2$ 极小，连续谱像素几乎只能感知到两者之和 $(s_R + s_B)$ ，必须依靠离散发射谱线（只受 $s_R$ 调制、不受 $s_B$ 调制）才能打破 $(s_R, s_B)$ 的共线性！

### 12.3.2 相对奇异值截断阈值与数值秩判定

在有限精度浮点计算中，即便两个参数存在严格的结构简并，由于中心差分舍入误差的存在，算出来的最小奇异值 $s_m$ 通常也不是数学意义上的精确 $0.0$ ，而可能是 $10^{-14} s_1$ 这样的微小数值噪声。如果草率地用 `s > 0` 判定矩阵满秩，就会把严格不可辨识的系统误判为可逆！

因此，`svd_diagnostics` 引入了显式的相对截断阈值 `relative_threshold = 1e-10`（约束在 $(0, 1)$ 开区间内）：

$$
\tau_{\mathrm{svd}} = \epsilon_{\mathrm{rel}}\,s_1, \qquad r_{\mathrm{num}} = \left|\left\{k \in \{1, \dots, m\} : s_k > \tau_{\mathrm{svd}}\right\}\right|
$$

$$
\kappa(\tilde{J}) = \begin{cases} \dfrac{s_1}{s_m}, & s_m > \tau_{\mathrm{svd}} \\ +\infty, & s_m \le \tau_{\mathrm{svd}} \end{cases}
$$

- **公式来源**：`src/arspectwin/identifiability/local.py::svd_diagnostics`（第 103–117 行）；
- **阈值选择依据**：双精度机器精度为 $\sim 2.2 \times 10^{-16}$ ，而中心差分 Jacobian 本身的相对误差量级约为 $O(\epsilon_{\mathrm{mach}}^{2/3}) \sim 10^{-11}\text{–}10^{-10}$ 。选择 `relative_threshold = 1e-10` 恰好略高于中心差分噪声底，既不会把真实存在但病态的弱方向（例如条件数 $\kappa \sim 10^4\text{–}10^7$ ）误删为零，又能可靠拦截由数值微分噪声掩盖的真正秩亏（Rank Deficiency）。一旦 $s_m \le \tau_{\mathrm{svd}}$ ，条件数 `condition_number` 明确返回 `float("inf")` 且 `numerical_rank < m`。

---

## 12.4 Fisher 信息矩阵（FIM）、Cramér–Rao 下界与秩亏克制原则

SVD 给出了切空间的几何形态，而要进一步回答实验物理学家最关心的问题——“在当前信噪比与仪器配置下，我的温度和密度测量理论上最好能做到多高的精度？各参数误差之间有多强的相关性？”——就必须进入统计估计理论的核心：**Fisher 信息矩阵（Fisher Information Matrix, FIM）**。

### 12.4.1 从似然函数到 FIM、协方差与相关矩阵的严格推导

延续 11.4.1 节的独立高斯（或大计数泊松高斯近似）计数似然模型，记 $\ell(\boldsymbol{\theta}) = \ln p(\mathbf{y} _ {\mathcal{M}} \mid \boldsymbol{\theta}) = -\frac{1}{2}\sum_{p \in \mathcal{M}} \ln(2\pi\sigma_p^2) - \frac{1}{2}\sum_{p \in \mathcal{M}} \left(\frac{y_p - \mu_p(\boldsymbol{\theta})}{\sigma_p}\right)^2$ 。假设方差 $\sigma_p^2$ 为常数权重，对参数求一阶与二阶偏导：

$$
\frac{\partial \ell}{\partial \theta_i} = \sum_{p \in \mathcal{M}} \frac{y_p - \mu_p(\boldsymbol{\theta})}{\sigma_p^2} \frac{\partial \mu_p}{\partial \theta_i}
$$

$$
-\frac{\partial^2 \ell}{\partial \theta_i \partial \theta_j} = \sum_{p \in \mathcal{M}} \frac{1}{\sigma_p^2} \frac{\partial \mu_p}{\partial \theta_i} \frac{\partial \mu_p}{\partial \theta_j} - \sum_{p \in \mathcal{M}} \frac{y_p - \mu_p(\boldsymbol{\theta})}{\sigma_p^2} \frac{\partial^2 \mu_p}{\partial \theta_i \partial \theta_j}
$$

在真实参数 $\boldsymbol{\theta}^\star$ 处对观测分布取数学期望，由于 $\mathbb{E}[y_p - \mu_p(\boldsymbol{\theta}^\star)] = 0$ ，含二阶导数的残差项精确消去！由此得到期望 **Fisher 信息矩阵** $F(\boldsymbol{\theta}) \in \mathbb{R}^{m \times m}$ 的经典闭式表达：

$$
F_{ij}(\boldsymbol{\theta}) = \mathbb{E}\left[-\frac{\partial^2 \ell(\boldsymbol{\theta})}{\partial \theta_i \partial \theta_j}\right] = \sum_{p \in \mathcal{M}} \frac{1}{\sigma_p^2} \frac{\partial \mu_p}{\partial \theta_i} \frac{\partial \mu_p}{\partial \theta_j} = \left(\tilde{J}^\mathrm{T} \tilde{J}\right)_{ij}
$$

代入经济型奇异值分解 $\tilde{J} = U \Sigma V^\mathrm{T}$ （利用 $U^\mathrm{T} U = I_m$ ），立刻得到 $F$ 的对称正半定谱分解：

$$
F = \tilde{J}^\mathrm{T} \tilde{J} = V \Sigma U^\mathrm{T} U \Sigma V^\mathrm{T} = V \Sigma^2 V^\mathrm{T} = \sum_{k=1}^{m} s_k^2 \mathbf{v}_k \mathbf{v}_k^\mathrm{T}
$$

- **公式来源**：Cramér (1946) / Rao (1945) 信息不等式与高斯线性化 Fisher 矩阵；代码实现见 `src/arspectwin/identifiability/local.py::fisher_diagnostics`（第 120–168 行）；
- **SI 单位**： $F_{ij}$ 单位为 $[\theta_i]^{-1}[\theta_j]^{-1}$ （对数参数空间中无量纲）；
- **适用条件与近似假设**：噪声独立且近似正态分布，方差 $\sigma_p^2$ 已知（或忽略泊松方差对 $\boldsymbol{\theta}$ 的弱依赖项 $\frac{1}{2}\sum_p \frac{1}{\sigma_p^4}\frac{\partial \sigma_p^2}{\partial \theta_i}\frac{\partial \sigma_p^2}{\partial \theta_j}$ ，在大计数区该项相对主项小一个量级 $\sim O(1/\mu_p)$ ）；模型无结构失配；局部线性化在误差椭球尺度内成立。

**Cramér–Rao 下界（CRLB）定理**指出：在正则条件下，任何无偏估计量 $\hat{\boldsymbol{\theta}}$ 的协方差矩阵满足半正定矩阵不等式 $\mathrm{Cov}(\hat{\boldsymbol{\theta}}) \succeq F^{-1}$ ，即对于每个分量 $i$ ，估计方差不可能低于 $(F^{-1}) _ {ii}$ 。当 $F$ 满秩（ $r_{\mathrm{num}} = m$ ）时，最大似然 / WLS 估计的局部渐近协方差矩阵直接通过 SVD 谱分解求得：

$$
\mathrm{Cov}(\hat{\boldsymbol{\theta}}) = F^{-1} = V \Sigma^{-2} V^\mathrm{T} = \sum_{k=1}^{m} \frac{1}{s_k^2} \mathbf{v}_k \mathbf{v}_k^\mathrm{T}
$$

请注意 `fisher_diagnostics` 第 146–152 行的这一数值巧思：代码并没有先构造 `information = matrix.T @ matrix` 再直接调用 `np.linalg.inv(information)`，而是直接用 SVD 结果构造 `svd.right_singular_vectors.T @ np.diag(1.0 / (svd.singular_values**2)) @ svd.right_singular_vectors`。原因极其硬核： $F = \tilde{J}^\mathrm{T}\tilde{J}$ 的条件数是 $\tilde{J}$ 条件数的**平方**（ $\kappa(F) = \kappa(\tilde{J})^2$ ）！当 $\kappa(\tilde{J}) = 10^6$ 时，直接对 $F$ 求逆会面对条件数高达 $10^{12}$ 的极端病态矩阵而损失 12 位有效数字；而通过 $\tilde{J}$ 的 SVD 直接构造 $V \Sigma^{-2} V^\mathrm{T}$ 则完全绕开了法矩阵平方带来的精度灾难！

由满秩协方差矩阵 $C = \mathrm{Cov}(\hat{\boldsymbol{\theta}})$ 立即派生两个最核心的诊断量：

1. **边缘标准差（Marginal Standard Deviation）**：

   ```math
   \sigma_i = \sqrt{C_{ii}} = \sqrt{\sum_{k=1}^{m} \frac{v_{ik}^2}{s_k^2}}
   ```

   注意对数空间中的优美解释：当 $\theta_0 = \ln T_{\mathrm{exc}}$ 时，由一阶误差传递 $\sigma(\ln T_{\mathrm{exc}}) \approx \sigma(T_{\mathrm{exc}}) / T_{\mathrm{exc}}$ ，因此 `sigma_ln_T_exc` 直接给出激发温度的**渐近相对标准差下界**！例如在 `backend/m1_recovery_sim.py` 第 429–455 行中，工作台设置了一项模拟设计辅助提示规则（满秩、`sigma_ln_T_exc <= 0.1` 即局部相对下界不超过 $10\%$ 、内点解且拟合成功），并明确注明：*“advisory only for simulation design, not an experimental gate”*（仅作模拟实验设计参考，绝非真实实验验收门禁）。
2. **参数相关矩阵（Parameter Correlation Matrix）**：

   ```math
   R_{ij} = \frac{C_{ij}}{\sigma_i \sigma_j} \in [-1, 1]
   ```

   当 $|R_{ij}|$ 趋近于 $1$ （例如 $|R_{ij}| > 0.9$ ）时，说明参数 $\theta_i$ 与 $\theta_j$ 在二维边缘投影上形成极度拉长且倾斜的**置信椭圆（Confidence Ellipse）**。此时，如果只固定其他参数单独估计 $\theta_i$ ，其**条件标准差** $\sigma_{i,\mathrm{cond}} = 1/\sqrt{F_{ii}}$ 可能显得非常小；但一旦放开所有参数联合拟合，真实**边缘标准差** $\sigma_i = \sqrt{(F^{-1}) _ {ii}}$ 会按**方差膨胀因子（Variance Inflation Factor, VIF）**急剧放大：

   ```math
   \mathrm{VIF}_i = \frac{\sigma_i^2}{\sigma_{i,\mathrm{cond}}^2} = F_{ii}(F^{-1})_{ii} \ge 1
   ```

   从公式 $\sigma_i^2 = \sum_k v_{ik}^2 / s_k^2$ 也能一眼看出：只要参数 $i$ 在某个极小奇异值 $s_m$ 的弱方向上存在非零投影（ $v_{im} \neq 0$ ）， $1/s_m^2$ 就会像放大器一样引爆 $\sigma_i$ ！

### 12.4.2 关键工程克制：为什么秩亏时必须返回 `covariance=None` 而拒绝伪逆？

精读 `src/arspectwin/identifiability/local.py::fisher_diagnostics` 第 128 行与第 135–145 行，这是全仓库最能体现科研软件“诚实克制”精神的代码段落之一：

```python
    if svd.numerical_rank < parameter_count:
        return FisherDiagnostics(
            information_matrix=information,
            covariance=None,
            parameter_standard_deviations=None,
            correlation_matrix=None,
            singular_values=svd.singular_values,
            numerical_rank=svd.numerical_rank,
            condition_number=svd.condition_number,
            relative_threshold=relative_threshold,
        )
```

很多数值脚本在遇到矩阵奇异求逆报错时，程序员的第一反应往往是把 `np.linalg.inv` 顺手改成 Moore–Penrose 伪逆 `np.linalg.pinv`——程序立刻不再报错了，还能“顺利”打印出一排漂亮的有限误差棒。**然而在统计推断与物理诊断中，用伪逆替代奇异 Fisher 矩阵的逆是一场彻底的科学灾难！**

让我们用两行数学彻底戳穿伪逆的假象：设 $F$ 仅有秩 $r < m$ ，即 $s_{r+1} = \dots = s_m = 0$ 。Moore–Penrose 伪逆给出的矩阵为：

$$
F^+ = \sum_{k=1}^{r} \frac{1}{s_k^2} \mathbf{v}_k \mathbf{v}_k^\mathrm{T} + \sum_{k=r+1}^{m} 0 \cdot \mathbf{v}_k \mathbf{v}_k^\mathrm{T}
$$

看到了吗？在零空间（不可辨识方向 $\mathbf{v} _ {r+1}, \dots, \mathbf{v} _ m$ ）上，真实的统计方差应当是**正无穷大**（ $1/0^2 = +\infty$ ，数据对该方向一无所知），而 Moore–Penrose 伪逆却把 $1/0^2$ 人为硬生生替换成了 **$0$**！结果就是：一个**完全不可辨识**的参数（例如从未影响观测光谱的孤立参数，或严格共线的参数组合），用 `pinv` 算出来的标准差竟然会变成 **$0$ 或一个极小的有限数**，向研究者发出“该参数测得极其精确”的完全相反的伪结论！

因此，`fisher_diagnostics` 坚守铁律：只要 `svd.numerical_rank < parameter_count`，就只返回原始 `information_matrix`、完整的 `singular_values`、`numerical_rank` 与 `condition_number = inf` 供用户排查秩亏根源，而将 `covariance`、`parameter_standard_deviations` 与 `correlation_matrix` 统统显式置为 `None`，绝不制造虚假的有限误差棒。

![图 12.1 六参数计数域反演的奇异值谱、Fisher 相关矩阵与参数补偿置信椭圆](./figures/png/tb10_fisher_identifiability.png)

如图 12.1 所示（基于公开 Ar I 12 线与通用仪器模板生成的受控模拟诊断图，`simulation_assumption_only`），三联图将局部可辨识性诊断的三个维度并置呈现：
- **左图（奇异值谱）**：横轴为 6 个奇异模态序号，对数纵轴展示归一化奇异值衰减跨度；前 2–3 个主模态对应强约束的线强幅值与显著背景，而末位奇异值断崖式跌落，直观标示出整个系统条件数的瓶颈所在；
- **中图（Fisher 相关矩阵热图）**：非对角深色块直接锁定强耦合参数对（例如激发温度 $\ln T_{\mathrm{exc}}$ 与总上能级柱密度 $\ln N_{\mathrm{tot}}$ 、相对响应倾斜 $s_R$ 之间的强烈负/正相关，以及 $s_R$ 与 $s_B$ 之间的补偿耦合）；
- **右图（二维边缘置信椭圆）**：对比了固定冗余参数时的紧凑条件置信区与全六参数联合拟合时的细长倾斜边缘置信椭圆（对应 $\Delta \chi^2 = 2.30$ 的 $68.3\%$ 二维联合置信区与 $\Delta \chi^2 = 5.99$ 的 $95\%$ 置信区），直观呈现方差膨胀因子如何因参数补偿将温度不确定度放大数倍。

---

## 12.5 剖面似然（Profile Likelihood）与 ArSpecTwin 真实物理案例剖析

尽管局部 Fisher 信息矩阵计算迅速、几何清晰，但它有一个不可回避的理论天花板：**它是建立在参考点一阶线性化（局部高斯二次曲面近似）基础上的**。在强非线性 OES 反演中，目标函数等值面常常呈现弯曲的“香蕉形峡谷”、左右极度不对称的峭壁，或者一侧延伸到箱式边界之外。此时局部二次椭圆会严重低估弱约束方向的真实不确定度，甚至漏掉非对称置信区间。

### 12.5.1 有限振幅剖面似然：`profile_wls`

为了跨越局部线性化局限，`src/arspectwin/identifiability/profile.py::profile_wls` 实现了经典的**剖面加权最小二乘 / 剖面似然（Profile Likelihood）**算法。其核心思想非常朴素却极为强大：要评估第 $k$ 个目标参数 $\theta_k$ 的真实可辨识性与非线性置信区间，就在一维预设网格 $\{g_1, g_2, \dots, g_L\}$ 上依次**锁死** $\theta_k = g_\ell$ ，然后让其余全部 $m-1$ 个参数 $\boldsymbol{\theta} _ {-k}$ 在箱式约束 $\mathcal{B} _ {-k}$ 内充分自由重新优化，以尽可能“补偿”锁定 $\theta_k$ 所造成的偏差：

$$
\chi^2_{\mathrm{prof}}(g_\ell) = \min_{\boldsymbol{\theta}_{-k} \in \mathcal{B}_{-k}} \; \chi^2\!\left(\theta_k = g_\ell,\; \boldsymbol{\theta}_{-k}\right)
$$

- **公式来源**：Raue et al. (2009) 与 Murphy & van der Vaart (2000) 剖面似然可辨识性方法；代码实现见 `src/arspectwin/identifiability/profile.py::profile_wls`（第 25–100 行）；
- **源码工程要点**：
  1. 严格校验网格点全落在参数上下界内，并采用布尔掩膜 `free_mask` 分离固定维与自由维；
  2. 采用沿网格顺序推进的**连续暖启动（Warm Start）**策略（第 61、82 行 `warm_start = np.asarray(optimized.x, dtype=np.float64)`），利用相邻网格点处最优补偿路径的连续性大幅加速有界 TRF 收敛，同时逐点记录 `ProfileResult.fitted_parameters`（完整补偿轨迹，可直接绘图观察“当 $T_{\mathrm{exc}}$ 被迫偏离时，其他参数究竟如何跟着滑移补偿”）与收敛标志 `ProfileResult.success`；
  3. 根据 **Wilks 定理**，在高斯大样本正则条件下，单参数剖面卡方增量 $\Delta \chi^2_{\mathrm{prof}}(\theta_k) = \chi^2_{\mathrm{prof}}(\theta_k) - \chi^2_{\min}$ 近似服从自由度为 $1$ 的卡方分布 $\chi^2_1$ 。据此可由阈值线直接读出非对称置信区间：
     - $68.3\%$ （ $1\sigma$ ）置信阈值： $\Delta \chi^2_{\mathrm{prof}} \le 1.00$ ；
     - $95.4\%$ （ $2\sigma$ ）置信阈值： $\Delta \chi^2_{\mathrm{prof}} \le 3.84$ 。
- **三类剖面曲线的诊断判据**：
  1. **可辨识（Identifiable）**： $\chi^2_{\mathrm{prof}}(\theta_k)$ 呈清晰的 U 形深谷，左右两侧均在物理边界内陡峭跨过 $95\%$ 阈值线，给出有限的双侧置信区间；
  2. **结构不可辨识（Structurally Non-Identifiable）**：曲线是一条严格平坦的水平直线（ $\Delta \chi^2_{\mathrm{prof}} \equiv 0$ ），其余参数能完美抵消 $\theta_k$ 的任何变动；
  3. **实践不可辨识（Practically Non-Identifiable）**：曲线存在唯一极小点，但至少有一侧（或双侧）在到达物理边界前始终平缓、未能突破置信阈值线，说明当前数据只能给出单侧下界/上界，而无法封闭该参数的置信区间。

### 12.5.2 真实物理案例一：五温度离散库中 10 线 vs. 2 线的温度区分能力

从 M1 玻尔兹曼基准模型迈向更贴近真实低温氩非平衡等离子体的 M2 约化碰撞–辐射（CR）模型（15 态 139 过程）时，可辨识性诊断展现出丰富的等离子体物理内涵。根据仓库里程碑文档 `docs/project_status.zh.md` §3 记录的五温度库研究（ $T_{\mathrm{e}} \in \{1, 2, 3, 4, 5\}\,\mathrm{eV}$ ，跨电子密度与共振逃逸因子共 1080 组线积分条件）：

- **10 线联合观测显著优于经典 2 线比值法**：传统低温氩诊断常依赖少数两三条谱线（如 $750.4\,\mathrm{nm}$ 与 $811.5\,\mathrm{nm}$ 的比值）推算电子温度。但在 1080 组跨 $n_{\mathrm{e}}$ 与逃逸因子 $(\beta_{1\mathrm{s} _ 4}, \beta_{1\mathrm{s} _ 2})$ 的有限库混淆测试中，仅用 2 条谱线极易在相邻温度节点间发生跨条件混淆（因为不同 $n_{\mathrm{e}}$ 或 $\beta$ 会显著改变经由 $4\mathrm{s}$ 亚稳态逐级激发的 $811.5\,\mathrm{nm}$ 线强，从而伪装成 $T_{\mathrm{e}}$ 变化）；而联合使用 10 条涵盖不同上能级激发路径（直激主导 vs. 逐级主导）的谱线后，相邻温度节点的区分能力明显提升；
- **固定 $\beta$ 对照与科学诚实边界**：项目还开展了复用 8 组观测的 $\beta$ 已知 vs. $\beta$ 自由对照实验，结果显示“理想已知逃逸因子 $\beta$ ”可以大幅改善电子密度 $n_{\mathrm{e}}$ 的剖面区分度。但文档明确划出两条认识论红线：(1) **绝不能把已知真值 $\beta$ 条件下的受控对照当成盲反演成绩**；(2) **有限离散库上的模板排序命中（包括既有 $5\% / 10\%$ 模板规则）绝不证明连续温度测量精度**。

### 12.5.3 真实物理案例二：留出真值 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ 的“亮度补偿翻转”

为什么“光谱的绝对亮度信息”与“光谱的相对谱形信息”对温度反演可能给出完全相反的指引？ArSpecTwin 在 2026-10-26 完成的非整数温度留出比较实验（详载于 `docs/m2/m2_te2p5_holdout.zh.md`，纯函数实现于 `src/arspectwin/identifiability/deterministic_spectrum_distance.py`）提供了一个教科书级的定量范例。

**实验设定**：固定电子密度 $n_{\mathrm{e}} = 10^{16}\,\mathrm{m}^{-3}$ 、共振逃逸因子 $\beta_{1\mathrm{s} _ 4} = 0.01, \beta_{1\mathrm{s} _ 2} = 0.1$ ，仪器采用空气波长 $650\text{–}1100\,\mathrm{nm}$ 、 $8192$ 像素、曝光 $0.1\,\mathrm{s}$ 、已知暗计数 $d = 0.2\,\mathrm{counts/s} \times 0.1\,\mathrm{s} = 0.02\,\mathrm{counts/pixel}$ 。用直接正演（而非插值！）生成不在旧五节点库中的留出真值查询谱 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ ，在两种截面近阈值起始政策（`zero_onset` 与 `clipped_table`）下分别与五节点候选库 $\{1, 2, 3, 4, 5\}\,\mathrm{eV}$ 比对。

设去暗计数后的查询信号为 $\mathbf{y} = \mathbf{q} - d$ ，候选信号为 $\mathbf{x} = \mathbf{c} - d$ （支线辐亮度域 $d = 0$ ）。`deterministic_spectrum_distance.py::compare_saved_spectra` 定义了两种严格无权重、解析闭式的确定性距离：

1. **固定亮度平方和与相对 $L_2$ 距离**（同时利用幅度与谱形信息）：

   ```math
   \mathrm{SSE}_{\mathrm{fixed}} = \sum_i (y_i - x_i)^2, \qquad d_{\mathrm{fixed}} = \sqrt{\frac{\mathrm{SSE}_{\mathrm{fixed}}}{\sum_i y_i^2}}
   ```

2. **亮度补偿（剖析整体幅度）后的平方和与相对 $L_2$ 距离**（仅比较归一化谱形信息）：
   求最优非负标量缩放因子 $a$ 极小化 $\|\mathbf{y} - a\mathbf{x}\| _ 2^2$ ，求导立得唯一闭式解析解：

   ```math
   a = \max\!\left(0,\; \frac{\mathbf{x}^\mathrm{T}\mathbf{y}}{\mathbf{x}^\mathrm{T}\mathbf{x}}\right), \qquad \mathrm{SSE}_{\mathrm{profiled}} = \sum_i (y_i - a x_i)^2, \qquad d_{\mathrm{profiled}} = \sqrt{\frac{\mathrm{SSE}_{\mathrm{profiled}}}{\sum_i y_i^2}}
   ```

- **公式来源**：`src/arspectwin/identifiability/deterministic_spectrum_distance.py::compare_saved_spectra`；
- **关键仪器细节**：像素预测重建为 $d + a(\mathbf{c} - d)$ ——**已知暗计数 $d$ 绝不乘以亮度缩放因子 $a$**！同时，两种模式的归一化分母均统一固定为查询信号能量 $\|\mathbf{y}\| _ 2^2$ （绝不按候选强度改分母），且明确拒绝零信号、负信号及非有限输入。

实际计算结果揭示了一个令人拍案叫绝的**排序翻转现象**（数值取自 `docs/m2/m2_te2p5_holdout.zh.md` 已独立核验的真实保存产物）：

| 截面阈值政策 | 固定亮度首位节点 | 固定亮度像素相对 $L_2$ | 亮度补偿首位节点 | 最优亮度缩放因子 $a$ | 补偿后首位相对 $L_2$ | 补偿后次席 ( $2\,\mathrm{eV}$ ) 相对 $L_2$ |
|---|---:|---:|---:|---:|---:|---:|
| `zero_onset` | **$2\,\mathrm{eV}$** | $0.775436$ | **$3\,\mathrm{eV}$** | $0.351581$ | $0.079840$ | $0.085204$ |
| `clipped_table` | **$2\,\mathrm{eV}$** | $0.773789$ | **$3\,\mathrm{eV}$** | $0.353369$ | $0.088336$ | $0.092565$ |

（注：全部 29 条跃迁支线的辐亮度域给出完全一致的首位节点翻转，补偿后相对 $L_2$ 分别为 $0.079811$ 与 $0.088328$ 。）

如何从等离子体物理与可辨识性的角度解读这一翻转？
1. **幅度信息的指数陡峭性把固定亮度拉向 $2\,\mathrm{eV}$**：氩原子 $4\mathrm{p}$ 上能级激发阈值高达 $\sim 13\,\mathrm{eV}$ 。在 $T_{\mathrm{e}} \in [2, 3]\,\mathrm{eV}$ 区间，麦克斯韦电子尾部的激发速率系数随 $T_{\mathrm{e}}$ 呈强烈非线性凸增长—— $3\,\mathrm{eV}$ 下的绝对发射亮度大约是 $2.5\,\mathrm{eV}$ 的近 $3$ 倍（所以压低至匹配需要 $a \approx 0.35$ ）！在绝对亮度未放松的固定亮度比较中， $3\,\mathrm{eV}$ 因整体过亮产生巨大绝对误差，因而绝对幅度更接近的 $2\,\mathrm{eV}$ 胜出；
2. **归一化谱形信息的曲率把亮度补偿拉向 $3\,\mathrm{eV}$**：一旦通过解析因子 $a$ 剥离整体绝对亮度（这等价于真实实验中**缺乏绝对辐亮度定标、或中性氩密度/光程未知**的常见困境！）， $2.5\,\mathrm{eV}$ 的各谱线相对强度比分布反而略微更靠近 $3\,\mathrm{eV}$ 节点；
3. **严守科学认识论克制**：无论固定亮度选中 $2\,\mathrm{eV}$ 还是亮度补偿选中 $3\,\mathrm{eV}$ ，**两个被选中的节点都不是真实查询温度 $2.5\,\mathrm{eV}$**！而且在亮度补偿后， $3\,\mathrm{eV}$ 相对 $L_2$ 为 $7.98\%$ 、 $2\,\mathrm{eV}$ 为 $8.52\%$ ，两者仅相差约半个百分点——在没有噪声重复采样、没有放开 $n_{\mathrm{e}}$ 与 $\beta$ 自由变化的情况下，绝不能把“首位 $3\,\mathrm{eV}$ ”夸大为具有统计显著性的唯一温度解。这恰恰有力说明：在未知绝对光强的诊断中，离散粗网格检索极易受到幅度–谱形解耦效应的误导，必须辅以连续局部节点加密或可辨识性误差分析。

### 12.5.4 真实物理案例三：有符号残差归账——从像素误差追溯到谱线、上能级与碰撞供体

当我们在亮度补偿后看到 $2.5\,\mathrm{eV}$ 查询谱与近邻候选谱之间仍有约 $8\%$ 的相对 $L_2$ 残差时，一个优秀的光谱诊断研究者不会止步于一个笼统的标量分数，而会追问：**这 $8\%$ 的谱形差异究竟集中在哪几条谱线上？是正偏差还是负偏差？背后是哪几个上能级与碰撞供体通道驱动了这种温度敏感性？**

ArSpecTwin 在 `src/arspectwin/identifiability/spectral_residual_attribution.py` 中实现了严格无重拟合的**可加残差归账（Additive Residual Attribution）**算子：

1. **逐像元有符号残差与可加 SSE 份额**（`decompose_residual`，第 19–57 行）：
   给定外部已经算定且冻结的亮度系数 $a \ge 0$ （文档明确规定：*“`a` is supplied, never estimated”*，绝不在归账阶段偷偷重新拟合 $a$ ），计算去暗计数后的逐像元有符号残差、平方残差与归一化份额：

$$
r_p = (q_p - d) - a(c_p - d), \qquad \mathrm{SSE}_{\mathrm{tot}} = \sum_p r_p^2, \qquad w_p = \begin{cases} \dfrac{r_p^2}{\mathrm{SSE}_{\mathrm{tot}}}, & \mathrm{SSE}_{\mathrm{tot}} > 0 \\ 0, & \mathrm{SSE}_{\mathrm{tot}} = 0 \end{cases}
$$

   - **公式来源**：`src/arspectwin/identifiability/spectral_residual_attribution.py::decompose_residual`；
   - **数学与工程严谨性**：保留有符号残差 $r_p$ 可立即分辨某条谱线是“候选偏高（ $r_p < 0$ ）”还是“候选偏低（ $r_p > 0$ ）”；平方残差严格满足可加守恒 $\sum_p w_p = 1$ （且精确零残差时按约定返回零数组，杜绝 `0/0` 产生 `NaN`）。
2. **互斥波段窗口像素聚合**（`partition_wavelength_bands`，第 60–92 行）：
   给定严格单调递增的波段边界数组 `edges_nm`，通过 `np.searchsorted(edges, axis, side="right") - 1` 与末尾截断将每一个像素中心唯一、不重不漏地划归左闭右开区间 $[e_b, e_{b+1})$ （最后一个窗口闭区间包含右端点），再用 `np.bincount` 对 $r_p^2$ 精确加权求和。函数注释同样展现了极高的科学清醒：*“This is a disjoint detector-coordinate accounting, not a physical assignment to individual transitions.”*——波段像素归账仅是探测器坐标的严格会计划分，不等同于自动解卷积后的单跃迁物理归属。

将这一归账链条接入 ArSpecTwin 保存的机制诊断平台（参见 `docs/m2/m2_mechanism_platform.zh.md` 与 `docs/m2/m2_751_donor_budget.zh.md`，固定 $n_{\mathrm{e}} = 10^{16}\,\mathrm{m}^{-3}, \beta_{1\mathrm{s} _ 4}=0.01, \beta_{1\mathrm{s} _ 2}=0.1$ ，候选 $2.25/2.5/2.75\,\mathrm{eV}$ ），整条从宏观像元到微观碰撞的因果追溯链路豁然开朗：

```mermaid
flowchart LR
    A["探测器像素窗口 SSE 归账\n(spectral_residual_attribution.py)"] --> B["三大主导谱线\n811.5311 / 751.4652 / 750.3869 nm\n合计解释保存线域 SSE 约 81%–84%"]
    B --> C["上能级通量账本\n811 nm: 逐级激发占 47.5%–55.6%\n751 nm (2p5): 已建模直激占 98.6%–99.1%"]
    C --> D["4s 供体与混合敏感性\n811 主供体 1s5 流出以 4s 混合为主\n751 明确标出 1s4→2p5 缺项(不记物理零)"]
```

这个真实案例给科研工作者上了极其深刻的一课：
- **不同谱线对不同物理子网络敏感**： $811.5311\,\mathrm{nm}$ 的上能级在 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ 时约有一半（`zero_onset` 下 $55.63\%$ 、`clipped_table` 下 $47.53\%$ ）来自经由 $4\mathrm{s}$ 亚稳态（主供体 `1s5`）的逐级激发，因而对 $4\mathrm{s}$ 态混合速率与电子密度高度敏感（受控干预实验显示， $4\mathrm{s}$ 混合倍率在 $0.8 / 1.25$ 间变动即可使 $811\,\mathrm{nm}$ 线强变化约 $+10.42\%\text{–}12.00\%$ 与 $-8.63\%\text{–}10.04\%$ ）；而 $751.4652\,\mathrm{nm}$ （上能级 `2p5`）在当前已纳入网络中地态直接激发高达 $98.63\%\text{–}99.14\%$ 、已纳入逐级供给仅 $0.86\%\text{–}1.37\%$ ；
- **诚实记录模型缺项，区分“模型零”与“物理零”**：在 `docs/m2/m2_751_donor_budget.zh.md` 中，针对 `1s4 → 2p5` 缺失近阈值截面通道，软件将模型结构流量记为 `modeled_flux_s = 0`，但将其物理速率、物理流量与物理份额显式留空（`None`），拒绝把“模型未纳入”伪装成“物理上为零”，并明确警示不能把 $811\,\mathrm{nm}$ 的供体机制照搬套用于 $751\,\mathrm{nm}$ 或 $750\,\mathrm{nm}$ ；
- **通量占比不等于因果干预灵敏度**：在稳态矩阵 $M \mathbf{f} = \mathbf{0}$ 的反馈闭环中，修改某条通道不仅改变直接流入，还会通过供体消耗与逆向超弹性碰撞反馈至全网布居。因此，残差归账与通量账本用于定位“研究优先级”，真正的定量物理影响必须通过受控单因素或联合因果扰动实验来验证。

---

## 12.6 动手实验：Jacobian、SVD 弱方向与 Fisher 置信椭圆

本节配套实验脚本位于 `[lab12_fisher_and_degeneracy.py](./labs/lab12_fisher_and_degeneracy.py)`，完全基于仓库内置公开原子数据与通用仪器模板，无需私有数据或外部网络。请在项目根目录执行：

```powershell
.venv/Scripts/python.exe docs/textbook/labs/lab12_fisher_and_degeneracy.py
```

### 实验内容与观察引导

1. **中心差分步长敏感性验证**：调用 `finite_difference_jacobian` 在不同相对步长（如 $10^{-2}, 10^{-5}, 10^{-9}, 10^{-13}$ ）下计算 M1 计数域正演的 Jacobian，观察步长过大时的截断误差偏移与步长过小时的浮点舍入崩溃，亲眼印证 $h^\star \sim \epsilon_{\mathrm{mach}}^{1/3}$ 最优区间；
2. **SVD 奇异值谱与补偿弱方向解剖**：对固定线宽（2 参数）、自由线宽（3 参数）及含响应倾斜/连续谱斜率的联合模型调用 `svd_diagnostics` 与 `fisher_diagnostics`，打印奇异值、条件数、末位右奇异向量 $\mathbf{v} _ m$ 以及完整相关矩阵 $R$ ，识别哪几个参数联手形成最强补偿通道；
3. **秩亏防伪逆测试**：构造一个存在严格结构简并的人工正演模型（例如令观测谱仅依赖于两个参数的乘积或之和），调用 `fisher_diagnostics` 验证其返回 `numerical_rank < parameter_count`、`condition_number = inf` 且 `covariance is None`，对比若错误使用 `np.linalg.pinv` 会给出怎样的虚假有限标准差；
4. **单参数剖面似然与亮度投影对比**：运行 `profile_wls` 沿 $\ln T_{\mathrm{exc}}$ 扫描 $\Delta \chi^2_{\mathrm{prof}}$ 曲线并与 Fisher 局部抛物线 $\Delta \chi^2_{\mathrm{FIM}} = (\Delta \theta_k / \sigma_k)^2$ 叠加对比，直观检验局部二次近似在多大偏离范围内依然可信。

---

## 12.7 习题与思考题

1. **概念辨析（结构 vs. 实践可辨识性）**：给出低温氩 OES 诊断中各两个“结构不可辨识”与“实践不可辨识”的具体物理例子。对于你列举的实践不可辨识例子，提出切实可行的实验改进方案（例如更换光栅分辨率、扩展观测波段、增加标定灯或改变曝光策略），并说明其如何改变噪声加权 Jacobian 的奇异值谱。
2. **数值分析推导（中心差分最优步长）**：设光滑函数 $f(\theta)$ 的三阶导数满足 $|f'''(\theta)| \sim M$ ，浮点求值误差上界为 $\delta_f = \epsilon_{\mathrm{mach}}|f(\theta)|$ 。试严格推导中心差分近似 $\hat{f}'(\theta) = [f(\theta+h)-f(\theta-h)]/(2h)$ 的总误差上界 $E(h)$ ，求使 $E(h)$ 最小的精确最优步长 $h^\star$ 及其对应的最小可达导数误差量级 $E(h^\star)$ ，并与一阶前向差分的最优步长 $h_{\mathrm{fwd}}^\star \sim \epsilon_{\mathrm{mach}}^{1/2}$ 及精度量级作定量比较。
3. **线性代数与统计推导（方差膨胀因子与置信椭圆）**：对于二维满秩 Fisher 信息矩阵

   ```math
   F = \begin{pmatrix} F_{11} & F_{12} \\ F_{12} & F_{22} \end{pmatrix}
   ```

   显式求出逆矩阵 $C = F^{-1}$ 、边缘标准差 $\sigma_1, \sigma_2$ 以及相关系数 $R_{12}$ 。证明方差膨胀因子满足

   ```math
   \mathrm{VIF}_1 = \mathrm{VIF}_2 = \frac{1}{1 - R_{12}^2}
   ```

   计算当参数相关系数 $|R_{12}| = 0.99$ 时，联合反演的边缘标准差相比固定另一参数时的条件标准差膨胀了多少倍？若要通过增加曝光时间（假设散粒噪声主导，所有像元 $\sigma_p \propto t_{\mathrm{exp}}^{1/2}$ 而信号 $\mu_p \propto t_{\mathrm{exp}}$ ）把联合误差压回未相关时的水平，曝光时间需要延长多少倍？
4. **反例构造（Moore–Penrose 伪逆的误导性）**：考虑双参数模型 $\mu_p(\theta_1, \theta_2) = (\theta_1 + \theta_2) \phi_p$ （其中 $\sum_p \phi_p^2 / \sigma_p^2 = 100$ ）。写出其 $2 \times 2$ 奇异 Fisher 信息矩阵 $F$ 及其特征分解。分别计算：(a) $\theta_1$ 与 $\theta_2$ 各自真实的边缘不确定度；(b) 若盲目对 $F$ 取 Moore–Penrose 伪逆 $F^+$ 得到的对角元开方值 $\sqrt{(F^+) _ {11}}$ 与 $\sqrt{(F^+) _ {22}}$ ；(c) 可辨识组合量 $\theta_+ = \theta_1 + \theta_2$ 的精确方差。借此阐明为何 `fisher_diagnostics` 拒绝在秩亏时返回伪逆协方差。
5. **物理与几何分析（亮度补偿投影的几何意义）**：证明 12.5.3 节中 `compare_saved_spectra` 的亮度补偿平方和 $\mathrm{SSE} _ {\mathrm{profiled}}$ 在 $a > 0$ 时满足

   ```math
   \frac{\mathrm{SSE}_{\mathrm{profiled}}}{\|\mathbf{y}\|_2^2} = 1 - \cos^2\angle(\mathbf{x}, \mathbf{y}) = \sin^2\angle(\mathbf{x}, \mathbf{y})
   ```

   即亮度补偿相对 $L_2$ 距离精确等于去暗计数后查询谱向量 $\mathbf{y}$ 与候选谱向量 $\mathbf{x}$ 之间夹角的正弦值 $\sin\angle(\mathbf{x}, \mathbf{y})$ ！并结合 12.5.3 节 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ 留出实验数据（`zero_onset` 下 $3\,\mathrm{eV}$ 相对 $L_2 = 0.07984$ 、 $2\,\mathrm{eV}$ 相对 $L_2 = 0.08520$ ），计算 $2.5\,\mathrm{eV}$ 光谱向量与 $3\,\mathrm{eV}$ 、 $2\,\mathrm{eV}$ 光谱向量在高维像素空间中的夹角（以度为单位）。
6. **编程诊断作业（响应倾斜与背景斜率的耦合消融）**：参考 `src/arspectwin/identifiability/local.py` 与 `src/arspectwin/identifiability/profile.py`，搭建一个小型六参数合成实验：分别在“纯连续谱无发射线”和“连续谱 + 12 条 Ar I 发射线”两种条件下，计算 $(s_R, s_B)$ 二维子空间的 Fisher 信息矩阵与奇异值比 $\kappa$ 。定量展示离散发射谱线如何打破响应倾斜 $s_R$ 与连续谱斜率 $s_B$ 之间的共线简并，并检查引入 `ResponseTiltGaussianPrior`（ $\sigma_{\mathrm{prior}} = 0.05$ ）前后 $\sigma[\ln T_{\mathrm{exc}}]$ 的压缩幅度。

---

## 12.8 参考文献

1. Rao, C. R. (1945). Information and the accuracy attainable in the estimation of statistical parameters. *Bulletin of the Calcutta Mathematical Society*, 37, 81–91.
2. Cramér, H. (1946). *Mathematical Methods of Statistics*. Princeton University Press.
3. Raue, A., Kreutz, C., Maiwald, T., Bachmann, J., Schilling, M., Klingmüller, U., & Timmer, J. (2009). Structural and practical identifiability analysis of partially observed dynamical models by exploiting the profile likelihood. *Bioinformatics*, 25(15), 1923–1929.
4. Transtrum, M. K., Machta, B. B., Brown, K. S., Daniels, B. C., Myers, C. R., & Sethna, J. P. (2015). Perspective: Sloppiness and emergent theories in physics, biology, and beyond. *The Journal of Chemical Physics*, 143(1), 010901.
5. Golub, G. H., & Van Loan, C. F. (2013). *Matrix Computations* (4th ed.). Johns Hopkins University Press.
6. Wilks, S. S. (1938). The large-sample distribution of the likelihood ratio for testing composite hypotheses. *The Annals of Mathematical Statistics*, 9(1), 60–62.
7. ArSpecTwin Project Documentation: `docs/project_status.zh.md`, `docs/m2/m2_te2p5_holdout.zh.md`, `docs/m2/m2_mechanism_platform.zh.md`, `docs/m2/m2_751_donor_budget.zh.md`.

---

> [← 上一章：第 11 章 计数域参数反演与病态非线性优化](./ch11_count_domain_inversion.md) · [返回总目录](./README.md) · [下一章：第 13 章 实验物理的科学认识论：门禁、盲测与旁路学习 →](./ch13_experimental_epistemology_gates.md)
