# ArSpecTwin — Ar Application Readiness 阶段报告

日期：2026-12-22。基线：`main@19911ff`（PR #49 合并提交）；任务分支 `codex/ar-application-readiness`。保持 PR #47 与非 Ar 物种暂缓，不新增平行求解器、配置体系或工作台；未修改生产物理模型、常数、默认假设、数值算法、科学容差、科学门禁或冻结契约 `contract_v2.py`。

## 1. 本轮交付

1. **科学可视化问题整改报告**：[AR_VISUALIZATION_REMEDIATION.zh.md](AR_VISUALIZATION_REMEDIATION.zh.md)
2. **Ar 特征谱线分析案例及可复现配置**：`reports/ar-application-readiness-20261222/cases/AR-LINE-01/` 与 [AR_CHARACTERISTIC_LINE_ANALYSIS.zh.md](AR_CHARACTERISTIC_LINE_ANALYSIS.zh.md)
3. **逐线计算强度与线强比数据**：AR-LINE-01 `computed_line_intensities.csv`（657 行）、`line_ratios.csv`、`sensitivity.csv`、`self_absorption_instrument.csv`、`instrument_peak_ratio_effects.csv`；AR-01/02/04/07 另导出 `computed_line_intensities.csv`，AR-07 导出 `instrument_peaks.csv`。
4. **核心原子数据复核清单**：[AR_CORE_ATOMIC_DATA_REVIEW_CHECKLIST.zh.md](AR_CORE_ATOMIC_DATA_REVIEW_CHECKLIST.zh.md) 与 `atomic-data-review-checklist.json`。
5. **AR-EXP-01 阻塞报告**：[AR_EXP_01_EXPERIMENTAL_PREPARATION.zh.md](AR_EXP_01_EXPERIMENTAL_PREPARATION.zh.md) 与 `experiment-preparation.json`。
6. **科学回归与工程质量门禁**：见第 6 节。

## 2. 必要科学整改

- **AR-08 非均匀波长网格**：时间分辨图改用 `pcolormesh` 直接使用 744–756 nm 的物理自适应网格（间距 2.757e-5–2.083e-3 nm，最大/最小比 75.55），并光栅化以控制 SVG/PDF 体积；不再用等间距 `imshow`。
- **区分三类身份/数据**：
  - 原子数据库跃迁：`atomic_transitions.csv` / `characteristic_lines.csv`（`table_type=atomic_database_transition`）；
  - 逐线计算强度：`computed_line_intensities.csv`（`table_type=computed_line_integrated_radiance`，权威核心计算）；
  - 采样峰与仪器观测峰：`sampled_peaks.csv`（`sampled_grid_peak`）、AR-07 `instrument_peaks.csv`（`instrument_observation_peak`）。
- **禁止采样峰强制归属**：图集 Ar I/Ar II 标注改用 `AR-LINE-01/characteristic_lines.csv` 中实际 NIST 孤立跃迁，不再以最近采样峰匹配；混合峰由原子 0.1 nm 重叠计数标记为 `blended`。
- **CSV 转义与精度**：`_write_csv` 使用标准库 `csv.writer` 处理逗号/引号/换行；浮点 `.17g` 往返精度；光谱、观测、扫描与逐线/比值表均保留米制 `wavelength_m` 权威坐标，`wavelength_nm` 用十进制文本保留亚 ULP 差异；新增 CSV 转义与往返测试。
- **图集验证**：`atlas.json` 记录 6 幅图的坐标、单位、图注、来源存在性与物理坐标验证；`atlas_physical_coordinates_units_attribution_sources_verified` 通过；16 项光谱图检查无跨空白错误连线。

## 3. 特征谱线分析结果摘要

- 特征线清单：Ar I 15 条、Ar II 15 条、Ar I CR 15 条；完整逐线计算 657 行；全部来自实际原子数据/权威核心。
- **Ar I 激发温度比值对** 750.5935 / 912.5471 nm：1.0 eV 比值 0.5441；0.8→1.4 eV 变化 0.4715→0.6409；全区间比值对数灵敏度 `0.548`（单线约 `-1.06` 至 `-1.43`），单线强度与柱密度简并。
- **Ar II 独立给定比值对** 309.4300 / 480.7364 nm（0.2 nm 孤立筛选）：1.8 eV 比值 0.6615；参数化独立温度 1.4→2.6 eV 变化 0.3161→1.4649（全区间对数灵敏度 `2.477`）；仅表示独立给定上态敏感性，不代表自洽电离平衡。
- **CR 比值对** 750.3869 / 912.2967 nm（空气坐标；与 NIST 用标准空气色散转换做跨数据源重叠检查，不按最近采样峰归属）：Te=2.5 eV、ne=1e16 m^-3 比值 1.6406；Te 1.5→3.0 eV 比值 1.9542→1.4500（对数灵敏度 `-0.431`）；ne 1e15→3e16 m^-3 比值 1.6620→1.5964（对数灵敏度 `-0.0118`），说明单比值主要响应 Te，需多线/多工况辨识 Te–ne。
- **自吸收**：AR-06 DCMS 下 811.5311 nm 衰减 0.3505、840.8210 nm 0.2191、842.4648 nm 0.2135、763.5106 nm 0.1861、810.3693 nm 0.1419；最大线衰减 DCMS 0.4617、HiPIMS 0.6016（亚稳态假设 5e16/1.5e17 m^-3）。
- **仪器分辨率**：763.7208 / 795.0362 nm 源谱比值 2.55826；阵列 2.55770（-0.022%），扫描单色仪 2.54470（-0.530%）。
- **可辨识性结论**：见 [AR_CHARACTERISTIC_LINE_ANALYSIS.zh.md](AR_CHARACTERISTIC_LINE_ANALYSIS.zh.md) §4。

## 4. 核心原子数据人工复核准备

`atomic-data-review-checklist.json` 覆盖 15 态网络（15 态，14 个快照能级 + 模型基态）、29 条 CR 谱线、20 条核心 Ar II 谱线、Puech 14 条映射过程、NGFSRDW stage157 34 条逐级过程与 stage158 6 条 4s 混合过程，并分离五类状态：

- 数据完整性核验：`verified_by_sha256_and_manifest_schema`（已完成的仅机器完整性）；
- 单位与数值核验：`pending_human_review`；
- 能级/过程映射：`machine_mapping_pending_human_review`；
- 科学适用域：`pending_human_review`；
- 人工科学审批：`not_granted`（`human_review_granted=false`，未自动升级）。

## 5. AR-EXP-01 首次纯氩实验比较状态

- 本地 `data/raw/`、`data/processed/`、`data/calibration/` 未发现可合法使用的纯氩实验光谱；`experiment-preparation.json` 状态为 `BLOCKED_MISSING_EXPERIMENTAL_DATA`，未生成虚假实验结果。
- 已准备可运行流程与输入清单：选定计划波段 745–815 nm（Ar I 4p–4s 孤立线，可实际替换），复用 spectro-acq、spectra-platform、现有 `research_preparation.load_research_preparation_package`、`research_workflow.run_research_workflow` 及主分支实际存在的只读接口 `GET /api/experiment/status`、`POST /api/experiment/inspect-intake`；比较指标为波长残差、相对强度、孤立线强度比与理论-观测残差。
- 负责人提供合法真实光谱、标定/响应/仪器元数据与许可后，按 [AR_EXP_01_EXPERIMENTAL_PREPARATION.zh.md](AR_EXP_01_EXPERIMENTAL_PREPARATION.zh.md) 执行实际比较。

## 6. 科学边界与工程门禁

- 保持真实 Ar I/Ar II 耦合 CR、EEDF 审核与真实仪器标定的独立科学门禁：`EXP-AR-v1.0.0` `PAUSED / BLOCKED`、层 D `BLOCKED`、`m2_eedf` `unreviewed`、`AR_COUPLED_CR_READINESS=blocked`。
- 不将独立 Ar II 上态布居解释为自洽电离平衡；不使用未许可数据、不以零值填补缺失速率；全部结果仍为模拟假设 / 本阶段数值验证（E2，未宣称 E4–E6）。
- 最新实测：脚本 10 个条目（9 个基础案例 + AR-LINE-01）、33 项检查全部通过；`tests/test_ar_scientific_closure_ii.py` 17 passed（含新增 CSV 转义测试）；既有科学/权威入口定向回归合计 35 passed；Ruff、mypy、导入边界、19 项架构守卫、`arspectwin.verify`、教材检查与冻结 `contract_v2.py` blob 校验见最终固定提交记录。

## 7. 下一里程碑退出条件

1. 负责人完成核心原子数据人工复核并签署（单位/数值、能级/过程映射、科学适用域、人工科学审批）；未批准前继续保持 E2 边界。
2. 负责人提供合法纯氩实验光谱与仪器/标定/响应元数据，完成 AR-EXP-01 实际波长、强度、线比与残差比较。
3. 将本阶段特征谱线/比值分析接入稳定科研工作流输出（不新增并行引擎），保持可复现配置与归档身份。
4. 真实 Ar I/Ar II 耦合 CR 仅在许可逐态数据、Ar II 能级映射与低电荷复合证据齐备并经独立科学确认后解除层 D 阻塞。
5. 固定提交工程门禁与独立只读复审通过，冻结契约、层 D、`m2_eedf`、`EXP-AR-v1.0.0` 状态不变。
