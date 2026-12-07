# M2 窗口正演到候选检索

将 `arspec simulate instrument-window` 生成的窗口目录直接交给 `workflows.retrieve_m2_instrument_window`。查询使用两种截面阈值处理分别保存的期望线性计数，含暗计数。每组查询只与本政策的候选比较。评分使用原有的观测计数权重、有效像素规则和非负亮度拟合。输出保存所有候选分数、每个温度的最优候选、实际使用的计数和掩码，以及来源与哈希清单。

检索器核验正演和库的来源绑定，从正演来源恢复仪器与光学设置，要求原子文件内容、光学条件、仪器和像素轴一致。库内模板是源计数率，使用查询文件登记的曝光换算为计数。自由变化的库参数包括电子密度和两个逃逸因子。 [窗口候选库与覆盖](m2_window_library_20261124.zh.md) · [English](m2_window_forward_retrieval_20261128.en.md)

| 选项 | 评分范围 |
|---|---|
| `--aperture two-line` | 原两线窗口均须完整覆盖。700–900 nm 使用 20 像素。 |
| `--aperture covered-lines` | 原十线定义内实际覆盖的窗口。700–900 nm 使用九线 90 像素，750–850 nm 使用覆盖子集的 89 像素。 |

## 4% 假想激发态壁面返回算例

以保存的 4% 算例布居生成 700–900 nm、2048 像素、0.1 s 的新期望计数。本次新增两次窗口光谱传播，复用布居和速率。检索阶段读取新文件，分别对两种政策下的 540 个候选评分。

| 截面阈值处理 | 温度排序（eV） | 首位加权 SSE | 2 eV 对首位的分差 |
|---|---|---:|---:|
| 零起始 | 3、2、4、1、5 | 4.3062 | 5.9146 |
| 截断表 | 3、2、1、4、5 | 4.8418 | 4.7286 |

查询算例电子温度为 2.5 eV。离散库中的 3 eV 候选给出最低分。这个结果量化了九线窗口内的谱形匹配，比较时各候选均可拟合整体亮度。数据来源审查状态为 `unreviewed`，该次计算采用确定性期望计数。

## 复现与验证

在项目根目录运行，并为两个阶段指定新目录。保留已有正演时可从第二条命令开始。

```powershell
& .\.venv-engineering-20261023\Scripts\arspec.exe simulate instrument-window reports/m2_return_self_describing_4pct_20261119_v0.1.0 reports/m2_instrument_window_4pct_700_900_NEW --min-nm 700 --max-nm 900 --pixels 2048
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.retrieve_m2_instrument_window reports/m2_instrument_window_4pct_700_900_NEW reports/m2_window_library_700_900_20261124_v0.1.0 reports/m2_instrument_window_retrieval_4pct_700_900_NEW --aperture covered-lines
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_cli_instrument_window.py tests/test_m2_instrument_window.py tests/test_m2_window_library.py tests/test_multiexposure_library.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
```

独立回读核验两套清单、六个产物哈希、两组实际计数、全部 1,080 次拟合及 10 条温度排序。750–850 nm 的覆盖子集和 700–900 nm 的完整两线模式均实跑通过。波段不匹配和两线覆盖不完整在创建输出目录前被拒绝。9 项相关测试、Ruff 和格式检查通过。 [窗口正演清单](../../reports/m2_instrument_window_4pct_700_900_20261128_v0.1.0/manifest.json) · [候选分数](../../reports/m2_instrument_window_retrieval_4pct_700_900_20261128_v0.1.0/candidate-scores.csv) · [温度排序](../../reports/m2_instrument_window_retrieval_4pct_700_900_20261128_v0.1.0/temperature-rankings.csv) · [检索清单](../../reports/m2_instrument_window_retrieval_4pct_700_900_20261128_v0.1.0/manifest.json)

## 单命令运行与分阶段重试

在项目根目录运行。由候选库给出波长范围和像素数。入口在光谱传播前检查输出路径、来源、原子数据、仪器条件和评分覆盖。两段输出各自保存清单。若正演完成后排序报错，提示会指出正演目录。可用上节第二条命令的形式，从该目录另指定一个新的排序输出目录重试。

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.run_m2_window_retrieval reports/m2_return_self_describing_4pct_20261119_v0.1.0 reports/m2_window_library_750_850_20261124_v0.1.0 reports/m2_instrument_window_4pct_750_850_NEW reports/m2_instrument_window_retrieval_4pct_750_850_NEW --aperture covered-lines
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_window_retrieval_pipeline.py tests/test_m2_instrument_window.py tests/test_m2_window_library.py tests/test_multiexposure_library.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
```

该命令用 4% 壁面返回布居跑通了 750–850 nm、1024 像素的新窗口，两种截面阈值处理各使用 89 个像素。与上节的 700–900 nm 结果相比，10 条温度汇总的候选与顺序全部一致，加权 SSE 最大差为 1.99 × 10⁻¹³。两窗像素间距均为 0.09765625 nm，重叠区域的中心近乎重合。这个对照检验了当前采样间距下的波段截取。 [窄窗正演清单](../../reports/m2_instrument_window_4pct_750_850_20261128_v0.1.0/manifest.json) · [窄窗温度排序](../../reports/m2_instrument_window_retrieval_4pct_750_850_20261128_v0.1.0/temperature-rankings.csv) · [窄窗排序清单](../../reports/m2_instrument_window_retrieval_4pct_750_850_20261128_v0.1.0/manifest.json)

独立复算核对两个清单、六个输出哈希、1,080 个候选分数和 10 条排序。10 项测试覆盖重叠路径拒绝、两线覆盖不足和故障注入后的正演保留。Ruff 和格式检查通过。
