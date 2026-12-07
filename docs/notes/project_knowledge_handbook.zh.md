# ArSpecTwin 知识手册：从低温等离子体发射到可追溯反演

版本：2026-09-22。对象：准备阅读、修改或使用本仓库的研究生与合作者。本文是项目知识地图，不是实验操作规程，也不替代逐项物理输入评审。建议先读第 1–4 节建立物理图像，再读第 5–9 节理解代码与结果；已有 OES 基础的读者可直接从第 6 节开始。

## 1. 本项目究竟计算什么

ArSpecTwin 的观测量不是“等离子体温度”，而是光谱仪每个像素收到的计数。一个完整的正演有五层：

    放电条件与原子数据 → 激发态粒子数 → 本征谱线 → 仪器与探测器 → 像素计数
                                                                  ↓
                                                      参数拟合与可辨识性检查

逆问题从计数出发，寻找使正演结果与观测一致的参数。它能回答什么，取决于模型输入、标定和谱线所含的信息；“拟合曲线贴合”本身不能证明求得了真实电子温度或电子密度。项目当前聚焦中性氩原子 Ar I 的 4p→4s 可见—近红外候选谱线。12 条本地示例线位于 696.5431–912.2967 nm；一般光谱仪配置的几何波段为 200–1100 nm。后者是软件范围，前者是本次选线范围，并非完整 Ar I 谱。候选线绑定的处理快照来自 NIST ASD 5.12（2026-09-11 获取），文件 SHA-256 为 5a1c04be247515078c503109972ba6b2e819f90a54dbcda4a3b04ffa0788a28f；权利尚未审定，未随发行包分发。[绑定配置](../../configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml)、[项目状态](../progress.md)。

先区分四个经常混用的词。**发射率**是单位体积、单位立体角产生的功率；**辐亮度**是沿视线积分后的功率；**本征谱**尚未经过仪器；**像素计数**还包含收光、响应、曝光和电子学。它们不能直接画在同一纵轴上当作同一个量。

## 2. 必需的等离子体与原子物理

低温等离子体中的电子与重粒子通常不处于同一热平衡。电子能量分布函数（EEDF）决定电子以不同能量撞击 Ar 的概率；氩原子的激发态粒子数则同时受电子碰撞、辐射衰变、亚稳态输运和碰撞猝灭等过程影响。因此，谱线强度不是由单个“温度”普遍决定的。[Hagelaar 与 Pitchford 的 BOLSIG+ 论文](https://doi.org/10.1088/0963-0252/14/4/011)给出了由碰撞截面和电子 Boltzmann 方程计算速率系数的常用路线。

一个 Ar I 能级用能量 \(E_i\)、统计权重 \(g_i\) 和稳定 ID 表示。上能级 \(u\) 向下能级 \(l\) 自发辐射时，每次跃迁发出能量约为 \(hc/\lambda_{ul}\) 的光子，单位时间内单个上能级原子的该跃迁概率是 \(A_{ul}\)。NIST ASD 提供经评估的能级、波长和可用的跃迁几率；它**不提供本装置的 \(n_u\)**，因此不能把数据库中的相对强度直接当作本装置预测强度。[NIST ASD 5.12](https://physics.nist.gov/PhysRefData/ASD/Html/verhist.shtml)、[NIST 线表帮助](https://pml.nist.gov/PhysRefData/ASD/Html/lineshelp.html)。

在各向同性、光学薄条件下，沿视线的整线辐亮度为

\[
I_{ul}=\frac{hc}{4\pi\lambda_{ul}} A_{ul}
        \int_{\rm LOS}n_u(s)\,\mathrm ds .
\]

单位是 W m\(^{-2}\) sr\(^{-1}\)。如果粒子数密度在长度 \(L\) 上近似均匀，积分才可写成 \(n_uL\)。光学薄意味着这些光子可以基本不经再次吸收地逃出；有自吸收时，\(I_{ul}\) 不再简单正比于 \(n_u\)。此式及条件见 [NIST 发射谱线说明](https://www.nist.gov/pml/atomic-spectroscopy-compendium-basic-ideas-notation-data-and-formulas/atomic-spectroscopy)。代码中的对应函数是 [line_radiance](../../src/arspectwin/spectra/lines.py)。

更一般的视线辐射传输应同时计入发射与吸收：\(\mathrm dI_\lambda/\mathrm ds=j_\lambda-\alpha_\lambda I_\lambda\)。本项目没有求解吸收系数 \(\alpha_\lambda\)；只有相关谱线的光学深度 \(\tau_\lambda=\int\alpha_\lambda\,\mathrm ds\) 足够小时，才可退回上面的薄光学深度形式。某条线是否满足这一条件要按实际放电和视线检查，不能由“它在 Ar I 线表中”推出。[NIST FLYCHK 手册的辐射传输与光学深度定义](https://nlte.nist.gov/FLY/Doc/Manual_FLYCHK_Nov08.pdf)给出更一般的背景。

同一上能级的两条线，在光学薄、可比视线且完成相对响应校正时，整线辐亮度之比为 \(I_{u l_1}/I_{u l_2}=(A_{u l_1}/\lambda_{u l_1})/(A_{u l_2}/\lambda_{u l_2})\)。因此它们有助于检查选线、分支和响应，却不提供两个独立的上能级粒子数。反过来，不同上能级的线比对粒子数分布敏感，但也更依赖动力学模型。

## 3. 三层粒子数模型：M0、M1、M2

**M0：给定柱密度。**输入各上能级柱密度 \(N_u=\int n_u\,\mathrm ds\)，应用上一节的辐射公式。这是单位和辐射计算的基准，不回答激发态如何形成。

**M1：有限能级的有效 Boltzmann 参数化。**从已选跃迁提取互不重复的上能级集合 \(S\)，令

\[
p_u=\frac{g_u\exp[-E_u/\Theta_{\rm exc}]}
          {\sum_{j\in S}g_j\exp[-E_j/\Theta_{\rm exc}]},
\qquad N_u=N_Sp_u .
\]

\(\Theta_{\rm exc}=k_{\rm B}T_{\rm exc}\) 在接口中以 eV 表示，名称为 excitation_temperature_eV。分母**只含集合 \(S\)**，不是完整 Ar I 配分函数；改变选线集合就改变 \(N_S\) 的定义。这里既没有 Saha 电离平衡，也没有证明局域热平衡。因此 M1 的“激发温度”是有效谱线参数，**不是电子温度**，总上能级柱密度也**不是总氩密度**。其价值在于先建立一条可重复、可检查的多线正演基线。[M1 实现](../../src/arspectwin/spectra/atomic.py)。作为对照，[NIST 的 Saha–Boltzmann LIBS 模型](https://physics.nist.gov/PhysRefData/ASD/LIBS/libs-form.html)明确声明 LTE 适用条件，不能无条件套到非平衡放电。

**M2：约化碰撞—辐射（CR）稳态网络。**目前拓扑由一个基态储库、四个 4s 态和十个 4p 态构成。若过程 \(i\to j\) 的一阶速率为 \(r_{ij}\)，矩阵 \(M\) 在第 \(i\) 列扣去 \(r_{ij}\)，在第 \(j\) 行补入同量。计算的是

\[
\frac{\mathrm d\boldsymbol n}{\mathrm dt}=M\boldsymbol n,\qquad
M\boldsymbol n=0,\qquad \sum_i n_i=n_{\rm Ar,model}.
\]

这里“稳态”指所建过程达到粒子数收支平衡，不代表真实放电无时间变化。网络内的电子碰撞速率采用 \(r_{ij}=n_e k_{ij}(E/N)\)；\(n_e\) 与约化电场 \(E/N\) 是输入，\(k_{ij}\) 来自外部速率表。程序仅在表内做对数—对数插值，**不在每次 M2 正演时求解 EEDF**。波尔兹曼求解器及截面来源必须随速率快照保存。[速率接口](../../src/arspectwin/kinetics/config.py)、[插值](../../src/arspectwin/kinetics/rates.py)、[矩阵求解](../../src/arspectwin/kinetics/system.py)。

M2 同时加入 4p→4s 自发辐射。四个 4s 态各需一个返回基态储库的有效一阶弛豫率；它可能概括扩散、壁面损失或猝灭，但**不是从普适常数推得的速率**。该输入取决于装置与工况，仓库不提供默认物理数值。4s→4p 逐级激发、电子退激发等过程有独立开关；默认关闭不等于物理上可忽略。[拓扑](../../configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml)、[弛豫输入合同](../models/effective_4s_relaxation.md)。[Nikolić 等的 Ar 实验与动力学分析](https://doi.org/10.1063/1.4905611)显示这些过程的相对作用随条件变化。

当前 M2 是**闭合的中性粒子子网络**：转移只在已建状态间重新分配粒子数。电离会把粒子移出该网络；没有离子及源项闭合时，程序拒绝这样的开放损失。该约束防止把一个数学上不可闭合的稳态错误包装成物理结果。[BOLSIG+ 导入器](../../src/arspectwin/kinetics/bolsig.py)现须接收显式拓扑、核对其原子快照身份，并将激发过程的源态设为拓扑中的基态储库（当前为 **ar-i-ground**）；不会改动截面或速率数值。接口可接通不等于 M2 物理输入已获审查。[求解器](../../src/arspectwin/kinetics/reduced.py)。

## 4. 截面、EEDF 与速率系数

截面 \(\sigma_{ij}(\varepsilon)\) 的单位是 m\(^2\)，描述给定电子能量 \(\varepsilon\) 下某碰撞过程的有效概率尺度。速率系数 \(k_{ij}\) 的单位是 m\(^3\) s\(^{-1}\)，本质上是对电子能量分布求平均的 \(\langle \sigma_{ij}v\rangle\)。电子密度乘以速率系数后才成为单个目标粒子每秒经历该过程的一阶速率。**截面表、速率表和一阶速率是三种不同数据**，不能互换单位。

EEDF 不必是 Maxwell 分布。BOLSIG+ 一类求解器在所声明的碰撞集、气体组成、温度及近似条件下求 EEDF，再产生随 \(E/N\) 变化的 \(k_{ij}\)。LXCat 是多个贡献者数据库的平台；同一 Ar 的不同完整截面集也可能不同，不应把来源混合后仍称作单一数据集。[BOLSIG+ 原始论文](https://doi.org/10.1088/0963-0252/14/4/011)、[LXCat 项目论文](https://doi.org/10.1002/ppap.201600098)。本仓库已有 Puech Ar 截面集的本地解析与 14 个基态激发目标映射，但外部求解器运行与 4s 弛豫证据仍是分开的工作；合成测试速率不能用于氩等离子体物理预测。[数据边界决策](../decisions/ADR-0002-reduced-cr-topology-and-rate-boundary.md)、[进度](../progress.md)。

## 5. 从本征线形到探测器

本征谱使用归一化 Voigt 线形 \(V\)：\(I_\lambda(\lambda)=\sum I_{ul}V(\lambda-\lambda_{ul})\)。高斯标准差和洛伦兹半高半宽由输入指定；代码**没有**从气体温度、压力或电子密度计算 Doppler、碰撞或 Stark 展宽。仪器线扩散函数（ILSF）是另一层：一般光谱仪采用可随波长变化的伪 Voigt 函数。把本征宽度与 ILSF 宽度混成一个“测得线宽”，会使参数解释出错。[NIST 线形说明](https://physics.nist.gov/Pubs/AtSpec/node20.html)、[本征线形实现](../../src/arspectwin/spectra/lines.py)、[通用仪器实现](../../src/arspectwin/instrument/general.py)。

按目前代码的顺序，先乘相对响应 \(R\)，再应用仪器核 \(K\)，最后对像素波长区间积分：

\[
\mu_p=tC\int_{\lambda_{p,-}}^{\lambda_{p,+}}
\int K(\lambda\mid\lambda')R(\lambda')I_\lambda(\lambda')
\,\mathrm d\lambda'\,\mathrm d\lambda+tD_p .
\]

\(\mu_p\) 是线性期望计数，\(t\) 为曝光，\(C\) 包含收光几何与能量—计数换算，\(D_p\) 为暗计数率。响应与卷积一般不对易，不能任意交换。数值上，像素积分采用局部线性插值加梯形积分；有限波段边缘和截断线翼可能损失能量，因此网格、线翼支撑和吞吐量需要审计。[像素积分说明](pixel_integration_local_quadrature.zh.md)、[谱通量审计](simulation_spectral_throughput_audit.zh.md)。

若启用随机采样，程序在期望计数上施加 Poisson 涨落和高斯读出噪声，然后可施加宇宙线事件、满阱截断、简单非线性、ADC 量化和坏像素掩码。确定性期望计数与一次随机观测必须分开看；换一个随机种子会改变后者，不能据此断言物理模型变了。[探测器实现](../../src/arspectwin/instrument/detector.py)、[通用光谱仪](../../src/arspectwin/instrument/general.py)。通用配置中的平坦响应、0.5 nm ILSF FWHM、0.1 s 曝光等均标为**模拟假设**，不是实测标定。[仪器配置](../../configs/instruments/generic_silicon_oes_v1.yaml)。

## 6. 反演、误差和可辨识性

把所有有效像素写成向量，正演关系为 \(\boldsymbol y=\boldsymbol f(\boldsymbol\theta)+\boldsymbol\epsilon\)。参数 \(\boldsymbol\theta\) 可包含 M1 的有效激发能量尺度、选中上能级柱密度和本征宽度，或 M2 的 \(E/N\)、\(n_e\)、总氩密度及视线长度；哪些参数可被同时辨认，必须由数据与标定共同决定。[M1 计数反演](../../src/arspectwin/infer/m1_counts.py)、[M2 前向接口](../../src/arspectwin/infer/experimental_m2.py)。

在独立高斯误差近似下，权重残差为 \(r_p=(f_p-y_p)/s_p\)，WLS 最小化 \(\sum_p r_p^2\)。MAP 还加入明确给定的参数先验项；先验能使优化数值稳定，但不意味着数据独立识别了该参数。对相关误差，实验接口要求 \(\Sigma=\operatorname{diag}(\sigma_{\rm count}^2)+\Sigma_{\rm cal}\) 的完整校准协方差，并以 Cholesky 分解计算高斯负对数似然；缺少经审查的方差或完整校准协方差时，不会把假设权重当作实验权重。[WLS](../../src/arspectwin/infer/wls.py)、[MAP](../../src/arspectwin/infer/map.py)、[实验似然](../../src/arspectwin/infer/experimental.py)。

局部可辨识性通过 Jacobian \(J_{p j}=\partial f_p/\partial\theta_j\) 检查。把各像素按不确定度缩放后，奇异值分解可指出哪些参数组合改变谱形、哪些几乎不改变。若 \(J^\mathsf{T}\Sigma^{-1}J\) 秩不足，局部协方差不能可靠求逆；即使满秩，奇异值很小或参数强相关，也可能有很大的不确定度。代码另有 profile 扫描和多起点拟合，以检查非线性与局部最优。[局部诊断](../../src/arspectwin/identifiability/local.py)、[profile](../../src/arspectwin/identifiability/profile.py)、[多起点](../../src/arspectwin/infer/multistart.py)。

本项目已有一个重要经验：模拟谱线“看得见”不等于有效激发温度“测得准”；本征宽度还会与 ILSF 宽度混淆。选线时需看**独立上能级的能量跨度**、相对响应、线间重叠和计数水平，而不只看峰高。局部 Fisher 判据也只是选定模型及噪声假设下的近似，不是实验精度担保。[选线审计](../decisions/ADR-0022-m1-line-selection-energy-audit.md)、[仪器扰动与偏差](../decisions/ADR-0025-m1-synthetic-instrument-mismatch-bias.md)、[项目状态](../progress.md)。

## 7. 软件架构：在哪里找什么

仓库是 Python 包，入口是 [arspec 命令行](../../src/arspectwin/cli.py)，依赖和开发检查见 [pyproject.toml](../../pyproject.toml)。算法放在 src/arspectwin 下，配置在 configs 下，决策及方法文档在 docs 下；报告与数据产物在 reports 或指定的新目录中。Notebook 可以调用包函数，但不承载唯一算法实现。[仓库规则](../../AGENTS.md)。

| 层 | 主要模块 | 输入 → 输出 | 阅读重点 |
| --- | --- | --- | --- |
| 数据契约 | [schemas.py](../../src/arspectwin/schemas.py)、[atomic](../../src/arspectwin/atomic) | 原始 NIST/LXCat 文件 → 有稳定 ID、来源和哈希的快照 | 空气/真空波长、观测/Ritz 波长、能级映射、权利状态 |
| 动力学 | [kinetics](../../src/arspectwin/kinetics) | 拓扑 + 速率 + 条件 → 各状态 \(n_i\) | 过程开关、闭合条件、矩阵秩、残差 |
| 本征光谱 | [spectra](../../src/arspectwin/spectra) | \(n_u\)/\(N_u\) + 原子跃迁 → \(I_\lambda\) | 单位、谱线面积、同上能级共用粒子数 |
| 仪器 | [instrument](../../src/arspectwin/instrument) | 本征谱 + 仪器参数 → 期望/采样计数与掩码 | 响应、ILSF、像素积分、噪声和饱和 |
| 批量模拟 | [simulate](../../src/arspectwin/simulate) | 参数设计 + 正演 → 数组、清单、数据卡 | 随机种子、QC、失败保留、内容哈希 |
| 反演诊断 | [infer](../../src/arspectwin/infer)、[identifiability](../../src/arspectwin/identifiability) | 观测 + 正演 → 拟合、残差、灵敏度 | 先验、权重、边界、条件数 |
| 实验边界 | [experiment](../../src/arspectwin/experiment)、[gates](../../src/arspectwin/gates) | 只读实验文件 + 标定 → 待审观测/前向试算 | 人工审核与机器通过严格区分 |

采用“数组函数 + 带验证的数据对象 + 命令行工作流”的设计有两个原因。一是物理量及单位可在边界处检查，避免把 nm 当 m、把体密度当柱密度；二是同一数值核心能被单元测试、批量模拟和未来实验数据接口复用。Pydantic 结构禁止未知字段，避免配置拼写错误被静默忽略。[数据契约](../../src/arspectwin/schemas.py)。

## 8. 数据身份、数值可靠性和测试分别证明什么

外部物理数据进入计算前，必须记录**来源、版本、访问日期、内容 SHA-256、权利状态**。哈希回答“这是否同一份字节内容”，不回答“它是否正确、是否适用于本工况”。原子快照有 NIST 来源与稳定能级/跃迁 ID；速率快照还需标明贡献者数据库、碰撞截面哈希、外部 Boltzmann 求解器版本、输入/输出哈希和 EEDF 假设。人工审核是独立步骤。[原子数据契约](../../src/arspectwin/schemas.py)、[速率快照契约](../../src/arspectwin/kinetics/config.py)、[物理输入审核决策](../decisions/ADR-0007-physical-input-human-review-boundary.md)。

数值检查与物理检查不能混写。谱线面积、极限线形、像素积分和 CPU 后端一致性属于**公式/实现测试**；源网格细化、ILSF 尾部截断与谱通量审计属于**离散化误差检查**；合成参数恢复、过程消融和灵敏度属于**规定假设下的软件行为**；真实谱线、真实标定和跨工况比较才可能进入**实验物理评价**。每一层可暴露不同错误，但后一层不能由前一层自动替代。[网格收敛](../m1/m1_source_grid_convergence.md)、[ILSF 尾部](simulation_ilsf_tail_accuracy.md)、[通量审计](simulation_spectral_throughput_audit.zh.md)。

稳态线性系统还有特有检查：矩阵应具有与约束相容的秩，解不应出现显著负粒子数，代回 \(M\boldsymbol n\) 的残差应足够小。一个数学上收敛但违反这些条件的解不能当作谱线输入。批量执行把每个样本标为 success、qc_failed 或 model_failed，保留失败原因、随机种子及探测器掩码；不因失败而默默删除样本。[稳态求解](../../src/arspectwin/kinetics/system.py)、[批量合同](../../src/arspectwin/simulate/batch.py)。随机种子保证软件复现，不把随机观测变成实验数据。

## 9. 先看模拟，再接实验：可执行阅读路线

第一步，读 [正演物理模型短文](forward_physics_model.zh.md)，然后阅读 [本征谱核心](../../src/arspectwin/spectra/lines.py)和 [通用仪器](../../src/arspectwin/instrument/general.py)。确认每层的输入单位：能级和激发尺度用 eV；核心波长用 m；体密度用 m\(^{-3}\)；柱密度用 m\(^{-2}\)；约化场表用 Td；计数与辐亮度不是同一单位。

第二步，按 [README](../../README.md) 建立环境、运行测试，并检查配置。若已在本机**合法取得并登记** NIST Ar I 快照，可用命令行生成一个新的 M1 预览目录；下面的原子文件路径是占位路径，不能用虚构数据替代：

    .venv\Scripts\arspec simulate preview-m1 configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml <经审核的原子快照.yaml> configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml <新的输出目录>

预览包含本征谱、仪器计数图、SI 数组及输入哈希。输出目录不能覆盖；校验命令只查产物完整性，不审定物理假设。若缺少可用原子快照，应先读 [NIST 导入接口](../../src/arspectwin/atomic/nist.py)与 [实验前预览说明](pre_experiment_code_ready.md)，不要把测试 fixture 改名当成氩谱。

第三步，理解 M2 时先看 [拓扑 YAML](../../configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml)，再沿着“[LXCat 解析](../../src/arspectwin/atomic/lxcat.py) → [外部 BOLSIG+ 表导入](../../src/arspectwin/kinetics/bolsig.py) → [速率插值](../../src/arspectwin/kinetics/rates.py) → [CR 求解](../../src/arspectwin/kinetics/reduced.py) → [M2 全链](../../src/arspectwin/simulate/m2.py)”阅读。当前合成 M2 压力测试检验接口与消融，不代表物理 Ar 谱。[M2 全链审计](../m2/m2_forward_stress_audit.zh.md)。

第四步，真实数据到来时走单独通道：原始文件只读接收 → 人工批准 → 与样品严格匹配的暗场预处理 → 仪器标定和电子学配置 → 方差/完整标定协方差 → 正演残差 → 冻结的评价规则。系统保留饱和、坏点、宇宙线与负暗扣计数，不用“删掉异常点”代替状态记录；未准备好的似然会明确阻塞。[实验数据接收](experimental_data_intake.md)、[预处理代码](../../src/arspectwin/experiment/preprocess.py)、[实验似然决策](../decisions/ADR-0014-experimental-likelihood-boundary.md)。目前实验目标值接口默认不授权科学反演，调试开关也不构成实验批准。[目标值保护](../../src/arspectwin/infer/experimental_objective.py)。

## 10. 读图、读参数与常见误解

读一幅模拟谱图，先确认它画的是**本征谱密度**、**整线辐亮度**、**线性期望计数**还是**随机采样计数**；再查波长介质、横轴单位、谱线集合、仪器响应和曝光。峰高同时受 \(n_u\)、\(A_{ul}\)、线宽、ILSF、响应和像素宽度影响；不能仅凭峰高说某能级粒子数较多。满阱后的平顶不是谱线物理形状。[预览说明](pre_experiment_code_ready.md)。

读一个反演结果，先问：用了哪些像素和掩码？噪声方差从哪里来？哪些参数碰到边界？Jacobian 有无接近零的奇异值？改变响应或 ILSF 假设后参数是否漂移？所有失败尝试是否保留？如果这些答案缺失，即便残差很小也不能把参数解释为稳定的物理量。

本项目目前**不**自洽求解放电电场、电子密度、EEDF、空间分布、时间演化、辐射传输或分子/连续谱；M2 开放电离损失也未闭合。自吸收、气体杂质、装置几何、未标定的相对响应及错误的空气/真空波长约定都可能使简单模型偏离实验。研究级结论必须说明条件与排除项，而不能用“AI 模型已验证”概括。[M2/G2 阶段门](../decisions/ADR-0006-m2-g2-readiness-gate.md)。

## 11. 最小术语表

| 术语 | 在本项目中的准确含义 |
| --- | --- |
| Ar I | 中性氩原子的光谱；不等于 Ar II 离子谱。 |
| OES | 被动采集发射光；本身不直接测量电子温度。 |
| \(A_{ul}\) | 单个上能级原子每秒沿 \(u\to l\) 自发衰变的概率。 |
| 上能级柱密度 \(N_u\) | 沿视线积分的 \(n_u\)，单位 m\(^{-2}\)。 |
| \(T_{\rm exc}\) | M1 的有效激发分布参数，绝不自动等于 \(T_e\)。 |
| EEDF | 电子能量分布；其形状影响电子碰撞速率。 |
| \(E/N\) | 约化电场，\(N\) 指中性粒子数密度；速率表横轴以 Td 表示。 |
| CR | 碰撞—辐射粒子数收支；本项目 M2 是约化、稳态、闭合中性网络。 |
| ILSF | 仪器线扩散函数；不同于本征物理线形。 |
| 可辨识性 | 给定模型、噪声和观测，参数变化是否留下可区分的信号。 |
| 数据来源哈希 | 锁定文件内容，不替代科学适用性或许可审查。 |

## 参考与边界说明

外部资料核对于 2026-09-22；链接只支持概念和方程，不表示已把相应数据库数值纳入发行包。

1. NIST, [Atomic Spectroscopy: spectral lines and radiance](https://www.nist.gov/pml/atomic-spectroscopy-compendium-basic-ideas-notation-data-and-formulas/atomic-spectroscopy)、[Spectral Line Shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html)、[ASD version history](https://physics.nist.gov/PhysRefData/ASD/Html/verhist.shtml)。
2. Hagelaar, G. J. M. & Pitchford, L. C. (2005), *Plasma Sources Science and Technology* 14, 722–733, [doi:10.1088/0963-0252/14/4/011](https://doi.org/10.1088/0963-0252/14/4/011)。
3. Pitchford, L. C. et al. (2017), “LXCat: an Open-Access, Web-Based Platform for Data Needed for Modeling Low Temperature Plasmas,” [doi:10.1002/ppap.201600098](https://doi.org/10.1002/ppap.201600098)。
4. Nikolić, M. et al. (2015), “Measurements of population densities of metastable and resonant levels of argon using laser induced fluorescence,” *Journal of Applied Physics* 117, 023304, [doi:10.1063/1.4905611](https://doi.org/10.1063/1.4905611)。
5. NIST, [FLYCHK User Manual: radiative transport and optical depth](https://nlte.nist.gov/FLY/Doc/Manual_FLYCHK_Nov08.pdf)。
