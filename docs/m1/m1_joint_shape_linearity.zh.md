# M1 激发温度—线宽联合扰动：局部线性与参数交互

本步骤在既有 `±5%/±10%` 单参数步长扫描基础上，新增同幅度、四种符号组合的八个**联合**场景。参数值见 [`ar_i_m1_joint_shape_v0.1.0.yaml`](../../configs/simulate/ar_i_m1_joint_shape_v0.1.0.yaml)。这是数值假设，不是测得的波动、参数不确定度或电子温度。正演仍逐场景重新计算谱线、仪器卷积和期望计数，并执行网格收敛检查。

```powershell
.venv\Scripts\arspec simulate compare-m1-scenarios `
  configs\simulate\ar_i_m1_joint_shape_v0.1.0.yaml `
  configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml `
  path\to\atomic_snapshot.yaml `
  configs\models\ar_i_m0_line_selection_v0.1.0.yaml `
  configs\instruments\generic_silicon_oes_v1.yaml `
  reports\my_joint_sweep
.venv\Scripts\arspec simulate analyze-m1-joint-shape `
  reports\my_local_shape_analysis reports\my_joint_sweep `
  configs\instruments\generic_silicon_oes_v1.yaml reports\my_joint_analysis
.venv\Scripts\arspec simulate validate-m1-joint-shape reports\my_joint_analysis
```

比较严格沿用前一步的固定像素掩膜、`0.1 s` 曝光及 `2 × 基线计数方差` 对角权重。每个场景分别拟合非负整体亮度，得到白化谱形残差 `u`。两个预测分别为：

- **局部线性**：`u_lin = δT·J_T,5% + δσ·J_σ,5%`，其中 `δ` 是相对参数变化，`J` 是基线处中心差分列。
- **有限扰动相加**：`u_add = u(δT,0) + u(0,δσ)`，单参数项来自前一步完整正演，而非局部雅可比。

报告 `‖u_joint−u_lin‖/‖u_joint‖` 与 `‖u_joint−u_add‖/‖u_joint‖`。前者同时含单参数非线性和参数交互；后者主要隔离在此亮度拟合约定下的联合交互。若分母近零，比例明确不可定义，仍保留绝对范数和状态。联合场景在既定掩膜上新增饱和像素时保留失败状态，不改动掩膜来制造可比结果。来源和输出哈希、逐行状态、残差数组均保存在不可覆盖产物中。

本地 12 线、通用仪器、`0.1 s` 假设下，9/9 联合正演通过网格检查，8/8 角点完成对照，无亮度上界触发。局部线性相对误差在 `±5%` 角点为 `4.68%–5.16%`，在 `±10%` 为 `9.60%–10.07%`；有限扰动相加后的交互误差仅为 `0.043%–0.045%` 和 `0.083%–0.092%`。因此当前局部线性差异主要来自单参数有限变化的曲率，而不是明显的温度—线宽交互。只测试了两个幅度，不能据此断言普适的“失效阈值”。结果不是实验精度、置信区间或真实可辨识性。所用本地原子快照的再分发权利仍待审核，图和数组只保存在被忽略的 `reports/`。
