# 无真值原生观测反演任务接口

更新日期：2026-10-04。对应简明执行日志第 90 步。

[English edition](m1_observation_task.en.md) · [物理恢复内核](m1_native_recovery.zh.md) · [已有结果浏览器](m1_native_recovery_browser.zh.md)

## 1. 本步的目的与边界

将“带模拟真值的开发批次研究脚本”与“只凭观测执行反演的任务”分开。
任务接收原生计数、保存的标准差、掩码、曝光及仪器／物理配置；没有模拟真值、旧估计或回归预测字段。
初值由声明边界生成。模拟真值只应由独立评价层读取，本任务不计算参数真值误差。

本步复用现有 SI 正演门面、CPU 通用仪器链、带掩码有界 WLS、多初值与固定形状消融，
不新增原子过程或修改旧物理内核。新增的是观测输入契约、提交冻结、执行一次、状态查询、失败保全和只读回放。
当前文件适配器登记开发模拟／软件夹具来源；它没有绕过现有实验 intake、预处理与校准审核。
拟合算法不需要真值，与某种实验数据格式已经完成审核是不同的事情。

## 2. 输入与任务分层

```mermaid
flowchart LR
  A[保存的模拟观测] --> B[只提取观测字段的适配器]
  C[后续经审核的观测适配器] -. 相同数组契约 .-> B
  B --> D[无真值观测包]
  E[仪器与原子配置 / 参数边界] --> F[提交并冻结任务]
  D --> F
  F --> G[声明探测点的 CPU 入场检查]
  G -->|获准| H[带掩码有界 WLS / 两种方案]
  G -->|不获准| I[保留全部槽位与阻断状态]
  H --> J[参数 / 曲线 / 残差 / 初值日志]
  K[模拟真值与参数误差评价] -. 独立层，不进入拟合 .-> J
```

核心文件：

- [m1_observation_inputs.py](../../src/arspectwin/infer/m1_observation_inputs.py)：观测包、来源验证、原生数组检查及旧冻结结果适配。
- [m1_observation_task.py](../../src/arspectwin/infer/m1_observation_task.py)：请求、状态、CPU 入场、一次执行和回放。
- [run_observation_task.py](../../workflows/run_observation_task.py)：`export / submit / run / status / validate` 命令入口。
- [接口测试](../../tests/test_m1_observation_task.py)：软件夹具验证，不作为物理精度证据。

旧模拟启动脚本、旧只读结果页及冻结研究产物保持不变。此步提供 Python／命令行任务接口，尚未在旧页面增加在线拟合按钮。

## 3. 六类观测数组

观测目录包含 `observations.npz` 和 `observations.manifest.json`。
设观测数为 N、原生像素数为 P，NPZ 只接受下表六个字段：

| 字段 | 形状／类型 | 含义 |
|---|---|---|
| `pixel_centers_m` | P，float64 | 原生像素中心，单位 m |
| `pixel_edges_m` | P+1，float64 | 严格递增的原生像素边界，单位 m |
| `observed_counts` | N×P，float64 | 未重采样的原始观测计数 |
| `sigma_counts` | N×P，float64 | 外部提供的条件标准差，单位 counts |
| `usable_mask` | N×P，bool | 调用者明确给出的可用像素掩码 |
| `exposure_s` | N，float64 | 每条观测曝光，单位 s |

`targets_SI`、`cpu_expected_counts`、`estimated_parameters_SI` 或其他多余数组会被拒收。
原生中心必须恰好对应相邻边界中点；与加载仪器的边界、中心及 air／vacuum 介质必须完全一致。
不按中心插值，不自动估计校准，不用不同仪器的网格冒充匹配。
仪器已声明坏像素时，观测掩码必须明确排除它们。当前快速链要求线性探测器假设。

结构性错位在提交前拒绝；原始数组里的非有限计数、负计数、坏 σ、坏曝光和阻断记录不被清洗删除。
进入拟合域的坏值会产生对应失败状态，域外或已明确掩掉的值不参与目标函数。
当前沿用内核不接受拟合域内的负计数；任务保留 `sample_failed`，不会裁负值或偷偷缩小掩码。
这也意味着不能把已扣暗的有符号数据直接混用为本版本的原始计数契约。

manifest 保留观测 ID、ready／blocked、原始状态、明确错误、源全局索引／仪器／划分、波长介质、
数组哈希及来源文件绝对路径／哈希。读取后数组设为不可写；blocked 行同样保留。
当前从旧结果导出时仅访问上述观测数组及索引，不读取真值／CPU 期望观测谱／旧预测数组。
源归档可能包含这些字段，其文件哈希仅用于保留谱数据谱系，不向优化器提供字段值。

## 4. 请求、初值与 CPU 入场

[本次任务请求](../../configs/infer/ar_i_m1_observation_task_resolution_v0.1.0.yaml)单独声明：
观测目录、仪器配置、原子快照、选线、数值源网格配置、拟合波段、六参数 SI 上下界、
初值边界分数、方案开关、固定形状值、初值分歧阈值及最少拟合像素数。
请求没有“真值”或“任意初始估计”字段，多余字段由严格模式拒绝。

前四个正量的初值按对数边界插值，两个有符号形状按线性边界插值。对分数 f：

\[
\theta_j^{(f)}=\exp\!\left[(1-f)\log L_j+f\log U_j\right],\quad j=1,\ldots,4,
\]

\[
\theta_j^{(f)}=(1-f)L_j+fU_j,\quad j=5,6.
\]

本次沿用 `[0.25,0.5,0.75]` 和既有共享设计支持，不因新观测结果调整边界或初值。
联合方案恢复六项；固定形状方案仅恢复前四项，后两项固定为 0 和 0.05。
温度的公开量及优化对数坐标以 K 为基础；仅在旧原子 API 边界换为 eV。
它是激发温度，不是电子温度；宽度是本征 Gaussian σ，不是 FWHM。

新任务不借用观测的真值生成 CPU 核对谱：探测参数就是上述声明初值，以及对应固定形状变体。
对输入中 ready 行的每种有效曝光核对这些探测点，保存 CPU／快速计数和每条误差。
连续谱先构建四个单位基底角点；入场门槛沿用信号相对 L2 ≤ 1e-3、活动像素最大相对差 ≤ 7e-3。
比较去除双方共同暗计数，不依靠抵消信号差来获准。

入场结果先落盘，才可能调用优化器。任何点超限或数值失败都阻断整个此任务后端，全部槽位保留。
这些有限探测点不是连续域正确性的证明，也不保证参数可辨识。
CPU 调用计数区分已完成的四角基底构建与尝试的整链探测；若基底构建异常且部分次数未知，会明确标为不完整，不把未知当作零。

## 5. 任务状态与失败保全

```mermaid
stateDiagram-v2
  [*] --> submitted: 提交冻结，无计算
  submitted --> running: 独占 runner claim
  running --> completed: 全部槽位获得估计
  running --> completed_with_failures: 有阻断或失败槽位
  running --> failed: 来源或任务级错误
  completed --> [*]
  completed_with_failures --> [*]
  failed --> [*]
```

“completed”表示任务已执行完、每个方案槽位得到估计，不表示参数正确。
触边与初值分歧仍独立保留，触边估计不会被删掉来改善汇总。

- `submit` 冻结请求、观测与代码／数据身份，不生成正演谱、不启动拟合。
- `run` 先独占创建 claim，再执行一次；已运行、失败或中断的目录都不原地重试。
- 输入 blocked、后端未获准、坏曝光、像素不足、样本／优化失败各有独立状态。
- 每个方案／观测结束后保存记录、参数、完整原生预测、尝试日志及状态检查点。
- 任务级错误将尚未完成的槽位标为 `task_failed`；已经完成的拟合保留，不删除部分产物。
- 输出目录必须新建并与观测／冻结来源目录隔离。来源或产物变化被哈希检查拒绝。
- 写入检查点采用原有原子状态写入方法。查询恰逢产物更新的短窗口，可能报告 inventory 不匹配，待本次检查点落盘再查询；不据此启动第二个 worker。

## 6. 执行命令

本次观测为 resolution-2048 的全局索引 17，冻结划分是 validation；没有重复执行上一批的测试观测。
[导出配置](../../configs/infer/ar_i_m1_observation_packet_resolution_v0.1.0.yaml)显式指定仪器和全局索引。

```powershell
.venv/Scripts/python -m workflows.run_observation_task export configs/infer/ar_i_m1_observation_packet_resolution_v0.1.0.yaml reports/m1_observation_packet_20261004_v0.1.0
.venv/Scripts/python -m workflows.run_observation_task submit configs/infer/ar_i_m1_observation_task_resolution_v0.1.0.yaml reports/m1_observation_task_20261004_v0.1.0
.venv/Scripts/python -m workflows.run_observation_task run reports/m1_observation_task_20261004_v0.1.0
.venv/Scripts/python -m workflows.run_observation_task status reports/m1_observation_task_20261004_v0.1.0
.venv/Scripts/python -m workflows.run_observation_task validate reports/m1_observation_task_20261004_v0.1.0
```

已存在的导出／任务目录不能覆盖；上述已执行示例不可原目录再跑一遍。
新任务请另存请求与输出目录。`validate` 只使用保存基底和 CPU 探测数组回放初值、终点目标值、
最佳解、边界／分歧、完整预测、CSV 及中英文报告，不重建 CPU 基底或启动优化。

产物主要包括：`job.state.json`、`task.inputs.manifest.json`、请求与观测快照、
`backend-admission.manifest.json`、连续谱基底、CPU 探测数组、
`observation-recovery.manifest.json`、`results.npz`、`fit-results-SI.csv`、拟合图和中英文任务报告。

## 7. 本次实际执行结果

2026-10-04 已完成导出、冻结提交及一次执行，任务耗时 249.737 s。
输入为 `resolution-2048-17` 的一条保存模拟观测：全网格 2048 像素，曝光 0.0959223622942962 s，
650–950 nm 拟合域内 683 个可用像素。它来自既有 validation 划分，未读取该观测的参数真值。
输出冻结 198 项来源绑定和 15 项产物哈希；任务状态为 `completed`，但两种估计都为 `boundary_limited`。

| 配置 | 自由参数数 | 成功初值／尝试 | 数据 χ² | 质量记录 |
|---|---:|---:|---:|---|
| 联合形状 `joint_shapes` | 6 | 3／3 | 692.1943224819545 | 激发温度上界，初值解无超阈值分歧 |
| 固定形状 `fixed_shapes` | 4 | 3／3 | 702.1887287281829 | 激发温度上界，初值解无超阈值分歧 |

两组的激发温度估计均约 20888.13 K，触及预先声明上界。
不能因此认定温度已被可靠测定；相近残差、多初值终点一致也不消除边界限制。
联合方案的 χ² 较低，但自由参数更多，不能仅由此推断参数恢复更准确。
本步未扩大边界、筛选初值或重新拟合，完整记录留给后续独立可辨识性分析。

本次新增整链 CPU 传播 10 次：4 个连续谱基底角点及 6 个声明探测点。
6 项入场检查全部通过，最大信号相对 L2 为 1.31707e-5，活动像素最大相对差为 1.48753e-4；
分别低于 1e-3 和 7e-3 门槛。优化器在入场结果冻结之后启动，无新增噪声抽样。

![保存观测及两种原生拟合；下图为带掩码标准化残差](../../reports/m1_observation_task_20261004_v0.1.0/native-fit.png)

上图按实际像素边界绘制观测和预测，没有插值；下图为 `(预测−观测)/σ`，只画有效拟合像素。
曲线高度重合时，残差仍可区分两种方案。图像是观测空间拟合检查，不是参数真值误差图。
批量任务的图仅展示第一条 ready 观测，全部槽位的预测和状态仍保存在 NPZ／manifest 中。

记录入口：[中文任务结果](../../reports/m1_observation_task_20261004_v0.1.0/task-result.zh.md)、
[SI 参数 CSV](../../reports/m1_observation_task_20261004_v0.1.0/fit-results-SI.csv)、
[结果 manifest](../../reports/m1_observation_task_20261004_v0.1.0/observation-recovery.manifest.json)、
[入场记录](../../reports/m1_observation_task_20261004_v0.1.0/backend-admission.manifest.json)。
结果 manifest 哈希为 `sha256:81bed4523586df94df8e68c75ad854d865f76b778ec96093e6e79e0862d6ad6a`。

## 8. 验证范围

10 项新增接口测试覆盖真值字段拒收、零计算提交、全槽位保全、坏 σ、CPU 入场阻断、
仅一次执行、来源变化、基底构建异常、报告阶段异常、无 CPU／优化的回放与产物篡改。
导出测试还禁止访问源归档的真值、CPU 期望观测谱和预测字段。软件夹具使用明确的多项式计数映射，
不冒充原子模型、校准或实验数据。另有 19 项既有 SI／物理数值内核回归通过，共 29 项不同的定向测试。
新增 Python 的 Ruff 与严格 Mypy 通过。
实际任务的只读回放通过；回放时显式禁止 CPU 传播和优化器调用，保存的目标值、参数、状态、
预测、CSV 和中英文结果报告一致。旧物理恢复 manifest 及 244 项来源不变；
旧浏览服务 271 项绑定身份不变。本次检查范围不是全仓库、发布 wheel、连续域或诊断精度验收。

## 9. 总体进度与下一步

原生模拟数据到统计／物理研究及结果浏览的开发链已完成；本步补上与模拟真值解耦的反演执行接口。
下一步把该任务接口接入独立平台页面：登记观测包、冻结提交、查询执行状态、查看新任务的原生曲线和质量记录。
仍复用当前物理内核，不在已查看的小批数据上反复调初值或边界。
