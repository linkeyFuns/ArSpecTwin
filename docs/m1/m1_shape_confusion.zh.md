# M1 温度—线宽有限场景的谱形混淆诊断

此工具比较两个已保存 M1 场景相对**同一个参考场景**的谱形变化。本地示例选取
“提高激发温度”和“本征高斯线宽翻倍”，但命令接受任意两个不同的非参考场景 ID。
读取已校验的整谱产物、`1.1.0` 版曝光—噪声报告和与其哈希匹配的仪器配置；不重新
生成原子数据或添加物理过程。

```powershell
.venv\Scripts\arspec simulate compare-m1-shape-confusion `
  reports\pre_experiment_ar_i_m1_scenario_noise_v0.1.2.json `
  reports\pre_experiment_ar_i_m1_scenario_comparison_view_v0.1.4 `
  configs\instruments\generic_silicon_oes_v1.yaml `
  reports\my_m1_shape_confusion `
  higher-excitation-temperature double-intrinsic-gaussian-width
.venv\Scripts\arspec simulate validate-m1-shape-confusion `
  reports\my_m1_shape_confusion
```

每档曝光仅使用参考、场景 A、场景 B **三者都未饱和且不是坏点**的共同像素。
以现有计数噪声近似计算三者的逐像素方差 `v₀`、`v_A`、`v_B`，然后明示地选用
同一个对称权重 `v_common=v₀+(v_A+v_B)/2`。它只是公平比较两个确定性差谱的
度量，不是联合观测的精确协方差。分别在同一像素和固定 `v_common` 上拟合非负
整体亮度系数 `a_A`、`a_B`，且保持原满阱上界。扣暗后的残差向量为
`u_A=(s_A−a_A r)/√v_common`、`u_B=(s_B−a_B r)/√v_common`。

报告给出有符号余弦 `C=(u_A·u_B)/(|u_A||u_B|)`、绝对余弦 `|C|` 和
`√(1−C²)`。`|C|` 接近 1 表示这两个**给定有限扰动**的谱形方向接近；接近 0
表示在当前度量下方向不同。某个向量的距离平方 `≤10⁻¹⁶` 时，余弦不定义，状态
明确标为 `zero_shape_residual`。原场景不可用、共同像素为空或数值失败也保留状态，
不静默跳过。输出为不可覆盖的 PNG、以米存波长的 NPZ 和含输入／输出哈希的 JSON；
校验核对掩膜、逐像素残差、向量范数与余弦。

本地 12 线、通用仪器模拟假设下，`0.01/0.1/1 s` 三档共同可用像素数分别为
`2048/2048/2047`，最后一档有 1 个共同掩膜中的满阱排除像素。温度—线宽残差的
有符号余弦约为 `−0.014/−0.003/−0.130`，对应绝对余弦均较小。这说明在这三个
指定场景、当前权重和像素集合中，它们的**有限差分谱形方向**不相近。该结论不能
推广成参数可辨识性、误差条、检测概率或真实实验中“不会混淆”。本地单谱线软件
夹具中，温度变化被整体亮度完全吸收，程序正确输出“零谱形残差、余弦未定义”，
而不会伪造一个数值。

激发温度不是电子温度。权重、谱线和通用仪器电子学均为模拟假设；本地原子快照的
再分发权利仍待审核，因此具体图谱保留在被忽略的本地 `reports/` 中，不进入发行包。
