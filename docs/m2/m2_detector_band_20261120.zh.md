# 已保存仪器窗口的波段积分界

`workflows.report_m2_detector_band` 将[非对齐像素积分界接口](m2_band_bounds_api_20261119.zh.md)用于已保存的仪器窗口结果。用户指定空气波长上下限；程序核验结果来源、仪器配置和像素轴，按已知的暗计数扣除后，对两种政策分别输出完整落入像素之和与所有相交像素之和。仅支持当前自描述仪器窗口生产工作流；坏像素不自动处理。

适用前提是该模拟中的连续扣暗期望光信号非负。结果是像素边界造成的几何界，不是统计置信区间或自动分离相邻谱线后的单线积分；未知背景、带噪或饱和实测读数不能直接套用。

在项目根目录用项目环境运行，输出目录须不存在：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.report_m2_detector_band reports/m2_instrument_window_700_900_20261119_v0.1.0 reports/m2_detector_band_811_20261120_v0.1.0 --min-nm 811.1311 --max-nm 811.9311
```

[结果](../../reports/m2_detector_band_811_20261120_v0.1.0/result.json)中 zero_onset 约372.939845 counts，clipped_table约313.909580 counts；上下界差距仅为浮点末位。两政策逐项与此前手动工作流结果完全相同。5项相关API和边界测试通过（5.52秒），Ruff通过；本步实际运行了工作流，但未新增独立工作流异常测试。无新速率平均、布居求解或正演。

## 标准命令入口

在项目根目录也可使用 `arspec simulate detector-band <源目录> <新输出目录> --min-nm 811.1311 --max-nm 811.9311`；Windows项目环境使用 `.\.venv-engineering-20261023\Scripts\arspec.exe`。该入口依赖仓库的工作流和保存产物，独立安装包不保证可用。实际CLI生成的[报告](../../reports/m2_detector_band_cli_811_20261120_v0.1.0/result.json)与先前报告完全一致，547条来源及输出绑定核验；再次使用已有输出目录按预期拒绝。相关7项测试通过（22.18秒），Ruff通过。
