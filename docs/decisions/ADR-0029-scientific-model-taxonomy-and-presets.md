# ADR-0029 科学模型正交分类与科研预设迁移草案

状态：已采纳并实施（Accepted & Implemented in V0.8-R1，负责人于 2026-12-15 正式批准 D-R1-01/02/03）。日期：2026-12-15。基线：`main @ 19a5d5b`。

## 背景与问题（A01 / A03 / A04 / A13）

当前统一虚拟光谱实验室（`backend/virtual_lab.py`）通过单一平铺枚举 `VirtualPhysicsMode` 管理八种计算模式：

`ar_i`、`ar_i_ar_ii`、`n2_sps`、`n2_triplet`、`m2_cr`、`m2_eedf`、`ar_n2`、`transient_ar_i`。

经 R0 审计核实，这八个值把六个以上相互独立的科学维度混杂在同一分类层：

| 现行 `species_mode` | 物种组成 | 布居来源 | 动力学网络 | 电子能量分布（EEDF） | 时间模式 | 光谱系统 | 分子精细结构 | 物种耦合 | 传输模型 |
|---|---|---|---|---|---|---|---|---|---|
| `ar_i` | Ar I | 截断 Boltzmann（当前实为中性气体模式） | 无 | 不适用 | 稳态 | NIST 全真空原子线 | 不适用 | 单物种 | 光学薄 |
| `ar_i_ar_ii` | Ar I + Ar II | 独立截断 Boltzmann（存在 A04/A13 语义问题） | 无 | 不适用 | 稳态 | NIST 全真空原子线 | 不适用 | 非耦合独立布居 | 光学薄 |
| `n2_sps` | N₂ | 给定转动 Boltzmann + $v'=0$ 上态柱密度 | 无 | 不适用 | 稳态 | N₂ SPS（ $v'=0$ 三带） | Hund case (b) | 单物种 | 光学薄 |
| `n2_triplet` | N₂ | 同上 | 无 | 不适用 | 稳态 | N₂ SPS（ $v'=0$ 三带） | 精确 $3\times 3$ $^3\Pi$ 中间耦合 | 单物种 | 光学薄 |
| `m2_cr` | Ar I | 15 态稳态 CR 求解 | M2 15 态 139 过程 | Maxwellian | 稳态 | 29 条 4p–4s 线 | 不适用 | 单物种 | 光学薄（含共振逃逸因子） |
| `m2_eedf` | Ar I | 15 态稳态 CR 求解 | M2 15 态 139 过程 | 外部 EEDF（`unreviewed`） | 稳态 | 29 条 4p–4s 线 | 不适用 | 单物种 | 光学薄（含共振逃逸因子） |
| `ar_n2` | Ar I（2 条合成示例线）+ N₂ | 独立给定布居 | 无 | 不适用 | 稳态 | 合成 Ar 线 + N₂ SPS | 可选 Hund (b) / 三重态 | 独立线性叠加 | 光学薄 |
| `transient_ar_i` | Ar I | 15 态刚性 ODE 瞬态 CR | M2 15 态（1–5 eV 查表） | Maxwellian（时变驱动） | 瞬态 | 29 条 4p–4s 线 | 不适用 | 单物种 | 光学薄 |

该设计的直接后果：

1. 每增加一种合法组合（例如给 Ar Boltzmann 增加均匀平板自吸收、给 `m2_cr` 切换介质、或后续引入 N₂⁺），都需要同步扩展枚举、`VirtualPhysicsRequest` 扁平字段、`_PHYSICAL_FIELDS` 手工白名单、前端表单分支及测试。
2. 扁平请求模型导致无关字段在错误模式下仍被接受并参与哈希或校验（例如 A03：`total_upper_column_density_m2` 在默认中性气体分支未被消费；A04：`ar_ii_ion_fraction = 0.0` 在纯 `ar_i` 模式下仍触发底层异常）。

## 拟定决定（面向 R1 实施）

### 1. 确立三个独立架构视角

- **科学计算架构（L0–L6）**：数据与契约（L0）→ 状态与动力学（L1）→ 本征谱（L2）→ 辐射传输（L3）→ 可选虚拟仪器（L4）→ 诊断（L5）→ 应用编排（L6）。
- **软件模块架构**：按分层契约组织类型与算子，不以工作台模式名命名底层科学数据结构。
- **用户工作流架构**：允许向科研用户提供一键式「科研预设（Scientific Preset）」，但预设只是底层分层配置的命名模板，不再作为后端物理分支的权威模型标识。

### 2. 正交分层科学配置（R1 目标结构）

将物理源谱请求拆分为以下独立子契约，避免跨模式无关字段共存：

1. **`species_composition`（物种组成与耦合声明）**：显式列出参与物种（`Ar I`、`Ar II`、`N2`）与物种耦合模式（`single_species`、`independent_superposition`；暂不支持 `coupled_kinetics`，在能力门禁层拒绝）。
2. **`population_model`（L1 布居与动力学配置，判别联合）**：
   - `boltzmann_neutral_gas`（显式要求 `neutral_argon_density_m3`、`line_of_sight_m`、`excitation_temperature_eV`；如含 Ar II 须显式传入经 R1 裁决的离子含量字段与 `ar_ii_excitation_temperature_eV`，禁止隐藏默认值）；
   - `boltzmann_upper_column`（显式要求 `total_upper_column_density_m2`、`excitation_temperature_eV`；不含未消费的 `neutral_argon_density_m3`）；
   - `prescribed_partial`（显式逐能级布居，用于 Ar II 外部布居与受控 Ar/N₂ 叠加）；
   - `reduced_cr_steady`（区分 `eedf_model = "maxwellian"` 与 `"tabulated_eedf"`，后者强制携带 `review_status = "unreviewed"` 与 `onset_policy`）；
   - `reduced_cr_transient`（显式驱动轨迹与刚性求解器选项）；
   - `molecular_rotational_boltzmann`（显式 `rotational_temperature_K`、`upper_v0_column_density_m2`）。
3. **`radiation_and_structure`（L2 辐射过程与光谱结构）**：线型展宽模型（Doppler / physical plasma / manual）、分子耦合模型（`hund_case_b_spin_summed` / `exact_3pi_triplet_reference`）、连续谱开关、光子能量约定。
4. **`transfer_model`（L3 辐射传输）**：`optically_thin` 或 `uniform_slab`（含明确光学厚度来源：`boltzmann_lower_levels` / `explicit_4s_metastable_override`）。
5. **`spectral_representation`（数值表示，与物理状态分离）**：波长介质（`vacuum` / `air`）、请求输出窗、源谱采样尺度（`source_sampling_fwhm_nm`）。

### 3. 可独立表达维度 vs 必须受科学兼容性门禁约束的组合

- **可独立表达**：物种内线宽参数、输出显示波段、采样分辨率、是否启用虚拟仪器及仪器类型（在同一时间体制内）、随机种子。
- **必须受 R2 能力注册表强制约束（执行前拒绝）**：
  - `reduced_cr_transient` 仅兼容瞬态虚拟仪器（`pmt_mcs_time_resolved`、`gated_intensified_array`）或无仪器理想快照，拒绝稳态阵列/扫描仪器；
  - `reduced_cr_transient` 暂不兼容 `tabulated_eedf` 与 `uniform_slab` 自吸收；
  - `ar_n2` 受控叠加暂仅支持 `independent_superposition` + `optically_thin`，拒绝自吸收与耦合动力学，且必须显式标明 Ar I 为 2 条合成示例线（除非切换至完整 NIST 源表）；
  - `molecular_rotational_boltzmann` 暂仅支持 `v'=0` 三带与光学薄，Hund (b) 在 `FWHM < 0.25 nm` 或非固定 Gaussian 线型时触发适用域警示或切换建议。

### 4. 现有八种模式的兼容迁移策略

保留 `ar_i`、`ar_i_ar_ii`、`n2_sps`、`n2_triplet`、`m2_cr`、`m2_eedf`、`ar_n2`、`transient_ar_i` 作为只读映射的 **Scientific Presets**（`preset_id -> 分层配置`）。R1 阶段为旧 API 载荷提供显式兼容适配（带弃用/迁移元数据），确保既有回归与历史配置重放不静默破坏；五组历史正演与冻结的 `contract_v2.py` 保持零改动。

## 备选方案、代价与风险

- **备选方案**：保留平铺 `VirtualPhysicsMode` 枚举，仅在每个分支内部增加 `if` 判断修复 A03/A04。代价是每新增物理选项仍需复制分支与 `_PHYSICAL_FIELDS`，无法根治 A01/A06/A08。
- **采用分层配置的代价**：R1/R3 需要编写兼容映射层与迁移测试，并要求负责人先行裁决 A03（Ar 默认布居模式）与 A04（Ar II 含量物理量字典）。

## 验证（R1/R2 准入条件）

1. 任何未在当前选定 `population_model` 中参与计算的科学参数均在 Pydantic 判别联合层被 `extra="forbid"` 直接拒绝。
2. 8 个既有预设到分层配置的映射有完整单元测试，且单因素灵敏度测试证明全部保留参数均对粒子布居或光谱产生非零物理响应。
3. 所有非法跨维组合在 R2 能力注册表前置校验阶段被拒绝并给出可机读原因。
