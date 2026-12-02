# M1 智能反演数据集接口

## 本步完成什么

将已有新工况模拟谱整理成可直接由学习模型读取的数据包。每条记录包括计数谱、
计数不确定度、有效像素掩码、曝光时间、配置真值、来源状态和数值反演对照。
本步没有生成新谱、抽取新噪声、重新反演或训练模型。

实现位于 `src/arspectwin/datasets/m1_learning.py`，配置为
`configs/datasets/ar_i_m1_learning_dataset_v0.1.0.yaml`。
接口不依赖 PyTorch 或特定网络结构，后续可接入不同回归模型。

## 已导出的数据

输出目录：`reports/pre_experiment_ar_i_m1_learning_dataset_v0.1.0`。
中文入口为 `index.zh.html`，英文入口为 `index.en.html`。
全部 30 条原记录保存；默认模型视图使用其中 20 条含噪观测。
每条谱保留 804 个固定候选像素，其余完整探测器数据仍在上游结果包中。

| 分区 | 工况数 | 独立六参数组数 | 保存记录 | 模型可用记录 |
| --- | ---: | ---: | ---: | ---: |
| 训练 | 7 | 4 | 21 | 14 |
| 验证 | 1 | 1 | 3 | 2 |
| 测试 | 2 | 2 | 6 | 4 |

训练工况为参考、短曝光、长曝光、过曝、低温、低柱密度、高线宽；
验证工况为高柱密度；测试工况为高温和低线宽。
这是人工预先固定的接口划分，不是随机抽样得到的独立同分布基准。
部分留出工况超过训练分区对应参数的范围，应视为有限工况外推检查。

## 如何避免数据泄漏

参考、短曝光、长曝光与过曝使用相同六参数真值。若仅按工况名称随机划分，
这些谱可能同时进入训练与测试，造成已有源端谱的曝光变体被误认为未知谱。
接口将六参数向量规范化后计算组哈希，要求同组的所有曝光和噪声重复留在同一分区。
不同参数值不进行四舍五入合并；配置必须完整覆盖工况，不能重复或遗漏。
当前接口绑定同一个仪器系列，不提供跨仪器泛化结论。

默认 `include_noise_off: false`：10 条关闭噪声的理想线性参考保留在原数组和索引中，
但不进入模型视图。该开关可开启以检查接口或做明确标注的消融；
噪声关闭参考不是量化后的真实探测器观测。
没有计算任何归一化统计量。后续若标准化输入或标签，只能在训练分区拟合，
然后固定应用于验证和测试，不能用全数据均值与方差。

## 字段和单位

`targets_SI` 的六列顺序固定如下。

| 字段 | 单位 | 含义 |
| --- | --- | --- |
| `excitation_temperature_K` | K | M1 布居模型的激发温度，不是电子温度 |
| `total_upper_column_density_m2` | m⁻² | 所选上能级集合的总柱密度，不是电子密度 |
| `intrinsic_gaussian_sigma_m` | m | 本征高斯标准差，不是 FWHM |
| `source_background_amplitude_W_m2_sr_m` | W m⁻² sr⁻¹ m⁻¹ | 源端背景谱辐亮度幅度 |
| `response_tilt_fraction` | 1 | 模拟相对响应倾斜 |
| `background_slope_fraction` | 1 | 模拟背景斜率 |

上游温度参数以 eV 表示；导出时使用 `T_exc_K = T_exc_eV × e / k_B` 转为 K。
转换常数及 SciPy 版本记录在清单中，上游原向量另存为 `source_truth_physical`。
标签仅来自配置模拟真值。两组数值反演估计单独保存在
`baseline_estimates_SI`，形状为 `(30, 2, 6)`，组别顺序为
`no_prior`、`weak_response_prior`，不能将它们替换为训练标签。

输入计数为 `spectra_counts`，不确定度为 `sigma_counts`，曝光为 `exposure_s`，
波长为 `feature_wavelength_m`。数据文件保留掩码位置的原计数；
模型视图将这些位置填零，同时返回 `feature_mask`。
填零不是有效观测，模型必须使用掩码通道或明确的掩码处理。
`sigma_counts` 仍保留原值，计算加权损失时只能使用有效位置，不能让 NaN 参与运算。
输入模型时应同时提供曝光，否则计数幅度变化可能被误认为柱密度变化。

## 饱和、失败与状态

有效掩码沿用上游 QC，并要求计数有限、sigma 有限且大于零。
坏像素和饱和像素不得作为有效特征。过曝工况的两条含噪谱各排除一个像素，
保留 803 个有效位置，仍可进入训练视图；其他可用谱各为 804 个。
上游 QC 包含模拟期望超过满阱的标志，不能将此视为已验证的实测 QC 方法。

所有记录均保存，不论是否能参与模型。
索引同时记录 `sample_status`、`case_status`、`eligibility_reason` 和每组 `baseline_status`。
源模拟失败或有效像素不足时保留原数组与状态，模型视图明确排除；
数值反演失败只使对照估计缺失，不应删除本来可用的观测和真值标签。
当前实际导出没有源模拟失败；失败保留行为已由软件夹具测试执行检查。

## 调用

```powershell
.venv\Scripts\arspec simulate build-m1-learning-dataset reports\pre_experiment_ar_i_m1_learning_dataset_v0.1.0 configs\datasets\ar_i_m1_learning_dataset_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-learning-dataset reports\pre_experiment_ar_i_m1_learning_dataset_v0.1.0
```

输出目录已存在时拒绝覆盖。校验只读检查来源与输出哈希、单位、掩码、标签与分组，
并与上游数组重新组装的结果比较，不运行优化或抽样。

```python
from arspectwin.datasets.m1_learning import load_m1_learning_dataset

dataset = load_m1_learning_dataset(
    "reports/pre_experiment_ar_i_m1_learning_dataset_v0.1.0"
)
train = dataset.view("train")
validation = dataset.view("validation")
test = dataset.view("test")

assert train.spectra_counts.shape == (14, 804)
assert validation.targets_SI.shape == (2, 6)
assert test.targets_SI.shape == (4, 6)
# spectra_counts、feature_mask、exposure_s 是输入；targets_SI 是标签。
# raw_spectra_counts 保留被掩码位置的原值，不直接作为有效观测。
```

数据包包含 NPZ、全部记录的 CSV、来源及输出哈希清单、独立中英文摘要和离线页面。
沿用 NIST ASD 5.12 原子快照的版本、访问日期、内容哈希及待人工评审标志。
来源权利状态仍为 `unknown`；本机派生数组不进入发行包。

## 本步检查与后续

已执行本接口 7 项测试；连同工况生成、反演和模拟演示，定向测试共 29 项通过。
Ruff 和本模块 Mypy 检查通过，实际导出与读取通过，未重跑整个仓库测试。

目前只在激发温度、柱密度和本征线宽方向改变真值。
背景幅度、响应倾斜和背景斜率三列在全部记录及训练分区中恒定；
数据清单明确列出这些目标。仅靠这批数据不能学习它们的变化，也不能给出可信的六参数泛化精度。
总体进度：M1 正演、含噪观测、数值反演、展示和学习数据接口已贯通；学习模型尚未训练。
下一步扩展六参数联合采样域及噪声重复，继续用同样的真值、掩码和分组接口，
再建立首个学习基线，与数值反演作同数据、同掩码对照。
