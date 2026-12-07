# ArSpecTwin 整体结构与实现说明书

**项目负责人学习与核查版 · 2026-10-29 · Asia/Shanghai · 文档版本 1.0**  
[English](project_structure_manual_20261029.en.md) · [本次核查数据](../assets/project_structure_manual_20261029/artifact_checks.json) · [文件身份清单](../assets/project_structure_manual_20261029/inventory.json)

本项目已经能够从指定的中性氩动力学模型生成有来源记录的光谱，并研究温度、电子密度和共振逃逸因子如何影响亮度与谱形。它目前是**条件明确的科研原型**：计算链与数据管理已有较完整实现，但不能据此称为完整放电模型、任意条件的温度诊断器或已获得实测精度认证的软件。

阅读时请始终区分四件事：**实现存在、计算或测试证据存在、物理适用性成立、人工批准完成**。例如，一个来源哈希全部正确的截面文件，仍可能具有不适用的能量约定；一个数值残差极小的 CR 解，仍可能缺少对目标放电重要的过程。

## 阅读导航

1. [项目目标与全局地图](#s1)
2. [物理模型及适用范围](#s2)
3. [数据来源、处理与可信度](#s3)
4. [软件目录与模块结构](#s4)
5. [跟踪一次真实计算](#s5)
6. [已有研究分析与结果解读](#s6)
7. [安装、运行与使用](#s7)
8. [测试、调试与科研验证](#s8)
9. [版本、结果与项目管理](#s9)
10. [当前进度、问题与后续路线](#s10)
11. [检查清单与学习路线](#s11)
12. [附录：符号、术语、证据与参考资料](#appendix)

建议第一次读第 1、2、5、6 章，建立“物理量怎样成为光谱”的认识；第二次读第 4、7、8、9 章，对照源码和文件操作；项目检查时重点读第 3、10、11 章。

### 核查范围与快照

- 本次读取全局工程协作指令、[中英文工程计划](../../tasks/engineering_audit_20261023.md)、[英文计划](../../tasks/engineering_audit_20261023.en.md)、[进度](../progress.md)、[中文日志](execution_log.zh.md)、[英文日志](execution_log.en.md)、当前入口、代表性实现及测试。仓库内其他测试夹具中的 `AGENTS.md` 不作为本项目根指令。
- 包元数据为 `arspectwin 0.1.0`，Python 要求 `>=3.12,<3.14`。[pyproject.toml](../../pyproject.toml)
- 本次 `git rev-parse --verify HEAD` 未得到提交；`git ls-files` 为 0。**没有可引用的 Git 提交号**，本说明使用日期及文件 SHA-256 清单定位工作区；不能用“工作区干净”描述它。
- 文件清点为 `src` 中 371 个 Python 文件、`workflows` 中 172 个、`tests` 中 309 个。这是文件数，不是测试用例数，也不是全部逐行审查数量。
- 深入核查范围为现行非整数温度正演链、相关谱距和参数分析、参数化平台接入、两个保存产物的来源及一个 CR 矩阵重建。M1、学习算法和实验接口以代表性模块及历史证据为界。
- 本次未新增截面平均、CR 求解、光谱传播或参数拟合，未启动完整平台，未运行全库测试、CI 或安装包验收。新检查与历史测试在第 8 章分别列出。

<a id="s1"></a>
## 1. 项目目标与全局地图

本章回答：项目究竟要解决什么问题，为什么不仅要画一条光谱。

OES（optical emission spectroscopy，光学发射光谱）直接测量的是经过仪器影响后的光信号。电子温度、电子密度和激发态布居是对光信号进行物理解释时涉及的量，不能直接把峰高当作温度。ArSpecTwin 把这一解释过程分成三个层次：

| 层次 | 核心问题 | 当前可观察产物 |
|---|---|---|
| 正演 | 给定模型和参数，预计观测到什么？ | 布居、谱线辐亮度、本征谱、像素期望计数 |
| 分析与反演 | 不同参数是否产生可区分的观测？ | 库检索排序、局部拟合、SSE 剖面、谱形差和机制账本 |
| 平台与证据 | 如何操作、复现并查明来源？ | 配置表单、任务记录、注册下载、清单、双语报告 |

```mermaid
flowchart LR
  D["原子与碰撞来源"] --> K["速率与 CR 布居"]
  K --> S["谱线与本征谱"] --> I["仪器与像素计数"]
  I --> A["参数比较与反演研究"] --> E["结果解释与证据"]
  U["用户配置和平台"] --> K
  E --> U
  X["后续独立观测评价"] -.-> A
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class D,K,S,I,U,E done;
  class A partial;
  class X planned;
```

图 1：实线表示当前数据或调用关系；虚线表示后续连接。蓝色为已有实现，黄色为已有部分研究证据但能力仍有限，灰色为计划内容。以下流程图沿用同一色义；颜色不代表科学批准。

**使用情景。**你希望知道“把电子密度提高一倍，光谱是否也简单提高一倍”。先固定 Te、两个 β 和仪器，比较单因素条件；再允许 β 同时变化，检查它们是否补偿密度的影响。平台负责操作和取数，CR 模型负责求布居，谱距负责量化差异。只有单因素、联合条件和仪器定义都清楚，这个问题才有可解释的答案。

### 1.1 M0、M1 与 M2 不应混为一套模型

| 路径 | 布居从哪里来 | 参数的含义 | 适合用途 |
|---|---|---|---|
| M0 | 直接给上能级柱密度 | 发光粒子沿视线积分 | 辐射公式、单位和面积基准 |
| M1 | 选定上能级集合内的有效 Boltzmann 分配 | 有效激发温度、总选定上能级柱密度 | 仪器/拟合/学习算法的可控基线 |
| M2 早期外部速率路径 | 外部速率表和约化拓扑 | E/N、ne、外部有效弛豫 | 外部数据导入与接口研究 |
| M2 当前 Maxwell 路径 | 指定 Te 的碰撞速率与约化 CR | Maxwell 能量尺度 Te、ne、两 β | 当前温度/密度/补偿与机制主线 |

M1 的 `excitation_temperature_eV` **不是** M2 的电子温度。M1 的上能级集合归一化也不是全部中性氩的配分函数。对应实现：[atomic_m1_line_radiance](../../src/arspectwin/spectra/atomic.py)。

具体地，选定不同上能级的集合 S 后，M1 使用

$$p_u=\frac{g_u e^{-E_u/\Theta_{\rm exc}}}{\sum_{j\in S}g_j e^{-E_j/\Theta_{\rm exc}}},\qquad N_u=N_Sp_u.$$

Θexc 为以 eV 输入的有效激发能量尺度，NS 是选定集合的总柱密度（m⁻²）。同一上能级的不同支路共享 Nu；改变选线集合会改变 NS 的定义。M0 直接提供 Nu，省去这一步；M2 则由速率网络求 f，再用 nArL 转为柱密度。

<a id="s2"></a>
## 2. 物理模型及其适用范围

本章回答：每一步采用什么方程，代码中的数字分别是什么物理量。

### 2.1 能级、标识与过程清单

当前代表性 Maxwell 网络有 1 个基态、4 个 4s 态、10 个 4p 态，共 15 态。`1s2`、`1s4` 等为氩光谱的 Paschen 标记，不能按字面解释为主量子数为 1 的电子轨道。程序内部使用稳定 `level_id`，展示名称通过映射关联，避免只凭波长或近似能量连接不同数据表。

```mermaid
flowchart BT
  G["基态：1 态"] -->|"电子激发 / 退激发"| S["4s：4 态"]
  G -->|"电子激发 / 退激发"| P["4p：10 态"]
  S -->|"34 对逐级通道"| P
  P -->|"29 条光学辐射支路"| S
  S -->|"两个共振态的 beta A 返回"| G
  S --- M["4s 内 6 对混合"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class G,S,P,M done;
```

图 2：网络示意，不按能量比例绘制。注明“激发/退激发”的箭头表示成对过程；图没有逐条画出 139 条边。4s 中包含两个亚稳态和两个共振态；两 β 只作用于共振态返回基态的指定辐射率。

从代表算例 `processes.csv` 本次计数得到：

| 过程 | 有向过程数 | 构造方式 |
|---|---:|---|
| 基态 ↔ 4s | 8 | 4 个上行平均率及详细平衡逆率 |
| 基态 ↔ 4p | 20 | 10 个上行平均率及详细平衡逆率 |
| 4p → 4s 光学辐射 | 29 | 原子 A 值 |
| 共振 4s → 基态 | 2 | 外部指定 β × A |
| 4s ↔ 4p 逐级碰撞 | 68 | 34 对正逆率 |
| 4s 内混合 | 12 | 6 对正逆率 |
| **合计** | **139** | 108 个电子碰撞过程和 31 个辐射相关过程 |

4×10=40 是可能的 4s–4p 配对数，当前使用 34 个上行通道，不是完整 40 对。29 条光学线与 34 对碰撞通道也不是一一对应的计数。核对入口：[assemble_temperature_node](../../src/arspectwin/kinetics/temperature_node.py)、[本次计数](../assets/project_structure_manual_20261029/artifact_checks.json)。

### 2.2 从电子能量分布到速率系数

令电子能量 E 和温度能量尺度 Te 均以 eV 表示。当前 Maxwell 能量概率密度为

$$
P(E;T_e)=\frac{2}{\sqrt{\pi}}\frac{\sqrt E}{T_e^{3/2}}e^{-E/T_e},\qquad
\int_0^\infty P(E;T_e)\,dE=1.
$$

P 的单位为 eV⁻¹；Te 不是 K，也不是由 E/N 自动换算的量。若改用 K，指数和能量尺度必须含 Boltzmann 常数。平均电子能量在这个指定分布下为 3Te/2，不能把表中的“平均能量”直接当作 Te。

给定激发截面 σ(E)，平均速率系数为

$$
k_{ij}(T_e)=\int_{E_{\rm th}}^\infty \sigma_{ij}(E)
\sqrt{\frac{2eE}{m_e}}P(E;T_e)\,dE.
$$

e 是每 eV 对应的焦耳换算因子，mₑ 为电子质量。量纲为 m²×m/s×eV⁻¹×eV=m³/s。实际代码只积分有数据覆盖的能量区间，不能把公式上限 ∞ 当成已知无限能量截面。

- 基态路径：[maxwellian_reference / average_excitation_rate](../../src/arspectwin/kinetics/electron_average.py)。分布不因有限上限而偷偷重新归一化；截面与分布按插值区间积分，采用变量替换及四点 Gauss–Legendre 求积。
- 激发态路径：[average_ngfsrdw_maxwellian](../../src/arspectwin/kinetics/ngfsrdw_stepwise.py)。对分段线性截面逐段积分，先缩放截面，防止极小 m² 数值被绝对积分容差吞没。
- 缺少阈值至首样本区间时拒绝全速率计算；高能未覆盖概率检查不是“漏失速率误差已小于相同数值”的证明。
- [BOLSIG+ 官方说明](https://www.bolsig.laplace.univ-tlse.fr/)描述的是通过电子 Boltzmann 方程由碰撞数据得到 EEDF 和速率的另一条路线。本项目当前配置式节点直接选用指定 Maxwell Te 的速率，没有在提交时调用该外部求解器。

### 2.3 阈值政策为何能改变光谱

`zero_onset`：去掉阈值及以下样本，在阈值插入 σ=0，再连接以上样本。  
`clipped_table`：保留原表在阈值处的插值值，对阈值及以上部分积分。

两者都不允许填补一个本来缺失的阈值区间，也不自动校正不同数据库之间的能量零点。低 Te 下，Maxwell 权重对低能段较敏感，因此近阈值表示差异会传到 k、布居和谱形。政策对照是在考察一项建模选择，不是把两条结果包成可信区间。

**一个审查问题：**若只有高能截面，是否可以补零后算出总速率？当前主链的回答是否定的；可以单独报告有覆盖区间的贡献，但总速率应保持未知，除非补全方案获得物理依据。

### 2.4 详细平衡、电子密度与一阶率

在指定 Maxwell 分布和匹配能级统计权重下，逆向系数采用

$$
k_{ji}=k_{ij}\frac{g_i}{g_j}\exp\left(\frac{E_j-E_i}{T_e}\right).
$$

g 是统计权重；这是由假设推得的成对逆率，不是独立测量。代码使用对数形式减少溢出风险，并拒绝非正或非有限结果。[maxwellian_deexcitation_coefficient](../../src/arspectwin/kinetics/maxwellian_network.py)

CR 矩阵使用的是一阶率：

$$r_{ij}=n_e k_{ij}\quad[\mathrm{s}^{-1}].$$

例如 k=10⁻¹⁴ m³/s、ne=10¹⁶ m⁻³ 时，r=100 s⁻¹。这个例子用于量纲说明，不是本项目某条实际过程的数据。供体通量为 rᵢⱼ fᵢ（归一化体系）或 rᵢⱼ nᵢ（密度体系）；不能在已乘 ne 的 r 上再乘一次 ne。

### 2.5 CR 矩阵怎样求稳态

碰撞—辐射模型（collisional-radiative model, CR）把各状态之间的输入、输出相加。代码约定布居是列向量：

$$\frac{d\boldsymbol n}{dt}=M\boldsymbol n+\boldsymbol s.$$

对 i→j，Mⱼᵢ 加 r，Mᵢᵢ 减 r；闭合中性网络列和应为零。当前代表性研究用零外部源并求归一化分数：

$$M\boldsymbol f=0,\qquad\sum_i f_i=1,\qquad f_i\ge0.$$

核心实现的两行是：

```python
matrix[source_index, source_index] -= process.rate_s
matrix[target_index, source_index] += process.rate_s
```

[assemble_rate_matrix / solve_population](../../src/arspectwin/kinetics/system.py)检查状态、过程 ID、非负有限速率和秩。加一个归一化约束要求原矩阵秩为 N−1；通过 QR 选出依赖方程后替换，做行尺度平衡，再用线性求解器求解。显著负布居拒绝，容差内的微小负值裁到零；它不是无条件修补任意坏解。

一个容易误读的命名：`PopulationSolution.population_m3` 是通用求解器字段，但本链传入 `PopulationConstraint(1.0)`，因此返回数值在本链中被解释为**无量纲分数**。真正 nᵢ=nAr fᵢ 在谱线缩放阶段得到。阅读函数时必须同时看调用方，而不能仅凭字段后缀判断单位。

### 2.6 两个 β 代表什么

β₁ₛ₄、β₁ₛ₂ 是外部指定的无量纲逃逸因子，代码以 βA 改写对应共振返回过程。[add_resonance_losses](../../src/arspectwin/kinetics/resonance_4s.py)

β 降低会减慢这一条返回通道，并可能通过布居耦合影响其他谱线。β 不在这里由压力、容器尺寸或光学深度自动计算；代码也没有求解吸收—发射的空间辐射输运。两 β 的可调性因此是一项条件建模自由度，不代表它们都能从光谱独立恢复。β=0 在直接节点接口允许，是单独的数学边界；采用 log₁₀β 的优化路径不能取零。

### 2.7 从布居到谱线与本征谱

对光学薄、均匀、各向同性的观察支路，当前实现为

$$
I_{ul}=\frac{n_{\rm Ar}L f_u A_{ul}\Delta E_{ul}}{4\pi},\qquad
\Delta E_{ul}=(E_u-E_l)e.
$$

I 是整线辐亮度，单位 W m⁻² sr⁻¹；nAr 为模型中性氩密度，L 为视线长度。NIST 给出的光学薄均匀源关系为这一映射提供依据，但不证明本项目所选放电满足其条件。[NIST 发射强度](https://physics.nist.gov/Pubs/AtSpec/node17.html)

当前 [M2 谱线适配器](../../src/arspectwin/simulate/m2_population_spectrum.py)用能级差计算光子能量，线中心坐标则保留原子快照的空气或真空约定。空气波长不能未经折射率处理直接当真空波长代入 hc/λ；该适配器要求原子与仪器介质一致，**不自动转换不匹配的数据**。早期 M1 经 `line_radiance` 使用波长计算光子能量，若以后做跨路径高精度对照，应单独核对这一实现差异，不能默认两者完全同构。

本征谱是归一化线形的叠加：

$$I_\lambda(\lambda)=\sum_{ul}I_{ul}V(\lambda-\lambda_{ul};\sigma,\gamma).$$

σ 为高斯标准差，γ 为洛伦兹半高半宽；V 的积分为 1，单位 m⁻¹，因此 Iλ 的单位多出 m⁻¹。Voigt 是高斯与洛伦兹线形卷积，定义见 [SciPy 官方文档](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.voigt_profile.html)。本项目的本征线宽为显式输入，当前代表例 σ=0.02 nm、γ=0；没有据此自动计算气体温度或 Stark 电子密度。[NIST 线宽背景](https://physics.nist.gov/Pubs/AtSpec/node20.html)

[checked 适配器](../../src/arspectwin/simulate/m2_population_spectrum_checked.py)逐条检查有限网格上的面积，连零布居分支也检查，避免正负误差在总谱内抵消。面积检查通过不等于整条线形的误差均已受控。

### 2.8 仪器如何把谱密度变成计数

```mermaid
flowchart LR
  A["整线辐亮度"] --> B["归一化本征线形"] --> C["乘响应 R"]
  C --> D["仪器线扩散 K"] --> E["像素边界积分"]
  E --> F["曝光与换算加暗信号"] --> G["线性期望计数"]
  G --> H["可选随机采样与电子学"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D,E,F,G,H done;
```

图 3：仪器顺序与 [simulate_general_spectrometer](../../src/arspectwin/instrument/general.py)一致。当前研究保存 G；H 的实现存在，但不能因此声称每个保存例都抽取了随机噪声。

$$
\mu_p=tC\int_{\lambda_{p,-}}^{\lambda_{p,+}}
\int K(\lambda\mid\lambda')R(\lambda')I_\lambda(\lambda')\,d\lambda' d\lambda+tD.
$$

R 为相对响应，K 为按输入波长变化的伪 Voigt 仪器线扩散函数（ILSF），C 为有效计数换算系数，t 为曝光，D 为暗计数率。代码先乘响应再展宽；像素通过边界积分，不是只取中心点的谱密度。详见 [general.py](../../src/arspectwin/instrument/general.py) 中的 `variable_pseudo_voigt_ilsf` 和 [lines.py](../../src/arspectwin/spectra/lines.py) 中的 `integrate_pixels`。

通用层支持 Poisson 计数噪声、Gaussian 读出噪声、宇宙线事件、满阱饱和、非线性、ADC 量化和坏像素。无 `rng` 时不抽随机噪声，但 `counts` 仍可经过确定性电子学；`expected_linear_counts` 则是这些电子学变换前的线性期望。当前配置式结果保存后者，不能把它称为 ADC 输出。

### 2.9 明确未闭合的物理

当前代表链没有自洽求解电场/EEDF、离子电荷平衡、完整电离复合、空间输运、壁损、全部重粒子猝灭、分子带或连续辐射。通用数值结构可表达源和损失，不等于这些物理机制已经接入当前 139 过程。观察线按薄光学条件合成，两共振返回率用 β 表示，不能据此宣称完成全谱自吸收模型。

<a id="s3"></a>
## 3. 数据来源、处理与可信度

本章回答：输入数字来自哪里，哪些检查能支持使用，哪些还需科学判断。

```mermaid
flowchart LR
  R["原始文件和使用记录"] --> M["状态映射 / 单位 / 阈值"]
  M --> K["已保存平均速率"] --> C["条件 CR 与光谱"]
  C --> P["分析与展示"]
  M --> Q["隔离候选及缺项"]
  Q -.-> H["独立物理审查"]
  H -.-> K
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  class R,M,K,C,P done;
  class Q,H partial;
```

图 4：候选数据不能绕过映射与审查直接进入默认链。当前条件研究的 `unreviewed` 标签需要保留，机器核验不会把它改成 approved。

| 数据项 | 来源与本地定位 | 单位与处理 | 使用位置 / 状态 / 限制 |
|---|---|---|---|
| 能级、光学跃迁、A | NIST 原始导出；[29 线候选快照](../../reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml) | eV、nm、s⁻¹；稳定 ID、上下能级绑定 | 原子加载与谱线生成；候选快照不等于正式科学批准 |
| 共振返回 A | 本地 NIST 原始导出，经 `extract_resonance_snapshot` 选取 | s⁻¹，关联两个共振态 | `resonance_4s.py`；β 另行指定 |
| 基态激发截面与平均率 | [电子参考产物目录](../../reports/m2_electron_reference_20261021_v0.1.0)的来源记录 | 截面 m²、能量 eV、k 为 m³/s | 14 个上行通道；精确 Te 复用，不在配置运行时重平均 |
| 逐级与混合率 | NGFSRDW/LXCat 来源映射，经 [速率记录选择](../../src/arspectwin/kinetics/temperature_rate_bundle.py) | 34+6 个上行记录，每政策对应逆向率 | 来源和政策必须匹配；不是全 40 个逐级通道 |
| Te=2.5 速率 | [rates.json](../../reports/m2_te2p5_forward_20261025_v0.1.1/rates.json) | 94 条成对记录，14 共享基态 + 两政策各 40 | 精确节点保存，不是插值生成的新 Te |
| Te=2.25/2.75 速率 | [rates.json](../../reports/m2_local_temperature_nodes_20261026_v0.1.1/rates.json) | 188 条记录 | 与中心产物分开登记；状态 ID 从已验证中心记录取 |
| 仪器、nAr、L | [代表请求快照](../../reports/m2_joint_condition_20261028_v0.1.1/joint/request.snapshot.json) | SI 与显式 nm 配置 | `simulation_assumption_only=true`，不是装置标定 |
| BSR 62339 候选 | [取得记录](../m2/m2_bsr_acquisition.zh.md)、[能量核对](../m2/m2_bsr_energy_alignment.zh.md) | 原始表能量/截面，本地隔离 | 与本地能隙存在差异，未进入当前 139 过程 |
| 观测与标定接口 | [ExperimentalObservation](../../src/arspectwin/experiment/observation.py) | 原计数、暗计数、波长、ILSF、响应及掩码 | 数据合同已实现，本次不评价具体实验数据 |

### 3.1 数据层不能混用

`data/raw` 保存原始来源，`configs` 保存明确假设，`reports` 保存版本化计算与核验，`docs` 解释结果。原始截面不是速率表；速率表不是 CR 布居；谱线辐亮度不是像素计数。每次转换均应保留前一层的身份和所用选择。

**未知 ≠ 0。**未知 A 值或完整 k 不得被空值转零掩盖；“文献称很弱”不等于精确零。`zero_onset` 中阈值端点的零是一项明示政策，不是允许把缺失整段截面填零的通行规则。

### 3.2 复用已完成计算的条件

复用要同时核对：完成状态、错误字段、清单内容摘要、输出文件集合及字节摘要、来源绑定、请求坐标、能级/谱线顺序、仪器合同和阈值政策。相同目录名或相同 Te 都不足以证明是同一条件。

[SavedTemperatureNodes](../../src/arspectwin/platform/m2_saved_nodes.py)登记中心与邻节点；[verified_result](../../src/arspectwin/platform/m2_configured_jobs.py)检查配置式结果；[checked_parent](../../workflows/build_m2_te2p5_holdout.py)检查父产物及来源。来源 SHA-256 只能证明所引用字节一致，不能证明截面准确、模型完整或使用权充分。

### 3.3 科研许可与人工审批

[ADR-0007](../decisions/ADR-0007-physical-input-human-review-boundary.md)把机器检查与人工物理批准分离。当前条件研究产物中 `human_review_granted=false`、`default_promoted=false` 与“能生成光谱”不矛盾。早期 ADR 中关于缺失逐级来源的描述属于当时正式准入路径；后来引入 34 通道的条件研究不能反推早期门槛已自动通过。

用户曾同意仅科研用途接受 LXCat 下载条款；这不构成能量平移或默认物理数据批准。本次条款页面抓取超时，未重新确认其当前内容。按本地记录继续不再分发贡献者原始数组，引用数据集及原作者；详见[已有取得说明](../m2/m2_bsr_acquisition.zh.md)和[条款入口](https://us.lxcat.net/instructions/how_reference.php)。

<a id="s4"></a>
## 4. 软件目录与模块结构

本章回答：从哪里开始读代码，哪些文件是通用能力，哪些是一次研究的编排。

```text
项目根目录/
├─ pyproject.toml                 包、依赖与检查配置
├─ Start-ArSpecTwin-Configured.ps1 当前参数化平台入口
├─ src/arspectwin/
│  ├─ schemas.py / atomic/        数据合同与原子快照
│  ├─ kinetics/                  速率、网络与布居求解
│  ├─ spectra/ / instrument/      辐射线形与探测器
│  ├─ simulate/                  正演合同、组合与保存
│  ├─ infer/ / identifiability/   拟合、谱距与诊断
│  ├─ learn/ / datasets/          学习基线和数据划分
│  ├─ experiment/ / review/       观测与人工审查
│  ├─ gates/                     既有就绪性检查
│  └─ platform/                  本机服务、页面和任务
├─ workflows/                    可复现研究与服务编排入口
├─ configs/                      模型、仪器、研究条件
├─ tests/                        软件与来源集成测试
├─ data/raw/                     受约束的本地原始数据
├─ reports/ / outputs/           历史产物、结果和证据
├─ migrations/                   迁移记录和归档
├─ tasks/                        原研究计划与后续工程记录
└─ docs/                         使用、物理、决策与日志
```

```mermaid
flowchart TD
  U["入口 / 工作流"] --> V["配置与来源准入"]
  V --> K["kinetics"] --> S["simulate + spectra"] --> I["instrument"]
  I --> R["结果文件"] --> A["infer + identifiability"]
  R --> P["platform 读取与下载"]
  P --> J["任务队列"] --> U
  D["atomic + schemas"] --> K
  D --> S
  R --> L["datasets + learn"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class U,V,K,S,I,R,A,P,J,D,L done;
```

图 5：概念依赖图，箭头表示调用或数据交付，不是声称所有目录都严格单向依赖。例如保存节点读取器位于 platform，却被当前正演工作流用作科学产物准入；此位置耦合值得认识，但本次不移动它。

### 4.1 关键模块的输入—处理—输出

| 模块 / 关键标识 | 输入 → 处理 → 输出 | 上下游及限制 |
|---|---|---|
| [schemas.py](../../src/arspectwin/schemas.py) / `StrictModel` | 字典 → Pydantic 字段/额外项校验 → 类型化对象 | 原子、配置与记录共同合同；类型正确不是物理正确 |
| [atomic/io.py](../../src/arspectwin/atomic/io.py) / `load_atomic_snapshot` | YAML → 快照与来源加载 → 原子对象 | 给动力学和谱线层使用 |
| [temperature_rate_bundle.py](../../src/arspectwin/kinetics/temperature_rate_bundle.py) / `select_rate_records` | 记录、精确 Te、政策 → 检查选择 → 14/34/6 组率 | 没有任意 Te 插值承诺 |
| [temperature_node.py](../../src/arspectwin/kinetics/temperature_node.py) / `assemble_temperature_node` | 原子、率、ne、β → 组合网络 → 139 过程与矩阵 | 此层不重新平均、不求布居 |
| [system.py](../../src/arspectwin/kinetics/system.py) / `solve_population` | 矩阵、源、约束 → 稳态线性求解 → 布居与诊断 | 通用求解器；本例由调用方解释为分数 |
| [m2_population_spectrum_checked.py](../../src/arspectwin/simulate/m2_population_spectrum_checked.py) | 布居与谱配置 → 各支路面积检查、调用原适配器 → 谱与观测 | 承接冻结版本，不改旧源码 |
| [general.py](../../src/arspectwin/instrument/general.py) / `simulate_general_spectrometer` | 源谱与仪器 → 响应/ILSF/像素/电子学 → 观测对象 | 通用仪器结构；实例参数是条件假设 |
| [noninteger_node.py](../../src/arspectwin/simulate/noninteger_node.py) | 六字段请求 → 参数域与精确温度检查 → 配置式网络 | 仅 2.25/2.5/2.75 eV |
| [run_m2_noninteger_node.py](../../workflows/run_m2_noninteger_node.py) / `run` | 配置文件、新目录 → 准入/一次求解/正演/保存 → 10 文件加清单 | 面向项目工作区，不是独立可分发求解 API |
| [deterministic_spectrum_distance.py](../../src/arspectwin/identifiability/deterministic_spectrum_distance.py) | 两条保存谱 → 扣暗、可选亮度投影 → SSE 与相对距 | 不拟合物理参数，不插值 |
| [m2_continuous_refinement.py](../../src/arspectwin/infer/m2_continuous_refinement.py) | 固定 Te、观测与起点 → 有界局部优化 → 最佳访问点、状态 | 保留优化失败；无全局保证 |
| [m2_configured_jobs.py](../../src/arspectwin/platform/m2_configured_jobs.py) | 网页请求 → 单工作线程、子进程、来源检查 → 状态和注册下载 | 不自动重试；重启不自动导入旧任务列表 |
| [m2_configured_integration.py](../../src/arspectwin/platform/m2_configured_integration.py) | 原始路由 → 明确校验/响应归属 → 完整平台处理器 | 修复层，必须保留原命名空间 |

### 4.2 通用代码与研究编排的分界

`solve_population`、线形与仪器运算是可复用核心；`build_m2_joint_condition.py` 是固定研究问题的编排器，登记父产物、运行或复用一个条件，再形成对照。`reports/.../verify.py` 通常是当时一次核验的脚本，不宜无检查直接重跑：某些脚本会写回自己的证据文件。

当前工作流从 `learn.m1_frozen_predictor` 导入 `digest`、`pin`、`merge_sources`，从 `platform.m1_native_jobs` 导入 JSON 保存工具。这能避免复制，但使通用来源工具借居于具体 M1 功能文件；后续若真需整理，应按职责迁移到明确的新版本，并保留旧快照，而不是继续增加包装层。

### 4.3 平台结构与历史入口

当前推荐 [Start-ArSpecTwin-Configured.ps1](../../scripts/legacy/Start-ArSpecTwin-Configured.ps1) → [serve_m2_configured_integrated](../../workflows/serve_m2_configured_integrated.py) → `IntegratedConfiguredRuntime`。它保留 Hub、模拟、预测三个本机服务，叠加保存节点、比较、残差、机制、混合与配置任务页面。

运行时继承跨越 `M2PlatformRuntime → Compatible → Parallel → Comparison → Inversion → Retrieval → History → Mechanism → Mixing → Node → NodeComparison → PixelResidual → Configured → IntegratedConfigured`。这是从源码 AST 读取的类关系简称，不表示每一层都是独立进程。各层具体文件列于[清点记录](../assets/project_structure_manual_20261029/inventory.json)。

这种按功能逐层承接可以保护冻结结果，但增加方法名覆盖风险。W4 已出现旧令牌被新 `m2_allowed` 拦截及 `m2_reply` 遮挡旧响应的问题；新集成层按原始请求命名空间路由解决。旧 `serve_m2_configured`、Research-Demo 及其他启动器保留历史用途，不应全部当成同等推荐入口。[集成说明](configured_startup.zh.md)

### 4.4 学习模型与实验接口的位置

`learn` 中已有 M1 ridge（岭回归）基线、特征、冻结预测与重放。其 `RidgeModel.features` 包含计数率变换、缺失填充、掩码和曝光信息，变换参数由训练集确定。不能把文件名中的 learn 理解为“神经网络已经完成”，也不能把 M1 合成目标的回归误差解释为 M2 电子温度精度。[m1_ridge.py](../../src/arspectwin/learn/m1_ridge.py)

`fit_ridge` 对中心化、缩放后的训练特征 X 和目标 Y 求系数 Z：

$$\min_Z\ \|XZ-Y\|_F^2+\alpha\|Z\|_F^2.$$

α 是正则化强度；居中处理得到的截距不受惩罚。实现使用较小的对偶矩阵求解，不需要深度学习框架。训练集决定预处理，验证集选择 α，冻结分组与独立评价防止同一物理条件的信息跨集合泄漏；具体划分仍要检查对应数据集清单。这与 M2 的有限物理库检索、局部 CR 拟合是不同推断路径。

`ExperimentalObservation` 明确保存 counts、dark_counts、wavelength、响应、ILSF、不确定度和掩码，以及人工审查与文件身份；它不是只收一列波长和一列强度的无约束 CSV 接口。本次只核查合同，不进行新观测导入。

<a id="s5"></a>
## 5. 跟踪一次真实计算

本章回答：怎样把目录里的配置、函数和结果连接成一条可读的链。

### 5.1 选择哪个算例

使用 [联合工况 v0.1.1](../../reports/m2_joint_condition_20261028_v0.1.1/results.zh.md)。它引用有效 `joint/` 子结果；本次重新检查外层 426 个来源绑定、20 个输出，以及案例库的 402 个来源、5 个输出。不是重新计算这些光谱。

```json
{
  "schema_version": "1.0.0",
  "temperature_eV": 2.5,
  "electron_density_m3": 2e16,
  "beta_1s4": 0.02,
  "beta_1s2": 0.2,
  "onset_policy": "zero_onset"
}
```

| 固定条件 | 实际值 | 解释 |
|---|---:|---|
| nAr / L | 10²¹ m⁻³ / 0.01 m | 柱密度缩放假设 |
| 源谱 | 640–1200 nm，步长 0.002 nm | 280001 点，包含探测窗外支路 |
| 探测器 | 空气波长 650–1100 nm，8192 像素 | 像素宽约 0.05493 nm |
| 本征线宽 | σ=0.02 nm，γ=0 | 输入宽度，未推导气体温度 |
| 仪器 | Gaussian FWHM=0.1 nm，平坦响应 1 | 与本征 σ 不是同一个宽度 |
| 曝光 / 暗率 | 0.1 s / 0.2 counts/s | 共同暗期望约 0.02 counts/pixel |
| 换算 / 电子学 | C=10⁶ counts·m²·sr/J；满阱 65535；16 bit | 条件尺度，不是绝对标定 |
| 读出噪声 | 参数为 3 counts，但没有 rng | 本例未抽取随机读出噪声 |

### 5.2 从请求到文件

```mermaid
sequenceDiagram
  participant U as 请求
  participant W as run_m2_noninteger_node
  participant N as SavedTemperatureNodes
  participant K as kinetics
  participant S as spectrum+instrument
  participant F as 新产物目录
  U->>W: 配置 JSON / 新输出目录
  W->>N: 核验父产物、来源与精确 Te
  N-->>W: 已有率与谱配置
  W->>K: 组装 139 过程
  K-->>W: 15x15 矩阵
  W->>K: 归一化稳态求解
  K-->>W: 15 个布居分数
  W->>S: 布居、29 线与仪器合同
  S-->>W: 本征谱 / 8192 像素期望
  W->>F: CSV、NPZ、诊断、图与双语结果
  W->>N: 再核对来源
  W->>F: completed 或 failed 清单
```

图 6：普通配置式运行的时序。JC 最终版通过已验证子结果复制恢复，因此“最终外层构建”不再执行中间求解步骤；全阶段仍曾执行一次真实 CR 和一次正演。

| 步骤 | 实际代码 | 数据及失败边界 |
|---|---|---|
| 1 请求验证 | `NonintegerNodeConfig.model_validate` | 限定温度节点、ne∈[10¹⁵,10¹⁷]、β∈[0,1]，拒绝额外/非有限项 |
| 2 来源准入 | `SavedTemperatureNodes` | 选中心或邻节点；来源漂移拒绝，不降级继续 |
| 3 精确选率 | `select_rate_records` | 选 14/34/6；缺失或政策不符拒绝 |
| 4 组装 | `assemble_configured_node` | 传 ne 与两个稳定共振 ID 的 β，不重复积分 |
| 5 求解 | `solve_population(..., PopulationConstraint(1.0))` | 输出分数和残差；奇异性、负值按既有规则检查 |
| 6 发射 | checked → 原谱适配器 | 29 个 Iul，要求覆盖全部线中心；1148.8109 nm 支路在源谱中但窗外 |
| 7 仪器 | `simulate_general_spectrometer` | 280001 源点转 8192 像素，不生成随机抽样 |
| 8 保存 | `run` 的 CSV/NPZ/图/JSON | 新目录，拒绝覆盖及进入冻结父目录；保存运行状态和错误 |
| 9 分析 | `build_m2_joint_condition` | 与同条件基线、单因素和双因素结果比较，非第二套物理求解器 |

### 5.3 输出文件怎样看

| 文件 | 内容和维度 | 适合检查什么 |
|---|---|---|
| `request.snapshot.json` | 配置、父产物、共振 ID、完整谱合同 | 是否真的只改了目标参数 |
| `processes.csv` | 139 行有向过程及 s⁻¹ 率 | 有没有漏乘/重复乘 ne，哪条 β 返回改变 |
| `population.csv` | 15 行分数 | 非负、总和、主供体如何变化 |
| `lines.csv` | 29 行波长与 W m⁻² sr⁻¹ | 支路/上能级对应，而非只看峰高 |
| `spectra.npz` | M(15,15)、f(15)、I(29)、源谱(280001)、像素(8192) | 从数组独立核对矩阵和图 |
| `diagnostics.json` | 残差、列守恒、支路面积、峰值 | 数值自洽性，不是物理误差条 |
| `simulation.png/svg` | 保存基线与配置谱 | 快速查看变化，不能替代原始数组 |
| `results.zh.md/en.md` | 简要说明 | 研究记录阅读入口 |
| `configured-node.manifest.json` | 状态、来源、输出摘要、执行计数 | 结果是否完整且来源仍匹配 |

外层额外保存 `metrics.csv`、`line-comparison.csv`、`population-comparison.csv`、`summary.json` 和耦合图。文件名中的两份 results 语言不同，不代表两次求解。

![已保存联合条件光谱](../../reports/m2_joint_condition_20261028_v0.1.1/joint/simulation.png)

图 7：原产物复用，未重新作图或求解。纵轴为线性期望计数；平坦响应和收光换算均为假设。

### 5.4 本次独立检查的结果

本次从 139 行过程逐项累加，重建矩阵与保存数组逐元素完全一致；布居和为 1.0000000000000002，最小分数约 9.81582×10⁻¹⁰，峰值 1588.3248398666 counts/pixel。[核验 JSON](../assets/project_structure_manual_20261029/artifact_checks.json)

保存诊断记录相对布居残差 3.57267×10⁻²⁴、相对列守恒残差 3.49898×10⁻¹⁷、最大支路面积差 1.33227×10⁻¹⁵。本次读取并报告这些历史诊断，没有重跑求解器来产生新的同类诊断。很小的浮点残差说明该方程组被良好求解，不说明方程组已经包含所有重要物理。

<a id="s6"></a>
## 6. 已有研究分析与结果解读

本章回答：比较光谱到底在比较什么，结果支持哪些判断。

### 6.1 三种指标不要混用

设扣暗后参考为 y，候选为 x：

$$B=\frac{\sum_p x_p}{\sum_p y_p},\qquad
D_{\rm fixed}=\frac{\|x-y\|_2}{\|y\|_2},\qquad
D_{\rm shape}=\frac{\|x/\sum x-y/\sum y\|_2}{\|y/\sum y\|_2}.$$

B 是总信号比；Dfixed 同时包含亮度与形状差；Dshape 先按像素总和归一化，去除了总幅度。Dshape 小不代表原始计数接近，也不等于下面最小二乘亮度补偿后的相对残差。[signal_response](../../src/arspectwin/identifiability/single_factor_response.py)

保存谱比较的自由亮度系数为

$$a_* = \max(0,\frac{x^Ty}{x^Tx}),\quad
\mathrm{SSE}_{\rm fixed}=\sum_p(y_p-x_p)^2,\quad
\mathrm{SSE}_{\rm profiled}=\sum_p(y_p-a_*x_p)^2.$$

暗信号不乘 a。像素未加权 SSE 的单位为 counts²；其相对 L2 为 √SSE/‖y‖。若采用谱线辐亮度数组，SSE 单位与比较域均不同，不可直接和像素 SSE 混在同一排名。[compare_saved_spectra](../../src/arspectwin/identifiability/deterministic_spectrum_distance.py)

连续精修另外使用方差加权：Σ(y−ax)²/v，并受探测器 headroom 的亮度上限约束；其 a 不一定等于上面的无约束未加权投影。优化器为数值停止而缩放残差，但保存评分仍为原始加权 SSE。[refine_profiled_counts](../../src/arspectwin/infer/m2_continuous_refinement.py)

### 6.2 温度排序、剖面和参数恢复

五温度库覆盖 Te=1/2/3/4/5 eV，共 1080 组条件；库内最近项是有限候选中的选择。非整数 2.5 eV 留出例在旧库中固定亮度偏向 2 eV，自由亮度偏向 3 eV，均不等于恢复出真正的连续 2.5 eV。[留出说明](../m2/m2_te2p5_holdout.zh.md)

固定 Te 的连续精修针对 log₁₀ne、log₁₀β₁ₛ₄、log₁₀β₁ₛ₂；已有 80 组观测、800 次尝试，其中历史记录 40 个含噪解有 31 个所选参数贴边。贴边说明应检查约束、补偿或信息不足，不能只根据优化状态显示 success 就认可参数值。

参数剖面是在一个参数固定时优化其他参数。保存 P 阶段包含 8 组观测、456 个节点、1824 次尝试。线性 ΔSSE 应相对实际采用的候选最小值或明示基准计算，**必须标明基准**，不能把对数坐标上两点距离叫作 ΔSSE。其平坦部分提示有限范围内的可区分性弱，但有限起点局部最小值不保证全局剖面。[剖面产物](../../reports/m2_parameter_profiles_20261024_v0.1.0)

β 已知/自由的密度对照复用 8 组观测。真值 β 仅在“理想已知 β”对照中固定，用来研究额外信息能否缓解补偿；这不是盲反演成绩。[条件对照](../../reports/m2_fixed_beta_control_20261024_v0.1.0/results.zh.md)

### 6.3 联合工况的具体含义

| 比较（Te=2.5，zero_onset） | 总信号比 | Dshape / % |
|---|---:|---:|
| ne、β₁ₛ₄、β₁ₛ₂ 同时翻倍 / 原基线 | 1.999587693 | 0.00687450 |
| 同一联合条件 / 已有 ne 与 β₁ₛ₄ 翻倍条件 | 0.999335029 | 0.05423154 |

第一行说明幅度约翻倍而归一化形状很接近。若分析时允许任意亮度缩放，幅度信息被移除，便可能难以区分这两个条件。这是选定坐标处的补偿实例，不是所有 ne、β 都存在精确不变关系的证明。

将三个单因素的每线倍率相乘构造参考：

$$I_{\rm product}=I_0\prod_{q\in\{n_e,\beta_4,\beta_2\}}\frac{I_q}{I_0}.$$

[multiplicative_line_reference](../../src/arspectwin/identifiability/factor_interaction.py)要求各线基线为正，不用小常数替代零分母。联合 CR 与这个参考在 29 个源支路上的相对 L2 差为 0.764229%，最大单线相对差为 1.937898%。这量化有限变化的非乘法性；它不是预测模型精度、实验误差或置信限。源支路包含探测窗外线，因此也不是像素误差。

![已保存联合条件耦合图](../../reports/m2_joint_condition_20261028_v0.1.1/coupling.png)

图 8：来自相同有效产物；读取图时把亮度、归一化形状和线乘法参考三个概念分开。

### 6.4 机制解释不等于因果证明

项目已有残差到谱线、上能级、4s 供体的账本，以及 4s 混合受控缩放。账本 rᵢⱼ fᵢ 告诉我们当前稳态下流量从哪里来；改变 k 并重新求稳态才考察干预后的整体反应。因为 f 同时改变，某过程流量占比大不意味着把其率加倍会使谱线按相同比例增加。

已有 750/751/811 nm 窗口及补集的 SSE 归账，帮助说明不同波段为什么偏好不同候选温度。[窗口分析](../m2/m2_feature_windows.zh.md)；[供体账本](../m2/m2_donor_budget.zh.md)；[混合扰动](../m2/m2_mixing_perturbation_results.zh.md)。

<a id="s7"></a>
## 7. 安装、运行和使用

本章回答：现在怎样看谱、怎样运行一个条件，怎样避免把历史目录覆盖掉。

### 7.1 环境与迁移边界

准备好的开发环境为 `.venv-engineering-20261023`，不需要先激活才能调用。依赖包括 NumPy、SciPy、Matplotlib、Pydantic、PyYAML、Typer；开发检查使用 pytest、Ruff、mypy。[环境历史说明](engineering_environment_20261023.zh.md)

对一个**新建环境**，常规包安装步骤如下，属于根据当前元数据给出的说明，**本次没有执行安装，也未认证干净机器可运行全部平台**：

```powershell
py -3.13 -m venv .venv-new
& .\.venv-new\Scripts\python.exe -m pip install -e '.[dev]'
```

现有启动器固定寻找准备好的解释器；仅创建 `.venv-new` 不会自动切换它。项目中一些来源记录含绝对路径，且本地原始数据没有全部分发。复制文件夹和安装包成功不等于跨机器来源重放成功；需依据既有迁移/身份工具另行验收，不能修改旧清单中的路径后当成原产物。

### 7.2 最短阅读路径：先看保存结果

无需启动服务即可在 Markdown 阅读器查看第 5 章的保存 PNG、CSV 和 JSON。也可使用 [中文案例库](../../reports/m2_example_gallery_20261028_v0.1.0/index.zh.html)或[英文案例库](../../reports/m2_example_gallery_20261028_v0.1.0/index.en.html)理解两政策各六案例。内置浏览器此前拒绝 `file://`，因此不保证此链接在所有阅读器中可直接交互；此前受限 localhost 预览通过，当前并未运行该预览服务。[案例库说明](example_gallery.zh.md)

### 7.3 完整平台入口

在项目根目录执行：

```powershell
.\Start-ArSpecTwin-Configured.ps1 -CheckOnly
.\Start-ArSpecTwin-Configured.ps1
```

第一条只给出启动计划，不建会话、不启动服务、不算光谱。本次只重新执行这一预检；第二条有历史 W4 完整运行时证据，本次未运行。完整启动需检查大量历史来源，历史一次启动用时约 263 s，不是响应时间承诺。

实际服务地址以终端为准，默认 Hub 为 `http://127.0.0.1:8770/`。当前推荐页面：

| 地址后缀 | 用途 |
|---|---|
| `/configured/index.zh.html` | 提交精确非整数节点的 ne/β 条件 |
| `/configured/index.en.html` | 同一合同的英文表单 |
| `/nodes/2.5/zero_onset/index.zh.html` | 保存的节点、比较与残差 |
| `/m2/index.zh.html` | 原整数温度模拟入口 |

任务结束后可通过 Hub 会话控制停止；运行中任务与停止互斥。失败保留状态和 `run.log`，不自动重试。不要删除旧会话以腾出同名输出，也不要杀不明端口进程。实际 PowerShell 长驻子进程和交互式 Ctrl+C 的完整验收在历史记录中仍有限，HTTP 停止与 Python 运行时关闭则已有证据。

### 7.4 单条件命令行

下列命令**会新增一次科学计算**，本次说明书工作没有执行它。例子复用已有配置文件，输出必须是未存在的新目录：

```powershell
$env:PYTHONPATH = (Get-Location).Path
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 `
  -m workflows.run_m2_noninteger_node `
  configs/simulate/ar_i_joint_condition_v0.1.0.json `
  reports/my_new_joint_condition
```

若想改变参数，先另存新的配置，勿编辑被历史产物绑定的旧文件。该入口只接受 Te=2.25/2.5/2.75 eV；输入 2.6 不会插值，而是拒绝。仪器合同从已准入父产物继承，六字段表单并没有开放任意仪器参数。

读取 NPZ 时明确禁用 pickle：

```python
from pathlib import Path
import numpy as np
path = Path("reports/m2_joint_condition_20261028_v0.1.1/joint/spectra.npz")
with np.load(path, allow_pickle=False) as z:
    wavelength_nm = z["pixel_centers_m"] * 1e9
    expected_counts = z["expected_linear_counts"]
```

这仅是取数，不进行科学批准或来源准入；正式复用应先调用已有验证入口。

<a id="s8"></a>
## 8. 测试、调试与科研验证

本章回答：哪些“通过”可信，遇到失败时如何找原因。

### 8.1 不同检查分别证明什么

| 检查 | 能支持的结论 | 不能替代的工作 |
|---|---|---|
| 单元测试 | 数学函数、输入拒绝、基本行为符合断言 | 完整数据链、模型适用性 |
| 工作流/来源集成测试 | 真实合同、输出和拒绝路径正确组合 | 所有环境和所有配置 |
| HTTP/浏览器 | 页面、提交、下载和关闭在该次会话可用 | 当前服务存活、任意浏览器支持 |
| 守恒/矩阵重建/独立公式 | 实现与记录的方程或数组一致 | 缺失过程不重要 |
| Ruff / mypy | 部分代码问题和类型使用受检查 | 运行行为、科学结果正确 |
| 人工科学审查 | 明确数据与假设在指定范围适用 | 自动赋予未审查输入相同地位 |
| 独立观测评价 | 指定装置/条件下与实际观测的符合程度 | 全参数域、全部放电类型 |

### 8.2 本次检查与历史测试分列

本次新检查的命令在项目根目录运行，完整状态另见[交付检查](../assets/project_structure_manual_20261029/delivery_checks.json)：

```powershell
$env:PYTHONPATH = (Get-Location).Path
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 `
  docs/assets/project_structure_manual_20261029/inspect_project.py
.\Start-ArSpecTwin-Configured.ps1 -CheckOnly
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 `
  docs/assets/project_structure_manual_20261029/check_manual.py
```

本次产物核验为：联合外层 426 来源/20 输出与案例库 402 来源/5 输出准入成功，139 过程矩阵重建一致。其余文档链接、图示、双语结构及文件保护结果见交付检查。**本次未运行 pytest 全库或任何新的科研工作流。**

两种语言的 16 幅 Mermaid 图均已用 Mermaid 10.9.3 解析并在本机 Edge 渲染，保存 SVG；中英文概览图已目视检查。首次受限环境启动浏览器失败的记录保留在 [diagram_attempt1.json](../assets/project_structure_manual_20261029/diagram_attempt1.json)，经平台审批后的实际渲染通过。本次没有逐个页面验证所有阅读器的排版兼容性。

以下是本次读取既有 JUnit XML 得到的历史结果，不是当前重跑：

| 历史记录 | 用例 | 失败 / 错误 | XML time / s | 范围 |
|---|---:|---:|---:|---|
| [JC](../../reports/m2_joint_condition_evidence_20261028_v0.1.0/tests.xml) | 24 | 0 / 0 | 4.077 | 联合参考与配置节点 |
| [EX](../../reports/m2_example_gallery_evidence_20261028_v0.1.0/tests.final.xml) | 28 | 0 / 0 | 5.040 | 案例库及相关数据比较 |
| [W4](../../reports/m2_configured_startup_evidence_20261028_v0.1.0/tests.final.xml) | 45 | 0 / 0 | 47.559 | 完整入口与相关接口 |
| [旧全库](../../reports/m2_temperature_rates_evidence_20261022_v0.1.0/project-suite.xml) | 2293 | 30 / 1 | 4666.094 | 历史全库，不能作为当前验收 |

旧报告中的 5.41/6.36/49.60 s 与 XML `time` 的统计口径不同，本说明不把它们当成相同测量。旧全库并非全部通过；后续有定向修复证据，也不能因此推定所有历史失败均关闭。

定向测试命令示例（历史用过，本次未运行）：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest `
  tests/test_factor_interaction.py tests/test_noninteger_node.py -q --tb=short
```

CI 配置还运行 `ruff check .`、`mypy src` 和带覆盖率的 pytest。冻结 reports/migrations 中的历史源码会影响全库静态检查；不能一键格式化历史产物，也不能仅通过排除它们就声称原质量问题都已解决。[CI](../../.github/workflows/ci.yml)

### 8.3 故障排查表

| 现象 | 可能原因 | 检查位置 | 处理方式 |
|---|---|---|---|
| 来源检查拒绝 | 文件被改、迁移路径不匹配、选错版本 | manifest 与 source_bindings | 查明差异；不重签旧摘要掩盖变化 |
| 配置温度被拒绝 | 输入不是三个精确节点 | `NonintegerNodeConfig` | 使用已有节点；新温度按独立研究计划生成 |
| 矩阵秩不合要求 | 网络断开、约束不适用 | 过程表、矩阵、`solve_population` | 查通道与状态，不能随意加对角项求解 |
| 支路面积不合格 | 源窗截断或采样太粗 | checked 谱适配器 | 为新配置调整网格并重验，不偷偷归一化旧谱 |
| 光谱幅度相差巨大 | nAr/L/C/t 或单位不同 | request.snapshot | 先匹配观测合同，再比较物理参数 |
| 形状接近但参数不同 | 亮度被消除、ne/β 补偿 | 原始谱、归一化谱、剖面 | 同时报告幅度与谱形，不只报一个误差 |
| 有效令牌却 403 | 旧集成入口或命名空间归属问题 | W4 集成修复 | 使用推荐 integrated 入口；不关闭校验 |
| 启动长时间等待 | 大量来源核验、文件系统延迟 | 会话状态及日志 | 等待实际状态，勿把历史耗时当固定超时 |
| 任务失败/停止被拒绝 | 工作仍活跃或子进程异常 | job 状态、run.log | 保留失败；确认结束后停止所属会话 |

### 8.4 真实恢复案例：为何 v0.1.1 可以复用

JC 首次批处理在 Ruff 发现长行后仍继续运行；科学子计算完成。随后修正新编排脚本，导致 v0.1.0 外层清单绑定的编排源码不再匹配。但 `joint/` 子清单没有绑定这个外层脚本，来源仍有效。

正确恢复方式是：保留首版外层和失败原因；校验子清单、坐标与完整文件；在新目录 v0.1.1 逐字节复用子结果并生成新的外层来源记录。恢复阶段 0 次 CR/正演；全阶段仍为 1 次。不能说首版外层“现已验证”，也不能删除被有效子结果仍引用的首版请求文件。[恢复证据](../../reports/m2_joint_condition_evidence_20261028_v0.1.0/recovery.json)

PowerShell 中多个命令依次书写不必然遇外部程序非零就停止；在检查与科学计算之间应明确检查 `$LASTEXITCODE`。这是已有问题的操作教训，本次未改业务脚本。

<a id="s9"></a>
## 9. 版本、结果与项目管理

本章回答：为什么有这么多版本，怎样判断应使用哪个结果。

```mermaid
flowchart TD
  A["计划与研究问题"] --> B["代码和请求快照"]
  D["原始来源身份"] --> B
  B --> C["运行清单"]
  C --> R["数组 / 表 / 图"]
  C --> F["失败与恢复记录"]
  R --> V["核验与测试证据"] --> G["双语解释与简明日志"]
  F --> G
  H["人工科学决定"] -.-> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  class A,B,D,C,R,F,V,G done;
  class H partial;
```

图 9：计划说明要回答什么，清单说明实际运行了什么，测试说明查过什么，报告解释能得出什么；四者不可互相替代。

| 情况 | 可否直接作为当前有效父产物 | 处理 |
|---|---|---|
| completed，所有身份和来源仍匹配 | 在坐标/合同也匹配时可用 | 保留原文件，显式登记复用 |
| failed 或未完成 | 不可 | 保留错误，另建恢复步骤 |
| 内容摘要正确，但来源文件变化 | 不可直接当当前来源有效 | 分析漂移；不改签历史清单 |
| 外层失效、独立子清单有效 | 仅可按已验证子合同复用 | 新版本承接，明确层次 |
| 机器检查通过、人工未审查 | 可作明示的条件研究输入 | 不推广为正式批准的默认数据 |

必要的管理包括原始数据身份、单位、请求、错误、输出与来源绑定。当前额外成本主要来自：冻结代码与执行代码共处、重复全链来源核验、许多相近报告、逐层平台扩展以及多个旧入口。管理机制不是越多越好；应优先减少读者必须同时记住的入口和概念，保留能回答“这一结果由什么产生”的证据。

当前 Git 无提交基线尤其需要区分：manifest 的内容哈希帮助辨认一个结果，但不能提供 Git 级别的协作差异、提交回退和分支历史。是否建立首个提交需用户另行明确授权，本次未执行。

<a id="s10"></a>
## 10. 当前进度、问题与后续路线

本章回答：整体到哪一步，什么值得继续，什么不宜再扩展。

### 10.1 基于证据的进度表

| 工作项 | 当前实现与证据 | 剩余工作 / 依赖 |
|---|---|---|
| 原子/碰撞数据链 | 稳定 ID、原始记录、映射与速率保存 | 候选适用性与人工批准；缺项不能补零 |
| 当前 M2 正演 | 15 态/139 过程/29 线，精确非整数节点可调 ne/β | 更广温度域需新的有效速率，不是表单开放即可 |
| 仪器正演 | 响应、ILSF、像素、计数及电子学组件 | 装置参数标定与假设评估分开 |
| 有限库与局部反演 | 五温度库、含噪检索、局部 ne/β 精修、剖面 | 参数唯一性与独立评价未确立 |
| 机制解释 | 残差、谱线/供体账本、混合干预与窗口 SSE | 只覆盖已研究通道与条件 |
| 单因素/联合条件 | 两政策单因素；zero_onset 联合例完成 | 既定下一步为同坐标 clipped_table 联合例 |
| 平台 | 参数化提交、保存节点、比较/下载；W4 证据 | 当前不启动；历史浏览器完整结果页仍有未验项 |
| 学习与实验合同 | M1 ridge/冻结评估、观测标定合同存在 | 不等于 M2 智能反演或实测性能已经完成 |
| 工程管理 | 隔离环境与若干版本化重放完成 | 无 Git 基线；未有新的全库全面通过证据 |

### 10.2 本次发现的问题与建议

以下优先级用于阅读和处理排序，不是新增质量门槛，也不是安全漏洞评级。

| ID | 观察事实与证据 | 影响 | 建议 |
|---|---|---|---|
| F1，高 | Git 跟踪文件 0，无 HEAD；见 inventory | 只能靠工作区和产物身份回溯代码，协作脆弱 | 经用户授权另建可审查版本基线；不让文档版本代替 Git |
| F2，高 | 旧物理/知识手册仍写早期 E/N 和 12 线；project_status 顶部 JC，后部仍写下一步接网页 | 易误判当前默认模型与进度 | 本说明提供日期化入口；后续整理一个唯一当前索引，旧文档标为历史而不改冻结内容 |
| F3，中 | CLI 4340 行；platform 69 个 Python 文件；深继承链且 W4 有覆盖故障证据 | 新功能影响旧行为的范围不直观 | 暂停新运行时层；必要时按路由归属整理测试和明确分派，保持来源合同 |
| F4，中 | 通用哈希/JSON 工具借居 M1 learn/platform；准入读取器与平台目录耦合 | 读代码需要理解无关命名，复用边界模糊 | 真正需要修改时小范围收敛职责，不为改名建迁移工程 |
| F5，中 | 元数据为依赖范围；工程环境有本机 constraints，但不是跨平台锁；Ruff target py311 与最低 Python3.12 不一致 | 重建环境与检查目标不够明确 | 后续针对发布/协作需求提出具体环境方案，先不新增门槛 |
| F6，中 | 历史全库有 30 failure + 1 error，后续多为定向通过 | 不能称全项目已验收 | 保留范围化证据；到明确交付节点再做稳定源码下全量验收 |
| F7，中 | 通用字段 population_m3 在本链承载分数；早期 M1 与当前 M2 光子能量实现不同 | 跨模块读数/比较易发生单位或约定误读 | 在调用合同中标明单位；精密跨路径比较前做专门核对 |
| F8，中 | 历史来源含绝对路径，完整入口依赖保存报告与本地 raw | 不能仅凭 wheel 可安装声称完整可迁移 | 迁移按来源身份与数据使用限制独立验收 |

本次没有发现足以据此删除整个来源管理体系的理由。更合理的收缩是：保留科研核心、单一推荐入口和必要来源记录，停止为了每个分析结果增加新服务层；优先做能直接回答物理问题的有限对照。文件规模只提供审查线索，不能独自证明每个模块都冗余。

### 10.3 既有下一步与新增建议分开

```mermaid
flowchart LR
  A["已有光谱与温度库"] --> B["已有局部诊断与单因素"]
  B --> C["已有 zero_onset 联合例"]
  C -.-> D["既定：同坐标 clipped_table"]
  D -.-> E["按结果决定是否扩参数域"]
  S["候选物理数据隔离"] -.-> R["兼容依据与人工审查"]
  R -.-> E
  M["本说明的管理建议"] -.-> U["另行决定版本基线和入口整理"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class A,B,C done;
  class S partial;
  class D,E,R,M,U planned;
```

图 10：实线为已完成链，虚线为尚未执行的后续。**既有计划**是固定 Te=2.5、ne=2×10¹⁶、β=(0.02,0.2)，补 clipped_table 联合条件，复用有效单因素基线，核对政策依赖；本次没有执行。**本说明新增建议**是优先澄清入口和版本基线，不自动启动新整改批次。

科学侧推荐下一步 Sol 高推理；单纯双语排版或已明确的索引整理可用 Luna。这里是任务适配建议，不是性能基准或自动模型切换。

<a id="s11"></a>
## 11. 检查清单与学习路线

本章把前文转为可以亲自核查的问题。逐项检查后，填写自己的判断，而不是因文档存在就全勾选。

| 检查什么 | 到哪里看 | 怎样判断 |
|---|---|---|
| 本次算的是哪条模型链？ | 请求、入口、`temperature_node` | Maxwell Te 与早期 E/N、M1 温度分开 |
| 能级对应是否稳定？ | candidate-atomic、rates、过程表 | ID、上下态、能隙、统计权重一致 |
| ne 是否只乘一次？ | 组网与 processes.csv | k 为 m³/s，r 为 s⁻¹，通量另乘供体 |
| 未知是否被补零？ | 缺项和候选报告 | NULL/未知保留；端点政策不填缺失区间 |
| 过程覆盖如何计算？ | 139 行过程与 group | 28+29+2+68+12；区分 34 与 40 |
| f 和 n 是否混淆？ | 约束与谱线缩放 | 先 Σf=1，再 nAr f，不重复缩放 |
| 波长、光子能量、线宽一致？ | snapshot、谱请求、适配器 | 介质一致，ΔE 转 J，σ/FWHM/γ 分开 |
| 图上是什么计数？ | NPZ 键、rng、电子学 | expected 与 sampled/ADC 分开 |
| 只改一个因素了吗？ | 两份 request.snapshot | Te/政策/仪器等其余条件相同 |
| 参数可恢复性成立吗？ | 原始 SSE、剖面、贴边和多起点 | 不只看最小残差；承认局部与有限范围 |
| 复用结果是否有效？ | 清单、来源、输出与请求 | 所有身份和合同匹配，不只文件存在 |
| 推荐入口是否唯一清楚？ | 本说明第 7 章、configured_startup | 使用 integrated；历史入口用途单列 |
| 验证是否真的运行？ | JUnit、命令与交付检查 | 本次与历史分开，不以静态替代运行 |
| 科学批准是否存在？ | 独立 review decision | 不能由机器 checked/completed 推断 approved |
| 有无无效复杂性？ | 继承关系、入口、重复报告 | 新结构是否减少实际问题，而非只转移复杂度 |

### 11.1 六次学习活动

1. **先读图和配置。**读第 1–2 章，再打开代表请求；能够指出 Te、ne、nAr、L、两 β、线宽分别在哪层作用。
2. **手算一个过程。**读 `RateProcess` 和矩阵装配，用两个状态画一条 i→j；能够解释为什么列和守恒、为什么只给 M 还需归一化。
3. **读一条发射链。**从 `solve_population` 返回值追到 `radiance=column*a_values*energy/(4*pi)`；能够解释分数、密度、柱密度和整线辐亮度的关系。
4. **看仪器前后。**查看现有源谱与像素图，阅读 `simulate_general_spectrometer`；能够区分本征 σ、仪器 FWHM、像素宽和噪声。
5. **解释补偿。**比较联合例与单因素例，读 `signal_response`、`compare_saved_spectra`；能够解释“光谱拟合很好，参数却不唯一”的原因。
6. **检查一个结果身份。**读清单与 JC 恢复案例，执行仅预检命令；能够判断旧外层失效和有效子结果复用为什么不矛盾，以及哪些动作会触发新计算。

### 11.2 关键文件阅读顺序

[noninteger_node.py](../../src/arspectwin/simulate/noninteger_node.py) → [temperature_node.py](../../src/arspectwin/kinetics/temperature_node.py) → [system.py](../../src/arspectwin/kinetics/system.py) → [m2_population_spectrum.py](../../src/arspectwin/simulate/m2_population_spectrum.py) → [checked 适配器](../../src/arspectwin/simulate/m2_population_spectrum_checked.py) → [general.py](../../src/arspectwin/instrument/general.py) → [run 工作流](../../workflows/run_m2_noninteger_node.py) → [比较指标](../../src/arspectwin/identifiability/deterministic_spectrum_distance.py) → [配置任务](../../src/arspectwin/platform/m2_configured_jobs.py)。

先读这些短链，再阅读 4340 行 CLI；不要从全部历史工作流按文件名逐个读起。

<a id="appendix"></a>
## 附录 A：物理符号与软件术语

| 符号 / 术语 | 含义 | 单位或注意点 |
|---|---|---|
| Te | Maxwell 电子温度能量尺度 | eV；不同于 M1 激发温度 |
| E/N | 约化电场 | Td；当前节点不由其求 EEDF |
| ne / nAr | 电子 / 模型中性氩数密度 | m⁻³，不是同一密度 |
| σ(E) / k / r | 截面 / 二体率系数 / 一阶率 | m² / m³·s⁻¹ / s⁻¹ |
| f / n / N | 布居分数 / 体密度 / 柱密度 | 1 / m⁻³ / m⁻² |
| A / β | 自发率 / 指定逃逸因子 | s⁻¹ / 1 |
| Iul / Iλ | 整线 / 每波长辐亮度 | W·m⁻²·sr⁻¹ / 再乘 m⁻¹ |
| σ / γ / FWHM | 高斯标准差 / 洛伦兹半宽 / 全半高宽 | σ 也用于截面符号，需按上下文区分 |
| SSE / ΔSSE | 残差平方和 / 对明示基准的差 | 未加权 counts²；方差加权无量纲 |
| EEDF / CR / ILSF | 电子能量分布 / 碰撞辐射 / 仪器线扩散 | 分属输入、动力学、测量层 |
| schema / manifest | 数据合同 / 运行清单 | 前者限制结构，后者记录身份与执行 |
| source binding / hash | 来源绑定 / 字节摘要 | 不等于物理准确性或许可证 |
| frozen / replay | 冻结 / 重放 | 不改旧对象；复核与再运行要区分 |
| fixture / regression | 测试夹具 / 回归测试 | 准备受控输入 / 防止旧行为退化 |
| ADR | 架构决策记录 | 解释为何采用某边界及其历史语境 |
| local optimum | 局部最优 | 不保证全局最优和参数唯一 |

## 附录 B：证据、版本与检查限制

本次独立说明书及资源位于 `docs/project_structure_manual_20261029.*.md` 与 `docs/assets/project_structure_manual_20261029/`。历史说明书、原 plan/todo、物理源码及冻结报告没有因本次文档任务而改写。

关键结果身份：联合 v0.1.1 内容摘要 `sha256:f0fd8b7273df087f68bfbe22ad7518c8204abf507f07c60b4f3d10e55e1f41b3`；案例库摘要 `sha256:e367473b994299e7ebc146ba03c4f25bb5addc3ce20325728d206b7e2732df43`。这些是清单内容身份，不能与磁盘文件 SHA 混为一个算法输入。

本次新增证据：[检查计划](../assets/project_structure_manual_20261029/plan.md)、[检查脚本](../assets/project_structure_manual_20261029/inspect_project.py)、[文件清点](../assets/project_structure_manual_20261029/inventory.json)、[科学产物检查](../assets/project_structure_manual_20261029/artifact_checks.json)、[交付检查](../assets/project_structure_manual_20261029/delivery_checks.json)。完整执行目录均为项目根目录；脚本不新增求解，写入本次新证据目录。

若 Markdown 阅读器不支持 Mermaid，可单独打开以下矢量图并缩放；它们对应正文中的图示，不另增模型内容：

| 正文图 | 可独立阅读的 SVG |
|---|---|
| 图 1，项目全景 | [SVG](../assets/project_structure_manual_20261029/diagram-zh-01.svg) |
| 图 2，能级网络 | [SVG](../assets/project_structure_manual_20261029/diagram-zh-02.svg) |
| 图 3，仪器计算链 | [SVG](../assets/project_structure_manual_20261029/diagram-zh-03.svg) |
| 图 4，数据流 | [SVG](../assets/project_structure_manual_20261029/diagram-zh-04.svg) |
| 图 5，模块依赖 | [SVG](../assets/project_structure_manual_20261029/diagram-zh-05.svg) |
| 图 6，执行时序 | [SVG](../assets/project_structure_manual_20261029/diagram-zh-06.svg) |
| 图 9，证据与版本 | [SVG](../assets/project_structure_manual_20261029/diagram-zh-07.svg) |
| 图 10，进度路线 | [SVG](../assets/project_structure_manual_20261029/diagram-zh-08.svg) |

当前未确认项：全库当前通过状态、完整干净安装/迁移、全部页面实时行为、交互停止路径、所有候选物理输入适用性以及普遍参数可恢复性。本说明是有范围的项目核查与学习材料，不是逐行安全审计，也不是新的科研认证。

## 附录 C：外部依据与旧文档阅读边界

本次于 2026-10-29 读取以下官方页面；它们分别支撑相关定义，不表示网页中的数据已导入本地：

1. [NIST：Spectral Lines](https://physics.nist.gov/Pubs/AtSpec/node17.html)：自发跃迁率、光学薄均匀源的发射辐亮度关系。
2. [NIST：Spectral Line Shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html)：物理展宽与仪器分辨率的区分。
3. [BOLSIG+ 官方说明](https://www.bolsig.laplace.univ-tlse.fr/)：由电子 Boltzmann 方程计算分布和反应率的路径；用于区分当前 Maxwell 假设。
4. [SciPy：voigt_profile](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.voigt_profile.html)：σ、γ 及 Voigt 数学定义。在线页版本不自动代表本地安装版本。
5. [LXCat 使用与引用入口](https://us.lxcat.net/instructions/how_reference.php)：本次抓取超时；使用边界依据本地已保存记录，未声称完成在线复核。

[旧正演物理说明](forward_physics_model.zh.md)及[旧知识手册](project_knowledge_handbook.zh.md)有价值，但记录时间为 2026-09-22，不能用其中的阶段状态替代现行 Maxwell 139 过程链。这里保留其历史原文，新的解释以本说明中的代码与产物定位为依据。
