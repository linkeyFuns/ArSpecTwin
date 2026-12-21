# ArSpecTwin — Ar Scientific Closure 阶段报告（AR-01–AR-09）

> 注：本报告为 Ar Scientific Closure 第一阶段记录；PR #49 整改、独立科学验证、图集与实验准备见 [AR_SCIENTIFIC_CLOSURE_II_REPORT.zh.md](AR_SCIENTIFIC_CLOSURE_II_REPORT.zh.md)。


日期：2026-12-21。分支：`codex/ar-scientific-closure`，基线 `main @ 781d0f8`（含 PR #46 合并提交与 PR #45 主线 `6957e89`）。

本阶段按收敛规划冻结新物种/新架构扩张：PR #47、PR #48 保留但不纳入 `main`，暂停 V0.17 与非 Ar 物种开发；所有案例通过既有权威入口 `VirtualLabService.synthesize_spec`、`VirtualLabService.observe_spec` 与 `backend.virtual_sweep.run_workbench_sweep` 执行，未新增平行物理实现。脚本仅负责编排、导出、绘图与独立核对记录。

## 1. 可复现命令与产物位置

```powershell
.\.venv\Scripts\python.exe -m scripts.run_ar_scientific_closure <新输出目录>
```
脚本要求输出目录尚不存在；省略参数时使用默认 `reports/ar-scientific-closure-20261221`，重复运行请先选择新的本地目录。

默认输出目录（本地科研产物，按仓库边界不入库）：

- `reports/ar-scientific-closure-20261221/manifest.json`
- `reports/ar-scientific-closure-20261221/verification.json`
- `reports/ar-scientific-closure-20261221/data-readiness.json`
- `reports/ar-scientific-closure-20261221/cases/AR-01` … `AR-09`
- `reports/ar-scientific-closure-20261221/runs/`（权威运行归档与扫描数据集）

每个案例目录包含 `config.json`、`summary.json`、光谱/观测 CSV、NPZ 数值数组、主要谱线 CSV（适用时）、`verified.json`（适用时）以及 `spectrum.png` / `spectrum.svg` / `spectrum.pdf`。

## 2. 本地数据就绪状态

`data-readiness.json` 记录本地清单、原始文件 SHA-256 与可用性；五个核验清单的原始文件摘要全部匹配：

| 清单 | 原始文件 SHA-256 核验 | 来源/规模 | 审查状态 |
|---|---|---|---|
| Ar I NIST ASD 5.12 全真空导出 | 通过（`674aa396…`） | 461 行；428 条完整跃迁 | `machine_parsed_pending_human_review` |
| Ar II NIST ASD 5.12 全真空导出 | 通过（`2c751c0e…`） | 2,858 行；307 条完整跃迁 | `machine_parsed_pending_human_review` |
| Ar I 4p–4s 650–950 nm 清单 | 通过（`a98efe51…`） | 本地已绑定原始表 | `machine_parsed_pending_human_review` |
| Ar II 200–1100 nm 清单 | 通过（`2d911f49…`） | 296 条 200–1100 nm 完整跃迁 | `machine_parsed_pending_human_review` |
| LXCat Puech 完整 Ar 清单 | 通过（`8d46eb21…`） | 本地原始表存在 | `downloaded_parsed_mapping_pending_human_review` |

权威服务可用性：Ar I、Ar II、M2 Maxwellian 与 M2 EEDF 本地数据均可用；`m2_eedf` 保持 `unreviewed`，本阶段未使用。NIST 清单权限字段仍为 `review_required_before_redistribution_or_commercial_use`，未重新分发原始数据。

## 3. 九个科研计算案例（全部已执行）

| 案例 | 权威模型/入口 | 范围与关键参数 | 主要结果与可读数值 | 边界 |
|---|---|---|---|---|
| AR-01 | `ar_i`，`synthesize_spec` | Ar I 真空 200–1100 nm，采样 0.2 nm，有效激发温度 1.0 eV，上态柱密度 1e15 m^-2 | 332 条 Ar I 跃迁；69,829 网格点；峰值 19,940.4 W m^-2 sr^-1 nm^-1（811.7542 nm）；CSV/NPZ/图 | 独立上态布居；非自洽电离；E2；清单待人工审查；`review_status` 未设置 |
| AR-02 | `ar_i_ar_ii`，`synthesize_spec` | Ar I + Ar II 真空 200–1100 nm，Ar II/Ar I 上态柱密度比 0.05，Ar II 温度 1.8 eV | Ar I 332 条 + Ar II 296 条；108,013 网格点；总积分辐射 579.198 W m^-2 sr^-1；CSV/NPZ/图 | Ar I/Ar II 独立叠加；不声称电离平衡；E2；`review_status` 未设置 |
| AR-03 | `m2_cr`，`synthesize_spec` | Ar I 15 态 Maxwellian 稳态 CR，650–950 nm；`T_e = 2.5 eV`，`n_e = 1e16 m^-3`，`n_Ar = 1e21 m^-3` | 29 条 CR 谱线；33,378 网格点；稳定残差 3.35e-24；守恒误差 7.45e-9；CSV/NPZ/图 | `simulation_assumption_only`；E2；无 Ar II/电离复合闭合 |
| AR-04 | `ar_i` + `run_workbench_sweep` | 激发温度扫描 0.8/1.0/1.2/1.4 eV；`array-standard-v08` 虚拟仪器 | 4 条件、4 观测；泄漏审计通过；源谱峰值变化比 1.319，观测峰值变化比 1.319；条件 CSV/计数 CSV/NPZ/图 | 独立上态布居；虚拟仪器合成绝对计数；非真实探测器标定 |
| AR-05 | `m2_cr` + `run_workbench_sweep` | 电子温度 1.5–3.0 eV；电子密度 1e15–3e16 m^-3；两套扫描 | 各 4 条件、4 观测；泄漏审计通过；源峰值变化比 `T_e` 171.6、`n_e` 31.1；最大残差 1.26e-23；最大守恒误差 1.49e-8；CSV/NPZ/图 | 15 态 Maxwellian 简化模型；`simulation_assumption_only`；E2 |
| AR-06 | `ar_discharge_dcms`，`synthesize_spec` | 空气波长 200–1100 nm，均匀平板 + 显式 4s 亚稳态覆盖 vs 同一配置光学薄对照 | 49,381 网格点；最大谱线衰减比例 0.4617；峰值 2380.62 → 1281.54 W m^-2 sr^-1 nm^-1；光学薄对照出射等于本征（差值 0） | 均匀平板与给定 4s 密度假设；非真实空间辐射传输；E2；`review_status` 未设置 |
| AR-07 | `ar_i` + `observe_spec` | 同一理想源谱分别映射到 `array-standard-v08` 阵列仪器与 `scanning-sr430-parametric-v08` 扫描单色仪，随机种子 20261221 | 两者源谱 SHA-256 均与源一致；阵列 256 通道（745.1367–814.8633 nm），扫描 81 通道（748–815 nm）；CSV/NPZ/图 | 合成绝对计数（`synthetic_absolute_counts`），未完成真实设备标定；`review_status` 未设置 |
| AR-09 | `ar_discharge_hipims`，`synthesize_spec` | HiPIMS 高密度磁控溅射模拟工况（200–1100 nm 空气波长；均匀平板 + 显式 4s 亚稳态覆盖） | 65,795 网格点；Ar I 332 条 + Ar II 296 条；本征峰值 247,628.19，出射峰值 139,235.87 W m^-2 sr^-1 nm^-1；最大谱线衰减 0.6016；CSV/NPZ/图 | 模拟假设工况；非自洽电离平衡；非真实实验标定；`review_status` 未设置；E2 |
| AR-08 | `transient_ar_i`，`synthesize_spec` | Ar I 15 态脉冲/余辉瞬态 CR，744–756 nm；驱动 0–80 µs，18 µs 脉冲峰值 `T_e=3.8 eV`、`n_e=5e17 m^-3` | 121 时间点 × 7,108 波长；峰值积分辐射 29.68 W m^-2 sr^-1（18 µs）；初始 0；末值 4.00e-6；余辉衰减比例 1.35e-7；时间演化 CSV/NPZ/图 | `simulation_assumption_only`；E2；缺壁扩散/淬灭、Ar I–Ar II 电离复合、溅射金属冷却与气体稀薄化动力学 |

## 4. 科学验证与误差报告

`verification.json` 记录 23 项检查，全部通过（`passed_count=23`，`failed_count=0`）：

- **原子身份与波长**：清单和原始导出 SHA-256 全部匹配；AR-01 前十峰位与 NIST 真空跃迁波长的最大绝对差为 0 nm；AR-01/02/03 米制波长网格严格递增（AR-03 转 nm 导出有 15 个重复值，源于 float64 米到纳米换算将相邻约 1.06e-22 m 的亚皮米间隔合并；米制数组已核验严格递增）。
- **Einstein A、分支比与布居归一化**：基于同一 NIST 快照与截断 Boltzmann 公式的独立实现复算（实现一致性核对，不是独立原子数据或实验对照）得到 AR-01 的 332 条 Ar I 跃迁辐射积分 248.406279 W m^-2 sr^-1，与谱网格积分 248.406295 W m^-2 sr^-1 相对差 6.21e-8（验收阈值 1e-6）；93 个多分支上能级的分支比求和恒等校验最大偏差 1.11e-16。AR-02 同法总值 579.198140 W m^-2 sr^-1，与谱积分 579.198131 W m^-2 sr^-1 相对差 1.72e-8（Ar I 332 条、Ar II 296 条）。
- **Voigt 线型积分**：取 `σ_G = 20 pm`、`γ_L = 5 pm`（中心 750 nm，积分区间 ±40 nm，400,001 采样点），仓库 `arspectwin.spectra.lines.voigt_profile` 与 SciPy `voigt_profile` 的归一模最大相对差为 3.46e-16；截断区间内数值积分为 0.99992042，对单位面积的截断误差 7.96e-5（与有限积分区间截断一致，阈值 1e-4）。
- **CR 稳态残差、守恒与非负性**：AR-03 为 15 态、稳定残差 3.35e-24、列守恒误差 7.45e-9；AR-05 最大稳定残差 1.26e-23、最大列守恒误差 1.49e-8（阈值对齐既有回归测试 `tests/test_v091_scientific_regressions.py`：残差 `< 1e-11`、列守恒 `< 1e-6`）。从权威装配的 15×15 矩阵与布居重新计算 `M @ n + source` 得到残差 3.35e-24、列守恒误差 7.45e-9、总布居与中性氩密度相对差 1.31e-16；这是可复现性复核，不是独立速率数据或独立求解器验证。所有布居与谱密度有限且非负。
- **自吸收极限**：AR-06 光学薄对照出射与本征最大绝对差为 0；平板出射不大于本征；线衰减比例最大 0.4617。
- **仪器响应**：AR-07 同一源谱映射到阵列与扫描仪器时源身份均一致；阵列 256 通道（745.1367–814.8633 nm），扫描单色仪 81 通道（748–815 nm），通道单调且期望计数有限非负。
- **瞬态演化**：AR-08 时间与波长网格单调，时间×波长光谱立方体有限非负，脉冲峰值出现在 18 µs，脉冲后下降至初值量级。

## 5. Ar 模型适用域与科学边界

- **AR-01/AR-02**：给定有效激发温度的截断/上态 Boltzmann 近似，Ar I 与 Ar II 独立叠加；不是自洽电离平衡，不包含 Ar I–Ar II 耦合动力学、真实离子源或实验标定。模型结果证据等级由权威服务报告为 E2；NIST 清单仍待人工审查，且宽带服务响应未显式设置 `review_status`，不得据此声称已完成人工科学审查。
- **AR-03/AR-05/AR-08**：Ar I 15 态简化 Maxwellian CR（瞬态为 Radau 驱动响应）；未闭合 Ar II 激发、逐态电离分配、辐射/双电子/三体复合、壁扩散/淬灭、溅射金属冷却和气体动力学。`m2_eedf` 维持 `unreviewed`。
- **AR-06/AR-09**：DCMS 与 HiPIMS 预设的均匀平板与显式 4s 亚稳态覆盖是模拟假设；空气波长、物理展宽与连续谱均为现有近似模型，不是辐射传输或真实等离子体空间分布验证；HiPIMS 工况不代表自洽高密度放电预测。
- **AR-07**：`array-standard-v08` 与 `scanning-sr430-parametric-v08` 均为虚拟/合成仪器，输出为合成绝对计数，未完成真实设备绝对响应标定。
- **共同边界**：全部案例 `simulation_assumption_only=true`、`experimental_validation=false`；未宣称 E4–E6；`EXP-AR-v1.0.0` 保持 `PAUSED / BLOCKED`，层 D 保持 `BLOCKED`，`AR_COUPLED_CR_READINESS=blocked`。

## 6. 磁控溅射模拟工况与阻塞问题

- **三种磁控溅射模拟工况（均为模拟假设）**：DCMS 稳态纯 Ar（AR-06，均匀平板 + 显式 4s 亚稳态）、HiPIMS 高密度（AR-09）、通用 15 态瞬态 CR 的脉冲关断与余辉（AR-08，使用 `transient_ar_i`，不包含磁控溅射专属壁扩散/淬灭/空间模型）均已通过既有权威入口实际运行；未执行真实实验对照，也不将独立给定 Ar II 布居称为自洽电离平衡。
- **后续科研任务**：

1. **真实耦合 Ar I/Ar II CR（层 D）**：仍阻塞于逐态激发/电离末态分配、辐射复合与双电子复合证据、三体复合适用域及 Ar III 截断评估；不得以零值或合成数据替代。
2. **真实实验对照**：本阶段未执行 spectro-acq 纯 Ar 实验光谱导入与 spectra-platform 标准化比较；需负责人提供可合法使用的实验数据后开展 AR-EXP-01。
3. **数据人工审查**：NIST/LXCat 清单均为机器解析待人工审查；宽带结果 `review_status` 未显式标注的问题应作为后续治理项，不改动本轮权威计算。
4. **模型适用域扩展**：后续按“真实数据到位 → Ar II 能级映射 → 低电荷复合机制评估 → 真实耦合网络”的顺序推进；在此之前保持合成 E2/E3 边界，不扩展非 Ar 物种或新工作台。
5. **数值/导出备注**：AR-03 的米制网格严格递增，但 nm 导出存在 15 个相同值（float64 换算合并相邻约 1.06e-22 m 的间隔）；后续如需要逐点唯一 nm 导出，可使用更高精度的十进制表示或保留米制坐标。

## 7. 工程质量门禁

本轮只新增科研编排脚本 `scripts/run_ar_scientific_closure.py`、报告与任务记录，未修改物理公式、常数、默认假设、数值算法、科学容差、实验门禁或冻结契约。实测门禁结果：

- `python -m scripts.run_ar_scientific_closure`：9 个案例，23 项检查全部通过（`checks_failed=0`）。
- `python -m ruff check .`：All checks passed。
- `python -m mypy src backend`：502 个源文件无问题。
- `python -m scripts.check_architecture_compliance`：19 项检查，`failed: 0`。
- `python -m arspectwin.verify`：通过（后端 43 passed；前端 lint 0 warning / 0 error、生产 build 通过）。
- 定向科学回归 `tests/test_v091_scientific_regressions.py` 与 `tests/test_v09_authoritative_entries.py`：18 passed。
- `python docs/textbook/verify_textbook.py`：通过（23 个核心 Markdown 文件，0 断链、0 缺失锚点）。
- 冻结 `src/arspectwin/spectra/contract_v2.py` blob：`7a450905fba892d1a7f920458a69256384c46160`（未变）。

科学边界保持：全部案例为模拟假设/本阶段数值验证（服务报告 E2、`simulation_assumption_only=true`、`experimental_validation=false`），未宣称 E4–E6；`EXP-AR-v1.0.0` `PAUSED / BLOCKED`、层 D `BLOCKED`、`m2_eedf` `unreviewed`、`AR_COUPLED_CR_READINESS=blocked` 未变。
