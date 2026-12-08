# M1 跨仪器共同波段特征与协方差接口

本步把上一批三种仪器的原生观测转换为定义一致的波段向量。新增的是观测特征转换接口，
不是新的光谱正演或反演模型；没有增加工况、随机采样、拟合或训练，也不覆盖原始像素谱。

## 1. 在项目中的位置

```mermaid
flowchart LR
    A[共享物理工况 / 预冻结分组] --> B[三种仪器的保存原生像素计数]
    B --> C[共同 SI 波段边界 / 原像素重叠矩阵]
    C --> D[波段积分计数率]
    C --> E[掩码 / 实际支持区间 / 原生来源]
    C --> F[完整波段协方差]
    B --> G[只取完整像素的边界消融]
    D --> H[后续含仪器信息的分组基线]
    E --> H
    F --> H
    G --> I[边界选择影响对照]
```

相同维数并不代表不同仪器已变成同一仪器。响应、ILSF、像素采样和原始噪声仍然存在。
统一的是波段定义、单位、输出形状以及输入资格规则。

## 2. 数学定义与适用范围

原像素区间为 $P_p=[e_p,e_{p+1}]$ ，共同波段为 $B_j=[b_j,b_{j+1}]$ 。
原计数 $c_p$ 已经是像素内积分，不是波长点的谱密度。重叠投影为

\[
W_{jp}=\frac{|B_j\cap P_p|}{|P_p|},\qquad
y_j=\frac{1}{t}\sum_pW_{jp}c_p.
\]

`y_j` 的单位是 counts/s，表示该波段的积分计数率，不是 counts/(s·m) 或谱辐亮度。
完整像素权重为 1；不能再把原计数乘一次像素宽度，否则会重复积分。
边界像素的拆分假定像素内**计数密度恒定**。对恒定密度该方法精确；对像素内窄峰而言，
它是显式近似，不能从一个积分值恢复未知的像素内分布。

当不重叠波段覆盖同一截取区间时，投影后的波段总和守恒。总和守恒不证明每一个波段
都等于未知高分辨率真谱的精确积分，也不能恢复原仪器没有分辨出来的谱线。

协方差使用保存的像素标准差 `sigma_counts`，明确接受原像素条件独立假设：

\[
\operatorname{Cov}(y)=\frac{1}{t^2}W\operatorname{diag}(\sigma_p^2)W^\mathsf{T}.
\]

一个边界像素可能贡献给两个波段，所以非对角元素不能默认丢弃。
这里保存的是条件协方差：不包含响应标定、系统误差、原子数据误差或像素内恒定密度近似误差。
无噪声对照也沿用其保存的 sigma；该矩阵不是宣称无噪声曲线实际经历了随机采样。
若波段比原像素更窄，协方差可能奇异；接口不强制求逆，也不把细分后的波段称作新增独立信息。

## 3. 开关、消融与失败规则

| 设置／状态 | 行为 |
|---|---|
| `projection_mode: fractional_overlap` | 使用重叠比例，固定共同边界；记录实际贡献宽度和接触的原像素边界 |
| `projection_mode: whole_pixels` | 只保留完全位于请求波段内的像素；记录实际较窄支持区间，状态为 `ready_native_subset` |
| `write_whole_pixel_ablation: true` | 主模式为重叠投影时另存完整像素对照；不替换主输入 |
| 缺失／饱和像素 | 触及该像素的特征不可用，不按覆盖比例外推补齐 |
| 请求波段超出探测器 | `out_of_domain`，保留槽位和 NaN 特征 |
| 上游工况／采样失败 | `upstream_failed`，保留原真值、分组及失败关系 |
| 负的有效观测计数 | 原值保留，不裁为零 |

有效特征要求所有贡献像素均可用，且请求区间在探测器范围内。
无效特征及相关协方差行／列保存为 NaN。`partial_rate_counts_s` 和
`partial_covariance_counts2_s2` 是剩余可用像素的诊断量，不能当作补全特征进入模型。
`eligible_for_model` 还需满足原生数据集资格：无噪声对照、重复观测和原来的失败记录不因转换而
自动取得资格。全部 30 条原观测保留，不删除不合格行。

原导出的 `split=development` 不变；`frozen_split` 单独继承上一批的训练／验证／测试预划分。
物理组、配置真值、曝光和仪器身份逐行保持，仍为 `evaluation_ready=false`。

## 4. 软件模块与使用

- `src/arspectwin/learn/common_bands.py`：独立数值核心，不依赖原子数据库或 M1 求解器。
- `src/arspectwin/datasets/m1_common_bands.py`：从保存的共享计划构建、导出、加载和重放特征。
- `configs/datasets/ar_i_m1_common_bands_v0.1.0.yaml`：固定 650–950 nm 的 30 个不重叠 10 nm 波段。
- `workflows/report_common_band_features.py`：读取保存特征和原生数组，生成图表与证据清单。

```python
from arspectwin.learn.common_bands import make_band_geometry, extract_common_bands

# 边界用 m，曝光用 s；计数和 sigma 是像素积分量，mask 为 bool。
geometry = make_band_geometry(pixel_edges_m, common_band_edges_m)
features = extract_common_bands(geometry, counts, sigma_counts, usable_mask, exposure_s)
# features.rate_counts_s / features.valid / features.covariance_counts2_s2
```

该核心可以被后续实验数据适配器调用；输入 sigma、掩码和像素条件独立性仍需由调用者负责。
当前文件导出入口限定为已保存、来源绑定的共享模拟计划。

```powershell
.venv/Scripts/arspec simulate export-m1-common-bands reports/m1_common_band_dataset_20261004_v0.1.0 configs/datasets/ar_i_m1_common_bands_v0.1.0.yaml
.venv/Scripts/arspec simulate validate-m1-common-bands reports/m1_common_band_dataset_20261004_v0.1.0
.venv/Scripts/python workflows/report_common_band_features.py reports/m1_common_band_dataset_20261004_v0.1.0 reports/m1_common_band_features_20261004_v0.1.0
```

输出目录已存在时拒绝覆盖；再执行需换新目录。保存状态与部分产物，写入失败不删除现场。
重放检查从保存原生数据重新投影，按数组、类型、形状精确比较，不重算光谱或噪声。
`load_common_band_dataset(...).view()` 默认返回全槽位副本；`eligible_only=True` 显式选择模型资格行，
不会填零或修改底层数据。每种仪器还保存完整权重矩阵、实际支持区间和原生文件哈希。

## 5. 本次实际产物（2026-10-04）

特征矩阵为 `30×30`，条件协方差为 `30×30×30`；所有行有完整特征，15 条含噪声行保持资格。
物理组仍是 5 个，预划分仍是 3 个训练组、1 个验证组、1 个测试组；这不是新增 30 个物理工况。

| 仪器 | 行数／资格行 | 最大总计数守恒相对差 | 完整像素消融最大单波段相对差 | 最大非对角相关系数 |
|---|---:|---:|---:|---:|
| sampling-4096 | 10 / 5 | `5.66e-16` | 3.3209% | 0.007287 |
| resolution-2048 | 10 / 5 | `3.31e-16` | 13.0507% | 0.025250 |
| narrow-8192 | 10 / 5 | `2.08e-16` | 0.3912% | 0.001307 |

守恒对照独立计算原生像素在 650–950 nm 的截取总计数率，容差预设为 `1e-12`。
消融差统计的是五个保存期望工况中最大 `|完整像素−重叠投影|/|重叠投影|`，
原因是跨边界像素被舍弃、实际支持区间不同；不是实验标定误差或重叠投影的真谱误差估计。
相关系数统计全保存观测，图中只显示参考工况，并隐去单位对角线。

![保存的共同波段期望特征](../../reports/m1_common_band_features_20261004_v0.1.0/common-band-features.png)

![边界处理消融，各面板纵轴尺度不同](../../reports/m1_common_band_features_20261004_v0.1.0/boundary-ablation.png)

![共享像素产生的非对角相关](../../reports/m1_common_band_features_20261004_v0.1.0/band-correlation.png)

三种仪器的响应、ILSF 和采样仍不同。特别是旧响应倾斜 API 把系数定义在各仪器自己的
响应曲线端点，窄波段和全波段的同一系数并不产生同一绝对波长斜率。
接口保留这种定义与来源，不事后改变正演结果，不把跨仪器差异强行归一化掉。
10 nm 汇总也会丢失局部线形信息，不能预设它足以单独反演本征线宽等全部六参数。

特征导出绑定 92 个去重输入文件，图表报告绑定 102 个，绘图前后哈希一致。
特征清单 SHA-256：`ef84d6e5635387d7feff953ff4e348ce27758dc96dc3790accccfba439292ca1`。
[产物说明与数组](../../reports/m1_common_band_dataset_20261004_v0.1.0/common-bands.zh.md) ·
[图表证据清单](../../reports/m1_common_band_features_20261004_v0.1.0/common-band-report.manifest.json)。

39 项不同的定向测试通过：16 项数值解析测试、10 项导出／图表测试、13 项共享设计回归。
包括恒定密度跨网格积分、协方差守恒、负计数、无效支持、失败任务、原标签与分组继承、
配置／来源／数组漂移（含重新计算哈希的篡改）、覆盖拒绝和写入失败保全。
Ruff 检查通过；两个新模块与工作流以 `MYPYPATH=src` 完成严格 Mypy 检查。
软件夹具和解析密度不是原子或实验数据；未宣称整仓测试、实验精度或发布包已完成。

## 6. 总体进度与下一步

多仪器模拟已具备共享工况、原生数据集和共同波段输入，宽波段特征的边界与不确定度处理
也已落实。下一步扩大独立联合工况覆盖，并接入带仪器元数据的分组基线；六参数评价需
同时考虑局部原生线形特征，不将宽波段汇总的数值守恒当作参数可辨识性的证明。
