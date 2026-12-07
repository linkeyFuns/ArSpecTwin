# 带源端背景的 ILSF 宽度模拟曝光

这一步直接接在已保存的[线宽报告交接](m1_width_pipeline_handoff.zh.md)之后。输入是报告中 `reference-assumption` 场景的三档 CPU 期望计数，而非前一步的无背景预览谱。程序从同一份 2048 像素幅度参考分支取源端连续背景幅度 `30186.5737 W m⁻² sr⁻¹ m⁻¹`，将其乘以 0.09/0.10/0.11 nm 各自的单位背景响应，再加各自的 CPU 谱线计数。构建时要求三档总谱与原线宽报告中的数组**逐元素相同**，并核对原子/选线、场景、像素轴及 ILSF 单因素变化。背景幅度是模拟配方中的量，不是测量结果。

噪声配置沿用已有泊松散粒、读出和 ADC 采样器；种子按宽度及重复序号分流。当前每档 32 次，共 96 次曝光。每次都保留状态、饱和像素数、与自身期望谱的残差和异常信息；失败的数组位置不会被删除。为控制计算量和避免把少量模拟当成成功率，本模块**只对每档第 0 次曝光**进入现有多起点线宽拟合器：一臂固定标称 0.10 nm ILSF，另一臂明确关闭独立 ILSF 约束。拟合尝试逐条保存。另有关闭噪声的消融配置；此时抽样值必须逐元素等于总期望计数。

```powershell
.venv\Scripts\arspec simulate sample-m1-width-background <新输出目录> reports/pre_experiment_ar_i_m1_width_pipeline_handoff_rebuilt_v0.1.0/width_report configs/simulate/ar_i_m1_width_background_exposures_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-width-background <输出目录>
```

本地含噪产物为 `reports/pre_experiment_ar_i_m1_width_background_exposures_v0.1.0/`：96/96 次采样完成、零饱和、零采样失败，三档背景峰值均约 39.79 counts。第 0 次曝光的固定 ILSF 拟合状态依次为 `boundary_limited`、`recovered`、`boundary_limited`；关闭独立约束的三行均为 `not_identifiable`，这是该双宽度模型的设计判定，而不是优化器失败。关闭噪声产物 `reports/pre_experiment_ar_i_m1_width_background_noise_off_v0.1.0/` 的样本与期望谱逐元素相同，六行拟合状态与这次含噪样本相同。**只拟合了每档一条曝光，不计算 32 次重复的状态频率。**

图示上栏给出加背景后的三档期望谱，并以虚线标出 0.10 nm 的纯谱线部分；中栏是三档代表性单次曝光，下栏是各自的采样残差。背景峰值虽远小于最强线芯，也会进入基线和噪声方差。此模拟不含实测标定、漂移或相关背景误差；触边与不可辨识状态不能转述为仪器实际分辨率。激发温度不是电子温度，原子来源许可与选线仍待人工审核。
