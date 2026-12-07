# M2 可配置光谱模拟演示

[English](m2_simulation_demo.en.md)

需要页面操作时，使用[中英M2模拟页面](m2_platform.zh.md)，支持参数填写、后台运行、谱图预览及数据下载。

此入口将已有的速率矩阵、CR布居、逐线辐射和通用光谱仪串成一次可重现的计算。用户修改一份JSON即可得到光谱和数值文件，不必再修改科研分析脚本。演示为独立命令，现有平台默认入口保持原样。

## 运行

在项目根目录使用已准备的隔离环境：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.run_m2_simulation_demo configs/m2_simulation_demo.json reports/m2_simulation_demo_20261024_v0.1.0
```

该命令要求输出目录尚不存在。再次试算时复制或修改配置，并指定一个新的输出目录，例如`reports/my_simulation_001`；不会覆盖旧产物。运行前会核验保存的矩阵及其来源，缺失或改动时明确失败。运行中的失败记录写入`demo.manifest.json`，预检失败直接报错且不建立结果目录。

## 输入范围与含义

| JSON字段 | 单位/范围 | 含义 |
|---|---|---|
| `schema_version` | `1.0.0` | 配置版本 |
| `temperature_eV` | 1、2、3、4、5 eV | 严格选取已有Maxwell电子速率系数，不插值温度 |
| `electron_density_m3` | 1e15至1e17 m^-3 | 电子部分矩阵按ne/1e16缩放 |
| `beta_1s4`, `beta_1s2` | 0至1 | 两个共振态的指定逃逸因子；零值只是数学边界 |
| `onset_policy` | `zero_onset`或`clipped_table` | 原碰撞截面阈值处理政策，两者不是新物理模型 |
| `exposures_s` | 1至8个正、有限秒数 | 同一稳定光源的独立曝光，保留输入顺序 |
| `noise_seed` | 非负整数 | 第i帧使用seed+i，i从0开始 |

默认配置为Te=3 eV、ne=1e16 m^-3、β(1s4)=0.01、β(1s2)=0.1，曝光0.01/0.1/1 s。未知字段、非法数值和不支持的Te明确拒绝。JSON不接受把字符串或布尔值当作物理数值。

## 计算链

```mermaid
flowchart LR
  A[JSON与冻结来源核验] --> B[选Te及阈值政策的四部分矩阵]
  B --> C[按ne和β组合矩阵]
  C --> D[15态稳态CR与归一化]
  D --> E[29支线积分辐射与本征Voigt源谱]
  E --> F[光谱响应与仪器线型卷积及像素积分]
  F --> G[逐曝光源计数及暗计数期望]
  G --> H[散粒与读出噪声及饱和和ADC]
  H --> I[数组与CSV及图和双语说明]
```

实际矩阵为`M=(ne/1e16)Me+Mr+beta_1s4*M4+beta_1s2*M2`，复用`m2_continuous_refinement_20261023_v0.1.0/compiled-models.npz`，按原归一化及残差约束求解，不重新平均碰撞速率。各线辐射使用上、下能级差计算光子能量，不能用空气波长直接代入hc/λ。辐射为沿视线积分的W m^-2 sr^-1；源谱数组按每米存储，图中转换为每nm。

光谱及仪器设置沿用已保存的`m2_temperature_populations_20261022_v0.1.0/request.snapshot.json`：总氩密度1e21 m^-3、视线0.01 m、本征Gaussian σ=0.02 nm、Lorentz HWHM=0；源网格640–1200 nm、步长0.002 nm。通用仪器为空气波长650–1100 nm、8192像素、Gaussian仪器FWHM=0.1 nm、平坦相对响应、换算系数1e6 counts m² sr/J、暗计数0.2 counts/s/pixel、读噪3 counts、满阱65535 counts及16位ADC。完整参数随结果保存。这是选定氩红光/近红外模型，并非所有OES组分或全部波段。

本次只执行一次CR和一次完整源谱/仪器正演。完整期望计数按曝光比例缩放，包括暗计数；每帧另取噪声。该捷径依赖光源稳定及现有线性检测器，代码拒绝非零非线性曲率。全部29支线进入源谱，包括仪器带外的1148.8109 nm支线。与保存的响应基底比较沿用现有CPU相对L2容差5e-4，没有新增质量门槛。

## 输出与结果索引

`simulation.png`/`.svg`展示本征谱、29条线积分和首末两帧像素计数。`spectra.npz`保存全部曝光，而不是只保留图上的两帧；内含矩阵、布居、本征网格/谱、像素坐标、未截断期望、量化计数及期望/抽样饱和掩码。ADC数组是量化后的counts单位；本例满阱恰等于16位最大码，因此数值也恰为整数码。`population.csv`、`lines.csv`、`frames.csv`适合直接查看或导入绘图软件。

`request.snapshot.json`冻结有效配置和完整仪器参数；`demo.manifest.json`记录来源hash、输出hash、状态、用时和调用次数。输入JSON文件可供以后修改，其本次内容和hash留在快照；它不是旧结果的活依赖。运行期间修改输入则本次判失败。结果保留本机来源路径，因此不能仅复制结果文件夹就假设跨机器可重放。

`diagnostics.json`中的仪器计数汇总来自原正演基准曝光0.1 s，见快照内`instrument.exposure_s`；每个配置曝光的峰值和饱和数以`frames.csv`为准，完整逐像素数值见NPZ。不要把基准计数汇总当作所有帧的合计。

本例独立检查记录见[verification.json](../../reports/m2_simulation_demo_check_20261024_v0.1.0/verification.json)；[核验脚本](../../reports/m2_simulation_demo_check_20261024_v0.1.0/verify.py)直接从保存的四部分矩阵、能级/A值和计数数组重建布居、29线辐射、积分及三帧噪声，不再次执行完整正演。核验记录为一次独立结果，不覆盖已有文件。

| 内容 | 已有结果 |
|---|---|
| 本次完整模拟 | [图与结果](../../reports/m2_simulation_demo_20261024_v0.1.0/results.zh.md) |
| 固定ne/β的Te=1–5 eV谱形演示 | [四面板图与线占比](m2_temperature_demo_comparison.zh.md) |
| 固定Te连续ne/β精修 | [结果与边界](../../reports/m2_continuous_refinement_20261023_v0.1.0/results.zh.md) |
| ne/β补偿与局部可辨识性 | [参数剖面](../../reports/m2_parameter_profiles_20261024_v0.1.0/results.zh.md) |
| β已知条件对照 | [固定β](../../reports/m2_fixed_beta_control_20261024_v0.1.0/results.zh.md) |
| 积分时间与饱和权衡 | [曝光设计](../../reports/m2_density_exposure_design_20261024_v0.1.1/results.zh.md) |

这些结果以既有约化氩模型和模拟仪器为条件。指定β并不等于求解辐射输运；一次正演、温度排序正确和ne/β唯一恢复是不同结论。本演示不输出实验精度、统计置信区间或反演唯一性判断。
