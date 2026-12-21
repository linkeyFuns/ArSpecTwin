# ArSpecTwin — Ar Scientific Closure II 阶段报告

日期：2026-12-21。基线：`main @ 781d0f8` 与 PR #49 最新提交（`codex/ar-scientific-closure`）。本轮冻结 PR #47 的物种无关/Al-Cu 扩展与 V0.17，不新增物种、平行求解器、平行工作台或通用基础设施；保持既有权威入口与 L0–L6 架构。

## 1. 本轮目标与改动范围

本轮在 PR #49 已有 9 个 Ar 案例（AR-01–AR-09）的基础上完成 Ar Scientific Closure II：

- 修复数据就绪检查假通过，严格核验每份必需清单及实际原始文件，并将实际使用的 NGFSRDW 数据纳入就绪报告；
- 验证失败返回非零退出码并保留验证报告；
- 修复 CSV 坐标精度、运行时间与提交身份记录；
- 将“采样峰值表”和“真实跃迁表”分离；
- 明确数据审查状态与模拟假设边界；
- 增加科研光谱图空白区错误连线检查，并修复跨空白连线；
- 建立六类最小独立科学参考验证；
- 生成六类 Ar 科研计算图集（PNG/SVG/PDF、原始数据、配置、单位、图注、来源与复现命令）；
- 准备 AR-EXP-01 纯氩实验对照方案，明确本地无真实实验数据的缺口；
- 保持真实 Ar I/Ar II 耦合 CR、EEDF 审核与真实仪器标定门禁。

未修改 `src/` 下任何生产物理模型、常数、算法、容差或科学门禁；未修改冻结 `src/arspectwin/spectra/contract_v2.py`。本轮改动仅在编排脚本、测试、报告与任务记录。

## 2. PR #49 审查问题闭环

| 审查问题 | 处理与证据 |
|---|---|
| 清单解析失败/非字典/缺少 `raw_artifact.path` 时跳过摘要核验而错误通过 | `_check_required_data` 对每份必需清单要求内容为非空映射、必需 `raw_artifact`/`files` 字段、路径在仓库内、摘要格式合法、文件存在且 SHA-256 精确匹配；任何缺失均计入失败原因与失败清单，顶层 `all_manifest_raw_hashes_verified` 必须同时满足清单数、文件数与零失败 |
| 验证失败仍返回退出码 0 | `main()` 在打印汇总后，若 `failed_count > 0` 抛出 `SystemExit(1)`；`verification.json` 与 `manifest.json` 在退出前已写入 |
| 新增反例测试 | `tests/test_ar_scientific_closure_ii.py` 覆盖清单缺失、空映射、非法 YAML、缺原始字段、原始文件缺失、摘要格式非法、摘要不匹配、NGFSRDW 缺失/篡改、全空清单假通过；共 14 passed |
| 上一轮非阻塞审查建议 | CR 复核名称与说明改为“权威矩阵/布居复核”；残差阈值对齐既有 `< 1e-11`、列守恒 `< 1e-6`；Voigt 参数扩展为 `σ_G=20 pm`、`γ_L=5 pm`、±40 nm；`manifest.json` 文件列表动态扫描；补充 `base_commit`/运行时间/提交身份；区分采样峰值与真实跃迁表 |

## 3. 数据就绪与 NGFSRDW 核验

`data-readiness.json` 记录 8 个必需数据来源、14 个必需原始/辅助文件，全部通过严格核验：

| 来源 | 清单/文件 | 核验结果 | 审查状态 |
|---|---|---|---|
| Ar I NIST ASD 5.12 全真空 | manifest + 原始 TSV（461 行，428 条完整跃迁） | SHA-256 匹配 | `machine_parsed_pending_human_review` |
| Ar II NIST ASD 5.12 全真空 | manifest + 原始 TSV（2,858 行，307 条完整跃迁） | SHA-256 匹配 | `machine_parsed_pending_human_review` |
| Ar I 4p–4s 650–950 nm 清单 | manifest + 原始文件 + processed 文件 | 2 个文件均匹配 | `machine_parsed_pending_human_review` |
| Ar II 200–1100 nm 清单 | manifest + 原始文件 | SHA-256 匹配 | `machine_parsed_pending_human_review` |
| LXCat Puech 完整 Ar | manifest + 原始文件 | SHA-256 匹配 | `downloaded_parsed_mapping_pending_human_review` |
| NGFSRDW stage157 v0.2.0（实际用于 15 态 CR 的逐级激发） | manifest + 4 个原始交叉截面文件 | 4/4 SHA-256 匹配 | `unreviewed`（`human_review_granted=false`） |
| NGFSRDW stage158 v0.2.0（4s 精细结构混合） | manifest + 3 个原始交叉截面文件 | 3/3 SHA-256 匹配 | `unreviewed`（`human_review_granted=false`） |
| M2 候选原子快照 | `candidate-atomic.yaml` + 绑定清单 | SHA-256 匹配 | 绑定清单记录，非人工审查批准 |

`m2_public_inputs_verification` 还通过 `M2PublicSourceRepository.load_public_inputs()` 实际加载并校验 12 个来源绑定。NGFSRDW 原始文件均未重新分发或商业使用（`redistribution_allowed=false`、`commercial_use_allowed=false`），仅用于本地公开清单核验与既定研究的模拟计算。

## 4. 九个 Ar 案例重跑与输出修复

`python -m scripts.run_ar_scientific_closure` 重新运行 AR-01–AR-09，输出 `reports/ar-scientific-closure-20261221/`（本地忽略目录）：

- **坐标精度**：CSV 浮点使用 `.17g`；`wavelength_nm` 用十进制文本保留亚 ULP 差异。AR-03 的 33,378 行 CSV 中 `wavelength_nm` 文本 33,378 个唯一值（不再因 float64 换算重复）。
- **运行元数据**：`manifest.json` 的 `run_metadata` 记录开始/结束 UTC、运行耗时（约 49 s）、Git HEAD 与脏工作树标志；固定提交后的最终验证在干净工作树（`git_dirty=false`）上重新运行并记录其 HEAD。
- **采样峰值与真实跃迁分离**：
  - `sampled_peaks.csv`：来自计算谱网格的采样峰值 TOP20，显式 `table_type=sampled_grid_peak`；
  - `transitions.csv`：实际使用的真实 NIST/CR 跃迁元数据（跃迁 ID、上下能级、波长、介质、观测/理论波长、Einstein A、相对强度、参考与快照身份）。AR-01 为 332 条 Ar I；AR-02 为 628 条（332 Ar I + 296 Ar II）；AR-03/AR-08 为 29 条 CR 跃迁；AR-06/AR-09 为 628 条空气 NIST 跃迁。
- **审查状态边界**：每个源案例的 `review_status` 显式记录；未由服务设置时写 `review_status_explicit=false` 与说明，不冒称人工审查。清单审查状态在 `data-readiness.json` 与 `manifest.json` 的 `data_review_status` 中集中列出。
- **光谱图片跨空白错误连线检查**：线谱与图集光谱使用 `_plot_masked_spectrum`，在阈值为空的区域及超过 `gap_limit_nm` 的间隔插入 NaN 断开；离散仪器观测图保留连续像素连接并记录轴间距检查，图集衰减曲线由已检查光谱派生。`plot-gap-checks.json` 记录 16 项图检查（含 AR-01/02/03/06/07/09 与图集），全部通过。最大连续连接间距分别为：AR-01/02 `1.61e-4 nm`、AR-03 `2.50e-3 nm`、AR-06 `4.72e-3 nm`、AR-09 `3.33e-2 nm`、AR-07 扫描 `0.8375 nm`（均小于各自阈值）。时间分辨图使用光栅化 `imshow`，避免超大矢量文件。

## 5. 独立科学验证

完整标准、方法与结果见 [AR_SCIENTIFIC_CLOSURE_II_VALIDATION.zh.md](AR_SCIENTIFIC_CLOSURE_II_VALIDATION.zh.md)。摘要：

- 15 态 CR 稳态：独立重组 15×15 速率矩阵并用 SVD 零空间求解，与生产解最大相对差 `3.90e-12`（标准 `<1e-8`），独立残差 `9.04e-21`。
- 共享上能级分支比与积分强度：选定 9 分支 NIST Ar I 上能级；分支分数按定义归一化（该求和恒等不作为独立验证证据），验证证据为选定的 586.1934/803.94292 nm 分支谱积分强度比与独立 Einstein-A 比相对差 `6.41e-12`（标准 `<1e-8`）。
- 采样网格收敛：Ar I 740–820 nm 在 0.05/0.1/0.2 nm 采样下总积分辐射最大相对差 `4.92e-6`（标准 `<1e-4`）。
- 均匀平板解析传输：独立用 64 点 Gauss–Legendre 深度积分参考 `∫_0^1 exp(-tau s) ds` 对照生产闭式算子，7 个光学深度样本最大相对差 `2.38e-14`（绝对差 `4.44e-16`，标准 `<1e-12`）。
- 瞬态 CR 稳态极限：2 ms 常驱动 Radau 解与瞬态 provider 矩阵独立 SVD 稳态最大相对差 `2.02e-9`（标准 `<1e-6`）；AR-08 余辉峰值在 18 µs，后脉冲/峰值比 `1.35e-7`。
- 阵列/扫描仪器计数：独立卷积/矩形通带 + 光子加权 + 暗计数积分与生产结果的阵列总计数相对差 `7.05e-4`、扫描 `7.84e-5`，均在预设标准内。

口径限制：采样网格验证是同一实现的网格自收敛；CR 与瞬态验证复用权威速率过程/provider 数据但独立实现矩阵装配/SVD 或 ODE 终值对照；共享上能级与均匀平板核对的是同一快照/公式或传输算子解析式；这些均不是独立数据源或实验验证，不宣称 E4–E6。

## 6. Ar 科研计算图集

运行脚本在 `reports/ar-scientific-closure-20261221/atlas/` 生成 6 幅图集（每幅 PNG 300 dpi + SVG + PDF）、`atlas.json` 与 `README.md`（图注、单位、来源、复现命令）：

1. `01_ar_i_ar_ii_line_attribution`：Ar I 200–1100 nm 与 Ar I+Ar II 混合谱及最强峰谱线归属；
2. `02_parameter_sensitivity`：激发温度、电子温度、电子密度对峰值辐射的影响；
3. `03_cr_population`：AR-03 15 态稳态布居（对数柱状图）；
4. `04_broadening_self_absorption`：AR-06 光学薄/均匀平板谱及线衰减比例；
5. `05_dcms_hipims_conditions`：DCMS 与 HiPIMS 高密度模拟工况谱；
6. `06_time_resolved_spectra`：AR-08 744–756 nm 时间分辨光谱矩阵与积分辐射时间曲线。

复现命令（输出目录必须不存在，或先选择新的本地目录）：

```powershell
.\.venv\Scripts\python.exe -m scripts.run_ar_scientific_closure <新输出目录>
```

## 7. AR-EXP-01 纯氩实验对照准备

本地数据目录中未发现可合法使用的纯氩实验光谱数据；`experiment-preparation.json` 记录 `status=BLOCKED_MISSING_EXPERIMENTAL_DATA`、候选路径为空。详细方案、所需输入、spectro-acq/spectra-platform 复用方式、只读导入边界与验收条件见 [AR_EXP_01_EXPERIMENTAL_PREPARATION.zh.md](AR_EXP_01_EXPERIMENTAL_PREPARATION.zh.md)。未伪造任何实验结果。

## 8. 真实耦合动力学与科学门禁

- 真实 Ar I/Ar II 耦合 CR（层 D）、真实 EEDF 审核和真实仪器标定继续保持既有门禁；未获许可数据未使用，缺失速率未以零值填补。
- 独立给定 Ar II 布居继续明确标注为独立叠加，不解释为自洽电离平衡。
- `EXP-AR-v1.0.0` 维持 `PAUSED / BLOCKED`，层 D `BLOCKED`，`m2_eedf` `unreviewed`，`AR_COUPLED_CR_READINESS=blocked`。
- 全部本轮计算仍为模拟假设 / 本阶段数值验证（E2、`simulation_assumption_only=true`、`experimental_validation=false`），未宣称 E4–E6。

## 9. 质量门禁与下一里程碑退出条件

本轮质量门禁实测结果：

- `python -m scripts.run_ar_scientific_closure`：9 个案例、30 项检查全部通过（`checks_failed=0`）。
- `pytest tests/test_ar_scientific_closure_ii.py tests/test_v091_scientific_regressions.py tests/test_v09_authoritative_entries.py -q`：33 passed（含 15 项 Closure II 新测试与 18 项科学/权威入口回归）。
- `python -m ruff check .`：All checks passed；`python -m mypy src backend`：502 个源文件无问题。
- `python -m scripts.audit_package_imports --check`：V0.3 依赖边界与 L0–L6 架构边界通过。
- `python -m scripts.check_architecture_compliance`：19 项检查，`failed: 0`。
- `python -m arspectwin.verify`：通过（后端 43 passed、前端 lint 0/0、生产构建通过）。
- `python docs/textbook/verify_textbook.py`：通过（23 个核心 Markdown 文件、0 断链、0 缺失锚点）。
- 冻结 `src/arspectwin/spectra/contract_v2.py` blob：`7a450905fba892d1a7f920458a69256384c46160`（未变）。

下一里程碑（Ar Application Readiness）退出条件：

1. 负责人提供可合法使用的纯氩实验光谱及标定/仪器元数据，完成 AR-EXP-01 只读导入与理论-观测比较；
2. 9 个 Ar 案例在固定提交上可复现，所有验证检查与图集重建通过；
3. 数据审查状态完成人工复核，或继续保持明确的模拟假设边界而不宣称 E4–E6；
4. 真实 Ar I/Ar II 耦合 CR 仅在许可逐态数据、态映射与低电荷复合证据齐备并经独立科学确认后解除层 D 阻塞；
5. 现有工程质量门禁、冻结 `contract_v2.py` blob、19 项架构守卫保持通过，并完成固定提交独立只读复审。
