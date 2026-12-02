# 三档 ILSF 宽度的模拟曝光组

本模块把[逐像素 ILSF 差异](m1_ilsf_pixel_contrast.zh.md)中的三条期望计数谱交给已有探测器采样器。它没有再次生成原子谱，也没有引入新的发光或展宽过程。当前配置为 0.09、0.10、0.11 nm 三档高斯 ILSF，每档 32 次、共 96 次模拟曝光。随机流按 `SeedSequence([种子, 宽度序号, 重复序号])` 独立分配；同一序号不代表三档共享同一个噪声实现。采样顺序是泊松散粒噪声、3 counts 标准差读出噪声、16 位 ADC 截断/量化。关闭噪声时返回原期望谱，作为消融路径。

每次曝光保存一行 `completed`、`saturated` 或 `failed` 状态，及饱和像素数、相对自身期望谱的均方根残差或错误类型/信息；失败样本的数组位置保留为 NaN，不静默删除。随机种子、噪声开关、三份来源预览及内容哈希均写入 manifest。程序重放后逐元素校验所存数组和状态。

```powershell
.venv\Scripts\arspec simulate sample-m1-ilsf-exposures <新输出目录> reports/pre_experiment_ar_i_m1_ilsf_pixel_contrast_v0.1.0 configs/simulate/ar_i_m1_ilsf_noisy_ensemble_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-ilsf-exposures <输出目录>
```

本地噪声组保存在 `reports/pre_experiment_ar_i_m1_ilsf_noisy_ensemble_v0.1.1/`。96/96 次完成，无饱和或失败；数组形状为 `3 × 32 × 8192`。`v0.1.1` 在图中增加了“样本减自身期望”的残差栏，数值抽样与初版 `v0.1.0` 逐元素相同。关闭噪声的 `reports/pre_experiment_ar_i_m1_ilsf_noise_off_v0.1.0/` 为 `3 × 1 × 8192`，样本与期望谱逐元素相同。图的上两栏分别是期望谱和各宽度的首个成功样本，下栏放大展示这些样本自己的噪声扰动。

这是**不含源端连续背景的谱线预览**采样，且假设仪器设置、真值谱和噪声模型都已知。图像不能作为线宽检出率、双宽度反演可辨识性、真实仪器分辨率或实验置信度结论。若要评估实际反演，还必须把背景、仪器不确定性和模型失配纳入，保留每次拟合状态。激发温度不是电子温度；现有原子来源许可和选线人工审核状态未改变。
