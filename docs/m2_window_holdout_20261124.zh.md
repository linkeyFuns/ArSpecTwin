# M2 自定义仪器窗口的 2.5 eV 留出比较

[English](m2_window_holdout_20261124.en.md) · [原仪器窗口留出比较](m2_te2p5_holdout.zh.md)

原 650–1100 nm 候选库使用 8192 个像素。750–850 nm、1024 像素和 700–900 nm、2048 像素两个请求均触发现有反演接口的 `observed and library spectrum contract mismatch`。直接截取或插值旧像素计数无法代替目标仪器对每个新像素区间的积分。

本次沿用 2.5 eV 的中性氩留出查询与五温度候选，固定外给电子密度为 $10^{16}\,\mathrm{m^{-3}}$，两个逃逸因子为 0.01 和 0.1，按截面阈值政策分别比较。每个窗口将 29 条单位线辐亮度传播到目标像素，再用保存的线辐亮度组装查询与候选的期望计数。新旧设置差异为探测器波段和像素数。曝光均为 0.1 s，比较使用各窗口的全部像素。同一壁面返回算例在两个窗口的已保存正演用于核对响应基底，参与排序的是中性氩留出谱和既有候选库。

| 空气波段 | 像素数 | 固定亮度首位 | 补偿亮度首位 | 补偿后 3 eV / 2 eV 相对 L2（零起点） | 补偿后 3 eV / 2 eV 相对 L2（截断表） |
|---|---:|---:|---:|---:|---:|
| 650–1100 nm | 8192 | 2 eV | 3 eV | 7.984% / 8.520% | 8.834% / 9.257% |
| 750–850 nm | 1024 | 2 eV | 3 eV | 8.167% / 8.704% | 9.011% / 9.424% |
| 700–900 nm | 2048 | 2 eV | 3 eV | 8.201% / 8.726% | 9.035% / 9.432% |

相对 L2 是扣除已知暗计数后残差的 L2 范数除以查询的 L2 范数。补偿亮度时，只对源信号拟合一个非负比例。两个新窗口在两种阈值政策下都保留完整五候选排序，2 eV 与 3 eV 经补偿后仍接近。比较限于一个无随机噪声的留出查询、离散候选和三个指定的采样设置。固定亮度与补偿亮度结果分别解释。波段和像素宽度同时改变，现有分数无法拆分二者的影响。截面来源审查状态仍为 `unreviewed`。

每个窗口执行 29 次单线传播、10 次亮度解析投影。新增速率平均、布居求解、完整光谱正演和随机噪声均为 0。复现四份保存正演的最大相对 L2 差异为 $2.151\times10^{-16}$，沿用已有 CPU 数值一致性容差。回读核对了 40 条分数、排名和两个输出清单。相关测试 31 项通过，Ruff 和格式检查通过。

在项目根目录用项目环境运行，分别指定新输出目录。

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_window_holdout reports/m2_cli_window_750_850_20261120_v0.1.0 reports/m2_holdout_window_750_850_NEW
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_window_holdout reports/m2_instrument_window_700_900_20261119_v0.1.0 reports/m2_holdout_window_700_900_NEW
```

[750–850 nm 分数](../reports/m2_holdout_window_750_850_20261124_v0.1.0/scores.csv) · [750–850 nm 清单](../reports/m2_holdout_window_750_850_20261124_v0.1.0/manifest.json) · [700–900 nm 分数](../reports/m2_holdout_window_700_900_20261124_v0.1.0/scores.csv) · [700–900 nm 清单](../reports/m2_holdout_window_700_900_20261124_v0.1.0/manifest.json)
