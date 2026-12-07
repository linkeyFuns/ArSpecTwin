# M1 探测器试筛重跑配方

本配方把此前分散运行的像素采样和电子学试筛接成一条可执行链：读取六个已各自验证的源端连续谱产物，以假设 0.10 nm ILSF 的 2048 像素源端产物固定共同辐亮度，对每档重新采样并做配对反演，然后分别生成像素比较和电子学比较。电子学比较以 4096 像素档为基准。六档依次为 2048、4096、8192 像素，以及读噪 30 counts、满阱 10000 counts、转换系数减半的单因素压力测试。它复用既有物理和反演 API，不另写谱线或噪声算法。

配方文件 [`ar_i_m1_detector_pilot_recipe_v0.1.0.yaml`](../../configs/infer/ar_i_m1_detector_pilot_recipe_v0.1.0.yaml) 记录六个源端 manifest 和噪声配置的 SHA-256。运行前逐项核对源端内容链；运行 manifest 再记录配方、输入和每一步的输出哈希。输出目录不可覆盖。单档失败不阻止其他档运行，依赖不齐的汇总明确标为跳过，失败记录保留错误类型、信息和已写文件。每个噪声产物内部仍保留所有样本与拟合状态。

```powershell
.venv\Scripts\arspec simulate run-m1-detector-pilot-recipe configs/infer/ar_i_m1_detector_pilot_recipe_v0.1.0.yaml <新输出目录>
.venv\Scripts\arspec simulate validate-m1-detector-pilot-recipe-run <输出目录>
```

两份比较器会再次检查固定源辐亮度、场景、种子、曝光、谱线和原子快照身份，只允许预设的像素或电子学差异；还要求对应快速后端与 CPU 黄金实现处于原记录容差内。像素或电子学的 `pilot_pass` 只是这组模拟规则的筛选结果，不是仪器标定、统计置信度或实验性能。这里使用的是激发温度，不是电子温度。源端产物依赖本机未分发的原子快照；原子数据再分发权利及选线人工审核仍未完成。

本配方的起点仍是已验证的源端产物。另一个独立的[六分支上游配方](m1_detector_source_recipe.zh.md)可从原子快照和配置重建它们，[自动交接命令](m1_detector_pipeline.zh.md)可将上游运行生成的源端产物直接送入本配方。单独运行本配方仍不能描述为全链从零生成。

本地完整运行保存在 `reports/pre_experiment_ar_i_m1_detector_pilot_recipe_run_v0.1.3/`，8/8 步完成；两份比较的 `rows` 与先前单独执行所得结果逐字段相同。`v0.1.0`–`v0.1.2` 的失败运行保留了原始错误状态，但配方文件随后纠正，故它们不再满足当前配方哈希校验；应将其视为诊断记录，而不是有效完成运行。
