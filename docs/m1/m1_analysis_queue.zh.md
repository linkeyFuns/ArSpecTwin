# M1 多物理组分析队列、预算与覆盖汇总

阶段 97；更新日期：2026-10-05。[English version](m1_analysis_queue.en.md)。

## 1. 本步目的与构建方法

阶段 96 接通单个物理组的完整分析。本步在其外增加批量队列：先声明各物理组及输入
模式，检查来源、物理身份与计算预算，再顺序处理并保存分组概览、状态库存和双语
总报告。各组相互隔离；不把同一物理组的不同仪器或重复分析当成独立工况。
原有物理、反演、灵敏度与有限路径模块不改动，未增加物理过程。

```mermaid
flowchart TD
  A[队列配置：预先声明各组] --> B[来源哈希 / 去重物理组 / 预算预检查]
  B --> C{按声明顺序处理}
  C --> D[完整分析包：只读复用]
  C --> E[已有有限路径：只读复用]
  C --> F[单组配置：独立新目录执行一次]
  F --> G{计数完整且未超预留？}
  G -->|否| H[保留失败；阻止后续新计算]
  H --> D
  H --> E
  G -->|是| I[继续下一独立组]
  D --> J[分组概览 / 状态 CSV / 双语总报告]
  E --> J
  I --> J
```

## 2. 接口和输入模式

新增模块 `arspectwin.identifiability.m1_analysis_queue` 提供：

| API | 作用 |
|---|---|
| `prepare_queue(config)` | 只读检查所有输入及声明预算，不创建队列 |
| `run_analysis_queue(config, directory)` | 在独占新目录顺序执行一次 |
| `inspect_analysis_queue(directory)` | 检查状态校验和，读取检查点 |
| `verify_analysis_queue(directory)` | 检查来源、库存、组／槽顺序与保存计数，不作科学重算 |

每个组只能选择一种模式，路径相对于队列配置文件：

```yaml
groups:
  - alias: saved_condition
    saved_bundle_directory: ../../reports/a_completed_analysis_bundle
  - alias: legacy_condition
    saved_paths_directory: ../../reports/a_saved_finite_path_package
  - alias: new_condition
    pipeline_config: a_separately_declared_single_group_pipeline.yaml
```

这是模式示意，不是可运行的完整配置。旧有限路径包可直接登记，不要求重建旧单组
分析包。新配置调用阶段 96 的原接口，并在 `groups/<alias>/bundle/` 独立产出；单组内
仍要求相同物理组、相同拟合协议与不同仪器。重复物理身份在预检查阶段拒绝。
选择仅依据预先声明的身份，不用参数真值、拟合误差或结果排名挑组。

## 3. 预算怎样工作

预算使用整数操作次数，而不是秒数、内存或机器 CPU 使用率：

```yaml
budget:
  maximum_new_cpu_propagations: 0
  maximum_new_optimizer_attempts: 0
  maximum_analysis_prediction_evaluations: 0
execution_policy: sequential_continue_independent_no_retry
```

本次只读复用，因此三项上限均为 0。需要新计算时必须在新配置中显式增加预算。
执行前检查整个队列的保守工作量包络，超过任一上限即拒绝，不创建队列。

| 输入／阶段 | 声明预留上界 |
|---|---:|
| 已有完整分析包或有限路径包 | 新增计算 0，历史次数不收费 |
| 新观测任务，一个仪器／一条观测，S 个声明初值 | CPU ≤ 4 + 2S；优化尝试 ≤ 2S |
| 单组配置中的每个仪器，两种拟合方案 | 灵敏度快速预测 ≤ 25 + 17 = 42 |
| 每个仪器，两方案，K 个非零有限步长 | 有限路径快速预测 ≤ 2K |

CPU 上界包含四个背景基底角点和至多两方案 × S 个准入探针；重复探针、失败或不可行
可减少实际次数。分析预算遵循阶段 96 的计数口径：仅灵敏度和有限路径预测，不包括
对照阶段的保存预测重放、拟合内部目标函数调用或 SVD 次数。

这不是操作系统限流器，不保证运行墙钟时间，也不能在原科学内核的每个内部调用之间
强行停止。组完成后记录实际次数；不完整计数标为下界，预算合规为 `null`。未知计数
或超出本组预留会阻止后续新计算，但无需计算的保存组仍可继续。技术失败不自动重试，
不因结果不理想扩大边界或增加初值；捕获的队列／子编排中断停止后续组并保留全部槽。

## 4. 运行与产物

在仓库根目录运行：

```powershell
.venv/Scripts/python workflows/run_analysis_queue.py plan configs/identifiability/ar_i_m1_analysis_queue_v0.1.0.yaml
.venv/Scripts/python workflows/run_analysis_queue.py run configs/identifiability/ar_i_m1_analysis_queue_v0.1.0.yaml reports/m1_analysis_queue_20261005_v0.1.0
.venv/Scripts/python workflows/run_analysis_queue.py status reports/m1_analysis_queue_20261005_v0.1.0
.venv/Scripts/python workflows/run_analysis_queue.py verify reports/m1_analysis_queue_20261005_v0.1.0
```

示例目录已执行，第二条再次运行会拒绝覆盖；新批次需新配置及新目录。`run` 成功退出
码 0；保存失败、中断或含失败结果后退出码 2。CLI 的预检查只显示配置和预留摘要，
完整来源清单在 Python 返回值及不可变计划中。

```text
analysis-queue/
├─ analysis-queue.plan.json          # 全组声明、预算、输入哈希
├─ queue.claim.json                  # 一次执行声明，不自动续跑
├─ analysis-queue.state.json         # 组、所有拟合槽、错误、计数和覆盖
├─ groups/<alias>/overview.{zh,en}.md # 独立可读报告，阶段表连续
├─ groups/<alias>/bundle/            # 仅新执行的单组配置产生
├─ coverage.csv                     # 物理组 / 划分 / 仪器 / 方案 / 保存状态索引
├─ analysis-queue.zh.md / .en.md     # 批次双语总报告
└─ analysis-queue.manifest.json      # 来源与输出库存哈希
```

失败组、未执行组及其所有预声明拟合槽均保留。未知点数量不伪造为完整的 0；总计只
汇总已知数量，并给出 `point_counts_complete`。来源漂移保留最初哈希，最终核验拒绝。
CSV 是保存科学状态的索引，不是训练数据或资格过滤结果；使用时按 `group_alias` 联合
读取状态 JSON 的组处理状态、错误和来源核验。组来源失败时不能仅凭 CSV 的历史
`converged` 判断当前结果可信。强制杀进程或断电可能只能留下检查点，不宣称完成。

## 5. 实际结果与验收

本次预先登记两个已有验证物理组，并未重新拟合或计算弱方向：

| 保存物理组 | 输入 | 拟合状态 | 有限路径槽 |
|---|---|---|---|
| 421acbf4…（原 79／45／113） | 阶段 94 有限路径 | 收敛 5、边界受限 1 | 41 计算、6 基准、7 不可行 |
| dd5ce2d4…（原 93／59／127） | 阶段 96 完整分析包 | 收敛 3、边界受限 3 | 31 计算、6 基准、17 不可行 |
| 合计 | 2 个物理组，3 种仪器 | 12 槽：收敛 8、边界受限 4 | 108 槽：72 计算、12 基准、24 不可行 |

两组共 12 个灵敏度点接受、12 条路径完成。72 个已保存计算点中 59 个满足原声明
线性误差规则、13 个超出；12 个基准未评估。这不是新增预测结果，也不是仪器准确度
排名、置信区间或完整参数域覆盖。两组仍为 validation，不变成新的盲测集。

队列处理实际耗时 7.611 s，不含预检查、最终报告／库存写入开销；新增 CPU、优化、
分析预测与噪声次数均为 0，计数完整。593 个来源绑定、9 个输出文件核验通过。
实际执行与核验时禁用的 10 个计算入口调用均为 0；原两份来源清单哈希未改变。
26 项本步测试、100 项相邻回归共 126 项通过，定域 Ruff 与严格 Mypy 通过。
新计算队列分支由软件测试覆盖，本次实际运行只演示两种保存结果模式；不声称执行了
新的物理工况。原单组科学内核的实际执行证据见阶段 96。

[中文批次总报告](../../reports/m1_analysis_queue_20261005_v0.1.0/analysis-queue.zh.md) ·
[状态索引 CSV](../../reports/m1_analysis_queue_20261005_v0.1.0/coverage.csv) ·
[核验记录](../../reports/m1_analysis_queue_evidence_20261005_v0.1.0/verification-receipt.json)。

上一阶段的表格排版通过独立的[新分组概览](../../reports/m1_analysis_queue_20261005_v0.1.0/groups/validation-dd5ce2d4/overview.zh.md)
解决：所有阶段行连续输出，链接移到表后。旧冻结报告、源代码和科学结果均未改写。

## 6. 总体进度与下一步

```mermaid
flowchart LR
  A[模拟与原生观测] --> B[多仪器反演]
  B --> C[单组灵敏度与有限路径]
  C --> D[阶段 96：单组自动编排]
  D --> E[阶段 97：多组队列 / 预算 / 汇总]
  E --> F[下一步：批次平台导航与分组查看]
```

模拟主线已经具备单组自动分析和多组预算化组织能力。本步解决的是批次管理与结果
追踪，不新增物理精度结论。下一步接入批次结果导航页，按物理组选择仪器、拟合方案
与步长，联动既有原生光谱面板及导出；无需为页面建设重跑拟合。激发温度不是电子温度。
