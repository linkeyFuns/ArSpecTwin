# V0.10-A Ar II 模型现状与数据可用性审查

基线：`main @ 56befab860606e888d70684b40272fc68855e920`（2026-12-19）。
范围：Ar II 模型现状盘点、数据可用性矩阵、缺口与解锁条件。

**结论摘要**：现有 Ar II 能力只覆盖「给定（外部或假设）布居的薄谱正演」与显式组成参数化，
不包含 Ar II 态分辨碰撞–辐射（CR）动力学。`ARII-POP` 维持 `IN_PROGRESS`，`V04-W2` 与 `ARII-EXP`
维持 `BLOCKED`。本审查不新增物理公式、不补造截面或速率系数，也不提升任何科学验证等级。

## 1. 审查方法与数据边界

- 依据仓库内的 `data/manifests/*.yaml`（来源、版本、哈希、解析计数与 `review_status`）、
  `configs/models/*.yaml`、`src/arspectwin/simulate/ar_ii_population.py`、
  `src/arspectwin/simulate/scientific_spec.py`、`src/arspectwin/kinetics/*`、[Ar II 项目说明](AR_II_PROJECT.zh.md)、
  [物理模型](PHYSICS_MODELS.md) 与 [TASKS.md](../TASKS.md)。
- 本地 `data/raw/` 与 `data/processed/` 为空（仅 `.gitkeep`），`reports/` 未入库。因此本轮只能核对清单登记与
  代码契约，不重新解析原始导出，也不声称已复核原始文件字节；原始文件由清单中的 SHA-256 与官方 URL 约束。
- 四态定义（任务要求区分）：

| 状态 | 含义 |
|---|---|
| 有数据 | 仓库/清单已登记且可通过登记来源取得；受限原始文件不入库 |
| 数据可获得 | 公开来源可取得，但尚未登记、导入或核对哈希 |
| 科学上适用 | 对所述物理模型满足覆盖、单位、能量/波长范围与映射要求 |
| 已经审查通过 | 有明确人工科学审查记录；`review_status` 为已批准 |

## 2. 现行科学能力盘点

### 2.1 Ar I / Ar II 能级与跃迁数据

| 数据 | 清单 | 计数 | 介质与来源 |
|---|---|---|---|
| Ar I 全真空全表 | [ar_i_nist_asd_5.12_full_vacuum_20261211.yaml](../data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml) | 461 源行；428 条可计算跃迁 | NIST ASD 5.12，真空，`machine_parsed_pending_human_review` |
| Ar I 200–1100 nm 工作集 | 同上（本地筛选） | 332 条谱线、123 个能级（层次 1 宽波段） | 空气/真空按既有坐标契约转换 |
| Ar I 4s/4p 子集 | [ar_i_4p4s_650_950_v0.1.0.yaml](../data/manifests/ar_i_4p4s_650_950_v0.1.0.yaml) | 14 能级、24 跃迁；线选择 12 条 | NIST ASD 5.12，加工快照哈希 `5a1c04be…`，`machine_parsed_pending_human_review` |
| Ar II 全真空全表 | [ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml](../data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml) | 2858 源行；307 条带跃迁概率、307 条完整跃迁 | NIST ASD 5.12，真空，`machine_parsed_pending_human_review` |
| Ar II 200–1100 nm 导出 | [ar_ii_broadband_200_1100_v0.1.0.yaml](../data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml) | 1934 数据行；296 条完整跃迁、80 个能级 | NIST ASD 5.12，空气波长，`machine_parsed_pending_human_review` |

已知限制：NIST ASD 的 `review_status` 均为机器解析待人工复核；数据权利状态为
`review_required_before_redistribution_or_commercial_use`。跃迁概率不确定度按 NIST 行与书目区分
（例如 ARII-REF 记录的 T926/L11520 共享上态两条线约 11% 的 A 值误差，以及邻线 412.96820 nm 缺 A 值），
不能把整表当作等精度数据。低能级/高能级的表内覆盖不完整（全表 2858 行仅 307 条带 A 值），
任何具体模型必须先核定所需能级是否都有辐射数据。

### 2.2 玻尔兹曼布居

- `BoltzmannNeutralGasPopulationSpec`（`kind="boltzmann_neutral_gas"`）：以截断配分函数和激发温度
  `T_exc`（eV）给出给定物种的激发态柱/体密度；Ar II 相对组成由显式 `ar_ii_to_ar_i_density_ratio`
  或 `single_ionization_fraction`、以及独立的 `T_exc,II` 控制——**独立受控输入，不是自洽布居**。
- `BoltzmannUpperColumnPopulationSpec`（`kind="boltzmann_upper_column"`）：给定上态总柱密度与
  `ar_ii_to_ar_i_upper_column_ratio`，仅对上态集合归一化。
- 两者均为 `simulation_assumption_only`；文档明确它们不构成 LTE、Saha 平衡或完整 CR 求解，
  也不能由 M1 激发尺度替换 M2 的电子/气体温度。
- 组成换算函数 `ion_density_ratio_from_ionization_fraction` / `ionization_fraction_from_ion_density_ratio`
  已提供可逆双向换算与边界校验（`x < 1`，`r >= 0`）。

### 2.3 外部布居接口

- `simulate/ar_ii_population.py`：`ar-ii-external-population/1` 契约。必须绑定已核对原子快照 ID/哈希、
  上游本地文件路径、版本、SHA-256、许可状态与一对一 `source_state_id → atomic_level_id` 映射及
  `mapping_evidence`；`origin` 仅允许 `synthetic_assumption_only` 或 `external_prescribed`。
- 账本 `ArIIInventory` 记录 `represented_ion_density_m3`、`unallocated_ion_density_m3`、
  `argon_nuclei_residual_m3`、`charge_number_residual_m3`；均匀体系仅限 Ar I、Ar II 与电子三类粒子。
- V04-W2 已用合成上态输入验证：同一 NIST 源转换后 5 个数组逐字节一致、6 条线积分相等、
  总期望计数 77738.48793087319，氩核与电荷残差均为 0（E3 合成闭环）。
- 该接口只负责**传递与核账**给定的态布居，不计算电离、复合或输运过程。

### 2.4 Ar I CR 模型与速率构造机制

- 拓扑：[ar_i_4s4p_cr_topology_v0.1.0.yaml](../configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml)，
  15 个状态（1 基态储存库 + 4 个 4s + 10 个 4p），8 个过程组（清单中 4 组 `enabled_by_default: true`）：
  默认启用 `electron_ground_to_4s`、`electron_ground_to_4p`、`effective_4s_to_ground`（闭合有效弛豫）、
  `radiative_4p_to_4s`；默认关闭 `electron_4s_to_4p`、`electron_4p_to_4s`、`electron_4s_to_ground`
  （待已审查来源）与 `ionization_open_loss`（保留给未来源/离子闭合，闭合中性求解器启用即拒绝）。
  `review_status` 为 `provisional_topology_pending_rate_source_and_human_review`，拓扑本身不捆绑真实速率。
- 速率装配：NGFSRDW v0.2.0（4 组逐级截面 + 3 组 4s 混合截面，`review_status: unreviewed`、
  `human_review_granted: false`、`redistribution_allowed: false`）与 LXCat Puech（42 个过程：
  1 弹性、40 激发、1 电离；仅 Ar 中性；无 4s→4p 逐级激发）经 Maxwell 平均、详细平衡逆向速率与
  拓扑装配为 139 过程节点（M2 骨架，14 ground + 34 stepwise + 6 mixing 配对）。
- 提供但未作为已审查数据接入的构造工具：`kinetics/electron_average.py`（显式 EEDF 平均，非 Boltzmann 求解器）、
  `kinetics/ionization_average.py`（Maxwell 电离平均，显式阈值策略，不推断逆复合）、
  `kinetics/three_body_balance.py`（指定通道的 Maxwell 连续谱详细平衡，不构成完整闭合）、
  `kinetics/neutral_ion.py`（单氩核中性/离子储存库，电子外给；缺返回通道时不推断复合）。
- 边界：`capability_registry.py` 将 15 态闭合 CR 描述为「Closed neutral 15-state CR; omits
  ionization/recombination and slab self-absorption」；`transient_cr.py` 的 `TRANSIENT_MISSING_PHYSICS`
  显式列出 `ar_i_ar_ii_ionization_recombination`。即 Ar I CR 不是含电离/复合的耦合 CR。

### 2.5–2.7 Ar II 离子动力学、碰撞过程与闭合条件

- **Ar II 离子动力学数据**：仓库内没有任何 Ar II（Ar⁺）电子碰撞激发/退激发截面、电离截面或
  复合速率数据文件、清单或配置。`data/manifests/` 中所有碰撞数据清单均为 Ar 中性（LXCat Puech / NGFSRDW）。
  OPEN-ADAS 两份 ADF04 仅在 [AR_II_PROJECT.zh.md](AR_II_PROJECT.zh.md) 中作为候选审查记录：
  `cllike_dcg07#ar1.dat`（0.345–68.93 eV）为项级态、含多个 J 不可拆分；
  `ssh42_cs_ic#ar1.dat`（0.034–689 eV）为细结构候选但标签与能量不足以唯一绑定 NIST 约 172816 cm⁻¹
  的目标上态；两者均未导入原始文件。
- **电子碰撞激发、退激发、电离与复合过程**：对 Ar I，基态激发与（部分）电离有未审查截面；
  4s→4p 与 4s→ground 逆向过程缺失或未审查。对 Ar II，以上过程**全部缺失**；仓库现有的
  `three_body_balance` 等公式工具只针对显式指定通道，不能替代 Ar⁺ 的激励/电离/复合速率数据。
- **粒子数与电荷收支**：已有三套语义——(a) `ar-ii-external-population/1` 的总氩/电荷账本与未分配离子登记；
  (b) 宽波段独立布居模式只做显式登记，V0.4-W1 实测示例中 Ar II 密度 5.0e18 m⁻³ 与电子 1.5e19 m⁻³
  给出 −1.0e19 m⁻³ 的电荷残差，说明独立输入未施加准中性；(c) M2 15 态 CR 固定闭合中性模型，
  不含电离/复合与壁损失。不存在带自洽电离/复合的闭合模型。

## 3. Ar II 数据可用性矩阵

| # | 数据类别 | 来源与版本 | 能级/跃迁/过程标识 | 物理量及单位 | 适用能量或波长范围 | 数据许可 | 不确定度或已知限制 | 科学审查 | 可用于模型层次 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Ar II 能级与跃迁（全真空） | NIST ASD 5.12，2026-12-11 导出，清单 `ar-ii-nist-asd-5.12-full-vacuum-20261211` | 2858 源行；307 完整跃迁 | 能级 eV、波长 nm（真空）、A s⁻¹ | 全表查询，无波长上下限 | `review_required_before_redistribution_or_commercial_use` | 表内 2858 行仅 307 条带 A；A 值不确定度逐线不同；机器解析未复核 | 否（`machine_parsed_pending_human_review`） | A / B（薄谱） |
| 2 | Ar II 能级与跃迁（200–1100 nm 空气） | NIST ASD 5.12，2026-12-07 导出，清单 `ar-ii-broadband-200-1100-v0.1.0` | 1934 数据行；296 条完整跃迁、80 个能级 | 同上（空气波长坐标） | 200–1100 nm（空气） | 同上 | 依赖空气色散与完整 A/E/g 筛选；邻线缺 A 值 | 否 | A / B（薄谱） |
| 3 | Ar I 能级与跃迁 | NIST ASD 5.12，2026-12-11 导出，清单 `ar-i-nist-asd-5.12-full-vacuum-20261211` | 461 源行；428 条完整跃迁；200–1100 nm 工作集 332 线/123 能级 | 能级 eV、波长 nm、A s⁻¹ | 真空全表；工作集 200–1100 nm | 同上 | 同上；低/高能级覆盖不完整 | 否 | A / B（Ar I 薄谱）、Ar I CR 辐射项 |
| 4 | Ar I 4s/4p 拓扑与子集 | `configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml`、`ar_i_4p4s_650_950_v0.1.0` | 15 态（1 ground + 4×4s + 10×4p），14 能级/24 跃迁，8 过程组，12 线选择 | 状态/能级 ID、过程组 | 650–950 nm 子集；拓扑为 15 态闭合中性 | 同 NIST 条件 | `provisional_topology_pending_rate_source_and_human_review`；不捆绑速率 | 否 | Ar I 约化 CR（M2） |
| 5 | Ar I 电子碰撞截面（基态） | LXCat Puech，2026-09-11，清单 `lxcat-puech-ar-complete-20260911` | 42 过程：1 弹性、40 激发、1 电离 | σ(E)，m²（能量 eV） | 基态激发/电离；映射 4 ground→4s、10 ground→4p（容差 0.01 eV） | `redistribution_allowed: false`；`commercial_use_allowed: false` | 无 4s→4p 逐级截面；无速率系数/BOLSIG+ 输出；映射待人工复核 | 否 | Ar I CR 速率构造（未审查） |
| 6 | Ar I 逐级与 4s 混合截面 | LXCat NGFSRDW v0.2.0，2026-12-03，清单 `ar_i_ngfsrdw_stage157_v0.2.0`、`ar_i_4s_mixing_stage158_v0.2.0` | 4 组逐级（1s5/1s4/1s2/1s3 出发）+ 3 组 4s 混合 | σ(E)，m² | 阈值模型物理有效性未验证 | `redistribution_allowed: false`；`commercial_use_allowed: false` | `review_status: unreviewed`；`threshold_model_physically_validated: false` | 否 | Ar I CR 速率构造（未审查） |
| 7 | Ar II 电子碰撞激发/退激发截面与速率 | 无仓库数据；候选 OPEN-ADAS ADF04（`cllike_dcg07#ar1.dat` 0.345–68.93 eV；`ssh42_cs_ic#ar1.dat` 0.034–689 eV） | 候选按项/细结构列出，未绑定 NIST 态 ID | 候选为 ADF04 有效碰撞强度/速率系数格式（未导入） | 温度表覆盖仅作筛选；目标态映射不唯一 | 候选公开可查；再分发/商用需权利方许可 | 项级含多 J 不可拆分；细结构标签/能量不足以唯一确认目标态；无不确定度审查 | 否 | D（Ar II CR）缺失 |
| 8 | Ar II 电离、复合（含 Ar⁺→Ar²⁺） | 无仓库数据，无已登记候选 | 过程标识未定 | 截面/速率（m²、m³ s⁻¹）缺失 | — | — | 仓库仅声明缺失（`TRANSIENT_MISSING_PHYSICS`、`UNIMPLEMENTED_CAPABILITIES`）；公式工具不可代数据 | 否 | D（缺失） |
| 9 | Ar II 外部布居接口 | 仓库代码 `simulate/ar_ii_population.py`（`ar-ii-external-population/1`） | 任意 `source_state_id → atomic_level_id` 显式映射；粒子清单限 Ar I/Ar II/电子 | 态数密度 m⁻³、总氩/离子/电子密度 m⁻³、光程 m | 给定布居、薄谱 | 数据许可随 `source_artifact.rights` 记录 | 只传递与核账；E3 合成闭环已验证（总期望计数 77738.48793087319，氩核/电荷残差 0） | 接口契约已验证，非数据审查 | A（给定布居）+ 未来 B/C/D 的输入层 |
| 10 | 非 Maxwellian EEDF / 逆向速率 | 仓库 M2 模型（`m2_eedf`，`TabulatedEEDFSpec`） | 15 态、54 对正逆速率、139 过程 | 速率 m³ s⁻¹ | 显式 EEDF 表 | — | 逆向速率维持 `unreviewed` | 否 | Ar I CR 参考输入（仍 `unreviewed`） |

### 3.1 四态汇总

| 数据类别 | 有数据 | 数据可获得 | 科学上适用 | 已经审查通过 |
|---|---|---|---|---|
| Ar II 能级与跃迁（NIST ASD 5.12） | 是（清单+解析契约） | 是（官方 URL/哈希） | 是（薄谱 A/B 层；高/低能级需逐项覆盖核对） | 否 |
| Ar I 能级与跃迁 | 是 | 是 | 是（薄谱 + Ar I CR 辐射项） | 否 |
| Ar I 碰撞截面与 Ar I CR 速率 | 是（未审查） | 是 | 部分（MX/DB 构造可用；阈值与映射未验证） | 否（`unreviewed`） |
| Ar II 电子碰撞激发/退激发 | 否 | 是（OPEN-ADAS 候选） | 否（态映射不唯一、无审查） | 否 |
| Ar II 电离/复合速率 | 否 | 公开文献/数据库存在但未登记 | 否 | 否 |
| Ar II 外部布居接口 | 是（代码契约） | 不适用 | 是（给定布居薄谱） | 接口契约已验证；科学数据不适用 |

## 4. 数据缺口与 BLOCKED 结论

1. **`ARII-POP`（IN_PROGRESS）**：给定布居闭环（显式上态 → 6 条分支 → 阵列计数）与外部布居核账已验证，
   但「真实态分辨布居与速率对应」缺失：没有 Ar⁺ 的已审查碰撞/复合速率，也没有与 NIST 态唯一绑定的
   外部布居来源，维持现状。
2. **`V04-W2`（BLOCKED）**：外部布居与粒子/电荷收支已验证、候选映射表已交付，但目标态可靠动力学
   数据待审查。缺失项：
   - 与 NIST `ar-ii-level-*` 唯一绑定（含母项、J、能量、跃迁组合）的 Ar⁺ 态分辨电子碰撞激发/退激发速率；
   - Ar⁺ 电离（Ar⁺ + e → Ar²⁺ + 2e）截面/速率；
   - Ar⁺ 复合（辐射复合、三体复合、双电子复合等）速率或可审查的逆向构造；
   - 适用能量/电子温度范围、不确定度与人工科学审查记录；
   - 带许可依据的本地数据登记（清单哈希、权利状态）。
3. **`ARII-EXP`（BLOCKED）**：两参考线附近合格同配置标定、计数链与独立放电观测缺失，与动力学数据独立。
4. **解锁条件**（同时满足后方可解除 `V04-W2`/`ARII-POP` 阻塞）：
   - 取得可再分发或可本地使用的权威数据，并登记来源/版本/SHA-256/许可；
   - 完成态映射（母项、J、能量、不确定度）并留审查引用；
   - 审查能量/温度适用域与阈值处理，给出与解析/详细平衡极限的独立对照；
   - 定义物种与过程闭合集合（粒子数、电荷、边界/损失），明确能量收支另行处理；
   - 经负责人审批新增公式/速率与适用域，独立复审通过。

## 5. 禁止事项与科学边界

- 不虚构碰撞截面、不补造速率系数、不以未论证的经验参数掩盖缺失；不把 `simulate/` 中未审查的
  构造工具当作已审查数据。
- 不将 Ar II 已有薄谱合成能力表述为「完整 Ar II CR 动力学已实现」；不宣称 Saha/LTE 平衡或
  准中性自洽求解。
- `EXP-AR-v1.0.0` 维持 `PAUSED / BLOCKED`；`m2_eedf` 维持 `unreviewed`；E4/E5/E6 按既有独立门禁管理。
- 科学验证等级不因工程测试通过而提升（本次仅做数据审查与模型设计）。

## 6. 复现与引用

- 清单读取：`data/manifests/*.yaml`（上表列出的路径）；外部布居输入示例与重放命令见
  [AR_II_PROJECT.zh.md](AR_II_PROJECT.zh.md)（依赖本地数据集；本轮未在空 `data/raw/` 上重跑）。
- 本文所有计数与哈希均来自上列受版本控制的清单与代码字段，未新增数据文件。

相关文档：[V0.10 科学模型扩展方案](V010_MODEL_EXTENSION_PLAN.zh.md) ·
[V0.10-A 验收报告](V010A_ACCEPTANCE_REPORT.zh.md) ·
[V093 工作台验收报告](V093_WORKBENCH_ACCEPTANCE.zh.md)。

## 7. V0.10-D 候选复查与耦合模型准入

本轮依据 OPEN-ADAS 的公开条目和文档筛选候选。当前状态为候选登记，态映射、数据文件校验、速率验收及使用授权均待核对。

| 候选 | 条目所列适用域 | 工程用途与限制 |
|---|---|---|
| [项分辨 ADF04](https://open.adas.ac.uk/element/detail/adf04/cllike/cllike_dcg07%5D%5Bar1.dat) | 0.345–68.93 eV，Ar⁺ | 辐射与电子碰撞激发的项级对照。多个精细结构态合并的项保留为一对多映射，不能直接分配给目标谱线的单个上态。 |
| [细结构 ADF04](https://open.adas.ac.uk/element/detail/adf04/copssh%5D%5B18/ssh42_cs_ic%5D%5Bar1.dat) | 0.034–689 eV，Ar⁺ | 优先审查候选。用组态、宇称、总角动量、能量和跃迁连通性联合核对 NIST 态。现有目标上态对应仍不唯一。 |
| [Ar⁺ 电离 ADF07](https://open.adas.ac.uk/element/detail/adf07/szd97%5D%5Bar/szd97%5D%5Bar_ar1.dat) | 0.6–4000 eV，列有三个初始母态 | 对应 Ar⁺ 到 Ar²⁺ 的电离通道。审查初态与适用域后，可用于评估单电离模型的适用边界。不能用作 Ar 到 Ar⁺ 的正向系数。 |
| [ADF11 SCD](https://open.adas.ac.uk/element/detail/adf11/scd89/scd89_ar.dat) 与 [ADF11 ACD](https://open.adas.ac.uk/element/detail/adf11/acd89/acd89_ar.dat) | 1–50000 eV、1×10¹⁶–1×10²¹ m⁻³，氩元素 | 电荷态有效电离和复合候选，可用于独立电荷态对照。使用前先核对电荷索引、单位和密度网格。有效系数与逐态过程的贡献有重叠风险，应按同一尺度单独对照。 |

实施前需为每个通道登记起止电荷态、初末态 ID、过程、量纲、版本、数据完整性、温度和密度适用域。目标态保留唯一、歧义和未匹配三种状态，禁止仅按最近能量强配。速率先做单位、有限非负值和原网格对照，超出数据域显式阻塞。完成 Ar 到 Ar⁺ 的电离、Ar⁺ 到 Ar 的复合及同一态体系的激发和退激发审查后，再验收双电荷态粒子守恒、固定温度与密度下的解析对照及短时非负性。真实放电验证另行登记。

OPEN-ADAS 将下载文件限定为个人使用，对商业使用、再分发和网站集成要求事先取得书面许可。本轮只登记公开元数据和链接，项目内导入及共享范围由负责人和权利方确认。 [OPEN-ADAS 使用条款](https://open.adas.ac.uk/terms-and-conditions) · [ADF11 格式说明](https://open.adas.ac.uk/adf11)
