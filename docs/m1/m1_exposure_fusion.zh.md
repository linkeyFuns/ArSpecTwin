# M1 确定性多曝光合成（模拟）

本模块对同一 M1 内禀谱分别以多个假设曝光时间运行完整通用光谱仪 CPU 正演，保留每帧量化计数、线性期望计数、饱和掩膜和坏像素掩膜。仅将未饱和、非坏像素的帧用于对应像素合成；全部不可用的像素保留 `unobserved` 和 `NaN`，失败帧保留 `model_failed` 及原因，不以零代替结果。

对可用帧，先按已知模拟暗计数率扣除暗场，再除以曝光时间得到 counts/s。权重来自现有计数空间的散粒、读出及 ADC 量化方差近似，并按像素归一化；输出同时保存权重和合成速率的**预测标准差**。由于本步使用确定性量化帧，该标准差是噪声模型推算值，不是重复测量的经验标准差。负的扣暗场速率可以由量化产生，代码不会静默截零。当前不修正探测器非线性，因此对非零非线性参数显式拒绝。

本机 12 线示例使用 `0.01,0.1,10` 秒：三帧均完成；10 秒帧有 18 个饱和像素，其余两帧在这些像素仍可用，因此 2,048 个像素都有合成值、0 个 `unobserved`。这只说明当前模拟输入的掩膜合成逻辑，不证明真实仪器的动态范围或噪声性能。来源权利未审定的原子快照与结果均留在本机并被 Git 忽略。

```powershell
.venv\Scripts\arspec simulate fuse-m1-exposures configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml data\processed\ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml reports\pre_experiment_ar_i_m1_exposure_fusion_v0.1.1
```

用 `--exposures-s "0.02,0.2,2"` 可指定严格递增的曝光轴。输出为不覆盖的 NPZ、逐帧/逐像素 CSV、图和输入/输出 SHA-256 清单。[查看本机结果图](../../reports/pre_experiment_ar_i_m1_exposure_fusion_v0.1.1/m1-exposure-fusion.png)。后续接入实测帧时仍需独立审核波长/响应/暗场标定、非线性和读出噪声；当前输出并非实验数据。
