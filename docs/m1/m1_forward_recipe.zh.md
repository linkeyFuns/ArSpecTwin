# M1 前向模拟批处理配方（第一阶段）

`configs/simulate/ar_i_m1_forward_recipe_v0.1.0.yaml` 锁定五项输入：预览配置、场景配置、原子快照、谱线选择、通用仪器配置。每项使用相对于配方的路径和实际文件 SHA-256。运行器先核对全部文件，再在一个新目录内依次生成 `preview/` 正演谱和 `scenarios/` 三场景谱；它调用现有正演 API，不复制另一份算法。成功的步骤记录三个产物文件及哈希，失败步骤保留错误类型和信息，后续步骤显式标为跳过。输出目录不可覆盖。

```powershell
.venv\Scripts\arspec simulate run-m1-forward-recipe configs/simulate/ar_i_m1_forward_recipe_v0.1.0.yaml <新输出目录>
.venv\Scripts\arspec simulate validate-m1-forward-recipe-run <输出目录>
```

本仓库不分发 NIST 衍生原子快照。配方中该路径指向本机 `data/processed/`；换机运行时须由有权使用该数据的人自行提供相同内容并核对哈希，不可用别的文件代替。谱线选择尚待人工审核，原子来源许可状态仍为 `unknown`。成功运行只说明这些明确假设下的软件前向链可复算，不等于物理或实验验证。这里的“温度”是激发温度，不是电子温度。

这是批处理配方的第一阶段：从配置复建正演预览和场景谱，不需要任何先前的 `reports/` 目录。第二阶段现可从六个已验证的源端产物重跑[像素采样和电子学试筛](m1_detector_pilot_recipe.zh.md)，但还不能从原子文件一键重建六条上游链。线宽反演和跨模块索引仍按各自的既有产物接口运行。

本地执行保存在 `reports/pre_experiment_ar_i_m1_forward_recipe_run_v0.1.0/`：两步完成，三个场景均为 `success`。新预览与此前保存的同条件 2048 像素预览在逐像素期望计数上完全一致（最大绝对差 `0` counts，相对 L1 差 `0`）；这只是重建链路一致性，不是新的物理精度证据。
