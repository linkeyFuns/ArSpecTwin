# M2 合成全参数网格消融总览

英文对应版：[`m2_forward_ablation_overview.en.md`](m2_forward_ablation_overview.en.md)。

`simulate overview-m2-forward` 只读取经过完整性校验的 M2 全链正演报告，不重新计算 CR 模型，也不添加速率、原子或标定数据。它按同一 `E/N`、电子数密度和总 Ar 数密度配对基线与过程消融尝试，覆盖源报告中的每条尝试。与只展示一组像素谱的[配对预览](m2_forward_pair_preview.zh.md)不同，本总览展示整个网格，避免仅从最大差异样本判断软件行为。

```powershell
arspec simulate overview-m2-forward reports/synthetic_m2_forward_replay_v0.1.0.json <新的输出目录>
```

新目录包含热图 `m2-ablation-overview.png`、逐条件表 `m2-ablation-overview.csv` 和 `m2-ablation-overview.manifest.json`。CSV 保留两条尝试编号、成功/失败状态、失败阶段与原因、基线/消融期望信号计数及绝对/相对差异。配对缺失、求解失败、饱和或零基线均显式标记；不可比较的热图单元显示 `×`，而不是被静默删除。清单记录各类状态数量，并绑定源报告文件与内容、图和 CSV 的 SHA-256。输出目录不可覆盖；源报告在写出前必须保持原文件身份。

本地 test-only 示例位于 `reports/synthetic_m2_forward_overview_v0.1.1/`。54 条尝试形成 27 组条件；27 组均成功配对，无失败/缺失/饱和/零基线。按电子密度从 `1e-6`、`1` 到 `1e6 m⁻³`，消融后的总期望信号相对基线分别降低约 `90.0%`、`84.7%` 和 `0.0014%`。三个 `E/N` 面板在这个固定合成速率测试配置中相同，不能解释为实际氩等离子体对约化场不敏感。数值网格、效应大小和图像仅用于软件路径与状态保留检查，不是物理 Ar M2 预测或实验验证。
