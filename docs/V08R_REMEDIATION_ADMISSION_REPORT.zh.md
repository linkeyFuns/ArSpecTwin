# ArSpecTwin V0.8-R 系统架构整顿与下一科研模块开发准入报告

> 当前开发准入由第 6 节的 R8 验收状态决定。第 5 节保留 R0–R7 当时的审查结论。

- **报告日期**：2026-12-15（Asia/Shanghai）
- **整顿基线**：`main @ 19a5d5ba75275e27a51eb91dd3d7b7e2b8081774`（PR #24、#25 已合并）
- **整顿分支**：`refactor/v08-r-architecture-remediation`（基于独立 R0 分支 `chore/v08-r0-architecture-audit @ 7800595`）
- **冻结契约保护**：`src/arspectwin/spectra/contract_v2.py` git blob 维持 `7a450905fba892d1a7f920458a69256384c46160`（零改动）
- **软件包版本与真实实验边界**：Formal package metadata 保持 `0.2.0`；`V07-A` Stage 1–3 与 `EXP-AR` 真实实测继续 `PAUSED / BLOCKED`，不宣称 E4/E5 实验验证。

---

## 1. 整顿目标与负责人裁决落实

本轮在功能扩张冻结期内按 `R0 → R1 → R2 → R3 → R4 → R5 → R6 → R7` 八个连续原子提交逐阶段完成系统架构与科学参数整顿，全面落实负责人对三项核心问题的正式裁决：

1. **D-R1-01（Ar 玻尔兹曼布居模式）**：落地互斥判别联合双分支 `BoltzmannUpperColumnPopulationSpec` 与 `BoltzmannNeutralGasPopulationSpec`；统一工作台预设默认选用 `boltzmann_upper_column`（真正消费用户输入的 `total_upper_column_density_m2`），切换 `boltzmann_neutral_gas` 时显式消费 `neutral_argon_density_m3` 与 `line_of_sight_m`，并显式透出 `ar_ii_excitation_temperature_eV`，彻底消除 A03 与 A13 隐式默认与断链消费。
2. **D-R1-02（Ar II 相对含量物理量字典拆分）**：建立权威物理量字典（[PHYSICAL_QUANTITY_DICTIONARY.zh.md](PHYSICAL_QUANTITY_DICTIONARY.zh.md) 与 `scientific_spec.py::PHYSICAL_QUANTITY_DICTIONARY`），拆分三个无歧义字段：`ar_ii_to_ar_i_density_ratio`（ $r = n _ {\mathrm{Ar}^+} / n _ {\mathrm{Ar}}$ ）、`single_ionization_fraction`（ $x = n _ {\mathrm{Ar}^+} / (n _ {\mathrm{Ar}} + n _ {\mathrm{Ar}^+})$ ）与 `ar_ii_to_ar_i_upper_column_ratio`（ $N _ {u,\mathrm{II}} / N _ {u,\mathrm{I}}$ ），统一 `0.0` 表示关闭 Ar II 贡献，同时保留 `ar_ii_ion_fraction` 兼容别名确保五组历史正演逐位复现。
3. **D-R1-03（ADR-0029 采纳）**：正式采纳并实施 [ADR-0029](decisions/ADR-0029-scientific-model-taxonomy-and-presets.md)，将 8 种 `VirtualPhysicsMode` 降级为科研预设（`SCIENTIFIC_PRESETS`），底层统一映射为正交分层 `ScientificModelSpec`。

---

## 2. A01–A14 问题闭环总表

| 编号 | 严重度 | 整顿阶段 | 交付模块 / 证据 | 闭环状态 |
|---|---|---|---|---|
| A01 | P0 | R1 | `simulate/scientific_spec.py`、`ADR-0029`（已采纳）、`test_v08_r1_scientific_taxonomy_and_params.py` | **CLOSED** |
| A02 | P0 | R3 | `simulate/scene.py::SourceSynthesisSpec`（无 `observation` 字段）、`backend/m2_simulator.py` 移除硬编码 `observation`、`test_v08_r3_layer_contracts.py` | **CLOSED** |
| A03 | P0 | R1 | `backend/virtual_lab.py`、`VirtualInstrumentLab.tsx` 双分支隔离；单因素实测 `total_upper_column_density_m2` 精确 $100\times$ 线性响应且无关参数不再污染哈希 | **CLOSED** |
| A04 | P0 | R1 | `broadband_forward.py` 三字段拆分与互斥校验、`0.0` 安全关闭 Ar II 无 500 崩溃；实测 $r = 0.5$ 与 $x = 1/3$ 谱逐点等价 | **CLOSED** |
| A05 | P0 | R2 | `simulate/capability_registry.py`、`GET /api/scene-lab/virtual/capabilities`、`POST /check-compatibility` 前置 $\Omega _ {\mathrm{valid}}$ 交集门禁 | **CLOSED** |
| A06 | P0 | R3 | `simulate/layer_contracts.py`、`SceneCapabilities` 扩展分子与瞬态字段、`UnifiedSourceSummary` | **CLOSED** |
| A07 | P0 | R4 | `simulate/authoritative_entries.py` 7 项科研任务权威映射 + `test_v08_r4_entries_and_dependency_guard.py` 跨入口逐位等价测试 | **CLOSED** |
| A08 | P1 | R3 / R5 | `FivePartRunIdentity` 五类独立身份 + `synthesize(save_artifacts=True)` 纯物理无仪器独立落盘与 `POST /runs/{run_id}/replay` 冷重放 | **CLOSED** |
| A09 | P1 | R3 / R5 | `VirtualObservationResult.physical_integration_bounds_m` + `SpectralDomainLedger` 显式记录五类波段与瞬态扩展积分域标记 | **CLOSED** |
| A10 | P1 | R6 | `frontend/src/App.tsx` 重组为「科研工作台 / 历史结果浏览器 / 兼容参考与实验接入」三大任务分组，历史浏览器完全隔离 | **CLOSED** |
| A11 | P1 | R4 | `scripts/audit_package_imports.py --check` 升级为完整 L0–L6 架构守卫 + 六包环/模块环棘轮（0 新增包边、`package_edges=127`） | **CLOSED** |
| A12 | P2 | R0 / R7 | R0 审计报告与 6 份机读清单 + 本 R7 准入报告 + `ARCHITECTURE.md` / `project_status.zh.md` / `TASKS.md` 同步（保留历史归档原貌） | **CLOSED** |
| A13 | P0 | R1 | `neutral_argon_density_m3` 与 `ar_ii_excitation_temperature_eV` 显式纳入请求、分层契约、UI 与哈希，零隐式默认 | **CLOSED** |
| A14 | P1 | R3 / R6 | `photon_energy_convention` 在 `synthesize` / `observe` 与前端界面显式透出；`App.tsx` 首屏默认页切至 `sceneLab` | **CLOSED** |

---

## 3. 硬门禁验收矩阵（ $G _ {\mathrm{R0}}$ 至 $G _ {\mathrm{R7}}$ ）

| 门禁 | 核心验收问题 | 实测证据 | 结论 |
|---|---|---|---|
| $G _ {\mathrm{R0}}$ | 架构规范是否明确且一致？ | 独立只读审查 `7800595`：**Critical 0 / Required 0 / Suggestion 3**；6 份机读清单 `139,830` 字节 `< 1 MB` | **PASS** |
| $G _ {\mathrm{R1}}$ | 科学参数是否具有正确语义并实际参与计算？ | `test_v08_r1_scientific_taxonomy_and_params.py` + `test_v08_r0_architecture_audit.py` 本地真实 NIST 单因素验证全绿 | **PASS** |
| $G _ {\mathrm{R2}}$ | 模型及数据适用域是否可自动判定？ | `test_v08_r2_capability_registry.py` 验证前置交集拒绝、无仪器不截断源谱、合成 2 线 Ar 与 EEDF `unreviewed` 标注 | **PASS** |
| $G _ {\mathrm{R3}}$ | 科学层间数据契约是否统一？ | `test_v08_r3_layer_contracts.py` 验证无仪器 `SourceSynthesisSpec`、五类身份分离、瞬态扩展积分域五域账本 | **PASS** |
| $G _ {\mathrm{R4}}$ | 相同计算是否存在未经说明的平行实现？ | `test_v08_r4_entries_and_dependency_guard.py` 跨入口逐位等价 + `audit_package_imports.py --check` 通过 L0–L6 守卫（`127` 包边） | **PASS** |
| $G _ {\mathrm{R5}}$ | 科研结果是否完整、可追溯和可重放？ | `test_v08_r5_pure_physics_artifacts_and_replay.py` 验证纯物理与观测双模式归档、空缓存重放摘要一致及 409 防篡改拒绝 | **PASS** |
| $G _ {\mathrm{R6}}$ | 用户是否有明确且不重复的科研操作入口？ | `App.tsx` 三大任务分组 + `VirtualInstrumentLab.tsx` 参数同步；`oxlint` 34 文件 0 错 0 告警，`tsc -b && vite build` 通过 | **PASS** |
| $G _ {\mathrm{R7}}$ | 科学回归、架构测试和独立审查是否通过？ | `9af26ac` 通过 `arspectwin.verify` 全栈检查、五组历史正演 `5 cases matched exactly.`、L0–L6 守卫与 V0.8-R 本地 32 项 / CI 过滤 25 项测试，冻结 `contract_v2.py` 未变；二轮独立只读复审（`9af26ac`）判定 **`PASS`（Critical 0 / Required 0 / Suggestion 3）** | **PASS** |

---

## 4. 明确保留的科学限制与未宣称边界

以下限制在能力注册表与文档中明确登记，不因架构整顿通过而被误宣为已解决：

1. **真实实验与标定（E4–E6）**：`V07-A` Stage 1–3 与 `EXP-AR` 维持 `PAUSED / BLOCKED`，无真实同域标定与独立放电实测验证。
2. **未审核或未实现物理**：`m2_eedf` 逆向速率维持 `unreviewed`（`EEDF-PHYS`）；Ar II 态分辨 CR（`V04-W2`）、Saha/准中性自洽平衡、Ar–N₂ 耦合碰撞能量转移、N₂ SPS $v' \ge 1$ 振动带与第一正/负系均显式登记于 `UNIMPLEMENTED_CAPABILITIES`。
3. **历史依赖债务棘轮**：L5–L6 历史六包强连通分量（`datasets/identifiability/infer/learn/platform/simulate`）与 6 条历史 L5 → L6 边已登记在 `scripts/audit_package_imports.py` 有限棘轮白名单内（只减不增），L0–L4 保持零向上依赖。
4. **机器学习基准**：V08-H08 三个学习候选均未通过科学准入条件，继续处于未准入状态。

---

## 5. 独立只读复审闭环记录与下一科研模块开发准入状态

### 5.1 首轮独立只读复审（基线 `722132f`）与闭环修复

首轮独立只读复审给出 `HOLD FOR FIXES`（Critical 0 / Required 5 / Suggestion 5），本轮已逐项闭环并补齐自动化回归测试：

1. **REQ-1（显式 `scientific_spec` fail-closed）**：`VirtualPhysicsRequest` 现拒绝非 Ar 玻尔兹曼模式传入显式 `scientific_spec`，并拦截虚拟实验室端不支持的 `uniform_slab`、`wavelength_medium="air"`、手动线宽、`include_continuum=True` 与物种不匹配；Ar II 载入改由 `spec.species_composition.species` 驱动，且 `_entry_identity` 与 `SpectrumV2` 网格声明同步消费 `spec` 的波段与光子能量约定。
2. **REQ-2（`FivePartRunIdentity` 抗碰撞补全）**：`PrescribedArN2SuperpositionSpec` 新增 `ar_gaussian_sigma_m` 字段；`backend/virtual_lab.py` 新增 `_five_part_for_entry()` 在 `synthesize()` 与 `observe()` 统一将非 Maxwellian EEDF 分布表纳入 `extra_kinetics_payload`，消除 `m2_eedf` 与 `ar_n2` 的 `kinetics_state_sha256` 碰撞。
3. **REQ-3（瞬态归档防篡改全覆盖）**：`VirtualLabService.replay_run()` 遍历校验 `manifest["artifacts"]` 中登记的全部产物（含 `result.json` 与 `transient-spectra.npz`），任一文件被篡改均以 HTTP 409 fail-closed 拒绝。
4. **REQ-4（前置兼容门禁介质与稳态全覆盖）**：`evaluate_scientific_compatibility()` 补充 `instrument.wavelength_medium` 与源谱介质一致性校验，以及稳态源谱波段对仪器观测通带（含 `wavelength_offset_nm` 与扫描单色仪半通带）的完整覆盖检查。
5. **REQ-5（门禁诚实登记）**：本报告在二轮独立只读复审通过前维持 `G-R7 = VERIFYING` 与 $G _ {\mathrm{next}} = \mathrm{PENDING}$ ，仅在终审实证达到 `Critical 0 / Required 0` 后收口。
6. **五项 Suggestion 同步落地**：`scripts/audit_package_imports.py` 新增未登记 `arspectwin.*` 包 fail-closed 退出；`VirtualInstrumentLab.tsx` 修正切换单电离比例自动换算 $r / (1 + r)$ 、`ar_i_ar_ii` 默认 `400–500 nm` 窗口及观测响应不重复覆盖 Step 1 产物链接；`replay_run` 捕获 schema 校验异常返回 422；`ar_i_ar_ii` 零 Ar II 辐射时 `line_counts["Ar II"] = 0`；`TASKS.md` 同步分支名。

### 5.2 二轮独立只读复审结论（固定提交 `9af26ac`）

独立只读复审智能体对 `9af26ac`（覆盖增量 `722132f..9af26ac` 与全量 `19a5d5b..9af26ac`）逐项核验 REQ-1 至 REQ-5、Sug-1 至 Sug-5、冻结 `contract_v2.py`、`0.2.0` 版本号、`V07-A` / `EEDF` 科学边界及本地复跑实测，给出最终裁决：

- **裁决**：**`VERDICT: PASS`（Critical: 0 | Required: 0 | Suggestion: 3）**；
- **非阻塞后续建议（登记留痕）**：
  1. `VirtualPhysicsRequest` 显式传入 `scientific_spec` 且 `broadening_mode == "doppler_gas_temperature"` 时，可进一步要求显式设置 `gas_temperature_K`（避免回退外层默认）；
  2. `evaluate_scientific_compatibility()` 中 `half_passband_nm` 可与瞬态运行态同步涵盖 `pmt_mcs_time_resolved`，并可在 `ScientificModelSpec` 内交叉核验 `preset_id`；
  3. 终审收口文档 `docs/project_status.zh.md`、`TASKS.md` 与本报告已于本收口提交同步对齐 `9af26ac` 与二轮复审结论。

### 5.3 下一科研模块开发准入结论

$$
G _ {\mathrm{next}} = G _ {\mathrm{R0}} \land G _ {\mathrm{R1}} \land G _ {\mathrm{R2}} \land G _ {\mathrm{R3}} \land G _ {\mathrm{R4}} \land G _ {\mathrm{R5}} \land G _ {\mathrm{R6}} \land G _ {\mathrm{R7}} = \mathrm{TRUE}
$$

基于 `9af26ac` 二轮独立只读复审 **`PASS`（Critical 0 / Required 0）**，ArSpecTwin 已满足解除功能扩张冻结并进入下一科研模块开发的工程与架构准入条件（待负责人核准推送远端与 PR 合并）。后续新增物理物种、动力学过程或诊断模块须持续遵循：L0–L6 依赖守卫零新增违例、物理量登记入 `PHYSICAL_QUANTITY_DICTIONARY`、能力登记入 `CAPABILITY_REGISTRY` 并附单因素参数消费测试。

## 6. R8 遗留问题验收

PR #26 已合入 `main@75e91d4`，合并后 [GitHub CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49503634792) 通过。复核发现部分越界观测及含量切换条件仍需修复，见 [有效域讨论](https://github.com/linkeyFuns/ArSpecTwin/pull/26#discussion_r4926512839) 与 [Ar II 讨论](https://github.com/linkeyFuns/ArSpecTwin/pull/26#discussion_r4926512849)。

| R8 验收项 | 实现与本地证据 |
|---|---|
| Ar II 物理量切换 | 后端双向换算。前端保留用户录入的物理参数与缓存身份。浏览器实测密度比 0.5 显示为电离比例约 1/3，电离比例 0.99 显示为密度比约 99。上态柱密度比单独保存。 |
| 波长有效域与 PMT 门禁 | 请求源谱、模型、介质和仪器声明的有效域均须覆盖完整观测通带。先应用零点偏移，扫描及 PMT 再加入矩形半通带。预检和执行共用 PMT 门控区间及触发抖动节点。扫描路径另核对响应曲线覆盖。 |
| 温度及预设 | 显式 Doppler 展宽要求气体温度，温度进入物理身份和谱计算。预设由物种、布居、时间及分子耦合配置校验。历史归档如曾使用外层气体温度，重放在内存恢复该值。结果以 `legacy_doppler_temperature_recovered=true` 标记，原记录可下载，五类身份及整体重放核验均判为不匹配。 |
| SCC 守卫 | 登记基线模块强连通分量内的实际环路边。允许删除边及缩小或拆分分量，拒绝新增环路边，包括历史分量成员之间的新环。 |
| 跨入口等价 | Maxwellian M2、非 Maxwellian EEDF、瞬态 Ar I、N₂ 三重态、两种 N₂ 耦合的 Ar/N₂ 混合谱均通过数组精确对照。本地 M2 路径使用已绑定的实际输入。 |

兼容预检接口 `/api/scene-lab/virtual/check-compatibility` 现在默认检查所传仪器，契约与观测接口一致。只需核查物理源谱时，可以省略仪器或设置 `instrument_enabled=false`。

本地定向回归通过 87 项。全栈验证通过 Ruff、mypy、113 项后端测试、前端检查和构建。复审修订后依赖守卫通过，五组历史正演仍精确匹配。Linux 补充检查有两项 M1 回环测试超时，已在同一环境的 `75e91d4` 基线复现。

独立只读复审已通过，固定代码提交为 `fa906b8f4e3b818e8ddb9cf720c489c9f572f880`，Critical 0、Required 0。两份由基线代码生成的旧归档均确认谱值一致，历史身份仍独立核验。

R8 开发准入以 [PR #27](https://github.com/linkeyFuns/ArSpecTwin/pull/27) 的合并记录及 [GitHub 检查](https://github.com/linkeyFuns/ArSpecTwin/pull/27/checks) 为准。常规矩阵及手动全量检查通过、审查阻断清零且 PR 已合入 `main`，即达到工程准入。真实仪器标定继续暂缓。
