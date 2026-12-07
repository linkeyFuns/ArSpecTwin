# M1 新管线线宽报告交接

本步骤把新的探测器模拟管线接到已有线宽反演报告与图示，但严格区分来源：标称 0.10 nm、8192 像素源和 2048 像素固定辐亮度参考源来自新六分支运行；0.09/0.11 nm 的 ILSF 真值源仍来自此前两条独立模拟分支。真值配置 [`ar_i_m1_width_truth_handoff_v0.1.0.yaml`](../../configs/infer/ar_i_m1_width_truth_handoff_v0.1.0.yaml) 明确记录路径、manifest SHA-256 和预期 FWHM（SI 单位米）。运行器先校验上游管线及真值来源，再让既有线宽报告算法检查原子快照、选线、场景、拟合掩膜、背景和仪器参数只存在允许的 ILSF 宽度差异；不绕过物理一致性门槛。

```powershell
.venv\Scripts\arspec simulate run-m1-width-pipeline-handoff reports/pre_experiment_ar_i_m1_detector_pipeline_v0.1.0 configs/infer/ar_i_m1_width_truth_handoff_v0.1.0.yaml <新输出目录>
.venv\Scripts\arspec simulate validate-m1-width-pipeline-handoff <输出目录>
```

输出包含 `width_report/` 与 `figures/` 两步，顶层 manifest 绑定新管线、旧真值源、配置和输出哈希。报告失败时图示显式跳过；失败步骤保留错误及可能已写出的文件。输出目录不可覆盖。图示只显示参考场景的固定宽度拟合、CPU 期望谱及触边/缺失状态，不把不可辨识状态绘成零误差。没有独立、经审核的 ILSF 标定，因此只运行 `fixed_ilsf` 和 `no_constraint` 两状态；后者明确为不可独立辨识，不进行五参数拟合。激发温度也不是电子温度。

这仍是来源可追溯的**模拟消融**，不是实验线宽测定。0.09/0.11 nm 是人为压力条件，不代表已知仪器不确定度；旧真值源没有被重新生成，不能把本交接称为所有输入同批从零构建。

本地运行保存在 `reports/pre_experiment_ar_i_m1_width_pipeline_handoff_v0.1.0/`，报告与图示 2/2 步完成。18 行状态为内点恢复 3、触边 6、不可辨识 9；行记录、全部拟合尝试和四组 NPZ 数组与此前同条件报告一致，两张 PNG 的文件哈希也相同。来源路径及顶层交接哈希则不同，保留在新 manifest 中。这里的逐值一致仅说明软件重建没有改变同条件模拟结果。

后续的完整真值重建版本使用[两分支源端配方](m1_width_truth_source_recipe.zh.md)生成的 0.09/0.11 nm 输入，配置为 [`ar_i_m1_width_truth_handoff_rebuilt_v0.1.0.yaml`](../../configs/infer/ar_i_m1_width_truth_handoff_rebuilt_v0.1.0.yaml)，产物在 `reports/pre_experiment_ar_i_m1_width_pipeline_handoff_rebuilt_v0.1.0/`。该运行 2/2 步完成，顶层校验通过；18 行、尝试、数组和两张图与前版逐值一致，但新 manifest 保留新的来源哈希。前述“旧真值源”仅描述原始交接版本，不适用于这个重建版本。
