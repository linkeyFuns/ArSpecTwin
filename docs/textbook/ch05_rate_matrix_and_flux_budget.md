> [← 上一章：第 4 章 从玻尔兹曼近似到约化 CR 网络](./ch04_boltzmann_to_reduced_cr.md) · [返回总目录](./README.md) · [下一章：第 6 章 自发辐射、光学薄光谱与五大物理线型展宽 →](./ch06_emission_and_line_broadening.md)

# 第 5 章｜奇异速率矩阵的数值求解与物理机制归账

> **本章学科坐标**：等离子体物理（● 核心）· 科学计算（● 核心）· 实验物理与诊断（● 核心）· 软件工程（○ 支撑）  
> **核心代码锚点**：`src/arspectwin/kinetics/system.py` · `src/arspectwin/kinetics/population_flux_budget.py` · `src/arspectwin/kinetics/rate_population_change.py` · `src/arspectwin/kinetics/population_balance_change.py` · `src/arspectwin/kinetics/mixing_perturbation.py` · `src/arspectwin/identifiability/factor_interaction.py`  
> **配套动手实验**：[lab05_singular_rate_matrix.py](./labs/lab05_singular_rate_matrix.py)

---

## 本章学习目标

在第 4 章中，我们将低温氩（ $\mathrm{Ar\ I}$ ）原子能级体系约化为由基态（`3p6`）、4 个 $4s$ 态（两个亚稳态 `1s5`、`1s3` 与两个共振态 `1s4`、`1s2`）及 10 个 $4p$ 态（`2p1`–`2p10`）构成的 15 态 139 过程碰撞–辐射（Collisional–Radiative, CR）网络。然而，写出物理速率过程清单只是前半程。把 139 条跨度达 8 个数量级的转移速率装配成线性代数系统并求出可靠的稳态布居，再用这组布居追查每一条发射线背后的物理驱动机制，还会遭遇三道截然不同却彼此紧扣的科学难关：

1. **数学奇异性与病态数值尺度**：粒子数守恒使闭合速率矩阵天然秩亏（rank-deficient），而自发辐射速率（ $10^7\text{–}10^8\,\mathrm{s}^{-1}$ ）、电子碰撞速率（ $10^1\text{–}10^5\,\mathrm{s}^{-1}$ ）与无量纲归一化约束（量级 $1$ ）直接混拼，会使条件数（condition number）暴涨至双精度浮点运算的危险边界；
2. **从“能算出数”到“数值可审计”**：如何借助列主元 QR 分解（rank-revealing pivoted QR factorization）、行 $L_2$ 范数平衡缩放（row equilibration）以及三道求解后防线（原始系统残差、条件数记录与非负容差守卫），防止数值求解器把错误或负布居静默吞掉；
3. **从“静态通量归账”到“因果干预诊断”**：求解出稳态布居 $\mathbf{f}$ 后，如何通过供体通量账本（donor flux budget）把上能级填充拆解到每个供体态与过程族，以及为什么**通量占比绝不等同于因果灵敏度（causal intervention sensitivity）**，在强耦合网络中甚至会出现“直接供体占比为零的过程强烈支配发射线强度”和“单因素倍率乘积失效”的反直觉现象。

学完本章后，读者将能够：
- 严格证明闭合线性速率矩阵的 Metzler 结构、列和守恒性与 $\mathrm{rank}(\mathbf{M}) = N - 1$ 奇异性；
- 推导行 $L_2$ 平衡左预条件不改变精确解但显著压降条件数的数学机制，并逐行理解 `src/arspectwin/kinetics/system.py` 的实现细节；
- 独立构造任意上能级的供体通量账本与端点速率–布居对称分解，严格区分“代数归账”与“物理因果”；
- 复盘 ArSpecTwin 在 751 nm 供体账本、 $4s$ 混合受控扰动（ $\alpha \in \{0.8, 1.25\}$ ）与联合工况非乘法性（JC1–JC3）中的实测数值证据与科学边界。

---

## 5.1 线性速率方程的数学结构

### 5.1.1 列布居约定与速率矩阵装配

对于由 $N$ 个离散原子态 $\{1, 2, \dots, N\}$ 构成的线性约化 CR 网络（在 ArSpecTwin M2 主链中 $N = 15$ ），记状态 $i$ 的数密度为 $n_i(t)$ （单位： $\mathrm{m}^{-3}$ ），构成列向量 $\mathbf{n}(t) = [n_1(t), n_2(t), \dots, n_N(t)]^{\mathrm{T}} \in \mathbb{R}^N_{\ge 0}$ 。在给定电子温度 $T_{\mathrm{e}}$ 、电子密度 $n_{\mathrm{e}}$ 与共振辐射逃逸因子 $\beta$ 的准稳态背景假设下，网络内每个过程均表现为对出发态布居的一阶线性转移率 $r_p \ge 0$ （单位： $\mathrm{s}^{-1}$ ）：
- 电子碰撞激发、退激发与 $4s$ 混合过程的一阶速率为 $r_p = n_{\mathrm{e}} k_p(T_{\mathrm{e}})$ ，其中 $k_p$ 为麦克斯韦平均速率系数（单位： $\mathrm{m^3\,s^{-1}}$ ）；
- 自发光学辐射过程的一阶速率为爱因斯坦自发跃迁概率 $r_p = A_{ul}$ （单位： $\mathrm{s}^{-1}$ ）；
- 共振态有效回落过程的一阶速率为 $r_p = \beta_u A_{u\to 0}$ （单位： $\mathrm{s}^{-1}$ ）。

若系统还存在指向模型外部（`to_state = None`）的显式损失通道（总损失率 $L_i \ge 0$ ，单位： $\mathrm{s}^{-1}$ ）以及外部注入源项 $\mathbf{s} \in \mathbb{R}^N_{\ge 0}$ （单位： $\mathrm{m^{-3}\,s^{-1}}$ ），则粒子数随时间演化的主方程（master equation）写作：

$$
\frac{\mathrm{d}\mathbf{n}}{\mathrm{d}t} = \mathbf{M}\mathbf{n} + \mathbf{s}
$$

> **公式溯源与边界声明（线性速率方程）**：
> - **来源**：Fujimoto (2004) *Plasma Spectroscopy* §3.2；Kunze (2009) *Introduction to Plasma Spectroscopy* §5；ArSpecTwin 实现见 `src/arspectwin/kinetics/system.py` 文件头注释与 `assemble_rate_matrix`。
> - **SI 单位**： $\mathbf{n}$ 为 $\mathrm{m}^{-3}$ （或无量纲归一化布居分数 $\mathbf{f} = \mathbf{n}/n_{\mathrm{tot}}$ ）， $\mathbf{M}$ 的矩阵元为 $\mathrm{s}^{-1}$ ， $\mathbf{s}$ 为 $\mathrm{m^{-3}\,s^{-1}}$ （归一化形式下为 $\mathrm{s}^{-1}$ ）， $t$ 为 $\mathrm{s}$ 。
> - **适用条件**：零维空间均匀介质；电子密度 $n_{\mathrm{e}}$ 与电子能量分布函数（EEDF）视为外部给定背景，不含两体激发态–激发态非线性碰撞（如亚稳态–亚稳态潘宁电离 $n_{4s}^2$ 项）；光学厚度效应仅由外给逃逸因子 $\beta$ 线性化近似。

ArSpecTwin 严格采用**列布居约定（column-population convention）**装配速率矩阵 $\mathbf{M} \in \mathbb{R}^{N\times N}$ ：从状态 $i$ 出发、指向状态 $j$ （ $j \neq i$ ）的每一个过程，都将每秒每单位体积移出 $r_p n_i$ 的粒子并注入状态 $j$ 。因此矩阵元定义为：

$$
M_{ji} = \sum_{p:\, i \to j} r_p \ge 0 \quad (j \neq i), \qquad M_{ii} = -\sum_{j \neq i} M_{ji} - L_i \le 0
$$

初学者极易把行指标与列指标写反（即误用马尔可夫链教材中常见的行向量左乘约定 $\frac{\mathrm{d}\mathbf{n}^{\mathrm{T}}}{\mathrm{d}t} = \mathbf{n}^{\mathrm{T}}\mathbf{Q}$ ，其中 $\mathbf{Q} = \mathbf{M}^{\mathrm{T}}$ ）。在列布居约定下，**第 $i$ 列完整描述状态 $i$ 的所有流出通道**：对角元 $M_{ii}$ 为状态 $i$ 总流出速率的负值，非对角元 $M_{ji}$ 为状态 $i$ 注入状态 $j$ 的速率；而**第 $j$ 行完整描述状态 $j$ 的净收支方程**——正项来自其他状态流入 $j$ ，唯一负项 $M_{jj} n_j$ 是 $j$ 的全部流出。`tests/test_kinetics.py::test_rate_matrix_uses_documented_column_convention` 以一条 $a \to b$ （速率 $4.0\,\mathrm{s}^{-1}$ ）过程专门锁定了这一符号与转置约定：

$$
\mathbf{M} = \begin{pmatrix} -4.0 & 0.0 \\ 4.0 & 0.0 \end{pmatrix}
$$

### 5.1.2 Metzler 矩阵、列和守恒与必然秩亏

从矩阵分析视角看，按上述规则构造的速率矩阵 $\mathbf{M}$ 具有一组极为优美的结构性质：

1. **Metzler 矩阵（Metzler matrix）性质**：所有非对角元非负（ $M_{ji} \ge 0$ 对一切 $j \neq i$ ）。在连续时间动力系统中，Metzler 矩阵生成正半群 $\mathrm{e}^{\mathbf{M}t} \ge 0\,(t \ge 0)$ ，这保证了只要初值 $\mathbf{n}(0) \ge \mathbf{0}$ 且源项 $\mathbf{s} \ge \mathbf{0}$ ，任意时刻的精确解 $\mathbf{n}(t)$ 都严格保持非负——物理上粒子数密度绝不可能变成负数。
2. **闭合系统的列和守恒**：当模型不包含任何指向外部的损失过程（ $L_i = 0,\,\forall i$ ）且无外部注入（ $\mathbf{s} = \mathbf{0}$ ）时，对任意一列 $i$ 求和得：

$$
\sum_{j=1}^{N} M_{ji} = M_{ii} + \sum_{j \neq i} M_{ji} = 0 \quad \Longleftrightarrow \quad \mathbf{1}^{\mathrm{T}} \mathbf{M} = \mathbf{0}^{\mathrm{T}}
$$

其中 $\mathbf{1} = [1, 1, \dots, 1]^{\mathrm{T}} \in \mathbb{R}^N$ 。对主方程左乘 $\mathbf{1}^{\mathrm{T}}$ 立即给出总粒子数守恒定律：

$$
\frac{\mathrm{d}}{\mathrm{d}t}\left(\sum_{i=1}^N n_i(t)\right) = \mathbf{1}^{\mathrm{T}}\frac{\mathrm{d}\mathbf{n}}{\mathrm{d}t} = \mathbf{1}^{\mathrm{T}}\mathbf{M}\mathbf{n} = 0
$$

这一物理守恒律直接带来一个无法绕开的代数后果：向量 $\mathbf{1} \neq \mathbf{0}$ 属于 $\mathbf{M}^{\mathrm{T}}$ 的零空间，这意味着 $\mathbf{M}$ 的 $N$ 个行向量线性相关，因而**闭合速率矩阵必然奇异（singular）**：

$$
\det(\mathbf{M}) = 0, \qquad \mathrm{rank}(\mathbf{M}) \le N - 1
$$

3. **不可约性与唯一稳态**：若网络对应的有向转移图是强连通的（strongly connected，即任意两个状态之间均存在正速率的有向路径，数学上称 $\mathbf{M}$ 为不可约 Metzler 矩阵，irreducible Metzler matrix），则令 $\alpha = \max_i |M_{ii}| > 0$ ，非负矩阵 $\mathbf{P} = \mathbf{I} + \alpha^{-1}\mathbf{M}$ 是列随机且不可约的。根据 **Perron–Frobenius 定理**（Berman & Plemmons 1994, Chapter 2；Horn & Johnson 2013, §8.4）， $\mathbf{P}$ 的谱半径 $\rho(\mathbf{P}) = 1$ 是单重特征值，对应严格正的右特征向量 $\mathbf{f} > \mathbf{0}$ 。等价地， $\mathbf{M}$ 具有严格单一的零特征值（其余 $N - 1$ 个特征值实部均严格小于零），因此：

$$
\mathrm{rank}(\mathbf{M}) = N - 1, \qquad \dim\ker(\mathbf{M}) = 1
$$

> **公式溯源与边界声明（闭合稳态唯一性条件）**：
> - **来源**：Perron–Frobenius 定理在连续时间有限状态马尔可夫生成元上的标准推论（Berman & Plemmons 1994; Meyer 2000 §8.3）。
> - **适用条件**：闭合网络（ $L_i = 0, \mathbf{s} = \mathbf{0}$ ）且有向图强连通（或仅有单一闭合终态强连通分量且所有瞬态均能到达之）。
> - **反例与失效情形**：若网络存在两个互不连通的闭合子集（例如关闭全部激发过程或某孤立态无任何连边），则零特征值重数等于闭合连通分量个数 $c \ge 2$ ，此时 $\mathrm{rank}(\mathbf{M}) = N - c < N - 1$ ，仅靠一条总密度守恒约束无法确定各子集间的粒子分配比例。

在 ArSpecTwin M2 基准网络（15 态 139 过程）中，28 条基态正逆碰撞、29 条 $4p \to 4s$ 自发辐射、2 条 $4s \to \text{ground}$ 共振净回落、68 条 $4s \leftrightarrow 4p$ 逐级正逆碰撞以及 12 条 $4s$ 内部正逆混合将全部 15 个态连成强连通图，严格满足 $\mathrm{rank}(\mathbf{M}) = 14 = N - 1$ 。为了从一维零空间 $\ker(\mathbf{M}) = \mathrm{span}\{\mathbf{f}\}$ 中挑出唯一物理稳态解，必须补充一条加权密度守恒约束：

$$
\mathbf{M}\mathbf{n} = \mathbf{0}, \qquad \mathbf{w}^{\mathrm{T}}\mathbf{n} = n_{\mathrm{tot}}
$$

在归一化分数表示中取 $\mathbf{w} = \mathbf{1}$ 、 $n_{\mathrm{tot}} = 1$ ，即 $\sum_{i=1}^N f_i = 1$ 。

4. **开放源–汇系统对照**：相反，当网络存在足够覆盖所有强连通分量的显式外部损失（ $L_i > 0$ ）并由外源 $\mathbf{s} \ge \mathbf{0}$ 驱动时， $-\mathbf{M}$ 成为非奇异 **M-矩阵（M-matrix）**（满足弱对角占优且每连通分量至少有一列严格对角占优），此时 $\mathrm{rank}(\mathbf{M}) = N$ ， $\mathbf{M}^{-1} \le 0$ 逐元素非正，直接求解 $\mathbf{M}\mathbf{n} = -\mathbf{s}$ 即可获得唯一非负稳态 $\mathbf{n} = (-\mathbf{M})^{-1}\mathbf{s} \ge \mathbf{0}$ ，无需附加总密度约束。这一情形同样被 `src/arspectwin/kinetics/system.py::solve_population` 在 `constraint=None` 分支原生支持。

---

## 5.2 为什么朴素线性求解会失败

理解了 $\mathrm{rank}(\mathbf{M}) = N - 1$ 后，许多研究生在编写第一个 CR 求解器时，往往会写下如下两行看似“理所当然”的“朴素方案”：
1. 把闭合矩阵的第 0 行（或最后一行）直接覆盖为全 $1$ 向量 $\mathbf{1}^{\mathrm{T}}$ ，右端对应分量设为 $n_{\mathrm{tot}}$ ；
2. 直接调用 `np.linalg.solve(A, b)` 输出布居向量。

在教科书的 2 态或 3 态玩具算例中，这种写法几乎每次都能算出正确答案。然而，一旦进入真实低温氩 CR 网络，朴素方案会从**数值尺度**与**拓扑结构**两个维度同时崩塌。

### 5.2.1 跨十余量级的病态尺度与条件数爆炸

考察 ArSpecTwin 15 态氩网络在典型低温放电条件（ $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ 、 $n_{\mathrm{e}} = 10^{16}\,\mathrm{m}^{-3}$ 、 $\beta_{1s4} = 0.01$ 、 $\beta_{1s2} = 0.1$ ）下的各行量级分布：

| 方程行所属状态族 | 主导速率物理过程 | 矩阵行 $L_2$ 范数量级（ $\mathrm{s}^{-1}$ ） | 相对归一化约束行的尺度比 |
|---|---|---:|---:|
| $4p$ 激发态（`2p1`–`2p10`） | 自发光学辐射 $A_{ul}$ | $3\times 10^7\text{–}5\times 10^7$ | $\sim 10^7\text{–}10^8$ |
| $4s$ 共振态（`1s4`, `1s2`） | 有效共振辐射 $\beta A_{\mathrm{res}}$ | $10^6\text{–}5\times 10^7$ | $\sim 10^6\text{–}10^8$ |
| $4s$ 亚稳态（`1s5`, `1s3`） | 电子碰撞混合与逐级激发 $n_{\mathrm{e}} k$ | $10^3\text{–}10^5$ | $\sim 10^3\text{–}10^5$ |
| 基态（`3p6`） | 基态碰撞激发 $n_{\mathrm{e}} k_{0\to j}$ | $10^1\text{–}10^3$ | $\sim 10^1\text{–}10^3$ |
| 归一化约束行 | 权重向量 $\mathbf{w}^{\mathrm{T}} = \mathbf{1}^{\mathrm{T}}$ | $\sqrt{15} \approx 3.87$ （无量纲） | $1$ |

当量级高达 $5\times 10^7$ 的辐射速率行与量级仅为 $1$ 的归一化约束行直接拼入同一系数矩阵 $\mathbf{A}$ 时，矩阵最大奇异值 $\sigma_{\max}(\mathbf{A})$ 被辐射行拉高至 $\sim 10^8$ ，而最小奇异值 $\sigma_{\min}(\mathbf{A})$ 被约束行与慢速基态耦合共同压低至 $\sim 10^{-4}$ 甚至更小（在低 $n_{\mathrm{e}} = 10^{14}\,\mathrm{m}^{-3}$ 或高辐射率态下可达 $10^{-6}$ 以下）。于是未缩放矩阵的 2-范数条件数：

$$
\kappa_2(\mathbf{A}) = \|\mathbf{A}\|_2 \|\mathbf{A}^{-1}\|_2 = \frac{\sigma_{\max}(\mathbf{A})}{\sigma_{\min}(\mathbf{A})}
$$

极易膨胀至 $10^{11}\text{–}10^{14}$ 。在 IEEE 754 双精度浮点数（机器精度 $\epsilon_{\mathrm{mach}} \approx 2.22 \times 10^{-16}$ ）下，高斯消元（LU 分解）解的相对误差上界受制于 $\kappa_2(\mathbf{A}) \cdot \epsilon_{\mathrm{mach}}$ 。更致命的是，氩原子在低温等离子体中超过 $99.9\%$ 的粒子停留在基态（ $f_{\mathrm{ground}} \approx 1$ ），而 $4p$ 上能级归一化布居仅为 $f_{4p} \sim 10^{-10}\text{–}10^{-7}$ 。即便整个解向量的全局相对误差 $\|\delta\mathbf{f}\| _ 2 / \|\mathbf{f}\| _ 2$ 看起来只有 $10^{-6}$ ，落到绝对值仅 $10^{-9}$ 的 $4p$ 激发态上，误差幅值已比信号本身大出三个数量级——直接导致某些 $4p$ 态算出荒谬的**负布居**或完全失真的发射线强度比！

### 5.2.2 硬编码替换“第 0 行”或“最后一行”的拓扑陷阱

即使读者给矩阵做了缩放，**硬编码替换固定行号**（例如永远写 `A[0, :] = 1.0` 或 `A[-1, :] = 1.0`）依然埋藏严重隐患。原因在于：一个秩为 $N - 1$ 的矩阵，并非“删掉任意一行都剩下满秩的 $N - 1$ 行”。

考虑一个由 3 个状态 `(a, b, c)` 构成的混合网络（在 `system.py` 中完全合法）：子块 `{a, b}` 内部闭合循环（ $a \leftrightarrow b$ ，速率均为 $10\,\mathrm{s}^{-1}$ ），而状态 `c` 存在一条显式外部损失通道（`to_state=None`，速率 $L_c = 1\,\mathrm{s}^{-1}$ ）。其列布居速率矩阵为：

$$
\mathbf{M}_{\mathrm{mix}} = \begin{pmatrix}
-10 & 10 & 0 \\
10 & -10 & 0 \\
0 & 0 & -1
\end{pmatrix}
$$

容易验证 $\mathrm{rank}(\mathbf{M} _ {\mathrm{mix}}) = 2 = N - 1$ ，其左零空间由 $\mathbf{u} = (1, 1, 0)^{\mathrm{T}}$ 张成——即线性相关只发生在第 0 行与第 1 行之间，第 2 行 `[0, 0, -1]` 则是**唯一独立钉死 $n_c = 0$ 的方程**。如果程序硬编码替换最后一行（第 2 行）为归一化约束 `[1, 1, 1]`，得到：

$$
\mathbf{A}_{\mathrm{bad}} = \begin{pmatrix}
-10 & 10 & 0 \\
10 & -10 & 0 \\
1 & 1 & 1
\end{pmatrix}
$$

第 0 行与第 1 行之和依然为零，导致 $\det(\mathbf{A} _ {\mathrm{bad}}) = 0$ 、 $\mathrm{rank}(\mathbf{A} _ {\mathrm{bad}}) = 2 < 3$ ——替换后的方程组**严格奇异，彻底求解失败**！

即便是在全闭合网络（ $\mathbf{1}^{\mathrm{T}}\mathbf{M} = \mathbf{0}^{\mathrm{T}}$ ，理论上在精确实数域中删去任一行均保持秩 $N - 1$ ）中，硬编码替换固定行依然会在浮点运算下埋雷：当网络存在弱耦合双团簇，或使用非全一的加权密度约束 $\mathbf{w}^{\mathrm{T}}\mathbf{n} = n_{\mathrm{tot}}$ 时，若盲目删去恰好与其余行近乎正交、或与 $\mathbf{w}^{\mathrm{T}}$ 夹角过小的行，会导致替换后矩阵条件数暴增数个数量级。因此，稳健的科学计算内核**绝不能靠猜测行号来消去冗余方程**，而必须交由数值线性代数算法，根据矩阵本身的几何结构自动找出“最线性相关、冗余度最高”的那一行。

---

## 5.3 数值线性代数核心解剖：精读 `system.py`

ArSpecTwin 把上述全部数值线性代数防线浓缩在不足 200 行的核心模块 `src/arspectwin/kinetics/system.py` 中。本节逐行解剖其契约设计、算法步骤与数学证明。

### 5.3.1 数据契约与 `assemble_rate_matrix` 的前置防线

模块定义了四个不可变数据类（`@dataclass(frozen=True)`），把“合法物理输入”和“可审计求解输出”焊死在类型边界上：

- `RateProcess`（第 18–35 行）：封装单条过程 `process_id`、`from_state`、`to_state: str | None`、`rate_s` 以及溯源分类字段 `process_group`、`process_type`。在 `__post_init__` 中强制执行三条物理不变式：
  1. 身份字段非空；
  2. **禁止自环**（`self.to_state == self.from_state` 立即抛 `ValueError`，因为态到自身的跃迁不产生净布居转移，却会虚假抬高通量账本中的流入与流出总额）；
  3. 速率必须有限且非负（`np.isfinite(self.rate_s)` 且 `self.rate_s >= 0.0`），杜绝 NaN、无穷大或负速率破坏 Metzler 结构。
- `RateSystem`（第 37–57 行）：封装 `state_ids`、`matrix_s` 与 `source_m3_s`，强制校验状态 ID 非空唯一、矩阵形状 $(N, N)$ 、源向量形状 $(N,)$ 、全部有限且源项非负。
- `PopulationConstraint`（第 59–74 行）：封装 `total_density_m3 > 0` 与可选的一维权重向量 `weights`（至少有一个非零分量）。
- `PopulationSolution`（第 76–83 行）：除了最终布居 `population_m3`，**强制附带四项诊断量**：`residual_m3_s`、`relative_residual`、`condition_number` 与 `rank`，让任何上游调用者都无法“只拿布居、不看健康度”。

`assemble_rate_matrix`（第 85–116 行）按列布居约定装配矩阵，核心循环极为紧凑：

```python
for process in processes:
    if process.process_id in process_ids:
        raise ValueError(f"duplicate process ID: {process.process_id}")
    process_ids.add(process.process_id)
    if process.from_state not in index:
        raise ValueError(f"unknown process source state: {process.from_state}")
    if process.to_state is not None and process.to_state not in index:
        raise ValueError(f"unknown process target state: {process.to_state}")
    source_index = index[process.from_state]
    matrix[source_index, source_index] -= process.rate_s
    if process.to_state is not None:
        target_index = index[process.to_state]
        matrix[target_index, source_index] += process.rate_s
```

注意两条关键工程设计：
1. **重复过程 ID 显式报错**：防止脚本重复拼接某组截面（例如把 `4s` 混合或某条共振线加两遍）却悄无声息地把速率翻倍；
2. **显式损失统一落入对角元**：当 `process.to_state is None` 时，仅执行 `matrix[source_index, source_index] -= process.rate_s`，列和变为 $-L_i < 0$ ，自然过渡到开放源–汇方程。

### 5.3.2 列主元经济型 QR 分解定位冗余行

进入核心求解函数 `solve_population`（第 128–193 行）。当调用者传入 `constraint` 时，函数首先检查 `matrix_rank = int(np.linalg.matrix_rank(matrix))` 是否严格等于 $N - 1$ （第 150–152 行）：若小于 $N - 1$ ，说明网络存在多个解耦子集，单条约束无法定解，直接报错；若等于 $N$ ，说明原系统本身已满秩（例如存在外部损失），强行覆盖一行会破坏原有守恒平衡，同样拒绝。

随后是全模块最精妙的两行代码（第 160–161 行）：

```python
_, _, row_pivots = qr(matrix.T, pivoting=True, mode="economic")
dependent_row = int(row_pivots[matrix_rank])
```

为什么对转置矩阵 $\mathbf{M}^{\mathrm{T}}$ 做**带列主元的 QR 分解（QR factorization with column pivoting）**就能精准锁定最线性相关的行？给出其线性代数机理：

对矩阵 $\mathbf{B} = \mathbf{M}^{\mathrm{T}} \in \mathbb{R}^{N\times N}$ 执行 Householder 列主元 QR 分解（Businger–Golub 算法，详见 Golub & Van Loan 2013 §5.4.2），得到正交矩阵 $\mathbf{Q}$ 、上三角矩阵 $\mathbf{R}$ 与列置换矩阵 $\mathbf{P}$ 满足：

$$
\mathbf{M}^{\mathrm{T}}\mathbf{P} = \mathbf{Q}\mathbf{R}, \qquad |R_{11}| \ge |R_{22}| \ge \dots \ge |R_{NN}| \ge 0
$$

置换矩阵 $\mathbf{P}$ 将 $\mathbf{M}^{\mathrm{T}}$ 的各列（亦即**原矩阵 $\mathbf{M}$ 的各行**）按每一步正交投影后的剩余欧几里得范数从大到小排序：
- 索引 `row_pivots[0]` 对应行范数最大的方程（在氩 CR 网络中通常是某个 $4p$ 辐射态方程）；
- 在选定前 $k$ 个主元行后，第 $k+1$ 步总是挑选**在已选行子空间正交补上投影范数最大**的行，即几何上最独立的新方程；
- 当 $\mathrm{rank}(\mathbf{M}) = r = N - 1$ 时，前 $r$ 个索引 `row_pivots[0 : r]` 构成条件最优的极大线性无关行组，而排在最后的索引 `dependent_row = int(row_pivots[matrix_rank])` 对应的对角元 $|R_{NN}| \approx 0$ ，恰是**能被其余 $N - 1$ 行以最稳健线性组合精确表出的那一条冗余方程**。

> **为什么不用完整的 SVD 来找相关行？**  
> 奇异值分解（SVD）给出的是正交基的线性组合（左奇异向量 $\mathbf{u} _ N$ ），并不能直接指出删除哪一条**原始坐标行**最稳健；而列主元 QR 直接在原始行索引集合上做贪心最大体积子集选择，时间复杂度仅 $O(N^3)$ （且系数远低于 SVD），返回可直接用于数组下标替换的整数行号 `dependent_row`。此外，`mode="economic"` 避免冗余分配，在方阵情形下等价于标准分解。

### 5.3.3 行 $L_2$ 范数平衡缩放的数学证明与条件数压降

定位 `dependent_row` 后，代码用约束向量 $\mathbf{w}^{\mathrm{T}}$ 与目标密度 $n_{\mathrm{tot}}$ 替换该行，构成约束系统 $\mathbf{A}\mathbf{n} = \mathbf{b}$ （第 162–165 行），紧接着立即执行**行 $L_2$ 范数平衡缩放（row $L_2$ equilibration）**（第 166–173 行）：

```python
row_scale = np.linalg.norm(constrained_matrix, axis=1)
if np.any(row_scale == 0.0):
    raise ValueError("constrained rate system still contains an empty equation")
solved_matrix = constrained_matrix / row_scale[:, np.newaxis]
solved_rhs = constrained_rhs / row_scale
if np.linalg.matrix_rank(solved_matrix) < solved_matrix.shape[0]:
    raise ValueError("population constraint does not make the rate system unique")
population = np.linalg.solve(solved_matrix, solved_rhs)
```

下面给出该步骤的严格数学证明与条件数界分析。

**定理 5.1（对角左预条件的不变性与近似最优条件数）**  
设 $\mathbf{A} \in \mathbb{R}^{N\times N}$ 非奇异，记其第 $i$ 行向量为 $\mathbf{a} _ i^{\mathrm{T}}$ ，定义正定对角缩放矩阵：

$$
\mathbf{D} = \mathrm{diag}\bigl(\|\mathbf{a}_1\|_2,\; \|\mathbf{a}_2\|_2,\; \dots,\; \|\mathbf{a}_N\|_2\bigr), \qquad d_i = \|\mathbf{a}_i\|_2 > 0
$$

将线性方程组 $\mathbf{A}\mathbf{x} = \mathbf{b}$ 左乘 $\mathbf{D}^{-1}$ ，得到行平衡系统：

$$
\tilde{\mathbf{A}}\mathbf{x} = \tilde{\mathbf{b}}, \qquad \tilde{\mathbf{A}} = \mathbf{D}^{-1}\mathbf{A}, \qquad \tilde{\mathbf{b}} = \mathbf{D}^{-1}\mathbf{b}
$$

则有：

1. **精确解完全不变**：因为 $\mathbf{D}^{-1}$ 可逆，对任意向量 $\mathbf{x} \in \mathbb{R}^N$ ，

$$
\tilde{\mathbf{A}}\mathbf{x} = \tilde{\mathbf{b}} \iff \mathbf{D}^{-1}(\mathbf{A}\mathbf{x} - \mathbf{b}) = \mathbf{0} \iff \mathbf{A}\mathbf{x} = \mathbf{b}
$$

即两方程组拥有完全相同的精确解 $\mathbf{x}^\ast = \mathbf{A}^{-1}\mathbf{b}$ 。

2. **van der Sluis 近最优条件数定理**：在所有正对角左缩放矩阵 $\mathcal{D} _ + = \{\mathrm{diag}(c_1, \dots, c_N) : c_i > 0\}$ 中，使每行 $L_2$ 范数归一化的缩放矩阵 $\mathbf{D}^{-1}$ 满足（van der Sluis 1969, Theorem 3.5; Higham 2002, Theorem 7.5）：

$$
\kappa_2(\mathbf{D}^{-1}\mathbf{A}) \le \sqrt{N} \inf_{\mathbf{C} \in \mathcal{D}_+} \kappa_2(\mathbf{C}\mathbf{A})
$$

> **公式溯源与边界声明（行 $L_2$ 平衡缩放）**：
> - **来源**：van der Sluis (1969), *Condition numbers and equilibration of matrices*, *Numerische Mathematik* **14**, 14–23；Higham (2002) *Accuracy and Stability of Numerical Algorithms* (2nd ed.) §7.3；实现见 `src/arspectwin/kinetics/system.py` 第 166–173 行。
> - **量纲含义**：将第 $i$ 行（单位 $\mathrm{s}^{-1}$ ）除以其行 $L_2$ 范数（单位 $\mathrm{s}^{-1}$ ），以及将约束行（无量纲）除以其行范数 $\sqrt{N}$ ，使平衡矩阵 $\tilde{\mathbf{A}}$ 的**全部元素变为无量纲纯数**，且每一行的欧几里得长度严格为 $1$ ，从而彻底消除了物理单位与速率尺度混搭引起的虚假病态性。
> - **局限性说明**：左行缩放只能消除**行间尺度失衡**（即不同能级总衰减寿命的悬殊差距，以及速率行与约束行的量纲差），不能消除因**列间尺度悬殊**或物理网络自身近乎解耦引起的固有病态性；若未来扩展至含极低布居高激发态或强刚性电离链的超大型 CR 网络，还可进一步引入双侧 Ruiz 迭代缩放（Ruiz scaling）或对数/参考布居变量替换。

在 15 态氩 CR 网络中， $\sqrt{N} = \sqrt{15} \approx 3.87$ ，这意味着简单的行 $L_2$ 归一化就已经逼近了一切对角行预条件所能达到的理论最优条件数！如图 5.1 所示，对典型低温氩 15 态奇异速率矩阵施加行 $L_2$ 平衡缩放后，矩阵条件数可从原始未缩放约束系统的 $10^8\text{–}10^{12}$ 骤降 5 至 7 个数量级，跌落至易于双精度精确求解的温和区间，进而稳定恢复出跨越近十个数量级的 15 态稳态布居谱（基态 $\sim 1$ 、 $4s$ 亚稳态 $\sim 10^{-5}\text{–}10^{-4}$ 、 $4s$ 共振态 $\sim 10^{-7}\text{–}10^{-6}$ 、 $4p$ 激发态 $\sim 10^{-10}\text{–}10^{-8}$ ）。

![图 5.1 奇异速率矩阵的行平衡缩放前后条件数对比与 15 态稳态布居](./figures/png/tb05_rate_matrix_equilibration.png)

细心的读者还会注意到第 171 行在行平衡**之后**才检查 `np.linalg.matrix_rank(solved_matrix) < N`：这是因为 `np.linalg.matrix_rank` 内部基于矩阵奇异值阈值判断秩；若在未平衡的 `constrained_matrix` 上测秩，量级仅 $1$ 的归一化约束行对应的奇异值可能比最大奇异值 $10^8$ 小于浮点阈值而被误判为“秩亏”！先平衡再判秩，恰好避开了这个微妙的数值陷阱。

### 5.3.4 求解后的三道数值诊断防线

拿到 `np.linalg.solve` 返回的向量 `population` 后，`solve_population` 并不急于返回，而是强制依次通过三道后置审计防线（第 176–193 行）：

1. **第一道防线：原始未替换系统上的无量纲相对残差**  
   ```python
   scale = max(
       float(np.linalg.norm(system.source_m3_s)),
       float(np.linalg.norm(matrix, ord=2) * np.linalg.norm(population)),
       np.finfo(np.float64).tiny,
   )
   residual = steady_state_residual(system, population)
   relative_residual = float(np.linalg.norm(residual) / scale)
   ```
   对应数学定义为：

   ```math
   \mathbf{r} = \mathbf{M}\mathbf{n} + \mathbf{s}, \qquad r_{\mathrm{rel}} = \frac{\|\mathbf{M}\mathbf{n} + \mathbf{s}\|_2}{\max\bigl(\|\mathbf{s}\|_2,\; \|\mathbf{M}\|_2 \|\mathbf{n}\|_2,\; \epsilon_{\mathrm{tiny}}\bigr)}
   ```

   其中 $\epsilon_{\mathrm{tiny}} \approx 2.225 \times 10^{-308}$ 为 IEEE 754 `float64` 最小正正规数，仅用于防止零解除零。请特别注意：**残差是在原始未修改、未缩放的 `system`（包含被替换掉的 `dependent_row`！）上计算的**。在闭合稳态（ $\mathbf{s} = \mathbf{0}$ ）下，如果被替换掉的那一行方程与其余 $N - 1$ 行存在任何不相容（例如原矩阵其实并不满足列和守恒），那么即使 $\tilde{\mathbf{A}}\mathbf{n} = \tilde{\mathbf{b}}$ 残差为零，原始系统残差 $\mathbf{M}\mathbf{n}$ 也会立刻暴露出显著偏差。在 ArSpecTwin 的真实 15 态 $4s$ 混合独立核验报告（见 [m2_mixing_perturbation_results.zh.md](../m2/m2_mixing_perturbation_results.zh.md) §4）中，使用 `longdouble` 独立重建转移矩阵核验全部 24 组解时，最大相对稳态残差低至约 $8.08 \times 10^{-24}$ ，最大列守恒误差约 $7.76 \times 10^{-17}$ 。

2. **第二道防线：记录平衡后矩阵条件数**  
   `condition_number = float(np.linalg.cond(solved_matrix))` 随结果一同返回并持久化至下游报告与审计文件。需明确：此处报告的是**实际进入 LU 求解器的行平衡矩阵 $\tilde{\mathbf{A}}$ 的条件数**，直接刻画求解步本身的数值放大因子。

3. **第三道防线：微小负布居截断守卫（严禁静默归零）**  
   ```python
   population_scale = max(float(np.max(np.abs(population))), 1.0)
   if np.any(population < -negative_tolerance * population_scale):
       raise ValueError("steady-state solution contains materially negative populations")
   population = np.maximum(population, 0.0)
   ```
   这一设计体现了严肃科学计算与“能跑就行”脚本的根本分野：
   - 理论上精确解非负，但在双精度浮点舍入下，一个本应为 $0$ 或极小的态可能出现 $-10^{-16}$ 的舍入毛刺；
   - 因此仅当负值严格落在容差带 $[-\varepsilon_{\mathrm{neg}} \cdot \max(\|\mathbf{n}\| _ \infty, 1.0),\; 0)$ 内（默认 `negative_tolerance = 1e-12`）时，才允许将其截断为 `0.0`；
   - 一旦任意分量出现**实质性负值**（小于 $-\varepsilon_{\mathrm{neg}} \cdot \max(\|\mathbf{n}\| _ \infty, 1.0)$ ），函数立刻抛异常中止计算，**绝不静默 `np.maximum(population, 0.0)` 掩盖问题**——因为实质性负布居往往意味着上游传入了非物理速率、矩阵符号错误或严重病态导致精度崩溃。

---

## 5.4 从布居向量回到物理机制：供体通量账本与端点分解

求出高精度、非负的 15 态稳态布居分数 $\mathbf{f}$ 后，正演计算只要乘上爱因斯坦 $A_{ul}$ 与光子能量即可得到全部 29 条谱线辐亮度。但对等离子体物理学家而言，仅仅看到“ $T_{\mathrm{e}}$ 升高使 811.5 nm 变强”远远不够——我们必须回答：**某条谱线的上能级（例如 `2p9`、`2p6`、`2p5`、`2p1`）究竟主要是靠基态直接电子碰撞激发填充的，还是靠 $4s$ 亚稳态逐级激发填充的？在两条不同温度或不同阈值政策之间，通量的变化到底来自速率系数变了，还是供体布居变了？**

### 5.4.1 供体通量账本的数学定义与 `population_flux_budget.py`

在稳态下，对于任意给定目标态 $u$ （例如 $4p$ 上能级），速率方程 $\sum_{i \neq u} M_{ui} f_i + M_{uu} f_u = 0$ 表达了进入该态的总通量与离开该态的总通量精确平衡。ArSpecTwin 在 `src/arspectwin/kinetics/population_flux_budget.py` 中将其实现为一个**不重解方程、只读取已保存过程与布居的纯账本工具** `population_flux_budget`。

对于网络中连接目标态 $u$ 的每一条已建模过程 $p: i \to j$ （满足 $j = u$ 为流入 `"in"`，或 $i = u$ 为流出 `"out"`，含 `to_state=None` 的显式损失），定义其**归一化过程通量（normalized process flux）**为：

$$
F_p = r_p \, f_i
$$

> **公式溯源与边界声明（归一化过程通量与方向占比）**：
> - **来源**：`src/arspectwin/kinetics/population_flux_budget.py::population_flux_budget`（第 38–105 行）。
> - **SI 单位**： $r_p$ 为一阶过程速率（ $\mathrm{s}^{-1}$ ，对电子碰撞过程已包含 $n_{\mathrm{e}}$ ，即 $r_p = n_{\mathrm{e}} k_p$ ，**绝不重复乘 $n_{\mathrm{e}}$**）； $f_i$ 为占总中性氩原子的无量纲布居分数；故 $F_p$ 的单位是 $\mathrm{s}^{-1}$ （每个总 Ar 原子对应的转移频率）。若需换算为体积转移率（ $\mathrm{m^{-3}\,s^{-1}}$ ），须再乘以总中性氩密度 $n_{\mathrm{Ar}}$ 。
> - **适用条件与限制**：仅统计外部源项为零且已显式登记在 `processes` 元组中的过程（外源向量 $\mathbf{s}$ 不计入，模型未纳入的缺项通道绝不伪造）。

由此可定义状态 $u$ 的四个汇总账本指标：

$$
F_{\mathrm{in}}(u) = \sum_{p:\, \cdot \to u} F_p, \qquad
F_{\mathrm{out}}(u) = \sum_{p:\, u \to \cdot} F_p, \qquad
\Delta F_{\mathrm{net}}(u) = F_{\mathrm{in}}(u) - F_{\mathrm{out}}(u)
$$

$$
\delta_{\mathrm{imb}}(u) = \frac{F_{\mathrm{in}}(u) - F_{\mathrm{out}}(u)}{\max\bigl(F_{\mathrm{in}}(u), F_{\mathrm{out}}(u)\bigr)}, \qquad
w_p^{\mathrm{dir}} = \begin{cases}
F_p / F_{\mathrm{in}}(u), & \text{流入过程 } (j = u) \\
F_p / F_{\mathrm{out}}(u), & \text{流出过程 } (i = u)
\end{cases}
$$

代码实现中有三处值得细品的计算细节：
1. **使用 `math.fsum` 替代内置 `sum`（第 76–78 行）**：一个 $4p$ 态的流入通量既可能包含量级 $10^{-2}\,\mathrm{s}^{-1}$ 的主供体通道，也可能包含量级 $10^{-8}\,\mathrm{s}^{-1}$ 的弱供体通道；`math.fsum` 采用 Shewchuk 精确浮点补偿算法追踪全部舍入尾数，防止“大数吃小数”，确保流入与流出相减后得到的相对不平衡度 $\delta_{\mathrm{imb}}(u)$ 真实反映稳态解残差而非累加误差。
2. **显式记录总流出速率 `outgoing_rate_sum_s`**（第 78 行）：即 $\sum_{p:\, u \to \cdot} r_p = -M_{uu} = \tau_{\mathrm{eff}}^{-1}(u)$ ，其倒数正是状态 $u$ 在该等离子体工况下的有效寿命 $\tau_{\mathrm{eff}}(u)$ 。
3. **空方向安全处理与溢出拦截**（第 70–80、92 行）：某方向无通道或总通量为零时占比返回 `0.0`，不产生 `NaN`；若速率与布居相乘发生浮点上溢则立即抛出 `ValueError`。

### 5.4.2 案例对比：811.5 nm（`2p9`）与 751.5 nm（`2p5`）的供体机制分化

利用 `population_flux_budget` 及保存后处理工作流 `workflows/build_m2_751_donor_budget.py`，ArSpecTwin 对低温氩最具诊断价值的两条近红外强线——811.5311 nm（`2p9 -> 1s5`）与 751.4652 nm（`2p5 -> 1s4`）——进行了系统供体拆解（详见 [m2_751_donor_budget.zh.md](../m2/m2_751_donor_budget.zh.md)，工况固定为 $n_{\mathrm{e}} = 10^{16}\,\mathrm{m}^{-3}$ 、 $\beta_{1s4} = 0.01$ 、 $\beta_{1s2} = 0.1$ ）。下表汇总了已保存模拟结果的真实对照数据：

| 阈值政策 | $T_{\mathrm{e}}\,(\mathrm{eV})$ | `2p5` (751.5 nm) 已纳入逐级 / 全部模型流入 | `1s5` / 已纳入逐级 (`2p5`) | `1s3` / 已纳入逐级 (`2p5`) | `1s2` / 已纳入逐级 (`2p5`) | `2p9` (811.5 nm) 逐级 / 全部模型流入对照 |
|---|---:|---:|---:|---:|---:|---:|
| `zero_onset` | 2.25 | 1.1971% | 92.1601% | 6.8634% | 0.9765% | — |
| `zero_onset` | 2.50 | 1.2855% | 92.2962% | 6.8109% | 0.8929% | **~55.63%**（主供体 `1s5`） |
| `zero_onset` | 2.75 | 1.3707% | 92.4444% | 6.7299% | 0.8257% | — |
| `clipped_table` | 2.25 | 0.8564% | 91.0069% | 7.4503% | 1.5428% | — |
| `clipped_table` | 2.50 | 0.9369% | 91.3024% | 7.3247% | 1.3729% | **~47.53%**（主供体 `1s5`） |
| `clipped_table` | 2.75 | 1.0152% | 91.5807% | 7.1793% | 1.2400% | — |

这组真实数据揭示了三个极为深刻的等离子体光谱物理规律：

1. **不同 $4p$ 能级的激发机制存在天壤之别**：在 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ 的同一等离子体中，811.5 nm 上能级 `2p9`（ $J = 3$ ，不能通过电偶极允许跃迁从 $J = 0$ 基态直接强激发）有近一半乃至超过一半的粒子来自亚稳态 `1s5` 的逐级激发（`zero_onset` 约 55.63%，`clipped_table` 约 47.53%），而像 `2p6`（763.5 nm 等跃迁的上能级）同样受 $4s$ 逐级供给显著调制；与之相对，751.5 nm 上能级 `2p5`（与 750.4 nm 上能级 `2p1` 同属 $J = 0$ ，基态直接电子碰撞激发占优）在当前已建模网络中，地态直接激发高达 **98.63%–99.14%**，已纳入逐级激发仅占 **0.86%–1.37%**。这就是为什么在 OES 诊断中，811.5 nm / 750.4 nm（或 751.5 nm）谱线强度比被广泛用于分离 $4s$ 亚稳态逐级贡献与基态直接激发贡献。
2. **决不能只看截面或速率系数来判断主供体**：在 `2p5` 的已纳入逐级供给中，共振态 `1s2` 的一阶激发速率高达 $407\text{–}493\,\mathrm{s}^{-1}$ ，比长寿命亚稳态 `1s5` 的 $15\text{–}16\,\mathrm{s}^{-1}$ 高出一个多数量级；然而，因为 `1s2` 可以通过允许共振辐射快速回落基态，其稳态布居分数 $f_{1s2}$ 比 $f_{1s5}$ 小得多，最终乘积通量 $F_p = r_p f_i$ 反而是 `1s5` 独占 **91.01%–92.44%**，而 `1s2` 仅占 **0.83%–1.54%**！这正是通量账本必须同时耦合“速率”与“供体布居”的根本原因。
3. **分母边界与科研诚实性**：正如第 4 章所述，现有 NGFSRDW 34 通道逐级网络缺失了 `1s4 -> 2p5` 这一共振态逐级通道（原表名义阈值 $1.649\,\mathrm{eV}$ ，首样本 $1.650\,\mathrm{eV}$ ）。因此上表中的 98.63%–99.14% **分母仅包含已建模流入**，`1s4 -> 2p5` 在账本中被显式记为空值（`modeled_flux_s = 0` 表示网络拓扑未纳入，绝不把模型零冒充物理零）。研究团队在**固定已保存 `1s4` 布居**下反算了两个条件参考尺度：

   ```math
   k_{\mathrm{equal,stepwise}} = \frac{F_{\text{现有逐级}}}{n_{\mathrm{e}} f_{1s4}}, \qquad
   k_{\mathrm{equal,total}} = \frac{F_{\text{全部模型流入}}}{n_{\mathrm{e}} f_{1s4}}
   ```

   实测得到 $k_{\mathrm{equal,stepwise}} \in [9.6541\times 10^{-14},\; 1.7453\times 10^{-13}]\,\mathrm{m^3\,s^{-1}}$ 、 $k_{\mathrm{equal,total}} \in [1.1273\times 10^{-11},\; 1.2733\times 10^{-11}]\,\mathrm{m^3\,s^{-1}}$ 。这清晰界定了“未来若补齐 `1s4 -> 2p5` 截面，其速率系数需要达到何种量级才可能追平现有逐级总和”，同时明确声明：**这只是固定布居下的量级参考尺，不是未知截面的预测值，更不等于加入该通道后 751 nm 强度就会线性翻倍**（因为新增通道会通过耦合矩阵反馈改变供体、上能级与逆向过程）。

### 5.4.3 端点速率–布居变化的对称代数分解

当比较两个不同工况（状态 $0$ 与状态 $1$ ，例如两个不同电子温度、两个阈值政策或扰动前后）的通量差异 $\Delta F_p = r_{p,1} f_{i,1} - r_{p,0} f_{i,0}$ 时，人们常想知道：通量变大了，究竟几分归因于速率 $r_p$ 变了，几分归因于供体布居 $f_i$ 变了？如果按泰勒一阶展开写成 $r_0 \Delta f + f_0 \Delta r$ ，就会遗漏交叉项 $\Delta r \Delta f$ ，导致拆解之和不等于真实总变化；而把交叉项硬塞给其中一方又会引入人为顺序偏差（从 $0\to 1$ 与从 $1\to 0$ 算出的归因不对称）。

`src/arspectwin/kinetics/rate_population_change.py::split_rate_population_change` 采用**中点对称代数恒等式（symmetric midpoint decomposition）**（亦称 Bennet/LMDI 离散梯形分解）：

$$
\Delta(r f) = r_1 f_1 - r_0 f_0 = \underbrace{\frac{r_0 + r_1}{2}(f_1 - f_0)}_{\text{布居项 } \Delta_{\mathrm{pop}}} + \underbrace{\frac{f_0 + f_1}{2}(r_1 - r_0)}_{\text{速率项 } \Delta_{\mathrm{rate}}}
$$

> **公式溯源与边界声明（速率–布居对称分解）**：
> - **来源**：初等代数精确恒等式，实现见 `src/arspectwin/kinetics/rate_population_change.py`（第 16–33 行）及逐态汇总封装 `src/arspectwin/kinetics/population_balance_change.py::compare_population_balances`。
> - **SI 单位**： $r_0, r_1$ 为 $\mathrm{s}^{-1}$ ， $f_0, f_1$ 无量纲， $\Delta(rf)$ 、 $\Delta_{\mathrm{pop}}$ 、 $\Delta_{\mathrm{rate}}$ 均为 $\mathrm{s}^{-1}$ 。
> - **核心优点**：① 精确守恒（无剩余交叉项误差）；② 端点反演严格反对称（交换 $0 \leftrightarrow 1$ 仅整体变号）；③ 允许零速率、零布居和零净变化（无需取对数，规避了 LMDI 对数平均在零点奇异的问题）。
> - **严格认识论限制**：`rate_population_change.py` 第 19 行与 `population_balance_change.py` 第 57 行均在文档字符串中明文警告——**这只是两个已保存端点之间的精确代数记账恒等式，不是因果干预，也不是重新求解方程**。两项带有正负号，彼此可以大幅抵消，因此严禁将其除以接近零的净差值 $\Delta(rf)$ 来制造荒谬的“贡献百分比”。

进一步地，`compare_population_balances` 将所有 139 条过程的 $\Delta_{\mathrm{rate}}$ 与 $\Delta_{\mathrm{pop}}$ 按流入（ $+1$ ）和流出（ $-1$ ）符号逐态用 `math.fsum` 累加，并显式输出 `decomposition_error_s = delta - rate - population` 作为浮点自检残差。当两端点均为稳态解时，任一状态总净通量变化 $\Delta_{\mathrm{net}} \approx 0$ ，于是速率项与布居项之和必然大小相等、符号相反：速率变化破坏了旧平衡，而耦合网络通过重排全网布居产生恰好相反的布居项将其拉回新平衡。

---

## 5.5 通量占比 $\neq$ 因果灵敏度：受控 $4s$ 混合干预与联合工况非乘法性

本节进入全章最具物理洞察力也最易被初学者误解的核心命题：**通量账本中的占比（flux share）绝对不能直接等同于因果干预灵敏度（causal intervention sensitivity）**。

### 5.5.1 为什么通量占比不能预测因果响应？

思考一个极具启发性的反问：在 ArSpecTwin 15 态网络中，12 条 $4s$ 精细结构电子碰撞混合过程（`1s5 <-> 1s4`、`1s5 <-> 1s3`、`1s5 <-> 1s2`、`1s4 <-> 1s3`、`1s4 <-> 1s2`、`1s3 <-> 1s2`）**全部只在 4 个 $4s$ 态内部流转，没有任何一条直接连向任意 $4p$ 上能级**。因此，如果我们去查 `2p9`（811.5 nm）或 `2p6` 的供体通量账本， $4s$ 混合过程对 $4p$ 的直接流入通量占比严格等于 **$0\%$**！

那么，如果有人据此断定“ $4s$ 混合速率不重要，随便改改不会影响 811.5 nm 强度”，将会错得离谱！物理原因直指耦合矩阵的全局性：
- 亚稳态 `1s5` 不能直接自发辐射到基态，它的主要损耗路径之一，就是经由电子碰撞混合转移到相邻的共振态 `1s4` 或 `1s2`，随后通过共振辐射（ $\beta A_{\mathrm{res}}$ ）快速泄放回基态；
- 一旦增大 $4s$ 混合速率，`1s5` 的这条“经共振态漏回基态”的旁路阀门被拧大，导致全网重解后亚稳态布居 $f_{1s5}$ 显著下降；
- 紧接着，尽管 `1s5 -> 2p9` 的逐级激发速率系数 $k_{1s5\to 2p9}$ **未作任何改动**，但乘积通量 $F_{1s5\to 2p9} = n_{\mathrm{e}} k_{1s5\to 2p9} f_{1s5}$ 却因 $f_{1s5}$ 萎缩而大幅下跌，最终直接拉低 811.5 nm 发射线强度！

用线性代数语言概括：改变速率矩阵中的局域子块 $\mathbf{M} \to \mathbf{M} + \delta\mathbf{M}$ ，稳态布居的一阶响应并非只取决于 $\delta\mathbf{M}$ 与观测态的直接连边，而是由整张图的广义逆（Drazin inverse / 约束逆矩阵 $\tilde{\mathbf{A}}^{-1}$ ）将扰动沿全网传播：

$$
\delta\mathbf{n} \approx -\mathbf{M}^{\#} (\delta\mathbf{M})\,\mathbf{n}
$$

静态通量账本只看到了 $\mathbf{M}$ 的局部行元素，而因果灵敏度由全局逆算子 $\mathbf{M}^{\#}$ 决定——二者在数学对象和物理含义上截然不同。

### 5.5.2 受控 $4s$ 混合干预 API：`mixing_perturbation.py`

为了在不破坏热力学一致性的前提下定量测量 $4s$ 混合通道的因果灵敏度，ArSpecTwin 在 `src/arspectwin/kinetics/mixing_perturbation.py` 中实现了严格受控的干预原语 `scale_4s_mixing_pairs`：

1. **完整 6 对拓扑强制核验**（第 40–71 行）：扫描整个过程列表，要求 `4s-mixing-up:` 与 `4s-mixing-down:` 恰好构成覆盖全部 $\binom{4}{2} = 6$ 对 $4s$ 态组合的 12 条正速率过程，方向互逆、过程族标记为 `electron_4s_mixing_up` / `electron_4s_mixing_down`、过程类型为 `Maxwellian_4s_fine_structure_pair`。
2. **成对等倍缩放保详细平衡**（第 78–94 行）：调用者只传入选定的上行过程 ID（`selected_up_process_ids`）与正有限倍率 `factor`（记作 $\alpha > 0$ ），函数自动定位其配对的下行过程，将**正逆两条速率同时乘以 $\alpha$**，其余全部过程（基态激发、逐级激发、光学辐射、共振回落）原封不动。如此缩放确保每一对混合通道的正逆速率比值 $r_{\mathrm{up}}/r_{\mathrm{down}}$ 严格保持不变，不破坏基线麦克斯韦详细平衡关系（同时源码注释明确提醒：等倍缩放仅保持已保存比值，不构成对基线物理正确性的背书）。
3. **刻意拒绝 $\alpha \le 0$ 的删除/置零操作**（第 26、31 行）：置零通道会改变网络连通性甚至导致奇异或跨出微扰域，被有意排除在正缩放 API 之外。

### 5.5.3 案例复盘一：24 组受控 $4s$ 混合扰动实测结果

在工作流 `workflows/build_m2_mixing_perturbation.py` 与 `workflows/analyze_m2_mixing_perturbation.py` 中（实测结果与核验详载于 [m2_mixing_perturbation_results.zh.md](../m2/m2_mixing_perturbation_results.zh.md)），研究团队针对 3 个电子温度（ $T_{\mathrm{e}} = 2.25, 2.5, 2.75\,\mathrm{eV}$ ）、2 种阈值政策（`zero_onset` / `clipped_table`）、2 种嵌套扰动范围（全部 6 对 vs. 与主供体 `1s5` 相连的 3 对）与 2 个控制倍率（ $\alpha = 0.8$ 与 $\alpha = 1.25$ ，互为倒数对称倍率），完成了全部 24 次完整 CR 求解与光谱正演。

固定 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ 、 $n_{\mathrm{e}} = 10^{16}\,\mathrm{m}^{-3}$ 、 $\beta = (0.01, 0.1)$ 时，811.5311 nm 积分辐亮度相对各自 $\alpha = 1$ 基线的实测变化如下表所示：

| 扰动范围 | 阈值政策 | $\alpha = 0.8$ 相对变化 | $\alpha = 1.25$ 相对变化 | 有限对数斜率 $S_{\log}$ |
|---|---|---:|---:|---:|
| 全部六对 $4s$ 混合 | `zero_onset` | **+11.9968%** | **−10.0378%** | −0.4909 |
| 主供体相连三对 | `zero_onset` | **+11.8635%** | **−9.9562%** | — |
| 全部六对 $4s$ 混合 | `clipped_table` | **+10.5169%** | **−8.6862%** | — |
| 主供体相连三对 | `clipped_table` | **+10.4247%** | **−8.6302%** | −0.4244 |

其中两点有限对数斜率（finite log-secant slope）定义为：

$$
S_{\log} = \frac{\ln\bigl(I(\alpha = 1.25) / I(\alpha = 0.8)\bigr)}{\ln(1.25 / 0.8)}
$$

对这组真实证据必须把握四条核心结论与红线：
1. **强烈的跨态间接因果效应**：在 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ 下，将 $4s$ 混合速率下调 $20\%$ （ $\alpha = 0.8$ ）使 811.5 nm 强度飙升约 **+10.42%–12.00%**，上调 $25\%$ （ $\alpha = 1.25$ ）则使其下降约 **−8.63%–10.04%**；与此同时，主供体 `1s5` 至 `2p9` 的逐级通量分别增加了约 **21.46%–22.38%** 与减少了约 **18.01%–18.48%**——尽管这条逐级过程本身的速率系数未作任何改动！
2. **谱线灵敏度的鲜明选择性**：在同一套 24 组扰动下，地态激发主导的 751.4652 nm 与 750.3869 nm 两条谱线的绝对相对变化均**不超过 0.277%**，与 811.5 nm 相差近两个数量级。这以因果干预的方式定量印证了 §5.4.2 的物理图像，也说明**仅扰动与 `1s5` 相连的三对已几乎占据全部六对效应的 99%**（但因两范围嵌套且系统非线性，不能把二者的差值简单称作其余三对的独立线性贡献）。
3. **对温度检索排序的影响边界**：在同 $\alpha$ 查询对照 2.25 与 2.75 eV 的 32 组扰动排序中，固定亮度模式一律偏向 2.25 eV、解析剖面亮度补偿模式一律偏向 2.75 eV，相对基线的**排序翻转数为 0**；但亮度补偿后的像素域 $\Delta\mathrm{SSE} = \mathrm{SSE}(2.25) - \mathrm{SSE}(2.75)$ 在 `zero_onset` 下于 152.83–348.15 $\mathrm{counts}^2$ 之间大幅波动（基线 246.0920），说明排序未翻转仅限当前参数窗口，不能外推为全局稳健。
4. **严守科学解释红线（受控灵敏度 $\neq$ 真实误差棒）**： $\alpha \in \{0.8, 1.25\}$ 是人为选取的**受控敏感性对照倍率（controlled sensitivity perturbation）**，**绝不是真实 $4s$ 碰撞混合截面的物理不确定度范围或误差棒**；两点有限割线斜率 $-0.4909$ 至 $-0.4244$ 也不等同于 $\alpha = 1$ 处的精确偏导数。要得到真实的速率不确定度传播，必须依据原始原子碰撞计算/实验评估给出的逐能量截面误差带重新积分，而不可将 $\pm 20\%$ 敏感性控制包装成误差估计。

### 5.5.4 案例复盘二：联合工况非乘法性（JC1–JC3）与参数补偿

既然单个参数改变能通过耦合网络产生非线性反馈，那么当**多个等离子体参数同时改变**时，我们能否省去重新解 CR 方程的开销，直接把各单因素引起的谱线倍率相乘来近似联合结果？

ArSpecTwin 在 JC1–JC3 阶段专门设计了一个极具教学价值的联合工况对照实验（配置文件 `configs/simulate/ar_i_joint_condition_v0.1.0.json`，编排脚本 `workflows/build_m2_joint_condition.py`，参考乘积原语 `src/arspectwin/identifiability/factor_interaction.py::multiplicative_line_reference`，完整记录见 [joint_condition.zh.md](../notes/joint_condition.zh.md) 与 [project_status.zh.md](../project_status.zh.md)）。固定 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ 与 `zero_onset` 政策，将三个独立控制参数同时相对基线翻倍：

| 工况名称 | $n_{\mathrm{e}}\,(\mathrm{m}^{-3})$ | $\beta_{1s4}$ | $\beta_{1s2}$ | 相对基线变化说明 |
|---|---:|---:|---:|---|
| 基线（ $L_0$ ） | $1\times 10^{16}$ | 0.01 | 0.1 | 参考坐标 |
| 已有双因素 | $2\times 10^{16}$ | 0.02 | 0.1 | 仅 $n_{\mathrm{e}}, \beta_{1s4}$ 翻倍 |
| 联合工况（ $L_{\mathrm{joint}}$ ） | $2\times 10^{16}$ | 0.02 | 0.2 | 三参数同时翻倍 |

对 29 条源谱线的每一条分支，以基线积分辐亮度 $L_0$ 与三个孤立单因素正演结果 $L_n$ （仅 $n_{\mathrm{e}}$ 翻倍）、 $L_4$ （仅 $\beta_{1s4}$ 翻倍）、 $L_2$ （仅 $\beta_{1s2}$ 翻倍）构造**单因素乘法参考量（multiplicative line reference）**：

$$
L_{\mathrm{prod}} = L_0 \cdot \left(\frac{L_n}{L_0}\right)\left(\frac{L_4}{L_0}\right)\left(\frac{L_2}{L_0}\right)
$$

> **公式溯源与边界声明（单因素乘法参考量）**：
> - **来源**：`src/arspectwin/identifiability/factor_interaction.py::multiplicative_line_reference`（第 7–29 行）。
> - **SI 单位**： $L_0, L_n, L_4, L_2, L_{\mathrm{prod}}$ 均为积分谱线辐亮度（ $\mathrm{W\,m^{-2}\,sr^{-1}}$ ）。
> - **用途限定**：该式**不是替代 CR 求解的物理模型或默认预测器**，而是专门用来定量度量有限参数变化下非线性耦合交互强度的对照标尺；遇到零基线分母时显式拒绝（绝不填充人为下限）。

将其与真正重解 15 态 139 过程联合 CR 方程得到的 $L_{\mathrm{joint}}$ 逐线比较，以及对比探测器期望谱（650–1100 nm、8192 像素、曝光 0.1 s），得到三组震撼性的实测数字：

1. **显著的非乘法耦合偏离**：在全部 29 条源谱线积分上，单因素倍率乘积与联合 CR 真实解的相对 $L_2$ 差异：

   ```math
   \frac{\|L_{\mathrm{prod}} - L_{\mathrm{joint}}\|_2}{\|L_{\mathrm{joint}}\|_2} = \mathbf{0.764229\%} \quad (\approx 0.764\%)
   ```

   最大单线相对误差 $|L_{\mathrm{prod}} - L_{\mathrm{joint}}| / L_{\mathrm{joint}}$ 更是达到 **1.937898%**（约 **1.938%**）。这以确凿数据证明：在速率矩阵耦合下，多参数同时变动存在不可忽略的二阶及高阶交叉交互效应，**决不能用孤立单因素倍率相乘替代真实的联合 CR 矩阵求解**。
2. **触目惊心的“谱形参数补偿”现象**：当 $n_{\mathrm{e}}$ 、 $\beta_{1s4}$ 、 $\beta_{1s2}$ 三者同时翻倍时，扣除暗计数后的总信号几乎精准翻倍（总信号比 **1.999587693**，峰值从 794.287273 升至 **1588.324840** counts/pixel），但**归一化谱形的相对 $L_2$ 差异却骤降至惊人的 0.00687450%**！对比三个单因素各自单独翻倍引起的谱形差——分别为 **0.926962%**、**0.474510%** 与 **0.0271483%**——全部显著大于联合工况！物理原因在于：电子密度翻倍加强了电子碰撞驱动的逐级激发，而共振逃逸因子同步翻倍恰巧按相同比例加快了 $4s$ 共振态的辐射排空，两股方向相反的动力学力量在归一化相对谱形上几乎完美相互抵消！这揭示了实验诊断中的致命陷阱：**归一化谱形几乎重合，绝不能推导出底层等离子体参数相同**（这一现象将在第 12 章 Fisher 信息矩阵与弱方向分析中从微分几何角度彻底揭晓）。
3. **内部布居剧变与外部光谱微动的解耦**：从“已有双因素”到“联合工况”，139 条过程表中仅有 1 条过程（`1s2` 共振回落速率）翻倍。这一变化令 `1s2` 稳态布居暴跌 **49.9862%**，但最终传导到探测器总信号上的变化却仅有 **−0.06650%**（总信号比 0.999335029）！这再次警示科研工作者：某个中间态布居变化了 50%，并不自动意味着可观测发射光谱会有同等量级的响应——必须打通“过程率 $\to$ 奇异矩阵重解 $\to$ 布居 $\to$ 谱线辐亮度 $\to$ 探测器计数”的全链路才能下定量结论。

---

## 5.6 动手实验：`lab05_singular_rate_matrix.py`

本章配套独立实验脚本位于 [lab05_singular_rate_matrix.py](./labs/lab05_singular_rate_matrix.py)，不依赖任何本地私有数据或外部 `reports/` 目录，在仓库根目录的 `.venv` 环境中可直接运行：

```powershell
# Windows (PowerShell，项目根目录)
.venv\Scripts\python.exe docs\textbook\labs\lab05_singular_rate_matrix.py

# Linux / macOS
.venv/bin/python docs/textbook/labs/lab05_singular_rate_matrix.py
```

### 实验内容与观察清单

1. **奇异性与条件数对比实验**：构造一组模拟真实低温氩尺度跨度（自发辐射 $10^7\text{–}5\times 10^7\,\mathrm{s}^{-1}$ 、共振回落 $10^6\text{–}10^7\,\mathrm{s}^{-1}$ 、亚稳态混合与逐级碰撞 $10^2\text{–}10^5\,\mathrm{s}^{-1}$ 、基态直接激发 $10^1\text{–}10^3\,\mathrm{s}^{-1}$ ）的 15 态闭合 CR 网络，调用 `assemble_rate_matrix` 验证列和守恒 $\|\mathbf{1}^{\mathrm{T}}\mathbf{M}\| _ \infty < 10^{-10}$ 且 $\mathrm{rank}(\mathbf{M}) = 14$ ；分别对比“朴素硬编码替换第 0 行不缩放”、“列主元 QR 选行但不缩放”以及 `solve_population` 完整流程（列主元 QR + 行 $L_2$ 平衡缩放）三种方案的矩阵条件数 $\kappa_2$ 与原始系统相对残差 $r_{\mathrm{rel}}$ 。
2. **三道防线触发测试**：故意传入一个存在两个解耦子集的奇异网络、一个未加约束的闭合网络以及一个人为破坏非负性的病态方程，亲自观察 `solve_population` 如何精准抛出预期 `ValueError` 而绝不静默返回无效布居。
3. **供体通量账本与 $4s$ 混合受控干预对比**：调用 `population_flux_budget` 拆解 `2p9`（811.5 nm）与 `2p5`（751.5 nm）的流入占比，随后调用 `scale_4s_mixing_pairs` 施加 $\alpha \in \{0.8, 1.25\}$ 缩放并重解网络，结合 `split_rate_population_change` 亲眼验证：尽管 $4s$ 混合在 `2p9` 账本中直接占比为 $0\%$ ，却通过改变 `1s5` 布居驱动了显著的 `2p9` 强度响应；同时用 `multiplicative_line_reference` 验证同时扰动电子密度与逃逸因子时的非乘法性残差。

### 延伸探索建议

- 尝试把 `electron_density_m3` 从 $10^{16}\,\mathrm{m}^{-3}$ 连续扫描下降到 $10^{12}\,\mathrm{m}^{-3}$ ，观察未缩放矩阵与行平衡矩阵各自条件数随 $n_{\mathrm{e}}$ 的标度律，找出未缩放求解器首次产生实质性负激发态布居的临界密度。
- 将 `PopulationConstraint` 的 `weights` 改为仅对两个亚稳态赋权（如固定 $f_{1s5} + f_{1s3} = 10^{-4}$ ），观察 `solve_population` 的主元选择与条件数变化。

---

## 5.7 习题与思考题

1. **（理论推导：Metzler 矩阵与零空间维数）** 设 $\mathbf{M} \in \mathbb{R}^{N\times N}$ 为闭合速率矩阵（非对角元非负、各列和为零）。证明：
   - （a）利用 Gershgorin 圆盘定理，说明 $\mathbf{M}$ 的全部特征值实部均满足 $\mathrm{Re}(\lambda) \le 0$ ，且若某特征值位于虚轴上则必为 $\lambda = 0$ ；
   - （b）构造一个 $N = 4$ 的闭合网络，使其有两个互不连通的子分量，验证 $\mathrm{rank}(\mathbf{M}) = 2 = N - 2$ ，并说明为什么此时 `solve_population` 传入单条总密度约束会触发 `"one population constraint requires a rate matrix of rank N-1"` 异常。

2. **（理论推导：行 $L_2$ 平衡与对角缩放的局限）**  
   - （a）对 2 阶线性系统

     ```math
     \mathbf{A} = \begin{pmatrix} 10^8 & -10^8 \\ 1 & 1 \end{pmatrix}
     ```

     解析计算未缩放时的精确条件数 $\kappa_2(\mathbf{A})$ 以及行 $L_2$ 平衡后的条件数 $\kappa_2(\mathbf{D}^{-1}\mathbf{A})$ ，比较两者差异；
   - （b）构造一个 2 阶矩阵，使其各行 $L_2$ 范数均为 $1$ ，但各列 $L_2$ 范数相差 $10^8$ 倍，说明行平衡缩放为何无法降低该矩阵的条件数，并讨论列缩放（即变量无量纲化/参考布居归一化 $\mathbf{n} = \mathbf{S}\tilde{\mathbf{n}}$ ）何时变得必要。

3. **（数值反例与代码审计）** 阅读 `src/arspectwin/kinetics/system.py` 第 150–175 行。假设某位工程师为了“省一次 QR 分解”，把代码改成永远替换第 $N - 1$ 行，并且把 `matrix_rank` 检查放在行缩放之前。请分别构造一个具体的数值算例，使这两项“偷懒改动”各自失败（一个导致替换后矩阵掉秩或条件数暴增，另一个导致合法的满秩约束矩阵被 `matrix_rank` 误判为奇异）。

4. **（浮点精度与账本审计）** 在 `src/arspectwin/kinetics/population_flux_budget.py` 中，为什么流入/流出求和选用 `math.fsum` 而不是直接写 `sum(...)`？假设某上能级有两条流入通道 $F_1 = 1.0\,\mathrm{s}^{-1}$ 、 $F_2 = 10^{-17}\,\mathrm{s}^{-1}$ ，以及一条流出通道 $F_{\mathrm{out}} = 1.0\,\mathrm{s}^{-1}$ ，如果改用普通 `sum` 按不同顺序累加，对 `net_s` 和 `relative_imbalance` 会产生什么影响？

5. **（概念辨析与代数验证）**  
   - （a）验证恒等式 $r_1 f_1 - r_0 f_0 = \frac{r_0+r_1}{2}(f_1 - f_0) + \frac{f_0+f_1}{2}(r_1 - r_0)$ ，并证明当 $(r_0, f_0)$ 与 $(r_1, f_1)$ 对调时，速率项与布居项严格反对称；
   - （b）结合 §5.5.3 中 811.5 nm 对 $4s$ 混合扰动（ $\alpha = 0.8 / 1.25$ ）的实测数据，向一位只学过玻尔兹曼斜率法的实验物理研究生解释：为什么 `1s5 -> 2p9` 过程本身的速率没有变，其 `rate_component` 严格为零，却贡献了超过 $20\%$ 的通量变化？为什么不能把 $\alpha \in \{0.8, 1.25\}$ 带来的 $\sim 10\%$ 谱线变化写进论文当作“模型对 811.5 nm 预测的理论误差棒”？

6. **（编程作业：解析灵敏度与有限扰动对比）** 给定闭合约束线性系统 $\mathbf{A}(\alpha)\mathbf{f}(\alpha) = \mathbf{b}$ （其中 $\mathbf{A}(\alpha)$ 由 `solve_population` 选定冗余行并替换为约束行构成），对参数 $\alpha$ 求隐式微分可得精确局域灵敏度方程：

$$
\mathbf{A}(\alpha)\frac{\partial \mathbf{f}}{\partial \alpha} = -\frac{\partial \mathbf{A}}{\partial \alpha}\mathbf{f}(\alpha)
$$

编写一个独立 Python 脚本，在 `lab05` 的 15 态网络上利用上式直接计算 $\alpha = 1$ 处的精确对数导数 $\left.\frac{\partial \ln f_{2p9}}{\partial \ln \alpha}\right| _ {\alpha=1}$ ，并与 $\alpha \in \{0.8, 1.25\}$ 的两点有限对数割线斜率对比，定量分析非线性曲率导致的偏差随扰动幅度的变化。

---

## 5.8 参考文献

1. **Fujimoto, T.** (2004). *Plasma Spectroscopy*. Oxford University Press. （第 3–4 章系统建立碰撞–辐射速率方程、准稳态近似与布居通量分析框架。）
2. **Kunze, H.-J.** (2009). *Introduction to Plasma Spectroscopy*. Springer Series on Atomic, Optical, and Plasma Physics, Vol. 56. （第 5 章详解低温等离子体激发动力学、亚稳态逐级激发与碰撞–辐射判据。）
3. **Golub, G. H., & Van Loan, C. F.** (2013). *Matrix Computations* (4th ed.). Johns Hopkins University Press. （§5.4.2 详述带列主元 QR 分解与秩揭示分解的算法复杂度与稳定性。）
4. **Higham, N. J.** (2002). *Accuracy and Stability of Numerical Algorithms* (2nd ed.). SIAM. （§7.3 讨论矩阵平衡缩放、van der Sluis 定理及后向误差与残差审计。）
5. **van der Sluis, A.** (1969). Condition numbers and equilibration of matrices. *Numerische Mathematik*, **14**(1), 14–23. （证明行 $L_2$ 平衡缩放在对角预条件类中的 $\sqrt{N}$ 近最优界。）
6. **Berman, A., & Plemmons, R. J.** (1994). *Nonnegative Matrices in the Mathematical Sciences*. SIAM. （第 2 章与第 6 章严格建立不可约非负矩阵、Perron–Frobenius 定理与 M-矩阵理论。）
7. **ArSpecTwin 项目实证文档**：
   - [物理量、方程与模型边界](../PHYSICS_MODELS.md)
   - [751 nm 上能级供体账本与缺项参考尺度](../m2/m2_751_donor_budget.zh.md)
   - [4s 混合受控扰动：H2/H3 计算与结果](../m2/m2_mixing_perturbation_results.zh.md)
   - [联合工况：光谱近似保持与参数耦合](../notes/joint_condition.zh.md)
   - [当前项目说明与阶段进度](../project_status.zh.md)

---

> [← 上一章：第 4 章 从玻尔兹曼近似到约化 CR 网络](./ch04_boltzmann_to_reduced_cr.md) · [返回总目录](./README.md) · [下一章：第 6 章 自发辐射、光学薄光谱与五大物理线型展宽 →](./ch06_emission_and_line_broadening.md)
