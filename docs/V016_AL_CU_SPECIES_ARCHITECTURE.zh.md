# V0.15-R / V0.16 Al、Cu 物种扩展与统一科学计算架构报告

日期：2026-12-21。基线：`main @ 6957e89` + V0.15 分支 `codex/v015-species-agnostic`（PR #47 未合并）；PR #46 仍为未合并的归档加固分支。本报告对应连续开发阶段 **V0.15-R → V0.16-A（Al）→ V0.16-B（Cu）→ V0.16-C（跨物种与虚拟仪器验收）**，未修改已验证物理公式、数值算法、默认假设、科学容差、实验门禁或冻结契约 `contract_v2.py`（blob `7a450905fba892d1a7f920458a69256384c46160`），未导入任何真实 Al/Cu/N 数据，未合并或发布。

## 1. 全库科学能力矩阵

状态约定：`BASELINE` 既有回归基准；`IMPLEMENTED_SYNTHETIC` 已通过统一通用算子以原创合成夹具验证；`BLOCKED_DATA` 缺合法真实数据/许可/科学审查；`DEFERRED` 暂缓。`E3` 为合成软件闭环，不代表 E4–E6。

| 物种 | 物理模型 | 计算算子 | 所需数据 | 适用域 | 当前实现 | 验证等级 |
|---|---|---|---|---|---|---|
| Ar I / Ar II | 既有宽波段 Boltzmann、物理展宽、自吸收、连续谱、15 态稳态/瞬态 CR 与 N₂ 独立叠加 | `ar_boltzmann_broadband`、`m2_cr_steady_maxwellian`、`m2_cr_steady_eedf`、`transient_ar_i_stiff_cr`、`ar_n2_independent_superposition` | 既有 NIST ASD 快照、Ar 速率数据、既有 Ar 展宽/连续谱假设；真实 E4–E6 仍需授权 | 既有 Ar 可执行域与冻结门禁 | 既有实现保持，回归不变；未修改公式/常数 | `BASELINE`（既有 E2/E3） |
| Al I / Al II（合成目录） | 给定布居（逐态/上态 Boltzmann/显式配分函数归一化）、薄线/均匀平板自吸收、Doppler/自然/vdW/线级 Stark、电子–离子连续谱、虚拟仪器、参数扫描、合成单组分恢复 | `species_general_independent`（同一通用链路） | 物种、能级、跃迁 A/波长/不确定度、显式 `physics_data`（质量/电离能/核电荷/极化率/碰撞对/线级 Stark/连续谱参数）、粒子库存 | 合成夹具 430–680 nm 窗口；`manual` 或 `physical_plasma`；光学薄或 `uniform_slab` | 已接入统一 `ScientificModelSpec → CapabilityRegistry → Dispatcher → VirtualLabService`；`species_general_al_synthetic` 模板 | `IMPLEMENTED_SYNTHETIC`（E3；真实 Al 数据 `BLOCKED_DATA`） |
| Cu I / Cu II（合成目录） | 同 Al 通用能力；多电荷/多物种组成与库存、独立叠加、虚拟仪器、参数扫描 | `species_general_independent`（同一实现，无 Cu 专用分支） | 同 Al；真实 Cu 数据与 PVD 相关 Stark/自吸收/碰撞数据待许可与审查 | 同 Al 合成窗口 | 已通过 `species_general_cu_synthetic` 模板和混合基准验证；无新增求解器/工作台 | `IMPLEMENTED_SYNTHETIC`（E3；真实 Cu 数据 `BLOCKED_DATA`） |
| Ar I + Al/Cu 独立叠加（合成） | 光学薄独立给定布居叠加；非自洽多物种动力学；统一仪器观测 | `species_general_independent` | 合成 Ar/Al/Cu 目录、来源与物理数据 | 430–680 nm 合成基准 | `ar_al_synthetic`、`ar_cu_synthetic`、`species_general_al_cu_synthetic` 与跨物种/仪器/归档测试 | `IMPLEMENTED_SYNTHETIC`（E3） |
| N I / N II / N₂ / N₂⁺ 及分子带 | 原子/离子目录、分子振转带与耦合选择；既有 N₂ SPS 保留参考预设 | 既有 N₂ 参考算子 + 待扩展通用物种目录 | N/N₂ 原子分子光谱、跃迁概率、振转常数、碰撞/电离/复合数据及许可 | 尚未开放扩展物种域 | 仅既有 N₂ SPS/三重态参考实现保持；多元素物种契约可表达 N₂/N₂⁺/NO/AlN | `DEFERRED`/`BLOCKED_DATA`（真实扩展未实施） |
| Ti、Cr、W、Mo 及其他金属 | — | — | 资源、数据许可与科学论证 | 不在本轮路线 | 不实现 | `DEFERRED` |

## 2. Ar、Al、Cu 科学模型与数据准入矩阵

| 物种/数据项 | 当前科学模型 | 数据来源与许可 | 科学审查状态 | 状态映射/单位/适用域/不确定度 | 准入结论 |
|---|---|---|---|---|---|
| Ar I / Ar II | 既有参考模型与回归基准 | 既有仓库 NIST 快照；许可状态按既有记录（unknown/受限边界保持） | 既有审查记录，不升级 | 既有状态映射与哈希；E4–E6 未执行 | 保持 `BASELINE`，不改门禁 |
| Al / Cu 谱线与能级 | 通用给定布居/自吸收/展宽/连续谱模型 | 本轮仅原创合成夹具（`scientific_review_status='synthetic_fixture'`，明确非真实 NIST 数据） | 不冒充真实数据审查；真实许可待负责人确认 | 合成目录声明单位、适用域（合成验证）、不确定度缺失声明、状态 ID 映射 | 合成 `IMPLEMENTED_SYNTHETIC`；真实数据 `BLOCKED_DATA` |
| Al / Cu 展宽与连续谱参数 | 通用公式读取 `species_catalog.physics_data` 的严格类型化记录 | 合成夹具明确标注 synthetic；真实来源未获许可 | 缺失时失败关闭，不回退 Ar 常数 | 每条记录含 source、units、applicability、uncertainty_declaration；线级 Stark、碰撞对与连续谱记录分别校验 | 合成可运行；真实 `BLOCKED_DATA` |
| Al / Cu 稳态与瞬态 CR | 通用 `kinetics/coupled_cr.py` 引擎存在但 Al/Cu 逐态网络与速率未准入 | 无合法 Al/Cu 碰撞/复合速率数据 | 缺项不得置零或套用 Ar 速率 | 需要态分辨过程网络、EEDF/时间驱动适用域 | `BLOCKED_DATA` |
| 通用目录数据准入 | `ScientificSourceSpec`：来源/版本/访问日/哈希/许可/审查状态/状态映射/单位/适用域/不确定度声明/审查引用/审查记录摘要 | 真实数据须 `license_status='reviewed'`、`scientific_review_status='reviewed'`、`state_mapping_status='complete'`、非空 `review_reference` 与 `review_record_hash`、引用及非合成声明 | 默认状态为 `pending_review`；旧 `synthetic_fixture` 布尔仅归一化，不是独立旁路；`reviewed` 禁止合成默认适用域/单位/不确定度文本；受限数据一律拒绝 | 非合成且未审查来源在构造或正演入口拒绝；正演证据级按来源返回 E3 或 E2；文件级审查台账核验仍属后续真实数据导入器职责 | 机制已实现并测试；真实数据本身未提供 |

## 3. 科学架构与软件模块映射表

| 科学对象/能力 | 接口与实现模块 | 统一链路位置 | 说明 |
|---|---|---|---|
| 多元素物种、化学计量、电荷态 | `simulate/species_contract.py::ElementCountSpec`、`SpeciesDefinition` | L0 | 以 `elements` 严格类型列表表达原子/离子/分子及 N₂⁺、NO、AlN；旧单元素构造归一化兼容；禁止字符串特判 |
| 粒子态、辐射跃迁、来源准入 | `species_contract.py::ParticleStateSpec`、`RadiativeTransitionSpec`、`ScientificSourceSpec` | L0 | 校验唯一 ID、物种/态一致、上态能量高于下态、波长–能级差一致性（3% 舍入容差）、单位/审查/状态映射 |
| 物理数据与过程网络 | `species_contract.py::SpeciesPhysicsDataSpec`、`ProcessStepSpec`、`SpeciesCatalogSpec` | L0/L1 | 多元素元素守恒与电荷守恒（含电子变化）；物理数据源引用与发射体/跃迁一致；过程网络可含无辐射物种 |
| 布居、库存与电荷 | `species_contract.py::BoltzmannSpeciesPopulationComponent`、`BoltzmannPartitionPopulationComponent`、`PrescribedStatePopulationComponent`、`ParticleInventorySpec` | L1 | 显式归一化范围 `normalization_state_ids`；逐态/上态/体密度给定布居；非辐射物种可只参与库存/动力学 |
| 通用光谱配置 | `simulate/scientific_spec.py::ScientificModelSpec`（`species_general`） | L1 | 目录驱动；允许 `manual`/`physical_plasma`、`optically_thin`/`uniform_slab`、连续谱；Ar 专用路径不改 |
| 能力注册与参数消费 | `simulate/capability_registry.py`、`parameter_consumption.py` | L1/L6 | 预检支持通用物种物理展宽/自吸收/连续谱；不支持的组合计算前拒绝；全局 Ar 连续谱覆盖被拒绝 |
| 统一分派与服务 | `simulate/dispatcher.py`、`backend/virtual_lab.py::_op_species_general_independent` | L2/L6 | 同一 `species_general_independent` 算子；响应透出 `evidence_level`、`charge_residual_m3`；`E2` 不伪造 `E3` |
| 物种无关正演 | `simulate/species_forward.py::synthesize_species_independent_spectrum` | L2 | 复用既有线辐射、Voigt、`SpectrumV2`、`electron_ion_continuum_spectrum`、`compute_uniform_slab_self_absorption`；缺失数据失败关闭 |
| 通用展宽公式 | `spectra/broadening.py::compute_species_physical_broadening` 及显式物种参数重载 | L2 | 复用 Doppler/自然/vdW/Stark 公式，Ar 默认仅对旧调用保留；新物种必须提供类型化数据 |
| 连续谱/自吸收/传输 | `spectra/continuum.py`、`self_absorption.py`、`transfer.py` | L2/L3 | 连续谱按离子库存逐物种调用；平板吸收复用通用传输；Ar 4s 覆盖仍为 Ar 兼容特例 |
| 虚拟仪器与归档 | `instrument/virtual_twin.py`、`simulate/virtual_observation.py`、`backend/virtual_lab.py` | L4/L6 | 无物种分支；同一理想/阵列仪器观测 Al、Cu、Ar–Al–Cu 混合；服务归档与冷重放通过 |
| 参数扫描 | `backend/virtual_sweep.py` | L6 | 通用物种模型支持激发温度、气体温度、电子温度/密度扫描；不复制扫描器 |
| 合成参数恢复 | `simulate/species_recovery.py::recover_species_boltzmann_component` | L5 | 只复用 `infer/bounded_fit.fit_bounded_wls` 与通用正演；仅单组分 E3 合成恢复，不是实验验证 |
| 合成基准数据 | `simulate/species_benchmarks.py` | 数据夹具 | Al、Cu、Ar–Al、Ar–Cu、Ar–Al–Cu 原创合成目录；明确非真实原子数据 |
| CR 数据桥接 | `simulate/species_kinetics_adapter.py` | L0 | 保留 `AdmittedKinetics` 门禁；外部来源仅在所选过程/跃迁态映射完整覆盖时导出为 reviewed+complete，并携带清单摘要作为审查记录哈希；合成来源为 synthetic_fixture |

## 4. 各阶段实际代码整改

- **V0.15-R**：`species_contract.py` 引入多元素 `ElementCountSpec`、数据准入字段与派生 `admitted_for_scientific_use`（移除可自由设置的 `synthetic_fixture` 旁路，旧字段仅归一化）、`SpeciesPhysicsDataSpec`（原子/Stark/碰撞对/连续谱）、`BoltzmannPartitionPopulationComponent`；显式配分函数归一化范围与多元素过程守恒；`scientific_spec.py` 放开通用模型 `uniform_slab`、`physical_plasma`、连续谱并先于计算拒绝缺失物理数据；`species_forward.py` 支持非辐射物种、Boltzmann 配分、平板自吸收、通用连续谱与物理展宽；`parameter_consumption.py`、`capability_registry.py` 更新能力/参数消费；`broadening.py` 扩展显式物种参数而不改旧 Ar 默认。
- **V0.16-A（Al）**：新增 `species_benchmarks.py` 的 `al_i_ii_synthetic` 与模板 `species_general_al_synthetic`；Al I/Al II 走同一入口完成给定布居、显式 Boltzmann 配分、物理展宽、均匀平板自吸收、连续谱、仪器观测、参数扫描与合成恢复测试；缺真实数据能力保持 `BLOCKED_DATA`。
- **V0.16-B（Cu）**：同一模块的 `cu_i_ii_synthetic` 与模板 `species_general_cu_synthetic`；验证多电荷、多物种独立叠加与统一仪器；未新增 Cu 专用求解器、分派或页面；缺真实 Cu 数据/动力学保持阻塞。
- **V0.16-C（跨物种）**：新增 `ar_al_synthetic`、`ar_cu_synthetic`、`al_i_ii_cu_i_ii_synthetic`、`species_general_al_cu_synthetic` 模板；验证线性叠加、物种分谱、状态身份与数值网格/显示窗口解耦、Python/CLI/REST 一致、归档冷重放、同一仪器观测 Al/Cu/混合谱。
- **独立审查整改（首轮 17e09b1；二轮复核 23ea23c 要求继续整改）**：`uniform_slab` 对每条吸收跃迁强制存在下态密度（上态-only 缺下态失败关闭）；`physical_plasma` 电子输入仅在启用 Stark 或连续谱时要求，关闭 Stark 的 Doppler/vdW 组合可运行；配分组分仅对 `normalization_state_ids` 内状态赋布居、范围外显式为零；库存未知物种与连续谱电子密度/光程一致性在预检拒绝；`species_general_independent` 专用参数消费条目与能力一致；`species_recovery` 拟合出射谱并按正演来源派生 E2/E3 与合成标记；`ScientificSourceSpec` 默认 `pending_review`、真实来源要求审查记录哈希并禁止合成默认声明；`broadening.py` 通用 vdW 缺少质量或外层组态时拒绝；架构守卫扩展为扫描全部通用 `species_*.py`（除数据夹具）的字符串/拼接/f-string 物种名硬编码；二轮复核后进一步以 AST 折叠常量、字符串加法与 f-string 静态/动态片段，覆盖全部元素与价态，并补充守卫单测；加强全部 8 种展宽开关组合、多离子连续谱贡献差值、空气/真空峰位色散差、上态-only/跨物种自吸收、未知库存 HTTP 422、恢复 E2 拟合与 blocked 路径；修正合成 Al II/Cu II 组态电子数自洽。
- **前端**：`ModelSpecForm.tsx` 在既有科学模拟工作区为 `species_independent_population` 提供目录来源、合成状态提示、组分 T_exc/柱密度/密度/光程编辑；按通用能力隐藏 Ar 专用 4s 覆盖与全局连续谱默认值输入；新增模板类别“物种目录合成基准（E3）”；OpenAPI/TypeScript 同步生成。
- **边界保持**：未新增 `ScientificModelSpec` 之外的平行配置；未新增同层求解器或工作台；未改冻结 `contract_v2.py`、层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`、`AR_COUPLED_CR_READINESS=blocked`。

## 5. 独立科学验证与虚拟仪器测试报告

全部新增验证使用原创合成夹具，证据等级 E3/合成；未执行真实 Al/Cu 实验或 E4–E6。

- **目录与数据准入**：多元素 N₂/N₂⁺/NO/AlN 化学计量、元素/电荷守恒、波长–能级差一致性拒绝、混合介质拒绝；默认待审查/受限/缺审查引用/缺审查记录哈希/合成默认声明混入 reviewed 均拒绝；完整审查来源通过并返回 E2 与真实来源限制声明（不宣称实验验证）。
- **布居与归一化**：全集配分 Boltzmann 组分与等价逐态给定布居在 `rtol=1e-10` 内一致；归一化子集范围外状态显式零布居并与等价给定布居一致；缺少组分/超范围状态拒绝；非辐射 Ar I 可只参与库存与电荷残差。
- **展宽与失败关闭**：通用 `physical_plasma` 使用目录声明的质量、电离能、核电荷、碰撞对与逐线 Stark 数据；自然-only、vdW-only、Stark-only 与全开组合均通过预检/正演；修改线级 Stark 数据改变谱结果；缺少原子/碰撞对/Stark/组态数据分别明确失败，不套用 Ar 常数；缺少 `physics_data` 构造即拒绝。
- **自吸收与连续谱**：`uniform_slab` 要求每条吸收跃迁存在下态密度，上态-only 给定布居被拒绝；Al I/Al II 跨物种吸收出射积分小于薄谱；连续谱支持 Al/Cu 多离子库存并逐离子求和，缺少离子数据或参数拒绝；空气介质路径通过；全局 `continuum_gaunt_ff/xi_biberman_fb` 覆盖被拒绝。
- **跨物种与仪器**：Al、Cu 与混合目录在预期线中心均有正信号；混合总谱等于各物种分谱之和（`rtol=1e-12`）；同一理想与参数化阵列仪器观测混合谱与单物种结果不同且有限；改变源窗口/采样网格不改变物理状态身份；Python/REST/CLI 的分派与谱摘要一致；归档冷重放一致；参数扫描产生不同物理状态与观测并保留泄漏审计。
- **合成诊断**：`recover_species_boltzmann_component` 拟合声明出射谱并在 Al 合成双线路（480–620 nm）上恢复 T_exc 与上态柱密度（5% 相对误差内）；未知物种与缺组分拒绝；合成来源 E3，已准入来源派生 E2 且不宣称实验验证。

## 6. 科学适用域和未解决数据缺口

- **已实现且已验证（合成 E3）**：通用目录/多元素化学对象、严格数据准入、给定布居与显式 Boltzmann 配分、薄线/平板自吸收、通用物理展宽、通用连续谱、虚拟仪器、参数扫描、单组分合成恢复、Al/Cu/混合合成基准。
- **仅设计/保留接口**：真实 Al/Cu 数据导入器、真实仪器标定闭环、跨仓库联调、Ti 等金属扩展。
- **`BLOCKED_DATA`**：Al/Cu 真实能级/跃迁/`A`/不确定度、配分函数、电离能/极化率、Al–O/Ar 等碰撞对与逐线 Stark 表、Gaunt/`xi_fb`/边结构、稳态/瞬态完整态分辨 CR 网络与速率。缺任何必需项均失败关闭或保持未开放；禁止以 Ar 参数替代。
- **未宣称**：不把给定布居、独立叠加或合成基准称为自洽多物种等离子体模型；不把 E3 称为 E4–E6；不把合成 Al/Cu 线表称为真实原子数据；不把后端模型选择 UI 称为元素专用工作台。

## 7. 工程质量及 CI 验收报告

本轮实际执行（本地 Windows Python 3.13，2026-12-21）：

- 定向与回归：`tests/test_v015_species_agnostic_architecture.py` + `tests/test_v016_species_extension.py`：17 passed；V0.8–V0.16 及后端相关套件：207 passed；`tests/test_v091_scientific_model_spec.py` 等核心回归通过；五组历史 Ar 正演基准重放 `5 cases matched exactly.`；冻结 `contract_v2.py` blob 仍为 `7a450905fba892d1a7f920458a69256384c46160`。
- 静态与架构：`ruff check .` 通过；`mypy src backend` 507 文件无问题；`scripts/audit_package_imports.py --check` 通过（507 模块、128 包边、既有包环/模块环未新增）；19 项架构守卫 failed: 0（并在守卫 13 增加通用物种契约/正演/恢复模块不得硬编码物种名称常量的检查；本地报告为 `static_presence_only`，带覆盖率 JSON 的 CI 实测待远端运行）；`python -m arspectwin.verify` 通过；OpenAPI/TypeScript 一致；教材检查通过（0 断链、0 缺失锚点）。
- 前端：`npm run lint` 0 warning/0 error；`npm run build` 通过；`npm test` 23 passed；Playwright E2E 9 passed（含同一模拟入口选择 `species_general_al_cu_synthetic` 并合成/展示 E3 结果）。
- 未执行/待完成：本地全量过滤覆盖率回归未在收尾窗口内完成（运行 30 余分钟后停止，不宣称通过）；远端 GitHub 3.12/3.13 常规 CI 与 full CI 已随 PR #47 推送触发，结果待检查；未经负责人授权不合并、不发布。

## 8. 前端工作台架构一致性报告

- 继续使用既有五大科研工作区；Al/Cu 与混合基准从同一“科学模拟”工作区的预设模板下拉进入，不新增元素页面、导航或独立工作台。
- 模板列表由后端 `PRESET_TEMPLATE_DESCRIPTORS` 动态返回；新模板均标注“原创合成 E3”、`species_general` 能力和来源限制；前端不执行物理公式或单位换算，只编辑结构化配置并展示后端透出的兼容性、证据级与谱结果。
- 通用模型面板读取 `species_catalog` 中的目录/来源/审查状态，按组分类型展示可编辑字段；隐藏 Ar 专用 4s 覆盖与全局连续谱默认值覆盖；通用目录缺少 `physics_data` 时不显示物理展宽、缺少库存时不显示连续谱、含上态-only 组分时不显示自吸收选项，避免展示不适用能力为可用功能；仪器观测仍走既有统一仪器工作区。

## 9. V0.17 分子光谱及反应性等离子体开发准入计划

在 Al/Cu 通用架构收敛并保持 Ar 回归的前提下，V0.17 聚焦 N、N₂ 及其离子与反应性 PVD 相关分子的**准入计划**，不为每个物种新建引擎或页面：

- **V0.17-A（数据与对象准入）**：盘点 N I/N II、N₂/N₂⁺、NO、AlN 的能级/跃迁/振转/碰撞数据来源、许可、哈希、单位、适用域、不确定度与状态映射；多元素/分子物种使用既有 `ElementCountSpec` 与过程守恒；无许可/审查的数据保持 `BLOCKED_DATA`，不导入受限文件。
- **V0.17-B（统一的分子带与反应性过程模型）**：保留既有 N₂ SPS 参考预设与数值回归；将分子/离子带模型的能级、跃迁、振转常数和过程作为严格类型化目录接入；仅通过经批准的专用算子扩展分子带耦合，复用统一 `ScientificModelSpec → Dispatcher → VirtualLabService`、`SpectrumV2`、传输与虚拟仪器；禁止平行分子体系。
- **V0.17-C（跨物种合成与阻塞验收）**：以原创合成 N/N₂/N₂⁺/NO/AlN 夹具验证原子–分子混合独立叠加、组成/电荷/元素守恒、仪器与归档；对缺真实数据或动力学的过程显式 `BLOCKED`/`EXPERIMENTAL_SYNTHETIC_ONLY`；产出数据缺口矩阵与独立参考对照计划（E2/E3，不宣称 E4–E6）。
- **准入条件**：Al/Cu 合成与 Ar 回归持续通过；架构守卫识别物种专用重复实现/能力注册漂移的检查通过；数据准入与人工审查记录齐全；未经负责人批准不得导入受限数据、修改已验证公式或正式发布。

## 10. 独立只读审查与整改记录

- **首轮审查（固定提交 `17e09b1`）**：Critical 1 / Required 7 / Suggestion 7。C1 为 `uniform_slab` 仅给上态时静默无吸收；Required 涉及关闭 Stark 时电子参数预检/正演矛盾、配分归一化范围外状态仍非零、来源准入默认与自声明、库存未知物种 KeyError、通用算子参数消费元数据、恢复观测量与证据级、测试/守卫覆盖。
- **首轮整改（固定提交 `23ea23c`）**：逐项修复 C1/R1–R7，扩充拒绝路径、8 种展宽组合、多离子连续谱、空气介质、跨物种自吸收、HTTP 422、E2/blocked 恢复与 AST 守卫测试。
- **二轮复核（固定提交 `23ea23c`）**：Critical 0 / Required 2 / Suggestion 4；Required 为守卫 13 对显式拼接/f-string 与更多元素价态覆盖不足，以及部分测试断言偏弱。
- **二轮整改（固定提交 `fb7d468`）**：Guard 13 以 AST 折叠常量/相邻拼接/加法与 f-string 静态/动态片段并覆盖全部元素与 I–X 价态；补齐共享插值网格的 8 组合谱形差异、Cu II 连续谱正差值、空气/真空峰位差、恢复 E2 拟合与 blocked 路径、守卫 helper 单测，并修正合成 Al II/Cu II 价电子组态自洽。
- **最终复核（固定提交 `fb7d468`）**：**Critical 0 / Required 0 / Suggestion 2**，前两轮问题保持关闭；剩余非阻塞建议为动态字符串加法（如 `"Al " + roman`）与更高罗马数字扩展、少量断言可进一步细化。
- 审查期间保持冻结 `contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160`、层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`、`AR_COUPLED_CR_READINESS=blocked` 不变；未改 Ar 实际数据、公式或默认值。
