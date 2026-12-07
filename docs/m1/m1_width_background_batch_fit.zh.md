# 带背景线宽曝光的小批量拟合

本步骤扩展[带背景的单次代表性拟合](m1_width_background_exposures.zh.md)，但不重新定义正演物理或噪声模型。新版 `1.1.0` 配置显式列出每档要拟合的重复序号；旧 `1.0.0` 单序号配置和已保存产物仍可校验。当前仍保存 0.09/0.10/0.11 nm 三档各 32 次、共 96 次曝光，仅选每档序号 0、1、2、3 进入固定名义 ILSF 与无独立约束两臂。每条拟合状态、参数和全部多起点尝试都保留，失败不会从分母消失。

```powershell
.venv\Scripts\arspec simulate sample-m1-width-background <新输出目录> reports/pre_experiment_ar_i_m1_width_pipeline_handoff_rebuilt_v0.1.0/width_report configs/simulate/ar_i_m1_width_background_batch_fit_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-width-background <输出目录>
```

本地结果在 `reports/pre_experiment_ar_i_m1_width_background_batch_fit_v0.1.0/`。96/96 次模拟曝光完成、无饱和或采样失败；样本数组与先前只拟合序号 0 的运行逐元素相同。新增的只是序号 1–3 的拟合。共保存 24 条臂状态与 36 条优化尝试：

| 假设 ILSF FWHM | 固定 0.10 nm ILSF | 无独立 ILSF 约束 |
| --- | --- | --- |
| 0.09 nm | `boundary_limited` 4/4 | `not_identifiable` 4/4 |
| 0.10 nm | `recovered` 4/4 | `not_identifiable` 4/4 |
| 0.11 nm | `boundary_limited` 4/4 | `not_identifiable` 4/4 |

`not_identifiable` 是无约束双宽度模型的预设判定，不是四次独立优化失败。固定 ILSF 臂中的 `recovered` 也仅表示优化状态；例如 0.10 nm 对照的四次激发温度估计约为 1.39–1.63 eV，并不等于“参数已精确恢复”。四个种子序号过少，不能据此估计稳定的触边概率、置信区间或实验识别率。源端连续背景幅度仍是同一条模拟参考值；激发温度不是电子温度。

下一步若要量化恢复性能，应预先冻结判据和样本数，再扩展独立种子并逐样本汇总参数误差、触边、失败与饱和；不要把这四次探索性状态当作正式统计结论。
