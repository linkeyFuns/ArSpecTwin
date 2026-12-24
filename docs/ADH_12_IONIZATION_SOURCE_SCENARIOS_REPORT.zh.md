# ADH-12 公开来源电离情景与 Data Hub 进度报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`。本地运行：`62c8ed0f57ac`（`outputs/akd01-akd07/runs/adh12-62c8ed0f57ac/`，不入库）。跟踪摘要：[ADH_12_IONIZATION_SOURCE_SCENARIOS_SUMMARY.json](ADH_12_IONIZATION_SOURCE_SCENARIOS_SUMMARY.json)。研究级、`production_admission=false`；未改基线/生产/冻结契约。

## 1. Data Hub 当前进度总览

使用 `python -m arspectwin.atomic.data_hub status` 可直接查询当前状态：

- 目录资产：**28 条**；状态 `pending_verification=20`、`research_usable=7`、`rejected_conflict=1`；层级 `raw_source=10`、`normalized_candidate=12`、`theory_raw=5`、`frozen_cr_dataset=1`；缺失文件 0。
- 外部资源：Kunze 附录 B.1 的 **9 项**资源已登记；`reachable=6`、`restricted=1`（Stark-B，受限至 2027-01-04）、`access_blocked=1`（IAEA AMDIS 403）、`unavailable_at_check=1`（Plasma Gate 502）；本地关联资源 3 项（NIST、NIFS、OPEN-ADAS），关联本地资产 ID 共 15 个。
- 缺口矩阵：5 项（P0 3 项、P1 2 项），状态 `OPEN_BLOCKER=1`、`PARTIAL_OPEN=2`、`PARTIAL_PENDING_MANUAL_APPROVAL=1`、`OPEN_EXPLICIT_MISSING=1`；不生成任意参数化速率。
- 数据闭环：**NOT CLOSED**。数学/数值闭环已闭合（AKD-47—56）；物理可信度条件受限；无 E4–E6 实验数据；独立审查 `OPEN_PENDING`。
- 已交付完整链路：Source Registry → Adapters/Normalized Models → Catalog → Quality Gate → FAC Backend / Gap Analyzer → Dataset Builder → Workbench/CLI，并完成链 A/B/C、ADH-09（Ar I 4s/4p FAC）、ADH-10（书籍资源清单）、ADH-11（NIFS ALADDIN/IEEJ 接入）。

## 2. ADH-12：公开来源电离情景

用 ADH-11 接入的 NIFS ALADDIN（Ar I/Ar II 基态）与 NIFS/IEEJ（Ar I 分组）Maxwell 速率，在（ $T_{\mathrm{e}}=2\ \mathrm{eV}$ 、 $n_{\mathrm{e}}=10^{17}\ \mathrm{m^{-3}}$ 、总氩 $10^{18}\ \mathrm{m^{-3}}$ ）下构造显式 CR 情景；仅替换基态总电离分支并保持分支比例，配对 TBR 同步重建；不改 53 态基线。

| 情景 | Ar I | Ar II | Ar III | 最大分数变化 | ArII 480.74/434.93 | ArI 811.75/750.59 |
|---|---|---|---|---|---|---|
| baseline | 0.34709 | 0.61111 | 0.04180 | 0 | 0.55642 | 1.54567 |
| ar1_aladdin | 0.13038 | 0.81395 | 0.05567 | 0.21671 | 0.55642 | 1.64065 |
| ar1_ieej | 0.21722 | 0.73266 | 0.05011 | 0.12987 | 0.55642 | 1.57985 |
| ar2_aladdin | 0.34419 | 0.60601 | 0.04980 | 0.00801 | 0.55642 | 1.54567 |
| both_aladdin | 0.12893 | 0.80492 | 0.06615 | 0.21816 | 0.55642 | 1.64065 |
| ieej_ar1_plus_aladdin_ar2 | 0.21505 | 0.72534 | 0.05961 | 0.13204 | 0.55642 | 1.57985 |

情景结果保存于 `adh12_scenarios.csv` / `adh12_scenarios.json`，全部残差 `<1e-12`，物理输入可复现。

### 解释与边界

- 公开独立来源与 ADF07 基态率差异（ALADDIN Ar I 2 eV 约 3.55×、Ar II 约 2.79×；IEEJ Ar I 约 1.92×）对 CR 布居影响显著：仅替换 Ar I 基态总电离即可使 Ar I 分数由 0.347 降至 0.130（ALADDIN）或 0.217（IEEJ），Ar II 分数显著上升。
- 共享下态 Ar II 480.74/434.93 线比在全部情景中基本不变（变化 `<1e-10` 量级），符合此前“共享下态比值抗总速率尺度变化”的判断；Ar I 811.75/750.59 随 Ar I 基态电离源变化约 2%–6%。
- 这些情景只说明基态电离来源离散度的敏感性，不等于验证；ALADDIN/IEEJ 仍为 `pending_verification` 研究候选，未写入基线，也不解决 Ar II→Ar I 复合、Ar II 4D/4F 或 Ar I 4s/4p 激发态数据缺口。
- 结论：基态电离来源差异本身已足以使 Ar I/Ar II 分数发生约 0.13–0.22 的绝对变化，进一步确认“数据闭环未闭合”的判断；任何基线更换须人工审查与独立实验/理论验证。

## 3. 新增/更新文件与验证

- 脚本：[run_adh12_ionization_source_scenarios.py](../scripts/run_adh12_ionization_source_scenarios.py)
- 摘要：[ADH_12_IONIZATION_SOURCE_SCENARIOS_SUMMARY.json](ADH_12_IONIZATION_SOURCE_SCENARIOS_SUMMARY.json)
- CLI 状态入口：`PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub status`
- 测试：[test_adh12_ionization_source_scenarios.py](../tests/test_adh12_ionization_source_scenarios.py)（含 `DataWorkbench.status` 测试）
- 验证：ADH-12/ADH-11/ADH-10/ADH 综合/AKD-47—56 定向 pytest **17 passed**；Ruff、mypy data_hub、verify_textbook 通过；未提交/未推送；独立审查 `OPEN_PENDING`。

## 4. 下一步

1. 人工浏览器核查 NIFS 新 AMDIS REC/ION 与 IAEA AMDIS 访问/许可；继续寻找 Ar II→Ar I 态分辨 RR/DR/级联数据。
2. 在许可范围内检查 OPEN-ADAS 是否已有态分辨数据（不重复申请）。
3. 人工审查 ALADDIN/IEEJ 与 ADF07 基态差异及 ADH-12 情景影响，决定是否扩展为正式来源情景/需独立理论裁决。
4. 解决 Ar I 4p 映射、FAC `.cir` 绝对单位审批，并为固定提交执行全新只读独立审查。
