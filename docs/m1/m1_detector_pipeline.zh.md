# M1 源端—探测器试筛自动交接

`run-m1-detector-pipeline` 将六分支源端正演运行接到像素/电子学噪声试筛。输入只需上游运行目录、噪声配置和一个**全新**输出目录。程序先验证上游 30/30 阶段、六份源端产物及噪声配置；然后在新目录生成 `pilot-recipe.yaml`，自动写入六个源端路径与实际 SHA-256，并执行原有的八步探测器试筛。顶层 manifest 绑定上游运行、噪声配置、生成配方及下游运行的哈希与状态。旧的手写配方及 CLI 保持可用。

```powershell
.venv\Scripts\arspec simulate run-m1-detector-pipeline reports/pre_experiment_ar_i_m1_detector_source_recipe_run_v0.1.0 configs/infer/ar_i_m1_source_background_noise_v0.1.0.yaml <新输出目录>
.venv\Scripts\arspec simulate validate-m1-detector-pipeline <输出目录>
```

输出目录不可覆盖。上游不完整会在创建新目录前拒绝；下游失败则保留已生成的配方、子产物和明确的失败状态。校验时重新核对上游源端链、生成配方内的六个路径与哈希，以及下游产物，不仅检查顶层标志。程序仍只执行通用仪器与背景的**假设模拟**，不引入实验数据、仪器标定或新的物理过程。项目中的温度是激发温度，不等于电子温度；原子快照再分发权利和选线人工审核仍待解决。

若要从本地原子文件开始，先运行[六分支源端配方](m1_detector_source_recipe.zh.md)，再把其目录交给本命令；两个命令构成目前的连续可追溯入口，不要求手填六个新源端目录。自动交接并不声称跨条件试筛具备实验外推性。

本地运行保存在 `reports/pre_experiment_ar_i_m1_detector_pipeline_v0.1.0/`：下游 8/8 步完成，顶层校验通过。六档噪声数组与此前从旧源端目录运行的结果逐元素相同；两份试筛的物理/数值结果字段相同，`noise_manifest_sha256` 则因新源端路径与来源链不同而按预期改变。因此不应把整行 JSON 哈希字段也称为“逐字段相同”。
