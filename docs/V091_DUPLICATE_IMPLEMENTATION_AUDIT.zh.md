# ArSpecTwin V0.9.1 全仓重复实现深度审计（V09.1-A）

审计日期：2026-12-16 · 审计基线：`main @ b2ea473` · 工作分支：`refactor/v091-architecture-consolidation`

本审计不以函数名称相似或相异作为判断依据，而是对全仓每一组疑似重复/重叠实现从 **8 个维度** 逐项比对源码：
1. 公式是否相同；2. 输入参数是否相同；3. 参数单位是否相同；4. 数值算法是否相同；5. 边界条件是否相同；6. 默认参数是否相同；7. 输出物理意义是否相同；8. 是否存在经过验证的历史差异。

---

## 1. 重复与重叠实现总地图（12 组）

| 编号 | 类别 | 涉及源码位置 | 判定结论 | 目标处置阶段 |
|---|---|---|---|---|
| `DUP-01` | 科学配置契约双轨 | `backend/virtual_lab.py::VirtualPhysicsRequest` vs `src/arspectwin/simulate/scientific_spec.py::ScientificModelSpec` | **架构级重复配置体系**（必须收敛） | `V09.1-B` |
| `DUP-02` | Ar I / Ar II 宽波段多入口 | `backend/virtual_lab.py` vs `backend/broadband_ar_i.py` vs `backend/scene_lab.py` vs `backend/m1_simulator.py` | **同一底层发射公式，高阶物理特征被分裂到旧入口**（必须合并至 `ScientificModelSpec` + 统一源谱算子） | `V09.1-B` / `D` |
| `DUP-03` | M2 稳态与瞬态速率装配 | `simulate/m2_forward.py::_solve_maxwellian_cr` vs `kinetics/transient_cr.py::build_maxwellian_transient_provider` vs `kinetics/reduced.py::simulate_reduced_cr` | **阶梯/混合装配局部重复；`reduced.py` 物理输入不同严禁强合并** | `V09.1-D` |
| `DUP-04` | M2 EEDF 多入口装配 | `backend/m2_simulator.py::{solve_eedf_cr,diagnose_eedf,simulate_eedf_spectrum}` vs `backend/virtual_lab.py`（ `m2_eedf` ）vs `backend/m2_eedf_rates.py` | **核心已共享 `solve_tabulated_eedf_cr`，但后端请求模型与前向诊断分裂** | `V09.1-B` / `D` |
| `DUP-05` | N₂ / Ar–N₂ / 瞬态双服务 | `backend/transient_molecular_workbench.py` vs `backend/virtual_lab.py` | **新工作区反向依赖历史服务；N₂ $T_{\mathrm{rot}}$ 反演编排滞留后端** | `V09.1-D` / `F` |
| `DUP-06` | 仪器配置与观测多适配器 | `instrument/virtual_twin.py::VirtualInstrumentConfig` vs `backend/scene_lab.py::{LabArray,LabScan}` vs `backend/m1_simulator.py::InstrumentParametersOverride` | **多套重复仪器参数 Schema**（统一至 `VirtualInstrumentConfig` ） | `V09.1-D` / `F` |
| `DUP-07` | 参数反演与拟合多入口 | `backend/diagnostics_engine.py` vs `backend/m1_recovery_sim.py` vs `backend/m2_retrieval.py` vs `backend/routers/fit.py` vs `backend/transient_molecular_workbench.py::run_n2_sps` | **多套独立反演编排，部分业务可并入 `infer/unified_problem.py` 用例** | `V09.1-D` / `F` |
| `DUP-08` | 权威任务双注册表 | `simulate/authoritative_entries.py::AUTHORITATIVE_TASK_ENTRIES` vs `backend/workbench_operations.py::WORKBENCH_OPERATIONS` vs `backend/workbench_cli.py::CLI_COMMANDS` | **两套注册表分离维护，缺少单一可执行 `ScientificTaskDefinition`** | `V09.1-C` |
| `DUP-09` | 双轴参数扫描双驱动 | `backend/virtual_sweep.py` vs `scripts/virtual_sweep_reference.py` | **后端只支持 4 个预设且禁 `scientific_spec`，参考脚本直接 import `backend.*`** | `V09.1-C` / `D` |
| `DUP-10` | 七套独立运行存储 | `backend/virtual_lab_runs.py`、`virtual_sweep.py`、`diagnostics_engine.py`、`broadband_ar_i.py`、`scene_lab.py`、`m1_simulator.py`、`m2_simulator.py`、`runs.py` | **七套独立目录、清单格式与下载路由**（统一生命周期与版本化读取器） | `V09.1-G` |
| `DUP-11` | 前端双模拟器与历史壳 | `useVirtualLab.ts` + `BroadbandArISimulator.tsx` + `useMolecularWorkbench.ts` + `ResearchArchive.tsx`（30 个历史文件） | **状态分裂、调用旧平铺请求和 `/api/workbench-v07/*`、隐藏而非删除旧页** | `V09.1-E` / `F` |
| `DUP-12` | 19 组 AST 相同函数体 | `src/arspectwin/{datasets,identifiability,infer,simulate}/m1_*.py` 与 `workflows/*.py` | **历史版本化脚本/HTTP 辅助函数重复**（需按产物绑定分级处置，严禁盲删） | `V09.1-F` |

---

## 2. 逐组八维度深度核查

### DUP-01：科学配置双轨制（`VirtualPhysicsRequest` vs `ScientificModelSpec`）

- **公式**：本身不执行物理公式，而是驱动下游算子。
- **输入参数**：`VirtualPhysicsRequest`（ `backend/virtual_lab.py:229` ）平铺 28 个跨模型字段（ `species_mode`、`population_mode`、`ar_ii_ion_fraction`、`maxwellian`、`eedf`、`ar_n2`、`transient` 等）外加一个可选 `scientific_spec`；`ScientificModelSpec`（ `simulate/scientific_spec.py:449` ）采用五层正交结构（ `species_composition`、`population_model`、`radiation_structure`、`transfer_model`、`spectral_representation` ）。
- **参数单位**：存在明显单位分裂——`VirtualPhysicsRequest` 使用 `n2_gaussian_sigma_nm`（nm）、`m2_gaussian_sigma_pm`（pm），而 `ScientificModelSpec.radiation_structure` 统一使用 SI `gaussian_sigma_m` / `lorentz_hwhm_m`（m）；`resolve_scientific_spec()` 在 `virtual_lab.py:446,503` 做隐式 `1e-9` / `1e-12` 换算。
- **数值算法**：无直接数值算法，但决定缓存键（ `_entry_identity` 在 `ar_i/ar_i_ar_ii` 走 `spec.active_physical_state_payload()`，其余 6 种模式仍走平铺字段切片 `_PHYSICAL_FIELDS` ）。
- **边界条件**：**严重不一致**——`VirtualPhysicsRequest._validate_bounds`（ `virtual_lab.py:304–354` ）硬编码拒绝除 `ar_i` / `ar_i_ar_ii` 之外所有模式的显式 `scientific_spec`，且在 `ar_i`/`ar_i_ar_ii` 中拒绝 `wavelength_medium='air'`、`transfer_model.mode='uniform_slab'`、`broadening_mode='physical_plasma'`、`include_continuum=True`、`manual` 线宽！同时 `VirtualPhysicsRequest` 的 `source_min_nm` 范围为 `[190, 1150)` nm，而 `SpectralRepresentationSpec` 范围为 `[45, 7000]` nm。
- **默认参数**：`VirtualPhysicsRequest` 含 20+ 平铺默认值（例如 `ar_ii_ion_fraction=0.05` 旧别名仍在生效），导致未传显式字段时默默落回旧别名。
- **输出物理意义**：二者目标均为表达同一套物理源状态，但 `VirtualPhysicsRequest` 混入了 `save_artifacts` 持久化开关和 `source_sampling_fwhm_nm` 数值采样项。
- **历史差异**：`VirtualPhysicsRequest` 曾被 V0.8-R5 归档的 `request.json` 持久化保存，冷重放 `replay_run` 需通过显式版本化迁移适配器读取旧 `request.json`，而新请求必须直接以 `ScientificSynthesisRequest(scientific_spec, numerical_options, persistence_options)` 为唯一权威。

### DUP-02：Ar I / Ar II 宽波段多入口（`virtual_lab` vs `broadband_ar_i` vs `scene_lab` vs `m1_simulator`）

- **公式**：四者线发射均委托 `spectra/atomic.py::atomic_m1_spectrum`（ $I_{ul} = N_u A_{ul}\Delta E / (4\pi)$ ）；`virtual_lab`、`broadband_ar_i`、`scene_lab` 共同调用 `simulate/broadband_forward.py` 的核心函数（ `calculate_broadband_source` / `calculate_vacuum_plasma_source` ）。
- **输入参数**：`broadband_ar_i.py` 与 `scene_lab.py` 接受完整 `BroadbandForwardParameters`（含 A1 `physical_plasma`、A2 `self_absorption_mode` + `metastable_4s_density_m3`、A3 `include_continuum` + `electron_density_m3`/`electron_temperature_eV` + `continuum_gaunt_ff`/`continuum_biberman_xi_fb` ）；`virtual_lab.py` 构造 `BroadbandForwardParameters` 时只传了 Doppler 光学薄子集，丢弃了 A1/A2/A3！`m1_simulator.py` 使用 12 线选择表 YAML + 固定均匀网格。
- **参数单位**：`BroadbandForwardParameters` 线宽用 pm、波段用 nm、温度用 eV/K、密度用 $\mathrm{m}^{-3}$ 或 $\mathrm{m}^{-2}$ ；内部核心 `atomic_m1_spectrum` / `broadening.py` 全 SI 米制。
- **数值算法**：
  - `broadband_ar_i.py`（空气介质）使用 `build_broadband_source_grid(..., gaussian_core_samples=33, minimum_spacing_m=1e-16)`，且默认加载 200–1100 nm 空气 NIST 原始导出（332 Ar I + 296 Ar II）；
  - `virtual_lab.py` / `scene_lab.py`（真空介质）使用 `gaussian_core_samples=129, minimum_spacing_m=0.0`，加载全真空 45–7000 nm 清单（3319 源行 / 735 可计算跃迁），并强制执行有限窗口解析线面积核对（相对误差 $\le 10^{-3}$ ）；
  - `m1_simulator.py` 使用均匀网格 + `grid_convergence.py` 自适应加密核对。
- **边界条件**：空气介质受 Peck–Reeder 185–1700 nm 限制；真空介质允许 45–7000 nm 但施加 1500 条线与 $9\times 10^8$ 线型求值预算。
- **默认参数**：`broadband_ar_i.py` 默认 `population_mode="boltzmann_neutral_gas"`、`photon_energy_convention="hc_over_tabulated_wavelength"`、`T_exc=0.70 eV`、`T_g=400 K`；`virtual_lab.py` 默认 `population_mode="boltzmann_upper_column"`、`photon_energy_convention="level_energy_difference"`、`T_exc=1.0 eV`、`T_g=600 K`。
- **输出物理意义**：`broadband_ar_i.py` 将源谱与 `GeneralSpectrometerModel` 像素观测耦合为单步输出；`virtual_lab.py` 严格分离本征/出射源谱与虚拟仪器观测。
- **经验证的历史差异**：`m1_simulator.py`（12 线 + `build_m1_simulation_preview`）与 `broadband_ar_i.py`（200–1100 nm 空气介质 + `hc/lambda` 约定 + DCMS/HiPIMS 历史算例）均为五组冻结基准或已验收算例。**结论**：将 A1 物理展宽、A2 均匀平板自吸收、A3 连续谱和 `air/vacuum` 双介质完整纳入 `ScientificModelSpec` 与 `virtual_lab` 统一物理源谱算子，由统一工作台原生支持 DCMS/HiPIMS 预设与无仪器/有仪器解耦观测，随后退役 `BroadbandArISimulator.tsx`、`/api/broadband/ar-i/*`、`/api/scene-lab/run` 与 `/api/m1/simulator/*`（同时保留内核 `build_m1_simulation_preview` 与 `broadband_forward.py` 供五组基准与脚本回归）。

### DUP-03：M2 稳态 CR 与瞬态 CR 的速率装配（`m2_forward` vs `transient_cr` vs `reduced`）

- **公式**：
  - `m2_forward.py::_solve_maxwellian_cr` 与 `transient_cr.py::build_maxwellian_transient_provider` 对基态（已共享 `average_maxwellian_ground_rates` ）、阶梯（ `average_excited_rate` ）、4s 混合（ `average_excited_rate` ）及矩阵装配（ `assemble_temperature_node` ）使用**完全相同的物理公式**。
  - `kinetics/reduced.py::simulate_reduced_cr` 使用外部 Bolsig 查表的 $E/N$ 速率快照（ `RateCoefficientSnapshot` ），不含 Maxwellian 现算积分。
- **输入参数**：前两者均为 `T_e (eV)` + `onset_policy` + `(beta_1s4, beta_1s2)`；`reduced.py` 为 `reduced_field_Td (Td)` + `process_overrides` + `effective_relaxation_snapshot`。
- **参数单位**：一致（SI： $\mathrm{m}^3/\mathrm{s}$ 、 $\mathrm{m}^{-3}$ 、eV / Td）。
- **数值算法**：稳态 M2 在单个 $T _ {\mathrm{e}}$ 下调用 `solve_population` 解线性齐次稳态 $\mathbf{M}\mathbf{n}=0$ ；瞬态 CR 在温度网格 `(1, 2, 3, 4, 5) eV` 预计算 $\mathbf{M} _ {\mathrm{rad}}$ 与 $\mathbf{K}(T _ {\mathrm{e}})$ 后做 Arrhenius–Metzler 凸插值并运行 `Radau`/`BDF` 刚性 ODE。
- **边界条件**：瞬态查表限 $T _ {\mathrm{e}} \in [1, 5]\,\mathrm{eV}$ ；稳态 `m2_simulator.py` 允许 `0.3–15.0 eV`，而 `ReducedCRSteadyPopulationSpec` 约束为 `[1.0, 5.0] eV`（**注意边界不一致，V09.1-D 需显式对齐并记录依据**）。
- **默认参数**：`onset_policy="zero_onset"`、`beta_1s4=0.01`、`beta_1s2=0.1` 一致。
- **输出物理意义**：稳态返回平衡布居，瞬态返回时间轨迹 $\mathbf{n}(t)$ 。
- **历史差异与处置**：在 L1 新增单一共享助手 `kinetics/temperature_rate_bundle.py::build_maxwellian_temperature_selection(...)` 统一组装 14+34+6 通道的 `TemperatureRateSelection`，消除 `m2_forward.py` 与 `transient_cr.py` 中的重复循环；严格保留稳态求解器、瞬态 ODE 求解器与 $E/N$ 查表 `reduced.py` 三个独立求解算子。

### DUP-04：M2 EEDF 三入口装配（`m2_simulator` / `m2_eedf_rates` vs `virtual_lab`）

- **公式**：三者共用 `kinetics/eedf_network.py::solve_tabulated_eedf_cr`（Klein–Rosseland 逆向速率 + `zero_onset_eedf_channel` ）；`diagnose_forward_rates` 仅做前向积分不求逆向速率。
- **输入参数**：`M2EEDFCRRequest` 携带完整 `energy_eV`、`probability_per_eV`、`omitted_probability`、`description` 及 `energy_gap_convention`；但 `ScientificModelSpec` 中的 `ReducedCRSteadyPopulationSpec` 目前**缺失** `eedf_distribution` 字段，被迫借壳 `VirtualPhysicsRequest.eedf`。
- **参数单位**：eV、 $\mathrm{eV}^{-1}$ 、 $\mathrm{m}^{-3}$ ，一致。
- **数值算法**：`m2_simulator.py::simulate_eedf_spectrum` 使用 `calculate_m2_population_spectrum(..., resolve_line_cores=True)` 耦合 `GeneralSpectrometerConfig`，而 `virtual_lab.py` 走 `synthesize_scene(M2EEDFSourceInput)` 解耦输出 `SpectrumV2`。
- **边界条件**：均严格执行 `MAX_UNCOVERED_PROBABILITY = 1e-6`、双能隙必填及 `review_status = "unreviewed"`。
- **默认参数**：一致。
- **输出物理意义**：`/eedf-rates` 返回 54 条前向速率诊断，`/eedf-cr` 返回 54 对正逆速率+15 态布居+矩阵诊断，`/synthesize` 返回解耦物理源谱 `SpectrumV2`（但丢弃了正逆速率明细和矩阵条件数诊断！）。
- **处置**：在 `ReducedCRSteadyPopulationSpec` 中新增显式 `TabulatedEEDFSpec` 子对象（保持 `unreviewed` 硬约束），并让统一 `ScientificSynthesisResponse` 为 CR/EEDF 携带可选的 `kinetics_diagnostics`（态布居、收敛残差、条件数、可选通道速率），将 `M2SimulatorService._load_public_inputs()` 下沉为 L0/L6 共享公开源绑定器 `arspectwin.simulate.m2_public_sources`，随后退役 `/api/m2/simulator/{run,eedf-spectrum,eedf-rates,validate}` 及 `M2Simulator.tsx` / `M2EedfRates.tsx`。

### DUP-05：N₂ / Ar–N₂ / HiPIMS 瞬态双服务与反向历史依赖

- **公式**：完全相同——底层均为 `synthesize_n2_sps_spectrum`、`synthesize_n2_sps_triplet_reference`、`synthesize_ar_n2_mixed_scene`、`solve_transient_cr`、`observe_transient_sr430`。
- **输入参数**：`backend/transient_molecular_workbench.py` 的 `N2SPSRequest`（允许选 `band_ids`、开启三重态对照与 $T_{\mathrm{rot}}$ 反演）、`ArN2MixedRequest`（固定 353.5–362.0 nm 空气网格）、`TransientHiPIMSRequest`（梯形脉冲参数化 + 5 线 SR430 固定配置）；`backend/virtual_lab.py` 使用自由源谱窗口与任意分段驱动节点，但**直接实例化 `TransientMolecularWorkbenchService` 来调用其内部方法 `solve_transient_source` 和 `synthesize_ar_n2_source`**（严重违反最高原则 1.1：当前科研工作区依赖历史工作台！）。
- **参数单位**：`transient_molecular_workbench.py` 的 `TransientHiPIMSRequest` 用 $\mu\mathrm{s}$ （ `pulse_width_us`、`gate_width_us` 等），`virtual_lab.py` 与核心 `TransientPlasmaDrive` 全用 SI 秒 `s`；`N2SPSRequest` 直接把 `ilsf_fwhm_nm` 乘以 $1/(2\sqrt{2\ln 2})$ 充当源谱高斯线宽（混淆了本征线宽与仪器 ILSF！）。
- **数值算法**：`_max_rotational_quantum_for(T_rot)` 在 `transient_molecular_workbench.py:255` 动态缩放 $N _ {\max} \in [55, 130]$ ，而 `virtual_lab.py:1198` 对 `n2_triplet` 硬编码 `max_j_upper=100`、对 `n2_sps` 使用默认 `55`——**高温（如 2500 K）下二者截断尾分数不一致！**
- **边界条件**：`N2SPSRequest` 支持 `air` 和 `vacuum`；`virtual_lab.py` 仅支持 `vacuum`。
- **默认参数**：`N2SPSRequest` 默认 `air`、3 个带 `(0,0)/(0,1)/(0,2)`、`T_rot=650 K`；`virtual_lab` 默认 `vacuum`、`332–383 nm`。
- **输出物理意义**：`run_n2_sps` 把源谱合成与 `solve_inference_problem` 转动温度反演混在同一个接口里；`run_transient_hipims` 把瞬态求解、QSS 滞后比较和固定 SR430 观测混在同一个接口里。
- **处置**：
  1. 将 `_max_rotational_quantum_for`、2 线紫外 Ar 夹具加载、`solve_transient_ar_source` 与 `run_n2_trot_diagnostic` 分别下沉至 `src/arspectwin/spectra/molecular_n2_sps.py`、`src/arspectwin/simulate/multispecies_scene.py`、拟新增模块 `arspectwin.simulate.transient_source` 与拟新增模块 `arspectwin.infer.molecular_recovery`；
  2. 将 N₂ 跨模型 $T_{\mathrm{rot}}$ 反演接入统一诊断接口 `/api/diagnostics/molecular-study`（或统一反演请求分派）；
  3. 解除 `virtual_lab.py` 对 `transient_molecular_workbench.py` 的一切导入，统一高 $T_{\mathrm{rot}}$ 截断策略并补充回归测试，随后正式退役 `/api/workbench-v07/*` 与 `TransientMolecularWorkbench.tsx`。

### DUP-06：虚拟仪器与旧式仪器配置多适配器

- **公式**：底层均调用 `simulate_general_spectrometer`、`predict_synthetic_sr430_counts`、`observe_transient_sr430`。
- **输入参数**：存在三套互斥的仪器配置契约——`VirtualInstrumentConfig`（含 `TrackedParameter` 溯源与 5 类仪器）、`backend/scene_lab.py::{LabArray,LabScan}`、`backend/m1_simulator.py::InstrumentParametersOverride`（被 `m1_simulator`、`m2_simulator`、`broadband_ar_i`、`m1_recovery_sim` 复用）。
- **参数单位**：`LabScan.wavelength_offset_pm` 用 pm，而 `VirtualInstrumentConfig.wavelength_offset_nm` 用 nm。
- **边界条件**：仅 `VirtualInstrumentConfig` 执行完整的能力降级（ `ideal_physical_only` / `broadened_shape_only` / `relative_spectral_shape` / `synthetic_counts` ）、`mode="calibrated"` 拦截以及前置 $\Omega_{\mathrm{valid}}$ 域交集门禁。
- **处置**：`VirtualInstrumentConfig` 作为前端与 REST 唯一权威仪器配置契约；退役 `LabArray`/`LabScan` 及历史工作台专用的 `InstrumentParametersOverride` 路由消费方。

### DUP-07：参数反演与拟合多套入口

- **对比对象**：
  1. `backend/diagnostics_engine.py`（统一反演闭环 + Fisher/SVD + 6 类不确定度 + 虚拟实验设计）；
  2. `backend/routers/fit.py` → `simulate/synthetic_line_fit.py`（D5 单线高斯合成拟合）；
  3. `backend/transient_molecular_workbench.py::run_n2_sps`（N₂ $T_{\mathrm{rot}}$ 跨模型反演）；
  4. `backend/m1_recovery_sim.py`（M1 12 线对数计数 3 参反演 + Fisher）；
  5. `backend/m2_retrieval.py`（M2 历史检索作业队列，依赖本地 `reports/` ）。
- **差异分析**：
  - #1、#3 均底层调用 `infer/unified_problem.py::solve_inference_problem`（同一统一引擎，仅前向模型不同：Ar I 宽波段 vs N₂ SPS）；
  - #2 与 #4 底层均调用 `infer/bounded_fit.py::fit_bounded_wls`，但 #4 绑定于旧 12 线 `GaussianLineInstrumentOperator` 与 `data/processed/` 历史 M1 快照，已被 #1 的全真空统一诊断闭环覆盖；
  - #5 为历史离线 M2 检索产物包装器，依赖本地冻结目录。
- **处置**：将 N₂ $T_{\mathrm{rot}}$ 跨模型反演与单线拟合（去掉 D5 开发标签）统一收敛至 `infer/` 诊断用例与 `/api/diagnostics/*`；退役 `M1RecoverySim.tsx` + `/api/m1/recovery-sim/*` 与 `M2Retrieval.tsx` + `/api/m2/retrieval/*`（历史结果通过版本化只读读取器保留）。

### DUP-08：科研任务双注册表分裂

- **现状**：
  - `src/arspectwin/simulate/authoritative_entries.py::AUTHORITATIVE_TASK_ENTRIES` 登记 7 个 `AuthoritativeTaskEntry`，含手写字符串 `authoritative_python_entry`、`authoritative_rest_entry`（其中 `population_kinetics` 甚至写了两个路由 `"/api/scene-lab/virtual/synthesize (and /api/m2/simulator/*)"` ）、`operations` 元组与 `compat_adapters`；
  - `backend/workbench_operations.py::WORKBENCH_OPERATIONS` 另行登记 9 个 `WorkbenchOperation`，仅映射 `task_id`、`command`、`rest_path`、`operator`；
  - `backend/workbench_cli.py::CLI_COMMANDS` 再手工写第三份映射表，将 9 个命令分别绑定到 `partial(_service_command, ...)` 和不同请求 Schema；
  - `scripts/check_architecture_compliance.py::REQUIRED_BINDINGS` 又硬编码第四份 9 项字典。
- **影响**：新增或修改一个科研任务需要同步修改 4 处定义，且 `AUTHORITATIVE_TASK_ENTRIES` 未绑定 `request_schema`、`response_schema`、`capability_requirements`、`persistence_policy` 和 `validation_tests`。
- **处置**：在 `V09.1-C` 建立单一权威 `ScientificTaskDefinition` 与可执行 `ScientificTaskRegistry`，REST 路由、CLI 命令和架构守卫全部从同一注册表生成/核对。

### DUP-09：双轴参数扫描双驱动

- **现状**：
  - `backend/virtual_sweep.py::WorkbenchSweepRequest` 仅接受 `SWEEP_AXIS_BY_MODEL` 中的 4 个预设（ `ar_i`, `ar_i_ar_ii`, `n2_sps`, `n2_triplet` ），且在第 59 行显式拒绝 `self.physics.scientific_spec is not None`！
  - `scripts/virtual_sweep_reference.py` 独立实现 M2 稳态与瞬态双轴扫描，且直接 `from backend.m2_simulator import ...`、`from backend.transient_molecular_workbench import ...`（把批处理脚本耦合到历史 Backend 服务）。
- **处置**：将 M2 稳态与瞬态源谱工厂下沉至 `src/arspectwin/simulate/` 统一分派器，升级 `WorkbenchSweepRequest` 直接基于 `ScientificModelSpec` 与可扩展扫描轴，让 REST、CLI 和批处理参考脚本共用同一扫描用例（同时通过独立等价测试核对参考数据集哈希不变）。

### DUP-10：七套相互独立的运行产物存储与归档契约

- **实测存储分布**：
  1. `runs/virtual_lab/<run_id>/`（ `backend/virtual_lab_runs.py`，schema `virtual-lab/1`，含 `request.json`, `output/{result.json,manifest.json,receipt.json,transient-spectra.npz}`，支持冷重放）
  2. `runs/virtual_sweeps/<run_id>/`（ `backend/virtual_sweep.py`，`manifest.json` + `dataset.npz`，支持冷重放）
  3. `runs/diagnostics/<run_id>/`（ `backend/diagnostics_engine.py`，`result.json` + `manifest.json` + `receipt.json`，不支持重放）
  4. `runs/broadband-ar-i/<run_id>/`（ `backend/broadband_ar_i.py`，`broadband-ar-i.manifest.json` + `.npz` + `.csv`）
  5. `runs/scene-lab/<run_id>/`（ `backend/scene_lab.py`，旧 V0.5-B 格式）
  6. `runs/m1-sim/<run_id>/`（ `backend/m1_simulator.py`，`spectrum-preview.manifest.json` + `.npz` + `.png`）
  7. `runs/m2-sim/<run_id>/`（ `backend/m2_simulator.py`，`m2-cr-simulation.manifest.json` + `.npz`）
  8. `runs/<run_id>/`（ `backend/runs.py`，D6 `config.json` + `run.json` + `output/result.npz` ）
- **问题**：每个模块重复实现 `RUN_ID_PATTERN`、符号链接检查、原子写入、`receipt.json` 摘要校验；`backend/workbench_run_index.py` 只能靠硬编码 4 个分支拼装索引，且缺乏统一的 `RunManifest`、`parent_source_run_id`（源谱↔观测↔诊断关联）与版本化历史读取器。
- **处置**：在 `V09.1-G` 建立统一 `ArtifactStore` + `RunManifest`（含 `run_id`, `task_id`, `request`, `result`, `five_part_identity`, `parent_run_id`, `execution_status`, `error_info` ）及版本化旧格式只读适配器（支持原样读取既有历史 `runs/` 归档，绝不伪造缺失字段）。

### DUP-11：前端状态分裂、旧请求耦合与历史页面滞留

- **实测源码问题**：
  1. `frontend/src/workspaces/virtual/useVirtualLab.ts` 用 30+ 个零散 `useState` 组装旧平铺 `VirtualPhysicsRequest`，并硬编码了瞬态驱动初始物理波形 `syntheticDrive`（第 32–38 行，违背 §3.3 科学参数默认值归后端）；
  2. `frontend/src/components/BroadbandArISimulator.tsx`（1232 行）作为独立巨型组件通过 `App.tsx:88` 的 `broadband` 布尔开关外挂在“科学模拟”中，自己维护一套等离子体参数、仪器表单和 `/api/broadband/ar-i/*` 请求，且其结果无法传入“虚拟实验”工作区；
  3. `frontend/src/workspaces/molecular/useMolecularWorkbench.ts` 在正式工作区“光谱分析 → 分子带反演”中直接调用旧 `/api/workbench-v07/{status,n2-sps,ar-n2-mixed,transient-hipims}`，且硬编码默认物理初值（ `mixTrot=650`, `pulseWidthUs=20`, `peakTe=3.8` 等）；
  4. `frontend/src/legacy/ResearchArchive.tsx` 用下拉菜单隐藏挂载了 18 个历史组件（30 个历史 TS/TSX 文件，全部仍使用原生 `fetch()` 与 `types/legacy/*.ts` ），仅是把旧系统藏在子标签里，并未退役；
  5. `frontend/package.json` 没有任何测试框架与测试脚本（无前端行为测试）。
- **处置**：在 `V09.1-E` / `F` 彻底重构前端目录与 5 层共享状态，直接提交 `ScientificModelSpec`，将宽波段物理选项并入统一科学模拟表单，将 N₂ 反演迁至 `/api/diagnostics/*`，**真正删除 30 个历史前端文件与无效类型**，并建立 Vitest + Testing Library 行为测试。

### DUP-12：19 组 AST 相同函数体候选逐组审计

通过 `scripts.audit_v09_inventory` 在 `b2ea473` 复测确认共 19 组（V0.9 已消除原有的第 1 组 Maxwellian 基态速率重复，由 20 组降至 19 组）：

| 组号 | 位置 | 是否科学计算重复 | 判定与处置建议 |
|---:|---|---|---|
| 01, 03 | `datasets/m1_{analysis,recovery}_browser.py::_send`、`infer/m1_observation_workbench.py::_send`、`simulate/m1_workbench.py::_send` | 否（标准库 HTTP JSON 响应写出辅助） | 属历史 M1 门户 HTTP 样板；保留以防破坏历史绑定或待确认统一抽取至 `platform` 公共助手 |
| 02 | `identifiability/m1_width_profile_run.py`、`infer/m1_width_law_recovery_run.py`、`simulate/m1_velocity_width_comparison.py` 的 `checkpoint` | 否（运行检查点 JSON 写入壳） | 属历史 M1 批处理脚本，引用各自状态结构；不与主线科学计算冲突，按产物绑定保持只读冻结 |
| 04 | `infer/m1_response_{center,precision}_report.py::inspect_report` | 否（历史报告读取壳） | 读取不同报告对象；保留历史只读可复现性 |
| 05–08, 19 | `simulate/m1_velocity_instrument_scan{,_v2}.py`（4 个函数）与 `workflows/run_velocity_instrument_scan{,_v2}.py::main` | 否（v1/v2 分版本历史科研实验脚本） | 绑定历史 M1 扫描报告身份，禁止合并覆盖版本差异 |
| 09–18 | `workflows/build_m2_*`、`workflows/compare_m2_edge_boundary{,_v2,_v3,_v4}.py`、`workflows/check_*_delivery.py`、`workflows/render_*.py` | 否（历史 M2 论文/阶段报告 CLI 包装壳） | 属历史科研复现工作流，不进入当前 Web/API/权威任务主路径；保持隔离登记，避免误删历史证据复现能力 |

---

## 3. 严禁强行合并的独立物理模型边界

为确保 V0.9.1 架构统一绝不损害科学正确性，明确冻结以下 7 组物理算子边界（统一契约与注册分派，保留独立数学求解器）：

1. **N₂ Hund case (b) vs 精确 $3\times 3$ $^3\Pi$ 三重态参考谱**：不同哈密顿量与线强公式，且用于跨模型失配量化。
2. **Maxwellian 稳态 CR vs 非 Maxwellian 外部 EEDF CR**：详细平衡 vs Klein–Rosseland 逆向积分 + 双能隙 `unreviewed` 隔离。
3. **稳态线性齐次 CR vs HiPIMS 刚性瞬态 ODE CR**：稳态代数约束求解 vs 分段 `Radau`/`BDF` 积分。
4. **Ar I/II 独立玻尔兹曼 vs Ar I 15 态 CR**：经验温度参数化与态分辨动力学不可互代。
5. **Ar/N₂ 独立布居光学薄叠加 vs 耦合碰撞动力学**：前者仅作线性叠加与混线审计，后者目前为明确登记的 `UNIMPLEMENTED_CAPABILITIES`。
6. **物理源谱（L1–L3）vs 仪器观测（L4）**：源谱缓存身份必须与仪器参数彻底解耦；仪器改动不得重算源谱，仪器算子不得反改源谱。
7. **阵列像素观测 vs SR430 扫描时间箱 vs 门控 ICCD vs 瞬态 PMT+MCS**：各自保持原生采样坐标、门控积分与噪声方差公式。
