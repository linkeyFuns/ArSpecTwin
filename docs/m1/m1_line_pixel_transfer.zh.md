# M1 逐线到像素分解（模拟）

此模块把已选 Ar I 谱线逐条通过同一个通用光谱仪线性正演链，保存“谱线辐亮度→探测器期望信号计数”的矩阵。其目的，是区分谱线本身的激发温度响应与仪器展宽、像素积分造成的混合，而不是对实验等离子体作诊断。

计算使用完整选定上能级集合一次性归一化的 M1 Boltzmann 布居。先以单位积分线辐亮度计算每条谱线的像素响应，再乘各线的 M1 辐亮度；矩阵求和必须重构原 M1 预览的扣暗场线性期望信号。随后在名义激发温度的 0.9 倍和 1.1 倍重复计算线辐亮度，保持仪器不变，并对每个有效像素给出有限差分对数弹性。这里的**激发温度不是电子温度**。

每个像素保留 `supported`、`saturated`、`invalid_signal`、`no_signal` 或 `below_support_floor` 状态。主导谱线比例和温度弹性只对未饱和、信号超过相对阈值的像素定义。无信号像素不是数值失败。输出包括 NPZ 矩阵、逐像素 CSV、逐线 CSV、PNG 和含输入/输出 SHA-256 的清单；已有目录不会被覆盖。

本机已用原有 12 线来源绑定快照、90,001 点源网格、2,048 像素假设仪器执行：59 个像素达到默认支持阈值，0 个饱和，0 个无效，1,777 个无信号，212 个低于阈值；相对 L1 重构差为 `1.95e-16`。这些数字仅是所列配置的模拟结果，不是实验可辨识度或准确度。原子快照来源权利状态尚未审定，结果目录留在本地且被 Git 忽略。

运行：

```powershell
.venv\Scripts\arspec simulate decompose-m1-lines configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml data\processed\ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml reports\pre_experiment_ar_i_m1_line_pixel_transfer_v0.1.1
```

本地结果图：[`m1-line-pixel-transfer.png`](../../reports/pre_experiment_ar_i_m1_line_pixel_transfer_v0.1.1/m1-line-pixel-transfer.png)。真实数据接入时，仍需来源审核和实测响应、ILSF、暗场及探测器掩膜；这个模拟矩阵不会自动替代标定。
