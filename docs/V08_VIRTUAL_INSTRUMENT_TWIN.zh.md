# ArSpecTwin V0.8：参数化虚拟仪器孪生交付报告

本报告记录 **ArSpecTwin V0.8（参数化虚拟仪器孪生，V08-A 至 V08-G）** 的架构解耦审计、核心模块交付、数值与安全验证结果及独立只读复审闭环。

- **开发基线**：`origin/main` `cdb579e`（PR #22 已合入，合并后主线 [CI #49230710760 通过](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49230710760)）
- **任务分支**：`arspectwin_v08_virtual_instrument_twin`
- **战略定位与实验边界**：确立「理论与实验分离、实验参数作为可选项」的平台定位；保留 V07-A Stage 0 离线实采适配器、硬件档案与科学审批门禁，将 V07-A Stage 1–3 明确标记为负责人暂缓（`PAUSED / BLOCKED`），真实标定缺失不阻塞任何理论模拟、参数化虚拟观测、敏感性分析或机器学习基准研究。
- **版本与证据声明**：软件包正式版本维持 `0.2.0`；冻结契约 `src/arspectwin/spectra/contract_v2.py` 未改动；全部合成与参数化虚拟观测显式标为 `simulation_assumption_only = True`、`calibrated_absolute_counts = False`、`experimental_validation = False`（证据等级 `E2` / `E3`）。

---

## 1. V08-A：物理层与仪器层解耦审计矩阵

| 模型 / 入口 | 物理源谱是否独立于仪器 | 复用的统一契约 | 说明与边界 |
|---|---|---|---|
| `simulate/broadband_forward.py::calculate_vacuum_plasma_source` | 是 | `BroadbandSourceResult` / `SpectrumV2` | 仅取 `source_sampling_fwhm_nm` 作为源谱数值网格分辨率，不含仪器算子 |
| `simulate/m2_forward.py::calculate_m2_source` & `calculate_m2_eedf_source` | 是 | `SceneSpectrum` / `PopulationState` | 15 态 Maxwellian M2 与 EEDF 源谱与阵列/SR430 完全解耦 |
| `spectra/molecular_n2_sps.py` & `molecular_n2_reference.py` | 是 | `SpectrumV2` | N₂ SPS（Hund (b) 与精确 3×3 三重态参考）原生输出仪器无关 `SpectrumV2` |
| `simulate/multispecies_scene.py::synthesize_ar_n2_mixed_scene` | 是 | `SpectrumV2` | 受控光学薄 Ar I + N₂ SPS 给定布居叠加，仪器无关 |
| `kinetics/transient_cr.py::solve_transient_cr` | 是 | `TransientCRSolution` | 刚性瞬态 CR 动力学求解完全独立于门控观测器 |
| `simulate/scene.py::synthesize_scene` + `observe_scene` | 是 | `SceneSpectrum` / `SceneAcquisition` | 同一 `SceneSpectrum` 可复用于阵列像素与 SR430 扫描 |
| `simulate/m2_forward.py::calculate_m2_forward` / `broadband_forward.py::calculate_native_vacuum_broadband_forward` | 历史兼容耦合路径 | `M2ForwardResult` / `BroadbandForwardResult` | 仅保留以兼容五组历史正演与旧报告重放，不作为 V0.8 新路径 |
| `backend/scene_lab.py`（V0.5）→ `backend/virtual_lab.py`（V0.8） | **本轮解耦升级** | `VirtualInstrumentConfig` / `SpectrumV2` | V0.5 强制携带仪器；V0.8 新增无仪器源谱合成 `/synthesize` 与缓存复用观测 `/observe`（`kinetics_recomputed = False`） |

---

## 2. V08-B & V08-C：参数化虚拟仪器契约、路径 B 物理推导与统一观测器

1. **统一参数化虚拟仪器契约**（[virtual_twin.py](../src/arspectwin/instrument/virtual_twin.py)）：
   - 支持三种运行模式（`ideal` / `parametric` / `calibrated`）与五类仪器（`ideal_spectrum`、`array_spectrometer`、`scanning_monochromator`、`pmt_mcs_time_resolved`、`gated_intensified_array`）。
   - 每个参数封装为 `TrackedParameter`（记录数值、单位、8 类来源 `ideal | preset | user_defined | manufacturer_spec | physics_estimated | measured | calibrated | unknown`、不确定度、有效波段/时间域、`is_assumption` 与 `reviewed`），并严拒 Python `bool` 隐式强转为数值。
   - **能力分级与降级门禁**（`assess_instrument_capabilities`）：覆盖全部 19 项追踪参数与曲线，按实有参数精确归类为 `ideal_physical_only`、`broadened_shape_only`、`relative_spectral_shape`、`synthetic_absolute_counts` 或 `calibrated_absolute_counts`；缺失绝对光通量/狭缝时自动降级，严禁编造绝对计数或未标定出射狭缝微米值。
   - **非法组件组合拦截**：拒绝单通道 PMT+MCS 携带 CCD 电子学（`read_noise` / `full_well` / `adc_bits`）、拒绝稳态阵列携带 ICCD 门宽/增益、拒绝将稳态源误用于 `pmt_mcs_time_resolved` 或 `gated_intensified_array`、拒绝在 `mode="calibrated"` 中混入任何未审假设参数。
   - **路径 B 光栅物理参数推导**（`derive_grating_spectrometer_parameters`）：求解光栅方程 $m \lambda = d (\sin\alpha + \sin\beta)$ 、倒线色散 $\mathrm{d}\lambda / \mathrm{d}x = d \cos\beta / (m f)$ 、狭缝通带、近轴衍射极限 $\lambda / (m N _ {\mathrm{eff}})$ 、像元色散与可选几何光通量（单色仪缺出射狭缝或狭缝高度时保持 `unknown`），所有推导值统一标为 `source = "physics_estimated"`、`is_assumption = True`。
   - **可选实机档案适配**（`load_virtual_instrument_from_hardware_profile`）：可将只读站点档案 [sr500i_sr430_r928_profile_v0.1.0.yaml](../configs/experiments/sr500i_sr430_r928_profile_v0.1.0.yaml) 加载为可选预设，保留 `exit_slit_um = unknown` 与 R928 `[185, 900] nm` 硬截止，不将真实硬件作为运行依赖。
2. **统一虚拟观测执行器**（[virtual_observation.py](../src/arspectwin/simulate/virtual_observation.py)）：
   - `observe_steady_spectrum_with_virtual_instrument` 复用冻结 `SpectrumV2`、`variable_pseudo_voigt_ilsf` 与既有 `observe_exit_spectrum`；在降级 `relative_spectral_shape` 模式下对 PMT 量子效率显式先执行光子辐亮度转换（ $\lambda / (h c)$ ）；严禁合成算子执行 `mode="calibrated"`，结果恒锁 `calibrated_absolute_counts = False` 与 `simulation_assumption_only = True`。
   - `observe_transient_solution_with_virtual_instrument` 分别支持 `pmt_mcs_time_resolved`（委托 `observe_transient_sr430`）与 `gated_intensified_array`（在 `[gate_delay_s, gate_delay_s + gate_width_s]` 上做 7 阶 Gauss–Legendre 布居积分，经 `_build_m2_adaptive_source_grid` 自适应解析本征线宽与 ILSF 避免欠采样通量误差，并在乘以增强增益 $G$ 前进行光电子级 Poisson 抽样以保证方差按 $G^2 N _ {\mathrm{pe}} + \sigma _ {\mathrm{read}}^2$ 物理缩放）。

---

## 3. V08-D：统一虚拟光谱实验室（后端与前端实测）

- **薄伴随服务**（[virtual_lab.py](../backend/virtual_lab.py) 与 [scene_lab.py 路由](../backend/routers/scene_lab.py)）：在不继续堆砌 `backend/scene_lab.py`、完整保留 V0.5 归档接口的前提下，新增 `/api/scene-lab/virtual/{presets,synthesize,observe,derive-optics,configs,configs/{config_id}}` 端点；LRU 缓存已求物理源谱支持切换仪器零动力学重算（`kinetics_recomputed = False`）；用户配置保存执行严格 ID 正则、符号链接拦截、加锁唯一临时文件原子写入与主机路径脱敏。
- **前端统一工作流**（[VirtualInstrumentLab.tsx](../frontend/src/components/VirtualInstrumentLab.tsx) 集成于 [SceneLab.tsx](../frontend/src/components/SceneLab.tsx)）：支持关闭仪器直出物理谱、快速参数、高级光栅推导（路径 B 后端调用，前端零物理公式）及 JSON 配置导入保存，分层绘制本征谱/出射谱/仪器卷积谱、期望观测/随机采样及 19 项参数来源表。
- **本地回环浏览器实跑验收**（`http://127.0.0.1:8018`，宿主机事实核验）：完成 N₂ SPS 无仪器源谱合成（10201 点）、参数化阵列观测、路径 B 光栅推导（`1.639 nm/mm`、`FWHM = 0.0821 nm`、`physics_estimated`）、关闭仪器降级 `ideal_physical_only` 并复用缓存源谱（`kinetics_recomputed = false`、同一 `spectrum_sha256`）及 JSON 配置保存全链路，零未捕获控制台/JS/HTTP 错误。

---

## 4. V08-E、V08-F 与 V08-G：批量虚拟实验、敏感性分析与机器学习基准

1. **V08-E 双轴批量虚拟实验**（[virtual_experiment_sweep.py](../src/arspectwin/datasets/virtual_experiment_sweep.py)）：独立扫描「物理状态 × 虚拟仪器配置」，每组物理状态严格仅合成一次并复用于全部仪器，按 `physical_group_id` 切分开发/验证/盲测集，经 `audit_virtual_sweep_leakage` 拦截任何跨切分的组 ID 或出射谱哈希泄漏。
2. **V08-F 六类虚拟仪器敏感性分析**（[virtual_instrument_sensitivity.py](../src/arspectwin/identifiability/virtual_instrument_sensitivity.py)）：可执行覆盖 (1) 分辨率 FWHM 对混线谷峰比与 Fisher 条件数影响；(2) 未标定响应倾斜对激发温度 $T _ {\mathrm{exc}}$ 的系统偏差；(3) 时间门宽对瞬态峰值衰减与余辉对比度损失；(4) 曝光/读出噪声对 CRLB 精度影响；(5) 仪器参数不确定度与等离子体参数耦合的方差膨胀因子（满足 Schur 补不等式 $> 1$ ）；(6) 单线/双线/三线波段有效秩与 Fisher 对数行列式对比。全部结果显式标注 `synthetic_experiment_design_only = True`、`real_instrument_operating_recommendation = False`。
3. **V08-G 仪器条件化机器学习基准**（[v08_ml_benchmark.py](../src/arspectwin/datasets/v08_ml_benchmark.py)）：新增 `run_v08_instrument_conditioned_benchmark`（真实确定性规格哈希 + 独立校准集），定量对照传统物理反演、仪器盲 Ridge 代理模型与仪器条件化 Ridge + 物理流形残差主动拒诊；在未见响应倾斜与展宽的 `instrument_shift` 切片上，仪器条件化 RMSE 显著低于仪器盲模型（ $< 0.35\times$ ），`model_mismatch` 主动拒诊率 $\ge 85\%$ 。

---

## 5. 综合验证与独立复审记录

- **冻结契约与历史正演**：`src/arspectwin/spectra/contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`；`scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json` 返回 `5 cases matched exactly.`。
- **架构依赖守卫**：`scripts/audit_package_imports.py --check` 返回 `modules=495 package_edges=125`、`V0.3 dependency boundaries passed.`（0 禁止边、0 新增包环）。
- **测试与全栈验证**：V0.8 核心/后端/兼容套件 `17 passed`；`python -m arspectwin.verify` 全绿（`ruff` 0 错、`mypy src backend` 495 文件 0 问题、22 份后端测试 `107 passed`、前端 `oxlint` 34 文件 0 告警/0 错、`tsc -b && vite build` 46 模块通过）。
- **独立只读代码审查**：首轮检出 3 Critical（ICCD 源谱欠采样通量误差、`mode="calibrated"` 参数遗漏、合成算子误报标定态）与 8 Required（ICCD 电子学与光电子级噪声放大、SR430 狭缝静默编造、路径 B 单色仪光通量、物理符号与跨类互斥、`bool`/`NaN` 强转、配置接口路径脱敏/符号链接/原子临时文件、降级模式光子换算与变量 FWHM 对齐、补全回归测试），全部整改并补写回归后复审收敛至 **0 Critical、0 Required（Approved）**。
