# 一条命令生成壁面算例及像素 CSV

`workflows.run_m2_return_to_csv` 串联自描述壁面返回模拟与像素 CSV 导出。先检查两个输出目录不存在、彼此不重叠且不与源目录冲突，并核对基线条件；模拟完成后再导出。若导出失败，错误会指出已保存的模拟目录，用户可以通过 `workflows.export_m2_described_pixels` 对该目录另选新输出目录重试；不必重新求解。模拟阶段失败时参照其清单状态处理，不覆盖原目录。

在项目根目录使用虚拟环境运行：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.run_m2_return_to_csv configs/m2_excited_return_4pct_20261119.json reports/m2_return_self_describing_4pct_20261119_v0.1.0 reports/m2_described_pixels_4pct_20261119_v0.1.0
```

该示例是合成的4%激发态返回，不代表实测。结果：[模拟清单](../../reports/m2_return_self_describing_4pct_20261119_v0.1.0/manifest.json)及[像素 CSV](../../reports/m2_described_pixels_4pct_20261119_v0.1.0/expected_pixels.csv)。两政策相对0%基线的期望像素 L2 差为3.34780% / 2.67984%，含暗计数。两次布居求解、两次正演、零新速率平均；CSV哈希及8192行两政策波长/计数与保存数组一致。4项测试通过（5.08秒），含已有导出元数据测试和新路径冲突测试；Ruff通过。导出失败的异常提示尚未通过实际故障注入测试，不同仪器或基线条件不由此入口自动建立。

补充验证：使用替身模拟器生成占位结果，再注入导出 `OSError`，确认异常包含结果路径和原始错误、保留结果文件及异常链；使用无效返回比例确认计算前拒绝。该测试不模拟真实文件系统故障或在本测试中执行物理求解。项目根目录相关测试6项通过（4.24秒），Ruff通过。

## 标准命令入口

在仓库根目录、项目虚拟环境下，也可用 `arspec simulate wall-return-csv <配置文件> <模拟输出目录> <CSV输出目录>`；Windows 可使用 `.\.venv-engineering-20261023\Scripts\arspec.exe`。该命令依赖仓库内的 `workflows` 和保存的科研产物，不保证独立安装包可运行。实际命令帮助与已有输出目录的拒绝行为已检查；命令分派采用替身测试，本步没有通过该入口重跑真实模拟。

## 模型使用边界

一键入口在启动模拟前显示模型范围：40条候选4s→4p逐级激发通道中仅34条纳入；NGFSRDW方法的数据库层面近阈值准确性存在限制。缺失过程在当前矩阵中无贡献不等于真实截面为零；不能从这些信息直接计算模拟误差。详情见[数据缺口](m2_stepwise_gap_lines_20261119.zh.md)和[方法说明](m2_ngfsrdw_threshold_note_20261119.zh.md)。该信息提示不改变求解和既有质量约束，也不会自动写入历史结果。
