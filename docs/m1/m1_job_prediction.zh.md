# 新任务光谱接入保存模型预测

日期：2026-10-03。范围：M1 本机工作台的冻结模型推断与六参数对照。
对应英文版：[m1_job_prediction.en.md](m1_job_prediction.en.md)。

## 1. 本步解决的问题

此前工作台能够提交受限工况、运行 CPU 正演并查看新光谱，但新任务与保存模型之间
尚未连通。本步增加独立推断适配器，把完成任务中的计数、掩码和逐观测曝光传给
已经训练并保存的模型，再把估计与配置真值并列显示。没有新增物理过程、原子数据
或标定数据；没有重新训练，也不把新任务自动加入学习集。

```mermaid
flowchart LR
    A[完成的 CPU 任务] --> B[完整 8192 像素计数<br/>逐观测曝光与掩码]
    B --> C[不含标签的 SpectrumBatch]
    M[六个固定保存模型<br/>首次来源检查及保存结果回放] --> D[冻结模型推断]
    C --> D
    D --> E[独立预测目录<br/>估计、状态、告警]
    T[模拟配置真值] --> F[预测完成后的六参数对照]
    E --> F
    F --> G[中英文工作台及 CSV/NPZ/MD]
```

配置真值不进入 `SpectrumBatch`。适配器在所有模型调用结束后才构建 SI 真值表；
改变对照表不会改变模型的输入或预测。这个隔离是防止标签泄漏的实现边界，不等于
已经证明模型有实验诊断能力。

## 2. 模块及固定模型配置

| 文件 | 职责 |
|---|---|
| `src/arspectwin/learn/m1_job_prediction.py` | 任务适配、模型缓存、独立状态与预测产物 |
| `src/arspectwin/learn/saved_prediction.py` | 已有无标签预测 API；本步未改动 |
| `src/arspectwin/simulate/m1_workbench.py` | 本机提交、状态、数据与下载接口 |
| `src/arspectwin/simulate/templates/m1_workbench.*` | 中英共用页面与六参数表 |
| `configs/learn/ar_i_m1_job_models_v0.1.0.yaml` | 固定模型注册表，不包含输入真值或学习集 |

注册表固定六个保存版本：`old_pixel`、`new_pixel`、`old_summary`、`new_summary`、
`old_branch`、`new_branch`。旧支线版本固定 `branch_background`；新版支线使用其保存
清单选定的 `base`。这意味着新版支线与新版摘要可能给出相同结果，不能把它们当作
两个独立模型证据。界面默认显示旧支线版本，只是固定的浏览默认值，不依据新任务
真值动态选择模型，也没有替换既有基线结论。

`FrozenJobPredictors` 在工作进程中首次使用时加载并检查保存模型，调用已有保存
结果回放门禁。后续任务复用内存权重，但仍检查缓存模型的传递来源和产物哈希；
来源变化时拒绝使用缓存。逐次 HTTP 状态查询不触发重新训练或完整科学回放。

## 3. 输入合同与单位

适配器直接读取 `outputs/m1-operating-sweep.npz`，不生成替代谱、不归一化、不重采样。
样本顺序、`sample_case_index`、清单中的 case/sample ID 必须一致；曝光根据每条观测
所属工况映射，而不是用一个全局曝光替代。探测器的空气／真空波长介质和仪器配置
哈希传给原预测 API。原 API 只接受精确匹配的完整探测器轴或保存的选定像素轴；
本接口送入完整轴，由模型按其冻结的像素索引选择输入。

| 对照目标 | 公共字段与 SI 单位 | 解释边界 |
|---|---|---|
| 激发温度 | `excitation_temperature_K`，K | 不等于电子温度 |
| 上能级有效柱密度尺度 | `total_upper_column_density_m2`，m⁻² | 保留既有字段名，不解释为总气体密度 |
| 本征高斯标准差 | `intrinsic_gaussian_sigma_m`，m | 不自动解释为气体温度 |
| 源背景幅度 | `source_background_amplitude_W_m2_sr_m`，W m⁻² sr⁻¹ m⁻¹ | 在源辐亮度层定义 |
| 响应倾斜 | `response_tilt_fraction`，1 | 仪器响应的模拟形状参数 |
| 背景斜率 | `background_slope_fraction`，1 | 源背景的模拟形状参数 |

上游旧清单第一列使用激发能量温标 eV，对照表按 `e/k_B` 转为 K；转换值及 Python、
NumPy、SciPy、Pydantic 版本记入新清单。核心计数仍为像素积分计数，不改成计数率。
显示层波长可用 nm，六参数数据与差值使用 SI；差值是估计减配置值，不是置信区间。

## 4. 排除、失败与告警

所有观测行及模型槽位都保留。

- `noise_mode=off`：保留配置真值与观测，以 `excluded_source` 和 `noise_off` 记录；
  不把理想谱当成含噪训练域中的可用预测样本。
- 上游 `source_failed` / `sample_failed`：保留原始状态、原始错误和对应槽位，
  不请求推断，另记明确的 `upstream_*` 排除原因。
- `sampled` / `saturation_limited` 的含噪观测：请求已有预测 API，由其掩码、有效
  像素数、饱和、曝光和数值检查决定结果，不强行把饱和样本改为正常样本。
- 非物理但有限的估计：保存原数值并标记 `predicted_nonphysical`，不截断或替换。
- 无法计算的估计：NPZ 保留 NaN，JSON 表示为 null，页面显示“—”，不显示成零。
- 全局输入合同、来源或模型加载失败：独立预测状态记为 failed，部分产物保留；
  CPU 模拟任务与其完整科学产物不改成 failed。

QC 告警不是不确定度；超训练范围告警也不能证明有或没有外推能力。

## 5. 状态与产物管理

```mermaid
stateDiagram-v2
    [*] --> not_requested
    not_requested --> queued: 显式提交空预测请求
    queued --> running: 独占 runner claim
    running --> completed: 六模型结果保存成功
    running --> failed: 异常和部分产物保留
```

工作台使用一个后台执行器；模拟与推断共享它，忙时拒绝新执行请求但允许状态查询。
推断不自动启动、不自动重试、不覆盖同任务的既有预测。进程硬中断可能留下 running，
重启只查看记录，不自动抢占或重跑。若需要新版本预测，应通过 CLI 明确指定独立新
目录，并保留旧目录；工作台当前没有重试／版本切换界面。

默认预测目录是任务旁的 `predictions.v0.1.0/`，**不在**哈希绑定的 `outputs/` 内：

```text
web-<server-generated-id>/
├─ job.inputs.manifest.json / job.state.json     原任务，不改写
├─ outputs/                                    原九个科学产物，不增删
└─ predictions.v0.1.0/
   ├─ prediction.inputs.json / prediction.state.json
   ├─ runner.claim.json                        独占执行，不通过页面下载
   ├─ job-predictions.manifest.json
   ├─ job-predictions.npz                       n × 6 个模型 × 6 个参数
   ├─ predictions.csv                          每个样本／模型一行
   └─ job-predictions.zh.md / job-predictions.en.md
```

新清单记录任务来源、固定模型路径／哈希、实际支线 arm、单位、各槽位状态、运行版本、
来源和产物哈希。状态原子替换并带内容校验；目录独占创建，runner claim 排除并发执行。
读取 API 校验保存状态与产物哈希，**不是**重新执行模型预测，也不是抗恶意重签清单
的密码学身份认证。历史页面提交只保存当时的 UI 来源哈希，并未打包旧 UI 可执行环境。

## 6. 使用方式

启动工作台：

```powershell
.venv/Scripts/arspec simulate serve-m1-workbench configs/simulate/ar_i_m1_workbench_v0.1.0.yaml
```

打开 `http://127.0.0.1:8769/index.zh.html`，选择已完成任务，点击“运行保存模型预测
（不训练）”。等待独立预测完成后，可切换保存模型、工况和观测；噪声关闭记录显示
配置值但不显示估计。下载链接提供 CSV、NPZ 和对应语言 MD。

CLI 也可显式指定新目录：

```powershell
.venv/Scripts/arspec simulate predict-m1-job <completed-job-directory> configs/learn/ar_i_m1_job_models_v0.1.0.yaml <new-prediction-directory>
.venv/Scripts/arspec simulate inspect-m1-job-prediction <prediction-directory>
```

新增 `POST /api/jobs/<id>/predict` 只接受 `{}`，不能由客户端提交模型路径、权重、
学习集或真值。沿用精确本机 Host、同源 Origin、每次启动写令牌与请求长度限制。
新增 `GET /api/jobs/<id>/predictions` 只返回完成的保存结果；文件下载沿用路径与哈希
白名单。模型注册表为本地可信配置，`model_registry: null` 可关闭页面预测入口。

## 7. 进度与下一步

本次已从中文页面对 `web-24601828f113a7fdacfa` 执行一次预测，保存形状为 4×6×6：
24 个样本／模型槽位中，12 个含噪估计、12 个噪声关闭排除；没有预测失败或非物理
估计。旧支线基准观测有一项 `training_mean_imputation` 告警，对应一个无效特征由
冻结模型的训练均值填补；它不是训练范围告警。首轮模型检查、加载与推断共 87.398 s。
49 项定向测试和所改模块静态检查通过；中英文模型切换及排除显示已实际检查。
CPU 原清单哈希未变。请求工况默认旧支线激发温度估计 16344.654 K，而配置值约
18277.116 K；背景斜率估计 0.0786653，而配置值 0.2。偏差保留展示，未作结果修饰。

界面检查证据：[完整中文工作台截图](../../reports/workbench_prediction_ui_qa_20261003_v0.1.0/completed.zh.v1.1.jpg)。
下图保留模型、样本状态和六参数对照；窄窗口的差值列可在表格内部横向滚动查看。

![保存模型六参数对照](../../reports/workbench_prediction_ui_qa_20261003_v0.1.0/parameter-panel.zh.jpg)

本步把 M1 的“配置 → 任务 → 正演 → 光谱 → 保存模型估计 → 参数对照”操作链连接起来。
实现和验证证据见 [progress.md](../progress.md)；本文件不将结构测试当作物理精度证明。
下一步增加可配置、来源绑定的批量工况任务，让多个工况在一次提交中运行并共享现有
光谱／预测接口，输出逐工况状态和批量汇总；不重复训练或仅循环检查旧结果。
