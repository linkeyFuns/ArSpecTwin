> [← 上一章：第 2 章 原子数据、SI 单位与谱坐标](./ch02_atomic_data_and_coordinates.md) · [返回总目录](./README.md) · [下一章：第 4 章 从玻尔兹曼近似到约化 CR 网络 →](./ch04_boltzmann_to_reduced_cr.md)

# 第 3 章｜电子能量分布函数（EEDF）与碰撞速率系数数值积分

> **学科坐标**：等离子体物理（●） · 科学计算（●） · 软件工程（○）  
> **本章核心源码**：`src/arspectwin/kinetics/electron_average.py` · `src/arspectwin/kinetics/ngfsrdw_stepwise.py` · `src/arspectwin/kinetics/maxwellian_network.py` · `src/arspectwin/kinetics/rates.py` · `src/arspectwin/kinetics/temperature_rate_bundle.py`  
> **配套实验**：[lab03_eedf_gauss_legendre.py](./labs/lab03_eedf_gauss_legendre.py)

---

## 学习目标

读完本章并完成配套实验后，读者应当能够：

1. 从微观二体碰撞截面 $\sigma_{ij}(E)$ 与电子能量分布函数（Electron Energy Distribution Function, EEDF）严格推导出宏观反应速率系数 $k_{ij}$ 、一阶过程率 $n_{\mathrm{e}} k_{ij}$ 与粒子通量 $n_{\mathrm{e}} k_{ij} n_i$ 的量纲和适用条件；
2. 辨析 EEDF 与电子能量概率函数（Electron Energy Probability Function, EEPF）的数学换算关系，理解麦克斯韦（Maxwellian）、德鲁伊维斯泰因（Druyvesteyn）及高能尾耗尽分布对氩激发速率的影响，并阐明为何不得将假设的麦克斯韦电子温度 $T_{\mathrm{e}}$ 盲目等同于约化电场（Reduced Electric Field） $E/N$ 的玻尔兹曼解；
3. 分析离散截面表近阈值处 `zero_onset` 与 `clipped_table` 两种数值政策的构造与敏感性，理解为何在低 $T_{\mathrm{e}}$ 指数衰减尾部，微小的近阈值差异不仅会改变线强幅度，甚至可能导致特定谱线比（如 $811/750\,\mathrm{nm}$ ）对逃逸因子 $\beta_{1\mathrm{s}2}$ 的响应符号翻转；
4. 独立完成 $u = \sqrt{E}$ 变量代换下 **4 点高斯–勒让德（Gauss–Legendre）求积** 对分段线性截面与分布表达到解析精确的代数证明，掌握二次加密网格解析原点 $\sqrt{E}$ 奇性、拒绝自动重归一化以及“概率尾小不等于速率误差有界”的科学计算审计原则；
5. 从微观可逆性（Microscopic Reversibility）与克莱因–罗斯兰德（Klein–Rosseland）关系出发，严格推导麦克斯韦情形下的超弹性退激发速率系数 $k_{ul}$ ，并理解其在对数域防溢出实现中的数值设计。

---

## 3.1 电子碰撞动力学基础：从截面到宏观速率与通量

低温氩等离子体中，绝大多数原子激发过程由自由电子与中性氩原子（处于基态或激发态）之间的非弹性碰撞驱动。与热力学平衡气体不同，低温放电中的电子质量 $m_{\mathrm{e}} \approx 9.1093837\times 10^{-31}\,\mathrm{kg}$ 远小于氩原子质量 $m_{\mathrm{Ar}} \approx 6.63352\times 10^{-26}\,\mathrm{kg}$ （ $m_{\mathrm{e}}/m_{\mathrm{Ar}} \approx 1.37\times 10^{-5}$ ）。在电场加速下，电子轻易获得数电子伏特（ $\mathrm{eV}$ ）的动能，而重粒子仍停留在室温至数百开尔文量级（ $k_{\mathrm{B}} T_{\mathrm{g}} \sim 0.03\text{–}0.06\,\mathrm{eV}$ ）。因此，电子与重粒子的相对运动速率几乎完全由电子自身的动能决定。

### 3.1.1 相对速率与碰撞截面

设自由电子的动能为 $E$ （在原子物理与 ArSpecTwin 接口中约定以 $\mathrm{eV}$ 计，转换为焦耳时乘以元电荷 $e = 1.602176634\times 10^{-19}\,\mathrm{C}$ ）。在非相对论近似下（ $E \ll m_{\mathrm{e}} c^2 \approx 5.11\times 10^5\,\mathrm{eV}$ ，对 $E \le 10^3\,\mathrm{eV}$ 的低温放电电子相对论修正低于 $0.3\%$ ），电子速度大小为：

$$
v(E) = \sqrt{\frac{2 e E}{m_{\mathrm{e}}}}
$$

- **公式来源**：经典非相对论动能关系 $\frac{1}{2} m_{\mathrm{e}} v^2 = e E$ （Lieberman & Lichtenberg 2005 §3.1；`docs/PHYSICS_MODELS.md`）。
- **SI 单位**： $E$ 以 $\mathrm{eV}$ 输入， $e$ 为 $\mathrm{J\,eV^{-1}}$ （数值等于 $\mathrm{C}$ ）， $m_{\mathrm{e}}$ 为 $\mathrm{kg}$ ，故 $v(E)$ 单位为 $\mathrm{m\,s^{-1}}$ 。当 $E = 1\,\mathrm{eV}$ 时，系数 $\sqrt{2 e / m_{\mathrm{e}}} \approx 5.9309696\times 10^5\,\mathrm{m\,s^{-1}\,eV^{-1/2}}$ ，这正是 `src/arspectwin/kinetics/electron_average.py` 第 21 行常量 `_VELOCITY = float(np.sqrt(2 * elementary_charge / m_e))` 的物理含义。
- **适用条件与近似假设**：忽略相对论效应；假设靶原子静止（ $v_{\mathrm{Ar}} \ll v_{\mathrm{e}}$ ），即质心系动能近似等于实验室系电子动能。

对于从初态 $i$ 到末态 $j$ 的特定电子碰撞激发通道（记激发阈能为 $E_{\mathrm{th}} > 0$ ），量子散射理论或束流实验给出能量依赖的**总碰撞截面（Cross Section）** $\sigma_{ij}(E)$ ，单位为 $\mathrm{m^2}$ （在文献中常以 $10^{-20}\,\mathrm{m^2} = 1\,\text{\AA}^2$ 或 $10^{-16}\,\mathrm{cm^2}$ 为量级）。根据能量守恒，当入射电子动能严格低于激发阈能（ $E < E_{\mathrm{th}}$ ）时，激发通道在物理上严格关闭：

$$
\sigma_{ij}(E) = 0, \qquad 0 \le E < E_{\mathrm{th}}
$$

### 3.1.2 反应速率系数、一阶过程率与粒子通量

在速度各向同性的均匀等离子体微元中，设单位能量区间内发现电子的概率密度——即**电子能量分布函数（EEDF）**——为 $f_{\mathrm{e}}(E)$ （为避免与归一化原子布居分数 $f_i$ 混淆，在 `electron_average.py` 源码注释和下文数值分析中也常记作 $P(E)$ ），其满足非负性与全能量轴归一化条件：

$$
f_{\mathrm{e}}(E) \ge 0, \qquad \int_{0}^{\infty} f_{\mathrm{e}}(E)\,\mathrm{d}E = 1
$$

其中 $E$ 以 $\mathrm{eV}$ 计，故 $f_{\mathrm{e}}(E)$ 的单位为 $\mathrm{eV^{-1}}$ 。考虑单个处于初态 $i$ 的氩原子，在单位时间内遭遇动能位于 $[E, E+\mathrm{d}E]$ 的电子并发生 $i \to j$ 跃迁的微分碰撞频率为 $n_{\mathrm{e}} f_{\mathrm{e}}(E)\,\mathrm{d}E \cdot \sigma_{ij}(E) v(E)$ 。对全能量轴积分，定义**两体碰撞反应速率系数（Rate Coefficient）** $k_{ij}$ ：

$$
k_{ij} = \int_{0}^{\infty} \sigma_{ij}(E)\,v(E)\,f_{\mathrm{e}}(E)\,\mathrm{d}E = \int_{E_{\mathrm{th}}}^{\infty} \sigma_{ij}(E)\,\sqrt{\frac{2 e E}{m_{\mathrm{e}}}}\,f_{\mathrm{e}}(E)\,\mathrm{d}E
$$

- **公式来源**：气体动理论与等离子体碰撞速率定义（Lieberman & Lichtenberg 2005 Eq. 3.1.14；Hagelaar & Pitchford 2005；`docs/PHYSICS_MODELS.md`）。
- **SI 单位**： $\sigma_{ij}$ 为 $\mathrm{m^2}$ ， $v(E)$ 为 $\mathrm{m\,s^{-1}}$ ， $f_{\mathrm{e}}(E)\,\mathrm{d}E$ 无量纲，因此 $k_{ij}$ 的单位严格为 $\mathrm{m^3\,s^{-1}}$ 。
- **适用条件与近似假设**：仅依赖电子速度分布的各向同性零阶球谐分量（两项近似下的 $f_0$ ）；忽略电子–电子关联与多体碰撞；要求 $f_{\mathrm{e}}(E)$ 与 $\sigma_{ij}(E)$ 使用一致的能量坐标单位（同为 $\mathrm{eV}$ ）。

由速率系数 $k_{ij}$ 进入碰撞–辐射（CR）速率方程时，必须严格区分三个量纲截然不同的物理量，这是 ArSpecTwin 物理审查反复核对的红线之一（见 `docs/PHYSICS_MODELS.md` 与 `docs/project_status.zh.md`）：

| 物理量 | 数学定义 | SI 单位 | 物理含义与常见陷阱 |
|---|---|---|---|
| **速率系数** $k_{ij}$ | $\int_{E_{\mathrm{th}}}^{\infty}\sigma_{ij} v f_{\mathrm{e}}\,\mathrm{d}E$ | $\mathrm{m^3\,s^{-1}}$ | 仅取决于截面与 EEDF，**与电子密度 $n_{\mathrm{e}}$ 无关** |
| **电子一阶过程率** $r_{ij}$ | $r_{ij} = n_{\mathrm{e}} k_{ij}$ | $\mathrm{s^{-1}}$ | 进入速率矩阵 $\mathbf{M}$ 的矩阵元（与爱因斯坦 $A_{ul}$ 同量纲） |
| **绝对粒子数通量** $\Phi_{ij}$ | $\Phi_{ij} = r_{ij} n_i = n_{\mathrm{e}} k_{ij} n_i$ | $\mathrm{m^{-3}\,s^{-1}}$ | 单位体积、单位时间从态 $i$ 流入态 $j$ 的原子数 |
| **归一化布居通量** $F_{ij}$ | $F_{ij} = r_{ij} f_i = n_{\mathrm{e}} k_{ij} f_i$ | $\mathrm{s^{-1}}$ | 对应归一化布居 $f_i = n_i / n_{\mathrm{Ar}}$ （ $\sum f_i = 1$ ），每个总氩原子分摊的转移频率 |

> **工程警示（防止重复乘 $n_{\mathrm{e}}$ ）**：在 `src/arspectwin/kinetics/maxwellian_network.py` 与 `src/arspectwin/kinetics/stepwise_4s4p.py` 中，写入 `RateProcess.rate_s` 的已经是完成乘法的一阶过程率 $r_{ij} = n_{\mathrm{e}} k_{ij}$ （单位 $\mathrm{s^{-1}}$ ）。因此在下游做供体通量归账（见第 5 章与 `docs/m2/m2_751_donor_budget.zh.md`）时，通量直接等于 `process.rate_s * f_donor`，**严禁再乘一次 $n_{\mathrm{e}}$**。同时，`temperature_rate_bundle.py::select_rate_records` 明确保持速率系数 $k_{ij}$ 不做 $n_{\mathrm{e}}$ 缩放，直到节点装配阶段 `assemble_temperature_node_with_coverage` 才统一注入 `electron_density_m3`。

---

## 3.2 EEDF 与 EEPF 的数学关系：为什么 $T_{\mathrm{e}}$ 不能盲目换算为 $E/N$

文献与仿真软件（如 BOLSIG+、LoKI-B）中并存两套极易混淆的分布表示：EEDF $f_{\mathrm{e}}(E)$ （或 $P(E)$ ）与 **电子能量概率函数（EEPF）** $g_{\mathrm{p}}(E)$ （在 BOLSIG+ 文献中常记为 $F_0(E)$ ）。两者通过三维速度空间的相空间雅可比（Jacobian）因子 $\sqrt{E}$ 联系。

### 3.2.1 三维相空间雅可比与麦克斯韦分布

在三维速度空间中，速度各向同性分布 $f(\mathbf{v}) = f(v)$ 满足 $\int_{0}^{\infty} 4\pi v^2 f(v)\,\mathrm{d}v = 1$ 。由 $E = \frac{1}{2} m_{\mathrm{e}} v^2 / e$ 得 $v \propto E^{1/2}$ 与 $\mathrm{d}v \propto E^{-1/2}\,\mathrm{d}E$ ，因此速度球壳体积元 $4\pi v^2\,\mathrm{d}v \propto E^{1/2}\,\mathrm{d}E$ 。由此将 EEDF 分解为态密度因子 $\sqrt{E}$ 与 EEPF $F_0(E)$ 之积：

$$
P(E) \equiv f_{\mathrm{e}}(E) = \sqrt{E}\,F_0(E), \qquad \int_{0}^{\infty} \sqrt{E}\,F_0(E)\,\mathrm{d}E = 1
$$

- **单位对照**： $P(E)$ 单位为 $\mathrm{eV^{-1}}$ ；而 EEPF $F_0(E) = P(E)/\sqrt{E}$ 的单位为 $\mathrm{eV^{-3/2}}$ 。
- **代码防御契约**：正因两者相差 $\sqrt{E}$ 因子且积分核不同，`src/arspectwin/kinetics/electron_average.py` 中 `EnergyProbabilityDensity` 的文档字符串明确警示：`EEPF samples must be converted first`。如果用户误把 BOLSIG+ 输出的 EEPF 数组直接传给期望 EEDF 的积分器，其直接梯形积分 $\int F_0(E)\,\mathrm{d}E$ 通常远不等于 1，会被归一化门禁立即拦截（见 §3.4.1）。

当电子气体处于热力学平衡（电子–电子库仑碰撞足够频繁，或作为理想参考模型假设）时，分布由单一电子温度 $T_{\mathrm{e}}$ （单位 $\mathrm{eV}$ ）表征，即**麦克斯韦（Maxwellian）分布**：

$$
P_{\mathrm{M}}(E; T_{\mathrm{e}}) = \frac{2}{\sqrt{\pi}} \frac{\sqrt{E}}{T_{\mathrm{e}}^{3/2}} \exp\!\left(-\frac{E}{T_{\mathrm{e}}}\right), \qquad E \ge 0
$$

对应的 EEPF 为纯指数函数：

$$
F_{0,\mathrm{M}}(E; T_{\mathrm{e}}) = \frac{2}{\sqrt{\pi}\,T_{\mathrm{e}}^{3/2}} \exp\!\left(-\frac{E}{T_{\mathrm{e}}}\right)
$$

- **公式来源**：麦克斯韦–玻尔兹曼速度分布变换至能量坐标（Lieberman & Lichtenberg 2005 §3.1；`electron_average.py::maxwellian_reference`）。
- **验证归一化与平均能量**：令 $x = E/T_{\mathrm{e}}$ ，利用伽马函数 $\Gamma(3/2) = \frac{\sqrt{\pi}}{2}$ 与 $\Gamma(5/2) = \frac{3\sqrt{\pi}}{4}$ ，立得：

$$
\int_{0}^{\infty} P_{\mathrm{M}}(E)\,\mathrm{d}E = \frac{2}{\sqrt{\pi}}\Gamma\!\left(\frac{3}{2}\right) = 1, \qquad \langle E \rangle_{\mathrm{M}} = \int_{0}^{\infty} E\,P_{\mathrm{M}}(E)\,\mathrm{d}E = \frac{2}{\sqrt{\pi}} T_{\mathrm{e}} \Gamma\!\left(\frac{5}{2}\right) = \frac{3}{2} T_{\mathrm{e}}
$$

在半对数坐标 $\ln F_0(E)$ 对 $E$ 的图像上，麦克斯韦分布是一条斜率为 $-1/T_{\mathrm{e}}$ 的直线。这一几何特征使 EEPF 成为朗缪尔探针诊断中最直观的分布偏离检验工具。

### 3.2.2 德鲁伊维斯泰因（Druyvesteyn）分布与高能尾耗尽

在弱电离、中等气压的惰性气体直流或射频放电中，电子–电子碰撞频率远低于电子–中性原子弹性与非弹性碰撞频率，分布往往显著偏离麦克斯韦形。若仅考虑恒定动量传递截面下的弹性碰撞与稳恒电场平衡，电子分布趋向**德鲁伊维斯泰因（Druyvesteyn）分布**（Lieberman & Lichtenberg 2005 §18.2）。更一般地，可用广义 $\gamma$ 参数族统一描述从麦克斯韦（ $s = 1$ ）到德鲁伊维斯泰因（ $s = 2$ ）的平滑过渡：

$$
P_s(E; \langle E \rangle) = c_1(s) \frac{\sqrt{E}}{\langle E \rangle^{3/2}} \exp\!\left[-c_2(s)\left(\frac{E}{\langle E \rangle}\right)^s\right]
$$

其中系数由归一化 $\int_0^\infty P_s\,\mathrm{d}E = 1$ 与平均能量 $\int_0^\infty E P_s\,\mathrm{d}E = \langle E \rangle$ 唯一确定：

$$
c_1(s) = s\,\frac{\left[\Gamma\!\left(\frac{5}{2s}\right)\right]^{3/2}}{\left[\Gamma\!\left(\frac{3}{2s}\right)\right]^{5/2}}, \qquad c_2(s) = \left[\frac{\Gamma\!\left(\frac{5}{2s}\right)}{\Gamma\!\left(\frac{3}{2s}\right)}\right]^s
$$

对 $s = 1$ （麦克斯韦）， $c_2(1) = 3/2$ ，恢复 $E/T_{\mathrm{e}} = \frac{3}{2} E/\langle E \rangle$ ；对 $s = 2$ （德鲁伊维斯泰因）， $c_2(2) = [\Gamma(5/4)/\Gamma(3/4)]^2 \approx 0.5472$ ，其半对数 EEPF 呈下凹抛物线，意味着在**相同平均电子能量 $\langle E \rangle$ （即相同有效温度 $T_{\mathrm{eff}} = \frac{2}{3}\langle E \rangle$ ）**下，德鲁伊维斯泰因分布在 $E > 11.55\,\mathrm{eV}$ （氩 $4s$ 激发阈值）处的高能尾部电子数比麦克斯韦分布低数个数量级！

在实际低温氩放电中，除了弹性散射的拉姆绍尔（Ramsauer–Townsend）极小值（在 $E \approx 0.25\,\mathrm{eV}$ 附近）导致的低能电子堆积外，当电子能量跨越 $11.55\,\mathrm{eV}$ 激发阈和 $15.76\,\mathrm{eV}$ 电离阈时，剧烈的非弹性碰撞损失会进一步“削平”高能尾，形成典型的**高能尾耗尽（Depleted High-Energy Tail）**或双温（Bi-Maxwellian）EEPF。

### 3.2.3 为什么麦克斯韦 $T_{\mathrm{e}}$ 不能被盲目换算为约化电场 $E/N$ ？

初学者在将 OES 诊断结果与放电仿真对接时，最常犯的概念性错误是：由光谱拟合得到一个麦克斯韦电子温度 $T_{\mathrm{e}}$ ，再简单按照 $\langle E \rangle = \frac{3}{2} T_{\mathrm{e}}$ 去反查 BOLSIG+ 表格，宣称测得了约化电场 $E/N$ （单位汤森， $\mathrm{1\,Td = 10^{-21}\,V\,m^2}$ ）。在物理上，这一换算在低温氩等离子体中**严禁使用**，原因有三：

1. **映射依赖完整碰撞截面积与电离度**：在给定 $E/N$ 下求解稳态电子玻尔兹曼方程得到的 EEDF 强烈依赖于气体组分、电离度 $n_{\mathrm{e}}/n_{\mathrm{Ar}}$ （库仑碰撞促使其向麦克斯韦弛豫）、亚稳态比例（超弹性碰撞向高能尾泵浦电子）以及电场角频率 $\omega / N$ ；同一平均能量 $\langle E \rangle$ 对应的非麦克斯韦尾部与麦克斯韦尾部对基态 $11.55\text{–}13.5\,\mathrm{eV}$ 激发速率系数的影响可相差 1–3 个数量级。
2. **不同阈值过程对 EEDF 局部能区敏感性不同**： $4s \to 4p$ 逐级激发阈值仅 $1.3\text{–}1.9\,\mathrm{eV}$ ，采样的是 EEDF 主体（Bulk）；而基态 $\to 4s/4p$ 激发阈值高达 $11.55\text{–}13.48\,\mathrm{eV}$ ，采样的是 EEDF 远尾（Tail）。用单一 $T_{\mathrm{e}}$ 强行匹配 $E/N$ 的平均能量，会同时扭曲主体与尾部速率的相对比值。
3. **ArSpecTwin 的双路径架构隔离**：正因如此，ArSpecTwin 在源码层面刻意将两条路线彻底隔离，拒绝任何隐式的 $T_{\mathrm{e}} \leftrightarrow E/N$ 换算：
   - **麦克斯韦参考路径**（`src/arspectwin/kinetics/electron_average.py` 与 `maxwellian_network.py`）：明确标注 `assumed_Maxwellian_reference_not_BOLSIG`，强制要求 `reduced_field_Td is None`（见 `temperature_rate_bundle.py` 第 85 行），把 $T_{\mathrm{e}}$ 严格界定为“假设麦克斯韦分布的能量尺度”（`simulation_assumption_only`）。
   - **外部玻尔兹曼 $E/N$ 路径**（`src/arspectwin/kinetics/rates.py` 与 `config.py`）：`RateTable` 以严格递增的正数组 `reduced_field_Td` 和 `rate_coefficient_m3_s` 为契约，调用 `interpolate_rate_table` 在对数–对数空间执行插值：

     ```math
     k(E/N) = \exp\!\Big(\mathrm{interp}\big(\ln(E/N),\;\ln(E/N)_{\mathrm{tab}},\;\ln k_{\mathrm{tab}}\big)\Big)
     ```

     且当查询点超出表列 $[ (E/N) _ {\min}, (E/N) _ {\max} ]$ 区间时**直接抛出 `ValueError` 拒绝外推**，并要求 `RateCoefficientSnapshot` 显式记录外部玻尔兹曼求解器名称、版本、输入/输出 SHA-256 哈希与气体组分。

---

## 3.3 截面阈值与近阈值政策：`zero_onset` 与 `clipped_table` 的敏感性解剖

理论或实验给出的 LXCat 截面表并不是连续解析函数，而是离散的能量–截面数据对 $\{(E_m, \sigma_m)\} _ {m=0}^{M-1}$ 外加一个表头声明的名义阈值 $E_{\mathrm{th}}$ （`threshold_eV`）。在处理 NGFSRDW（相对论扭曲波近似，Relativistic Distorted-Wave）给出的 Ar I $4s \to 4p$ 逐级激发与 $4s$ 态间混合截面表时，研究团队遭遇了一个极具代表性的真实科研难题：**原始截面表在名义阈值 $E_{\mathrm{th}}$ 处的采样并不总是恰好等于零，有时存在 $E_m \le E_{\mathrm{th}}$ 的亚阈值点，有时首个高于阈值的采样点 $E_+$ 处的截面值 $\sigma(E_+)$ 已经很大**。

### 3.3.1 两种近阈值政策的数学定义与源码实现

为了在不篡改原始 LXCat 字节、也不编造物理阈值定律（如 Wigner 阈律）的前提下进行受控数值积分，`src/arspectwin/kinetics/ngfsrdw_stepwise.py::average_ngfsrdw_maxwellian` 定义了两种显式、必须由调用方指定的**近阈值起始政策（Onset Policy）**，分别对应 `OnsetPolicy = Literal["zero_onset", "clipped_table"]`。

前提门禁（第 190–191 行）：无论选择哪种政策，若截面表首采样点高于名义阈值（`energy[0] > threshold`），说明阈值到首点之间完全缺乏原始表支撑，函数**直接拒绝计算**（`raise ValueError("missing threshold interval; no extrapolation/filling allowed")`），绝不静默补零或线性外推。这一门禁直接决定了第 4 章将详细解剖的 `1s4 → 2p5`（751 nm）缺项命运。

当 `energy[0] <= threshold` 满足时，设原表中所有严格高于阈值的能量采样点构成有序子集 $E_1 < E_2 < \dots < E_r$ （即 `above = energy > threshold`），积分网格统一构造为 `grid = [threshold, E_1, E_2, ..., E_r]`。两种政策的唯一差异落在首节点 $E = E_{\mathrm{th}}$ 处的截面取值 $\sigma_{\mathrm{start}}$ （第 197–198 行）：

1. **`zero_onset`（零起始政策）**：强制丢弃所有 $E \le E_{\mathrm{th}}$ 的采样点，并在阈值处插入 $\sigma_{\mathrm{start}} = 0$ ，于是第一段 $[E_{\mathrm{th}}, E_1]$ 上截面从 $0$ 线性上升到 $\sigma(E_1)$ ：

   ```math
   \sigma_{\mathrm{zero}}(E) = \frac{E - E_{\mathrm{th}}}{E_1 - E_{\mathrm{th}}}\,\sigma(E_1), \qquad E \in [E_{\mathrm{th}}, E_1]
   ```

2. **`clipped_table`（截断原表插值政策）**：保留原分段线性插值表在阈值处的连续截断值 $\sigma_{\mathrm{start}} = \mathrm{interp}(E_{\mathrm{th}}, E_{\mathrm{tab}}, \sigma_{\mathrm{tab}})$ ，随后在 $[E_{\mathrm{th}}, E_1]$ 上从 $\sigma_{\mathrm{start}}$ 线性过渡到 $\sigma(E_1)$ 。当原表在阈值两侧夹逼出非零插值时，`clipped_table` 在首区间 $[E_{\mathrm{th}}, E_1]$ 的积分面积大于 `zero_onset`。

在积分器数值实现上，`average_ngfsrdw_maxwellian` 还包含一处极易被忽视的浮点稳定性细节（第 199–229 行）：原子碰撞截面通常处于 $10^{-21}\text{–}10^{-18}\,\mathrm{m^2}$ 量级；若直接把 $\sigma(E) \sim 10^{-20}$ 送入 `scipy.integrate.quad(..., epsabs=1e-12)`，绝对容差 $10^{-12}$ 会比被积函数本身大出 8 个数量级，导致自适应求积器在粗略步长下“误以为已收敛”而给出惨重误差！因此代码首先提取 `scale = float(np.max(values))`，将被积函数按无量纲化截面 $s(E) = \sigma(E)/\mathrm{scale} \in [0, 1]$ 缩放后再做逐段自适应求积，最后统一乘回前缀因子：

$$
k = \left(\frac{2}{\sqrt{\pi}} \sqrt{\frac{2 e}{m_{\mathrm{e}}}} \frac{\mathrm{scale}}{T_{\mathrm{e}}^{3/2}}\right) \sum_{m} \int_{E_m}^{E_{m+1}} \frac{\sigma(E)}{\mathrm{scale}}\,E\,\exp\!\left(-\frac{E}{T_{\mathrm{e}}}\right)\,\mathrm{d}E
$$

注意上式中麦克斯韦分布的 $\sqrt{E}$ 与电子速率的 $\sqrt{E}$ 相乘恰好化简为一次幂 $E$ ，使得被积核光滑无根号奇性。

### 3.3.2 低 $T_{\mathrm{e}}$ 尾部敏感性与 811/750 线比响应符号翻转案例

为什么首区间 $[E_{\mathrm{th}}, E_1]$ 上微小的截面差异会撬动整个 CR 网络的谱形诊断？观察被积核的权重函数 $W(E; T_{\mathrm{e}}) = E \exp(-E/T_{\mathrm{e}})$ ：该函数在 $E = T_{\mathrm{e}}$ 处取极大值，并在 $E > T_{\mathrm{e}}$ 区域随 $E/T_{\mathrm{e}}$ 呈指数衰减。对于激发阈值 $E_{\mathrm{th}} \gtrsim T_{\mathrm{e}}$ （尤其是 $T_{\mathrm{e}} = 1\text{–}2.5\,\mathrm{eV}$ 时的 $4s \to 4p$ 逐级激发，其 $E_{\mathrm{th}} \approx 1.3\text{–}1.9\,\mathrm{eV}$ 恰好位于权重峰值附近或右翼，而基态激发则落在陡峭指数衰减尾端），紧邻阈值上方的第一段能量区间 $[E_{\mathrm{th}}, E_1]$ 往往贡献了相当可观的总速率系数份额。

ArSpecTwin 在真实科研迭代中专门构造了一套**单因素响应对照实验**（详见 `docs/notes/onset_policy_controls.zh.md`），在固定 $T_{\mathrm{e}} = 2.5\,\mathrm{eV}$ 、基线条件 $n_{\mathrm{e}} = 10^{16}\,\mathrm{m^{-3}}$ 、共振逃逸因子 $(\beta_{1\mathrm{s}4}, \beta_{1\mathrm{s}2}) = (0.01, 0.1)$ 下，分别对 $n_{\mathrm{e}}$ 、 $\beta_{1\mathrm{s}4}$ 和 $\beta_{1\mathrm{s}2}$ 执行单因素翻倍，并在 `zero_onset` 与 `clipped_table` 两种政策下各自相对于自身基线计算响应。真实记录的数据汇总如下：

| 唯一变化 | `zero_onset` 归一化谱形差（%） | `clipped_table` 归一化谱形差（%） | `zero_onset` 线比 $811/750$ 变化（%） | `clipped_table` 线比 $811/750$ 变化（%） |
|---|---:|---:|---:|---:|
| $n_{\mathrm{e}} \times 2$ | $0.926962$ | $1.187541$ | $+0.837995$ | $+1.212311$ |
| $\beta_{1\mathrm{s}4} \times 2$ | $0.474510$ | $0.613233$ | $-0.419510$ | $-0.613049$ |
| $\beta_{1\mathrm{s}2} \times 2$ | $0.0271483$ | $0.0340626$ | **$-0.00147892$** | **$+0.00394882$** |

这份真实对照表揭示了两条极为深刻的诊断教训：

1. **宏观排序稳健，但精细线比不保证跨政策保号**：在两种政策下，总信号增减方向一致（ $n_{\mathrm{e}}$ 翻倍增亮，两 $\beta$ 翻倍因共振损耗加剧而微弱变暗），三项单因素引起的全谱归一化 $L_2$ 谱形差排序也保持 $n_{\mathrm{e}} \times 2 > \beta_{1\mathrm{s}4} \times 2 > \beta_{1\mathrm{s}2} \times 2$ 。然而，聚焦到单条常用诊断线比 $811.5311\,\mathrm{nm} / 750.3869\,\mathrm{nm}$ 对 $\beta_{1\mathrm{s}2}$ 翻倍的微小响应时，`zero_onset` 给出 $-0.00147892\%$ ，而 `clipped_table` 却翻转为了 $+0.00394882\%$ ！其物理根源在于： $\beta_{1\mathrm{s}2}$ 增大同时通过 $4s$ 态间混合与逐级通道以相反方向微弱扰动 `2p9`（811 nm 上能级）与 `2p1`（750 nm 上能级）的净供体平衡，当两个竞争通道量级几乎抵消时，近阈值政策引起的百分之几速率偏移足以改变净残差的符号。
2. **切勿把两政策误读为“物理真值置信区间”**：`zero_onset` 与 `clipped_table` 都是对离散表的数值处理假设，均未经过近阈值实验截面验证（见清单 `threshold_model_physically_validated: false`）。绝不能宣称真实物理值必然夹在两者之间，也不能把上述翻转当作某套代码存在 bug 的证据——在 `tests/test_onset_control_comparison.py` 的设计哲学中，测试将响应变号作为如实报告的科学现象，而不强加“必须同号”的人为断言。

---

## 3.4 科学计算核心解剖：`electron_average.py` 的数值工程艺术

如果说 `ngfsrdw_stepwise.py::average_ngfsrdw_maxwellian` 是专用于麦克斯韦解析核的自适应积分器，那么 `src/arspectwin/kinetics/electron_average.py` 则是面向**任意显式数值 EEDF 表**的通用速率积分引擎。该模块仅有 206 行代码，却浓缩了四项教科书级的科学计算与工程防御设计，值得逐行剖析。

### 3.4.1 `EnergyProbabilityDensity`：为什么严禁自动重归一化？

面对用户传入的离散概率密度数组 `(energy_eV, probability_per_eV)`，许多工程脚本的“贴心”做法是默默执行 `pdf = pdf / np.trapezoid(pdf, energy)` 把面积强行拉回 1。在 ArSpecTwin 中，这种静默重归一化被视为严重的科学事故而被彻底禁止。

观察 `EnergyProbabilityDensity.__post_init__`（`electron_average.py` 第 59–88 行）：
1. 强制检查网格一维、长度 $\ge 2$ 、全有限、严格递增、非负，且**起点必须精确为零**（`energy[0] != 0` 立即报错），确保从零能量出发无隐式截断；
2. 要求调用方显式声明网格上界 $E_{\max}$ 之外的截断尾概率 `omitted_probability` $\in [0, 1)$ 与非空文字说明 `description`；
3. 计算网格内梯形积分质量 `mass = float(np.trapezoid(pdf, energy))`，校验：

   ```math
   \left|\int_{0}^{E_{\max}} P_{\mathrm{tab}}(E)\,\mathrm{d}E + p_{\mathrm{omitted}} - 1\right| \le \varepsilon_{\mathrm{norm}} = 10^{-6}
   ```

   其中 `_NORMALIZATION_TOLERANCE = 1e-6`。一旦超差，立即抛出 `ValueError("energy PDF normalization mismatch; no automatic renormalization")`。

为什么要如此严苛？试想三种常见科研失误：
- **误把 EEPF 当作 EEDF 输入**：缺少 $\sqrt{E}$ 因子，积分严重偏离 1；自动重归一化会伪造出一个形状完全错误的“合法分布”，使所有下游速率错误数倍却毫无报错。
- **高能截断过早**：例如对 $T_{\mathrm{e}} = 5\,\mathrm{eV}$ 的麦克斯韦分布只采样到 $E_{\max} = 20\,\mathrm{eV}$ ，丢掉了约 $5\%$ 的高能尾却填了 `omitted_probability = 0.0`；自动重归一化会把丢掉的 $5\%$ 尾部质量平均摊派到低能主体上，系统性地抬高逐级激发速率并抹掉截断审计痕迹。
- **单位错配**：例如分布以 $\mathrm{J^{-1}}$ 给出而网格以 $\mathrm{eV}$ 给出，积分差 $1.6\times 10^{-19}$ 倍；自动重归一化会掩盖单位 bug。

拒绝自动重归一化，本质上是把“概率守恒审计”转化为一道零容忍的物理类型检查。

### 3.4.2 二次加密网格：解析原点处的 $\sqrt{E}$ 导数奇性

考察麦克斯韦分布 $P_{\mathrm{M}}(E) = \frac{2}{\sqrt{\pi}} T_{\mathrm{e}}^{-3/2} \sqrt{E} \exp(-E/T_{\mathrm{e}})$ 在 $E \to 0^+$ 处的性态：其一阶导数为

$$
\frac{\mathrm{d}P_{\mathrm{M}}}{\mathrm{d}E} = \frac{2}{\sqrt{\pi}\,T_{\mathrm{e}}^{3/2}}\left(\frac{1}{2\sqrt{E}} - \frac{\sqrt{E}}{T_{\mathrm{e}}}\right)\exp\!\left(-\frac{E}{T_{\mathrm{e}}}\right) \sim \frac{1}{\sqrt{\pi}\,T_{\mathrm{e}}^{3/2}}\,E^{-1/2} \to +\infty \qquad (E \to 0^+)
$$

由于原点处存在无界导数奇性（尖垂直切线），若在 $E \in [0, E_{\max}]$ 上使用等距均匀网格 $E_k = k \Delta E$ 做分段线性插值与梯形求积，经典欧拉–麦克劳林（Euler–Maclaurin）误差公式失效！具体而言，第一段 $[0, \Delta E]$ 上 $\int_0^{\Delta E} \sqrt{E}\,\mathrm{d}E = \frac{2}{3}(\Delta E)^{3/2}$ ，而梯形法则给出 $\frac{1}{2}(\Delta E)^{3/2}$ ，仅第一个子区间就产生了 $\frac{1}{6}(\Delta E)^{3/2} = O(N^{-3/2})$ 的不可消除误差，拖累整个梯形求积从二阶精度 $O(N^{-2})$ 退化为 $O(N^{-3/2})$ 。当 $E_{\max} = 100\,\mathrm{eV}, T_{\mathrm{e}} = 1\,\mathrm{eV}, N = 1000$ 时，仅原点奇性就可能令梯形归一化误差突破 $10^{-6}$ 容差！

`maxwellian_reference`（`electron_average.py` 第 124 行）用一行极简代码优雅地化解了这一奇性——构造**二次加密网格（Quadratic Energy Grid）**：

```python
energy = np.linspace(0, np.sqrt(max_energy_eV), points) ** 2
```

设 $u_k = k \Delta u$ （ $\Delta u = \sqrt{E_{\max}} / (N-1)$ ），则 $E_k = u_k^2$ 。在原点附近，第一个步长被压缩为 $E_1 = (\Delta u)^2 = E_{\max}/(N-1)^2 = O(N^{-2})$ ，因此首区间积分绝对误差骤降至 $O(E_1^{3/2}) = O(N^{-3})$ ！同时，远离原点时网格平滑过渡到 $\Delta E_k = E_{k+1} - E_k = (2k+1)(\Delta u)^2 \approx 2\sqrt{E_k}\Delta u$ ，既充分解析了 $E \to 0^+$ 的陡峭前沿与 $E \sim T_{\mathrm{e}}$ 的主体峰，又不会在衰减至零的高能远尾浪费过多点数，使全局梯形归一化稳健恢复 $O(N^{-2})$ 收敛速率。

### 3.4.3 神来之笔： $u = \sqrt{E}$ 变量代换与 4 点 Gauss–Legendre 精确求积的代数证明

现在来到全章最精彩的数值分析核心。假设我们手头有两张均定义为**分段线性插值**的离散表：
- 截面表 $\sigma(E)$ ，断点集为 $\{E^{\sigma} _ a\}$ ；
- 能量概率密度表 $P(E)$ ，断点集为 $\{E^{P} _ b\}$ 。

我们要计算覆盖区间 $[E_{\mathrm{th}}, E_{\mathrm{up}}]$ （其中 $E_{\mathrm{up}} = \min(E^{\sigma} _ {\max}, E^{P} _ {\max})$ ）上的精确速率积分：

$$
k_{\mathrm{cov}} = \sqrt{\frac{2 e}{m_{\mathrm{e}}}} \int_{E_{\mathrm{th}}}^{E_{\mathrm{up}}} \sigma(E)\,\sqrt{E}\,P(E)\,\mathrm{d}E
$$

如果直接在 $E$ 坐标下积分，即便先合并两张表的所有断点构成联合分区 $E_{\mathrm{th}} = x_0 < x_1 < \dots < x_K = E_{\mathrm{up}}$ ，在每个子区间 $[x_m, x_{m+1}]$ 内， $\sigma(E)$ 与 $P(E)$ 虽均为 $E$ 的一次多项式，但乘上 $\sqrt{E}$ 后，被积函数 $\sigma(E) P(E) \sqrt{E}$ 变成非多项式的无理函数；当 $x_m = 0$ （例如极低阈值过程）时导数奇性还会进一步破坏标准多项式求积精度。

观察 `src/arspectwin/kinetics/electron_average.py` 第 185–201 行采取的**变量代换**：令

$$
u = \sqrt{E} \quad \Longleftrightarrow \quad E = u^2, \qquad \mathrm{d}E = 2 u\,\mathrm{d}u
$$

将代换代入任意一个合并后的子区间 $[x_m, x_{m+1}]$ （映射为 $u \in [u_m, u_{m+1}]$ ，其中 $u_m = \sqrt{x_m}, u_{m+1} = \sqrt{x_{m+1}}$ ）：

$$
I_m = \int_{x_m}^{x_{m+1}} \sigma(E)\,\sqrt{E}\,P(E)\,\mathrm{d}E = \int_{u_m}^{u_{m+1}} \sigma(u^2) \cdot u \cdot P(u^2) \cdot (2 u\,\mathrm{d}u) = \int_{u_m}^{u_{m+1}} 2 u^2\,\sigma(u^2)\,P(u^2)\,\mathrm{d}u
$$

**定理（4 点 Gauss–Legendre 求积的解析精确性）**：在每个合并断点子区间 $[u_m, u_{m+1}]$ 上，设 $\sigma(E)$ 与 $P(E)$ 为关于 $E$ 的分段线性插值函数，则 4 点 Gauss–Legendre 求积公式对 $I_m$ 的计算结果**在精确算术下零截断误差（解析精确）**。

**证明**：
1. 因为合并后的断点集 `breaks` 包含了区间 $(E_{\mathrm{th}}, E_{\mathrm{up}})$ 内 $\sigma(E)$ 与 $P(E)$ 的全部原始节点，所以在任意单个子区间 $E \in [x_m, x_{m+1}]$ 内部不存在任何折点。
2. 因此， $\sigma(E)$ 与 $P(E)$ 在 $[x_m, x_{m+1}]$ 上分别是关于 $E$ 的一次多项式：

   ```math
   \sigma(E) = a_m E + b_m, \qquad P(E) = c_m E + d_m
   ```

3. 代入 $E = u^2$ ，得关于 $u$ 的表达式：

   ```math
   \sigma(u^2) = a_m u^2 + b_m \in \mathbb{P}_2(u), \qquad P(u^2) = c_m u^2 + d_m \in \mathbb{P}_2(u)
   ```

   两者皆为次数不超过 $2$ 的多项式。
4. 于是子区间内的完整被积函数为：

   ```math
   G_m(u) \equiv 2 u^2\,\sigma(u^2)\,P(u^2) = 2 u^2 (a_m u^2 + b_m)(c_m u^2 + d_m) = 2 a_m c_m u^6 + 2(a_m d_m + b_m c_m) u^4 + 2 b_m d_m u^2
   ```

   这是一个次数**严格不超过 6** 的纯偶次多项式，即 $\deg(G_m) \le 6$ 。
5. 由高斯求积基本定理，具有 $n$ 个勒让德正交节点的 Gauss–Legendre 求积公式的代数精度（Degree of Exactness）为 $2n - 1$ 。取 $n = 4$ ，其代数精度为：

   ```math
   2 \times 4 - 1 = 7 \ge 6 = \deg(G_m)
   ```

   将区间 $[u_m, u_{m+1}]$ 仿射映射至标准区间 $[-1, 1]$ ： $u(\xi) = \frac{u_{m+1} + u_m}{2} + \frac{u_{m+1} - u_m}{2}\xi$ （仿射变换不改变多项式次数），则对 4 个标准节点 $\{\xi_q\} _ {q=1}^4$ 与权重 $\{w_q\} _ {q=1}^4$ ：

   ```math
   \frac{u_{m+1} - u_m}{2} \sum_{q=1}^{4} w_q\,G_m\!\big(u(\xi_q)\big) = \int_{u_m}^{u_{m+1}} G_m(u)\,\mathrm{d}u = I_m
   ```

   等式**解析成立，截断误差恒为零**。 $\blacksquare$

> **思考**：为什么不用 3 点 Gauss–Legendre？因为 $2\times 3 - 1 = 5 < 6$ ，无法精确积分 $u^6$ 项！因此 $n = 4$ 正好是使该分段线性物理积分达到解析精确的**最小节点数**。

回头欣赏 `electron_average.py` 第 196–201 行的向量化 NumPy 实现，每一步都与上述证明严丝合缝，且完全不需要 Python 循环或慢速自适应递归：

```python
u = np.sqrt(breaks)
half = np.diff(u) / 2
nodes = (u[1:] + u[:-1])[:, None] / 2 + half[:, None] * _NODES
samples = nodes**2
values = 2 * nodes**2 * np.interp(samples, energy, sigma) * np.interp(samples, grid, pdf)
rate = _VELOCITY * float(np.sum(half * (values @ _WEIGHTS)))
```

这里仅需一次矩阵向量乘 `values @ _WEIGHTS`，即可在微秒级时间内给出达到机器双精度（ $\sim 10^{-15}$ ）的分段线性精确积分！

![图 3.1 Maxwellian EEDF 与 u=sqrt(E) 变量代换下的 4 点 Gauss–Legendre 数值求积精度](./figures/png/tb03_eedf_and_quadrature.png)

### 3.4.4 截断尾概率的解析审计与 `tail_rate_error_bounded = False` 的深刻教训

由于离散能量网格总有有限上界 $E_{\max}$ ，对于麦克斯韦分布，网格之外 $[E_{\max}, \infty)$ 的精确概率质量可由**正则化上不完全伽马函数（Regularized Upper Incomplete Gamma Function）** $Q(a, x)$ 解析给出。令 $t = E/T_{\mathrm{e}}$ 与 $x = E_{\max}/T_{\mathrm{e}}$ ：

$$
p_{\mathrm{tail}}(E_{\max}; T_{\mathrm{e}}) = \int_{E_{\max}}^{\infty} \frac{2}{\sqrt{\pi}} \frac{\sqrt{E}}{T_{\mathrm{e}}^{3/2}} e^{-E/T_{\mathrm{e}}}\,\mathrm{d}E = \frac{1}{\Gamma(3/2)} \int_{x}^{\infty} t^{3/2 - 1} e^{-t}\,\mathrm{d}t = Q\!\left(\frac{3}{2},\,\frac{E_{\max}}{T_{\mathrm{e}}}\right)
$$

在 SciPy 中，这精确对应 `scipy.special.gammaincc(1.5, max_energy_eV / temperature_eV)`（`electron_average.py` 第 130 行与 `ngfsrdw_stepwise.py` 第 192 行）。当截面表上界 $E^{\sigma} _ {\max}$ 低于 EEDF 上界 $E^{P} _ {\max}$ 时，`average_excitation_rate` 第 177–179 行还会额外累加 $[E^{\sigma} _ {\max}, E^{P} _ {\max}]$ 上的梯形概率质量，汇总为 `uncovered_probability`，并在其超过 `max_uncovered_probability`（默认 $10^{-6}$ ）时拒绝积分。

然而，请特别注意 `ElectronRateAverage` 与 `NGFSRDWRateAverage` 两个返回结构体中一个看似不起眼、却始终硬编码为 `False` 的布尔字段：

```python
tail_rate_error_bounded: bool = False
```

**为什么即便 `uncovered_probability < 1e-6`，截断尾部引起的速率误差依然不能宣称有界？** 从数学上考察截断掉的尾部速率贡献：

$$
\Delta k_{\mathrm{tail}} = \int_{E_{\mathrm{up}}}^{\infty} \sigma(E)\,\sqrt{\frac{2 e E}{m_{\mathrm{e}}}}\,P(E)\,\mathrm{d}E
$$

设已知 $\int_{E_{\mathrm{up}}}^{\infty} P(E)\,\mathrm{d}E = \varepsilon \le 10^{-6}$ 。要想把 $\Delta k_{\mathrm{tail}}$ 控制在 $\varepsilon$ 的常数倍以内，需要满足两个额外条件：
1. 在未知区域 $E > E_{\mathrm{up}}$ 上，截面 $\sigma(E)$ 存在已知上界 $\sigma_{\max}$ （但原始离散表在 $E > E^{\sigma} _ {\max}$ 处未提供任何数据，从数学上无法排除未知的宽共振峰或电离耦合结构）；
2. 更关键的是，速率积分核还包含无界递增的速度因子 $v(E) \propto \sqrt{E}$ ！即便 $\sigma(E)$ 有界，对于高阈值过程（例如 $E_{\mathrm{th}} = 13.5\,\mathrm{eV}$ 且 $T_{\mathrm{e}} = 0.8\,\mathrm{eV}$ ），整条覆盖区间 $[E_{\mathrm{th}}, E_{\mathrm{up}}]$ 上的总有效概率本身就可能只有 $10^{-7}$ 量级！此时哪怕全局尾概率 $\varepsilon = 10^{-7}$ 远小于 $10^{-6}$ ，这 $10^{-7}$ 的高能尾却可能占据了**超过阈值电子总数的 $50\%$ 甚至 $99\%$**，导致相对速率误差高达 $O(1)$ ！

因此，ArSpecTwin 在类型契约中永远将 `tail_rate_error_bounded` 保持为 `False`，以此提醒使用者：概率尾容差只是对分布截断的必要卫生检查，绝不是反应速率截断误差的严格数学上界。

---

## 3.5 微观可逆性与详细平衡（Klein–Rosseland 关系）

一个自洽的碰撞–辐射网络不能只有向上的电子碰撞激发（ $l \to u$ ），还必须包含对应的逆过程——**超弹性电子碰撞退激发（Superelastic Electron-Impact De-excitation， $u \to l$ ）**，即处于高能级 $u$ 的原子将激发能 $\Delta E = E_u - E_l$ 返还给自由电子使其加速。如果没有逆过程，当电子密度趋于无穷大时，态布居将无法收敛到热力学要求的玻尔兹曼分布。

### 3.5.1 从微观可逆性到麦克斯韦详细平衡的严格推导

根据量子散射理论的时间反演不变性与统计力学中的**微观可逆性原理（Principle of Microscopic Reversibility）**，正向激发截面 $\sigma_{lu}(E)$ 与逆向退激发截面 $\sigma_{ul}(E')$ 满足 **克莱因–罗斯兰德（Klein–Rosseland）关系**（Klein & Rosseland 1921；Lieberman & Lichtenberg 2005 Eq. 8.2.9）：

$$
g_u\,E'\,\sigma_{ul}(E') = g_l\,E\,\sigma_{lu}(E), \qquad E' = E - \Delta E \ge 0
$$

- **公式来源**：量子跃迁矩阵元的时间反演对称性与相空间态密度守恒（Klein & Rosseland 1921；Oxenius 1986 §1.4；Kunze 2009 §5.1）。
- **符号与 SI 单位**： $g_l, g_u$ 分别为下、上能级的无量纲统计权重（简并度 $2J+1$ ）； $\Delta E = E_u - E_l > 0$ 为两能级的精确原子能级差（ $\mathrm{eV}$ ）； $E \ge \Delta E$ 为激发入射电子能量， $E' = E - \Delta E \ge 0$ 为退激发入射电子能量；截面单位均为 $\mathrm{m^2}$ 。
- **适用条件与近似假设**：该微观截面关系对**任意电子能量分布**均严格成立，不依赖热力学平衡假设！前提是两个能级均为简并子能级布居均匀的精细能级（或已按统计权重平均的有效态）。

现在将 Klein–Rosseland 关系代入逆向退激发速率系数 $k_{ul}$ 的一般定义式：

$$
k_{ul} = \int_{0}^{\infty} \sigma_{ul}(E')\,\sqrt{\frac{2 e E'}{m_{\mathrm{e}}}}\,P(E')\,\mathrm{d}E'
$$

利用 $\sigma_{ul}(E') = \frac{g_l}{g_u} \frac{E}{E'} \sigma_{lu}(E)$ 与变量平移 $E = E' + \Delta E$ （ $\mathrm{d}E' = \mathrm{d}E$ ，积分下限 $E' = 0 \mapsto E = \Delta E$ ）：

$$
k_{ul} = \frac{g_l}{g_u} \sqrt{\frac{2 e}{m_{\mathrm{e}}}} \int_{\Delta E}^{\infty} \sigma_{lu}(E)\,\frac{E}{\sqrt{E - \Delta E}}\,P(E - \Delta E)\,\mathrm{d}E
$$

**关键一步**：对于一般的非麦克斯韦 EEDF，上述积分无法化简为 $k_{lu}$ 的代数倍数，必须将 $P(E - \Delta E)$ 与 $\sigma_{lu}(E)$ 逐点相乘后重新做数值积分！但当且仅当电子服从温度为 $T_{\mathrm{e}}$ 的**麦克斯韦分布** $P_{\mathrm{M}}(E) = \frac{2}{\sqrt{\pi}} T_{\mathrm{e}}^{-3/2} \sqrt{E} \exp(-E/T_{\mathrm{e}})$ 时，神奇的因子消去发生了：

$$
\frac{P_{\mathrm{M}}(E - \Delta E)}{\sqrt{E - \Delta E}} = \frac{2}{\sqrt{\pi}\,T_{\mathrm{e}}^{3/2}} \exp\!\left(-\frac{E - \Delta E}{T_{\mathrm{e}}}\right) = \exp\!\left(\frac{\Delta E}{T_{\mathrm{e}}}\right) \frac{P_{\mathrm{M}}(E)}{\sqrt{E}}
$$

将其代回 $k_{ul}$ 的积分中，把与 $E$ 无关的常数因子 $\exp(\Delta E / T_{\mathrm{e}})$ 提到积分号外：

$$
\begin{aligned}
k_{ul} &= \frac{g_l}{g_u} \exp\!\left(\frac{\Delta E}{T_{\mathrm{e}}}\right) \int_{\Delta E}^{\infty} \sigma_{lu}(E)\,\sqrt{\frac{2 e E}{m_{\mathrm{e}}}}\,P_{\mathrm{M}}(E)\,\mathrm{d}E \\
&= \frac{g_l}{g_u}\,k_{lu}\,\exp\!\left(\frac{\Delta E}{T_{\mathrm{e}}}\right)
\end{aligned}
$$

- **公式来源**：麦克斯韦电子分布下的详细平衡（Detailed Balance）关系（Lieberman & Lichtenberg 2005；`src/arspectwin/kinetics/maxwellian_network.py::maxwellian_deexcitation_coefficient`）。
- **SI 单位**： $k_{lu}, k_{ul}$ 均为 $\mathrm{m^3\,s^{-1}}$ ； $\Delta E$ 与 $T_{\mathrm{e}}$ 同为 $\mathrm{eV}$ ，指数宗量无量纲。
- **适用条件与近似假设**：**仅适用于麦克斯韦电子分布**；严格要求正向积分阈值与详细平衡能隙 $\Delta E$ 一致（若原始截面表名义阈值相对原子快照能级差存在微小数毫电子伏偏移，如 NGFSRDW 允许的 $0.002\,\mathrm{eV}$ 或基态表允许的 $0.01\,\mathrm{eV}$ ，必须显式记录偏差 `threshold_minus_atomic_gap_eV`，而不得静默平移截面能量轴）。
- **热力学自洽性验证**：当只有电子碰撞起作用且处于稳态时，正向与逆向通量相等 $n_{\mathrm{e}} k_{lu} n_l = n_{\mathrm{e}} k_{ul} n_u$ ，立得 $n_u / n_l = k_{lu} / k_{ul} = (g_u / g_l)\exp(-\Delta E / T_{\mathrm{e}})$ ，精确还原以电子温度 $T_{\mathrm{e}}$ 为参数的玻尔兹曼分布。

### 3.5.2 源码解剖：对数域防溢出实现与双路径职责边界

在低温氩等离子体中，若计算基态到 $4p$ 态（ $\Delta E \approx 13.48\,\mathrm{eV}$ ）在极低电子温度（例如 $T_{\mathrm{e}} = 0.018\,\mathrm{eV}$ 附近）下的详细平衡因子， $\exp(\Delta E / T_{\mathrm{e}}) \approx \exp(749)$ 将直接超过 IEEE-754 双精度浮点数上限（ $\approx 1.7977\times 10^{308} \approx e^{709.78}$ ）而上溢为 `inf`，即便此时 $k_{lu}$ 极小、两者乘积 $k_{ul}$ 本身完全落在正常双精度范围内（ $\sim 10^{-16}\,\mathrm{m^3\,s^{-1}}$ ）！

因此，`src/arspectwin/kinetics/maxwellian_network.py`（第 54–86 行）中的 `maxwellian_deexcitation_coefficient` 采用了**对数域求值（Log-Domain Evaluation）**：

```python
logarithm = (
    math.log(excitation_rate_m3_s)
    + math.log(lower_degeneracy)
    - math.log(upper_degeneracy)
    + gap_eV / temperature_eV
)
if not math.isfinite(logarithm) or logarithm > math.log(np.finfo(float).max):
    raise ValueError("detailed-balance coefficient overflow")
result = math.exp(logarithm)
```

这一小段代码同时兼顾了三项数值与物理防线：
1. **消除中间溢出**：先将负对数 $\ln k_{lu} \ll 0$ 与大正数 $\Delta E / T_{\mathrm{e}} \gg 0$ 相加抵消，再做一次 `math.exp`，避免 `k_up * math.exp(gap / Te)` 产生 `0.0 * inf = nan`；
2. **显式溢出/下溢拦截**：检查 `logarithm > math.log(np.finfo(float).max)` 与 `result <= 0`，防止静默生成 `inf` 或 `0.0`；
3. **跨模块一致性复核**：在 `src/arspectwin/kinetics/temperature_rate_bundle.py::select_rate_records`（第 342–350 行）与 `stepwise_4s4p.py::add_stepwise_pairs`（第 154–172 行）中，组装网络前都会独立重算 `maxwellian_deexcitation_coefficient`，并以相对容差 `rel_tol=1e-10` 核对输入记录，防止不同 $T_{\mathrm{e}}$ 的正向与逆向速率被误混在同一节点中。

最后再次厘清两条速率模块的职责分工：`src/arspectwin/kinetics/maxwellian_network.py` 负责麦克斯韦假设下的详细平衡推导与网络组装；而 `src/arspectwin/kinetics/rates.py` 则专注于外部玻尔兹曼求解器（非麦克斯韦 $E/N$ 路径）生成的 `RateTable` 对数–对数插值——在外部 $E/N$ 路径下，超弹性退激发速率同样必须由外部求解器基于真实非麦克斯韦 EEDF 积分后显式提供，绝不可套用 `maxwellian_deexcitation_coefficient`。

---

## 3.6 动手实验：`lab03_eedf_gauss_legendre.py`

配套脚本 [lab03_eedf_gauss_legendre.py](./labs/lab03_eedf_gauss_legendre.py) 无需任何受限 LXCat 本地文件，直接调用仓库核心函数 `maxwellian_reference`、`average_excitation_rate` 与 `maxwellian_deexcitation_coefficient`，构造解析可求的合成截面来验证本章全部核心结论。

在项目根目录激活 `.venv` 后运行：

```powershell
.venv/Scripts/python.exe docs/textbook/labs/lab03_eedf_gauss_legendre.py
```

**实验任务与观察要点**：

1. **网格收敛与原点奇性对比**：在 $T_{\mathrm{e}} = 2.0\,\mathrm{eV}, E_{\max} = 100\,\mathrm{eV}$ 下，对比均匀能量网格与二次网格 $E_k = (\mathrm{linspace}(0, \sqrt{E_{\max}}, N))^2$ 的梯形归一化误差 $|\int_0^{E_{\max}} P\,\mathrm{d}E + Q(3/2, E_{\max}/T_{\mathrm{e}}) - 1|$ ，验证 $O(N^{-3/2})$ 与 $O(N^{-2})$ 收敛斜率差异；
2. **4 点 Gauss–Legendre 精确性验证**：构造分段线性截面 $\sigma(E) = S\,(E - E_{\mathrm{th}})$ （ $E \ge E_{\mathrm{th}}$ ），与不完全伽马解析原函数对比，观察 $u = \sqrt{E}$ 代换下 4 点求积达到机器精度（相对误差 $\sim 10^{-15}$ ），而故意将节点改为 3 点时误差立刻跃升；
3. **麦克斯韦 vs. 德鲁伊维斯泰因尾部对比**：固定相同平均能量 $\langle E \rangle = 3.75\,\mathrm{eV}$ （对应 $T_{\mathrm{eff}} = 2.5\,\mathrm{eV}$ ），比较低阈值逐级通道（ $E_{\mathrm{th}} = 1.5\,\mathrm{eV}$ ）与高阈值基态通道（ $E_{\mathrm{th}} = 13.0\,\mathrm{eV}$ ）在两种 EEDF 下的速率系数比值；
4. **`zero_onset` vs. `clipped_table` 敏感性与详细平衡复核**：在粗采样首区间上定量观察两种政策的速率偏移如何随 $T_{\mathrm{e}}$ 降低而放大，并验证低 $T_{\mathrm{e}}$ 下直接指数乘法上溢而对数域 `maxwellian_deexcitation_coefficient` 精确返回。

---

## 3.7 习题与思考题

1. **量纲与单位换算**：在部分早期等离子体文献中，反应速率系数 $k$ 以 $\mathrm{cm^3\,s^{-1}}$ 报告，碰撞截面 $\sigma$ 以 $10^{-16}\,\mathrm{cm^2}$ 报告。推导 $\mathrm{m^3\,s^{-1}}$ 与 $\mathrm{cm^3\,s^{-1}}$ 的换算关系，并计算当 $E = 2.5\,\mathrm{eV}$ 时自由电子的速率 $v(E)$ （ $\mathrm{m\,s^{-1}}$ ）与氩原子在 $T_{\mathrm{g}} = 400\,\mathrm{K}$ 下的平均热速率 $\bar{v} _ {\mathrm{Ar}} = \sqrt{8 k_{\mathrm{B}} T_{\mathrm{g}} / (\pi m_{\mathrm{Ar}})}$ ，定量评估“靶原子静止近似”的相对误差。
2. **EEPF 误用诊断**：设某实验团队将温度为 $T_{\mathrm{e}} = 2.0\,\mathrm{eV}$ 的麦克斯韦 EEPF $F_{0,\mathrm{M}}(E)$ 直接当作 EEDF 传入 `EnergyProbabilityDensity`。请解析计算其错误积分 $\int_0^\infty F_{0,\mathrm{M}}(E)\,\mathrm{d}E$ 的数值，并说明如果一个没有归一化守卫的程序对其做了自动重归一化，最终得到的“伪分布”的平均能量 $\langle E \rangle_{\mathrm{fake}}$ 是真实值 $\frac{3}{2} T_{\mathrm{e}}$ 的多少倍？
3. **代数精度边界证明**：证明在 $u = \sqrt{E}$ 代换下，若 $\sigma(E)$ 改用分段**二次**样条插值而 $P(E)$ 仍保持分段线性插值，则在每个合并子区间内被积函数 $2 u^2 \sigma(u^2) P(u^2)$ 的最高次数是多少？此时至少需要多少点的 Gauss–Legendre 求积才能保持解析精确？
4. **反例构造（概率尾 $\not\Rightarrow$ 速率误差界）**：设麦克斯韦电子温度 $T_{\mathrm{e}} = 1.0\,\mathrm{eV}$ ，某高阈值激发通道的阈能 $E_{\mathrm{th}} = 15.0\,\mathrm{eV}$ ，截面为阶跃函数 $\sigma(E) = \sigma_0$ （ $E \ge E_{\mathrm{th}}$ ）。若将数值积分截断在 $E_{\max} = 17.0\,\mathrm{eV}$ ，请利用 `scipy.special.gammaincc` 计算全局未覆盖尾概率 $p_{\mathrm{tail}} = Q(3/2, 17)$ 是否小于 $10^{-6}$ ，并进一步解析计算被截断掉的尾部速率占总速率的相对百分比 $\Delta k_{\mathrm{tail}} / k_{\mathrm{tot}}$ 。
5. **非麦克斯韦详细平衡**：假设电子服从德鲁伊维斯泰因分布 $P_2(E)$ （平均能量 $\langle E \rangle = 3.0\,\mathrm{eV}$ ）。试将 $P_2(E - \Delta E)$ 代入 Klein–Rosseland 逆速率积分，证明 $k_{ul}/k_{lu}$ 不再等于与截面形状无关的纯函数 $\frac{g_l}{g_u}\exp(\Delta E / T_{\mathrm{eff}})$ ，并定性分析随着 $\Delta E$ 增大，直接套用麦克斯韦详细平衡公式会高估还是低估真实超弹性退激发速率？
6. **编程实践（源码审查视角）**：阅读 `src/arspectwin/kinetics/ngfsrdw_stepwise.py` 第 199–225 行，解释为何 `average_ngfsrdw_maxwellian` 要在逐段调用 `scipy.integrate.quad` 前用 `scale = float(np.max(values))` 缩放截面。若某张真实截面表在某个极高能量处出现 $10^{-18}\,\mathrm{m^2}$ 的尖峰，而在近阈值处仅为 $10^{-23}\,\mathrm{m^2}$ ，仅按全局最大值缩放是否仍可能面临局部区间精度损失？你会如何改进或验证该风险？

---

## 3.8 参考文献

1. Lieberman, M. A., & Lichtenberg, A. J. (2005). *Principles of Plasma Discharges and Materials Processing* (2nd ed.). Wiley-Interscience.（第 3 章碰撞动力学、第 8 章反应速率与详细平衡、第 18 章非麦克斯韦 EEDF）
2. Hagelaar, G. J. M., & Pitchford, L. C. (2005). Solving the Boltzmann equation to obtain electron transport coefficients and rate coefficients for fluid models. *Plasma Sources Science and Technology*, 14(4), 722–733.（BOLSIG+ 方程、EEDF/EEPF 约定与 $E/N$ 速率系数）
3. Klein, O., & Rosseland, S. (1921). Über Zusammenstöße zwischen Atomen und freien Elektronen. *Zeitschrift für Physik*, 4(1), 46–51.（微观可逆性与超弹性碰撞关系原始文献）
4. Kunze, H.-J. (2009). *Introduction to Plasma Spectroscopy*. Springer.（第 5 章碰撞动力学与详细平衡）
5. Trefethen, L. N. (2008). Is Gauss quadrature better than Clenshaw–Curtis? *SIAM Review*, 50(1), 67–87.（高斯求积代数精度与奇性收敛分析）
6. Srivastava, R., Stauffer, A. D., & Sharma, L. (2006). Excitation of the $3p^5 4p$ levels of argon from the metastable $3p^5 4s$ levels by electron impact. *Physical Review A*, 74(1), 012715.（NGFSRDW 亚稳态逐级激发截面来源，见 `data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml`）
7. Gangwar, R. K., Sharma, L., Srivastava, R., & Stauffer, A. D. (2012). Electron-impact excitation of argon from the $1s_2$ and $1s_4$ resonance states to the $2p$ levels. *Journal of Applied Physics*, 111(5), 053307.（NGFSRDW 共振态逐级激发与 $4s$ 混合截面来源，见 `data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml`）
8. ArSpecTwin 仓库内实证文档：`docs/PHYSICS_MODELS.md`、`docs/notes/onset_policy_controls.zh.md`。

---

> [← 上一章：第 2 章 原子数据、SI 单位与谱坐标](./ch02_atomic_data_and_coordinates.md) · [返回总目录](./README.md) · [下一章：第 4 章 从玻尔兹曼近似到约化 CR 网络 →](./ch04_boltzmann_to_reduced_cr.md)
