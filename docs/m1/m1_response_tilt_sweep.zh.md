# 波长相关响应倾斜的离散幅度扫描

这一步把[响应倾斜配对消融](m1_response_tilt_mismatch.zh.md)扩展到七个明确列出的测试点：`−20%、−10%、−5%、0、+5%、+10%、+20%`。沿用同一批 0.10 nm ILSF 的 8 条含噪模拟曝光，不重新抽样；每次反演固定原子数据、源连续谱假设、ILSF、像素掩码、参数边界和初值，仅改变拟合时采用的仿射相对响应。倾斜 `s` 表示仪器响应网格短波端为 `1−s`、长波端为 `1+s`。这些数字是模拟测试点，不是实测标定误差。

较小幅度的 ±5%、±10% 由新增配置运行，±20% 沿用前一步产物。汇总程序要求两份产物绑定同一曝光 manifest、同一模拟真值、同一匹配臂逐条拟合结果，拒绝缺失或重复的倾斜点；随后从已保存参数估计重新计算各点误差与状态。汇总校验涵盖来源和输出哈希、行拓扑及误差重算，**不重新运行优化器**；两份输入的原有命令各自执行过拟合重放校验。

| 拟合响应倾斜 | 激发温度绝对相对误差中位数 | 柱密度误差中位数 | 拟合状态 |
| ---: | ---: | ---: | --- |
| −20% | 18.13% | 6.88% | 5 `recovered`、3 触边 |
| −10% | 10.81% | 3.27% | 8 `recovered` |
| −5% | 6.90% | 1.56% | 8 `recovered` |
| 0，匹配 | 6.45% | 0.31% | 8 `recovered` |
| +5% | 3.13% | 1.70% | 8 `recovered` |
| +10% | 6.01% | 3.25% | 8 `recovered` |
| +20% | 15.74% | 6.21% | 5 `recovered`、3 触边 |

在这张离散网格上，负向和正向首次观察到触边的**测试点**均为绝对倾斜 20%；这并不是触边阈值，不能推断 10%～20% 之间或其他噪声种子的情况。+5% 的温度误差中位数低于正确响应的 0 点，说明一次小批量、单场景下参数误差可受噪声和参数补偿影响，并非响应假设越错就必然单调变差。激发温度不是电子温度。完整状态、四参数误差、双语报告及无插值的离散点图位于 `reports/pre_experiment_ar_i_m1_response_tilt_sweep_v0.1.0/`。

```powershell
.venv\Scripts\arspec simulate ablate-m1-response-tilt reports/pre_experiment_ar_i_m1_response_tilt_mismatch_v0.1.1 reports/pre_experiment_ar_i_m1_width_background_eight_fit_v0.1.0 configs/simulate/ar_i_m1_response_tilt_mismatch_v0.1.1.yaml
.venv\Scripts\arspec simulate summarize-m1-response-tilt-sweep <新输出目录> configs/simulate/ar_i_m1_response_tilt_sweep_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-response-tilt-sweep <输出目录>
```

响应倾斜与背景斜率的[局部谱形方向比较](m1_response_background_directions.zh.md)现已完成；其余工作应转向有限幅度联合拟合，而不是继续加密倾斜测试点追逐表面阈值。
