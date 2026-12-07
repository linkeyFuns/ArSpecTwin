# M1 实验前模拟结果索引

此索引把五类已存在的产物串起来：正演谱、像素采样试筛、电子学单因素试筛、线宽反演，以及谱图/误差图。程序先运行每类产物已有的校验器，再核对原子快照 SHA-256、谱线选择 SHA-256、试筛/反演场景 ID，以及图表指向的线宽报告。输出目录包含机器可读 manifest 和中英两份摘要；摘要只搬运原报告的状态与条件，不重新拟合，也不计算跨模块统一分数。

```powershell
.venv\Scripts\arspec simulate index-m1-pre-experiment <新输出目录> <正演预览目录> <像素采样比较目录> <电子学比较目录> <线宽反演目录> <线宽图表目录>
.venv\Scripts\arspec simulate validate-m1-pre-experiment-index <输出目录>
```

本地结果在 `reports/pre_experiment_ar_i_m1_cross_module_index_v0.1.0/`。像素采样报告的 2048 像素是 `interior_only`，4096 与 8192 像素是 `pilot_pass`；电子学试筛中读出噪声 30 counts 是 `pilot_fail`，满阱 10000 counts 是 `saturated`。这些是既定噪声种子和每场景 12 次重复下的 pilot 规则状态，不是仪器配置推荐或实验置信结论。线宽报告的六个失配固定拟合均触边，九个无独立约束状态不可辨识。

正演预览与后续试筛并非同一仪器设置，不能把这些状态合并成单一诊断精度。当前谱线选择仍待人工审核；原子来源许可状态为 `unknown`。索引保留这些限制，并通过源 manifest 哈希追到原子来源的版本、获取日期及原始文件哈希。它不替代来源许可审查或真实仪器标定。
