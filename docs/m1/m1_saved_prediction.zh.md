# M1 保存模型批量预测接口

## 目的与本步成果

此前的训练程序已能保存模型和预测，但调用方式分别依附于像素基线、低维摘要、
支线消融三个流程。本步将它们接入同一个推理接口：给定光谱计数、有效像素掩码、
曝光和仪器身份，输出六个参数及逐条质量标记，不必提供待预测光谱的真值标签。

新增 `src/arspectwin/learn/saved_prediction.py`、两个 CLI 命令和配置文件。
没有改动旧物理计算、特征提取或模型实现，没有重新训练、生成光谱或抽取噪声。
新增接口是软件调用能力，不是新物理过程，也不意味着诊断精度提高。

```mermaid
flowchart TD
    I[光谱计数 + 掩码 + 曝光 + 波长轴] --> C{全局数据合同}
    M[保存模型与来源哈希] --> C
    C -->|不匹配| X[明确报错，不插值或猜测单位]
    C -->|匹配| Q[逐行质量检查]
    Q -->|失败或排除| F[保留原行，参数为 NaN，写明状态]
    Q -->|可计算| P[像素模型]
    Q -->|可计算| S[40 个谱线摘要模型]
    Q -->|可计算| B[支线消融模型，默认联合组]
    P --> O[六个 SI 参数 + 告警]
    S --> O
    B --> O
    F --> R[NPZ + CSV + 中英文 MD 与 HTML]
    O --> R
```

## 实际运行结果

2026-10-01 运行配置 `configs/learn/ar_i_m1_saved_prediction_v0.1.0.yaml`。
输入为已有联合数据集，共 132 行、804 个选定像素，来源是 33 个物理工况；
每工况包含一条理想参考和三条含噪观测。

| 保存模型 | 普通预测 | 带告警预测 | 排除参考 | 预测失败 / 非物理解 |
|---|---:|---:|---:|---:|
| pixel_ridge | 91 | 8 | 33 | 0 / 0 |
| summary_ridge | 82 | 17 | 33 | 0 / 0 |
| branch_ablation，branch_background 组 | 69 | 30 | 33 | 0 / 0 |

预测数组为 `132 × 3 × 6`。CSV 保留全部 396 个“输入行—模型”位置；排除与失败
位置的 NPZ 参数是 NaN，CSV 留空，绝不以零替代。理想参考的排除原因继承输入数据集，
并非本步新增失败。

| 告警类别 | 像素模型 | 摘要模型 | 支线联合模型 |
|---|---:|---:|---:|
| 曝光超出训练范围 | 3 | 3 | 3 |
| 预测参数至少一项超出训练范围 | 5 | 8 | 10 |
| 存在特征缺失，使用保存的训练均值填补 | 0 | 9 | 20 |

这些数量按告警类别统计，同一行可有多个告警，不能相加当作失败数。
训练范围告警仅是范围检查，不是误差条、置信度或完整的域外检测；
某些域外光谱也可能得到域内参数，不能据此认定可靠。

实际运行内部记录耗时约 6.31 s，包含模型来源校验和推理，不含命令启动与随后只读重放；
它是本机此次运行记录，不是性能基准。三类模型全部 99 条预测与各自旧产物比较，
最大归一化差异分别为 `6.10e-15`、`1.86e-15`、`1.86e-15`，低于 `1e-10` 容差。
归一化尺度为各保存模型的训练目标标准差，无新的拟合。

## 快速运行与查看

在仓库根目录运行：

```powershell
.venv/Scripts/arspec simulate predict-m1-saved reports/pre_experiment_ar_i_m1_saved_prediction_v0.1.0 configs/learn/ar_i_m1_saved_prediction_v0.1.0.yaml
.venv/Scripts/arspec simulate validate-m1-saved-predictions reports/pre_experiment_ar_i_m1_saved_prediction_v0.1.0
```

第一条命令不会覆盖已有目录。复跑请指定新的输出目录；第二条是只读检查，不写新模型。
配置里的相对路径按配置文件目录解析。三类模型可单独选择，`model_id` 必须唯一。
支线模型可显式填写 `arm: base`、`branch` 或 `branch_background`；不填写则读取旧
消融清单的 `selected_arm`。当前默认联合组仅以验证集确定，其相对基础组的验证领先
约 0.000405，仍属暂定，不是稳定优越性的证据。

输出目录内容：

| 文件 | 用途 |
|---|---|
| `index.zh.html` / `index.en.html` | 无外部资源依赖的逐行预测表，可直接在浏览器打开 |
| `saved-predictions.zh.md` / `.en.md` | 简短统计报告 |
| `predictions.csv` | 每模型、每输入行、状态、告警和六参数，方便进一步分析 |
| `saved-predictions.npz` | SI 预测数组、请求掩码、曝光、原样本索引，无对象数组 |
| `saved-predictions.manifest.json` | 来源身份、模型顺序、选定消融组、逐行状态与输出哈希 |

文件中的模型顺序与 `model_order` 一致。数组 NaN 需结合状态解释，不代表零值测量。
此次清单 SHA-256 为 `7a180a6e2060a54cf88d04874eeb3adc8ef7b6751015f480c8a7d346bccaa57b`；
数组 SHA-256 为 `b2f507da8cd03632fe36c69bfb1cd4b325b40d316318ae57602eb6f9a29cd55b`。

## 六参数及单位

| 公共字段 | 含义 | SI 单位 |
|---|---|---|
| `excitation_temperature_K` | M1 上能级分布的有效激发温度，不是电子温度 | K |
| `total_upper_column_density_m2` | 所选上能级集合的总柱密度，不是总氩密度；历史名字中的 m2 表示倒面积 | m⁻² |
| `intrinsic_gaussian_sigma_m` | 本征高斯标准差，不是仪器 FWHM | m |
| `source_background_amplitude_W_m2_sr_m` | 光源背景的谱亮度幅度 | W m⁻² sr⁻¹ m⁻¹ |
| `response_tilt_fraction` | 模型定义的响应倾斜系数 | 1 |
| `background_slope_fraction` | 模型定义的光源背景斜率系数 | 1 |

支线模型仍使用已审核边界内的现有能量约定，响应／背景代理只是近似观测描述量。
本接口不把代理视作校准结果，也未改变空气／真空波长处理。

## 软件接口与后续数据适配

包 API 的三层职责如下：

1. `ModelReference` 描述模型身份、类型、保存目录以及可选消融组。
2. `load_saved_predictor` 校验保存模型、训练来源及旧预测重放，加载冻结参数、特征窗口
   和训练范围。为可追溯性，当前加载过程仍需要原始模型依赖包；不能只拷贝单个模型 NPZ。
3. `SpectrumBatch` 仅描述待预测观测，`predict` 不接收目标真值，不训练模型。

```python
from arspectwin.learn.saved_prediction import ModelReference, SpectrumBatch, load_saved_predictor

predictor = load_saved_predictor(ModelReference(
    model_id="summary", kind="summary_ridge", directory=saved_model_directory))
batch = SpectrumBatch(
    counts=counts,                         # N × P，像素积分计数，不是 counts/s
    usable_mask=usable_mask,               # 同形状，布尔类型
    exposure_s=exposure_s,                 # N，秒
    wavelength_m=wavelength_m,             # P，米
    wavelength_medium=wavelength_medium,   # 显式 air / vacuum
    count_definition="detector_integrated_counts",
    instrument_source_hash=verified_instrument_source_hash,
    sample_ids=sample_ids,                 # 可选、唯一字符串元组
    requested=requested,                  # 可选、N 个布尔值
    saturated_mask=saturated_mask,         # 可选、N × P 或 P
    bad_pixel_mask=bad_pixel_mask,         # 可选、N × P 或 P
)
result = predictor.predict(batch)
parameters_SI, quality_records = result.predictions_SI, result.records
```

示例变量由上游数据适配器提供，不是演示生成的物理数据。数据适配器负责实际仪器来源
与转换记录；不能把预测器的期望哈希照抄到未经匹配的新仪器数据上。代码检查的是声明
身份与合同的一致性，并不能仅凭哈希字符串证明新测量已正确校准。

目前接受精确一致的 804 像素选择轴，或精确一致的 8192 像素原生轴；后者按保存索引
取出 804 个像素，不插值、不重排、不猜测曝光或波长介质。换仪器、换分辨率、波长漂移、
已扣暗或已响应校正的计数，须先通过独立适配／重新匹配模型，不能直接当作同类输入。
若修改坏像素或饱和掩码，必须同时将对应 `usable_mask` 置为 False。

## 失败处理与检查边界

结构、类型、波长轴、计数定义和仪器身份不符属于全局合同错误，调用明确停止。
通过合同后逐行检查：请求排除、无效曝光、掩码冲突、有效像素不足、有效计数非有限值、
未屏蔽的饱和计数、摘要特征不足、数值失败及非有限预测。输入数组不被原地修改。
缺失但可填补的特征使用保存的训练均值，不用当前预测批次重新计算均值。

有限但违反现有 M1 正值／倾斜边界的预测保留原值并标 `predicted_nonphysical`，不裁剪。
该边界检查不等于完整物理验证。所有失败有显式状态，后续分析必须区分排除、失败、
非物理解及可计算但带告警的结果。

只读验证同时检查来源和输出哈希，并重新计算逐行参数、状态、合同、CSV、HTML、MD；
篡改预测后只更新哈希仍会被数值重放拒绝。这不是新的泛化实验。
先写测试再实现：本步新增 11 项测试，连同相关数据／学习测试共 45 项通过；
Ruff、单模块 Mypy、实际命令运行和只读验证通过，未执行全仓库测试。
仓库仍不分发第三方原子数据；现有原子来源的授权审核边界保持不变。

## 总体进度与下一步

主线现已贯通模拟正演、通用仪器观测、联合学习数据、三类保存模型和统一批量推理。
当前成果是可以运行、检查和查看结果的模拟域科研原型，不等同于正式发行或已完成
整个一年期研究计划。

下一步做统一演示入口，将既有模拟谱图、参数预测和质量报告接入同一页面，并提供
一键运行命令；不继续重复训练消融。此后再扩充独立工况，处理背景斜率和模型排名稳定性。
