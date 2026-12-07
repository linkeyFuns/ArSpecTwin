# 700–900 nm 窗口的 2／3 eV 分差来源

以 2.25 和 2.75 eV 的保存期望计数为查询。对每处温度、两种截面阈值处理和五个谱线窗口组合，从电子密度与两个逃逸因子均可变化的分组读取 2 和 3 eV 已选候选及其亮度系数。用原有的观测方差和可用像素规则重建加权残差平方和。以 3 eV 的分数减去 2 eV 的分数，正值表示该窗口中的计数更贴近 2 eV 候选。 [前一阶段留出检索](m2_window_local_holdouts_20261128.zh.md) · [English](m2_window_local_gap_20261128.en.md)

## 2.25 eV 截断表算例

| 掩码 | 原两条谱线窗口贡献 | 其余窗口合计贡献 | 3 eV 分数 − 2 eV 分数 |
|---|---:|---:|---:|
| 原两线 | +3.319 | 0 | +3.319 |
| 加入 810.3693 nm | +1.223 | −0.626 | +0.597 |
| 加入 842.4648 nm | +1.379 | +0.056 | +1.435 |
| 同时加入两线 | +1.248 | −0.516 | +0.732 |
| 九线参考 | +23.748 | +15.700 | +39.448 |

三线组合中的 750.3869、811.5311 和 810.3693 nm 窗口分别贡献 +1.239、−0.016、−0.626。与原两线相比，原有窗口的合计贡献下降了 2.095，同时新增窗口贡献 −0.626。两次检索中 2 eV 的最佳候选由 `sample-662` 换成 `sample-749`，3 eV 的候选仍为 `sample-786`，其亮度系数由 0.93484 变为 0.94072。

九线参考中，同一个 810.3693 nm 窗口贡献 +4.896。此时 3 eV 候选为 `sample-819`，最大窗口贡献来自 811.5311 nm（+20.542）。每个窗口的贡献依赖该组合选出的候选及其亮度。窗口按保存的像素归属统计，像素中的期望信号包含所有跃迁在该像素的响应。该诊断给出这对候选的确定性分差，噪声下的结果仍待测。

## 复现与验证

在项目根目录运行，输出路径使用新目录。

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.attribute_m2_window_local_gap reports/m2_window_local_holdouts_700_900_20261128_v0.1.0 reports/m2_window_line_additions_700_900_20261124_v0.1.0 reports/m2_holdout_window_700_900_20261124_v0.1.0 reports/m2_window_library_700_900_20261124_v0.1.0 reports/m2_window_local_gap_700_900_NEW
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_multiexposure_library.py tests/test_m2_window_library.py tests/test_feature_window_attribution.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
& .\.venv-engineering-20261023\Scripts\ruff.exe check workflows/attribute_m2_window_local_gap.py
& .\.venv-engineering-20261023\Scripts\ruff.exe format --check workflows/attribute_m2_window_local_gap.py
```

输出含 20 个温度对和 84 条窗口贡献。独立逐像素计算核对了全部窗口贡献、两个 CSV 的哈希和清单摘要，重建的总分差与保存分差最大绝对偏差为 4.27 × 10⁻¹⁴。已有输出目录的重跑正确拒绝。17 项相关测试、Ruff 和格式检查通过。本轮新增候选拟合、速率平均、布居求解、逐线传播和随机抽样均为零次。 [温度对汇总](../../reports/m2_window_local_gap_700_900_20261128_v0.1.0/temperature-pair-summary.csv) · [窗口贡献](../../reports/m2_window_local_gap_700_900_20261128_v0.1.0/aperture-contributions.csv) · [运行清单](../../reports/m2_window_local_gap_700_900_20261128_v0.1.0/manifest.json)
