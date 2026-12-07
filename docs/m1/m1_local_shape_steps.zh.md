# M1 温度—线宽局部谱形雅可比与步长检查

本步骤以激发温度和本征高斯线宽各自的 `±5%`、`±10%` 作为**数值扰动假设**，
调用完整 M1 CPU 正演生成一个基线及八个独立场景。全部参数在
[`ar_i_m1_local_shape_steps_v0.1.0.yaml`](../../configs/simulate/ar_i_m1_local_shape_steps_v0.1.0.yaml)
中明确给出；这些比例不是物理不确定度或测得波动。既有正演逐场景执行网格检查，
失败场景保留状态，不用其他场景补位。

```powershell
.venv\Scripts\arspec simulate compare-m1-scenarios `
  configs\simulate\ar_i_m1_local_shape_steps_v0.1.0.yaml `
  configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml `
  path\to\atomic_snapshot.yaml `
  configs\models\ar_i_m0_line_selection_v0.1.0.yaml `
  configs\instruments\generic_silicon_oes_v1.yaml `
  reports\my_local_step_sweep
.venv\Scripts\arspec simulate analyze-m1-local-shape `
  reports\my_local_step_sweep `
  configs\instruments\generic_silicon_oes_v1.yaml `
  reports\my_local_shape_analysis --exposure-s 0.1
.venv\Scripts\arspec simulate validate-m1-local-shape reports\my_local_shape_analysis
```

分析器核对每个扰动只改变一个目标参数，且两个参数均具备同幅度正、负配对。
指定曝光下，基线与所有**成功**场景共同未饱和、非坏点的像素组成固定掩膜。
固定权重采用 `v=2v_reference`，其中 `v_reference` 来自现有计数噪声近似；它不是
完整实验协方差。每个扰动在同一掩膜与权重上分别拟合受满阱约束的非负整体亮度，
得到标准化谱形残差 `u`。相对步长 `h` 的中心差分 `(u₊−u₋)/(2h)` 近似相对于
参数对数的无量纲谱形导数。激发温度不是电子温度。

每档计算两列范数、方向余弦、奇异值和阈值 `10⁻¹⁰` 下的数值秩；粗细差定义为
`‖J₁₀%−J₅%‖F / ‖J₅%‖F`。这仅检查两档有限差分的一致性，不证明达到收敛极限。
图上半部以单位范数展示导数方向，下半部保留奇异值大小。不可用步长的雅可比为
NaN，另一档仍可报告；JSON/NPZ 记录来源哈希、共同掩膜和全部场景状态。
若某个亮度拟合触及满阱系数上界，JSON 另列其场景 ID，提示导数可能处在约束边界。

本地 12 线模拟中，9/9 场景通过网格检查；假设 `0.1 s` 时无满阱像素排除。
`±5%` 与 `±10%` 的方向余弦约为 `−0.00292/−0.00293`；奇异值约为
`(12.948, 1.312)` 与 `(13.043, 1.312)`，两档数值秩均为 2，条件数约
`9.87/9.94`。两档雅可比相对差约 `0.734%`。条件数主要反映两列在此无量纲
尺度下的敏感度大小不同，并非接近共线。

这些数值只描述当前线集、通用仪器和固定权重下的模拟局部几何。数值秩为 2
不等于实验可辨识、反演误差或置信区间；校准、原子常数、背景和模型偏差未纳入。
本地原子快照再分发权利仍待审核，具体正演与分析产物留在被忽略的本地
`reports/` 目录，不进入发行包。
