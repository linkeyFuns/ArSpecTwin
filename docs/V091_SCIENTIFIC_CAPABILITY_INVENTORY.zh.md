# ArSpecTwin V0.9.1 全仓科研能力总清单（V09.1-A）

审计日期：2026-12-16 · 审计基线：`main @ b2ea473` · 工作分支：`refactor/v091-architecture-consolidation` · 运行环境：Windows / Python 3.13.17 / Node 26.13.0

本清单严格依据**源码调用链、物理公式实现、输入/输出契约与验证测试证据**分类，而非按目录或文件名归类。历史科研能力与历史软件实现严格分离；所有模拟能力均保持 `simulation_assumption_only = True`、`experimental_validation = False`，真实实验标定与实测接口（ `EXP-AR-v1.0.0` ）继续隔离。

---

## 1. 基线定量快照

以下指标全部为本轮在 `b2ea473` 上通过 AST 静态扫描、FastAPI OpenAPI 反射、Typer/argparse 命令树检查与依赖守卫实测获得：

| 维度 | 实测基线（ `main @ b2ea473` ） | 关键观察 |
|---|---:|---|
| Python 核心与后端模块 | `508` 模块（ `src/arspectwin` 454 + `backend` 54） | 包级依赖 `130` 条边；L0–L4 零逆向依赖；仍留存 1 个 6 包历史 SCC 与 6 个模块级 SCC |
| REST API | `103` 个 HTTP 操作 / `159` 个 OpenAPI Schema | 其中仅 `29` 个操作被当前五大工作区直接调用，其余 `74` 个为历史归档或兼容入口（含 `/api/workbench-v07/*` 被正式工作区误依赖） |
| CLI 命令 | `197` 条 `arspec` 叶子命令 + `9` 条 `workbench_cli` 命令 | `arspec` 中含 `m1` 的命令 142 条、含 `m2` 的 8 条、其余 47 条；两套 CLI 尚未统一 |
| Frontend 源码 | `68` 个 TS/TSX 文件（活跃 38 + 历史 30） | 18 个历史 M1/M2/D6 页面以 lazy import 挂载于 `legacy/ResearchArchive.tsx`；`BroadbandArISimulator.tsx`（1232 行）外挂于科学模拟工作区；零前端行为测试 |
| 自动化测试 | `435` 个 `tests/test_*.py` 文件 | 后端 `22` 个专项文件；定向 V0.8-R/V0.9/虚拟实验室 `74 passed`；五组冻结历史正演 `5 cases matched exactly.` |
| 运行存储与归档 | `7` 个独立 `runs/` 子根目录 + D6 根目录 | `virtual_lab`、`virtual_sweeps`、`diagnostics`、`broadband-ar-i`、`scene-lab`、`m1-sim`、`m2-sim` 各自维护清单与下载路由 |
| 冻结光谱契约 | `src/arspectwin/spectra/contract_v2.py` | Git blob SHA-1：`7a450905fba892d1a7f920458a69256384c46160`（未改动） |

---

## 2. 科研能力总清单（19 项独立科学能力）

全仓经调用链逐项核实，实际存在 **19 项独立科研计算/诊断/门禁能力**，横跨 7 大科学领域（粒子布居与动力学、本征辐射与传输、光谱坐标契约、虚拟仪器观测、光谱分析与反演、批量实验与学习基准、真实实验门禁）。

### 2.1 总览表

| `capability_id` | `scientific_domain` | `physical_model` | `authoritative_implementation` | `historical_implementations` | `migration_status` |
|---|---|---|---|---|---|
| `CAP-01` | 稳态原子发射与传输 | Ar I 宽波段玻尔兹曼（上态柱密度/截断中性气体）+ A1 物理展宽（Doppler/自然/vdW/半经验斯塔克）+ A2 均匀平板自吸收（含 4s 亚稳态覆盖） | `spectra/atomic.py::atomic_m1_spectrum`、`spectra/broadening.py::compute_physical_broadening`、`spectra/self_absorption.py::compute_uniform_slab_self_absorption`、`spectra/transfer.py::propagate_uniform_slab_on_grid`、`simulate/broadband_forward.py::calculate_vacuum_plasma_source`、`simulate/scene.py::synthesize_vacuum_plasma_spectra` | `simulate/preview.py::build_m1_simulation_preview`（M1 12 线）、`backend/broadband_ar_i.py`（空气介质+仪器耦合）、`backend/scene_lab.py`（V0.5-B）、`backend/m1_simulator.py` | `PARTIAL_SPLIT`（A1 物理展宽、A2 自吸收在 `virtual_lab.py` 被阻断，仅存在于 `broadband_ar_i.py`） |
| `CAP-02` | 稳态离子发射 | Ar II 独立玻尔兹曼（基态双重态截断配分函数， $r$ / $x$ / 上态柱密度比）及外部给定布居发射 | `simulate/broadband_forward.py::calculate_vacuum_plasma_source`、`simulate/ar_ii_population.py::predict_ar_ii_emission`、`simulate/scientific_spec.py::ion_density_ratio_from_ionization_fraction` | `backend/broadband_ar_i.py`、`backend/scene_lab.py`、`scripts/run_ar_ii_*.py` | `PARTIAL_SPLIT`（独立玻尔兹曼已入 `ScientificModelSpec`，外部给定布居仅 CLI/脚本可用；Ar II CR 为 `BLOCKED`） |
| `CAP-03` | 连续谱辐射 | 电子–离子自由–自由轫致辐射与 Biberman 自由–束缚复合连续谱（SI 公式 + 空气/真空色散 Jacobian） | `spectra/continuum.py::electron_ion_continuum_spectrum`、`simulate/broadband_forward.py::calculate_broadband_source` | `backend/broadband_ar_i.py` | `NOT_IN_UNIFIED_SPEC`（ `virtual_lab.py` 硬编码禁止 `include_continuum=True` ） |
| `CAP-04` | 稳态碰撞辐射动力学 | Ar I 15 态 139 过程 Maxwellian 稳态 CR 与 29 线光学薄源谱（ `clipped_table` / `zero_onset` ） | `kinetics/temperature_rate_bundle.py::average_maxwellian_ground_rates`、`kinetics/temperature_node.py::assemble_temperature_node`、`kinetics/system.py::solve_population`、`spectra/cr.py::atomic_cr_spectrum`、`simulate/m2_forward.py::calculate_m2_source`、`simulate/scene.py::synthesize_scene` | `kinetics/reduced.py::simulate_reduced_cr`（ $E/N$ 查表版，物理输入不同，属独立参考）、`simulate/m2_forward.py::calculate_m2_forward`、`backend/m2_simulator.py::run` | `PARTIAL_MIGRATED`（ `virtual_lab.py` 依赖 `M2SimulatorService._load_public_inputs()` 与平铺 `VirtualPhysicsRequest.maxwellian` ） |
| `CAP-05` | 非平衡电子动力学 | Ar I 15 态非 Maxwellian 外部 EEDF 稳态 CR + Klein–Rosseland 逆向速率（ `atomic_gap` / `nominal_threshold` ， `unreviewed` ） | `kinetics/eedf_reverse.py::reverse_rate_from_eedf`、`kinetics/eedf_network.py::solve_tabulated_eedf_cr`、`simulate/m2_forward.py::calculate_m2_eedf_source`、`simulate/scene.py::synthesize_scene` | `backend/m2_eedf_rates.py::diagnose_forward_rates`、`backend/m2_eedf_rates.py::solve_eedf_cr_channels`、`backend/m2_simulator.py::simulate_eedf_spectrum` | `PARTIAL_MIGRATED`（ `ScientificModelSpec` 缺少外部 EEDF 分布载荷；单向前向速率诊断仍仅在 `/api/m2/simulator/eedf-rates` ） |
| `CAP-06` | 瞬态碰撞辐射动力学 | Ar I 15 态 HiPIMS 刚性瞬态 CR（ $\mathbf{M} _ {\mathrm{rad}} + n _ {\mathrm{e}}(t)\mathbf{K}(T _ {\mathrm{e}}(t))$ ，Arrhenius–Metzler 插值，`Radau`/`BDF` + 解析 Jacobian）+ 弛豫时间尺度 / QSS 滞后 | `kinetics/transient_cr.py::build_maxwellian_transient_provider`、`kinetics/transient_cr.py::solve_transient_cr`、`kinetics/transient_cr.py::compare_transient_against_qss`、`kinetics/relaxation_timescales.py` | `backend/transient_molecular_workbench.py::solve_transient_source` / `run_transient_hipims` | `INVERTED_DEP`（ `virtual_lab.py` 反向实例化旧 `TransientMolecularWorkbenchService`；QSS 对比仅在 `/api/workbench-v07/transient-hipims` 暴露） |
| `CAP-07` | 分子带光谱（近似） | N₂ 第二正系（ $C^3\Pi_u \to B^3\Pi_g, v'=0$ ）Hund case (b) 自旋求和 Hönl–London 谱带（核验域固定 Gaussian FWHM $\ge 0.25\,\mathrm{nm}$ ） | `spectra/molecular_n2_sps.py::load_n2_sps_catalog`、`spectra/molecular_n2_sps.py::synthesize_n2_sps_spectrum` | `backend/transient_molecular_workbench.py::run_n2_sps` | `PARTIAL_MIGRATED`（源谱已入 `virtual_lab.py`，但 `n2-sps` 谱带子集选择与双模型残差对比仍滞留 `/api/workbench-v07/n2-sps` ） |
| `CAP-08` | 分子带光谱（精细结构参考） | N₂ 第二正系（ $v'=0$ ）精确 $3\times 3$ $^3\Pi$ 中间耦合哈密顿量对角化 + Wigner 3-j 线强参考谱 | `spectra/molecular_n2_reference.py::synthesize_n2_sps_triplet_reference` | `backend/transient_molecular_workbench.py::run_n2_sps` | `PARTIAL_MIGRATED`（同上，与 `CAP-07` 物理模型不同，严禁合并求解算法） |
| `CAP-09` | 多物种受控叠加 | Ar I（2 条合成紫外线 357.66 / 360.65 nm）+ N₂ SPS 独立给定布居光学薄线性叠加与混线审计 | `simulate/multispecies_scene.py::synthesize_ar_n2_mixed_scene` | `backend/transient_molecular_workbench.py::synthesize_ar_n2_source` / `run_ar_n2_mixed` | `INVERTED_DEP`（ `virtual_lab.py` 反向依赖 `TransientMolecularWorkbenchService` 构造 2 线夹具与调用叠加） |
| `CAP-10` | 基础光谱坐标与守恒契约 | 真空 $\lambda / \nu / \omega / \tilde{\sigma}$ 谱密度 Jacobian 变换、Peck–Reeder（185–1700 nm）空气/真空色散、能量↔光子辐亮度换算与不可变 `SpectrumV2` | `spectra/contract_v2.py`（冻结）、`spectra/coordinates.py`、`spectra/photon_energy.py`、`spectra/lines.py::line_centers_for_medium` | 无重复实现（ `spectra/forward.py` 仅为延迟兼容导出 `arspectwin.forward` ） | `AUTHORITATIVE`（保持冻结契约不变） |
| `CAP-11` | 虚拟仪器稳态观测 | 无仪器理想谱、参数化通用阵列（变宽伪 Voigt ILSF、响应、噪声/满阱/ADC）、参数化扫描单色仪（矩形通带 SR430）及路径 B 光栅物理推导 | `instrument/virtual_twin.py`、`simulate/virtual_observation.py::observe_steady_spectrum_with_virtual_instrument`、`instrument/general.py::simulate_general_spectrometer`、`instrument/sr430.py`、`simulate/scene_observation.py::observe_exit_spectrum` | `backend/scene_lab.py`（ `LabArray`/`LabScan` ）、`backend/m1_simulator.py::build_instrument_config`、`backend/broadband_ar_i.py`、`backend/m2_simulator.py`、`forward.py::forward_spectrum`（D6） | `PARTIAL_MIGRATED`（主路径已统一至 `VirtualInstrumentConfig`，但宽波段/M1/M2/SceneLab 旧工作台仍各自使用 `GeneralSpectrometerConfig` 覆盖） |
| `CAP-12` | 虚拟仪器瞬态门控观测 | 门控 ICCD（自适应时间积分 + 光电子级散粒噪声放大）与有限门控瞬态 PMT+MCS/SR430（拐点细分、连续峰值线性上限、Gauss–Hermite 抖动全协方差） | `simulate/virtual_observation.py::observe_transient_solution_with_virtual_instrument`、`simulate/transient_sr430.py::observe_transient_sr430` / `integrate_transient_gate` | `backend/transient_molecular_workbench.py::run_transient_hipims`（硬编码 5 线 SR430 热图） | `PARTIAL_MIGRATED`（已接入 `virtual_lab.py`，但抖动额外方差二维热图与 QSS 滞后视图尚未迁入五大工作区） |
| `CAP-13` | 谱线识别与混叠诊断 | 3319 源行 / 735 可计算跃迁全真空 NIST 目录峰检、跨介质/Observed–Ritz 匹配、缺 $A$ 候选与分辨率混叠判定 | `infer/line_identification.py::identify_spectral_peaks` / `detect_spectral_peaks` / `catalog_entries_from_nist_coverage` | 无重复算法（ `backend/diagnostics_engine.py::identify_lines` 为薄适配） | `AUTHORITATIVE`（需与统一 `ScientificTaskDefinition` 绑定） |
| `CAP-14` | 参数反演与拟合 | 统一有界优化（WLS / MAP / 多初值 / 原始计数 Poisson MLE）：真空 Ar I 合成反演、M2 CR 合成反演、N₂ $T_{\mathrm{rot}}$ 跨模型反演、单线高斯有界拟合 | `infer/unified_problem.py::solve_inference_problem`、`infer/scene_recovery.py::run_synthetic_recovery_closed_loop`、`infer/bounded_fit.py::fit_bounded_wls`、`simulate/synthetic_line_fit.py::fit_synthetic_line` | `backend/transient_molecular_workbench.py::run_n2_sps`（内联 N₂ $T_{\mathrm{rot}}$ 编排）、`backend/m1_recovery_sim.py`（M1 12 线计数反演）、`backend/m2_retrieval.py`（M2 历史检索作业）、`infer/m1_joint_response_background.py`（6 参数联合反演） | `FRAGMENTED`（N₂ $T_{\mathrm{rot}}$ 反演编排滞留于 `/api/workbench-v07/n2-sps`；单线拟合与诊断研究仍为独立扁平请求） |
| `CAP-15` | 可辨识性、不确定度与拒诊 | 边界安全局部 Fisher/SVD 秩与弱方向、六类可分离不确定度账本（GLS + Monte Carlo 核对）、八轴模型失配拒诊判定器 | `identifiability/local.py::fisher_diagnostics`、`identifiability/scene_identifiability.py::analyze_local_identifiability`、`infer/uncertainty.py::build_uncertainty_budget`、`infer/mismatch_diagnostics.py` | `backend/m1_recovery_sim.py`（旧 3 参 Fisher 视图） | `PARTIAL_MIGRATED`（Fisher/不确定度已入诊断工作台；`mismatch_diagnostics` 尚无统一前端/API 暴露） |
| `CAP-16` | 虚拟实验设计与敏感性分析 | 同一物理状态下多仪器/波段/分辨率/饱和/混线 Fisher D-最优性对比，及六类虚拟仪器敏感性案例 | `identifiability/experiment_design.py::compare_virtual_experiment_designs`、`identifiability/virtual_instrument_sensitivity.py` | 无重复算法（ `backend/diagnostics_engine.py` 调用实验设计） | `PARTIAL_MIGRATED`（ `virtual_instrument_sensitivity` 六类案例尚缺统一任务与 UI 入口） |
| `CAP-17` | 批量虚拟实验与泄漏审计 | 双轴物理条件 × 虚拟仪器扫描（单组物理单次合成）、规范小端字节哈希数据集归档、 `physical_group_id` 分组留出与泄漏审计 | `datasets/virtual_experiment_sweep.py::run_two_axis_virtual_sweep`、`datasets/virtual_sweep_dataset.py`、`datasets/synthetic_sweep.py`、`datasets/leakage_audit.py` | `backend/virtual_sweep.py`（仅支持 4 预设且拒绝 `scientific_spec` ）、`scripts/virtual_sweep_reference.py`（直接引用 `backend.m2_simulator` 和 `backend.transient_molecular_workbench` ） | `PARTIAL_SPLIT`（稳态 Ar/N₂ 走 `virtual_sweep.py`，M2 稳态与瞬态扫描仅在 `scripts/virtual_sweep_reference.py` ） |
| `CAP-18` | 物理约束机器学习基准 | 八项科学准入评估器（传统反演 vs 仪器盲 Ridge vs 仪器条件化 Ridge + 物理流形残差拒诊），全部候选维持未准入 | `datasets/v08_ml_benchmark.py` | `learn/m1_ridge.py`、`learn/m1_frozen_predictor.py`、`datasets/m1_learning.py`（历史 M1 冻结学习旁路） | `PRESERVED_BENCHMARK`（非主工作台计算入口，保留作科研基准与历史冻结回放） |
| `CAP-19` | 真实实验接入与验证门禁 | `EXP-AR-v1.0.0` 六表 SI 契约只读核查、SR430 离线实采解析与站点档案、E4 标定与 E5/E6 实验人机分离验证门禁 | `experiment/intake.py::inspect_experiment_intake`、`experiment/sr430_adapter.py`、`infer/validation_gate.py`、`gates/m2_g2.py`、`review/` | 无重复实现（ `backend/experiment_interface.py` 为只读薄适配） | `AUTHORITATIVE_PAUSED`（真实设备与标定保持 `PAUSED / BLOCKED`，严格保留只读隔离） |

---

### 2.2 逐项能力契约、验证与消费方详表

| `capability_id` | `input_contract` | `output_contract` | `validation_tests` | `data_dependencies` | `frontend_consumers` | `api_consumers` | `cli_consumers` |
|---|---|---|---|---|---|---|---|
| `CAP-01` | `ScientificModelSpec`（仅光学薄 Doppler）、`BroadbandForwardParameters`、`VacuumPlasmaSourceInput` | `BroadbandSourceResult`、`SpectrumV2`、`VirtualSynthesizeResponse`、`BroadbandArIRunResponse` | `test_backend_broadband_ar_i.py`、`test_backend_virtual_lab.py`、`test_v08_r1_*.py`、`test_v08_r8_*.py`、`check_forward_replay` | `data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml`、`data/raw/nist_asd_ArI_*.txt`、`data/manifests/ar_i_4p4s_650_950_v0.1.0.yaml` | `VirtualInstrumentLab.tsx`、`SourceForm.tsx`、`BroadbandArISimulator.tsx`、历史 `M1Simulator.tsx` / `SceneLab.tsx` | `POST /api/scene-lab/virtual/synthesize`、`POST /api/broadband/ar-i/run`、旧 `POST /api/scene-lab/run` / `/api/m1/simulator/run` | `workbench synthesize`、`arspec simulate preview-m1`、`scripts/run_ar_discharge.py` |
| `CAP-02` | `BoltzmannNeutralGasPopulationSpec` / `BoltzmannUpperColumnPopulationSpec`（含 $r/x$ 互斥）、`BoundArIIExternalPopulation` | `BroadbandSourceResult`、`ArIIEmissionPrediction`、`SpectrumV2` | `test_ar_ii_reference_assays.py`、`test_v08_r1_*.py`、`test_v08_r8_*.py`、`test_backend_broadband_ar_i.py` | `data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml`、`data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml`、`data/raw/nist_asd_ArII_*.txt` | `SourceForm.tsx`、`BroadbandArISimulator.tsx` | `POST /api/scene-lab/virtual/synthesize`、`POST /api/scene-lab/virtual/convert-ar-ii-abundance`、`POST /api/broadband/ar-i/run` | `workbench synthesize`、`scripts/run_ar_ii_*.py` |
| `CAP-03` | `BroadbandForwardParameters`（ `include_continuum`, $n _ {\mathrm{e}}, T _ {\mathrm{e}}, \bar{g} _ {\mathrm{ff}}, \xi _ {\mathrm{fb}}$ ） | `ContinuumSpectrumResult`、`BroadbandSourceResult` | `test_backend_broadband_ar_i.py`、`test_v05_*.py`（连续谱与介质 Jacobian） | 物理常数（ `scipy.constants` ）+ `BroadbandForwardParameters` | 仅 `BroadbandArISimulator.tsx` | 仅 `POST /api/broadband/ar-i/run` | `scripts/run_ar_discharge.py` |
| `CAP-04` | `M2SourceInput`、`M2ForwardInput`、`M2MaxwellianSourceConditions`、`ReducedCRSteadyPopulationSpec` | `M2SourceResult`、`SceneSpectrum`、`M2SimulationRunResponse` | `test_atomic_cr_spectrum.py`、`test_kinetics.py`、`test_backend_m2_simulator.py`、`test_v09_authoritative_entries.py`、`check_forward_replay` | `reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml`、Puech/NGFSRDW v0.2.0 原始截面与清单 | `SourceForm.tsx`、历史 `M2Simulator.tsx` | `POST /api/scene-lab/virtual/synthesize`、旧 `POST /api/m2/simulator/run` | `workbench synthesize`、`arspec simulate preview-m2-forward`、`scripts/virtual_sweep_reference.py` |
| `CAP-05` | `M2EEDFSourceInput`、`M2EEDFCRRequest`、`M2EEDFRateRequest`、`EnergyProbabilityDensity` | `EEDFCRSolution`、`M2EEDFSourceResult`、`M2EEDFCRResponse`、`M2EEDFRateResponse` | `test_eedf_network.py`、`test_eedf_rate_bundle.py`、`test_eedf_reverse_rates.py`、`test_backend_m2_simulator.py`、`test_v09_authoritative_entries.py` | 同 `CAP-04` + 用户提交的外部 EEDF 分布 JSON | `SourceForm.tsx`、历史 `M2EedfRates.tsx` | `POST /api/scene-lab/virtual/synthesize`、`POST /api/m2/simulator/{eedf-cr,eedf-rates,eedf-spectrum}` | `workbench eedf-populations`、`workbench synthesize` |
| `CAP-06` | `TransientPlasmaDrive`、`ReducedCRTransientPopulationSpec`、`VirtualTransientConditions` | `TransientCRSolution`、`TransientQSSComparison`、`VirtualTransientSourcePreview` | `test_v06_transient_timescales.py`、`test_v07_transient_cr_and_sr430.py`、`test_v07d_transient_precision.py`、`test_v08_r8_scientific_boundaries.py` | 同 `CAP-04`（1–5 eV 查表 Maxwellian 速率） | `SourceForm.tsx`、历史 `TransientReference.tsx` | `POST /api/scene-lab/virtual/synthesize`、旧 `POST /api/workbench-v07/transient-hipims` | `workbench synthesize`、`scripts/virtual_sweep_reference.py` |
| `CAP-07` | `MolecularRotationalBoltzmannSpec`、`MolecularBandSystemCatalog`、`N2SPSRequest` | `MolecularBandSpectrum`（含 `SpectrumV2` ） | `test_v07_n2_sps_molecular_band.py`、`test_v07d_n2_validation.py`、`test_v07d_workbench_api.py` | `configs/models/n2_sps_v0_minimal_v0.1.0.yaml` | `SourceForm.tsx`、`NitrogenAnalysis.tsx` | `POST /api/scene-lab/virtual/synthesize`、旧 `POST /api/workbench-v07/n2-sps` | `workbench synthesize` |
| `CAP-08` | `MolecularRotationalBoltzmannSpec`（ `exact_3pi_triplet_reference` ）、`MolecularBandSystemCatalog` | `TripletReferenceSpectrum`（含 `SpectrumV2` ） | `test_v07d_n2_validation.py`、`test_v08_r8_scientific_boundaries.py` | `configs/models/n2_sps_v0_minimal_v0.1.0.yaml` + $^3\Pi$ 耦合常数 | `SourceForm.tsx`、`NitrogenAnalysis.tsx` | `POST /api/scene-lab/virtual/synthesize`、旧 `POST /api/workbench-v07/n2-sps` | `workbench synthesize` |
| `CAP-09` | `ArN2MixedSceneInput`、`PrescribedArN2SuperpositionSpec`、`ArN2SourceConditions` | `ArN2MixedSceneResult`（含 `SpeciesBlendFeature` ） | `test_v07d_multispecies_ar_n2.py`、`test_v07d_workbench_api.py`、`test_v08_r8_scientific_boundaries.py` | `configs/models/n2_sps_v0_minimal_v0.1.0.yaml` + 内置 2 线合成紫外 Ar 夹具 | `SourceForm.tsx`、历史 `MixedReference.tsx` | `POST /api/scene-lab/virtual/synthesize`、旧 `POST /api/workbench-v07/ar-n2-mixed` | `workbench synthesize` |
| `CAP-10` | `SpectralGridDeclaration`、`WavelengthMedium`、`PhotonEnergyConvention` | 不可变 `SpectrumV2`、转换后的波长/频域谱密度 | `test_spectral_coordinates.py`、`test_spectrum_v2*.py`、`test_v08_r3_layer_contracts.py` | 无外部数据依赖 | 间接（全工作区通过后端消费） | 全谱 API 共用 | `arspec data photon-energy-audit` |
| `CAP-11` | `VirtualInstrumentConfig`、`VirtualObserveRequest`、`GratingOpticsSpec` | `VirtualObservationResult`、`VirtualObserveResponse`、`DerivedGratingOptics` | `test_v08_virtual_instrument_twin.py`、`test_backend_virtual_lab.py`、`test_v08_r2_*.py`、`test_v08_r8_*.py`、`test_general_instrument.py` | 可选 `configs/experiments/sr500i_sr430_r928_profile_v0.1.0.yaml`、用户保存 `runs/virtual_instruments/*.json` | `InstrumentForm.tsx`、`ObservationResults.tsx`、旧 `BroadbandArISimulator.tsx` / `SceneLab.tsx` | `POST /api/scene-lab/virtual/{observe,derive-optics*,adapt-instrument-window,configs}` | `workbench observe`、`arspec experiment predict-sr430-counts` |
| `CAP-12` | `TransientCRSolution` + `VirtualInstrumentConfig`（ `gated_intensified_array` / `pmt_mcs_time_resolved` ）或 `TransientSR430Acquisition` | `VirtualObservationResult`（含 `ICCDReadout` / `TransientSR430Observation` ） | `test_v07_transient_cr_and_sr430.py`、`test_v07d_transient_precision.py`、`test_v08_virtual_instrument_twin.py`、`test_v08_r8_scientific_boundaries.py` | 同 `CAP-06` | `InstrumentForm.tsx`、`ObservationResults.tsx`、历史 `TransientReference.tsx` | `POST /api/scene-lab/virtual/observe`、旧 `POST /api/workbench-v07/transient-hipims` | `workbench observe`、`scripts/virtual_sweep_reference.py` |
| `CAP-13` | `LineIdentificationRequest`（波长/强度数组 + 介质 + `match_tolerance_policy` ） | `LineIdentificationResponse`（含 `IdentifiedPeakRow` 与混叠候选） | `test_v06_line_identification.py`、`test_backend_diagnostics.py`、`test_v09_authoritative_entries.py` | 全真空 NIST Ar I / Ar II 导出清单（3319 源行 / 735 跃迁） | `DiagnosticsWorkbench.tsx` / `useDiagnosticsStudy.ts` | `POST /api/diagnostics/identify-lines` | `workbench identify-lines` |
| `CAP-14` | `InferenceProblem` / `BoundInferenceProblem`、`SyntheticDiagnosticStudyRequest`、`LineFitRequest`、`N2SPSRequest` | `InferenceResult`、`SyntheticDiagnosticStudyResponse`、`LineFitResponse`、`N2TrotDiagnosticSummary` | `test_bounded_fit.py`、`test_v06_unified_inference_contract.py`、`test_backend_diagnostics.py`、`test_v09_authoritative_entries.py`、`test_v07d_n2_validation.py` | NIST 全真空清单（Ar I）、M2 截面（M2 CR）、N₂ YAML（ $T_{\mathrm{rot}}$ ） | `DiagnosticsWorkbench.tsx`、`LineFit.tsx`、`NitrogenAnalysis.tsx`、历史 `M1RecoverySim.tsx` / `M2Retrieval.tsx` | `POST /api/diagnostics/synthetic-study`、`POST /api/fit/line`、旧 `POST /api/workbench-v07/n2-sps` / `/api/m1/recovery-sim/run` / `/api/m2/retrieval/jobs` | `workbench synthetic-study`、`workbench fit-line`、`arspec simulate fit-synthetic-line` |
| `CAP-15` | `BoundInferenceProblem`、`InferenceResult`、失配轴配置 | `LocalIdentifiabilityResult`、`UncertaintyBudget`、`MismatchRejectionDecision` | `test_v06_identifiability_uncertainty.py`、`test_v07d_mismatch_diagnostics.py`、`test_backend_diagnostics.py` | 同 `CAP-14` | `DiagnosticsResults.tsx`、历史 `M1RecoverySim.tsx` | `POST /api/diagnostics/synthetic-study` | `workbench synthetic-study`、`scripts/physics_diagnostic_reference.py` |
| `CAP-16` | `VirtualExperimentCandidate` 列表、六类敏感性场景 | `ExperimentDesignComparison`、`VirtualInstrumentSensitivityReport` | `test_v06_identifiability_uncertainty.py`、`test_v08_virtual_instrument_twin.py`、`test_backend_diagnostics.py` | 同 `CAP-14` | `DiagnosticsWorkbench.tsx`（ `task="design"` ） | `POST /api/diagnostics/synthetic-study` | `workbench synthetic-study` |
| `CAP-17` | `WorkbenchSweepRequest`、`VirtualSweepDefinition`、`PhysicalSweepCondition` | `VirtualSweepDataset`、`WorkbenchSweepResponse`、`VirtualSweepLeakageReport` | `test_virtual_sweep_dataset.py`、`test_v08_virtual_instrument_twin.py`、`test_v09_authoritative_entries.py`、`test_v06_synthetic_sweep_and_leakage.py` | 对应物理模型的公开数据源 | `ParameterSweep.tsx`、`RunManager.tsx` | `POST /api/scene-lab/virtual/sweep`、`POST /api/scene-lab/virtual/sweeps/{run_id}/replay` | `workbench sweep`、`workbench sweep-replay`、`scripts/virtual_sweep_reference.py` |
| `CAP-18` | `VirtualSweepDataset` + 评估配置 | 八项准入报告（传统 vs 盲/条件化 Ridge + 拒诊） | `test_v08_ml_benchmark_prep.py`、`test_m1_ridge*.py` | 合成扫描数据集 | 无活跃前端（历史 `Prediction.tsx` 仅读旧 M1 冻结结果） | 仅历史 `GET /api/m1/prediction/*` | `arspec simulate {train,evaluate,freeze}-m1-*` |
| `CAP-19` | `EXP-AR-v1.0.0` 接收清单 YAML、SR430 扫描目录、人工复核 JSON | `ExperimentIntakeReport`、`ValidationGateDecision` | `test_backend_experiment_interface.py`、`test_v07a_sr430_*.py`、`test_v07d_validation_gate.py` | `configs/experiments/` 契约 YAML + 本地 `data/calibration/`（当前空） | `ExperimentInterface.tsx` | `GET /api/experiment/status`、`POST /api/experiment/inspect-intake` | `arspec experiment validate-intake`、`arspec experiment inspect-sr430-scan`、`arspec gate audit-m2-g2` |

---

## 3. 历史只读归档与工程包装项（非新增科学计算能力）

以下 6 组模块不提供新的物理模型或算法，仅用于读取历史冻结科研产物（ `reports/` ）或启动旧标准库 HTTP 门户：

1. **M1 历史冻结产物只读浏览器**（ `backend/m1_{demo_hub,research,exposure,prediction,recovery}.py` + 5 个前端页面）：无科学求解，仅从本地 `reports/` 读取历史 M1 产物。
2. **M2 历史冻结产物只读浏览器**（ `backend/m2_{mechanism,mixing,nodes,saved}.py` + `Mechanism/Mixing/Nodes/M2Reports/M2Matrix/M2Saved`）：无科学求解，仅从本地 `reports/` 读取历史 M2 产物。
3. **遗留本地 HTTP 门户启动器**（ `backend/portal_manager.py` + `backend/routers/portals.py` + `Portals.tsx` + `workflows/serve_*.py` ）：按白名单启动 31 个标准库 HTTP 遗留工具（ `AGENTS.md` §4 明确要求核查其保留边界）。
4. **D6 教学合成运行与便携归档**（ `backend/runs.py` + `SyntheticRun.tsx` + `POST /api/run/{execute,backup,restore,validate-artifact}` ）：封装 `arspectwin.run::execute_synthetic_run` 与 `portable.py`，仅做单条高斯测试谱 + 合成 SR430 扫描演示。
5. **D6 简单谱预览**（ `backend/routers/spectrum.py` + `SpectrumPreview.tsx` + `POST /api/spectrum/preview` ）：封装 `forward_spectrum` 做单条人工高斯线预览，全库 **0 个测试文件直接消费该路由**。
6. **V0.5-B 场景参考工作台**（ `backend/scene_lab.py` + `SceneLab.tsx` + `legacy/scene/*` ）：V0.8 虚拟仪器实验室的前身，所有物理与观测能力均已被 `virtual_lab.py` 覆盖。

---

## 4. 八大核心审计问题明确回答（对应任务要求 §2.2）

### 问题 1：当前到底存在多少种不同的科学计算能力？
全仓存在 **19 项** 经过源码调用链确认的独立科学计算/诊断/门禁能力（ `CAP-01` 至 `CAP-19` ），其中核心数值计算与反演能力 17 项、物理约束学习准入基准 1 项、真实实验接入与验证门禁 1 项。其余大量后端路由（约 70+ 条）和前端组件（30 个文件）属于历史产物只读浏览、旧版平铺工作台包装或教学演示壳，不增加新的物理模型。

### 问题 2：哪些代码实现的是同一个物理模型？
- **Ar I / Ar II 玻尔兹曼线谱**：`backend/virtual_lab.py`、`backend/broadband_ar_i.py`、`backend/scene_lab.py` 与 `backend/m1_simulator.py` 底层均调用 `spectra/atomic.py::atomic_m1_spectrum`（前三个经 `broadband_forward.py` ），属于同一玻尔兹曼发射物理模型；差异仅在于 `broadband_ar_i.py` 额外启用了 A1 物理展宽、A2 自吸收、A3 连续谱与空气介质，而 `virtual_lab.py` 尚未对 `ScientificModelSpec` 放开这三项。
- **Ar I 15 态 Maxwellian 稳态 CR**：`backend/virtual_lab.py`（ `m2_cr` ）、`backend/m2_simulator.py::run`、`simulate/m2_forward.py::calculate_m2_source` 与 `calculate_m2_forward` 均实现同一 15 态 139 过程 Maxwellian 闭合网络。
- **Ar I 15 态非 Maxwellian EEDF 稳态 CR**：`backend/virtual_lab.py`（ `m2_eedf` ）、`backend/m2_simulator.py::{solve_eedf_cr,simulate_eedf_spectrum}` 均委托 `kinetics/eedf_network.py::solve_tabulated_eedf_cr`。
- **N₂ SPS (v'=0) 与 Ar/N₂ 叠加**：`backend/virtual_lab.py` 与 `backend/transient_molecular_workbench.py` 均委托 `spectra/molecular_n2_sps.py`、`spectra/molecular_n2_reference.py` 与 `simulate/multispecies_scene.py`。
- **Ar I 15 态瞬态 CR 与门控观测**：`backend/virtual_lab.py` 与 `backend/transient_molecular_workbench.py` 均委托 `kinetics/transient_cr.py::solve_transient_cr` 与 `simulate/transient_sr430.py::observe_transient_sr430`。

### 问题 3：哪些代码只是不同入口调用同一算法？
- `POST /api/fit/line`、`workbench fit-line`、`arspec simulate fit-synthetic-line` 均调用 `simulate/synthetic_line_fit.py::fit_synthetic_line`。
- `POST /api/m2/simulator/eedf-cr` 与 `workbench eedf-populations` 均调用 `M2SimulatorService.solve_eedf_cr` → `solve_tabulated_eedf_cr`。
- `POST /api/diagnostics/identify-lines` 与 `workbench identify-lines` 均调用 `DiagnosticsEngineService.identify_lines` → `identify_spectral_peaks`。
- `POST /api/diagnostics/synthetic-study` 与 `workbench synthetic-study` 均调用 `DiagnosticsEngineService.run_synthetic_study` → `run_synthetic_recovery_closed_loop`。
- `POST /api/scene-lab/virtual/{synthesize,observe,sweep,runs/{id}/replay,sweeps/{id}/replay}` 与对应 5 条 `workbench_cli` 命令共用 `WORKBENCH_OPERATIONS`。

### 问题 4：哪些代码真正存在重复科学计算或重复装配逻辑？
详见 [重复实现审计报告](V091_DUPLICATE_IMPLEMENTATION_AUDIT.zh.md)，核心真重复包括：
1. **配置契约双轨重复**：`VirtualPhysicsRequest` 平铺 30+ 字段 + 校验逻辑 vs `ScientificModelSpec` 正交分层契约（ `DUP-01` ）；
2. **Ar 宽波段两套正演入口**：`broadband_ar_i.py` 与 `virtual_lab.py` 各自装配 `BroadbandForwardParameters`、原子源表加载、仪器配置和运行归档（ `DUP-02` ）；
3. **M2 稳态与瞬态的阶梯/混合速率循环装配重复**：`simulate/m2_forward.py::_solve_maxwellian_cr` 与 `kinetics/transient_cr.py::build_maxwellian_transient_provider` 仍各自遍历 `stepwise_mapped`/`mixing_mapped` 并装配 `TemperatureRateSelection`（ `DUP-03` ）；
4. **N₂/Ar-N₂/瞬态双服务与反向依赖**：`virtual_lab.py` 反向持有 `TransientMolecularWorkbenchService` 并重复实现网格构造与源谱包装，且 N₂ $T_{\mathrm{rot}}$ 反演编排滞留于 `backend/transient_molecular_workbench.py`（ `DUP-05` ）；
5. **双注册表与七套运行存储**：`AUTHORITATIVE_TASK_ENTRIES` 与 `WORKBENCH_OPERATIONS` 并存（ `DUP-08` ），7 个 `runs/` 子存储各自写 `manifest.json`/`receipt.json`（ `DUP-10` ）；
6. **前端双模拟器与双状态树**：`VirtualInstrumentLab` + `useVirtualLab` 与 `BroadbandArISimulator`、`useMolecularWorkbench` 各自维护一套物理参数状态和仪器配置状态（ `DUP-11` ）。

### 问题 5：哪些模型有独立物理依据，不能强行合并？
1. **N₂ Hund case (b) 自旋求和（ `CAP-07` ）vs 精确 $3\times 3$ $^3\Pi$ 中间耦合三重态（ `CAP-08` ）**：不同分子哈密顿量与选择规则/线强公式，不可合并求解器。
2. **Maxwellian 稳态 CR（ `CAP-04` ）vs 非 Maxwellian 外部 EEDF CR（ `CAP-05` ）**：前者基于 Maxwellian 详细平衡，后者基于 Klein–Rosseland 逆向积分及双能隙口径且处于 `unreviewed` 状态，绝不可混用速率公式。
3. **$E/N$ 查表 `kinetics/reduced.py::simulate_reduced_cr` vs $T_{\mathrm{e}}$ 现算 `simulate/m2_forward.py`**：前者输入为约化电场 $E/N$ （Td）的 Bolsig 查表速率包，后者输入为电子温度 $T_{\mathrm{e}}$ （eV）的 Maxwellian 积分速率，适用域不同。
4. **稳态齐次线性 CR（ `CAP-04` ）vs 瞬态刚性 ODE CR（ `CAP-06` ）**：代数零空间约束求解 vs 分段 `Radau`/`BDF` 时间积分，不可强行合并。
5. **Ar I/Ar II 独立玻尔兹曼（ `CAP-01`/`CAP-02` ）vs 15 态 CR（ `CAP-04` ）**：经验有效激发温度参数化（不含电离/准中性）与闭合态分辨碰撞辐射动力学物理假设不同。
6. **Ar/N₂ 独立布居光学薄叠加（ `CAP-09` ）**：仅限线性叠加与混线审计，绝不可改名或合并为耦合 Ar–N₂ 动力学。
7. **阵列 CCD 像素观测 vs 扫描单色仪 SR430 时间箱 vs 门控 ICCD vs 瞬态 PMT+MCS（ `CAP-11`/`CAP-12` ）**：不同探测器几何、积分轴与噪声统计，必须各自保留原生观测算子。

### 问题 6：哪些历史功能已经被新架构完整覆盖？
- **V0.5-B SceneLab（ `backend/scene_lab.py`、`SceneLab.tsx`、`legacy/scene/*` ）**：物理合成与阵列/SR430 观测已由 `virtual_lab.py` + `VirtualInstrumentConfig` 完整覆盖。
- **M1 12 线公开库模拟页（ `M1Simulator.tsx` ）**：物理计算由全真空 Ar I Boltzmann 覆盖（仅保留 CLI/内核 `build_m1_simulation_preview` 供五组冻结历史基准复现）。
- **M1 含噪模拟反演页（ `M1RecoverySim.tsx` ）**：已被统一诊断引擎（ `DiagnosticsWorkbench` + `unified_problem.py` + `scene_identifiability.py` ）覆盖。
- **M2 公开库模拟页（ `M2Simulator.tsx` ）**：Maxwellian CR 与 EEDF 源谱已进入统一模拟工作区（仅 EEDF 单向前向速率明细表需并入新工作区后即可退役旧页）。
- **V0.7 瞬态与分子工作台的 Ar/N₂ 与 HiPIMS 参考页（ `MixedReference.tsx`、`TransientReference.tsx` ）**：源谱与门控观测已进入统一模拟与虚拟实验工作区（补齐 QSS 滞后对比与 2D 抖动热图展示即可彻底退役 `/api/workbench-v07/*` ）。
- **D6 光谱预览（ `SpectrumPreview.tsx` ）与 D6 合成运行页（ `SyntheticRun.tsx` ）**：纯早期原型演示页，无独立科研能力。

### 问题 7：哪些科研能力仍然缺少统一入口？
1. **A1 物理展宽 + A2 均匀平板自吸收（含 4s 亚稳态）+ A3 电子–离子连续谱（ `CAP-01`/`CAP-03` ）**：尚未接入 `ScientificModelSpec` 与 `virtual_lab.py`，仍被迫外挂 `BroadbandArISimulator.tsx` 和 `/api/broadband/ar-i/*`。
2. **N₂ $T_{\mathrm{rot}}$ 跨模型反演（ `CAP-14` ）**：仍在 `/api/workbench-v07/n2-sps` 中实现，未迁入统一诊断层 `/api/diagnostics/*` 与 `src/arspectwin/infer/`。
3. **EEDF 前向单向速率诊断（ `CAP-05` ）**：仅挂在旧路由 `POST /api/m2/simulator/eedf-rates`，未接入统一任务体系。
4. **模型失配八轴拒诊（ `CAP-15`, `infer/mismatch_diagnostics.py` ）与虚拟仪器六类敏感性案例（ `CAP-16`, `identifiability/virtual_instrument_sensitivity.py` ）**：核心 L5 算法已验证，但尚缺统一任务定义、API 和前端展示入口。
5. **M2 稳态与瞬态双轴参数扫描（ `CAP-17` ）**：`backend/virtual_sweep.py` 目前只放行 4 个 Boltzmann/N₂ 预设，M2 与瞬态扫描仍锁死在 `scripts/virtual_sweep_reference.py`。
6. **HiPIMS QSS 滞后对比与门控 SR430 抖动额外方差（ `CAP-06`/`CAP-12` ）**：核心已实现，但统一模拟/虚拟实验接口尚未透出 `compare_transient_against_qss` 结果。

### 问题 8：哪些功能没有实际科研价值（可直接退役或清理）？
- **D6 人工单线预览页（ `SpectrumPreview.tsx` + `POST /api/spectrum/preview` ）**：人工高斯单线原型，0 测试引用，已被统一模拟工作区完全替代。
- **D6 演示运行页（ `SyntheticRun.tsx` ）**：早期脚手架演示界面（保留核心 `arspectwin.run` / `portable.py` 供历史归档校验，删除独立旧前端壳与冗余 UI）。
- **18 个塞在 `legacy/ResearchArchive.tsx` 中的历史 M1/M2/D6 专属页面**：其中 11 个仅做 `reports/` JSON/CSV 表格和曲线的重复渲染壳，7 个为已被覆盖的旧计算表单；历史数据应通过统一的版本化只读历史产物读取器在“数据与结果”工作区呈现，无需维护 30 个历史 TS/TSX 文件与 10+ 个旧式 `fetch` 模板。
- **产品界面残留的开发阶段标签**：如 `LineFit.tsx` 中的 `（D5 · bounded WLS）`、`BroadbandArISimulator.tsx` 中的 `Layer 1/2` / `A1/A2/A3`、`SourceForm.tsx` 中的 `（D-R1-01 显式区分）` / `（D-R1-02）`、各处 `M1/M2/D6/V0.7` 阶段前缀，均无科研含义，应全部从产品 UI 移除。
