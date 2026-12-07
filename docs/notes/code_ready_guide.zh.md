# 代码准备版：从参数配置到光谱与反演结果

第149步，2026-10-20。[English edition](code_ready_guide.en.md)。

## 1. 现在从哪里开始

在项目根目录的PowerShell中运行：

```powershell
./Run-ArSpecTwin.ps1
```

默认只检查本地环境、配置身份、父研究上下文和两套保存结果的完整性。成功时输出
`ready_for_local_use`，并给出中英文结果入口。不会启动服务器、打开浏览器、安装依赖、
生成光谱、抽噪或拟合。它不替代执行前的完整参数支持域和预算检查。

本次整合复用既有算法，没有增加另一套正演器或把所有历史研究合成一个模型。
三条常用操作如下：

| 需要做什么 | 命令 | 是否新计算 |
|---|---|---|
| 检查本地准备状态 | `./Run-ArSpecTwin.ps1` | 否 |
| 查看保存场景的状态和报告路径 | `./Run-ArSpecTwin.ps1 -Action status` | 否 |
| 查看第148步双宽度结果 | `./Run-ArSpecTwin.ps1 -Action status -Kind dual_width` | 否 |
| 执行配置中的场景 | `./Run-ArSpecTwin.ps1 -Action execute -OutputDirectory reports/my_first_run` | 是，目录必须不存在 |

`-Language en`选择英文报告路径，不改变模型或重新绘图。脚本可以从其他工作目录按
绝对路径调用；脚本内的相对Config/OutputDirectory始终相对于项目根目录。
旧Start脚本继续保留，用于各自网页和专门研究；新入口不接管它们。

## 2. 两套流程分别回答什么问题

```mermaid
flowchart TD
    A[Run-ArSpecTwin 统一入口] --> B[默认 check 只读]
    A --> C[显式 execute 新目录]
    A --> D[status 保存结果]
    B --> E[环境 配置身份 父上下文 输出完整性]
    C --> F[已有场景协调器 prepare]
    F --> G[CPU正演与快速算子对照]
    G --> H[曝光选择与声明噪声]
    H --> I[恒波长与恒速度模型恢复]
    I --> J[原生像素谱 图表 CSV 中英离线报告]
    D --> K[场景报告 六参数恢复]
    D --> L[第148步 两宽度与独立线强]
```

场景流程沿用第129步：由M1激发态布居假设生成谱线与背景，通过固定仪器得到原生
像素期望计数，再选择曝光、抽取声明噪声，对恒波长/恒速度两个模型作配对恢复。
它包含激发温度等六个参数，但仪器宽度不是该流程新增的未知量。

第148步流程则只用保存的无噪声线谱，独立拟合每条谱线强度，研究源速度宽度与
仪器宽度的分离。不估计激发温度，不含源连续背景。统一入口仅让两类成果易于
访问，**没有把它们拼成一个已经验证的全参数联合反演**。

名义通用仪器覆盖200–1100 nm，当前所选Ar I线组和主要拟合窗口在650–950 nm；
这不是该全波段所有物种的发射数据库。激发温度不是电子温度，速度sigma不是平均
流速，也不能直接称为气体温度。具体物理边界见各流程的方法说明。

## 3. 不计算，先看已有光谱

- [场景中文离线首页](../../reports/m1_scenario_pipeline_20261007_v0.1.0/review/index.zh.html)
- [场景英文离线首页](../../reports/m1_scenario_pipeline_20261007_v0.1.0/review/index.en.html)
- [双宽度中文方法与读图](../m1/m1_dual_width_recovery.zh.md)
- [双宽度英文方法与读图](../m1/m1_dual_width_recovery.en.md)

场景的`review/native-spectra.png`展示期望/含噪计数，`paired-fits.png`展示配对拟合，
`recovery-diagnostics.png`展示恢复诊断。每张图都有SVG版本，适合组会使用。
离线HTML本身不实时验证文件；终态status检查输入、状态和输出清单哈希，不重算光谱。
查询中的`saved_counters`是历史计算量，不能算作本次又执行了一遍。

## 4. 怎样修改参数，生成自己的模拟

统一入口的[配置](../../configs/simulate/ar_i_m1_code_ready_v0.1.0.yaml)只负责绑定：
场景配置及其SHA-256、保存场景目录及状态哈希、保存双宽度目录及状态哈希。
场景物理参数仍在[原有场景配置](../../configs/simulate/ar_i_m1_scenario_pipeline_v0.1.0.yaml)。

不要直接编辑已封存使用过的文件。请在`configs/simulate/`中分别复制这两份配置，
命名为自己的新版本，保持相对路径可解析，然后：

1. 在新的场景文件中更改`pipeline_id`及所需参数。
2. 在新的入口文件中把`scenario_config`改为该场景文件名。
3. 用`Get-FileHash -Algorithm SHA256 <新场景.yaml>`取得内容哈希，转为小写并加上
   `sha256:`前缀，填写`scenario_config_sha256`。这明确登记你编辑后的配置身份；
   不应为绕过报错而随意改写父清单或已有结果的哈希。
4. 先用新入口配置检查，再显式执行到新目录：

```powershell
./Run-ArSpecTwin.ps1 -Config configs/simulate/my_code_ready.yaml
./Run-ArSpecTwin.ps1 -Action execute -Config configs/simulate/my_code_ready.yaml -OutputDirectory reports/my_new_run
./Run-ArSpecTwin.ps1 -Action status -OutputDirectory reports/my_new_run
```

| 场景字段 | 单位与意义 | 注意 |
|---|---|---|
| `excitation_temperature_K` | K；M1激发布居参数 | 不是电子温度 |
| `total_upper_column_density_m2` | m⁻²；模型上能级集合的总柱密度 | 不是电子体密度 |
| `velocity_sigmas_m_s` | m/s；合成视线速度标准差，最多4点 | 正值递增，必须在既定支持域内 |
| `source_background_amplitude_W_m2_sr_m` | W·m⁻²·sr⁻¹·m⁻¹；源背景谱辐亮度 | 经仪器传递，不是计数末端偏置 |
| `response_tilt_fraction`、`background_slope_fraction` | 无量纲倾斜参数 | 沿用既定函数和枢轴约定 |
| `reference_exposure_s` | s；参考期望谱曝光 | 不等于曝光规划最终选值 |
| `policies`、`execution_policy_id` | 曝光约束和唯一执行策略 | 不可行策略保留原因，不自动换策略 |
| `noisy_replicates`、`noise_mode`、`random_seed` | 噪声份数、模式、种子 | 每点另有一条off期望观测 |
| `max_nfev`、`max_forward_calls_per_attempt`、三个`maximum_*` | 每起点及总体计算上限 | 不是运行秒数保证 |

默认场景含两个速度点、每点两份含噪观测及一份off，共6份观测、12个模型分支、
36个起点；声明CPU合计上限6次、优化正演上限14400次。只读检查显示声明上限，
完整prepare阶段才验证参数支持域与推导预算。新任务不需要旧演示文件存在，但
仍需要合法的父物理上下文、原子快照、仪器和支持域来源。

## 5. 输出、失败与调试

新目录包含`scenario-pipeline.inputs.json`、`.state.json`、`.manifest.json`及NPZ，
原生观测包位于`observations/`，图和中英报告位于`review/`。参数与起点CSV保留SI单位。
请以状态记录为准，不把“程序结束”当成“每个拟合成功”。

| 情况 | 处理方式 |
|---|---|
| 输出目录已经存在，或位于两套绑定的冻结示例目录内部 | 写入前拒绝，不覆盖、不续跑，不改变旧清单 |
| 配置哈希不符 | 核对是否编辑了正确的新版本，不自动重新绑定 |
| 父输入、原子或仪器文件缺失/变化 | 按报错修复正确来源，不填造数值，不放宽来源检查 |
| 曝光无解、CPU对照不通过 | 保留阻断槽位，不补造观测、不换种子重试 |
| 参数触边、起点受限、部分分支失败 | 保留对应状态和已生成结果，不能当作全部收敛 |
| `failed` | Python CLI退出1；检查`error`及已保存状态，不自动重跑 |
| 入口/配置检查被阻断 | Python CLI退出2；PowerShell入口抛错并显示JSON原因 |

损坏的YAML或保存状态结构同样返回`blocked`，不自动修复原件。输出保护只解析
绑定示例的路径，不要求示例文件存在，因此不会把旧演示变成新场景执行的科学依赖。

执行是同步的一次任务，完成后返回JSON；本步不提供后台队列、进度百分比或自动恢复。
状态查询以静止/终态目录为准，运行中同时读取可能遇到尚未完成的清单写入。

Python等价入口如下；直接Python命令的相对参数相对于调用时工作目录：

```powershell
./.venv/Scripts/python.exe -B -X utf8 -m workflows.run_code_ready check
./.venv/Scripts/python.exe -B -X utf8 -m workflows.run_code_ready execute --directory reports/my_other_run
./.venv/Scripts/python.exe -B -X utf8 -m workflows.run_code_ready status --kind dual_width --language en
```

## 6. 软件环境与数据接口

当前本地检查环境：Python3.13.15、NumPy2.5.3、SciPy1.18.1、Matplotlib3.11.1、
Pydantic2.13.5、PyYAML6.0.3、Typer0.27.2、ArSpecTwin0.1.0。项目支持的Python范围
为`>=3.12,<3.14`，依赖约束以[pyproject.toml](../../pyproject.toml)为准。这是本次运行
环境记录，不是所有依赖的锁定文件或其他机器上的兼容性测试。

本机直接使用`.venv/Scripts/python.exe`，不需要再次安装。迁移到新机器时应建立独立
环境并按项目声明安装，不把复制虚拟环境当作通用安装方式。代码wheel不含科研快照、
配置和结果，也不是一份自动可分发的科学数据包；数据权利仍按既有来源登记处理。

接口边界继续保留：

- 场景侧生成器负责模拟；[观测包](../../src/arspectwin/infer/m1_observation_inputs.py)只含
  `pixel_centers_m`、`pixel_edges_m`、`observed_counts`、`sigma_counts`、`usable_mask`、
  `exposure_s`，不把真值、期望谱或旧拟合值交给优化器。
- 该观测包目前只允许`simulation_development/software_fixture`来源标签，不应把实验
  CSV伪装成模拟包。实验侧走独立[intake协议](experimental_data_intake.md)、
  [清单与空白模板](../../configs/experiments/README.md)，再由既有实验上下文适配器衔接。
- 正演、反演、结果展示仍分别由原模块负责；统一入口不新增实验授权、不绕过标定/
  方差接口，也不把合成恢复变成实验验证。

## 7. 本步检查与后续

定向测试采用微型软件夹具，实际协调器执行准备、保存状态及观测包逻辑；昂贵的物理
生成/拟合使用明确夹具替身，不构成新的科学算例。只读真实入口检查、PowerShell调用、
保存结果保护和软件检查的最终记录见[交付凭据](../../reports/code_ready_evidence_20261020_v0.1.0/execution-receipt.json)。
本步没有重新执行旧科学计算，没有改变默认模型或安装依赖，也不是全库回归/发行认证。

整体位置：从“算法和研究脚本齐备”推进到“常用操作有统一入口及双语使用说明”。
下一步是整理代码准备版的内部交付清单与轻量使用示例，明确代码、运行配置、数据依赖
和保存成果各自的交付边界；不再重复线宽或像素扫描，也不在本入口里重写M2物理模型。
