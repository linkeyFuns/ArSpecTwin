# 模拟光谱仪的谱通量逐级审计

英文对应版：[`simulation_spectral_throughput_audit.en.md`](simulation_spectral_throughput_audit.en.md)。

## 目的

通用光谱仪正演现在为每次模拟生成 `SpectralThroughputAudit`。它记录本征源谱、相对响应加权、ILSF 展宽和探测器像素接收四个阶段的积分量，并单独记录预期信号计数、暗计数和总计数。这样可以定位计数变化发生在哪一段，而不以事后归一化隐藏有限波段或数值损失。

## 记录量

四个谱积分的单位均为 W m⁻² sr⁻¹：

1. `source_spectral_integral_W_m2_sr`：输入源谱密度在给定源波长网格上的梯形积分；
2. `response_weighted_spectral_integral_W_m2_sr`：乘相对响应后的积分；
3. `broadened_spectral_integral_W_m2_sr`：ILSF 展宽后、仍在完整源网格上的积分；
4. `detector_band_spectral_integral_W_m2_sr`：对全部探测器像素积分的总和。

审计同时给出相邻阶段比值。分母为零时，比值明确写为 `null`，不制造零除结果。比值只是诊断量：例如 ILSF 阶段小于 1 可能来自有限波段边缘损失、显式核支撑截断或源网格积分误差，不能仅凭该比值断言物理原因。

计数记录位于饱和、非线性、ADC 量化、坏点和随机噪声之前：

- `expected_signal_counts_sum` 来自探测器波段谱积分、曝光时间和转换系数；
- `expected_dark_counts_sum` 来自每像素暗计数率、曝光时间和像素数；
- `expected_total_counts_sum` 必须等于前两者之和，并与逐像素 `expected_linear_counts` 的总和一致。

## 产物和兼容性

谱通量审计从 M1 预览清单 schema `1.1.0` 开始记录；当前 schema `1.2.0` 继续包含 `spectral_throughput_audit`，并增加仪器曲线覆盖策略。静态校验器检查字段、有限性、非负性、源谱积分以及计数恒等式。旧 schema `1.0.0` 预览仍可读取，但不具有该审计字段；旧产物不会被补写或伪造审计结果。

## 测试和适用边界

测试使用明确标记的合成数值谱，覆盖平坦 0.5 响应、确定性信号/暗计数分解、内区 Gaussian ILSF 近似守恒，以及靠近有限源波段边缘的 Lorentz ILSF 面积损失。预览测试还验证对审计总计数的篡改会被拒绝，并保留旧清单兼容性。

该审计不代表绝对辐射标定，不给出实验不确定度，也不自动修正任何阶段。模拟假设下的相对响应和计数转换仍须在接入具体仪器时替换为有来源的标定数据。
