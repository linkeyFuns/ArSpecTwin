# 2026-12-02 光子能量约定审计 / Photon-energy convention audit

旧M1/CR入口新增可选能级差约定，默认旧约定逐位不变；NIST 24线旧约定偏高2.742–2.760×10⁻⁴，换算真空后残差≤2.2×10⁻⁷，分支比变化≤1.02×10⁻⁶。12项测试、Ruff/mypy通过；未切换默认、未重算历史产物。[中文](notes/photon_energy_convention_20261202.zh.md) / [English](notes/photon_energy_convention_20261202.en.md)

Opt-in level-gap photon energy for legacy M1/CR entries; legacy default unchanged bit-for-bit. NIST 24 lines: legacy excess 2.742–2.760e-4, vacuum residual ≤2.2e-7, branch-ratio change ≤1.02e-6. Twelve tests, Ruff/mypy pass; default not switched, no historical recomputation.

# 2026-11-20 仪器窗口CLI流程 / Instrument-window CLI flow

新增窗口正演与像素导出命令，与波段报告形成标准入口；实际CLI导出CSV哈希与原输出一致，5测试和Ruff通过，未从新入口重做正演。[中文](m2/m2_instrument_window_20261119.zh.md) / [English](m2/m2_instrument_window_20261119.en.md)

Added window-forward and pixel-export CLI entries alongside band reporting; actual CLI export hash matches prior CSV, five tests and Ruff pass; no new forward run via the CLI.

# 2026-11-20 波段报告CLI / Detector-band CLI

`arspec simulate detector-band` 实际生成报告，与旧结果一致，547来源/输出核验；已有输出拒绝覆盖，7项测试及Ruff通过，无新正演。[中文](m2/m2_detector_band_20261120.zh.md) / [English](m2/m2_detector_band_20261120.en.md)

`arspec simulate detector-band` generated a report matching the prior result; 547 sources/outputs verified, existing output rejected, seven tests and Ruff passed; no new forward.

# 2026-11-20 仪器窗口波段报告 / Detector-window band report

保存仪器结果可指定波段计算几何积分界；811.1311–811.9311 nm两政策与旧结果完全一致。5项相关测试、Ruff通过，无新物理计算；不等于置信区间。[中文](m2/m2_detector_band_20261120.zh.md) / [English](m2/m2_detector_band_20261120.en.md)

Saved detector windows now support user-selected geometric band bounds; both policies match prior results for 811.1311–811.9311 nm. Five related tests and Ruff pass; no new physical computation or confidence-interval claim.

# 2026-11-19 期望波段积分界接口 / Expected band bounds API

新增支持逐像素背景的非对齐波段积分界接口，要求调用者显式确认连续净信号非负；5测试、Ruff/mypy通过，8组保存结果逐值一致，无新物理计算。[中文](m2/m2_band_bounds_api_20261119.zh.md) / [English](m2/m2_band_bounds_api_20261119.en.md)

Added geometric band-bound API with per-pixel background and explicit continuous nonnegative-density assumption; five tests, Ruff/mypy pass; eight saved cases matched exactly, no new physical calculation.

# 2026-11-19 相位对照局部积分界 / Phase comparison band bounds

用完整落入/相交像素求固定波段扣暗积分界；811.5311 nm±0.4 nm两相位界近乎重合，限无噪声模型非置信区间。3测试及Ruff通过，无新物理计算。[中文](m2/m2_phase_line_bands_20261119.zh.md) / [English](m2/m2_phase_line_bands_20261119.en.md)

Used contained/intersecting pixels for fixed-band signal bounds; at 811.5311 nm ±0.4 nm phase bounds nearly coincide in this noiseless model, not confidence intervals. Three tests and Ruff pass; no new physics computation.

# 2026-11-19 固定宽度像素相位对照 / Fixed-width pixel phase

固定0.09765625 nm像素宽，平移半像素；811.5311 nm采样半高宽由0.18581变0.12542 nm。2次仪器正演，3测试、Ruff通过；不代表真实线宽。[中文](m2/m2_pixel_phase_20261119.zh.md) / [English](m2/m2_pixel_phase_20261119.en.md)

At fixed 0.09765625 nm width, half-pixel shift changes sampled 811.5311 nm FWHM from 0.18581 to 0.12542 nm. Two instrument forwards, three tests and Ruff pass; not a true line width.

# 2026-11-19 像素采样线形对照 / Pixel-sampling line shapes

同一源谱四线两政策比较原/新像素，811.5311 nm采样半高宽0.12001/0.18581 nm，含像素相位影响；4测试、Ruff通过，无新物理计算。[中文](m2/m2_pixel_line_shapes_20261119.zh.md) / [English](m2/m2_pixel_line_shapes_20261119.en.md)

Compared four lines under both policies for the same source: sampled 811.5311 nm widths 0.12001/0.18581 nm include pixel phase effects. Four tests and Ruff pass; no new physics computation.

# 2026-11-19 仪器共同波段比较 / Aligned detector bands

两种像素划分在700.09765625–899.609375 nm共同边界上比较扣暗信号，两政策相对差0/1.76×10⁻¹⁶；3测试及Ruff通过，无新物理计算，不代表谱形或实验精度一致。[中文](m2/m2_aligned_bands_20261119.zh.md) / [English](m2/m2_aligned_bands_20261119.en.md)

Dark-subtracted common-band sums agree at relative differences 0/1.76e-16 across two pixelizations. Three tests and Ruff pass; no new physics computation; line shape and experimental accuracy not implied.

# 2026-11-19 仪器窗口正演 / Instrument-window forward

复用3%保存布居，以700–900 nm/2048像素重做两政策仪器正演并导出CSV；543来源/输出、29线与2048像素核验，3项测试和Ruff通过；零新平均/布居求解。[中文](m2/m2_instrument_window_20261119.zh.md) / [English](m2/m2_instrument_window_20261119.en.md)

Reused saved 3% populations for two forwards at 700–900 nm/2048 pixels and CSV export; 543 sources/outputs, 29 lines and 2048 pixels checked, three tests and Ruff pass; zero new rate averages/population solves.

# 2026-11-19 模拟入口物理范围提示 / Simulation model-scope notice

一键入口在模拟前说明34/40逐级覆盖及NGFSRDW近阈值限制；不改模型和历史结果。7项测试、Ruff通过；未重新正演。[中文](m2/m2_return_to_csv_20261119.zh.md) / [English](m2/m2_return_to_csv_20261119.en.md)

One-command entry reports 34/40 stepwise coverage and NGFSRDW near-threshold limitations before simulation. No model or historical-result changes. Seven tests and Ruff pass; no new forward run.

# 2026-11-19 NGFSRDW近阈值方法边界 / NGFSRDW near-threshold method

LXCat平台论文说明该库近阈值准确性受限；属数据库层面判断，不提供1s2→2p10截面上界或误差百分比，无新数据/计算。[中文](m2/m2_ngfsrdw_threshold_note_20261119.zh.md) / [English](m2/m2_ngfsrdw_threshold_note_20261119.en.md)

LXCat platform paper notes NGFSRDW near-threshold accuracy limitations; database-level statement supplies no process-specific cap or percentage. No new data/computation.

# 2026-11-19 已采样速率贡献 / Sampled interval contribution

1s2→2p10原表1.100–1000 eV条件积分及等贡献假想缺口上界已计算，不能作完整速率或真实误差；13项测试、Ruff及mypy通过，无CR/正演。[中文](m2/m2_sampled_gap_reference_20261119.zh.md) / [English](m2/m2_sampled_gap_reference_20261119.en.md)

Calculated 1s2→2p10 sampled 1.100–1000 eV contribution and hypothetical equal-contribution gap caps; neither is full rate or actual error. Thirteen tests, Ruff and mypy pass; no CR/forward.

# 2026-11-19 缺失区间条件速率上界 / Conditional missing-interval rate bound

增加由调用者提供截面上界的Maxwell速度加权区间上界计算，不推断真实截面或更改模型；8测试、Ruff及mypy通过。示例上界纯属假设。[中文](m2/m2_maxwell_gap_bound_20261119.zh.md) / [English](m2/m2_maxwell_gap_bound_20261119.en.md)

Added Maxwell velocity-weighted interval bound with an externally supplied cross-section cap; does not infer real cross sections or alter the model. Eight tests, Ruff and mypy pass. Example cap is hypothetical.

# 2026-11-19 J=1共振态理论出处补充 / J=1 resonance source follow-up

原始导出公共说明另引Gangwar 2012，论文明确讨论1s2/1s4到十个2p；允许跃迁解析拟合仅50 eV以上，不能填1.079–1.100 eV缺口。逐过程逐点出处及能量定义仍未确认，无新计算。[中文](m2/m2_1s2_2p10_primary_source_20261119.zh.md) / [English](m2/m2_1s2_2p10_primary_source_20261119.en.md)

Shared export comment cites Gangwar 2012, explicitly covering 1s2/1s4 to ten 2p states. Allowed-transition fit is valid only above 50 eV, not the 1.079–1.100 eV gap. Process-level identity and energy convention remain unconfirmed; no new computation.

# 2026-11-19 两条优先缺口来源核查 / Priority stepwise gaps

1s2→2p10 原表首点1.100 eV，J=1通道不能仅由所列J=0/2论文确认来源；1998实验1s3→2p9为低于实验不确定度的标记，不是零或绝对上限。两条仍无合格原表，无新计算。[中文](m2/m2_priority_gap_source_check_20261119.zh.md) / [English](m2/m2_priority_gap_source_check_20261119.en.md)

1s2→2p10 begins at 1.100 eV and its J=1 source is not established by a cited J=0/2 paper. 1998 experimental 1s3→2p9 is marked below measurement uncertainty, not zero or an absolute bound. Neither gap has an accepted complete table; no new computation.

# 2026-11-19 逐级阈值缺口区间 / Stepwise threshold gaps

五条原表缺口中四条为0.001 eV、一条0.021 eV；第六条未列出。Te2.5 eV区间电子概率已列，非速率误差；1测试、Ruff通过，无新平均/求解/正演。[中文](m2/m2_gap_intervals_20261119.zh.md) / [English](m2/m2_gap_intervals_20261119.en.md)

Four existing tables have 0.001 eV gaps, one has 0.021 eV; the sixth channel is absent. Maxwell interval probabilities are not rate errors. One test and Ruff passed; no new averages, solves or forwards.

# 2026-11-19 候选截面覆盖与级联核查 / Candidate coverage and cascades

1s3→2p4实验表为表观截面，原文请求401未目视表格；给出Maxwell能量概率而非速率误差。找到J=0、2 R矩阵论文，另一论文摘要与索引正文J范围冲突且有勘误；纠正先前J=1覆盖肯定表述。[中文](m2/m2_stepwise_candidate_coverage_20261119.zh.md) / [English](m2/m2_stepwise_candidate_coverage_20261119.en.md)

1s3→2p4 experimental data are apparent; full-text request returned 401 and table was not visually checked. Maxwell energy probabilities are not rate errors. J=0,2 R-matrix candidate found; another paper has conflicting indexed J descriptions and an erratum; earlier J=1 coverage claim corrected.

# 2026-11-19 逐级数据候选文献 / Stepwise data source candidates

Boffard 1999 的1s3→2p4与本地794.8176 nm上下态对应，但其低能表为含级联的表观截面，不可直接作为碰撞速率；6个本地能差已核对，BSR六通道页面未确认，无新平均/求解。[中文](m2/m2_stepwise_gap_sources_20261119.zh.md) / [English](m2/m2_stepwise_gap_sources_20261119.en.md)

Boffard 1999 1s3→2p4 matches the local 794.8176 nm state pair, but low-energy data are apparent cross sections including cascades, not directly adoptable. Six local energy differences checked; BSR channel coverage not confirmed; no new averages or solves.

# 2026-11-19 逐级激发缺口映射 / Stepwise gap mapping

6条未纳入通道映射5个上能级、13条谱线、17通道—谱线对；含811.5311、763.5106和912.2967 nm，1148.8109 nm超出当前仪器波段。1测试、Ruff通过，无新物理计算；不定量推断缺项误差。[中文](m2/m2_stepwise_gap_lines_20261119.zh.md) / [English](m2/m2_stepwise_gap_lines_20261119.en.md)

Six omitted channels map to five upper levels, 13 lines and 17 channel–line pairs; 1148.8109 nm lies outside the detector range. One test and Ruff pass, no new physical computation; no quantified missing-channel error.

# 2026-11-19 自选壁面算例结果页 / Selected wall-case page

支持选择自描述算例，标签取保存的返回比例，拒绝重复比例；3%/4%各8192行核对一致，4测试和Ruff通过；浏览器交互仍未验证。[中文](m2/m2_selected_wall_page_20261119.zh.md) / [English](m2/m2_selected_wall_page_20261119.en.md)

Selected self-describing cases use saved fraction labels; duplicates rejected. Both 8192-row data sets match; four tests and Ruff passed. Browser interaction remains unverified.

# 2026-11-19 壁面结果只读页面 / Wall results page

生成3%/4%离线只读页面，两个8192行内嵌数据与源CSV一致，Ruff通过；浏览器安全策略拒绝本地文件并禁止绕过，交互/下载未验证。[中文](m2/m2_wall_results_page_20261119.zh.md) / [English](m2/m2_wall_results_page_20261119.en.md)

Built read-only 3%/4% page; both 8192-row datasets match source CSVs, Ruff passes. Browser security policy rejected local files and prohibited circumvention; interaction/download unverified.

# 2026-11-19 壁面返回标准命令入口 / Wall-return CLI entry

`arspec simulate wall-return-csv` 接入仓库工作流，Windows实际帮助和已有输出拒绝行为已检查；6项测试、Ruff通过。本步未从该入口重新正演，独立安装包不保证可用。[中文](m2/m2_return_to_csv_20261119.zh.md) / [English](m2/m2_return_to_csv_20261119.en.md)

Added repository-based `arspec simulate wall-return-csv`; actual Windows help and existing-output refusal checked; six tests and Ruff pass. No new forward run through this entry; standalone installed package is not guaranteed.

# 2026-11-19 一键入口异常恢复验证 / Entry-point recovery checks

注入导出异常确认结果保留、错误含路径及异常链；无效比例在模拟前拒绝。替身测试6项及Ruff通过，不是实际磁盘故障测试。[中文](m2/m2_return_to_csv_20261119.zh.md) / [English](m2/m2_return_to_csv_20261119.en.md)

Injected export failure confirms retained result, path and exception cause; invalid fraction rejected before simulation. Six tests and Ruff pass; not a real disk failure test.

# 2026-11-19 模拟到CSV入口 / Simulation-to-CSV entry

一条命令完成4%合成算例两政策模拟和8192像素CSV导出；哈希及两组波长/计数回读一致，4测试和Ruff通过；导出故障提示未故障注入。[中文](m2/m2_return_to_csv_20261119.zh.md) / [English](m2/m2_return_to_csv_20261119.en.md)

One command completed both policies for a 4% synthetic case and exported 8192 pixels; hash and axes/counts matched, four tests and Ruff passed; export-error handling not fault-injection tested.

# 2026-11-19 自描述结果像素导出 / Self-describing pixel export

新入口读取并检查保存波长轴及来源，3%算例8192点两政策CSV回读一致；7项测试与Ruff通过，无新物理计算。[中文](m2/m2_described_pixel_export_20261119.zh.md) / [English](m2/m2_described_pixel_export_20261119.en.md)

New entry checks and exports saved pixel axes; 8192-point 3% case matched both policy arrays on CSV readback; seven tests and Ruff passed; no new physical computation.

# 2026-11-19 自描述壁面返回算例 / Self-describing return case

新工作流保存直接生产者、仪器请求和实际像素波长；3%假想算例两政策完成，538绑定/输出与两条8192点波长轴核验，已有5项测试和Ruff通过；未新增元数据自动测试。[中文](m2/m2_self_describing_return_20261119.zh.md) / [English](m2/m2_self_describing_return_20261119.en.md)

New workflow saves direct producer, instrument request and actual pixel wavelengths; 3% hypothetical case completed, 538 bindings/outputs and two 8192-point axes checked; five existing tests and Ruff passed; no dedicated metadata test.

# 2026-11-19 已知壁面结果安全导出 / Identified wall-case export

以已核对历史清单内容摘要识别三类算例，拒绝未知清单；10% CSV与旧输出哈希一致，7项测试及Ruff通过。新结果的直接生产者协议尚待设计。[中文](m2/m2_known_wall_pixels_20261119.zh.md) / [English](m2/m2_known_wall_pixels_20261119.en.md)

Three historical manifest fingerprints identify examined cases; unknown manifests are rejected. The 10% CSV hash matches the prior output; seven tests and Ruff passed. Direct-producer records for future results remain open.

# 2026-11-19 壁面算例像素通用导出 / Wall-case pixel export

新增兼容同一仪器快照的壁面算例导出入口，5%实例8192行、两列与保存数组逐元素一致；6项测试和Ruff通过，无新求解/正演。支持范围和来源限制见说明。[中文](m2/m2_wall_pixel_export_20261119.zh.md) / [English](m2/m2_wall_pixel_export_20261119.en.md)

Added export for wall cases compatible with the same instrument snapshot; 8192 rows from the 5% case match saved arrays. Six tests and Ruff pass; no new solve or forward. Scope and provenance limitations are documented.

# 2026-11-19 光谱图补充检查 / Spectrum figure follow-up

中英文图均目视查看；SVG审计器补入缺失math后两版PASS WITH WARNINGS（150 mm宽度提示），项目配色对白底对比度已计算；全局工作站与项目profile格式不兼容，完整样式审计未完成。[中文](m2/m2_10pct_spectrum_figure_20261119.zh.md) / [English](m2/m2_10pct_spectrum_figure_20261119.en.md)

Both figures visually inspected; SVG auditor with missing math supplied returns PASS WITH WARNINGS (150 mm). Project palette contrast calculated; full style audit remains blocked by workstation/profile schema mismatch.

# 2026-11-19 光谱图修订草稿 / Revised spectrum draft

修订150 mm与SVG元数据；两版PDF碰撞通过。工作站profile格式不兼容，独立SVG检查器缺少math导入，完整审计与英文新版目视未完成，仍为草稿。[中文](m2/m2_10pct_spectrum_figure_20261119.zh.md) / [English](m2/m2_10pct_spectrum_figure_20261119.en.md)

Revised 150 mm layout and SVG metadata; both PDF collision checks pass. Workstation profile schema incompatibility and missing math import in SVG auditor prevent complete audit; revised English visual check pending. Draft only.

# 2026-11-19 10% 光谱图草稿 / 10% spectrum figure draft

生成中英光谱图草稿并目视检查；中文PDF文字/碰撞检查通过，但工作站总体审计非零：SVG含DTD不可审计，默认对比度检查使用旧全局profile；SVG角色元数据和项目v2完整核查未完成。保留草稿，下一步修订并复审，不作为规范成品。

Bilingual draft spectra rendered and inspected. Chinese PDF text/collision checks passed, but workstation audit failed: SVG DTD prevents audit and contrast used an old global profile; SVG role metadata and full project-v2 checks remain incomplete. Keep as drafts pending revision.

# 2026-11-19 10%算例像素光谱导出 / 10% case pixel export

导出8192个空气波长中心及两政策期望计数；CSV往返逐元素核对、5项测试和Ruff通过。无新求解或正演，未验证图形显示。[中文](m2/m2_10pct_pixel_export_20261119.zh.md) / [English](m2/m2_10pct_pixel_export_20261119.en.md)

Exported 8192 air-wavelength centers and both expected-count arrays; CSV roundtrip, five tests and Ruff passed. No new solves/forwards; graphical display not checked.

# 2026-11-19 假想10%壁面激发态返回 / Hypothetical 10% excited return

受检入口生成两政策光谱，811.5311 nm 相对基线增加10.786%/9.191%；0%、5%、10%保存结果的像素中点差约2.17×10⁻⁷/1.25×10⁻⁷。三产物来源及输出哈希通过，2求解/2正演/0平均，未运行自动化测试。[中文](m2/m2_excited_return_10pct_20261119.zh.md) / [English](m2/m2_excited_return_10pct_20261119.en.md)

Checked entry generated both spectra; 811.5311 nm increases 10.786%/9.191% relative to baseline. Pixel midpoint differences across 0%, 5%, 10% are ~2.17e-7/1.25e-7. Three artifacts verified; two solves, two forwards, no averages or automated tests.

# 2026-11-19 返回比例受检入口 / Checked return comparison

新增入口核验八项条件匹配，避免混合变化误读为返回比例效果；原5%配置端到端完成，两组布居/线辐亮度/像素与旧结果逐元素一致。5测试、Ruff通过，其他比例未端到端运行。[中文](m2/m2_checked_return_20261119.zh.md) / [English](m2/m2_checked_return_20261119.en.md)

New entry checks eight baseline conditions; original 5% configuration ran end to end and matched saved populations, line radiances and pixels elementwise. Five tests and Ruff passed; other fractions not run end to end.

# 2026-11-19 主要谱线直接过程 / Direct processes for prominent lines

复用保存账本和跃迁数据，三条主要谱线均为返回目标4s态与不同4p上能级之间的辐射跃迁，且各有对应逐级激发过程；核对6个关联和2个哈希，不新增求解。[中文](m2/m2_excited_direct_paths_20261119.zh.md) / [English](m2/m2_excited_direct_paths_20261119.en.md)

Three prominent lines connect distinct upper levels to the return-target 4s state and have corresponding stepwise excitation processes; six joins and two hashes checked; no new solve.

# 2026-11-19 激发态返回过程收支 / Excited-return process balance

保存布居的逐过程账本重建矩阵，811.5311 nm 上能级的逐级激发增加与辐射损失增加为主要变化；7项测试、Ruff通过，无新平均/求解/正演。仅为模型内稳态对照。[中文](m2/m2_excited_balance_20261119.zh.md) / [English](m2/m2_excited_balance_20261119.en.md)

Saved-state process ledger reconstructs matrices; stepwise excitation and radiative outflow dominate changes for the 811.5311 nm upper level. Seven tests and Ruff pass; no new averages, solves or forwards. Model-internal steady-state comparison only.

# 2026-11-19 激发态返回逐线分析 / Excited-return line analysis

复用保存结果比较两政策共58条记录；811.5311 nm 的积分辐亮度绝对变化最大，分别增加5.393%/4.596%。6项测试、Ruff通过；0新平均/求解/正演。逐线排序不是像素误差贡献分解；5%为假设。[中文](m2/m2_excited_line_analysis_20261119.zh.md) / [English](m2/m2_excited_line_analysis_20261119.en.md)

Saved cases compared across 58 rows; 811.5311 nm has the largest absolute radiance change (+5.393%/+4.596%). Six tests and Ruff passed; no new averages, solves or forwards. Line ranking is not a pixel-error decomposition; 5% is hypothetical.

# 2026-11-16 激发态返回合成干预 / Synthetic excited-state return

固定多表面条件，假设5%返回Ar I 4s J=2、95%返回基态；两政策各1次布居求解/光谱正演、0平均。像素期望相对L2差4.18475%/3.34980%，不是单线变化或实验误差；离子总密度变化很小。9测试4.30秒、Ruff/格式/mypy通过，532来源/4输出、保存距离/总密度核验；比例未经物理验证，不能解释为真实壁面过程。下一步分析29条线及上能级变化，推荐Sol高推理。[中文](m2/m2_excited_return_20261116.zh.md) / [English](m2/m2_excited_return_20261116.en.md)

Fixed multipatch conditions;hypothetical5% return to Ar I 4s J=2 and95% ground.Two policies,2 solves/2 forwards/0 averages.Pixel expected-count relative L2 differences4.18475%/3.34980%,not single-line changes or experimental error;total ion density changes little.9 tests4.30s,Ruff/format/mypy pass;532 sources/4 outputs,stored distances/density sums checked.Fraction is not physically validated.Next analyze29 lines and upper-state changes;recommend Sol high.

# 2026-11-16 多表面16态光谱 / Multipatch sixteen-state spectra

侧壁/端面独立边缘参数接入可选16态；合成频率5500对6000 s⁻¹旧基准，两政策各1次布居求解与光谱正演，0新平均。离子密度分别约1.922/1.926×10¹⁶ m⁻³，像素期望相对L2差约1.60×10⁻⁵；地态电离/全回收假设下归一化中性布居基本不变。17测试5.67秒、Ruff/格式/mypy通过，525来源/4输出与保存像素距离核验；无实验、自洽电荷或其他返回支路验证。下一步研究激发态返回支路对布居和光谱的影响，推荐Sol高推理。[中文](m2/m2_multipatch_20261116.zh.md) / [English](m2/m2_multipatch_20261116.en.md)

Separate sidewall/endcap inputs connected to optional16-state solver. Synthetic wall frequency5500 versus saved6000 s⁻¹;two policies,2 population solves/2 spectral forwards/0 new averages. Ion densities ~1.922/1.926×10¹⁶ m⁻³;pixel-mean relative L2 ~1.60×10⁻⁵, neutral fractions nearly unchanged under ground-only/full-return assumptions.17 tests5.67s,Ruff/format/mypy passed;525 sources/4 outputs and stored pixel distances checked. No experimental,self-consistent charge or alternative-return validation. Next investigate excited-state return branches;recommend Sol high.

# 2026-11-16 多表面边缘参数 / Multiple edge patches

新增多patch壁面过程接口：侧壁、端面可分别指定边缘/体平均密度比、速度、面积和回收，统一参考离子密度。合成圆柱面积加权频率4500 s⁻¹；23项测试2.28秒与Ruff/格式/mypy通过。未接入正式16态配置，无新科研光谱/实验；下一步将多表面条件与16态保存过程对接，推荐Sol高推理。[中文](m2/m2_wall_edge_patches_20261116.zh.md) / [English](m2/m2_wall_edge_patches_20261116.en.md)

Added multipatch wall processes with explicit sidewall/endcap edge-to-volume ratios, speeds, areas and recycling under a shared reference density. Synthetic cylinder area-weighted frequency4500 s⁻¹;23 tests2.28s,Ruff/format/mypy pass. Not yet connected to the production16-state configuration;no new scientific spectrum or experiment. Next connect multipatch conditions to saved16-state processes;recommend Sol high.

# 2026-11-16 Bohm 条件参考换算 / Conditional Bohm reference

新增显式温度/离子质量的冷离子Bohm速度计算；Te2.5 eV、39.948 u示例得2457.271 m/s，按旧合成通量反推边缘/体平均比0.0813911/0.0406955，非实测或推荐值。28测试2.09秒、Ruff/格式/mypy通过；无新CR/光谱/实验，旧默认不变。后续需依据具体装置判断假设和径向/轴向密度比，推荐Sol高推理。[中文](m2/m2_bohm_reference_20261116.zh.md) / [English](m2/m2_bohm_reference_20261116.en.md)

Added opt-in cold-ion Bohm speed with explicit temperature and ion mass. Te2.5eV/39.948u gives2457.271m/s;back-calculated edge-to-volume ratios0.0813911/0.0406955 reproduce old synthetic fluxes,not measured or recommended.28 tests2.09s,Ruff/format/mypy pass;no CR/spectra/experiment,old defaults unchanged. Next assess assumptions and surface-specific ratios for a defined device;recommend Sol high.

# 2026-11-16 十六态边缘参数对照 / Sixteen-state edge-parameter comparison

新工作流把显式边缘/体平均比及法向速度接到旧16态边界求解；两政策×三合成条件的矩阵与布居逐元素复现旧结果。最终37测试6.33秒、Ruff/格式/mypy通过，523来源及结果摘要核验；四版本共24次布居求解、0平均/光谱，三版开发记录保留。未验证真实边界/实验/新光谱；推荐Sol高推理进一步核查边缘参数物理来源。[中文](m2/m2_edge_boundary_comparison_20261116.zh.md) / [English](m2/m2_edge_boundary_comparison_20261116.en.md)

Explicit edge-to-volume ratio and speed connected to the existing16-state solver; matrices/populations match six saved synthetic cases elementwise.37 tests6.33s,Ruff/format/mypy pass;523 sources and report digest checked.24 solves over four preserved versions,zero rate averages/spectral forwards. Real boundary/experiment/new spectra unverified;recommend Sol high for physical parameter sourcing.

# 2026-11-16 边缘通量与冻结壁面过程 / Edge flux and frozen wall processes

新增组合接口确保通量和冻结频率使用同一体平均离子密度，固定边缘比/速度条件下频率与参考密度无关；零参考密度拒绝。47相关测试5.82秒，Ruff/格式/mypy通过；仅合成解析验证，尚未接入16态工作流或运行新科研光谱。下一步将显式配置接入可选16态并复用旧算例比较；推荐Sol高推理。[中文](m2/m2_wall_edge_processes_20261116.zh.md) / [English](m2/m2_wall_edge_processes_20261116.en.md)

The new composition uses one volume-mean reference density for edge flux and frozen wall frequency; under fixed ratio/speed the frequency is reference-density independent. Zero reference density rejected.47 focused tests in5.82s,Ruff/format/mypy pass. Synthetic analytic validation only;not yet connected to the16-state workflow or new scientific spectra. Next connect explicit configuration to the optional16-state branch and compare with saved cases;recommend Sol high.

# 2026-11-16 壁面边缘通量接口 / Wall-edge flux adapter

新增显式体平均离子密度、边缘/体平均密度比与法向速度到壁面通量的可选接口；无默认Bohm速度或密度比。解析例与现有壁面频率一致，30相关测试8.60秒，Ruff通过；无新CR/光谱/实验，全库与CI未运行。下一步面向具体放电条件核查密度比和速度来源；推荐Sol高推理。[中文](m2/m2_wall_edge_flux_20261116.zh.md) / [English](m2/m2_wall_edge_flux_20261116.en.md)

Added an explicit volume-mean density, edge-to-volume ratio and normal-speed adapter to wall flux, without default Bohm speed or density ratio. Analytic fixture agrees with existing wall frequency;30 focused tests in8.60s,Ruff passed;no new CR/spectra/experiment,full suite and CI not run. Next examine ratio and speed sources for a selected discharge;recommend Sol high.

# 2026-11-03 十六态壁面闭合与光谱 / Sixteen-state wall closures and spectra

WB1–WB3完成：显式配置与可选工作流连接已有电离/壁面/求解/中性光谱，区分全回收总核密度闭合与部分回收外部补给；中性分数投影保留绝对中性密度。两政策×3合成条件完成6布居求解/6光谱正演/0新平均，输出各16态142过程/29线/8192像素，38个文件冻结保存。全回收壁面频率6000→3000s⁻¹时离子池近翻倍，中性像素信号比0.99982384/0.99982347；仅基态返回/补给使归一化谱形保持解析零响应，最大像素形状差1.12636e-11。约0.1的原参考亮度比主要来自总密度设定，非壁面降亮90%。59相关测试6.13秒（12新增），新增文件Ruff/format与工作流mypy通过；初次长行、MYPYPATH未设问题已修正。521来源/清单/输出记录核对，6矩阵精确重建、174标量线公式通过，解析离子密度最大相对差2.4e-15。ne仍外给，ni/ne0.5–1.765，不是自洽准中性预测；原15态默认/历史不变，无ADAS表使用、新门槛或commit/push；全库/CI/网页/安装态/实验未验。下一优先离子输运边界来源及有效壁面速度/边缘密度约定；Sol高推理。[中文](m2/m2_wall_boundary_20261103.zh.md) / [English](m2/m2_wall_boundary_20261103.en.md)

WB1–WB3 complete: explicit configuration/optional workflow joins ionization,wall closure,solver and neutral spectra. Full-return total-nuclei and partial-return supply closures are distinct; conditional neutral projection retains absolute density. Two policies×three synthetic cases complete six population solves/six spectral forwards/zero new averages,each16states/142processes/29lines/8192pixels,38saved outputs. Halving full-return wall frequency6000→3000s⁻¹ nearly doubles ions;neutral signal ratios.99982384/.99982347. Ground-only return/supply gives an analytic null-shape control,max pixel-shape difference1.12636e-11. Roughly.1reference brightness mainly reflects chosen density,not90%wall-induced loss.59related tests in6.13s(12new),new-file Ruff/format and workflow mypy pass;initial long-line/source-path issues resolved.521source/manifest/output records,six exact matrices and174scalar line formulas checked;max analytic ion discrepancy2.4e-15. Prescribedne andni/ne.5–1.765 are not self-consistent quasineutral predictions. Original15-state default/history unchanged,noADAS tables,new gates or commit/push;full suite/CI/web/installed-wheel/experiment unrun. Next ion-boundary sources,effective wall velocity and edge-density convention;Sol high.

# 2026-11-03 壁面通量与中性回收接口 / Wall flux and neutral recycling

WR1–WR3完成：新增`WallPatchFlux`、绝对通量账本及冻结Γ/nion参考比值的线性过程适配器；明确面积/体积、外向数通量、返回控制体比例和中性分支，无默认壁面速度/回收率。回收与未返回两部分合计一次离子损失，可接既有电离/矩阵/求解器/粒子账本。圆柱A/V=30 m⁻¹及开放两态稳态解析测试通过；最终47相关测试2.18秒（15新增），两文件Ruff/format及内核mypy通过。首轮集成测试误用网络字段导致46通过/1失败，已修正，失败XML保留。双语6节/5组相同公式、16个本地链接检查，8文件哈希绑定。0科研平均/稳态/光谱，原15态正演不变，无受限ADAS依赖、新质量门槛或commit/push。空间输运、真实边界参数及自洽电荷/能量未完成；全库/CI/平台/安装态/实验未验证。下一将显式壁面配置接入可选16态分支，作有限合成边界对照；Sol高推理。[中文](m2/m2_wall_recycling_20261103.zh.md) / [English](m2/m2_wall_recycling_20261103.en.md)

WR1–WR3 complete: added explicit wall patch records, absolute flux accounts and linear processes freezing Γ/nion at a reference density. Geometry, outward number flux, return-to-volume fraction and neutral branches are explicit; no default wall velocity/recycling. Returned and nonreturned fractions count ion loss once and integrate with existing ionization/matrix/solver/particle accounts. Cylinder A/V=30 m⁻¹ and analytic open two-state tests pass. Final47 related tests in2.18s(15new),two-file Ruff/format and kernel mypy pass. Initial integration test used an incorrect network field:46passes/one failure,corrected with failedXML retained. Bilingual six sections/five matching display equations,16local links checked,eight files hash-bound. Zero scientific averaging/steady solves/spectra; original15-state forward unchanged;no restrictedADAS dependency,new gates or commit/push. Spatial transport,physical boundary inputs and self-consistent charge/energy remain unfinished;full suite/CI/platform/installed-wheel/experiment unchecked. Next explicit wall configuration in the optional16-state branch with a bounded synthetic contrast;Sol high.

# 2026-11-03 ADAS个人离线核查 / ADAS personal offline review

OA1–OA3完成：用户明确接受仅个人科研离线下载条款；ACD89/SCD89各232661字节，本地忽略目录保存哈希/授权。两表18块×48Te×26ne，核查首块方向、温度外/密度内顺序、log10和cm³/s→SI；44928网格节点、合成拒绝/插值检查及12条件19电荷态平衡完成。部分条件高于Ar⁺的贡献明显，首块两态截断不采用为完整闭合。数值/脚本仅留个人忽略目录，未进入src/平台/发行包，需书面许可才能进一步集成；无项目pytest、CI、光谱或实验验证，无质量门槛/commit/push。下一优先不依赖受限表的壁面输运/回收输入合同，显式几何/通量/回收率；Sol高推理。[中文](notes/openadas_personal_review_20261103.zh.md) / [English](notes/openadas_personal_review_20261103.en.md)

OA1–OA3 complete:user explicitly accepted personal-offline-download terms. ACD89/SCD89 each232661bytes,hashes/authorization retained in ignored directories.18blocks×48Te×26ne;charge direction,axis order,log10 and SI conversion checked.44928node checks,synthetic validation and12conditions/19-stage equilibrium comparisons complete. Higher charges matter in part of range;first-pair truncation is not adopted as full closure. Numerical data/scripts remain private/ignored,not in source/platform/distribution;further integration requires written permission. No projectpytest,CI,spectra or experiment,new gates or commit/push. Next unrestricted wall-transport/recycling input contract with explicit geometry/flux/recycling;Sol high.

# 2026-11-03 返回机制来源与三体详细平衡 / Return sources and three-body balance

RB1–RB3完成：阅读1998氩CR与1993流体原文，区分三体/辐射复合与壁面边界；核查OpenADAS ADF11/48及acd89_ar元数据（1–50000eV、1e16–1e21m⁻³），数表未取用。新增显式k/Te/χ/统计权重的Maxwellian三体逆系数内核，39相关测试4.34秒、2文件Ruff及模块mypy通过；没有把Saha平衡强加给CR，也不自动给聚合离子选权重/分支。0真实返回率生成/科研CR/正演，返回仍空；MDPI429、ScienceDirect403保留。下一核查配套ACD/SCD首电荷块与有效系数约定作隔离对照，尚未采用；Sol高推理。[中文](m2/m2_return_physics_20261103.zh.md) / [English](m2/m2_return_physics_20261103.en.md)

RB1–RB3 complete:read original1998CR/1993fluid papers;distinguish three-body/radiative recombination and wall boundaries. InspectedOpenADAS ADF11/48 andacd89_ar metadata(1–50000eV,1e16–1e21m⁻³),no numerical tables adopted. New explicit-input Maxwellian three-body inverse kernel;39related tests pass in4.34s,two-file Ruff/module mypy pass. NoSaha equilibrium imposed onCR,no automatic aggregate-ion weights/branches. Zero physical return-rate generation/scientificCR/forwards;returns remain absent. MDPI429/ScienceDirect403 recorded. Next matchedACD/SCD first-charge-block/definition checks for isolated comparison,not adopted;Sol high.

# 2026-11-03 中性—离子成对装配 / Neutral–ion paired assembly

NI1–NI3完成：可选离子库与显式电离/返回通道API，ne外给、缺返回不补造；32定向测试17.97秒通过，包含核守恒、纯离子吸收态及测试返回解析(3,6,1)。两政策Te2.5/ne2e16/β(.02,.2)复用原139过程，仅加一条基态电离成为16态140过程，各ν1.057345533/1.059605635s⁻¹；474来源/3输出、278原过程、2新增转移、fsum矩阵独立核验通过，最大相对列残差1.11e-16。3文件Ruff/format、2实现mypy及核验脚本Ruff通过；初期静态类型/长行问题在产物前修复。0新平均/科研稳态/正演；原15态正演不变，电荷/能量/真实返回/实验及全库/CI/网页/安装态/跨平台未验，无新门槛/commit/push。下一核查Ar⁺返回/复合与壁面中和的来源/适用条件，Sol高推理。[中文](m2/m2_neutral_ion_20261103.zh.md) / [English](m2/m2_neutral_ion_20261103.en.md)

NI1–NI3 complete: optional ion pool and explicit ionization/return APIs,prescribedne,no invented returns.32 focused tests pass in17.97s,nucleus conservation,absorbing pure-ion state and test-return analytic(3,6,1) covered. Two saved joint cases retain139processes plus ground ionization:16states/140processes,ν1.057345533/1.059605635s⁻¹.474sources/3outputs,278retained processes,two transfers and fsum matrices checked;max relative column residual1.11e-16. Three-file Ruff/format,two-implementation mypy and verifier Ruff pass;initial static issues fixed before artifacts. Zero new averages/scientific steady solves/forwards;original15-state forward unchanged. Charge/energy/real returns/experiment and full suite/CI/web/installed wheel/cross-platform unverified;no gates changed or commit/push. Next source/applicability checks for Ar⁺return/recombination versus wall neutralization;Sol high.

# 2026-10-31 基态电离参考速率 / Ground-ionization reference rates

GI1–GI3完成：复用本地Puech原表（哈希一致，唯一电离过程58点/15–200eV），保留贡献者15.8eV与NIST15.7596119eV区别；新增电离专用Maxwellian平均，6温度×2起始政策=12平均，0CR/正演。Te2.5时k约5.29e-17m³/s，ne2e16时ν约1.06s⁻¹，仅为每基态原子频率。45测试6.39秒、3文件Ruff/format及2实现mypy通过；6来源/2输出核验，12分段解析矩最大相对差3.997e-15。首轮Ruff循环捕获已在平均前修复。原数据未复制/移轴，未批准/提升默认或改门槛/commit/push；全库/CI/网页/安装态/跨平台/实验未验。下一可选中性—离子成对装配/核数守恒接口，须明确单向电离吸收态与返回/补给边界；Sol高推理。[中文](m2/m2_ground_ionization_20261031.zh.md) / [English](m2/m2_ground_ionization_20261031.en.md)

GI1–GI3 complete:reuse hash-matched local Puech source,one ionization process/58samples/15–200eV;retain contributor15.8eV separately from NIST15.7596119eV. Dedicated Maxwellian ionization average:6temperatures×2onset policies=12averages,zeroCR/forwards. AtTe2.5,k≈5.29e-17m³/s andν≈1.06s⁻¹ atne2e16,per-ground-atom frequency only.45tests pass in6.39s;3-file Ruff/format and2-implementation mypy pass.6sources/2outputs checked;12analytic moments max relative difference3.997e-15. Initial loop-capture lint fixed before averaging. No raw-array copies/energy shifts,approval/default promotion,new gates or commit/push. Full suite/CI/web/installed wheel/cross-platform/experiment unrun. Next optional neutral-ion paired assembly/nucleus conservation with explicit absorbing-state/return boundaries;Sol high.

# 2026-10-30 粒子闭合与绝对源损失收支 / Particle closure and absolute source/loss accounts

PB1–PB3完成：确认两政策联合139过程均为15中性态内部转移、外损失0；新增绝对m⁻³布居/外部m⁻³s⁻¹源/显式s⁻¹损失的逐态及总粒子收支API，复用既有装配与求解器，不混用布居分数和体密度。解析开放两态测试及相关31测试3.82秒通过，新模块/测试Ruff/format、模块mypy及审计Ruff通过；两保存工况审计绑定468来源。0新科研求解/平均/正演，未加入真实电离/复合率；无全库/CI/网页/安装态/跨平台/实验验证或新门槛/commit/push。已阅读作者机构原始氩CR论文，明确中性损失与离子库边界。下一核查有来源基态电离输入及闭合方案，Sol高推理。[中文](m2/m2_particle_closure_20261030.zh.md) / [English](m2/m2_particle_closure_20261030.en.md)

PB1–PB3 complete:both joint139-process cases contain15 neutral states/internal transfers with zero explicit external losses. New absolute-density/source/loss accounting API retains state/total budgets,reusing existing assembly/solver and distinguishing fractions from volume density.31 related tests pass in3.82s;module/test Ruff/format,module mypy and audit Ruff pass;two-case audit binds468sources. Zero new scientific solves/averaging/forwards;no actual ionization/recombination rates added. Full suite/CI/web/installed-wheel/cross-platform/experiment unrun,no new gates or commit/push. Read author-hosted original argon CR paper to distinguish neutral losses from ion-reservoir closure. Next source-grounded ground-ionization input/closure design;Sol high.

# 2026-10-30 单对4s混合干预 / Single-pair4s intervention

SP1–SP3完成：固定Te2.5/ne2e16/β(.02,.2)，仅低能4s J2↔J1正逆同时乘0.8/1.25；两政策4新CR/4正演/0平均，2基线精确复用。811线变化约+6.66/+6.93%或−6.52/−6.45%，本政策形状变化2.92%–3.08%；相同α跨政策形状差7.304779/7.478009/7.487805%，单路径干预未消除差异。48测试8.22秒通过，新增2文件Ruff/format、工作流mypy及核验脚本Ruff通过；467来源/17输出、每例仅2变率/4矩阵/116线倍率/7谱形指标核验通过。初次临时目录错误已用项目内basetemp解决；无饱和/随机噪声/拟合/新门槛/commit/push。全库/CI/网页/安装态/独立卷积/实验未验。下一检查物理闭合缺项的适用条件与已有接口，不继续无问题驱动扫描；Sol高推理。[中文](m2/m2_single_pair_intervention_20261030.zh.md) / [English](m2/m2_single_pair_intervention_20261030.en.md)

SP1–SP3 complete: fixedTe2.5/ne2e16/β(.02,.2),single lower4s J2↔J1 reversible pair×0.8/1.25;4CR/4forwards/zero averages,2 saved baselines reused.811 changes approximately+6.66/+6.93% or−6.52/−6.45%;within-policy shape2.92%–3.08%;matchedα cross-policy shape7.304779/7.478009/7.487805%,not eliminated by this intervention.48 tests passed in8.22s;two-file Ruff/format,workflow mypy and verifier Ruff pass.467sources/17outputs,exactly2 changed rates/case,4matrices/116line ratios/7shape metrics verified. Initial temp-directory errors resolved with project-local basetemp. No saturation,noise,fits,new gates or commit/push. Full suite/CI/web/installed wheel/independent convolution/experiment unverified. Next assess closure gaps/applicability and existing interfaces rather than unrestricted scans;Sol high.

# 2026-10-30 物理内核：两端点过程收支分解 / Physical kernel: endpoint balance changes

BC1–BC3完成：新增同拓扑逐过程速率/供体布居对称分解接口；复用两政策各基线与联合结果4案例、3对照，417过程变化/45状态收支/45布居倍率，0平均/CR/正演。四个4s供体接近原值、十个4p上态约翻倍；跨政策4p倍率0.8456353–0.9990619，不能视为统一幅度变化。33定向测试7.48秒；3文件Ruff/format、2实现mypy通过；4矩阵逐元素重建一致，469来源/4输出核验，最大分解差1.54e-16 s⁻¹。首次mypy循环变量类型问题已修正；未作因果归因、全库/CI/网页/安装态/实验验证，无新门槛或commit/push。下一优先设计小规模4s混合受控干预，尚未运行；Sol高推理。[中文](m2/m2_balance_changes_20261030.zh.md) / [English](m2/m2_balance_changes_20261030.en.md)

BC1–BC3 complete: same-topology symmetric process rate/donor-population decomposition; reuse4 baseline/joint cases under2 policies for3 contrasts,417 process changes/45 state balances/45 population ratios; zero averaging/CR/forwards. Four4s donors stay nearly unchanged and ten4p states nearly double; cross-policy4p ratios0.8456353–0.9990619 exclude one common amplitude factor.33 focused tests passed in7.48s;3-file Ruff/format and2-implementation mypy pass;4 matrices reconstruct exactly,469sources/4outputs checked,max decomposition discrepancy1.54e-16 s⁻¹. Initial mypy loop-variable issue fixed. No causal attribution,full suite/CI/web/installed-wheel/experimental validation,new gates or commit/push. Next design a small controlled4s-mixing intervention; not executed;Sol high.

# 图稿更新 / Figure update

## 2026-10-30 图稿规范v2与重绘

按用户反馈检索并阅读IOP、Nature官方图稿指南及NIST符号排印规则，明确期刊差异；先固定项目本地profile，再重绘双语8图。标签9pt、公式10pt、脚本7pt；量斜体、单位/数值/描述性下标正体、运行索引斜体。Arial/微软雅黑标签、Times数学字体均实测嵌入PDF。删除大蓝标题与统一长竖框，按过程/能级/两态平衡/响应几何分别排版。48成品与新版双语图版说明书交付；183旧文件不变，37组正文公式未改。16图的SVG角色、PDF字号/嵌入及文字检查通过；既有碰撞工具仍对7幅横排图报告联合包围框误报，原报告保留，人工核对，不声称自动检查全过。无科研重算、业务模块修改或全局工作站修改，无commit/push。规范和后续入口见[图稿规范](scientific_figure_style_20261030.zh.md)、[新版说明书](notes/scientific_principles_revised_figures_20261030.zh.md)。

## 2026-10-30 figure standard v2 and revised artwork

Read official IOP/Nature figure guides and NIST notation guidance, distinguish publisher rules from project choices, and fix the local profile before redrawing eight figures in each language.9pt labels,10pt math and7pt scripts; italic quantities/indices and upright units/numbers/descriptive scripts. Actual PDFs embed Arial/Microsoft YaHei/Times. Use process,level,balance and geometric layouts instead of large blue headings and repeated vertical boxes.48 products and revised bilingual manuals delivered;183 earlier files unchanged and37 display equations preserved.16 SVG-role/PDF-font/text checks pass. Existing collision tools still report merged-bounding-box false positives in seven horizontal figures; rawFAIL reports retained with manual review,not called automatic passes. No science rerun,business/global-workstation edits or commit/push. See [standard](scientific_figure_style_20261030.en.md) and [revised manual](notes/scientific_principles_revised_figures_20261030.en.md).

---

# 当前检查点 / Current checkpoint

2026-10-30：D1–D3说明书扩充与JCP1–JCP3同坐标政策对照完成。新增双语科学学习版，各16章/37组公式/8图，16幅图交付SVG/PDF/300dpi PNG；112个原链接检查通过，后补同日科研报告交叉链接。首次真实图稿碰撞已修正，原始检测和负对照保留。新clipped_table联合坐标Te2.5/ne2e16/beta(.02,.2)完成1CR/1正演/0平均；相对各自基线，zero/clipped信号比1.999587693/1.999522014、形状差0.00687450%/0.00982989%。同联合坐标跨政策信号比0.921364657、形状差7.478009%。乘法参考偏差0.764229%/0.959926%；仅有限对照，不作物理误差界。24测试17.77秒，两个分析/核验脚本Ruff最终通过；各139过程精确矩阵、各29谱线标量公式、449来源/15输出核验通过。无业务模块改动、新门槛或commit/push；全库/CI/平台/安装态未运行。下一建议复用已存布居/通量作机制归因，Sol高推理；未自动扩张任务。

2026-10-30: D1–D3 expanded scientific manuals and JCP1–JCP3 matched-policy joint contrast complete. Each language has16 chapters/37 equations/eight figures;16 figures exported as SVG/PDF/300dpi PNG.112 initial local links checked,then same-day report cross-links added. Initial real figure collisions repaired; raw findings and negative control retained. One new clipped_table joint condition atTe2.5/ne2e16/beta(.02,.2),oneCR/one forward/zero averages. Own-baseline zero/clipped signal ratios1.999587693/1.999522014,shape differences.00687450%/.00982989%. Matched-joint cross-policy signal ratio.921364657,shape difference7.478009%. Multiplicative discrepancies.764229%/.959926%,finite contrasts rather than physical error bounds.24 tests passed in17.77s; final two-script Ruff passed; each139-process exact matrix,29 scalar radiances,and449sources/15outputs verified. No business-module edit,new gates or commit/push. Full suite/CI/platform/installed-wheel unrun. Suggested next: attribute saved populations/flows without new solves;Sol high. Not executed as extra scope.

[科学原理中文版](notes/scientific_principles_expanded_20261030.zh.md) · [English principles](notes/scientific_principles_expanded_20261030.en.md) · [政策对照](notes/joint_policy_comparison_20261030.zh.md) · [Policy contrast](notes/joint_policy_comparison_20261030.en.md) · [图中文字约定](notes/figure_text_conventions.zh.md)

---

# ArSpecTwin execution status

Last updated: 2026-10-28

最新：JC1–JC3完成：Te2.5、ne2e16、β(0.02,0.2)、zero_onset新增联合工况，全阶段1CR/1正演/0新平均。总信号/基线1.999587693，归一化谱形差0.00687450%；峰值1588.324840。独立单因素线强倍率乘积与联合CR的29线相对L2差0.764229%、最大单线差1.937898%，仅作有限变化比较。相对已有ne+β1s4条件，仅1s2共振返回率翻倍；139过程重建矩阵及15布居行一致。24测试5.41秒、三文件Ruff/format、两实现mypy最终通过；426来源/20输出、29标量公式、69历史记录核验通过。首次命令未因Ruff长行停止，修正本轮新脚本后首版外层来源失效并保留；最终v0.1.1逐字节复用有效子计算，恢复0次求解/正演，不重签旧清单。无新门槛/commit/push；未运行另一政策/其他新温度、网页/全库/CI/安装态。下一按相同联合坐标补clipped_table，核对补偿与非乘法性的政策依赖；Sol高推理。

Latest: JC1–JC3 complete: one new Te2.5,ne2e16,beta(0.02,0.2),zero_onset joint condition; entire phase oneCR/one forward/zero new averaging. Signal/reference1.999587693,normalized-shape difference .00687450%,peak1588.324840. Independent single-factor line-ratio product differs from joint CR by .764229% relative L2 across29 branches,max1.937898%;finite-contrast description only. Relative to saved ne+beta1s4,only1s2 resonance return doubles; exact139-process matrix reconstruction and15 population rows match.24 tests passed in5.41s; final three-file Ruff/format,two-implementation mypy passed.426sources/20outputs,29 scalar formulas,69 historical records verified. Initial command did not stop on a Ruff long line; after fixing this step new script,the original outer provenance became stale and was retained. Finalv0.1.1 reuses the valid child bytewise with zero repeat solves/forwards,no old-manifest re-signing. No new gates/commit/push;other policy/new temperatures,web/full suite/CI/installed wheel not run. Next match this joint condition underclipped_table to check policy dependence of compensation/nonmultiplicativity;Sol high.

---

Previous checkpoint:

最新：EX1–EX3完成：新增双语典型案例页，复用两政策各6例（基线、Te2.25/2.75、ne×2、两β分别×2），可选择全谱/局部、原计数/归一化谱形及配置/像素下载；不增加平台运行时层。28项测试6.36秒，三文件Ruff/format及两实现mypy通过。402来源/5输出核验，98,304像素、348线积分与原NPZ逐元素一致；6组指标与旧报告完全一致。浏览器12例切换、8192全谱点/1457局部点、中英文与两项实际下载通过，未观察到控制台错误；临时受限HTTP预览已关闭。64历史文件不变，0新平均/CR/正演。file://被内置浏览器协议策略拒绝，直开未验收；未重启全平台/运行全库/CI/安装态，无新质量门槛或commit/push。下一建议转入实际工况模拟，使用下载配置调用已有正演入口，不继续追加框架；Sol高推理。

Latest: EX1–EX3 complete: bilingual gallery reuses six cases per policy(reference,Te2.25/2.75,density×2 and each beta×2),with full/zoom counts and normalized shape,request/pixel downloads; no new runtime layer.28 tests passed in6.36s; three-file Ruff/format,two-implementation mypy passed.402 sources/five outputs verified;98,304 count values and348 line radiances match source NPZ arrays elementwise;six control metrics equal prior reports. Browser checked twelve cases,8192 full-range/1457 zoom points,bilingual navigation and two actual downloads;no console errors observed. Restricted loopback preview closed.64 historical files unchanged;zero new averaging/CR/forwards. Direct file:// was rejected by the built-in browser protocol policy and remains unverified;no full-platform restart/full suite/CI/installed-wheel run,new gates or commit/push. Suggested next: practical conditions through existing forward entry using downloaded requests,without more framework layers;Sol high.

---

Previous checkpoint:

最新：W4完成：新增Start-ArSpecTwin-Configured.ps1及版本化组合处理器修补，旧接口令牌与比较/残差响应包装保留，主页增加双语计算入口；原冻结文件不改。45项测试49.60秒、四文件Ruff/format、两实现mypy、PowerShell语法及实际预检通过。完整三服务263.07秒就绪，1732来源、13页面/资源、9拒绝、11下载逐字节核对通过；Te2.75、ne1.5e16、β(0.015,0.1)、clipped_table完成1CR/1正演/0新平均，峰值1841.299724。HTTP停止成功、无存活线程、57历史文件身份不变。浏览器主页/入口/任务记录已确认，结果点击遇限时会话关闭，浏览器结果展示仅部分验证。未运行全库/CI/安装态、交互Ctrl+C及PowerShell正常长驻子进程分支。网页计算接入收尾；后续建议回到模拟使用与典型条件案例，不追加框架或重复长验收。Sol高推理。

Latest: W4 complete: new Start-ArSpecTwin-Configured.ps1 and versioned composition repair preserve legacy token ownership and comparison/residual reply wrappers, with bilingual calculation links on the hub; frozen files unchanged.45 tests passed in49.60s; four-file Ruff/format,two-implementation mypy,PowerShell syntax and actual preflight passed. Full three-service runtime ready in263.07s:1732 sources,13 pages/assets,nine rejections,eleven byte-identical downloads passed. Te2.75,ne1.5e16,beta(0.015,0.1),clipped_table completed oneCR/one forward/zero new averages; peak1841.299724. HTTP stop succeeded,no live threads,57 historical file identities unchanged. Browser home/entry/job list confirmed; result click encountered the bounded-session closure,so integrated browser result display is only partially verified. Full suite/CI/installed wheel,interactive Ctrl+C and normal long-running PowerShell child launch not run. Web calculation integration is closed out; suggested follow-up returns to simulation use and representative cases without more framework layers or repeated long acceptance. Sol high.

---

Previous checkpoint:

最新：W1–W3核心链路完成：非整数温度网页可显式提交Te/ne/两β/阈值政策，显示状态、光谱、诊断与11项下载；复用既有队列生命周期、局部访问保护和单条件正演，旧接口/冻结源码不改。29测试25.29秒、五文件Ruff/format、四实现mypy通过。真实HTTP Te2.5/zero_onset的9数组与旧同条件逐元素一致、11下载逐字节一致；英文表单另提交Te2.25/clipped_table成功，峰值656.594976。合计2CR/2正演/0新平均；45旧输入/源码不变。中文结果/英文切换及表单完成已在浏览器确认。完整新运行时三服务启动、全库/CI/安装态未验证，原启动脚本未改。下一只补完整集成启动与新入口启动方式，不新增平台层或研究扫描；Sol高推理。

Latest: W1–W3 core flow complete: explicit noninteger Te/ne/two-beta/onset web submission, status, spectrum, diagnostics and11 downloads. Existing queue lifecycle/local-access guards/single-condition forward reused; old APIs/frozen sources unchanged.29 tests passed in25.29s; five-file Ruff/format and four-implementation mypy passed. Real HTTP Te2.5/zero_onset matched all nine prior-condition arrays elementwise and all11 downloads bytewise. English form submitted Te2.25/clipped_table successfully, peak656.594976. Total2CR/2forwards/zero new averaging;45 old inputs/sources unchanged. Chinese result, English navigation and completed form submission confirmed in browser. Full inherited three-service startup/full suite/CI/installed wheel unverified; old launcher unchanged. Next complete integrated startup and entry launch instructions without new runtime layers or research scans; Sol high.

---

Previous checkpoint:

最新：PC1–PC3完成：复用zero_onset三案例，新增clipped_table相同三个单因素条件，3CR/3正演/0新平均。两政策总信号变化方向与谱形响应顺序保持；clipped谱形差1.187541%/0.613233%/0.0340626%，zero为0.926962%/0.474510%/0.0271483%。β1s2的811/750微小线比响应由−0.00147892%变为+0.00394882%，不宣称所有线比稳健。19测试6.37秒、两文件Ruff/format、一实现mypy通过；417过程率/三矩阵/旧三行复用/361来源44输出核验通过，PNG已查，45旧源码/输入不变。仅Te2.5有限对照；未运行网页/全库/CI/安装态，无新门槛或commit/push。下一将已有非整数配置接入网页提交/结果查看，复用计算与产物合同；Sol高推理。

Latest: PC1–PC3 complete: three zero_onset controls reused; three matching clipped_table controls added,3CR/3forwards/zero new averages. Total-signal directions and shape-response ordering persist. Clipped shape differences1.187541%/0.613233%/0.0340626% versus zero0.926962%/0.474510%/0.0271483%. Tiny beta1s2 811/750 ratio response flips−0.00147892% to+0.00394882%; not all ratios are invariant.19 tests passed in6.37s; two-file Ruff/format,one-implementation mypy passed.417 rates/three matrices/three reused rows/361sources/44outputs verified; PNG inspected;45 prior sources/inputs unchanged. LimitedTe2.5 contrasts; no web/full-suite/CI/installed-wheel run,new gates or commit/push. Next expose existing noninteger configuration through web submission/results using current contracts; Sol high.

---

Previous checkpoint:

最新：OF1–OF3完成：固定Te2.5/zero_onset，复用基线，对ne、β1s4、β1s2分别翻倍，完成3CR/3正演/0新平均。总信号比分别2.031510/0.992259/0.999667，归一化谱形L2差0.926962%/0.474510%/0.0271483%；87线/45布居/6线比及PNG/SVG保存。22测试8.30秒、三文件Ruff/format、两实现mypy通过；独立确认唯一坐标变化、417条过程率与3矩阵，变化过程数108/1/1；314来源45输出核验通过，PNG已查，42旧输入/源码身份不变。仅单温度单政策条件对照，未运行其他政策/温度、网页/全库/CI/安装态，无新门槛或commit/push。下一用clipped_table核对相同三对照的方向与量级，不扩大扫描；Sol高推理。

Latest: OF1–OF3 complete: fixedTe2.5/zero_onset,stored reference and separate density/beta1s4/beta1s2 doubling;3CR/3forwards/zero new averages. Signal ratios2.031510/0.992259/0.999667; normalized-shape L2 differences0.926962%/0.474510%/0.0271483%.87lines/45populations/six ratios and PNG/SVG saved.22 tests passed in8.30s; three-file Ruff/format,two-implementation mypy passed. Independent single-coordinate/417-rate/three-matrix checks passed; changed-process counts108/1/1.314sources/45outputs verified; PNG inspected;42 prior source/input identities unchanged. Single temperature/policy only; other policy/temperature,web/full suite/CI/installed wheel not run. No new gates or commit/push. Next compare the same controls underclipped_table without broader scans; Sol high.

---

Previous checkpoint:

最新：PN1–PN3完成：补齐保存非整数温度速率的可配置ne/β单条件CLI，沿用原参数域与139过程/CR/仪器。Te2.5、ne2e16、β(0.02,0.1)、zero_onset实际1CR/1正演、0新平均，峰值1588.7739（保存基线794.2873）。独立核对108电子率×2、两共振率×2/1、29辐射率不变，139过程重建矩阵完全一致；307来源/10输出通过，PNG已查。21测试4.51秒、三文件Ruff/format、两实现mypy通过；38旧源码/输入身份不变。实际完整运行仅覆盖2.5/zero_onset，其他温度/政策新运行、网页接入、全库/CI/安装态未运行，无新门槛或commit/push。下一按同一入口做ne与两β的少量单因素对照；Sol高推理。

Latest: PN1–PN3 complete: configured ne/beta CLI at exact saved noninteger rates, reusing existing bounds/139-process CR/instrument. Actual Te2.5,ne2e16,beta(0.02,0.1),zero_onset: one CR/one forward/zero new averages, peak1588.7739 versus saved794.2873. Independent108 electron-rate×2/two resonance×2,1/29 unchanged radiation checks and exact139-process matrix reconstruction passed;307 sources/10 outputs verified; PNG inspected.21 tests passed in4.51s; three-file Ruff/format,two-implementation mypy passed;38 old source/input identities unchanged. Only2.5/zero_onset had a complete new run; other nodes/policy,new web integration,full suite/CI/installed-wheel not run. No new gates or commit/push. Next small one-factor ne/beta contrasts using this entry; Sol high.

---

Previous checkpoint:

最新：DM1–DM3完成：新增薄启动脚本Start-ArSpecTwin-Research-Demo.ps1，调用既有最新运行时；支持不启动服务的CheckOnly、独立新会话及失败保留，旧绑定脚本不改。3项实际PowerShell测试8.87秒通过，语法检查与新测试Ruff/format通过。完整Python运行时181.19秒就绪，9个演示页面通过并正常关闭，无科学任务提交。浏览器中文页与政策切换已确认；英语点击遇验收会话限时关闭，浏览器链路仅部分验证，英语HTTP通过。双语步骤/故障/离线图文已齐备；未验证交互Ctrl+C/移动/全库/CI/安装态，无新平台层/物理计算/质量门槛/commit/push。下一回到已有参数化正演入口，核对并贯通ne/β使用方式，优先补实际缺口；Sol高推理。

Latest: DM1–DM3 complete: a thin Research-Demo PowerShell launcher calls the existing latest runtime, with CheckOnly, fresh sessions and failure preservation; frozen launcher unchanged.3 real PowerShell tests passed in8.87s; syntax and test Ruff/format passed. Complete Python runtime ready in181.19s, nine tour pages passed and owned shutdown completed with no scientific jobs. Browser Chinese page/policy selection confirmed; English click encountered bounded-session closure, so browser validation is partial while English HTTP passed. Bilingual tour/troubleshooting/offline links complete. InteractiveCtrl+C/mobile/full suite/CI/installed wheel not validated; no new runtime layer/physics/gates or commit/push. Next inspect/connect existing parameterized forward ne/beta usage, implementing only actual gaps. Sol high.

---

Previous checkpoint:

最新：FW1–FW3完成：复用RP八条保存残差，按750/751/811中心±0.4nm窗口与全部余项分解固定/自由亮度SSE。32分区/16排序贡献/8闭合记录、两张PNG及SVG完成；D阶段四个自由亮度像素案例及12条积分线贡献直接复用。自由亮度811窗口偏好2.75，750窗口反向偏好2.25，净差分别+246.092/+177.114 counts²。35测试6.08秒、三文件Ruff/format、两实现mypy通过；独立32分区/16差额/八组覆盖/335来源11输出核验通过，最大浮点闭合差2.3283e-10 counts²保留，无新容差。32旧源码/输入身份不变；未新增平台层或重跑HTTP/浏览器/全库/CI/安装态，无新正演/拟合/门槛/commit/push。收束残差支线，下一复用现有启动脚本整理统一可复现演示；Sol高推理。

Latest: FW1–FW3 complete: eight RP residuals partitioned into750/751/811 center±0.4nm windows and full complement under fixed/free brightness.32 partitions/16 ranking contributions/eight closure records,two PNG/SVG pairs complete; four legacy profiled pixel cases/twelve integrated-line records reused. Free brightness favors2.75 near811 and2.25 near750; full net differences+246.092/+177.114counts².35 tests passed in6.08s; three-file Ruff/format,two-implementation mypy passed. Independent32 partitions/16 differences/eight complete coverages/335 sources/11 outputs verified; maximum closure difference2.3283e-10counts² retained without a new tolerance.32 old sources/inputs unchanged. No new platform layer or HTTP/browser/full-suite/CI/installed-wheel run; no new forwards/fits/gates or commit/push. Close the residual branch; next assemble a reproducible demonstration using existing launchers. Sol high.

---

Previous checkpoint:

最新：RP1–RP3完成：现有节点/比较页追加八条有符号像素残差，含650–1100nm全图、745–825nm局部图和SSE核对表；固定/自由亮度使用保存a，不重新拟合。八条重建SSE与原值完全相等，独立逐元素65536值一致，fsum最大相对求和差2.0061e-16（观测量，非门槛）。38测试13.99秒、六文件Ruff/format、五实现mypy通过；原数据HTTP12页/14下载/10拒绝通过并关闭。科研导出8输出/308来源通过核验，两PNG已视觉检查；N/NC十份源码测试与16旧输入不变。完整多服务启动/浏览器视觉/全库/CI/安装态未运行，无新物理/拟合/门槛/commit/push。下一按750/751/811局部特征分解保存SSE贡献并连接机制说明；Sol高推理。

Latest: RP1–RP3 complete: node/comparison pages add eight signed pixel residuals, full650–1100nm/zoom745–825nm plots and SSE checks, using saved brightness scales without refitting. Eight reconstructed SSEs equal saved values; all65536 scalar residuals match, with maximum fsum relative difference2.0061e-16 reported as arithmetic observation, not a gate.38 tests passed in13.99s; six-file Ruff/format and five-implementation mypy passed. Original-data HTTP12 pages/14 downloads/10 rejections passed and closed. Eight scientific outputs/308 sources verified; two PNGs visually inspected. Ten N/NC source/test files and16 old inputs unchanged. Full multi-service startup/browser visual/full suite/CI/installed wheel not run. No new physics/fits/gates or commit/push. Next decompose saved SSE by750/751/811 features and connect mechanisms; Sol high.

---

Previous checkpoint:

最新：NC1–NC3完成：非整数温度页新增2.5 eV固定/自由亮度留出比较，读取原56分数，显示八组七候选排序、a、原始SSE、线性ΔSSE和相对L2；两个观测域分别比较。36项定向测试25.03秒、五文件Ruff/format及四实现mypy通过；原数据真实处理器链12页面/14逐字节下载/10拒绝通过，测试服务关闭，源码前后身份一致。上一轮五份源码/测试及16旧输入不变。完整多服务启动、浏览器视觉/全库/CI/安装态未运行，无新物理计算/拟合/门槛/commit/push。下一复用保存数组显示补偿前后逐像素有符号残差；Sol高推理。

Latest: NC1–NC3 complete: node pages expose the fixed2.5eV holdout comparison under fixed/free brightness, reading56 saved scores and showing eight groups of seven candidates, a, raw SSE, linear delta SSE and relative L2. Domains remain separate.36 focused tests passed in25.03s; five-file Ruff/format and four-file mypy passed. Original-data layered HTTP passed12 pages/14 byte-identical downloads/10 rejections, closed its server and retained source identities. Five prior code/test files and16 old inputs unchanged. Full multi-service startup, browser visual/full-suite/CI/installed-wheel checks not run. No new physics/fits/gates or commit/push. Next show signed pixel residuals from saved arrays; Sol high.

---

Previous checkpoint:

最新：N1–N3完成：现有平台接入Te2.25/2.5/2.75 eV、两政策六组保存正演，含双语切换、参数、8192像素谱、29线与10注册下载。304来源/40父输出读取通过；新增19项最终测试通过，既有混合11项本轮前序通过。Ruff/format、四实现mypy通过；完整服务16页面/10下载/4拒绝通过并关闭验收会话，16旧输入身份不变。未做浏览器视觉/全库/CI/安装态验证，无新物理计算/门槛/commit/push。下一接入已保存留出SSE/亮度补偿比较；Sol高推理。

Latest: N1–N3 complete: six saved Te2.25/2.5/2.75 eV forwards in the existing platform, with bilingual selection, parameters,8192 pixels,29 branches and10 downloads. 304 source bindings/all40 parent outputs admitted. Final19 new tests passed; 11 legacy tests passed earlier this turn. Ruff/format and four-file mypy passed; full-runtime16 pages/10 downloads/4 rejections passed and the acceptance session closed. 16 protected inputs unchanged. Browser visual/full-suite/CI/installed-wheel checks not run. No new physics/gates or commit/push. Next expose saved holdout SSE/brightness comparisons; Sol high.

---

Previous checkpoint:

最新：C7511–3完成：限定提供方综述/原刊方法/INPTDAT路线后，仍未取得兼容近阈值原表或转换规则；来源核查本轮收口，不阻塞现有34通道平台开发。新取得17页LXCat综述，定位BSR/NGFSRDW说明；INPTDAT实际访问失败，完整资源清单未核实，不作无截面结论。两候选接入记录、六精确差值/16来源哈希独立核验、脚本Ruff/format通过；问题清单未发送。无新物理/产品行为/门槛/pytest/mypy/全库/CI/commit/push。下一检查现有模拟合同并接入已保存2.25/2.5/2.75eV正演结果入口，复用数据不重算；Sol高推理。

Latest: C7511–3 complete: the bounded provider/paper/INPTDAT check yielded no new compatible onset data or transformation. Close this check without blocking the current 34-channel platform. A 17-page LXCat overview was acquired; BSR/NGFSRDW sections inspected. INPTDAT retrieval failed; the full inventory remains unverified, with no claim of raw-data absence. Two candidate decisions, six independent exact differences and 16 hashes passed; script Ruff/format passed. Questions prepared but not sent. No new physics/product behavior/gates/pytest/mypy/full suite/CI or commit/push. Next inspect the existing simulation contract and expose saved 2.25/2.5/2.75 eV forwards without recomputation; Sol high.

[本步中文](m2/m2_751_compatibility.zh.md) · [English](m2/m2_751_compatibility.en.md)。

最新：EBSR1–3完成：官方2016组地态62274/62282的11.624/13.396eV之差精确复现62339的1.772eV，12可比激发均在显示精度下闭合。与本地差0.12255462eV仍在；论文表I理论差1.532eV亦非导出差，处理历史/转换规则未知。新12行比较/14来源绑定、独立HTMLParser+Fraction核验及两脚本最终Ruff/format通过，PNG已查。直接论文全文401，表值来自出版方索引，未视觉核验PDF。更新双语当前项目说明与README；无新产品行为/物理计算/门槛/pytest/mypy/全库/CI/commit/push。

Latest: EBSR1–3 complete: official 2016 ground energies 11.624/13.396 eV reproduce the 62339 loss of 1.772 eV; all 12 comparable excitation cycles close at displayed precision. The local discrepancy of 0.12255462 eV persists; the paper theory gap is 1.532 eV, with export preprocessing/transformation unresolved. Twelve comparison rows, 14 source bindings, independent HTMLParser/Fraction checks and final two-script Ruff/format passed; PNG inspected. Direct paper PDF access returned 401; table values are publisher-indexed, not visually verified. Bilingual current project notes and README updated. No product behavior, physical calculation, gate change, pytest/mypy/full suite/CI or commit/push.

[当前项目说明](project_status.zh.md) · [Current project notes](project_status.en.md) · [本步诊断](m2/m2_bsr_energy_alignment.zh.md) · [Energy audit](m2/m2_bsr_energy_alignment.en.md)。以下为历史执行记录，旧“下一步”由最新记录承接。

最新BSR1–3获取/软件核对完成：已按科研用途授权接受条款，实际下载62339原始TXT：11783字节/211点，1.771330–288.377eV，eV/m²。原文件标称损失1.772eV，与本地差0.12255462eV；首点高于本地阈值0.12188462eV，能量对应原因未知，保留隔离候选。211行独立解析、两拒绝场景和三原输入哈希核对通过；3测试1.87秒、Ruff/format通过。零新平均/CR/正演/生产晋级/门槛/commit/push。下一对照BSR原论文及元数据解释能量定义，Sol高推理。

Latest BSR1–3 acquisition/software audit complete: Research-only consent applied; original62339TXT acquired:11783bytes/211samples,1.771330–288.377eV,eV/m². Nominal loss1.772eV differs from local gap by0.12255462eV; first sample is0.12188462eV above local onset. Energy alignment unresolved,candidate isolated. Independent211-row extraction/two rejection cases/three protected hashes passed;3tests in1.87s,Ruff/format passed. Zero new averaging/CR/forwards/production promotion/gate changes/commit/push. Next reconcile source energy definitions;Sol high.

[中文](m2/m2_bsr_acquisition.zh.md) · [English](m2/m2_bsr_acquisition.en.md) · [Audit](../reports/m2_bsr_acquisition_20261027_v0.1.0/acquisition-audit.json)。旧待同意状态已由本记录替代 / Prior pending-consent status superseded.

最新S751-1–3完成：原阈值/首点/原子差的三精确差值由Decimal与Fraction核对，0.001eV不是浮点误差，舍入规则仍未证实。六来源记录、13直接绑定/一输出及脚本静态通过，两原刊表页已查。找到Stankov2022表2的BSR2014替代出处；未取得新原截面样本，INPTDAT率表为Boltzmann平均能量变量，不直接接入Maxwell Te库，公开获取超时已存。0新平均/CR/正演/pytest/mypy/CI/生产变更/门槛/commit/push。下一BSR原表隔离获取与状态/能量映射，不重复旧积分；Sol高推理。[中文](m2/m2_751_threshold_sources.zh.md) · [English](m2/m2_751_threshold_sources.en.md) · [核验](../reports/m2_751_threshold_sources_20261027_v0.1.0/verification.json)。下方R751来源核实建议已执行，原始数据仍待获取。

Latest S751-1–3 complete:Decimal/Fraction confirm three exact differences;0.001eV is not floating-point noise,rounding unconfirmed.Six source records/13direct bindings/one output/report static pass,two original pages inspected.Stankov2022 Table2 supplies alternative BSR2014 provenance;new raw samples unacquired.INPTDAT Boltzmann/mean-energy rates are not direct Maxwell Te inputs;public fetch timeout retained.Zero averages/CR/forwards/pytest/mypy/CI/production/gate changes/commit/push.Next isolated BSR raw-data acquisition/state-energy mapping,no old-integral replay;Sol high.[Guide](m2/m2_751_threshold_sources.en.md) · [Checks](../reports/m2_751_threshold_sources_20261027_v0.1.0/verification.json).R751 source check executed,raw acquisition pending.

最新R751-1–3完成：原1s4→2p5表1.650–1000eV三覆盖贡献积分/六保存尺度比较2.48秒，1.310–1.428e-13 m³/s，对应固定布居现有逐级0.82–1.36倍/全部供给1.09%–1.19%。17测试4.89秒/三文件静态/一实现mypy、354来源8输出与三独立解析积分/六拒绝/六比较通过，最大积分差1.47e-15，图已查。原两种总平均仍拒绝阈值缺口，总率/缺口/尾部null；无补零/外推/生产PairedRate/门槛改动。0CR/光谱/反向率/拟合/全库/CI/晋级/commit/push。下一优先核实阈值网格舍入/未导出样本/物理起始资料，新起始模型如需先出待审草案，尚未检索或实施；Sol高推理。[中文](m2/m2_751_covered_rate.zh.md) · [English](m2/m2_751_covered_rate.en.md) · [核验](../reports/m2_751_covered_verification_20261027_v0.1.0/verification.json)。下方D751速率量级建议已承接，总系数仍未知。

Latest R751-1–3 complete:three original1s4->2p5 covered1.650–1000eV integrals/six saved-scale comparisons2.48s,1.310–1.428e-13m³/s;fixed-population supply0.82–1.36times included stepwise/1.09–1.19%all modeled supply.17tests4.89s,three-file static/one-workflow mypy,354sources8outputs/three independent analytic integrals/six rejections/six comparisons pass,max integral difference1.47e-15,PNG inspected.Original two total averages still reject gap,total/gap/tail rates null;no fill/extrapolation/production PairedRate/gate change.ZeroCR/forwards/reverse rates/fits/full suite/CI/promotion/commit/push.Next provider grid/threshold/onset verification;any new model needs a review draft,not started.Sol high.[Guide](m2/m2_751_covered_rate.en.md) · [Checks](../reports/m2_751_covered_verification_20261027_v0.1.0/verification.json).D751 scale proposal is covered,total coefficient remains unknown.

最新D751-1–3完成：保存后处理2.69秒，751四供体24行/六组/12条件k比较量/六811复用；当前模型地态98.63%–99.14%、已纳入逐级0.86%–1.37%，逐级内1s5占91.01%–92.44%。1s4→2p5未知字段保留，固定布居等逐级k尺度9.65e-14–1.75e-13 m³/s非估计/门槛。20最终测试5.20秒/三文件静态/一实现mypy、342来源8输出及24行/12比较量独立核验通过，PNG已查。0新平均/CR/光谱/拟合/全库/CI/生产晋级/门槛/commit/push。下一建议隔离评估缺项原表速率量级、显式阈值缺口和两起始假设，再决定CR，尚未实施；Sol高推理。[中文](m2/m2_751_donor_budget.zh.md) · [English](m2/m2_751_donor_budget.en.md) · [核验](../reports/m2_751_donor_verification_20261027_v0.1.0/verification.json)。下方W下一建议已完成。

Latest D751-1–3 complete:saved-only2.69s,24donor rows/sixcases/12conditional k scales/six reused811 rows.Current751ground98.63–99.14%,included stepwise0.86–1.37%;1s5contributes91.01–92.44%of included stepwise.Missing1s4->2p5 stays unknown;fixed-population comparator9.65e-14–1.75e-13m³/s is not an estimate/gate.Final20tests5.20s,three-file static/one-workflow mypy,342sources8outputs and independent24row/12scale checks pass,PNG inspected.Zero new averaging/CR/spectra/fits/full suite/CI/production promotion/gates/commit/push.Next isolated missing-table rate evaluation with explicit threshold gap/two onset assumptions,not started;Sol high.[Guide](m2/m2_751_donor_budget.en.md) · [Checks](../reports/m2_751_donor_verification_20261027_v0.1.0/verification.json).W proposal below is complete.

最新W1–W3完成：候选2p5→1s2、A1000 s⁻¹的隔离研究对照实际六CR/六正演20.37秒，复用六基线；751约−0.00250%，811/750绝对变化≤0.000003946%/0.000001081%。15相关测试6.54秒/两源码静态/一实现mypy、374来源19输出及六矩阵/174逐线/840流量独立核验通过，图已查。原139过程不变，条件研究140过程，原29谱线输出，新增弱线未合成；A未批准，生产未晋级。0新平均/拟合/噪声/全库/CI/门槛/commit/push。下一建议751供体细分/1s4→2p5补数优先级，仅保存后处理，尚未实施；Sol高推理。[中文](m2/m2_weak_radiative_branch.zh.md) · [English](m2/m2_weak_radiative_branch.en.md) · [核验](../reports/m2_weak_branch_verification_20261027_v0.1.0/verification.json)。下方SRC下一建议已完成。

Latest W1–W3 complete:conditional2p5->1s2,A1000s^-1,sixCR/sixforwards20.37s,six reused baselines.751~−0.00250%,811/750absolute<=0.000003946%/0.000001081%.15tests6.54s,two-source static/one-workflow mypy,374sources19outputs/sixmatrices174lines840fluxes independently pass,PNG inspected.Original139processes unchanged,conditional research140;29existing optical lines,new weak line not synthesized,A unapproved,no production promotion.Zero new averaging/fits/noise/full suite/CI/gates/commit/push.Next saved-only751 donor breakdown/1s4->2p5 data priority,not started;Sol high.[Guide](m2/m2_weak_radiative_branch.en.md) · [Checks](../reports/m2_weak_branch_verification_20261027_v0.1.0/verification.json).SRC's next proposal below is complete.

最新SRC1–SRC3完成：六逐级缺项+一辐射候选已形成七项机器可读包/八来源记录，16文件哈希、39原始标签和七物理来源不变独立核验通过；两脚本Ruff/format通过，目标表/引用图已查。2p5→1s2找到Stankov2022二次表A候选1000 s⁻¹，原始数值/不确定度未核实，模型A/波长仍null；三共振高能拟合E≥50 eV不能补阈值，1s3→2p9弱通道证据不能填零。0输入晋级/生产改动/新物理/pytest/mypy/全库/CI/门槛/commit/push。下一建议751弱支路隔离研究副本条件敏感性对照，明确二次表假设，尚未实施；Sol高推理。[中文](m2/m2_source_candidates_20261027.zh.md) · [English](m2/m2_source_candidates_20261027.en.md) · [实际核验](../reports/m2_source_candidates_20261027_v0.1.0/verification.json)。下方J下一建议已由本轮完成。

Latest SRC1–SRC3 complete: seven candidates/eight source records;16-file hashes/39 raw labels/seven unchanged physical sources independently checked,both-script Ruff/format pass and table/reference images inspected.2p5->1s2 secondary A candidate1000 s^-1 located in Stankov2022,primary numeric entry/uncertainty unverified;model A/wavelength null.Three resonance fits require E>=50eV,not threshold fills;weak 1s3->2p9 evidence is not exact zero.Zero input promotion/production changes/science/pytest/mypy/full suite/CI/gates/commit/push.Next proposal:isolated research-copy conditional751 weak-branch sensitivity,explicit secondary-table assumption,not implemented;Sol high.[Report](m2/m2_source_candidates_20261027.en.md) · [Checks](../reports/m2_source_candidates_20261027_v0.1.0/verification.json).J's next proposal below is complete.

最新J1–J3完成：新增物理覆盖增量双语报告及两图，458来源/9输出/两政策139过程/24扰动拓扑核对；40逐级组合34纳入、5阈值缺口、1导出缺失，811/751各缺一供给对。40辐射组合另2p5→1s2仅J必要条件候选，A未知，不称确认遗漏。独立复核及两脚本Ruff/format通过；NIST注记解析失败记录保留并交叉检查34非目标行。0新物理/生产变更/pytest/mypy/全库/CI/门槛/commit/push。下一建议六缺对与辐射候选来源核实包，不晋级输入；Sol高推理。[中文](m2/m2_physical_scope_20261027.zh.md) · [English](m2/m2_physical_scope_20261027.en.md) · [核验](../reports/m2_physical_scope_verification_20261027_v0.1.0/verification.json)。下方I建议由本轮完成。

Latest J1–J3 complete: bilingual incremental coverage/two figures,458 sources/nine outputs,both139-process policies/24intervention topologies checked.Stepwise34included/five threshold gaps/one absent;811/751 each miss one feed pair.Radiative2p5→1s2 remains only a J-compatible candidate with unknown A.Independent verifier and both-script Ruff/format pass.NIST parse failure retained/repaired with34non-target-row checks.Zero new science/production changes/pytest/mypy/full suite/CI/gates/commit/push.Next proposal:source-verification candidate package for six gaps and radiative candidate,no input promotion;Sol high reasoning.[Report](m2/m2_physical_scope_20261027.en.md).I-stage consolidation proposal below is now complete.

最新I1–I3完成：H2/H3保存扰动光谱、响应与同α温度排序已接入双语只读页，原机制页增加入口，两政策/语言保留选择，20登记下载。460来源核对，11测试11.87秒/五文件静态/四实现类型通过；真实13页面20逐字节下载10拒绝、零新增任务及浏览器政策/图/目录检查通过。隐藏浏览器附着问题以同浏览器可见面板恢复，截图/AX已存。新会话预留至就绪137.75秒，保留本机8770运行；无新科学计算/门槛/commit/push。下一建议回科研主线整理已知覆盖与适用范围，未新增该工作或扫描，Sol高推理。[中文页面](http://127.0.0.1:8770/mixing/index.zh.html) · [English](http://127.0.0.1:8770/mixing/index.en.html) · [交付](m2/m2_mixing_platform.zh.md) · [English report](m2/m2_mixing_platform.en.md)。下列H结果未接入为历史状态。

LatestI1–I3complete:H2/H3saved perturbation spectra/responses/same-alpha ordering available in bilingual read-only views,mechanism-page entry,policy/language preservation,20exports.460sources/11tests11.87s/five-file static/four-source types pass.Actual13pages20byte-downloads10rejections/zerojobs and browser policy/figure/directory checks pass.Hidden-browser attach recovered with visible same-browser panel,screenshots/AXsaved.New local8770session left running,reservation-to-ready137.75s.Zero new science/gates/commit/push.Next proposal:research coverage/applicability consolidation,not started,no new scans;Solhigh.[Guide](m2/m2_mixing_platform.en.md).Earlier H UI-pending statements are historical.

最新H1–H3完成：H2实际24CR/24完整正演67.6205秒、复用六基线，78输出359来源；H3保存后处理7.0682秒，1080响应/540斜率/80评分/40排序。两组最终测试11项5.95秒、23项5.18秒及静态通过；独立3336过程696线积分与H3全部评分/残差核验通过。Te2.5的811对0.8/1.25混合响应约+10.4%–12.0%/−8.6%–10.0%，750/751≤0.277%；32扰动排序0翻转，固定亮度偏2.25、补偿偏2.75，非准确率。无新平均/噪声/物理拟合/门槛/commit/push，H3不重算；核验JSON数组误读保留修复，谱图与另存补偿专图已检查。下一建议保存结果接入只读页面，尚未实施，Sol高推理。[中文报告](m2/m2_mixing_perturbation_results.zh.md) · [English](m2/m2_mixing_perturbation_results.en.md)。以下H1待计算为历史状态。

LatestH1–H3complete:H2actual24CR/24full forwards67.6205s,six baselines reused,78outputs359sources.H3saved-only7.0682s,1080responses/540secants/80scores/40orderings.Final11tests5.95s and23tests5.18s/static pass;independent3336process/696line and all H3 score/residual checks pass.Te2.5line811 responds+10.4–12.0%/−8.6–10.0%to0.8/1.25mixing;750/751<=0.277%.No32intervention ordering reversals:fixed2.25/profiled2.75,not accuracy.Zero averages/noise/physical fits/new gates/commit/push.H2verifier list-reader error retained/fixed;actual spectra and separate profiled plot inspected.Next proposal:read-only saved-result UI integration,not implemented;Solhigh.[Report](m2/m2_mixing_perturbation_results.en.md).Earlier H1 pending-work status is historical.

最新H1完成：已核对旧Te1/3/5移除实验，新增成对缩放接口，正反速率同乘0.8/1.25，研究全六对与供体三对。35相关测试3.36秒/Ruff/format/mypy通过；实际355来源/六基线139过程矩阵和保存布居核验通过，24扰动配置已装配与独立守恒核对，0新求解/正演/平均。H2预计复用六基线并完成24CR+24正演，H3分析同alpha查询的相邻温度排序，均未运行。倍率不是置信范围或新门槛，不重复旧消融；下一H2，Sol高推理，无commit/push。[中文方案](m2/m2_mixing_perturbation.zh.md) · [English](m2/m2_mixing_perturbation.en.md) · [H1证据](../reports/m2_mixing_perturbation_preparation_20261026_v0.1.0/preparation.json)。

LatestH1complete:historical Te1/3/5 removals identified,paired0.8/1.25 scaling implemented for all-six/donor-three scopes.35related tests3.36s/Ruff/format/mypy pass.355sources/six139-process saved baselines and populations verified;24perturbation matrices assembled/independently checked,zero new solves/forwards/averages.H2six reused baselines+24CR/24forwards and H3same-alpha-query temperature ordering remain unrun.Multipliers are not confidence ranges/gates.NextH2,Solhigh,no commit/push.[Plan](m2/m2_mixing_perturbation.en.md).

最新G1–G3完成：三线双语保存机制诊断页面实际可用，串联残差/上能级/811供体，39登记文件可下载，751/750明确供体未研究。16测试19.57秒及Ruff/format/mypy通过；真实13页面/39逐字节下载/10拒绝完成后，首次脚本因元数据结构误读退出，保留原错并以补充核验完成，不重跑下载、不补造逐请求记录。浏览器实际切换/提示/下载目录检查通过，352保护来源+3新源码不变，0新计算/任务。新会话保留本机8770服务，预留至就绪250.97秒为已知启动限制；无门槛调整/commit/push。下一建议拟定4s混合受控扰动，回物理主线，Sol高推理。[中文交付](m2/m2_mechanism_platform.zh.md) · [English](m2/m2_mechanism_platform.en.md) · [中文页面](http://127.0.0.1:8770/mechanisms/index.zh.html) · [HTTP证据](../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/http.json)。下列G1页面未实施为历史状态。

LatestG1–G3complete:bilingual three-line saved mechanism pages work,with residual/upper-state/811donor accounts,39downloads and explicit unstudied notices for751/750.16tests19.57s/Ruff/format/mypy pass.Actual13page/39byte-download/10rejection assertions completed before initial metadata-envelope error;retained failure and supplemental verification finish acceptance without replay or fabricated per-request records.Browser interactions pass,352protected+3new-source pins unchanged,zero science/jobs.New local8770service left running;reservation-to-ready250.97s remains a limitation.No changed gates/commit/push.Next proposal:bounded4s-mixing perturbation specification,returning to physics;Solhigh.[Report](m2/m2_mechanism_platform.en.md) · [English page](http://127.0.0.1:8770/mechanisms/index.en.html).Earlier G1-awaiting-UI entry is historical.

最新G1完成：新增D/E/F只读数据读取模块，352来源/39登记文件实际准入，三线各4残差6上能级，仅811有供体6/分解7。8测试8.51秒、两文件Ruff/format和一模块mypy通过，拒绝源/输出/manifest漂移及身份错配；0新计算/拟合，冻结旧模块/服务未改。G2页面/路由、G3HTTP/浏览器未实施，不能声称界面已可用；起始额度85%先交付数据片。下一页面接入及真实验收，推荐Sol高推理，无新门槛/commit/push。[中文](m2/m2_saved_mechanisms.zh.md) · [English](m2/m2_saved_mechanisms.en.md) · [真实准入](../reports/m2_saved_mechanisms_admission_20261026_v0.1.0/admission.json)。

LatestG1complete:new D/E/F read-only reader,352sources/39registeredfiles/threechains admitted.Each line4residual6upper rows,only811donor6/change7.8tests8.51s,two-file Ruff/format,one-module mypy pass;drift/identity mismatches rejected.Zero calculations/fits,old code/services intact.G2pages/routes,G3HTTP/browser unimplemented;do not claim working UI.Initial85%quota use motivated data slice.Next UI/real acceptance,Solhigh.No gates/commit/push.[Guide](m2/m2_saved_mechanisms.en.md).

最新F1–F3完成：从三源码哈希一致的停止检查点续接，实际后处理3.703秒，216过程/42组/6供体账本/7分解，12输出338来源独立核验通过。供体流入基态与光学级联共同主导，流出主要4s混合（64.57%–79.15%）；2.5eV政策对照主通道率+0.244%、供体−28.282%、流量−28.108%，分解保留相反分量，不作因果结论。旧24测试/静态通过源码哈希承接，本轮未重复；新核验与两PNG检查完成，0新积分/CR/传播/拟合。A/C/D/E未改，F完成。下一建议D/E/F只读页面接入，尚未实施，推荐Sol中高推理，无新门槛/commit/push。[中文](m2/m2_donor_budget.zh.md) · [English](m2/m2_donor_budget.en.md) · [核验](../reports/m2_donor_budget_verification_20261026_v0.1.0/verification.json)。以下F暂停记录为历史。

LatestF1–F3complete: resumed after three matching checkpoint hashes;formal postprocess3.703s,216processes/42groups/sixbudgets/sevenchanges,12outputs338sources independently pass.Ground/cascade feeding and4s mixing outflow64.57–79.15%;at2.5eV policy change linkrate+0.244%,donor−28.282%,flux−28.108%,opposing components retained without causal claims.Prior24tests/static carried by hashes,not rerun;new verification/twoPNG inspection complete,zero newintegrals/CR/forwards/fits.A/C/D/Eintact,Fcomplete.Next proposal:D/E/F read-only UI,not implemented;Solmedium-high.No gates/commit/push.[Guide](m2/m2_donor_budget.en.md).Earlier Fstop below is historical.

最新F检查点：F1对称速率×布居分解及供体后处理代码已实现，24测试3.25秒/Ruff与format三文件/mypy两模块通过。正式运行前额度接口无法读取，按既有规则保存停止，无重试；余额未知而非耗尽。F2六组实际供体账本/F3七分解独立核验、图文尚未运行，0新物理计算，旧E保持。源码哈希/最后已知刷新/恢复命令见[检查点](../reports/m2_donor_budget_checkpoint_20261026_v0.1.0/checkpoint.json)。恢复先查额度再运行既有新入口，不重做E，推荐Sol高推理，无新门槛/commit/push。

LatestFcheckpoint:F1symmetric rate*population split/donor workflow implemented,24tests3.25s,three-file Ruff/format,two-module mypy pass.Pre-run quota endpoint unavailable,save/stop without retry;unknown is not exhausted.F2formal sixdonor cases/F3seven-change verification and figures/guides unrun,zero newphysical calculations,Eintact.[Code-hash/reset/resume checkpoint](../reports/m2_donor_budget_checkpoint_20261026_v0.1.0/checkpoint.json).Resume quota then existing new entry,no Ereplay;Solhigh.No gates/commit/push.

最新E1–E3完成：18组三4p上能级通量账本4.082秒，180过程/90分组/6矩阵，0新积分/CR/传播/拟合。811.5311nm的逐级补给约46%–56%，751.4652/750.3869nm约99%来自基态；辐射占流出≥99.9619%，限已纳入网络。物理通量未乘亮度，谱形比例单独用原a对照，与D符号一致。22测试4.06秒、静态及322来源12输出独立核验通过；原图长标签裁切另存排版修正版，未改原产物。A/C/D保持。下一建议追踪811最主要4s供体布居的来源/损失，分开供体和过程率变化，本轮未做；Sol高推理。无新门槛/commit/push。[中文](m2/m2_upper_state_budgets.zh.md) · [English](m2/m2_upper_state_budgets.en.md) · [核验](../reports/m2_upper_state_budgets_verification_20261026_v0.1.0/verification.json)。

LatestE1–E3complete:18upper-state budgets4.082s,180process/90group/sixmatrix accounts,zero newintegrals/CR/forwards/fits.811.5311nm stepwise feeding46–56%,751.4652/750.3869nm about99%ground;included radiative outflow>=99.9619%. Flux unscaled bybrightness;separate saved-a shape ratios match D.22tests4.06s/static/independent322source12output checks pass.Original long-label clipping retained,separate readable figures saved.A/C/Dunchanged.Next proposal:dominant4s donor sources/losses and donor/rate changes,not executed;Solhigh.No gates/commit/push.[Guide](m2/m2_upper_state_budgets.en.md).

最新D1–D3完成：保存谱残差后处理6.909秒，0新积分/CR/传播/噪声/物理或亮度拟合。116谱线/32768像素/72波段/94对照/8汇总，12输出306来源；38测试8.24秒、静态/独立加和与覆盖检查通过，两PNG检查。811.5311/751.4652/750.3869nm三线占线域SSE约81%–84%；750–775和800–825nm占像素域约91%–92%，两波段对相邻排序方向相反，不能据此断言物理因果或唯一恢复。C保持不变。下一建议三主导上能级的保存通量账本，无需新积分/CR，本轮未做；Sol高推理。无新门槛/commit/push。[中文](m2/m2_residual_attribution.zh.md) · [English](m2/m2_residual_attribution.en.md) · [核验](../reports/m2_residual_attribution_verification_20261026_v0.1.0/verification.json)。

LatestD1–D3complete:saved residual accounting6.909s,zero newintegrals/CR/forwards/noise/physical or brightnessfits.116line/32768pixel/72band/94contrast/eightsummary rows,12outputs/306sources;38tests8.24s/static/independent accounting/coverage pass,twoPNGs inspected. Three lines811.5311/751.4652/750.3869nm contribute81–84%of lineSSE;750–775/800–825nm contribute91–92%of pixelSSE but favor opposite adjacentnodes.No physical-causality/unique-recovery claim,Cunchanged.Next proposal:saved upper-state flux budgets,no newintegrals/CR,not performed;Solhigh.No gates/commit/push.[Guide](m2/m2_residual_attribution.en.md).

最新：C1–C3完成，已承接下列失败检查点。2.25/2.75两政策直接正演与2.5留出比较成功37.287秒；增量80平均/80激发复用/28基态复用/4CR/4传播/28解析投影，保存188系数/160诊断/56分数8排名。两次合计240平均/6CR/6传播，失败现场不改。42测试14.11秒、五文件Ruff/format、三模块mypy、25输出277来源及四组方程/56分数独立核验通过。固定亮度首位2.25，补偿首位2.75；像素残差4.1130%/4.5344%，邻近2.25仍接近，不宣称唯一恢复。双语图文及总体进度已交付；默认五Te/1080库/A/B保持。下一建议复用保存谱分解4%–5%残差的谱线/波段来源，本轮未执行；Sol高推理。无新门槛/commit/push。[中文](m2/m2_local_temperature_nodes.zh.md) · [English](m2/m2_local_temperature_nodes.en.md) · [核验](../reports/m2_local_nodes_verification_20261026_v0.1.0/verification.json)。

Latest:C1–C3complete,superseding the failure checkpoint below. Direct2.25/2.75two-policy forwards and2.5holdout completed37.287s; incremental80averages/80excitedreuses/28groundreuses/fourCR/fourforwards/28analyticprojections,188rates/160diagnostics/56scores/eight rankings. Historical total240averages/sixCR/sixforwards; failure preserved.42tests14.11s,five-file Ruff/format,three-module mypy,independent25output/277source/four-case equations/56score checks pass.Fixed first2.25,profiled2.75,pixel residual4.1130%/4.5344%; adjacent2.25remains close,no unique recovery. Bilingual figures/overall report delivered,default fiveTe/1080/A/B unchanged.Next proposal:saved branch/band residual attribution,no newscience this turn;Solhigh.No newgates/commit/push.[Guide](m2/m2_local_temperature_nodes.en.md).

以下C2失败等记录为历史，实际完成状态以上述最新交付及成功manifest为准。

C1完成/C2失败/C3未运行：新增两节点工作流与请求通过34测试/12.77秒和静态；正式v0.1.0第二温度重复新建诊断CSV失败。实际160平均/28基态复用/2CR/2完整正演，188系数和首80诊断保存；最终4组数组及C3未生成，尚未科学验收。额度93%按规则停止，失败/源码快照已保存，不重跑。下一步修CSV/分节点检查点并测试，评估复用已有数据后补齐；推荐Sol高推理。[检查点](../reports/m2_local_nodes_failure_20261026_v0.1.0/checkpoint.json)。旧A/B不改，无commit/push。

C1complete/C2failed/C3notrun:34tests/12.77s/static pass;formalv0.1.0 failed on second exclusive diagnostic CSV write.Actual160averages/28ground reuses/twoCR/twofullforwards;188rates/first80diagnostics saved.Final four-case arrays/C3 missing,no scientific acceptance.Quota93%stop,failed/source checkpoint retained.No replay.Next:fix writes/checkpoints,regression test,inspect reuse before filling missing results;Solhigh.[Checkpoint](../reports/m2_local_nodes_failure_20261026_v0.1.0/checkpoint.json).A/Bintact,no commit/push.

本轮完成局部节点就绪核对与总体报告：2.25/2.75各14条精确基态fine值已保存，34逐级/6混合截面可复用；267来源通过。两节点完整库存尚未计算，默认五Te入口实际拒绝。下一C1–C3计划160新平均/4CR/4完整正演，固定ne/β，不扩默认或全参数库；本轮0科学计算、无pytest/生产改动/门槛调整/commit/push。脚本首次根路径导入失败保留，PYTHONPATH后通过。软件主链已接通，A2.5/B留出完成，当前重心为温度覆盖、数据/闭合与可辨识性；项目整体仍在推进。下一步C薄工作流和一次正式计算，推荐Sol高推理。[中文总体进度与方案](m2/m2_local_nodes_plan_20261026.zh.md) · [English](m2/m2_local_nodes_plan_20261026.en.md) · [审计](../reports/m2_local_nodes_readiness_20261026_v0.1.0/audit.json)。

Local-node readiness/overall report complete:14exact groundfine rows per2.25/2.75,34stepwise/sixmixing sources reusable,267bindings pass.Complete new nodes not calculated/default rejects.NextC1–C3:160new averages/fourCR/fourfullforwards,fixedne/betas,no default/fullgrid expansion.This slice:zeroscience,no pytest/production/gate/git changes.Initial root-import failure retained,resolved with PYTHONPATH.Software chain/A2.5/Bholdout complete;whole project continues through coverage,closure/data and recoverability.Next:thin workflow/formal nodes,Solhigh.[Plan/status](m2/m2_local_nodes_plan_20261026.en.md).

B1–B3完成：Te2.5保存期望对旧五节点、同ne=1e16/β=.01/.1/同政策的确定性留出比较。40分数/8排名/20解析亮度投影，4.057秒，0新平均/CR/传播/噪声/物理参数优化。固定幅度首位均2eV，补偿后均3eV；像素相对L2 zero_onset .7754→.07984、clipped_table .7738→.08834。补偿2eV仍近（.08520/.09257），不宣称唯一温度或恢复库外2.5。17测试/19.01秒、4文件Ruff/format、2源文件mypy及40分数/8排名/255来源/9输出独立核验通过，PNG已检查。旧输入/服务不改、无新门槛/commit/push。下一建议2–3eV局部直接节点扩展草案，先核对2.25/2.75来源与工作量，不自动开算；Sol高推理。[中文](m2/m2_te2p5_holdout.zh.md) · [English](m2/m2_te2p5_holdout.en.md) · [核验](../reports/m2_te2p5_holdout_check_20261026_v0.1.0/verification.json)。

B1–B3 complete:deterministic savedTe2.5 holdout against five nodes at fixedne/betas/samepolicy.40scores/eight rankings/20analytic projections,4.057s,zero newrates/CR/forwards/noise/physical optimization.Fixed first2eV changes to profiled3eV,pixel relativeL2 .7754→.07984/.7738→.08834;profiled2eV remains close(.08520/.09257).No unique/recovered2.5 claim.17tests/19.01s,static checks and independent40score/eight-ranking/255source/nine-output verification passed;PNGs inspected.Frozen inputs/services intact,no newgate/commit/push.Next proposal:direct local-node extension draft between2and3eV,first inspect2.25/2.75sources/work;not started,Solhigh.[Guide](m2/m2_te2p5_holdout.en.md).

以下为上轮检查点，已由上述B交付承接：

B1–B3已获“下一步”授权，计划为保存Te2.5谱对旧五节点的固定ne/β确定性留出比较，分离固定亮度与暗计数扣除后的亮度补偿距离。额度查询无法读取，按既有规则保存计划后停止，不重试；本轮无实现/测试/科学计算，A结果未改，刷新时间未知。恢复后先查询额度、核对同条件来源/API，再实施，不重跑A、不新增判定门槛。推荐Sol高推理。细目见双语engineering_audit计划。

B1–B3 authorized by the next-step request: deterministic saved Te2.5 versus five-node comparison at fixed ne/betas, separating fixed brightness and dark-subtracted brightness projection. Quota could not be read; checkpoint saved and stopped without retry. No implementation/tests/scientific calculations; A unchanged, reset time unknown. Resume with quota and matching-source/API inspection, not an A replay or new threshold. Recommend Sol high; details in the bilingual engineering audit plan.

A1–A3完成：用户所选Te＝2.5 eV单节点直接正演交付，14基态精确复用、80新平均、两政策各139过程/1CR/1完整源谱及仪器，0随机噪声/拟合。成功v0.1.1耗时35.934秒；初版重复onset诊断字段失败保留，合计81平均。9测试/5.47秒、4文件Ruff/format、2源文件mypy通过；15输出/169来源及矩阵/布居/辐亮度/积分核验通过，源谱积分误差约2.22e-16，PNG查看。无新门槛/默认提升/连续Te反演；未独立重积分80条或全库/CI，34/40逐级、外给β/unreviewed边界保留。授权A已完成，下一建议2.5对旧五节点确定性留出谱形比较，未启动，推荐Sol高推理。[中文说明](m2/m2_te2p5_forward.zh.md) · [English](m2/m2_te2p5_forward.en.md) · [核验](../reports/m2_te2p5_verification_20261025_v0.1.0/verification.json)。不commit/push。

A1–A3 complete: human-selected direct Te2.5 forward,14 exact ground reuses/80 new averages/two139-process CR and full forwards/zero noise or fits. Successfulv0.1.1:35.934s; initial duplicate-onset serialization failure retained,total81averages. Nine tests/5.47s,four-file Ruff/format,two-source mypy passed;15outputs/169sources and saved matrix/population/radiance/integral checks passed,source integral error~2.22e-16,PNG inspected.No new gates/default promotion/continuousTe inversion.No independent80-rate reintegration/fullsuite/CI;34of40stepwise,externalbetas/unreviewed limits remain.Aauthorized scopecomplete; proposed deterministic2.5 holdout comparison notstarted,Solhigh.No commit/push.

U1–U3完成：当前物理覆盖/边界与扩展草案已中英交付，含机制图/覆盖矩阵。7研究manifest/输出/298来源只读核验通过，28文档链接、22实现指纹记录，原T4/T5正式计数和31/40贴边确认。当前15态/139过程/29线，完整Te仅1/2/3/4/5；34/40逐级、指定β及闭合缺项保留。推荐A先做2.5eV单节点直接正演；14基态已有精确值，计划80逐级/混合新平均，但尚未执行。B数据/C闭合作为备选已提问待用户优先选择，不自行开算。0新物理/拟合，无pytest/全库/CI或新门槛/commit/push。[中文](m2/m2_physics_coverage_20261025.zh.md) · [English](m2/m2_physics_coverage_20261025.en.md) · [证据](../reports/m2_physics_coverage_20261025_v0.1.0/audit.json)。推荐Sol高推理。

U1–U3complete:bilingual physics coverage/limits/extension draft,mechanism diagram/matrix.7saved reports/outputs/298sources pass,28links/22implementation identities recorded;originalT4/T5counts and31of40boundary cases confirmed.Current15states/139processes/29lines,onlyfivecompleteTe nodes,34/40stepwise/externalbeta/closure gaps retained.PreferredA2.5eVdirect single-node forward:14ground rows exist,planned80newexcited averages,not executed.Bdata/Cclosure pending human preference.Zero newphysics/fits,no pytest/fullsuite/CI/gates/commit/push.Sol high.

T1–T3完成：新API/CLI可核验保存结果并生成新历史配置，拒绝覆盖/越界/来源漂移。10测试/22.06秒及静态通过，真实生成2行配置由原消费者读回；313旧记录/live配置不变，0新拟合/物理/重启。现有history服务保留。[中文](m2/m2_history_registration.zh.md) · [English](m2/m2_history_registration.en.md) · [新配置](../configs/m2_retrieval_history_generated_20261025_v0.1.0.json) · [证据](../reports/m2_history_registration_evidence_20261025_v0.1.0/verification.json)。S阶段因额度审批未执行的文档已补齐，原浏览器增量快照误记保留并完整补证。原研究T4/T5已有正式交付，不能按旧勾选重算。下一只读物理覆盖/缺口盘点与扩展草案，推荐Sol高推理。无新门槛/commit/push；全库/CI/安装/跨平台未测。

T1–T3complete:fresh verified history-config API/CLI,10tests/22.06s/static,actual2entry consumer readback,313oldrecords/liveconfig unchanged,zero fits/physics/restarts.[English](m2/m2_history_registration.en.md).Quota-blocked Sdocs closed;incremental snapshot flag retained/corrected.OriginalresearchT4/T5 already delivered,no stale-checkbox replay.Nextread-only physics coverage/gap review/extension proposal,Sol high.No gates/commit/push/fullsuite/CI/installed/crossplatform.

S1–S3交付：保存检索只读历史可在新进程重开两份旧结果，0新增模拟/检索/拟合。10测试/23.35秒、静态、7页面/20下载/403/405/409、313保护记录通过。旧R正常停止，history exec31335保留。[中文历史](http://127.0.0.1:8770/history/index.zh.html) · [中英说明](m2/m2_retrieval_history.zh.md) · [HTTP](../reports/m2_history_platform_evidence_20261025_v0.1.0/http.json)。原浏览器中文字段从增量快照误记false，完整快照已补证；旧记录保留。上轮文档写入额度审批失败未执行，本轮恢复后收尾。启动193.380秒/加载延迟保留，全库/CI/安装/移动端/控制台未测。下一T登记配置生成命令；推荐Sol中等推理，无新门槛/commit/push。

S1–S3delivered:two saved results reopened/zero newjobs orfits.10tests/23.35s/static/7pages20downloads403405409/313records pass.OldRnormalstop,history exec31335retained.Chinese incremental-snapshot flag corrected with full evidence,original retained.Prior quota review prevented documentation write;now closed.Startup193.380s/latency remains,fullsuite/CI/installed/mobile/console notrun.NextTfresh registry generator,Sol medium,no gates/commit/push.

R1–R3完成：已完成模拟→页面异步检索→温度/参数/残差/下载的应用闭环可用。真实验收发现并以两行JS修正任务标签停留排队，旧源码和首结果保留；修正版v0.1.1/exec11684运行。[中文页面](http://127.0.0.1:8770/retrieval/index.zh.html)。首/修正版各1检索6.247/5.457秒，共2160拟合，0新正演/CR/噪声；Te3eV/SSE252.2343112，ne/β非唯一恢复。修正后13测试/20.41秒和静态通过（此前45测试不重复累计）；真实中英/图/自动标签、10HTTP下载、403/405/409与299保护记录核验通过。旧H/首R正常停止，当前服务保留；启动约141秒，全库/CI/安装/移动端/控制台未测。[中文说明](m2/m2_retrieval_platform.zh.md) · [English](m2/m2_retrieval_platform.en.md) · [HTTP](../reports/m2_retrieval_platform_evidence_20261025_v0.1.0/http.corrected.json)。下一S1–S3保存检索只读历史浏览，避免重启后为查看旧结果重新拟合；推荐Sol高推理，无新门槛/commit/push。

R1–R3complete:simulation→async page retrieval→parameters/residuals/downloads.Browser-found stale task option corrected in2JS lines,original source/firstresult retained.Currentv0.1.1/exec11684running.Two versions eachone1080fit retrieval6.247/5.457s,zero newphysics/noise.TopTe3eV/SSE252.2343112,nuisance parameters not uniquely recovered.Postfix13tests/static and realbilingual/plots/autolabel,10downloads,403/405/409,299protectedrecords pass.OldH/firstRnormally stopped,currentretained.Startup~141s,fullsuite/CI/installed/mobile/console notrun.NextS1–S3read-only saved retrieval history,no fitting to reopen;recommendSol high,no newgates/commit/push.

R1/R2代码与夹具HTTP完成，R3真实平台/浏览器待验：新增单任务队列、来源ID选择、中英页面/参数SSE残差下载与保护。45定向测试通过/73.03秒、mypy4模块、Ruff7文件通过并格式化；初始来源夹具布局和旧Windows提前拒绝正文问题已修正，不改生产规则。随后额度查询无法读取，按用户规则保存停止，未重试、未新算/换服务；旧H完整身份/空闲已确认仍运行。下一步先查额度后接R3，不重做Q/R1/R2。[中文](m2/m2_retrieval_platform.zh.md) · [English](m2/m2_retrieval_platform.en.md)。推荐Sol高推理，无新门槛/commit/push。

R1/R2implementation+fixtureHTTP complete,R3realplatform/browser pending.45tests/73.03s,mypy4modules,Ruff7files/formatting.Fixture source overlap and oldWindows pre-body rejection corrected without production changes.Quota query then unavailable;checkpoint/stop,no retry/newscience/session replacement.OldHidentity+idle confirmed,stillrunning.Nextquota then R3,noQ/R1/R2repeat.RecommendSol high,no gates/commit/push.

Q1–Q3完成：保存模拟→原多曝光检索→参数/残差闭环。一次1080候选/6.231秒、366有效测量，Te首位3eV/SSE252.2343112；ne1e16/β0.01/1未恢复合成ne2e16/β0.01/0.1，明确补偿限制。18测试/11.36秒、静态、1080分数独立复算与279来源/9输出hash通过，PNG已查看；零新正演/CR/噪声，H服务未改。[中文说明](m2/m2_demo_retrieval.zh.md) · [结果图](../reports/m2_demo_retrieval_20261025_v0.1.0/retrieval.png) · [核验](../reports/m2_demo_retrieval_evidence_20261025_v0.1.0/verification.json)。未全库/CI/安装/新页面测试。下一R1–R3接入现有模拟任务页面的异步检索与结果展示，不重跑Q；推荐Sol高推理，无新门槛/commit/push。

Q1–Q3 delivered:saved simulation→original multiexposure retrieval→parameters/residuals.1080templates/6.231s,366measurements,topTe3eV/SSE252.2343112;selectedne1e16/betas0.01/1 differ from syntheticne2e16/betas0.01/0.1.18tests/11.36s/static/exact independent1080scores and279source/9output hashes pass;PNG inspected,zero newphysics/noise,Hserver unchanged.[English guide](m2/m2_demo_retrieval.en.md).Fullsuite/CI/installed/newUI not run.NextR1–R3:existing simulation page async retrieval/results,no repeatQ;recommendSol high,no newgates/commit/push.

当前交付H1–H3：M2保存温度排序、原始SSE/补偿剖面、已知β理想对照已接入统一页，7原图、39下载，中英同版式。298来源核验；P/K8案例与C80子集身份一致；26测试/29.86秒、静态及实际HTTP/浏览器通过，6代表下载字节一致、9原文件哈希不变、405/409/403、0新计算。隐藏webview初次挂载失败后可见视图验证成功。原G会话正常关闭，H新会话保留：[中文诊断](http://127.0.0.1:8770/inversion/index.zh.html) · [中英说明](m2/m2_saved_inversion.zh.md) · [HTTP](../reports/m2_inversion_platform_evidence_20261025_v0.1.0/http.json)。后续Q1–Q3接入已有模拟任务→多曝光检索，先核对观测合同，再最小适配和一次保存任务闭环，不训练/重跑物理/新增门槛；按已授权主线连续推进。推荐Sol高推理，无commit/push。

H1–H3delivered:savedM2rankings/rawSSE/compensation/idealbeta control integrated,bilingual7figures/39downloads.298sources,8P/KexactC80subset,26tests/29.86s/static/realHTTP/browser pass,sixdownloads byte-identical,ninefiles unchanged,405/409/403,zeroscience.Hiddenview attachment failure recovered visibly.OldGsession normally stopped,Hretained.[English guide](m2/m2_saved_inversion.en.md).NextQ1–Q3:savedM2job→existing multiexposure retrieval,contractcheck/minimaladapter/one savedjob loop,no training/newphysicalreplay/newgate;continuous authorized mainline.RecommendSol high,no commit/push.

当前交付G1–G3：五温度保存谱已接入统一平台，两幅校正图、五行数值、中英解释与11下载；原计算/图文件不改、零新正演。20测试/14.86秒、静态通过；实际HTTP/浏览器通过，两PNG/CSV/NPZ字节一致，405/409/403拒绝，6原文件哈希不变，0任务。服务保留运行：[中文对比](http://127.0.0.1:8770/comparison/index.zh.html) · [说明](m2/m2_saved_comparison.zh.md) · [HTTP](../reports/m2_comparison_platform_evidence_20261025_v0.1.0/http.json)。夜间automation-4已去掉片段级等待，原时段/线程/ACTIVE保留；已知23:03唤醒因旧规则退出，完整历史不可读，未来触发待验证，不推断休眠。[排查](notes/night_automation_20261025.zh.md)。下步H1–H3核对并只读展示已有M2温度排序/参数补偿诊断，继续既定主线，不待每片再授权；不新增门槛/重算/扩大旧来源兼容，推荐Sol高推理。无commit/push。

G1–G3 delivered:saved five-temperature comparison integrated,two corrected figures,five-row table,bilingual explanations/11downloads.No frozen edits/newforwards.20tests/14.86s/static/actualHTTP/browser pass,twoPNG/CSV/NPZbyte identity,405/409/403,six historical hashes unchanged,zerojobs.Service retained.[English guide](m2/m2_saved_comparison.en.md).Automation-4 slice-wait removed,night schedule/thread/ACTIVE retained.Known23:03wake stopped under old rule,full history unreadable/futuretrigger unverified,no sleep inference.[Review](notes/night_automation_20261025.en.md).NextH1–H3:check/present savedM2rankings/compensation diagnoses,continue agreed mainline without per-slice reauthorization.No new gates/recomputation/legacy expansion;recommendSol high.No commit/push.

最新切片PERF1–PERF3完成：新并行核验入口保留原逐记录完整检查，无缓存，旧冻结代码/清单不改。957来源函数计时5.83→2.11秒；实际HTTP状态18.47→11.07、归档6.07→4.37、诊断下载12.02→9.91秒，M2目录13.73→14.67秒未改善。单轮缓存/负载未控制，不宣称全面加速。23测试/25.96秒及静态通过，实际三端口运行、403/409/下载一致、正常停止退出0/端口释放、0新任务。4旧条目仍blocked。下一步建议把已有五温度对比接入统一页面，不重算，未开始；推荐Sol中高推理。[中英说明](m2/m2_parallel_source_checks.zh.md) · [HTTP](../reports/m2_parallel_platform_evidence_20261024_v0.1.0/http.json) · [停止](../reports/m2_parallel_platform_evidence_20261024_v0.1.0/shutdown.json)。无commit/push。

Latest PERF1–PERF3 complete:new parallel entry retains original full per-record checks,no cache/frozen edits.Checker5.83→2.11s;HTTP metadata18.47→11.07,archive6.07→4.37,download12.02→9.91s;M2catalog13.73→14.67s,no improvement.Single-run uncontrolled cache/load,no universal speedup.23tests/25.96s/static passed.Real3ports,403/409/byte-identical download,normalstop/exit0/portsreleased,zeroscience.4legacy entries remain blocked.Next proposal:saved five-temperature comparison in unified page,not started;recommendSol medium-high.[English](m2/m2_parallel_source_checks.en.md).No commit/push.

当前交付：F2b及F1–F3统一平台接入完成。用户在草案后要求继续，已落地限定F2b-G1；新脚本Start-ArSpecTwin-M2-Unified.ps1使用独立兼容清单，原CLI SHA及旧清单保持。23测试/34.74秒，Ruff/格式、mypy3模块、启动器语法通过；实际三端口启动，浏览器首页/M2中英就绪，历史CSV字节一致；错误来源403/非法Te409，0新任务，975绑定独立核验。停止200、退出0、stopped及三端口释放。首HTTP验证脚本字段误读已保留失败并由接续脚本完成剩余检查。归档14项：10登记通过、4保持blocked；接口约6–18秒，性能未优化。未运行全库/CI/安装/新物理任务/所有M1写流程，无commit/push。[中文说明](m2/m2_archive_compatibility.zh.md) · [English](m2/m2_archive_compatibility.en.md) · [HTTP](../reports/m2_unified_platform_evidence_20261024_v0.1.0/http.json) · [停止](../reports/m2_unified_platform_evidence_20261024_v0.1.0/shutdown.json)。下一步建议缩短重复核验开销，保留内容校验；未扩大4旧条目兼容范围，推荐Sol高推理。

Current delivery:F2b and F1–F3 unified entry complete under approved continuation of scopedF2b-G1.New Start-ArSpecTwin-M2-Unified.ps1 uses independent inventory with originalCLI SHA/old manifests retained.23tests/34.74s,Ruff/format,mypy3modules,launcher syntax passed.Real3ports,bilingual home/M2-ready browser,byte-identical historicalCSV,badOrigin403/invalidTe409,zerojobs,975bindings independently verified.Normalstop200,exit0,stopped/ports released.Initial HTTP script field error retained;continuation completed remaining checks.Archive14:10registered/4blocked;endpoints6–18s,performance not optimized.No fullsuite/CI/install/newscience/allM1writes,no commit/push.Next proposal:reduce repeated-check overhead while preserving content checks;no expanded legacy compatibility.RecommendSol high.[Guide](m2/m2_archive_compatibility.en.md).

最新F2b来源核验：额度恢复后完成两前置清单1307条来源记录、33输出核验，唯一漂移为历史CLI；找到原SHA逐字节一致的旧版并保存独立快照。审计脚本、独立重核、原入口拒绝漂移及重复运行拒绝覆盖均完成；未改运行代码/旧清单/校验，未重算或启动统一平台。F2b仍未完成；[来源位置兼容准入草案F2b-G1](m2/m2_archive_compatibility_draft.zh.md)待用户确认后实施。下一步兼容清单/定向测试/统一接入；推荐Sol高推理。[证据](../reports/m2_archive_provenance_audit_20261024_v0.1.0/verification.json)。

Latest F2b audit:quota restored;1307source occurrences and33outputs checked in two prerequisites.Only historicalCLI drift;an exact old-SHA copy is retained independently.Audit,independent checks,original admission rejection and no-overwrite rejection completed.No runtime/old-manifest/gate changes,science or unified startup.F2b incomplete;[source-location admission draftF2b-G1](m2/m2_archive_compatibility_draft.en.md) awaits approval.Next:compatibility manifest/focused tests/unified integration;recommendSol high.[Evidence](../reports/m2_archive_provenance_audit_20261024_v0.1.0/verification.json).

续接检查点：本轮5小时额度已用95%，完成来源迁移入口的只读核对后停止；F2b仍未完成，代码及旧清单不改，未运行迁移/模拟/新测试。现有context identity仍声明旧新关系not_proven，不能直接用于替换旧CLI绑定。预计2026-10-24北京时间17:16:01额度刷新；自动续跑仍遵守23:00–08:00窗口。下一步核对历史CLI快照及全部漂移项，再确定兼容方案；推荐Sol高推理。[检查点](../tasks/engineering_audit_20261023.md)。

Continuation checkpoint:5h quota95%used; stopped after read-only migration-entry inspection.F2b incomplete,no code/old-manifest edits or migration/simulation/new tests.Context identity still says legacy relation not_proven.Reset expected2026-10-24 17:16:01Asia/Shanghai;automatic continuation remains23:00–08:00.Next:historicalCLI snapshot/all-drift inspection before compatibility implementation;recommendSol high.[Checkpoint](../tasks/engineering_audit_20261023.en.md).

M2页面F1/F2a/F3完成：新增严格参数表单、单任务子进程队列、状态、实际谱图及11文件下载，独立8780入口已启动。浏览器实际提交Te3 eV、ne2e16、0.02/0.2 s，9.264秒完成1 CR/完整传播、2噪声帧，峰值834/8343且无饱和。27测试、Ruff/格式、mypy4新增模块、PowerShell语法与实际282来源/11下载核验通过。原统一归档模式F2b受历史cli.py来源hash绑定阻断；未改旧清单或放宽校验，当前不能宣称统一联动可用。[中文启动说明](m2/m2_platform.zh.md) · [English](m2/m2_platform.en.md) · [证据](../tasks/engineering_audit_20261023.md)。下一步限定核对历史CLI绑定及版本化迁移再完成F2b，不重算旧科研结果；推荐Sol高推理。未commit/push。

M2 page F1/F2a/F3 complete: strict form,single-job subprocess queue,status,actual figure and11downloads; standalone8780active. Browser-submittedTe3eV,ne2e16,0.02/0.2s completed9.264s,1CR/full forward,2noisy frames,peaks834/8343,no saturation.27tests,Ruff/format,mypy4new modules,PowerShell syntax and actual282source/11download checks pass. Unified archive F2b remains blocked by historical cli.py source hash; no old-manifest edits or relaxed checks. [Guide](m2/m2_platform.en.md) · [evidence](../tasks/engineering_audit_20261023.en.md).Next:narrow historical-binding/versioned migration inspection to finishF2b without old scientific recomputation;recommendSol high.No commit/push.

固定ne/β的Te=1–5 eV谱形演示E1–E3完成：48.652秒，4新CR/完整正演/噪声帧，复用原3 eV、0.1 s帧。五温度峰值0.127/137.82/2056.05/9127.59/23554.59 counts，均无饱和；811.5311/750.3869 nm线强比1.055→3.071，归一化后仍有相对线强变化。41测试、Ruff/格式、mypy323源及279来源/56输出独立核验通过。原log自动显示范围过宽，冻结原图保留，另导出明确上下界展示及29线占比热图，无正演重算。[中文说明与图](m2/m2_temperature_demo_comparison.zh.md) · [英文](m2/m2_temperature_demo_comparison.en.md) · [证据](../tasks/engineering_audit_20261023.md)。下一步检查现有模拟页面/任务接口并接入M2配置、状态及预览；推荐Sol中高推理，无新门槛或commit/push。

Fixed-ne/beta Te1–5eV demonstration E1–E3 completed:48.652s,4newCR/full forwards/noisy frames, existing3eV0.1s frame reused. Peaks0.127/137.82/2056.05/9127.59/23554.59counts, no saturation;811.5311/750.3869nm ratio1.055→3.071 shows relative-line changes after normalization.41tests,Ruff/format,mypy323sources and independent279source/56output checks pass. Original automatic log range too broad; preserve frozen figure and derive explicit-limit display/line-fraction heatmap without rerunning forwards. [Guide/figures](m2/m2_temperature_demo_comparison.en.md) · [evidence](../tasks/engineering_audit_20261023.en.md). Next: inspect platform simulation page/job interfaces and connect M2 config/status/preview;recommendSol medium-high.No new gates or commit/push.

可配置模拟演示D1–D3已完成：JSON可设置已有Te节点、连续ne/β、曝光和种子，独立命令保存15态、29线、本征谱及8192像素全部期望/ADC帧。默认3 eV运行9.472秒，1次CR/完整正演及3噪声帧；0.01/0.1/1 s峰值约206/2056/20560 counts，均无饱和。23测试、Ruff/格式、mypy323源和独立266来源/10输出核验通过；图已目视核对，未重复剖面或完整正演。[中文说明](m2/m2_simulation_demo.zh.md) · [图与结果](../reports/m2_simulation_demo_20261024_v0.1.0/results.zh.md) · [证据](../tasks/engineering_audit_20261023.md)。下一步同一入口的Te=1–5 eV固定ne/β并列谱形演示；推荐Sol中高推理。未新增门槛、未commit/push。

Configurable simulation demo D1–D3 completed: JSON controls existing Te nodes, continuous ne/beta, exposures and seed; independent command saves15states/29lines/intrinsic spectra/all8192pixel mean/ADC frames. Default3eV run9.472s,1CR/1full forward/3noisy frames;0.01/0.1/1s peaks206/2056/20560counts, no saturation.23tests,Ruff/format,mypy323sources and independent266source/10output verification pass; PNG inspected without repeating profiles/full forward. [English guide](m2/m2_simulation_demo.en.md) · [results](../reports/m2_simulation_demo_20261024_v0.1.0/results.en.md) · [evidence](../tasks/engineering_audit_20261023.en.md). Next: fixed-ne/beta Te1–5eV spectrum comparison through the same entry; recommend Sol medium-high. No new gates or commit/push.

低Te曝光设计L1–L3已完成，本轮补齐上轮被额度审批阻止的日志：12设计/18期望帧/456评分，7.356秒，无新CR或噪声。弱谱1.01→101 s名义峰值SNR0.319→8.927且无饱和；亮谱单帧窗口179→134，短帧联合保留183，但信息不随曝光单调增。22测试、静态及300来源/15输出独立核验通过。[中文](../reports/m2_density_exposure_design_20261024_v0.1.1/results.zh.md) · [English](../reports/m2_density_exposure_design_20261024_v0.1.1/results.en.md)。当前转入JSON配置驱动的独立模拟演示D1–D3；不重跑曝光/剖面分析，不改默认入口。

Low-Te exposure design L1–L3 completed; closing logs delayed by quota approval failure.12designs/18means/456scores,7.356s,no newCR/noise.Weak nominal peakSNR0.319→8.927 without saturation;bright single wavelengths179→134,joint retains183,but information is non-monotonic.22tests,static checks and300source/15output verification passed.Current work:D1–D3 standalone JSON-driven simulation demo,without rerunning exposure/profiles or changing default entries.

β已知条件对照K1–K3完成：8组×19节点×2政策=304CR/评分、152逐节点比较，8.800秒，0新优化/速率平均/噪声。heldout-18含噪双曝光密度SSE跨度由自由β的0.39434增为已知β的9573.278；heldout-10仅由0.00021235增为0.031027，仍不足以稳定定位密度。β真值固定仅作理想条件对照，非盲反演或实验精度；Te沿用原选择。25测试、Ruff/格式、mypy322源及全部数值/284来源/13输出hash独立核验通过。[中文](../reports/m2_fixed_beta_control_20261024_v0.1.0/results.zh.md) · [English](../reports/m2_fixed_beta_control_20261024_v0.1.0/results.en.md) · [证据](../tasks/engineering_audit_20261023.md)。下一步低Te曝光/饱和信息权衡，不重复剖面诊断；推荐Sol高推理。

Known-beta control K1–K3 completed: eight groups × 19 nodes × two policies = 304 CR/scores, 152 comparisons, 8.800 s; zero new optimization/rate averages/noise. Noisy joint heldout-18 density SSE span grows from 0.39434 (free betas) to 9573.278 (known betas), whereas heldout-10 grows only from 0.00021235 to 0.031027 and still poorly locates density. True-beta fixing is an ideal control, not blind/experimental performance; retain previous Te selections. 25 tests, Ruff/format, mypy322 sources and independent all-number/284-source/13-output checks passed. [Evidence](../tasks/engineering_audit_20261023.en.md). Next: low-Te exposure/saturation information trade-off, no repeat profiling; recommend Sol high.

参数局部剖面诊断完成：heldout-10/18共8组，456节点、1,824尝试、41,186CR，48.873秒；两政策/两初值，固定观测选出的Te。heldout-10含噪双曝光密度扫描两数量级，允许β/亮度补偿后SSE跨度仅0.00021235（最低104.858214）；含噪单曝光仍在错选5 eV下诊断，未宣称纠正错温。保存四幅图、全部尝试、边界外零β网格基线与检查点。20测试、Ruff/格式、mypy322源及全部分数/来源独立核验通过。[中文图文](../reports/m2_parameter_profiles_20261024_v0.1.0/results.zh.md) · [数值解释与证据](../tasks/engineering_audit_20261023.md)。下一步β固定/自由的合成条件对照，使用线性ΔSSE图；推荐Sol高推理。

Local parameter profiles completed: eight heldout-10/18 groups, 456 nodes, 1,824 attempts, 41,186 CR evaluations, 48.873 s. Two policies/two starts at the previously selected Te. Noisy joint heldout-10 spans two density decades but SSE changes only 0.00021235 (minimum 104.858214) after beta/brightness compensation. Noisy single profiles retain the incorrect selected 5 eV; no corrected-temperature claim. Four figures, all attempts, separate zero-beta grid baselines and checkpoints saved. 20 tests, Ruff/format, mypy322 sources and independent scores/hashes passed. [English figures](../reports/m2_parameter_profiles_20261024_v0.1.0/results.en.md) · [numerical interpretation/evidence](../tasks/engineering_audit_20261023.en.md). Next: synthetic fixed/free-beta control with linear delta-SSE; recommend Sol high.

固定Te连续ne/β精修完成：80组十线观测、800局部尝试、25,835次CR，26.588秒。期望双/单温度首位均19→20/20；含噪双19→20/20、单17→19/20，消除heldout-18无噪声错温。40组含噪解中31组贴搜索边界，不能据温度排序宣称ne/β唯一恢复；Te仍限于1/2/3/4/5 eV。35测试、Ruff/格式、mypy321源通过；独立重算800分数/400温度行/80排序及251来源、10输出hash通过。[中文](../reports/m2_continuous_refinement_20261023_v0.1.0/results.zh.md) · [English](../reports/m2_continuous_refinement_20261023_v0.1.0/results.en.md) · [边界与验证记录](../tasks/engineering_audit_20261023.md)。下一步参数可辨识性与原始剖面SSE，不新增未经确认的门槛；推荐Sol高推理。

Fixed-Te continuous density/beta refinement complete: 80 ten-line groups, 800 local attempts, 25,835 CR evaluations, 26.588 s. Mean joint/single top-Te matches 19→20/20; noisy joint 19→20/20, single 17→19/20. Mean heldout-18 error corrected. However, 31/40 noisy selections lie on search boundaries, so temperature ranking is not unique nuisance-parameter recovery; Te remains restricted to 1/2/3/4/5 eV. 35 tests, Ruff/format and mypy for 321 sources passed; independent recomputation of all scores/rankings and 251 source/10 output hashes passed. [Limitations and evidence](../tasks/engineering_audit_20261023.en.md). Next: identifiability/raw profile SSE, with no unapproved gates; recommend Sol, high reasoning.

未入库ne/β检索完成：20独立CR与完整正演、60噪声帧、160排序/172,800拟合，43.565秒。期望十线双/单均19/20、两线均11/20；含噪双十线19/20、单十线17/20、双两线8/20、单两线11/20。heldout-18无噪声十线也把5eV排为4eV，暴露离散参数覆盖失配；Te仍在原节点。39测试、Ruff/格式、mypy320源及全部CR/分数核验通过。[中文](../reports/m2_heldout_retrieval_20261023_v0.1.0/results.zh.md) · [English](../reports/m2_heldout_retrieval_20261023_v0.1.0/results.en.md)。下一步固定Te下连续ne/β精修；推荐Sol高推理。

Held-out density/beta retrieval complete:20independentCR/full forwards,60noisy frames,160rankings/172,800fits,43.565s.Mean ten-line joint/single19/20,two-line11/20;noisy joint ten19/20,single ten17/20,joint two8/20,single two11/20.Mean heldout-18ranks4eV instead of5eV,exposing discrete nuisance-grid mismatch.Te remains on existing nodes.39tests,Ruff/format,mypy320sources and independentCR/all-score checks passed.Next:continuous density/beta refinement at fixedTe;recommendSol high.

1080点像素候选库完成：29条原数值仪器响应线性组合生成1080×8192计数率，包含带外支线；与8个旧完整正演最大相对像素差1.11e-15。39.745秒完成建库及64检索/69,120拟合。含噪全库两线双/单曝光均6/8温度首位正确，十线双8/8、单7/8；仅库内单帧演示。34测试、Ruff/格式、mypy319源和全部分数独立核验通过。[中文](../reports/m2_full_pixel_library_20261023_v0.1.0/results.zh.md) · [English](../reports/m2_full_pixel_library_20261023_v0.1.0/results.en.md)。下一步离网格ne/β独立CR生成未入库查询；推荐Sol高推理。

1080-case pixel library completed:29numerical line responses assemble1080×8192rates,including out-of-band branches;max relative pixel difference1.11e-15 versus8full forwards.39.745s for building/64retrievals/69,120fits.Noisy full-library two-line joint/single6/8,ten-line joint8/8,single7/8;in-library single-realization demo.34tests,Ruff/format,mypy319sources and independent all-score checks passed.Next:off-grid density/betaCR truth and out-of-library synthetic queries;recommendSol high.

多曝光有限库反演入口完成：新增观测计数接口，固定观测掩码/权重、跨帧共享亮度，返回候选温度排序及残差。8候选复用24帧，64检索/512拟合，4.342秒；期望控制全部找回原样品；含噪双曝光两线/十线均8/8，单曝光十线7/8。库内单次演示，不代表准确率。20测试、Ruff/格式、mypy318源和全记录独立核验通过。[中文](../reports/m2_multiexposure_retrieval_20261023_v0.1.0/results.zh.md) · [English](../reports/m2_multiexposure_retrieval_20261023_v0.1.0/results.en.md)。下一步29线响应基底生成1080点候选库；推荐Sol高推理。

Multi-exposure finite-library retrieval implemented:observation-only masks/weights,shared brightness,candidate ranking/residuals.8candidates,24saved frames,64retrievals/512fits,4.342s.Mean controls recover all;noisy joint two/ten8/8,single ten7/8.In-library single-realization demo,not accuracy.20tests,Ruff/format,mypy318sources and independent all-record checks passed.Next:29line response basis for1080candidate means;recommendSol high.

短长曝光联合对照完成：0.01+1 s与1.01 s单帧同积分预算，共24帧/16比较，3.584秒。十线D变化约−0.5%/+2.2%/+17.8%/+38.6%，短帧保留1 s长帧饱和窗口像素0/21/36/43。收益依赖饱和，无饱和案例有额外读噪损失。24测试、Ruff/格式、mypy317源及独立数组/hash核验通过。[中文](../reports/m2_joint_exposure_20261023_v0.1.0/results.zh.md) · [English](../reports/m2_joint_exposure_20261023_v0.1.0/results.en.md)。下一步接入已有反演接口，演示多曝光有限谱库候选排序；推荐Sol高推理。

Joint exposure comparison complete:0.01+1s versus1.01s single at equal integration time,24frames/16comparisons,3.584s.Ten-lineD changes−0.5%/+2.2%/+17.8%/+38.6%;short-only pixels0/21/36/43.Benefit depends on saturation;unsaturated case incurs extra read noise.24tests,Ruff/format,mypy317sources and independent arrays/hashes passed.Next:multi-exposure finite-library ranking through existing inversion interfaces;recommendSol high.

曝光扫描已完成：8工况×5曝光，40帧/40比较，5.968秒；18项定向测试、Ruff/格式、mypy317源与全部保存数组独立核验通过。0.01 s时均无名义饱和；最弱查询1 s峰值SNR诊断5.64，4/5 eV十线1 s剔除43像素且D低于0.1 s。已具备曝光权衡曲线。[中文](../reports/m2_adjacent_exposure_scan_20261023_v0.1.0/results.zh.md) · [English](../reports/m2_adjacent_exposure_scan_20261023_v0.1.0/results.en.md)。下一步短长曝光联合、相同曝光预算对照；推荐Sol中等推理。

Exposure scan completed:8cases×5exposures,40frames/40comparisons,5.968s;18focused tests,Ruff/format,mypy317sources and independent arrays passed.All cases nominally unsaturated at0.01s;weakest query peakSNR diagnostic5.64 at1s;4/5eV ten-line aperture excludes43pixels at1s.Next:joint short/long exposures with equal total-exposure control;recommended modelSol,medium.

当前续步完成：相邻Te代表对的仪器/噪声预览。复用8个CR工况、29支线，8次仪器正演与8帧固定种子噪声，30.095秒；无新速率/CR。十线D为0.06597/3.88612/11.94794/17.84645，饱和剔除0/0/9/17像素；1/2 eV查询峰值3.949 counts，已接近3 counts读噪。52项定向测试、Ruff/格式、mypy317源及保存数组独立核验通过。代表案例而非全库像素分类，D不是误判率。[中文结果](../reports/m2_adjacent_pixel_preview_20261023_v0.1.0/results.zh.md) · [命令与证据](../tasks/engineering_audit_20261023.md)。下一步建议做同8个工况的曝光权衡扫描；工程支线保持暂缓。

Latest continuation completed: eight saved CR cases/all29 branches propagated through the existing instrument, eight seeded noise frames,30.095s,zero new rates/CR. Ten-line D:0.06597/3.88612/11.94794/17.84645;0/0/9/17 saturated pixels excluded. The1/2eV query peaks at3.949counts against3counts read noise.52focused tests,Ruff/format,mypy317sources and independent saved-array checks pass. Representative cases only,not full-library classification or error rates. [English results](../reports/m2_adjacent_pixel_preview_20261023_v0.1.0/results.en.md) · [commands/evidence](../tasks/engineering_audit_20261023.en.md). Next proposed task: exposure trade-offs for these eight cases; engineering expansion remains deferred.

当前科研交付：T4/T5完成。复用1080点，32设置/11,712最近记录/96阈值统计及两幅科学图；正式分析8.449秒，无新CR或速率平均。正β/ne未知/5%规则下，两线近似替代277/244/231/263（各300），十线均0；10%时十线在1/2和4/5 eV仍有34/83条。39项相关测试、Ruff/格式、mypy317源及全记录独立核验通过。仅为条件模型、无噪声有限库结论。[中文结果](../reports/m2_adjacent_temperature_confusion_20261023_v0.1.0/results.zh.md)。工程扩展继续暂缓。

Research delivery: T4/T5 completed;1080 saved points,32settings,11,712nearest records,96threshold rows,two figures;8.449s without new physical solves.39related tests,Ruff/format,mypy317sources and independent all-record checks pass. Results apply to a conditional noiseless finite library. [English results](../reports/m2_adjacent_temperature_confusion_20261023_v0.1.0/results.en.md). Engineering expansion remains deferred.

## 工程整改 R2 / Versioned replay

第183步修复内部wheel构建器的输入清单：从`pyproject.toml`解析全部`tool.setuptools.data-files`，纳入 staging，并把声明目的路径及源SHA纳入wheel精确白名单校验。真实构建完成，337项payload核验通过、未含科研数据；staged安装后`arspec audit context-identity --help`可用。新增回归测试后与context/protocol审计合计34项通过，Ruff与三源码文件mypy通过。pip在此沙箱默认Temp下会失败，改用项目内一次性临时目录完成，并恢复editable环境、`pip check`通过。全库未运行。

第182步新增只读命令`arspec audit context-identity <sidecar> --project-root <root>`，stdout输出JSON，分别列出显式来源核验角色与未提供引用的角色；错误输出stderr并退出1。验证覆盖成功且无文件变化、来源SHA篡改拒绝、解析后路径越界拒绝。27项定向测试、Ruff和mypy通过。未修改真实sidecar；旧身份关系仍为`not_proven`。

第181步按设计契约新增`ContextIdentitySidecarV2`与只读加载器：固定`legacy_relation=not_proven`，保留旧ID，重新验证context-v2角色与ID，并对所有显式`source_ref`执行项目根边界和SHA核验。来源SHA篡改及解析后越界均拒绝。24项定向测试、Ruff、mypy通过。未创建或迁移真实sidecar；下一步加入独立只读CLI显示，仍不得推断旧新ID等价。

第180步将报告接口接入`arspec audit protocol-replay <sidecar> --project-root <root>`，以stdout输出JSON。成功、父协议hash篡改、解析路径越界三类CLI测试通过，且成功路径确认文件集合不变。21项定向测试、Ruff、mypy通过；无真实sidecar，尚无真实来源审计。下一步需在可信v2 sidecar存在后实跑审计；创建旧→新映射前仍须解决历史协议/context来源证据，不做推测迁移。

第179步新增`inspect_protocol_replay_sidecar`与严格审计报告模型：调用只读加载器后返回当前文件绑定核验结果、父协议实际/声明SHA、未解决历史状态、replay状态、来源状态统计及核验文件数；不写文件、不重放validator、不迁移。18项定向测试、Ruff、mypy通过。当前仓库没有protocol-replay sidecar，未生成实际数据审计报告；下一步将该接口接入显式只读CLI输出，仍不接批次计划器。

第178步新增只读sidecar加载入口：验证引用父协议、来源、输入和输出的当前SHA，解析路径后拒绝项目根目录之外的目标，并防止输出解析到父项/输入。第176–178步合计16项定向测试通过，Ruff与mypy通过。Windows不允许当前进程创建真实符号链接（WinError 1314），越界解析通过替身测试；实际Windows symlink场景未验证。加载器不写入、不调用冻结验证器、不迁移批次。下一步让此加载器用于只读审计报告，先不接批次计划器。

第174步完成协议/context迁移总体设计；第175步完成M0字段契约草案：分别定义协议replay和context identity sidecar字段/状态，明确稳定拒绝码，以及context-v2规范JSON预映像（字段顺序、编码、hash输入/排除项）。旧哈希不重签、旧身份不覆盖、跨版本身份默认不等价且exact拒绝继续。仅更新双语文档与日志，未生成JSON Schema、代码或sidecar，未跑测试。下一步：把文档契约转换为机器schema/类型模型并加参考向量契约测试，再实现只读解析器；任何历史映射在无可信快照时仍拒绝。

第166–169步完成三类冻结报告的确定性渲染与版本化重放。第170步将当前代码重建为普通 wheel，
在独立安装前缀中导入并执行当前 v2 模块，31项定向回归全部通过；测试后恢复开发环境 editable 安装。
pixel/summary/branch sidecar 绑定
适配器源码、各父manifest及双语报告哈希；summary和branch另核对其上游baseline身份。验证仅在隔离临时
项目镜像中归一化报告并调用冻结v1验证器，不写原父产物。第169步31项回归通过，覆盖父身份、报告/源码、
source pin及重签输出哈希后的数值篡改拒绝，父目录指纹不变。R2保存产物重放和当前wheel安装态定向回归
均完成；全库和跨平台仍未验证。T4/T5、G1–G3不变。
第171–173步完成只读差异定位：protocol来源绑定当前匹配，历史字节副本未找到；旧计划证明此前cross-batch计划通过，
安装快照的实现版本均一致，但无创建时四项来源快照，context ID漂移根因仍未闭合。未改冻结数据。详情见[执行日志第173步](notes/execution_log.zh.md)及
[报告](notes/engineering_environment_20261023.zh.md)。

## Isolated development environment / 隔离开发环境与安装边界

第164步将原环境损坏问题隔离到新`.venv-engineering-20261023`，没有覆盖`.venv`。
目的：先恢复可用的开发与构建基础。手段：官方PyPI、原版本约束、规范安装pytest，
补齐setuptools/wheel；保留安装报告、下载哈希及普通wheel。pip check、CLI帮助、
wheel构建及mypy313源通过。原数值库不升级，无生产Python源码变更。

普通安装72项中57通过、1失败、14setup error，浏览器按parents[3]查找workflows，
安装布局下路径不存在。这是新确认的发行包缺陷，不是依赖故障。未复制文件到错误
目录或削弱来源检查。按项目既有editable模式安装后同组72通过26.81秒，两个XML
分开保存，不用editable通过替代安装版验收。313个wheel/最初安装源码字节匹配，
355历史保护及T3六个交付哈希不变；旧环境的pip check仍失败，未伪称原环境修复。

[中文说明](notes/engineering_environment_20261023.zh.md) /
[English](notes/engineering_environment_20261023.en.md) /
[机器证据](../reports/engineering_environment_20261023_v0.1.0/execution-receipt.json)。

R1环境/构建子项完成，安装运行子项未完成，R2重放未实现；下一片先版本化修复
资源路径，再处理报告split/arm顺序及篡改拒绝。T4/T5保留，G1–G3未实施；不重跑
全库、不新增正式科研计算，无commit/push。以下为历史。

## Engineering audit and first remediation / 工程审计与首轮整改

第163步按用户要求暂停研究扩展，检查版本管理、配置、测试、环境、构建及结构。
目的：让现有正演成果具备可信的软件交付基础。手段：读取已结束的全库JUnit，
按失败类型定向复现；只修改CI事件键、临时目录忽略和HTTP拒绝测试夹具，不触碰
冻结物理源码/结果/哈希。原研究计划保持，另建已获用户确认的工程整改计划。

原全库2293项中2262通过、30失败、1error、0跳过，耗时4666.094秒；运行期间
源码有变更且收集早于T3新测试，不当作当前源码完整验收。本轮未重跑全库。
已定位一份M1基线报告的split顺序缺陷，规范排序后中英文文本均精确相同；旧协议
哈希确有漂移，cross-batch上下文字段差异仍待查。不重签哈希或绕过来源守卫。

整改相关19项通过15.75秒，整改前4项配置用例及HTTP单例均已观察到失败；稳定
源码下native bridge另10项通过49.76秒。新/改测试Ruff及格式、mypy313源通过。
全库Ruff仍863诊断（reports802、migrations60、workflow1），前后集合一致；没有
新增排除来制造通过。pip check失败，审批后离线wheel检查失败于缺少setuptools。
Git仍0提交/0跟踪文件；没有安装、删除、自动commit/push或远程CI运行。

355旧保护文件及T3六个交付文件哈希不变，T3的158来源/8输出检查通过。科学
进度仍为T1/T2/T3完成、T4/T5未执行，不以本次维护计作新增模拟成果。G1 lint/
档案分层、G2测试分层、G3运行指纹均仅草案，待确认，未调整既有门槛。

[中文审计](notes/engineering_audit_20261023.zh.md) /
[English audit](notes/engineering_audit_20261023.en.md) /
[独立整改计划](../tasks/engineering_audit_20261023.md) /
[执行凭据](../reports/engineering_audit_20261023_v0.1.0/execution-receipt.json)。

下一步建议：确认依赖版本/来源后建立新隔离环境，修复可复现安装；随后版本化
修复报告排序和来源迁移回放，再继续T4。环境方案及质量门槛未获批准前不落实。
以下为历史，各阶段当时的“全库仍运行”状态由本节已结束结果更新。

## M2 five-temperature population library / M2五温度布居与线积分库

第162步完成T3与检查点C。目的：把Te2/4来源速率推进到实际CR布居和29线结果，
为相邻温度比较补足中间节点，不插值造谱。手段：组装12个Te/ne/onset网络，
在原6×6独立β网格求432次新CR；另648旧点的布居/矩阵/29线按坐标精确复制。
旧139过程速率向量由保存过程及β重建，不重积分或重新求旧布居；β1不额外求解。

正式37.080098秒，1080点、23NPZ字段、150120过程速率、8输出＋清单、158来源。
0新截面平均/展宽源谱/仪器/拟合/噪声。独立核对1080矩阵逐元素重建完全一致；
29线独立公式最大相对差2.2204e-16，旧三组数组均精确相同；355历史哈希不变。
独立方程残差最大1.4251e-18、列守恒偏差1.6470e-16、归一化偏差8.8818e-16。
ne1e16/β1/zero_onset参考中，Te2/4的750/811线比为0.664473/0.360828；固定切片
不是宽域测温证明。源仍unreviewed、权利/物理缺项和既有数值门槛不变。

28新增测试先红后绿，最终141相关pass113.71秒；4文件Ruff/格式、2生产源严格类型、
项目mypy313源通过。实际反转合并身份检查触发失败并恢复，后续最终测试通过。
本片由执行者按五轴自审，未声称独立代理审查。先前全库pytest仍运行且有多项M1失败/error，
不包含后加入的T3新测试；Ruff863诊断/受限目录限制保留，不降低门槛、不修无关项。
打包和CI未运行；无commit/push。T5/D整体质量验收未完成。

[中文说明与参考切片](m2/m2_temperature_population_grid.zh.md) /
[English](m2/m2_temperature_population_grid.en.md) /
[线积分表](../reports/m2_temperature_populations_20261022_v0.1.0/line-integrals.csv) /
[执行凭据](../reports/m2_temperature_populations_evidence_20261022_v0.1.0/execution-receipt.json)。

总体：T1/T2/T3完成，五温度条件正演库已齐备；下一步T4复用本库，四相邻Te对×
两线/十线×密度已知未知×正β/含零域共32设置，11712有向最近替代、96阈值统计。
不再重平均或求CR，不用温度间距/模板失配冒充连续测温精度。以下为历史。

## M2 Te2/4 sourced rates / M2新温度来源速率包

第161步完成T2：为相邻温度分析准备可追溯的真实截面平均系数，不提前求解CR。
Te2/4的28条基态fine系数从已绑定17温度表精确读取；34逐级及6混合过程，按两温度
和zero_onset/clipped_table两策略完成160次新积分；每条逆系数在正确Te由详细平衡推导。
188组正逆记录保持m³/s，不在速率层重复乘ne。七份原始截面及重复冲突keep_first不变。

正式运行5.613311s，117来源绑定、8输出＋清单，0CR/本征谱/仪器/拟合/抽噪。
全部四组文件式读取返回14/34/6。31新增测试先红后绿，最终142相关测试36.37s通过；
新4文件Ruff/格式、2生产源严格mypy通过，项目mypy312源通过。实际反转单位校验后
观察测试失败并恢复，随后测试通过。项目Ruff863诊断均不在新4文件，另有访问受限；
全项目pytest仍运行，已见M1分支消融失败。旧M1产物只读检查重现`learning report
mismatch`，不擅改冻结来源，不用定向通过代替项目级验收；打包/CI未运行。

Te2的1s2→2p2向上k两策略相差115.49%，说明保留近阈值模型对照是必要的；
这不是实际物理误差界。所有源仍unreviewed，权利与物理缺项、既有门槛均未变。
[中文说明](m2/m2_temperature_rate_bundle.zh.md) / [English](m2/m2_temperature_rate_bundle.en.md) /
[执行凭据](../reports/m2_temperature_rates_evidence_20261022_v0.1.0/execution-receipt.json)。

总体：T1/T2完成，T3/T4未执行；下一步432新CR＋29线积分，与648旧点精确合并，
再对四相邻Te对作32设置分析。T2速率包不等于完成光谱或连续反演。以下为历史。

## M2 finite-library multiline separation / M2多线联合形状温度混淆

第160步实施上一轮提出的10线联合信息分析。目的：检查单线比宽域不稳健后，
不同4p态的联合相对布居是否仍区别温度。手段：直接复用648组10代表线，剖面
一个正整体亮度，d＝半对数线比范围的解析极小极大距离；两线750/811为十线子集。
ne精确已知/未知、正β450样本/含零648样本分别比较，只允许不同Te替代、相同
距离取原保存第一索引；覆盖不足拒绝，不以空候选认证分离。新代码不调用CR或仪器。

一次正式4.497136s，0新速率/布居/本征/仪器/数值拟合/噪声，11输出+清单、133
来源绑定、13NPZ字段、648样本/4,392最近记录/8组汇总/24阈值/24温度对最小值。
两套648²完整距离保存；直接原log强度重建最大差1.776e-15，全部最近替代满足
允许域最小值，最优缩放残差最大差1.665e-15，24计数一致；原10线逐元素相同。
314历史保护哈希不变、图已查看。新17项先红后绿；最终113相关pass16.13s，
Ruff/格式4文件、严格类型2源通过。一次独立审查无剩余问题，测试产物全4392/8/
24/24数值复核一致；历史第152步未归因全库失败限制保留，不扩大重扫。

正β域：ne已知/未知的两线最近跨Te失配均0.0018315%；十线为18.9314/18.8887%。
这里失配％＝100[exp(d)-1]，不是温度误差。5%确定性模板规则下，两线近替代
321/450与326/450；十线所有1%/5%/10%均0/450。含零域十线仍0/648，最小值
不变；两线5%均470/648，未知ne的最小失配0.00095944%。网格份额非错误概率，
无噪声/响应/弱线权重，不能认定实验中零混淆或连续可逆，固定Te的β唯一性未检验。

十线最近正β未知ne对89/483分别Te1/ne1e17/zero_onset/β(1e-4,1)，与Te3/ne1e16/
clipped_table/β(1e-4,1e-2)，d0.173017837。两线极近对314/520均ne1e17但Te5/3，
β(0.1,1e-4)/(1e-4,0.1)，阈值臂不同。样本坐标与亮度log尺度全部留档，非仅汇总。

[中文方法与结果](m2/m2_multiline_confusion.zh.md) / [English](m2/m2_multiline_confusion.en.md) /
[主图](../reports/m2_multiline_confusion_20261022_v0.1.0/multiline-confusion.png) /
[执行凭据](../reports/m2_multiline_confusion_evidence_20261022_v0.1.0/execution-receipt.json)。

总体：M1代码准备链保持，M2机制正演→宽域单比筛选→多线离散温度区别已接通；
来源仍unreviewed、物理缺项不变、默认未提升。下一步以来源截面重新积分Te2、
4eV并求CR，把1/3/5扩成1/2/3/4/5，旧点复用、不插值造谱，先检验相邻温度；
据结果再选局部加密或仪器噪声层，不把粗网格分离包装成测温精度。以下为历史。

## M2 independent escape scan / M2独立共振逃逸与线比筛选

第159步完成上一轮确定的β/阈值联合扫描。目的：判断共振回流假设是否混淆单线比
测温。手段：恢复第158步18个139过程/15态网络，只改1s4与1s2两条βA；两个独立
β轴各6值、两阈值臂、九Te/ne条件共648点。β0单列数学边界，红/NIR光学薄假设
保留，不自称输运解或完整4s闭合。重复行keep_first固定，未提升默认/来源状态。

一次正式6.006899s，630新布居、18β1旧布居与29线积分直接复用，0新速率/源谱/
仪器/拟合/噪声。10输出+1清单/119绑定/15数组字段；独立按旧CSV与两条βA重建
648矩阵完全一致，β1数组逐元素相同，648CSV行/292旧保护哈希核查无变化。
最大布居相对残差1.401e-18，列守恒1.443e-16，归一化偏差8.882e-16，非物理精度。

650–1100nm空气波段每个上能级取A·能差最大的支线，10上能级形成45对，排除同
上能级温度无信息分支比。要求所有固定干扰路径Te1→3→5同向严格单调、最小端点
变化≥10%、每Te跨ne/两β/阈值的最坏max/min≤1.10；显式工程规则，不是精度。
正β域及含零边界域均0/45通过；45均超干扰阈值，28另无共同单调、22另响应不足，
原因重叠。正β排名第一750.3869/811.5311nm同向下降，但干扰因子2.701605大于
最小温度端点因子1.959088，W/S1.477885，不作推荐；含零边界因子2.708649。

Te3/ne1e16/zero_onset，两β1→1e-6时亚稳总7.54e-5→0.0110，总线辐亮度0.2127→
35.00Wm^-2sr^-1；β0边界分别0.1847/587.77。极小β处其他损失缺项可能重要，
不是已验证实际放电预测。代表工况750/811完整β网格0.25796–0.48108。

新增19测试与既有82项共101pass14.66s；Ruff/格式6文件、严格类型3源通过。
配置True自动转数值先以两个失败用例复现，再strict字段修复；原溢出包络改为拒绝
而非封顶虚构有限界。一次独立审查无剩余问题，显式循环重算90小网格评分一致。
图已查看；中英说明与简明日志同步，整库第152步历史未归因失败限制不变、不重扫。

[中文说明与实际结果](m2/m2_escape_scan.zh.md) / [English](m2/m2_escape_scan.en.md) /
[扫描图](../reports/m2_escape_scan_20261022_v0.1.0/escape-map.png) /
[执行凭据](../reports/m2_escape_scan_evidence_20261022_v0.1.0/execution-receipt.json)。

总体：M1代码准备链保持，M2有来源的逐级/4s混合已推进到宽域β敏感性与单线比
筛选；不宣称完整物理或实验准确度。下一步复用648组10代表线，做Te–β多线联合
谱形的可辨识性/混淆分析，区分已知/未知密度，并找需要局部加密或外部约束的域。
不放宽规则强行选线，不直接用黑箱反演掩盖参数混淆。以下为历史。

## M2 sourced4s mixing / M2有来源的4s混合与通道消融

第158步完成上一轮确认的局部扩展：取得NGFSRDW六个4s向上过程，新增对应
Maxwellian逆过程，15态127→139过程。目的：识别亚稳态经共振态回流与原逐级/
级联路径的竞争，而不是仅再画一组谱。手段：完整上下态/Paschen/J/g/NIST能量与
单位映射、独立正逆开关、六对/子集检查；恢复原14基态碰撞对元数据，校验Te/ne/
矩阵/辐射身份。全部旧源码/配置/结果保留，新来源仍unreviewed、不提升默认。

1s3→1s2原表5eV有不同重复值6.34e-20/6.34425e-20m²，原解析器正确拒绝。
新增读取器默认reject，仅条件参考显式keep_first并对照keep_last，不排序/平均/
改原始字节；两种阈值模型沿用。首次130范围运行129pass/1fail是新文件名前缀
撞入冻结测试的宽glob；仅重命名本轮3下载文件，旧文件/测试不改，字节不变，
回归14pass后最终130pass28.76s；Ruff/格式4文件、严格类型2源通过。

One formal run52.673646s:72 rate averages;144newpopulations=18full+108pairedremovals+
18duplicatechoices;18source/detector forwards only,zero baseline solves/fits/noise.
17outputs/98bindings/27NPZfields;2502processrows reconstruct18full matrices exactly;
108ablations reconstruct exactly byremoving bothdirections;270pop/522linerows match arrays.
Focusedreview:no blockers;one minor baselinelegendambiguity verified/fixed before formalrun.

ne1e16、Te3eV、zero_onset：亚稳态总份额0.000610006→0.0000753793，总线辐亮度
0.698952→0.212707W·m⁻²·sr⁻¹，750.3869/811.5311nm线比0.103691→0.481080。
去除1s5↔1s4双向对时该条件最大线比变37.12%，亚稳总份额升97.86%；全网格
其线比变最大51.05%/56.58%(两臂)。1s4↔1s2影响很小，不等于系数为零。
六组消融不相加、不当导数或置信度。仅18主谱进仪器，其余126只算线积分。

重复行选项最大线强差2.416e-6(0.0002416%)；两阈值臂联合线强差19.2873%，
明显高于未含混合时0.9266%，不能由旧参考的低敏感性推断新增机制后仍稳健。
两臂既有逐级与新混合同时采用对应阈值策略，跨臂差异不能全归因混合。近阈值
物理准确度仍未认证。18谱累计11饱和实例/最大期望265032.72，未截断积分用于线比。

[中文说明](m2/m2_4s_mixing.zh.md) / [English](m2/m2_4s_mixing.en.md) /
[保存结果](../reports/m2_4s_mixing_20261022_v0.1.0/results.zh.md) /
[执行凭据](../reports/m2_4s_mixing_evidence_20261022_v0.1.0/execution-receipt.json)。

总体：M1代码准备链保持，M2真实来源的逐级/4s混合与主导通道消融已贯通；仍缺
6逐级对、4p混合、壁面/重粒子淬灭、离化复合及辐射输运，不称完整闭合。
下一步优先β逃逸因子/阈值策略联合敏感性与诊断线比稳健性图，之后再扩遗漏机制。
整库历史未归因失败限制保持，按用户要求不重扫。以下为历史。

## M2 sourced stepwise numerical comparison / M2真实逐级数值对照

第157步取得官方NGFSRDW四个4s初态的39条4s→4p原始表，新增独立状态映射与
Maxwellian积分层，复用第156步CSV/来源/详细平衡装配。目的：让4s以逐级供给
影响不同4p布居及谱线比，并保留原始近阈值质量边界。手段：按完整文字/Paschen/
J/组态/NIST能量/g与单位映射，名义阈值偏差记录；34条有阈值区间覆盖，5条首点
高于阈值排除、1s3→2p9未列出，明确子集，不把未知填零。

原表含阈值以下非零点，故独立比较zero_onset（阈值置零连接）与clipped_table
（只积分阈值以上原插值）两种明确假设，不改旧严格积分器/原始字节、不外推；
保留unreviewed，显式条件参考不提升默认来源门槛。数据是RDW理论，不冒充实测。

One actual run47.158580s:204 rate averages,18 new populations/source/detector spectra,
zero baseline solves/fits/noise.15 states,59→127 processes;9 conditions per onset model.
17 outputs/75 bindings/19 NPZ fields;2286 process and522 line rows match saved matrices/
arrays exactly.117 scoped tests(20 new)pass24.62s;Ruff/format4files,strict typing2sources pass.
One focused independent review:no Critical/Important/Minor;one channel's independent closed-form
integral agrees to4.44e-16 relative,not a physical source-validation claim.

Te3eV/ne1e16下，zero_onset基态份额0.8230→0.99939，亚稳态合计0.17698→0.0006100，
29线总辐亮度0.11794→0.69895W·m⁻²·sr⁻¹，750.3869/811.5311nm比1.09338→0.10369。
解释：亚稳态→4p→共振态→基态回流及不同态逐级供给，旧同比缩放结论不再适用。
两臂全工况最大逐线强度差0.9266%，不作物理误差上界；32饱和像素实例跨18谱累计，
最大期望759445/ADC65535，线比用未截断线积分，不能用饱和峰高代替。
注意1eV下1s2→2p2单通道速率两臂可差273.9%，低共振布居/快速回流下未等幅传至
线强；不能把0.927%解释为所有截面/速率稳定。231历史保护哈希前后全部一致。

β=1/光学薄仍施加而未验证，6未接入对/态间混合/壁面淬灭/离化复合/辐射输运仍缺，
非完整4s闭合。历史整库失败限制保留，不重扫或宣称整库通过。原代码/结果保留。

[中文说明](m2/m2_ngfsrdw_stepwise.zh.md) / [English](m2/m2_ngfsrdw_stepwise.en.md) /
[正式图与结果](../reports/m2_ngfsrdw_comparison_20261022_v0.1.0/results.zh.md) /
[执行凭据](../reports/m2_ngfsrdw_evidence_20261022_v0.1.0/execution-receipt.json)。

总体：M1代码准备链保持，M2从逐级接口进入真实来源子集的布居/谱对照。
下一步接入同库4s态间电子混合与配对逆过程，做明确通道消融/线比敏感性；
近阈值数据质量继续独立保留，不以这一步的数值一致性替代科学验证。以下为历史。

## M2 explicit stepwise interface / M2逐级激发与来源接口

第156步完成已约定的4s→4p/对应逆过程局部扩展。目的：解除旧4p仅由基态供给的
结构限制并保留真实输入边界。手段：新增状态分辨显式k/配对装配、来源CSV/YAML
加载和局部来源清单；g下态取指定4s、ΔE取4p−4s，ne只乘一次，正逆独立开关，
明确子集或完整覆盖、重复对拒绝、缺项不填零。输入绑定原子/CSV字节、完整检查
所有Te行、仅选确切MaxwellianTe，不转换meanenergy/E/N或cm³/s。审查标签为输入
声明，不是新的人类批准；裸基准无元数据时仍由调用者保证完整身份/工况一致。

Review reproduced same-ID atomic energy/weight mismatch;new regressions firstfailed,
then fixed by checking available groundpair gaps/weights andradiative IDs/endpoints/A.
Condition checks also reject mixedTe/ne. Synthetic-only test shows changed relative4p
populations,not an actualAr prediction.101scoped tests(47new)passed12.73s,Ruff/format
7files andstrict typing4sources pass;followup review no remaining blockers.

同一Puech原始hash实际核查42过程/40基态激发，不能混称4s–4p的40候选对。
正式来源清单v0.2.0一次0.210358秒，9文件/12来源，4下态×10上态/40能差权重行
逐项核查，能差1.07894414–1.9315324eV；本地已验证逐级覆盖0、k留空、CSV空模板
不是可执行数据。首次清单0.220035秒的弹性massratio字段误标为threshold，失败
回归后独立单位修订工作流分列，v0.1.0/源码保留。此两次只做输入清单，无CR/
新平均/谱/拟合/抽噪。202项前置保护旧hash不变，整库历史未归因失败限制保留。

公开来源核查：Boffard1999摘要含两亚稳态→八个4p态；NGFSRDW历史项目描述含
共振4s→4p；INPTDAT261过程数据是Boltzmann平均电子能量轴，不能改名为Te。
未取得已验证逐通道数值，未下载原始数据或突破访问限制，没有生成新的物理谱。

[中文接口与来源](m2/m2_stepwise_interface.zh.md) /
[English interface and evidence](m2/m2_stepwise_interface.en.md) /
[保存清单](../reports/m2_stepwise_input_audit_20261021_v0.2.0/results.zh.md) /
[执行凭据](../reports/m2_stepwise_input_evidence_20261021_v0.1.0/execution-receipt.json)。

总体：M1代码准备链与M2受限/共振损失谱保持，逐级接口已从计划转为可输入/可装配
代码；真实逐级物理系数未导入，默认不提升。下一步优先核对NGFSRDW和测量表的
可取得数值、状态/阈值/覆盖，以明确子集接入比较线比，不凑40对或称完整4s闭合。
以下为历史。

## M2 sourced 4s resonance losses / M2有来源的4s共振辐射损失

第155步补入两个J=1共振态到基态的β·A过程，57→59过程、15态不变；J=2/0
亚稳态不添加虚构E1率。目的：纠正4s仅靠电子反激发回流的受限模型。手段：校验
同一封存NIST原始哈希，按原始vac列提取104.8220/106.6660nm两分支，A5.32e8/
1.32e8s^-1；组态/项/J/能量/g精确匹配，独立真空动力学快照与29空气观察分支分离。
旧导入器vacuum/vac查列错误由失败测试定位，只新增读取层，不回写旧文件。

One actual run17.100757s:9newpopulation solves/9source/9instrument forwards,
0baseline solves/newrate averages/fits/noise. Explicit beta1 escape reference,not solved
transport. All ranks14;independent cascade max9.55e-15,line-ratio change1.78e-14,
common line-scale error9.10e-15,normalized column residual2.34e-23. Groundgain
1.00006502–1.37334754,maxexpected/ADC42341.3893/42341,0saturation.

ne=1e16m^-3、Te3eV基态份额0.7105195→0.8230209；两共振态约0.08418/0.05252
降至2.88e-9/1.48e-9，亚稳态随归一化升高。原4p仅由基态供给，所以全部29线强
按基态比共同缩放，线比保持；这是结构限制，不能宣称对真实Ar线比无影响。
Te5eV亚稳态合计仍约0.586，完整4s闭合继续false，旧E/N/有效回流/默认不改。

24新增测试先失败后实现，与Maxwellian/求解/光谱依赖共87项17.44秒通过，Ruff/
格式4文件、严格类型2源通过。只读审查无Critical/Important；裸装配API只核对
来源标签与能级、不能证明调用者未改A，可信提取器要求已明示；正式工作流每次
校验raw后提取，不受该非阻断提示影响。12文件/54来源/19NPZ字段核查，531过程行
重建9矩阵逐元素相同、135份额/261线行一致、PNG已看；182前置保护旧哈希不变。
整库历史两处未归因失败限制保留，不重扫整库或宣称整库通过。

[中文机制与读图](m2/m2_resonance_losses.zh.md) /
[English mechanism and figure](m2/m2_resonance_losses.en.md) /
[保存结果](../reports/m2_resonance_comparison_20261021_v0.1.0/results.zh.md) /
[执行凭据](../reports/m2_resonance_comparison_evidence_20261021_v0.1.0/execution-receipt.json)。

总体：M1代码准备链保持；M2受限正演新增有来源的共振辐射机制，仍非完整放电。
下一步补4s→4p逐级激发及对应逆过程的显式装配接口、核对独立截面/EEDF与权重，
让4s通过供给路径影响线比；不造截面、不填未知壁面/淬灭默认。以下为历史。

## M2 population-to-pixel spectra / M2布居到像素参考谱

第154步完成份额—本征谱—仪器接口。目的：让真实截面驱动的受限布居产生可查看、
可导出的谱，而不是只停在过程矩阵。手段：n_Ar·L缩放保存份额、A与原子能差给出
逐线辐亮度，空气波长定位，复用Voigt/通用响应/ILSF/原生像素积分；均值与ADC分存。
所有29候选分支保留，28中心在650–1100nm窗口；光学薄施加未验证、尺度与仪器
假设、完整4s闭合仍false，旧BOLSIG+/默认及历史结果未改。

Final v0.2.0 one actual run28.176400s:9conditions,source9×280001,pixels9×8192,
9source/9instrument forwards,0newCR/rate averages/fits/random draws. Original v0.1.0
24.360868s retained;these are the same9conditions,18total forwards across two versions.
All15NPZ fields identical. Max summed/individual branch-area relative difference
2.22e-16/1.33e-15,not physical accuracy;max expected/ADC30830.8063/30831,0saturation.

审查复现两条粗网格谱线误差抵消，首次总面积检查不足；新checked适配层逐线积分
单位线型，仪器计算前拒绝不合格请求，不归一化补面积。为保存首次来源身份，
旧适配层/工作流冻结，新入口单独版本化；五个新增回归通过，复审无新阻断项。
57定向测试27.71秒、Ruff/格式7文件与严格类型4源通过；临时目录权限/父目录问题
转用工作区单层新目录解决，未改科学输入。10文件/40来源/15字段、261逐线行和
73728像素行及独立解析公式已核查、PNG已看；149项旧保护文件哈希不变。第152步
整库两处未归因失败限制继续保留，本步未重跑或宣称整库通过。

[中文模型、读图与运行](m2/m2_population_spectra.zh.md) /
[English model, figure and usage](m2/m2_population_spectra.en.md) /
[实际谱图](../reports/m2_population_spectra_20261021_v0.2.0/spectra.png) /
[执行凭据](../reports/m2_population_spectra_evidence_20261021_v0.1.0/execution-receipt.json)。

总体：M1代码准备链保持；M2截面→速率→受限CR→本征谱→仪器像素谱已连通，
不是完整实际放电。下一步补有独立原子来源的4s共振态辐射损失，区分共振/亚稳态，
比较加入前后的布居与线强比；逃逸/壁面/淬灭不填未知默认常数。以下为历史。

## M2 Maxwellian inverse-process network / M2反激发过程网络

第153步完成已确认方案。目的：把真实截面支撑的参考k接入布居方程，同时使
Maxwellian碰撞反激发可单独开关。手段：新增配对/装配模块，统一原子能差定义，
保留名义截面阈值及偏差；log域计算详细平衡，再以ne·k组装，合并29辐射分支。
不改旧BOLSIG+/E/N格式、拓扑或默认；不以推导反激发替代完整4s损失机制。

One actual run2.699425s:9conditions(Te1/3/5eV,ne1e15/1e16/1e17m^-3),15states,
57processes(14up+14down+29radiative),27matrix assemblies/18fraction solves;0new sigma
averages/fits/spectra.Fullrank14,reverseoffrank11 inall9;maxBoltzmann relative error
3.37508e-14,cascade8.21565e-15,column-sum normalized2.7488e-22.No tiny closure rates.
Fractions use total-density basis1 only,not real absolute densities or device predictions.

30新测试先失败再实现；与积分/求解/有效回流合同共82项通过16.37秒，Ruff4文件/
严格类型2源通过。独立审查无Critical/Important；直接用激发表、exp(ΔE/Te)/g及
原辐射分支重建9矩阵，最大绝对差9.38e-13s^-1/相对最大矩阵项2.07e-20；非单位
基态g及双开关关闭的窄诊断通过，持久测试补充建议非阻断。保存核对10文件/20来源/
10NPZ字段，513过程CSV重建9矩阵逐元素一致、135份额CSV逐元素一致、126配对行，
PNG已查看。126项前置绑定旧文件哈希保持不变。第152步整库两处未归因失败限制
保留，不重跑整库、不声称整库通过；不改既有失败相关模块。

[中文物理与实现](m2/m2_maxwellian_network.zh.md) /
[English physics and implementation](m2/m2_maxwellian_network.en.md) /
[执行凭据](../reports/m2_maxwellian_network_evidence_20261021_v0.1.0/execution-receipt.json)。

总体：M1代码准备链保持，M2从k推进到可开关过程网络与受限稳态份额。本步明确
未计4s共振辐射/俘获/壁面淬灭/逐级激发/离化复合，不是完整实际Ar模型。下一步
连接份额—本征谱接口，标明参考模型边界，同时逐项补入独立来源闭合机制。
以下为历史。

## M2 explicit-PDF electron rate averages / M2电子碰撞速率参考计算

第152步完成已批准的局部扩展。目的：把截面变成假设清楚、单位明确的k。
手段：独立PDF接口与并集节点积分；u=√E后四点Gauss对分段线性σ/P精确积分，
阈下归零、缺阈值覆盖/归一化不合格/显著高能尾部均拒绝；不自动归一化或外推。
Maxwellian参考与原BOLSIG+/E/N速率格式分离，不改原M2默认/拓扑/门禁。

Actual completed sweep4.743846s:14processes(4ground-to-4s,10ground-to-4p),17Te points
from1to5eV,238rows,476averages across2001/4001PDF grids;8outputs/8direct sources.
Max coarse/fine relative change3.58677039e-5;independent direct analytic-PDF integration
of all238rows max1.19557145e-5.Uncovered probability max1.06552681e-8,not a rate-error
bound.No CR solve,fit,E/N inference or old-science replay.

64定向测试（38本步）/Ruff4文件/严格类型2源通过。独立只读审查无Critical/Important，
一个可选阈值拒绝分支测试建议记录未扩展。已核对238行×4CSV字段、4NPZ字段、
8文件/8来源及PNG。111项前置绑定旧文件哈希不变。首次真实预检查拒绝Puech与
Puech database显示名差异，未建目录；先失败回归后仅兼容末尾后缀，原始hash仍严格。
正式扫描完成，未放宽物理阈值。一次全库测试部分执行出现2个失败标记后中止，
没有完整回溯/失败节点身份，不能断言整库通过或失败归因；按进度位置选取的9项
队列/候选筛选单独通过，不排除顺序依赖；未修改这些模块，不继续全库验证循环。

[中文模型与结果](m2/m2_electron_reference.zh.md) /
[English model and results](m2/m2_electron_reference.en.md) /
[执行凭据](../reports/m2_electron_reference_evidence_20261021_v0.1.0/execution-receipt.json)。

总体：M1代码准备版已交付，M2已有更宽辐射库及真实截面支撑的Maxwellian参考k，
但还不是闭合CR光谱。下一步装配ne·k与29条辐射分支，显式列出4s闭合参数/来源，
构建最小布居—光谱算例；不将Te表冒充E/N结果。下文为历史。

## M2 radiative-loss inventory / M2辐射损失输入

第151步完成。目的：分开观测窗口选线与动力学辐射损失。手段：从同一本地NIST
ASD5.12导出，以600–1500nm、允许Ritz的筛选生成候选，新增严格同源/同能级/
原跃迁完整保留的比较模块及一次性工作流，不改变旧原子输入、拓扑或M2门禁。

One actual completed audit:24→29 transitions,14 identical levels,all24 originals exact;
four out-of-window plus one in-window Ritz-only branch.Three affected upper-level sums:
18.9→25.47,30.8→32.27,33.13→33.152 million s⁻¹.Added/candidate known fractions:
25.795053%,4.555315%,0.066361%.Not complete lifetimes or population-error estimates.
No CR solve,new collision rate,fit,noise draw or M1 replay.

产物9文件含候选YAML/JSON/两CSV/PNG+SVG/中英结果/清单，绑定7来源。
26定向测试通过（6.49秒），Ruff3文件/严格类型2新源通过，非全库回归。
只读检查9文件、7来源、14能级、24原跃迁与10行CSV；PNG已查看。95项运行前
绑定旧文件运行后哈希保持不变；无独立同行评审或数据发布批准。

[中文物理与结果](m2/m2_radiative_coverage.zh.md) /
[English methods and results](m2/m2_radiative_coverage.en.md) /
[执行凭据](../reports/m2_radiative_coverage_evidence_20261021_v0.1.0/execution-receipt.json)。

总体：M1代码准备版已收尾，M2已有合成链，本步落实真实辐射分支输入，但还未
完成采用真实速率的闭合Ar I正演。下一步推进电子碰撞k构造/导入，明确EEDF假设、
单位及能级映射；不把Maxwellian Te速率混成E/N速率，不以任意常数替代4s闭合。
旧默认和审核状态保持不变；下文为历史记录。

## Internal handoff and actual lightweight run / 内部交付与真实轻量演练

第150步完成。目的：把代码准备版从入口/手册推进到有依赖清单、可编辑配置和真实
结果的内部使用节点。手段：新增两份轻量YAML，复用统一入口及全部原算法，保留
15500K/1.05e10m⁻²/8500m/s一个源点、一个曝光策略、0随机重复；没有改生产代码。
另提供中英交付说明、关键文件身份索引、40项安装分发包环境记录和完整声明来源引用。

One actual run139.685397s:1backend,1source CPU,1fast source comparison,1scaled mean,
1off observation,2model branches,6converged starts,329optimization forwards,2endpoint CPU;
0random noise/0training. Selected0.4s,4096native/1365fit pixels,360001source grid points.
Both branches interior-consistent. Generation L2/active maxima7.24140e-5/7.38893e-4;
endpoint maxima7.31410e-5/7.38459e-4,within inherited0.001/0.007 limits.No relaxation.

恒速度恢复8508.61590m/s、激发温度15500.01607K；这是单份off模型内参考结果，不是
含噪精度、置信区间或物理验证。轻量指工况/调用预算小，不是运行时间基准；不重新
执行旧科学目录。两种模型的第三参数单位不同，代价差不解释为模型概率。

18entry tests passed12.58s,not full-suite regression. Independent read-only review covered
only the two configs and inherited execution path;handoff artifacts were not peer-reviewed.
Saved audit:25artifacts/694declared sources/21array fields,6packet fields exact,residuals/
objectives consistent and off-mask NaNs retained;3NPZ opens,no science replay.3PNGs viewed,
no redraw.51protected historical files unchanged;old sources/configs/science/migration index
not edited. No new installer/ZIP/data publication or dependency installation.

[中文交付清单](notes/code_ready_handoff.zh.md) / [English handoff](notes/code_ready_handoff.en.md) /
[交付索引](../reports/code_ready_handoff_20261020_v0.1.0/delivery-inventory.json) /
[实际光谱与报告](../reports/m1_code_ready_light_20261020_v0.1.0/review/index.zh.html)。

总体：代码准备版内部交付节点已形成，不代表全年计划或M2物理验证完成。下一步回到
M2正演，核对速率过程与物理输入，选取最小闭合布居—光谱算例；不再扩充同类启动器
或重复宽度/采样扫描。下文为历史记录。

## Code-preparation operating entry / 代码准备版统一操作入口

第149步完成。目的：让已有模拟与反演能力形成可直接使用的操作路径，减少人工串接
脚本。手段：新增Run-ArSpecTwin.ps1、薄Python入口和绑定配置，默认check只读；
显式execute委托原场景协调器，status复用原保存检查器；未复制或修改数值算法。
中英手册覆盖参数单位、配置版本/哈希、新目录执行、结果位置、错误处理、环境与
实验接口。六参数场景与第148步双宽度恢复仍是不同协议，不声称全参数联合反演。

Targeted suite:47 tests (18 new entry contracts,21 scenario coordinator,8 dual-width run),
strict2 new sources/Ruff3 code-test files. Read-only peer review found nested output could
invalidate frozen demos;two failing regressions reproduced it before path-only protection.
Malformed YAML/state errors were also reproduced then normalized to structured blocked JSON.
Existing assets need not exist for new execution; configured example paths remain protected.

实际Python默认检查和跨工作目录PowerShell英文检查通过，父上下文690来源；保存
场景与双宽度均为completed，状态查询明确标出0新计算。实际已有目录/冻结示例子目录
拒绝检查不写入，详细记录及历史保护清单见交付凭据。测试使用微型软件夹具，不能
当成新物理算例。本步0科学运行/0科学图重绘/0训练/0安装，不是全库回归或发行认证。

[中文操作手册](notes/code_ready_guide.zh.md) / [English operating guide](notes/code_ready_guide.en.md) /
[执行凭据](../reports/code_ready_evidence_20261020_v0.1.0/execution-receipt.json)。

总体：M1模拟与受控恢复链已具备，本步收拢常用入口和双语操作说明；仍是科研原型。
下一步整理内部代码准备版交付清单与轻量使用示例，分清代码、配置、数据依赖和保存
结果边界；不重复宽度/采样扫描、不重写M2。下文为历史记录。

## Known versus joint instrument width / 已知仪器宽度与双宽度实际恢复

第148步完成。目的：把线宽/采样局部诊断推进为实际参数恢复，比较仪器宽度作为
已知输入与联合估计。手段：复用第147步P3/P4×4密度×2相位的16解析期望谱与
9已有CPU期望谱，两臂相同观测/掩码/固定权重；每次基底计算独立NNLS求12条
非负线强，优化有界log速度和仪器FWHM；真实速度/线强不进入求解器。

One completed run92.815845s:25 saved arrays,50 fits,150 converged starts,3923 actual
basis calls;50 interior-consistent fits. Parent archive/config loaded once each. No new
source/CPU convolution/noise/training. Only two source points, not25 independent states.

解析匹配谱闭合近浮点舍入，不是测量精度。CPU9谱上，已知仪器臂最大绝对速度
误差8.35049m/s，联合臂0.0566973m/s、最大ILSF误差2.90836e-5nm。联合自由度
可吸收数值生成差异，不证明仪器标定或含噪性能更优。联合局部奇异值比最低
约0.03524，仍有耦合；无置信区间、全局唯一性或温度/密度反演声明。

Final21 targeted tests/strict5 new sources/Ruff7 files passed, not full-suite regression.
Independent review led to tested rank-bookkeeping and exclusive-claim fixes before freeze.
16 artifacts/175 array fields/832 source bindings checked;25 observations and weights
exactly inherited,600 nonnegative fitted radiances,150 saved starts, objectives consistent.
Three PNGs directly reviewed; no redraw/replay, web registration or defaults change.
Runtime Python3.13.15/NumPy2.5.3/SciPy1.18.1/Pydantic2.13.5; old frozen outputs untouched.

[中文方法与结果](m1/m1_dual_width_recovery.zh.md) /
[English methods and results](m1/m1_dual_width_recovery.en.md) /
[执行凭据](../reports/m1_dual_width_evidence_20261020_v0.1.0/execution-receipt.json)。

总体：M1模型内模拟和受控恢复链已经贯通，不是全年研究完成。下一步按路线第二项
收拢代码准备版：端到端入口、参数示例、环境说明、双语操作手册及模块化数据导入
边界；复用现有结果，不再增加同类扫描。该整合尚未执行，下文为历史记录。

## Fixed-optics pixel density and phase / 固定光学线宽的像素密度与位置效应

第147步完成：P3/P4固定源、0.10nm光学ILSF，2048/4096/8192/16384原生像素×
0/0.25/0.5/0.75内部网格位置，共32工况。目的：区分光学分辨率与采样、网格位置
影响。手段：新像素边界接口、保持200–1100nm端点与总线信号、新边界精确积分，
固定每像素暗/读出/ADC参数，两噪声权重、两级log宽度导数及独立振幅/仪器列投影。
只含谱线；背景未加入，旧连续背景缓存不应用。实际逐线位置384行保存。

One successful run30.794350s:630new analytic predictions,7new numerical propagations,
1backend build/1parent archive decode;2exact saved4096/phase0 baselines and2CPU controls
reused.30new+2reused conditions,64weighted diagnostics,16phase envelopes,3PNG/SVG sets,
4CSV,bilingualMD;0fits/noise draws/training.No repetition of previous scans or old recovery.

完整噪声下g_unknown范围P3：2048为3.453–7.609，4096为5.511–10.002，8192为
11.576–12.923，16384为15.141–15.164；相位比2.203/1.815/1.116/1.001496。P4为
5.803–10.265/8.297–15.044/17.349–18.344/21.543–21.552；比1.769/1.813/1.057/
1.000419。细采样显著降低本批相位依赖，但P4从2048到4096的比值略升，并非
处处单调。16K四位置跨度P3约0.150%、P4约0.042%。无置信区间或通用最佳像素
声明；声明噪声下采样收益本区间未反转，默认参数不改。

All9 controls(7new+2reused)pass unchangedL2≤0.001/active relative≤0.007,maxima
0.000172235/0.002489614.Other23 not independently propagated.64local matrices rank2,
max derivative column change2.837e-6;line-area error≤4.443e-16,no line-only saturation.
Raw tails retained,not clipped.Four-phase bands are design envelopes,not confidence bands.

20新合同一次通过5.86秒（几何/相位/权重/复用预算/元数据准备/清单/覆盖与运行拒绝）；
最终5新源严格类型/6代码测试文件格式通过。初格式/类型在准备前修正；后加只读
检查脚本修正导入类型路由。一次内联检查因PowerShell引号未执行，保存检查随后
成功，0科学重算。17文件哈希/238数组字段形状有限性/809来源绑定通过，2基准谱
及CPU数组与父阶段逐元素相同；检查打开新/父归档各1次。3PNG直接查看，未重绘。
未登记网页、未做浏览器检查；旧源代码/科学/报告/平台入口/迁移索引不改。

[中文说明](m1/m1_pixel_sampling_scan.zh.md) / [English guide](m1/m1_pixel_sampling_scan.en.md) /
[结果与图](../reports/m1_pixel_sampling_scan_20261008_v0.1.0/results.zh.md) /
[执行交付凭据](../reports/m1_pixel_sampling_evidence_20261008_v0.1.0/execution-receipt.json)。

总体：源—仪器闭环、含噪与响应对照/只读交付已具备；第146/147步分别形成光学
线宽与原生采样的受控研究。下一步有限双宽度恢复接口，用本批保存无噪声谱比较
仪器宽度已知与联合估计，声明边界/起点/预算、保留耦合不稳定状态，不改默认。
尚未执行，不再重复本批扫描。下文历史记录以本节为当前状态。

## Controlled velocity/instrument width simulation / 速度—仪器线宽受控模拟

第146步完成：六保存源点×三档ILSF FWHM0.05/0.10/0.25 nm，18份谱线谱、
54局部波段诊断、3PNG/SVG图组、中英MD与2CSV。目的：回到正演主线，区分
速度展宽、仪器卷积与原生采样。手段：固定源/曝光/响应，新逐线高斯算子，
仿射响应先乘后卷积，解析像素边界积分，log宽度两级差分并投影12独立线振幅。
谱只含线信号，不含连续背景/暗计数；改变ILSF没有应用旧背景缓存，不是完整观测。

Successfulv0.1.2:17.971935s,378 analytic predictions,6 numerical propagations,1backend,
0optimization/noise/training. Six preselectedP3/P4 controls all pass unchangedL2≤0.001/
active relative≤0.007;observed maxima0.00016622/0.00469153.Other12 not independently
propagated.18derivative pairs stable,max change1.599e-6;area error≤4.446e-16,no line-only
saturation.Full650–950nm projected rank2 throughout,correlations0.991111–0.993301,
normalized singular ratios0.057970–0.066815.Instrument broadening lowers projected
velocity sensitivity;rank2 is not evidence of precise two-width recovery.No defaults changed.

9初数学合同通过6.77秒，4定向运行拒绝/更新输入合同通过3.96秒，9远尾比较合同
通过3.11秒：21不同合同覆盖，非整库回归。正式v2三源严格类型、格式通过。
有效15文件哈希/16数组字段形状与有限性/789来源绑定检查通过；三张PNG已查看，
科学文件未改写。未登记只读网页，旧科学/报告/平台/入口/迁移索引不改。

初v0.1.0准备后类型标注修正，0科学；v0.1.1首CPU比较保留失败，147解析/1CPU/
1backend,2.110s。随后1backend/1解析只读诊断定位远尾−1.3e-311counts；没有CPU
诊断重算。正式v2独立比较仅接纳≤2.278e-305counts解析远尾负值，CPU仍非负，
不裁剪原数组，不放宽活跃阈值和误差门。18谱21像素保留下溢，最负−1.321e-311。
全步工作流及这项定位总526解析/7CPU/3backend（不含小规模单元合同），不是只有
成功运行的378/6/1；失败和未执行准备记录均保留，不在原目录重跑。

[中文说明](m1/m1_velocity_instrument_scan.zh.md) / [English guide](m1/m1_velocity_instrument_scan.en.md) /
[实际结果](../reports/m1_velocity_instrument_scan_20261008_v0.1.2/results.zh.md) /
[交付凭据](../reports/m1_velocity_instrument_evidence_20261008_v0.1.0/execution-receipt.json)。

总体：已有模拟/反演闭环、含噪稳健性、响应完整对照和只读交付；本次新增速度
本征宽度—仪器分辨率—采样关系的可复用正演数据，不是全年完成。下一步固定源/
ILSF，扫描原生像素密度及线心像素相位；保持总线光子预算，显式处理每像素读出
噪声差别，先正演/局部信息再决定联合宽度恢复。尚未执行。下文均为历史。

## Complete read-only research delivery / 完整研究成果只读交付

第145步完成：完整第144步七组对照已登记新版总览，保留第138–142步五类成果，共
六类研究/18图组/93原始文件。目的：明确两种比较参照、按源点查看保存统计与交互。
手段：新版本化配置/适配和启动入口，复用冻结精确文件集合/封印读取协议，统一
880去重来源哈希与1021来源路径组件检查；共享组件只在一次刷新内复用，每文件仍
逐一哈希，下次刷新重建，链接/junction/越界/冲突/额外文件保护保留。旧模块、全局
schema、入口、迁移索引和科学/报告原件不改；0拟合/正演/噪声/训练/数组解码/图重绘。

Saved displays:7 pooled case rows,42 source-case rows,3 fixed-center precision contrasts,
4 fixed-precision center contrasts,12 point interaction rows. Actual P2 selection gives
7/3/4/2 section rows, leaving pooled comparisons unchanged; seven cases still share48
observations, not336 independent samples. Language/study changes reset filter to all;
only manual catalog refresh rechecks disk. Original-byte snapshots, not live watching.

最终15后端合同通过26.98秒（含1实际本机HTTP），6前端DOM/网络合同通过，英文
复用标签说明后仅该语言合同单项复核。严格类型4新源/Ruff5代码与测试通过。初9项
夹具受默认临时目录/绝对替代缺失父目录阻碍，改全新项目内ASCII相对临时目录解决；
初4标量合同已通过。初类型/格式问题交付前修正；读取优化后仅本步合同复核，不
重跑全库或旧科学。旧读取器沙盒只读计时69.276秒不是科学失败，也非同环境速度比。

Actual finite HTTP audit4.965s:93/93 original files byte/header matched, before/after unchanged;
6studies/18figure sets/31CSV/6summaryJSON/12MD/2HTML/6manifests.880unique sources matched.
Browser reviewed default step144,P2filter,explicit weak/strong references,English switch and
original English reader;3/3 new PNGs loaded with nonzero native dimensions.Two screenshots
saved.No full old15figure visual re-review or browser save-to-disk download repetition;
all93 artifact delivery is separate HTTP evidence,not a browser-save claim.

初沙盒服务在应用浏览器超时，停止后使用已批准的本机环境启动，仅127.0.0.1独占
端口与同源GET，无网络/安全设置修改。瞬时未保留页签清理后恢复并保留交付页签。
本次地址http://127.0.0.1:50439/index.zh.html，默认系统端口，不是永久承诺。新入口
Start-ArSpecTwin-Research-Complete.ps1，旧五类入口保持不变。封存pending_visual_review
创建状态不重写，后续看图凭据分开保存。默认约束和科学结论均未改变。

[中文说明](m1/m1_factorial_overview.zh.md) / [English guide](m1/m1_factorial_overview.en.md) /
[HTTP交付凭据](../reports/m1_factorial_overview_evidence_20261008_v0.1.0/execution-receipt.json) /
[浏览器/软件记录](../reports/m1_factorial_overview_evidence_20261008_v0.1.0/browser-review.json)。

总体：模拟/反演闭环→含噪稳健性→局部耦合→响应中心/精度完整对照→可追溯交付
已衔接，不是年计划100%。下一步回到模拟主线，固定源设置，开展仪器线宽受控
扫描，比较卷积谱形以及仪器展宽与等离子体速度线宽的可辨识性，输出新的光谱
对比成果；尚未执行，不再重复本批约束拟合。下文为历史步骤，以本节为当前状态。

## Complete paired center/precision grid / 响应中心—精度完整配对对照

第144步完成：中心0.04/sigma0.03这一缺失组，同48保存观测新增48拟合，旧六组288
结果复用。目的：把同中心精度变化与同精度中心偏错分开比较。手段：新增协调预检
与版本化配置、沿用冻结一次执行协议、保存标量七组统计和四组交互；原权重、曝光、
支持域、三起点、优化预算不变，0新增噪声/源生成/旧组拟合/训练。

Actual one-run execution265.131s, completed_with_retained_blocks_or_limits, error null.
48 finite new fits:47 interior +1 retained original T boundary;144 optimizer-converged starts,
8096/57600 optimization forwards, backend and packet loads1/1 each. Six preselected CPU
endpoints passed unchanged tolerances, other42 not independently propagated. Boundary is
observation13 /P2 /draw5, T=13925.421746K. No support expansion, cleanup or extra science run.

完整三个中心0.02/0.04/0.06×sigma0.01/0.03及无约束参考：336展示拟合来自同48观测，
不是336独立观测。源点温度14500/16500/19000K×速度标准差9000/11500m/s；T是激发
温度，不是电子温度，中心及精度是声明合成信息，不是实测标定。

固定中心0.04，精度放宽后平均绝对T误差398.756→452.145K（+53.388K），平均T移
+47.281K；绝对误差20降低/27增加/1持平，五点SD和五点RMSE增加，P4两项均降，
边界1→1。同精度低减对齐T均差-247.603→-154.924K，高减对齐+253.676→+158.076K；
四组交互均差+92.679/-95.600K。六点中心均差绝对值均减小，但不等于温度精度提高、
导数或总体概率。偏低弱组MAE小于源对齐弱组也不能把偏错中心选为真值。未改默认精度。

Final saved-only report18 files:3PNG/SVG sets,8CSV,JSON,bilingualMD,manifest;336 fit rows,
42 point-case groups,336 paired rows,96 four-case interaction rows,12 point means. Actual
report forbade numpy.load/scientific run,0spectral decodes/science calls; six new science files
unchanged before/after. All854 science /866 report source bindings matched. Three actual PNGs
directly reviewed; no plot regeneration. Sealed pending_visual_review creation status preserved,
subsequent review stored separately. No browser review or platform registration in this step.

9独立准备/设计合同最终通过：首次8通过/1元数据夹具失败，修正父任务INPUTS/RESULT
名称后只复核失败项，1通过5.46秒；4标量报告合同通过9.14秒。严格类型4新源、Ruff
6代码/测试通过，初类型注解/导入在报告生成前修正；无整套测试/旧科学重跑，软件
夹具不证明等离子体准确性。原Python位置警告保留成功退出，无安装或环境修改。

[中文说明](m1/m1_response_factorial_completion.zh.md) / [English guide](m1/m1_response_factorial_completion.en.md) /
[七组结果](../reports/m1_response_factorial_report_20261008_v0.1.0/results.zh.md) /
[执行与看图凭据](../reports/m1_response_factorial_evidence_20261008_v0.1.0/execution-receipt.json)。

总体：模拟/反演闭环→含噪稳健性→局部耦合→有限约束→中心偏错与精度完整对照模块
已贯通，不是全年计划100%。下一步新增版本化只读适配/登记，将完整七组结果接入
研究总览，展示源点统计、两类配对参照与交互差、中英说明及原始下载；保留第143步
封存适配与原入口，0拟合/正演/数组解码/报告重绘。尚未执行，不继续重复本批约束计算。
下文均为对应历史步骤，以本节为当前状态；本步报告暂为直链交付。

## Read-only research overview / 研究成果只读总览

第143步完成：五类第138–142步最终报告、15组图表、75原始文件统一登记；中英切换、
保存标量、历史计算/预算、原始Markdown读取与下载可用。目的：让已完成研究可直接
浏览与追溯。手段：新类型化适配层＋固定最终清单哈希＋精确文件集合＋867去重来源
字节哈希＋内存原字节快照；独立启动，不改封存科学/平台代码、迁移索引与旧入口。
0拟合/正演/训练/数组解码/科学图重绘；75报告原件及配置在实际交付前后保持一致。

14 backend software contracts passed:13 offline +1 actual loopback HTTP. The first HTTP
attempt was sandbox-blocked10013, then passed under approved loopback access, not a science
failure. Six DOM/network contracts passed, strict typing4 modules / Ruff5 files. Initial syntax/type
issues were repaired before browser review. No full-suite replay, installs or security-setting edits.

Actual finite HTTP audit6.784s:75/75 artifacts delivered with original hashes and integrity headers.
Browser selected all5 studies;15/15 PNGs loaded at nonzero natural dimensions, bilingual switch
and step142 English Markdown reader worked. Actual center-contrasts.csv download hash matched
sealed original; browser download tool waited676.019s and was not repeated. Saved screenshot
and separate browser-review record do not claim a full visual re-review of old scientific plots.

快照语义：启动和手动目录刷新才重新核对磁盘；下载提供最近成功核对的原字节。
若刷新失败，后台清空快照、前台清空旧表格/图/链接。不是后台实时监控。封存创建
状态pending_visual_review原样展示，后续审阅凭据分开保存。服务仅127.0.0.1、独占
端口、同源GET，拒绝运行/写入接口。新研究总览已登记五类成果，旧任务首页未改写。

[中文说明](m1/m1_research_overview.zh.md) / [English guide](m1/m1_research_overview.en.md) /
[HTTP凭据](../reports/m1_research_overview_evidence_20261008_v0.1.0/execution-receipt.json) /
[浏览器凭据](../reports/m1_research_overview_evidence_20261008_v0.1.0/browser-review.json)。

总体：本地独立→模拟/反演闭环→有限批量→含噪稳健性→局部耦合→响应约束中心/精度
对照→可追溯浏览已贯通；本步完成交付模块，不是年计划100%。下一步回到科学主线，
补齐源对齐0.04/sigma0.03组，在同48观测只新增48拟合，复用旧六组，形成三中心×
两档精度＋无约束参考，分清同精度中心比较与同中心精度比较；尚未执行，不预设改善。
下文的“下一步”、未登记平台等状态均为对应历史步骤的记录，以本节为当前进度。

## Biased-response precision ablation / 偏错响应约束精度消融

第142步一次执行完成：同一48保存观测，固定偏移中心0.02/0.06，sigma_r=0.01→0.03，
新增96拟合，旧四组保存复用。目的：检查中心依赖与随机波动折中。手段：新精度唯一
变化预检＋冻结两臂协议/约束拟合器；原权重、曝光、支持域、三起点及门限不变。
0噪声/源生成/旧拟合/训练，偏移信息是声明合成控制，非独立实测或准确oracle。

Actual campaign548.526 s (low248.855/high254.468); completed_with_retained_blocks_or_limits,
no task error. New96 finite fits:94 interior +2 retained T boundaries;288 optimizer-converged starts.
Optimization forwards16206/115200, backend2/2, packet loads2/2. Selected CPU endpoints12/12
passed unchanged tolerances: relative L2~6.130e-5–7.170e-5, active maximum~5.802e-4–7.331e-4.
Other84 new endpoints not independently propagated. No support expansion/replay/removal of limits.

同精度中心差48四组配对均有限：平均高减低T由501.28→313.00K，绝对均差缩小37.56%，
六源点中心均差均缩小；不是温度精度提高37.56%或导数。弱减保存0.04同时改变中心及
精度，不能单独归因中心效应，本步未新增0.04/0.03组。低/高中心平均绝对误差
424.35→437.76K、477.72→487.91K；相对同中心强约束平均T移+139.96/-48.32K，
绝对误差降低/增加/持平25/22/1和23/25/0。总体有符号均差绝对值虽降，允许源点间
正负抵消，不能替代逐点偏差或平均绝对误差。两弱组各五点SD增、一点降；低组两点
RMSE降，高组一点降。未据此改变默认精度或宣称弱约束更好。

Both new boundaries are observation13, source14500K/11500m/s draw5, T=13925.421746K.
Low strong→weak boundary1→1; high0→1. Six cases share48 observations:288 displayed fits,
only96 new. Pair CSV192 rows compares the same new fits against two references; additional
center-contrast CSV48 rows retains four-case states. Pull uses each case's actual sigma; costs
spectrum/constraint/joint separate, not probability/center-truth rankings. SD(ddof=1) is not CI;
synthetic statistics are not population/experimental precision. CPU tests backend agreement only.

Science16files/833bindings include old138's782sources/11files, old140's6files and old141's
810sources/16files; checked unchanged at execution/report entries. Final report16files/854bindings,
3PNG/SVGsets,6CSV,JSON,bilingualMD;0science/0arraydecodes. All3PNGs reviewed, no layout
regeneration. Sealed creation manifest unchanged; separate review receipt. Not yet on platform homepage.

4独立定向合同通过：协调2项102.42秒，初保存报告/标量2项72.78秒；加入同精度中心差
后单项标量复核4.39秒通过。初报告合同是15文件版；最终16文件版由实际保存标量生成、
库存检查及三图审阅验收，不冒充重跑全部报告合同。4新代码严格检查及Ruff通过，无
整套验证重跑。初实际配置漏填高center_offset在分配/科学计算前被拒绝，补齐后准备；
类型注解/导入修正在报告生成前完成。Python位置警告保留成功退出，未安装、改系统、
改冻结内核/支持域/科学门限；软件夹具不是等离子体准确性证据。

[中文说明](m1/m1_response_precision_sweep.zh.md) / [English guide](m1/m1_response_precision_sweep.en.md) /
[六组结果](../reports/m1_response_precision_report_20261008_v0.1.0/results.zh.md) /
[执行凭据](../reports/m1_response_precision_evidence_20261008_v0.1.0/execution-receipt.json)。

总体：本地独立→模拟/反演闭环→有限批量→稳健性→局部耦合→有限约束→中心偏移→
精度消融已贯通。本步完成受控模块，不是全部年计划。下一步新增平台只读研究总览，
统一第138–142步五类成果导航/图表/中英报告和下载，使用独立适配与版本化登记；旧
SavedComparison仅接受批量schema，不能直接塞入新目录。保留冻结科学及平台来源，
浏览0拟合/正演/数组解码/报告重绘，尚未执行。下文的“下一步”是历史计划。

## Response-center offsets / 响应约束中心偏移

第141步一次执行完成：同一保存48观测，新增中心0.02/0.06、声明sigma_r=0.01，96新
匹配模型拟合；保存无约束/0.04各48结果不重拟合。目的：检查强但偏错的响应约束如何
转移温度偏差。手段：新两臂协调器保持原sigma/mask/0.4s/4096像素/650–950nm/支持域/
三起点及门限，只改变中心。约束为故意偏错的合成控制，不是实测校准或准确oracle；
冻结接口synthetic_oracle标签仅表示设计来源。0新噪声/源生成/旧结果恢复/训练。

Actual campaign duration539.251 s: low245.988 s / high248.970 s. Status
completed_with_retained_blocks_or_limits, no task error. New96 finite fits,95 interior +1 original
temperature boundary; all288 starts optimizer-converged. Optimization forwards15886/115200,
backend2/2, packet loads2/2. Preselected CPU endpoints12/12 passed unchanged tolerances:
relative L2~6.130e-5–7.171e-5, active maximum~5.801e-4–7.331e-4. Other84 new endpoints unchecked.
No automatic reruns, support expansion or omission of retained limits.

相对保存0.04的48配对：低中心平均T位移-247.60K，绝对误差20降低/27增加/1持平；
高中心+253.68K，17降低/31增加/0持平。四组平均绝对温度误差：无约束562.57K、
0.02为424.35K、0.04为398.76K、0.06为477.72K。偏移组均比源值一致组总体误差高，
却仍低于这批无约束结果。低中心六点SD均降、四点RMSE降；高中心六点SD均升、
一处RMSE降。没有普遍单调改善/退化结论，也没有置信区间或实测精度承诺。

Mean paired response/background-slope shifts:-0.01842/+0.01945 low and+0.01849/-0.01905 high.
Spectral chi-square changes relative to aligned range-1.868..+2.268 low and-1.693..+2.427 high,
with broadly similar overall spectral costs~1268–1515. Similar costs can accompany hundreds-K
temperature shifts. Spectrum/constraint/joint costs remain separate; joint costs do not rank center
truth or model probabilities. Paired shifts are nonlinear fit differences, not universal derivatives.
Low retains observation13 at13925.421746K; high releases it yet increases overall error.
CPU checks establish backend agreement, not correct calibration. Texc remains distinct from Te.

Science16files/810bindings include old138's782bindings/11files and old140's6referencefiles;
checked unchanged at execution/report entry points. Report14files/830bindings,3PNG/SVGsets,
4CSV,JSON,bilingualMD;0science/0arraydecodes. All3PNGs reviewed; no layout re-render/refit.
Creation manifest remains unchanged, with independent review receipt. Offline links only, not yet
registered on the platform homepage.

5独立定向软件合同最终通过：协调3项99.88秒，保存标量报告1项通过，标量统计修正后
1项4.46秒通过。初期新协调器误用子状态文件名、夹具路径/缩进问题均在正式运行前
修正；无约束夹具混合联合代价的问题通过显式留空该组约束/联合代价解决。4新增代码
严格检查/Ruff通过，未重复整套验证；夹具不是物理准确性证据。Python位置警告保留但
成功退出，未安装、改系统、改冻结内核/支持域/门限。

[中文说明](m1/m1_response_center_sweep.zh.md) / [English guide](m1/m1_response_center_sweep.en.md) /
[四组中文结果](../reports/m1_response_center_report_20261008_v0.1.0/results.zh.md) /
[执行凭据](../reports/m1_response_center_evidence_20261008_v0.1.0/execution-receipt.json)。

总体主线：本地独立→模拟/反演闭环→有限批量→含噪稳健性→局部耦合→有限精度约束
→中心偏移风险对照。下一步两偏移中心保持不变，sigma_r由0.01放宽至0.03，检验系统
偏移与随机波动的折中；复用当前强约束/无约束/0.04结果与同一48观测，只新增两臂，
新预算/目录事前声明，尚未执行。不预设放宽一定改善。下文“下一步”是历史计划。

## Paired finite-precision response constraints / 有限精度响应约束配对恢复

第140步一次执行完成：同一保存48含噪观测、48新匹配模型分支、144优化起点。
目的：把第139步局部耦合诊断转成可检验的约束恢复收益。手段：新增响应约束快照
与六参数包装器，中心r=0.04、声明标准差0.01，显式synthetic_oracle/非独立实测。
r不锁死，原sigma/mask/0.4s/4096像素/650–950nm/支持域/三个起点不变；旧48基线
保存复用，0新噪声/源生成/旧基线拟合。虚拟约束残差不混入原生光谱像素。

Actual duration 245.142 s, status completed_with_retained_blocks_or_limits, no task error.
48 finite fits: 47 interior converged + 1 original temperature boundary; all 144 optimizer starts
converged. Actual forwards 7795/57600, backend 1/1, observation packet load 1/1. Preselected
CPU draw0 endpoints 6/6 passed; relative L2 ~6.130e-5–7.170e-5, active max ~5.802e-4–7.329e-4.
The remaining 42 endpoints were not independently checked. Sources unchanged; no terminal replay.

六点温度RMSE下降9.5%–41.1%，五点样本SD降低；16500K/11500m/s点SD上升11.4%，
19000K/11500m/s点平均偏差绝对值略升。48对温度绝对误差28降低/19增加/1数值持平
（1e-6K容限），平均绝对误差562.57→398.76K；最大单次1795.09→1216.31K。
原14500K/11500m/s draw5仍到13925.421746K下界，边界数1→1。有限边界计入描述性
统计但不算内点成功；SD不是置信区间、配对计数不是总体概率或实测精度承诺。

Spectrum/constraint/joint chi-square saved separately; joint selects candidates, spectrum-only
costs compared with saved baseline. Spectrum chi-square change positive ~0.0000696–3.9773,
constraint cost ~0.00000551–0.33758. Fitted r ~0.03419–0.04537, pull ~-0.581 to 0.537.
Known synthetic response information is explicitly supplied; the optimizer request contains no
other source vectors, saved baseline initial estimates or scoring targets. No prior-free claim.
Independent-calibration interface requires declared review and pinned evidence; hashes prove
identity, not measurement independence/precision or an actual human review.

Science 6 files / 797 bindings include step138's 782 sources and 11 files, checked unchanged.
Final report v0.1.1: 14 files / 806 bindings, 3 PNG/SVG sets, 4 CSV, JSON, bilingual MD; 0 science,
0 array decodes. All 3 final PNGs reviewed; review sidecar separate from sealed creation manifest.
Draft v0.1.0 retained after scatter title/legend overlap; final separates header/legend/data and
improves Chinese wording, without refitting or new CPU work. Draft not current-source delivery.
New report not yet registered on the platform homepage; direct offline links provided.

16独立定向软件合同最终通过：初13项48.30秒，新增3项30.57秒；零误差夹具出现同轴
范围警告后加最小显示范围，2报告/统计合同32.67秒无警告通过。4新增代码严格检查
及Ruff通过；布局调整后报告模块单独严格检查通过。无全套重跑，夹具不作物理证据。
旧Python位置警告保留且成功退出，无安装、系统策略调整或源内核/科学门限改写。

[中文说明](m1/m1_response_constraint_recovery.zh.md) / [English guide](m1/m1_response_constraint_recovery.en.md) /
[本步中文结果](../reports/m1_response_constraint_report_20261008_v0.1.1/results.zh.md) /
[执行凭据](../reports/m1_response_constraint_evidence_20261008_v0.1.0/execution-receipt.json)。

总体：本地独立→模拟/反演闭环→有限批量→含噪稳健性→局部可辨识性→有限精度响应
约束恢复已贯通。本步完成受控合成模块，不是全部一年研究计划。下一步优先两个约束
中心偏移臂0.02/0.06（sigma_r=0.01），检验强但偏错的约束是否转移温度系统误差；
复用保存0.04结果与原48观测，不重复本步科学计算，新预算/目录事前声明，尚未执行。
下文各步的“下一步”是当时历史计划，以本节为当前进度。

## Six-source local identifiability / 六源点局部可辨识性

第139步一次执行完成：六源点全部accepted、150/150快速正演、1后端、3来源包解码，
21.258秒；0拟合/噪声/CPU传播/训练。目的：定位第138步温度噪声波动中值得检验的
参数补偿机制。手段：固定原观测sigma/mask/曝光/支持域，复用边界感知二阶微分，
两步长0.001/0.0005；用列余弦、支持坐标SVD、温度干扰投影与同点理想约束对照。

Numerical acceptance6/6;25predictions and1365fit pixels each. Two-step max relative column
change~2.4023e-7/0.01;baseline fast/savedCPU L2~6.176e-5–7.088e-5,active max~5.895e-4–7.207e-4
within original tolerances. Baseline checks are not CPU derivative checks. Rank6at1e-10relative
threshold,condition99.544–106.466;weak support vector dominated by T/response tilt/background slope.

全自由温度切向量能量保留43.626–44.636%，理想固定响应99.861–99.870%，固定B及b
98.029–98.069%，同时固定99.893–99.902%。两两温度列余弦较小并不排除联合补偿。
单位加权谱变化的温度尺度，全自由483–816K、理想固定响应319–545K，预测尺度比
约0.661–0.669；不是实测SD或置信区间，更不是已实现的精度提升。
无重叠最近线中心窗口中826.452与750.387nm约占64%投影温度能量；12窗口＋补集
加总1365像素/单位占比，不据此删线或宣称独立逐线信息。激发温度仍不等于电子温度。

Science5files/796bindings,old138science11files andoldbatch82included/unchanged. Final report
v0.1.1:15files,3PNG/SVGsets,5CSV,JSON,bilingualMD,0science/0arraydecodes;all3finalPNGs reviewed.
Draftv0.1.0 retained afterlegend overlap;v1.1 fixeslayout andaddsCSVhelper sourcepin,not science.
Draftnotcurrent-source delivery. Reportnotyetregisteredinstep137platform;offline links available.

Focused tests finalaggregate6unique cases:initial5pass/1failin78.56s,fixture0.1s→0.4s scaling
repaired;thatcase plus saved-onlyreport checks passes29.92s. No science/tolerance changed.
Strict4newcodefiles/Ruffpassed;afterlayout change reportmodule separately strictpassed.
Tiny32pixel stubs are software-only evidence,not accuracy;no installs or systempolicy changes.

[中文诊断说明](m1/m1_source_point_diagnostics.zh.md) / [English guide](m1/m1_source_point_diagnostics.en.md) /
[本步中文成果](../reports/m1_source_point_diagnostics_report_20261008_v0.1.1/results.zh.md) /
[执行凭据](../reports/m1_source_point_diagnostics_evidence_20261008_v0.1.0/execution-receipt.json)。

总体主线已从含噪稳健性推进到可检验的参数耦合诊断。下一步增加独立响应约束的反演
接口，显式标注约束来源/精度/合成oracle，复用保存48含噪观测做匹配速度模型对照，
与旧保存无约束结果比较偏差/离散度/边界数，不重抽、重拟合旧基线或混合不同代价。
尚未执行该对照，不把局部理想固定收益说成已实现的误差下降。

## Saved-mean noisy robustness / 保存均值的有限含噪稳健性

第138步已一次执行：6源点×8新抽样、48就绪观测、96双模型分支、288起点。
目的：观察噪声导致的恢复波动，避免仅两次重复支持过强结论。手段：复用第136步
保存的CPU无噪声均值及sigma/mask/0.4s曝光，新独立SeedSequence熵；仅观测请求
进入双模型拟合，真值在恢复阶段结束后用于评分。旧2次不混入新8次，不重跑旧批量。

Actual status completed_with_retained_blocks_or_limits,94interior branches/2temperature-boundary
branches retained,all96finite;48ready,288optimizer starts,16871optimization forwards/115200ceiling,
12preselected noisy endpoint CPU propagations/passes,1backend,0source generation/rescaling.
Duration542.804s,no error/budgetviolation. Two limits:14500K/11500m/s draw5,both width models,
temperature lower bound13925.421746K. No support enlargement/replacement draw or terminal replay.

匹配速度模型六点温度样本SD357.4–967.2K，最大单次温度误差1795.085K；最大速度
绝对相对误差3.7962%。48有限代价差47正1负（16500K/11500m/s draw4，−2.537218），
47对同时内点收敛。有限边界解计入描述性诊断并另列状态，不作为内点成功；样本SD
不是置信区间，负值频率不是模型概率。固定权重为oracle开发权重，不是实验权重方案。

Independent saved-scalar report:3PNG/SVG sets,4CSV,JSON,bilingualHTML/MD,16files,
0science/0arraydecodes. All3PNGs visually reviewed,no browserHTML-layout claim;creation-time
manifest status retained,review separately receipted. Science11files/782sourcebindings verified,
oldbatch82files preserved;report bound to every science output. New report not yet registered
in the step137 platform catalogue;direct offline links are available.

Software:11coordinator contracts passed146.54s,2report contracts passed26.47s;13unique contracts.
After strengthening full scientific-output bindings,one saved-only report contract passed25.71s,
not another science run. Strict4newcodefiles/Ruff passed. Tiny32pixel stubs test software contracts,
not physical accuracy. Existing Python-location warning retained withsuccessful exits,no installs.

[中文说明](m1/m1_saved_mean_robustness.zh.md) / [English guide](m1/m1_saved_mean_robustness.en.md) /
[本轮中文结果](../reports/m1_saved_mean_robustness_report_20261008_v0.1.0/results.zh.md) /
[执行凭据](../reports/m1_saved_mean_robustness_evidence_20261008_v0.1.0/execution-receipt.json)。

总体：本地独立→模拟/反演闭环→有限批量→平台展示→新含噪稳健性已连通，尚不是
全部研究计划完成。下一步用有限预算的尺度化像素Jacobian、列相关与SVD定位温度/
柱密度/背景/响应局部退化和谱线信息来源，再选约束或曝光消融；不盲目扩样、不中途
放宽域来掩盖边界，不把局部诊断当全局辨识证明。

## Saved batch platform integration / 保存批量接入本地平台

第137步完成5只读归档＋1批量比较接入，保留2显式配方。目的：把第136步的真实模拟
成果变成统一可读、可下载的本地平台；手段：独立SavedComparison适配层读取封存JSON，
绑定manifest/子任务输入，严格URL白名单保留原HTML及相对链接，零科学重算。
六点表、4图、18匹配恢复行分开off/noisy、18有符号配对、原批实际／预算表、中英
HTML/MD和CSV/JSON/PNG/SVG下载已接入。含噪CPU未独立核对、无解对照和负值均保留。

Actual catalogue852sources,2recipes,5terminal archives,1comparison,0session tasks;
browsing0science/0array decodes/0report renders. Original batch counters remain6305forwards,
108starts,18CPU,not new step137execution. Default profile selectsnewv0.1.2;immutable import
index andold configurations untouched. Frozen batch/report generators andscience files notedited.

Focused Python33cases finalpass (initial29pass/4fail;3loopback access failures passedapproved,
1test exception-type fixed);frontend11pass,strict4codefiles/Ruffpass. Import-cycle repair only
newadapter delayedinspector,notfrozen science. Actual browser Chinese/English and4loaded figures
observed;childclick latercontroltimeout notclaimed. No repetitive fullscientific suite.
Restrictedport65285service stopped,empty sessionretained;approved loopbackservice55531freshsession.
Finite actual GET delivery24original-byte transferspassed (18comparisonfiles+6bilingualchildlinks);
104initially enumeratedfilebindings unchanged,science0/arraydecodes0/renders0. Immutable import
index/oldv1.1 configprevioushashes unchanged,old58784serviceclosed without deletingfiles.
[只读交付凭据](../reports/m1_batch_platform_evidence_20261008_v0.1.0/delivery-receipt.json)。

[中文平台说明](m1/m1_batch_platform_integration.zh.md) / [English guide](m1/m1_batch_platform_integration.en.md)。
总体主线：本地独立 → 单景闭环 → 有限批量实际执行 → 对照报告 → 统一平台展示已连通。
下一步固定源点/仪器建立明确新预算的有限含噪恢复稳健性任务，报告偏差/离散度和
模型代价差变号频率，不重跑现有三任务，不把两次噪声样本解释成置信区间。

## Actual finite-batch science and comparison / 有限批量实际执行与对照

第136步实际运行第135步准备批量一次，3子任务全部completed。目的：从单景闭环推进
到有限温度/展宽矩阵的真实数值结果。手段：不改冻结科学内核、697来源、参数、预算，
沿用CPU生成→曝光→噪声→仅观测双模型恢复→拟合后评分，独立新模块只消费保存结果。

Actual6source points,18native4096-pixel observations,36interior-converged branches,
108optimizer-converged starts,1365fit pixels/observation,12/12preselected off CPU passes.
Counters:3backends,6generation CPU/6fast,6scaled rows,12noise draws,108starts,
6305optimization forwards/43200ceiling,12endpoint CPU;CPUtotal18/18.
Per-temperature forwards2143/2115/2047,durations169.608/169.828/169.814s;batch552.630s.
All6primary plans selected0.4s;all6controls retained infeasible_interval,no budget raise/retry/resume.

无噪声匹配模型最大温度误差0.02197K、速度绝对相对误差0.09084%；含噪对应最大误差
1439.824K/1.7052%。18对有限模型代价中17正1负（16500K/9000m/s draw1约−4.96717）；
如实保留，不把收敛或代价差解释成准确率/模型概率。仅每点2含噪重复，不给置信区间。
6生成CPU/快速核对通过既定门限；含噪终点没有独立CPU核对，不借用off的通过分母。

Saved science82files;valid comparisonv0.1.1 has18files:4PNG/SVG sets,4CSV,JSON,bilingual
HTML/Markdown andmanifest. Final rendering6NPZdecodes,0newscience/optimization. Common0.1s
reference spectra use original edges;relative temperature response mask24/25pixels is display-only,
not the1365-pixel fitter mask. All4final PNGs visually inspected,no browser HTML-layout review.
Draftv0.1.0 retained afterlabel overlap;generator changed so draftnotcurrent-source delivery.

Initial report tests4failed/6passed due missing original task/instrument metadata in legacy software
fixtures;fixture repaired without changing science. Final10passed in235.34s,strict2sources/Ruff
passed. Old2archive statepins andpreparation receipt remain unchanged;not a repeated50-file audit.
Local Python location warning retained withsuccessful exits;no dependencies/system policy changed.

[中文执行说明](m1/m1_scenario_batch_execution.zh.md) / [English execution report](m1/m1_scenario_batch_execution.en.md) /
[中文比较成果](../reports/m1_local_batch_comparison_20261008_v0.1.1/index.zh.html) /
[执行凭据](../reports/m1_local_batch_execution_evidence_20261008_v0.1.0/execution-receipt.json)。
总体：本地独立运行、单景闭环、有限扫描科学执行与对照报告已完成；不是全部研究计划
完成。下一步（第137步）把3新终态任务及比较报告接入本地平台只读导航、参数表与图示，
使用保存结果，不重跑本批/旧算例，不再次陷入物理计算验收循环。

## Finite scenario batches / 有限批量配方与总预算

第135步完成有限批量协调器及实际新计划准备。目的：从单场景闭环推进到可控的温度/展宽
比较。手段：冻结基础配置哈希，仅改显式源参数/宽度/种子/ID，复用原支持域、单任务
预算和科学流程；先逐配方预览再加总预算，运行接口顺序一次、失败停止、不隐式续跑。

Actual plan:3temperatures14500/16500/19000K ×2velocity sigmas9000/11500m/s;
3fresh prepared children,6source points,18observation slots,36paired branches,108starts.
Worst-case CPU18=6generation+12noise-off endpoints;optimization forward calls43200.
All8actual scientific counters0,no batch/child run claim,no new scientific arrays or training.
34focused contracts passed in126.01s,strict2sources andRuff passed. Fixture execution tests do
not establish new physical accuracy. Local Python-location warning retained;successful exits.

汇总JSON接口保留每配方源参数、声明分母、分支状态、曝光无解、实际/预算、预选CPU
核对、逐观测恢复值与合成误差；无噪声/含噪不混合，不丢失败及未执行项。汇总只读JSON，
不加载NPZ或重算光谱。计数无法核对时保留null与不完整标记，不以已知计数之和冒充总量。
准备失败留痕；运行中写入或硬杀导致的清单差异拒绝读取，不自动修复/重跑。

[中文批量说明](m1/m1_scenario_batch.zh.md) / [English batch guide](m1/m1_scenario_batch.en.md) /
[准备凭据](../reports/m1_local_batch_evidence_20261008_v0.1.0/preparation-receipt.json)。
总体：本地独立运行、单景科学闭环、成果场景库已完成；有限参数扫描的计划及执行接口
已具备，本批尚未科学执行，也未新增批量对照图或平台比较页。下一步（第136步）显式
运行这份有限批量一次，生成六源点结果及温度×展宽对照，汇报真实曝光可行性、恢复
偏差与计数；不重算第129/133步，不把预算当成果，不重复旧界面验收。

## Local scenario catalogue / 本地新旧场景成果接入

第134步完成本地场景库v0.1.1：2配方/2只读终态归档，默认迁移入口读取独立本地入口
登记，绑定工作区身份、原迁移索引和新版配置哈希；不改写原索引、v0.1.0或科学任务。
目的：将新科学成果变成平台可定位、可读的记录。手段：已有来源/文件清单检查后，
读取保存JSON显示源SI参数、曝光无解记录、耗时、预选CPU通过分母和8类实际/预算表。
新结果1912/14400调用，旧结果2032/14400，都是保存计数，不重新执行。

24 focused Python contracts passed:22non-HTTP in sandbox,2HTTP with approved local loopback;
9frontend tests,strict3sources,Ruff passed. Actual750bindings/2recipes/2archives/0session tasks.
Six HTTP transfers byte-matched saved reports/figure/tables;all50scientific files match step133
receipt;demo remains900bindings. New science0,preparations in actual UI0,no NPZ decoding/training.

实际中英页面、参数和曝光展开、新英文报告链接已检查，截图另存。后续一次报告图片加载
检查因浏览器审批超时未完成，不绕过安全检查、不宣称通过、不继续重复验收。初始测试
临时目录与沙箱10013限制分别以新本地临时目录、获准回环检查解决；未改系统安全设置。
本机服务127.0.0.1:58784保留供用户查看；已封存原报告渲染凭据不改写。

[中文接入说明](m1/m1_local_scenario_catalogue.zh.md) / [English guide](m1/m1_local_scenario_catalogue.en.md) /
[接入凭据](../reports/m1_local_catalogue_evidence_20261008_v0.1.0/catalogue-receipt.json)。
中英说明、README与简明日志同步。总体：独立运行、新模拟闭环、成果平台接入均完成。
下一步（第135步）实施多配方批量计划与总预算预览，准备有限温度/展宽组合和跨场景
结果汇总接口；不把接口验收当新增物理验证，不重复审计本次归档。

## Fresh local scenario execution / 本地新场景实际执行

第133步执行第132步新准备的独立任务一次。目的：让本地迁移工作区真正产出新光谱、
曝光计划和双展宽恢复，不停留在读取旧结果。手段：冻结本地配方和694来源，沿用原CPU
输运、仪器、曝光约束及多起点算法，不改物理内核、不重放旧算例。

Actual terminal state completed in167.475s:2source points,6native4096-pixel observations,
12interior-converged branches,36/36converged starts,1912optimization forward calls/14400limit.
Generation CPU2/fast2,scaled means2,noise draws4,preselected off CPU endpoints4all passed;
full CPU total6. Each observation has1365fit pixels. No budget increase,retry,resume or training.
Both primary40k plans selected0.4s;both60k control plans retained infeasible intervals.

生成CPU/快速相对L2为7.07693e-5/6.18288e-5，4预选终点通过既定1e-3/7e-3门限。
源点速度标准差9000/11500m/s，off匹配模型恢复9008.162/11506.448m/s；六观测的
恒波长减恒速度代价差均正。但含噪温度误差可达约-999K/+577K，不将收敛等同准确。
两次含噪重复只描述，不给置信区间/模型概率；含噪终点未独立CPU核对。

New outputs25files with3PNG/SVG sets,SI parameter/start/cost/planning tables and bilingual indexes.
Three saved PNGs visually inspected;no separate HTML browser-layout review or full-suite replay.
Runner checked source bindings before/after and terminal inventory. Historical case25files unchanged.
Receipt sits outside sealed task directory;original render receipt not rewritten. Python location
warning retained,successful exit;no dependency installation/system policy change/old-root deletion.

[中文执行说明](m1/m1_local_scenario_execution.zh.md) / [English execution report](m1/m1_local_scenario_execution.en.md)。
[新保存结果](../reports/m1_local_prepared_20261008_v0.1.0/review/index.zh.html) /
[执行凭据](../reports/m1_local_scenario_execution_evidence_20261008_v0.1.0/execution-receipt.json)。
中英说明和简明日志同步。总体：新目录已完成新场景端到端科学执行，非整个研究计划完成。
下一步（第134步）：登记本次completed成果，接入本地场景库的新旧报告导航及预算/实际
计数展示；消费保存结果，不重跑科学计算。

## Self-contained local migration / 原目录依赖解除

第132步优先响应“原目录可能丢弃”，将第131步的只读外部绑定改为本地导入。
目的：使当前项目运行、成果读取及新任务准备独立于原目录。手段：保存逐文件可核对的
迁移前ZIP，按依赖图本地化路径、目录身份、文件哈希、有效内容摘要和长度，再发布新
运行元数据。首版4254文件快照/1160元数据变化；修正版补齐终态清单长度约束，快照和
失败检查分别保留。新哈希有明确导入来源，不冒用原验证身份；不降低科学校验器约束。

Isolation passed with old-root opens/stat/listing denied:0access attempts,900demo bindings,
724scenario bindings,6saved learning models/192observations,4096native pixels/counts read.
Frozen model coefficients and192saved input rows also loaded under original-root denial;
all6models available,labels not used,no training or prediction requested.
Imported stage131 recipe/prepared state validated;fresh local recipe/task prepared with8zero
counters. NPZ decoding occurred only to view a saved spectrum,not to rerun simulation/fitting.
849binary payload/image/PDF files and267core Python files byte-matched the first snapshot.
Scientific runs0/listeners0. Numerical kernels,physical values and saved outcomes not recomputed.

本地环境的激活脚本、editable元数据及控制台启动器离线本地化，pytest/pip/arspec实际
入口可执行；不安装、不联网、不修改系统执行策略。仍依赖本机已安装Python，而非旧
项目目录。旧Git50提交以完整bundle保留，当前Git元数据不覆盖/不自动提交。
旧缓存/联接/打包wheel不作为必要数据；撤销的AGENTS没有恢复成当前指令。

15 scoped migration/entry tests passed;strict4-source typing and Ruff passed. Prior byte-size
failure retained;corrected metadata graph imported in v0.1.1. Current default entry reads the local
index/configurations,not legacy-links. This is accepted local independence,not proof of every
historical audit script or portability to arbitrary machines. No original directory deletion.

[中文完整迁移](notes/workspace_self_contained.zh.md) / [English guide](notes/workspace_self_contained.en.md)。
[隔离凭据](../migrations/20261008_full_v0.1.1/standalone-check.json)。中英说明与日志同步。

总体：当前平台及已验收的科研运行路径已不要求保留原目录；原始证据和版本历史在本目录
可恢复。下一步（第133步）执行新本地prepared任务一次，回到光谱/曝光/双展宽恢复主线。

## M1 workspace copy and constrained recipes / M1 新工作区与受约束配方

第131步落实“复制到新目录继续开发”，并完成上一阶段预定的受约束配方生成与版本登记。
目的：保护历史成果身份，建立新场景参数变化的明确入口，使后续模拟在新目录独立执行。
手段：逐文件哈希复制、只读旧来源绑定、新环境editable路径切换、严格配方结构与原支持域/
预算验证、完整配置和平台登记生成。既有科学内核、原数据、原报告和原目录权限不改写。

Copied 11,045 files / 793,597,768 bytes; retained destination Git, excluded old Git/revoked AGENTS,
linked node_modules and generated caches. Two wheel read failures retained; final explicit
code-wheel exclusion completed the copy. Runtime imports destination src; legacy console exe
shims are not all relocated. Historical absolute-path evidence still requires the original root.
This is a local development continuation, not standalone delivery or evidence rebasing.

Actual metadata checks:724 final stage130 bindings,101 earlier scientific files and25 stage129
files matched both original and destination copy. Saved demo entry:907bindings/9observations/
18branches/6historical CPU passes; historical scenario entry:727bindings/1recipe/1archive.
These are saved/read-only outcomes, not new scientific execution.

新配方：Texc=16500 K、总上能级柱密度1.10e10 m^-2、速度标准差9000/11500 m/s、种子
202610081；背景/响应项显式声明，继承原物理来源、仪器与预算。登记状态为
registered_not_executed，新配方页面校验699绑定/1配方/0归档。独立新任务已prepared，
2源点/6观测槽/12分支/36起点，上限14400次优化正演、6次CPU传播；8计数器全0。
没有抽样、拟合、CPU传播、NPZ解码、监听或新科学图谱；未提高预算。

48 scoped Python tests passed (copy9/entry7/recipe11/pipeline21); strict checks passed for5core
new sources plus1focused handoff script. Ruff/format/help checked. Initial source snapshot predates
the documented stage130 UI fix; failed audit retained and final-review snapshot used instead.
Legacy Windows PowerShell refused the wrapper before Python startup; no policy bypass/change.
Direct Python entry is the supported route; its focused final result is recorded separately,
without rebuilding recipes or replaying science. No new browser visual review/full-suite replay.

[中文迁移说明](notes/workspace_migration.zh.md) / [English migration guide](notes/workspace_migration.en.md)。
[中文配方说明](m1/m1_scenario_recipe_builder.zh.md) / [English recipe guide](m1/m1_scenario_recipe_builder.en.md)。
[交接凭据](../migrations/20261007_v0.1.0/handoff-receipt.json)。中英简明日志同步。

总体：M1已从固定场景任务入口推进到“明确参数请求→版本配方→独立prepared任务”。
下一步（第132步）只执行新任务一次，生成新谱、曝光规划、同观测双模型恢复及中英报告，
按实际终态报告成功、阻断或预算限额，再安排有针对性的参数扫描。

## M1 explicit new-scenario task entry / M1 新场景显式任务入口

第130步将第129步完整流程接入独立平台页面。目的：通过页面预览预算、显式准备/运行，
集中查看状态与保存成果。手段：复用原科学协调器，新增固定配方/旧结果登记、一次性串行
运行入口、幂等请求、终态文件白名单导航；科学源码与旧结果不修改，没有新增物理过程或数据。

Read-only SI/config/budget preview decodes0NPZ and requests0science. Explicit preparation freezes
source/slots/budgets in independent directories; run requires a separate confirmed POST. One active
worker, no polling/automatic retry/resume. Owner Future distinguishes starting/running from the
last sealed prepared checkpoint; full inventory verification is reserved for inactive/terminal states.
Preparation and execution entry failures retain separate receipts outside scientific directories.
Loopback-only exclusive listener, origin/capability/body-size checks and fixed artifact allowlists.

34scoped Python tests (13new/21coordinator contracts),7frontend tests,strict3-source typing/Ruff/
format/help passed. Initial restricted HTTP errors10013 retained; approved local-only checks passed.
Actual PowerShell CheckOnly from outside the project succeeded:724bindings,0science/no listener.
Actual page prepared1metadata-only task with all8counters0 and no runner claim; no actual scenario
was rerun. Archived metadata and3response bodies (PNG,SI CSV,state) matched original bytes.
Actual Chinese task state and English saved report/native spectra inspected; language-toggle status
message issue fixed in display code with a focused frontend check, not scientific replay.

旧900来源绑定、101既有科学文件及第129步25文件保持原字节。6观测/12分支/36起点及4个
CPU通过是保存历史结果，不是本步新算例或对所有含噪终点的验证。检查凭据单独保存，
不改写原待人工检查标志；没有全套测试重放、训练或实验精度/置信区间/全局最优宣称。

总体：M1“新配置→模拟→规划→观测→双模型恢复→报告”已有命令行完整执行与本地任务入口；
本步完成平台接线，不代表整个一年期研究计划完成。中英说明和简明执行日志同步。
[中文任务入口](m1/m1_scenario_browser.zh.md) / [English task entry](m1/m1_scenario_browser.en.md)。
下一步：受约束场景配方生成与版本登记，在既有支持域内修改源参数并自动保存参数/来源/
预算，为新的参数扫描提供输入；不重复验证旧算例。

## M1 config-driven new-scenario pipeline / M1 配置驱动新场景模拟—反演流程

第129步完成独立流程协调层及一次新场景正式执行。目的：减少人工串接脚本，让新配置
直接产出模拟、规划、观测、恢复与报告。手段：复用既有CPU/快速输运、曝光约束、
探测器抽样和双模型优化；准备冻结来源/槽位/最坏预算，显式一次运行，真值只事后评分。
不伪造旧曝光研究格式，不追加不需要的中间研究；旧三点演示及900绑定/101科学文件不变。

Actual one-command CLI execute, independent output:694source bindings;preparation0array decodes/
0scientific calls. New source Texc15500K,N1.05e10m^-2,velocity sigmas8500/10500m/s;not electron
temperature,gas temperature or mean flow.2source CPU/2fast checks passed;both primary plans0.4s,
2high-target controls infeasible_interval retained without invented observations.
6new native observations (off+2shot_read per point),4096pixels/1365usable each;12paired branches/
36starts all interior-converged.1backend/2mean scalings/4draws/2032iterative forwards/4preselected
off CPU endpoints.4endpoints within1e-3L2/7e-3active tolerance,max7.3141e-5/7.3846e-4;other8not
independently CPU-checked.Explicit budgets respected;no old scene replay or training.

Ideal recovered sigmas8508.616/10507.029m/s versus8500/10500. Noisy means8680.224/10442.428,
sample SD126.357/85.572,n=2—descriptive only.6positive paired cost differences,not probabilities.
Execution146.964s includes checks,persistence/rendering,excludes preparation;not a benchmark.
72SI rows/36start rows/6paired rows/4planning rows;3PNG/SVG pairs and bilingual offline MD/HTML
navigation saved.6packet/result arrays exact;residual=(prediction-observed)/saved_sigma with NaN
outside mask.Three actual PNGs inspected;HTML local-link existence checked,not browser UI-tested.

74scoped tests (21new/53related),47.78s;strict3-source typing/Ruff/format/help passed. Tests cover
source drift,load-time config changes,budgets,no overwrite/run-once,blocked planning/source/noisy
rows,and preservation after interruption;tiny arrays are software fixtures only. Original renderer
pending-manual-review receipt retained;manual review recorded separately. No new physics/data,
full-suite replay,CI/global-optimum/experimental-accuracy claim. Bilingual guides/log synchronized.

总体：M1主线已由旧三点只读演示推进到新场景的配置化完整执行；输出和预算独立。
[中文流程说明](m1/m1_scenario_pipeline.zh.md) / [English workflow](m1/m1_scenario_pipeline.en.md)。
下一步接入平台“新流程任务”入口，提供预算预览、显式运行、状态与新报告导航；
不为页面接线重复运行本次算例。

## M1 unified read-only local demo / M1 统一本地只读演示入口

第128步完成一个启动命令、一个本地地址、四个中英视图。目的：让实验前的模拟成果
可以直接演示，减少分散启动脚本。手段：精确绑定既有曝光/反演配置，复用只读状态与
保存图谱读取；新增总览、保存模拟谱、曝光状态导航，并在内存中挂接原反演页。
冻结科学源码和结果不改写；没有曝光执行、拟合、抽样或训练按钮。

Actual service:900 deduplicated source/output/config/code bindings;101 prior task/input/recovery/
atlas files byte-preserved. Startup and overview decoded0arrays;scientific calls0 throughout.
Three off spectra (obs-000/003/006):4096native pixels/4097edges/1365usable, geometry/counts/masks
exact against saved arrays;200–1100nm nominal view plus811nm native steps, without interpolation.
All8 bilingual view routes share one loopback origin;12 original downloads hash-matched.
10 mutation/cross-origin/out-of-range/unknown requests rejected. Current3tasks completed;
3plan_blocked controls retained;historical queued snapshots unchanged.9obs/18branches/54starts
and6historical CPU passes exposed, not recomputed. Mounted obs-007 velocity11032.041368m/s.

27scoped Python tests (14new/13related),48.38s;7frontend tests;strict3-source typing/Ruff/format/help
passed. Actual PowerShell -CheckOnly succeeded from outside the root;no listener created.
Early restricted-temp/socket checks and one wrapper timeout retained as environment limitations;
final checks passed in the approved local-only environment without security/policy changes.
Actual Chinese overview/third-point spectra/exposure states/mounted recovery and English overview
inspected;6screenshots saved. Owned review service stopped and app resources closed.
No full-suite/science replay,new physics/data,CI/global-minimum/model-probability/accuracy claim.

总体：名义仪器M1的“正演→曝光规划→三任务→观测→双模型恢复→三点图谱”已贯通，
现在也有一键只读演示入口；这不是整个一年期研究计划完成。
[中文入口说明](m1/m1_demo_hub.zh.md) / [English guide](m1/m1_demo_hub.en.md)。中英说明与简明日志同步。
下一步推进新场景的配置驱动成套模拟—反演流程及结果导航，减少手动连接多个脚本；
旧三点保留为只读基准，新场景使用独立输出、显式执行与明确计算预算。

## M1 read-only recovery results browser / M1 只读三点反演结果页

第127步完成独立只读结果页。目的：将已保存的三点光谱、参数、残差、起点记录与状态
集中到可直接查看的入口。手段：精确绑定第126步图谱及来源，提供只读API与中英页面；
读取保存数组并按原生像素边界显示，不重跑曝光、抽样、拟合或CPU正演。
9观测/18分支/54起点，6条历史CPU通过记录与3条无解规划保留；12类下载接通。

Actual final service:893 deduplicated source/output/config/source-code bindings,13 saved atlas files,
101 deduplicated prior task/input/recovery/atlas files byte-preserved. Startup array decodes0;
scientific calls0 throughout browsing,refresh,selection,language changes and downloads.
Actual obs-007:4096native pixels/1365usable, geometry/counts/sigma/mask/predictions/residuals exact
against saved arrays; velocity11032.041368m/s, separate wavelength m /velocity m s^-1 units.
12HTTP download byte hashes matched;10write/cross-origin/out-of-range/unknown requests rejected.
Loopback exclusive bind, same-origin checks, allowlists, pre/post source checks and no polling.
Source/observation API failures clear stale plots,tables,links; saved failed/limited slots retained.

26scoped Python tests (13new/13related),49.31s;7frontend tests;strict3-source typing/Ruff/format/help passed.
Actual Chinese/English pages inspected using browser control; untranslated internal velocity name
corrected only in display alias,7frontend tests passed afterward. No full-suite/science replay.
Actual screenshots saved, including the third noisy row's native-step plots and saved residuals;
English refresh completed. Preliminary and final owned review services stopped, scientific calls0.
No new physical process/data, CI/global-optimum/model-probability/experimental-accuracy claim.

总体：名义仪器M1模拟闭环“正演→曝光规划→三任务→观测→双模型恢复→三点图谱→结果页”贯通。
[中文结果页说明](m1/m1_recovery_results_browser.zh.md) /
[English results browser](m1/m1_recovery_results_browser.en.md)。中英说明与简明日志同步。
下一步整理统一本地演示启动入口与结果导航，连接现有模拟、任务状态与反演页面，
减少分散脚本操作；不为入口整理重跑已保存的三点研究。

## M1 incremental three-point exposure atlas / M1 增量三点曝光反演汇总

第126步完成第三点与三点只读汇总。目的：结束0.4 s规划的三速度点闭环，统一展示结果。
手段：显式运行剩余row-002一次，仅对新增3条观测做6分支/18起点反演，随后只读合并
第125步与新增结果。新增分支全部内点收敛，2个新增CPU终点通过；前两点不重抽样、不重拟合。
当前三任务全completed，9观测/18分支/54起点，3条plan_blocked控制完整保留。

Actual third job:1mean scaling/2noise draws/0fullCPU transport,fit,training;43726.661counts
expected peak at index2783/air811.608887nm, noisy43840/43671;3ready rows×4096,1365usable each.
Incremental recovery:18attempts/1013iterative forwards/1backend/2endpointCPU,0draws/source generations.
Ideal velocity11006.729m/s versus11000;noisy11032.041/10979.567m/s;mean11005.804,SD37.105,n=2.
Ideal excitation16500.013K versus16500;excitation temperature is not electron temperature.
NewCPU maximumL2 6.4583e-5/active maximum6.1509e-4, within1e-3/7e-3.6total passing CPU records
include4 inherited records, not6new propagations.9paired cost deltas positive, not model probabilities.

Seconds job/prepare/recovery/atlas=6.010/5.946/59.808/8.302 including checks,persistence,plotting,
not benchmarks.Atlas scientific calls0;108SI parameter rows/54start rows/9paired rows exported.
Third fit806 source pins;atlas876 pins;69prior bundle/input/task/stage125 files byte-preserved.
Native geometry/supports/weights/budgets/identities checked;duplicate or incomplete unions rejected.
All failed/limited branches retained;original indices and run directories saved alongside new indices.
Two actual atlas PNGs inspected, corresponding SVGs preserved;no recomputation for graphics.

43 scoped tests (13new/30related) passed30.19s;strict3-source types/Ruff/format/help passed.
2empty-legend warnings belong to the older recovery software stub, not atlas production data.
Nofullsuite/globalminimum/CI/experimentalaccuracy claim.New nominal physics/process/data0.
Historical queued snapshots/receipts unchanged;current child taskAPI shows3completed.

总体：“正演 → 曝光规划 → 三任务 → 原生观测 → 双模型反演 → 统一三点图谱”闭环完成。
[中文三点说明](m1/m1_planned_exposure_atlas.zh.md) /
[English three-point atlas](m1/m1_planned_exposure_atlas.en.md)。双语说明与日志同步。
下一步增加独立只读反演结果页，集中显示三点光谱、参数、残差、状态和下载，不打开即计算。

## M1 planned exposure paired recovery / M1 规划曝光双展宽反演

第125步完成规划曝光的反演适配层与一次正式计算。目的：把可见模拟谱推进为可检查的
参数恢复，比较相同观测下的恒波长/恒速度模型。手段：逐元素复制两份已完成0.4 s任务的
6条原生观测及权重/掩码/曝光，12分支各3个预声明起点；不重抽样，不读真值设初值。
全部12分支内点收敛，36次起点记录完整保留；4个预选理想均值终点CPU对照通过。

Actual: completed;6 observations/12 branches/36 attempts/2052 iterative forward calls,
1 backend construction and4 endpoint CPU propagations;0 new draws/source generations.
Preparation7.527s, explicit run112.304s (package112.236s), including checks/persistence/rendering,
not a benchmark. Ideal recovered velocity sigmas8009.147/9507.747m/s vs declared8000/9500.
Noisy pairs: mean8116.568/9330.885m/s, sample SD13.340/104.927m/s, n=2 each—descriptive only.
All6 paired WLS cost differences favour the velocity law under declared supports, not probabilities.
Truth read only after every fit returned; excitation temperature is not electron temperature.

Binding820 sources; six packet fields exactly preserved. Old19 bundle/input files +16 files per
completed job +1 pending state (52 protected files) unchanged. Third task remains queued and
3 plan-blocked rows retained. Four CPU comparisons: maximum signalL2 7.5160e-5 and active
relative maximum7.7155e-4, within1e-3/7e-3; other8 endpoints not independently CPU-checked.
Both saved-only figure pairs PNG/SVG inspected;72 SI parameter rows and36 start rows exported.
Velocity estimate units and common800nm wavelength-error units recorded separately.

62 scoped Python tests (16 new/46 related) passed29.57s; strict3-source types/Ruff/format/help pass.
Two empty-legend warnings occur only in the rendering software stub without physical scores.
No full-suite/global-optimum/CI/experimental-precision claim. Frozen code and browser unchanged;
independent packageAPI/CLI plus results, no browser recovery button. No new physical data/process.

总体主线：“CPU正演 → 曝光规划 → 任务执行 → 原生观测 → 双模型反演 → 参数/残差报告”已贯通。
[中文反演说明](m1/m1_planned_exposure_recovery.zh.md) /
[English planned-exposure recovery](m1/m1_planned_exposure_recovery.en.md)。说明与简明日志双语同步。
下一步：显式完成第三个速度点0.4 s任务，只反演新增观测，再只读合并三点图谱；不重跑本步。

## M1 independent exposure-task browser / M1 独立曝光任务页面

第124步完成独立本地曝光页面。目的：将曝光规划、任务状态和可见光谱结果集中到可操作
入口，避免清单历史queued状态遮蔽真实进度。手段：绑定完整规划与输入快照，复用第123步
任务API；GET／语言切换／选择只读，带幂等键的按钮POST显式运行一份，运行时只读轮询。
不改旧冻结工作台、源码、输入或第一份任务结果。失败／无解记录、未知提交结果保留。

Actual one explicit browser click executed row-001 at 0.4 s: completed, 3×4096 native counts,
one ideal off mean and two fresh shot_read draws; all ready with 1365 usable pixels each.
Expected strongest count: 44266.931 at native index2783/air811.608887nm; noisy44465/44354.
Task7.007s includes source checks/persistence/original plotting, not a benchmark.
One mean scaling / two draws; zero new full CPU transports, fits or training.
Browser confirmation interruption was inspected, never blindly retried; durable request count1.
Live status: completed/completed/queued plus3 retained plan_blocked rows. Row002 bytes unchanged.

Startup801 deduplicated source bindings; mutable pending states not frozen as science inputs.
Prior19 immutable bundle/request/input files + all16 completed row000 files byte-preserved;
new16 completed row001 files recorded. Original bundle remains the historical preparation snapshot.
Only loopback, owned exclusive port, same-origin/capability/boundedJSON mutation, registeredrowkeys,
allowlisted terminal artifacts and download hashes; no retry/resume/overwrite/arbitrary directories.
Source/artifact failures clear stale curves/downloads and disable execution. Not public/multiuser auth.

29 scoped Python tests (15 new +14 related) and6 frontend fixtures passed; strict types/Ruff/format/help
pass. Actual NPZ/CSV HTTP bytes verified and3 unsafe/nonterminal routes rejected.
Actual Chinese/English page and two saved-native-pixel charts inspected, screenshots saved.
Owned review service stopped; no full-suite or three-job completion claim. Native lines are display
connections, not new high-resolution profiles. Count targets/headroom do not validate inverse precision.

总体：保存CPU正演 → 曝光规划 → 冻结任务 → 显式模拟 → 观测/光谱 → 浏览器展示下载已贯通。
说明与简明日志双语同步；没有新增物理过程或外部物理数据。激发温度不等于电子温度。
[中文页面说明](m1/m1_exposure_browser.zh.md) / [English exposure browser](m1/m1_exposure_browser.en.md)。
Evidence/screenshots: `reports/m1_exposure_browser_evidence_20261007_v0.1.0`;
session: `reports/m1_exposure_browser_session_20261007_v0.1.0`.
Next: connect planned-exposure observations to same-observation paired width-law recovery with
explicit weights/masks/budgets, persisted statuses/residuals, then read-only result viewing.
下一步推进同一观测的双展宽模型恢复，形成新的模拟对照结果，不再重复纯显示验收。

## M1 plan-bound exposure tasks / M1 规划绑定的曝光模拟任务

第123步完成曝光规划转任务的包API与CLI适配层。目的：让曝光选择驱动可执行模拟，
而不只停留在一张候选表。手段：核对规划哈希及源身份，重算约束后冻结参考均值、
仪器、目标掩码、所选曝光和固定随机队列；复用既有原子状态写入、独占执行、均值缩放、
探测器抽样与六字段观测包。旧工况任务使用恒定波长宽度，不能伪装成本次恒定速度源，
故新增saved_linear_cpu_mean_detector适配后端，继承保存谱物理，不重建或改写展宽规律。

Actual one-time preparation: 6 planning rows retained, 3 queued tasks at 0.4 s created,
3 infeasible_interval rows retained as plan_blocked with no request/job directory.
Preparation guarded execution/sampling and made zero scientific calls, taking 19.449 s.
Explicit row-000 run: completed; row-001 / row-002 remain queued. One ideal off row and two
fresh shot_read observations, 3 × 4096 native pixels, all ready with 1365 usable pixels each.
Expected strongest native pixel: index 2783, air 811.608887 nm, 44779.484 counts;
noisy counts at that pixel: 44687 / 44606, no saturation. Full detector protection retained.
Actual one mean scaling / two draws; zero new full CPU transports / fits / training.
External run 6.796 s, task duration 6.739 s include source checks/persistence/plots, not a benchmark.

Parent 770 source bindings and four planning outputs unchanged; 777 task bindings.
Completed task has 16 files (9 output files); 19 immutable bundle/request/input files recorded.
Pending child state files deliberately not frozen as science inputs; bundle manifest is a
preparation snapshot, live status comes from individual child states. Failed/saturated sample
slots and catchable interruptions retained. No terminal rerun, overwrite, source rebinding or resume.

64 scoped tests = 14 new + 50 related passed in 8.69 s. Strict Mypy on three new sources,
Ruff, format and CLI help pass. Incomplete preparation checkpoint labeling changed to preparing,
then static-only checks; no numerical or production rerun. Original task plot title overlapped
legend; one independent saved-only readable PNG/SVG generated and manually inspected without
changing task artifacts. Execution/render pending-review receipts remain immutable.
No GUI wiring, full-suite, three-task execution, 0.4 s recovery precision or exact saturation
probability claim. Off/shot_only saved sigma is fixed development weight, not those modes' true
sampling SD; actually executed shot_read matches the existing variance approximation.

总体：正演均值 → 曝光规划 → 任务准备 → 显式执行 → 原生观测与光谱结果已实际贯通。
平台HTTP服务、冻结源码与历史输出未修改；原子来源、待人工复核与许可边界不变。
Output: `reports/m1_exposure_jobs_20261007_v0.1.0`;
readable figure: `reports/m1_exposure_job_figures_20261007_v0.1.1`;
evidence: `reports/m1_exposure_jobs_evidence_20261007_v0.1.0`.
[中文规划曝光任务](m1/m1_exposure_jobs.zh.md) / [English planned exposure tasks](m1/m1_exposure_jobs.en.md)。
Next: add an independent exposure-task page for planning reasons, live child status and spectrum
previews using these APIs; opening/browsing must not execute tasks or mutate frozen workbenches.
下一步增加独立曝光任务页面，展示规划原因、实时任务状态和光谱预览，打开页面不自动计算。

## M1 modular exposure planning / M1 模块化曝光规划接口

第122步完成曝光规划包API与保存模拟均值的文件适配器。目的：把手动曝光值转成有约束、
可解释的候选配置；手段：由线性ADC前均值得总计数率，扣暗得到目标信号率，解析求解
净峰值计数下限和满阱比例＋固定read/ADC噪声余量上限，选择最长合格的已声明候选。
目标掩码只控制信号下限；所有原生像素（包括波段外及坏像素）参与上限保护。
无解、无候选和失败均有独立状态；不删除强峰、不自动放宽策略、不改冻结源码或旧产物。

Actual saved-mean planning: 6 rows (2 software policies × 3 source points), 42 candidate records.
The 40000 net-peak-count policy with 80% well fraction and 3-SD engineering margin returns
intervals [0.357307, 0.462225], [0.361444, 0.467577], [0.365910, 0.473354] s; all select 0.4 s.
Only these 3 candidates qualify. All 60000-count controls are infeasible_interval and retained.
The 0.5 s candidate is unsaturated in stage 121 but violates this stricter headroom policy;
no contradiction, and no 0.4 s recovery statistics are inferred from 0.5 s.

Planning execution: 7.720 s including hashes/persistence, not a performance benchmark.
One NPZ item (scaled_expected_counts) parsed; six science entry points guarded; actual new
production CPU transport / noise draws / fits / training = 0. Parent 743 source bindings and
23 scientific outputs unchanged; 770 input bindings for this delivery.
54 scoped tests passed (37 new + 17 related) in 12.58 s. Initial NumPy bool return typing error
repaired by explicit bool conversion, then static-only recheck; original check receipt retained.
Strict Mypy on 3 new sources, Ruff, format and CLI help pass. No full-suite, GUI, weak-line SNR,
inference-precision, exact saturation-probability or universal exposure recommendation claim.

总体：模拟正演、原生像素探测器、含噪恢复和曝光对照已经连通；本步新增可独立调用的
曝光约束规划能力。纯API不依赖本次三个源状态，文件适配器接冻结的阶段121均值。
平台配置和任务未自动修改；原子来源与许可/人工复核边界不变。
Output: `reports/m1_exposure_plan_20261007_v0.1.0`;
evidence: `reports/m1_exposure_plan_evidence_20261007_v0.1.0`.
[中文曝光规划接口](m1/m1_exposure_plan.zh.md) / [English exposure planner](m1/m1_exposure_plan.en.md)。
Next: convert eligible plans into source-bound pending simulation configurations and connect
the existing simulation task entry; infeasible policies must not create executable tasks.
下一步将合格规划转成带输入绑定的待执行模拟配置，先供查看，再显式运行；无解策略不得建任务。

## M1 exposure design and saturation boundary / M1 曝光量设计与饱和边界

第121步完成曝光量对照。目的：检验增加信号量是否缓解速度/激发温度波动、干扰参数触边
及展宽模型排序不稳，同时显式保留过曝代价。手段：保存CPU均值按0.2/0.5/1.0s线性缩放，
暗计数随均值一次缩放，read/ADC方差不缩放而重新计算权重；新曝光独立随机流，双模型共享
各观测。0.1s统计只读引用，未重新抽样/拟合；冻结源码与科学输出保持原样。

Actual9scaledmeans/54newdraws:36readyat0.2/0.5s,18saturation_blockedat1s.
108branches/324startslots:72interiorconvergedfits/216optimizer-convergedstarts;36sourceblocked
branches/108blockedstartsretained. No finitefitdiscard, width/nuisanceboundaryor numericalfailure.
Sixpreselected0.5sendpointfullCPUchecks passtheunchanged1e-3L2/7e-3activeMax;
maxrelativeL2=7.55053e-5,activeMax=7.75578e-4. Other66finiteendpointsunchecked,not allCPUvalidated.

VelocitysampleSD(m/s), source8000/9500/11000:baseline0.1s297.795/284.449/228.480(reused);
0.2s269.299/278.517/287.337;0.5s132.688/130.979/181.175. All0.5sgroupsbelowbaseline,but
smalln6/point/independentexposurestreamsdo notestablishpopulationprecision/CIor monotonicimprovement.
MatchedexcitationTSD(K):0.2s911.247/782.468/766.319;0.5s449.152/293.685/993.721;
lastgroupincreasesratherthandecreases. Velocitylowercostpairs0.2s4/6,6/6,5/6;
0.5s5/6,6/6,6/6. No universalmodel-discriminationclaim,Teor thermalvelocityclaim.
1sstrongestexpectednativecounts109317–111949>65535fullwell;all18drawsretainedwithclipping,
zeroeligiblefit/finitecostpairs,statisticsnullnotzero;no strongestpeakremoval.

Actual12242optimizationpredictionsbelow129600cap,54noise_draws/9scaledmeanrows/6CPUendpoints/
72postfitscores/1savedbaselinestatisticsread/1cornerbuilder/22NPZitemreads. Preparationallzero;
32restricted/21CPUaliasesguarded;no oldnoisyarrays/oldpredictions/training/newCPUmeans/truthinfitter.
743sourcepins/23scientificoutputs,648SIparameterrows/324attemptrows/54drawrows/12summaryrows.
Once-onlyscience320.545s,harness324.183s includesCPU,persistence,plots,not aperformancebenchmark.
Saved-array/sourceauditpassed withoutnoise/fitting/CPUreplay;parent718sources/21outputsunchanged.

67scopedtests=17new+50related passed13.39s;strictMypy3sources/CLIhelppassed.
InitialtwoRufflongstrings correctedwithformat-onlystaticrecheck,not tests/sciencererun;
initialprobe/test-firsterrorretained. Threefigurefamiliesinspected;originalsaturationlegend
obscuredpre-ADCpeak,sooneindependentsaved-onlyreadablerenditiongeneratedwithoutmodifying
scientificinventory: `reports/m1_velocity_exposure_figures_20261005_v0.1.1`,newsciencezero.
No fullsuite/GUItest/experimentalaccuracy/domainwidebackendadmission/CIclaim.

总体：模拟端已能比较曝光收益、随机波动与探测器饱和成本，保留完整失败链，平台主入口
不变。原子来源、待人工复核和许可边界不变。
Output `reports/m1_velocity_exposure_20261005_v0.1.0`;
evidence `reports/m1_velocity_exposure_evidence_20261005_v0.1.0`.
[中文曝光量对照](m1/m1_velocity_exposure.zh.md) / [English exposure design](m1/m1_velocity_exposure.en.md)。
Next: implement a modular exposure-planning interface that uses expectedcountlevels and fullwell
headroom to return candidateexposure intervals/reasoncodesfor simulationconfiguration; do not
reuseonearbitrary0.5svalueas auniversalinstrumentrecommendation. 下一步将本步结论转成曝光
规划接口，按期望计数和满阱余量生成候选曝光区间及原因码，供模拟配置调用。

## M1 paired noisy velocity closure / M1 固定种子含噪声配对速度闭环

第120步完成保存CPU期望谱的含噪声配对恢复。目的：从确定性优化闭合推进到速度恢复
波动、展宽失配可见性与干扰参数触边。手段：原CPU观测0/2/4行、两个固定种子×三次重复、
既有shot/read/ADC抽样、双模型共用观测与oracle开发权重、无目标恢复包、拟合后真值评分。
本次不改旧源码／结果、不新增无噪声传播／原子过程／训练，也不根据结果换种子。

Actual18readydraws/36finiterecoveries/108optimizer-convergedstarts;28interiorconverged/8boundary
slots retained, no saturation/numericalfailed/missingpairs. SixpreselectedfullCPUendpointchecks
passtheunchanged1e-3L2/7e-3activeMax limits;other30explicitlynot_independently_checked.
Native4096pixels/1365fitpixels/air650–950nm, fixed100pmILSF/0.1s; allthreewidthsupportsunchanged.

Matchedvelocity bias/SD/RMSE (m/s):8000→+47.473/297.795/275.962;
9500→-9.212/284.449/259.829;11000→-110.177/228.480/235.885.
Allfiniteestimatesincludingboundarysolutionsareincluded,6perpoint;not confidenceintervals.
Velocitylowercostpairedcounts6/6,6/6,3/6;lastpointdeltaChi²ranges-2.128to11.673.
Eightlimitedslots correspondtofourshareddraws:twodrawsresponse-tiltboundary,onebackground-slope
boundary,oneexcitation-temperatureboundary;nointrinsic-widthboundary. MatchedexcitationTsample
SD1176/1889/492K showssubstantialnuisancenoisescatter;not electron-temperature uncertainty.

Actual6856optimizationpredictionsbelow43200cap;18noise_draws/6CPUendpoints/36postfitscores/
1savedcornerbuilder/24NPZitemreads. Preparationallzero;32restrictedaliases/21CPUaliasesguarded;
no newexpectationgeneration/oldpredictionarrays/ML/training/truthparsinginfitter.718sourcepins,
21outputs,216SIparameterrows/108attemptrows/18drawrows/18pairrows;threePNG/SVGfamiliesvisually
inspected. Saved-array/hash/arithmetic auditpassed withoutsampling/fitting/CPUreplay;
parent695pins/19scientificoutputsunchanged.

79scopedtests=17new+62related passed75.90s;Ruff4files/strictMypy3sources/CLIhelppassed.
ThenCPUterminalerrorstatusrepairpassed17newtests9.66s+Ruff/Mypy;slowrelatedstudiesnotrepeated.
Initialfixturefieldfailuresandexpectedtest-firstcollectionerrorretained. Once-onlyscience226.470s,
harness230.039s includespersistence/figures/CPUwork,notperformancebenchmark/fullsuite/GUItest.
OracleCPU-definedweightsandonlysixdraws/pointlimittheclaims;no modelprobability,experimental
accuracy,globalminimum,thermalvelocityinterpretation or universalbackendCPUadmission.

总体：模拟主链已从无噪声闭合推进到含噪声恢复及失败／触边可见化，源—仪器—观测—
双模型反演—事后评分的模块链连通，平台主入口保持原样。Atomicprovenance/licenseboundaryunchanged.
Output `reports/m1_velocity_noise_20261005_v0.1.0`;
evidence `reports/m1_velocity_noise_evidence_20261005_v0.1.0`.
[中文含噪声配对恢复](m1/m1_velocity_noise.zh.md) / [English paired noisy closure](m1/m1_velocity_noise.en.md)。
Next: predeclare a small exposure comparison using the same savedCPUmeans and linear instrument,
evaluatewhetherincreasedcountsreducevelocity/temperature scatter,nuisanceboundaryhitsandunstable
lawcostranking;no further repetitionsofthesame0.1sseedmatrix. 下一步做小规模曝光量对照，复用
期望谱并按已声明线性仪器缩放计数，比较更高信号量是否缓解波动、触边和模型排序不稳。

## M1 known-velocity deterministic closure / M1 已知速度源的确定性模拟—恢复闭环

第119步新增已知速度源的受控生成与恢复评分。目的：区分优化闭合、CPU／快速传播
差异和展宽规律失配。手段：三声明速度点、CPU线谱＋源背景整谱传播、快速自洽控制、
共享CPU定义权重／掩码、六字段无目标观测包、独立恢复请求、拟合全部结束后真值评分。
不重跑旧观测，不修改冻结源码／结果；新增数字全部标记为合成开发场景。

Means: T_exc16500K/N_upper1.1e10m^-2/B30000Wm^-2sr^-1m^-1/r0.04/b0.10; sigma_v8000/9500/
11000m/s,0.1s; old12ArIairlines/4096nativepixels/fixed100pmILSF/1365fitpixels. CPU360001grid
2.5pm, source continuum before response/convolution, darkonce. No randomdraw/ADCquantization;
CPU-defined shot/read/ADC developmentweights shared by inputs, not a randomChi² significance test.

Actual3generatedpoints/6readyinputs/12interiorconvergedfits/36convergedstarts.1926optimization
predictions below14400cap,3generationfastpredictions,3generationCPU+12endpointCPUtotalpropagations,
12postfitscores,1savedcornerbuilder,24NPZitemreads. Preparation allzero;29restricted/21CPUaliases
guarded;generationparametersnotparsedinfitter;no oldobservation/predictionarrays/noise/learning.

CPU-input matchedvelocity8009.1413/9507.7430/11006.7257m/s: errors+0.11427/+0.08150/+0.06114%;
cost1.31905e-5/1.10394e-5/9.10899e-6. Fastselfcontrolmatchedcost1.61e-26–5.07e-26, not physical
measurementprecision. CPU-inputmismatchcost2.52418/4.18616/6.18852, T_excerror-3.603/-3.404/
-2.062K,column+0.16193/+0.21117/+0.26273%;background/response compensation retained. Mismatch
residualL2 is57–104timespre-fitCPU-fastdiscrepancy atthese3points,not noise-model discrimination.

All3generation/12endpointfullCPUchecks passunchanged1e-3L2/7e-3activeMax;max7.519e-5/7.721e-4.
Small CPUmatchedvelocitybias remains;no domainwideprecision/gridconvergence/experimentalaccuracy/
electron-temperature/CI/globalminimum claim.695inputbindings,72SIparameterrows/36attemptrows,
3PNG/SVGfamiliesvisuallyinspected.90scopedtests=24new+66related passed17.63s;Ruff6files,strictMypy
4sources,CLIhelp passed. Initial3softwarefixturefailures retained/corrected;no scientificrerun or
tolerancechange. Scientific296.737s includesfullCPU/persistence/figures,notbenchmark/fullsuite/GUI.

总体：声明源、双后端生成、隔离恢复、终点整谱CPU检查与合成误差评分已连通；现有平台
主链不变。Atomic5.12/2026-09-11 provenance and pendinghumanreview/unknownlicense retained.
Output `reports/m1_velocity_closure_20261005_v0.1.0`;
evidence `reports/m1_velocity_closure_evidence_20261005_v0.1.0`.
[中文速度闭环](m1/m1_velocity_closure.zh.md) / [English velocity closure](m1/m1_velocity_closure.en.md)。
Next: smallfixed-seed pairednoise repeats using savedCPUexpectations; matched/mismatchedlaws share
draws;retainalloutcomes andreportbias/scatter/mismatchvisibility. 下一步加入固定种子的少量含噪
配对重复，评价速度恢复稳定性与失配可见性，复用保存CPU期望谱而非重复无噪声拟合。

## M1 independent width-law recovery / M1 两种本征展宽规律的独立恢复

第118步接通恒定波长／恒定速度展宽的独立六参数恢复。目的：将只改变正演规律的
同状态对照推进为可以重新调整线强／背景／响应的假设敏感性研究。手段：第三参数
明确SI单位、速度独立6000–12000m/s支持域、三预声明内点、多起点有界WLS、实际预测
硬预算和选中终点CPU线谱核对。不修改冻结旧源码／任务，也不把旧米边界改名。

Means: original native counts/weights/masks/exposures; fixed100pm nominalGaussianILSF;
six parameters, log support for first4/linear for shapes; starts0.25/0.5/0.75, TRF2pointJacobian,
max_nfev120 and400 actual predictions/start including Jacobian/endpoints. Separate prepare/run/
status and exclusiveclaim; retain every attempt and source-blocked/null slot. No truth/ML/saved
fit initialization, no CI/global-minimum guarantee/thermal-temperature inference/new process.

Actual8branches/24attemptslots:4eligiblefits/12optimizerconvergences,3interior/1boundarylimited,
4sourceblockedbranches/12blockedattempts.859fullfastpredictions,4additionalendpointlinecalls,
4fineCPUlinepropagations,1savedcornerbuilder,24NPZreads. Preparation allzero. Guard29restricted
aliases+20CPUaliases;no newnoise/training/learnedprediction/truthreads. Boundaries unchanged.

Observation1 wavelength21.756604pm/chi²1333.396968; velocity8182.789900m/s/chi²1333.106451.
Observation3 wavelength20pm lowerbound/chi²1315.623053; velocity7524.593008m/s/chi²1311.409836.
Velocity deltaChi²=-0.290517/-4.213216;T_exc shifts+11.84/+11.88K,uppercolumn-0.06152%/-0.18113%.
Constantmode independently recovers old costs/boundary;no guarantee of physicalmodel preference:
different declaredwidthsupports, old simulatedobservations, fixedILSF, no independenttruthscore.

Four selected endpointCPUlinechecks360001grid/2.5pm passunchanged1e-3L2/7e-3activeMax tolerances;
maximum8.0405e-5/2.1242e-3. No new fullCPUcontinuum/domainwideadmission/gridconvergencesweep.
675sourcebindings,48SIparameterrows/24attemptrows,3PNG/SVGfamilies visually inspected.
90scopedtests=25new+65related passed15.00s;Ruff6files,strictMypy4sources,CLIhelp passed.
Scientific23.027s including persistence/figures,notbenchmark;no fullrepositorysuite/GUIintegration.
Atomic5.12/2026-09-11provenance and pendinghumanreview/unknownlicense retained.

总体：展宽正演、独立恢复、拟合终点CPU核对与可视化比较已连通；现有平台主链不变。
Output `reports/m1_width_law_recovery_20261005_v0.1.0`;
evidence `reports/m1_width_law_recovery_evidence_20261005_v0.1.0`.
[中文宽度规律恢复](m1/m1_width_law_recovery.zh.md) / [English recovery study](m1/m1_width_law_recovery.en.md)。
Next: small controlled known-velocity CPU-generated synthetic loop with matched/mismatched laws,
truth only for post-fit scoring; deterministic matrix first, then noise/sampling. 下一步做已知速度
生成模型的受控恢复闭环，评价正确／失配假设下偏差，不继续重复旧观测拟合。

## M1 wavelength-dependent Gaussian width law / M1 波长依赖本征高斯展宽

第117步扩展正演本征谱形，新增恒定视线速度／恒定波长高斯展宽开关。目的：表达同一
速度分布下不同波长谱线的宽度关系，并保留旧模型消融。手段：具名SI速度参数、逐线
标准差、仿射响应卷积前一阶矩、原生像素解析积分；复用旧原子快照和保存背景角点。

Means: explicit constant_wavelength/constant_velocity switch; sigma_lambda=lambda*sigma_v/c;
named SI source state, medium consistency and opt-in air constant-index approximation. Constant
Gaussian ILSF/affine response/linear detector only; no bulk shift, thermal-temperature conversion
or new refit. Preserve old frozen sources/results; no reinterpretation of old width coordinate.

Actual8cases:4compared/4source_blocked. Same two saved noisy observations,12Ar I lines,4096pixels,
fixed100pm nominalILSF,original masks/sigma/exposures/source state;800nm matching pivot. Velocity
8153.082/7494.811m/s is a comparison convention, not measured/fitted. Line sigma ranges18.9430–
24.8106/17.4136–22.8074pm;weighted model-change L2=1.594655/1.498630. DeltaChi²=-0.2803/-4.1890
without refitting is not model preference, temperature diagnosis or identifiability evidence.

8explicit fullCPU line propagations on180001/360001 grids,4fast predictions,1saved-corner builder,
26boundedNPZreads;zero fit/noise/training/learning/truth reads. Guard28forbiddenaliases+19CPUaliases
allows only comparisonCPU entry. Maximum fast/fineCPUrelativeL2=8.0405e-5,activeMax=2.1297e-3;
gridL2=2.3942e-4,gridActiveMax=6.5747e-3;predeclared1e-3/7e-3 tolerances unchanged. Constant
mode replays saved reference at1e-12relative/1e-10counts absolute;no new fullCPU background claim.

657sourcebindings;48linewiseSIrows;3PNG/SVGfamilies visually inspected;execution10.289s not benchmark.
49new+34relatedtests=83passed16.58s;Ruff10files,strictMypy6sources,CLIhelp passed. Initial bad
test-file command receipt retained;no fullrepositorysuite/no scientificrerun/no tolerance change.
Atomic5.12/2026-09-11provenance and unknownlicense/humanreview status retained;internalprototype.

总体：平台主链保持不变，正演新增可切换物理宽度规律与本次CPU入场证据。下一步将速度
宽度接口接入独立参数恢复，声明m/s支持域与初值，在固定ILSF下比较两种宽度假设的
恢复／残差／参数偏移；不沿用单位不匹配的旧边界，不放开双宽度，不自动重拟合旧任务。
Chinese/English guides: [m1_velocity_width.zh.md](m1/m1_velocity_width.zh.md) /
[m1_velocity_width.en.md](m1/m1_velocity_width.en.md).

## M1 conditional intrinsic-width profiles / M1 本征宽度剖面与同参考形状补偿

第116步回到模拟研究主线，新增固定宽度、重新优化干扰参数的离散条件剖面。目的：
解释保存4096像素任务中的宽度触边，区分宽度谱形信息与响应／背景补偿。手段：同一
保存joint解参考、saved_shapes／free_shapes消融、原观测／权重／掩码／曝光／边界、
两起点有界优化、实际预测硬预算及三类原生图。旧局部导数／弱方向分析和平台不修改。

Means: fixed SI width grid20–35pm at7points; optimize3or5nuisance coordinates while sharing one
saved joint baseline. saved_shapes holds saved r/b, not legacyfixed_shapes[0,.05]. Explicit
prepare/run/status, exclusiveclaim, source/CPU-admission bindings, per-slot durable output, no
continuation/truth/ML initialization. Numerical profile upper bounds, no global optimum or CI.

Actual56retained slots:28valid points and28source_blocked points;4profiled/4blocked mode slots.
Two noisy observations,56optimizer attempts all converged;1633fast predictions below14368cap.
One saved-corner backend;zero new fullCPU/noise/training/learning/legacy-task fitting. Guard37
forbiddenaliases+3legacyoptimizeraliases+5builderaliases includes cached task alias. Preparation
zero arrays/forward/optimizer;run41NPZitem reads observable-only/saved basis/results/new figures.
653sourcebindings;baseline agrees with saved endpoints at1e-12relative/1e-10counts absolute.

Observation1saved21.7566pm:22.5pm grid deltaChi²0.690675;35pm free_shapes delta308.967347.
Observation3saved20pm boundary:22.5pm delta10.064382;35pm delta479.432917. Full nuisance
compensation at35pm improves frozen slice by only0.685697/1.702021. Width penalties remain;
shape coupling is not dominant here under fixed instrument/bounds/weights. Coarse219.727pm
pixels do not imply zero width information. Gaussian combinedFWHM110.535–129.587pm excludes
pixel integration. FixedILSF100pm condition remains; no independent intrinsic/ILSF estimates.

88scopedPython tests passed in8.70s (24new/64related), Ruff6files,strictMypy4sources,CLIhelp
passed. Execution30.857s includes plotting,notbenchmark. Three PNG/SVG families visually
inspected;no new per-gridCPUvalidation/fullsuite/UIintegration claimed. No repeat fitting of old
tasks, widened bounds or source accuracy scoring. Near-zero signed baseline differences retained.

总体进度：主平台链路已接通，本步新增研究解释能力；有效剖面和阻断槽均可追溯。
Output `reports/m1_width_profile_20261005_v0.1.0`;
evidence `reports/m1_width_profile_evidence_20261005_v0.1.0`.
[中文宽度剖面与三类图](m1/m1_width_profile.zh.md) / [English width-profile study](m1/m1_width_profile.en.md)。

Next: inspect existing broadening and implement a switchable wavelength-dependent intrinsic
Gaussian/velocity-domain interface, with physical tests and constant-width ablation; no invented
calibration and no edits to frozen studies. 下一步推进波长依赖展宽接口，提升正演物理适用性。

## M1 saved-session reference archive / M1 保存会话归档与只读结果找回

第115步新增统一平台第六入口：保存会话与结果。目的：关闭平台后仍可按原任务／观测
找回模拟、学习、物理恢复与关联结果，无需重算。手段：限定目录登记、来源绑定引用清单、
保存JSON快照、选择时全来源核对、白名单下载与独立新会话。只读GET，无轮询、不续算；
原文件不复制／移动／覆盖，固定／触边／失败／空值保留。旧五入口及其冻结源码保持原样。

Means: bounded allowed roots/prefixes, canonical lexical path identity, config-bound reopening,
manifest/snapshot/source hashes, saved-only JSON readers, type/observation filtering and SI state
display. Catalog explicitly uses registration-time status and validates selected entries on demand.
Reference index is not a portable backup or a new accuracy claim; current and historical tasks stay
separate. No new process, bounds, models, physical data or numerical replay.

Actual14 entries:7simulation,2learning,3recovery,2stopped sessions; includes1failed_preparation.
Two independently started/owned sessions reopen exactly the same catalog; second calls no adapters.
ActualGUI selects recovery row3, failed preparation/raw error, learning run and simulation preview,
filters types, switches English, reloads after restart. Same4observations/192pairedSI rows retained,
48rows per selected recovery observation; saved native counts/masked residuals remain available.

Live42alias guard includes cached backend. All phases zero scientific/forbidden-array calls.
Archive build/reopen/browse zero NPZ decoding; each inherited startup399observable-inventory reads,
not a zero-array startup claim. New native prediction/recovery runs remain empty. Each session1035
bindings; all3owned threads closed normally twice.448.693s includes UI/hash checks/wait, not benchmark.

54 scoped Python tests passed in29.17s (13new/41existing),16Node frontend tests; Ruff6files,
strictMypy5sources, CLIhelp/PowerShell syntax passed. ActualHTTP13successful reads (catalog4details,
3curves5downloads) and4denied requests matched saved JSON/files; archive unchanged. No fullsuite,
actualGUI download click or separate officiallauncher execution claimed. Initialv0.1.0 archive failed
open due Windows relative paths; failed receipts and byte-identical producer snapshot retained,
regression-first fix delivered to newv0.1.1 output. Old failure is not reclassified as success.

总体进度：模拟→保存任务→学习预测／物理恢复→同观测关联→重启后只读找回已接通。
本步补齐操作连续性，不增加科学样本或证明六参数可靠；激发温度仍不是电子温度。
Output `reports/m1_session_archive_20261005_v0.1.1` and
`reports/m1_archive_platform_20261005_v0.1.1`;
evidence `reports/m1_session_archive_evidence_20261005_v0.1.1`.
[中文归档与找回说明](m1/m1_session_archive.zh.md) / [English session archive guide](m1/m1_session_archive.en.md)。

Next: return to physics/identifiability work, focusing on the saved intrinsic-width boundary result,
resolution limits and response/background coupling; separate budgeted diagnostic and comparison
spectra, without widening frozen bounds or repeating platform administration.
下一步回到模拟研究主线，建设有预算的宽度可辨识性诊断与物理解释图，不继续堆同类页面。

## M1 same-native-job recovery platform / M1 同一保存任务恢复平台与原生残差页

第114步把第113步恢复与关联接入统一平台，新增第五入口。目的：用户可从页面明确准备、
确认预算、执行一次恢复，按同一原生观测查看双分支参数／计数／残差并关联保存学习结果。
手段：新增独立启动器／hub扩展、单后台任务与共享忙锁、内联预算确认、终态来源／输出
核对、canvas原生阶梯曲线和白名单导出。旧冻结模块、模型、边界与结果不修改。

Means: separate prepare/run/pair actions, strict bounded capability requests, durable idempotent
receipts, no automatic retries/resume, per-observation SI/fixed/boundary/null states, saved-only
curve decoding. No new physical process, training, sample expansion or truth/ML initialization.
Current history is explicitly registered; a fresh session does not automatically rediscover runs.

Actual in-app GUI completed one sampling-4096 job: prepare, cancel inline confirmation, then
confirm one physical run, pair saved six-model results, select noisy row1/row3 and fixed_shapes,
switch English. Four observations/eight physical slots retained:2converged,2boundary_limited,
4source_blocked;1365 fit pixels per noisy row. Native4096 pixel arrays and masked null residuals
preserved;192 paired SI rows/48 per observation. Not an equal-prior accuracy ranking.

16 full CPU calls/12 optimizer attempts/4fit slots/1backend build. Guard36aliases includes cached
backend; startup/browse/prepare/after-run zero CPU/optimizer, forbidden prediction/training/new
noise/source-job/target-array counters zero.630recovery bindings,700pairing,1026platform.
Eight old/new saved slot states and24SI estimates agree exactly via JSON-only comparison;
no extra numerical replay/truth scoring. Physical task460.548s; full session1632.221s includes UI
actions/hash checks/waiting, not a speed benchmark. All3owned threads closed normally.

41 scoped Python tests passed in27.91s (13new/28existing),13Node tests; Ruff7files, strictMypy5
sources, CLIhelp/PowerShell syntax passed. ActualHTTP11export hashes/two noisy native curves/
3denied routes passed without state mutation. ActualGUI download click/fullsuite/separate official
launcher run not claimed; other profile GUI flows not exercised. Browser navigation aborted one
pending read with WinError10053; retained as session warning, not a failed physical task.
Earlier GUI confirmation limitations remain historically unchanged; this new inline route was used.

总体进度：保存模拟任务→最新学习预测／物理恢复→同观测SI关联的CLI与平台链路均接通；
模拟开发版可运行，仍不宣称六参数可靠或电子温度恢复。此步完成操作能力，不增加反复拟合。
Output `reports/m1_recovery_platform_20261005_v0.1.0`;
evidence `reports/m1_recovery_platform_evidence_20261005_v0.1.0`.
[中文恢复平台说明](m1/m1_recovery_platform.zh.md) / [English recovery platform guide](m1/m1_recovery_platform.en.md)。

Next: traceable session archive/registration so a fresh session can recover saved simulation,
learning and physical result lists without recomputation; reduce avoidable polling/hash-read cost.
下一步推进会话归档／重新登记和保存结果找回，不自动续算或扩大参数边界。

## M1 same-native-job physical recovery bridge / M1 同一保存任务的物理恢复与结果关联

第113步接通同一个原生保存任务的无真值物理恢复与已保存学习结果关联。目的：让两种
方法处理同一条计数光谱，保留独立先验与状态。手段：严格来源／仪器入场、原生数组
逐值复制、编号映射与字节指纹、既有双分支一次恢复、只读SI关联导出。新增版本修正
预测页的完成提示，不修改阶段112或其他冻结模块；中英文说明与简明日志同步。

Means: observable-only packet with source NPZ hash/row/case/exposure identity; unchanged preset
bounds/fractional starts; separate explicit prepare/run/status/compare APIs; exclusive outer/inner
claims. No truth or ML estimate initialization, interpolation, imputation or clipping. The physical
CLI/API is implemented, but not yet a platform recovery button.

Actual saved4096-pixel job:4 retained observations,2 noisy ready/2 noise-off blocked;8 arm slots,
4 fitted with1365 pixels each,12 optimizer attempts. Two converged/two boundary_limited/four
source_blocked. Both width boundary solutions at20 pm; no widening/refit. No start disagreement
reported, not an identifiability claim. Overall completed_with_failures explicitly includes controls.
Saved learning pairing:24 model slots +8 physical slots =192 SI rows, no learning reevaluation.

16 full CPU calls (4 continuum corners +2 exposures ×6 prior probes), agreeing with complete
state and predeclared budget. Twelve probes admitted at inherited1e-3/7e-3 tolerances; maximum
relative L2 7.434e-5, active max relative difference7.227e-4.626 frozen recovery bindings,696 pairing,
1012 platform. No new noise/training/prediction/source job. Preparation/status/pairing/platform
startup-browse zero CPU/optimizer. Live guard36 aliases includes cached backend; forbidden counters
zero.323.908s total is not a performance benchmark.

48 scoped Python tests passed in32.01s (18 new tests +30 existing contracts),9 Node DOM tests;
Ruff9files, strict Mypy6sources, CLIhelp and PowerShell syntax passed. No full-repository suite or
independent official launcher execution claimed. HTTP checked overlaid JS and7read routes; all
3owned threads closed normally. Status/language race tested in DOM; actual GUI dialogs not retested,
old limitations remain. Hash-only final audit, no extra numerical recovery replay. The inherited
PNG shows first eligible row only, not all4.

First real preparation failed due to extra provenance label fields, before CPU/optimizer. Added
strict packet-field projection and fixture coverage, preserved full provenance and failed directory/
receipt. Successful run uses separate v0.1.1 output, no overwriting or sample deletion.

总体形成“同一保存模拟任务—最新学习预测／双分支物理恢复—身份核对—SI结果关联”的
实际链路，CLI／包层完成。继续聚焦平台接线，不宣称六参数准确或电子温度恢复。

Output `reports/m1_native_recovery_bridge_20261005_v0.1.1`;
evidence `reports/m1_native_recovery_bridge_evidence_20261005_v0.1.0`.
[中文同任务恢复与结果](m1/m1_native_recovery_bridge.zh.md) /
[English same-native-job recovery](m1/m1_native_recovery_bridge.en.md)。

Next: integrate explicit physical prepare/run, same-observation SI/status selection and native
residual views into the platform, reusing saved learning results; no new training/sample expansion.
下一步把显式物理任务、逐观测／分支结果和残差视图接入平台。

## M1 native-job platform prediction UI / M1 保存任务最新模型预测与平台结果页

第112步完成第111步原生任务桥接的平台操作通道。目的：让新保存任务可以选择、显式
预测和查看最新模型结果，不再局限于固定192条库存。手段：独立版本启动器、四入口
导航、三个服务共享hub、候选任务目录、后台桥接、幂等提交、逐观测／模型SI表与下载。
不修改阶段110／111冻结代码、模型或特征。中英文说明与简明日志同步。

Means: catalog-only GET, strict bounded capability POST, one active native batch, durable atomic
state/request receipts, shared busy-stop gate and artifact whitelist/hash checks. Matching nominal
profiles only; metadata requests/ folders excluded without hiding genuinely damaged jobs.
Refresh, selection and exports do not evaluate models. Failed/partial slots and warnings retained.

42 scoped Python tests passed in10.57s:11 new browser/runtime,20 bridge and11 existing platform
contracts. Seven Node tests passed:four new frontend,three existing hub. Ruff six files and strict
Mypy four sources passed. CLI help/PowerShell syntax checked; official launcher not separately
executed and full repository suite not run.

Actual one existing4096-pixel job:4 retained observations,2 noisy eligible/2 noise-off;4 projections,
12 evaluations,24 model records,144 SI parameter rows. Two same-key HTTP submissions produced one
run. Parameters/status exactly match saved stage111 results, no reference replay or truth input.
All12 evaluated results have no range warnings in this batch; warning display covered by fixtures.
Seven real candidate jobs. Actual Chinese/English result pages, exclusions, signed tilt, model and
observation selection inspected; bilingual screenshots saved. CSV verified through HTTP, not GUI.

Initial requests/ metadata catalog issue corrected with test; zero-prediction session preserved.
Second session's JS confirmation controls timed out; keyboard fallback rejected and not bypassed.
Confirmed zero accepted requests and retired that server before explicit HTTP test in a new session.
Both interrupted runs/failed guard receipts retained. Actual GUI confirmation and stop acceptance,
language-button click effect not claimed; bilingual direct URLs checked. Top polling notice can lag
after completed state until refresh/reload; durable batch state/counts authoritative, limit recorded.

Final live guard passed:1008 source bindings,20 aliases including cached backend. Startup/browse
zero model evaluations; interactive12 model evaluations/five observable NPZ reads; all forbidden
scientific/NPZ/legacy-load counters zero. No new CPU propagation/training/inverse fit. Owned three
threads closed, process exit0, no forced termination.377.422s includes GUI, not speed benchmark.

总体形成“模拟工作台保存任务—冻结特征—最新模型—可浏览结果”的实际平台链。当前仍为
模拟开发和名义仪器范围，不宣称六参数可靠恢复；激发温度不是电子温度。旧来源、许可
门槛和历史限制不追溯改变。

Session `reports/m1_native_platform_20261005_v0.1.0`;
evidence `reports/m1_native_platform_evidence_20261005_v0.1.0`.
[中文任务预测平台与截图](m1/m1_native_platform.zh.md) /
[English native-job prediction platform](m1/m1_native_platform.en.md)。

Next: adapt the same native job observations to existing no-truth physical recovery tasks, with
exact observation identity and separately explicit execution; first tidy the recorded status notice.
下一步衔接同一任务的物理恢复入口，先收敛已记录的状态提示，不重复训练或扩充库存。

## M1 native saved-job feature-model bridge / M1 原生保存任务到最新特征模型的桥接

第111步完成已保存模拟任务到阶段107六个冻结模型的独立命令行／包通道。
目的：接通工作台新任务与最新模型，避免只在固定192条库存内浏览。
手段：无真值数值边界、精确来源／仪器／网格绑定，复用冻结CPU共同30维、局部60维及
组合90维算子，保存完整交叉协方差、逐观测耐久回执、SI预测及双语报告。不改旧算法或权重。

Means: NPZ observable whitelist; edges from hash-bound instrument configuration, per-row exposure
from matched saved case records. W*c/t and A*c/t divide exposure once; negative counts remain.
Complete common AND local support and noisy eligibility are shared by six models. NaN/null,
upstream failures, exclusions and training-range warnings are retained, never zero-imputed.
Failed job admission reports unknown sample_count:null; prediction-boundary exceptions retain
the accepted prefix/current receipt and use an unknown evaluation count where necessary.

Actual three existing jobs:4/6/6 observations on sampling-4096/resolution-2048/narrow-8192.
All16 retained,8 eligible noisy and8 noise-off.16 projections,48 model evaluations,96 results:
38 predicted,10 predicted_with_warnings,48 excluded_source.8 feature-range and6 exposure-range
flags overlap.445 unique source bindings;16 receipts;576 SI parameter CSV rows;24 output hashes.
No new simulation data, CPU propagation, training or inverse fit; not a blind accuracy test.

45 scoped Python tests passed in7.12s:20 new adapter/job/failure contracts and25 existing prediction
contracts. Ruff four files and strict Mypy three source files passed. Initial test import-format
failure retained before correction. CLI help checked; actual run used the same package API, no
separate full CLI batch, frontend/UI test or full-suite replay performed.

Three profiles × six models:18 consistency evaluations against saved stage107 CPU features and
predictions, no reference replay. Maximum differences normalized by frozen training rate/target
scales:6.32815e-16 /3.04928e-15; tolerances1e-12 /1e-10.24 guarded scientific aliases including
cached backend; zero forbidden calls/NPZ reads/legacy loads.123.463s includes admission and
consistency checks, not a speed benchmark. Numerical agreement is not physical accuracy.

总体接通“保存模拟任务—原生特征—最新冻结预测”的实际代码链；统一平台、光谱模拟与
同观测物理诊断保持可用。当前桥接为CLI／API，阶段110页面仍使用历史任务预测器，尚未
增加按钮；原全波段8192参考配置不兼容此三仪器模型，明确拒绝。激发温度不是电子温度。
未新增外部物理数据，原子来源／许可及历史审计限制不追溯改变。

Run package `reports/m1_native_job_bridge_20261005_v0.1.0`;
evidence `reports/m1_native_job_bridge_evidence_20261005_v0.1.0`.
[中文原生任务—最新模型桥接](m1/m1_native_job_bridge.zh.md) /
[English native-job feature-model bridge](m1/m1_native_job_bridge.en.md)。

Next: versioned explicit platform action and read-only result browser for this bridge, displaying
SI parameters, training-range warnings, exclusions and downloads. 下一步新增平台按钮与结果页，
显式选择完成任务才预测；不改阶段110冻结实现，不自动训练或扩充库存。

## M1 unified local platform / M1 统一本地平台入口与启动管理

第110步完成一次启动的统一入口：四仪器模拟工作台、最新六模型／192条观测预测浏览页、
阶段108保存的同观测诊断页。目的：让已完成成果连续可用，同时区分历史任务预测器和
最新分组特征模型。手段：新增来源注册表、双语导航、保存指标／热图／CSV页面、独立
配置和任务目录、三个本机服务的拥有权与退出管理；不修改任何旧科学算法、α或特征。

Means: single launcher, explicit legacy-versus-stage107 model labels and manifest/weight hashes.
Loopback-only HTTP; diagnostic artifact whitelist; Host/Origin and per-session stop capability.
All requested ports bind before serving. Exclusive bindings include Windows SO_EXCLUSIVEADDRUSE;
occupied ports fail with preserved startup state and never stop or reuse the existing listener.
Owned stop refuses unfinished jobs, gates new POST admission and joins listener threads with bounds.
Existing unrelated8769 listener was untouched; current ports8770/8771/8772.

36 scoped Python tests passed:11 new inventory/lifecycle tests and25 existing prediction contracts;
six Node frontend tests passed. Ruff seven Python files and strict Mypy six source files passed;
launcher syntax parsed, not separately executed; full suite and old scientific replay not run.
Actual session:999 unique source bindings; navigation registry951. Four simulation profiles,
192 observations/six models, bilingual pages, saved heatmap and three CSV endpoints checked.
GUI inspected Chinese hub, English switch, bilingual diagnostics, simulation workbench and native
saved spectrum. No simulation/prediction/download button clicked.

Final live guard receipt passed:24 scientific aliases covered, including cached backend; zero
forbidden scientific calls, forbidden label/expected NPZ reads and legacy model loading.91 admitted
NPZ input/weight field accesses; zero new simulation jobs or prediction receipts.182.466s includes
GUI time, not a throughput benchmark. Owned stop closed all three threads, process exit0, no force kill.
Stage109 historical shutdown/guard limitations remain separately recorded, not retroactively fixed.

总体已形成“模拟谱图—冻结学习预测—同观测物理诊断—统一入口”的操作链条；本步提升
可用性与版本管理，不声称精度提高。模拟工作台仍用历史任务模型，尚未自动桥接最新
特征模型；现有200条保存库与192条学习库存不能简单相加作为独立工况数。

Actual session `reports/m1_platform_20261005_v0.1.0`;
evidence `reports/m1_platform_evidence_20261005_v0.1.0`.
[中文统一平台说明](m1/m1_platform.zh.md) / [English unified platform guide](m1/m1_platform.en.md)。

Next: label-free native saved-simulation observation adapter to the exact stage107 ordered feature
contract, followed by explicit frozen-model prediction. 不重训、不自动扩充库存；先接保存模拟
任务，后续输入复用接口。这是模拟工作台通向最新六模型的下一项独立能力。

## M1 latest frozen-model prediction browser / M1 最新冻结模型预测与光谱浏览入口

第109步完成最新六模型的独立本地预测／浏览入口。目的：让扩充模拟集的学习结果可以
直接操作，选择保存光谱与模型并查看六参数，而不是继续停留在离线误差报告。
192条观测、三仪器和六模型均可选；96条含噪资格、96条无噪参考及重复状态完整保留。
原生波长轴／计数／sigma／掩码联动，SI六参数与pm线宽辅助显示，中英文主界面。

Means: new source-bound loader, ordered FeatureObservation boundary, loopback-only HTTP browser,
durable per-request receipts and independent launcher. Reuses frozen CPU GroupedRidgeModel;
saved counts/s are not divided by exposure again. No labels, native truth or expectations are read
from NPZ. Historical manifest errors are not prediction inputs.400 unique source bindings checked
before/after use. Browsing reuses saved outputs; only an explicit action predicts a selected row.
Failed/excluded estimates stay visible; outputs are not clipped and no posterior interval is claimed.

40 Python tests passed in7.64s:25 new contracts and15 existing CPU numerical tests; three Node
frontend tests passed. Ruff six files and strict Mypy four source files passed; full suite not run.
Actual API check: three profiles × six models,18 evaluations; maximum difference normalized by
frozen train target scale1.82898e-15, tolerance1e-10. Reference predictions not recomputed.
Guard checkpoint completed in50.4073s with zero new simulation, training, inverse, feature projection
and forbidden NPZ labels/expectations. One excluded request evaluated no model.

页面实际点击一次预测并保存回执；中英文谱图／参数表已查看，无资格行显示六空值且
预测按钮禁用。最终20个接受请求：19次预测、1个排除；数值一致性不是物理精度声明。
浏览器实际JSON下载未点击。语言切换后“全部”选项沿用启动语言，?lang=en可初始化英文。
临时测试守卫服务Ctrl+C未退出，核对端口／进程身份后只终止该测试监听进程；退出码1。
最终实时UI守卫计数未写出，初始检查点与最终请求库存分开记录，不冒充完整终态计数。
所有科学输入及回执保留；正式CLI启动器没有另启服务重跑本批检查。

Session artifacts `reports/m1_prediction_browser_20261005_v0.1.0`;
evidence `reports/m1_prediction_browser_evidence_20261005_v0.1.0`.
[中文预测入口与使用说明](m1/m1_prediction_browser.zh.md) /
[English latest-model browser](m1/m1_prediction_browser.en.md)。

Next: unified navigation connecting the simulation workbench, latest prediction browser and
same-observation diagnostics, with model-version/provenance labels. 下一步统一平台导航与入口
衔接，不修改当前α、特征或模型；后续原生／实验观测适配器沿用明确的特征契约。

## M1 same-observation learning–physics diagnostics / M1 学习—物理同观测联合诊断

第 108 步已完成冻结学习预测与保存物理反演的精确同观测诊断。目的：把两条恢复链
落到同一条保存光谱及同一参数上，提供可检查、可调用的联合结果，不重新训练或拟合。
24 个物理拟合全部匹配到 12 条不同含噪观测，覆盖 4 个 validation 工况及三仪器；
两物理臂共享观测，不把 24 个拟合当作 24 次独立观测。生成 864 条 SI 参数对照，
其中 720 条自由参数对照、144 条固定假设诊断。保留 17 个普通收敛和 7 个触边拟合。

Means: hash-bound source admission and exact native observation fingerprints, including
wavelength axes/edges, pixel counts, sigma, usable mask, exposure, wavelength medium and
instrument configuration. Coarse group/split/profile metadata is only a candidate filter;
ambiguous, missing, ineligible and failed slots have explicit states, never arbitrary pairing.
935 source bindings preserved. Only frozen stage-107 simulation labels are read for retrospective
error diagnosis; no native truth/expected spectra are read and no labels enter a fit or predictor.
Stage-105 no-truth export remains unchanged. Fixed response tilt/background slope are retained
as assumption diagnostics, not scored as freely recovered parameters.

192 条学习记录完整保留：12 条已配对资格观测，84 条资格观测不在物理拟合库存，
96 条无噪参考不具学习资格。84 条未配对并非失败：66 条 train、15 条 test，以及
剩余一个 validation 工况的 3 条观测。本次同观测评分只使用两物理臂及六学习臂完整
的 12 条观测，先组内等权，再四工况等权；触边拟合仍纳入，状态可见。

Matched-validation first-four-target mean NRMSE: joint physics 0.346760, fixed physics
0.377521, common/no metadata 0.466084, common/instrument aware 0.465836, local/no metadata
0.603691, local/instrument aware 0.681149, combined/no metadata 0.479601, combined/instrument
aware 0.541341; train mean 0.979094. Joint-physics six-target mean is 0.368971; the fixed arm
has no six-target recovery score. Physics has a lower mean on this subset, not lower error on
every target. Combined/no-metadata background NRMSE 0.103805 versus joint physics 0.199061.
This is four validation groups, not stage-107's five test groups; the aggregate target sets also
differ. Validation previously selected alpha, so this is neither a new blind test nor an
equal-prior algorithm contest. Residual RMS near one does not establish parameter accuracy.

30 tests passed in 3.61 s: 15 new identity/unit/free-parameter/failure/source-freeze contracts
and 15 existing Ridge numerical tests. Tests first failed on the missing module; implementation
and strict typing corrections preceded the frozen actual run. Ruff four files and strict Mypy
three source files passed; full repository suite not run. One new nine-method/six-target heatmap
was visually inspected, with the fixed arm's last two cells masked as fixed assumptions.

实际导出与一次保存误差核查共 9.91634 s，其中写出／出图 1.92880 s，不含开发与文档。
守卫覆盖 27 个科学别名，含缓存 backend 别名；新正演、优化、模型训练、预测、噪声及
特征重提取全部为零，禁止原生真值／期望读取为零。导出读取 295 个 NPZ 字段，冻结
标签读取一次；保存核查读取 7 个字段，不读取标签、不回放模型或重建来源身份。
旧阶段审计覆盖限制不被本步追溯修复。

Run package `reports/m1_joint_diagnostics_20261005_v0.1.0`;
receipt `reports/m1_joint_diagnostics_evidence_20261005_v0.1.0/execution-and-verification-receipt.json`.
[中文同观测联合诊断](m1/m1_joint_diagnostics.zh.md) /
[English same-observation joint diagnostics](m1/m1_joint_diagnostics.en.md)。

Next: expose the latest frozen models and saved-result loading contracts through an independent
prediction/browser entry point: choose a model, inspect a saved spectrum's six parameter outputs
with original units and eligibility/applicability hints, then integrate with the existing workbench.
下一步接通最新模型预测／结果浏览入口；保留通用观测接口，不据当前 validation 诊断
重选 α、改边界或重做特征与拟合。模拟、学习、物理恢复与同观测诊断主线已贯通，
平台可用性与模型适用范围说明仍需继续完善。

## M1 expanded-cohort six-baseline training / M1 扩充模拟集六基线实际训练

第 107 步实际训练并冻结三种特征×两种名义仪器元数据模式的六个岭回归基线。
目的：把第 106 步新增模拟特征用于可观察的参数恢复对照，区分整体波段、局部谱线
与仪器交互的实际作用，而不继续停留在数据接口。原光谱、历史特征、旧模型不重算。

Actual 36 candidate fits succeeded; six models saved before test evaluation. Same cohort:
192 retained slots, 96 eligible noisy rows, 29 physical groups; train/validation/test groups
19/5/5, eligible observations 66/15/15. Original labels, partitions and duplicate references
preserved. All 1,152 per-arm slot statuses and 1,044 grouped SI target-error records saved;
576 eligible model-observation predictions and 576 excluded noise-off-reference slots.
No actual candidate failures or outputs failing existing physical range checks.

手段：新增只读接入包训练入口和动态组数绘图模块，复用 CPU 分组 Ridge、统计变换、
验证选择与指标。372 项来源在计算前冻结；六档 α 沿用历史协议。仅 train 拟合所有
统计，组内等权／组间等权；仅 validation 选择每支 α，先保存六模型与选择记录再预测
test，不回并训练，不裁剪输出。未使用期望／消融特征或物理反演估计作输入和标签。

Common/local/combined no-metadata validation scores 0.624154/0.735944/0.566751,
test scores 0.557022/0.632996/0.531012. Corresponding metadata-interaction validation scores
0.623369/0.810273/0.633811, test scores 0.554350/0.598043/0.675801.
Train-mean test score 0.819759. NRMSE means are not accuracy percentages. Combined/no metadata
has the lowest current validation and test mean, but temperature, sigma and response tilt
still lose to the mean baseline in that arm; all temperature arms lose. The 455-dimensional
combined interaction arm has train/validation/test scores 0.017763/0.633811/0.675801;
training-held-out gap is evidenced, high-dimensional fitting is a hypothesis, not proven cause.

23 tests passed in 30.00 s: eight new freeze/failure/identity/no-refit contracts plus fifteen
existing Ridge numerical tests. Ruff three files and strict Mypy two source files passed.
Three Matplotlib pending-deprecation warnings in fixture plots retained; full suite not run.
New tests first failed on missing entry point; raw fixture metadata assembly was corrected
before the actual frozen run. Training/evaluation/plot duration 5.5487495999841485 s;
prepare/run/one saved check 9.989603499998339 s, excluding development and documentation.

实际守卫覆盖 19 个已加载科学别名及原生预测入口：正演／物理反演／特征重提取为零，
禁止诊断数组读取为零。训练拟合 36 次、train 统计 37 次（含一次均值基线统计）；
冻结后分支／划分预测 18 次。仅一次保存核查：train 统计回放 7 次、预测回放 18 次、
拟合零次；正规方程残差最大 3.75337e-15，限值 1e-10。三张新图已视觉检查。
协方差保留但未用于 Ridge 似然加权或后验区间；test 是已有开发划分，仪器均见于训练。
旧阶段的审计覆盖限制不被本步追溯修复。

Run package `reports/m1_intake_ridge_20261005_v0.1.0`;
receipt `reports/m1_intake_ridge_evidence_20261005_v0.1.0/execution-and-verification-receipt.json`.
[中文六基线训练与参数对照](m1/m1_intake_ridge.zh.md) /
[English trained six-baseline comparison](m1/m1_intake_ridge.en.md)。

Next: identity-join frozen learning predictions and stage-105 saved physical-recovery analysis.
Compare explicitly matched observations/targets, preserve unmatched/failure records, diagnose
recovery limits without rerunning inversions or tuning on test. 下一步形成学习—物理联合诊断包，
不把不同工况的平均分当公平配对，不再次训练或修改当前 α。

## M1 incremental learning feature intake / M1 新模拟批次增量学习数据接入

两个最新模拟批次已进入学习接口：旧 132 行特征直接复用，只提取新增 60 行，形成
192 条记录、29 个物理组及 30／60／90 维共同／局部／组合输入。目的：让已生成的
模拟数据实际进入后续学习流程，保留来源、原划分与重复参考，不重跑物理拟合或历史特征。

Actual four-stage intake completed. 96 noisy rows eligible: train 66, validation 15, test 15;
physical groups 19/5/5. 96 noise-off rows retained as ineligible diagnostics; nine deterministic
reference duplicate relationships retained. Old 132-row features, simulation labels and splits
bitwise preserved. Logical simulation/learning union is 29 groups, not 192 independent conditions.

手段：新增保存特征读取／关联模块和一次性工作流，复用原共同波段、局部线性特征、
分组／重复算法和学习白名单。计算前冻结 323 项来源、配置、目录、数量与划分，完成包
绑定 341 项来源。旧包哈希读取不重提取；新共同投影构建 1＋1，新局部标准加载回放新
共同投影两次，新局部提取一次。历史特征重投影零；阶段异常保存当前错误和未执行列表。

Final learner arrays exclude expected/partial/fractional/inverse-estimate diagnostics. Labels
come from source-bound simulation truth. Combined covariance shape 192×90×90 includes common/local
cross blocks, conditional on stored sigma and independent native pixels; no calibration/posterior
uncertainty claim. Only eligible training rows get group-balanced weights; each of nineteen groups
contributes 1/19, validation/test weights zero. No normalization fitting or model training occurred.

45 scoped tests passed in 83.40 s: twelve new intake contracts plus 33 existing common/local
numerical tests. Ruff three new files and strict Mypy two source files passed; full suite not run.
Execution duration 18.70140089999768 s; prepare/run/one saved verification 26.57343150000088 s,
excluding development. Guards patched sixteen loaded scientific aliases plus backend prediction:
prohibited forward/inverse/training calls zero in all phases; predictor diagnostic reads zero
during final join/verification. New CPU/noise/inverse optimizer/model fits zero.

两张新 60 行局部特征／名义窗口图已视觉检查。侧带含邻线和负对比保留，不称纯线强度。
最初两个脚本启动形式在冻结／计算前失败，实际使用工作区 runpy.run_path 启动一次；
未重复科学任务。旧审计覆盖限制保留。包 `reports/m1_learning_intake_20261005_v0.1.0`；
证据 `reports/m1_learning_intake_evidence_20261005_v0.1.0/execution-and-verification-receipt.json`。
[中文学习接入说明](m1/m1_learning_intake.zh.md) /
[English learning intake](m1/m1_learning_intake.en.md)。

Next: actually train six ridge baselines (three feature views × two instrument metadata modes),
train-only transformations, predeclared validation alpha selection, freeze before test evaluation,
per-target grouped errors and bilingual plots. Old models stay frozen; no performance improvement
claim from intake alone. 下一步直接执行六个基线训练与分组评价，不再停留在数据核查。

## M1 unified saved-analysis export / M1 四组保存分析统一导出与横向对照

四个已登记验证组现已统一导出为 24 个拟合概要、144 行 SI 参数、114,688 行原生像素
残差、216 个路径点及完整 NPZ。目的：让分散的保存结果能稳定关联并供后续程序调用，
保留原网格／曝光／掩码／sigma，不重复正演、优化、导数或有限路径。

Actual saved-only export completed: four validation groups, 24 fits, 144 parameter rows,
114,688 full native pixel residual rows, 81,920 active-mask arm rows and 216 path points.
The two arms share observations: twelve distinct native observations, not 24 independent samples.
Simulation logical union remains 29 physical groups; this step adds no simulation conditions.

手段：新增独立包模块、export/verify 命令与声明配置；663 项来源绑定、组／划分／库存／
单位核对后，按稳定 slot_id 导出 CSV、NPZ 和字段字典。原始残差为预测减观测；加权
残差仅在原掩码内除保存 sigma，掩码外缺失不填零，目标算术容差 rtol=1e-10/atol=1e-9。
旧源码、配置、拟合、报告和服务入口均不改。输出只执行一次，异常保留部分文件及失败状态。

All 17 converged and seven boundary-limited fits retained. Path inventory: 153 computed nonzero,
24 baselines, 39 infeasible; linearity states: 123 within, 30 outside, 24 unassessed, 39 unavailable.
Group-wise maximum errors: 11.8897%, 6.5160%, 7.1937%, 13.0721%. No step/threshold adjustment.
RMS uses each saved fixed weight and exposure, not reduced chi-square or pooled accuracy.

57 scoped tests passed in 9.15 s: fourteen new export contracts and 43 queue/native-analysis
regressions. Ruff three new files and strict Mypy two new source files passed; full suite not run.
Actual export plus one saved hash/count/residual check took 14.70543319999706 s, excluding development.
Runtime guard patched seventeen loaded scientific aliases, including cached task._build_backend,
plus prediction/SVD/optimizer entries. Export/verification NPZ field reads 312/192; prohibited
scientific calls and truth-array accesses zero in both phases. New CPU/optimizer/noise/predictions zero.

旧第 104 步构建计数覆盖限制仍保留，本步不追补历史实测。新增四组残差图已视觉检查，
采用统一纵轴、蓝圆联合／紫三角固定、橙圈触边，注明不是准确率排名。
包 `reports/m1_saved_analysis_export_20261005_v0.1.0`；实际证据
`reports/m1_saved_analysis_export_evidence_20261005_v0.1.0/execution-and-verification-receipt.json`。
[中文统一导出说明](m1/m1_saved_analysis_export.zh.md) /
[English unified saved-analysis export](m1/m1_saved_analysis_export.en.md)。

Next: a separately frozen learning-data intake for the two latest simulation batches, retaining
physical grouping, original train/validation/test splits and fixed-reference duplication. Labels
must come from source-bound simulation truth, never fitted estimates; no historical fit rerun or
test-based tuning. 下一步：接入新增模拟学习数据接口，然后独立执行模型训练与分组评价。

## M1 independent validation follow-up / M1 新验证批次与一次性全流程执行

四个新种子联合工况加固定参考已完成三仪器 CPU 光谱、实际拟合、有限变化和四组登记。
15 个 ready 工况、30 条 sampled 光谱、六个 converged 拟合及 54 个可行路径槽全部保存。
目的：增加实际工况覆盖，并把已有阶段接成一次性执行入口，减少手工交接与重复运行。

Actual new validation follow-up completed all six scientific stages: 15 ready instrument cases,
30 sampled spectra, six converged fits and 54 feasible path slots. Historical groups were reused;
the declared simulation logical union grew 25 to 29, with only the fixed train reference shared.

手段：Sobol／噪声／划分种子 20261101/02/03 在计算前固定，原范围、三仪器、三起点、
CPU 门槛和分析步长不变。预选 validation joint-0002；test joint-0003 只生成光谱，不拟合
或用于调参。总计划冻结 1003 项来源、阶段目录和预算，来源漂移先阻断，阶段异常保留
结果及未执行槽，不自动重试。旧物理内核、旧源码、旧报告和端口服务不改。

Whole-run actual work: 60 CPU propagations (30 generation + 30 recovery), eighteen optimizer starts,
fifteen noise draws and 174 analysis predictions (126 derivatives + 48 nonzero path points).
Counts complete and within budget. Execution duration 1124.9158523000078 s (~18 min 45 s), excluding
coding/documentation. Native prediction counters separately recorded 1029 recovery, 42 saved
comparison replay and 174 analysis calls; fit objectives/comparison replay excluded from 174 budget.

实际残差 RMS（joint/fixed）：sampling 1.018993/1.021388，resolution 0.979431/0.987221，
narrow 1.019403/1.019529；无触边、无超过多起点分歧阈值的臂。六臂导数均 accepted，
最大列变化 2.4023e-7；路径 48 预测＋6 基线，无不可行或数值失败。36 点线性误差在
5% 门槛内，12 点超限，最大 13.0721%；不改步长／门槛，不据收敛推断参数精度或置信区间。
生成粗细网格最大相对 L2 5.6968e-4；18 个 CPU 后端对照最大 L2 1.8173e-4、有效相对差
1.3914e-3，保持原门槛。新增实际 CPU 谱图与差谱／目标变化图已视觉检查。

44 scoped tests passed: eleven new full-run bookkeeping/source/failure/protocol contracts plus
33 existing batch/recovery/native-analysis regressions. Test-first missing-entry failure preceded
implementation. Ruff two files and strict Mypy new workflow passed; no full-repository suite claim.

运行审计最后的构建计数断言失败：task._build_backend 缓存别名未拦截，拟合／比较构建
计数是未观测而非零实测值。原脚本和原凭据保留，当前凭据明确为 instrumentation_limit；
未补造计数、未重跑科学结果。有效探针／拟合／分析预测计数完整，禁止入口／真值数组
访问计数在已拦截范围内为零；不扩称全别名覆盖。一次后续哈希／算术核查在禁止预测、
CPU 和拟合的条件下通过，零新科学计算。

Overall: four registered validation groups, 24 fit slots, 216 points; seventeen converged and
seven boundary-limited fits, 153 computed, 24 baseline and 39 infeasible points. New group adds
six fits and 54 points without dropping historical limitations. Source bindings: comparison 333,
sensitivity 344, paths 354 and saved registration 656, not additive physical-group counts.

入口 `.venv/Scripts/python -m workflows.run_validation_followup`（prepare/run/status）；
实际目录 `reports/m1_validation_followup_20261005_v0.1.0`。
[中文新批次全流程说明](m1/m1_validation_followup.zh.md) /
[English validation follow-up](m1/m1_validation_followup.en.md)。
证据 `reports/m1_validation_followup_evidence_20261005_v0.1.0/saved-result-verification-receipt.json`；
审计限制单独保存，不把 completed 科学状态当成全通过的运行审计。

Next: a unified read-only export of four-group SI estimates, native residuals, boundaries and
nonlinearity states, followed by separately predeclared learning-baseline intake of expanded
simulations. No repeated fits, pooled accuracy ranking or test-based tuning.
下一步：统一导出四组参数、原生残差与受限状态并作横向对照；再以独立计划接入新增学习数据。

## M1 native batch finite-change analysis / M1 新原生批次参数补偿与有限变化分析

六个新拟合端点已完成局部导数与有限谱形变化分析，并登记为第三个只读物理组。
54 个路径槽全部保留：33 个新预测、6 个基线复用、15 个越界；不是重复拟合。
目的：解释保存拟合的参数补偿与触边限制，识别局部线性近似失效，而不是追加验证循环。

Actual native-endpoint analysis completed: six accepted two-step sensitivities; 54 declared path
slots retain 33 computed, six reused baselines and 15 infeasible points. New saved-only registration
contains three validation groups, 18 fit slots and 162 points; no historical fit rerun.

手段：新增真实原生比较来源适配，核对四个输出、任务结果哈希、物理组／划分／两臂记录；
旧导数、SVD、有限路径算法保持不变。先冻结支持坐标步长、5% 门槛与 174 次预测上限，
再一次性运行，来源漂移在 claim 前阻断，异常及不可行槽保留，不裁剪、不优化、不重试。

Actual 126 derivative plus 33 finite-path predictions total 159; CPU, optimizer and noise counts
all zero. Runtime guards recorded six saved-corner backend rebuilds, zero forbidden scientific
calls and zero forbidden truth-array accesses. One subsequent arithmetic/hash verification ran
with predictions prohibited. Analysis execution duration 12.236625699995784 s, not development time.

本次联合臂弱方向主要包含激发温度、响应倾斜与背景斜率组合。六臂局部数值秩均满秩，
最大导数列变化约 3.0203e-7；28 个非零点在门槛内、5 个在门槛外，后者均为联合臂
|t|=0.1。最大线性误差 7.1937%；局部满秩不是全域可辨识，离散路径不是置信区间。
resolution 两臂与 narrow 固定臂触边；sampling 固定臂近边界，三正步长越界，状态均保留。

98 scoped tests passed: 17 new adapter/budget/source/failure/run-once contracts plus 81 existing
sensitivity/path/queue regressions. Ruff passed four code/test files; strict Mypy passed three
source files. Test-first missing-module failure preceded implementation. Supplemental read-only
figure has independent layout; frozen source plots and all scientific outputs unchanged.

来源：新灵敏度 343 项绑定，有限路径 353 项，三组只读清单 735 项。清单含 11 converged、
7 boundary_limited 拟合；105 个非零预测、18 个基线、39 个不可行点；登记阶段新计算为零。
新增实际补偿方向图、线性误差图、原生差谱与目标变化图；补充排版图已视觉检查。
旧网页、旧启动配置和端口服务未切换或终止；本次直接提供中英报告。

总体进度：新增模拟组贯通“CPU 光谱→无真值输入→实际拟合→参数补偿／有限变化→分组登记”。
[中文新批次分析说明](m1/m1_native_batch_analysis.zh.md) /
[English native batch analysis](m1/m1_native_batch_analysis.en.md)。
实际账本 `reports/m1_native_batch_analysis_20261005_v0.1.0/analysis.state.json`；
证据 `reports/m1_native_batch_analysis_evidence_20261005_v0.1.0/verification-receipt.json`。

Next: predeclare additional independent validation cases and generate new spectra followed by the
same paired fitting and finite-change protocol. Reuse old results, with no repeated verification
or outcome-based narrowing/selection.
下一步：预声明另一批独立验证工况，推进新光谱生成与同协议分析，不重复本次拟合或核查。

## M1 native batch recovery and comparison / M1 新原生批次两臂反演与结果比较

三项预声明原生观测任务已完成两臂反演与分组比较，六臂均有保存估计、预测和残差；
3 臂普通收敛、3 臂触边受限，状态全部保留，新增噪声为零。
目的：让新增模拟光谱实际产出参数与误差结构，并解除旧比较接口对历史反演索引的依赖。

Actual recovery completed for all three prepared native tasks: six saved fit arms, three converged
and three boundary-limited records. Counts are complete: 30 CPU propagations, 18 optimizer starts,
zero new noise. Paired native comparison completed from saved results without refitting.

手段：冻结执行预算和原输入身份，沿用原参数范围、原三初值和两臂设置；各仪器先四 CPU
连续背景角点和六声明对照点入场，再优化，未改变 1e-3/7e-3 后端门槛。
通过 sample_index、仪器、工况、物理组和冻结划分联接真实原生清单，不读取真值数组，
不伪造历史 arm/global_sample_index。复用原报告、绘图与残差目标核对函数。

All three backends admitted; maximum relative L2 across eighteen probes 1.817264728899277e-4,
maximum active relative difference 1.3914288546476247e-3. Task duration sum 632.8976430999755 s,
not end-to-end time. Each completed task had one saved-result replay with saved corners;
comparison guard counts: three saved backend rebuilds, zero forbidden scientific calls and zero
native truth-array accesses. Report propagation/optimization/noise counters all zero.

实际残差 RMS（joint/fixed）：sampling-4096 1.00743/1.05937，resolution-2048
0.984833/1.07514，narrow-8192 1.01990/1.04107。resolution 两臂激发温度到上界，narrow
固定臂背景幅度到下界；普通收敛/触边/未超过多初值分歧阈值不等于参数准确或可辨识。
六臂无数值失败；仪器总像素数与实际拟合像素 1365/683/8192 分开记录。

37 final scoped tests passed: 21 new bookkeeping/join/objective/failure-slot tests and 16 existing
comparison regressions. Ruff passed for five code/test files; strict Mypy passed for three source
files with MYPYPATH=src. Test-first missing-module failures preceded implementation; fixture checks
are nonphysical software contracts, not physical validation. No frozen scientific kernel changed.

执行账本：`reports/m1_native_batch_recovery_20261005_v0.1.0`；
比较：`reports/m1_native_batch_comparison_20261005_v0.1.0`，含双语报告、六臂 SI CSV 和实际图；
证据：`reports/m1_native_batch_recovery_evidence_20261005_v0.1.0/verification-receipt.json`。
332 个比较来源绑定；实际六面板图已视觉检查。上步准备快照保持 submitted 历史记录，
原任务当前状态已由各自一次性执行机制更新；旧批次、旧拟合和原观测不覆盖。

总体进度：新增模拟组已贯通“光谱→无真值输入→实际拟合→保存结果比较”。
[中文反演与比较说明](m1/m1_native_batch_recovery.zh.md) /
[English native recovery and comparison](m1/m1_native_batch_recovery.en.md)。
简明执行日志中英同步；没有重训旧学习模型，也没有新的泛化准确率或电子温度结论。

Next: bounded finite-parameter prediction/residual checks from these six saved endpoints to examine
compensation directions, then register the new group in the read-only inventory, without refitting.
下一步：从六个新保存端点检查有限参数变化及补偿方向，登记新组的只读结果，不重跑旧拟合。

## M1 predeclared simulation batch / M1 预声明多工况模拟批次与无真值任务接入

新增四个预声明联合工况及独立参考，三仪器实际完成 15 个成功工况、30 条观测；
新增原生数据集无真值输入适配，计算前选定验证工况的三项反演任务均已提交，尚未拟合。
目的：增加实际可查看的新光谱，并让新模拟结果进入已有反演任务接口，推进模拟主线。

Actual new CPU batch completed: 15 ready instrument/condition evaluations, 30 sampled native
observation slots and 15 noise draws. Three truth-free tasks for the predeclared validation
case joint-0001 were submitted; zero new fits or optimizer executions in this step.

手段：沿用既有六参数/曝光范围、三仪器模型和 1e-3 数值容差；新 Sobol/噪声/划分种子
20261031/20261032/20261033，计算前冻结四点 2/1/1 划分及单列训练参考、预算和任务预设。
与旧四点和十六点两批精确比较：仅共同参考重叠，逻辑并集 21→25 物理组；不宣称统计独立、
不重训旧模型、不改写旧测试评价。五组跨三仪器别名不是十五个不同等离子体工况。

Native adapter accesses only observation/grid/mask/exposure/index arrays, never targets or CPU
means. Raw masks, invalid weights and failed slots are preserved. Frozen group/split/index/hash
checks precede export. Existing profile presets, support, starts and fixed-shape settings are
unchanged; the historical analysis pipeline is not given fabricated recovery manifests.

实际数值结果：15 个粗/细网格相对 L2 差范围 3.6794268193428986e-5–5.696756671319747e-4，
全部低于预设容差；三作业记录耗时 123.88/187.92/124.16 s，合计约 436 s，非端到端耗时。
新批次含 15 条噪声关闭与 15 条含噪观测，15 条既有资格行，六目标均变化。
实际光谱图已视觉检查：三仪器×全窗口/谱线局部，从保存原生计数率绘制；无插值或重新正演。

20 final new contract/orchestration tests and 23 existing neighboring regressions passed:
43 distinct tests in two final scoped runs. Ruff passed for five changed code/test files;
strict Mypy passed for three source files. Test-first missing-module failures preceded implementation.
Nonphysical software fixtures are not physical validation. Existing CPU numerical QC is retained.

结果：`reports/m1_predeclared_simulation_batch_20261005_v0.1.0`；
证据：`reports/m1_predeclared_batch_evidence_20261005_v0.1.0/verification-receipt.json`。
准备队列保留三 submitted 槽及提交时快照，三观测包 ready、准备失败 0；任务当前状态以后
由各自验证器读取。冻结计划/准备产物与未来可变任务输出分开管理，不覆盖旧数据或旧证据。

总体进度：模拟主线本步有新增计算结果；原生模拟数据到反演输入的接口已打通。
[中文批次说明与实际光谱图](m1/m1_predeclared_batch.zh.md) /
[English batch guide and actual spectra](m1/m1_predeclared_batch.en.md)。
简明日志中英同步；没有新增物理过程、外部数据、旧模型训练或新批次的完整分析结论。

Next: execute the three prepared tasks through existing backend admission and two-arm fitting,
save native predictions/residuals/parameters/failures, then bridge native metadata for grouped comparison.
下一步：执行三项已准备任务的两臂拟合，保存原生预测、残差和参数，再接通保存结果的分组比较。

## M1 read-only analysis launcher / M1 统一只读分析启动入口

新增独立一键分析入口，检查保存来源和服务身份，复用匹配服务或后台启动只读筛选页面；
检查模式零写入，端口冲突不结束进程、不自动换端口，新启动日志及失败状态独立保存。
目的：减少手工选择脚本和端口，把批次筛选、完整导出与原生光谱查看接入日常使用入口。

Actual default service inspection/reuse and a new hidden startup on a temporary loopback
port passed; the new service was reused, then its owned child was cleaned up by the test
harness. PowerShell check from a different working directory passed. Primary port 8777
service remained available; inherited 12-slot/108-point inventory and viewer identity unchanged.

手段：独立 PowerShell/包 API/命令工作流，只读双端点身份握手；匹配只读方法、队列清单、
来源身份和整数零计数，拒绝未知或不响应服务。启动前后复查来源，子进程核对预期身份，
Windows 无窗口参数列表启动，新会话独立保存检查、结果及 stdout/stderr；没有新物理过程。
显式 OpenBrowser 只表示请求系统浏览器分派，不冒称页面加载；实际运行不分派系统浏览器。

38 final new Python tests and 19 prior usability regressions passed: 57 distinct tests across
staged runs, not a single final invocation. Scoped Ruff/strict Mypy passed. Actual parent
inspection/start/reuse forbade ten scientific entrypoints with all call counts zero; detached
child and wrapper subprocess not instrumented by those patches. No repeated spectrum audit.

631 bindings = 626 frozen viewer/source bindings + five independent launcher files.
Launcher identity sha256:022b7fdf88b483202de568b5fcabc14f037545b257dcce75debbeb761ba82318.
Viewer identity sha256:bf177d5db77ac2d7af3408e1003c44724c280d2b800388c1a951d864e76223f3 unchanged.
Actual diagnostic port 61893 / owned PID 18316 cleaned up; no other service killed.
Evidence: `reports/m1_analysis_launcher_evidence_20261005_v0.1.0/verification-receipt.json`;
startup logs preserved in `reports/m1_analysis_launcher_start_20261005_v0.1.0`.
Port availability is not a lasting reservation, startup handshake is not perpetual uptime,
and loopback hashes are workflow consistency checks, not hostile-local-service authentication.

总体进度：模拟、反演、有限分析、批次管理与查看/导出已贯通，本步补齐统一只读启动入口。
[中文启动说明](m1/m1_analysis_launcher.zh.md) / [English launcher guide](m1/m1_analysis_launcher.en.md)。
简明日志中英同步，旧启动器、科学代码、冻结结果与既有证据不改写。

Next: expand a predeclared multi-condition simulation batch, freeze conditions/budget first,
generate new spectra through existing modules and register analysis without altering old batches.
下一步：扩大预声明多工况模拟批次，实际生成新光谱，继续推进模拟主线。

## M1 batch usability and anomaly filters / M1 批次异常筛选与可用性导出

新增双语批次状态筛选表与完整导出，独立标记来源可查看、保存预测可用和有限变化可评估；
保留触边、不可行、失败、未登记与缺失记录，筛选不删除原声明槽。
目的：先定位需要检查的记录，再打开对应原生光谱，并保存完整、可追溯的状态库存。

Actual saved analysis from two validation groups is joined without refitting: 12 fit slots,
108 saved point records, 84 available saved predictions, 72 assessable finite changes and
55 flagged point rows. Three profiles/two arms retained; flags are not failed-sample counts,
accuracy conclusions or training eligibility. Original statuses and all scientific thresholds unchanged.

手段：复用冻结批次导航的来源、身份和只读路由，新增状态联接 API、前端筛选与 CSV；
未知数量保留整槽标记，已知缺失保留计划槽，基准未评估不写成未通过。
新目录快照从同一视图输出 JSON/两种 CSV，前后核验来源，保存输出哈希和完整清单；
中途失败保留部分文件和显式失败状态。没有新物理过程或新外部数据。

19 new Python tests and 47 neighboring regressions passed: 66 distinct tests across staged
runs, not one final invocation. Three new and four neighboring frontend tests passed;
scoped Ruff/strict Mypy passed. Actual status/CSV round trip and snapshot export completed;
ten guarded scientific entrypoint call counts all zero. No repeated native-spectrum audit.

Actual in-app-browser filters showed 55 flagged/13 outside-rule/12 baseline/24 unavailable
points, and combined group/arm/boundary selection showed 27 points then three fit slots.
Language selection retained filters; infeasible row opened the original baseline and
bound-violation state without a nonexistent candidate. Actual screenshots saved/inspected.
No browser-download QA or deliberate drift of actual source files; software tests cover rejection.

626 source bindings checked; parent browser and queue identities unchanged.
Final identity sha256:bf177d5db77ac2d7af3408e1003c44724c280d2b800388c1a951d864e76223f3.
Evidence: `reports/m1_analysis_usability_evidence_20261005_v0.1.0/verification-receipt.json`
and `ui-receipt.json`; complete snapshot: `reports/m1_analysis_usability_export_20261005_v0.1.0`.
All-request full hashes and 15-second health checks retain a detection window/read cost,
not an instantaneous filesystem lock or an accuracy guarantee.

总体进度：模拟、反演、局部／有限分析、编排与批次查看已贯通，本步补齐批次状态管理和
完整导出。[中文筛选导出说明](m1/m1_analysis_usability.zh.md) /
[English usability/export guide](m1/m1_analysis_usability.en.md)。简明执行日志双语同步。

Next: one read-only analysis launcher checking sources/service identity before reusing or
starting the correct page, without automatic computation.
下一步：统一只读分析启动入口，减少脚本和端口选择，不自动运行科学计算。

## M1 batch analysis navigation / M1 批次分析导航与原生光谱联动

新增统一批次入口，选择物理组后复用原生分析面板，联动仪器、拟合方案、步长和导出；
保留失败／未登记组，切组等待新组状态，双语切换保留选择，来源漂移禁用旧展示。
目的：把多组分析队列接入可直接查看光谱的平台，不为了界面重跑拟合。

Actual browser QA exercised two saved groups, three profiles, both arms, native windows and
negative/zero/positive steps; boundary/infeasible/not-assessed statuses remain explicit.
Language switching retained group/profile/arm/point/window. Actual screenshots saved and inspected.
Transient old-frame display during switching was found, repaired and covered by regression.

手段：新增组前缀只读路由与外层导航；内存适配冻结旧前端，不改科学算法、导出字节或
旧源码／报告。按组目录、物理身份、划分、槽与逐点状态匹配；逐请求检查全部绑定，
15 秒健康轮询清空漂移视图。只允许本机同源读取，禁写方法和未登记路径。

21 new Python tests plus 45 neighboring regressions: 66 passed; four frontend DOM tests passed.
Scoped Ruff/strict Mypy passed. Saved inventory unchanged: two validation groups, 12 fit slots,
108 finite slots; eight converged/four boundary-limited, 72 computed/12 baseline/24 infeasible.
No new physical process, truth selection, confidence interval or continuous-domain accuracy claim.

Actual byte equality passed for 108 point views/108 native CSV exports (516,096 native rows),
648 SI parameter rows, 12 original artifacts and six queue downloads. All ten monitored
scientific entrypoint call counts zero; 618 bindings checked, legacy identities unchanged.
Evidence: `reports/m1_analysis_queue_browser_evidence_20261005_v0.1.0/display-export-audit.json`
and `ui-receipt.json`. Full-audit identity sha256:eb94908aa3f69dab0605dbdd4c6f81db28143697ffd60f9db3eb312afd6ba90b.
Final frontend-only late-message guard regression passed; Python API/export source unchanged.
Six final representative routes passed byte equality with ten guarded entries still zero;
`final-revision-receipt.json` records scope without repeating the full export audit.
Final identity sha256:eb965ef81d3efbff6edd96e40cfc893fcf4306b522b46068aa558fd7cbe67f14.
Final actual browser reload/capture passed; both prior and final evidence retained.
Complete source hashing has visible read/audit overhead; no weakened source-check cache added.

总体进度：模拟、反演、局部／有限分析、单组编排、多组预算管理与批次交互查看已贯通。
[中文导航说明与实际截图](m1/m1_analysis_queue_browser.zh.md) /
[English navigation guide and actual screenshots](m1/m1_analysis_queue_browser.en.md)。简明日志双语同步。

Next: batch anomaly filtering and usability export joining group processing/source eligibility
with saved fit/path statuses, retaining all original slots without refitting.
下一步：批次异常筛选与可用性导出，避免把历史收敛标签当作当前可用资格。

## M1 multi-group analysis queue / M1 多物理组分析队列与预算

新增多物理组队列，运行前检查来源身份、重复物理组与计算预算，顺序隔离处理，
保留失败和未执行槽，输出分组概览、状态 CSV 与中英文批次报告。
目的：把单组自动分析扩展为可预算、可追踪的批次管理，复用已有科学结果。

Actual two-group queue completed by read-only reuse: one legacy finite-path package and one
complete stage-96 bundle. Two distinct validation groups, three instrument profiles, 12 fit
slots and 108 path slots retained; eight converged/four boundary-limited fits, 12 accepted
sensitivities, 12 completed paths. Saved points: 72 computed, 12 baselines reused, 24 infeasible;
59 within and 13 outside inherited linearity rule, 12 baselines not assessed. No new predictions.

手段：支持已有分析包、已有有限路径和待执行单组配置三种互斥模式；预留保守 CPU／
优化尝试／分析预测次数，超预算在写入前拒绝。未知计数或超出本组预留时阻止后续新
计算，保存结果仍可处理；不自动重试或续跑。新计算分支通过软件测试，本次不重拟合。

Actual processing 7.6109286 s, excluding preflight/final reporting and hash-inventory writes.
New CPU propagation, optimizer attempt, analysis prediction and noise draw counts all zero;
ten monitored scientific entrypoints forbidden throughout actual execution/verification, all
call counts zero. Queue manifest binds 593 sources and nine outputs; both source manifests
unchanged. Budget is operation-count admission, not a wall-clock or OS resource guarantee.

26 项新测试与 100 项相邻回归共 126 项通过，定域 Ruff 与严格 Mypy 通过。
分组概览阶段表连续呈现，链接移到表后，已读查实际产物；旧冻结报告和源代码不改写。
CSV 为保存状态索引，须结合组状态及来源核验，非训练数据或准确度评价。覆盖只表示
预声明物理组与状态库存，不代表连续参数域覆盖，不把多仪器当独立物理工况。

Evidence: `reports/m1_analysis_queue_evidence_20261005_v0.1.0/verification-receipt.json`.
Queue manifest sha256:96981cf12a97d1c53a4e3cbcea1213e4c124ebd5aaf40b67074ddc710eff60ac.
No new physical process, truth-based selection, initialization or scoring.

总体进度：模拟、单组反演／分析、自动编排与多组预算化管理已接通；本步交付批次能力，
不新增物理精度结论。[中文队列说明与实际结果](m1/m1_analysis_queue.zh.md) /
[English queue guide and actual results](m1/m1_analysis_queue.en.md)。说明与简明日志双语同步。

Next: batch-results navigation connecting group/instrument/arm/step to existing native-spectrum
panels and exports; do not refit to build the interface.
下一步：接入批次结果导航，按物理组查看仪器、方案和步长，联动原生光谱面板与导出。

## M1 native analysis orchestration / M1 原生观测分析自动编排

新增独立命令行入口，一次贯通观测任务、原生对照、局部灵敏度、有限路径和双语报告；
旧任务只读复用，新任务执行一次，失败与未计算槽完整保留。
目的：把已建立的科学模块接成可追踪分析包，减少手工逐阶段操作，不再重跑上一组拟合。

Actual orchestration completed for predeclared validation indices 93/59/127, a shared physical
group distinct from previous 79/45/113. Three tasks/six arms: 30 new CPU propagations, 18 optimizer
attempts, zero new noise draws; 126 sensitivity plus 31 finite-path fast predictions. All three
joint arms converged; all three fixed-shape arms remain boundary-limited. No retuning or rerun.

手段：只读配对和来源预检查后派生冻结任务；逐任务保存状态，依赖阶段按序执行。
通过原有科学 API 产出原生光谱、雅可比、有限路径、图和报告，记录实际计算量；
技术失败时独立任务继续、依赖分析跳过；中断、漂移和部分文件损坏保留错误与产物。

Actual compute/orchestration duration 662.5859833 s; comparison 11.6790132 s, sensitivity
4.8500899 s, finite paths 5.2162078 s. Six accepted sensitivities/six completed paths retain
54 slots: 31 computed, six baseline reused, 17 infeasible. Of 31 computed points, 27 within and
four outside the predeclared 5% linearity rule; six baselines not assessed. No clipping.
Six CPU probes per instrument satisfy inherited relative-L2 0.001 / active-max 0.007 tolerances.
This establishes recorded probe agreement, not entire-domain or CPU derivative certification.

26 项新测试及 74 项相邻回归共 100 项通过，定域 Ruff、严格 Mypy 通过。
保存包核验绑定 430 个外部来源、81 个输出文件；面板核对 54 个视图、258,048 行原生
CSV、324 行 SI 参数和六项原字节下载。九个受监控计算入口在核验／查看中均调用 0 次。
旧面板 296 个绑定与身份保持一致；新面板端口 8775，HTTP 中文页和元数据检查通过。

Two new scientific figures visually inspected; no new browser interaction compatibility claim.
Known frozen overall-report stage-table layout interruption documented in both guides; readable
continuous tables supplied there. Original frozen reports and source code remain unchanged.
Evidence: `reports/m1_analysis_pipeline_evidence_20261005_v0.1.0/verification-receipt.json` and
`display-export-audit.json`. Bundle manifest sha256:526ddc61875f0c4bab25bf611284653b8fc74871ea9f23b2fe5fa1fec2ba562f.

总体进度：模拟到反演、灵敏度、有限路径和交互查看已有单次自动分析包入口；
本步属于工作流能力交付，不是新物理过程、实验准确度或完整物种 OES 验收。
[中文编排说明、实际结果和图](m1/m1_analysis_pipeline.zh.md) /
[English orchestration guide, actual results and figures](m1/m1_analysis_pipeline.en.md).
中英文说明及简明日志同步，旧冻结计算不改动。

Next: predeclared multi-physical-group queue with isolated bundles, coverage/failure summary
and explicit compute budget; reuse available tasks without outcome-driven retuning. Keep any
report-layout correction in a separate renderer, without rewriting frozen scientific packages.
下一步：多物理组批量队列、预算与覆盖汇总，逐组隔离；报告排版独立修正，不重跑科学结果。

## M1 read-only analysis panel / M1 只读灵敏度与有限路径分析面板

新增独立本机只读分析入口，联动三仪器、两方案与九步长的保存参数、原生预测光谱、
实际／线性加权变化及越界状态；六条路径、54 个声明槽完整保留。
目的：把分散的保存科学结果接成可操作、可解释的页面，不重复拟合或计算新弱方向。

Actual panel/API/export implementation completed. Nineteen new tests and 55 sensitivity/path
regressions passed: 74 targeted tests, scoped Ruff and strict Mypy pass. Actual saved-package
audit exercised 54 views and native CSVs, 258,048 pixel rows, 324 parameter rows and six
byte-identical original downloads. Actual parameter browser download byte-equal to API.

手段：来源哈希检查后加载允许的保存数组，保留原生边界与 SI 单位；仅相减展示改变量
和有符号余项。每个响应检查绑定文件；漂移返回 409，页面隐藏旧图并撤下下载地址。
越界坐标不裁剪、不可用值不填零、数值失败可行候选参数仍保留。

Actual 54-view execution with forward build/prediction, observation-task execution, fitting and
SVD forbidden passed; all six monitored entrypoints called zero times. Source manifest unchanged
sha256:5b96d27be04c9949ff0abfd39cf33f8947bdeefdf5f71d9baa45014dbb1e1243. Panel binds 296 files,
including all upstream 283 sources; identity sha256:44747d9ae559f8f730451878fa9f25d22a3a00483153d53485bef655ae9a26bc.
No new physical process, forward evaluation, full-CPU propagation, optimization or noise draw.

浏览器实际检查三仪器、联合／固定方案、温度／响应越界、零步长未评估、中英文选择
保留、完整波段、代码变更时旧结果禁用及重启恢复。浏览器下载等待较长，不当作模型
性能计时；未作所有屏幕尺寸和浏览器兼容性认证。独立端口 8774，不改旧冻结入口。

总体进度：模拟、冻结原生数据、多仪器拟合、局部可辨识性、有限谱形变化与交互查看
已贯通。本步新增可操作分析能力，非实验精度、置信区间或仪器准确度验收。
[中文分析面板说明与截图](m1/m1_analysis_browser.zh.md) /
[English panel guide and screenshots](m1/m1_analysis_browser.en.md).
Evidence: `reports/m1_analysis_browser_evidence_20261004_v0.1.0/display-export-audit.json` and
`verification-receipt.json`. Both language versions and concise logs synchronized.

Next: independent observation-task → sensitivity → finite-path → bilingual-report orchestration
entrypoint producing registrable analysis packages. Reuse existing kernels and retain failed
states; no changes to old frozen tasks or repetition of the current six fits.
下一步：新增观测任务到分析包的自动编排入口，减少手工逐阶段操作。

## M1 finite weak-direction paths / M1 弱方向有限扰动与原生谱形变化

新增保存弱方向的有限路径模块，执行前固定正负步长、5% 线性近似规则与展示点；
六条路径、54 个候选槽完整保留，直接比较实际模型谱形变化、线性预测及残差目标。
目的：判断无限小弱方向在有限参数改动下是否仍相似，区分非线性偏离与原边界不可行。

Actual execution completed for three instruments and both existing arms: 54 declared slots,
41 new saved-basis predictions, six baselines reused without prediction, seven infeasible;
zero numerical failures, new full-CPU propagations, optimizer attempts or noise draws.
Reports/two figures took 4.9326586000 s. Instrumented fast calls 41, forbidden calls zero.
Steps -0.1,-0.05,-0.01,-0.002,0,+0.002,+0.01,+0.05,+0.1 and relative vector-error limit 0.05
were fixed before execution, not retuned. Fixed display step -0.1, not selected by outcomes.

41 个新预测中 32 个满足线性误差规则、9 个不满足；基准相对误差未定义，不填准确率。
2048 联合 ±0.01 通过而 ±0.05／±0.1 不通过；4096 联合 +0.01／+0.05／+0.1 越温度
上界，8192 联合所有四个正向点越响应倾斜上界，坐标保留、不裁剪、不计算越界预测。
固定形状路径各自使用原固定拟合点，不与联合点的同点四列消融混为一谈。

At joint t=-0.1, actual weighted native L2 changes 0.240607/0.226583/0.225390;
relative linearity errors 11.8869%/10.5794%/8.30700%; actual data chi-square changes
0.0524185/0.0491762/0.157155 for resolution/sampling/narrow. Narrow excitation temperature
moves -476.281 K with response tilt -0.02166694 and background slope +0.02101511.
These are fixed straight-path fast-model findings, not profile likelihood, confidence intervals,
instrument accuracy rankings or new pointwise CPU validation. No parameter truth access.

手段：复用保存 Jacobian 与最弱单位方向、原生边界和固定权重；可行点映射回 SI，
新预测与 tJv 对照，计算完整有符号向量误差以及实际／线性残差目标。边界一阶项保留，
目标差不裁剪为零，失败和不可用路径有明确状态及 NaN 槽，不删点、不自动重试。

Twenty-six new numerical tests plus 29 sensitivity regressions passed (55 targeted tests);
scoped Ruff/strict Mypy pass. Actual arithmetic/hash replay passed with fast predictions,
full CPU and research fits forbidden. Numerical manifest binds 283 sources; upstream 273
source bindings and sensitivity manifest identity unchanged. Two native figures visually
inspected. No old package kernels, tasks, pages or frozen sensitivity files edited.

总体进度：模拟、冻结原生数据、多仪器任务、局部可辨识性与有限谱形变化解释已接通。
本步是新增有限幅度计算与可行性结果，不重复拟合、不扩边界、不作实验精度验收。
Evidence: `reports/m1_weak_direction_paths_evidence_20261004_v0.1.0/verification-receipt.json`;
[中文有限路径、原生图与 SI 改变量](m1/m1_weak_direction_paths.zh.md) /
[English finite paths, native figures and SI changes](m1/m1_weak_direction_paths.en.md).

Next: independent read-only analysis panel linking instrument, arm and declared step to saved
SI changes, native spectral signatures, linear errors and bound status. No old workbench
edits, new forward runs, optimizer attempts or parameter retuning.
下一步：建设独立只读分析面板，联动查看仪器、方案、步长、SI 改变量与原生谱形差异，
只加载这些保存数组，不在页面触发重新计算。

## M1 saved-observation local sensitivity / M1 保存观测局部灵敏度与参数补偿

读取三仪器六个保存拟合点与已入场基底，完成有边界的加权雅可比、奇异值分解、导数列
余弦、多参数补偿范数、同点固定形状消融和边界内向斜率；独立保存数值、轨迹与双语图文。
目的：从“能完成拟合”推进到“解释哪些参数组合难以区分”，不重复拟合或增加物理过程。

Actual analysis completed for three frozen observations and six saved fit points: 126 fast
saved-basis predictions, zero new full-CPU propagations, research optimizer attempts or noise
draws; numerical reports/original figures took 4.7290204 s. Two support steps 1e-3/5e-4 and
column-change tolerance 1e-3 were declared before execution, not retuned. All six derivative
records accepted, maximum relative column change 2.4022671325476863e-7; baseline prediction
replay difference zero. Upstream five converged and one boundary_limited fit statuses unchanged.

六参数联合矩阵在声明坐标与 1e-8 相对阈值下均数值满秩；条件数为 138.957、143.467、
108.408。同点移除两形状导数列后为 119.147、66.0686、47.1326，与原固定拟合点分别报告。
三组弱方向主要含激发温度、响应倾斜和背景斜率。r/b 导数余弦为 0.90813、0.89843、
0.83616；联合 r 的独立剩余范数比例约 0.083、0.085、0.103，不称作信息份额或准确率。

Narrow response tilt uses backward second-order differences at its saved upper bound;
inward slope of half data chi-square is +0.7901123158. Its positive weak-direction room is
9.41235e-13; sampling's temperature coordinate 0.9966183 limits its positive weak step to
0.00535564 without changing the prior boundary flag. These are local support/gradient
diagnostics, not global optimality, structural identifiability, covariance or confidence intervals.
Excitation temperature remains distinct from electron temperature; parameter truth not accessed.

手段：归一化 SI 对数／线性边界坐标、固定原生掩码与保存标准差、内向二阶差分、
两步列检查、SVD 与其他列张成空间投影；完整保存失败、步长不稳定及不可用路径。
测试先行；保存回放中禁止快速预测、CPU 和拟合，逐项重建差分与数值诊断。

Twenty-nine new numerical tests plus seven SI adapter regressions passed (36 distinct targeted
tests); scoped Ruff and strict Mypy pass for the new module and both workflows. Arithmetic
replay passed with forward/CPU/fits forbidden. Numerical manifest binds 273 sources, upstream
269 sources/comparison identity unchanged. Separate legible signature figure binds 275 sources,
zero forward evaluations, no frozen image/report edits. Two delivered figures visually inspected.
No whole-suite, new CPU derivative or experimental-accuracy validation is claimed.

总体进度：模拟与通用仪器、数据冻结、多仪器无真值任务、原生结果对照已贯通，本步
新增拟合点附近的参数混淆解释。新的分析模块不改变旧平台或任何冻结科学内核。
Evidence: `reports/m1_observation_sensitivity_evidence_20261004_v0.1.0/verification-receipt.json`;
[中文局部灵敏度、原生图与边界解释](m1/m1_observation_sensitivity.zh.md) /
[English local sensitivity, native figures and bound interpretation](m1/m1_observation_sensitivity.en.md).

Next: predeclared finite perturbations along saved weak directions; compare native spectral
changes with local linear predictions and retain infeasible/one-sided points. Saved basis only,
no profile optimization, repeated fit or fresh CPU study.
下一步：用已保存弱方向做固定有限扰动，检验局部线性预测与实际谱形变化的差别；
保留边界不可行点，不根据结果调步长，不重复当前拟合。

## M1 multi-instrument observation workbench / M1 多仪器原生观测任务与对照

接通 4096 全波段、2048 全波段和 8192 窄波段原生观测包与匹配请求预设，共用原有
页面和任务引擎；新增只读成对对照模块，汇总原生谱、掩码残差、SI 参数及质量状态。
目的：让仪器适配从单一示例变成三仪器可操作闭环，不改变冻结物理内核、不插值匹配。

Actual new runs completed for sampling-4096 validation slot 45 (web-f05fe625a8be4adee34a)
and narrow-8192 validation slot 113 (web-47baec24addc0e0e47d7). Both packets/requests were
frozen with zero CPU/optimizer/noise counts before either run; executions were sequential.
Each task: two arms, six successful optimizer attempts, ten full-CPU propagations (four basis
corners plus six declared probes), zero new noise. Durations 191.875 / 191.174 s, total 383.050 s.
Same frozen physical group as resolution-2048 slot 79; its saved result reused read-only, not refit.
All three exposures 0.07326833612039603 s; native/fit pixel counts 2048/683, 4096/1365, 8192/8192.

4096 两组质量状态均收敛、未触边；8192 固定方案收敛，联合方案为 boundary_limited，
响应倾斜达到声明上界 0.15。新四方案无超阈值初值分歧，失败／触边路径均保留。
没有筛初值、调大边界或计算参数真值误差。三仪器六方案合计五组 converged、一组
boundary_limited；任务 completed 不等于参数准确。激发温度不称作电子温度。

Each new backend passes six declared-start CPU checks before optimization. Maximum signal
relative L2 / active relative difference: sampling 7.43357e-5 / 7.22686e-4; narrow
1.81726e-4 / 1.39143e-3; unchanged tolerances 1e-3 / 7e-3. Agreement applies to recorded finite
probes, not all continuous support. Shared fit bounds, starts, arms and physical inputs remain fixed.

手段：新增配置而不修改通用引擎，严格原生中心／边界／波长介质匹配，工作区独占执行，
仅用源分组／分区／状态选择成对观测；独立报告调用保存结果 API，无 CPU、无优化。
计数率按各自原生像素展示，不是谱密度；χ²/有效像素是残差诊断，不是约化 χ²或准确率。
三种配置的 ILSF 与像素宽度均有差异，单物理组不能构成仪器精度排名。

Sixteen new tests plus eight workbench regressions passed: 24 distinct targeted tests; scoped
Ruff and strict Mypy pass. Actual minimal-packet 3×3 pairing: three matches/six rejections before
computation. Each new task replay passed with CPU/optimizer forbidden; report generation also
forbade new forward-basis construction. Browser checks cover freeze/run, native grid results,
4096 full-range rates, Chinese/English pages and the 8192 boundary marker. No repeated fitting.
Read-only HTTP audit: six residual objectives match saved values with maximum absolute
difference zero (rtol 1e-10, atol 1e-8); 42 downloads byte-identical; native JSON arrays agree exactly.
Original study manifest/244 sources and old observation-task 198/199 sources unchanged.
Old workbench file identity retains 223 bindings; new platform has 233 bindings with identity
sha256:ccdb91702bbe40c64f9d8a866dbc67f5cdc76a7d29956c9e6bc48d3ec25571c5.
Each new task freezes 200 sources; comparison manifest binds 269 inputs and report/image outputs.

总体进度：模拟与仪器链路、冻结数据、研究反演、独立无真值观测任务、页面操作和三仪器
结果对照已连通；本步完成多仪器适配，不新增物理机制或作诊断精度验收。
Evidence: `reports/m1_multi_observation_evidence_20261004_v0.1.0/platform-integrity-audit.json`;
[中文多仪器任务、原生图和数值对照](m1/m1_multi_observation_workbench.zh.md) /
[English multi-instrument tasks, native figures and numerical comparison](m1/m1_multi_observation_workbench.en.md).

Next: read-only local sensitivity / identifiability analysis from saved fast-forward bases, including
the bounded response-tilt direction; no new CPU study, no repeated optimizer and no truth tuning.
下一步：利用保存的快速前向基底构建局部灵敏度矩阵，分析参数方向之间的混淆，
重点解释窄波段响应倾斜触边及温度近边界现象，不重复已有拟合。

## M1 observation task workbench / M1 原生观测反演任务工作台

新增独立本机页面，将观测包登记、零计算冻结提交、后台执行一次、状态查询和原生结果／
下载接通。页面只接受配置白名单别名，保留 SI 边界、触边／固定值、初值记录、输入状态
及失败槽位；不改旧模拟／结果服务或物理内核。目的：让独立观测反演接口可直接操作。

Actual browser submission/execution completed for resolution-2048 validation observation 79,
task web-bc8bddb93c9b72ae181c. Frozen submission had zero CPU/optimizer/noise counts; only the
explicit run action started work. New execution took 294.689 s: 2048 native pixels, 683 fitting
pixels, two arms, six successful optimizer attempts, ten full-CPU propagations (four basis corners
plus six declared probes), zero new noise draws. Admission passed before optimization, maximum
signal relative L2 1.31707e-5 / active maximum relative difference 1.48753e-4 against 1e-3/7e-3.

新观测两组均收敛、未触边、无超阈值初值分歧；联合／固定方案 χ² 为 686.4045994624612／
749.7044674233898，激发温度估计 17605.8513／17104.5515 K。未读取真值或计算参数真值
误差；更低 χ² 及收敛不等于准确。旧第 17 号触边结果仅只读展示，没有重复拟合。

Eight new platform tests and ten task regressions passed (18 distinct Python tests); frontend
checkpoint-recovery/genuine-error-preservation checks, scoped Ruff/strict Mypy and JS syntax pass.
Actual UI checks cover registration, freeze/run, restart persistence, both languages, full/fit range,
counts/rates, quality/parameters, histories/starts and CSV download. A transient checkpoint warning
was repaired in frontend handling only; restarting the service did not rerun or modify the frozen task.
Read-only HTTP audit: four residual objectives match saved values with zero maximum absolute
difference; 28 artifact downloads byte-identical, native input/edge/mask/prediction arrays identical.
New task replay passed with CPU/optimizer forbidden. Original 244 study sources, old task 198
sources and legacy browser 271-file identity unchanged. New task binds 199 sources; final platform
pins 223 files with identity sha256:28542dc35923f4347acfd83a1817d2bcbb71643d4431b583cbfda239bb362864.

手段：本机／同源／capability 限制、严格白名单请求、独立工作区、持久执行标记、共享
独占 lease、原子检查点、原生阶梯图和带掩码残差。总体进度：模拟、数据保全、研究反演、
结果浏览与独立观测任务页面已连通；本步是平台操作闭环，不作新的诊断精度验收。
Evidence: `reports/m1_observation_workbench_evidence_20261004_v0.1.0/platform-integrity-audit.json`;
[中文观测任务工作台及实际页面](m1/m1_observation_workbench.zh.md) /
[English observation workbench and actual page](m1/m1_observation_workbench.en.md).

Next: register multi-instrument observation packets and matching presets for the existing
4096-pixel/full-band and 8192-pixel/narrow-band models, sharing the same task/result workflow.
下一步：接入另两种仪器的观测包与匹配预设，检查仪器隔离和原生网格对应；继续复用
物理内核，不在已查看观测上循环筛初值或扩大边界。

## M1 truth-free observation task / M1 无真值原生观测反演任务

新增与模拟真值解耦的 Python／命令行任务接口：六类原生观测数组、严格仪器／物理请求、
零计算冻结提交、独占执行一次、状态查询、失败保全与只读回放。复用现有 SI 正演与有界
带掩码 WLS 内核，不改旧科学代码或冻结研究。导出适配器不访问真值、CPU 期望观测谱或
旧预测；真值评价留在独立层。目的：让反演接收观测，而不是依赖带标签研究脚本。

Actual export/submission/run completed for resolution-2048 global slot 17, frozen validation split:
one observation, 2048 native pixels, 683 fitting pixels, two arms and six successful optimizer attempts.
Duration 249.737 s; ten new full-CPU propagations (four continuum corners plus six declared-start
probes), zero new noise draws. All six admission checks passed before optimization, maximum
signal relative L2 1.31707e-5 and active maximum relative difference 1.48753e-4 against 1e-3/7e-3.
Probes and starts use declared bounds, not observation targets; no target-error scoring.

任务状态 completed，但两组质量状态均为 boundary_limited：激发温度约 20888.13 K，
触及声明上界；联合／固定方案数据 χ² 为 692.1943224819545／702.1887287281829，
初值解没有超阈值分歧。没有调大边界、筛初值或重复拟合。更低残差不证明参数更准，
更不能把激发温度说成电子温度；触边记录和完整优化日志均保存。

Ten new interface tests plus nineteen inherited SI/physical-kernel regressions passed: 29 distinct
targeted tests. Scoped Ruff/strict Mypy pass. Actual read-only replay passed with CPU propagation
and optimization explicitly forbidden. Task pins 198 sources and 15 outputs; result manifest
sha256:81bed4523586df94df8e68c75ad854d865f76b778ec96093e6e79e0862d6ad6a.
Original recovery manifest and all 244 sources unchanged; old browser identity retains 271 bindings.
No whole-repository, release-wheel, continuous-domain or parameter-accuracy acceptance claim.

总体进度：模拟→原生观测→统计／物理研究→结果浏览已连通；本步将观测反演拆为独立
任务，接通观测包→冻结请求→CPU 入场→拟合→结果。手段：严格六数组契约、SI 参数、
来源哈希、先入场后优化、逐槽位检查点、全状态保存；图和说明已同步中英文。
Evidence: `reports/m1_observation_task_20261004_v0.1.0`;
[中文观测任务说明与实际拟合](m1/m1_observation_task.zh.md) /
[English observation-task guide and actual fit](m1/m1_observation_task.en.md).

Next: connect registration, frozen submission, state inspection and new-task native fit/quality
records to a separate platform page, without editing the frozen legacy result browser.
下一步：独立平台页面接入观测包登记、冻结提交、执行状态和新任务结果；继续复用当前
物理内核，不在已查看的小批观测上循环调参。

## M1 native recovery browser / M1 原生物理恢复结果浏览与导出

新增独立的本机只读入口，展示三种仪器的原生观测、两种保存预测、带掩码加权残差、
SI 参数／声明边界、触边／初值分歧与多初值日志；冻结开发指标和图表同页可查。
不改模拟工作台、旧数据浏览器、科学内核或冻结产物，不新增正演、优化或噪声抽样。
默认筛选请求拟合，全部 132 观测槽位／264 方案槽位始终保留；未拟合曲线为空，不补零。
全域预测与实际拟合域分开，原生边界阶梯图不插值，计数率只除一次曝光。

Actual display/export audit passed: all 132 global/profile mappings, 18 residual objectives with
maximum absolute saved/displayed chi² difference zero under inherited rtol=1e-10/atol=1e-8,
nine requested native CSVs with round-trip-identical counts/edges, 1584 SI parameter rows,
and 20 byte-identical original downloads. Original recovery manifest remains
sha256:a48b66ae3fa5fe6afc9fe07b262abfbc081668c3b842a027f85c4013e60ee83b;
all 244 original sources unchanged. Viewer pins 271 files, loopback/same-origin/allowlist only,
with no write routes and 409 on binding drift. No fitting, new CPU propagation or noise draws.

实际浏览器验收完成三仪器切换，拟合像素显示 8192／683／1365，全域／局部谱、计数／
计数率、索引 115 双臂背景幅度下界、未拟合槽位、中英文、分仪器指标、初值展开和
CSV 下载。下载文件与服务输出字节一致，页面检查无 console error。8 项新增测试、
新增 Python 的 Ruff／严格 Mypy 通过；未宣称全仓库或发布 wheel 验收。

目的：把物理恢复从报告变成可操作的结果界面。手段：冻结结果只读加载、来源哈希复查、
原生阶梯谱图、掩码残差、显式 SI／固定值／状态与白名单导出。总体进度：模拟→原生
数据保全→双支特征→分组统计对照→有界物理恢复→浏览／导出已连通；物理精度结论
沿用上一阶段，不把展示完成解释成六目标诊断可靠性改善。

Evidence: `reports/m1_native_recovery_browser_20261004_v0.1.0/display-export-audit.json`;
[中文结果浏览／导出说明](m1/m1_native_recovery_browser.zh.md) /
[English browser/export guide](m1/m1_native_recovery_browser.en.md).

Next: a truth-independent native-observation recovery task interface. Accept counts, stored sigma,
mask, exposure and instrument configuration; keep simulated targets in an independent evaluation
layer. First use saved simulated observations for task/result flow, without retuning this test cohort.
下一步：不依赖模拟真值的观测反演任务接口，先用保存模拟观测接通任务与结果流；
保留后续观测适配入口，不继续在已查看测试组上筛初值、调边界或重复拟合。

## M1 bounded native recovery / M1 多仪器原生计数有界物理恢复

Added one SI/data/provenance adapter reusing unchanged affine pre-ILSF line, bilinear continuum,
bounded WLS and multistart kernels. Public parameters/optimization temperature in K; only the
legacy atomic API boundary converts to eV. Instrument identities, exposure and masks explicit.
Fixed 650–950 nm native-pixel geometry, shared-design parameter support, three declared bound-
fraction starts, no truth or Ridge initialization; joint-six/fixed-four shape ablation, no response prior.

Actual execution completed in 298.333 s after input loading. Twelve new unit-continuum CPU corner
propagations, no new noisy spectra/draws. All 63 saved-condition CPU comparisons passed before
optimization; 21 per instrument. Geometry pixels narrow/resolution/sampling 8192/683/1365;
maximum signal relative L2 differences 1.93123e-4/1.34827e-5/7.93070e-5 and active maxima
1.80108e-3/1.99894e-4/8.89535e-4 satisfy inherited 1e-3/7e-3. Checks cover saved conditions,
not the continuous domain, plasma truth or identifiability.

All nine frozen eligible test observations (three groups) executed in two arms: 18 fits/54 starts,
all attempts successful. Each arm has eight converged and one background-amplitude lower-bound
solution at slot 115/narrow-8192; no excessive start separation. All 264 arm-slot records remain:
16 converged, two boundary-limited, 114 not selected, 132 noise-off exclusions. Failed/unadmitted
paths preserve statuses; no failure deletion for aggregate scoring or retry over frozen outputs.

Aggregate test scores joint/fixed 0.402848/0.335051 versus combined metadata Ridge 0.680753 and
train mean 0.690701. Joint excitation-T RMSE 1288.12 K versus Ridge 4229.16 K, but train mean
1169.21 K remains lower; joint intrinsic-sigma RMSE 2.64358 pm versus Ridge 2.97970 pm.
Fixed T/sigma 1044.37 K/2.55255 pm, but last two targets are fixed constants, not recovered.
Joint lowers data chi² in all pairs yet has worse aggregate parameter error than fixed shapes;
response tilt and background remain limitations. Native pixels retain more information and use
declared support/stored-sigma conditional WLS, so comparisons are not purely algorithmic.
Three viewed groups remain development, not blind/experimental or unseen-instrument validation.

23 distinct targeted tests passed (seven SI/numerical boundaries, four file workflows, twelve
unchanged physical/numerical joint-kernel regressions). Scoped Ruff/strict Mypy pass. Actual
saved native/basis/admission/attempt-objective/estimate/status/prediction/metric/bilingual replay
passed without CPU propagation or optimization. Two figures generated and inspected; all 244
source bindings unchanged, including the old six models and feature/native artifacts.
No whole-repository, release-wheel, new third-party rights or posterior coverage claim.
Evidence: `reports/m1_native_recovery_20261004_v0.1.0`;
[中文有界物理恢复与图表](m1/m1_native_recovery.zh.md) /
[English bounded native recovery](m1/m1_native_recovery.en.md).

已完成原生计数物理恢复接入和实际小批执行，不新增物理机制、不改旧观测；9 条观测的
两臂与 54 次初值优化均保存，触边与分歧独立显示。目的：把谱线比值、仪器分辨率和
背景关系放回观测空间约束；手段：SI 门面、CPU 先核对、固定域与初值、带掩码有界
WLS、固定形状消融、全槽位与只读回放。总体进度：多仪器模拟→双支特征→统计对照→
有界物理恢复已闭环；温度大幅优于当前回归，但不是六参数可靠诊断结论。

Next: connect these frozen physical results to existing platform browsing/export, with native
observed/fitted curves, residuals, SI parameters and boundary/start-disagreement flags. Keep an
observation adapter for later experimental input, not truth initialization or test-based retuning.
下一步：接入现有平台的物理恢复浏览／导出，展示曲线、参数、残差与质量状态；保留
可替换观测与仪器接口，不在当前小批测试上继续筛初值、调边界或重复拟合。

## M1 paired feature prediction / M1 三输入分组预测对照

Added a separate paired input ablation on the frozen native local-feature dataset, reusing the
unchanged group-balanced CPU Ridge solver. Common-only/local-only/combined observed signed rates
have 30/60/90 coordinates; with/without nominal instrument interactions yield six models. All arms
use the same 132 slots, 66 eligible rows, 21 physical groups, frozen 15/3/3 groups and 48/9/9 rows.
Joint 90D conditional covariance and cross blocks retained, not inverse-covariance likelihood weights.
Expected spectra, partial diagnostics and fractional-edge arrays are not model inputs.

Actual 36 pre-fixed candidate fits completed, zero failed; all six selected models saved before
test evaluation, no train+validation refit or clipping. All 792 model-slot records retained;
66 eligible finite/range-physical predictions per model. Maximum normal-equation relative residual
3.46960e-15 against 1e-10; no new physical CPU propagation, noise draws or optimizer recovery.
Train-only group-balanced transforms and separate frozen split prediction batches replayed exactly.
Old common models reproduced byte-identical NPZ hashes; batch-shape normalized prediction deltas
1.86058e-15/6.73504e-16 satisfy recorded 1e-10. Old source/baseline artifacts remain unchanged.

Test aggregate scores (no metadata / metadata): common 0.763812/0.735589,
local 0.734971/0.693140, combined 0.677660/0.680753, train mean 0.690701.
Combined metadata intrinsic-sigma RMSE 2.97970 pm versus common metadata 5.69311 pm; temperature
4229.16 K versus 3788.10 K, still worse than train mean 1169.21 K. No claim all targets improve.
Response tilt remains worse than mean in every model. Combined metadata 455 coordinates/48 train
rows nearly interpolate train (score 0.000879), without eliminating validation/test error.
Three viewed test groups remain development, not final blind or unseen-instrument evaluation.

26 distinct targeted tests passed (11 new input/workflow/failure/figure-order checks, 15 grouped
numerical regressions), scoped Ruff and strict Mypy passed. During fixture development source hash
protection rejected concurrent editing; code fixed before actual execution. Actual saved-input/model/
status/metric replay passed without fitting. Three figures generated and inspected; 212 source
bindings unchanged. No full-repository, release-wheel or third-party rights approval claim.
Evidence: `reports/m1_feature_comparison_20261004_v0.1.0`;
[中文三输入对照与误差图](m1/m1_feature_comparison.zh.md) /
[English paired input comparison](m1/m1_feature_comparison.en.md).

三种观察输入现已接入相同训练／验证／测试机制，六模型已实际冻结运行，不是继续只做接口。
组合输入综合误差略胜训练均值，局部信息改善部分线宽预测，温度和响应倾斜仍明显不足。
目的：分清宽波段背景信息与局部线形信息的贡献；手段：组等权、训练组变换、同候选列表、
元数据消融、全状态与交叉协方差保留、模型先冻结再测试。总体进度：多仪器光谱→双支
特征→六模型目标级证据已闭环，中英说明与简明日志同步。不把数值残差小称为物理准确。

Next: implement the bounded physical-recovery adapter for these saved multi-instrument observations,
reusing existing CPU forward/fitting APIs with explicit instrument/exposure/masks and SI bounds.
Do not use truth initialization or current test results for retuning; enable acceleration only after
native CPU agreement at a recorded tolerance; retain boundary/failure/multi-start states.
下一步：接入这批观测的有界物理恢复接口，复用既有实现，不重写模型；接口完成后执行
预设小批恢复并逐目标比较，不继续扩充当前回归模型或根据测试结果调窗／调参。

## M1 native local-line features / M1 原生局部谱线特征与交叉协方差

Added one separate native-pixel feature interface using the twelve bound source-model lines.
Fixed nominal windows use h=max(2 ILSF FWHM, 2 max pixel width), quarter-h core and 2–3h sidebands;
no truth or prediction errors enter geometry. Primary centre-membership integrates whole pixels
with actual support saved; separate fractional-uniform edge ablation does not create subpixel
resolution. Five signed linear detector-rate features per line retain local affine-sideband
contrasts and centre-weighted first/second quantities, not intrinsic width or true line radiance.

Actual two-batch export completed: 132×60 local values, 132×60×60 conditional covariance and
132×30×60 common-local cross blocks. All 132 rows complete, 66 eligible; 21 physical groups and
15/3/3 frozen group splits, 48/9/9 eligible rows unchanged; three duplicate noise-off slots retained.
Each instrument has 44 slots/22 eligible. No new forward propagation, draws, physical recovery
or model training; previous two baseline artifacts and source hashes remain unchanged.

Native window half-widths 0.200000/0.878906/0.439453 nm for narrow-8192/resolution-2048/sampling-4096.
Main/core pixels 11/(2–3), 4/1 and 4/1. Sampling-4096 has four sideband-contaminated selected-line
centres, explicitly retained. Zero neighbour-centre count is not absence of wings. Eligible-row
maximum common-local absolute correlations 0.841873/0.889033/0.898844 show dependence; joint 90D
conditional covariance minimum relative eigenvalues 3.67859e-4/1.05295e-5/7.09600e-5 satisfy the
recorded 1e-12 PSD tolerance, not target-identifiability approval. Negative features remain signed.

Saved feature replay passed exactly. Original export display used full-spectrum vertical extrema;
separate local-only cropped-native display fixes readability without changing frozen data/code.
All-slot heatmap and local display executed and inspected. Dataset binds 178 sources, display
report 191, all hashes unchanged. 41 distinct targeted tests passed (17 numerical, seven file
workflow/switch, two display, 15 existing grouped-module regressions); scoped Ruff/strict Mypy
pass. No whole-repository test, release-wheel or new external physical-source claim.
Evidence: `reports/m1_native_local_lines_20261004_v0.1.0` and
`reports/m1_native_local_line_figures_20261004_v0.1.0`;
[中文局部特征与图表](m1/m1_native_local_lines.zh.md) /
[English local features and figures](m1/m1_native_local_lines.en.md).

新增原生局部积分、线核与像素中心形状特征，窗口与侧带只依赖已绑定谱线、名义仪器和原像素，
主模式使用完整像素，比例拆分仅作消融。实际保留全部 132 行、60 项特征与两类协方差块，
资格／物理组／预划分不变；四条邻线侧带记录及负特征保留，不把局部量称为本征线宽。
目的：补充宽波段汇总未保留的局部观测信息；手段：固定线性算子、侧带模板、掩码依赖、
完整条件及交叉协方差、保存数组回放和局部图表。总体进度：共同／局部两支输入已可用，
旧回归基线保持冻结，本步未训练或宣称预测精度提升。中英说明与简明日志同步。

Next: group-balanced common-only/local-only/combined prediction comparisons with train-only
statistics and pre-fixed candidate/target metrics, using frozen earlier baselines as references.
Already viewed partitions remain development; do not present them as a newly unseen final test.
下一步：接入共同波段／局部／组合三种输入的分组预测对照，预固定候选和逐目标指标，
统计只学训练组；检验温度与本征标准差是否改善，不继续调宽波段旧模型。

## M1 common-band grouped regression / M1 多仪器共同波段分组回归基线

Added a separate CPU group-balanced Ridge baseline on the two saved feature datasets. Logical
concatenation preserves all 132 slots, covariance, duplicates and statuses: 66 eligible noisy
rows and 21 physical groups, frozen train/validation/test 15/3/3 groups and 48/9/9 rows. Each group
has equal total weight, including the repeated reference. Signed asinh rates, log exposure,
nominal metadata and target/interaction scales are fitted only on train. No covariance inversion,
imputation, output clipping, true-tilt input or physical-kernel change.

Actual twelve pre-fixed candidate fits completed, zero failed. Bands-only (31 features, α=0.01)
and metadata-aware (155 features, α=0.1) models were frozen before test; no train+validation refit.
All 264 model-slot status records retained, 66 eligible predictions per model finite and physical.
Normal-equation residuals 1.08343e-15/8.21471e-16 against 1e-10. New forward/draw counts zero.
Test mean six-target train-scale NRMSE scores: train mean 0.690701, bands-only 0.763812,
metadata-aware 0.735589. Density/background improve, but overall learning does not beat train
mean; temperature/width/response remain weak. Three test groups are development, not an unseen
instrument or experimental generalization benchmark. Two actual figures generated and inspected.

Original exact selected-validation comparison failed on batch-shape roundoff (9 vs 66 rows):
temperature MAE delta 4.55e-13 K, R² delta 3.55e-15. Frozen runner/core/model/outputs unchanged.
Separate read-only replay retains that legacy failure, exact original selection-batch metrics,
all original integrity checks and following bilingual report checks; rejects any unrelated error.
Max normalized prediction delta 1.86058e-15 and scaled metric delta 2.32572e-16 pass the already
fixed 1e-10 tolerance. Baseline binds 178 source files; separate replay binds 194. No retraining.

31 distinct targeted tests passed (15 numerical/assembly, five file workflow, eight legacy
regressions, three compatibility). Scoped Ruff and strict Mypy passed; no whole-repository or
release-wheel claim. Bilingual guides and concise logs synchronized.
Evidence: `reports/m1_common_band_baseline_20261004_v0.1.0` and
`reports/m1_common_band_baseline_replay_20261004_v0.1.0`;
[中文分组基线与误差图](m1/m1_common_band_baseline.zh.md) /
[English grouped baseline and figures](m1/m1_common_band_baseline.en.md).

新旧共同特征现已接入分组回归，保留全部槽位及重复关系；统计只从训练组学习，
两模式各六候选由验证组选参，冻结后评价测试，不回并验证组训练。
实际保留两模型和 264 条状态记录；柱密度与背景幅度优于均值，六目标综合误差未胜过
训练均值，温度／线宽等不足如实保留。原精确比较的批次舍入失败和独立兼容回放通过同时记录。
目的：建立可回放的预测对照并识别输入短板；手段：组等权、训练组变换、Ridge、名义仪器
交互消融、冻结模型及逐目标误差图。总体进度：多仪器光谱→共同特征→分组预测对照已跑通。

Next: a separate native local-line feature interface, with predefined windows/sidebands from
bound line locations and nominal metadata, masks/support/failures preserved and no target truth
as input; compare per target against these frozen baselines. Already viewed partitions remain
development, not a new final unseen test. Do not retune this baseline on current test results.
下一步：增加原生局部谱线积分、背景对照与线形特征，保留掩码／支持／失败；从已绑定
谱线和名义仪器信息预定义窗口，不借用真值。逐目标与本步冻结基线比较，不继续调当前模型。

## M1 shared-condition expansion / M1 多仪器共享联合工况扩充

Added sixteen fresh Sobol joint points plus the unchanged reference in the same seven-column
SI design domain. A pre-CPU admission checks exact source-context groups, only-reference overlap,
unchanged instruments/ranges and compatible frozen splits; mutable states are copied, not pinned
live as queued. Original physical kernels, jobs, configs and completed batches remain unchanged.

Actual new CPU batch completed in 1457.41 s: 51 case evaluations, 51 noisy draws and 102 saved
observations across three native grids (34×4096, 34×2048, 34×8192). All 51 cases ready, all slots
sampled, zero failed/saturated pixels, all six targets variable. Maximum coarse/fine relative L2
differences 2.34365e-4/3.98706e-5/5.75613e-4 against the unchanged 1e-3 tolerance. New groups
13 train/2 validation/2 test; reference remains train. Two separate inventories sum to 132 slots,
66 eligible noisy rows and 21 distinct physical groups with 15/3/3 splits, not a merged dataset
or a generalization benchmark. Three repeated noise-off reference slots remain retained.

Exported actual 102×30 common-band features and 102×30×30 conditional covariance; all 102 rows
complete, 51 eligible. Maximum independent native-crop conservation difference 6.34e-16 against
1e-12. Whole-pixel support ablation maxima 3.3232%/12.9128%/0.3919%; these are not physical
accuracy estimates. Fixed reference expected/noise-off spectra match old arrays exactly in all
three instruments. Four saved-array figures executed and visually inspected; source hashes
unchanged (92 feature bindings, 168 report bindings). Reporting/export add no forward/draws/fits.

17 distinct targeted tests passed (nine admission, eight completion/coverage/reference tests).
Scoped Ruff passes for completion and tests; frozen admission has one explicitly recorded E501
line-width waiver, other Ruff rules pass. Strict two-workflow Mypy uses MYPYPATH=src and explicit
package bases. No whole-repository test, release wheel, new physical source or training claim.
Bilingual guides and concise logs updated.
Evidence: `reports/pre_experiment_ar_i_m1_shared_instrument_expansion_v0.1.0`,
`reports/m1_shared_expansion_admission_20261004_v0.1.0`,
`reports/m1_common_band_expansion_20261004_v0.1.0` and
`reports/m1_shared_expansion_20261004_v0.1.0`;
[中文扩充说明与图表](m1/m1_shared_expansion.zh.md) /
[English expansion guide and figures](m1/m1_shared_expansion.en.md).

在既定范围内新增 16 个不重复联合工况并保留参考，计算前冻结真值、物理分组和划分，
三仪器分别运行原有 CPU 正演；全部计划槽位保留，旧数据不覆盖。

实际新增 51 个工况评估、102 条光谱、51 个含噪声实现和 102×30 特征；全部工况通过
预定数值 QC，无失败或饱和，17 项不同定向测试通过。新旧两批清单累计 21 个物理组、
132 条观测，不能把后者当作物理工况数。四类图表、中英说明和简明日志已同步。
目的：增加多仪器分支的联合参数覆盖，为分组建模提供输入；手段：新种子 Sobol 设计、
跨批重合入场检查、原生 CPU 正演、共同波段与协方差导出、保存数组绘图。
总体进度：扩大共享工况→三仪器光谱→原生数据→共同特征已跑通，本步不训练或拟合。

Next: instrument-aware grouped regression and prediction comparisons, with train-only transforms,
explicit reference-group weighting, frozen metrics and separate native local-shape assessment.
下一步：接入带仪器元数据的分组回归与预测对照，预先固定目标和指标；统计与变换只从
训练组学习，显式处理参考组权重，保留局部原生线形以单独评价线宽等目标。

## M1 common-band feature interface / M1 跨仪器共同波段特征与协方差

Added a separate native integrated-count projection into shared SI band edges with exposure
normalization, full conditional covariance and whole-pixel boundary ablation. Fractional
edges explicitly assume uniform count density within a pixel; incomplete support remains
NaN with status/mask, not zero-imputed. Preserves all original slots, truth, groups and frozen
splits; does not homogenize response/ILSF or recover subpixel resolution.

Actual saved batch exported as 30×30 features and 30×30×30 covariance, 30 complete rows,
15 eligible noisy rows and unchanged five physical groups. The 650–950 nm geometry has
30 disjoint 10 nm bands. Maximum independent native-crop conservation difference 5.66e-16
against a predeclared 1e-12 tolerance. Whole-pixel versus fractional maximum expected-band
differences 3.3209%/13.0507%/0.3912% for 4096/2048/narrow8192 respectively; these are support
ablation differences, not physical calibration errors. Maximum off-diagonal correlations
0.007287/0.025250/0.001307. Same tilt fraction remains instrument-endpoint relative, so
cross-instrument features need not match exactly.

39 distinct targeted tests passed: 38 combined numerical/export/shared-design tests plus
one new saved-feature figure test. Scoped Ruff including CLI and strict three-file Mypy
passed. Actual feature replay and three figures executed, visually inspected, with 92 input
bindings and 102 figure bindings unchanged. No new forward evaluations, noise draws, fits,
training, physical data, original source changes or release-wheel claim. Bilingual guides/
logs updated; all rows remain development with a separate inherited frozen split map.
Evidence: `reports/m1_common_band_dataset_20261004_v0.1.0` and
`reports/m1_common_band_features_20261004_v0.1.0`;
[中文接口与图表](m1/m1_common_band_features.zh.md) /
[English interface and figures](m1/m1_common_band_features.en.md).

新增原生像素到共同波段的计数率与协方差接口，显式记录像素内近似、掩码和支持区间，
另存完整像素消融。观测、真值与分组继承原批次，不覆盖原始像素谱。

实际生成 30×30 特征和 30×30×30 条件协方差，保留全部 30 条观测与 15 条含噪声资格行；
39 项不同的定向测试通过。总计数守恒达到浮点精度；边界消融最大单波段差 13.05%，
显示支持选择需明确，不能当作实验误差。三类图表与中英说明、日志同步。
目的：让多仪器数据有统一且可追溯的建模输入；手段：重叠矩阵、曝光换算、协方差传播、
严格缺失规则、来源绑定导出与保存数组对照。总体进度：共享工况→多仪器正演→原生数据
→共同波段特征已连通；还需扩大独立物理工况并接入含仪器元数据的分组基线。

Next: expand independent shared joint conditions and introduce instrument-aware grouped
baselines; retain local native line-shape information for six-target identifiability checks.
下一步：扩充独立共享联合工况，并接入带仪器元数据的分组基线；六参数评价保留局部
原生线形信息，不预设 10 nm 汇总足以单独识别全部参数。

## M1 shared-condition native-instrument batch / M1 多仪器共享工况联合模拟

Added a separate coordinator that freezes a six-target/exposure SI Sobol table, exact
source-context physical groups and splits before CPU execution. Three instrument profiles
reuse the existing run-once jobs with order-independent profile noise seeds; native export
retains every noise-off/noisy/failed slot. Partition assignments are separate from the
unchanged development dataset contract. No physical kernels or historical snapshots edited.

Actual batch completed in 446.58 s: four joint points plus one fixed reference across three
profiles, 15 case evaluations, 15 noisy draws and 30 sampled observations. Arrays are
10×4096, 10×2048 and 10×8192; 15 eligible noisy rows, five physical groups, no constant
targets. All 15 cases ready; profile maximum coarse/fine relative L2 errors 2.34703e-4,
4.01329e-5 and 5.73725e-4, below the predeclared 1e-3 tolerance. Splits frozen as three
train groups (including reference), one validation and one test; evaluation_ready remains
false. No fits/training or new external physical inputs. This small batch is not a benchmark.

Added saved-array coverage, native-spectrum and numerical-QC figures, inspected visually;
plotting adds no propagation/draws and leaves 90 deduplicated bindings unchanged. Plan
terminal inventory has 60 files. 63 distinct targeted tests passed (62 combined + one new
figure test); scoped Ruff including CLI and strict new module/workflow Mypy passed. Tests
use labelled algebraic fixtures, separately from the actual CPU batch; no full-repository or
release-wheel claim. Bilingual logs/guides updated.
Evidence: `reports/pre_experiment_ar_i_m1_shared_instrument_design_v0.1.0` and
`reports/m1_shared_instrument_design_20261004_v0.1.0`;
[中文说明与图表](m1/m1_shared_instrument_design.zh.md) /
[English guide and figures](m1/m1_shared_instrument_design.en.md).

新增先冻结共享真值再运行多仪器的批次接口，物理组与划分不依赖计算结果，噪声根种子
按仪器区分。全部计划槽位保留，旧模型、旧数据和物理核不修改。

实际新增 15 次工况评估、30 条观测，三种仪器各有五个工况，六目标均有变化；全部工况
通过预定数值 QC。63 项不同的定向测试通过，中英说明、三类图表与简明执行日志同步。
目的：补足多仪器分支的联合参数覆盖，形成可比较的模拟真值；手段：SI Sobol 设计、
冻结分组、原 CPU 正演、独立原生网格导出与保存数组绘图。
总体进度：多仪器模拟已从曝光／少量物理组对照推进到六参数联合批次，数据链路与图表
已落地；跨仪器特征、扩大独立工况覆盖与分组基线是接下来的主体工作，不以小批次就绪
代替可靠泛化评价。

Next: common-band cross-instrument feature interface, preserving native reference arrays;
then expand independent conditions and evaluate grouped within-/cross-instrument baselines.
下一步：建立跨仪器共同波段特征接口，保留原生数组作对照；随后扩充独立物理工况，
为仪器内／跨仪器分组基线准备更充分的数据。

## M1 read-only native-instrument dataset browser / M1 多仪器数据集只读浏览与下载

Added a separate loopback browser for explicitly registered saved native-grid datasets, with
spectra, SI configured truth, exposure, eligibility, duplicates, provenance and allowlisted
downloads. Keeps the original workbench, forward kernels, jobs, scans, datasets and models
unchanged. Pins files at startup and rejects drift on HTTP reads, including cached-array
responses. No new propagation, noise draws, fits, training or external physical data.

Actual service runs on 127.0.0.1:8770 with 97 pinned files. Chinese/English pages, all three
profiles, eligible counts 3/3/5, local native steps, 2048-pixel rate mode and duplicate 19→13
were inspected in the browser. Independent HTTP projection audit matched every one of the
24 rows against saved arrays/labels/identities exactly; all eight downloaded responses match
saved hashes, sources unchanged. Audit has 98 source/workflow bindings; screenshot and UI
evidence are saved separately. Dataset remains development with three physical groups.

75 distinct targeted tests passed: 24 browser, 25 native dataset, 20 workbench and six code
package checks. Scoped Ruff, browser/audit Mypy and JS syntax passed; package-helper local
typing checked with missing setuptools import-untyped stubs explicitly excluded. Registered
failure/null slots, path/Origin/write guards, source/config/output drift and exact downloads
are covered by software fixtures, not physical calibration evidence. New resources are in
package-data and explicit package inventory, but no wheel rebuilt or full-repository claim.
Evidence: `reports/m1_instrument_browser_20261004_v0.1.0`;
[中文说明](m1/m1_instrument_browser.zh.md) / [English guide](m1/m1_instrument_browser.en.md).

新增独立的多仪器数据集只读浏览与下载入口，将保存光谱、SI 配置真值、曝光、资格、重复关系
和来源同页展示；保留原生像素，读取时发现文件变化即明确拒绝，不调用旧模型或重新模拟。

实际浏览了中英文页面、三种仪器、可用记录筛选和局部光谱；全部 24 条接口记录与保存数组／
标签精确一致，8 个下载文件哈希一致。75 项不同的定向测试通过，保存实际截图和独立审计清单。
目的：使模拟数据可直接检查与取用；手段：显式注册、固定哈希、独立只读服务与原生像素绘图。
总体进度：模拟执行、结果保存、扫描分析、数据导出及浏览下载已连通，后续重点转向参数覆盖与
跨仪器建模；本步不增加工况，不以页面完成替代物理审核或泛化评价。

Next: shared six-parameter condition design across instruments, frozen grouping before
generation and a bounded actual batch for broader parameter coverage; keep native grids.
下一步：增加多仪器共享工况设计接口，生成前冻结六参数工况表和分组策略，再执行规模可控的
实际多参数模拟，为后续跨仪器特征适配与基线准备覆盖更充分的数据。

## M1 native-instrument dataset contract and export / M1 多仪器原生网格数据接口与导出

Added a native-grid dataset contract and explicit saved-job export, retaining SI configured
truth, exposure, masks, all statuses, frozen provenance and cross-instrument physical groups.
Independent NPZ domains avoid implicit interpolation; duplicate realizations are marked, not
deleted. Failed jobs retain planned slots and NaN counts without trusting partial outputs.
Existing forward kernels, jobs, scans, old datasets and models remain unchanged. No new
external physical data, process, propagation, noise draws, fits or training.

Actual export of four step-79 completed jobs retains 12 cases and 24 sampled observations.
Domains: sampling-4096 6×4096 (3 eligible), resolution-2048 6×2048 (3 eligible), narrow-8192
12×8192 (5 eligible). There are 3 exact physical groups, 2 duplicates and 84 deduplicated
source bindings. Rows 18/19 duplicate 12/13 respectively. All rows are development and
evaluation_ready=false; five target columns are constant. Eleven eligible rows are interface
eligibility, not a six-target training result or independent evaluation set.

86 targeted tests passed: 25 new contract tests and 61 related instrument/scan/dataset/job
tests. Scoped Ruff and new-module Mypy passed. Actual CLI export/replay and Python all-slot/
eligible views executed read-only against saved arrays. Replay requires exact dtype, shapes,
values and NaN positions; source mutation and rehashed output tampering are rejected. Generic
instrument assumption and unknown-license/pending-human-review atomic states remain explicit.
No whole-repository validation, package rebuild or new model accuracy claim.
Evidence: `reports/m1_instrument_dataset_20261004_v0.1.0`;
[中文说明](m1/m1_instrument_dataset.zh.md) / [English guide](m1/m1_instrument_dataset.en.md).

新增原生网格数据合同与保存任务导出，保留 SI 配置真值、曝光、掩码、完整状态、来源与跨仪器
物理组；不同仪器独立保存，重复观测标记而不删除，失败任务保留计划槽位及 NaN 计数。

实际导出四个任务的 12 个工况、24 条观测，形成 4096／2048／8192 三个仪器域；
默认模型资格共 11 条，2 条重复全部保留，只有 3 组不同物理真值，全部标为开发数据。
86 项定向测试及实际 CLI 导出／复核、Python 读取通过。本步目的：使保存光谱成为有明确约定、
可追溯且不会混淆不同网格的数据输入；手段：独立数组域、精确来源分组、显式资格及只读投影复核。
总体进度：模拟执行、持久结果、多仪器扫描与数据层已经接通；尚未把少量同源观测作为泛化结论。

Next: separate read-only dataset browsing/download entry with per-instrument records, truth,
exposure and eligibility reasons; retain old-model isolation, then expand parameter coverage.
下一步：接入独立的数据集浏览／下载入口，按仪器显示样本、真值、曝光和资格原因；
之后再扩充参数覆盖与分组设计，不重跑这四个保存扫描。

## M1 instrument-bound preset scans and native windows / M1 多仪器扫描与原生像素窗口

Connected four one-factor presets to the three new instrument entries and added independently
saved native-pixel window diagnostics. Reuses unchanged CPU forward functions and the original
window-sum kernel; preserves original jobs/models/scan artifacts. Frozen preset, actual atomic
selection, instrument edges and source/output hashes are replayable. CSV columns are deterministic
across canonical JSON round trips and byte-written on Windows. No external physical data, new
physical process, interpolation, background subtraction, fitting or training.

Four actual UI jobs completed: sampling-4096 exposure web-42124517c0d79905b40b (66.50 s),
resolution-2048 exposure web-87fa64cb917dc0a5c697 (97.31 s), narrow-8192 exposure
web-d0e1840038c82cf1e307 (69.41 s), narrow-8192 column scale web-e78260577cd77b6495f4 (65.08 s).
Twelve new cases, 24 observations, 12 noisy draws; all cases ready, all observations sampled.
432 retained windows (144 ideal + 288 observed) are ready. Exposure-rate ratio error at most
4.44089e-16 against 1e-12 tolerance; maximum coarse/fine relative-L2 5.74066e-4 below 1e-3.
Window analysis/summary themselves added zero propagation/draws/fits.

At 751.4652 nm, complete-pixel windows select 4/2/25 pixels for the three instruments. Effective
bounds are 751.074218750–751.953125000 nm (4096/2048) versus
751.000976563–751.916503906 nm (narrow), not identical requested ±0.45 nm integration intervals.
Column factors 0.5/1.5 give total-window ratios 0.5586642/1.4413358 because continuum/dark stay
fixed, not an inference error. Figure/summary are saved with 21 bindings; readiness has nine
ready checks and 339 source bindings. Original six jobs and seven instrument jobs remain separately
inventoried. Both UI languages, namespace switching and actual diagnostic display were inspected.

133 targeted tests passed: 13 new scan/window, 14 profile and 106 related tests. Scoped Ruff,
three-module Mypy, report-workflow Mypy and JavaScript syntax checks passed. Four real sidecar
replays and one CLI replay executed read-only; synthetic fixtures are not physical data. New
instruments still do not borrow old models or invoke unadapted component/linewidth diagnostics.
The historical step-77 wheel was not rebuilt. No whole-repository or experimental-accuracy claim.
Evidence: `reports/m1_instrument_scans_20261004_v0.1.0`;
[中文说明](m1/m1_instrument_scans.zh.md) / [English guide](m1/m1_instrument_scans.en.md).

新增多仪器四轴预设扫描与独立原生像素窗口统计，复用既有正演和求和函数，保留实际像素边界、
同仪器基准比值、失败状态与来源，解决不同采样密度的窗口比较歧义。

实际完成四个页面扫描，生成 12 个工况、24 条观测与 12 次含噪抽样；432 个窗口槽位全部保留并可用。
曝光计数率不变性与粗细网格 QC 均通过记录门槛，保存四面板原生像素对照图、双语说明和独立清单。
133 项定向测试通过。总体进度：M1 的配置选择、模拟执行、结果管理和多仪器扫描分析已连通，
当前向可分组导出的模拟数据平台推进，不以此声明实验精度或全项目完成。

Next: instrument-organized simulation dataset contract/export with native coordinates, SI truth,
exposure/masks/statuses and source groups; do not repeat these saved scans or borrow old models.
下一步：实现按仪器分组的模拟数据接口与导出，明确不同网格约定及来源分组，再组织训练／评估划分。

## M1 selectable simulation-instrument profiles / M1 模拟仪器配置选择与独立任务

Added controlled instrument selection, a separately identified durable instrument-job backend,
per-profile URL/artifact namespaces and shared single-worker admission. Reuses unchanged CPU
atomic/continuum/ILSF/pixel/detector functions; no new atomic/calibration data or model training.
Original jobs, models, library and four-axis artifacts remain unchanged. New profiles cannot borrow
old models/library or invoke unadapted scan/components/width sidecars. Browser paths are never
arbitrary source inputs; language/download routes retain their instrument namespace.

Actual browser submissions: sampling-4096 web-cb6df3e78fe865ecf9cf (55.47 s), resolution-2048
web-11fc9ad8e87b469fb52b (77.48 s), narrow-8192 web-2ac684169f600228ac3f (51.79 s).
Six new cases, twelve saved observations and six fresh noisy draws; all cases ready and all
observation slots sampled. Original 8192/full-band reference was read, not rerun. Detector bands
are 200–1100 nm (4096/2048) and 650–950 nm (8192), with assumed ILSF 0.10/0.25/0.10 nm.
Coarse/fine relative-L2 maxima: 2.26093e-4 / 3.72623e-5 / 5.69676e-4, all below 1e-3.
8192-to-4096 adjacent-pixel sums, accounting for per-pixel dark once: relative-L2 1.78196e-16
against recorded 1e-10 tolerance. Exposure linearity max relative error at most 1.87718e-16
against 1e-12 tolerance. Zero fits, training or new physical processes.

Saved smoke summary has 17 bindings and a native-pixel count-rate-density comparison figure;
no interpolation or peak normalization. New readiness: nine ready checks, 338 bindings, six
original completed jobs plus three instrument jobs separately inventoried. Root launcher now
uses v0.1.1 entry/preparation configs; previous code-only wheel remains a historical step-77
snapshot, not a rebuilt current interface. English/Chinese UI routing, instrument switching,
actual submissions and detail rendering were inspected; a complete native screenshot is saved.

120 targeted tests passed (14 new profile tests + 106 related). Scoped Ruff, three-module Mypy
and JavaScript syntax checks passed. Software fixtures are explicitly synthetic, not atomic
evidence; actual three-profile runs supply the new physical/numerical evidence. Failed rows,
source drift, no-rerun claims, incompatible models and corrupt snapshots are tested separately.
Evidence: `reports/m1_instrument_profiles_20261004_v0.1.0`; bilingual guide:
[m1_instrument_profiles](m1/m1_instrument_profiles.zh.md).

新增模拟仪器配置选择与独立任务接口，复用既有 CPU 正演，按仪器隔离请求与结果，
保持原模型、旧结果库和历史科学快照不变。三种新仪器已通过页面实际运行，保留 6 个工况、
12 条观测和 6 次新含噪抽样；网格 QC、曝光线性与 8192→4096 像素求和关系均通过记录门槛。
120 项相关测试通过，其中 14 项为新增仪器接口测试；双语手册、实际光谱对照图、准备清单和
中文界面截图已保存。不引入新原子数据或标定，也不训练模型；新入口尚不借用旧模型。

Next: adapt one-factor scans and native-pixel line-window diagnostics to instrument jobs,
then form instrument-organized simulation datasets. Do not repeat the historical four-axis replay.
下一步：接通多仪器单参数扫描与谱线窗口统计，再按仪器域组织模拟数据集。

## M1 local simulation-preparation delivery / M1 本机模拟准备版交付封装

Added one-command local startup with read-only readiness/inventory checks, exact frozen service
identity and reuse of the existing workbench. It checks recorded files and nine UI resources,
not physical arrays, model predictions or new jobs. Empty Windows ports are detected by an
exclusive bind before bounded loopback GET; unverified listeners are never stopped. New reports
are exclusive, source-bound and outside scientific directories. Failed/corrupt historical jobs
remain visible without automatic resumption. No new propagation, draws, fits or physical data.

Actual final readiness: eight ready checks, 331 source bindings, six completed historical jobs,
six registered model instances and the existing four-axis comparison. Foreground startup from
another working directory and matching-service reuse both executed. Service identity matches
configuration, template and entry/UI hashes; no active CPU work was interrupted. Fixed a Windows
connect-timeout/empty-port misclassification discovered during actual startup; earlier evidence
retained. Existing core/scans/components/width and original atomic review states are unchanged.

Fixed package-data omission of the four-axis templates. Isolated code-only wheel actually built
with Python 3.12.14/setuptools 84.0.0/wheel 0.48.0, exact 173 package files (164 Python + 9 UI)
and five distribution metadata members. Final wheel hash f33c93bb…; no raw physical data, models,
environments, configurations or result arrays included. Offline --no-deps --target installation
with project Python 3.13.12 passed; CLI/resources loaded from the target, readiness and existing
service reuse succeeded. It still relies on installed third-party dependencies and original
absolute source paths, not a portable data release or full third-party/scientific release review.
Legacy license-metadata deprecation warning retained without changing rights declarations.

76 targeted tests passed (27 new + 49 related), scoped Ruff and core Mypy passed. Bilingual
quickstart covers startup, outputs, explicit future reproduction, failure management and existing
experimental interfaces; example generation/intake commands were not executed. Final evidence
under reports/m1_preparation_delivery_20261003_v0.1.2; earlier snapshots/installations retained.
Not a whole-suite, pristine-machine installation, physical-accuracy or public-service audit.
See [中文手册](m1/m1_preparation.zh.md) / [English guide](m1/m1_preparation.en.md).

新增本机模拟准备版交付入口，整合一条命令启动、只读准备检查、结果清单及中英手册，
补齐安装包的四轴页面资源，不重复正演、抽样或训练。

实际完成八项启动检查、前台启动与服务复用；代码 wheel 已构建并独立离线安装检查，
76 项定向测试通过。目的与手段：固定入口与来源身份，复用已保存成果，拒绝覆盖科学目录，
让项目从分散模块和报告收拢为可启动、可查看、可追溯的本机模拟准备版。
总体进度：M1 模拟执行、结果管理、四轴解释和本机交付入口已连通；本步不作正式发行批准。
下一步：接入模块化模拟仪器配置选择，使波段、像素数和分辨率可配置，
按仪器身份隔离结果及模型，扩大模拟使用能力，不继续重放同一批光谱。

## M1 saved four-axis scan comparison / M1 四轴保存扫描统一对照

Added a frozen comparison entry for saved exposure, excitation-temperature, column-scale and
intrinsic-width scans, sharing native spectral controls while separating total windows, saved
line components and native line peaks. Strict shared-context/source checks reject incompatible
references, instruments, pixels and line windows. No new propagation, noise draws, fits or
training; missing sidecars do not trigger computation. Original jobs remain independent.

Actually built the explicitly selected four jobs in 3.113 s: 12 ready cases, 24 preserved
observations and 432 ready window slots (144 ideal, 288 saved noisy), 8192 pixels per spectrum.
All four CPU-reference arrays are bit-identical; recorded tolerance rtol=1e-12, atol=1e-8 counts
is numerical, not physical accuracy. At 751.4652 nm, exposure rates agree; temperature total
ratios are 0.992622/1.006022, column totals 0.562737/1.437263 versus line components 0.5/1.5,
and width line-peak ratios 1.025229/0.936183 while window integrals remain fixed. Different
factor ranges do not rank sensitivity. Excitation temperature is not electron temperature.

Independent state, native JSON, CSV, PNG and bilingual HTML/MD preserve failures, zero-baseline
nulls, saturation state and optional-report status. 96 source bindings; manifest 21fb7abb…;
original atomic provenance and pending license/selection review retained, no new external data.
Read-only workbench endpoint and manifest-bounded files do not admit client paths or tasks.
118 targeted tests passed (16 new + 102 related), scoped Ruff/Mypy and JS syntax checks passed.
Actual workbench-link navigation, two line selections, counts/rates, detail/overview, bilingual
loading, lower-card tables and sampling warnings checked. Screenshots/scientific plot reviewed;
browser warning/error logs empty. Not a whole-suite, security or physical-accuracy audit.
See [中文说明](m1/m1_scan_comparison.zh.md) / [English guide](m1/m1_scan_comparison.en.md).

新增四轴保存扫描对照入口，共用原生像素控制并区分总窗口、谱线分量和峰值，
不重复正演、抽样或拟合；原任务、来源、失败与 QC 独立保留。

实际汇总 4 组扫描、12 工况、24 条原观测及 432 个窗口槽位，均为 ready；
四组基准逐像素相同，118 项定向测试通过。目的与手段：冻结同一基准和仪器，
用四张联动卡片解释各参数改变／固定的源项，避免将总窗口变化等同谱线变化。
总体进度：M1 模拟执行、保存、扫描、源分量和分辨响应通过统一入口形成可用链路。
下一步：模拟准备版交付封装，提供一键启动、结果目录清单、复现实例与实验数据接口说明；
复用冻结结果，不继续重复生成相同光谱。

## M1 width-scan resolution response / 本征线宽与仪器分辨响应

Added a pure-width scan report separating source integrated radiance, native line peak/sum
rates and nominal pre-pixel Gaussian width, with explicit instrument/pixel sampling warnings.
It reads frozen source-component arrays and original atomic inputs, without another CPU
spectral propagation, noise draw, fit or width inversion. Source drift is rejected before
freezing 56 bindings. Independent durable state, CSV, PNG and bilingual notes preserve
upstream/numerical/window failures and nulls; core, components and predictors are not rewritten.
The analytical ILSF-off path only ablates the budget. No new physical process or external data.

Actually submitted pure-width preset web-34825b1681877dfa5c2f in the Chinese UI, seed
202610036, one noisy replicate per case; sigma 0.020/0.015/0.030 nm, fixed exposure 0.1 s,
other parameters reference. CPU 92.822 s: three ready cases, six full 8192-pixel observations,
three draws, 108 ready scan-response windows, no saturation/failure. Maximum total-grid
relative L2 0.000427608126 < 0.001. Explicit components took 23.650 s: three ready cases,
36 ready windows, eight CPU component propagations, two exact background-grid pair reuses,
180001/360001 source grids. Maximum fine closure relative L2 1.2182195223e-15; line/continuum
grid maxima 0.000443239893 / 4.0821700092e-6 < 0.001. Numerical consistency, not physical accuracy.

Width report took 0.855 s, without propagation/draws/fits: three ready cases, 36 native windows
and 36 applicable budgets, all budgets retaining sampling warnings. Selected-source integral
0.00441001884925 W m^-2 sr^-1 stays fixed. Whole-detector line-rate ratios deviate from one
by at most 4.44e-16, window ratios by 9.10e-15. At 751.4652 nm (air, nine native pixels),
peak-pixel ratios 1/1.0252289/0.9361829 while window line rate remains 21747.6108334 counts/s.
Intrinsic sigma +50% lowers the native peak by 6.38%, not integrated emission. Assumed ILSF
FWHM 0.1 nm, local pixel width 0.109863 nm; nominal pre-pixel FWHM 0.110535/0.106055/0.122436 nm
spans 1.006118/0.965336/1.114443 pixels. Nominal width is not measured FWHM or a recovery result;
the two-pixel display guard is not an identifiability criterion.

New core/scan/components/width manifest hashes a649827b… / ae2c3bc0… / 1c13e9f2… / 8c4e35d1….
Earlier column components 1b52dc08…, temperature components 3d3cdcc8… and batch predictions
f181fcf8… remain unchanged. Original NIST version/date/hash and pending license/selection
review states retained. 102 targeted tests passed (14 new + 88 related), scoped Ruff/Mypy
and JS syntax checks passed. Chinese execution, two line-center switches, bilingual result
loading, warning/download visibility and new-table layout checked; screenshots and scientific
plot reviewed, browser warning/error logs empty. Not a whole-suite, security or accuracy audit.
See [中文说明](m1/m1_width_response.zh.md) / [English guide](m1/m1_width_response.en.md).

新增本征线宽／仪器分辨对照，分开显示源积分、原生峰值／窗口计数率与名义高斯宽度，
并给出仪器与像素采样告警；报告复用保存分量，不重复传播、抽样、拟合或反演。
实际完成纯线宽扫描：3 工况、6 条完整观测、108 响应窗口；另完成 36 分量窗口与
36 线宽窗口，均保留来源和 QC，102 项定向测试通过。
目的与手段：用归一化线形与既有 CPU 分量，解释峰值变低并不等于总发射减弱；
同时把像素积分前宽度预算与像素测宽明确区分，避免把稀疏采样读成精确本征宽度。
总体进度：四类单参数预设均已实际执行；源贡献分解与本征线宽分辨报告接入本机平台。
下一步：整合曝光、激发温度、柱密度和线宽的已保存扫描，建立统一模拟对照入口，
显示各参数改变与保持的源项；复用已有结果，不重复造同一批光谱或自动训练／选模。

## Source-component decomposition and closure / 源谱线背景分解与闭合检查

Added explicit source-line, continuum and dark-count decomposition for completed M1 jobs,
using the unchanged CPU instrument and existing source models. Coarse/fine closures and
separate component grid checks bind to saved expectations; dark is added once. Native
arrays, SI truth, case/window QC, provenance, CSV, PNG and bilingual notes are independent
sidecars. No observation-background fitting/subtraction, new process, training or new draws
in decomposition. Exact-context background grid pairs are reused, not approximated.

Actually decomposed saved temperature scan web-6d7af19ab24826ad8ff0 in 30.139 s and
UI-submitted column scan web-139d49513da2f7d3a181 in 30.444 s: together 6 cases, 72 component
windows, all ready, full 8192-pixel arrays. Each decomposition used 8 CPU propagations,
2 reused background pairs, 180001/360001 source grids and 49 source bindings. Fine closure
maximum relative L2 1.0250648796e-15, maximum absolute residual 1.4551915228e-11 counts;
coarse maximum absolute residual 1.8189894035e-11. Recorded closure rtol=1e-11,
atol=1e-8 counts; component grid maxima lines 0.000421157846, continuum 4.0821700092e-6
below 0.001. Numerical consistency only, not physical-accuracy certification.

New column scan seed 202610035, repeats=1, factors 1/0.5/1.5, other parameters reference,
exposure 0.1 s: CPU 84.911 s, 3 cases, 6 observations, 3 new draws, 108 response windows,
all ready/sampled, no saturation/failure, maximum total grid relative L2 0.000412970219.
Line arrays scale by column with 1.5-factor relative L2 residual 1.93e-16; continuum and
dark arrays identical. At 751.4652 nm, line rates 21747.6108/10873.8054/32621.4163,
background 3119.3474 and dark 0.9 counts/s; total ratios 1/0.5627366/1.4372634 are not
column factors because background stays fixed. Fractions 0.874527/0.777030/0.912700 concern
all selected lines in the window, not isolated transition radiance or populations.

Workflow completion is distinct from case readiness; failed/upstream_failed/numerical_failed
slots remain explicit, NaN becomes JSON null. Hash drift/tampering and unsupported payloads
are rejected; original core and prediction remain independent. Temperature core/scan hashes
remain c191bca9… / 8573b3bc…; old batch core/prediction cdeb7460… / f181fcf8… unchanged.
New column core/scan hashes 4dabc390… / c70ef888…; temperature/column component manifests
3d3cdcc8… / 1b52dc08…. NIST source version/date/hash and pending review/license states retained.

88 targeted tests passed (11 new + 77 related), scoped Ruff and Mypy passed. Actual Chinese
admission, bilingual component loading, case/detail/rate/background zoom checked; screenshots
and two scientific figures reviewed, browser warning/error logs empty. Not a whole-suite or
security audit. See [中文说明](m1/m1_job_components.zh.md) / [English guide](m1/m1_job_components.en.md).

新增源谱线／背景／暗计数贡献分解，复用既有 CPU 链路，独立保存完整像素分量、窗口、QC 与图。
实际完成温度与柱密度两组分解：6 工况、72 分量窗口全部通过；新柱密度扫描另保存
6 条观测、108 响应窗口，88 项定向测试通过。分解不拟合、不新增噪声、不改写模型。
目的与手段：把含背景总计数拆为可追溯源贡献，分别正演后检验闭合，从而解释柱密度
同比谱线变化与温度逐线不同变化，而不是把窗口总计数直接当作谱线强度。
总体进度：M1 正演／保存预测 → 本机批次与单参数扫描 → 原生分量与来源闭合展示。
下一步：推进本征线宽与仪器展宽的分辨对照，结合分量解释峰高、窗口与积分变化；
不重复训练，不扩展本步为逐跃迁拟合或未知背景恢复。

## One-factor scans and line-window response / 单参数扫描与谱线窗口响应

Added four server-generated one-factor scan presets, native ideal spectrum overlays and
independent detector-window response artifacts. Other factors stay one, including exposure
for non-exposure scans; shape inherits the reference. Bounded axis/seed/repeats admission,
ordered request replay, existing CPU worker/backend and optional frozen prediction reused.
Window sums include background/dark, use whole original pixels and explicit exposure;
no interpolation, background fitting/subtraction, new physical process or training.

Actually executed exposure scan web-0018726c973cbf1dd3ac from the Chinese page, seed
202610033, repeats=1: reference/0.6/1.4 factors, exposures 0.10/0.06/0.14 s, CPU 82.617 s.
Three cases, six full 8192-pixel observations, three new draws; all ready/sampled without
saturation/failure. Whole-spectrum count-rate relative L2 residuals 1.48e-16/8.01e-17;
maximum deviation of 36 ideal window ratios from one 3.33e-16. All 108 window slots ready.
Maximum grid relative L2 0.000405566312 < 0.001. Source-bound 12 air-wavelength Ar I centers,
window half-width 4.5e-10 m; counts/s is not isolated line radiance or plasma diagnostics.

Actually executed pure excitation-temperature scan web-6d7af19ab24826ad8ff0 from the
English page, seed 202610034, repeats=1: factors 1/0.9/1.1, fixed exposure 0.1 s, CPU
83.920 s. All three cases, six observations and 108 windows ready/sampled; no saturation
or failure, maximum grid relative L2 0.000405982123 < 0.001. 751.4652 nm ideal rate ratios
1/0.9926223/1.0060222 versus 811.5311 nm 1/1.0060340/0.9950234 show line-dependent,
not common brightness scaling. Background-containing ratios do not directly measure
populations or electron temperature. Column/width presets had contract tests but no new
CPU execution this step. Both jobs together: 12 observations, six draws, 216 retained windows.

Independent scan state, CSV, comparison PNG, bilingual MD and manifest preserve failed/null
slots; diagnostic failure does not rewrite CPU status/outputs. Eight source bindings per
diagnostic; one read-only scientific gate at creation, no physics/model replay on UI polling.
Exposure core/response hashes 63bb01ba… / 5c86ed7b…; temperature c191bca9… / 8573b3bc….
Previous core/prediction snapshots remain cdeb7460… / f181fcf8…. No new prediction fits,
learning merges or model selection. Old CPU/model/summary implementations unchanged.

77 targeted tests passed (14 new scan/numerical/save + 63 related regressions), scoped Ruff
and Mypy passed. Actual bilingual submission and window/scale/line switching checked;
screenshots and static figures reviewed, browser warning/error logs empty. Numerical/export
fixtures are software-only; not whole-suite, security or experimental-accuracy validation.
See [中文说明](m1/m1_parameter_scan.zh.md) / [English guide](m1/m1_parameter_scan.en.md).

新增四类纯单参数预设、全工况理想光谱叠加及含背景的谱线窗口计数／计数率对照，
复用既有 CPU 正演并独立保存来源、QC、CSV、图和双语报告。
实际完成曝光与激发温度两组扫描：12 条完整观测、216 个窗口槽位、6 次新抽样；
曝光归一响应符合当前线性模型，温度响应随谱线不同，77 项定向测试通过。
总体进度：M1 单任务 → 批次／模型／独立汇总 → 可直接操作的单参数扫描与谱线响应。
下一步：增加源谱线与背景贡献分解展示，强化柱密度、宽度变化的物理解释；不从含背景
窗口总计数直接作参数诊断，不重复训练或覆盖既有模型。

## Bounded batch jobs and per-case summaries / 批量工况任务与逐工况汇总

Added bounded batch admission, copied form drafts and independent per-case quality/error
summaries. A fixed reference plus 1–6 requested cases share seed/repeat settings; original
single-case admission remains compatible. Scenario order, generated IDs, all bounded fields,
seed and repeats are replayed against frozen requests; identical normalized drafts are rejected.
One existing CPU worker, unchanged physics/backend/model APIs, no training or learning-set merge.
Simulation and prediction summaries are separate hash-bound sidecars; summary failure does not
rewrite simulation/prediction state. Missing cases/observations retain planned counts and explicit
not_recorded/null, rather than invented zero measurements. Target metrics preserve all status
counts and use only finite predicted/predicted_with_warnings rows; no cross-case accuracy claim.

Actually submitted web-11049401f0f6348e4aa7 from the Chinese page with requested temperature
factors 0.9/1.1, exposure factor 1.25, shared seed 202610032 and one noisy draw per case.
CPU: 3 cases, 6 full 8192-pixel observations, 3 new noise draws, 80.166 s; all ready/sampled,
no failure/saturation, maximum grid relative L2 0.000405982123 < 0.001. Saved 6×6×6 frozen
predictions: 18 predicted noisy sample/model slots and 18 ideal exclusions; no warnings,
failed or nonphysical estimates. Initial model loading/gates plus inference: 87.822 s.
Two complete summary snapshots, three case rows and 108 per-case/model/target metric rows.
The fixed old_branch excitation-temperature signed errors were +691.592/+1296.237/−811.038 K;
n=1 per case means RMSE is an absolute single-draw error, not uncertainty or independent accuracy.
No new inference fits; summaries add no simulations/noise draws. Previous job/prediction hashes
remain ac87e982… / 25baef6a…; current core manifest cdeb7460…, prediction f181fcf8…,
simulation summary 6293569c…, prediction summary 8dd2ef32…. Current prediction summary binds
nine source files; checks saved snapshots without reloading models.

Sixty-three targeted tests passed (11 batch + 3 summary + 49 related regression), scoped Ruff,
workbench/summary Mypy and CLI help passed. Actual duplicate-draft rejection, ordered admission,
CPU/prediction summary transition, case/model/target and bilingual table switching were checked;
screenshots retained. Structural error/failed-slot tests use clearly labeled software fixtures;
not a whole-suite, security audit or experimental-accuracy claim. Source/model APIs remained
unchanged. See [`中文说明`](m1/m1_workbench_batch.zh.md) / [`English guide`](m1/m1_workbench_batch.en.md).

新增受限批量工况入口与独立汇总，固定基准加最多 6 个请求工况，复用既有 CPU 正演、
完整光谱和保存模型接口；逐工况记录质量、槽位、告警和 SI 参数偏差。
已实际执行 3 工况／6 光谱并保存六模型预测、两阶段报告及 108 条偏差统计，失败／
排除槽位不丢弃，旧产物未改写，63 项定向测试通过。
总体进度：M1 已从单工况闭环扩展到批次执行、逐工况光谱／预测与质量／偏差汇总。
下一步：增加参数扫描预设和谱线响应对照，让温度、柱密度尺度、宽度和曝光扰动与
光谱变化形成可查看的对照，复用本步批量接口，不重新训练模型。

## Frozen-model inference for new simulation jobs / 新任务保存模型预测与六参数对照

Connected completed CPU jobs to six fixed saved predictors through a label-free adapter and
explicit workbench action, with independent durable inference state and SI truth/estimate/QC
tables. Native axes, case exposure, IDs, masks and every observation slot are retained. Truth
is assembled only after inference; no fitting, fresh simulation, noise draws or learning merge.
Initial model loading runs the existing saved-result gates once; cache reuse checks transitive
source/output hashes. HTTP reads inspect saved snapshots, not repeated scientific replay.

Actually requested inference from the Chinese page for web-24601828f113a7fdacfa. Saved shape
4 observations × 6 models × 6 targets, retaining 24 sample/model slots: 12 estimates and 12
noise-off exclusions. Eleven estimates predicted, one old-branch reference with
training_mean_imputation for one invalid feature; no failed or nonphysical prediction.
Initial loading/checks plus inference: 87.398 s.
New fits / CPU simulations / noise draws: 0 / 0 / 0. Input counts and original job state/scientific
outputs are not rewritten; core manifest remains sha256:8220a5283e28a39b9e8fd31c699bfd9ed92ef2fcc7a4812c34a5b67e1a11099c.
Prediction manifest: sha256:bb1f32d491124db8160a5867a2659114b9bc680910cbcd789386b057b2c209db.
Recorded 184 source bindings and Python/NumPy/SciPy/Pydantic versions. Snapshot inspection
passed. Forty-nine targeted tests (8 adapter + 1 inference HTTP + 20 workbench + 13 job + 7
operating), scoped Ruff and adapter/workbench Mypy passed. Chinese/English actual tables,
model switching and ideal-row exclusions checked; narrow-window grid containment corrected
after screenshot inspection. No whole-suite, penetration-test or experimental-accuracy claim.

The requested noisy row, fixed old_branch display, estimates excitation temperature
16344.654 K versus configured 18277.116 K; background slope 0.0786653 versus 0.2.
These are retained errors, not evidence that the new task selects or promotes that model.
The UI default is fixed; new_branch remains its saved base arm, equivalent to new_summary.
Hard-stop recovery/retry/version selection remains outside the page's scope. See
[`中文说明`](m1/m1_job_prediction.zh.md) / [`English guide`](m1/m1_job_prediction.en.md).

新增独立预测适配器与工作台按钮，复用完整像素计数、曝光和掩码，连接六个保存模型；
配置真值仅在预测后作 SI 对照，模拟任务与预测状态分开保存。
已从页面实际保存 4×6×6 结果，保留 12 个估计及 12 个理想谱排除槽位；仅一项特征填补告警，
无预测失败／非物理结果。本次新增训练、正演和噪声抽样均为零，49 项定向测试通过。
总体进度：M1 的配置 → 任务 → CPU 正演 → 光谱 → 保存模型估计 → 六参数对照已接通；
估计仍有偏差，本步不宣称模型精度已经收敛。下一步：增加来源绑定的批量工况任务，
一次提交多个工况，联动逐工况光谱／预测状态与批量汇总。

## Loopback simulation submission workbench / 本机页面模拟任务工作台

Added a bilingual loopback-only workbench for bounded form requests, background CPU jobs,
durable status, saved full-pixel spectra and report access. Fixed source/backend, one worker,
exact Host/Origin plus per-launch write capability, body/parameter limits and path/hash
allowlists. Old portal/library assets are served read-only, not rewritten. Nonfinite counts
become null; masks and all slots remain. Canvas uses adjacent original pixels with no new
interpolated data, normalization, fitting or front-end physics. Active polling stops at terminal
states; history persists across restarts without rerunning. No cancellation/resume/scheduler.

Actually submitted web-24601828f113a7fdacfa from the Chinese page: temperature factor 1.05,
exposure factor 1.25, seed 202610031, one noisy draw per case. Two cases, four 8192-pixel
observations, two new draws, nine scientific artifacts, duration 55.109 s. Both cases ready,
all samples sampled, no saturation/failure; maximum grid relative L2 0.000405567 < 0.001.
Actual task validation and UI case/noise/window/language/library checks passed. Forty targeted
tests (20 workbench + 13 jobs + 7 operating), scoped Ruff and new-module Mypy passed.
Fixed bounded rejected-body draining for Windows connection resets; no new CPU replay.
Source manifest download allowlisted; repository documentation navigation remains outside
HTTP scope. UI screenshot retained as evidence, not physical data. Prior exposure/joint/library
manifest hashes unchanged. No training or learning-set merge. See
[`中文说明`](m1/m1_workbench.zh.md) / [`English guide`](m1/m1_workbench.en.md).

新增中英文本机工作台，支持受限参数提交、后台执行、真实状态查询、已保存完整像素
谱图与报告，并接入旧结果库。已通过页面实际运行温度／曝光联合任务，保留 4 条光谱，
质量检查通过且无失败／饱和；页面及数据合同、40 项定向测试和静态检查完成。
旧科学快照保留，中英文说明与日志同步；不把轻量状态查询当成反复物理验收。
总体进度：M1 的配置 → 任务 → CPU 正演 → 页面光谱／报告闭环已可直接操作。
下一步：把新任务保存光谱接入既有保存模型预测，联动六参数真值／估计及质量告警。

## Durable single-run CPU simulation jobs / 可追踪单次 CPU 模拟任务

Added submit/run/inspect/validate package APIs and CLI commands around the unchanged CPU
operating-sweep backend. Submission freezes original/resolved/backend configurations and
17 source bindings without simulation. Exclusive claims prevent concurrent or repeated
execution; atomic checkpoints record queued/running/completed/failed with UTC history,
duration, explicit errors and hashes/sizes of partial or complete artifacts. Workflow completion
is separate from case/sample QC. No scheduler, resume, HTTP writes or old portal mutation.

Actually executed the exposure preset: two cases at 0.10/0.14 s, eight full 8192-pixel
observations, six new noisy draws, nine artifacts, recorded duration 57.708 s. All cases ready
and sample slots sampled; no saturation/failure. Maximum grid relative L2 0.000405567 below
0.001; ideal exposure-proportionality relative error 1.5629e-16. No fitting/training; the separate
job is not automatically merged into the 200-row learning dataset. Actual queued validation,
running inspection and terminal replay passed. Thirteen structural job tests plus seven existing
operating tests passed, including concurrent claims, interruption and failure preservation.
Scoped Ruff and new-module Mypy passed; not a whole-suite or browser-submission check.
Earlier joint/merged manifest hashes unchanged. See
[`中文说明`](m1/m1_simulation_job.zh.md) / [`English guide`](m1/m1_simulation_job.en.md).

新增提交、执行、状态查询与验收接口，复用既有 CPU 正演；冻结配置和来源，独占执行，
持久保留排队／运行／完成／失败状态、错误及部分产物。已实际运行曝光对照任务，
得到 8 条完整像素光谱，网格检查通过且无饱和／失败；不重新训练、不覆盖旧结果。
20 项定向测试、实际任务验收及静态检查通过，中英文说明与日志同步。
总体进度：模拟模块已从文件脚本进一步形成可追踪任务接口，旧离线平台仍可浏览结果。
下一步：增加仅限本机的页面提交／状态查询入口，调用任务 API 并联动新光谱报告。

## Expanded offline spectrum platform / 新版离线光谱与模型对照平台

Added a separate offline portal for the source-bound 200-row union, 49 physical groups and
six old/new model versions. Batch/case/observation controls show raw selected-pixel counts,
masks, six-parameter configured truth and saved predictions/QC. All ideal/failed slots are
retained; nonfinite values serialize as null rather than zero. Only adjacent original pixels
are connected, not gaps across unselected windows. No front-end fitting or spectral resampling.
Fixed-scale scores, branch-arm identity, tradeoffs, partition/QC coverage, both CPU preview
batches and full CSV/NPZ/report access are joined. Twenty-eight generated/copied files and
34 source bindings; original assets copied byte-for-byte, old portal/scientific artifacts kept.
No new training, physical simulation or noise. Templates declared as package data, no CDN.

Nine targeted portal/log tests passed; strengthened rehashed-page tamper test validates a
clean documentation-relocated copy first and then detects content corruption, not unrelated
navigation mismatch. Actual source/copy/page replay, Ruff and one-module Mypy passed.
Local links checked; template packaging declaration checked, wheel installation not tested.
Browser checks verified zh/en, the 27-pixel detail window, ideal-reference blank predictions,
novel test case selection and detailed report entry. Console had no JavaScript errors at
inspection. Screenshot saved as UI evidence, not physical data. Preview is loopback-only and
serves only this report directory. Live repository log links lie outside that HTTP root; offline
workspace navigation works and documentation changes do not invalidate this numerical snapshot.
Not a whole-suite rerun or new scientific accuracy claim. See
[`中文说明`](m1/m1_expanded_portal.zh.md) / [`English guide`](m1/m1_expanded_portal.en.md).

新增独立离线平台入口，统一浏览 200 条观测、49 个物理组、6 个新旧模型版本。
可按批次、工况和观测切换实际保存谱图及六参数对照；理想谱保留但预测为空，掩码、
非有限值、告警和失败不补零、不丢弃。28 个文件完成来源绑定组装，复制资产保持原字节。
旧入口和科学快照保留，本步新训练／模拟／噪声均为 0，不声称具备在线任意参数模拟。
9 项定向测试、静态检查、实际来源重放及浏览器交互检查通过；中英文说明和日志同步。
总体进度：扩充模拟、训练及新旧对照现在可通过同一界面直接查看，而非只存在文件中。
下一步：实现可追踪的单次模拟任务接口，保留配置、运行状态、失败与产物，再接入平台。

## Executed development expansion and paired baselines / 开发工况扩充与新版基线对照

Added 16 distinct same-domain Sobol development combinations and one control using the
unchanged CPU forward model: 68 observations, 51 noise draws, all ready/sampled, no
saturation/failure, maximum grid relative L2 0.000429571 below 0.001. Pre-generation overlap
checks exclude original 33 and reserved eight evaluation groups. New schema-1.2 union
retains all 200 rows and parent partitions, 49 unique physical groups, eligible train/val/test
114/18/18; the duplicated training control is explicit (six noisy rows, one physical group).
No resampling, repartitioning or recovery estimates during assembly. Failed first CSV
validation output was retained and labeled after repairing Windows newline reading.

Executed twenty new candidate fits across unchanged pixel/summary/branch algorithms.
Validation selected pixel alpha 10, summary alpha 10 and base ablation arm. Six saved old/new
models each retain 150 predictions and 50 exclusions; no failed/nonphysical estimates.
Paired comparison uses original training scales and equal-group common finite rows, not
each new model's changing scale. Development test scores old/new: pixel 0.525904/0.527035,
summary 0.437761/0.416113, selected arm 0.399991/0.416113. Summary tilt/slope RMSE improve
11.63%/2.82%, while temperature/column-scale errors grow 6.36%/10.06%. Summary composite
improvement persists through all six group deletions, with a small minimum margin; other
paired directions can reverse. New base equals new summary, not independent improvement.
These six test groups include viewed old groups: development diagnosis, not fresh blind
evidence. No default promotion or old artifact overwrite. Sixty targeted tests and scoped
Ruff/three-module Mypy passed; not the whole suite. Bilingual notes and simple logs are
updated. See [`中文说明`](m1/m1_development_expansion.zh.md) /
[`English guide`](m1/m1_development_expansion.en.md).

本步实际新增 16 个同域开发组合，复用原 CPU 正演生成 68 条观测；合并后保留 200 条、
49 个物理组，训练可用含噪谱从 75 增至 114 条。没有更换正演或学习算法，也没有把
上一批 8 个独立评价工况加入训练。新版三类基线完成 20 次候选拟合，并保存同尺度
新旧比较。新摘要综合开发测试误差降低约 4.95%，响应倾斜／背景斜率 RMSE 降低
11.63%／2.82%，温度与柱密度尺度有退步；旧联合模型仍较优，因此不更改默认模型。
60 项定向测试、Ruff 与三个模块 Mypy 通过，旧科学结果来源绑定保持有效；中英说明
与简明日志同步，不把已查看的开发测试称为新盲测。
总体进度：已具备多批模拟开发数据合并、扩充训练、新旧模型配对诊断的完整接口。
下一步：把新版模拟与模型比較接入统一离线演示页，直接展示新工况谱图、误差与逐谱参数。

## Executed preregistered new-condition evaluation / 生成前登记的新工况评价

Before CPU generation, froze model/weight identities, same-domain ranges, new design/noise
seeds, old training scales, exclusions and group-weighted metrics. Eight new Sobol source
vectors are distinct and do not overlap any of 33 previously viewed groups. Generated nine
CPU cases including a repeated control: 36 observations, 27 noise draws, of which 24 new-case
noisy rows are evaluation-requested; 12 reference/ideal rows retained and excluded. All ready,
zero saturation/failure, maximum grid relative L2 0.000434617 below 1e-3. No model fitting.
Common coverage 24 rows/eight groups. Pixel/summary/combined scores 0.584015/0.480629/0.482159;
summary's small 0.001530 lead reverses under two of eight single-group deletions. Both beat
pixel on this composite score through all deletions, not statistical significance. Slope RMSE
0.133851/0.110521/0.107439, R² 0.407694/0.596177/0.618384. Response-tilt R² still weak.
No default model change. All 108 prediction slots, source/QC coverage, metrics, paired deletion
scores, PNG/SVG and bilingual reports retained. Eighteen targeted tests, Ruff, two-module
Mypy, actual generation/evaluation and read-only replay passed; not the whole suite. See
[`中文说明`](m1/m1_frozen_evaluation.zh.md) / [`English guide`](m1/m1_frozen_evaluation.en.md).

本次新增生成前固定协议的新工况评价：8 个新参数组合加重复参考，实际生成 36 条观测，
其中 24 条新工况含噪谱参与三类冻结模型评价，12 条明确排除并保留。所有 CPU 网格检查
通过，没有模型训练、预测失败或非物理解。综合误差为 0.584015/0.480629/0.482159；
摘要与联合组优势很小，逐组删除会互换排名，不更改默认模型。响应倾斜仍是薄弱目标。
18 项定向测试、静态检查、实际计算及只读重放通过；中英文说明与简明日志同步更新。
总体进度：主线新增独立于旧数据的新工况评价，而非旧结果的重复检查。
下一步：扩充开发工况并训练新版基线，重点降低响应／背景斜率误差；本次快照保留。

## Unified offline demo and execution log / 统一离线演示与执行日志

Added an offline assembly command joining existing joint-domain spectral/coverage images,
frozen-model QC statistics and per-row reports. Prediction and spectrum joint-manifest
identity is checked; images, CSV/NPZ and detailed reports are byte-identical copies. No new
training, physical simulation or noise. All 132 observation slots and three models remain,
with 99 predictions/33 exclusions per model and 8/17/30 warning-bearing predictions.
Historical progress is condensed to forward-order step records and original-note links;
additional bilingual notes are indexed, not misrepresented as completed executions. Missing
dates are not inferred. Original files retained. Twenty-six related tests, Ruff and one-module
Mypy passed; old scientific steps and the whole suite were not rerun. Sources/output hashes
and content replay detect rehashed page tampering. See
[`中文说明`](m1/m1_demo_portal.zh.md) / [`English guide`](m1/m1_demo_portal.en.md).

新增离线演示入口，集中复用模拟谱图、三类模型质量统计和逐条参数报告；来源身份匹配，
复制文件保持原字节，没有新训练、模拟或噪声。历次说明按历史步骤整理为简明日志，
一条步骤对应简记和原文链接；补充说明单列，不补造日期、不删除原文件、不重复认定成果。
相关测试共 26 项、Ruff 与单模块 Mypy 通过，不表示本次逐项重跑所有历史计算。
总体进度：模拟—学习—保存模型—批量预测—离线展示闭环及统一执行日志已接通。
下一步：冻结新模拟工况开展独立评价，检查排名稳定性、背景斜率恢复及误差分布。

## Executed frozen-model batch inference / 保存模型统一批量预测

Added a label-free SpectrumBatch API and registry for pixel ridge, summary ridge and a
selected/explicit branching arm. Exact selected/native wavelength axis, medium, integrated
counts and instrument-source identity are checked before per-row QC. No interpolation or
new fitting/simulation/noise. Every failed/excluded slot is retained; finite nonphysical
estimates are flagged without clipping. Frozen train imputation and training-range warnings
are not uncertainty estimates. Source hashes and numerical/status/report replay are checked.
Executed 132 × 3 × 6 outputs with 99 predictions and 33 inherited reference exclusions per
model, zero failed/nonphysical estimates. Warning-bearing rows: 8/17/30. Maximum normalized
historical prediction difference 6.10e-15, tolerance 1e-10. Recorded internal runtime 6.31 s,
not a benchmark. Saved CSV, NPZ, full source/QC manifest and separate bilingual HTML/MD.
Eleven new tests; 45 targeted tests, Ruff, one-module Mypy, actual run and read-only validation
passed, not the whole suite. Existing source modules/models/data remain unchanged. See
[`中文说明`](m1/m1_saved_prediction.zh.md) / [`English guide`](m1/m1_saved_prediction.en.md).

统一入口已连接三类保存模型，待预测观测不需要标签。波长、曝光、计数定义与来源身份
明确检查，失败、排除和非物理解均保留，不裁剪。实际保存 132×3×6 预测位置，
每模型 99 条预测、33 条排除参考，失败／非物理解均为零；带告警行分别为 8/17/30。
与旧产物全行比较的最大归一化差异 6.10e-15，低于 1e-10。没有新增训练、光谱或噪声。
本步 11 项新测试，相关测试共 45 项、静态检查及实际运行通过。
总体进度：模拟光谱—学习数据—三类保存模型—六参数／质量报告主线已贯通；
仍属模拟域科研原型，不宣称整个研究计划完成或实验诊断精度。
下一步：统一演示入口，将模拟谱图、预测与质量报告接入一页，提供一键运行命令。

## Executed branching/background ablation / 支线与背景分离消融

Matched two same-upper-state pairs to the existing atomic snapshot and selection. Added five
branch-ratio/affine-response descriptors and three conditional detector-background descriptors.
Current energy convention is inherited, not an air/vacuum physics correction; post-pixel
response division is an approximate feature, not a forward backend or calibration. Executed
base/branch/branch_background arms, 40/45/48 features and 80/90/96 channels. Base model reused;
ten new alpha fits, all alpha=10; no new spectra/noise. Validation chose combined arm before
this run's test metrics. Validation scores 0.425937/0.441036/0.425532; test scores
0.439113/0.424327/0.395869. Combined validation advantage over base is only about 0.000405,
not stable/significant superiority on four holdout groups. Background test RMSE 1799.00 ->
874.684, temperature 1025.60 -> 975.819 K; column regresses, background-slope R² remains
-0.435738. Fourteen raw pair proxies are out of bounds and explicitly masked/stored; all
132 combined/background proxies available. Each arm retains 99 noisy predictions and 33
excluded references, no finite nonphysical prediction. Thirty-four targeted tests, Ruff,
two-module Mypy, actual ablation and read-only replay passed; no whole suite.
Prior modules and artifacts unchanged. See
[`中文说明`](m1/m1_branch_ablation.zh.md) / [`English guide`](m1/m1_branch_ablation.en.md).

主线新增两组来源明确的同上能级支线与条件背景描述，三组消融已实际执行。
原摘要模型复用，新增两组共十个候选训练。联合组测试归一化误差 0.395869，
背景幅度 RMSE 874.684；背景斜率仍偏弱，柱密度退步，验证领先仅 0.000405。
132 行及失效代理保留，当前排名为暂定，不宣称新盲测或独立响应标定。
34 项定向测试、Ruff、两个新模块 Mypy 及实际运行通过。
总体进度：模拟、学习链、两版基线与物理结构特征消融均已接通。
下一步：统一批量预测入口，复用保存模型完成光谱到参数和质量报告，不重复训练；
排名稳定性留给后续独立工况扩充与分组评价。

## Executed spectral-summary baseline / 低维光谱摘要学习

Added source-bound fixed windows and label-free extraction of twelve log integrals, eleven
log ratios, twelve log observed moments, four background coefficients and exposure. Forty
summaries plus validity channels give eighty inputs instead of 1609. Sideband subtraction
and global detector-background fits are numerical descriptors, not new plasma processes or
radiance/intrinsic-width measurements. Train-only imputation/scaling, validation-only ridge
selection chose alpha=10; inherited partitions remain 75/12/12 noisy rows, 25/4/4 groups.
All 132 slots retained, ten invalid moments explicitly masked, zero noisy-row feature failures
or nonphysical predictions. Mean normalized RMSE train/validation/test:
0.316900/0.425937/0.439113 versus pixel model 0.002621/0.556584/0.559172.
Test temperature RMSE 2431.06 -> 1025.60 K, R² 0.754501; width/response tilt improve,
column/background amplitude regress; background-slope R² remains -1.028633.
Compared identical accepted rows/scales, with test explicitly a previously viewed development
holdout. Models, feature QC, all-row predictions, comparison PNG/SVG and bilingual reports saved.
Twenty-nine targeted tests (including local saved-artifact tamper replay), Ruff, two-module Mypy,
actual training and read-only validation passed. No whole suite, new spectra/noise or inverse
recovery. Previous model and artifacts unchanged. See
[`中文说明`](m1/m1_summary_ridge.zh.md) / [`English guide`](m1/m1_summary_ridge.en.md).

完成固定窗口低维特征提取和实际训练：40 个摘要加 40 个有效性通道，验证选 alpha=10。
总体进度：模拟、联合数据、学习接口、首次训练、低维摘要模型比较均已接通。
测试区平均归一化误差从 0.559172 降至 0.439113，温度 RMSE 从 2431.06 K 降至
1025.60 K；柱密度和背景幅度退步，背景斜率仍偏弱，不能概括为六目标全部改善。
原始 132 行与 10 个无效矩状态保留，含噪可用行仍为 99，整行摘要失败为零。
29 项定向测试、Ruff、两个新模块 Mypy、实际运行及只读重放通过。
下一步：同上能级支线比与响应／背景分离特征，并以关闭新特征的消融对照验证贡献；
当前已查看测试区只作开发诊断，正式独立泛化另设冻结新工况。

## Executed M1 ridge baseline / 首次 M1 学习训练

Added a train-only asinh count-rate/mask/exposure transform and CPU dual ridge baseline.
Five penalties were selected on validation only; alpha=1 was frozen before test evaluation,
without train+validation refit. Actual train/validation/test rows remain 75/12/12, physical
groups 25/4/4. All 132 slots retained; 99 predictions, 33 excluded ideal references, zero
nonphysical predictions. Mean normalized RMSE: train 0.002621, validation 0.556584,
test 0.559172 versus train-mean test control 0.858847. Test column/background-amplitude R²
0.846705/0.978200; temperature/background-slope R² -0.379385/-1.179429. The train/holdout
gap exposes limited generalization, not proven physical non-identifiability. Model, SI predictions,
CSV statuses, PNG/SVG parity plot, bilingual run reports and hash-bound manifest saved.
Read-only validation replays train statistics, normal-equation stationarity, predictions and
metrics, without refitting. Twenty-two targeted tests, Ruff, Mypy and actual run passed.
No new spectra, noise, external data or inverse recovery. See
[`中文说明`](m1/m1_ridge_baseline.zh.md) / [`English guide`](m1/m1_ridge_baseline.en.md).

已完成首个多目标学习基线的实际训练与模型保存。训练专属缩放，验证选 alpha=1，
冻结后评价测试；75/12/12 条观测分别来自 25/4/4 个物理组。
132 行全部保留，99 行预测、33 行理想参考明确排除，非物理预测为零。
测试平均归一化 RMSE 0.559172，优于训练均值对照 0.858847，但温度与背景斜率
测试 R² 为负，不能用很小的训练误差描述泛化精度。
模型参数、逐行状态、六目标图、分目标误差及中英文说明均已落盘。
22 项定向测试、Ruff、学习模块 Mypy 和实际运行通过；没有执行全库测试。
总体进度：模拟 → 联合数据 → 学习视图 → 首次训练和评价已接通。
下一步：谱线积分、线比与背景形状的低维特征基线。已查看的测试区继续用于开发诊断，
不再称新盲测；正式泛化须另设未参与开发的冻结工况。

## Direct joint learning views / 联合观测直接学习视图

Added schema 1.1 observation-only export with inherited joint partitions and hash-bound
upstream candidate pixels. Shared observation assembly preserves schema 1.0 numerical-baseline
datasets. Actual export retains 132 x 804 counts/masks, six SI labels and known exposure;
train/validation/test expose 75/12/12 noisy rows from 25/4/4 independent physical groups.
No global or training target columns are constant. All 33 ideal references remain stored,
excluded by default. The absent baseline is explicit: estimates shape (132,0,6), no fictional
fits or truth-filled predictions. File validation reassembles source arrays without physical
generation or optimization. Thirty-nine targeted tests, dataset-module Mypy, Ruff, actual
export/views and the old bundle's compatibility check passed. Zero new spectra/noise/fits,
normalization or learned training. See
[`中文说明`](m1/m1_joint_learning_dataset.zh.md) / [`English guide`](m1/m1_joint_learning_dataset.en.md).

已解除学习导出对逐条反演的依赖，直接继承联合工况分区与上游候选像素，格式为 1.1；
原 1.0 反演对照路径保留。实际导出 132×804 计数与掩码、六列 SI 真值和曝光。
训练/验证/测试视图为 75/12/12 条含噪谱，独立物理组 25/4/4，训练区无恒定目标列。
33 条理想参考仍保存；未运行的反演对照为空轴 (132,0,6)，不伪造拟合结果。
39 项定向测试、两个数据模块 Mypy、Ruff、实际读取及旧数据兼容检查通过。
本步未生成新谱或噪声，未执行优化、归一化拟合或模型训练。
总体进度：联合 CPU 数据已接入可直接使用的标准学习视图。
下一步：训练首个简单可复现学习基线，仅训练区拟合缩放，验证区选方案，冻结后测试。

## Joint six-parameter CPU domain / 六参数联合 CPU 模拟域

Added SI-range Sobol/LHS design and CLI entry, reusing the existing CPU operating pipeline.
Executed 32 joint points plus one separate reference: 33 ready cases, 132 retained 8192-pixel
observations (33 ideal and 99 new noisy), zero model/sampling failures and saturated pixels.
All six truth targets vary; 33 source vectors are distinct. Frozen train/validation/test
assignments contain 25/4/4 cases, 100/16/16 saved rows and 75/12/12 noisy rows. Each case passes
the coarse/fine 1e-3 criterion; maximum relative L2 is 0.000434391 on 180001/360001 source grids.
Thirty-six targeted tests, Ruff, numerical-module Mypy, old artifact compatibility and new
artifact/figure checks passed. Zero optimizer attempts or learned training. A non-overwriting
figure revision reuses the same arrays, with explicit zero-new-computation lineage; its
inherited draw counters must not be added to the original. See
[`中文说明`](m1/m1_joint_design.zh.md) / [`English guide`](m1/m1_joint_design.en.md).

新增六目标与曝光的 SI Sobol/LHS 联合设计及 CLI，复用 CPU 正演。实际完成 32 联合点
加一个固定参考：33 工况全部可用，保存 132 条 8192 像素观测，其中 99 条为新含噪谱；
零模型/抽样失败、零饱和像素。六目标均变化，33 个真值向量互异。
计算前固定训练/验证/测试为 25/4/4 工况，保存 100/16/16 行，对应 75/12/12 含噪谱。
逐工况 CPU 粗细网格检查全部通过，最大差异约 0.0434%。36 项定向测试、Ruff、
新数值模块 Mypy、旧结果兼容检查与新结果/图件检查通过。
图件修订版仅复用数组另存，原版保留，不重复计算噪声。没有训练学习模型或执行参数优化。
总体进度：从单因素模拟与学习接口，推进到六参数同时变化的新 CPU 数据批次。
下一步：让联合观测直接进入带掩码和曝光的标准学习视图，解除导出对逐条拟合的依赖；
随后建立简单学习基线，数值反演独立作为对照。

## Truth-labeled learning dataset / 模拟真值学习数据接口

Exported all 30 existing operating observations into a masked NumPy learning interface,
with 804 candidate pixels, SI truth labels and known exposure. Numerical estimates remain
separate baselines. Exposure/noise aliases of identical six-parameter physics are isolated
together: train/validation/test retain 21/3/6 records and expose 14/2/4 eligible noisy rows.
Ten ideal noise-off references remain stored but excluded by default; two noisy saturation
rows each retain 803 usable pixels. No new simulation, noise, optimizer runs or model training.
Seven new tests and a 29-test targeted run passed; actual export and views, Ruff and module
Mypy checks passed. Three target columns remain constant, so this is an interface bundle,
not a six-parameter learned-accuracy benchmark. Next: expand joint parameter-domain sampling,
then train a first learned baseline. See
[`中文说明`](m1/m1_learning_dataset.zh.md) / [`English guide`](m1/m1_learning_dataset.en.md).

已将已有 30 条工况观测导出为学习接口，含 804 个候选像素、SI 真值标签、曝光与掩码；
数值反演估计独立保存，不作为标签。同六参数物理组的曝光和噪声变体整体隔离。
训练/验证/测试分别保存 21/3/6 条记录，默认模型视图为 14/2/4 条含噪谱。
10 条理想噪声关闭参考仍保存，两个过曝含噪样本各保留 803 个有效像素。
本步零新正演、零新抽样、零新优化，尚未训练学习模型。7 项新测试及 29 项定向测试通过，
实际导出/读取与 Ruff/Mypy 检查通过。三个目标恒定，不能据此声明六参数学习精度。
总体进度：模拟—含噪观测—数值反演—展示—学习数据接口贯通。
下一步：扩展六参数联合采样与噪声重复，再建立首个学习反演基线。

## New operating-scenario recovery / 新工况批量反演

Executed paired no-prior/weak-response-prior six-parameter fits on all 30 new operating
observations: 60 fits and all 180 successful attempts retained, no boundary hits or
inconsistent starts. No spectra or noise were regenerated. Ten case-specific analytic/CPU
checks pass recorded tolerances; overexposed samples use 803 pixels after excluding one
saturated pixel, versus 804 normally. Noisy median absolute excitation-temperature errors
are 3.35%/3.58%; sample 23 still has +23.26%/+25.09% errors despite convergence.
This completes the new-scenario simulation/recovery/reporting chain, not uniform accuracy.
Next: a standard dataset adapter with case-separated training/test splits for intelligent
inversion, retaining numerical recovery as a baseline. See
[`中文说明`](m1/m1_operating_recovery.zh.md) / [`English guide`](m1/m1_operating_recovery.en.md).

全部 30 条新观测已完成无先验/弱响应先验六参数配对反演，保留 60 条拟合与 180 次
成功尝试，无触边或初值不一致；没有重新生成谱或噪声。十项 CPU 对照通过，过曝
样本排除一个饱和像素后使用 803 个像素，其余使用 804 个。含噪温度中位绝对误差
为 3.35%/3.58%，但第 23 号短曝光样本仍有 +23.26%/+25.09% 误差。
总体进度：新工况模拟—噪声—反演—展示已闭环，不等于所有观测均准确。
下一步：标准数据集接口与按工况隔离的训练/测试划分，为智能反演准备数据。

## New operating-scenario generation / 新工况生成

Executed ten configuration-fixed CPU cases varying excitation temperature, upper-level
column density, intrinsic Gaussian width and exposure: 30 retained samples, 20 new noisy
draws, zero optimizer attempts. Nine regular cases are ready; the 0.8 s saturation stress
case retains one saturated pixel in each of its three sample records. All cases pass the
declared 1e-3 coarse/fine relative-L2 tolerance (maximum 0.000427608). Separate bilingual
offline pages, four-panel overview/detail figures, complete input/status CSV, NPZ and source
manifest are generated. Output validation reads stored records without regeneration.
Next: batch recovery on these new observations, retaining no-prior and saturation exclusions.
See [`中文说明`](m1/m1_operating_sweep.zh.md) / [`English guide`](m1/m1_operating_sweep.en.md).

已执行十个预设 CPU 工况，分别改变激发温度、上能级柱密度、本征高斯线宽和曝光；
共保留 30 条样本、20 条新含噪谱，零优化。九项常规工况可用，0.8 s 过曝项的三条
样本均保留一个饱和像素。全部工况通过 1e-3 的粗细网格容差，最大差异约 0.04276%。
已生成独立中英文离线页面、四组全波段/局部图、完整输入状态 CSV、NPZ 和来源清单。
总体进度：M1 多工况模拟、噪声、状态保留及结果展示已贯通；本步没有运行新观测的反演。
下一步：新观测的批量参数恢复，保留无先验对照和饱和排除。

## Offline simulation demo / 离线模拟演示入口

Completed the browsable M1 output layer: separate Chinese/English offline HTML pages,
three fixed case figures, both saved ablation figures, complete six-parameter/status CSV,
and NPZ retaining all nine observations and 27 full-detector fit curves (8192 pixels).
Saved-parameter forward replay agrees with all 804 original fit pixels at recorded
rtol 1e-12 / atol 1e-9 counts. No new optimization or noise generation was performed.
This is selected-line M1 simulation, not complete plasma OES or validated electron-temperature
inference. Next: configuration-driven new scenario generation feeding this output format.
See [`中文说明`](m1/m1_simulation_demo.zh.md) / [`English guide`](m1/m1_simulation_demo.en.md).

已完成 M1 可浏览结果层：独立中英文离线页面、三组固定案例谱图、两张原消融图、
完整六参数/状态 CSV，以及保留全部九条观测和 27 条全探测器拟合曲线的 NPZ
（8192 像素）。已保存参数的正演重放与原 804 个拟合像素在所记录容差内一致。
本步零新增优化、零新增噪声抽样。总体已贯通模拟—噪声—拟合—消融—展示；
这不等于完整物种 OES 或电子温度反演。下一步：配置驱动的新场景生成，接入当前输出格式。

## Simulated response-prior interface / 模拟响应先验接口

On the same nine saved 804-pixel spectra, no-prior fits are reused and two locked
flat-centered priors (sigma 0.10/0.02) add 18 fits, retaining all 54 attempts.
All six noisy prior fits per arm converge without temperature-bound hits;
temperature median absolute error is 11.26%/8.88%/8.79% for no/weak/stronger prior.
Stronger constraints increase response/background errors, and produce −7.23%/
+9.03% noise-off temperature bias on nonflat-response truths. The interface
penalizes response only and records data/prior/total objectives separately.
Priors are simulation assumptions, not calibration. Next: a unified simulation
demo entry with spectra and fit/ablation outputs. See
[`中文说明`](m1/m1_response_prior.zh.md) / [`English guide`](m1/m1_response_prior.en.md).

相同九条 804 像素谱复用无先验解，两个预设平坦响应先验新增 18 条拟合、
保留 54 次优化尝试。含噪两臂各六条均不再温度触边；无/弱/较强约束的
温度中位绝对误差为 11.26%/8.88%/8.79%。较强约束使响应与背景误差
增大，在非平坦响应的无噪声真值上产生 −7.23%/+9.03% 温度偏差。
接口仅惩罚响应，分开记录数据、先验和总目标；不将模拟先验称为标定。
下一步：统一模拟演示入口，集中提供谱图、拟合与关键消融结果。

## Geometry-selected background pixels / 几何选取背景像素

Reused all nine saved joint-recovery spectra and baseline fits, added 512 fixed
background pixels to 292 line-window pixels, and executed only nine new fits
(27 retained attempts). On all six noisy pairs, temperature median absolute
relative error changes 11.48% → 11.26%; two temperature-bound hits remain.
Background-slope median absolute fraction error changes 0.02328 → 0.03537.
The disabled-switch ablation was executed with zero new optimization attempts.
Subset/full-pixel predictions and selected-pixel CPU comparisons pass recorded
tolerances. This does not establish improved noisy identifiability. Next:
configurable independent-response prior interface with explicit simulated-prior
ablations. See [`中文说明`](m1/m1_background_pixels.zh.md) /
[`English guide`](m1/m1_background_pixels.en.md).

复用九条原谱与旧拟合，在 292 个谱线像素上增加 512 个固定几何背景像素，
仅新增九条拟合、保留 27 次优化尝试。六条含噪配对温度中位绝对相对误差
11.48% → 11.26%，两次温度触边不变；背景斜率中位绝对分数误差
0.02328 → 0.03537。关闭开关的消融零新增优化。子集/完整切片及 CPU
对照通过记录容差，结果不支持含噪可辨识性已改善。下一步：独立响应先验
接口与明确标注模拟假设的先验消融。

## Finite-amplitude joint shape recovery / 有限幅度六参数联合拟合

Executed three predeclared response/background truths with one noise-off spectrum
and two noisy draws each. Both six-parameter joint and four-parameter fixed-shape
arms use identical observations: 18 fit rows and all 54 optimizer attempts retained.
All three noise-off joint fits recover close to truth; noisy joint fits have 4
interior convergences and 2 temperature-upper-bound hits. Fixed-shape noise-off
temperature biases are −8.50% and +10.83% in the two noncontrol cases. CPU truth,
coarse/fine grid and exact bilinear-continuum comparisons pass recorded tolerances.
This completes the finite-amplitude interface, not stable noisy identifiability.
Next: use background-region pixels from these same spectra, with the current
line-window fit retained as the ablation. See
[`中文说明`](m1/m1_joint_response_background.zh.md) /
[`English guide`](m1/m1_joint_response_background.en.md).

已执行三个预设响应/背景真值，每个含一条无噪声谱与两条含噪谱；两臂共享
同一观测，保留 18 条拟合行和全部 54 次初值优化。三个无噪声联合拟合接近
真值；六条含噪联合拟合有四条正常收敛、两条触及温度上界。非对照案例的
固定形状无噪声温度偏差为 −8.50% 与 +10.83%。CPU、网格及双线性背景
对照通过记录容差。有限幅度接口已完成，但不等于含噪参数稳定可辨识；
下一步在同一批谱中加入背景区像素，以当前谱线窗口结果作为消融基准。

## Response/background local directions / 响应与背景局部方向

At one saved M1 truth, the ±0.05 response-tilt and 0.0/0.4 continuum-slope
central differences are now compared on the same 292 fit pixels with expected-count
noise weights. Acute separation angles are 65.56° raw, 79.48° after removing free
background amplitude, and 49.14° after removing the four-parameter fit tangent.
Only 23.98% of the weighted response direction and 39.09% of the background
direction survive that last projection. These are conditional local-geometry
results, not a joint nonlinear or experimental identifiability claim. See
[`中文说明`](m1/m1_response_background_directions.zh.md) /
[`English guide`](m1/m1_response_background_directions.en.md).

在同一 M1 模拟真值的 292 个拟合像素上，使用相同的期望计数噪声权重，
比较响应倾斜 ±0.05 与背景斜率 0.0/0.4 的中心差分方向。两方向锐角从
原始 65.56°、去背景幅度后的 79.48°，变为去四参数切空间后的 49.14°；
最后一步仅保留响应方向加权范数的 23.98%、背景方向的 39.09%。
这是条件性的局部几何结果，不是联合非线性或实验可辨识性结论。

## Seven-level response-tilt sweep / 七档响应倾斜扫描

The same eight saved exposures now have a source-bound, seven-level fit inventory
at −20%, −10%, −5%, 0, +5%, +10%, and +20% assumed response tilt. Median absolute
excitation-temperature errors are 18.13%, 10.81%, 6.90%, 6.45%, 3.13%, 6.01%,
and 15.74%. Boundary-limited fits occur only at the two tested ±20% levels
(3/8 at each). The +5% point's lower temperature error is a conditional,
non-monotonic result, not evidence that the wrong response is preferable.
The merger rechecks saved-fit topology and hashes without rerunning optimization.
See [`中文说明`](m1/m1_response_tilt_sweep.zh.md) /
[`English guide`](m1/m1_response_tilt_sweep.en.md).

相同八条已保存曝光现形成来源绑定的七档拟合索引，响应倾斜测试点为
−20%、−10%、−5%、0、+5%、+10%、+20%。激发温度中位绝对相对误差依次为
18.13%、10.81%、6.90%、6.45%、3.13%、6.01%、15.74%。只有测试过的
±20% 两档出现触边（各 3/8）；+5% 点温度误差较低是有条件的非单调结果，
不表示错误响应更好。汇总重新核对已保存拟合拓扑和哈希，但不重跑优化器。

## Paired wavelength-response tilt / 配对波长响应倾斜

An affine pre-ILSF response-line backend now has a numerical CPU-golden test with
recorded relative L2 tolerance `5e-4`. Two assumed ±0.2 endpoint-response tilts
were fitted against the same eight saved nominal-width exposures; each tilted
continuum unit was propagated with the general CPU instrument model. All 24 fit
rows and 48 new optimizer attempts were preserved. The matched/short-wave-high/
long-wave-high median absolute excitation-temperature errors are 6.45%/18.13%/
15.74%; each tilted arm has 3/8 boundary-limited fits. This is a synthetic
sensitivity result, not a measured calibration error. See
[`中文说明`](m1/m1_response_tilt_mismatch.zh.md) /
[`English guide`](m1/m1_response_tilt_mismatch.en.md).

新加入响应先于 ILSF 的仿射响应—高斯谱线解析算子，并以相对 L2 容差 `5e-4`
对照通用 CPU 正演。在相同的八条标称线宽曝光上，用预设的 ±0.2 响应端点倾斜
进行拟合；各倾斜响应下的连续谱单位模板由通用 CPU 仪器正演重算。24 条拟合行
及新增 48 条优化尝试均保留。匹配/短波端高/长波端高的激发温度中位绝对
相对误差为 6.45%/18.13%/15.74%，两条倾斜臂各有 3/8 次触边。这是模拟
敏感性结果，不是实测标定误差。

## Paired continuum-shape mismatch / 配对连续谱形状失配

On eight identical saved noisy exposures at 0.10 nm ILSF, the fitted source-continuum
slope is switched from the matched 0.2 template to 0.0 or 0.4 while the free amplitude,
line physics, instrument, masks, bounds, starts, and noise draws stay fixed. All 24
fit rows are retained and recovered. Median absolute excitation-temperature errors
are 6.45%/6.55%/6.00%; median background-amplitude errors are 3.06%/2.49%/8.14%.
The wrong steeper template's smaller temperature error does not establish a better
physical model. See [`中文说明`](m1/m1_background_shape_mismatch.zh.md) /
[`English guide`](m1/m1_background_shape_mismatch.en.md).

在 0.10 nm ILSF 档的相同 8 条已保存含噪曝光上，仅将拟合源连续谱斜率从匹配的
0.2 切换至 0.0 或 0.4，背景幅度仍自由拟合，其余物理、仪器、像素、边界、
初值和噪声均不变。24 条拟合行全部保留且为 `recovered`。激发温度中位绝对
相对误差为 6.45%/6.55%/6.00%，背景幅度为 3.06%/2.49%/8.14%。
错误的较陡模板温度误差略小，不能据此认定其物理模型更优。

## Eight-draw width errors / 八次线宽拟合误差

The same 96 background-aware exposure arrays now support eight prespecified fits
per width. The resulting 48 arm rows and 72 optimizer attempts have a source-bound,
replayable known-truth error inventory. Fixed-ILSF states remain 8/8 boundary-limited,
8/8 recovered, and 8/8 boundary-limited for 0.09/0.10/0.11 nm. Median absolute
excitation-temperature errors are 2.14%/6.45%/2.95%; the 25% intrinsic-width
errors in both mismatch branches are boundary effects. The no-constraint arm has
24/24 unestimated, not-identifiable rows. See
[`中文说明`](m1/m1_width_batch_diagnostics.zh.md) /
[`English guide`](m1/m1_width_batch_diagnostics.en.md).

同一批 96 条带背景曝光现选定每档前 8 条拟合，形成 48 条臂状态、72 条优化尝试，
并新增带来源重放校验的模拟真值误差索引。0.09/0.10/0.11 nm 固定 ILSF 状态分别
为 8/8 触边、8/8 恢复、8/8 触边；激发温度中位绝对相对误差为
2.14%/6.45%/2.95%。两失配档本征线宽的 25% 误差由边界造成。无约束臂
24/24 无估计、不可辨识。

## Small-batch width fits / 线宽小批量拟合

The background-aware ensemble now supports an explicit list of fit replicates while
retaining compatibility with the earlier single-replicate artifact. Fitting indices
0–3 for each of the three widths produces 24 arm rows and 36 optimizer attempts.
All 96 sampled exposure arrays match the previous run elementwise. Fixed-nominal-
ILSF states are 4/4 boundary-limited at 0.09 nm, 4/4 recovered at 0.10 nm, and
4/4 boundary-limited at 0.11 nm; no-constraint states are 12/12 not-identifiable
by model design. This is an exploratory small batch, not a recovery-rate estimate.
See [`中文说明`](m1/m1_width_background_batch_fit.zh.md) /
[`English guide`](m1/m1_width_background_batch_fit.en.md).

带背景曝光组现支持显式指定多个拟合重复序号，同时保持旧单序号产物可校验。
三档各拟合序号 0–3，得到 24 条臂状态、36 条优化尝试；全部 96 条采样数组
与上一轮逐元素相同。固定名义 ILSF 的三档状态分别为 4/4 触边、4/4 恢复、
4/4 触边；无约束臂 12/12 按模型不可辨识。这只是探索性小批量，
不能作为恢复率估计。

## Background-aware width exposures / 带背景线宽曝光

The saved CPU width report now feeds a common-amplitude source-continuum exposure
ensemble. All three reconstructed totals match its arrays elementwise. The local
32-draw-per-width run completed 96/96 samples without saturation or failure. Only
replicate 0 per width was fitted: fixed-nominal-ILSF states were boundary-limited,
recovered, boundary-limited; no-independent-constraint states were all
not-identifiable. Noise-off draws equal the expected totals elementwise. This is
not a 32-replicate recovery rate. See [`中文说明`](m1/m1_width_background_exposures.zh.md) /
[`English guide`](m1/m1_width_background_exposures.en.md).

现有 CPU 线宽报告已接入共同幅度的源端连续背景曝光组；三档重建总谱与报告数组
逐元素相同。本地每档 32 次、合计 96/96 次抽样完成，无饱和或失败。每档只拟合
第 0 次曝光：固定标称 ILSF 的状态为触边、恢复、触边；无独立约束均不可辨识。
无噪声消融逐元素等于总期望谱。不能据此推算 32 次重复的拟合成功率。

## Noisy ILSF preview ensemble / ILSF 预览含噪曝光组

The three saved ILSF-width preview spectra now feed the existing Poisson/read/ADC
sampler under independent, reproducible width/replicate streams. The local 32-draw-
per-width ensemble completed 96/96 samples without saturation or failure; each status
and array slot is retained. A noise-off ablation reproduces the deterministic means
elementwise. The figure separates expected spectra, single sampled exposures, and
their own noise residuals. This is illustrative, not width detectability. See
[`中文说明`](m1/m1_ilsf_noisy_ensemble.zh.md) /
[`English guide`](m1/m1_ilsf_noisy_ensemble.en.md).

三档已保存的 ILSF 宽度预览现接入原有泊松/读出/ADC 采样器，以独立且可重放的
宽度—重复序号随机流各抽样 32 次。本地 96/96 样本完成，无饱和或失败；状态和数组
位置均保留。无噪声消融逐元素复现期望谱。图示分开展示期望谱、单次曝光和样本自身
的噪声残差；这只是说明性模拟，不是线宽检出率。

## Per-pixel ILSF contrast / ILSF 逐像素谱形差异

The 0.09/0.10/0.11 nm Gaussian-ILSF previews now have a source-bound, replayable
per-pixel contrast artifact: expected counts, count differences, nominal detector
noise-scale ratios, and a local figure near 811.531 nm. Matched intrinsic spectra
and all non-width instrument settings are checked before comparison. The largest
per-pixel ratios are 6.76 and 7.29 for the narrow/broad branches, respectively;
these are descriptive simulation scales, not detection limits. See
[`中文说明`](m1/m1_ilsf_pixel_contrast.zh.md) /
[`English guide`](m1/m1_ilsf_pixel_contrast.en.md).

0.09/0.10/0.11 nm 三条高斯 ILSF 预览现有带来源重放校验的逐像素差异产物：
期望计数、计数差、相对标称探测器噪声的比值及 811.531 nm 附近图示。
比较前核对本征谱与所有非宽度仪器设置相同。窄/宽两支最大逐像素比值为
6.76/7.29；这只是模拟条件下的描述性尺度，不是检出限。

## Rebuilt pipeline index / 重建管线索引

The completed detector pipeline, rebuilt two-branch width-truth run, and rebuilt width
handoff are now bound into a replayable five-artifact index. The three-run chain and
five-role index passed their validators; hashes reject mixing older and new branches.
Pilot failures, saturation, boundary hits, and non-identifiability remain explicit.
See [`中文说明`](m1/m1_pipeline_index.zh.md) / [`English guide`](m1/m1_pipeline_index.en.md).

已完成的探测器管线、两分支线宽真值重建和线宽交接现组成可重放的五产物索引。
三段运行来源链和五模块索引均通过校验；哈希约束拒绝新旧分支误混。
试筛失败、饱和、触边与不可辨识状态均保留。

## Rebuilt width-truth branches / 线宽真值分支重建

The source recipe's backward-compatible `1.1.0` topology now rebuilds the 0.09 and
0.11 nm ILSF truth branches from local atomic/config inputs. Both completed five
stages (10/10 total), passed validation, and reproduce every prior source array
element-for-element. A new width handoff binds only these rebuilt truth sources and
the new detector pipeline's nominal/reference sources; its 2/2 stages completed.
Rows, fit attempts, arrays, and figures match the prior same-condition handoff,
while distinct provenance hashes remain recorded. See
[`中文说明`](m1/m1_width_truth_source_recipe.zh.md) /
[`English guide`](m1/m1_width_truth_source_recipe.en.md).

源端配方的向后兼容 `1.1.0` 拓扑现可从本地原子/配置输入重建 0.09 和 0.11 nm 两条
ILSF 真值分支。两分支 10/10 阶段完成、校验通过，全部源端数组与旧同条件结果逐元素
相同。新版线宽交接只绑定这两条新真值源及新管线的标称/参考源，2/2 步完成；报告行、
拟合尝试、数组与图示均复现前版，同时保留不同的来源哈希。

## Width-report handoff / 线宽报告交接

The new detector pipeline's 8192-pixel nominal and 2048-pixel radiance-reference
sources feed a two-state width report and figures. In the initial handoff, the 0.09/0.11 nm
truth sources were explicit, hash-bound older simulation branches, not outputs of the
new six-branch run. That local report/figure handoff completed 2/2
steps. Its 18 rows, attempts, four arrays, and two PNG hashes match the earlier
same-condition results. No independent ILSF calibration arm was run. See
[`中文说明`](m1/m1_width_pipeline_handoff.zh.md) /
[`English guide`](m1/m1_width_pipeline_handoff.en.md).

新管线的 8192 像素标称源和 2048 像素辐亮度参考源已接入两状态线宽报告及图示。
初版交接的 0.09/0.11 nm 真值来自两条显式、哈希绑定的旧模拟分支，
没有冒称新六分支产物。
本地报告/图示 2/2 步完成；18 行、全部尝试、四组数组及两张 PNG 哈希与此前
同条件结果一致。没有执行独立 ILSF 标定臂。

## Automatic detector-pilot handoff / 探测器试筛自动交接

The completed six-source run now feeds a generated, hash-bound pilot recipe through
one command. The local downstream run completed 8/8 steps and its top-level validator
passed. All six noise arrays match the earlier run element-for-element, and pixel/
electronics physical and numerical row fields agree. Provenance hashes differ because
the source artifact paths are new; they are deliberately not normalized away. See
[`中文说明`](m1/m1_detector_pipeline.zh.md) / [`English guide`](m1/m1_detector_pipeline.en.md).

现可用一条命令把已完成的六源端运行自动交给新生成的哈希绑定试筛配方。本地下游
8/8 步完成，顶层校验通过。六档噪声数组与旧运行逐元素相同，像素/电子学的物理和
数值结果字段一致；由于源端路径和来源链更新，来源哈希按预期不同，未被人为抹平。

## Six-branch detector source rebuild / 六分支探测器源端重建

A hash-bound recipe now independently rebuilds six upstream detector-pilot branches
from the local atomic snapshot and configuration files: preview, CPU scenarios,
CPU/fast-backend audit, background ablation, and source-continuum transfer. The local
run completed all 30 stages; every array in the six final source artifacts is
element-for-element equal to its earlier individually generated counterpart. This
is software replay consistency, not physical validation. The downstream detector
pilot recipe can now be connected through the automatic handoff above. See
[`中文说明`](m1/m1_detector_source_recipe.zh.md) /
[`English guide`](m1/m1_detector_source_recipe.en.md).

新配方现可从本地原子快照和配置，独立重建六条探测器试筛上游分支：预览、CPU 场景、
CPU/快速后端审计、背景消融、源端传输。本地 30/30 阶段完成；六个终点产物中的
全部数组均与此前各自运行的结果逐元素相同。这是软件重放一致性，不是物理验证。
下游噪声试筛现可通过上文自动交接命令连接。

## Detector-pilot replay recipe / 探测器试筛重跑配方

Stage two now reruns six fixed-radiance noise/recovery arms from hash-bound, validated
source-continuum artifacts, then regenerates pixel and electronics comparisons. The
local `v0.1.3` run completed all eight steps. Pixel statuses are `interior_only`,
`pilot_pass`, `pilot_pass` for 2048/4096/8192; electronics statuses are `pilot_pass`
at the 4096 baseline, `pilot_fail` for 30-count read noise, `saturated` for the
10000-count full well, and `pilot_pass` for half conversion. These are deterministic
simulation-screen statuses, not calibrated performance. Earlier failed runs `v0.1.0`–
`v0.1.2` remain as explicit diagnostic artifacts. See
[`中文说明`](m1/m1_detector_pilot_recipe.zh.md) / [`English guide`](m1/m1_detector_pilot_recipe.en.md).

第二阶段现可从六个有哈希约束、已验证的源端连续谱产物，重跑固定辐亮度噪声反演并
重新汇总像素与电子学两项试筛。本地 `v0.1.3` 八步均完成。2048/4096/8192 像素
分别为 `interior_only` / `pilot_pass` / `pilot_pass`；4096 像素电子学基准、30-count
读噪、10000-count 满阱、转换系数减半依次为 `pilot_pass` / `pilot_fail` /
`saturated` / `pilot_pass`。这些是模拟筛选状态，不是标定性能。此前失败的
`v0.1.0`–`v0.1.2` 均保留为诊断记录；其配方文件随后已纠正，因此这些旧运行
不能再通过当前文件身份的重放校验。

## Config-driven forward recipe / 配置驱动前向配方

A five-input, hash-bound recipe now rebuilds the M1 preview and three-scenario CPU sweep
without prior report directories. The local run completed both steps and all three
scenarios. Its 2048-pixel preview exactly matches the earlier saved expected-count array;
this is replay consistency, not physical validation. A missing or changed local atomic
snapshot blocks before output, and failed stages remain explicit. See
[`中文说明`](m1/m1_forward_recipe.zh.md) / [`English guide`](m1/m1_forward_recipe.en.md).

五输入文件哈希绑定配方现可不依赖旧报告目录，重新生成 M1 预览和三场景 CPU 谱。
本地两步完成，三个场景均成功；2048 像素预览的期望计数与先前同条件产物逐像素一致，
只说明可重放。缺失或变更本地原子快照会在写输出前阻止，失败阶段会明确保留。

## Cross-module simulation index / 跨模块模拟索引

Five validated artifacts are now connected through a hash-bound, bilingual index:
forward spectrum, pixel sampling, electronics, width inversion, and figures. Atomic and
line-selection identities and pilot/inversion scenarios agree. The index retains pilot
failures, saturation, boundary fits, and non-identifiability without a pooled accuracy
claim. The forward preview has a different instrument configuration; line selection and
source rights remain unreviewed. See [`中文说明`](m1/m1_pre_experiment_index.zh.md) /
[`English guide`](m1/m1_pre_experiment_index.en.md).

五类已验证产物现通过带哈希的中英双语索引关联：正演谱、像素采样、电子学、线宽反演和图表。
原子/谱线来源与试筛/反演场景一致；索引保留试筛失败、饱和、触边及不可辨识状态，
不合并为精度排名。正演预览采用不同仪器配置，谱线选择与原子来源许可仍待审核。

## M1 width figures / M1 线宽模拟图

The saved 8192-pixel report now has replayable CPU spectrum and fixed-fit parameter-error
figures. Three truth widths and three scenarios are displayed; all nine no-constraint
states remain without estimates, while six width-mismatch fixed fits are marked as
boundary-limited. The two PNGs and their manifest are source-hash-bound. See
[`中文说明`](m1/m1_width_ablation_figures.zh.md) /
[`English guide`](m1/m1_width_ablation_figures.en.md).

已从 8192 像素报告导出可复算的 CPU 谱图和固定宽度拟合误差图，覆盖三个真值线宽与三个
场景。九条无约束状态没有估计值，六条宽度失配的固定拟合标为触边。两张 PNG 与源报告
通过哈希关联；图和解释见上方中英文说明。

## File-backed M1 width-state report / M1 线宽状态文件报告

The optional reviewed-constraint arm is now connected to the file-backed runner and
CLI. A complete independent source/snapshot, SI width bounds, and two validated full-CPU
endpoint source artifacts are required. The `1.1.0` manifest adds the constraint residual
and all new input hashes; the existing `1.0.0` two-arm report still replays. A synthetic
test-only contract exercises the three-arm path, but no real calibration result is claimed.

可选独立约束组现已接入文件制运行器及 CLI。必须同时提供独立来源/快照、SI 线宽边界及
两端经过验证的完整 CPU 源产物。`1.1.0` manifest 新增约束残差和输入哈希；原有 `1.0.0`
两态报告仍可复算。三态路径只用合成测试契约验证了软件功能，尚无真实标定结果。

The new replayable runner consumes validated CPU/source artifacts and records fixed-ILSF
and explicit no-constraint states without inventing calibration. The 8192-pixel local run
covers nominal/control, 0.09 nm, and 0.11 nm truths across three scenarios: 18 rows, with
all nine no-constraint rows marked `not_identifiable`. The three fixed controls are
interior; the six width-mismatch fits are boundary-limited. Fixed-arm status, width error,
and saved weighted residual match the earlier independent systematic-mismatch report for
all nine cases (maximum saved residual difference 0). Input hashes, CPU-backed spectra,
all starts, and failures are retained and replayed.

新增可重算运行器，消费已验证的 CPU/源端连续谱产物，仅输出固定 ILSF 与明确的无约束
状态，不编造标定。8192 像素本地运行包含控制、0.09 nm、0.11 nm 三种真值和三个场景：
共 18 行，其中九条无约束行均为 `not_identifiable`。固定宽度控制组三项为内点，
六项宽度失配均触边。固定组状态、线宽误差与保存的加权残差逐项吻合上一步独立失配
报告（九项残差最大差 0）。输入哈希、CPU 真值谱、所有初值尝试与失败状态均可追溯重算。
[`中文说明`](m1/m1_width_ablation_report.zh.md) /
[`English guide`](m1/m1_width_ablation_report.en.md)。

## M1 constrained line–continuum–width inverse / M1 谱线—连续谱—线宽联合反演

The three-state width ablation now fits M1 excitation temperature, upper-state column
density, intrinsic Gaussian width, and source-continuum amplitude together; the reviewed
constraint state also fits ILSF FWHM. Missing constraint still returns `not_identifiable`
without optimizing five parameters. Failed attempts and separate pixel/calibration
residuals remain visible. The fixed-continuum-template path requires CPU-computed endpoint
templates to agree within `1e-8` relative L2 on the fit mask, otherwise it fails closed.
A test-only two-line case recovers all five synthetic parameters within 0.1% and meets
the prior `1e-3` CPU/fast count tolerance on its fit pixels. A file-backed replayable
scenario runner is now integrated with the admissibility gate.

三态宽度消融现已接入 M1 计数模型，可联合拟合激发温度、上能级柱密度、本征高斯线宽与
源端连续谱幅度；独立约束组另拟合 ILSF FWHM。缺少约束仍返回 `not_identifiable`，
不运行五参数优化。全部多初值失败与像素/标定残差分开记录。固定连续谱模板只有在
CPU 计算的 ILSF 两端模板于拟合掩膜上相对 L2 差不超过 `1e-8` 时才可使用，否则拒绝。
测试专用双线场景五项参数在合成真值 `0.1%` 内恢复，拟合像素的 CPU/快速计数满足已有
`1e-3` 容差。文件制、可重放的逐场景运行器现已接入准入检查。
[`中文说明`](m1/m1_constrained_width.zh.md) /
[`English guide`](m1/m1_constrained_width.en.md)。

## Gaussian width-decomposition kernel / 高斯双宽度数值内核

A restricted known-line-radiance inverse now keeps three states separate: fixed ILSF,
independently constrained intrinsic-plus-ILSF widths, and missing constraint. The last
returns `not_identifiable` without optimization. The constrained arm adds the reviewed SI
FWHM measurement and standard uncertainty as one weighted datum, rechecks provenance,
and records data and constraint residuals separately with all multistart outcomes. A
test-only synthetic single line recovers both widths within 0.01% when constrained; this
is an algorithmic check, not M1 joint-parameter or experimental validation. The same line
meets the recorded `1e-3` relative-L2 CPU-backend tolerance in the tested configuration.

新增已知谱线积分辐亮度条件下的双宽度数值内核，区分固定 ILSF、独立约束下联合拟合、
缺失约束三态；第三态直接返回 `not_identifiable`，不启动优化。约束组将已审核的 SI
宽度及标准不确定度作为独立加权观测，重新核对来源，分别记录谱线残差、约束残差与全部
多初值尝试。仅在合成单线软件测试中，两项宽度于 0.01% 内恢复；这是算法测试，不是
完整 M1 联合参数或实验精度验证。同一测试线的快速/CPU 正演对照满足已有 `1e-3`
相对 L2 容差，仅适用于本测试配置。
[`中文说明`](notes/gaussian_width_decomposition.zh.md) /
[`English guide`](notes/gaussian_width_decomposition.en.md)。

## M1 independent ILSF constraint gate / M1 独立 ILSF 约束门禁

A fail-closed API and CLI now require a separately sourced, reviewed ILSF-width snapshot
before a future two-width inversion may use an instrumental width constraint. The loader
checks source/version/date/hash, reviewed rights and approval, instrument identity,
wavelength medium and line coverage, positive SI width/uncertainty, and the constant-Gaussian
contract. Missing or pending input explicitly reports non-identifiability. This step adds
no calibration values and runs no two-width fit.

已增加默认拒绝的 API 与命令行门禁：后续双宽度反演必须先取得独立来源、完成审核的 ILSF
宽度快照。加载时核对来源/版本/日期/哈希、权利与审核状态、仪器身份、波长介质与谱线覆盖、
SI 宽度及正的不确定度、恒定高斯模型约束。缺失或待审输入明确报告不可独立辨识。
本步没有加入标定数值，也没有执行双宽度拟合。
[`中文说明`](m1/m1_ilsf_width_constraint.zh.md) /
[`English guide`](m1/m1_ilsf_width_constraint.en.md)。

## M1 Gaussian-width identifiability / M1 高斯线宽可辨识性

An analytic, hash-bound audit now tests the current line operator's width identity:
combined Gaussian variance is intrinsic variance plus ILSF variance. A numerical operator
test confirms equal pixel counts when the two widths are exchanged at fixed combined width.
Under the nominal 0.10 nm ILSF and 15–25 pm intrinsic-width bounds, the two 0.09 nm truth
cases require widths below the lower bound (one further case has no real equivalent), and
all three 0.11 nm cases require widths above the upper bound. All six analytic boundary
predictions agree with the six saved inverse statuses. A free two-width fit is therefore not
independently identifiable in this restricted line model without added information.

新增带输入哈希的解析审计，检验当前谱线算子的线宽恒等式：合成高斯方差等于本征方差与
ILSF 方差之和。算子数值测试确认，在合成宽度不变时交换两项宽度，像素计数一致。将真实
ILSF 0.09/0.11 nm 的三个场景映射到标称 0.10 nm ILSF 后，0.09 nm 档两项所需
本征线宽低于 15 pm 下界、另一项无实数解；0.11 nm 档三项均高于 25 pm 上界。
六项解析触边预测与保存的六项反演状态一致。没有额外信息时，当前受限谱线模型不能独立
识别同时放开的两项线宽。
[`中文说明`](m1/m1_ilsf_width_identifiability.zh.md) /
[`English guide`](m1/m1_ilsf_width_identifiability.en.md)。

## M1 noiseless systematic mismatch / M1 无噪声系统失配

At the 8192-pixel synthetic pilot, a replayable paired comparison now separates source-
continuum slope errors from Gaussian-ILSF-width errors with stochastic noise off and fixed
absolute source radiance. Five one-factor/control truths across three scenarios yield 30
inverse rows. All 15 truth-aware controls are interior. Nominal inversion of slope 0 or 0.40
remains interior but leaves weighted residual sums of squares around 3.7–4.2. For ILSF truths
0.09 or 0.11 nm against nominal 0.10 nm, all six nominal fits are boundary-limited, so their
intrinsic-width errors are not unconstrained bias estimates. CPU-backed inputs, attempts,
failure statuses, and source hashes are retained; no experimental accuracy is inferred.

在 8192 像素合成试运行档，新增关闭随机噪声、固定绝对源辐亮度的可重算配对实验，将源端
连续谱斜率误差与高斯 ILSF 宽度误差分开。5 个单因素/控制条件、3 个场景共形成 30 条反演
记录；15 条真值模型对照均为内点。标称模型反演斜率 0 或 0.40 时仍为内点，但加权残差
平方和约 3.7–4.2。若真实 ILSF 为 0.09 或 0.11 nm、反演固定 0.10 nm，6 条标称
反演全部触边，其线宽误差不可作为无约束偏差估计。CPU 正演输入、多初值尝试、失败状态
与来源哈希均保留；不推断实验精度。
[`中文说明`](m1/m1_systematic_mismatch.zh.md) /
[`English guide`](m1/m1_systematic_mismatch.en.md)。

## M1 second-seed and ordered stress points / M1 第二种子与有序压力点

A second independent detector-noise seed changes the 4096-pixel modeled interior/accurate
counts from 34/33 to 32/29 of 36, reversing its pilot decision. At 8192 pixels, the two
seeds give 36/36 and 35/35, both passing; 2048 fails the width rule under both. Ordered
4096-pixel read-noise points (3/10/20/30 counts) and full-well points
(65535/12000/11000/10000 counts) were independently rerun through CPU, source and noise
stages; all 12 same-seed one-factor pair checks pass. The 10000-count full well retains
3 and 1 saturated draws under the two seeds. Two seeds do not establish a pass probability
or real detector threshold, and 8192 is only a candidate simulation grid.

第二独立噪声种子使 4096 像素的内点/线宽准确内点数从 `34/33` 变为 `32/29`（共 36 次），
筛选判定随之翻转。8192 像素两次分别为 `36/36` 和 `35/35`，均通过；2048 两次均未
通过线宽条件。读噪 `3/10/20/30 counts`、满阱 `65535/12000/11000/10000 counts` 的
4096 像素单因素点已分别重跑 CPU、源背景和噪声链路，12 组同种子配对物理检查全部通过；
满阱 10000 counts 的两个种子分别保留 3 次和 1 次采样饱和。两种种子不足以估计通过
概率或真实探测器阈值，8192 目前只是后续模拟的候选网格。
[`中文说明`](m1/m1_electronics_seed_sweep.zh.md) /
[`English guide`](m1/m1_electronics_seed_sweep.en.md)。

## M1 one-factor electronics stress / M1 电子学单因素压力测试

At the fixed 4096-pixel pilot, independent full-CPU/source/noise reruns varied only one
assumed per-pixel factor: read noise 3→30 counts, full well 65535→10000 counts, or effective
count conversion 1.0e8→5.0e7 counts m² sr J⁻¹. A hash-bound summary verifies the common
physical source and CPU count-scaling law. Baseline modeled interior/width-accurate counts are
34/33 of 36; higher read noise gives 31/27 and fails, lower full well retains three saturated
draws and fails, while half conversion remains 34/33 and passes this single-seed pilot.

在固定 4096 像素档上，分别仅改变假设的每像素读噪 `3→30 counts`、满阱
`65535→10000 counts` 或有效计数转换 `1.0×10⁸→5.0×10⁷ counts·m²·sr·J⁻¹`，
每档均重新执行 CPU、源背景与含噪反演。带哈希的汇总检查共同物理源及 CPU 计数缩放律。
基线内点/线宽准确内点为 `34/33`（共 36 次）；较高读噪为 `31/27` 且不通过，较低
满阱保留 3 次饱和样本且不通过，转换减半仍为 `34/33` 并在本次固定种子试运行中通过。
[`中文说明`](m1/m1_electronics_sensitivity.zh.md) /
[`English guide`](m1/m1_electronics_sensitivity.en.md)。

## M1 fixed-radiance pixel sampling / M1 固定辐亮度像素采样

At fixed assumed 0.10 nm Gaussian ILSF and 200–1100 nm band, independent CPU/source/noise
runs now compare 2048, 4096, and 8192 pixels. The original per-grid 1%-of-peak background
normalization changed absolute source radiance, so a new provenance-bound reference switch
holds SI source radiance fixed across grids. All new source grids and CPU backend audits pass
recorded tolerances. Modeled-background interior/width-accurate-interior counts are
34/25, 34/33, and 36/36 out of 36; ignored-background width-accurate interiors are zero
at all three grids. These are synthetic pilot decisions, not instrument specifications.
The new hash-bound comparison independently verifies fixed instrument and scenario settings,
CPU integrated-line-count conservation (maximum relative drift `4.95e-16`), and the two-part
90% rule. Its first pilot-passing grid is 4096 pixels for seed 40812 only; the
second seed first passes at 8192 pixels.

在假设的 0.10 nm 高斯 ILSF 和 200–1100 nm 波段下，已重新计算 2048、4096、8192
像素的 CPU 正演、源端背景和含噪反演。原先逐网格的“线峰 1%”背景归一会改变绝对源辐
亮度，因此新增带来源哈希的参考开关，将其在三档固定。新源网格及 CPU 后端审计均达到
既定容差；建模背景的内点/线宽准确内点数依次为 `34/25、34/33、36/36`（每档 36 次），
忽略背景三档均无线宽准确内点。这只是模拟试运行，不构成仪器规格建议。
新增带哈希的汇总器，独立核对仪器与场景不变量、CPU 谱线总计数守恒（最大相对差
`4.95×10⁻¹⁶`）及双重 90% 规则；首个通过档为 4096 像素仅是种子 40812 的结果，
第二种子下首个通过档为 8192 像素。
[`中文说明`](m1/m1_pixel_sampling_fixed_source.zh.md) /
[`English guide`](m1/m1_pixel_sampling_fixed_source.en.md)。

## M1 fixed-pixel resolution comparison / M1 固定像素分辨率对照

Independent full-CPU, source-background, and paired-noise runs now compare assumed Gaussian
ILSF FWHM values of 0.50, 0.25, and 0.10 nm on the same 2048-pixel grid. The 0.10 nm case
needed a refined 90,001→180,001-point source grid after the original grid missed tolerance.
Both new three-scenario CPU/fast-backend audits pass recorded tolerances. Modeled-background
interior fits improve from 6/36 to 25/36 to 34/36; fits that are both interior and within
10% intrinsic-width error improve from 2/36 to 11/36 to 25/36. None meets the two-part
90% pilot screen. Ignored-background fits remain boundary-limited in all 108 draws.

现已在相同 2048 像素网格上，分别对假设高斯 ILSF FWHM `0.50、0.25、0.10 nm` 重新执行
完整 CPU 正演、源端背景传输与配对噪声反演。0.10 nm 档的原网格未达容差，改用
`90,001→180,001` 点后通过；两档新增 CPU/快速后端三场景审计均通过。已建模内点数
依次为 `6/36、25/36、34/36`，同时为内点且线宽误差不超过 10% 的数量为
`2/36、11/36、25/36`；均未达到双重 90% 筛选线。忽略背景的 108 次拟合全部触边。
[`中文说明`](m1/m1_resolution_comparison.zh.md) / [`English guide`](m1/m1_resolution_comparison.en.md)。

## M1 noisy exposure screen / M1 含噪曝光筛选

An exposure-aware paired inverse now scales the existing line, source-background, and dark
expected counts while rebuilding the fast line operator and count weights. Six local exposure
points from 0.05 to 0.80 s were screened with the same three scenarios and 12 draws each.
Modeled-background interior solutions rise to 25/36 at 0.60 s but remain below the explicit
90% pilot criterion; 0.80 s is expected-saturated in the fixed fit window. Ignoring background
has no interior solutions at any unsaturated point. No stable unsaturated exposure is identified
in this grid, and the pilot is not uncertainty coverage.

现可在同一源端背景模型和拟合窗口下只改变曝光，按比例更新谱线、背景与暗计数，同时重建
快速谱线算子和每个曝光点的计数权重。本地六点扫描覆盖 0.05–0.80 s，三场景各 12 次。
已建模组在 0.60 s 达到 25/36 内点，但仍未满足明确的 90% 试运行筛选线；0.80 s 在
固定拟合窗口内期望饱和。忽略背景组在所有未饱和点均无内点解。本扫描未找到稳定且未
饱和的曝光点，也不能作为不确定度覆盖率评定。
[`中文说明`](m1/m1_source_background_exposure_sweep.zh.md) /
[`English guide`](m1/m1_source_background_exposure_sweep.en.md)。

## M1 paired stochastic inverse / M1 配对随机反演

A reproducible, common-draw detector-noise ensemble now runs modeled/ignored source-background
inverse arms, with off, shot-only, and shot-plus-read ablations. The local three-scenario pilot
has 36 draws per noisy mode. All 72 fits per mode returned solutions, but 66 were boundary-limited:
30/36 even with background modeled, and 36/36 when ignored. Noise-off has 3 interior modeled and
3 boundary-limited ignored fits. This exposes poor noisy width recoverability under the chosen
exposure and bounds; 12 draws/scenario are not coverage calibration.

现可用同一次探测器采样配对执行源端背景“建模／忽略”反演，含无噪声、仅散粒、散粒加读出
三档消融。本地三场景试运行中，每个含噪档各 36 次采样、72 次拟合；全部有解，但 66 次
触边：已建模 30/36，忽略背景 36/36。无噪声档已建模 3 个内点、忽略背景 3 个触边。
这暴露了当前曝光和边界下的含噪线宽恢复困难；每场景 12 次不构成覆盖率标定。
[`中文说明`](m1/m1_source_background_noise.zh.md) /
[`English guide`](m1/m1_source_background_noise.en.md)。

## M1 source-background paired inverse / M1 源端背景配对反演

The source-propagated background now enters noise-free paired fits with fixed masks, weights,
bounds, and starts. All 18 local fits returned solutions: 9 modeled fits are interior and
9 ignored-background fits are boundary-limited. Relative to the corresponding detector-template
fit, the maximum absolute parameter shift is `5.3e-10%` in the modeled arm and `5.1e-4%` in the
boundary-limited ignored arm. This is a same-assumption shape comparison, not experimental validation.

源端背景已进入固定像素、权重、边界与起点的无噪声配对反演。本地 18 组全部得到优化解：
建模组 9 个为内点，忽略组 9 个触边。相对计数空间模板同臂结果，三参数最大绝对相对
位移分别为 `5.3e-10%` 和 `5.1e-4%`；后者触边，不应当作稳定估计。这里只比较同一
数值假设下的背景路径，不是实验验证。
[`中文说明`](m1/m1_source_background_recovery.zh.md) /
[`English guide`](m1/m1_source_background_recovery.en.md)。

## M1 source-side smooth continuum transport / M1 源端平滑连续谱传输

A switchable unit-SI source-radiance template now passes through the existing response, ILSF,
and pixel integration before linear pre-saturation superposition with saved M1 line counts.
The local `45,001→90,001` source-grid check passes both declared `1e-3` metrics. Nine joint
scenarios compare with the earlier detector-count template: fit-pixel relative L2 difference
is `7.14e-5`, maximum fit-pixel difference is below `0.0083 count`, and no new saturation occurs.
This is transport of an assumed smooth source, not identification of a plasma-continuum mechanism.

新增可关闭的 SI 源端谱辐亮度模板，经原有响应、ILSF、像素积分后，在饱和前与 M1 谱线
期望计数线性叠加。本地 `45,001→90,001` 点背景网格检查两项指标均满足 `1e-3` 容差。
九个联合场景与既有计数模板比较：拟合像素相对 L2 差 `7.14e-5`，最大像素差小于
`0.0083 count`，无新增饱和。这里只研究假设平滑源谱的仪器传输，不识别具体等离子体
连续辐射机制。
[`中文说明`](m1/m1_source_continuum.zh.md) / [`English guide`](m1/m1_source_continuum.en.md)。

## M1 smooth detector-background ablation / M1 平滑计数背景消融

A switchable, explicit smooth additive detector-count template now supports off, modeled-amplitude,
and ignored-background M1 recovery arms. In the local nine-scenario `1%` peak-background study,
off and modeled arms each have 9 interior solutions; modeled intrinsic-width shift from off is
at most `2.96e-7` relative. All nine ignored-background solutions are boundary-limited, with
`χ²≈3586–3622` versus about `2.2e-10` for the other arms. The template is a count-space
numerical assumption, not a plasma continuum model or measured background.

新增可开关、参数明确的平滑探测器计数背景模板，对照关闭背景、拟合已知形状的背景幅度、
以及注入但忽略背景三臂。在本地九场景、峰值 1% 背景假设下，前两臂各有 9 个内点解；
已建模背景引起的线宽相对位移至多 `2.96e-7`。忽略背景臂的九个解全部触边，
`χ²≈3586–3622`，另两臂约 `2.2e-10`。模板只是计数空间数值假设，非等离子体
连续辐射模型或实测背景。
[`中文说明`](m1/m1_background_ablation.zh.md) / [`English guide`](m1/m1_background_ablation.en.md)。

## M1 paired joint recovery / M1 联合场景配对反演

Nine saved full-CPU expected spectra and nine same-parameter fast-backend spectra were fitted
with the same fixed mask, CPU-derived weights, bounds, and three starts per observation. All
9 paired scenarios recovered; all 54 starts succeeded, with 73 fit pixels per scenario and no
boundary or cross-start inconsistency. The fast-self control recovered truth numerically.
The full-CPU input induced relative shifts below `3.21e-8` in excitation temperature and
`6.18e-10` in column density, but `0.429%–0.641%` in intrinsic width. This isolates a
deterministic backend recovery shift, not experimental uncertainty.

将九个完整 CPU 期望谱及同参数的快速后端自洽谱分别输入同一套多起点反演，固定掩膜、
CPU 权重、边界和三个起点。9/9 配对场景恢复，54/54 起点成功，每场景使用 73 像素，
无边界解或跨起点不一致。快速自洽对照在数值精度内恢复真值；完整 CPU 输入带来的
激发温度与柱密度相对位移分别小于 `3.21e-8`、`6.18e-10`，本征线宽为
`0.429%–0.641%`。这是确定性后端反演位移，不是实验不确定度。
[`中文说明`](m1/m1_joint_recovery_bias.zh.md) / [`English guide`](m1/m1_joint_recovery_bias.en.md)。

## M1 joint backend CPU-golden audit / M1 联合场景后端一致性审计

The existing M1 optimizer already reevaluates its nonlinear forward at every candidate, so a
large-step recomputation switch would be redundant. Instead, the analytic Gaussian count backend
was compared with the saved full-CPU spectra for all nine joint-step scenarios. All 9 are within
the recorded `1e-3` relative-L2 and `7e-3` active-pixel maximum-relative tolerances; observed
ranges are `3.376e-5–3.386e-5` and `4.312e-4–4.342e-4`. This is numerical agreement under the
restricted generic-instrument assumptions, not experimental validation.

现有 M1 优化器每次评估都重算非线性正演，因此不增加重复的“大步长重算开关”。改为对九个
联合扰动完整 CPU 谱审核解析高斯快速计数后端：9/9 行满足预设相对 L2 `1e-3`、有效像素
最大相对差 `7e-3` 容差；实得范围分别为 `3.376e-5–3.386e-5`、
`4.312e-4–4.342e-4`。这是受限通用仪器假设下的软件数值一致性，不是实验验证。
[`中文说明`](m1/m1_joint_backend_audit.zh.md) / [`English guide`](m1/m1_joint_backend_audit.en.md)。

## M1 joint full-forward shape comparison / M1 联合扰动完整正演对照

The new nine-scenario joint sweep combines excitation-temperature and intrinsic-width changes
at `±5%/±10%`. It compares each full-CPU result on the previous fixed pixel mask and count
metric with both the fine-step local Jacobian and a finite-additive isolated-variant prediction.
All 9 local forward scenarios passed grid QC; 8/8 corners compared at assumed `0.1 s`.
Local-linear relative error is `4.68%–5.16%` at `5%` and `9.60%–10.07%` at `10%`;
finite-additive interaction error is `0.043%–0.045%` and `0.083%–0.092%`.
These are simulation-only shape diagnostics, not an experimental breakdown threshold.

新增 9 场景温度—本征线宽联合假设扫描，在先前固定像素掩膜和计数权重上，将完整 CPU
正演分别与细步长局部雅可比、单参数有限扰动相加预测比较。本地 9/9 场景通过网格检查，
`0.1 s` 假设下 8/8 角点完成对照。线性近似相对误差在 5% 档为 `4.68%–5.16%`、
10% 档为 `9.60%–10.07%`；有限扰动相加后的交互误差分别为 `0.043%–0.045%`、
`0.083%–0.092%`。这是模拟谱形诊断，不是实验失效阈值。
[`中文说明`](m1/m1_joint_shape_linearity.zh.md) / [`English guide`](m1/m1_joint_shape_linearity.en.md)。

## M1 local shape step-size audit / M1 局部谱形步长审计

A new nine-scenario, full-CPU M1 assumption sweep uses symmetric `±5%/±10%` excitation-
temperature and intrinsic-width changes. A source-bound analysis profiles brightness on one
common pixel mask and fixed reference-count metric, builds two central fractional Jacobians,
and records cosine, singular values, numerical rank and coarse/fine difference. All 9 local
scenarios passed grid checks. At assumed `0.1 s`, the two Jacobians are numerical rank 2 and
differ by about `0.734%`; the column cosine stays near `−0.003`. Thirty focused and adjacent
tests passed before the final brightness-limit audit field; its four focused tests, targeted
Ruff and mypy then passed. The full suite was not rerun. This is not experimental precision.

新增 9 场景完整 CPU M1 假设扫描，分别对激发温度和本征线宽施加对称 `±5%/±10%`
数值扰动。来源绑定的分析在同一像素掩膜和固定参考计数权重下消除亮度，构造两档中心
差分雅可比，记录方向余弦、奇异值、数值秩及粗细步长差。9 个本地场景均通过网格检查。
假设 `0.1 s` 下，两档雅可比数值秩均为 2，相对差约 `0.734%`，列余弦接近
`−0.003`。末次亮度上界审计字段调整前，30 项定向及相邻测试通过；调整后 4 项
定向测试、Ruff 和 mypy 再次通过，未重跑全套测试。这不是实验精度。

## M1 finite-scenario shape geometry / M1 有限场景谱形几何

A new source-bound pixel artifact compares two non-reference M1 scenario changes on their
three-way common usable mask. Each brightness scale is refitted with the same symmetric fixed
count-variance metric, then signed/absolute residual cosines are recorded; zero residuals and
failures remain explicit. In the local `0.01/0.1/1 s` 12-line assumption run, temperature–width
cosines are about `−0.014/−0.003/−0.130`, not near collinear under this metric. Nineteen
focused and adjacent tests, targeted Ruff and mypy pass; the full suite was not rerun. This is
finite-scenario geometry, not experimental identifiability.

新增绑定来源哈希的像素产物：两个非参考 M1 场景在三方共同可用掩膜上，以相同的对称
固定计数方差度量分别重拟合亮度，并记录带符号与绝对谱形残差余弦；零残差和失败保留
明确状态。本地 12 线 `0.01/0.1/1 s` 模拟假设下，温度—线宽余弦约为
`−0.014/−0.003/−0.130`，在此度量下不接近共线。19 项定向及相邻测试、Ruff 与
mypy 已通过，未重跑全套测试。这是有限场景几何，不是实验可辨识性。

## M1 cross-exposure band comparison / M1 跨曝光波段对照

A new non-overwriting, source-bound JSON/PNG report compares matched leave-one-region-out M1
ablations across exposure assumptions without changing the region partition. The local
`0.01/0.1/1 s` run retains all 156 exposure–scenario–region rows and exposure-specific
saturation counts. The higher-excitation-temperature top removed region shifts from `750.39 nm`
to `912.30 nm` between the first two unsaturated exposures, while the doubled-width top region
remains `811.53 nm` across all three. Twenty-five focused and adjacent tests, targeted Ruff
and mypy pass; the full suite was not rerun. The ranking is simulation-conditional, not an
experimental line recommendation.

新增不可覆盖、绑定来源哈希的 JSON/PNG 多曝光报告，在相同区域划分下对照逐区移除结果。
本地 `0.01/0.1/1 s` 假设共保留 156 条“曝光—场景—区域”记录及各档饱和像素数。
提高激发温度的首位移除邻域在前两档无饱和曝光之间从 `750.39 nm` 转向
`912.30 nm`；线宽翻倍的首位邻域在三档均为 `811.53 nm`。25 项定向及相邻测试、
Ruff 和 mypy 已通过，未重跑全套测试。排序只在当前模拟条件下成立，不是实验选线建议。

## M1 leave-one-band-out ablation / M1 逐波段移除消融

The saved M1 shape atlas now feeds a leave-one-exclusive-region-out analysis. It refits a
nonnegative brightness factor on the retained pixels under the same fixed count variances and
saturation mask; unavailable or failed refits retain explicit statuses. The local `1 s`
assumption run completed 52 scenario–region rows. Removing the `912.30 nm` neighborhood lowers
the higher-excitation-temperature squared distance by about `41.93%`; removing `811.53 nm`
lowers the doubled-width squared distance by about `25.92%`. Effects are conditional and not
additive line information. Twenty-five focused and adjacent tests, targeted Ruff and mypy pass;
the full suite was not rerun.

已保存的 M1 谱形图谱现可逐次移除一个互斥谱线邻域，在保留像素上按同一固定计数方差和
饱和掩膜重新拟合非负整体亮度；源场景不可用或重新拟合失败均保留状态。本地 `1 s`
假设共生成 52 条“场景—区域”记录。移除 `912.30 nm` 邻域使提高激发温度场景的
距离平方下降约 `41.93%`；移除 `811.53 nm` 邻域使线宽翻倍场景下降约 `25.92%`。
这些是有条件的消融结果，不能作为可加的单线信息。25 项定向及相邻测试、Ruff 和
mypy 已通过，未重跑全套测试。

## M1 shape-residual atlas / M1 谱形残差图谱

A new saved-artifact command maps the fixed-weight, free-brightness residual at a selected
exposure to signed pixel values and additive, mutually exclusive nearest-line neighborhoods.
It preserves saturated masks and unavailable scenarios and verifies both source identities and
region-to-pixel sums. In the local `1 s` assumption run, higher excitation temperature and
intrinsic width retain profiled distances of about `9.637` and `6.057`, concentrated in different
line neighborhoods; doubled column density reduces to round-off. Thirty-six focused and
adjacent tests, targeted Ruff and mypy pass; the full suite was not rerun. No experimental
inference follows.

新增基于已有产物的图谱命令：在选定曝光下保存整体亮度消融后的带符号像素残差，并按
互斥的最近谱线邻域做可加汇总；同时保留饱和掩膜和不可分析场景，核验输入身份与
区域—像素求和。本地 `1 s` 假设中，提高激发温度和本征线宽翻倍仍分别有约 `9.637`
和 `6.057` 的消融后距离，集中区域不同；柱密度翻倍仅剩数值舍入量。36 项定向与
相邻测试、Ruff 和 mypy 已通过，未重跑全套测试；不据此作实验反演结论。

## M1 free-brightness ablation / M1 自由整体亮度消融

The exposure/noise contrast now reports both a fixed-brightness distance and a fixed-weight,
nonnegative overall-brightness profile on the identical usable pixel set. A full-well cap,
zero-reference and numerical-failure statuses are explicit; schema 1.1 keeps older reports
readable. In the local 0.1 s assumption run, doubling column density profiles at scale 2 and
reduces distance 120.89 to numerical zero, while temperature and width changes retain shape
residuals. Twenty-one related tests, targeted Ruff and mypy pass; the full suite was not rerun.

曝光—噪声对照现在同时给出固定亮度距离，以及在相同可用像素上、固定噪声权重下允许非负
整体系数后的距离。满阱系数上界、零参考与数值失败均有明确状态；新版 1.1 保持旧报告可读。
本地 0.1 s 假设结果中，柱密度翻倍的最优系数为 2，距离从 120.89 降至数值零；温度与
线宽变化保留谱形残差。21 项相关测试、定向 Ruff 和 mypy 通过，未重跑全套测试。

## M1 scenario exposure/noise contrast / M1 场景曝光—噪声对照

A new saved-artifact analysis scales the complete-CPU M1 scenario spectra across explicitly
chosen exposures, using the existing shot/read/ADC count-variance approximation for two
independent frames. It excludes bad and expected-saturated pixels under either hypothesis,
retains every failure status, and emits a non-overwriting, checksummed JSON bound to the
scenario and instrument hashes. The local four-scenario run completed all 12 rows over
0.01/0.1/1 s; no detection-probability or calibrated-SNR claim follows.

新增基于已保存整谱产物的曝光对照：只改变显式曝光时间，沿用两次独立采集假设下的
散粒/读出/ADC 计数方差近似；两种假设中任一达到满阱的像素和坏点均排除。全部失败状态
保留，输出不可覆盖、绑定场景和仪器哈希的 JSON。本地四场景在 0.01/0.1/1 s 共 12 行
完成；不据此宣称检出概率或实测信噪比。

Twenty related tests, targeted Ruff and mypy pass; the full suite was not rerun. Both current
and legacy M1 scenario artifact schemas are accepted with explicit reference semantics.
20 项相关测试、定向 Ruff 和 mypy 通过，未重跑全套测试；新版与旧版 M1 场景产物均按
明确的参考场景语义处理。

## M1 signed scenario differences / M1 带符号场景差谱

The M1 scenario artifact now fixes the first configured scenario as its sole reference and
retains signed detector-pixel differences, relative L1 change, peak absolute change and normalized
shape total variation. Reference failures are explicit, not silently replaced. New schema 1.1
artifacts are checked against their spectra; older schema 1.0 reports remain readable. A local
four-scenario rerun converged 4/4 and its artifact passed validation. These deterministic changes
do not establish detectability or experimental precision.

M1 场景产物现固定配置中的首个场景为唯一参考，保留带符号探测器像素差、相对 L1 变化、
最大绝对像素差和归一化谱形差。参考失败时明确标记，不静默换基准。新版 1.1 产物逐项
核对差谱与原谱；旧版 1.0 仍可读取。本地四场景重算 4/4 收敛，产物校验通过。
这些确定性差异不等同于可检出性或实验精度。

## M2 runtime rate–topology binding / M2 运行时速率—拓扑绑定

Both file-bound M2 forward entry points now check a rate snapshot's recorded topology SHA-256
against the loaded topology before calculation. A mismatch, or a request-bound rate snapshot
without a topology hash, is rejected. Legacy snapshots lacking both binding hashes remain
usable but are labelled `unbound_legacy` in replay artifacts or experimental input identities;
matching hashes are labelled `matched`. Fifteen focused M2 tests and 72 adjacent regression
tests, plus targeted Ruff and mypy, pass. The full suite was not rerun. This is provenance
enforcement, not validation of rate physics.

文件式 M2 正演与实验 M2 前向接口现于计算前核对速率快照记录的拓扑 SHA-256 和实际加载
拓扑。错配、或记录请求哈希但缺少拓扑哈希的快照会被拒绝。两项绑定哈希都缺失的旧快照
继续可用，但在审计产物或实验输入身份中标为 `unbound_legacy`；匹配时标为 `matched`。
15 项 M2 定向测试、72 项相邻回归测试以及 Ruff 和 mypy 通过，未重跑全套测试。
这只加强来源绑定，不证明速率物理正确。

## M1 full-spectrum scenario comparison / M1 整谱场景对照

A versioned four-scenario M1 comparison now varies excitation temperature, upper-level column
density and intrinsic Gaussian width through the full generic-instrument forward chain. Each
scenario retains a grid-convergence result or an explicit QC/model failure. A non-overwriting
PNG/NPZ/manifest artifact has an integrity validator. The local Ar I assumption run completed
4/4 scenarios with no saturated pixels, relative L1 refined-grid differences of about
1.02–1.05e-4 and maximum-pixel differences of about 9.25–9.41e-5 against a 1e-3 threshold.
Source-rights restrictions keep that derived artifact
local; no experimental or M2 physical-accuracy claim follows.

新增带版本的四场景 M1 对照：激发温度、上能级柱密度和本征高斯线宽变化均经过完整通用仪器
正演；逐场景保留网格收敛或明确的 QC/模型失败。不可覆盖的 PNG/NPZ/清单可独立检查。
本地 Ar I 假设运行 4/4 成功、无饱和像素，加密网格相对 L1 差异约 `1.02–1.05e-4`，
最大像素差占峰值之比约 `9.25–9.41e-5`，均低于 `1e-3` 阈值。衍生图受原子来源权利
状态约束，仅本地保存；不据此声称实验或 M2
物理准确性。

## BOLSIG+ import output preservation / BOLSIG+ 导入输出保全

Rate-snapshot and rejected-row-report writers now use exclusive creation. Repeating an import at
the same output path fails without modifying the earlier result or its failure record. Synthetic
writer and CLI rerun tests pass; no physical input or calculation changed.

速率快照及失败行报告现只允许创建新文件。对同一路径重复导入会报错，旧结果和失败记录保持不变。
合成写入器及命令行重跑测试通过；本次未改动任何物理输入或计算。

## M2 external-run request binding / M2 外部求解请求绑定

The BOLSIG+ import command now requires the validated run-request bundle. It rejects reduced-field
grid, process-column order, mapped-level, or bound-input identity drift before writing a rate
snapshot. New snapshots retain the request-content and topology-file hashes. Synthetic tests cover
accepted and rejected interchange tables, including a complete CLI handoff. Thirty-six related
tests plus targeted Ruff and mypy pass; the full suite was not rerun. This does not execute the
external solver or supply physical collision rates.

BOLSIG+ 导入命令现须提供已校验的执行请求目录；约化电场轴、过程列顺序、映射能级或所绑定
输入身份不一致时，不写入速率快照；新快照记录请求内容及拓扑文件的哈希。
合成测试覆盖接受与拒绝路径及完整命令行交接；36 项相关测试、定向 Ruff 和 mypy 通过，
未重跑完整测试集。本次没有运行外部求解器，也没有新增物理碰撞速率。

## M1 line-level preview inspection / M1 逐线预览查看

An existing, integrity-checked M1 preview can now report each selected transition's wavelength,
intrinsic integrated radiance, and fraction of the selected-line total. The read-only command
does not rerun physics or imply measured detector counts. Synthetic tests cover numerical values,
the CLI and changed-array rejection; real atomic-source rights remain unchanged.

现可从通过完整性检查的 M1 预览中，按选线顺序查看每条跃迁的波长、本征积分辐亮度和相对份额。
只读命令不重算物理模型，也不把本征辐亮度误称为实测探测器计数。合成测试覆盖数值、命令行和
数组被改动时的拒绝行为；原子来源的权利状态不变。

## M2 rate-import state binding / M2 速率导入状态绑定

The BOLSIG+ interchange importer now requires an explicit reduced-CR topology. It checks the
topology against the atomic snapshot ID and file hash, takes the ground-reservoir ID from that
topology, and rejects mapped targets outside it. Synthetic tests include the committed 15-state
topology. This is an interface correction; no physical rates were added or validated.

BOLSIG+ 中间表导入现须显式提供约化 CR 拓扑，并核对拓扑所绑定的原子快照 ID 与文件哈希；
激发源态取自拓扑的基态储库，拓扑外的目标态会被拒绝。合成测试覆盖仓库中的 15 态拓扑。
本次只修复接口，没有新增或验证物理速率。

Verification for this change: 29 focused tests, targeted Ruff and mypy passed. The full suite was not rerun.
本次验证：29 项相关测试、定向 Ruff 和 mypy 通过；未重新运行完整测试集。

At the earlier 2026-09-17 checkpoint, 340 tests, Ruff and strict mypy passed on Python 3.13.12.
The measured total line coverage then was 87%; coverage was not recomputed for this change.

## Pre-experiment code-preparation checkpoint

The reusable M1 preview, generic spectrometer, local 12-line Ar I example, static artifact
validator, experimental file-intake/forward interfaces, failure-retaining trial artifact and
debug-only objective boundary are ready for software use. The plotted local preview was visually
checked and its hash-bound artifact revalidated. The command and real-data insertion points are
documented in `docs/pre_experiment_code_ready.md`. This checkpoint does **not** authorize the
provisional physical inputs, certify measured calibration, generate M2 rates or validate any
experimental inverse result. Actual real-data end-to-end rehearsal awaits supplied, reviewed data.

## Completed foundation

- [x] Python package, isolated environment, CI, lint, type checking, and tests.
- [x] Repository-level scientific and provenance constraints in `AGENTS.md`.
- [x] Versioned atomic, experiment, and result-identity schemas.
- [x] Atomic YAML loading, validation, and SHA-256 file identity.
- [x] M0 optically thin line radiance.
- [x] Gaussian, Lorentzian, and Voigt line profiles.
- [x] Pixel integration and M1 effective Boltzmann populations.
- [x] Optional analytic pseudo-Voigt ILSF support-tail mass control, isolated in a numerical
  accuracy module and propagated through generic detector simulation and M1 preview. Synthetic
  pure-Lorentz area and detector-count tests record the fixed-12-FWHM ablation; the Chinese
  accuracy note distinguishes truncation loss from finite-grid and quadrature error.
- [x] Optional M1 preview source-grid convergence control regenerates intrinsic spectra on
  midpoint-refined grids and checks deterministic signal pixel counts, minimum line/ILSF sampling,
  and an independent finer-grid CPU comparison. Attempt records and explicit nonconvergence/error
  status are retained; the saved preview binds initial/final point counts and audit records.
- [x] Local 12-line Ar I grid-checked preview rebuilt and statically validated at 90,001 source
  points and 2,048 pixels. The 45,001→90,001 deterministic signal-count differences are relative
  L1 0.0004174003 and max-pixel-over-peak 0.0003763935 against the explicit 0.001 threshold;
  only the source-bound local artifact is retained outside the release.
- [x] M1 selected-line-to-detector-pixel transfer and excitation-temperature elasticity map:
  12 lines reconstruct the existing expected signal to relative L1 `1.95e-16`; 59 pixels meet
  the explicit support floor, while no-signal and below-floor pixels remain separately recorded.
  NPZ/CSV/PNG plus hash manifest are generated locally; this is an assumption-only result, not
  an electron-temperature or experimental diagnostic. Chinese and English guides are paired.
- [x] Fixed-spectrum M1 exposure tradeoff over the generic instrument: all 5×12 line/scenario
  statuses retained; the local assumption-only run has 35 usable, 14 below-SNR and 11 expected
  peak-saturated outcomes, with 0/0/0/1/18 saturated pixels by exposure. A changed-exposure
  software test agrees with the CPU forward chain; the local artifact is ignored because atomic
  source rights remain unreviewed. Chinese and English guides document the thresholds.
- [x] Deterministic, full-CPU M1 multi-exposure fusion: quantized count frames, saturation/bad
  masks, dark-subtracted rates, inverse-variance weights and predicted rate uncertainty are
  retained. The local 0.01/0.1/10 s simulation has 18 saturated pixels only in the long frame,
  yet all 2,048 pixels retain at least one usable frame. Nonlinearity is explicitly blocked;
  this is not a measured-noise or dynamic-range validation. Chinese/English guides are paired.
- [x] Relative response, Gaussian ILSF, expected counts, detector noise, and saturation mask.
- [x] Polynomial wavelength calibration and covariance propagation.
- [x] External rate-table log interpolation with no silent extrapolation.
- [x] Reduced rate-matrix assembly and constrained/open steady-state reference solves.
- [x] Weighted least squares and local Jacobian/SVD diagnostics.
- [x] End-to-end synthetic M1 observation pipeline.
- [x] Configurable general-purpose OES spectrometer model (200–1100 nm geometry by default),
  including wavelength-dependent pseudo-Voigt ILSF, response, pixel integration, nonlinearity,
  saturation, ADC quantization, dark/read noise, bad pixels, and cosmic rays.
- [x] Reproducible Sobol/LHS design generation, MAP estimation, and profile diagnostics.
- [x] NIST ASD Ar I import adapter with local filtering, stable IDs, provenance, and file hashes.
- [x] Provisional 12-line Ar I candidate set spanning 696.5431–912.2967 nm.
- [x] Rights-aware LXCat rate-snapshot adapter without bundling contributor-owned data.
- [x] Versioned deterministic M1 reference arrays, metadata, manifest, report, and figure.
- [x] Provisional 15-state reduced Ar I topology: one ground reservoir, four 4s levels, and ten 4p
  levels bound to the exact NIST snapshot hash.
- [x] Typed electron-impact process classes and named process switches with explicit ablation output.
- [x] Closed, density-constrained reduced-CR simulation with non-negativity, conservation, rank, and
  steady-state residual checks.
- [x] End-to-end M2 software path from CR populations through selected transitions to generic
  spectrometer counts, including wavelength-medium validation.
- [x] Test-only 54-condition M2 solver and full-forward stress audits. The latter carries every
  condition through CR populations, intrinsic lines and 16-pixel detector counts, retains staged
  failures and per-pixel outputs, and verifies stepwise-process ablation in all 27 matched pairs.
  These software checks do not establish physical M2 accuracy; see
  `docs/m2_solver_stress_audit.{zh,en}.md` and `docs/m2_forward_stress_audit.{zh,en}.md`.
- [x] File-bound, synthetic-only M2 forward replay command with a versioned numeric configuration,
  explicit atomic/topology/rate/instrument inputs, topology-to-atomic hash check, six input hashes
  in the non-overwriting report, and an end-of-run source-drift check. Tests use temporary
  synthetic files; no atomic or rate values are bundled for physical inference.
- [x] Standalone M2 forward-artifact integrity check for schema 1.1: canonical-content SHA-256,
  contiguous attempts, retained failure statuses, status totals and per-pixel count/mask identities.
  Legacy unsigned reports fail explicitly. A local 54-record test-only replay passes the static
  checker; this does not rerun or validate the physics.
- [x] Hash-bound, non-overwriting M2 synthetic pair preview from an already validated report:
  deterministic largest-count-contrast pair selection among successful unsaturated matches,
  source/selection manifest, pixel CSV and visually inspected two-panel PNG. The local 27-pair
  test-only grid selects one clear software-ablation example; no actual Ar M2 spectrum is implied.
- [x] Whole-grid M2 synthetic ablation overview from the same validated report: all 54 attempts
  accounted for across 27 condition pairs; failure, missing-variant, saturation and zero-baseline
  statuses retained in a non-overwriting, hash-bound CSV/figure/manifest. The local test-only heatmap
  was visually checked, including a small nonzero effect that must not be rounded to zero; see
  `docs/m2_forward_ablation_overview.{zh,en}.md`. It is not a physical Ar prediction.
- [x] Test-only M2 rate-group sensitivity reruns the same file-bound grid at hypothetical
  `0.9×/1.0×/1.1×` first-order-rate scales without editing source rate tables. All 162 attempts
  and 54 condition/variant comparisons are retained in non-overwriting, hash-bound JSON/CSV;
  the disabled-stepwise ablation control has zero response to its group's multiplier. Source
  identities and the factor-to-audit binding are explicit; see `docs/m2_rate_sensitivity.{zh,en}.md`.
- [x] All-group synthetic M2 rate sensitivity ranking: four electron-impact groups rerun on
  identical inputs and factors, with all 648 attempts kept in per-group artifacts. Only complete
  baseline-grid comparisons receive ranks by median absolute elasticity; failed or saturated
  groups remain explicitly unranked. The test-only ranking and hashes are in a non-overwriting
  CSV/manifest; see `docs/m2_rate_group_ranking.{zh,en}.md`.
- [x] Pixel-resolved synthetic M2 rate-sensitivity atlas: every baseline condition and detector
  pixel retained across four groups; a relative analysis-support floor distinguishes meaningful
  signal support from tiny numerical tails, without claiming a measured detection threshold.
  The local one-line fixture has only two fully comparable central pixels, so it does not yet
  establish multiline spectral discrimination; see `docs/m2_pixel_sensitivity.{zh,en}.md`.
- [x] Official LXCat 2 Puech Ar complete-set download, content hash, 42-process parser, and unique
  energy/configuration mapping to all four 4s and ten 4p NIST levels.
- [x] Strict BOLSIG+ interchange-table import boundary with exact 14-process mapping, input/output
  hashes, no silent extrapolation, and persisted failed-row reports.
- [x] Provenance-bound effective 4s-to-ground relaxation contract with exact four-state coverage,
  topology validation, result identity, and explicit ablation behavior.
- [x] M6 batch foundation: enforced dataset tiers, unit-bearing parameter domains, deterministic
  child seeds, QC/model-failure separation, failure retention, artifact hashing, and DATA_CARD.
- [x] Batch artifact schema 1.1 stores saturation, bad-pixel, and cosmic-ray masks per sample and
  pixel, with explicit availability flags; schema 1.0 remains readable as a legacy format.
- [x] `EXP-AR-v1.0.0` real-data intake boundary with confined read-only paths, per-file source and
  rights metadata, SHA-256 verification, strict SI CSV contracts, calibration/measurement
  cross-references, retained failures, and a separate identified human-approval gate.
- [x] Versioned M2/G2 readiness audit with exact file identities, semantic validators, explicit
  approval requirements, preserved blocked/failed records, a frozen evaluation-plan schema, and no
  automatic scientific pass path. The first audit is correctly blocked: 1/10 satisfied, 9/10
  blocked, 0 failed, decision `not_evaluated`.
- [x] Immutable M2 physical-input human-review packet binding the exact NIST snapshot, 12 selected
  transitions, 15-state topology, eight process controls, and 14 LXCat ground-excitation mappings;
  approval remains a separate identified decision and restricted cross-section arrays are omitted.
- [x] Solver-neutral BOLSIG+ external-run request with exact source/config hashes, a draft 41-point
  logarithmic reduced-field grid, 14 ordered process columns, immutable derived files, and explicit
  `prepared_not_executed` status. Native input/output and rates remain external deliverables.
- [x] Four-state effective-relaxation evidence request binding the exact atomic/topology hashes,
  existing enabled/required process switch and ablation, and six condition/evidence requirements;
  status remains blocked and no universal or placeholder rate is present.
- [x] Generic OES calibration-acquisition contract bound to the exact simulation-only instrument
  configuration: five empty SI machine-table schemas, 17 missing acquisition/provenance fields,
  seven pending human checks, immutable request bundle, and a rendered/inspected eight-sheet
  workbook. No measured calibration value or acceptance threshold is supplied.
- [x] Read-only experimental observation adapter binding the exact manifest, audit report, data root
  and source hashes; it exposes immutable raw counts, dark counts, calibration arrays and all three
  masks, requires wavelength-medium and pixel alignment, supports an explicit non-approved
  development policy, and preserves every failed measurement as a reason-coded blocked record.
- [x] Versioned experimental preprocessing interface with exact matched-dark subtraction, an
  explicit process switch and false-switch ablation, retain-or-mask negative-count policy, immutable
  corrected arrays, pluggable count-variance protocol, weighted-inference readiness, and retained
  upstream/provider failures. No gain, read-noise, Poisson, clipping, or fallback-weight assumption
  is supplied.
- [x] Experimental calibration-to-instrument compiler with an explicit pixel-center-to-edge policy,
  strict ILSF/response edge coverage, source-hash-bound detector electronics, bad-pixel transfer,
  approval separation, dark-current double-count prevention and ablation, and retained wavelength,
  response and absolute-conversion uncertainties. Full uncertainty propagation remains explicitly
  unimplemented and no electronics value is bundled.
- [x] Experimental prediction/likelihood context with strict measurement, preprocessing,
  calibration, pixel, mask and dark-current alignment; full-axis and selected residuals; retained
  invalid-prediction/provider failures; and correlated Gaussian evaluation gated on separately
  supplied count variance and an approved full-calibration covariance provider. Neither missing
  uncertainty source receives a fallback.
- [x] Unified deterministic calibrated-detector prediction for intrinsic M1 and M2 spectra,
  including source-array hashes, exact preprocessing/calibration/instrument identities, strict
  no-extrapolation source-grid checks, independently digitized sample/dark paths, nonlinear-safe
  matched-dark subtraction, and an identity-checked bridge to experimental comparison. Stochastic
  detector noise and cosmic rays are disabled in this likelihood-facing path.
- [x] Parameterized experimental M1 log-forward factory binding actual atomic/line-selection
  file hashes, reviewed-status visibility, explicit source grid, calibrated detector prediction
  and experimental comparison; each call retains parameter, source, physics, instrument or
  comparison failure status. No optimizer or experimental M1 accuracy claim is attached.
- [x] Parameterized experimental M2 log-forward factory binding atomic/topology/rate/selection
  hashes, optional effective relaxation and named process switches to CR populations, intrinsic
  lines, calibrated pixels and experimental comparison. Each attempted evaluation retains its
  physical parameters, intermediates and explicit failure code. Test-only line-of-sight scaling
  and both stepwise-excitation and effective-relaxation ablations pass; G2 and weighted experimental
  inference remain blocked.
- [x] In-memory experimental M1/M2 trial ledger with contiguous attempt indices, immutable numeric
  input capture, model/measurement identity checks, complete blocked and unexpected-exception
  retention, finite-sequence execution, and separate raw-comparison versus weighted-likelihood
  counts. It has no objective, optimizer, artifact writer or experimental parameter claim.
- [x] Re-runnable pre-experiment M1 spectrum preview from an external atomic snapshot, provisional
  line selection and simulation-only generic spectrometer: explicit assumption config, deterministic
  intrinsic/pixel arrays, visually inspected PNG, non-overwriting hash-bound local artifact and
  static integrity validator. The local Ar I example shows 12 lines over 650–950 nm, with zero
  saturated pixels; it is not measured or calibrated, and its NIST-derived arrays/figure are not
  committed while redistribution status is unresolved.
- [x] Non-overwriting M1/M2 experimental forward-trial JSON artifact with a separate SHA-256
  manifest and integrity CLI: complete success/failure order, nonfinite input tokens, raw pixel
  predictions/residuals, distinct weighted-likelihood status, atomic/observation/calibration and
  available rate/relaxation provenance, and M2 process-ablation diagnostics. Only test-only
  synthetic artifacts have been written; no experimental fit or scientific approval is produced.
- [x] Failure-retaining experimental weighted-objective adapter for M1/M2: default scalar access
  stays blocked without a scientific authorization decision, and an explicitly marked software-
  debug mode returns a finite negative log likelihood only after the actual weighted comparison
  succeeds. Missing variance/covariance and failed forwards retain reason codes; there is still
  no real-data optimizer run or scientific inference claim.
- [x] M1 selected-line design audit, counting distinct upper energies rather than mistaking
  branching lines for independent temperature-slope information. Its local nominal-instrument
  run reports energy span/reference excitation temperature and adjacent spacing in ILSF FWHM and
  pixel widths; actual wavelength/ILSF calibration, atomic review and temperature accuracy remain
  separate checks.
- [x] Same-upper-level-set M1 candidate screen across the external 4p→4s line pool: versioned
  signal/spacing assumptions, one line per upper level before extra branches, all pool-line
  selection/rejection statuses retained, and paired count-space Fisher diagnostics. The local
  comparison can change nominal precision without increasing the atomic energy span; no set is
  approved or frozen for experiment, and source rights remain unresolved.
- [x] Frozen-set CPU M1 Fisher sensitivity to exact zero, ±10% hypothetical response tilt, and
  ±20% hypothetical ILSF FWHM tilt. All variant/set records retain rank, saturation and failure
  status; nominal screen ID and exact config hash are bound. The local five-variant run completed,
  but numerical outcomes from the rights-unknown source are not committed as release artifacts.
  No calibration-bias, experimental-precision or line-choice approval is inferred.
- [x] Local synthetic M1 instrument-mismatch bias check: each hypothetical instrument variant
  generates Asimov counts, while the frozen nominal instrument fits the same two line sets. Both
  parameter bias and weighted lack-of-fit are retained, together with optimizer/bound/failure
  statuses and exact screen/robustness hashes. The local rights-unknown-source numerical output
  is not a committed report; measured calibration and experimental interpretation remain absent.
- [x] No-prior CPU M1 instrument-nuisance Fisher audit on frozen line sets: one five-parameter
  Jacobian supplies fixed/response-only/ILSF-only/both-free switch ablations on the same pixel
  mask. Every rank and available uncertainty/correlation or failure status is retained, and the
  exact screen/robustness inputs are hash-bound. The local numerical output is not committed while
  atomic-source redistribution rights remain unknown; full rank is not experimental approval.
- [x] File-backed external full-calibration covariance snapshot for one frozen experimental
  reference prediction: confined NPZ/method/metadata reads, exact source/review/file identities,
  full-pixel PSD check and existing likelihood-provider integration. It blocks stale intake,
  alternate predictions and unreviewed or mutated source files while retaining raw comparisons.
  No matrix has been inferred from incomplete calibration inputs or released as a real result.
- [x] Per-measurement experimental M1 forward rehearsal API joins prepared observations,
  calibrated instrument, likelihood, M1 context and ordered trial ledger. It retains every
  measurement in input order with stage/reason codes, including upstream and missing-input blocks;
  synthetic tests exercise raw comparisons and trial failures. Real data are not yet available.
- [x] Hash-checked, confined file/CSV entry and read-only `experiment run-m1-rehearsal` command
  for the same M1 rehearsal. Synthetic file-chain tests cover an approved raw comparison and a
  pending-review block; the user-facing runbook is in Chinese. No real spectra were run.
- [x] Sixteen-sample synthetic tiny contract artifact with 14 successes and two deliberately
  retained model failures; this artifact has no plasma-physics interpretation.
- [x] Provenance-bound 128-sample M1 debug assumption-domain artifact: 123 successes, five retained
  saturation QC failures, zero model failures, plus a static inspection report and figure.
- [x] Audited multi-start WLS/MAP wrappers that preserve every optimizer failure or exception and
  report boundary hits, scaled solution separation, and cross-start inconsistency.
- [x] M7 exact integrated-line M1 recovery baseline over all 128 M6 design points: 128 successful
  recoveries, all five source QC failures retained, and per-start diagnostics persisted.
- [x] Restricted analytic line-to-pixel backend for flat response and constant Gaussian ILSF,
  guarded by CPU-golden agreement tests and explicit rejection of unsupported instrument modes.
- [x] M7 stochastic detector-count recovery over all 128 M6 samples with shot/read/ADC weighting,
  saturation masking, eight starts, preset software-QC thresholds, and a static inspection figure:
  64 pass and 64 retained QC failures, with no optimizer/model failures.
- [x] Non-deployable known-intrinsic-width oracle ablation: boundary hits fall from 33 to 15, but
  software-QC pass count rises only from 64 to 70 and excitation-temperature failures remain 51,
  isolating low-count line-ratio information as the dominant limitation in this assumption study.
- [x] Full-rank local Fisher covariance diagnostics with explicit rank-deficient failure semantics,
  plus a 128-sample retrospective warning-rule evaluation: predicted uncertainty correlates with
  excitation-temperature error (Spearman 0.570), but 61.0% recall is insufficient for hard gating.
- [x] Locked independent-seed M1 holdout with exact generation-contract and decision-rule checks:
  128 diagnostics completed without model failure; Fisher-warning precision is 91.2%, recall 67.5%,
  specificity 90.2%, and predicted/actual error Spearman correlation 0.764. The warning remains
  non-deployable as a hard gate because 25 acceptable holdout realizations were rejected.
- [x] M1 local-identifiability assumption map over seven column-density levels, four constant
  Gaussian ILSF widths, and four detector-crop windows: all 112 points are retained and full rank,
  while 44 meet the fixed excitation-temperature uncertainty rule. At the reference slice, coarse
  resolution primarily destroys intrinsic-width information; narrower spectral coverage raises the
  signal level needed for excitation-temperature recovery. All fast-backend variants pass the
  recorded CPU-golden tolerance on a 90,001-point reference grid.
- [x] Replayed the independent-seed 128-sample batch under schema 1.1 and consumed all three stored
  detector masks in count recovery. All 1,920 compared numerical/status fields match the legacy
  recovery exactly; all 128 records identify `stored_per_pixel` as the mask source.

## Awaiting real research inputs

- [ ] Human-reviewed Ar I 12-line selection (stable IDs and source snapshot are implemented).
- [ ] Revisit upper-energy leverage and branch redundancy when selecting/finalizing the actual
  8–12 experimental lines; the provisional selection has now been machine-audited, not frozen.
- [ ] Reviewed electron–Ar cross-section source and generated rate tables.
- [ ] Reviewed, condition-specific effective 4s relaxation source and four-state rate snapshot.
- [ ] Spectrometer wavelength/ILSF/response calibration data.
- [ ] Experimental operating envelope and raw export examples.
- [ ] A machine-valid and human-approved `EXP-AR-v1.0.0` intake manifest for those real files.
- [ ] Calibrated-instrument recovery with wavelength-dependent response/ILSF nuisance parameters,
  uncertainty propagation, and experimental spectra.
- [ ] Human-reviewed M2 topology and exact process-to-cross-section mapping (provisional topology is
  implemented, machine validated, and assembled into an eight-item pending review packet).

NIST ASD atomic constants are stored only as ignored local snapshots with source identity and
hashes. No cross sections, calibration observations, or experimental spectra have been invented or
bundled. The generic instrument parameters are explicit simulation assumptions, not calibration.

## Verification commands

- `python -m pytest --cov=arspectwin --cov-report=term-missing`
- `python -m ruff check .`
- `python -m mypy src`
- `arspec instrument validate configs/instruments/generic_silicon_oes_v1.yaml`
- `arspec instrument prepare-calibration-request configs/experiments/generic_oes_calibration_acquisition_request_v0.1.0.yaml configs/instruments/generic_silicon_oes_v1.yaml <new_bundle>`
- `arspec instrument validate-calibration-request <bundle>`
- `arspec instrument validate-electronics <snapshot.yaml> <source-file>`
- `arspec experiment inspect-observations <manifest.yaml> <intake-report.json> <data-root>`
- `arspec experiment inspect-preprocessing <config.yaml> <manifest.yaml> <intake-report.json> <data-root>`
- `arspec model validate-cr configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml <atomic.yaml>`
- `arspec data validate-rates <rate_snapshot.yaml>`
- `arspec data validate-bolsig-request <request_bundle>`
- `arspec review validate-physical-input-decision <packet.json> <decision.yaml>`
- `arspec model validate-relaxation-request <request_bundle>`

- 2026-11-20：750–850 nm、1024像素标准CLI正演、导出和811 nm波段流程已实际运行；结果与限制见 `docs/m2_instrument_window_20261119.zh.md` / `.en.md`。未运行全库测试或实验仪器验证。

- 2026-11-20：自定义窗口结果可生成双语谱图预览；图稿整体审计尚未通过，具体限制见 `docs/m2_instrument_window_20261119.zh.md` / `.en.md`。

- 2026-11-20：窗口绘图现复用既有来源校验并拒绝负期望计数，四项针对性测试通过；图稿正式审计尚未完成。

- 2026-11-20：窗口谱图已补项目样式标记和双语PDF碰撞检查；完整工作站审计未重跑，具体见中英文仪器窗口说明。

- 2026-11-20：已保存仪器窗口可通过 `arspec simulate plot-instrument-window` 生成双语图；运行依赖项目根目录和本机绘图环境，完整图稿审计限制未改变。

- 2026-11-20：新窗口图具有源结果与图文件对应记录，为只读平台接入提供基础；尚未接入页面，旧图保持不变。

- 2026-11-20：M2可通过独立启动入口只读查看选定的已保存窗口图；实际HTTP验证通过，浏览器视觉验收待做。

- 2026-11-23：M2窗口页中文图显示与英文切换经本地浏览器验证；浏览未创建任务。

- 2026-11-23：M2已支持启动时登记多个保存窗口并切换；两窗口HTTP联调通过，多窗口浏览器视觉待验。

- 2026-11-24：多窗口浏览器切换与PNG下载已核对，语言入口和当前波段标记已接入，相关格式检查通过。

- 2026-11-24：已保存窗口可展开核对算例与仪器条件，两窗口中英文HTTP验证通过。

- 2026-11-24：完成两自定义仪器窗口的确定性留出比较。固定亮度首位 2 eV，补偿后首位 3 eV，原五候选排序保留。详见 [中文说明](m2/m2_window_holdout_20261124.zh.md) 和 [English](m2/m2_window_holdout_20261124.en.md)。

- 2026-11-24：两个自定义窗口候选库与评分覆盖完成。700–900 nm完整覆盖原两线定义，两个窗口原十线覆盖均不完整。见 [中文说明](m2/m2_window_library_20261124.zh.md) 和 [English](m2/m2_window_library_20261124.en.md)。

- 2026-11-24：700–900 nm 同窗完整两线有限库对照完成。亮度补偿下固定密度与β首位3 eV，仅放开β首位1 eV。详见 [中文](m2/m2_window_two_line_mean_20261124.zh.md) 和 [English](m2/m2_window_two_line_mean_20261124.en.md)。

- 2026-11-24：完成 700–900 nm 九线确定性检索。自由组两政策首位3 eV，1 eV温度第三。见 [中文](m2/m2_window_nine_line_mean_20261124.zh.md) 和 [English](m2/m2_window_nine_line_mean_20261124.en.md)。

- 2026-11-24：执行 700–900 nm 留出谱线增补，原两线加 810.3693 nm 后两政策四组均由3 eV排首位。见 [中文](m2/m2_window_line_additions_20261124.zh.md) 和 [English](m2/m2_window_line_additions_20261124.en.md)。

- 2026-11-28：700–900 nm 离散库留出覆盖 2.25、2.5、2.75 eV。新完成的两端查询中，三线组合将最近库温度排在首位，2.25 eV 截断表算例的分差仍小。见 [中文](m2/m2_window_local_holdouts_20261128.zh.md) 和 [English](m2/m2_window_local_holdouts_20261128.en.md)。

- 2026-11-28：20 组留出分差可追溯至各谱线窗口及所选候选。2.25 eV 截断表的三线小分差来自共享窗口分差减少与新增窗口的抵消。见 [中文](m2/m2_window_local_gap_20261128.zh.md) 和 [English](m2/m2_window_local_gap_20261128.en.md)。

- 2026-11-28：M2 匹配仪器窗口已可只读查看留出检索与逐窗分差，并下载三份 CSV 和两份来源清单。两窗口中英文 HTTP 验收通过，访问产生零任务。见 [中文](m2/m2_instrument_window_20261119.zh.md) 和 [English](m2/m2_instrument_window_20261119.en.md)。

- 2026-11-28：保存窗口可通过 `Start-ArSpecTwin-M2-Window.ps1` 启动，使用 `-WithHoldouts` 同时打开留出结果入口。两种模式实启通过，Windows 控制信号停机复测已写入 `stopped`。见 [中文](m2/m2_instrument_window_20261119.zh.md) 和 [English](m2/m2_instrument_window_20261119.en.md)。

- 2026-11-28：窗口正演目录可直接进入同窗候选检索。4% 壁面返回算例新传播两组计数，实跑 1,080 个候选，两政策的温度排序均由 3 eV 居首。见 [中文](m2/m2_window_forward_retrieval_20261128.zh.md) 和 [English](m2/m2_window_forward_retrieval_20261128.en.md)。

- 2026-11-28：窗口正演与排序已有单命令入口，由库给出窗口设置，故障注入确认检索失败后可单独重试。750–850 nm 实跑 1,080 拟合，两政策排序与同像素间距的宽窗一致。见 [中文](m2/m2_window_forward_retrieval_20261128.zh.md) 和 [English](m2/m2_window_forward_retrieval_20261128.en.md)。

- 2026-11-28：固定 700–900 nm 与光学响应，对照 1024、2048、4096 像素。两政策均保持 3／2 eV 前两位，4096 像素下领先分差缩小约 6%。见 [中文](m2/m2_window_sampling_20261128.zh.md) 和 [English](m2/m2_window_sampling_20261128.en.md)。

- 2026-12-01：完成 L0–L6 物理审查与 P0 均匀介质传输算子，110 项定向测试通过。历史 Ridge 报告重放失败已定位至分组渲染顺序。见 [中文](PHYSICS_AUDIT.md) 和 [English](PHYSICS_AUDIT.en.md)。
