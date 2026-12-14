# V07-A Stage 0：真实光谱仪接入契约与离线实采只读核验报告

本报告记录 **V07-A Stage 0（零硬件联机，离线只读核验与适配层交付）** 的实际交付物、对本机实采测试副本的只读端到端核验结果，以及面向 Stage 1–3 实验室补采的明确衔接契约。

- 任务分支：`arspectwin_v07a_stage0_sr430_intake`（基于 `origin/main` `9294f8e`，PR #21 已合入且主线 CI `#49119451786` 通过）
- 目标硬件链路：Andor Shamrock SR-500i-B1-R（`SR-2357`） + SRS SR430（`SN 01108`，`ver111`） + Hamamatsu R928 光电倍增管（PMT，Photomultiplier Tube） + SR-ASZ-0053 高压电源
- 科学证据等级：本阶段交付 **E1（硬件基线档案与离线只读解析/门禁契约）**，严格维持 `experimental_validation = false`、`absolute_flux_calibrated = false` 与 V07-A `status = "BLOCKED"`，不得宣称完成 E4 真实标定或 E5 独立放电实验验证。

---

## 1. 路由决策与物理约束落地

基于 2026-12-07 / 2026-12-14 实机核查与项目负责人三项确认，本阶段确立以下接口路由：

1. **主通道（接口 B + V07-A）**：SR430 原生 9 列扫描导出 + 1024-bin 时间分辨矩阵，配合 `experiment/sr430_meta.py`、`experiment/v07a_sr430_protocol.py` 与 `infer/validation_gate.py`。
2. **明确排除接口 C（CCD 阵列电子学快照）**：单通道 PMT + SR430 无 CCD 满阱容量（ `full_well_counts` ）、ADC 位深（ `adc_bits` ）与读出噪声（ `read_noise` ），严禁伪造数组电子学字段。
3. **不强行修补 `observation.py` 像素索引**：离线核验表明 `02_ArSpecTwin接入包` 虽通过 `inspect_experiment_intake`（`6/6` 文件校验、`ready_for_human_review`），但在 `assemble_experimental_observations(MACHINE_VALID)` 中因缺少阵列 `pixel_index` 被拒绝（`csv_contract_error: pixel_index is missing or invalid: sample_001`）。这验证了单通道扫描型 OES 必须以原生 SR430 接口 B 为主通道。
4. **物理约束硬编码至只读档案与就绪门禁**：
   - R928 光谱灵敏度硬截止 `[185, 900] nm`（Ar I `912.30 nm` 物理不可达；推荐 Ar I 窗口 `[700, 890] nm`，N₂ SPS 窗口 `[333, 382] nm`）；
   - 六孔滤光片轮光学件未登记时，目标波段 $> 600\ \mathrm{nm}$ 的 `spectral_response` 与 `independent_holdout_discharge` 必须显式标记 `order_sorting_filter_verified = true` 才能通过 E4/E5 就绪门禁；
   - 出射狭缝机械刻度 `exit_slit = "10"`（SDK 不可读 µm 数值）严禁编造为微米通带，显式阻断绝对光通量（etendue）标定声明；
   - PMT 高压符号约定：硬件档案与 `spectro-meta/1` 记录阴极负高压（如 `-1000.0 V`），而 `V07AExperimentProtocolManifest.target_pmt_voltage_V` 与 `V07AArtifactBinding.pmt_voltage_V` 统一登记正幅值（如 `1000.0 V`），Stage 1 适配器须显式取 `abs(hv)` 对齐；
   - 允许在完成绝对标定前，使用显式 **相对形状模式**（`count_basis = "relative_shape_uncalibrated_etendue"`）开展波长对齐、仪器线型（ILSF，Instrumental Line Shape Function）与归一化线比核对。

---

## 2. 本阶段新增与扩展模块

| 模块 / 配置 | 核心职责与科学守卫 |
|---|---|
| [sr500i_sr430_r928_profile_v0.1.0.yaml](../configs/experiments/sr500i_sr430_r928_profile_v0.1.0.yaml) | 只读站点硬件档案：登记 `SR-2357` 双光栅（G1 `300 nm` 闪耀 / `0.06 nm` 不确定度；G2 `850 nm` 闪耀 / `0.40 nm` 不确定度与 `706.72 nm` 外推标注）、R928 `[185, 900] nm` 截止、手动出射狭缝刻度 `10`、SR430 单 bin `32767` 上限与 `100 µs` 可信门宽下界。 |
| [sr430_meta.py](../src/arspectwin/experiment/sr430_meta.py) | 只读解析 `spectro-meta/1`（`.meta.json`）、波长相关暗本底 CSV（兼容 G1/G2 合并无 `grating=` 头部与单光栅暗底，严禁越域外推）及 `波长标定.json`（返回 `(offset_nm, is_extrapolated)`）；提供 `cross_check_scan_and_meta` 交叉审计扫描与 sidecar 一致性，并显式输出未标定出射狭缝/本地高压/未标定触发抖动/缺腔压告警。 |
| [v07a_sr430_protocol.py](../src/arspectwin/experiment/v07a_sr430_protocol.py) | 扩展 `V07AArtifactBinding` 与 `V07AExperimentProtocolManifest`：新增 `detector_cutoff_min_nm` / `detector_cutoff_max_nm`、`filter_wheel_slot`、`order_sorting_filter_verified` 与 `require_order_sorting_filter_above_nm` 门禁，拦截越出 R928 截止波段或 $> 600\ \mathrm{nm}$ 未核验高次级滤光片的 E4/E5 声明。 |
| [sr430.py](../src/arspectwin/experiment/sr430.py) & [sr430_forward.py](../src/arspectwin/sr430_forward.py) | 解析 `# qc_flags=wl:bits,...` 逐点位掩码（位 1 `low_counts`、位 2 `isolated_spike`）；新增人工审查豁免 sidecar `SR430QCReviewWaiver`（强绑定 `observation_sha256`、带时区时间戳与位掩码覆盖，**永不豁免硬件饱和**）；新增相对形状对比入口 `compare_sr430_relative_shape`（按 `live_time_s` 显式缩放速率基底并以原始 Poisson 权重拟合单标量尺度，强制 `absolute_flux_calibrated = False` 与 `experimental_validation = False`）。 |
| [sr430_time_resolved.py](../src/arspectwin/experiment/sr430_time_resolved.py) | 1024-bin 单波长波形与 2-D `(setpoints x n_bins)` 矩阵只读契约：强制单 bin 寄存器 `>= 32767` 饱和拦截、提供逐点经验 Fano 因子（ $\mathrm{Var} / \mathrm{Mean}$ ）过离散审计（诊断 R928 稳态后脉冲或脉冲触发抖动）、提供严格守恒的门宽重分箱（默认拒绝 $< 100\ \mu\mathrm{s}$ ），并明确拒绝 Mode B 或未标定 Mode A 的物理 $t = 0$ 寿命声明。 |
| [test_v07a_stage0_sr430_adapters.py](../tests/test_v07a_stage0_sr430_adapters.py) | 7 项完全可移植单元测试（不依赖本地受限数据路径），覆盖档案加载、sidecar 交叉审计、暗底/标定外推拦截、R928 截止与滤光片门禁、QC 豁免/饱和拒绝、相对形状模式、1024-bin 饱和/Fano/重分箱/Mode B 拒绝与独立审查加固回归。 |

---

## 3. 本机实采测试副本只读核验实测结果

在严格 **只读**（零写入、零入库受限数据）前提下，直接针对本机副本 `D:\下载\ArSpecTwin接口核查_测试资料_20261214` 的全部关键实采文件运行了真实解析器与门禁，实测结果如下：

1. **实采 SR430 原始扫描与 `spectro-meta/1` 交叉审计**（`03_原始光谱数据/spectrum_364.8-365.8nm_step0.02nm_bwth14_trigA_20261120224718.{csv,meta.json}`）：
   - `load_sr430_wavelength_scan` 通过：51 点（`364.80–365.80 nm`，步长 `0.02 nm`），`grating = 1`、`grating_req = "当前"`、`nbins = 1024`、`T_BIN = 0.00032768 s`、`bg_mode = "none"`、`saturation_reported = False`。
   - 精确解析全部 **9 个** 质量标记点（全为位 1 `low_counts < 100`，位于翼部 `364.80, 364.82, 364.88, 364.92, 365.22, 365.28, 365.42, 365.70, 365.76 nm`，`spike = 0`）。
   - `cross_check_scan_and_meta` 返回 `consistent = True`、`mismatches = ()`，并按设计输出 4 条硬件溯源提示（出射狭缝刻度 `10` 未标定 µm、高压 `-1000.0 V` 属 Local 手动登记、Mode A 触发延迟/抖动未标定、腔体气压未含于 `spectro-meta/1`）。
2. **暗本底扫描基线与 `波长标定.json`**：
   - `暗本底扫描基线_200-900nm_merged_20261207.csv` 与 `暗本底扫描基线.csv`：701 点（`200.0–900.0 nm`），均值 `483.50 cps`（范围 `363.6–608.0 cps`），`merged_multi_grating = True`、`recorded_grating = None`。
   - `darkscan_700-900nm_step1nm_bwth14_20261207223132.csv`：201 点（`700.0–900.0 nm`），均值 `473.56 cps`，`recorded_grating = 2`、`merged_multi_grating = False`。
   - `波长标定.json`：G1 4 锚点在 `365.015 nm` 返回 `(-0.1526 nm, extrapolated = False)`；G2 3 锚点在 `706.72 nm` 返回 `(-0.2890 nm, extrapolated = False)`，在 Ar I `811.531 nm` 返回 `(-0.2890 nm, extrapolated = True)`，明确拦截未核验长波外推。
3. **11-20 Hg 365 nm 实采扫描的相对形状闭环验证**：
   - 无 `SR430QCReviewWaiver` 时直接拒绝：`SR430 scan reports qc_flags; explicit SR430QCReviewWaiver is required`。
   - 附加仅豁免位 1（`low_counts`）并绑定精确 `source_sha256` 的审查豁免后，`compare_sr430_relative_shape` 通过并返回 `count_basis = "relative_shape_uncalibrated_etendue"`、`absolute_flux_calibrated = False`、`experimental_validation = False`。
   - 实采最高双峰位于 `365.12 nm`（769 counts）与 `365.60 nm`（383 counts），相对 NIST Hg I 空气线 `365.0153 / 365.4836 nm` 存在约 `+0.10–0.12 nm` 系统偏移（与 12-07 G1 标定修正 `-0.1526 nm` 及 `±0.06 nm` 残差量级一致），实测半高全宽（FWHM，Full Width at Half Maximum）约 `0.14 nm`（与 12-07 汞灯快检 `0.131–0.145 nm` 吻合）。
4. **`02_ArSpecTwin接入包` 离线核验**：
   - `inspect_experiment_intake`：`intake_id = ARSPECTWIN-20261207-001`、`status = ready_for_human_review`、`verified = 6`、`failed = 0`。
   - `assemble_experimental_observations`：`APPROVED_ONLY` 阻塞于 `human_review_not_approved`；`MACHINE_VALID` 阻塞于 `csv_contract_error: pixel_index is missing or invalid: sample_001`（确认接口 B 为正确主通道）。
5. **V07-A 就绪门禁实测**（绑定实采 G2 暗底 + Ar 目标波段 `700–912.3 nm`）：
   - 返回 `status = "BLOCKED"`、`e4 = False`、`e5 = False`，同时精准报出 7 项缺失标定/留出产物、R928 物理截止超界（`[700.0, 912.3] nm` 超出 `[185.0, 900.0] nm`）以及暗底覆盖缺口（`[700.0, 900.0] nm` 未覆盖至 `912.3 nm`）。

---

## 4. Stage 1–3 实验室联机补采与接入清单

| 阶段 | 现场必采实验项 | 接入 ArSpecTwin 入口与晋升条件 |
|---|---|---|
| Stage 1（波长与滤光片） | 登记六孔滤光片轮并装入 `>= 600 nm` 长通二级滤光片；点燃真实 Ar 放电采 G2 `700–890 nm` 谱线更新 `波长标定.json`（消除 `> 580 nm` 外推）并补测 Hg/Ar 线 Voigt 洛伦兹分数（ILSF `eta`）。 | 用 `sr430_meta.load_sr430_wavelength_cal_table` 核验 `extrapolated = False`；在 `V07AArtifactBinding` 中登记 `order_sorting_filter_verified = True`。 |
| Stage 2（相对响应、线性域与稳态对照） | 固定 `exit_slit` 刻度与入口狭缝，使用中性密度滤光片（ND filter）做衰减线性度扫描测出实测饱和上限；补采标准辐射灯相对响应曲线；在同高压/同狭缝下采独立留出 Ar 放电扫谱。 | 调用 `analyze_linear_count_rate_domain` 标定线性上限；以 `compare_sr430_relative_shape` 完成无绝对通量形状核对；全项齐备并人工签核后通过 `evaluate_v07a_readiness` 与 `infer/validation_gate.py` 评审 E4/E5。 |
| Stage 3（HiPIMS 瞬态门控） | 导出 1024-bin 波形 / 2-D `(setpoints x n_bins)` 矩阵；在 Mode A 下以快光脉冲/光电二极管标定 `trigger_delay_s` 与 `trigger_jitter_sigma_s`；在稳态灯下用 `compute_bin_fano_diagnostics` 登记后脉冲 Fano 因子。 | 通过 `load_sr430_time_resolved_csv` + `rebin_time_resolved_sr430`（默认 `>= 100 µs` 门宽、无 `32767` 饱和）进入 `TransientSR430Observation` 瞬态诊断链路。 |
