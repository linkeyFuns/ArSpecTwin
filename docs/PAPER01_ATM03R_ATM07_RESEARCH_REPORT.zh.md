# Paper 1 连续科研开发报告：ATM-03R—ATM-07（独立审查修复与检查点补算版）

本文汇总 Paper 1（Instrument-aware identifiability and diagnostic limits of OES in low-temperature argon plasmas）在 ATM-03R—ATM-07 五个里程碑上的计算证据，以及针对上一轮独立只读审查结论（C1、R1–R11、S1/S2）完成的修复与重算结果。全部产物为合成 E3 理论/数值证据：未宣称 E4–E6、真实放电验证、真实 EEDF 或生产模型批准；未修改生产物理公式、默认速率假设、数值容差或可靠性门禁；冻结文件 `src/arspectwin/spectra/contract_v2.py` 的 Git blob 经 `git rev-parse HEAD:...` 实测保持 `7a450905fba892d1a7f920458a69256384c46160`；`EXP-AR-v1.0.0` 保持 `PAUSED_BLOCKED`，层 D 保持 `BLOCKED`，`m2_eedf` 保持 `unreviewed`。

## 1. 统一证据目录、运行身份与可重放编排

本地统一证据根为 `outputs/paper01-instrument-aware-identifiability/`，不提交 Git。本版报告引用的权威运行身份如下（旧运行与被替代运行全部保留，未覆盖）：

| 里程碑 | 权威 run ID | 关键产物 |
|---|---|---|
| ATM-03R | `f1e2d3c4b5a6` | `dataset_integrity.json`、`split_protocol_v0p2.json`、`noise_realization_splits.csv`、`quasineutral_consistency.csv`、`truth_isolation_checks.json`、`signed_bias_audit.csv` |
| ATM-04 | `a4b5c6d7e8f9` | `atm04_inversion_results.csv`（170 行）、`atm04_strategy_summary.csv`、`multistart_candidates.csv`、`pixel_level_spot_checks.json`（26 例全像素多起点）、`pixel_level_candidates.csv`（78 行） |
| ATM-05 | `a5b6c7d8e9f0` | `objective_surface.npz`/`csv`、`objective_surface_refined.npz`/`csv`（81×81 局部加密）、`profile_likelihood.csv`、`multistart_candidates.csv`、`nuisance_sensitivity.csv`、`observable_comparison.csv`、`jacobian_sensitivity.csv` |
| ATM-06 | `a6c1d2e3f4b5` | `resolution_snr_fisher.csv`（420 行）、`resolution_sampling_phase_snr300.csv`（70 对）、`band_information_at_snr50_r2.csv`、`perturbation_sensitivity.csv`（22 行）、`pixel_inversion_phase_map.csv`（20 行，4 起点×100 预算）、`pixel_inversion_candidates.csv`（80 行） |
| ATM-07 | `f2e3d4c5b6a7` | `monte_carlo_observations.csv`（1000 行）、`monte_carlo_summary.csv`（10 工况）、`control_ablation.csv`（8 行） |
| 图稿 | `f9a0b1c2d3e4` | 15 幅图，每幅含 SVG/PDF/300 dpi PNG 与 SHA-256，`figures_manifest.json` |
| 证据索引 | `b4c5d6e7f8a9` | `evidence_manifest.json`（在修复提交后生成，绑定提交 SHA、脚本 SHA-256 与冻结契约 blob） |

可重放方式（R10 修复）：统一使用编排脚本 `python scripts/replay_paper01_evidence.py`。该脚本为每个里程碑生成全新 UUID 12 位十六进制 run ID（拒绝复用已存在目录），依次实际执行 ATM-03R、04、05、06、07，再把本次新生成的上游 run ID 显式传入 `build_paper01_figures.py` 与 `build_paper01_evidence_index.py`。图稿脚本和证据索引脚本的全部上游 run ID 参数均为必填 CLI 参数，源码内不再硬编码上游 run ID；索引内 `replay_commands` 只记录不带固定 run ID 的编排命令，不会触发 `FileExistsError`。每个里程碑目录含 `config.snapshot.json`、`summary.json` 与产物哈希；失败目录写入 `failure.json` 或保留缺失摘要状态，并在索引 `failed_or_superseded_runs` 中列出原因与 POSIX 相对路径。

## 2. ATM-03R：完整性、分组协议、泄漏、残差与准中性（run `f1e2d3c4b5a6`）

1. **历史数据与文件完整性（R05/R07 修复）**：只读核验历史 ATM-03 完整运行 `5df7a0ef05d8`（144 工况、历史划分 96/22/26、96 组 aligned 128 像素与 48 组公开 15 态观测），记录其 `verification.json` 与源 YAML 配置哈希。重写 `validate_dataset_files`：检查 5 个必需文件存在；核对 `verification.json` 的 `config_sha256` 与 `config.snapshot.json` 内部记录的同源配置哈希一致（而非误把快照文件字节哈希当源配置哈希）；核对外部 `expected_file_hashes`（含 `sample_index.csv`、观测 NPZ、光谱 NPZ、配置与验证 JSON 的 SHA-256）；核对数组形状、无重复 ID，并严格核对 `aligned_sample_ids` 与 `eedf_sample_ids` 与 `sample_index.csv` 非 EEDF/EEDF 行位置顺序完全一致及光谱首轴一致。
2. **真实负例测试**：在 `tempfile.TemporaryDirectory()` 中构造合法微型数据集（先确认合法样例被接受），在目录副本上真实调用同一 `validate_dataset_files` 分别测试缺文件、改观测值哈希失配、错数组轴、错误配置引用哈希，以及补充的 `sample_index.csv` 篡改。最终运行 `all_negative_tests_passed: true`、`observation_and_spectra_hashes_verified: true`、`config_sha256_bound: true`。
3. **新分组协议独立版本 `atm03r-split-v0.2.1`（R07 修复）**：物理同源粗组键为模型族与参数区域组合，0 个组或模型-参数区域跨 split；split 计数为 train 60、validation 20、blind 64。公开 15 态 `public_ar1_15state_eedf` 全部 48 例固定为跨模型保留盲测。同真值不同噪声实现不再硬编码布尔值：显式构造每个样本 `sample_id@seed101` 与 `sample_id@seed102` 的映射表（共 288 行写入 `noise_realization_splits.csv`），由映射实测计算 `same_sample_seeds_kept_together = true` 且 `verified_from_realization_mapping = true`；实测映射确认全部保持同组。历史旧版本 `v0.2.0` 与旧划分目录仅作历史保留并列入被替代清单。
4. **R03/R04 真实管线真值隔离与评价点**：`fit_line_vector` 在拟合入口断言 `observation.source_provenance` 无真值泄漏键；内部构造的 `audited_forward` 作为唯一 predictor 传给 `BoundInferenceProblem`，在每一次前向调用检查输入键集合仅为温度与密度并执行 `assert_truth_isolated`，同时累计 `truth_isolation_forward_calls`（ATM-04 各行实测 24–645 次）。测试 `test_fit_line_vector_rejects_leaky_observation_provenance` 用带泄漏 provenance 的真实 `DiagnosticObservation` 验证抛错。所有结果输出 `identifiability_evaluation_point`、`evaluation_point_origin`（收敛有估计时为 `estimated_solution`，未收敛时为 `initial_point_after_nonconvergence`，ATM-04 中 135 行前者、35 行后者）与 `fit_status`；CSV 中 dict/list 用 `json.dumps` 序列化，单元格可被 `json.loads` 直接解析。ATM-03R 自身的 `truth_isolation_checks.json` 中隐藏真值负例 `truth_leakage_payload_rejected: true`。
5. **R05 残差基准（门禁不改）**：严格零残差可判 `reliable_under_model_assumptions`；浮点近零聚簇/交替符号残差触发 `caution`；结构块残差 `rejected`；200 个随机 iid 样本中 187 reliable、13 caution。这是既有门禁行为的如实记录，不据此修改生产阈值。
6. **R06 准中性逐行假设（R6 修复）**：`quasineutral_audit` 按每行精确的 `(ionization_scale, tbr_mode, tbr_scale)`（`stepwise_ionization_scale = 1.0`）构建并缓存数据集，不再复用粗放的命名映射。重算 96 个 aligned 工况：72 例为外部电子浴准中性失配、24 例外部电子密度高于 Ar 库存、0 例落在 10% 自洽候选域。审查指出曾错配数据集的 `independent_tbr-0000` 已重算为模型准中性密度约 `2.7276e15 m^-3`（与审查独立重算一致）；单测 `test_quasineutral_audit_uses_exact_row_assumptions` 用非预设组合（0.7 / independent / 2.5）与独立直接求解对照一致。
7. **R08 有符号与绝对误差分开**：`signed_bias_audit.csv` 给出 8 个代表性反演的正负号偏差（与绝对误差列分开），报告下文偏差均注明正负号。

## 3. ATM-04：稳健反演策略与正交分类（run `a4b5c6d7e8f9`）

1. **策略与预算口径（R3 修复）**：保留固定单起点 160 预算不可修改对照 `baseline_160`；核心改进策略 `per_start_multistart` 对 4 个确定性初值（ `(2.0, 1e17)`、`(1.25, 3e16)`、`(3.0, 3e17)`、`(2.0, 1e20)` ）分别调用 `fit_line_vector`（各自独立 160 预算），避免 `additional_starts_physical` 共享计数器耗尽后整体 `_blocked` 抹掉已收敛候选的问题；全部候选写入 `multistart_candidates.csv`，仅按**观测目标函数 $\chi^2$**（不使用测试真值）在收敛候选中选优并汇总总评估次数。同时保留 `additional_starts_bundle` 显式标注共享预算 `shared_budget_640_for_4_starts_additional_starts_physical` 作对照。字典引导策略为 25 点字典选初值后 240 预算；分阶段策略标签如实记录 `stage1_60_then_stage2_dictionary_240`（或 `stage1_60_converged`），累计评估次数如实相加。
2. **正交分类与三个计数口径（R2 修复）**：分类标签 `classification` 只表达拟合结果/诊断结局（`budget_exhausted`、`optimizer_failed`、`low_signal`（由观测线强度和阈值判定）、`rank_deficient`、`boundary_solution`、`converged_accurate`、`converged_biased`）；真值模型类型单独放在 `model_regime`（`nominal_matched`、`charge_rate_sensitivity`、`public_eedf_mismatch`），不再混进分类轴。汇总表同时列出 `converged_count`、`parameter_accuracy_pass_count`、`converged_accurate_count` 与 `reliability_accepted_count`：`parameter_accuracy_pass` 定义为收敛、局部满秩且相对误差不超过 5%（ $T_{\mathrm{e}}$ ）与 10%（ $n_{\mathrm{e}}$ ）；`converged_accurate` 分类还要求不处于边界或低信号分支，因此边界精确恢复计入 `parameter_accuracy_pass` 但归入 `boundary_solution`，表内两列不再矛盾。
3. **观测与新保留划分（R4 部分闭环）**：全部策略工况改为 1% 相对对数正态含噪观测（确定性 SHA-256 派生种子，记录 `observation_noise_mode` 与种子逻辑），拟合输入不含真值标签。新追加保留工况不再硬编码 blind：生成 32 个新候选参数点，经 `build_split_protocol`（`atm03r-split-v0.2.1`、种子 20261223）分配 split，取实际判为 `blind` 的 8 个新保留工况（`protocol_blind`）。历史 26 盲测包含 8 个同模型名义工况、9 个速率独立 TBR 敏感工况与 9 个公开 EEDF 异模型工况。
4. **实测结果（历史 26 盲测，含异模型失配真值）**：固定 160 基线收敛 18/26（69.2%）、参数精度通过 9/26、可靠性门禁接受 10/26；逐起点独立多起点收敛 **25/26（96.2%）**、预算耗尽仅 1/26，参数精度通过 11/26、`converged_accurate` 10/26、可靠性门禁接受 **14/26**。可靠性接受数（14）高于参数精度通过数（11），直接给出“残差/门禁接受但参数偏差超容差”的实例。8 个历史同模型名义工况的逐起点多起点：7/8 收敛（87.5%，低于 90% 期望目标）、参数精度通过 6/8、`converged_accurate` 5/8。新协议 8 个盲测工况：基线收敛 7/8、精度通过 2/8；逐起点多起点收敛 8/8、精度通过 3/8、可靠性接受 8/8。
5. **128 像素真实观测全 26 盲测多起点补算（检查点已补算）**：直接读取历史 ATM-03 `instrument_observations.npz` 中的真实 128 像素采样计数 `sampled_counts_seed101`（17 个 aligned 案例含 8 同模型与 9 速率敏感，另 9 个公开 EEDF 案例），方差按历史期望计数 + 1.0 构造，以标称对齐模型（ne 适用域至 `1e22`、Te 至 `4.5 eV`）调用既有 `solve_coupled_cr_inversion` 逐起点独立运行 3 个确定性初值（ `(2.0, 1e17)`、`(1.25, 3e16)`、`(3.0, 3e17)`，每起点 160 预算），仅按观测 $\chi^2$ 选优，全部 78 个候选写入 `pixel_level_candidates.csv`。结果：26 例中 **17 例收敛**（65.4%）、**参数精度通过 4/26**、**可靠性门禁接受 7/26**；`full_pixel_recompute_completed: true`、`remaining_full_pixel_cases: 0`。分层结果：同模型核心 8 例收敛 **5/8（62.5%，仍低于 90% 目标）**、精度通过 3/8、可靠接受 2/8（样本 `0023`、`0036` 准确且可靠；`0000` 在 Te=1.0 边界收敛但 ne 误差 -90% 被拒；`0005` 精度通过但被拒诊；`0017`/`0020`/`0024` 三起点共 480 评估耗尽阻塞）；速率敏感 9 例收敛 5/9、精度通过 1/9（`0045`）、可靠接受 5/9（其中 4 例可靠接受但误差超容差，如 Te +38% / ne -75%）；公开 EEDF 9 例收敛 7/9 但 **可靠接受 0/9**（参数偏差达边界或超 10⁴ 倍，被拒诊；其中 2 例预算耗尽）。proxy 170 行结果除 `elapsed_s` 计时列外与旧运行完全一致；历史第二份噪声实现 seed 102 未纳入本次像素补算，保留为后续可选扩展。

## 4. ATM-05：系统可辨识性与干扰参数（run `a5b6c7d8e9f0`，S1 澄清与局部加密）

ATM-05 运行 `a5b6c7d8e9f0` 在 `a1b2c3d4e5f6` 基础上新增局部加密网格（81×81，Te 1.5–2.7 eV、ne 1e16–3e17 m^-3 全拟合域，固定噪声种子不变）；全局 17×17 与 profile 等 CSV 与旧 run **逐字节一致**，直接验证确定性可重放性；报告补充口径说明并修正图 5/8：

- 局部 Jacobian/SVD/Fisher（参考点 2.0 eV、 `1e17 m^-3` ）：秩 2，条件数 521.69；局部 Fisher 相对标准差约 10.96%（ $T_{\mathrm{e}}$ ）与 72.11%（ $n_{\mathrm{e}}$ ），相关系数 **-0.99992**，最弱方向 `[-0.150, 0.989]` 几乎由 $n_{\mathrm{e}}$ 主导。这一局部强退化直接解释了第 6 节中带噪反演 $n_{\mathrm{e}}$ 方差与超容差比例偏高、而 $T_{\mathrm{e}}$ 偏差均值小的现象。
- 17×17 粗目标网格上，落入局部 1σ / 95% $\Delta\chi^2$ 阈值的网格点数均只有 1 个（最小网格节点偏离参考点，位于 $\log_{10} n_{\mathrm{e}} \approx 17.2$ 的暗色单格），网格估算置信面积与局部椭圆面积比分别约 8.43 与 2.19。**局部加密检查点已补算**：81×81 加密网格（Te 1.5–2.7 eV、ne 1e16–3e17 m^-3，格面积约 `4.23e-4` log²）下，1σ 阈值网格点数由 1 增至 **16**、面积比由 8.43 降至 **2.11**；95% 阈值点数由 1 增至 **38**、面积比由 2.19 降至 **1.31**；两阈值均无网格边界截断点（ `boundary_masked_point_count = 0` ），95% 椭圆完全落在加密盒内。比值仍略大于 1 源于按整格计数造成的离散高估（边界格整格计入），但已从“单格不可分辨”改善到可统计的多格区域。图 5 仍用全局 17×17 `viridis` 面并分开标注参考点与粗网格最小节点；连续拟合极小在参考附近（多起点 `start_ref` 解与目标面连续 profile 极小接近）。
- Profile likelihood 给出单参数剖面 $\Delta\chi^2$ （图 7 用非负纵轴 $\log_{10}(1+\Delta\chi^2)$ 展示）；6 个多起点初值（S1–S6）均收敛到同一盆地（图 9 展示各自评估次数 33–185 次与 log 参数空间移动距离 0.002–1.68，不再用微尺度坐标散点制造多候选假象）。
- 干扰参数口径（S1）：6 个干扰参数是**逐一单独加入**的边际化灵敏度，不是联合同时扰动结果。`path_length` 与 `absolute_scale` 在线性振幅代理模型中产生**同一列**，图 8 合并为 `path length (= abs. scale)` 一项展示并在图注说明（两者均使 $n_{\mathrm{e}}$ 标准差膨胀约 51 倍、条件数约 `3.78e4`）；`neutral_argon_inventory` 实际扰动的是模型输入 `total_argon_m3`（总 Ar 粒子库存/密度参数，不是狭义已分离的中性基态数密度），图 8 标签改为 `total Ar inventory` 并在此说明；`background_offset` 为加性线性背景偏置，边际化膨胀较小。`ionization_rate_scale` 使 $n_{\mathrm{e}}$ 标准差膨胀约 25.9 倍，`response_tilt` 约 1.65 倍。观测形式比较中 `absolute_log_intensity` 条件数（全 29 线约 524.7，700–950 nm 子集 23 线约 691.5）高于归一化与参考线比值形式（约 231–367）。

## 5. ATM-06：物理 Poisson+读出 Fisher、真实 SNR 扫描与相图（run `a6c1d2e3f4b5`）

1. **C1 修复：Fisher 统计模型与 6 档 SNR 真实进入计算**：
 - Fisher 权重改为行除以观测标准差 $\sqrt{V_i}$ ，其中方差为信号均值 + 暗计数均值 + 读出标准差平方（ $V_i = \lambda_{\mathrm{sig},i} + d_i + \sigma_{\mathrm{read}}^2$ ），雅可比取对数参数（ $\ln T_{\mathrm{e}}$ 、 $\ln n_{\mathrm{e}}$ ）导数；因此 Fisher 输出的参数标准差直接是对应参数的相对标准差，不再用错误的 `J / counts` 或除以常数 300。所有 $n_{\mathrm{e}} > \mathrm{full\_well}$ 的饱和像素从 Fisher 矩阵中显式剔除并记录 `saturated_pixel_count`、`valid_unsaturated_pixel_count`。
 - 目标峰值 SNR 记为 $T$ ：求解单像素峰值信号速率 $s_{\mathrm{p}}$ 对应的曝光时间 $t$ ，满足 $s_{\mathrm{p}}^2 t^2 = T^2((s_{\mathrm{p}}+r_{\mathrm{dark}})t + \sigma_{\mathrm{read}}^2)$ （ $r_{\mathrm{dark}}$ 为暗计数速率）。6 档 SNR（5、10、20、50、100、300）全部逐格真实计算并写出 `exposure_s_for_target_snr` 与 `exposure_days_for_target_snr`。
2. **网格与相图覆盖（R1 修复）**：FWHM 为 0.05/0.15/0.5/1/2 nm，每 FWHM 像素采样为 0.5/1/2/4/8。三个波段改为角色明确的标签：两个互不重叠的子波段 `650-950 nm` 与 `300-650 nm`（图 2 标题带 nm），另保留 `300-950 nm full reference` 作为全参考对比（在 CSV 中明确标注 full reference）。每个可行 `(FWHM, sampling)` 对计算全部 6 档 SNR：75 个设计行中 70 对满足 32768 像素预算（`design_grid.csv` 标出 5 对超预算格），共 420 行 SNR 扫描。全部 380 个无饱和像素行达到的峰值 SNR 与目标 SNR 最大偏差为 `5.68e-14`；其余 **40 行**在暗噪声受限的大曝光下触发部分或全部满阱饱和，被显式计入饱和/暗受限统计而不崩溃（`poisson_readout_fisher_metrics` 对有效像素 < 2 返回 `rank=0`、标准差留空而非抛异常）。420 行中有 **144 行**所需曝光超过 0.1 天（2.4 小时）——窄 FWHM 下 300–650 nm 信号速率极低（约 `3.7e-4 counts/s`）而暗速率 `0.2 counts/s` 占优，会推导出数十天乃至更长的不切实际曝光并伴随暗计数饱和，这是真实的仪器/暗噪声物理极限。
3. **6 档 SNR 曲线实例（`650-950 nm`，FWHM 0.5 nm、2 像素/FWHM）**：目标 SNR 从 5、10、20、50、100 到 300，对应曝光从 0.0901 s、0.3605 s、1.4419 s、9.0118 s、36.047 s 到 324.425 s，局部 $T_{\mathrm{e}}$ 相对 CRLB 标准差从 0.543、0.272、0.136、0.054、0.027 降到 0.0091， $n_{\mathrm{e}}$ 从 3.580、1.790、0.895、0.358、0.179 降到 0.0597；相关系数稳定在 -0.99993（强简并弱方向为 $n_{\mathrm{e}}$ ）。图 3 直接画出 6 个 SNR 档位的实测 CRLB 曲线。
4. **扰动结果（`perturbation_sensitivity.csv`，22 行，全部带显式参数列）**：曝光 0.1/1/10/100 s 下 $T_{\mathrm{e}}$ CRLB 相对标准差分别为 0.516 / 0.163 / 0.0516 / 0.0163（呈物理 $\sqrt{10}$ 比例缩放）；暗计数率 0.2→20 counts/s 使 $T_{\mathrm{e}}$ 标准差由 0.163 增至 0.178、暗噪声占优像素比例从 84.8% 升至 94.8%；读出噪声 0→50 counts 使 $T_{\mathrm{e}}$ 标准差由 0.163 大幅升至 0.691（ $n_{\mathrm{e}}$ 由 1.07 升至 4.55），表明短曝光弱连续谱下读出噪声是主导退化源；满阱降至 `1e2` counts 时 **23 个峰值像素饱和**，有效像素剔除后 $T_{\mathrm{e}}$ 标准差由 0.163 翻倍至 0.316（而旧版满阱 `1e6` 在峰值约 278 counts 下永不饱和的问题已用 `1e2` 档位消除）；波长偏移 ±0.1 nm 与响应倾斜 ±0.2 的局部 Fisher 变化较小（ $T_{\mathrm{e}}$ 标准差在 0.162–0.165 范围），如实记录而不夸大效应。
5. **真实统一栈像素级反演误差与失败/拒绝区域（20 点 × 4 起点×100 预算补算）**：在 `pixel_inversion_phase_map.csv` 中对 4×3 的 $T_{\mathrm{e}}$ – $n_{\mathrm{e}}$ 网格（ $T_{\mathrm{e}} \in \{1.5,2.0,2.5,3.0\}\ \mathrm{eV}$ ， $n_{\mathrm{e}} \in \{3\times10^{16},10^{17},3\times10^{17}\}\ \mathrm{m}^{-3}$ ）外加 8 组选定分辨率/采样/SNR 仪器条件，调用 `solve_inference_problem`（WLS、Poisson + 2 counts 读出噪声采样、满阱饱和掩码）逐点运行 **4 个确定性初值**（ `(2.0, 1e17)`、`(1.25, 3e16)`、`(3.0, 3e17)`、`(2.0, 1e19)`，每起点 100 评估预算），仅按观测 $\chi^2$ 选优并保留全部 80 个候选于 `pixel_inversion_candidates.csv`。与旧版固定初值 60 预算（3/20 收敛、1/20 可靠接受、2/20 精度通过）相比，补算后 **14/20 收敛（70%）**、**8/20 可靠接受**、**7/20 精度通过**；6 例仍预算耗尽阻塞且全部被正确拒诊。分区域看：12 个 Te-ne 网格点 10 收敛、6 精度通过、6 可靠接受（阻塞为 `Te=2.5/3.0 eV, ne=3e16 m^-3` 低密度低 Te 区）；8 个仪器条件仅 4 收敛，其中 2 例可靠接受但参数超容差（如 `FWHM 1 nm, ratio 2, SNR 10` 的 $n_{\mathrm{e}}$ 偏差 +212%、`FWHM 2 nm, ratio 1, SNR 50` 的 $n_{\mathrm{e}}$ 偏差 -55% 仍判 reliable），1 例 `FWHM 0.15 nm, ratio 1, SNR 10` 收敛至 $T_{\mathrm{e}}$ +125% 被拒诊。与局部 CRLB 对照：**局部 Fisher 满秩仍不能保证多起点有限预算像素反演收敛，也不能保证残差可靠性与参数精度一致**（8 例可靠接受中 4 例参数超容差）。该地图仍是 20 个实际计算点（12 Te-ne 网格 + 8 仪器条件），其余像素点未插值伪造，进一步加密网格列为可选扩展。

## 6. ATM-07：单因素失配、E 组独立速率与 MCSE（run `f2e3d4c5b6a7`）

1. **精度阈值与门禁口径写入定义（R9 修复）**：参数精度判据为收敛且相对误差同时满足 $|\Delta T_{\mathrm{e}}|/T_{\mathrm{e,truth}} \le 10\%$ （容差 `ACC_TE = 0.10`）与 $|\Delta n_{\mathrm{e}}|/n_{\mathrm{e,truth}} \le 25\%$ （ `ACC_NE = 0.25` ）。门禁接受率 `gate_accept_rate` 定义为收敛、局部满秩、残差判定 `reliable_under_model_assumptions` 且参数非空的联合比例；非接受率 `1 - gate_accept_rate` 包含三类来源并分别报告：`reject_verdict_rate`（`rejected_unreliable_diagnostic`）、`caution_rate`（`caution_elevated_residuals`，既不判 rejected 也不进入 gate accept）以及未收敛/秩亏阻塞造成的差额，三者相加关系在 `summary.json` 的 `false_reliable_definitions` 中显式写明。10 个工况（10 次确定性 + 10×100 = 1000 次带噪真实非线性 WLS 拟合）中，`accuracy_pass` 在代码中显式要求 `fit_status == converged` 且 `is_locally_full_rank` 且满足两项误差容差；本批 1000 次拟合实测全部收敛且全部局部满秩（`local_full_rank` 全部为 true），因此 `verdict_reliable_rate` 与 `gate_accept_rate` 逐行实测相等，两者在代码中仍分开定义，以便在非收敛或秩亏样本出现时区分（`reject_verdict_rate` 与 `caution_rate` 及其 MCSE 均入表）。
2. **联合与条件虚假可靠率分开**：`false_reliable_joint_rate` = $P(\text{gate accept} \cap \neg\text{accuracy})$ ；`false_reliable_conditional_rate` = $P(\neg\text{accuracy}\mid\text{gate accept})$ ，由联合率除以 gate 接受率得到并附条件样本数上的二项 MCSE。模型失配的 `model_mismatch_gate_accept_rate`（门禁是否接受了失配模型的拟合残差）与超容差且被接受的联合率分开报告。
3. **完整 MCSE 覆盖**：对每工况计算有符号偏差均值的标准误（ $\mathrm{std}/\sqrt{n}$ ）、RMSE 的 delta 法标准误、1σ 与 95% 覆盖率比例标准误（注明区间有效样本数 `interval_valid_count`，覆盖率分母为有局部 Fisher 区间的抽样数），以及 reject、caution、gate accept、accuracy、联合与条件虚假可靠率的二项比例 MCSE。结果（100 draws/工况，5% 对数正态线噪声）：

| 工况（编码对应图 11–13） | 有符号偏差 $T_{\mathrm{e}}$ ± MCSE | 有符号偏差 $n_{\mathrm{e}}$ ± MCSE | gate 接受率 | 精度通过率 | 联合虚假可靠率 | 条件虚假可靠率 |
|---|---|---|---|---|---|---|
| C1 名义（2.0 eV, `1e17`） | -0.19% ± 1.26% | +42.43% ± 10.98% | 95% | 29% | 68% | 71.6% |
| C2 名义低密度（1.35 eV, `1.5e16`） | +0.83% ± 0.78% | +43.24% ± 11.22% | 96% | 26% | 72% | 75.0% |
| C3 激发倍率 ×3（单因素） | +3.02% ± 1.43% | +223.59% ± 25.83% | 99% | 0% | 99% | 100.0% |
| C4 逐级激发倍率 ×3（单因素） | -0.23% ± 1.19% | +74.48% ± 18.01% | 85% | 44% | 48% | 56.5% |
| C5 混合倍率 ×3（单因素） | +2.69% ± 1.38% | +5.49% ± 9.18% | 91% | 27% | 67% | 73.6% |
| C6 电离倍率 ×3（单独电离，单因素） | +0.13% ± 1.35% | +36.38% ± 11.57% | 97% | 28% | 72% | 74.2% |
| C7 辐射复合 `rr_scale` ×3（单因素） | +2.10% ± 1.25% | +26.19% ± 9.53% | 96% | 29% | 68% | 70.8% |
| C8 独立 TBR `tbr_scale` ×10（单因素） | +1.28% ± 1.15% | +26.84% ± 11.78% | 97% | 27% | 70% | 72.2% |
| C9 复合 `rate_high`（ion=3、step_ion=3、indep tbr=10） | +0.77% ± 1.33% | +29.13% ± 12.69% | 99% | 18% | 81% | 81.8% |
| C10 电离倍率 ×0.3（单因素） | +0.28% ± 1.35% | +48.96% ± 12.74% | 97% | 28% | 71% | 73.2% |

 解读：几乎所有单因素 $T_{\mathrm{e}}$ 平均偏差都与 0 在约 1–2.2 倍 MCSE 内相容（统计上不显著）；但 $n_{\mathrm{e}}$ 偏差量级大且非线性，例如 C3 单独激发倍率 ×3 使带噪反演平均 $n_{\mathrm{e}}$ 偏差达 +223.6% ± 25.8%，却仍有 99% 观测被残差门禁接受（条件虚假可靠率 100%）。局部 CRLB（第 4 节 $n_{\mathrm{e}}$ 标准差约 72%）与 ATM-05 强相关简并共同解释了为何名义工况在 25% $n_{\mathrm{e}}$ 精度阈值下也只有约 29% 通过率——**残差可靠性门禁与参数精度在本模型/噪声设置下高度解耦**，不能用 gate accept 替代参数精度保证。
4. **E 组速率因素真正单因素化与复合对照**：第 6.3 节表内已将电离（C6）、激发（C3）、逐级激发（C4）、混合（C5）、辐射复合 `rr_scale`（C7）、独立模式 `tbr_scale`（C8）各自单独扫描，与复合 `rate_high`（C9）分开对照；复合 `rate_high` 不是任何单因素速率倍率的外推等价物。C1/C2 为同模型不同状态点参考，非失配工况（`is_model_mismatch_scenario = false`）。
5. **确定性代理与带噪 MC 均值符号差异（R9 重点解释）**：名义工况无噪确定性拟合 $n_{\mathrm{e}}$ 偏差约为 0（ `9.6e-16` ，精确恢复），而 100 次含噪拟合的 $n_{\mathrm{e}}$ 均值偏差为 **+42.43% ± 10.98%**（约 3.9 MCSE 显著偏离 0）；复合 `rate_high` 无噪确定性偏差为 **-12.27%**，而带噪 MC 均值偏差为 **+29.13% ± 12.69%**，二者之差约 41.4 个百分点（约 3.3 MCSE），且 `deterministic_te_bias_within_mc_mean_95ci` 等字段在汇总中逐行给出确定性值与 MC 均值 95% 区间相容性标记。物理解释是：WLS 的方差权重按**含噪观测值**构造（ $\sigma_i = \sigma_{\mathrm{rel}} I_{\mathrm{obs},i}$ ），噪声实现同时改变相对权重与高度相关的弱方向位置，加之 $n_{\mathrm{e}}$ 分布右偏长尾（RMSE 大于偏差均值），使单次确定性零噪声解不等于带噪 WLS 估计量的期望；这也是必须报告 MCSE 与分位数（图 13 的 5–95% 跨度）而不能只报单点无噪偏差的原因。
6. **控制表 D/A/B 口径与正负号（R9 补充）**：`control_ablation.csv`（8 行，来自历史 P1-03/P1-06 确定性期望拟合，CSV 明确标注 `provenance_note` 非本轮新抽样）中，能隙 `nominal_threshold` 对照的有符号偏差为 **-1.61e-6**（ $T_{\mathrm{e}}$ ）与 +7.77e-6（ $n_{\mathrm{e}}$ ）（极小）；Druyvesteyn 形状失配的有符号 $T_{\mathrm{e}}$ 偏差明确为 **-40.0%**（负号未丢，对应拟合触及下边界 `1.2 eV`）， $n_{\mathrm{e}}$ 偏差为 **-82.75%**，均被拒诊；bi-Maxwellian 为 $T_{\mathrm{e}}$ **+50.0%**（边界）、 $n_{\mathrm{e}}$ -9.22%，亦被拒诊。A（EEDF 形状）与 D 行来源为 P1-03 确定性代理结果而非本轮新 MC；B（15/23 态与仪器组合）行来自 P1-06 `instrument_public15_*` 组合算例，是“拓扑 + EEDF + 仪器”联合对照而非纯拓扑替换，报告不再把它称为纯拓扑隔离。跨 EEDF 比较只使用公开 Ar I 15 态拓扑内部声明域，未将 Ar II Maxwellian 速率外推到任意 EEDF。人为速率倍率扫描明确是合成参数化情景，不是有来源的截面/速率不确定度分布。

## 7. 图稿规范与目视检查（run `f9a0b1c2d3e4`，R11 修复）

- 版式：全部 15 幅图固定画布宽度 150.0 mm，保存时不再使用 `bbox_inches="tight"`（避免改变物理宽度），改用显式 `subplots_adjust` 与图外图例布局。`figures_manifest.json` 自动记录每幅 PDF MediaBox 实测宽度（15 幅实测均为 **150.0 mm**）、PNG 像素尺寸与全部 SVG/PDF/PNG 的 SHA-256，并记录 `text_artists_inside_canvas_count`（保存前在 matplotlib 渲染器上逐个核对所有视图内可见文字对象的包围盒完全落在画布内，排除视图外不绘制刻度；该守卫配有单测负例 `test_figure_save_rejects_text_outside_150mm_canvas`）。
- 字体与排印：英文/数字标签 Arial（9 pt 轴标签、8 pt 刻度与图例），数学字体设置 `mathtext.fontset = "custom"` 并指定 `Times New Roman` 正体/斜体/粗体；PDF 实测嵌入 `TimesNewRomanPSMT` / `TimesNewRomanPS-ItalicMT`（含数学的图）且无 `STIXGeneral`，SVG 文字保持可编辑。量符号斜体（ $T_{\mathrm{e}}$ 、 $n_{\mathrm{e}}$ ）、下标 e 与单位正体，无裸 `Te`/`ne` 图例或机器波段名；字号仅使用 9 pt 与 8 pt（数学上下标按比例缩放）。
- 各图要点与目视核对：已先生成 15 幅图并通过 Read 查看 PNG 成品与 3×5 总览图，首轮发现的问题（图 5 等高线不可见、图 9 人为下限导致柱消失、图 10 复合柱颜色映射偏移、图 14 横轴标签粘连、图 15 首标签裁切）首轮修正后，第二轮独立只读复审又发现报告精度列转录误差与图 2 色标标签越界；随后引入保存前画布文字包围盒断言（又自动检出图 1 外刻度与图 10 纵轴标签边距问题并一并修复），最终生成 `f8e9f0a1b2c3`（随后检查点补算后同一绘图输入重新生成 `f9a0b1c2d3e4`，15 幅 PNG 与 `f8e9f0a1b2c3` **逐字节一致**，图 2 色标标签置于色标下方居中、色标与右热图右界留足间距、底纹含义有图内图例），并再次用 Read 查看图 2 原图与 15 图总览确认无裁切、无重叠后目视复核通过。图 2 为两个非重叠子波段的完整 5×5 相图（刻度精确对应 0.5/1/2/4/8 与 FWHM 数值，超像素预算与暗受限/秩亏格分别用不同底纹表示，不用插值伪造缺失格）；图 5 用 `viridis` 明确方向并区分参考星标与粗网格最小菱形；图 7 非负纵轴 $\log_{10}(1+\Delta\chi^2)$ ，图例只写 $\Delta\chi^2=1$ 等规范式；图 10 分开画线性有符号偏差柱状 + ±1.96 MCSE 误差棒与无噪确定性菱形；图 11–13 用 C1–C10 编码并在图注给出完整工况映射。

## 8. Result-to-evidence 对照清单

`evidence_manifest.json` 为每个权威运行记录 `config.snapshot.json` 与全部关键 CSV/NPZ/JSON 的仓库相对 POSIX 路径、字节数与 SHA-256，并记录 `verification_status = verified_against_manifest_sha256`（区分“哈希核验”与“重新模拟”，不再把仅核验的历史数据标成 `reproduced`）。清单额外包含 `git_commit_at_index_build`（修复提交 SHA）、每个代码脚本的 SHA-256 与 HEAD blob、实测冻结契约 blob 与全部 25+ 个失败/被替代运行的原因。主要结论对应关系：

| 结论 | 证据位置 |
|---|---|
| 历史 144/26 产物哈希与配置引用核验、真实篡改/缺失/坏轴/ID 顺序负例 | ATM-03R `dataset_integrity.json`、`tests/test_paper01_milestones.py` |
| v0.2.1 分组隔离与实测噪声种子映射 | ATM-03R `split_protocol_v0p2.json`、`noise_realization_splits.csv` |
| 逐行准中性重算（外部电子浴主导） | ATM-03R `quasineutral_consistency.csv`、`quasineutral_summary.json` |
| 多起点策略提升收敛但参数精度仍远低于收敛率；128 像素真实观测 26 盲测补算（17/26 收敛、核心 5/8、精度 4/26、可靠接受 7/26） | ATM-04 `atm04_strategy_summary.csv`、`pixel_level_spot_checks.json`、`pixel_level_candidates.csv`、图 14 |
| 局部 CRLB 强简并（相关系数 -0.99992）与窄置信谷、81×81 加密后 1σ/95% 面积比降至 2.11/1.31、干扰参数同列关系 | ATM-05 `summary.json`、`objective_surface_refined.npz`/`csv`、`nuisance_sensitivity.csv`、图 5、图 8 |
| 物理方差 Fisher、真实 6 档 SNR 目标达成（误差 ≤5.7e-14）、暗受限/满阱饱和剔除与 4 起点像素级反演（14/20 收敛、8 可靠接受、7 精度通过） | ATM-06 `resolution_snr_fisher.csv`、`perturbation_sensitivity.csv`、`pixel_inversion_phase_map.csv`、`pixel_inversion_candidates.csv`、图 2、图 3 |
| 残差门禁接受与参数精度解耦、E 单因素速率偏差、条件/联合虚假可靠率与 MCSE | ATM-07 `monte_carlo_summary.csv`、图 10–13 |

## 9. 局限性、未完成项与可恢复检查点

1. **ATM-04 像素级结果仍受限且核心收敛未达 90%**：已用历史真实 128 像素 `sampled_counts_seed101` 完成全部 26 盲测 3 起点×160 补算（proxy 170 行不变），但像素级同模型核心收敛仅 5/8（62.5%，低于 90% 目标），全 26 例收敛 17/26、精度通过 4/26、可靠接受 7/26；历史第二噪声实现 seed 102 未纳入；公开 EEDF 9 例无一可靠接受。
2. **ATM-06 局部 Fisher 与 20 点像素地图的分工**：420 行分辨率–采样–SNR 图是局部 Cramer–Rao 线性化界（对未饱和像素），不是全局非线性置信域；多起点×100 预算后像素级反演地图仍只覆盖 20 个实际计算点（12 Te-ne 网格 + 8 仪器条件，14 收敛、8 可靠接受、7 精度通过），其中 4 例可靠接受但参数超容差，其余网格未插值伪造；进一步扩展（更多像素点、更高预算、仪器级起点）列为可选扩展点。
3. **ATM-05 加密网格的离散与局部近似局限**：81×81 加密后 1σ/95% 网格面积与局部椭圆比分别降至 2.11 / 1.31，无边界截断；比值仍大于 1 来自整格计数对边界格的整格高估，且仅针对单一参考噪声实例与局部高斯近似，非全局非高斯置信域严格积分。
4. **代理模型与适用域边界**：29 线积分辐亮度代理与 128 像素光谱模型都基于对齐 23 态理论参数化假设（E3，`origin = synthetic`），公开 15 态 EEDF 仅在其声明 Ar I 域内比较；没有真实仪器标定数据（E4）或真实放电验证（E5/E6）。速率扫描倍率（0.3×、3×、10× 等）是人为情景而非有来源物理不确定度。
5. **小信号标签阈值与 MC 样本量**：ATM-04 的 `low_signal` 使用固定观测线强度和阈值（`5e-5`），本轮历史盲测中触发 1 例；ATM-07 每工况 100 次抽样的比例 MCSE 在 0.03–0.05 量级，条件虚假可靠率在 gate accept 很高时接近 1 但区间宽，报告同时给出条件分母与 MCSE，不把 100% 条件比例当作精确真值。

## 10. 科研汇报八问（最终回答）

1. **相对上一版基线新增了什么关键科研结论？**
 多起点策略能大幅缓解收敛失败（29 线代理历史盲测收敛 18/26→25/26，协议新盲测 8/8；真实 128 像素 26 盲测 3 起点×160 补算收敛 17/26、核心 5/8），但**收敛率、残差门禁可靠率与参数精度是三个高度不同的量**：ATM-07 中名义工况 gate 接受率 95%，同时只有 29% 达到 $T_{\mathrm{e}}$ 10% / $n_{\mathrm{e}}$ 25% 精度容差，联合虚假可靠率 68%（条件率 71.6%）；128 像素补算中可靠接受 7 例也仅 4 例精度通过（且 EEDF 异模型 0/9 可靠接受），ATM-06 多起点像素反演中 8 例可靠接受有 4 例参数超容差。这比单报收敛率更能支撑 Paper 1 “diagnostic limits” 主线。
2. **误差主要来自哪里，各自贡献有多大？**
 参数层面主要来自 $T_{\mathrm{e}}$ – $n_{\mathrm{e}}$ 强简并弱方向（相关系数约 -0.9999，局部 Fisher $n_{\mathrm{e}}$ 相对标准差约 72%，最弱方向约 99% 权重在 $n_{\mathrm{e}}$ ），以及干扰参数耦合（总 Ar 库存/光程尺度可使 $n_{\mathrm{e}}$ 标准差膨胀约 51 倍，电离速率倍率约 26 倍）。模型失配层面，单独激发倍率 ×3 造成最大 $n_{\mathrm{e}}$ 偏差（MC 均值 +223.6% ± 25.8%），单独 TBR/混合/复合倍率造成约 5%–36% 平均 $n_{\mathrm{e}}$ 偏移（叠加 10%–13% MCSE 的宽散布）。
3. **为什么无噪偏差和带噪平均偏差符号会相反？**
 拟合权重依赖含噪观测（ $\sigma_i \propto I_{\mathrm{obs},i}$ ），噪声抽样改变有效权重并激发非线性/长尾参数盆地；因此确定性零噪声点（例如复合速率偏差 -12.27%）不是带噪 WLS 分布的均值（+29.13% ± 12.69%）。本轮把无噪对照值、均值、MCSE 与 5/50/95 分位数一起报告，避免了单点误导。
4. **多起点应怎样实现才可靠？**
 在本反演栈中，`additional_starts_physical` 共享总评估计数器，某一阶段耗尽预算会阻塞整体返回；更稳健的是**逐起点独立预算运行 + 保留全部候选 + 仅按观测 $\chi^2$ 选优**（`per_start_multistart`），且候选选择绝不读取真值。共享预算 640 的 bundle 对照实测收敛率（20/26）低于逐起点独立 160×4（25/26）。
5. **仪器分辨率、采样和 SNR 的瓶颈在哪里？**
 强 Ar I 线所在 `650-950 nm` 波段信息密度高；窄 FWHM（0.05 nm）配合高采样比易超像素预算或在短曝光下受暗/读出噪声限制。提高曝光按泊松规律（约 $\sqrt{t}$ ）降低 CRLB，但窄波段低信号区需要极长曝光才能抵消暗计数散粒噪声并受满阱饱和截断（满阱 100 counts 使峰值 23 像素丢失、CRLB 标准差翻倍）；读出噪声增至 50 counts 时短曝光 CRLB 恶化约 4 倍。
6. **局部 Fisher / CRLB 能不能替代实际非线性反演验证？**
 不能。ATM-06 固定初值 60 预算下 17/20 超预算未收敛；增至 4 起点×100 预算后 14/20 收敛、8/20 可靠接受、7/20 精度通过，剩余 6 例阻塞全部被正确拒诊，但收敛/可靠接受中仍存在参数大幅超容差案例（如 $n_{\mathrm{e}}$ 偏差 +212% 仍判 reliable）。局部 CRLB 只给出信息下界，实际诊断能力必须同时验证非线性收敛域、预算/初值敏感性与可靠性门禁表现。
7. **准中性与外部电子浴审计说明了什么？**
 96 个 aligned 工况中 72 个为外部电子浴准中性失配、24 个电子密度超过 Ar 总库存，没有 10% 以内的自洽准中性候选。因此这些合成工况应明确标注为“外部电子浴驱动”而非自洽中性等离子体平衡态；EEDF 形状比较仅在公开 Ar I 15 态声明域内进行，未向任意 Ar II EEDF 外推。
8. **距离 Paper 1 投稿或合并还有什么未闭环风险？**
 三项原显式算力检查点已补算：ATM-04 历史 26 盲测 128 像素真实采样 3 起点×160 重算完成、ATM-05 81×81 局部加密网格完成、ATM-06 像素反演升至 4 起点×100 预算并保留 80 候选。仍存在的风险是所有速率扫描为合成人为情景、缺乏有来源截面/速率不确定度与 E4 标定数据；像素级核心收敛 5/8（62.5%）仍低于 90% 目标，历史第二噪声实现 seed 102 未纳入像素补算；ATM-06 像素地图仍为 20 个实际点；完整 `replay_paper01_evidence.py` 未从头一次性串跑（各子步独立实跑并验证新文件）。冻结契约与生产门禁未变，本地分支未推送；推送/合并前需负责人授权并做最终固定提交独立只读审查。
