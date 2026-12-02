# M1 ILSF 宽度独立约束接口

当前 M1 谱线模型无法仅凭同一组高斯线形，同时独立估计本征线宽与高斯 ILSF 宽度。为防止后续代码把无约束的双宽度拟合当作有效结果，新增 `require_independent_ilsf_width_constraint(...)` 前置门禁。它只验证将来提供的**独立标定输入是否具备使用资格**；本阶段没有标定值，也没有运行双宽度反演。

## 输入契约

调用方必须同时提供一份外部源文件和一份 YAML 快照。快照要求：

- `source_name`、`source_version`、`access_date`、源文件 `source_sha256`，以及快照自身的文件哈希；代码逐字节核对源文件哈希。
- `review_status: approved`、审核人、带时区的审核时间，且 `license_status: reviewed`。`pending` 或 `rejected` 不得用于该反演。
- 仪器 `instrument_model_id`、波长介质、标定覆盖区间 `wavelength_min_m`/`wavelength_max_m`；所有拟合谱线必须落在区间内，并与待用仪器模型一致。
- SI 单位的 `ilsf_fwhm_m` 与正的 `standard_uncertainty_m`；另需记录测量方法、适用性说明及 `independent_of_oes_fit: true`。本契约目前只支持恒定的纯高斯 ILSF。

任何一项缺失或不匹配都会拒绝使用；没有快照/源文件时明确抛出 `IlsfWidthNotIdentifiableError`。这不是自动审核标定方法正确性的工具：文件哈希证明“用了哪份文件”，数值与方法的科学适用性仍须人工审核。不能把通用仪器模拟配置中的 0.10 nm 假设写成外部标定。

命令行检查入口：

```powershell
.venv\Scripts\arspec instrument validate-ilsf-width-constraint <快照.yaml> <原始来源文件> <仪器配置.yaml> <拟合谱线波长nm> [更多波长nm...]
```

代码位于 `src/arspectwin/infer/ilsf_width_constraint.py`。目前它是**准入接口**，尚未把标定不确定度放入 MAP 目标函数，也不对任何实验或模拟数据输出双宽度估计。单测中的值仅是明确标注的合成契约测试字面量，不作为项目标定数据或报告发行。

下一步是实现受约束双宽度推断的数值路径与消融：固定 ILSF、使用独立宽度约束、故意撤去约束三种状态分开记录。第三种应保持“不可独立辨识”，不能默默给出精度。
