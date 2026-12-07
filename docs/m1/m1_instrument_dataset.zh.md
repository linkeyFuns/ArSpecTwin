# M1 多仪器原生网格数据接口与导出

更新日期：2026-10-04。对应执行日志第 80 步。

## 1. 本步完成了什么

将第 79 步已保存的四个模拟任务组织成一份可读取的数据集。不同仪器保留不同像素数，
仅在同一仪器域内按观测行拼接；没有重新正演、重新抽样、插值、拟合或训练。
本步解决的是“模拟结果如何成为有明确约定的数据输入”，没有新增物理过程。

实现位于 `src/arspectwin/datasets/m1_instrument.py`。命令行提供显式导出与只读复核，
Python 接口提供全槽位视图及显式的模型资格视图。既有正演、任务、扫描和模型文件不改写。

```mermaid
flowchart LR
  A[四个冻结模拟任务<br/>保存的计数、状态与来源] --> B[读取并核对来源与任务产物]
  B --> C[4096 像素域<br/>6 条观测]
  B --> D[2048 像素域<br/>6 条观测]
  B --> E[8192 像素域<br/>12 条观测]
  C --> F[公共样本索引<br/>SI 真值、曝光、物理组、重复标记]
  D --> F
  E --> F
  F --> G[全槽位审计视图<br/>24 条记录]
  F --> H[显式模型资格视图<br/>11 条含噪非重复记录]
  F --> I[未来分区检查接口<br/>同物理组不得跨分区]
```

## 2. 实际导出结果

配置：`configs/datasets/ar_i_m1_instrument_development_v0.1.0.yaml`。
产物：`reports/m1_instrument_dataset_20261004_v0.1.0`。

| 仪器域 | 波段 / nm（空气波长） | 原生像素数 | 数组形状：全部观测 | 模型资格观测 | 不同物理组 |
|---|---|---:|---|---:|---:|
| sampling-4096 | 200–1100 | 4096 | 6 × 4096 | 3 | 1 |
| resolution-2048 | 200–1100 | 2048 | 6 × 2048 | 3 | 1 |
| narrow-8192 | 650–950 | 8192 | 12 × 8192 | 5 | 3 |

四个任务全部 `completed`，12 个工况、24 个观测槽位全部保留，观测状态均为 `sampled`。
共有 3 个不同物理组、2 条重复观测、84 个去重后的文件来源绑定。
曝光为 0.06、0.10、0.14 s；只有窄波段的柱密度扫描改变六参数中的柱密度。
激发温度、本征宽度、背景幅度、响应倾斜和背景斜率在本批中均为常量。

因此，本批明确标为 `instrument_interface_development`，所有观测的 `split` 均为
`development`，`evaluation_ready=false`。11 条模型资格记录是接口可用行数，
不是已训练样本、独立测试样本或六参数覆盖充分的证明。

## 3. 数据合同

文件结构如下；每个 NPZ 均可用 `numpy.load(..., allow_pickle=False)` 读取：

```text
m1_instrument_dataset_20261004_v0.1.0/
├─ instrument-dataset.state.json       # 写入状态、错误、时间与产物哈希
├─ instrument-dataset.manifest.json    # 配置、来源、仪器、真值、全部记录与输出哈希
├─ sample-index.csv                   # 全局记录索引，含原任务定位与排除原因
├─ instrument-dataset.zh.md
├─ instrument-dataset.en.md
└─ domains/
   ├─ sampling-4096.npz
   ├─ resolution-2048.npz
   └─ narrow-8192.npz
```

设某仪器域有 N 条观测、P 个像素，核心字段为：

| 字段 | 形状 | 约定 |
|---|---|---|
| `pixel_centers_m` / `pixel_edges_m` | P / P+1 | 保存原生中心与边界，单位 m，不重采样 |
| `spectra_counts` | N × P | 原始保存计数，允许负的含噪值；不裁剪、不扣背景 |
| `cpu_expected_counts` | N × P | 对应工况的保存 CPU 期望，按观测行重复，不重算 |
| `sigma_counts` | N × P | 原观测不确定度，单位 counts，保留非有限状态 |
| `usable_mask` / `saturated_mask` | N × P | 保存的原始可用／饱和掩码 |
| `bad_pixel_mask` | P | 仪器坏像素掩码 |
| `feature_mask` | N × P | 可用且计数、sigma 有限、sigma > 0；不把负计数判作失败 |
| `targets_SI` | N × 6 | 配置真值，参数顺序和单位见下表 |
| `source_truth_physical` | N × 6 | 保存原六参数数值，首项仍为原接口 eV 温度能量标度 |
| `exposure_s` | N | 实际曝光，单位 s，独立于六参数标签 |
| `sample_indices` / `source_physical_groups` | N | 全局样本定位／跨仪器物理组标识 |
| `eligible_for_model` | N | 明确的模型资格标记，不删除原行 |

`targets_SI` 采用如下固定顺序：

| 序号 | 字段 | 单位 | 含义 |
|---:|---|---|---|
| 0 | `excitation_temperature_K` | K | M1 激发温度，不是电子温度 |
| 1 | `total_upper_column_density_m2` | m⁻² | M1 总上能级有效柱密度参数，不是电子密度 |
| 2 | `intrinsic_gaussian_sigma_m` | m | 本征高斯标准差，不是 FWHM |
| 3 | `source_background_amplitude_W_m2_sr_m` | W m⁻² sr⁻¹ m⁻¹ | 源背景谱辐亮度幅度 |
| 4 | `response_tilt_fraction` | 1 | 无量纲响应倾斜参数 |
| 5 | `background_slope_fraction` | 1 | 无量纲背景斜率参数 |

原接口首项通过 `T_exc[K] = T_exc[eV] × e / k_B` 转成 K；实际基准 1.5 eV 对应
17406.777182325124 K。清单记录转换常数、系数与 SciPy 版本，真值不是由本批光谱拟合所得。
仪器配置、波长介质、波段、像素宽度、ILSF 和配置哈希均保留在仪器域元数据中。
当前三种仪器仍为通用模拟假设，`simulation_assumption_only=true`。

## 4. 物理组、重复观测和资格

物理组由冻结的源演示、原子快照、选线、预览配置哈希及精确六参数共同定义。
不包含仪器身份、曝光或噪声种子。同一真值跨仪器和曝光的观测属于同一组；
浮点真值不做近似舍入，只统一正负零。当前合同只允许一个共同来源上下文和波长介质。

重复观测身份另包含仪器域、曝光、噪声模式及含噪抽样的种子熵。
重复身份必须同时满足计数、sigma 和掩码与首条记录完全相等，否则导出报错。
它识别确定性重复，不是对观测相关性进行统计估计。

实际窄波段柱密度扫描的基准复用了曝光扫描的基准：

| 全局样本 | 首条样本 | 噪声模式 | 默认资格原因 |
|---:|---:|---|---|
| 18 | 12 | off | `noise_off_reference`，同时保留重复标记 |
| 19 | 13 | shot_read | `duplicate_observation` |

默认设置排除噪声关闭参考和确定性重复，要求至少 32 个可用特征像素。
判断顺序为上游失败、噪声关闭参考、重复观测、可用像素不足、可用；
“排除”只影响资格字段和显式视图，CSV、清单和 NPZ 仍保存所有行。
设置 `include_noise_off`、`exclude_exact_duplicates` 可以改变资格政策，但不改变原始光谱。

`check_group_partitions(records, assignments)` 检查未来显式分区表必须覆盖全部样本、
使用已知分区名，并且同一物理组不得跨 train/validation/test/development。
本步不自动分区；该接口不能保证分区具有足够参数覆盖，后者须由后续设计另行判断。

## 5. 失败保留与读取安全

只有终态任务可导出；queued/running 明确拒绝，不自动执行或恢复。
已完成任务中的失败工况／观测保留原状态、错误与槽位，并取消模型资格。
完整任务失败时，根据冻结请求及已绑定的基准真值恢复计划槽位和标签，
计数、sigma、CPU 期望为 NaN、掩码为 false，`planned_only=true`。
不把失败目录中的未核实部分产物当成完整结果。失败来源文件发生漂移同样阻止导出。

写入状态为 `writing → completed` 或 `writing → failed`。部分写入失败保存错误及已有产物，
不静默清理，也不允许覆盖；应使用新的输出目录处理后续修复。
公开写入接口和命令行均禁止输出与输入任务／源演示目录重叠。

`view()` 默认返回全部槽位的副本，`raw_counts` 保留原值；`spectra_counts` 仅在安全视图中
将不可用像素置零，同时返回 `feature_mask`。原 NPZ 不变。
`sigma_counts` 仍为原值，调用方必须使用掩码后再做带权计算。
`rate_counts_s` 只是安全计数除以实际曝光，不是背景扣除、峰值归一化或跨仪器响应校正。
不同仪器的数组不能直接拼成同一模型输入，旧单网格模型也不会被自动调用。

## 6. 可执行用法

在仓库根目录执行；示例输出目录必须不存在：

```powershell
.venv/Scripts/arspec simulate export-m1-instrument-dataset reports/my-native-dataset configs/datasets/ar_i_m1_instrument_development_v0.1.0.yaml
.venv/Scripts/arspec simulate validate-m1-instrument-dataset reports/my-native-dataset
```

读取实际保存数据：

```python
from arspectwin.datasets.m1_instrument import load_instrument_dataset

dataset = load_instrument_dataset("reports/m1_instrument_dataset_20261004_v0.1.0")
all_rows = dataset.view("narrow-8192")                     # (12, 8192)
model_rows = dataset.view("narrow-8192", eligible_only=True) # (5, 8192)
x = model_rows.spectra_counts
mask = model_rows.feature_mask
y = model_rows.targets_SI
exposure_s = model_rows.exposure_s
# 不直接拼接其他像素数的仪器域；后续特征适配应另建独立模块。
```

加载会只读复核状态、来源、输出哈希和配置到数组／CSV／说明的精确投影。
浮点数组要求相同 dtype、形状和数值，NaN 位置相同；没有容许误差或新后端计算。
这种核对证明文件投影一致，不证明源模型的实验精度。

## 7. 已执行检查与来源边界

86 项定向测试通过，其中 25 项为新数据合同测试、61 项为仪器、扫描、既有数据集和任务相关测试。
覆盖不同网格、SI 转换、精确分组、重复、掩码／负观测、失败任务、写入失败、来源漂移、
篡改后重哈希、一次性写入、目录重叠、未来分区泄漏及 CLI。
测试中的软件夹具不作为原子或标定数据。定向 Ruff 与新模块 Mypy 通过。

实际导出命令、CLI 只读复核、Python 加载与两类视图均已执行；得到上表形状和 18→12、19→13
的重复关系。导出记录新增正演、噪声抽样和拟合均为 0。本步没有整仓库重跑、训练新模型或发布新版安装包。

清单继承 NIST ASD 5.12，访问日期 2026-09-11，来源 ID `nist-asd-5.12-Ar-I-2026-09-11`，
内容哈希 `sha256:a98efe5112c01c55deb85c2e3583f5e0e8989b8233f5276480338e49d0c03cb5`。
原始 `license_status=unknown` 和 `provisional_machine_parsed_pending_human_review` 均原样保留。
`verified_file_bound` 表示已核对文件绑定，不表示原子选线人工复核、许可审查或实验标定完成。
没有引入新的外部物理数据。

## 8. 总体进度与下一步

```mermaid
flowchart LR
  A[CPU 正演与通用仪器<br/>已有] --> B[工作台与持久任务<br/>已有]
  B --> C[多仪器扫描与窗口<br/>已完成]
  C --> D[原生网格数据合同<br/>本步已完成]
  D --> E[数据集浏览与下载<br/>下一步]
  E --> F[参数覆盖扩充与分组设计<br/>后续]
  F --> G[跨仪器特征适配与基线<br/>后续]
```

当前已经接通“模拟执行 → 保存结果 → 扫描分析 → 数据集读取”，
本步完成的是平台的数据层，不以接口完成替代参数覆盖、物理审核或跨仪器泛化。
下一步将新数据集接入独立的只读浏览／下载入口，按仪器显示样本、真值、曝光和资格原因，
继续保留旧模型隔离；之后再设计覆盖更充分的工况，不重复生成这四个保存扫描。
