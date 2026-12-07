# 像素积分的局部区段计算

英文对应版：[`pixel_integration_local_quadrature.en.md`](pixel_integration_local_quadrature.en.md)。

## 范围与定义

`arspectwin.spectra.integrate_pixels` 将以 SI 波长（m）采样的谱密度逐像素积分。相邻源采样点之间仍采用线性插值；像素边界插入插值值，然后在该像素内使用梯形积分。因此这是计算方式优化，**不是**新增光谱物理过程或线型假设。

旧 CPU 基准实现为：对每个像素建立一条覆盖整个源网格的布尔掩膜，取出内部采样点，再加入边界点积分。现实现用 `searchsorted` 找到像素内的源采样区段，仅对该区段积分。源样本恰好等于像素边界时作为边界值处理；即使一个像素内没有源采样点，也由两端线性插值计算面积。输入验证和返回数组语义不变。

## 数值验证与消融

`tests/test_pixel_integration_accuracy.py` 保留旧整轴扫描规则为独立 CPU golden/消融对照。六个测试覆盖三组随机非均匀 SI 网格、恰好对齐的边界、稀疏像素、跨量级谱密度、仿射密度的解析积分、零谱和全域面积守恒。逐像素新旧结果的记录容差为相对误差 `2e-13`、绝对误差 `0`；仿射解析结果使用同一容差。测试 fixture 为明确的数值构造，不是原子或实验数据。

## 适用边界

本检查只验证**已采样谱密度的分段线性像素积分**。它不评估源谱线型采样、ILSF 线翼截断、有限源波段损失、响应函数精度或仪器标定。前两项分别由 [`m1_source_grid_convergence.md`](../m1/m1_source_grid_convergence.md) 和 [`simulation_ilsf_tail_accuracy.md`](simulation_ilsf_tail_accuracy.md) 的独立检查处理。未来若引入新的像素积分后端，必须与此 CPU golden 规则比较并记录容差。
