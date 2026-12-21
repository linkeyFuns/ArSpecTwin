# ArSpecTwin 后续物种扩展与科研路线修订（V0.16–V0.20）

日期：2026-12-21。当前基线：`main @ 6957e89` + V0.15 PR #47 审查候选。定位：面向反应磁控溅射与 HiPIMS 的低温等离子体发射光谱计算、虚拟仪器与参数诊断（PVD 科研定位），不是通用光谱绘图或综合科研管理平台。

> 进展说明（2026-12-21，V0.16 实现阶段）：V0.15-R 与 V0.16-A/B/C 已按本矩阵完成通用目录/数据准入/通用物理数据扩展及 Al/Cu/Ar 混合原创合成 E3 验收；真实 Al/Cu 数据与逐态 CR 保持 `BLOCKED_DATA`，Ti 等暂缓。实际能力状态、验证证据与 V0.17 分子光谱准入计划见 [V0.16 报告](V016_AL_CU_SPECIES_ARCHITECTURE.zh.md)。

本次修订明确：

- 物种优先级：**Ar（既有基准）→ Al（通用能力迁移验证）→ Cu（新架构可扩展性验证）→ N、N₂ 及其离子**；**暂缓 Ti 及其他金属物种**。
- 新增物种必须扩展和完善已有科学计算能力，**不得仅实现低级简化光谱模型**，**不得为每个物种建立独立计算链、引擎或工作台**。
- 不得套用 Ar 的物理参数、速率数据、Stark/展宽常数或虚构动力学数据；数据不足的能力标记 `BLOCKED` 或 `EXPERIMENTAL_SYNTHETIC_ONLY`。
- 验收标准不是新增谱线/物种数量，而是既有科学计算能力能否在新增物种上得到科学合理、数值可靠、架构统一的继承与完善；保持 PVD 定位、工程质量门禁、E0–E6 证据等级与既有数值回归。

## 1. 全库物种—物理模型—计算算子—数据需求—验证状态矩阵

状态约定：`BASELINE` 既有回归基准；`REUSABLE` 算子/契约可跨物种复用；`EXTEND_REQUIRED` 需泛化或补齐类型化数据；`BLOCKED_DATA` 缺合法数据/许可；`EXPERIMENTAL_SYNTHETIC_ONLY` 仅合成实验性支持；`DEFERRED` 暂缓。`E3`/`E0` 等为当前证据级别，不代表 E4–E6。

| 物种 | 优先级 | 可复用通用能力 | 必要的物种特异扩展 | 数据需求（合法来源/许可/审查） | 当前验证状态 |
|---|---|---|---|---|---|
| Ar I / Ar II | 基准 | 全部既有 M1/M2 CR、Boltzmann、物理展宽、自吸收、连续谱、传输、虚拟仪器、反演 | 无新增；保持既有数值回归与冻结契约 | 既有 Ar NIST/ADF/LXCat 数据已按现有门禁管理；真实 E4–E6 仍待授权 | `BASELINE`（回归基准，既有 E2/E3；E4–E6 未执行） |
| Al I / Al II | 通用能力迁移验证 | 目录/粒子态/跃迁、给定布居通用算符、薄线线型、平板传输、`SpectrumV2`、虚拟仪器、归档/身份/反演 | 通用中性气体 Boltzmann 与配分函数；Al 质量/电离能/展宽参数；Al 多态/多电荷目录 | 能级/跃迁/`A`/不确定度、配分函数、电离能、极化率、Al-O/Ar碰撞/Stark 参数、碰撞激发/电离/复合数据；许可与人工审查未落实前只允许原创合成夹具 | `BLOCKED_DATA`（真实数据）；合成目录/给定布居可在 V0.16 验证 `E3` |
| Cu I / Cu II（必要时 Cu III 仅设计） | 新架构可扩展性验证 | 同上，重点验证多电荷态目录、给定布居、自吸收、虚拟仪器、归档 | Cu 多电荷/多谱线目录、配分函数、PVD 相关自吸收参数化、展宽/Stark 数据 | Cu 能级/跃迁/`A`/不确定度、配分函数、电离能、极化率、碰撞/复合数据与许可审查；禁止复用 Ar 参数 | `BLOCKED_DATA`（真实数据）；仅先以原创合成夹具验证扩展机制（V0.18） |
| N I / N II / N₂ / N₂⁺（及其离子） | 后于 Cu | 通用目录、给定布居、薄线/分子带、传输、虚拟仪器；既有 N₂ SPS 仅作参考预设 | 原子 N/离子 N 目录与过程；分子/离子带模型及耦合选择；统一多物种组成，不新建平行分子体系 | N/N₂ 原子与分子光谱、跃迁概率、能量/振转常数、碰撞/电离/复合数据；许可、来源与独立审查 | `DEFERRED`（排在 Cu 后）；既有 N₂ 参考预设保持 `BASELINE`，不宣称扩展已完成 |
| Ti 及其他金属 | 暂缓 | — | — | 不在本轮路线；未来须先完成资源与科学论证 | `DEFERRED` |

### 1.1 既有能力通用性与科学适用条件逐项审查

| 能力 | 现有权威实现 | 通用性判断 | Ar/Al/Cu 适用条件与缺口 | 处理策略 | 状态 |
|---|---|---|---|---|---|
| 给定布居（逐态/有效 Boltzmann 上态柱密度） | `simulate/species_forward.py::synthesize_species_independent_spectrum`、`spectra/atomic.py::atomic_m1_spectrum`、`species_general_independent` | 通用（目录驱动；仅合成目录当前准入） | 可直接承接 Al/Cu 合成/批准的目录数据；需要每物种真实能级、跃迁、光源不确定度；Boltzmann 上态归一化不需要全配分函数，但**不是自洽动力学** | 保持单一算子；按物种目录接入；真实数据需导入器与许可/人工审查 | `REUSABLE`（合成 E3 已由 He/H 验证；真实 Al/Cu `BLOCKED_DATA`） |
| 旧 Ar 中性气体 Boltzmann 宽波段 | `simulate/broadband_forward.py::calculate_vacuum_plasma_source`、`ar_boltzmann_broadband` | **Ar 专用**（质量、配分函数、Ar I/II 组成、连续谱离子基准、4s 覆盖、Stark 常数硬编码） | 不可把 `ar_ii_*`、Ar 质量 39.948 u、Ar 极化率/电离能直接用于 Al/Cu；需抽象物种无关的配分函数/组成/密度与仪器/展宽配置 | 泛化共享物理原语并保留 Ar 回归适配层，**不得复制 Ar 代码分支**；Al/Cu 真实参数须有来源与审查 | `EXTEND_REQUIRED` + `BLOCKED_DATA` |
| 稳态 CR（Maxwellian / 外部 EEDF） | `m2_forward.py`/`m2_public_source.py` + `m2_cr_steady_maxwellian`/`m2_cr_steady_eedf`；通用引擎 `kinetics/coupled_cr.py`、`atomic-kinetics/1`、`AdmittedKinetics` | 求解引擎与 `atomic-kinetics/1` 可跨物种；`m2` 入口的 15 态/139 过程与 Ar I 数据绑定 | Al/Cu 需完整态分辨过程网络（激发/退激发/电离/复合/辐射）、EEDF 适用域、逃逸因子与数据准入；缺任一通道必须阻塞，禁止置零/套用 Ar 速率 | 复用通用 `solve_coupled_cr_steady` 与 `AdmittedKinetics`；将通用 CR 接入 `ScientificModelSpec` 前需 ADR/负责人批准 | Ar `BASELINE`；Al/Cu `BLOCKED_DATA` |
| 瞬态 CR | `kinetics/transient_cr.py`（Ar I 15 态）、`kinetics/coupled_cr.py::evolve_coupled_cr_at_times`、`transient_ar_i_stiff_cr` | 通用刚性演化核心可跨数据集；现有瞬态入口受 Ar 数据与参数域绑定 | Al/Cu 需时间分辨率/脉冲驱动适用域、完整态网络与初值/库存/边界声明；受激/电离/复合不在当前 Ar 固定约化模型中的部分必须显式阻塞 | 复用通用演化与时间门控仪器；不新建瞬态引擎；数据不足标记 `BLOCKED` | Ar `BASELINE`；Al/Cu `BLOCKED_DATA` |
| 物理展宽（Doppler/van der Waals/Stark） | `spectra/broadening.py`、`broadband_forward.py` | **部分通用**：Doppler 公式可传 `emitter_mass_kg`，自然展宽通用；van der Waals 极化率/质心质量/Ar 参数与 Stark 半经验常数/电离能/核电荷硬编码 Ar I/II | Al/Cu 需各自质量、极化率、电离能、碰撞对参数/线宽数据；禁止套用 Ar 常数；缺数据不得宣称物理展宽可用 | 抽象物种/碰撞对/谱线级参数为严格类型化数据；通用公式复用，物种参数由目录/数据契约提供；无数据时仅允许 manual 展宽 | Al/Cu `EXTEND_REQUIRED` + `BLOCKED_DATA` / 实验性 |
| 自吸收与均匀平板传输 | `spectra/transfer.py::propagate_uniform_slab_on_grid`（通用）；`spectra/self_absorption.py::compute_uniform_slab_self_absorption`（通用公式）；`apply_ar_i_4s_density_override`（Ar 专用） | 传输/吸收系数公式对能级简并度、`A`、上下态密度通用；Ar 4s 覆盖是 Ar 特例；给定布居模式尚未普遍连接自吸收 | Al/Cu 需要配分函数/下态密度与上下态布居（PVD 亚稳态/共振态累积）；不套用 Ar 4s；需物种特异下态密度/库存数据 | 复用通用 slab 传输；以类型化物种下态密度/配分函数扩展；`apply_ar_i_4s_density_override` 保留为 Ar 兼容特例并记录退役条件 | `EXTEND_REQUIRED`（Al/Cu 数据 `BLOCKED_DATA`；合成密度可 `EXPERIMENTAL_SYNTHETIC_ONLY`） |
| 电子–离子连续谱 | `spectra/continuum.py::electron_ion_continuum_spectrum` | 自由–自由/自由–束缚数学式通用；`effective_ion_charge` 可传，但默认 `gaunt_ff=1.2`/`biberman_xi_fb=1.5` 为 Ar 校准假设、无子壳层边结构 | Al/Cu 需各离子电荷态/子壳层 Gaunt、`xi_fb`、电离阈值/边结构及适用域；缺数据不得套用 Ar 默认 | 保留通用连续谱公式；新增物种特异参数/能级边结构严格类型化数据；无数据时拒绝对 Al/Cu 开启连续谱 | Al/Cu `BLOCKED_DATA` / 实验性 |
| 辐射传输（薄/平板） | `spectra/transfer.py`、`forward.py`、`spectrum_v2` | 通用，物种无关 | 直接复用；需输入显式光学厚度与介质/网格一致 | 不新增重复实现 | `REUSABLE`（Ar 回归基准 + 通用 He/H 传输路径） |
| 虚拟仪器（理想/参数化/实测标定） | `instrument/virtual_twin.py`、`simulate/virtual_observation.py` | 通用；已验证同一仪器可观测不同物种/组合；物种类分支不存在 | 理想/参数化可直接复用 Al/Cu；`calibrated` 仍需实测标定数据/批准，不能伪造 | 保持三类状态与同一观测引擎；仅补物种无关回归测试与标定数据契约 | `REUSABLE`（理想/参数化 E3；实测标定 `BLOCKED_DATA` / E4 未执行） |
| 多观测/诊断/可辨识性 | `infer/unified_problem.py`、`identifiability`、`infer/uncertainty` | 通用数据契约与求解器 | 需要各物种前向模型与观测数据；不得为 Al/Cu 另建反演栈 | 复用统一问题/观测/不确定度/归档 | `REUSABLE`（数据准入后适用） |

### 1.2 本质通用 vs 物种特异过程

- **本质通用（应完善现有权威算子）**：线辐射率/光子能量与坐标换算、Voigt/仪器线型卷积、均匀平板辐射传输、粒子库存/电荷守恒代数、目录/来源/身份/五段式身份、归档/重放、虚拟仪器观测与诊断契约。
- **物种参数化但公式通用（以严格类型化数据/目录扩展，不复制链）**：Doppler 质量、配分函数、自然展宽、van der Waals 碰撞对参数、Stark 参数/线表、连续谱 Gaunt/`xi_fb`/边结构、中性气体 Boltzmann 组成与下态密度。
- **物种/数据特异（允许专用算子或数据契约，但必须复用 L0/L2/L4/L5 通用链）**：Ar I 15 态 M2 CR 与 Ar 4s 覆盖作为现有参考特例；Al/Cu 的完整动力学网络、Al-O/Ar 等碰撞体系与 PVD 亚稳态；N₂ 振转 band 系统（保留 N₂ 参考预设并逐步统一到多物种目录）。任何新专用算子必须声明守恒、单位、适用域、证据等级与独立对照；无数据的部分 `BLOCKED`。

## 2. 修订后的开发路线

### V0.16 全库矩阵、通用能力收敛与 Al 合成验证（优先）
- 产出/维护本矩阵与机器可读能力清单；完成 Al/Cu/N/N₂ 数据来源与许可盘点（仅元数据，不导入未获准数据）。
- 将 Ar 专用中性气体 Boltzmann/配分函数/组成抽象为物种无关类型化数据与算子，保留 Ar 回归等价适配；抽象展宽常量与连续谱默认参数为显式物种/谱线级数据，缺省时拒绝而非沿用 Ar 值。
- 通用 CR 目录到 `ScientificModelSpec` 的统一接入设计/ADR（获批前不改权威求解器）；将 `adapter` 通道门禁与 `AdmittedKinetics` 精确对齐。
- 以原创 Al I/Al II 合成目录验证给定布居、薄线、传输与仪器复用（E3）；不宣称真实 Al 数据或 E4–E6。

### V0.17 Al 通用能力迁移与 Ar 回归对照
- 在获得合法许可/人工审查后接入 Al 数据；若未获许可，保持合成夹具和 `BLOCKED` 状态，不阻塞通用开发。
- 用同一 `ScientificModelSpec → CapabilityRegistry → Dispatcher → VirtualLabService` 入口完成 Al 给定布居/上态柱密度正演、观测、归档与重放；与解析/独立参考对照（E2/E3）。
- 对缺数据的 Al 物理展宽、自吸收、连续谱和 CR 显式阻塞并给出缺失项，不套用 Ar 参数；Ar 全量数值回归保持不变。

### V0.18 Cu 可扩展性验证（PVD 重点）
- 先以原创合成 Cu I/Cu II 多电荷/多谱线目录验证多电荷组成、给定布居、自吸收（类型化下态密度）、虚拟仪器与归档，无独立计算链。
- 若 Cu 数据获批准，接入真实 Cu 数据并验证 PVD 相关共振/亚稳态自吸收与仪器观测；不足的 Stark/连续谱/CR 保持 `BLOCKED` 或 `EXPERIMENTAL_SYNTHETIC_ONLY`。
- 验收关注：同一通用算子是否无需复制代码即可处理多电荷与多物种组合；Ar/Al 回归不变。

### V0.19 N、N₂ 及其离子扩展
- 在 Cu 可扩展性验证通过后，推进 N I/N II、N₂/N₂⁺ 目录、分子/离子带模型与统一多物种组成；保留既有 N₂ SPS 参考预设的数值回归。
- 数据许可、来源、态映射与独立验证未满足时标记 `BLOCKED`；不新增平行分子计算体系或套用 Ar 速率。

### V0.20 稳定候选与独立验收
- 工程质量：Ruff、mypy、Python 3.12/3.13、Windows 回归、完整 CI、架构守卫、OpenAPI/TS、前端 lint/unit/build/E2E；固定提交独立只读复审无未闭环 Critical/Required。
- 科学质量：单位/坐标/配分函数/粒子数/电荷守恒/谱线积分/吸收与连续谱适用域完整；Ar 数值回归不变；Al/Cu 验证证据分级明确；失败/拒诊路径覆盖；不得降低容差或跳过范围。
- 软件/数据质量：数据与运行文件隔离；数据来源许可与人工审查可追溯；无平行权威计算体系；无未闭环重大问题；未经负责人批准不正式发布、不创建版本标签。
- Ti 及其他金属物种继续 `DEFERRED`，不在 V0.20 稳定候选范围内。

## 3. 验收标准（非谱线数量）

1. **科学继承性**：Al/Cu 通过同一科学数据契约、同一正演/观测/反演/归档入口获得结果，不复制物种专用引擎；给定布居不冒充自洽动力学。
2. **数值可靠性**：Ar 既有基准全部回归通过；Al/Cu 合成正演有解析/独立参考对照；守恒（元素、电荷、粒子数、光子能量/积分）与单位严格校验；容差不得降低。
3. **数据与证据边界**：真实数据只在许可、来源哈希、人工审查满足后接入；缺数据能力明确 `BLOCKED`/实验性；E3 不冒充 E4–E6；保持 `EXP-AR-v1.0.0`、层 D、`m2_eedf`、冻结 `contract_v2.py` 状态。
4. **架构收敛**：新增物种只增加严格类型化数据、必要目录/适用域或经批准的专用算子；通用物理过程继续由既有权威算子承担，预设仅作配置模板。
5. **可恢复性**：每阶段可独立回滚，原始/受限数据不入库，失败运行保留原因，验证可在干净环境复现。
