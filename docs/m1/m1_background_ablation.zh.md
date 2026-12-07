# M1 平滑加性背景开关与反演消融

本步骤加入的是**探测器期望计数空间**的平滑加性模板，不是有来源约束的等离子体连续辐射率，也未穿过光谱仪响应/ILSF 正演。对像素中心波长 `λᵢ`，令 `qᵢ=1+s·2(λᵢ−λmid)/(λmax−λmin)`，注入背景 `bᵢ=f·S_peak·qᵢ`；`S_peak` 为该场景完整 CPU 谱扣除暗计数后的峰值。开关、幅度分数 `f=0.01`、斜率 `s=0.2`、参数边界和起点均在 [`ar_i_m1_background_ablation_v0.1.0.yaml`](../../configs/infer/ar_i_m1_background_ablation_v0.1.0.yaml) 中明确声明，是数值研究假设，不是实测背景。`background_enabled: false` 时注入严格为零，含背景两臂保留 `disabled` 状态。

```powershell
.venv\Scripts\arspec simulate ablate-m1-background `
  reports\my_backend_audit `
  configs\infer\ar_i_m1_background_ablation_v0.1.0.yaml `
  reports\my_background_ablation
.venv\Scripts\arspec simulate validate-m1-background reports\my_background_ablation
```

每个场景采用三臂：`off_reference`（无背景，三参数拟合）、`on_modeled`（注入背景，拟合三参数及背景正幅度）、`on_ignored`（注入背景，但仍用三参数无背景模型拟合）。三臂共用不饱和、非坏点的谱线窗口掩膜，以及含背景输入推得的固定计数权重；每个初值、失败状态、边界命中和源文件哈希均保存。`on_modeled` 已知模板**形状**、未知幅度，是有意设置的理想化对照；不能推出真实未知背景可被同样准确地拟合。

本地九个 Ar I 联合场景中，无背景臂与已建模背景臂各有 9/9 个内点解。已建模臂的本征线宽相对无背景臂位移不超过 `2.96×10⁻⁷`，注入幅度约为峰值的 1%，折合模板中心 `91–92 count/像素`，幅度相对恢复误差约 `2.4×10⁻⁸`。忽略背景臂的 9/9 个优化解均触及边界，计数空间 `χ²` 约 `3586–3622`，而前两臂约 `2.2×10⁻¹⁰`。忽略背景所得线宽相对无背景臂位移为 `13%–38%`，但**边界受限，不能把它作为可靠的参数偏差估计**。本结果仅说明在这组明确假设下，未建模加性背景会造成可见模型失配；不代表所有 OES 背景或实验条件。激发温度不是电子温度。所用本地原子快照的再分发权利待审核，产物仅在忽略的 `reports/` 中。
