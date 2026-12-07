# M1 四组保存分析的统一导出与横向对照

更新日期：2026-10-05。对应 [English version](m1_saved_analysis_export.en.md)。

## 1. 本步完成了什么

第 105 步把四个验证组的保存结果接成一个可复用的数据接口。原有光谱、拟合、导数和
有限路径不重算；本步读取已有原生数组，整理参数和状态，并用简单算术计算端点残差。
这不是新增物理模型或重新评价反演准确率。

实际产物在 [统一导出目录](../../reports/m1_saved_analysis_export_20261005_v0.1.0)。
执行与一次保存结果核查均完成，合计 14.7054 s；这是执行耗时，不包含编码和文档时间。
绑定 663 项来源，原报告和源代码保持不变。

| 产物 | 实际数量 | 作用 |
|---|---:|---|
| 拟合概要 | 24 行 | 四组×三仪器×两种拟合臂 |
| SI 参数 | 144 行 | 每个拟合六个参数，含固定参数和原边界 |
| 原生像素残差 | 114,688 行 | 保留全像素轴、计数、sigma、掩码和曝光 |
| 掩码内残差 | 81,920 行 | 两臂分别记录原拟合像素，不当作新增观测 |
| 有限路径 | 216 行 | 全部声明点、越界、基线和非线性状态 |
| 二进制数组 | 一个 NPZ | 完整原生数组，供程序读取 |

24 个残差组来自 12 个不同的原生观测：同一组、同一仪器的联合与固定臂使用同一观测，
只是预测不同。CSV 的行数不是独立实验样本数。144 个参数记录包含 120 个自由参数槽和
24 个固定形状参数槽，也不是 144 次独立拟合。

```mermaid
flowchart TB
    Q[四组只读登记<br/>物理组／划分／拟合臂] --> H[来源哈希与库存核对]
    P[保存路径数组<br/>原生像素／sigma／端点预测] --> H
    O[保存观测与任务协议<br/>曝光／边界／掩码] --> H
    H --> J[稳定 slot_id 关联<br/>不插值／不重加权／不读真值]
    J --> F[fits.csv<br/>拟合与灵敏度状态]
    J --> S[parameters-SI.csv<br/>六参数／单位／自由与固定]
    J --> R[native-residuals.csv + NPZ<br/>预测－观测／原掩码加权]
    J --> W[paths.csv<br/>有限变化与受限状态]
    F --> D[字段字典／中英报告／对照图]
    S --> D
    R --> D
    W --> D
```

## 2. 输入与软件接口

输入是第 104 步的 [四组登记](../../reports/m1_validation_followup_20261005_v0.1.0/registration/analysis-queue.manifest.json)。
它登记的四个保存路径分别来自旧两组分析、第 103 步新原生批次和第 104 步独立批次。
导出只接受完成的 `saved_paths` 库存，明确要求 validation 划分、四组和 24 个拟合槽。
不把 train、test 或同一物理组的重复分析混入本次横向对照。

实现为独立的 [包模块](../../src/arspectwin/datasets/m1_saved_analysis_export.py)、
[命令入口](../../workflows/export_saved_analysis.py)及
[声明配置](../../configs/datasets/ar_i_m1_saved_analysis_export_v0.1.0.yaml)。
没有修改冻结的正演、优化、导数、SVD 或旧报告实现。

三个包 API：

- `prepare_saved_export(config_path)`：核对来源、声明数量、组身份、划分、记录顺序、单位和任务绑定。
- `export_saved_analysis(config_path, directory)`：导出到新目录，不覆盖、不自动重试。
- `verify_saved_export(directory)`：只做保存文件哈希、库存及残差算术核查，不构建后端。

所有原生数组通过显式字段读取。路径包只读取端点预测、原观测、sigma、掩码、像素轴和
候选参数；观测包只读取轴、计数、sigma、可用掩码与曝光。不读取 `targets_SI`、
`source_truth_physical` 或 `cpu_expected_counts`。整个 NPZ 文件的来源哈希检查不等于读取
其中的真值数组。

## 3. 字段组织与单位

四类 CSV 由稳定的 `slot_id` 关联，身份由物理组、组别名、划分、仪器和拟合臂共同编码。
另保存 `observation_id`，用来识别两臂共享观测。NPZ 的 `slot0000_…` 等前缀由
`fits.csv` 的 `array_prefix` 指向，不依靠文件排列猜测对应关系。

```mermaid
erDiagram
    FIT ||--|{ PARAMETER : "slot_id / parameter_index"
    FIT ||--|{ NATIVE_PIXEL : "slot_id / pixel_index"
    FIT ||--|{ PATH_POINT : "slot_id / point_index"
    FIT {
        string slot_id
        string source_physical_group
        string observation_id
        string profile_id
        string arm
        string fit_status
    }
    PARAMETER {
        string parameter_name
        string unit_SI
        float estimated_value_SI
        boolean is_free
    }
    NATIVE_PIXEL {
        float pixel_center_m
        float exposure_s
        boolean fit_mask
        float weighted_residual
    }
    PATH_POINT {
        float support_step
        string point_status
        string linearity_status
    }
```

| 参数 | SI 单位 | 语义 |
|---|---|---|
| `excitation_temperature_K` | K | 激发温度，不是电子温度 |
| `total_upper_column_density_m2` | m⁻² | 有效上能级柱密度，不是电子密度 |
| `intrinsic_gaussian_sigma_m` | m | 本征高斯标准差，不是 FWHM |
| `source_background_amplitude_W_m2_sr_m` | W·m⁻²·sr⁻¹·m⁻¹ | 源连续背景谱辐亮度幅度 |
| `response_tilt_fraction` | 1 | 响应倾斜参数 |
| `background_slope_fraction` | 1 | 源背景斜率参数 |

两个旧参数名中的 `m2` 是历史拼写，不能按字面解释为平方米。本接口保留原名称以兼容
冻结结果，并用每行 `unit_SI` 和字段字典消除歧义。后续程序必须读单位，不能猜单位。
联合臂自由六参数；固定臂只自由前四参数，后两参数也导出，`is_free=False`。

缺失值在 CSV 中为空，在 NPZ 中为 NaN。失败拟合不会产生虚构参数或残差；对应槽及
错误状态仍保留。已有目录拒绝重写；输出阶段出错则保留部分文件与 `failed` 状态。
来源漂移、数组错配或单位错配在输出目录创建前阻断，不通过删行“修复”。

## 4. 残差的定义和比较范围

每个原生像素的原始残差为：

$$r_i = \widehat{y}_i-y_i.$$

只有原拟合掩码内的像素计算加权残差：

$$z_i = r_i/\sigma_i,\qquad
\chi^2 = \sum_{i\in M}z_i^2,\qquad
\mathrm{RMS}_z = \sqrt{\chi^2/|M|}.$$

掩码外 `weighted_residual` 为缺失值，不能填零。全像素的轴、观测、sigma、预测与原始
残差仍保存。端点目标与原拟合目标按 `rtol=1e-10, atol=1e-9` 核对；这是保存数组的
算术容差，不是新物理模型精度声明。

sampling-4096 和 resolution-2048 分别有 4096、2048 个原生像素，但拟合窗口只使用
1365、683 个；narrow-8192 使用 8192 个。没有插值成相同网格，也没有重新估计噪声。
每组自己的曝光和固定 sigma 原样保留。RMS 接近 1 只表示保存权重下残差尺度接近 sigma，
不是 reduced χ²、参数误差或模型已包含全部物理机制的证明。

## 5. 四组实际横向结果

| 验证组 | 曝光 / s | converged / boundary | 非零可行 / 基线 / 越界 | 非零点 5% 内 / 外 | 最大线性误差 |
|---|---:|---:|---:|---:|---:|
| validation-421acbf4 | 0.0732683 | 5 / 1 | 41 / 6 / 7 | 32 / 9 | 11.8897% |
| validation-dd5ce2d4 | 0.140221 | 3 / 3 | 31 / 6 / 17 | 27 / 4 | 6.5160% |
| validation-2a33355e | 0.156862 | 3 / 3 | 33 / 6 / 15 | 28 / 5 | 7.1937% |
| validation-independent-104 | 0.146408 | 6 / 0 | 48 / 6 / 0 | 36 / 12 | 13.0721% |

合计 17 个普通收敛、7 个触边拟合；路径为 153 个非零计算点、24 个基线和 39 个越界点。
153 个非零点中 123 个在原 5% 门槛内、30 个超限。39 个不可行点的线性状态显式导出为
`unavailable`，24 个基线为 `not_assessed`，都不是“误差为零”。

![四组原生端点残差 RMS 对照](../../reports/m1_saved_analysis_export_20261005_v0.1.0/four-group-residual-rms.png)

图中蓝圆是联合臂，紫三角是固定臂，橙圈表示触边，四个面板共用纵轴。虚线 1 是尺度
参照，不是本步新增的验收阈值。不同组不是相同参数真值，所以不能把这些数值排成
准确率榜单。

横向整理得到两个直接观察：

1. 第二组固定形状臂在三台仪器上都触及激发温度上界；第三组还存在温度上界和源背景
   幅度下界受限。原结果中这些限制并未因残差 RMS 接近 1 而消失。
2. 第四组六臂全部普通收敛、全部路径可行，但有 12 个非零路径点超出线性近似门槛。
   因此“拟合收敛”“参数在边界内”和“有限扰动可用线性近似”必须分开记录。

这些是保存结果的现象，不据此修改参数范围、形状固定值、步长、门槛或优化起点。
路径沿保存支持坐标的最弱方向，不重新优化；不是 profile likelihood 或置信区间。

## 6. 已执行的检查与审计边界

本步采用测试先行：新模块尚不存在时观察到 ImportError；实现后 14 个新导出契约与
43 个原队列／原生分析回归测试合计 **57 项通过，9.15 s**。新三文件 Ruff、两个新源文件
严格 Mypy 通过。不声称全仓库测试通过。

实际执行守卫拦截了 17 个已加载科学函数别名，包含先前漏掉的 `task._build_backend`，
另禁止后端预测、SVD 和优化器入口；导出阶段 312 次 NPZ 字段读取，保存核查阶段 192 次。
两阶段禁止科学调用和禁止真值数组访问计数均为零；新增 CPU、优化、噪声与分析预测均为零。
[实际执行与核查凭据](../../reports/m1_saved_analysis_export_evidence_20261005_v0.1.0/execution-and-verification-receipt.json)。

这是本次只读导出的审计证据，不是补测第 104 步的构建次数。旧运行的缓存别名覆盖限制
继续保留，原凭据不改，也没有为它重新拟合。新对照图已做视觉检查。

## 7. 使用方式及下一步

```powershell
# 为新的保存输入生成新导出目录；下方实际目录已完成，不能重复 export。
.venv/Scripts/python -X utf8 -m workflows.export_saved_analysis export configs/datasets/ar_i_m1_saved_analysis_export_v0.1.0.yaml reports/m1_saved_analysis_export_20261005_v0.1.0
# 已完成包只读核查：
.venv/Scripts/python -X utf8 -m workflows.export_saved_analysis verify reports/m1_saved_analysis_export_20261005_v0.1.0
```

可直接查看 [中文结果报告](../../reports/m1_saved_analysis_export_20261005_v0.1.0/saved-analysis-export.zh.md)
或 [English result report](../../reports/m1_saved_analysis_export_20261005_v0.1.0/saved-analysis-export.en.md)。
[参数 CSV](../../reports/m1_saved_analysis_export_20261005_v0.1.0/parameters-SI.csv)、
[像素残差 CSV](../../reports/m1_saved_analysis_export_20261005_v0.1.0/native-residuals.csv)、
[NPZ](../../reports/m1_saved_analysis_export_20261005_v0.1.0/native-residuals.npz)与
[字段字典](../../reports/m1_saved_analysis_export_20261005_v0.1.0/export-schema.json)均已生成。
残差 CSV 约 34 MB；批量程序优先读取约 4.1 MB 的压缩 NPZ。

本步把已有四组分析变成可关联、可程序调用的稳定产物；声明模拟工况逻辑并集仍为 29，
没有新增模拟组。下一步用独立冻结计划把第 101、104 步的新增模拟批次接入既有学习数据
接口，保留物理分组、train/validation/test 划分及固定参考重复关系。训练标签必须来自
有来源绑定的模拟真值，不使用本次拟合值冒充真值；模型训练和评价另行执行，test 不调参。
