# 通用光谱仪 ILSF 线翼截断精度

通用光谱仪的伪 Voigt 仪器线型把高斯和 Lorentz 分量按 `ilsf_lorentz_fraction`
加权。旧计算固定使用线心两侧各 `12 × FWHM` 的数值支撑区间。对纯 Lorentz 分量，
这个区间之外的**解析线型面积**为

```text
2/π × arctan[1/(2 × support_fwhm)]
```

所以 `support_fwhm = 12` 时约有 2.65% 的 Lorentz 面积被支撑截断；
纯高斯在同一区间外的面积则极小。该差异可能影响线翼和像素计数，不能用
默默重新归一化的方式遮蔽。

数值模块 `arspectwin.instrument.ilsf_accuracy` 提供
`pseudo_voigt_ilsf_truncated_mass_fraction` 和支撑宽度求解函数。调用
`simulate_general_spectrometer` 时可设置
`max_ilsf_truncated_mass_fraction=1e-3`；算法取所有源波长中的最大 Lorentz 比例，
扩展支撑直到解析截断质量不超过设定值。`None` 保留原固定支撑路径，供消融和旧结果
复现。M1 预览配置也可明确写入：

```yaml
max_ilsf_truncated_mass_fraction: 1.0e-3
```

该值会进入预览输出清单的 `assumptions`，而源配置自身也由内容哈希绑定。
误差上限**只针对支撑截断**，不覆盖有限源波段边界、源线型采样、梯形积分和电子学
效应。Lorentz 比例高、误差阈值小时计算区间会明显扩大，运行时间也会增长。

合成线测试将纯 Lorentz ILSF 的旧支撑、受控支撑和解析线翼面积对照，并分别通过
通用探测器正演与 M1 预览验证参数传递；`None` 路径与原输出逐值一致。此处没有
引入新的物理线型，只有可关闭的数值支撑精度控制。
