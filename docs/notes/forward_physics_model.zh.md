# ArSpecTwin 正演的物理模型

本文说明当前代码实际计算的量，而不是给出一套适用于所有低温等离子体的诊断公式。模型对象是 Ar I 光学发射谱（OES）：先规定激发态粒子数，再计算谱线辐射，最后通过光谱仪模型得到像素计数。M0、M1 和 M2 共享后两段；它们的主要区别在于如何得到上能级粒子数。

## 1. 从上能级粒子数到谱线

对跃迁 \(u\to l\)，代码采用各向同性、自发辐射且光学薄的关系

\[
I_{ul}=\frac{hc}{4\pi\lambda_{ul}}A_{ul}N_u,
\qquad N_u=\int_{\rm LOS} n_u(s)\,\mathrm ds .
\]

这里 \(I_{ul}\) 是沿视线积分后的整条谱线辐亮度（W m\(^{-2}\) sr\(^{-1}\)），\(A_{ul}\) 是 Einstein 自发跃迁率（s\(^{-1}\)），\(N_u\) 是上能级柱密度（m\(^{-2}\)）。系数 \(1/(4\pi)\) 来自各向同性发射。这与 [NIST 对光学薄均匀光源的辐亮度定义](https://www.nist.gov/pml/atomic-spectroscopy-compendium-basic-ideas-notation-data-and-formulas/atomic-spectroscopy)一致。M2 的现行接口使用 \(N_u=n_uL\)，因此在这一接口中还假定所给视线长度 \(L\) 上的 \(n_u\) 均匀；它没有求解空间分布。[实现：谱线辐亮度](../../src/arspectwin/spectra/lines.py)、[M2 视线映射](../../src/arspectwin/spectra/cr.py)。

每条线的面积由上式确定，形状则由归一化 Voigt 函数 \(V\) 描述：

\[
I_\lambda(\lambda)=\sum_{u\to l} I_{ul}
V(\lambda-\lambda_{ul};\sigma_{ul},\gamma_{ul}),
\qquad \int_{-\infty}^{\infty}V(\Delta\lambda)\,\mathrm d\lambda=1 .
\]

其中 \(\sigma\) 为高斯标准差，\(\gamma\) 为洛伦兹半高半宽，谱密度单位为 W m\(^{-2}\) sr\(^{-1}\) m\(^{-1}\)。Voigt 形式可描述高斯和洛伦兹贡献的卷积；但本项目目前**直接输入线宽**，没有从气体温度、压力或电子密度推导各项展宽。因此拟合出的 \(\sigma\) 或 \(\gamma\) 不应自动解释为多普勒、碰撞或 Stark 展宽。[NIST 的线形说明](https://physics.nist.gov/Pubs/AtSpec/node20.html)区分了物理展宽与仪器分辨率。[实现：本征线形](../../src/arspectwin/spectra/lines.py)。

所用波长、能级和 \(A_{ul}\) 应来自有版本、来源和文件哈希的原子数据快照；它们不由程序臆造。NIST ASD 提供经评估的能级、波长及部分跃迁几率，但**不提供特定放电条件的上能级粒子数**，因此仅有 NIST 谱线表不能决定实际相对强度。[NIST ASD 内容说明](https://www.nist.gov/pml/atomic-spectra-database-contents)、[NIST 线表帮助](https://pml.nist.gov/PhysRefData/ASD/Html/lineshelp.html)。当前本地示例选取 12 条 Ar I 候选线，覆盖 696.5431–912.2967 nm；这是选线范围，不是对其他波段无发射的判断。[项目进度记录](../progress.md)。

## 2. 三种粒子数描述

M0 直接接收 \(N_u\)，只实现上节的薄光学深度辐射关系。它适合检验单位、跃迁几率和谱线面积，不解释激发态为何形成。

M1 把选中的**不同上能级**作为一个有限集合 \(S\)，以有效激发能量尺度 \(T_{\mathrm{exc}}^{(\mathrm{eV})}\) 分配指定的总上能级柱密度：

\[
p_u=\frac{g_u\exp[-E_u/T_{\mathrm{exc}}^{(\mathrm{eV})}]}
{\sum_{j\in S}g_j\exp[-E_j/T_{\mathrm{exc}}^{(\mathrm{eV})}]},
\qquad N_u=N_{S}p_u .
\]

若用开尔文表述温度，指数中的能量尺度为 \(k_{\rm B}T_{\rm exc}\)；代码以 eV 输入这一能量尺度。这里的归一化**只覆盖选中上能级**，不是 Ar I 全部能级的配分函数，也未使用 Saha 电离平衡。同一上能级的多条跃迁共享同一个 \(N_u\)。改变选线集合就改变 \(N_S\) 的含义，所以不能把它解释为总氩密度。低温非平衡放电未必满足这些能级的 Boltzmann 分布；M1 是可控的经验基线，其 \(T_{\rm exc}\) **不是电子温度 \(T_e\)**。NIST 的 [LIBS 模型说明](https://physics.nist.gov/PhysRefData/ASD/LIBS/libs-form.html)也将 Saha–Boltzmann 描述限定于相应的 LTE 条件，不能无条件移植到本项目的放电。[实现：选中上能级归一化](../../src/arspectwin/spectra/atomic.py)。

M2 不再由单一激发温度分配粒子数，而对一个约化 Ar I 网络求稳态。当前拓扑包含 1 个基态储库、4 个 4s 态和 10 个 4p 态；每个有向过程 \(i\to j\) 从 \(i\) 扣除 \(r_{ij}n_i\)，向 \(j\) 加上同量，因此

\[
\frac{\mathrm d\boldsymbol n}{\mathrm dt}=M\boldsymbol n,
\qquad M\boldsymbol n=0,
\qquad \sum_i n_i=n_{\mathrm{Ar,model}} .
\]

电子碰撞过程的一阶速率为 \(r_{ij}=n_e k_{ij}(E/N)\)，其中 \(n_e\) 是输入的电子密度，\(E/N\) 是输入的约化电场，\(k_{ij}\) 的单位为 m\(^3\) s\(^{-1}\)。程序在外部生成的速率表上做对数—对数插值，拒绝表外外推；**它并不在 M2 运行时求解电子 Boltzmann 方程**。标准工作流是审查碰撞截面、用外部 Boltzmann 求解器生成速率、记录数据与求解器版本及哈希，再导入本项目。Hagelaar 与 Pitchford 的 [BOLSIG+ 原始论文](https://doi.org/10.1088/0963-0252/14/4/011)说明了由截面和电子能量分布得到输运与反应速率的途径；[LXCat 项目论文](https://doi.org/10.1002/ppap.201600098)说明其截面数据来自不同贡献者，来源不能混同。[实现：速率插值](../../src/arspectwin/kinetics/rates.py)、[稳态矩阵](../../src/arspectwin/kinetics/system.py)、[约化求解](../../src/arspectwin/kinetics/reduced.py)。

网络中还含由 \(A_{ul}\) 指定的 4p→4s 自发辐射，以及从每个 4s 态返回基态储库的**有效一阶弛豫**。后者合并了具体条件下可能存在的猝灭、扩散及壁面损失等影响，必须由适用条件明确的外部证据给定；代码没有默认物理数值。4s→4p 逐级激发、电子退激发等过程有独立开关和消融路径，默认状态并不等于“物理上可以忽略”。此类过程是否重要依赖放电条件；[Nikolić 等的实验与动力学分析](https://doi.org/10.1063/1.4905611)也将基态激发、亚稳态激发和猝灭列为需按条件评估的项。当前求解器是**闭合中性粒子网络**；没有明确的离子/源项闭合时，开启电离开放损失会被拒绝。[拓扑](../../configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml)、[4s 弛豫输入约定](../models/effective_4s_relaxation.md)。

## 3. 从本征谱到像素计数

通用光谱仪把源谱密度依次经过相对响应 \(R(\lambda)\)、随波长变化的归一化伪 Voigt 仪器线扩散函数 \(K\)、像素积分、曝光和计数换算。按**当前代码的运算顺序**，第 \(p\) 个像素的线性期望计数可写为

\[
\mu_p=tC\int_{\lambda_{p,-}}^{\lambda_{p,+}}
\left[\int K(\lambda\mid\lambda')R(\lambda')I_\lambda(\lambda')
\,\mathrm d\lambda'\right]\mathrm d\lambda+tD_p .
\]

\(C\) 是包含收光几何与计数换算的有效系数，\(t\) 是曝光时间，\(D_p\) 是暗计数率。代码把响应放在仪器线形作用之前；当响应随波长变化明显时，这与“先展宽再乘响应”不完全等价，应以实物标定确定合适形式。采样模式随后加入 Poisson 计数涨落和高斯读出噪声，并可加入宇宙线事件；再经过满阱截断、简单非线性、ADC 量化及坏像素掩码。这里的伪 Voigt **仪器函数**与上一节的 Voigt **本征线形**是两个不同层次。[通用光谱仪实现](../../src/arspectwin/instrument/general.py)、[探测器实现](../../src/arspectwin/instrument/detector.py)。

通用配置给出 200–1100 nm、2048 像素的几何框架及平坦相对响应；这些是便于灵敏度研究的**假设**，不是硅探测器的实测响应或绝对定标。谱线使用空气/真空波长时必须与仪器配置保持同一约定。[通用配置](../../configs/instruments/generic_silicon_oes_v1.yaml)。

## 4. 适用边界与当前状态

上述式子不包含自吸收、辐射俘获、连续谱、分子发射、空间非均匀性和时间演化，也不自洽求解放电电场、电子密度或 EEDF。若这些效应显著，模拟与实测的差异不应简单归咎于优化算法。光学薄条件尤其需要独立检查；NIST 的辐亮度公式明确以辐射可逃逸为前提。软件中的单元测试、网格收敛和合成数据消融，只证明相应计算链在规定输入下的数值行为，**不是物理准确性的实验验证**。

截至当前仓库记录，M1 的 12 线示例和通用光谱仪可产生实验前的假设谱；M2 有 15 态拓扑、外部速率导入边界及合成网络测试，但研究级正演仍取决于经审查的碰撞速率和 4s 有效弛豫输入。[BOLSIG+ 导入器](../../src/arspectwin/kinetics/bolsig.py)现要求显式传入 [Ar I 拓扑](../../configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml)，核对其原子快照 ID 与文件哈希，并从拓扑读取基态 ID（当前为 `ar-i-ground`）；不会改写碰撞速率。此举解决软件接口不一致，不代表物理输入已获验证。[项目进度记录](../progress.md)。

## 参考资料

资料核对日期：2026-09-22。下列链接用于说明模型依据，不等于已将链接中的数值数据导入仓库。

1. NIST Atomic Spectroscopy, [Spectral Lines: emission intensities](https://www.nist.gov/pml/atomic-spectroscopy-compendium-basic-ideas-notation-data-and-formulas/atomic-spectroscopy)；[Spectral Line Shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html)。
2. Kramida et al., [NIST Atomic Spectra Database, version 5.12](https://physics.nist.gov/PhysRefData/ASD/Html/verhist.shtml)；[ASD spectral-lines help](https://pml.nist.gov/PhysRefData/ASD/Html/lineshelp.html)。
3. Hagelaar, G. J. M. & Pitchford, L. C. (2005), “Solving the Boltzmann equation to obtain electron transport coefficients and rate coefficients for fluid models,” *Plasma Sources Science and Technology* 14, 722–733, [doi:10.1088/0963-0252/14/4/011](https://doi.org/10.1088/0963-0252/14/4/011)。
4. Pitchford, L. C. et al. (2017), “LXCat: an Open-Access, Web-Based Platform for Data Needed for Modeling Low Temperature Plasmas,” *Plasma Processes and Polymers*, [doi:10.1002/ppap.201600098](https://doi.org/10.1002/ppap.201600098)。
5. Nikolić, M. et al. (2015), “Measurements of population densities of metastable and resonant levels of argon using laser induced fluorescence,” *Journal of Applied Physics* 117, 023304, [doi:10.1063/1.4905611](https://doi.org/10.1063/1.4905611)。
