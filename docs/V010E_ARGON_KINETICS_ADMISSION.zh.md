# V0.10-E 氩原子动力学数据审查与耦合模型准入

审查基线 [`main@4630e16`](https://github.com/linkeyFuns/ArSpecTwin/commit/4630e1681100ba8383c20f8270547daeed73dd83)。范围包括本地既有清单与原子快照、公开数据目录，以及双电荷态合成对照。层次 D 的状态分辨耦合碰撞–辐射（collisional–radiative，CR）模型维持 `BLOCKED`。已完成的工程和候选审查证据分别记账。

## 1. 数据可用性与授权矩阵

| 来源、版本与粒子态 | 物理量与数据域 | 当前证据及准入 |
|---|---|---|
| NIST ASD 5.12，2026-12-11 Ar I、Ar II 全真空导出 | 能级 eV、真空线波长 nm、辐射跃迁概率 s⁻¹。两份清单的本地文件摘要通过校验，解析为 Ar I 144 态及 428 跃迁、Ar II 83 态及 307 跃迁。行数和完整跃迁数分别记录。 | 能级和谱线身份锚点。缺失的跃迁概率不能视为零，选择窗不能当成碰撞数据的适用域。已解析，物理复核及再分发按源清单办理。 [Ar I 清单](../data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml) · [Ar II 清单](../data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml) · [NIST ASD](https://www.nist.gov/pml/atomic-spectra-database) · [NIST 权利说明](https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications) |
| LXCat Puech，2026-09-11，Ar I 基态 | 电子碰撞截面 m²，原表入射电子能量 eV。42 个过程为弹性 1、激发 40、电离 1。原始节点并集 0–200 eV，各通道域按原表读取。 | 已核对本地文件摘要和过程数。已有基态到 4s/4p 的机器匹配，待科学复查。可用作基态激发与电离候选，缺逐态复合和 Ar II 激发。项目清单关闭商业使用及再分发。 [Puech 清单](../data/manifests/lxcat_puech_ar_complete_20260911.yaml) · [LXCat 贡献者](https://nl.lxcat.net/contributors/) · [LXCat 再分发政策](https://nl.lxcat.net/instructions/redistribution.php) |
| LXCat NGFSRDW，2026-12-03，Ar I 的 4s→4p 及 4s 精细态混合 | 理论截面 m²。四个逐级激发导出当前解析为 10、10、10、9 条，原始节点并集 1.1–1000 eV。混合导出包括 6 条通道，1s3 文件有 1 个重复能量冲突，保留已有两种显式行选择结果。 | v0.2.0 的逐级与混合文件均通过摘要核对。历史 v0.1.0 所登记的四份本机原始文件均与清单摘要不符，后续导出不能替代原字节。原网格和阈值策略均待科学判断，维持 `unreviewed`。 [逐级清单](../data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml) · [混合清单](../data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml) · [LXCat 贡献者](https://nl.lxcat.net/contributors/) |
| OPEN-ADAS ADF04，Ar⁺ `cllike_dcg07#ar1.dat` 与 `ssh42_cs_ic#ar1.dat` | 目录列自发辐射和电子碰撞激发，分别为 0.345–68.93 eV 和 0.034–689 eV 的电子温度表。项分辨和精细结构数据需按源文件类型辨认碰撞强度、有效碰撞强度和速率。 | 前者可做项级参考，后者是优先态分辨候选。电子温区不等于目标态覆盖，Ar II 目标上态仍无唯一对应。 [项分辨候选](https://open.adas.ac.uk/element/detail/adf04/cllike/cllike_dcg07%5D%5Bar1.dat) · [精细结构候选](https://open.adas.ac.uk/element/detail/adf04/copssh%5D%5B18/ssh42_cs_ic%5D%5Bar1.dat) |
| OPEN-ADAS ADF07，`ca09_ar.dat` 及 `szd97#ar_ar1.dat` | `ca09_ar.dat` 的 ISEL 1 为 Ar I → Ar II，ISEL 2 为 Ar II → Ar III，目录温区 0.172–279200 eV。`szd97#ar_ar1.dat` 为 Ar II → Ar III 三个初态，0.6–4000 eV。ADF07 提供热平均电子碰撞电离系数，核对原单位后转换到 m³ s⁻¹。 | ISEL 1 是双电荷态正向候选。ISEL 2 和三初态文件可用于评估忽略 Ar III 的范围。目录足以核对电荷通道，逐态终点、网格及低温有效性仍待授权后的文件审查。 [ca09](https://open.adas.ac.uk/element/detail/adf07/cadw/ca09_ar.dat) · [szd97](https://open.adas.ac.uk/element/detail/adf07/szd97%5D%5Bar/szd97%5D%5Bar_ar1.dat) · [ADF07](https://open.adas.ac.uk/adf07) |
| OPEN-ADAS ADF08，Ar II → Ar I 辐射复合（RR）目标 | Maxwell 平均的自发自由–束缚系数，初始母态和末态分辨。公开目录核对未定位满足此低电荷通道的文件，温区、版本和态覆盖待确认。 | 保留为缺口，不补零、不借用高电荷态。 [ADF08](https://open.adas.ac.uk/adf08) · [氩目录](https://open.adas.ac.uk/element/ar) |
| OPEN-ADAS ADF09，Ar II → Ar I 双电子复合（DR）目标 | 末态分辨的电子俘获与辐射稳定系数。目录中的高电荷氩条目无法覆盖当前初始电荷态，未定位合适低电荷文件，温区和版本待确认。 | 在可追溯低电荷态资料或物理裁决前登记为缺口。 [ADF09](https://open.adas.ac.uk/adf09) · [氩目录](https://open.adas.ac.uk/element/ar) |
| OPEN-ADAS ADF11，`scd89_ar.dat` 和 `acd89_ar.dat` | 电荷态有效电离、复合系数。公开表标注 1–50000 eV、10¹⁶–10²¹ m⁻³。使用前检查电荷索引、母态口径、电子温度/密度网格、单位和适用等离子体。 | 独立的电荷态对照候选。与基础电离或 RR、DR、三体复合相加会重复计入相同过程。 [SCD](https://open.adas.ac.uk/element/detail/adf11/scd89/scd89_ar.dat) · [ACD](https://open.adas.ac.uk/element/detail/adf11/acd89/acd89_ar.dat) · [ADF11](https://open.adas.ac.uk/adf11) |

原表节点的并集仅用于库存盘点。用于计算的温度、电子能量分布和密度域须按过程及插值方案另行审查。LXCat 继续使用仓库已有权限记录。OPEN-ADAS 下载文件只供个人使用，科研软件或系统集成也须逐案达成书面协议。下载、项目集成、派生数据分发与公开再分发分别登记。此次只读取公开元数据，暂无 OPEN-ADAS 原始字节、完整性摘要或许可授权记录。 [OPEN-ADAS 使用条款](https://open.adas.ac.uk/terms-and-conditions) · [项目数据许可](provenance/DATA_LICENSES.md)

## 2. 态分辨映射审查报告

每行记录源文件和版本、源态 ID 或项 ID、源分辨率与耦合方案、元素和电荷态、组态与母项、宇称、总角动量和简并度、能量单位/零点及不确定度、匹配的目标快照与候选 `AtomicLevel.level_id`、已核对的跃迁 ID、拒绝理由和审查状态。授权后补源文件和目标快照摘要。可从 [现有 Ar II 明确映射契约](AR_II_PROJECT.zh.md) 复用确定的目标态绑定字段。

1. 用元素、起止电荷、源分辨率过滤。规范化组态、母项、宇称、总角动量，保留原标签和缺项。把能量归到各自离子的同一物理零点，用明确的单位和精度比较能级及能量差。拟定容差必须记录其来源，通过数据所有者或负责人批准后才能用于导入。
2. 核实与已识别邻态的跃迁连通性和跃迁能量差。使用已知谱线选择规则时区分跃迁类型。共同母项、可靠量子数和图关系可排除近邻；不能按能量最近强行选定。一份源表把多个精细态合并时保留整项和候选集合。允许多个不同来源独立映射同一规范态，但单个逐态表内不得人为拆项或将多个不同源态归到同一目标。
3. 判定顺序为先检查是否有相容的候选，再检查证据是否闭合。有候选但源分辨率或证据不足的记录留在审查表，禁止进入速率矩阵。文件、身份和适用域审查独立于映射状态。

| 判定 | 规则 | 本轮实例与处置 |
|---|---|---|
| 唯一 `unique` | 一对一候选，量子数、能量基准及可用连接证据一致，且无未解释冲突。明确识别的离子基态可用电荷、组态、宇称、总角动量和零点作锚。 | ADF04 细结构候选的 Ar⁺ 基态与本地 NIST `ar-ii-level-8845f999139c` 对应。组态 3s²3p⁵、奇宇称、J=3/2、基态零点一致。此为公开元数据的锚点筛选，仍需批准实际文件才能使用其速率。 [ADF04](https://open.adas.ac.uk/element/detail/adf04/copssh%5D%5B18/ssh42_cs_ic%5D%5Bar1.dat) · [NIST 能级表](https://physics.nist.gov/PhysRefData/Handbook/Tables/argontable6.htm) |
| 歧义 `ambiguous` | 多个合理候选、项对多个精细态、证据不够或有待解释冲突。 | 413.17 和 447.48 nm 的共享 NIST 上态 `ar-ii-level-97b5a494e4b4`。项级候选跨多个 J；细结构表的邻近条目缺唯一母项和连接确认。保留候选，禁止拆分项速率。 [现有参考线交叉核对](AR_II_PROJECT.zh.md) |
| 缺失 `missing` | 指定粒子、分辨率和过程范围内无相容条目，或者源中未提供必需原子态。 | `ca09_ar.dat` ISEL 1 的公开记录只建立正向电荷通道，未给出可逐态绑定的 Ar II 末态记录。电荷汇总候选仍保留，逐态电离映射缺失。 [ca09 通道记录](https://open.adas.ac.uk/element/detail/adf07/cadw/ca09_ar.dat) |

下游启用通道时，初末态映射都必须通过。一旦版本、能量基准或态集合替换，基于旧版本的审查不能为新映射背书。

## 3. 速率独立核验方案

| 检查 | 方法与拒绝条件 |
|---|---|
| 单位与过程 | 区分截面 m²、二体速率 m³ s⁻¹、三体速率 m⁶ s⁻¹、跃迁概率 s⁻¹ 和无量纲碰撞强度。将 cm²、cm³ s⁻¹、cm⁶ s⁻¹ 分别乘以 10⁻⁴、10⁻⁶、10⁻¹² 后与来源单位逐行复算。确认先读原量再转换，避免再次 Maxwell 平均已平均的表。 |
| 原网格与插值 | 保存原轴、对数/线性列、单位、零点和校验值。核对有限、非负和严格升序。节点逐点回读，从独立代码算至少一个区间内点及两端。域外明确拒绝。重复轴与近阈值缺口走现有显式敏感性分支，报告其对速率的影响。 |
| 从截面构造速率 | 复用 `electron_average` 和 `ionization_average`。归一化电子能量概率密度，用独立求积计算截面与电子速度的加权平均，报告阈值、原表尾部之外的概率和网格收敛。对 Puech、NGFSRDW 分开留证；交叠通道只按批准的来源选择。 |
| 详细平衡与反应身份 | 同一对束缚态且 Maxwell 电子下，反向与正向速率之比为低态/高态简并度比乘以能隙的 Boltzmann 指数正因子。用独立计算核对正反跃迁和热平衡通量。电子碰撞电离的热力学逆过程是三体复合，辐射复合与双电子复合各用显式来源。EEDF 非热分布复用现有逆截面构造及核验，不能套用热平均比。 |
| 过程覆盖与重复计入 | 以初态、末态、电荷、过程和分辨率登记来源。重叠的有效系数和基础反应分别构建比较案例。ADF11 的 ACD/SCD 放在独立有效模型或对照，不与拟采用的逐态通道相加。记录低能缺口、未分辨态、禁止过程和进入模型的交集适用域。 |

Maxwell 电子下，若低态 $i$ 和高态 $j$ 的激发能隙为 $\Delta E>0$ ，并把电子温度按 eV 的能量单位表示，束缚态逆速率用下式独立核查。

$$
q_{j\to i}=q_{i\to j}\frac{g_i}{g_j}\exp\!\left(\frac{\Delta E}{T_e}\right).
$$

同一能级差和简并度须来自已绑定快照。核对域内表值与反向通量，拒绝能级简并度、单位或温标不一致的输入。

## 4. 最小双电荷态设计和对照

阶段 D0 的候选基准为均匀、封闭氩核库存，`n0` 和 `n1` 分别为中性氩和单电离氩总数密度，单位 m⁻³。电子温度与电子密度是外加输入，光学厚度、能量方程、壁损失、分子和多电荷态留给单独验证。电子浴可补偿交换电子，故不能把该基准的外加电子密度强行绑到离子密度。判断 Ar III 可忽略须有相应过程和实验域依据。

令 $a=n_e S$ 为正向电离频率， $b=n_e\alpha+n_e^2 K_3$ 为审核后选用的返回频率，均为 s⁻¹。 $S$ 和 $\alpha$ 为二体系数， $K_3$ 为三体系数。有效电荷态方案若采用 ACD，则整套有效返回以独立方案计算。列向量采用现有 `RateSystem` 的方向约定。

$$
\frac{\mathrm d}{\mathrm dt}
\begin{pmatrix} n_0 \\ n_1 \end{pmatrix}
=\begin{pmatrix}-a & b \\ a & -b\end{pmatrix}
\begin{pmatrix} n_0 \\ n_1 \end{pmatrix}
$$

每列和为零，非对角元非负。令总氩密度为 $N$ 。当 $a+b>0$ 时，用下式核对稳态离子密度与瞬态解。

$$
n_{1,\infty}=N\frac{a}{a+b},\qquad
n_1(t)=n_{1,\infty}+[n_1(0)-n_{1,\infty}]\exp[-(a+b)t],\qquad n_0(t)=N-n_1(t).
$$

零频率极限保留初始状态，给定总氩量仍有多组稳态，求稳态接口应报告不唯一。只有电离或只有返回时分别收敛到全离子或全中性。分段常量温度/密度以每段解析传播为对照，检查段间连续及合并相同驱动段后等价。未来变驱动测试应独立比较积分精度，并拒绝域外驱动与截断的速率数据。

| 验收用例 | 参考及证据 |
|---|---|
| 外加电子密度与合成频率恒定、两个方向均存在 | 合成频率 a=4 s⁻¹、b=1 s⁻¹，初始离子分数 0.2，稳态 0.8。比较闭式解、矩阵指数和现有 `solve_population`。每个时点核对总氩和非负性。 |
| 单向与全零极限 | 合成频率 (4, 0)、(0, 1)、(0, 0)。前两组验证稳态极限与瞬态一致。全零保持初值，稳态唯一性检查拒绝。前三种轨迹在 30 个弛豫时间后按解析值收敛。 |
| 多态和独立证据 | 后续需验证同电荷态的辐射及碰撞守恒、跨电荷态的一进一出、态投影和总粒子对账，比较合适的 ADF11 电荷态有效模型。只有通过两态合成对照的代数实现不能代替经审查的逐态速率或放电验证。 |

本轮用 [已有中性/离子储库](../src/arspectwin/kinetics/neutral_ion.py) 和 [合成回归](../tests/test_neutral_ion.py) 实测前两项。离子池为聚合状态，不能从中发布 Ar II 逐态光谱。后续状态分辨算子由现有 `ScientificModelSpec` 声明，进入既有 `ScientificTaskRegistry` 与能力登记。通过 L1 速率和布居契约向现有光谱、仪器与归档链路提供结果，继续使用 `SpectrumV2`。

## 5. 负责人待决事项与开放门槛

| 决定 | 证据与准入标准 | 当前 |
|---|---|---|
| 数据使用 | 对具体 OPEN-ADAS 文件获得书面协议，确认使用主体、项目集成、可访问位置、派生数据和分发范围。核验 LXCat/NIST 原清单及新增用途。 | 许可待确认，保持候选元数据。 |
| 状态与过程覆盖 | 明确目标 Ar I/Ar II 态集、光谱线、所需跨态电离和复合。参与计算的初末态具有已审的唯一映射。低电荷 RR/DR 缺口和可能的三体过程由负责人裁决。 | Ar II 目标上态和低电荷复合证据未闭合。 |
| 科学假设及独立速率验证 | 指定温度、密度、电子分布和压力范围，确认外加电子浴或后续电荷闭合的假设，核对 Ar III、输运和壁损失影响。表格通过单位、节点、插值、阈值、无外推、详细平衡和重复计入审查，保留独立复核。 | 两态 E0 设计和合成数值对照可审阅。真实动力学参数无批准。 |
| 软件与科学发布门槛 | 新算子在固定提交通过独立复审、旧模型回归与解析对照。科学验证分级记录。只有资料和模型假设获批后才进入耦合 CR 正式实现。 | 层次 D `BLOCKED`。 |

后续只读复核与许可申请草稿见 [V0.10-E 后续：低电荷复合来源核对与 OPEN-ADAS 许可申请草稿](V010E_LOW_CHARGE_RECOMBINATION_LICENSE.zh.md)。

合并收口（2026-12-20）：本文随 [PR #38](https://github.com/linkeyFuns/ArSpecTwin/pull/38) 合入 `main @ 64b911e`；层次 D 仍 `BLOCKED`。
