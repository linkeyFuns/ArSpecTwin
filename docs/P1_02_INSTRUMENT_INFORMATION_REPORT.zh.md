# P1-02 仪器信息损失扫描与可靠性统计校核报告

日期：2026-12-22。分支：`codex/p1-identifiability-baseline`（起点 `f7f82e6`，基线 `main@bb9d1d2`）。本轮按 P1-02 开展仪器 FWHM、采样、波段与 SNR 的局部信息扫描，并对现有可靠性判定做合成残差统计校核。全部为 E3 理论/合成计算，不宣称 E4–E6、真实仪器标定或生产模型批准；冻结 `contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`，`EXP-AR-v1.0.0` 保持 `PAUSED_BLOCKED`，层 D `BLOCKED`，`m2_eedf` `unreviewed`。

## 1. 配置与运行身份

- 配置：`configs/p1/p1_instrument_scan_v0.1.0.yaml`。
- 脚本：`scripts/run_p1_instrument_information.py`；实际运行 run `e5f6a7b8c9d0`（约 `80.0 s`），本地输出：`outputs/p1-instrument-information-v0.1.0/runs/e5f6a7b8c9d0/`（`instrument_design_grid.csv`、`instrument_information_summary.csv`、`reliability_calibration.json`、`noise_realizations.csv`、`instrument_information_summary.json`、`config.snapshot.json`）。
- 参考工况：对齐 23 态名义模型，Te=2.0 eV、ne=`1e17 m^-3`、总氩 `1e18 m^-3`、光程 0.05 m；相对差分步长 `1e-4`；复用既有 `build_atm01_dataset`、`solve_atm01_steady`、`compute_atm01_spectra`、`build_generic_silicon_oes_model`、`simulate_general_spectrometer`、`identifiability.local` 与 `assess_diagnostic_reliability`，未修改门禁阈值或新增求解器。

## 2. 仪器设计网格（3 波段 × 6 FWHM × 4 采样比 = 72 配置）

- 波段：`full_research` 300–950 nm、`visible` 450–850 nm、`nir_ar_i` 700–950 nm。
- FWHM：0.05、0.1、0.2、0.5、1、2 nm；采样比（每 FWHM 像素数）：0.25、0.5、1、2；像素预算上限 8192。
- 网格结果：67/72 配置在像素预算内可行（full 21、visible 23、nir 23）；5 个配置因高分辨率/高采样需求超过 8192 像素被判为不可行（例如 full `0.05 nm / ratio=2` 需要 26000 像素；full `0.1 nm / ratio=2` 需要 13000 像素；visible `0.05 nm / ratio=2` 需要 16000；nir `0.05 nm / ratio=2` 需要 10000）。
- 代表配置（26 个，均可行）：包含每波段 FWHM 扫描（ratio=2 或 0.05 nm 回退 ratio=0.5）与 FWHM=0.5 nm 采样比扫描，覆盖所有波段和因子水平。

## 3. 代表配置的仪器计数信息量

观测模型采用计数向量对 `ln Te`、`ln ne` 的局部雅可比；噪声采用显式合成的逐通道相对高斯代理 `sigma_i = y_i / SNR`（`y_i` 为含暗计数的期望仪器计数）。因此 Fisher 信息按 `SNR^2` 缩放，协方差按 `1/SNR^2` 缩放，条件数与 SNR 无关；报告 `required_snr = std_unit / 0.10` 表示达到 10% 对数参数标准差不超 0.10 所需 SNR。

- 26/26 代表配置均局部满秩（秩 2），但弱方向 **26/26 由 ne 主导**（`weakest_direction_log_density` 绝对值 >0.9）。
- 各波段条件数与所需 SNR（达到 Te/ne 10% 局部标准偏差，取较差的 ne 主导值）：

| 波段 | 代表配置数 | 条件数范围 | 所需 SNR（Te 10%）范围 | 所需 SNR（ne 10%）范围 |
| --- | --- | --- | --- | --- |
| `full_research` | 8 | `626.0–666.7` | `9.3–20.5` | `61.4–134.9` |
| `visible` | 9 | `751.7–855.9` | `10.4–29.6` | `68.4–195.9` |
| `nir_ar_i` | 9 | `628.1–685.7` | `8.1–22.3` | `53.1–147.1` |

- 信息分类：16 个配置在 `SNR=100` 内可达到 10% ne 局部标准差（`snr_le_100`），10 个配置需要 >100（`snr_gt_100`）；最差为 `visible / 0.5 nm / ratio=0.25`（条件数 837.9，所需 SNR=195.9），最佳为 `nir_ar_i / 0.1 nm / ratio=2.0`（条件数 628.1，所需 SNR=53.1）。
- 采样比与 FWHM 影响：在可行配置中，降低采样比（例如 full 0.5 nm 从 ratio=2 降至 ratio=0.25）使所需 ne SNR 从较低值升高到 134.9；高 FWHM 和小采样比（0.25/0.5）总体更差。FWHM 0.05 nm 在完整波段/ratio=2 因像素预算不可行，说明“高光学分辨率”必须与采样/像素预算联合考虑。
- 注意：该局部 Fisher 分析只衡量参考点附近的局部信息，未包含非线性和全局简并；归一化线强/线比的弱 ne 方向已在 P1-01A 和本报告共同出现，说明可见波段归一化观测主要约束 Te 而对 ne 很弱，绝对计数的幅度信息可部分补充 ne，但条件数仍达数百。

## 4. SNR 与噪声实现扰动

- 各代表配置的 `relative_std_te_snr{5,10,20,50,100}` 与 `relative_std_ne_snr{...}` 已写入 `instrument_information_summary.csv`；在 10% 阈值下，ne 所需 SNR 中位数约 60 以上，说明可见/近红外线强计数要达到稳定 ne 精度需要较高信噪比。
- 参考代表配置 `nir_ar_i / 0.5 nm / ratio=2.0` 的 5 个独立 Poisson 采样实现（种子 101–105）通过局部线性化 Fisher/WLS 传播得到的对数参数误差：
  - 种子 101：Te `-0.98%`、ne `+5.06%`；种子 102：Te `-15.32%`、ne `+192.4%`（对数误差 +1.073）；种子 103：Te `-22.07%`、ne `+420.3%`（+1.649）；种子 104：Te `+8.16%`、ne `-41.1%`（-0.529）；种子 105：Te `-21.44%`、ne `+378.8%`（+1.566）。
  - 该结果是**局部线性传播代理**，不是完整非线性重拟合；大幅偏差主要来自 ne 弱方向上的小奇异值放大，说明单次真实噪声实现可能产生很大 ne 散布；对大幅偏移应在后续用非线性反演和覆盖率验证复核。
- 局部线性高斯 Monte Carlo 覆盖率核验（300 次，P1 参考 `nir_ar_i / 0.5 nm / ratio=2` 协方差，种子 20261222）：Te 1σ/2σ 覆盖率 `72.3% / 95.7%`，ne `72.7% / 95.7%`（名义 68.3%/95.4%，300 次抽样存在统计波动；这是 Jacobian 线性高斯自查，不是非线性区间覆盖率）。

## 5. 现有可靠性判定的合成残差校准

使用未修改的 `assess_diagnostic_reliability` 对合成残差向量评估（残差长度 128、dof=126、每档 200 次 iid 抽样，种子 20261222）：

| 测试情景 | 结果 |
| --- | --- |
| iid 标准正态残差，噪声尺度 0.5 | `200/200 reliable_under_model_assumptions` |
| iid 标准正态残差，尺度 1.0 | `191 reliable`、`9 caution_elevated_residuals`（caution：1 例 elevated_reduced_statistic、8 例 moderate_localized_residual_spike） |
| iid 标准正态残差，尺度 2.0 | `200/200 rejected_unreliable_diagnostic`（chi2 模型失配 200、localized outlier 159） |
| iid 标准正态残差，尺度 3.0 | `200/200 rejected`（chi2 200、outlier 200） |
| 无噪声小残差（1e-8）但正负块状聚簇 | `caution_elevated_residuals`（`correlated_residual_signs`、`clustered_residual_signs`，`sign_runs_z=-11.18`，`reduced_statistic≈1e-16`） |
| 块状失配振幅 1.0 / 2.0 / 3.0 / 5.0（rchi2=1/4/9/25） | 振幅 1 为 caution；振幅 ≥2 全部 `rejected_unreliable_diagnostic`（chi2 模型失配、相干残差结构、非随机符号游程） |
| 注入 6σ 单点异常值 | `200/200 rejected_unreliable_diagnostic` |

- 观察：现有门禁对异常值、强块状失配和严重噪声尺度失配具有明确拒绝能力；但在**正确噪声假设下**仍会对小部分 iid 样本给出 caution（本次 9/200 约 4.5%），且对无噪声精确拟合的小残差符号聚簇必然给出 caution（与 ATM-03 无噪同模型精确恢复被 caution 的观察一致）。可靠性门禁仍需区分“无噪确定性残差结构”与“真实模型失配”，但本轮不改阈值，仅保留统计证据。
- 现有 ATM-03 的“有参数偏差但残差可靠”现象（如速率失配 ne 偏差 11.94%、噪声种子 102 ne 偏差 9.42% 且均 `accepted`）说明残差型可靠性不能覆盖参数偏置；需要将模型假设偏差单独做敏感性分析，而不能依赖残差门禁。

## 6. 汇报要求的六个问题

1. **本轮科学发现**：在 P1 参考工况下，所有可行代表配置的局部 Jacobian 都秩 2，但弱方向 26/26 由 ne 主导；达到 10% 局部 ne 标准差通常需要 SNR 约 53–196，visible 波段比 nir 波段更差；像素预算限制使 0.05 nm FWHM 在完整波段无法同时满足 2/FWHM 采样；现有可靠性门禁在无噪精确残差下产生 caution，对强失配/异常值有效但对列空间内参数偏置不敏感。
2. **直接计算证据**：run `e5f6a7b8c9d0` 的 72 配置设计网格、26 配置仪器计数 SVD/Fisher/CRLB 表、5 个噪声实现的线性化误差、300 次局部线性覆盖率、200 次/档可靠性残差情景统计；参考前序 P1-01A run `d4e5f6a7b8c9` 的谱线/本征光谱/profile 结果。
3. **数值现象 vs 物理结论**：`rank=2`、条件数、所需 SNR 与线性化噪声散布都是局部数值诊断；局部满秩不等于全局可辨识或真实仪器可靠诊断；可靠性残差校准是合成代理测试，不能替代真实标定（E4–E6）。
4. **阻塞 Paper 1 的问题**：噪声模型仍是合成相对高斯代理，尚未以真实探测器 Poisson/暗噪声/响应标定验证；高 SNR 需求与像素预算的工程可行性需与仪器实际指标核对；EEDF/拓扑/密度单因素失配的反演层面矩阵尚未完成；可靠性门禁的 caution/rejected 语义需要独立的统计定义与校准报告。
5. **可转换的论文图稿**：Fig.4 仪器约束诊断能力相图（FWHM × 采样比 × 波段 × 达到 10% 精度所需 SNR）；Fig.2/Fig.3 补入仪器计数相对灵敏度与弱方向（ne 主导）；Fig.5 可靠性门禁 ROC/情景响应（iid、噪声尺度、块状失配、异常值）；Fig.1 正向链路可标注 E3/合成噪声边界。
6. **下一轮进入 P1-03/P1-04**：先完成 EEDF/15-23 态/密度/速率的单因素反演矩阵与可靠性统计校准；再在 P1-02 配置网格中选择满足像素预算的候选仪器，做全局简并/多起点和传统 vs ML 诊断对照（P1-04）；所有结论继续限定在 E3，不把合成 SNR 代理当成真实仪器规格。

## 7. 产物与边界

- 本地输出（不入库）：`outputs/p1-instrument-information-v0.1.0/runs/e5f6a7b8c9d0/`。
- 新增文件：`configs/p1/p1_instrument_scan_v0.1.0.yaml`、`scripts/run_p1_instrument_information.py`、`tests/test_p1_instrument_scan.py`、本报告。
- 所有物理/反演/门禁代码未修改；全部 E3，冻结身份不变。下一轮建议固定本轮提交做独立只读审查，并由负责人确认 P1-03 反演矩阵与真实仪器指标边界后推进。
