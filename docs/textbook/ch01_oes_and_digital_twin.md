> [← 返回教材总目录](./README.md) · [下一章：第 2 章 原子数据、SI 单位与谱坐标 →](./ch02_atomic_data_and_coordinates.md)

# 第 1 章 低温氩等离子体发射光谱与科学数字孪生导论

> **本章学科坐标**：等离子体物理（核心） · 原子与发射光谱学（核心） · 实验物理与诊断（核心） · 仪器科学（支撑） · 科学计算（支撑） · 软件工程（支撑）

### 学习目标

学完本章后，读者应当能够：

1. 准确量化常见低温氩放电（ICP、CCP、DCMS、HiPIMS）的典型物理参数量级（ $T_{\mathrm{e}}, n_{\mathrm{e}}, n_{\mathrm{Ar}}, T_{\mathrm{g}}, \alpha_{\mathrm{ion}}$ ），理解低温等离子体的非热平衡本质；
2. 用统一的前向算子数学形式表述发射光谱（Optical Emission Spectroscopy, OES）诊断中的“三重耦合”难题，并从物理与数值两个层面论证“仅凭两条谱线强比反推电子温度”的根本局限；
3. 掌握可追溯科学数字孪生（Traceable Scientific Digital Twin）的构建范式，理清 ArSpecTwin 从 M0/M1 玻尔兹曼（Boltzmann）薄谱、M2 约化碰撞–辐射（Collisional–Radiative, CR）模型到层次 1/2 宽波段全谱、仪器孪生、参数反演与全栈治理的完整演进脉络；
4. 严格区分模拟假设（`simulation_assumption_only`）与真实实验验证，准确辨析“程序运行通过”“字节哈希一致”“合成数据反演收敛”与“物理实验验证”四类本质不同的证据层次；
5. 熟悉 ArSpecTwin 的代码包布局与七大学科在全书中的对应坐标，并独立运行首个端到端光谱正演实验脚本。

---

## 1.1 低温氩等离子体与发射光谱（OES）的物理舞台

低温等离子体（Low-Temperature Plasma, LTP）广泛活跃于半导体刻蚀与薄膜沉积、磁控溅射物理气相沉积（Physical Vapor Deposition, PVD）、表面改性、推进器羽流以及大气压等离子体医学等领域。在众多工作气体中，**氩（Argon, Ar）**因其化学惰性、质量数适中（自然原子量 $m_{\mathrm{Ar}} = 39.948\,\mathrm{u}$ ）、溅射产额高、原子结构研究充分且在可见–近红外波段（650–950 nm）拥有极其丰富的 $4p \to 4s$ 发射谱线，成为实验室与工业界最经典、也最常被用作基准（benchmark）的惰性工作气体。

### 1.1.1 非热平衡：低温氩等离子体的核心物理特征

与恒星内部或托卡马克芯部不同，低温氩等离子体最显著的物理特征是**强非局域热力学平衡（Non-Local Thermodynamic Equilibrium, Non-LTE）**，通常表现为多温度共存：

$$
T_{\mathrm{e}} \gg T_{\mathrm{exc}} \gg T_{\mathrm{i}} \approx T_{\mathrm{g}}
$$

- **公式与符号说明**： $T_{\mathrm{e}}$ 为电子温度（常用能量单位 $\mathrm{eV}$ ，换算关系为 $1\,\mathrm{eV} / k_{\mathrm{B}} \approx 11604.52\,\mathrm{K}$ ，其中 $k_{\mathrm{B}}$ 为玻尔兹曼常数，单位 $\mathrm{J\,K^{-1}}$ ）； $T_{\mathrm{exc}}$ 为表征特定激发态流形相对布居的有效激发温度（Effective Excitation Temperature, $\mathrm{eV}$ 或 $\mathrm{K}$ ）； $T_{\mathrm{i}}$ 为离子温度（ $\mathrm{K}$ ）； $T_{\mathrm{g}}$ 为中性气体平动温度（ $\mathrm{K}$ ）。
- **物理成因与适用条件**：在低压（ $0.1\text{–}100\,\mathrm{Pa}$ ）气体放电中，外加电场直接加速轻质量的自由电子（ $m_{\mathrm{e}} \ll m_{\mathrm{Ar}}$ ），每次弹性碰撞中电子向重粒子传递的动能份额上限仅为 $2m_{\mathrm{e}}/m_{\mathrm{Ar}} \approx 2.7\times 10^{-5}$ 。因此电子迅速获得数个 $\mathrm{eV}$ （等效数万开尔文）的平均动能，而中性氩原子与容器壁频繁热交换，气体温度 $T_{\mathrm{g}}$ 往往仅维持在 $300\text{–}1000\,\mathrm{K}$ 。上述不等式适用于弱电离至中等电离的低压低温放电；在极高气压热弧（如大气压电弧焊， $T_{\mathrm{e}} \approx T_{\mathrm{g}} \approx 10^4\,\mathrm{K}$ ）中该不等式不再成立。

更进一步，自由电子的能量分布本身在很多低压放电中甚至偏离麦克斯韦分布（Maxwellian distribution），呈现出高能尾耗尽（如 Druyvesteyn 型或由非弹性碰撞阈值 11.55 eV 导致的截断）或双温特征（如容性耦合放电中的随机加热电子群）。而各激发能级上的布居密度则同时受到电子直接激发、亚稳态（metastable state）阶跃激发、自发辐射退激、共振辐射囚禁（radiation trapping）以及壁扩散淬灭的共同支配，因此 $T_{\mathrm{exc}}$ 并非与 $T_{\mathrm{e}}$ 相等，甚至对不同能级组并不存在唯一的 $T_{\mathrm{exc}}$ 。

### 1.1.2 四类典型低温氩放电的参数量级对比

表 1.1 汇总了工业与科研中最常见的四类低压低温氩放电的典型数量级特征，包括电感耦合等离子体（Inductively Coupled Plasma, ICP）、容性耦合等离子体（Capacitively Coupled Plasma, CCP）、直流磁控溅射（Direct Current Magnetron Sputtering, DCMS）以及高功率脉冲磁控溅射（High Power Impulse Magnetron Sputtering, HiPIMS）的脉冲峰值工况。

| 放电类型 | 典型气压 $p$ ( $\mathrm{Pa}$ ) | 中性密度 $n_{\mathrm{Ar}}$ ( $\mathrm{m^{-3}}$ ) | 电子密度 $n_{\mathrm{e}}$ ( $\mathrm{m^{-3}}$ ) | 电子温度 $T_{\mathrm{e}}$ ( $\mathrm{eV}$ ) | 气体温度 $T_{\mathrm{g}}$ ( $\mathrm{K}$ ) | 电离度 $\alpha_{\mathrm{ion}} = n_{\mathrm{e}}/(n_{\mathrm{Ar}}+n_{\mathrm{e}})$ | 典型发射光谱特征 |
|---|---|---|---|---|---|---|---|
| **CCP**（容性耦合） | $1\text{–}100$ | $2\times 10^{20}\text{–}2\times 10^{22}$ | $10^{15}\text{–}10^{17}$ | $1.5\text{–}5$ | $300\text{–}500$ | $10^{-6}\text{–}10^{-4}$ | Ar I $4p\to 4s$ 红–近红外线为主，Ar II 极弱，通常接近光学薄 |
| **ICP**（电感耦合） | $0.5\text{–}20$ | $10^{20}\text{–}4\times 10^{21}$ | $10^{16}\text{–}10^{18}$ | $2\text{–}4$ | $400\text{–}900$ | $10^{-4}\text{–}10^{-2}$ | Ar I 强线突出，4s 亚稳态阶跃激发与 811.5 nm 自吸收开始显现 |
| **DCMS**（直流磁控溅射） | $0.2\text{–}2$ | $3\times 10^{19}\text{–}4\times 10^{20}$ | $10^{16}\text{–}10^{17}$ | $2\text{–}5$ | $350\text{–}600$ | $10^{-4}\text{–}10^{-3}$ | Ar I 为主，磁阱区存在高能二次电子，伴随靶材金属中性线 |
| **HiPIMS**（高功率脉冲峰值） | $0.2\text{–}2$ | $10^{19}\text{–}3\times 10^{20}$ （伴气体稀薄化） | $10^{18}\text{–}10^{20}$ | $2\text{–}6$ | $500\text{–}1200$ | $10^{-2}\text{–}0.5$ | **Ar II 蓝绿线（434.8/480.6/488.0 nm）剧增**，斯塔克展宽与电子–离子连续谱不可忽略，亚稳态自吸收显著 |

> **量纲校核提示**：按理想气体状态方程 $n_{\mathrm{Ar}} = p / (k_{\mathrm{B}} T_{\mathrm{g}})$ （单位： $\mathrm{Pa} / (\mathrm{J\,K^{-1}\cdot K}) = \mathrm{m^{-3}}$ ），在 $p = 1\,\mathrm{Pa}$ 、 $T_{\mathrm{g}} = 400\,\mathrm{K}$ 时， $n_{\mathrm{Ar}} = 1 / (1.380649\times 10^{-23} \times 400) \approx 1.81\times 10^{20}\,\mathrm{m^{-3}}$ 。当 HiPIMS 峰值期靶前电子密度跃升至 $n_{\mathrm{e}} \sim 10^{19}\,\mathrm{m^{-3}}$ 时，不仅中性工作气体受溅射原子碰撞加热而发生稀薄化（gas rarefaction），高密度自由电子还会同时触发 Ar II 离子线发射、显著的电子碰撞斯塔克展宽（Stark broadening）以及自由–自由/自由–束缚连续谱抬升。这也是 ArSpecTwin 在基础 650–950 nm Ar I 模型之上，于 2026-12-07 专门扩展“层次 2 磁控溅射宽波段物理模型”的直接物理动机。

### 1.1.3 为什么发射光谱（OES）不可替代却又极难精解？

在等离子体诊断技术族中，朗缪尔探针（Langmuir probe）需要伸入等离子体内部，易受磁场干扰、溅射镀膜污染与射频（RF）电位畸变影响；激光诱导荧光（Laser-Induced Fluorescence, LIF）与汤姆逊散射（Thomson scattering）虽然空间与物理分辨极高，但系统昂贵、光路复杂，难以常态化部署于工业腔室。

相比之下，**发射光谱（OES）**只需透过腔室观察窗收集等离子体自发辐射光子，具备**完全非侵入（non-invasive）、毫秒至纳秒级时间分辨能力（如单色仪–光电倍增管 PMT–SR430 多通道定标器扫描）、结构紧凑、可实时在线监测**的独特优势。然而，OES 的致命软肋在于它是一种**高度间接的被动视线积分诊断**：探测器记录到的只是经过光学窗口、光纤、光栅和光电传感器多重调制后的离散像素计数值（counts），等离子体内部参数（ $T_{\mathrm{e}}, n_{\mathrm{e}}, n_{4s}, T_{\mathrm{g}}$ ）被深埋在层层非线性与积分算子之后。

---

## 1.2 OES 诊断的“三重耦合”难题

许多初学者在接触 OES 时，常常从教科书的经典“双线法”（Boltzmann plot / line-ratio thermometry）起步：挑两条看起来很亮的氩谱线，量出它们的峰高或面积比，代入玻尔兹曼公式反算出一个“温度”，并直接将其称作电子温度 $T_{\mathrm{e}}$ 。在真实的低温氩等离子体诊断中，这种做法几乎必然导致系统性误判。其根本原因在于，一条真实测得的 OES 光谱是**三层物理与观测算子紧密耦合**的复合产物。

### 1.2.1 前向物理–观测链的统一算子表述

记等离子体内部微观与宏观状态向量为 $\boldsymbol{\theta} _ {\mathrm{p}} = (T_{\mathrm{e}}, n_{\mathrm{e}}, n_{\mathrm{Ar}}, T_{\mathrm{g}}, f_{\mathrm{e}}(E), \dots)$ ，辐射传输几何与光学深度参数为 $\boldsymbol{\theta} _ {\mathrm{t}} = (L, \tau(\lambda), \dots)$ ，光谱仪与探测器标定参数为 $\boldsymbol{\theta} _ {\mathrm{ins}} = (R(\lambda), \mathrm{ILSF}(\lambda), t_{\mathrm{exp}}, C_{\mathrm{eff}}, \dots)$ 。一台光谱仪在第 $j$ 个像素（覆盖波长区间 $[\lambda_{j-1/2}, \lambda_{j+1/2}]$ ）上输出的期望计数 $\mu_j$ ，可以严格写作三重算子的复合作用：

$$
\mu_j(\boldsymbol{\theta}) = \mathcal{O}_j\!\left[\,\mathcal{T}\!\left(\,\mathcal{K}(\boldsymbol{\theta}_{\mathrm{p}});\,\boldsymbol{\theta}_{\mathrm{t}}\,\right);\,\boldsymbol{\theta}_{\mathrm{ins}}\,\right]
$$

让我们将三个算子逐层展开，明确每一层的物理方程、SI 单位与假设边界：

1. **第一重：非平衡碰撞–辐射动力学算子 $\mathcal{K}$ （Plasma Kinetics）**
   在准稳态假设下，各能级粒子数体密度向量 $\mathbf{n} = (n_0, n_1, \dots, n_{N-1})^{\mathsf{T}}$ （单位 $\mathrm{m^{-3}}$ ）由线性速率方程组决定（详见第 4、5 章）：

   ```math
   \frac{\mathrm{d}\mathbf{n}}{\mathrm{d}t} = \mathbf{M}(\boldsymbol{\theta}_{\mathrm{p}})\,\mathbf{n} = \mathbf{0}, \qquad \sum_{i} n_i = n_{\mathrm{tot}}
   ```

   其中速率矩阵 $\mathbf{M}$ （单位 $\mathrm{s^{-1}}$ ）的非对角元 $M_{ij}$ 汇总了所有从态 $j$ 到态 $i$ 的电子碰撞激发/退激（ $n_{\mathrm{e}} k_{j\to i}(f_{\mathrm{e}})$ ，电子速率系数 $k$ 单位 $\mathrm{m^3\,s^{-1}}$ ）、自发辐射跃迁（ $A_{ji}\beta_{ji}$ ， $\beta_{ji}$ 为共振逃逸因子）以及重粒子淬灭/壁扩散弛豫过程。**适用条件**：闭合中性系统无净粒子源汇，且放电变化时间尺度远大于 4p/4s 能级有效弛豫时间。

2. **第二重：视线辐射传输算子 $\mathcal{T}$ （Line-of-Sight Radiative Transfer）**
   沿一条视线（Line of Sight, LOS）路径 $s \in [0, L]$ ，在固定光谱坐标 $\lambda$ （单位 $\mathrm{m}$ ）上，光谱辐亮度 $I_{\lambda}$ （单位 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ）满足稳态无散射辐射传输方程（Rybicki & Lightman 1979 Ch. 1；实现见 `src/arspectwin/spectra/transfer.py`）：

   ```math
   \frac{\mathrm{d}I_{\lambda}}{\mathrm{d}s} = j_{\lambda}(s) - \kappa_{\lambda}(s)\,I_{\lambda}(s)
   ```

   其中体发射系数 $j_{\lambda}$ （单位 $\mathrm{W\,m^{-3}\,sr^{-1}\,m^{-1}}$ ）由各跃迁的自发辐射速率与归一化的本征线型 $\phi_{\lambda}(\lambda)$ （ $\int \phi_{\lambda}\,\mathrm{d}\lambda = 1$ ，单位 $\mathrm{m^{-1}}$ ）叠加而成；吸收系数 $\kappa_{\lambda}$ （单位 $\mathrm{m^{-1}}$ ）则正比于下能级布居密度 $n_l$ 与受激发射修正因子。在均匀介质平板假设下，令光学薄谱辐亮度 $I_{\lambda,\mathrm{thin}} = j_{\lambda}L$ 、光学厚度 $\tau(\lambda) = \kappa_{\lambda} L$ （无量纲），无入射背景时的解析出射谱为：

   ```math
   I_{\lambda,\mathrm{out}}(\lambda) = I_{\lambda,\mathrm{thin}}(\lambda)\,\frac{1 - \mathrm{e}^{-\tau(\lambda)}}{\tau(\lambda)}
   ```

   - **适用条件与边界**：各向同性发射、沿视线均匀、无散射、无频率再分布（complete frequency redistribution 未改变吸收与发射线型形状）、非负吸收（ $\tau \ge 0$ ）。当且仅当 $\tau(\lambda) \ll 1$ 时， $\frac{1-\mathrm{e}^{-\tau}}{\tau} \to 1$ ，退化为光学薄（optically thin）极限。

3. **第三重：光谱仪观测算子 $\mathcal{O} _ j$ （Instrument Observation Operator）**
   出射源谱 $I_{\lambda,\mathrm{out}}(\lambda)$ 进入光谱仪后，依次经受相对光学–量子响应 $R(\lambda)$ （无量纲）、波长依赖的仪器线型函数 $\mathrm{ILSF}(\lambda; \lambda')$ （单位 $\mathrm{m^{-1}}$ ）卷积、像素有限宽度 $[\lambda_{j-1/2}, \lambda_{j+1/2}]$ 积分、曝光时间 $t_{\mathrm{exp}}$ （ $\mathrm{s}$ ）与有效转换系数 $C_{\mathrm{eff}}$ （ $\mathrm{counts\,m^2\,sr\,J^{-1}}$ ）缩放，并叠加暗计数率 $r_{\mathrm{dark}} t_{\mathrm{exp}}$ （见 `src/arspectwin/instrument/general.py`）：

   ```math
   \mu_j = t_{\mathrm{exp}}\,C_{\mathrm{eff}} \int_{\lambda_{j-1/2}}^{\lambda_{j+1/2}} \left[\int R(\lambda')\,I_{\lambda,\mathrm{out}}(\lambda')\,\mathrm{ILSF}(\lambda; \lambda')\,\mathrm{d}\lambda'\right]\mathrm{d}\lambda + r_{\mathrm{dark}}\,t_{\mathrm{exp}}
   ```

   实测读数 $y_j$ 还进一步受到光子散粒噪声（Poisson shot noise）、探测器读出噪声（Gaussian read noise）、像素非线性、满阱饱和截断（full-well saturation）与模数转换（ADC）量化（见第 9 章）。

![图 1.1 低温氩 OES 诊断三重耦合与数字孪生正演–反演闭环](./figures/png/tb01_triple_coupling_pipeline.png)

### 1.2.2 为什么不能“看两条谱线比值就报电子温度”？

把上述三重算子放在一起，立刻就能看清“双线强比法直接报 $T_{\mathrm{e}}$ ”的五大硬伤——而这些正是 ArSpecTwin 全部核心模块要逐一正面攻克的科学难题：

1. **激发动力学失效（把 $T_{\mathrm{exc}}$ 当作 $T_{\mathrm{e}}$ ）**：玻尔兹曼关系 $n_u / g_u \propto \exp(-E_u / k_{\mathrm{B}} T_{\mathrm{exc}})$ 仅在局域热平衡下才满足 $T_{\mathrm{exc}} = T_{\mathrm{e}}$ 。在低温氩等离子体中，Ar I $4p$ 十个能级能量全部挤在 $12.91\text{–}13.48\,\mathrm{eV}$ 的狭窄区间（跨度不足 $0.58\,\mathrm{eV}$ ），对低能态 $4s$ 亚稳态（`1s5`、`1s3`）阶跃激发敏感的谱线（如 811.53 nm，上能级 `2p9` 几乎全靠 `1s5` 阶跃供体主导）与对基态直接激发敏感的谱线（如 750.39 nm，上能级 `2p1` 主要由基态直接激发主导）的强比，同时强烈依赖于亚稳态布居、 $n_{\mathrm{e}}$ 与 $T_{\mathrm{e}}$ 。强行用玻尔兹曼拟合得到的 $T_{\mathrm{exc}}$ 常常比真实 $T_{\mathrm{e}}$ 低几倍，且毫无唯一映射。
2. **自吸收扭曲支线比（光学薄假设崩溃）**：以最亮的 Ar I 811.53 nm（`2p9 → 1s5`）为例，其下能级 `1s5` 是长寿命亚稳态，体密度 $n_{1s5}$ 在 ICP 与 HiPIMS 中常达 $10^{16}\text{–}10^{18}\,\mathrm{m^{-3}}$ ，极易使 811.53 nm 线芯光学厚度 $\tau_0 > 1$ 。自吸收会显著压低 811.53 nm 的出射强度，而对下能级为共振态 `1s2` 的 750.39 nm 几乎无影响。若忽略 $\mathcal{T}$ 算子，表观强比失真会直接转化为数十个百分点乃至倍数的温度估计偏差。
3. **仪器相对响应与宽带背景的斜率混淆（观测算子耦合）**：即便对于共享同一上能级的分支线对（例如 `2p2` 的 696.54 nm 与 826.45 nm），它们相距达 $130\,\mathrm{nm}$ 。在未做绝对/相对辐射度标定的光谱仪上，光栅衍射效率与硅探测器量子效率随波长的倾斜（response tilt）会直接改变两条谱线的表观计数比；而本底连续谱或杂散光斜率（background slope）叠加有限像素积分窗口，会进一步与 $T_{\mathrm{exc}}$ 形成高度相关的**参数补偿方向（nuisance compensation）**（详见第 11、12 章）。
4. **邻线混叠与像素欠采样（分辨率耦合）**：例如 Ar I 的 772.3761 nm 与 772.4207 nm 仅相距 $0.0446\,\mathrm{nm}$ ，在典型便携式光纤光谱仪（ $\mathrm{FWHM} \approx 0.5\,\mathrm{nm}$ ）上完全融合成单一亮峰。若直接拿峰高或粗略窗口积分作单线处理，就会把两条不同上能级、不同 $A_{ul}$ 的跃迁强行归咎于单一能级（这正是 `configs/models/ar_i_m0_line_selection_v0.1.0.yaml` 明确剔除 772 nm 双线的原因）。
5. **非唯一性与不可辨识性（病态反演）**：即便残差平方和很小，多组截然不同的参数组合（例如高 $T_{\mathrm{e}}$ 配低柱密度与倾斜响应，或低 $T_{\mathrm{e}}$ 配高亚稳态密度）可能产出在观测噪声内完全无法区分的像素谱形。没有 Fisher 信息矩阵、轮廓似然（profile likelihood）与多起点（multistart）一致性检验，单一“最优拟合值”的科学可信度近乎为零。

---

## 1.3 可追溯科学数字孪生的构建范式：ArSpecTwin 的完整技术路线

面对上述三重耦合难题，传统科研代码常见的开发路径是“写几十个一次性脚本，凭经验调参数直到模拟曲线和实验图长得像”。但正如 `docs/PROJECT.md` 所指出的，ArSpecTwin 的研究目标不在于“能否画出一张像样的光谱图”，而在于回答一个更尖锐的科学问题：

> **给定一台具体仪器测到的谱形，哪些物理参数是可辨识的，哪些只是模型缺项或仪器误差的补偿结果？**

为回答这一问题，必须构建一套**可追溯科学数字孪生（Traceable Scientific Digital Twin）**——将物理正演、仪器观测、数值反演、敏感性诊断与数据溯源封装在严密的契约体系内，使每一步计算都可复放、可证伪、可审计。ArSpecTwin 的技术路线按物理复杂度与工程完备度，清晰地演进为五个承前启后的阶段：

### 阶段一：M0 / M1 可追溯原子基准与 12 线玻尔兹曼薄谱

- **核心问题**：如何先建立零歧义的原子数据台账与光学薄正演基线？
- **技术实现**：从权威 NIST ASD v5.12 原始导出文件解析 Ar I 650–950 nm 波段的 14 个能级（4 个 `4s` + 10 个 `4p`）与 24 条完整 $4p \to 4s$ 跃迁（`data/manifests/ar_i_4p4s_650_950_v0.1.0.yaml`），绑定单次字节读取的 SHA-256 哈希；进一步按名义分辨率 $0.5\,\mathrm{nm}$ 、最小间距 $\ge 2\,\mathrm{FWHM}$ 的原则筛选出覆盖全部 10 个 `4p` 上能级外加 2 条同上能级分支核查线（738.3980 nm 与 826.4522 nm）的 **12 线选集**（`configs/models/ar_i_m0_line_selection_v0.1.0.yaml`）。
- **物理模型**：M0 接受外部给定的上能级柱密度 $N_u$ （ $\mathrm{m^{-2}}$ ）；M1 在选中上能级集合内按有效激发温度 $T_{\mathrm{exc}}$ （ $\mathrm{eV}$ ）计算归一化玻尔兹曼权重并乘以总上能级柱密度 $N_{\mathrm{upper,tot}}$ ，输出 Voigt 本征薄谱（`src/arspectwin/spectra/atomic.py::atomic_m1_spectrum`）。M1 被显式限定为受控基线与反演/可辨识性方法学试验床，绝不宣称 $T_{\mathrm{exc}} = T_{\mathrm{e}}$ 。

### 阶段二：M2 15 态 139 过程约化碰撞–辐射（CR）模型

- **核心问题**：如何打破玻尔兹曼假设，将 $T_{\mathrm{e}}$ 、 $n_{\mathrm{e}}$ 与 4s 亚稳态动力学显式纳入正演？
- **技术实现**：构建包含 1 个基态储库（`ar-i-ground`）、4 个 `4s` 态（`1s5`, `1s4`, `1s3`, `1s2`）与 10 个 `4p` 态（`2p10`–`2p1`）的 **15 态约化中性氩 CR 拓扑**（`configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml`）。通过 `src/arspectwin/kinetics/electron_average.py` 将来自 LXCat（Puech 基态截面与 NGFSRDW 阶跃/4s 混合截面）的碰撞截面与 EEDF 做高精度数值积分，并由详细平衡（detailed balance）生成逆过程速率，在严格覆盖条件下装配 139 个动力学过程（14 组基态激发 + 34 组逐级激发 + 6 组 4s 混合及其逆过程、辐射跃迁、共振逃逸因子与 4s 有效壁弛豫），求解闭合守恒奇异线性系统 $\mathbf{M}\mathbf{n} = \mathbf{0}$ 得到稳态体密度，再乘以光程 $L$ 进入 `src/arspectwin/spectra/cr.py::atomic_cr_spectrum` 生成 29 线薄谱。
- **机制诊断与五温度库**：围绕 M2 构建了五温度 1080 点线积分检索库、非整数温度（2.25 / 2.5 / 2.75 eV）直接正演节点、供体通量归账（flux budget）与 4s 混合扰动分析，将光谱残差精确回溯到具体的上能级与激发通道（第 4–5 章）。

### 阶段三：层次 1 与层次 2 宽波段全谱物理扩展（200–1100 nm）

- **核心问题**：如何将模型从 650–950 nm 局部窗口扩展到面向 DCMS 与 HiPIMS 工业诊断的 200–1100 nm 宽波段全谱？
- **层次 1（Ar I 宽波段多谱线全谱，2026-12-06）**：在 `backend/broadband_ar_i.py` 中直接解析 NIST ASD 200–1100 nm 完整 Ar I 跃迁（332 条完整跃迁线），引入热多普勒展宽映射 $\sigma_{\mathrm{D}}(\lambda_0, T_{\mathrm{g}})$ 与基态参考截断玻尔兹曼配分函数，并通过多尺度自适应非均匀源网格克服 900 nm 跨度与 $10^{-3}\,\mathrm{nm}$ 线芯宽度的百万倍尺度冲突（第 8 章）。
- **层次 2（磁控溅射宽波段物理增强，2026-12-07）**：以增量纯数值模块（不改写既有 M1/M2 默认路径）补齐四大高密度放电物理机制：
  1. `src/arspectwin/spectra/broadening.py`：热多普勒 + 自然辐射 + Lindholm–Foley 范德瓦尔斯（van der Waals）压致展宽 + 半经验电子碰撞斯塔克展宽的统一 Voigt 展宽合成（第 6 章）；
  2. `src/arspectwin/spectra/self_absorption.py`：逐线受激发射修正吸收系数 $\kappa_{ul}(\lambda)$ 、4s 亚稳态显式密度覆盖与均匀平板辐射传输自吸收（第 7 章）；
  3. `src/arspectwin/atomic/nist.py`（`species` 扩展）与 `data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml`：接入 200–1100 nm 共 296 条完整 NIST Ar II 离子线（含 434.8/454.5/476.5/480.6/488.0 nm 强线）；
  4. `src/arspectwin/spectra/continuum.py`：电子–离子自由–自由轫致辐射（bremsstrahlung）与 Biberman 自由–束缚复合连续谱（第 7 章）。

### 阶段四：通用仪器数字孪生、计数域反演与可辨识性闭环

- **仪器数字孪生**：`src/arspectwin/instrument/general.py` 实现阵列光谱仪全链路仿真（相对响应、波长依赖伪 Voigt ILSF、局部梯形像素积分、曝光、暗计数、散粒/读出噪声、满阱饱和与 ADC），配套 `src/arspectwin/instrument/acquisition.py` 提供时间分辨扫描采集契约；`src/arspectwin/experiment/` 建立 `EXP-AR-v1.0.0` 真实实验观测与标定数据只读接口（第 9–10 章）。
- **反演与可辨识性**：`src/arspectwin/infer/` 实现计数域六参数混合编码（4 对数物理量 + 2 线性仪器/背景漂移量）的加权最小二乘（WLS）/ 最大后验（MAP）与多起点拟合；`src/arspectwin/identifiability/` 实现中心差分 Jacobian、奇异值分解（SVD）数值秩审计、Fisher 信息矩阵与 Cramér–Rao 下界（CRLB）诊断（第 11–12 章）；`src/arspectwin/learn/` 提供严格物理分组防真值泄露的旁路岭回归（ridge regression）研究线（第 13 章）。

### 阶段五：离线全栈工作台、自动化 CI 与编程智能体治理

- **工程与科研治理**：在 9% 的核心数值模块外围，围绕“防静默错误与全链路可追溯”，构建了 `backend/`（FastAPI 薄包装）+ `frontend/`（React 19 + TypeScript + Vite + Tailwind，全本地无 CDN）离线全栈工作台、`.github/workflows/ci.yml` 洁净室跨平台持续集成、统一验收入口 `arspec-verify`，以及以 `AGENTS.md` 为单一事实源的编程智能体治理与独立审查制度（第 14–18 章）。

---

## 1.4 科学边界与认识论铁律

科研软件最危险的失效模式，不是程序抛出 `ValueError` 崩溃，而是**程序安静地输出了一组格式精美、误差棒极小、但前提假设已被悄悄违背的“伪精确结论”**。因此，ArSpecTwin 把认识论纪律直接写进了数据契约（`src/arspectwin/schemas.py`）、配置模板（`configs/instruments/generic_silicon_oes_v1.yaml`）与运行回执之中。

### 1.4.1 `simulation_assumption_only` 与实验验证的硬隔离

翻开仓库中任意一份通用光谱仪配置文件（例如 `configs/instruments/generic_silicon_oes_v1.yaml`），你会看到一个无法被省略、且由 Pydantic 强校验的布尔字段：

```yaml
model_id: generic-silicon-oes-v1
simulation_assumption_only: true
assumption_notes:
  - This is a sensitivity-study baseline, not a measured spectrometer calibration.
  - Replace the flat response and detector values before comparison with experiments.
  - The effective conversion factor includes collection area and solid angle.
```

同样，层次 1 与层次 2 宽波段模拟器的输出载荷中，也全部显式携带 `simulation_assumption_only` 标记；而在真实实验入口 `backend/experiment_interface.py` 与 `src/arspectwin/experiment/` 中，由于尚未接入真实物理光谱仪的绝对辐射度标定文件、暗场/平场与协方差矩阵，系统状态被硬锁定为 `awaiting_experimental_data`（未标定阻断），拒绝放行任何宣称“实验拟合置信区间”的统计输出。

这条隔离铁律包含三层含义：
1. **公开库模拟 ≠ 真实仪器标定**：NIST ASD、LXCat Puech/NGFSRDW 加上平坦响应模板，可以严格检验算法正确性、研究参数灵敏度与设计选线策略，但永远不能替代真实光栅光谱仪、光纤传输与光电探测器的实测标定曲线；
2. **有效参数化 ≠ 物理平衡证明**：M1 与层次 1/2 中的 $T_{\mathrm{exc}}$ 、 $T_{\mathrm{exc,II}}$ 、离子占比 $f_{\mathrm{Ar}^+}$ 以及 4s 亚稳态覆盖密度 $n_{4s}$ 均为受控独立输入，**不构成局域热平衡（LTE）、Saha 电离平衡或完整放电自洽求解的证明**；
3. **缺失即阻断，绝不伪造零数组**：当本地未分发的大体积历史报告（`reports/`）或原始数据（`data/raw/`）缺失时，后端 `/status` 端点明确返回 `available=false` 与仓库内相对路径 `missing` 清单，数据接口返回 HTTP `409 Conflict`，严禁返回全零数组或空曲线冒充可用数据。

### 1.4.2 四类验证的本质区分

在科研软件工程与实验物理的交叉地带，必须把以下四个层次的“通过（pass）”彻底拆开，**绝不允许把低层次的通过偷换为高层次的证明**（详见表 1.2，参考 `docs/notes/l0_contract_20261203.md` 与 `docs/ARCHITECTURE.md` §7）：

| 验证层次 | 典型工具 / 机制 | 实际证明了什么 | 绝对**不能**用来宣称什么 |
|---|---|---|---|
| **1. 结构与静态合法性** | Pydantic `StrictModel`（`extra="forbid"`）、`mypy --strict`、`ruff` | 字段名、类型、正定性、有限性、介质一致性符合契约 | 不证明数据来源真实，不证明物理公式无误 |
| **2. 字节与身份完整性** | 单次读取 SHA-256 校验（`atomic/io.py`）、`validate_*` 产物验签 | 文件字节自生成以来未被篡改或损坏（含行尾字节稳定） | **不构成物理正确性、数据许可批准或实验验证**（正如 `ValidatedM1SimulationPreviewArtifact` 文档明确声明的 `"not physical or experimental validation"`） |
| **3. 数值与合成闭环验证** | 单位测试（`pytest`）、解析极限对照（ $\tau \to 0$ / 详细平衡 / 积分守恒）、合成含噪反演 | 数值实现忠实于所声明的数学方程，在受控无模型失配条件下算法可收敛 | 不证明模型物理假设适用于某台真实放电腔室，不代表实测精度认证 |
| **4. 真实物理实验验证** | 预注册冻结门禁（`gates/`）、独立标定、盲测数据集（`DatasetRole.BLIND_TEST`）、人工签署（`review/`） | 模型预测与经过独立标定的真实实验观测在声明不确定度与适用域内一致 | 即使通过，也仅在所测试的工况、波段与仪器范围内有效，不可无限外推 |

理解表 1.2 是阅读全书 18 章的总钥匙。在后续章节中，每当我们展示一个数值实验或测试通过计数时，都会严格指明它属于上述哪一个层次。

---

## 1.5 本书平台架构与七大学科学习路线图

### 1.5.1 “小计算核 + 大脚手架”的真实解剖

如实对照 `docs/ARCHITECTURE.md`（基于仓库实际代码统计），ArSpecTwin 的 Python 核心包 `src/arspectwin/` 采用单仓模块化布局，包含 **13 个可导入子包**及根级编排与入口文件（`cli.py`、`schemas.py`、`run.py`、`portable.py`、`verify.py`、`web.py`）。其中，真正执行物理公式与数值线代/求积计算的模块只占不到 10%（约 40 个文件），其余超过 90% 的代码都是为了保障**数据溯源、契约校验、受控实验编排、可辨识性审计、只读结果展示与防静默错误**而搭建的科研软件工程脚手架。

此外，仓库还包含 `backend/`（FastAPI 离线全栈接口层）、`frontend/`（React 19 + TypeScript 交互工作台）、`configs/`（声明式物理与仪器配置）、`data/manifests/`（原子与截面来源清单）、`tests/`（3,000+ 自动化测试用例）以及 `.github/workflows/ci.yml`（自动化验证流水线）。

### 1.5.2 仓库子包、七大学科与教材章节对应表

表 1.3 给出了 ArSpecTwin 真实目录结构与七大学科及本书 18 章的精确锚定，方便读者在学习任何一章时迅速定位到对应源码：

| 代码目录 / 模块 | 核心职责（实测） | 对应主导学科 | 精读章节 |
|---|---|---|---|
| `src/arspectwin/schemas.py`<br>`src/arspectwin/atomic/`<br>`data/manifests/` | 版本化数据契约（`StrictModel`）、NIST ASD / LXCat 解析、SHA-256 来源清单校验、谱线筛选 | 光谱学 · 软件工程 | 第 2 章 |
| `src/arspectwin/kinetics/`<br>`configs/models/` | EEDF 截面速率积分、详细平衡、15 态 139 过程约化 CR 拓扑、奇异速率矩阵求解、机制通量账本 | 等离子体物理 · 科学计算 | 第 3、4、5 章 |
| `src/arspectwin/spectra/`<br>`backend/broadband_ar_i.py` | 薄线辐亮度、五大物理展宽、Voigt `wofz`、谱坐标与 Jacobian、双光子能量约定、自吸收平板传输、Ar II 与连续谱、宽波段自适应网格 | 光谱学 · 等离子体物理 · 科学计算 | 第 2、6、7、8 章 |
| `src/arspectwin/instrument/`<br>`configs/instruments/` | 阵列光谱仪数字孪生（响应、伪 Voigt ILSF、像素积分、噪声/饱和/ADC）、时间分辨扫描采集契约 | 仪器科学 · 科学计算 | 第 9、10 章 |
| `src/arspectwin/experiment/`<br>`backend/experiment_interface.py` | 真实 OES 采集清单、`EXP-AR-v1.0.0` 六类 SI 标定表接口、观测预处理与未标定阻断门禁 | 实验物理与诊断 · 仪器科学 | 第 10、13 章 |
| `src/arspectwin/infer/`<br>`src/arspectwin/identifiability/` | 计数域六参数 WLS/MAP 有界多起点反演、中心差分 Jacobian、SVD 秩与 Fisher/CRLB 可辨识性诊断 | 实验物理与诊断 · 科学计算 | 第 11、12 章 |
| `src/arspectwin/gates/`<br>`src/arspectwin/review/`<br>`src/arspectwin/learn/` | 预注册阶段门（`m2_g2`）、人机分离签署决定、防真值泄露的旁路岭回归评估协议 | 实验物理与诊断 · Agent 工程 | 第 13 章 |
| `src/arspectwin/simulate/`<br>`src/arspectwin/datasets/`<br>`src/arspectwin/platform/`<br>`src/arspectwin/run.py` | 合成观测生成、统一 `RunSpec` 与便携备份恢复、只读产物浏览与旧标准库回环门户 | 软件工程 | 第 14 章 |
| `backend/`<br>`frontend/`<br>`src/arspectwin/web.py` | FastAPI 同源托管、无 CDN 离线 React 工作台、路径脱敏、`200/409` 缺数据契约、CSP 回环守卫 | 软件工程 | 第 15 章 |
| `.github/workflows/ci.yml`<br>`tests/conftest.py`<br>`src/arspectwin/verify.py` | 跨平台洁净室 CI、本地大产物 `marker` 隔离、静态检查（`ruff`/`mypy`）与一键验证 `arspec-verify` | 软件工程与 CI | 第 16 章 |
| `AGENTS.md`<br>`tasks/todo.md`<br>`docs/PHYSICS_AUDIT.md` | 编程智能体统一规约、科学红线、实证留痕、多智能体独立只读审查与排错复盘 | Agent 工程 · 实验认识论 | 第 17、18 章 |

> **诚实架构提示**：如同 `docs/ARCHITECTURE.md` §1.2 所披露的，尽管设计意图上系统划分为 L0–L6 七层，但按实际 Python `import` 关系核对，目前只有 `atomic` 与 `spectra` 是干净叶子包（仅依赖 `schemas`），其余部分高层包在历史演进中存在包级强连通环（单文件模块级无环）。我们在第 14 章将正面解剖这一真实科研软件的架构演化债，而不是用一张理想化的 PPT 分层图掩盖它。

---

## 1.6 动手实验：合成你的第一条可追溯氩发射光谱

本节对应配套实验脚本：[lab01_first_spectrum.py](./labs/lab01_first_spectrum.py)。该脚本**不依赖任何本地私有报告或未入库原始数据**，仅调用 ArSpecTwin 核心库构造一个内存内的 Ar I 最小物理快照，完整走通“能级与跃迁契约（L0）→ M1 薄谱正演（L2）→ 通用阵列光谱仪观测（L4）→ 核对单线比值偏差”端到端闭环。

### 运行命令

在仓库根目录执行（Windows PowerShell 使用 `.venv/Scripts/python.exe`，Linux/macOS 使用 `.venv/bin/python`）：

```powershell
.venv/Scripts/python.exe docs/textbook/labs/lab01_first_spectrum.py
```

### 实验核心流程与观察要点

1. **构建带来源哈希的最小原子快照**：通过 `AtomicSnapshot` 定义典型 Ar I `4p → 4s` 强线（如 696.54 nm、750.39 nm、763.51 nm、811.53 nm、826.45 nm）及其 NIST 能级与爱因斯坦 $A_{ul}$ 系数，观察 `StrictModel` 如何强制校验 `source_hash` 格式与 `upper.energy_eV > lower.energy_eV` 物理约束；
2. **执行 M1 光学薄本征谱正演**：调用 `src/arspectwin/spectra/atomic.py::atomic_m1_spectrum`，在给定有效激发温度 $T_{\mathrm{exc}} = 1.0\,\mathrm{eV}$ 与总上能级柱密度下计算各线积分辐亮度 $I_{ul}$ （单位 $\mathrm{W\,m^{-2}\,sr^{-1}}$ ）与本征谱密度 $I_{\lambda}$ （单位 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ）；
3. **叠加通用光谱仪观测算子**：利用 `configs/instruments/generic_silicon_oes_v1.yaml` 对应的 SI 模型，先后对比“平坦相对响应 $R(\lambda) \equiv 1$ ”与“施加 25% 线性倾斜响应 $R(\lambda)$ ”两种情形下的像素期望计数；
4. **量化“三重耦合”带来的表观温度漂移**：直接对模拟得到的像素峰面积做朴素玻尔兹曼斜率回归，对比其反推的表观 $\hat{T} _ {\mathrm{exc}}$ 与真值 $T_{\mathrm{exc}} = 1.0\,\mathrm{eV}$ 的偏差，直观验证：
   - 仅仅引入 25% 的未标定仪器响应倾斜（完全不改变任何等离子体物理！），就足以让共享上能级分支比（696.54 nm / 826.45 nm）显著偏离理论值 $A_1 \lambda_2 / (A_2 \lambda_1)$ ，并导致未修正响应的玻尔兹曼拟合温度发生大幅系统偏移；
   - 输出明确标注 `simulation_assumption_only`，严禁将此演示结果解读为真实放电诊断。

---

## 1.7 习题与思考题

1. **（量纲与工况估算）** 一台 DCMS 腔室在氩气气压 $p = 0.6\,\mathrm{Pa}$ 、气体温度 $T_{\mathrm{g}} = 450\,\mathrm{K}$ 下运行，测得磁阱区电子密度 $n_{\mathrm{e}} = 5\times 10^{16}\,\mathrm{m^{-3}}$ 。
   - (a) 计算中性氩原子数密度 $n_{\mathrm{Ar}}$ （ $\mathrm{m^{-3}}$ ）与电离度 $\alpha_{\mathrm{ion}}$ ；
   - (b) 若切换到 HiPIMS 峰值脉冲模式，电子密度上升至 $n_{\mathrm{e}} = 3\times 10^{19}\,\mathrm{m^{-3}}$ ，同时因溅射风导致局部中性氩密度稀薄化为原来的 $40\%$ （ $T_{\mathrm{g}}$ 升至 $900\,\mathrm{K}$ ），重新估算此时的电离度，并定性说明为何 HiPIMS 峰值期必须同时引入 Ar II 离子线与连续谱模型。

2. **（物理量辨析）** 阅读 `docs/ARCHITECTURE.md` §7，解释为何 ArSpecTwin 在代码接口中严格区分 `excitation_temperature_eV`、`electron_temperature_eV` 与 `gas_temperature_K`，并且严禁将体密度 $n_u$ （ $\mathrm{m^{-3}}$ ）与柱密度 $N_u$ （ $\mathrm{m^{-2}}$ ）隐式互换。若某段代码把均匀介质厚度 $L = 0.05\,\mathrm{m}$ 遗漏了，会给模拟的光谱辐亮度带来几个数量级的误差？

3. **（三重耦合定量分析）** 考虑一对来自同一上能级 $u$ 的光学薄谱线 $\lambda_1 < \lambda_2$ ，其爱因斯坦自发辐射系数分别为 $A_1, A_2$ 。
   - (a) 证明在光学薄、各向同性条件下，二者的积分能量辐亮度之比 $I_1 / I_2$ 与上能级布居密度 $N_u$ 及温度无关，并写出能量分支比与光子分支比的精确表达式；
   - (b) 若实测光谱仪中该分支线对的计数面积比偏离理论值 $18\%$ ，列出至少三种可能的物理或仪器原因（分别对应算子 $\mathcal{K}$ 、 $\mathcal{T}$ 、 $\mathcal{O}$ ），并说明哪一种原因（或哪几种）可以通过同上能级分支比被直接排除？

4. **（认识论与门禁辨析）** 某团队开发了一套氩光谱反演程序，并在论文中写道：“我们对 500 组含噪合成光谱进行了反演测试，温度恢复平均相对误差低于 $1.5\%$ ，且全部输入文件通过了 SHA-256 哈希校验，因此本程序已通过实验验证，可用于工业腔室电子温度实时监测。”请依据本章 1.4.2 节的四类验证框架，逐条指出该表述中存在的逻辑跳跃与科学声明越界。

5. **（源码探索与设计思考）** 打开 `src/arspectwin/schemas.py` 与 `configs/instruments/generic_silicon_oes_v1.yaml`：
   - (a) 查找 `StrictModel` 的 `model_config` 设置，说明 `extra="forbid"` 与 `frozen=True` 在科研计算中分别防范哪两类静默错误；
   - (b) 为什么 `configs/instruments/generic_silicon_oes_v1.yaml` 将 `curve_out_of_bounds_policy` 设为 `"error"` 而不是默认的线性外推？如果在反演迭代中不慎请求了越界波长，静音外推会造成什么后果？

6. **（编程扩展）** 修改 [lab01_first_spectrum.py](./labs/lab01_first_spectrum.py)，在平坦响应条件下，将 811.53 nm 谱线的出射强度人为乘以均匀平板自吸收衰减因子 $(1 - \mathrm{e}^{-\tau})/\tau$ （分别取 $\tau = 0, 0.5, 1.0, 2.0, 4.0$ ），其余谱线保持光学薄（ $\tau = 0$ ）。绘制“811.53 nm 光学厚度 $\tau$ — 朴素玻尔兹曼拟合表观温度 $\hat{T} _ {\mathrm{exc}}$ ”变化曲线，定量报告在 $\tau = 2.0$ 时的温度估计相对误差。

---

## 1.8 参考文献

1. Lieberman, M. A., & Lichtenberg, A. J. (2005). *Principles of Plasma Discharges and Materials Processing* (2nd ed.). John Wiley & Sons.（低温等离子体放电物理经典教材，系统覆盖 CCP/ICP/磁控放电参数与非平衡动力学。）
2. Kunze, H.-J. (2009). *Introduction to Plasma Spectroscopy*. Springer Series on Atomic, Optical, and Plasma Physics, Vol. 56.（等离子体发射光谱学标准参考书，覆盖发射系数、自吸收、展宽与碰撞–辐射诊断。）
3. Ochkin, V. N. (2009). *Spectroscopy of Low Temperature Plasma*. Wiley-VCH.（低温非平衡等离子体光谱诊断专著，深入讨论多温度共存与非平衡布居。）
4. Rybicki, G. B., & Lightman, A. P. (1979). *Radiative Processes in Astrophysics*. John Wiley & Sons.（第 1 章给出辐射传输方程与均匀介质平板发射–吸收解析解的权威推导。）
5. Gudmundsson, J. T., Brenning, N., Lundin, D., & Helmersson, U. (2012). High power impulse magnetron sputtering discharge. *Journal of Vacuum Science & Technology A*, 30(3), 030801.（HiPIMS 放电参数、高电离度、气体稀薄化与离子化发射特征的权威综述。）
6. NIST Atomic Spectra Database (ver. 5.12), National Institute of Standards and Technology, Gaithersburg, MD. https://physics.nist.gov/asd .
7. ArSpecTwin 仓库核心规范文档：[docs/PROJECT.md](../PROJECT.md)、[docs/PHYSICS_MODELS.md](../PHYSICS_MODELS.md)、[docs/ARCHITECTURE.md](../ARCHITECTURE.md)、[AGENTS.md](../../AGENTS.md)。

---

> [← 返回教材总目录](./README.md) · [下一章：第 2 章 原子数据、SI 单位与谱坐标 →](./ch02_atomic_data_and_coordinates.md)
