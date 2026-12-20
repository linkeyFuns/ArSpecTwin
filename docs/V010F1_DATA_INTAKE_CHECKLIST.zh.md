# V010F1 取得许可后的逐文件数据接入清单

本清单用于负责人取得 **OPEN-ADAS 书面许可/权利方澄清** 后，按 `V010F_DATA_INTAKE_PREP.zh.md` 的 `kinetic-admission/1` 流程把已批准文件接入 ArSpecTwin。当前状态：申请已提交（负责人通报 2026-12-20），**无书面回复、无本地 OPEN-ADAS 字节、无许可记录**；以下各项均处于“等待授权/数据”，不得提前勾选或下载。

## 1. 责任与前置条件

- 负责人：归档书面许可（使用主体、项目集成、本地存储、派生数据、发布/再分发范围、期限）、确认目标文件清单与用途；在授权本地数据根（仓库外或忽略目录）保存 `raw/`、`processed/`、`private/`。
- 科学复核人：确认温密域、物理量类型、态映射与必需通道；独立于转换实现；保留复核引用。
- 工程准入：用外部传入的预期回执 SHA-256 调用 `load_admitted_kinetics`；只有通过后才可调用 `build_coupled_cr_system`；`AdmittedKinetics`/`CoupledCRSystem` 不可直接构造或 `dataclasses.replace`。
- 禁止：将任何 OPEN-ADAS 原始文件、受限派生表、许可回执细节提交到 Git、上传 CI artifacts/公开包/云端 Agent；把“个人研究目录”文件直接当作生产数据；把未获准文件标为已批准；使用合成夹具或本清单作为真实文件兼容性验证。

## 2. 逐文件接入清单

| 文件（目录条目） | 数据类与拟用途 | 期望解析器（获准后核对真实结构） | 转换/准入目标 | 关键核对项 | 当前状态 |
|---|---|---|---|---|---|
| `ssh42_cs_ic#ar1.dat`（`element/detail/adf04/copssh%5D%5B18/ssh42_cs_ic%5D%5Bar1.dat`） | ADF04 Ar II 细结构；能级/辐射/有效碰撞强度与温区 | `parse_adf04`（ITYP=3 基础子集；真实文件若含高级母项/其他 ITYP 需先扩展并复审） | 能级/跃迁入 `AtomicSnapshot`；激发/退激发转 `KineticProcess`（需批准公式时另审） | 能级/组态/J/简并度/宇称/能量零点；温度单位 K→eV 转换审批；Upsilon→速率不擅自实现；项/细结构映射唯一性 | 等待书面许可与原始表 |
| `cllike_dcg07#ar1.dat`（`element/detail/adf04/cllike/cllike_dcg07%5D%5Bar1.dat`） | ADF04 Ar II 项分辨；项级交叉参考 | `parse_adf04`（同上） | 仅项级参考与映射证据；不得拆分项速率到个别 J | 项与精细结构差别；项级速率只能保留为多候选/证据，不进入单上态速率矩阵 | 等待书面许可与原始表 |
| `ca09_ar.dat`（`element/detail/adf07/cadw/ca09_ar.dat`） | ADF07 电离系数；ISEL 1 Ar→Ar⁺，ISEL 2 Ar II→Ar³⁺ 边界 | `parse_adf07` | 热电离系数（cm³/s→m³/s 校验）→ `KineticProcess`（kind=ionization） | 初态/末态电荷与亚稳态索引；温度轴 eV、单位 cm³/s；末态分配证据不足时不可构造逐态边；ISEL 2 仅用于 Ar III 边界 | 等待书面许可与原始表 |
| `dere07#ar.dat`（`element/detail/adf07/dere/dere07%5D%5Bar.dat`） | ADF07 Ar 电离；与 `ca09_ar.dat` 交叉对照 | `parse_adf07` | 同上；先核对全部 ISEL 的电荷通道与温度网格 | 目录列出多电荷通道；不能把 Ar⁺→Ar²⁺ 通道误作 Ar→Ar⁺；检查有效电离势与网格交集 | 等待书面许可与原始表 |
| `scd89_ar.dat`、`acd89_ar.dat`（`element/detail/adf11/scd89/...`、`.../acd89/...`） | ADF11 未分辨有效电离/复合系数；独立电荷态对照 | `parse_adf11`（未分辨；分辨/亚稳布局显式拒绝） | 原始 log10 系数与 log10 温密轴；转换为 `effective_cr_rate` 前需批准表示/单位约定 | 不取幂前记录原始 log10；log10 n_cm^-3 / log10 T_eV 轴严格递增；温度外层/密度内层；电荷索引 Z1 连续；cm³/s 单位依据与文件尾注区分；ACD 不拆给逐态网络 | 等待书面许可与原始表 |
| `szd97#ar_ar1.dat`（可选，`element/detail/adf07/szd97...`） | ADF07 Ar II→Ar III 三初态；Ar III 边界评估 | `parse_adf07` | 仅用于 [Ar III 边界评估](V010F1_ARIII_BOUNDARY_PLAN.zh.md) 的对照/边界量化 | 初态绑定、温区、末态/回流缺失标记；不得独立宣称截断通过 | 等待书面许可与原始表 |
| `prb89_ar.dat`、旧版 `scd85/acd85/scd74/acd74`（可选） | ADF11 PRB 辐射功率 / 旧版有效系数 | `parse_adf11`（未分辨） | PRB 仅辐射功率对照；旧版仅版本差异审查 | PRB 不是粒子复合系数；旧版网格/电荷索引/缺失项核对 | 等待书面许可（若纳入申请/补件） |
| ADF08/ADF09/ADF48 低电荷 Ar 条目 | 目录无 Ar II→Ar I 条目 | — | 保留缺口，不构造占位文件 | 不从高电荷或他元素替代；不置零 | 缺口成立（见低电荷报告） |

## 3. 单文件接入步骤（许可归档后）

1. **许可与数据根**：确认书面许可覆盖该文件/用途；在授权本地数据根建立 `raw/`（只读）、`processed/`、`private/`；将文件下载到 `raw/` 并计算 SHA-256。
2. **解析与版本记录**：使用 `parse_adf04`/`parse_adf07`/`parse_adf11`（真实文件若有本实现未支持的布局，先扩展解析器、合成夹具与文档并复审，不静默跳过）；记录原文件标题、版本/日期、数据类、单位与网格方向；不修改原文件。
3. **规范转换**：将已核对数据转为 `AtomicKineticDataset`（`atomic-kinetics/1`），分离 `origin="external"` 与合成测试；填写 `level_metadata`（宇称、能量零点、不确定度）、`process.applicability`/`uncertainty`（温密域、EEDF、亚稳分组）与 `conversion_assumptions`。不编造缺失元数据；无值则留空并在复核记录说明。
4. **映射审批**：对每个被过程/选中辐射跃迁引用的端点提供同一来源 `unique` 映射与 `review_reference`；项分辨/歧义/缺失映射保持 `ambiguous`/`missing`，不得进入速率矩阵。
5. **回执与准入**：生成 `kinetic-admission/1` 回执（含 `permission_reference`、`scientific_review_reference`、逐文件原始/转换 SHA、必需过程/辐射通道、`conversion_assumptions`）；以外部预期回执 SHA 调用 `load_admitted_kinetics`，验证通过后方可由 `build_coupled_cr_system` 使用；记录结果与失败原因。
6. **独立复核与登记**：由未参与转换的人核对原表/转换/单位/映射/适用域；在本地 `private/` 保存复核记录与错误预算；公开仓库只登记允许公开的候选元数据与工程状态，不复制受限制文件或派生表。层 D 的生产开放仍需负责人另行批准。

## 4. 当前阻塞与待决

- 等待：OPEN-ADAS 书面许可（逐文件范围）、2024 Ar II 作者原始数据、低电荷逐态复合（尤其 DR）证据。
- 待负责人决定：允许的文件/用途/存储范围、目标态集与唯一映射容差、适用温密/EEDF 窗口、是否批准碰撞强度→速率等物理转换公式、Ar III 边界与扩态预算。
- 软件状态：`parse_adf04`/`parse_adf07`/`parse_adf11` 仅通过合成夹具；真实文件兼容性、单位/表示转换与物理对照均未验证，不得宣称已通过。
