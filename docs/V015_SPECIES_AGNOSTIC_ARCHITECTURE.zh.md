# V0.15 战略纠偏：物种无关的通用等离子体光谱科学架构

日期：2026-12-21。基线：`main @ 6957e89`。分支：`codex/v015-species-agnostic`。
本阶段暂停平台化与新工作流扩张，优先纠正 Ar 作为架构物种边界的问题；所有验证使用原创合成夹具，不下载或导入受限真实数据，不宣称 E4–E6。

## 1. 战略纠偏报告

### 1.1 定位结论

ArSpecTwin 的首要目标是科学严谨、架构统一、可扩展的低温等离子体光谱计算软件与虚拟仪器系统，而不是综合科研管理平台或跨软件集成。Ar I/Ar II 与既有 N₂ 路径都是**参考预设与参考实现**，其物理参数、算符实现和谱线数据可以继续作为已验收能力保留，但不得继续占据通用层类型和配置维度的边界。

### 1.2 发现的架构偏差

| 偏差 | 实际表现 | 本轮处理 |
|---|---|---|
| 封闭物种枚举 | `scientific_spec.py::SpeciesId = Literal["Ar I","Ar II","N2"]` | 改为严格模式校验的物种标签类型（`species_contract.SpeciesId`），目录中声明任意元素/非负电荷态物种（负离子与电子伪物种暂不支持） |
| Ar 专用 Boltzmann 参数 | `ar_ii_to_ar_i_*`、`neutral_argon_density_m3`、`require_quasineutral_argon_only` | 新增物种无关 `SpeciesIndependentPopulationSpec`（每物种独立 Boltzmann 或给定能态布居）与通用粒子库存/电荷约束；旧 Ar 模型保留为兼容参考，不改其数值语义 |
| 组成与电荷约束绑定 Ar | 电荷平衡只在 `BoltzmannNeutralGasPopulationSpec` 中按 Ar I/Ar II 专用字段实现 | `ParticleInventorySpec` 按目录中物种 `charge` 计算净电荷密度 `sum(Z_i n_i) - n_e`，可选严格零净电荷门禁 |
| 预设反向约束模型 | `ScientificModelSpec` 校验依赖 `SCIENTIFIC_PRESETS_BY_ID[inferred]` 的 species/coupling | 通用模型按自身目录/组件/兼容性校验，预设仅声明为配置模板，不承担物理兼容性判断 |
| Ar/N₂ 专用混合模型 | `PrescribedArN2SuperpositionSpec` 是专用复合模型 | 通用多物种路径按目录与独立布居组件线性叠加；旧 Ar/N₂ 预设保留为参考兼容 |
| 耦合 CR 平行结构 | `AtomicKineticDataset`/`CoupledCRExperimentSpec` 使用独立物种/过程对象 | 新增严格 L0 适配器，把耦合 CR 数据集映射为统一物种目录（物种、粒子态、辐射跃迁、过程网络、来源）；求解器与准入/E3 门禁不变 |
| 仪器与物种耦合检查 | 已有仪器引擎按 `SpectrumV2` 工作 | 验证结果确认同一仪器可观测 He I/H I 单物种与混合源谱；本轮未在仪器层新增物种字段 |

### 1.3 边界保持

未修改任何已验证物理公式、数值算法、默认假设、科学容差或实验验证门禁；`src/arspectwin/spectra/contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`AR_COUPLED_CR_READINESS=blocked`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED` 不变。

## 2. 科学对象—方程—契约—算子—模块映射

| 科学对象 | 物理/数学定义 | 数据契约 | 计算算子/消费方 | 模块与层级 |
|---|---|---|---|---|
| 物种定义 | 元素 $Z_0$、电荷 $q$、粒子类型、可选质量 | `SpeciesDefinition` | 组成、目录与电荷平衡校验 | `simulate/species_contract.py`（L0 契约） |
| 粒子状态/能级 | 能量 $E_i$ [eV]、简并度 $g_i$、组态/项/J | `ParticleStateSpec` | 布居归一化、跃迁能量校验 | `species_contract.py`（L0） |
| 辐射跃迁 | 上/下态、波长、介质、Einstein $A$ | `RadiativeTransitionSpec` | 复用 `atomic_m1_spectrum` / `_line_radiance_for_convention` / `intrinsic_spectrum` | `species_contract.py` + `species_forward.py`（L2） |
| 数据来源 | 版本、访问日、SHA-256、许可、是否合成夹具 | `ScientificSourceSpec` | 来源哈希、阻塞与边界声明 | `species_contract.py`（L0） |
| 过程网络 | 反应物/产物态计量、电子变化、阈值、来源 | `ProcessStepSpec` + `SpeciesCatalogSpec.processes` | 目录构造时验证电荷守恒 | `species_contract.py`（L0/L1） |
| 独立给定布居 | 每物种有效 Boltzmann 上态柱密度或逐态柱密度 | `SpeciesIndependentPopulationSpec` | 通用正演算子 | `scientific_spec.py` + `species_forward.py`（L1） |
| 粒子库存/电荷 | $\rho_q/e = \sum_i Z_i n_i - n_e$ | `ParticleInventorySpec` | 目录校验与结果残差报告 | `species_contract.py` + `species_forward.py` |
| 通用光谱配置 | 物种、布居、时间、辐射、传输、表示五维正交 | `ScientificModelSpec`（新增 `species_general` 模板与可选 `species_catalog`） | `ScientificModelValidator`、`CapabilityRegistry`、`ScientificTaskDispatcher` | `scientific_spec.py` / `capability_registry.py` / `dispatcher.py` |
| 仪器观测 | 理想/参数化/标定三类模式；ILSF、响应、像素/计数链 | 既有 `VirtualInstrumentConfig`、`VirtualObservationResult` | `observe_steady_spectrum_with_virtual_instrument` | `instrument/virtual_twin.py` / `simulate/virtual_observation.py` |
| 实验准备接口 | 只读原始光谱 + 标定网格/介质/适用范围 | `research_preparation.py` | 读取、响应修正、理论比较、工作流 | `simulate/research_preparation.py` / `research_workflow.py` |

## 3. 通用模型设计与实际代码整改

### 3.1 新增/修改能力

- **严格类型化物种目录**（`species_contract.py`）：物种、粒子态、跃迁、来源、过程网络、库存、物种独立布居组件全部为 `StrictModel`，禁止无类型字典；目录校验唯一 ID、来源引用、态—物种一致、跃迁能量顺序、过程电荷守恒（含电子变化）。
- **物种无关布居模型**：`SpeciesIndependentPopulationSpec` 支持每物种 `boltzmann_upper_column` 或 `prescribed_state_population` 组件，可选 `ParticleInventorySpec`；明确给定布居不是自洽等离子体动力学。
- **统一 ScientificModelSpec**：`SpeciesId` 不再封闭枚举；新增目录驱动 `species_general` 能力/预设（能力名与预设元数据，不是旧平铺 `VirtualPhysicsRequest` 模板；旧平铺入口显式 422 拒绝该模式，必须走 `synthesize_spec` 全量 spec 入口）与能力记录（第 9 个能力/预设），`species_catalog` 仅在通用模型下允许，挂接旧模型时构造即拒绝；不兼容组合（非光学薄、非 manual 展宽、连续谱、分子耦合、无效组分/库存、混合跃迁介质、过程 kind 与电子变化或元素不守恒）在构造/预检阶段拒绝。
- **统一权威计算链**：`parameter_consumption.py` 新增算子 `species_general_independent`（支持 `source_grid_points` 与纯 Lorentz/高斯 manual 展宽）；`ScientificTaskDispatcher` 注册同一算子入口；`species_forward.py` 只复用已有线辐射率、线型、`SpectrumV2`、像素/计数原语，不引入新物理公式；服务响应透出 `evidence_level=E3` 与通用电荷残差。
- **耦合 CR 统一适配**（`species_kinetics_adapter.py`）：`kinetic_dataset_to_species_catalog` 把合成 `AtomicKineticDataset`（可选过程/跃迁子网）映射到统一目录；外部数据集必须经 `AdmittedKinetics` 准入对象才能映射，原始 external 数据集在适配器入口即被拒绝，且不宣称 E4–E6；速率表/单位/适用域尚未迁入目录并在限制中声明，求解器与合成 E3 边界不变。
- **仪器独立性**：未在仪器引擎中加入物种字段；测试验证同一通用谱接入理想与阵列仪器，同一阵列仪器观测 He I/H I 单物种与组合光谱。
- **OpenAPI/TypeScript**：同步再生成以反映 `SpeciesId` 从封闭枚举变为受限字符串与可选 `species_catalog`；其余 REST/CLI/前端工作流未扩张。

### 3.2 兼容性决定

- 旧 Ar I/Ar II/N₂ 预设、字段与数值路径保持不变；旧归档不因 `species_catalog` 缺省而改变序列化（`exclude_if=None`）或物理状态身份。
- 给定布居通用模型保留 `review_status=simulation_assumption_only`，不升级为生产模型，不替代真实原子数据准入。

## 4. 非 Ar（He I / H I）验证与数据来源核查

### 4.1 数据来源核查结论

- 仓库现有 Ar 原子快照的 NIST ASD 来源许可状态仍为 `unknown`（见 `docs/notes/l0_contract_20261203.md` 等）；LXCat 清单明确禁止再分发/商用。仓库未包含合法的 He I/H I 原始数据导出。
- 因此本轮**不导入真实 He I/H I 原子数据**：NIST ASD 的正式使用/再分发条款仍待负责人确认，真实 He I/H I 数据准入与独立审查留待 V0.16+。
- 非 Ar 架构验证只使用 `tests/test_v015_species_agnostic_architecture.py` 中原创合成夹具（587.6/447.1 nm 与 656.3/486.1 nm 示例线的合成参数、来源标记 `synthetic_fixture=true`），证据等级 **E3 合成软件闭环**，不是真实谱线数据或 E4–E6 验证。通用正演在当前阶段拒绝任何非合成来源目录。

### 4.2 已执行验证

- 同一 `ScientificModelSpec` → `evaluate_scientific_compatibility` → `resolve_operator_key` → `ScientificTaskDispatcher` → `VirtualLabService.synthesize_spec` 入口完成 He I + H I 目录驱动的正演；`line_counts={"He I":2,"H I":2}`，四个示例峰位均有正信号，物种分谱线性叠加等于总谱，归档/重放匹配。
- 与 Boltzmann 相对布居等价的逐态给定布居通过同一通用算子复现总谱（`rtol=1e-10` 内一致），验证布居归一化语义一致。
- 通用库存电荷平衡通过；不平衡电子密度被拒绝；过程网络电子变化与电荷守恒不一致被拒绝；非法组合（缺目录、uniform_slab、doppler、molecular_coupling）被拒绝。
- 同一理想仪器与同一参数化阵列仪器均可观测该源谱；同一阵列仪器可观测单物种与混合光谱，且输出不同。

## 5. 虚拟仪器独立性

- 仪器模型保持三类状态：`ideal_spectrum` 理想物理谱、`parametric` 参数化合成仪器、`calibrated` 实测标定（仅允许已标定/已审核参数，合成算子拒绝伪装）。
- 本轮验证：理想仪器输出 `ideal_physical_only`；参数化阵列仪器输出有限计数曲线且与理想结果不同；仪器层无物种分支或物种硬编码。
- 真实采集系统不在本仓库建设；观测与标定数据契约沿用 `experiment/intake.py`、`experiment/calibration_request.py`、`simulate/research_preparation.py` 的只读文件/清单/哈希规范。

## 6. 多软件连接边界与接口设计

| 软件 | 职责 | 本轮接口与约束 |
|---|---|---|
| spectro-acq | 实验仪器控制与光谱采集 | 不设为本项目运行依赖；仅消费其导出的原始光谱/元数据文件（通过研究准备 manifest 绑定哈希与只读校验） |
| spectra-platform | 光谱标准化与后处理 | 不设为本项目运行依赖；通过规范化准备包交换观测网格、响应/ILSF 标定网格、介质、单位、不确定度与适用域 |
| ArSpecTwin | 科学模拟、仪器孪生、参数诊断 | 提供 `research_preparation.py` / `research_workflow.py` 只读接口与证据归档；不重复建设采集/标准化系统 |

本轮不进行大型跨仓库集成、自动化科研管理或新工作流扩张；仅以独立合成夹具测试文件交换规范、阻塞原因与证据归档。

## 7. 交付分类矩阵

| 能力 | 已经实现 | 已经验证 | 尚待数据支持 | 仅完成设计 |
|---|---|---|---|---|
| 物种/粒子态/跃迁/来源/过程网络强类型契约 | 是 | 合成目录正反例测试通过 | 真实 He/H/NIST 谱线与过程数据许可未批准 | — |
| 物种无关给定布居正演（Boltzmann/给定能态） | 是 | He I/H I 合成正演、等价性、归档重放通过（E3） | 真实谱线数据未接入；非合成目录当前拒绝 | — |
| 通用电荷库存与电荷守恒 | 是 | 平衡通过/不平衡拒绝测试，残差在服务响应透出 | 真实放电粒子数数据未接入 | — |
| 耦合 CR 统一目录适配 | 是 | 合成耦合 CR 数据集映射、子网选择；外部原始数据被 `AdmittedKinetics` 拒绝 | 真实 Ar/He/H 动力学数据未准入 | 完整求解器接入 `ScientificModelSpec` 算子（保留现有耦合 CR 服务）为后续设计 |
| 统一能力/算子/参数消费 | 是 | capability 9 项、operator 8 类、预检拒绝测试 | — | — |
| 虚拟仪器三类状态与物种独立 | 既有实现保持 | 通用源谱理想/阵列观测测试 | 实测标定数据未提供 | 实测标定仪器与真实数据闭环为后续 |
| 多软件只读接口 | 既有 `research_preparation`/`research_workflow` | 既有测试保持 | 真实授权数据与外部软件联调未批准 | 跨仓库自动化集成暂缓 |
| 真实 He I/H I 数据与 E4–E6 | — | — | 是（许可、人工审查、标定/独立验证） | — |

## 8. V0.16–V0.20 开发路线

| 阶段 | 目标 | 关键验收 |
|---|---|---|
| V0.16 | He I/H I 合法真实数据接入准备与通用目录导入器 | 来源许可书面确认；NIST/其他公开源版本、哈希、许可与单位审查；导入器仅产生 E0/E1，真实数据暂不宣称科学验证 |
| V0.17 | 通用种群/动力学网络扩展 | 通用 CR/过程网络与 `ScientificModelSpec` 统一算子接入（ADR 批准后）；稳态/瞬态守恒、边界与独立参考对照；不解除真实动力学门禁 |
| V0.18 | 通用虚拟仪器标定与实验接口联调 | 实测标定仪器状态的真实校准/不确定度契约；spectro-acq / spectra-platform 文件交换端到端独立验证；原始数据只读与溯源 |
| V0.19 | He I/H I 与 Ar 参考实现的独立对照 | 独立数值/解析基准、适用域与失败拒诊覆盖；证据分级与阻塞原因报告；不替换既有 Ar 数值回归 |
| V0.20 | 稳定候选与独立复审 | Ruff/mypy、Python 3.12/3.13、Windows 回归、完整 CI、前端与 E2E；固定提交独立只读复审无未闭环 Critical/Required；未经负责人批准不发布 |

## 8.1 验证与审查记录（固定提交 `cfdb724`）

- 定向：V0.15 测试 4 passed；相关架构/模型/后端回归 67/43/32/19 passed；Ruff 全仓通过；mypy 505 文件无问题；19 项架构守卫 failed: 0；OpenAPI/TypeScript 一致；教材检查 PASSED；前端 lint/unit/build 通过。
- 远端：PR #47 CI run `50764131149`（quality 3.12、quality 3.13、frontend）success；workflow_dispatch full CI run `50767674292`（quality 3.12、quality 3.13、frontend、full）全部 success。
- 独立只读审查：首轮（`22a598c`）Critical 1 / Required 8（来源/准入边界、旧入口、目录挂接顺序、参数消费、响应证据/残差、覆盖夸大、行尾、过程校验与文档错误）→ `f8b6939` 部分整改；二轮复核发现旧平铺 `check-compatibility` 500 与证据等级口径不一致 → `665ecb2`/`cfdb724` 修复；最终固定提交 `cfdb724` 复核 **Critical 0 / Required 0 / Suggestion 2**。
- 冻结身份与门禁：`contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160` 不变；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`、`AR_COUPLED_CR_READINESS=blocked` 不变。

## 9. 回滚与未运行项

- 回滚：按提交回退 V0.15 变更即可；旧预设/旧归档与冻结契约未被修改。
- 未运行/限制：真实 E4–E6 未执行；真实 He I/H I 数据未导入；通用耦合 CR 仅完成目录适配，尚未替代或接入既有耦合 CR 工作台服务；物理展宽/自吸收/连续谱对通用物种暂不支持并在预检拒绝。
