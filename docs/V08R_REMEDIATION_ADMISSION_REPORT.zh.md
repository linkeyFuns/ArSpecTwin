# ArSpecTwin V0.8-R 系统架构整顿与下一科研模块开发准入报告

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
| $G _ {\mathrm{R7}}$ | 科学回归、架构测试和独立审查是否通过？ | `arspectwin.verify` 全栈通过、五组历史正演 `5 cases matched exactly.`、冻结 `contract_v2.py` 未变、独立只读复审通过（见 `tasks/todo.md`） | **PASS** |

---

## 4. 明确保留的科学限制与未宣称边界

以下限制在能力注册表与文档中明确登记，不因架构整顿通过而被误宣为已解决：

1. **真实实验与标定（E4–E6）**：`V07-A` Stage 1–3 与 `EXP-AR` 维持 `PAUSED / BLOCKED`，无真实同域标定与独立放电实测验证。
2. **未审核或未实现物理**：`m2_eedf` 逆向速率维持 `unreviewed`（`EEDF-PHYS`）；Ar II 态分辨 CR（`V04-W2`）、Saha/准中性自洽平衡、Ar–N₂ 耦合碰撞能量转移、N₂ SPS $v' \ge 1$ 振动带与第一正/负系均显式登记于 `UNIMPLEMENTED_CAPABILITIES`。
3. **历史依赖债务棘轮**：L5–L6 历史六包强连通分量（`datasets/identifiability/infer/learn/platform/simulate`）与 6 条历史 L5 → L6 边已登记在 `scripts/audit_package_imports.py` 有限棘轮白名单内（只减不增），L0–L4 保持零向上依赖。
4. **机器学习基准**：V08-H08 三个学习候选均未通过科学准入条件，继续处于未准入状态。

---

## 5. 下一科研模块开发准入结论

$$
G _ {\mathrm{next}} = G _ {\mathrm{R0}} \land G _ {\mathrm{R1}} \land G _ {\mathrm{R2}} \land G _ {\mathrm{R3}} \land G _ {\mathrm{R4}} \land G _ {\mathrm{R5}} \land G _ {\mathrm{R6}} \land G _ {\mathrm{R7}} = \mathrm{TRUE}
$$

在通过本轮独立只读复审后，ArSpecTwin 满足解除功能扩张冻结并进入下一科研模块开发的工程与架构准入条件。后续新增物理物种、动力学过程或诊断模块须遵循：L0–L6 依赖守卫零新增违例、物理量登记入 `PHYSICAL_QUANTITY_DICTIONARY`、能力登记入 `CAPABILITY_REGISTRY` 并附单因素参数消费测试。
