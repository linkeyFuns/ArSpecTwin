# 外部完整标定协方差快照接入

此接口仅接收实验方或标定分析方**实际提供**的完整 count² 协方差，不从零散标准差补造
ILSF、响应、波长或像素相关性。它只适用于文件中冻结的单次参考预测；换拟合参数时会阻断。

将以下三个文件放在同一个声明的数据根目录内，均保留原件：

1. NPZ：恰好包含 `pixel_index`（严格递增、`int64`）、
   `reference_predicted_counts`（非负、`float64`）和
   `covariance_counts2`（对称、正半定、`float64`，形状为像素数×像素数）。
2. 方法说明文件：由标定负责人描述波长轴、ILSF、相对响应、绝对转换和电子学的不确定度
   及跨像素相关性如何获得、如何传播到该参考计数向量；程序仅校验其文件哈希。
3. YAML 元数据：记录版本/快照 ID、测量/标定/仪器上下文 ID、NPZ 和方法文件的相对
   POSIX 路径与 SHA-256、`SourceRecord` 的来源/版本/访问日期/权利，以及具名人工
   `review_status`。`coverage_categories` 必须依次为 `wavelength_axis`、`ilsf`、
   `relative_response`、`absolute_conversion`、`detector_electronics`。若状态为 `approved`，
   还必须记录 reviewer 与带时区的 reviewed_at；机器不代替人工审查覆盖是否真实完整。

元数据还必须绑定 `input_manifest_file_sha256`、`input_intake_report_file_sha256`、
`input_intake_report_content_sha256`、`preprocessing_config_file_sha256`、
`instrument_compilation_config_file_sha256`、`detector_electronics_snapshot_file_sha256`
和 `calibration_file_sha256_by_role`。这些值应从本次真实实验 intake 和编译后的仪器上下文
复制，不可用示例哈希代替。`source.source_hash` 必须是 NPZ 的精确 SHA-256。

先运行只读检查：

```powershell
.venv\Scripts\arspec experiment inspect-covariance-snapshot path\to\metadata.yaml path\to\data_root
```

在代码中用 `load_full_calibration_covariance_snapshot(metadata_path, data_root=data_root)`
载入，再把返回的 provider 传给 `build_experimental_likelihood_context`。只有观测、仪器、
计数方差和协方差人工审查条件同时满足时，才能对**完全相同**的参考预测进行加权比较。
检查命令通过并不表示科学覆盖已被机器认证，也不授权实验参数优化。
