# M1 曝光时间—信噪/饱和模拟图

本功能固定 M1 物理谱、通用光谱仪响应与 ILSF，仅改变假设曝光时间。它复用逐线到像素的 CPU 响应矩阵，按曝光时间线性缩放各线期望计数，加入同一暗计数率，并使用已有的散粒噪声、读出噪声和 ADC 量化方差近似估计**单条谱线贡献**的信噪比。源码中的 CPU 全链正演测试对一个不同曝光点作了数值对照。这里不生成随机噪声样本，也不估计实际检测概率。

默认扫描 `0.001,0.01,0.1,1,10` 秒。每条线在每个曝光点都保留状态：`usable`、`below_snr`、`peak_saturated`、`bad_peak_pixel`、`blended`、`no_signal`、`no_usable_pixels` 或 `model_failed`。默认软件规则要求单线贡献信噪比至少 10、该线在候选像素中占比至少 0.9；候选像素还需达到该线峰值的 `1e-3`。`peak_saturated` 指峰值像素的**期望**计数达到满阱，不是随机单次读数的饱和概率。规则可调，且不是实验采集验收标准。

现有本机 12 线来源绑定快照与假设仪器的 5×12 个结果中，35 个是 `usable`、14 个 `below_snr`、11 个 `peak_saturated`；其余状态为 0。各曝光点饱和像素数依次为 `0,0,0,1,18`。这些数字依赖未标定的响应、转换因子、噪声与满阱假设，不能据此确定真实曝光时间。来源权利尚未审定的原子快照及生成结果均不进入版本库。

```powershell
.venv\Scripts\arspec simulate map-m1-exposure configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml data\processed\ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml reports\pre_experiment_ar_i_m1_exposure_tradeoff_v0.1.1
```

可用 `--exposures-s "0.002,0.02,0.2,2"` 修改扫描轴。输出目录不覆盖已有内容，含逐曝光 CSV、逐线 CSV、像素期望计数/饱和/场景成功掩膜 NPZ、图及输入/输出哈希清单。本机图见 [`m1-exposure-tradeoff.png`](../../reports/pre_experiment_ar_i_m1_exposure_tradeoff_v0.1.1/m1-exposure-tradeoff.png)。真实数据到来后，替换或审核仪器模型参数，再使用相同模块；当前模拟不自动等于测量性能。
