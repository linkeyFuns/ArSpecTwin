# M1 光谱假设场景对照

本模块比较激发温度、所选上能级总柱密度和本征高斯线宽改变时，M1 谱线经通用光谱仪后
的像素期望计数。每个场景都从已绑定的原子快照重新计算谱线辐亮度与本征线形，再经过响应、
仪器线扩散函数、像素积分和探测器模型；不是把已有曲线简单平移或缩放。每个场景会在加密
一倍的源波长网格上重新正演，检查像素信号相对 L1 差异、最大像素差占峰值之比和最小网格
分辨率。未通过者保留
`qc_failed` 状态及原因，计算异常保留 `model_failed`；两类失败不会伪装为零信号。

运行示例（使用本地原子快照，不将其衍生图像打包发布）：

```powershell
.venv\Scripts\arspec simulate compare-m1-scenarios `
  configs\simulate\ar_i_m1_scenario_comparison_v0.1.0.yaml `
  configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml `
  data\processed\ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml `
  configs\models\ar_i_m0_line_selection_v0.1.0.yaml `
  configs\instruments\generic_silicon_oes_v1.yaml `
  reports\my_m1_scenarios
.venv\Scripts\arspec simulate validate-m1-scenarios reports\my_m1_scenarios
```

输出为不可覆盖的目录：PNG 图、含逐场景像素计数、带符号像素差谱与逐线辐亮度的 NPZ、以及记录输入文件
哈希、场景参数、收敛/失败状态和输出哈希的 JSON 清单。图上方为扣除固定暗计数后的期望
信号，中间为相对**配置中第一个场景**的逐像素信号比，下方为相对它的带符号差谱；
差谱采用对称对数坐标以同时呈现幅度相差较大的正负变化。无参考信号的像素不计算比例。
为避免在近零信号尾部放大数值噪声，比例只在参考信号高于其峰值 `1e-3` 的像素绘制。
参考场景若失败，不会偷偷换成下一条成功场景：比较状态为 `reference_unavailable`，
差谱数组保留 `NaN`。其他失败场景保留 `scenario_unavailable`。

清单新增三个确定性汇总量：`relative_l1_difference` 为逐像素绝对信号差之和除以参考
信号总和；`peak_absolute_difference_counts` 为最大像素绝对差；`shape_total_variation`
为两条单位总信号谱之间绝对差的一半，取值 0–1，专门区分“整体变亮”与“谱形改变”。
例如柱密度翻倍时前者为 1，谱形差近零。它们**不是**信噪比、检测显著性或反演精度。
新产物格式为 `1.1.0`，校验器仍可读取旧 `1.0.0` 产物。

配置中的 1.5/2.0 eV 等数值是软件对照假设，**激发温度不是电子温度**。本征线宽是直接
输入，不由气体温度、压力或电子密度推导。图只说明现有物理模型和通用仪器假设下的变化，
不代表实测、标定、实验不确定度或 M2 碰撞辐射预测。

本机运行的[四场景对照图](../../reports/pre_experiment_ar_i_m1_scenario_comparison_view_v0.1.4/m1-scenarios.png)
使用上述假设：4/4 场景成功，全部没有饱和像素；相邻网格像素信号的相对 L1 差异为
`1.02–1.05 × 10^-4`，最大像素差占峰值之比约 `9.25–9.41 × 10^-5`，两者均低于
`1 × 10^-3` 阈值。参考场景峰值期望计数约 9175，柱密度
翻倍场景约 18349；温度与线宽场景峰值分别约 9046、9093。相对参考场景，温度变化的
相对 L1 差异约 1.72%、谱形差约 0.00861；线宽变化分别约 0.989%、0.00495；柱密度
翻倍的相对 L1 差异为 100%、谱形差数值上接近零。这些数值只说明本地模型的
假设响应，不能当作氩放电的预测精度或标定结果。该图由权利状态未决的本地原子快照派生，
不进入发行包。
