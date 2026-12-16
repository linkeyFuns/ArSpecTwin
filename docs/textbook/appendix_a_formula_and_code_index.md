> [← 上一章：第 18 章 多智能体协作与排错复盘](./ch18_multi_agent_review_and_case_study.md) · [返回总目录](./README.md) · [附录 B：配套实验指引 →](./appendix_b_labs_guide.md)

# 附录 A｜全书核心物理公式、SI 单位与源码精确索引总表

本附录汇总《从等离子体物理到智能体协作》第 1–13 章涉及的全部核心物理定律、数值离散公式、基本物理常数来源、适用边界及 ArSpecTwin 代码库精确锚点。所有符号严格遵循国际单位制（SI）与 NIST SP 811 排印约定：物理量与运行索引使用斜体（如 $T_{\mathrm{e}}, n_{\mathrm{e}}, k_{ij}$ ），描述性下标、化学物种、数学运算符与单位使用正体（如 $\mathrm{Ar\ I}, \mathrm{e}, \mathrm{d}, \mathrm{W\,m^{-2}\,sr^{-1}}$ ）。

> **科学边界声明**：本附录列出的是 ArSpecTwin 代码库中**实际已实现并可核验**的物理与数值公式。其中标注为 `simulation_assumption_only` 的层次 1 / 层次 2 宽波段参数化模型仅用于受控模拟研究，不构成局域热平衡（LTE）、Saha 电离平衡或真实光谱仪绝对标定的证明；详见 [物理模型规范](../PHYSICS_MODELS.md) 与 [AGENTS.md](../../AGENTS.md) §3。

---

## A.1 基本物理常数与参考原子参数溯源表

ArSpecTwin 严禁在物理计算模块中硬编码低精度经验常数。所有基本物理常数均直接从 `scipy.constants`（CODATA 推荐值）导入，原子参考参数均显式注明标准出处与数值。

| 符号 | 物理含义 | 代码导入或定义 | 数值与 SI 单位 | 来源与锚定模块 |
|---|---|---|---|---|
| $c$ | 真空光速 | `scipy.constants.c` | $2.997\,924\,58 \times 10^{8}\ \mathrm{m\,s^{-1}}$ （精确） | `src/arspectwin/spectra/coordinates.py`, `src/arspectwin/spectra/photon_energy.py`, `src/arspectwin/spectra/broadening.py` |
| $h$ | 普朗克常数 | `scipy.constants.h` | $6.626\,070\,15 \times 10^{-34}\ \mathrm{J\,s}$ （精确） | `src/arspectwin/spectra/lines.py`, `src/arspectwin/spectra/continuum.py`, `src/arspectwin/kinetics/three_body_balance.py` |
| $\hbar$ | 约化普朗克常数 | `scipy.constants.hbar` | $1.054\,571\,817 \times 10^{-34}\ \mathrm{J\,s}$ | `src/arspectwin/spectra/broadening.py` |
| $e$ | 元电荷 | `scipy.constants.elementary_charge` / `e` | $1.602\,176\,634 \times 10^{-19}\ \mathrm{C}$ （精确） | `src/arspectwin/spectra/photon_energy.py`, `src/arspectwin/kinetics/electron_average.py`, `src/arspectwin/spectra/continuum.py` |
| $k_{\mathrm{B}}$ | 玻尔兹曼常数 | `scipy.constants.Boltzmann` / `k` | $1.380\,649 \times 10^{-23}\ \mathrm{J\,K^{-1}}$ （精确） | `src/arspectwin/spectra/broadening.py`, `src/arspectwin/spectra/continuum.py`, `src/arspectwin/simulate/broadband_forward.py` |
| $m_{\mathrm{e}}$ | 电子静止质量 | `scipy.constants.m_e` / `electron_mass` | $9.109\,383\,7015 \times 10^{-31}\ \mathrm{kg}$ | `src/arspectwin/kinetics/electron_average.py`, `src/arspectwin/spectra/continuum.py` |
| $\varepsilon_0$ | 真空介电常数 | `scipy.constants.epsilon_0` | $8.854\,187\,8128 \times 10^{-12}\ \mathrm{F\,m^{-1}}$ | `src/arspectwin/spectra/broadening.py`, `src/arspectwin/spectra/continuum.py` |
| $u$ | 统一原子质量单位 | `scipy.constants.atomic_mass` | $1.660\,539\,066\,60 \times 10^{-27}\ \mathrm{kg}$ | `src/arspectwin/spectra/broadening.py`, `src/arspectwin/simulate/broadband_forward.py` |
| $a_0$ | 玻尔半径 | `scipy.constants.physical_constants["Bohr radius"][0]` | $5.291\,772\,109\,03 \times 10^{-11}\ \mathrm{m}$ | `src/arspectwin/spectra/broadening.py` |
| $m_{\mathrm{Ar}}$ | 自然氩原子质量 | `39.948 * atomic_mass` | $6.633\,52 \times 10^{-26}\ \mathrm{kg}$ | IUPAC 标准原子量；`src/arspectwin/spectra/broadening.py`, `src/arspectwin/simulate/broadband_forward.py` |
| $E_{\mathrm{H}}$ | 氢原子第一电离能 | `HYDROGEN_IONIZATION_EV` | $13.598\,434\,49\ \mathrm{eV}$ | NIST ASD；`src/arspectwin/spectra/broadening.py` |
| $E_{\mathrm{ion}}(\mathrm{Ar\ I})$ | 中性氩第一电离能 | `AR_I_IONIZATION_EV` | $15.759\,611\,9\ \mathrm{eV}$ | NIST ASD v5.12；`src/arspectwin/spectra/broadening.py` |
| $E_{\mathrm{ion}}(\mathrm{Ar\ II})$ | 一价氩离子电离能 | `AR_II_IONIZATION_EV` | $27.629\,67\ \mathrm{eV}$ | NIST ASD v5.12；`src/arspectwin/spectra/broadening.py` |
| $\alpha_{\mathrm{Ar}}$ | 中性氩静态偶极极化率 | `AR_STATIC_POLARIZABILITY_M3` | $1.6411 \times 10^{-30}\ \mathrm{m^3}$ | NIST CCCBDB / Schwerdtfeger & Nagle (2019)；`src/arspectwin/spectra/broadening.py` |

---

## A.2 全书核心公式总索引（按章节模块分组）

### A.2.1 第 1–2 章：光子能量、空气色散与光谱坐标变换

| 编号 | 物理量 / 定律 | 数学公式 | SI 单位 | 常数来源 | 适用条件与边界 | 源码精确路径 |
|---|---|---|---|---|---|---|
| F2.1 | 光子能量（能级差约定） | $\Delta E_{ul} = (E_u - E_l)\,e$ | $\mathrm{J}$ （输入 $E_u, E_l$ 为 $\mathrm{eV}$ ） | `elementary_charge` | 新路径推荐约定；避免空气波长折算引入 $\sim 2.7\times 10^{-4}$ 偏差 | `src/arspectwin/spectra/photon_energy.py::transition_photon_energy_J` |
| F2.2 | 光子能量（表列波长历史约定） | $\Delta E_{ul}^{\mathrm{tab}} = \dfrac{hc}{\lambda_{\mathrm{tab}}}$ | $\mathrm{J}$ | `h`, `c` | 仅用于冻结历史产物回归；当 $\lambda_{\mathrm{tab}}$ 为空气波长时与 F2.1 存在折射率偏差 | `src/arspectwin/spectra/photon_energy.py::transition_photon_energy_J` |
| F2.3 | Peck–Reeder 标准干空气折射率 | $(n - 1)\times 10^8 = 8060.51 + \dfrac{2480990}{132.274 - \tilde{\sigma} _ \mu^2} + \dfrac{17455.7}{39.32957 - \tilde{\sigma} _ \mu^2}$ ， $\tilde{\sigma} _ \mu = \dfrac{10^{-6}}{\lambda_{\mathrm{vac}}}$ | 无量纲（ $\lambda_{\mathrm{vac}}$ 用 $\mathrm{m}$ ） | 经验拟合系数（Peck & Reeder 1972） | 严格限定 $185\text{–}1700\ \mathrm{nm}$ 、标准干空气（ $15\,^\circ\mathrm{C}, 101325\ \mathrm{Pa}$ ），越界直接抛错、禁止外推 | `src/arspectwin/spectra/photon_energy.py::standard_air_refractive_index` |
| F2.4 | 空气折射率波长导数 | $\dfrac{\mathrm{d}n}{\mathrm{d}\lambda_{\mathrm{vac}}} = -\dfrac{2\times 10^{-8}\tilde{\sigma} _ \mu^2}{\lambda_{\mathrm{vac}}}\!\left[\dfrac{2480990}{(132.274-\tilde{\sigma} _ \mu^2)^2} + \dfrac{17455.7}{(39.32957-\tilde{\sigma} _ \mu^2)^2}\right]$ | $\mathrm{m^{-1}}$ | Peck & Reeder (1972) | 与 F2.3 同定义域；用于精确计算空气–真空介质谱密度 Jacobian | `src/arspectwin/spectra/photon_energy.py::standard_air_refractive_index_derivative` |
| F2.5 | 真空–空气波长互换 | $\lambda_{\mathrm{air}} = \dfrac{\lambda_{\mathrm{vac}}}{n(\lambda_{\mathrm{vac}})}$ ；反向不动点迭代 $\lambda_{\mathrm{vac}}^{(k+1)} = n(\lambda_{\mathrm{vac}}^{(k)})\lambda_{\mathrm{air}}$ | $\mathrm{m}$ | Peck & Reeder (1972) | 相对容差 $10^{-15}$ 、最大 50 步，不收敛抛错 | `src/arspectwin/spectra/photon_energy.py::vacuum_to_air_wavelength`, `src/arspectwin/spectra/photon_energy.py::air_to_vacuum_wavelength` |
| F2.6 | 介质转换谱密度 Jacobian | $\left\lVert\dfrac{\mathrm{d}\lambda_{\mathrm{air}}}{\mathrm{d}\lambda_{\mathrm{vac}}}\right\rVert = \left\lvert\dfrac{1}{n} - \dfrac{\lambda_{\mathrm{vac}}}{n^2}\dfrac{\mathrm{d}n}{\mathrm{d}\lambda_{\mathrm{vac}}}\right\rvert$ | 无量纲 | Peck & Reeder (1972) | 保证 $\int I_{\lambda,\mathrm{air}}\,\mathrm{d}\lambda_{\mathrm{air}} = \int I_{\lambda,\mathrm{vac}}\,\mathrm{d}\lambda_{\mathrm{vac}}$ ；严禁省略色散导数项 | `src/arspectwin/spectra/coordinates.py::wavelength_medium_jacobian` |
| F2.7 | 真空光谱坐标密度变换 | $I_\nu = I_\lambda \dfrac{\lambda^2}{c}$ ， $I_\omega = \dfrac{I_\nu}{2\pi}$ ， $I_{\tilde{\sigma}} = I_\lambda \lambda^2$ | $I_\lambda$: $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ； $I_\nu$: $\mathrm{W\,m^{-2}\,sr^{-1}\,Hz^{-1}}$ | `c` | 仅适用于**真空**坐标；报告每 $\mathrm{cm}^{-1}$ 需再乘 $100$ ；像素分箱积分不得重复乘 Jacobian | `src/arspectwin/spectra/coordinates.py::convert_spectral_density` |
| F2.8 | 能量与光子辐亮度互换 | $\Phi_\lambda(\lambda) = \dfrac{\lambda}{hc}\,I_\lambda(\lambda)$ ， $I_\lambda(\lambda) = \dfrac{hc}{\lambda}\,\Phi_\lambda(\lambda)$ | $\Phi_\lambda$: $\mathrm{s^{-1}\,m^{-2}\,sr^{-1}\,m^{-1}}$ | `h`, `c` | 真空波长坐标下的逐点换算；连续谱与线谱通用 | `src/arspectwin/spectra/coordinates.py::energy_radiance_to_photon_radiance`, `src/arspectwin/spectra/coordinates.py::photon_radiance_to_energy_radiance` |

---

### A.2.2 第 3 章：EEDF 与电子碰撞速率系数积分

| 编号 | 物理量 / 定律 | 数学公式 | SI 单位 | 常数来源 | 适用条件与边界 | 源码精确路径 |
|---|---|---|---|---|---|---|
| F3.1 | 麦克斯韦电子能量分布函数（EEDF） | $f_{\mathrm{e}}^{\mathrm{Max}}(E; T_{\mathrm{e}}) = \dfrac{2}{\sqrt{\pi}\,T_{\mathrm{e}}^{3/2}}\sqrt{E}\,\exp\!\left(-\dfrac{E}{T_{\mathrm{e}}}\right)$ | $\mathrm{eV^{-1}}$ （ $E, T_{\mathrm{e}}$ 均以 $\mathrm{eV}$ 计） | 无额外常数 | 满足 $\int_0^\infty f_{\mathrm{e}}(E)\,\mathrm{d}E = 1$ ；代码仅作参考输入，非玻尔兹曼求解器 | `src/arspectwin/kinetics/electron_average.py::maxwellian_reference` |
| F3.2 | 能量网格截断尾概率 | $P_{\mathrm{omit}} = \int_{E_{\max}}^\infty f_{\mathrm{e}}^{\mathrm{Max}}(E)\,\mathrm{d}E = Q\!\left(\dfrac{3}{2}, \dfrac{E_{\max}}{T_{\mathrm{e}}}\right)$ | 无量纲 | `scipy.special.gammaincc` | 要求网格积分 $+ P_{\mathrm{omit}} = 1 \pm 10^{-6}$ ，**不做自动重归一化**；尾概率小不等于速率误差小 | `src/arspectwin/kinetics/electron_average.py::EnergyProbabilityDensity` |
| F3.3 | 非相对论电子速率 | $v(E) = \sqrt{\dfrac{2 e E}{m_{\mathrm{e}}}}$ | $\mathrm{m\,s^{-1}}$ | `elementary_charge`, `m_e` | 非相对论低温等离子体（ $E \ll m_{\mathrm{e}}c^2 \approx 511\ \mathrm{keV}$ ） | `src/arspectwin/kinetics/electron_average.py` |
| F3.4 | 电子碰撞速率系数与 $u=\sqrt{E}$ 求积 | $k = \int_{E_{\mathrm{th}}}^{E_{\max}} \sigma(E) v(E) f_{\mathrm{e}}(E)\,\mathrm{d}E = 2\sqrt{\dfrac{2e}{m_{\mathrm{e}}}}\int_{\sqrt{E_{\mathrm{th}}}}^{\sqrt{E_{\max}}} \sigma(u^2) f_{\mathrm{e}}(u^2)\,u^2\,\mathrm{d}u$ | $\mathrm{m^3\,s^{-1}}$ | `elementary_charge`, `m_e` | $\sigma(E)$ 与 $f_{\mathrm{e}}(E)$ 分段线性时被积函数关于 $u$ 为 6 次多项式，4 点 Gauss–Legendre（代数精度 7 阶）在每个子区间上**数值精确** | `src/arspectwin/kinetics/electron_average.py::average_excitation_rate` |
| F3.5 | 麦克斯韦电离速率平均 | $k_{\mathrm{iz}}(T_{\mathrm{e}}) = \int_{E_{\mathrm{iz}}}^{E_{\max}} \sigma_{\mathrm{iz}}(E) v(E) f_{\mathrm{e}}^{\mathrm{Max}}(E; T_{\mathrm{e}})\,\mathrm{d}E$ | $\mathrm{m^3\,s^{-1}}$ | `elementary_charge`, `m_e` | 与截面表共同定义域内积分，不做高能外推 | `src/arspectwin/kinetics/ionization_average.py::average_ionization_maxwellian` |
| F3.6 | 电子碰撞退激发详细平衡 | $k_{ul}(T_{\mathrm{e}}) = \dfrac{g_l}{g_u}\exp\!\left(\dfrac{\Delta E_{ul}}{T_{\mathrm{e}}}\right) k_{lu}(T_{\mathrm{e}})$ | $\mathrm{m^3\,s^{-1}}$ | `elementary_charge`（能量统一为 $\mathrm{eV}$ 时比值无量纲） | 严格仅对麦克斯韦 EEDF 成立；非麦克斯韦 EEDF 下须独立计算逆过程截面平均 | `src/arspectwin/kinetics/stepwise_4s4p.py::add_stepwise_pairs`, `src/arspectwin/kinetics/maxwellian_network.py` |
| F3.7 | 三体复合速率（详细平衡） | $k_{\mathrm{3b}}(T_{\mathrm{e}}) = \dfrac{g_a}{2 g_{\mathrm{i}}}\left(\dfrac{h^2}{2\pi m_{\mathrm{e}} e T_{\mathrm{e}}}\right)^{3/2}\exp\!\left(\dfrac{E_{\mathrm{ion}}-E_a}{T_{\mathrm{e}}}\right) k_{\mathrm{iz}}(T_{\mathrm{e}})$ | $\mathrm{m^6\,s^{-1}}$ | `h`, `m_e`, `elementary_charge` | 麦克斯韦 EEDF 下的微观可逆性关系； $g_{\mathrm{i}}$ 为离子统计权重 | `src/arspectwin/kinetics/three_body_balance.py::three_body_from_ionization` |
| F3.8 | 冷离子 Bohm 鞘层声速 | $v_{\mathrm{B}} = \sqrt{\dfrac{e T_{\mathrm{e}}}{m_{\mathrm{i}}}}$ | $\mathrm{m\,s^{-1}}$ | `elementary_charge`, `atomic_mass` | 无碰撞薄鞘层、冷离子近似（ $T_{\mathrm{i}} \ll T_{\mathrm{e}}$ ），用于壁面损失通量参考标度 | `src/arspectwin/kinetics/bohm_reference.py::cold_ion_bohm_speed` |

---

### A.2.3 第 4–5 章：玻尔兹曼布居、约化 CR 网络与速率矩阵求解

| 编号 | 物理量 / 定律 | 数学公式 | SI 单位 | 常数来源 | 适用条件与边界 | 源码精确路径 |
|---|---|---|---|---|---|---|
| F4.1 | 视线柱密度与 M1 玻尔兹曼布居 | $N_u = \int_0^L n_u(s)\,\mathrm{d}s = N_{\mathrm{upper,tot}}\dfrac{g_u \exp(-E_u / T_{\mathrm{exc}})}{\sum_{j \in \mathcal{U}} g_j \exp(-E_j / T_{\mathrm{exc}})}$ | $N_u$: $\mathrm{m^{-2}}$ ； $T_{\mathrm{exc}}$: $\mathrm{eV}$ | `Boltzmann`, `elementary_charge`（按 K/eV 转换） | 仅对选定上能级子集 $\mathcal{U}$ 归一化；不代表 LTE 或 Saha 平衡 | `src/arspectwin/spectra/lines.py::boltzmann_population`, `src/arspectwin/spectra/atomic.py::atomic_m1_line_radiance` |
| F4.2 | 层次 1 截断配分函数映射（Ar I / Ar II） | $Z_{\mathrm{trunc}}(T_{\mathrm{exc}}) = Z_{\mathrm{ground}} + \sum_{k} g_k \exp\!\left(-\dfrac{E_k}{T_{\mathrm{exc}}}\right)$ ， $N_{\mathrm{upper,tot}} = n_{\mathrm{sp}} L \dfrac{\sum_{u} g_u e^{-E_u/T_{\mathrm{exc}}}}{Z_{\mathrm{trunc}}(T_{\mathrm{exc}})}$ | $Z_{\mathrm{trunc}}$: 无量纲； $N_{\mathrm{upper,tot}}$: $\mathrm{m^{-2}}$ | 无额外常数（能量以 $\mathrm{eV}$ 计） | Ar I 基态 $g_0=1, E_0=0$ ；Ar II 基态双重态 $g=4\,(0\ \mathrm{eV})$ 与 $g=2\,(0.177493\ \mathrm{eV})$ ；标注 `simulation_assumption_only` | `src/arspectwin/simulate/broadband_forward.py::truncated_boltzmann_upper_column_density` |
| F4.3 | 约化碰撞–辐射（CR）主方程 | $\dfrac{\mathrm{d}\mathbf{n}}{\mathrm{d}t} = \mathbf{M}\mathbf{n}$ ，其中 $M_{ij} = r_{j\to i}\,(i \neq j)$ ， $M_{jj} = -\sum_{i \neq j} r_{j\to i}$ | $\mathbf{n}$: $\mathrm{m^{-3}}$ ； $M_{ij}$: $\mathrm{s^{-1}}$ | — | 闭合网络满足列守恒 $\sum_i M_{ij} = 0$ ，故 $\det(\mathbf{M})=0$ （秩亏）；电子碰撞一阶频率 $r = n_{\mathrm{e}} k$ | `src/arspectwin/kinetics/system.py::assemble_rate_matrix` |
| F4.4 | 辐射退激发与外给逃逸因子 | $r_{u\to l}^{\mathrm{rad}} = \beta_{ul} A_{ul}$ | $\mathrm{s^{-1}}$ | — | $0 < \beta_{ul} \le 1$ 为过程级外给逃逸因子（4s 共振态辐射俘获）；**不得冒充**平板辐射传输的光学厚度 $\tau(\lambda)$ | `src/arspectwin/kinetics/radiative.py::radiative_processes`, `src/arspectwin/kinetics/reduced.py::simulate_reduced_cr` |
| F5.1 | 奇异稳态速率矩阵的列主元 QR 约束求解 | 解 $\mathbf{M}\mathbf{n}=\mathbf{0}$ 且 $\mathbf{c}^\top \mathbf{n} = N_{\mathrm{tot}}$ ：先对 $\mathbf{M}^\top$ 做列主元 QR 选出最线性相关的行 $r^\ast$ ，用守恒方程替换该行，再对每行按 $\lVert\mathbf{a} _ i\rVert_\infty$ 平衡缩放后求解线性系统 | $\mathbf{n}$: $\mathrm{m^{-3}}$ | — | 克服 $10^{10}$ 以上量级跨度导致的病态性；强制校验残差 $\lVert\mathbf{M}\mathbf{n}\rVert_\infty$ 与非负性 | `src/arspectwin/kinetics/system.py::solve_population`, `src/arspectwin/kinetics/system.py::steady_state_residual` |
| F5.2 | 稳态机制供体通量账本 | 态 $i$ 的总产生通量 $P_i = \sum_{p: j\to i} r_p n_j$ ，过程贡献占比 $w_p = \dfrac{r_p n_j}{P_i}$ ，净平衡残差 $\delta_i = P_i - L_i$ | $P_i, L_i$: $\mathrm{m^{-3}\,s^{-1}}$ ； $w_p$: 无量纲 | — | 精确分解基态激发、4s 逐级激发、4s 混合与辐射级联对各 4p 态的因果供体占比 | `src/arspectwin/kinetics/population_flux_budget.py::population_flux_budget` |
| F5.3 | 4s 混合因果扰动算子 | $r_{a\leftrightarrow b}^{(\alpha)} = \alpha\,r_{a\leftrightarrow b}^{(0)}$ （同时按同倍率缩放正逆过程，保持详细平衡比值不变） | $\mathrm{s^{-1}}$ （ $\alpha \ge 0$ 无量纲） | — | 用于隔离评估 4s 态间碰撞混合对 4p 发射谱线的灵敏度 | `src/arspectwin/kinetics/mixing_perturbation.py::scale_4s_mixing_pairs` |

---

### A.2.4 第 6 章：自发辐射、光学薄光谱与五大物理线型展宽

| 编号 | 物理量 / 定律 | 数学公式 | SI 单位 | 常数来源 | 适用条件与边界 | 源码精确路径 |
|---|---|---|---|---|---|---|
| F6.1 | 光学薄积分线辐亮度与分支比 | $I_{ul} = \dfrac{N_u A_{ul} \Delta E_{ul}}{4\pi}$ ， $\Phi_{ul} = \dfrac{N_u A_{ul}}{4\pi}$ ；同上能级分支比 $\dfrac{I_1}{I_2} = \dfrac{A_1 \Delta E_1}{A_2 \Delta E_2}$ | $I_{ul}$: $\mathrm{W\,m^{-2}\,sr^{-1}}$ ； $\Phi_{ul}$: $\mathrm{s^{-1}\,m^{-2}\,sr^{-1}}$ | `h`, `c`, `elementary_charge` | 各向同性、自发辐射主导、光学薄（ $\tau \ll 1$ ） | `src/arspectwin/spectra/lines.py::line_radiance`, `src/arspectwin/spectra/atomic.py::atomic_m1_spectrum`, `src/arspectwin/spectra/cr.py::atomic_cr_spectrum` |
| F6.2 | Voigt 线型函数（Faddeeva 实现） | $\phi_\lambda(\lambda) = \dfrac{\mathrm{Re}[w(z)]}{\sigma\sqrt{2\pi}}$ ， $z = \dfrac{(\lambda-\lambda_0) + \mathrm{i}\gamma}{\sigma\sqrt{2}}$ ； $\mathrm{FWHM} _ {\mathrm{G}} = 2\sqrt{2\ln 2}\,\sigma$ ， $\mathrm{FWHM} _ {\mathrm{L}} = 2\gamma$ | $\phi_\lambda$: $\mathrm{m^{-1}}$ ； $\sigma, \gamma$: $\mathrm{m}$ | `scipy.special.wofz` | 满足 $\int_{-\infty}^\infty \phi_\lambda(\lambda)\,\mathrm{d}\lambda = 1$ ；纯 Gaussian（ $\gamma=0$ ）与纯 Lorentzian（ $\sigma=0$ ）分支独立解析求值 | `src/arspectwin/spectra/lines.py::voigt_profile`, `src/arspectwin/spectra/lines.py::intrinsic_spectrum` |
| F6.3 | 热多普勒展宽 | $\sigma_{\mathrm{D}}(\lambda_0, T_{\mathrm{g}}) = \lambda_0 \sqrt{\dfrac{k_{\mathrm{B}} T_{\mathrm{g}}}{m_{\mathrm{Ar}} c^2}}$ | $\mathrm{m}$ | `k`, `c`, `atomic_mass` | 麦克斯韦速度分布的中性 Ar I / Ar II；默认 $m_{\mathrm{Ar}} = 39.948\ \mathrm{u}$ | `src/arspectwin/spectra/broadening.py::thermal_doppler_sigma_m`, `src/arspectwin/simulate/broadband_forward.py::doppler_gaussian_sigma_m` |
| F6.4 | 自然（辐射）展宽下界 | $\gamma_{\mathrm{nat}} = \dfrac{\lambda_0^2 A_{ul}}{4\pi c}$ | $\mathrm{m}$ （Lorentz HWHM） | `c` | 单跃迁自发辐射寿命展宽下界（忽略其余分支辐射率之和）；极窄（ $\sim 10^{-14}\ \mathrm{m}$ ） | `src/arspectwin/spectra/broadening.py::natural_lorentz_hwhm_m` |
| F6.5 | 氢类有效主量子数与平均方半径 | $n^\ast _ k = Z_c\sqrt{\dfrac{E_{\mathrm{H}}}{\max(E_{\mathrm{ion}}-E_k,\,0.05)}}$ ， $\overline{R_k^2} = \dfrac{a_0^2}{2 Z_c^2}(n^\ast _ k)^2\max\!\left(5(n^\ast _ k)^2 + 1 - 3 l_k(l_k+1),\,1\right)$ | $n^\ast _ k$: 无量纲； $\overline{R_k^2}$: $\mathrm{m^2}$ | `physical_constants["Bohr radius"]` | 束缚能下限截断 $0.05\ \mathrm{eV}$ 与括号下界 $1$ 防止发散或非正； $Z_c = 1$ （Ar I）或 $2$ （Ar II） | `src/arspectwin/spectra/broadening.py::effective_principal_quantum_number`, `src/arspectwin/spectra/broadening.py::mean_square_radius_m2` |
| F6.6 | Lindholm–Foley 范德瓦尔斯压致展宽 | $\Delta C_6 = \dfrac{e^2}{4\pi\varepsilon_0}\alpha_{\mathrm{Ar}}\left\lvert\overline{R_u^2}-\overline{R_l^2}\right\rvert$ ， $\bar{v} = \sqrt{\dfrac{8 k_{\mathrm{B}} T_{\mathrm{g}}}{\pi \mu}}$ ， $\gamma_{\mathrm{vdW}} = \dfrac{\lambda_0^2}{4\pi c}\cdot 8.18\left(\dfrac{\Delta C_6}{\hbar}\right)^{2/5}\bar{v}^{3/5} n_{\mathrm{Ar}}$ | $\gamma_{\mathrm{vdW}}$: $\mathrm{m}$ （HWHM）； $\Delta C_6$: $\mathrm{J\,m^6}$ | `e`, `epsilon_0`, `hbar`, `k`, `c`, `atomic_mass` | 中性 Ar 为主扰动体的二体冲击近似， $\mu = m_{\mathrm{Ar}}/2$ ；Kunze (2009) Eq. 9.57 / Konjević (1999) | `src/arspectwin/spectra/broadening.py::van_der_waals_lorentz_hwhm_m` |
| F6.7 | 半经验电子碰撞斯塔克展宽与总洛伦兹宽 | $\gamma_{\mathrm{Stark}} = w_0\,\mathrm{clip}\!\left(\left(\dfrac{n^\ast _ u}{n^\ast _ {\mathrm{ref}}}\right)^4, 0.1, 100\right)\dfrac{n_{\mathrm{e}}}{10^{22}}\left(\dfrac{T_{\mathrm{e}}}{1\ \mathrm{eV}}\right)^{\alpha_S}$ ； $\gamma_{\mathrm{tot}} = \gamma_{\mathrm{nat}}+\gamma_{\mathrm{vdW}}+\gamma_{\mathrm{Stark}}+\gamma_{\mathrm{manual}}$ | $\mathrm{m}$ （HWHM） | 参考值 $w_0$: Ar I $50\ \mathrm{pm}$ / Ar II $15\ \mathrm{pm}$ ； $\alpha_S = \pm 0.25$ | 显式标注 `semi_empirical_scaling`，用于 DCMS/HiPIMS 量级估计，**不可替代**逐线实验斯塔克表 | `src/arspectwin/spectra/broadening.py::stark_lorentz_hwhm_m`, `src/arspectwin/spectra/broadening.py::compute_physical_broadening` |

---

### A.2.5 第 7 章：自吸收、均匀平板辐射传输与电子–离子连续谱

| 编号 | 物理量 / 定律 | 数学公式 | SI 单位 | 常数来源 | 适用条件与边界 | 源码精确路径 |
|---|---|---|---|---|---|---|
| F7.1 | 逐线波长吸收系数（含受激发射修正） | $\kappa_{ul}(\lambda) = \dfrac{\lambda_0^4}{8\pi c}\dfrac{g_u}{g_l} A_{ul} n_l\!\left(1 - \dfrac{g_l n_u}{g_u n_l}\right)\phi_\lambda(\lambda)$ | $\mathrm{m^{-1}}$ | `c` | 发射与吸收共用同一归一化线型（完全频率重分布）；粒子反转导致 $\kappa_{ul} < 0$ 时截断为 $0$ 并计入诊断计数 | `src/arspectwin/spectra/self_absorption.py::compute_uniform_slab_self_absorption` |
| F7.2 | 均匀平板光学厚度与 4s 亚稳态覆盖 | $\tau(\lambda) = L \sum_{ul} \max(\kappa_{ul}(\lambda), 0)$ ；4s 覆盖时 $n_l = n_{4s,\mathrm{tot}}\dfrac{g_l}{\sum_{k\in 4s} g_k}$ | $\tau$: 无量纲； $n_l$: $\mathrm{m^{-3}}$ | — | 仅适用于沿视线均匀平板；`explicit_4s_metastable_override` 专用于磁控溅射非玻尔兹曼 4s 亚稳态富集模拟 | `src/arspectwin/spectra/self_absorption.py::apply_ar_i_4s_density_override`, `src/arspectwin/spectra/self_absorption.py::compute_uniform_slab_self_absorption` |
| F7.3 | 均匀平板辐射传输解析解（无相消形式） | $\dfrac{\mathrm{d}I_\lambda}{\mathrm{d}s} = j_\lambda - \kappa_\lambda I_\lambda \implies I_{\mathrm{out}}(\lambda) = I_{\mathrm{in}}(\lambda)e^{-\tau} + I_{\mathrm{thin}}(\lambda)\dfrac{-\mathrm{expm1}(-\tau)}{\tau}$ | $I_\lambda$: $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ | — | $\tau = 0$ 时括号极限精确取 $1$ ；`tau < 0` 抛错；`optical_depth=None` 严格阻断，禁止以逃逸因子或静默零值替代 | `src/arspectwin/spectra/transfer.py::propagate_uniform_slab`, `src/arspectwin/spectra/transfer.py::propagate_uniform_slab_on_grid`, `src/arspectwin/spectra/tau.py::validate_optical_depth_binding` |
| F7.4 | 电子–离子自由–自由与自由–束缚连续谱 | $I_\lambda^{\mathrm{cont}}(\lambda) = L\cdot\dfrac{8 e^6}{3 m_{\mathrm{e}} c^2 (4\pi\varepsilon_0)^3}\sqrt{\dfrac{2\pi}{3 k_{\mathrm{B}} m_{\mathrm{e}} T_{\mathrm{e,K}}}}\dfrac{Z_{\mathrm{eff}}^2 n_{\mathrm{e}} n_{\mathrm{i}}}{\lambda^2}\!\left[\bar{g} _ {\mathrm{ff}}e^{-x} + \xi_{\mathrm{fb}}(1-e^{-x})\right]$ ， $x = \dfrac{hc}{\lambda k_{\mathrm{B}} T_{\mathrm{e,K}}}$ | $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ | `e`, `m_e`, `c`, `epsilon_0`, `k`, `h` | 麦克斯韦电子、光学薄前置； $1 - e^{-x}$ 用 `-np.expm1(-np.clip(x, 0, 700))` 防下溢与相消；常量有效 $\bar{g} _ {\mathrm{ff}}, \xi_{\mathrm{fb}}$ 不含精细光致电离边阶跃 | `src/arspectwin/spectra/continuum.py::electron_ion_continuum_spectrum` |

---

### A.2.6 第 8 章：宽波段多尺度科学计算与像素积分

| 编号 | 物理量 / 定律 | 数学公式 | SI 单位 | 常数来源 | 适用条件与边界 | 源码精确路径 |
|---|---|---|---|---|---|---|
| F8.1 | 宽波段自适应非均匀源网格 | 合并全局连续谱粗网格与各谱线局部加密网格： $\lambda_{0,k} \pm s_j \cdot w_k$ （内芯密排、翼部对数拉伸），最终去重排序保证严格递增 | $\mathrm{m}$ | — | 解决 $200\text{–}1100\ \mathrm{nm}$ 宽波段与 $\sim 10^{-3}\ \mathrm{nm}$ 热多普勒线芯的 $10^6$ 倍尺度冲突 | `src/arspectwin/simulate/broadband_forward.py::build_broadband_source_grid` |
| F8.2 | 像素分箱谱密度积分 | $E_p = \int_{\lambda_p^-}^{\lambda_p^+} I_\lambda(\lambda)\,\mathrm{d}\lambda$ （在像素边界处线性插值，区间内使用 `np.searchsorted` 定位并执行分段梯形积分） | $\mathrm{W\,m^{-2}\,sr^{-1}}$ | — | 严格要求像素区间互不重叠且被源网格覆盖；与坐标单位转换的 Jacobian 解耦，禁止重复缩放 | `src/arspectwin/spectra/lines.py::integrate_pixels` |
| F8.3 | 宽波段网格守恒与双契约往返审计 | 宽波段线和对比： $\delta_{\mathrm{grid}} = \dfrac{\left\lvert\int I_\lambda\,\mathrm{d}\lambda - \sum_{ul} I_{ul}\right\rvert}{\sum_{ul} I_{ul}}$ ；`spectrum_v2` 另核验解析往返误差 `roundtrip_max_relative_error` 与坐标积分差，`forward_spectrum` 核验 `transfer_retained_fraction` 与计数平衡误差 | 无量纲 | — | 显式区分网格截断翼损失、传输衰减与坐标变换离散误差，避免误判物理不守恒 | `src/arspectwin/simulate/broadband_forward.py`, `src/arspectwin/spectra/contract_v2.py::spectrum_v2`, `src/arspectwin/spectra/forward.py::forward_spectrum` |

---

### A.2.7 第 9–10 章：阵列光谱仪数字孪生、噪声与时间分辨扫描采集

| 编号 | 物理量 / 定律 | 数学公式 | SI 单位 | 常数来源 | 适用条件与边界 | 源码精确路径 |
|---|---|---|---|---|---|---|
| F9.1 | 波长依赖伪 Voigt 仪器线型函数（ILSF） | $K(\Delta\lambda;\lambda) = (1-\eta) G(\Delta\lambda;\sigma) + \eta L(\Delta\lambda;\gamma)$ ， $\sigma = \dfrac{\mathrm{FWHM}}{2\sqrt{2\ln 2}}$ ， $\gamma = \dfrac{\mathrm{FWHM}}{2}$ ； $I_{\mathrm{inst}}(\lambda_i) = \sum_j w_j I_{\mathrm{rel}}(\lambda_j) K(\lambda_i-\lambda_j;\lambda_j)$ | $K$: $\mathrm{m^{-1}}$ ； $\eta \in [0,1]$ 无量纲 | — | 窗口边缘超出网格的能量**有意丢失、严禁静默重归一化**；可选 `max_truncated_mass_fraction` 解析扩宽截断支集 | `src/arspectwin/instrument/general.py::variable_pseudo_voigt_ilsf`, `src/arspectwin/instrument/ilsf_accuracy.py::pseudo_voigt_ilsf_truncated_mass_fraction` |
| F9.2 | 阵列探测器期望计数前向链 | $\mu_p = \alpha_{\mathrm{conv}}\,t_{\mathrm{exp}}\int_{\lambda_p^-}^{\lambda_p^+} \mathcal{K}[R_{\mathrm{rel}} I_\lambda]\,\mathrm{d}\lambda + D_p\,t_{\mathrm{exp}}$ | $\mu_p$: 计数（ $\mathrm{counts}$ ）； $t_{\mathrm{exp}}$: $\mathrm{s}$ | — | $R_{\mathrm{rel}}$ 为相对光谱响应， $D_p$ 为暗计数率（ $\mathrm{s}^{-1}$ ）；通用模板参数须经真实标定替换后方可用于实验 | `src/arspectwin/instrument/general.py::simulate_general_spectrometer`, `src/arspectwin/instrument/detector.py::expected_counts` |
| F9.3 | 光电探测噪声、满阱饱和、非线性与 ADC 量化 | $N_{\mathrm{pe},p}\sim\mathrm{Poisson}(\mu_p)$ ， $S_p=\min(\max(N_{\mathrm{pe},p}+\varepsilon_{\mathrm{read},p},0),C_{\mathrm{sat}})$ ， $\check{S} _ p = S_p + \alpha_{\mathrm{nl}}S_p(1-S_p/C_{\mathrm{sat}})$ ， $y_p = \mathrm{rint}(\mathrm{clip}(\check{S} _ p/C_{\mathrm{sat}},0,1)\cdot Q_{\max})\cdot C_{\mathrm{sat}}/Q_{\max}$ | 等效计数（ $\mathrm{counts}$ ） | — | $Q_{\max}=2^{b}-1$ ；源谱、期望线性计数、含噪量化计数与饱和/坏像元/宇宙射线掩膜分别保留 | `src/arspectwin/instrument/detector.py::sample_detector`, `src/arspectwin/instrument/detector.py::apply_saturation`, `src/arspectwin/instrument/general.py::simulate_general_spectrometer` |
| F10.1 | 多项式波长定标与不确定度传播 | $\lambda(x) = \sum_{m=0}^{M} c_m (x - x_0)^m$ ， $\sigma_\lambda(x) = \sqrt{\mathbf{j}(x)^\top \mathbf{\Sigma} _ c \mathbf{j}(x)}$ | $\lambda$: $\mathrm{m}$ ； $x$: 像素索引 | — | 要求协方差矩阵 $\mathbf{\Sigma} _ c$ 半正定且与系数维度匹配 | `src/arspectwin/instrument/calibration.py::map_wavelength`, `src/arspectwin/instrument/calibration.py::wavelength_standard_uncertainty` |
| F10.2 | 单色仪–PMT–SR430 时间分箱扫描模型 | $\mu_{k,b} = N_{\mathrm{trig},k}\left[\eta_{\mathrm{opt}}(\lambda_k) Q_{\mathrm{PMT}}(\lambda_k)\int_{t_b^-}^{t_b^+} \Phi_{\mathrm{mono}}(\lambda_k, t)\,\mathrm{d}t + r_{\mathrm{dark}}\Delta t_b\right]$ | 累积计数（ $\mathrm{counts}$ ） | — | 每个中心波长 $\lambda_k$ 视为独立放电触发组；未提供经签核标定身份时 `validate_scan_request` 显式抛 `ScanAcquisitionBlockedError` 阻断 | `src/arspectwin/instrument/acquisition.py::validate_scan_request`, `src/arspectwin/instrument/acquisition.py::synthesize_scan_acquisition` |

---

### A.2.8 第 11–13 章：计数域反演、Fisher 信息与实验科学门禁

| 编号 | 物理量 / 定律 | 数学公式 | SI 单位 | 常数来源 | 适用条件与边界 | 源码精确路径 |
|---|---|---|---|---|---|---|
| F11.1 | 像素计数标准差模型与拟合掩膜 | $\sigma_p = \sqrt{\max(\mu_p, 0) + \sigma_{\mathrm{read}}^2}$ ；掩膜剔除饱和、非有限及非活动像素 | 计数（ $\mathrm{counts}$ ） | — | 独立高斯近似用于加权最小二乘；极低计数区泊松偏态需注意近似误差 | `src/arspectwin/infer/m1_counts.py::detector_count_standard_deviation_counts`, `src/arspectwin/infer/m1_counts.py::detector_count_fit_mask` |
| F11.2 | 有界加权最小二乘（WLS）与渐近协方差 | $\hat{\boldsymbol{\theta}} _ {\mathrm{WLS}} = \arg\min_{\mathbf{l}\le\boldsymbol{\theta}\le\mathbf{u}} \sum_{p \in \mathcal{M}}\left(\dfrac{f_p(\boldsymbol{\theta}) - y_p}{\sigma_p}\right)^2$ ， $\widehat{\mathbf{\Sigma}} = (\mathbf{J}^\top \mathbf{W} \mathbf{J})^{-1}$ | 目标值 $\chi^2$ 无量纲 | — | 基于 `scipy.optimize.least_squares`；多起点检验解一致性并记录触碰边界状态 `active_bounds` | `src/arspectwin/infer/wls.py::fit_wls`, `src/arspectwin/infer/bounded_fit.py::fit_bounded_wls_multistart`, `src/arspectwin/infer/multistart.py::fit_wls_multistart` |
| F11.3 | 高斯先验最大后验（MAP） | $-\ln p(\boldsymbol{\theta}\mid \mathbf{y}) = \dfrac{1}{2}\left[\sum_p\left(\dfrac{f_p(\boldsymbol{\theta})-y_p}{\sigma_p}\right)^2 + \sum_k\left(\dfrac{\theta_k - m_k}{s_k}\right)^2\right] + \text{const}$ | 无量纲 | — | 通过拼接数据残差与先验残差向量化为增广非线性最小二乘；后验精度矩阵 $\mathbf{H} = \mathbf{J} _ {\mathrm{aug}}^\top \mathbf{J} _ {\mathrm{aug}}$ | `src/arspectwin/infer/map.py::fit_map`, `src/arspectwin/infer/multistart.py::fit_map_multistart` |
| F12.1 | 中心差分 Jacobian 与标准化灵敏度 | $J_{pk} \approx \dfrac{f_p(\boldsymbol{\theta}+h_k\mathbf{e} _ k) - f_p(\boldsymbol{\theta}-h_k\mathbf{e} _ k)}{2 h_k}$ ， $h_k = \delta_k \max(\lvert\theta_k\rvert, 1)$ ； $S_{pk} = J_{pk}\dfrac{\theta_{\mathrm{scale},k}}{\sigma_p}$ | $S_{pk}$ 无量纲 | — | 步长相对显式可控（默认 $\delta_k=10^{-5}$ ）；要求模型局部光滑 | `src/arspectwin/identifiability/local.py::finite_difference_jacobian`, `src/arspectwin/identifiability/local.py::standardized_sensitivity` |
| F12.2 | Fisher 信息矩阵、SVD 数值秩与 CRLB | $\mathbf{F} = \mathbf{J} _ w^\top \mathbf{J} _ w$ （ $\mathbf{J} _ w = \mathbf{\Sigma} _ y^{-1/2}\mathbf{J}$ ）， $\mathbf{J} _ w = \mathbf{U}\mathbf{\Sigma}\mathbf{V}^\top$ ； $\kappa(\mathbf{J} _ w) = \dfrac{\sigma_{\max}}{\sigma_{\min}}$ ； $\mathrm{Cov}(\hat{\boldsymbol{\theta}}) \succeq \mathbf{F}^{-1}$ | 无量纲或参数平方单位 | — | 右奇异向量 $\mathbf{v} _ {\min}$ 揭示最强参数补偿/弱可辨识方向；秩亏时 `covariance=None` 严禁伪逆充数 | `src/arspectwin/identifiability/local.py::svd_diagnostics`, `src/arspectwin/identifiability/local.py::fisher_diagnostics` |
| F12.3 | 剖面 WLS 与波段残差归账 | $\chi^2_{\mathrm{prof}}(\theta_k) = \min_{\boldsymbol{\theta} _ {-k}} \chi^2(\theta_k, \boldsymbol{\theta} _ {-k})$ ； $\chi^2 = \sum_{b} \chi^2_b$ | 无量纲 | — | 突破局部线性近似检验非对称置信区间；按波段分解系统误差来源 | `src/arspectwin/identifiability/profile.py::profile_wls`, `src/arspectwin/identifiability/spectral_residual_attribution.py::decompose_residual` |
| F13.1 | 旁路分组岭回归（Grouped Ridge） | 先对特征 $\tilde{\mathbf{X}}$ 与目标 $\tilde{\mathbf{Y}}$ 去均值并按标准差缩放（不含截距列），再求 $\hat{\mathbf{W}} = (\tilde{\mathbf{X}}^\top \tilde{\mathbf{X}} + \alpha \mathbf{I})^{-1}\tilde{\mathbf{X}}^\top \tilde{\mathbf{Y}}$ | 标准化特征空间无量纲 | — | 仅作快筛旁路与特征对比；严格按划分隔离训练/验证/冻结测试集，防止真值泄露 | `src/arspectwin/learn/m1_common_ridge.py::fit_grouped_ridge`, `src/arspectwin/learn/m1_evaluation_protocol.py::freeze_evaluation` |
| F13.2 | 预注册门禁趋势验收（`m2_g2`） | 针对预注册冻结评估计划的 Spearman 秩相关 / 误差上限 / 单调方向验收，须同时满足机器指标与人工独立签署 | 依指标定义 | — | 禁止事后修改阈值；缺失输入直接判 `blocked` | `src/arspectwin/gates/m2_g2.py::audit_m2_g2_readiness`, `src/arspectwin/experiment/intake.py::inspect_experiment_intake` |

---

## A.3 ArSpecTwin 源码子包与核心模块速查表

便于读者从章节快速定位到代码库中的对应子包：

| 子包 / 目录 | 核心职责 | 代表性模块 | 对应教材章节 |
|---|---|---|---|
| `src/arspectwin/atomic/` | NIST ASD / LXCat 解析、SHA-256 清单校验与谱线筛选 | `src/arspectwin/atomic/nist.py`, `src/arspectwin/atomic/lxcat.py`, `src/arspectwin/atomic/manifest.py` | 第 2、4、14 章 |
| `src/arspectwin/kinetics/` | EEDF 速率积分、约化 CR 拓扑、奇异速率矩阵求解、通量账本与 4s 混合扰动 | `src/arspectwin/kinetics/electron_average.py`, `src/arspectwin/kinetics/system.py`, `src/arspectwin/kinetics/reduced.py`, `src/arspectwin/kinetics/population_flux_budget.py` | 第 3、4、5 章 |
| `src/arspectwin/spectra/` | 光谱坐标、光子能量约定、Voigt/物理展宽、自吸收、平板传输、连续谱与 `spectrum_v2` | `src/arspectwin/spectra/coordinates.py`, `src/arspectwin/spectra/broadening.py`, `src/arspectwin/spectra/self_absorption.py`, `src/arspectwin/spectra/transfer.py`, `src/arspectwin/spectra/continuum.py` | 第 2、6、7、8 章 |
| `src/arspectwin/instrument/` | 通用阵列光谱仪、波长依赖伪 Voigt ILSF、探测器噪声/饱和、定标与 SR430 扫描采集 | `src/arspectwin/instrument/general.py`, `src/arspectwin/instrument/detector.py`, `src/arspectwin/instrument/acquisition.py`, `src/arspectwin/instrument/calibration.py` | 第 9、10 章 |
| `src/arspectwin/infer/` | WLS/MAP、有界多起点优化、计数域 M1/M2 反演与实验似然适配器 | `src/arspectwin/infer/wls.py`, `src/arspectwin/infer/map.py`, `src/arspectwin/infer/bounded_fit.py`, `src/arspectwin/infer/m1_counts.py` | 第 11 章 |
| `src/arspectwin/identifiability/` | 有限差分 Jacobian、SVD 秩与 Fisher 信息矩阵、剖面 WLS 与残差归账 | `src/arspectwin/identifiability/local.py`, `src/arspectwin/identifiability/profile.py`, `src/arspectwin/identifiability/spectral_residual_attribution.py` | 第 12 章 |
| `src/arspectwin/experiment/` | `EXP-AR-v1.0.0` 实验标定请求包、观测组装与人机分离准入审查 | `src/arspectwin/experiment/calibration_request.py`, `src/arspectwin/experiment/intake.py`, `src/arspectwin/experiment/observation.py` | 第 10、13 章 |
| `src/arspectwin/gates/` | M2 G2 预注册门禁就绪度审计 | `src/arspectwin/gates/m2_g2.py` | 第 13 章 |
| `src/arspectwin/learn/` | 冻结特征提取、分组岭回归与协议重放校验 | `src/arspectwin/learn/m1_common_ridge.py`, `src/arspectwin/learn/m1_evaluation_protocol.py` | 第 13 章 |
| `backend/` | FastAPI 离线全栈薄封装层、宽波段模拟服务、门户进程管理与安全路由 | `backend/main.py`, `src/arspectwin/simulate/broadband_forward.py`, `workflows/serve_m1_portal.py`, `backend/experiment_interface.py` | 第 8、15 章 |
| `src/arspectwin/schemas.py` | 全局 `StrictModel` Pydantic 契约与核心数据模型 | `src/arspectwin/schemas.py` | 第 2、14 章 |
| `src/arspectwin/verify.py` | 一键全栈与核心测试验证入口 `arspec-verify` | `src/arspectwin/verify.py` | 第 16 章 |

---

> [← 上一章：第 18 章 多智能体协作与排错复盘](./ch18_multi_agent_review_and_case_study.md) · [返回总目录](./README.md) · [附录 B：配套实验指引 →](./appendix_b_labs_guide.md)
