# V0.10-F 数据接入前置：接入规范、数据需求矩阵与适配骨架

基线 `main@9957662`，任务分支 `codex/v010f-data-intake-prep`。本文件记录 V0.10-F 数据接入前的工程准备：统一原子数据结构化元数据、准入门禁加固、外部数据接收/转换/回执流程、Ar I / Ar II 数据需求覆盖矩阵，以及基于原创合成夹具的源格式转换骨架。**未下载、未导入任何受限外部数据，未生成真实氩速率，层次 D 仍 `BLOCKED`。**

## 1. 本轮状态分层

| 状态 | 内容 |
|---|---|
| 已实现、已测试（软件/合成） | `atomic-kinetics/1` 与 `kinetic-admission/1` 可选结构化元数据及校验；准入路径/符号链接/直接构造/含糊映射拒绝；ADF04/ADF07/ADF11 合成转换骨架与 LXCat 桥接；新增测试与文档 |
| 已通过科学验证 | 本轮无新增；仅合成数学与既有软件行为验证，不构成 Ar I/Ar II 数据对照或实验验证 |
| 等待授权 | OPEN-ADAS 书面许可（负责人通报 2026-12-20 已提交申请，仓库无回执、无书面回复）；2024 年 Ar II 论文作者原始数据 |
| 等待数据 | 真实 Ar II 激发/电离/复合源文件、低电荷 Ar II → Ar I RR/DR、逐态映射所需原始表与不确定度 |
| 尚未实现 | 真实 ADF 文件字节解析器、真实 Ar 速率表与耦合模型、逐态映射审批流程、层 D 生产入口（保持 `BLOCKED`） |

## 2. Ar I / Ar II 数据需求与覆盖矩阵

| 需求 | 所需表示与单位 | 候选来源 | 授权状态 | 数据/覆盖状态 | 准入条件 |
|---|---|---|---|---|---|
| Ar I / Ar II 能级与辐射跃迁 | `AtomicSnapshot` 能级（eV、简并度）与跃迁（A s⁻¹、波长 nm、介质）；可选 `level_metadata`（宇称、能量零点、不确定度） | NIST ASD 5.12 本地快照；OPEN-ADAS ADF04 可作交叉参考 | NIST 按既有清单范围；OPEN-ADAS 待书面回复 | 参考可用（NIST）；Ar II 目标上态映射待复核 | 唯一态映射、能级零点与介质一致、来源摘要绑定 |
| Ar I 电子碰撞激发与退激发 | 能量分辨截面（eV、m²）或经审查的 Maxwellian 热速率（eV、m³/s）；可选 `applicability`/`uncertainty` | LXCat Puech（42 过程）、NFGSRDW v0.2.0（4s→4p 与 4s 混合）、现有反向构造 | 既有清单范围（关闭再分发/商用需另行确认）；NGFSRDW `unreviewed` | 参考可用但未审查 | 详细平衡、阈值/EEDF/温域、亚稳态覆盖、独立单位与数值对照 |
| Ar II 电子碰撞激发与退激发 | 同上；ADF04 需先区分碰撞强度、有效碰撞强度与速率表 | OPEN-ADAS ADF04 候选（`ssh42_cs_ic#ar1.dat`、`cllike_dcg07#ar1.dat` 等）；2024 年 Ar II 论文作者数据 | 等待书面回复与原始表 | 等待数据 | 许可归档、文件摘要、逐态映射、热平均约定与详细平衡核验 |
| Ar I → Ar II 电离 | Maxwellian 热电离系数（EV、m³/s 或 cm³/s） | OPEN-ADAS ADF07（`ca09_ar.dat` ISEL 1、`dere07#ar.dat`）；既有 Ar I 参考可交叉比对总量 | 等待书面回复 | 等关待数据 | 电荷通道/末态分辨率、单位与温区、总量独立对照 |
| Ar II → Ar I 复合（RR/DR/TBR/有效） | RR（ADF08）、DR（ADF09）或三体/有效系数（m³/s、m⁶/s 或有效 m³/s） | OPEN-ADAS 氩目录低电荷 RR/DR 缺口；文献候选（Vlček、Kotrík 等）；ADF11 ACD 仅作独立有效对照 | 低电荷来源待确认；ADF11 等待书面回复 | 缺失/等待数据 | 逐态端点、机制区分、适用域；不得借用高电荷或把有效系数拆成逐态 |
| 电荷态有效对照 | 温度/密度网格上的有效系数（m³/s 或 cm³/s） | OPEN-ADAS ADF11 `scd89_ar.dat` / `acd89_ar.dat` | 等待书面回复 | 等待数据 | 温密网格、电荷索引、亚稳分组、与逐态过程禁止重复计入 |
| 适用域与不确定度 | `applicability`（温度/密度/EEDF/亚稳分组）与 `uncertainty`（相对/绝对） | 各来源原表元数据 | 随来源 | 结构化字段已就绪；真实值待接入 | 适用域须位于表网格内；单位匹配；来源版本与摘要绑定 |

与能力注册表 `AR_COUPLED_CR_READINESS` 一致：公开 API 仅报告 `blocked` 与需求状态，不暴露文件路径、权限回执细节或真实速率。

## 3. 外部数据接收、转换与回执流程

### 3.1 本地目录与隔离

- 批准后的外部数据仅存于授权本地数据根（仓库外或忽略目录）：`raw/` 只读原始文件、`processed/` 规范转换结果、`private/` 许可与科学复核记录及回执；`data/private/` 已加入 `.gitignore`，`MANIFEST.in` 排除 `data/`、`reports/`、`runs/`、`outputs/` 等目录。
- 受限制数据不得进入 Git 历史、CI artifacts、公开发布包或演示资源；公开仓库仅保留允许公开的候选元数据与工程状态。
- 许可状态、科学复核与原始字节分别登记；负责人`书面许可` 未获前不得下载或标记为已批准。

### 3.2 回执模板（`kinetic-admission/1`）

```json
{
  "schema_version": "kinetic-admission/1",
  "sources": [
    {
      "source_id": "<source id>",
      "version": "<file version>",
      "citation": "<citation>",
      "raw": {"path": "raw/<file>", "sha256": "sha256:<64 hex>"},
      "authorization": "approved_local_research",
      "permission_reference": "<local permission receipt id>",
      "scientific_review_reference": "<local scientific review id>"
    }
  ],
  "normalized": {"path": "processed/<file>.json", "sha256": "sha256:<64 hex>"},
  "conversion_reference": "<local conversion record id>",
  "required_process_ids": ["<process id>"],
  "required_radiative_ids": ["<transition id>"],
  "conversion_assumptions": {
    "energy_zero_reference": "<reference>",
    "binding_energy_eV": 0.0,
    "applicability": {
      "temperature_min_eV": 0.5,
      "temperature_max_eV": 5.0,
      "density_min_m3": 0.0,
      "density_max_m3": 1e21,
      "electron_distribution": "<EEDF assumption>",
      "metastable_group": "<group or omit>",
      "note": "<note>"
    },
    "uncertainty": {"kind": "relative", "value": 0.1}
  }
}
```

模板中的占位符与示例数值不是许可或数据记录；实际回执须由 `load_admitted_kinetics` 以外部预期回执 SHA-256 验证。

### 3.3 准入门禁与加固

- `load_admitted_kinetics` 核对：预期回执 SHA-256、逐源 `authorization=approved_local_research` 与权限/科学复核引用、原始与转换文件路径与 SHA-256、来源版本/许可/摘要绑定、唯一态映射与必需通道覆盖；缺通道、摘要漂移、未授权、跨回执均拒绝。
- 路径加固：仅接受规范化的 `raw/...`、`processed/...` 相对路径；拒绝 `..`、反斜杠、含冒号路径（含 Windows 盘符形式）、绝对路径、重复/点段及 NUL 字符；逐级拒绝符号链接与 Windows 目录联接（junction）组件。
- 构造加固：`AdmittedKinetics` 由 `load_admitted_kinetics` 使用内部令牌签发。`CoupledCRSystem` 由 `build_coupled_cr_system` 内部创建只读快照。两者都拒绝直接构造与 `dataclasses.replace`。此处保护普通 Python 调用，受限数据隔离依赖本地权限与准入流程。
- 映射准入要求规范数据集中每条动力学过程及回执选中的辐射跃迁，其两个端点均有**同一来源**的 `unique` 映射与 `review_reference`。未使用的 `ambiguous`、`missing` 或未复核单候选可留作证据；这些记录不能满足端点要求。未选中的辐射跃迁保留于快照，求解器按回执严格选择通道。
- 耦合系统以私有不可变字节保存装配后的矩阵和源项。向调用者提供的 `RateSystem` 数组只读，每次独立创建数组视图，形状或 dtype 的修改也不会改变内部系统。既有直接构造的通用 `RateSystem` 仍供原有数值工具使用。

### 3.4 结构化元数据（`atomic-kinetics/1` 与 `kinetic-admission/1` 扩展）

| 字段 | 位置 | 校验要点 |
|---|---|---|
| `level_metadata`（`level_id`、`parity`、`energy_zero_reference`、`energy_uncertainty_eV`） | `AtomicKineticDataset` | 至少一项；能级不得重复或未知；奇偶性仅 `even`/`odd`；不确定度非负有限 |
| `applicability`（温度/密度上下界、`electron_distribution`、`metastable_group`、`note`） | `KineticProcess` | 至少一项；上下界成对且严格递增；温度适用域须在温度表网格内；密度适用域须在密度网格内；温度适用域仅用于温度轴过程 |
| `uncertainty`（`kind`、`value`、`unit`） | `KineticProcess`、转换假设 | 相对不带单位；绝对须带单位且与过程单位一致；非负有限 |
| `conversion_assumptions`（`energy_zero_reference`、`binding_energy_eV`、`applicability`、`uncertainty`） | `KineticAdmissionManifest` | 至少一项；复用适用域与不确定度校验 |

所有新增字段均可选并带默认值。求解器在装配前对选中过程逐一执行电子温度和密度闭区间，并执行回执 `conversion_assumptions.applicability` 所声明的全局约束。两层约束取交集，表格网格也仍是硬边界。省略元数据时沿用原有网格、非负密度和态分辨 Maxwellian 热速率语义；`note` 仅作说明。若声明电子分布，仅允许 `Maxwellian`（大小写不敏感）。若声明 `metastable_group`，表示速率依赖特定亚稳分组，本态分辨求解器拒绝使用；独立建模的亚稳能级仍可以作为状态。

## 4. 源格式转换骨架（合成夹具）

`src/arspectwin/atomic/kinetic_adapters.py` 提供**已解析表格到 `KineticProcess` 的转换骨架**，明确不是 OPEN-ADAS `.dat` 字节解析器，也不新增物理公式：

| 来源 | 转换函数 | 行为与边界 |
|---|---|---|
| ADF04 | `adf04_process` / `adf04_processes_from_parsed` | 既有入口接受合成温度表：`effective_collision_strength`（单位 `1`）或 `maxwellian_rate`（`m3/s`/`cm3/s`）→ `KineticProcess`；V0.11-A 解析结果入口按精确 SI 常数将 K 转为 eV、保留原始有效碰撞强度与下→上激发方向，要求显式的一一能级映射，不执行碰撞强度到速率的物理换算 |
| ADF07 | `adf07_ionization_process` / `adf07_processes_from_parsed` | 热电离系数（`cm3/s` 或 `m3/s`）→ `kind=ionization`、`maxwellian_rate`；支持合规单点温度表，多点严格递增；`values_si()` 使用 1e-6 换算；解析结果入口要求显式端点映射 |
| ADF11 | `adf11_effective_process` / `adf11_processes_from_parsed` | 合成 `log10` 密度（cm⁻³，温度外层/密度内层）与 `log10` 温度（eV）网格→线性 `m^-3`（×1e6）与 eV 轴；`effective_cr_rate`、`cm3/s`；仅允许电离/复合，复合标记 `recombination_mechanism=effective`；解析结果入口显式将 log10 系数线性化并验证形状/溢出，禁止作为逐态基元反应 |
| LXCat | `lxcat_cross_section_process` | 复用 `parse_lxcat_cross_sections`；仅激发/电离截面（m²、电子能量 eV）→ `cross_section`；拒绝弹性/有效/附着类型；端点由调用者显式提供，不猜映射 |
| NIST | 复用 `snapshot_from_nist_asd_tsv` | 不重复建设；继续用于能级/跃迁快照解析 |

真实 ADF 文件读取、列/块定位、单位与版本确认，以及有效碰撞强度到热速率的物理换算，须在取得书面许可与原始文件后另行审查与批准；本轮不写入任何生产速率。

## 5. 测试与质量门禁（本地）

- 新增测试：`tests/test_v010f_kinetic_metadata.py`（4 项结构化元数据）、`tests/test_v010f_admission_hardening.py`（路径遍历/盘符/冒号/非规范路径、符号链接、直接构造绕过、含糊映射）、`tests/test_v010f_kinetic_adapters.py`（ADF04/ADF07/ADF11 与 LXCat 合成夹具）。
- 定向测试：`pytest tests/test_v010f_kinetic_metadata.py tests/test_v010f_admission_hardening.py tests/test_v010f_kinetic_adapters.py tests/test_atomic_kinetic_infrastructure.py tests/test_neutral_ion.py tests/test_engineering_configuration.py` → **54 passed / 1 skipped**（含 Windows 目录联接/`dataclasses.replace` 用例；Windows 无符号链接权限跳过 1 项，Linux CI 将执行）；带覆盖率回归 **270 passed / 57 skipped / 1 warning**；19 项架构守卫 `failed: 0`。
- Ruff、mypy（489 文件）、OpenAPI 一致、`audit_package_imports --check`、`verify_textbook.py`、前端 23 tests / lint 0/0 / build 通过；`contract_v2.py` blob 仍 `7a450905fba892d1a7f920458a69256384c46160`。
- 远端：[PR #40](https://github.com/linkeyFuns/ArSpecTwin/pull/40) 已推送，审查基线 `4ad97e0` 的 [常规 CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/50603329928) 已通过；最终整改提交的常规及未过滤全量运行见 [PR #40 检查](https://github.com/linkeyFuns/ArSpecTwin/pull/40/checks) 与 PR 描述中的固定提交证据。真实 ADF 文件解析与真实速率对照等待许可与数据。

## 6. 边界与待决

- 层次 D 仍 `BLOCKED`，未开放生产耦合 CR；`m2_eedf` 仍 `unreviewed`；`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
- 未新增物理公式、速率、截面、容差或依赖；未下载/导入受限数据；未把待授权数据标为已批准；未创建标签或发布。
- 待负责人决定：书面许可与作者数据的访问范围与归档、目标 Ar I/Ar II 态集与逐态需求、低电荷复合来源裁决、适用域与不确定度审批、取得许可后是否开展真实 ADF 字节解析与转换。

## 7. 交接

首版目标态、逐态网络、电子温密窗口与 Ar III 边界的验证方案见 [科学准备](V010F_AR_CR_SCIENCE_PLAN.zh.md)。

- 下一轮建议：按 PR #40 最终整改固定提交完成独立只读复审和 CI 验收。许可和数据到位后进入 V0.10-F 真实数据接入，按 §3 建立回执、解析已批准文件、转换为 `AtomicKineticDataset`、完成逐态映射与独立单位及详细平衡对照。层 D 的实现与开放另行审批。
- 交接六要素：任务与起始提交｜V0.10-F 数据接入前置推送/复审或真实数据接入，起点本分支最终提交或合并后 `main`；智能体或平台｜Codex Desktop（备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实）；具体模型名或 ID｜`gpt-6.3-astra`（备选账号模型选单实际值）；工作模式与推理档｜独立只读审查或授权工作站上的可写实施、`high`；选择理由｜涉及许可范围、态映射与速率准入，需与实现会话分离；交付与验收｜固定提交复审无未闭环 Critical/Required；真实接入需书面许可归档、独立对照与负责人科学批准。

V0.10-F1/F2 补充：[公开 ADF 格式说明](V010F1_ADF_FORMAT_REFERENCE.zh.md) · [通用解析器与合成夹具](../src/arspectwin/atomic/adf_parsers.py) · [个人科研数据研究手册](V010F1_PERSONAL_DATA_RESEARCH_GUIDE.zh.md) · [23 态反应矩阵](V010F1_TARGET_NETWORK_MATRIX.zh.md) · [低电荷复合缺口](V010F1_LOW_CHARGE_RECOMBINATION_GAP.zh.md) · [Ar III 边界计划](V010F1_ARIII_BOUNDARY_PLAN.zh.md) · [取得许可后的逐文件接入清单](V010F1_DATA_INTAKE_CHECKLIST.zh.md)。
