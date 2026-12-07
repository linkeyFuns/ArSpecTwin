# 700–900 nm 窗口的 2.25 和 2.75 eV 留出检索

复用两处已正演的温度点和 29 条跃迁的辐亮度。两处算例的电子密度为 10¹⁶ m⁻³，1s4 与 1s2 的逃逸因子分别为 0.01 和 0.1。先用原 8192 像素响应基底重建四组保存计数，再用已保存的 700–900 nm 响应基底投影到 2048 像素。曝光为 0.1 s，使用期望线性计数。查询在各自的截面阈值政策内对比 540 个候选，候选温度为 1、2、3、4、5 eV。评分沿用两线增补研究的五套掩码、观测计数权重和每个候选的非负亮度拟合。 [上轮 2.5 eV 对照](m2_window_line_additions_20261124.zh.md) · [English](m2_window_local_holdouts_20261128.en.md)

下表采用电子密度和两个逃逸因子均自由的分组。每格为首位温度和 1 eV 的名次。

| 掩码 | 像素数 | 2.25 eV，零起始 | 2.25 eV，截断表 | 2.75 eV，零起始 | 2.75 eV，截断表 |
|---|---:|---|---|---|---|
| 原两线 | 20 | 2 eV / 第 2 | 2 eV / 第 2 | 1 eV / 第 1 | 3 eV / 第 2 |
| 加入 810.3693 nm | 30 | 2 eV / 第 3 | 2 eV / 第 4 | 3 eV / 第 5 | 3 eV / 第 5 |
| 加入 842.4648 nm | 30 | 2 eV / 第 2 | 2 eV / 第 3 | 3 eV / 第 4 | 3 eV / 第 5 |
| 同时加入两线 | 40 | 2 eV / 第 3 | 2 eV / 第 4 | 3 eV / 第 5 | 3 eV / 第 5 |
| 九线参考 | 90 | 2 eV / 第 3 | 2 eV / 第 3 | 3 eV / 第 4 | 3 eV / 第 4 |

加入 810.3693 nm 后，两个查询在两种政策和四种参数分组下都将最近库温度排在首位。只加入 842.4648 nm 也得到相同的首位温度。首位一致仍可伴随很小的分差。以自由组为例，2.25 eV 截断表查询的 3 eV 与 2 eV 加权 SSE 差，原两线为 3.319，加入 810.3693 nm 后为 0.597，九线下为 39.448。2.75 eV 的同一增补则把 3 eV 对 2 eV 的领先分差提高到 89.389 和 100.565，对应零起始与截断表。分差按各掩码参与评分的像素计算，比较不同掩码时同时考虑像素数变化。结果适用于当前无噪声查询、离散候选和仪器假设，噪声下的排序稳定性仍待测。

工作流执行 20 次候选库评分，保存 10,800 条候选分数和 400 条温度汇总。速率平均、布居求解、逐线响应传播和随机噪声抽样均为零次。原 8192 像素计数的最大相对 L2 误差为 2.685 × 10⁻¹⁶。独立计算核对了清单摘要、四个输出文件的哈希、窗口计数投影、全部候选拟合和温度汇总。

在项目根目录运行，输出路径使用新目录。

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_window_local_holdouts reports/m2_local_temperature_nodes_20261026_v0.1.1 reports/m2_window_line_additions_700_900_20261124_v0.1.0 reports/m2_holdout_window_700_900_20261124_v0.1.0 reports/m2_window_library_700_900_20261124_v0.1.0 reports/m2_window_local_holdouts_700_900_NEW
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_multiexposure_library.py tests/test_line_response_library.py tests/test_m2_window_library.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
& .\.venv-engineering-20261023\Scripts\ruff.exe check workflows/compare_m2_window_local_holdouts.py
& .\.venv-engineering-20261023\Scripts\ruff.exe format --check workflows/compare_m2_window_local_holdouts.py
```

9 项相关测试、Ruff 和格式检查通过。 [温度排序](../../reports/m2_window_local_holdouts_700_900_20261128_v0.1.0/temperature-rankings.csv) · [候选分数](../../reports/m2_window_local_holdouts_700_900_20261128_v0.1.0/candidate-scores.csv) · [原计数重建](../../reports/m2_window_local_holdouts_700_900_20261128_v0.1.0/native-validation.csv) · [运行清单](../../reports/m2_window_local_holdouts_700_900_20261128_v0.1.0/manifest.json)
