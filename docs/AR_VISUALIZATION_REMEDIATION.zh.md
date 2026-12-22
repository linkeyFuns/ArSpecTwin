# Ar Application Readiness — 科学可视化问题整改报告

日期：2026-12-22。基线：`main@19911ff`。本报告记录直接影响科研可信度的可视化与导出问题整改，不修改生产物理模型、常数、算法、容差、科学门禁或冻结契约 `contract_v2.py`。

## 1. AR-08 非均匀波长网格时间分辨图

- **问题**：AR-08 瞬态光谱立方体的波长网格是自适应非均匀网格（7,108 点，744–756 nm），相邻间距最小 `2.757e-5 nm`、最大 `2.0833e-3 nm`，最大/最小比约 `75.55`。旧图使用 `imshow` + 等间距 extent，会把非均匀波长采样错误显示为等间距像素。
- **整改**：科研图集中的时间分辨图改用 `pcolormesh(wavelength_nm, time_us, ...)`，直接使用权威物理波长坐标与非均匀网格；集合对象设置 `rasterized=True`，在保留正确物理坐标的同时将 SVG/PDF 保持为小体积嵌入图像（约 59 KB / 29 KB，避免此前 160 MB 矢量矩形）。
- **验证**：`atlas/atlas.json` 的 `verification.ar08_time_resolved_physical_coordinate` 记录网格范围、最小/最大间距、非均匀比与绘制方法；`atlas_physical_coordinates_units_attribution_sources_verified` 检查通过。

## 2. 谱线身份与归属

- **问题**：旧图集曾用最近采样峰匹配 NIST 跃迁来标注混合谱，可能把混合峰强制归属给最近原子线。
- **整改**：
  - 图集 Ar I/Ar II 谱线标注改为直接读取 `AR-LINE-01/characteristic_lines.csv` 中的真实原子数据库跃迁（仅 `isolated` 且来自 NIST 快照的跃迁），不再使用采样峰最近邻归属；
  - 新表明确区分三类身份：`atomic_transitions.csv`（`table_type=atomic_database_transition`）、`computed_line_intensities.csv`（`table_type=computed_line_integrated_radiance`）、`sampled_peaks.csv`（`table_type=sampled_grid_peak`）与 AR-07 `instrument_peaks.csv`（`table_type=instrument_observation_peak`）；
  - 真实逐线计算在 `AR-LINE-01` 中按实际原子跃迁与权威核心 `atomic_m1_line_radiance` / `atomic_cr_spectrum` 计算，0.1 nm 内原子重叠标记为 `blended` 并排除出干净比值对。
- **验证**：`atlas.json` 明确记录 `line_attribution_source=atomic_database_transitions_only`、`nearest_sampled_peak_attribution_used=false`；`AR-LINE-01` 检查 `characteristic_lines_all_from_atomic_data=true`、`ratio_pairs_isolated=true`。

## 3. CSV 转义、数值往返与米制坐标

- `_write_csv` 改用标准库 `csv.writer`（正确转义逗号、引号、换行），浮点数默认 `.17g` 保留 IEEE-754 往返精度；波长列表同时保留权威 `wavelength_m`（米制）与十进制文本 `wavelength_nm`。
- AR-04/AR-05 扫描计数 CSV 原 `.12g` 坐标改为 `_nm_coordinate_text` 与 `.17g` 计数；AR-03 33,378 行 `wavelength_nm` 文本全部唯一；`AR-LINE-01` 及扫描/观测输出遵循相同规则。
- 新增 `test_csv_uses_rfc_escaping_and_roundtrip_precision` 回归测试，验证引号/逗号转义与浮点往返。

## 4. 图集坐标、单位、来源与空白区检查

- `atlas/atlas.json` 记录每幅图标题、完整图注、单位、数据来源、PNG/SVG/PDF 文件与复现命令；`atlas/README.md` 同步生成。
- 所有声明来源路径均存在；6 幅图均有单位与图注。
- `plot-gap-checks.json` 记录 16 项光谱图检查，线谱/图集在阈值为空及超过间隔限制处断开，不发生跨空白区域连线；时间分辨图不适用该线图规则但已改用非均匀物理坐标 `pcolormesh`。
- `AR-LINE-01` 特征线图使用散点而非跨波长折线，避免不同谱线间产生误导性连线。

## 5. 结论

可视化整改覆盖物理坐标、非均匀网格、谱线身份、单位、来源与导出精度；所有检查纳入脚本 `verification.json`，不改变既有物理计算结果。
