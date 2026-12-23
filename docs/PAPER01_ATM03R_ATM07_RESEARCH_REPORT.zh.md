# Paper 1 连续科研开发报告：ATM-03R—ATM-07

日期：2026-12-23。基线：`main@bb9d1d2`，从已完成独立审查与 Required 修复的 P1 合规提交 `6f97609` 继续（分支 `codex/p1-identifiability-baseline`）。本报告汇总 ATM-03R（审查整改与基线冻结）、ATM-04（稳健反演）、ATM-05（系统可辨识性）、ATM-06（仪器限制与信息极限）、ATM-07（模型失配与不确定度传播）的实际计算与证据。全部结果属于 E2/E3 理论/合成证据，不宣称 E4–E6、真实 EEDF、真实仪器标定或生产模型批准。冻结 `contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`，`EXP-AR-v1.0.0` 保持 `PAUSED_BLOCKED`，层 D `BLOCKED`，`m2_eedf` `unreviewed`。

## 1. 统一证据目录与可重放身份

- 统一本地证据根：`outputs/paper01-instrument-aware-identifiability/`（不入库）。
- 证据索引（本次生成）：`outputs/paper01-instrument-aware-identifiability/evidence-runs/5678abcd9012/evidence_manifest.json`（包含各 run 的关键文件路径、SHA-256、重放命令、失败/被替代运行、恢复检查点和 result-to-evidence 清单）。
- 图稿：`outputs/paper01-instrument-aware-identifiability/figures/4567abcd8901/`，共 15 幅，均提供 SVG、PDF、300 dpi PNG 和 `figures_manifest.json`（含 SHA-256 与图注）；按 `docs/scientific_figure_style_20261030.zh.md` / profile v2 使用 150 mm 版心、Arial/Microsoft YaHei 与 Times/STIX 数学字体、指定色板、可编辑 SVG/PDF 文本、300 dpi 预览输出。
- 重放命令（每个 run 使用独立 12 位十六进制身份）：

```powershell
.venv/Scripts/python.exe scripts/run_atm03r_audit.py --run-id d2e3f4a5b6c7
.venv/Scripts/python.exe scripts/run_atm04_robust_inversion.py --run-id d4e5f6a7b8c9
.venv/Scripts/python.exe scripts/run_atm05_identifiability.py --run-id e5f6a7b8c9d0
.venv/Scripts/python.exe scripts/run_atm06_instrument_limits.py --run-id a7b8c9d0e1f2
.venv/Scripts/python.exe scripts/run_atm07_mismatch_uncertainty.py --run-id b8c9d0e1f2a3 --draws 100
.venv/Scripts/python.exe scripts/build_paper01_figures.py --run-id 4567abcd8901
.venv/Scripts/python.exe scripts/build_paper01_evidence_index.py --run-id 5678abcd9012
```

## 2. ATM-03R：审查整改与基线冻结（run `d2e3f4a5b6c7`）

- **R01 历史复现/产物验证**：历史完整数据集 run `5df7a0ef05d8` 的 144 工况、26 盲测、配置 SHA-256 绑定、验证文件 SHA-256 `b31a5e5e...`、冻结契约 `7a450905...` 以及各产物形状/ID 一致性全部通过只读核验，未覆写历史数据。
- **R02 新分层协议 v0.2.0**：对历史 144 工况生成独立新版本划分（不改写历史输出）：`train=60`、`validation=20`、`blind=64`；0 个物理组跨集合、0 个模型-参数区域跨集合；同一样本的两个噪声种子（101/102）保持在同一 split；`public_ar1_15state_eedf` 全部 48 例作为跨模型保留盲测（`cross_model_holdout`），其余 16 个 aligned 盲测由组/区域隔离分配。
- **R03 真值隔离**：`assert_truth_isolated` 拒绝包含 `truth_*`/`true_model`/`reference_temperature_eV` 等隐藏真值键的拟合载荷；正向清洁载荷通过、隐藏真值负例被拒绝（`truth_isolation_checks.json`），并有 `tests/test_paper01_milestones.py` 负例测试。
- **R04 反演诊断字段**：ATM-04 结果统一包含 `identifiability_evaluation_point`、`evaluation_point_origin`（`estimated_solution` 或 `initial_point_after_nonconvergence`）与 `fit_status`，未收敛时明确标记初始点评价来源，避免将初始点秩当作拟合解秩的证据。
- **R05 近零残差可靠性审计**：严格全零残差被现有门禁判为 `reliable_under_model_assumptions`；浮点极小交替残差 `1e-12` 与块状极小幅值残差均被判 `caution_elevated_residuals`（`correlated_residual_signs` / `clustered_residual_signs`，`reduced_statistic ~1e-24`）；真实结构性块状残差被 `rejected_unreliable_diagnostic`（chi2、相干残差、非随机游程）；200 个 iid 标准随机残差中 187 reliable / 13 caution（6.5% caution）。原门禁与阈值保持不变。
- **R06 准中性一致性**：对 96 个 aligned 工况计算模型准中性电子密度与外部 ne 的相对差异，72 例为外部电子浴准中性不匹配，24 例外部 ne 高于 `1e18 m^-3` 总氩库存；在当前外部给定 ne 的封闭 23 态模型下没有落入 10% 自洽阈值的工况。该结果说明纯氩体自洽候选工况必须经过专门参数搜索/约束，而不能直接把 ATM-03 全网格当作物理可行放电。
- **R07 数据完整性与负例**：校验必需文件、样本行数/唯一 ID、数组轴（96×128 与 48×128）、配置快照/冻结契约；缺失文件、篡改验证哈希、错误数组轴三个负例均被拒绝并记录在 `dataset_integrity.json`，对应测试在 `tests/test_paper01_milestones.py`。
- **R08 有符号偏差**：从最终 P1-03 运行生成 8 行 `signed_bias_audit.csv`，分别给出 signed relative bias、绝对相对误差和偏差方向；历史 ATM-03 报告中 ne 方向误写已在前序修复中改正。

## 3. ATM-04：稳健反演（run `d4e5f6a7b8c9`）

观测为基于现有对齐/公开模型构建的 29 条 Ar I 线辐亮度代理；全部 26 个历史盲测工况和 6 个新协议独立保留工况均重新计算，共 32 工况 × 4 策略 = 128 行结果（`atm04_inversion_results.csv`）。**计算限制：**本轮未对历史 128 像素仪器逐像素重算 26×多初值，而是使用 29 线代理观测；完整像素级重算作为可恢复检查点明确保留，未虚报完成。

| 策略 | 历史盲测（26）收敛 / 精度通过 / 可靠性接受 | 新保留（6）收敛 / 精度通过 / 可靠性接受 |
| --- | --- | --- |
| `baseline_160`（固定初值、160 预算对照） | 21 / 12 / 8 | 6 / 6 / 3 |
| `dictionary_guided`（模型字典初值 + 局部 WLS） | 25 / 15 / 9 | 6 / 6 / 2 |
| `staged_budget`（60 预算失败后字典引导 160/240） | 25 / 15 / 9 | 6 / 6 / 3 |
| `multistart_log`（对数空间 3 附加起点，480 预算） | 11 / 6 / 5 | 6 / 6 / 4 |

- 历史盲测分类：`baseline_160` 为 boundary 2、budget_exhausted 5、converged_accurate 5、model_mismatch 14；`dictionary_guided`/`staged_budget` 为 boundary 2、budget_exhausted 1、converged_accurate 6、model_mismatch 17。
- 同模型核心（8 个 core 盲测）使用 `dictionary_guided`：7/8 收敛（87.5%）、7/8 参数误差在 Te≤5%/ne≤10% 内；未达到预设 90% 收敛目标，阻塞为低信号/边界工况 `0005`，且 `0000` 位于 Te=1 下界的精确恢复归为 boundary_solution；需在后续提高预算/改进字典网格或明确拒诊策略。
- 多初值/字典只使用训练/验证模型网格与观测值，不读取测试真值；真值仅用于拟合后的误差评分与分类。

## 4. ATM-05：系统可辨识性（run `e5f6a7b8c9d0`）

- Te–ne 2D 目标函数扫描：17×17 网格（`objective_surface.npz`/`.csv`），参考工况 5% 对数正态噪声下 `min_chi2` 明确，局部 1σ 与 95% Δχ² 网格仅 1 个网格点落入（网格分辨率不足问题已记录）；局部 Fisher 椭圆面积与网格区域面积比约 8.43（1σ）与 2.19（95%）。
- 参考点 Jacobian/SVD/Fisher：数值秩 2，条件数 `521.69`，最弱方向 `[-0.150, 0.989]`（主要沿 ne）；`jacobian_sensitivity.csv` 给出全部 29 条线的 dlnI/dlnTe、dlnI/dlnNe。
- Profile likelihood：Te 与 ne 各 21+1 网格点（`profile_likelihood.csv`），包含真值；所有点成功。
- 6 个多起点候选（`multistart_candidates.csv`）给出局部最优候选与 χ² 比较。
- 候选干扰参数（`nuisance_sensitivity.csv`）：`path_length`、`absolute_scale`、`neutral_argon_inventory` 与 ne 相关系数达 `-0.9998`，使 ne 边缘化标准差膨胀约 51 倍；`ionization_rate_scale` 与 ne 相关系数 `+0.9993`、ne 膨胀约 25.9 倍；`response_tilt` 使 Te/ne 标准差膨胀约 1.65 倍；背景偏移影响很小。局部秩 2 不能消除这些实际简并。
- 观测形式对比（`observable_comparison.csv`）：全模型谱线与 P1 700–950 nm 波段的绝对/归一化/线比条件数差异显著；归一化与线比主要保留 Te 信息而 ne 方向接近零信息。

## 5. ATM-06：仪器限制与信息极限（run `a7b8c9d0e1f2`）

- 设计网格：3 波段（full 300–950、visible 450–850、nir 700–950 nm）× FWHM 0.05/0.15/0.5/1/2 nm × 采样比 0.5/1/2/4/8 = 75 配置；65 个在 16384 像素预算内可行。
- 代表配置：每个波段选择 7 组（共 21 个可行配置）进行真实既有仪器正向算子与局部 Fisher 计算；全部秩 2，条件数 `626.0–855.9`，达到 10% 局部 ne 标准差所需 SNR `45.9–160.4`（高采样/适中的 FWHM 更好；visible 波段条件数整体更高）。
- 控制扰动（19 项，代表 NIR 0.5 nm/2 采样）：曝光 0.1–10 s、暗计数 0.2–20/s、读出噪声 0–50 counts、满阱 1e9–1e6、波长偏移 ±0.1 nm、响应倾斜 ±20%；均用现有 `simulate_general_spectrometer` 与相同源谱计算。所需 SNR 范围 `78.3–141.4`；暗计数 20/s 使所需 SNR 升至 141.4，响应倾斜与波长偏移在本幅度下影响较小；无饱和（在当前满阱/峰值下目标像素未饱和，饱和列记录为 0）。低采样与低信号条件不通过插值补造信息。

## 6. ATM-07：模型失配与不确定度传播（run `b8c9d0e1f2a3`）

### 6.1 控制变量与消融矩阵（`control_ablation.csv`，14 行）

- A EEDF 形状：公开 15 态同拓扑/截面/密度/能隙下 Druyvesteyn、bi-Maxwellian 相对于 Maxwellian 的确定性反演偏差见 P1-03 结果（Te -40%/+50% 边界、ne -82.75%/-9.22%，均拒绝）；报告保留“EEDF 分布族唯一外部输入变化、平均速率系数内生改变”的口径，未将 Ar II Maxwellian 速率外推到任意 EEDF。
- B 15 态/23 态拓扑（P1-06 仪器计数联合对照）：Maxwellian 对 aligned 23 态出现 Te -38.7%、ne 达上界；Druyvesteyn 出现 Te -50%、ne -48.1%，均被拒绝；明确标注为组合拓扑/速率/EEDF 失配，不是单一拓扑因子。
- C 中性氩密度：`1e21` 对拟合 `1e18` 使 Te +71.5%、ne 至上界（约 10 倍真值），强残差拒绝；密度/幅度与 ne 强简并。
- D 能隙口径：`nominal_threshold` 对 `atomic_gap` 偏差约 `1.6e-6/7.8e-6`，可忽略并 accepted。
- E 速率假设：`rate_high`/`rate_low` 在 29 线代理与仪器计数层分别造成 ne -12.27%/-12.02% 与 +2.58%/+2.59%，但残差可靠性仍接受（漏拒诊）；该偏差已作为模型不确定性单独报告。
- F 仪器/噪声：见 6.2 的 100 次重复抽样与 local coverage / false-reliable。

### 6.2 重复随机观测与反演（4 工况 × 100 真实非线性 WLS 反演 = 400 行）

每个工况实际执行 100 个独立种子（5% 对数正态线代理噪声），拟合均通过现有统一反演栈；所有 400/400 均收敛。报告给出 signed bias、RMSE、绝对相对误差 5/50/95 分位、1σ/95% 局部区间覆盖率、拒诊率、gate 接受率、false-reliable 率及 MCSE：

| 工况 | Te / ne 平均有符号偏差 | Te / ne RMSE | Te / ne 1σ 覆盖率 | Te / ne 95% 覆盖率 | 精度通过率 | false-reliable 率 | 拒诊率 / gate 接受率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `nominal_reference` | `-0.19% / +42.43%` | `12.57% / 117.23%` | `64% / 62%` | `93% / 93%` | `29%` | `68%` | `1% / 95%` |
| `nominal_low_ne` | `+0.83% / +43.24%` | `7.81% / 119.69%` | `61% / 65%` | `83% / 97%` | `26%` | `72%` | `0% / 96%` |
| `rate_high` | `+1.40% / +16.25%` | `13.17% / 110.83%` | `68% / 65%` | `95% / 91%` | `27%` | `71%` | `0% / 98%` |
| `rate_low` | `+0.81% / +46.39%` | `12.59% / 150.64%` | `60% / 62%` | `92% / 94%` | `21%` | `77%` | `0% / 98%` |

- MCSE 已在 `monte_carlo_summary.csv` 中逐项记录（100 draws 的比例 MCSE 约 0.04–0.05）。
- 关键发现：即使 Te/ne 参数精度通过率仅 21%–29%，残差可靠性 gate 接受率仍为 95%–98%，导致 false-reliable 率 68%–77%；ne 弱方向造成约 110%–151% RMSE，且 `rate_high/rate_low` 的模型失配观测 gate 仍接受 98%，与 P1-06 速率失配漏拒诊一致。误差源比较显示：仪器随机噪声与 ne 弱方向的联合误差远大于能隙约定，速率假设与 EEDF/拓扑失配则造成不可忽略的系统偏差；残差良好不等于参数正确。
- 本组速率/EEDF 扫描范围为**人为参数化情景敏感性**（非有来源物理概率分布）；未把合成假设分布当作经批准的物理不确定度。

## 7. 图稿清单（15 幅，均有 SVG/PDF/300 dpi PNG 与 SHA-256）

| 图号 | 文件基名 | 内容 |
| --- | --- | --- |
| Fig.1 | `fig01_feasibility_quasineutral` | 外部电子浴库存/准中性分类 |
| Fig.2 | `fig02_resolution_sampling_plane` | 分辨率–采样平面（所需 SNR 着色） |
| Fig.3 | `fig03_resolution_snr` | 分辨率–SNR 关系 |
| Fig.4 | `fig04_observable_information` | 不同谱线/波段/观测表示条件数 |
| Fig.5 | `fig05_objective_surface` | Te–ne 目标函数面与 Δχ² 轮廓 |
| Fig.6 | `fig06_line_sensitivity` | 29 条线 Te/ne 对数灵敏度 |
| Fig.7 | `fig07_profile_likelihood` | Te/ne profile likelihood |
| Fig.8 | `fig08_nuisance_sensitivity` | 干扰参数导致的标准差膨胀 |
| Fig.9 | `fig09_multistart_candidates` | 多起点候选参数对比 |
| Fig.10 | `fig10_model_mismatch_bias` | 单因素失配有符号偏差 |
| Fig.11 | `fig11_reliability_rates` | 门禁接受/精度/false-reliable/拒诊率 |
| Fig.12 | `fig12_coverage_mc` | 局部区间经验覆盖率 vs 名义值 |
| Fig.13 | `fig13_error_quantiles` | 绝对相对误差 5/50/95 分位 |
| Fig.14 | `fig14_robust_inversion_strategies` | ATM-04 策略收敛/精度/可靠性计数 |
| Fig.15 | `fig15_single_factor_forward_matrix` | 单因素正向谱形响应 |

## 8. Result-to-evidence 对照清单

- R01/R07 历史复现与完整性 → `atm03r-runs/d2e3f4a5b6c7/historical_verification.json`、`dataset_integrity.json`；`tests/test_paper01_milestones.py`。
- R02 组/区域/跨模型隔离与噪声种子分组 → `split_protocol_v0p2.json/csv`。
- R03 真值隔离、R04 反演点来源字段 → `truth_isolation_checks.json`、`atm04_inversion_results.csv`、`tests/test_paper01_milestones.py`。
- R05 近零残差门禁审计 → `reliability_zero_residual_audit.json`；R06 准中性 → `quasineutral_consistency.csv`/`quasineutral_summary.json`；R08 有符号偏差 → `signed_bias_audit.csv`。
- ATM-04 稳健反演 → `atm04-runs/d4e5f6a7b8c9/atm04_strategy_summary.csv`、`atm04_inversion_results.csv`；Fig.14。
- ATM-05 系统可辨识性/简并 → `atm05-runs/e5f6a7b8c9d0/objective_surface.npz`、`jacobian_sensitivity.csv`、`profile_likelihood.csv`、`multistart_candidates.csv`、`nuisance_sensitivity.csv`、`observable_comparison.csv`；Figs.4–9。
- ATM-06 仪器限制 → `atm06-runs/a7b8c9d0e1f2/design_grid.csv`、`instrument_information.csv`、`perturbation_sensitivity.csv`；Figs.2–3。
- ATM-07 失配与不确定度 → `atm07-runs/b8c9d0e1f2a3/control_ablation.csv`、`monte_carlo_summary.csv`、`monte_carlo_observations.csv`；Figs.10–13。
- 统一证据索引 → `outputs/paper01-instrument-aware-identifiability/evidence-runs/5678abcd9012/evidence_manifest.json`（含文件 SHA-256、重放命令、失败/被替代运行与恢复检查点）。

## 9. 局限性、失败案例与可恢复检查点

- **算力/代理边界**：ATM-04 采用 29 线辐亮度代理重算全部 26 历史盲测 + 6 新保留工况，尚未完成历史 128 像素仪器逐像素多初值重算；该重算规模约为 26 工况 × 多起点 × 160 求值（每求值约亚秒级），保留可恢复检查点与脚本入口。
- **网格分辨率**：ATM-05 17×17 目标网格在参考噪声下仅 1 格落入 1σ/95% 区域；需对局部区域做自适应加密，当前区域面积比仅作数值尺度记录。
- **模型与噪声边界**：仪器/覆盖率工作的噪声为合成相对高斯/对数正态代理或确定性期望计数；P1-05/P1-06 的真实像素级 EEDF 对照仅 2 例；公开 Ar I 15 态 EEDF 不覆盖 Ar II；未宣称 E4–E6 或真实仪器标定。
- **可靠性与模型不确定性**：残差 gate 对速率失配高误接受、对 ne 弱方向/随机噪声导致参数超差仍高接受（false-reliable 68%–77%）；任何门禁/模型阈值修改需在负责人批准前作为独立科学决策，不在本轮修改。
- **失败/被替代本地运行**：P1-05 80 预算仪器 EEDF 失败目录 `e1f2a3b4c5d6` 保留；ATM-06 首次运行 `f6a7b8c9d0e1` 因 ±0.1 nm 波长偏移下仪器边缘超出未平移源网格失败，已改为按偏移源谱重算并保留失败记录；ATM-04 早期 `b2c3d4e5f6a7` 因密度上限过窄被最终 `d4e5f6a7b8c9` 替代。

## 10. 汇报八问

1. **实际计算了哪些 Ar 问题**：历史 144/26 工况验证；96 aligned 准中性审计；32 工况×4 稳健策略（26 历史盲测 + 6 新保留）；Te-ne 2D 目标/局部灵敏度/profile/多起点/6 干扰参数；3 波段×5 FWHM×5 采样设计（21 代表配置）+ 19 仪器扰动；4 种失配/噪声工况×100 次真实非线性 WLS（400 次反演）。
2. **真实数值结果**：见各节表格（可行域 96 例全为外部电子浴；ATM-04 字典/分阶段历史盲测 25/26 收敛、15/26 参数精度通过、9/26 可靠性接受；ATM-05 条件数 521.69、ne 弱方向、路径/尺度/库存与 ne 相关系数 -0.9998、ne 标准差膨胀 51 倍；ATM-06 条件数 626–856、所需 SNR 45.9–160.4；ATM-07 false-reliable 68%–77%、gate 接受 95%–98%）。
3. **可辨识性退化机制**：可见/近红外归一化与线比观测几乎只约束 Te，ne 被共同幅度缩放抵消；路径/绝对尺度/中性氩库存与 ne 强共线；电离速率倍率与 ne 也强相关；随机噪声下 ne 弱方向导致大幅散布与低覆盖率；局部满秩与残差可靠均不等价于参数准确。
4. **哪些能准确反演/不能**：同模型 Te 可较准确恢复，ne 需要高 SNR 和绝对强度标定；低信号/边界/速率失配工况常阻塞或系统偏置；公开 15 态 EEDF 与对齐 23 态联合失配、纯 EEDF 形状/中性密度失配均被残差拒绝但参数偏置显著。
5. **仪器条件如何限制信息**：像素预算限制高分辨率+高采样；visible 波段信息低于 nir；所需 SNR 因配置而异（46–160）；暗计数和欠采样降低信息，响应倾斜/小波长偏移影响较小但未做真实标定。
6. **数据/模型不确定度造成多少偏差**：ne 偏差/RMSE 远大于 Te；能隙口径影响 1e-6 量级；速率失配 ne 约 2.6%–12.3% 且漏拒诊；EEDF 形状/中性密度失配导致数十到数百个百分点偏差；噪声实现/弱方向使 ne 置信区间覆盖不足、false-reliable 高。
7. **可进入 Paper 1 的结论 vs 研究假设**：可将“局部满秩/残差可靠不保证参数正确”“速率失配漏拒诊”“ne 弱方向与干扰参数简并”“仪器 FWHM/采样/SNR 信息极限”“公开 15 态 EEDF 单因素偏差”作为 E3 数值证据；真实仪器性能、真实物理不确定度概率分布、非 Maxwellian Ar II 速率与 E4–E6 结论仍只是待验证假设，不得表述为已证实。
8. **证据对应**：全部对应本报告本地 run 目录、CSV/NPZ/JSON、15 幅图及 `evidence_manifest.json`；所有大产物保存在本地 `outputs/paper01-instrument-aware-identifiability/`，未入库，未修改冻结契约/生产门禁。
