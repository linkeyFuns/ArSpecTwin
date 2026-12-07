# 非对齐像素的期望波段积分界接口

`arspectwin.instrument.band_bounds.expected_band_integral_bounds` 接收像素边界（nm）、期望总计数、已知期望背景（每像素常数或数组）、波段上下限；调用者必须显式传入 `assume_nonnegative_net_density=True`，表示有依据认为连续的背景扣除后信号在每个相关像素内处处非负。仅有每个像素净积分非负**不能证明**这个连续条件。

接口不对边缘像素分摊：下界为完全落入波段的净像素和，上界为所有相交像素的净和，并返回两类像素数。输入需有限、边界严格递增、波段位于检测器内、期望及背景非负、净像素积分非负；不自动裁剪负数。该界是几何界，不是置信区间，也不能把混入的邻线或连续背景自动分离。未知背景、噪声扣除后为负的实测数据或饱和计数不应直接套用此解释。

```python
from arspectwin.instrument.band_bounds import expected_band_integral_bounds
result = expected_band_integral_bounds(
    [0, 1, 2, 3], [1.1, 2.2, 3.3], [0.1, 0.2, 0.3],
    band_min_nm=0.5, band_max_nm=2.5,
    assume_nonnegative_net_density=True,
)
# result.lower_counts == 2; result.upper_counts == 6
```

项目根目录相关测试5项通过（5.35秒），覆盖对齐/非对齐、逐像素背景、非负假设及非法输入；Ruff、新模块mypy通过。独立读取上一轮保存的两政策、两相位、两波段共8组，接口结果与历史数组计算逐值相同。本步不修改历史工作流或产物，无新平均、布居求解和光谱正演；尚未接入实测或平台界面。
