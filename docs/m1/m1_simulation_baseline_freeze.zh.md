# M1 模拟基准冻结与回归运行手册

英文对应版：[`m1_simulation_baseline_freeze.en.md`](m1_simulation_baseline_freeze.en.md)。

## 冻结范围

版本化策略 [`ar_i_m1_pre_experiment_regression_v0.1.0.yaml`](../../configs/simulate/ar_i_m1_pre_experiment_regression_v0.1.0.yaml) 将当前 M1 预览冻结为**软件回归基准**。它绑定原子快照、谱线选择、通用仪器、预览配置和随机噪声审计配置的 SHA-256，同时冻结源网格点数、像素数、谱线数与数值阈值。

策略不复制本地原子快照、谱数组或 PNG，也不冻结激发温度诊断准确度。改变任何输入时应创建新策略版本和新预览目录，不能修改旧策略来掩盖回归。

## 八项检查

`evaluate_m1_simulation_baseline` 按固定顺序保留以下记录：

1. 预览 NPZ、PNG、清单哈希及静态结构完整性；
2. 预览 ID、schema 和四类输入文件身份；
3. `90001` 个源网格点、`2048` 个像素和 `12` 条选线；
4. 网格状态为收敛，L1 和峰值差异均不超过 `1e-3`；
5. 饱和和坏像素均不超过当前软件基准的零像素上限；
6. 平坦响应、内区 Gaussian ILSF 基准下三段谱通量比相对 1 的偏差不超过 `1e-12`；
7. 仪器曲线越界策略为 `error`；
8. 绑定的随机探测器统计矩审计通过。

检查失败不会丢行。若预览完整性失败，其依赖检查记录为 `blocked`；独立的随机噪声审计仍执行并保留结果。总体只有在八项全部 `passed` 时才为 `passed`。

## 执行命令

从仓库根目录执行，并指定一个不存在的输出文件：

```powershell
.\.venv\Scripts\python.exe -m arspectwin.cli simulate audit-m1-baseline `
  configs/simulate/ar_i_m1_pre_experiment_regression_v0.1.0.yaml `
  reports/pre_experiment_ar_i_m1_preview_curve_policy_v0.1.3 `
  configs/instruments/generic_detector_noise_moment_audit_v0.1.0.yaml `
  reports/pre_experiment_ar_i_m1_baseline_audit_v0.1.0.json
```

写入器拒绝覆盖旧报告。当前本地执行的八项检查全部通过；报告只保留哈希、状态、阈值结果和原因，不复制来源受限的谱数组。

## 解释限制

`passed` 表示同一版本化软件合同仍能复现，并且既定数值回归条件成立。它不表示原子数据、仪器参数或 M1 物理假设已经获得实验验证。通量比阈值只适用于当前平坦响应和内区 Gaussian ILSF 基准；换用波长相关响应、Lorentz 分量或有限波段边缘谱线时必须建立新的策略，而不是放宽本策略。
