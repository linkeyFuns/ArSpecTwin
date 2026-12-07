# 700–900 nm 留出查询的谱线增补对照

[English](m2_window_line_additions_20261124.en.md) · [两线与九线对照](m2_window_nine_line_mean_20261124.zh.md)

以 750.3869 nm 和 811.5311 nm 的两线评分为基线，分别加入 810.3693 nm、842.4648 nm，再加入两者。三组沿用保存的 2.5 eV、0.1 s 无噪声查询和两个政策各自的 540 个候选。每个区间沿用原 ±0.5 nm 和最近谱线分配规则。每个模板在所选像素上重新拟合一个非负源亮度比例。两线和九线分数直接读取保存结果。

| 评分区间 | 像素数 | 零起点自由组首位 | 截断表自由组首位 | 两政策下 1 eV 的温度名次 |
|---|---:|---:|---:|---|
| 原两线 | 20 | 1 eV | 1 eV | 1、1 |
| 原两线 + 810.3693 nm | 30 | 3 eV | 3 eV | 4、5 |
| 原两线 + 842.4648 nm | 30 | 2 eV | 3 eV | 3、4 |
| 原两线 + 两条新增线 | 40 | 3 eV | 3 eV | 4、5 |
| 九线参考 | 90 | 3 eV | 3 eV | 3、3 |

单独加入 810.3693 nm 时，固定密度和逃逸因子、只放开密度、只放开逃逸因子、同时放开两者，四种候选范围在两种政策下都由 3 eV 排首位。自由组的 2 eV 次席与 3 eV 首位的加权 SSE 分差分别为 8.73 和 24.94。单独加入 842.4648 nm 也让 1 eV 失去首位。零起点政策下，只放开逃逸因子或同时放开两者时，2 eV 排首位。两条一起加入也由 3 eV 排首位。

比较限于同一个 2.5 eV 留出算例、已选的两条新增线和当前离散候选。2.5 eV 未入库。评分由各组掩码内的期望计数和亮度拟合决定。这里的分差可以描述当前候选排序，不能用来估计实测识别率，也不能据此认定三线组合最优。

新拟合 3240 次，复用两线和九线的 2160 条分数。结果保存五套掩码、5400 条候选分数及 200 条温度汇总。独立回读核对三个新掩码及全部新拟合，两政策分别使用 20、30、30、40、90 个像素。6 项针对性测试、Ruff 与格式检查通过。本轮新增速率平均、布居求解、光谱传播和噪声均为 0。

从项目根目录运行，使用新输出目录。

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_window_line_additions reports/m2_window_nine_line_mean_700_900_20261124_v0.1.1 reports/m2_holdout_window_700_900_20261124_v0.1.0 reports/m2_window_library_700_900_20261124_v0.1.0 reports/m2_window_line_additions_700_900_NEW
```

[温度汇总](../../reports/m2_window_line_additions_700_900_20261124_v0.1.0/temperature-rankings.csv) · [候选分数](../../reports/m2_window_line_additions_700_900_20261124_v0.1.0/candidate-scores.csv) · [评分掩码](../../reports/m2_window_line_additions_700_900_20261124_v0.1.0/aperture-masks.npz) · [运行清单](../../reports/m2_window_line_additions_700_900_20261124_v0.1.0/manifest.json)
