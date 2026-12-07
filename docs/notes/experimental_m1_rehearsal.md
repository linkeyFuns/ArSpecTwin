# 实验 M1 前向排练：包接口与文件命令

`run_experimental_m1_rehearsal` 将预处理后的逐条观测、标定光谱仪、实验似然、M1 正演和
逐次试算记录衔接起来。它只计算调用者给定的参数候选，不做拟合、人工审核、科学授权或
电子温度估计。激发温度与电子温度不是同一个量。

## 文件级命令

在仓库根目录运行：

```powershell
.\.venv\Scripts\python.exe -m arspectwin.cli experiment run-m1-rehearsal `
  <运行清单.yaml> <实验文件包根目录>
```

运行清单采用 `schema_version: "1.0.0"`。`run_id` 是本次排练标识；
`review_policy` 为 `approved_only`（科学用途边界）或显式的 `machine_valid`
（仅开发访问，不能替代人工审核）；`raw_data_root_relative_path` 指向文件包内原始 CSV
所在目录。清单还须列出 `intake_manifest`、`intake_report`、`preprocessing_config`、
`instrument_compile_config`、`detector_electronics_snapshot`、
`detector_electronics_source`、`atomic_snapshot`、`line_selection`，以及
`intrinsic_lorentz_hwhm_m`。每个文件条目均写成：

```yaml
relative_path: 包内相对路径
sha256: sha256:该文件的64位小写十六进制内容哈希
```

`measurements` 每条包含 `measurement_id`、`source_grid_csv` 和
`log_parameter_trials_csv`；后二者同样使用上述路径与哈希格式。所有路径必须留在给定
文件包根目录内，且实际内容必须与清单哈希一致。源网格 CSV 的唯一列名为
`wavelength_m`，至少三行、单位为米。试算 CSV 的三列必须依次为：

```text
ln_excitation_temperature_eV,ln_total_upper_column_density_m2,ln_intrinsic_gaussian_sigma_m
```

每行是一组自然对数参数。不能把缺失的谱线、电子学、标定曲线、源网格或参数候选用
软件默认值填充。源网格和内禀 Lorentz 半高半宽均用米表示；它们是本次正演的明确输入，
不是从实验数据自动标定出来的值。测量级 CSV 损坏或哈希漂移会得到带原因的阻断记录；
清单和共同依赖文件出错则会阻止整次排练启动。

命令逐条打印测量状态、试算总数、原始计数比较数和阻断原因。退出码 `0` 表示所有测量
进入试算阶段，`2` 表示至少一条测量被阻断，`1` 表示共同输入或清单无法加载。
即使退出码为 `0`，某些参数试算仍可能失败；须看逐次试算记录。命令只读取源文件、
打印摘要，不保存反演结果，也不宣称科学有效性。目前文件命令没有计数方差或完整标定
协方差文件入口，因此加权似然仍会按原有规则阻断；这不影响已授权开发访问下的原始
计数比较。

## 包接口及失败保留

若调用者已通过其他接口得到预处理程序集，也可直接调用：

```python
from arspectwin.infer import run_experimental_m1_rehearsal

rehearsal = run_experimental_m1_rehearsal(
    preprocessing,
    atomic=loaded_atomic,
    selection_path=selection_path,
    instrument_config=compile_config,
    instrument_config_file_sha256=compile_config_hash,
    electronics=loaded_electronics,
    electronics_source_path=electronics_source_path,
    source_wavelength_m_by_measurement=source_grids_m,
    intrinsic_lorentz_hwhm_m=width_m,
    log_parameter_candidates_by_measurement=log_parameter_trials,
    calibration_covariance_provider_by_measurement=reviewed_covariance_providers,
)
```

结果按预处理输入顺序保留每条测量。阻断记录包含失败阶段和原因；完成记录包含全部
试算，包括非法参数、正演失败与加权似然阻断。包接口可逐条传入经审核的标定协方差
提供器，但单组参考预测协方差不能自动推广为任意参数点的协方差。原始比较成功仅表示
软件执行了给定正演，不等于观测、标定或物理输入获得科学授权。

测试使用明确标记的合成测量和合成来源文件。本功能没有加入真实实验谱、真实标定
协方差、物理速率或获批的 Ar 谱线单。
