# M1 可追踪单次 CPU 模拟任务

## 本步目的与结果

在既有正演之上增加“提交—执行—查询—验收”接口，使模拟成为有明确配置、状态和
产物的独立任务。此次没有改动原子数据、布居模型、仪器算法或学习模型，没有覆盖
旧平台与旧科学快照。接口已通过实际 CPU 执行，不只是预留函数。

本机结果：[中文光谱报告](../../reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0/outputs/index.zh.html) /
[English report](../../reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0/outputs/index.en.html)。
任务记录：[状态与产物索引](../../reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0/job.state.json) /
[冻结输入清单](../../reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0/job.inputs.manifest.json)。

## 与项目主线的关系

| 环节 | 当前状态 | 本步影响 |
| --- | --- | --- |
| CPU 正演、通用仪器、噪声和掩码 | 已有模块和来源绑定产物 | 直接复用，不更换物理实现 |
| 多批学习集与旧／新版基线比较 | 保留 200 条观测、49 个物理组、6 个模型版本 | 不增加训练、不改变模型选择 |
| 离线光谱平台 | 已能浏览保存的光谱和参数 | 保留旧入口，本步尚未增加页面提交按钮 |
| 单次模拟任务 | 本步已实现并实际执行 | 配置快照、持久状态、单次抢占、失败和产物索引 |
| 本机页面提交与查询 | 下一步 | 调用本步包 API，不在前端重写物理算法 |

本次 8 条观测保存在单独任务内，没有自动合并到已有 200 条学习数据中，也没有进行
参数拟合或重新训练。先建立可靠的任务边界，再接入页面，避免界面与科学计算混在一起。

## 执行结构与状态含义

```mermaid
flowchart LR
    A[用户 YAML 请求] --> B[提交接口\n冻结原请求与绝对来源路径]
    B --> Q[queued\n未执行正演]
    Q --> C[独占 runner.claim.json\n同一目录只允许一个执行者]
    C --> R[running\n持久记录 UTC 时间]
    R --> P[既有 CPU 正演\n粗／细网格与检测器采样]
    P --> V[保存并检查光谱产物]
    V --> D[completed\n附工况与样本 QC]
    R --> F[failed\n保留错误及部分文件]
    P --> F
    V --> F
    D --> I[job.state.json\n状态、耗时、文件 SHA-256 索引]
    F --> I
```

`completed` 表示请求执行、保存及产物检查完成，不代表所有工况都合格。
例如后台完整保存了 `model_failed` 或 `grid_qc_failed` 槽位，任务仍可完成，但
`case_status_counts` 和 `all_cases_ready=false` 必须保留这一事实。
`sample_status_counts` 保留 `source_failed`、`sample_failed` 和 `saturation_limited` 等状态；
`all_sample_slots_sampled` 只检查所有槽是否为 `sampled`，不是参数准确率或所有像素可用率。

`failed` 表示任务层无法完成，记录错误类型、错误消息及已经写入的部分文件。
来源在排队后变化会进入失败状态，不重新绑定新文件。检查命令确认“失败记录完整”
不等于失败产物可用于科研分析。输入快照本身若被损坏，完整性检查会阻断，不能靠
重算哈希把它自动视为合法的新请求。

## 配置与物理边界

预设文件是 `configs/simulate/ar_i_m1_simulation_job_v0.1.0.yaml`，结构为任务身份、
固定 CPU 后端名和内嵌 `operating_sweep`。相对的 `source_demo_directory` 按原请求文件
所在目录解析，提交后写成绝对路径，移动任务目录不会改变它的含义。

内嵌工况配置沿用已有接口：温度、柱密度尺度、本征高斯宽度、背景幅度和曝光使用
无量纲倍数；响应倾斜和背景斜率使用无量纲参数；显示波段使用明确的 `_m` 单位名称。
这些参数都是模拟假设，不能当作新的实验输入或标定。这里没有新增物理过程，现有
每工况噪声关闭观测继续作为检测器采样的消融路径。

物理计算仍是选定 Ar I 谱线的 M1 有效 Boltzmann 激发布居、本征线型、源背景、仪器
响应／线扩展／像素积分及检测器采样。温度是激发温度，不是电子温度；M1 柱密度
参数是模型的有效上能级柱密度尺度，不是总气体柱密度。后台旧报告明确以 eV 展示
激发温度，任务层没有引入新的含混温度名称。后续页面若显示 K，应调用既有单位转换。

继承本机 NIST ASD 5.12 快照及既有来源、访问日期和内容哈希。本步没有下载、编造或
替换外部物理数据。来源记录与访问／许可状态留在父清单及本次正演清单中；这些本机
来源绑定文件不是可直接对外分发的数据包。

## 实际执行结果：2026-10-03

预设只改变曝光，便于同时检查任务流程与已知线性规律。其它源参数和仪器参数不变。
随机种子为 `20261003`；每工况保留 1 条噪声关闭观测和 3 条独立含噪观测。

| 工况 | 曝光 / s | 网格相对 L2 | 最大理想像素计数 | 状态 |
| --- | ---: | ---: | ---: | --- |
| reference | 0.100 | 0.0004055663 | 9373.55 | ready |
| exposure-1p4 | 0.140 | 0.0004055663 | 13122.97 | ready |

任务记录运行耗时 57.708 s；2 个工况，8 × 8192 完整像素计数，6 次新含噪抽样，
没有失败或饱和。原仪器轴为 200–1100 nm，预览显示 650–950 nm 与
749.5–752.5 nm；仅包含已有选定谱线及背景，并非完整 Ar 原子／分子光谱库。
粗／细源网格仍为 180001／360001 点，误差门限为 0.001。

理想计数满足当前固定源背景、线性响应、固定暗计数率模型下的曝光比例关系：

```text
||C(0.14 s) - 1.4 C(0.10 s)||₂ / ||1.4 C(0.10 s)||₂ = 1.5629 × 10⁻¹⁶
```

这只是本次配置下的数值一致性检查，不是普适精度或实验验证。含噪观测不应逐像素
严格满足该比例。局部图右下角展示曝光对照；其它三个面板只重复固定基准，不表示
本步同时执行了温度、柱密度和线宽扫描。

![本次任务局部光谱，右下为曝光对照](../../reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0/outputs/operating-detail.png)

## 文件、追踪和命令

```text
任务目录/
├── request.yaml                  原请求字节快照
├── request.resolved.json         路径归一化的完整请求
├── operating.config.json         实际交给既有 CPU 后端的配置
├── job.inputs.manifest.json      3 个快照哈希与 17 条来源绑定
├── runner.claim.json             永久保留的单次执行占用记录
├── job.state.json                原子替换的状态、历史、结果、错误及索引
└── outputs/                      9 个科学产物
    ├── m1-operating-sweep.manifest.json / m1-operating-sweep.npz
    ├── scenario-summary.csv
    ├── operating-overview.png / operating-detail.png
    ├── index.zh.html / index.en.html
    └── m1-operating-sweep.zh.md / m1-operating-sweep.en.md
```

状态写入采用本目录内临时文件、刷盘和原子替换；抢占采用文件独占创建。
读取状态无需生成光谱。终态文件索引检查相对路径、大小及 SHA-256；完整验收进一步
核对冻结请求、来源和已有后台产物，不生成新光谱、不抽噪声、不拟合。
外部来源仍需保留在原绑定位置；本步不提供来源文件迁移或可移植发行包。

仓库根目录 PowerShell 入口如下。示例输出目录已经存在，因此提交示例不可再次覆盖运行：

```powershell
.venv/Scripts/arspec simulate submit-m1-job configs/simulate/ar_i_m1_simulation_job_v0.1.0.yaml reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0
.venv/Scripts/arspec simulate run-m1-job reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0
.venv/Scripts/arspec simulate inspect-m1-job reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0
.venv/Scripts/arspec simulate validate-m1-job reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0
```

新尝试请新建请求身份和输出目录，不能重跑 completed／failed 目录。`run-m1-job`
遇到任务失败返回非零退出码；`inspect-m1-job` 输出 JSON。原请求文件之后被编辑，
不会改变已提交的原字节快照。实现和配置保留在包中，不依赖 notebook 算法。

## 已执行检查与下一步

13 项任务层测试与 7 项既有工况测试，共 20 项通过。任务层测试使用明确的软件模拟
替身，不充当物理数据；覆盖提交不运行、快照、并发抢占、终态禁重跑、部分文件保留、
来源漂移、写入失败、键盘中断、结果／索引损坏、已有文件保护和 CLI 退出语义。
本次实际任务的 queued、运行中查询、completed 及只读验收均已执行；Ruff 和新模块
Mypy 通过。检查范围不包括全仓库测试、浏览器提交功能或发行安装。

普通异常和可捕获中断会保留失败记录；操作系统强制杀进程、断电或无法写盘仍可能
留下 running／占用记录，不自动宣称完成、不抢占旧记录。本步没有调度器、断点续跑、
取消接口或本机 HTTP 写入服务，也没有把任务接入已冻结的离线平台。

下一步：增加仅限本机的任务提交／状态查询页面，调用这四个包 API，终态后进入本次
光谱报告。新增入口与原离线快照分离；服务不得接受任意外部路径或对外暴露写入端点。
