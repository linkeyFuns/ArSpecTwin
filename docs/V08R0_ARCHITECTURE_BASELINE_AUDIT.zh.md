# ArSpecTwin V0.8-R0：架构基线对齐与现状审计报告

- **审计日期**：2026-12-15（Asia/Shanghai）
- **固定基线**：`main @ 19a5d5ba75275e27a51eb91dd3d7b7e2b8081774`（PR #24、#25 已合并，[主线 CI #49482094503](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49482094503) 通过）
- **审计分支**：`chore/v08-r0-architecture-audit`（严格零生产代码改动，仅交付审计报告、机读清单、Proposed ADR、只读审计脚本与基线/复现测试）
- **冻结契约核验**：`src/arspectwin/spectra/contract_v2.py` git blob 为 `7a450905fba892d1a7f920458a69256384c46160`（未改动）
- **真实实验与标定状态**：`V07-A` Stage 1–3 继续 `PAUSED / BLOCKED`，`EXP-AR-v1.0.0` 保持只读隔离，软件包正式版本元数据保持 `0.2.0`

---

## 0. 执行摘要与交付索引

本报告按 V0.8-R 系统整顿计划完成 **R0 架构基线对齐与现状审计**。本轮**未提前进入 R1–R7 实施**，**未修改任何生产物理公式、默认参数、数值算法、前端导航或历史产物**。

### 核心审计结论

1. **A03（P0）单因素数值实测证实**：在 `VirtualLabService`（`species_mode="ar_i"`）中将 `total_upper_column_density_m2` 跨越四个数量级调整（ $10^{13} \to 10^{15} \to 10^{17}\ \mathrm{m}^{-2}$ ），本征/出射光谱数组的最大绝对差为精确的 **`0.0`**、光谱积分辐亮度恒为 `265.67357732612635 W m⁻² sr⁻¹`、`spectrum_sha256` 完全相同，但 `physical_state_sha256` 每次都会变化并触发缓存失效。根因是 `backend/virtual_lab.py:715-726` 构造 `BroadbandForwardParameters` 时未传入 `population_mode`（落回 `boltzmann_neutral_gas`）与 `neutral_argon_density_m3`（静默使用 `1.0e20 m⁻³`）。
2. **A04（P0）单因素数值实测证实 + 未捕获异常**：`VirtualPhysicsRequest.ar_ii_ion_fraction` 允许 `ge=0.0`，而 `BroadbandForwardParameters` 强制 `gt=0.0` 且实例化位于 `try / except ValueError` 块之外；在 `ar_i` 与 `ar_i_ar_ii` 两种模式下传入 `0.0` 均被请求模型放行随后抛出未捕获的 `pydantic.ValidationError`（REST 层面会返回 500）。同时，`ar_ii_ion_fraction` 在 `boltzmann_neutral_gas` 下表示离子/中性密度比 $r = n _ {\mathrm{Ar}^+} / n _ {\mathrm{Ar}}$ ，在 `boltzmann_upper_column` 下表示上态柱密度比 $N _ {u,\mathrm{II}} / N _ {u,\mathrm{I}}$ ，均不同于单电离比例 $x = r / (1 + r)$ 。
3. **新增确认两项问题（A13 / A14）**：
   - **A13（P0）**：`backend/virtual_lab.py:715-726` 在 `ar_i_ar_ii` 模式下除 `neutral_argon_density_m3` 外，`ar_ii_excitation_temperature_eV` 亦未暴露且未写入 `_PHYSICAL_FIELDS`，静默采用 `1.8 eV`（与前端 `excitation_temperature_eV = 1.0 eV` 脱节）。
   - **A14（P1）**：`VirtualLabService` 内部对 Ar Boltzmann 使用 `level_energy_difference` 光子能量约定（L724），对瞬态 Ar I 使用 `LEGACY_PHOTON_ENERGY_CONVENTION`（L814）且未在响应中显式透出；同时 `frontend/src/App.tsx:103` 首屏默认标签仍为 `m1sim`。
4. **L0–L4 包级依赖已经干净，全部 26 条债务边集中于 L5/L6 六包环**：实测 `499` 模块、`127` 条包级边、1 个六包强连通分量（`datasets / identifiability / infer / learn / platform / simulate`）与 6 个模块级强连通分量。`atomic`、`kinetics`、`spectra`、`instrument`、`experiment` 均无包级逆向依赖，但 `scripts/audit_package_imports.py --check` 仅检查 7 条历史边与 `backend` 反向边，缺少完整 L0–L6 守卫。

### 机读资产清单与关联文档

全部机读清单由 [audit_v08_r0_baseline.py](../scripts/audit_v08_r0_baseline.py) 确定性生成并校验，总计 `139,830` 字节（远低于 1 MB 限制）：

| 交付项 | 路径 | 用途 |
|---|---|---|
| 全仓模块归属清单 | [module_inventory.json](v08_r0/module_inventory.json) | 449 个核心库文件、50 个后端文件、34 个前端文件及核心模块 L0–L6 归属 |
| 实际依赖基线 | [dependency_baseline.json](v08_r0/dependency_baseline.json) | 499 模块、127 包边、26 条 L0–L6 逆向/六包环边、6 个模块环与缺失守卫 |
| 计算入口地图 | [entry_point_map.json](v08_r0/entry_point_map.json) | 196 条 CLI 命令、93 个 REST 路径与 13 个核心入口等价性分类 |
| 初始科学能力矩阵 | [capability_matrix.json](v08_r0/capability_matrix.json) | 10 条模型链的 7 维适用域与禁止宣称未实现清单 |
| 前端功能重复清单 | [frontend_inventory.json](v08_r0/frontend_inventory.json) | 23 个 React Tab、30 个组件、31 个遗留门户与科研任务映射 |
| 技术债务登记表 | [tech_debt_register.json](v08_r0/tech_debt_register.json) | A01–A14 全字段结构化台账 |
| 科学分类与预设 ADR 草案 | [ADR-0029](decisions/ADR-0029-scientific-model-taxonomy-and-presets.md) | 8 种 `species_mode` 迁移为正交分层配置与科研预设的提案 |

---

## 1. 权威规范对齐与文档版本漂移（A12）

逐份核对 9 份权威文档，区分 **强制要求（MUST）**、**推荐要求（SHOULD）**、**历史设计** 与 **实际实现**：

| 文档 | 规范定位 | 强制要求 / 核心原则 | 实测漂移与现状 |
|---|---|---|---|
| `AGENTS.md` | 工程与协作总纲 | L0–L6 模块化单体、人工审批物理默认值、E0–E6 证据分层、只读原始数据、GFM 公式门禁 | 现行有效；未发现自相矛盾 |
| `CONTRIBUTING.md` | 协作与审查流程 | 独立只读审查者、任务分支与 PR 实测输出、不自证 | 现行有效；本地曾使用无斜杠分支名（如 `arspectwin_v08_*`）与文档示例 `feat/*` 并存 |
| `docs/standards/README.md` | 科学与工程 MUST/SHOULD/MAY | 科学正确性高于一切；SI 优先；分层边界与可追溯身份 | 原则明确，但部分 MUST 尚未落地为自动 CI 门禁（如 L0–L6 全层依赖检查、参数消费测试） |
| `docs/ARCHITECTURE.md` | 架构与模块边界 | L0–L6 目标边界、`StrictModel` + dataclass 约定、冻结契约 | **存在数值漂移**：§4.10 停留在 `486` 模块 / `123` 包边（实测 `499 / 127`）；§8 停留在 `4550` 行 / `185` 命令 / 9 组（实测 `4752` 行 / `196` 命令 / 10 组） |
| `docs/PHYSICS_MODELS.md` | 物理公式与边界 | 能量/坐标/布居/传输/展宽/连续谱公式与边界 | 已如实记载宽波段中性气体与上态柱密度两种分支差异及无准中性；尚未补充 V0.7 瞬态 CR 与 N₂ SPS/三重态公式 |
| `docs/PROJECT.md` | 项目目标与边界 | 明确「已具备 / 尚未具备 / 不做什么」 | **严重滞后**：更新日期仍为 `2026-12-02`，未反映 V0.5–V0.8 的全真空 3319/735、虚拟仪器、诊断引擎、瞬态 CR 与 N₂ SPS |
| `docs/ROADMAP.md` | 科研阶段路线 | V0.3–V1.0 路线图与 P0–P4 历史方向 | **阶段描述漂移**：V0.5/V0.6 仍写“真实仪器模型/真实观测接入”，实际 V0.5/V0.6 已交付合成统一正演与科学诊断引擎，真实标定已调整至 `V07-A` 并暂缓 |
| `docs/VALIDATION.md` | 验证入口与历史 P0 记录 | 保留 2026-12-01 P0 历史实测（含 `validate_m1_ridge` 顺序失败记录） | 属历史证据档案，应保留原貌并在现行入口明确指向 `AGENTS.md §7` 与 R0 基线 |
| `TASKS.md` | 当前任务状态视图 | 仅经独立验收才可标 `DONE` | **状态滞后**：顶部仍写“当前分支 `arspectwin_v08_virtual_instrument_twin`”，且已随 PR #24/#25 合入 `main @ 19a5d5b` 的 `V08-H01`–`V08-H08` 仍全部标注 `VERIFYING` |

---

## 2. 全仓 L0–L6 模块归属审计

基于 `main @ 19a5d5b` 实测文件规模：

- `src/arspectwin/`：**449** 个 Python 文件（10 个根模块 + 15 个子包：`simulate` 90、`infer` 89、`platform` 69、`kinetics` 42、`identifiability` 32、`learn` 28、`datasets` 24、`instrument` 22、`spectra` 17、`experiment` 10、`atomic` 6、`desktop` 4、`common` 2、`gates` 2、`review` 2）
- `backend/`：**50** 个 Python 文件（27 个顶层模块 + 23 个路由包文件）
- `frontend/src/`：**34** 个源码文件（含 30 个组件）
- `scripts/`：**13** 个 Python 脚本（不含 `scripts/legacy/`）；`configs/`：**268** 个文件；`data/manifests/`：**29** 个清单；`tests/`：**427** 个测试文件；`workflows/`：**223** 个文件（含 **31** 个 `serve_*.py` 遗留门户）

核心科学模块的逐项 L0–L6 归属、输入输出、调用者、来源、权威性标签与架构问题见机读清单 [module_inventory.json](v08_r0/module_inventory.json)。结构性归纳如下：

- **L0（`schemas`、`atomic`、`common`、`atomic_io`）**：职责清晰，零向上依赖，是全仓最稳固的基础层。
- **L1（`kinetics`）**：覆盖稳态 M2 CR、EEDF（`unreviewed`）与刚性瞬态 CR，包级只依赖 L0；存在 1 个内部模块环（`kinetics.closure <-> kinetics.reduced`），且瞬态输出 `TransientCRSolution` 未与稳态 `PopulationState` 对齐。
- **L2 / L3（`spectra`）**：包含冻结 `contract_v2.py`、原子/CR/分子（Hund b 与精确三重态参考）发射、A1 展宽、A3 连续谱、均匀平板传输与 A2 自吸收，包级只依赖 `schemas`（仅保留单独报告的兼容再导出 `spectra.forward -> forward`）。
- **L4（`instrument`、`experiment`）**：`instrument`（通用阵列、SR430、V0.8 参数化虚拟仪器）与 `experiment`（`EXP-AR-v1.0.0` 与 V07-A Stage 0 离线适配）已解耦且无互相依赖。
- **L5（`infer`、`identifiability`、`learn`、`datasets`、`gates`、`review`）**：核心反演/可辨识性/不确定度/泄漏审计能力完备，但历史上大量 `m1_*` 批处理与浏览器代码混入 L5 包并向上引用 `simulate` 和 `platform`，构成六包强连通分量。
- **L6（`simulate`、`forward`、`sr430_forward`、`run`、`portable`、`platform`、`desktop`、`cli`、`web`、`backend`）**：`simulate` 同时承担了物理编排（如 `broadband_forward.py` 内联 Boltzmann 布居与线谱合成）和大量历史 M1 批处理脚本，是后续 R3/R4 边界收敛的关键对象。

---

## 3. 科学分类审计（A01）

`backend/virtual_lab.py:115` 的 `VirtualPhysicsMode` 将八种组合写死在同一枚举层，并由 `_PHYSICAL_FIELDS`（L118–135）按模式名手工维护参与物理哈希的字段集合。完整的 9 维拆解、正交分层目标模型、可独立维度 vs 强制兼容性门禁组合，以及 8 种既有模式降级为 **Scientific Preset** 的迁移草案已独立沉淀为 [ADR-0029](decisions/ADR-0029-scientific-model-taxonomy-and-presets.md)（状态 `Proposed`，待负责人审阅后于 R1 实施）。

---

## 4. 重点科学参数消费单因素数值复验（A03、A04、A13）

本轮使用项目 `.venv` 与本地通过 SHA-256 校验的 NIST ASD v5.12 全真空 Ar I / Ar II 导出表，在不修改任何源码的前提下执行单因素数值实测（复现命令：`.venv\Scripts\python.exe scripts\audit_v08_r0_baseline.py --verify-params`）。

### 4.1 A03：`total_upper_column_density_m2` 完整链路与单因素实测

**链路追踪**：`VirtualInstrumentLab.tsx:739-748`（用户输入「上态总柱密度 / m⁻²」）→ `VirtualPhysicsRequest.total_upper_column_density_m2`（L213，接受并保存）→ `_BOLTZMANN_FIELDS`（L120，纳入 `physical_state_sha256`）→ `backend/virtual_lab.py:715-726`（构造 `BroadbandForwardParameters` 时**未传入 `population_mode` 和 `neutral_argon_density_m3`**）→ `BroadbandForwardParameters.population_mode` 默认 `"boltzmann_neutral_gas"`、`neutral_argon_density_m3` 默认 `1.0e20`（`broadband_forward.py:52,54`）→ `broadband_forward.py:510` 进入中性气体截断 Boltzmann 分支，**完全跳过 L544 的 `request.total_upper_column_density_m2`**。

**基准工况**：`species_mode="ar_i"`，波段 `740–820 nm`，`source_sampling_fwhm_nm=0.05 nm`， $T _ {\mathrm{exc}} = 1.0\ \mathrm{eV}$ ， $T _ g = 600\ \mathrm{K}$ ， $L = 0.10\ \mathrm{m}$ （Ar I 19 个选定上能级）。

#### 对照组 1：经 `VirtualLabService` 单因素改变各输入参数

| 变化参数 | 参数取值 | 光谱积分辐亮度 / $\mathrm{W\,m^{-2}\,sr^{-1}}$ | 相对首点最大谱密度差 | `physical_state_sha256`（前 12 位） | `spectrum_sha256`（前 12 位） | 实际参与物理计算？ |
|---|---|---:|---:|---|---|---|
| `total_upper_column_density_m2` | `1.0e13` | `265.6735773261` | `0.0` | `92d52e065aa4` | `8b220627d672` | **否（仅改变哈希）** |
| `total_upper_column_density_m2` | `1.0e15` | `265.6735773261` | `0.0` | `29921e3ddc49` | `8b220627d672` | **否（仅改变哈希）** |
| `total_upper_column_density_m2` | `1.0e17` | `265.6735773261` | `0.0` | `97096149f8c7` | `8b220627d672` | **否（仅改变哈希）** |
| `excitation_temperature_eV` | `0.7` | `0.9388595273` | — | `ba6ac6dd0c00` | `9f0312f8c7a8` | 是 |
| `excitation_temperature_eV` | `1.0` | `265.6735773261` | — | `29921e3ddc49` | `8b220627d672` | 是 |
| `excitation_temperature_eV` | `1.5` | `20751.9176760822` | — | `b80c803e3294` | `05e6cbbc6153` | 是 |
| `line_of_sight_m` | `0.05` | `132.8367886631` | — | `be1c7dba8098` | `23130911bed1` | 是（严格线性 $0.5\times$ ） |
| `line_of_sight_m` | `0.10` | `265.6735773261` | — | `29921e3ddc49` | `8b220627d672` | 是（ $1.0\times$ ） |
| `line_of_sight_m` | `0.20` | `531.3471546523` | — | `b4394e30f545` | `5636d593a0e2` | 是（严格线性 $2.0\times$ ） |

#### 对照组 2：直接调用 `calculate_vacuum_plasma_source` 对比两种底层布居模式

| 底层 `population_mode` | 变化输入 | 有效 Ar I 上态总柱密度 $N _ {\mathrm{upper,eff}}$ / $\mathrm{m}^{-2}$ | 截断配分函数 $Z _ {\mathrm{trunc}}$ | 光谱积分辐亮度 / $\mathrm{W\,m^{-2}\,sr^{-1}}$ |
|---|---|---:|---:|---:|
| `boltzmann_neutral_gas` | $n _ {\mathrm{Ar}} = 10^{19}\ \mathrm{m}^{-3}$ | $7.068016 \times 10^{13}$ | `1.0003698932` | `26.5674075304` |
| `boltzmann_neutral_gas` | $n _ {\mathrm{Ar}} = 10^{20}\ \mathrm{m}^{-3}$ （工作台隐式默认） | $7.068016 \times 10^{14}$ | `1.0003698932` | `265.6740753037` |
| `boltzmann_neutral_gas` | $n _ {\mathrm{Ar}} = 10^{21}\ \mathrm{m}^{-3}$ | $7.068016 \times 10^{15}$ | `1.0003698932` | `2656.7407530371` |
| `boltzmann_upper_column` | $N _ {\mathrm{upper}} = 10^{13}\ \mathrm{m}^{-2}$ | $1.000000 \times 10^{13}$ | 不适用 | `3.7588209458` |
| `boltzmann_upper_column` | $N _ {\mathrm{upper}} = 10^{15}\ \mathrm{m}^{-2}$ | $1.000000 \times 10^{15}$ | 不适用 | `375.8820945778` |
| `boltzmann_upper_column` | $N _ {\mathrm{upper}} = 10^{17}\ \mathrm{m}^{-2}$ | $1.000000 \times 10^{17}$ | 不适用 | `37588.2094577825` |

> **并行入口对照**：`SceneLabService`（`backend/scene_lab.py:61`）的 `LabPlasma` 直接继承 `BroadbandForwardParameters`，`BroadbandArISimulatorService`（`backend/broadband_ar_i.py`）同样暴露完整 `population_mode` 与 `neutral_argon_density_m3`；**A03 断链特发于 `VirtualLabService` 与 `VirtualInstrumentLab.tsx`**。

### 4.2 A04：`ar_ii_ion_fraction` 语义混淆与零值边界实测

1. **零值边界不一致导致未捕获异常**：
   - `VirtualPhysicsRequest.ar_ii_ion_fraction` 定义为 `ge=0.0, le=0.95`（`backend/virtual_lab.py:214`）；
   - `BroadbandForwardParameters.ar_ii_ion_fraction` 定义为 `gt=0.0, le=10.0`（`broadband_forward.py:69`）；
   - 实测：传入 `ar_ii_ion_fraction = 0.0` 时，无论 `species_mode = "ar_i"` 还是 `"ar_i_ar_ii"`，请求模型均放行，随后在 `backend/virtual_lab.py:715` 构造 `BroadbandForwardParameters` 时抛出未捕获的 `pydantic.ValidationError`（`Input should be greater than 0`），因为该段位于 L734 `try / except ValueError` 块之外。
2. **双分支物理语义定量对照**（400–500 nm 真空波段， $T _ {\mathrm{exc,I}} = 1.0\ \mathrm{eV}$ ， $T _ {\mathrm{exc,II}} = 1.8\ \mathrm{eV}$ ， $n _ {\mathrm{Ar}} = 10^{20}\ \mathrm{m}^{-3}$ ， $L = 0.10\ \mathrm{m}$ 或 $N _ {\mathrm{upper,I}} = 10^{15}\ \mathrm{m}^{-2}$ ）：

| 输入 `ar_ii_ion_fraction` ( $r$ ) | 对应单电离比例 $x = r / (1 + r)$ | $r$ 相对 $x$ 偏差 | `neutral_gas` 线谱 $n _ {\mathrm{Ar}^+}$ / $\mathrm{m}^{-3}$ | `neutral_gas` Ar II/Ar I 上态柱密度比 | `neutral_gas` Ar II 线辐亮度 / $\mathrm{W\,m^{-2}\,sr^{-1}}$ | `upper_column` Ar II/Ar I 上态柱密度比 | `upper_column` Ar II 线辐亮度 / $\mathrm{W\,m^{-2}\,sr^{-1}}$ |
|---:|---:|---:|---:|---:|---:|---:|---:|
| `0.05` | `0.047619` | `+5.0%` | $5.0 \times 10^{18}$ | `0.3370` | `427.4293` | `0.0500` | `182.9402` |
| `0.50` | `0.333333` | `+50.0%` | $5.0 \times 10^{19}$ | `3.3698` | `4274.2927` | `0.5000` | `1829.4025` |
| `0.95` | `0.487179` | `+95.0%` | $9.5 \times 10^{19}$ | `6.4026` | `8121.1561` | `0.9500` | `3475.8647` |

可见，同一字段名 `ar_ii_ion_fraction` 在两个分支中既不是同一个物理量（体密度比 vs 上态柱密度比），也不等于单电离比例 $x$ ；当 $r \ge 0.5$ 时，把 $r$ 误认为电离比例 $x$ 将造成 $\ge 50\%$ 的系统语义偏差。

### 4.3 A13（本轮新发现）：工作台隐式默认物理参数

在 `backend/virtual_lab.py:715-726` 中，除 `neutral_argon_density_m3`（默认 `1.0e20 m⁻³`）外，`ar_ii_excitation_temperature_eV`（默认 `1.8 eV`）也未在 `VirtualPhysicsRequest` 或 `_PHYSICAL_FIELDS` 中声明。当用户运行 `ar_i_ar_ii` 并调整激发温度 `excitation_temperature_eV` 时，Ar II 仍固定按隐含的 `1.8 eV` 计算，无法从导出的请求与物理身份字段直接看出。

---

## 5. 计算入口审计（A07）

仓库当前同时暴露：

- **CLI**：`src/arspectwin/cli.py` 共 `4752` 行、`196` 条命令、10 个分组（其中 `simulate_app` 152 条、`experiment_app` 10 条、`data_app` 9 条、`model_app` 9 条、`run_app` 6 条、`instrument_app` 5 条、`audit_app` 2 条、`app`/`gate_app`/`review_app` 各 1 条）。
- **REST**：`backend/main.py` 挂载 22 个路由模块，共 **`93`** 个 API 路径（`m2` 29、`m1` 28、`scene-lab` 10、`broadband` 5、`diagnostics` 4、`portals` 4、`run` 4、`workbench-v07` 4、`experiment` 2、`fit` 1、`health` 1、`spectrum` 1）。

13 个重点计算入口的实际调用链、介质/光子能量约定与等价性分类详见 [entry_point_map.json](v08_r0/entry_point_map.json)，关键差异归纳如下：

| 入口 | 介质与光子能量约定 | 分类 | 关键科学不等价点 |
|---|---|---|---|
| `forward_spectrum` | 调用方声明（D6 `RunSpec`） | `compat_adapter` | 接收预构造谱密度，不含等离子体布居求解 |
| `execute_forward` | M1/M2 AIR + `hc/λ`；Broadband AIR 默认 `hc/λ` | `compat_adapter` | 紧耦合正演与 `GeneralSpectrometer`；保护五组历史精确重放 |
| `synthesize_scene` / `observe_scene` / `execute_scene` | Broadband VACUUM + 能级差；M2 显式介质 + `hc/λ` | `authoritative_operator` | 尚未覆盖 N₂、Ar/N₂ 与瞬态 CR（A06）；`SceneSpec` 强制含 `observation`（A02） |
| `virtual_observation` | 稳态继承 `SpectrumV2`；瞬态重建扩展网格 | `authoritative_operator` | 瞬态 PMT/ICCD 内部扩展 `±max(12·FWHM, 1 nm)` 网格（A09） |
| `BroadbandArISimulatorService` | AIR 200–1100 nm、默认 `hc/λ` | `scientifically_inequivalent_parallel` | 独有 A1/A2/A3（物理展宽、均匀平板自吸收、4s 覆盖、连续谱）与完整 `population_mode` |
| `SceneLabService` | VACUUM 190–1150 nm + 能级差 | `scientifically_inequivalent_parallel` | 通过 `LabPlasma` 暴露全部 `BroadbandForwardParameters`，**不存在 A03 静默丢参缺陷** |
| `VirtualLabService` | VACUUM；Ar 用能级差，M2/瞬态用 `hc/λ`（A14） | `authoritative_service` | 目标统一入口，但当前受 A01/A03/A04/A06/A08/A09/A13/A14 影响 |
| `M1SimulatorService` | AIR + `hc/λ`（12 线） | `independent_reference` | 12 线 M1 基准参考，科学上不同于宽波段 Ar I |
| `M2SimulatorService` | `/api/m2-sim` 用 AIR；`synthesize_cr_source` 用 VACUUM | `authoritative_service` | 共用 15 态 CR 核，两入口波长介质不同 |
| `TransientMolecularWorkbenchService` | N₂ 可选 AIR/VACUUM；Ar/N₂ 工作台用 AIR、VirtualLab 用 VACUUM | `authoritative_service` | 独有 N₂ $T _ {\mathrm{rot}}$ 跨模型偏差诊断与 HiPIMS 4p vs QSS 滞后对比 |
| `DiagnosticsEngineService` | VACUUM 3319/735 目录 + `unified_problem` | `authoritative_service` | 权威 L5 诊断入口，与旧 `M1RecoverySim` 并存 |

---

## 6. 科学契约、身份与波段关系审计（A02、A06、A08、A09）

对全部 13 类核心契约核查结果如下：

1. **物理源谱契约耦合仪器选择（A02）**：`SceneSpec`（`simulate/scene.py:71-79`）将 `observation` 设为必填字段；`M2SimulatorService.synthesize_cr_source`（`backend/m2_simulator.py:803-811`）在无仪器纯源谱合成中硬编码 `observation="array_expected_counts"`。
2. **核心能力与结果契约覆盖不足（A06）**：`SceneCapabilities` 仅列 4 类布居模型且锁死 `supports_transient: Literal[False] = False`；`SceneSpectrum` 仅泛化到 `BroadbandSourceResult | M2SourceResult | M2EEDFSourceResult`。N₂ SPS、三重态参考、Ar/N₂ 混合谱与瞬态 CR 均游离于 `SceneSpectrum` 之外，只能由 `VirtualLabService._CachedPhysicsEntry` 在应用层拼装。
3. **同物理量多字段/多口径并存**：温度存在 `excitation_temperature_eV`、`ar_ii_excitation_temperature_eV`、`electron_temperature_eV`、`gas_temperature_K`、`n2_rotational_temperature_K`；宽度存在 `gaussian_sigma_m` / `gaussian_sigma_pm` / `n2_gaussian_sigma_nm` / `fwhm_nm`；光子能量约定在 `VirtualLabService` 内部按模式静默切换（A14）。
4. **物理身份与数值表示身份边界不清（A08）**：`_BOLTZMANN_FIELDS` 将 `source_min_nm`/`source_max_nm` 同时计入 `physical_state_sha256` 与 `numerical_settings`；`total_upper_column_density_m2` 在默认分支未参与物理计算却改变 `physical_state_sha256`；且 `VirtualLabService.synthesize()`（纯物理无仪器合成）当前只写内存缓存、**不调用 `VirtualLabRunStore` 落盘**，无法脱离 `observe()` 独立归档、校验与重放。
5. **瞬态五类波段关系未显式绑定（A09）**：`_synthesize_transient_entry`（`backend/virtual_lab.py:797-816`）在峰值 $n _ e$ 时刻按用户 `[source_min_nm, source_max_nm]` 构造参考快照谱；而在执行 `pmt_mcs_time_resolved` / `gated_intensified_array` 观测时，`observe_transient_solution_with_virtual_instrument`（`virtual_observation.py:646-660`）复用 `TransientCRSolution` 轨迹并按 `pad_m = max(12 * ils_fwhm, 1 nm)` 内部重建更宽的物理积分域。此举在物理上合理（保障线翼与通带积分），但产物中尚未显式区分并记录「用户输出域 / 谱线选择域 / 物理积分域 / 仪器响应域 / 实际探测域」五类波段。
6. **冻结契约保护**：`src/arspectwin/spectra/contract_v2.py` 维持原 blob 哈希 `7a450905fba892d1a7f920458a69256384c46160` 零修改。

---

## 7. 初始科学能力矩阵（A05）

完整七维机读矩阵见 [capability_matrix.json](v08_r0/capability_matrix.json)。本轮明确标定以下高风险科学边界，禁止对外或跨层误报：

- **Ar/N₂ 混合谱中的 Ar I**：`backend/transient_molecular_workbench.py:260-325` 硬编码 **2 条合成示例紫外 Ar I 线**（`357.66 nm`、`360.65 nm`，`LicenseStatus.UNKNOWN`），采用 `independent_prescribed_populations_superposition`（独立给定布居线性叠加），**不是完整 NIST 线表，也不是 Ar–N₂ 耦合碰撞动力学**。
- **非 Maxwellian EEDF（`m2_eedf`）**：保持 `review_status = "unreviewed"` 与双能隙口径（`clipped_table` / `zero_below_onset`），科学审批 `EEDF-PHYS` 维持 `BLOCKED`。
- **N₂ SPS**：仅核验 $v'=0$ 三带（不约束 $T _ {\mathrm{vib}}$ ）；Hund (b) 适用域经跨模型检验限定于固定 Gaussian `FWHM >= 0.25 nm`（650 K `(0,0)` 对照），高分辨率须使用精确 $3\times 3$ $^3\Pi$ 三重态参考谱。
- **明确禁止宣称已实现的能力**：Ar II 态分辨 CR 动力学（`V04-W2`）、Saha/准中性自洽平衡、Ar–N₂ 彭宁/激发转移耦合、N₂ SPS $v' \ge 1$ 与第一正/负系、瞬态非 Maxwellian EEDF、真实仪器标定 E4（`V07-A`）、独立放电实测验证 E5–E6（`EXP-AR`）、以及已通过科学准入的 ML 反演模型（V08-H08 三个候选均未通过全部准入检查）。

---

## 8. 架构依赖实际审计（A11）

实跑 `.venv\Scripts\python.exe scripts\audit_package_imports.py --check` 与 `.venv\Scripts\python.exe scripts\audit_v08_r0_baseline.py --check`，实测数据如下（明细见 [dependency_baseline.json](v08_r0/dependency_baseline.json)）：

- **规模**：`499` 个模块、`127` 条包级依赖边、1 条单独报告的兼容再导出（`arspectwin.spectra.forward -> arspectwin.forward`）。
- **强连通分量**：
  - 包级 1 个（6 包）：`datasets / identifiability / infer / learn / platform / simulate`；
  - 模块级 6 个：M1 学习/设计/反演 12 模块环、`identifiability` 宽剖面 2 模块环、`infer` 曝光图谱 2 模块环、`kinetics.closure <-> kinetics.reduced`、`platform` 归档 2 模块环、`platform/simulate` 场景批处理 4 模块环。
- **L0–L6 符合度分解**：
  - **L0–L4 包级零违规**：`atomic`、`kinetics`、`spectra`、`instrument`、`experiment` 全部满足单向下向依赖。
  - **全部 26 条非合规/环边集中在 L5–L6**：其中 **6 条明确为 L5 → L6 向上越层边**（`infer -> simulate` 76 处、`infer -> platform` 30 处、`datasets -> simulate` 27 处、`identifiability -> simulate` 17 处、`learn -> simulate` 11 处、`identifiability -> platform` 5 处），其余 20 条为六包强连通分量内部边。
- **现有 `--check` 缺口**：仅阻断 14 条边（7 条 V0.3 已移除历史边 + 7 个正演子包到 `backend` 的边），尚未自动阻断 `L0 -> L1..L6`、`L1 -> L2..L6`、`L2/L3 -> L4..L6`、`L4 -> L5..L6`、`L5 -> L6` 的新增违规边，也未设置六包环棘轮上限。

---

## 9. 前端功能与遗留门户审计（A10）

完整映射见 [frontend_inventory.json](v08_r0/frontend_inventory.json)。当前全栈界面包含 `App.tsx` **23 个 Tab**（30 个组件文件）与 `backend/portal_manager.py` 托管的 **31 个遗留标准库门户**。

| 分类 | 数量 | 代表页面 / 入口 | R6 收敛建议（本轮不改动） |
|---|---:|---|---|
| 权威现行主入口 | 2 | `sceneLab`（内嵌 `SceneLab` + `VirtualInstrumentLab`）、`diagnostics` | 作为 R6 任务导向工作台核心，拆清 `SceneLab` 与 `VirtualInstrumentLab` 双轨 |
| 含独有科研能力（与主入口部分重叠） | 3 | `broadband`（A1/A2/A3 物理展宽/自吸收/连续谱）、`transientMolecular`（ $T _ {\mathrm{rot}}$ 偏差与 QSS 滞后）、`m2sim`（15 态速率与 EEDF 诊断） | 待 R1–R4 底层能力收口后再统一吸收，此前不得删减 |
| 重复计算入口 | 4 | `m1recovsim`、`preview`、`run`、`fit` | R6 归并或降级为兼容子视图 |
| 历史只读结果浏览器 | 11 | M1 组 5 页、M2 组 5 页、`m2matrix` | 保留为独立「历史档案浏览器」分区，与现行计算入口分离 |
| 应保留兼容/运维入口 | 3 | `experiment`（`EXP-AR`）、`portals`（31 个遗留门户）、`m1sim`（12 线参考，A14 当前仍误作默认首页） | 保留入口，R6 调整默认首页 |

---

## 10. 技术债务总表（A01–A14）

完整八字段结构化台账见 [tech_debt_register.json](v08_r0/tech_debt_register.json)。汇总如下：

| 编号 | 严重度 | 分类状态 | 问题摘要 | 目标整顿阶段 |
|---|---|---|---|---|
| A01 | P0 | 架构不符合 | `VirtualPhysicsMode` 混杂多维科学分类 | R1 |
| A02 | P0 | 架构不符合 | 仪器无关源谱契约 `SceneSpec` 仍含必填 `observation` | R3 |
| A03 | P0 | **已单因素数值证实** | `total_upper_column_density_m2` 未参与默认计算却改变物理哈希 | R1（待负责人裁决） |
| A04 | P0 | **已单因素数值证实** | `ar_ii_ion_fraction` 双语义混淆且 `0.0` 触发未捕获校验异常 | R1（待负责人裁决） |
| A05 | P0 | 架构不符合 | 各层科学覆盖范围缺少可计算交集约束 | R2 |
| A06 | P0 | 架构不符合 | `SceneCapabilities` / `SceneSpectrum` 未覆盖分子、多物种与瞬态 | R3 |
| A07 | P0 | 已证实缺陷 | 多代计算入口并存且默认值/介质/物理选项不等价 | R4 |
| A08 | P1 | 架构不符合 | 物理状态与数值表示身份混杂，纯物理合成缺少独立落盘重放 | R3 / R5 |
| A09 | P1 | 架构不符合 | 瞬态参考网格与仪器内部扩展积分域未建立五域显式绑定 | R3 / R5 |
| A10 | P1 | 架构不符合 | 前端 23 页按历史开发堆叠，存在重复计算入口 | R6 |
| A11 | P1 | 架构不符合 | 依赖守卫仅查 V0.3 历史边，未覆盖完整 L0–L6 与六包环棘轮 | R4 |
| A12 | P2 | 已证实缺陷 | `TASKS.md`、`PROJECT.md`、`ROADMAP.md`、`ARCHITECTURE.md` 存在版本漂移 | R0 / R7 |
| A13 | P0 | **已证实缺陷（新增）** | `VirtualLabService` 隐式硬编码 `neutral_argon_density_m3` 与 `ar_ii_excitation_temperature_eV` | R1（待负责人裁决） |
| A14 | P1 | **已证实缺陷（新增）** | 统一工作台内部混用两套光子能量约定且 `App.tsx` 默认首页滞后 | R3 / R6 |

---

## 11. R1 详细实施计划与待负责人裁决问题

### 11.1 待负责人裁决的科学默认值与契约问题（R1 启动前置条件）

在进入 R1 修改任何生产代码之前，请负责人对以下三项核心问题做出明确裁决：

1. **裁决项 D-R1-01（对应 A03 与 A13）：统一工作台 Ar Boltzmann 默认布居模式**
   - **选项 A（推荐）**：在底层契约与工作台显式提供两种互斥判别联合分支——`boltzmann_neutral_gas`（必填 $n _ {\mathrm{Ar}}$ 、 $L$ 、 $T _ {\mathrm{exc}}$ ；如含 Ar II 必填离子含量与 $T _ {\mathrm{exc,II}}$ ）与 `boltzmann_upper_column`（必填 $N _ {\mathrm{upper}}$ 、 $T _ {\mathrm{exc}}$ ），禁止未参与计算的字段出现在对应分支载荷中；请指定工作台预设默认选用哪一支（例如面向光谱拟合教学/无光程先验默认 `boltzmann_upper_column`，或面向等离子体条件模拟默认 `boltzmann_neutral_gas` 并显式展示 $n _ {\mathrm{Ar}}$ ）。
   - **选项 B**：工作台 Ar 预设统一锁定为 `boltzmann_upper_column`（消费现有前端输入的 `total_upper_column_density_m2`，不再隐式依赖 $n _ {\mathrm{Ar}}$ 与 $L$ ）。
   - **选项 C**：工作台 Ar 预设统一锁定为 `boltzmann_neutral_gas`，前端将「上态总柱密度」替换为「中性氩体密度 $n _ {\mathrm{Ar}}$ / $\mathrm{m}^{-3}$ 」，并移除未消费的 `total_upper_column_density_m2`。
2. **裁决项 D-R1-02（对应 A04）：Ar II 相对含量物理量字典与 0 值语义**
   - **选项 A（推荐）**：建立项目权威物理量字典，拆分三个显式字段：
     - `ar_ii_to_ar_i_density_ratio`（ $r = n _ {\mathrm{Ar}^+} / n _ {\mathrm{Ar}} \ge 0$ ）；
     - `single_ionization_fraction`（ $x = n _ {\mathrm{Ar}^+} / (n _ {\mathrm{Ar}} + n _ {\mathrm{Ar}^+}) \in [0, 1)$ ，与 $r$ 互斥，严禁自动混用）；
     - `ar_ii_to_ar_i_upper_column_ratio`（ $N _ {u,\mathrm{II}} / N _ {u,\mathrm{I}} \ge 0$ ，专用于 `boltzmann_upper_column` 分支）。
     - 在兼容旧字段 `ar_ii_ion_fraction` 时保留原历史重放公式不改旧数值，同时将 `0.0` 明确定义为“关闭 Ar II 贡献”（或统一在请求层与核心层一致拦截 `<= 0`）。
   - **选项 B**：全仓统一改用单电离比例 $x \in [0, 1)$ 并在中性气体模式换算 $n _ {\mathrm{Ar}^+} = n _ {\mathrm{Ar}} \cdot x / (1 - x)$ （注意：将改变现有 `BroadbandForwardParameters` 语义，须与历史五组重放显式版本隔离）。
3. **裁决项 D-R1-03（对应 A01）：ADR-0029 分层配置与八预设兼容策略**
   - 确认是否采纳 [ADR-0029](decisions/ADR-0029-scientific-model-taxonomy-and-presets.md)，将现行 8 种 `species_mode` 降级为只读 **Scientific Presets**，底层改用正交分层科学配置。

### 11.2 R1 实施工作包预览（待 R0 验收与上述裁决后启动）

| 子任务 | 内容 | 验收门禁（G-R1） |
|---|---|---|
| R1-01 | 建立项目物理量与单位权威字典（文档 + 校验约束） | 每个物理量具备唯一字段名、SI 单位、数学定义与值域 |
| R1-02 | 按 D-R1-01 / D-R1-02 修复 A03、A04、A13 | 单因素灵敏度测试证明所有暴露输入均有非零物理响应，0 值边界零 500 异常，五组历史正演保持精确匹配 |
| R1-03 | 按 ADR-0029 实现正交分层科学配置与 8 预设兼容映射 | 无关参数在 Pydantic 层被 `extra="forbid"` 拒绝；8 预设映射逐项测试通过 |
| R1-04 | 独立只读复审与 CI 门禁 | `ruff`、`mypy src backend`、定向与 CI 等价 pytest、五组重放、冻结 `contract_v2.py` 全绿 |

---

## 12. R0 回归基线摘要与停步声明

本轮 R0 执行的全部质量与回归基线命令及精确输出计数详见 [tasks/todo.md](../tasks/todo.md) 本轮记录，并由 [test_v08_r0_architecture_audit.py](../tests/test_v08_r0_architecture_audit.py) 固化自动审计断言（含 A03/A04 现状特征化测试与 `strict=True` 缺陷 `xfail` 标记）。

按整顿协作规约，R0 交付完成后**立即停止**，不进入 R1–R7 实施，等待负责人与独立只读审查者按 `G-R0` 门禁完成验收并对 D-R1-01 至 D-R1-03 做出裁决。
