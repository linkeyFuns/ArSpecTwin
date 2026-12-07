# M1 两条 ILSF 真值源的配置驱动重建

既有六分支源端配方新增 `1.1.0` 拓扑，专门接受 `ilsf_0p09` 与 `ilsf_0p11` 两条模拟真值分支；原 `1.0.0` 六分支配方和产物校验保持不变。每条分支仍执行预览、三场景 CPU 正演、快速后端与 CPU 黄金实现的一致性审计、背景消融及源端传输五阶段。实现复用同一批算法，不复制另一套线宽正演代码，也不增加物理过程。

[`ar_i_m1_width_truth_source_recipe_v0.1.0.yaml`](../../configs/simulate/ar_i_m1_width_truth_source_recipe_v0.1.0.yaml) 将本地原子快照、选线、场景、背景、预览与两档仪器配置逐文件绑定 SHA-256。配置中的 0.09/0.11 nm 是明确的**模拟 ILSF FWHM 假设**，不是实测宽度或不确定度。分支失败保留已写文件及错误状态，同分支后续阶段显式跳过，另一分支继续；输出目录不可覆盖。

```powershell
.venv\Scripts\arspec simulate run-m1-detector-source-recipe configs/simulate/ar_i_m1_width_truth_source_recipe_v0.1.0.yaml <新输出目录>
.venv\Scripts\arspec simulate validate-m1-detector-source-recipe-run <输出目录>
```

生成的 `ilsf_0p09/source/` 和 `ilsf_0p11/source/` 可写入[线宽交接真值配置](m1_width_pipeline_handoff.zh.md)，由现有反演器再次核对它们与新管线标称源之间只改变 ILSF 宽度。成功的数值重建不等于独立 ILSF 标定；无约束双宽度依旧不可独立辨识，激发温度也不是电子温度。原子数据来源权利与选线人工审核状态不因此改变。

本地结果保存在 `reports/pre_experiment_ar_i_m1_width_truth_source_recipe_run_v0.1.0/`，两分支 10/10 阶段完成且独立校验通过。两份新源端 NPZ 的全部数组与旧同条件产物逐元素一致，源端背景计数最大绝对差为 `0 count`。新的交接配置 [`ar_i_m1_width_truth_handoff_rebuilt_v0.1.0.yaml`](../../configs/infer/ar_i_m1_width_truth_handoff_rebuilt_v0.1.0.yaml) 只引用这两份新产物，不再引用旧真值报告目录。
